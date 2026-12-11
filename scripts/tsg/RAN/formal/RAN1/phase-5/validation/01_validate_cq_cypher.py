#!/usr/bin/env python3
"""
Phase-5 Step-3: CQ Cypher Validation
- 입력: logs/tsg/RAN/formal/RAN1/phase-5/cq_test_dataset.json (18개 CQ)
- 출력: logs/tsg/RAN/formal/RAN1/phase-5/cq_cypher_results.json

Spec: docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md §4
"""

import json
import os
import sys
from datetime import datetime
from contextlib import closing
from pathlib import Path
from neo4j import GraphDatabase, READ_ACCESS

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 공용 credentials 모듈이 저장소 루트의 .env와 환경변수에서 자격증명을 읽는다.
# 각 검증기에는 별도의 평문 기본 비밀번호를 두지 않는다.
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

CQ_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-5" / "cq_test_dataset.json"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-5" / "cq_cypher_results.json"


def load_cq_dataset() -> tuple[dict, list[dict]]:
    with open(CQ_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    for question in data['questions']:
        minimum = question.get('expected_min_rows', 1)
        if type(minimum) is not int or minimum < 0:
            raise ValueError(f"{question.get('id')}: expected_min_rows must be a nonnegative integer")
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
    total_questions = len(questions)

    print("=" * 70)
    print(f"Phase-5 CQ Validation: {total_questions} questions (v{metadata['version']})")
    print("=" * 70)
    print()

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    with closing(driver):
        driver.verify_connectivity()

        results = []
        pass_count = 0
        no_data_count = 0
        fail_count = 0
        error_count = 0

        category_stats = {}

        with driver.session(default_access_mode=READ_ACCESS) as session:
            for i, cq in enumerate(questions, 1):
                cq_id = cq["id"]
                category = cq["category"]
                question = cq["question"]
                query = cq["cypher"]

                try:
                    result = session.run(query)
                    records = list(result)
                    minimum = cq.get('expected_min_rows', 1)

                    defects = guard_defects(session, cq, rows=[dict(record) for record in records])
                    for d in defects:
                        print(f"    [{cq_id}] guard: {d}")
                    if defects:
                        status = "FAIL"
                        fail_count += 1
                    elif len(records) >= minimum:
                        status = "PASS"
                        pass_count += 1
                    elif not records:
                        status = "NO_DATA"
                        no_data_count += 1
                    else:
                        status = "FAIL"
                        fail_count += 1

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
                    print(f"  [{i:3d}/{total_questions}] {cq_id} {marker:7s} ({len(records):4d} rows) {question[:40]}")

                except Exception as e:
                    status = "ERROR"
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
                    print(f"  [{i:3d}/{total_questions}] {cq_id} ERROR   {str(e)[:50]}")

                # 카테고리별 통계
                if category not in category_stats:
                    category_stats[category] = {"pass": 0, "no_data": 0, "fail": 0, "error": 0}

                if status == "PASS":
                    category_stats[category]["pass"] += 1
                elif status == "NO_DATA":
                    category_stats[category]["no_data"] += 1
                elif status == "FAIL":
                    category_stats[category]["fail"] += 1
                else:
                    category_stats[category]["error"] += 1


    # 결과 저장
    output_data = {
        "metadata": {
            **metadata,
            "validation_date": datetime.now().isoformat(),
            "total_questions": total_questions,
            "pass_count": pass_count,
            "no_data_count": no_data_count,
            "fail_count": fail_count,
            "error_count": error_count,
        },
        "category_stats": category_stats,
        "results": results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(OUTPUT_PATH, output_data)

    # 요약 출력
    print()
    print("=" * 70)
    print("📊 Validation Summary")
    print("=" * 70)
    print(f"  Total Questions: {total_questions}")
    print(f"  ✅ PASS:    {pass_count}")
    print(f"  ⚠️  NO_DATA: {no_data_count}")
    print(f"  ❌ FAIL:    {fail_count}")
    print(f"  ❌ ERROR:   {error_count}")
    print()

    # 카테고리별 통계
    print("📋 By Category:")
    for cat, stats in category_stats.items():
        total = sum(stats.values())
        print(f"  {cat}: {stats['pass']}/{total} PASS")

    print()
    print(f"📝 Results saved to: {OUTPUT_PATH}")

    # NO_DATA·FAIL·ERROR가 하나라도 있으면 종료 코드 1을 반환한다.
    if pass_count < total_questions:
        print(f"\n⚠️  {total_questions - pass_count} CQ 가 PASS 가 아님 - please review")
        sys.exit(1)


if __name__ == "__main__":
    main()
