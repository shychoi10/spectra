#!/usr/bin/env python3
"""check_axis_grammar.py — 저장소 디렉터리 축과 경로 표기를 검사한다.

검사 대상은 파일시스템의 디렉터리, Python AST의 pathlib `/` 합성,
버전관리 대상 텍스트의 경로 문자열과 디렉터리 트리 그림이다.
WG 또는 phase 세그먼트가 있는 경로는 해당 트리의 실제 최상위 분기나
axis.TREE_LAYOUT이 선언한 파티션 위치를 따라야 한다. 트리마다 WG와 phase의
순서가 다르므로 모든 경로에 하나의 세그먼트 순서를 강제하지 않는다.

허용 분기는 디스크와 Python 경로 합성에서 수집한다. 아직 생성되지 않은 logs
경로도 코드 선언으로 확인할 수 있다. WG/phase·미확정 값·파일 위치는 일반
분기로 수집하지 않으며, 문자열과 docstring을 경로 합성 코드로 취급하지 않는다.
별도 pyproject.toml을 가진 중첩 프로젝트는 자체 경로 규칙을 적용하므로 제외한다.

텍스트와 Python 파일은 git ls-files의 추적·비무시 파일 목록을 사용한다.
목록에 있지만 디스크에 없는 파일과 읽기·파싱 오류는 검사 오류로 보고한다.
디렉터리 검사는 gitignore와 관계없이 수행하되 PRUNE_DIRS는 순회하지 않는다.
file:/// 컨테이너 경로는 호스트 축 검사에서 제외한다.

--freeze는 과거 경로를 설명하는 텍스트 참조만 baseline에 저장한다. 디렉터리와
실행 코드의 경로 합성 위반은 baseline으로 제외할 수 없다. --target memory는
저장소 밖의 Claude 세션 메모리를 별도 점검하며 위반 목록을 참고용으로 보고한다.
memory 경로가 저장소 baseline에 기록되지 않도록 이 대상의 --freeze는 거절한다.

사용:
    python3 check_axis_grammar.py                  # 위반 보고
    python3 check_axis_grammar.py --strict         # 위반이 있으면 종료 코드 1
    python3 check_axis_grammar.py --freeze         # 현재 텍스트 참조를 baseline에 저장
    python3 check_axis_grammar.py --target memory  # 세션 메모리 참고 점검

검사 오류의 종료 코드는 2이며 모델·네트워크 호출은 없다."""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402

# 회귀 검사는 임시 저장소를 루트로 지정해 실제 위반 경로와 빈 입력을 구분한다.
_ROOT_OVERRIDE = os.environ.get("SPECTRA_AXIS_GRAMMAR_ROOT")
SCAN_ROOT = Path(_ROOT_OVERRIDE).resolve() if _ROOT_OVERRIDE else PROJECT_ROOT

BASELINE = SCAN_ROOT / "docs" / "common" / "baselines" / "axis_grammar_baseline.json"

# 세션 memory 도 이 저장소를 가리키는 포인터를 든다. 프로젝트 slug 는 하드코딩하지
# 않고 루트 경로에서 유도한다 (저장소를 옮기거나 다른 저장소에서 써도 성립).
MEMORY_DIR = Path.home() / ".claude" / "projects" / str(SCAN_ROOT).replace("/", "-") / "memory"

# WG/phase 축을 검사할 트리는 axis.TREE_LAYOUT의 경로 선언에서 얻는다.
# 디렉토리 분기 목록은 디스크에서 찾는다. 파티션 세그먼트도 같은 선언에서 읽는다.
# 기존 검사 범위를 유지하도록 data 전체를 _EXTRA_AXIS_TREES로 합친다.
_EXTRA_AXIS_TREES = ("data",)

# 깊은 루트가 먼저 와야 `tree_of` 가 가장 구체적인 루트를 고른다. 얕은 쪽이 앞서면
# `data/corpus/...` 가 `data` 로 귀속되어 한 층 얕은 문법으로 판정된다.
AXIS_TREES = sorted(
    {layout[0] for layout in axis.TREE_LAYOUT.values()} | set(_EXTRA_AXIS_TREES),
    key=lambda t: (-t.count("/"), t),
)

