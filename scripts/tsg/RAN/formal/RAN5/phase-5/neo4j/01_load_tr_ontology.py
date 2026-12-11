#!/usr/bin/env python3
"""
RAN5 Phase-5 Step-2: TR Ontology Neo4j 적재
입력: ontology/output/tsg/RAN/formal/parsed_tr/RAN5/{tr_documents.json, tr_impacts.json}
출력: Neo4j RAN5 (bolt://localhost:7691)

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 적재한다.
LLM 호출: 없음.
"""
import json
import os
import re
from pathlib import Path
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, load_assessed_impact_nodes, link_assessed_impact_targets, load_study_assertions  # noqa: E402

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
PARSED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN5"
TR_PATH = PARSED_DIR / "tr_documents.json"
IMPACT_PATH = PARSED_DIR / "tr_impacts.json"

from common.operation_targets import child_neo4j_uri  # noqa: E402

NEO4J_URI = child_neo4j_uri("RAN5", axis.bolt_uri("RAN5"))
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


def create_indexes(session):
    session.run("CREATE INDEX IF NOT EXISTS FOR (tr:TechnicalReport) ON (tr.trNumber)")
    session.run("CREATE INDEX IF NOT EXISTS FOR (imp:TRImpact) ON (imp.trImpactId)")
    print("  Indexes created")


def load_tr_nodes(session, trs: list) -> int:
    for tr in trs:
        session.run("""
            MERGE (tr:TechnicalReport {trNumber: $trNumber})
            SET tr.trVersion = $trVersion,
                tr.trTitle = $trTitle,
                tr.trStatus = $trStatus,
                tr.scope = $scope,
                tr.conclusions = $conclusions,
                tr.studyItemRpNumber = $studyItemRpNumber,
                tr.workItemRpNumber = $workItemRpNumber
        """, trNumber=tr["trNumber"], trVersion=tr["trVersion"],
             trTitle=tr["trTitle"], trStatus=tr["trStatus"],
             scope=tr.get("scope"), conclusions=tr.get("conclusions"),
             studyItemRpNumber=tr.get("studyItemRpNumber"),
             workItemRpNumber=tr.get("workItemRpNumber"))
    return len(trs)


def load_impact_nodes(session, impacts: list) -> int:
    """Persist reviewed and pending assertion records with their evidence state."""
    count = load_assessed_impact_nodes(session, PROJECT_ROOT, "RAN5", impacts)
    return count



def create_has_tr_impact(session, impacts: list) -> int:
    count = 0
    for imp in impacts:
        count += session.run("""
            MATCH (tr:TechnicalReport {trNumber: $trNumber})
            MATCH (imp:TRImpact {trImpactId: $impactId})
            MERGE (tr)-[:HAS_TR_IMPACT]->(imp)
            MERGE (imp)-[:IMPACT_OF_TR]->(tr)
            RETURN count(*) AS cnt
        """, trNumber=imp["trNumber"], impactId=imp["trImpactId"]).single()["cnt"]
    return count


def create_impacts_spec(session, impacts: list) -> int:
    """Link verified causal targets and explicit candidate targets separately."""
    return link_assessed_impact_targets(session, PROJECT_ROOT, "RAN5", impacts, target="spec")



