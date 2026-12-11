#!/usr/bin/env python3
"""공통 코드의 TSG 고정 경로를 검사한다.

검사 대상은 ``scripts/common``이다. TSG 전용 트리와 축 레지스트리의 선언 파일은
각각 고유 역할에 따라 제외한다. TSG·WG 이름은 ``common/axis.py``에서 읽는다.

AST로 다음 두 유형을 검사한다.
  * 한 경로식에서 TSG 리터럴과 가변 조각이 함께 사용되는 경우
  * 상수에 고정한 TSG 경로를 다른 문장에서 경로 합성, 문자열 연결, f-string,
    디렉토리 탐색 또는 argparse 기본값으로 사용하는 경우

경로 상수는 ``/``로 나누어 보고, 이름은 해당 스코프에서 유일한 상수 결속을
가질 때 한 겹만 해석한다. WG까지 리터럴로 고정한 경로와 외부 URL은 제외한다.
모듈의 ``COVERED_TSGS`` 선언은 문장을 건너는 검사만 면제하며, 면제 내역도
출력한다. 한 식 안에 흩어진 TSG 리터럴은 선언과 함께 있어도 검사한다.

구문만으로 WG 변수의 의미까지 추론하지는 않는다. 고정한 WG 리터럴이 없는
경로의 가변 조각을 검사하므로, 결과의 파일·줄 번호를 실제 사용과 대조한다.
파일 읽기·파싱 실패와 검사 대상의 부재는 ScanLedger에 기록한다.

Usage:
    python3 scripts/common/data-integrity/check_tsg_axis_adoption.py --verbose

Exit: 0 = 실제로 검사한 대상에서 위반 없음 / 1 = 위반 또는 관측 부족
회귀 사례: test_check_tsg_axis_adoption.py
"""

from __future__ import annotations

import argparse
import ast
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from axis import (  # noqa: E402
    ALL_PARTITIONS,
    PROJECT_ROOT,
    TSG_REGISTRY,
    VALID_TSGS,
    ScanLedger,
)

#: 테스트에서 검사 대상 루트를 임시 디렉토리로 바꿀 수 있게 한다.
#: 환경변수를 지정하지 않으면 저장소 루트를 사용한다.
_ROOT_OVERRIDE = os.environ.get("SPECTRA_AXIS_ADOPTION_ROOT")
SCAN_ROOT = Path(_ROOT_OVERRIDE).resolve() if _ROOT_OVERRIDE else PROJECT_ROOT

#: 여러 TSG에서 재사용하는 공통 코드를 검사한다.
#: `scripts/tsg/{TSG}/` 아래의 TSG 전용 코드는 범위에서 제외한다.
SCOPE = ("scripts/common",)

#: 자기 자신과 레지스트리는 축 이름을 **선언하는** 자리다. 선언을 위반으로 세면
#: 레지스트리를 둘 곳이 없어진다.
DECLARERS = {
    "scripts/common/common/axis.py",
    "scripts/common/data-integrity/check_tsg_axis_adoption.py",
}

_TSG_TOKENS = set(VALID_TSGS) | {TSG_REGISTRY[t]["plenary"] for t in VALID_TSGS}
_WG_TOKENS = set(ALL_PARTITIONS)


