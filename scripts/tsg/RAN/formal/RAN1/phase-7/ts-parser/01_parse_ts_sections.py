#!/usr/bin/env python3
"""
01_parse_ts_sections.py — TS Section Body Text Parser for Vector DB.

Spec: docs/tsg/RAN/formal/RAN1/phase-7/design-spec/tdoc_vectordb_specs(TS).md
Ontology: 기존 절 신원과 원문 표·수식·첨자 역할 보존.
Cycle: 원문 스타일 정의 적용, 검색 본문 추출, 청크 생성.
배경: 검색 본문과 캡션에 원문의 수식 및 첨자 역할을 유지한다.
사용: 아래 CLI로 WG별 원문을 파싱한다.
LLM 호출: 없음. 토큰 계산은 로컬 인코더 tokenizer만 사용한다.

Phase-3 파서(parse_ts_docx.py)의 패턴을 재활용하면서
Section 본문 텍스트 + 테이블 셀 텍스트를 추출하여 chunks.json 생성.

Phase-3와의 차이:
  - Phase-3: 구조 메타데이터만 추출 (sectionId, title, hierarchy, references)
  - Phase-7: 본문 텍스트 + 테이블 셀 텍스트 추출 → Vector DB용 chunks.json

Input:  data/corpus/tsg/RAN/formal/TS/RAN1/source/{specNumber}/Rel-NN/*.docx (spec 마다 가장 최신 release, 분할 파트 포함)
Output: vectordb/parsed/ts/RAN1/{specNumber}/chunks.json
"""

import re
import sys
from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime

from docx.text.paragraph import Paragraph


# =============================================================================
# Configuration
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import ts_section_number  # noqa: E402
import docx_text  # noqa: E402
import ts_search_renderer  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
import ts_release_slots  # noqa: E402
SOURCE_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS" / "RAN1" / "source"
OUTPUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / "RAN1"

# 대상 TS. 읽을 판은 spec 마다 수집 원본(SOURCE_DIR/{spec}/Rel-NN)의 가장 최신 release 이고,
# 그 안에서 본문 파트를 고르는 규칙은 Phase-3 파서 · release 묶기(05) · Phase-11 과 같은
# 공통 모듈 `ts_release_slots`에 정의되어 있다.
# 주의: `ontology/input/tsg/RAN/formal/TS/RAN1` 는 Phase-11 이 새 판을 내려받아 표지를 읽기 전에
# 임시로 저장하는 경로다. 수집 시 원본만 갱신하면 이 사본은 이전 판본으로 남을 수 있어 최신판 선택에 사용하지 않는다.
TS_SPECS = [
    "38.201", "38.202", "38.211", "38.212", "38.213", "38.214", "38.215", "38.291",
]

# Spec §2.5: Heading style -> level mapping (Phase-3 동일)
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5,
    "H6": 6, "Heading 6": 6,
    "Heading 8": 1, "Heading 9": 1,  # Annex headings -> level 1
}

ANNEX_STYLES = {"Heading 8", "Heading 9"}


