#!/usr/bin/env python3
"""reconcile_agenda_placements.py — Reconcile source-qualified role and decision agendas.

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md.
Ontology: belongsTo (registration), reportedUnderAgenda (report), EvidenceAssertion.
Cycle: canonical source receipts -> complete live preimage -> transaction -> readback.
배경: report placement preserves reuse context without replacing registered membership.
사용: --out DIRECTORY [--include-authored] [--apply]; default is read-only planning.
LLM 호출: none. No vectors, source documents, or canonical files are changed.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

from docx import Document
from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
from common import axis, credentials
import docx_text

P1 = ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1'
P2 = ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-2/RAN1'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def atomic(path, data):
    import os
    import tempfile
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + '.',
                                         suffix='.tmp', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def durable(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2, default=str).encode() + b'\n')


def build_contract(include_authored=False):
    """Validate every retained placement quote before any live mutation."""
    names = [P1/'tdocs.jsonld', P1/'agenda_items.jsonld', P2/'summaries.jsonld',
             P2/'session_notes.jsonld', P2/'role_agenda_evidence.jsonld',
             ROOT/'ontology/schema/tdoc-ontology.ttl', ROOT/'ontology/schema/tdoc-ontology-shapes.ttl',
             Path(__file__), Path(docx_text.__file__)]
    from agenda_source_supplements import ledger_path, validated_records, _rule_paths
    agenda_ledger=ledger_path(ROOT,'RAN1')
    names += [agenda_ledger,*sorted(_rule_paths())]
    if include_authored:
        names += [P2 / ('resolutions_' + name + '.jsonld')
                  for name in ('agreements','conclusions','working_assumptions')]
    raw = {path: path.read_bytes() for path in names}
    fences = {str(path.relative_to(ROOT)):hashlib.sha256(body).hexdigest() for path,body in raw.items()}
    def graph(path): return json.loads(raw[path])['@graph']
    registered = {n['@id']:n['belongsTo'] for n in graph(P1/'tdocs.jsonld') if 'belongsTo' in n}
    agendas = {n['@id']:{'id':n['@id'], **{k.removeprefix('tdoc:'):v for k,v in n.items() if k.startswith('tdoc:')}}
               for n in graph(P1/'agenda_items.jsonld')}
    agenda_document=json.loads(raw[agenda_ledger])
    agenda_supplements=validated_records(ROOT,'RAN1',document=agenda_document)
    if any(row['id'] not in agendas for row in agenda_supplements):
        raise ValueError('Source-bound agenda closure is absent from canonical Phase-1')
    for name,expected in agenda_document.get('sourceInputs',{}).items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Supplement source input drift')
        fences[name]=expected
    roles = [*graph(P2/'summaries.jsonld'), *graph(P2/'session_notes.jsonld')]
    primaries, reported = {}, set()
    for row in roles:
        if row['agenda'] != registered.get(row['@id']):
            raise ValueError('Role primary agenda differs from actual Phase-1 registration')
        primaries[row['@id']] = row['agenda']
        if 'reportedUnderAgenda' in row:
            reported.add((row['@id'],row['reportedUnderAgenda']))
    nodes, edges, by_source, qualified = {}, set(), defaultdict(list), set()
    evidence = graph(P2/'role_agenda_evidence.jsonld')
    fragments = {row['@id']:row for row in evidence if row['@type']=='EvidenceFragment'}
    for row in evidence:
        label = row['@type']
        props = {k:v for k,v in row.items() if k not in
                 {'@id','@type','hasEvidence','assertionSubject','assertionObject'}}
        nodes[row['@id']] = {'labels':[label], 'properties':{'id':row['@id'],**props}}
        if label == 'EvidenceAssertion':
            if row['evidenceStatus']=='source_verified':
                qualified.add((row['assertionSubject'],row['assertionObject']))
            if row['assertionPredicateIRI'] != 'https://w3id.org/spectra#reportedUnderAgenda':
                raise ValueError('Unexpected role assertion predicate')
            edges.add((row['@id'],'ASSERTION_SUBJECT',row['assertionSubject']))
            edges.add((row['@id'],'ASSERTION_OBJECT',row['assertionObject']))
            if not row['hasEvidence']:
                raise ValueError('Role placement assertion has no source fragment')
            for fid in row['hasEvidence']:
                if fid not in fragments:
                    raise ValueError('Role assertion fragment is absent')
                edges.add((row['@id'],'HAS_EVIDENCE',fid))
        elif label == 'EvidenceFragment':
            by_source[row['evidencePath']].append(row)
        else:
            raise ValueError('Unexpected role evidence class')
    if reported != qualified:
        raise ValueError('Direct reported placements and source-verified assertions differ')
    # Re-derive the claim, not merely its quote bytes: an arbitrary real quote
    # cannot qualify a different agenda or a different document occurrence.
    producer=ROOT/'scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py'
    spec=importlib.util.spec_from_file_location('ran1_live_role_source_producer',producer)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    parsed_paths=sorted((ROOT/'ontology/output/tsg/RAN/formal/parsed_reports/RAN1').glob('RAN1_*.json'))
    reports=[]
    for path in parsed_paths:
        body=path.read_bytes(); fences[str(path.relative_to(ROOT))]=hashlib.sha256(body).hexdigest()
        report=json.loads(body); reports.append(report)
        source=ROOT/report['docx_path']
        fences[report['docx_path']]=hashlib.sha256(source.read_bytes()).hexdigest()
    placements=module.prepare_role_placements(reports)
    from role_agenda_evidence import evidence_document
    expected_evidence=evidence_document(placements.values(),module.CONTEXT)['@graph']
    if evidence!=expected_evidence:
        raise ValueError('Role evidence differs from the re-derived actual source placement contract')
    for path in [producer, ROOT/'scripts/tsg/RAN/formal/common/role_agenda_evidence.py',
                 *sorted((producer.parent.parent/'report-parser').glob('*.py'))]:
        fences[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    for path, rows in by_source.items():
        source=ROOT/path; body=source.read_bytes(); sha=hashlib.sha256(body).hexdigest()
        fences[path]=sha
        paragraphs=docx_text.body_paragraphs(Document(source))
        for row in rows:
            prefix='word/document.xml accepted body paragraph '
            if row['evidenceSha256'] != sha or not row['evidenceLocator'].startswith(prefix):
                raise ValueError('Role evidence source SHA/locator drift')
            index=int(row['evidenceLocator'][len(prefix):].split(';')[0])
            if docx_text.final_text(paragraphs[index]) != row['evidenceQuote']:
                raise ValueError('Role evidence quote differs from actual accepted source')
    edges.update((subject,'REPORTED_UNDER_AGENDA',obj) for subject,obj in reported)
    resolutions={}
    if include_authored:
        for path in names:
            if path.name.startswith('resolutions_'):
                for row in graph(path): resolutions[row['resolutionId']]=row['resolutionBelongsTo']
    return dict(fences=fences, parsedReportPaths=[path.relative_to(ROOT).as_posix() for path in parsed_paths],
                primaries=primaries, nodes=nodes, edges=sorted(edges),
                agendas=agendas, resolutions=resolutions, reportedCount=len(reported),
                agendaSupplementIds=sorted(row['id'] for row in agenda_supplements),
                assertionCount=sum(n['labels']==['EvidenceAssertion'] for n in nodes.values()))


def source_fence(contract):
    if 'parsedReportPaths' in contract:
        current = sorted(path.relative_to(ROOT).as_posix() for path in
            (ROOT/'ontology/output/tsg/RAN/formal/parsed_reports/RAN1').glob('RAN1_*.json'))
        if current != contract['parsedReportPaths']:
            raise ValueError('Parsed-report source list changed; rebuild the placement contract')
    for path,expected in contract['fences'].items():
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=expected:
            raise ValueError('Source/canonical/code generation drift: '+path)


def endpoint_bindings(tx, ids, agendas):
    rows=tx.run('''MATCH(n) WHERE n.id IN $ids OR
        (n:AgendaItem AND [n.meetingNumber,n.agendaNumber] IN $keys)
        RETURN elementId(n) AS element,labels(n) AS labels,properties(n) AS properties''',
        ids=sorted(ids),keys=[[agendas[i]['meetingNumber'],agendas[i]['agendaNumber']]
                             for i in ids if i in agendas]).data()
    groups=defaultdict(list)
    for row in rows:
        props=row['properties']; identity=props.get('id')
        if identity in agendas and identity in ids:
            expected=agendas[identity]
            if ('AgendaItem' not in row['labels'] or
                    (props.get('meetingNumber'),props.get('agendaNumber')) !=
                    (expected['meetingNumber'],expected['agendaNumber'])):
                raise ValueError('Agenda endpoint class/composite key disagrees with canonical Phase-1')
        if 'AgendaItem' in row['labels']:
            candidate='tdoc:agenda/'+str(props.get('meetingNumber'))+'-'+str(props.get('agendaNumber'))
            if candidate in ids:
                if identity not in (None,candidate): raise ValueError('Agenda composite identity disagrees with its IRI')
                identity=candidate
        if identity in ids: groups[identity].append(row)
    if any(len(rows)!=1 for rows in groups.values()): raise ValueError('Live endpoint identity is ambiguous')
    return {identity:rows[0] for identity,rows in groups.items()}


def full_snapshot(tx, elements):
    nodes=tx.run('''MATCH(n) WHERE elementId(n) IN $ids RETURN elementId(n) AS element,
        labels(n) AS labels,properties(n) AS properties ORDER BY element''',ids=elements).data()
    for row in nodes: row['labels'].sort()
    edges=tx.run('''MATCH(n)-[r]-(m) WHERE elementId(n) IN $ids WITH DISTINCT r
        RETURN elementId(r) AS element,elementId(startNode(r)) AS start,
        elementId(endNode(r)) AS end,type(r) AS type,properties(r) AS properties ORDER BY element''',ids=elements).data()
    return dict(nodes=nodes,edges=edges)


def check_reported_scope(snapshot, bindings, contract):
    """Preserve multiple qualified placements; review any extra source claim.

    This migration owns the complete canonical role-placement receipts for its
    selected Tdocs. A live status flag alone cannot qualify another agenda.
    Foreign edges are retained for review rather than silently deleted.
    """
    subjects={bindings[i]['element'] for i in contract.get('primaries', {})}
    allowed={(bindings[left]['element'],bindings[right]['element'])
             for left,rel,right in contract['edges'] if rel=='REPORTED_UNDER_AGENDA'
             and left in bindings and right in bindings}
    extra=[row for row in snapshot['edges'] if row['start'] in subjects
           and row['type']=='REPORTED_UNDER_AGENDA'
           and (row['start'],row['end']) not in allowed]
    if extra:
        raise ValueError('Existing reported agenda is outside the canonical qualified source scope; review required')


def prepare(tx,contract):
    desired_res=contract['resolutions']; resolution_rows=[]
    if desired_res:
        resolution_rows=tx.run('''MATCH(n:Resolution) WHERE n.resolutionId IN $ids
            OPTIONAL MATCH(n)-[:RESOLUTION_BELONGS_TO]->(a:AgendaItem)
            RETURN elementId(n) AS element,n.resolutionId AS id,collect(a.id) AS agendaIds,
              collect([a.meetingNumber,a.agendaNumber]) AS agendaKeys''',ids=sorted(desired_res)).data()
        groups=defaultdict(list)
        for row in resolution_rows: groups[row['id']].append(row)
        if set(groups)!=set(desired_res) or any(len(v)!=1 for v in groups.values()):
            raise ValueError('Authored resolution is absent/ambiguous')
    def actual_agendas(row):
        return set(row['agendaIds']) | {'tdoc:agenda/'+str(m)+'-'+str(a)
            for m,a in row['agendaKeys'] if m is not None and a is not None}
    changed_res={row['id']:row for row in resolution_rows
                 if actual_agendas(row)!={desired_res[row['id']]}}
    ids=set(contract['nodes'])|set(contract['primaries'])
    ids.update(contract.get('agendaSupplementIds',[]))
    ids.update(target for _,_,target in contract['edges'] if target.startswith('tdoc:agenda/'))
    ids.update(desired_res[id_] for id_ in changed_res)
    bindings=endpoint_bindings(tx,ids,contract['agendas'])
    creates={}
    for identity in ids-bindings.keys():
        if identity in contract['nodes']: creates[identity]=contract['nodes'][identity]
        elif identity in contract['agendas']:
            creates[identity]={'labels':['AgendaItem'],'properties':contract['agendas'][identity]}
        else: raise ValueError('Live source document endpoint is absent: '+identity)
    for identity,primary in contract['primaries'].items():
        if identity not in bindings or 'Tdoc' not in bindings[identity]['labels']:
            raise ValueError('Role source Tdoc identity is absent')
    primary_rows=tx.run('''MATCH(t:Tdoc) WHERE elementId(t) IN $ids
        OPTIONAL MATCH(t)-[:BELONGS_TO]->(a:AgendaItem)
        RETURN elementId(t) AS element,collect(a.id) AS agendas''',
        ids=[bindings[i]['element'] for i in contract['primaries']]).data()
    expected={bindings[i]['element']:a for i,a in contract['primaries'].items()}
    if any(set(row['agendas'])!={expected[row['element']]} for row in primary_rows):
        raise ValueError('Live primary BELONGS_TO differs from Phase-1; this tool preserves that relation')
    for identity,expected_node in contract['nodes'].items():
        if identity in bindings:
            current=bindings[identity]
            if not set(expected_node['labels'])<=set(current['labels']) or any(
                current['properties'].get(k)!=v for k,v in expected_node['properties'].items()):
                raise ValueError('Existing source assertion/fragment differs; explicit review required: '+identity)
    elements=sorted({bindings[i]['element'] for i in contract['primaries']}
                    |{bindings[i]['element'] for i in contract['nodes'] if i in bindings}
                    |{r['element'] for r in changed_res.values()})
    before=full_snapshot(tx,elements)
    check_reported_scope(before, bindings, contract)
    expected_edges=set(map(tuple,contract['edges']))
    reverse={row['element']:identity for identity,row in bindings.items()}
    for edge in before['edges']:
        left,right=reverse.get(edge['start']),reverse.get(edge['end'])
        if left in contract['nodes'] and edge['type'] in {'ASSERTION_SUBJECT','ASSERTION_OBJECT','HAS_EVIDENCE'}:
            if (left,edge['type'],right) not in expected_edges:
                raise ValueError('Existing managed assertion has a stale/foreign source endpoint')
    return dict(bindings=bindings,creates=creates,changedResolutions=changed_res,
                elements=elements,before=before)


def apply_transaction(tx,contract,plan):
    source_fence(contract)
    if digest(prepare(tx,contract))!=digest(plan): raise ValueError('Full live preimage/endpoint population drift')
    for labels in (['AgendaItem'],['EvidenceAssertion'],['EvidenceFragment']):
        rows=[{'props':node['properties']} for node in plan['creates'].values() if node['labels']==labels]
        if rows:
            count=tx.run('UNWIND $rows AS row CREATE(n:'+labels[0]+') SET n=row.props RETURN count(n) AS n',rows=rows).single()['n']
            if count!=len(rows): raise ValueError('Created source-node cardinality differs')
    ids=set(plan['bindings'])|set(plan['creates'])
    bindings=endpoint_bindings(tx,ids,contract['agendas'])
    if set(bindings)!=ids: raise ValueError('New source endpoint identity readback failed')
    grouped=defaultdict(list)
    for left,rel,right in contract['edges']:
        grouped[rel].append({'left':bindings[left]['element'],'right':bindings[right]['element']})
    for rel,rows in grouped.items():
        count=tx.run('UNWIND $rows AS row MATCH(a),(b) WHERE elementId(a)=row.left AND elementId(b)=row.right '
                     'MERGE(a)-[r:'+rel+']->(b) RETURN count(r) AS n',rows=rows).single()['n']
        if count!=len(rows): raise ValueError('Qualified relation readback cardinality differs')
    resolution_updates=[{'left':row['element'],'right':bindings[contract['resolutions'][id_]]['element']}
                        for id_,row in plan['changedResolutions'].items()]
    if resolution_updates:
        count=tx.run('''UNWIND $rows AS row MATCH(n:Resolution),(a:AgendaItem)
          WHERE elementId(n)=row.left AND elementId(a)=row.right
          OPTIONAL MATCH(n)-[old:RESOLUTION_BELONGS_TO]->() DELETE old
          MERGE(n)-[:RESOLUTION_BELONGS_TO]->(a) RETURN count(DISTINCT n) AS n''',
          rows=resolution_updates).single()['n']
        if count!=len(resolution_updates): raise ValueError('Authored resolution exact agenda write failed')
    after=full_snapshot(tx,plan['elements']+[bindings[i]['element'] for i in plan['creates']])
    check_reported_scope(after, bindings, contract)
    before_nodes={n['element']:n for n in plan['before']['nodes']}; after_nodes={n['element']:n for n in after['nodes']}
    if any(after_nodes.get(e)!=n for e,n in before_nodes.items()):
        raise ValueError('An existing live node property/label changed')
    old_edges={r['element']:r for r in plan['before']['edges']}; new_edges={r['element']:r for r in after['edges']}
    changed_elements={r['element'] for r in plan['changedResolutions'].values()}
    for e,row in old_edges.items():
        if row['start'] in changed_elements and row['type']=='RESOLUTION_BELONGS_TO': continue
        if new_edges.get(e)!=row: raise ValueError('An unrelated incident relationship changed')
    keys={(r['start'],r['type'],r['end']) for r in after['edges']}
    for left,rel,right in contract['edges']:
        if (bindings[left]['element'],rel,bindings[right]['element']) not in keys:
            raise ValueError('Qualified source relationship is absent after write')
    for id_,row in plan['changedResolutions'].items():
        actual={r['end'] for r in after['edges'] if r['start']==row['element'] and r['type']=='RESOLUTION_BELONGS_TO'}
        if actual!={bindings[contract['resolutions'][id_]]['element']}:
            raise ValueError('Authored agenda is not the exact unique canonical target')
    for identity,node in plan['creates'].items():
        actual=after_nodes[bindings[identity]['element']]
        if actual['properties']!=node['properties'] or set(actual['labels'])!=set(node['labels']):
            raise ValueError('Created source-node exact property/label mismatch')
    source_fence(contract)
    return after


def reconcile(root=ROOT, *, session, out, apply=False, include_authored=False):
    if Path(root)!=ROOT: raise ValueError('This RAN1 source tool requires its repository root')
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    contract=build_contract(include_authored)
    source_fence(contract)
    plan=session.execute_read(prepare,contract)
    atomic(out/'live_preimage.json.gz',gzip.compress(json.dumps(plan,ensure_ascii=False,default=str).encode(),mtime=0))
    durable(out/'source_generation.json',contract['fences'])
    status={'status':'read_only_plan','sourceGeneration':digest(contract['fences']),
            'reportedPairs':contract['reportedCount'],'assertions':contract['assertionCount'],
            'newNodeClasses':dict(__import__('collections').Counter(n['labels'][0] for n in plan['creates'].values())),
            'authoredAgendasChanged':len(plan['changedResolutions']), 'beforeDigest':digest(plan)}
    durable(out/'status.json',status)
    if apply:
        status['status']='transaction_started'; durable(out/'status.json',status)
        try:
            after=session.execute_write(apply_transaction,contract,plan)
        except BaseException:
            status['status']='transaction_failed_or_rolled_back'; durable(out/'status.json',status); raise
        atomic(out/'live_readback.json.gz',gzip.compress(json.dumps(after,ensure_ascii=False,default=str).encode(),mtime=0))
        source_fence(contract)
        status.update(status='complete',afterDigest=digest(after),
                      existingNodePropertiesLabelsPreserved=True,unrelatedIncidentRelationshipsPreserved=True)
        durable(out/'status.json',status)
    return status


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--include-authored',action='store_true')
    args=parser.parse_args(argv)
    with GraphDatabase.driver(axis.bolt_uri('RAN1'),auth=credentials.neo4j_auth(),notifications_min_severity='OFF') as driver:
        with driver.session(default_access_mode=WRITE_ACCESS if args.apply else READ_ACCESS) as session:
            print(json.dumps(reconcile(session=session,out=args.out,apply=args.apply,
                                       include_authored=args.include_authored),ensure_ascii=False))


if __name__=='__main__': main()
