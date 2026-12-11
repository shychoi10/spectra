#!/usr/bin/env python3
"""
Table Extractor for RAN3 Final Reports

Spec Step 7 §4.6: Caption-based + Structural table extraction.
RAN1 대비 차이:
- equations 속성 대신 표 HTML에 [EQUATION] 표지를 남긴다
- TDoc dense filter: R3-XXXXXX 패턴 사용
- RAN3 prefix: RAN3_
"""

import html
import re
import sys
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from models import TableInfo, repo_relative
from annex import block_annex_start

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import caption  # noqa: E402
import decision_marks  # noqa: E402
import docx_text  # noqa: E402
from meeting_slot import save_bytes_atomic  # noqa: E402

# Namespaces
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

# Tdoc reference pattern — RAN3: R3-XXXXXX
# 공백·구분자 변형이 있는 R3 참조도 공용 decision_marks.tdoc_number("3", "6")로 읽는다.
TDOC_REF_PATTERN = re.compile(decision_marks.tdoc_number("3", "6"))

# Agenda/schedule keywords
AGENDA_KEYWORDS = re.compile(
    r'\b(Monday|Tuesday|Wednesday|Thursday|Friday|'
    r'AI\s*\d|SWG|Chairman|Rapporteur|Secretary)\b',
    re.IGNORECASE,
)

# Numeric content
NUMERIC_PATTERN = re.compile(r'[\d.+\-*/=<>%]')


class TableExtractor:
    """Extract tables from RAN3 DOCX Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: str):
        self.docx_path = docx_path
        self.meeting_id = meeting_id
        self._meeting_num = meeting_id.replace("RAN3#", "")

    def extract_tables(
        self, output_dir: Optional[Path] = None
    ) -> list[TableInfo]:
        """Extract all tables from the document."""
        with zipfile.ZipFile(self.docx_path, 'r') as zf:
            xml_content = docx_text.zip_part(zf, 'word/document.xml')

        root = ET.fromstring(xml_content)
        body = root.find(f'{{{W_NS}}}body')
        if body is None:
            return []

        body_children = list(docx_text.iter_blocks(body))
        # Annex 는 Phase-2 범위 밖이다: 부록 시작 블록부터 뒤의 표는 읽지 않는다
        body_children = body_children[:block_annex_start(self.docx_path, body_children)]
        # 셀 안의 이미지·OLE 개체가 수식인지 일반 그림인지 판정할 정보를 읽는다.
        is_equation_image = docx_text.equation_images(self.docx_path)

        tables: list[TableInfo] = []
        seq = 0

        for i, child in enumerate(body_children):
            if child.tag != f'{{{W_NS}}}tbl':
                continue

            caption, caption_number = _detect_caption(body_children, i)

            if caption:
                html = _convert_table_to_html(child, is_equation_image)
                file_path = self._save_html(html, output_dir, seq, caption_number)
                tables.append(TableInfo(
                    table_id=f"TBL-{self._meeting_num}-{seq + 1:03d}",
                    meeting_id=self.meeting_id,
                    file_path=repo_relative(file_path) if file_path else "",
                    paragraph_index=i,
                    caption=caption,
                    table_number=f"Table {caption_number}" if caption_number else None,
                ))
                seq += 1
            else:
                if _is_technical_table(child):
                    html = _convert_table_to_html(child, is_equation_image)
                    file_path = self._save_html(html, output_dir, seq)
                    tables.append(TableInfo(
                        table_id=f"TBL-{self._meeting_num}-{seq + 1:03d}",
                        meeting_id=self.meeting_id,
                        file_path=repo_relative(file_path) if file_path else "",
                        paragraph_index=i,
                    ))
                    seq += 1

        return tables

    def _save_html(
        self, html: str, output_dir: Optional[Path], seq: int,
        caption_number: Optional[str] = None,
    ) -> Optional[Path]:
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
        # 표 파일을 실제 저장할 때 디렉터리를 생성해 표가 없는 회의에는 빈 폴더를 남기지 않는다.
        output_dir.mkdir(parents=True, exist_ok=True)
        save_bytes_atomic(out_path, full_html.encode('utf-8'))
        return out_path


def _detect_caption(
    body_children: list, table_index: int
) -> tuple[Optional[str], Optional[str]]:
    """Detect table caption in paragraphs near the table."""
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


def _is_technical_table(tbl_elem: ET.Element) -> bool:
    """Apply v2 heuristic for structural table identification."""
    grid = docx_text.table_grid(tbl_elem)  # 지운 행은 빼고 래퍼 안의 행까지
    row_count = len(grid)
    if row_count <= 3:
        return False
    if _is_tdoc_header(grid):
        return False

    col_count = _get_col_count(tbl_elem, grid)
    if col_count <= 1:
        return False

    total_cells = row_count * col_count
    if total_cells <= 4:
        return False

    all_text = _get_element_text(tbl_elem)
    if not all_text.strip():
        return False

    numeric_chars = len(NUMERIC_PATTERN.findall(all_text))
    if numeric_chars == 0:
        return False

    # Tdoc dense check — RAN3 패턴
    tdoc_refs = TDOC_REF_PATTERN.findall(all_text)
    if len(tdoc_refs) >= row_count * 0.5:
        return False

    if AGENDA_KEYWORDS.search(all_text):
        keyword_matches = len(AGENDA_KEYWORDS.findall(all_text))
        if keyword_matches >= 3:
            return False

    return True


# 3GPP TDoc 표지의 필드명: 보고서 앞부분의 `Agenda Item: | 2.1`, `Source: | …` 형식 표를 식별한다.
TDOC_HEADER_LABELS = frozenset({'agenda item', 'source', 'title', 'document for'})


def _is_tdoc_header(grid: list) -> bool:
    """각 행의 첫 셀이 TDoc 표지의 필드명인지 검사한다.

    `Agenda Item:`, `Source:`, `Title:`, `Document for:`만으로 구성된 표는
    기술 내용이 아닌 문서 메타데이터로 분류한다. 과거 RAN5#111 보고서의
    4행 2열 표처럼 의제 번호와 회의 번호가 있어도 기술 표에서 제외한다.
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