# Regex: Table/Figure caption (Phase-3 동일)
_NUM = r'[A-Za-z0-9]+(?:\.[0-9]+[a-zA-Z]?)*(?:-[0-9]+[a-zA-Z]?)*'
TABLE_CAPTION_RE = re.compile(rf'^Table\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
FIGURE_CAPTION_RE = re.compile(rf'^Figure\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
TABLE_NOCOLON_RE = re.compile(rf'^Table\s+({_NUM})\s*$')
TABLE_SPACE_RE = re.compile(rf'^Table\s+({_NUM})\s+(.+)$', re.DOTALL)
FIGURE_NOCOLON_RE = re.compile(rf'^Figure\s+({_NUM})\s*$')
FIGURE_SPACE_RE = re.compile(rf'^Figure\s+({_NUM})\s+(.+)$', re.DOTALL)

# Spec §3.2: Chunking parameters
SPLIT_THRESHOLD = 10_000   # 10K tokens 이상 → 분할
SPLIT_TARGET = 2_000       # 분할 시 목표 크기
SPLIT_OVERLAP = 100        # 분할 시 오버랩
# HARD_MAX(Spec P7-V15, chunking_standards.md에서는 P7-V11)는 아래에서 공통 chunker의 값을 가져온다.
# 기준 문서는 docs/tsg/build/standards/chunking_standards.md이며 별도 상수로 중복 정의하지 않는다.

# 5 WG 공통 chunker 라이브러리 import (scripts/common)
import sys as _sys
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.chunker import split_giant_section_v2 as _split_v2
from common.chunker import HARD_MAX_DEFAULT as HARD_MAX
from common.chunker import count_tokens as _encoder_tokens
from common.atomic_io import write_json_atomic


# =============================================================================
# Data classes
# =============================================================================

@dataclass
class SectionChunk:
    """Vector DB용 Section 데이터."""
    section_id: str            # "38.214-5.1.5"
    spec_number: str           # "38.214"
    section_number: str        # "5.1.5"
    section_title: str         # "Antenna ports quasi co-location"
    level: int                 # 3
    is_void: bool = False
    parent_section_id: str | None = None
    child_section_ids: list[str] = field(default_factory=list)
    body_paragraphs: list[str] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)
    table_captions: list[str] = field(default_factory=list)
    figure_captions: list[str] = field(default_factory=list)
    blocks: list[str] = field(default_factory=list)  # 본문·캡션·표 텍스트를 문서 순서로 저장한다.

    def put(self, part: list[str], text: str) -> None:
        """종류별 텍스트 목록(`part`)과 문서 순서 목록(`blocks`)에 함께 추가한다."""
        part.append(text)
        self.blocks.append(text)


# =============================================================================
# Phase-3 재활용 함수 (heading parsing, hierarchy, void detection)
# =============================================================================

def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    """Heading에서 sectionNumber, sectionTitle 추출. (Phase-3 동일)"""
    text = text.strip()

    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)

    # 번호 문법·정규화·범위 제목 거절은 5WG 공통 common/ts_section_number.py에서 처리한다.
    return ts_section_number.split_heading(text)


def _normalize(text: str) -> str:
    """Normalize: collapse whitespace."""
    return re.sub(r'\s+', ' ', text).strip()


def detect_void_sections(sections: list[SectionChunk]) -> int:
    """Void 섹션 감지. Spec §2.3.2: Heading 텍스트에 'void' 포함 (대소문자 무관).
    3GPP에서 "Void", "(void)", "This clause is void" 등 다양한 표현 지원.
    """
    count = 0
    for s in sections:
        title = s.section_title
        if ts_section_number.is_void_text(title):
            s.is_void = True
            count += 1
            continue
        non_empty = [p.strip() for p in s.body_paragraphs if p.strip()]
        if non_empty and all(ts_section_number.is_void_text(p) for p in non_empty):
            s.is_void = True
            count += 1
    return count


# =============================================================================
# Phase-7 신규: 텍스트 추출 함수
# =============================================================================

def _chunk_boxed(p) -> str:
    """본문 · 표 칸 문단의 청크 글 — 원문의 첨자를 보존한 문단 글 다음 줄에 그 문단에 연결된 글상자
    (`w:txbxContent`) 글을 붙인다(`docx_text.boxed_text`, Phase-6 기고문 파서와 같은 읽기).

    `docx_text.chunk_text` 는 글상자를 읽지 않는다. `mc:AlternateContent` 는 한 벌만 읽고, 도형 묶음 · 그리기 캔버스
    안 글상자는 그림 안 라벨이라 넣지 않는다(`docx_text.box_text`).

    첫 절 제목 앞(표지) 문단은 절이 없어 버리므로, 그 문단의 글상자(표지의 제목 · 주소 · 저작권 상자)도 들지 않는다.
    """
    return docx_text.boxed_text(p, read=ts_search_renderer.read)


def _put_box(section, p) -> None:
    """제목 · 표 제목(TH) · 그림 제목(TF) 문단에 연결된 글상자 글을 절 본문 문단으로 넣는다.

    제목 인식은 primary quotation으로 유지하고, 캡션과 글상자는 문서의 검색 렌더러로 읽는다. 제목 문단은 새 절을
    세웠을 때만 부르므로, 절을 세우지 않고 건너뛴 제목 문단의 글상자는 들지 않는다.
    """
    if section is None:
        return
    box = docx_text.box_text(p, read=ts_search_renderer.read)
    if box:
        section.put(section.body_paragraphs, box)


