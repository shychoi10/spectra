#!/usr/bin/env python3
"""임베딩 입력의 토큰 예산 처리 경로를 AST로 검사한다.

문자 수로 미리 자른 입력의 임베딩 전달, 원격 임베딩·upsert 경로의 토큰 처리,
truncation_chars 설정 참조, 로컬 임베딩 입력의 문자 수 절단을 검사한다.
로컬 인코더 로드 경로에서 embed_local 호출로 이어지는지 확인하고,
embed_local 정의 안에서 truncate_to_encoder_budget를 호출하는지도 검사한다.

같은 모듈의 호출 연결, 한 단계 helper 입력, 정적으로 식별한 전달 wrapper를 분석한다.
검사 대상 소스 읽기·파싱 실패는 진단에 포함한다. 이 검사는 실행 경로를 호출하지 않는다."""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


def _where(p: Path) -> str:
    """저장소 안의 경로는 상대 경로로, 외부 합성 입력은 원래 경로로 표시한다."""
    try:
        return p.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(p)

GUARD_NAMES = ("truncate_to_token_budget", "_truncate_to_tokens")
CHAR_SLICE = re.compile(r"\[\s*:\s*\d")
DEAD_KEY = "truncation_chars"

# 로컬 임베딩 진입 함수와 그 안에서 호출해야 하는 토큰 예산 처리 함수.
LOCAL_DOOR = "embed_local"
ENCODER_GUARD = "truncate_to_encoder_budget"
# 로컬 인코더 선언·로드 함수. upsert와 함께 호출되면 로컬 적재 경로로 검사한다.
LOCAL_OPENERS = ("local_encoder_for", "load_local_encoder")

# 폐기된 옵션 이름은 해당 옵션을 거부하는 코드에서만 허용한다.
# 아래 조건식이 있는 파일은 이 옵션을 거부하는 구현으로 분류한다.
DEAD_KEY_REJECTION = f'if "{DEAD_KEY}" in emb:'

# 검사기와 회귀 테스트는 금지 표현식을 예제로 포함하므로 실제 파일 경로로 제외한다.
# 같은 내용을 다른 경로에 복사한 파일에는 이 예외를 적용하지 않는다.
SELF = Path(__file__).resolve()
SELF_EXEMPT = {SELF, SELF.with_name(f"test_{SELF.name}")}


def _paths(root: Path, suffix: str):
    """대상 파일을 탐색하며 하위 디렉터리 읽기 오류를 호출자에게 전달한다."""
    def fail(error: OSError) -> None:
        raise error

    if not root.is_dir():
        raise ValueError(f"검사 디렉터리가 아니다: {root}")
    for directory, dirs, files in os.walk(root, onerror=fail):
        dirs.sort()
        if suffix == ".json":
            dirs[:] = [name for name in dirs if name != "node_modules"]
        for name in sorted(files):
            if name.endswith(suffix):
                yield Path(directory) / name


def _embedding_input_segments(src: str, tree: ast.AST | None = None) -> list[tuple[int, str]]:
    """`embeddings.create` 호출의 input= 인자를 (행, 원문) 으로 돌려준다."""
    out: list[tuple[int, str]] = []
    tree = ast.parse(src) if tree is None else tree
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if not (
            isinstance(f, ast.Attribute)
            and f.attr == "create"
            and isinstance(f.value, ast.Attribute)
            and f.value.attr == "embeddings"
        ):
            continue
        for kw in node.keywords:
            if kw.arg == "input":
                seg = ast.get_source_segment(src, kw.value) or ""
                out.append((kw.value.lineno, seg.replace("\n", " ")))
    return out


def _scope_nodes(scope: ast.AST) -> list[ast.AST]:
    """현재 본문의 호출·대입만 본다. 중첩 정의의 본문은 별도로 검사한다."""
    out: list[ast.AST] = []
    stack = list(scope.body)
    while stack:
        node = stack.pop()
        out.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))
    return out


EMBED_HELPER = re.compile(r"embed", re.IGNORECASE)