def _convert_table_to_html(tbl_elem: ET.Element, is_equation_image=None) -> str:
    """Convert <w:tbl> to HTML <table>.

    `docx_text.table_grid`로 sdt·customXml 내부의 행·셀까지 읽고 삭제 표시가 있는
    행(`w:trPr/w:del`)은 제외한다. `docx_text.html_cells`가 gridSpan을 colspan으로,
    vMerge를 rowspan으로 바꾸고 행 앞의 빈 열(`w:gridBefore`)도 반영한다.
    세로 병합의 후속 셀은 별도로 출력하지 않는다. 공용 함수를 사용해 삭제된 행과
    병합 시작 셀의 이동을 반영하며 HTML의 열 수와 병합 범위를 유지한다.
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

    # 모든 셀이 위 행의 rowspan에 포함된 행도 <tr>로 남겨 병합 범위가 다음 행까지 확장되지 않게 한다.
    html_rows = ['  <tr>\n' + '\n'.join(cells_html) + '\n  </tr>' if cells_html else '  <tr></tr>'
                 for cells_html in rows_html]
    return '<table>\n' + '\n'.join(html_rows) + '\n</table>'


def _cell_to_html(tc: ET.Element, is_equation_image=None) -> str:
    """셀 문단을 `<br>`로 연결하고 수식·그림 위치 표시를 포함한 HTML로 변환한다.

    공용 `docx_text.marked_text`로 변경 표시·하이퍼링크·w:sdt·필드·글상자의
    확정된 텍스트를 읽고 삭제된 텍스트는 제외한다. OMML 수식은 `[EQUATION]`,
    일반 그림은 `[FIGURE]`로 표시한다. MathType 그림·OLE 수식의 구분에는
    `is_equation_image`를 사용한다. 셀 안의 중첩 표는 각 행을 `| 셀 | 셀 |`
    형식의 텍스트로 넣고 `<`, `&`는 HTML 이스케이프한다.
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


def _get_element_text(elem: ET.Element) -> str:
    """기술 표 판정에 사용할 문단 텍스트를 줄바꿈으로 연결한다.

    변경 내용이 반영된 텍스트와 글상자 문단을 읽고 OMML 수식의 텍스트도 포함한다.
    HTML 저장용 셀 텍스트는 수식 위치만 표시하지만, 기술 표 판정에서는 수식 내부의
    숫자·기호까지 확인한다. 따라서 숫자가 수식에만 있는 행렬 표도 판정할 수 있다.
    """
    paras = list(docx_text.iter_all_paragraphs(elem))
    if elem.tag == f'{{{W_NS}}}p':
        paras.insert(0, elem)
    return '\n'.join(t for t in (docx_text.paragraph_text(p, math=True) for p in paras) if t)


def extract_tables_from_docx(
    docx_path: Path, meeting_id: str, output_dir: Optional[Path] = None,
) -> list[TableInfo]:
    """Public API: Extract tables from a RAN3 DOCX file."""
    extractor = TableExtractor(docx_path, meeting_id)
    return extractor.extract_tables(output_dir)