def extract_table_cell_text(tbl_element, row_sep: str = "\n") -> str:
    """w:tbl XML 요소에서 셀 텍스트 추출.

    Spec §2.6: 테이블 셀 텍스트 → 해당 Section 청크에 포함.
    행 · 칸은 `docx_text.table_rows` 로 읽는다 — 칸 안 문단(`_chunk_boxed` — 문단 글과 그 문단에 연결된 글상자 글)과 문단 안 줄바꿈은 빈칸으로,
    비지 않은 칸은 ` | ` 로 잇는다. 세로로 합친 칸(`w:vMerge`)의 이어지는 행에는 합친 칸의 글을 넣고, 칸 안 표는
    같은 꼴의 행을 ` ; ` 로 이어 칸 글 한 줄로 넣는다.
    주의: 행 · 칸을 `findall(w:tr)` · `findall(w:tc)` 로 직접 돌면 세로 합침이 이어지는 행에 머리글 없는 값만 남고, 칸 안
    줄바꿈(`w:br`)이 표의 한 행을 여러 줄로 가른다. 표본 TS 8 문서의 표 772 개 가운데 222 개의 글이 옛 읽기와 다르다 — 세로 합침이 든 표 168
    · 칸 안 줄바꿈만 다른 표 54(칸 안 표가 든 2 개는 세로 합침 쪽과 겹친다).
    """
    def lines(rows: list[list[str]]) -> list[str]:
        out = []
        for row in rows:
            cells = (" ".join(x for x in c.split("\n") if x).strip() for c in row)
            line = " | ".join(c for c in cells if c)
            if line:
                out.append(line)
        return out

    rows = docx_text.table_rows(tbl_element, para=_chunk_boxed,
                                nested=lambda inner: [" ; ".join(lines(inner))])
    return row_sep.join(lines(rows))


# =============================================================================
# Section 제외 판별
# =============================================================================

def is_excluded_heading(sec_num: str, sec_title: str) -> str | None:
    """제외 대상 섹션인지 판별. 제외 사유 반환, 아니면 None.

    Spec §2.3.2: Foreword, References, Void, Change History 제외.
    """
    title_lower = sec_title.strip().lower()

    # Change History
    if "change history" in title_lower:
        return "change_history"

    # References (Section 2)
    if sec_num == "2" and "reference" in title_lower:
        return "references"

    return None


def is_container_section(section: SectionChunk) -> bool:
    """컨테이너 섹션 판별: 본문 0 + 테이블 텍스트 0.

    Spec §2.3.2: 하위 섹션만 있고 자체 본문 없는 구조적 섹션.
    """
    body = " ".join(section.body_paragraphs).strip()
    table = " ".join(section.table_texts).strip()
    captions = " ".join(section.table_captions + section.figure_captions).strip()
    return not body and not table and not captions


# =============================================================================
# 토큰 카운팅 & 청크 분할
# =============================================================================

def count_tokens(text: str) -> int:
    """Measure tokens with the collection encoder tokenizer."""
    return _encoder_tokens(text)


def split_giant_section(paragraphs: list[str], target: int = SPLIT_TARGET,
                        overlap: int = SPLIT_OVERLAP) -> list[str]:
    """공통 chunker의 분할 함수와 HARD_MAX(Spec P7-V15, 공통 기준 P7-V11)를 적용한다."""
    return _split_v2(paragraphs, target=target, overlap=overlap, hard_max=HARD_MAX)


# =============================================================================
# 메인 파싱 로직
# =============================================================================