class _Visitor(ast.NodeVisitor):
    """AST에서 고정 TSG 경로와 WG 지정 여부를 확인한다.

    선언된 검사 범위와 면제 조건을 사용하며, 파싱 가능한 정적 표현식만 분석한다."""

    def __init__(self, docstrings: set[int]) -> None:
        self.wg_iteration: list[tuple[int, str]] = []
        self.tsg_literal: list[tuple[int, str]] = []
        #: TSG는 상수인데 다른 경로 조각에 변수가 쓰인 표현식을 기록한다.
        self.pinned: list[tuple[int, str]] = []
        #: 경로 연결식의 하위 노드를 중복 집계하지 않도록 처리한 노드를 저장한다.
        self._chained: set = set()
        self._docstrings = docstrings

    # --- WG 순회: 컨테이너 리터럴이 WG 이름을 둘 이상 담는다 ---
    #
    # 담는 문법을 하나라도 빼면 그 문법으로 적힌 순회는 검사된 적이 없게 된다.
    # `PORTS = {"RAN1": 7474, ...}`처럼 딕셔너리로 WG를 선언하는 경우도 수집한다.
    def _collect_names(self, lineno: int, names) -> None:
        hits = [n for n in names if n in _WG_TOKENS]
        if len(hits) >= 2:
            self.wg_iteration.append((lineno, ", ".join(hits[:6])))

    @staticmethod
    def _consts(nodes) -> list[str]:
        return [n.value for n in nodes
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def _collect_seq(self, node) -> None:
        self._collect_names(node.lineno, self._consts(node.elts))

    def visit_List(self, node):  # noqa: N802
        self._collect_seq(node); self.generic_visit(node)

    def visit_Tuple(self, node):  # noqa: N802
        self._collect_seq(node); self.generic_visit(node)

    def visit_Set(self, node):  # noqa: N802
        self._collect_seq(node); self.generic_visit(node)

    def visit_Dict(self, node):  # noqa: N802
        # 하나의 딕셔너리 리터럴에서 키·값을 합쳐 WG 이름이 둘 이상이면 기록한다.
        self._collect_names(node.lineno,
                            self._consts(node.keys) + self._consts(node.values))
        self.generic_visit(node)

    # --- TSG: f-string 의 리터럴 조각에서 "/TSG/" 꼴로 나타난다 ---
    def visit_JoinedStr(self, node):  # noqa: N802
        parts = [v.value if isinstance(v, ast.Constant) else "\x00"
                 for v in node.values]
        joined = "".join(p if isinstance(p, str) else "\x00" for p in parts)
        if _path_segment_hit(joined):
            self.tsg_literal.append((node.lineno, f'f-string {joined!r}'))
            if "\x00" in joined and not _wg_pinned(joined.split("/")):
                self.pinned.append((node.lineno, f'f-string {joined!r}'))
        self.generic_visit(node)

    # --- TSG: Path / "RAN" 형태의 경로 합성 ---
    def visit_BinOp(self, node):  # noqa: N802
        # `corpus / "RAN" / "formal" / wg` 전체를 분석한다. 부분식만 분석하면
        # TSG 상수의 오른쪽에 이어지는 WG 변수를 확인하지 못할 수 있다.
        if isinstance(node.op, ast.Div) and node not in self._chained:
            nodes, segs = _div_chain(node)
            self._chained.update(nodes)
            tail = segs[1:]  # 기준 디렉터리에 해당하는 맨 왼쪽 피연산자는 제외한다
            # 문자열 상수 내부의 /도 분해한다. 예를 들어
            # `ROOT / "logs/tsg/RAN/formal" / wg`에도 고정된 RAN 경로가 포함된다.
            consts = _flat_consts(tail)
            hits = [s for s in consts if s in _TSG_TOKENS]
            if hits:
                self.tsg_literal.append((node.lineno, f'path / "{hits[0]}"'))
                if any(not isinstance(s, ast.Constant) for s in tail) \
                   and not _wg_pinned(consts):
                    self.pinned.append((node.lineno, f'path / "{hits[0]}" (변수 동반)'))
        self.generic_visit(node)

    # --- TSG: 경로 문자열 안의 축 세그먼트 (독스트링 제외) ---
    def visit_Constant(self, node):  # noqa: N802
        v = node.value
        if isinstance(v, str) and node.lineno not in self._docstrings and _path_segment_hit(v):
            self.tsg_literal.append((node.lineno, f'"{v[:60]}"'))


def _div_chain(node: ast.BinOp) -> tuple[list[ast.AST], list[ast.AST]]:
    """나눗셈 연산자로 연결한 경로 표현식을 왼쪽부터 순서대로 분해한다."""
    nodes: list[ast.AST] = []
    segs: list[ast.AST] = []
    cur: ast.AST = node
    while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
        nodes.append(cur)
        segs.append(cur.right)
        cur = cur.left
    segs.append(cur)
    segs.reverse()
    return nodes, segs


def _flat_consts(nodes: list[ast.AST], resolve=None) -> list[str]:
    """정적 경로 조각을 /로 나눠 세그먼트 문자열 목록으로 반환한다.

    resolve가 있으면 조각에 사용된 이름을 한 단계 해석한다. 스킴이 포함된 조각은
    외부 호스트 경로로 보아 이 목록에서 제외한다."""
    out: list[str] = []
    for n in nodes:
        if resolve is not None and isinstance(n, ast.Name):
            n = resolve(n) or n
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "://" not in n.value:
            out.extend(n.value.split("/"))
    return out


def _wg_pinned(segments: list[str]) -> bool:
    """정적으로 확인한 WG 리터럴이 유효한지 검사한다. plenary는 WG 지정으로 세지 않는다."""
    return any(s in _WG_TOKENS and s not in _TSG_TOKENS for s in segments)


def _path_segment_hit(text: str) -> bool:
    """문자열이 TSG 를 **경로 세그먼트**로 담고 있는가.

    `"docs/tsg/RAN/formal"` 은 참, `"RAN 보존 위반"` 은 거짓. f-string 의 치환 자리는
    `\x00` 으로 채워 두므로 `f"{root}/RAN/{wg}"` 도 세그먼트로 보인다.
    """
    if "/" not in text:
        return False
    # URL 스킴이 있으면 외부 서버 경로로 분류해 제외한다.
    # 예를 들어 3GPP FTP의 `tsg_ran/TSG_RAN`은 서버가 정한 경로이므로
    # 로컬 축 레지스트리에 맞춰 일반화할 대상으로 검사하지 않는다.
    if "://" in text:
        return False
    return any(seg in _TSG_TOKENS for seg in text.split("/"))


def _docstring_lines(tree: ast.AST) -> set[int]:
    """독스트링이 차지하는 줄 번호. 산문을 경로로 세지 않기 위해서다."""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
               and isinstance(body[0].value.value, str):
                out.update(range(body[0].lineno, (body[0].end_lineno or body[0].lineno) + 1))
    return out


#: 디렉터리의 이름을 열거하는 호출. 기준 경로를 한 TSG에 고정하면
#: 다른 TSG의 파일을 열거하지 못할 수 있으므로 별도 정적 검사 대상에 포함한다.
_DISCOVERY = frozenset({"iterdir", "glob", "rglob"})

#: 이름의 바인딩을 구분할 스코프. 서로 다른 함수의 같은 이름을 같은 변수로 해석하지 않는다.
_SCOPE_NODES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def _add_chain(node: ast.BinOp, seen: set) -> list[ast.AST]:
    """`a + b + c`의 피연산자를 모으고 처리한 연결 노드는 `seen`으로 중복 집계하지 않는다."""
    parts: list[ast.AST] = []
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            seen.add(cur)
            stack.extend([cur.left, cur.right])
        else:
            parts.append(cur)
    return parts


def _pinned_path(node: ast.AST, resolve=None) -> str | None:
    """고정 TSG 세그먼트가 포함된 경로면 해당 토큰을 반환하고, 없으면 None을 반환한다.

    같은 경로에 유효한 고정 WG 이름이 있으면 None을 반환해 이 검사에서 제외한다."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if "://" in node.value:
            return None
        if node.value in _TSG_TOKENS:
            return node.value
        segs = node.value.split("/")
        if len(segs) > 1 and not _wg_pinned(segs):
            return next((s for s in segs if s in _TSG_TOKENS), None)
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        _, segs = _div_chain(node)
        flat = _flat_consts(segs[1:], resolve)
        if _wg_pinned(flat):
            return None
        return next((s for s in flat if s in _TSG_TOKENS), None)
    return None


class _Flow:
    """함수 범위의 단일 대입 이름을 정적으로 해석한다.

    반복문 변수·매개변수·import 등 값을 확정하지 못한 이름은 미확정으로 남긴다."""

    def __init__(self, tree: ast.AST) -> None:
        self._table: dict[ast.AST, dict[str, list]] = {tree: {}}
        self._parent: dict[ast.AST, ast.AST | None] = {tree: None}
        self._owner: dict[ast.AST, ast.AST] = {tree: tree}
        self._build(tree)

    def _bind(self, scope: ast.AST, name: str, value) -> None:
        self._table.setdefault(scope, {}).setdefault(name, []).append(value)

    def _build(self, tree: ast.AST) -> None:
        # 이 스코프 수집 단계는 명시적 스택으로 순회해 Python 재귀 깊이에 의존하지 않는다.
        stack: list[tuple[ast.AST, ast.AST]] = [(tree, tree)]
        while stack:
            node, scope = stack.pop()
            self._owner[node] = scope
            inner = scope
            if isinstance(node, _SCOPE_NODES) and node is not tree:
                self._table.setdefault(node, {})
                self._parent[node] = scope
                inner = node
                spec = getattr(node, "args", None)
                if isinstance(spec, ast.arguments):
                    for a in [*spec.posonlyargs, *spec.args, *spec.kwonlyargs,
                              spec.vararg, spec.kwarg]:
                        if a is not None:
                            self._bind(node, a.arg, None)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self._bind(scope, node.name, None)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        self._bind(scope, t.id, node.value)
                    else:
                        for sub in ast.walk(t):
                            if isinstance(sub, ast.Name):
                                self._bind(scope, sub.id, None)
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) \
                    and isinstance(node.target, ast.Name):
                self._bind(scope, node.target.id, node.value)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                self._bind(scope, node.target.id, None)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                for sub in ast.walk(node.target):
                    if isinstance(sub, ast.Name):
                        self._bind(scope, sub.id, None)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    self._bind(scope, (al.asname or al.name).split(".")[0], None)
            elif isinstance(node, ast.withitem) and node.optional_vars is not None:
                for sub in ast.walk(node.optional_vars):
                    if isinstance(sub, ast.Name):
                        self._bind(scope, sub.id, None)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                self._bind(scope, node.name, None)
            for child in ast.iter_child_nodes(node):
                stack.append((child, inner))

    def _bound(self, node: ast.AST):
        """해당 스코프부터 상위 스코프 순서로 유일한 이름 바인딩의 AST 값을 찾고, 미확정이면 None을 반환한다."""
        if not isinstance(node, ast.Name):
            return None
        scope = self._owner.get(node)
        while scope is not None:
            bound = self._table.get(scope, {}).get(node.id)
            if bound is not None:
                return bound[0] if len(bound) == 1 else None
            scope = self._parent.get(scope)
        return None

    def const(self, node: ast.AST):
        """이름의 바인딩을 한 단계 조회해 상수 AST 노드일 때만 반환한다."""
        v = self._bound(node)
        return v if isinstance(v, ast.Constant) else None

    def pin(self, node: ast.AST) -> str | None:
        """직접 경로 표현식 또는 이름을 한 단계 해석한 값에서 고정 TSG 지정 여부를 확인한다."""
        direct = _pinned_path(node, self.const)
        if direct:
            return direct
        v = self._bound(node)
        return _pinned_path(v, self.const) if v is not None else None


def _flow_hits(tree: ast.AST) -> list[tuple[int, str]]:
    """별도 문장에 분산된 고정 TSG 지정과 변수 사용을 정적으로 대조한다.

    경로 합성·문자열 연결·f-string·디렉터리 조회·argparse 기본값 표현식을 검사한다."""
    flow = _Flow(tree)
    hits: list[tuple[int, str]] = []
    seen: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and node not in seen:
            if isinstance(node.op, ast.Div):
                nodes, segs = _div_chain(node)
                seen.update(nodes)
                root, tail = segs[0], segs[1:]
                # TSG 리터럴을 직접 포함하는 식은 _Visitor가 검사한다.
                # 여기서는 이름을 통해 TSG가 고정되는 경우만 확인해 중복 집계를 피한다.
                if any(s in _TSG_TOKENS for s in _flat_consts(tail)):
                    continue
                flat = _flat_consts(tail, flow.const)
                pin = flow.pin(root) or next((s for s in flat if s in _TSG_TOKENS), None)
                varies = any(not isinstance(s, ast.Constant) and flow.const(s) is None
                             for s in tail)
                if pin and varies and not _wg_pinned(flat):
                    where = root.id if isinstance(root, ast.Name) else "path"
                    hits.append((node.lineno, f'{where} / 변수 — 이름을 통해 TSG "{pin}"으로 고정'))
            elif isinstance(node.op, ast.Add):
                parts = _add_chain(node, seen)
                # 외부 URL의 경로는 상류 레이아웃이다. 한 식의 문자열 연결도
                # 상수 URL·이름을 거친 URL과 동일하게 검사 대상에서 제외한다.
                resolved = [flow.const(part) if isinstance(part, ast.Name) else part
                            for part in parts]
                if any(isinstance(part, ast.Constant) and isinstance(part.value, str)
                       and "://" in part.value for part in resolved):
                    continue
                consts: list[str] = []
                varying, pin = False, None
                for part in parts:
                    if isinstance(part, ast.Constant) and isinstance(part.value, str):
                        consts.extend(part.value.split("/"))
                        continue
                    bound = flow.pin(part) if isinstance(part, ast.Name) else None
                    if bound:
                        pin = pin or bound
                        consts.append(bound)
                    else:
                        varying = True
                pin = pin or next((c for c in consts if c in _TSG_TOKENS), None)
                if pin and varying and not _wg_pinned(consts):
                    hits.append((node.lineno, f'문자열 + 변수 — TSG "{pin}"으로 고정'))
        elif isinstance(node, ast.JoinedStr):
            consts, varying, pin = [], False, None
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    consts.extend(v.value.split("/"))
                elif isinstance(v, ast.FormattedValue):
                    bound = flow.pin(v.value) if isinstance(v.value, ast.Name) else None
                    if bound:
                        pin = pin or bound
                    else:
                        varying = True
            if pin and varying and not _wg_pinned(consts):
                hits.append((node.lineno, f'f-string — 치환식의 기준 경로가 TSG "{pin}"으로 고정'))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in _DISCOVERY:
                pin = flow.pin(node.func.value)
                if pin:
                    hits.append((node.lineno, f'.{attr}() — 기준 경로가 TSG "{pin}"으로 고정'))
            elif attr == "add_argument":
                for kw in node.keywords:
                    if kw.arg == "default":
                        pin = flow.pin(kw.value)
                        if pin:
                            hits.append((node.lineno,
                                         f'argparse default — 기본 입력 경로가 TSG "{pin}"으로 고정'))
    return sorted(set(hits))


def _declares_scope(tree: ast.AST) -> bool:
    """모듈 최상위에 COVERED_TSGS 할당 선언이 있는지 확인한다."""
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "COVERED_TSGS" for t in node.targets):
                return True
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "COVERED_TSGS":
            return True
    return False


def inspect(path: Path) -> tuple[list, list, list, list, bool] | None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeError):
        return None
    v = _Visitor(_docstring_lines(tree))
    v.visit(tree)
    return v.wg_iteration, v.tsg_literal, v.pinned, _flow_hits(tree), _declares_scope(tree)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true", help="위반 줄 번호까지 출력")
    args = ap.parse_args()

    ledger = ScanLedger("tsg_axis_adoption")
    violations: dict[str, tuple[list, list]] = {}
    #: 가변 경로의 TSG 고정으로 분류되지 않은 리터럴이다. 참고용으로 출력한다.
    unpinned: dict[str, list] = {}
    #: COVERED_TSGS 선언으로 문장 간 검사에서 제외한 항목을 별도로 보고한다.
    exempted: dict[str, list] = {}

    for scope in SCOPE:
        base = SCAN_ROOT / scope
        if not base.is_dir():
            ledger.absent(scope, "디렉터리가 없어 해당 검사 범위를 판정하지 못함")
            continue
        candidates = 0
        for py in sorted(base.rglob("*.py")):
            rel = py.relative_to(SCAN_ROOT).as_posix()
            if rel in DECLARERS:
                continue
            candidates += 1
            ledger.expect(rel)
            result = inspect(py)
            if result is None:
                ledger.absent(rel, "읽기·파싱 실패 — 구문으로 판정할 수 없다")
                continue
            ledger.scan(rel)
            wg_iter, tsg_lit, pinned, flow, declared = result
            if flow and declared:
                exempted[rel] = flow
                flow = []
            if pinned or flow:
                violations[rel] = (wg_iter, pinned + flow)
            elif wg_iter and tsg_lit:
                unpinned[rel] = tsg_lit
        if not candidates:
            ledger.absent(scope, "검사할 Python 파일 없음")

    incomplete = bool(ledger.absences) or not ledger.scanned
    print(ledger.report())
    print()
    if violations:
        print(f"🔴 TSG를 고정한 채 가변 경로를 합성하는 파일: {len(violations)}")
        print("   (다른 TSG의 파티션에서도 같은 고정 경로를 사용하게 되는지 확인하십시오)")
        for rel, (wg_iter, pins) in sorted(violations.items()):
            print(f"\n   {rel}")
            if args.verbose:
                for ln, what in wg_iter[:3]:
                    print(f"      L{ln} WG 순회: {what}")
                for ln, what in pins:
                    print(f"      L{ln} TSG 고정: {what}")
    elif incomplete:
        print("🔴 입력 관측이 완료되지 않아 판정을 보류합니다")
    else:
        print("✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음")

    if unpinned:
        print(f"\n🟡 WG 목록·TSG 리터럴이 있으나 가변 경로 고정으로 분류되지 않은 파일: {len(unpinned)}")
        print("   (참고 항목입니다. 이 분류만으로 동적 경로의 정확성을 보증하지는 않습니다)")
        for rel, lit in sorted(unpinned.items()):
            print(f"   {rel}")
            if args.verbose:
                for ln, what in lit[:3]:
                    print(f"      L{ln} {what}")

    if exempted:
        print(f"\n🔵 `COVERED_TSGS` 선언으로 면제된 파일: {len(exempted)}")
        print("   (선언의 존재만 확인합니다. 선언 값·사유와 실제 사용 범위는 별도로 대조하십시오)")
        for rel, flow in sorted(exempted.items()):
            print(f"   {rel}")
            if args.verbose:
                for ln, what in flow:
                    print(f"      L{ln} {what}")

    return 1 if (violations or incomplete) else 0


if __name__ == "__main__":
    sys.exit(main())
