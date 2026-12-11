#!/usr/bin/env python3
"""
Figure Extractor — Caption-based + Structural Figure/Image extraction

Extracts figures from DOCX Final Reports using two identification methods:

1. Caption-based (Spec Step 4 §4.2):
   - Detects "Figure X:" paragraphs (definition, not reference)
   - Extracts image from offset -1 (previous element)
   - Supports both body-level and table-internal captions

2. Structural (Spec Step 4 §4.2):
   - 본문의 그림 단위 전부(`docx_figures.report_units`): DrawingML 그림 · VML 그림 · 수식이 아닌 OLE 개체
     (Visio 등) · 도형 묶음 · 그리기 캔버스 · SmartArt · chartex. 표 칸 · 글상자 안 단위도 포함하며 크기 하한이 없다.
     수식 그림 · 수식 OLE · 낱 도형 · 글상자는 그 모듈이 그림으로 치지 않는다
   - 표지 구간(`docx_figures.cover_end` 앞)과 범위 밖 부록 블록(`annex.annex_blocks`)은 뺀다
   - 캡션 경로가 이미 가진 그림((그림이 놓인 최상위 블록 번호, 관계 id))을 하나라도 담은 단위는 뺀다
   - 그림 없이 DrawingML 차트를 그린 단위(`ReportUnit.chart`)는 차트 경로의 몫이라 뺀다
   - 그림 단위에 포함된 부품마다 FigureInfo 하나(파일 하나, paragraph_index 는 모두 단위의 최상위 블록 번호).
     부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 파일로 둔다. 캡션 · 그림 번호는 비운다
   - 본문 블록만 본다(머리말 · 꼬리말 제외)

   > 주의: 크기 하한(50KB)으로 고르면 캡션 없는 작은 그림과, 최상위 문단의 DrawingML `a:blip` 이 아닌 그림
   > (VML 그림 · OLE 개체 · 도형으로 그린 묶음 · 캔버스 · 표 칸 안 그림)이 모두 빠진다. 하한이 막으려던
   > 3GPP 로고는 크기나 그림 해시가 아니라 표지 경계로 뺀다: 로고는 표지에 놓이고, 해시로 가리면
   > 회의마다 같은 그림을 다시 실은 본문 그림까지 지운다. 하한이 막으려던 수식 그림은 단위 판정이 수식으로
   > 가려 뺀다. 차트는 차트 경로가 차트로 뽑으므로 그림으로 한 번 더 세지 않는다(chartex 는 DrawingML 차트가
   > 아니라 그림으로 남는다). 캡션 그림은 첫 파일과 추가 부품을 같은 항목에 연결한다.
   > 캡션 경로의 중복 판정 키가 관계 id 만이면, 같은 그림 부품을 다른 블록에서 다시 쓴 캡션 없는 그림이 빠진다.

RAN2 has no chart extractor. This module identifies chart drawings
(no blip, has <c:chart>) and returns them as chart candidates.
report_parser warns when candidates appear; it does not publish chart records.

Output: List of FigureInfo with extracted image files.
"""

import sys
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from models import FigureInfo, repo_relative
from annex import annex_blocks

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import caption  # noqa: E402
import docx_figures  # noqa: E402
import docx_text  # noqa: E402
from meeting_slot import save_bytes_atomic  # noqa: E402


# Namespaces
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
WP_NS = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
C_NS = 'http://schemas.openxmlformats.org/drawingml/2006/chart'
V_NS = 'urn:schemas-microsoft-com:vml'
O_NS = 'urn:schemas-microsoft-com:office:office'

MC_NS = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
TXBX_TAG = f'{{{W_NS}}}txbxContent'
FALLBACK_TAG = f'{{{MC_NS}}}Fallback'

REL_CHART_TYPE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart'


