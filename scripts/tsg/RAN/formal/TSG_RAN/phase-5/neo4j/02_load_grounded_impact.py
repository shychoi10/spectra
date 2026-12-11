#!/usr/bin/env python3
"""Journalled TSG_RAN topical-candidate loading with source fences and readback.

Spec: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md
Ontology: TRImpact candidateImpactsSpec; pending retrieval claims preserve source scores.
Cycle: source mapping -> qualified JSON-LD -> one transaction -> exact readback.
Usage: python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/02_load_grounded_impact.py [--dry-run]
LLM calls: zero. Source adoption is assessed separately from topical retrieval.
"""
from __future__ import annotations

__version__ = "2.0.0"

import argparse
import hashlib
import importlib.util
import json
from datetime import datetime, timezone
import logging
from pathlib import Path

from neo4j import GraphDatabase

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import require_verified_impacts  # noqa: E402

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis, review_artifacts  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
JSONLD_PATH = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "TSG_RAN" / "tr_grounded_impact.jsonld")

NEO4J_URI = axis.bolt_uri("TSG_RAN")
NEO4J_AUTH = credentials.neo4j_auth()


def _local(ref: str) -> str:
    """'tr:38.805' / 'spec:38.104' → '38.805' / '38.104'."""
    return reference_identifier(ref)


PARSER = Path(__file__).resolve().parents[1] / 'tr-parser'
sys.path.insert(0, str(PARSER))
from impact_evidence_contract import atomic_json, source_record, json_snapshot
from ontology.jsonld_context import canonical_document
_spec = importlib.util.spec_from_file_location('tsgran_qualified_generator', PARSER / '06_generate_grounded_jsonld.py')
_generator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_generator)
MAPPING_PATH = _generator.MAPPING_PATH


def load_jsonld():
    mapping, record = json_snapshot(PROJECT_ROOT, MAPPING_PATH)
    expected, _ = _generator.generate(mapping, record)
    expected = canonical_document({'@graph': expected}, wg='TSG_RAN')['@graph']
    graph = json.loads(JSONLD_PATH.read_text(encoding='utf-8'))['@graph']
    if graph != expected:
        raise ValueError('JSON-LD differs from the current source-bound pending candidate projection')
    return graph



def load_spec_hubs(session, graph: list):
    """영향 spec 추상 허브(specNumber-only). 7692엔 Phase-3 Spec 노드가 없으므로 여기서 MERGE."""
    specs = [n for n in graph if n.get("@type") == "Spec"]
    for sp in specs:
        session.run("""
            MERGE (s:Spec {specNumber: $specNumber})
            SET s.wg = $wg,
                s.isAbstractHub = true
        """, specNumber=sp["tdoc:specNumber"], wg=sp.get("tdoc:wg", ""))
    logger.info(f"  Spec 허브: {len(specs)}개")
    return specs


