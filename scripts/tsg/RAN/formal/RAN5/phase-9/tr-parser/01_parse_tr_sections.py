#!/usr/bin/env python3
"""
Phase-9 Step-1: TR Section Body Text Parser for Vector DB (RAN5).

Based on RAN5 Phase-7 TS parser — TR용으로 포팅.

RAN5 TR 고유 특성:
  - 3 TR 전수 (38.903, 38.905, 38.918). 단일 파트.
  - Conformance Testing 연구 (MU/TT 산출, Test Point, Full-stack NS)
  - Heading 1~9 지원 (RAN5 TR max depth H9)
  - Phase-5 KG 메타 주입 (trTitle, trVersion, trStatus)

Input:  ontology/input/tsg/RAN/formal/TR/RAN5/{trNumber}/{filename}.docx
Output: vectordb/parsed/tr/RAN5/{trNumber}/chunks.json
"""

import json
import re
import sys
from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime

from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
from neo4j import GraphDatabase


# =============================================================================
# Configuration
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import ts_section_number  # noqa: E402
import docx_text  # noqa: E402
load_dotenv(PROJECT_ROOT / ".env")

# 최신판 TR 입력은 RAN1~4 Phase-9 · RAN5 Phase-5 · Phase-11 TR-2 와 같은 자리를 읽는다.
# Phase-11 TR-0 은 새 판을 이 자리에만 받으므로, 수집 원본(`derived`)을 읽으면
# 단독 실행만 옛 판을 청크로 만든다. release 별 원본은 02 가 `source`/`derived` 의 `Rel-*` 에서 따로 읽는다.
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN5"
OUTPUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "RAN5"

# === 정규 프로세스 hardening ===
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic
from common.chunker import enforce_hard_max as _enforce_hard_max, HARD_MAX_DEFAULT as _HARD_MAX_TOK

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402

# TR 전수 3건 (단일 파트)
TR_FILES = {
    "38.903": "38903-j20.docx",
    "38.905": "38905-j30.docx",
    "38.918": "38918-i40.docx",
}


_DOCX_VERSION = re.compile(r"-([a-z]\d{2})(?=[._])")


def resolve_docx(spec_dir: Path, filename: str) -> Path | None:
    """표가 적은 이름을 실물에 맞춰 **판 번호만 풀어서** 집는다.

    판 번호(-jNN)는 phase-11 갱신이 올리므로 표에 못 박아 두면 코퍼스가 갱신되는
    순간 그 문서만 조용히 SKIP 된다(실측: 형제 파서 넷에서 100 쌍 중 20 쌍이
    어긋나 있었다). 판 번호 문법을 따르지 않는 이름(draft CR 산출물 등)은
    풀 자리가 없으므로 적힌 그대로만 찾는다.
    두 벌 이상 걸리면 어느 것인지 정해지지 않으므로 고르지 않고 막는다.
    """
    exact = spec_dir / filename
    if exact.exists():
        return exact
    m = _DOCX_VERSION.search(filename)
    if not m:
        return None
    head, tail = filename[:m.start(1)], filename[m.end(1):]
    hits = sorted(q for q in spec_dir.glob("*.docx")
                  if q.name.startswith(head) and q.name.endswith(tail)
                  and _DOCX_VERSION.match(q.name[len(head) - 1:]))
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise RuntimeError(
            f"{spec_dir.name}: {filename} 자리에 docx 가 {len(hits)}벌이라 "
            f"어느 것인지 정해지지 않는다 — {[q.name for q in hits]}")
    return None

# Heading style → level mapping (Heading 1~9, Annex = Heading 8 → level 1)
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5, "Heading 6": 6,
    "H6": 6, "Heading 7": 7, "Heading 9": 9,
    "Heading 8": 1,  # Annex heading
}

ANNEX_STYLES = {"Heading 8"}


# Chunking parameters (Spec §3.1)
SPLIT_THRESHOLD = 10_000
SPLIT_TARGET = 2_000
SPLIT_OVERLAP = 100
MIN_CHUNK_TOKENS = 50


# =============================================================================
# Data classes
# =============================================================================

@dataclass
class SectionChunk:
    section_id: str
    tr_number: str
    section_number: str
    section_title: str
    level: int
    is_void: bool = False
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
# Heading/text extraction (Phase-7과 동일)
# =============================================================================

def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    text = text.strip()
    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)
    # 번호 문법 · 정규화 · 범위 제목 거절은 5 WG 공통 `common/ts_section_number.py` 한 자리에 있다.
    return ts_section_number.split_heading(text)


