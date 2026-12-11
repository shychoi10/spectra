#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_answer_flywheel_store.py — 답변 flywheel 저장소의 총계 정합 검사.

Spec: docs/capability/answer/flywheel/lessons/README.md · CLAUDE.md §0.5 · §5.2

taxonomy · patterns · fix_recipes · antipatterns 의 목록 길이를 선언된 총계와 대조한다.
stats 의 사이클 선언 파생식과 cycle- 접두사 기록 행 수도 확인한다. 과거 교훈의 진위·
실행 여부·효과, 참조 무결성·번호공간·doctrine 짝의 검증은 이 파일에서 제공하지 않는다.

규약
- 선언이 없는 칸은 대조하지 않습니다(없는 키를 0 으로 읽으면 분모 0 이 통과가 됩니다).
- exit 0 = 한 건 이상 선언을 대조했고 그 범위에서 불일치가 없음.
- 불일치 또는 대조할 선언 0건이면 exit 1. 전체 저장소 검증 완료 판정은 아니다.

LLM 호출: 0건. YAML 로드 + 길이 대조.
"""
from __future__ import annotations

__version__ = "1.0.0"

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
STORE = ROOT / "docs" / "capability" / "answer" / "flywheel" / "lessons"

#: 파일명과 항목 목록의 키. 항목 수를 집계할 목록 키를 지정한다.
COLLECTIONS = {
    "taxonomy": ("taxonomy.yaml", "categories"),
    "patterns": ("patterns.yaml", "patterns"),
    "recipes": ("fix_recipes.yaml", "recipes"),
    "antipatterns": ("antipatterns.yaml", "antipatterns"),
}

#: 파일명, 총계 선언의 키 경로, 대조할 collection을 지정한다.
#: 같은 총계의 선언이 여러 곳에 있으면 각각 실제 항목 수와 대조한다.
DECLARATIONS = [
    ("taxonomy.yaml", ("total_categories",), "taxonomy"),
    ("patterns.yaml", ("total_patterns",), "patterns"),
    ("patterns.yaml", ("compounding_metrics", "total_patterns"), "patterns"),
    ("fix_recipes.yaml", ("total_recipes",), "recipes"),
    ("antipatterns.yaml", ("total_antipatterns",), "antipatterns"),
    ("stats.yaml", ("cumulative", "total_patterns"), "patterns"),
    ("stats.yaml", ("cumulative", "total_recipes"), "recipes"),
    ("stats.yaml", ("cumulative", "total_taxonomy_categories"), "taxonomy"),
    ("stats.yaml", ("cumulative", "total_antipatterns"), "antipatterns"),
]


def load(name: str) -> dict:
    path = STORE / name
    if not path.exists():
        raise SystemExit(f"🔴 저장소 파일 부재: {path.relative_to(ROOT)}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def dig(doc: dict, keys: tuple[str, ...]):
    """키 경로의 선언값을 반환한다. 경로가 없으면 None을 반환해 0과 구분한다."""
    cur = doc
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def main() -> int:
    docs = {n: load(n) for n in sorted({f for f, _ in COLLECTIONS.values()} | {"stats.yaml"})}
    for name, doc in docs.items():
        if not isinstance(doc, dict):
            print(f"🔴 {name}: YAML 최상위는 매핑이어야 합니다")
            return 1
    actual = {}
    for label, (fname, key) in COLLECTIONS.items():
        items = docs[fname].get(key)
        if not isinstance(items, list):
            print(f"🔴 {fname}:{key} 가 리스트가 아니어서 항목 수를 집계할 수 없습니다")
            return 1
        actual[label] = len(items)

    bad = 0
    skipped = 0
    for fname, keys, label in DECLARATIONS:
        declared = dig(docs[fname], keys)
        where = f"{fname}:{'.'.join(keys)}"
        if declared is None:
            skipped += 1
            continue
        if type(declared) is not int or declared < 0 or declared != actual[label]:
            bad += 1
            print(f"🔴 {where} 선언={declared} 실측={actual[label]}")

    # cycles는 기록된 행만 담지만 out_of_cycle_batches에는 별도 행이 없는 실행도 포함된다.
    # 목록 길이를 전체 사이클 수로 간주하지 않고, 선언된 합산식과 번호가 있는 행 수를 대조한다.
    stats = docs["stats.yaml"]
    cum = stats.get("cumulative", {})
    rows = stats.get("cycles", [])
    if not isinstance(cum, dict) or not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("id"), str)
            or not row["id"].strip() for row in rows):
        print("🔴 stats.yaml: cumulative은 매핑, cycles는 id 문자열이 있는 행 목록이어야 합니다")
        return 1
    for key in ("total_cycles", "numbered_cycles", "out_of_cycle_batches"):
        value = cum.get(key)
        if value is not None and (type(value) is not int or value < 0):
            print(f"🔴 stats.cumulative.{key}: 0 이상의 정수여야 합니다")
            return 1
    if cum.get("total_cycles") is not None and any(
            cum.get(key) is None for key in ("numbered_cycles", "out_of_cycle_batches")):
        print("🔴 total_cycles 대조에 필요한 numbered_cycles와 out_of_cycle_batches를 선언하세요")
        return 1
    numbered = sum(1 for row in rows if row["id"].startswith("cycle-"))
    for label, declared, measured, note in (
        ("stats.cumulative.total_cycles",
         cum.get("total_cycles"),
         (cum.get("numbered_cycles") or 0) + (cum.get("out_of_cycle_batches") or 0),
         "numbered_cycles + out_of_cycle_batches (저장소가 선언한 파생식)"),
        ("stats.cumulative.numbered_cycles",
         cum.get("numbered_cycles"), numbered, "cycles 목록의 cycle-NN 행 수"),
    ):
        if declared is None:
            skipped += 1
            continue
        if declared != measured:
            bad += 1
            print(f"🔴 {label} 선언={declared} 실측={measured}  ← {note}")

    total = len(DECLARATIONS) + 2 - skipped
    print(f"\n실측: " + " · ".join(f"{k} {v}" for k, v in sorted(actual.items())))
    print(f"대조한 선언 {total}건 (선언 없어 건너뜀 {skipped}건) · 불일치 {bad}건")
    if total == 0:
        print("❌ 대조할 총계 선언이 없어 정합 검사를 수행하지 못했다")
        return 1
    if bad:
        print("❌ 총계 선언과 실측이 다릅니다. 선언과 항목 목록을 대조하세요")
        return 1
    print("✅ 총계 정합")
    return 0


if __name__ == "__main__":
    sys.exit(main())
