#!/usr/bin/env python3
"""check_failure_identity_retention.py — 실패 항목의 식별 정보와 목록 잘림 표시를 검사합니다.

Spec: 아래 "검사 조건" 및 --selfcheck의 양성·음성 반례 계약.
Ontology: 해당 없음 (Python 기록물 구성의 정적 검사).
Cycle: 같은 코드 범위의 목록·길이·기록값을 대조해 잘림 표시를 판정합니다.
배경: 같은 이름을 쓰는 서로 다른 함수·클래스·lambda의 값을 섞지 않는다.
사용: python3 -B scripts/common/validation/check_failure_identity_retention.py --selfcheck
LLM 호출: 없음.

## 무엇을 막는가

파싱·적재 리포트는 대개 이렇게 생겼다.

    report = {
        'summary': {'total': len(tasks), 'failed': len(errors)},
        'errors': errors[:100],
    }

`failed` 는 177 이라고 적히고 `errors` 에는 100 건만 남는다. 나머지 77 건의 **식별 정보는
기록되지 않는다**. 실패 건수만으로는 어떤 문서가 누락됐는지 확인할 수 없다. 과거 실측에서는 RAN5 phase-6 리포트가 `failed:
177` 을 적고 100 건만 남겼고, 그 때문에 결손 문서 8 건이 어느 목록에도 나타나지
않았다.

## 검사 조건

미리보기 목록은 키 이름이나 형제 키의 전량 수로 잘림을 표시한다.
**같은 목록의 길이는 기록하면서 목록의 잘림을 표시하지 않는 경우**를 찾는다.
다음 세 조건이 동시에 성립할 때 위반으로 본다.

1. dict 리터럴의 **값** 자리에 잘림(`X[:N]`)이 있다 — 즉 기록으로 나간다.
2. 같은 함수 안에서 그 `X` 의 **길이를 잰다**(`len(X)`) — 수는 남는다.
3. **키 이름이 잘림을 말하지 않는다** — `sample`·`preview`·`excerpt`·`example`·
   `head`·`top`·`first`·`snippet` 중 어느 것도 담지 않고, 자르는 수 `N` 도 이름에 없다.

추가로, 잘리는 변수는 **목록으로 생성되거나 사용된 변수**여야 한다. 문자열 길이
제한을 실패 항목 누락으로 판정하지 않도록, 같은 코드 범위에서 `X = []` ·
`X.append(...)` · `X = [... for ...]`처럼 목록으로 사용된 변수만 검사한다.

조건 3은 미리보기임을 명시한 목록을 검사에서 제외한다. `'drops_sample': drops[:200]` 은 이름이 이미 표본임을 말하므로
읽는 이가 전량으로 오해할 길이 없다. 같은 dict 안에 그 목록의 **전량 수**를 적는
형제 키(`'violation_total': len(violations)`)가 있어도 전체 건수와 표시 건수를
구분할 수 있으므로 검사에서 제외한다.

## 왜 정적 검사인가

잘린 리포트도 정상 종료하고 스키마 검사를 통과할 수 있다.
정상 종료 여부와 별개로 잘림 표시를 확인하기 위해 소스의 세 조건을 검사한다.

## 반증 가능성

`--selfcheck` 는 양방향으로 잰다. ① 깨끗한 파일에 잘림을 심으면 잡아내는가
② 이름이 잘림을 말하는 형태는 통과시키는가. 하나라도 어긋나면 종료 코드 1 —
아무것이나 잡는 검사와 아무것도 못 잡는 검사는 똑같이 쓸모없다.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 잘림을 말하는 이름들. 이 중 하나가 키에 있으면 읽는 이가 전량으로 오해하지 않는다.
_DECLARES = ("sample", "preview", "excerpt", "example", "head", "top", "first", "snippet")

# 자기 루트를 쓰는 SUB-PC 하위 시스템 — 이 리포의 계약 밖이다.
_OUT_OF_SCOPE = ("scripts/common/corpus-collection/",)

# 위반을 보고하되 종료 실패에 포함하지 않는 경로와 그 사유입니다.
# 검사 결과와 적용 제외 여부를 함께 출력해 미검사를 위반 0건으로 해석하지 않게 합니다.
_ADVISORY = {
    "scripts/publication/paper/": "논문 트랙 — 측정 산출물이 제출본에 묶여 있어 이 트랙이 손대지 않는다",
    "scripts/capability/answer/answer_pipeline/audit_answer.py":
        "감사기 검사 집합이 단일 커밋으로 동결돼 있다 — 출력 모양을 바꾸면 census 재현이 깨진다",
}


def _advisory_reason(rel: str) -> str | None:
    for pref, why in _ADVISORY.items():
        if rel.startswith(pref):
            return why
    return None


def _declares_truncation(key: str, bound: int | None) -> bool:
    k = key.lower()
    if any(w in k for w in _DECLARES):
        return True
    return bound is not None and str(bound) in k


def _has_sibling_total(node: ast.Dict, name: str) -> bool:
    """같은 dict 안에 그 목록의 전량 수를 적는 형제 키가 있는가."""
    for v in node.values:
        if (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                and v.func.id == "len" and v.args
                and isinstance(v.args[0], ast.Name) and v.args[0].id == name):
            return True
    return False


_SCOPES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def _outer_expressions(node: ast.AST) -> list[ast.AST]:
    """Nested definitions evaluate defaults, annotations and decorators outside their body."""
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *(k.value for k in node.keywords)]
    args = node.args
    out = [*args.defaults, *(v for v in args.kw_defaults if v is not None)]
    for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
        if arg is not None and arg.annotation is not None:
            out.append(arg.annotation)
    if not isinstance(node, ast.Lambda):
        out.extend(node.decorator_list)
        if node.returns is not None:
            out.append(node.returns)
    return out


def _scope_walk(scope: ast.AST):
    """Walk one lexical body, retaining expressions evaluated in its nested definitions."""
    yield scope
    body = [scope.body] if isinstance(scope, ast.Lambda) else scope.body
    stack = list(reversed(body))
    while stack:
        node = stack.pop()
        yield node
        children = (_outer_expressions(node) if isinstance(node, _SCOPES)
                    else list(ast.iter_child_nodes(node)))
        stack.extend(reversed(children))


def _list_names(fn: ast.AST) -> set[str]:
    """현재 코드 범위에서 목록으로 생성되거나 사용된 변수명을 반환합니다.

    문자열 길이 제한을 목록 항목 누락으로 판정하지 않도록 구분합니다.
    """
    out: set[str] = set()
    for n in _scope_walk(fn):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and isinstance(
                        n.value, (ast.List, ast.ListComp)):
                    out.add(t.id)
                elif (isinstance(t, ast.Name) and isinstance(n.value, ast.Call)
                      and isinstance(n.value.func, ast.Name)
                      and n.value.func.id in ("list", "sorted")):
                    out.add(t.id)
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
              and n.func.attr in ("append", "extend")
              and isinstance(n.func.value, ast.Name)):
            out.add(n.func.value.id)
    return out


def _measured_names(fn: ast.AST) -> set[str]:
    """이 함수 안에서 `len(X)` 로 길이를 재는 이름들."""
    out: set[str] = set()
    for n in _scope_walk(fn):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id == "len" and n.args
                and isinstance(n.args[0], ast.Name)):
            out.add(n.args[0].id)
    return out


def audit_source(src: str) -> list[tuple[int, str, str, int | None]]:
    """(행, 키, 잘리는 이름, 자르는 수) 목록. 파싱 불가면 빈 목록."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []

    scopes = [n for n in ast.walk(tree) if isinstance(n, _SCOPES)]
    hits: list[tuple[int, str, str, int | None]] = []
    seen: set[tuple[int, str]] = set()

    for scope in scopes:
        measured = _measured_names(scope) & _list_names(scope)
        if not measured:
            continue
        for node in _scope_walk(scope):
            if not isinstance(node, ast.Dict):
                continue
            for k, v in zip(node.keys, node.values):
                if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                    continue
                if not (isinstance(v, ast.Subscript) and isinstance(v.slice, ast.Slice)):
                    continue
                if not isinstance(v.value, ast.Name) or v.value.id not in measured:
                    continue
                # A plain full slice copies every identity; it does not truncate.
                if (v.slice.lower is None and v.slice.upper is None
                        and v.slice.step is None):
                    continue
                up = v.slice.upper
                bound = up.value if isinstance(up, ast.Constant) and isinstance(up.value, int) else None
                if _declares_truncation(k.value, bound):
                    continue
                if _has_sibling_total(node, v.value.id):
                    continue
                key = (v.lineno, k.value)
                if key in seen:
                    continue
                seen.add(key)
                hits.append((v.lineno, k.value, v.value.id, bound))
    return sorted(hits)