class FigureExtractor:
    """Extract figures from a DOCX Final Report.

    Works at the ZIP/XML level for image extraction while using
    paragraph indices for alignment with the rest of the parser.
    """

    def __init__(self, docx_path: Path, meeting_id: str):
        self.docx_path = docx_path
        self.meeting_id = meeting_id
        self._meeting_num = meeting_id.replace("RAN2#", "")

        # Loaded from ZIP
        self._rels: dict[str, tuple[str, str]] = {}  # rId → (target, type)
        self._body: Optional[ET.Element] = None
        self._body_children: list[ET.Element] = []
        self._outside: set[int] = set()  # 범위 밖 부록 블록 번호
        self._zf: Optional[zipfile.ZipFile] = None
        self._caption_figures: dict[tuple[int, str], list[FigureInfo]] = {}

    def extract_figures(
        self, output_dir: Optional[Path] = None
    ) -> tuple[list[FigureInfo], list[dict]]:
        """Extract all figures from the document.

        Args:
            output_dir: Directory to save extracted images.
                        If None, images are not saved.

        Returns:
            (figures, chart_candidates):
            - figures: List of FigureInfo for identified figures
            - chart_candidates: List of dicts for chart_extractor
              [{rId, chart_target, paragraph_index, caption}]
        """
        self._caption_figures = {}
        self._zf = zipfile.ZipFile(self.docx_path, 'r')
        try:
            self._load_relationships()
            self._load_body()

            # Caption-based extraction
            caption_figures, caption_keys, chart_candidates = (
                self._extract_caption_based(output_dir)
            )
            chart_candidates = self._merge_chart_candidates(chart_candidates)

            # Structural extraction (uncaptioned figure units)
            structural_figures = self._extract_structural(
                output_dir, caption_keys, len(caption_figures)
            )

            return caption_figures + structural_figures, chart_candidates
        finally:
            self._zf.close()
            self._zf = None

    def _load_relationships(self) -> None:
        """Parse word/_rels/document.xml.rels for rId mapping."""
        try:
            rels_xml = docx_text.zip_part(self._zf, 'word/_rels/document.xml.rels')
        except KeyError:
            return
        root = ET.fromstring(rels_xml)
        for rel in root:
            if rel.attrib.get('TargetMode') == 'External':
                continue
            rid = rel.attrib.get('Id', '')
            target = rel.attrib.get('Target', '')
            rtype = rel.attrib.get('Type', '')
            self._rels[rid] = (target, rtype)

    def _part_name(self, rid: str) -> Optional[str]:
        """관계 id 가 가리키는 패키지 부품 이름(`/word/media/image1.png` 꼴). 외부 연결이거나 없으면 None."""
        target, _ = self._rels.get(rid, ('', ''))
        part = docx_text.docx_reader.resolve_relationship_part(self._zf, target)
        return '/' + part if part is not None else None

    def _load_body(self) -> None:
        """Parse word/document.xml and extract body element.

        Annex 는 Phase-2 범위 밖이라 범위 밖 부록 블록(`annex.annex_blocks`)을 건너뛴다. 블록 번호는 문서 전체 차례
        그대로 둔다. 차트 후보도 이 블록에서 나온다.
        """
        xml_content = docx_text.zip_part(self._zf, 'word/document.xml')
        root = ET.fromstring(xml_content)
        self._body = root.find(f'{{{W_NS}}}body')
        if self._body is not None:
            self._body_children = list(docx_text.iter_blocks(self._body))
            self._outside = annex_blocks(self.docx_path, self._body_children)

    # ------------------------------------------------------------------
    # Caption-based
    # ------------------------------------------------------------------

    def _extract_caption_based(
        self, output_dir: Optional[Path]
    ) -> tuple[list[FigureInfo], set[tuple[int, str]], list[dict]]:
        """Find figure captions and extract images from offset -1.

        Scans both body-level paragraphs and paragraphs inside tables.

        Returns:
            (figures, matched_keys, chart_candidates)
            - matched_keys: 캡션이 가진 그림의 (그림이 놓인 최상위 블록 번호, 관계 id). 블록 번호는
              `docx_text.iter_blocks` 차례라 `docx_figures.report_units` 의 `block` 과 같은 번호다.
              본문 캡션이면 바로 앞 블록, 표 칸 캡션이면 그 표 블록이다
        """
        figures: list[FigureInfo] = []
        matched_rids: set[tuple[int, str]] = set()
        chart_candidates: list[dict] = []
        seq = 0

        # Body-level scan
        for i, child in enumerate(self._body_children):
            if i in self._outside:
                continue
            if child.tag == f'{{{W_NS}}}p':
                found = caption.read(caption.FIGURE, child)
                if found:
                    result = self._process_caption(
                        found, i, child, self._body_children, i,
                        output_dir, seq, matched_rids, i - 1
                    )
                    if result:
                        if result[0] == 'figure':
                            figures.append(result[1])
                            seq += 1
                        elif result[0] == 'chart':
                            chart_candidates.append(result[1])

            elif child.tag == f'{{{W_NS}}}tbl':
                # Scan paragraphs inside table cells
                tbl_results = self._scan_table_for_captions(
                    child, i, output_dir, seq, matched_rids
                )
                for rtype, obj in tbl_results:
                    if rtype == 'figure':
                        figures.append(obj)
                        seq += 1
                    elif rtype == 'chart':
                        chart_candidates.append(obj)

        return figures, matched_rids, chart_candidates

    def _native_chart_refs(self, elem: ET.Element):
        """이미지 참조가 없는 native 차트 참조를 XML 차례로 읽는다.

        범위는 `docx_figures.report_units` 와 같다. `mc:Fallback`(앞 `mc:Choice` 의 대체 표현)은 따로 세지
        않는다. 차트를 담은 가장 안쪽 `w:drawing` 에 제 그림(글상자 · `mc:Fallback` 밖의 `a:blip`)이 있을 때만
        그림 단위로 보고 넘긴다 — 글상자 속 그림은 그 글상자가 따로 단위를 이룬다.
        """
        def own_blip(node: ET.Element) -> bool:
            for child in node:
                if child.tag in (TXBX_TAG, FALLBACK_TAG):
                    continue
                if child.tag == f'{{{A_NS}}}blip' or own_blip(child):
                    return True
            return False

        def walk(node: ET.Element, drawing: Optional[ET.Element]):
            for child in node:
                if child.tag == FALLBACK_TAG:
                    continue
                if child.tag == f'{{{W_NS}}}drawing':
                    yield from walk(child, child)
                elif child.tag == f'{{{C_NS}}}chart':
                    if drawing is not None and not own_blip(drawing):
                        yield child
                else:
                    yield from walk(child, drawing)

        for chart_ref in walk(elem, None):
            rid = chart_ref.get(f'{{{R_NS}}}id', '')
            target, rtype = self._rels.get(rid, ('', ''))
            if rid and target and rtype == REL_CHART_TYPE:
                yield chart_ref, rid, target

    def _merge_chart_candidates(self, caption_candidates: list[dict]) -> list[dict]:
        """캡션 정보를 실제 참조 요소에 붙이고, 제목 없는 차트도 본문 차례로 모은다.

        RAN2 는 차트를 뽑지 않지만 report_parser 의 경고가 차트를 빠짐없이 세려면 제목 없는 차트도 후보에
        들어야 한다. 캡션 경로만 후보를 내면 제목 없는 차트는 그림(`u.chart` 제외)에도 후보에도 들지 않아
        경고 없이 사라진다. 범위 밖 부록 블록(`self._outside`)은 캡션 경로와 같이 건너뛴다.
        같은 차트 부품을 여러 drawing이 쓰면 각각 다른 본문 객체다. rId로 합치지 않는다.
        캡션 후보의 기존 위치는 유지하며, 제목 없는 후보는 drawing이 놓인 블록 번호를 쓴다.
        """
        caption_by_ref = {c['_chart_ref']: c for c in caption_candidates}
        candidates = []
        for body_index, elem in enumerate(self._body_children):
            if body_index in self._outside:
                continue
            for chart_ref, rid, target in self._native_chart_refs(elem):
                candidate = dict(caption_by_ref.get(chart_ref, {
                    'rId': rid,
                    'chart_target': target,
                    'paragraph_index': body_index,
                    'caption': '',
                    'figure_number': '',
                }))
                candidate.pop('_chart_ref', None)
                candidates.append(candidate)
        return candidates

    def _scan_table_for_captions(
        self,
        tbl_elem: ET.Element,
        body_index: int,
        output_dir: Optional[Path],
        start_seq: int,
        matched_rids: set[tuple[int, str]],
    ) -> list[tuple[str, object]]:
        """Scan paragraphs within a table for figure captions."""
        results = []
        seq = start_seq

        for tc in tbl_elem.iter(f'{{{W_NS}}}tc'):
            cell_children = list(docx_text.iter_blocks(tc))
            for j, cell_child in enumerate(cell_children):
                if cell_child.tag != f'{{{W_NS}}}p':
                    continue
                found = caption.read(caption.FIGURE, cell_child)
                if not found:
                    continue
                result = self._process_caption(
                    found, body_index, cell_child, cell_children, j,
                    output_dir, seq, matched_rids, body_index
                )
                if result:
                    if result[0] == 'figure':
                        results.append(result)
                        seq += 1
                    elif result[0] == 'chart':
                        results.append(result)

        return results

    def _process_caption(
        self,
        found: tuple[str, str],
        body_index: int,
        caption_elem: ET.Element,
        siblings: list[ET.Element],
        sibling_index: int,
        output_dir: Optional[Path],
        seq: int,
        matched_rids: set[tuple[int, str]],
        image_block: int,
    ) -> Optional[tuple[str, object]]:
        """Process a figure caption match. Check offset -1 for image/chart.

        image_block 은 offset -1 요소를 담은 최상위 블록 번호다 — 가진 그림을 (image_block, rId) 로 적는다.

        Returns:
            ('figure', FigureInfo) or ('chart', dict) or None
        """
        fig_number, caption_text = found

        # Check offset -1 for drawing
        if sibling_index <= 0:
            return None

        prev_elem = siblings[sibling_index - 1]
        drawing_info = _find_drawing_in_element(prev_elem)

        if not drawing_info:
            return None

        rid, is_chart = drawing_info

        if is_chart:
            target, _ = self._rels.get(rid, ('', ''))
            chart_ref = next((ref for ref, native_rid, _ in self._native_chart_refs(prev_elem)
                              if native_rid == rid), None)
            if chart_ref is None:
                return None
            return ('chart', {
                '_chart_ref': chart_ref,
                'rId': rid,
                'chart_target': target,
                'paragraph_index': body_index,
                'caption': f"Figure {fig_number}: {caption_text}".strip(),
                'figure_number': fig_number,
            })

        # It's an image
        target, rtype = self._rels.get(rid, ('', ''))
        if not target:
            return None

        matched_rids.add((image_block, rid))
        file_path = None

        if output_dir:
            media_path = docx_text.docx_reader.resolve_relationship_part(self._zf, target)
            if media_path is not None:
                file_path = self._save_image(media_path, output_dir, seq)

        fig_id = f"FIG-{self._meeting_num}-{seq + 1:03d}"
        full_caption = f"Figure {fig_number}: {caption_text}".strip()

        figure = FigureInfo(
            figure_id=fig_id,
            meeting_id=self.meeting_id,
            paragraph_index=body_index,
            caption=full_caption if caption_text else f"Figure {fig_number}",
            file_path=repo_relative(file_path) if file_path else None,
            figure_number=f"Figure {fig_number}",
        )
        part = self._part_name(rid)
        if part is not None:
            self._caption_figures.setdefault((image_block, part), []).append(figure)
        return ('figure', figure)

    # ------------------------------------------------------------------
    # Structural (uncaptioned figure units)
    # ------------------------------------------------------------------

    def _extract_structural(
        self,
        output_dir: Optional[Path],
        caption_keys: set[tuple[int, str]],
        start_seq: int,
    ) -> list[FigureInfo]:
        """캡션 경로가 갖지 않은 그림 단위(`docx_figures.report_units`)를 문서 차례로.

        표지 구간 · 범위 밖 부록 블록(`self._outside`) · DrawingML 차트 단위 · 캡션 경로가 가진 그림을
        담은 단위는 뺀다.
        단위의 부품마다 FigureInfo 하나를 두고, 부품 없이 도형으로만 그린 단위는 단위 XML 을 파일로 둔다.
        둘 다 없는 단위(외부 연결 그림 등)는 파일 없는 항목 하나다.
        """
        figures: list[FigureInfo] = []
        seq = start_seq
        caption_parts = {(block, part) for block, part in
                         ((block, self._part_name(rid)) for block, rid in caption_keys) if part}

        doc = docx_text.open_document(self.docx_path)
        cover_end = docx_figures.cover_end(doc)
        blobs = {str(p.partname): p for p in doc.part.package.iter_parts()}

        for u in docx_figures.report_units(doc):
            if u.block < cover_end or u.block in self._outside or u.chart:
                continue
            self._save_caption_parts(u, blobs, output_dir)
            if any((u.block, rid) in caption_keys for rid in u.rids):
                continue
            # 제 그림 관계 id 가 없는 단위(chartex · `mc:Fallback` 대체 그림만 든 묶음)는 캡션 경로가 가진
            # 부품으로 겹침을 본다 — 캡션 경로는 `mc:Fallback` 의 그림도 offset -1 그림으로 가진다
            if not u.rids and any((u.block, name) in caption_parts for name in u.parts):
                continue

            files = [(blobs[name].blob, Path(name).suffix or '.png') for name in u.parts]
            if not files and u.drawing:
                files = [(u.drawing, '.xml')]
            for data, ext in files or [(None, None)]:
                file_path = None
                if output_dir and data is not None:
                    file_path = self._save_bytes(data, ext, output_dir, seq)

                fig_id = f"FIG-{self._meeting_num}-{seq + 1:03d}"
                figures.append(FigureInfo(
                    figure_id=fig_id,
                    meeting_id=self.meeting_id,
                    paragraph_index=u.block,
                    file_path=repo_relative(file_path) if file_path else None,
                ))
                seq += 1

        return figures

    # ------------------------------------------------------------------
    # Image saving
    # ------------------------------------------------------------------

    def _save_image(
        self, media_path: str, output_dir: Path, seq: int
    ) -> Optional[Path]:
        """Extract and save an image from the DOCX ZIP."""
        try:
            data = self._zf.read(media_path)
        except KeyError:
            return None

        return self._save_bytes(data, Path(media_path).suffix or '.png', output_dir, seq)

    def _save_caption_parts(self, unit, blobs, output_dir) -> None:
        """같은 그림 단위의 추가 파일을 캡션 항목에 연결한다."""
        for part in dict.fromkeys(unit.parts):
            for figure in self._caption_figures.get((unit.block, part), ()):
                paths = docx_figures.save_report_parts(
                    unit, blobs, output_dir, figure.figure_id,
                    primary_part=part, write_bytes=save_bytes_atomic,
                )
                for path in paths:
                    relative = repo_relative(path)
                    if relative not in figure.more_file_paths:
                        figure.more_file_paths.append(relative)

    def _save_bytes(
        self, data: bytes, ext: str, output_dir: Path, seq: int
    ) -> Path:
        """Save figure file bytes as FIG-{num}-{seq:03d}{ext}."""
        filename = f"FIG-{self._meeting_num}-{seq + 1:03d}{ext}"
        out_path = output_dir / filename
        # 그림 파일을 저장할 때 폴더를 생성해, 추출한 그림이 없으면 빈 폴더를 남기지 않는다.
        output_dir.mkdir(parents=True, exist_ok=True)
        save_bytes_atomic(out_path, data)
        return out_path