# 치환부 표기 세 가지(`*` glob, `{N}`·`{WG}` 문서 템플릿, f-string 렌더 결과)를 모두
# 값 미확정로 똑같이 받는다. 치환 결과가 무엇이든 리터럴 골격(`RAN`/`phase-`)이 남으므로
# WG/phase 세그먼트인 것은 확정이고, 따라서 축 문법의 대상이다.
#
# `{...}` 를 빼면 **완전 템플릿 옛-축 포인터가 통째로 안 보인다**: `logs/phase-{N}/RAN{N}/`
# 는 어느 세그먼트도 매치되지 않아 "축 세그먼트를 안 쓰는 경로" 로 분류되어 무판정으로
# 빠진다. broken_refs 도 템플릿 ref 를 건너뛰므로, 두 검사기의 맹점이 겹쳐 Gen-1 잔재가
# 템플릿 표기로 두 세대를 살아남았다. 그 교집합을 여기서 닫는다.
# WG 이름 목록을 여기에 적지 않고 레지스트리에서 만든다. 적어 두면 TSG 가 늘 때
# 이 줄만 뒤처지는데, 뒤처진 결과는 "위반 없음" 과 글자 그대로 같아 보인다. 이 자리가
# `RAN[1-5]` 였을 때 다른 TSG 의 WG 이름을 logs 바로 아래에 단 추출 단계 경로는 위반이
# 아니라 **판정 대상 밖**으로 빠졌고, 더 나아가 `_learnable_branch` 가 그 WG 이름을 logs 의
# 실재 분기로 학습해 그 뒤로는 같은 이름 아래 phase 세그먼트를 단 옛-축 경로까지 함께 허용했다.
_WG_NAMES = "|".join(re.escape(w) for w in sorted(axis.ALL_PARTITIONS, key=len, reverse=True))
# 치환부 표기(`RAN*`, `RAN{N}`)는 번호 자리가 아직 정해지지 않은 것이므로 이름
# 목록으로는 못 맞춘다. 접두는 이름에서 뽑아 낸다 — 여기에도 목록을 적지 않는다.
_WG_PREFIXES = "|".join(
    re.escape(pfx)
    for pfx in sorted({re.match(r"[A-Za-z]+", w).group(0) for w in axis.ALL_PARTITIONS},
                      key=len, reverse=True)
)
WG_SEG = re.compile(rf"(?:{_WG_NAMES}|(?:{_WG_PREFIXES})(?:\*|\{{[^}}/]*\}}))$")
PHASE_SEG = re.compile(r"phase-(\d+|\*|\{[^}/]*\})$")

# TREE_LAYOUT의 선두 =리터럴 세그먼트 뒤에 오는 첫 변수 세그먼트가 파티션 종류다.
# tsg·wg 종류만 수집하며 고정 접두 세그먼트는 gateways에 보존한다.
# 디스크에 아직 없는 TSG와 템플릿도 선언된 파티션 종류를 기준으로 판정한다.
def _partition_slot_gateways() -> dict[str, tuple[tuple[tuple[str, ...], str], ...]]:
    out: dict[str, tuple[tuple[tuple[str, ...], str], ...]] = {}
    for path, slots in axis.TREE_LAYOUT.values():
        if path not in AXIS_TREES:
            continue
        gateways: list[str] = []
        for seg in slots:
            if seg.startswith("="):
                gateways.append(seg[1:])
                continue
            if seg in {"tsg", "wg"}:
                declaration = (tuple(gateways), seg)
                out[path] = (*out.get(path, ()), declaration)
            break
    return out


_PARTITION_SLOT_GATEWAYS = _partition_slot_gateways()
_PLACEHOLDER = re.compile(r"\{([^}/]*)\}")


