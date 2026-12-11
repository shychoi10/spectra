#!/usr/bin/env python3
"""
Phase-6 Level 3: Metadata Filter 심층 검증
- 단일 필터 정확성 테스트
- 복합 필터 조합 테스트
- Edge case 테스트
- 필터 커버리지 통계

사용법:
    python 02_validate_metadata_filters.py [--wg RAN3]
"""

import json
import sys
import argparse
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import time

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny


# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common import axis  # noqa: E402
from common.metadata_filter_scope import select_filter_cases  # noqa: E402

load_dotenv(PROJECT_ROOT / ".env")

QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
COLLECTION_NAME = "ran3_tdoc_chunks"
LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal"
DEFAULT_WG = "RAN3"


def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg


# =============================================================================
# 테스트 케이스 정의
# =============================================================================

# 단일 필터 테스트
# 과거 전체 컬렉션용 고정 사례표는 --historical-fixtures에서 사용한다.
# 기본 양성은 현재 선택 컬렉션의 payload에서 만들며, 고정 음성은 관측값과의 충돌을 피한다.
SINGLE_FILTER_TESTS = {
    "source": [
        {"values": ["Ericsson"], "description": "Single company"},
        {"values": ["Huawei"], "description": "Single company"},
        {"values": ['Nokia', 'ZTE'], "description": "Joint submission"},
        {"values": ["NonExistentCompany"], "description": "Non-existent (edge case)", "expect_empty": True},
    ],
    "meetingId": [
        {"value": "RAN3#129", "description": "Recent meeting"},
        {"value": "RAN3#122", "description": "Previous meeting"},
        {"value": "RAN3#115-e", "description": "Old meeting"},
        {"value": "RAN3#999", "description": "Non-existent (edge case)", "expect_empty": True},
    ],
    "agendaItem": [
        {"value": "8.1", "description": "Frequent agenda item"},
        {"value": "13.2", "description": "Frequent agenda item"},
        {"value": "9.2", "description": "Frequent agenda item"},
        {"value": "99.99.99", "description": "Non-existent (edge case)", "expect_empty": True},
    ],
    "release": [
        {"value": "Rel-18", "description": "Recent release"},
        {"value": "Rel-17", "description": "Previous release"},
        {"value": "Rel-99", "description": "Non-existent (edge case)", "expect_empty": True},
    ],
    "type": [
        {"value": "discussion", "description": "Discussion document"},
        {"value": "CR", "description": "Change Request"},
        {"value": "LS in", "description": "Incoming Liaison Statement"},
        {"value": "unknown_type", "description": "Non-existent (edge case)", "expect_empty": True},
    ],
}

# 복합 필터 테스트
COMBINED_FILTER_TESTS = [
    {
        "id": "CF-001",
        "description": "Source + MeetingId",
        "filters": {"source": ["Ericsson"], "meetingId": "RAN3#123"},
    },
    {
        "id": "CF-002",
        "description": "Source + AgendaItem",
        "filters": {"source": ["Ericsson"], "agendaItem": "9.4"},
    },
    {
        "id": "CF-003",
        "description": "MeetingId + AgendaItem + Release",
        "filters": {"meetingId": "RAN3#123", "agendaItem": "9.4", "release": "Rel-18"},
    },
    {
        "id": "CF-004",
        "description": "Source + DocType",
        "filters": {"source": ["Ericsson"], "type": "CR"},
    },
    {
        # 다섯 필드가 한 문서에서 동시에 참인 조합을 실측해 골랐다. 아무 값이나
        # 모아 두면 교집합이 비어 검사가 늘 통과한다.
        "id": "CF-005",
        "description": "All filters combined",
        "filters": {
            "source": ["Ericsson"],
            "meetingId": "RAN3#123",
            "agendaItem": "9.4",
            "release": "Rel-18",
            "type": "CR",
        },
    },
]


# =============================================================================
# 검증 함수
# =============================================================================

