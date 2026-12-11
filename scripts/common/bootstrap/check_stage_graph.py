#!/usr/bin/env python3
"""check_stage_graph.py — stages.yaml 이 clone 한 저장소에서 그대로 돌 수 있는지 검사한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 2.
Cycle: 배포 소스 구성과 실행 의존성 검증.

이 컴퓨터에서 돈다는 것과 clone 에서 돈다는 것은 다르다. 이 컴퓨터에는 git 이
추적하지 않는 스크립트와 손으로 만든 입력이 있고, clone 에는 그것이 없다. 그래서
"스크립트가 있는가"만 보지 않고 아래를 모두 본다.

  1. 선언 형식   — id 중복 · kind · network · wgs 이름 · run/shell 중 하나
  2. 실재        — 펼친 (단계, WG) 마다 스크립트가 디스크에 있는가
  3. 추적        — 그 스크립트를 git 이 추적하는가
  4. import 닫힘 — 스크립트가 import 하거나 이름으로 부르는(.py 문자열) 저장소 안 파일이
                   모두 추적되는가. 스크립트만 추적되고 부품이 빠지면 clone 에서 멈춘다
  5. 인자        — 넘기는 옵션이 스크립트에 선언되어 있는가 · 필수 인자가 다 채워지는가
  6. 초기 입력   — seeds 의 추적되는 사본(seeds/)이 있는가 · clone 에 들어가는가(추적되는가) ·
                   이 컴퓨터에 초기 입력이 있으면 사본과 같은가. 초기 입력 자체는 data/ 아래라 git 밖이고,
                   prepare_scope.py 가 사본에서 제자리에 놓는다. prepare_scope.py 가 범위로 줄여
                   놓은 초기 입력은 사본과 다른 것이 정상이라 비교하지 않는다
  7. 빠짐없음    — 빌드 트리의 실행 스크립트(.sh · `__main__` 가드가 있는 .py · 아무도 import
                   하지 않는데 맨 위에서 바로 도는 .py)가 stages 나 excluded 중 한 곳에 있는가 ·
                   excluded 항목이 실제 파일을 가리키는가
  8. 미결        — open 이 남아 있는가(남아 있으면 그래프는 초안이다)
  9. HEAD 밖     — 3 · 4 · 6 에서 색인에는 있지만 HEAD 커밋에 없는 파일. clone 이 받는 것은
                   커밋뿐이라 이것도 지금 clone 에는 없다
 10. 외부 패키지 — 스크립트와 그 import 닫힘이 import 문으로 적은 저장소 밖 패키지가 모두
                   requirements.txt 에 있는가. 없으면 그 목록대로 설치한 환경에서, 모듈 맨 위
                   import 는 그 파일을 불러올 때, 함수 안 import 는 그 함수를 부를 때 멈춘다
                   (메시지에 함수 안에서만 쓰는지 적는다). 이 컴퓨터에 설치되지 않은 패키지도
                   이름으로 대조한다. import 문으로 적지 않는 패키지(다른 패키지가 쓰는 간접 의존,
                   문자열로 여는 모듈)는 보지 않는다. 설치된 판본이 맞는지는 doctor.py 가 본다
 11. 접속 대상   — WG별 Neo4j 접속 주소와 공용 Qdrant 주소가 등록 설정을 따르는지
                   정적으로 검사한다. 동적으로 구성되는 모든 접속의 실행 검증은 별도로 한다

문제가 하나라도 있으면 exit 1.

사용법:
  python3 scripts/common/bootstrap/check_stage_graph.py [--all] [--json OUT]

LLM 호출: 0건 (선언 · 디스크 · git 대조 only).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_graph as sg  # noqa: E402
from prepare_internal_release import system_python_bridge  # noqa: E402
from install_python_packages import exact_pins  # noqa: E402
from check_service_endpoints import inspect_repository as inspect_service_endpoints  # noqa: E402

ROOT = sg.PROJECT_ROOT
SCRIPTS = ROOT / "scripts"

# 빠짐없음 검사의 모집단 — 처음부터 짓는 실행이 고를 수 있는 스크립트가 사는 트리.
COVERAGE_ROOTS = [
    *(sg.axis.tree_path("scripts", wg=wg) for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5", "TSG_RAN")),
    sg.axis.tree_path("scripts", tsg="RAN", wg="common", phase=0),
    sg.axis.tree_path("scripts", tsg="RAN", track="email"),
    sg.axis.tree_path("scripts", tsg="RAN", track="domain-vocab"),
    sg.axis.tree_path("scripts", tsg="RAN", wg="common", phase=7),
]

MAIN_RE = re.compile(r"""if\s+__name__\s*==\s*['"]__main__['"]""")

REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"
# import 이름과 배포 이름이 다른 패키지. 설치되어 있으면 배포 메타데이터가 먼저 답하고,
# 이 표는 설치되지 않은 컴퓨터에서 쓴다.
IMPORT_TO_DIST = {
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "docx": "python-docx",
    "dotenv": "python-dotenv",
    "libarchive": "libarchive-c",
    "pptx": "python-pptx",
    "sklearn": "scikit-learn",
    "yaml": "pyyaml",
}


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def git_files(*cmd: str) -> set[str]:
    out = subprocess.run(["git", "-C", str(ROOT), *cmd, "-z", "--", "scripts", "data"],
                         capture_output=True, check=True).stdout
    return {s.decode("utf-8") for s in out.split(b"\0") if s}


def git_tracked() -> tuple[set[str], set[str]]:
    """(색인에 있는 파일, HEAD 커밋에 있는 파일).

    clone 이 받는 것은 커밋뿐이다. 색인에만 있는 파일(add 했지만 커밋 전)은 다음 커밋에
    들어갈 예정이라는 뜻이지 지금 clone 에 있다는 뜻이 아니다. 두 층을 나눠 센다.
    """
    index = git_files("ls-files")
    head = git_files("ls-tree", "-r", "--name-only", "HEAD")
    return index, head


