#!/usr/bin/env python3
"""
WG 하드코딩 일관성 감사 도구

문제: 한 WG 의 코드를 다른 WG 로 복사할 때 DEFAULT_WG, Neo4j 포트, collection 기본값,
      docs 경로 등이 원본 WG 값 그대로 잔류한다 (sed 누락).

검증 항목 — 기대값은 전부 축 레지스트리(`common/axis.py`)에서 읽는다.
파일이 놓인 자리의 WG 를 기대값으로 삼고, 본문이 **다른 파티션의 값**을 들고 있으면 위반이다.
  1. DEFAULT_WG
  2. Neo4j bolt 포트
  3. collection 기본값 (`{wg소문자}_tdoc_chunks` 등)
  4. 회의 폴더 접두 (`meeting_folder_prefixes`)
  5. docs 트리 경로
  6. TDoc 번호 접두 (`tdoc_prefix`)

사용:
  python3 wg_defaults_audit.py
  python3 wg_defaults_audit.py --wg RAN3        # 특정 WG만
  python3 wg_defaults_audit.py --phase 6        # 특정 phase만
  python3 wg_defaults_audit.py --json           # JSON 출력
  python3 wg_defaults_audit.py --strict         # 위반 시 exit 1
"""

import argparse
import ast
import io
import json
import re
import sys
import tokenize
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_wg_table_integrity import self_consistent_value_lines

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

#: 이 감사가 도는 TSG. **사유**: 검사 대상 산출(scripts/tsg/{TSG}/…)이 아직 RAN 에만 놓여 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
WG_PORTS = axis.bolt_ports(COVERED_TSGS)

COLLECTION_KINDS = ("tdoc_chunks", "ts_sections", "cr_chunks", "tr_sections")


def _alternation(values) -> str:
    """긴 것부터 세운 정규식 선택지.

    길이 순서가 판정을 바꾼다 — `TSGR5_` 를 먼저 세우면 `TSGR5__` 가 앞부분만 잡혀
    본문에 없는 접두가 발견된 것처럼 보고된다.
    """
    return "|".join(re.escape(v) for v in sorted(set(values), key=len, reverse=True))


#: 검사 패턴은 전부 레지스트리에서 조립한다 — 여기에 접두를 다시 적으면 그 사본이
#: 곧 이 감사기가 잡으려는 바로 그 결함(잔재 기본값)이 된다.
DEFAULT_WG_RE = re.compile(rf'DEFAULT_WG\s*=\s*["\']({_alternation(WGS)})["\']')
MEETING_PREFIX_RE = re.compile(
    _alternation(pre for w in WGS for pre in axis.meeting_folder_prefixes(w)))
TDOC_PREFIX_RE = re.compile(
    rf"({_alternation(axis.tdoc_prefix(w) for w in WGS)})(?:\\d|\[0-9\])")
COLLECTION_RE = re.compile(
    rf'["\']?({_alternation(w.lower() for w in WGS)})_({"|".join(COLLECTION_KINDS)})["\']?')
#: WG 별 docs 트리의 리포 상대 경로. 문자열은 axis 가 조립하고 여기서는 되읽기만 한다.
DOCS_DIR_BY_WG = {
    w: str(axis.tree_path("docs", wg=w).relative_to(axis.PROJECT_ROOT)) for w in WGS
}
DOCS_PATH_RE = re.compile(f"({_alternation(DOCS_DIR_BY_WG.values())})/")


def _prose_spans(text: str, tree: ast.AST | None) -> tuple[dict[int, int], set[int]]:
    """주석이 시작하는 열(행 번호 → 열)과 docstring 이 차지하는 행 집합.

    주석과 docstring 은 실행되지 않는 설명이라, 거기 적힌 남의 WG 예시(`TSGR3_121-bis → RAN3#121bis` 등)는
    복사 잔재 기본값이 아니다. 주석은 열까지 따져 같은 행의 코드 부분은 그대로 검사한다.
    """
    comment_col: dict[int, int] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                comment_col[tok.start[0]] = tok.start[1]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    doc_lines: set[int] = set()
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                        and isinstance(first.value.value, str)):
                    doc_lines.update(range(first.lineno, first.end_lineno + 1))
    return comment_col, doc_lines


