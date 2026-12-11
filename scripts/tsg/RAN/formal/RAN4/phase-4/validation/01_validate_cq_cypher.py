#!/usr/bin/env python3
"""
RAN4 Phase-4 CQ 15개 Cypher 검증

Reads: logs/tsg/RAN/formal/RAN4/phase-4/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN4/phase-4/cq_cypher_results.json

Spec: tdoc_ontology_specs(CR).md §3 CQ
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from contextlib import closing
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

# CQ에 고정된 식별자 값과 사용한 스키마가 KG에 존재하는지 검사한다. 행 수 판정과 별개다.
_CQ_GUARD = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_CQ_GUARD) not in sys.path:
    sys.path.append(str(_CQ_GUARD))
from cq_anchor_guard import guard_defects  # noqa: E402

# RAN4 Neo4j (port 7690)
NEO4J_URI = axis.bolt_uri("RAN4")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

CQ_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-4" / "cq_test_dataset.json"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-4" / "cq_cypher_results.json"


def load_cq_dataset() -> tuple[dict, list[dict]]:
    with open(CQ_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["metadata"], data["questions"]


def serialize_value(val):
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
    print(f"RAN4 Phase-4 CQ Validation: {total} questions (v{metadata['version']})")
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

        with driver.session() as session:
            for i, cq in enumerate(questions, 1):
                cq_id = cq["id"]
                category = cq["category"]
                question = cq["question"]
                query = cq["cypher"]

                try:
                    result = session.run(query)
                    records = list(result)

                    defects = guard_defects(session, cq, [dict(r) for r in records])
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

                    sample = None
                    if records:
                        sample = serialize_value(dict(records[0]))

                    entry = {
                        "id": cq_id,
                        "category": category,
                        "question": question,
                        "status": status,
                        "guard_defects": defects,
                        "row_count": len(records),
                        "sample": sample,
                    }

                except Exception as e:
                    status = "ERROR"
                    error_count += 1
                    entry = {
                        "id": cq_id,
                        "category": category,
                        "question": question,
                        "status": status,
                        "error": str(e),
                    }

                results.append(entry)
                categories.setdefault(category, []).append(status)

                icon = {"PASS": "✅", "NO_DATA": "⚠️", "FAIL": "❌", "ERROR": "❌"}.get(status, "?")
                row_info = f" ({entry.get('row_count', 0)} rows)" if 'row_count' in entry else ""
                print(f"  [{i:2d}/{total}] {icon} {cq_id}: {status}{row_info}")


    # 요약
    print()
    print("=" * 70)
    print("결과 요약")
    print("=" * 70)
    print(f"  PASS: {pass_count}/{total}")
    print(f"  NO_DATA: {no_data_count}/{total}")
    print(f"  FAIL: {fail_count}/{total}")
    print(f"  ERROR: {error_count}/{total}")
    print()

    for cat, statuses in sorted(categories.items()):
        cat_pass = statuses.count("PASS")
        print(f"  {cat}: {cat_pass}/{len(statuses)} PASS")

    # 결과 저장
    output = {
        "metadata": {
            **metadata,
            "validated_at": datetime.now().isoformat(),
            "neo4j_uri": NEO4J_URI,
        },
        "summary": {
            "total": total,
            "pass": pass_count,
            "no_data": no_data_count,
            "fail": fail_count,
            "error": error_count,
        },
        "results": results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(OUTPUT_PATH, output)

    print(f"\n결과: {OUTPUT_PATH}")

    # PASS 가 아닌 CQ 가 하나라도 있으면(NO_DATA · 가드 FAIL 포함) 게이트는 닫히지 않는다.
    return 0 if pass_count == total else 1


if __name__ == "__main__":
    sys.exit(main())
