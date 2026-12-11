#!/usr/bin/env python3
"""RAN의 Qdrant classType 분포와 Neo4j 엔티티 라벨 수를 읽어 비교합니다.

--strict는 코드에 고정된 분류 수 기준선의 감소를 검사합니다.
접속 실패·누락 컬렉션을 모두 실패로 판정하는 검사는 아닙니다.
Qdrant와 Neo4j를 수정하지 않으며 LLM을 호출하지 않습니다.
기준선과 분류 목록은 실행 코드에서 확인합니다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from qdrant_client import QdrantClient
from neo4j import GraphDatabase, READ_ACCESS

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 자격증명은 저장소 루트의 `.env` 를 공통 credentials 모듈로 읽는다.
# 호출부에 평문 기본값을 추가하면 공통 자격증명과 다른 값이 사용될 수 있다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

V2_CLASSES = ["RRCParameter", "CapabilityItem", "Procedure",
              "PerformanceRequirement", "ConformanceTest"]

# Coverage baseline (post-enrichment 직후 측정)
BASELINE = {
    "ran2_ts_asn1_chunks":      {"RRCParameter": 2255},
    "ran2_ts_capabilities":     {"CapabilityItem": 1716},
    "ran2_ts_ie_descriptions":  {"RRCParameter": 723},
    "ran3_ts_asn1_chunks":      {"RRCParameter": 2995},
    "ran4_ts_sections":         {"PerformanceRequirement": 10760, "ConformanceTest": 1825},
    "ran5_ts_sections":         {"ConformanceTest": 9268},
    "ran5_ts_sections_p12":     {"ConformanceTest": 18268},
    "ran1_ts_sections":         {"Procedure": 139},
    "ran2_ts_sections":         {"Procedure": 116, "CapabilityItem": 210},
    "ran3_ts_sections":         {"Procedure": 99},
}


def audit_qdrant(qc: QdrantClient) -> dict:
    """5 RAN Qdrant collections classType 분포."""
    cols = sorted([c.name for c in qc.get_collections().collections
                   if c.name.startswith("ran") and "ts_" in c.name])
    result = {}
    for coll in cols:
        try:
            cnt = qc.count(collection_name=coll, exact=True).count
        except Exception:
            continue
        # ScroLL all to get classType distribution (large collections may be slow)
        type_cnt = Counter()
        offset = None
        while True:
            batch, offset = qc.scroll(collection_name=coll, limit=1000,
                                       with_payload=True, with_vectors=False, offset=offset)
            for p in batch:
                type_cnt[p.payload.get("classType", "(unset)")] += 1
            if offset is None:
                break
        result[coll] = {"total": cnt, "classTypes": dict(type_cnt)}
    return result


def audit_neo4j(wg: str, auth: tuple[str, str]) -> dict:
    """파티션별 Neo4j v2 label 분포. 접속 URI 는 레지스트리에서 가져온다."""
    uri = axis.bolt_uri(wg)
    d = None
    try:
        d = GraphDatabase.driver(uri, auth=auth)
        with d.session(default_access_mode=READ_ACCESS) as s:
            labels = s.execute_read(lambda tx: tx.run("CALL db.labels() YIELD label RETURN label").value())
            v2_counts = {}
            for cls in V2_CLASSES:
                if cls in labels:
                    cnt = s.execute_read(lambda tx: tx.run(f"MATCH (n:{cls}) RETURN count(n) AS c").single()["c"])
                    v2_counts[cls] = cnt
            section_cnt = s.execute_read(lambda tx: tx.run("MATCH (s:Section) RETURN count(s) AS c").single()["c"])
        return {"uri": uri, "section_total": section_cnt, "v2_labels": v2_counts}
    except Exception as e:
        return {"uri": uri, "error": str(e)}
    finally:
        if d is not None:
            d.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true",
                    help="기존 baseline 대비 chunk 수 감소 시 exit 1 (회귀 방지)")
    ap.add_argument("--qdrant-only", action="store_true")
    ap.add_argument("--neo4j-only", action="store_true")
    args = ap.parse_args()

    drift = []

    if not args.neo4j_only:
        print("=" * 78)
        print("Qdrant classType coverage")
        print("=" * 78)
        qc = QdrantClient(host="localhost", port=6333)
        try:
            qd_result = audit_qdrant(qc)
        finally:
            qc.close()
        for coll, info in qd_result.items():
            unset = info["classTypes"].get("(unset)", 0)
            classified = info["total"] - unset
            pct = 100 * classified / max(info["total"], 1)
            print(f"\n  [{coll}] total={info['total']:7d}  classified={classified:7d} ({pct:.1f}%)")
            classes = dict.fromkeys(set(info['classTypes']) | set(BASELINE.get(coll, {})), 0)
            classes.update(info['classTypes'])
            for ct, cnt in sorted(classes.items(), key=lambda x: (-x[1], x[0])):
                if ct != "(unset)":
                    marker = ""
                    base = BASELINE.get(coll, {}).get(ct)
                    if base and cnt < base:
                        drift.append(f"🔴 REGRESSION: {coll} {ct} = {cnt} (baseline {base})")
                        marker = " 🔴"
                    print(f"    {ct:25s}: {cnt:6d}{marker}")

    if not args.qdrant_only:
        print(f"\n{'=' * 78}")
        print("Neo4j v2 label coverage")
        print("=" * 78)
        auth = credentials.neo4j_auth()
        for wg in axis.wgs_of("RAN"):
            info = audit_neo4j(wg, auth)
            if "error" in info:
                print(f"\n  [{wg} {info['uri']}]: ❌ {info['error'][:80]}")
                continue
            print(f"\n  [{wg} {info['uri']}]  total Section={info['section_total']}")
            if not info["v2_labels"]:
                print("    (v2 label 없음)")
            for cls, cnt in info["v2_labels"].items():
                print(f"    :{cls:25s}: {cnt:6d}")

    if drift:
        print(f"\n{'=' * 78}")
        for d in drift:
            print(d)
        if args.strict:
            sys.exit(1)
    else:
        print("\n✅ Baseline 회귀 0건")

    sys.exit(0)


if __name__ == "__main__":
    main()