@ts_search_renderer.document_styles
def _parse_part(spec_number: str, docx_path: Path,
                seq: ts_section_number.HeadingSequence) -> tuple[list[SectionChunk], dict]:
    """TS DOCX를 파싱하여 Section 본문 텍스트를 포함한 SectionChunk 리스트 반환.

    본문 블록을 문서 순서대로 읽으며 지원되는 틀 안의 문단과 표도 처리한다.
    """
    doc = docx_text.open_document(str(docx_path))
    sections: list[SectionChunk] = []
    section_map: dict[str, SectionChunk] = {}
    current_section: SectionChunk | None = None
    in_foreword = False
    in_change_history = False
    warnings: list[str] = []

    body = doc.element.body

    for child in docx_text.iter_blocks(body):
        tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag

        # ── Paragraph 처리 ──
        if tag == 'p':
            # python-docx Paragraph 래핑 → 정규화된 style.name 사용
            para = Paragraph(child, doc)
            style_name = para.style.name if para.style else ""
            text = docx_text.final_text(para)
            # 부속서 표기 다음 문단에서 이미 절 제목으로 가져온 텍스트는 본문에 중복 추가하지 않는다.
            if seq.is_annex_title(para):
                continue

            # 본문 스타일 문단도 앞뒤 절 번호와 문서 순서가 맞으면 절 제목으로 인식한다.
            promoted = (seq.promote(text, ts_section_number.following_texts(para)) if text and style_name not in HEADING_LEVEL_MAP
                        and style_name not in ("TH", "TF") and not style_name.lower().startswith("toc") else None)
            if promoted:
                warnings.append(f"Promoted non-heading paragraph: style '{style_name}' -> '{promoted[0]}' ({text[:60]})")

            # 제목 스타일에 적은 표 · 그림 제목과 문장은 절이 아니다(`docx_text.heading_styled_role`).
            role = docx_text.heading_styled_role(style_name, text) if not promoted and style_name in HEADING_LEVEL_MAP else None
            if role:
                style_name = role

            # -- Heading --
            if promoted or style_name in HEADING_LEVEL_MAP:
                if not text:
                    continue

                level = ts_section_number.depth(promoted[0]) if promoted else HEADING_LEVEL_MAP[style_name]
                sec_num, sec_title = promoted or parse_heading_text(text, style_name)
                if sec_num and not sec_title:
                    sec_title = seq.take_annex_title(text, para)
                    if sec_title:
                        warnings.append(f"Annex title from next paragraph: '{sec_num}' ({sec_title[:60]})")
                # 청크로 싣지 않는 절(ASN.1 · 변경 이력 · References)도 번호 순서에는 남긴다. phase-3 파서와 같은
                # 순서를 보아야 두 파서가 같은 제목을 되살리고 같은 문단을 절로 세운다.
                seq.accept(sec_num)

                if not sec_num:
                    # Foreword 감지
                    if "foreword" in text.lower():
                        in_foreword = True
                        current_section = None
                    continue

                # Foreword 이후 첫 유효 섹션 → foreword 종료
                in_foreword = False

                # 제외 대상 확인
                exclude_reason = is_excluded_heading(sec_num, sec_title)
                if exclude_reason == "change_history":
                    in_change_history = True
                    current_section = None
                    continue
                if exclude_reason == "references":
                    current_section = None
                    continue

                # Change History 이후 모든 내용 무시
                if in_change_history:
                    continue

                # 섹션 번호 형식 검증
                valid = ts_section_number.is_section_number(sec_num)
                if not valid:
                    rec = seq.recover(text)
                    if rec is None:
                        warnings.append(f"Invalid section number: '{sec_num}' ({text[:60]})")
                        continue
                    warnings.append(f"Recovered section number: '{sec_num}' -> '{rec[0]}' ({text[:60]})")
                    sec_num, sec_title, lead = rec
                    if current_section and lead:
                        current_section.put(current_section.body_paragraphs, ts_search_renderer.fragment(para, lead))

                sec_id = f"{spec_number}-{sec_num}"
                if sec_id in section_map:
                    warnings.append(f"Duplicate section ID: {sec_id}")
                    # 같은 절 번호의 제목이 반복되면 해당 절을 다시 선택해 뒤따르는 본문을 추가한다.
                    current_section = section_map[sec_id]
                    if promoted and promoted.lead:
                        current_section.put(current_section.body_paragraphs, ts_search_renderer.fragment(para, promoted.lead))
                    seq.accept(sec_num)
                    continue

                section = SectionChunk(
                    section_id=sec_id,
                    spec_number=spec_number,
                    section_number=sec_num,
                    section_title=sec_title,
                    level=level,
                )
                sections.append(section)
                section_map[sec_id] = section
                current_section = section
                if promoted and promoted.lead:
                    current_section.put(current_section.body_paragraphs, ts_search_renderer.fragment(para, promoted.lead))
                seq.accept(sec_num)
                # 제목 문단에 연결된 글상자 글은 제목이 아니라 이 절 본문으로
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)

            # -- Table caption (TH style) --
            elif style_name == "TH":
                if current_section and text:
                    current_section.put(current_section.table_captions, _normalize(ts_search_renderer.read(child)))
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)

            # -- Figure caption (TF style) --
            elif style_name == "TF":
                if current_section and text:
                    current_section.put(current_section.figure_captions, _normalize(ts_search_renderer.read(child)))
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)

            # -- Body paragraph --
            else:
                if in_foreword or in_change_history:
                    continue
                if current_section:
                    # 본문 글 — 수식 자리에 선형 표기, 수식 개체 자리에 그 글, 연결된 글상자 글은 다음 줄(_chunk_boxed)
                    clean_text = _chunk_boxed(child)
                    if clean_text:
                        current_section.put(current_section.body_paragraphs, clean_text)

        # ── Table 처리 ──
        elif tag == 'tbl':
            if in_foreword or in_change_history:
                continue
            if current_section:
                cell_text = extract_table_cell_text(child)
                if cell_text:
                    current_section.put(current_section.table_texts, cell_text)

    # Void 섹션 감지
    detect_void_sections(sections)

    if warnings:
        print(f"    Warnings ({len(warnings)}):")
        for w in warnings[:5]:
            print(f"      - {w}")
        if len(warnings) > 5:
            print(f"      ... and {len(warnings) - 5} more")

    return sections, {"warnings": warnings}