def _indirect_embedding_inputs(src: str, tree: ast.AST | None = None) -> list[tuple[int, str]]:
    """임베딩 인자로 전달되는 같은 모듈 helper의 문자 슬라이스 표현식을 찾는다.

    해당 helper의 반환값과 단일 대입 인자를 정적으로 대조한다. 전체 프로그램의
    임의 데이터 흐름을 분석하는 함수는 아니다."""
    # 문자 슬라이스와 embed 이름이 함께 있는 소스에서만 대입식 분석을 수행한다.
    if not (CHAR_SLICE.search(src) and EMBED_HELPER.search(src)):
        return []
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return []

    lines = src.splitlines(keepends=True)

    def seg_of(node: ast.AST) -> str:
        """원문 조각. ast.get_source_segment 은 부를 때마다 파일을 다시 쪼갠다."""
        a, b = getattr(node, "lineno", 0), getattr(node, "end_lineno", 0)
        if not a:
            return ""
        return "".join(lines[a - 1:b]).replace("\n", " ")

    found: set[tuple[int, str]] = set()
    scopes = [tree] + [n for n in ast.walk(tree)
                       if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for scope in scopes:
        nodes = _scope_nodes(scope)
        assigns: dict[str, list[tuple[int, str]]] = {}
        for node in nodes:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        assigns.setdefault(t.id, []).append((node.lineno, seg_of(node)))
        for node in nodes:
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if not EMBED_HELPER.search(name) or name in GUARD_NAMES:
                continue
            for arg in list(node.args) + [kw.value for kw in node.keywords]:
                seg = seg_of(arg)
                if CHAR_SLICE.search(seg):
                    found.add((getattr(arg, "lineno", node.lineno), seg.strip()[:120]))
                elif isinstance(arg, ast.Name):
                    for lineno, rhs in assigns.get(arg.id, []):
                        if CHAR_SLICE.search(rhs):
                            found.add((lineno, rhs.strip()[:120]))
    return sorted(found)


def _guard_calls(src: str, tree: ast.AST | None = None) -> set[str]:
    """AST 호출 노드에서 토큰 예산 처리 함수 이름을 수집한다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in GUARD_NAMES:
            found.add(node.func.id)
    return found


def _guard_bindings(src: str, tree: ast.AST | None = None) -> set[str]:
    """가드 이름의 함수 정의, import 또는 대입이 소스 안에 있는지 수집한다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return set()
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in GUARD_NAMES:
            bound.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.asname or alias.name
                if name in GUARD_NAMES:
                    bound.add(name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in GUARD_NAMES:
                    bound.add(t.id)
    return bound


def _called_names(src: str, tree: ast.AST | None = None) -> set[str]:
    """이 파일이 실제로 부르는 함수 이름. 글자로만 찾으면 주석·문자열도 걸린다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return set()
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Name):
            out.add(f.id)
        elif isinstance(f, ast.Attribute):
            out.add(f.attr)
    return out


def _relay_slots(src: str, tree: ast.AST | None = None) -> dict[str, set[int]]:
    """함수 인자를 호출 대상으로 전달하는 wrapper와 전달 인자 위치를 정적으로 수집한다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return {}
    out: dict[str, set[int]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [a.arg for a in (*node.args.posonlyargs, *node.args.args)]
        called = {n.func.id for n in _scope_nodes(node)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        slots = {i for i, name in enumerate(params) if name in called}
        if slots:
            out[node.name] = slots
    return out


def _visible_relays(path: Path | None, src: str, tree: ast.AST | None = None) -> dict[str, set[int]]:
    """현재 모듈과 분석 대상 이웃 모듈·공용 모듈에서 확인한 전달 wrapper를 모은다."""
    relays = _relay_slots(src, tree)
    if path is None:
        return relays
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return relays
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.module:
            continue
        for cand in (path.parent / f"{node.module.split('.')[-1]}.py",
                     PROJECT_ROOT / "scripts" / "common" / f"{node.module.replace('.', '/')}.py"):
            if not cand.is_file():
                continue
            try:
                theirs = _relay_slots(cand.read_text(encoding="utf-8"))
            except OSError:
                continue
            for a in node.names:
                if a.name in theirs:
                    relays[a.asname or a.name] = theirs[a.name]
            break
    return relays


def _passes_door(scope: ast.AST, relays: dict[str, set[int]], doors: set[str]) -> bool:
    """호출의 함수 인자가 정적으로 알려진 wrapper를 통해 embed_local로 전달되는지 확인한다."""
    for n in _scope_nodes(scope):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)):
            continue
        slots = relays.get(n.func.id, set())
        if any(i in slots and isinstance(a, ast.Name) and a.id in doors
               for i, a in enumerate(n.args)):
            return True
    return False


def _names_reaching_door(src: str, relays: dict[str, set[int]] | None = None,
                         tree: ast.AST | None = None) -> set[str]:
    """모듈 내 호출 연결과 알려진 wrapper를 따라 embed_local에 연결되는 함수 이름을 구한다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return set()
    relays = _relay_slots(src, tree) if relays is None else relays
    calls: dict[str, set[str]] = {}
    relayed: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            calls[node.name] = {
                n.func.id for n in _scope_nodes(node)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            }
            if _passes_door(node, relays, {LOCAL_DOOR}):
                relayed.add(node.name)
    reaching = {name for name, inner in calls.items() if LOCAL_DOOR in inner} | relayed
    changed = True
    while changed:                      # 여러 겹을 따라간다(고정점)
        changed = False
        for name, inner in calls.items():
            if name not in reaching and inner & reaching:
                reaching.add(name)
                changed = True
    return reaching


def _reaches_local_door(path: Path, src: str, called: set[str],
                        tree: ast.AST | None = None) -> bool:
    """현재 모듈과 분석 대상 이웃 모듈의 호출에서 로컬 임베딩 처리 경로를 확인한다."""
    if LOCAL_DOOR in called:
        return True
    relays = _visible_relays(path, src, tree)
    reaching = _names_reaching_door(src, relays, tree)
    if called & reaching:
        return True
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return False
    if _passes_door(tree, relays, {LOCAL_DOOR} | reaching):
        return True
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.module:
            continue
        imported = {a.asname or a.name for a in node.names}
        if not (imported & called):
            continue
        sibling = path.parent / f"{node.module.split('.')[-1]}.py"
        if not sibling.is_file():
            continue
        try:
            neighbour = sibling.read_text(encoding="utf-8")
        except OSError:
            continue
        # import 별칭을 이웃 모듈의 원래 함수 이름으로 바꿔 대조한다.
        original = {a.name for a in node.names if (a.asname or a.name) in called}
        if original & _names_reaching_door(neighbour, _visible_relays(sibling, neighbour)):
            return True
    return False


def _door_definitions(src: str, tree: ast.AST | None = None) -> list[tuple[int, bool]]:
    """embed_local 정의와 그 안의 truncate_to_encoder_budget 호출을 대조한다."""
    try:
        tree = ast.parse(src) if tree is None else tree
    except SyntaxError:
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name != LOCAL_DOOR:
            continue
        inner = {n.func.id for n in _scope_nodes(node)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        out.append((node.lineno, ENCODER_GUARD in inner))
    return out


def scan_python(root: Path) -> tuple[list[str], int, int, int]:
    bad: list[str] = []
    n_call = n_loader = n_door = 0
    for p in _paths(root, ".py"):
        if p.resolve() in SELF_EXEMPT:
            continue
        try:
            src = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as e:
            bad.append(f"{p}: 읽지 못함 — {e}")
            continue
        where = _where(p)
        try:
            tree = ast.parse(src, filename=str(p))
        except (SyntaxError, ValueError) as e:
            bad.append(f"{where}: 파싱하지 못함 — {e}")
            continue

        if DEAD_KEY in src and DEAD_KEY_REJECTION not in src:
            bad.append(f"{where}: 폐기된 문자 수 절단 옵션 {DEAD_KEY!r}을 참조한다")

        # helper에 전달하는 인자를 검사한 뒤 embeddings.create 직접 호출을 검사한다.
        for lineno, seg in _indirect_embedding_inputs(src, tree):
            n_call += 1
            bad.append(
                f"{where}:{lineno}: 임베딩 도우미로 넘기기 전에 글자로 자른다 — {seg[:70]}"
            )

        called = _called_names(src, tree)
        upserts = "upsert" in src
        # embed_local의 직접 호출과 정적으로 확인한 wrapper 경로를 함께 검사한다.
        local_embed = upserts and _reaches_local_door(p, src, called, tree)
        remote_embed = "embeddings.create" in src

        # embed_local 정의에서 인코더 토큰 예산 함수 호출을 확인한다.
        for lineno, cuts in _door_definitions(src, tree):
            n_door += 1
            if not cuts:
                bad.append(
                    f"{where}:{lineno}: {LOCAL_DOOR}() 정의에서 {ENCODER_GUARD} 호출을 "
                    "찾지 못했다 — 인코더 기준 토큰 예산 처리를 확인해야 한다"
                )

        if upserts and (remote_embed or local_embed):
            n_loader += 1

        # (4) 로컬 적재기가 인코더와 다른 토크나이저로 먼저 자르는가.
        if upserts and local_embed:
            stray = sorted(called & set(GUARD_NAMES))
            if stray:
                bad.append(
                    f"{where}: 로컬 적재기가 {LOCAL_DOOR} 호출 경로와 별도로 "
                    f"토큰 절단 함수를 호출한다 — {', '.join(stray)}. "
                    f"토큰 예산 처리는 {LOCAL_DOOR}에서 인코더 기준으로 수행해야 한다"
                )

        # 로컬 인코더를 선언·로드해 적재하지만 embed_local 경로를 확인하지 못한 경우.
        if upserts and (called & set(LOCAL_OPENERS)) and not local_embed:
            bad.append(
                f"{where}: 로컬 인코더를 선언·로드해 적재하지만 {LOCAL_DOOR} 호출 경로를 "
                "찾지 못했다 — 인코더 기준 토큰 예산 처리를 확인해야 한다"
            )

        if not remote_embed:
            continue
        try:
            segments = _embedding_input_segments(src, tree)
        except SyntaxError as e:
            bad.append(f"{where}: 파싱하지 못함 — {e}")
            continue
        for lineno, seg in segments:
            n_call += 1
            if CHAR_SLICE.search(seg):
                bad.append(
                    f"{where}:{lineno}: 임베딩 입력을 글자로 자른다 — {seg[:70]}"
                )
        if upserts:
            guards = _guard_calls(src, tree)
            bound = _guard_bindings(src, tree)
            if not guards:
                bad.append(
                    f"{where}: 본문을 적재하면서 토큰 단위 가드를 부르지 않는다 "
                    f"({' 또는 '.join(GUARD_NAMES)} 중 하나를 불러야 한다)"
                )
            elif not (guards & bound):
                # 호출 이름만으로 정상 판정하지 않고 소스의 정의·import·대입도 확인한다.
                missing = ", ".join(sorted(guards - bound))
                bad.append(
                    f"{where}: 토큰 가드를 부르지만 정의도 import 도 없다 — {missing}"
                )
    return bad, n_call, n_loader, n_door


def scan_configs(roots: list[Path]) -> tuple[list[str], int]:
    bad: list[str] = []
    n = 0
    for root in roots:
        if not root.is_dir():
            continue
        for p in _paths(root, ".json"):
            if "node_modules" in p.parts:
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as e:
                # 읽지 못한 JSON 에 embedding 선언이 없는지는 판정할 수 없다.
                bad.append(f"{_where(p)}: JSON 을 읽지 못함 — {e}")
                continue
            if not isinstance(data, dict) or "embedding" not in data:
                continue
            n += 1
            emb = data.get("embedding")
            if isinstance(emb, dict) and DEAD_KEY in emb:
                bad.append(f"{_where(p)}: embedding.{DEAD_KEY} — 한도는 토큰 단위다")
    return bad, n


def main() -> int:
    ap = argparse.ArgumentParser(description="임베딩 한도 단위 일치 검사")
    ap.add_argument("--scripts", default=str(PROJECT_ROOT / "scripts"))
    args = ap.parse_args()

    scripts_root = Path(args.scripts)
    try:
        bad_py, n_call, n_loader, n_door = scan_python(scripts_root)
        bad_cfg, n_cfg = scan_configs([scripts_root, PROJECT_ROOT / "config"])
    except (OSError, UnicodeError, ValueError) as e:
        print(f"🔴 검사 입력 오류: {e}")
        return 1

    print(f"검사: 임베딩 호출 {n_call} · 적재 파일 {n_loader}"
          f" · embed_local 정의 {n_door} · 임베딩 설정 {n_cfg}")
    bad = bad_py + bad_cfg
    if not bad:
        if not any((n_call, n_loader, n_door, n_cfg)):
            print("SKIP: 임베딩 호출·적재기·embed_local 정의·설정 선언이 없다")
            return 0
        print("✅ 정적으로 확인한 임베딩 경로에서 토큰 예산 처리 위반을 찾지 못했다")
        return 0
    print(f"🔴 위반 {len(bad)}건")
    for b in bad[:50]:
        print(f"   {b}")
    if len(bad) > 50:
        print(f"   … 그리고 {len(bad) - 50}건 더")
    return 1


if __name__ == "__main__":
    sys.exit(main())
