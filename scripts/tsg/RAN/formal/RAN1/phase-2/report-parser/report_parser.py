#!/usr/bin/env python3
"""
Report Parser - Main pipeline for parsing Final Reports

Orchestrates:
1. TOC parsing -> Agenda mapping
2. Section building with AgendaMatcher
3. Decision extraction (+ equation conversion)
4. Role extraction
5. Figure + Chart extraction
6. Table extraction

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md.
Ontology: Resolution occurrence identity and its agenda placement.
Cycle: accepted report source -> parsed records -> Phase 2 instances.
배경: source-heading corrections retain unchanged decision identities.
사용: report_parser.py <docx_path> [output_path], or 01_parse_all.py.
LLM 호출: none.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from datetime import datetime
from typing import Optional


from models import ParsedReport, Section, repo_relative
from toc_parser import parse_toc_from_docx
from agenda_matcher import AgendaMatcher, build_sections
from decision_extractor import DecisionExtractor
from role_extractor import RoleExtractor
from equation_converter import EquationConverter
from figure_extractor import extract_figures_from_docx
from chart_extractor import ChartExtractor
from table_extractor import extract_tables_from_docx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import docx_text  # noqa: E402
import meeting_slot  # noqa: E402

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
    """
    Main parser for 3GPP Final Reports.

    Pipeline:
    1. Parse TOC -> Build agenda mapping
    2. Parse Headings -> Build sections with correct agenda
    3. Parse Decisions -> Extract Agreement/Conclusion/WA
    4. Parse Roles -> Extract SessionNotes/Summary
    """

    def __init__(self, docx_path: Path, meeting_id: Optional[str] = None):
        """
        Initialize parser.

        Args:
            docx_path: Path to DOCX file
            meeting_id: Meeting ID (auto-detected if None)
        """
        self.docx_path = docx_path

        # Auto-detect meeting ID from filename
        if meeting_id:
            self.meeting_id = meeting_id
        else:
            self.meeting_id = self._extract_meeting_id(docx_path)

    def parse(self, output_base: Optional[Path] = None, *,
              output_path: Optional[Path] = None) -> ParsedReport:
        """Build a meeting generation before replacing its owned output slots.

        With output_path, the JSON joins the same recoverable publication.
        This protects in-process failures; readers may observe rename boundaries.
        """
        if output_base is None:
            report = self._parse()
            if output_path is not None:
                save_report(report, output_path)
            return report
        meeting = self.meeting_id.replace('RAN1#', '')
        if not meeting or Path(meeting).name != meeting or '\\' in meeting or meeting in {'.', '..'}:
            raise ValueError(f'Invalid meeting output name: {self.meeting_id}')
        output_base = Path(output_base)
        output_base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.report-generation-', dir=output_base))
        keep_recovery = False
        try:
            report = self._parse(work)
            old_prefix = repo_relative(work) + '/'
            new_prefix = repo_relative(output_base) + '/'
            meeting_slot.rewrite_artifact_paths(
                [*report.figures, *report.tables, *report.charts], old_prefix, new_prefix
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
        """
        Parse the document and return ParsedReport.

        Args:
            output_base: Base directory for embedded content output.
                If provided, figures/tables/charts are saved under:
                  output_base/figures/RAN1/RAN1_{num}/
                  output_base/tables/RAN1/RAN1_{num}/
                  output_base/charts/RAN1/RAN1_{num}/

        Returns:
            Complete ParsedReport with all extracted data
        """
        meeting_num = self.meeting_id.replace("RAN1#", "")

        # Step 1: Parse TOC
        toc_entries = parse_toc_from_docx(self.docx_path)

        # Step 2: Build sections
        matcher = AgendaMatcher(toc_entries)
        sections = self._build_sections(matcher)

        # Step 3: Extract decisions (with equation conversion)
        eq_converter = EquationConverter(max_workers=4, timeout=10)
        try:
            agreements, conclusions, working_assumptions = (
                self._extract_decisions(sections, eq_converter)
            )
        finally:
            eq_converter.cleanup()

        # Step 4: Extract roles
        session_notes, fl_summaries, moderator_summaries = self._extract_roles(sections, toc_entries)

        # Step 5: Extract figures + charts
        fig_dir = (
            output_base / "figures" / "RAN1" / f"RAN1_{meeting_num}"
            if output_base else None
        )
        chart_dir = (
            output_base / "charts" / "RAN1" / f"RAN1_{meeting_num}"
            if output_base else None
        )
        figures, charts = self._extract_figures_and_charts(
            fig_dir, chart_dir
        )

        # Step 6: Extract tables
        tbl_dir = (
            output_base / "tables" / "RAN1" / f"RAN1_{meeting_num}"
            if output_base else None
        )
        tables = extract_tables_from_docx(
            self.docx_path, self.meeting_id, tbl_dir
        )

        # Build result
        return ParsedReport(
            meeting_id=self.meeting_id,
            docx_path=repo_relative(self.docx_path),
            parsed_at=datetime.now().isoformat(),
            toc_entries=toc_entries,
            sections=sections,
            agreements=agreements,
            conclusions=conclusions,
            working_assumptions=working_assumptions,
            session_notes=session_notes,
            fl_summaries=fl_summaries,
            moderator_summaries=moderator_summaries,
            figures=figures,
            tables=tables,
            charts=charts,
        )

    def _build_sections(self, matcher: AgendaMatcher) -> list[Section]:
        """Build sections from document headings."""
        doc = docx_text.open_document(self.docx_path)
        paragraphs = [(docx_text.final_text(p), p.style.name.lower() if p.style else "")
                      for p in docx_text.body_paragraphs(doc)]

        headings=[]
        for idx, (text, style) in enumerate(paragraphs):
            if style.startswith('heading'):
                # Extract level
                try:
                    level = int(style.split()[-1])
                except (ValueError, IndexError):
                    level = 1

                if 1 <= level <= 5:
                    headings.append((idx,level,text))
        return build_sections(headings,matcher,len(paragraphs))

    def _extract_decisions(self, sections: list[Section], equation_converter=None):
        """Extract decisions using sections for agenda mapping."""
        doc = docx_text.open_document(self.docx_path)
        extractor = DecisionExtractor(sections, equation_converter=equation_converter,
                                      docx_path=self.docx_path)
        return extractor.extract_decisions(docx_text.body_paragraphs(doc), self.meeting_id)

    def _extract_roles(self, sections: list[Section], toc_entries: list):
        """Extract role information."""
        doc = docx_text.open_document(self.docx_path)
        extractor = RoleExtractor(self.meeting_id, sections,
                                  {entry.agenda_number for entry in toc_entries})
        return extractor.extract_roles(docx_text.body_paragraphs(doc))

    def _extract_figures_and_charts(
        self,
        fig_dir: Optional[Path],
        chart_dir: Optional[Path],
    ) -> tuple[list, list]:
        """Extract figures and charts from DOCX.

        Returns:
            (figures, charts)
        """
        figs, chart_candidates = extract_figures_from_docx(
            self.docx_path, self.meeting_id, fig_dir
        )

        charts = []
        if chart_candidates:
            extractor = ChartExtractor(self.docx_path, self.meeting_id)
            charts = extractor.extract_charts(chart_candidates, chart_dir)

        return figs, charts

    @staticmethod
    def _extract_meeting_id(path: Path) -> str:
        """승격본 파일명에서 회의를 읽는다 — 규칙은 phase-1 의 유일한 정의를 부른다.

        승격본 이름 `Final_Report_RAN1-<라벨>` 의 라벨은 phase-10 이 출처 폴더의
        철자를 phase-1 의 파일명 규칙으로 읽어 지은 것이다. 되읽는 자리에 정규식을
        한 벌 더 두면 짓는 규칙과 읽는 규칙이 두 벌이 되고, 한쪽만 고쳐진 채
        갈라진다 — 개최 형식 표시(`-e`)를 phase-2 에서만 지우던 것이 그 결과다.
        그래서 라벨을 폴더 철자 꼴(`TSGR1_<라벨>`)로 되돌려 그 규칙에 그대로 묻는다.
        """
        stem = path.stem
        for sep in ("-", "_"):
            marker = f"RAN1{sep}"
            if marker in stem:
                read = _phase1_meeting_id(f"TSGR1_{stem.split(marker, 1)[1]}")
                if read:
                    return read
        return f"RAN1#{stem}"


def parse_report(
    docx_path: Path,
    meeting_id: Optional[str] = None,
    output_base: Optional[Path] = None,
    *,
    output_path: Optional[Path] = None,
) -> ParsedReport:
    """
    Parse a Final Report.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Optional meeting ID
        output_base: Optional base directory for embedded content output
        output_path: Optional JSON to publish with the embedded generation

    Returns:
        ParsedReport with all extracted data
    """
    parser = ReportParser(docx_path, meeting_id)
    return parser.parse(output_base=output_base, output_path=output_path)


def _report_bytes(report: ParsedReport, output_path: Path) -> bytes:
    """Prepare the full identity-preserving JSON before publication starts."""
    from report_decision_identity import preserve_decision_ids
    previous = json.loads(output_path.read_text(encoding='utf-8')) if output_path.exists() else None
    document = preserve_decision_ids(report.to_dict(), previous)
    return json.dumps(document, ensure_ascii=False, indent=2).encode('utf-8')


def save_report(report: ParsedReport, output_path: Path) -> None:
    """Save without renaming unchanged occurrences after an agenda correction."""
    meeting_slot.save_bytes_atomic(output_path, _report_bytes(report, output_path))


GenerationRecoveryError = meeting_slot.GenerationRecoveryError


def _publish_generation(report, work: Path, output_base: Path, output_path) -> None:
    if output_path is not None:
        output_path = Path(output_path)
    meeting = report.meeting_id.replace('RAN1#', '')
    pairs = []
    for kind in ('figures', 'charts', 'tables'):
        relative = Path(kind) / 'RAN1' / f'RAN1_{meeting}'
        staged, target = work / relative, output_base / relative
        staged.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(output_base.resolve()):
            raise ValueError(f'Artifact parent outside output base: {target}')
        pairs.append((staged, target))
    meeting_slot.publish_generation(
        work, pairs, report_path=output_path,
        report_bytes=_report_bytes(report, output_path) if output_path is not None else None,
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python report_parser.py <docx_path> [output_path]")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    print(f"Parsing {docx_path.name}...")
    report = parse_report(docx_path)

    print(f"\nResults for {report.meeting_id}:")
    print(f"  TOC entries: {len(report.toc_entries)}")
    print(f"  Sections: {len(report.sections)}")
    print(f"  Agreements: {len(report.agreements)}")
    print(f"  Conclusions: {len(report.conclusions)}")
    print(f"  Working Assumptions: {len(report.working_assumptions)}")
    print(f"  Total Decisions: {report.total_decisions}")
    print(f"  Session Notes: {len(report.session_notes)}")
    print(f"  FL Summaries: {len(report.fl_summaries)}")
    print(f"  Moderator Summaries: {len(report.moderator_summaries)}")
    print(f"  Total Roles: {report.total_roles}")
    print(f"  Figures: {len(report.figures)}")
    print(f"  Tables: {len(report.tables)}")
    print(f"  Charts: {len(report.charts)}")
    print(f"  Total Embedded: {report.total_embedded}")

    # Verify agenda numbers
    sample_decisions = report.agreements[:5]
    print("\nSample Agreements (agenda verification):")
    for d in sample_decisions:
        print(f"  {d.decision_id} -> agenda: {d.agenda_item}")

    # Show equation stats
    with_eq = [d for d in report.agreements + report.conclusions + report.working_assumptions
               if d.content_with_equations]
    if with_eq:
        print(f"\nEquation stats: {len(with_eq)} decisions with contentWithEquations")

    if output_path:
        save_report(report, output_path)
        print(f"\nSaved to {output_path}")
