#!/usr/bin/env python3
"""
Table Extractor — Caption-based + Structural (v2 heuristic) Table extraction

Dual identification (Spec §4.8):

1. Caption-based:
   - "Table X.Y.Z-N:" pattern in paragraphs near <w:tbl> elements
   - Captioned → unconditionally included (technical table confirmed)

2. Structural v2 heuristic (caption-less tables):
   - Include: rows > 3 AND cols > 1 AND numeric_density > 0
   - Exclude: tdoc_dense (Tdoc 번호 수 ≥ 행 수의 절반), agenda/schedule,
     formatting (cells ≤ 4)

HTML conversion: gridSpan→colspan, vMerge→rowspan (state machine).
Cell text: docx_text.marked_text (OMML → [EQUATION], drawn objects → [FIGURE] / [EQUATION],
text-box text inline); 칸 OMML은 `equations`에 LaTeX 목록으로 둔다.
"""

import html
import re
import sys
import zipfile
from pathlib import Path
from typing import Optional
from types import SimpleNamespace

from lxml import etree
from xml.etree import ElementTree as ET

from models import TableInfo, repo_relative
from annex import block_annex_start
from equation_converter import EquationConverter

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import caption  # noqa: E402
import decision_marks  # noqa: E402
import docx_text  # noqa: E402
from meeting_slot import save_bytes_atomic  # noqa: E402

# Namespaces
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

# Tdoc reference pattern (for tdoc_dense filter)
# 느슨한 꼴(`R1- 2004871` · `R12211014`)까지 읽고 `R1-2004871` 꼴로 바꾼다 — decision_marks.tdoc_number 참고.
TDOC_REF_PATTERN = re.compile(decision_marks.tdoc_number(r"\d", "7"))

# Agenda/schedule keywords (for admin table filter)
AGENDA_KEYWORDS = re.compile(
    r'\b(Monday|Tuesday|Wednesday|Thursday|Friday|'
    r'AI\s*\d|SWG|Chairman|Rapporteur|Secretary)\b',
    re.IGNORECASE,
)

# Numeric content (digits, decimals, math symbols)
NUMERIC_PATTERN = re.compile(r'[\d.+\-*/=<>%]')


