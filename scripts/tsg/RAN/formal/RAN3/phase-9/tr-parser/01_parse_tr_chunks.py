#!/usr/bin/env python3
"""
Phase-9 Step-1: TR Section Body Text Parser for Vector DB.

Spec: docs/tsg/RAN/formal/RAN3/phase-9/design-spec/tdoc_vectordb_specs(TR).md

Phase-7 파서(01_parse_ts_sections.py)의 heading·본문 처리 패턴을 사용하면서
TR 특성(Introduction 처리, Definitions 제외, 분할 Annex 합류)을 추가.

Phase-7과의 차이:
  - Introduction: 번호 없는 heading → sectionNumber="Introduction", level=1 (Spec §3.5.4)
  - Definitions: Section 3 + 하위(3.x) 전체 제외 (Spec §2.5.2)
  - Heading 7 지원: TR은 TS보다 깊은 계층 (H1~H7)
  - 분할 Annex: TR 폴더의 별도 Annex docx → 부모 TR에 합류 (RAN3 TR 에는 해당 파일 없음, Spec §2.2)
  - 메타데이터: release, status, isAnnex, sourceFile 추가

Input:  ontology/input/tsg/RAN/formal/TR/RAN3/{trNumber}/*.docx
Output: vectordb/parsed/tr/RAN3/{trNumber}/chunks.json
"""

import json
import sys
import logging
import tempfile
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
import docx_pick  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN3"
OUTPUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "RAN3"
METADATA_PATH = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN3" / "tr_documents.json")
LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-9"

# === 정규 프로세스 hardening ===
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import enforce_hard_max as _enforce_hard_max, HARD_MAX_DEFAULT as _HARD_MAX_TOK


# Spec §2.9 '파싱 관련 용어 정의': Heading style -> level mapping (Phase-7 확장 + Heading 7)
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5,
    "H6": 6, "Heading 6": 6,
    "Heading 7": 7,                    # Phase-9 추가: TR은 H7까지 사용
    "Heading 8": 1, "Heading 9": 1,   # Annex headings -> level 1
}

ANNEX_STYLES = {"Heading 8", "Heading 9"}


# Spec §3.2 '청크 크기 제한': 청킹 파라미터 (Spec 은 값을 '구현 설정 참조'로 둔다)
SPLIT_THRESHOLD = 10_000   # Spec §3.2: 분할 임계값
SPLIT_TARGET = 2_000       # Spec §3.2: 분할 시 조각 크기
SPLIT_OVERLAP = 100        # Spec §3.2: 오버랩
MIN_CHUNK_TOKENS = 50      # Spec §3.2: 최소 청크


# =============================================================================
# Logging
# =============================================================================

