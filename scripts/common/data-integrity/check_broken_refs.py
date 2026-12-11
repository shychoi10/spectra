#!/usr/bin/env python3
"""check_broken_refs.py — docs/memory/specs 내 깨진 path ref 자동 감지.

배경
----
디렉토리 재구조화 (예: `phase-9/tr-parser-RAN2/` → `phase-9/RAN2/tr-parser/`),
파일 이동/삭제 시 본문 markdown 안의 ``` `path/to/file` ``` 레퍼런스가 끊어진다.
수동 grep으로는 일부만 검출되어 누락이 발생하므로 자동화한다.

검출 대상
---------
- backtick으로 감싼 path 패턴: ``` `logs/...`, `scripts/...`, `docs/...`, `ontology/...` ```
- 저장소 경로 범주: logs / scripts / docs / ontology / tests / release_package / data / qdrant_data / vectordb

검출 제외 (의도된 부재)
----------------------
- "logs/phase-10/RAN3/" 같은 "디렉토리 부재" 명시 컨텍스트 (인접 단어로 자동 판정)
- 정규식/glob 패턴 (`*`, `{N}` 등 wildcard)

사용:
    python3 check_broken_refs.py                  # docs + memory 전수
    python3 check_broken_refs.py --target docs    # docs만
    python3 check_broken_refs.py --target memory  # memory만
    python3 check_broken_refs.py --strict         # broken ref 발견 시 exit 1

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: 2026-05-23 — Phase K 헤더 audit fields 보강.
LLM 호출: 0건 (정합 검증 / 데이터 무결성 검사 only).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_sources import current_location  # noqa: E402


def _resolve_memory_dir() -> Path:
    """Claude Code 프로젝트 memory 디렉토리. 슬러그는 프로젝트 경로에서 파생하므로
    워크스페이스 디렉토리명이 바뀌어도 따라간다(하드코딩 시 조용히 스캔 스킵)."""
    projects = Path.home() / ".claude" / "projects"
    slug = str(PROJECT_ROOT).replace("/", "-")
    candidates = [projects / slug / "memory"]
    # 리네임 진행 중일 수 있으므로 같은 부모의 다른 슬러그도 후보로 본다
    candidates += sorted(
        p / "memory"
        for p in projects.glob("-home-*-spec*")
        if (p / "memory").is_dir()
    )
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


MEMORY_DIR = _resolve_memory_dir()

_REF_BODY = (
    r"(?:logs|scripts|docs|ontology|tests|release_package|data|qdrant_data|vectordb)"
    r"/[A-Za-z0-9_./\-]+"
)

#: 백틱 한 쌍이 통째로 경로인 자리.
REF_PATTERN = re.compile(r"`(" + _REF_BODY + r")`")

#: 백틱 한 쌍 안의 아무 내용. 명령을 실은 자리를 이 안에서 다시 가른다.
_BACKTICK_SPAN = re.compile(r"`([^`\n]+)`")

#: 낱말 하나가 **통째로** 경로인가. 부분 일치를 쓰지 않는 이유는 아래 참조.
_REF_TOKEN = re.compile(r"^(" + _REF_BODY + r")$")

#: 명령 안에서 경로에 달라붙는 셸/산문 부호. 경로의 일부가 될 수 없는 것만 뗀다.
_TOKEN_LEAD = "('\"=<[{"
_TOKEN_TRAIL = ")'\"]},;:."


def extract_refs(line: str) -> list[tuple[str, int]]:
    """백틱 구간에서 저장소 경로와 해당 토큰의 끝 위치를 추출한다.

    구간 전체가 경로 형식이면 그대로 반환한다. 그 외에는 공백으로 나누고 각 토큰의
    주변 구두점을 제거한 뒤 경로 형식과 대조한다. 중괄호 자리표 등이 포함되어 형식에
    맞지 않는 토큰은 부분 경로로 잘라 반환하지 않는다."""
    out: list[tuple[str, int]] = []
    for span in _BACKTICK_SPAN.finditer(line):
        body, base = span.group(1), span.start(1)
        if _REF_TOKEN.match(body):
            out.append((body, span.end()))
            continue
        pos = 0
        for tok in body.split():
            i = body.index(tok, pos)
            pos = i + len(tok)
            cand = tok.lstrip(_TOKEN_LEAD).rstrip(_TOKEN_TRAIL)
            if cand and _REF_TOKEN.match(cand):
                out.append((cand, base + i + len(tok)))
    return out

# 부재 명시 키워드 — 인접 단어가 이런 단어이면 의도된 부재로 판정
ABSENT_KEYWORDS = (
    "부재", "없음", "missing", "없다", "비어",
    "empty", "안 했", "미실행", "미생성", "삭제",
    "정리됨", "제거됨", "deprecated", "removed",
    "개명", "이설",  # 트리 재편으로 위치가 바뀐 옛 경로 언급 (rename/relocation = 의도된 부재)
    # 과거-서술 표지 — 옛 경로가 문장의 **주어**(무엇이 틀렸었나)이고 독자가 따라갈
    # 포인터가 아닌 경우. 결함 서술은 옛 경로를 인용해야 서사가 성립하므로 부재가 정상.
    "구식", "구 경로", "존재하지 않", "해결됨",
    # 축 재편 기록 — "옛 축의 잔재"로 지목된 경로는 정의상 *사라져야 할* 쪽이다.
    # 이런 라인은 마이그레이션 이력(무엇이 있었나)이지 독자가 따라갈 포인터가 아니다.
    "잔재", "옛-축", "옛 축", "옛 경로", "옛 이름", "옛이름",
    # 부재 선언의 완료상 활용형 — "지금은 없어진 X", "사라진 X" 는 `없음`/`없다` 와
    # 같은 것을 말하지만 음절이 달라 위 어휘에 걸리지 않았다. 부재를 말하는 표기의
    # 형제를 빠뜨리면 같은 뜻의 줄이 표기 하나 차이로 STALE 로 불린다.
    "없어진", "없어졌", "없어짐", "사라진", "사라졌", "사라짐",
    # 층째 없앤 것을 말하는 표기 — 파일 하나가 아니라 디렉토리 한 겹이 사라질 때 쓴다.
    # `삭제`·`제거됨` 과 같은 것을 말하지만 음절이 겹치지 않아 위 어휘에 걸리지 않았다.
    "해체",
    # 과거 시점 표지 — "당시 표기/당시 실측/당시 이름"처럼 **그때의 상태**를 적는 줄.
    # 옛 경로를 인용해야 서사가 성립하므로 부재가 정상이고, 독자가 따라갈 포인터가
    # 아니다. 어간 하나로 두는 이유는 뒤에 붙는 말이 코퍼스에서 20형 넘게 갈리기
    # 때문이다(표기·실측·이름·값·명령 …) — 형태를 낱낱이 적으면 또 형제를 빠뜨린다.
    "당시",
    "1회 실행 후", "초기 실행 후", "1회 실행 시",
    "더 이상", "no longer",
    "실행 시 생성", "실행 후 생성", ".gitignore",  # runtime-generated artifact
)

# 예시/금지 패턴 키워드 — 실제 ref가 아닌 documentation example
EXAMPLE_KEYWORDS = (
    "예:", "예시", "예를", "예제", "example",
    "❌", "✅", "금지 패턴", "정답 패턴", "권장 패턴",
    "잘못된", "올바른", "before:", "after:",
    "parents[",
)


_SUPERSEDED_ARROW = re.compile(r"^\s*(?:→|->|⇒)")


def is_superseded_side(line: str, match_end: int) -> bool:
    """참조 직후가 _SUPERSEDED_ARROW 패턴에 맞으면 이전 경로 표기로 분류한다.

    이 함수는 뒤따르는 화살표와 대체 경로 표기만 검사한다. 대체 경로의 존재나
    실제 파일 이동 여부는 확인하지 않는다."""
    return bool(_SUPERSEDED_ARROW.match(line[match_end:]))


@lru_cache(maxsize=None)
def discovered_mirror_root(project_root: Path) -> Path | None:
    """공개 미러 작업트리를 디스크에서 발견한다(경로 리터럴 0건).

    미러 = 형제 디렉토리 아래 체크아웃된 별도 git 트리
    (`<parent>/<any>/<name>/.git`). 1순위 = 프로젝트와 같은 basename, 2순위 =
    그런 후보가 없을 때 **유일하게** 발견되는 basename 불일치 트리. 2순위가
    필요한 이유: 개발 저장소만 개명되고 미러 체크아웃은 공개 저장소 이름을
    유지하는 상태가 정상이므로, basename 일치만 요구하면 개명 직후 미러를
    잃는다. 어느 쪽도 경로 리터럴을 쓰지 않는다.
    미러에만 실재하는 경로(빌드 산출물 `release_package/` 등)를 가리키는
    포인터는 깨진 참조가 아니다.
    """
    parent = project_root.parent
    if not parent.is_dir():
        return None
    fallback: list[Path] = []
    for sibling in sorted(parent.iterdir()):
        if not sibling.is_dir() or sibling == project_root:
            continue
        same_name = sibling / project_root.name
        if (same_name / ".git").exists():
            return same_name
        try:
            children = sorted(sibling.iterdir())
        except (PermissionError, OSError):
            continue
        for candidate in children:
            if candidate.is_dir() and (candidate / ".git").exists():
                fallback.append(candidate)
    return fallback[0] if len(fallback) == 1 else None


def is_absent_context(line: str) -> bool:
    """해당 라인이 '부재/없음' 또는 '예시/금지' 컨텍스트인지 판정."""
    if any(kw in line.lower() for kw in ABSENT_KEYWORDS):
        return True
    if any(kw in line for kw in ABSENT_KEYWORDS):
        return True
    if any(kw in line for kw in EXAMPLE_KEYWORDS):
        return True
    return False


_TEMPLATE_TOKENS = (
    "YYYY", "MMDD", "HHMMSS",
    "{N}", "{WG}", "{P}",
)

# 축 식별자 형태 (3GPP TSG/WG ID: 대문자 약어 + 선택적 숫자 — RAN, RAN1 …).
# 형태만 규정하고 **어떤 ID가 실재하는지는 디스크에서 발견**한다 (인스턴스 리터럴 0건).
_AXIS_ID_SHAPE = re.compile(r"^[A-Z]{2,4}\d*$")

#: 축 어휘를 발견하러 들어갈 트리. 어느 트리인지만 고르고, 그 안의 **층 차례는
#: 적지 않는다** — 차례의 정본은 `axis.TREE_LAYOUT` 한 곳이다(§5.3).
_AXIS_VOCAB_TREES = ("docs", "scripts", "logs", "ontology_output", "ontology_config")


def _vocab_walk(node: Path, segs: tuple[str, ...], i: int, stop: int,
                ids: set[str], tracks: set[str]) -> None:
    """선언된 세그먼트 순서로 하위 디렉터리를 조회해 축 식별자와 track 이름을 수집한다."""
    if i > stop:
        return
    seg = segs[i]
    children = [c for c in node.iterdir() if c.is_dir()]
    for child in children:
        if seg.startswith("="):
            if child.name != seg[1:]:
                continue
        elif seg == "tsg":
            if not _AXIS_ID_SHAPE.match(child.name):
                continue
            ids.add(child.name)
        elif seg == "track":
            tracks.add(child.name)
        elif seg == "wg":
            if _AXIS_ID_SHAPE.match(child.name):
                ids.add(child.name)
        _vocab_walk(child, segs, i + 1, stop, ids, tracks)


@lru_cache(maxsize=None)
def discovered_axis_vocab(project_root: Path) -> tuple[frozenset[str], frozenset[str]]:
    """axis.TREE_LAYOUT 순서로 디렉터리를 조회해 (TSG·WG 식별자 집합, track 집합)을 반환한다.

    TSG와 WG의 위치는 선언된 세그먼트 순서를 사용한다. 대상 디렉터리가 없으면
    건너뛰며, 빈 결과의 처리는 assert_axis_vocab_populated에서 확인한다."""
    ids: set[str] = set()
    tracks: set[str] = set()
    for key in _AXIS_VOCAB_TREES:
        base_rel, segs = axis.TREE_LAYOUT[key]
        if "wg" not in segs:
            continue
        base = project_root / base_rel
        if not base.is_dir():
            continue
        _vocab_walk(base, segs, 0, segs.index("wg"), ids, tracks)
    return frozenset(ids), frozenset(tracks)


def assert_axis_vocab_populated(project_root: Path) -> str | None:
    """축 식별자나 track 집합이 비면 진단 문자열을 반환하고, 둘 다 있으면 None을 반환한다.

    빈 어휘로 가정 경로 검사를 수행하면 대상을 찾지 못하므로 조회 상태를 먼저 확인한다."""
    ids, tracks = discovered_axis_vocab(project_root)
    if not ids or not tracks:
        return (
            f"축 어휘가 비었다(식별자 {len(ids)} · track {len(tracks)}). "
            "`axis.TREE_LAYOUT` 이 선언한 층 차례와 디스크가 어긋난 것이므로, "
            f"「가정 경로 0 건」 으로 읽지 말 것."
        )
    return None


@lru_cache(maxsize=None)
def declared_doc_types() -> frozenset[str]:
    """트리마다 선언된 문서종류를 모은다. 목록을 여기 적지 않는다(§5.3)."""
    out: set[str] = set()
    for types in axis.DOC_TYPES_BY_TREE.values():
        out.update(types)
    for types in axis.DOC_TYPES_BY_TRACK.values():
        out.update(types)
    return frozenset(out)


def is_hypothetical_axis_ref(ref: str, vocab: tuple[frozenset[str], frozenset[str]]) -> bool:
    """경로의 track 인접 세그먼트가 미도입 축 식별자인지 검사한다.

    조회한 실제 TSG·WG 이름과 문서 종류 선언을 사용한다. 알려진 WG와 TS·TR·CR 같은
    문서 종류는 가정 축으로 분류하지 않는다. 파일 존재 여부는 호출부에서 확인한다."""
    ids, tracks = vocab
    doc_types = declared_doc_types()
    segs = ref.split("/")
    for i, seg in enumerate(segs):
        if seg not in tracks:
            continue
        for j in (i - 1, i + 1):  # {TSG}/{track}/{WG}
            if 0 <= j < len(segs):
                cand = segs[j]
                if cand in doc_types:
                    continue
                if _AXIS_ID_SHAPE.match(cand) and cand not in ids:
                    return True
    return False


def has_wildcard(ref: str) -> bool:
    """글로브/플레이스홀더/템플릿 패턴 포함 여부."""
    if any(ch in ref for ch in "*?{}<>") or "..." in ref:
        return True
    if any(tok in ref for tok in _TEMPLATE_TOKENS):
        return True
    return False


_TABLE_ROW = re.compile(r"^\s*\|")


def is_superseded_table_cell(line: str, match_end: int, project_root: Path) -> bool:
    """표 행의 현재 셀 뒤쪽에 존재하는 대체 경로가 있으면 True를 반환한다.

    뒤쪽 셀의 경로 참조 중 glob은 제외한다. 파일 존재 조회 오류는 해당 후보를
    건너뛰며, 존재하는 경로가 없으면 False를 반환한다."""
    if not _TABLE_ROW.match(line):
        return False
    rest = line[match_end:]
    if "|" not in rest:
        return False            # 마지막 칸 = 대체된 쪽이 아니다
    tail = rest.split("|", 1)[1]
    for m in REF_PATTERN.finditer(tail):
        ref = m.group(1)
        if has_wildcard(ref):
            continue
        try:
            if (project_root / ref).exists():
                return True
        except (PermissionError, OSError):
            continue
    return False


def scan_dir(
    target_dir: Path, project_root: Path
) -> list[tuple[Path, int, str, bool]]:
    """대상 디렉토리의 Markdown을 스캔하며 fenced code block은 제외한다."""
    if not target_dir.is_dir():
        raise NotADirectoryError(f"Markdown scan directory is unavailable: {target_dir}")
    def walk_error(error: OSError) -> None:
        raise error
    markdown = [Path(directory) / name
                for directory, _, names in os.walk(target_dir, onerror=walk_error)
                for name in names if name.endswith(".md")]
    broken: list[tuple[Path, int, str, bool]] = []
    for md in sorted(markdown):
        content = md.read_text(encoding="utf-8")

        fence_char, fence_width = "", 0
        for line_no, line in enumerate(content.splitlines(), 1):
            marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
            if fence_char:
                if (marker and marker[1][0] == fence_char
                        and len(marker[1]) >= fence_width and not marker[2].strip()):
                    fence_char, fence_width = "", 0
                continue  # 코드 블록 내부의 path는 example로 간주 (실 ref 아님)
            if marker and (marker[1][0] != "`" or "`" not in marker[2]):
                fence_char, fence_width = marker[1][0], len(marker[1])
                continue
            for ref, ref_end in extract_refs(line):
                if has_wildcard(ref):
                    continue
                absent = is_absent_context(line)
                if is_superseded_side(line, ref_end):
                    continue
                if is_superseded_table_cell(line, ref_end, project_root):
                    continue
                # 보존 문서는 제출 당시 좌표를 적는다 — 옮긴 트랙은 현재 위치로 읽는다.
                target = project_root / current_location(ref)
                exists = target.exists()
                if not exists:
                    mirror = discovered_mirror_root(project_root)
                    if mirror is not None and (mirror / ref).exists():
                        continue  # 미러 트리에서 해소되는 포인터 (release_package 등)
                    broken.append((md, line_no, ref, absent))
    return broken


# 카테고리 분류 키워드 — 본문 컨텍스트 + ref 패턴 기반
_FUTURE_PATH_PATTERNS = (
    "spectra.ttl",          # 논문 공개용 별칭 ttl (paper/release 미완)
    "spectra.html",         # 논문 웹페이지 (미완)
    "TUTORIAL.md",          # 미작성
    "index.html",           # 미작성
    "validate_asn1_retrieval.py",  # spec V2 미적용
    "p7_completion_gate.py",       # 미작성 (P7 V2 spec ref)
    "sync_to_public.sh",           # 공개 sync (정책 미정)
    "cq_cheats_audit.py",          # 신설 권고
    "schema_consistency_check.py", # 신설 권고
    "lessons_learned.md",  # 잘못된 단계 — 정리 시 위치 변경
    # CQ workflow 관련 미작성 산출물
    "cq_validation_report.md",
    "modem_workflow_cq_sets.json",
    "new_algorithm_workflow_cq_report.md",
    "source_verification_report.md",
    # logs/common 아래 미생성 dir
    "logs/common/spec_inspection",
    "logs/common/audit",
    "logs/common/stale_baseline_audit",
    "logs/common/verification/independent",
    # 기타 미생성/임시 ref
    "cq_test_dataset.backup_circular.json",
)

_FUTURE_DOC_PATTERNS = (
    "docs/publication/paper/",
    "docs/publication/release-notes/",
    "public_release_tracker",
    "session_handoff",
    "paper_changelog",
)

# PLAN: 재편/개선 계획서. 계획서가 적는 경로는 "지금 거기 있다"는 주장이 아니다 —
# 실행 전에는 목표 상태를 미리 가리키고, 실행이 끝난 뒤에는 무엇이 어디서 어디로
# 옮겨졌는지의 출발지를 남긴다. 두 방향 모두 부재가 정상이므로 STALE(즉시 정리)로
# 부르면 기록을 지우라는 말이 된다.
#
# 판정은 폴더가 아니라 파일로 내린다. 폴더에는 계획서가 아닌 자료도 놓이는데
# (`orphan_detection_guide.md` 처럼) 폴더째 면제하면 그 자리가 깨진 ref 를 숨기는
# 통로가 된다. 계획서는 이름으로 스스로를 밝힌다 — `*-plan.md`.
#
# 계획서 자리가 **어디인가**는 여기서 정하지 않는다. 축의 종류 층을 선언하는 자리는
# `axis.KINDS_BY_PATH` 한 곳이고, 그 선언에서 `improvement-plans` 를 가진 축을 읽어
# 온다. 리터럴로 적으면 자리가 늘거나 옮겨질 때 이 게이트만 옛 자리를 붙들어,
# 계획서 본문의 이설 기록이 통째로 STALE 로 뒤집힌다.
_PLAN_KIND = "improvement-plans"
_PLAN_DOC_SUFFIX = "-plan.md"


@lru_cache(maxsize=1)
def plan_doc_dirs() -> tuple[str, ...]:
    """선언된 계획서 자리 — `axis.KINDS_BY_PATH` 가 정본."""
    return tuple(
        f"docs/{axis_path}/{_PLAN_KIND}/"
        for axis_path, kinds in axis.KINDS_BY_PATH.items()
        if _PLAN_KIND in kinds
    )


def is_plan_doc(source_doc: Path) -> bool:
    """계획서인가 — 선언된 계획서 자리에 있고 이름이 계획서인 것만."""
    src = str(source_doc).replace("\\", "/")
    return source_doc.name.endswith(_PLAN_DOC_SUFFIX) and any(
        d in src for d in plan_doc_dirs()
    )


# HISTORY: cycle 진행 로그가 의도적으로 삭제된 디렉토리/스크립트를 참조하는 경우.
# 자료 자체는 history 보존 목적이므로 STALE 처리 대상 아님 (false alarm 방지).
# 패턴: cycle-{NN}-*/evolution-validation.md 또는 cycle-{NN}-*/defect-fix-log.md 의 본문 ref.
#
# 트랙 이름이 아니라 자리로 가른다. 한 트랙의 경로 리터럴로 적으면 같은 성질의
# 형제 트랙(`feature-planning/flywheel/cycles/fp-cycle-…`)이 빠지고, 그 자리의
# 기록은 "즉시 정리 대상"으로 불린다 — 지우면 기록이 깨지는데도.
_HISTORY_DOC_PATTERNS = (
    "flywheel/cycles/",
)

# 기록물은 cycle 로그만이 아니다. 「그때 무엇이 있었는가」를 적는 자리는 모두 같은 성질을
# 가진다 — **대상이 지금 없다는 것은 결함이 아니라 그 기록의 내용**이고, 고치는 것은
# 기록을 사실과 다르게 만드는 일이다. 그래서 STALE(즉시 정리)로 부르면 안 된다.
#
# cycle 자리와 같은 규율로 가른다: 트랙 이름이 아니라 **선언된 자리**로 고르고, 자리 안에서
# 다시 **파일로** 판정한다(자리째 면제하면 그 자리가 깨진 ref 를 숨기는 통로가 된다).
# 자리의 정본은 계획서와 같은 `axis.KINDS_BY_PATH` 다.
#
#   baselines — `baseline_snapshot_*` 만. 같은 자리의 `*_baseline.json` 은 게이트가 지금
#               읽는 살아 있는 기대값이라 기록물이 아니다.
#   cases     — **닫힌** 케이스만. 판별식은 이름이 아니라 실물이다: 곁에 산출물
#               (`01_spectra_answer.md`)이 있으면 그 폴더의 파일은 지시가 아니라 그 답을
#               만든 입력·경로의 기록이고, 손대면 CLAUDE.md §0.6 이 지키는 생성 경로가
#               실제와 달라진다(= 위조). 아직 답이 없는 케이스 폴더는 면제하지 않는다.
_RECORD_KINDS = ("baselines", "cases")
_SNAPSHOT_PREFIX = "baseline_snapshot_"
_CLOSED_CASE_ARTIFACT = "01_spectra_answer.md"


@lru_cache(maxsize=1)
def record_dirs() -> tuple[tuple[str, str], ...]:
    """선언된 기록물 자리 — `axis.KINDS_BY_PATH` 가 정본. (자리, 종류) 쌍."""
    return tuple(
        (f"docs/{axis_path}/{kind}/", kind)
        for axis_path, kinds in axis.KINDS_BY_PATH.items()
        for kind in _RECORD_KINDS
        if kind in kinds
    )


def is_record_doc(source_doc: Path) -> bool:
    """기록물인가 — 선언된 자리에 있고, 그 종류의 판별식을 만족하는 파일만."""
    src = str(source_doc).replace("\\", "/")
    for place, kind in record_dirs():
        if place not in src:
            continue
        if kind == "baselines":
            if source_doc.name.startswith(_SNAPSHOT_PREFIX):
                return True
        elif kind == "cases":
            if (source_doc.parent / _CLOSED_CASE_ARTIFACT).exists():
                return True
    return False


def categorize_ref(ref: str, source_doc: Path) -> str:
    """broken ref를 HISTORY / FUTURE / EXPECTED_OUTPUT / STALE 카테고리로 분류."""
    src_str = str(source_doc).replace("\\", "/")
    # 0) HISTORY: cycle 진행 로그가 의도적으로 삭제된 자료를 참조 (HISTORY NOTE 명시 영역).
    #    cycle-01/02의 evolution-validation.md 등이 spectra_v4/v5 폴더 (cleanup 시 삭제됨) 참조.
    #    자료 자체가 history 보존 의도이므로 fix 대상 아님.
    if any(p in src_str for p in _HISTORY_DOC_PATTERNS):
        return "HISTORY"
    # 0a) HISTORY: 그때의 상태를 적은 기록물 (baseline 스냅샷 · 닫힌 답변 케이스).
    #     대상의 부재가 기록의 내용이므로 고치는 것이 곧 기록 훼손이다.
    if is_record_doc(source_doc):
        return "HISTORY"
    # 0b) PLAN: 계획서 본문의 경로 참조 (실행 전=목표, 실행 후=이동 출발지).
    if is_plan_doc(source_doc):
        return "PLAN"
    # 1) 미래 작성 예정 자료 (paper / release 산출물)
    if any(p in ref for p in _FUTURE_PATH_PATTERNS):
        return "FUTURE"
    # 1b) 미도입 TSG/WG 를 쓰는 확장 예시 (실재 ID 집합은 디스크에서 발견)
    if is_hypothetical_axis_ref(ref, discovered_axis_vocab(PROJECT_ROOT)):
        return "FUTURE"
    # 2) 미래 작성 source doc 안에서 self-reference (논문 + release 트래커)
    if any(p in src_str for p in _FUTURE_DOC_PATTERNS):
        return "FUTURE"
    # 3) step-by-step 가이드 안에서 .gitignore 대상 경로 ref
    #    - 가이드는 스크립트 실행 결과 path를 명시 (실행 전엔 부재 = 정상)
    #    - logs/, data/는 .gitignore 대상이므로 repo에는 없는 게 정상
    #    - 패턴: step{N}_*.md (RAN별 step) + step-{N}-*.md (옛 kebab) + step_{N}_*.md (새 snake)
    is_step_guide = bool(
        re.match(r".*step[-_]?\d+[-_].*\.md$", source_doc.name)
    )
    #: 🔴 「step 이 만들 산출」은 **가리켜진 경로**의 성질이지 담은 파일 이름의 성질이
    #: 아니다. 이름만 보면 같은 산출을 phase README 나 design-spec 이 적었을 때 STALE 로
    #: 뒤집히고, 게이트가 **참인 줄을 지우라고** 요구한다 — 그 자리들은 step 산출을 색인
    #: 하는 것이 제 일이라 정상이다. 그래서 같은 phase 트리 안의 문서를 같은 모집단으로
    #: 둔다. 위 주석이 이미 근거를 적었다 — `logs/`·`data/` 는 .gitignore 대상이므로
    #: 클론한 자리에서 부재가 정상이고, 부재를 「있어야 하는데 없다」로 읽을 근거가 없다.
    in_phase_tree = any(
        re.fullmatch(r"phase-\d+", seg) for seg in source_doc.parts
    )
    if (is_step_guide or in_phase_tree) and (
        ref.startswith("logs/") or ref.startswith("data/")
    ):
        return "EXPECTED_OUTPUT"
    # 4) 그 외는 STALE (실제로 정리 대상)
    return "STALE"


def format_report(
    broken: list[tuple[Path, int, str, bool]], project_root: Path
) -> tuple[str, dict[str, int]]:
    counts = {
        "FUTURE": 0,
        "STALE": 0,
        "EXPECTED_OUTPUT": 0,
        "HISTORY": 0,
        "PLAN": 0,
        "ABSENT_CONTEXT": 0,
    }
    if not broken:
        return "✅ broken refs: 0건", counts

    by_cat: dict[str, list[tuple[Path, int, str]]] = {
        "STALE": [],
        "FUTURE": [],
        "EXPECTED_OUTPUT": [],
        "HISTORY": [],
        "PLAN": [],
        "ABSENT_CONTEXT": [],
    }
    for path, ln, ref, absent in broken:
        # 부재 선언은 줄 단위로 걸린다 — 그 줄에 실린 다른 ref 까지 함께 면제된다.
        # 면제를 없애면 정상 서술이 red 가 되고, 조용히 버리면 그 줄에 섞여 든 진짜
        # stale 이 영영 보이지 않는다. 그래서 버리지 않고 별도 표지로 세어 둔다.
        cat = "ABSENT_CONTEXT" if absent else categorize_ref(ref, path)
        by_cat[cat].append((path, ln, ref))
        counts[cat] += 1

    lines = [
        f"broken refs: STALE={counts['STALE']}건, EXPECTED_OUTPUT={counts['EXPECTED_OUTPUT']}건, "
        f"FUTURE={counts['FUTURE']}건, HISTORY={counts['HISTORY']}건, "
        f"PLAN={counts['PLAN']}건, ABSENT_CONTEXT={counts['ABSENT_CONTEXT']}건 "
        f"(총 {len(broken)}건)"
    ]

    if by_cat["STALE"]:
        lines.append("")
        lines.append(f"🔴 STALE ({counts['STALE']}건) — 즉시 정리 대상:")
        for path, ln, ref in by_cat["STALE"]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")

    if by_cat["EXPECTED_OUTPUT"]:
        lines.append("")
        lines.append(
            f"📤 EXPECTED_OUTPUT ({counts['EXPECTED_OUTPUT']}건) — "
            f"step 가이드의 스크립트 출력 경로 (실행 전엔 부재가 정상, logs/는 .gitignore):"
        )
        for path, ln, ref in by_cat["EXPECTED_OUTPUT"][:5]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")
        if counts["EXPECTED_OUTPUT"] > 5:
            lines.append(f"  ... +{counts['EXPECTED_OUTPUT'] - 5}건 더")

    if by_cat["FUTURE"]:
        lines.append("")
        lines.append(f"⏳ FUTURE ({counts['FUTURE']}건) — 작성 예정 자료, 정리 보류:")
        for path, ln, ref in by_cat["FUTURE"][:10]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")
        if counts["FUTURE"] > 10:
            lines.append(f"  ... +{counts['FUTURE'] - 10}건 더")

    if by_cat["HISTORY"]:
        lines.append("")
        lines.append(
            f"📜 HISTORY ({counts['HISTORY']}건) — cycle 진행 로그의 의도된 history 참조 (HISTORY NOTE 보존):"
        )
        for path, ln, ref in by_cat["HISTORY"][:5]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")
        if counts["HISTORY"] > 5:
            lines.append(f"  ... +{counts['HISTORY'] - 5}건 더")

    if by_cat["PLAN"]:
        lines.append("")
        lines.append(
            f"🗺️  PLAN ({counts['PLAN']}건) — 계획서의 경로 참조 "
            f"(실행 전=목표 상태 · 실행 후=이동 출발지, 부재가 정상):"
        )
        for path, ln, ref in by_cat["PLAN"][:5]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")
        if counts["PLAN"] > 5:
            lines.append(f"  ... +{counts['PLAN'] - 5}건 더")

    if by_cat["ABSENT_CONTEXT"]:
        lines.append("")
        lines.append(
            f"🔇 ABSENT_CONTEXT ({counts['ABSENT_CONTEXT']}건) — 부재/예시를 선언한 줄에 "
            f"실린 ref (면제, 차단 아님 · 줄 단위라 무관한 ref 도 함께 실린다):"
        )
        for path, ln, ref in by_cat["ABSENT_CONTEXT"][:5]:
            try:
                rel = path.relative_to(project_root)
            except ValueError:
                rel = path
            lines.append(f"  {rel}:{ln} → {ref}")
        if counts["ABSENT_CONTEXT"] > 5:
            lines.append(f"  ... +{counts['ABSENT_CONTEXT'] - 5}건 더")

    return "\n".join(lines), counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--target",
        choices=["docs", "memory", "both"],
        default="both",
        help="검사 대상 (default: both)",
    )
    ap.add_argument(
        "--strict",
        action="store_true",
        help="STALE broken ref 발견 시 exit 1 (FUTURE는 무시)",
    )
    ap.add_argument(
        "--include-plan",
        action="store_true",
        help="--strict와 함께 사용 시 PLAN도 포함하여 exit 1 (계획서 정리 시)",
    )
    ap.add_argument(
        "--include-future",
        action="store_true",
        help="--strict와 함께 사용 시 FUTURE도 포함하여 exit 1 (paper 작성 완료 후 권장)",
    )
    args = ap.parse_args()
    try:
        return _run(args)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"🔴 참조 검사 입력 오류: {error}")
        return 2


def _run(args: argparse.Namespace) -> int:

    # 면제 술어가 쓰는 축 어휘가 비면 이 검사는 재지 않으면서 통과한다.
    # 그 상태는 통과가 아니라 고장이므로 스캔에 들어가기 전에 멈춘다.
    vocab_defect = assert_axis_vocab_populated(PROJECT_ROOT)
    if vocab_defect is not None:
        print(f"🔴 축 어휘 고장 {vocab_defect}")
        return 2

    total_counts = {
        "STALE": 0,
        "FUTURE": 0,
        "EXPECTED_OUTPUT": 0,
        "HISTORY": 0,
        "PLAN": 0,
        "ABSENT_CONTEXT": 0,
    }

    if args.target in ("docs", "both"):
        docs_dir = PROJECT_ROOT / "docs"
        print(f"[scan] docs/ ...")
        broken = scan_dir(docs_dir, PROJECT_ROOT)
        report, counts = format_report(broken, PROJECT_ROOT)
        for k in total_counts:
            total_counts[k] += counts.get(k, 0)
        print(report)
        print()

    if args.target in ("memory", "both"):
        if MEMORY_DIR.exists():
            print(f"[scan] memory/ ...")
            broken = scan_dir(MEMORY_DIR, PROJECT_ROOT)
            report, counts = format_report(broken, PROJECT_ROOT)
            for k in total_counts:
                total_counts[k] += counts.get(k, 0)
            print(report)
            print()
        else:
            if args.target == "memory":
                raise NotADirectoryError(f"Requested memory directory is unavailable: {MEMORY_DIR}")
            print(f"⚠️  memory dir not found: {MEMORY_DIR}")

    print("=" * 60)
    print(
        f"총 broken refs {sum(total_counts.values())}건: "
        f"STALE={total_counts['STALE']} (즉시 정리), "
        f"EXPECTED_OUTPUT={total_counts['EXPECTED_OUTPUT']} (스크립트 실행 결과 경로), "
        f"FUTURE={total_counts['FUTURE']} (작성 예정 자료), "
        f"HISTORY={total_counts['HISTORY']} (의도된 history 참조), "
        f"PLAN={total_counts['PLAN']} (계획서 경로), "
        f"ABSENT_CONTEXT={total_counts['ABSENT_CONTEXT']} (부재/예시 선언 줄, 면제)"
    )
    print("=" * 60)

    if args.strict:
        threshold = total_counts["STALE"]
        if args.include_future:
            threshold += total_counts["FUTURE"]
        if args.include_plan:
            threshold += total_counts["PLAN"]
        if threshold > 0:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
