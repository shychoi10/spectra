#!/usr/bin/env python3
"""
Phase-6 Level 4: KG 연동 검증 (Neo4j ↔ Qdrant)
- Tdoc 존재성 검증
- 메타데이터 일관성 검증
- 관계 무결성 검증
- 누락 Tdoc 탐지
- 종합 판정: PASS 면 종료 코드 0, FAIL 이거나 연결에 실패하면 1.
  판정에 들어가는 검사는 존재율 ≥ 95% · 커버리지 ≥ 95% · type 어긋남 0 · Qdrant 에 type 없음 0 이고,
  기준에 못 미치면 '❌ FAIL' 로 찍는다. source · release · agendaItem 일치율은 참고로만 찍는다(판정 밖)

사용법:
    python 03_validate_kg_consistency.py [--sample-size 1000] [--wg RAN1]
"""

import json
import os
import argparse
from pathlib import Path
from datetime import datetime
import time

from neo4j import GraphDatabase
from qdrant_client import QdrantClient


# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

NEO4J_AUTH = credentials.neo4j_auth()

QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "ran1_tdoc_chunks")

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal"
DEFAULT_WG = "RAN1"

# WG -> TDoc 번호 접두사 매핑 (3GPP 표준)
WG_TDOC_PREFIX = {
    "RAN1": "R1-",
    "RAN2": "R2-",
    "RAN3": "R3-",
    "RAN4": "R4-",
    "RAN5": "R5-",
    "SA1": "S1-",
    "SA2": "S2-",
    "SA3": "S3-",
    "SA4": "S4-",
    "SA5": "S5-",
    "SA6": "S6-",
    "CT1": "C1-",
    "CT3": "C3-",
    "CT4": "C4-",
    "CT6": "C6-",
}


def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg


def get_tdoc_prefix(wg: str) -> str:
    """WG 이름에 해당하는 TDoc 번호 접두사를 반환한다."""
    return WG_TDOC_PREFIX.get(wg, f"{wg[0]}{wg[-1]}-")


# =============================================================================
# Neo4j 쿼리
# =============================================================================

def fetch_neo4j_metadata(driver, tdoc_numbers: list[str]) -> dict[str, dict]:
    """Neo4j에서 Tdoc 메타데이터 조회"""
    query = """
    UNWIND $tdocNumbers AS tdocNum
    MATCH (t:Tdoc {tdocNumber: tdocNum})
    OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
    OPTIONAL MATCH (t)-[:TARGET_RELEASE]->(r:Release)
    OPTIONAL MATCH (t)-[:BELONGS_TO]->(a:AgendaItem)
    RETURN t.tdocNumber as tdocNumber,
           t.title as title,
           t.type as type,
           collect(DISTINCT c.companyName) as sources,
           r.releaseName as release,
           a.agendaNumber as agendaItem
    """

    metadata = {}
    with driver.session() as session:
        result = session.run(query, tdocNumbers=tdoc_numbers)
        for record in result:
            tdoc_number = record["tdocNumber"]
            if tdoc_number:
                metadata[tdoc_number] = {
                    "title": record["title"] or "",
                    "type": record["type"] or "",
                    "source": [s for s in (record["sources"] or []) if s],
                    "release": record["release"] or "",
                    "agendaItem": record["agendaItem"] or "",
                }
    return metadata


def fetch_all_neo4j_tdocs(driver, tdoc_prefix: str) -> set[str]:
    """Neo4j의 모든 Tdoc 번호 조회"""
    query = """
    MATCH (t:Tdoc)
    WHERE t.tdocNumber STARTS WITH $prefix
    RETURN t.tdocNumber as tdocNumber
    """

    tdocs = set()
    with driver.session() as session:
        result = session.run(query, prefix=tdoc_prefix)
        for record in result:
            if record["tdocNumber"]:
                tdocs.add(record["tdocNumber"])
    return tdocs


# =============================================================================
# Qdrant 쿼리
# =============================================================================