# ------------------------------------------------------------------
# Helper functions
# ------------------------------------------------------------------


def _find_drawing_in_element(
    elem: ET.Element,
) -> Optional[tuple[str, bool]]:
    """Find a drawing reference in an element.

    Checks DrawingML (<w:drawing>) and VML (<v:imagedata>) formats.

    Returns:
        (rId, is_chart) or None
        - is_chart=True if the drawing is a chart (no blip, has <c:chart>)
        - is_chart=False if it's an image (has <a:blip>)

    > 첫 참조는 기존 file_path와 그림 ID를 정하는 데 쓴다. 같은 그림 단위의 나머지 부품은
    > _save_caption_parts가 more_file_paths에 연결한다. 캡션 없는 단위는 기존대로 부품마다 항목을 둔다.
    """
    # DrawingML path
    for drawing in elem.iter(f'{{{W_NS}}}drawing'):
        # Check for blip (image)
        for blip in drawing.iter(f'{{{A_NS}}}blip'):
            rid = blip.attrib.get(f'{{{R_NS}}}embed', '')
            if rid:
                return (rid, False)

        # Check for chart (no blip case)
        for chart_ref in drawing.iter(f'{{{C_NS}}}chart'):
            rid = chart_ref.attrib.get(f'{{{R_NS}}}id', '')
            if rid:
                return (rid, True)

        # chartex 차트(`cx:chart`)는 차트 후보가 아니라 그림으로 가진다 — 구조 경로도 그림 단위로 둔다
        for node in drawing.iter():
            if _is_chartex_ref(node):
                rid = node.attrib.get(f'{{{R_NS}}}id', '')
                if rid:
                    return (rid, False)

    # VML path (older format)
    for imagedata in elem.iter(f'{{{V_NS}}}imagedata'):
        rid = imagedata.attrib.get(f'{{{R_NS}}}id', '')
        if rid:
            return (rid, False)

    return None


