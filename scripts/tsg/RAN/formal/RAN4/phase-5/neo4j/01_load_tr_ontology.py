#!/usr/bin/env python3
"""
Phase-5 Step-2: RAN4 TR Ontology Neo4j 적재
# step2_neo4j_loading.md '개요' — JSON-LD → Neo4j (bolt://localhost:7690)

입력: ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld
출력: Neo4j RAN4 (bolt://localhost:7690)
관계: HAS_TR_IMPACT · IMPACTS_SPEC · TARGET_RELEASE · REFERENCES_TR
      + 역관계 IMPACT_OF_TR · SPEC_IMPACTED_BY · REFERENCED_BY_TR (owl:inverseOf 를 간선으로 저장, RAN1 과 같은 방식)

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 적재한다.
LLM 호출: 없음.
"""
import json, os, re
from pathlib import Path
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, load_assessed_impact_nodes, link_assessed_impact_targets, load_study_assertions  # noqa: E402

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
JSONLD_PATH = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN4" / "tr_ontology.jsonld"

from common.operation_targets import child_neo4j_uri  # noqa: E402

NEO4J_URI = child_neo4j_uri("RAN4", axis.bolt_uri("RAN4"))
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


def load_jsonld() -> dict:
    with open(JSONLD_PATH, encoding="utf-8") as f:
        return json.load(f)


def create_indexes(session):
    """step2_neo4j_loading.md '인덱스' — 인덱스 생성"""
    session.run("CREATE INDEX IF NOT EXISTS FOR (tr:TechnicalReport) ON (tr.trNumber)")
    session.run("CREATE INDEX IF NOT EXISTS FOR (imp:TRImpact) ON (imp.trImpactId)")
    print("  Indexes created")


def load_tr_nodes(session, graph: list) -> int:
    """TechnicalReport 노드 MERGE"""
    trs = [n for n in graph if n['@type'] == 'TechnicalReport']
    for tr in trs:
        session.run('\n            MERGE (tr:TechnicalReport {trNumber: $trNumber})\n            SET tr.trVersion = $trVersion,\n                tr.trTitle = $trTitle,\n                tr.trStatus = $trStatus,\n                tr.scope = $scope,\n                tr.conclusions = $conclusions,\n                tr.studyItemRpNumber = $studyItemRpNumber,\n                tr.workItemRpNumber = $workItemRpNumber\n        ', trNumber=tr['trNumber'], trVersion=tr['trVersion'], trTitle=tr['trTitle'], trStatus=tr['trStatus'], scope=tr.get('scope'), conclusions=tr.get('conclusions'), studyItemRpNumber=tr.get('studyItemRpNumber'), workItemRpNumber=tr.get('workItemRpNumber'))
    return len(trs)


def load_impact_nodes(session, graph: list) -> int:
    """Persist reviewed and pending assertion records with their evidence state."""
    count = load_assessed_impact_nodes(session, PROJECT_ROOT, "RAN4", graph)
    return count



def create_has_tr_impact(session, graph: list) -> int:
    """HAS_TR_IMPACT 관계: TechnicalReport → TRImpact + 역관계 IMPACT_OF_TR"""
    count = 0
    trs = [n for n in graph if n['@type'] == 'TechnicalReport']
    for tr in trs:
        for imp_ref in tr.get('hasTRImpact', []):
            impact_id = imp_ref['@id'].replace('impact:', '')
            count += session.run('\n                MATCH (tr:TechnicalReport {trNumber: $trNumber})\n                MATCH (imp:TRImpact {trImpactId: $impactId})\n                MERGE (tr)-[:HAS_TR_IMPACT]->(imp)\n                MERGE (imp)-[:IMPACT_OF_TR]->(tr)\n                RETURN count(*) AS cnt\n            ', trNumber=tr['trNumber'], impactId=impact_id).single()['cnt']
    return count


def create_impacts_spec(session, graph: list) -> int:
    """Link verified causal targets and explicit candidate targets separately."""
    return link_assessed_impact_targets(session, PROJECT_ROOT, "RAN4", graph, target="spec")



def create_target_release(session, graph: list) -> int:
    """TARGET_RELEASE 관계: TechnicalReport → Release

    Release 는 Phase-1 loader(`MERGE (r:Release {id: item['@id']})`)와 같은 `id` 로 찾는다.
    이름으로 MERGE 하면 Phase-1 에 없는 Release 가 `id` 없이 생긴다. `Rel-NN` 꼴이 아닌 값은 잇지 않는다.
    유효한 Release와 선택 TR을 확인한 다음 그 TR의 이전 TARGET_RELEASE만 제거한다.
    """
    count = 0
    trs = [n for n in graph if n['@type'] == 'TechnicalReport']
    for tr in trs:
        rel_ref = tr.get('targetRelease', {})
        if not rel_ref:
            continue
        rel_name = reference_identifier(rel_ref)
        if not re.fullmatch('Rel-\\d+', rel_name):
            continue
        count += session.run("""
            MERGE (r:Release {id: $releaseId})
            ON CREATE SET r.releaseName = $releaseName
            WITH r
            MATCH (tr:TechnicalReport {trNumber: $trNumber})
            OPTIONAL MATCH (tr)-[previous:TARGET_RELEASE]->(previousRelease)
            WHERE previousRelease <> r
            DELETE previous
            WITH DISTINCT tr, r
            MERGE (tr)-[:TARGET_RELEASE]->(r)
            RETURN count(*) AS cnt
        """, releaseId=f"tdoc:release/{rel_name.replace('-', '_')}",
            releaseName=rel_name, trNumber=tr['trNumber']).single()['cnt']
    return count


