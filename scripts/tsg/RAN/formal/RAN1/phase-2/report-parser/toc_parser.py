#!/usr/bin/env python3
"""
TOC Parser - Extract Agenda number to Title mapping from Table of Contents

Parses TOC entries (toc 1-5 styles) to build a mapping table:
  agenda_number -> title

This mapping is used to assign correct agenda numbers to Headings.
"""

import sys
from pathlib import Path
from typing import Optional


from models import TocEntry

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402


# Pattern to extract agenda number, title, and page number from TOC text
# Examples:
#   "7.1\tSynthetic topic maintenance\t12"
#   "9.1.1.1\tExample feature evaluation\t45"
TOC_PATTERN = agenda_number.TOC_LINE

# Alternative pattern without page number (some edge cases)
TOC_PATTERN_NO_PAGE = agenda_number.HEAD


def parse_toc_from_docx(docx_path: Path) -> list[TocEntry]:
    """
    Parse TOC entries from a DOCX file.

    Args:
        docx_path: Path to the DOCX file

    Returns:
        List of TocEntry objects with agenda number, title, and level
    """
    doc = docx_text.open_document(docx_path)
    toc_entries = []

    for idx, para in enumerate(docx_text.body_paragraphs(doc)):
        style_name = para.style.name.lower() if para.style else ""

        # Check for TOC styles (toc 1, toc 2, ..., toc 5)
        if style_name.startswith('toc '):
            try:
                level = int(style_name.split()[-1])
            except (ValueError, IndexError):
                continue

            if 1 <= level <= 5:
                text = docx_text.final_text(para)
                entry = _parse_toc_text(text, level, idx)
                if entry:
                    toc_entries.append(entry)

    return toc_entries


def _parse_toc_text(text: str, level: int, para_index: int) -> Optional[TocEntry]:
    """
    Parse TOC text to extract agenda number, title, and page number.

    Args:
        text: Raw TOC text like "7.1\tSynthetic topic maintenance\t12"
        level: TOC level (1-5)
        para_index: Paragraph index in document

    Returns:
        TocEntry if parsing successful, None otherwise
    """
    if not text:
        return None

    # Try pattern with page number (normal DOCX with tabs/spaces)
    match = TOC_PATTERN.match(text)
    if match:
        agenda_number = match.group(1)
        title = match.group(2).strip()
        page_number = int(match.group(3))

        return TocEntry(
            agenda_number=agenda_number,
            title=title,
            level=level,
            page_number=page_number,
            paragraph_index=para_index
        )

    # Try pattern without page number
    match = TOC_PATTERN_NO_PAGE.match(text)
    if match:
        agenda_number = match.group(1)
        title = match.group(2).strip()

        return TocEntry(
            agenda_number=agenda_number,
            title=title,
            level=level,
            page_number=None,
            paragraph_index=para_index
        )

    return None


if __name__ == "__main__":
    # Test with a sample file
    import sys

    if len(sys.argv) < 2:
        print("Usage: python toc_parser.py <docx_path>")
        sys.exit(1)

    docx_path = Path(sys.argv[1])

    entries = parse_toc_from_docx(docx_path)

    print(f"Found {len(entries)} TOC entries:")
    for entry in entries[:20]:  # Show first 20
        print(f"  [{entry.level}] {entry.agenda_number}: {entry.title[:50]}...")

    if len(entries) > 20:
        print(f"  ... and {len(entries) - 20} more")
