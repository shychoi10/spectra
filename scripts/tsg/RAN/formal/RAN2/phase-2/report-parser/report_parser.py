#!/usr/bin/env python3
"""
Report Parser for RAN2 Final Reports

Spec §4.6: RAN2 Heading 스타일 매핑
- Heading 1~6: 기존과 동일
- Heading 9: Agenda 하위 레벨로 매핑
- MiniHeading: Agenda 하위 레벨로 매핑
- SubHeading: 본문 텍스트로 처리 (Agenda 아님)
- Heading 8: 무시 (8건, 구조적 의미 없음)

RAN1 대비 차이:
- Role extraction 제거 (Moderator/FL/SessionNotes 없음)
- DOCM handling 제거 (RAN2는 모두 DOCX)
- Chart extraction 없음 (차트 후보가 나오면 경고하며, Chart 레코드는 생성하지 않는다)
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
from equation_converter import EquationConverter
from table_extractor import extract_tables_from_docx
from figure_extractor import extract_figures_from_docx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402
import meeting_slot  # noqa: E402

_P1_EXTRACT = None


def _phase1_meeting_id(filename: str) -> str | None:
    """Phase-1의 파일명 정규화 함수로 회의 ID를 반환한다.

    처음 호출할 때 Phase-1 함수를 불러와 재사용한다. 회의 ID 규칙을 이 파일에 중복 정의하지 않는다.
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
    """Main parser for 3GPP RAN2 Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: Optional[str] = None):
        self.docx_path = docx_path
        self.meeting_id = meeting_id or self._extract_meeting_id(docx_path)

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
        meeting = self.meeting_id.replace('RAN2#', '')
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
                [*report.figures, *report.tables], old_prefix, new_prefix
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
        """Parse the document and return ParsedReport."""
        meeting_num = self.meeting_id.replace("RAN2#", "")

        # Step 1: Parse TOC (with Heading fallback for TOC-less documents)
        toc_entries = parse_toc_from_docx(self.docx_path)

        # Fallback: TOC 없으면 Heading에서 Agenda 번호 직접 추출
        if not toc_entries:
            toc_entries = self._extract_agenda_from_headings()

        # Step 2: Build sections (with RAN2 heading support)
        matcher = AgendaMatcher(toc_entries)
        sections = self._build_sections(matcher)

        # Step 3: Extract decisions (수식이 든 결정은 contentWithEquations 도)
        doc = docx_text.open_document(self.docx_path)
        eq_converter = EquationConverter(max_workers=4, timeout=10)
        try:
            extractor = DecisionExtractor(sections, docx_path=self.docx_path, equation_converter=eq_converter)
            agreements, conclusions, working_assumptions = extractor.extract_decisions(
                docx_text.body_paragraphs(doc), self.meeting_id
            )
        finally:
            eq_converter.cleanup()

        # Step 4: Extract figures
        fig_dir = (
            output_base / "figures" / "RAN2" / f"RAN2_{meeting_num}" if output_base else None
        )
        meeting_slot.reset(fig_dir)
        figures, chart_candidates = extract_figures_from_docx(self.docx_path, self.meeting_id, fig_dir)
        if chart_candidates:
            print(f"  [WARN] {self.meeting_id}: 차트 후보 {len(chart_candidates)}건 — RAN2 는 차트를 뽑지 않는다",
                  file=sys.stderr)

        # Step 5: Extract tables
        tables = []
        tbl_dir = (
            output_base / "tables" / "RAN2" / f"RAN2_{meeting_num}" if output_base else None
        )
        meeting_slot.reset(tbl_dir)
        tables = extract_tables_from_docx(self.docx_path, self.meeting_id, tbl_dir)

        return ParsedReport(
            meeting_id=self.meeting_id,
            docx_path=repo_relative(self.docx_path),
            parsed_at=datetime.now().isoformat(),
            toc_entries=toc_entries,
            sections=sections,
            agreements=agreements,
            conclusions=conclusions,
            working_assumptions=working_assumptions,
            figures=figures,
            tables=tables,
        )

    def _extract_agenda_from_headings(self) -> list:
        """Heading에서 Agenda 번호를 직접 추출 (TOC 없는 문서용 fallback).

        초기 미팅(#93~#109)에서 TOC가 없을 때 사용.
        Heading 텍스트에서 '숫자.숫자 제목' 패턴을 추출하여 TocEntry와 동일한 형태로 반환.
        """
        from models import TocEntry

        AGENDA_RE = agenda_number.HEAD

        doc = docx_text.open_document(self.docx_path)
        entries = []
        for p in docx_text.body_paragraphs(doc):
            style = p.style.name if p.style else ""
            text = docx_text.final_text(p)
            if not text:
                continue
            if style.startswith("Heading") or style in ("MiniHeading",):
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

        Spec §4.6: RAN2 Heading 스타일 매핑 규칙
        - Heading 1~6: Agenda Level 1~6
        - Heading 9: Agenda 하위 레벨 (level 6으로 매핑)
        - MiniHeading: Agenda 하위 레벨 (level 6으로 매핑)
        - SubHeading: 본문 텍스트로 처리 → section 생성 안 함
        - Heading 8: 무시 (구조적 의미 없음)
        - Normal 꼴 문단이 목차 항목을 번호와 제목 그대로 되풀이하면(`AgendaMatcher.restated_entry`) 번호 깊이의 절 머리다.

        주의: RAN2#93 · #93bis · #94 의 NB-IoT 브레이크아웃 세션 부록은 의제 줄(`7.16.1\tGeneral`)을 제목 꼴이 아닌
        Normal 꼴로 적는다. 제목 꼴만 절 머리로 읽으면 부록 안 결정이 모두 부록 머리(`Annex I: …`)의 UNKNOWN 의제를 받는다.
        Normal 스타일로 한정해 부록 소개의 의제 목록(Doc-title 스타일)과 다른 의제에서 가져온
        TDoc의 출처 표시(Comments-red 스타일)를 절 제목으로 오인하지 않게 한다.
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

            # Standard headings
            if style_lower.startswith('heading'):
                try:
                    h_level = int(style_lower.split()[-1])
                except (ValueError, IndexError):
                    h_level = None

                if h_level is not None:
                    if h_level == 8:
                        continue  # Spec §4.6: Heading 8 무시
                    elif h_level == 9:
                        level = 6  # Spec §4.6: Heading 9 → 하위 레벨
                    elif 1 <= h_level <= 6:
                        level = h_level

            # RAN2 추가 스타일
            elif style_lower == 'miniheading':
                level = 6  # Spec §4.6: MiniHeading → 하위 레벨

            elif style_lower == 'normal':
                restated = matcher.restated_entry(text)
                if restated:
                    level = min(restated.count('.') + 1, 6)

            # SubHeading → 본문 텍스트, section 생성 안 함 (Spec §4.6)
            # Heading 8 → 무시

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
        """Final_Report 파일명에서 Phase-1과 같은 규칙으로 회의 ID를 반환한다.

        `RAN2-` 또는 `RAN2_` 뒤의 회의 표시를 `TSGR2_<라벨>` 형태로 전달한다.
        Phase-1 함수가 개최 형식 표시(`-e`)와 회의 번호를 정규화한다.
        인식할 수 없는 파일명은 기존대로 파일명 stem 앞에 `RAN2#`을 붙인다.
        """
        stem = path.stem
        for sep in ("-", "_"):
            marker = f"RAN2{sep}"
            if marker in stem:
                read = _phase1_meeting_id(f"TSGR2_{stem.split(marker, 1)[1]}")
                if read:
                    return read
        return f"RAN2#{stem}"


def parse_report(
    docx_path: Path,
    meeting_id: Optional[str] = None,
    output_base: Optional[Path] = None,
    *, output_path: Optional[Path] = None,
) -> ParsedReport:
    """Parse a RAN2 Final Report."""
    parser = ReportParser(docx_path, meeting_id)
    return parser.parse(output_base=output_base, output_path=output_path)


def _report_bytes(report: ParsedReport, output_path: Path) -> bytes:
    """Serialize the complete report before replacing any published output."""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2).encode('utf-8')


def save_report(report: ParsedReport, output_path: Path) -> None:
    """Save the complete JSON while preserving the previous file on failure."""
    meeting_slot.save_bytes_atomic(output_path, _report_bytes(report, output_path))


GenerationRecoveryError = meeting_slot.GenerationRecoveryError


def _publish_generation(report, work: Path, output_base: Path, output_path) -> None:
    if output_path is not None:
        output_path = Path(output_path)
    meeting = report.meeting_id.replace('RAN2#', '')
    pairs = []
    for kind in ('figures', 'tables'):
        relative = Path(kind) / 'RAN2' / f'RAN2_{meeting}'
        staged, target = work / relative, output_base / relative
        staged.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(output_base.resolve()):
            raise ValueError(f'Artifact parent outside output base: {target}')
        pairs.append((staged, target))
    meeting_slot.publish_generation(
        work, pairs, report_path=output_path,
        report_bytes=_report_bytes(report, output_path) if output_path is not None else None,
    )
