#!/usr/bin/env python3
"""
Figure Extractor: RAN5 회의 보고서 본문 그림 추출 (캡션 경로 + 캡션 없는 그림 단위 경로)

Spec Step 4 §4.3: Figure (figureId, caption, filePath, figureNumber): RAN1 Figure 모형과 같은 칸이다.

1. 캡션 경로 (RAN1 과 같은 규칙):
   - "Figure X:" 정의 문단(참조 아님, `caption.FIGURE`)을 찾고 바로 앞 요소(offset -1)의 그림을 가진다
   - 본문 최상위 문단 · 표 칸 안 문단 캡션을 모두 본다
   - 가진 그림은 (그림이 놓인 최상위 블록 번호, 관계 id) 로 적어 두 번째 경로의 겹침을 가린다

2. 캡션 없는 그림 단위 경로 (공용 규칙 `docx_figures.report_units`):
   - 본문의 그림 단위 전부: DrawingML 그림 · VML 그림 · 수식이 아닌 OLE 개체(Word.Picture · Visio 등) ·
     도형 묶음 · 그리기 캔버스 · SmartArt · 차트. 표 칸 · 글상자 안 단위도 들고 크기 하한이 없다.
     수식 그림 · 수식 OLE · 낱 도형 · 글상자는 그 모듈이 그림으로 치지 않는다
   - 표지 구간(`docx_figures.cover_end` 앞)과 부록 시작 블록(`annex.block_annex_start`)부터 뒤는 뺀다.
     부록은 표 · 결정 추출과 같은 판정으로 자른다
   - 캡션 경로가 이미 가진 그림을 하나라도 담은 단위는 뺀다
   - 단위가 둔 부품마다 FigureInfo 하나(파일 하나, paragraph_index 는 모두 단위의 최상위 블록 번호).
     부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 파일로 둔다. 캡션 · 그림 번호는 비운다
   - 본문 블록만 본다(머리말 · 꼬리말 제외)

> 주의: RAN5 보고서 표지의 3GPP 로고는 DrawingML 그림 · VML 그림 · OLE `Word.Picture` 개체가 회의마다 섞여
> 실려 있다. 최상위 문단의 DrawingML `a:blip` 만 보는 규칙은 VML · OLE 로 실린 그림을 놓치고, 모든 그림 단위를
> 보는 규칙은 로고를 그림으로 남긴다. 로고는 크기 · 그림 해시가 아니라 표지 경계(`cover_end`)로 뺀다.
> 해시로 가리면 회의마다 같은 그림을 다시 실은 본문 그림까지 지운다.

> 주의: RAN5 보고서의 표지 뒤 그림 단위는 부록 `Annex I: List of future meetings` 의 회의 일정 그림에 모여 있다.
> 부록은 표 · 결정 추출과 같은 판정(`annex.block_annex_start`)으로 자르므로 이 그림들은 남지 않는다. 그림을
> 부록까지 넓히려면 표 · 결정의 범위도 함께 정해야 하므로 이 모듈 혼자 판정을 바꾸지 않는다.

> 주의: RAN5 에는 차트 추출기가 없다. RAN1 · RAN4 는 그림 없이 DrawingML 차트를 그린 단위(`ReportUnit.chart`)를
> 차트 경로로 넘기지만, 여기서 그 단위를 빼면 받을 경로가 없어 본문에서 사라진다. 그래서 차트 단위도 그림으로
> 남기고 그 부품(차트 XML)을 그림 파일로 둔다. 캡션이 붙은 차트도 같은 까닭으로 캡션 경로가 그림으로 가진다.
> 차트 단위는 그림 관계 id 가 없으므로 캡션 경로와의 겹침은 (블록 번호, 차트 부품 이름) 으로 가린다.

> 주의: 캡션 경로의 중복 판정 키가 관계 id 만이면, 같은 그림 부품을 다른 블록에서 다시 쓴 캡션 없는 그림이 빠진다.
> 캡션 그림은 첫 파일과 추가 부품을 같은 항목에 연결하며, 캡션 없는 단위는 기존대로 부품마다 항목을 둔다.

Output: List of FigureInfo with extracted figure files (FIG-{num}-{seq:03d}{ext}).
"""

