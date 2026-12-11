#!/usr/bin/env python3
"""common 공용 모듈에 외부 호출부가 있는지 정적으로 검사한다.

허브 외부의 Python 파일에서 import와 정적으로 해석 가능한 동적 import·속성 참조를
수집한다. 시험 파일은 호출부 집계에서 제외한다. 모듈별 외부 호출부 부재는 blocking
대상이며, 개별 공개 심볼의 참조 수는 별도 census로 보고한다.

순회에서는 선언된 제외 경로와 git의 무시 대상 디렉터리를 제외한다. git 조회 실패는
진단과 함께 반환한다. 호출부 파싱 오류, 빈 허브, 허브 파싱 오류는 검사 결과에 표시한다.
이 검사는 AST와 유한한 문자열 후보를 분석하며 런타임의 모든 동적 참조를 추론하지 않는다."""

from __future__ import annotations

import argparse
import ast
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from axis import PROJECT_ROOT, ScanLedger  # noqa: E402

#: 테스트에서 검사 대상 루트를 임시 디렉토리로 바꿀 수 있게 한다.
#: 환경변수를 지정하지 않으면 저장소 루트를 사용한다.
_ROOT_OVERRIDE = os.environ.get("SPECTRA_HUB_CONSUMERS_ROOT")
SCAN_ROOT = Path(_ROOT_OVERRIDE).resolve() if _ROOT_OVERRIDE else PROJECT_ROOT

#: 여러 구성 요소가 함께 사용하는 모듈의 디렉터리.
HUB_DIR = Path("scripts") / "common" / "common"
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

#: 호출부 검색에서 제외할 디렉터리와 사유.
#: 제외 디렉터리에는 진입하지 않아 데이터·의존 패키지를 불필요하게 읽지 않는다.
EXCLUDED_TOPS = {
    ".venv": "남의 코드 — 우리 허브의 소비처가 아니다",
    ".git": "객체 저장소 — 소스가 아니다",
    "logs": "기록물 — 과거 시점의 사본은 오늘의 소비처가 아니다",
}


def public_symbols(tree: ast.Module) -> dict[str, int]:
    """모듈의 __all__ 선언 또는 공개 함수·클래스·할당 이름을 수집한다."""
    lineno: dict[str, int] = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            lineno[n.name] = n.lineno
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    lineno[t.id] = n.lineno
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            lineno[n.target.id] = n.lineno

    declared = _all_list(tree)
    if declared is not None:
        return {s: lineno.get(s, 0) for s in declared}
    return {s: ln for s, ln in lineno.items() if not s.startswith("_")}