def _normalize(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip()


def detect_void_sections(sections: list[SectionChunk]) -> int:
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


def _chunk_boxed(p) -> str:
    """본문 · 표 칸 문단의 청크 글 — 문단 글(`docx_text.chunk_text`) 다음 줄에 그 문단에 연결된 부동 텍스트 상자
    (`w:txbxContent`) 글을 붙인다(`docx_text.boxed_text`, Phase-6 기고문 파서와 같은 읽기).

    `docx_text.chunk_text` 는 글상자를 읽지 않는다. `mc:AlternateContent` 는 한 벌만 읽고, 도형 묶음 · 그리기 캔버스
    안 글상자는 그림 안 라벨이라 넣지 않는다(`docx_text.box_text`).

    첫 절 제목 앞(표지) 문단은 절이 없어 버리므로, 그 문단의 글상자(표지의 제목 · 주소 · 저작권 상자)도 들지 않는다.
    """
    return docx_text.boxed_text(p, read=docx_text.chunk_text)


def _put_box(section, p) -> None:
    """제목 · 표 제목(TH) · 그림 제목(TF) 문단에 연결된 부동 텍스트 상자 글을 절 본문 문단으로 넣는다.

    제목 · 캡션 글은 지금 읽기(`docx_text.final_text`) 그대로 두고, 글상자 글만 본문에 더한다. 제목 문단은 새 절을
    세웠을 때만 부르므로, 절을 세우지 않고 건너뛴 제목 문단의 글상자는 들지 않는다.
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
    줄바꿈(`w:br`)이 표의 한 행을 여러 줄로 가른다. 표본 TR 3 문서의 표 365 개 가운데 83 개의 글이 옛 읽기와 다르다 — 세로 합침이 든 표 69 ·
    칸 안 줄바꿈만 다른 표 14.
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


def is_excluded_heading(sec_num: str, sec_title: str) -> str | None:
    title_lower = sec_title.strip().lower()
    if "change history" in title_lower:
        return "change_history"
    if sec_num == "2" and "reference" in title_lower:
        return "references"
    return None


def is_container_section(section: SectionChunk) -> bool:
    body = " ".join(section.body_paragraphs).strip()
    table = " ".join(section.table_texts).strip()
    captions = " ".join(section.table_captions + section.figure_captions).strip()
    return not body and not table and not captions


def count_tokens(text: str) -> int:
    return len(text) // 4


def split_giant_section(paragraphs: list[str], target: int = SPLIT_TARGET,
                        overlap: int = SPLIT_OVERLAP) -> list[str]:
    if not paragraphs:
        return []
    chunks = []
    current_paras = []
    current_tokens = 0
    for para in paragraphs:
        pt = count_tokens(para)
        if current_tokens + pt > target and current_paras:
            chunks.append("\n".join(current_paras))
            overlap_paras = []
            overlap_tokens = 0
            for p in reversed(current_paras):
                ct = count_tokens(p)
                if overlap_tokens + ct > overlap:
                    if not overlap_paras:
                        overlap_paras = [p[-(overlap * 4):]]
                    break
                overlap_paras.insert(0, p)
                overlap_tokens += ct
            current_paras = overlap_paras + [para]
            current_tokens = overlap_tokens + pt
        else:
            current_paras.append(para)
            current_tokens += pt
    if current_paras:
        chunks.append("\n".join(current_paras))
    return chunks


# =============================================================================
# 메인 파싱
# =============================================================================

def parse_tr_for_vectordb(tr_number: str, docx_path: Path) -> tuple[list[SectionChunk], dict]:
    seq = ts_section_number.HeadingSequence()
    doc = docx_text.open_document(str(docx_path))
    sections: list[SectionChunk] = []
    section_map: dict[str, SectionChunk] = {}
    current_section: SectionChunk | None = None
    in_foreword = False
    in_change_history = False
    warnings: list[str] = []

    body = doc.element.body

    for child in docx_text.iter_blocks(body):
        # 본문 내용 제어는 읽되, 기존에 제외하던 목차 내용 제어의 블록은 건너뛴다.
        if child.xpath("ancestor::w:sdt[w:sdtPr//w:docPartGallery[@w:val='Table of Contents']]"):
            continue
        tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag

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

            if promoted or style_name in HEADING_LEVEL_MAP:
                if not text:
                    continue
                level = ts_section_number.depth(promoted[0]) if promoted else HEADING_LEVEL_MAP[style_name]
                sec_num, sec_title = promoted or parse_heading_text(text, style_name)
                if sec_num and not sec_title:
                    sec_title = seq.take_annex_title(text, para)
                    if sec_title:
                        warnings.append(f"Annex title from next paragraph: '{sec_num}' ({sec_title[:60]})")
                # 청크로 싣지 않는 절(변경 이력 · References)도 번호 순서에는 남긴다.
                seq.accept(sec_num)
                if not sec_num:
                    if "foreword" in text.lower():
                        in_foreword = True
                        current_section = None
                    continue
                in_foreword = False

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

                sec_id = f"{tr_number}-{sec_num}"
                if sec_id in section_map:
                    warnings.append(f"Duplicate section ID: {sec_id}")
                    # 같은 번호의 제목이 다시 나오면 뒤따르는 본문은 그 번호의 절 몫이다 — 직전 절에 붙이지 않는다.
                    current_section = section_map[sec_id]
                    if promoted and promoted.lead:
                        current_section.put(current_section.body_paragraphs, promoted.lead)
                    seq.accept(sec_num)
                    continue

                section = SectionChunk(
                    section_id=sec_id,
                    tr_number=tr_number,
                    section_number=sec_num,
                    section_title=sec_title,
                    level=level,
                )
                sections.append(section)
                section_map[sec_id] = section
                current_section = section
                if promoted and promoted.lead:
                    current_section.put(current_section.body_paragraphs, promoted.lead)
                seq.accept(sec_num)
                # 제목 문단에 연결된 부동 텍스트 상자 글은 제목이 아니라 이 절 본문으로
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)

            elif style_name == "TH":
                if current_section and text:
                    current_section.put(current_section.table_captions, _normalize(text))
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)
            elif style_name == "TF":
                if current_section and text:
                    current_section.put(current_section.figure_captions, _normalize(text))
                if not (in_foreword or in_change_history):
                    _put_box(current_section, child)
            else:
                if in_foreword or in_change_history:
                    continue
                if current_section:
                    clean_text = _chunk_boxed(child)
                    if clean_text:
                        current_section.put(current_section.body_paragraphs, clean_text)

        elif tag == 'tbl':
            if in_foreword or in_change_history:
                continue
            if current_section:
                cell_text = extract_table_cell_text(child)
                if cell_text:
                    current_section.put(current_section.table_texts, cell_text)

    ts_section_number.build_hierarchy(sections)
    void_count = detect_void_sections(sections)

    return sections, {"warnings": warnings, "void_count": void_count}


def assemble_section_text(section: SectionChunk) -> str:
    """Section의 모든 텍스트를 문서 차례(`blocks`)대로 결합.

    주의: 본문 · 캡션 · 표 글을 갈래별로 모아 이으면 표와 캡션이 섹션 끝으로 밀려 그 표를 설명하는 문장과
    떨어지고, 표가 여럿이면 캡션끼리 먼저 붙어 어느 캡션이 어느 표의 것인지 잃는다. 큰 섹션 분할도 같은
    차례(`blocks`)를 쓴다.
    """
    return "\n".join(section.blocks)


def generate_chunks(sections: list[SectionChunk], tr_number: str, tr_meta: dict) -> tuple[list[dict], dict]:
    """TR chunks 생성 + Phase-5 메타 주입."""
    chunks = []
    stats = {
        "totalSections": len(sections),
        "excludedVoid": 0, "excludedContainer": 0, "excludedTooSmall": 0,
        "chunkTargetSections": 0, "giantSections": 0, "hardMaxSections": 0, "totalChunks": 0,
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
        full_text = assemble_section_text(section)
        tokens = count_tokens(full_text)

        # 50 토큰 미만 제외 (Spec §3.1 최소 청크)
        if tokens < MIN_CHUNK_TOKENS:
            stats["excludedTooSmall"] += 1
            continue

        has_table = bool(section.table_texts or section.table_captions)

        if tokens >= SPLIT_THRESHOLD:
            stats["giantSections"] += 1
            all_paragraphs = section.blocks
            split_texts = split_giant_section(all_paragraphs)
            total_chunks = len(split_texts)
            for idx, chunk_text in enumerate(split_texts, 1):
                chunks.append(_build_chunk(section, tr_number, tr_meta, chunk_text,
                                          idx, total_chunks, has_table))
        else:
            chunks.append(_build_chunk(section, tr_number, tr_meta, full_text,
                                      1, 1, has_table))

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


def _build_chunk(section, tr_number, tr_meta, text, idx, total, has_table):
    chunk_id = f"{section.section_id}-{idx:03d}"
    return {
        "chunkId": chunk_id,
        "sectionId": section.section_id,
        "trNumber": tr_number,
        "trTitle": tr_meta.get("trTitle", ""),
        "trVersion": tr_meta.get("trVersion", ""),
        "trStatus": tr_meta.get("trStatus", ""),
        "sectionNumber": section.section_number,
        "sectionTitle": section.section_title,
        "level": section.level,
        "parentSectionId": section.parent_section_id,
        "chunkIndex": idx,
        "totalChunks": total,
        "tokenCount": count_tokens(text),
        "hasTable": has_table,
        "text": text,
    }


# =============================================================================
# Phase-5 메타 로드 (Neo4j)
# =============================================================================

def load_tr_meta_from_neo4j() -> dict:
    """Phase-5 Neo4j에서 TR 메타데이터 조회."""
    meta = {}
    with GraphDatabase.driver(
        axis.bolt_uri("RAN5"),
        auth=credentials.neo4j_auth(),
    ) as driver, driver.session(default_access_mode="READ") as session:
        r = session.execute_read(lambda tx: list(tx.run(
            "MATCH (t:TechnicalReport) "
            "RETURN t.trNumber AS trNumber, t.trTitle AS trTitle, "
            "       t.trVersion AS trVersion, t.trStatus AS trStatus"
        )))
        for rec in r:
            meta[rec["trNumber"]] = {
                "trTitle": rec["trTitle"] or "",
                "trVersion": rec["trVersion"] or "",
                "trStatus": rec["trStatus"] or "",
            }
    return meta


# =============================================================================
# Main
# =============================================================================

def save_chunks(chunks, stats, tr_number, tr_meta) -> Path:
    out_dir = OUTPUT_DIR / tr_number
    out_dir.mkdir(parents=True, exist_ok=True)

    output = {
        "trNumber": tr_number,
        "trMeta": tr_meta,
        "parseDate": datetime.now().isoformat(),
        "stats": stats,
        "chunks": chunks,
    }
    out_path = out_dir / "chunks.json"
    write_json_atomic(out_path, output)
    return out_path


def main():
    print("=" * 60)
    print("Phase-9 Step-1: TR Section Parser (RAN5)")
    print(f"  TR count: {len(TR_FILES)}")
    print("=" * 60)

    if not INPUT_DIR.is_dir():
        print(f"  [ERROR] 입력 디렉토리가 없습니다: {INPUT_DIR}")
        return 1
    inputs = {}
    for tr_number, filename in sorted(TR_FILES.items()):
        docx_path = resolve_docx(INPUT_DIR / tr_number, filename)
        if docx_path is None:
            print(f"  [SKIP] {tr_number}: {INPUT_DIR / tr_number / filename} not found")
        else:
            inputs[tr_number] = docx_path
    if not inputs:
        print("  [ERROR] 파싱할 DOCX가 없습니다")
        return 1

    # Phase-5 메타 로드
    print("\n[1] Phase-5 TR 메타 로드")
    all_meta = load_tr_meta_from_neo4j()
    missing_metadata = sorted(set(inputs) - set(all_meta))
    if missing_metadata:
        print("  [ERROR] 선택한 TR의 Phase-5 메타데이터가 없습니다: "
              + ", ".join(missing_metadata) + ". 기존 출력을 보존합니다.")
        return 1
    print(f"  Neo4j TR 노드: {len(all_meta)}")
    for tr, m in all_meta.items():
        print(f"    {tr}: v{m['trVersion']} ({m['trStatus']}) — {m['trTitle'][:60]}")

    total_chunks = 0
    total_sections = 0
    all_stats = {}

    for tr_number, docx_path in inputs.items():
        print(f"\n  Parsing {tr_number} ({docx_path.name})...")
        sections, parse_info = parse_tr_for_vectordb(tr_number, docx_path)
        tr_meta = all_meta.get(tr_number, {})

        chunks, stats = generate_chunks(sections, tr_number, tr_meta)
        if not chunks:
            print(f"  [ERROR] {tr_number}: 본문 청크가 없습니다. 기존 출력을 보존합니다.")
            return 1
        out_path = save_chunks(chunks, stats, tr_number, tr_meta)

        excluded = stats["excludedVoid"] + stats["excludedContainer"] + stats["excludedTooSmall"]
        print(f"    Sections: {stats['totalSections']}")
        print(f"    Excluded: {excluded} (void={stats['excludedVoid']}, "
              f"container={stats['excludedContainer']}, tooSmall={stats['excludedTooSmall']})")
        print(f"    Giant: {stats['giantSections']} | Chunks: {stats['totalChunks']}")
        print(f"    Saved: {out_path}")

        total_chunks += stats["totalChunks"]
        total_sections += stats["totalSections"]
        all_stats[tr_number] = stats

    # 전체 요약
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    print(f"  TR parsed: {len(all_stats)}/{len(TR_FILES)}")
    print(f"  Total sections: {total_sections}")
    print(f"  Total chunks: {total_chunks}")

    summary_path = OUTPUT_DIR / "parse_summary.json"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_json_atomic(summary_path, {'parseDate': datetime.now().isoformat(), 'totalSections': total_sections, 'totalChunks': total_chunks, 'perTR': all_stats})
    print(f"\n  Summary saved: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
