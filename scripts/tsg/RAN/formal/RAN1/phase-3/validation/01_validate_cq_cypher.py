#!/usr/bin/env python3
"""
Phase-3 CQ 검증 — RAN1 Neo4j 에 CQ 데이터셋의 Cypher 를 모두 실행한다.

Reads: logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from neo4j import GraphDatabase, READ_ACCESS

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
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

NEO4J_URI = axis.bolt_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

CQ_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-3" / "cq_test_dataset.json"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-3" / "cq_cypher_results.json"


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
    # 빈 데이터셋은 검사한 것이 없으므로 통과가 아니다(나눗셈·게이트가 모두 무의미해진다).
    if not questions:
        sys.exit(f"ERROR: {CQ_PATH} 에 questions 가 없습니다")
    print("=" * 70)
    print(f"CQ Validation: {len(questions)} questions (v{metadata['version']})")
    print("=" * 70)
    print()

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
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

                    defects = guard_defects(session, cq, rows=[dict(r) for r in records])
                    for d in defects:
                        print(f"    [{cq_id}] guard: {d}")
                    if defects:
                        status = "FAIL"
                        fail_count += 1
                    elif len(records) >= cq.get("expected_min_rows", 1):
                        status = "PASS"
                        pass_count += 1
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
                        "status": status,
                        "guard_defects": defects,
                        "result_count": len(records),
                        "sample_answers": answer_data,
                    })

                    marker = status
                    print(f"  [{i:3d}/{len(questions)}] {cq_id} {marker:7s} ({len(records):4d} rows) {question[:50]}")

                except Exception as e:
                    error_count += 1
                    results.append({
                        "id": cq_id,
                        "category": category,
                        "question": question,
                        "status": "ERROR",
                        "error": str(e),
                        "result_count": 0,
                        "sample_answers": [],
                    })
                    print(f"  [{i:3d}/{len(questions)}] {cq_id} ERROR   {str(e)[:60]}")

                categories.setdefault(category, {"pass": 0, "no_data": 0, "error": 0})
                categories[category][results[-1]["status"].lower()] = \
                    categories[category].get(results[-1]["status"].lower(), 0) + 1

    finally:
        active_error = sys.exc_info()[0] is not None
        try:
            driver.close()
        except BaseException:
            if not active_error:
                raise


    # Save results
    output = {
        "metadata": {
            **metadata,
            "validation_date": datetime.now().isoformat(),
            "neo4j_uri": NEO4J_URI,
        },
        "summary": {
            "total": len(questions),
            "pass": pass_count,
            "no_data": no_data_count,
            "fail": fail_count,
            "error": error_count,
            "pass_rate": round(pass_count / len(questions) * 100, 1),
        },
        "category_summary": categories,
        "results": results,
    }

    write_text_atomic(OUTPUT_PATH, json.dumps(output, ensure_ascii=False, indent=2))

    # Print summary
    print()
    print("=" * 70)
    print(f"Summary: {pass_count} PASS / {no_data_count} NO_DATA / {fail_count} FAIL / {error_count} ERROR")
    print(f"Pass rate: {pass_count}/{len(questions)} ({pass_count/len(questions)*100:.1f}%)")
    print()
    print("Category breakdown:")
    for cat, counts in sorted(categories.items()):
        total = sum(counts.values())
        p = counts.get("pass", 0)
        print(f"  {cat:30s}: {p}/{total} PASS ({p/total*100:.0f}%)")
    print()
    print(f"Results saved: {OUTPUT_PATH}")
    print("=" * 70)

    # PASS 가 아닌 CQ 가 하나라도 있으면(NO_DATA · 가드 FAIL 포함) 게이트는 닫히지 않는다.
    sys.exit(0 if pass_count == len(questions) else 1)


if __name__ == "__main__":
    main()