def load_trimpact_nodes(session, graph: list):
    """TRImpact 노드 + 관계(HAS_TR_IMPACT/IMPACT_OF_TR, CANDIDATE_IMPACTS_SPEC)."""
    require_verified_impacts(PROJECT_ROOT, "TSG_RAN", graph)
    impacts = [n for n in graph if n.get("@type") == "TRImpact"]
    n_tr_rel = 0
    n_spec_rel = 0
    for imp in impacts:
        tr_number = _local(imp["tdoc:impactOfTR"])
        spec_number = _local(imp["tdoc:candidateImpactsSpec"])
        session.run("""
            MERGE (ti:TRImpact {trImpactId: $trImpactId})
            SET ti.impactType = $impactType,
                ti.affectedSection = CASE WHEN $affectedSection <> '' THEN $affectedSection ELSE null END,
                ti.impactDescription = $impactDescription,
                ti.evidenceStatus = $evidenceStatus, ti.assessmentMethod = $assessmentMethod,
                ti.evidencePath = $evidencePath, ti.evidenceSha256 = $evidenceSha256,
                ti.evidenceLocator = $evidenceLocator
        """, trImpactId=imp["tdoc:trImpactId"],
             impactType=imp["tdoc:impactType"],
             affectedSection=imp.get("tdoc:affectedSection", "") or "",
             impactDescription=imp.get("tdoc:impactDescription", ""),
             evidenceStatus=imp["tdoc:evidenceStatus"], assessmentMethod=imp["tdoc:assessmentMethod"],
             evidencePath=imp["tdoc:evidencePath"], evidenceSha256=imp["tdoc:evidenceSha256"],
             evidenceLocator=imp["tdoc:evidenceLocator"])

        # TR ↔ TRImpact (TR은 01에서 이미 적재됨)
        res = session.run("""
            MATCH (tr:TechnicalReport {trNumber: $trNumber})
            MATCH (ti:TRImpact {trImpactId: $trImpactId})
            MERGE (tr)-[:HAS_TR_IMPACT]->(ti)
            MERGE (ti)-[:IMPACT_OF_TR]->(tr)
            RETURN count(tr) AS cnt
        """, trNumber=tr_number, trImpactId=imp["tdoc:trImpactId"]).single()
        n_tr_rel += res["cnt"]

        # TRImpact ↔ Spec 허브
        res = session.run("""
            MATCH (ti:TRImpact {trImpactId: $trImpactId})
            MATCH (sp:Spec {specNumber: $specNumber})
            MERGE (ti)-[:CANDIDATE_IMPACTS_SPEC]->(sp)
            RETURN count(sp) AS cnt
        """, trImpactId=imp["tdoc:trImpactId"], specNumber=spec_number).single()
        n_spec_rel += res["cnt"]

    logger.info(f"  TRImpact 노드: {len(impacts)}개")
    logger.info(f"  HAS_TR_IMPACT/IMPACT_OF_TR: {n_tr_rel}건 (TR 매칭)")
    logger.info(f"  CANDIDATE_IMPACTS_SPEC: {n_spec_rel}건 (Spec 매칭)")
    return impacts, n_tr_rel, n_spec_rel


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), default=str).encode()).hexdigest()


def snapshot(session):
    nodes = session.run("""MATCH (n) WHERE n:TRImpact OR n:Spec
        RETURN elementId(n) AS id,labels(n) AS labels,properties(n) AS properties ORDER BY id""").data()
    edges = session.run("""MATCH (a)-[r]->(b) WHERE a:TRImpact OR b:TRImpact
        RETURN elementId(r) AS id,elementId(a) AS source,elementId(b) AS target,
               type(r) AS type,properties(r) AS properties ORDER BY id""").data()
    return dict(nodes=nodes, edges=edges)


def verify(session, graph):
    impacts = [n for n in graph if n.get('@type') == 'TRImpact']
    expected = {n['tdoc:trImpactId']: n for n in impacts}
    actual = session.run("""MATCH (ti:TRImpact)
        OPTIONAL MATCH (ti)-[:IMPACT_OF_TR]->(tr:TechnicalReport)
        OPTIONAL MATCH (tr)-[:HAS_TR_IMPACT]->(ti)
        OPTIONAL MATCH (ti)-[:CANDIDATE_IMPACTS_SPEC]->(sp:Spec)
        RETURN ti.trImpactId AS id,properties(ti) AS properties,tr.trNumber AS tr,
               sp.specNumber AS spec,count(*) AS copies ORDER BY id""").data()
    if len(actual) != len(expected) or {r['id'] for r in actual} != set(expected):
        raise ValueError('Incomplete or duplicate topical candidate population')
    for have in actual:
        want = expected[have['id']]
        props = {k.removeprefix('tdoc:'):v for k,v in want.items() if k.startswith('tdoc:')
                 and k not in ('tdoc:impactOfTR','tdoc:candidateImpactsSpec')}
        if (have['tr'] != _local(want['tdoc:impactOfTR']) or
                have['spec'] != _local(want['tdoc:candidateImpactsSpec']) or have['copies'] != 1 or
                any(have['properties'].get(k) != v for k,v in props.items())):
            raise ValueError(f"Candidate readback mismatch: {have['id']}")
    illegal = session.run("""MATCH (a)-[r]->(b)
        WHERE (a:TRImpact OR b:TRImpact) AND type(r) IN
        ['IMPACTS_SPEC','SPEC_IMPACTED_BY','IMPACTS_SECTION','SECTION_IMPACTED_BY',
         'impactsSpec','specImpactedBy','impactsSection','sectionImpactedBy']
        RETURN count(r) AS count""").single()['count']
    counts = session.run("""MATCH (ti:TRImpact)
        RETURN count { (ti)-[:IMPACT_OF_TR]->() } AS owners,
               count { ()-[:HAS_TR_IMPACT]->(ti) } AS inverseOwners,
               count { (ti)-[:CANDIDATE_IMPACTS_SPEC]->() } AS targets""").data()
    if illegal or any(r != dict(owners=1,inverseOwners=1,targets=1) for r in counts):
        raise ValueError('Canonical causal edge or invalid candidate cardinality')
    return dict(candidates=len(expected), canonicalCausalRelations=0, readbackMismatches=0)


