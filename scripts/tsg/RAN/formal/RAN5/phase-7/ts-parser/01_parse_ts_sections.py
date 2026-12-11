#!/usr/bin/env python3
"""
01_parse_ts_sections.py — TS Section Body Text Parser for Vector DB (RAN5).

Spec: docs/tsg/RAN/formal/RAN5/phase-7/design-spec/tdoc_vectordb_specs(TS).md
Ontology: 기존 절 신원과 원문 표·수식·첨자 역할 보존.
Cycle: 원문 styles 결속 → 본문 투영 → 기존 청킹.
배경: 검색 본문과 캡션에 원문의 수식 및 첨자 역할을 유지한다.
사용: 아래 CLI로 WG별 원문을 파싱한다.
LLM 호출: 없음. 토큰 계산은 로컬 인코더 tokenizer만 사용한다.

Based on RAN4 Phase-7 파서 — RAN5 독립 구현.

RAN5 고유 특성:
  - 15개 TS (Conformance Testing 도메인, 38.5xx 시리즈)
  - 다중 파트 DOCX (38.523-1: 11파트, 38.533: 10파트 등 6 TS) → 병합 파싱
  - Cover 파일 제외 (`ts_release_slots.body_parts`)
  - Heading 1~7 지원 (RAN5 max depth 7)
  - toc N 구조 (RAN5 고유, 목차 필터링)

Input:  data/corpus/tsg/RAN/formal/TS/RAN5/source/{specNumber}/Rel-NN/*.docx (spec 마다 가장 최신 release, 분할 파트 포함)
Output: vectordb/parsed/ts/RAN5/{specNumber}/chunks.json
"""

import json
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
SOURCE_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS" / "RAN5" / "source"
OUTPUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / "RAN5"

# 대상 TS. 읽을 판은 spec 마다 수집 원본(SOURCE_DIR/{spec}/Rel-NN)의 가장 최신 release 이고,
# 그 안에서 본문 파트를 고르는 규칙은 Phase-3 파서 · release 묶기(05) · Phase-11 과 같은
# `ts_release_slots` 한 자리에 있다.
# 주의: `ontology/input/tsg/RAN/formal/TS/RAN5` 는 Phase-11 이 새 판을 내려받아 표지를 읽기 전에
# 잠시 두는 자리다. 수집이 원본만 갱신하면 그 사본은 옛 판으로 남는다. 최신판으로 읽지 않는다.
# 분할 TS 6종은 파트를 파일 이름 순서로 읽는다. 이름에 적힌 절 범위(`_s00-s05` · `_s06-...` ·
# `_sAnnexes`)의 차례가 문서 차례와 같다.
TS_SPECS = [
    "38.508-1", "38.508-2", "38.509", "38.521-1", "38.521-2", "38.521-3", "38.521-4",
    "38.521-5", "38.522", "38.523-1", "38.523-2", "38.523-3", "38.533", "38.551", "38.561",
]

# Heading style → level mapping (phase-7 step1_ts_parsing.md 「파서 로직」 2단계)
# Heading 1~7 → level, Heading 8 = Annex (level 1).
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5, "Heading 6": 6,
    "H6": 6, "Heading 7": 7,
    "Heading 8": 1,  # Annex headings → level 1
}

ANNEX_STYLES = {"Heading 8"}


