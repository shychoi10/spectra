#!/usr/bin/env python3
"""_audit_code_neutrality.py — AST analysis for the pipeline code-neutrality guard.

Spec: scripts/capability/answer/answer_pipeline/audit_answer.py (--code-neutrality)
Ontology: 해당 없음 (Python 소스 검사).
배경: 답변 검증과 소스 AST 분석의 책임을 분리한다.
사용: audit_answer.py --code-neutrality에서 호출하는 내부 모듈.
LLM 호출: 0건.

The engine reads Python source and classifies comparison and regex literals.
The caller supplies registry-derived vocabulary and classifiers; answer auditing,
repository paths, CLI policy, and cache lifetime remain with the audit facade.
"""

from __future__ import annotations

__version__ = "1.0.0"

import ast as _ast
import re
from pathlib import Path

# -----------------------------------------------------------------------------
# Meta-guard — pipeline CODE teaching-to-the-test scan
# -----------------------------------------------------------------------------
# check_system_prompt_neutrality scans the DOCTRINE (system_prompt.md) but not the
# audit/pipeline CODE itself — "the auditor was never audited". The recurring code
# antipattern is a SPECIFIC domain INSTANCE literal compared against the answer text
# (e.g. `"38.133" in text`, `"codebookParametersAddition-r16" in text`): a single eval
# defect's value frozen into a gate that then only fires on that one value. This guard
# AST-walks comparison (In/Eq/NotEq) nodes and flags a string operand that is a concrete
# instance — an IE name WITH a release suffix (camelCase…-rNN) or a BARE spec number used
# as a whole-string proxy. Regex sources, generic structural keys (ieName/chunkId), and
# human-readable message strings are NOT instance-in-comparison and stay exempt.
# 표기 변형은 부류를 바꾸지 않는다: 하이픈이 섞인 IE 이름과 파트 접미가 붙은 규격번호도
# 같은 인스턴스 리터럴이므로, 구분자 하나로 인식기를 빠져나가게 두면 검사 대상이 아니라
# 표기 규약을 검사하는 꼴이 된다.
_CODE_IE_INSTANCE_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-r\d+")
_CODE_BARE_SPEC_RE = re.compile(r"^\s*3[0-9]\.\d{3}(?:-\d{1,2})*\s*$")


def _is_domain_instance_literal(
    s: str, *, ie_instance_re=_CODE_IE_INSTANCE_RE, bare_spec_re=_CODE_BARE_SPEC_RE,
) -> str | None:
    """특정 사례에 종속된 문자열이면 검사 사유를 반환하고, 아니면 None을 반환한다."""
    if ie_instance_re.search(s):
        return f"concrete IE instance with release suffix: {s!r}"
    if bare_spec_re.match(s):
        return f"bare spec-number proxy compared against text: {s!r}"
    return None


# 비교식뿐 아니라 정규식에 고정된 도메인 사례도 검사한다.
# 패턴의 메타문자·수량자·문자 클래스는 구분 값으로 치환하고, 남은 고정 문자열을
# 인스턴스 분류기에 전달한다. 이 변환은 정규식의 완전한 의미 분석이 아닌 보수적 검사다.
_CODE_PATTERN_FUNCS = {"compile", "search", "match", "fullmatch", "findall",
                       "finditer", "sub", "subn", "split"}
_CODE_PATTERN_META_RE = re.compile(r"\\[bdswAZ]|\(\?[:=!iP<]|\[\^|\{\d+,\d*\}")
_CODE_PATTERN_CLASS_ESC = frozenset("dDwWsSbBAZzGnrtfve")
_CODE_PATTERN_SENTINEL = "\x00"


def _string_operands(node):
    """문자열 상수와 리스트·튜플·셋의 직접 문자열 원소를 수집한다."""
    if isinstance(node, _ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (_ast.List, _ast.Tuple, _ast.Set)):
        return [element.value for element in node.elts
                if isinstance(element, _ast.Constant) and isinstance(element.value, str)]
    return []


