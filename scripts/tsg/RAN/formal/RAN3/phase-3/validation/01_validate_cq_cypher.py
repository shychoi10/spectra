#!/usr/bin/env python3
"""Phase-3 CQ 검증 — RAN3 Neo4j 에 CQ 데이터셋의 Cypher 를 모두 실행한다."""
import json, sys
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

# CQ에 고정된 식별자 값과 사용한 스키마가 KG에 존재하는지 검사한다. 행 수 판정과 별개다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402
DATASET = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-3" / "cq_test_dataset.json"
OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-3" / "cq_cypher_results.json"

URI = axis.bolt_uri("RAN3")
AUTH = credentials.neo4j_auth()

def run_cq(session, cq):
    try:
        result = session.run(cq["cypher"])
        rows = [dict(r) for r in result]
        expected = cq.get("expected_min_rows", 1)
        status = "PASS" if len(rows) >= expected else ("WARN" if rows else "FAIL")
        defects = guard_defects(session, cq, rows=rows)
        for d in defects:
            print(f"    [{cq['id']}] guard: {d}")
        if defects:
            status = "FAIL"
        return {"id": cq["id"], "status": status, "guard_defects": defects, "row_count": len(rows), "expected_min": expected, "sample": rows[:3]}
    except Exception as e:
        return {"id": cq["id"], "status": "ERROR", "error": str(e)[:200]}

def main():
    with open(DATASET) as f:
        data = json.load(f)
    # 검증 질문이 없는 데이터셋은 검사를 수행할 수 없으므로 오류로 종료합니다.
    if not data.get("questions"):
        sys.exit(f"ERROR: {DATASET} 에 questions 가 없습니다")
    driver = GraphDatabase.driver(URI, auth=AUTH)
    try:
        results = []
        counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "ERROR": 0}

        print(f"Running {len(data['questions'])} CQs against {URI}...\n")
        with driver.session() as s:
            for cq in data["questions"]:
                r = run_cq(s, cq)
                results.append(r)
                counts[r["status"]] += 1
                mark = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "ERROR": "💥"}[r["status"]]
                info = f"rows={r.get('row_count','?')} (need ≥{r.get('expected_min','?')})" if r["status"] != "ERROR" else r.get("error","")[:60]
                print(f"{mark} [{r['id']:8}] {r['status']:5} {info}")
    finally:
        active_error = sys.exc_info()[0] is not None
        try:
            driver.close()
        except BaseException:
            if not active_error:
                raise

    print(f"\n{'='*60}")
    print(f"SUMMARY: PASS {counts['PASS']} / WARN {counts['WARN']} / FAIL {counts['FAIL']} / ERROR {counts['ERROR']}")
    print(f"{'='*60}")

    write_text_atomic(OUTPUT, json.dumps({"summary": counts, "results": results},
                                         ensure_ascii=False, indent=2, default=str))
    print(f"\nSaved: {OUTPUT}")
    # WARN·가드 실패·실행 오류가 하나라도 있으면 종료 코드 1을 반환합니다.
    sys.exit(0 if counts["WARN"] + counts["FAIL"] + counts["ERROR"] == 0 else 1)

if __name__ == "__main__":
    main()