def fetch_qdrant_sample(client: QdrantClient, sample_size: int) -> list[dict]:
    """Qdrant에서 샘플 조회"""
    results = client.scroll(
        collection_name=COLLECTION_NAME,
        limit=sample_size,
        with_payload=True,
    )[0]

    return [
        {
            "tdocNumber": p.payload.get("tdocNumber"),
            "source": p.payload.get("source", []),
            "release": p.payload.get("release", ""),
            "agendaItem": p.payload.get("agendaItem", ""),
            "type": p.payload.get("type", ""),
            "meetingId": p.payload.get("meetingId", ""),
        }
        for p in results
    ]


def fetch_all_qdrant_tdocs(client: QdrantClient) -> set[str]:
    """Qdrant의 모든 고유 Tdoc 번호 조회"""
    tdocs = set()
    offset = None

    while True:
        results, offset = client.scroll(
            collection_name=COLLECTION_NAME,
            limit=10000,
            offset=offset,
            with_payload=["tdocNumber"],
        )

        for p in results:
            tdoc = p.payload.get("tdocNumber")
            if tdoc:
                tdocs.add(tdoc)

        if offset is None:
            break

    return tdocs


# =============================================================================
# 검증 함수
# =============================================================================

def validate_existence(neo4j_driver, qdrant_client, sample_size: int) -> dict:
    """
    4-1: Tdoc 존재성 검증
    Qdrant Tdoc이 Neo4j에 존재하는지 확인
    """
    # Qdrant 샘플 조회
    qdrant_sample = fetch_qdrant_sample(qdrant_client, sample_size)
    tdoc_numbers = list(set(p["tdocNumber"] for p in qdrant_sample if p["tdocNumber"]))

    # Neo4j에서 메타데이터 조회
    neo4j_metadata = fetch_neo4j_metadata(neo4j_driver, tdoc_numbers)

    # 존재성 확인
    found = []
    not_found = []

    for tdoc in tdoc_numbers:
        if tdoc in neo4j_metadata:
            found.append(tdoc)
        else:
            not_found.append(tdoc)

    return {
        "total_checked": len(tdoc_numbers),
        "found_in_neo4j": len(found),
        "not_found": len(not_found),
        "not_found_samples": not_found[:20],
        "existence_rate": round(len(found) / len(tdoc_numbers) * 100, 2) if tdoc_numbers else 0,
    }