class TableExtractor:
    """Extract tables from DOCX Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: str):
        self.docx_path = docx_path
        self.meeting_id = meeting_id
        self._meeting_num = meeting_id.replace("RAN1#", "")

    def extract_tables(
        self, output_dir: Optional[Path] = None
    ) -> list[TableInfo]:
        """Extract all tables from the document.

        Args:
            output_dir: Directory to save HTML files

        Returns:
            List of TableInfo for identified tables
        """
        with zipfile.ZipFile(self.docx_path, 'r') as zf:
            xml_content = docx_text.zip_part(zf, 'word/document.xml')

        root = ET.fromstring(xml_content)
        body = root.find(f'{{{W_NS}}}body')
        if body is None:
            return []

        body_children = list(docx_text.iter_blocks(body))
        # Annex 는 Phase-2 범위 밖이다 — 부록 시작 블록부터 뒤의 표는 읽지 않는다
        body_children = body_children[:block_annex_start(self.docx_path, body_children)]
        # 칸 안 그림 · OLE 개체를 수식 그림과 그 밖의 그림으로 가른다
        is_equation_image = docx_text.equation_images(self.docx_path)

        tables: list[TableInfo] = []
        seq = 0

        for i, child in enumerate(body_children):
            if child.tag != f'{{{W_NS}}}tbl':
                continue

            # Detect caption
            caption, caption_number = _detect_caption(body_children, i)

            if caption:
                # Caption-based: unconditionally include
                html = _convert_table_to_html(child, is_equation_image)
                equations = _extract_cell_equations(child)
                file_path = self._save_html(
                    html, output_dir, seq, caption_number
                )

                tables.append(TableInfo(
                    table_id=f"TBL-{self._meeting_num}-{seq + 1:03d}",
                    meeting_id=self.meeting_id,
                    file_path=repo_relative(file_path) if file_path else "",
                    paragraph_index=i,
                    caption=caption,
                    table_number=f"Table {caption_number}" if caption_number else None,
                    equations=equations,
                ))
                seq += 1
            else:
                # Structural v2 heuristic
                if _is_technical_table(child):
                    html = _convert_table_to_html(child, is_equation_image)
                    equations = _extract_cell_equations(child)
                    file_path = self._save_html(html, output_dir, seq)

                    tables.append(TableInfo(
                        table_id=f"TBL-{self._meeting_num}-{seq + 1:03d}",
                        meeting_id=self.meeting_id,
                        file_path=repo_relative(file_path) if file_path else "",
                        paragraph_index=i,
                        equations=equations,
                    ))
                    seq += 1

        return tables

    def _save_html(
        self,
        html: str,
        output_dir: Optional[Path],
        seq: int,
        caption_number: Optional[str] = None,
    ) -> Optional[Path]:
        """Save table HTML to file."""
        if not output_dir:
            return None

        safe_num = caption_number.replace('.', '-') if caption_number else ""
        filename = f"TBL-{self._meeting_num}-{seq + 1:03d}"
        if safe_num:
            filename += f"_{safe_num}"
        filename += ".html"

        out_path = output_dir / filename
        full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{self.meeting_id} - Table {seq + 1}</title>
<style>
  table {{ border-collapse: collapse; }}
  td, th {{ border: 1px solid #333; padding: 4px 8px; }}
</style>
</head>
<body>
{html}
</body>
</html>"""
        # 자리는 쓸 때 만든다 — 먼저 만들면 표가 0 장인 회의마다 빈 폴더가
        # 남고, 그 빈 폴더는 「0 건이었다」와 「시작하자마자 죽었다」를
        # 구분하지 못한다.
        output_dir.mkdir(parents=True, exist_ok=True)
        save_bytes_atomic(out_path, full_html.encode('utf-8'))
        return out_path


# ------------------------------------------------------------------
# Caption detection
# ------------------------------------------------------------------

def _detect_caption(
    body_children: list[ET.Element], table_index: int
) -> tuple[Optional[str], Optional[str]]:
    """Detect table caption in paragraphs near the table.

    Checks offset -1, -2, -3 (paragraphs before the table).
    Returns (caption_text, caption_number) or (None, None).
    """
    search_start = max(0, table_index - 3)
    for idx in range(table_index - 1, search_start - 1, -1):
        elem = body_children[idx]
        if elem.tag != f'{{{W_NS}}}p':
            continue
        found = caption.read(caption.TABLE, elem)
        if found:
            number, rest = found
            full_caption = f"Table {number}" + (f": {rest}" if rest else "")
            return full_caption, number
    return None, None


# ------------------------------------------------------------------
# Heuristic: Structural identification
# ------------------------------------------------------------------

def _is_technical_table(tbl_elem: ET.Element) -> bool:
    """Apply v2 heuristic to determine if table is technical content.

    Include: rows > 3 AND cols > 1 AND numeric_density > 0
    Exclude: tdoc_dense (Tdoc 번호 수 ≥ 행 수의 절반), agenda pattern, formatting (cells ≤ 4)
    """
    grid = docx_text.table_grid(tbl_elem)  # 지운 행은 빼고 래퍼 안의 행까지
    row_count = len(grid)
    if row_count <= 3:
        return False
    if _is_tdoc_header(grid):
        return False

    # Column count from grid or first row
    col_count = _get_col_count(tbl_elem, grid)
    if col_count <= 1:
        return False

    # Total cell count (after expansion)
    total_cells = row_count * col_count
    if total_cells <= 4:
        return False

    # Collect all text
    all_text = _get_element_text(tbl_elem)
    if not all_text.strip():
        return False

    # Numeric density check
    numeric_chars = len(NUMERIC_PATTERN.findall(all_text))
    if numeric_chars == 0:
        return False

    # Tdoc dense check: 표 전체의 Tdoc 번호 수가 행 수의 절반 이상이면 Tdoc 목록 표로 본다
    tdoc_refs = TDOC_REF_PATTERN.findall(all_text)
    if len(tdoc_refs) >= row_count * 0.5:
        return False

    # Agenda/schedule pattern check
    if AGENDA_KEYWORDS.search(all_text):
        # Count keyword density
        keyword_matches = len(AGENDA_KEYWORDS.findall(all_text))
        if keyword_matches >= 3:
            return False

    return True