def check_file(fp: Path, expected_wg: str) -> list[dict]:
    """단일 파일 검사"""
    if not fp.exists() or fp.suffix not in (".py", ".json", ".sh", ".md"):
        return []
    try:
        text = fp.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        return [{"file": str(fp.relative_to(PROJECT_ROOT)), "line": 0,
                 "category": "READ_ERROR", "found": str(error),
                 "expected": "readable UTF-8 source", "snippet": ""}]

    issues = []
    rel = fp.relative_to(PROJECT_ROOT)
    # 다중 WG 룩업 테이블의 자기정합 항목은 잔재가 아니다(키/값이 같은 WG 를 지목).
    # 이 감사기는 *기본값*을 보고, 테이블 무결성은 check_wg_table_integrity.py 가 본다.
    table_lines: set[int] = set()
    comment_col: dict[int, int] = {}
    doc_lines: set[int] = set()
    if fp.suffix == ".py":
        try:
            tree = ast.parse(text)
            table_lines = self_consistent_value_lines(tree)
        except SyntaxError as error:
            return [{"file": str(rel), "line": error.lineno or 0,
                     "category": "PARSE_ERROR", "found": str(error),
                     "expected": "valid Python source", "snippet": ""}]
        comment_col, doc_lines = _prose_spans(text, tree)

    def in_prose(offset: int) -> bool:
        """이 위치가 .py 의 주석이나 docstring 안인가."""
        line = text.count("\n", 0, offset) + 1
        if line in doc_lines:
            return True
        col = offset - (text.rfind("\n", 0, offset) + 1)
        return line in comment_col and col >= comment_col[line]

    # 1. DEFAULT_WG 잘못된 값
    for m in DEFAULT_WG_RE.finditer(text):
        if m.group(1) != expected_wg:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "DEFAULT_WG",
                "found": m.group(1), "expected": expected_wg,
                "snippet": text.splitlines()[line - 1][:120],
            })

    # 2. NEO4J 포트 하드코딩
    expected_port = WG_PORTS[expected_wg]
    for m in re.finditer(r"bolt://localhost:(\d{4})", text):
        port = int(m.group(1))
        if port in WG_PORTS.values() and port != expected_port:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "NEO4J_PORT",
                "found": port, "expected": expected_port,
                "snippet": text.splitlines()[line - 1][:120],
            })

    # 3. collection 기본값 ({wg소문자}_*)
    for m in COLLECTION_RE.finditer(text):
        found_wg_lower = m.group(1)
        found_wg = found_wg_lower.upper()
        if found_wg != expected_wg:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            if line in table_lines:
                continue
            line_text = text.splitlines()[line - 1]
            # 비교 컨텍스트 제외 (예: 주석 "RAN1과 비교")
            if fp.suffix != ".py" and any(kw in line_text for kw in ["#", "예:", "예시", "반환", "참고", "before", "Before", "BEFORE"]):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "COLLECTION",
                "found": f"{found_wg_lower}_{m.group(2)}", "expected": f"{expected_wg.lower()}_{m.group(2)}",
                "snippet": line_text[:120],
            })

    # 4. 회의 폴더 접두 예시가 남의 WG 것
    own_prefixes = axis.meeting_folder_prefixes(expected_wg)
    expected_prefix = own_prefixes[0]
    for m in MEETING_PREFIX_RE.finditer(text):
        found_prefix = m.group(0)
        if found_prefix not in own_prefixes:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            if line in table_lines:
                continue
            line_text = text.splitlines()[line - 1]
            # 비교 컨텍스트 제외
            if fp.suffix != ".py" and any(kw in line_text for kw in ["RAN1과", "비교", "참고", "(예시)", "before", "BEFORE"]):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "MEETING_PREFIX",
                "found": found_prefix, "expected": expected_prefix,
                "snippet": line_text[:120],
            })

    # 5. 남의 WG docs 트리 경로 하드코딩
    expected_docs_dir = DOCS_DIR_BY_WG[expected_wg]
    for m in DOCS_PATH_RE.finditer(text):
        found_docs_dir = m.group(1)
        if found_docs_dir != expected_docs_dir:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            line_text = text.splitlines()[line - 1]
            # 비교/참고 문맥 제외
            if fp.suffix != ".py" and any(kw in line_text for kw in ["RAN1을 참고", "비교", "참고", "BEFORE", "before"]):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "DOCS_PATH",
                "found": f"{found_docs_dir}/", "expected": f"{expected_docs_dir}/",
                "snippet": line_text[:120],
            })

    # 6. TDoc 번호 접두가 남의 WG 것
    #    \\d 나 [0-9] 가 따라오는 것만 정규식으로 인정
    expected_tdoc = axis.tdoc_prefix(expected_wg)
    for m in TDOC_PREFIX_RE.finditer(text):
        found_tdoc = m.group(1)
        if found_tdoc != expected_tdoc:
            line = text[: m.start()].count("\n") + 1
            if in_prose(m.start()):
                continue
            if line in table_lines:
                continue
            line_text = text.splitlines()[line - 1]
            if fp.suffix != ".py" and any(kw in line_text for kw in ["RAN1과", "비교", "참고", "before"]):
                continue
            issues.append({
                "file": str(rel), "line": line, "category": "TDOC_REGEX",
                "found": found_tdoc, "expected": expected_tdoc,
                "snippet": line_text[:120],
            })

    return issues


