#!/usr/bin/env python3
"""RAN WG의 Neo4j에서 `_createdBy` 값과 연결 없는 노드 수를 조회한다.

첫 번째 노드 라벨과 `_createdBy` 값별로 건수·연결 없는 노드 수를 집계한다.
마커가 없는 노드는 이 조회의 대상에 포함하지 않는다.
사용:
    python3 scripts/common/data-integrity/detect_backfill_patterns.py [--strict]

--strict: orphan 이 1건 이상인 (라벨, 마커) 조합이 있으면 exit 1 (CI 통합용).
          orphan 없는 backfill 마커(🟡)는 표에만 나오고 세지 않는다.
WG 하나라도 Neo4j 조회가 실패하면 --strict 와 상관없이 exit 1 이다(재지 못한 WG 를 0건으로 읽지 않는다).

Spec: docs/common/standards/ — data-integrity 정책 참조.
LLM 호출: 0건 (정합 검증 / 데이터 무결성 검사 only).
"""
from __future__ import annotations
import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                            if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# Neo4j 자격증명은 공통 credentials 모듈에서 읽는다.
# 이 스크립트에는 별도 평문 자격증명이나 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic

#: 이 검출기가 도는 TSG. **사유**: 검사 대상 Neo4j 인스턴스가 RAN 에만 배정돼 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
PORTS = axis.http_ports(COVERED_TSGS)
PROJECT_ROOT = axis.PROJECT_ROOT


def neo(port: int, cypher: str) -> list:
    body = json.dumps({"statements": [{"statement": cypher}]}).encode()
    req = urllib.request.Request(
        f"http://localhost:{port}/db/neo4j/tx/commit", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": credentials.neo4j_http_authorization()},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    if d.get("errors"):
        raise ValueError(f"Neo4j query failed: {d['errors']}")
    # 성공한 빈 조회는 data=[]다. results/data 누락은 조회 실패로 구분한다.
    rows = d["results"][0]["data"]
    if not isinstance(rows, list):
        raise ValueError("Neo4j result data must be a list")
    return [row["row"] for row in rows]


def audit_wg(wg: str, port: int) -> dict:
    """지정한 WG의 `_createdBy` 값별 노드 수와 연결 없는 노드 수를 반환한다."""
    rows = neo(port, """
        MATCH (n)
        WHERE n._createdBy IS NOT NULL
        WITH labels(n)[0] AS label, n._createdBy AS marker, n, NOT (n)--() AS is_orphan
        RETURN label, marker, count(n) AS total, sum(CASE WHEN is_orphan THEN 1 ELSE 0 END) AS orphan_count
        ORDER BY orphan_count DESC, total DESC
    """)
    findings = []
    for label, marker, total, orphan in rows:
        # 이중 라벨 backfill 노드(예: Tdoc+CR)는 _createdBy가 list — 문자열 정규화
        if isinstance(marker, list):
            marker = "+".join(marker)
        findings.append({
            "label": label, "marker": marker,
            "total": total, "orphan": orphan,
            "alarm": "🔴" if orphan > 0 else "🟡" if "backfill" in (marker or "") and "recovery" not in (marker or "") else "✅",
        })
    return {"wg": wg, "findings": findings}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv[1:])

    results = []
    alarm_count = 0
    error_count = 0

    for wg, port in PORTS.items():
        try:
            r = audit_wg(wg, port)
            results.append(r)
            print(f"\n=== {wg} ===")
            if not r["findings"]:
                print("  (마커 0건)")
                continue
            print(f"  {'Label':<20} {'Marker':<48} {'Total':>8} {'Orphan':>8} Alarm")
            for f in r["findings"]:
                print(f"  {f['label']:<20} {f['marker']:<48} {f['total']:>8} {f['orphan']:>8} {f['alarm']}")
                if f["orphan"] > 0:
                    alarm_count += 1
        except Exception as exc:
            print(f"[{wg}] ERROR: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            error_count += 1

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "backfill_pattern_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, results)
    print(f"\nResults: {out}")
    print(f"\n=== Alarm count (orphan): {alarm_count} ===")
    if not PORTS:
        print("=== 검사 대상 WG 없음 ===")
        return 1
    if error_count:
        print(f"=== 조회 실패 WG {error_count}개: 그 WG 는 재지 못했다 ===")
        return 1

    if args.strict and alarm_count > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
