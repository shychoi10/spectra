#!/usr/bin/env python3
"""check_track_vocabulary_leak.py — 구축 문서의 발표 트랙 참조를 검사한다.

Spec: CLAUDE.md §0.7(변경 이력 구간) · 아래 검사 정의와 허용 술어.
Ontology: 해당 없음 (문서 lint).
Cycle: F-track-vocab-leak — 트랙 분리 규칙을 문서·코드·입력 검사로 구현한다.
LLM 호출: 0건 (정규식 · 구조 술어 기반 문서 검사).
사용: python3 scripts/common/data-integrity/check_track_vocabulary_leak.py --selftest

검사 목적
---------
구축 계약의 정의와 발표 자료의 출처 참조를 구분한다. 발표용 산출물에서 얻은
수치에는 해당 경로를 출처로 남기고, 구축 과업·방법·실행 절차는 구축 계약에 적는다.
검사기는 아래 어휘·경로·구조 조건을 판정한다. 참조의 의미나 의존 관계 전체를
추론하는 검사는 아니다.

검사 정의
---------
  V-01 (BLOCKING) VENUE가 인식하는 대문자 학회·트랙 표기가 나온다.
       같은 줄의 발표 경로와 트리 설명 등 아래 허용 조건을 적용한다.
  V-02 (BLOCKING) publication/ 아래 파일을 가리킨다. PUB_FILE_EXT가 인식하는
       확장자만 검사하며 README.md, 출처 마커, logs/**/*.md에는 허용 조건이 있다.
  V-03 (BLOCKING) P#와 L###가 같은 문장에 있거나, P#와 PATENT_WORD가 인식하는
       특허 표기가 같은 문장에 있다. Spec 요구사항 ID는 제외한다.
       logs/**/*.md에서는 P#·L### 조합만 검사한다.
  V-04 (BLOCKING) AUTHORITY가 인식하는 표현과 publication/ 내부 경로가 같은
       문장에 있다. 출처 마커와 active 입력 여부를 함께 판정한다.
  V-05 (BLOCKING) 발표 트리에만 있는 .md 파일 이름이 경로 없이 나오고, 같은
       문장에 L### 또는 AUTHORITY 표현이 있다. 이름 집합은 실행 시점에
       발표 트리와 검사 대상 트리를 비교해 구한다.

허용 조건
---------
  A1 publication/ 경로가 있는 줄과 트리 설명은 V-01에서 제외한다.
  A2 publication/을 최상위로 둔 트리 그림의 하위 항목은 제외한다.
  A3 변경 이력·Changelog·History·부록 섹션은 기록으로 분류한다.
  A4 docs/common/baselines/와 docs/capability/answer/evaluation/은
     RECORD_ROOTS에 등록된 기록 디렉토리다.
  A5 이 검사기 자체는 __file__에서 얻은 상대경로로 제외한다.
  A6 이름에 ALLOW·EXEMPT·WHITELIST·SKIP·IGNORE·EXCLUDE·ADVISORY를 담은
     컬렉션 선언을 경로 제외 목록으로 분류한다.
  B1 `영수증`·`산출물 출처`·`provenance` 문구는 V-02·V-05의 출처 조건이다.
     V-04도 문장별 출처 마커를 확인하며 active 입력에는 별도 조건을 적용한다.
  B2 V-02는 README.md 파일 참조를 제외한다.
  B3 JSON은 검증된 관찰 구조의 출처 leaf만 분리한다. active 입력, 나머지
     형제 필드, 불일치 사본과 알 수 없는 구조는 원문 검사한다. 과거 캡처·완료
     기록·보존 조사는 기록 인용으로 분류하며 과거 판단의 진실성을 인증하지 않는다.
  B4 임시 unittest 저장소의 검증된 local writer로 전달되는 문자열과, checker의
     거부를 직접 단언하는 정해진 반례 입력을 fixture로 분리한다. 추가 사용·재바인딩,
     실제 명령에도 쓰이는 값과 검증되지 않은 writer·root는 원문 검사한다.
  B5 크기·전체 SHA·strict Base64·PNG container/CRC/EOF를 확인한 이미지의
     raw_base64 토큰만 분리한다. 메타데이터·형제 필드는 원문 검사한다.
  A7 트랙 분리 안내와 실제 경로 registry의 대소문자 alias 설명은 V-01에서
     트리 설명으로 분류한다. V-02·V-04에는 이 조건을 적용하지 않는다.
  B6 실제 capture/Git 원문과 전체 SHA·bytes·lines·path codec이 일치하는 저장
     사본의 원문 제목·module docstring·generator ID만 인용 leaf로 분리한다.
     바뀐 사본과 바깥 명령은 원문 검사한다. 저장 이름만으로 제외하지 않는다.

검사 범위와 판정 단위
--------------------
① K2/K3, Task 1~4, P7-V*/P7-CQ*, P1~P7, Phase 7 자체는 V-01의
   트랙 어휘가 아니다. 발표 문서 경로를 함께 인용하면 해당 경로 규칙을 적용한다.
② 소문자 트랙 디렉토리 이름은 VENUE의 학회 표기 검사 대상이 아니다.
③ SCOPE가 정한 docs·scripts·logs의 구축·역량·공용 트리에서 SCOPE_EXT의
   .md·.py·.sh·.json을 검사한다. publication 트리와 logs/publication은 범위 밖이다.
   기록 디렉토리는 RECORD_ROOTS로 구분한다.
④ .py·.sh의 산문 구간은 삼중따옴표 짝으로 구분한다. 그 밖의 # 주석은
   기록 섹션 헤딩으로 처리하지 않는다. 문자열 속 삼중따옴표도 이 판정에 영향을 준다.
⑤ V-03·V-04·V-05는 각 줄을 마침표·물음표·느낌표 뒤 공백에서 분할해 검사한다.
   서로 다른 줄의 토큰을 결합하지 않으며 구분 기호가 없는 같은 줄은 함께 판정한다.
⑥ V-05는 발표 트리에만 있는 이름과 문장 내 줄 번호·권위 표현을 함께 검사한다.
   구축 트리에도 있는 이름과 dir/{a.md,b.json}처럼 디렉토리가 붙은 원소는 제외한다.

사용:
  python3 scripts/common/data-integrity/check_track_vocabulary_leak.py            # 보고 (입력 오류 시 exit 1)
  python3 scripts/common/data-integrity/check_track_vocabulary_leak.py --strict   # 위반 1건+ → exit 1
  python3 scripts/common/data-integrity/check_track_vocabulary_leak.py --selftest  # 합성 회귀 검사
"""
from __future__ import annotations

__version__ = "1.4.0"

import argparse
import ast
import base64
import bisect
from functools import lru_cache
import hashlib
import importlib.util
from datetime import datetime
import json
import re
import subprocess
import sys
import zlib
from pathlib import Path

# Load the sibling without changing sys.path; file-location imports remain valid.
_fixture_spec = importlib.util.spec_from_file_location(
    "_track_vocabulary_python_fixtures",
    Path(__file__).resolve().with_name("track_vocabulary_python_fixtures.py"))
_python_fixtures = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(_python_fixtures)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 구축·역량·공용 문서와 코드, JSON 입력을 검사한다. logs에도 phase 입력과
# 프로브 코드가 있으므로 포함하고, 기록 디렉토리는 RECORD_ROOTS로 구분한다.
# publication 트리와 logs/publication은 SCOPE에 포함하지 않는다.
SCOPE = (
    "docs/tsg", "docs/common", "docs/capability", "docs/README.md",
    "scripts/tsg", "scripts/common", "scripts/capability", "scripts/README.md",
    "logs/tsg", "logs/common", "logs/capability",
)
# JSON 산문 필드도 검사한다. 파일 이름으로 덤프를 제외하지 않으며,
# 규칙에 필요한 어휘가 없는 파일은 PREGATE에서 건너뛴다.
SCOPE_EXT = ("*.md", "*.py", "*.sh", "*.json")
PRUNE = ("__pycache__", ".venv", ".git")

# A4 — 과거 평가·기준선을 보존하는 기록 디렉토리(§0.7 기록물 예외).
RECORD_ROOTS = (
    "docs/common/baselines/",
    "docs/capability/answer/evaluation/",
)

# V-01 — 발표 트랙 고유 이름. 대문자 표기만 본다(소문자는 실재 디렉토리 이름).
# ACL은 Access Control List와 표기가 같아 토큰 경계로 학회 이름과 구분할 수
# 없으므로 VENUE에 포함하지 않는다.
# HTTP field names are case-insensitive: the complete WWW-Authenticate token
# names an authentication header. A separate WWW or an extended/fragmented
# spelling still reaches the venue check; the surrounding prose stays live.
# Both field-name boundaries follow RFC 9110 sections 5.1 and 5.6.2 (token).
VENUE = re.compile(
    r"\bKDD\b|(?<![./\w])WWW"
    r"(?![./\w]|(?<![\w!#$%&'*+.^`|~-]WWW)-(?i:Authenticate)(?![\w!#$%&'*+.^`|~-]))"
    r"|\bISWC\b|\bESWC\b|\bNeurIPS\b|\bICLR\b|\bICML\b"
    r"|\bEMNLP\b|\bSIGIR\b|\bCIKM\b|\bAAAI\b|\bIJCAI\b|\bVLDB\b|\bSIGMOD\b"
    r"|\bICDE\b|\bTheWebConf\b"
)
# publication 트리를 가리키는 경로 토큰
PUB_PATH = re.compile(r"(?:(?:docs|logs|scripts)/)?publication/[A-Za-z0-9._\-/]*")
# V-02 — 읽을 내용이 있는 것(파일)만. 디렉토리는 트리를 서술한다.
PUB_FILE_EXT = re.compile(r"\.(?:md|py|json|ttl|tex|pdf|sh|yml|yaml|csv)$")
# V-03 — 특허 조문 좌표
PNUM = re.compile(r"(?<![\w-])P\d{1,2}(?![\w-])")
LANCHOR = re.compile(r"(?<![\w-])L\d{2,4}(?![\w-])")
SPEC_REQ_ID = re.compile(r"P\d+-V|P\d+-CQ")  # Spec 요구사항 ID (§0.7 명문 예외)
# 한국어·영어 특허 표기와 invention_disclosure 파일 이름을 인식한다.
PATENT_WORD = re.compile(r"특허|invention_disclosure|[Pp]atent")
# V-04 — 권위 낱말
AUTHORITY = re.compile(
    r"(?<!수)정본|설계 근거|평가 프레임워크|방법론 SoT|프로토콜 정의|실행 경로|과업 정의|SoT"
    r"|계약 문서|근거 문헌"
)
# B1 — 출처 문구의 자기 선언. 아래 세 표현을 같은 마커로 찾는다.
RECEIPT = re.compile(r"영수증|산출물 출처|provenance", re.IGNORECASE)
# A3 — 기록물 섹션 헤딩
RECORD_SECTION = re.compile(r"이력|History|Changelog|Change\s*Log|Appendix|부록", re.IGNORECASE)
# 트리 그림의 깊이-0 항목
TREE_ROOT = re.compile(r"^[├└]──\s+(\S+)")
# A6 — 면제·허용 선언 컬렉션. in-tree 실측 세 이름에서 일반화했다.
EXEMPT_NAME = re.compile(r"ALLOW|EXEMPT|WHITELIST|SKIP|IGNORE|EXCLUDE|ADVISORY")
DECL_LHS = re.compile(r"^\s*([A-Z][A-Z0-9_]*)\s*(?::[^=]*)?=")
# A5 — 검사기 자신. 이름을 적지 않고 실행 시점에 얻는다(§5.6).
SELF_REL = Path(__file__).resolve().relative_to(PROJECT_ROOT).as_posix()
# Optional observation ledgers bind retained bytes when configured. They are
# evidence inputs, not exemptions for files beside them or for publication code.
OBSERVATION_LEDGERS = ()
OBSERVATION_WITNESSES = ()
# V-03·V-04·V-05 의 공-출현 단위 = 문장. 줄은 문장이 아니다.
DQ3 = chr(34) * 3
SQ3 = chr(39) * 3
SENTENCE = re.compile(r"(?<=[.!?])\s+")
# V-05 — 경로 없이 이름만 적은 `.md` 인용
BARE_MD = re.compile(r"(?<![\w/.\-])([A-Za-z0-9_.\-]+\.md)\b")
# `dir/{a.md,b.json}` 의 원소는 맨이름이 아니다 — 디렉토리가 중괄호 바로 앞에 적혀 있다.
BRACE_MEMBERS = re.compile(r"/\{[^{}]*\}")

# Native bindings let patched proof hooks retain the original execution path.
_NATIVE_RE_SUB, _NATIVE_RE_SEARCH = re.sub, re.search
_NATIVE_PUB_PATH, _NATIVE_BARE_MD = PUB_PATH, BARE_MD


def publication_only_md_names() -> frozenset[str]:
    """발표 트리에만 사는 `.md` 이름 — 하드코딩하지 않고 실행 시점에 센다.

    모집단 트리에도 같은 이름이 있으면 그 이름으로는 발표 트랙을 가리킨다고 말할 수 없다.
    """
    pub: set[str] = set()
    for d in ("docs/publication", "logs/publication", "scripts/publication"):
        p = PROJECT_ROOT / d
        if p.is_dir():
            pub |= {f.name for f in p.rglob("*.md")}
    # Repository-wide instructions are shared sources even though SCOPE begins
    # below the root. An exported project inside publication must not make its
    # copied CLAUDE.md or AGENTS.md a publication-only document name.
    mine: set[str] = {f.name for f in PROJECT_ROOT.glob("*.md") if f.is_file()}
    for s in SCOPE:
        p = PROJECT_ROOT / s
        if p.is_dir():
            mine |= {f.name for f in p.rglob("*.md")}
        elif p.is_file():
            mine.add(p.name)
    return frozenset(pub - mine)


PUB_ONLY_MD = publication_only_md_names()


def scope_files() -> list[Path]:
    out: list[Path] = []
    for s in SCOPE:
        p = PROJECT_ROOT / s
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            for pat in SCOPE_EXT:
                out.extend(
                    f for f in p.rglob(pat)
                    if not any(seg in PRUNE for seg in f.parts)
                )
    return sorted(set(out))


def bracket_delta(line: str) -> int:
    """여닫이 셈 — 면제 선언 컬렉션이 어디서 닫히는지 본다."""
    return sum(line.count(c) for c in "([{") - sum(line.count(c) for c in ")]}")


def _markdown_fence(line: str, fence: tuple[str, int] | None):
    """Track CommonMark fence kind/width; a closer contains whitespace only."""
    marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
    if marker is None:
        return fence, False
    run, suffix = marker.groups()
    if fence is None:
        # Backticks in the info string do not form a backtick opening fence.
        if run[0] == "`" and "`" in suffix:
            return None, False
        return (run[0], len(run)), True
    if run[0] == fence[0] and len(run) >= fence[1] and not suffix.strip():
        return None, True
    return fence, True


def line_contexts(lines: list[str], is_md: bool = True) -> list[tuple[bool, str | None, bool]]:
    """줄마다 (기록물 섹션 안인가, 트리 그림 최상위 이름, 면제 선언 안인가).

    산문 구간의 판정이 확장자마다 다르다 — `.md` 는 코드펜스 **밖**이 산문이고,
    `.py` 는 삼중따옴표 **안**이 산문이다. `.py` 의 `#` 주석을 헤딩으로 읽으면
    `# History` 한 줄이 그 아래 전부를 기록물로 만들어 이후 줄을 검사 범위에서 제외하게 된다(검사 제외 범위 ④).
    """
    ctx: list[tuple[bool, str | None, bool]] = []
    record_depth: int | None = None
    fence = None
    in_doc = False
    tree_root: str | None = None
    exempt_depth = 0

    def update_record_heading(line: str):
        nonlocal record_depth
        heading = re.match(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|[ \t]*)$", line)
        if heading:
            depth = len(heading.group(1))
            if record_depth is not None and depth <= record_depth:
                record_depth = None
            if record_depth is None and RECORD_SECTION.search(heading.group(2) or ""):
                record_depth = depth

    for line in lines:
        # A6 — 면제·허용 선언 컬렉션 안인가
        if exempt_depth > 0:
            exempt_here = True
            exempt_depth = max(0, exempt_depth + bracket_delta(line))
        else:
            m = DECL_LHS.match(line)
            if m and EXEMPT_NAME.search(m.group(1)):
                exempt_here = True
                exempt_depth = max(0, bracket_delta(line))
            else:
                exempt_here = False

        if is_md:
            fence, marker = _markdown_fence(line, fence)
            if marker:
                if fence is None:
                    tree_root = None
            elif fence is not None:
                m2 = TREE_ROOT.match(line)
                if m2:
                    tree_root = m2.group(1)
            else:
                update_record_heading(line)
            ctx.append((record_depth is not None, tree_root if fence is not None else None, exempt_here))
            continue

        was_doc = in_doc
        if (line.count(DQ3) + line.count(SQ3)) % 2:
            in_doc = not in_doc
        in_prose = was_doc or in_doc
        if in_prose:
            m2 = TREE_ROOT.match(line)
            if m2:
                tree_root = m2.group(1)
            update_record_heading(line)
        else:
            tree_root = None
            record_depth = None
        ctx.append((record_depth is not None, tree_root if in_prose else None, exempt_here))
    return ctx


def pub_paths(line: str) -> list[str]:
    if type(line) is str and PUB_PATH is _NATIVE_PUB_PATH and "publication/" not in line:
        return []
    return [m.group(0) for m in PUB_PATH.finditer(line)]


def points_inside_tree(path_token: str) -> bool:
    """`publication/` 뒤에 세그먼트가 더 있는가 — 트리 안쪽을 가리키는가."""
    tail = path_token.split("publication/", 1)[1]
    return bool(tail.strip("/"))



# JSON observation leaves carry source identity; active input leaves remain rules' input.
_SHA256 = re.compile(r"[0-9a-fA-F]{64}\Z")
_JSON_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"', re.DOTALL)
_ACTIVE_ROLE = re.compile(
    r"(?:^|_)(?:active|runtime|build|input|inputs|protocol|command|commands|method|"
    r"methodology|authority|scope|task|config|configuration|definition|execute|execution|"
    r"executable|entrypoint|runner|argv|args|arguments|parameters|shell|script|tool|module|recipe|next_stage|cwd|workdir|working_directory)(?:_|$)", re.IGNORECASE,
)
_INSTRUCTION_ROLE = re.compile(
    r"(?:^|_)(?:active|argv|args|command|commands|input|inputs|config|configuration|definition|"
    r"execute|execution|executable|entrypoint|arguments|parameters|shell|script|recipe|next_stage|cwd|workdir|working_directory)(?:_|$)", re.IGNORECASE,
)
_OBSERVED_ROLE = re.compile(
    r"(?:^|_)(?:before|after|observed|recorded|snapshot|snapshots|provenance|"
    r"metadata|receipt|evidence|verification|validation|capture|captured|captures|stored|preserved|preservation|"
    r"retained|retention|inventory|comparison|comparisons|reviewed|reviews|"
    r"read|reads|review|observation|observations|version|versions|record|records|final|"
    r"saved|proof|proofs|historical|readonly|read_only)(?:_|$)", re.IGNORECASE,
)
_HASH_ROLE = re.compile(r"(?:^|_)(?:hash|hashes|sha256)(?:_|$)", re.IGNORECASE)
_TREE_ACTIVE = re.compile(
    r"Task\s*\d|과업\s*정의|설계\s*근거|평가\s*프레임워크|프로토콜\s*정의|"
    r"실행\s*경로|SoT|계약\s*문서|"
    r"현재\s*(?:빌드(?:\s*규칙)?|규칙|명령|과업|방법(?:론)?|런타임|프로토콜)"
    r"[^.!?\n]*?(?:정의|정(?:한다|한(?:다|함)?|함)|규정|가져(?:온|오|옴)|기준으로|따른다)|"
    r"\b(?:authorit(?:y|ative)|source\s+of\s+truth|current\s+(?:build|task|method|protocol)|"
    r"(?:task|method|protocol|runtime|build)\s+(?:definition|authority)|"
    r"(?:defines?|governs?|determines?)\s+(?:our\s+|the\s+)?(?:current\s+)?(?:build|task|method|protocol))\b",
    re.IGNORECASE,
)


def _field_role(value: str) -> str:
    # Bound computation cache only; every role and validation rule is unchanged.
    if type(value) is str and len(value) <= 256 and re.sub is _NATIVE_RE_SUB:
        return _cached_field_role(value)
    return _uncached_field_role(value)


@lru_cache(maxsize=4096)
def _cached_field_role(value: str) -> str:
    return _uncached_field_role(value)


def _uncached_field_role(value: str) -> str:
    value = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", value)
    role = re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)).lower()
    role = re.sub(r"(^|_)(active|current|future|proposed|next)(command|argv|args|arguments|parameters|shell|script)(?=_|$)",
                  r"\1\2_\3", role)
    return re.sub(r"(?:^|_)(?:workingdir|working_dir)(?=_|$)", lambda match: "_working_directory" if match.group().startswith("_") else "working_directory", role)


def _observation_container_role(role: str) -> bool:
    """A metadata noun does not lend its role to an arbitrary prefix.

    This grammar opens ordinary source/observation containers only. Other
    names require an independently checked row schema in the visitor.
    """
    words = set((
        "before after observed recorded snapshot snapshots provenance metadata receipt evidence "
        "verification validation capture captured captures stored preserved preservation retained retention "
        "inventory comparison comparisons reviewed reviews read reads review observation observations "
        "version versions record records final saved proof proofs historical readonly read only "
        "source sources file files filename filenames dependency dependencies reference references refs "
        "consumer consumers search rg diff diffs changes entries relocations path paths resolved matches "
        "hits relationship relationships current ast evaluation git "
        "artifacts status temporal consistency root relevant bounded complete full whole "
        "direct static scope and documentation comment refs"
    ).split())
    return bool(role and all(word in words for word in role.split("_")))


def _source_path_inventory_role(role: str) -> bool:
    return bool(_observation_container_role(role)
                and re.search(r"(?:^|_)(?:paths|files|filenames|inventory|sources)$", role))


def _path_identity(value) -> bool:
    return isinstance(value, str) and "/" in value and not any(c.isspace() for c in value)


def _source_identity_path(value) -> bool:
    return bool(_path_identity(value) and _git_observed_path(value.removeprefix("/")))


def _strict_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    def nonfinite(value):
        raise ValueError("non-JSON numeric constant")
    def finite_float(value):
        number = float(value)
        if not -float("inf") < number < float("inf"):
            raise ValueError("JSON number exceeds finite float range")
        return number
    return json.loads(text, object_pairs_hook=unique, parse_constant=nonfinite,
                      parse_float=finite_float)


def _matches_byte_pin(raw, pin) -> bool:
    return bool(isinstance(raw, bytes) and isinstance(pin, dict)
                and type(pin.get("bytes")) is int and pin["bytes"] == len(raw)
                and isinstance(pin.get("sha256"), str) and _SHA256.fullmatch(pin["sha256"])
                and hashlib.sha256(raw).hexdigest() == pin["sha256"].lower())


def _module_source_observation(value) -> bool:
    """A pure module-to-Python-filename relation contains source identities only."""
    return bool(isinstance(value, dict) and value and all(
        isinstance(module, str) and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", module)
        and not _ACTIVE_ROLE.search(_field_role(module))
        and isinstance(paths, list) and paths
        and all(isinstance(path, str) and _git_observed_path(path) and path.endswith(".py") for path in paths)
        and len(set(paths)) == len(paths)
        for module, paths in value.items()))


def _bound_observation_payload(value, raw, pin, selections=()) -> bool:
    """An external past-observation pin and a proved relation are both required.

    Generic path lists acquire no role from their own name or a matching hash.
    They must reproduce a byte-checked relocation or a completed Git selection.
    The distinct module relation is historical source metadata, never a claim
    that imports were removed or that those historical filenames still exist.
    """
    if not _matches_byte_pin(raw, pin):
        return False
    if _module_source_observation(value):
        return True
    return bool(isinstance(value, list) and value and all(
        isinstance(path, str) and _git_observed_path(path) for path in value)
        and len(set(value)) == len(value)
        and any(value == paths if ordered else set(value) == set(paths) for paths, ordered in selections))


def _relocation_commit_selection(value, captured_head):
    """Recover an old/new selection from a pinned comparison and actual Git.

    The later validation filename can be absent: its declared commit is checked
    directly. This proves the list's selected-path role, not that the old report
    validated the later source contents or that those files still exist.
    """
    keys = {"schema_version", "collection_started_at_utc", "collection_finished_at_utc", "purpose",
            "source_location_record", "captured_comparison_HEAD", "collection_start_HEAD", "collection_end_HEAD",
            "index_start_disk_sha256", "index_end_disk_sha256", "support_agent_Git_mutations", "index_interpretation",
            "file_count", "summary", "files", "method", "limits", "scope_extended_at_utc", "scope_extended_helpers",
            "source_comparison_scope", "prior_redacted_full_diff", "extension_end_HEAD", "independent_after_static_validation"}
    if (not isinstance(value, dict) or set(value) != keys or type(value["schema_version"]) is not int
            or type(value["file_count"]) is not int or value["file_count"] <= 0
            or not isinstance(value["files"], list) or len(value["files"]) != value["file_count"]
            or type(value["support_agent_Git_mutations"]) is not int or value["support_agent_Git_mutations"] != 0
            or not _git_oid(captured_head)):
        return None
    parent = value["captured_comparison_HEAD"]
    after = value["independent_after_static_validation"]
    if (not _git_oid(parent) or any(value[key] != parent for key in
            ("collection_start_HEAD", "collection_end_HEAD", "extension_end_HEAD"))
            or not isinstance(after, dict) or set(after) != {"path", "sha256", "fixed_after_commit"}
            or not _git_observed_path(after["path"]) or not isinstance(after["sha256"], str)
            or not _SHA256.fullmatch(after["sha256"]) or not _git_oid(after["fixed_after_commit"])):
        return None
    try:
        if any(datetime.fromisoformat(value[key]).tzinfo is None for key in
               ("collection_started_at_utc", "collection_finished_at_utc", "scope_extended_at_utc")):
            return None
        if subprocess.run(["git", "merge-base", "--is-ancestor", after["fixed_after_commit"], captured_head],
                          cwd=PROJECT_ROOT, capture_output=True, check=False).returncode:
            return None
    except (OSError, TypeError, ValueError):
        return None
    changes = _git_commit_changes(parent, after["fixed_after_commit"])
    if changes is None:
        return None
    common = {"current_path", "original_HEAD_path", "prior_source_reference", "prior_source_kind", "original_HEAD_entry",
              "original_path_index_entries", "current_path_index_entries", "status_observation", "original", "current",
              "same_bytes", "same_ast", "AST_diff_locations", "function_comparison_counts", "function_hash_comparisons",
              "query_expression_comparison_counts", "query_expression_hash_comparisons", "current_bytes_unchanged_during_collection"}
    extra = {"original_mapping", "current_path_in_captured_HEAD", "original_disk_path_exists", "current_disk_path_exists",
             "same_ast_without_docstrings", "AST_diff_category_location_counts", "original_literal_query_exact_string_sha256_multiset",
             "current_literal_query_exact_string_sha256_multiset", "original_query_expression_AST_sha256_multiset",
             "current_query_expression_AST_sha256_multiset", "current_end_sha256", "before_snapshot_sha256_matches_recorded_current"}
    paths = []
    for row in value["files"]:
        if (not isinstance(row, dict) or set(row) not in (common, common | extra)
                or not all(_git_observed_path(row[key]) for key in ("original_HEAD_path", "current_path"))
                or not isinstance(row["original"], dict)):
            return None
        meta = row["original"]
        actual = _git_commit_metadata(parent + ":" + row["original_HEAD_path"])
        if (not isinstance(actual, tuple) or type(meta.get("bytes")) is not int
                or type(meta.get("line_count")) is not int or meta["bytes"] != actual[0]
                or meta["line_count"] != actual[1] or meta.get("sha256") != actual[2]
                or changes.get(row["original_HEAD_path"]) != "D" or changes.get(row["current_path"]) != "A"):
            return None
        paths.extend((row["original_HEAD_path"], row["current_path"]))
    return paths if len(set(paths)) == len(paths) and set(paths) == set(changes) else None


@lru_cache(maxsize=None)
def _repository_observation_evidence():
    pins, selections, captured_heads = {}, [], set()
    for relative, pointer in OBSERVATION_LEDGERS:
        try:
            holder = _strict_json((PROJECT_ROOT / relative).read_text(encoding="utf-8"))
            if not isinstance(holder, dict):
                continue
            capture = holder.get("capture_start")
            if (not isinstance(capture, dict) or not _git_oid(capture.get("head"))
                    or not _git_oid(holder.get("fixed_commit"))
                    or not _git_oid(holder.get("fixed_parent"))
                    or not isinstance(capture.get("index_cache"), dict)
                    or not _root_hash_inventory({capture["index_cache"].get("path"): capture["index_cache"]})):
                continue
            node = holder
            for key in pointer:
                node = node[key]
            if not _root_hash_inventory(node):
                continue
            captured_heads.add(capture["head"])
            for path, meta in node.items():
                if isinstance(meta, dict) and type(meta.get("bytes")) is int:
                    pins.setdefault(path, []).append(meta)
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            continue
    for relative in OBSERVATION_WITNESSES:
        try:
            raw = (PROJECT_ROOT / relative).read_bytes()
            if not any(_matches_byte_pin(raw, pin) for pin in pins.get(relative, ())):
                continue
            witness = _strict_json(raw.decode("utf-8"))
            rows = witness.get("files") if isinstance(witness, dict) else None
            if isinstance(rows, list) and rows and all(
                    isinstance(row, dict) and {"old", "new"} <= _observed_identity_fields(row) for row in rows):
                if all(_matches_byte_pin((PROJECT_ROOT / row["new"]).read_bytes(), row) for row in rows):
                    selections.append(([row[key] for row in rows for key in ("old", "new")], True))
            required = {"commit", "path_count", "new_tool_count", "offline_fixtures", "unrelated_index_entries_identical",
                        "push_performed", "scientific_artifacts_regenerated", "recorded_at_utc"}
            if not isinstance(witness, dict) or set(witness) != required:
                continue
            if (not _git_oid(witness["commit"]) or witness["push_performed"] is not False
                    or witness["scientific_artifacts_regenerated"] is not False
                    or witness["unrelated_index_entries_identical"] is not True
                    or not all(type(witness[k]) is int and witness[k] >= 0
                               for k in ("path_count", "new_tool_count", "offline_fixtures"))
                    or datetime.fromisoformat(witness["recorded_at_utc"]).tzinfo is None):
                continue
            diff = subprocess.run(["git", "diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-z", "-r", witness["commit"]],
                                  cwd=PROJECT_ROOT, check=True, capture_output=True).stdout
            paths = diff.decode("utf-8").removesuffix("\0").split("\0")
            if (len(paths) == witness["path_count"] and len(set(paths)) == len(paths)
                    and all(_git_observed_path(path) for path in paths)):
                selections.append((paths, False))
        except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.CalledProcessError):
            continue
    # Existing byte-pinned comparison records can also identify a Git selection
    # without making their missing downstream validation report authoritative.
    for relative, retained in pins.items():
        if not relative.endswith(".json"):
            continue
        try:
            raw = (PROJECT_ROOT / relative).read_bytes()
            if not any(_matches_byte_pin(raw, pin) for pin in retained):
                continue
            value = _strict_json(raw.decode("utf-8"))
            for head in captured_heads:
                paths = _relocation_commit_selection(value, head)
                if paths is not None:
                    selections.append((paths, True))
        except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
            continue
    return pins, selections


def _externally_bound_observation(relative, raw) -> bool:
    # Only the two scalar relation grammars below can have this external role.
    # Avoid decoding ordinary reports, source snapshots or large corpus JSON a
    # second time merely to discover that their container type does not qualify.
    if not re.match(rb'\s*(?:\[|\{\s*"[A-Za-z_][A-Za-z0-9_.]*"\s*:\s*\[)', raw):
        return False
    pins, selections = _repository_observation_evidence()
    matching_pins = [pin for pin in pins.get(relative, ()) if _matches_byte_pin(raw, pin)]
    if not matching_pins:
        return False
    try:
        value = _strict_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        return False
    eligible = (_module_source_observation(value) or (isinstance(value, list) and value and all(
        isinstance(path, str) and _git_observed_path(path) for path in value)))
    if not eligible:
        return False
    return any(_bound_observation_payload(value, raw, pin, selections) for pin in matching_pins)


@lru_cache(maxsize=None)
def _captured_review_pins():
    """Find existing source-read captures, without creating preservation authority.

    Only an already bound record can extend the capture chain. A neighbouring
    report's declaration and digest do not establish a new source of pins.
    Explicit active/configuration ancestry cannot extend this chain either.
    A digest never makes a configuration or executable into a quotation.
    """
    initial, _ = _repository_observation_evidence()
    pins = {path: list(rows) for path, rows in initial.items()}
    def collect(value, observed=False, blocked=False):
        if isinstance(value, list):
            for child in value:
                collect(child, observed, blocked)
        elif isinstance(value, dict):
            path = value.get("path")
            if observed and not blocked and _source_identity_path(path) and _byte_fingerprint(
                    {key: child for key, child in value.items() if key != "path"}):
                pins.setdefault(path, []).append(value)
            for key, child in value.items():
                role = _field_role(key)
                child_blocked = blocked or bool(not _source_identity_path(key) and _ACTIVE_ROLE.search(role))
                observation = observed or bool(_OBSERVED_ROLE.search(role) or _HASH_ROLE.search(role))
                if (observation and not child_blocked and _source_identity_path(key) and isinstance(child, dict)
                        and type(child.get("bytes")) is int and child["bytes"] >= 0
                        and isinstance(child.get("sha256"), str) and _SHA256.fullmatch(child["sha256"])
                        and not any(_ACTIVE_ROLE.search(_field_role(k)) for k in child)):
                    pins.setdefault(key, []).append(child)
                if isinstance(child, (dict, list)):
                    collect(child, observation, child_blocked)
    visited = set()
    while True:
        candidates = [path for path in pins if path not in visited and path.endswith(".json")]
        if not candidates:
            break
        for relative in candidates:
            visited.add(relative)
            try:
                raw = (PROJECT_ROOT / relative).read_bytes()
                if not any(_matches_byte_pin(raw, pin) for pin in pins[relative]):
                    continue
                value = _strict_json(raw.decode("utf-8"))
                if (_dated_static_observation(value) or _git_review_receipt(value)
                        or _source_inventory_receipt(value) or _completed_cleanup_observation(value)):
                    collect(value)
            except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
                continue
    return pins


def _captured_review(relative, raw, value) -> bool:
    """Recognize a byte-bound report, rather than the runtime it describes.

    This role quotes descriptive leaves only. Explicit input, command, method
    and authority fields keep their ordinary active ancestry in the visitor.
    A copied title, hash alone, sibling filename or changed byte grants no role.
    """
    return bool(isinstance(value, dict)
                and (_dated_static_observation(value) or _git_review_receipt(value)
                     or _source_inventory_receipt(value)
                     or _captured_result_shape(value))
                and any(_matches_byte_pin(raw, pin) for pin in _captured_review_pins().get(relative, ())))


def _captured_result_shape(value):
    """An externally captured result can be undated without becoming a config.

    These are observed scalar/count/source projections. The capture supplies
    their historical quotation role; this function supplies only their type.
    Explicit command/authority siblings still follow the normal visitor.
    """
    if not isinstance(value, dict):
        return False
    if (set(value) == {"groups", "examples", "interpretation"}
            and isinstance(value["groups"], list) and value["groups"]
            and all(isinstance(row, dict) and set(row) == {"group", "state", "entries"}
                    and isinstance(row["group"], str) and row["state"] in {"A", "D", "M", "R"}
                    and type(row["entries"]) is int and row["entries"] >= 0 for row in value["groups"])
            and isinstance(value["examples"], dict)
            and set(value["examples"]) <= {row["group"] for row in value["groups"]}
            and all(isinstance(paths, list) and all(_git_observed_path(path) for path in paths)
                    for paths in value["examples"].values())
            and isinstance(value["interpretation"], str) and "metadata only" in value["interpretation"]):
        return True
    if (type(value.get("exit_code")) is int and value.get("default_frozen_reports_written") is False
            and value.get("query_replay") is False and isinstance(value.get("modes"), dict)):
        return True
    if (isinstance(value.get("source_sha256"), str) and _SHA256.fullmatch(value["source_sha256"])
            and isinstance(value.get("functions_executed"), list)
            and all(_source_identifier(name) for name in value["functions_executed"])
            and isinstance(value.get("scope"), str)
            and ("synthetic" in value["scope"].lower()
                 or "fictional" in value["scope"].lower() and "fake" in value["scope"].lower()
                 and isinstance(value.get("caller_statement"), str)
                 and "synthetic" in value["caller_statement"].lower()
                 and all(type(value.get(key)) is int and value[key] >= 0
                         for key in ("fake_supplied_population", "fake_released_population")))):
        return True
    if (isinstance(value.get("full_stored_records_read"), list)
            and all(_source_identity_path(path) for path in value["full_stored_records_read"])
            and isinstance(value.get("full_stored_records_read_stats"), dict)
            and set(value["full_stored_records_read"]) == set(value["full_stored_records_read_stats"])
            and all(type(n) is int and n > 0 for n in value["full_stored_records_read_stats"].values())):
        return True
    if (isinstance(value.get("checks"), str) and value.get("scientific_measurement_replay") is False
            and value.get("push") is False and isinstance(value.get("canonical_repository_tools"), list)
            and all(_source_identity_path(path) for path in value["canonical_repository_tools"])):
        return True
    return bool(type(value.get("methods_run")) is int and value["methods_run"] >= 0
                and type(value.get("methods_passed")) is int and 0 <= value["methods_passed"] <= value["methods_run"]
                and type(value.get("process_exit")) is int and _source_identity_path(value.get("source"))
                and isinstance(value.get("source_sha256"), str) and _SHA256.fullmatch(value["source_sha256"])
                and _git_oid(value.get("head_start")) and _git_oid(value.get("head_end")))


def _guard_source_quote_witnesses(value):
    """A closed completed guard describes source observations, not new authority."""
    keys = {"status", "observations", "HEAD", "HEAD_held", "unrelated_INDEX_held", "scope", "utc"}
    if (not isinstance(value, dict) or set(value) != keys
            or value["status"] != "GUARD_FAILED_BEFORE_FINAL_ARTIFACT_WRITES"
            or not _git_oid(value["HEAD"]) or value["HEAD_held"] is not True
            or value["unrelated_INDEX_held"] is not True or not isinstance(value["scope"], str)
            or not isinstance(value["observations"], list) or not value["observations"]):
        return []
    try:
        if datetime.fromisoformat(value["utc"]).tzinfo is None:
            return []
    except (TypeError, ValueError):
        return []
    witnesses = []
    for row in value["observations"]:
        if (not isinstance(row, dict) or set(row) != {"map", "path", "before_sha256", "observed_sha256", "bytes", "lines"}
                or not _source_identity_path(row["path"]) or not isinstance(row["map"], str)
                or not isinstance(row["before_sha256"], str) or not _SHA256.fullmatch(row["before_sha256"])
                or not _byte_fingerprint({"bytes": row["bytes"], "lines": row["lines"], "sha256": row["observed_sha256"]})):
            return []
        witnesses.append(("path_codec", row["path"], {
            "bytes": row["bytes"], "lines": row["lines"], "sha256": row["observed_sha256"]}))
    return witnesses


@lru_cache(maxsize=None)
def _captured_source_quote_witnesses():
    """Read source-copy relations from existing byte-bound observation records.

    A foreign guard row uses the complete path codec. A before-source row also
    has to match its immutable Git before image. Neither creates a new pin,
    proves the source scientifically correct, nor changes the live original.
    """
    witnesses = []
    for relative, pins in _captured_review_pins().items():
        if not relative.endswith(".json"):
            continue
        try:
            raw = (PROJECT_ROOT / relative).read_bytes()
            if not any(_matches_byte_pin(raw, pin) for pin in pins):
                continue
            value = _strict_json(raw.decode("utf-8"))
        except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
            continue
        if not isinstance(value, dict):
            continue
        witnesses.extend(_guard_source_quote_witnesses(value))
        before = value.get("before_full_source_stats")
        if (_git_oid(value.get("head_before")) and isinstance(before, dict) and before
                and isinstance(value.get("selected_paths"), list)
                and set(before) <= set(value["selected_paths"])):
            for path, pin in before.items():
                if not _git_observed_path(path) or not _byte_fingerprint(pin):
                    continue
                actual = _git_commit_metadata(value["head_before"] + ":" + path)
                if (isinstance(actual, tuple) and actual[0] == pin["bytes"] and actual[2] == pin["sha256"]
                        and ("lines" not in pin or actual[1] == pin["lines"])):
                    witnesses.append(("git_before", path, pin))
    return witnesses


def _captured_source_quote_view(relative, raw, lines, witnesses=None, pins=None):
    """Separate quoted headings/docstrings/generator IDs in an exact saved copy.

    This is a leaf view, not a file exemption. A changed byte, mismatched path
    codec or missing independent before-image proof keeps the original scan.
    """
    basename = relative.rsplit("/", 1)[-1]
    if "-before-" not in basename and "--" not in basename:
        return lines
    if witnesses is None:
        pins = _captured_review_pins().get(relative, ()) if pins is None else pins
        if any(_matches_byte_pin(raw, pin) for pin in pins):
            witnesses = _captured_source_quote_witnesses()
        else:
            # The complete path codec names one particular guard/copy pair.
            # Its event metadata supplies quotation type, not preservation-pin
            # authority for this or any other file in the directory.
            pair = re.fullmatch(r"(.+)-observed-((?:docs|scripts|logs)--.+)", basename)
            if not pair or not relative.endswith(".md"):
                return lines
            try:
                guard = _strict_json((PROJECT_ROOT / relative).with_name(pair[1] + "-guard-failure.json").read_text())
                witnesses = _guard_source_quote_witnesses(guard)
            except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
                return lines
    elif pins is not None and not any(_matches_byte_pin(raw, pin) for pin in pins):
        return lines
    originals = {path for kind, path, pin in witnesses if _matches_byte_pin(raw, pin)
                 and type(pin.get("lines")) is int and pin["lines"] == len(raw.splitlines())
                 and (kind == "path_codec" and basename.endswith(path.replace("/", "--"))
                      or kind == "git_before" and "-before-" in basename
                      and basename.endswith("-before-" + path.rsplit("/", 1)[-1]))}
    if not originals:
        return lines
    result = list(lines)
    if relative.endswith(".md"):
        if result and re.match(r"^#{1,6}\s+", result[0]):
            result[0] = VENUE.sub(lambda match: " " * len(match.group()), result[0])
        return result
    if not relative.endswith(".py"):
        return lines
    try:
        tree = ast.parse("\n".join(lines))
    except (SyntaxError, ValueError, RecursionError):
        return lines
    leaves = []
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant) and isinstance(tree.body[0].value.value, str):
        leaves.append(tree.body[0].value)
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.value, ast.Dict):
            continue
        target = node.targets[0]
        if (not isinstance(target, ast.Subscript) or not isinstance(target.value, ast.Name)
                or not isinstance(target.slice, ast.Constant) or target.slice.value != "_provenance"
                or len(node.value.keys) < 2
                or not all(isinstance(key, ast.Constant) and isinstance(key.value, str) for key in node.value.keys)):
            continue
        function = parents.get(id(node))
        if not isinstance(function, ast.FunctionDef) or not function.body or not isinstance(function.body[-1], ast.Return):
            continue
        name = target.value.id
        returned = function.body[-1].value
        if not isinstance(returned, ast.Name) or returned.id != name:
            continue
        uses = [item for item in ast.walk(function) if isinstance(item, ast.Name) and item.id == name and isinstance(item.ctx, ast.Load)]
        if any(use is not returned and use is not target.value for use in uses):
            continue
        leaves.extend(value for key, value in zip(node.value.keys, node.value.values)
                      if key.value == "generator" and isinstance(value, ast.Constant) and value.value in originals)
    for node in leaves:
        for index in range(node.lineno - 1, node.end_lineno):
            line = lines[index]
            # Preserve code/comment siblings, including Unicode before a node;
            # AST columns are byte offsets, not Python string indices.
            prefix = (line.encode("utf-8")[:node.col_offset].decode("utf-8")
                      if index == node.lineno - 1 else "")
            suffix = (line.encode("utf-8")[node.end_col_offset:].decode("utf-8")
                      if index == node.end_lineno - 1 else "")
            result[index] = prefix + " " * (len(line) - len(prefix) - len(suffix)) + suffix
    return result


def _source_snapshot(value) -> bool:
    """Internal byte/hash agreement proves a faithful declared copy, not its truth."""
    if not isinstance(value, dict) or "sha256" not in value:
        return False
    text_keys = {"full_text", "text"} & value.keys()
    if len(text_keys) != 1:
        return False
    text_key = next(iter(text_keys))
    if any(_ACTIVE_ROLE.search(_field_role(k)) for k in value if not _path_identity(k)):
        return False
    if "bytes" in value and (type(value["bytes"]) is not int or value["bytes"] < 0):
        return False
    if not isinstance(value["sha256"], str) or not _SHA256.fullmatch(value["sha256"]):
        return False
    if not isinstance(value[text_key], str):
        return False
    try:
        raw = value[text_key].encode("utf-8")
    except UnicodeEncodeError:
        return False
    return (("bytes" not in value or len(raw) == value["bytes"])
            and hashlib.sha256(raw).hexdigest() == value["sha256"].lower())


def _prefixed_source_copies(value) -> set[str]:
    """Internally verify declared before/original copies field by field."""
    if not isinstance(value, dict):
        return set()
    verified = set()
    for prefix in ("original", "before", "after", "captured", "recorded"):
        candidates = {prefix + suffix for suffix in ("_utf8", "_text", "_full_text")} & value.keys()
        if len(candidates) != 1:
            continue
        key = next(iter(candidates))
        checksum, size = prefix + "_sha256", prefix + "_bytes"
        copy = {"text": value[key], "sha256": value.get(checksum)}
        if size in value:
            copy["bytes"] = value[size]
        if _source_snapshot(copy):
            verified.update((key, checksum))
    return verified


def _observed_identity_fields(value) -> set[str]:
    """Recognize path/hash pairs; all unrelated or executable siblings stay live."""
    if not isinstance(value, dict):
        return set()
    fields = set()
    for key, path in value.items():
        if not (_path_identity(path) and isinstance(key, str)):
            continue
        role = _field_role(key)
        checksums = {key + "_sha256"}
        if role in {"path", "source", "file", "filename", "source_path", "file_path"}:
            checksums.add("sha256")
            checksums.update({"source_sha256", "before_sha256", "after_sha256", "previous_sha256", "current_sha256", "final_sha256"})
            # A source comparison binds the same path to two explicitly
            # labelled versions rather than to a single unqualified digest.
            if all(isinstance(value.get(k), str) and _SHA256.fullmatch(value[k])
                   for k in ("before_sha256", "after_sha256")):
                checksums.update(("before_sha256", "after_sha256"))
        for suffix in ("_path", "_source", "_file", "_filename"):
            if role.endswith(suffix):
                checksums.add(key[:-len(suffix)] + "_sha256")
        for checksum in checksums:
            if isinstance(value.get(checksum), str) and _SHA256.fullmatch(value[checksum]):
                fields.update((key, checksum))
        if role == "fixed_git_path" and _git_oid(value.get("fixed_git_blob")):
            fields.update((key, "fixed_git_blob"))
    preservation_flags = {"entire_bytes_preserved", "identical"} & value.keys()
    if (len(preservation_flags) == 1
            and set(value) == {"old", "new", "bytes", "sha256"} | preservation_flags
            and value[next(iter(preservation_flags))] is True
            and all(_source_identity_path(value[k]) for k in ("old", "new"))
            and type(value["bytes"]) is int and value["bytes"] >= 0
            and isinstance(value["sha256"], str) and _SHA256.fullmatch(value["sha256"])):
        fields.update(("old", "new", "sha256"))
    return fields


def _literal_reference_fields(value) -> set[str]:
    """Exact lexical-reference observations, distinct from imported code or commands."""
    keys = {"category", "internal_target_path", "line", "not_a_runtime_import_claim",
            "path", "scope", "tool_stem"}
    if (not isinstance(value, dict) or set(value) != keys
            or value["category"] != "literal_tool_name_reference"
            or value["not_a_runtime_import_claim"] is not True
            or type(value["line"]) is not int or value["line"] < 1
            or not all(_path_identity(value[k]) for k in ("path", "internal_target_path"))
            or not isinstance(value["scope"], str) or not isinstance(value["tool_stem"], str)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value["tool_stem"])):
        return set()
    return {"path", "internal_target_path"}


def _git_review_receipt(value) -> bool:
    """A Git/index-bound saved review supplies observation context, not authority.

    Full object identity plus the independent index digest bind either a
    selected-path receipt or a source hash inventory. Individual commands and
    unknown prose still pass through the ordinary rules.
    """
    if not isinstance(value, dict):
        return False
    heads = [v for k, v in value.items() if re.search(r"(?:^|_)(?:head|commit)(?:_|$)", _field_role(k)) and _git_oid(v)]
    indexes = [v for k, v in value.items() if re.fullmatch(r"(?:unrelated|whole)_index_sha256(?:_before)?", _field_role(k))
               and isinstance(v, str) and _SHA256.fullmatch(v)]
    if not heads or not indexes:
        return False
    for key, item in value.items():
        role = _field_role(key)
        if role in {"selected_paths", "paths"} and isinstance(item, list) and item:
            if (all(_git_observed_path(path) for path in item) and len(set(item)) == len(item)
                    and (role == "selected_paths" or type(value.get("push")) is bool)):
                return True
        if (isinstance(item, dict) and item and _HASH_ROLE.search(role)
                and all(_source_identity_path(path) and isinstance(digest, str)
                        and _SHA256.fullmatch(digest) for path, digest in item.items())):
            return True
    return False


def _source_inventory_receipt(value) -> bool:
    """A literal files-to-byte-metadata map is a source observation inventory."""
    if not isinstance(value, dict):
        return False
    files = value.get("files")
    if isinstance(files, list) and files:
        return all(isinstance(row, dict) and {"old", "new"} <= _observed_identity_fields(row)
                   for row in files)
    return _root_hash_inventory(files)


def _source_inspection_receipt(value) -> bool:
    """Whole-source read or bounded non-executing serialization with a source pin."""
    if not isinstance(value, dict) or not any(
            _source_identity_path(value.get(k)) for k in ("source", "path", "file")):
        return False
    hashes = [v for k, v in value.items() if _field_role(k) in {
        "source_sha256", "before_sha256", "after_sha256", "previous_sha256", "current_sha256", "final_sha256"}]
    if not hashes or not all(isinstance(v, str) and _SHA256.fullmatch(v) for v in hashes):
        return False
    serialization = (value.get("exact_ordered_type_value_reconstruction_twice") is True
                     and type(value.get("project_function_execution")) is int
                     and value["project_function_execution"] == 0
                     and _git_oid(value.get("observed_HEAD"))
                     and _source_identity_path(value.get("presentation"))
                     and isinstance(value.get("presentation_sha256"), str)
                     and _SHA256.fullmatch(value["presentation_sha256"])
                     and all(type(value.get(k)) is int and value[k] >= 0
                             for k in ("source_lines", "source_bytes", "presentation_lines", "presentation_bytes")))
    return (serialization or value.get("no_main_import_query_or_database_execution") is True
            or any(v is True and re.fullmatch(r"(?:original_)?full_(?:file_|[0-9]+_lines_)?read", _field_role(k))
                   for k, v in value.items()))


def _source_execution_receipt(value) -> bool:
    """A source/fixture fingerprint plus exit status records a completed run."""
    return bool(isinstance(value, dict) and _source_identity_path(value.get("source"))
                and all(isinstance(value.get(k), str) and _SHA256.fullmatch(value[k])
                        for k in ("source_sha256", "fixture_sha256"))
                and type(value.get("exit_code")) is int
                and type(value.get("log_lines")) is int and value["log_lines"] >= 0)


def _recorded_argv_receipt(value):
    """An exit status and hashed saved output bind a recorded argv's path tokens."""
    if (not isinstance(value, dict) or type(value.get("recorded_returncode")) is not int
            or not isinstance(value.get("recorded_argv"), list) or not value["recorded_argv"]
            or not all(isinstance(arg, str) for arg in value["recorded_argv"])
            or not isinstance(value.get("files"), dict) or not value["files"]):
        return None
    for row in value["files"].values():
        if (not isinstance(row, dict) or not _source_identity_path(row.get("path"))
                or type(row.get("bytes")) is not int or row["bytes"] < 0
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])):
            return None
    return value["recorded_argv"]


def _source_change_receipt(value) -> bool:
    """A saved, non-executing before/after source comparison is metadata."""
    if (not isinstance(value, dict) or value.get("main_not_executed") is not True
            or value.get("scientific_outputs_not_regenerated") is not True
            or not isinstance(value.get("files"), list) or not value["files"]):
        return False
    paths = []
    for row in value["files"]:
        if (not isinstance(row, dict) or not _git_observed_path(row.get("path"))
                or any(not isinstance(row.get(k), str) or not _SHA256.fullmatch(row[k])
                       for k in ("before_sha256", "after_sha256"))
                or any(_ACTIVE_ROLE.search(_field_role(k)) for k in row)):
            return False
        paths.append(row["path"])
    return len(set(paths)) == len(paths)


def _dated_static_observation(value) -> bool:
    """A dated static-review declaration supplies context, never a file exemption.

    Only separately typed identity leaves use this context. Commands, methods,
    unknown prose and malformed snapshots still reach the ordinary rules.
    """
    if not isinstance(value, dict):
        return False
    descriptions = [value[k] for k in ("kind", "report_kind", "review_kind", "report_type", "purpose", "schema", "schema_id", "task", "scope")
                    if isinstance(value.get(k), str)]
    declared = any(re.search(r"(?:^|_)(?:static|metadata|preservation)(?:_|$)", _field_role(d))
                   or re.search(r"(?:^|_)(?:read_only|readonly)(?:_|$)", _field_role(d)) for d in descriptions)
    bound_commit = any(_git_oid(v) and re.search(r"(?:^|_)(?:head|commit)(?:_|$)", _field_role(k))
                       for k, v in value.items())
    # Neither return condition can hold without one of these root declarations.
    # Large corpus/receipt objects need no recursive walk to establish that fact.
    if not declared and not bound_commit:
        return False
    pending, stamp, identity, verified_copy, byte_metadata, visited = [value], bound_commit, False, False, False, 0
    has_declared_time = False
    while pending and visited < 50000:
        node = pending.pop();visited += 1
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            verified_copy = verified_copy or _source_snapshot(node)
            byte_metadata = byte_metadata or bool(isinstance(node.get("sha256"), str)
                                                  and _SHA256.fullmatch(node["sha256"])
                                                  and any(type(node.get(k)) is int and node[k] >= 0
                                                          for k in ("bytes", "size")))
            identity = identity or bool(_observed_identity_fields(node)) or _root_hash_inventory(node) or bool(
                node and all(_source_identity_path(k)
                             and isinstance(v, str) and _SHA256.fullmatch(v) for k, v in node.items()))
            if _path_identity(node.get("path")) and isinstance(node.get("metadata"), dict):
                meta = node["metadata"]
                identity = identity or bool(isinstance(meta.get("sha256"), str)
                                            and _SHA256.fullmatch(meta["sha256"])
                                            and any(type(meta.get(k)) is int and meta[k] >= 0
                                                    for k in ("bytes", "size")))
            for key, child in node.items():
                if (isinstance(child, str) and (
                        re.search(r"(?:^|_)(?:utc|timestamp)$", _field_role(key))
                        or _field_role(key) in {"recorded_at", "captured_at"})):
                    has_declared_time = True
                    try:
                        stamp = stamp or datetime.fromisoformat(child).tzinfo is not None
                    except ValueError:
                        pass
                if isinstance(child, (dict, list)):
                    pending.append(child)
        if stamp and identity and (declared or (bound_commit and (verified_copy or byte_metadata))):
            return True
    # Saved source inspections can declare their read-only/static role through
    # scope and complete byte fingerprints without a date decoration. A present
    # but malformed timestamp never falls back to this undated form.
    return bool(declared and identity and not has_declared_time and (verified_copy or byte_metadata))


def _root_hash_inventory(value) -> bool:
    """An entire root made solely of typed path/hash metadata declares an inventory."""
    if not isinstance(value, dict) or not value:
        return False
    for path, meta in value.items():
        if not _source_identity_path(path):
            return False
        if isinstance(meta, str) and _SHA256.fullmatch(meta):
            continue
        if (not isinstance(meta, dict) or not isinstance(meta.get("sha256"), str)
                or not _SHA256.fullmatch(meta["sha256"])
                or not any(type(meta.get(k)) is int and meta[k] >= 0 for k in ("bytes", "size"))
                or any(_ACTIVE_ROLE.search(_field_role(k)) for k in meta)):
            return False
        if {"text", "full_text"} & meta.keys() and not _source_snapshot(meta):
            return False
    return True


def _byte_fingerprint(value) -> bool:
    return bool(isinstance(value, dict) and set(value) <= {"bytes", "lines", "sha256", "exists"}
                and {"bytes", "sha256"} <= value.keys()
                and type(value["bytes"]) is int and value["bytes"] >= 0
                and isinstance(value["sha256"], str) and _SHA256.fullmatch(value["sha256"])
                and ("lines" not in value or (type(value["lines"]) is int and value["lines"] >= 0))
                and ("exists" not in value or value["exists"] is True))


def _git_capture_frame(value) -> bool:
    """A dated HEAD/index/working-tree capture opens its metadata frame only."""
    if (not isinstance(value, dict) or set(value) not in ({"utc", "HEAD", "selected"},
                                                        {"utc", "HEAD", "selected", "files"})
            or not _git_oid(value["HEAD"]) or not isinstance(value["utc"], str)
            or not isinstance(value["selected"], dict) or not value["selected"]):
        return False
    try:
        if datetime.fromisoformat(value["utc"]).tzinfo is None:
            return False
    except ValueError:
        return False
    for path, versions in value["selected"].items():
        if (not _source_identity_path(path) or not isinstance(versions, dict)
                or set(versions) != {"HEAD", "index", "WT"}
                or not all(_byte_fingerprint(meta) or meta == {"exists": False}
                           for meta in versions.values())):
            return False
    return bool("files" not in value or (isinstance(value["files"], dict)
                and all(_source_identity_path(path) and isinstance(meta, dict)
                        and _byte_fingerprint(meta.get("metadata")) for path, meta in value["files"].items())))


def _same_json_value(left, right) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return list(left) == list(right) and all(_same_json_value(child, right[key]) for key, child in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(_same_json_value(a, b) for a, b in zip(left, right))
    return left == right


def _observed_json_projection(path, value) -> bool:
    """A retained JSON's exact byte pin and checked projection quote its old data.

    This is a source-read receipt, not permission to execute that JSON. The
    caller also requires the enclosing dated Git capture and read-only context.
    Every projected key/value and every omitted-map size must match the pinned
    original. Unknown fields and mixed projections fail closed.
    """
    if (not _source_identity_path(path) or not isinstance(value, dict)
            or set(value) != {"metadata", "keys", "nonmap", "map_metadata"}
            or not _byte_fingerprint(value["metadata"])
            or not isinstance(value["keys"], list) or not all(isinstance(k, str) for k in value["keys"])
            or not isinstance(value["nonmap"], dict) or not isinstance(value["map_metadata"], dict)
            or set(value["nonmap"]) & set(value["map_metadata"])):
        return False
    source = Path(path)
    source = source if source.is_absolute() else PROJECT_ROOT / source
    try:
        raw = source.read_bytes()
        if len(raw) != value["metadata"]["bytes"] or hashlib.sha256(raw).hexdigest() != value["metadata"]["sha256"]:
            return False
        if "lines" in value["metadata"] and len(raw.decode("utf-8").splitlines()) != value["metadata"]["lines"]:
            return False
        original = _strict_json(raw)
    except (OSError, ValueError, TypeError, RecursionError):
        return False
    if (not isinstance(original, dict) or list(original) != value["keys"]
            or set(original) != set(value["nonmap"]) | set(value["map_metadata"])
            or any(not _same_json_value(original[key], child) for key, child in value["nonmap"].items())):
        return False
    return all(isinstance(original[key], dict) and isinstance(meta, dict) and set(meta) == {"length"}
               and type(meta["length"]) is int and meta["length"] == len(original[key])
               for key, meta in value["map_metadata"].items())


def _hash_comparison_group(value) -> bool:
    if (not isinstance(value, dict) or set(value) != {"count", "files"}
            or type(value["count"]) is not int or not isinstance(value["files"], dict)
            or value["count"] != len(value["files"])):
        return False
    return all(_source_identity_path(path) and isinstance(row, dict)
               and set(row) == {"reference_sha256", "observed_sha256", "equal"}
               and all(isinstance(row[key], str) and _SHA256.fullmatch(row[key])
                       for key in ("reference_sha256", "observed_sha256"))
               and type(row["equal"]) is bool
               and row["equal"] == (row["reference_sha256"] == row["observed_sha256"])
               for path, row in value["files"].items())


def _protected_hash_observation(value) -> bool:
    """Counted reference/observed digests report preservation, not an input map."""
    if (not isinstance(value, dict) or set(value) != {"reference_source", "checked_count", "mismatch_count",
                                                    "mismatches", "groups", "scope"}
            or not _source_identity_path(value["reference_source"])
            or not isinstance(value["scope"], str) or not isinstance(value["groups"], dict)
            or not value["groups"] or not all(_hash_comparison_group(group) for group in value["groups"].values())
            or type(value["checked_count"]) is not int or type(value["mismatch_count"]) is not int
            or not isinstance(value["mismatches"], list)):
        return False
    count = sum(group["count"] for group in value["groups"].values())
    failures = sum(not row["equal"] for group in value["groups"].values() for row in group["files"].values())
    # The zero-mismatch observation has a complete, unambiguous empty list.
    # Nonempty failure encodings need their own typed row contract.
    return value["checked_count"] == count and value["mismatch_count"] == failures == 0 and value["mismatches"] == []


def _retention_metadata_rows(value) -> bool:
    """Each row fingerprints a retained/removed source, leaving its prose live."""
    return bool(isinstance(value, list) and value and all(isinstance(row, dict)
                and any(_source_identity_path(row.get(key)) for key in ("path", "removed"))
                and type(row.get("bytes")) is int and row["bytes"] >= 0
                and isinstance(row.get("sha256"), str) and _SHA256.fullmatch(row["sha256"])
                for row in value))


def _source_reconstruction_observation(value) -> bool:
    """An exact-byte source restoration record identifies data, not a method.

    Its recipe, commands and other prose are deliberately not observation
    strings. Only the independently fingerprinted source identities acquire
    a role when the caller also proves a completed cleanup event.
    """
    if (not isinstance(value, dict) or not _source_identity_path(value.get("source"))
            or not isinstance(value.get("source_sha256"), str) or not _SHA256.fullmatch(value["source_sha256"])
            or not _git_oid(value.get("fixed_commit")) or value.get("ordered_typed_roundtrip_exact") is not True
            or not any(value.get(key) is True for key in ("whole_original_bytes_exact", "whole_rebuilt_original_bytes_exact"))):
        return False
    source = Path(value["source"])
    source = source if source.is_absolute() else PROJECT_ROOT / source
    try:
        return hashlib.sha256(source.read_bytes()).hexdigest() == value["source_sha256"]
    except OSError:
        return False


def _completed_cleanup_observation(value) -> bool:
    """A completed, counted removal event supplies past-observation context only."""
    if (not isinstance(value, dict) or value.get("status") != "complete"
            or type(value.get("removed_files")) is not int or value["removed_files"] < 0
            or type(value.get("push_performed")) is not bool
            or not isinstance(value.get("removed_paths"), list)
            or len(value["removed_paths"]) != value["removed_files"]
            or not all(_git_observed_path(p) for p in value["removed_paths"])
            or len(set(value["removed_paths"])) != len(value["removed_paths"])
            or not isinstance(value.get("completed_utc"), str)):
        return False
    try:
        return datetime.fromisoformat(value["completed_utc"]).tzinfo is not None
    except ValueError:
        return False


def _static_review_coverage(value) -> bool:
    """Read coverage opens only its container; each active child stays blocked.

    A review can record both a bounded source read and inputs it deliberately
    did not execute. Rejecting the entire mixed container loses the source
    location's role; the visitor independently preserves each command, input,
    method and active_* child as ordinary rule input.
    """
    if not isinstance(value, dict) or not value:
        return False
    roles = [_field_role(k) for k in value]
    if not any(re.search(r"(?:^|_)(?:read|review|observed|capture|metadata)(?:_|$)", role)
               for role in roles):
        return False
    return True


def _explicit_metadata_inventory(value) -> bool:
    """A typed metadata-only inventory is an observed contract's file list."""
    if not isinstance(value, dict) or not any(
            re.search(r"(?:^|_)metadata_only$", _field_role(k)) and v is True for k, v in value.items()):
        return False
    arrays = [rows for rows in value.values() if isinstance(rows, list) and rows
              and all(isinstance(row, dict) and _path_identity(row.get("path"))
                      and any(type(row.get(k)) is int and row[k] >= 0 for k in ("bytes", "size"))
                      for row in rows)]
    return bool(arrays)


def _source_binding_inventory(value) -> bool:
    """Exact selection pins describe byte-bound source files, not a live protocol."""
    if not isinstance(value, dict) or not value:
        return False
    for row in value.values():
        if (not isinstance(row, dict) or set(row) != {"current", "selection_pin_exact", "previous_whole_direct_read"}
                or row["selection_pin_exact"] is not True
                or not isinstance(row["previous_whole_direct_read"], str)
                or not isinstance(row["current"], dict)
                or not _source_identity_path(row["current"].get("path"))
                or not _root_hash_inventory({row["current"]["path"]: row["current"]})):
            return False
    return True


def _version_metadata_slot(role, value) -> bool:
    """Named source/archive/Git versions carry byte metadata, not configuration.

    The slot name and its value grammar are both required. An arbitrary
    wrapper around a path/hash pair still acquires no observation role.
    This opens the container only; command and unknown children stay live.
    """
    return bool(isinstance(value, dict)
                and re.search(r"(?:^|_)(?:registry|registry_entry|registered_entry|registered[0-9]+_row|"
                              r"original|archive|index|parent|head|worktree|working_tree|working_file|current|wt|captured_head|"
                              r"initial|working_start|working_end|index_start_observation|index_end_observation)$", role)
                and _source_identity_path(value.get("path"))
                and isinstance(value.get("sha256"), str) and _SHA256.fullmatch(value["sha256"])
                and type(value.get("bytes")) is int and value["bytes"] >= 0)


def _git_source_selector(value) -> bool:
    if not isinstance(value, str) or ":" not in value:
        return False
    revision, member = value.split(":", 1)
    return bool((not revision or _git_oid(revision)) and _git_observed_path(member))


@lru_cache(maxsize=None)
def _git_commit_metadata(selector):
    """Read immutable Git objects without consulting today's index or worktree.

    None means the commit itself cannot be proved; False records a proven
    commit with no such blob. Historical index snapshots are compared with
    these immutable anchors rather than with the current mutable index.
    """
    revision, _, _ = selector.partition(":")
    if not _git_oid(revision):
        return None
    commit = subprocess.run(["git", "cat-file", "-t", revision], cwd=PROJECT_ROOT,
                            capture_output=True, check=False)
    if commit.returncode or commit.stdout.strip() != b"commit":
        return None
    result = subprocess.run(["git", "cat-file", "blob", selector], cwd=PROJECT_ROOT,
                            capture_output=True, check=False)
    if result.returncode:
        return False
    raw = result.stdout
    return len(raw), len(raw.splitlines()), hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=None)
def _git_commit_changes(parent, commit):
    """Return a proved single-parent commit's exact no-rename path/status set."""
    if not _git_oid(parent) or not _git_oid(commit):
        return None
    try:
        relation = subprocess.run(["git", "rev-list", "--parents", "-n", "1", commit],
                                  cwd=PROJECT_ROOT, capture_output=True, check=True).stdout.decode().split()
        if relation != [commit, parent]:
            return None
        raw = subprocess.run(["git", "diff-tree", "--no-commit-id", "--name-status", "--no-renames",
                              "-z", "-r", commit], cwd=PROJECT_ROOT, capture_output=True, check=True).stdout
        fields = raw.decode("utf-8").removesuffix("\0").split("\0")
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        return None
    if not fields or len(fields) % 2:
        return None
    changes = {}
    for status, path in zip(fields[::2], fields[1::2]):
        if status not in {"A", "M", "D", "T"} or not _git_observed_path(path) or path in changes:
            return None
        changes[path] = status
    return changes


def _git_fixed_source_inventory(value, commit):
    """Read source fingerprints already verified against one immutable Git tree.

    This supplies evidence for a later quoted Git selection list. It does not
    mask the inventory, its source prose, or any command contained beside it.
    """
    if not isinstance(value, dict) or not value or not _git_oid(commit):
        return None
    result = {}
    for path, row in value.items():
        if not _source_identity_path(path) or not isinstance(row, dict):
            return None
        fixed = [key for key in row if re.fullmatch(r"fixed[0-9]*(?:_blob)?", _field_role(key))]
        if len(fixed) != 1 or not _byte_fingerprint(row[fixed[0]]):
            return None
        meta = row[fixed[0]]
        actual = _git_commit_metadata(commit + ":" + path)
        if (not isinstance(actual, tuple) or meta["bytes"] != actual[0] or meta["sha256"] != actual[2]
                or ("lines" in meta and meta["lines"] != actual[1])):
            return None
        result[path] = meta
    return result


def _git_selection_observation(value, inherited_commit, inherited_sources=None):
    """Only a Git-bound past status list acquires an observation role.

    This classifies the selected/previously-untracked source identities. It
    does not authenticate a now-absent saved report or accept its prose and
    command siblings as current execution inputs.
    """
    if not isinstance(value, dict) or not _git_oid(value.get("head_before")):
        return set()
    if _committed_file_inventory(value) is not None:
        return {id(value["selected_paths"])}
    fields = ("selected_paths", "artifact_preexisting_untracked")
    present = fields + (("actual_removed_selected_paths",) if "actual_removed_selected_paths" in value else ())
    if not all(isinstance(value.get(key), list)
               and all(_git_observed_path(path) for path in value[key])
               and len(set(value[key])) == len(value[key]) for key in present):
        return set()
    commit = value.get("commit", inherited_commit)
    if not _git_oid(commit):
        return set()
    changes = _git_commit_changes(value["head_before"], commit)
    if (not changes or set(value["selected_paths"]) != set(changes)
            or set(value.get("actual_removed_selected_paths", [])) != {path for path, status in changes.items() if status == "D"}
            or set(value["artifact_preexisting_untracked"]) != {path for path, status in changes.items() if status == "A"}):
        return set()
    added = value["artifact_preexisting_untracked"]
    if "root_source_metadata" in value:
        sources = value["root_source_metadata"]
        if (not isinstance(sources, dict) or not sources
                or len({Path(path).name for path in added}) != len(added)
                or set(sources) != {Path(path).name for path in added}):
            return set()
        source_rows = {path: sources[Path(path).name] for path in added}
    elif (isinstance(inherited_sources, tuple) and inherited_sources[0] == commit
          and isinstance(inherited_sources[1], dict) and set(inherited_sources[1]) == set(added)):
        source_rows = inherited_sources[1]
    else:
        return set()
    for path in added:
        meta = source_rows[path]
        if not _byte_fingerprint(meta):
            return set()
        actual = _git_commit_metadata(commit + ":" + path)
        if (not isinstance(actual, tuple) or meta["bytes"] != actual[0] or meta["sha256"] != actual[2]
                or ("lines" in meta and meta["lines"] != actual[1])):
            return set()
    return {id(value[key]) for key in present}


def _committed_file_inventory(value):
    """A completed selection's whole inventory must match its actual commit.

    This recognizes recorded filenames and byte metadata only. It neither
    certifies a historical test claim nor opens command or explanatory fields.
    """
    if (not isinstance(value, dict) or not _git_oid(value.get("commit"))
            or not _git_oid(value.get("head_before"))
            or not isinstance(value.get("selected_paths"), list)
            or not value["selected_paths"] or not all(_git_observed_path(path) for path in value["selected_paths"])
            or len(set(value["selected_paths"])) != len(value["selected_paths"])
            or not isinstance(value.get("final_selected_file_stats"), dict)
            or not value["final_selected_file_stats"]):
        return None
    changes = _git_commit_changes(value["head_before"], value["commit"])
    rows = value["final_selected_file_stats"]
    if (not changes or set(value["selected_paths"]) != set(changes)
            or set(rows) != {path for path, status in changes.items() if status != "D"}):
        return None
    for path, meta in rows.items():
        if not _source_identity_path(path) or not _byte_fingerprint(meta):
            return None
        actual = _git_commit_metadata(value["commit"] + ":" + path)
        if (not isinstance(actual, tuple) or meta["bytes"] != actual[0] or meta["sha256"] != actual[2]
                or ("lines" in meta and meta["lines"] != actual[1])):
            return None
    return rows


def _git_bound_source_statistics(value):
    """Verify recorded source statistics against the declared immutable trees.

    A completed parent/commit relation can describe a pre-commit working file
    that is added by that commit. Every statistic must match one of those two
    trees; this identifies its source path without certifying execution claims.
    """
    if not isinstance(value, dict) or not _git_oid(value.get("head_before")):
        return set()
    revisions = [value["head_before"]]
    if _git_oid(value.get("commit")) and _git_commit_changes(value["head_before"], value["commit"]):
        revisions.append(value["commit"])
    result = set()
    for field in ("before_full_source_stats", "source_lines_before_commit"):
        rows = value.get(field)
        if (not isinstance(rows, dict) or not rows
                or not all(_source_identity_path(path) for path in rows)):
            continue
        valid = True
        for path, recorded in rows.items():
            if field == "source_lines_before_commit":
                if type(recorded) is not int or recorded < 0:
                    valid = False
                    break
            elif not _byte_fingerprint(recorded):
                valid = False
                break
            matches = False
            for revision in revisions:
                actual = _git_commit_metadata(revision + ":" + path)
                if not actual:
                    continue
                if field == "source_lines_before_commit":
                    matches = recorded == actual[1]
                else:
                    matches = (recorded["bytes"] == actual[0] and recorded["sha256"] == actual[2]
                               and ("lines" not in recorded or recorded["lines"] == actual[1]))
                if matches:
                    break
            if not matches:
                valid = False
                break
        if valid:
            result.add(id(rows))
    return result


def _readonly_parse_inventory(value) -> bool:
    """A closed syntax-read inventory records parsed and size-skipped filenames.

    Its explanatory scope remains live text. This classifies the identities;
    it does not certify that a parser ran or validate the files' contents.
    """
    if (not isinstance(value, dict) or set(value) != {
            "parsed_paths", "size_excluded", "nested_dirs_outside_scope", "scope"}
            or not isinstance(value["scope"], str)
            or not isinstance(value["parsed_paths"], list) or not value["parsed_paths"]
            or not all(_source_identity_path(path) and path.endswith(".json") for path in value["parsed_paths"])
            or len(set(value["parsed_paths"])) != len(value["parsed_paths"])
            or not isinstance(value["size_excluded"], list)
            or not all(isinstance(row, dict) and set(row) == {"path", "bytes"}
                       and _source_identity_path(row["path"]) and row["path"].endswith(".json")
                       and type(row["bytes"]) is int and row["bytes"] >= 0
                       for row in value["size_excluded"])
            or not isinstance(value["nested_dirs_outside_scope"], list)
            or not all(_git_observed_path(path) for path in value["nested_dirs_outside_scope"])):
        return False
    skipped = [row["path"] for row in value["size_excluded"]]
    return len(set(skipped)) == len(skipped) and not set(skipped) & set(value["parsed_paths"])


def _python_syntax_inventory(value) -> bool:
    """A closed AST-read census names sources, rather than execution inputs.

    Counts and source digests establish the columns' inventory role. They do
    not certify that parsing succeeded or that a past source still exists.
    The operation description and any active ancestors remain live text.
    """
    if (not isinstance(value, dict) or set(value) != {"method", "pythonFiles", "byRoot", "errors", "files"}
            or value["method"] != "AST syntax only; this is not full manual semantic review"
            or type(value["pythonFiles"]) is not int or value["pythonFiles"] <= 0
            or value["errors"] != [] or not isinstance(value["byRoot"], dict) or not value["byRoot"]
            or not all(isinstance(root, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", root)
                       and type(count) is int and count > 0 for root, count in value["byRoot"].items())
            or not isinstance(value["files"], list) or len(value["files"]) != value["pythonFiles"]):
        return False
    counts = {}
    paths = set()
    for row in value["files"]:
        if (not isinstance(row, dict) or set(row) != {"path", "sha256"}
                or not _source_identity_path(row["path"]) or not row["path"].endswith(".py")
                or row["path"] in paths or not isinstance(row["sha256"], str)
                or not _SHA256.fullmatch(row["sha256"])):
            return False
        paths.add(row["path"])
        root = row["path"].split("/", 1)[0]
        counts[root] = counts.get(root, 0) + 1
    return counts == value["byRoot"]


def _xlsx_formula_views(document):
    """Select cell-reference characters in byte-bound worksheet quotations.

    The full member's itertext must match. Only references outside Excel string
    literals in actual formula nodes are selected; patent prose and identity
    qualification fields are unrelated to this source-quotation relation.
    """
    if (not isinstance(document, dict) or document.get("format") != ".xlsx"
            or not _git_observed_path(document.get("path"))
            or not isinstance(document.get("sha256"), str) or not _SHA256.fullmatch(document["sha256"])
            or not isinstance(document.get("openingBlocks"), list)):
        return {}
    import io
    import zipfile
    import xml.etree.ElementTree as ET
    try:
        path = (PROJECT_ROOT / document["path"]).resolve()
        if not path.is_relative_to(PROJECT_ROOT.resolve()) or path.suffix.lower() != ".xlsx":
            return {}
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != document["sha256"]:
            return {}
        result = {}
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            for block in document["openingBlocks"]:
                if (not isinstance(block, dict) or set(block) != {"locator", "text"}
                        or not isinstance(block["locator"], str) or not isinstance(block["text"], str)
                        or not re.fullmatch(r"xl/worksheets/sheet[1-9][0-9]*\.xml", block["locator"])
                        or names.count(block["locator"]) != 1):
                    continue
                member = archive.read(block["locator"])
                if b"<!DOCTYPE" in member or b"<!ENTITY" in member:
                    continue
                tree = ET.fromstring(member)
                if tree.tag != "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}worksheet":
                    continue
                pieces = list(tree.itertext())
                if "\n".join(pieces) != block["text"]:
                    continue
                formulas = {id(node) for node in tree.iter() if node.tag in {
                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f",
                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}formula"}}
                # Preserve offsets only for the exact flat text serialization.
                # Other XML layouts retain their original lint view.
                if any(node.tail is not None for node in tree.iter()):
                    continue
                selected = set()
                offset = 0
                for node in tree.iter():
                    if node.text is not None:
                        if id(node) in formulas:
                            # Quoted formula strings are values, not references.
                            for token in re.finditer(r'"(?:[^"]|"")*"|(?<![A-Za-z0-9_.])\$?[PL]\$?[1-9][0-9]*(?![A-Za-z0-9_])', node.text):
                                if not token.group().startswith('"'):
                                    selected.update(range(offset + token.start(), offset + token.end()))
                        offset += len(node.text) + 1
                if selected:
                    result[id(block)] = "".join(" " if i in selected else char for i, char in enumerate(block["text"]))
        return result
    except (OSError, ValueError, TypeError, zipfile.BadZipFile, ET.ParseError, RuntimeError, KeyError):
        return {}


def _matches_git_commit(value) -> bool:
    if "spec" not in value or not value["spec"].split(":", 1)[0]:
        return True
    actual = _git_commit_metadata(value["spec"])
    if value["exists"] is False:
        return actual is False
    return bool(isinstance(actual, tuple) and value["bytes"] == actual[0]
                and value["sha256"] == actual[2]
                and ("lines" not in value or value["lines"] == actual[1]))


def _git_revision_state(value) -> bool:
    """A Git revision/index selector identifies an observed blob, not an argv."""
    if not isinstance(value, dict) or type(value.get("exists")) is not bool:
        return False
    names = set(value) & {"path", "spec"}
    if len(names) != 1:
        return False
    name = next(iter(names))
    if not (_source_identity_path(value[name]) if name == "path" else _git_source_selector(value[name])):
        return False
    if value["exists"] is False:
        return set(value) == {name, "exists"}
    flags = {"equal_fixed_bytes", "equals_prior_whole_review_sha"}
    return bool(set(value) <= {name, "exists", "bytes", "lines", "sha256"} | flags
                and _byte_fingerprint({k: v for k, v in value.items() if k not in names | flags})
                and all(type(value[k]) is bool for k in flags & value.keys()))


def _git_version_set(value, expected_sha=None) -> bool:
    """A closed version comparison validates its declared byte-equality flags."""
    if (not isinstance(value, dict) or len(value) < 2
            or not any(isinstance(row, dict) and isinstance(row.get("spec"), str)
                       and _git_oid(row["spec"].split(":", 1)[0]) and row.get("exists") is True
                       for row in value.values())):
        return False
    for name, row in value.items():
        if not re.fullmatch(r"(?:parent|fixed|head|index|working|private|observed|captured)\w*", name):
            return False
        if _git_revision_state(row):
            if not _matches_git_commit(row):
                return False
            continue
        if (name != "working" or not isinstance(row, dict)
                or set(row) != {"exists", "bytes", "lines", "sha256", "equals_prior_whole_review_sha"}
                or not _byte_fingerprint({k: v for k, v in row.items() if k != "equals_prior_whole_review_sha"})
                or type(row["equals_prior_whole_review_sha"]) is not bool):
            return False
    reference = [row for name, row in value.items() if re.match(r"fixed(?:\d|_|$)", name)
                 and row.get("exists") is True]
    for row in value.values():
        if "equal_fixed_bytes" in row:
            if len(reference) != 1 or row["equal_fixed_bytes"] != (
                    row["bytes"] == reference[0]["bytes"] and row["sha256"] == reference[0]["sha256"]):
                return False
        if "equals_prior_whole_review_sha" in row:
            if (not isinstance(expected_sha, str) or not _SHA256.fullmatch(expected_sha)
                    or row["equals_prior_whole_review_sha"] != (row["sha256"] == expected_sha)):
                return False
    return True


def _git_selected_state(value) -> bool:
    keys = {"captured_head", "states", "all_selected_bytes_equal", "expected_sha256"}
    if (not isinstance(value, dict) or set(value) != keys or not _git_oid(value["captured_head"])
            or not isinstance(value["states"], dict) or set(value["states"]) != {"head", "index", "working"}
            or not all(_byte_fingerprint(row) for row in value["states"].values())
            or type(value["all_selected_bytes_equal"]) is not bool
            or not isinstance(value["expected_sha256"], str) or not _SHA256.fullmatch(value["expected_sha256"])):
        return False
    versions = {(row["bytes"], row["sha256"]) for row in value["states"].values()}
    return value["all_selected_bytes_equal"] == (len(versions) == 1)


def _git_selected_states(value) -> bool:
    if not (isinstance(value, dict) and value and all(_source_identity_path(path)
            and _git_selected_state(row) for path, row in value.items())):
        return False
    for path, row in value.items():
        actual = _git_commit_metadata(row["captured_head"] + ":" + path)
        head = row["states"]["head"]
        if (not isinstance(actual, tuple) or head["bytes"] != actual[0] or head["sha256"] != actual[2]
                or ("lines" in head and head["lines"] != actual[1])):
            return False
    return True


def _audited_source_row(value) -> bool:
    """A fingerprinted lexical/import census describes a reviewed source file."""
    keys = {"internal_path", "internal_sha256", "copy_candidates", "literal_name_reference_count",
            "literal_name_references", "actual_ast_import_statement_count", "actual_ast_import_statements",
            "runtime_execution_verified"}
    return bool(isinstance(value, dict) and set(value) == keys
                and {"internal_path", "internal_sha256"} <= _observed_identity_fields(value)
                and value["runtime_execution_verified"] is False
                and isinstance(value["copy_candidates"], list)
                and isinstance(value["literal_name_references"], list)
                and type(value["literal_name_reference_count"]) is int
                and value["literal_name_reference_count"] == len(value["literal_name_references"])
                and all(_literal_reference_fields(row) for row in value["literal_name_references"])
                and isinstance(value["actual_ast_import_statements"], list)
                and type(value["actual_ast_import_statement_count"]) is int
                and value["actual_ast_import_statement_count"] == len(value["actual_ast_import_statements"]))


def _source_identifier(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", value) is not None


def _source_line_span(value) -> bool:
    return bool(isinstance(value, dict) and {"line", "end_line"} <= value.keys()
                and type(value["line"]) is int and type(value["end_line"]) is int
                and 0 < value["line"] <= value["end_line"])


def _source_location_row(value) -> bool:
    if not isinstance(value, dict):
        return False
    path = value.get("path")
    # Lexical searches commonly retain rg's explicit current-directory prefix.
    # It identifies the reported file here; Git object/path contracts continue
    # to require their original canonical spelling.
    if isinstance(path, str) and path.startswith("./"):
        path = path[2:]
    if (not _git_observed_path(path)
            or type(value.get("line")) is not int or value["line"] < 1):
        return False
    for field in ("reference_names", "script_names", "matched_categories"):
        if set(value) == {"path", "line", field}:
            return bool(isinstance(value[field], list) and value[field]
                        and all(isinstance(name, str) and name
                                and not any(ord(c) < 32 for c in name)
                                for name in value[field]))
    if set(value) == {"path", "line", "categories"}:
        return bool(isinstance(value["categories"], list) and value["categories"]
                    and all(_source_identifier(item) for item in value["categories"]))
    return bool(set(value) == {"path", "line", "mentioned_names"}
                and isinstance(value["mentioned_names"], list) and value["mentioned_names"]
                and all(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                        for name in value["mentioned_names"]))


def _rg_location_receipt(value) -> bool:
    """A closed completed rg result records source locations, not an active query.

    Every row and optional count is checked. Only its filename leaves acquire
    an observation role; matched names continue through the ordinary scanner.
    """
    required = {"rg_exit", "matches"}
    optional = {"total_matches", "output_limit", "all_paths"}
    if (not isinstance(value, dict) or not required <= value.keys()
            or not set(value) <= required | optional
            or type(value["rg_exit"]) is not int or value["rg_exit"] != 0
            or not isinstance(value["matches"], list) or not value["matches"]
            or not all(_source_location_row(row) for row in value["matches"])):
        return False
    if any(type(value[key]) is not int or value[key] < len(value["matches"])
           for key in ("total_matches", "output_limit") if key in value):
        return False
    if "all_paths" in value:
        paths = value["all_paths"]
        normalize = lambda path: path[2:] if path.startswith("./") else path
        if (not isinstance(paths, list) or not paths
                or not all(isinstance(path, str) and _source_identity_path(normalize(path)) for path in paths)
                or len({normalize(path) for path in paths}) != len(paths)
                or {normalize(path) for path in paths} != {
                    normalize(row["path"]) for row in value["matches"]}):
            return False
    return True


def _lexical_path_census(value) -> bool:
    """Closed filename/term-location candidates identify files, not contracts.

    The status explicitly leaves semantic adjudication open. Category, scope
    and explanatory strings keep their ordinary rules; only path leaves gain
    the lexical-location role.
    """
    if not isinstance(value, list) or not value:
        return False
    for row in value:
        if not isinstance(row, dict) or not _git_observed_path(row.get("path")):
            return False
        if set(row) == {"path", "category", "semantic_contract_status"}:
            if (row["category"] != "contract_or_protocol_filename_candidate"
                    or row["semantic_contract_status"] != "not_adjudicated"):
                return False
            continue
        if set(row) == {"path", "line_count", "locations", "semantic_frozen_contract_status"}:
            if row["semantic_frozen_contract_status"] != "not_adjudicated":
                return False
            locations = row["locations"]
            if (not isinstance(locations, list) or not locations or not all(
                    isinstance(item, dict) and set(item) == {"line", "category"}
                    and type(item["line"]) is int and item["line"] > 0
                    and _source_identifier(item["category"]) for item in locations)):
                return False
        elif set(row) == {"path", "category", "line_count", "sha256", "term_locations", "scope"}:
            if (row["category"] not in {"agent_instructions", "readme"}
                    or not isinstance(row["sha256"], str) or not _SHA256.fullmatch(row["sha256"])
                    or not isinstance(row["scope"], str)):
                return False
            locations = row["term_locations"]
            if not isinstance(locations, list) or not all(
                    isinstance(item, dict) and set(item) == {"line", "categories"}
                    and type(item["line"]) is int and item["line"] > 0
                    and isinstance(item["categories"], list) and item["categories"]
                    and all(_source_identifier(category) for category in item["categories"])
                    for item in locations):
                return False
        else:
            return False
        if (type(row["line_count"]) is not int or row["line_count"] < 1
                or any(item["line"] > row["line_count"] for item in locations)):
            return False
    return len({row["path"] for row in value}) == len(value)


def _source_action_review_row(value) -> bool:
    """A source-retention review quotes its lexical census, not its input/output roles."""
    keys = {"path", "primary_action", "secondary_action", "move", "delete", "merge", "input", "output", "deps",
            "tool_name_references", "output_references"}
    if (not isinstance(value, dict) or set(value) not in (
            keys | {"current_evidence"}, keys | {"measurement_scope"})
            or not _source_identity_path(value["path"]) or not value["path"].endswith(".py")
            or not all(isinstance(value[key], str) for key in (
                "primary_action", "secondary_action", "move", "delete", "merge", "output"))
            or not (isinstance(value["input"], str) or (isinstance(value["input"], list)
                and value["input"] and all(isinstance(item, str) for item in value["input"])))
            or not isinstance(value["deps"], list) or not value["deps"]
            or not all(isinstance(item, str) for item in value["deps"])):
        return False
    if "measurement_scope" in value and not isinstance(value["measurement_scope"], str):
        return False
    return all(isinstance(value[key], list) and all(_source_location_row(row) for row in value[key])
               for key in ("tool_name_references", "output_references"))


def _ast_function_version(value) -> bool:
    keys = {"qualified_function", "definition_ordinal", "line", "end_line", "node_type",
            "ast_sha256", "classification_hints"}
    return bool(isinstance(value, dict) and set(value) == keys and _source_line_span(value)
                and _source_identifier(value["qualified_function"])
                and type(value["definition_ordinal"]) is int and value["definition_ordinal"] > 0
                and value["node_type"] in {"FunctionDef", "AsyncFunctionDef"}
                and isinstance(value["ast_sha256"], str) and _SHA256.fullmatch(value["ast_sha256"])
                and isinstance(value["classification_hints"], list)
                and all(_source_identifier(item) for item in value["classification_hints"]))


def _ast_source_census_row(value) -> bool:
    """Closed AST locations record inspected code; their function bodies stay outside this schema."""
    if (not isinstance(value, dict) or not _source_identity_path(value.get("path"))
            or not value["path"].endswith(".py") or not _source_identifier(value.get("qualified_function"))):
        return False
    if set(value) == {"path", "qualified_function", "definition_ordinal", "status", "original", "current"}:
        return bool(_ast_function_version(value["original"]) and _ast_function_version(value["current"])
                    and type(value["definition_ordinal"]) is int and value["definition_ordinal"] > 0
                    and value["status"] == "same_ast_hash"
                    and value["original"]["ast_sha256"] == value["current"]["ast_sha256"]
                    and all(row["qualified_function"] == value["qualified_function"]
                            and row["definition_ordinal"] == value["definition_ordinal"]
                            for row in (value["original"], value["current"])))
    if set(value) != {"path", "qualified_function", "change_locations"}:
        return False
    changes = value["change_locations"]
    if not isinstance(changes, list) or not changes:
        return False
    for row in changes:
        if (not isinstance(row, dict) or set(row) != {"operation", "field_category", "original", "current",
                "original_owner_function", "current_owner_function", "categories"}
                or row["operation"] not in {"replace_ast_field", "replace_ast_node", "remove_ast_node"}
                or row["field_category"] not in {None, "literal_value"}
                or not isinstance(row["categories"], list) or not row["categories"]
                or not all(_source_identifier(item) for item in row["categories"])):
            return False
        for role in ("original", "current"):
            node = row[role]
            if node is None:
                if role != "current" or row["operation"] != "remove_ast_node" or row[role + "_owner_function"] is not None:
                    return False
                continue
            if (not isinstance(node, dict) or set(node) != {"line", "end_line", "node_type"}
                    or not _source_line_span(node) or not _source_identifier(node["node_type"])
                    or not _source_identifier(row[role + "_owner_function"])):
                return False
    return True


def _source_generation_review(value) -> bool:
    """A bounded generator-name/source-location review is separate from generator input."""
    keys = {"historical_postprocessor", "current_postprocessor", "installation_metadata", "literal_reference_sites",
            "explicit_CLI_command_sites_in_bounded_search", "search_arguments", "rg_exit_code", "limits"}
    if not isinstance(value, dict) or set(value) != keys:
        return False
    past, current, install = (value[k] for k in ("historical_postprocessor", "current_postprocessor", "installation_metadata"))
    if (not isinstance(past, dict) or not _git_observed_path(past.get("fixed_path"))
            or not _byte_fingerprint(past.get("metadata"))
            or not isinstance(current, dict) or set(current) != {"path", "metadata", "fixed_HEAD_current_path_exists",
                "index_current_metadata", "functions", "prior_direct_full_source_read", "execution_by_support"}
            or not _source_identity_path(current["path"]) or not _byte_fingerprint(current["metadata"])
            or type(current["fixed_HEAD_current_path_exists"]) is not bool
            or not _byte_fingerprint(current["index_current_metadata"])
            or current["execution_by_support"] is not False
            or not isinstance(current["functions"], list) or not current["functions"]
            or not all(isinstance(row, dict) and set(row) == {"name", "line", "end_line"}
                       and _source_identifier(row["name"]) and _source_line_span(row) for row in current["functions"])
            or not isinstance(current["prior_direct_full_source_read"], dict)
            or set(current["prior_direct_full_source_read"]) != {"lines", "sha256"}
            or type(current["prior_direct_full_source_read"]["lines"]) is not int
            or current["prior_direct_full_source_read"]["lines"] < 1
            or not isinstance(current["prior_direct_full_source_read"]["sha256"], str)
            or not _SHA256.fullmatch(current["prior_direct_full_source_read"]["sha256"])
            or not isinstance(install, dict) or install.get("entrypoint_executed") is not False
            or not _byte_fingerprint(install.get("entry_metadata"))):
        return False
    return bool(isinstance(value["literal_reference_sites"], list)
                and all(_source_location_row(row) for row in value["literal_reference_sites"])
                and value["explicit_CLI_command_sites_in_bounded_search"] == []
                and isinstance(value["search_arguments"], list) and value["search_arguments"]
                and value["search_arguments"][0] == "rg"
                and all(isinstance(arg, str) for arg in value["search_arguments"])
                and type(value["rg_exit_code"]) is int and value["rg_exit_code"] in {0, 1}
                and isinstance(value["limits"], list) and all(isinstance(item, str) for item in value["limits"]))


def _reference_identifier_location(value) -> bool:
    """A source-line lexical census discards row contents and retains matched names."""
    if (not isinstance(value, dict) or not _source_identity_path(value.get("path"))
            or type(value.get("line")) is not int or value["line"] < 1
            or not isinstance(value.get("matched_identifiers"), list) or not value["matched_identifiers"]
            or not all(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                       for name in value["matched_identifiers"])):
        return False
    if set(value) == {"path", "line", "callee", "matched_identifiers", "basis", "literal_values_discarded"}:
        return bool(value["literal_values_discarded"] is True and _source_identifier(value["callee"])
                    and isinstance(value["basis"], str))
    keys = {"path", "line", "matched_identifiers", "target_reference_candidates", "row_contents_discarded"}
    def candidate(row):
        if not isinstance(row, dict) or not isinstance(row.get("basis"), str):
            return False
        if set(row) == {"target", "basis"}:
            return _source_identity_path(row["target"])
        return bool(set(row) == {"candidates", "basis"} and isinstance(row["candidates"], list)
                    and row["candidates"] and all(_source_identity_path(path) for path in row["candidates"]))
    return bool(set(value) in (keys, keys | {"fixed_HEAD"})
                and ("fixed_HEAD" not in value or _git_oid(value["fixed_HEAD"]))
                and value["row_contents_discarded"] is True
                and isinstance(value["target_reference_candidates"], list) and value["target_reference_candidates"]
                and all(candidate(row) for row in value["target_reference_candidates"]))


def _ast_import_row(value) -> bool:
    if (not isinstance(value, dict) or type(value.get("line")) is not int or value["line"] < 1):
        return False
    def identifier(name):
        return isinstance(name, str) and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name)
    if set(value) == {"line", "category", "modules"}:
        return bool(value["category"] == "ast_import_statement"
                    and isinstance(value["modules"], list) and value["modules"]
                    and all(identifier(name) for name in value["modules"]))
    if set(value) == {"line", "category", "module", "relative_level", "symbols"}:
        return bool(value["category"] == "ast_from_import_statement"
                    and type(value["relative_level"]) is int and value["relative_level"] >= 0
                    and (identifier(value["module"]) or (value["module"] is None and value["relative_level"] > 0))
                    and isinstance(value["symbols"], list) and value["symbols"]
                    and all(name == "*" or identifier(name) for name in value["symbols"]))
    return False


def _ast_import_observation(value) -> bool:
    return bool(isinstance(value, dict) and set(value) == {"path", "import_statements"}
                and _source_identity_path(value["path"]) and value["path"].endswith(".py")
                and isinstance(value["import_statements"], list)
                and all(_ast_import_row(row) for row in value["import_statements"]))


def _copy_comparison(value) -> bool:
    return bool(isinstance(value, dict)
                and _source_identity_path(value.get("internal_path")) and _source_identity_path(value.get("path"))
                and all(isinstance(value.get(k), str) and _SHA256.fullmatch(value[k])
                        for k in ("internal_sha256", "candidate_sha256"))
                and type(value.get("byte_identical")) is bool
                and value["byte_identical"] == (value["internal_sha256"] == value["candidate_sha256"])
                and value.get("match_method") in {"same_basename", "same_relative_path", "exact_path"}
                and not any(_ACTIVE_ROLE.search(_field_role(k)) for k in value
                            if k not in {"match_method", "scope", "copy_or_sync_execution_status"}))


def _link_observation_row(value) -> bool:
    """A saved source-line/target/resolution tuple is a Markdown link observation."""
    return bool(isinstance(value, dict) and set(value) == {"source", "line", "target", "resolved", "exists"}
                and _source_identity_path(value["source"])
                and type(value["line"]) is int and value["line"] > 0
                and isinstance(value["target"], str) and value["target"]
                and _path_identity(value["resolved"]) and type(value["exists"]) is bool)


def _resolved_link_row(value) -> bool:
    return bool(isinstance(value, dict) and set(value) == {"target", "resolved", "exists"}
                and isinstance(value["target"], str) and value["target"]
                and _path_identity(value["resolved"]) and type(value["exists"]) is bool)


def _document_version_review(value) -> bool:
    """An entire source-read range binds links to compared document versions."""
    keys = {"path", "fresh_full_human_read", "parent", "fixed", "captured_head", "index", "working_tree",
            "head_equals_fixed", "index_equals_fixed", "working_tree_equals_fixed", "scope",
            "entire_parent_fixed_diff", "local_links", "local_link_count"}
    if (not isinstance(value, dict) or set(value) != keys or not _source_identity_path(value["path"])
            or not all(_byte_fingerprint(value[key]) for key in ("parent", "fixed", "captured_head", "index", "working_tree"))
            or not isinstance(value["fresh_full_human_read"], list) or len(value["fresh_full_human_read"]) != 2
            or not all(type(n) is int for n in value["fresh_full_human_read"])
            or not value["fixed"].get("lines")
            or value["fresh_full_human_read"] != [1, value["fixed"].get("lines")]
            or not isinstance(value["scope"], str) or not isinstance(value["entire_parent_fixed_diff"], str)
            or not _unified_diff_observation(value["entire_parent_fixed_diff"])
            or not isinstance(value["local_links"], list) or not all(_resolved_link_row(row) for row in value["local_links"])
            or type(value["local_link_count"]) is not int or value["local_link_count"] != len(value["local_links"])):
        return False
    fixed = value["fixed"]
    return all(type(value[flag]) is bool and value[flag] == (
        value[key]["bytes"] == fixed["bytes"] and value[key]["sha256"] == fixed["sha256"])
        for key, flag in (("captured_head", "head_equals_fixed"), ("index", "index_equals_fixed"),
                          ("working_tree", "working_tree_equals_fixed")))


def _source_version_review(value) -> bool:
    """Compared Git/beforeimage/archive fingerprints identify a source version."""
    if not isinstance(value, dict) or not _source_identity_path(value.get("path")):
        return False
    fixed = [key for key in value if re.fullmatch(r"fixed[0-9]+_blob", key)]
    parent = [key for key in value if re.fullmatch(r"parent[0-9]+_same_path", key)]
    registry = [key for key in value if re.fullmatch(r"preserved[0-9]+_registry_row", key)]
    if len(fixed) != 1 or len(parent) != 1 or len(registry) != 1:
        return False
    keys = {"path", "working_tree", "parent_path_present", "observed_HEAD_blob", "index_blob", "root_before_snapshot",
            "fixed_equals_before_snapshot", "fixed_equals_working_tree", "fixed_equals_observed_HEAD", "fixed_equals_index",
            "archive_member", "archive_bytes", "fixed_equals_archive", "history_interpretation", *fixed, *parent, *registry}
    if set(value) not in (keys, keys | {"static_AST", "full_AST_equal_root_before_and_archive"}):
        return False
    def fingerprint(meta, path=None):
        return bool(isinstance(meta, dict) and _byte_fingerprint({k: v for k, v in meta.items() if k != "path"})
                    and ("path" not in meta or _source_identity_path(meta["path"]))
                    and (path is None or meta.get("path") == path))
    if (not _byte_fingerprint(value[fixed[0]])
            or not fingerprint(value["working_tree"], value["path"])
            or not fingerprint(value[registry[0]], value["path"])
            or not fingerprint(value["root_before_snapshot"])
            or not all(_byte_fingerprint(value[key]) for key in ("observed_HEAD_blob", "index_blob", "archive_bytes"))
            or value["archive_member"] != value["path"] or not isinstance(value["history_interpretation"], str)
            or type(value["parent_path_present"]) is not bool
            or value["parent_path_present"] != (value[parent[0]] is not None)
            or (value[parent[0]] is not None and not _byte_fingerprint(value[parent[0]]))):
        return False
    reference = value[fixed[0]]
    registered = value[registry[0]]
    if (registered["bytes"] != reference["bytes"] or registered["sha256"] != reference["sha256"]
            or ("static_AST" in value and (not isinstance(value["static_AST"], dict)
                or type(value["full_AST_equal_root_before_and_archive"]) is not bool))):
        return False
    for version, flag in (("root_before_snapshot", "fixed_equals_before_snapshot"),
                          ("working_tree", "fixed_equals_working_tree"), ("observed_HEAD_blob", "fixed_equals_observed_HEAD"),
                          ("index_blob", "fixed_equals_index"), ("archive_bytes", "fixed_equals_archive")):
        meta = value[version]
        if type(value[flag]) is not bool or value[flag] != (meta["bytes"] == reference["bytes"] and meta["sha256"] == reference["sha256"]):
            return False
    return True


def _link_observation_container(role, value) -> bool:
    if not re.search(r"(?:^|_)links?(?:_|$)", role):
        return False
    rows = value.get("entries") if isinstance(value, dict) else value
    return bool(isinstance(rows, list) and rows and all(_link_observation_row(row) for row in rows)
                and (not isinstance(value, dict)
                     or (set(value) == {"count", "all_resolve", "entries"}
                         and type(value["count"]) is int and value["count"] == len(rows)
                         and type(value["all_resolve"]) is bool
                         and value["all_resolve"] == all(row["exists"] for row in rows))))


def _git_entry_metadata(value) -> bool:
    if not isinstance(value, dict) or not _source_identity_path(value.get("path")) or not _git_oid(value.get("git_blob_oid")):
        return False
    if set(value) == {"path", "mode", "type", "git_blob_oid"}:
        return value["mode"] in {"100644", "100755", "120000"} and value["type"] == "blob"
    return bool(set(value) == {"path", "mode", "git_blob_oid", "stage"}
                and value["mode"] in {"100644", "100755", "120000"}
                and type(value["stage"]) is int and 0 <= value["stage"] <= 3)


def _git_blob_metadata(value) -> bool:
    return bool(isinstance(value, dict) and set(value) == {"entry", "bytes", "sha256"}
                and _git_entry_metadata(value["entry"])
                and type(value["bytes"]) is int and value["bytes"] >= 0
                and isinstance(value["sha256"], str) and _SHA256.fullmatch(value["sha256"]))


def _git_blob_candidate(value) -> bool:
    return bool(isinstance(value, dict) and set(value) == {
        "path", "basis", "HEAD_metadata", "same_entire_bytes_as_working_tree",
        "old_path_current_working_exists", "old_path_current_index_entries"}
        and _source_identity_path(value["path"]) and _git_blob_metadata(value["HEAD_metadata"])
        and value["HEAD_metadata"]["entry"]["path"] == value["path"]
        and isinstance(value["basis"], list) and all(isinstance(item, str) for item in value["basis"])
        and type(value["same_entire_bytes_as_working_tree"]) is bool
        and type(value["old_path_current_working_exists"]) is bool
        and isinstance(value["old_path_current_index_entries"], list)
        and all(_git_entry_metadata(entry) for entry in value["old_path_current_index_entries"]))


def _source_relocation_observation(value) -> bool:
    """Current/former filenames and Git versions form a byte-preservation receipt."""
    keys = {"role", "current_path", "known_inverse_relocation_path", "working_tree",
            "fixed_HEAD_exact_path", "current_index_entries", "current_index_stage0",
            "working_tree_equals_fixed_HEAD_exact_path_entire_bytes",
            "working_tree_equals_current_index_stage0_entire_bytes", "corresponding_fixed_HEAD_candidates",
            "working_tree_metadata_at_end", "whole_working_bytes_stable_during_collection"}
    if (not isinstance(value, dict) or set(value) != keys
            or not all(_source_identity_path(value[k]) for k in ("current_path", "known_inverse_relocation_path"))
            or not isinstance(value["working_tree"], dict)
            or value["working_tree"].get("path") != value["current_path"]
            or not _root_hash_inventory({value["current_path"]: value["working_tree"]})
            or not isinstance(value["working_tree_metadata_at_end"], dict)
            or value["working_tree_metadata_at_end"].get("path") != value["current_path"]
            or not _root_hash_inventory({value["current_path"]: value["working_tree_metadata_at_end"]})
            or not isinstance(value["current_index_entries"], list)
            or not all(_git_entry_metadata(row) for row in value["current_index_entries"])
            or not all(value[k] is None or _git_blob_metadata(value[k])
                       for k in ("fixed_HEAD_exact_path", "current_index_stage0"))
            or not all(type(value[k]) is bool or value[k] is None for k in (
                "working_tree_equals_fixed_HEAD_exact_path_entire_bytes",
                "working_tree_equals_current_index_stage0_entire_bytes"))
            or type(value["whole_working_bytes_stable_during_collection"]) is not bool):
        return False
    rows = value["corresponding_fixed_HEAD_candidates"]
    if not isinstance(rows, list) or not all(_git_blob_candidate(row) for row in rows):
        return False
    current = value["working_tree"]
    def same_bytes(meta):
        return meta["bytes"] == current["bytes"] and meta["sha256"] == current["sha256"]
    for name in ("fixed_HEAD_exact_path", "current_index_stage0"):
        meta = value[name]
        expected = same_bytes(meta) if meta is not None else None
        flag = "working_tree_equals_" + name + "_entire_bytes"
        if (value[flag] != expected
                or (meta is not None and meta["entry"]["path"] != value["current_path"])):
            return False
    if value["whole_working_bytes_stable_during_collection"] != same_bytes(value["working_tree_metadata_at_end"]):
        return False
    return all(row["same_entire_bytes_as_working_tree"] == same_bytes(row["HEAD_metadata"]) for row in rows)


def _lexical_resolution_observation(value) -> bool:
    base = {"line", "column", "literal", "kind", "lexical_reference_only"}
    if (isinstance(value, dict) and set(value) == base | {"status"}
            and value["kind"] == "filename_candidate" and value["lexical_reference_only"] is True
            and type(value["line"]) is int and value["line"] > 0
            and type(value["column"]) is int and value["column"] >= 0
            and isinstance(value["literal"], str) and re.fullmatch(r"[A-Za-z0-9_./{}*?,\-]+", value["literal"])
            and any(char in value["literal"] for char in "*?{")
            and value["status"] == "Pattern not expanded or considered a literal-file validation"):
        return True
    keys = {"line", "column", "literal", "kind", "lexical_reference_only", "resolution_candidates",
            "any_working_candidate_exists"}
    literal = value.get("literal") if isinstance(value, dict) else None
    if isinstance(literal, str):
        literal = re.sub(r"^(?:\.\.?/)+", "", literal)
        literal = literal.rstrip("/") if value.get("kind") == "directory_candidate" else literal
    if (not isinstance(value, dict) or set(value) != keys
            or value["kind"] not in {"filename_candidate", "directory_candidate"}
            or not isinstance(value["literal"], str)
            or (value["kind"] == "directory_candidate" and not value["literal"].endswith("/"))
            or value["lexical_reference_only"] is not True or not _git_observed_path(literal)
            or type(value["line"]) is not int or value["line"] < 1
            or type(value["column"]) is not int or value["column"] < 0
            or type(value["any_working_candidate_exists"]) is not bool):
        return False
    rows = value["resolution_candidates"]
    return bool(isinstance(rows, list) and rows and all(isinstance(row, dict) and set(row) == {
        "path", "working_exists", "working_file", "working_directory", "HEAD_exists", "HEAD_blob", "index_entries"}
        and _git_observed_path(row["path"])
        and all(type(row[k]) is bool for k in ("working_exists", "working_file", "working_directory", "HEAD_exists"))
        and (row["HEAD_blob"] is None or _git_oid(row["HEAD_blob"]))
        and row["HEAD_exists"] == (row["HEAD_blob"] is not None)
        and isinstance(row["index_entries"], list) and all(isinstance(item, dict) and set(item) == {
            "mode", "git_blob", "stage"} and item["mode"] in {"100644", "100755", "120000"}
            and _git_oid(item["git_blob"]) and type(item["stage"]) is int and 0 <= item["stage"] <= 3
            for item in row["index_entries"])
        for row in rows) and value["any_working_candidate_exists"] == any(row["working_exists"] for row in rows))


def _fixed_review_scope(value) -> bool:
    """A fixed commit comparison with an explicit non-execution flag is a scope receipt."""
    return bool(isinstance(value, dict) and _git_oid(value.get("fixed_commit"))
                and _git_oid(value.get("parent_commit"))
                and value.get("forbidden_execution_performed") is False
                and _source_identity_path(value.get("actual_target")))


def _git_status_scope(value) -> bool:
    """The file scope of a completed Git-status metadata observation."""
    if (not isinstance(value, dict) or not isinstance(value.get("method"), str)
            or not value["method"].startswith("git status --porcelain=v1 -z;")
            or not all(_git_oid(value.get(k)) for k in ("observed_HEAD_start", "observed_HEAD_end"))
            or type(value.get("records")) is not int or value["records"] < 0
            or not isinstance(value.get("scope"), list) or not value["scope"]
            or not all(_git_observed_path(p) for p in value["scope"])):
        return False
    try:
        return all(isinstance(value.get(k), str) and datetime.fromisoformat(value[k]).tzinfo is not None
                   for k in ("started_at_utc", "finished_at_utc"))
    except ValueError:
        return False


def _process_receipt_command(value) -> list | None:
    """Return a completed process receipt's argv, never a current invocation.

    The recorded command has an exit status, elapsed time and both stream
    digests, each bound to its sibling stream metadata. Prose and unbound argv
    remain live inputs; only literal path arguments are observation identities.
    """
    if not isinstance(value, dict):
        return None
    candidates = [(k, value[k]) for k in ("stored_result", "result", "record") if isinstance(value.get(k), dict)]
    if len(candidates) != 1:
        return None
    name, result = candidates[0]
    field = "argv" if name == "record" else "command"
    argv = result.get(field)
    if (not isinstance(argv, list) or not argv or not all(isinstance(p, str) for p in argv)
            or type(result.get("returncode")) is not int
            or ((name != "record" or "elapsed_seconds" in result)
                and (type(result.get("elapsed_seconds")) not in (int, float)
                     or result["elapsed_seconds"] < 0))):
        return None
    for stream in ("stdout", "stderr"):
        meta = value.get(stream)
        checksum = result.get(stream + "_sha256")
        if (not isinstance(meta, dict) or not isinstance(checksum, str) or not _SHA256.fullmatch(checksum)
                or meta.get("sha256") != checksum
                or type(meta.get("bytes")) is not int or meta["bytes"] < 0):
            return None
    return argv


def _process_receipt_map(value) -> bool:
    """Every child in a result table is independently bound to saved streams."""
    return bool(isinstance(value, dict) and value
                and all(_process_receipt_command(row) is not None for row in value.values()))


def _reference_observation_fields(value) -> set[str]:
    """Locations and quoted lines in an explicitly typed lexical search hit."""
    if not isinstance(value, dict) or type(value.get("line")) is not int or value["line"] < 1:
        return set()
    if (value.get("lexical_reference_only") is True and _path_identity(value.get("literal"))
            and isinstance(value.get("resolution_candidates"), list)
            and value["resolution_candidates"] and all(
                isinstance(row, dict) and _git_observed_path(row.get("path"))
                for row in value["resolution_candidates"])):
        return {"literal"}
    if (not _path_identity(value.get("path")) or not isinstance(value.get("excerpt"), str)
            or type(value.get("line_bytes")) is not int or value["line_bytes"] < 0
            or not isinstance(value.get("matched_names"), list)
            or not value["matched_names"] or not all(isinstance(n, str) for n in value["matched_names"])
            or not isinstance(value.get("line_kind"), str)):
        return set()
    return {"path", "excerpt"}


def _git_reference_output(value) -> list | None:
    """A fixed-tree grep receipt is quoted output, not a live method definition."""
    if (not isinstance(value, dict) or not _git_oid(value.get("fixed_tree"))
            or not isinstance(value.get("terms"), list) or not value["terms"]
            or not all(isinstance(t, str) for t in value["terms"])
            or not isinstance(value.get("matches"), list) or not value["matches"]):
        return None
    for line in value["matches"]:
        if not isinstance(line, str):
            return None
        parts = line.split(":", 3)
        if (len(parts) != 4 or parts[0] != value["fixed_tree"]
                or not _git_observed_path(parts[1]) or not parts[2].isdigit() or int(parts[2]) < 1):
            return None
    return value["matches"]


def _consumer_locations(value) -> bool:
    """A list of source locations describing consumers found by a static review."""
    return bool(isinstance(value, list) and value and all(
        isinstance(row, dict) and _git_observed_path(row.get("path"))
        and (type(row.get("line")) is int and row["line"] > 0)
        and any(isinstance(row.get(k), str) for k in ("contract", "reference_category", "kind"))
        for row in value))


def _hash_comparison(value) -> bool:
    if not isinstance(value, dict) or not isinstance(value.get("current"), dict):
        return False
    current, expected = value["current"], value.get("expected")
    return bool(isinstance(expected, str) and _SHA256.fullmatch(expected)
                and _path_identity(current.get("path"))
                and isinstance(current.get("sha256"), str) and _SHA256.fullmatch(current["sha256"])
                and type(current.get("bytes")) is int and current["bytes"] >= 0
                and type(value.get("equal")) is bool and value["equal"] == (current["sha256"] == expected))


def _located_reference_text(value) -> set[str]:
    if (not isinstance(value, dict) or not any(_source_identity_path(value.get(k)) for k in ("path", "file", "source"))
            or type(value.get("line")) is not int or value["line"] < 1):
        return set()
    return {k for k in ("text", "reference_text") if isinstance(value.get(k), str)}


def _retained_process_output(value) -> dict[int, set[str]]:
    """A completed process's retained output is tied to recorded log line bounds."""
    if (not isinstance(value, dict) or type(value.get("exit_code")) is not int
            or not isinstance(value.get("log"), dict)
            or not _source_identity_path(value["log"].get("path"))
            or any(type(value["log"].get(k)) is not int for k in ("line", "last_line"))
            or not 0 < value["log"]["line"] <= value["log"]["last_line"]
            or not isinstance(value.get("retained_failure_output"), list)):
        return {}
    rows = value["retained_failure_output"]
    if not all(isinstance(row, dict) and set(row) == {"line", "text"}
               and type(row["line"]) is int and value["log"]["line"] <= row["line"] <= value["log"]["last_line"]
               and isinstance(row["text"], str) for row in rows):
        return {}
    if len({row["line"] for row in rows}) != len(rows):
        return {}
    return {id(row): {"text"} for row in rows}


def _log_line_range(value, parent=None) -> bool:
    if (not isinstance(value, dict) or set(value) not in (
            {"path", "line"}, {"path", "line", "last_line"})
            or not _source_identity_path(value["path"]) or type(value["line"]) is not int
            or type(value.get("last_line", value["line"])) is not int
            or not 0 < value["line"] <= value.get("last_line", value["line"])):
        return False
    return parent is None or (value["path"] == parent["path"]
                             and parent["line"] <= value["line"]
                             and value.get("last_line", value["line"]) <= parent.get("last_line", parent["line"]))


def _source_analysis_locator_fields(value) -> set[str]:
    """Closed static-review rows locate inspected source; their explanations remain live."""
    if not isinstance(value, dict):
        return set()
    findings = _static_finding_locator_fields(value)
    if findings:
        return findings
    keys = set(value)
    def lines(items):
        return isinstance(items, list) and bool(items) and all(type(n) is int and n > 0 for n in items)
    def text(*names):
        return all(isinstance(value[name], str) for name in names)
    if keys == {"id", "path", "lines", "basis", "status"}:
        if text("id", "basis", "status") and lines(value["lines"]) and _source_identity_path(value["path"]):
            return {"path"}
    if keys == {"id", "paths", "line_sets", "basis", "status"}:
        if (text("id", "basis", "status") and isinstance(value["paths"], list) and value["paths"]
                and all(_source_identity_path(path) for path in value["paths"])
                and isinstance(value["line_sets"], list) and len(value["paths"]) == len(value["line_sets"])
                and all(lines(row) for row in value["line_sets"])):
            return {"paths"}
    if keys == {"id", "source", "fixed_lines", "finding"}:
        if text("id", "finding") and lines(value["fixed_lines"]) and _source_identity_path(value["source"]):
            return {"source"}
    if keys == {"file", "function", "lines", "calls"}:
        if (_source_identity_path(value["file"]) and lines(value["lines"]) and text("calls", "function")
                and all(_source_identifier(part) for part in value["function"].split("/"))):
            return {"file"}
    if keys == {"file", "lines", "finding", "new_regression", "executed_counterexample"}:
        if (value["new_regression"] is False and value["executed_counterexample"] is False
                and text("finding") and lines(value["lines"]) and _source_identity_path(value["file"])):
            return {"file"}
    if keys == {"path", "line", "role"}:
        if (_source_identity_path(value["path"]) and type(value["line"]) is int and value["line"] > 0
                and text("role")):
            return {"path"}
    if keys == {"path", "lines", "modules"}:
        if (_source_identity_path(value["path"]) and lines(value["lines"])
                and isinstance(value["modules"], list) and value["modules"]
                and all(_source_identifier(part) for module in value["modules"] if isinstance(module, str)
                        for part in module.split("."))
                and all(isinstance(module, str) and module for module in value["modules"])):
            return {"path"}
    if keys == {"path", "category", "root_reported_reason", "scope"}:
        if _source_identity_path(value["path"]) and text("category", "root_reported_reason", "scope"):
            return {"path"}
    if keys == {"member", "sha256", "reason"}:
        if (_source_identity_path(value["member"]) and isinstance(value["sha256"], str)
                and _SHA256.fullmatch(value["sha256"]) and text("reason")):
            return {"member"}
    if keys == {"symbol", "path", "working_tree_kind", "HEAD_descendant_count", "index_descendant_path_count", "HEAD_file_exists", "index_file_exists"}:
        if (_source_identifier(value["symbol"]) and _source_identity_path(value["path"])
                and value["working_tree_kind"] in {"file", "directory", "missing"}
                and all(type(value[key]) is int and value[key] >= 0 for key in ("HEAD_descendant_count", "index_descendant_path_count"))
                and all(type(value[key]) is bool for key in ("HEAD_file_exists", "index_file_exists"))):
            return {"path"}
    rename_keys = {"observed_path", "history_start_path", "fixed_comparison_HEAD", "history_command_exit_code", "existing_rename_commit_hashes", "existing_rename_commit_count", "method"}
    if keys == rename_keys:
        commits = value["existing_rename_commit_hashes"]
        if (all(_source_identity_path(value[key]) for key in ("observed_path", "history_start_path"))
                and _git_oid(value["fixed_comparison_HEAD"]) and type(value["history_command_exit_code"]) is int
                and isinstance(commits, list) and all(_git_oid(commit) for commit in commits)
                and type(value["existing_rename_commit_count"]) is int and value["existing_rename_commit_count"] == len(commits)
                and isinstance(value["method"], str)):
            return {"observed_path", "history_start_path"}
    pair_keys = {"old_HEAD_path", "current_path", "same_full_bytes"}
    if keys in (pair_keys, pair_keys | {"mapping_basis", "current_path_in_index", "current_path_in_captured_HEAD"}):
        if (all(_source_identity_path(value[key]) for key in ("old_HEAD_path", "current_path"))
                and type(value["same_full_bytes"]) is bool
                and (keys == pair_keys or (isinstance(value["mapping_basis"], str)
                    and all(type(value[key]) is bool for key in ("current_path_in_index", "current_path_in_captured_HEAD"))))):
            return {"old_HEAD_path", "current_path"}
    return set()


def _static_finding_locator_fields(value) -> set[str]:
    """Line-anchored prior-source findings retain unexecuted-candidate flags and live prose."""
    if not isinstance(value, dict):
        return set()
    identity = set(value) & {"path", "source", "sources", "file"}
    body = set(value) & {"finding", "static_basis"}
    location = set(value) & {"line", "lines"}
    if len(identity) != 1 or len(body) != 1 or len(location) != 1 or "id" not in value:
        return set()
    key = next(iter(identity))
    paths = value[key] if key == "sources" else [value[key]]
    if not isinstance(paths, list) or not paths or not all(_source_identity_path(path) for path in paths):
        return set()
    def lines(row):
        return isinstance(row, list) and bool(row) and all(type(n) is int and n > 0 for n in row)
    locations = [value["line"]] if "line" in value else value["lines"]
    if not (lines(locations) or (isinstance(locations, dict) and locations and all(
            _source_identifier(label) and lines(row) for label, row in locations.items()))):
        return set()
    prose = {"id", "finding", "basis", "static_basis", "unexecuted_counterexample_shape", "interpretation",
             "unexecuted_example", "example_scope", "origin", "recommendation", "impact_limit"}
    flags = {"new_regression_claim", "actual_interruption_experiment", "actual_stored_input_anomaly_checked",
             "actual_hash_or_question_mismatch", "fixture_or_actual_impact_measured", "fixture_executed",
             "actual_schema_name_or_null_row_presence_checked", "actual_log_codes_reviewed",
             "dynamic_or_research_impact_measured", "actual_data_fault_claimed", "research_adoption_or_success_claimed"}
    for field, child in value.items():
        if field in identity or field in location:
            continue
        if field in prose:
            if not isinstance(child, str):
                return set()
        elif field in flags:
            if child is not False:
                return set()
        elif field == "actual_source_assert_count":
            if type(child) is not int or child < 0:
                return set()
        elif re.fullmatch(r"introduced_by[0-9]+", field):
            if child is not False and not isinstance(child, str):
                return set()
        elif field == "direct_AST_call_record_reads":
            if not isinstance(child, list) or not all(isinstance(row, dict) and set(row) == {"line", "expression"}
                    and type(row["line"]) is int and row["line"] > 0 and isinstance(row["expression"], str) for row in child):
                return set()
        else:
            return set()
    return identity


def _source_analysis_note(value) -> bool:
    return bool(isinstance(value, dict) and set(value) == {"finding", "new_regression", "executed_counterexample"}
                and isinstance(value["finding"], str) and value["new_regression"] is False
                and value["executed_counterexample"] is False)


def _source_use_review(value) -> bool:
    keys = {"recommendation", "direct_static_callers", "actual_execution_evidence_limit"}
    return bool(isinstance(value, dict) and set(value) == keys
                and all(isinstance(value[key], str) for key in keys - {"direct_static_callers"})
                and isinstance(value["direct_static_callers"], list) and value["direct_static_callers"]
                and all(_source_analysis_locator_fields(row) == {"file"}
                        and set(row) == {"file", "function", "lines", "calls"}
                        for row in value["direct_static_callers"]))


def _source_registration_inventory(value) -> bool:
    """Recorded registry path, digest and selected registered byte rows form an inventory."""
    if (not isinstance(value, dict) or not {"path", "sha256"} < value.keys()
            or not _source_identity_path(value["path"]) or not isinstance(value["sha256"], str)
            or not _SHA256.fullmatch(value["sha256"])):
        return False
    arrays, counts = 0, 0
    for key, child in value.items():
        if key in {"path", "sha256"}:
            continue
        if re.fullmatch(r"[A-Za-z_]\w*_count", key):
            if type(child) is not int or child < 0:
                return False
            counts += 1
        elif re.fullmatch(r"(?:[A-Za-z_]\w*_)?(?:registered|preserved)_rows", key):
            if (not isinstance(child, list) or not child
                    or not all(isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"}
                               and _source_identity_path(row["path"])
                               and _byte_fingerprint({field: val for field, val in row.items() if field != "path"})
                               for row in child)):
                return False
            arrays += 1
        else:
            return False
    return arrays > 0 and counts > 0


def _fixed_git_source_scope(value) -> bool:
    """A captured commit/parent and source-location scope describe the reviewed revision."""
    if _fixed_source_relocation_scope(value):
        return True
    if not isinstance(value, dict):
        return False
    revisions, sources = 0, 0
    for key, child in value.items():
        if re.fullmatch(r"(?:commit|parent)[0-9]*", key):
            if not _git_oid(child):
                return False
            revisions += 1
        elif key in {"fixture", "readme"} or re.fullmatch(r"[A-Za-z_]\w*_source", key):
            if not _source_identity_path(child):
                return False
            sources += 1
        elif key == "git_changes":
            if not isinstance(child, str):
                return False
        else:
            return False
    return revisions >= 2 and sources > 0


def _fixed_source_relocation_scope(value) -> bool:
    keys = {"commit", "parent", "old_path", "new_path", "source_metadata", "subject"}
    if (not isinstance(value, dict) or set(value) != keys
            or not all(_git_oid(value[key]) for key in ("commit", "parent"))
            or not all(_git_observed_path(value[key]) for key in ("old_path", "new_path"))
            or not isinstance(value["subject"], str) or not _byte_fingerprint(value["source_metadata"])):
        return False
    changes = _git_commit_changes(value["parent"], value["commit"])
    if changes is None or changes.get(value["old_path"]) != "D" or changes.get(value["new_path"]) != "A":
        return False
    metadata = value["source_metadata"]
    for revision, path in ((value["parent"], value["old_path"]), (value["commit"], value["new_path"])):
        observed = _git_commit_metadata(revision + ":" + path)
        if not observed or observed[0] != metadata["bytes"] or observed[2] != metadata["sha256"]:
            return False
        if "lines" in metadata and observed[1] != metadata["lines"]:
            return False
    return True


def _source_pin_comparison(value) -> bool:
    if (not isinstance(value, dict) or set(value) != {"path", "observed_pins", "all_exact"}
            or not _source_identity_path(value["path"]) or not isinstance(value["observed_pins"], dict)
            or len(value["observed_pins"]) < 2 or type(value["all_exact"]) is not bool):
        return False
    pins = value["observed_pins"]
    return bool(all(re.fullmatch(r"fixed[0-9]*|observed_head|index|working", key)
                    and isinstance(digest, str) and _SHA256.fullmatch(digest) for key, digest in pins.items())
                and value["all_exact"] == (len(set(pins.values())) == 1))


def _source_pin_capture(value) -> bool:
    """A timestamped end capture contains version metadata and recorded pin comparisons."""
    keys = {"captured_utc", "head", "head_after_capture", "branch", "index_cache_metadata",
            "target_versions", "all_target_versions_exact"}
    if (not isinstance(value, dict) or not keys <= value.keys()
            or not _git_oid(value["head"]) or value["head_after_capture"] != value["head"]
            or not isinstance(value["branch"], str) or not _byte_fingerprint(value["index_cache_metadata"])
            or not isinstance(value["target_versions"], dict) or not value["target_versions"]
            or not all(_byte_fingerprint(meta) for meta in value["target_versions"].values())
            or type(value["all_target_versions_exact"]) is not bool):
        return False
    try:
        if not isinstance(value["captured_utc"], str) or datetime.fromisoformat(value["captured_utc"]).tzinfo is None:
            return False
    except ValueError:
        return False
    versions = list(value["target_versions"].values())
    if value["all_target_versions_exact"] != all(
            (row["bytes"], row["sha256"]) == (versions[0]["bytes"], versions[0]["sha256"]) for row in versions):
        return False
    comparisons = 0
    for key in value.keys() - keys:
        child = value[key]
        if re.fullmatch(r"source[0-9]*_pin_reuse_end", key):
            if not isinstance(child, list) or not child or not all(_source_pin_comparison(row) for row in child):
                return False
            comparisons += 1
        elif re.fullmatch(r"[A-Za-z_]\w*_metadata", key):
            if not isinstance(child, dict) or not child or not all(_byte_fingerprint(row) for row in child.values()):
                return False
        elif re.fullmatch(r"all_[A-Za-z_]\w*_(?:preserved|observed)", key):
            if type(child) is not int or child < 0:
                return False
        elif key == "other_existing_evidence_changed_during_observation":
            if (not isinstance(child, dict) or not all(_source_identity_path(path)
                    and isinstance(row, dict) and set(row) == {"before", "now"}
                    and all(_byte_fingerprint(meta) for meta in row.values())
                    and (row["before"]["bytes"], row["before"]["sha256"]) != (row["now"]["bytes"], row["now"]["sha256"])
                    for path, row in child.items())):
                return False
        elif (re.fullmatch(r"[A-Za-z_]\w*_(?:claim|by_support|authorized_separately|immutability)", key)
              and type(child) is bool):
            continue
        else:
            return False
    return comparisons > 0


def _source_presence_matrix(value) -> bool:
    """Immutable Git tree checks anchor a recorded path-existence matrix."""
    if not isinstance(value, dict) or not value:
        return False
    anchors, paths = 0, None
    for revision, row in value.items():
        if (not (_git_oid(revision) or revision in {"HEAD", "index"}) or not isinstance(row, dict) or not row
                or not all(_git_observed_path(path) and type(present) is bool for path, present in row.items())):
            return False
        if paths is None:
            paths = set(row)
        elif set(row) != paths:
            return False
        if _git_oid(revision):
            for path, present in row.items():
                observed = _git_commit_metadata(revision + ":" + path)
                if observed is None or bool(observed) != present:
                    return False
            anchors += 1
    return anchors >= 2


def _source_reference_evidence(value) -> bool:
    if (not isinstance(value, dict) or set(value) != {"scope", "lines", "path_locations", "retention_basis"}
            or not all(isinstance(value[key], str) for key in ("scope", "lines", "retention_basis"))
            or not value["lines"] or not _source_presence_matrix(value["path_locations"])):
        return False
    for line in value["lines"].splitlines():
        path, separator, remainder = line.partition(":")
        number, sep, _ = remainder.partition(":")
        if not separator or not sep or not _source_identity_path(path) or not number.isdecimal() or int(number) < 1:
            return False
    return True


def _raw_static_read_map(value) -> bool:
    """A closed byte/line inventory records a prior raw document read, not its instructions."""
    if not isinstance(value, dict) or not value:
        return False
    for path, row in value.items():
        base = {"bytes", "physical_lines", "sha256"}
        if (not _source_identity_path(path) or not isinstance(row, dict)
                or not _byte_fingerprint({"bytes": row.get("bytes"), "lines": row.get("physical_lines"),
                                          "sha256": row.get("sha256")})):
            return False
        if set(row) == base | {"direct_complete_raw_static_read_this_task", "strict_JSON_parse_duplicate_keys_nonfinite_rejected", "top_keys_in_order"}:
            if (row["direct_complete_raw_static_read_this_task"] is not True
                    or row["strict_JSON_parse_duplicate_keys_nonfinite_rejected"] is not True
                    or not isinstance(row["top_keys_in_order"], list) or not row["top_keys_in_order"]
                    or not all(_source_identifier(key) for key in row["top_keys_in_order"])):
                return False
        elif set(row) == base | {"direct_complete_static_read_this_task", "historical_execution_claims_not_independently_revalidated"}:
            if (row["direct_complete_static_read_this_task"] is not True
                    or row["historical_execution_claims_not_independently_revalidated"] is not True):
                return False
        else:
            return False
    return True


def _native_static_source_review(value) -> bool:
    keys = {"path", "direct_whole_static_read", "freeze", "run", "important_separation"}
    return bool(isinstance(value, dict) and set(value) == keys and _source_identity_path(value["path"])
                and value["direct_whole_static_read"] is True
                and all(isinstance(value[key], str) for key in ("freeze", "run", "important_separation")))


def _recorded_archive_registry(value) -> bool:
    keys = {"registry", "archive", "preserved_files", "target_two_bytes_exact",
            "registered_historical_status_not_current_execution_certificate"}
    if not isinstance(value, dict):
        return False
    if set(value) == keys:
        if (type(value["preserved_files"]) is not int or value["preserved_files"] < 0
                or type(value["target_two_bytes_exact"]) is not bool
                or value["registered_historical_status_not_current_execution_certificate"] is not True):
            return False
    else:
        count = [key for key in value if re.fullmatch(r"registered[0-9]+_count", key)]
        if (len(count) != 1 or set(value) != {"registry", "archive", count[0], "archive_member_count",
                "target_archive_exact", "history_registration_does_not_certify_current_execution"}
                or any(type(value[key]) is not int or value[key] < 0 for key in (count[0], "archive_member_count"))
                or type(value["target_archive_exact"]) is not bool
                or value["history_registration_does_not_certify_current_execution"] is not True):
            return False
    return all(isinstance(value[key], dict) and _source_identity_path(value[key].get("path"))
               and _byte_fingerprint({k: v for k, v in value[key].items() if k != "path"})
               for key in ("registry", "archive"))


def _source_locator_summary(value) -> bool:
    """Source-location rows plus counted/boolean observations form a metadata summary."""
    if not isinstance(value, dict) or not value:
        return False
    locations = 0
    for key, child in value.items():
        if key.endswith("_metadata") and isinstance(child, list) and child and all(_source_analysis_locator_fields(row) for row in child):
            locations += 1
        elif type(child) is bool or (type(child) is int and child >= 0):
            continue
        elif (key.endswith("_counts") and isinstance(child, dict) and child
                and all(_source_identifier(label) and type(count) is int and count >= 0 for label, count in child.items())):
            continue
        else:
            return False
    return locations > 0


def _fixed_source_metadata_row(value, commit) -> set[str]:
    """An immutable Git blob anchors the source identities in a before/after inventory."""
    if not isinstance(value, dict) or not _git_oid(commit):
        return set()
    fixed = [key for key in value if re.fullmatch(r"fixed[0-9]+_path", key)]
    parent = [key for key in value if re.fullmatch(r"parent[0-9]+_blob", key)]
    if len(fixed) != 1 or len(parent) != 1:
        return set()
    prefix = fixed[0][:-5]
    keys = {fixed[0], "parent_path", prefix + "_blob", parent[0], "saved_head_before", "saved_pending_before",
            "HEAD_start_blob", "index_start_blob", "working_start_file", prefix + "_former_path",
            "index_former_path", "working_former_path"}
    if set(value) != keys or not all(_source_identity_path(value[key]) for key in (fixed[0], "parent_path")):
        return set()
    if not all(_byte_fingerprint(value[key]) for key in (prefix + "_blob", parent[0], "HEAD_start_blob", "index_start_blob", "working_start_file")):
        return set()
    for key in ("saved_head_before", "saved_pending_before"):
        row = value[key]
        if (not isinstance(row, dict) or not _source_identity_path(row.get("path"))
                or not _byte_fingerprint({k: v for k, v in row.items() if k not in {"path", "byte_equal_parent"}})):
            return set()
        if "byte_equal_parent" in row:
            equal = (row["bytes"], row["sha256"]) == (value[parent[0]]["bytes"], value[parent[0]]["sha256"])
            if type(row["byte_equal_parent"]) is not bool or row["byte_equal_parent"] != equal:
                return set()
    if any(value[key] != {"exists": False} for key in (prefix + "_former_path", "index_former_path", "working_former_path")):
        return set()
    actual = _git_commit_metadata(commit + ":" + value[fixed[0]])
    meta = value[prefix + "_blob"]
    return {fixed[0], "parent_path"} if actual and actual == (meta["bytes"], meta.get("lines"), meta["sha256"]) else set()


def _captured_source_end_states(value, commit) -> bool:
    if not isinstance(value, dict) or not value or not _git_oid(commit):
        return False
    for path, row in value.items():
        if not _source_identity_path(path) or not isinstance(row, dict):
            return False
        fixed = [key for key in row if re.fullmatch(r"fixed[0-9]+_blob", key)]
        if len(fixed) != 1:
            return False
        prefix = fixed[0][:-5]
        flag = "HEAD_index_working_all_equal_" + prefix
        keys = {"working_file_unchanged_during_finalization", fixed[0], "HEAD_end_blob", "index_end_blob", "working_end_file", flag}
        if (set(row) != keys or type(row["working_file_unchanged_during_finalization"]) is not bool
                or not all(_byte_fingerprint(row[key]) for key in (fixed[0], "HEAD_end_blob", "index_end_blob", "working_end_file"))
                or type(row[flag]) is not bool):
            return False
        meta = row[fixed[0]]
        if _git_commit_metadata(commit + ":" + path) != (meta["bytes"], meta.get("lines"), meta["sha256"]):
            return False
        if row[flag] != all((row[key]["bytes"], row[key]["sha256"]) == (meta["bytes"], meta["sha256"])
                           for key in ("HEAD_end_blob", "index_end_blob", "working_end_file")):
            return False
    return True


def _git_bound_source_version_frame(value, commit) -> bool:
    """Open a source comparison around an actual immutable blob; never quote its prose.

    A compared file has one source identity, a fixed-version byte fingerprint
    matching Git, and another fingerprinted version. Additional commands,
    definitions and unknown children keep their normal traversal and rules.
    This is a location role, not certification of all comparison assertions.
    """
    if not isinstance(value, dict) or not _git_oid(commit):
        return False
    paths = {value[key] for key in ("path", "new_path") if _source_identity_path(value.get(key))}
    versions, fixed = [], []
    for key, child in value.items():
        role = _field_role(key)
        if not re.fullmatch(r"fixed(?:[0-9]*(?:_blob|_after_commit)?|_head)|parent[0-9]*(?:_blob|_old_blob|_same_path)?|"
                            r"current(?:_head|_head_blob)?|observed_head_blob|head|index(?:_blob)?|"
                            r"index_(?:start|end)_observation|working(?:_tree|_start|_end)?|initial|"
                            r"wt|root_before(?:_snapshot)?|archive(?:_bytes|_member_byte_meta)?", role):
            continue
        if not isinstance(child, dict):
            continue
        meta = {k: v for k, v in child.items() if k != "path"}
        absent = meta == {"exists": False, "bytes": None, "lines": None, "sha256": None}
        if not _byte_fingerprint(meta) and not absent:
            continue
        if "path" in child:
            if not _source_identity_path(child["path"]):
                return False
            if role.startswith("fixed") or role in {"current", "working", "working_tree", "wt"}:
                paths.add(child["path"])
        versions.append(meta)
        if role.startswith("fixed"):
            fixed.append(meta)
    if len(paths) != 1 or len(versions) < 2 or len(fixed) != 1:
        return False
    actual = _git_commit_metadata(commit + ":" + next(iter(paths)))
    meta = fixed[0]
    if meta.get("exists") is False:
        return actual is False
    return bool(actual and actual[0] == meta["bytes"] and actual[2] == meta["sha256"]
                and ("lines" not in meta or actual[1] == meta["lines"]))


def _git_compared_source_inventory(value):
    """Bind a completed before/fixed source review to both immutable Git trees.

    The returned frames contain source identities and fingerprints only. Their
    explanatory children and any added instruction remain ordinary scanner input.
    Working-tree fingerprints describe the recorded observation; they do not
    inherit the fixed blob's semantic authority.
    """
    if not isinstance(value, dict) or not isinstance(value.get("capture"), dict):
        return None
    capture, rows = value["capture"], value.get("source_files")
    commits = {"before": capture.get("fixed_before_HEAD"), "fixed": capture.get("fixed_analysis_HEAD")}
    if (capture.get("fixed_analysis_is_immutable_blobs") is not True
            or not all(_git_oid(commit) for commit in commits.values())
            or not isinstance(rows, list) or not rows):
        return None
    frames, nodes, bounds = {id(rows)}, set(), {}
    for row in rows:
        if not isinstance(row, dict) or not _source_identity_path(row.get("path")):
            return None
        path = row["path"]
        if path in bounds:
            return None
        for role, commit in commits.items():
            meta = row.get(role)
            if (not isinstance(meta, dict) or meta.get("path") != path
                    or not _byte_fingerprint({key: child for key, child in meta.items() if key != "path"})
                    or type(meta.get("lines")) is not int or meta["lines"] < 1
                    or _git_commit_metadata(commit + ":" + path) != (meta["bytes"], meta["lines"], meta["sha256"])):
                return None
        equal = (row["before"]["bytes"], row["before"]["sha256"]) == (row["fixed"]["bytes"], row["fixed"]["sha256"])
        if type(row.get("before_fixed_bytes_equal")) is not bool or row["before_fixed_bytes_equal"] != equal:
            return None
        frames.update((id(row), id(row["before"]), id(row["fixed"])))
        nodes.add(id(row))
        bounds[path] = row["fixed"]["lines"]
    return frames, nodes, bounds, commits["fixed"]


def _bound_source_locator_fields(value, bounds, commit=None) -> set[str]:
    """Closed review coordinates identify lines in a verified immutable source."""
    if not isinstance(value, dict) or not _source_identity_path(value.get("source")):
        return set()
    limit = bounds.get(value["source"])
    if limit is None and _git_oid(commit):
        actual = _git_commit_metadata(commit + ":" + value["source"])
        limit = actual[1] if isinstance(actual, tuple) else None
    if limit is None:
        return set()
    keys = set(value)
    coordinates = {key for key in ("line", "lines") if key in value}
    text_fields = {"id", "reason", "finding", "contract", "actual_released_impact", "format"}
    if len(coordinates) != 1 or not keys <= {"source", *coordinates, *text_fields, "static_example", "executed_fixture", "producer_lines"}:
        return set()
    if not any(key in value for key in text_fields) or not all(isinstance(value[key], str) for key in keys & text_fields):
        return set()
    if "executed_fixture" in value and value["executed_fixture"] is not False:
        return set()
    if "static_example" in value and not isinstance(value["static_example"], dict):
        return set()
    if "producer_lines" in value and (not isinstance(value["producer_lines"], list) or not value["producer_lines"]
            or not all(type(line) is int and line > 0 for line in value["producer_lines"])):
        return set()
    lines = value["lines"] if "lines" in value else [value["line"]]
    if (not isinstance(lines, list) or not lines
            or not all(type(line) is int and 0 < line <= limit for line in lines)):
        return set()
    return {"source"}


def _recorded_working_metadata_slot(role, value) -> bool:
    """A named capture boundary records working bytes without adopting their behavior."""
    if not re.fullmatch(r"(?:current_)?working_(?:capture|at_report_(?:start|end)|(?:start|end)_metadata)", role):
        return False
    def row(meta, path=None):
        return bool(isinstance(meta, dict) and _source_identity_path(meta.get("path"))
                    and (path is None or path == meta["path"])
                    and _byte_fingerprint({key: child for key, child in meta.items() if key != "path"}))
    return bool(row(value) or (isinstance(value, dict) and value
                              and all(_source_identity_path(path) and row(meta, path) for path, meta in value.items())))


def _bound_parser_contract_review(value, bounds, commit) -> bool:
    """A fixed-source serializer location accompanies a static parser comparison."""
    keys = {"sources", "producer_serializer", "unchanged_components", "count_dependency_lines",
            "count_reads_internal_node_key_shape", "count_inventory_assumption", "supported_subset",
            "no_new_parser_name_map_or_main_change_in_identity_fix", "actual_exported_corpus_parse_or_recount"}
    return bool(isinstance(value, dict) and set(value) == keys
                and isinstance(value["sources"], list) and value["sources"]
                and all(_source_identity_path(path) for path in value["sources"])
                and _bound_source_locator_fields(value["producer_serializer"], bounds, commit) == {"source"}
                and set(value["producer_serializer"]) == {"source", "line", "format"}
                and isinstance(value["unchanged_components"], list) and value["unchanged_components"]
                and all(_source_identifier(name) for name in value["unchanged_components"])
                and isinstance(value["count_dependency_lines"], list) and value["count_dependency_lines"]
                and all(type(line) is int and line > 0 for line in value["count_dependency_lines"])
                and type(value["count_reads_internal_node_key_shape"]) is bool
                and value["no_new_parser_name_map_or_main_change_in_identity_fix"] is True
                and value["actual_exported_corpus_parse_or_recount"] is False
                and all(isinstance(value[key], str) for key in ("count_inventory_assumption", "supported_subset")))


def _snapshot_preservation_comparison(value):
    """Bind observed preservation rows to a byte-checked earlier input inventory.

    Only row identities gain a source role. The enclosing review's claims,
    commands, interpretation and other children remain ordinary scanner input.
    """
    if not isinstance(value, dict):
        return None
    candidates = [key for key in value if re.fullmatch(r"older_scoped[0-9]+_oracle", key)]
    if len(candidates) != 1:
        return None
    oracle_key = candidates[0]
    rows_key = oracle_key.removeprefix("older_").removesuffix("_oracle") + "_current"
    pin, rows = value[oracle_key], value.get(rows_key)
    if (not isinstance(pin, dict) or not _source_identity_path(pin.get("path"))
            or pin.get("exists") is not True
            or not _byte_fingerprint({k: v for k, v in pin.items() if k != "path"})
            or not isinstance(rows, list) or not rows):
        return None
    try:
        raw = (PROJECT_ROOT / pin["path"]).read_bytes()
        if not _matches_byte_pin(raw, pin):
            return None
        saved = _strict_json(raw.decode("utf-8"))
        if (not isinstance(saved, dict) or set(saved) != {"captured_at_utc", "head", "scope", "files"}
                or not _git_oid(saved["head"]) or not isinstance(saved["scope"], str)
                or datetime.fromisoformat(saved["captured_at_utc"]).tzinfo is None
                or not isinstance(saved["files"], list) or not saved["files"]):
            return None
    except (OSError, ValueError, TypeError, UnicodeError):
        return None
    reference = {}
    for row in saved["files"]:
        if (not isinstance(row, dict) or not _source_identity_path(row.get("path"))
                or not _byte_fingerprint({k: v for k, v in row.items() if k != "path"})
                or row["path"] in reference):
            return None
        reference[row["path"]] = row
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"path", "exists", "bytes", "lines", "sha256", "matches_older_scoped_snapshot"}
                or not _source_identity_path(row["path"]) or row["path"] not in reference
                or row["path"] in seen or row["exists"] is not True
                or not _byte_fingerprint({k: v for k, v in row.items()
                                          if k not in {"path", "matches_older_scoped_snapshot"}})
                or type(row["matches_older_scoped_snapshot"]) is not bool):
            return None
        prior = reference[row["path"]]
        if row["matches_older_scoped_snapshot"] != ((row["bytes"], row["sha256"]) == (prior["bytes"], prior["sha256"])):
            return None
        seen.add(row["path"])
    return rows if seen == set(reference) else None


def _git_bound_file_census(value, commit) -> bool:
    """An immutable file fingerprint and structural counts locate an inspected file."""
    keys = {"working_file", "exact_bytes_match_fixed_head_original", "declared_counts", "structural_census", "provenance"}
    if (not isinstance(value, dict) or set(value) != keys or not _git_oid(commit)
            or value["exact_bytes_match_fixed_head_original"] is not True
            or not isinstance(value["provenance"], str)):
        return False
    meta = value["working_file"]
    if (not isinstance(meta, dict) or not _source_identity_path(meta.get("path"))
            or not _byte_fingerprint({k: v for k, v in meta.items() if k != "path"})):
        return False
    def counts(row):
        return bool(isinstance(row, dict) and row and all(_source_identifier(key)
                    and ((type(child) is int and child >= 0) or counts(child)) for key, child in row.items()))
    if not all(counts(value[key]) for key in ("declared_counts", "structural_census")):
        return False
    actual = _git_commit_metadata(commit + ":" + meta["path"])
    return bool(isinstance(actual, tuple) and meta["bytes"] == actual[0] and meta["sha256"] == actual[2]
                and ("lines" not in meta or meta["lines"] == actual[1]))


def _gate_tool_observation(value) -> bool:
    """A recorded gate exit and bounded retained log distinguish stdout from instructions."""
    common = {"ordinal", "name", "attempt", "command", "log", "exit_code", "status", "child_output_preservation"}
    timing = {"elapsed_seconds", "timeout_seconds", "verdict_log"}
    streams = {"stdout_log", "stderr_log", "elapsed_precision"}
    if (not isinstance(value, dict) or not common <= value.keys()
            or not set(value) <= common | timing | streams | {"retained_failure_output"}
            or type(value["ordinal"]) is not int or value["ordinal"] < 1
            or not all(_source_identifier(value[key]) for key in ("name", "attempt"))
            or not all(isinstance(value[key], str) for key in ("command", "child_output_preservation"))
            or not _log_line_range(value["log"])):
        return False
    if value["exit_code"] is None:
        return set(value) == common and value["status"] == "interrupted_without_verdict"
    if (type(value["exit_code"]) is not int or not timing <= value.keys()
            or value["status"] != ("exit_0" if value["exit_code"] == 0 else "nonzero")
            or type(value["elapsed_seconds"]) not in {int, float}
            or not 0 <= value["elapsed_seconds"] < float("inf")
            or type(value["timeout_seconds"]) not in {int, float}
            or not 0 < value["timeout_seconds"] < float("inf")
            or not _log_line_range(value["verdict_log"], value["log"])):
        return False
    if streams & value.keys() and (not streams <= value.keys()
            or not isinstance(value["elapsed_precision"], str)
            or any(value[key] is not None and not _log_line_range(value[key], value["log"])
                   for key in ("stdout_log", "stderr_log"))):
        return False
    return "retained_failure_output" not in value or bool(_retained_process_output(value))


def _gate_attempt_observation(value) -> bool:
    common = {"id", "process_exit_code", "final_summary_present", "counts", "log", "tools"}
    variants = ({"command", "planned_unique_tools", "not_started_tools", "termination_reason"},
                {"scope", "execution_method", "manifest_drift"})
    if (not isinstance(value, dict) or not any(set(value) == common | fields for fields in variants)
            or not _source_identifier(value["id"]) or type(value["process_exit_code"]) is not int
            or type(value["final_summary_present"]) is not bool or not _source_identity_path(value["log"])
            or not isinstance(value["tools"], list) or not value["tools"]
            or not all(_gate_tool_observation(row) and row["attempt"] == value["id"]
                       and row["log"]["path"] == value["log"] for row in value["tools"])):
        return False
    rows, counts = value["tools"], value["counts"]
    expected = {"tool_runs_started": len(rows), "exit_verdicts": sum(row["exit_code"] is not None for row in rows),
                "exit_0": sum(type(row["exit_code"]) is int and row["exit_code"] == 0 for row in rows),
                "nonzero": sum(type(row["exit_code"]) is int and row["exit_code"] != 0 for row in rows),
                "interrupted_without_verdict": sum(row["exit_code"] is None for row in rows)}
    return bool(isinstance(counts, dict) and set(counts) == set(expected)
                and all(type(counts[key]) is int and counts[key] == amount for key, amount in expected.items()))


def _gate_advisory_locations(value) -> bool:
    """A bounded advisory serializes source locations and identifier names, never secret values."""
    keys = {"gate", "warning_category", "affected_file_count", "occurrence_count", "affected_files",
            "classification_scope", "values_included", "gate_exit_code", "native_child_strict_flag_present",
            "evidence", "retrieval_method"}
    if (not isinstance(value, dict) or set(value) != keys or value["values_included"] is not False
            or not all(_source_identifier(value[key]) for key in ("gate", "warning_category"))
            or type(value["gate_exit_code"]) is not int or type(value["native_child_strict_flag_present"]) is not bool
            or not all(isinstance(value[key], str) for key in ("classification_scope", "retrieval_method"))
            or not _log_line_range(value["evidence"]) or not isinstance(value["affected_files"], list)):
        return False
    count = 0
    for row in value["affected_files"]:
        if (not isinstance(row, dict) or set(row) != {"path", "occurrences"}
                or not _source_identity_path(row["path"]) or not isinstance(row["occurrences"], list)
                or not row["occurrences"] or not all(isinstance(site, dict) and set(site) == {"line", "secret_name"}
                    and type(site["line"]) is int and site["line"] > 0
                    and _source_identifier(site["secret_name"]) for site in row["occurrences"])):
            return False
        count += len(row["occurrences"])
    return (type(value["affected_file_count"]) is int and value["affected_file_count"] == len(value["affected_files"])
            and type(value["occurrence_count"]) is int and value["occurrence_count"] == count)


def _gate_advisory_summary(value) -> bool:
    if _gate_advisory_locations(value):
        return True
    if (not isinstance(value, dict) or not {"gate", "exit_code", "evidence"} <= value.keys()
            or not _source_identifier(value["gate"]) or type(value["exit_code"]) is not int
            or not _log_line_range(value["evidence"])):
        return False
    for key, child in value.items():
        if key in {"gate", "exit_code", "evidence"}:
            continue
        if key in {"reason", "details_limit"}:
            if not isinstance(child, str):
                return False
        elif key in {"symbols", "names"}:
            if not isinstance(child, list) or not all(isinstance(item, str) for item in child):
                return False
        elif (re.fullmatch(r"(?:reported|baseline_matched)_[A-Za-z_]\w*", key)
              or key in {"advisory_FAIL", "scanned_answers", "flagged_for_manual_review", "unused_public_symbols"}):
            if type(child) is not int or child < 0:
                return False
        else:
            return False
    return True


def _git_reference_line(value) -> bool:
    if not isinstance(value, str):
        return False
    fields = value.split(":", 3)
    return bool(len(fields) == 4 and _git_oid(fields[0]) and _git_observed_path(fields[1])
                and fields[2].isdigit() and int(fields[2]) > 0)


def _source_reference_line(value) -> bool:
    if not isinstance(value, str):
        return False
    fields = value.split(":", 2)
    return bool(len(fields) == 3 and _git_observed_path(fields[0])
                and fields[1].isdigit() and int(fields[1]) > 0)


def _git_name_status(value) -> bool:
    if not isinstance(value, str):
        return False
    if value.endswith("\n"):
        value = value[:-1]
    elif value.endswith("\\n"):
        value = value[:-2]
    parts = value.split("\t") if "\t" in value else value.split("\\t")
    status = parts[0]
    score = re.fullmatch(r"[RC]([0-9]{1,3})", status)
    expected = 3 if score and int(score[1]) <= 100 else 2 if re.fullmatch(r"[AMDTUXB]", status) else 0
    return bool(len(parts) == expected and all(_git_observed_path(p) for p in parts[1:]))


def _git_object_entry(value) -> bool:
    """A complete ls-tree/ls-files record identifies a Git object and filename."""
    if not isinstance(value, str):
        return False
    fields = value.split("\t") if "\t" in value else value.split("\\t")
    if len(fields) != 2 or not _git_observed_path(fields[1]):
        return False
    header = fields[0].split(" ")
    modes = {"100644": "blob", "100755": "blob", "120000": "blob",
             "040000": "tree", "160000": "commit"}
    if len(header) != 3 or header[0] not in modes:
        return False
    return ((header[1] == modes[header[0]] and _git_oid(header[2]))
            or (_git_oid(header[1]) and header[2] in {"0", "1", "2", "3"}))


def _unified_diff_observation(value) -> bool:
    """Recognize a complete quoted unified patch, including each hunk's counts."""
    if not isinstance(value, str):
        return False
    lines = value.splitlines()
    if lines and lines[0].startswith("diff --git "):
        fields = lines[0].split(" ")
        if (len(fields) != 4 or fields[:2] != ["diff", "--git"]
                or not all(_git_observed_path(p) for p in fields[2:])):
            return False
        lines = lines[1:]
        if lines and lines[0].startswith("index "):
            if not re.fullmatch(r"index [0-9a-fA-F]{4,64}\.\.[0-9a-fA-F]{4,64}(?: [0-7]{6})?", lines[0]):
                return False
            lines = lines[1:]
    if len(lines) < 3 or not lines[0].startswith("--- ") or not lines[1].startswith("+++ "):
        return False
    def locator(text):
        if text == "/dev/null":
            return True
        revision, separator, member = text.partition(":")
        return (_git_observed_path(text) if not separator else
                (_git_oid(revision) or revision in {"before", "after", "current", "working", "index"})
                and _git_observed_path(member))
    if not all(locator(line[4:]) for line in lines[:2]):
        return False
    pos, hunks = 2, 0
    while pos < len(lines):
        header = re.fullmatch(r"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@.*", lines[pos])
        if header is None:
            return False
        before, after = int(header[2] or 1), int(header[4] or 1)
        consumed_before = consumed_after = 0
        pos += 1;hunks += 1
        while pos < len(lines) and not lines[pos].startswith("@@ "):
            line = lines[pos]
            if line == "\\ No newline at end of file":
                pos += 1
                continue
            if not line or line[0] not in " +-":
                return False
            consumed_before += line[0] in " -"
            consumed_after += line[0] in " +"
            pos += 1
        if (consumed_before, consumed_after) != (before, after):
            return False
    return hunks > 0


def _track_observation_description(key, value) -> bool:
    """Track names in a static review's description label its observed subject.

    This changes only V-01's name proxy. Task/authority/coordinate claims and
    every publication-file reference retain their ordinary rule inputs.
    """
    if not (isinstance(value, str) and _field_role(key) in {
        "purpose", "review", "review_outcome", "reader_scope", "reference_scope", "scope_note",
        "limitation", "limitations", "limits", "preservation_claims", "existing_candidates", "findings", "notes", "decision_note", "receipt_note"}
        and not _TREE_ACTIVE.search(value) and not AUTHORITY.search(value)
        and not (PNUM.search(value) and (LANCHOR.search(value) or PATENT_WORD.search(value)))):
        return False
    # Free-form notes do not become source metadata merely because a sibling
    # has a digest. Only these complete, non-prescriptive subject descriptions
    # supply the venue-name role; appended claims retain their ordinary scan.
    tracks = r"[A-Za-z][A-Za-z0-9-]*(?:\s*[/,&]\s*[A-Za-z][A-Za-z0-9-]*)*"
    return bool(re.fullmatch(
        r"(?:Read[- ]only (?:source )?metadata (?:for|of) " + tracks + r" sources?|"
        + tracks + r" source bytes (?:unchanged|preserved))\.?", value)
        or re.fullmatch(r"Read-only (?:location metadata for root to inspect and adjudicate|"
                        r"local copy, hash, lexical-name, and actual Python import-statement metadata for) "
                        r"(?:[0-9]+|thirteen) under-review " + tracks + r" (?:source files|tools)\.", value)
        or re.fullmatch(r"Read-only full-byte and AST comparison of [0-9]+ relocated under-review private "
                        + tracks + r" tools with captured HEAD originals\. Root owns semantic judgments and edits\.", value)
        or re.fullmatch(r"Other ongoing " + tracks + r" research contracts are not treated as governing contracts "
                        r"for this under-review paper merely because their names match\.", value)
        or re.fullmatch(tracks + r" v[0-9]+ Figure[0-9]+ renderer consumes frozen v[0-9]+ Python and data-verification JSON; "
                        r"both exact live paths exist outside A\+B\. Latest selected scientific packets remain in portable Supplement\.", value)
        or re.fullmatch(tracks + r" v[0-9]+ release manuscript/source and v[0-9]+ scientific supplement stay outside A\+B\.", value)
        or re.fullmatch(tracks + r"[0-9_-]+ old-vs-corrected projection dependency is C/retained, including all[0-9,]+ files\. "
                        r"Four actual " + tracks + r" parent/current cohort inputs also C/retained\.", value)
        or re.fullmatch(tracks + r"[0-9_-]+ and (?:four|[0-9]+) " + tracks + r" cohort-generation inputs were moved to C after "
                        r"actual current-generation and independent-verification dependencies were confirmed\. "
                        r"Old first-pass C[0-9]+ were resolved by native-byte and latest-scope checks\.", value)
        or re.fullmatch(r"Recorded from successful completed subprocess results; these two were not repeated when fixing the "
                        + tracks + r"-only SHA256SUMS wrapper assumption\.", value)
        or (_field_role(key) in {"limitation", "limitations", "limits"}
            and not PUB_PATH.search(value)
            and re.fullmatch(r"Saved [^.]+ synthetic [^.]+\. It does not (?:prove|certify|establish) [^.]+\.", value)))



def _git_oid(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", value) is not None


def _git_observed_path(value) -> bool:
    """A bounded literal Git filename, not prose or an executable-input role."""
    if not isinstance(value, str) or not value or len(value) > 4096:
        return False
    if any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        return False
    if value.startswith("/") or "\\" in value or any(p in {"", ".", ".."} for p in value.split("/")):
        return False
    # A filename such as absorbed_sot_archive.tar.gz remains a filename. The
    # enclosing exact Git export schema, rather than prose vocabulary inside
    # that identity, establishes its observation role.
    return "/" in value or re.fullmatch(r"[A-Za-z0-9_.-]+", value) is not None


def _completed_retention_map(value):
    """A completed Git/index-bound event's retained path/hash members only.

    Other fields, mixed members and active ancestors remain rule inputs. This is
    a declared observation record, not verification of the retained source bytes.
    """
    if not isinstance(value, dict) or not isinstance(value.get("retained_evidence"), dict):
        return None
    if value.get("status") != "complete" or type(value.get("push_performed")) is not bool:
        return None
    if type(value.get("removed_files")) is not int or value["removed_files"] < 0:
        return None
    if not _git_oid(value.get("head")) or not isinstance(value.get("whole_index_sha256"), str) or not _SHA256.fullmatch(value["whole_index_sha256"]):
        return None
    if not all(isinstance(value.get(k), str) and value[k].strip() for k in ("action", "review", "completed_utc")):
        return None
    # This identifies only retained_evidence's path/hash leaves. The action,
    # review, reader_scope and command siblings remain ordinary scanner inputs;
    # their vocabulary neither grants nor revokes another leaf's byte identity.
    try:
        stamp = datetime.fromisoformat(value["completed_utc"])
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return None
    return value["retained_evidence"]


def _git_observation_nodes(value):
    """Strict Git export schemas bind spaced filenames to OID/mode or rename status.

    Unknown or mixed records fail closed. Neither prose siblings nor arbitrary
    path fields acquire observation status from these structural witnesses.
    """
    if not isinstance(value, dict):
        return {}, set()
    fields, arrays = {}, set()
    def paths(items):
        return isinstance(items, list) and all(_git_observed_path(p) for p in items)
    blob_keys = {"base_commit", "index_sha256", "content_validation", "counts", "index_worktree_differing_paths", "entries"}
    if set(value) == blob_keys:
        base = value["base_commit"]
        # Git permits abbreviated hexadecimal object references. Entry OIDs
        # below still require their full identities and exact classification
        # counts; this field names the observation's base revision only.
        if not (isinstance(base, str) and (base == "HEAD" or re.fullmatch(r"[0-9a-fA-F]{4,40}|[0-9a-fA-F]{64}", base))) or not isinstance(value["index_sha256"], str) or not _SHA256.fullmatch(value["index_sha256"]):
            return {}, set()
        if not isinstance(value["content_validation"], str) or not isinstance(value["entries"], list) or not paths(value["index_worktree_differing_paths"]):
            return {}, set()
        classes = {"new_or_modified_moved_blob", "same_path_modified", "exact_original_blob_added_or_moved", "original_path_removed"}
        counts = value["counts"]
        if not isinstance(counts, dict) or set(counts) != classes or not all(type(n) is int and n >= 0 for n in counts.values()):
            return {}, set()
        measured = {k: 0 for k in classes}
        for row in value["entries"]:
            if not isinstance(row, dict) or not isinstance(row.get("classification"), str) or row["classification"] not in classes or not _git_observed_path(row.get("path")):
                return {}, set()
            classification = row["classification"]
            if classification == "original_path_removed":
                if set(row) != {"classification", "identical_destinations", "original_oid", "path"} or not _git_oid(row["original_oid"]) or not paths(row["identical_destinations"]):
                    return {}, set()
                arrays.add(id(row["identical_destinations"]))
            else:
                if set(row) != {"classification", "index_oid", "mode", "original_identical_paths", "path"} or not _git_oid(row["index_oid"]) or not isinstance(row["mode"], str) or not re.fullmatch(r"[0-7]{6}", row["mode"]) or not paths(row["original_identical_paths"]):
                    return {}, set()
                arrays.add(id(row["original_identical_paths"]))
            fields[id(row)] = {"path"}
            measured[classification] += 1
        if measured != counts:
            return {}, set()
        arrays.add(id(value["index_worktree_differing_paths"]))
        return fields, arrays
    if set(value) != {"groups", "rename_similarity", "renames"} or not isinstance(value["groups"], list) or not isinstance(value["renames"], list):
        return {}, set()
    for group in value["groups"]:
        if not isinstance(group, dict) or set(group) != {"root", "status", "count"} or not isinstance(group["root"], str) or not isinstance(group["status"], str) or type(group["count"]) is not int or group["count"] < 0:
            return {}, set()
    counts = value["rename_similarity"]
    if not isinstance(counts, dict) or not all(re.fullmatch(r"R(?:0\d{2}|100)", k) and type(n) is int and n >= 0 for k, n in counts.items()):
        return {}, set()
    measured = {}
    for row in value["renames"]:
        if not isinstance(row, dict) or set(row) != {"status", "old", "new"} or not isinstance(row["status"], str) or not re.fullmatch(r"R(?:0\d{2}|100)", row["status"]) or not all(_git_observed_path(row[k]) for k in ("old", "new")):
            return {}, set()
        fields[id(row)] = {"old", "new"}
        measured[row["status"]] = measured.get(row["status"], 0) + 1
    if {k: n for k, n in counts.items() if n} != measured:
        return {}, set()
    return fields, arrays


def _flat_comparison_receipt_array(text: str, lines: list[str]):
    """Stream flat comparison records; never decode a JSON container or CR record.

    Record size includes both braces and every internal whitespace character.
    Only bounded string scalar tokens are decoded. Unknown fields, nested values,
    duplicate keys, malformed/mixed records and chunks keys retain the old scan.
    """
    required = {"path", "bytes", "sha256", "expected_sha256", "match"}
    checked = {"path", "bytes", "sha256", "exists", "actual_bytes", "actual_sha256", "matches"}
    allowed = required | checked | {"id"}
    pos, spans, records = 0, [], 0
    variant = None
    def whitespace():
        nonlocal pos
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1
    def take(token):
        nonlocal pos
        whitespace()
        if not text.startswith(token, pos):
            raise ValueError("unexpected flat receipt token")
        pos += len(token)
    def string(limit):
        nonlocal pos
        whitespace()
        token = _JSON_STRING.match(text, pos)
        if token is None or token.end() - token.start() > limit:
            raise ValueError("unbounded or invalid receipt string")
        pos = token.end()
        return json.loads(token.group(0)), (token.start(), token.end())
    try:
        take("[")
        whitespace()
        if pos < len(text) and text[pos] == "]":
            return None
        while True:
            if records >= 65536:
                raise ValueError("receipt record safety limit")
            take("{")
            start, row, own_spans = pos - 1, {}, {}
            while True:
                key, _ = string(128)
                if key not in allowed or key in row:
                    raise ValueError("unknown or duplicate receipt field")
                take(":")
                whitespace()
                if pos < len(text) and text[pos] == '"':
                    value, span = string(4096)
                    own_spans[key] = span
                elif text.startswith("true", pos):
                    value, pos = True, pos + 4
                elif text.startswith("false", pos):
                    value, pos = False, pos + 5
                else:
                    token = re.match(r"0|[1-9][0-9]*", text[pos:pos + 129])
                    if token is None or len(token.group(0)) > 128:
                        raise ValueError("non-scalar receipt value")
                    value = int(token.group(0))
                    pos += len(token.group(0))
                row[key] = value
                if pos - start > 16384:
                    raise ValueError("receipt record size limit")
                whitespace()
                if pos < len(text) and text[pos] == "}":
                    pos += 1
                    if pos - start > 16384:
                        raise ValueError("receipt record size limit")
                    break
                take(",")
            row_variant = "expected" if required <= row.keys() and row.keys() <= required | {"id"} else "actual" if set(row) == checked else None
            if not row_variant or variant is not None and variant != row_variant:
                raise ValueError("mixed or unknown comparison schema")
            variant = row_variant
            if not _path_identity(row["path"]) or not _git_observed_path(row["path"]) or type(row["bytes"]) is not int or row["bytes"] < 0:
                raise ValueError("receipt path or byte identity mismatch")
            compared = "expected_sha256" if variant == "expected" else "actual_sha256"
            matched = "match" if variant == "expected" else "matches"
            if (not all(isinstance(row[k], str) and _SHA256.fullmatch(row[k]) for k in ("sha256", compared))
                    or row["sha256"].lower() != row[compared].lower() or row[matched] is not True
                    or variant == "actual" and (row["exists"] is not True or type(row["actual_bytes"]) is not int
                                               or row["actual_bytes"] != row["bytes"])):
                raise ValueError("receipt comparison identity mismatch")
            if "id" in row and not (type(row["id"]) is int and row["id"] >= 0 or isinstance(row["id"], str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,256}", row["id"])):
                raise ValueError("unknown receipt identifier")
            spans.extend(own_spans[k] for k in ("path", "sha256", compared))
            records += 1
            whitespace()
            if pos < len(text) and text[pos] == "]":
                pos += 1
                break
            take(",")
        whitespace()
        if pos != len(text):
            raise ValueError("trailing receipt content")
    except (ValueError, TypeError, RecursionError):
        return None
    parts, end = [], 0
    for start, stop in sorted(spans):
        parts.append(text[end:start])
        parts.append("".join("\n" if c == "\n" else " " for c in text[start:stop]))
        end = stop
    parts.append(text[end:])
    viewed = "".join(parts).split("\n")
    return viewed if len(viewed) == len(lines) else None


def _json_has_chunks_key(text: str) -> bool:
    """Keep chunk collections on the original scanner, without decoding their JSON.

    Only bounded key strings are decoded. A canonical CR key has at most 38
    characters even when every letter uses a Unicode escape. Nested and escaped
    chunk collections are conservative fallbacks. Integer count fields do not
    carry a collection, and still pass through the ordinary JSON role visitor.
    """
    colon = re.compile(r"[ \t\r\n]*:")
    count = re.compile(r"[ \t\r\n]*(?:0|[1-9][0-9]*)[ \t\r\n]*(?=[,}\]])")
    for token in _JSON_STRING.finditer(text):
        if token.end() - token.start() > 128 or not colon.match(text, token.end()):
            continue
        try:
            if json.loads(token.group(0)) == "chunks":
                value_start = colon.match(text, token.end()).end()
                # A nonnegative integer is a recorded count, not a corpus
                # payload. Every other value keeps the original fallback.
                if not count.match(text, value_start):
                    return True
        except (ValueError, TypeError, RecursionError):
            continue
    return False


def _bound_png_payload(value) -> bool:
    """Recognize a complete, byte-bound PNG container, not its visual meaning."""
    if (not isinstance(value, dict) or set(value) != {
            "original_path", "sha256", "byte_len", "raw_base64", "duplicate_removed_after_seal"}
            or not isinstance(value["original_path"], str) or not value["original_path"]
            or not isinstance(value["sha256"], str) or not _SHA256.fullmatch(value["sha256"])
            or type(value["byte_len"]) is not int or value["byte_len"] <= 0
            or not isinstance(value["raw_base64"], str)
            or type(value["duplicate_removed_after_seal"]) is not bool):
        return False
    try:
        raw = base64.b64decode(value["raw_base64"], validate=True)
    except ValueError:
        return False
    if (base64.b64encode(raw).decode("ascii") != value["raw_base64"]
            or len(raw) != value["byte_len"]
            or hashlib.sha256(raw).hexdigest() != value["sha256"].lower()
            or not raw.startswith(b"\x89PNG\r\n\x1a\n")):
        return False
    offset, saw_header, saw_data, data_closed = 8, False, False, False
    while offset + 12 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], "big")
        kind = raw[offset + 4:offset + 8]
        end = offset + 12 + size
        if (end > len(raw) or not re.fullmatch(rb"[A-Za-z]{2}[A-Z][A-Za-z]", kind)
                or zlib.crc32(raw[offset + 4:end - 4]) != int.from_bytes(raw[end - 4:end], "big")):
            return False
        body = raw[offset + 8:end - 4]
        if not saw_header:
            if (kind != b"IHDR" or size != 13
                    or not int.from_bytes(body[:4], "big") or not int.from_bytes(body[4:8], "big")
                    or body[8] not in {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8},
                                       4: {8, 16}, 6: {8, 16}}.get(body[9], set())
                    or body[10:12] != b"\x00\x00" or body[12] not in {0, 1}):
                return False
            saw_header = True
        elif kind == b"IHDR":
            return False
        elif kind == b"IDAT":
            if data_closed:
                return False
            saw_data = True
        elif kind == b"IEND":
            return size == 0 and saw_data and end == len(raw)
        else:
            if kind[0] < ord("a") and kind != b"PLTE":
                return False
            data_closed = saw_data
        offset = end
    return False


def _png_binary_only_view(text: str, lines: list[str]) -> list[str]:
    """Retain a chunks fallback's entire text except proven PNG binary tokens."""
    if '"raw_base64"' not in text:
        return lines
    ordered = []
    def visit(value):
        if isinstance(value, dict):
            binary = _bound_png_payload(value)
            for key, child in value.items():
                ordered.append((key, False))
                if isinstance(child, str):
                    ordered.append((child, binary and key == "raw_base64"))
                else:
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, str):
            ordered.append((value, False))
    try:
        visit(_strict_json(text))
        tokens = list(_JSON_STRING.finditer(text))
        if (len(tokens) != len(ordered)
                or any(json.loads(token.group()) != value
                       for token, (value, _) in zip(tokens, ordered))):
            return lines
    except (ValueError, TypeError, RecursionError):
        return lines
    parts, end = [], 0
    for token, (_, binary) in zip(tokens, ordered):
        if binary:
            parts.extend((text[end:token.start()], " " * len(token.group())))
            end = token.end()
    parts.append(text[end:])
    return "".join(parts).split("\n")


def _record_locator(value) -> bool:
    """A read-only relative citation can point into a sibling project or member."""
    if not isinstance(value, str):
        return False
    parts = re.split(r"[#!]", value, maxsplit=1)
    path, member = parts[0], parts[1] if len(parts) == 2 else None
    while path.startswith("../") or path.startswith("./"):
        path = path.split("/", 1)[1]
    return bool(_git_observed_path(path.removeprefix("/")) and (member is None or _git_observed_path(member)))


def _retention_inventory(value) -> bool:
    """A closed deletion-candidate table describes objects, not their authority.

    Conditions remain instructions. Identity, evidence and disposition columns
    quote the objects under review; none selects a method or executable.
    """
    required = {"id", "reason", "title", "tier", "count", "bytes", "path_examples"}
    optional = {"owner", "exact_paths", "conditions", "evidence", "evidence_paths", "loss_if_removed", "lost_function",
                "retain", "retained_copy_for_accounting", "retained_equivalent", "scope_note", "confidence",
                "allocated_bytes", "agent_initial_tier", "current_live_consumers", "informational_link_retarget_needed",
                "retain_equivalent", "retain_equivalents"}
    if not isinstance(value, list) or not value:
        return False
    ids = []
    for row in value:
        if (not isinstance(row, dict) or not required <= row.keys() or not row.keys() <= required | optional
                or any(not isinstance(row[key], str) or not row[key] for key in
                       ("id", "reason", "title", "tier"))
                or ("owner" in row and (not isinstance(row["owner"], str) or not row["owner"]))
                or ("exact_paths" not in row and not ("evidence" in row
                        and {"conditions", "loss_if_removed", "current_live_consumers"} & row.keys()))
                or ("exact_paths" in row and (not isinstance(row["exact_paths"], str) or not row["exact_paths"]))
                or any(type(row[key]) is not int or row[key] < 0 for key in ("count", "bytes"))
                or "allocated_bytes" in row and (type(row["allocated_bytes"]) is not int or row["allocated_bytes"] < 0)
                or not isinstance(row["path_examples"], list) or not row["path_examples"]
                or not all(_git_observed_path(path) for path in row["path_examples"])):
            return False
        ids.append(row["id"])
        if any(key in row and not isinstance(row[key], str)
               for key in ("loss_if_removed", "lost_function", "scope_note")):
            return False
        if "evidence" in row and not isinstance(row["evidence"], list):
            return False
        for key in ("conditions", "evidence_paths", "retain"):
            if key in row and (not isinstance(row[key], list) or not all(isinstance(v, str) for v in row[key])):
                return False
        for evidence in row.get("evidence", []):
            if isinstance(evidence, str) and _record_locator(evidence):
                continue
            if (not isinstance(evidence, dict) or not evidence
                    or not evidence.keys() <= {"path", "line", "lines", "archive", "member", "members", "observation", "detail"}
                    or not any(_record_locator(evidence.get(key)) for key in ("path", "archive"))
                    or any(key in evidence and (type(evidence[key]) is not int or evidence[key] < 1)
                           for key in ("line",))):
                return False
            if any(key in evidence and not isinstance(evidence[key], str)
                   for key in ("path", "archive", "member", "observation", "detail")):
                return False
            if "members" in evidence and (not isinstance(evidence["members"], list)
                    or not all(isinstance(v, str) for v in evidence["members"])):
                return False
            if "lines" in evidence and not (isinstance(evidence["lines"], str)
                    or isinstance(evidence["lines"], list) and all(type(v) is int and v > 0 for v in evidence["lines"])):
                return False
        if any(key in row and not isinstance(row[key], str) for key in ("confidence", "agent_initial_tier")):
            return False
        if "informational_link_retarget_needed" in row and type(row["informational_link_retarget_needed"]) is not bool:
            return False
        if "retain_equivalent" in row and not _source_identity_path(row["retain_equivalent"]):
            return False
        if any(key in row and (not isinstance(row[key], list)
                or not all(isinstance(path, str) and _source_identity_path(path) for path in row[key]))
                for key in ("retain_equivalents", "current_live_consumers")):
            return False
        for key in ("retained_equivalent",):
            if key in row and (not isinstance(row[key], list) or not row[key]
                    or not all(isinstance(pin, dict) and _git_observed_path(pin.get("path"))
                               and _byte_fingerprint({k: v for k, v in pin.items() if k != "path"})
                               for pin in row[key])):
                return False
        if "retained_copy_for_accounting" in row:
            pin = row["retained_copy_for_accounting"]
            if (not isinstance(pin, dict) or set(pin) != {"path", "bytes", "sha256", "inode", "hardlinks"}
                    or not _git_observed_path(pin["path"])
                    or not _byte_fingerprint({k: pin[k] for k in ("bytes", "sha256")})
                    or any(type(pin[k]) is not int or pin[k] < 0 for k in ("inode", "hardlinks"))):
                return False
    return len(set(ids)) == len(ids)


def _retention_recommendation_inventory(value) -> bool:
    """A closed recommendation table identifies objects; it does not execute them."""
    names = {"id", "tiers", "files", "bytes", "origin", "kind", "reason", "condition", "example_paths"}
    if not isinstance(value, list) or not value:
        return False
    ids = []
    for row in value:
        if (not isinstance(row, dict) or set(row) != names
                or any(not isinstance(row[k], str) or not row[k] for k in ("id", "origin", "reason", "condition"))
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", row["id"])
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", row["origin"])
                or any(type(row[k]) is not int or row[k] < 0 for k in ("files", "bytes"))
                or not isinstance(row["tiers"], list) or not row["tiers"]
                or any(not isinstance(tier, str) or tier not in {"A", "B", "C"} for tier in row["tiers"])
                or len(set(row["tiers"])) != len(row["tiers"])
                or not isinstance(row["kind"], list) or not row["kind"]
                or any(not isinstance(kind, str) or kind not in {"exact_copy", "exact_reconstruction", "role_ended"} for kind in row["kind"])
                or len(set(row["kind"])) != len(row["kind"])
                or not isinstance(row["example_paths"], list) or not row["example_paths"]
                or not all(_git_observed_path(path) for path in row["example_paths"])):
            return False
        ids.append(row["id"])
    return len(set(ids)) == len(ids)


def _retention_recommendation_summary(value):
    """Identify only the counted origin labels in a completed recommendation list."""
    integers = {"recommended_files", "recommended_bytes", "recommended_allocated_bytes",
                "exact_reconstruction_or_copy_files", "role_ended_files", "terminal_keeper_files",
                "selected_intermediate_edges", "dependency_cycles", "terminal_keeper_candidate_conflicts",
                "root_fresh_candidate_sha_verified", "root_fresh_terminal_sha_verified", "new_candidates_deleted"}
    names = integers | {"status", "utc", "tiers", "origins", "previously_deferred_C_now_recommended",
                        "decision_note", "candidate_manifest_sha256"}
    optional = {"completed_deletion", "cumulative_deletion", "final_log_census", "full_sha_scan",
                "unexpected_source_changes_after_audit", "independent_safety_review", "packages_replayed"}
    if (not isinstance(value, dict) or not names <= value.keys() or not value.keys() <= names | optional
            or value["status"] != "COMPLETE_NEW_LIST_ONLY_NO_NEW_CANDIDATE_DELETION"
            or any(type(value[k]) is not int or value[k] < 0 for k in integers)
            or not isinstance(value["decision_note"], str)
            or not isinstance(value["candidate_manifest_sha256"], str)
            or not _SHA256.fullmatch(value["candidate_manifest_sha256"])
            or not isinstance(value["tiers"], dict) or set(value["tiers"]) != {"A", "B"}
            or not isinstance(value["origins"], dict) or not value["origins"]
            or not all(isinstance(k, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", k) for k in value["origins"])):
        return False
    try:
        if not isinstance(value["utc"], str) or datetime.fromisoformat(value["utc"].replace("Z", "+00:00")).tzinfo is None:
            return False
    except ValueError:
        return False
    tables = [value["tiers"], value["origins"], {"observed": value["previously_deferred_C_now_recommended"]}]
    if not all(isinstance(row, dict) and set(row) == {"files", "bytes"}
               and all(type(n) is int and n >= 0 for n in row.values()) for table in tables for row in table.values()):
        return False
    return (all(sum(row[k] for row in table.values()) == value["recommended_" + k]
                for table in tables[:2] for k in ("files", "bytes"))
            and value["exact_reconstruction_or_copy_files"] == value["tiers"]["A"]["files"]
            and value["role_ended_files"] == value["tiers"]["B"]["files"]
            and value["root_fresh_candidate_sha_verified"] == value["recommended_files"]
            and value["root_fresh_terminal_sha_verified"] == value["terminal_keeper_files"]
            and value["new_candidates_deleted"] == 0)


def _retention_keeper_targets(text):
    """Read only a collision-avoidance clause's named keeper, not its instructions."""
    if not isinstance(text, str):
        return []
    matches = re.finditer(
        r"(?:^|(?<=[.!?]) )Keep (?P<path>[^\s;]+); coordinate with the [A-Za-z][A-Za-z0-9_-]* audit so it is not simultaneously a candidate\.\Z", text)
    return [match for match in matches if _source_identity_path(match["path"])
            and "publication/" not in text[:match.start()]
            and not _TREE_ACTIVE.search(text[:match.start()]) and not AUTHORITY.search(text[:match.start()])]


def _retention_recommendation_reason(text):
    """A byte-copy description can quote an origin without defining its method."""
    return bool(isinstance(text, str) and re.fullmatch(
        r"(?:같은 [A-Za-z][A-Za-z0-9_-]* 계열의 retained 정본과 전체파일 bytes 및 SHA256이 완전히 동일한 사본\. "
        r"첫입력·첫응답·판독·실패 내용도 동일bytes가 정본에 보존되어 정보 손실 없이 경로 복원이 가능\."
        r"|The D&B review download has the same [0-9,]+ bytes and SHA as the retained current [A-Za-z][A-Za-z0-9_-]* prior-art paper\. "
        r"A second identical PDF adds no source content\.)", text))


def _retention_summary(value) -> bool:
    """A counted inventory summary's exclusions and duplicate IDs are findings."""
    integers = {"deletions_by_this_task", "inventory_entries", "inventory_logical_bytes_lstat",
                "inventory_allocated_bytes", "inventory_symlinks", "recommended_files", "recommended_bytes",
                "estimated_remaining_bytes", "candidate_entries"}
    others = {"snapshot_date_client", "tiers", "recommended_fraction", "excluded_current_inputs",
              "duplicate_candidate_paths_merged", "changed_paths_excluded", "missing_paths_excluded", "scope_note"}
    if (not isinstance(value, dict) or set(value) != integers | others
            or any(type(value[key]) is not int or value[key] < 0 for key in integers)
            or not isinstance(value["snapshot_date_client"], str)
            or type(value["recommended_fraction"]) not in (int, float)
            or not 0 <= value["recommended_fraction"] <= 1
            or not isinstance(value["scope_note"], str)
            or not isinstance(value["tiers"], dict) or set(value["tiers"]) != {"A", "B", "C"}):
        return False
    try:
        datetime.fromisoformat(value["snapshot_date_client"])
    except ValueError:
        return False
    if not all(isinstance(row, dict) and set(row) == {"files", "bytes"}
               and all(type(n) is int and n >= 0 for n in row.values()) for row in value["tiers"].values()):
        return False
    if (value["recommended_files"] != sum(value["tiers"][tier]["files"] for tier in ("A", "B"))
            or value["recommended_bytes"] != sum(value["tiers"][tier]["bytes"] for tier in ("A", "B"))
            or value["candidate_entries"] != sum(row["files"] for row in value["tiers"].values())
            or value["estimated_remaining_bytes"] != value["inventory_logical_bytes_lstat"] - value["recommended_bytes"]):
        return False
    return bool(isinstance(value["excluded_current_inputs"], dict)
                and all(_git_observed_path(path) and isinstance(note, str)
                        for path, note in value["excluded_current_inputs"].items())
                and all(isinstance(value[key], list) and all(_git_observed_path(path) for path in value[key])
                        for key in ("changed_paths_excluded", "missing_paths_excluded"))
                and isinstance(value["duplicate_candidate_paths_merged"], list)
                and all(isinstance(row, dict) and set(row) == {"path", "first_group", "second_group"}
                        and _git_observed_path(row["path"])
                        and all(isinstance(row[key], str) and row[key] for key in ("first_group", "second_group"))
                        for row in value["duplicate_candidate_paths_merged"]))


def _retention_event_quotation_fields(root):
    """Identity/count columns in closed cleanup observations remain quotations.

    A preflight is an observation of a proposed set, not a completed deletion.
    Its conditions, policy and conclusion strings remain ordinary rule input.
    No filename, neighbouring digest or arbitrary report note grants this role.
    """
    if not isinstance(root, dict):
        return set()
    preflight = {"started_utc", "selected_files", "eligible_files", "eligible_bytes", "held", "before_entries",
                 "before_logical_bytes", "before_allocated_bytes", "critical_files", "candidate_manifest_sha256",
                 "review", "preflight_seconds"}
    receipt = {"completed_utc", "status", "deleted_files", "deleted_logical_bytes", "unlinked_allocated_bytes",
               "empty_directories_removed", "held", "failures", "noncandidate_survivor_changes",
               "critical_file_hashes_unchanged", "critical_files", "before_entries", "before_logical_bytes",
               "after_entries", "after_logical_bytes", "after_allocated_bytes", "groups", "candidate_manifest_sha256", "note"}
    review = {"scope", "manifest", "manifest_sha256", "A_B_count", "A_B_bytes", "critical_file_hash_checks",
              "retained_equivalent_checks", "current_path_prefixes_checked", "protected_exact_inputs",
              "latest_protected_collisions", "C_retention_checks", "C_replacement_failures", "duplicate_manifest_paths",
              "missing_A_B_paths", "blockers", "conclusion", "notes", "deletions_performed"}
    checked_preflight = {"utc", "candidate_manifest_sha256", "selected_files", "selected_bytes", "held",
                         "open_fd_check", "critical_files", "keepers", "archive_members_verified",
                         "deferred_C_files_verified", "frozen_receipts_before", "before_entries", "before_logical_bytes"}
    checked_receipt = receipt | {"retained_keeper_hashes_unchanged", "deferred_C_files_retained",
                                 "frozen_receipts_unchanged", "frozen_receipts_before"}
    terminal_preflight = {"utc", "candidate_manifest_sha256", "files", "bytes", "critical_files",
                          "terminal_keepers_verified", "intermediate_dependencies", "open_fd_check", "frozen_receipts_before",
                          "directory_modes_to_temporarily_adjust", "verified_evidence_members", "before_entries", "before_logical_bytes"}
    terminal_receipt = {"status", "utc", "candidate_manifest_sha256", "deleted_files", "deleted_logical_bytes",
                        "unlinked_allocated_bytes", "empty_directories_removed", "failures", "noncandidate_survivor_changes",
                        "terminal_keeper_files_verified", "critical9_sha_unchanged", "terminal_keeper_hashes_unchanged",
                        "prior_receipts_manifests_unchanged", "temporary_directory_permissions", "surviving_directory_modes_restored",
                        "before_entries", "before_logical_bytes", "after_entries", "after_logical_bytes", "groups", "note"}
    keys = set(root)
    checked = keys in (checked_preflight, checked_receipt, terminal_preflight)
    if checked:
        critical = root["critical_files"]
        if (not isinstance(critical, list) or not critical or not all(
                isinstance(row, dict) and set(row) == {"path", "bytes", "sha256", "exists", "actual_bytes", "actual_sha256", "matches"}
                and _source_identity_path(row["path"])
                and _byte_fingerprint({k: row[k] for k in ("bytes", "sha256")})
                and type(row["actual_bytes"]) is int and row["actual_bytes"] == row["bytes"]
                and row["actual_sha256"] == row["sha256"] and row["exists"] is True and row["matches"] is True
                for row in critical)
                or not isinstance(root["frozen_receipts_before"], dict) or not root["frozen_receipts_before"]
                or not all(_record_locator(path) and isinstance(sha, str) and _SHA256.fullmatch(sha)
                           for path, sha in root["frozen_receipts_before"].items())
                or "held" in root and root["held"] != []):
            return set()
    if keys == checked_preflight:
        integers = {"selected_files", "selected_bytes", "archive_members_verified", "deferred_C_files_verified",
                    "before_entries", "before_logical_bytes"}
        date, digest = root["utc"], root["candidate_manifest_sha256"]
        opened = root["open_fd_check"]
        if (not isinstance(root["keepers"], dict) or not root["keepers"]
                or not all(_source_identity_path(path) and _byte_fingerprint(pin) for path, pin in root["keepers"].items())
                or not isinstance(opened, dict) or set(opened) != {"found", "accessible_processes", "inaccessible_or_exited_processes"}
                or opened["found"] != [] or any(type(opened[k]) is not int or opened[k] < 0
                    for k in ("accessible_processes", "inaccessible_or_exited_processes"))):
            return set()
    elif keys == checked_receipt:
        integers = {"deleted_files", "deleted_logical_bytes", "unlinked_allocated_bytes", "empty_directories_removed",
                    "before_entries", "before_logical_bytes", "after_entries", "after_logical_bytes", "after_allocated_bytes",
                    "deferred_C_files_retained"}
        date, digest = root["completed_utc"], root["candidate_manifest_sha256"]
        if (root["status"] not in {"COMPLETED", "COMPLETED_WITH_EXCEPTIONS"}
                or any(type(root[k]) is not bool for k in ("critical_file_hashes_unchanged", "retained_keeper_hashes_unchanged", "frozen_receipts_unchanged"))
                or not isinstance(root["groups"], list) or root["noncandidate_survivor_changes"] != []
                or not isinstance(root["failures"], list) or not all(isinstance(row, dict) and set(row) == {"path", "reason"}
                    and _git_observed_path(row["path"]) and isinstance(row["reason"], str) for row in root["failures"])
                or (root["status"] == "COMPLETED") != (not root["failures"]) or not isinstance(root["note"], str)):
            return set()
    elif keys == terminal_preflight:
        integers = {"files", "bytes", "intermediate_dependencies", "verified_evidence_members", "before_entries", "before_logical_bytes"}
        date, digest = root["utc"], root["candidate_manifest_sha256"]
        opened = root["open_fd_check"]
        pins = root["terminal_keepers_verified"]
        if (not isinstance(pins, list) or not pins or not all(isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"}
                and isinstance(row["path"], str) and _git_observed_path(row["path"].removeprefix("/"))
                and _byte_fingerprint({k: row[k] for k in ("bytes", "sha256")}) for row in pins)
                or not isinstance(opened, dict) or set(opened) != {"found", "accessible_processes", "inaccessible_or_exited_processes"}
                or opened["found"] != [] or any(type(opened[k]) is not int or opened[k] < 0
                    for k in ("accessible_processes", "inaccessible_or_exited_processes"))
                or not isinstance(root["directory_modes_to_temporarily_adjust"], dict)
                or not all(_source_identity_path(path) and type(mode) is int and 0 <= mode <= 0o7777
                           for path, mode in root["directory_modes_to_temporarily_adjust"].items())):
            return set()
    elif keys == terminal_receipt:
        integers = {"deleted_files", "deleted_logical_bytes", "unlinked_allocated_bytes", "empty_directories_removed",
                    "terminal_keeper_files_verified", "before_entries", "before_logical_bytes", "after_entries", "after_logical_bytes"}
        date, digest = root["utc"], root["candidate_manifest_sha256"]
        if (root["status"] != "COMPLETED" or root["failures"] != [] or root["noncandidate_survivor_changes"] != []
                or not isinstance(root["groups"], list) or not isinstance(root["note"], str)
                or not isinstance(root["temporary_directory_permissions"], dict)
                or not all(_source_identity_path(path) and type(mode) is int and 0 <= mode <= 0o7777
                           for path, mode in root["temporary_directory_permissions"].items())
                or not isinstance(root["surviving_directory_modes_restored"], list)
                or not all(_source_identity_path(path) for path in root["surviving_directory_modes_restored"])
                or any(type(root[k]) is not bool for k in ("critical9_sha_unchanged", "terminal_keeper_hashes_unchanged", "prior_receipts_manifests_unchanged"))):
            return set()
    elif keys == preflight:
        integers = preflight - {"started_utc", "held", "critical_files", "candidate_manifest_sha256", "review", "preflight_seconds"}
        date, digest = root["started_utc"], root["candidate_manifest_sha256"]
        if (not isinstance(root["review"], dict) or not isinstance(root["held"], list)
                or type(root["preflight_seconds"]) not in (int, float) or root["preflight_seconds"] < 0):
            return set()
    elif keys == receipt:
        integers = {"deleted_files", "deleted_logical_bytes", "unlinked_allocated_bytes", "empty_directories_removed",
                    "before_entries", "before_logical_bytes", "after_entries", "after_logical_bytes", "after_allocated_bytes"}
        date, digest = root["completed_utc"], root["candidate_manifest_sha256"]
        if (root["status"] != "COMPLETED" or type(root["critical_file_hashes_unchanged"]) is not bool
                or not isinstance(root["groups"], list) or not all(isinstance(root[key], list)
                    for key in ("held", "failures", "noncandidate_survivor_changes")) or not isinstance(root["note"], str)):
            return set()
    elif keys == review:
        integers = {"A_B_count", "A_B_bytes", "deletions_performed"}
        date, digest = None, root["manifest_sha256"]
        if (not _source_identity_path(root["manifest"]) or not isinstance(root["scope"], str)
                or not all(isinstance(root[key], list) for key in ("blockers", "notes", "latest_protected_collisions",
                    "C_replacement_failures", "duplicate_manifest_paths", "missing_A_B_paths"))
                or not all(isinstance(root[key], dict) for key in ("retained_equivalent_checks", "C_retention_checks"))):
            return set()
    else:
        return set()
    if (not isinstance(digest, str) or not _SHA256.fullmatch(digest)
            or any(type(root[key]) is not int or root[key] < 0 for key in integers)):
        return set()
    if date is not None:
        try:
            if not isinstance(date, str) or datetime.fromisoformat(date.replace("Z", "+00:00")).tzinfo is None:
                return set()
        except ValueError:
            return set()
    fields = set()
    if checked:
        fields.add((id(root), "critical_files"))
        if keys == checked_preflight:
            fields.update((id(root["keepers"]), path, "key") for path in root["keepers"])
        elif keys == terminal_preflight:
            fields.add((id(root), "terminal_keepers_verified"))
        else:
            fields.update((id(row), "path") for row in root["failures"])
    def rows(value, names, predicate):
        return isinstance(value, list) and all(isinstance(row, dict) and set(row) == names and predicate(row) for row in value)
    def visit(value):
        if not isinstance(value, dict):
            return
        for key, child in value.items():
            if key == "critical_files" and rows(child, {"path", "bytes", "sha256"}, lambda row:
                    _source_identity_path(row["path"]) and _byte_fingerprint({k: v for k, v in row.items() if k != "path"})):
                fields.add((id(value), key))
            if key == "critical_file_hash_checks" and rows(child,
                    {"path", "bytes", "sha256", "exists", "actual_sha256", "actual_bytes", "matches", "in_second_A_B"}, lambda row:
                    _source_identity_path(row["path"]) and _byte_fingerprint({k: row[k] for k in ("bytes", "sha256")})
                    and type(row["actual_bytes"]) is int and row["actual_bytes"] >= 0
                    and isinstance(row["actual_sha256"], str) and _SHA256.fullmatch(row["actual_sha256"])
                    and all(type(row[k]) is bool for k in ("exists", "matches", "in_second_A_B"))
                    and row["matches"] == (row["bytes"] == row["actual_bytes"] and row["sha256"] == row["actual_sha256"])):
                fields.add((id(value), key))
            if key in {"protected_exact_inputs", "keep_exceptions"} and rows(child,
                    {"path", "exists", "recommended_for_deletion"} if key == "protected_exact_inputs" else {"path", "exists", "in_deletion_manifest"},
                    lambda row: _source_identity_path(row["path"]) and all(type(v) is bool for k, v in row.items() if k != "path")):
                fields.add((id(value), key))
            if key in {"current_path_prefixes_checked", "kdd_protected_prefix_collisions"} and isinstance(child, list) and all(_source_identity_path(path) for path in child):
                fields.add((id(value), key))
            if key == "four_current_WWW_input_hashes" and rows(child, {"path", "actual_sha256", "expected_sha256", "matches"}, lambda row:
                    _source_identity_path(row["path"]) and all(isinstance(row[k], str) and _SHA256.fullmatch(row[k]) for k in ("actual_sha256", "expected_sha256"))
                    and type(row["matches"]) is bool and row["matches"] == (row["actual_sha256"] == row["expected_sha256"])):
                fields.add((id(value), key))
            if key == "protected_prefix_collision_resolution" and rows(child, {"path", "retain_equivalent", "actual_sha256", "retained_sha256", "matches"}, lambda row:
                    all(_source_identity_path(row[k]) for k in ("path", "retain_equivalent"))
                    and all(isinstance(row[k], str) and _SHA256.fullmatch(row[k]) for k in ("actual_sha256", "retained_sha256"))
                    and type(row["matches"]) is bool and row["matches"] == (row["actual_sha256"] == row["retained_sha256"])):
                fields.add((id(value), key))
            table_shapes = {"groups": {"group", "files", "bytes"} if keys == terminal_receipt else {"id", "files", "bytes"},
                            "retention_reference_collisions": {"group", "field", "count"},
                            "retained_equivalent_status": {"group", "field", "status", "count"}}
            for names in ([table_shapes[key]] if key in table_shapes else []):
                if rows(child, names, lambda row: all(type(v) is int and v >= 0 if k in {"files", "bytes", "count"}
                                                     else isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", v)
                                                     for k, v in row.items())):
                    fields.add((id(value), key))
            if isinstance(child, dict):
                visit(child)
    visit(root)
    # The complete sentences are record descriptions, not free-form report
    # notes. Select their venue tokens only, retaining all other prose.
    def descriptions(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if isinstance(child, str) and _track_observation_description(key, child):
                    fields.add((id(value), key, "venue"))
                elif isinstance(child, list):
                    for index, item in enumerate(child):
                        if isinstance(item, str) and _track_observation_description(key, item):
                            fields.add((id(child), index, "venue"))
                if isinstance(child, dict):
                    descriptions(child)
    descriptions(root)
    return fields


def _completed_package_replay(value):
    """A closed package/checksum/subprocess outcome describes completed calls."""
    if not isinstance(value, dict):
        return False
    replay_fields = {"package", "path", "sha256sum_members_verified", "replays", "all_passed", "seconds"}
    return (replay_fields <= value.keys() and value.keys() <= replay_fields | {"receipt_note"}
            and isinstance(value["package"], str) and _source_identity_path(value["path"])
            and type(value["sha256sum_members_verified"]) is int and value["sha256sum_members_verified"] >= 0
            and value["all_passed"] is True and type(value["seconds"]) in (int, float) and value["seconds"] >= 0
            and isinstance(value["replays"], list) and value["replays"]
            and all(isinstance(row, dict) and set(row) == {"command", "returncode", "output"}
                    and isinstance(row["command"], list) and row["command"]
                    and all(isinstance(arg, str) for arg in row["command"])
                    and type(row["returncode"]) is int and row["returncode"] == 0
                    and _source_identity_path(row["output"]) for row in value["replays"]))


def _record_quotation_fields(root, captured_review=False):
    """Return particular record columns, never an exemption for their file.

    A completed removal count supplies an event role, not proof that removing
    those files was scientifically justified. Current/future command siblings
    and the journal's current policy are outside these quoted columns.
    """
    fields = (_observed_projection_fields(root) | _typed_read_identity_fields(root, captured_review)
              | _retention_event_quotation_fields(root))
    # Paired before-review line/hash columns quote the same preserved artifact.
    # The old tracked source must supply its exact immutable bytes and lines;
    # adjacent current commands and necessity decisions are not quoted here.
    if isinstance(root, dict):
        hashes, counts = root.get("artifact_sha256_before_review"), root.get("artifact_lines_before_review")
        old = root.get("pending_relocation_from_old_tracked_path")
        if (_git_oid(root.get("head_before")) and _git_observed_path(old)
                and root.get("old_head_blob_exact_current_bytes") is True
                and isinstance(hashes, dict) and hashes and isinstance(counts, dict) and set(hashes) == set(counts)
                and all(_source_identity_path(path) and isinstance(sha, str) and _SHA256.fullmatch(sha)
                        and type(counts[path]) is int and counts[path] >= 0 for path, sha in hashes.items())):
            actual = _git_commit_metadata(root["head_before"] + ":" + old)
            if (isinstance(actual, tuple) and all(sha == actual[2] and counts[path] == actual[1]
                                                for path, sha in hashes.items())):
                fields.add((id(root), "artifact_lines_before_review"))
    if _retention_summary(root):
        fields.update((id(root), key) for key in ("excluded_current_inputs", "duplicate_candidate_paths_merged"))
    if _retention_recommendation_summary(root):
        fields.update((id(root["origins"]), key, "key") for key in root["origins"])
    if _retention_recommendation_inventory(root):
        for row in root:
            fields.update((id(row), key) for key in ("id", "tiers", "origin", "kind", "example_paths"))
            if _retention_recommendation_reason(row["reason"]):
                fields.add((id(row), "reason", "venue"))
            if _retention_keeper_targets(row["condition"]):
                fields.add((id(row), "condition", "keeper"))
        return fields
    if _retention_inventory(root):
        for row in root:
            fields.update((id(row), key) for key, child in row.items()
                          if key not in {"conditions", "current_live_consumers", "informational_link_retarget_needed", "evidence"}
                          and not (isinstance(child, str)
                                   and (_TREE_ACTIVE.search(child) or (key not in {"title", "id"} and AUTHORITY.search(child)))))
            # Locators identify reviewed evidence; free-form detail/observation
            # prose still participates in the current-command/authority checks.
            for evidence in row.get('evidence', []):
                if isinstance(evidence, dict):
                    fields.update((id(evidence), key) for key in evidence
                                  if key in {'path', 'archive', 'member', 'members', 'line', 'lines'})
        return fields
    def aware_stamp(value):
        try:
            return isinstance(value, str) and datetime.fromisoformat(value).tzinfo is not None
        except ValueError:
            return False
    def pin_table(value):
        return bool(isinstance(value, list) and value and all(
            isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"}
            and _source_identity_path(row["path"])
            and _byte_fingerprint({key: row[key] for key in ("bytes", "sha256")})
            for row in value) and len({row["path"] for row in value}) == len(value))
    def completed_console(value):
        base = {"event", "name", "argv", "started_utc", "completed_utc", "exit_code", "timed_out", "seconds",
                "stdout", "stderr", "combined_stdout_then_stderr", "checker_before", "checker_after",
                "checker_unchanged", "registry_before", "registry_after", "registry_unchanged", "summary_tail"}
        if (set(value) not in (base | {"index", "timeout_seconds"}, base | {"generation"},
                              base | {"index", "generation", "metadata_capture_note"})
                or value["event"] not in {"check_completed", "recovery_completed"}
                or not _source_identifier(value["name"])
                or type(value["exit_code"]) is not int or type(value["timed_out"]) is not bool
                or type(value["seconds"]) not in (int, float) or not 0 <= value["seconds"] < float("inf")
                or not isinstance(value["summary_tail"], str)
                or not isinstance(value["argv"], list) or not value["argv"]
                or not all(isinstance(arg, str) and arg for arg in value["argv"])
                or not all(aware_stamp(value[key]) for key in ("started_utc", "completed_utc"))
                or datetime.fromisoformat(value["started_utc"]) > datetime.fromisoformat(value["completed_utc"])):
            return False
        if "index" in value and (type(value["index"]) is not int or value["index"] < 1):
            return False
        if "timeout_seconds" in value and (type(value["timeout_seconds"]) is not int or value["timeout_seconds"] <= 0):
            return False
        if "generation" in value and not _source_identifier(value["generation"]):
            return False
        if "metadata_capture_note" in value and not isinstance(value["metadata_capture_note"], str):
            return False
        for stream in ("stdout", "stderr", "combined_stdout_then_stderr"):
            if not _byte_fingerprint(value[stream]) or set(value[stream]) != {"bytes", "sha256"}:
                return False
            if value[stream]["bytes"] == 0 and value[stream]["sha256"] != hashlib.sha256(b"").hexdigest():
                return False
        combined = value["combined_stdout_then_stderr"]
        try:
            tail_bytes = len(value["summary_tail"].encode("utf-8"))
        except UnicodeEncodeError:
            return False
        if (combined["bytes"] != value["stdout"]["bytes"] + value["stderr"]["bytes"]
                or tail_bytes > combined["bytes"]):
            return False
        for stream, other in (("stdout", "stderr"), ("stderr", "stdout")):
            if value[other]["bytes"] == 0 and combined["sha256"] != value[stream]["sha256"]:
                return False
        for source in ("checker", "registry"):
            before, after = value[source + "_before"], value[source + "_after"]
            if (not all(isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"}
                        and _source_identity_path(row["path"])
                        and _byte_fingerprint({key: row[key] for key in ("bytes", "sha256")})
                        for row in (before, after))
                    or before["path"] != after["path"] or type(value[source + "_unchanged"]) is not bool
                    or value[source + "_unchanged"] != (before == after)):
                return False
        checker = value["checker_before"]["path"]
        return any(arg == checker or arg == str(PROJECT_ROOT / checker) for arg in value["argv"])
    def visit(value, ancestry=(), recorded=False, quote_context=True):
        if isinstance(value, list):
            for child in value:
                visit(child, ancestry, recorded, quote_context)
        elif isinstance(value, dict):
            # Particular columns of a completed observation remain quotations
            # even when its journal has since acquired newer current status.
            # The byte pins identify the observed version, not current files.
            recorded = recorded or any(aware_stamp(value.get(key)) for key in
                                      ("checked_utc", "updated_utc", "completed_utc", "source_freeze_utc"))
            live = not quote_context or any(_ACTIVE_ROLE.search(_field_role(key)) for key in ancestry)
            if not live:
                if completed_console(value):
                    # Stream digests describe the entire recorded streams;
                    # they are deliberately not claimed as this tail's digest.
                    fields.add((id(value), "summary_tail"))
                for key, rows in value.items():
                    role = _field_role(key)
                    removed = bool(aware_stamp(value.get("checked_utc"))
                                   and role.startswith("removed_") and not _ACTIVE_ROLE.search(role))
                    validated = bool(isinstance(value.get("status"), str)
                                     and value["status"] in {"complete", "completed", "implemented_and_validated"}
                                     and aware_stamp(value.get("updated_utc", value.get("completed_utc")))
                                     and re.fullmatch(r"files_at_(?:[a-z]+_)*validation", role))
                    repaired = bool(key == "paths" and ancestry and recorded
                                    and re.search(r"(?:^|_)repairs(?:_|$)", _field_role(ancestry[-1]))
                                    and all(type(value.get(field)) is int and value[field] == 0 for field in
                                            ("broken_refs_actual_exit", "broken_refs_stale", "diff_check_actual_exit")))
                    if (removed or validated or repaired) and pin_table(rows):
                        fields.update((id(row), "path") for row in rows)
            if _python_syntax_inventory(value):
                fields.update((id(row), "path") for row in value["files"])
            fields.update((owner, "text", ("cells", view)) for owner, view in _xlsx_formula_views(value).items())
            if (_completed_package_replay(value)
                    and _track_observation_description("receipt_note", value.get("receipt_note"))):
                fields.add((id(value), "receipt_note", "venue"))
            diagnostic = {"verified_loose_frozen_sources", "requested_versioned_paths", "source_errors", "history_errors", "purpose"}
            if (set(value) == diagnostic and all(type(value[key]) is int and value[key] >= 0
                    for key in ("verified_loose_frozen_sources", "requested_versioned_paths"))
                    and isinstance(value["purpose"], str) and value["source_errors"] == []
                    and isinstance(value["history_errors"], list) and value["history_errors"]
                    and all(isinstance(line, str) and (match := re.fullmatch(r"authenticated archive missing/changed: ([^\s()]+) \(([^\s()]+)\)", line))
                            and _source_identity_path(match[1]) and _record_locator(match[2]) for line in value["history_errors"])):
                fields.add((id(value), "history_errors"))
            summary = {"state", "tiers", "candidate_files", "recommended_files", "recommended_bytes", "changed_paths_excluded",
                       "missing_paths_excluded", "duplicate_paths_merged", "retained_equivalent_checks", "deletions_in_second_pass", "decision_note"}
            if (set(value) == summary and value["state"] == "SECOND_PASS_LIST_ONLY_NO_ADDITIONAL_DELETION"
                    and isinstance(value["tiers"], dict) and set(value["tiers"]) == {"A", "B", "C"}
                    and all(isinstance(row, dict) and set(row) == {"files", "bytes"}
                            and all(type(n) is int and n >= 0 for n in row.values()) for row in value["tiers"].values())
                    and all(type(value[key]) is int and value[key] >= 0 for key in
                            ("candidate_files", "recommended_files", "recommended_bytes", "retained_equivalent_checks", "deletions_in_second_pass"))
                    and value["candidate_files"] == sum(row["files"] for row in value["tiers"].values())
                    and value["recommended_files"] == sum(value["tiers"][tier]["files"] for tier in ("A", "B"))
                    and value["recommended_bytes"] == sum(value["tiers"][tier]["bytes"] for tier in ("A", "B"))
                    and all(isinstance(value[key], list) for key in ("changed_paths_excluded", "missing_paths_excluded", "duplicate_paths_merged"))
                    and _track_observation_description("decision_note", value["decision_note"])):
                fields.add((id(value), "decision_note", "venue"))
            # A retained process transcript is quoted output, including its
            # failing diagnostics. A command declaration without a result is
            # deliberately insufficient for this relation.
            native_fields = {"scientific_execution", "static_project_gate_invocations", "scope_note", "checkpoint", "recorded_utc"}
            if (native_fields < value.keys()
                    and type(value["scientific_execution"]) is int and value["scientific_execution"] == 0
                    and type(value["static_project_gate_invocations"]) is int
                    and value["static_project_gate_invocations"] == len(value.keys() - native_fields)
                    and isinstance(value["scope_note"], str) and isinstance(value["checkpoint"], str)):
                try:
                    dated = datetime.fromisoformat(value["recorded_utc"]).tzinfo is not None
                except (ValueError, TypeError):
                    dated = False
                receipts = [child for key, child in value.items() if key not in native_fields]
                if dated and all(isinstance(row, dict) and {"argv", "exit_code", "stdout"} <= row.keys()
                        and row.keys() <= {"argv", "exit_code", "stdout", "stderr", "compose_files", "binds"}
                        and type(row["exit_code"]) is int and isinstance(row["stdout"], str)
                        and ("stderr" not in row or isinstance(row["stderr"], str))
                        and isinstance(row["argv"], list) and row["argv"]
                        and all(isinstance(arg, str) for arg in row["argv"]) for row in receipts):
                    fields.add((id(value), "scope_note"))
                    for row in receipts:
                        fields.update((id(row), key) for key in ("argv", "stdout", "stderr") if key in row)
            if (value.get("status") == "complete" and isinstance(value.get("action"), str)
                    and type(value.get("removed_files")) is int and value["removed_files"] >= 0
                    and type(value.get("bytes_removed")) is int and value["bytes_removed"] >= 0):
                paths = value.get("removed_paths")
                if (isinstance(paths, list) and len(paths) == value["removed_files"]
                        and all(_source_identity_path(path) for path in paths) and len(set(paths)) == len(paths)):
                    fields.add((id(value), "removed_paths"))
                if (_source_identity_path(value.get("resolved_source"))
                        and isinstance(value.get("resolved_source_sha256"), str)
                        and _SHA256.fullmatch(value["resolved_source_sha256"])):
                    fields.add((id(value), "resolved_source"))
            paths = value.get("fixed_commit_exact_paths")
            if (_git_oid(value.get("fixed_commit")) and _source_identity_path(value.get("source"))
                    and isinstance(value.get("source_sha256"), str) and _SHA256.fullmatch(value["source_sha256"])
                    and isinstance(paths, list) and paths and all(_git_observed_path(path) for path in paths)):
                actual = [_git_commit_metadata(value["fixed_commit"] + ":" + path) for path in paths]
                if all(isinstance(meta, tuple) and meta[2] == value["source_sha256"] for meta in actual):
                    fields.add((id(value), "fixed_commit_exact_paths"))
            if _completed_cleanup_observation(value):
                for key, child in value.items():
                    role = _field_role(key)
                    if (key in {"review", "reader_scope", "preparation_note"} and isinstance(child, str)
                            and not AUTHORITY.search(child) and not _TREE_ACTIVE.search(child)):
                        fields.add((id(value), key))
                    if re.match(r"^(?:retained|preserved)_", role) and _root_hash_inventory(child):
                        fields.add((id(value), key))
                    if (role.startswith("preserved_") and isinstance(child, dict) and child
                            and all(_source_identity_path(path) and isinstance(meta, dict)
                                    and _prefixed_source_copies(meta)
                                    and not any(_ACTIVE_ROLE.search(_field_role(k)) for k in meta)
                                    for path, meta in child.items())):
                        fields.add((id(value), key))
            for key, child in value.items():
                if isinstance(child, (dict, list)):
                    role = _field_role(key)
                    child_recorded = isinstance(child, dict) and any(aware_stamp(child.get(stamp)) for stamp in
                                     ("checked_utc", "updated_utc", "completed_utc", "source_freeze_utc"))
                    events = {"cleanup", "repair", "repairs", "refactor", "recheck", "rechecks", "resolution"}
                    modifiers = set(("remaining one two three four five six seven eight nine ten directory completion "
                                     "common shared rdf mapping documentation this resume post registered current "
                                     "source artifact file cache link reference process native full completed owned").split())
                    words = role.split("_")
                    event_link = bool((recorded or child_recorded) and events.intersection(words)
                                      and all(word in events or word in modifiers or word.isdecimal() for word in words))
                    if "current" in words:
                        event_link = bool(event_link and re.fullmatch(r"current_registered_[0-9]+_recheck", role)
                                          and isinstance(child, dict) and aware_stamp(child.get("completed_utc"))
                                          and isinstance(child.get("records"), list) and child["records"]
                                          and all(isinstance(row, dict) and completed_console(row) for row in child["records"]))
                    observed_link = _observation_container_role(role) or event_link
                    visit(child, ancestry + (key,), recorded, quote_context and observed_link)
    visit(root)
    return fields


def _typed_read_identity_fields(root, captured_review=False):
    """Locate identity columns in a static record without quoting its prose.

    Metadata pins describe the reviewed object. They do not turn neighbouring
    method/command/policy values into observations, even in the same row.
    """
    if not captured_review and (not _dated_static_observation(root) or not _git_bound_review_role(root)):
        return set()
    fields = set()
    def visit(value, observed=False, blocked=False):
        if isinstance(value, list):
            for child in value:
                visit(child, observed, blocked)
        elif isinstance(value, dict):
            if observed and not blocked:
                pin = _byte_fingerprint({k: v for k, v in value.items() if k != "path"})
                if pin and _source_identity_path(value.get("path")):
                    fields.add((id(value), "path"))
                if (_source_identity_path(value.get("path")) and any(
                        isinstance(value.get(version), dict) and type(value[version].get("bytes")) is int
                        and value[version]["bytes"] >= 0 and isinstance(value[version].get("sha256"), str)
                        and _SHA256.fullmatch(value[version]["sha256"])
                        for version in ("working_tree", "working"))):
                    fields.add((id(value), "path"))
                if (_source_identity_path(value.get("path")) and _byte_fingerprint(value.get("metadata"))
                        and value.get("exact") is True and value.get("execution") == 0
                        and type(value.get("execution")) is int
                        and value.get("expected_sha256") == value["metadata"]["sha256"]
                        and _source_identity_path(value.get("whole_read_reused_from"))
                        and isinstance(value.get("prior_report_sha256"), str)
                        and _SHA256.fullmatch(value["prior_report_sha256"])
                        and value.get("fresh_whole_read_this_task") is False):
                    fields.add((id(value), "path"))
                if (set(value) == {"path", "equal"} and _source_identity_path(value["path"])
                        and type(value["equal"]) is bool):
                    fields.add((id(value), "path"))
                if (isinstance(value.get("command"), list) and value["command"][:2] == ["rg", "-l"]
                        and all(isinstance(arg, str) for arg in value["command"])
                        and type(value.get("returncode")) is int and value["returncode"] == 0
                        and isinstance(value.get("matched_paths"), list) and value["matched_paths"]
                        and all(_git_observed_path(path) for path in value["matched_paths"])
                        and len(set(value["matched_paths"])) == len(value["matched_paths"])
                        and isinstance(value.get("matched_current_sha256"), dict)
                        and set(value["matched_paths"]) == set(value["matched_current_sha256"])
                        and all(isinstance(sha, str) and _SHA256.fullmatch(sha)
                                for sha in value["matched_current_sha256"].values())):
                    fields.add((id(value), "matched_paths"))
                versions = value.get("source_meta")
                if (_source_identity_path(value.get("source_path")) and isinstance(versions, dict) and versions
                        and all(_byte_fingerprint(meta) for meta in versions.values())
                        and len({(meta["bytes"], meta["sha256"]) for meta in versions.values()}) == 1
                        and isinstance(value.get("prior_whole_read_report"), dict)
                        and _source_identity_path(value["prior_whole_read_report"].get("path"))
                        and _byte_fingerprint({k: v for k, v in value["prior_whole_read_report"].items() if k != "path"})):
                    fields.add((id(value), "source_path"))
                if _source_relationship_observation(value):
                    fields.update((id(value), key) for key in ("source", "protocol"))
                for key, text in value.items():
                    if _track_observation_description(key, text):
                        fields.add((id(value), key, "venue"))
                # These arrays name the previously selected/read/searched
                # subjects. Their externally byte-bound report role does not
                # extend to an argv, current input or command sibling.
                if captured_review:
                    if (set(value) == {"path", "line", "reference_text"}
                            and isinstance(value["path"], str) and _git_observed_path(value["path"].removeprefix("./"))
                            and type(value["line"]) is int and value["line"] > 0
                            and isinstance(value["reference_text"], str)):
                        fields.update((id(value), key) for key in ("path", "reference_text"))
                    if (set(value) <= {"document", "line", "reference", "resolved_path", "exists", "kind", "evidence"}
                            and {"document", "line", "reference", "resolved_path", "exists", "kind"} <= value.keys()
                            and _source_identity_path(value["document"]) and _source_identity_path(value["resolved_path"])
                            and type(value["line"]) is int and value["line"] > 0
                            and type(value["exists"]) is bool
                            and value["kind"] in {"explicit_path_or_glob", "contextual_basename"}
                            and isinstance(value["reference"], str)
                            and value["reference"] in {value["resolved_path"], value["resolved_path"].rsplit("/", 1)[-1]}):
                        fields.add((id(value), "reference"))
                    latex = {"command", "line", "end_line", "starred", "optional_argument_count", "argument",
                             "source_path", "resolution_base", "resolved_path", "absolute_resolved_path",
                             "candidate_paths", "resolution_category"}
                    if (set(value) == latex and value["command"] in {"bibliography", "includegraphics", "input", "include"}
                            and type(value["line"]) is int and type(value["end_line"]) is int
                            and 0 < value["line"] <= value["end_line"] and type(value["starred"]) is bool
                            and type(value["optional_argument_count"]) is int and value["optional_argument_count"] >= 0
                            and all(_source_identity_path(value[key]) for key in ("source_path", "resolution_base", "resolved_path"))
                            and isinstance(value["candidate_paths"], list) and value["candidate_paths"]
                            and all(_source_identity_path(path) for path in value["candidate_paths"])
                            and value["resolved_path"] in value["candidate_paths"]
                            and all(isinstance(value[key], str) for key in ("argument", "absolute_resolved_path", "resolution_category"))):
                        fields.add((id(value), "candidate_paths"))
                    for key in ("selected_paths", "all_paths", "full_stored_records_read", "canonical_repository_tools",
                                "other_visible_paths_not_fully_reviewed_in_this_task"):
                        paths = value.get(key)
                        if (isinstance(paths, list) and paths and all(_source_identity_path(path) for path in paths)
                                and len(set(paths)) == len(paths)):
                            fields.add((id(value), key))
                    if (_captured_result_shape(value) and set(value) == {"groups", "examples", "interpretation"}):
                        fields.add((id(value), "examples"))
                    if (_source_identity_path(value.get("generated_by")) and isinstance(value.get("modes"), dict)
                            and value["modes"] and all(isinstance(mode, dict)
                                and isinstance(mode.get("mode"), str) and type(mode.get("delegated_exit_code")) is int
                                for mode in value["modes"].values())):
                        fields.add((id(value), "generated_by"))
                    cli = {"input", "default_main", "default_exists", "options", "output", "return_codes", "scientific_completion_verdict"}
                    if (set(value) == cli and _source_identity_path(value["default_main"])
                            and type(value["default_exists"]) is bool and value["scientific_completion_verdict"] is False
                            and isinstance(value["options"], list) and all(isinstance(option, str) and option.startswith("--") for option in value["options"])
                            and isinstance(value["return_codes"], dict)
                            and all(key.isdecimal() and isinstance(text, str) for key, text in value["return_codes"].items())
                            and all(isinstance(value[key], str) for key in ("input", "output"))):
                        fields.add((id(value), "default_main"))
                    if (set(value) == {"reference_TTL", "output_internal", "legacy_key_preserved", "legacy_key_limit",
                                        "absence_union_counterexample_fixture", "loader_local_terms"}
                            and all(isinstance(text, str) for text in value.values())
                            and _source_identity_path(value["reference_TTL"]) and _source_identity_path(value["output_internal"])):
                        fields.add((id(value), "output_internal"))
                    synthetic = {"gold_variant", "gold_source", "population_n_cqs", "released_population_n_cqs",
                                 "scorer", "v0_reproduction", "llm_calls_made_by_this_audit"}
                    if (set(value) == synthetic and isinstance(value["scorer"], str)
                            and value["scorer"].endswith(" (norm + set metrics)")
                            and _source_identity_path(value["scorer"].removesuffix(" (norm + set metrics)"))
                            and all(type(value[key]) is int and value[key] >= 0 for key in
                                    ("population_n_cqs", "released_population_n_cqs", "llm_calls_made_by_this_audit"))
                            and value["llm_calls_made_by_this_audit"] == 0
                            and isinstance(value["v0_reproduction"], dict)
                            and {"published_artifact", "result"} <= value["v0_reproduction"].keys()
                            and value["v0_reproduction"].keys() <= {"published_artifact", "result", "status"}
                            and all(isinstance(text, str) for text in value["v0_reproduction"].values())
                            and all(isinstance(value[key], str) for key in ("gold_variant", "gold_source"))):
                        fields.add((id(value), "scorer"))
                if (isinstance(value.get("working_tree"), dict)
                        and type(value["working_tree"].get("bytes")) is int
                        and value["working_tree"]["bytes"] >= 0
                        and isinstance(value["working_tree"].get("sha256"), str)
                        and _SHA256.fullmatch(value["working_tree"]["sha256"])):
                    for key in ("HEAD_any_path_same_basename_matches", "index_any_path_same_basename_matches"):
                        paths = value.get(key)
                        if (isinstance(paths, list) and all(_git_observed_path(path) for path in paths)
                                and len(set(paths)) == len(paths)
                                and (not paths or len({path.rsplit("/", 1)[-1] for path in paths}) == 1)):
                            fields.add((id(value), key))
                if (_source_identity_path(value.get("member_name")) and type(value.get("bytes")) is int
                        and value["bytes"] >= 0 and isinstance(value.get("sha256"), str)
                        and _SHA256.fullmatch(value["sha256"])):
                    fields.add((id(value), "member_name"))
                selector = value.get("selector")
                if (isinstance(selector, str) and ":" in selector
                        and (not selector.split(":", 1)[0] or _git_oid(selector.split(":", 1)[0]))
                        and _git_observed_path(selector.split(":", 1)[1]) and type(value.get("exists")) is bool
                        and (value == {"selector": selector, "exists": False}
                             or set(value) == {"selector", "exists", "bytes", "sha256", "entire_bytes_equal_working"}
                             and _byte_fingerprint({k: value[k] for k in ("exists", "bytes", "sha256")})
                             and type(value["entire_bytes_equal_working"]) is bool)):
                    fields.add((id(value), "selector"))
                if (type(value.get("recorded_returncode")) is int
                        and isinstance(value.get("recorded_argv"), list) and value["recorded_argv"]
                        and all(isinstance(arg, str) for arg in value["recorded_argv"])
                        and all(isinstance(value.get(key), dict) and _source_identity_path(value[key].get("path"))
                                and _byte_fingerprint({k: v for k, v in value[key].items() if k != "path"})
                                for key in ("result", "stdout", "stderr"))):
                    fields.add((id(value), "recorded_argv"))
            for key, child in value.items():
                role = _field_role(key)
                path_key = _source_identity_path(key)
                if observed and not blocked and path_key and isinstance(child, dict):
                    fingerprint = _byte_fingerprint({k: v for k, v in child.items() if k == "bytes" or k == "sha256"})
                    versions = [child[k] for k in ("working_tree", "ending_HEAD_blob", "ending_index_blob")
                                if isinstance(child.get(k), dict)]
                    if fingerprint or versions and all(type(meta.get("bytes")) is int and meta["bytes"] >= 0
                            and isinstance(meta.get("sha256"), str) and _SHA256.fullmatch(meta["sha256"]) for meta in versions):
                        fields.add((id(value), key, "key"))
                # A review's scope is a subject only after its closed row
                # schema has been checked by the caller. Direct live roles
                # remain blocked here, including current/future declarations.
                active = bool(not path_key and _ACTIVE_ROLE.search(role))
                entry_path = child.get("path") if isinstance(child, dict) else None
                if (_source_identity_path(entry_path) and not role.startswith("active_")
                        and (entry_path.rsplit("/", 1)[-1] == key
                             or entry_path.rsplit("/", 1)[-1].rsplit(".", 1)[0] == key)):
                    active = False
                if (role == "current" and isinstance(child, dict) and _source_identity_path(child.get("path"))
                        and _byte_fingerprint({k: v for k, v in child.items() if k != "path"})):
                    active = False
                if role.endswith("relationship") and _source_relationship_observation(child):
                    active = False
                if role.endswith("hash_only") and _source_hash_history(child):
                    active = False
                if role.endswith("scope_confirmation") and _source_equality_confirmation(child):
                    active = False
                if _captured_subject_container(role, child) and not _INSTRUCTION_ROLE.search(role):
                    active = False
                visit(child, observed or bool(_OBSERVED_ROLE.search(role) or _HASH_ROLE.search(role)), blocked or active)
    visit(root, True)
    return fields


def _source_relationship_observation(value):
    """Closed source-reader compatibility notes identify the two read subjects."""
    required = {"source", "protocol", "source_protocol_code_pin_exact", "direct_complete_current_source_read",
                "prepare_native_receipts_aggregate_contract", "target_fixture_structure", "direct_shape_compatibility",
                "unexecuted_static_consequence", "separate_supported_route", "direct_output_filename_or_script_caller",
                "does_not_certify_latest_AI_input_provenance"}
    return bool(isinstance(value, dict) and set(value) == required
                and all(_source_identity_path(value[key]) for key in ("source", "protocol"))
                and value["source_protocol_code_pin_exact"] is True
                and value["direct_complete_current_source_read"] is True
                and type(value["direct_shape_compatibility"]) is bool
                and all(isinstance(value[key], str) for key in required - {
                    "source_protocol_code_pin_exact", "direct_complete_current_source_read", "direct_shape_compatibility"}))


def _source_equality_confirmation(value):
    """A closed comparison scope lists boolean equality results and notes."""
    if not isinstance(value, dict) or not value or any(_ACTIVE_ROLE.search(_field_role(key)) for key in value):
        return False
    rows = [child for child in value.values() if isinstance(child, list)]
    return bool(len(rows) == 1 and rows[0]
                and all(isinstance(row, dict) and set(row) == {"path", "equal"}
                        and _source_identity_path(row["path"]) and type(row["equal"]) is bool for row in rows[0])
                and all(isinstance(child, (str, list)) for child in value.values()))


def _source_hash_history(value):
    """A path-indexed hash comparison contains metadata, not executable inputs."""
    if not isinstance(value, dict) or not value:
        return False
    for path, row in value.items():
        if not _source_identity_path(path) or not isinstance(row, dict) or not row:
            return False
        if _byte_fingerprint({k: v for k, v in row.items() if k in {"bytes", "sha256"}}):
            if (not set(row) <= {"bytes", "sha256", "root_before_sha256", "byte_hash_matches_root_before", "scope"}
                    or row.get("root_before_sha256", row["sha256"]) != row["sha256"]
                    or row.get("byte_hash_matches_root_before", True) is not True
                    or "scope" in row and not isinstance(row["scope"], str)):
                return False
        elif (not all(_byte_fingerprint(meta) for key, meta in row.items() if key != "all_byte_hashes_exact")
              or row.get("all_byte_hashes_exact") is not True or len(row) < 2):
            return False
    return True


def _git_bound_review_role(value):
    """A complete source-review frame binds its subject to immutable Git bytes.

    This is a record-role witness, not authentication of the review's findings.
    Its explicit live command/method/authority fields retain their own roles.
    """
    if not isinstance(value, dict):
        return False
    description = " ".join(value[key] for key in ("kind", "report_kind", "status", "task") if isinstance(value.get(key), str)).lower()
    revisions = []
    if "independent" in description and ("review" in description or "audit" in description):
        parent = value.get("parent_commit", value.get("fixed_parent"))
        if _git_oid(value.get("fixed_commit")) and _git_oid(parent):
            if _git_commit_changes(parent, value["fixed_commit"]) is None:
                return False
            revisions.append(value["fixed_commit"])
        capture = value.get("capture")
        if isinstance(capture, dict) and _git_oid(capture.get("report_start_HEAD")):
            revisions.append(capture["report_start_HEAD"])
    if (isinstance(value.get("direct_byte_comparisons"), list) and value["direct_byte_comparisons"]
            and isinstance(value.get("original_sha256"), str) and _SHA256.fullmatch(value["original_sha256"])
            and _git_oid(value.get("observed_HEAD"))):
        revisions.append(value["observed_HEAD"])
    if not revisions:
        return False
    pending = [value]
    while pending:
        row = pending.pop()
        if isinstance(row, list):
            pending.extend(row)
        elif isinstance(row, dict):
            path = row.get("path", row.get("source_path"))
            entries = [(path, row)] if _git_observed_path(path) else []
            entries.extend((key, child) for key, child in row.items() if _git_observed_path(key) and "/" in key
                           and isinstance(child, dict))
            for path, meta in entries:
                pins = [meta] + [child for child in meta.values() if isinstance(child, dict)]
                pins += [nested for child in list(pins) for nested in child.values() if isinstance(nested, dict)]
                for pin in pins:
                    if (type(pin.get("bytes")) is int and pin["bytes"] >= 0
                            and isinstance(pin.get("sha256"), str) and _SHA256.fullmatch(pin["sha256"])):
                        for commit in revisions:
                            actual = _git_commit_metadata(commit + ":" + path)
                            if isinstance(actual, tuple) and actual[0] == pin["bytes"] and actual[2] == pin["sha256"]:
                                return True
            pending.extend(child for child in row.values() if isinstance(child, (dict, list)))
    # A direct byte-comparison row spells its source as a Git selector.
    for row in value.get("direct_byte_comparisons", []):
        if isinstance(row, dict) and isinstance(row.get("selector"), str) and row.get("exists") is True:
            actual = _git_commit_metadata(row["selector"])
            if isinstance(actual, tuple) and actual[0] == row.get("bytes") and actual[2] == row.get("sha256"):
                return True
    return False


def _observed_projection_fields(root):
    """Recognize closed non-map quotations without inventing missing originals.

    Present originals must match their bytes and every retained typed value.
    An absent original can supply only the explicitly recorded key/map schema's
    quotation type; it is not marked byte-verified or reconstructed. A projection
    may omit whole path/hash maps only. Current siblings retain their own roles.
    """
    pending = [root]
    has_projection = False
    while pending and not has_projection:
        value = pending.pop()
        if isinstance(value, dict):
            has_projection = any(key == "full_non_map_records" or key.startswith("nonmap_") for key in value)
            pending.extend(child for child in value.values() if isinstance(child, (dict, list)))
        elif isinstance(value, list):
            pending.extend(child for child in value if isinstance(child, (dict, list)))
    if not has_projection:
        return set()
    sources, descriptions = [], []
    def metadata(value, observed=False, blocked=False):
        if isinstance(value, list):
            for child in value:
                metadata(child, observed, blocked)
        elif isinstance(value, dict):
            for path, row in value.items():
                role = _field_role(path)
                if (observed and not blocked and _source_identity_path(path) and path.endswith(".json")
                        and isinstance(row, dict) and _byte_fingerprint(row.get("metadata"))):
                    declared_keys = row.get("keys")
                    maps = row.get("large_map_metadata", row.get("map_metadata"))
                    declared = bool(isinstance(declared_keys, list) and declared_keys
                                    and all(isinstance(key, str) for key in declared_keys)
                                    and len(set(declared_keys)) == len(declared_keys)
                                    and isinstance(maps, dict) and maps.keys() <= set(declared_keys)
                                    and all(isinstance(meta, dict) and set(meta) == {"count"}
                                            and type(meta["count"]) is int and meta["count"] >= 0
                                            and _HASH_ROLE.search(_field_role(key)) for key, meta in maps.items()))
                    try:
                        raw = (PROJECT_ROOT / path).read_bytes()
                        source = _strict_json(raw.decode("utf-8"))
                        if _matches_byte_pin(raw, row["metadata"]) and isinstance(source, dict):
                            sources.append(source)
                            if declared and list(source) == declared_keys and all(
                                    _root_hash_inventory(source.get(key)) and len(source[key]) == meta["count"]
                                    for key, meta in maps.items()):
                                descriptions.append((set(declared_keys), maps, source))
                    except FileNotFoundError:
                        # The retained report quotes a now-absent record. Its
                        # closed keys/count/pin declaration establishes that
                        # quotation type, never current-data verification.
                        if declared:
                            descriptions.append((set(declared_keys), maps, None))
                    except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
                        pass
                metadata(row, observed or bool(_OBSERVED_ROLE.search(role)), blocked or bool(
                    not _source_identity_path(path) and _ACTIVE_ROLE.search(role)))
    metadata(root)
    fields = set()
    if not sources and not descriptions:
        return fields
    def projection(value):
        return bool(isinstance(value, dict) and value and any(
            value.keys() <= source.keys() and _same_json_value(value, {key: source[key] for key in value})
            and all(_root_hash_inventory(source[key]) for key in source.keys() - value.keys())
            for source in sources) or isinstance(value, dict) and value and any(
                value.keys() <= keys and keys - value.keys() <= maps.keys()
                and (source is None or _same_json_value(value, {key: source[key] for key in value}))
                for keys, maps, source in descriptions))
    def envelope(value):
        return bool(isinstance(value, dict) and set(value) == {"nonmap", "large_map_metadata"}
                    and projection(value["nonmap"]) and isinstance(value["large_map_metadata"], dict)
                    and (any(value["nonmap"].keys() <= source.keys()
                            and _same_json_value(value["nonmap"], {k: source[k] for k in value["nonmap"]})
                            and set(value["large_map_metadata"]) == source.keys() - value["nonmap"].keys()
                            and all(_root_hash_inventory(source[k]) and row == {"count": len(source[k])}
                                    for k, row in value["large_map_metadata"].items()) for source in sources)
                         or any(value["nonmap"].keys() <= keys and keys - value["nonmap"].keys() <= maps.keys()
                                and set(value["large_map_metadata"]) == keys - value["nonmap"].keys()
                                and _same_json_value(value["large_map_metadata"], {
                                    key: maps[key] for key in value["large_map_metadata"]})
                                and (source is None or _same_json_value(value["nonmap"], {
                                    key: source[key] for key in value["nonmap"]}))
                                for keys, maps, source in descriptions)))
    def visit(value):
        if isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, dict):
            for key, child in value.items():
                role = _field_role(key)
                if (role == "full_non_map_records" and isinstance(child, dict) and child
                        and all(projection(row) for row in child.values())):
                    fields.add((id(value), key))
                if (role.startswith("nonmap_") and (envelope(child) or isinstance(child, dict) and child
                        and all(_source_identity_path(path) and envelope(row) for path, row in child.items()))):
                    fields.add((id(value), key))
                if isinstance(child, (dict, list)):
                    visit(child)
    visit(root)
    return fields


def _captured_subject_container(role, value):
    """A captured review's subject columns are separate from active settings."""
    if re.search(r"(?:^|_)(?:active|current|future|proposed|next|command|argv|config|authority)(?:_|$)", role):
        return False
    if (_OBSERVED_ROLE.search(role) and not _INSTRUCTION_ROLE.search(role)):
        return True
    if (isinstance(value, list) and value and all(isinstance(row, dict)
            and set(row) == {"path", "line", "arguments", "read_fields", "pin_literals", "status_logic", "step_source_sha256"}
            and _source_identity_path(row["path"]) and type(row["line"]) is int and row["line"] > 0
            and isinstance(row["arguments"], str) and isinstance(row["status_logic"], str)
            and isinstance(row["pin_literals"], dict) and isinstance(row["read_fields"], list)
            and all(isinstance(field, str) for field in row["read_fields"])
            and isinstance(row["step_source_sha256"], str) and _SHA256.fullmatch(row["step_source_sha256"]) for row in value)):
        return True
    if (role.endswith("metadata_only") and isinstance(value, list) and value
            and all(isinstance(row, dict) and _source_identity_path(row.get("path"))
                    and _byte_fingerprint({k: v for k, v in row.items() if k != "path"}) for row in value)):
        return True
    if (role == "cli_inputs" and isinstance(value, list) and value
            and all(isinstance(row, dict) and {"stages", "path", "purpose"} <= row.keys()
                    and row.keys() <= {"stages", "path", "purpose", "condition"}
                    and _source_identity_path(row["path"]) and isinstance(row["purpose"], str)
                    and isinstance(row["stages"], list) and row["stages"]
                    and all(isinstance(stage, str) and re.fullmatch(r"[a-z][a-z0-9_]*", stage) for stage in row["stages"])
                    and ("condition" not in row or isinstance(row["condition"], str)) for row in value)):
        return True
    return bool(role.endswith("unexecuted_candidates") and isinstance(value, list) and value
                and all(isinstance(row, dict) and {"id", "kind", "file", "lines", "finding"} <= row.keys()
                        and row.keys() <= {"id", "kind", "file", "lines", "finding", "example",
                                           "executed_by_support", "current_actual_delegate"}
                        and _source_identity_path(row["file"]) and isinstance(row["finding"], str)
                        and isinstance(row["lines"], list) and row["lines"]
                        and all(type(n) is int and n > 0 for n in row["lines"])
                        and row.get("executed_by_support", False) is False for row in value))


def _retention_observation_paragraph(text):
    """Closed consumer/byte-comparison statements quote the tracked artefacts.

    Match the entire recorded paragraph, including every clause. Appending a
    new instruction cannot inherit the role of its preceding measurement.
    The numbers express the record's subject, not an independently certified
    scientific result or authorisation to execute a cleanup.
    """
    n, track = r"[0-9,]+", r"(?:" + VENUE.pattern + r")(?:-(?:" + VENUE.pattern + r"))?"
    patterns = (
        r"- \*\*과거 " + track + r" 공개용 풀린 사본:\*\* 새" + n + r"개·" + n + r"B를 B로 추가했습니다\. "
        r"TAR 실제 member 또는 정본 코드와 대조했으며 P[0-9]+의 추출본 verifier도 실제 재생에 통과했습니다\. "
        r"이 중 고유한 구형 helper" + n + r"개는 상태·프로토콜·수동 판정 저장용 코드입니다\. "
        r"기존 수동 판정·사유·원 응답·현재 실행 알고리즘은 유지하며, 이" + n + r"개 helper의 옛 소스 자체 복원은 폐기합니다\.",
        track + r" 구 projection" + n + r"개는 수정된 content 생성·원본 대조 코드가 실제 읽습니다\. "
        r"native ZIP" + n + r"개는 data/corpus에 동일 원본이 있어도 현재 검산기가 정확한 logs 경로를 엽니다\. "
        r"resolver를 보존 정본으로 전환하고 동일 결과를 확인하면 재검토할 수 있습니다\. "
        r"최신 corrected_scope" + n + r"행, content_projection, 현재 과학 원 입력·첫 응답·수동 판정·비용 기록은 유지합니다\.",
        r"[0-9]+차 승인 삭제에서 제거한 중복 입력 중 현재 원 생산 코드가 요구하는" + n + r"개는 최신 " + track +
        r" Supplement의 실제 member와 bytes·SHA가 모두 일치했습니다\. 정확한 추출 recipe를 증거 ZIP에 남겼고 원경로에 복원하지 않았습니다\. "
        r"이" + n + r"개는" + n + r"case로 모두 최신" + n + r" 안에 있으며, 이번 native A" + n +
        r"case와 교집합[0-9]+입니다\. 행별 순수 판정이므로 복원 여부가 다른 A행의 의존 분류를 바꾸지 않습니다\.",
        track + r" P[0-9]+의 repo-side [A-Za-z_]\w*\.py가 요구하는 P[0-9]+ 원 supplement 경로도 이미 비어 있습니다\. "
        r"현재 P[0-9]+ ZIP이 동일 SHA이므로 정확 경로 복원이 가능하지만, 역사 wrapper의 다른 retired Desktop/보호 조건까지 "
        r"재실행 가능하다고 인증하지 않습니다\. 현재 ZIP 내부 독립 verifier와 구분합니다\.",
        r"예전 코드의 경로 참조 자체를 보존 사유로 삼지 않았습니다\. 이전 C 중 " + n + r"개·[0-9.]+ GiB를 실제 복원 검증에 따라 새 권고로 옮겼습니다\. "
        + track + r" projection " + n + r"개는 실제 native DOCX에서 재계산했고, " + track + r" packet/input " + n +
        r"개는 원 target을 읽지 않는 독립 실행으로 모두 같은 SHA를 얻었습니다\. ToC·catalog의 원 시각은 작은 patch에, 원 producer는 유지 ZIP과 실제 member SHA에 결속했습니다\. "
        r"PDF→pages→기존 삭제 TXT " + n + r"개의 복원 체인도 끝까지 SHA가 일치했습니다\.",
        r"최신 패키지의 저장자료 재생과 원 저장소 producer의 즉시 실행성은 구분했습니다\. 앞선 최초 삭제에서 정리한 " + track + r" 입력 " + n +
        r"개는 current Supplement의 실제 member로 정확히 복원하는 기존 recipe가 있습니다\. 이번 승인 삭제의 과거 패킷·wrapper 경로도 해당 영수증과 이전 strict 조건을 따릅니다\. "
        r"저장 패키지 " + n + r"개의 통과를 모든 역사 경로 실행의 통과로 확대하지 않았습니다\.",
        r"- 최신 package " + n + r"개를 새 임시 디렉터리에 풀어 독립 검증·저장 자료 재생을 다시 통과했습니다\. " + track + r" P[0-9]+ SHA manifest " + n +
        r"개, " + track + r" SHA manifest " + n + r"개 및 각 실제 replay 명령을 확인했습니다\. 모델 요청은 실행하지 않았습니다\.",
    )
    return any(re.fullmatch(pattern, text) for pattern in patterns)


def _retention_recommendation_projection(cells, rows):
    """A counted digest quotes linked inventory objects, not a new command.

    Descriptions are closed object/copy/comparison clauses. Counts and displayed
    sizes must equal a subset of that origin's actual inventory rows.
    Appended instructions, additional cells and unaccounted quantities fail.
    """
    if len(cells) != 4 or not re.fullmatch(r"[0-9,]+", cells[1]) or not re.fullmatch(r"[0-9]+\.[0-9]{2} GiB", cells[2]):
        return False
    label = re.fullmatch(r"([A-Za-z][A-Za-z0-9_-]*) (?:projection 캐시|native ZIP 사본|패키지·입력·재생 사본|빌드·렌더 기록|종료 측정·다운로드 조각|native packet/input|동일 사본)", cells[0])
    if label is None:
        return False
    n = r"[0-9,]+"
    grounds = (r"native DOCX와 기존 순수 projector로 전체 바이트 재생성", r"data/corpus 정본과 전체 SHA 동일",
               r"정본 또는 검증된 재생성 체인으로 정확히 복원", r"완료된 문서 준비 기록; " + n + r"개는 snapshot member도 검증",
               r"최신 P[0-9]+에 쓰이지 않는 옛 가용성 조사·불완전 다운로드", r"DB·원문·계획·원 producer ZIP으로 " + n + r"개 전체 재생성",
               n + r"쌍 전체 바이트 대조의 해당 " + re.escape(label[1]) + r" 부분")
    if not any(re.fullmatch(pattern, cells[3]) for pattern in grounds):
        return False
    count = int(cells[1].replace(",", ""))
    totals = {(0, 0)}
    for row in rows:
        if row["origin"] != label[1]:
            continue
        totals |= {(files + row["files"], size + row["bytes"]) for files, size in totals
                   if files + row["files"] <= count}
    return any(files == count and f'{size / 1073741824:.2f} GiB' == cells[2] for files, size in totals)


def _retention_markdown_venue_view(relative, lines):
    """Recognize a table/report's exact projections of a linked typed inventory.

    Only venue tokens in the reproduced cells/descriptions lose their active
    role. A changed sentence, extra column, command or authority claim stays
    visible. Links resolve from this document; no basename is privileged.
    """
    rows, recommendations = [], []
    document = PROJECT_ROOT / relative
    for target in re.findall(r"\[[^\]\n]*\]\(([^()\s]+\.json)\)", "\n".join(lines)):
        try:
            path = (document.parent / target).resolve()
            if not path.is_relative_to(PROJECT_ROOT.resolve()):
                continue
            value = _strict_json(path.read_text(encoding="utf-8"))
            if _retention_inventory(value):
                rows.extend(value)
            elif _retention_recommendation_inventory(value):
                recommendations.extend(value)
        except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
            continue
    if not rows and not recommendations:
        return lines
    fields = _record_quotation_fields(rows)
    quoted = {value for row in rows for key, value in row.items()
              if (id(row), key) in fields and isinstance(value, str)}
    headings = {"### " + row["id"] + " · " + row["title"] for row in rows
                if row["id"] in quoted and row["title"] in quoted}
    projected = set()
    for row in rows:
        if row["id"] in quoted and row["title"] in quoted:
            projected.add((row["id"], row["tier"], f'{row["count"]:,}',
                           f'{row["bytes"] / 1073741824:.2f} GiB', row["title"]))
            if row["tier"] == "C":
                projected.add((row["id"], f'{row["count"]:,}', f'{row["bytes"] / 1073741824:.2f} GiB', row["title"]))
    viewed = []
    for line in lines:
        stripped = line.strip()
        cells = tuple(cell.strip() for cell in stripped.strip("|").split("|")) if stripped.startswith("|") else ()
        description = stripped.removeprefix("정리 시 없어지는 기능: ")
        separation = bool("연구 트랙" in stripped and "서로" in stripped
                          and re.search(r"합치거나\s*변경하지\s*않|교차\s*오염.*금지", stripped))
        current_instruction = bool(re.search(
            r"빌드|명령|규칙|과업|규정|정의|기준\s*(?:으로\s*)?(?:한다|삼)|"
            r"현재\s*(?:방법|런타임|프로토콜)|실행하|사용하라|따른다|"
            r"\b(?:defines?|governs?|method|task|protocol|runtime|build|command|authority)\b", stripped, re.I))
        separation = separation and not current_instruction
        # The whole clause must be closed. Merely containing "keep" or
        # "verification passed" cannot quote a second operational instruction.
        disposition = bool(re.fullmatch(r"-\s+(?:" + VENUE.pattern + r")\s+(?:원고|자료|package|Supplement)(?:을|를)?\s*"
                                        r"(?:유지|보존)(?:한다|했다)?\.", stripped))
        label = r"(?:" + VENUE.pattern + r")(?:\s+(?:P[0-9]+|v[0-9]+|version-[0-9]+|D&B))?"
        tokens = r"[A-Za-z0-9_,./+&-]+(?:\s+[A-Za-z0-9_,./+&-]+)*"
        measurement = bool(re.fullmatch(
            r"-\s+" + label + r": 실제 (?:ZIP SHA256SUMS [0-9,]+ member 검산 및 내장 " + tokens + r" 통과|"
            r"Supplement의 " + tokens + r" 및 " + tokens + r" [0-9,]+개 작업 통과|"
            r"Supplement SHA256SUMS [0-9,]+ member 검산, " + tokens + r" 및 " + tokens + r" 통과)\."
            r"(?: [0-9,]+ logical files/[0-9,]+ objects와 원문 연결을 확인했다\.)?|"
            r"-\s+" + label + r" 자료 SHA검산통과 [0-9,]+개\.", stripped))
        projection = (stripped in headings or cells in projected or description in quoted
                      or _retention_recommendation_projection(cells, recommendations))
        observation = _retention_observation_paragraph(stripped)
        if ((projection or separation or disposition or measurement or observation)
                and (projection or observation or not AUTHORITY.search(stripped)) and not _TREE_ACTIVE.search(stripped)):
            line = VENUE.sub(lambda match: " " * len(match.group()), line)
        viewed.append(line)
    return viewed


def _json_source_views(lines: list[str], captured_review: bool = False):
    """Mask only proven observation string tokens, retaining every source line position.

    Unknown structures, active ancestry, duplicate keys and malformed JSON fail closed.
    The two independent string sequences must agree before any token is masked.
    """
    text = "\n".join(lines)
    if _json_has_chunks_key(text):
        return _png_binary_only_view(text, lines), []
    if not re.match(r"[ \t\r\n]*[\[{]", text):
        return lines, []
    if re.match(r"[ \t\r\n]*\[", text):
        viewed = _flat_comparison_receipt_array(text, lines) if re.match(r"[ \t\r\n]*\[", text) else None
        if viewed is not None:
            return viewed, []
        try:
            value = _strict_json(text)
            if not (_retention_inventory(value) or _retention_recommendation_inventory(value) or isinstance(value, list) and value
                    and all(_completed_package_replay(row) for row in value)):
                return lines, []
        except (ValueError, TypeError, RecursionError):
            return lines, []
    try:
        root = _strict_json(text)
    except (ValueError, TypeError, RecursionError):
        return lines, []
    ordered: list[tuple[str, bool | str, bool, str | None]] = []
    retained_maps, git_fields, git_arrays, receipt_commands, status_scopes = set(), {}, set(), set(), set()
    quoted_outputs, declared_reference_arrays, output_fields = set(), set(), {}
    quoted_projections, preservation_groups, document_links, version_states = set(), set(), set(), set()
    record_quotations = _record_quotation_fields(root, captured_review)
    cell_quotations = {(row[0], row[1]): row[2][1] for row in record_quotations
                       if len(row) == 3 and isinstance(row[2], tuple) and row[2][0] == "cells"}
    record_frames = set()
    quotation_owners = {row[0] for row in record_quotations}
    def locate_record_frames(value):
        children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
        found = id(value) in quotation_owners
        for child in children:
            found = locate_record_frames(child) or found
        if found:
            record_frames.add(id(value))
        return found
    locate_record_frames(root)
    source_review_frames, source_review_nodes = set(), set()
    def quote_projection(value):
        if isinstance(value, dict):
            for key, child in value.items():
                ordered.append((key, True, False, None))
                if isinstance(child, str):
                    ordered.append((child, True, False, key))
                else:
                    quote_projection(child)
        elif isinstance(value, list):
            for child in value:
                if isinstance(child, str):
                    ordered.append((child, True, False, None))
                else:
                    quote_projection(child)
    def visit(value, ancestry=(), blocked=False, observed_context=False, static_context=False, commit_context=None,
              source_context=None, bound_sources=None, bound_commit=None):
        if not blocked and id(value) in quoted_projections:
            quote_projection(value)
            return
        if isinstance(value, dict):
            if _git_oid(value.get("fixed_commit")):
                commit_context = value["fixed_commit"]
            elif _git_oid(value.get("fixed_after_commit")):
                commit_context = value["fixed_after_commit"]
            elif not blocked and isinstance(value.get("capture"), dict):
                revisions = {value["capture"][key] for key in ("fixed_HEAD", "fixed_analysis_HEAD")
                             if _git_oid(value["capture"].get(key))}
                if len(revisions) == 1:
                    # The identity is a candidate anchor only. A source version
                    # gains a role after its bytes match the actual Git blob.
                    commit_context = next(iter(revisions))
            if not blocked:
                retained = _completed_retention_map(value)
                if retained is not None:
                    retained_maps.add(id(retained))
                fields, arrays = _git_observation_nodes(value)
                git_fields.update(fields)
                git_arrays.update(arrays)
            role = ancestry[-1] if ancestry else ""
            static_context = (static_context or _dated_static_observation(value)
                              or _git_review_receipt(value) or _source_change_receipt(value)
                              or _source_inventory_receipt(value) or _source_execution_receipt(value)
                              or _source_inspection_receipt(value)
                              or _completed_cleanup_observation(value)
                              or _fixed_review_scope(value.get("scope")))
            if static_context and not blocked:
                source_review_frames.update(_git_bound_source_statistics(value))
                committed_inventory = _committed_file_inventory(value)
                if committed_inventory is not None:
                    source_review_frames.add(id(committed_inventory))
                comparison = _git_compared_source_inventory(value)
                if comparison is not None:
                    frames, nodes, bound_sources, bound_commit = comparison
                    source_review_frames.update(frames)
                    source_review_nodes.update(nodes)
                bound_sources = bound_sources or {}
                source_inventory = _git_fixed_source_inventory(value.get("sources"), commit_context)
                if source_inventory is not None:
                    source_context = (commit_context, source_inventory)
                git_arrays.update(_git_selection_observation(value, commit_context, source_context))
                for child in value.values():
                    if _rg_location_receipt(child):
                        source_review_frames.update((id(child), id(child["matches"])))
                        source_review_nodes.update(id(row) for row in child["matches"])
                        if "all_paths" in child:
                            source_review_frames.add(id(child["all_paths"]))
                            quoted_outputs.add(id(child["all_paths"]))
                    if _readonly_parse_inventory(child):
                        source_review_frames.update((id(child), id(child["size_excluded"]), id(child["parsed_paths"])))
                        source_review_frames.update(id(row) for row in child["size_excluded"])
                        quoted_outputs.add(id(child["parsed_paths"]))
                    if _bound_parser_contract_review(child, bound_sources, bound_commit):
                        source_review_frames.add(id(child))
                        source_review_nodes.add(id(child["producer_serializer"]))
                    if _bound_source_locator_fields(child, bound_sources, bound_commit):
                        source_review_nodes.add(id(child))
                    if (isinstance(child, list) and child and all(
                            _bound_source_locator_fields(row, bound_sources, bound_commit) for row in child)):
                        source_review_frames.add(id(child))
                        source_review_nodes.update(id(row) for row in child)
                    if _git_bound_file_census(child, commit_context):
                        source_review_frames.add(id(child))
                    snapshot_rows = _snapshot_preservation_comparison(child)
                    if snapshot_rows is not None:
                        source_review_frames.update((id(child), id(snapshot_rows)))
                        source_review_nodes.update(id(row) for row in snapshot_rows)
                    if _git_bound_source_version_frame(child, commit_context):
                        source_review_frames.add(id(child))
                    if (isinstance(child, list) and child
                            and all(_git_bound_source_version_frame(row, commit_context) for row in child)):
                        source_review_frames.add(id(child))
                        source_review_frames.update(id(row) for row in child)
                    if _source_locator_summary(child):
                        source_review_frames.add(id(child))
                    if _recorded_archive_registry(child):
                        source_review_frames.add(id(child))
                    if _raw_static_read_map(child):
                        source_review_frames.add(id(child))
                    if _native_static_source_review(child):
                        source_review_nodes.add(id(child))
                    if _fixed_source_metadata_row(child, commit_context):
                        source_review_nodes.add(id(child))
                    if _captured_source_end_states(child, commit_context):
                        source_review_frames.add(id(child))
                    if _source_pin_capture(child):
                        source_review_frames.add(id(child))
                    if _source_reference_evidence(child):
                        source_review_frames.update((id(child), id(child["path_locations"])))
                        source_review_frames.update(id(row) for row in child["path_locations"].values())
                        output_fields[id(child)] = {"lines"}
                    if _source_pin_comparison(child):
                        source_review_nodes.add(id(child))
                    if isinstance(child, list) and child and all(_source_pin_comparison(row) for row in child):
                        source_review_nodes.add(id(child))
                        source_review_nodes.update(id(row) for row in child)
                    if _fixed_git_source_scope(child):
                        source_review_frames.add(id(child))
                    if _source_registration_inventory(child):
                        source_review_frames.add(id(child))
                        for rows in child.values():
                            if isinstance(rows, list):
                                source_review_nodes.add(id(rows))
                                source_review_nodes.update(id(row) for row in rows)
                    if _source_use_review(child):
                        source_review_frames.add(id(child))
                        source_review_nodes.add(id(child["direct_static_callers"]))
                        source_review_nodes.update(id(row) for row in child["direct_static_callers"])
                    if _source_analysis_locator_fields(child):
                        source_review_nodes.add(id(child))
                    if (isinstance(child, list) and child
                            and all(_source_analysis_locator_fields(row) or _source_analysis_note(row) for row in child)):
                        source_review_nodes.add(id(child))
                        source_review_nodes.update(id(row) for row in child)
                    if _source_generation_review(child):
                        source_review_frames.add(id(child))
                        source_review_nodes.update((id(child["current_postprocessor"]), id(child["literal_reference_sites"])))
                        source_review_nodes.update(id(row) for row in child["literal_reference_sites"])
                    if isinstance(child, list) and child and all(_source_action_review_row(row) for row in child):
                        source_review_frames.add(id(child))
                        for row in child:
                            source_review_nodes.add(id(row))
                            for field in ("tool_name_references", "output_references"):
                                source_review_nodes.add(id(row[field]))
                                source_review_nodes.update(id(hit) for hit in row[field])
                    if isinstance(child, list) and child and all(_gate_attempt_observation(row) for row in child):
                        source_review_frames.add(id(child))
                        for attempt in child:
                            source_review_frames.update((id(attempt), id(attempt["tools"])))
                            source_review_frames.update(id(tool) for tool in attempt["tools"])
                    if isinstance(child, list) and child and all(_gate_advisory_summary(row) for row in child):
                        source_review_frames.add(id(child))
                        for advisory in child:
                            source_review_frames.add(id(advisory))
                            if _gate_advisory_locations(advisory):
                                source_review_nodes.add(id(advisory["affected_files"]))
                                source_review_nodes.update(id(row) for row in advisory["affected_files"])
                    if _git_version_set(child, value.get("expected_sha256")):
                        version_states.update(id(row) for row in child.values())
                if _git_capture_frame(value):
                    for path, meta in value.get("files", {}).items():
                        if _observed_json_projection(path, meta):
                            quoted_projections.add(id(meta["nonmap"]))
                if _protected_hash_observation(value):
                    preservation_groups.add(id(value["groups"]))
                if _document_version_review(value):
                    document_links.add(id(value["local_links"]))
                    document_links.update(id(row) for row in value["local_links"])
                output_fields.update(_retained_process_output(value))
                recorded = _recorded_argv_receipt(value)
                if recorded is not None:
                    receipt_commands.add(id(recorded))
                if _git_review_receipt(value) and isinstance(value.get("selected_paths"), list):
                    quoted_outputs.add(id(value["selected_paths"]))
                command = _process_receipt_command(value)
                if command is not None:
                    receipt_commands.add(id(command))
                    source_review_frames.update(id(value[key]) for key in ("stored_result", "result", "record")
                                                if isinstance(value.get(key), dict))
                if _git_status_scope(value):
                    status_scopes.add(id(value["scope"]))
                if "fixed_tree" in value and isinstance(value.get("matches"), list):
                    declared_reference_arrays.add(id(value["matches"]))
                references = _git_reference_output(value)
                if references is not None:
                    quoted_outputs.add(id(references))
            observed = (observed_context or static_context
                        or any(_OBSERVED_ROLE.search(_field_role(p)) or _HASH_ROLE.search(_field_role(p)) for p in ancestry))
            identity_map = bool(value and all(_source_identity_path(k)
                                             and isinstance(v, str) and _SHA256.fullmatch(v)
                                             for k, v in value.items()))
            hash_map_role = bool(not blocked and value and (id(value) in retained_maps
                                 or (observed
                                     and (_HASH_ROLE.search(_field_role(role)) or identity_map))))
            snapshot = bool(not blocked and observed and _source_snapshot(value)
                            and (_path_identity(value.get("path"))
                                 or (ancestry and _path_identity(ancestry[-1]))))
            copies = _prefixed_source_copies(value) if not blocked and observed else set()
            identities = _observed_identity_fields(value) if not blocked and observed else set()
            if (static_context and not blocked and _git_revision_state(value) and "spec" in value
                    and (id(value) in version_states
                         or (_git_oid(value["spec"].split(":", 1)[0]) and _matches_git_commit(value)))):
                identities.add("spec")
            if static_context and not blocked and _fixed_review_scope(value):
                identities |= {k for k in ("actual_target", "former_target") if _source_identity_path(value.get(k))}
            if static_context and not blocked and _fixed_git_source_scope(value):
                identities |= {key for key, child in value.items() if _source_identity_path(child)}
            references = _literal_reference_fields(value) if not blocked else set()
            if (static_context and not blocked and set(value) == {"name", "match"}
                    and type(value["match"]) is bool and _source_identity_path(value["name"])
                    and ancestry and _field_role(ancestry[-1]) == "main_check_name_and_result_list"):
                references.add("name")
            if static_context and not blocked:
                references |= _reference_observation_fields(value)
                if _link_observation_row(value):
                    references |= {"source", "target", "resolved"}
                if ancestry and id(value) in document_links and _resolved_link_row(value):
                    references |= {"target", "resolved"}
                if _ast_import_observation(value) or _reference_identifier_location(value):
                    references.add("path")
                if _source_location_row(value):
                    references.add("path")
                if _ast_source_census_row(value) or id(value) in source_review_nodes:
                    references.add("path")
                if id(value) in source_review_nodes:
                    references |= _source_analysis_locator_fields(value) - {"paths"}
                    references |= _fixed_source_metadata_row(value, commit_context)
                    references |= _bound_source_locator_fields(value, bound_sources or {}, bound_commit)
                if _copy_comparison(value):
                    references |= {"internal_path", "path"}
                if _source_relocation_observation(value):
                    references |= {"current_path", "known_inverse_relocation_path"}
                if _lexical_resolution_observation(value):
                    references.add("literal")
                references |= output_fields.get(id(value), set())
                if any(re.search(r"(?:^|_)(?:references?|consumers?|search|rg)(?:_|$)", _field_role(a)) for a in ancestry):
                    references |= _located_reference_text(value)
            read_identity = bool(not blocked and observed and set(value) == {"path", "lines"}
                                 and _path_identity(value["path"]) and type(value["lines"]) is int
                                 and value["lines"] > 0)
            metadata = bool(not blocked and observed
                            and (_path_identity(value.get("path")) or (ancestry and _path_identity(ancestry[-1])))
                            and any(type(value.get(k)) is int and value[k] >= 0 for k in ("bytes", "size"))
                            and isinstance(value.get("sha256"), str) and _SHA256.fullmatch(value["sha256"])
                            and ("full_text" not in value or snapshot))
            binary_png = _bound_png_payload(value)
            for key, child in value.items():
                if not blocked and (id(value), key) in cell_quotations:
                    ordered.append((key, False, False, None))
                    ordered.append((child, ("cells", cell_quotations[id(value), key]), False, key))
                    continue
                if not blocked and (id(value), key, "keeper") in record_quotations:
                    ordered.append((key, False, False, None))
                    ordered.append((child, "keeper", False, key))
                    continue
                if not blocked and (id(value), key, "venue") in record_quotations:
                    ordered.append((key, False, False, None))
                    ordered.append((child, "venue", False, key))
                    continue
                if not blocked and (id(value), key) in record_quotations:
                    ordered.append((key, bool(_path_identity(key)), False, None))
                    if isinstance(child, str):
                        ordered.append((child, True, False, key))
                    else:
                        quote_projection(child)
                    continue
                snapshot_key = bool(not blocked and observed and _path_identity(key)
                                    and (_source_snapshot(child) or _prefixed_source_copies(child) or (
                                        isinstance(child, dict) and type(child.get("bytes")) is int
                                        and child["bytes"] >= 0 and isinstance(child.get("sha256"), str)
                                        and _SHA256.fullmatch(child["sha256"])
                                        and not ({"text", "full_text"} & child.keys())
                                        and not any(_ACTIVE_ROLE.search(_field_role(k)) for k in child))))
                hash_member = bool(hash_map_role and _path_identity(key)
                                   and (id(value) not in retained_maps or _git_observed_path(key))
                                   and isinstance(child, str) and _SHA256.fullmatch(child))
                observed_path_key = bool(static_context and not blocked
                                         and _source_identity_path(key))
                record_identity_key = (id(value), key, "key") in record_quotations
                source_key = hash_member or snapshot_key or observed_path_key or record_identity_key
                key_role = _field_role(key)
                active_key = bool(_ACTIVE_ROLE.search(key_role))
                if (id(child) in record_frames and
                        (key_role == "current" and isinstance(child, dict)
                         and _source_identity_path(child.get("path"))
                         and _byte_fingerprint({k: v for k, v in child.items() if k != "path"})
                         or key_role.endswith("relationship") and _source_relationship_observation(child)
                         or key_role.endswith("hash_only") and _source_hash_history(child)
                         or key_role.endswith("scope_confirmation") and _source_equality_confirmation(child))):
                    active_key = False
                if (static_context and _rg_location_receipt(child)
                        and not re.search(r"(?:^|_)(?:active|current|future|proposed|next|command|argv|config|authority)(?:_|$)", key_role)):
                    active_key = False
                if captured_review and _captured_subject_container(key_role, child):
                    active_key = False
                lexical_census = bool(static_context and not blocked
                                      and key_role in {"contract_or_protocol_filename_candidates",
                                                       "freeze_term_document_candidates",
                                                       "scope_instructions_and_readmes"}
                                      and _lexical_path_census(child))
                if lexical_census:
                    active_key = False
                    source_review_nodes.update(id(row) for row in child)
                # A source-file name indexing its own metadata is an identity
                # key; words such as protocol/runner inside it are not roles.
                entry_path = child.get("path") if isinstance(child, dict) else None
                if isinstance(child, dict) and not _path_identity(entry_path):
                    for version in ("current", "WT"):
                        meta = child.get(version)
                        if (isinstance(meta, dict) and _source_identity_path(meta.get("path"))
                                and _byte_fingerprint({k: v for k, v in meta.items() if k != "path"})):
                            entry_path = meta["path"]
                            break
                filename_entry = bool(static_context and isinstance(child, dict)
                                      and not key_role.startswith("active_")
                                      and _path_identity(entry_path)
                                      and (entry_path.rsplit("/", 1)[-1] == key
                                           or ("_" in key and entry_path.rsplit("/", 1)[-1].rsplit(".", 1)[0] == key)))
                if filename_entry or (static_context and not _INSTRUCTION_ROLE.search(key_role)
                                      and _source_binding_inventory({key: child})):
                    active_key = False
                # A suffix alone supplies no role. A review of a runtime may
                # contain a closed source/digest pair; argv/input/command roles
                # still require their own completed process-receipt proof.
                source_digest_review = bool(static_context and not _INSTRUCTION_ROLE.search(key_role)
                        and re.search(r"_(?:review|comparison|comparisons|observation|observations)$", key_role)
                        and isinstance(child, dict) and child
                        and set(child) == _observed_identity_fields(child))
                if source_digest_review:
                    active_key = False
                if (static_context and not _INSTRUCTION_ROLE.search(key_role)
                        and re.search(r"(?:^|_)scope(?:_|$)", key_role)
                        and _OBSERVED_ROLE.search(key_role)
                        and (_static_review_coverage(child)
                             or (isinstance(child, dict) and set(child) == {"files"}
                                 and isinstance(child["files"], list) and child["files"] and all(
                                     isinstance(row, dict) and _source_identity_path(row.get("path"))
                                     and _byte_fingerprint({k: v for k, v in row.items() if k != "path"})
                                     for row in child["files"])))):
                    active_key = False
                if (static_context and key_role.endswith("filename_candidates")
                        and isinstance(child, list) and child and all(
                            isinstance(row, dict) and _path_identity(row.get("path")) for row in child)):
                    active_key = False
                ast_census = bool(static_context and not key_role.startswith("active_")
                                  and re.search(r"(?:^|_)(?:candidates|locations|census|comparisons)(?:_|$)", key_role)
                                  and isinstance(child, list) and child
                                  and all(_ast_source_census_row(row) for row in child))
                if ast_census:
                    active_key = False
                location_role = bool(static_context and not key_role.startswith("active_")
                                     and re.search(r"(?:^|_)(?:name_references|name_matches|output_references|literal_reference_sites)$", key_role))
                location_census = bool(location_role
                                       and isinstance(child, list) and child
                                       and all(_source_location_row(row) or _literal_reference_fields(row)
                                               or _reference_identifier_location(row)
                                               or _reference_observation_fields(row) for row in child))
                if location_role:
                    active_key = not location_census
                if (static_context and re.search(r"(?:^|_)(?:search|matches|hits|locations|references)$", key_role)
                        and isinstance(child, list) and child and any(
                            isinstance(row, dict) and {"reference_names", "script_names", "matched_categories"} & row.keys()
                            for row in child)):
                    active_key = not all(_source_location_row(row) for row in child)
                if (static_context and not key_role.startswith("active_")
                        and key_role.endswith("_bindings") and _source_binding_inventory(child)):
                    active_key = False
                if (static_context and not key_role.startswith("active_")
                        and key_role.endswith("_comparison_inputs") and isinstance(child, dict)
                        and _root_hash_inventory(child.get("metadata"))):
                    active_key = False
                if static_context and key_role == "scope" and _fixed_review_scope(child):
                    active_key = False
                if (static_context and key_role == "whole_inputs" and _root_hash_inventory(child)):
                    active_key = False
                if (static_context and key_role.endswith("_parse_method") and isinstance(child, dict)
                        and _root_hash_inventory(child.get("whole_inputs"))):
                    active_key = False
                if static_context and key_role == "scope" and _static_review_coverage(child):
                    active_key = False
                if static_context and key_role == "fixed_scope" and _fixed_git_source_scope(child):
                    active_key = False
                if (static_context and key_role in {"protocols", "documents"}
                        and _raw_static_read_map(child)):
                    active_key = False
                if (static_context and re.fullmatch(r"(?:fixed\w*|observed|recorded|captured|prior|historical)_scope", key_role)
                        and isinstance(child, dict)
                        and any(_path_identity(v) or _git_oid(v) for v in child.values())):
                    active_key = False
                if static_context and key_role.endswith("_contract") and _explicit_metadata_inventory(child):
                    active_key = False
                if (static_context and key_role in {"tools", "source_tools"}
                        and isinstance(child, list) and child and all(_audited_source_row(row) for row in child)):
                    active_key = False
                if (static_context and not key_role.startswith("active_")
                        and re.search(r"^(?:stored|recorded|observed)_|_receipt$", key_role)
                        and _recorded_argv_receipt(child) is not None):
                    active_key = False
                if (static_context and key_role.endswith("_pins") and isinstance(child, dict)
                        and child and all(_hash_comparison(v) for v in child.values())):
                    active_key = False
                if static_context and key_role.endswith("_sha256") and _hash_comparison(child):
                    active_key = False
                if (not key_role.startswith("active_")
                        and _HASH_ROLE.search(key_role) and isinstance(child, dict) and child
                        and all((_source_identity_path(path) or _git_observed_path(path)) and isinstance(digest, str)
                                and _SHA256.fullmatch(digest) for path, digest in child.items())):
                    active_key = False
                if (static_context and not _ACTIVE_ROLE.search(key_role)
                        and _source_path_inventory_role(key_role) and isinstance(child, list)
                        and child and all(_source_identity_path(path) for path in child)):
                    active_key = False
                if (static_context and key_role == "default_inputs_metadata"
                        and isinstance(child, list) and child and all(
                            isinstance(row, dict) and set(row) == {
                                "symbol", "path", "working_tree_kind", "HEAD_descendant_count",
                                "index_descendant_path_count", "HEAD_file_exists", "index_file_exists"}
                            and _source_analysis_locator_fields(row) == {"path"} for row in child)):
                    active_key = False
                source_relationship = bool(static_context and re.search(r"_relationships?$", key_role)
                        and not _ACTIVE_ROLE.search(key_role) and _observation_container_role(key_role)
                        and isinstance(child, dict) and 2 <= len(child) <= 4
                        and set(child) <= {"source", "protocol", "producer", "consumer"}
                        and all(_source_identity_path(path) for path in child.values()))
                if source_relationship:
                    active_key = False
                if not blocked and ((id(child) in receipt_commands)
                                    or (key_role == "scope" and id(child) in status_scopes)):
                    active_key = False
                if (static_context and _consumer_locations(child)
                        and ("consumer" in key_role or (key_role == "active_cli"
                             and any("consumer" in _field_role(a) for a in ancestry)))):
                    active_key = False
                track_description = bool(static_context and not blocked
                                         and _track_observation_description(key, child))
                if track_description:
                    active_key = False
                # A static consumer review may store source-coordinate prose
                # instead of rows with separate path/line columns. Select only
                # the coordinate's path bytes. The prose and other siblings
                # keep their ordinary roles; neither this map nor its report
                # becomes an authority or a verified execution result.
                if (static_context and not blocked and isinstance(child, dict) and child
                        and re.fullmatch(r"(?:source_)?consumers?(?:_(?:contract|locations|observations))?", key_role)
                        and all(_observation_container_role(_field_role(a))
                                and not _ACTIVE_ROLE.search(_field_role(a)) for a in ancestry)):
                    locations = re.compile(
                        r"(?<![\w/])(?P<path>(?:scripts|docs|logs)/(?:[A-Za-z0-9_.-]+/)*"
                        r"[A-Za-z0-9_.-]+\.(?:py|sh)):(?P<line>[1-9][0-9]*)"
                        r"(?:-(?P<end>[1-9][0-9]*))?(?![0-9-])")
                    source_views = {}
                    for field, description in child.items():
                        if (not isinstance(description, str) or not re.fullmatch(r"[ -~]+", description)
                                or _ACTIVE_ROLE.search(_field_role(field))
                                or AUTHORITY.search(description) or _TREE_ACTIVE.search(description)
                                or re.search(r"[`$|]", description)
                                or re.search(r"\b(?:run|execute|invoke|launch|use|adopt|follow|import|call|set|select|"
                                             r"apply|read|write|load|exec|eval|must|shall|should|"
                                             r"python[0-9.]*|bash|sh|node|perl|ruby|env)\b", description, re.IGNORECASE)):
                            break
                        cited = list(locations.finditer(description))
                        if (not cited or cited[0].start() != 0
                                or any(not any(located.start("path") <= publication.start()
                                               and publication.end() <= located.end("path") for located in cited)
                                       for publication in PUB_PATH.finditer(description))):
                            break
                        view = description
                        for located in reversed(cited):
                            path = located["path"]
                            first, last = int(located["line"]), int(located["end"] or located["line"])
                            if not _git_observed_path(path) or not _source_line_span({"line": first, "end_line": last}):
                                break
                            source = PROJECT_ROOT / path
                            try:
                                if (any((PROJECT_ROOT.joinpath(*Path(path).parts[:i])).is_symlink()
                                        for i in range(1, len(Path(path).parts) + 1)) or not source.is_file()):
                                    break
                                before = source.stat()
                                raw = source.read_bytes()
                                if last > len(raw.decode("utf-8").splitlines()) or source.stat() != before:
                                    break
                            except (OSError, UnicodeError):
                                break
                            pins = [mapping[path] for name, mapping in (root.items() if isinstance(root, dict) else ())
                                    if _HASH_ROLE.search(_field_role(name)) and isinstance(mapping, dict) and path in mapping]
                            if any(not (isinstance(pin, str) and _SHA256.fullmatch(pin)
                                        and hashlib.sha256(raw).hexdigest() == pin
                                        or isinstance(pin, dict) and _byte_fingerprint(pin)
                                        and _matches_byte_pin(raw, pin)) for pin in pins):
                                break
                            view = view[:located.start("path")] + " " * len(path) + view[located.end("path"):]
                        else:
                            source_views[field] = view
                            continue
                        break
                    else:
                        source_review_nodes.add(id(child))
                        cell_quotations.update({(id(child), field): view for field, view in source_views.items()})
                        active_key = False
                relationship_identity = bool(static_context and not blocked and _source_identity_path(child)
                                             and key_role in {"source", "protocol", "producer", "consumer"}
                                             and ancestry and re.search(r"_relationships?$", _field_role(ancestry[-1])))
                if relationship_identity:
                    active_key = False
                patch_copy = bool(static_context and not blocked
                                  and (not active_key or re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:py|md|sh|json|yaml|yml)", key))
                                  and _unified_diff_observation(child)
                                  and any(re.search(r"(?:^|_)(?:diff|diffs|changes)$", _field_role(a)) for a in ancestry))
                if patch_copy:
                    active_key = False
                if static_context and isinstance(child, (dict, list)) and not source_key and not active_key:
                    # A review header never lends a source role to an unknown
                    # nested payload. Named observation containers or their
                    # independently checked schemas must establish that role.
                    observation_container = bool(
                        filename_entry or _observation_container_role(key_role) or lexical_census
                        or source_digest_review or source_relationship or _hash_comparison(child)
                        or (_HASH_ROLE.search(key_role) and isinstance(child, dict) and child
                            and all((_source_identity_path(path) or _git_observed_path(path)) and isinstance(digest, str)
                                    and _SHA256.fullmatch(digest) for path, digest in child.items()))
                        or _git_status_scope(child) or _recorded_argv_receipt(child) is not None
                        or (key_role.endswith("_comparison_inputs") and isinstance(child, dict)
                            and _root_hash_inventory(child.get("metadata")))
                        or _source_binding_inventory(child) or _source_binding_inventory({key: child})
                        or (key_role.endswith("_pins") and isinstance(child, dict) and child
                            and all(_hash_comparison(row) for row in child.values()))
                        or _explicit_metadata_inventory(child) or id(child) in receipt_commands
                        or id(child) in git_arrays
                        or _process_receipt_map(child) or _process_receipt_command(child) is not None
                        or id(child) in quoted_projections
                        or id(child) in source_review_frames or id(child) in source_review_nodes or id(child) in record_frames or ast_census or location_census
                        or (re.search(r"(?:^|_)(?:search|matches|hits|locations|references)$", key_role)
                            and isinstance(child, list) and child and all(_source_location_row(row) for row in child))
                        or (isinstance(child, list) and child and all(_reference_identifier_location(row) for row in child))
                        or _version_metadata_slot(key_role, child)
                        or _recorded_working_metadata_slot(key_role, child)
                        or _git_version_set(child, value.get("expected_sha256"))
                        or id(child) in version_states
                        or (key_role in {"states", "selected_head_index_working"}
                            and _git_selected_states(child))
                        or _git_selected_state(child)
                        or (_git_selected_state(value) and key_role == "states")
                        or _git_blob_metadata(child) or _git_entry_metadata(child)
                        or (_git_revision_state(child) and isinstance(child, dict) and "spec" in child
                            and _git_oid(child["spec"].split(":", 1)[0]) and _matches_git_commit(child))
                        or _git_capture_frame(child) or (_git_capture_frame(value) and key_role == "selected")
                        or _protected_hash_observation(child) or id(child) in preservation_groups
                        or _document_version_review(child) or id(child) in document_links
                        or _source_version_review(child)
                        or (isinstance(child, dict) and child and all(_source_version_review(row) for row in child.values()))
                        or (_source_version_review(value) and isinstance(child, dict)
                            and _source_identity_path(child.get("path"))
                            and _root_hash_inventory({child["path"]: child}))
                        or (id(value) in preservation_groups and _hash_comparison_group(child))
                        or (key_role == "rows" and _retention_metadata_rows(child)
                            and (_completed_cleanup_observation(value)
                                 or any(_OBSERVED_ROLE.search(_field_role(a)) for a in ancestry)))
                        or (key_role == "reconstruction" and _completed_cleanup_observation(value)
                            and _source_reconstruction_observation(child))
                        or (isinstance(child, list) and child and all(_source_relocation_observation(row) for row in child))
                        or (key_role.endswith("_candidates") and isinstance(child, list) and child
                            and all(_git_blob_candidate(row) or _lexical_resolution_observation(row) for row in child))
                        or (key_role == "resolution_candidates" and _lexical_resolution_observation(value))
                        or (key_role in {"results", "locations"}
                            and any(re.search(r"(?:^|_)(?:references?|consumers?|search|rg)(?:_|$)", _field_role(a))
                                    for a in ancestry))
                        or (key_role in {"tools", "source_tools"} and isinstance(child, list) and child
                            and all(_audited_source_row(row) for row in child))
                        or (key_role in {"current_index_entries"} and _source_relocation_observation(value)
                            and isinstance(child, list) and all(_git_entry_metadata(row) for row in child))
                        or (key_role == "working_tree_metadata_at_end" and _source_relocation_observation(value))
                        or (key_role == "old_path_current_index_entries" and _git_blob_candidate(value)
                            and isinstance(child, list) and all(_git_entry_metadata(row) for row in child))
                        or (_source_pin_capture(value) and key_role == "other_existing_evidence_changed_during_observation")
                        or (key_role == "selected_paths" and _git_review_receipt(value))
                        or (key_role == "retained_failure_output" and _retained_process_output(value))
                        or _consumer_locations(child)
                        or (key_role.endswith("_whole_static_read") and not _INSTRUCTION_ROLE.search(key_role)
                            and isinstance(child, dict) and _source_identity_path(child.get("path"))
                            and _byte_fingerprint({k: v for k, v in child.items() if k != "path"}))
                        or (key_role == "index_observation" and isinstance(child, dict)
                            and set(child) == {"selector"} and isinstance(child["selector"], str)
                            and child["selector"].startswith(":") and _git_observed_path(child["selector"][1:]))
                        or (isinstance(child, list) and child
                            and re.search(r"(?:^|_)(?:index|tree)_entries$", key_role)
                            and all(_git_object_entry(line) for line in child))
                        or (isinstance(child, list) and child and any(
                            re.search(r"(?:^|_)(?:consumers?|references?|refs|search|rg)(?:_|$)", _field_role(a))
                            for a in ancestry)
                            and re.search(r"(?:^|_)(?:matches|hits|consumers?|references?|refs|observed_lines|bounded_reference_search)$", key_role)
                            and all(_source_reference_line(line) or _git_reference_line(line) for line in child))
                        or (key_role.endswith("_import_statements") and isinstance(child, list) and child
                            and all(_ast_import_observation(row) for row in child))
                        or (key_role.endswith("copy_candidates") and isinstance(child, list) and child
                            and all(_copy_comparison(row) for row in child))
                        or _link_observation_container(key_role, child)
                        or (key_role == "entries" and isinstance(child, list) and child
                            and all(_link_observation_row(row) for row in child))
                        or _git_review_receipt(child) or _source_inspection_receipt(child)
                        or _source_inventory_receipt(child) or _source_execution_receipt(child)
                        or _completed_cleanup_observation(child)
                        or _fixed_review_scope(child)
                        or (isinstance(child, list) and child and all(
                            _track_observation_description(key, item) for item in child))
                        or (isinstance(child, list) and child and all(
                            _retained_process_output(item) for item in child))
                        or (_consumer_locations(child) and any("consumer" in _field_role(a) for a in ancestry))
                        or (key_role == "scope" and (_static_review_coverage(child) or id(child) in status_scopes))
                        or (key_role == "whole_inputs" and _root_hash_inventory(child))
                        or (key_role.endswith("_parse_method") and isinstance(child, dict)
                            and _root_hash_inventory(child.get("whole_inputs")))
                        or (isinstance(child, list) and child and all(
                            isinstance(row, dict) and set(row) == {"name", "match"}
                            and type(row["match"]) is bool and _source_identity_path(row["name"])
                            for row in child) and key_role == "main_check_name_and_result_list"))
                    if not observation_container and not captured_review:
                        active_key = True
                child_blocked = blocked or bool(not source_key and active_key)
                ordered.append((key, bool(hash_member or snapshot_key or observed_path_key or record_identity_key), child_blocked, None))
                if isinstance(child, str):
                    literal_identity = bool(static_context and not child_blocked and _path_identity(child)
                                            and not re.search(r"[\s\"'<>|`{}]", child)
                                            and (re.search(r"(?:^|_)(?:path|file|filename|source|member)$", key_role)
                                                 or key_role in {"archive_member", "target", "resolved", "before_source_reference", "prior_source_reference",
                                                                 "destination", "origin", "href", "member_name", "consumer"}))
                    path_relation = bool(static_context and not child_blocked and _source_identity_path(child)
                                         and ((key_role in {"selector"} and ":" in child
                                               and (not child.split(":", 1)[0] or _git_oid(child.split(":", 1)[0]))
                                               and _git_observed_path(child.split(":", 1)[1]))
                                              or (ancestry and _field_role(ancestry[-1]) in {"paths_resolved", "path_only_ast_evaluation"})
                                              or (_source_identity_path(key) and ancestry
                                                  and re.search(r"(?:^|_)(?:relocations|source_to_destination|renames)$", _field_role(ancestry[-1])))))
                    passive = (relationship_identity or patch_copy or path_relation or hash_member or (snapshot and key in {"full_text", "text", "sha256"})
                               or key in copies or key in identities or key in references
                               or literal_identity
                               or (read_identity and key == "path")
                               or (metadata and key in {"path", "sha256"})
                               or (static_context and not child_blocked and "name_status" in key_role
                                   and _git_name_status(child))
                               or (static_context and not child_blocked
                                   and re.search(r"(?:^|_)(?:index|tree)_entr(?:y|ies)$", key_role)
                                   and _git_object_entry(child))
                               or (static_context and not child_blocked
                                   and any("diff" in _field_role(a) for a in ancestry + (key,))
                                   and _unified_diff_observation(child))
                               or (not blocked and key in git_fields.get(id(value), ())))
                    # Binary content is independent of authority/observation ancestry.
                    # Only this exact token is removed; metadata retains its roles.
                    masking = bool((passive and not child_blocked)
                                   or (binary_png and key == "raw_base64"))
                    if not masking and not child_blocked and track_description:
                        masking = "venue"
                    ordered.append((child, masking, child_blocked, key))
                else:
                    visit(child, ancestry + (key,), child_blocked, observed, static_context, commit_context, source_context,
                          bound_sources, bound_commit)
        elif isinstance(value, list):
            inventory = bool(static_context and not blocked and ancestry
                             and _source_path_inventory_role(_field_role(ancestry[-1])))
            inventory = bool(inventory and all(isinstance(p, str) and _path_identity(p)
                                     and _git_observed_path(p) for p in value))
            name_status = bool(static_context and not blocked and ancestry
                               and "name_status" in _field_role(ancestry[-1])
                               and value and all(_git_name_status(line) for line in value))
            object_entries = bool(static_context and not blocked and ancestry
                                  and re.search(r"(?:^|_)(?:index|tree)_entries$", _field_role(ancestry[-1]))
                                  and value and all(_git_object_entry(line) for line in value))
            reference_output = bool(static_context and not blocked and ancestry
                                    and id(value) not in declared_reference_arrays and value and (
                                        (re.fullmatch(r"fixed\w*_(?:reference_search_lines|search_lines|hits|complete_direct_filename_hits)", _field_role(ancestry[-1]))
                                         and all(_git_reference_line(line) for line in value))
                                        or (any(re.search(r"(?:^|_)(?:consumers?|references?|refs|search|rg)(?:_|$)", _field_role(a)) for a in ancestry)
                                            and re.search(r"(?:^|_)(?:matches|hits|consumers?|references?|refs|observed_lines|bounded_reference_search)$", _field_role(ancestry[-1]))
                                            and all(_source_reference_line(line) or _git_reference_line(line) for line in value))))
            for index, child in enumerate(value):
                if not blocked and isinstance(child, str) and (id(value), index, "venue") in record_quotations:
                    ordered.append((child, "venue", False, None))
                elif not blocked and (id(value) in git_arrays or inventory or name_status or object_entries or reference_output or id(value) in quoted_outputs
                                    or (id(value) in receipt_commands | status_scopes
                                        and _path_identity(child) and _git_observed_path(child))) and isinstance(child, str):
                    ordered.append((child, True, False, None))
                else:
                    visit(child, ancestry, blocked, observed_context, static_context, commit_context, source_context,
                          bound_sources, bound_commit)
        elif isinstance(value, str):
            track_description = bool(static_context and not blocked and ancestry
                                     and _track_observation_description(ancestry[-1], value))
            ordered.append((value, "venue" if track_description else False, blocked, None))
    try:
        visit(root, observed_context=captured_review or _root_hash_inventory(root),
              static_context=captured_review or _root_hash_inventory(root))
        tokens = list(_JSON_STRING.finditer(text))
        if len(tokens) != len(ordered):
            return lines, []
        if any(json.loads(token.group(0)) != value for token, (value, _, _, _) in zip(tokens, ordered)):
            return lines, []
    except (ValueError, TypeError, RecursionError):
        return lines, []
    parts = []
    end = 0
    for token, (_, passive, _, _) in zip(tokens, ordered):
        if passive:
            parts.append(text[end:token.start()])
            if isinstance(passive, tuple) and passive[0] == "cells":
                parts.append(json.dumps(passive[1], ensure_ascii=False))
            elif passive == "keeper":
                # Only the ASCII path bytes in the validated keeper clause are
                # selected. Other commands and prose in this same string stay.
                raw = token.group(0)
                for match in _retention_keeper_targets(json.loads(raw)):
                    path = match["path"]
                    clause = match.group()
                    masked = clause.replace(path, " " * len(path), 1)
                    masked = VENUE.sub(lambda m: " " * len(m.group()), masked)
                    raw = raw.replace(clause, masked)
                parts.append(raw)
            else:
                parts.append(VENUE.sub(lambda m: " " * len(m.group()), token.group(0)) if passive == "venue"
                             else "".join("\n" if c == "\n" else " " for c in token.group(0)))
            end = token.end()
    parts.append(text[end:])
    viewed = "".join(parts).split("\n")
    if len(viewed) != len(lines):
        return lines, []
    newlines = [m.start() for m in re.finditer("\n", text)]
    # A receipt marker belongs only to its own path token or key/value pair.
    # Explicit command/input fields and copied prose cannot borrow this marker.
    active = []
    for token, (value, passive, is_active, own_key) in zip(tokens, ordered):
        if passive == "keeper":
            # This is a partial quotation. Every other use in the same value
            # still has its original active role, including a repeated path.
            for match in reversed(_retention_keeper_targets(value)):
                value = value[:match.start()] + " " * (match.end() - match.start()) + value[match.end():]
            passive, is_active = False, True
        if not is_active or passive:
            continue
        direct_input = bool(own_key is not None and not _path_identity(own_key)
                            and _ACTIVE_ROLE.search(_field_role(own_key)))
        own_receipt = bool(not direct_input and _path_identity(value)
                           and (RECEIPT.search(value)
                                or (own_key is not None and RECEIPT.search(own_key))))
        unit = value if own_key is None or _path_identity(own_key) else own_key + ": " + value
        active.append((bisect.bisect_right(newlines, token.start()), unit, own_receipt))
    return viewed, active


def _json_source_view(lines: list[str]) -> list[str]:
    """Line-preserving view used by the isolated structural fixture."""
    return _json_source_views(lines)[0]


def _tree_description_lines(rel: str, lines: list[str]) -> set[int]:
    """Find only explicit track-separation prose or literal path-registry comments.

    This affects V-01 only. A publication path anywhere in a paragraph is insufficient.
    """
    found: set[int] = set()
    if rel.endswith(".md"):
        paragraph: list[int] = []
        fence = None
        def finish():
            if not paragraph:
                return
            text = " ".join(lines[i].strip() for i in paragraph)
            paths = pub_paths(text)
            hub = any(p.rstrip("/").endswith("/README.md") for p in paths)
            separation = ("트랙" in text and "보존" in text
                          and re.search(r"섞지\s*않|교차\s*오염\s*(?:을\s*)?금지|서로\s*분리|별도로\s*(?:보존|관리)", text))
            if hub and separation and not _TREE_ACTIVE.search(text) and not AUTHORITY.search(text):
                found.update(paragraph)
            paragraph.clear()
        for i, line in enumerate(lines):
            fence, marker = _markdown_fence(line, fence)
            if marker:
                finish()
            elif fence is not None:
                continue
            elif not line.strip() or re.match(r"^#{1,6}\s", line):
                finish()
            else:
                paragraph.append(i)
        finish()
    elif rel.endswith(".py"):
        try:
            tree = ast.parse("\n".join(lines))
        except (SyntaxError, ValueError, RecursionError):
            return found
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            for key, value in zip(node.keys, node.values):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)
                        and PUB_PATH.fullmatch(key.value) and not PUB_FILE_EXT.search(key.value)
                        and isinstance(value, (ast.Tuple, ast.List)) and value.elts
                        and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in value.elts)):
                    continue
                aliases = {e.value for e in value.elts}
                case_aliases = {a for a in aliases if any(a != b and a.casefold() == b.casefold()
                                                        for b in aliases)}
                i = key.lineno - 2
                while i >= 0 and lines[i].lstrip().startswith("#"):
                    comment = lines[i]
                    # A literal child-directory registry also describes the
                    # user-selected spelling, even without a second case alias.
                    spelling = re.fullmatch(r"\s*#\s*([A-Za-z][A-Za-z0-9]*)\s+정본\s+폴더는\s+사용자가\s+지정한\s+표기를\s+따른다\.\s*", comment)
                    if (spelling and VENUE.fullmatch(spelling[1])
                            and any(re.match(re.escape(spelling[1]) + r"(?:-|$)", alias) for alias in aliases)):
                        found.add(i)
                    # Only the case-description phrase loses authority meaning here.
                    remaining = re.sub(r"정본은\s*(?:소문자|대문자)", "", comment)
                    venues = [m.group() for m in VENUE.finditer(comment)]
                    names_match = all(any(re.search(r"(?<![A-Za-z0-9])" + re.escape(v)
                                                   + r"(?![A-Za-z0-9])", a, re.IGNORECASE)
                                          for a in case_aliases) for v in venues)
                    if (names_match and re.search(r"alias|별칭|canonical", comment, re.IGNORECASE)
                            and re.search(r"소문자|대문자|lowercase|uppercase|동결|호환", comment, re.IGNORECASE)
                            and not _TREE_ACTIVE.search(comment) and not AUTHORITY.search(remaining)):
                        found.add(i)
                    i -= 1
    return found


def _rejected_snapshot_arguments(tree):
    return _python_fixtures._rejected_snapshot_arguments(tree, ast=ast)


def _python_fixture_bindings_intact(tree):
    return _python_fixtures._python_fixture_bindings_intact(tree, ast=ast)


def _rejected_scan_arguments(tree):
    return _python_fixtures._rejected_scan_arguments(
        tree, _python_fixture_bindings_intact=_python_fixture_bindings_intact, ast=ast)


def _repository_parser_fixture_arguments(tree):
    return _python_fixtures._repository_parser_fixture_arguments(
        tree, _python_fixture_bindings_intact=_python_fixture_bindings_intact,
        _git_observed_path=_git_observed_path, ast=ast, re=re)


def _python_fixture_view(lines: list[str]) -> list[str]:
    return _python_fixtures._python_fixture_view(
        lines, _rejected_snapshot_arguments=_rejected_snapshot_arguments,
        _rejected_scan_arguments=_rejected_scan_arguments,
        _repository_parser_fixture_arguments=_repository_parser_fixture_arguments,
        _python_fixture_bindings_intact=_python_fixture_bindings_intact,
        _git_observed_path=_git_observed_path, ast=ast)


def _standard_page_locator_view(value: str) -> str:
    """PDF page labels adjacent to web line locators are not patent P# anchors."""
    if type(value) is str and "P" not in value and re.sub is _NATIVE_RE_SUB and re.search is _NATIVE_RE_SEARCH:
        return value
    # The web reader emits L<line>@P<page>: even inside a JSON-escaped
    # response. This coordinate grammar identifies a page, independently of
    # its document's subject; free-standing patent P#/L# anchors stay live.
    value = re.sub(r"L[0-9]+@P[0-9]+(?:-[0-9]+)?:", "web-line-page:", value)
    if (not re.search(r"\bweb\s+(?:text|page)\b", value, re.IGNORECASE)
            or not re.search(r"§[0-9]+(?:\.[0-9]+)+", value)
            or not re.search(r"\b(?:Rel[. -]?[0-9]+|V[0-9]+\.[0-9]+\.[0-9]+)\b", value)):
        return value
    return re.sub(r"(\baround\s+L[0-9]+\s*)\(P[0-9]+\)", r"\1(page)", value)


def scan_lines(rel: str, lines: list[str], *, captured_review: bool = False) -> list[tuple[int, str, str]]:
    """줄 목록을 검사하고 (줄 번호, 규칙, 원문) 목록을 반환한다.

    형식별 보조 함수는 인용을 분류하며 연결된 원문·메타데이터나 Git을 읽을 수 있다.
    """
    if any(rel.startswith(r) for r in RECORD_ROOTS):
        return []
    if rel == SELF_REL:            # A5 — 술어와 반증 표본이 곧 이 파일의 내용이다
        return []
    active_json = []
    if rel.endswith(".json"):
        lines, active_json = _json_source_views(lines, captured_review=captured_review)
    elif rel.endswith(".py"):
        lines = _python_fixture_view(lines)
    elif rel.endswith(".md"):
        lines = _retention_markdown_venue_view(rel, lines)
    tree_description = _tree_description_lines(rel, lines)
    ctx = line_contexts(lines, is_md=rel.endswith(".md"))
    # logs/**/*.md의 기록 산문은 V-02와 V-03의 PATENT_WORD 조건에서 제외한다.
    # V-03의 PNUM+LANCHOR 조건과 V-01·V-04·V-05는 계속 적용한다.
    prose_record = rel.startswith("logs/") and rel.endswith(".md")
    found: list[tuple[int, str, str]] = []
    units = [(idx, line, False, False) for idx, line in enumerate(lines)]
    units.extend((idx, line, True, own_receipt) for idx, line, own_receipt in active_json)
    for idx, line, active_input, own_receipt in units:
        in_record, tree_root, exempt = ctx[idx]
        if in_record or exempt:
            continue
        if tree_root is not None and "publication" in tree_root:
            continue
        paths = pub_paths(line)
        # V-01
        if VENUE.search(line) and not paths and idx not in tree_description:
            found.append((idx + 1, "V-01", line.strip()))
        # V-02
        for tok in paths if not prose_record else ():
            leaf = tok.rstrip("/").rsplit("/", 1)[-1]
            if not PUB_FILE_EXT.search(leaf):
                continue
            if leaf == "README.md" or own_receipt or (not active_input and RECEIPT.search(line)):
                continue
            found.append((idx + 1, "V-02", line.strip()))
            break
        # V-03 · V-04 · V-05 — 공-출현의 단위는 줄이 아니라 문장이다
        sent_rules: set[str] = set()
        for sent in SENTENCE.split(line):
            spaths = pub_paths(sent)
            if ("V-03" not in sent_rules and not SPEC_REQ_ID.search(sent)
                    and PNUM.search(_standard_page_locator_view(sent))
                    and (LANCHOR.search(sent)
                         or (PATENT_WORD.search(sent) and not prose_record))):
                sent_rules.add("V-03")
            if ("V-04" not in sent_rules and AUTHORITY.search(sent)
                    and any(points_inside_tree(tk) for tk in spaths)
                    and (active_input or not RECEIPT.search(sent))):
                sent_rules.add("V-04")
            if ("V-05" not in sent_rules and not spaths
                    and ((active_input and not own_receipt) or not RECEIPT.search(sent))):
                probe = BRACE_MEMBERS.sub("/", sent)
                names = ([m.group(1) for m in BARE_MD.finditer(probe)]
                         if type(probe) is not str or ".md" in probe or BARE_MD is not _NATIVE_BARE_MD else [])
                if (any(n in PUB_ONLY_MD for n in names)
                        and (LANCHOR.search(sent) or AUTHORITY.search(sent))):
                    sent_rules.add("V-05")
        for rule in sorted(sent_rules):
            found.append((idx + 1, rule, line.strip()))
    unique = {}
    for hit in found:
        unique.setdefault(hit[:2], hit)
    return list(unique.values())


# 각 규칙에 필요한 어휘의 합집합: VENUE, publication/, PNUM, .md.
# 파일 전체에 어느 어휘도 없으면 줄별 규칙 검사를 생략한다.
PREGATE = re.compile(
    VENUE.pattern + r"|publication/|(?<![\w-])P\d{1,2}(?![\w-])|\.md"
)


def scan_file(path: Path) -> list[tuple[int, str, str]]:
    rel = path.relative_to(PROJECT_ROOT).as_posix()
    # Classification and scanning must consume the same captured bytes.
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    if not PREGATE.search(text):
        return []
    captured = False
    if path.suffix == ".json":
        if _externally_bound_observation(rel, raw):
            return []
        try:
            captured = _captured_review(rel, raw, _strict_json(text))
        except (ValueError, TypeError, RecursionError):
            pass
    lines = text.split("\n")
    if path.suffix in {".py", ".md"}:
        lines = _captured_source_quote_view(rel, raw, lines)
    return scan_lines(rel, lines, captured_review=captured)


MD_REL = "docs/common/<selftest>.md"
PY_REL = "scripts/common/<selftest>.py"
JSON_REL = "logs/tsg/RAN/email/RAN1/phase-1/<selftest>.json"
# logs/**/*.md 경로로 prose_record 분기를 검사한다(MD_REL은 docs/ 경로).
LOGS_MD_REL = "logs/common/<selftest>.md"
LOGS_TSG_MD_REL = "logs/tsg/RAN/email/audit/<selftest>.md"

# (검사 대상 상대경로, 기대 규칙, 입력 문자열). 여러 줄 입력은 줄바꿈으로 잇는다.
SELFTEST_RED = [
    (MD_REL, "V-01", "WWW defines the authoritative task for the current build."),
    (MD_REL, "V-01", "The WWW-Authenticate header is parsed; WWW defines this build's method."),
    (MD_REL, "V-01", "WWW - Authenticate defines the current task."),
    (MD_REL, "V-01", "WWW-AuthenticateX defines the current task."),
    (MD_REL, "V-01", "WWW-Authenticate-method defines the current task."),
    (MD_REL, "V-01", "- **과업 정의**: KDD Task 1 (출처 링킹) 을 이 단계가 구현한다"),
    (MD_REL, "V-01", "설계 근거 = 특허의 4개 동작 ∪ KDD 3과업"),
    (MD_REL, "V-01", "└── references/                       # 설계 근거 문헌 (KDD 논문·특허)"),
    (MD_REL, "V-02", '- 평가 프레임워크: [fixture-64e781ba.md]'
                     '(../../../publication/paper/fixture-64e781ba.md)'),
    (MD_REL, "V-02", '오프라인 실행 경로는 `scripts/publication/paper/ongoing/fixture-8775d976/'
                     'first-manuscript/fixture-1abac649.py` 에 이미 구현되어 있다.'),
    (MD_REL, "V-03", "판정의 첫 분기는 특허 P7 L332 가 정한다"),
    (MD_REL, "V-03", "실질 모델 = 특허 P7 (E⊥D 2계층 분리)"),
    (MD_REL, "V-04", '- 방법론 SoT: `docs/publication/paper/ongoing/fixture-a139d7a5/` 가 정한다'),
    # V-05 — 경로 없는 파일 이름과 줄 번호·권위 표현의 조합.
    (MD_REL, "V-05", 'E-corpus 적재는 `fixture-5162d8ac.md` L29 가 정한 6필드를 따른다'),
    (MD_REL, "V-05", '평가 프레임워크의 정본은 `fixture-c232b54f.md` 가 정한다'),
    # JSON 산문 필드는 AUTHORITY 표현이 없어도 V-01의 VENUE 조건을 적용한다.
    (JSON_REL, "V-01", "  \"scope\": \"KDD Task 1(Provenance Linking, easy subset)"
                       " + P7 앵커 관리객체 불변식 유도\","),
    # Python 주석에도 V-02·V-03을 적용한다.
    (PY_REL, "V-02", '# 케이스 정의 = docs/publication/paper/ongoing/fixture-a139d7a5/'
                     'first-manuscript/fixture-3f520b95.md'),
    (PY_REL, "V-03", "# 앵커 state 5-enum 은 특허 P7 L288 이 정한 전이를 따른다"),
    # docstring 밖 Changelog 표기가 후속 Python 주석을 제외하지 않는지 확인한다.
    (PY_REL, "V-03", DQ3 + "머리말." + DQ3 + "\n## Changelog\n- 최초.\n"
                     "# 앵커 state 5-enum 은 특허 P7 L288 이 정한 전이를 따른다"),
    # JSON 산문·영어 주석·이전 경로·특허 파일 이름의 회귀 입력.
    # JSON note의 P7·L288 조합을 V-03으로 검출한다.
    (JSON_REL, "V-03", '      "note": "앵커 state 는 official 이 아니다(P7 L288)."'),
    # 영어 주석의 P7·L284 조합도 V-03으로 검출한다.
    (PY_REL, "V-03", '# is a data-level (ABox) anchor managed object". Patent P7 L284'
                     ' asserts schema independence.'),
    # 경로의 존재 여부와 관계없이 publication 파일 참조를 V-02로 검출한다.
    (PY_REL, "V-02", '# draft-CR form is the one docs/publication/paper/fixture-a139d7a5/'
                     'fixture-eaf51756.md Example 2 cites verbatim'),
    # PATENT_WORD는 특허·L### 표기 없이도 invention_disclosure를 인식한다.
    (PY_REL, "V-03", '#      + P7 invention_disclosure_fixture-cc031733.md op2(CCR/TDS/SCI/SI)·op3(상태'
                     " 전이) — E-4 S0 원료 측정."),
    # prose_record에서도 P7·L332 조합은 V-03 검사 대상이다.
    (LOGS_MD_REL, "V-03", "판정의 첫 분기는 P7 L332 가 정한다"),
    # 기록 산문에도 AUTHORITY와 발표 내부 경로의 V-04 조건을 적용한다.
    (LOGS_MD_REL, "V-04", '- 방법론 SoT: `docs/publication/paper/ongoing/fixture-a139d7a5/`'
                          " 가 정한다"),
    # 맨 학회 토큰도 기록물에서 면제되지 않는다.
    (LOGS_MD_REL, "V-01", "- **과업 정의**: KDD Task 1 (출처 링킹) 을 이 단계가 구현한다"),
]
SELFTEST_GREEN = [
    (MD_REL, 'The "realm" WWW-Authenticate header field parameter is received.'),
    (MD_REL, "WWW-authenticate: Digest realm=example"),
    (MD_REL, "www-Authenticate: Digest realm=example"),
    (MD_REL, "WwW-AuThEnTiCaTe: Digest realm=example"),
    (MD_REL, " \tWWW-Authenticate \t: Digest realm=example"),
    (JSON_REL, '{"header": "WWW-AUTHENTICATE", "value": "Digest realm=example"}'),
    (MD_REL, "논문·특허 작성 전 이 검수를 반드시 돌린다."),
    (MD_REL, "본 한계는 논문·특허 발표 시 방법론 한계 절에 명시한다."),
    (MD_REL, "졸업 선언 = 논문·특허·운영에 사용 가능한 상태."),
    (MD_REL, "측정 프로토콜 = gold 11,360쌍 · 부트스트랩 B=2000. 산출물 출처(영수증) = "
             '`logs/publication/paper/ongoing/fixture-a139d7a5/fixture-0f50505c/fixture-36519a25.json`.'),
    (MD_REL, "| [`publication/paper/`](publication/paper/) | 107M | 동결 구역 — 새 라운드 금지 |"),
    (MD_REL, "- 요구사항 `P7-V11` 은 status 어휘 커버리지를 검사한다."),
    (MD_REL, "| K3 | Resolution 수 | 329 |"),
    (MD_REL, "with K1=2 for 40 < Max(TDRX,TSSB) ≤ 80 ms; K3=K1 if 1<K1≤2, else K3=1"),
    (MD_REL, "- **Task 3**: Resolution KG 적재 (Phase-10 파이프라인)"),
    (MD_REL, "| P7 | status 어휘 커버리지 | 미매핑 0 |"),
    (MD_REL, "동결 구역 = `docs/publication/paper/**` · `scripts/publication/paper/**`."),
    (MD_REL, "세 트리의 최상위는 `tsg/` · `capability/` · `common/` · `publication/` 넷으로 같고, "
             "동형 성립의 정본은 `ls -1 docs` 를 나란히 놓는 것이다."),
    # 서로 다른 문장의 AUTHORITY와 발표 경로를 V-04 조건으로 결합하지 않는다.
    (MD_REL, "이 지표의 정본은 design-spec §5 다. 동결 구역은 "
             'docs/publication/paper/ongoing/fixture-a139d7a5/ 다.'),
    # V-05 는 흔한 이름을 공-출현 없이 잡지 않는다(검사 제외 범위 ⑥).
    (MD_REL, '진행 기록은 fixture-754b6dc3.md 에 남긴다.'),
    # A5 — 검사기 자신
    (SELF_REL, "- **과업 정의**: KDD Task 1 (출처 링킹) 을 이 단계가 구현한다"),
    # A6 — 면제 선언 컬렉션은 경로를 제외하려고 적는다
    (PY_REL, 'PATH_ALLOW = (\n    "docs/publication/paper/ongoing/fixture-a139d7a5/'
             'first-manuscript/fixture-0fd66c71.md",\n)'),
    # B1 — 영어 provenance 도 같은 자기선언이다
    (PY_REL, '# provenance: logs/publication/paper/ongoing/fixture-a139d7a5/'
             'audit-records/fixture-6612a63e.md'),
    # 실재 사업자 이름은 학회 이름이 아니다 — 토큰 금지가 아니라 낱말 경계로 가른다
    (PY_REL, "    \"KDDI\": \"KDDI\",   # 3GPP 회원 사업자"),
    # 3GPP 기술 약어는 낱말 경계로 갈리지 않는다 — 그래서 `ACL` 을 VENUE 에서 뺐다.
    (JSON_REL, "  \"body\": \"The UE applies the Access Control List (ACL)"
               " as specified in TS 22.011.\","),
    # 소문자 트랙 디렉토리 이름은 VENUE와 일치하지 않는다.
    (MD_REL, '- 증가분 9건은 전부 `synthetic-track` 논문 트랙 유래. 수입 트리 유래는 0건.'),
    # logs/**/*.md 기록 산문의 발표 파일 참조는 V-02에서 제외한다.
    (LOGS_TSG_MD_REL, '논문 위치는 `docs/publication/paper/fixture-a139d7a5/fixture-60e5f258/fixture-4697ef32/'
                      "09_appendix_details.tex` 기준."),
    # 보존 사유 표의 발표 파일 참조도 prose_record 조건을 적용한다.
    (LOGS_MD_REL, '| `fixture-b3c76dff.json` | `docs/publication/paper/ongoing/'
                  'synthetic-track/first-manuscript/fixture-fb3f4093.md`'
                  " (산문 인용 — 읽는 기계는 없다) | **되만들 수 없는 측정**이다 |"),
    # 제외 판정 표 — 경로가 판정의 **대상**이다.
    (LOGS_MD_REL, '| `scripts/paper/linker_eval`, `docs/publication/paper/fixture-a139d7a5`'
                  " | 13 | **제외** — paper 트랙 작업 중. 목록만 보고 |"),
    # logs/**/*.md의 특허 이름과 P# 조합은 L###가 없으면 V-03에서 제외한다.
    (LOGS_MD_REL, '| patent-pptx/fixture-9b7fc791.py | 1430 | OK+NOTE | 특허 심의 PPTX 빌더'
                  "(P3/P5/P6/P7/P8). 폰트 fit 휴리스틱 정합 확인 |"),
    # 하이픈·한글이 붙은 `L###` 은 줄 앵커가 아니다 — 낱말 경계가 그것을 가른다.
    (LOGS_MD_REL, '- fixture-bbc4d24a.py (620L): OK — 5WG×P6/7/8/9 LLM-judge 평가기. '
                  "NOTE②: L256-258 rerank 분기에서 sys.path insert 후 import(L42 덕에 동작)."),
]


def _png_payload_selftest_cases():
    """Small synthetic containers exercise byte/type boundaries without image copies."""
    def chunk(kind, body):
        return (len(body).to_bytes(4, "big") + kind + body
                + zlib.crc32(kind + body).to_bytes(4, "big"))
    signature = b"\x89PNG\r\n\x1a\n"
    header = chunk(b"IHDR", b"\x00\x00\x00\x01" * 2 + b"\x08\x00\x00\x00\x00")
    # Alignment makes these incidental token spellings occur in the encoding.
    ancillary = chunk(b"raNd", b"X" + base64.b64decode("+P79++L98+AA"))
    data = chunk(b"IDAT", zlib.compress(b"\x00\x00"))
    finish = chunk(b"IEND", b"")
    raw = signature + header + ancillary + data + finish
    def receipt(payload):
        return {"original_path": "logs/observations/example.png", "byte_len": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "raw_base64": base64.b64encode(payload).decode("ascii"),
                "duplicate_removed_after_seal": True}
    row = receipt(raw)
    yield True, row
    yield True, dict(row, duplicate_removed_after_seal=False)
    for update in ({"sha256": "0" * 64}, {"byte_len": len(raw) - 1},
                   {"byte_len": len(raw) + 1}, {"byte_len": True}, {"byte_len": -1},
                   {"raw_base64": row["raw_base64"] + "="},
                   {"raw_base64": "\n" + row["raw_base64"]}, {"raw_base64": "?"},
                   {"raw_base64": 1}, {"sha256": 1}, {"original_path": 1},
                   {"original_path": ""}, {"duplicate_removed_after_seal": 1},
                   {"unknown": "untyped"}, {"command": "run"}):
        yield False, dict(row, **update)
    if row["raw_base64"].endswith("="):
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        position = len(row["raw_base64"].rstrip("=")) - 1
        encoded = row["raw_base64"]
        noncanonical = encoded[:position] + alphabet[alphabet.index(encoded[position]) + 1] + encoded[position + 1:]
        yield False, dict(row, raw_base64=noncanonical)
    for key in row:
        yield False, {k: value for k, value in row.items() if k != key}
    for payload in (b"P7 L332 defines the method", b"not PNG " + raw[8:],
                    raw[:-1], raw + b"P7 L332", signature + ancillary + data + finish,
                    signature + header + ancillary + finish,
                    signature + header + ancillary + data,
                    signature + header + header + ancillary + data + finish,
                    signature + header + ancillary + data + chunk(b"ABCD", b"") + finish,
                    signature + header + ancillary + data + ancillary + data + finish,
                    raw[:-5] + bytes([raw[-5] ^ 1]) + raw[-4:],
                    signature + header + ancillary + data + chunk(b"IEND", b"x")):
        yield False, receipt(payload)


def _record_role_selftests():
    """실제 visitor에 합성 JSON·임시 원문·대체 Git 응답을 넣어 인용 경계를 검사한다.

    일부 사례는 TemporaryDirectory에 파일·심볼릭 링크를 만들고 종료 시 정리한다.
    """
    from unittest.mock import patch
    results = []
    def check(label, condition):
        results.append((label, bool(condition)))
    def case(label, want, value, captured=False):
        rules = {row[1] for row in scan_lines(JSON_REL, json.dumps(value, ensure_ascii=False, indent=2).splitlines(),
                                             captured_review=captured)}
        check(label, want in rules if want else not rules)
    path = "docs/publication/paper/example/protocol.md"
    stamp = "2026-01-01T00:00:00+00:00"
    pin = {"bytes": 2, "lines": 1, "sha256": hashlib.sha256(b"x\n").hexdigest()}
    dated = {"kind": "read_only_static_source_review", "recorded_at_utc": stamp,
             "source": dict(pin, path="scripts/review.py")}
    # Integer chunk counts coexist with recorded observations. Actual chunk
    # collections and malformed/noninteger values keep their original scan.
    for spelling in ('"chunks"', '"ch\\u0075nks"'):
        for number in ("0", "22"):
            check("integer chunk count " + spelling + number,
                  not _json_has_chunks_key("{" + spelling + ": " + number + "}"))
        for value in ("[]", "{}", '"22"', "true", "false", "null", "-1", "1.0", "1e2", "01", "1x", "1:"):
            check("chunk fallback " + spelling + value,
                  _json_has_chunks_key("{" + spelling + ": " + value + "}"))
    observed_pin = {"path": path, "bytes": 2, "sha256": pin["sha256"]}
    removal = {"checked_utc": stamp, "removed_obsolete_tools": [observed_pin]}
    validated = {"status": "implemented_and_validated", "updated_utc": stamp,
                 "files_at_owned_validation": [observed_pin]}
    repairs = {"updated_utc": stamp, "documentation_repairs": {"paths": [observed_pin],
               "broken_refs_actual_exit": 0, "broken_refs_stale": 0, "diff_check_actual_exit": 0}}
    for label, observation in (("removed", removal), ("validated", validated), ("repaired", repairs)):
        case("completed artifact " + label, None, observation)
        case("completed artifact numeric chunks " + label, None, dict(observation, chunks=22))
        case("completed artifact collection chunks " + label, "V-02", dict(observation, chunks=[]))
        case("completed artifact current sibling " + label, "V-02", dict(observation, command=path))
        for wrapper in ("unknown", "unknown_review", "runtime", "currentCommand", "authority", "config", "next_stage"):
            wrapped = {wrapper: observation}
            check("new artifact role refuses wrapper " + label + wrapper,
                  (id(observed_pin), "path") not in _record_quotation_fields(wrapped))
            # Other established metadata grammars can independently classify
            # dated validation pins. The new completed-event role adds none.
            if wrapper != "unknown_review" and not (label == "validated" and wrapper == "unknown"):
                case("completed artifact wrapper " + label + wrapper, "V-02", wrapped)
    for update in ({"bytes": True}, {"bytes": -1}, {"sha256": "bad"}, {"command": path}):
        case("malformed artifact pin " + str(update), "V-02",
             dict(removal, removed_obsolete_tools=[dict(observed_pin, **update)]))
    for when in ("invalid", "2026-01-01"):
        case("undated artifact removal " + when, "V-02", dict(removal, checked_utc=when))
    check("unfinished artifact gains no completed role",
          (id(observed_pin), "path") not in _record_quotation_fields(dict(validated, status="pending")))
    case("unknown artifact column", "V-02", {"checked_utc": stamp, "unknown_paths": [observed_pin]})
    case("unverified repair observation", "V-02", dict(repairs, documentation_repairs=dict(
         repairs["documentation_repairs"], diff_check_actual_exit=1)))
    tail = "Recorded diagnostic: " + path
    stream = {"bytes": len(tail.encode()), "sha256": hashlib.sha256(tail.encode()).hexdigest()}
    empty = {"bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()}
    checker_pin = dict(observed_pin, path="scripts/check.py")
    registry_pin = dict(observed_pin, path="scripts/registry.py")
    console = {"event": "check_completed", "index": 1, "name": "check", "timeout_seconds": 30,
               "argv": ["python3", "scripts/check.py"], "started_utc": stamp, "completed_utc": stamp,
               "exit_code": 1, "timed_out": False, "seconds": 0.0, "stdout": stream, "stderr": empty,
               "combined_stdout_then_stderr": stream, "checker_before": checker_pin, "checker_after": checker_pin,
               "checker_unchanged": True, "registry_before": registry_pin, "registry_after": registry_pin,
               "registry_unchanged": True, "summary_tail": tail}
    case("completed failed console quote", None, console)
    case("completed indexed recovery console quote", None, dict(console, event="recovery_completed"))
    case("completed console numeric chunks", None, {"chunks": 22, "records": [console]})
    recovery = {key: value for key, value in console.items() if key not in {"index", "timeout_seconds"}}
    recovery.update(event="recovery_completed", generation="post_fix")
    case("completed recovery console quote", None, recovery)
    remeasurement = dict(recovery, index=1, metadata_capture_note="A separately captured later execution.")
    case("completed remeasurement console quote", None, remeasurement)
    case("remeasurement note remains live", "V-02", dict(remeasurement, metadata_capture_note="Run " + path))
    case("console current command sibling", "V-02", {"records": [console], "command": path})
    case("console extra command argv", "V-02", dict(console, argv=console["argv"] + [path]))
    for wrapper in ("unknown", "unknown_review", "runtime", "currentCommand", "authority", "config", "next_stage"):
        case("console wrapper " + wrapper, "V-02", {wrapper: console})
    for key, value in (("event", "check_started"), ("name", "Run " + path), ("index", True),
                       ("timeout_seconds", 0), ("exit_code", True), ("timed_out", 1),
                       ("seconds", -1), ("seconds", float("inf")), ("started_utc", "2026-01-01"),
                       ("completed_utc", "2025-01-01T00:00:00+00:00"), ("argv", ["python3", "scripts/other.py"]),
                       ("checker_unchanged", False), ("registry_unchanged", False), ("unknown", path)):
        case("incomplete console " + key + str(value), "V-02", dict(console, **{key: value}))
    for key in ("stdout", "stderr", "combined_stdout_then_stderr"):
        for update in ({"bytes": True}, {"sha256": "bad"}, {"extra": "unknown"}):
            case("malformed console stream " + key + str(update), "V-02",
                 dict(console, **{key: dict(console[key], **update)}))
    case("console inconsistent stream totals", "V-02", dict(console,
         combined_stdout_then_stderr=dict(stream, bytes=stream["bytes"] + 1)))
    case("console inconsistent empty stream", "V-02", dict(console, stderr=dict(empty, sha256="0" * 64)))
    case("console tail longer than stream", "V-02", dict(console, summary_tail=tail * 2))
    case("console malformed UTF8 tail", "V-02", dict(console, summary_tail=tail + "\ud800"))
    for wrapper in ("unknown_cleanup", "invented_repairs", "new_refactor", "unknown_resolution", "unknown_recheck", "currentCleanup"):
        wrapped = {wrapper: removal}
        case("unknown event wrapper " + wrapper, "V-02", wrapped)
        check("unknown event adds no artifact role " + wrapper,
              (id(observed_pin), "path") not in _record_quotation_fields(wrapped))
    for key in ("checker_after", "registry_after"):
        case("console source changed flag mismatch " + key, "V-02", dict(console,
             **{key: dict(console[key], sha256="0" * 64)}))
    viewed, _ = _json_source_views(json.dumps({"records": [console], "command": path}).splitlines())
    check("console command field survives", path in "\n".join(viewed))
    # A prose source-coordinate map quotes only source paths. Its neighbouring
    # interpretation, current command and unsupported coordinates remain live.
    import tempfile
    with tempfile.TemporaryDirectory() as private:
        private_root = Path(private)
        review = "scripts/review.py"
        producer = "scripts/publication/paper/example/producer.py"
        source_raw = b"def project():\n    return []\n"
        for relative in (review, producer):
            source = private_root / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(source_raw)
        description = review + ":1-2 describes the inspected consumer. The exporter emits actual edges at " + producer + ":1-2."
        observation = dict(dated, consumerContract={"nodeProperties": description})
        digest = hashlib.sha256(source_raw).hexdigest()
        with patch(__name__ + ".PROJECT_ROOT", private_root):
            case("located consumer prose", None, observation)
            case("located consumer with source digest", None,
                 dict(observation, inputSha256={producer: digest}))
            for label, detail in (
                    ("zero line", description.replace(producer + ":1-2", producer + ":0-2")),
                    ("reversed lines", description.replace(producer + ":1-2", producer + ":2-1")),
                    ("past source lines", description.replace(producer + ":1-2", producer + ":1-3")),
                    ("unlocated extra use", description + " Another reference is " + producer + "."),
                    ("same-field instruction", description + " Run python3 " + producer + " now."),
                    ("same-sentence instruction", description[:-1] + " and execute " + producer + "."),
                    ("shell instruction", description + "; python3 " + producer + ":1-2"),
                    ("same-field authority", description + " This defines our current method at " + producer + ":1-2."),
                    ("non-ASCII instruction", description + " 현재 " + producer + "를 실행하라.")):
                case("consumer " + label, "V-02", dict(dated, consumerContract={"nodeProperties": detail}))
            for wrapper in ("unknown", "runtime", "currentCommand", "authority"):
                case("consumer wrapper " + wrapper, "V-02", dict(dated, **{wrapper: observation}))
                case("captured consumer wrapper " + wrapper, "V-02", dict(dated, **{wrapper: observation}), True)
            case("consumer command sibling", "V-02", dict(observation, command=producer))
            case("consumer current field", "V-02", dict(dated, consumerContract={"currentCommand": description}))
            case("consumer unknown slot", "V-02", dict(dated, arbitrary={"nodeProperties": description}))
            case("consumer invalid digest", "V-02", dict(observation, inputSha256={producer: "0" * 64}))
            case("consumer invalid fingerprint", "V-02", dict(observation,
                 source_sha256={producer: {"bytes": len(source_raw) + 1, "sha256": digest}}))
            viewed, _ = _json_source_views(json.dumps(observation).splitlines())
            check("consumer prose stays visible", "The exporter emits actual edges" in "\n".join(viewed))
            case("consumer venue prose stays visible", "V-01", dict(dated,
                 consumerContract={"nodeProperties": description + " WWW observation."}))
            (private_root / producer).write_bytes(source_raw + b"# changed\n")
            case("consumer changed pinned source", "V-02", dict(observation, inputSha256={producer: digest}))
            (private_root / producer).unlink()
            case("consumer missing source", "V-02", observation)
            (private_root / producer).symlink_to(private_root / review)
            case("consumer symlink source", "V-02", observation)
    old_source, new_source = "scripts/old.py", "scripts/publication/paper/example/new.py"
    comparison = dict.fromkeys((
        "schema_version", "collection_started_at_utc", "collection_finished_at_utc", "purpose", "source_location_record",
        "captured_comparison_HEAD", "collection_start_HEAD", "collection_end_HEAD", "index_start_disk_sha256",
        "index_end_disk_sha256", "support_agent_Git_mutations", "index_interpretation", "file_count", "summary", "files",
        "method", "limits", "scope_extended_at_utc", "scope_extended_helpers", "source_comparison_scope",
        "prior_redacted_full_diff", "extension_end_HEAD", "independent_after_static_validation"))
    row = dict.fromkeys(("current_path", "original_HEAD_path", "prior_source_reference", "prior_source_kind",
        "original_HEAD_entry", "original_path_index_entries", "current_path_index_entries", "status_observation",
        "original", "current", "same_bytes", "same_ast", "AST_diff_locations", "function_comparison_counts",
        "function_hash_comparisons", "query_expression_comparison_counts", "query_expression_hash_comparisons",
        "current_bytes_unchanged_during_collection"))
    row.update(current_path=new_source, original_HEAD_path=old_source,
               original={"bytes": 2, "line_count": 1, "sha256": pin["sha256"]})
    comparison.update(schema_version=1, file_count=1, files=[row], support_agent_Git_mutations=0,
        collection_started_at_utc=stamp, collection_finished_at_utc=stamp, scope_extended_at_utc=stamp,
        captured_comparison_HEAD="a" * 40, collection_start_HEAD="a" * 40, collection_end_HEAD="a" * 40,
        extension_end_HEAD="a" * 40,
        independent_after_static_validation={"path": "logs/absent-review.json", "sha256": "b" * 64,
                                             "fixed_after_commit": "c" * 40})
    from types import SimpleNamespace
    with (patch(__name__ + ".subprocess.run", return_value=SimpleNamespace(returncode=0)),
          patch(__name__ + "._git_commit_changes", return_value={old_source: "D", new_source: "A"}),
          patch(__name__ + "._git_commit_metadata", return_value=(2, 1, pin["sha256"]))):
        check("immutable relocation selection", _relocation_commit_selection(comparison, "d" * 40) == [old_source, new_source])
        for change in ({"file_count": True}, {"file_count": 2}, {"runtime": new_source},
                       {"collection_end_HEAD": "e" * 40}, {"scope_extended_at_utc": "tomorrow"},
                       {"files": [dict(row, command=new_source)]},
                       {"files": [dict(row, original=dict(row["original"], bytes=3))]},
                       {"files": [dict(row, original=dict(row["original"], line_count=True))]},
                       {"independent_after_static_validation": dict(comparison["independent_after_static_validation"], command=new_source)}):
            check("invalid immutable relocation selection", _relocation_commit_selection(dict(comparison, **change), "d" * 40) is None)
        with patch(__name__ + "._git_commit_changes", return_value={old_source: "D", new_source: "A", "scripts/extra.py": "A"}):
            check("Git selection cannot omit changed paths", _relocation_commit_selection(comparison, "d" * 40) is None)
        with patch(__name__ + "._git_commit_changes", return_value=None):
            check("unproved relocation parent", _relocation_commit_selection(comparison, "d" * 40) is None)
        with patch(__name__ + ".subprocess.run", return_value=SimpleNamespace(returncode=1)):
            check("relocation after capture", _relocation_commit_selection(comparison, "d" * 40) is None)
    import io
    import zipfile
    import xml.etree.ElementTree as ET
    sheet_name = "xl/worksheets/sheet2.xml"
    def workbook(xml, duplicate=False):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(sheet_name, xml)
            if duplicate:
                # A second member makes the locator ambiguous.
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    archive.writestr(sheet_name, xml)
        return buffer.getvalue()
    xml = b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><conditionalFormatting><formula>IF(L16=0,P16,0)</formula></conditionalFormatting></worksheet>'
    source = (PROJECT_ROOT / "data/observed.xlsx").resolve()
    original_read = Path.read_bytes
    def sheet_case(label, want, sheet_xml=xml, change=None, extra=None, duplicate=False):
        raw = workbook(sheet_xml, duplicate)
        block = {"locator": sheet_name, "text": "\n".join(ET.fromstring(sheet_xml).itertext())}
        document = {"path": "data/observed.xlsx", "sha256": hashlib.sha256(raw).hexdigest(),
                    "format": ".xlsx", "openingBlocks": [block],
                    "identityQualification": {"status": "pending_identity_qualification"}}
        if change:
            change(document, block)
        value = {"records": [{"ownDocuments": [document]}]}
        if extra:
            value = extra(value)
        with patch.object(Path, "read_bytes", lambda p: raw if p == source else original_read(p)):
            case(label, want, value)
    sheet_case("actual worksheet formula references", None)
    sheet_case("worksheet digest drift", "V-03", change=lambda d, b: d.update(sha256="0" * 64))
    sheet_case("worksheet text drift", "V-03", change=lambda d, b: b.update(text=b["text"] + " P7 L332"))
    sheet_case("worksheet locator drift", "V-03", change=lambda d, b: b.update(locator="xl/worksheets/sheet3.xml"))
    sheet_case("ambiguous worksheet member", "V-03", duplicate=True)
    sheet_case("untyped worksheet block", "V-03", change=lambda d, b: b.update(command=path))
    sheet_case("worksheet authority sibling", "V-02", change=lambda d, b: d.update(currentCommand=path))
    sheet_case("worksheet under active role", "V-03", extra=lambda v: {"current_runtime": v})
    sheet_case("patent prose outside worksheet formula", "V-03", sheet_xml=xml.replace(b'</worksheet>', b'<v>Patent P7 L332</v></worksheet>'))
    sheet_case("quoted formula string is prose", "V-03", sheet_xml=xml.replace(b'IF(L16=0,P16,0)', b'&quot;Patent P7 L332&quot;'))
    value = dict(dated, observations={"old_path": path})
    raw = json.dumps(value).encode()
    capture_pin = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    with patch(__name__ + "._captured_review_pins", return_value={"logs/source.json": [capture_pin]}):
        check("actual capture bytes", _captured_review("logs/source.json", raw, value))
        check("capture byte drift", not _captured_review("logs/source.json", raw + b" ", value))
        check("unbound sibling", not _captured_review("logs/other.json", raw, value))
        check("wrong capture digest", not _captured_review("logs/source.json", raw.replace(b"old_path", b"new_path"), value))
    case("captured quotation", None, value, True)
    for field in ("command", "currentCommand", "active_input", "method", "protocol", "authority", "runtime", "build",
                  "CURRENTCOMMAND", "currentcommand", "workingDir", "working_dir", "ACTIVEArgv", "arguments",
                  "parameters", "shell", "script"):
        case("live " + field, "V-02", dict(value, **{field: path}), True)
        case("nested live " + field, "V-02", dict(dated, observations={field: path}), True)
    selected = dict(dated, selected_paths=[path])
    case("captured selected subject identities", None, selected, True)
    case("uncaptured selected names insufficient", "V-02", selected)
    case("captured selected future command", "V-02", dict(selected, currentcommand=path), True)
    case("captured selected mixed value", "V-02", dict(dated, selected_paths=[path, {"command": path}]), True)
    hit = {"path": "./scripts/review.py", "line": 3, "reference_text": "Run python3 " + path}
    case("captured located source quotation", None, dict(dated, consumer_search={"entries": [hit]}), True)
    for change in ({"line": True}, {"unknown": path}, {"command": path}):
        case("changed located source shape", "V-02", dict(dated, consumer_search={"entries": [dict(hit, **change)]}), True)
    case("located quotation in active wrapper", "V-02", dict(dated, runtime={"consumer_search": {"entries": [hit]}}), True)
    for text in ("This defines our current build methodology: ", "현재 프로토콜 정의의 정본: ",
                 "The authority for the current protocol is ", "이 문서는 현재 빌드 규칙을 정한다: ",
                 "현재 명령을 이 경로에서 가져온다: ", "현재 과업은 이 문서가 규정한다: "):
        case("current claim " + text, "V-02", dict(value, note=text + path), True)
    case("current venue definition", "V-01", dict(value, note="WWW defines the current task."), True)
    for text in ("For the next run, execute python3 " + path, "Run python3 " + path + " now.",
                 "현재 python3 " + path + "를 실행하라.", "Use " + path + " as the current command.",
                 "Use " + path + " as the execution entrypoint."):
        case("untyped capture command prose", "V-02", dict(value, note=text), True)
    # Source identity leaves do not relax an invalid outer immutable review.
    review = dict(dated, kind="Independent read-only source review", fixed_commit="b" * 40,
                  parent_commit="a" * 40, sources=[dict(pin, path=path)],
                  unrecognized_wrapper={"observed_copy": dict(pin, path=path)})
    with (patch(__name__ + "._git_commit_changes", return_value={path: "A"}),
          patch(__name__ + "._git_commit_metadata", return_value=(2, 1, pin["sha256"]))):
        case("immutable review subject columns", None, review)
        case("immutable review live sibling", "V-02", dict(review, command=path))
        case("immutable review live wrapper", "V-02", dict(review, runtime={"observed_copy": dict(pin, path=path)}))
    with (patch(__name__ + "._git_commit_changes", return_value=None),
          patch(__name__ + "._git_commit_metadata", return_value=(2, 1, pin["sha256"]))):
        case("invalid outer commit relation", "V-02", review)
    with (patch(__name__ + "._git_commit_changes", return_value={path: "A"}),
          patch(__name__ + "._git_commit_metadata", return_value=(2, 1, "0" * 64))):
        case("mismatched immutable source", "V-02", review)
    source_path = "logs/observed-source.json"
    original_record = {"selected_paths": [path], "command": path, "status": 1, "hash_map": {path: "b" * 64}}
    original_raw = json.dumps(original_record).encode()
    projection = {key: child for key, child in original_record.items() if key != "hash_map"}
    source_description = {"metadata": {"bytes": len(original_raw), "sha256": hashlib.sha256(original_raw).hexdigest()},
                          "keys": list(original_record), "large_map_metadata": {"hash_map": {"count": 1}}}
    quoted_record = dict(dated, saved_observations={source_path: source_description},
                         full_non_map_records={source_path: projection})
    with patch.object(Path, "read_bytes", return_value=original_raw):
        case("present exact nonmap source", None, quoted_record)
        for altered in (dict(projection, command="other.py"), dict(projection, status=True),
                        {key: child for key, child in projection.items() if key != "status"}):
            case("changed typed nonmap projection", "V-02", dict(quoted_record, full_non_map_records={source_path: altered}))
        drifted = dict(source_description, metadata=dict(source_description["metadata"], sha256="0" * 64))
        case("present source digest drift", "V-02", dict(quoted_record, saved_observations={source_path: drifted}))
    with patch.object(Path, "read_bytes", side_effect=FileNotFoundError):
        case("absent source quotation schema", None, quoted_record)
        case("absent source current sibling", "V-02", dict(quoted_record, currentCommand=path))
        for wrapper in ("runtime", "command", "method", "active_input"):
            case("active projection wrapper " + wrapper, "V-02", dict(dated, **{wrapper: quoted_record}))
        for update in ({"keys": []}, {"keys": list(original_record) + ["unquoted_scalar"]},
                       {"large_map_metadata": {"hash_map": {"count": True}}},
                       {"metadata": dict(source_description["metadata"], bytes=True)}):
            case("incomplete absent source description", "V-02", dict(quoted_record,
                 saved_observations={source_path: dict(source_description, **update)}))
    inventory = [{"id": "r1", "reason": "KDD draft copy recorded in the inventory", "owner": "review",
                  "title": "KDD 수정본", "tier": "C", "count": 1, "bytes": 2,
                  "path_examples": [path], "exact_paths": "one recorded filename"}]
    case("typed retention inventory", None, inventory)
    for update in ({"count": True}, {"bytes": True}, {"path_examples": [path, {"command": path}]},
                   {"command": path}, {"unknown": path}):
        case("malformed retention " + str(next(iter(update))), "V-02", [dict(inventory[0], **update)])
    for field in ("conditions", "current_live_consumers"):
        case("retention live " + field, "V-02", [dict(inventory[0], **{field: [path]})])
    modern = dict(inventory[0], conditions=[], evidence=["sources.zip!source.json"])
    modern.pop("exact_paths"); modern.pop("owner")
    case("typed inventory without optional owner/location note", None, [modern])
    case("modern inventory live condition", "V-02", [dict(modern, conditions=[path])])
    case("modern inventory arbitrary property", "V-02", [dict(modern, currentcommand=path)])
    compared = dict(pin, path=path, exists=True, actual_bytes=pin["bytes"], actual_sha256=pin["sha256"], matches=True)
    compared.pop("lines")
    case("closed actual byte comparison array", None, [compared])
    for update in ({"actual_bytes": True}, {"actual_bytes": 3}, {"actual_sha256": "0" * 64}, {"matches": False},
                   {"exists": False}, {"currentcommand": path}):
        case("changed actual byte comparison", "V-02", [dict(compared, **update)])
    preflight = {"started_utc": stamp, "selected_files": 1, "eligible_files": 1, "eligible_bytes": 2, "held": [],
                 "before_entries": 1, "before_logical_bytes": 2, "before_allocated_bytes": 4096,
                 "critical_files": [dict(path=path, bytes=2, sha256=pin["sha256"])],
                 "candidate_manifest_sha256": "a" * 64, "review": {}, "preflight_seconds": 0.2}
    case("closed preflight observed input", None, preflight)
    case("preflight conditions stay live", "V-02", dict(preflight, review={"conditions": [path]}))
    case("preflight current command stays live", "V-02", dict(preflight, currentcommand=path))
    for update in ({"selected_files": True}, {"candidate_manifest_sha256": "bad"}, {"started_utc": "future"}):
        case("partial preflight role", "V-02", dict(preflight, **update))
    recommendation = {"id": "sample", "tiers": ["A"], "files": 1, "bytes": 2, "origin": "WWW",
                      "kind": ["exact_copy"], "reason": "Recorded duplicate assessment.",
                      "condition": "Retain the separate primary bytes.", "example_paths": [path]}
    case("closed recommendation subjects", None, [recommendation])
    for update in ({"files": True}, {"bytes": True}, {"tiers": ["A", "A"]}, {"kind": ["unknown"]},
                   {"example_paths": [path, {"command": path}]}, {"unknown": path}, {"currentCommand": path}):
        case("malformed recommendation " + next(iter(update)), "V-02", [dict(recommendation, **update)])
    for field in ("condition", "reason"):
        case("recommendation live " + field, "V-02", [dict(recommendation, **{field: "Use " + path + " as the current command."})])
    keeper = "Keep " + path + "; coordinate with the WWW audit so it is not simultaneously a candidate."
    case("recommendation named collision keeper", None, [dict(recommendation, condition=keeper)])
    for text in (keeper + " Run python3 " + path, "Use as the current method: " + keeper,
                 "Run python3 " + path + ". " + keeper,
                 keeper.replace("coordinate with", "execute")):
        case("keeper extra active use", "V-02", [dict(recommendation, condition=text)])
    duplicate_note = ("The D&B review download has the same 2 bytes and SHA as the retained current WWW prior-art paper. "
                      "A second identical PDF adds no source content.")
    case("recommendation byte-copy origin quotation", None, [dict(recommendation, reason=duplicate_note)])
    case("recommendation extra current authority", "V-01", [dict(recommendation, reason=duplicate_note + " WWW defines our current method.")])
    summary = {"status": "COMPLETE_NEW_LIST_ONLY_NO_NEW_CANDIDATE_DELETION", "utc": stamp,
               "recommended_files": 1, "recommended_bytes": 2, "recommended_allocated_bytes": 4096,
               "tiers": {"A": {"files": 1, "bytes": 2}, "B": {"files": 0, "bytes": 0}},
               "origins": {"WWW": {"files": 1, "bytes": 2}},
               "previously_deferred_C_now_recommended": {"files": 0, "bytes": 0},
               "exact_reconstruction_or_copy_files": 1, "role_ended_files": 0, "terminal_keeper_files": 1,
               "selected_intermediate_edges": 0, "dependency_cycles": 0, "terminal_keeper_candidate_conflicts": 0,
               "root_fresh_candidate_sha_verified": 1, "root_fresh_terminal_sha_verified": 1, "new_candidates_deleted": 0,
               "decision_note": "Recorded recommendation counts.", "candidate_manifest_sha256": "b" * 64}
    case("closed recommendation origin counts", None, summary)
    for update in ({"recommended_files": True}, {"recommended_bytes": 3}, {"utc": "future"},
                   {"origins": {"WWW": {"files": 1, "bytes": 2, "command": path}}}, {"currentCommand": path}):
        case("invalid recommendation summary " + next(iter(update)), "V-01", dict(summary, **update))
    case("recommendation note stays live", "V-02", dict(summary, decision_note="Use " + path + " as the current command."))
    checked_preflight = {"utc": stamp, "candidate_manifest_sha256": "a" * 64, "selected_files": 1, "selected_bytes": 2,
                         "held": [], "open_fd_check": {"found": [], "accessible_processes": 1, "inaccessible_or_exited_processes": 0},
                         "critical_files": [compared], "keepers": {path: {"bytes": 2, "sha256": pin["sha256"]}},
                         "archive_members_verified": 1, "deferred_C_files_verified": 0,
                         "frozen_receipts_before": {"receipt.json": "b" * 64}, "before_entries": 1, "before_logical_bytes": 2}
    case("checked preflight identity columns", None, checked_preflight)
    for update in ({"selected_files": True}, {"utc": "future"}, {"candidate_manifest_sha256": "bad"},
                   {"keepers": {path: {"bytes": True, "sha256": pin["sha256"]}}},
                   {"critical_files": [dict(compared, actual_sha256="0" * 64)]}, {"currentCommand": path}):
        case("invalid checked preflight " + next(iter(update)), "V-02", dict(checked_preflight, **update))
    checked_receipt = {"completed_utc": stamp, "status": "COMPLETED_WITH_EXCEPTIONS", "deleted_files": 0,
                       "deleted_logical_bytes": 0, "unlinked_allocated_bytes": 0, "empty_directories_removed": 0,
                       "held": [], "failures": [{"path": path, "reason": "PermissionError"}], "noncandidate_survivor_changes": [],
                       "critical_file_hashes_unchanged": True, "retained_keeper_hashes_unchanged": True,
                       "critical_files": [compared], "deferred_C_files_retained": 0, "candidate_manifest_sha256": "a" * 64,
                       "frozen_receipts_unchanged": True, "frozen_receipts_before": {"receipt.json": "b" * 64},
                       "before_entries": 1, "before_logical_bytes": 2, "after_entries": 1, "after_logical_bytes": 2,
                       "after_allocated_bytes": 4096, "groups": [{"id": "WWW-group", "files": 0, "bytes": 0}], "note": "Recorded partial deletion."}
    case("partial deletion failed coordinates", None, checked_receipt)
    for update in ({"status": "RUNNING"}, {"deleted_files": True}, {"currentCommand": path},
                   {"failures": [{"path": path, "reason": "PermissionError", "command": path}]},
                   {"critical_files": [dict(compared, exists=False)]}):
        case("invalid partial deletion " + next(iter(update)), "V-02", dict(checked_receipt, **update))
    case("failure reason stays live", "V-02", dict(checked_receipt, failures=[{"path": path, "reason": "Run python3 " + path}]))
    for wrapper in ("runtime", "command", "authority"):
        case("checked deletion active wrapper " + wrapper, "V-02", {wrapper: checked_receipt})
    terminal_preflight = {"utc": stamp, "candidate_manifest_sha256": "a" * 64, "files": 1, "bytes": 2,
                          "critical_files": [compared], "terminal_keepers_verified": [{"path": path, "bytes": 2, "sha256": pin["sha256"]}],
                          "intermediate_dependencies": 0, "open_fd_check": checked_preflight["open_fd_check"],
                          "frozen_receipts_before": {"receipt.json": "b" * 64}, "directory_modes_to_temporarily_adjust": {},
                          "verified_evidence_members": 1, "before_entries": 1, "before_logical_bytes": 2}
    case("terminal preflight observed pins", None, terminal_preflight)
    for update in ({"files": True}, {"utc": "future"}, {"candidate_manifest_sha256": "bad"},
                   {"terminal_keepers_verified": [{"path": path, "bytes": 2, "sha256": pin["sha256"], "command": path}]},
                   {"currentCommand": path}, {"unknown": path}):
        case("invalid terminal preflight " + next(iter(update)), "V-02", dict(terminal_preflight, **update))
    terminal_receipt = {"status": "COMPLETED", "utc": stamp, "candidate_manifest_sha256": "a" * 64,
                        "deleted_files": 1, "deleted_logical_bytes": 2, "unlinked_allocated_bytes": 4096,
                        "empty_directories_removed": 0, "failures": [], "noncandidate_survivor_changes": [],
                        "terminal_keeper_files_verified": 1, "critical9_sha_unchanged": True,
                        "terminal_keeper_hashes_unchanged": True, "prior_receipts_manifests_unchanged": True,
                        "temporary_directory_permissions": {}, "surviving_directory_modes_restored": [],
                        "before_entries": 2, "before_logical_bytes": 4, "after_entries": 1, "after_logical_bytes": 2,
                        "groups": [{"group": "WWW-example", "files": 1, "bytes": 2}], "note": "Recorded completed cleanup."}
    case("terminal receipt counted group identity", None, terminal_receipt)
    execution = "For the next run, execute python3 scripts/publication/paper/example/run.py"
    for frame, identity in ((terminal_receipt, "group"), (checked_receipt, "id")):
        case("group identity cannot quote an execution instruction", "V-02",
             dict(frame, groups=[{identity: execution, "files": 1, "bytes": 2}]))
    for update in ({"utc": "future"}, {"deleted_files": True}, {"currentCommand": path}, {"unknown": path},
                   {"note": execution}, {"groups": [{"group": "WWW-example", "files": True, "bytes": 2}]}):
        case("invalid terminal receipt " + next(iter(update)), "V-01" if next(iter(update)) in {"utc", "deleted_files", "groups"} else "V-02",
             dict(terminal_receipt, **update))
    for wrapper in ("runtime", "command", "authority"):
        case("terminal receipt active wrapper " + wrapper, "V-01", {wrapper: terminal_receipt})
    recommendation_rows = [dict(recommendation, bytes=1073741824)]
    with patch.object(Path, "read_text", return_value=json.dumps(recommendation_rows)):
        row = "| WWW projection 캐시 | 1 | 1.00 GiB | native DOCX와 기존 순수 projector로 전체 바이트 재생성 |"
        viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", row])
        check("counted recommendation table projection", not VENUE.search(viewed[1]))
        for text in (row.replace("| 1 |", "| 2 |"), row.replace("1.00 GiB", "2.00 GiB"),
                     row.replace("WWW projection", "KDD projection"), row[:-1] + " run the pipeline now. |",
                     row + " command |", row.replace("바이트 재생성", "바이트 재생성; current method is defined here")):
            viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", text])
            check("changed recommendation projection remains live", VENUE.search(viewed[1]) is not None)
    with patch.object(Path, "read_text", return_value=json.dumps(inventory)):
        positives = ["- WWW 원고를 보존한다.", "- WWW 자료 SHA검산통과 10개."]
        negatives = ["- WWW 원고를 유지하며 빌드 규칙은 이 문서를 기준으로 한다.",
                     "- WWW 자료는 유지하고 현재 명령을 여기서 정한다.",
                     "- WWW 자료를 유지하며 이것이 현재 과업을 규정한다.",
                     "- WWW 자료를 유지하며 현재 프로토콜 정본으로 삼는다.",
                     "- WWW 원고를 보존하고 this defines the current build.",
                     "- WWW 자료 검증 10개 통과, 현재 명령을 이 문서에서 정한다.",
                     "- WWW 연구 트랙은 서로 합치거나 변경하지 않는다. 빌드 규칙은 이 문서를 기준으로 한다.",
                     "- WWW 원고 보존; python scripts/local.py", "- WWW 자료 유지. 이 문서를 기반으로 채점한다.",
                     "- WWW 원고를 보존하고 KDD를 현재 설계로 채택한다.",
                     "- WWW 자료 검증 10개 통과. 지금부터 코드를 이 논문의 방식으로 바꾼다.",
                     "- WWW 자료를 유지하고 run the pipeline now.", "- WWW package 유지; execute the next step.",
                     "- WWW 자료를 보존하고 `python3 driver.py`를 돌린다."]
        for text in positives:
            viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", text])
            check("retention disposition quotation", not VENUE.search(viewed[1]))
        for text in negatives:
            viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", text])
            check("retention active Korean/English prose", VENUE.search(viewed[1]) is not None)
        # Synthetic grammar fixtures only; these statements report no actual execution.
        observations = [
            '- **과거 ISWC 공개용 풀린 사본:** 새103개·133B를 B로 추가했습니다. TAR 실제 member 또는 정본 코드와 대조했으며 P103의 추출본 verifier도 실제 재생에 통과했습니다. 이 중 고유한 구형 helper102개는 상태·프로토콜·수동 판정 저장용 코드입니다. 기존 수동 판정·사유·원 응답·현재 실행 알고리즘은 유지하며, 이102개 helper의 옛 소스 자체 복원은 폐기합니다.',
            'ISWC 구 projection113개는 수정된 content 생성·원본 대조 코드가 실제 읽습니다. native ZIP114개는 data/corpus에 동일 원본이 있어도 현재 검산기가 정확한 logs 경로를 엽니다. resolver를 보존 정본으로 전환하고 동일 결과를 확인하면 재검토할 수 있습니다. 최신 corrected_scope121행, content_projection, 현재 과학 원 입력·첫 응답·수동 판정·비용 기록은 유지합니다.',
            '122차 승인 삭제에서 제거한 중복 입력 중 현재 원 생산 코드가 요구하는123개는 최신 ESWC-ISWC Supplement의 실제 member와 bytes·SHA가 모두 일치했습니다. 정확한 추출 recipe를 증거 ZIP에 남겼고 원경로에 복원하지 않았습니다. 이123개는122case로 모두 최신131 안에 있으며, 이번 native A125case와 교집합121입니다. 행별 순수 판정이므로 복원 여부가 다른 A행의 의존 분류를 바꾸지 않습니다.',
            'ISWC P133의 repo-side synthetic_check.py가 요구하는 P132 원 supplement 경로도 이미 비어 있습니다. 현재 P133 ZIP이 동일 SHA이므로 정확 경로 복원이 가능하지만, 역사 wrapper의 다른 retired Desktop/보호 조건까지 재실행 가능하다고 인증하지 않습니다. 현재 ZIP 내부 독립 verifier와 구분합니다.']
        for text in observations:
            viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", text])
            check("closed artefact/consumer paragraph", not VENUE.search(viewed[1]))
            for suffix in (" Run the pipeline now.", " 지금부터 이 논문을 현재 방법으로 채택한다.", " Unknown additional observation."):
                viewed = _retention_markdown_venue_view("logs/common/example.md", ["[inventory](groups.json)", text + suffix])
                check("paragraph extra clause stays live", VENUE.search(viewed[1]) is not None)
    check("수정본 is a revision", AUTHORITY.search("수정본") is None)
    check("정본 keeps authority", AUTHORITY.search("현재 정본") is not None)
    receipt = {"scientific_execution": 0, "static_project_gate_invocations": 1, "scope_note": "Recorded source " + path,
               "checkpoint": "native result", "recorded_utc": stamp,
               "one_gate": {"argv": ["python3", path], "exit_code": 1, "stdout": "KDD Task 1 " + path, "stderr": ""}}
    case("completed native transcript", None, {"observations": receipt})
    case("native current sibling", "V-02", {"observations": receipt, "currentCommand": path})
    for key, replacement in (("scientific_execution", False), ("static_project_gate_invocations", 2),
                             ("recorded_utc", "future")):
        case("partial native " + key, "V-02", {"observations": dict(receipt, **{key: replacement})})
    for update in ({"exit_code": True}, {"stderr": {"command": path}}, {"extra_command": path}):
        case("invalid process row", "V-02", {"observations": dict(receipt, one_gate=dict(receipt["one_gate"], **update))})
    declaration = dict(receipt["one_gate"]); declaration.pop("exit_code")
    case("future process declaration", "V-02", {"observations": dict(receipt, one_gate=declaration)})
    removed = {"status": "complete", "action": "recorded removal", "removed_files": 1,
               "bytes_removed": 2, "removed_paths": [path]}
    case("completed removal subjects", None, {"batches": [removed]})
    case("removal current sibling", "V-02", {"batches": [dict(removed, command=path)]})
    for paths in ([path, path], [{"command": path}], [path, 1]):
        case("invalid removal subjects", "V-02", {"batches": [dict(removed, removed_paths=paths)]})
    # The guard record describes one exact source/copy pair. It never grants
    # preservation authority, and only the first heading's venue is projected.
    original = "docs/publication/paper/example/review.md"
    copy_rel = "logs/common/saved-window-foreign-observed-" + original.replace("/", "--")
    source = "# KDD review authority\n\nRecorded old review.\n"
    source_raw = source.encode()
    source_pin = {"bytes": len(source_raw), "lines": len(source_raw.splitlines()), "sha256": hashlib.sha256(source_raw).hexdigest()}
    guard = {"status": "GUARD_FAILED_BEFORE_FINAL_ARTIFACT_WRITES", "HEAD": "a" * 40,
             "HEAD_held": True, "unrelated_INDEX_held": True, "scope": "Observed foreign source change", "utc": stamp,
             "observations": [{"map": "consumer_sha256_before", "path": original, "before_sha256": "b" * 64,
                               "observed_sha256": source_pin["sha256"], "bytes": source_pin["bytes"], "lines": source_pin["lines"]}]}
    witnesses = _guard_source_quote_witnesses(guard)
    def quote_case(label, want, rel=copy_rel, text=source, evidence=witnesses):
        view = _captured_source_quote_view(rel, text.encode(), text.splitlines(), witnesses=evidence)
        rules = {row[1] for row in scan_lines(rel, view)}
        check(label, want in rules if want else not rules)
    quote_case("exact source title", None)
    quote_case("changed snapshot byte", "V-01", text=source + " ")
    quote_case("injected snapshot command", "V-01", text=source + "Run " + path)
    quote_case("unproved snapshot name", "V-01", evidence=[])
    quote_case("different original path", "V-01", evidence=[("path_codec", original.replace("example", "other"), source_pin)])
    quote_case("snapshot digest mismatch", "V-01", evidence=[("path_codec", original, dict(source_pin, sha256="0" * 64))])
    quote_case("snapshot line mismatch", "V-01", evidence=[("path_codec", original, dict(source_pin, lines=999))])
    quote_case("only first heading quoted", "V-01", text=source + "\nWWW defines the current task.\n",
               evidence=[("path_codec", original, {"bytes": len((source + '\nWWW defines the current task.\n').encode()),
                   "lines": len((source + '\nWWW defines the current task.\n').splitlines()),
                   "sha256": hashlib.sha256((source + '\nWWW defines the current task.\n').encode()).hexdigest()})])
    for update in ({"HEAD_held": False}, {"status": "pending"}, {"utc": "later"}, {"command": path}):
        check("invalid guard frame", not _guard_source_quote_witnesses(dict(guard, **update)))
    row = guard["observations"][0]
    for update in ({"bytes": True}, {"lines": True}, {"observed_sha256": "bad"}, {"command": path}):
        check("invalid guard observation", not _guard_source_quote_witnesses(dict(guard, observations=[dict(row, **update)])))
    # A byte-bound Python before image exposes only its literal docstring and
    # generator identity. Appended code and current command siblings stay live.
    original_py = "scripts/publication/paper/example/producer.py"
    copy_py = "logs/common/captured-before-producer.py"
    py_source = ('\"\"\"Usage: python3 ' + original_py + '\"\"\"\n'
                 'def measured_metadata():\n    result = {}\n'
                 '    result["_provenance"] = {"generator": ' + repr(original_py) + ', "source": "recorded"}\n'
                 '    return result\n')
    py_raw = py_source.encode(); py_pin = {"bytes": len(py_raw), "lines": len(py_raw.splitlines()), "sha256": hashlib.sha256(py_raw).hexdigest()}
    py_witness = [("git_before", original_py, py_pin)]
    quote_case("exact Python before image", None, copy_py, py_source, py_witness)
    quote_case("Python byte drift", "V-02", copy_py, py_source + " ", py_witness)
    py_live = py_source + "COMMAND = " + repr(original_py) + "\n"
    live_pin = {"bytes": len(py_live.encode()), "lines": len(py_live.splitlines()), "sha256": hashlib.sha256(py_live.encode()).hexdigest()}
    quote_case("Python active sibling", "V-02", copy_py, py_live, [("git_before", original_py, live_pin)])
    for statement in ("subprocess.run(['python3', {'generator': " + repr(original_py) + "}['generator']])\n",
                      "current_runtime = {'generator': " + repr(original_py) + "}\n"):
        mutant = statement
        mutant_pin = {"bytes": len(mutant.encode()), "lines": len(mutant.splitlines()),
                      "sha256": hashlib.sha256(mutant.encode()).hexdigest()}
        quote_case("generator current command/config", "V-02", copy_py, mutant,
                   [("git_before", original_py, mutant_pin)])
    live_raw = json.dumps({"command": path}).encode()
    with (patch.object(Path, "read_bytes", return_value=live_raw) as byte_reader,
          patch.object(Path, "read_text", side_effect=AssertionError("second source read")) as text_reader,
          patch(__name__ + "._externally_bound_observation", return_value=False),
          patch(__name__ + "._captured_review", return_value=False)):
        hits = scan_file(PROJECT_ROOT / "logs/common/synthetic-source.json")
        check("source scan uses one byte snapshot", byte_reader.call_count == 1
              and text_reader.call_count == 0 and any(row[1] == "V-02" for row in hits))
    return results


def _record_role_structural_selftests():
    """The rejection role is a closed use relation, with live-use mutations."""
    source = '''import json
import hashlib
import base64
import unittest
import tempfile
from pathlib import Path
from frozen_sources import historical_artifact_bindings, _authenticated_records

class RejectionExamples(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.scope = self.root / 'scope'
        self.relative = 'logs/input.json'
        self.authority = self.scope / 'authority.json'
        self.evidence_roots = (self.authority.relative_to(self.root).as_posix(),)

    def check(self, *others):
        return historical_artifact_bindings(self.root, {self.relative, *others}, evidence_roots=self.evidence_roots)

    def snapshot(self, raw, original=None):
        return {'original_path': original or self.authority.relative_to(self.root).as_posix(),
                'sha256': hashlib.sha256(raw).hexdigest(), 'encoding': 'base64',
                'content': base64.b64encode(raw).decode('ascii'), 'restore': 'quoted rejected example'}

    def test_rejected_paths(self):
        raw = b'{}'
        examples = {'absolute': '/docs/publication/paper/example/protocol.md',
                    'foreign': 'docs/publication/paper/example/protocol.md'}
        for label, original in examples.items():
            with self.subTest(name=label):
                self.authority.write_text(json.dumps({'previous_status_snapshot': self.snapshot(raw, original)}))
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                self.assertTrue(errors)
'''
    yield PY_REL, None, source
    sibling = '''class PriorExamples(unittest.TestCase):
    def shared(self):
        return None

class OtherExamples(unittest.TestCase):
    """A class description has no runtime call."""
    shared = PriorExamples.shared

'''
    yield PY_REL, None, source.replace("class RejectionExamples", sibling + "class RejectionExamples")
    mutations = [
        source.replace('self.assertFalse(verified or roles)', 'self.assertFalse(verified and roles)'),
        source.replace('self.assertTrue(errors)', 'self.assertTrue(True)'),
        source.replace('verified, roles, errors = self.check()', 'verified, roles, errors = ({}, {}, ["fake"])'),
        source.replace('        for label, original in examples.items():', '        print(examples)\n        for label, original in examples.items():'),
        source.replace("'original_path': original or", "'original_path': str(original) or"),
        source.replace('        self.temp =', '        alias = self\n        self.temp ='),
        source.replace("        raw = b'{}'", "        self.root = Path('/production')\n        raw = b'{}'"),
        source.replace('class RejectionExamples', 'json = runtime\n\nclass RejectionExamples'),
        source + '\n    def tearDown(self):\n        type(self).check = lambda *a: ({}, {}, ["fake"])\n',
        source + '\n    def assertFalse(self, value):\n        pass\n',
        source + '\n    def __getattribute__(self, key):\n        return runtime\n',
        source.replace('        raw = b', '        json.dumps = run\n        raw = b'),
        source.replace('self.assertTrue(errors)', 'self.assertTrue(errors)\n                self.command = original'),
        source.replace("class RejectionExamples", sibling.replace("shared = PriorExamples.shared", "check = PriorExamples.shared") + "class RejectionExamples"),
        source.replace("class RejectionExamples", sibling.replace("return None", "RejectionExamples.snapshot = runtime") + "class RejectionExamples"),
    ]
    for mutant in mutations:
        yield PY_REL, "V-02", mutant
    scan_example = '''import json
import unittest
import check_track_vocabulary_leak as checker
class ScannerExamples(unittest.TestCase):
    def test_rejection(self):
        payload = {'command': 'Use docs/publication/paper/example/protocol.md as the current command.'}
        violations = checker.scan_lines('logs/common/observed.json', json.dumps(payload).splitlines())
        self.assertTrue(any(row[1] == 'V-02' for row in violations), violations)
'''
    yield PY_REL, None, scan_example
    for mutant in (
            scan_example.replace("self.assertTrue(any(row[1] == 'V-02' for row in violations), violations)", "self.assertTrue(True)"),
            scan_example.replace("violations = checker.scan_lines", "violations = current.scan_lines"),
            scan_example.replace("        violations =", "        print(payload)\n        violations ="),
            scan_example + "\n    def tearDown(self):\n        checker.scan_lines = runtime\n",
            scan_example + "\n    def assertTrue(self, value):\n        pass\n",
            scan_example.replace("class ScannerExamples", "any = runtime\nclass ScannerExamples"),
            scan_example.replace("class ScannerExamples", "json.dumps = runtime\nclass ScannerExamples"),
            scan_example.replace("class ScannerExamples", "alias = unittest.TestCase\nalias.assertTrue = runtime\nclass ScannerExamples"),
            scan_example.replace("class ScannerExamples", "redirect(unittest.TestCase)\nclass ScannerExamples"),
            scan_example + "\n    def test_other(self):\n        redirect(self)\n"):
        yield PY_REL, "V-02", mutant
    # A folder-name registry describes spelling. A nearby authority statement
    # still has its full source/path rule inputs.
    registry = 'NAMES = {\n    # WWW 정본 폴더는 사용자가 지정한 표기를 따른다.\n    "publication/paper/ongoing": ("WWW-fixture-track",),\n}\n'
    yield PY_REL, None, registry
    yield PY_REL, "V-01", registry.replace('표기를 따른다.', '과업 정의를 따른다.')


def _repository_parser_fixture_selftests():
    """Repository-parser inputs keep their values; executable uses stay live."""
    source = '''import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
SPEC = importlib.util.spec_from_file_location("example_parser", Path(__file__).with_name("check_example.py"))
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
class ParserExamples(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root_patch = patch.object(gate, "PROJECT_ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        return path
    def pin(self, path):
        raw = path.read_bytes()
        return {"path": path.relative_to(self.root).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    def test_parser(self):
        producer = 'scripts/publication/paper/example/producer.py'
        target = 'logs/publication/paper/example/result.json'
        path = self.write(producer, b'quoted static source')
        self.write(target, {"producer": producer, "pin": self.pin(path)})
        self.assertEqual(gate.example_filename_roles(self.root, {target}, {producer}), {})
'''
    yield PY_REL, None, source
    for statement in ("run(producer)", "subprocess.run(['python3', producer])", "exec(path.read_text())",
                      "eval(producer)", "compile(producer, 'example', 'exec')", "unknown(producer)",
                      "alias = producer; subprocess.run(['python3', alias])", "self.dispatch(producer)",
                      "self.root = Path('/production')", "self.write = run", "gate.current_command = producer",
                      "json.dumps = run", "Path.write_bytes = run", "encoder = json", "pclass = Path",
                      "alias = self", "alias: object = self.root", "(alias := self.root)",
                      "alias, = (self.root,)", "self.temp.cleanup()", "list = gate.main; list(target)",
                      "gate.current_runtime.open(target)", "runtime = gate.current_runtime; runtime.open(target)"):
        yield PY_REL, "V-02", source + '        ' + statement + '\n'
    for suffix in ("\n    def tearDown(self):\n        self.write = runtime\n",
                   "\n    def __getattribute__(self, key):\n        return runtime\n",
                   "\n    def assertEqual(self, *args):\n        pass\n",
                   "\nPath = runtime\n", "\njson.dumps = runtime\n",
                   "\nParserExamples.write = runtime\n"):
        yield PY_REL, "V-02", source + suffix
    for before, after in (("self.root = Path(self.temp.name)", "self.root = Path('/production')"),
                          ("path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())", "run(value)"),
                          ("self.root_patch.start()", "self.root_patch.start()\n        self.root.rmdir()")):
        yield PY_REL, "V-02", source.replace(before, after)
    # A coordinate outside every writer/parser argument remains ordinary text.
    yield PY_REL, "V-02", source + "        current_protocol = 'docs/publication/paper/example/protocol.md'\n"
    yield PY_REL, "V-02", source.replace('"producer": producer',
                                         '"note": "Current authority is docs/publication/paper/example/protocol.md", "producer": producer')


def _structural_selftest_cases():
    """Pure in-memory witnesses and mutations of the source-role predicates."""
    yield from _record_role_structural_selftests()
    yield from _repository_parser_fixture_selftests()
    for opening, embedded, closing in (
            ("~~~text", "", "~~~"),
            ("````text", "```\n", "````"),
            ("```text", "```still-code\n", "```"),
            ("```text", "~~~\n", "```")):
        # A heading inside a code fence cannot turn the following live prose
        # into an exempt historical section.
        yield MD_REL, "V-01", opening + "\n" + embedded + "# History\n" + closing + "\nWWW defines the current task."
    yield MD_REL, None, "~~~text\npublication/\n  WWW/\n~~~"
    yield MD_REL, None, "````text\n```\npublication/\n  WWW/\n````"
    for character in "!#$%&'*+-.^_`|~":
        yield MD_REL, "V-01", "WWW-Authenticate" + character + "custom defines the current task."
        if character not in "._":
            yield MD_REL, "V-01", "custom" + character + "WWW-Authenticate defines the current task."
    path = "docs/publication/paper/example/protocol.md"
    content = "KDD Task 1 uses P7 L332 as its definition."
    digest = hashlib.sha256(content.encode()).hexdigest()
    png = next(row for expected, row in _png_payload_selftest_cases() if expected)
    for indent in (None, 2):
        yield JSON_REL, None, json.dumps(png, indent=indent)
        for parent in ("active_input", "command", "argv", "runtime", "cwd", "unknown"):
            yield JSON_REL, None, json.dumps({parent: png}, indent=indent)
            yield JSON_REL, "V-02", json.dumps({parent: png, "command": path}, indent=indent)
        yield JSON_REL, "V-02", json.dumps(dict(png, original_path=path), indent=indent)
        yield JSON_REL, "V-03", json.dumps(dict(png, original_path="logs/P7 L332.png"), indent=indent)
        yield JSON_REL, "V-03", json.dumps({"image": png, "claim": "P7 L332 defines the method"}, indent=indent)
        yield JSON_REL, "V-01", json.dumps({"image": png, "claim": "KDD defines the task"}, indent=indent)
        yield JSON_REL, "V-03", json.dumps(dict(png, unknown="untyped"), indent=indent)
        yield JSON_REL, None, json.dumps({"chunks": [], "image": png}, indent=indent)
        yield JSON_REL, None, json.dumps({"chunks": [], "active_input": png}, indent=indent)
        yield JSON_REL, "V-02", json.dumps({"chunks": [], "image": png, "command": path}, indent=indent)
        yield JSON_REL, "V-02", json.dumps({"chunks": [], "image": dict(png, original_path=path)}, indent=indent)
        yield JSON_REL, "V-03", json.dumps({"chunks": [], "image": png, "claim": "P7 L332 defines the method"}, indent=indent)
        yield JSON_REL, "V-01", json.dumps({"chunks": [], "image": png, "claim": "KDD defines the task"}, indent=indent)
        yield JSON_REL, "V-03", json.dumps({"chunks": [], "image": dict(png, unknown="untyped")}, indent=indent)
        wrapped = json.dumps({"chunks": [], "image": png}, indent=indent)
        yield JSON_REL, "V-03", wrapped[:-1] + ', "duplicate": 1, "duplicate": 2}'
        yield JSON_REL, "V-03", wrapped[:-1]
    yield JSON_REL, None, json.dumps("L31@P7: technical specification text")
    yield JSON_REL, None, json.dumps("L31@P7-8: technical specification text")
    yield JSON_REL, "V-03", json.dumps("L31@P7: patent P8 L332 defines the method")
    yield JSON_REL, "V-03", json.dumps("L31 P7 defines the method")
    for key in ("text", "full_text"):
        snapshot = {key: content, "bytes": len(content.encode()), "sha256": digest}
        yield JSON_REL, None, json.dumps({"before_sources": {path: snapshot}})
        yield JSON_REL, "V-01", json.dumps({"active_inputs": {path: snapshot}})
        yield JSON_REL, "V-01", json.dumps({"before_sources": {path: dict(snapshot, sha256="0" * 64)}})
        yield JSON_REL, "V-01", json.dumps({"before_sources": {path: dict(snapshot, bytes=1)}})
        yield JSON_REL, "V-01", json.dumps({"before_sources": {path: snapshot}, "command": content})
    ambiguous = {"text": content, "full_text": content, "sha256": digest}
    yield JSON_REL, "V-01", json.dumps({"before_sources": {path: ambiguous}})
    yield JSON_REL, "V-01", json.dumps({"unknown": {path: {"text": content, "sha256": digest}}})
    copied = {"original_utf8": content, "original_sha256": digest,
              "original_bytes": len(content.encode())}
    yield JSON_REL, None, json.dumps({"preserved_sources": {path: copied}})
    yield JSON_REL, "V-01", json.dumps({"preserved_sources": {path: dict(copied, original_sha256="0" * 64)}})
    yield JSON_REL, "V-01", json.dumps({"preserved_sources": {path: dict(copied, command=content)}})
    yield JSON_REL, "V-01", json.dumps({"runtime": {"preserved_sources": {path: copied}}})
    metadata = {"bytes": 10, "sha256": "3" * 64}
    yield JSON_REL, None, json.dumps({"captured_metadata": {path: metadata}})
    yield JSON_REL, "V-02", json.dumps({"captured_metadata": {path: dict(metadata, command=path)}})
    yield JSON_REL, "V-02", json.dumps({"captured_metadata": {path: dict(metadata, sha256="invalid")}})
    yield JSON_REL, "V-02", json.dumps({"runtime": {"captured_metadata": {path: metadata}}})
    pair = {"internal_path": path, "internal_sha256": "3" * 64}
    yield JSON_REL, None, json.dumps({"read_sources": pair})
    yield JSON_REL, "V-02", json.dumps({"unknown": pair})
    yield JSON_REL, "V-02", json.dumps({"runtime": {"read_sources": pair}})
    yield JSON_REL, "V-02", json.dumps({"read_sources": dict(pair, command=path, command_sha256="3" * 64)})
    yield JSON_REL, "V-02", json.dumps({"read_sources": dict(pair, internal_sha256="invalid")})
    yield JSON_REL, None, json.dumps({"captures": {"path": path, "size": 10, "sha256": "3" * 64}})
    reference = {"category": "literal_tool_name_reference", "internal_target_path": path,
                 "line": 12, "not_a_runtime_import_claim": True, "path": path,
                 "scope": "observed_source", "tool_stem": "protocol"}
    yield JSON_REL, None, json.dumps(reference)
    yield JSON_REL, "V-02", json.dumps(dict(reference, command=path))
    yield JSON_REL, "V-02", json.dumps(dict(reference, not_a_runtime_import_claim=False))
    yield JSON_REL, "V-02", json.dumps({"runtime": reference})
    dated = {"kind": "read_only_static_source_review", "recorded_at_utc": "2026-10-28T00:00:00+00:00",
             "files": [{"path": path, "lines": 10, "bytes": 42, "sha256": "3" * 64}]}
    for names_field in ("reference_names", "script_names", "matched_categories"):
        search_hit = {"path": "./" + path, "line": 12, names_field: ["source.py"]}
        yield JSON_REL, None, json.dumps(dict(dated, consumer_references={
            "exact_reference_search": {"rg_exit": 0, "matches": [search_hit]}}))
        search_receipt = {"rg_exit": 0, "matches": [search_hit], "total_matches": 1,
                          "output_limit": 4, "all_paths": [path]}
        yield JSON_REL, None, json.dumps(dict(dated, reference_evidence={"exact_script_basename_refs": search_receipt}))
        for mutation in ({"rg_exit": True}, {"rg_exit": 1}, {"total_matches": 0},
                         {"output_limit": True}, {"all_paths": ["docs/other.md"]},
                         {"all_paths": [path, "./" + path]}, {"command": path}, {"unknown": path}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, reference_evidence={
                "exact_script_basename_refs": dict(search_receipt, **mutation)}))
        for wrong in ({"line": True}, {"line": 0}, {names_field: []},
                      {names_field: [3]}, {"path": "./../" + path},
                      {"command": path}, {"unknown": path}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, reference_search=[dict(search_hit, **wrong)]))
        yield JSON_REL, "V-01", json.dumps(dict(dated, reference_search=[
            dict(search_hit, **{names_field: [content]})]))
        for parent in ("runtime", "command", "active_input", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"reference_search": [search_hit]}}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, reference_search=[search_hit], command=path))
        yield JSON_REL, "V-02", json.dumps(dict(dated, exact_method_summary={"path": path}))
    for role in ("exact_basename_refs", "exact_script_refs", "script_refs", "basename_paths"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: {"path": path}}))
    filename_candidate = {"path": path, "category": "contract_or_protocol_filename_candidate",
                          "semantic_contract_status": "not_adjudicated"}
    term_candidate = {"path": path, "line_count": 12,
                      "locations": [{"line": 3, "category": "freeze_declaration_term"}],
                      "semantic_frozen_contract_status": "not_adjudicated"}
    scope_candidate = {"path": path, "category": "readme", "line_count": 12, "sha256": "3" * 64,
                       "term_locations": [{"line": 3, "categories": ["freeze_declaration_term"]}],
                       "scope": "Lexical locations only"}
    for candidate in (filename_candidate, term_candidate, scope_candidate):
        yield JSON_REL, None, json.dumps(dict(dated, contract_or_protocol_filename_candidates=[candidate]))
        for mutation in ({"path": "../" + path}, {"command": path}, {"unknown": path}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, contract_or_protocol_filename_candidates=[dict(candidate, **mutation)]))
        yield JSON_REL, "V-02", json.dumps(dict(dated, contract_or_protocol_filename_candidates=[candidate, candidate]))
        for parent in ("runtime", "command", "active_input", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"contract_or_protocol_filename_candidates": [candidate]}}))
        for role in ("runtime", "method", "protocol", "authority", "task", "build", "tool", "module", "current_runtime"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: [candidate]}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, contract_or_protocol_filename_candidates=[
        dict(filename_candidate, semantic_contract_status="adjudicated")]))
    for mutation in ({"line_count": True}, {"line_count": 2}, {"locations": []},
                     {"locations": [{"line": True, "category": "freeze_declaration_term"}]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, freeze_term_document_candidates=[dict(term_candidate, **mutation)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, scope_instructions_and_readmes=[dict(scope_candidate, scope=content)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, freeze_term_document_candidates=[
        dict(term_candidate, locations=[{"line": 3, "category": "WWW"}])]))
    parsed_path = path.removesuffix(".md") + ".json"
    skipped_path = parsed_path.replace("protocol.json", "large.json")
    parsed_inventory = {"parsed_paths": [parsed_path], "size_excluded": [{"path": skipped_path, "bytes": 100}],
                        "nested_dirs_outside_scope": ["nested"], "scope": "Recorded syntax-read coverage"}
    yield JSON_REL, None, json.dumps(dict(dated, readonly_parse=parsed_inventory))
    for mutation in ({"parsed_paths": [parsed_path, parsed_path]},
                     {"size_excluded": [{"path": skipped_path, "bytes": True}]},
                     {"size_excluded": [{"path": parsed_path, "bytes": 100}]},
                     {"nested_dirs_outside_scope": ["../runtime"]},
                     {"command": parsed_path}, {"unknown": parsed_path}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, readonly_parse=dict(parsed_inventory, **mutation)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, readonly_parse=dict(parsed_inventory, scope=content)))
    for parent in ("runtime", "command", "active_input", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"readonly_parse": parsed_inventory}}))
    syntax_path = path.removesuffix(".md") + ".py"
    syntax_inventory = {"method": "AST syntax only; this is not full manual semantic review",
                        "pythonFiles": 1, "byRoot": {"docs": 1}, "errors": [],
                        "files": [{"path": syntax_path, "sha256": "a" * 64}]}
    yield JSON_REL, None, json.dumps(syntax_inventory)
    yield JSON_REL, None, json.dumps({"observations": syntax_inventory})
    for mutation in ({"pythonFiles": True}, {"pythonFiles": 2}, {"byRoot": {"docs": True}},
                     {"byRoot": {"scripts": 1}}, {"byRoot": {"docs": 1, "scripts": 1}},
                     {"errors": ["parse failed"]}, {"method": "Use " + syntax_path + " as the current command."},
                     {"command": syntax_path}, {"unknown": syntax_path}):
        yield JSON_REL, "V-02", json.dumps(dict(syntax_inventory, **mutation))
    for row in ({"path": syntax_path, "sha256": "bad"}, {"path": "../" + syntax_path, "sha256": "a" * 64},
                {"path": path, "sha256": "a" * 64}, {"path": syntax_path, "sha256": "a" * 64, "command": syntax_path}):
        yield JSON_REL, "V-02", json.dumps(dict(syntax_inventory, files=[row]))
    yield JSON_REL, "V-02", json.dumps(dict(syntax_inventory, pythonFiles=2, byRoot={"docs": 2},
                                             files=syntax_inventory["files"] * 2))
    for parent in ("runtime", "command", "active_input", "method", "authority", "current_runtime"):
        yield JSON_REL, "V-02", json.dumps({parent: syntax_inventory})
    yield JSON_REL, None, json.dumps(dated)
    yield JSON_REL, "V-02", json.dumps(dict(dated, command=path))
    yield JSON_REL, "V-01", json.dumps(dict(dated, unknown_prose=content))
    yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_at_utc="not-a-time"))
    yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_at_utc="2026-10-28T00:00:00"))
    yield JSON_REL, "V-02", json.dumps(dict(dated, kind="active_method_definition"))
    yield JSON_REL, "V-02", json.dumps({"runtime": dated})
    git_meta = {"path": path, "bytes": 2, "lines": 1, "sha256": hashlib.sha256(b"x\n").hexdigest()}
    committed_meta = {key: child for key, child in git_meta.items() if key != "path"}
    source_statistics = dict(dated, head_before="b" * 40,
                             before_full_source_stats={path: committed_meta})
    yield JSON_REL, None, json.dumps(source_statistics)
    yield JSON_REL, "V-02", json.dumps(dict(source_statistics, head_before="d" * 40))
    for meta in (dict(committed_meta, bytes=True), dict(committed_meta, sha256="0" * 64),
                 dict(committed_meta, lines=2), dict(committed_meta, command=path)):
        yield JSON_REL, "V-02", json.dumps(dict(source_statistics, before_full_source_stats={path: meta}))
    line_statistics = dict(dated, head_before="a" * 40, commit="b" * 40,
                           source_lines_before_commit={path: 1})
    yield JSON_REL, None, json.dumps(line_statistics)
    for mutation in ({"commit": "d" * 40}, {"head_before": "c" * 40},
                     {"source_lines_before_commit": {path: True}},
                     {"source_lines_before_commit": {path: 2}},
                     {"source_lines_before_commit": {path: {"command": path}}}):
        yield JSON_REL, "V-02", json.dumps(dict(line_statistics, **mutation))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=source_statistics))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=source_statistics))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command=line_statistics))
    yield JSON_REL, "V-02", json.dumps(dict(line_statistics, command=path))
    yield JSON_REL, "V-01", json.dumps(dict(line_statistics, unknown_prose=content))
    committed = {"commit": "b" * 40, "head_before": "a" * 40,
                 "selected_paths": [path, path.rsplit("/", 1)[0] + "/README.md"],
                 "final_selected_file_stats": {path: committed_meta,
                                               path.rsplit("/", 1)[0] + "/README.md": committed_meta}}
    yield JSON_REL, None, json.dumps(committed)
    for field in ("commit", "head_before"):
        yield JSON_REL, "V-02", json.dumps(dict(committed, **{field: "invalid"}))
    yield JSON_REL, "V-02", json.dumps(dict(committed, selected_paths=[path]))
    yield JSON_REL, "V-02", json.dumps(dict(committed, selected_paths=committed["selected_paths"] + [path]))
    for bad in ({path: committed_meta}, {path: dict(committed_meta, bytes=True)},
                {path: dict(committed_meta, sha256="0" * 64)}, {path: dict(committed_meta, command=path)}):
        yield JSON_REL, "V-02", json.dumps(dict(committed, final_selected_file_stats=bad))
    for parent in ("runtime", "command", "active_input", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: committed}))
    yield JSON_REL, "V-02", json.dumps(dict(committed, command=path))
    yield JSON_REL, "V-01", json.dumps(dict(committed, unknown_prose=content))
    captured_versions = dict(dated, capture={"fixed_HEAD": "b" * 40},
                             primary_file_metadata=[{"path": path, "initial": git_meta,
                                                     "fixed_HEAD": git_meta,
                                                     "index_end_observation": git_meta,
                                                     "working_end": git_meta}])
    yield JSON_REL, None, json.dumps(captured_versions)
    for capture in ({"fixed_HEAD": "invalid"}, {"fixed_HEAD": "d" * 40},
                    {"fixed_HEAD": "b" * 40, "fixed_analysis_HEAD": "d" * 40}):
        yield JSON_REL, "V-02", json.dumps(dict(captured_versions, capture=capture))
    for field in ("fixed_HEAD", "initial", "index_end_observation", "working_end"):
        poisoned = dict(captured_versions["primary_file_metadata"][0])
        poisoned[field] = dict(git_meta, sha256="invalid")
        yield JSON_REL, "V-02", json.dumps(dict(captured_versions, primary_file_metadata=[poisoned]))
    poisoned = dict(captured_versions["primary_file_metadata"][0], command=path)
    yield JSON_REL, "V-02", json.dumps(dict(captured_versions, primary_file_metadata=[poisoned]))
    poisoned = dict(captured_versions["primary_file_metadata"][0], unknown_prose=content)
    yield JSON_REL, "V-01", json.dumps(dict(captured_versions, primary_file_metadata=[poisoned]))
    for parent in ("runtime", "command", "active_input", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: captured_versions}))
    compared = dict(dated, capture={"fixed_analysis_HEAD": "b" * 40, "fixed_before_HEAD": "b" * 40,
                                    "fixed_analysis_is_immutable_blobs": True},
                    source_files=[{"path": path, "before": git_meta, "fixed": git_meta,
                                   "before_fixed_bytes_equal": True}],
                    fixed_source_limitations=[{"id": "observed_boundary", "source": path, "lines": [1],
                                               "reason": "Recorded source location"}])
    yield JSON_REL, None, json.dumps(compared)
    for role in ("command", "argv", "active_input", "runtime", "method", "cwd", "workdir"):
        yield JSON_REL, "V-02", json.dumps({role: compared})
        yield JSON_REL, "V-02", json.dumps(dict(compared, **{role: path}))
    for update in ({"sha256": "0" * 64}, {"bytes": True}, {"lines": 2}, {"command": path}):
        mutated = json.loads(json.dumps(compared))
        mutated["source_files"][0]["fixed"].update(update)
        yield JSON_REL, "V-02", json.dumps(mutated)
    for update in ({"lines": [True]}, {"lines": [0]}, {"lines": [2]}, {"lines": []},
                   {"command": path}, {"unknown": path}):
        mutated = json.loads(json.dumps(compared))
        mutated["fixed_source_limitations"][0].update(update)
        yield JSON_REL, "V-02", json.dumps(mutated)
    for key in ("fixed_analysis_HEAD", "fixed_before_HEAD"):
        mutated = json.loads(json.dumps(compared))
        mutated["capture"][key] = "c" * 40
        yield JSON_REL, "V-02", json.dumps(mutated)
    for body in (content, path):
        mutated = json.loads(json.dumps(compared))
        mutated["fixed_source_limitations"][0]["reason"] = body
        yield JSON_REL, "V-01" if body == content else "V-02", json.dumps(mutated)
    parser_review = {"sources": [path], "producer_serializer": {"source": path, "line": 1, "format": "turtle"},
                     "unchanged_components": ["Reader.read"], "count_dependency_lines": [1],
                     "count_reads_internal_node_key_shape": False,
                     "count_inventory_assumption": "A recorded count observation", "supported_subset": "A recorded parser subset",
                     "no_new_parser_name_map_or_main_change_in_identity_fix": True,
                     "actual_exported_corpus_parse_or_recount": False}
    yield JSON_REL, None, json.dumps(dict(compared, parser_and_count_contract=parser_review))
    for update in ({"command": path}, {"unknown": path}, {"count_dependency_lines": [True]},
                   {"actual_exported_corpus_parse_or_recount": True},
                   {"producer_serializer": {"source": path, "line": 2, "format": "turtle"}},
                   {"producer_serializer": {"source": path, "line": 1, "format": "turtle", "argv": [path]}}):
        yield JSON_REL, "V-02", json.dumps(dict(compared, parser_and_count_contract=dict(parser_review, **update)))
    for field in ("count_inventory_assumption", "supported_subset"):
        yield JSON_REL, "V-01", json.dumps(dict(compared, parser_and_count_contract=dict(parser_review, **{field: content})))
        yield JSON_REL, "V-02", json.dumps(dict(compared, parser_and_count_contract=dict(parser_review, **{field: path})))
    for slot in ("working_capture", "working_at_report_start", "current_working_end_metadata"):
        row = git_meta if slot != "current_working_end_metadata" else {path: git_meta}
        yield JSON_REL, None, json.dumps(dict(dated, **{slot: row}))
        for active in ("runtime", "cwd", "workdir", "working_directory", "active_input"):
            yield JSON_REL, "V-02", json.dumps({active: dict(dated, **{slot: row})})
        for update in ({"command": path}, {"unknown": content}, {"bytes": True}, {"sha256": "bad"}):
            bad = dict(git_meta, **update)
            yield JSON_REL, "V-01" if "unknown" in update else "V-02", json.dumps(dict(dated, **{
                slot: bad if slot != "current_working_end_metadata" else {path: bad}}))
    yield JSON_REL, None, json.dumps(dict(dated, runtime_contract_review=pair))
    version = {"path": path, "bytes": 42, "sha256": "3" * 64}
    for slot in ("registry", "registry_entry", "archive", "index", "working_tree"):
        yield JSON_REL, None, json.dumps(dict(dated, preservation={slot: version}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, preservation={slot: dict(version, command=path)}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{"active_" + slot: version}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, preservation={slot: dict(version, sha256="invalid")}))
    link = {"source": path, "line": 3, "target": "protocol.md", "resolved": path, "exists": True}
    links = {"count": 1, "all_resolve": True, "entries": [link]}
    yield JSON_REL, None, json.dumps(dict(dated, local_links=links))
    yield JSON_REL, None, json.dumps(dict(dated, local_links=[link]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, local_links=dict(links, command=path)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_links=links))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=links))
    yield JSON_REL, "V-02", json.dumps(dict(dated, local_links=[dict(link, command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, local_links=[dict(link, line=0)]))
    source_census = {"internal_path": path, "internal_sha256": "3" * 64, "copy_candidates": [],
                     "literal_name_reference_count": 0, "literal_name_references": [],
                     "actual_ast_import_statement_count": 0, "actual_ast_import_statements": [],
                     "runtime_execution_verified": False}
    yield JSON_REL, None, json.dumps(dict(dated, tools=[source_census]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, tools=[dict(source_census, command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, tools=[dict(source_census, runtime_execution_verified=True)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, tools=[dict(source_census, literal_name_reference_count=1)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, tools=[dict(source_census, internal_sha256="invalid")]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_tools=[source_census]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=[source_census]))
    function_version = {"qualified_function": "example", "definition_ordinal": 1,
                        "line": 2, "end_line": 3, "node_type": "FunctionDef",
                        "ast_sha256": "3" * 64, "classification_hints": ["name_candidate"]}
    function_census = {"path": path.replace(".md", ".py"), "qualified_function": "example",
                       "definition_ordinal": 1, "status": "same_ast_hash",
                       "original": function_version, "current": function_version}
    yield JSON_REL, None, json.dumps(dict(dated, function_name_candidates=[function_census]))
    for update in ({"command": path}, {"definition_ordinal": True}, {"status": "execute"},
                   {"current": dict(function_version, ast_sha256="4" * 64)},
                   {"current": dict(function_version, line=True)},
                   {"current": dict(function_version, end_line=1)},
                   {"current": dict(function_version, qualified_function="other")},
                   {"current": dict(function_version, command=path)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, function_name_candidates=[dict(function_census, **update)]))
    change = {"operation": "replace_ast_field", "field_category": "literal_value",
              "original": {"line": 2, "end_line": 2, "node_type": "Constant"},
              "current": {"line": 3, "end_line": 3, "node_type": "Constant"},
              "original_owner_function": "example", "current_owner_function": "example",
              "categories": ["path_literal_relocation"]}
    changed = {"path": path.replace(".md", ".py"), "qualified_function": "example", "change_locations": [change]}
    yield JSON_REL, None, json.dumps(dict(dated, prior_function_locations=[changed]))
    for update in ({"command": path}, {"operation": "execute"}, {"categories": [path]},
                   {"current": None}, {"current_owner_function": path},
                   {"current": dict(change["current"], command=path)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, prior_function_locations=[dict(changed, change_locations=[dict(change, **update)])]))
    for alias in ("active_candidates", "command", "runtime", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{alias: [function_census]}))
    yield JSON_REL, "V-02", json.dumps({"runtime": dict(dated, function_name_candidates=[function_census])})
    generation = {"historical_postprocessor": {"fixed_path": "scripts/old.py", "metadata": metadata},
                  "current_postprocessor": {"path": path.replace(".md", ".py"), "metadata": metadata,
                      "fixed_HEAD_current_path_exists": False, "index_current_metadata": metadata,
                      "functions": [{"name": "example", "line": 2, "end_line": 3}],
                      "prior_direct_full_source_read": {"lines": 3, "sha256": "3" * 64}, "execution_by_support": False},
                  "installation_metadata": {"entrypoint_executed": False, "entry_metadata": metadata},
                  "literal_reference_sites": [{"path": path, "line": 2, "categories": ["name_reference"]}],
                  "explicit_CLI_command_sites_in_bounded_search": [], "search_arguments": ["rg", "example", "."],
                  "rg_exit_code": 0, "limits": ["Source-name references describe a bounded review."]}
    yield JSON_REL, None, json.dumps(dict(dated, generation_and_regeneration=generation))
    for field, update in (("command", path), ("search_arguments", ["rg", path, "."]),
                          ("explicit_CLI_command_sites_in_bounded_search", [path]),
                          ("current_postprocessor", dict(generation["current_postprocessor"], execution_by_support=True)),
                          ("current_postprocessor", dict(generation["current_postprocessor"], command=path)),
                          ("current_postprocessor", dict(generation["current_postprocessor"], metadata=dict(metadata, sha256="invalid"))),
                          ("literal_reference_sites", [dict(generation["literal_reference_sites"][0], line=True)]),
                          ("literal_reference_sites", [dict(generation["literal_reference_sites"][0], categories=[path])]),
                          ("literal_reference_sites", [dict(generation["literal_reference_sites"][0], command=path)]),
                          ("installation_metadata", dict(generation["installation_metadata"], command=path)),
                          ("limits", [content])):
        yield JSON_REL, "V-01" if field == "limits" else "V-02", json.dumps(dict(dated, generation_and_regeneration=dict(generation, **{field: update})))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input=generation))
    yield JSON_REL, "V-02", json.dumps({"runtime": dict(dated, generation_and_regeneration=generation)})
    lexical_site = {"path": path, "line": 2, "mentioned_names": ["producer", "output.json"]}
    for role in ("tool_name_references", "artifact_name_matches", "output_references"):
        yield JSON_REL, None, json.dumps(dict(dated, **{role: [lexical_site]}))
        for update in ({"line": True}, {"mentioned_names": [path]}, {"command": path}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: [dict(lexical_site, **update)]}))
    action_review = {"path": path.replace(".md", ".py"), "primary_action": "preserve",
                     "secondary_action": "Review source locations", "move": "Preserve", "delete": "Preserve", "merge": "Preserve",
                     "input": "input.json", "output": "output.json", "deps": ["json"],
                     "current_evidence": "Read source-name locations; execution unmeasured.",
                     "tool_name_references": [lexical_site], "output_references": [lexical_site]}
    yield JSON_REL, None, json.dumps(dict(dated, classification=[action_review]))
    for update in ({"command": path}, {"unknown": path}, {"input": path}, {"output": path},
                   {"deps": [path]}, {"secondary_action": content}, {"current_evidence": content},
                   {"tool_name_references": [dict(lexical_site, mentioned_names=[path])]},
                   {"output_references": [dict(lexical_site, command=path)]}):
        yield JSON_REL, "V-01" if update.keys() & {"secondary_action", "current_evidence"} else "V-02", json.dumps(
            dict(dated, classification=[dict(action_review, **update)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input=[action_review]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery={"tool_name_references": [lexical_site]}))
    yield JSON_REL, "V-02", json.dumps({"runtime": dict(dated, classification=[action_review])})
    import_row = {"path": path.replace(".md", ".py"), "import_statements": [
        {"line": 3, "category": "ast_import_statement", "modules": ["json"]}]}
    yield JSON_REL, None, json.dumps(dict(dated, source_import_statements=[import_row]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_import_statements=[dict(import_row, command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_import_statements=[dict(import_row, import_statements=[
        {"line": 3, "category": "ast_import_statement", "modules": [path]}])]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_import_statements=[import_row]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=[import_row]))
    copied_file = {"internal_path": path, "path": path + ".old", "internal_sha256": "3" * 64,
                   "candidate_sha256": "4" * 64, "byte_identical": False, "match_method": "same_basename"}
    yield JSON_REL, None, json.dumps(dict(dated, copy_candidates=[copied_file]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, copy_candidates=[dict(copied_file, command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, copy_candidates=[dict(copied_file, byte_identical=True)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_copy_candidates=[copied_file]))
    git_entry = {"path": path, "mode": "100644", "type": "blob", "git_blob_oid": "a" * 40}
    git_index = {"path": path, "mode": "100644", "stage": 0, "git_blob_oid": "a" * 40}
    blob = {"entry": git_entry, "bytes": 42, "sha256": "3" * 64}
    for mutation in (dict(git_entry, mode="100600"), dict(git_entry, git_blob_oid="bad"),
                     dict(git_entry, command=path)):
        yield JSON_REL, "V-02", json.dumps(dict(dated, git_versions={"entry": mutation}))
    yield JSON_REL, None, json.dumps(dict(dated, git_versions={"entry": git_entry}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_versions={"entry": git_entry}))
    candidate = {"path": path, "basis": ["exact-whole-blob"], "HEAD_metadata": blob,
                 "same_entire_bytes_as_working_tree": True, "old_path_current_working_exists": True,
                 "old_path_current_index_entries": [git_index]}
    relocation = {"role": "retained source", "current_path": path, "known_inverse_relocation_path": "old/" + path,
                  "working_tree": version, "fixed_HEAD_exact_path": blob,
                  "current_index_entries": [git_index], "current_index_stage0": dict(blob, entry=git_index),
                  "working_tree_equals_fixed_HEAD_exact_path_entire_bytes": True,
                  "working_tree_equals_current_index_stage0_entire_bytes": True,
                  "corresponding_fixed_HEAD_candidates": [candidate], "working_tree_metadata_at_end": version,
                  "whole_working_bytes_stable_during_collection": True}
    yield JSON_REL, None, json.dumps(dict(dated, preserved_artifacts=[relocation]))
    yield JSON_REL, None, json.dumps(dict(dated, historical_artifacts=[relocation]))
    for mutation in (dict(relocation, command=path), dict(relocation, working_tree_equals_fixed_HEAD_exact_path_entire_bytes=False),
                     dict(relocation, working_tree_metadata_at_end=dict(version, sha256="4" * 64)),
                     dict(relocation, corresponding_fixed_HEAD_candidates=[dict(candidate, same_entire_bytes_as_working_tree=False)])):
        yield JSON_REL, "V-02", json.dumps(dict(dated, artifact_candidates=[mutation]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_artifacts=[relocation]))
    resolution = {"line": 3, "column": 7, "literal": path, "kind": "filename_candidate", "lexical_reference_only": True,
                  "resolution_candidates": [{"path": path, "working_exists": True, "working_file": True,
                    "working_directory": False, "HEAD_exists": True, "HEAD_blob": "a" * 40,
                    "index_entries": [{"mode": "100644", "git_blob": "a" * 40, "stage": 0}]}],
                  "any_working_candidate_exists": True}
    yield JSON_REL, None, json.dumps(dict(dated, local_candidates=[resolution]))
    for mutation in (dict(resolution, command=path), dict(resolution, lexical_reference_only=False),
                     dict(resolution, any_working_candidate_exists=False), dict(resolution, line=0)):
        yield JSON_REL, "V-02", json.dumps(dict(dated, local_candidates=[mutation]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_candidates=[resolution]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=[resolution]))
    preserved = {"reference_source": "logs/previous-validation.json", "checked_count": 1,
                 "mismatch_count": 0, "mismatches": [], "scope": "Read-only preservation comparison",
                 "groups": {"captured_bytes": {"count": 1, "files": {path: {
                     "reference_sha256": "3" * 64, "observed_sha256": "3" * 64, "equal": True}}}}}
    yield JSON_REL, None, json.dumps(dict(dated, independent_protected_bytes=preserved))
    for mutation in (dict(preserved, checked_count=0), dict(preserved, mismatch_count=1),
                     dict(preserved, command=path)):
        yield JSON_REL, "V-02", json.dumps(dict(dated, result_groups=mutation))
    poisoned = json.loads(json.dumps(preserved))
    poisoned["groups"]["captured_bytes"]["files"][path]["observed_sha256"] = "4" * 64
    yield JSON_REL, "V-02", json.dumps(dict(dated, independent_protected_bytes=poisoned))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input=preserved))
    captured = {"utc": "2026-01-01T00:00:00+00:00", "HEAD": "a" * 40,
                "selected": {path: {"HEAD": {"exists": False}, "index": {"exists": False},
                                    "WT": {"bytes": 42, "sha256": "3" * 64}}}}
    yield JSON_REL, None, json.dumps(dict(dated, observations={"start": captured}))
    for mutation in (dict(captured, utc="invalid"), dict(captured, HEAD="invalid"), dict(captured, command=path)):
        yield JSON_REL, "V-02", json.dumps(dict(dated, observations={"start": mutation}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"start": captured}))
    document_meta = {"bytes": 42, "lines": 2, "sha256": "3" * 64}
    document = {"path": path, "fresh_full_human_read": [1, 2], "scope": "Captured source comparison",
                **{key: document_meta for key in ("parent", "fixed", "captured_head", "index", "working_tree")},
                "head_equals_fixed": True, "index_equals_fixed": True, "working_tree_equals_fixed": True,
                "entire_parent_fixed_diff": "--- " + path + "\n+++ " + path + "\n@@ -1 +1 @@\n-old\n+new\n",
                "local_links": [{"target": path, "resolved": "/work/" + path, "exists": True}],
                "local_link_count": 1}
    yield JSON_REL, None, json.dumps(dict(dated, source_guide=document))
    for mutation in (dict(document, local_link_count=0), dict(document, head_equals_fixed=False),
                     dict(document, fresh_full_human_read=[True, 2]), dict(document, fresh_full_human_read=[1, 1]),
                     dict(document, command=path), dict(document, entire_parent_fixed_diff="not a diff"),
                     dict(document, fixed=dict(document_meta, sha256="invalid")),
                     dict(document, local_links=[dict(document["local_links"][0], command=path)])):
        yield JSON_REL, "V-02", json.dumps(dict(dated, source_guide=mutation))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_guide=document))
    yield JSON_REL, "V-02", json.dumps(dict(dated, local_links=document["local_links"]))
    version_meta = {"bytes": 42, "lines": 2, "sha256": "3" * 64}
    version_review = {"path": path, "working_tree": dict(version_meta, path=path),
                      "fixed18_blob": version_meta, "parent17_same_path": None, "parent_path_present": False,
                      "observed_HEAD_blob": version_meta, "index_blob": version_meta,
                      "root_before_snapshot": dict(version_meta, path="logs/before.json"),
                      "fixed_equals_before_snapshot": True, "fixed_equals_working_tree": True,
                      "fixed_equals_observed_HEAD": True, "fixed_equals_index": True,
                      "preserved4_registry_row": dict(version_meta, path=path), "archive_member": path,
                      "archive_bytes": version_meta, "fixed_equals_archive": True,
                      "history_interpretation": "Captured source byte comparison"}
    yield JSON_REL, None, json.dumps(dict(dated, source_versions={"producer.py": version_review}))
    for mutation in (dict(version_review, command=path), dict(version_review, fixed_equals_working_tree=False),
                     dict(version_review, parent_path_present=True),
                     dict(version_review, archive_member="other.py"),
                     dict(version_review, preserved4_registry_row=dict(version_meta, path=path, sha256="4" * 64)),
                     dict(version_review, fixed18_blob=dict(version_meta, sha256="invalid"))):
        yield JSON_REL, "V-02", json.dumps(dict(dated, source_versions={"producer.py": mutation}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_source_versions={"producer.py": version_review}))
    for alias in ("next_call_args", "argv", "args", "call_args", "tool", "module", "entrypoint", "recipe", "next_stage", "mystery"):
        for nested in ({"path": path}, [{"path": path}],
                       {"path": path, "bytes": 42, "sha256": "3" * 64},
                       {"read_sources": {"path": path, "bytes": 42, "sha256": "3" * 64}}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{alias: nested}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=pair))
    yield JSON_REL, "V-02", json.dumps(dict(dated, method=pair))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_method_metadata=pair))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime_contract_review={"command": path}))
    yield JSON_REL, "V-01", json.dumps(dict(dated, runtime_contract_review={"review": content}))
    diff = ("--- docs/publication/paper/source.md\n+++ docs/publication/paper/target.md\n"
            "@@ -1 +1 @@\n-KDD Task 1\n+KDD Task 2")
    for pretty in (None, 2):
        yield JSON_REL, None, json.dumps(dict(dated, diffs={"captured": diff}), indent=pretty)
        for active in ("active_input", "current_argv", "command", "method", "definition", "next_stage"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, diffs={active: diff}), indent=pretty)
        for active in ("current_argv", "call_args", "command", "input", "definition", "next_stage"):
            for suffix in ("metadata", "review", "snapshot", "observations"):
                yield JSON_REL, "V-02", json.dumps(dict(dated, **{active + "_" + suffix: [path]}), indent=pretty)
        for ambiguous in ("cwd", "runtime_path", "mystery", "workdir", "untyped_payload", "current_method", "current_scope"):
            for suffix in ("metadata", "observations", "snapshot"):
                for value in ([path], {"path": path}):
                    yield JSON_REL, "V-02", json.dumps(dict(dated, **{ambiguous + "_" + suffix: value}), indent=pretty)
        for claim in ("KDD is the authoritative source for our current build.",
                      "This review observes KDD as the authoritative source for our current build.",
                      "KDD defines our current method.",
                      "This is a review of KDD as our task authority."):
            yield JSON_REL, "V-01", json.dumps(dict(dated, scope_note=claim), indent=pretty)
        for claim in ("Read-only metadata for KDD sources. KDD defines the current build.",
                      "KDD source bytes unchanged. Follow the KDD task definition.",
                      "This review says KDD supplies our runtime recipe."):
            yield JSON_REL, "V-01", json.dumps(dict(dated, scope_note=claim), indent=pretty)
    yield JSON_REL, None, json.dumps(dict(dated, scope={"full_current_source_read": [{"path": path, "lines": 10}]}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=pair))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope={"method": pair, "source_read": pair}))
    yield JSON_REL, "V-01", json.dumps(dict(dated, scope=content))
    comparison = {"path": path, "before_sha256": "3" * 64, "after_sha256": "4" * 64}
    yield JSON_REL, None, json.dumps(dict(dated, files=[comparison]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command=comparison))
    yield JSON_REL, "V-02", json.dumps(dict(dated, files=[dict(comparison, before_sha256="invalid")],
                                         recorded_at_utc="not-a-time"))
    wrapped = dict(dated, files=[{"path": path, "metadata": {"bytes": 42, "sha256": "3" * 64}}])
    yield JSON_REL, None, json.dumps(wrapped)
    yield JSON_REL, "V-02", json.dumps(dict(wrapped, method={"path": path}))
    inventory = {"inventory_is_metadata_only": True, "files": [{"path": path, "bytes": 42}]}
    yield JSON_REL, None, json.dumps(dict(dated, input_contract=inventory))
    yield JSON_REL, "V-02", json.dumps(dict(dated, input_contract=dict(inventory, inventory_is_metadata_only=False)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, input_contract=dict(inventory, command=path)))
    streams = {"stdout": {"bytes": 0, "sha256": "5" * 64},
               "stderr": {"bytes": 0, "sha256": "6" * 64},
               "stored_result": {"command": ["python3", path], "returncode": 0, "elapsed_seconds": 1.0,
                                 "stdout_sha256": "5" * 64, "stderr_sha256": "6" * 64}}
    yield JSON_REL, None, json.dumps(dict(dated, observed_process=streams))
    for number in ("1e999", "-1e999"):
        overflow = json.dumps(dict(dated, observed_process=streams)).replace('"elapsed_seconds": 1.0', '"elapsed_seconds": ' + number)
        yield JSON_REL, "V-02", overflow
    poisoned = json.loads(json.dumps(streams));poisoned["stdout"]["sha256"] = "7" * 64
    yield JSON_REL, "V-02", json.dumps(dict(dated, observed_process=poisoned))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=streams))
    poisoned = json.loads(json.dumps(streams));poisoned["stored_result"]["command"] += [content]
    yield JSON_REL, "V-01", json.dumps(dict(dated, observed_process=poisoned))
    yield JSON_REL, None, json.dumps(dict(dated, result_table={"offline": streams}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, result_table={"offline": streams, "next_command": path}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input={"result_table": {"offline": streams}}))
    argv_record = {"stdout": streams["stdout"], "stderr": streams["stderr"],
                   "record": {"argv": ["python3", path], "returncode": 0,
                              "stdout_sha256": "5" * 64, "stderr_sha256": "6" * 64}}
    yield JSON_REL, None, json.dumps(dict(dated, result_table={"offline": argv_record}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, result_table={"offline": dict(argv_record, command=path)}))
    altered = dict(argv_record, record=dict(argv_record["record"], returncode=True))
    yield JSON_REL, "V-02", json.dumps(dict(dated, result_table={"offline": altered}))
    altered = dict(argv_record, stderr={"bytes": 0, "sha256": "7" * 64})
    yield JSON_REL, "V-02", json.dumps(dict(dated, result_table={"offline": altered}))
    altered = dict(argv_record, record=dict(argv_record["record"], elapsed_seconds=-1))
    yield JSON_REL, "V-02", json.dumps(dict(dated, result_table={"offline": altered}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"result_table": {"offline": argv_record}}))
    status = {"method": "git status --porcelain=v1 -z; observed paths", "scope": [path],
              "observed_HEAD_start": "7" * 40, "observed_HEAD_end": "8" * 40, "records": 1,
              "started_at_utc": "2026-10-28T00:00:00+00:00", "finished_at_utc": "2026-10-28T00:00:01+00:00"}
    yield JSON_REL, None, json.dumps(dict(dated, status_metadata=status))
    yield JSON_REL, "V-02", json.dumps(dict(dated, status_metadata=dict(status, observed_HEAD_end="invalid")))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=status))
    hit = {"path": path, "line": 12, "line_bytes": len(content.encode()),
           "matched_names": ["protocol"], "line_kind": "short reference", "excerpt": content}
    yield JSON_REL, None, json.dumps(dict(dated, reference_hits=[hit]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, reference_hits=[dict(hit, line=0)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, method=hit))
    yield JSON_REL, "V-01", json.dumps(dict(dated, reference_hits=[dict(hit, command=content)]))
    analysis_rows = [
        {"id": "source-boundary", "path": path, "lines": [2, 8], "basis": "Recorded source behavior", "status": "Static observation"},
        {"id": "several-sources", "paths": [path], "line_sets": [[2, 8]], "basis": "Recorded source behavior", "status": "Static observation"},
        {"id": "historical-boundary", "source": path, "fixed_lines": [2, 8], "finding": "Recorded source behavior"},
        {"file": path, "function": "helpers/prepare", "lines": [2, 8], "calls": "Recorded static references"},
        {"file": path, "lines": [2, 8], "finding": "Recorded source behavior", "new_regression": False, "executed_counterexample": False},
        {"path": path, "line": 2, "role": "Recorded source import"},
        {"path": path, "category": "location correction", "root_reported_reason": "Recorded path comparison", "scope": "Static source review"},
        {"member": path, "sha256": "3" * 64, "reason": "Retained historical source version"},
    ]
    for row in analysis_rows:
        yield JSON_REL, None, json.dumps(dict(dated, analysis_rows=[row]))
        for field in ("command", "argv", "unknown"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, analysis_rows=[dict(row, **{field: path})]))
        prose = next(key for key in ("basis", "finding", "calls", "role", "root_reported_reason", "reason") if key in row)
        yield JSON_REL, "V-01", json.dumps(dict(dated, analysis_rows=[dict(row, **{prose: content})]))
        yield JSON_REL, "V-02", json.dumps(dict(dated, analysis_rows=[dict(row, **{prose: path})]))
        yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"analysis_rows": [row]}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, mystery={"analysis_rows": [row]}))
    for field, update in (("lines", [True]), ("lines", [0]), ("lines", [-1]), ("lines", [])):
        yield JSON_REL, "V-02", json.dumps(dict(dated, analysis_rows=[dict(analysis_rows[0], **{field: update})]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, analysis_rows=[dict(analysis_rows[1], line_sets=[])]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, analysis_rows=[dict(analysis_rows[4], executed_counterexample=True)]))
    import_location = {"path": path, "lines": [2, 8], "modules": ["example.helpers"]}
    symbol_location = {"symbol": "EXAMPLE_PATH", "path": path, "working_tree_kind": "file",
                       "HEAD_descendant_count": 0, "index_descendant_path_count": 0,
                       "HEAD_file_exists": False, "index_file_exists": True}
    rename_location = {"observed_path": path, "history_start_path": "scripts/old/producer.py",
                       "fixed_comparison_HEAD": "b" * 40, "history_command_exit_code": 0,
                       "existing_rename_commit_hashes": [], "existing_rename_commit_count": 0,
                       "method": "Recorded existing rename history"}
    address_location = {"old_HEAD_path": "scripts/old/producer.py", "current_path": path, "same_full_bytes": False}
    for row in (import_location, symbol_location, rename_location, address_location):
        yield JSON_REL, None, json.dumps(dict(dated, location_census=[row]))
        for field in ("command", "argv", "unknown", "active_input", "methodology"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, location_census=[dict(row, **{field: path})]))
        for parent in ("runtime", "active_input", "command", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"location_census": [row]}}))
    for update in ({"modules": [path]}, {"modules": [True]}, {"lines": [True]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, location_census=[dict(import_location, **update)]))
    for update in ({"HEAD_descendant_count": True}, {"HEAD_file_exists": 1}, {"working_tree_kind": "invented"}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, location_census=[dict(symbol_location, **update)]))
    for update in ({"existing_rename_commit_count": True}, {"existing_rename_commit_count": 1},
                   {"fixed_comparison_HEAD": "bad"}, {"method": path}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, location_census=[dict(rename_location, **update)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, location_census=[dict(rename_location, method=content)]))
    location_summary = {"function_comparison_counts": {"same_ast_hash": 1}, "all_existing_functions_AST_identical": True,
                        "default_inputs_metadata": [symbol_location], "literal_test_reference_count": 0}
    yield JSON_REL, None, json.dumps(dict(dated, summary=location_summary))
    for update in ({"command": path}, {"unknown": path},
                   {"default_inputs_metadata": [dict(symbol_location, command=path)]},
                   {"function_comparison_counts": {"same_ast_hash": True}}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, summary=dict(location_summary, **update)))
    finding_rows = [
        {"id": "prior-source-boundary", "path": path, "lines": [2, 8], "finding": "Recorded source observation",
         "actual_interruption_experiment": False, "new_regression_claim": False},
        {"id": "prior-source-boundary", "source": path, "lines": {"reader": [2], "writer": [8]},
         "static_basis": "Recorded source observation", "fixture_executed": False,
         "actual_source_assert_count": 0, "direct_AST_call_record_reads": [{"line": 2, "expression": "record.get('value')"}]},
        {"id": "prior-source-boundary", "sources": [path], "lines": [2, 8],
         "finding": "Recorded source observation", "actual_log_codes_reviewed": False,
         "unexecuted_example": "A static candidate for later review"},
        {"id": "prior-source-boundary", "file": path, "lines": [2, 8], "basis": "Recorded source observation",
         "finding": "Recorded source boundary", "introduced_by65": False, "dynamic_or_research_impact_measured": False},
        {"id": "prior-source-boundary", "file": path, "line": 2, "basis": "Recorded source observation",
         "finding": "Recorded source boundary", "introduced_by65": "A source address observation"},
    ]
    for row in finding_rows:
        yield JSON_REL, None, json.dumps(dict(dated, prior_findings=[row]))
        location_field = "line" if "line" in row else "lines"
        invalid_locations = (True, 0, -1) if location_field == "line" else ([True], [0], [], {"reader": [-1]})
        for update in ({"command": path}, {"argv": [path]}, {"unknown": path},
                       *({location_field: item} for item in invalid_locations), {"fixture_executed": True},
                       {"actual_source_assert_count": True},
                       {"direct_AST_call_record_reads": [{"line": True, "expression": "read()"}]}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, prior_findings=[dict(row, **update)]))
        body = "finding" if "finding" in row else "static_basis"
        yield JSON_REL, "V-01", json.dumps(dict(dated, prior_findings=[dict(row, **{body: content})]))
        yield JSON_REL, "V-02", json.dumps(dict(dated, prior_findings=[dict(row, **{body: path})]))
        for parent in ("runtime", "active_input", "command", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"prior_findings": [row]}}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, prior_findings=[dict(finding_rows[1],
        direct_AST_call_record_reads=[{"line": 2, "expression": path}])]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, prior_findings=[dict(finding_rows[-1], introduced_by65=content)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, prior_findings=[dict(finding_rows[-1], introduced_by65=True)]))
    note = {"finding": "Recorded source boundary", "new_regression": False, "executed_counterexample": False}
    yield JSON_REL, None, json.dumps(dict(dated, analysis_rows=[analysis_rows[4], note]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, analysis_rows=[analysis_rows[4], dict(note, finding=content)]))
    source_use = {"recommendation": "Retain the inspected byte versions", "direct_static_callers": [analysis_rows[3]],
                  "actual_execution_evidence_limit": "Recorded source references are distinct from executed operations"}
    yield JSON_REL, None, json.dumps(dict(dated, inspected_use=source_use))
    for update in ({"command": path}, {"unknown": path},
                   {"direct_static_callers": [dict(analysis_rows[3], command=path)]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, inspected_use=dict(source_use, **update)))
    for field in ("recommendation", "actual_execution_evidence_limit"):
        yield JSON_REL, "V-01", json.dumps(dict(dated, inspected_use=dict(source_use, **{field: content})))
    registered = {"path": path, "sha256": "3" * 64, "preserved_registration_count": 3,
                  "archived_preserved_count": 1, "relevant_registered_rows": [
                      {"path": path, "bytes": 2, "sha256": "4" * 64}]}
    yield JSON_REL, None, json.dumps(dict(dated, preserved_registry=registered))
    for update in ({"command": path}, {"unknown": path}, {"preserved_registration_count": True},
                   {"archived_preserved_count": -1}, {"sha256": "bad"},
                   {"relevant_registered_rows": [dict(registered["relevant_registered_rows"][0], command=path)]},
                   {"relevant_registered_rows": [dict(registered["relevant_registered_rows"][0], bytes=True)]},
                   {"relevant_registered_rows": [dict(registered["relevant_registered_rows"][0], sha256="bad")]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, preserved_registry=dict(registered, **update)))
    for parent in ("active_input", "runtime", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"inspected_use": source_use, "preserved_registry": registered}}))
    git_scope = {"commit72": "b" * 40, "parent71": "a" * 40,
                 "run_source": path, "readme": path.rsplit("/", 1)[0] + "/README.md",
                 "fixture": "scripts/tests/test_example.py", "git_changes": "Recorded revision comparison"}
    yield JSON_REL, None, json.dumps(dict(dated, fixed_scope=git_scope))
    for update in ({"command": path}, {"argv": [path]}, {"unknown": path},
                   {"commit72": "invalid"}, {"parent71": True}, {"runtime_source": path}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_scope=dict(git_scope, **update)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, fixed_scope=dict(git_scope, git_changes=content)))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"fixed_scope": git_scope}}))
    literal_hit = {"category": "literal_tool_name_reference", "internal_target_path": path,
                   "line": 3, "not_a_runtime_import_claim": True, "path": path,
                   "scope": "recorded_source", "tool_stem": "example_tool"}
    identifier_hit = {"path": path, "line": 3, "matched_identifiers": ["example.py"],
                      "target_reference_candidates": [{"target": "scripts/helper.py", "basis": "Recorded literal target"}],
                      "row_contents_discarded": True}
    ambiguous_hit = dict(identifier_hit, target_reference_candidates=[{
        "candidates": ["scripts/helper.py", "scripts/other.py"], "basis": "Unresolved literal targets"}], fixed_HEAD="b" * 40)
    call_hit = {"path": path, "line": 3, "callee": "read_text", "matched_identifiers": ["example.py"],
                "basis": "Recorded AST call subtree", "literal_values_discarded": True}
    for row in (literal_hit, identifier_hit, ambiguous_hit, call_hit):
        for field in ("literal_name_references", "working_tree_literal_reference_sites"):
            yield JSON_REL, None, json.dumps(dict(dated, **{field: [row]}))
            for update in ({"command": path}, {"argv": [path]}, {"unknown": path},
                           {"line": True}, {"line": 0}):
                yield JSON_REL, "V-02", json.dumps(dict(dated, **{field: [dict(row, **update)]}))
            yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={field: [row]}))
        if "basis" in row:
            yield JSON_REL, "V-01", json.dumps(dict(dated, literal_name_references=[dict(row, basis=content)]))
    for update in ({"row_contents_discarded": False}, {"matched_identifiers": [path]},
                   {"target_reference_candidates": [{"target": "scripts/helper.py", "basis": "Recorded target", "command": path}]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, working_tree_literal_reference_sites=[dict(identifier_hit, **update)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, working_tree_literal_reference_sites=[dict(ambiguous_hit, fixed_HEAD="invalid")]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, Python_literal_path_call_sites=[dict(call_hit, literal_values_discarded=False)]))
    metadata_row = {"path": path, "bytes": 2, "sha256": "3" * 64}
    for role in ("registered_entry", "registered139_row", "working_file", "current", "WT"):
        yield JSON_REL, None, json.dumps(dict(dated, **{role: metadata_row}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: dict(metadata_row, command=path)}))
        yield JSON_REL, "V-01", json.dumps(dict(dated, **{role: dict(metadata_row, unknown_prose=content)}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={role: metadata_row}))
    filename_capture = {"protocol.md": {"WT": metadata_row, "HEAD": {"bytes": 2, "sha256": "3" * 64}, "fixed_equals_WT": True}}
    yield JSON_REL, None, json.dumps(dict(dated, captures=filename_capture))
    yield JSON_REL, "V-02", json.dumps(dict(dated, captures={"protocol.md": dict(filename_capture["protocol.md"], command=path)}))
    yield JSON_REL, "V-01", json.dumps(dict(dated, captures={"protocol.md": dict(filename_capture["protocol.md"], unknown_prose=content)}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"captures": filename_capture}))
    archive_registry = {"registry": metadata_row, "archive": dict(metadata_row, path="logs/source-history.tar.gz"),
                        "preserved_files": 2, "target_two_bytes_exact": True,
                        "registered_historical_status_not_current_execution_certificate": True}
    yield JSON_REL, None, json.dumps(dict(dated, registered_history=archive_registry))
    for update in ({"command": path}, {"unknown": path}, {"preserved_files": True},
                   {"registered_historical_status_not_current_execution_certificate": False},
                   {"registry": dict(metadata_row, sha256="bad")}, {"registry": dict(metadata_row, command=path)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, registered_history=dict(archive_registry, **update)))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"registered_history": archive_registry}}))
    historical_registry = {"registry": metadata_row, "archive": dict(metadata_row, path="logs/source-history.tar.gz"),
                           "registered139_count": 2, "archive_member_count": 3, "target_archive_exact": True,
                           "history_registration_does_not_certify_current_execution": True}
    yield JSON_REL, None, json.dumps(dict(dated, history=historical_registry))
    for update in ({"command": path}, {"unknown": path}, {"registered139_count": True},
                   {"archive_member_count": -1}, {"history_registration_does_not_certify_current_execution": False}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, history=dict(historical_registry, **update)))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"history": historical_registry}}))
    comparison_pin = {"expected": metadata_row["sha256"], "current": metadata_row, "equal": True,
                      "human_read_scope": "An inspected source fingerprint"}
    yield JSON_REL, None, json.dumps(dict(dated, protocol_pins={"runner_sha256": comparison_pin}))
    for update in ({"command": path}, {"unknown": path}, {"equal": False}, {"expected": "invalid"}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, protocol_pins={
            "runner_sha256": dict(comparison_pin, **update)}))
    yield JSON_REL, "V-01", json.dumps(dict(dated, protocol_pins={
        "runner_sha256": dict(comparison_pin, human_read_scope=content)}))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"protocol_pins": {"runner_sha256": comparison_pin}}}))
    relocation_scope = {"commit": "e" * 40, "parent": "f" * 40,
                        "old_path": "scripts/old/producer.py", "new_path": path,
                        "source_metadata": {"bytes": 2, "lines": 1, "sha256": hashlib.sha256(b"x\n").hexdigest()},
                        "subject": "Recorded exact source relocation"}
    yield JSON_REL, None, json.dumps(dict(dated, fixed_scope=relocation_scope))
    for update in ({"command": path}, {"unknown": path}, {"commit": "c" * 40},
                   {"old_path": "scripts/old/other.py"},
                   {"source_metadata": dict(relocation_scope["source_metadata"], sha256="0" * 64)},
                   {"source_metadata": dict(relocation_scope["source_metadata"], bytes=True)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_scope=dict(relocation_scope, **update)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, fixed_scope=dict(relocation_scope, subject=content)))
    pins = {"path": path, "observed_pins": {"fixed98": "3" * 64, "observed_head": "3" * 64,
                                          "index": "3" * 64, "working": "3" * 64}, "all_exact": True}
    yield JSON_REL, None, json.dumps(dict(dated, bounded_pin_reuse=[pins]))
    for update in ({"command": path}, {"unknown": path}, {"all_exact": False},
                   {"observed_pins": dict(pins["observed_pins"], working="bad")},
                   {"observed_pins": dict(pins["observed_pins"], command=path)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, bounded_pin_reuse=[dict(pins, **update)]))
    locations = {"f" * 40: {"scripts/old/producer.py": True, path: False},
                 "e" * 40: {"scripts/old/producer.py": False, path: True},
                 "HEAD": {"scripts/old/producer.py": False, path: True},
                 "index": {"scripts/old/producer.py": False, path: True}}
    search_receipt = {"scope": "Recorded bounded reference search", "lines": path + ":3:" + content,
                      "path_locations": locations, "retention_basis": "Preserved source-reference observation"}
    yield JSON_REL, None, json.dumps(dict(dated, reference_evidence=search_receipt))
    for update in ({"command": path}, {"unknown": path}, {"lines": path + ":0:" + content},
                   {"lines": path + ":3:" + content + "\npython " + path},
                   {"path_locations": dict(locations, **{"f" * 40: {"scripts/old/producer.py": True, path: True}})},
                   {"path_locations": dict(locations, **{"c" * 40: {"scripts/old/producer.py": False, path: False}})},
                   {"path_locations": {"HEAD": locations["HEAD"], "index": locations["index"]}}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, reference_evidence=dict(search_receipt, **update)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, reference_evidence=dict(search_receipt, retention_basis=content)))
    for parent in ("active_input", "runtime", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"reference_evidence": search_receipt, "bounded_pin_reuse": [pins]}}))
    capture_pins = {"captured_utc": "2026-10-28T00:00:00+00:00", "head": "b" * 40,
                    "head_after_capture": "b" * 40, "branch": "example-review",
                    "index_cache_metadata": {"bytes": 2, "sha256": "3" * 64},
                    "target_versions": {"fixed98": {"bytes": 2, "sha256": "3" * 64},
                                        "working": {"bytes": 2, "sha256": "3" * 64}},
                    "all_target_versions_exact": True, "source6_pin_reuse_end": [pins],
                    "all_selected_evidence_files_preserved": 1, "git_mutation_by_support": False}
    yield JSON_REL, None, json.dumps(dict(dated, temporal_observations={"end": capture_pins}))
    changed_evidence = {path: {"before": {"bytes": 2, "sha256": "3" * 64},
                               "now": {"bytes": 3, "sha256": "4" * 64}}}
    yield JSON_REL, None, json.dumps(dict(dated, temporal_observations={"end": dict(capture_pins,
        other_existing_evidence_changed_during_observation=changed_evidence)}))
    for altered in ({path: dict(changed_evidence[path], command=path)},
                    {path: {"before": changed_evidence[path]["before"], "now": changed_evidence[path]["before"]}},
                    {path: {"before": {"bytes": True, "sha256": "3" * 64}, "now": changed_evidence[path]["now"]}},
                    {path: {"before": changed_evidence[path]["before"], "now": {"bytes": 3, "sha256": "bad"}}}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, temporal_observations={"end": dict(capture_pins,
            other_existing_evidence_changed_during_observation=altered)}))
    for update in ({"command": path}, {"argv": [path]}, {"unknown": path},
                   {"captured_utc": "invalid"}, {"captured_utc": True},
                   {"head_after_capture": "c" * 40}, {"all_target_versions_exact": False},
                   {"index_cache_metadata": {"bytes": True, "sha256": "3" * 64}},
                   {"source6_pin_reuse_end": [dict(pins, command=path)]},
                   {"all_selected_evidence_files_preserved": True},
                   {"other_existing_evidence_changed_during_observation": [path, {"command": path}]},
                   {"extra_metadata": {"before": {"bytes": 2, "sha256": "3" * 64}, "command": path}}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, temporal_observations={"end": dict(capture_pins, **update)}))
    yield JSON_REL, "V-01", json.dumps(dict(dated, temporal_observations={"end": dict(capture_pins, branch=content)}))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"temporal_observations": {"end": capture_pins}}}))
    raw_reads = {path: {"bytes": 2, "physical_lines": 1, "sha256": "3" * 64,
                       "direct_complete_raw_static_read_this_task": True,
                       "strict_JSON_parse_duplicate_keys_nonfinite_rejected": True,
                       "top_keys_in_order": ["version", "inputs"]}}
    document_reads = {path: {"bytes": 2, "physical_lines": 1, "sha256": "3" * 64,
                            "direct_complete_static_read_this_task": True,
                            "historical_execution_claims_not_independently_revalidated": True}}
    for role, rows in (("protocols", raw_reads), ("documents", document_reads)):
        yield JSON_REL, None, json.dumps(dict(dated, **{role: rows}))
        for update in ({"command": path}, {"unknown": path}, {"bytes": True},
                       {"physical_lines": -1}, {"sha256": "bad"}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: {path: dict(rows[path], **update)}}))
        for parent in ("runtime", "active_input", "command", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {role: rows}}))
    for update in ({"direct_complete_raw_static_read_this_task": False},
                   {"strict_JSON_parse_duplicate_keys_nonfinite_rejected": False},
                   {"top_keys_in_order": [path]}, {"top_keys_in_order": []}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, protocols={path: dict(raw_reads[path], **update)}))
    native_source = {"path": path, "direct_whole_static_read": True,
                     "freeze": "Records immutable input metadata", "run": "Writes retained observation rows",
                     "important_separation": "The source was inspected as a historical object"}
    yield JSON_REL, None, json.dumps(dict(dated, native_inspection=native_source))
    for update in ({"command": path}, {"argv": [path]}, {"unknown": path}, {"direct_whole_static_read": False},
                   {"run": path}, {"freeze": path}, {"important_separation": path}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, native_inspection=dict(native_source, **update)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, native_inspection=dict(native_source, run=content)))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"native_inspection": native_source}}))
    fixed_meta = {"bytes": 2, "lines": 1, "sha256": hashlib.sha256(b"x\n").hexdigest(), "exists": True}
    fixed_row = {"fixed70_path": path, "parent_path": "scripts/old/producer.py", "fixed70_blob": fixed_meta,
                 "parent69_blob": fixed_meta, "saved_head_before": dict(fixed_meta, path="logs/prior-source.py", byte_equal_parent=True),
                 "saved_pending_before": dict(fixed_meta, path="logs/pending-source.py"),
                 "HEAD_start_blob": fixed_meta, "index_start_blob": fixed_meta, "working_start_file": fixed_meta,
                 "fixed70_former_path": {"exists": False}, "index_former_path": {"exists": False}, "working_former_path": {"exists": False}}
    version_end = {"working_file_unchanged_during_finalization": True, "fixed70_blob": fixed_meta,
                   "HEAD_end_blob": fixed_meta, "index_end_blob": fixed_meta, "working_end_file": fixed_meta,
                   "HEAD_index_working_all_equal_fixed70": True}
    fixed_dated = dict(dated, fixed_commit="e" * 40)
    yield JSON_REL, None, json.dumps(dict(fixed_dated, source_metadata={"example.py": fixed_row}))
    yield JSON_REL, None, json.dumps(dict(fixed_dated, capture_consistency={"end_states": {path: version_end}}))
    for update in ({"command": path}, {"unknown": path},
                   {"fixed70_blob": dict(fixed_meta, sha256="0" * 64)},
                   {"fixed70_blob": dict(fixed_meta, bytes=True)},
                   {"saved_head_before": dict(fixed_row["saved_head_before"], byte_equal_parent=False)},
                   {"fixed70_former_path": {"exists": True}}):
        yield JSON_REL, "V-02", json.dumps(dict(fixed_dated, source_metadata={"example.py": dict(fixed_row, **update)}))
    for update in ({"command": path}, {"unknown": path}, {"HEAD_index_working_all_equal_fixed70": False},
                   {"fixed70_blob": dict(fixed_meta, sha256="0" * 64)},
                   {"working_file_unchanged_during_finalization": 1}):
        yield JSON_REL, "V-02", json.dumps(dict(fixed_dated, capture_consistency={"end_states": {path: dict(version_end, **update)}}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="c" * 40, source_metadata={"example.py": fixed_row}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="c" * 40, capture_consistency={"end_states": {path: version_end}}))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(fixed_dated, **{parent: {"source_metadata": {"example.py": fixed_row}}}))
        yield JSON_REL, "V-02", json.dumps(dict(fixed_dated, **{parent: {"capture_consistency": {"end_states": {path: version_end}}}}))
    gate_log = {"path": "logs/past-gates.log", "line": 2, "last_line": 8}
    gate_tool = {"ordinal": 1, "name": "example_gate", "attempt": "recorded_run",
                 "command": "python checker.py --strict", "log": gate_log,
                 "exit_code": 1, "status": "nonzero", "child_output_preservation": "retained stdout tail",
                 "elapsed_seconds": 1.5, "timeout_seconds": 10,
                 "verdict_log": {"path": gate_log["path"], "line": 8},
                 "retained_failure_output": [{"line": 3, "text": "V-02 " + path}]}
    attempt = {"id": "recorded_run", "command": "python gates.py --strict", "process_exit_code": 1,
               "final_summary_present": True, "counts": {"tool_runs_started": 1, "exit_verdicts": 1,
                   "exit_0": 0, "nonzero": 1, "interrupted_without_verdict": 0},
               "planned_unique_tools": 1, "not_started_tools": [], "termination_reason": "completed",
               "log": gate_log["path"], "tools": [gate_tool]}
    yield JSON_REL, None, json.dumps(dict(dated, attempts=[attempt]))
    for update in ({"exit_code": True}, {"status": "exit_0"}, {"elapsed_seconds": -1},
                   {"elapsed_seconds": float("nan")}, {"timeout_seconds": 0}, {"argv": [path]},
                   {"command": "python " + path}, {"unknown": path},
                   {"log": dict(gate_log, line=True)},
                   {"verdict_log": {"path": "logs/another.log", "line": 8}},
                   {"retained_failure_output": [{"line": 9, "text": path}]},
                   {"retained_failure_output": [{"line": 3, "text": path, "command": path}]},
                   {"retained_failure_output": [{"line": 3, "text": path}, {"line": 3, "text": path}]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, attempts=[dict(attempt, tools=[dict(gate_tool, **update)])]))
    for update in ({"counts": dict(attempt["counts"], nonzero=0)}, {"command": path},
                   {"unknown": path}, {"id": "another_run"}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, attempts=[dict(attempt, **update)]))
    advisory = {"gate": "example_gate", "warning_category": "observed_literal_occurrence",
                "affected_file_count": 1, "occurrence_count": 1,
                "affected_files": [{"path": path, "occurrences": [{"line": 3, "secret_name": "EXAMPLE_NAME"}]}],
                "classification_scope": "Observed locations", "values_included": False, "gate_exit_code": 0,
                "native_child_strict_flag_present": False, "evidence": gate_log,
                "retrieval_method": "Recorded lexical census"}
    advisory_summary = {"gate": "another_gate", "exit_code": 0, "reported_suspects": 2,
                        "reason": "Recorded heuristic census", "evidence": gate_log}
    yield JSON_REL, None, json.dumps(dict(dated, advisories=[advisory, advisory_summary]))
    for update in ({"command": path}, {"unknown": path}, {"values_included": True},
                   {"occurrence_count": 2}, {"affected_file_count": True}, {"gate_exit_code": True},
                   {"affected_files": [{"path": path, "occurrences": [{"line": True, "secret_name": "EXAMPLE_NAME"}]}]},
                   {"affected_files": [{"path": path, "occurrences": [{"line": 3, "secret_name": path}]}]},
                   {"affected_files": [{"path": path, "occurrences": [{"line": 3, "secret_name": "EXAMPLE_NAME", "command": path}]}]}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, advisories=[dict(advisory, **update)]))
    for field in ("retrieval_method", "classification_scope"):
        yield JSON_REL, "V-01", json.dumps(dict(dated, advisories=[dict(advisory, **{field: content})]))
    for update in ({"command": path}, {"unknown": path}, {"reported_suspects": True, "reason": path}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, advisories=[dict(advisory_summary, **update)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, advisories=[dict(advisory_summary, reason=content)]))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: {"attempts": [attempt], "advisories": [advisory]}}))
    grep = {"fixed_tree": "a" * 40, "terms": ["protocol"],
            "matches": ["a" * 40 + ":" + path + ":12:" + content]}
    yield JSON_REL, None, json.dumps(dict(dated, reference_search=grep))
    yield JSON_REL, "V-03", json.dumps(dict(dated, reference_search=dict(grep, fixed_tree="b" * 40)))
    yield JSON_REL, "V-03", json.dumps(dict(dated, command=grep))
    consumers = [{"path": path, "line": 12, "reference_category": "observed invocation"}]
    yield JSON_REL, None, json.dumps(dict(dated, execution_consumers_followup=consumers))
    yield JSON_REL, None, json.dumps(dict(dated, consumers_and_preservation={"active_cli": consumers}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_cli=consumers))
    yield JSON_REL, "V-02", json.dumps(dict(dated, execution_consumers_followup=[dict(consumers[0], line=0)]))
    yield JSON_REL, None, json.dumps(dict(dated, purpose="Read-only metadata for KDD/WWW sources."))
    yield JSON_REL, None, json.dumps(dict(dated, limitations=["KDD/WWW source bytes unchanged."]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, purpose=content))
    yield JSON_REL, "V-01", json.dumps(dict(dated, limitations=[content]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, unknown_prose="Read-only metadata for KDD/WWW sources."))
    yield JSON_REL, "V-02", json.dumps(dict(dated, purpose="Observed KDD file " + path))
    yield JSON_REL, "V-01", json.dumps({"runtime": dict(dated, limitations=["KDD/WWW source bytes unchanged."])} )
    retention = {"status": "complete", "push_performed": False, "removed_files": 1,
                 "head": "4" * 40, "whole_index_sha256": "5" * 64,
                 "action": "observed cleanup", "review": "reviewed source identity",
                 "completed_utc": "2026-10-28T00:00:00+00:00", "retained_evidence": {path: "6" * 64}}
    yield JSON_REL, None, json.dumps(retention)
    yield JSON_REL, "V-02", json.dumps(dict(retention, command=path))
    yield JSON_REL, "V-02", json.dumps({"runtime": retention})
    event = {"status": "complete", "removed_files": 1, "push_performed": False,
             "completed_utc": "2026-10-28T00:00:00+00:00", "removed_paths": ["logs/old.json"],
             "source": path, "source_sha256": "6" * 64}
    yield JSON_REL, None, json.dumps(event)
    yield JSON_REL, "V-02", json.dumps(dict(event, command=path))
    yield JSON_REL, "V-01", json.dumps(dict(event, unknown_prose=content))
    yield JSON_REL, "V-02", json.dumps(dict(event, status="pending"))
    yield JSON_REL, "V-02", json.dumps(dict(event, removed_files=2))
    yield JSON_REL, "V-02", json.dumps(dict(event, removed_files=2, removed_paths=["logs/old.json"] * 2))
    removal_row = {"path": "logs/old.json", "bytes": 42, "sha256": "3" * 64, "source": path,
                   "fixed_git_path": path, "fixed_git_commit": "a" * 40}
    yield JSON_REL, None, json.dumps(dict(event, rows=[removal_row]))
    yield JSON_REL, "V-02", json.dumps(dict(event, rows=[dict(removal_row, command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(event, rows=[dict(removal_row, sha256="invalid")]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery={"rows": [removal_row]}))
    yield JSON_REL, "V-02", json.dumps({"runtime": dict(event, rows=[removal_row])})
    yield JSON_REL, "V-02", json.dumps(dict(event, completed_utc="invalid"))
    yield JSON_REL, "V-02", json.dumps({"runtime": event})
    classes = {"new_or_modified_moved_blob": 1, "same_path_modified": 0,
               "exact_original_blob_added_or_moved": 0, "original_path_removed": 0}
    git_record = {"base_commit": "44aa2736", "index_sha256": "1" * 64,
                  "content_validation": "observed index classification", "counts": classes,
                  "index_worktree_differing_paths": [], "entries": [
                      {"classification": "new_or_modified_moved_blob", "index_oid": "2" * 40,
                       "mode": "100644", "original_identical_paths": [],
                       "path": "docs/publication/paper/absorbed_sot_protocol.py"}]}
    yield JSON_REL, None, json.dumps(git_record)
    yield JSON_REL, "V-02", json.dumps(dict(git_record, command=path))
    poisoned = json.loads(json.dumps(git_record))
    poisoned["entries"][0]["path"] = path
    poisoned["counts"]["new_or_modified_moved_blob"] = 0
    yield JSON_REL, "V-02", json.dumps(poisoned)
    poisoned["counts"]["new_or_modified_moved_blob"] = 1
    poisoned["entries"][0]["mode"] = "not-a-mode"
    yield JSON_REL, "V-02", json.dumps(poisoned)
    poisoned["entries"][0]["mode"] = "100644"
    poisoned["entries"][0]["path"] = "../" + path
    yield JSON_REL, "V-02", json.dumps(poisoned)
    yield JSON_REL, "V-02", json.dumps({"runtime": git_record})
    receipt = {"head_before": "a" * 40, "unrelated_index_sha256_before": "b" * 64,
               "selected_paths": [path], "source_sha256_before_commit": {path: "c" * 64}}
    yield JSON_REL, None, json.dumps(receipt)
    yield JSON_REL, "V-02", json.dumps(dict(receipt, command=path))
    yield JSON_REL, "V-01", json.dumps(dict(receipt, unknown_prose=content))
    yield JSON_REL, "V-02", json.dumps(dict(receipt, head_before="invalid"))
    yield JSON_REL, "V-02", json.dumps(dict(receipt, unrelated_index_sha256_before="invalid"))
    yield JSON_REL, "V-02", json.dumps({"runtime": receipt})
    changes = {"main_not_executed": True, "scientific_outputs_not_regenerated": True,
               "files": [{"path": path, "before_sha256": "a" * 64, "after_sha256": "b" * 64}]}
    yield JSON_REL, None, json.dumps(changes)
    yield JSON_REL, "V-02", json.dumps(dict(changes, command=path))
    yield JSON_REL, "V-02", json.dumps(dict(changes, main_not_executed=False))
    poisoned = json.loads(json.dumps(changes));poisoned["files"][0]["after_sha256"] = "invalid"
    yield JSON_REL, "V-02", json.dumps(poisoned)
    yield JSON_REL, "V-02", json.dumps({"active_inputs": changes})
    original = {"path": path, "bytes": 3, "sha256": "a" * 64}
    yield JSON_REL, None, json.dumps(dict(dated, registered_original=original))
    yield JSON_REL, "V-02", json.dumps(dict(dated, registered_original=dict(original, command=path)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, registered_original=dict(original, unknown_prose=content)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, registered_original=dict(original, sha256="invalid")))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_original=original))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"registered_original": original}))
    version_digest = hashlib.sha256(b"x\n").hexdigest()
    version_meta = {"exists": True, "bytes": 2, "lines": 1, "sha256": version_digest}
    byte_meta = {"bytes": 2, "lines": 1, "sha256": version_digest}
    file_census = {"working_file": dict(byte_meta, path=path), "exact_bytes_match_fixed_head_original": True,
                   "declared_counts": {"items": 2}, "structural_census": {"records": 2, "by_group": {"A": 2}},
                   "provenance": "Recorded file structure with a fixed Git byte identity"}
    yield JSON_REL, None, json.dumps(dict(dated, fixed_commit="b" * 40, payload_choice=file_census))
    for update in ({"command": path}, {"unknown": path}, {"exact_bytes_match_fixed_head_original": False},
                   {"declared_counts": {"items": True}}, {"structural_census": {"records": -1}},
                   {"working_file": dict(byte_meta, path=path, sha256="0" * 64)}):
        yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="b" * 40, payload_choice=dict(file_census, **update)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, fixed_commit="b" * 40,
        payload_choice=dict(file_census, provenance=content)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="c" * 40, payload_choice=file_census))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="b" * 40, **{parent: {"payload_choice": file_census}}))
    comparison = {"path": path, "fixed_after_commit": byte_meta, "root_before_snapshot": byte_meta}
    for commit_field in ("fixed_commit", "fixed_after_commit"):
        envelope = dict(dated, **{commit_field: "b" * 40, "payload_choice": comparison})
        yield JSON_REL, None, json.dumps(envelope)
        yield JSON_REL, None, json.dumps(dict(envelope, payload_choice=[comparison]))
        for update in ({"command": path}, {"argv": [path]}, {"unknown": path},
                       {"active_input": path}, {"method": path}):
            yield JSON_REL, "V-02", json.dumps(dict(envelope, payload_choice=dict(comparison, **update)))
        yield JSON_REL, "V-01", json.dumps(dict(envelope, payload_choice=dict(comparison, interpretation=content)))
        for fixed in (dict(byte_meta, sha256="0" * 64), dict(byte_meta, bytes=True),
                      dict(byte_meta, lines=99), {"exists": False, "bytes": None, "lines": None, "sha256": None}):
            yield JSON_REL, "V-02", json.dumps(dict(envelope, payload_choice=dict(comparison, fixed_after_commit=fixed)))
        for parent in ("runtime", "active_input", "command", "method", "mystery"):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{commit_field: "b" * 40,
                parent: {"payload_choice": comparison}}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="c" * 40, payload_choice=comparison))
    yield JSON_REL, "V-02", json.dumps(dict(dated, payload_choice=comparison))
    absent_comparison = dict(comparison, fixed_after_commit={
        "exists": False, "bytes": None, "lines": None, "sha256": None})
    yield JSON_REL, None, json.dumps(dict(dated, fixed_commit="d" * 40, payload_choice=absent_comparison))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_commit="c" * 40, payload_choice=absent_comparison))
    for role in ("observations", "captured"):
        yield JSON_REL, None, json.dumps(dict(dated, **{role: dict(version_meta, spec="b" * 40 + ":" + path)}))
        yield JSON_REL, None, json.dumps(dict(dated, **{role: {"spec": "d" * 40 + ":" + path, "exists": False}}))
        for row in (dict(version_meta, spec="c" * 40 + ":" + path),
                    dict(version_meta, spec="b" * 40 + ":" + path, sha256="0" * 64),
                    dict(version_meta, spec=":" + path),
                    {"spec": "c" * 40 + ":" + path, "exists": False},
                    {"spec": "b" * 40 + ":" + path, "exists": False},
                    {"spec": ":" + path, "exists": False}):
            yield JSON_REL, "V-02", json.dumps(dict(dated, **{role: row}))
    revisions = {"fixed_new": dict(version_meta, spec="b" * 40 + ":" + path, equal_fixed_bytes=True),
                 "index_new": dict(version_meta, spec=":" + path, equal_fixed_bytes=True),
                 "working_new": dict(version_meta, path=path, equal_fixed_bytes=True)}
    yield JSON_REL, None, json.dumps(dict(dated, target_versions=revisions))
    for field, update in (("spec", "not-a-commit:" + path), ("bytes", True),
                          ("equal_fixed_bytes", False), ("command", path)):
        altered = dict(revisions, index_new=dict(revisions["index_new"], **{field: update}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, target_versions=altered))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input={"target_versions": revisions}))
    altered = {key: dict(row, sha256="0" * 64) for key, row in revisions.items()}
    yield JSON_REL, "V-02", json.dumps(dict(dated, target_versions=altered))
    altered = dict(revisions, fixed_new=dict(revisions["fixed_new"], spec="c" * 40 + ":" + path))
    yield JSON_REL, "V-02", json.dumps(dict(dated, target_versions=altered))
    prior = {"fixed96": dict(version_meta, spec="b" * 40 + ":" + path, equals_prior_whole_review_sha=True),
             "index": dict(version_meta, spec=":" + path, equals_prior_whole_review_sha=True),
             "working": dict(version_meta, equals_prior_whole_review_sha=True)}
    yield JSON_REL, None, json.dumps(dict(dated, expected_sha256=version_digest, states=prior))
    yield JSON_REL, "V-02", json.dumps(dict(dated, expected_sha256="c" * 64, states=prior))
    selected = {"captured_head": "b" * 40, "states": {name: {"bytes": 2, "sha256": version_digest}
                for name in ("head", "index", "working")}, "all_selected_bytes_equal": True,
                "expected_sha256": version_digest}
    yield JSON_REL, None, json.dumps(dict(dated, selected_HEAD_index_working={path: selected}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, selected_HEAD_index_working={
        path: dict(selected, all_selected_bytes_equal=False)}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input={"selected_HEAD_index_working": {path: selected}}))
    git_selection = {"head_before": "a" * 40, "commit": "b" * 40,
                     "selected_paths": [path, path.rsplit("/", 1)[0] + "/README.md"],
                     "actual_removed_selected_paths": [], "artifact_preexisting_untracked": [path],
                     "root_source_metadata": {path.rsplit("/", 1)[1]: {
                         "bytes": 2, "lines": 1, "sha256": version_digest}}}
    yield JSON_REL, None, json.dumps(dict(dated, recorded_metadata=git_selection))
    prior_selection = {key: child for key, child in git_selection.items() if key != "commit"}
    yield JSON_REL, None, json.dumps(dict(dated, fixed_commit="b" * 40, recorded_metadata=prior_selection))
    yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_metadata=prior_selection))
    for field, change in (("head_before", "c" * 40), ("commit", "c" * 40), ("commit", {}),
                          ("selected_paths", [path]), ("actual_removed_selected_paths", [path]),
                          ("artifact_preexisting_untracked", [path, path]), ("root_source_metadata", {})):
        yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_metadata=dict(git_selection, **{field: change})))
    altered = dict(git_selection, root_source_metadata={path.rsplit("/", 1)[1]: {
        "bytes": 2, "lines": 1, "sha256": "0" * 64}})
    yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_metadata=altered))
    yield JSON_REL, "V-02", json.dumps(dict(dated, recorded_metadata=dict(git_selection, command=path)))
    yield JSON_REL, "V-01", json.dumps(dict(dated, recorded_metadata=dict(git_selection, unknown_prose=content)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_input={"recorded_metadata": git_selection}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"recorded_metadata": git_selection}))
    inherited_selection = {key: child for key, child in git_selection.items()
                           if key not in {"root_source_metadata", "actual_removed_selected_paths", "commit"}}
    inherited_inventory = {path: {"fixed": byte_meta, "working_tree": byte_meta}}
    inherited_review = dict(dated, fixed_commit="b" * 40, sources=inherited_inventory,
                            proofs={"relevant_metadata": inherited_selection})
    yield JSON_REL, None, json.dumps(inherited_review)
    yield JSON_REL, None, json.dumps(dict(inherited_review, proofs={
        "relevant_metadata": dict(inherited_selection, actual_removed_selected_paths=[])}))
    for update in ({"artifact_preexisting_untracked": [path, path]},
                   {"selected_paths": [path]}, {"actual_removed_selected_paths": [path]},
                   {"root_source_metadata": {}}, {"head_before": "c" * 40}, {"commit": "c" * 40}):
        yield JSON_REL, "V-02", json.dumps(dict(inherited_review, proofs={
            "relevant_metadata": dict(inherited_selection, **update)}))
    for metadata in (dict(byte_meta, sha256="0" * 64), dict(byte_meta, bytes=True), dict(byte_meta, lines=99)):
        yield JSON_REL, "V-02", json.dumps(dict(inherited_review, sources={path: {"fixed": metadata}}))
    yield JSON_REL, "V-02", json.dumps(dict(inherited_review, fixed_commit="c" * 40))
    yield JSON_REL, "V-02", json.dumps(dict(inherited_review, sources={"scripts/other.py": {"fixed": byte_meta}}))
    for field in ("command", "argv", "unknown", "active_input", "method"):
        yield JSON_REL, "V-02", json.dumps(dict(inherited_review, **{field: path}))
        yield JSON_REL, "V-02", json.dumps(dict(inherited_review, proofs={
            "relevant_metadata": dict(inherited_selection, **{field: path})}))
        yield JSON_REL, "V-02", json.dumps(dict(inherited_review, sources={
            path: dict(inherited_inventory[path], **{field: path})}))
    yield JSON_REL, "V-01", json.dumps(dict(inherited_review, sources={
        path: dict(inherited_inventory[path], description=content)}))
    for parent in ("runtime", "active_input", "command", "method", "mystery"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{parent: inherited_review}))
    relocation_selection = {"head_before": "f" * 40, "selected_paths": ["scripts/old/producer.py", path],
                            "artifact_preexisting_untracked": [path]}
    relocation_review = dict(inherited_review, fixed_commit="e" * 40,
                             proofs={"relevant_metadata": relocation_selection})
    yield JSON_REL, "V-02", json.dumps(relocation_review)
    yield JSON_REL, None, json.dumps(dict(relocation_review, proofs={"relevant_metadata": dict(
        relocation_selection, actual_removed_selected_paths=["scripts/old/producer.py"])}))
    patch = "--- " + path + "\n+++ " + path + "\n@@ -1 +1 @@\n-" + content + "\n+replacement\n"
    yield JSON_REL, None, json.dumps(dict(dated, source_diff=patch))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_diff=patch.replace("@@ -1 +1 @@", "@@ -1,2 +1 @@")))
    yield JSON_REL, "V-02", json.dumps(dict(dated, unknown=patch))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command_diff=patch))
    yield JSON_REL, None, json.dumps({"/workspace/" + path: "a" * 64})
    yield JSON_REL, "V-02", json.dumps({"active_inputs": {"/workspace/" + path: "a" * 64}})
    fixed_lines = ["a" * 40 + ":" + path + ":12:" + content]
    yield JSON_REL, None, json.dumps(dict(dated, references={"fixed84_hits": fixed_lines}))
    yield JSON_REL, "V-03", json.dumps(dict(dated, references={"fixed84_hits": [fixed_lines[0].replace(":12:", ":0:")]}))
    yield JSON_REL, "V-03", json.dumps(dict(dated, command={"fixed84_hits": fixed_lines}))
    yield JSON_REL, None, json.dumps(dict(dated, bounded_search={"working_tree_matches": [path + ":12:" + content]}))
    yield JSON_REL, None, json.dumps(dict(dated, paths_resolved={"OUT": "/work/" + path}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"paths_resolved": {"OUT": path}}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, paths_resolved={"command": path}))
    yield JSON_REL, None, json.dumps(dict(dated, consumer_sha256={path: "c" * 64}))
    yield JSON_REL, None, json.dumps(dict(dated, input_file_sha256={path: "c" * 64}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_inputs_sha256={path: "c" * 64}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, input_file_sha256={path: "invalid"}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"input_file_sha256": {path: "c" * 64}}))
    yield JSON_REL, None, json.dumps(dict(dated, relocations={"old/protocol.md": path}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command={"relocations": {"old/protocol.md": path}}))
    yield JSON_REL, None, json.dumps(dict(dated, complete_source_changes={"build_protocol.py": patch}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, complete_source_changes={"build_protocol.py": path}))
    yield JSON_REL, None, json.dumps({"consumer_sha256": {path: "a" * 64}})
    yield JSON_REL, None, json.dumps({"whole_inputs_sha256": {path: "a" * 64}})
    yield JSON_REL, "V-02", json.dumps({"active_inputs_sha256": {path: "a" * 64}})
    yield JSON_REL, "V-02", json.dumps({"runtime": {"consumer_sha256": {path: "a" * 64}}})
    source_run = {"source": path, "source_sha256": "a" * 64, "fixture_sha256": "b" * 64,
                  "exit_code": 0, "log_lines": 10}
    yield JSON_REL, None, json.dumps(source_run)
    yield JSON_REL, "V-02", json.dumps(dict(source_run, command=path))
    yield JSON_REL, "V-02", json.dumps(dict(source_run, source_sha256="invalid"))
    yield JSON_REL, "V-02", json.dumps({"runtime": source_run})
    yield JSON_REL, None, json.dumps({"files": {path: {"bytes": 42, "sha256": "a" * 64}}})
    yield JSON_REL, "V-02", json.dumps({"files": {path: {"bytes": 42, "sha256": "a" * 64, "command": path}}})
    yield JSON_REL, "V-02", json.dumps({"active_inputs": {"files": {path: {"bytes": 42, "sha256": "a" * 64}}}})
    recorded = {"files": {"stdout": {"path": "logs/out.txt", "bytes": 0, "sha256": "a" * 64}},
                "recorded_argv": ["python3", path], "recorded_returncode": 0}
    yield JSON_REL, None, json.dumps(dict(dated, stored_execution=recorded))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=recorded))
    yield JSON_REL, "V-02", json.dumps(dict(dated, stored_execution=dict(recorded, recorded_returncode="invalid")))
    yield JSON_REL, "V-02", json.dumps(dict(dated, current_runner_relationship={"source": path, "protocol": path}))
    yield JSON_REL, None, json.dumps(dict(dated, source_relationship={"source": path, "protocol": path}))
    for prefix in ("runtime", "build", "method", "authority", "mystery", "next_stage", "active", "cwd", "workdir", "working_directory"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{prefix + "_relationship": {"producer": path, "consumer": path}}))
    hash_inventory = {path: "c" * 64, "pyproject.toml": "d" * 64,
                      "/external/retained-source.json": "e" * 64}
    yield JSON_REL, None, json.dumps(dict(dated, source_sha256_before=hash_inventory))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_sha256_before=dict(hash_inventory, command=path)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_sha256_before=dict(hash_inventory, unknown_prose=content)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_sha256_before={path: "invalid", "pyproject.toml": "d" * 64}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, current_runner_relationship={"command": path}))
    for directory_role in ("cwd", "workdir", "working_directory"):
        yield JSON_REL, "V-02", json.dumps({directory_role: dict(dated, files=[{"path": path, "lines": 10, "bytes": 42, "sha256": "3" * 64}])})
    for alias in ("next_call_args", "argv", "args", "call_args", "tool", "module", "entrypoint", "recipe", "next_stage"):
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{alias: [path]}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, **{alias: path}))
    undated = {"scope": "Independent read-only static source inspection", "sources": {path: {"bytes": 42, "sha256": "a" * 64}}}
    yield JSON_REL, None, json.dumps(undated)
    yield JSON_REL, "V-02", json.dumps(dict(undated, timestamp="invalid"))
    yield JSON_REL, "V-02", json.dumps(dict(undated, scope="Current active method definition"))
    yield JSON_REL, "V-02", json.dumps(dict(undated, command=path))
    yield JSON_REL, "V-02", json.dumps({"runtime": undated})
    git_patch = "diff --git a/" + path + " b/" + path + "\nindex abcd1234..dcba1234 100644\n" + patch
    yield JSON_REL, None, json.dumps(dict(dated, source_diff=git_patch))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command=git_patch))
    yield JSON_REL, "V-02", json.dumps(dict(dated, source_diff=git_patch.replace("index abcd1234..dcba1234", "index invalid")))
    located = {"path": path, "line": 12, "text": content}
    yield JSON_REL, None, json.dumps(dict(dated, references=[located]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, references=[dict(located,line=0)]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, unknown=located))
    yield JSON_REL, "V-01", json.dumps(dict(dated, command=located))
    retained = {"exit_code": 1, "log": {"path": "logs/gate.log", "line": 3, "last_line": 20},
                "retained_failure_output": [{"line": 12, "text": content}]}
    yield JSON_REL, None, json.dumps(dict(dated, attempts=[retained]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, attempts=[dict(retained, exit_code="invalid")]))
    poisoned = json.loads(json.dumps(retained));poisoned["retained_failure_output"][0]["line"] = 30
    yield JSON_REL, "V-01", json.dumps(dict(dated, attempts=[poisoned]))
    yield JSON_REL, "V-01", json.dumps(dict(dated, runtime=retained))
    locator = "§9.2.5.1 web text around L4928 (P96); §9.2.6.2 around L5116 (P100); §9.3.4, Rel-15 V15.4.0"
    yield JSON_REL, None, json.dumps({"locator": locator}, ensure_ascii=False)
    yield MD_REL, None, locator
    yield JSON_REL, "V-03", json.dumps({"locator": locator + "; protocol is P7 L332"}, ensure_ascii=False)
    yield MD_REL, "V-03", locator + "; patent P7 defines the method."
    yield JSON_REL, "V-03", json.dumps({"locator": "P7 L332 web text"})
    bindings = {"protocol.json": {"current": {"path": path, "bytes": 42, "sha256": "a" * 64},
                                  "selection_pin_exact": True, "previous_whole_direct_read": "Observed prior source read"}}
    yield JSON_REL, None, json.dumps(dict(dated, protocol_selection_bindings=bindings))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_protocol_bindings=bindings))
    broken = json.loads(json.dumps(bindings));broken["protocol.json"]["selection_pin_exact"] = False
    yield JSON_REL, "V-02", json.dumps(dict(dated, protocol_selection_bindings=broken))
    yield JSON_REL, "V-02", json.dumps(dict(dated, protocol_selection_bindings=dict(bindings, command=path)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"protocol_selection_bindings": bindings}))
    coverage = {"whole_current_source_read": True, "new_scientific_execution": False,
                "builder_direct_whole_static_read": {"path": path, "bytes": 42, "sha256": "a" * 64}}
    yield JSON_REL, None, json.dumps(dict(dated, scope=coverage))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=dict(coverage, command=path)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=dict(coverage, active_protocol={"source": path})))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=dict(coverage, inputs=[path])))
    yield JSON_REL, None, json.dumps(dict(dated, scope=dict(coverage, inputs="Recorded inputs were not executed.")))
    observed_inputs = {"metadata": {path: {"bytes": 42, "sha256": "a" * 64}}}
    yield JSON_REL, None, json.dumps(dict(dated, cross_record_comparison_inputs=observed_inputs))
    yield JSON_REL, "V-02", json.dumps(dict(dated, cross_record_comparison_inputs=dict(observed_inputs, command=path)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_comparison_inputs=observed_inputs))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"cross_record_comparison_inputs": observed_inputs}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, cross_record_comparison_inputs={"metadata": {path: {"bytes": 42, "sha256": "invalid"}}}))
    yield JSON_REL, None, json.dumps(dict(dated, root_evidence_scope={"files": dated["files"]}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, active_evidence_scope={"files": dated["files"]}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, root_evidence_scope={"files": dated["files"], "command": path}))
    parsed = {"whole_inputs": {path: {"bytes": 42, "sha256": "a" * 64}}}
    yield JSON_REL, None, json.dumps(dict(dated, strict_parse_method=parsed))
    yield JSON_REL, "V-02", json.dumps(dict(dated, method=parsed))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=parsed))
    yield JSON_REL, "V-02", json.dumps(dict(dated, strict_parse_method=dict(parsed, command=path)))
    fixed_scope = {"fixed_commit": "a" * 40, "parent_commit": "b" * 40,
                   "actual_target": path, "forbidden_execution_performed": False}
    yield JSON_REL, None, json.dumps(dict(dated, scope=fixed_scope))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=dict(fixed_scope, forbidden_execution_performed=True)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, scope=dict(fixed_scope, command=path)))
    yield JSON_REL, None, json.dumps(dict(dated, rename_name_status="R100\\told/protocol.md\\t" + path))
    yield JSON_REL, "V-02", json.dumps(dict(dated, rename_name_status="R100\\t" + path))
    for terminal in ("\n", "\\n", ""):
        yield JSON_REL, None, json.dumps(dict(dated, rename_name_status="R098\told/protocol.md\t" + path + terminal))
    yield JSON_REL, "V-02", json.dumps(dict(dated, rename_name_status="R101\told/protocol.md\t" + path))
    yield JSON_REL, "V-02", json.dumps(dict(dated, rename_name_status="R098\t" + path))
    yield JSON_REL, "V-02", json.dumps(dict(dated, rename_name_status="R098\told/protocol.md\t" + path + "\n\n"))
    for entry in ("100644 blob " + "a" * 40 + "\t" + path,
                  "100755 " + "a" * 40 + " 0\t" + path):
        yield JSON_REL, None, json.dumps(dict(dated, fixed_tree_entries=[entry]))
        yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"fixed_tree_entries": [entry]}))
        yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_tree_entries=[entry.replace("a" * 40, "invalid")]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, fixed_tree_entries=["040000 blob " + "a" * 40 + "\t" + path]))
    absent = {"spec": "d" * 40 + ":" + path, "exists": False}
    yield JSON_REL, None, json.dumps(dict(dated, parent_version=absent))
    yield JSON_REL, "V-02", json.dumps(dict(dated, parent_version=dict(absent, exists=True)))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime=absent))
    yield JSON_REL, "V-02", json.dumps(dict(dated, parent_version=dict(absent, spec="invalid:" + path)))
    yield JSON_REL, None, json.dumps(dict(dated, index_observation={"selector": ":" + path}))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command={"selector": ":" + path}))
    labeled_patch = patch.replace("--- " + path, "--- " + "a" * 40 + ":" + path).replace("+++ " + path, "+++ current:" + path)
    yield JSON_REL, None, json.dumps(dict(dated, source_diff=labeled_patch))
    yield JSON_REL, "V-02", json.dumps(dict(dated, command_diff=labeled_patch))
    yield JSON_REL, None, json.dumps(dict(dated, documentation_and_comment_refs=[path + ":12:" + content]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, documentation_and_comment_refs=[path + ":0:" + content]))
    moved = {"old": "old/protocol.md", "new": path, "bytes": 42,
             "sha256": "a" * 64, "entire_bytes_preserved": True}
    yield JSON_REL, None, json.dumps({"files": [moved]})
    yield JSON_REL, "V-02", json.dumps({"files": [dict(moved, entire_bytes_preserved=False)]})
    yield JSON_REL, "V-02", json.dumps({"files": [dict(moved, sha256="invalid")]})
    yield JSON_REL, "V-02", json.dumps({"runtime": {"files": [moved]}})
    identical_move = dict(moved);identical_move["identical"] = identical_move.pop("entire_bytes_preserved")
    yield JSON_REL, None, json.dumps({"files": [identical_move]})
    yield JSON_REL, "V-02", json.dumps({"files": [dict(identical_move, identical=False)]})
    yield JSON_REL, "V-02", json.dumps({"files": [dict(identical_move, command=path)]})
    inspection = {"source": path, "previous_sha256": "a" * 64,
                  "current_sha256": "b" * 64, "original_full_314_lines_read": True}
    yield JSON_REL, None, json.dumps(inspection)
    yield JSON_REL, "V-02", json.dumps(dict(inspection, original_full_314_lines_read=False))
    yield JSON_REL, "V-02", json.dumps(dict(inspection, current_sha256="invalid"))
    yield JSON_REL, "V-02", json.dumps(dict(inspection, command=path))
    yield JSON_REL, "V-02", json.dumps({"runtime": inspection})
    serialization = {"source": path, "source_sha256": "a" * 64,
                     "source_lines": 10, "source_bytes": 42,
                     "presentation": "logs/review.jsonl", "presentation_sha256": "b" * 64,
                     "presentation_lines": 10, "presentation_bytes": 42,
                     "observed_HEAD": "c" * 40, "project_function_execution": 0,
                     "exact_ordered_type_value_reconstruction_twice": True}
    yield JSON_REL, None, json.dumps(serialization)
    yield JSON_REL, "V-02", json.dumps(dict(serialization, project_function_execution=1))
    yield JSON_REL, "V-02", json.dumps(dict(serialization, exact_ordered_type_value_reconstruction_twice=False))
    yield JSON_REL, "V-02", json.dumps(dict(serialization, presentation_sha256="invalid"))
    yield JSON_REL, "V-02", json.dumps(dict(serialization, command=path))
    yield JSON_REL, "V-02", json.dumps({"runtime": serialization})
    source_alias = {"source_path": path, "sha256": "a" * 64}
    yield JSON_REL, None, json.dumps({"source_review": source_alias})
    yield JSON_REL, "V-02", json.dumps({"source_review": dict(source_alias, sha256="invalid")})
    yield JSON_REL, "V-02", json.dumps(dict(dated, mystery=source_alias))
    serial = {"source": path, "source_sha256": "a" * 64,
              "no_main_import_query_or_database_execution": True, "compiled_function_only": "serialize"}
    yield JSON_REL, None, json.dumps(serial)
    yield JSON_REL, "V-02", json.dumps(dict(serial, no_main_import_query_or_database_execution=False))
    yield JSON_REL, "V-02", json.dumps(dict(serial, command=path))
    checks = [{"name": "whole_source_pin_" + path, "match": True}]
    yield JSON_REL, None, json.dumps(dict(dated, main_check_name_and_result_list=checks))
    yield JSON_REL, "V-02", json.dumps(dict(dated, main_check_name_and_result_list=[dict(checks[0], match="true")]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, main_check_name_and_result_list=[dict(checks[0], command=path)]))
    yield JSON_REL, "V-02", json.dumps(dict(dated, runtime={"main_check_name_and_result_list": checks}))
    fixture = (
        "class Cases(unittest.TestCase):\n"
        " def setUp(self):\n"
        "  self.tmp = tempfile.TemporaryDirectory()\n"
        "  self.root = Path(self.tmp.name) / 'source'\n"
        " def put(self, path, value=''):\n"
        "  p = self.root / path\n"
        "  p.parent.mkdir(parents=True, exist_ok=True)\n"
        "  p.write_text(value)\n"
        "  return p\n"
        " def test_case(self):\n")
    body = "  self.put(" + repr(path) + ", " + repr(content) + ")\n"
    yield PY_REL, None, fixture + body
    yield PY_REL, None, fixture.replace("def put(self, path, value=''):", "def put(self, path: str, value: str='') -> Path:") + body
    yield PY_REL, None, (fixture + body + " def test_other(self):\n  original_open = Path.open\n"
                        "  with patch.object(Path, 'open', original_open):\n   pass\n")
    yield PY_REL, "V-02", fixture + body + "  run(" + repr(path) + ")\n"
    yield PY_REL, "V-02", fixture + "  value = " + repr(path) + "\n  self.put(value)\n  run(value)\n"
    for sink in ("run([value])", "alias = value\n  run(alias)", "run(path=value)",
                 "run('python ' + value)", "self.assertTrue(run(value))"):
        yield PY_REL, "V-02", fixture + "  value = " + repr(path) + "\n  self.put(value)\n  " + sink + "\n"
    yield PY_REL, "V-02", fixture + body + "  self.assertTrue(run(" + repr(path) + "))\n"
    loop = "  values = [" + repr(path) + "]\n  for p in values:\n   self.put(p)\n"
    yield PY_REL, None, fixture + loop + "  self.assertFalse(any(p.startswith('other/') for p in ['x']))\n"
    yield PY_REL, "V-02", fixture + loop + "  run(p)\n"
    yield PY_REL, "V-02", fixture.replace("unittest.TestCase", "object") + body
    yield PY_REL, "V-02", fixture.replace("tempfile.TemporaryDirectory()", "runtime_root()") + body
    yield PY_REL, "V-02", fixture.replace("p.write_text(value)", "run(value)") + body
    yield PY_REL, "V-02", fixture + "  self.root = Path('/runtime')\n" + body
    yield PY_REL, "V-02", fixture + "  self.root: Path = Path('/runtime')\n" + body
    yield PY_REL, "V-02", fixture + "  self.put = run\n" + body
    yield PY_REL, "V-02", fixture + "  self.put: object = run\n" + body
    yield PY_REL, "V-02", fixture + "  del self.put\n" + body
    for mutation in ("setattr(self, 'put', run)", "delattr(self, 'put')", "self.__dict__['put'] = run",
                     "del self.__dict__['root']", "setattr(self, 'root', Path('/runtime'))"):
        yield PY_REL, "V-02", fixture + "  " + mutation + "\n" + body
    yield PY_REL, "V-02", fixture + "  value = " + repr(path) + "\n  value = 'replacement'\n  self.put(value)\n"
    yield PY_REL, "V-02", fixture + "  destination = " + repr(path) + "\n  self.put(destination, 'data')\n  run(destination)\n"
    direct_fixture = ("class Cases(unittest.TestCase):\n def setUp(self):\n"
                      "  self.temp = tempfile.TemporaryDirectory()\n  self.root = Path(self.temp.name)\n"
                      " def test_case(self):\n  producer = self.root / " + repr(path) + "\n"
                      "  producer.write_text('fixture source')\n")
    yield PY_REL, None, direct_fixture
    yield PY_REL, "V-02", direct_fixture + "  run(" + repr(path) + ")\n"
    yield PY_REL, "V-02", direct_fixture + "  subprocess.run(['python3', str(producer)])\n"
    yield PY_REL, "V-02", direct_fixture + "  alias = producer\n  subprocess.run(['python3', str(alias)])\n"
    yield PY_REL, "V-02", direct_fixture + "  with patch.object(Path, 'write_text', run):\n   producer.write_text('data')\n"
    yield PY_REL, "V-02", ("import subprocess\nsubprocess.write_text = subprocess.run\n" + direct_fixture
                           + "  subprocess.write_text(['python3', str(producer)])\n")
    for binding, call in (("str = subprocess.run", "str(['python3', producer])"),
                          ("hashlib.sha256 = subprocess.run", "hashlib.sha256(['python3', producer])"),
                          ("encoder = hashlib\nencoder.sha256 = subprocess.run", "hashlib.sha256(['python3', producer])"),
                          ("Path.write_text = subprocess.run", "producer.write_text(['python3', producer])")):
        yield PY_REL, "V-02", ("import subprocess\nimport hashlib\n" + binding + "\n" + direct_fixture
                               + "  " + call + "\n")
    yield PY_REL, "V-02", direct_fixture.replace("'fixture source'", repr(path))
    yield PY_REL, "V-02", direct_fixture.replace("Path(self.temp.name)", "Path('/runtime')")
    yield PY_REL, "V-02", direct_fixture.replace("producer.write_text", "producer.read_text")
    yield PY_REL, "V-02", direct_fixture + "  self.root = Path('/runtime')\n"
    yield PY_REL, "V-02", direct_fixture + "  producer = runtime_path()\n"
    yield PY_REL, "V-02", direct_fixture + "  setattr(self, 'root', runtime_path())\n"
    parsed_fixture = '''import json
import hashlib
from frozen_sources import historical_artifact_bindings
class ParserCases(unittest.TestCase):
 def setUp(self):
  self.temp = tempfile.TemporaryDirectory()
  self.root = Path(self.temp.name)
  self.authority = self.root / 'authority.json'
  self.authority.write_text('{}')
 def authorize(self, path):
  payload = json.loads(self.authority.read_text())
  payload[path.relative_to(self.root).as_posix()] = {
   'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
  self.authority.write_text(json.dumps(payload))
 def test_parser(self):
  producer = self.root / 'scripts/publication/paper/example/producer.py'
  producer.parent.mkdir(parents=True)
  producer.write_text('quoted static source')
  self.authorize(producer)
  relative = producer.relative_to(self.root).as_posix()
  def inspect():
   return historical_artifact_bindings(self.root, {relative})
  verified, observed, errors = inspect()
  self.assertTrue(observed[relative][0].startswith('recorded-data:'))
'''
    yield PY_REL, None, parsed_fixture
    for statement in ("subprocess.run(['python3', str(producer)])", "self.authorize = run", "unknown(producer)"):
        yield PY_REL, "V-02", parsed_fixture + "  " + statement + "\n"
    yield PY_REL, "V-02", parsed_fixture + "\nhistorical_artifact_bindings = subprocess.run\n"
    yield PY_REL, "V-02", parsed_fixture + "\nParserCases.authorize = subprocess.run\n"
    yield PY_REL, "V-02", parsed_fixture + "\nsetattr(ParserCases, 'authorize', subprocess.run)\n"


def _selftest_cases() -> int:
    """합성 입력의 규칙 판정과 어휘·출처·인용 경계를 검사한다.

    줄 목록을 직접 전달하고 일부 원문 읽기와 Git 응답을 대체한다.
    _record_role_selftests는 정리되는 임시 디렉토리에 원문 파일도 만든다.
    """
    fails = 0
    # Plain runs preserve token boundaries while avoiding a regex frame per byte.
    from itertools import chain, product
    legacy_json_string = re.compile(r'"(?:[^"\\]|\\.)*"', re.DOTALL)
    def token_signature(pattern, text):
        return ([(match.span(), match.group()) for match in pattern.finditer(text)],
                pattern.fullmatch(text) is not None)
    long_plain = "x" * 65536
    long_escaped = 'x\\"y\\\\z\\\n' * 1024
    json_cases = chain(
        ("".join(chars) for length in range(7)
         for chars in product(('"', "\\", "x", "\n", "\r", "한"), repeat=length)),
        ['"' + long_plain + '"', '"' + long_plain,
         '"' + long_escaped + '"', '"' + long_escaped,
         '\"x\"\n\"' + long_plain + '"', '"' + long_plain + "\\",
         '"' + long_plain + '\\"', '"' + long_plain + '\\\\"'])
    json_count = json_fails = 0
    for text in json_cases:
        json_count += 1
        json_fails += token_signature(_JSON_STRING, text) != token_signature(legacy_json_string, text)
    print(f"  [{'PASS' if not json_fails else 'FAIL'}] JSON token spans/fullmatch {json_count} · 어긋남 {json_fails}")
    fails += json_fails
    for rel, want, text in SELFTEST_RED:
        got = {r[1] for r in scan_lines(rel, text.split("\n"))}
        ok = want in got
        one = text.replace("\n", "⏎")
        print(f"  [{'PASS' if ok else 'FAIL'}] 양성 {want}: {one[:72]}  → {sorted(got) or '없음'}")
        fails += 0 if ok else 1
    for rel, text in SELFTEST_GREEN:
        got = {r[1] for r in scan_lines(rel, text.split("\n"))}
        ok = not got
        one = text.replace("\n", "⏎")
        print(f"  [{'PASS' if ok else 'FAIL'}] 음성    : {one[:72]}  → {sorted(got) or '없음'}")
        fails += 0 if ok else 1
    structural = list(_structural_selftest_cases())
    from unittest.mock import patch
    def synthetic_git_blob(selector):
        # The version-comparison fixtures describe an immutable two-byte blob.
        # Only the Git read backend is replaced; all schema, ancestry, digest
        # and comparison predicates run normally over the fabricated record.
        if selector.startswith("e" * 40 + ":") or selector.startswith("f" * 40 + ":"):
            revision, member = selector.split(":", 1)
            present = ((revision == "e" * 40 and member == "docs/publication/paper/example/protocol.md")
                       or (revision == "f" * 40 and member == "scripts/old/producer.py"))
            return (2, 1, hashlib.sha256(b"x\n").hexdigest()) if present else False
        return ((2, 1, hashlib.sha256(b"x\n").hexdigest())
                if selector.startswith("b" * 40 + ":")
                else False if selector.startswith("d" * 40 + ":") else None)
    def synthetic_git_changes(parent, commit):
        path = "docs/publication/paper/example/protocol.md"
        if (parent, commit) == ("f" * 40, "e" * 40):
            return {"scripts/old/producer.py": "D", path: "A"}
        return ({path: "A", path.rsplit("/", 1)[0] + "/README.md": "M"}
                if (parent, commit) == ("a" * 40, "b" * 40) else None)
    with (patch(__name__ + "._git_commit_metadata", side_effect=synthetic_git_blob),
          patch(__name__ + "._git_commit_changes", side_effect=synthetic_git_changes)):
        for rel, want, text in structural:
            got = {r[1] for r in scan_lines(rel, text.split("\n"))}
            ok = not got if want is None else want in got
            print(f"  [{'PASS' if ok else 'FAIL'}] 출처 역할 {want or '관측'} → {sorted(got) or '없음'}")
            fails += 0 if ok else 1
    binary = []
    for want, row in _png_payload_selftest_cases():
        for indent in (None, 2):
            for chunk_fallback in (False, True):
                text = json.dumps({"chunks": [], "image": row} if chunk_fallback else row, indent=indent)
                expected_view = text
                if want:
                    token = json.dumps(row["raw_base64"])
                    expected_view = text.replace(token, " " * len(token), 1)
                viewed, active = _json_source_views(text.split("\n"))
                ok = (_bound_png_payload(row) is want
                      and "\n".join(viewed) == expected_view
                      and bool(active) == ("command" in row and not chunk_fallback))
                binary.append(ok)
                print(f"  [{'PASS' if ok else 'FAIL'}] PNG container/text token 분리 {want} · chunks {chunk_fallback}")
                fails += 0 if ok else 1
    path = "scripts/publication/paper/example/producer.py"
    selection = ["scripts/old/producer.py", path]
    module_map = {"example_lib": [path]}
    external = []
    def case(want, value, selections=(), pin_change=None, raw_change=b""):
        raw = json.dumps(value).encode("utf-8")
        pin = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        if pin_change is not None:
            pin.update(pin_change)
        external.append((want, _bound_observation_payload(value, raw + raw_change, pin, selections)))
    case(True, selection, [(selection, True)])
    case(True, list(reversed(selection)), [(selection, False)])
    case(False, list(reversed(selection)), [(selection, True)])
    case(False, selection)
    case(False, selection, [(selection, True)], {"sha256": "0" * 64})
    case(False, selection, [(selection, True)], {"bytes": 0})
    case(False, selection, [(selection, True)], raw_change=b" ")
    case(False, selection * 2, [(selection * 2, True)])
    case(False, [path, {"command": path}], [([path], True)])
    case(True, module_map)
    case(False, module_map, pin_change={"sha256": "0" * 64})
    case(False, dict(module_map, command=[path]))
    case(False, dict(module_map, active_input=[path]))
    case(False, dict(module_map, prose=["Use the publication protocol as authority."]))
    case(False, {"example_lib": [path, {"command": path}]})
    case(False, {"example_lib": [path, path]})
    case(False, {"example_lib": [path.replace(".py", ".json")]})
    for want, got in external:
        ok = want is got
        print(f"  [{'PASS' if ok else 'FAIL'}] 외부 관측 결속 {want} → {got}")
        fails += 0 if ok else 1
    # Pure in-memory file-read fixtures: no repository or temporary file writes.
    source = "logs/captured-source.json"
    original = {"selected_paths": [path], "command": path, "status": 1, "hash_map": {path: "a" * 64}}
    raw = json.dumps(original).encode()
    projection = {"metadata": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
                  "keys": list(original), "nonmap": {"selected_paths": [path], "command": path, "status": 1},
                  "map_metadata": {"hash_map": {"length": 1}}}
    capture = {"utc": "2026-01-01T00:00:00+00:00", "HEAD": "a" * 40,
               "selected": {source: {"HEAD": {"exists": False}, "index": {"exists": False},
                                     "WT": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}}},
               "files": {source: projection}}
    dated = {"kind": "read_only_static_source_review", "recorded_at_utc": "2026-01-01T00:00:00+00:00",
             "source": {"path": source, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}}
    projections = []
    with patch.object(Path, "read_bytes", return_value=raw):
        def projection_case(want, value):
            got = bool(scan_lines("docs/common/example.json", json.dumps(value).splitlines()))
            if want != got:
                print("  원본 결속 반례:", json.dumps(value)[:1800])
            projections.append((want, got))
        projection_case(False, dict(dated, observations={"start": capture}))
        projection_case(True, dict(dated, runtime={"start": capture}))
        projection_case(True, dict(dated, observations={"start": dict(capture, command=path)}))
        for field, change in (("metadata", dict(projection["metadata"], sha256="0" * 64)),
                              ("metadata", dict(projection["metadata"], lines=999)),
                              ("nonmap", dict(projection["nonmap"], command="other.py")),
                              ("nonmap", dict(projection["nonmap"], status=True)),
                              ("map_metadata", {"hash_map": {"length": 2}}),
                              ("keys", list(reversed(projection["keys"])))):
            altered = dict(projection, **{field: change})
            projection_case(True, dict(dated, observations={"start": dict(capture, files={source: altered})}))
        projection_case(True, dict(dated, observations={"start": dict(capture, files={
            source: dict(projection, extra_command=path)})}))
        restoration = {"source": path, "source_sha256": hashlib.sha256(raw).hexdigest(),
                       "fixed_commit": "a" * 40, "whole_original_bytes_exact": True,
                       "ordered_typed_roundtrip_exact": True, "fixed_git_path": path}
        removal = {"status": "complete", "removed_files": 0, "removed_paths": [],
                   "push_performed": False, "completed_utc": "2026-01-01T00:00:00+00:00"}
        projection_case(False, dict(removal, reconstruction=restoration))
        for mutation in (dict(restoration, command=path), dict(restoration, source_sha256="0" * 64),
                         dict(restoration, whole_original_bytes_exact=False),
                         dict(restoration, ordered_typed_roundtrip_exact=False)):
            projection_case(True, dict(removal, reconstruction=mutation))
        projection_case(True, {"active_input": dict(removal, reconstruction=restoration)})
    prior_rows = [{"path": path, "bytes": 2, "sha256": hashlib.sha256(b"x\n").hexdigest()}]
    snapshot = {"captured_at_utc": "2026-01-01T00:00:00+00:00", "head": "b" * 40,
                "scope": "Recorded file byte observations", "files": prior_rows}
    snapshot_raw = json.dumps(snapshot).encode()
    snapshot_pin = {"path": "logs/older-inputs.json", "exists": True, "bytes": len(snapshot_raw),
                    "lines": 1, "sha256": hashlib.sha256(snapshot_raw).hexdigest()}
    current_rows = [dict(prior_rows[0], exists=True, lines=1, matches_older_scoped_snapshot=True)]
    snapshot_comparison = {"older_scoped1_oracle": snapshot_pin, "scoped1_current": current_rows,
                           "interpretation": "Recorded byte preservation comparison"}
    with patch.object(Path, "read_bytes", return_value=snapshot_raw):
        projection_case(False, dict(dated, payload_choice=snapshot_comparison))
        for field in ("command", "argv", "unknown", "active_input", "method"):
            projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison, **{field: path})))
            projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison, scoped1_current=[
                dict(current_rows[0], **{field: path})])))
        for parent in ("runtime", "active_input", "command", "method", "mystery"):
            projection_case(True, dict(dated, **{parent: {"payload_choice": snapshot_comparison}}))
        for update in ({"sha256": "0" * 64}, {"bytes": True}, {"exists": False}):
            projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison,
                older_scoped1_oracle=dict(snapshot_pin, **update))))
        for update in ({"sha256": "0" * 64}, {"bytes": True}, {"lines": True}, {"path": path.replace("producer.py", "other.py")},
                       {"matches_older_scoped_snapshot": False}, {"matches_older_scoped_snapshot": 1}):
            projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison,
                scoped1_current=[dict(current_rows[0], **update)])))
        projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison, scoped1_current=current_rows * 2)))
        for update in ({"captured_at_utc": "invalid"}, {"head": "bad"},
                       {"files": [dict(prior_rows[0], command=path)]}, {"command": path}):
            changed_raw = json.dumps(dict(snapshot, **update)).encode()
            changed_pin = dict(snapshot_pin, bytes=len(changed_raw), sha256=hashlib.sha256(changed_raw).hexdigest())
            with patch.object(Path, "read_bytes", return_value=changed_raw):
                projection_case(True, dict(dated, payload_choice=dict(snapshot_comparison, older_scoped1_oracle=changed_pin)))
    for want, got in projections:
        ok = want is got
        print(f"  [{'PASS' if ok else 'FAIL'}] 원본 결속 사본 위반 {want} → {got}")
        fails += 0 if ok else 1
    record_roles = _record_role_selftests()
    for label, ok in record_roles:
        print(f"  [{'PASS' if ok else 'FAIL'}] 기록 인용 경계 {label}")
        fails += 0 if ok else 1
    print(f"\n반증 하네스: 표본 {len(SELFTEST_RED) + len(SELFTEST_GREEN) + len(structural) + len(binary) + len(external) + len(projections) + len(record_roles) + json_count} · 어긋남 {fails}")
    return 1 if fails else 0


def selftest() -> int:
    """Test publication-only names independently of retained repository files."""
    global PUB_ONLY_MD
    _distribution_observed_names = PUB_ONLY_MD
    try:
        PUB_ONLY_MD = PUB_ONLY_MD | frozenset(
            name for _, rule, text in SELFTEST_RED if rule == "V-05"
            for name in BARE_MD.findall(text))
        return _selftest_cases()
    finally:
        PUB_ONLY_MD = _distribution_observed_names


def main() -> int:
    ap = argparse.ArgumentParser(description="구축 문서의 발표 트랙 권위 차용 검사")
    ap.add_argument("--strict", action="store_true", help="위반 1건+ → exit 1")
    ap.add_argument("--selftest", action="store_true", help="합성 회귀 검사만 실행")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    try:
        files = scope_files()
    except OSError as exc:
        print(f"[ERROR] 검사 대상 목록 읽기 실패: {exc}", file=sys.stderr)
        return 1
    total = errors = 0
    for path in files:
        try:
            hits = scan_file(path)
        except (OSError, UnicodeError) as exc:
            print(f"[ERROR] {path}: {exc}", file=sys.stderr)
            errors += 1
            continue
        if not hits:
            continue
        rel = path.relative_to(PROJECT_ROOT).as_posix()
        for ln, rule, text in hits:
            print(f"{rule}  {rel}:{ln}: {text[:150]}")
            total += 1
    print(f"\n[scope] 검사 대상 {len(files)}파일(docs·scripts·logs 의 구축·역량·공용 트리) "
          f"· 발표 전용 이름 {len(PUB_ONLY_MD)}종 · 위반 {total}건 · 입력 오류 {errors}건")
    if total == 0 and errors == 0:
        print("검사 대상 문서에서 V-01~V-05 위반 0건입니다.")
    if errors or args.strict and total:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