# Regex: Table/Figure caption
_NUM = r'[A-Za-z0-9]+(?:\.[0-9]+[a-zA-Z]?)*(?:-[0-9]+[a-zA-Z]?)*'
TABLE_CAPTION_RE = re.compile(rf'^Table\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
FIGURE_CAPTION_RE = re.compile(rf'^Figure\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)

# Chunking parameters (Spec §3.1)
SPLIT_THRESHOLD = 10_000   # 10K tokens 이상 → 분할
SPLIT_TARGET = 2_000       # 분할 시 목표 크기
SPLIT_OVERLAP = 100        # 분할 시 오버랩
# HARD_MAX(Spec P7-V14) 는 여기서 적지 않는다 — 한도를 두 자리에 적으면 두 자리가 갈린다.
# 주인은 chunker 이고(정본 = docs/tsg/build/standards/chunking_standards.md), 아래 import 에서 받는다.

# 5 WG 공통 chunker 라이브러리 import (scripts/common)
import sys as _sys
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.atomic_io import write_json_atomic
from common.chunker import split_giant_section_v2 as _split_v2
from common.chunker import HARD_MAX_DEFAULT as HARD_MAX
from common.chunker import count_tokens as _encoder_tokens


# =============================================================================
# Data classes
# =============================================================================

@dataclass
class SectionChunk:
    """Vector DB용 Section 데이터."""
    section_id: str
    spec_number: str
    section_number: str
    section_title: str
    level: int
    is_void: bool = False
    is_asn1: bool = False  # ASN.1 정의 섹션
    parent_section_id: str | None = None
    child_section_ids: list[str] = field(default_factory=list)
    body_paragraphs: list[str] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)
    table_captions: list[str] = field(default_factory=list)
    figure_captions: list[str] = field(default_factory=list)
    blocks: list[str] = field(default_factory=list)  # 본문 · 캡션 · 표 글을 문서 차례로

    def put(self, part: list[str], text: str) -> None:
        """갈래 목록(`part`)과 문서 차례(`blocks`)에 함께 넣는다."""
        part.append(text)
        self.blocks.append(text)


# =============================================================================
# Heading parsing, hierarchy, void/ASN.1 detection
# =============================================================================

def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    """Heading에서 sectionNumber, sectionTitle 추출."""
    text = text.strip()

    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)

    # 번호 문법 · 정규화 · 범위 제목 거절은 5 WG 공통 `common/ts_section_number.py` 한 자리에 있다.
    return ts_section_number.split_heading(text)


def _normalize(text: str) -> str:
    """Normalize: collapse whitespace."""
    return re.sub(r'\s+', ' ', text).strip()


def detect_void_sections(sections: list[SectionChunk]) -> int:
    """Void 섹션 감지. Spec §2.3: 제목/본문에 'void' 포함."""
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


def is_asn1_heading(text: str) -> bool:
    """대시로 시작하는 ASN.1 후보 제목. 실제 제외는 뒤 본문 정의를 대조한다."""
    stripped = text.strip()
    # U+2013 EN DASH 또는 U+002D HYPHEN-MINUS
    return stripped.startswith('–') or stripped.startswith('-\t') or stripped.startswith('- ')


_ASN1_ASSIGNMENT_RE = re.compile(
    r"(?m)^[ \t]*[A-Za-z][A-Za-z0-9-]*(?:[ \t]+[A-Za-z][A-Za-z0-9-]*)?[ \t]*::=\s*\S"
)
_ASN1_MODULE_RE = re.compile(
    r"(?m)^[ \t]*[A-Za-z][A-Za-z0-9-]*[ \t]+DEFINITIONS\b[^\n]*::=[ \t]*BEGIN\b"
)


def _has_asn1_definition(blocks, index: int, doc, seq) -> bool:
    """다음 제목 전의 독립 코드 문단을 대조한다. 표 칸과 캡션은 정의 근거가 아니다."""
    for child in blocks[index + 1:]:
        if child.tag.rsplit('}', 1)[-1] != 'p':
            continue
        para = Paragraph(child, doc)
        style = para.style.name if para.style else ""
        if style in HEADING_LEVEL_MAP:
            return False
        if style in ("TH", "TF") or style.lower().startswith("toc"):
            continue
        text = docx_text.final_text(para)
        if text and seq.promote(text, ts_section_number.following_texts(para)):
            return False
        if _ASN1_ASSIGNMENT_RE.search(text) or _ASN1_MODULE_RE.search(text):
            return True
    return False


# =============================================================================
# Phase-7 텍스트 추출 함수
# =============================================================================

