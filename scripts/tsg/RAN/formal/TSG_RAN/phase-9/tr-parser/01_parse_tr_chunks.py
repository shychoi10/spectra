#!/usr/bin/env python3
"""01_parse_tr_chunks.py — TSG_RAN TR Section 본문 → Vector DB 청크 파서.

TSG RAN plenary study TR 10종(38.8xx/38.9xx)의 DOCX 본문을 Section 단위로 청킹.
RAN2 phase-9 파서의 패턴을 per-WG 하드카피(§5.3 의도된 독립)하되 TSG_RAN 입력/출력
경로로 전환하고 draft Tdoc 접두사를 RP-(plenary)로 교체. 각 TR은 단일 release →
release-variant(02_*) 스크립트 미사용, base(01) 단독.

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-9/design-spec/tr_vectordb_spec.md Step 2 · Step 3 (청킹 규칙 · payload 계약) · 세부 규칙은 RAN2 Phase-9 Spec docs/tsg/RAN/formal/RAN2/phase-9/design-spec/tdoc_vectordb_specs(TR).md (TR Section 청킹 스키마 공유)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport(메타 release/status 부착)
Cycle: TSG_RAN TR ingestion — RAN2 파서에서 경로·draft 접두사 전환.
배경: 6번째 동급 타깃 TSG_RAN을 Qdrant `tsgran_tr_sections`로 적재하기 위한 청킹 단계.
LLM 호출: 0건. 순수 파싱·청킹.

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/tr-parser/01_parse_tr_chunks.py

Input:  ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/*.docx
Output: vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import sys
import logging
from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime

from docx.text.paragraph import Paragraph


# =============================================================================
# Configuration
# =============================================================================

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import ts_section_number  # noqa: E402
import docx_text  # noqa: E402
import docx_pick  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "TSG_RAN"
OUTPUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "TSG_RAN"
METADATA_PATH = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "TSG_RAN" / "tr_documents.json")
LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-9"

# === 정규 프로세스 hardening ===
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import enforce_hard_max as _enforce_hard_max, HARD_MAX_DEFAULT as _HARD_MAX_TOK
from common.atomic_io import write_text_atomic

# Heading style -> level mapping
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5,
    "H6": 6, "Heading 6": 6,
    "Heading 7": 7,                    # 매핑 유지 (방어적)
    "Heading 8": 1, "Heading 9": 1,   # Annex headings -> level 1
}

ANNEX_STYLES = {"Heading 8", "Heading 9"}


# RAN2 Phase-9 Spec §3.2: 청킹 파라미터 (TSG_RAN Spec Step 2 는 Giant 10K · 분할 2K 만 적는다)
SPLIT_THRESHOLD = 10_000
SPLIT_TARGET = 2_000
SPLIT_OVERLAP = 100
MIN_CHUNK_TOKENS = 50


# =============================================================================
# Logging
# =============================================================================

def configure_logging() -> None:
    """실행 진입점에서만 로그를 준비한다.

    로그 파일은 mode="w" 로 열리므로 이 설정이 모듈 최상위에 있으면 import 만으로
    운영 로그가 비워진다. 이 모듈을 싣기만 하는 쪽(측정 도구, 검증 스크립트)이
    남의 기록을 지우지 않도록 main() 이 부를 때만 연다.
    """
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
    """Vector DB용 TR Section 데이터 (RAN2 Phase-9 Spec §3.3)."""
    tr_section_id: str
    tr_number: str
    section_number: str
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
# Heading parsing, hierarchy, void detection
# =============================================================================

def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    """Heading에서 sectionNumber, sectionTitle 추출."""
    text = text.strip()

    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)

    # Tab-separated: "4.3\tFrame structure"
    # 번호 문법 · 정규화 · 범위 제목 거절은 5 WG 공통 `common/ts_section_number.py` 한 자리에 있다.
    return ts_section_number.split_heading(text)


def detect_void_sections(sections: list[TRSectionChunk]) -> int:
    """Void 섹션 감지: 제목이 void 이거나, 비어 있지 않은 본문 문단이 모두 void 인 절 (RAN2 Phase-9 Spec §2.4.2 의 5번은 제목만 본다)."""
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
# 텍스트 추출 함수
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
    """w:tbl XML 요소에서 셀 텍스트 추출.

    행 · 칸은 `docx_text.table_rows` 로 읽는다 — 칸 안 문단(`_chunk_boxed` — 문단 글과 그 문단에 연결된 부동 텍스트 상자 글)과 문단 안 줄바꿈은 빈칸으로,
    비지 않은 칸은 ` | ` 로 잇는다. 세로로 합친 칸(`w:vMerge`)의 이어지는 행에는 합친 칸의 글을 넣고, 칸 안 표는
    같은 꼴의 행을 ` ; ` 로 이어 칸 글 한 줄로 넣는다.
    주의: 행 · 칸을 `findall(w:tr)` · `findall(w:tc)` 로 직접 돌면 세로 합침이 이어지는 행에 머리글 없는 값만 남고, 칸 안
    줄바꿈(`w:br`)이 표의 한 행을 여러 줄로 가른다. 표본 TR 10 문서의 표 218 개 가운데 67 개의 글이 옛 읽기와 다르다 — 세로 합침이 든 표 47
    · 칸 안 줄바꿈만 다른 표 20.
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
# Section 제외 판별 (RAN2 Phase-9 Spec §2.4.2 적용 순서)
# =============================================================================

