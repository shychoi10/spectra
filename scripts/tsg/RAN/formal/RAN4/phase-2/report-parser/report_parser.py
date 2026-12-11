#!/usr/bin/env python3
"""
Report Parser for RAN4 Final Reports

Spec §4.7: RAN4 Heading 스타일 매핑
- Heading 2~7: Agenda Level 1~6 (표준)
- toc 1~7, TOC 1~3(대문자): Heading N과 동일 레벨로 매핑 (RAN4 고유). 목차 안 줄은 목차 항목으로만 읽고,
  목차 밖 본문에서 제목으로 쓰인 줄은 Heading N 처럼 절을 연다(`_toc_body_level`).
- R4_Topic, FP, TH: 본문 텍스트로 처리 (Agenda 아님)

RAN3 대비 차이:
- Summary (Moderator) 추출 없음 — Moderator 0건
- bis 대소문자 보존 (RAN3은 소문자 정규화)
"""

import json
import os
import shutil
import tempfile
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional


from models import ParsedReport, Section, repo_relative
from toc_parser import parse_toc_from_docx
from agenda_matcher import AgendaMatcher, SectionBuilder, inherit_unnumbered
from decision_extractor import DecisionExtractor
from table_extractor import extract_tables_from_docx
from figure_extractor import extract_figures_from_docx
from chart_extractor import extract_charts_from_docx
from equation_converter import EquationConverter
from annex import W_NS, element_style_name, style_names

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402
import meeting_slot  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[7] / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402


_P1_EXTRACT = None

# 목차 스타일 이름(소문자). 대문자 `TOC N` 도 소문자로 같은 꼴이다.
_TOC_STYLE_RE = re.compile(r'^toc (\d+)$')
# 목차 줄 끝의 쪽 번호. 탭이나 점 채움 뒤에 숫자가 온다.
_PAGE_TAIL_RE = re.compile(r'(?:\t|\.{2,}|\u2026)\s*\d+\s*$')
_FLD_CHAR = f'{{{W_NS}}}fldChar'
_INSTR = f'{{{W_NS}}}instrText'
_FLD_SIMPLE = f'{{{W_NS}}}fldSimple'
_FLD_TYPE = f'{{{W_NS}}}fldCharType'
_FLD_INSTR = f'{{{W_NS}}}instr'
_SDT = f'{{{W_NS}}}sdt'
_GALLERY = f'{{{W_NS}}}sdtPr/{{{W_NS}}}docPartObj/{{{W_NS}}}docPartGallery'
_VAL = f'{{{W_NS}}}val'


def _in_toc_block(el) -> bool:
    """문단이 목차 문서 블록(`w:sdt` 의 docPartGallery 가 `Table of Contents`) 안에 드는가."""
    parent = el.getparent()
    while parent is not None:
        if parent.tag == _SDT:
            gallery = parent.find(_GALLERY)
            if gallery is not None and 'contents' in (gallery.get(_VAL) or '').lower():
                return True
        parent = parent.getparent()
    return False


def _toc_field_flags(elements: list) -> list[bool]:
    """본문 문단(`w:p`)마다 `TOC` 필드 안에 드는가. 필드는 여러 문단에 걸치므로 문서 차례로 열고 닫는다."""
    flags = []
    stack: list[str] = []  # 열린 필드마다 지금까지 읽은 필드 코드
    for el in elements:
        inside = any(code.lstrip().upper().startswith('TOC') for code in stack)
        for node in el.iter(_FLD_CHAR, _INSTR, _FLD_SIMPLE):
            if node.tag == _FLD_CHAR:
                kind = node.get(_FLD_TYPE)
                if kind == 'begin':
                    stack.append('')
                elif kind == 'end' and stack:
                    stack.pop()
            elif node.tag == _INSTR:
                if stack:
                    stack[-1] += node.text or ''
                    if stack[-1].lstrip().upper().startswith('TOC'):
                        inside = True
            elif (node.get(_FLD_INSTR) or '').lstrip().upper().startswith('TOC'):
                inside = True
        flags.append(inside)
    return flags