def _chunk_boxed(p) -> str:
    """본문 · 표 칸 문단의 청크 글 — 문단 글(`docx_text.chunk_text`) 다음 줄에 그 문단에 연결된 부동 텍스트 상자
    (`w:txbxContent`) 글을 붙인다(`docx_text.boxed_text`, Phase-6 기고문 파서와 같은 읽기).

    `docx_text.chunk_text` 는 글상자를 읽지 않는다. `mc:AlternateContent` 는 한 벌만 읽고, 도형 묶음 · 그리기 캔버스
    안 글상자는 그림 안 라벨이라 넣지 않는다(`docx_text.box_text`).

    첫 절 제목 앞(표지) 문단은 절이 없어 버리므로, 그 문단의 글상자(표지의 제목 · 주소 · 저작권 상자)도 들지 않는다.
    """
    return docx_text.boxed_text(p, read=ts_search_renderer.read)


def _put_box(section, p) -> None:
    """제목 · 표 제목(TH) · 그림 제목(TF) 문단에 연결된 부동 텍스트 상자 글을 절 본문 문단으로 넣는다.

    제목 인식에는 원문 문단 텍스트를 사용하고, 캡션과 글상자는 문서의 검색 렌더러로 읽는다. 제목 문단은 새 절을
    세웠을 때만 부르므로, 절을 세우지 않고 건너뛴 제목 문단의 글상자는 들지 않는다.
    """
    if section is None:
        return
    box = docx_text.box_text(p, read=ts_search_renderer.read)
    if box:
        section.put(section.body_paragraphs, box)


def extract_table_cell_text(tbl_element, row_sep: str = "\n") -> str:
    """w:tbl XML 요소에서 셀 텍스트 추출.
    Spec §1.4: 테이블 셀 텍스트 → 해당 Section 청크에 포함.
    행 · 칸은 `docx_text.table_rows` 로 읽는다 — 칸 안 문단(`_chunk_boxed` — 문단 글과 그 문단에 연결된 부동 텍스트 상자 글)과 문단 안 줄바꿈은 빈칸으로,
    비지 않은 칸은 ` | ` 로 잇는다. 세로로 합친 칸(`w:vMerge`)의 이어지는 행에는 합친 칸의 글을 넣고, 칸 안 표는
    같은 꼴의 행을 ` ; ` 로 이어 칸 글 한 줄로 넣는다.
    주의: 행 · 칸을 `findall(w:tr)` · `findall(w:tc)` 로 직접 돌면 세로 합침이 이어지는 행에 머리글 없는 값만 남고, 칸 안
    줄바꿈(`w:br`)이 표의 한 행을 여러 줄로 가른다. 표본 TS 55 문서의 표 28,363 개 가운데 6,716 개의 글이 옛 읽기와 다르다 — 세로 합침이 든
    표 5,893 · 칸 안 줄바꿈만 다른 표 823(칸 안 표가 든 2 개는 세로 합침 쪽과 겹친다). 지운 행 93 개는 글 조각이 모두 지운 글(`w:del`)이라
    옛 읽기에서도 빠졌다.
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
    Change History 와 References(2절)를 제외한다. Foreword 는 파싱 루프가, Void 는
    detect_void_sections 가 따로 거른다.
    """
    title_lower = sec_title.strip().lower()
    if "change history" in title_lower:
        return "change_history"
    if sec_num == "2" and "reference" in title_lower:
        return "references"
    return None


