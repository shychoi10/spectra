#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning의 로그·스크립트 배치를 README 선언과 대조한다.

로그 트리에 존재하는 디렉토리 이름을 케이스 회수 기록의 case_id 또는 선언된
이름 패턴과 대조한다. 로그 디렉토리가 없으면 SKIP이며, 선언된 케이스의 로그가
모두 존재하는지까지 요구하지 않는다.

스크립트 트리에서는 최상위 항목의 이름 패턴, 게이트 등록 여부와 모듈의 import
또는 진입점 존재 여부를 검사한다. 판정에 사용할 이름 패턴과 참조 파일은
README의 부산물 트리 계약 표에서 읽는다.

blocking FAIL이 하나라도 있으면 exit 1이다. --case-dir는 호출 호환을 위해
받으며, 검사 범위는 두 트리 전체다. 선언 표의 첫 칸 백틱 토큰은 이름 패턴,
마지막 칸 백틱 토큰은 대조할 참조 파일을 지정한다.

## Changelog
- 1.0.0: 신설. 관장 문서의 부산물 트리 계약 ↔ 로그 트리·코드 트리 대조.
- 1.1.0: 정당한 케이스 이름의 권위를 사람이 적는 계보표에서 케이스 회수 기록의 선언으로 옮김.
"""
from __future__ import annotations

__version__ = "1.1.0"

import argparse
import ast
import fnmatch
import json
import re
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
DOCS_ROOT = PROJECT_ROOT / "docs/capability/feature-planning"
GOVERNING_DOC = DOCS_ROOT / "README.md"
LOGS_ROOT = PROJECT_ROOT / "logs/capability/feature-planning"
SCRIPTS_ROOT = PROJECT_ROOT / "scripts/capability/feature-planning"

BYPRODUCT_SECTION = "부산물 트리 계약"
LOGS_MARK = "로그 트리"
SCRIPTS_MARK = "코드 트리"
LINEAGE_PLACEHOLDER = re.compile(r"<[^>]+>")
GATE_GLOB = "check_feature_*.py"
HARNESS_GLOB = "test_*.py"
BLOCKING_TOKEN = "FEATURE-BYPRODUCT-LAYOUT"


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def _section(lines: list, marker: str) -> list | None:
    """제목에 marker가 포함된 첫 절을 찾고 같거나 더 얕은 다음 제목 전까지 반환한다."""
    start = next((i for i, l in enumerate(lines)
                  if l.startswith("#") and marker in l), None)
    if start is None:
        return None
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("#")
                and (len(lines[i]) - len(lines[i].lstrip("#"))) <= level), len(lines))
    return lines[start:end]


def _table_rows(lines: list) -> list:
    """표 행의 첫 칸에서 첫 백틱 토큰을, 마지막 칸에서 모든 백틱 토큰을 추출한다.

    첫 칸은 이름 패턴이며 마지막 칸은 참조 파일·필드 등 복수 선언을 담을 수 있다.
    첫 칸에 백틱 토큰이 없는 머리글과 일반 행은 제외한다.
    """
    out = []
    for l in lines:
        s = l.strip()
        if not s.startswith("|") or set(s) <= set("|- :"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        first = re.findall(r"`([^`]+)`", cells[0])
        last = re.findall(r"`([^`]+)`", cells[-1])
        if not first:
            continue
        out.append((first[0], last))
    return out


def declared_byproduct(doc: Path) -> tuple:
    """부산물 트리 계약에서 로그·코드 하위 절의 선언을 각각 추출한다."""
    if not doc.is_file():
        return (None, None, f"관장 문서 부재: {_rel(doc)}")
    lines = doc.read_text(encoding="utf-8").splitlines()
    sec = _section(lines, BYPRODUCT_SECTION)
    if sec is None:
        return (None, None, f"부산물 트리 계약 절('{BYPRODUCT_SECTION}')을 찾지 못함 — {_rel(doc)}")
    logs_sec = _section(sec[1:], LOGS_MARK)
    scripts_sec = _section(sec[1:], SCRIPTS_MARK)
    if logs_sec is None or scripts_sec is None:
        missing = " · ".join(n for n, s in ((LOGS_MARK, logs_sec), (SCRIPTS_MARK, scripts_sec))
                             if s is None)
        return (None, None, f"하위 절을 찾지 못함({missing}) — {_rel(doc)}")
    logs = _table_rows(logs_sec)
    scripts = _table_rows(scripts_sec)
    if not logs or not scripts:
        return (None, None,
                f"하위 표에서 걷은 선언이 0건(로그 {len(logs)} · 코드 {len(scripts)}) — {_rel(doc)}")
    return (logs, scripts, f"{BYPRODUCT_SECTION} 절에서 로그 {len(logs)}건 · 코드 {len(scripts)}건")


def declared_case_ids(read_site: list) -> tuple:
    """선언된 파일 패턴과 필드 이름으로 조회 기록의 case_id 집합을 수집한다.

    패턴은 DOCS_ROOT 기준으로 찾는다. 선언이 부족하거나 일치하는 기록이 없거나
    기록을 읽지 못하거나 ID 필드가 누락된 경우에는 None과 원인을 반환한다.
    """
    if len(read_site) < 2:
        return (None, f"읽는 자리 선언이 (파일 이름꼴 · 칸 이름) 두 토막이 아니다: {read_site}")
    shape, field = read_site[0], read_site[-1]
    pattern = LINEAGE_PLACEHOLDER.sub("*", shape)
    logs = sorted(DOCS_ROOT.glob(pattern))
    if not logs:
        return (None, f"선언된 자리에서 회수 기록을 한 건도 찾지 못함: {pattern} "
                      f"— 대조 대상이 사라지는 것으로 이 검사를 끌 수 없다")
    ids, silent = set(), []
    for f in logs:
        try:
            cid = (json.loads(f.read_text(encoding="utf-8")) or {}).get(field)
        except (OSError, ValueError) as e:
            return (None, f"회수 기록을 읽지 못함: {_rel(f)} — {e}")
        if cid:
            ids.add(str(cid))
        else:
            silent.append(_rel(f))
    if silent:
        return (None, f"'{field}' 를 선언하지 않은 회수 기록 {len(silent)}건: "
                      + " · ".join(silent[:4]))
    return (ids, f"케이스 선언 {len(ids)}종({pattern} 의 `{field}`)")


def _imported_names(root: Path) -> set:
    out = set()
    for p in sorted(root.glob("*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                out.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module:
                out.add(n.module.split(".")[0])
    return out


def _has_entrypoint(src: str) -> bool:
    """모듈 최상위에 __name__과 '__main__'을 비교하는 동등 조건문이 있는지 확인한다."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return False
    for node in tree.body:
        if not (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)):
            continue
        test = node.test
        if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            continue
        left, right = test.left, test.comparators[0]
        for name, literal in ((left, right), (right, left)):
            if (isinstance(name, ast.Name) and name.id == '__name__'
                    and isinstance(literal, ast.Constant) and literal.value == '__main__'):
                return True
    return False


