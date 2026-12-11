#!/usr/bin/env python3
"""
CQ Validation: Phase-1 Tdoc 메타데이터 검색/분석 질문 검증 (RAN2)
- cq_test_dataset.json에서 CQ를 읽어 직접 Cypher 쿼리로 Neo4j 검증
- 상세 답변 포함 리포트 생성
- dataset_hash 메타데이터 추가 (캐시 버전 관리)

Single Source of Truth: logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json

Spec: docs/tsg/RAN/formal/RAN2/phase-1/step2_database.md
Ontology: Tdoc 메타데이터 CQ의 신원·결과 행 검증 계약.
Cycle: 적재 → READ 세션 CQ 검증 → 결과 파일 게시.
배경: 질의 결과를 guard에 전달하고 완성된 결과를 원자적으로 게시한다.
사용: .venv/bin/python -B scripts/tsg/RAN/formal/RAN2/phase-1/validation/01_validate_cq_cypher.py
LLM: 이 검증기는 Cypher 결과와 선언된 CQ 계약으로 상태를 판정한다.
"""

import json
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, READ_ACCESS

# 공통 모듈 경로 추가
PROJECT_ROOT = Path(__file__).resolve().parents[7]
load_dotenv(PROJECT_ROOT / ".env")
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "llm_quality"))
from cache_utils import get_cache_metadata_with_hash

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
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

URI = axis.bolt_uri("RAN2")
AUTH = credentials.neo4j_auth()

CQ_DATASET_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-1" / "cq_test_dataset.json"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-1" / "cq_cypher_results.json"


def load_cq_dataset() -> list[dict]:
    """CQ 데이터셋 로드 (Single Source of Truth)."""
    with open(CQ_DATASET_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    questions = data["questions"]
    version = data.get("metadata", {}).get("version", "unknown")
    print(f"CQ 데이터셋 로드: {CQ_DATASET_PATH.name} (v{version}, {len(questions)}개)")
    return questions


def run_validation():
    """CQ 검증 실행"""
    # Load from JSON (Single Source of Truth)
    questions = load_cq_dataset()
    if not questions:
        sys.exit("ERROR: CQ 데이터셋에 questions 가 없습니다")

    driver = GraphDatabase.driver(URI, auth=AUTH)
    results = []

    print("=" * 80)
    print(f"CQ Validation: Phase-1 Tdoc 메타데이터 {len(questions)}개 질문 검증 (RAN2)")
    print("=" * 80)
    print(f"시작 시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    pass_count = 0
    no_data_count = 0
    fail_count = 0

    with closing(driver), driver.session(default_access_mode=READ_ACCESS) as session:
        for cq in questions:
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
                elif len(records) > 0:
                    status = "PASS"
                    pass_count += 1
                else:
                    status = "NO_DATA"
                    no_data_count += 1

                # 결과 저장
                answer_data = []
                for rec in records[:5]:  # 최대 5개만 저장
                    rec_dict = dict(rec)
                    answer_data.append(rec_dict)

                results.append({
                    "id": cq_id,
                    "category": category,
                    "question": question,
                    "query": query,
                    "status": status,
                    "guard_defects": defects,
                    "result_count": len(records),
                    "sample_answers": answer_data
                })

                print(f"[{cq_id}] {status} ({len(records)}건) - {category}: {question[:50]}...")

            except Exception as e:
                fail_count += 1
                results.append({
                    "id": cq_id,
                    "category": category,
                    "question": question,
                    "query": query,
                    "status": "FAIL",
                    "error": str(e),
                    "result_count": 0,
                    "sample_answers": []
                })
                print(f"[{cq_id}] FAIL - {str(e)[:50]}")

    total = len(questions)

    # 요약 출력
    print()
    print("=" * 80)
    print("검증 결과 요약")
    print("=" * 80)
    print(f"PASS: {pass_count}개 ({pass_count * 100 // total}%)")
    print(f"NO_DATA: {no_data_count}개 ({no_data_count * 100 // total}%)")
    print(f"FAIL: {fail_count}개 ({fail_count * 100 // total}%)")
    print(f"PASS율: {pass_count * 100 // total}% (NO_DATA는 PASS에 포함하지 않음)")
    print(f"쿼리 실행률 (참고): {(pass_count + no_data_count) * 100 // total}%")

    # 카테고리별 결과
    print()
    print("카테고리별 결과:")
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"pass": 0, "no_data": 0, "fail": 0}
        if r["status"] == "PASS":
            categories[cat]["pass"] += 1
        elif r["status"] == "NO_DATA":
            categories[cat]["no_data"] += 1
        else:
            categories[cat]["fail"] += 1

    for cat, counts in categories.items():
        cat_total = counts["pass"] + counts["no_data"] + counts["fail"]
        print(f"  {cat}: PASS {counts['pass']}/{cat_total}, NO_DATA {counts['no_data']}, FAIL {counts['fail']}")

    # NO_DATA 상세
    no_data_items = [r for r in results if r["status"] == "NO_DATA"]
    if no_data_items:
        print()
        print("NO_DATA 상세:")
        for r in no_data_items:
            print(f"  [{r['id']}] {r['question'][:60]}...")

    # FAIL 상세
    fail_items = [r for r in results if r["status"] == "FAIL"]
    if fail_items:
        print()
        print("FAIL 상세:")
        for r in fail_items:
            reason = r.get("error") or "; ".join(r.get("guard_defects", []))
            print(f"  [{r['id']}] {reason[:80]}")

    # 결과 저장 (dataset_hash 포함)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    metadata = get_cache_metadata_with_hash(
        dataset_path=CQ_DATASET_PATH,
        version="1.1",
        total=total,
        pass_count=pass_count,
        no_data=no_data_count,
        fail=fail_count
    )

    write_json_atomic(OUTPUT_PATH, {
        "metadata": metadata,
        "results": results
    })

    print(f"\n결과 저장: {OUTPUT_PATH}")

    return results


if __name__ == "__main__":
    # PASS 가 아닌 CQ 가 하나라도 있으면(NO_DATA 포함) 게이트는 닫히지 않는다.
    sys.exit(0 if all(r["status"] == "PASS" for r in run_validation()) else 1)