def create_references_tr(session, graph: list) -> int:
    """REFERENCES_TR 관계: TechnicalReport → TechnicalReport + 역관계 REFERENCED_BY_TR"""
    count = 0
    trs = [n for n in graph if n['@type'] == 'TechnicalReport']
    for tr in trs:
        for ref in tr.get('referencesTR', []):
            ref_num = ref['@id'].replace('tr:', '')
            count += session.run('\n                MATCH (src:TechnicalReport {trNumber: $srcNumber})\n                MATCH (tgt:TechnicalReport {trNumber: $tgtNumber})\n                WHERE src <> tgt\n                MERGE (src)-[:REFERENCES_TR]->(tgt)\n                MERGE (tgt)-[:REFERENCED_BY_TR]->(src)\n                RETURN count(*) AS cnt\n            ', srcNumber=tr['trNumber'], tgtNumber=ref_num).single()['cnt']
    return count


def verify(session):
    """적재 검증"""
    print("\n--- Verification ---")
    checks = [
        ("TechnicalReport nodes", "MATCH (tr:TechnicalReport) RETURN count(tr) AS cnt"),
        ("TRImpact nodes", "MATCH (imp:TRImpact) RETURN count(imp) AS cnt"),
        ("HAS_TR_IMPACT rels", "MATCH ()-[:HAS_TR_IMPACT]->() RETURN count(*) AS cnt"),
        ("IMPACT_OF_TR rels", "MATCH ()-[:IMPACT_OF_TR]->() RETURN count(*) AS cnt"),
        ("IMPACTS_SPEC rels", "MATCH ()-[:IMPACTS_SPEC]->() RETURN count(*) AS cnt"),
        ("SPEC_IMPACTED_BY rels", "MATCH ()-[:SPEC_IMPACTED_BY]->() RETURN count(*) AS cnt"),
        ("TARGET_RELEASE rels", "MATCH (:TechnicalReport)-[:TARGET_RELEASE]->() RETURN count(*) AS cnt"),
        ("REFERENCES_TR rels", "MATCH ()-[:REFERENCES_TR]->() RETURN count(*) AS cnt"),
        ("REFERENCED_BY_TR rels", "MATCH ()-[:REFERENCED_BY_TR]->() RETURN count(*) AS cnt"),
        ("TRs without assertion records", """
            MATCH (tr:TechnicalReport)
            WHERE NOT (tr)-[:HAS_TR_IMPACT]->()
            RETURN count(tr) AS cnt
        """),
    ]
    for label, cypher in checks:
        result = session.run(cypher).single()
        print(f"  {label}: {result['cnt']}")


def main():
    print("=" * 60)
    print("RAN4 Phase-5 Step-2: Neo4j Loading")
    print("=" * 60)

    data = load_jsonld()
    graph = data["@graph"]
    if not isinstance(graph, list) or not any(isinstance(n, dict) and n.get("@type") == "TechnicalReport" for n in graph):
        raise ValueError("Selected TR input requires a nonempty TechnicalReport graph")
    print(f"JSON-LD nodes: {len(graph)}")

    assess_impacts(PROJECT_ROOT, "RAN4", graph)
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD),
                                  max_connection_pool_size=1)

    try:
        with driver.session() as session:
            create_indexes(session)
            with session.begin_transaction() as tx:
                tr_cnt = load_tr_nodes(tx, graph)
                imp_cnt = load_impact_nodes(tx, graph)
                expected_impacts = sum(len(n.get("hasTRImpact", [])) for n in graph
                                       if n.get("@type") == "TechnicalReport")
                hti = create_has_tr_impact(tx, graph)
                if hti != expected_impacts:
                    raise RuntimeError("HAS_TR_IMPACT endpoints differ from selected input")
                isp = create_impacts_spec(tx, graph)
                expected_releases = sum(n.get("@type") == "TechnicalReport"
                    and bool(re.fullmatch(r"Rel-\d+", reference_identifier(n.get("targetRelease", "")) or ""))
                    for n in graph)
                trl = create_target_release(tx, graph)
                if trl != expected_releases:
                    raise RuntimeError("TARGET_RELEASE endpoints differ from selected input")
                # References to reports outside the selected corpus remain best-effort.
                ref = create_references_tr(tx, graph)
                verify(tx)
                tx.commit()
                print(f"TechnicalReport={tr_cnt}, TRImpact={imp_cnt}, HAS_TR_IMPACT={hti}, "
                      f"IMPACTS_SPEC={isp}, TARGET_RELEASE={trl}, REFERENCES_TR={ref}")
    finally:
        driver.close()
    print("\nDone!")


if __name__ == "__main__":
    main()