def check_logs(logs_decl: list) -> list:
    """존재하는 로그 디렉토리가 회수 기록의 케이스 ID 또는 선언된 이름 패턴에 해당하는지 검사한다."""
    rows = []
    if LOGS_ROOT.exists() and not LOGS_ROOT.is_dir():
        rows.append(("artifact.logs_root", "blocking", "FAIL",
                     f"로그 트리 자리를 디렉토리가 아닌 것이 차지함: {_rel(LOGS_ROOT)} — "
                     "이름은 섰는데 아무 케이스도 들어갈 수 없다"))
        return rows
    if not LOGS_ROOT.exists():
        rows.append(("artifact.logs_root", "blocking", "SKIP",
                     f"로그 트리 부재: {_rel(LOGS_ROOT)} — git 추적 밖이라 없는 것이 정상이며, "
                     "이 실행에서 로그 계약은 판정되지 않았다(통과가 아니라 공시다)"))
        return rows
    entries = sorted(LOGS_ROOT.iterdir())
    rows.append(("artifact.logs_root", "blocking", "PASS",
                 f"{_rel(LOGS_ROOT)} 최상위 {len(entries)}건"))

    files = [p.name for p in entries if not p.is_dir()]
    if files:
        rows.append(("logs.entry_kind", "blocking", "FAIL",
                     f"최상위에 디렉토리가 아닌 항목 {len(files)}건: " + " · ".join(files[:6])
                     + " — 로그 트리 최상위는 케이스의 자리이고, 그 밖의 파일은 "
                       "어느 케이스의 것인지 이름으로 가릴 수 없다"))
    else:
        rows.append(("logs.entry_kind", "blocking", "PASS",
                     f"최상위 {len(entries)}건 전부 디렉토리"))

    shapes = [shape for shape, _ in logs_decl if not LINEAGE_PLACEHOLDER.search(shape)]
    read_site = next((src for shape, src in logs_decl
                      if LINEAGE_PLACEHOLDER.search(shape) and src), None)
    if read_site is None:
        rows.append(("logs.case_id_declared", "blocking", "FAIL",
                     f"로그 트리 선언이 이름을 읽어 올 자리를 적지 않았다 — "
                     f"{_rel(GOVERNING_DOC)} 표의 마지막 칸이 그 자리다"))
        return rows
    ids, how = declared_case_ids(read_site)
    if ids is None:
        rows.append(("logs.case_id_declared", "blocking", "FAIL",
                     f"{how} — 대조 대상이 사라지는 것으로 이 검사를 끌 수 없다"))
        return rows
    dirs = [p for p in entries if p.is_dir()]
    shaped = {p.name for p in dirs
              if any(fnmatch.fnmatch(p.name + "/", s) or fnmatch.fnmatch(p.name, s)
                     for s in shapes)}
    orphan = sorted(p.name for p in dirs if p.name not in ids and p.name not in shaped)
    if orphan:
        rows.append(("logs.case_id_declared", "blocking", "FAIL",
                     f"선언되지 않은 로그 디렉토리 {len(orphan)}건: " + " · ".join(orphan[:6])
                     + f" — {how} 어디에도 그 이름이 없고 {_rel(GOVERNING_DOC)} 의 로그 트리 표가 "
                       "적어 둔 이름 패턴에도 일치하지 않는다. 로그의 생성 경위와 보존 근거를 "
                       "확인하고, 출처가 맞는 케이스 ID 또는 명시적인 허용 패턴과 연결한다"))
    else:
        rows.append(("logs.case_id_declared", "blocking", "PASS",
                     f"로그 디렉토리 {len(dirs)}건 — {len(dirs) - len(shaped)}건은 {how} 에 선 "
                     f"이름, {len(shaped)}건은 표에 선 이름꼴"))
    return rows


