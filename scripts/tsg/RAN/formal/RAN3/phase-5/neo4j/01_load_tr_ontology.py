#!/usr/bin/env python3
"""
RAN3 Phase-5 Step 2-1: Neo4j 적재
- TechnicalReport 노드 생성
- TRImpact 노드 생성
- 관계 생성: HAS_TR_IMPACT, IMPACTS_SPEC, TARGET_RELEASE, REFERENCES_TR
  + 역관계 IMPACT_OF_TR, SPEC_IMPACTED_BY, REFERENCED_BY_TR (owl:inverseOf 를 간선으로 저장, RAN1 과 같은 방식)
- Cross-Reference: Spec MERGE (Phase-1 존재 시 재사용, 없으면 생성)

Spec 참조: docs/tsg/RAN/formal/RAN3/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §8~§10

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 적재한다.
LLM 호출: 없음.
"""

import json
import re
import logging
from pathlib import Path
from neo4j import GraphDatabase

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, load_assessed_impact_nodes, link_assessed_impact_targets, load_study_assertions  # noqa: E402

import sys
# 공통 credentials 모듈이 저장소 루트의 `.env`에서 자격증명을 읽는다.
# 이 적재기에는 별도의 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
JSONLD_PATH = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN3" / "tr_ontology.jsonld"

from common.operation_targets import child_neo4j_uri  # noqa: E402

NEO4J_URI = child_neo4j_uri("RAN3", axis.bolt_uri("RAN3"))
NEO4J_AUTH = credentials.neo4j_auth()


def load_jsonld() -> dict:
    with open(JSONLD_PATH, encoding='utf-8') as f:
        return json.load(f)


def create_indexes(session):
    """인덱스 생성"""
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (tr:TechnicalReport) ON (tr.trNumber)",
        "CREATE INDEX IF NOT EXISTS FOR (imp:TRImpact) ON (imp.trImpactId)",
    ]
    for idx in indexes:
        session.run(idx)
    logger.info(f"  인덱스 생성: {len(indexes)}개")


def load_tr_nodes(session, graph: list):
    """Spec §7 §6: TechnicalReport 노드 생성"""
    trs = [n for n in graph if n.get("@type") == "TechnicalReport"]
    for tr in trs:
        params = {
            "trNumber": tr["tdoc:trNumber"],
            "trVersion": tr["tdoc:trVersion"],
            "trTitle": tr["tdoc:trTitle"],
            "trStatus": tr["tdoc:trStatus"],
            "scope": tr.get("tdoc:scope"),
            "conclusions": tr.get("tdoc:conclusions"),
        }
        query = """
            MERGE (tr:TechnicalReport {trNumber: $trNumber})
            SET tr.trVersion = $trVersion,
                tr.trTitle = $trTitle,
                tr.trStatus = $trStatus,
                tr.scope = $scope,
                tr.conclusions = $conclusions
        """
        for field in ("studyItemRpNumber", "workItemRpNumber"):
            rp_number = tr.get(f"tdoc:{field}")
            # 파서가 확정하지 못해 생략한 두 속성은 이전 적재 값도 제거한다.
            params[field] = (rp_number if isinstance(rp_number, str)
                             and re.fullmatch(r"RP-\d{6}", rp_number) else None)
            query += f"\n SET tr.{field} = ${field}"
        session.run(query, **params)
    logger.info(f"  TechnicalReport 노드: {len(trs)}개")
    return trs


def load_impact_nodes(session, graph: list):
    """검토 완료 및 검토 대기 주장을 근거 상태와 함께 저장한다."""
    count = load_assessed_impact_nodes(session, PROJECT_ROOT, "RAN3", graph)
    return count



def create_has_tr_impact(session, graph: list):
    """Spec §7 §9: HAS_TR_IMPACT 관계 (TR → TRImpact) + 역관계 IMPACT_OF_TR"""
    impacts = [n for n in graph if n.get("@type") == "TRImpact"]
    count = 0
    for imp in impacts:
        tr_number = reference_identifier(imp["tdoc:impactOfTR"])
        count += session.run("""
            MATCH (tr:TechnicalReport {trNumber: $trNumber})
            MATCH (imp:TRImpact {trImpactId: $impactId})
            MERGE (tr)-[:HAS_TR_IMPACT]->(imp)
            MERGE (imp)-[:IMPACT_OF_TR]->(tr)
            RETURN count(*) AS cnt
        """, trNumber=tr_number, impactId=imp["tdoc:trImpactId"]).single()["cnt"]
    logger.info(f"  HAS_TR_IMPACT: {count}건")
    return count


def create_impacts_spec(session, graph: list):
    """검증된 인과 대상과 검토 대기 후보 대상을 구분해 연결한다."""
    return link_assessed_impact_targets(session, PROJECT_ROOT, "RAN3", graph, target="spec")