def manifest_document(path: Path) -> dict:
    """손상된 최상위 입력은 파일 검사에 앞서 같은 manifest 오류로 알린다."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("source manifest는 JSON 객체여야 합니다")
    return document


def manifest_files(path: Path, root: Path = ROOT) -> set[str]:
    """로컬 소스 후보의 membership과 실제 바이트를 검사한다. Git 공개 검증과 구분한다."""
    document = manifest_document(path)
    for name in ("files", "generated_files"):
        if not isinstance(document.get(name, []), list):
            raise ValueError(f"source manifest의 {name} 목록 형식이 유효하지 않습니다")
    rows = document.get("files", []) + document.get("generated_files", [])
    if not rows:
        raise ValueError("source manifest의 파일 목록이 비어 있습니다")
    included: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise ValueError("source manifest의 파일 항목·경로 형식이 유효하지 않습니다")
        relative = row.get("path", "")
        relpath = Path(relative)
        if (not relative or relpath.is_absolute() or ".." in relpath.parts
                or relpath.as_posix() != relative or relative in included):
            raise ValueError(f"source manifest의 중복 또는 유효하지 않은 경로: {relative!r}")
        target = root / relpath
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()) or not target.is_file():
            raise ValueError(f"source manifest 파일이 없거나 저장소 밖입니다: {relative}")
        expected = row.get("sha256")
        if not isinstance(expected, str) or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"source manifest 해시 불일치: {relative}")
        included.add(relative)
    return included


def manifest_exclusions(path: Path) -> dict[str, str]:
    """선별 도구가 기록한 파일·디렉토리 생략 사유를 읽는다. 실행 단계 면제에는 쓰지 않는다."""
    document = manifest_document(path)
    rows = document.get("excluded", [])
    if not isinstance(rows, list):
        raise ValueError("source manifest의 excluded 목록 형식이 유효하지 않습니다")
    exclusions = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("source manifest의 excluded 항목 형식이 유효하지 않습니다")
        relative, reason = row.get("path"), row.get("reason")
        if not isinstance(relative, str) or not isinstance(reason, str) or not reason:
            raise ValueError("source manifest의 excluded 경로·사유가 유효하지 않습니다")
        p = Path(relative)
        if not relative or p.is_absolute() or ".." in p.parts or p.as_posix() + ("/" if relative.endswith("/") else "") != relative:
            raise ValueError("source manifest의 excluded 경로가 유효하지 않습니다")
        exclusions[relative] = reason
    return exclusions


def documented_omission(relative: str, exclusions: dict[str, str]) -> str | None:
    """동일 파일이나 정확한 디렉토리 경계의 prefix만 생략 근거로 인정한다."""
    if relative in exclusions:
        return f"{relative} ({exclusions[relative]})"
    matches = [p for p in exclusions if p.endswith("/") and relative.startswith(p)]
    if matches:
        p = max(matches, key=len)
        return f"{p} ({exclusions[p]})"
    return None


# ── import 닫힘 ───────────────────────────────────────────────────────────

_MODULE_INDEX: dict[str, list[Path]] | None = None
_PACKAGE_DIRS: dict[str, set[Path]] = {}


def source_files(root: Path, suffixes: tuple[str, ...] = (".py",)):
    """가상환경·바이트코드 디렉터리에 진입하지 않고 실행 소스만 열거한다."""
    for directory, directories, filenames in os.walk(root):
        directories[:] = [name for name in directories
                          if name != "__pycache__" and name != ".venv"
                          and not name.startswith(".venv-")]
        for name in filenames:
            if Path(name).suffix in suffixes:
                yield Path(directory) / name


def module_index() -> dict[str, list[Path]]:
    """저장소 scripts/ 아래 모듈 이름 → 파일 목록. 숫자로 시작하는 이름도 넣는다."""
    global _MODULE_INDEX
    if _MODULE_INDEX is None:
        idx: dict[str, list[Path]] = defaultdict(list)
        _PACKAGE_DIRS.clear()
        for p in source_files(SCRIPTS):
            idx[p.stem].append(p)
            if p.name == "__init__.py":
                idx[p.parent.name].append(p)
            # PEP 420 namespace packages have source modules but no __init__.py.
            # Index their actual source directories as well as regular packages.
            for parent in p.parents:
                if parent == SCRIPTS:
                    break
                if parent.name.isidentifier():
                    _PACKAGE_DIRS.setdefault(parent.name, set()).add(parent)
        _MODULE_INDEX = idx
    return _MODULE_INDEX


def is_external(name: str) -> bool:
    if name in sys.stdlib_module_names:
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    if spec is None:
        return False
    origin = spec.origin or ""
    return origin in ("built-in", "frozen") or "-packages" in origin


def local_deps(path: Path) -> tuple[list[Path], list[str]]:
    """스크립트가 기대는 저장소 안 파일들과, 위치를 하나로 못 정한 이름들."""
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
    except (OSError, SyntaxError):
        return [], []
    names: set[str] = set()          # 점으로 이은 모듈 이름 그대로
    py_literals: set[str] = set()
    relative_deps: list[Path] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            names.add(n.module)
            # `from pkg import mod` 의 mod 가 하위 모듈일 수 있다
            names.update(f"{n.module}.{a.name}" for a in n.names if a.name != "*")
        elif isinstance(n, ast.ImportFrom) and n.level:
            base = path.parent
            for _ in range(n.level - 1):
                base = base.parent
            if not base.is_relative_to(SCRIPTS):
                continue
            init = base / "__init__.py"
            if init.is_file():
                relative_deps.append(init)
            package = True
            for part in n.module.split(".") if n.module else []:
                item = base / part
                init = item / "__init__.py"
                module = item.with_suffix(".py")
                if init.is_file():
                    relative_deps.append(init)
                    base = item
                elif module.is_file():
                    relative_deps.append(module)
                    package = False
                    break
                else:
                    package = False
                    break
            if not package:
                continue
            for alias in n.names:
                if alias.name == "*":
                    continue
                item = base / alias.name
                for cand in (item / "__init__.py", item.with_suffix(".py")):
                    if cand.is_file():
                        relative_deps.append(cand)
                        break
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.endswith(".py") \
                and "\n" not in n.value and len(n.value) < 200:
            py_literals.add(n.value)
    deps: list[Path] = relative_deps
    ambiguous: list[str] = []
    idx = module_index()
    for dotted in sorted(names):
        if system_python_bridge(path, dotted, ROOT):
            continue
        if is_external(dotted.split(".")[0]):
            continue
        parts = dotted.split(".")
        cands = [c for c in idx.get(parts[-1], []) if _suffix_matches(c, parts)]
        if not cands:
            continue
        hit = _nearest(path, parts, cands)
        if hit:
            deps.append(hit)
        else:
            ambiguous.append(dotted)
    for lit in sorted(py_literals):
        base = Path(lit).name
        for cand in (path.parent / lit, ROOT / lit):
            if cand.is_file():
                deps.append(cand)
                break
        else:
            cands = idx.get(Path(base).stem, [])
            hit = _nearest(path, [Path(base).stem], cands) if cands else None
            if hit:
                deps.append(hit)
    return deps, ambiguous


def _suffix_matches(c: Path, parts: list[str]) -> bool:
    tail = c.parent.parts if c.name == "__init__.py" else (*c.parent.parts, c.stem)
    return list(tail[-len(parts):]) == parts


def _import_roots(path: Path) -> list[Path]:
    return [path.parent, *[d for d in path.parent.parents if SCRIPTS in (d, *d.parents)],
            SCRIPTS / "common", SCRIPTS / "common" / "common"]


def local_package(path: Path, name: str) -> bool:
    """로컬 소스가 있는 package를 기존 모듈과 같은 탐색 경계에서 판정한다."""
    module_index()
    candidates = _PACKAGE_DIRS.get(name, set())
    return any(root / name in candidates for root in _import_roots(path)) or len(candidates) == 1


def _nearest(path: Path, parts: list[str], cands: list[Path]) -> Path | None:
    """sys.path 에 흔히 올리는 자리 순서로 고른다: 스크립트 폴더와 그 위 폴더들 →
    scripts/common · scripts/common/common → 후보가 하나뿐이면 그것."""
    rel_parts = Path(*parts)
    for d in _import_roots(path):
        for c in (d / rel_parts.with_suffix(".py"), d / rel_parts / "__init__.py"):
            if c in cands:
                return c
    return cands[0] if len(cands) == 1 else None


def closure(path: Path, dependency_cache: dict | None = None) -> tuple[set[Path], set[str]]:
    """한 검사 실행 안에서 파일별 의존 해석을 재사용하며 순환 참조도 끝낸다."""
    dependency_cache = {} if dependency_cache is None else dependency_cache
    seen: set[Path] = set()
    amb: set[str] = set()
    todo = [path]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        if p not in dependency_cache:
            dependency_cache[p] = local_deps(p)
        deps, a = dependency_cache[p]
        amb.update(f"{rel(p)}:{x}" for x in a)
        todo.extend(d for d in deps if d not in seen)
    seen.discard(path)
    return seen, amb


# ── 외부 패키지 ───────────────────────────────────────────────────────────

def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def pinned_dists() -> set[str]:
    """requirements.txt 의 배포 이름(doctor.py 가 읽는 형식: `이름==판본`, `#` 뒤는 주석)."""
    return set(exact_pins(REQUIREMENTS))


_PKG_DISTS: dict[str, list[str]] | None = None


def dists_of(top: str) -> set[str]:
    global _PKG_DISTS
    if _PKG_DISTS is None:
        from importlib import metadata
        _PKG_DISTS = metadata.packages_distributions()
    found = {_norm(d) for d in _PKG_DISTS.get(top, [])}
    return found or {_norm(IMPORT_TO_DIST.get(top, top))}


def _known_external(top: str) -> bool:
    """설치 메타데이터 · 별칭 표 · requirements.txt 가 외부 패키지로 아는 이름인가."""
    dists_of(top)
    return top in _PKG_DISTS or top in IMPORT_TO_DIST or _norm(top) in pinned_dists()


def third_party_imports(path: Path) -> dict[str, bool]:
    """표준 라이브러리도 저장소 안 모듈도 아닌 최상위 import 이름 → 모듈을 읽을 때 import 되는가.

    False 는 함수 안에서만 import 한다는 뜻이다. 그 패키지는 그 함수를 부르는 경로에서만 필요하다.
    저장소 scripts/ 에 같은 이름의 모듈이 있어도 외부 패키지로 알려진 이름이면 빼지 않는다
    (어느 쪽이 import 될지는 sys.path 에 달려 있어 정적으로 가를 수 없으므로 선언을 요구하는 쪽으로 둔다).
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return {}
    tops: dict[str, bool] = {}

    def visit(node: ast.AST, in_func: bool) -> None:
        for n in ast.iter_child_nodes(node):
            names: list[str] = []
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                names = [n.module]
            for name in names:
                if system_python_bridge(path, name, ROOT):
                    continue
                t = name.split(".")[0]
                tops[t] = tops.get(t, False) or not in_func
            visit(n, in_func or isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)))

    visit(tree, False)
    idx = module_index()
    return {t: at_load for t, at_load in tops.items()
            if t not in sys.stdlib_module_names and t != "__future__"
            and ((t not in idx and not local_package(path, t)) or _known_external(t))}


