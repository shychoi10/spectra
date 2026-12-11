#!/usr/bin/env python3
"""폐기된 Python 심볼이 선언된 범위 안에서 다시 사용되는지 AST로 검사한다.

RETIRED의 각 항목은 이전 이름, 대체 이름, 검사 범위와 변경 사유를 기록한다.
같은 이름이라도 다른 클래스나 모듈에 속하면 해당 범위의 판정에서 제외한다.
주석·docstring·문자열 리터럴은 심볼 검사에서 제외한다. 이름·모듈 범위에서는
속성 이름도 검사한다. 클래스 범위는 해당 클래스의 정의만 검사하며,
수신 객체의 유형을 판별해야 하는 속성 접근은 제외한다.

--selftest는 범위별 위반 입력과 허용 입력을 대조한다.
사용: python3 check_retired_name_revival.py [--selftest]"""

from __future__ import annotations

import argparse
import ast
import os
import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

SCAN_ROOTS = ("scripts",)

RETIRED = (
    {
        "old": "is_document_package",
        "new": "carries_package_marker",
        "scope": {"kind": "name"},
        "why": (
            "[Content_Types].xml 또는 mimetype의 존재를 확인하는 함수다. "
            "ODF·EPUB·기타 OPC 패키지도 해당할 수 있으므로, 이름이 실제 검사 조건을 "
            "설명하도록 변경했다."
        ),
    },
    {
        "old": "rows",
        "new": "lines / by_place",
        "scope": {"kind": "class", "class": "Receipts"},
        "why": (
            "추가 기록을 포함하는 전체 행과 위치별 집계를 구분한다. "
            "`rows` 대신 전체 행은 `lines`, 위치별 결과는 `by_place`로 조회한다."
        ),
    },
    {
        "old": "mine",
        "new": "claimed_by",
        "scope": {"kind": "module", "module": "phase0_common.py"},
        "why": (
            "derived 폴더에는 여러 생산자의 산출물이 있을 수 있다. "
            "파일의 존재 여부와 해당 생산자가 생성한 파일인지를 구분하도록 이름을 변경했다."
        ),
    },
)


def _defs_in_class(tree: ast.AST, cls: str, name: str) -> list[int]:
    """`cls` 라는 클래스 **안에** `name` 이 정의된 줄을 모은다."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == name:
                    out.append(item.lineno)
                if isinstance(item, ast.Assign):
                    for tgt in item.targets:
                        if any(isinstance(t, ast.Name) and t.id == name for t in ast.walk(tgt)):
                            out.append(item.lineno)
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    if item.target.id == name:
                        out.append(item.lineno)
    return out


def _symbols_named(tree: ast.AST, name: str) -> list[tuple[int, str]]:
    """지정한 이름의 정의·속성·import·매개변수·범위 선언·참조를 (줄 번호, 종류)로 반환한다."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            out.append((node.lineno, "정의"))
        elif isinstance(node, ast.Attribute) and node.attr == name:
            out.append((node.lineno, "속성"))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == name or alias.asname == name:
                    out.append((node.lineno, "import"))
        elif isinstance(node, ast.arg) and node.arg == name:
            out.append((node.lineno, "매개변수"))
        elif isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names:
            out.append((node.lineno, "범위 선언"))
        elif isinstance(node, ast.Name) and node.id == name:
            out.append((node.lineno, "이름"))
    return out


def scan_text(text: str, filename: str, entries=RETIRED) -> list[tuple[int, str, str]]:
    """선언된 검사 범위의 소스에서 사용 중단 이름의 정의·참조 조건을 대조한다."""
    tree = ast.parse(text)
    hits: list[tuple[int, str, str]] = []
    for e in entries:
        scope = e["scope"]
        kind = scope["kind"]
        if kind == "class":
            for lineno in _defs_in_class(tree, scope["class"], e["old"]):
                hits.append((lineno, e["old"], "{} 안의 정의".format(scope["class"])))
        elif kind == "module":
            if Path(filename).name != scope["module"]:
                continue
            for lineno, how in _symbols_named(tree, e["old"]):
                hits.append((lineno, e["old"], how))
        elif kind == "name":
            for lineno, how in _symbols_named(tree, e["old"]):
                hits.append((lineno, e["old"], how))
        else:
            raise ValueError("알 수 없는 범위 " + kind)
    return sorted(set(hits))