def reconcile(session, graph, before, source_sha):
    if fingerprint(snapshot(session)) != fingerprint(before):
        raise ValueError('Live TRImpact layer changed after its recovery snapshot')
    if source_record(PROJECT_ROOT,MAPPING_PATH)['sha256'] != source_sha or load_jsonld() != graph:
        raise ValueError('Source generation changed before transaction')
    wanted = {n['tdoc:trImpactId'] for n in graph if n.get('@type') == 'TRImpact'}
    current = {r['properties'].get('trImpactId') for r in before['nodes'] if 'TRImpact' in r['labels']}
    if current and current != wanted:
        raise ValueError('Existing population differs; explicit source reconciliation required')
    if any(n['properties'].get('impactType') != 'TopicalCandidate'
           for n in before['nodes'] if 'TRImpact' in n['labels']):
        raise ValueError('This loader owns TopicalCandidate records only')
    have_trs = {r['number'] for r in session.run('MATCH (tr:TechnicalReport) RETURN tr.trNumber AS number')}
    if not {_local(n['tdoc:impactOfTR']) for n in graph if n.get('@type') == 'TRImpact'}.issubset(have_trs):
        raise ValueError('Real TechnicalReport endpoint is absent')
    session.run("""MATCH (a)-[r]->(b) WHERE (a:TRImpact OR b:TRImpact)
        AND type(r) IN ['IMPACTS_SPEC','SPEC_IMPACTED_BY','IMPACTS_SECTION',
            'SECTION_IMPACTED_BY','impactsSpec','specImpactedBy','impactsSection',
            'sectionImpactedBy','CANDIDATE_IMPACTS_SPEC','candidateImpactsSpec',
            'HAS_TR_IMPACT','IMPACT_OF_TR'] DELETE r""").consume()
    load_spec_hubs(session,graph)
    load_trimpact_nodes(session,graph)
    result = verify(session,graph)
    if source_record(PROJECT_ROOT,MAPPING_PATH)['sha256'] != source_sha or load_jsonld() != graph:
        raise ValueError('Source generation changed during transaction')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run',action='store_true')
    args = parser.parse_args()
    graph = load_jsonld()
    source = source_record(PROJECT_ROOT,MAPPING_PATH)
    with GraphDatabase.driver(NEO4J_URI,auth=NEO4J_AUTH) as driver:
        with driver.session() as session:
            before = snapshot(session)
            report = dict(status='planned',source=source,candidates=sum(n.get('@type')=='TRImpact' for n in graph),
                          beforeSha256=fingerprint(before),apply=not args.dry_run)
            if not args.dry_run:
                stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
                directory = review_artifacts.review_run(PROJECT_ROOT, 'topical-impact', stamp, 'TSG_RAN')
                preimage = directory/'points.json'
                atomic_json(preimage,before)
                report['preimage'] = source_record(PROJECT_ROOT,preimage)
                report.update(session.execute_write(reconcile,graph,before,source['sha256']))
                report['status'] = 'verified'
                report['observedAt'] = datetime.now(timezone.utc).isoformat()
                atomic_json(directory/'reconciliation.json',report)
            print(json.dumps(report,ensure_ascii=False))


if __name__ == '__main__':
    main()