# ── 인자 ─────────────────────────────────────────────────────────────────

def argparse_spec(path: Path) -> dict | None:
    """선언된 옵션 · 필수 옵션 · 필수 위치 인자. argparse 를 쓰지 않으면 None."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return None
    opts: set[str] = set()
    aliases: dict[str, str] = {}
    required: set[str] = set()
    positional: list[str] = []
    found = False
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        fname = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
        if fname in ("add_wg_argument",):
            found = True
            opts.add("--wg")
            required.add("--wg")
            continue
        if fname in ("add_tsg_argument",):
            found = True
            opts.add("--tsg")
            continue
        if fname != "add_argument" or not n.args:
            continue
        found = True
        kw = {k.arg: k.value for k in n.keywords}
        flags = [a.value for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        if not flags:
            continue
        if not flags[0].startswith("-"):
            nargs = kw.get("nargs")
            if not (isinstance(nargs, ast.Constant) and nargs.value in ("?", "*")):
                positional.append(flags[0])
            continue
        opts.update(flags)
        aliases.update({flag: flags[0] for flag in flags})
        req = kw.get("required")
        if isinstance(req, ast.Constant) and req.value:
            required.add(flags[0])
    if not found:
        return None
    return {"opts": opts, "aliases": aliases, "required": required, "positional": positional}


def check_args(step: sg.Step) -> list[str]:
    spec = argparse_spec(step.script)
    given = []
    for argument in step.argv:
        if argument == "--":
            break
        if argument.startswith("--"):
            given.append(argument.split("=", 1)[0])
        elif spec is not None and argument in spec["opts"]:
            given.append(argument)
    if spec is None:
        return [f"옵션 {' '.join(given)} 을 넘기는데 스크립트에 argparse 선언이 없다"] if given else []
    probs = []
    for g in given:
        if g.split("=")[0] not in spec["opts"]:
            probs.append(f"선언되지 않은 옵션 {g}")
    canonical = {spec["aliases"].get(flag, flag) for flag in given}
    for r in sorted(spec["required"]):
        if r not in canonical:
            probs.append(f"필수 옵션 {r} 이 빠졌다")
    if spec["positional"]:
        probs.append(f"위치 인자 {spec['positional']} 를 채우는 선언이 없다")
    return probs


# ── 빠짐없음 ─────────────────────────────────────────────────────────────

def imported_stems() -> set[str]:
    """scripts/ 아래 어느 파일이든 import 하거나 파일 이름으로 부르는 모듈 이름 줄기.

    `import a.b.c` · `from a.b import c` 는 점으로 나뉜 각 조각을, 문자열 리터럴
    "x.py" 는 x 를 넣는다. 같은 이름의 다른 파일과 섞일 수 있어 넓게 잡히는데, 그쪽이
    실행 스크립트를 부품으로 잘못 보는 쪽(빠짐없음 검사가 덜 엄격해지는 쪽)이다.
    """
    stems: set[str] = set()
    for f in source_files(SCRIPTS):
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    stems.update(a.name.split("."))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    stems.update(node.module.split("."))
                stems.update(a.name for a in node.names)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(".py"):
                stems.add(Path(node.value).stem)
    return stems


def runs_on_load(src: str) -> bool:
    """가드 없이 모듈 맨 위에서 호출 · 반복 · with · if 를 바로 실행하는가."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            return True
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.If)):
            return True
    return False