def configure_logging() -> None:
    """실제 파싱 실행 때만 로그를 준비한다."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / "01_parse_tr_chunks.log", mode="w",
                                encoding="utf-8"),
            logging.StreamHandler()
        ]
    )


logger = logging.getLogger(__name__)


# =============================================================================
# Data classes
# =============================================================================

@dataclass
class TRSectionChunk:
    """Vector DB용 TR Section 데이터 (Spec §3.3)."""
    tr_section_id: str             # "38.769-4.2.1" (auto-generated)
    tr_number: str                 # "38.769"
    section_number: str            # "4.2.1" or "Introduction"
    section_title: str
    level: int
    is_void: bool = False
    is_annex: bool = False
    parent_tr_section_id: str | None = None
    child_section_ids: list[str] = field(default_factory=list)
    body_paragraphs: list[str] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)
    blocks: list[str] = field(default_factory=list)  # 본문 · 캡션 · 표 글을 문서 차례로
    source_file: str = ""

    def put(self, part: list[str], text: str) -> None:
        """갈래 목록(`part`)과 문서 차례(`blocks`)에 함께 넣는다."""
        part.append(text)
        self.blocks.append(text)


# =============================================================================
# Phase-7 재활용 함수 (heading parsing, void detection)
# =============================================================================

def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    """Heading에서 sectionNumber, sectionTitle 추출. (Phase-7 동일)"""
    text = text.strip()

    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)

    # Tab-separated: "4.3\tFrame structure"
    # 번호 문법 · 정규화 · 범위 제목 거절은 5 WG 공통 `common/ts_section_number.py` 한 자리에 있다.
    return ts_section_number.split_heading(text)


def detect_void_sections(sections: list[TRSectionChunk]) -> int:
    """Void 섹션 감지 (Phase-7 동일). Spec §2.5.2: Heading 텍스트에 'void' 포함."""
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
# 텍스트 추출 함수 (Phase-7 동일)
# =============================================================================

def _chunk_boxed(p) -> str:
    """본문 · 표 칸 문단의 청크 글 — 문단 글(`docx_text.chunk_text`) 다음 줄에 그 문단에 연결된 부동 텍스트 상자
    (`w:txbxContent`) 글을 붙인다(`docx_text.boxed_text`, Phase-6 기고문 파서와 같은 읽기).

    `docx_text.chunk_text` 는 글상자를 읽지 않는다. `mc:AlternateContent` 는 한 벌만 읽고, 도형 묶음 · 그리기 캔버스
    안 글상자는 그림 안 라벨이라 넣지 않는다(`docx_text.box_text`).

    첫 절 제목 앞(표지) 문단은 절이 없어 버리므로, 그 문단의 글상자(표지의 제목 · 주소 · 저작권 상자)도 들지 않는다.
    """
    return docx_text.boxed_text(p, read=docx_text.chunk_text)


def _put_box(section, p) -> None:
    """새 절을 생성한 제목 문단에 연결된 부동 텍스트 상자 글을 절 본문 문단으로 넣는다.

    제목 글은 지금 읽기(`docx_text.final_text`) 그대로 두고, 글상자 글만 본문에 더한다. 제목 문단은 새 절을
    세웠을 때만 부르므로, 절을 세우지 않고 건너뛴 제목 문단의 글상자는 들지 않는다. 이 파서는 표 제목(TH) ·
    그림 제목(TF) 문단을 따로 가르지 않으므로, 그 문단과 글상자는 본문 문단 길(`_chunk_boxed`)로 읽힌다.
    """
    if section is None:
        return
    box = docx_text.box_text(p, read=docx_text.chunk_text)
    if box:
        section.put(section.body_paragraphs, box)


def extract_table_cell_text(tbl_element, row_sep: str = "\n") -> str:
    """w:tbl XML 요소에서 셀 텍스트 추출 (Phase-7 동일).

    행 · 칸은 `docx_text.table_rows` 로 읽는다 — 칸 안 문단(`_chunk_boxed` — 문단 글과 그 문단에 연결된 부동 텍스트 상자 글)과 문단 안 줄바꿈은 빈칸으로,
    비지 않은 칸은 ` | ` 로 잇는다. 세로로 합친 칸(`w:vMerge`)의 이어지는 행에는 합친 칸의 글을 넣고, 칸 안 표는
    같은 꼴의 행을 ` ; ` 로 이어 칸 글 한 줄로 넣는다.
    주의: 행 · 칸을 `findall(w:tr)` · `findall(w:tc)` 로 직접 돌면 세로 합침이 이어지는 행에 머리글 없는 값만 남고, 칸 안
    줄바꿈(`w:br`)이 표의 한 행을 여러 줄로 가른다. 표본 TR 13 문서의 표 94 개 가운데 35 개의 글이 옛 읽기와 다르다 — 세로 합침이 든 표 20 ·
    칸 안 줄바꿈만 다른 표 15.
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
# Section 제외 판별 (Phase-9 확장)
# =============================================================================

def is_excluded_heading(sec_num: str, sec_title: str) -> str | None:
    """제외 대상 섹션인지 판별 (Spec §2.5.2 적용 순서).

    Returns: 제외 사유 문자열 또는 None.
    주의: Foreword는 별도 처리 (번호 없는 heading).
          Definitions는 in_definitions 플래그로 처리.
    """
    title_lower = sec_title.strip().lower()

    # Change History
    if "change history" in title_lower:
        return "change_history"

    # References (Section 2)
    if sec_num == "2" and "reference" in title_lower:
        return "references"

    # Definitions (Section 3) — Spec §2.5.2
    if sec_num == "3" and ("definition" in title_lower or "abbreviation" in title_lower):
        return "definitions"

    return None


def is_container_section(section: TRSectionChunk) -> bool:
    """컨테이너 섹션 판별: 본문 0 + 테이블 텍스트 0 (Phase-7 동일)."""
    body = " ".join(section.body_paragraphs).strip()
    table = " ".join(section.table_texts).strip()
    return not body and not table


# =============================================================================
# 토큰 카운팅 & 청크 분할 (Phase-7 동일)
# =============================================================================

def count_tokens(text: str) -> int:
    """토큰 수 추정. Spec §2.1: len(text) // 4."""
    return len(text) // 4