def validate_metadata_consistency(neo4j_driver, qdrant_client, sample_size: int) -> dict:
    """
    4-2: 메타데이터 일관성 검증
    source, release, agendaItem, type 이 Neo4j와 일치하는지 확인.
    type 은 적재기가 KG 의 Tdoc.type 을 우선해 싣는 값이라 어긋난 수가 0 이어야 한다.
    불일치 원인은 해당 문서의 KG 값·파싱 메타데이터·적재 이력을 대조해 확인한다.
    """
    # Qdrant 샘플 조회
    qdrant_sample = fetch_qdrant_sample(qdrant_client, sample_size)

    # 고유 Tdoc만 추출
    seen_tdocs = set()
    unique_samples = []
    for item in qdrant_sample:
        if item["tdocNumber"] and item["tdocNumber"] not in seen_tdocs:
            seen_tdocs.add(item["tdocNumber"])
            unique_samples.append(item)

    tdoc_numbers = [p["tdocNumber"] for p in unique_samples]

    # Neo4j 메타데이터 조회
    neo4j_metadata = fetch_neo4j_metadata(neo4j_driver, tdoc_numbers)

    # 일관성 검사
    consistency = {
        "source": {"match": 0, "mismatch": 0, "neo4j_empty": 0, "qdrant_empty": 0},
        "release": {"match": 0, "mismatch": 0, "neo4j_empty": 0, "qdrant_empty": 0},
        "agendaItem": {"match": 0, "mismatch": 0, "neo4j_empty": 0, "qdrant_empty": 0},
        "type": {"match": 0, "mismatch": 0, "neo4j_empty": 0, "qdrant_empty": 0},
    }

    mismatch_samples = []

    for qdrant_item in unique_samples:
        tdoc = qdrant_item["tdocNumber"]
        neo4j_item = neo4j_metadata.get(tdoc, {})

        if not neo4j_item:
            continue

        # source 비교 (배열)
        qdrant_source = set(qdrant_item.get("source", []))
        neo4j_source = set(neo4j_item.get("source", []))

        if not neo4j_source:
            consistency["source"]["neo4j_empty"] += 1
        elif not qdrant_source:
            consistency["source"]["qdrant_empty"] += 1
        elif qdrant_source == neo4j_source:
            consistency["source"]["match"] += 1
        else:
            consistency["source"]["mismatch"] += 1
            if len(mismatch_samples) < 10:
                mismatch_samples.append({
                    "tdocNumber": tdoc,
                    "field": "source",
                    "qdrant": list(qdrant_source),
                    "neo4j": list(neo4j_source),
                })

        # release 비교
        qdrant_release = qdrant_item.get("release", "")
        neo4j_release = neo4j_item.get("release", "")

        if not neo4j_release:
            consistency["release"]["neo4j_empty"] += 1
        elif not qdrant_release:
            consistency["release"]["qdrant_empty"] += 1
        elif qdrant_release == neo4j_release:
            consistency["release"]["match"] += 1
        else:
            consistency["release"]["mismatch"] += 1

        # agendaItem 비교
        qdrant_agenda = qdrant_item.get("agendaItem", "")
        neo4j_agenda = neo4j_item.get("agendaItem", "")

        if not neo4j_agenda:
            consistency["agendaItem"]["neo4j_empty"] += 1
        elif not qdrant_agenda:
            consistency["agendaItem"]["qdrant_empty"] += 1
        elif qdrant_agenda == neo4j_agenda:
            consistency["agendaItem"]["match"] += 1
        else:
            consistency["agendaItem"]["mismatch"] += 1

        # type 비교
        qdrant_type = qdrant_item.get("type", "")
        neo4j_type = neo4j_item.get("type", "")

        if not neo4j_type:
            consistency["type"]["neo4j_empty"] += 1
        if not qdrant_type:
            consistency["type"]["qdrant_empty"] += 1
        elif not neo4j_type:
            pass  # Neo4j의 결측은 위에서 별도로 계수했다.
        elif qdrant_type == neo4j_type:
            consistency["type"]["match"] += 1
        else:
            consistency["type"]["mismatch"] += 1
            if sum(1 for s in mismatch_samples if s["field"] == "type") < 10:
                mismatch_samples.append({
                    "tdocNumber": tdoc,
                    "field": "type",
                    "qdrant": qdrant_type,
                    "neo4j": neo4j_type,
                })

    return {
        "total_compared": len(unique_samples),
        "consistency": consistency,
        "mismatch_samples": mismatch_samples,
    }


def validate_coverage(neo4j_driver, qdrant_client, tdoc_prefix: str) -> dict:
    """
    4-3, 4-4: 커버리지 및 누락 탐지
    Neo4j에 있지만 Qdrant에 없는 Tdoc 탐지
    """
    print("  - Neo4j Tdoc 목록 조회 중...")
    neo4j_tdocs = fetch_all_neo4j_tdocs(neo4j_driver, tdoc_prefix)
    print(f"    Neo4j: {len(neo4j_tdocs):,}개")

    print("  - Qdrant Tdoc 목록 조회 중...")
    qdrant_tdocs = fetch_all_qdrant_tdocs(qdrant_client)
    print(f"    Qdrant: {len(qdrant_tdocs):,}개")

    # 차집합 계산
    in_neo4j_only = neo4j_tdocs - qdrant_tdocs
    in_qdrant_only = qdrant_tdocs - neo4j_tdocs
    in_both = neo4j_tdocs & qdrant_tdocs

    return {
        "neo4j_total": len(neo4j_tdocs),
        "qdrant_total": len(qdrant_tdocs),
        "in_both": len(in_both),
        "in_neo4j_only": len(in_neo4j_only),
        "in_qdrant_only": len(in_qdrant_only),
        "neo4j_only_samples": list(in_neo4j_only)[:20],
        "qdrant_only_samples": list(in_qdrant_only)[:20],
        "coverage_rate": round(len(in_both) / len(neo4j_tdocs) * 100, 2) if neo4j_tdocs else 0,
    }