def _is_chartex_ref(node: ET.Element) -> bool:
    """chartex 차트 참조(`cx:chart`)인가. 이름공간 판이 여럿이라 이름공간 이름으로 본다."""
    tag = node.tag if isinstance(node.tag, str) else ''
    return tag.endswith('}chart') and 'chartex' in tag


def extract_figures_from_docx(
    docx_path: Path,
    meeting_id: str,
    output_dir: Optional[Path] = None,
) -> tuple[list[FigureInfo], list[dict]]:
    """Extract figures from a DOCX file.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Meeting ID (e.g., "RAN2#123")
        output_dir: Directory to save extracted images

    Returns:
        (figures, chart_candidates)
    """
    extractor = FigureExtractor(docx_path, meeting_id)
    return extractor.extract_figures(output_dir)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python figure_extractor.py <docx_path> [output_dir]")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    # 회의는 파이프라인(report_parser)과 같은 규칙으로 읽는다 — 파일 이름의 마지막 `-` 뒤 토막을 떼면
    # `Final_Report_RAN2-100-e` 가 `RAN2#e` 가 되고, 정본 회의 ID 와 다른 ID · 파일 이름이 나온다
    from report_parser import ReportParser
    meeting_id = ReportParser._extract_meeting_id(docx_path)

    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    figures, charts = extract_figures_from_docx(docx_path, meeting_id, output_dir)

    print(f"Extracted from {docx_path.name}:")
    print(f"  Figures: {len(figures)} (caption + structural)")
    print(f"  Chart candidates: {len(charts)}")

    for f in figures:
        print(f"  {f.figure_id}: {f.caption or '(structural)'}")
        if f.file_path:
            print(f"    -> {f.file_path}")

    for c in charts:
        print(f"  CHART: {c['caption']} -> {c['chart_target']}")
