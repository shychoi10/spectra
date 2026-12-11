#!/usr/bin/env python3
"""
Run RAN3 Phase-2 CQ validation (Cypher-based).

Executes all configured CQs against Neo4j (port 7689) and checks:
- Query runs without error
- Returns expected_min_rows or more
"""

import json
import sys
from pathlib import Path
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# Neo4j 인증은 공통 credentials 모듈에서 읽습니다.
# 진입점별 기본 비밀번호를 추가하지 않고 같은 인증 설정을 사용합니다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# CQ에 지정된 식별자와 참조 스키마가 KG에 존재하는지 확인한다. 결과 행 수 판정과 별도로 수행한다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402
DATASET = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-2" / "cq_test_dataset.json"
OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-2" / "cq_cypher_results.json"

URI = axis.bolt_uri("RAN3")
AUTH = credentials.neo4j_auth()


def run_cq(session, cq: dict) -> dict:
    cypher = cq["cypher"]
    expected_min = cq.get("expected_min_rows", 1)
    try:
        result = session.run(cypher)
        rows = [dict(r) for r in result]
        status = "PASS" if len(rows) >= expected_min else ("WARN" if rows else "FAIL")
        defects = guard_defects(session, cq)
        for d in defects:
            print(f"    [{cq['id']}] guard: {d}")
        if defects:
            status = "FAIL"
        return {
            "id": cq["id"],
            "category": cq["category"],
            "question": cq["question"],
            "status": status,
            "guard_defects": defects,
            "row_count": len(rows),
            "expected_min": expected_min,
            "sample": rows[:3],  # First 3 rows only
        }
    except Exception as e:
        return {
            "id": cq["id"],
            "category": cq["category"],
            "status": "ERROR",
            "error": str(e),
        }


def main():
    with open(DATASET, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if not data.get("questions"):
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")

    driver = GraphDatabase.driver(URI, auth=AUTH)
    try:
        results = []
        pass_cnt = warn_cnt = fail_cnt = err_cnt = 0

        print(f"Running {len(data['questions'])} CQs against {URI}...\n")

        with driver.session() as session:
            for cq in data["questions"]:
                r = run_cq(session, cq)
                results.append(r)
                status = r["status"]
                if status == "PASS":
                    pass_cnt += 1
                    mark = "✅"
                elif status == "WARN":
                    warn_cnt += 1
                    mark = "⚠️"
                elif status == "FAIL":
                    fail_cnt += 1
                    mark = "❌"
                else:
                    err_cnt += 1
                    mark = "💥"
                rows_info = (
                    f"rows={r['row_count']} (need ≥{r['expected_min']})"
                    if status != "ERROR"
                    else f"err={r.get('error', '')[:80]}"
                )
                print(f"{mark} [{r['id']:8}] {status:4}  {rows_info}")
    finally:
        driver.close()

    summary = {
        "total": len(results),
        "pass": pass_cnt,
        "warn": warn_cnt,
        "fail": fail_cnt,
        "error": err_cnt,
    }

    print(f"\n{'='*60}")
    print(f"SUMMARY: PASS {pass_cnt} / WARN {warn_cnt} / FAIL {fail_cnt} / ERROR {err_cnt}")
    print(f"{'='*60}")

    out = {"summary": summary, "results": results}
    write_text_atomic(OUTPUT, json.dumps(out, ensure_ascii=False, indent=2, default=str))
    print(f"\nResults saved to: {OUTPUT}")

    # WARN·가드 실패·실행 오류가 하나라도 있으면 종료 코드 1을 반환합니다.
    sys.exit(0 if (warn_cnt + fail_cnt + err_cnt) == 0 else 1)


if __name__ == "__main__":
    main()
