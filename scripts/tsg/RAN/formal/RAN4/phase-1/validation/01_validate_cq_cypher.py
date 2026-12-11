#!/usr/bin/env python3
"""RAN4 Phase-1 CQ validation (25 CQs)."""
import json, sys
from datetime import datetime
from pathlib import Path
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

# CQ에 고정된 식별자 값과 사용한 스키마가 KG에 존재하는지 검사한다. 행 수 판정과 별개다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402
DATASET = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-1" / "cq_test_dataset.json"
OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-1" / "cq_cypher_results.json"

URI = axis.bolt_uri("RAN4")
AUTH = credentials.neo4j_auth()


def main():
    with open(DATASET) as f:
        data = json.load(f)
    questions = data.get("questions", [])
    if not questions:
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")

    driver = GraphDatabase.driver(URI, auth=AUTH)
    summary = {"PASS": 0, "FAIL": 0, "NO_DATA": 0, "ERROR": 0}
    results = []

    print(f"RAN4 Phase-1 CQ Validation ({len(questions)} CQs) — {URI}\n")
    with driver.session() as s:
        for cq in questions:
            cq_id = cq["id"]
            cypher = cq["cypher"]
            expected_min = cq.get("expected_min_rows", 1)
            try:
                r = s.run(cypher).data()
                rows = len(r)
                if rows >= expected_min:
                    status = "PASS"
                elif rows == 0:
                    status = "NO_DATA"
                else:
                    status = "FAIL"
                defects = guard_defects(s, cq)
                for d in defects:
                    print(f"    [{cq_id}] guard: {d}")
                if defects:
                    status = "FAIL"
                summary[status] += 1
                print(f"  {'OK' if status=='PASS' else 'WARN' if status=='NO_DATA' else 'FAIL'} {cq_id}: {status} (rows={rows}, expected>={expected_min})")
                results.append({"id": cq_id, "status": status, "guard_defects": defects, "rows": rows, "expected_min": expected_min})
            except Exception as e:
                summary["ERROR"] += 1
                results.append({"id": cq_id, "status": "ERROR", "error": str(e)[:200]})
                print(f"  ERR {cq_id}: ERROR - {str(e)[:100]}")

    driver.close()
    print(f"\nSummary: {summary}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w") as f:
        json.dump({
            "metadata": {"validated_at": datetime.now().isoformat(), "neo4j_uri": URI},
            "summary": summary,
            "results": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"Saved: {OUTPUT}")
    # PASS 가 아닌 CQ 가 하나라도 있으면(NO_DATA · 가드 FAIL 포함) 게이트는 닫히지 않는다.
    return 0 if summary["PASS"] == len(questions) else 1


if __name__ == "__main__":
    sys.exit(main())