def walk_wg_dir(wg: str, phase_filter: str | None = None) -> list[dict]:
    """WG별 디렉토리 순회"""
    all_issues = []
    # scripts/tsg/{TSG}/formal/{WG}/phase-{N}/ 패턴 — TSG 는 WG 가 스스로 안다
    wg_base = axis.tree_path("scripts", wg=wg, root=PROJECT_ROOT)
    if not wg_base.is_dir():
        raise ValueError(f"검사할 WG 스크립트 디렉토리가 없습니다: {wg_base}")
    files = []
    for phase_dir in sorted(wg_base.glob("phase-*/")):
        if phase_filter and phase_dir.name != f"phase-{phase_filter}":
            continue
        for fp in phase_dir.rglob("*"):
            if fp.is_file() and fp.suffix in (".py", ".json", ".sh", ".md"):
                files.append(fp)
    if not files:
        raise ValueError(f"검사 대상 파일이 없습니다: {wg} phase={phase_filter or 'all'}")
    for fp in files:
        all_issues.extend(check_file(fp, wg))
    return all_issues


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wg", choices=list(WG_PORTS), help="특정 WG만 검사")
    parser.add_argument("--phase", help="특정 phase만 (예: 6)")
    parser.add_argument("--json", action="store_true", help="JSON 출력")
    parser.add_argument("--strict", action="store_true", help="위반 시 exit 1")
    args = parser.parse_args()

    target_wgs = [args.wg] if args.wg else list(WG_PORTS)
    all_results = {}
    total_issues = 0

    for wg in target_wgs:
        try:
            issues = walk_wg_dir(wg, args.phase)
        except ValueError as error:
            print(f"[ERROR] {error}")
            return 2
        all_results[wg] = issues
        total_issues += len(issues)

    if args.json:
        print(json.dumps(all_results, ensure_ascii=False, indent=2))
    else:
        for wg, issues in all_results.items():
            if not issues:
                print(f"{wg}: ✅ 0건")
                continue
            print(f"\n{wg}: ⚠️ {len(issues)}건")
            by_cat = defaultdict(list)
            for i in issues:
                by_cat[i["category"]].append(i)
            for cat, items in sorted(by_cat.items()):
                print(f"  [{cat}] {len(items)}건")
                for item in items[:5]:
                    print(f"    {item['file']}:{item['line']}  found={item['found']}, expected={item['expected']}")
                    print(f"      | {item['snippet']}")
                if len(items) > 5:
                    print(f"    ... +{len(items) - 5}")

        print(f"\n총 위반: {total_issues}건")

    if args.strict and total_issues > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
