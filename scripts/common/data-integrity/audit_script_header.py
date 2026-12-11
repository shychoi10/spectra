#!/usr/bin/env python3
"""audit_script_header.py — 모든 scripts/ Python 파일의 모듈 헤더 일관성 검사.

Spec: docs/common/standards/versioning_standard.md
Cycle: Python 파일 탐색 후 모듈 설명과 필수 헤더 필드를 검사한다.

검사 항목:
  S-01: 첫 줄이 `#!`로 시작하는지 확인
  S-02: 모듈 docstring과 첫 줄의 ` — ` 또는 ` - ` 구분자 확인
  S-03: docstring에 `Spec`, `Spec 참조`, `Spec 기반` 필드 확인
  S-04: docstring에 `Cycle`, `REV`, `F-번호` 중 하나 확인
  S-05: docstring에 `LLM 호출` 또는 `LLM calls` 필드 확인
  S-06: KNOWN_AMBIGUOUS에 등록된 경로 보고. 현재 등록된 경로는 없음

`__init__.py`, `conftest.py`, `test_`로 시작하는 파일과 tests 디렉토리 내부는
검사에서 제외한다. 그 외 Python 파일은 라이브러리 여부와 관계없이 검사한다.
Cycle 필드는 처리 흐름을 설명할 수 있으며 날짜를 넣어야 하는 조건은 없다.

LLM 호출: 0건. 순수 텍스트 검사.

사용:
  python3 scripts/common/data-integrity/audit_script_header.py [--strict] [--scope scripts/tsg/RAN/formal/RAN1/phase-3]
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

sys.path.insert(0, str(ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

# --new-only가 검사할 entity-loader의 TSG 목록. 현재 해당 구현은 RAN에 있다.
# 다른 TSG를 지원하면 이 목록에 추가하고 WG 경로는 레지스트리에서 가져온다.
COVERED_TSGS = ("RAN",)

# 이름이 모호해 별도 검토가 필요한 파일 경로와 사유를 등록한다.
KNOWN_AMBIGUOUS: dict[str, str] = {}


def find_scripts(scope: Path | None = None) -> list[Path]:
    base = scope or (ROOT / "scripts")
    if not base.is_dir():
        raise ValueError(f"검사 디렉토리가 없습니다: {base}")
    if not base.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError(f"검사 디렉토리가 프로젝트 밖입니다: {base}")
    return sorted(base.rglob("*.py"))


def is_exempt(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    return (path.name in {"__init__.py", "conftest.py"}
            or path.name.startswith("test_") or "tests" in relative.parts[:-1])


def check_file(path: Path) -> dict:
    rel = path.relative_to(ROOT)
    result = {"path": str(rel), "violations": []}

    if is_exempt(path):
        result["exempt"] = True
        return result

    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        result["violations"].append(f"S-00: source unreadable: {exc}")
        return result
    if not text.split("\n", 1)[0].startswith("#!/"):
        result["violations"].append("S-01: shebang missing")

    try:
        doc = ast.get_docstring(ast.parse(text))
    except SyntaxError as exc:
        result["violations"].append(f"S-00: Python syntax error: {exc}")
        return result
    if not doc:
        result["violations"].append("S-02: module docstring missing")
        return result

    first_line = doc.split("\n", 1)[0]
    if " — " not in first_line and " - " not in first_line:
        # Allow either em-dash or hyphen, but require "<filename> — <purpose>" pattern
        if not re.match(rf"^{re.escape(path.name)}\s*[—-]", first_line):
            result["violations"].append("S-02: docstring first line does not match '<filename> — <purpose>'")

    if not re.search(r"\bSpec:?\s|\bSpec\s*참조:?\s|\bSpec\s*기반:?\s", doc):
        result["violations"].append("S-03: no `Spec:` field")

    if not re.search(r"\bCycle:?\s|\bREV\s|\bF-\d", doc):
        result["violations"].append("S-04: no `Cycle:`/REV/F- marker")

    if not re.search(r"\bLLM\s*호출:?\s|\bLLM\s*calls?:?\s", doc):
        result["violations"].append("S-05: no `LLM 호출:` declaration")

    # S-06: known ambiguous file
    rel_str = str(rel)
    if rel_str in KNOWN_AMBIGUOUS:
        result["violations"].append(f"S-06: ambiguous file — {KNOWN_AMBIGUOUS[rel_str]}")

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", type=Path, default=None,
                        help="Limit scan to a sub-path (default: scripts/)")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on any violation")
    parser.add_argument("--summary", action="store_true", help="Aggregate counts only")
    parser.add_argument("--new-only", action="store_true",
                        help="Scan only the phase-3 entity-loader seat of each WG in COVERED_TSGS, "
                        "plus scripts/common/ontology/ and scripts/common/data-integrity/ "
                        "(newly written files)")
    args = parser.parse_args()
    if args.new_only and args.scope is not None:
        parser.error("--new-only 와 --scope 는 함께 사용할 수 없습니다")

    # 상대 --scope는 프로젝트 루트를 기준으로 해석한다.
    # check_file도 같은 루트를 기준으로 검사 경로를 표시한다.
    scope = None if args.scope is None else (Path(args.scope) if Path(args.scope).is_absolute()
                                             else ROOT / args.scope)
    absent = []
    if args.new_only:
        files = []
        # WG 경로는 레지스트리에서 가져온다. 검사 디렉토리가 없으면 별도로 보고한다.
        seats = [axis.tree_path("scripts", wg=wg, phase=3, root=ROOT) / "entity-loader"
                 for wg in axis.wgs_in(COVERED_TSGS)]
        seats += [ROOT / "scripts" / "common" / "ontology",
                  ROOT / "scripts" / "common" / "data-integrity"]
        for seat in seats:
            files.extend(seat.rglob("*.py"))
        files = sorted(set(files))
        absent = [seat for seat in seats if not seat.is_dir()]
        print(f"Seats: {len(seats) - len(absent)}/{len(seats)} present "
              f"(COVERED_TSGS: {', '.join(COVERED_TSGS)})")
        for seat in absent:
            print(f"  absent: {seat.relative_to(ROOT)}")
    else:
        try:
            files = find_scripts(scope)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))

    total = 0
    violators = 0
    by_rule = {}
    detail = []

    for p in files:
        r = check_file(p)
        if r.get("exempt"):
            continue
        total += 1
        if r["violations"]:
            violators += 1
            for v in r["violations"]:
                rule = v.split(":", 1)[0]
                by_rule[rule] = by_rule.get(rule, 0) + 1
            detail.append(r)

    print(f"Scanned: {total} non-exempt files")
    print(f"Violators: {violators} ({100 * violators / max(total, 1):.1f}%)")
    print("By rule:")
    for rule in sorted(by_rule):
        print(f"  {rule}: {by_rule[rule]}")

    if not args.summary:
        for d in detail[:50]:
            print(f"\n{d['path']}")
            for v in d["violations"]:
                print(f"  ❌ {v}")
        if len(detail) > 50:
            print(f"\n… {len(detail) - 50} more violators (use --summary for counts only)")

    if args.strict and (violators > 0 or absent):
        sys.exit(1)


if __name__ == "__main__":
    main()
