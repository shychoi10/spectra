#!/usr/bin/env python3
"""
RAN5 Phase-1 CQ Validation: 25 CQ Cypher 검증
입력: logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json
출력: logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json
"""

import json
import sys
from pathlib import Path
from contextlib import closing
from neo4j import GraphDatabase, READ_ACCESS

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_text_atomic

# CQ에 고정된 식별자 값과 사용한 스키마가 KG에 존재하는지 검사한다. 행 수 판정과 별개다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402
CQ_INPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-1" / "cq_test_dataset.json"
CQ_OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-1" / "cq_cypher_results.json"

NEO4J_URI = axis.bolt_uri("RAN5")
AUTH = credentials.neo4j_auth()


def main():
    print("=" * 60)
    print("RAN5 Phase-1 CQ Cypher Validation")
    print("=" * 60)

    with open(CQ_INPUT, encoding="utf-8") as f:
        data = json.load(f)

    questions = data["questions"]
    if not questions:
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")
    print(f"CQ count: {len(questions)}")

    driver = GraphDatabase.driver(NEO4J_URI, auth=AUTH,
                                  max_connection_pool_size=1)

    results = []
    summary = {"PASS": 0, "WARN": 0, "FAIL": 0, "ERROR": 0}

    with closing(driver), driver.session(default_access_mode=READ_ACCESS) as session:
        for q in questions:
            qid = q["id"]
            cypher = q["cypher"]
            expected = q.get("expected_min_rows", 1)

            try:
                records = list(session.run(cypher))
                row_count = len(records)
                if row_count >= expected:
                    status = "PASS"
                elif row_count > 0:
                    status = "WARN"
                else:
                    status = "FAIL" if expected > 0 else "PASS"
                defects = guard_defects(session, q, rows=[dict(r) for r in records])
                for d in defects:
                    print(f"    [{qid}] guard: {d}")
                if defects:
                    status = "FAIL"
                sample = [dict(r) for r in records[:3]]
                result = {
                    "id": qid,
                    "question": q.get("question", ""),
                    "status": status,
                    "guard_defects": defects,
                    "row_count": row_count,
                    "expected_min": expected,
                    "sample": sample,
                }
            except Exception as e:
                status = "ERROR"
                result = {
                    "id": qid,
                    "question": q.get("question", ""),
                    "status": "ERROR",
                    "error": str(e)[:300],
                    "row_count": 0,
                    "expected_min": expected,
                }

            summary[status] += 1
            icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "ERROR": "🚨"}[status]
            print(f"  {icon} {qid}: {status} (rows={result['row_count']}, expected≥{expected})")
            results.append(result)

    output = {
        "summary": summary,
        "total": len(questions),
        "results": results,
    }

    write_text_atomic(CQ_OUTPUT, json.dumps(output, ensure_ascii=False, indent=2, default=str))

    print("\n--- Summary ---")
    print(f"  PASS: {summary['PASS']}")
    print(f"  WARN: {summary['WARN']}")
    print(f"  FAIL: {summary['FAIL']}")
    print(f"  ERROR: {summary['ERROR']}")
    print(f"\nSaved: {CQ_OUTPUT}")

    # PASS 가 아닌 CQ 가 하나라도 있으면(WARN · 가드 FAIL 포함) 게이트는 닫히지 않는다.
    if summary["PASS"] < len(questions):
        sys.exit(1)


if __name__ == "__main__":
    main()
