#!/usr/bin/env python3
"""
Chart Extractor — Extract embedded charts from DOCX Final Reports

Identifies chart objects in DOCX drawings where <a:blip> is absent
but <c:chart r:id="rIdN"> is present.

Chart type is auto-detected from the chart XML:
  <c:scatterChart>, <c:lineChart>, <c:barChart>, etc.

Works with chart_candidates from FigureExtractor, or can scan
independently.

Spec: Section 4.9, 5.3
"""

import sys
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from models import ChartInfo, repo_relative
from annex import block_annex_start

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import docx_text  # noqa: E402


# Namespaces
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
C_NS = 'http://schemas.openxmlformats.org/drawingml/2006/chart'

REL_CHART_TYPE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart'

# Known chart type elements in chart XML
CHART_TYPE_TAGS = [
    'scatterChart', 'lineChart', 'barChart', 'bar3DChart',
    'pieChart', 'pie3DChart', 'areaChart', 'area3DChart',
    'radarChart', 'surfaceChart', 'surface3DChart',
    'doughnutChart', 'bubbleChart', 'stockChart',
]


class ChartExtractor:
    """Extract chart metadata and XML from DOCX."""

    def __init__(self, docx_path: Path, meeting_id: str):
        self.docx_path = docx_path
        self.meeting_id = meeting_id
        self._meeting_num = meeting_id.replace("RAN4#", "")

    def extract_charts(
        self,
        chart_candidates: list[dict],
        output_dir: Optional[Path] = None,
    ) -> list[ChartInfo]:
        """Extract charts from pre-identified candidates.

        Args:
            chart_candidates: From FigureExtractor
                [{rId, chart_target, paragraph_index, caption, figure_number}]
            output_dir: Directory to save chart XML files

        Returns:
            List of ChartInfo
        """
        if not chart_candidates:
            return []

        charts: list[ChartInfo] = []

        with zipfile.ZipFile(self.docx_path, 'r') as zf:
            for candidate in chart_candidates:
                # 번호는 차트로 확인된 것만 센다 — 단독 탐색(extract_charts_standalone)과 같은 번호를 낸다
                chart_info = self._process_candidate(
                    zf, candidate, len(charts), output_dir
                )
                if chart_info:
                    charts.append(chart_info)

        return charts

    def extract_charts_standalone(
        self, output_dir: Optional[Path] = None
    ) -> list[ChartInfo]:
        """Scan document independently for charts (no FigureExtractor needed).

        Finds all <c:chart> references in the document body. Annex 는 Phase-2 범위 밖이라 부록 시작 블록 앞까지만 본다.
        """
        charts: list[ChartInfo] = []

        with zipfile.ZipFile(self.docx_path, 'r') as zf:
            # Load relationships
            rels = _load_relationships(zf)

            # Load body
            xml_content = docx_text.zip_part(zf, 'word/document.xml')
            root = ET.fromstring(xml_content)
            body = root.find(f'{{{W_NS}}}body')
            if body is None:
                return []

            body_children = list(docx_text.iter_blocks(body))
            body_children = body_children[:block_annex_start(self.docx_path, body_children)]
            seq = 0
            for i, child in enumerate(body_children):
                if child.tag != f'{{{W_NS}}}p':
                    continue

                for drawing in child.iter(f'{{{W_NS}}}drawing'):
                    # Chart: no blip, has chart ref
                    blips = list(drawing.iter(f'{{{A_NS}}}blip'))
                    if blips:
                        continue

                    for chart_ref in drawing.iter(f'{{{C_NS}}}chart'):
                        rid = chart_ref.attrib.get(f'{{{R_NS}}}id', '')
                        if not rid:
                            continue

                        target, rtype = rels.get(rid, ('', ''))
                        if not target:
                            continue

                        candidate = {
                            'rId': rid,
                            'chart_target': target,
                            'paragraph_index': i,
                            'caption': None,
                            'figure_number': None,
                        }
                        info = self._process_candidate(
                            zf, candidate, seq, output_dir
                        )
                        if info:
                            charts.append(info)
                            seq += 1

        return charts

    def _process_candidate(
        self,
        zf: zipfile.ZipFile,
        candidate: dict,
        seq: int,
        output_dir: Optional[Path],
    ) -> Optional[ChartInfo]:
        """Process a single chart candidate."""
        target = candidate['chart_target']
        chart_path = docx_text.docx_reader.resolve_relationship_part(zf, target)
        if chart_path is None:
            return None

        # Read chart XML
        try:
            chart_xml = docx_text.zip_part(zf, chart_path)
        except KeyError:
            return None

        # Detect chart type
        chart_type = _detect_chart_type(chart_xml)
        if not chart_type:
            return None

        # Save chart XML
        saved_path = None
        if output_dir:
            filename = f"CHT-{self._meeting_num}-{seq + 1:03d}.xml"
            out_path = output_dir / filename
            # 자리는 쓸 때 만든다 — 차트로 확인된 것이 없으면 빈 폴더를 남기지 않는다
            output_dir.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(chart_xml)
            saved_path = repo_relative(out_path)

        chart_id = f"CHT-{self._meeting_num}-{seq + 1:03d}"
        caption = candidate.get('caption') or f"Chart {seq + 1}"
        fig_num = candidate.get('figure_number')

        return ChartInfo(
            chart_id=chart_id,
            meeting_id=self.meeting_id,
            caption=caption,
            file_path=saved_path or chart_path,
            paragraph_index=candidate['paragraph_index'],
            chart_number=fig_num,
        )