# 3GPP Tdoc 머리 칸 이름 — 회의록 첫머리에 `Agenda Item: | 2.1` · `Source: | …` 꼴 표로 놓인다
TDOC_HEADER_LABELS = frozenset({'agenda item', 'source', 'title', 'document for'})


def _is_tdoc_header(grid: list) -> bool:
    """행마다 첫 칸이 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표인가.

    회의록 자신의 머리 칸이라 기술 표가 아니다. 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 행 · 열 · 숫자
    조건을 모두 넘는다(RAN5#111 Final Report).
    """
    firsts = [cells[0] for _gone, cells in grid if cells]
    return len(firsts) == len(grid) and all(
        docx_text.cell_text(c.tc).strip().rstrip(':').strip().lower() in TDOC_HEADER_LABELS for c in firsts)


def _get_col_count(
    tbl_elem: ET.Element, grid: list
) -> int:
    """Get column count from grid definition or first row (`docx_text.table_grid` 행)."""
    tbl_grid = tbl_elem.find(f'{{{W_NS}}}tblGrid')
    if tbl_grid is not None:
        return len(tbl_grid.findall(f'{{{W_NS}}}gridCol'))
    if grid:
        return sum(c.span for c in grid[0][1])
    return 0


# ------------------------------------------------------------------
# HTML conversion
# ------------------------------------------------------------------

def _convert_table_to_html(tbl_elem: ET.Element, is_equation_image=None) -> str:
    """Convert <w:tbl> to HTML <table>.

    행 · 칸은 `docx_text.table_grid` 로 얻는다 — 블록 래퍼(sdt · customXml) 안의 행 · 칸까지 읽고, 행 지움 표시
    (`w:trPr/w:del`)가 있는 행은 뺀다. gridSpan→colspan, vMerge→rowspan 과 행 앞 빈 열(`w:gridBefore`)의 빈 칸은
    `docx_text.html_cells` 가 정한다(세로 합침이 이어지는 칸은 내지 않는다).
    주의: 행 · 칸을 `findall(w:tr)` · `findall(w:tc)` 로 돌면 지운 행이 표에 남고, 합침을 시작한 칸이 지운 행에
    있으면 아래 이어지는 칸이 빠져 그 행의 열이 모자란다.
    """
    grid = docx_text.table_grid(tbl_elem)
    rows_html: list[list[str]] = [[] for _ in grid]

    for row_idx, tc_cell, colspan, rowspan in docx_text.html_cells(grid):
        cell_text = _cell_to_html(tc_cell.tc, is_equation_image) if tc_cell is not None else ''

        attrs = []
        if colspan > 1:
            attrs.append(f'colspan="{colspan}"')
        if rowspan > 1:
            attrs.append(f'rowspan="{rowspan}"')

        attr_str = (' ' + ' '.join(attrs)) if attrs else ''
        rows_html[row_idx].append(f'    <td{attr_str}>{cell_text}</td>')

    # 칸이 모두 위 행의 rowspan 에 덮인 행도 `<tr>` 로 남긴다 — 빼면 위 행의 rowspan 이 다음 행까지 내려온다.
    html_rows = ['  <tr>\n' + '\n'.join(cells_html) + '\n  </tr>' if cells_html else '  <tr></tr>'
                 for cells_html in rows_html]
    return '<table>\n' + '\n'.join(html_rows) + '\n</table>'


