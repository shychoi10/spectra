#!/usr/bin/env python3
"""01_load_tr_ontology.py — TSG_RAN TR JSON-LD → Neo4j(7692) 적재.

base TechnicalReport 노드 + TARGET_RELEASE 관계를 적재한다. grounded TRImpact 레이어
(TRImpact/HAS_TR_IMPACT/IMPACTS_SPEC)는 neo4j/02_load_grounded_impact.py가 별도로 적재한다 —
03/04의 corpus-grounded 두-홉 의미검색 근거를 05_adjudicate_grounded_impact.py의
고정 규칙으로 판정한 결과다. 현재 증거 manifest와 원문 자료 묶음의 해시를 확인한다.
전용 인스턴스 neo4j-tdoc-tsgran(bolt 7692) — WG-first 격리(RAN1~5 = 7687~7691).

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md Step 2 (인스턴스화 범위) · TR 노드/TARGET_RELEASE 생성 규칙은 docs/tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §6 · §8~§10 (TSG_RAN Spec 에는 생성 명세 절이 없다)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport, Release(TARGET_RELEASE)
Cycle: TSG_RAN TR ingestion — base TR/Release 적재(grounded impact는 neo4j/02 체인).
배경: TSG RAN plenary study TR 10종을 6번째 동급 타깃(TSG_RAN)으로 적재. impact 레이어는
      02_load_grounded_impact.py가 grounded로 채운다.
LLM 호출: 0건. 순수 적재 (impact 판정은 05 Stage B의 고정 규칙으로 별도 수행).

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/01_load_tr_ontology.py
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import logging
from pathlib import Path

from neo4j import GraphDatabase

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
JSONLD_PATH = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "TSG_RAN" / "tr_ontology.jsonld"

NEO4J_URI = axis.bolt_uri("TSG_RAN")
NEO4J_AUTH = credentials.neo4j_auth()


def load_jsonld() -> dict:
    with open(JSONLD_PATH, encoding='utf-8') as f:
        return json.load(f)


def create_indexes(session):
    """인덱스 생성 (TechnicalReport.trNumber)."""
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (tr:TechnicalReport) ON (tr.trNumber)",
    ]
    for idx in indexes:
        session.run(idx)
    logger.info(f"  인덱스 생성: {len(indexes)}개")


def load_tr_nodes(session, graph: list):
    """RAN2 Phase-5 Spec Step 7 §6: TechnicalReport 노드 생성."""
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
        session.run("""
            MERGE (tr:TechnicalReport {trNumber: $trNumber})
            SET tr.trVersion = $trVersion,
                tr.trTitle = $trTitle,
                tr.trStatus = $trStatus,
                tr.scope = $scope,
                tr.conclusions = $conclusions
        """, **params)
    logger.info(f"  TechnicalReport 노드: {len(trs)}개")
    return trs


def create_target_release(session, graph: list):
    """RAN2 Phase-5 Spec Step 7 §6.2 · §9: TARGET_RELEASE 관계 (TR → Release), Release MERGE."""
    trs = [n for n in graph if n.get("@type") == "TechnicalReport"]
    count = 0
    for tr in trs:
        release_name = reference_identifier(tr["tdoc:targetRelease"])
        # 7692 에는 Phase-1 Release 가 없어 releaseName 이 유일한 키다.
        # 셈은 시도 횟수가 아니라 MERGE 가 실제로 잡은 행 수다(TR 이 없으면 0).
        count += session.run("""
            MERGE (r:Release {releaseName: $releaseName})
            WITH r
            MATCH (tr:TechnicalReport {trNumber: $trNumber})
            OPTIONAL MATCH (tr)-[previous:TARGET_RELEASE]->(old:Release)
            WHERE old <> r
            DELETE previous
            WITH DISTINCT tr, r
            MERGE (tr)-[:TARGET_RELEASE]->(r)
            RETURN count(*) AS cnt
        """, releaseName=release_name, trNumber=tr["tdoc:trNumber"]).single()["cnt"]
    logger.info(f"  TARGET_RELEASE: {count}건")
    return count


def verify(session):
    """적재 수 조회 — TR · Release · TARGET_RELEASE · Draft 수를 로그로 남긴다(기대값 대조 없음, 규칙 틀은 RAN2 Phase-5 Spec Step 7 §10)."""
    checks = {
        "TechnicalReport": "MATCH (tr:TechnicalReport) RETURN count(tr) AS cnt",
        "Release": "MATCH (r:Release) RETURN count(r) AS cnt",
        "TARGET_RELEASE (TR only)":
            "MATCH (tr:TechnicalReport)-[r:TARGET_RELEASE]->() RETURN count(r) AS cnt",
        "Draft TR":
            "MATCH (tr:TechnicalReport) WHERE tr.trStatus = 'Draft' RETURN count(tr) AS cnt",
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
    logger.info("TSG_RAN Phase-5 Step 2-1: Neo4j 적재 시작")
    logger.info("=" * 60)

    data = load_jsonld()
    graph = data["@graph"]
    logger.info(f"  JSON-LD 인스턴스: {len(graph)}개")

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        driver.verify_connectivity()

        with driver.session() as session:
            create_indexes(session)
            load_tr_nodes(session, graph)
            create_target_release(session, graph)
            verify(session)
    finally:
        driver.close()
    logger.info("\n✅ TSG_RAN Phase-5 Neo4j 적재 완료!")


if __name__ == "__main__":
    main()