def _regex_literal_skeleton(
    pat: str, *, sentinel=_CODE_PATTERN_SENTINEL, class_esc=_CODE_PATTERN_CLASS_ESC,
) -> str:
    """정규식의 가변 부분을 구분 값으로 치환해 고정 문자열 검사에 사용할 형태로 만든다."""
    sent = sentinel
    out, i, n = [], 0, len(pat)
    while i < n:
        c = pat[i]
        if c == "\\":
            if i + 1 < n:
                out.append(sent if pat[i + 1] in class_esc else pat[i + 1])
                i += 2
            else:
                out.append(sent)
                i += 1
            continue
        if c == "[":
            j = i + 1
            if j < n and pat[j] == "^":
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 2 if pat[j] == "\\" else 1
            out.append(sent)
            i = j + 1
            continue
        if c == "{":
            j = pat.find("}", i)
            if j != -1 and all(ch.isdigit() or ch == "," for ch in pat[i + 1:j]):
                if out and out[-1] != sent:
                    out[-1] = sent
                out.append(sent)
                i = j + 1
                continue
            out.append(c)
            i += 1
            continue
        if c in "?*+":
            if out and out[-1] != sent:
                out[-1] = sent
            out.append(sent)
            i += 1
            continue
        if c == "(":
            j = i + 1
            if j < n and pat[j] == "?":
                j += 1
                if j < n and pat[j] == "P":
                    j += 1
                if j < n and pat[j] == "<":
                    j += 1
                    if j < n and pat[j] in "=!":
                        j += 1
                    else:
                        while j < n and pat[j] != ">":
                            j += 1
                        j += 1
                elif j < n and pat[j] in ":=!#":
                    j += 1
                else:
                    while j < n and pat[j].isalpha():
                        j += 1
                    if j < n and pat[j] == ")":
                        j += 1
            out.append(sent)
            i = j
            continue
        if c in ")|^$.":
            out.append(sent)
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _is_domain_instance_pattern(
    pat: str, *, series_pattern_factory, literal_skeleton=_regex_literal_skeleton,
    ie_instance_re=_CODE_IE_INSTANCE_RE,
) -> str | None:
    """정규식에 특정 IE 이름이나 규격번호가 고정되어 있으면 사유를 반환하고, 일반 구조 패턴이면 None을 반환한다."""
    sk = literal_skeleton(pat)
    m = ie_instance_re.search(sk)
    if m:
        return f"concrete IE instance frozen into a regex source: {m.group(0)!r}"
    m = series_pattern_factory().search(sk)
    if m:
        tail = re.match(r"[.]([0-9]{3})", sk[m.end():])
        shown = f"{m.group(1)}.{tail.group(1)}" if tail else m.group(1)
        kind = "number" if tail else "series"
        return (f"3GPP spec {kind} frozen into a regex source "
                f"(vocabulary from spec_registry): {shown!r}")
    return None


def _pattern_sources(
    tree, *, pattern_meta_re=_CODE_PATTERN_META_RE, pattern_funcs=_CODE_PATTERN_FUNCS,
):
    """패턴으로 쓰이는 문자열 상수 → (줄번호, 소스).

    두 경로로 모은다: 정규식 메타문자를 담은 문자열 상수(모듈 상수로 놓인 패턴), 그리고
    re.* 호출의 첫 인자(상수·문자열 덧셈·f-string 의 리터럴 조각). docstring 은 뺀다 —
    설명문이 메타문자를 담았다고 패턴이 되지는 않는다.
    """
    def _arg_strings(node):
        if isinstance(node, _ast.BinOp) and isinstance(node.op, _ast.Add):
            return _arg_strings(node.left) + _arg_strings(node.right)
        if isinstance(node, _ast.JoinedStr):
            parts = [value.value if isinstance(value, _ast.Constant)
                     and isinstance(value.value, str) else _CODE_PATTERN_SENTINEL
                     for value in node.values]
            return ["".join(parts)] if parts else []
        return _string_operands(node)

    docs = set()
    for n in _ast.walk(tree):
        body = getattr(n, "body", None)
        if isinstance(n, (_ast.Module, _ast.FunctionDef, _ast.AsyncFunctionDef,
                          _ast.ClassDef)) and body and isinstance(body[0], _ast.Expr) \
                and isinstance(body[0].value, _ast.Constant) \
                and isinstance(body[0].value.value, str):
            docs.add(id(body[0].value))
    out = set()
    for n in _ast.walk(tree):
        if isinstance(n, _ast.Constant) and isinstance(n.value, str) \
                and id(n) not in docs and pattern_meta_re.search(n.value):
            out.add((n.lineno, n.value))
        elif isinstance(n, _ast.Call) and n.args:
            f = n.func
            nm = f.attr if isinstance(f, _ast.Attribute) else (
                f.id if isinstance(f, _ast.Name) else None)
            mod = f.value.id if isinstance(f, _ast.Attribute) \
                and isinstance(f.value, _ast.Name) else None
            if nm in pattern_funcs and mod in (None, "re"):
                ln = getattr(n.args[0], "lineno", n.lineno)
                for s in _arg_strings(n.args[0]):
                    out.add((ln, s))
    return sorted(out)