def _all_list(tree: ast.Module) -> list[str] | None:
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets
        ) and isinstance(n.value, (ast.List, ast.Tuple)):
            return [e.value for e in n.value.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return None


def _string_args(node: ast.Call) -> list[str]:
    return [a.value for a in node.args
            if isinstance(a, ast.Constant) and isinstance(a.value, str)]


def _callee_name(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return ""


class _Consumer:
    """한 Python 파일의 공통 모듈 import와 공개 심볼 참조를 수집한다."""

    def __init__(self, tree: ast.Module, modules: set[str], own: str | None) -> None:
        self.imports: set[str] = set()          # 이 파일이 import 하는 허브 모듈
        self.symbols: dict[str, set[str]] = {}  # 모듈 -> 읽은 심볼 이름
        self._aliases: dict[str, str] = {}      # 지역 이름 -> 허브 모듈
        self._modules = modules
        self._own = own
        self._parents = {child: node for node in ast.walk(tree)
                         for child in ast.iter_child_nodes(node)}
        self._binding_cache: dict[ast.AST, dict] = {}
        self._unsafe_maps: set[str] = set()
        self._unsafe_importers: set[str] = set()
        self._rebound_globals: set[str] = set()
        self._deferred_annotations = any(
            isinstance(node, ast.ImportFrom) and node.module == "__future__"
            and any(alias.name == "annotations" for alias in node.names)
            for node in tree.body)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                self._rebound_globals.update(node.names)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                parent = self._parents.get(node)
                # A mapping may be read by a lookup or a membership guard. Other
                # uses can expose an alias or a mutator, so its values are unknown.
                lookup = (isinstance(parent, ast.Subscript) and parent.value is node
                          and isinstance(parent.ctx, ast.Load))
                guard = (isinstance(parent, ast.Compare)
                         and all(isinstance(op, (ast.In, ast.NotIn)) for op in parent.ops)
                         and node in parent.comparators)
                if not (lookup or guard):
                    self._unsafe_maps.add(node.id)
                # Follow only a direct module function call. An attribute passed
                # onward (including __dict__ or a function's __code__) can expose
                # the importer to mutation through a deeper receiver or alias.
                caller = self._parents.get(parent)
                attribute_read = (isinstance(parent, ast.Attribute)
                                  and isinstance(parent.ctx, ast.Load)
                                  and isinstance(caller, ast.Call) and caller.func is parent)
                if (isinstance(parent, ast.Attribute) and parent.attr == "util"
                        and isinstance(caller, ast.Attribute)
                        and caller.attr == "spec_from_file_location"):
                    factory_call = self._parents.get(caller)
                    attribute_read = (isinstance(factory_call, ast.Call)
                                      and factory_call.func is caller)
                direct_call = isinstance(parent, ast.Call) and parent.func is node
                if not (attribute_read or direct_call):
                    self._unsafe_importers.add(node.id)
        self._walk(tree)

    def _bindings(self, scope: ast.AST) -> dict:
        """Single lexical bindings; repeated writes and unsupported stores stay unknown."""
        if scope in self._binding_cache:
            return self._binding_cache[scope]
        writes: dict[str, int] = {}
        values: dict[str, tuple[ast.AST | None, str]] = {}
        wildcard_import = False

        def write(name, value=None, kind="unknown"):
            writes[name] = writes.get(name, 0) + 1
            values[name] = (value, kind)

        if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = scope.args
            for arg in args.posonlyargs + args.args + args.kwonlyargs:
                write(arg.arg, kind="argument")
            for arg in (args.vararg, args.kwarg):
                if arg:
                    write(arg.arg, kind="argument")

        def visit(node):
            nonlocal wildcard_import
            if node is not scope and isinstance(
                    node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                if not isinstance(node, ast.Lambda):
                    write(node.name)
                return
            if node is not scope and isinstance(node, _COMPREHENSIONS):
                # Iteration targets belong to the comprehension. Assignment
                # expressions bind in the containing scope, across nested
                # comprehensions but never across a function definition.
                def named_expressions(part):
                    if isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef,
                                         ast.ClassDef, ast.Lambda)):
                        return
                    if isinstance(part, ast.NamedExpr):
                        visit(part.target)
                    for child in ast.iter_child_nodes(part):
                        named_expressions(child)
                named_expressions(node)
                return
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                parent = self._parents.get(node)
                if isinstance(parent, ast.Assign) and len(parent.targets) == 1 \
                        and parent.targets[0] is node and self._parents.get(parent) is scope:
                    write(node.id, parent.value, "value")
                elif isinstance(parent, ast.AnnAssign) and parent.target is node \
                        and self._parents.get(parent) is scope:
                    write(node.id, parent.value, "value")
                else:
                    write(node.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    if alias.name == "*":
                        wildcard_import = True
                    name = alias.asname or (alias.name.split(".")[0]
                                            if isinstance(node, ast.Import) else alias.name)
                    kind = "unknown"
                    if isinstance(node, ast.Import) and alias.name in ("importlib", "importlib.util"):
                        kind = "importlib.util" if alias.name == "importlib.util" and alias.asname else "importlib"
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 \
                            and node.module == "importlib" \
                            and alias.name == "import_module":
                        kind = "import_module"
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        if node.module == "importlib" and alias.name == "util":
                            kind = "importlib.util"
                        elif node.module == "importlib.util" and alias.name == "spec_from_file_location":
                            kind = "spec_from_file_location"
                    write(name, node, kind=kind)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                write(node.name)
            elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
                write(node.name)
            elif isinstance(node, ast.MatchMapping) and node.rest:
                write(node.rest)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                for name in node.names:
                    write(name)
            for child in ast.iter_child_nodes(node):
                visit(child)

        if isinstance(scope, _COMPREHENSIONS):
            for i, generator in enumerate(scope.generators):
                visit(generator.target)
                if i:
                    visit(generator.iter)
                for condition in generator.ifs:
                    visit(condition)
            for field in ("elt", "key", "value"):
                value = getattr(scope, field, None)
                if value is not None:
                    visit(value)
        else:
            visit(scope)
        result = {name: values[name] if count == 1 else (None, "unknown")
                  for name, count in writes.items()}
        if wildcard_import:
            result["*"] = (None, "unknown")
        self._binding_cache[scope] = result
        return result

    def _binding(self, name: str, at: ast.AST):
        """Resolve a lexical name without executing source or crossing a shadow."""
        node = at
        inside_function = False
        child = None
        ancestors = set()
        while node is not None:
            ancestors.add(node)
            function = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            comprehension = isinstance(node, _COMPREHENSIONS)
            applies = True
            if function or isinstance(node, ast.ClassDef):
                applies = (child is node.body if isinstance(node, ast.Lambda)
                           else child in node.body)
            elif comprehension:
                applies = node.generators[0].iter not in ancestors
            if applies and (isinstance(node, (ast.Module, ast.ClassDef)) or function or comprehension):
                # A method does not capture its class body's ordinary variables.
                if not (isinstance(node, ast.ClassDef) and inside_function):
                    bindings = self._bindings(node)
                    if "*" in bindings:
                        return None, "unknown"
                    if name in bindings:
                        value, kind = bindings[name]
                        if name in self._rebound_globals:
                            return None, "unknown"
                        # Forward local assignments cannot supply an earlier call.
                        if value is not None and value.lineno > at.lineno:
                            # Class bodies use LOAD_NAME and can fall back to
                            # the enclosing scope before their own assignment.
                            if not isinstance(node, ast.ClassDef):
                                return None, "unknown"
                        else:
                            return value, kind
                inside_function = inside_function or function or comprehension
            child = node
            node = self._parents.get(node)
        return None, "unbound"

    def _deferred_annotation(self, node: ast.AST) -> bool:
        if not self._deferred_annotations:
            return False
        child = node
        parent = self._parents.get(child)
        while parent is not None:
            if ((isinstance(parent, (ast.arg, ast.AnnAssign)) and parent.annotation is child)
                    or (isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and parent.returns is child)):
                return True
            child, parent = parent, self._parents.get(parent)
        return False

    def _is_module_import(self, call: ast.Call) -> bool:
        """An importlib binding or the unshadowed builtin, rather than a namesake."""
        func = call.func
        if isinstance(func, ast.Attribute) and func.attr == "import_module" \
                and isinstance(func.value, ast.Name):
            name = func.value.id
            return name not in self._unsafe_importers \
                and self._binding(name, call)[1] == "importlib"
        if isinstance(func, ast.Name):
            kind = self._binding(func.id, call)[1]
            return func.id not in self._unsafe_importers and (
                kind == "import_module" or (func.id == "__import__" and kind == "unbound"))
        return False

    def _is_spec_factory(self, call: ast.Call) -> bool:
        func = call.func
        if isinstance(func, ast.Name):
            return (func.id not in self._unsafe_importers
                    and self._binding(func.id, call)[1] == "spec_from_file_location")
        if not isinstance(func, ast.Attribute) or func.attr != "spec_from_file_location":
            return False
        receiver = func.value
        if isinstance(receiver, ast.Name):
            return (receiver.id not in self._unsafe_importers
                    and self._binding(receiver.id, call)[1] == "importlib.util")
        if (isinstance(receiver, ast.Attribute) and receiver.attr == "util"
                and isinstance(receiver.value, ast.Name)):
            name = receiver.value.id
            return (name not in self._unsafe_importers
                    and self._binding(name, call)[1] == "importlib")
        return False

    def _static_strings(self, node: ast.AST, at: ast.AST, seen=frozenset()):
        """The source's finite string candidates for the actual module argument."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return {node.value}
        if isinstance(node, ast.Name) and node.id not in seen:
            value, _ = self._binding(node.id, at)
            if value is not None:
                return self._static_strings(value, value, seen | {node.id})
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left = self._static_strings(node.left, at, seen)
            right = self._static_strings(node.right, at, seen)
            if left is not None and right is not None:
                # Two varying lookups can share a selector. Without correlating
                # those paths, their Cartesian product would invent import names.
                if len(left) > 1 and len(right) > 1:
                    return None
                return {a + b for a in left for b in right}
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            name = node.value.id
            mapping, _ = self._binding(name, at)
            if name in self._unsafe_maps or not isinstance(mapping, ast.Dict):
                return None
            pairs = {}
            for key, value in zip(mapping.keys, mapping.values):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)
                        and isinstance(value, ast.Constant) and isinstance(value.value, str)):
                    return None
                if key.value in pairs:
                    return None
                pairs[key.value] = value.value
            if not pairs:
                return None
            keys = self._static_strings(node.slice, at, seen)
            if keys is None and isinstance(node.slice, ast.Name):
                _, kind = self._binding(node.slice.id, at)
                if kind == "argument":
                    return set(pairs.values())
            if keys and keys <= pairs.keys():
                return {pairs[key] for key in keys}
        return None

    def _read(self, mod: str, sym: str) -> None:
        self.symbols.setdefault(mod, set()).add(sym)

    def _walk(self, tree: ast.Module) -> None:
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    base = a.name.split(".")[-1]
                    if base in self._modules:
                        self._note_import(base)
                        self._aliases[a.asname or base] = base
            elif isinstance(n, ast.ImportFrom):
                base = (n.module or "").split(".")[-1]
                if base in self._modules:
                    self._note_import(base)
                    for a in n.names:
                        self._read(base, a.name)
                else:
                    # 패키지에서 모듈 자체를 가져오는 `from common import credentials`도
                    # 수집한다. 모듈 별명을 등록해야 뒤의
                    # `credentials.neo4j_auth()` 속성 참조를 연결할 수 있다.
                    for a in n.names:
                        if a.name in self._modules:
                            self._note_import(a.name)
                            self._aliases[a.asname or a.name] = a.name
            elif isinstance(n, ast.Call):
                if not self._deferred_annotation(n):
                    self._walk_call(n)

        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) \
               and n.value.id in self._aliases:
                self._read(self._aliases[n.value.id], n.attr)
            # 공통 모듈 내부의 참조도 집계하여, 내부에서 사용하는 심볼을
            # 참조가 전혀 없는 심볼과 구분한다.
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and self._own:
                self._read(self._own, n.id)

    def _note_import(self, mod: str) -> None:
        if mod != self._own:
            self.imports.add(mod)

    def _walk_call(self, n: ast.Call) -> None:
        callee = _callee_name(n)
        if self._is_module_import(n):
            argument = n.args[0] if n.args else next(
                (kw.value for kw in n.keywords if kw.arg == "name"), None)
            values = self._static_strings(argument, n) if argument is not None else None
            for s in values or ():
                base = s.split(".")[-1]
                if base in self._modules:
                    self._note_import(base)
        elif callee in ("getattr", "hasattr") and n.args:
            target = n.args[0]
            if isinstance(target, ast.Name) and target.id in self._aliases:
                for s in _string_args(n)[:1]:
                    self._read(self._aliases[target.id], s)
        elif self._is_spec_factory(n):
            location = n.args[1] if len(n.args) > 1 else next(
                (kw.value for kw in n.keywords if kw.arg == "location"), None)
            for s in self._static_strings(location, n) or ():
                base = s.split("/")[-1].removesuffix(".py")
                if base in self._modules:
                    self._note_import(base)


def is_test_file(path: Path) -> bool:
    """운영 호출부 집계에서 제외할 테스트 파일인지 반환한다."""
    return path.stem.startswith("test_") or path.stem.endswith("_test")


def ignored_dirs(root: Path) -> tuple[set[str], str]:
    """git 무시 규칙에 해당하는 미추적 디렉터리 집합과 조회 진단을 반환한다.

    git ls-files의 -o -i --exclude-standard 결과를 사용한다. 조회가 실패하면
    빈 집합과 오류 설명을 반환한다. .git 제외는 EXCLUDED_TOPS가 별도로 선언한다."""
    cmd = ["git", "ls-files", "-z", "-o", "-i", "--exclude-standard",
           "--directory", "--no-empty-directory"]
    try:
        out = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                             timeout=60, check=True).stdout
    except (OSError, UnicodeError, subprocess.SubprocessError) as e:
        return set(), f"git 에게 무시 목록을 묻지 못했다({type(e).__name__}) — 전부 걷는다"
    return {name.rstrip("/") for name in out.split("\0") if name.endswith("/")}, ""


def walk_surface(root: Path) -> tuple[dict[str, str], str]:
    """선언된 제외 경로와 git 무시 디렉터리를 합쳐 (상대경로별 사유, 조회 진단)을 반환한다."""
    surface = dict(EXCLUDED_TOPS)
    derived, note = ignored_dirs(root)
    for rel in derived:
        surface.setdefault(rel, "저장소가 무시하는 자리 — 산출·데이터이지 소스가 아니다")
    return surface, note


def candidate_files(root: Path, surface: dict[str, str] | None = None):
    """제외 디렉터리에 진입하지 않고 (호출부 후보 파일, 상대경로)를 생성한다."""
    if surface is None:
        surface, _ = walk_surface(root)
    def walk_error(error: OSError) -> None:
        raise error
    for dirpath, dirnames, filenames in os.walk(root, onerror=walk_error):
        base = os.path.relpath(dirpath, root)
        base = "" if base == "." else base.replace(os.sep, "/")
        dirnames[:] = sorted(d for d in dirnames
                             if (f"{base}/{d}" if base else d) not in surface)
        for name in sorted(filenames):
            if name.endswith(".py"):
                yield Path(dirpath) / name, (f"{base}/{name}" if base else name)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true", help="소비처 파일 이름까지 출력")
    args = ap.parse_args()
    try:
        return _run(args)
    except (OSError, UnicodeError) as error:
        print(f"🔴 허브 소비처 입력 오류: {error}")
        return 1


def _run(args: argparse.Namespace) -> int:

    hub = SCAN_ROOT / HUB_DIR
    ledger = ScanLedger("common_hub_consumers")

    if not hub.is_dir():
        ledger.absent(HUB_DIR.as_posix(), "허브 디렉토리 없음 — 이 표면은 판정되지 않았다")
        print(ledger.report())
        return 1

    hub_files: dict[str, Path] = {}
    for p in sorted(hub.glob("*.py")):
        if p.stem == "__init__":
            continue
        if p.stem.startswith("test_"):
            continue    # 테스트 모듈은 공통 운영 모듈 집계에서 제외한다
        hub_files[p.stem] = p

    if not hub_files:
        ledger.absent(HUB_DIR.as_posix(), "허브 모듈 없음 — 이 표면은 판정되지 않았다")
        print(ledger.report())
        return 1

    symbols: dict[str, dict[str, int]] = {}
    for mod, p in hub_files.items():
        ledger.expect(mod)
        try:
            symbols[mod] = public_symbols(ast.parse(p.read_text(encoding="utf-8")))
        except (SyntaxError, UnicodeDecodeError) as e:
            ledger.absent(mod, f"허브 파싱 실패 — 선언을 읽을 수 없다 ({type(e).__name__})")

    if ledger.absences:
        print(ledger.report())
        return 1

    importers: dict[str, set[str]] = {m: set() for m in symbols}
    readers: dict[str, dict[str, set[str]]] = {m: {} for m in symbols}
    scanned = 0
    unparsed: list[str] = []

    surface, surface_note = walk_surface(SCAN_ROOT)
    derived_only = sorted(k for k in surface if k not in EXCLUDED_TOPS)

    skipped_tests = 0
    for path, rel in candidate_files(SCAN_ROOT, surface):
        if is_test_file(path):
            skipped_tests += 1
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            unparsed.append(rel)
            continue
        scanned += 1
        own = path.stem if path.parent == hub else None
        c = _Consumer(tree, set(symbols), own if own in symbols else None)
        for m in c.imports:
            if m in importers:
                importers[m].add(rel)
        for m, names in c.symbols.items():
            if m not in readers:
                continue
            for s in names:
                readers[m].setdefault(s, set()).add(rel)

    for mod in symbols:
        ledger.scan(mod)

    print(ledger.report())
    print(f"\n소비처 후보 {scanned} 파일 훑음"
          + (f" · 파싱 실패 {len(unparsed)}" if unparsed else "")
          + f" · 시험이라 뺀 파일 {skipped_tests}"
          + f" · 걷지 않은 자리 — 선언 {len(EXCLUDED_TOPS)}"
          + f"({', '.join(sorted(EXCLUDED_TOPS))})"
          + f" · 저장소가 무시 {len(derived_only)}")
    if surface_note:
        print(f"   🟡 {surface_note}")
    for rel in unparsed[:10]:
        print(f"   판정 못 함: {rel} — 이 파일의 import 는 보이지 않는다")

    dead_modules = [m for m in sorted(symbols) if not importers[m]]
    dead_symbols = {m: sorted(s for s in symbols[m] if s not in readers[m])
                    for m in sorted(symbols)}

    print()
    for m in sorted(symbols):
        n_dead = len(dead_symbols[m])
        mark = "🔴" if not importers[m] else "  "
        print(f" {mark} {m}: 공개 심볼 {len(symbols[m])} · 이 모듈을 읽는 파일 "
              f"{len(importers[m])} · 아무도 안 읽는 심볼 {n_dead}")
        if args.verbose and importers[m]:
            for rel in sorted(importers[m])[:5]:
                print(f"        소비처 {rel}")

    if dead_modules:
        print(f"\n🔴 소비처가 하나도 없는 허브 모듈: {len(dead_modules)}")
        print("   (존재 자체가 '여기서 읽는다' 는 주장인데 읽는 코드가 없다)")
        for m in dead_modules:
            print(f"   scripts/common/common/{m}.py")
    else:
        print("\n✅ 소비처 없는 허브 모듈 없음")

    census = {m: v for m, v in dead_symbols.items() if v}
    if census:
        total = sum(len(v) for v in census.values())
        print(f"\n🟡 어디에서도 읽히지 않는 공개 심볼: {total}")
        print("   (막지 않는다 — 소비처가 나중에 붙는 API 가 있다. 다만 이름은 적는다)")
        for m, names in census.items():
            for s in names:
                print(f"   {m}.{s}  (L{symbols[m][s]})")

    return 1 if (dead_modules or ledger.vacuous) else 0


if __name__ == "__main__":
    sys.exit(main())