def parse_ts_document(spec_number: str, docx_paths: list[Path]) -> tuple[list[SectionChunk], dict]:
    """한 TS 의 본문 파트 전부를 문서 순서대로 파싱한다.

    제목 순서 판정 · 파트마다 다시 나온 절 식별자 가르기 · 절 계층은 파트 하나가 아니라 문서
    전체에서 정한다. 파트마다 정하면 파트 첫머리 절이 앞 파트에 있는 조상을 잃고, 같은 번호가
    파트마다 다시 나올 때 chunkId 가 겹쳐 뒤엣것이 앞엣것을 덮는다.
    """
    seq = ts_section_number.HeadingSequence()
    seen: set[str] = set()
    sections: list[SectionChunk] = []
    info: dict = {"warnings": []}
    for docx_path in docx_paths:
        seq.new_part()
        part_sections, part_info = _parse_part(spec_number, docx_path, seq)
        for key, value in part_info.items():
            info[key] = info.get(key, type(value)()) + value
        info["warnings"].extend(ts_section_number.split_repeated_ids(seen, part_sections))
        sections.extend(part_sections)
    ts_section_number.build_hierarchy(sections)
    return sections, info


# =============================================================================
# 청크 생성
# =============================================================================

def assemble_section_text(section: SectionChunk) -> str:
    """Section의 모든 텍스트를 문서 차례(`blocks`)대로 결합.

    주의: 본문 · 캡션 · 표 글을 갈래별로 모아 이으면 표와 캡션이 섹션 끝으로 밀려 그 표를 설명하는 문장과
    떨어지고, 표가 여럿이면 캡션끼리 먼저 붙어 어느 캡션이 어느 표의 것인지 잃는다. 큰 섹션 분할도 같은
    차례(`blocks`)를 쓴다.
    """
    return "\n".join(section.blocks)