def check_scripts(scripts_decl: list) -> list:
    """최상위 이름 패턴·게이트 등록과 비게이트 모듈의 import·진입점 여부를 검사한다."""
    rows = []
    if not SCRIPTS_ROOT.is_dir():
        rows.append(("artifact.scripts_root", "blocking", "FAIL",
                     f"코드 트리 부재: {_rel(SCRIPTS_ROOT)} — 대조 대상이 없는 것을 통과로 "
                     "접으면 게이트를 돌리지 않은 것과 구분되지 않는다"))
        return rows
    entries = sorted(SCRIPTS_ROOT.iterdir())
    rows.append(("artifact.scripts_root", "blocking", "PASS",
                 f"{_rel(SCRIPTS_ROOT)} 최상위 {len(entries)}건"))

    shapes = [(name, src) for name, src in scripts_decl]
    undeclared = []
    for p in entries:
        nm = p.name + ("/" if p.is_dir() else "")
        if not any(fnmatch.fnmatch(nm, s) or fnmatch.fnmatch(p.name, s) for s, _ in shapes):
            undeclared.append(nm)
    if undeclared:
        rows.append(("scripts.entry_declared", "blocking", "FAIL",
                     f"선언된 이름꼴 어디에도 들지 않는 항목 {len(undeclared)}건: "
                     + " · ".join(undeclared[:6])
                     + f" — {_rel(GOVERNING_DOC)} 의 코드 트리 표를 먼저 고친다"))
    else:
        rows.append(("scripts.entry_declared", "blocking", "PASS",
                     f"최상위 {len(entries)}건 전부 선언된 이름꼴에 든다"))

    registry = next((src[-1] for shape, src in shapes if shape == GATE_GLOB and src), None)
    gates = sorted(p.name for p in entries if fnmatch.fnmatch(p.name, GATE_GLOB))
    if registry is None:
        rows.append(("scripts.gate_registered", "blocking", "FAIL",
                     f"게이트 행이 등록부 자리를 적지 않았다 — {_rel(GOVERNING_DOC)} 의 "
                     "코드 트리 표 마지막 칸이 그 자리다"))
    else:
        reg = PROJECT_ROOT / registry
        if not reg.is_file():
            rows.append(("scripts.gate_registered", "blocking", "FAIL",
                         f"선언된 등록부가 실재하지 않음: {registry}"))
        elif not gates:
            rows.append(("scripts.gate_registered", "blocking", "FAIL",
                         f"코드 트리에서 게이트('{GATE_GLOB}')를 한 건도 찾지 못함 — "
                         "대조 대상이 없는 것은 통과가 아니다"))
        else:
            src = reg.read_text(encoding="utf-8")
            unreg = [g for g in gates if g not in src]
            if unreg:
                rows.append(("scripts.gate_registered", "blocking", "FAIL",
                             f"등록부에 이름이 없는 게이트 {len(unreg)}건: " + " · ".join(unreg[:6])
                             + f" — {registry} 가 부르지 않는 게이트는 만들어 두기만 한 것이고, "
                               "그 자리는 검사된 적이 없다"))
            else:
                rows.append(("scripts.gate_registered", "blocking", "PASS",
                             f"게이트 {len(gates)}종 전부 {registry} 에 등록"))

    imported = _imported_names(SCRIPTS_ROOT)
    unreachable = []
    for p in sorted(SCRIPTS_ROOT.glob("*.py")):
        if fnmatch.fnmatch(p.name, GATE_GLOB) or fnmatch.fnmatch(p.name, HARNESS_GLOB):
            continue
        if p.stem in imported:
            continue
        if _has_entrypoint(p.read_text(encoding="utf-8")):
            continue
        unreachable.append(p.name)
    if unreachable:
        rows.append(("scripts.module_reachable", "blocking", "FAIL",
                     f"부르는 곳도 진입점도 없는 모듈 {len(unreachable)}건: "
                     + " · ".join(unreachable[:6])
                     + " — 아무도 부르지 않는 파일은 코드 트리에서 이름만 차지한다. "
                       "반증 하네스는 되부르는 곳이 없는 것이 정상이라 이 검사의 대상이 아니다"))
    else:
        rows.append(("scripts.module_reachable", "blocking", "PASS",
                     f"게이트·하네스 밖 모듈 전부 import 되거나 진입점을 갖는다"))
    return rows