def is_excluded_heading(sec_num: str, sec_title: str) -> str | None:
    """제외 대상 섹션인지 판별. Returns: 제외 사유 문자열 또는 None."""
    title_lower = sec_title.strip().lower()

    # Change History
    if "change history" in title_lower:
        return "change_history"

    # References (Section 2)
    if sec_num == "2" and "reference" in title_lower:
        return "references"

    # Definitions (Section 3) — RAN2 Phase-9 Spec §2.4.2
    if sec_num == "3" and ("definition" in title_lower or "abbreviation" in title_lower):
        return "definitions"

    return None


def is_container_section(section: TRSectionChunk) -> bool:
    """컨테이너 섹션 판별: 본문 0 + 테이블 텍스트 0."""
    body = " ".join(section.body_paragraphs).strip()
    table = " ".join(section.table_texts).strip()
    return not body and not table


# =============================================================================
# 토큰 카운팅 & 청크 분할
# =============================================================================

def count_tokens(text: str) -> int:
    """토큰 수 추정. len(text) // 4."""
    return len(text) // 4


def split_giant_section(paragraphs: list[str], target: int = SPLIT_TARGET,
                        overlap: int = SPLIT_OVERLAP) -> list[str]:
    """초대형 섹션(10K+)을 문단 경계에서 분할."""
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
# TR 파일 탐색 (TSG_RAN: 각 TR 단일 DOCX, plenary draft 제외)
# =============================================================================

def discover_tr_files() -> dict[str, Path]:
    """TR 디렉토리를 스캔하여 메인 DOCX 파일 반환.

    Returns: {trNumber: Path}  (TSG_RAN은 모두 단일 DOCX)
    """
    result = {}

    for tr_dir in sorted(INPUT_DIR.iterdir()):
        if not tr_dir.is_dir():
            continue

        tr_number = tr_dir.name

        docx_files = sorted(
            [f for f in tr_dir.iterdir() if f.suffix.lower() == ".docx"],
            key=lambda f: f.name.lower()
        )

        if not docx_files:
            logger.warning(f"  [WARN] {tr_number}: No DOCX file found")
            continue

        # RP- 접두사 파일 제외 (TSG RAN plenary draft Tdoc)
        valid = [f for f in docx_files if not f.name.upper().startswith("RP-")]
        if not valid:
            logger.warning(f"  [WARN] {tr_number}: Only RP- draft files found")
            continue

        # 표지(`… Cover page.docx`)도 이름에 TR 번호가 들어가 후보에 섞인다. 본문 후보가 남으면
        # 표지를 빼고 고른다(docx_pick).
        valid = docx_pick.prefer_body(valid)

        # _cl. 파일 우선, 그 외 첫 번째
        main_file = valid[0]
        for f in valid:
            if "_cl." in f.name.lower():
                main_file = f
                break

        result[tr_number] = main_file

    return result