def generate_chunks(sections: list[SectionChunk], spec_number: str, *, source_context=None) -> tuple[list[dict], dict]:
    """SectionChunk → 최종 chunks 리스트 변환 (분할 포함).

    Returns: (chunks, stats)
    """
    chunks = []
    stats = {
        "totalSections": len(sections),
        "excludedVoid": 0,
        "excludedContainer": 0,
        "chunkTargetSections": 0,
        "giantSections": 0,
        "hardMaxSections": 0,
        "totalChunks": 0,
        "tokenDistribution": {
            "0_100": 0, "100_500": 0, "500_1k": 0,
            "1k_2k": 0, "2k_5k": 0, "5k_10k": 0, "10k_plus": 0,
        },
    }

    for section in sections:
        # Void 섹션 제외
        if section.is_void:
            stats["excludedVoid"] += 1
            continue

        # 컨테이너 섹션 제외
        if is_container_section(section):
            stats["excludedContainer"] += 1
            continue

        stats["chunkTargetSections"] += 1

        # 텍스트 조합
        from ts_source_context_publication import qualify_generated_section
        qualified = qualify_generated_section(section, spec_number, source_context)
        if qualified is not None:
            chunks.extend(qualified)
            stats["sourceQualifiedSections"] = stats.get("sourceQualifiedSections", 0) + 1
            continue

        full_text = assemble_section_text(section)
        tokens = count_tokens(full_text)

        # 토큰 분포 기록
        if tokens < 100:
            stats["tokenDistribution"]["0_100"] += 1
        elif tokens < 500:
            stats["tokenDistribution"]["100_500"] += 1
        elif tokens < 1000:
            stats["tokenDistribution"]["500_1k"] += 1
        elif tokens < 2000:
            stats["tokenDistribution"]["1k_2k"] += 1
        elif tokens < 5000:
            stats["tokenDistribution"]["2k_5k"] += 1
        elif tokens < 10000:
            stats["tokenDistribution"]["5k_10k"] += 1
        else:
            stats["tokenDistribution"]["10k_plus"] += 1

        # Spec §3.1.3: 10K+ 토큰 → 분할
        # 그 아래라도 실제 인코더 토큰이 HARD_MAX(P7-V11, 단일 chunk 절대 최대)를 넘으면 같은 문단 경계 분할로 보낸다.
        # 위에서 실제 인코더로 센 값을 재사용해 동일 본문을 두 번 토큰화하지 않는다.
        over_hard_max = tokens < SPLIT_THRESHOLD and tokens > HARD_MAX
        if tokens >= SPLIT_THRESHOLD or over_hard_max:
            stats["hardMaxSections" if over_hard_max else "giantSections"] += 1

            # 하위 Heading 분할이 먼저다.
            # 현재 아키텍처에서 하위 Heading은 별도 SectionChunk로 파싱되므로
            # child_section_ids가 있으면 본문은 이미 분리된 상태 → 문단 경계 분할 적용
            if section.child_section_ids:
                print(f"    [INFO] Giant section {section.section_id} has "
                      f"{len(section.child_section_ids)} children, "
                      f"own body={tokens} tokens → paragraph split")

            # 모든 텍스트 소스를 문단 리스트로 결합
            all_paragraphs = section.blocks
            split_texts = split_giant_section(all_paragraphs)
            total_chunks = len(split_texts)

            for idx, chunk_text in enumerate(split_texts, 1):
                chunk_id = f"{section.section_id}-{idx:03d}"
                chunks.append({
                    "chunkId": chunk_id,
                    "sectionId": section.section_id,
                    "specNumber": spec_number,
                    "sectionNumber": section.section_number,
                    "sectionTitle": section.section_title,
                    "level": section.level,
                    "parentSectionId": section.parent_section_id,
                    "chunkIndex": idx,
                    "totalChunks": total_chunks,
                    "text": chunk_text,
                    "tokenCount": count_tokens(chunk_text),
                })
        else:
            # 분할 없음: 1 Section = 1 Chunk
            chunk_id = f"{section.section_id}-001"
            chunks.append({
                "chunkId": chunk_id,
                "sectionId": section.section_id,
                "specNumber": spec_number,
                "sectionNumber": section.section_number,
                "sectionTitle": section.section_title,
                "level": section.level,
                "parentSectionId": section.parent_section_id,
                "chunkIndex": 1,
                "totalChunks": 1,
                "text": full_text,
                "tokenCount": tokens,
            })

    stats["totalChunks"] = len(chunks)
    return chunks, stats


# =============================================================================
# 출력
# =============================================================================

def save_chunks(chunks: list[dict], stats: dict, spec_number: str,
                release: str, source_files: list[Path], *, prepared: bool = False) -> Path:
    """chunks.json 저장. 어느 release 의 어느 파일에서 나왔는지 함께 적는다.

    출처가 없으면 입력이 옛 판을 가리켜도 결과 파일만 보고는 알 수 없다.
    """
    from ts_source_context_publication import qualify_producer_chunks
    # 증분 적재기는 검증·저장·임베딩에 같은 최종 청크 목록을 사용한다.
    if not prepared:
        chunks = qualify_producer_chunks(chunks, "RAN1", spec_number, release, source_files, PROJECT_ROOT)
    stats = dict(stats, totalChunks=len(chunks))
    out_dir = OUTPUT_DIR / spec_number
    out_dir.mkdir(parents=True, exist_ok=True)

    output = {
        "specNumber": spec_number,
        "release": release,
        "sourceFiles": [p.relative_to(PROJECT_ROOT).as_posix() for p in source_files],
        "parseDate": datetime.now().isoformat(),
        "stats": stats,
        "chunks": chunks,
    }

    out_path = out_dir / "chunks.json"
    write_json_atomic(out_path, output)

    return out_path


