#!/usr/bin/env python3
"""
TOC Parser for RAN4 Final Reports

Spec §4.7: RAN4 Heading 스타일 매핑
- toc 1~7: Heading N과 동일 레벨로 매핑 (RAN4 고유)
- TOC 1~3 (대문자): toc N과 동일 레벨로 매핑 (RAN4 고유)

Parses TOC entries (toc 1-7, TOC 1-3 styles) to build agenda_number -> title mapping.
"""

import re
import sys
from pathlib import Path
from typing import Optional


from models import TocEntry
from annex import element_style_name, style_names

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402


# Pattern to extract agenda number, title, and page number from TOC text
TOC_PATTERN = agenda_number.TOC_LINE

# Alternative pattern without page number
TOC_PATTERN_NO_PAGE = agenda_number.HEAD

# 목차 스타일 이름(소문자): "toc 1".."toc 7", 대문자 "TOC 1".."TOC 3" 도 소문자로 같은 꼴이다
_TOC_STYLE_RE = re.compile(r'^toc (\d+)$')


def parse_toc_from_docx(docx_path: Path) -> list[TocEntry]:
    """Parse TOC entries from a DOCX file.

    Spec §4.7: RAN4는 toc 1~7 + TOC 1~3(대문자) 스타일 사용. 스타일은 이름으로 가린다 — 일부 보고서는 목차
    스타일 id 가 이름과 다르다(id `10` 의 이름이 `toc 1` 인 식). para.style 접근은 python-docx 스타일 해석으로
    문단당 수 ms 소요 → 25K 문단 문서에서 300초+ 라서, styles.xml 의 id → 이름 표를 한 번 만들어 읽는다.
    """
    doc = docx_text.open_document(docx_path)
    styles = style_names(doc.styles.element)
    toc_entries = []

    for idx, para in enumerate(docx_text.body_paragraphs(doc)):
        m = _TOC_STYLE_RE.match(element_style_name(para._element, styles))
        if not m:
            continue
        level = int(m.group(1))
        if not (1 <= level <= 7):
            continue

        text = docx_text.final_text(para)
        entry = _parse_toc_text(text, level, idx)
        if entry:
            toc_entries.append(entry)

    return toc_entries


def _parse_toc_text(text: str, level: int, para_index: int) -> Optional[TocEntry]:
    """Parse TOC text to extract agenda number, title, and page number."""
    if not text:
        return None

    # Try pattern with page number
    match = TOC_PATTERN.match(text)
    if match:
        return TocEntry(
            agenda_number=match.group(1),
            title=match.group(2).strip(),
            level=level,
            page_number=int(match.group(3)),
            paragraph_index=para_index,
        )

    # Try pattern without page number
    match = TOC_PATTERN_NO_PAGE.match(text)
    if match:
        return TocEntry(
            agenda_number=match.group(1),
            title=match.group(2).strip(),
            level=level,
            page_number=None,
            paragraph_index=para_index,
        )

    return None