def is_container_section(section: SectionChunk) -> bool:
    """컨테이너 섹션 판별: 본문 0 + 테이블 텍스트 0.
    Spec §1.4: 하위 섹션만 있고 자체 본문 없는 구조적 섹션.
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
    """Spec P7-V14: hard_max 강제. 값도 분할도 chunker 가 주인이다."""
    return _split_v2(paragraphs, target=target, overlap=overlap, hard_max=HARD_MAX)


# =============================================================================
# 메인 파싱 로직
# =============================================================================

@ts_search_renderer.document_styles
def _parse_part(spec_number: str, docx_path: Path,
                seq: ts_section_number.HeadingSequence) -> tuple[list[SectionChunk], dict]:
    """TS DOCX를 파싱하여 SectionChunk 리스트 반환.

    대시 후보의 독립 본문 정의를 대조하여 ASN.1 정의 섹션을 제외한다.
    """
    doc = docx_text.open_document(str(docx_path))
    sections: list[SectionChunk] = []
    section_map: dict[str, SectionChunk] = {}
    current_section: SectionChunk | None = None
    in_foreword = False
    in_change_history = False
    in_asn1_section = False  # ASN.1 섹션 내부 여부
    asn1_level = 0           # ASN.1 섹션의 Heading 레벨
    asn1_parent: SectionChunk | None = None
    warnings: list[str] = []
    asn1_count = 0

    body = doc.element.body

    blocks = list(docx_text.iter_blocks(body))
    for block_index, child in enumerate(blocks):
        tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag

        # ── Paragraph 처리 ──
        if tag == 'p':
            para = Paragraph(child, doc)
            style_name = para.style.name if para.style else ""
            text = docx_text.final_text(para)
            # 부속서 머리(`Annex G (normative):`) 다음 문단에 따로 적힌 제목. 머리가 제목으로 가져갔다.
            if seq.is_annex_title(para):
                continue

            # 절 제목을 본문 스타일로 적은 문단. 문서 순서가 번호를 다음 자리로 증명할 때만 절로 세운다.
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
                raw_text = text  # ASN.1 판별용 원문

                # 정의의 하위 제목은 제외하고 같은 높이나 상위 제목에서 이전 번호절로 돌아간다.
                if in_asn1_section:
                    if level > asn1_level:
                        continue
                    in_asn1_section = False
                    current_section = asn1_parent
                    asn1_parent = None

                dashed = is_asn1_heading(raw_text)
                if dashed and _has_asn1_definition(blocks, block_index, doc, seq):
                    in_asn1_section = True
                    asn1_level = level
                    asn1_count += 1
                    asn1_parent = current_section
                    current_section = None
                    continue

                # 시험 기본값 제목은 번호절의 본문이다. 붙은 메모 뒤 번호는 기존 순서 검사를 거친다.
                recovered = seq.recover(text) if dashed else None
                if dashed and recovered is None and text.count('\t') > 1:
                    head, title = text.rsplit('\t', 1)
                    recovered = seq.recover(head.replace('\t', ' ') + '\t' + title)
                if dashed and recovered is None:
                    if current_section and not (in_foreword or in_change_history):
                        heading_text = _chunk_boxed(child)
                        if heading_text:
                            current_section.put(current_section.body_paragraphs, heading_text)
                    continue
                if recovered:
                    sec_num, sec_title, lead = recovered
                    warnings.append(f"Recovered section number: '{text[:60]}' -> '{sec_num}'")
                    if current_section and lead:
                        current_section.put(current_section.body_paragraphs, ts_search_renderer.fragment(para, lead))
                else:
                    sec_num, sec_title = promoted or parse_heading_text(text, style_name)
                if sec_num and not sec_title:
                    sec_title = seq.take_annex_title(text, para)
                    if sec_title:
                        warnings.append(f"Annex title from next paragraph: '{sec_num}' ({sec_title[:60]})")
                # 청크로 싣지 않는 절(ASN.1 · 변경 이력 · References)도 번호 순서에는 남긴다. phase-3 파서와 같은
                # 순서를 보아야 두 파서가 같은 제목을 되살리고 같은 문단을 절로 세운다.
                seq.accept(sec_num)

                if not sec_num:
                    if "foreword" in text.lower():
                        in_foreword = True
                        current_section = None
                    continue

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
                    # 같은 번호의 제목이 다시 나오면 뒤따르는 본문은 그 번호의 절 몫이다 — 직전 절에 붙이지 않는다.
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
                # 제목 문단에 연결된 부동 텍스트 상자 글은 제목이 아니라 이 절 본문으로
                if not (in_foreword or in_change_history or in_asn1_section):
                    _put_box(current_section, child)

            # -- Table caption (TH style) --
            elif style_name == "TH":
                if current_section and text and not in_asn1_section:
                    current_section.put(current_section.table_captions, _normalize(ts_search_renderer.read(child)))
                if not (in_foreword or in_change_history or in_asn1_section):
                    _put_box(current_section, child)

            # -- Figure caption (TF style) --
            elif style_name == "TF":
                if current_section and text and not in_asn1_section:
                    current_section.put(current_section.figure_captions, _normalize(ts_search_renderer.read(child)))
                if not (in_foreword or in_change_history or in_asn1_section):
                    _put_box(current_section, child)

            # -- Body paragraph --
            else:
                if in_foreword or in_change_history or in_asn1_section:
                    continue
                if current_section:
                    clean_text = _chunk_boxed(child)
                    if clean_text:
                        current_section.put(current_section.body_paragraphs, clean_text)

        # ── Table 처리 ──
        elif tag == 'tbl':
            if in_foreword or in_change_history or in_asn1_section:
                continue
            if current_section:
                cell_text = extract_table_cell_text(child)
                if cell_text:
                    current_section.put(current_section.table_texts, cell_text)

    # Void 섹션 감지
    void_count = detect_void_sections(sections)

    parse_info = {
        "warnings": warnings,
        "asn1_excluded": asn1_count,
        "void_count": void_count,
    }

    if warnings:
        print(f"    Warnings ({len(warnings)}):")
        for w in warnings[:5]:
            print(f"      - {w}")
        if len(warnings) > 5:
            print(f"      ... and {len(warnings) - 5} more")

    return sections, parse_info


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


def table_figure_flags(section: SectionChunk, text: str | None = None) -> tuple[bool, bool]:
    """청크 글에 표 · 그림 줄이 실렸는가 → (hasTables, hasFigures).

    hasTables 는 표 행 줄(`table_texts`)이나 표 제목(`TH`) 줄(`table_captions`)이, hasFigures 는 그림 제목(`TF`) 줄
    (`figure_captions`)이 청크 글에 들었을 때만 참이다(RAN5 Phase-8 CR 파서 `extract_text_proposal` 과 같은 뜻).
    그림을 놓는 문단도 `TH` 서식이지만 글이 없어 줄을 내지 않고, 글이 모두 지워졌거나 빈 표도 줄을 내지 않으므로
    둘 다 판정을 세우지 않는다. 그림 자체(`w:drawing`)는 보지 않는다 — 제목 없는 그림은 거짓이다.

    text 가 없으면 절 글 전체(한 청크)로 판정한다. 큰 절을 나눈 청크는 그 청크 글의 줄로 판정한다 — 줄이 표 · 그림
    갈래 글의 한 줄과 같거나, 어느 갈래 글의 줄과도 같지 않은 잘린 조각이면 그 조각이 표 · 그림 갈래 글 안에 든다.
    주의: 절 단위 판정을 나눈 청크마다 그대로 실으면, 표 · 그림이 없는 앞뒤 청크도 참으로 걸러진다.
    """
    tables = section.table_texts + section.table_captions
    if text is None:
        return bool(tables), bool(section.figure_captions)
    whole = {x for b in section.blocks for x in b.split("\n")}

    def carries(parts: list[str]) -> bool:
        own = {x for b in parts for x in b.split("\n")}
        return any(line in own or (line and line not in whole and any(line in b for b in parts))
                   for line in text.split("\n"))

    return carries(tables), carries(section.figure_captions)


def generate_chunks(sections: list[SectionChunk], spec_number: str, *, source_context=None) -> tuple[list[dict], dict]:
    """SectionChunk → 최종 chunks 리스트 변환 (분할 포함)."""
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
        if section.is_void:
            stats["excludedVoid"] += 1
            continue

        if is_container_section(section):
            stats["excludedContainer"] += 1
            continue

        stats["chunkTargetSections"] += 1

        # 부속서 절은 번호가 대문자로 시작한다(`A.3.1.7`). Phase-9 TR 파서의 isAnnex 와 같은 번호 문법이다.
        # 주의: 적재기는 이 키를 기본값 없이 읽는다. 예전처럼 기본값 거짓을 두면 부속서 절도 모두 본문 절로 걸러진다.
        is_annex = bool(ts_section_number.ANNEX_NUM_RE.match(section.section_number))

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

        # Spec §3.1: 10K+ 토큰 → 분할
        # 그 아래라도 실제 인코더 토큰이 HARD_MAX(P7-V11, 단일 chunk 절대 최대)를 넘으면 같은 문단 경계 분할로 보낸다.
        over_hard_max = tokens < SPLIT_THRESHOLD and tokens > HARD_MAX
        if tokens >= SPLIT_THRESHOLD or over_hard_max:
            stats["hardMaxSections" if over_hard_max else "giantSections"] += 1

            if section.child_section_ids:
                print(f"    [INFO] Giant section {section.section_id} has "
                      f"{len(section.child_section_ids)} children, "
                      f"own body={tokens} tokens → paragraph split")

            all_paragraphs = section.blocks
            split_texts = split_giant_section(all_paragraphs)
            total_chunks = len(split_texts)

            for idx, chunk_text in enumerate(split_texts, 1):
                chunk_id = f"{section.section_id}-{idx:03d}"
                has_tables, has_figures = table_figure_flags(section, chunk_text)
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
                    "hasTables": has_tables,
                    "hasFigures": has_figures,
                    "isAnnex": is_annex,
                })
        else:
            chunk_id = f"{section.section_id}-001"
            has_tables, has_figures = table_figure_flags(section)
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
                "hasTables": has_tables,
                "hasFigures": has_figures,
                "isAnnex": is_annex,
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
        chunks = qualify_producer_chunks(chunks, "RAN5", spec_number, release, source_files, PROJECT_ROOT)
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
    print("Phase-7 Step-1: TS Section Body Text Parser (RAN5)")
    print(f"  TS count: {len(TS_SPECS)}")
    print("=" * 60)

    total_chunks = 0
    total_sections = 0
    total_excluded = 0
    total_giant = 0
    total_asn1 = 0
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
        notes = [w for w in parse_info["warnings"] if w.startswith("Cross-part duplicate")]
        if notes:
            print(f"    Cross-part duplicates ({len(notes)}):")
            for note in notes[:5]:
                print(f"      - {note}")
            if len(notes) > 5:
                print(f"      ... and {len(notes) - 5} more")
        asn1_excluded = parse_info["asn1_excluded"]

        # 2. 청크 생성
        from ts_source_context_publication import producer_source_context
        context = producer_source_context("RAN5", spec_number, release, parts, PROJECT_ROOT)
        chunks, stats = generate_chunks(sections, spec_number, source_context=context)
        stats["excludedASN1"] = asn1_excluded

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
        print(f"    Giant sections: {stats['giantSections']}")
        print(f"    Total chunks: {stats['totalChunks']}")
        print(f"    Saved: {out_path}")

        total_chunks += stats["totalChunks"]
        total_sections += stats["totalSections"]
        total_excluded += excluded
        total_giant += stats["giantSections"]
        total_asn1 += asn1_excluded
        all_stats[spec_number] = stats

    # 전체 요약
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    print(f"  TS parsed: {len(all_stats)}/{len(TS_SPECS)}")
    print(f"  Total sections (parsed): {total_sections}")
    print(f"  Total excluded (void+container): {total_excluded}")
    print(f"  Total chunk targets: {total_sections - total_excluded}")
    print(f"  Total giant sections: {total_giant}")
    print(f"  Total chunks: {total_chunks}")

    # 대상 TS 하나라도 실패했으면 요약을 다시 쓰지 않고 멈춘다. 다시 쓰면 실패한 spec 이 perSpec · sources 에서
    # 조용히 빠지고 합계가 일부 합으로 바뀌어, 보존된 chunks.json 과 요약이 어긋난다.
    if missing:
        sys.exit(f"대상 TS {len(missing)}개를 읽지 못했다: {', '.join(missing)}")

    # 전체 요약 저장
    summary_path = OUTPUT_DIR / "parse_summary.json"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_json_atomic(summary_path, {'parseDate': datetime.now().isoformat(), 'totalSections': total_sections, 'totalASN1Excluded': total_asn1, 'totalExcluded': total_excluded, 'totalChunkTargets': total_sections - total_excluded, 'totalGiantSections': total_giant, 'totalChunks': total_chunks, 'perSpec': all_stats, 'sources': sources})
    print(f"\n  Summary saved: {summary_path}")


if __name__ == "__main__":
    main()