# =============================================================================
# Main
# =============================================================================

def main():
    print("=" * 60)
    print("Phase-7 Step-1: TS Section Body Text Parser")
    print("=" * 60)

    total_chunks = 0
    total_sections = 0
    total_excluded = 0
    total_giant = 0
    all_stats = {}

    missing = []
    sources = {}
    for spec_number in sorted(TS_SPECS):
        picked = ts_release_slots.latest_release(SOURCE_DIR / spec_number)
        if picked is None:
            print(f"\n  [MISSING] {spec_number}: {SOURCE_DIR / spec_number} 아래에 본문이 있는 Rel-* 판이 없다")
            missing.append(spec_number)
            continue
        release, parts = picked
        print(f"\n  Parsing {spec_number} ({release}: {len(parts)} part(s), {parts[0].name} ...)")

        # 1. 파싱
        sections, parse_info = parse_ts_document(spec_number, parts)

        # 2. 청크 생성
        from ts_source_context_publication import producer_source_context
        context = producer_source_context("RAN1", spec_number, release, parts, PROJECT_ROOT)
        chunks, stats = generate_chunks(sections, spec_number, source_context=context)

        # 3. 저장
        # 청크가 하나도 없으면 이 판에서 본문을 얻지 못한 것이다. 그대로 저장하면 기존 chunks.json 이
        # 0청크로 덮이고 정상 종료하므로, 저장하지 않고 이 spec 을 실패로 세어 끝에서 멈춘다.
        if not chunks:
            print(f"  [EMPTY] {spec_number}: {release} 에서 청크 0개 — 기존 chunks.json 보존")
            missing.append(spec_number)
            continue
        out_path = save_chunks(chunks, stats, spec_number, release, parts)
        sources[spec_number] = {"release": release,
                                "sourceFiles": [p.relative_to(PROJECT_ROOT).as_posix() for p in parts]}

        # 통계 출력
        excluded = stats["excludedVoid"] + stats["excludedContainer"]
        print(f"    Sections: {stats['totalSections']}")
        print(f"    Excluded: {excluded} (void={stats['excludedVoid']}, "
              f"container={stats['excludedContainer']})")
        print(f"    Chunk target: {stats['chunkTargetSections']}")
        print(f"    Giant sections: {stats['giantSections']}")
        print(f"    Total chunks: {stats['totalChunks']}")
        print(f"    Token dist: {stats['tokenDistribution']}")
        print(f"    Saved: {out_path}")

        total_chunks += stats["totalChunks"]
        total_sections += stats["totalSections"]
        total_excluded += excluded
        total_giant += stats["giantSections"]
        all_stats[spec_number] = stats

    # 전체 요약
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    print(f"  Total sections: {total_sections}")
    print(f"  Total excluded: {total_excluded}")
    print(f"  Total chunk targets: {total_sections - total_excluded}")
    print(f"  Total giant sections: {total_giant}")
    print(f"  Total chunks: {total_chunks}")

    # 대상 TS 하나라도 실패했으면 요약을 다시 쓰지 않고 멈춘다. 다시 쓰면 실패한 spec 이 perSpec · sources 에서
    # 조용히 빠지고 합계가 일부 합으로 바뀌어, 보존된 chunks.json 과 요약이 어긋난다.
    if missing:
        sys.exit(f"대상 TS {len(missing)}개를 읽지 못했다: {', '.join(missing)}")

    # 전체 요약 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = OUTPUT_DIR / "parse_summary.json"
    write_json_atomic(summary_path, {
        "parseDate": datetime.now().isoformat(),
        "totalSections": total_sections,
        "totalExcluded": total_excluded,
        "totalChunkTargets": total_sections - total_excluded,
        "totalGiantSections": total_giant,
        "totalChunks": total_chunks,
        "perSpec": all_stats,
        "sources": sources,
    })
    print(f"\n  Summary saved: {summary_path}")


if __name__ == "__main__":
    main()
