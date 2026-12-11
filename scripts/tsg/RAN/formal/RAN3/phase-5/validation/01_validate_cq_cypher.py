#!/usr/bin/env python3
"""RAN3 Phase-5 CQ validation."""
import json, sys
from pathlib import Path
from contextlib import closing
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
DATASET = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-5" / "cq_test_dataset.json"
OUTPUT = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-5" / "cq_cypher_results.json"
URI = axis.bolt_uri("RAN3")
AUTH = credentials.neo4j_auth()

def main():
    with open(DATASET) as f:
        data = json.load(f)
    if not data.get("questions"):
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")
    with closing(GraphDatabase.driver(URI, auth=AUTH)) as driver:
        results = []; counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "ERROR": 0}
        print(f"Running {len(data['questions'])} CQs...\n")
        with driver.session() as s:
            for cq in data["questions"]:
                try:
                    rows = list(s.run(cq["cypher"]))
                    exp = cq.get("expected_min_rows", 1)
                    status = "PASS" if len(rows) >= exp else ("WARN" if rows else "FAIL")
                    defects = guard_defects(s, cq, [dict(r) for r in rows])
                    for d in defects:
                        print(f"    [{cq['id']}] guard: {d}")
                    if defects:
                        status = "FAIL"
                    results.append({"id": cq["id"], "status": status, "guard_defects": defects, "row_count": len(rows), "expected_min": exp})
                except Exception as e:
                    status = "ERROR"
                    results.append({"id": cq["id"], "status": "ERROR", "error": str(e)[:200]})
                counts[status] += 1
                mark = {"PASS":"✅","WARN":"⚠️","FAIL":"❌","ERROR":"💥"}[status]
                info = f"rows={results[-1].get('row_count','?')}" if status != "ERROR" else results[-1].get("error","")[:60]
                print(f"{mark} [{cq['id']:8}] {status:5} {info}")
    print(f"\n{'='*60}\nSUMMARY: PASS {counts['PASS']} / WARN {counts['WARN']} / FAIL {counts['FAIL']} / ERROR {counts['ERROR']}\n{'='*60}")
    write_text_atomic(OUTPUT, json.dumps({"summary": counts, "results": results},
        ensure_ascii=False, indent=2, default=str, allow_nan=False) + "\n")
    # PASS가 아닌 CQ가 하나라도 있으면(WARN·가드 실패·실행 오류 포함) 종료 코드 1을 반환합니다.
    sys.exit(0 if counts["WARN"] + counts["FAIL"] + counts["ERROR"] == 0 else 1)

if __name__ == "__main__":
    main()