def _verdict(test_case: dict, count: int, accuracy_check: bool) -> str:
    """표본이 0 인 자리를 "정확하다"고 적지 않는다.

    정확성은 돌아온 표본을 기대값과 맞대어 보는 것으로만 선다. 표본이 하나도
    없으면 어긋날 것도 없으므로 검사는 아무것도 재지 않은 채 통과한다 — 필터가
    이 컬렉션에 없는 값을 물었을 때(예: 다른 WG 의 회의 번호) 가장 조용히
    일어난다. 그래서 "비어 있어야 한다"고 표에 적힌 자리(`expect_empty`)만
    0 을 통과로 세고, 나머지 0 은 통과도 실패도 아닌 EMPTY 로 이름을 남긴다.
    """
    expect_empty = bool(test_case.get("expect_empty"))
    if count == 0:
        return "PASS(빈 결과 예상)" if expect_empty else "EMPTY"
    if expect_empty:
        return "FAIL"          # 없어야 할 값이 있다
    return "PASS" if accuracy_check else "FAIL"


def build_filter(filters: dict) -> Filter | None:
    """필터 조건 생성"""
    conditions = []

    if "source" in filters:
        conditions.append(
            FieldCondition(key="source", match=MatchAny(any=filters["source"]))
        )
    if "meetingId" in filters:
        conditions.append(
            FieldCondition(key="meetingId", match=MatchValue(value=filters["meetingId"]))
        )
    if "agendaItem" in filters:
        conditions.append(
            FieldCondition(key="agendaItem", match=MatchValue(value=filters["agendaItem"]))
        )
    if "release" in filters:
        conditions.append(
            FieldCondition(key="release", match=MatchValue(value=filters["release"]))
        )
    if "type" in filters:
        conditions.append(
            FieldCondition(key="type", match=MatchValue(value=filters["type"]))
        )

    return Filter(must=conditions) if conditions else None


def test_single_filter(client: QdrantClient, field: str, test_case: dict,
                       collection_name: str = COLLECTION_NAME) -> dict:
    """단일 필터 테스트"""
    if field == "source":
        filters = {"source": test_case["values"]}
    else:
        filters = {field: test_case["value"]}

    query_filter = build_filter(filters)

    # 카운트 조회
    count_result = client.count(
        collection_name=collection_name,
        count_filter=query_filter,
        exact=True,
    )

    # 샘플 조회 (정확성 검증용)
    sample_results = client.scroll(
        collection_name=collection_name,
        scroll_filter=query_filter,
        limit=10,
        with_payload=True,
        with_vectors=False,
    )[0]

    # 정확성 검증
    accuracy_check = bool(sample_results)
    mismatch_samples = []

    for point in sample_results:
        payload = point.payload
        if field == "source":
            # source는 배열이므로 교집합 확인
            doc_sources = payload.get("source", [])
            if not any(s in doc_sources for s in test_case["values"]):
                accuracy_check = False
                mismatch_samples.append({
                    "tdocNumber": payload.get("tdocNumber"),
                    "expected": test_case["values"],
                    "actual": doc_sources,
                })
        else:
            actual_value = payload.get(field, "")
            expected = test_case.get("value", "")
            if actual_value != expected:
                accuracy_check = False
                mismatch_samples.append({
                    "tdocNumber": payload.get("tdocNumber"),
                    "expected": expected,
                    "actual": actual_value,
                })

    return {
        "field": field,
        "filter": test_case.get("values", test_case.get("value")),
        "description": test_case["description"],
        "count": count_result.count,
        "accuracy": _verdict(test_case, count_result.count, accuracy_check),
        "mismatch_samples": mismatch_samples[:3],
    }