def _load_relationships(zf: zipfile.ZipFile) -> dict[str, tuple[str, str]]:
    """Parse document.xml.rels."""
    rels = {}
    try:
        rels_xml = docx_text.zip_part(zf, 'word/_rels/document.xml.rels')
    except KeyError:
        return rels
    root = ET.fromstring(rels_xml)
    for rel in root:
        if rel.attrib.get('TargetMode') == 'External':
            continue
        rid = rel.attrib.get('Id', '')
        target = rel.attrib.get('Target', '')
        rtype = rel.attrib.get('Type', '')
        rels[rid] = (target, rtype)
    return rels


def _detect_chart_type(chart_xml: bytes) -> Optional[str]:
    """Detect chart type from chart XML content.

    Looks for known chart type elements like <c:scatterChart>,
    <c:lineChart>, etc.
    """
    try:
        root = ET.fromstring(chart_xml)
    except ET.ParseError:
        return None

    for tag in CHART_TYPE_TAGS:
        if root.find(f'.//{{{C_NS}}}{tag}') is not None:
            return tag

    return None


def extract_charts_from_docx(
    docx_path: Path,
    meeting_id: str,
    chart_candidates: list[dict],
    output_dir: Optional[Path] = None,
) -> list[ChartInfo]:
    """Extract charts from a DOCX file.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Meeting ID
        chart_candidates: From FigureExtractor
        output_dir: Directory to save chart XML

    Returns:
        List of ChartInfo
    """
    extractor = ChartExtractor(docx_path, meeting_id)
    return extractor.extract_charts(chart_candidates, output_dir)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python chart_extractor.py <docx_path> [output_dir]")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    # 회의는 파이프라인(report_parser)과 같은 규칙으로 읽는다 — 파일 이름의 마지막 `-` 뒤 토막을 떼면
    # `Final_Report_RAN4-100-e` 가 `RAN4#e` 가 되고, 정본 회의 ID 와 다른 ID · 파일 이름이 나온다
    from report_parser import ReportParser
    meeting_id = ReportParser._extract_meeting_id(docx_path)

    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    extractor = ChartExtractor(docx_path, meeting_id)
    charts = extractor.extract_charts_standalone(output_dir)

    print(f"Extracted from {docx_path.name}:")
    print(f"  Charts: {len(charts)}")
    # RAN4 ChartInfo 는 chartId · caption · filePath · chartNumber 만 든다(Spec Step 4
    # §4.3). 차트 종류는 추출 중에 걸러 내는 데만 쓰고 모델에 싣지 않는다.
    for c in charts:
        print(f"  {c.chart_id}: {c.caption} -> {c.file_path}")
