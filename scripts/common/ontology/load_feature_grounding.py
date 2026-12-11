#!/usr/bin/env python3
"""Validate and transactionally load the reviewed Feature/source assertion set.

Spec: docs/common/process/spectra_operations_rulebook.md §3/§4
Ontology: ontology/schema/tdoc-ontology.ttl (core 7)
Cycle: source-byte validation → complete preimage journal → scoped transaction → invariant checks
배경: A source mention must not be silently promoted to a capability or verified edge.
사용: python3 scripts/common/ontology/load_feature_grounding.py [--apply] [--wg RAN2]
LLM 호출: 없음. No Qdrant mutation, infrastructure change or model call.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
import sys
import yaml
from feature_grounding import (ROOT, source_text, validate_evidence,
    current_capability_definitions)
from build_feature_grounding import evidence_id, CORE, PROV
from entity_loader_common import capability_granularity
sys.path.insert(0,str(ROOT/'scripts/common'))
from common import axis, credentials, review_artifacts
from common.atomic_io import write_text_atomic
from neo4j import GraphDatabase, READ_ACCESS
from qdrant_client import QdrantClient, models

logging.getLogger('neo4j.notifications').setLevel(logging.ERROR)

MANIFEST=ROOT/'ontology/config/feature_grounding_assertions.json'
LOG=review_artifacts.review_root(ROOT)
KEYS={'Feature':'name','RRCParameter':'ieName','CapabilityItem':'capabilityItemName',
      'Procedure':'procedureName','PerformanceRequirement':'perfReqName',
      'ConformanceTest':'testCaseId','EvidenceFragment':'evidenceId'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


def load_manifest(*, validate_sources=True, input_fences=None):
    """Check catalog/claim integrity; default callers also verify every source."""
    if validate_sources:source_text.cache_clear()
    catalog_path = ROOT/'ontology/config/feature_catalog.yaml'
    catalog_raw = catalog_path.read_bytes()
    cat = yaml.safe_load(catalog_raw)
    if not isinstance(cat, dict) or not isinstance(cat.get('features'), list) or not cat['features']:
        raise ValueError('Feature catalog requires a nonempty features list')
    names = [feature.get('name') if isinstance(feature, dict) else None for feature in cat['features']]
    if any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names):
        raise ValueError('Feature catalog requires unique nonempty names')
    if input_fences is not None:
        input_fences[catalog_path] = hashlib.sha256(catalog_raw).hexdigest()
    if not MANIFEST.exists():
        return {'schemaVersion':1, 'catalogVersion':cat['catalog_version'],
            'reviewStatus':'awaiting_local_review', 'featureAliases':{},
            'capabilityAliases':{}, 'rejectedCapabilityMentions':{}, 'assertions':[]}, {}, cat
    manifest_raw = MANIFEST.read_bytes()
    manifest = json.loads(manifest_raw)
    if input_fences is not None:
        input_fences[MANIFEST] = hashlib.sha256(manifest_raw).hexdigest()
    if not isinstance(manifest,dict) or not isinstance(manifest.get('assertions'),list):
        raise ValueError('Feature review input requires an assertions list')
    if not manifest['assertions'] and manifest.get('reviewStatus') == 'awaiting_local_review':
        return manifest, {}, cat
    if manifest.get('reviewStatus') == 'awaiting_local_review':
        raise ValueError('A pending Feature template cannot contain verified assertions; finish local review first')
    ids=set(); fragments={}; documents={}
    for row in manifest['assertions']:
        if row['assertionId'] in ids:raise ValueError('Duplicate assertion identity')
        ids.add(row['assertionId'])
        if row['evidenceStatus']!='source_verified':raise ValueError('Only reviewed assertions can produce relations')
        for evidence in row['evidenceRows']:
            eid=evidence_id(evidence)
            if eid not in fragments:
                if validate_sources:validate_evidence(evidence, documents=documents)
                fragments[eid]=evidence
        if not row['assessmentMethod']:raise ValueError('An exact assessment method is required')
    if {r['subject']['name'] for r in manifest['assertions'] if r['kind']=='feature_definition'} != {f['name'] for f in cat['features']}:
        raise ValueError('Every current Feature requires its reviewed definition')
    for f in cat['features']:
        for field,predicate,cls in [('related_ies_38_331','usesIE','RRCParameter'),('capability_items_38_306','hasCapability','CapabilityItem'),('related_features','relatedFeature','Feature')]:
            expected=set(f.get(field,[])or[])
            actual={r['object']['name'] for r in manifest['assertions'] if r['subject']=={'class':'Feature','name':f['name']} and r['predicate']==CORE+predicate and r['object']['class']==cls}
            if expected!=actual:raise ValueError('Catalog/manifest semantic relation drift: '+f['name']+' '+field)
        if f.get('replaced_by'):raise ValueError('Supersession requires a separate reviewed claim; use supported relation set')
    return manifest,fragments,cat


def evidence_workgroup(evidence):
    groups={part for part in Path(evidence['evidencePath']).parts
            if re.fullmatch(r'RAN[1-5]|TSG_RAN',part)}
    if len(groups)>1:raise ValueError('Ambiguous source workgroup: '+evidence['evidencePath'])
    return next(iter(groups),None)


def select_local_assertions(manifest,wg,local_ids):
    """Validate only actual local claims; record unavailable cross-WG evidence.

    Catalog concepts are shared metadata. Their existence does not establish a
    source-backed definition or a relation whose reviewed sources are absent.
    A missing local source or a changed available source remains an error.
    """
    source_text.cache_clear()
    selected=[];fragments={};excluded=[];documents={}
    for row in manifest['assertions']:
        reason=None;missing=[]
        if row['assertionId'] not in local_ids:
            reason='endpoint_not_local'
        else:
            groups={evidence_workgroup(e) for e in row['evidenceRows']}
            missing=[e for e in row['evidenceRows'] if not (ROOT/e['evidencePath']).is_file()]
            concept_only=all(ref['class'] in {'Feature','EvidenceFragment'}
                             for ref in (row['subject'],row['object']))
            if concept_only and groups and None not in groups and wg not in groups:
                reason='source_outside_selected_workgroup'
            else:
                required=[e['evidencePath'] for e in missing if evidence_workgroup(e) in {None,wg}]
                if required:raise FileNotFoundError('Missing local assertion source: '+', '.join(required))
                # Check every available fragment, including cross-WG sources,
                # before classifying a claim with missing supporting sources.
                for evidence in row['evidenceRows']:
                    if evidence in missing:continue
                    eid=evidence_id(evidence)
                    if eid not in fragments:
                        validate_evidence(evidence, documents=documents);fragments[eid]=evidence
                if missing:reason='source_outside_selected_workgroup'
        if reason:
            excluded.append({'assertionId':row['assertionId'],'reason':reason,
                'missingEvidencePaths':sorted({e['evidencePath'] for e in missing})})
        else:selected.append(row)
    return dict(manifest,assertions=selected),fragments,excluded


def match_ref(tx,ref):
    cls=ref['class'];key=KEYS[cls]
    conditions=[f'n.`{key}`=$name']
    params={'name':ref['name']}
    for prop in ['specNumber','sectionNumber']:
        if prop in ref:conditions.append(f'n.`{prop}`=${prop}');params[prop]=ref[prop]
    rows=tx.run(f'MATCH(n:`{cls}`) WHERE '+ ' AND '.join(conditions)+' RETURN elementId(n) AS eid',**params).data()
    if len(rows)>1:raise ValueError('Ambiguous semantic endpoint: '+str(ref))
    return rows[0]['eid'] if rows else None


def snapshot(tx):
    rows=tx.run('''MATCH(n) WHERE n:Feature OR n:CapabilityItem OR n:FeatureAssertion
        OPTIONAL MATCH(n)-[r]-(m)
        RETURN elementId(n) AS eid,labels(n) AS labels,properties(n) AS properties,
          collect(CASE WHEN r IS NULL THEN null ELSE {rid:elementId(r),type:type(r),properties:properties(r),
            start:elementId(startNode(r)),end:elementId(endNode(r)),otherLabels:labels(m),otherProperties:properties(m)} END) AS relationships
        ORDER BY eid''').data()
    for row in rows:row['relationships'].sort(key=lambda r:r['rid'])
    return rows


def capability_seeds(manifest):
    names={r['subject']['name'] for r in manifest['assertions'] if r['kind']=='capability_encoding'}
    if not names:return []
    definitions=current_capability_definitions()
    qc=QdrantClient(host='localhost',port=6333)
    try:
        flt=models.Filter(must=[models.FieldCondition(key='specNumber',match=models.MatchValue(value='38.306'))])
        points=[];offset=None;offsets=set()
        while True:
            batch,offset=qc.scroll('ran2_ts_sections',scroll_filter=flt,limit=500,offset=offset,with_vectors=False)
            points.extend(p.payload for p in batch)
            if offset is None:break
            if isinstance(offset,bool) or not isinstance(offset,(int,str)) or offset in offsets:
                raise ValueError('invalid or repeated scroll offset')
            offsets.add(offset)
        result=[]
        for name in sorted(names):
            definition=definitions[name];section=definition['section']
            token=re.compile(r'(?<![A-Za-z0-9-])'+re.escape(name)+r'(?![A-Za-z0-9-])')
            candidates=[p for p in points if p['sectionNumber']==section and token.search(p.get('text',''))]
            if not candidates:raise ValueError('No actual source chunk for capability definition '+name)
            # Use the latest released occurrence, retaining its exact chunk identity.
            candidates.sort(key=lambda p:(not p.get('isLatest',False),int(p.get('chunkIndex',0)),p['chunkId']))
            p=candidates[0];releases=p.get('specReleases',[])
            if not releases:raise ValueError('Missing source edition '+name)
            release=max(releases,key=lambda r:int(r.split('-')[-1]))
            granularity=capability_granularity(section)
            result.append({'name':name,'sectionNumber':section,'sourceRelease':release,
                 'chunkId':p['chunkId'],'granularity':granularity,'evidence':definition['evidence']})
    finally:
        qc.close()
    return result


def apply_transaction(tx,wg,manifest,fragments,catalog,seeds,before_sha):
    if digest(snapshot(tx))!=before_sha:raise ValueError('Preimage changed before transaction')
    for old,new in manifest['featureAliases'].items():
        tx.run('''MATCH(f:Feature {name:$old}) SET f.name=$new,f.featureName=$new,
            f.legacyFeatureNames=CASE WHEN $old IN coalesce(f.legacyFeatureNames,[]) THEN f.legacyFeatureNames ELSE coalesce(f.legacyFeatureNames,[])+$old END''',old=old,new=new).consume()
    for feature in catalog['features']:
        tx.run('''MERGE(f:Feature {name:$name}) SET f.featureName=$name,f.featureDescription=$description,
            f.notes=$description,f.catalogVersion=$version,f.introducedInRelease=$release,
            f.specBodyTerms=$terms,f.ontologyVersion='v7.0.0'
            WITH f OPTIONAL MATCH(f)-[r:REPLACED_BY]->()
            DELETE r WITH DISTINCT f
            SET f.legacyReplacedBy=CASE WHEN f.replacedBy IS NULL THEN f.legacyReplacedBy ELSE f.replacedBy END
            REMOVE f.replacedBy''',name=feature['name'],description=feature.get('notes',''),
            release=feature['introduced_in_release'],terms=feature['spec_body_terms'],version=catalog['catalog_version']).consume()
    # Replace the catalog-owned mappings as one transaction, retaining the full
    # before-image rather than retaining disproven edges as live knowledge.
    tx.run('MATCH(:Feature)-[r:usesIE|hasCapability|relatedFeature]->() DELETE r').consume()
    # The legacy shim promoted a retrieval scope to ownership of a whole
    # section (often containing several independent concepts). Exact protocol,
    # requirement and test assertions below replace those five broad links.
    tx.run('MATCH(:Feature)-[r:HAS_COMPONENT_SECTION]->() DELETE r').consume()
    if wg=='RAN2':
        for old,new in manifest['capabilityAliases'].items():
            old_ref={'class':'CapabilityItem','name':old,'specNumber':'38.306'}
            old_eid=match_ref(tx,old_ref)
            if old_eid:
                target=match_ref(tx,dict(old_ref,name=new))
                if not target:raise ValueError('Canonical alias target absent')
                # Current duplicate nodes have only definedInSection and incoming
                # catalog hasCapability relations; abort if a new consumer appeared.
                types=tx.run('MATCH(n)-[r]-() WHERE elementId(n)=$id RETURN DISTINCT type(r) AS t',id=old_eid).value()
                if set(types)-{'definedInSection','hasCapability'}:raise ValueError('Unexpected alias consumers')
                tx.run('''MATCH(n),(canonical) WHERE elementId(n)=$id AND elementId(canonical)=$target
                    SET canonical.sourceAliases=[$old],canonical.legacyAliasProperties=$props
                    WITH n,canonical OPTIONAL MATCH(n)-[:definedInSection]->(s)
                    FOREACH(_ IN CASE WHEN s IS NULL THEN [] ELSE [1] END | MERGE(canonical)-[:definedInSection]->(s))
                    WITH DISTINCT n DETACH DELETE n''',id=old_eid,target=target,old=old,
                    props=json.dumps(tx.run('MATCH(n) WHERE elementId(n)=$id RETURN properties(n) AS p',id=old_eid).single()['p'],ensure_ascii=False)).consume()
        for name in manifest['rejectedCapabilityMentions']:
            eid=match_ref(tx,{'class':'CapabilityItem','name':name,'specNumber':'38.306'})
            if eid:
                types=tx.run('MATCH(n)-[r]-() WHERE elementId(n)=$id RETURN DISTINCT type(r) AS t',id=eid).value()
                if set(types)-{'definedInSection'}:raise ValueError('Rejected mention has unreviewed consumers')
                tx.run('MATCH(n) WHERE elementId(n)=$id DETACH DELETE n',id=eid).consume()
        for seed in seeds:
            sections=tx.run('''MATCH(s:Section {sectionId:$id}) RETURN elementId(s) AS id''',
                id='38.306-'+seed['sourceRelease']+'-'+seed['sectionNumber']).value()
            if len(sections)!=1:raise ValueError('Capability defining section not unique '+str(seed))
            tx.run('''MATCH(s) WHERE elementId(s)=$sid
                MERGE(c:CapabilityItem {capabilityItemName:$name,specNumber:'38.306'})
                SET c.legacyRelease=CASE WHEN c.release IS NOT NULL AND c.release<>$release THEN c.release ELSE c.legacyRelease END
                SET c.id=$id,c.granularity='item',c.release=$release,c.qualifierChunkId=$chunk,
                c.capabilityGranularity=$granularity,c.ontologyVersion='v7.0.0'
                WITH c,s OPTIONAL MATCH(c)-[old:definedInSection]->() DELETE old
                WITH DISTINCT c,s
                MERGE(c)-[:definedInSection]->(s)''',sid=sections[0],name=seed['name'],
                id='CapabilityItem:38.306:'+seed['name'],release=seed['sourceRelease'],chunk=seed['chunkId'],granularity=seed['granularity']).consume()
    linked=[];not_local=[]
    for row in manifest['assertions']:
        subject=match_ref(tx,row['subject'])
        if not subject:not_local.append(row['assertionId']);continue
        if row['object']['class']=='EvidenceFragment':
            eid=row['object']['name'];e=fragments[eid]
            tx.run('MERGE(e:EvidenceFragment {evidenceId:$id}) SET e.evidencePath=$path,e.evidenceSha256=$sha,e.evidenceLocator=$locator,e.evidenceQuote=$quote',id=eid,path=e['evidencePath'],sha=e['evidenceSha256'],locator=json.dumps(e['evidenceLocator'],ensure_ascii=False),quote=e['evidenceQuote']).consume()
        obj=match_ref(tx,row['object'])
        if not obj:not_local.append(row['assertionId']);continue
        relation=row['predicate'].removeprefix(CORE).removeprefix(PROV)
        if not re.fullmatch('[A-Za-z][A-Za-z0-9]*',relation):raise ValueError('Unexpected relation')
        tx.run(f'''MATCH(s),(o) WHERE elementId(s)=$s AND elementId(o)=$o
            MERGE(s)-[r:`{relation}`]->(o) SET r.assertionId=$id,r.evidenceStatus='source_verified'
            MERGE(a:FeatureAssertion {{assertionId:$id}})
            SET a.evidenceStatus='source_verified',a.assessmentMethod=$method,a.assertionPredicateIRI=$predicate,
                a.kind=$kind,a.evidenceRows=$rows
            MERGE(a)-[:assertionSubject]->(s) MERGE(a)-[:assertionObject]->(o)''',s=subject,o=obj,id=row['assertionId'],method=row['assessmentMethod'],predicate=row['predicate'],kind=row['kind'],rows=json.dumps(row['evidenceRows'],ensure_ascii=False)).consume()
        for e in row['evidenceRows']:
            tx.run('''MATCH(a:FeatureAssertion {assertionId:$aid}) MERGE(e:EvidenceFragment {evidenceId:$id})
                SET e.evidencePath=$path,e.evidenceSha256=$sha,e.evidenceLocator=$locator,e.evidenceQuote=$quote
                MERGE(a)-[:hasEvidence]->(e)''',aid=row['assertionId'],id=evidence_id(e),path=e['evidencePath'],sha=e['evidenceSha256'],locator=json.dumps(e['evidenceLocator'],ensure_ascii=False),quote=e['evidenceQuote']).consume()
        linked.append(row['assertionId'])
    feature_count=tx.run('MATCH(f:Feature) RETURN count(f)').single()[0]
    if feature_count != len(catalog['features']):raise ValueError('Feature identity population differs from the current catalog')
    orphan=tx.run('''MATCH(a:FeatureAssertion) WHERE NOT (a)-[:hasEvidence]->() OR NOT (a)-[:assertionSubject]->() OR NOT (a)-[:assertionObject]->() RETURN count(a)''').single()[0]
    if orphan:raise ValueError('Incomplete feature assertions')
    return {'linked':linked,'notLocal':not_local,'counts':dict(Counter(r['kind'] for r in manifest['assertions'] if r['assertionId'] in linked)), 'featureCount':feature_count,'incompleteAssertions':orphan}


def run(wg=None,apply=False):
    # The default validates the complete reviewed set. A selected WG first
    # resolves real local endpoints so unrelated sources are not prerequisites.
    input_fences = {}
    manifest,fragments,catalog=load_manifest(validate_sources=wg is None, input_fences=input_fences)
    def check_inputs():
        for path, expected in input_fences.items():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError('Feature catalog or reviewed manifest changed during the run')
    check_inputs()
    if manifest.get('reviewStatus') == 'awaiting_local_review':
        receipt={'state':'awaiting_local_review', 'mode':'not_applied',
            'requestedMode':'apply' if apply else 'plan', 'assertions':0,
            'sourceFragmentsValidated':0, 'appliedWorkingGroups':[], 'workgroups':{},
            'reviewInput':str(MANIFEST.relative_to(ROOT)),
            'nextStep':'Review fresh local source evidence and populate the Feature assertion input before running this loader again.'}
        print(json.dumps(receipt,ensure_ascii=False))
        return receipt
    groups=[wg] if wg else axis.wgs_of('RAN')
    seeds=capability_seeds(manifest) if 'RAN2' in groups else []
    receipt={'manifestSha256':input_fences[MANIFEST],
        'sourceFragmentsValidated':len(fragments) if wg is None else 0,'assertions':len(manifest['assertions']),
        'resolutionScope':'selected_workgroup' if wg else 'all_workgroups',
        'sourceValidationWorkingGroups':list(groups),
        'mode':'apply' if apply else 'validated_plan','startedAt':datetime.now(timezone.utc).isoformat(),'workgroups':{}}
    resolved=set(); planned={}
    feature_names={feature['name'] for feature in catalog['features']}
    seed_names={seed['name'] for seed in seeds}
    for group in groups:
        local_ids=set()
        with GraphDatabase.driver(axis.bolt_uri(group),auth=credentials.neo4j_auth()) as driver:
            with driver.session(default_access_mode=READ_ACCESS) as session:
                cache={}
                if group == 'RAN2':
                    for seed in seeds:
                        section_id='38.306-'+seed['sourceRelease']+'-'+seed['sectionNumber']
                        count=session.run('MATCH(s:Section {sectionId:$id}) RETURN count(s)',id=section_id).single()[0]
                        if count != 1:raise ValueError('Capability defining Section absent or ambiguous: '+section_id)
                for row in manifest['assertions']:
                    endpoints=[]
                    for ref in [row['subject'],row['object']]:
                        key=json.dumps(ref,sort_keys=True)
                        if key not in cache:
                            lookup=dict(ref)
                            if lookup['class']=='Feature':
                                old=next((old for old,new in manifest['featureAliases'].items() if new==lookup['name']),None)
                                if old and not session.execute_read(match_ref,lookup):lookup['name']=old
                            cache[key]=(ref['class']=='EvidenceFragment'
                                or (ref['class']=='Feature' and ref['name'] in feature_names)
                                or (group=='RAN2' and ref['class']=='CapabilityItem' and ref['name'] in seed_names)
                                or bool(session.execute_read(match_ref,lookup)))
                        endpoints.append(cache[key])
                    if all(endpoints):local_ids.add(row['assertionId'])
        if wg:
            group_manifest,group_fragments,excluded=select_local_assertions(manifest,group,local_ids)
            receipt['sourceFragmentsValidated']=len(group_fragments)
            resolved.update(row['assertionId'] for row in group_manifest['assertions'])
        else:
            group_manifest,group_fragments,excluded=manifest,fragments,[]
            resolved.update(local_ids)
        planned[group]=(group_manifest,group_fragments,excluded)
    if not wg:
        unresolved=[row for row in manifest['assertions'] if row['assertionId'] not in resolved]
        if unresolved:raise ValueError('Unresolved semantic endpoints across all workgroups: '+json.dumps(unresolved[:3],ensure_ascii=False))
    receipt['globallyResolvedAssertions']=len(resolved)
    receipt['allManifestAssertionsResolved']=len(resolved)==len(manifest['assertions'])
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    LOG.mkdir(parents=True,exist_ok=True)
    for group in groups:
        group_manifest,group_fragments,excluded=planned[group]
        with GraphDatabase.driver(axis.bolt_uri(group),auth=credentials.neo4j_auth()) as driver:
            with driver.session(default_access_mode=READ_ACCESS) as session:before=session.execute_read(snapshot)
            if wg and apply:
                allowed={row['assertionId'] for row in group_manifest['assertions']}
                outside={row['properties'].get('assertionId') for row in before
                         if 'FeatureAssertion' in row['labels']}-allowed
                if outside:
                    raise ValueError('Existing FeatureAssertions outside source-validated scope; '
                        'restore their reviewed sources or use an independent empty graph: '
                        +json.dumps(sorted(outside,key=str),ensure_ascii=False))
            record={'before':before,'beforeSha256':digest(before),'capabilitySeeds':seeds if group=='RAN2' else [],
                'sourceValidatedAssertions':len(group_manifest['assertions']),
                'scopeExcludedAssertions':excluded}
            journal=review_artifacts.review_run(ROOT, 'feature-grounding', stamp, group)/'transaction.json'
            if apply:
                journal.parent.mkdir(parents=True,exist_ok=False)
                write_text_atomic(journal, json.dumps(record,ensure_ascii=False,indent=2)+'\n')
                check_inputs()
                source_pins = {row['evidencePath']: row['evidenceSha256'] for row in group_fragments.values()}
                for relative, expected in source_pins.items():
                    if hashlib.sha256((ROOT/relative).read_bytes()).hexdigest() != expected:
                        raise ValueError('Feature source changed before apply: ' + relative)
                with driver.session() as session:
                    record['result']=session.execute_write(apply_transaction,group,group_manifest,group_fragments,catalog,seeds,record['beforeSha256'])
                record['result']['notLocal'].extend(row['assertionId'] for row in excluded)
                record['status']='committed'
                record['journal']=str(journal.relative_to(ROOT))
                write_text_atomic(journal, json.dumps(record,ensure_ascii=False,indent=2)+'\n')
            receipt['workgroups'][group]={k:v for k,v in record.items() if k not in {'before','capabilitySeeds'}}
    path=LOG/('feature_grounding_live_receipt.json' if apply else 'feature_grounding_plan.json')
    previous_path=review_artifacts.current_review_input(ROOT,path.name)
    if apply and previous_path.exists():
        previous=json.loads(previous_path.read_text())
        if previous.get('manifestSha256')==receipt['manifestSha256']:
            receipt['priorReceiptSha256']=digest(previous)
            for group,record in previous.get('workgroups',{}).items():
                if group not in receipt['workgroups']:
                    receipt['workgroups'][group]=record
                elif record.get('journal'):
                    receipt['workgroups'][group]['priorJournals']=record.get('priorJournals',[])+[record['journal']]
            if not wg:
                receipt['globallyResolvedAssertions']=max(receipt['globallyResolvedAssertions'],previous.get('globallyResolvedAssertions',0))
    receipt['appliedWorkingGroups']=groups if apply else []
    check_inputs()
    write_text_atomic(path, json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v.get('result',{}).get('counts',{}) for k,v in receipt['workgroups'].items()},ensure_ascii=False))
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--wg',choices=axis.wgs_of('RAN'))
    args=p.parse_args();run(args.wg,args.apply)