def _targets(root: Path) -> list[Path]:
    out = []
    for f in sorted((root / "scripts").rglob("*.py")):
        rel = f.relative_to(root).as_posix()
        if any(rel.startswith(p) for p in _OUT_OF_SCOPE):
            continue
        out.append(f)
    return out


def run(root: Path, verbose: bool) -> int:
    files = _targets(root)
    bad = 0
    advisory: list[tuple[str, str, list]] = []
    for f in files:
        hits = audit_source(f.read_text(encoding="utf-8", errors="replace"))
        if not hits:
            continue
        rel = f.relative_to(root).as_posix()
        why = _advisory_reason(rel)
        if why:
            advisory.append((rel, why, hits))
            continue
        bad += len(hits)
        print(f"[VIOLATION] {rel}")
        for ln, key, name, bound in hits:
            b = bound if bound is not None else "?"
            print(f"    {ln}행  '{key}': {name}[:{b}]  — len({name}) 는 적히는데 목록은 잘린다")

    if advisory:
        n = sum(len(h) for _, _, h in advisory)
        print(f"[ADVISORY] 차단하지 않는 트리 {len(advisory)}개 파일 · {n}건")
        for rel, why, hits in advisory:
            print(f"    {rel}  ({len(hits)}건) — {why}")

    print(f"\n검사 대상 {len(files)}개 파일 · 차단 위반 {bad}건"
          f" · advisory {sum(len(h) for _, _, h in advisory)}건")
    if bad:
        print("이름을 자르지 말 것. 미리보기가 목적이면 키 이름에 그렇다고 쓰거나"
              f" 형제 키에 전량 수를 적을 것({'·'.join(_DECLARES)} 또는 자르는 수).")
        return 1
    return 0


