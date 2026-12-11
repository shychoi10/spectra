#!/usr/bin/env python3
"""check_dead_code.py — 정적 이름 참조를 찾지 못한 함수 후보를 검사한다.

호출 참조는 Git 추적 파일과 무시되지 않은 미추적 Python 파일에서 수집한다.
실제 파일이 없는 색인 항목은 제외한다. 함수 정의의 기본 범위는 scripts/이며,
--dir은 정의 범위만 좁힌다. 다른 디렉터리의 호출 참조는 계속 대조한다.

AST의 Name·Attribute·import 별명과 문자열 상수를 이름 참조로 센다.
getattr(mod, "이름") 같은 호출을 고려하기 위한 보수적인 판정이다.
실행 시 조합하는 함수명과 문서의 호출 예시는 추론하지 않으므로, 결과는
삭제 확정 목록이 아니다. 삭제 전 실제 호출 경로와 공개 사용법을 대조한다.
같은 파일에서만 참조하는 함수는 별도 집계하며 기본 위반에 포함하지 않는다.

다음 정의는 이름을 통한 호출 여부만으로 판정하기 어려워 제외한다.
- 밑줄로 시작하는 함수와 unittest 관례의 test·setUp·tearDown 등 이름.
- 기반 클래스가 있는 클래스의 메서드. 프레임워크의 간접 호출을 고려한다.
- 등록용일 수 있는 데코레이터가 붙은 함수. staticmethod·property 등 선언된
  이름 보존 데코레이터는 이 제외 조건에 포함하지 않는다.

로컬 기준 파일 docs/common/baselines/dead_code_baseline.json에는
경로::함수 형태의 신원을 저장한다. 줄 번호 변화는 신원 변경으로 보지 않는다.
--freeze는 후보와 동적 호출을 직접 검토한 뒤 명시적으로 실행한다.
기준 파일이 없거나 잘못되었으면 진단하며, --strict에서 실패로 처리한다.
기존 연구 보존 원장에 연결된 소스는 원본·보관본·유지 도구의 무결성을 먼저
확인한 뒤 별도로 집계한다.

사용:
  python3 scripts/common/data-integrity/check_dead_code.py --strict
  python3 scripts/common/data-integrity/check_dead_code.py --dir scripts/capability/answer/answer_pipeline
  python3 scripts/common/data-integrity/check_dead_code.py --freeze

종료 코드: 일반 모드는 결과를 보고한다. --strict는 신규 후보·기준 파일 오류·
보존 무결성 오류가 있으면 1을 반환한다. 검사 입력을 읽지 못하면 모드와 무관하게 1이다.

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: 없음. 정적 이름 참조와 보존 원장을 대조한다.
LLM 호출: 0건.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from frozen_sources import verify_frozen_sources

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.atomic_io import write_json_atomic

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEAD_CODE_BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "dead_code_baseline.json"

# 정의 모집단의 기본 뿌리. 호출자 뿌리(git 추적 전부)보다 좁은 것이 의도다 —
# `release_package/` 는 공개본 미러라 정의가 두 벌로 서고, `docs/` 의 .py 는 산문 부속이다.
DEFAULT_DEFINITION_ROOT = "scripts"


# 함수를 같은 이름으로 돌려주는 순수 표지 — 붙어 있어도 호출은 여전히 이름을 거친다.
NAME_PRESERVING_DECORATORS = {
    "staticmethod", "classmethod", "property", "abstractmethod", "abstractproperty",
    "override", "overload", "cache", "lru_cache", "cached_property", "wraps", "final",
}


def _is_unittest_method(name: str) -> bool:
    """unittest framework가 reflection 호출하는 메서드는 dead code 아님."""
    return (
        name.startswith("test_") or name == "test"
        or name in {"setUp", "tearDown", "setUpClass", "tearDownClass",
                    "setUpModule", "tearDownModule", "runTest"}
    )


def _registering_decorator(node) -> bool:
    """이 정의에 **등록하는** 데코레이터가 붙었는가 — 붙었으면 호출이 이름을 거치지 않는다."""
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        last = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", None)
        if last is None or last not in NAME_PRESERVING_DECORATORS:
            return True
    return False


def nameable_definitions(tree: ast.AST) -> list[str]:
    """이름으로만 불릴 수 있는 정의의 이름. 기반 클래스의 자리를 덮는 메서드와 등록된
    정의는 이름을 거치지 않는 호출 경로가 있어 여기 들지 않는다."""
    out: list[str] = []

    def walk(node, *, inherited: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, inherited=bool(child.bases))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not (inherited or _registering_decorator(child)):
                    out.append(child.name)
                walk(child, inherited=False)
            else:
                walk(child, inherited=inherited)

    walk(tree, inherited=False)
    return out


def source_python_files() -> list[Path]:
    """호출자 뿌리를 git 의 무시 규칙에서 전사한다 — 디렉토리 목록을 손으로 적지 않는다."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "*.py"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    paths = (PROJECT_ROOT / rel for rel in out.split("\0") if rel)
    return sorted(p for p in paths if p.is_file())


