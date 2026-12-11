"""TS DOCX의 한 파일에서 절·표·그림을 읽는다.

Spec: scripts/tsg/RAN/formal/common/README.md (WG별 진입점과 공통 구현).
Ontology: ontology/schema/tdoc-ontology.ttl; TS 절과 소속 표·그림의 입력을 구성한다.
Cycle: 문서 순서대로 문단 판독, 절 경계 판정, 본문·캡션 연결.
배경: 공통 순회에서 WG별 제목·목차·캡션 처리 정책을 명시적으로 적용한다.
사용: 각 WG phase-3/ts-parser/parse_ts_docx.py가 TSPartPolicy와 함수를 전달한다.
LLM 호출: 없음.

문단 순회와 본문 소속 판정은 공통으로 수행한다. 제목 스타일·절 번호 문법,
데이터 클래스·목차 제외·중복 캡션 처리 정책은 각 WG 진입점이 전달한다.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

_COMMON = Path(__file__).resolve().parents[1]
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import docx_text
import ts_section_number


@dataclass(frozen=True)
class TSPartPolicy:
    heading_levels: Mapping[str, int]
    parse_heading: Callable
    valid_section_number: Callable
    extract_table: Callable
    extract_figure: Callable
    make_section: Callable
    make_table: Callable
    make_figure: Callable
    toc_styles: frozenset[str] = frozenset()
    deduplicate_captions: bool = True
    warn_unmatched_captions: bool = False
    recover_unnumbered_headings: bool = False


def _caption_id(base: str, existing: set[str], kind: str, warnings: list[str],
                *, deduplicate: bool) -> str:
    resolved = base
    if deduplicate and base in existing:
        suffix = 2
        while f"{base}_{suffix}" in existing:
            suffix += 1
        resolved = f"{base}_{suffix}"
        warnings.append(f"Duplicate {kind} ID resolved: {resolved}")
    existing.add(resolved)
    return resolved


def parse_part_elements(docx_path: Path, sid_prefix: str, warnings: list[str],
                        section_by_id: dict[str, Any], table_id_set: set[str],
                        figure_id_set: set[str],
                        seq: ts_section_number.HeadingSequence | None = None,
                        *, policy: TSPartPolicy) -> tuple[list, list, list]:
    """한 DOCX의 요소를 읽고, 공유 색인으로 여러 파일의 중복 절을 연결한다."""
    seq = seq if seq is not None else ts_section_number.HeadingSequence()
    seq.new_part()
    doc = docx_text.open_document(str(docx_path))
    sections, tables, figures = [], [], []
    current = None

    for block in docx_text.body_blocks(doc):
        if docx_text.is_table(block):
            if current is not None:
                current._table_cells.extend(
                    cell for row in docx_text.table_rows(block) for cell in row if cell.strip())
            continue
        para = block
        style = para.style.name if para.style else ""
        text = docx_text.final_text(para)
        if seq.is_annex_title(para) or style in policy.toc_styles:
            continue

        promoted = (seq.promote(text, ts_section_number.following_texts(para))
                    if text and style not in policy.heading_levels and style not in ("TH", "TF")
                    and not style.lower().startswith("toc") else None)
        if promoted:
            warnings.append(f"Promoted non-heading paragraph: style '{style}' -> '{promoted[0]}' ({text[:60]})")
        role = docx_text.heading_styled_role(style, text) if not promoted and style in policy.heading_levels else None
        if role:
            style = role

        if promoted or style in policy.heading_levels:
            if not text:
                continue
            if promoted:
                sec_num, sec_title = promoted
                level = ts_section_number.depth(sec_num)
            else:
                level = policy.heading_levels[style]
                sec_num, sec_title = policy.parse_heading(text, style)
            if not sec_num and not policy.recover_unnumbered_headings:
                continue
            if not policy.valid_section_number(sec_num):
                recovered = seq.recover(text)
                if recovered is None:
                    if sec_num:
                        warnings.append(f"Invalid section number: '{sec_num}' ({text[:60]})")
                    continue
                warnings.append(f"Recovered section number: '{sec_num}' -> '{recovered[0]}' ({text[:60]})")
                sec_num, sec_title, lead = recovered
                if current and lead:
                    current._body_paragraphs.append(lead)
            if not sec_title:
                sec_title = seq.take_annex_title(text, para)
                if sec_title:
                    warnings.append(f"Annex title from next paragraph: '{sec_num}' ({sec_title[:60]})")
            sec_id = f"{sid_prefix}{sec_num}"
            if sec_id in section_by_id:
                warnings.append(f"Duplicate section ID: {sec_id}")
                current = section_by_id[sec_id]
                if promoted and promoted.lead:
                    current._body_paragraphs.append(promoted.lead)
                seq.accept(sec_num)
                continue
            section = policy.make_section(section_id=sec_id, section_number=sec_num,
                                          section_title=sec_title, level=level)
            sections.append(section)
            section_by_id[sec_id] = section
            current = section
            if promoted and promoted.lead:
                current._body_paragraphs.append(promoted.lead)
            seq.accept(sec_num)
        elif style == "TH":
            if not text:
                continue
            info = policy.extract_table(text)
            if info:
                number, caption = info
                table_id = _caption_id(f"{sid_prefix}T{number}", table_id_set, "table", warnings,
                                       deduplicate=policy.deduplicate_captions)
                tables.append(policy.make_table(table_id=table_id, table_number=number, table_caption=caption))
                tables[-1].enclosing_section_id = current.section_id if current else None
            elif policy.warn_unmatched_captions:
                warnings.append(f"Unmatched TH: {text[:80]}")
        elif style == "TF":
            if not text:
                continue
            info = policy.extract_figure(text)
            if info:
                number, caption = info
                figure_id = _caption_id(f"{sid_prefix}F{number}", figure_id_set, "figure", warnings,
                                        deduplicate=policy.deduplicate_captions)
                figures.append(policy.make_figure(figure_id=figure_id, figure_number=number, figure_caption=caption))
                figures[-1].enclosing_section_id = current.section_id if current else None
            elif policy.warn_unmatched_captions:
                warnings.append(f"Unmatched TF: {text[:80]}")
        elif current and text:
            current._body_paragraphs.append(text)
    return sections, tables, figures
