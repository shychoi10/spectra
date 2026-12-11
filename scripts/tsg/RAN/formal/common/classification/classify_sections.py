#!/usr/bin/env python3
"""Qdrant의 specNumber 목록에 따라 classType을 부여합니다.

RAN4의 성능 요구사항과 RAN5의 적합성 시험 대상은 아래 상수에 정의되어 있습니다.
개별 절의 의미를 판정하는 분류기는 아닙니다.
--apply가 없으면 카운트만 읽으며, --dry-run과 --apply는 함께 사용할 수 없습니다.
--apply는 기존 classType을 덮어쓸 수 있습니다. LLM은 호출하지 않습니다.
"""

from __future__ import annotations

import argparse
import sys
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny

PERF_REQ_SPECS = [
    "38.133", "38.101-1", "38.101-2", "38.101-3", "38.101-4", "38.101-5", "38.104"
]

# ConformanceTest는 spec body 본질로 분류 (WG와 무관).
# RAN4 38.141-x / 38.181 (BS conformance test)도 포함 — 정정.
CONFORMANCE_TEST_SPECS = [
    "38.508-1", "38.508-2", "38.509",
    "38.521-1", "38.521-2", "38.521-3", "38.521-4",
    "38.523-1", "38.523-3", "38.533",
    "38.141-1", "38.141-2", "38.181",  # RAN4 BS conformance test
]

# RAN4 collection에서 ConformanceTest specs (BS test)
RAN4_CONFORMANCE_TEST_SPECS = ["38.141-1", "38.141-2", "38.181"]


def count_by_spec(qc: QdrantClient, collection: str, spec: str) -> int:
    """주어진 collection + spec의 chunk 개수."""
    flt = Filter(must=[FieldCondition(key="specNumber", match=MatchValue(value=spec))])
    return qc.count(collection_name=collection, count_filter=flt, exact=True).count


def apply_classtype(qc: QdrantClient, collection: str, specs: list[str], classtype: str) -> dict:
    """주어진 specs의 chunks에 classType payload 부여."""
    flt = Filter(must=[FieldCondition(key="specNumber", match=MatchAny(any=specs))])
    # Qdrant set_payload — points selector로 filter 사용
    qc.set_payload(
        collection_name=collection,
        payload={"classType": classtype},
        points=flt,
    )
    # Verify count
    verify_flt = Filter(must=[
        FieldCondition(key="specNumber", match=MatchAny(any=specs)),
        FieldCondition(key="classType", match=MatchValue(value=classtype)),
    ])
    return {
        "collection": collection,
        "classtype": classtype,
        "verified_count": qc.count(collection_name=collection, count_filter=verify_flt, exact=True).count,
    }


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="카운트만 (default if --apply 없음)")
    mode.add_argument("--apply", action="store_true", help="실제 payload SET")
    args = ap.parse_args()

    qc = QdrantClient(host="localhost", port=6333)
    try:

        print("=" * 78)
        print("Ontology v2.1 Qdrant classType 분류 (PerformanceRequirement + ConformanceTest)")
        print("=" * 78)

        # PerformanceRequirement (RAN4)
        print("\n[A] PerformanceRequirement → RAN4 ts_sections")
        perf_counts = {}
        for spec in PERF_REQ_SPECS:
            cnt = count_by_spec(qc, "ran4_ts_sections", spec)
            if cnt > 0:
                perf_counts[spec] = cnt
                print(f"  {spec:10s}: {cnt:6d}")
        perf_total = sum(perf_counts.values())
        print(f"  → 총: {perf_total}")

        # ConformanceTest (RAN5 — 두 collection 모두)
        print("\n[B] ConformanceTest → RAN5 ts_sections / ts_sections_p12")
        test_total_by_coll = {}
        for coll in ["ran5_ts_sections", "ran5_ts_sections_p12"]:
            cnt_by_spec = {}
            for spec in CONFORMANCE_TEST_SPECS:
                cnt = count_by_spec(qc, coll, spec)
                if cnt > 0:
                    cnt_by_spec[spec] = cnt
            sub_total = sum(cnt_by_spec.values())
            test_total_by_coll[coll] = sub_total
            print(f"  [{coll}] total: {sub_total}")
            for spec, cnt in sorted(cnt_by_spec.items()):
                print(f"    {spec:10s}: {cnt:6d}")
        test_total = sum(test_total_by_coll.values())
        print(f"  → 총: {test_total}")

        print("\n[Summary]")
        print(f"  PerformanceRequirement: {perf_total} chunks")
        print(f"  ConformanceTest:        {test_total} chunks")
        print(f"  GRAND TOTAL:            {perf_total + test_total} chunks")

        if not args.apply:
            print("\n[DRY RUN] --apply 미사용 시 실제 SET 안 함. 작업 미실행.")
            return 0

        # RAN4 BS conformance test 추가 카운트
        print("\n[C] RAN4 BS ConformanceTest → ran4_ts_sections")
        ran4_bs_total = 0
        for spec in RAN4_CONFORMANCE_TEST_SPECS:
            cnt = count_by_spec(qc, "ran4_ts_sections", spec)
            if cnt > 0:
                ran4_bs_total += cnt
                print(f"  {spec:10s}: {cnt:6d}")
        print(f"  → 총: {ran4_bs_total}")

        # Apply
        print("\n[APPLY] payload SET 시작...")
        results = []
        results.append(apply_classtype(qc, "ran4_ts_sections", PERF_REQ_SPECS, "PerformanceRequirement"))
        for coll in ["ran5_ts_sections", "ran5_ts_sections_p12"]:
            results.append(apply_classtype(qc, coll, CONFORMANCE_TEST_SPECS, "ConformanceTest"))
        # RAN4 BS conformance test
        results.append(apply_classtype(qc, "ran4_ts_sections", RAN4_CONFORMANCE_TEST_SPECS, "ConformanceTest"))

        print("\n[Verification — payload SET 후 실측]")
        grand_verified = 0
        for r in results:
            grand_verified += r["verified_count"]
            print(f"  {r['collection']:35s} {r['classtype']:25s} verified: {r['verified_count']}")
        expected = perf_total + test_total + ran4_bs_total
        print(f"\n  Expected total: {expected} / Verified: {grand_verified}")
        if grand_verified == expected:
            print("  ✅ 일치")
        else:
            print(f"  🔴 DRIFT: {expected - grand_verified}")
            return 1

        return 0

    finally:
        qc.close()


if __name__ == "__main__":
    sys.exit(main())