def _cell_to_html(tc: ET.Element, is_equation_image=None) -> str:
    """칸 글을 HTML 로. 칸 안 문단은 `<br>` 로 잇고 수식 · 그림 자리에는 표지를 넣는다.

    글은 공용 `docx_text.marked_text` 로 읽는다 — 변경 표시 · 하이퍼링크 · `w:sdt` · 필드 안 글도 읽고
    지운 글은 뺀다. 수식(OMML)은 `[EQUATION]`, 그림은 `[FIGURE]`(MathType 그림 · OLE 수식은 `[EQUATION]`,
    `is_equation_image` 가 가른다)로 남기고 글상자 안 글을 넣는다. 칸 안 표는 같은 판독기로 행마다
    `| 칸 | 칸 |` 한 줄로 넣는다. `<` · `&` 는 이스케이프한다.
    """
    def marked(p) -> str:
        return docx_text.marked_text(p, is_equation_image=is_equation_image)

    parts = []
    for block in docx_text.iter_blocks(tc):
        if block.tag == f'{{{W_NS}}}p':
            lines = [marked(block)]
        else:
            lines = docx_text.table_line_rows(block, para=marked)
        for line in lines:
            if line:
                parts.append(html.escape(line, quote=False).replace('\n', '<br>'))
    return '<br>'.join(parts)


# ------------------------------------------------------------------
# Equation extraction from cells
# ------------------------------------------------------------------

# 수식을 찾아 내려가지 않는 자리: 글상자 대체본(본래 글상자와 같은 것) · 지운 변경 표시(칸 글에서도 빠진다) ·
# 글상자 안(그 문단은 `iter_all_paragraphs` 가 따로 내준다)
_NOT_OWN_MATH = {f'{{{docx_text.MC_NS}}}Fallback', f'{{{W_NS}}}del', f'{{{W_NS}}}moveFrom',
                 f'{{{W_NS}}}txbxContent'}


def _own_math(elem: ET.Element):
    for child in elem:
        if child.tag == f'{{{M_NS}}}oMath':
            yield child
        elif child.tag not in _NOT_OWN_MATH:
            yield from _own_math(child)


def _extract_cell_equations(tbl_elem: ET.Element) -> list[str]:
    """HTML 에 표시하는 칸의 OMML을 문단 차례로 LaTeX 목록에 둔다.

    지운 행과 세로 합침이 이어지는 칸은 제외하고, 칸 안 표와 글상자는 기존 선택 순서를 따른다.
    선택한 수식을 바꾸지 못하면 빈 목록으로 숨기지 않고 멈춘다.
    """
    paragraphs = []
    for omath in (omath for p in _shown_paragraphs(tbl_elem) for omath in _own_math(p)):
        # 주의: Pandoc 은 문서 머리에 선언한 `w:` · `m:` 접두어로만 수식 요소를 알아본다. `ET.tostring` 이
        # 붙이는 `ns0:` 접두어로 넘기면 수식이 모두 빈 글로 나온다(RAN1#100-e 의 수식 든 표 7개 전부).
        paragraph = etree.Element(f'{{{W_NS}}}p', nsmap={'w': W_NS, 'm': M_NS})
        _append_copy(paragraph, omath)
        # 주의: 변환기는 그리는 글이 없는 수식(변경 표시로 모두 지운 것 · 공백뿐인 것)을 부르지 않는다 —
        # 칸 글의 `[EQUATION]` 과 같은 술어로 골라야 그런 수식을 바꾸지 못한 것으로 읽지 않는다(RAN1#114b 의 지운 `N_preamble^rep`).
        if docx_text.math_text(paragraph[0], False):
            paragraphs.append(SimpleNamespace(_element=paragraph))
    if not paragraphs:
        return []

    converter = EquationConverter()
    try:
        converted = converter.preprocess_paragraphs(paragraphs)
        equations = []
        for index in range(len(paragraphs)):
            latex = converted.get(index, {}).get(0)
            if not isinstance(latex, str) or not latex.strip():
                raise RuntimeError("표 칸 수식을 LaTeX로 바꾸지 못했다")
            equations.append(f'${latex}$')
        return equations
    finally:
        converter.cleanup()