def create_target_release(session, graph: list):
    """Spec §7 §9: TARGET_RELEASE 관계 (TR → Release)

    Release 는 Phase-1 loader(`MERGE (r:Release {id: item['@id']})`)와 같은 `id` 로 찾는다.
    이름으로 MERGE 하면 Phase-1 에 없는 Release 가 `id` 없이 생기고, 뒤에 Phase-1 이 그
    Release를 적재할 때 중복 노드가 생성된다. `Rel-NN` 형식이 아닌 값(파서의 `unknown`)은
    유효한 Release 이름으로 처리하지 않는다.
    유효한 Release와 선택 TR을 확인한 다음 그 TR의 이전 TARGET_RELEASE만 제거한다.
    """
    trs = [n for n in graph if n.get("@type") == "TechnicalReport"]
    count = 0
    for tr in trs:
        release_name = reference_identifier(tr["tdoc:targetRelease"])
        if not release_name or not re.fullmatch(r"Rel-\d+", release_name):
            logger.warning(f"  TARGET_RELEASE 건너뜀: {tr['tdoc:trNumber']} targetRelease={release_name!r}")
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
        """, releaseId=f"tdoc:release/{release_name.replace('-', '_')}",
            releaseName=release_name, trNumber=tr["tdoc:trNumber"]).single()["cnt"]
    logger.info(f"  TARGET_RELEASE: {count}건")
    return count


def create_references_tr(session, graph: list):
    """Spec §7 §9: REFERENCES_TR 관계 (TR → TR) + 역관계 REFERENCED_BY_TR. 자기 자신은 잇지 않는다."""
    trs = [n for n in graph if n.get("@type") == "TechnicalReport"]
    count = 0
    for tr in trs:
        for ref in tr.get("tdoc:referencesTR", []):
            count += session.run("""
                MATCH (src:TechnicalReport {trNumber: $src})
                MATCH (tgt:TechnicalReport {trNumber: $tgt})
                WHERE src <> tgt
                MERGE (src)-[:REFERENCES_TR]->(tgt)
                MERGE (tgt)-[:REFERENCED_BY_TR]->(src)
                RETURN count(*) AS cnt
            """, src=tr["tdoc:trNumber"], tgt=reference_identifier(ref)).single()["cnt"]
    logger.info(f"  REFERENCES_TR: {count}건")
    return count


def verify(session):
    """Spec §7 §10: 검증"""
    checks = {
        "TechnicalReport": "MATCH (tr:TechnicalReport) RETURN count(tr) AS cnt",
        "TRImpact": "MATCH (imp:TRImpact) RETURN count(imp) AS cnt",
        "HAS_TR_IMPACT": "MATCH ()-[r:HAS_TR_IMPACT]->() RETURN count(r) AS cnt",
        "IMPACT_OF_TR": "MATCH ()-[r:IMPACT_OF_TR]->() RETURN count(r) AS cnt",
        "IMPACTS_SPEC": "MATCH ()-[r:IMPACTS_SPEC]->() RETURN count(r) AS cnt",
        "SPEC_IMPACTED_BY": "MATCH ()-[r:SPEC_IMPACTED_BY]->() RETURN count(r) AS cnt",
        "REFERENCES_TR": "MATCH ()-[r:REFERENCES_TR]->() RETURN count(r) AS cnt",
        "REFERENCED_BY_TR": "MATCH ()-[r:REFERENCED_BY_TR]->() RETURN count(r) AS cnt",
        "TARGET_RELEASE (TR only)":
            "MATCH (tr:TechnicalReport)-[r:TARGET_RELEASE]->() RETURN count(r) AS cnt",
        "TR without assertion records (HAS_TR_IMPACT=0)":
            "MATCH (tr:TechnicalReport) WHERE NOT EXISTS { MATCH (tr)-[:HAS_TR_IMPACT]->() } RETURN count(tr) AS cnt",
    }

    logger.info("")
    logger.info("=" * 60)
    logger.info("적재 검증")
    logger.info("=" * 60)
    for label, query in checks.items():
        cnt = session.run(query).single()["cnt"]
        logger.info(f"  {label}: {cnt}")


def main():
    logger.info("=" * 60)
    logger.info("RAN3 Phase-5 Step 2-1: Neo4j 적재 시작")
    logger.info("=" * 60)

    data = load_jsonld()
    graph = data["@graph"]
    if not isinstance(graph, list) or not any(isinstance(n, dict) and n.get("@type") == "TechnicalReport" for n in graph):
        raise ValueError("Selected TR input requires a non-empty TechnicalReport graph")
    logger.info(f"  JSON-LD 인스턴스: {len(graph)}개")

    assess_impacts(PROJECT_ROOT, "RAN3", graph)
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        driver.verify_connectivity()
        with driver.session() as session:
            create_indexes(session)
            # Nodes and their required links form one data transaction.
            with session.begin_transaction() as tx:
                load_tr_nodes(tx, graph)
                load_impact_nodes(tx, graph)
                expected_impacts = sum(n.get("@type") == "TRImpact" for n in graph)
                if create_has_tr_impact(tx, graph) != expected_impacts:
                    raise RuntimeError("HAS_TR_IMPACT endpoints do not cover the selected assertion records")
                create_impacts_spec(tx, graph)
                expected_releases = sum(
                    n.get("@type") == "TechnicalReport"
                    and bool(re.fullmatch(r"Rel-\d+", reference_identifier(n.get("tdoc:targetRelease", "")) or ""))
                    for n in graph
                )
                if create_target_release(tx, graph) != expected_releases:
                    raise RuntimeError("TARGET_RELEASE endpoints do not cover the selected reports")
                # References to reports outside the selected corpus remain optional.
                create_references_tr(tx, graph)
                verify(tx)
                tx.commit()
    finally:
        driver.close()
    logger.info("\n✅ RAN3 Phase-5 Neo4j 적재 완료!")



if __name__ == "__main__":
    main()