def test_combined_filter(client: QdrantClient, test_case: dict,
                         collection_name: str = COLLECTION_NAME) -> dict:
    """복합 필터 테스트"""
    query_filter = build_filter(test_case["filters"])

    # 카운트 조회
    count_result = client.count(
        collection_name=collection_name,
        count_filter=query_filter,
        exact=True,
    )

    # 샘플 조회
    sample_results = client.scroll(
        collection_name=collection_name,
        scroll_filter=query_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )[0]

    # 정확성 검증
    accuracy_check = bool(sample_results)
    for point in sample_results:
        payload = point.payload
        for field, expected in test_case["filters"].items():
            if field == "source":
                doc_sources = payload.get("source", [])
                if not any(s in doc_sources for s in expected):
                    accuracy_check = False
            else:
                if payload.get(field, "") != expected:
                    accuracy_check = False

    return {
        "id": test_case["id"],
        "description": test_case["description"],
        "filters": test_case["filters"],
        "count": count_result.count,
        "accuracy": _verdict(test_case, count_result.count, accuracy_check),
        "sample_tdocs": [p.payload.get("tdocNumber") for p in sample_results[:3]],
    }


def calculate_coverage(client: QdrantClient, collection_name: str = COLLECTION_NAME) -> dict:
    """필터 커버리지 통계"""
    # 전체 문서 수
    total_count = client.count(
        collection_name=collection_name,
        exact=True,
    ).count

    # 각 필드별 비어있지 않은 문서 수
    coverage = {}

    # source 커버리지 (배열이 비어있지 않은 경우)
    # Qdrant에서는 배열 비어있지 않음을 직접 검사하기 어려우므로
    # 샘플링으로 추정
    sample_size = 1000
    sample_results = client.scroll(
        collection_name=collection_name,
        limit=sample_size,
        with_payload=True,
        with_vectors=False,
    )[0]

    field_counts = defaultdict(int)
    for point in sample_results:
        payload = point.payload
        if payload.get("source"):
            field_counts["source"] += 1
        if payload.get("release"):
            field_counts["release"] += 1
        if payload.get("agendaItem"):
            field_counts["agendaItem"] += 1
        if payload.get("type"):
            field_counts["type"] += 1
        if payload.get("meetingId"):
            field_counts["meetingId"] += 1

    # 샘플에 한 번도 없는 필드도 0% 로 남긴다. 빠뜨리면 보고서에서 그 필드가 사라져 0% 가 드러나지 않는다.
    for field in (("source", "release", "agendaItem", "type", "meetingId") if sample_results else ()):
        count = field_counts[field]
        coverage[field] = {
            "sample_count": count,
            "sample_size": len(sample_results),
            "estimated_coverage": round(count / len(sample_results) * 100, 1),
        }

    coverage["total_documents"] = total_count

    return coverage




