#!/usr/bin/env python3
"""
Report Parser for RAN5 Final Reports

Spec §4.6: RAN5 Heading 스타일 매핑 (전수 스캔 확인)
- Heading 1: 본문 텍스트로 처리 (Agenda 아님)
- Heading 2~8: Agenda Level 1~7 (표준)
- TOC1~TOC8: Heading N과 동일 레벨로 매핑 (표준 스타일)
- 커스텀 스타일 0건 (RAN4의 R4_Topic/FP/TH 없음)

RAN4 대비 차이:
- Conclusion만 추출 (Agreement/WA 제외)
- Discussion 텍스트 추출 (RAN5 고유)
- bis 미팅 없음 (순번만: 76~110)
- 빈 파일 없음

Figure 추출: 캡션 경로 + 캡션 없는 그림 단위 경로(`figure_extractor`, 공용 규칙 `docx_figures.report_units`)
"""

import json
import os
import shutil
import tempfile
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

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402
import meeting_slot  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[7] / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402


_P1_EXTRACT = None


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
    """Main parser for 3GPP RAN5 Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: Optional[str] = None):
        self.docx_path = docx_path
        self.meeting_id = meeting_id or self._extract_meeting_id(docx_path)

    def parse(self, output_base: Optional[Path] = None,
              figure_base: Optional[Path] = None, *,
              output_path: Optional[Path] = None) -> ParsedReport:
        """표·그림의 WG별 경로를 유지하며 새 세대를 만든 뒤 게시한다."""
        if output_base is None and figure_base is None:
            report = self._parse()
            if output_path is not None:
                save_report(report, output_path)
            return report
        meeting = self.meeting_id.replace('RAN5#', '')
        if not meeting or Path(meeting).name != meeting or '\\' in meeting or meeting in {'.', '..'}:
            raise ValueError(f'Invalid meeting output name: {self.meeting_id}')
        bases = [(kind, Path(base)) for kind, base in
                 [('tables', output_base), ('figures', figure_base)] if base is not None]
        bases[0][1].mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.report-generation-', dir=bases[0][1]))
        keep_recovery = False
        try:
            staged = {kind: work / kind / 'RAN5' for kind, base in bases}
            report = self._parse(staged.get('tables'), staged.get('figures'))
            for kind, base in bases:
                meeting_slot.rewrite_artifact_paths(
                    report.tables if kind == 'tables' else report.figures,
                    repo_relative(staged[kind]) + '/', repo_relative(base) + '/',
                )
            _publish_generation(report, work, bases, output_path)
            return report
        except GenerationRecoveryError:
            keep_recovery = True
            raise
        finally:
            if not keep_recovery:
                shutil.rmtree(work)

    def _parse(self, output_base: Optional[Path] = None,
              figure_base: Optional[Path] = None) -> ParsedReport:
        """Parse the document and return ParsedReport.

        Args:
            output_base: 표 자리의 WG 디렉토리(`tables/RAN5`). 회의 자리 `RAN5_{num}` 를 그 아래에 둔다
            figure_base: 그림 자리의 WG 디렉토리(`figures/RAN5`). 회의 자리 `RAN5_{num}` 를 그 아래에 둔다.
                None 이면 그림 파일을 쓰지 않는다(그림 항목은 남는다)
        """
        meeting_num = self.meeting_id.replace("RAN5#", "")

        # Step 1: Parse TOC (with Heading fallback for TOC-less documents)
        toc_entries = parse_toc_from_docx(self.docx_path)

        # Fallback: TOC 없으면 Heading에서 Agenda 번호 직접 추출
        if not toc_entries:
            toc_entries = self._extract_agenda_from_headings()

        # Step 2: Build sections (with RAN5 heading support)
        matcher = AgendaMatcher(toc_entries)
        sections = self._build_sections(matcher)

        # Step 3: Extract Conclusions + Discussion texts
        doc = docx_text.open_document(self.docx_path)
        extractor = DecisionExtractor(sections, docx_path=self.docx_path)
        conclusions = extractor.extract_decisions(docx_text.body_paragraphs(doc), self.meeting_id)
        discussions = extractor.extract_discussions(docx_text.body_paragraphs(doc), self.meeting_id)

        # Step 4: Extract tables
        tbl_dir = (
            output_base / f"RAN5_{meeting_num}" if output_base else None
        )
        meeting_slot.reset(tbl_dir)
        tables = extract_tables_from_docx(self.docx_path, self.meeting_id, tbl_dir)

        # Step 5: Extract figures: 회의 자리는 표와 같이 비우고 다시 채운다
        fig_dir = (
            figure_base / f"RAN5_{meeting_num}" if figure_base else None
        )
        meeting_slot.reset(fig_dir)
        figures = extract_figures_from_docx(self.docx_path, self.meeting_id, fig_dir)

        return ParsedReport(
            meeting_id=self.meeting_id,
            docx_path=repo_relative(self.docx_path),
            parsed_at=datetime.now().isoformat(),
            toc_entries=toc_entries,
            sections=sections,
            conclusions=conclusions,
            discussions=discussions,
            tables=tables,
            figures=figures,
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
                        level=min(level, 8),
                    ))

        return entries

    def _build_sections(self, matcher: AgendaMatcher) -> list[Section]:
        """Build sections from document headings.

        Spec §4.6: RAN5 Heading 스타일 매핑 규칙
        - Heading 1: 본문 텍스트 (문서 제목 등) → section 생성 안 함
        - Heading 2~8: Agenda Level 1~7 (표준)
        - TOC1~TOC8: toc_parser가 별도 처리 → section 생성 안 함
        """
        sections = []
        builder = SectionBuilder(matcher)

        doc = docx_text.open_document(self.docx_path)
        paragraphs = [
            (docx_text.final_text(p), p.style.name if p.style else "")
            for p in docx_text.body_paragraphs(doc)
        ]

        for idx, (text, style_name) in enumerate(paragraphs):
            style_lower = style_name.lower()

            level = None

            # Standard headings (Heading 2~8 → Agenda Level 1~7)
            if style_lower.startswith('heading'):
                try:
                    h_level = int(style_lower.split()[-1])
                except (ValueError, IndexError):
                    h_level = None

                # Spec §4.6: Heading 1 → 본문 (Agenda 아님)
                if h_level is not None and 2 <= h_level <= 8:
                    level = h_level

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

        승격본 이름 `Final_Report_RAN5-<라벨>` 의 라벨은 phase-10 이 출처 폴더의
        철자를 phase-1 의 파일명 규칙으로 읽어 지은 것이다. 되읽는 자리에 정규식을
        한 벌 더 두면 짓는 규칙과 읽는 규칙이 두 벌이 되고, 한쪽만 고쳐진 채
        갈라진다 — 개최 형식 표시(`-e`)를 phase-2 에서만 지우던 것이 그 결과다.
        그래서 라벨을 폴더 철자 꼴(`TSGR5_<라벨>`)로 되돌려 그 규칙에 그대로 묻는다.
        """
        stem = path.stem
        for sep in ("-", "_"):
            marker = f"RAN5{sep}"
            if marker in stem:
                read = _phase1_meeting_id(f"TSGR5_{stem.split(marker, 1)[1]}")
                if read:
                    return read
        return f"RAN5#{stem}"


