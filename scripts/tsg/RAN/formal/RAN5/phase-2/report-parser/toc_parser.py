#!/usr/bin/env python3
"""
TOC Parser for RAN5 Final Reports

Spec §4.6: RAN5 Heading 스타일 매핑 (전수 스캔 확인)
- TOC1~TOC8: Heading N과 동일 레벨로 매핑 (표준 스타일)
- 커스텀 스타일 0건 (RAN4의 toc(소문자)/R4_Topic/FP/TH 없음)

Parses TOC entries (TOC 1-8 styles) to build agenda_number -> title mapping.
"""

import sys
from pathlib import Path
from typing import Optional


from models import TocEntry

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402


# Pattern to extract agenda number, title, and page number from TOC text
TOC_PATTERN = agenda_number.TOC_LINE

# Alternative pattern without page number
TOC_PATTERN_NO_PAGE = agenda_number.HEAD


def parse_toc_from_docx(docx_path: Path) -> list[TocEntry]:
    """Parse TOC entries from a DOCX file.

    Spec §4.6: RAN5는 TOC1~TOC8 표준 스타일 사용.
    """
    doc = docx_text.open_document(docx_path)
    toc_entries = []

    for idx, para in enumerate(docx_text.body_paragraphs(doc)):
        style_name = para.style.name if para.style else ""
        style_lower = style_name.lower()

        # Check for TOC styles: "toc 1" ~ "toc 8", "TOC 1" ~ "TOC 8"
        if style_lower.startswith('toc '):
            try:
                level = int(style_lower.split()[-1])
            except (ValueError, IndexError):
                continue

            if 1 <= level <= 8:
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