def partition_slot_ok(tree: str, rest: Sequence[str | None]) -> bool:
    """분기 세그먼트들이 그 트리의 파티션 칸을 레지스트리 선언대로 채우는가."""
    for gateways, kind in _PARTITION_SLOT_GATEWAYS.get(tree, ()):
        if tuple(rest[: len(gateways)]) != gateways or len(rest) <= len(gateways):
            continue
        seg = rest[len(gateways)]
        if seg is None:
            continue
        # TSG-독립 머리는 TSG 칸에만 선다. WG 칸은 WG 레지스트리가 정한다.
        if kind == "tsg" and (seg in axis.VALID_TSGS or seg in axis.TSG_HEADS):
            return True
        if kind == "wg" and WG_SEG.fullmatch(seg):
            return True
        m = _PLACEHOLDER.fullmatch(seg)
        if m and m.group(1).lower() == kind:
            return True
    return False

SCAN_SUFFIXES = {".md", ".py", ".yml", ".yaml", ".sh", ".json", ".cypher"}
PRUNE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}

# 트리 목록은 AXIS_TREES 에서 유도한다. 같은 사실을 두 자리에 적으면 한쪽만 늘어난다
# — 실제로 `data` 를 AXIS_TREES 에 넣었을 때 포인터 검사만 옛 목록을 들고 있어
# 그 트리에 대해 조용히 아무것도 보지 않았다.
_TREE_ALT = "|".join(re.escape(t) for t in sorted(AXIS_TREES, key=len, reverse=True))
REF_RE = re.compile(rf"(?<![\w/.])({_TREE_ALT})/[A-Za-z0-9_{{}}\-./*]+")


def _split(text: str) -> list[str | None]:
    return [s for s in text.split("/") if s] or [None]


def _fstring_pattern(node: ast.JoinedStr) -> str:
    """f-string 을 세그먼트 패턴으로 편다. 치환부는 값 미지라 `*`.

    `f"phase-{phase}"` → `phase-*`. 리터럴 골격이 남으므로 축 세그먼트인지는
    판정할 수 있다 — 이게 문자열 grep 이 못 보는 부분이다.
    """
    return "".join(
        v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "*"
        for v in node.values
    )