def _append_copy(parent, elem: ET.Element):
    """ElementTree 요소를 lxml `parent` 아래에 옮겨 적는다 — 접두어는 `parent` 가 선언한 것을 따른다."""
    copied = etree.SubElement(parent, elem.tag, dict(elem.attrib))
    copied.text = elem.text
    for child in elem:
        _append_copy(copied, child).tail = child.tail
    return copied


def _shown_paragraphs(tbl_elem: ET.Element, top: bool = True):
    """표 셀과 글상자에서 수식 변환에 사용할 문단을 문서 순서로 반환한다."""
    grid = docx_text.table_grid(tbl_elem)
    # 중첩 표도 HTML에 표시되는 셀 선택 규칙을 따른다. 세로 병합의 연속 셀은 시작 셀에 포함된다.
    cells = [c for _r, c, _n in docx_text.shown_cells(grid)]
    for c in cells:
        for block in docx_text.iter_blocks(c.tc):
            if block.tag == f'{{{W_NS}}}tbl':
                yield from _shown_paragraphs(block, top=False)
            else:
                yield block
                yield from docx_text.iter_all_paragraphs(block)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _get_element_text(elem: ET.Element) -> str:
    """요소 아래 문단의 글을 줄바꿈으로 잇는다 — 표 판정(`_is_technical_table`)이 읽는 글.

    바뀐 뒤의 글을 읽고 글상자 안 문단도 읽으며, 수식(OMML)은 그 글(`docx_text.math_text`)로 넣는다. 칸 글은
    수식 자리를 표지로 남기므로, 판정도 수식 안 숫자 · 기호를 본다 — 숫자를 수식 안에만 담은 표(프리코딩
    행렬 · 수식 기호로 쓴 변수 머리)가 숫자 없는 표로 읽혀 빠지지 않게 한다.
    """
    paras = list(docx_text.iter_all_paragraphs(elem))
    if elem.tag == f'{{{W_NS}}}p':
        paras.insert(0, elem)
    return '\n'.join(t for t in (docx_text.paragraph_text(p, math=True) for p in paras) if t)


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------

def extract_tables_from_docx(
    docx_path: Path,
    meeting_id: str,
    output_dir: Optional[Path] = None,
) -> list[TableInfo]:
    """Extract tables from a DOCX file.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Meeting ID
        output_dir: Directory to save HTML files

    Returns:
        List of TableInfo
    """
    extractor = TableExtractor(docx_path, meeting_id)
    return extractor.extract_tables(output_dir)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python table_extractor.py <docx_path> [output_dir]")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    # 회의는 파이프라인(report_parser)과 같은 규칙으로 읽는다 — 파일 이름의 마지막 `-` 뒤 토막을 떼면
    # `Final_Report_RAN1-100-e` 가 `RAN1#e` 가 되고, 정본 회의 ID 와 다른 ID · 파일 이름이 나온다
    from report_parser import ReportParser
    meeting_id = ReportParser._extract_meeting_id(docx_path)

    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    tables = extract_tables_from_docx(docx_path, meeting_id, output_dir)

    print(f"Extracted from {docx_path.name}:")
    print(f"  Tables: {len(tables)}")
    captioned = [t for t in tables if t.caption]
    structural = [t for t in tables if not t.caption]
    print(f"    Caption-based: {len(captioned)}")
    print(f"    Structural: {len(structural)}")

    for t in captioned[:5]:
        print(f"  {t.table_id}: {t.caption}")
    for t in structural[:3]:
        print(f"  {t.table_id}: (structural)")