_CLEAN = '''
def save_report(results):
    errors = []
    errors.append("x")
    return {"summary": {"total": len(results), "failed": len(errors)}, "errors": errors}
'''
_DECLARED = '''
def save_report(results):
    drops = []
    drops.append("x")
    return {"summary": {"total": len(results), "dropped": len(drops)},
            "drops_sample": drops[:200]}
'''
_TEXT = '''
def save_report(span):
    return {"summary": {"chars": len(span)}, "span": span[:160]}
'''
_SIBLING = '''
def save_report():
    errors = []
    errors.append("x")
    return {"errors": errors[:25], "error_total": len(errors)}
'''


def selfcheck() -> int:
    clean = audit_source(_CLEAN)
    hurt = audit_source(_CLEAN.replace("errors}", "errors[:100]}"))
    declared = audit_source(_DECLARED)
    text = audit_source(_TEXT)
    sib = audit_source(_SIBLING)
    full_copy = audit_source(_CLEAN.replace("errors}", "errors[:]}"))
    tail = audit_source(_CLEAN.replace("errors}", "errors[1:]}"))
    ok_clean = not clean
    ok_hurt = len(hurt) == 1 and hurt[0][1] == "errors"
    ok_decl = not declared
    ok_text = not text
    ok_sib = not sib
    ok_copy = not full_copy
    ok_tail = len(tail) == 1 and tail[0][1] == "errors"
    print(f"  깨끗한 형태          → 위반 {len(clean)}건 ({'통과' if ok_clean else '실패'})")
    print(f"  잘림을 심음          → 위반 {len(hurt)}건 ({'통과' if ok_hurt else '실패'})")
    print(f"  이름이 표본이라 말함 → 위반 {len(declared)}건 ({'통과' if ok_decl else '실패'})")
    print(f"  문자열을 줄임        → 위반 {len(text)}건 ({'통과' if ok_text else '실패'})")
    print(f"  형제 키가 전량을 적음 → 위반 {len(sib)}건 ({'통과' if ok_sib else '실패'})")
    print(f"  목록 전체를 복사함   → 위반 {len(full_copy)}건 ({'통과' if ok_copy else '실패'})")
    print(f"  목록 앞부분을 버림   → 위반 {len(tail)}건 ({'통과' if ok_tail else '실패'})")
    # Independent lexical bodies may reuse a name for a list and a prose string.
    counted = 'errors = []\nerrors.append("x")\nsize = len(errors)\n'
    text_record = 'errors = "ordinary prose"\nrecord = {"message": errors[:100]}\n'
    positive = counted + 'record = {"errors": errors[:100]}\n'
    def indent(src):
        return "".join("    " + line + "\n" for line in src.splitlines())
    cases = [
        ("sibling functions", 'def counted():\n' + indent(counted)
         + 'def message():\n' + indent(text_record), 0),
        ("nested function", 'def counted():\n' + indent(counted
         + 'def message():\n' + indent(text_record)), 0),
        ("sibling classes", 'class Counted:\n' + indent(counted)
         + 'class Message:\n' + indent(text_record), 0),
        ("nested class", 'class Counted:\n' + indent(counted
         + 'class Message:\n' + indent(text_record)), 0),
        ("method boundary", 'class Counted:\n' + indent(counted
         + 'def message(self):\n' + indent(text_record)), 0),
        ("lambda boundary", counted + 'message = lambda errors: {"message": errors[:100]}\n', 0),
        ("same module", positive, 1),
        ("same function", 'def report():\n' + indent(positive), 1),
        ("same class", 'class Report:\n' + indent(positive), 1),
        ("same lambda", 'report = lambda errors: (errors.append("x"), len(errors), '
         '{"errors": errors[:100]})\n', 1),
        ("function default belongs outside", counted
         + 'def report(value={"errors": errors[:100]}):\n    pass\n', 1),
        ("lambda default belongs outside", counted
         + 'report = lambda value={"errors": errors[:100]}: value\n', 1),
        ("class base belongs outside", counted
         + 'class Report(factory({"errors": errors[:100]})):\n    pass\n', 1),
    ]
    scope_ok = True
    for name, source, want in cases:
        got = len(audit_source(source))
        good = got == want
        scope_ok = scope_ok and good
        print(f"  scope {name}: {got}/{want} ({'통과' if good else '실패'})")
    ok = ok_clean and ok_hurt and ok_decl and ok_text and ok_sib and ok_copy and ok_tail and scope_ok
    print("자기검사: " + ("PASS" if ok else "FAIL — 이 검사는 판별력이 없습니다"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selfcheck", action="store_true",
                    help="검사가 위반을 잡고 정당한 형태는 통과시키는지 먼저 확인한다")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
    return run(PROJECT_ROOT, a.verbose)


if __name__ == "__main__":
    sys.exit(main())