def split_giant_section(paragraphs: list[str], target: int = SPLIT_TARGET,
                        overlap: int = SPLIT_OVERLAP) -> list[str]:
    """초대형 섹션(10K+)을 문단 경계에서 분할 (Phase-7 동일)."""
    if not paragraphs:
        return []

    chunks = []
    current_paras: list[str] = []
    current_tokens = 0

    for para in paragraphs:
        para_tokens = count_tokens(para)

        if current_tokens + para_tokens > target and current_paras:
            chunks.append("\n".join(current_paras))

            # 오버랩: 마지막 문단들을 다음 청크에 포함
            overlap_paras: list[str] = []
            overlap_tokens = 0
            for p in reversed(current_paras):
                pt = count_tokens(p)
                if overlap_tokens + pt > overlap:
                    if not overlap_paras:
                        char_limit = overlap * 4
                        overlap_paras = [p[-char_limit:]]
                        overlap_tokens = count_tokens(overlap_paras[0])
                    break
                overlap_paras.insert(0, p)
                overlap_tokens += pt

            current_paras = overlap_paras + [para]
            current_tokens = overlap_tokens + para_tokens
        else:
            current_paras.append(para)
            current_tokens += para_tokens

    if current_paras:
        chunks.append("\n".join(current_paras))

    return chunks


# =============================================================================
# TR 파일 탐색 (Phase-9 신규)
# =============================================================================

def discover_tr_files() -> dict[str, dict]:
    """TR 디렉토리를 스캔하여 파일 분류.

    Returns: {trNumber: {"main": Path, "annexes": [Path], "excluded": [Path]}}
    """
    result = {}

    for tr_dir in sorted(INPUT_DIR.iterdir()):
        if not tr_dir.is_dir():
            continue

        tr_number = tr_dir.name


        docx_files = sorted(
            (f for f in tr_dir.iterdir()
             if f.is_file() and f.suffix.lower() == ".docx"),
            key=lambda f: f.name.lower(),
        )

        main_file = None
        annexes = []
        excluded = []
        candidates = []

        for f in docx_files:
            fname = f.name

            # Spec §2.3 '제외 파일': R3-* (Draft Tdoc)
            if fname.startswith("R3-"):
                excluded.append(f)
                continue

            # Spec §2.3 '제외 파일': *_rm.* (Redline)
            if "_rm." in fname.lower():
                excluded.append(f)
                continue

            # Annex 파일 분류 (case-insensitive)
            if "annex" in fname.lower():
                annexes.append(f)
                continue

            candidates.append(f)

        # 표지(`… Cover page.docx`)도 이름에 TR 번호가 들어가 본문 후보에 섞인다. 본문 후보가
        # 남으면 표지는 제외 목록으로 보내고 본문 가운데서 고른다(docx_pick).
        body = docx_pick.prefer_body(candidates)
        excluded.extend(f for f in candidates if f not in body)
        for f in body:
            # _cl. 우선 선택 (38.760-1: cl > 원본)
            if main_file is None or "_cl." in f.name.lower():
                main_file = f

        if main_file:
            result[tr_number] = {
                "main": main_file,
                "annexes": annexes,
                "excluded": excluded,
            }
        else:
            logger.warning(f"  [WARN] {tr_number}: No main DOCX file found")
            if excluded:
                logger.info(f"    Excluded files: {[f.name for f in excluded]}")

    return result


# =============================================================================
# TR 메타데이터 로드 (Phase-9 신규)
# =============================================================================