def create_target_release(session, trs: list) -> int:
    """TARGET_RELEASE 관계: TechnicalReport → Release

    Release 는 Phase-1 loader(`MERGE (r:Release {id: item['@id']})`)와 같은 `id` 로 찾는다.
    이름으로 MERGE 하면 Phase-1 에 없는 Release 가 `id` 없이 생긴다. `Rel-NN` 꼴이 아닌 값은 잇지 않는다.
    유효한 Release와 선택 TR을 확인한 다음 그 TR의 이전 TARGET_RELEASE만 제거한다.
    """
    count = 0
    for tr in trs:
        rel_name = tr.get("targetRelease")
        if not rel_name or not re.fullmatch(r"Rel-\d+", rel_name):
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
        """, releaseId=f"tdoc:release/{rel_name.replace('-', '_')}", releaseName=rel_name, trNumber=tr["trNumber"]).single()["cnt"]
    return count


def create_references_tr(session, trs: list) -> int:
    count = 0
    for tr in trs:
        for ref in tr.get("referencesTR", []):
            count += session.run("""
                MATCH (src:TechnicalReport {trNumber: $srcNumber})
                MATCH (tgt:TechnicalReport {trNumber: $tgtNumber})
                WHERE src <> tgt
                MERGE (src)-[:REFERENCES_TR]->(tgt)
                MERGE (tgt)-[:REFERENCED_BY_TR]->(src)
                RETURN count(*) AS cnt
            """, srcNumber=tr["trNumber"], tgtNumber=ref).single()["cnt"]
    return count


def verify(session):
    print("\n--- Verification ---")
    checks = [
        ("TechnicalReport", "MATCH (tr:TechnicalReport) RETURN count(tr) AS cnt"),
        ("TRImpact", "MATCH (imp:TRImpact) RETURN count(imp) AS cnt"),
        ("HAS_TR_IMPACT", "MATCH ()-[:HAS_TR_IMPACT]->() RETURN count(*) AS cnt"),
        ("IMPACT_OF_TR", "MATCH ()-[:IMPACT_OF_TR]->() RETURN count(*) AS cnt"),
        ("IMPACTS_SPEC", "MATCH ()-[:IMPACTS_SPEC]->() RETURN count(*) AS cnt"),
        ("SPEC_IMPACTED_BY", "MATCH ()-[:SPEC_IMPACTED_BY]->() RETURN count(*) AS cnt"),
        ("TARGET_RELEASE (TR)", "MATCH (:TechnicalReport)-[:TARGET_RELEASE]->() RETURN count(*) AS cnt"),
        ("REFERENCES_TR", "MATCH ()-[:REFERENCES_TR]->() RETURN count(*) AS cnt"),
        ("TRs with pending NoChange assertions", """
            MATCH (tr:TechnicalReport)-[:HAS_TR_IMPACT]->(imp:TRImpact)
            WHERE imp.impactType = 'NoChange' AND imp.evidenceStatus = 'pending'
            RETURN count(DISTINCT tr) AS cnt
        """),
    ]
    for label, cypher in checks:
        result = session.run(cypher).single()
        print(f"  {label}: {result['cnt']}")


def main():
    print("=" * 60)
    print("RAN5 Phase-5 Step-2: Neo4j Loading")
    print("=" * 60)

    with open(TR_PATH, encoding="utf-8") as f:
        trs = json.load(f)
    with open(IMPACT_PATH, encoding="utf-8") as f:
        impacts = json.load(f)
    print(f"TR documents: {len(trs)}")
    print(f"TR impacts: {len(impacts)}")

    if not isinstance(trs, list) or not trs:
        raise ValueError("Selected TR input requires a non-empty report list")
    assess_impacts(PROJECT_ROOT, "RAN5", impacts)
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD),
                                  max_connection_pool_size=1)

    try:
        driver.verify_connectivity()
        with driver.session() as session:
            create_indexes(session)
            with session.begin_transaction() as tx:
                load_tr_nodes(tx, trs)
                load_impact_nodes(tx, impacts)
                if create_has_tr_impact(tx, impacts) != len(impacts):
                    raise RuntimeError("HAS_TR_IMPACT endpoints do not cover the selected assertion records")
                create_impacts_spec(tx, impacts)
                expected_releases = sum(bool(re.fullmatch(r"Rel-\d+", tr.get("targetRelease") or "")) for tr in trs)
                if create_target_release(tx, trs) != expected_releases:
                    raise RuntimeError("TARGET_RELEASE endpoints do not cover the selected reports")
                create_references_tr(tx, trs)
                verify(tx)
                tx.commit()
    finally:
        driver.close()
    print("\nDone!")


if __name__ == "__main__":
    main()
