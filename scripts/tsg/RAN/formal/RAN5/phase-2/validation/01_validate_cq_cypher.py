#!/usr/bin/env python3
"""
Run RAN5 Phase-2 CQ validation (Cypher-based).

Executes all 16 CQs against Neo4j (port 7691) and checks:
- Query runs without error
- Returns expected_min_rows or more

RAN4 대비 차이:
- CQ 16개 (RAN4는 18개: Agreement/WA 관련 CQ 제외)
- DB 포트: 7691 (RAN5 Phase-1)
- Conclusion만 (Agreement/WA 없음)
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
DATASET = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-2" / "cq_test_dataset.json"
OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-2" / "cq_cypher_results.json"

URI = axis.bolt_uri("RAN5")
AUTH = credentials.neo4j_auth()


def run_cq(session, cq: dict) -> dict:
    cypher = cq["cypher"]
    expected_min = cq.get("expected_min_rows", 1)
    try:
        result = session.run(cypher)
        rows = [dict(r) for r in result]
        status = "PASS" if len(rows) >= expected_min else ("WARN" if rows else "FAIL")
        defects = guard_defects(session, cq, rows=rows)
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
            "sample": rows[:3],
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
    results = []
    pass_cnt = warn_cnt = fail_cnt = err_cnt = 0

    print(f"Running {len(data['questions'])} CQs against {URI}...\n")

    with closing(driver), driver.session(default_access_mode=READ_ACCESS) as session:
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

    # PASS 가 아닌 CQ 가 하나라도 있으면(WARN · 가드 FAIL 포함) 게이트는 닫히지 않는다.
    sys.exit(0 if (warn_cnt + fail_cnt + err_cnt) == 0 else 1)


if __name__ == "__main__":
    main()