# =============================================================================
# TR 메타데이터 로드
# =============================================================================

def load_tr_metadata() -> dict[str, dict]:
    """tr_documents.json에서 release/status 로드.

    Returns: {trNumber: {"release": str, "status": str}}
    """
    if not METADATA_PATH.exists():
        raise SystemExit(f"TR metadata not found: {METADATA_PATH}")

    with open(METADATA_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    metadata = {}
    trs = data.get("documents") if isinstance(data, dict) else None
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
# 메인 파싱 로직
# =============================================================================

def _parse_part(tr_number: str, docx_path: Path, seq: ts_section_number.HeadingSequence) -> list[TRSectionChunk]:
    """TR DOCX 한 파트를 파싱한다. 계층과 void 표시는 `_finish` 가 문서 단위로 건다."""
    seq.new_part()
    doc = docx_text.open_document(str(docx_path))
    sections: list[TRSectionChunk] = []
    section_map: dict[str, TRSectionChunk] = {}
    current_section: TRSectionChunk | None = None
    in_foreword = False
    in_change_history = False
    in_definitions = False
    warnings: list[str] = []
    source_file = docx_path.name

    body = doc.element.body

    for child in body:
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

                # Introduction 처리 (RAN2 Phase-9 Spec §2.3)
                if not sec_num:
                    if "foreword" in text.lower():
                        in_foreword = True
                        current_section = None
                        continue
                    elif "introduction" in text.lower():
                        sec_num = "Introduction"
                        sec_title = "Introduction"
                        level = 1
                        in_foreword = False
                    else:
                        continue

                # Foreword 이후 첫 유효 섹션 → foreword 종료
                in_foreword = False

                # Definitions 리셋 — 다음 level-1 heading 도달 시
                if in_definitions:
                    if level == 1 and sec_num != "3":
                        in_definitions = False
                    else:
                        continue

                # 제외 대상 확인 (RAN2 Phase-9 Spec §2.4.2 적용 순서)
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

                sec_num = sec_num.rstrip('.')

                # 섹션 번호 형식 검증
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
                is_annex = (style_name in ANNEX_STYLES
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
    절 목록을 돌려주므로 호출자(main)는 따로 부르지 않는다.
    """
    ts_section_number.build_hierarchy(sections, id_attr="tr_section_id", parent_attr="parent_tr_section_id")
    detect_void_sections(sections)
    return sections


def parse_tr_for_vectordb(tr_number: str, docx_path: Path) -> list[TRSectionChunk]:
    """TR DOCX 한 벌 → 계층과 void 표시까지 끝난 TRSectionChunk 리스트."""
    return _finish(_parse_part(tr_number, docx_path, ts_section_number.HeadingSequence()))


# =============================================================================
# 청크 생성
# =============================================================================

def _merge_small_chunks(texts: list[str]) -> list[str]:
    """MIN_CHUNK_TOKENS 미만 청크를 인접 청크에 병합."""
    if len(texts) <= 1:
        return texts

    merged = []
    for t in texts:
        if merged and count_tokens(t) < MIN_CHUNK_TOKENS:
            merged[-1] = merged[-1] + "\n" + t
        else:
            merged.append(t)

    if len(merged) > 1 and count_tokens(merged[-1]) < MIN_CHUNK_TOKENS:
        merged[-2] = merged[-2] + "\n" + merged[-1]
        merged.pop()

    return merged


def _build_chunk_dict(section: TRSectionChunk, chunk_id: str, text: str,
                      chunk_index: int, total_chunks: int,
                      release: str, status: str) -> dict:
    """RAN2 Phase-9 Spec §3.3 메타데이터 스키마에 맞는 chunk dict 생성."""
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


def assemble_section_text(section: TRSectionChunk) -> str:
    """Section의 모든 텍스트를 문서 차례(`blocks`)대로 결합.

    주의: 본문 · 캡션 · 표 글을 갈래별로 모아 이으면 표와 캡션이 섹션 끝으로 밀려 그 표를 설명하는 문장과
    떨어지고, 표가 여럿이면 캡션끼리 먼저 붙어 어느 캡션이 어느 표의 것인지 잃는다. 큰 섹션 분할도 같은
    차례(`blocks`)를 쓴다.
    """
    return "\n".join(section.blocks)


def generate_chunks(sections: list[TRSectionChunk], tr_number: str,
                    release: str, status: str) -> tuple[list[dict], dict]:
    """TRSectionChunk → 최종 chunks 리스트 변환 (분할 포함)."""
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
        if section.is_void:
            stats["excludedVoid"] += 1
            continue

        if is_container_section(section):
            stats["excludedContainer"] += 1
            continue

        stats["chunkTargetSections"] += 1
        sec_start = len(chunks)

        if section.is_annex:
            stats["annexSections"] += 1
        if section.section_number == "Introduction":
            stats["introductionCount"] += 1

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

        # RAN2 Phase-9 Spec §3.1.3: 10K+ 토큰 → 분할
        if tokens >= SPLIT_THRESHOLD:
            stats["giantSections"] += 1
            logger.info(f"    [GIANT] {section.tr_section_id}: "
                        f"{tokens} tokens → splitting")

            all_paragraphs = section.blocks
            split_texts = split_giant_section(all_paragraphs)
            merged_texts = _merge_small_chunks(split_texts)
            total_chunks = len(merged_texts)

            for idx, chunk_text in enumerate(merged_texts, 1):
                chunk_id = f"{section.tr_section_id}-{idx:03d}"
                chunks.append(_build_chunk_dict(
                    section, chunk_id, chunk_text, idx, total_chunks,
                    release, status))
        else:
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
    write_text_atomic(out_path, json.dumps(output, ensure_ascii=False, indent=2))

    return out_path


# =============================================================================
# Main
# =============================================================================

def main():
    configure_logging()
    logger.info("=" * 60)
    logger.info("Phase-9 Step-1: TSG_RAN TR Section Body Text Parser")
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
    logger.info(f"  Found {len(tr_files)} TRs")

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

    for tr_number, docx_path in sorted(tr_files.items()):
        release = metadata.get(tr_number, {}).get("release", "")
        status = metadata.get(tr_number, {}).get("status", "")

        logger.info(f"\n  ── {tr_number} (release={release or 'N/A'}, "
                     f"status={status}) ──")
        logger.info(f"  Parsing: {docx_path.name}")

        # 파싱
        sections = parse_tr_for_vectordb(tr_number, docx_path)

        # 청크 생성
        chunks, stats = generate_chunks(sections, tr_number, release, status)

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
    logger.info(f"  TRs processed: {len(all_tr_numbers)}")
    logger.info(f"  Total sections: {total_sections}")
    logger.info(f"  Total excluded: {total_excluded}")
    logger.info(f"  Total chunk targets: {total_sections - total_excluded}")
    logger.info(f"  Total giant sections: {total_giant}")
    logger.info(f"  Total chunks: {total_chunks}")

    # chunkId 전체 유일성 검증
    all_chunk_ids = set()
    all_section_ids = set()
    dup_chunk_ids = []
    for tr_num in all_tr_numbers:
        chunks_path = OUTPUT_DIR / tr_num / "chunks.json"
        if chunks_path.exists():
            with open(chunks_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            # TSG_RAN 의 chunks.json 을 쓰는 곳은 위 저장부 하나이고 늘 `{"chunks": [...]}` 꼴이다.
            # `.get("chunks", [])` 로 받으면 다른 꼴에서 조용히 0 건이 되어 그 TR 만 중복 검사에서
            # 빠지므로, 모르는 꼴은 막는다.
            if isinstance(data, dict) and "chunks" in data:
                tr_chunks = data["chunks"]
            else:
                raise ValueError(
                    f"chunks.json 의 꼴을 모른다 — {chunks_path}: "
                    "'chunks' 열쇠가 있는 객체가 아니다")
            for c in tr_chunks:
                cid = c["chunkId"]
                sid = c["trSectionId"]
                if cid in all_chunk_ids:
                    dup_chunk_ids.append(cid)
                all_chunk_ids.add(cid)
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
    write_text_atomic(summary_path, json.dumps({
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
        }, ensure_ascii=False, indent=2))
    logger.info(f"\n  Summary saved: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