import sys
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from models import FigureInfo, repo_relative
from annex import block_annex_start

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import caption  # noqa: E402
import docx_figures  # noqa: E402
import docx_text  # noqa: E402
from meeting_slot import save_bytes_atomic  # noqa: E402


# Namespaces
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
C_NS = 'http://schemas.openxmlformats.org/drawingml/2006/chart'
V_NS = 'urn:schemas-microsoft-com:vml'


class FigureExtractor:
    """RAN5 Final Report 에서 그림을 뽑는다.

    캡션 경로는 ZIP/XML 수준(`xml.etree`)에서, 캡션 없는 그림 단위 경로는 python-docx 문서
    (`docx_figures.report_units`)에서 읽는다. 두 경로의 블록 번호는 모두 `docx_text.iter_blocks` 차례라 같은 좌표다.
    """

    def __init__(self, docx_path: Path, meeting_id: str):
        self.docx_path = docx_path
        self.meeting_id = meeting_id
        self._meeting_num = meeting_id.replace("RAN5#", "")

        # Loaded from ZIP
        self._rels: dict[str, tuple[str, str]] = {}  # rId → (target, type)
        self._body_children: list[ET.Element] = []
        self._zf: Optional[zipfile.ZipFile] = None
        self._caption_figures: dict[tuple[int, str], list[FigureInfo]] = {}

    def extract_figures(self, output_dir: Optional[Path] = None) -> list[FigureInfo]:
        """문서의 그림을 캡션 경로 · 캡션 없는 그림 단위 경로 차례로 모은다.

        Args:
            output_dir: 그림 파일을 둘 자리(`figures/RAN5/RAN5_{num}`). None 이면 파일을 쓰지 않는다.
        """
        self._caption_figures = {}
        self._zf = zipfile.ZipFile(self.docx_path, 'r')
        try:
            self._load_relationships()
            self._load_body()
            caption_figures, rid_keys, part_keys = self._extract_caption_based(output_dir)
            unit_figures = self._extract_units(output_dir, rid_keys, part_keys, len(caption_figures))
            return caption_figures + unit_figures
        finally:
            self._zf.close()
            self._zf = None

    def _load_relationships(self) -> None:
        """word/_rels/document.xml.rels 의 rId → (Target, Type)."""
        try:
            rels_xml = docx_text.zip_part(self._zf, 'word/_rels/document.xml.rels')
        except KeyError:
            return
        for rel in ET.fromstring(rels_xml):
            if rel.attrib.get('TargetMode') == 'External':
                continue
            self._rels[rel.attrib.get('Id', '')] = (rel.attrib.get('Target', ''), rel.attrib.get('Type', ''))

    def _load_body(self) -> None:
        """본문 최상위 블록을 부록 시작 블록 앞까지만 둔다: Annex 는 Phase-2 범위 밖이다."""
        root = ET.fromstring(docx_text.zip_part(self._zf, 'word/document.xml'))
        body = root.find(f'{{{W_NS}}}body')
        if body is not None:
            blocks = list(docx_text.iter_blocks(body))
            self._body_children = blocks[:block_annex_start(self.docx_path, blocks)]

    def _part_name(self, rid: str) -> Optional[str]:
        """관계 id 가 가리키는 패키지 부품 이름(`/word/media/image1.png` 꼴). 외부 연결이거나 없으면 None."""
        target, _ = self._rels.get(rid, ('', ''))
        part = docx_text.docx_reader.resolve_relationship_part(self._zf, target)
        return '/' + part if part is not None else None

    # ------------------------------------------------------------------
    # 캡션 경로
    # ------------------------------------------------------------------

    def _extract_caption_based(
        self, output_dir: Optional[Path]
    ) -> tuple[list[FigureInfo], set[tuple[int, str]], set[tuple[int, str]]]:
        """그림 캡션을 찾아 offset -1 의 그림을 가진다.

        Returns:
            (figures, rid_keys, part_keys)
            - rid_keys: 가진 그림의 (그림이 놓인 최상위 블록 번호, 관계 id). 본문 캡션이면 바로 앞 블록,
              표 칸 캡션이면 그 표 블록이다
            - part_keys: 가진 그림의 (그 블록 번호, 부품 이름): 그림 관계 id 가 없는 차트 단위와의 겹침에 쓴다
        """
        figures: list[FigureInfo] = []
        rid_keys: set[tuple[int, str]] = set()
        part_keys: set[tuple[int, str]] = set()

        for i, child in enumerate(self._body_children):
            if child.tag == f'{{{W_NS}}}p':
                found = caption.read(caption.FIGURE, child)
                if found and i > 0:
                    fig = self._process_caption(found, i, self._body_children[i - 1], i - 1,
                                                output_dir, len(figures), rid_keys, part_keys)
                    if fig:
                        figures.append(fig)
            elif child.tag == f'{{{W_NS}}}tbl':
                for tc in child.iter(f'{{{W_NS}}}tc'):
                    cell = list(docx_text.iter_blocks(tc))
                    for j, cell_child in enumerate(cell):
                        if cell_child.tag != f'{{{W_NS}}}p' or j == 0:
                            continue
                        found = caption.read(caption.FIGURE, cell_child)
                        if not found:
                            continue
                        fig = self._process_caption(found, i, cell[j - 1], i,
                                                    output_dir, len(figures), rid_keys, part_keys)
                        if fig:
                            figures.append(fig)

        return figures, rid_keys, part_keys

    def _process_caption(
        self,
        found: tuple[str, str],
        body_index: int,
        prev_elem: ET.Element,
        image_block: int,
        output_dir: Optional[Path],
        seq: int,
        rid_keys: set[tuple[int, str]],
        part_keys: set[tuple[int, str]],
    ) -> Optional[FigureInfo]:
        """캡션 하나와 그 offset -1 요소(`prev_elem`)의 그림으로 FigureInfo 를 만든다. 그림이 없으면 None.

        image_block 은 offset -1 요소를 담은 최상위 블록 번호다. 차트도 그림으로 가진다(모듈 주의 참조).
        """
        drawing = _find_drawing_in_element(prev_elem)
        if not drawing:
            return None
        rid, _is_chart = drawing
        part = self._part_name(rid)
        if part is None:
            return None

        rid_keys.add((image_block, rid))
        part_keys.add((image_block, part))
        file_path = None
        if output_dir:
            try:
                data = self._zf.read(part.lstrip('/'))
            except KeyError:
                data = None
            if data is not None:
                file_path = self._save_bytes(data, Path(part).suffix or '.png', output_dir, seq)

        fig_number, caption_text = found
        figure = FigureInfo(
            figure_id=f"FIG-{self._meeting_num}-{seq + 1:03d}",
            meeting_id=self.meeting_id,
            paragraph_index=body_index,
            caption=f"Figure {fig_number}: {caption_text}".strip() if caption_text else f"Figure {fig_number}",
            file_path=repo_relative(file_path) if file_path else None,
            figure_number=f"Figure {fig_number}",
        )
        self._caption_figures.setdefault((image_block, part), []).append(figure)
        return figure

    # ------------------------------------------------------------------
    # 캡션 없는 그림 단위 경로
    # ------------------------------------------------------------------

    def _extract_units(
        self,
        output_dir: Optional[Path],
        rid_keys: set[tuple[int, str]],
        part_keys: set[tuple[int, str]],
        start_seq: int,
    ) -> list[FigureInfo]:
        """캡션 경로가 갖지 않은 그림 단위(`docx_figures.report_units`)를 문서 차례로.

        표지 구간 · 부록 시작 블록부터 뒤(`self._body_children` 밖) · 캡션 경로가 가진 그림을 담은 단위는 뺀다.
        차트 단위는 빼지 않는다(모듈 주의 참조). 단위의 부품마다 FigureInfo 하나를 두고, 부품 없이 도형으로만
        그린 단위는 단위 XML 을 파일로 둔다. 둘 다 없는 단위(외부 연결 그림 등)는 파일 없는 항목 하나다.
        """
        figures: list[FigureInfo] = []
        seq = start_seq

        doc = docx_text.open_document(self.docx_path)
        cover_end = docx_figures.cover_end(doc)
        blobs = {str(p.partname): p for p in doc.part.package.iter_parts()}

        for u in docx_figures.report_units(doc):
            if u.block < cover_end or u.block >= len(self._body_children):
                continue
            self._save_caption_parts(u, blobs, output_dir)
            if any((u.block, rid) in rid_keys for rid in u.rids):
                continue
            # 제 그림 관계 id 가 없는 단위(차트 · chartex · `mc:Fallback` 대체 그림만 든 묶음)는 캡션 경로가 가진
            # 부품으로 겹침을 본다 — 캡션 경로는 `mc:Fallback` 의 그림도 offset -1 그림으로 가진다
            if not u.rids and any((u.block, name) in part_keys for name in u.parts):
                continue

            files = [(blobs[name].blob, Path(name).suffix or '.png') for name in u.parts]
            if not files and u.drawing:
                files = [(u.drawing, '.xml')]
            for data, ext in files or [(None, None)]:
                file_path = None
                if output_dir and data is not None:
                    file_path = self._save_bytes(data, ext, output_dir, seq)
                figures.append(FigureInfo(
                    figure_id=f"FIG-{self._meeting_num}-{seq + 1:03d}",
                    meeting_id=self.meeting_id,
                    paragraph_index=u.block,
                    file_path=repo_relative(file_path) if file_path else None,
                ))
                seq += 1

        return figures

    # ------------------------------------------------------------------
    # 파일 저장
    # ------------------------------------------------------------------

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

    def _save_bytes(self, data: bytes, ext: str, output_dir: Path, seq: int) -> Path:
        """그림 파일을 FIG-{num}-{seq:03d}{ext} 로 둔다.

        자리는 쓸 때 만든다: 먼저 만들면 그림이 없는 회의마다 빈 폴더가 남고, 그 빈 폴더는
        「그림이 없었다」와 「시작하자마자 죽었다」를 가르지 못한다.
        """
        out_path = output_dir / f"FIG-{self._meeting_num}-{seq + 1:03d}{ext}"
        output_dir.mkdir(parents=True, exist_ok=True)
        save_bytes_atomic(out_path, data)
        return out_path