# =============================================================================
# 메인
# =============================================================================

def main():
    global COLLECTION_NAME
    parser = argparse.ArgumentParser(description="Phase-6 Level 4: KG 연동 검증")
    parser.add_argument("--sample-size", type=int, default=1000, help="샘플 크기")
    parser.add_argument("--collection", help="검사할 Qdrant 컬렉션 (기본: 선택 WG의 tdoc_chunks)")
    parser.add_argument("--wg", type=str, choices=sorted(set(WG_TDOC_PREFIX) & set(axis.WG_REGISTRY)), default=DEFAULT_WG, help=f"Working Group (기본: {DEFAULT_WG})")
    args = parser.parse_args()

    wg = args.wg
    if args.sample_size <= 0:
        parser.error("--sample-size는 양수여야 합니다")
    COLLECTION_NAME = args.collection or os.getenv("QDRANT_COLLECTION") or axis.qdrant_collection(wg, "tdoc_chunks")
    neo4j_uri = axis.bolt_uri(wg)
    tdoc_prefix = get_tdoc_prefix(wg)

    print("=" * 70)
    print(f"Phase-6 Level 4: KG 연동 검증 (Neo4j ↔ Qdrant) [WG: {wg}]")
    print("=" * 70)

    start_time = time.time()

    # Neo4j 연결
    try:
        neo4j_driver = GraphDatabase.driver(neo4j_uri, auth=NEO4J_AUTH)
    except Exception as e:
        print(f"❌ Neo4j 연결 실패: {e}")
        # 연결하지 못하면 검증하지 못한 것이므로 실패로 끝낸다(None 을 돌려주면 종료 코드 0)
        return 1

    qdrant_client = None
    try:
        print(f"✅ Neo4j 검증 드라이버 준비 ({neo4j_uri})")
        try:
            qdrant_client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
        except Exception as e:
            print(f"❌ Qdrant 연결 실패: {e}")
            return 1
        print(f"✅ Qdrant 검증 클라이언트 준비 ({QDRANT_HOST}:{QDRANT_PORT})")
        return _run_with_clients(args, tdoc_prefix, start_time, neo4j_driver, qdrant_client)
    finally:
        _close_clients(qdrant_client, neo4j_driver)


def _close_clients(*clients):
    """모든 연결을 정리하고 검사·중단 중의 원래 오류를 보존한다."""
    active_error = sys.exc_info()[0] is not None
    first_close_error = None
    for client in clients:
        if client is None:
            continue
        try:
            client.close()
        except BaseException as exc:
            if first_close_error is None:
                first_close_error = exc
    if not active_error and first_close_error is not None:
        raise first_close_error