def _toc_body_level(text: str, style: str, in_toc: bool) -> int | None:
    """목차 스타일 문단이 본문 제목으로 쓰였으면 그 수준(Heading N 과 같은 N). 아니면 None.

    Spec §4.7 은 toc N 을 Heading N 과 같은 수준으로 매핑한다. 목차 안 줄(`TOC` 필드 · 목차 블록 안이거나 끝에
    쪽 번호가 붙은 줄)은 목차 항목일 뿐이라 절을 열지 않는다. 목차 밖 줄은 글 머리에 의제 번호가 스스로 적힌
    때만 제목이다. 실제 RAN4 보고서의 목차 밖 toc 줄은 목차 바로 뒤 빈 줄, 필드 밖에 남은 목차 끝 줄, 본문 목록
    줄(`a 9 : …` 꼴)뿐이고 의제 번호가 없다. 이들을 제목으로 받으면 뒤따르는 결정의 의제가 바뀐다.
    """
    m = _TOC_STYLE_RE.match(style)
    if not m or in_toc:
        return None
    level = int(m.group(1))
    body = text.strip()
    if not (1 <= level <= 7) or not body or _PAGE_TAIL_RE.search(text):
        return None
    return level if agenda_number.own(body) else None


def _phase1_meeting_id(filename: str) -> str | None:
    """phase-1 이 이 파일명에서 읽어내는 회의. 규칙은 phase-1 의 유일한 정의를 부른다.

    같은 계산을 여기 다시 적으면 두 자리가 말없이 갈라진다. 규칙은 한 자리에 두고
    부르기만 한다 — 같은 phase 의 `01_parse_all.py` 가 정본 규칙을 부르는 것과 같은 꼴.
    """
    global _P1_EXTRACT
    if _P1_EXTRACT is None:
        import importlib.util
        src = Path(__file__).resolve().parents[2] / "phase-1" / "jsonld" / "meeting_id.py"
        spec = importlib.util.spec_from_file_location("_p1_meeting_id_rp", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _P1_EXTRACT = mod.extract_meeting_from_filename
    return _P1_EXTRACT(filename)


class ReportParser:
    """Main parser for 3GPP RAN4 Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: Optional[str] = None):
        self.docx_path = docx_path
        self.meeting_id = meeting_id or self._extract_meeting_id(docx_path)

    def parse(self, output_base: Optional[Path] = None, *,
              output_path: Optional[Path] = None) -> ParsedReport:
        """임시 디렉토리에 추출한 뒤 회의 파일과 선택한 JSON을 함께 교체한다."""
        if output_base is None:
            report = self._parse()
            if output_path is not None:
                save_report(report, output_path)
            return report
        meeting = self.meeting_id.replace('RAN4#', '')
        if not meeting or Path(meeting).name != meeting or '\\' in meeting or meeting in {'.', '..'}:
            raise ValueError(f'Invalid meeting output name: {self.meeting_id}')
        output_base = Path(output_base)
        output_base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.report-generation-', dir=output_base))
        keep_recovery = False
        try:
            report = self._parse(work)
            meeting_slot.rewrite_artifact_paths(
                [*report.figures, *report.tables, *report.charts],
                repo_relative(work) + '/', repo_relative(output_base) + '/',
            )
            _publish_generation(report, work, output_base, output_path)
            return report
        except GenerationRecoveryError:
            keep_recovery = True
            raise
        finally:
            if not keep_recovery:
                shutil.rmtree(work)

    def _parse(self, output_base: Optional[Path] = None) -> ParsedReport:
        """Parse the document and return ParsedReport.

        Args:
            output_base: 추출 파일의 공통 상위 디렉토리. 주면 RAN1 과 같은 자리에 쓴다:
                  output_base/tables/RAN4/RAN4_{num}/
                  output_base/figures/RAN4/RAN4_{num}/
                  output_base/charts/RAN4/RAN4_{num}/

        그림 · 차트 · 수식은 RAN1 규칙으로 뽑는다. 차트는 이미지 참조가 없는 native XML drawing을
        본문 차례로 읽으며 캡션이 없어도 후보가 된다. 결정 본문 안의 OMML은 contentWithEquations로,
        표 칸 안의 것은 Table.equations로 남는다.
        """
        meeting_num = self.meeting_id.replace("RAN4#", "")

        # Step 1: Parse TOC (with Heading fallback for TOC-less documents)
        toc_entries = parse_toc_from_docx(self.docx_path)

        # Fallback: TOC 없으면 Heading에서 Agenda 번호 직접 추출
        if not toc_entries:
            toc_entries = self._extract_agenda_from_headings()

        # Step 2: Build sections
        matcher = AgendaMatcher(toc_entries)
        sections = self._build_sections(matcher)

        # Step 3: Load document for decisions + equation preprocessing
        doc = docx_text.open_document(self.docx_path)

        # Step 3a: Preprocess equations (OMML → LaTeX)
        eq_converter = EquationConverter(max_workers=16, timeout=10)
        try:
            eq_map = eq_converter.preprocess_paragraphs(docx_text.body_paragraphs(doc))

            # Step 3b: Extract decisions with equation support
            extractor = DecisionExtractor(sections, docx_path=self.docx_path, equation_map=eq_map,
                                          equation_converter=eq_converter)
            agreements, conclusions, working_assumptions = extractor.extract_decisions(
                docx_text.body_paragraphs(doc), self.meeting_id
            )
        finally:
            eq_converter.cleanup()

        # RAN4: Summary 추출 없음 (Moderator 0건)

        # Step 4: Extract tables
        tbl_dir = (
            output_base / "tables" / "RAN4" / f"RAN4_{meeting_num}"
            if output_base else None
        )
        meeting_slot.reset(tbl_dir)
        tables = extract_tables_from_docx(self.docx_path, self.meeting_id, tbl_dir)

        # Step 5: Extract figures + chart candidates
        fig_dir = (
            output_base / "figures" / "RAN4" / f"RAN4_{meeting_num}"
            if output_base else None
        )
        meeting_slot.reset(fig_dir)
        figures, chart_candidates = extract_figures_from_docx(
            self.docx_path, self.meeting_id, fig_dir
        )

        # Step 6: Extract charts using candidates from figure extractor
        chart_dir = (
            output_base / "charts" / "RAN4" / f"RAN4_{meeting_num}"
            if output_base else None
        )
        meeting_slot.reset(chart_dir)
        charts = extract_charts_from_docx(
            self.docx_path, self.meeting_id, chart_candidates, chart_dir
        )

        return ParsedReport(
            meeting_id=self.meeting_id,
            docx_path=repo_relative(self.docx_path),
            parsed_at=datetime.now().isoformat(),
            toc_entries=toc_entries,
            sections=sections,
            agreements=agreements,
            conclusions=conclusions,
            working_assumptions=working_assumptions,
            tables=tables,
            figures=figures,
            charts=charts,
        )

    def _extract_agenda_from_headings(self) -> list:
        """TOC 없을 때 fallback: Heading 텍스트에서 Agenda 추출."""
        from models import TocEntry

        AGENDA_RE = agenda_number.HEAD

        doc = docx_text.open_document(self.docx_path)
        entries = []

        for p in docx_text.body_paragraphs(doc):
            style = p.style.name if p.style else ""
            text = docx_text.final_text(p)
            if not text:
                continue
            if style.startswith("Heading"):
                m = AGENDA_RE.match(text) if agenda_number.own(text) else None
                if m:
                    num = m.group(1)
                    level = num.count('.') + 1
                    entries.append(TocEntry(
                        agenda_number=num,
                        title=m.group(2).strip(),
                        level=min(level, 6),
                    ))

        return entries

    def _build_sections(self, matcher: AgendaMatcher) -> list[Section]:
        """Build sections from document headings.

        Spec §4.7: RAN4 Heading 스타일 매핑 규칙
        - Heading 1~7: Agenda Level (표준)
        - toc 1~7, TOC 1~3: 목차 안 줄은 toc_parser 가 목차 항목으로만 읽고 절을 열지 않는다. 목차 밖 본문에서
          제목으로 쓰인 줄은 Heading N 과 같은 수준의 절을 연다(`_toc_body_level`).
        - R4_Topic, FP, TH: 본문 텍스트로 처리 → section 생성 안 함

        스타일은 styles.xml 의 id → 이름 표로 읽는다(toc_parser 와 같은 방식). 일부 보고서는 스타일 id 가 이름과
        다르다.
        """
        sections = []
        builder = SectionBuilder(matcher)

        doc = docx_text.open_document(self.docx_path)
        styles = style_names(doc.styles.element)
        elements = [p._element for p in docx_text.body_paragraphs(doc)]
        in_toc = _toc_field_flags(elements)
        paragraphs = [
            (docx_text.final_text(el), element_style_name(el, styles), in_toc[i] or _in_toc_block(el))
            for i, el in enumerate(elements)
        ]

        for idx, (text, style_lower, toc_area) in enumerate(paragraphs):
            level = None

            # Standard headings (Heading 1~7)
            if style_lower.startswith('heading'):
                try:
                    h_level = int(style_lower.split()[-1])
                except (ValueError, IndexError):
                    h_level = None

                if h_level is not None and 1 <= h_level <= 7:
                    level = h_level
            else:
                level = _toc_body_level(text, style_lower, toc_area)

            # Spec §4.7: R4_Topic, FP, TH → 본문 텍스트 (Agenda 아님)

            if level is not None:
                section = builder.process_heading(text, level, idx)

                if sections:
                    sections[-1].end_index = idx

                sections.append(section)

        # Set last section's end index
        if sections:
            sections[-1].end_index = len(paragraphs)
        inherit_unnumbered(sections)

        return sections

    @staticmethod
    def _extract_meeting_id(path: Path) -> str:
        """승격본 파일명에서 회의를 읽는다 — 규칙은 phase-1 의 유일한 정의를 부른다.

        승격본 이름 `Final_Report_RAN4-<라벨>` 의 라벨은 phase-10 이 출처 폴더의
        철자를 phase-1 의 파일명 규칙으로 읽어 지은 것이다. 되읽는 자리에 정규식을
        한 벌 더 두면 짓는 규칙과 읽는 규칙이 두 벌이 되고, 한쪽만 고쳐진 채
        갈라진다 — 개최 형식 표시(`-e`)를 phase-2 에서만 지우던 것이 그 결과다.
        그래서 라벨을 폴더 철자 꼴(`TSGR4_<라벨>`)로 되돌려 그 규칙에 그대로 묻는다.
        """
        stem = path.stem
        for sep in ("-", "_"):
            marker = f"RAN4{sep}"
            if marker in stem:
                read = _phase1_meeting_id(f"TSGR4_{stem.split(marker, 1)[1]}")
                if read:
                    return read
        return f"RAN4#{stem}"


def parse_report(
    docx_path: Path,
    meeting_id: Optional[str] = None,
    output_base: Optional[Path] = None,
    *, output_path: Optional[Path] = None,
) -> ParsedReport:
    """Parse a RAN4 Final Report."""
    parser = ReportParser(docx_path, meeting_id)
    return parser.parse(output_base=output_base, output_path=output_path)


GenerationRecoveryError = meeting_slot.GenerationRecoveryError


def _report_bytes(report: ParsedReport, output_path: Path) -> bytes:
    """게시 전에 전체 보고서를 직렬화한다."""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2).encode('utf-8')


def _publish_generation(report, work: Path, output_base: Path, output_path) -> None:
    if output_path is not None:
        output_path = Path(output_path)
    meeting = report.meeting_id.replace('RAN4#', '')
    pairs = []
    for kind in ('figures', 'charts', 'tables'):
        relative = Path(kind) / 'RAN4' / f'RAN4_{meeting}'
        staged, target = work / relative, output_base / relative
        staged.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(output_base.resolve()):
            raise ValueError(f'Artifact parent outside output base: {target}')
        pairs.append((staged, target))
    meeting_slot.publish_generation(
        work, pairs, report_path=output_path,
        report_bytes=_report_bytes(report, output_path) if output_path is not None else None,
    )


def save_report(report: ParsedReport, output_path: Path) -> None:
    """Save ParsedReport to JSON file."""
    write_text_atomic(output_path, json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
