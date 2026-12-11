#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_step_numbering.py — 스텝 번호의 단일 정본 검사.

Spec: docs/capability/feature-planning/README.md §3 · docs/capability/feature-planning/steps/process.md §2

`--resume-step`과 `--stop-step`은 실행기의 스텝 번호를 받습니다. 문서의 번호가
실행기와 다르면 사용자가 의도한 단계와 실제 실행 범위가 달라집니다. 이 검사기는
`run_case.py`의 `STEPS` 선언을 기준으로 다음 두 표의 번호와 순서를 확인합니다.

- README §3: `(라벨, 모듈)` 쌍과 순서를 확인합니다.
- process.md §2: 스텝 라벨과 순서를 확인합니다.

표를 찾지 못하거나 선언과 일치하지 않으면 종료 코드 1을 반환합니다. 두 표가
모두 일치하면 종료 코드 0을 반환합니다.

LLM 호출: 0건. 실행기 소스와 문서 표를 읽어 대조합니다.

## Changelog
- 1.0.0: 신설.
"""
from __future__ import annotations

__version__ = "1.0.0"

import ast
import re
import sys
from pathlib import Path

from markdown_structure import fence_mask

ROOT = Path(__file__).resolve().parents[3]
RUNNER = ROOT / "scripts" / "capability" / "feature-planning" / "run_case.py"
README = ROOT / "docs" / "capability" / "feature-planning" / "README.md"
PROCESS = ROOT / "docs" / "capability" / "feature-planning" / "steps" / "process.md"

# 표의 행 — `| 5a | `bounds_probe.py` | ... |`
README_ROW = re.compile(r"^\|\s*([0-9]+[a-z]?)\s*\|\s*`([A-Za-z0-9_]+\.py)`\s*\|")
# 표의 행 — `| [5a bounds probe](step_5_synthesis.md) | ... |`
PROCESS_ROW = re.compile(r"^\|\s*\[\s*([0-9]+[a-z]?)\s+[^\]]*\]\([^)]*\)\s*\|")


def runner_steps() -> list[tuple[str, str]]:
    """실행기의 `STEPS` 선언을 AST에서 읽는다.

    실행기를 import하지 않으므로 경로 확인이나 모듈 로드 등의 초기화 없이
    스텝 선언을 검사할 수 있다. 소스를 읽거나 파싱할 수 없으면 오류를 전달한다.
    """
    tree = ast.parse(RUNNER.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "STEPS" for t in node.targets):
            continue
        out = []
        for elt in node.value.elts:
            label = ast.literal_eval(elt.elts[1])
            module = ast.literal_eval(elt.elts[2])
            out.append((label, module))
        return out
    raise SystemExit(f"[FAIL] {RUNNER.name} 에서 STEPS 선언을 찾지 못했다")


def table_rows(path: Path, pattern: re.Pattern, with_module: bool,
               section: str | None = None) -> list:
    """본문의 지정 절에서 표를 읽으며 코드 블록의 예시는 제외한다."""
    rows = []
    lines = path.read_text(encoding="utf-8").splitlines()
    active, level = section is None, None
    for line, fenced in zip(lines, fence_mask(lines)):
        if fenced:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if section is not None and heading:
            depth, title = len(heading.group(1)), heading.group(2)
            if active and depth <= level:
                break
            if not active and re.match(rf"^{re.escape(section)}\.(?:\s|$)", title):
                active, level = True, depth
        if not active:
            continue
        m = pattern.match(line.strip())
        if m:
            rows.append((m.group(1), m.group(2)) if with_module else m.group(1))
    return rows


def main() -> int:
    steps = runner_steps()
    print(f"정본 run_case.STEPS: {len(steps)}행 — " + " · ".join(l for l, _ in steps))

    bad = []

    got = table_rows(README, README_ROW, True, section="3")
    if not got:
        bad.append(f"README.md §3 스텝 표를 찾지 못했다 (행 0건)")
    elif got != steps:
        bad.append(f"README.md §3 표 ≠ STEPS\n    문서: {got}\n    러너: {steps}")

    want_labels = [l for l, _ in steps]
    got_labels = table_rows(PROCESS, PROCESS_ROW, False, section="2")
    if not got_labels:
        bad.append("process.md §2 스텝 표를 찾지 못했다 (행 0건)")
    elif got_labels != want_labels:
        bad.append(f"process.md §2 표 라벨 ≠ STEPS\n    문서: {got_labels}\n    러너: {want_labels}")

    if bad:
        for b in bad:
            print(f"  [FAIL] {b}")
        print(f"\n❌ 스텝 번호 불일치 {len(bad)}건 — 정본은 run_case.py 의 STEPS 다")
        return 1

    print(f"대조한 표 2벌 (README §3 · process.md §2) · 불일치 0건")
    print("✅ 스텝 번호 정합")
    return 0


if __name__ == "__main__":
    sys.exit(main())