# ------------------------------------------------------------------
# Helper functions
# ------------------------------------------------------------------


def _find_drawing_in_element(elem: ET.Element) -> Optional[tuple[str, bool]]:
    """요소 안의 첫 그림 참조: DrawingML 그림(`a:blip`) · DrawingML 차트(`c:chart`) · VML 그림(`v:imagedata`).

    Returns:
        (rId, is_chart) or None

    > 주의: 찾은 첫 그림 하나만 돌려준다. 묶음 · 그리기 캔버스처럼 한 그림 단위에 그림 파일이 여럿 든 경우 캡션
    > 경로는 첫 파일을 file_path로 유지하고, 같은 단위의 나머지 부품은 more_file_paths로 저장한다.
    """
    for drawing in elem.iter(f'{{{W_NS}}}drawing'):
        for blip in drawing.iter(f'{{{A_NS}}}blip'):
            rid = blip.attrib.get(f'{{{R_NS}}}embed', '')
            if rid:
                return (rid, False)
        for chart_ref in drawing.iter(f'{{{C_NS}}}chart'):
            rid = chart_ref.attrib.get(f'{{{R_NS}}}id', '')
            if rid:
                return (rid, True)
        # chartex 차트(`cx:chart`)도 그림으로 가진다 — 캡션 없는 단위 경로도 그림 단위로 둔다
        for node in drawing.iter():
            if _is_chartex_ref(node):
                rid = node.attrib.get(f'{{{R_NS}}}id', '')
                if rid:
                    return (rid, False)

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
) -> list[FigureInfo]:
    """DOCX 하나의 그림을 뽑는다.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Meeting ID (e.g., "RAN5#103")
        output_dir: 그림 파일을 둘 자리
    """
    return FigureExtractor(docx_path, meeting_id).extract_figures(output_dir)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python figure_extractor.py <docx_path> [output_dir]")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    # 회의는 파이프라인(report_parser)과 같은 규칙으로 읽는다
    from report_parser import ReportParser
    meeting_id = ReportParser._extract_meeting_id(docx_path)
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    figures = extract_figures_from_docx(docx_path, meeting_id, output_dir)
    print(f"Extracted from {docx_path.name}: {len(figures)} figures")
    for f in figures:
        print(f"  {f.figure_id}: {f.caption or '(no caption)'}")
        if f.file_path:
            print(f"    -> {f.file_path}")