_COMPREHENSION_SCOPES = (_ast.ListComp, _ast.SetComp, _ast.DictComp, _ast.GeneratorExp)
_DEFINITION_SCOPES = (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef, _ast.Lambda)


def _scope_nodes(scope, *, eager_annotations=True):
    """정의와 comprehension의 어휘 스코프, 정의 시 평가식을 구분한다."""
    boundary = _DEFINITION_SCOPES + _COMPREHENSION_SCOPES
    if isinstance(scope, _ast.Lambda):
        pending = [scope.body]
    elif isinstance(scope, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
        pending = list(reversed(scope.body))
    elif isinstance(scope, _COMPREHENSION_SCOPES):
        values = [scope.key, scope.value] if isinstance(scope, _ast.DictComp) else [scope.elt]
        pending = list(reversed(scope.generators + values))
    else:
        pending = [scope]
    while pending:
        node = pending.pop()
        yield node
        if node is not scope and isinstance(node, boundary):
            # 정의 시 평가되는 인자는 둘러싼 스코프에 속한다.
            expressions = list(getattr(node, "decorator_list", []))
            if isinstance(node, _COMPREHENSION_SCOPES):
                expressions = [node.generators[0].iter]
            elif isinstance(node, _ast.ClassDef):
                expressions += node.bases + [keyword.value for keyword in node.keywords]
            else:
                expressions += node.args.defaults + [value for value in node.args.kw_defaults
                                                     if value is not None]
                if eager_annotations and not isinstance(node, _ast.Lambda):
                    args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                    args += [arg for arg in (node.args.vararg, node.args.kwarg) if arg is not None]
                    expressions += [arg.annotation for arg in args if arg.annotation is not None]
                    if node.returns is not None:
                        expressions.append(node.returns)
            pending.extend(reversed(expressions))
        elif (isinstance(scope, _COMPREHENSION_SCOPES)
              and node is scope.generators[0]):
            # 첫 iterable은 위에서 바깥 스코프에 배정했다.
            pending.extend(reversed([node.target] + node.ifs))
        else:
            pending.extend(reversed(list(_ast.iter_child_nodes(node))))


def _scope_bindings(scope, nodes):
    """현재 스코프의 대입과 인자를 모아 바깥의 동명 리터럴을 가린다."""
    binds = {}
    binding_nodes = list(nodes)
    for node in nodes:
        if isinstance(node, _COMPREHENSION_SCOPES):
            # :=는 comprehension의 순회 변수와 달리 둘러싼 스코프에 바인딩한다.
            pending = list(_ast.iter_child_nodes(node))
            while pending:
                child = pending.pop()
                if isinstance(child, _DEFINITION_SCOPES):
                    continue
                if isinstance(child, _ast.NamedExpr):
                    binding_nodes.append(child)
                pending.extend(_ast.iter_child_nodes(child))
    args = getattr(scope, "args", None)
    if args is not None:
        for arg in args.posonlyargs + args.args + args.kwonlyargs:
            binds[arg.arg] = []
        for arg in (args.vararg, args.kwarg):
            if arg is not None:
                binds[arg.arg] = []
    for node in binding_nodes:
        if isinstance(node, _ast.Name) and isinstance(node.ctx, _ast.Store):
            binds.setdefault(node.id, [])
        elif node is not scope and isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
            binds.setdefault(node.name, [])
        elif isinstance(node, (_ast.Import, _ast.ImportFrom)):
            for alias in node.names:
                binds.setdefault(alias.asname or alias.name.split(".")[0], [])
        elif isinstance(node, _ast.ExceptHandler) and node.name:
            binds.setdefault(node.name, [])
        elif isinstance(node, (_ast.MatchAs, _ast.MatchStar)) and node.name:
            binds.setdefault(node.name, [])
        elif isinstance(node, _ast.MatchMapping) and node.rest:
            binds.setdefault(node.rest, [])
        if isinstance(node, _ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, (_ast.AnnAssign, _ast.NamedExpr)):
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, _ast.Name):
                binds.setdefault(target.id, []).extend(_string_operands(value))
    return binds