def check_byproduct() -> list:
    rows = []
    logs_decl, scripts_decl, how = declared_byproduct(GOVERNING_DOC)
    if logs_decl is None:
        rows.append(("contract.byproduct_declared", "blocking", "FAIL",
                     f"{how} — 선언을 지워 대조를 없애는 것으로 이 검사를 끌 수 없다. "
                     "선언을 읽지 못하면 두 트리는 이 실행에서 판정되지 않는다"))
        return rows
    rows.append(("contract.byproduct_declared", "blocking", "PASS", how))
    rows += check_logs(logs_decl)
    rows += check_scripts(scripts_decl)
    return rows


def report(rows: list) -> int:
    for check, tier, status, detail in rows:
        print(f"[{status}] {tier:<8s} byproduct/{check} — {detail}")
    bf = sum(1 for _, t, s, _ in rows if t == "blocking" and s == "FAIL")
    af = sum(1 for _, t, s, _ in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 트리 2벌 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, _, s, _ in rows if s == 'PASS')}, FAIL {bf + af} "
          f"(blocking {bf} / advisory {af}), SKIP {sum(1 for _, _, s, _ in rows if s == 'SKIP')}")
    if bf:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {bf}건, exit 1")
    return 1 if bf else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 부산물 트리 배치 게이트")
    ap.add_argument("--case-dir", help="호출 호환용 — 이 게이트는 쓰지 않는다")
    ap.parse_args()

    print(f"=== check_feature_byproduct_layout v{__version__} ===")
    print(f"관장 문서 : {_rel(GOVERNING_DOC)}")
    print(f"로그 트리 : {_rel(LOGS_ROOT)}")
    print(f"코드 트리 : {_rel(SCRIPTS_ROOT)}")
    return report(check_byproduct())


if __name__ == "__main__":
    raise SystemExit(main())