def entry_scripts() -> set[Path]:
    """빠짐없음 검사의 모집단 — 실행하면 일을 하는 파일.

    .sh 와 `__main__` 가드가 있는 .py 는 실행 스크립트다. 가드 없이 맨 위에서 바로 도는
    .py(메일 Phase 6 · 7 의 분석 스크립트 대부분)도 실행 스크립트인데, 맨 위의
    `sys.path.insert(...)` 같은 준비 호출은 부품 모듈에도 흔하다. 그래서 그런 .py 는
    다른 파일이 import 하지 않을 때만 실행 스크립트로 본다.
    """
    imported = imported_stems()
    out = set()
    for root in COVERAGE_ROOTS:
        if not root.exists():
            continue
        for p in source_files(root, (".py", ".sh")):
            if not p.is_file():
                continue
            if p.suffix == ".sh":
                out.add(p)
            elif p.suffix == ".py":
                try:
                    src = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if MAIN_RE.search(src) or (p.stem not in imported and runs_on_load(src)):
                    out.add(p)
    return out


# ── 본체 ─────────────────────────────────────────────────────────────────

def executable_graphs(graph: dict) -> list[dict]:
    """전체·제한 구축 모두의 실행 파일과 import 의존성을 검사 대상으로 삼는다."""
    result = []
    for key in ('stages', 'bounded_stages', 'bounded_tr_stages', 'bounded_meeting_stages',
                'bounded_report_stages', 'bounded_cr_stages', 'bounded_email_stages'):
        if key not in graph:
            continue
        registry = graph[key]
        if not isinstance(registry, list) or any(not isinstance(row, dict) for row in registry):
            raise ValueError(f'{key}: 단계 객체 목록이 필요하다')
        result.append({**graph, 'stages': registry})
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="문제 항목을 줄이지 않고 전부 출력")
    ap.add_argument("--json", type=Path, help="결과를 JSON 으로도 쓴다")
    ap.add_argument("--source-manifest", type=Path,
                    help="로컬 소스 후보의 파일 목록과 SHA-256으로 검사. 기본 모드는 로컬 Git 색인과 HEAD를 사용")
    args = ap.parse_args()

    graph = sg.load()
    problems: dict[str, list[str]] = defaultdict(list)
    try:
        registries = executable_graphs(graph)
    except ValueError as exc:
        print(f'FAIL — {exc}')
        return 1
    stages = [stage for registry in registries for stage in registry['stages']]

    # 1. 선언 형식
    ids = [s.get("id") for s in stages]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems["1 선언 형식"].append(f"id 중복: {dup}")
    known_wgs = set(sg.axis.ALL_PARTITIONS) | set(sg.SPECIAL_WGS)
    for st in stages:
        sid = st.get("id", "?")
        if st.get("kind") not in sg.KINDS:
            problems["1 선언 형식"].append(f"{sid}: kind {st.get('kind')!r}")
        if st.get("network") not in (None, *sg.NETWORKS):
            problems["1 선언 형식"].append(f"{sid}: network {st.get('network')!r}")
        if ("run" in st) == ("shell" in st):
            problems["1 선언 형식"].append(f"{sid}: run 과 shell 중 정확히 하나가 있어야 한다")
        try:
            for wg in sg.resolve_wgs(st["wgs"], graph.get("partitions", {})):
                if wg not in known_wgs:
                    problems["1 선언 형식"].append(f"{sid}: 모르는 WG {wg}")
        except (KeyError, ValueError) as e:
            problems["1 선언 형식"].append(f"{sid}: wgs {e}")

    steps = [step for registry in registries for step in sg.expand(registry)]
    source_exclusions: dict[str, str] | None = None
    source_omissions: list[str] = []
    if args.source_manifest:
        try:
            index = head = manifest_files(args.source_manifest)
            source_exclusions = manifest_exclusions(args.source_manifest)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"FAIL — source manifest: {exc}")
            return 1
        print("검사 기준: 로컬 배포 manifest의 파일·SHA-256")
    else:
        index, head = git_tracked()
    # 색인에는 있지만 HEAD 에 없는 파일 — 파일별로 한 번만 센다(어느 단계가 필요로 하는지는 첫 단계만 적는다).
    not_in_head: dict[str, str] = {}

    def tracked_or_report(path_rel: str, cat: str, label: str) -> None:
        if path_rel not in index:
            problems[cat].append(label)
        elif path_rel not in head:
            not_in_head.setdefault(path_rel, label.split(":")[0])

    closure_cache: dict[Path, tuple[set[Path], set[str]]] = {}
    dependency_cache: dict[Path, tuple[list[Path], list[str]]] = {}
    third_party_cache: dict[Path, dict[str, bool]] = {}
    ambiguous: set[str] = set()
    pins = pinned_dists()
    seeds_seen: set[Path] = set()
    scoped = set((sg.load_scope() or {}).get("written", {}))   # prepare_scope.py 가 놓은 초기 입력
    unpinned: dict[str, list[tuple[str, bool]]] = defaultdict(list)   # import 이름 → (필요한 단계, 모듈을 읽을 때인가)

    for step in steps:
        if step.script is None:
            continue
        r = rel(step.script)
        # 2. 실재
        if not step.script.exists():
            problems["2 실재"].append(f"{step.key}: {r}")
            continue
        # 3. 추적
        tracked_or_report(r, "3 추적", f"{step.key}: {r}")
        # 4. import 닫힘
        if step.script not in closure_cache:
            closure_cache[step.script] = closure(step.script, dependency_cache)
        deps, amb = closure_cache[step.script]
        ambiguous.update(amb)
        for d in sorted(deps):
            tracked_or_report(rel(d), "4 import 닫힘", f"{step.key}: {r} → {rel(d)}")
        # 10. 외부 패키지
        for f in (step.script, *deps):
            if f.suffix == ".py":
                if f not in third_party_cache:
                    third_party_cache[f] = third_party_imports(f)
                for top, at_load in third_party_cache[f].items():
                    if not dists_of(top) & pins:
                        unpinned[top].append((step.key, at_load))
        # 5. 인자
        for p in check_args(step):
            problems["5 인자"].append(f"{step.key}: {p}")
        # 6. 초기 입력
        for seed, spec in zip(step.seeds, step.seed_specs):
            store = sg.seed_store(spec, step.wg)
            if store in seeds_seen:
                continue
            seeds_seen.add(store)
            sr = rel(store)
            if not store.exists():
                problems["6 초기 입력"].append(f"{step.key}: 사본 없음 {sr}")
                continue
            tracked_or_report(sr, "6 초기 입력", f"{step.key}: 사본이 추적 밖(clone 에 없음) {sr}")
            if (seed.exists() and rel(seed) not in scoped
                    and sg.seed_view(seed, spec, step.wg) != sg.seed_view(store, spec, step.wg)):
                problems["6 초기 입력"].append(f"{step.key}: 사본 {sr} 이 이 컴퓨터의 {rel(seed)} 와 다르다")

    # 7. 빠짐없음
    referenced = {s.script for s in steps if s.script}
    excluded = sg.excluded_paths(graph)
    on_disk = entry_scripts()
    for p in sorted(on_disk - referenced - set(excluded)):
        problems["7 빠짐없음"].append(f"stages · excluded 어디에도 없다: {rel(p)}")
    ex_by_entry: dict[str, bool] = defaultdict(bool)
    ex_candidates: dict[str, set[str]] = defaultdict(set)
    ex_reasons: dict[str, str] = {}
    for ex in graph.get("excluded", []):
        key = f"{ex.get('at')}::{ex['run']}"
        ex_reasons[key] = ex.get("why", "")
        for wg in sg.resolve_wgs(ex.get("wgs", "RAN"), graph.get("partitions", {})):
            candidate = sg.resolve_at(ex.get("at", {}), wg) / ex["run"]
            ex_candidates[key].add(rel(candidate))
            if candidate.exists():
                ex_by_entry[key] = True
        ex_by_entry.setdefault(key, False)
    for key, hit in sorted(ex_by_entry.items()):
        if not hit:
            documented = sorted({why for candidate in ex_candidates[key]
                                 if source_exclusions is not None
                                 and (why := documented_omission(candidate, source_exclusions))})
            if documented:
                source_omissions.append(f"{key} — package 생략: {'; '.join(documented)} · 그래프 사유: {ex_reasons[key]}")
            else:
                problems["7 빠짐없음"].append(f"excluded 가 가리키는 파일이 어느 WG 에도 없다: {key}")

    # 3·4·6 의 둘째 층 — 색인에는 있으나 HEAD 커밋에는 없어 지금 clone 이 받지 못하는 파일
    for f, first in sorted(not_in_head.items()):
        problems["9 HEAD 밖"].append(f"{f} (처음 필요한 단계 {first})")

    for top, uses in sorted(unpinned.items()):
        uniq = sorted({k for k, _ in uses})
        where = ("" if any(at_load for _, at_load in uses)
                 else " · 함수 안에서만 import 한다(그 함수를 부르는 경로에서만 멈춘다)")
        problems["10 외부 패키지"].append(
            f"{top} ({'/'.join(sorted(dists_of(top)))}) 이 requirements.txt 에 없다 — 단계 {len(uniq)}개, 예: {uniq[0]}{where}")

    # 8. 미결
    for st in stages:
        if st.get("open"):
            problems["8 미결"].append(f"{st['id']}: {' '.join(str(st['open']).split())}")
    for o in graph.get("open", []):
        problems["8 미결"].append(f"(그래프 전체) {' '.join(str(o).split())}")

    # 11. WG 환경 우회·고정 Bolt 주소와 공용 Qdrant 접속 설정을 정적으로 확인한다.
    problems["11 접속 대상"].extend(inspect_service_endpoints(ROOT))

    # 보고
    n_steps = len(steps)
    n_scripts = len(referenced)
    print(f"전체·제한 구축 단계 {len(stages)}개 → (단계, WG) {n_steps}개 · 서로 다른 스크립트 {n_scripts}개 · "
          f"제외 선언 {len(graph.get('excluded', []))}개 · 빌드 트리 실행 스크립트 {len(on_disk)}개")
    limit = None if args.all else 12
    for cat in sorted(problems):
        items = problems[cat]
        print(f"\n[{cat}] {len(items)}건")
        for it in items[:limit]:
            print(f"  - {it}")
        if limit and len(items) > limit:
            print(f"  … 외 {len(items) - limit}건 (--all 로 전부)")
    if ambiguous:
        print(f"\n[참고] 위치를 하나로 정하지 못한 import 이름 {len(ambiguous)}건 (추적 판정에서 빠짐)")
        for a in sorted(ambiguous)[:limit]:
            print(f"  - {a}")
    if source_omissions:
        print(f"\n[참고] manifest가 사유를 기록한 excluded 파일 생략 {len(source_omissions)}건 (실행 단계 검사는 유지)")
        for item in source_omissions[:limit]:
            print(f"  - {item}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"problems": problems, "ambiguous": sorted(ambiguous), "source_omissions": source_omissions},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v) for v in problems.values())
    print(f"\n{'FAIL' if total else 'PASS'} — 문제 {total}건")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