def _div_chain(node: ast.AST, consts: dict[str, list[str | None]] | None = None) -> list[str | None]:
    """pathlib `/` 합성 체인을 세그먼트 목록으로 편다. 정적으로 모르는 항은 None."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _div_chain(node.left, consts) + _div_chain(node.right, consts)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return _split(node.value)
    if isinstance(node, ast.JoinedStr):
        return _split(_fstring_pattern(node))
    # 모듈 상수로 루트내린 체인 (`LOGS_ROOT = ROOT / "logs" / "RAN" / "formal"`)을
    # 펼친다. 안 펼치면 상수 뒤에 붙는 합성이 통째로 안 보인다.
    if isinstance(node, ast.Name) and consts and node.id in consts:
        return list(consts[node.id])
    # Path("logs") / ... 형태
    if isinstance(node, ast.Call):
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
        if name == "Path" and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            return _split(node.args[0].value)
    return [None]


def _module_consts(mod: ast.Module) -> dict[str, list[str | None]]:
    """모듈 최상위 `NAME = <경로 합성>` 을 세그먼트 목록으로 해석한다."""
    consts: dict[str, list[str | None]] = {}
    for node in mod.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            segs = _div_chain(node.value, consts)
            if any(s for s in segs):
                consts[node.targets[0].id] = segs
    return consts


def _div_nodes(mod: ast.Module) -> list[ast.BinOp]:
    """최외곽 `/` 합성 노드만. 중첩 좌항은 같은 체인의 조각이라 중복 보고가 된다."""
    inner = {
        id(n.left)
        for n in ast.walk(mod)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div)
    }
    return [
        n
        for n in ast.walk(mod)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and id(n) not in inner
    ]


# 하드코딩 절대경로 루트의 첫 세그먼트. 이런 루트에서 시작하는 합성은 §5.6 위반이라
# 분기를 가르칠 자격이 없다 — 그걸 신뢰하면 한 위반이 다른 위반을 허용한다.
_ABS_ROOT_HEADS = {"home", "Users", "root"}


def code_declared_branches(parsed=None) -> dict[str, set[str]]:
    """Python pathlib 경로 합성에서 일반 분기 이름을 수집한다.

    AST의 BinOp(Div)만 읽으므로 주석·문서 문자열의 경로 예시는 제외한다.
    하드코딩된 사용자 절대경로는 유효한 분기 선언으로 사용하지 않는다."""
    out: dict[str, set[str]] = {t: set() for t in AXIS_TREES}
    for mod, _rel in _parsed_sources() if parsed is None else parsed:
        consts = _module_consts(mod)
        for node in _div_nodes(mod):
            segs = _div_chain(node, consts)
            if segs and segs[0] in _ABS_ROOT_HEADS:
                continue                # 아래 주석 참조
            for tree in AXIS_TREES:
                want = tree.split("/")
                for i in range(len(segs) - len(want)):
                    if segs[i:i + len(want)] != want:
                        continue
                    j = i + len(want)
                    # 분기는 **지나가는 자리**다. 합성이 이 세그먼트에서 끝나면 코드가
                    # 가리킨 것은 분기가 아니라 잎(대개 파일 하나)이라, 분기로 배우면
                    # 그 이름이 실재 분기 집합에 들어가 자기 아래의 옛-축 포인터를
                    # 허용한다. 여기서 묻는 것이 **자리**이지 이름이 아닌 것이 요점이다
                    # — 확장자 같은 이름 술어는 값 미확정 세그먼트나 확장자 없는 산출물을
                    # 놓치는데, "뒤에 세그먼트가 더 있는가" 는 합성 자체가 답한다.
                    if j + 1 >= len(segs):
                        continue
                    seg = segs[j]
                    if seg and _learnable_branch(seg):
                        out[tree].add(seg)
    return out


def _learnable_branch(seg: str) -> bool:
    """WG·phase·미확정 값이 아닌 일반 분기 이름인지 반환한다.

    WG나 phase 이름을 일반 분기로 등록하면 잘못 배치된 경로도 허용될 수 있다."""
    if "*" in seg or "{" in seg:
        return False
    return not WG_SEG.fullmatch(seg) and not PHASE_SEG.fullmatch(seg)


def _parsed_sources(files=None) -> list[tuple[ast.Module, str]]:
    """버전관리 대상 .py 의 AST. 읽기·파싱 실패는 검사 오류다."""
    out: list[tuple[ast.Module, str]] = []
    present = source_files(require_present=True)[0] if files is None else files
    for rel, path in present:
        if not rel.endswith(".py"):
            continue
        try:
            out.append((ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel), rel))
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            raise ValueError(f"Python 본문 검사 실패 {rel}: {exc}") from exc
    return out


def discover_branches(parsed=None) -> dict[str, set[str]]:
    """축 트리의 실재 분기 = 디스크 ∪ 코드가 선언한 분기 (하드코딩 0건)."""
    declared = code_declared_branches(parsed)
    out: dict[str, set[str]] = {}
    for tree in AXIS_TREES:
        base = SCAN_ROOT / tree
        # 디스크에서 발견한 이름에도 `_learnable_branch` 를 건다. 걸지 않으면 실재
        # 디렉토리 검사가 **구성상 위반을 낼 수 없다**: 그 검사가 판정하는 `rest[0]`
        # 은 언제나 트리 바로 아래의 1단계 디렉토리이고, 1단계 디렉토리는 디스크에
        # 있다는 이유만으로 분기 집합에 들어가므로 자기 자신을 허용한다. 그래서
        # `logs/RAN1/phase-0/` 이 실제로 놓여 있어도 [1/3] 은 0건을 적어 낸다 —
        # 통과가 아무 정보도 싣지 않는 자리다.
        on_disk = (
            {p.name for p in base.iterdir() if p.is_dir() and _learnable_branch(p.name)}
            if base.is_dir() else set()
        )
        merged = on_disk | declared.get(tree, set())
        if merged:
            out[tree] = merged
    return out


def tree_of(path: str) -> str | None:
    for tree in AXIS_TREES:
        if path == tree or path.startswith(tree + "/"):
            return tree
    return None


def violates(path: str, branches: dict[str, set[str]]) -> str | None:
    """위반이면 사유 문자열, 정상이면 None."""
    tree = tree_of(path)
    if tree is None or (tree not in branches and tree not in _PARTITION_SLOT_GATEWAYS):
        return None
    rest = [s for s in path.split("/")[tree.count("/") + 1:] if s]
    if not rest:
        return None
    # WG/phase 세그먼트를 안 쓰면 축 문법의 대상이 아니다.
    if not any(WG_SEG.fullmatch(s) or PHASE_SEG.fullmatch(s) for s in rest):
        return None
    if rest[0] in branches.get(tree, set()) or partition_slot_ok(tree, rest):
        return None
    return f"{tree}/ 에 '{rest[0]}' 분기가 실재하지 않음 (실재 분기: {sorted(branches.get(tree, set()))})"


# 순회용 루트 — 조상-자손이 함께 들어 있으면 조상만 남긴다. 정본이 `data/corpus` 를
# 선언하고 이 게이트가 `data` 전체를 보므로 둘이 동시에 목록에 산다. 둘 다 순회하면
# 같은 디렉토리가 두 번 보고되고, 큰 트리를 두 번 읽는 값을 치른다. 귀속은
# `tree_of` 가 **가장 깊은 루트**로 하므로 한 번만 걸어도 판정은 달라지지 않는다.
# (분기 학습 `discover_branches` 는 자손 루트도 따로 봐야 하므로 여기 목록을 쓰지 않는다.)
_WALK_TREES = [t for t in AXIS_TREES if not any(t.startswith(o + "/") for o in AXIS_TREES)]


def scan_filesystem(branches: dict[str, set[str]]) -> list[tuple[str, str]]:
    """실재 디렉토리가 축 문법을 어기는지 (WG/phase 디렉토리가 잘못된 분기 아래 생성)."""
    out: list[tuple[str, str]] = []
    for tree in _WALK_TREES:
        base = SCAN_ROOT / tree
        if not base.is_dir():
            continue
        def unreadable(exc):
            raise exc

        for dirpath, dirnames, _ in os.walk(base, onerror=unreadable):
            dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS]
            rel = str(Path(dirpath).relative_to(SCAN_ROOT))
            why = violates(rel, branches)
            if why:
                out.append((rel, why))
                dirnames[:] = []  # 하위는 같은 사유로 중복 보고하지 않는다
    return out


def composition_violation(
    segs: list[str | None], branches: dict[str, set[str]]
) -> tuple[str, str] | None:
    """합성 체인 세그먼트에서 축 문법 위반을 찾는다. (렌더된 경로, 사유)."""
    # WG/phase 세그먼트를 안 쓰면 축 문법의 대상이 아니다 (`ROOT / "logs" / "x.json"`).
    if not any(s and (WG_SEG.fullmatch(s) or PHASE_SEG.fullmatch(s)) for s in segs):
        return None
    for tree in AXIS_TREES:
        want = tree.split("/")
        for i in range(len(segs) - len(want)):
            if segs[i:i + len(want)] != want:
                continue
            nxt = segs[i + len(want)]
            if nxt is None:
                return None  # 변수 — 정적으로 분기를 알 수 없다. 단정하지 않는다.
            if nxt in branches.get(tree, set()) or partition_slot_ok(tree, segs[i + len(want):]):
                return None
            rendered = "/".join(s if s else "?" for s in segs[i:])
            return rendered, (
                f"{tree}/ 에 '{nxt}' 분기가 실재하지 않음 "
                f"(실재 분기: {sorted(branches.get(tree, set()))})"
            )
    return None


def scan_compositions(branches: dict[str, set[str]], parsed=None) -> list[tuple[str, int, str, str]]:
    """Python 경로 합성의 축 위반을 파일·행·경로·사유로 반환한다.

    문자열 검색으로 확인할 수 없는 `/` 합성과 모듈 경로 상수를 AST로 검사한다."""
    out: list[tuple[str, int, str, str]] = []
    for mod, rel in _parsed_sources() if parsed is None else parsed:
        consts = _module_consts(mod)
        seen: set[tuple[int, str]] = set()
        for node in _div_nodes(mod):
            hit = composition_violation(_div_chain(node, consts), branches)
            if not hit:
                continue
            rendered, why = hit
            if (node.lineno, rendered) in seen:
                continue
            seen.add((node.lineno, rendered))
            out.append((rel, node.lineno, rendered, why))
    return out


def nested_project_roots() -> list[str]:
    """루트 외부의 pyproject.toml이 선언하는 중첩 프로젝트 경로를 반환한다.

    소스 목록과 같은 git 파일 열거를 사용한다. 중첩 프로젝트의 경로 선언이 이
    저장소의 일반 분기를 잘못 허용하지 않도록 이후 소스 검사에서 제외한다."""
    res = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=SCAN_ROOT, capture_output=True, text=True, check=True,
    )
    roots = set()
    for f in filter(None, res.stdout.split("\0")):
        head, sep, name = f.rpartition("/")
        if name == "pyproject.toml" and sep:
            roots.add(head + "/")
    return sorted(roots)


_NESTED = nested_project_roots()


def source_files(*, require_present: bool = False) -> tuple[list[tuple[str, Path]], list[str]]:
    """검사 대상 텍스트와 디스크에 없는 목록 항목을 분리해 반환한다.

    중첩 프로젝트는 제외한다. require_present=True이면 디스크 부재를 오류로
    보고하고 기본 호출은 호출자가 판단할 수 있도록 부재 목록을 함께 반환한다."""
    res = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=SCAN_ROOT, capture_output=True, text=True, check=True,
    )
    named = [
        (f, SCAN_ROOT / f)
        for f in filter(None, res.stdout.split("\0"))
        if Path(f).suffix in SCAN_SUFFIXES
        and not any(f.startswith(r) for r in _NESTED)
    ]
    present = [(f, p) for f, p in named if p.is_file()]
    absent = [f for f, p in named if not p.is_file()]
    if require_present and absent:
        raise ValueError(f"디스크 부재 {len(absent)}건: {', '.join(absent)}")
    return present, absent


def memory_files() -> list[tuple[str, Path]]:
    """현재 저장소 경로에 대응하는 Claude 세션 메모리 텍스트를 반환한다.

    파일이 없으면 빈 목록을 반환하며 저장소 파일 검사와 별도로 사용한다."""
    if not MEMORY_DIR.is_dir():
        return []
    return [
        (f"memory/{p.relative_to(MEMORY_DIR)}", p)
        for p in sorted(MEMORY_DIR.rglob("*"))
        if p.is_file() and p.suffix in SCAN_SUFFIXES
    ]


_ART_INDENT = " \t\u2502\u251c\u2514\u2500|`+-"
# 트리 그림의 한 칸은 네 글자다 (`\u251c\u2500\u2500 ` \u00b7 `\u2502   `). 이 수는 임의로 고른 것이 아니라
# 그림들이 실제로 쓰는 들여쓰기 폭이고, 깊이는 이름이 시작하는 열에서 나온다.
_ART_STEP = 4
# 한 칸은 여러 세그먼트를 질 수 있다 (`\u2514\u2500\u2500 tsg/RAN/formal/`). 한 세그먼트만 받으면
# 그런 줄이 거절되고, 거절이 스택에 남으면 다음 줄이 이웃을 부모로 물려받는다.
_ART_NAME = re.compile(
    r"^[A-Za-z0-9_{}][A-Za-z0-9_{}\-.*]*(?:/[A-Za-z0-9_{}][A-Za-z0-9_{}\-.*]*)*/?$"
)
_ART_TAIL = re.compile(r"\s{2,}|#|\u2190|\u2192")


def reconstruct_tree_art(lines: list[str]) -> list[tuple[int, str]]:
    """들여쓰기와 조상 목록으로 디렉터리 트리 그림의 전체 경로를 복원한다.

    복원한 경로 전체가 REF_RE와 일치할 때만 반환한다. 빈 줄·잘못된 깊이·해석할
    수 없는 줄에서 조상 목록을 갱신해 이웃 항목을 부모로 오인하는 것을 방지한다.
    경로 위반의 최종 판정은 violates()가 수행한다."""
    out: list[tuple[int, str]] = []
    stack: list[str] = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line.strip():
            stack = []          # 빈 줄은 그림을 끊는다
            continue
        body = line.lstrip(_ART_INDENT)
        start = len(line) - len(body)
        body = _ART_TAIL.split(body, 1)[0].strip()
        depth = start // _ART_STEP
        if not body or not _ART_NAME.match(body):
            # 거절은 **그 깊이 아래**만 무효로 만든다. 그냥 넘어가면 다음 깊은
            # 줄이 이웃을 부모로 삼아 없는 경로를 지어내고, 통째로 비우면 주석
            # 한 줄이 그림의 나머지를 전부 날린다.
            stack = stack[:depth]
            continue
        name = body.strip("/")
        if start == 0:
            # 루트는 '/' 로 끝나는 줄만 — 파일 이름이 루트가 되면 안 된다.
            stack = [name] if body.endswith("/") else []
            continue
        if not stack or depth > len(stack):
            stack = []          # 계단이 끊기면 되세우지 않는다
            continue
        stack = stack[:depth] + [name]
        path = "/".join(stack)
        m = REF_RE.match(path)
        if m and m.group(0) == path:
            out.append((lineno, path))
    return out


def scan_refs(
    branches: dict[str, set[str]], files: list[tuple[str, Path]]
) -> list[tuple[str, int, str, str]]:
    """텍스트 안의 경로 포인터가 축 문법을 어기는지."""
    out: list[tuple[str, int, str, str]] = []
    baseline_rel = str(BASELINE.relative_to(SCAN_ROOT))
    for rel, path in files:
        # 자기참조 금지: baseline 은 동결된 ref 를 **적어 두는** 파일이다.
        # 스캔하면 동결이 곧바로 새 위반으로 되돌아온다.
        if rel == baseline_rel:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (UnicodeDecodeError, OSError) as exc:
            raise ValueError(f"포인터 본문 검사 실패 {rel}: {exc}") from exc
        lines = text.splitlines()
        seen: set[tuple[int, str]] = set()
        for lineno, line in enumerate(lines, start=1):
            for m in REF_RE.finditer(line):
                # 컨테이너 내부 mount target 은 호스트 축이 아니다
                if line[max(0, m.start() - 8):m.start()].endswith("file:///"):
                    continue
                ref = m.group(0).rstrip("./*")
                seen.add((lineno, ref))
                why = violates(ref, branches)
                if why:
                    out.append((rel, lineno, ref, why))
        # 트리 그림은 조각으로 그려져 REF_RE 에 잡히지 않는다. 되세워서 같은
        # 술어에 건다 — 이미 잡힌 줄은 두 번 세지 않는다.
        for lineno, ref in reconstruct_tree_art(lines):
            if (lineno, ref) in seen:
                continue
            seen.add((lineno, ref))
            why = violates(ref, branches)
            if why:
                out.append((rel, lineno, ref, why))
    return out


def key_of(rel: str, ref: str) -> str:
    """동결 키 — 줄번호는 뺀다 (편집으로 밀려도 동결이 풀리지 않게)."""
    return f"{rel}::{ref}"


def load_baseline() -> set[str]:
    if not BASELINE.exists():
        return set()
    value = json.loads(BASELINE.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("frozen"), list) or any(
        not isinstance(key, str) or not key for key in value["frozen"]
    ):
        raise ValueError("baseline은 frozen 문자열 목록을 가진 JSON 객체여야 함")
    return set(value["frozen"])


def ghost_branches(branches: dict[str, set[str]]) -> dict[str, list[str]]:
    """발견된 분기 목록 중 해당 경로에 디렉토리가 없는 이름을 트리별로 반환한다.

    분기 집합에는 선언에서 읽은 이름도 포함된다. 이 함수는 디렉토리 부재 목록만
    반환하며, 해당 이름을 경유하는 참조의 허용 여부는 변경하지 않는다."""
    out: dict[str, list[str]] = {}
    for tree, names in branches.items():
        absent = sorted(n for n in names if not (SCAN_ROOT / tree / n).is_dir())
        if absent:
            out[tree] = absent
    return out


def branches_or_die(parsed=None) -> dict[str, set[str]] | None:
    branches = discover_branches(parsed)
    if not branches:
        print("🔴 축 트리를 하나도 발견 못함 — 트리가 깨졌거나 검사기 결함")
        return None
    for tree, bs in branches.items():
        print(f"발견된 분기 {tree}/: {sorted(bs)}")
    ghosts = ghost_branches(branches)
    if ghosts:
        print("⚠️  선언만 있고 디렉토리는 부재 — 이 이름을 지나는 포인터는 사면된다:")
        for tree, names in sorted(ghosts.items()):
            print(f"     {tree}/: {names}")
    print()
    return branches


def run_memory_scan(branches: dict[str, set[str]] | None) -> int:
    """세션 메모리 경로를 참고용으로 검사한다.

    분기 정보를 얻지 못하면 종료 코드 1, 정상 검사를 마치면 위반 유무와 관계없이
    종료 코드 0을 반환한다. 위반 목록은 출력에 남긴다."""
    if branches is None:
        return 1
    files = memory_files()
    bad = scan_refs(branches, files)
    print(f"[memory] 파일 {len(files)}건 스캔 / 축 문법 위반 {len(bad)}건 (ADVISORY)")
    for rel, lineno, ref, why in bad:
        print(f"  ⚠️  {rel}:{lineno}\n       ref: {ref}\n       {why}")
    return 0


def _main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="위반 1건이라도 → exit 1")
    ap.add_argument("--freeze", action="store_true", help="현재 ref 위반을 baseline 으로 동결")
    ap.add_argument(
        "--target",
        choices=["repo", "memory"],
        default="repo",
        help="repo=버전관리 텍스트+디렉토리 실재 (BLOCKING) / memory=세션 memory 포인터 (ADVISORY)",
    )
    args = ap.parse_args()

    if args.freeze and args.target != "repo":
        # memory 동결 금지: 동결 키는 저장소에 커밋되는 baseline 에 적힌다. memory 에는
        # 커밋·푸시 금지 개인 파일이 있어, 동결이 곧 그 경로를 저장소에 박는 행위가 된다.
        print("🔴 --freeze 는 --target repo 에서만 쓸 수 있음 (memory 동결 = 개인 경로 커밋 위험)")
        return 1

    if args.target == "memory":
        return run_memory_scan(branches_or_die())

    # One inventory and AST snapshot serves both declaration learning and checks.
    src_files, src_absent = source_files(require_present=True)
    parsed = _parsed_sources(src_files)
    branches = branches_or_die(parsed)
    if branches is None:
        return 1

    fs_bad = scan_filesystem(branches)
    print(f"[1/3] 실재 디렉토리: 위반 {len(fs_bad)}건")
    for rel, why in fs_bad:
        print(f"  🔴 {rel}\n       {why}")

    comp_bad = scan_compositions(branches, parsed)
    print(f"\n[2/3] 코드 경로 합성: 위반 {len(comp_bad)}건")
    for rel, lineno, rendered, why in comp_bad:
        print(f"  🔴 {rel}:{lineno}\n       합성: {rendered}\n       {why}")

    print(f"\n모집단: 색인 {len(src_files) + len(src_absent)}건 "
          f"= 본문 검사 {len(src_files)}건 + 디스크 부재 {len(src_absent)}건")
    ref_bad = scan_refs(branches, src_files)

    if args.freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        keys = sorted({key_of(r, f) for r, _, f, _ in ref_bad})
        write_json_atomic(BASELINE, {"frozen": keys})
        print(f"\n동결: {len(keys)}건 → {BASELINE.relative_to(SCAN_ROOT)}")
        return 0

    frozen = load_baseline()
    live = [t for t in ref_bad if key_of(t[0], t[2]) not in frozen]
    print(
        f"\n[3/3] 경로 포인터: 위반 {len(ref_bad)}건 "
        f"(동결 {len(ref_bad) - len(live)}건 / 신규 {len(live)}건)"
    )
    for rel, lineno, ref, why in live:
        print(f"  🔴 {rel}:{lineno}\n       ref: {ref}\n       {why}")

    # 합성 위반은 동결 대상이 아니다. 동결은 옛 경로가 **서술 대상**인 기록을 위한
    # 것인데, 코드 합성은 서술이 아니라 프로그램이 실제로 여는 경로다.
    total = len(fs_bad) + len(comp_bad) + len(live)
    print(
        f"\n총 위반 {total}건 (디렉토리 {len(fs_bad)} / 코드 합성 {len(comp_bad)} "
        f"/ 신규 포인터 {len(live)})"
    )
    return 1 if (args.strict and total > 0) else 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"🔴 검사 오류: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