# =============================================================================
# 메인
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Phase-6 Level 3: Metadata Filter 심층 검증")
    parser.add_argument("--wg", type=str, choices=[DEFAULT_WG], default=DEFAULT_WG, help=f"Working Group (기본: {DEFAULT_WG})")
    parser.add_argument("--collection", default=None, help="Qdrant 컬렉션 (기본: 선택 WG의 tdoc_chunks)")
    parser.add_argument("--historical-fixtures", action="store_true", help="과거 전체 컬렉션용 고정 사례표 사용")
    args = parser.parse_args()

    wg = args.wg
    collection_name = args.collection or axis.qdrant_collection(wg, "tdoc_chunks")

    print("=" * 70)
    print(f"Phase-6 Level 3: Metadata Filter 심층 검증 [WG: {wg}]")
    print("=" * 70)

    start_time = time.time()

    # Qdrant 연결
    try:
        client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
        print(f"✅ Qdrant 연결 성공 ({QDRANT_HOST}:{QDRANT_PORT})")
    except Exception as e:
        print(f"❌ Qdrant 연결 실패: {e}")
        return 1

    try:
        points = client.scroll(collection_name=collection_name, limit=100,
                               with_payload=True, with_vectors=False)[0]
        single_tests, combined_tests, sample_support = select_filter_cases(
            [point.payload for point in points], SINGLE_FILTER_TESTS, COMBINED_FILTER_TESTS,
            historical=args.historical_fixtures)
        results = {
            "timestamp": datetime.now().isoformat(),
            "collection": collection_name,
            "sample_support": sample_support,
            "single_filter_tests": [],
            "combined_filter_tests": [],
            "coverage": {},
            "summary": {},
        }

        # 1. 단일 필터 테스트
        print("\n[1] 단일 필터 정확성 테스트")
        print("-" * 70)

        single_pass = 0
        single_empty = 0
        single_total = 0

        for field, test_cases in single_tests.items():
            for test_case in test_cases:
                single_total += 1
                result = test_single_filter(client, field, test_case, collection_name)
                results["single_filter_tests"].append(result)

                verdict = result["accuracy"]
                status = "✅" if verdict.startswith("PASS") else ("⚪" if verdict == "EMPTY" else "❌")
                if verdict.startswith("PASS"):
                    single_pass += 1
                elif verdict == "EMPTY":
                    single_empty += 1

                print(f"  {status} {field}={result['filter']}: "
                      f"{result['count']:,}개 ({result['description']})")

        # 2. 복합 필터 테스트
        print("\n[2] 복합 필터 조합 테스트")
        print("-" * 70)

        combined_pass = 0
        combined_empty = 0

        for test_case in combined_tests:
            result = test_combined_filter(client, test_case, collection_name)
            results["combined_filter_tests"].append(result)

            verdict = result["accuracy"]
            status = "✅" if verdict.startswith("PASS") else ("⚪" if verdict == "EMPTY" else "❌")
            if verdict.startswith("PASS"):
                combined_pass += 1
            elif verdict == "EMPTY":
                combined_empty += 1

            print(f"  {status} {result['id']}: {result['description']} → {result['count']:,}개")

        # 3. 커버리지 통계
        print("\n[3] 필터 커버리지 통계")
        print("-" * 70)

        coverage = calculate_coverage(client, collection_name)
        results["coverage"] = coverage

        print(f"  총 포인트(청크): {coverage['total_documents']:,}개")
        for field in ["source", "release", "agendaItem", "type", "meetingId"]:
            if field in coverage:
                cov = coverage[field]
                print(f"  {field}: {cov['estimated_coverage']:.1f}% "
                      f"({cov['sample_count']}/{cov['sample_size']} 샘플)")

        elapsed = time.time() - start_time

        # 요약
        results["summary"] = {
            "single_filter": {"pass": single_pass, "empty": single_empty, "total": single_total},
            "combined_filter": {"pass": combined_pass, "empty": combined_empty,
                                "total": len(combined_tests)},
            "elapsed_seconds": round(elapsed, 1),
            "overall_pass": sample_support["positive_cases"] > 0 and single_pass == single_total and combined_pass == len(combined_tests),
        }

        # 결과 출력
        print("\n" + "=" * 70)
        print("검증 결과 요약")
        print("=" * 70)
        print(f"  단일 필터: {single_pass}/{single_total} PASS · 표본 0 {single_empty}건")
        print(f"  복합 필터: {combined_pass}/{len(combined_tests)} PASS · 표본 0 {combined_empty}건")
        print(f"  양성 사례: {sample_support['positive_cases']} · 표본에서 지원을 확인하지 못한 필드: {sample_support['unsupported_fields']}")
        print(f"  소요 시간: {elapsed:.1f}초")

        overall = "✅ PASS" if results["summary"]["overall_pass"] else "⚠️ PARTIAL"
        print(f"\n  종합 판정: {overall}")

        # 결과 저장
        log_dir = LOG_DIR / args.wg / "phase-6"
        log_dir.mkdir(parents=True, exist_ok=True)
        report_file = log_dir / f"level3_filter_validation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        print(f"\n📁 리포트 저장: {report_file}")
        print("=" * 70)

        return 0 if results["summary"]["overall_pass"] else 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