def parse_report(
    docx_path: Path,
    meeting_id: Optional[str] = None,
    output_base: Optional[Path] = None,
    figure_base: Optional[Path] = None,
    *, output_path: Optional[Path] = None,
) -> ParsedReport:
    """Parse a RAN5 Final Report."""
    parser = ReportParser(docx_path, meeting_id)
    return parser.parse(output_base=output_base, figure_base=figure_base, output_path=output_path)


GenerationRecoveryError = meeting_slot.GenerationRecoveryError


def _report_bytes(report: ParsedReport, output_path: Path) -> bytes:
    """게시 전에 전체 보고서를 직렬화한다."""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2).encode('utf-8')


def _publish_generation(report, work: Path, bases, output_path) -> None:
    if output_path is not None:
        output_path = Path(output_path)
    meeting = report.meeting_id.replace('RAN5#', '')
    pairs = []
    for kind, base in bases:
        staged = work / kind / 'RAN5' / f'RAN5_{meeting}'
        target = base / f'RAN5_{meeting}'
        staged.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(base.resolve()):
            raise ValueError(f'Artifact parent outside output base: {target}')
        pairs.append((staged, target))
    meeting_slot.publish_generation(
        work, pairs, report_path=output_path,
        report_bytes=_report_bytes(report, output_path) if output_path is not None else None,
    )


def save_report(report: ParsedReport, output_path: Path) -> None:
    """Save ParsedReport to JSON file."""
    write_text_atomic(output_path, json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