def _run_with_clients(args, tdoc_prefix, start_time, neo4j_driver, qdrant_client):
    results = {
        "timestamp": datetime.now().isoformat(),
        "sample_size": args.sample_size,
        "existence_validation": {},
        "metadata_consistency": {},
        "coverage_validation": {},
        "summary": {},
    }

    # 4-1: Tdoc 존재성 검증
    print(f"\n[4-1] Tdoc 존재성 검증 (샘플 {args.sample_size}개)")
    print("-" * 70)

    existence_result = validate_existence(neo4j_driver, qdrant_client, args.sample_size)
    results["existence_validation"] = existence_result

    # 종합 판정에 들어가는 검사이므로 기준에 못 미치면 WARN 이 아니라 FAIL 로 찍는다
    status = "✅ PASS" if existence_result["existence_rate"] >= 95 else "❌ FAIL"
    print(f"  {status} Neo4j 존재율: {existence_result['existence_rate']:.1f}%")
    print(f"    - 확인된 Tdoc: {existence_result['found_in_neo4j']:,}개")
    print(f"    - 미발견: {existence_result['not_found']}개")

    # 4-2: 메타데이터 일관성 검증
    print("\n[4-2] 메타데이터 일관성 검증")
    print("-" * 70)

    consistency_result = validate_metadata_consistency(neo4j_driver, qdrant_client, args.sample_size)
    results["metadata_consistency"] = consistency_result

    for field, stats in consistency_result["consistency"].items():
        total = stats["match"] + stats["mismatch"]
        if field == "type":
            # 종합 판정에 들어가는 검사 — 어긋남 0 · Qdrant 에 type 없음 0 이어야 한다
            ok = stats["mismatch"] == 0 and stats["qdrant_empty"] == 0
            print(f"  {'✅ PASS' if ok else '❌ FAIL'} {field}: mismatch={stats['mismatch']}, "
                  f"qdrant_empty={stats['qdrant_empty']} ({stats['match']}/{total} 일치)")
        elif total > 0:
            match_rate = stats["match"] / total * 100
            status = "✅" if match_rate >= 95 else "⚠️"
            print(f"  {status} {field}: {match_rate:.1f}% 일치 "
                  f"({stats['match']}/{total}, mismatch={stats['mismatch']}) — 참고, 종합 판정 밖")

    # 4-3, 4-4: 커버리지 검증
    print("\n[4-3/4-4] 커버리지 및 누락 탐지")
    print("-" * 70)

    coverage_result = validate_coverage(neo4j_driver, qdrant_client, tdoc_prefix)
    results["coverage_validation"] = coverage_result

    # 종합 판정에 들어가는 검사이므로 기준에 못 미치면 WARN 이 아니라 FAIL 로 찍는다
    status = "✅ PASS" if coverage_result["coverage_rate"] >= 95 else "❌ FAIL"
    print(f"  {status} 커버리지: {coverage_result['coverage_rate']:.1f}%")
    print(f"    - Neo4j 전체: {coverage_result['neo4j_total']:,}개")
    print(f"    - Qdrant 전체: {coverage_result['qdrant_total']:,}개")
    print(f"    - 공통: {coverage_result['in_both']:,}개")
    print(f"    - Neo4j에만 있음: {coverage_result['in_neo4j_only']:,}개")
    print(f"    - Qdrant에만 있음: {coverage_result['in_qdrant_only']:,}개")

    elapsed = time.time() - start_time

    # 종합 판정
    type_stats = consistency_result["consistency"]["type"]
    overall_pass = (
        existence_result["existence_rate"] >= 95 and
        coverage_result["coverage_rate"] >= 95 and
        type_stats["mismatch"] == 0 and type_stats["qdrant_empty"] == 0
    )

    results["summary"] = {
        "existence_rate": existence_result["existence_rate"],
        "coverage_rate": coverage_result["coverage_rate"],
        "elapsed_seconds": round(elapsed, 1),
        "overall_pass": overall_pass,
    }

    # 결과 출력
    print("\n" + "=" * 70)
    print("검증 결과 요약")
    print("=" * 70)
    print(f"  존재율: {existence_result['existence_rate']:.1f}%")
    print(f"  커버리지: {coverage_result['coverage_rate']:.1f}%")
    print(f"  type 불일치: {type_stats['mismatch']}개 · Qdrant 에 type 없음: {type_stats['qdrant_empty']}개")
    print(f"  소요 시간: {elapsed:.1f}초")

    overall = "✅ PASS" if overall_pass else "❌ FAIL"
    print(f"\n  종합 판정: {overall}")

    # 결과 저장
    log_dir = LOG_DIR / args.wg / "phase-6"
    log_dir.mkdir(parents=True, exist_ok=True)
    report_file = log_dir / f"level4_kg_consistency_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

    write_json_atomic(report_file, results)

    print(f"\n📁 리포트 저장: {report_file}")
    print("=" * 70)

    # FAIL 은 종료 코드 1 이다. 0 으로 끝나면 run_pipeline.sh 에서 깨진 연동이 통과로 읽힌다.
    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
