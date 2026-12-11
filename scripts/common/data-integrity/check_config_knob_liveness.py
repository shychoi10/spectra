#!/usr/bin/env python3
"""설정 키와 로더 필드의 정적 소비 참조를 검사한다.

설정 문서·기본값과 코드의 로더 선언을 읽어 외부 참조를 대조한다.
필드 초기화 자체는 소비 참조로 세지 않으며, 로더 내부 필드 연결도 분석한다.
AST에서 확인한 참조를 기준으로 판정하므로 실행 시의 동적 접근 여부는 별도 확인 사항이다."""
from __future__ import annotations

import ast
import json
import os
import sys
from collections import deque
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: Phase-10 파이프라인 설정이 아직 RAN 트리에만 놓여 있다.
#: 다른 TSG 의 트리가 놓이면 여기에 이름을 더한다 — 경로를 다시 적지 않는다.
COVERED_TSGS = ("RAN",)

# 로더 역할을 하는 파일. '읽는 쪽'에서는 빼고, 도달 가능성 그래프의 몸통으로 쓴다.
LOADER_NAMES = {"config_loader.py", "config_ext.py"}
SELF_NAMES = {"self", "config", "cfg"}


def _is_doc_key(k: str) -> bool:
    """설명용 키. 값이 아니라 주석이므로 읽히지 않는 것이 정상이다."""
    return k.startswith("_")


def _config_files(root: Path) -> list[Path]:
    # TSG 자리만 선언에서 받고 track·WG 자리는 모양으로 받는다. WG 를 레지스트리로
    # 좁히면 레지스트리 밖 자리(`common`, 시험이 심는 가짜 WG)에 놓인 설정 파일이
    # 위반이 아니라 아예 안 읽힌다.
    if not root.is_dir():
        raise RuntimeError(f"검사 루트 디렉토리 없음: {root}")
    found: list[Path] = []
    for tsg in COVERED_TSGS:
        base = axis.tree_path("scripts", tsg=tsg, track=None, root=root)
        if not base.exists():
            continue
        for track in sorted(base.iterdir()):
            if not track.is_dir():
                continue
            for wg in sorted(track.iterdir()):
                if wg.is_dir():
                    path = wg / "phase-10" / "config" / "pipeline_config.json"
                    if path.exists():
                        found.append(path)
    return sorted(found)


def _leaf_keys(obj, prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    out: list[tuple[str, ...]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if _is_doc_key(k):
                continue
            out.append(prefix + (k,))
            out.extend(_leaf_keys(v, prefix + (k,)))
    return out


def _loader_graph(tree: ast.Module) -> tuple[dict[str, set[str]], set[str]]:
    """로더 소스에서 (함수 이름 → 그 함수가 읽는 이름들, 대입으로 만들어지는 필드들)."""
    edges: dict[str, set[str]] = {}
    fields: set[str] = set()
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigns: set[str] = set()
        def local_nodes(node):
            yield node
            for child in ast.iter_child_nodes(node):
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef,
                                          ast.Lambda, ast.ClassDef)):
                    yield from local_nodes(child)
        nodes = list(local_nodes(fn))
        for node in nodes:
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for t in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                            and t.value.id in SELF_NAMES):
                        assigns.add(t.attr)
        fields |= assigns
        reads = {n.attr for n in nodes
                 if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)
                 and isinstance(n.value, ast.Name) and n.value.id in SELF_NAMES}
        # 자기가 대입한 필드를 같은 함수에서 읽는 것은 기본값 되쓰기지 소비가 아니다.
        edges.setdefault(fn.name, set()).update(reads - assigns)
    return edges, fields


def _is_consumer_source(path: Path) -> bool:
    """설정 로더와 테스트를 제외한 Python 운영 모듈인지 확인한다."""
    return (path.suffix == ".py" and path.name not in LOADER_NAMES
            and not path.name.startswith("test_") and not path.name.endswith("_test.py")
            and "tests" not in path.parts)


def _shared_imports(tree: ast.Module, source: Path,
                    search_roots: tuple[Path, ...]) -> set[Path]:
    """명시된 import가 가리키는 공유 운영 모듈만 찾는다. 모듈은 실행하지 않는다."""
    found: set[Path] = set()

    def resolve(parts: tuple[str, ...], bases: tuple[Path, ...]) -> None:
        if not parts:
            return
        for base in bases:
            module = base.joinpath(*parts)
            for candidate in (module.with_suffix(".py"), module / "__init__.py"):
                if (any(candidate.is_relative_to(root) for root in search_roots)
                        and _is_consumer_source(candidate) and candidate.is_file()):
                    found.add(candidate)
                    return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolve(tuple(alias.name.split(".")), search_roots)
        elif isinstance(node, ast.ImportFrom):
            bases = ((source.parent,) if node.level == 1 else
                     (source.parents[node.level - 1],) if node.level else search_roots)
            parts = tuple(node.module.split(".")) if node.module else ()
            resolve(parts, bases)
            # `from package import module` 형태의 명시적 하위 모듈도 포함한다.
            for alias in node.names:
                if alias.name != "*":
                    resolve(parts + (alias.name,), bases)
    return found


