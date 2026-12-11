#!/usr/bin/env python3
"""
Phase-4 Step-3 Stage 3-1: CQ 15개 Cypher 검증 — Neo4j 직접 실행

Reads: logs/tsg/RAN/formal/RAN1/phase-4/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json

패턴: Phase-3 validate_cq_cypher.py 준수
Spec: tdoc_ontology_specs(CR).md §3, §4
"""

import json
import os
import sys
from datetime import datetime
from contextlib import closing
from pathlib import Path
from neo4j import GraphDatabase, READ_ACCESS

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명은 공통 credentials 모듈이 저장소 루트의 `.env`와 환경변수에서 읽는다.
# 개별 검증기에는 평문 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

# CQ에 지정된 식별자와 참조 스키마가 KG에 존재하는지 확인한다. 결과 행 수 판정과 별도로 수행한다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402

NEO4J_URI = axis.bolt_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

CQ_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-4" / "cq_test_dataset.json"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-4" / "cq_cypher_results.json"


def load_cq_dataset() -> tuple[dict, list[dict]]:
    with open(CQ_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["metadata"], data["questions"]


def serialize_value(val):
    """Convert Neo4j types to JSON-serializable."""
    if val is None:
        return None
    if isinstance(val, (int, float, str, bool)):
        return val
    if isinstance(val, list):
        return [serialize_value(v) for v in val]
    if isinstance(val, dict):
        return {k: serialize_value(v) for k, v in val.items()}
    return str(val)


def main():
    metadata, questions = load_cq_dataset()
    if not questions:
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")
    total = len(questions)
    print("=" * 70)
    print(f"Phase-4 CQ Validation: {total} questions (v{metadata['version']})")
    print("=" * 70)
    print()

    with closing(GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))) as driver:
        driver.verify_connectivity()

        results = []
        pass_count = 0
        no_data_count = 0
        fail_count = 0
        error_count = 0

        categories = {}

        with driver.session(default_access_mode=READ_ACCESS) as session:
            for i, cq in enumerate(questions, 1):
                cq_id = cq["id"]
                category = cq["category"]
                question = cq["question"]
                query = cq["cypher"]

                try:
                    result = session.run(query)
                    records = list(result)

                    defects = guard_defects(session, cq, rows=records)
                    for d in defects:
                        print(f"    [{cq_id}] guard: {d}")
                    if defects:
                        status = "FAIL"
                        fail_count += 1
                    elif len(records) >= cq.get("expected_min_rows", 1):
                        status = "PASS"
                        pass_count += 1
                    elif records:
                        status = "FAIL"
                        fail_count += 1
                    else:
                        status = "NO_DATA"
                        no_data_count += 1

                    answer_data = []
                    for rec in records[:5]:
                        answer_data.append(serialize_value(dict(rec)))

                    results.append({
                        "id": cq_id,
                        "category": category,
                        "question": question,
                        "query": query,
                        "status": status,
                        "guard_defects": defects,
                        "result_count": len(records),
                        "sample_answers": answer_data,
                    })

                    marker = status
                    print(
                        f"  [{i:2d}/{total}] {cq_id:<6s} {marker:7s} "
                        f"({len(records):4d} rows) {question[:50]}"
                    )

                except Exception as e:
                    error_count += 1
                    results.append({
                        "id": cq_id,
                        "category": category,
                        "question": question,
                        "query": query,
                        "status": "ERROR",
                        "error": str(e),
                        "result_count": 0,
                        "sample_answers": [],
                    })
                    print(f"  [{i:2d}/{total}] {cq_id:<6s} ERROR   {str(e)[:60]}")

                categories.setdefault(category, {"pass": 0, "no_data": 0, "error": 0})
                st = results[-1]["status"].lower()
                categories[category][st] = categories[category].get(st, 0) + 1


    # Save results
    output = {
        "metadata": {
            **metadata,
            "validation_date": datetime.now().isoformat(),
            "neo4j_uri": NEO4J_URI,
        },
        "summary": {
            "total": total,
            "pass": pass_count,
            "no_data": no_data_count,
            "fail": fail_count,
            "error": error_count,
            "pass_rate": round(pass_count / total * 100, 1) if total else 0,
        },
        "category_summary": categories,
        "results": results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(OUTPUT_PATH, output)

    # Print summary
    print()
    print("=" * 70)
    print(f"Summary: {pass_count} PASS / {no_data_count} NO_DATA / {fail_count} FAIL / {error_count} ERROR")
    print(f"Pass rate: {pass_count}/{total} ({pass_count/total*100:.1f}%)")
    print()
    print("Category breakdown:")
    for cat, counts in sorted(categories.items()):
        cat_total = sum(counts.values())
        p = counts.get("pass", 0)
        print(f"  {cat:25s}: {p}/{cat_total} PASS ({p/cat_total*100:.0f}%)")
    print()
    print(f"Results saved: {OUTPUT_PATH}")
    print("=" * 70)

    # NO_DATA·가드 FAIL·ERROR를 포함해 PASS가 아닌 CQ가 하나라도 있으면 종료 코드 1을 반환한다.
    sys.exit(0 if pass_count == len(questions) else 1)


if __name__ == "__main__":
    main()