def load_tr_metadata() -> dict[str, dict]:
    """Phase-5 tr_documents.json에서 release/status 로드.

    Returns: {trNumber: {"release": str, "status": str}}
    """
    if not METADATA_PATH.exists():
        # Phase-5 메타데이터는 이 단계의 입력이다. 없을 때 빈 사전으로 계속하면 모든 TR 의 청크가
        # release·status 없이 다시 쓰여 기존 값이 지워지므로 여기서 멈춘다.
        raise SystemExit(f"TR metadata not found: {METADATA_PATH}")

    with open(METADATA_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    metadata = {}
    # 정정: RAN3 tr_documents.json top-level key는 "documents" (실측)
    # (RAN2/5 동일 패턴. RAN1만 "technicalReports" 사용)
    trs = data.get("documents") if isinstance(data, dict) else None
    # 파일이 있어도 TR 목록 키가 없거나 목록이 아니면 빈 사전으로 계속하지 않는다. 파일이 없을 때와 같이
    # 모든 TR 의 청크가 release·status 없이 다시 쓰여 기존 값이 지워진다.
    if not isinstance(trs, list):
        raise SystemExit(f"TR metadata has no documents list: {METADATA_PATH}")
    for tr in trs:
        tr_num = tr.get("trNumber", "")
        if tr_num:
            metadata[tr_num] = {
                "release": tr.get("targetRelease", ""),
                "status": tr.get("trStatus", ""),
            }

    return metadata


# =============================================================================
# 메인 파싱 로직 (Phase-7 기반 + Phase-9 확장)
# =============================================================================

def _parse_part(tr_number: str, docx_path: Path, seq: ts_section_number.HeadingSequence,
                force_annex: bool = False) -> list[TRSectionChunk]:
    """TR DOCX 한 파트를 파싱한다. 계층과 void 표시는 `_finish` 가 문서 단위로 건다.

    Args:
        tr_number: TR 번호 (예: "38.769")
        docx_path: DOCX 파일 경로
        force_annex: True이면 모든 섹션을 is_annex=True로 마킹 (분할 Annex 파일용)
    """
    seq.new_part()
    doc = docx_text.open_document(str(docx_path))
    sections: list[TRSectionChunk] = []
    section_map: dict[str, TRSectionChunk] = {}
    current_section: TRSectionChunk | None = None
    in_foreword = False
    in_change_history = False
    in_definitions = False    # Phase-9 추가: Definitions(§3) 전체 제외
    warnings: list[str] = []
    source_file = docx_path.name

    body = doc.element.body

    for child in docx_text.iter_blocks(body):
        # 본문 내용 제어는 읽되, 기존에 제외하던 목차 내용 제어의 블록은 건너뛴다.
        if child.xpath("ancestor::w:sdt[w:sdtPr//w:docPartGallery[@w:val='Table of Contents']]"):
            continue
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
                sec_num, sec_title = promoted or parse_heading_text(text, style_name)
                if sec_num and not sec_title:
                    sec_title = seq.take_annex_title(text, para)
                    if sec_title:
                        warnings.append(f"Annex title from next paragraph: '{sec_num}' ({sec_title[:60]})")
                # 청크로 싣지 않는 절(Definitions · 변경 이력 · References)도 번호 순서에는 남긴다.
                seq.accept(sec_num)

                # Phase-9: Introduction 처리 (Spec §3.5.4)
                # Phase-7은 번호 없는 heading을 continue로 건너뜀
                # Phase-9는 Introduction을 감지하여 섹션 생성
                if not sec_num:
                    if "foreword" in text.lower():
                        in_foreword = True
                        current_section = None
                        continue
                    elif "introduction" in text.lower():
                        # Spec §3.5.4: level=1, sectionNumber="Introduction"
                        sec_num = "Introduction"
                        sec_title = "Introduction"
                        level = 1
                        in_foreword = False
                    else:
                        continue

                # Foreword 이후 첫 유효 섹션 → foreword 종료
                in_foreword = False

                # Phase-9: Definitions 리셋 — 다음 level-1 heading 도달 시
                # (Spec §2.5.2: level 기반 판단, "4" 문자열 비교가 아님)
                if in_definitions:
                    if level == 1 and sec_num != "3":
                        in_definitions = False
                    else:
                        # Section 3 하위 → 계속 제외
                        continue

                # 제외 대상 확인 (Spec §2.5.2 적용 순서)
                exclude_reason = is_excluded_heading(sec_num, sec_title)
                if exclude_reason == "change_history":
                    in_change_history = True
                    current_section = None
                    continue
                if exclude_reason == "references":
                    current_section = None
                    continue
                if exclude_reason == "definitions":
                    in_definitions = True
                    current_section = None
                    continue

                # Change History 이후 모든 내용 무시
                if in_change_history:
                    continue

                # Trailing dot 제거 (예: "10." → "10")
                sec_num = sec_num.rstrip('.')

                # 섹션 번호 형식 검증 (Introduction은 특수)
                if sec_num != "Introduction":
                    valid = ts_section_number.is_section_number(sec_num)
                    if not valid:
                        rec = seq.recover(text)
                        if rec is None:
                            warnings.append(f"Invalid section number: '{sec_num}' ({text[:60]})")
                            continue
                        warnings.append(f"Recovered section number: '{sec_num}' -> '{rec[0]}' ({text[:60]})")
                        sec_num, sec_title, lead = rec
                        if current_section and lead:
                            current_section.put(current_section.body_paragraphs, lead)

                # isAnnex 판별
                is_annex = (force_annex
                            or style_name in ANNEX_STYLES
                            or bool(ts_section_number.ANNEX_NUM_RE.match(sec_num)))

                sec_id = f"{tr_number}-{sec_num}"
                if sec_id in section_map:
                    warnings.append(f"Duplicate section ID: {sec_id}")
                    # 같은 번호의 제목이 다시 나오면 뒤따르는 본문은 그 번호의 절 몫이다 — 직전 절에 붙이지 않는다.
                    current_section = section_map[sec_id]
                    if promoted and promoted.lead:
                        current_section.put(current_section.body_paragraphs, promoted.lead)
                    seq.accept(sec_num)
                    continue

                section = TRSectionChunk(
                    tr_section_id=sec_id,
                    tr_number=tr_number,
                    section_number=sec_num,
                    section_title=sec_title,
                    level=level,
                    is_annex=is_annex,
                    source_file=source_file,
                )
                sections.append(section)
                section_map[sec_id] = section
                current_section = section
                if promoted and promoted.lead:
                    current_section.put(current_section.body_paragraphs, promoted.lead)
                seq.accept(sec_num)
                # 제목 문단에 연결된 부동 텍스트 상자 글은 제목이 아니라 이 절 본문으로
                if not (in_foreword or in_change_history or in_definitions):
                    _put_box(current_section, child)

            # -- Body paragraph --
            else:
                if in_foreword or in_change_history or in_definitions:
                    continue
                if current_section:
                    clean_text = _chunk_boxed(child)
                    if clean_text:
                        current_section.put(current_section.body_paragraphs, clean_text)

        # ── Table 처리 ──
        elif tag == 'tbl':
            if in_foreword or in_change_history or in_definitions:
                continue
            if current_section:
                cell_text = extract_table_cell_text(child)
                if cell_text:
                    current_section.put(current_section.table_texts, cell_text)

    if warnings:
        logger.info(f"    Warnings ({len(warnings)}):")
        for w in warnings[:5]:
            logger.info(f"      - {w}")
        if len(warnings) > 5:
            logger.info(f"      ... and {len(warnings) - 5} more")

    return sections


def _finish(sections: list[TRSectionChunk]) -> list[TRSectionChunk]:
    """절 계층과 void 표시. 파트를 모두 합친 문서에 한 번만 건다.

    계층은 번호상 조상으로 정한다(`common/ts_section_number.build_hierarchy`). 진입점이 이 단계까지 끝낸
    절 목록을 돌려주므로 호출자(main · 02 릴리스 파서 · phase-11 증분 갱신)는 따로 부르지 않는다.
    """
    ts_section_number.build_hierarchy(sections, id_attr="tr_section_id", parent_attr="parent_tr_section_id")
    detect_void_sections(sections)
    return sections


def parse_tr_for_vectordb(tr_number: str, docx_path: Path,
                          force_annex: bool = False) -> list[TRSectionChunk]:
    """TR DOCX 한 벌 → 계층과 void 표시까지 끝난 TRSectionChunk 리스트.

    Args:
        tr_number: TR 번호 (예: "38.769")
        docx_path: DOCX 파일 경로
        force_annex: True이면 모든 섹션을 is_annex=True로 마킹 (분할 Annex 파일용)
    """
    return _finish(_parse_part(tr_number, docx_path, ts_section_number.HeadingSequence(), force_annex))


# =============================================================================
# 분할 Annex 합류 (Phase-9 신규)
# =============================================================================

def parse_tr_with_annexes(tr_number: str, tr_info: dict) -> list[TRSectionChunk]:
    """메인 파일 + 분할 Annex 파일을 합쳐서 파싱. (RAN3 TR 에는 분할 Annex 파일이 없다 — Spec §2.2)"""

    # 1. 메인 파일 파싱
    main_path = tr_info["main"]
    logger.info(f"  Parsing main: {main_path.name}")
    # 메인과 분할 Annex 는 한 문서다 — 제목 순서를 이어 받고 계층은 합친 뒤 한 번 세운다.
    seq = ts_section_number.HeadingSequence()
    sections = _parse_part(tr_number, main_path, seq)

    # 2. 분할 Annex 파일 파싱
    # Main에 이미 있는 trSectionId는 annex에서 skip (중복 방지)
    main_ids = {s.tr_section_id for s in sections}
    annexes = tr_info.get("annexes", [])
    if annexes:
        logger.info(f"  Parsing {len(annexes)} annex files:")
        for annex_path in annexes:
            logger.info(f"    - {annex_path.name}")
            annex_sections = _parse_part(
                tr_number, annex_path, seq, force_annex=True)
            # 중복 제거: main에 이미 있는 section ID는 skip
            new_sections = []
            skipped = 0
            for s in annex_sections:
                if s.tr_section_id in main_ids:
                    skipped += 1
                else:
                    new_sections.append(s)
                    main_ids.add(s.tr_section_id)
            if skipped:
                logger.info(f"      → {len(annex_sections)} sections "
                           f"({skipped} skipped as duplicate with main)")
            else:
                logger.info(f"      → {len(annex_sections)} sections")
            sections.extend(new_sections)

    # 3. trSectionId 유일성 검증 (최종 확인)
    seen_ids = set()
    duplicates = []
    for s in sections:
        if s.tr_section_id in seen_ids:
            duplicates.append(s.tr_section_id)
        seen_ids.add(s.tr_section_id)

    if duplicates:
        logger.warning(f"  [WARN] {tr_number}: {len(duplicates)} duplicate "
                       f"trSectionIds after annex merge: {duplicates[:5]}")
    else:
        logger.info(f"  trSectionId uniqueness: OK ({len(seen_ids)} unique)")

    return _finish(sections)


# =============================================================================
# 청크 생성 (Phase-7 기반 + Phase-9 메타데이터 확장)
# =============================================================================

def assemble_section_text(section: TRSectionChunk) -> str:
    """Section의 모든 텍스트를 문서 차례(`blocks`)대로 결합.

    주의: 본문 · 캡션 · 표 글을 갈래별로 모아 이으면 표와 캡션이 섹션 끝으로 밀려 그 표를 설명하는 문장과
    떨어지고, 표가 여럿이면 캡션끼리 먼저 붙어 어느 캡션이 어느 표의 것인지 잃는다. 큰 섹션 분할도 같은
    차례(`blocks`)를 쓴다.
    """
    return "\n".join(section.blocks)


def generate_chunks(sections: list[TRSectionChunk], tr_number: str,
                    release: str, status: str) -> tuple[list[dict], dict]:
    """TRSectionChunk → 최종 chunks 리스트 변환 (분할 포함).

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
        "introductionCount": 0,
        "annexSections": 0,
        "tokenDistribution": {
            "0_100": 0, "100_500": 0, "500_1k": 0,
            "1k_2k": 0, "2k_5k": 0, "5k_10k": 0, "10k_plus": 0,
        },
    }

    for section in sections:
        # Void 섹션 제외 (Spec §2.5.2)
        if section.is_void:
            stats["excludedVoid"] += 1
            continue

        # 컨테이너 섹션 제외
        if is_container_section(section):
            stats["excludedContainer"] += 1
            continue

        stats["chunkTargetSections"] += 1
        sec_start = len(chunks)

        if section.is_annex:
            stats["annexSections"] += 1
        if section.section_number == "Introduction":
            stats["introductionCount"] += 1

        # 텍스트 조합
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

        # Spec §3.1.3: 10K+ 토큰 → 분할 (SPLIT_THRESHOLD)
        if tokens >= SPLIT_THRESHOLD:
            stats["giantSections"] += 1
            logger.info(f"    [GIANT] {section.tr_section_id}: "
                        f"{tokens} tokens → splitting")

            all_paragraphs = section.blocks
            split_texts = split_giant_section(all_paragraphs)

            # 분할 조각 중 MIN_CHUNK_TOKENS 미만 조각 병합 (Spec §3.2 '최소 청크'. 극소형 절 자체의 병합은 §3.9.1 에서 보류)
            merged_texts = _merge_small_chunks(split_texts)
            total_chunks = len(merged_texts)

            for idx, chunk_text in enumerate(merged_texts, 1):
                chunk_id = f"{section.tr_section_id}-{idx:03d}"
                chunks.append(_build_chunk_dict(
                    section, chunk_id, chunk_text, idx, total_chunks,
                    release, status))
        else:
            # 분할 없음: 1 Section = 1 Chunk
            chunk_id = f"{section.tr_section_id}-001"
            chunks.append(_build_chunk_dict(
                section, chunk_id, full_text, 1, 1, release, status))

        # 한도(HARD_MAX, 단일 chunk 절대 최대)는 저장·release 생성·Phase-11 적재가 함께 쓰는 이 함수의 산출에서 지킨다.
        # 위 분할은 len // 4 추정으로 재므로 촘촘한 표·수식 절은 실제 인코더 토큰으로 한도를 넘을 수 있다.
        # 절마다 따로 넘겨야 조각 번호(chunkIndex/totalChunks)가 절 안 순번으로 남는다.
        sec_chunks = chunks[sec_start:]
        fitted = _enforce_hard_max(sec_chunks, hard_max=_HARD_MAX_TOK)
        if len(fitted) != len(sec_chunks):
            stats["hardMaxSections"] += 1
        chunks[sec_start:] = fitted

    stats["totalChunks"] = len(chunks)
    return chunks, stats


def _merge_small_chunks(texts: list[str]) -> list[str]:
    """MIN_CHUNK_TOKENS 미만 청크를 이전 청크 뒤에 병합. 첫 청크는 작아도 그대로 둔다."""
    if len(texts) <= 1:
        return texts

    merged = []
    for t in texts:
        if merged and count_tokens(t) < MIN_CHUNK_TOKENS:
            # 이전 청크에 병합
            merged[-1] = merged[-1] + "\n" + t
        else:
            merged.append(t)

    # 마지막 청크가 너무 작으면 이전에 병합
    if len(merged) > 1 and count_tokens(merged[-1]) < MIN_CHUNK_TOKENS:
        merged[-2] = merged[-2] + "\n" + merged[-1]
        merged.pop()

    return merged


def _build_chunk_dict(section: TRSectionChunk, chunk_id: str, text: str,
                      chunk_index: int, total_chunks: int,
                      release: str, status: str) -> dict:
    """Spec §3.3 메타데이터 스키마에 맞는 chunk dict 생성."""
    return {
        "chunkId": chunk_id,
        "trSectionId": section.tr_section_id,
        "trNumber": section.tr_number,
        "sectionNumber": section.section_number,
        "sectionTitle": section.section_title,
        "level": section.level,
        "parentTrSectionId": section.parent_tr_section_id,
        "release": release,
        "status": status,
        "isAnnex": section.is_annex,
        "sourceFile": section.source_file,
        "chunkIndex": chunk_index,
        "totalChunks": total_chunks,
        "text": text,
        "tokenCount": count_tokens(text),
    }


# =============================================================================
# 출력
# =============================================================================

def save_chunks(chunks: list[dict], stats: dict, tr_number: str) -> Path:
    """chunks.json 저장."""
    out_dir = OUTPUT_DIR / tr_number
    out_dir.mkdir(parents=True, exist_ok=True)

    output = {
        "trNumber": tr_number,
        "parseDate": datetime.now().isoformat(),
        "stats": stats,
        "chunks": chunks,
    }

    out_path = out_dir / "chunks.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=out_dir,
                                         prefix=".chunks-", suffix=".tmp", delete=False) as f:
            temporary = Path(f.name)
            json.dump(output, f, ensure_ascii=False, indent=2)
        temporary.replace(out_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return out_path


# =============================================================================
# Main
# =============================================================================

def main():
    configure_logging()
    logger.info("=" * 60)
    logger.info("Phase-9 Step-1: TR Section Body Text Parser")
    logger.info("=" * 60)

    if not INPUT_DIR.is_dir():
        logger.error(f"TR input directory not found: {INPUT_DIR}")
        return 1

    # 1. TR 메타데이터 로드
    logger.info("\n[1] TR 메타데이터 로드")
    metadata = load_tr_metadata()
    logger.info(f"  Loaded metadata for {len(metadata)} TRs")

    # 2. TR 파일 탐색
    logger.info("\n[2] TR 파일 탐색")
    tr_files = discover_tr_files()
    logger.info(f"  Found {len(tr_files)} TRs with main files")

    total_annexes = sum(len(v["annexes"]) for v in tr_files.values())
    logger.info(f"  Total annex files: {total_annexes}")

    if not tr_files:
        logger.error("No TR main DOCX files found; existing outputs retained")
        return 1

    missing_metadata = sorted(set(tr_files) - set(metadata))
    if missing_metadata:
        logger.error("선택한 TR의 Phase-5 메타데이터가 없습니다: %s. 기존 출력을 보존합니다.",
                     ", ".join(missing_metadata))
        return 1

    # 3. 파싱 실행
    logger.info("\n[3] 파싱 시작")
    total_chunks = 0
    total_sections = 0
    total_excluded = 0
    total_giant = 0
    all_stats = {}
    all_tr_numbers = []

    for tr_number, tr_info in sorted(tr_files.items()):
        release = metadata.get(tr_number, {}).get("release", "")
        status = metadata.get(tr_number, {}).get("status", "")

        logger.info(f"\n  ── {tr_number} (release={release or 'N/A'}, "
                     f"status={status}) ──")

        # 파싱 (메인 + Annex 합류)
        sections = parse_tr_with_annexes(tr_number, tr_info)

        # 청크 생성
        chunks, stats = generate_chunks(sections, tr_number, release, status)
        if not chunks:
            logger.error(f"No chunks generated for {tr_number}; its previous output and summary retained")
            return 1

        # 저장
        out_path = save_chunks(chunks, stats, tr_number)

        # 통계 출력
        excluded = stats["excludedVoid"] + stats["excludedContainer"]
        logger.info(f"    Sections: {stats['totalSections']}")
        logger.info(f"    Excluded: {excluded} (void={stats['excludedVoid']}, "
                     f"container={stats['excludedContainer']})")
        logger.info(f"    Chunk target: {stats['chunkTargetSections']}")
        logger.info(f"    Giant: {stats['giantSections']}, "
                     f"Annex: {stats['annexSections']}, "
                     f"Introduction: {stats['introductionCount']}")
        logger.info(f"    Chunks: {stats['totalChunks']}")
        logger.info(f"    Token dist: {stats['tokenDistribution']}")
        logger.info(f"    Saved: {out_path}")

        total_chunks += stats["totalChunks"]
        total_sections += stats["totalSections"]
        total_excluded += excluded
        total_giant += stats["giantSections"]
        all_stats[tr_number] = stats
        all_tr_numbers.append(tr_number)

    # 4. 전체 요약
    logger.info("\n" + "=" * 60)
    logger.info("Summary")
    logger.info("=" * 60)
    logger.info(f"  TRs processed: {len(all_tr_numbers)} (Spec Appendix A P9-V06)")
    logger.info(f"  Total sections: {total_sections}")
    logger.info(f"  Total excluded: {total_excluded}")
    logger.info(f"  Total chunk targets: {total_sections - total_excluded}")
    logger.info(f"  Total giant sections: {total_giant}")
    logger.info(f"  Total chunks: {total_chunks}")

    # trSectionId 전체 유일성 검증
    all_chunk_ids = set()
    all_section_ids = set()
    dup_chunk_ids = []
    for tr_num in all_tr_numbers:
        chunks_path = OUTPUT_DIR / tr_num / "chunks.json"
        if chunks_path.exists():
            with open(chunks_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            # 이 트리에는 맨 목록과 `{"chunks": [...]}` 두 꼴이 섞여 있다(실측) — phase-11
            # 갱신(tr_vdb.py)이 맨 목록으로 덮어쓴다. `.get("chunks", [])` 로 받으면 맨
            # 목록에서 **조용히 0 건**이 되어 그 TR 만 중복 검사에서 통째로 빠진다.
            # 모르는 꼴은 0 으로 삼키지 말고 막는다.
            if isinstance(data, list):
                tr_chunks = data
            elif isinstance(data, dict) and "chunks" in data:
                tr_chunks = data["chunks"]
            else:
                raise ValueError(
                    f"chunks.json 의 꼴을 모른다 — {chunks_path}: "
                    "맨 목록도 아니고 'chunks' 열쇠도 없다")
            for c in tr_chunks:
                cid = c["chunkId"]
                sid = c["trSectionId"]
                if cid in all_chunk_ids:
                    dup_chunk_ids.append(cid)
                all_chunk_ids.add(cid)
                if sid not in all_section_ids:
                    all_section_ids.add(sid)

    logger.info(f"\n  Unique chunkIds: {len(all_chunk_ids)}")
    logger.info(f"  Unique trSectionIds: {len(all_section_ids)}")
    if dup_chunk_ids:
        logger.warning(f"  [WARN] Duplicate chunkIds: {dup_chunk_ids[:5]}")
    else:
        logger.info("  Uniqueness: OK (0 duplicates)")

    # 전체 요약 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = OUTPUT_DIR / "parse_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump({
            "parseDate": datetime.now().isoformat(),
            "trsProcessed": len(all_tr_numbers),
            "totalSections": total_sections,
            "totalExcluded": total_excluded,
            "totalChunkTargets": total_sections - total_excluded,
            "totalGiantSections": total_giant,
            "totalChunks": total_chunks,
            "uniqueChunkIds": len(all_chunk_ids),
            "uniqueSectionIds": len(all_section_ids),
            "duplicateChunkIds": dup_chunk_ids,
            "perTR": all_stats,
        }, f, ensure_ascii=False, indent=2)
    logger.info(f"\n  Summary saved: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
