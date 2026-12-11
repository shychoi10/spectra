#!/usr/bin/env python3
"""E-1 self-judging CQ 실행과 결과 기록의 공통 구현.

각 WG 진입점이 전달한 경로·연결을 사용한다. CQ 입력 전체를 검사한 뒤
접속하고, 정확히 한 행의 boolean True만 통과로 기록한다.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from neo4j import READ_ACCESS
from common.atomic_io import write_json_atomic


def load_questions(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("CQ 데이터셋은 객체여야 합니다")
    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("CQ 데이터셋에 questions 목록이 필요합니다")
    seen = set()
    for index, cq in enumerate(questions, 1):
        if not isinstance(cq, dict) or any(
                not isinstance(cq.get(key), str) or not cq[key].strip()
                for key in ("id", "category", "question", "cypher")):
            raise ValueError(f"CQ {index}: id/category/question/cypher 문자열이 필요합니다")
        if cq["id"] in seen:
            raise ValueError(f"중복 CQ id: {cq['id']}")
        seen.add(cq["id"])
    return questions


def run_validation(*, wg: str, root: Path, dataset: Path, output: Path,
                   version: str, connect) -> int:
    try:
        questions = load_questions(dataset)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"CQ 데이터셋 로드: {dataset.name} ({len(questions)}개)")
    print(f"E층 CQ 게이트: {wg} Phase-1 KG-stage {len(questions)}개 (self-judging)")
    results = []
    driver = connect()
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            for cq in questions:
                result = {"id": cq["id"], "category": cq["category"],
                          "question": cq["question"], "query": cq["cypher"]}
                try:
                    records = list(session.run(cq["cypher"]))
                    if len(records) != 1:
                        status = "FAIL"
                        detail = {"reason": f"기대 1행, 실제 {len(records)}행"}
                    else:
                        detail = dict(records[0])
                        status = "PASS" if detail.get("pass") is True else "FAIL"
                    result.update(status=status, row=detail)
                    marker = "✅" if status == "PASS" else "❌"
                    print(f"{marker} [{cq['id']}] {status} · {cq['category']} · {detail}")
                except Exception as exc:  # CQ 하나의 오류도 결과 파일에 남긴다.
                    result.update(status="FAIL", error=str(exc))
                    print(f"❌ [{cq['id']}] FAIL · {str(exc)[:80]}")
                results.append(result)
    finally:
        driver.close()

    total = len(questions)
    passed = sum(row["status"] == "PASS" for row in results)
    failed = total - passed
    print(f"PASS {passed}/{total} · FAIL {failed}/{total}")
    categories = {}
    for row in results:
        counts = categories.setdefault(row["category"], {"pass": 0, "fail": 0})
        counts["pass" if row["status"] == "PASS" else "fail"] += 1
    for category, counts in categories.items():
        print(f"  {category}: PASS {counts['pass']}/{sum(counts.values())}")
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output, {
        "metadata": {"version": version, "dataset": str(dataset.relative_to(root)),
                     "total": total, "pass": passed, "fail": failed,
                     "gate_100pct": passed == total},
        "results": results,
    })
    print(f"결과 저장: {output.relative_to(root)}")
    if failed:
        print(f"🔴 게이트 실패: {total}/{total} PASS 아님 → 다음 단계 금지 (§3.5)")
        return 1
    print(f"🟢 게이트 통과: {total}/{total} PASS")
    return 0