def _consumer_names(wg_root: Path, root: Path) -> set[str]:
    """WG 운영 코드와 그 import로 도달하는 공유 모듈의 읽기 참조를 모은다.

    공유 디렉터리 전체를 소비자로 취급하지 않으므로, 연결되지 않은 공유 파일이나
    테스트의 필드 참조가 미사용 설정을 사용 중인 것으로 바꾸지 않는다.
    """
    names: set[str] = set()
    shared = wg_root.parent / "common"
    search_roots = (shared / "phase-10", shared / "phase-11", shared,
                    root / "scripts" / "common" / "common",
                    root / "scripts" / "common")
    pending: deque[Path] = deque()
    for ph in ("phase-10", "phase-11"):
        d = wg_root / ph
        if not d.exists():
            continue
        def walk_error(error: OSError) -> None:
            raise error
        for base, directories, files in os.walk(d, onerror=walk_error):
            directories[:] = sorted(n for n in directories if n != "__pycache__")
            for name in sorted(files):
                p = Path(base) / name
                if _is_consumer_source(p):
                    pending.append(p)
    seen: set[Path] = set()
    while pending:
        p = pending.popleft()
        if p in seen:
            continue
        seen.add(p)
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        names |= {n.attr for n in ast.walk(tree)
                  if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)}
        pending.extend(sorted(_shared_imports(tree, p, search_roots) - seen))
    return names


def _reachable(edges: dict[str, set[str]], roots: set[str]) -> set[str]:
    seen: set[str] = set()
    q = deque(roots)
    while q:
        n = q.popleft()
        if n in seen:
            continue
        seen.add(n)
        for nxt in edges.get(n, ()):
            if nxt not in seen:
                q.append(nxt)
    return seen


def scan(root: Path = ROOT) -> list[str]:
    bad: list[str] = []
    n_cfg = n_key = n_field = 0

    for cfg_path in _config_files(root):
        wg_root = cfg_path.parents[2]          # …/{WG}/phase-10/config/x.json → {WG}
        rel = cfg_path.relative_to(root)
        n_cfg += 1

        loader_nodes = []
        for ph in ("phase-10", "phase-11"):
            for name in sorted(LOADER_NAMES):
                f = wg_root / ph / "core" / name
                if f.exists():
                    loader_nodes.extend(ast.parse(f.read_text(encoding="utf-8"),
                                                  filename=str(f)).body)
        loader_tree = ast.Module(body=loader_nodes, type_ignores=[])
        # Count executable lookup syntax, rather than comments or unused labels.
        loader_keys = set()
        for node in ast.walk(loader_tree):
            key = (node.slice if isinstance(node, ast.Subscript)
                   and isinstance(node.ctx, ast.Load)
                   else node.args[0] if isinstance(node, ast.Call)
                   and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                   and node.args else None)
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                loader_keys.add(key.value)

        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise RuntimeError(f"{rel}: 설정 최상위는 object이어야 한다")

        # ① 설정 파일의 키를 로더가 읽는가
        for path in _leaf_keys(data):
            key = path[-1]
            n_key += 1
            if key not in loader_keys:
                bad.append(f"{rel}: 설정 키 {'.'.join(path)} 를 읽는 로더가 없다")

        # ② 로더가 만든 필드를 누군가 읽는가 (헬퍼 경유 포함)
        edges, fields = _loader_graph(loader_tree)
        live = _reachable(edges, _consumer_names(wg_root, root))
        for field in sorted(fields):
            n_field += 1
            if field not in live:
                bad.append(f"{wg_root.relative_to(root)}: 로더가 만드는 {field} 를 "
                           f"phase-10/11 어디서도 읽지 않는다")

    print(f"검사: 설정 파일 {n_cfg}개 · 설정 키 {n_key}개 · 로더가 만드는 필드 {n_field}개"
          f" (판정 TSG: {', '.join(COVERED_TSGS)})")
    if n_cfg == 0:
        print("⚠️  읽은 설정 파일이 0 이다 — 끊긴 자리 없음이 아니라 **무판정**이다")
        bad.append("읽은 설정 파일이 0 이다 — 설정 소비 사슬을 판정할 수 없다")
    return bad


def main() -> int:
    # 인자로 루트를 받으면 그 트리를 본다(단위 시험이 가짜 트리를 넘긴다).
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT
    try:
        bad = scan(root)
    except (OSError, UnicodeError, ValueError, RuntimeError, SyntaxError) as error:
        print(f"❌ 설정 소비 사슬 입력 오류: {error}")
        return 1
    if bad:
        print(f"❌ 설정 소비 사슬 검사 실패 {len(bad)}건")
        for b in bad:
            print(f"   {b}")
        return 1
    print("✅ 설정 키 → 로더 필드 → 소비 사슬이 끊긴 자리 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