def check_pipeline_code_neutrality(
    py_paths, *, literal_classifier, pattern_classifier, pattern_sources=_pattern_sources,
) -> dict:
    """파이프라인 CODE의 teaching-to-the-test 검출 (meta-guard).

    Python 파일을 AST로 읽고 In/Eq/NotEq 비교식의 문자열 피연산자를 검사한다.
    리스트·튜플·셋에 직접 담긴 문자열도 포함한다. IE 이름과 release 접미부,
    규격번호처럼 특정 사례를 나타내는 문자열은 위반으로 기록한다. 정규식은
    가변 부분을 치환한 문자열로 같은 분류기를 적용한다. 비교에 쓰이지 않는
    Q_CONFIG 같은 데이터 사전과 메시지, 일반 스키마를 표현하는 정규식은 구분한다.

    비교 대상은 직접 작성한 문자열 리터럴에 한정되지 않는다. 같은 스코프에서
    리스트에 담아 이름으로 부르거나(`pats = [...]; x in pats`) 순회 대상으로 넘기면
    (`any(p in text for p in [...])`) 동작은 그대로인 채 검사만 빠져나간다. 우회가
    쉬운 검사는 우회될 수 있으므로, 이름 바인딩과 순회 iterable도 같은 검사 범위에 포함한다.

    --code-neutrality의 프로세스 종료 코드로 실패를 전달한다. 입력이 답변 본문이 아닌
    Python 파일 경로이므로 개별 답변의 검사 결과와 별도로 실행한다. docstring과
    주석의 산문은 이 AST 검사의 대상에 포함하지 않는다.
    """
    violations = []

    def _flag(p, lineno, strings):
        for s in strings:
            reason = literal_classifier(s)
            if reason:
                violations.append(f"{p.name}:L{lineno}: {reason}")

    for p in py_paths:
        p = Path(p)
        try:
            tree = _ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as e:
            violations.append(f"{p.name}: parse 실패 ({e})")
            continue
        eager_annotations = not any(
            isinstance(node, _ast.ImportFrom) and node.module == "__future__"
            and any(alias.name == "annotations" for alias in node.names)
            for node in tree.body)
        scopes = [(tree, {})]
        module_bindings = _scope_bindings(
            tree, list(_scope_nodes(tree, eager_annotations=eager_annotations)))
        while scopes:
            scope, inherited = scopes.pop()
            nodes = list(_scope_nodes(scope, eager_annotations=eager_annotations))
            binds = dict(inherited)
            for node in nodes:
                if isinstance(node, _ast.Global):
                    for name in node.names:
                        binds[name] = module_bindings.get(name, [])
            binds.update(_scope_bindings(scope, nodes))
            for node in nodes:
                if node is not scope and isinstance(node, _DEFINITION_SCOPES + _COMPREHENSION_SCOPES):
                    # 메서드는 클래스 네임스페이스 대신 클래스 바깥의 어휘 스코프를 참조한다.
                    scopes.append((node, inherited if isinstance(scope, _ast.ClassDef) else binds))
                    if isinstance(node, _COMPREHENSION_SCOPES):
                        iterable = node.generators[0].iter
                        strings = _string_operands(iterable)
                        if isinstance(iterable, _ast.Name):
                            strings += binds.get(iterable.id, [])
                        _flag(p, iterable.lineno, strings)
                if isinstance(node, (_ast.comprehension, _ast.For, _ast.AsyncFor)):
                    if isinstance(scope, _COMPREHENSION_SCOPES) and node is scope.generators[0]:
                        continue
                    src = _string_operands(node.iter)
                    if not src and isinstance(node.iter, _ast.Name):
                        src = binds.get(node.iter.id, [])
                    _flag(p, getattr(node.iter, "lineno", getattr(scope, "lineno", 0)), src)
                    continue
                if not isinstance(node, _ast.Compare):
                    continue
                if not any(isinstance(op, (_ast.In, _ast.Eq, _ast.NotEq)) for op in node.ops):
                    continue
                for operand in [node.left] + list(node.comparators):
                    _flag(p, node.lineno, _string_operands(operand))
                    if isinstance(operand, _ast.Name):
                        _flag(p, node.lineno, binds.get(operand.id, []))
        for _ln, _pat in pattern_sources(tree):
            _reason = pattern_classifier(_pat)
            if _reason:
                violations.append(f"{p.name}:L{_ln}: {_reason}")
    uniq = sorted(set(violations))
    return {
        "rule": "CODE-NEUTRALITY (pipeline teaching-to-the-test — instance literal in comparison or regex source)",
        "passed": len(violations) == 0,
        "violations": uniq[:25],
        # Full count beside the displayed slice, so a scan that overflows the cap
        # cannot look smaller than it is.
        "violation_total": len(uniq),
    }