def referenced_names(tree: ast.AST) -> set[str]:
    """이 파일이 언급하는 이름 — Name · Attribute · import alias · 문자열 상수."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.alias):
            names.add(node.name.split(".")[-1])
            if node.asname:
                names.add(node.asname)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.add(node.value.strip())
    return names


def scan_dead_code(definition_root: Path) -> tuple[list[str], list[str], dict]:
    """동결 대조 **전**의 날 결과. `--freeze` 와 게이트가 같은 이 함수를 본다."""
    roots = source_python_files()
    if not roots:
        raise ValueError("Python 호출자 모집단이 0건입니다")
    refs: dict[Path, set[str]] = {}
    defs: dict[Path, list[str]] = {}
    mentions: Counter[str] = Counter()

    # 한 벌씩 파싱하고 트리는 그 자리에서 버린다 — 1,800 벌의 AST 를 동시에 들면
    # 게이트 한 번이 0.7 GB 를 집어, 같은 호스트에서 도는 적재 파이프라인과 다툰다.
    for path in roots:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as exc:
            raise ValueError(f"Python source cannot be inspected: {path}: {exc}") from exc
        names = referenced_names(tree)
        refs[path] = names
        mentions.update(names)
        if path.is_relative_to(definition_root):
            defs[path] = nameable_definitions(tree)

    dead: list[str] = []
    self_only: list[str] = []
    examined = 0
    for path, names in defs.items():
        own = refs[path]
        rel = path.relative_to(PROJECT_ROOT).as_posix()
        for name in names:
            if name.startswith("_") or _is_unittest_method(name):
                continue
            examined += 1
            # mentions 는 파일 단위 계수다(파일마다 집합을 더했다) — 자기 파일을 빼면
            # 남는 수가 곧 "다른 파일이 이 이름을 언급한 벌 수"다.
            elsewhere = mentions[name] - (1 if name in own else 0)
            if elsewhere:
                continue
            (self_only if name in own else dead).append(f"{rel}::{name}")

    stats = {"caller_roots": len(roots), "parsed": len(refs), "examined": examined}
    # 한 파일 안에서 같은 이름이 두 번 정의되면 신원이 한 자리로 접힌다 —
    # 술어가 이름으로만 판정하므로 두 정의의 판정은 어차피 같다.
    return sorted(set(dead)), sorted(set(self_only)), stats


def _load_baseline() -> tuple[set[str], str | None]:
    """동결 목록을 읽는다. 부재는 빈 집합이 아니라 **결함**이다."""
    if not DEAD_CODE_BASELINE.exists():
        rel = DEAD_CODE_BASELINE.relative_to(PROJECT_ROOT)
        return set(), f"동결 목록 부재: {rel} (후보와 동적 호출을 검토한 뒤 유지보수 절차에 따라 생성)"
    try:
        data = json.loads(DEAD_CODE_BASELINE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rel = DEAD_CODE_BASELINE.relative_to(PROJECT_ROOT)
        return set(), f"동결 목록 파손: {rel} ({exc})"
    frozen = data.get("frozen") if isinstance(data, dict) else None
    if not isinstance(frozen, list) or any(not isinstance(item, str) or not item for item in frozen):
        return set(), "동결 목록 frozen은 함수 신원 문자열 목록이어야 합니다"
    return set(frozen), None


def freeze_dead_code(definition_root: Path) -> int:
    """명시적인 --freeze 요청에 따라 현재 후보 신원을 로컬 기준 파일에 저장한다.

    일반 검사에서는 이 함수를 호출하지 않아 신규 후보를 자동으로 허용하지 않는다.
    """
    dead, _self_only, stats = scan_dead_code(definition_root)
    DEAD_CODE_BASELINE.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(DEAD_CODE_BASELINE, {
            "gate": "check_dead_code",
            "note": ("정의는 됐지만 추적 대상 어디서도 이름이 언급되지 않는 함수. "
                     "여기 있는 것은 「지금은 걷어내지 않기로 한 빚」이고, 신규는 동결되지 "
                     "않으므로 위반으로 뜬다. 신원은 `경로::함수` 이며 줄 번호는 얼리지 않는다."),
            "frozen": dead,
        })
    rel = DEAD_CODE_BASELINE.relative_to(PROJECT_ROOT)
    print(f"동결: {len(dead)}건 → {rel}  (호출자 뿌리 {stats['caller_roots']}벌 · "
          f"검사한 함수 {stats['examined']}개)")
    for ident in dead:
        print(f"  - {ident}")
    return 0


def _main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DEFINITION_ROOT,
                    help="정의 모집단을 좁힌다 (호출자 뿌리는 좁히지 않는다)")
    ap.add_argument("--strict", action="store_true",
                    help="동결 밖 dead code 발견 시 exit 1")
    ap.add_argument("--include-self-only", action="store_true",
                    help="같은 파일에서만 쓰이는 함수도 출력 (권고 — 캡슐화 후보)")
    ap.add_argument("--freeze", action="store_true",
                    help="현재 잔여를 동결 목록에 적는다 (손으로만 부른다)")
    args = ap.parse_args()

    definition_root = (PROJECT_ROOT / args.dir).resolve()
    if not definition_root.is_dir() or not definition_root.is_relative_to(PROJECT_ROOT / "scripts"):
        print(f"🔴 ERROR: {args.dir} must be a directory within scripts")
        return 1

    if args.freeze:
        return freeze_dead_code(definition_root)

    dead, self_only, stats = scan_dead_code(definition_root)
    frozen, baseline_error = _load_baseline()
    preserved_sources, preservation_errors = verify_frozen_sources(PROJECT_ROOT)
    preserved_dead = [ident for ident in dead if ident.split("::", 1)[0] in preserved_sources]
    new_dead = [ident for ident in dead if ident not in frozen and ident not in preserved_dead]

    print(f"[check_dead_code] 정의 모집단: {args.dir}  "
          f"(호출자 뿌리 {stats['caller_roots']}벌 · 파싱 {stats['parsed']}벌)")
    print(f"  검사한 함수: {stats['examined']}")
    print(f"  동결: {len(frozen)}  ·  🔴 신규 dead: {len(new_dead)}  ·  "
          f"🟡 self-only: {len(self_only)}")
    print(f"  기존 보존 원장 검증: {len(preserved_sources)}개 소스 · 보존된 미사용 정의 {len(preserved_dead)}개")

    if baseline_error:
        print(f"\n🔴 {baseline_error}")
    for error in preservation_errors:
        print(f"\n🔴 {error}")
    if new_dead:
        print("\n[🔴 미사용 후보 — 정적 이름 언급 0건; 조합된 동적 호출·문서의 사용법은 별도 확인]")
        for ident in new_dead:
            print(f"  {ident}")
    if args.include_self_only and self_only:
        print("\n[🟡 self-only — 같은 파일에서만 쓰이는 함수]")
        for ident in self_only:
            print(f"  {ident}")

    failed = bool(new_dead) or bool(baseline_error) or bool(preservation_errors)
    if not failed:
        print("\n✅ Clean — 동결 밖 dead code 0건")
    if args.strict and failed:
        print("\n🔴 STRICT mode: exit 1")
        return 1
    return 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"🔴 미사용 함수 검사를 완료하지 못했습니다: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