def scan_repo() -> tuple[list[str], int]:
    me = Path(__file__).resolve()
    findings: list[str] = []
    scanned = 0

    def walk_failed(error):
        findings.append(f"경로 순회 실패: {error}")

    for root in SCAN_ROOTS:
        for directory, dirnames, names in os.walk(ROOT / root, onerror=walk_failed):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for name in sorted(names):
                path = Path(directory) / name
                if path.suffix != ".py" or path.resolve() == me:
                    continue
                rel = path.relative_to(ROOT)
                try:
                    text = path.read_text(encoding="utf-8")
                    hits = scan_text(text, str(path))
                except (UnicodeDecodeError, OSError, SyntaxError) as exc:
                    findings.append(f"{rel}: 검사 실패: {exc}")
                    continue
                scanned += 1
                for lineno, symbol, how in hits:
                    findings.append("{}:{}  {} ({})".format(rel, lineno, symbol, how))
    return findings, scanned


# 각 범위에서 위반 입력과 허용 입력을 대조한다. 같은 이름의 다른 클래스·모듈도 확인한다.
CASES = (
    ("name 양성", "any.py", "def is_document_package(zf):\n    return True\n", 1),
    ("name 음성(문자열 인용)", "any.py", 'R = "is_document_package"\n', 0),
    ("name 양성(매개변수)", "any.py", 'def f(is_document_package):\n    pass\n', 1),
    ("name 양성(import 별칭)", "any.py", 'from x import f as is_document_package\n', 1),
    ("name 양성(module 별칭)", "any.py", 'import x as is_document_package\n', 1),
    ("name 양성(범위 선언)", "any.py", 'global is_document_package\n', 1),
    ("class 양성", "any.py", "class Receipts:\n    def rows(self):\n        return []\n", 1),
    ("class 음성(다른 클래스)", "any.py", "class Sheet:\n    def rows(self):\n        return []\n", 0),
    ("class 음성(속성 접근)", "any.py", "n = len(table.rows)\n", 0),
    ("class 양성(형식 선언)", "any.py", "class Receipts:\n    rows: list\n", 1),
    ("class 양성(묶음 대입)", "any.py", "class Receipts:\n    rows, other = [], []\n", 1),
    ("module 양성", "phase0_common.py", "def mine(p):\n    return True\n", 1),
    ("module 음성(다른 파일)", "other.py", "def mine(p):\n    return True\n", 0),
)


def selftest() -> int:
    bad = 0
    for label, fname, src, want in CASES:
        got = len(scan_text(src, fname))
        ok = (got >= want) if want else (got == 0)
        if not ok:
            bad += 1
        print("  {:<24} 기대 {} · 실측 {} · {}".format(
            label, ">=1" if want else "0", got, "통과" if ok else "실패"))
    print("자체 검사 결과: {}".format("통과" if bad == 0 else "실패 {} 건".format(bad)))
    return 0 if bad == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="사용 중단 이름이 다시 쓰이는지 선언된 범위에서 검사")
    ap.add_argument("--selftest", action="store_true", help="위반 입력과 허용 입력으로 검사 조건을 확인한다")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    print("사용 중단 이름 {}개 — 검사 대상: {} 아래 *.py의 심볼".format(
        len(RETIRED), " · ".join(SCAN_ROOTS)))
    for e in RETIRED:
        s = e["scope"]
        where = {"name": "이름 전역",
                 "class": "클래스 `{}` 안의 정의".format(s.get("class")),
                 "module": "파일 `{}` 안".format(s.get("module"))}[s["kind"]]
        print("  {} → {}   [범위: {}]".format(e["old"], e["new"], where))
        print("    사유 — {}".format(e["why"]))

    findings, scanned = scan_repo()
    print("검사한 파일 {:,}".format(scanned))
    if scanned == 0:
        print("검사 실패: 대상 Python 파일이 0개입니다")
        return 1
    if findings:
        print("심볼 위반 또는 검사 실패 {}건".format(len(findings)))
        for line in findings:
            print("    " + line)
        return 1
    print("선언된 범위에서 사용 중단 심볼 0건 — 통과")
    print("검사 범위: Python 심볼. 클래스 항목은 해당 클래스의 정의만 검사합니다."
          " 문서의 이름 표기와 객체 유형 판별이 필요한 클래스 속성 접근은 제외합니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
