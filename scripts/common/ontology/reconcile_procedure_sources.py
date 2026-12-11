#!/usr/bin/env python3
"""reconcile_procedure_sources.py — reconcile reviewed Procedure source units.

Spec: docs/common/process/spectra_operations_rulebook.md §3–4.
Ontology: ontology/config/procedure_source_assessments.json, edition-specific plans.
Cycle: source receipts → full graph preimage → guarded per-WG transaction → journal.
배경: 원문 판정과 현행 개체·출처를 맞추며 일치하는 관계의 신원을 보존한다.
사용: python3 -B reconcile_procedure_sources.py --out JOURNAL.json [--apply].
LLM 호출: 없음. No source text, Section or source-unit node is deleted.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from entity_loader_common import RAN_CONFIGS, get_neo4j, get_qdrant
from procedure_evidence import MANIFEST, ROOT, normalize_title, text_sha, unit_key
from common.atomic_io import write_text_atomic

RELATION_TYPES = ('definedInSection', 'DEFINED_IN_SECTION', 'SOURCE_UNIT_IN_SECTION')


def snapshot(session):
    rows = session.run('''MATCH (n) WHERE n:Procedure OR
        (n:SourceUnit AND n.sourceUnitAssessmentPath=$path)
        OPTIONAL MATCH (n)-[r]-(other)
        WITH n,r,other ORDER BY elementId(r)
        RETURN elementId(n) AS elementId, labels(n) AS labels, properties(n) AS properties,
          collect(CASE WHEN r IS NULL THEN null ELSE {id:elementId(r),type:type(r),
          outgoing:startNode(r)=n,properties:properties(r),targetId:elementId(other),
          targetLabels:labels(other),targetProperties:properties(other)} END) AS relationships
        ORDER BY elementId(n)''', path=str(MANIFEST.relative_to(ROOT))).data()
    for row in rows:
        row['labels'].sort()
        for rel in row['relationships']:
            rel['targetLabels'].sort()
    return rows


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def verify_sources(wg, entries):
    expected = {str(c['pointId']): c for e in entries for c in e['sourceChunks']}
    client = get_qdrant(RAN_CONFIGS[wg]); seen = set()
    try:
        ids = list(expected)
        for start in range(0, len(ids), 100):
            points = client.retrieve(RAN_CONFIGS[wg].sections_collection,
                ids=[int(i) if i.isdigit() else i for i in ids[start:start+100]],
                with_payload=True, with_vectors=False)
            for point in points:
                key = str(point.id); p = point.payload; c = expected[key]; seen.add(key)
                if (text_sha(p) != c['textSha256'] or normalize_title(p.get('sectionTitle')) != normalize_title(c['sectionTitle'])
                        or sorted(p.get('specReleases') or []) != sorted(c['specReleases'])):
                    raise ValueError(f'{wg}: reviewed source receipt changed: {key}')
        if seen != set(expected):
            raise ValueError(f'{wg}: reviewed source chunks missing: {set(expected)-seen}')
        return len(seen)
    finally:
        client.close()


def plan(wg, before, entries, manifest_sha):
    lookup = {unit_key(e): (i,e) for i,e in entries}
    result = []; seen=set()
    for node in before:
        p = node['properties']
        key = (p.get('specNumber',''), str(p.get('sectionNumber') or ''),
               normalize_title(p.get('procedureName',p.get('sourceUnitTitle'))))
        if key not in lookup:
            raise ValueError(f'{wg}: live source unit lacks reviewed assessment: {key}')
        index, entry = lookup[key]
        seen.add(key)
        release = max(entry['sourceReleases'], key=lambda r:int(r.rsplit('-',1)[-1]))
        sid = f"{entry['specNumber']}-{release}-{entry['sectionNumber']}"
        result.append({'elementId':node['elementId'], 'sectionId':sid,
            'procedureName':entry['procedureName'],
            'confirmed':entry['unitKind']=='individual_protocol_procedure',
            'properties': {'sourceUnitKind':entry['unitKind'],
                'sourceUnitAssessmentPath':str(MANIFEST.relative_to(ROOT)),
                'sourceUnitAssessmentSha256':manifest_sha,
                'sourceUnitAssessmentLocator':f'assessments[{index}]',
                'sourceUnitAssessmentMethod':entry['reviewExplanation'],
                'sourceSnapshotReleases':entry['sourceReleases']}})
    for key,(index,entry) in lookup.items():
        if key in seen or entry['unitKind']!='individual_protocol_procedure':
            continue
        release=max(entry['sourceReleases'],key=lambda r:int(r.rsplit('-',1)[-1]))
        result.append({'elementId':None,'newIdentity':{'procedureName':entry['procedureName'],
            'specNumber':entry['specNumber'],'sectionNumber':entry['sectionNumber']},
            'sectionId':f"{entry['specNumber']}-{release}-{entry['sectionNumber']}", 'confirmed':True,
            'properties':{'sourceUnitKind':entry['unitKind'],'granularity':'item',
                'sourceUnitAssessmentPath':str(MANIFEST.relative_to(ROOT)),
                'sourceUnitAssessmentSha256':manifest_sha,'sourceUnitAssessmentLocator':f'assessments[{index}]',
                'sourceUnitAssessmentMethod':entry['reviewExplanation'],'sourceSnapshotReleases':entry['sourceReleases']}})
    return result


def source_relation_unchanged(node, change):
    """An assessed provenance refresh retains an already correct source edge."""
    expected_label = 'Procedure' if change['confirmed'] else 'SourceUnit'
    other_label = 'SourceUnit' if change['confirmed'] else 'Procedure'
    expected_type = 'definedInSection' if change['confirmed'] else 'SOURCE_UNIT_IN_SECTION'
    edges = [r for r in node['relationships'] if r['outgoing'] and r['type'] in RELATION_TYPES]
    return (expected_label in node['labels'] and other_label not in node['labels']
            and len(edges) == 1 and edges[0]['type'] == expected_type
            and 'Section' in edges[0]['targetLabels']
            and edges[0]['targetProperties'].get('sectionId') == change['sectionId'])


def apply_plan(session, before, changes):
    original = {node['elementId']: node for node in before}
    with session.begin_transaction(timeout=120) as tx:
        if digest(snapshot(tx)) != digest(before):
            raise ValueError('Procedure source-unit preimage changed; refusing stale transaction.')
        for change in changes:
            found = tx.run('MATCH (s:Section {sectionId:$sid}) RETURN count(s) AS n',sid=change['sectionId']).single()['n']
            if found != 1:
                raise ValueError(f'Exact reviewed Section missing/ambiguous: {change["sectionId"]}')
            if change['elementId'] is None:
                tx.run('''CREATE (p:Procedure) SET p += $identity, p += $props
                    WITH p MATCH (s:Section {sectionId:$sid}) MERGE (p)-[:definedInSection]->(s)''',
                    identity=change['newIdentity'],props=change['properties'],sid=change['sectionId']).consume()
                continue
            if source_relation_unchanged(original[change['elementId']], change):
                # Preserve the exact existing relationship, including its properties.
                properties = dict(change['properties'])
                properties['procedureName' if change['confirmed'] else 'sourceUnitTitle'] = change['procedureName']
                tx.run('MATCH (p) WHERE elementId(p)=$id SET p += $props',
                    id=change['elementId'],props=properties).consume()
                continue
            # Relationship preimages are already durable in the outer journal.
            tx.run('MATCH (p)-[r]->() WHERE elementId(p)=$id AND type(r) IN $types DELETE r',
                id=change['elementId'],types=list(RELATION_TYPES)).consume()
            if change['confirmed']:
                tx.run('''MATCH (p),(s:Section {sectionId:$sid}) WHERE elementId(p)=$id
                    SET p:Procedure, p += $props, p.procedureName=$name
                    REMOVE p:SourceUnit, p.sourceUnitTitle
                    MERGE (p)-[:definedInSection]->(s)''',
                    id=change['elementId'],sid=change['sectionId'],props=change['properties'],name=change['procedureName']).consume()
            else:
                tx.run('''MATCH (p),(s:Section {sectionId:$sid}) WHERE elementId(p)=$id
                    SET p:SourceUnit, p += $props,
                        p.sourceUnitTitle=coalesce(p.procedureName,p.sourceUnitTitle)
                    REMOVE p:Procedure, p.procedureName
                    MERGE (p)-[:SOURCE_UNIT_IN_SECTION]->(s)''',
                    id=change['elementId'],sid=change['sectionId'],props=change['properties']).consume()
        after = snapshot(tx)
        if not {n['elementId'] for n in before}.issubset({n['elementId'] for n in after}) or len(after)!=len(before)+sum(c['elementId'] is None for c in changes):
            raise ValueError('Source-unit node identity changed; transaction rolled back.')
        if sum('Procedure' in n['labels'] for n in after) != sum(c['confirmed'] for c in changes):
            raise ValueError('Procedure type population mismatch; transaction rolled back.')
        tx.commit()
    return after


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True); parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    if args.out.exists():
        raise SystemExit('Use a new journal path; existing before images are immutable.')
    manifest_raw = MANIFEST.read_bytes()
    manifest = json.loads(manifest_raw)
    sha = hashlib.sha256(manifest_raw).hexdigest()
    report={'schema':1,'observedAtUtc':datetime.now(timezone.utc).isoformat(),
            'mode':'apply' if args.apply else 'read_only','manifestSha256':sha,'workingGroups':[]}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    for wg,cfg in RAN_CONFIGS.items():
        indexed=[(i,e) for i,e in enumerate(manifest['assessments']) if e['wg']==wg]
        verified=verify_sources(wg,[e for _,e in indexed])
        with get_neo4j(cfg) as driver,driver.session() as session:
            before=snapshot(session); changes=plan(wg,before,indexed,sha)
            group={'wg':wg,'sourceChunksVerified':verified,'before':before,'beforeSha256':digest(before),
                   'changes':changes,'committed':False}
            report['workingGroups'].append(group)
            # Flush the complete before image before the first mutation.
            write_text_atomic(args.out, json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n')
            if args.apply:
                after=apply_plan(session,before,changes)
                group.update(after=after,afterSha256=digest(after),committed=True)
            write_text_atomic(args.out, json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n')
            print(wg,'source units',len(before),'confirmed',sum(c['confirmed'] for c in changes),'source chunks',verified,flush=True)


if __name__=='__main__':
    main()
