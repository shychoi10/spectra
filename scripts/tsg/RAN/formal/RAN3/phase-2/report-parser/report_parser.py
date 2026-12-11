#!/usr/bin/env python3
"""
Report Parser for RAN3 Final Reports

Spec §4.7: RAN3 Heading 스타일 매핑
- Heading 1~6: 해당 Heading 번호를 heading_level로 저장
- toc 2~5: Heading N과 동일 레벨로 매핑 (RAN3 고유)
- Proposal, Normal5, FP/TH/TT: 본문 텍스트 (Agenda 아님)
- Heading 없는 보고서 (#121-bis): 텍스트 패턴 fallback

RAN2 대비 추가:
- Summary (Moderator) 추출 (Spec §4.5) — RAN2에는 없음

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
from summary_extractor import SummaryExtractor
from table_extractor import extract_tables_from_docx
from figure_extractor import extract_figures_from_docx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402
import docx_text  # noqa: E402
import meeting_slot  # noqa: E402


_P1_EXTRACT = None


def _phase1_meeting_id(filename: str) -> str | None:
    """Phase-1의 공용 파일명 판독 함수로 회의 ID를 읽는다.

    파싱 단계마다 회의 ID가 달라지지 않도록 Phase-1 `meeting_id.py`의 함수를
    한 번 불러와 재사용한다.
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
    """Main parser for 3GPP RAN3 Final Reports."""

    def __init__(self, docx_path: Path, meeting_id: Optional[str] = None):
        self.docx_path = docx_path
        self.meeting_id = meeting_id or self._extract_meeting_id(docx_path)

    def parse(self, output_base: Optional[Path] = None,
              figure_base: Optional[Path] = None, *,
              output_path: Optional[Path] = None) -> ParsedReport:
        """Build assets and optional JSON before replacing their meeting slots.

        The table and figure bases retain their WG-directory API.
        Publication recovers in-process failures across rename boundaries.
        """
        if output_base is None and figure_base is None:
            report = self._parse()
            if output_path is not None:
                save_report(report, output_path)
            return report
        meeting = self.meeting_id.replace('RAN3#', '')
        if not meeting or Path(meeting).name != meeting or '\\' in meeting or meeting in {'.', '..'}:
            raise ValueError(f'Invalid meeting output name: {self.meeting_id}')
        bases = [(kind, Path(base)) for kind, base in
                 [('tables', output_base), ('figures', figure_base)] if base is not None]
        bases[0][1].mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.report-generation-', dir=bases[0][1]))
        keep_recovery = False
        try:
            staged = {kind: work / kind / 'RAN3' for kind, base in bases}
            report = self._parse(staged.get('tables'), staged.get('figures'))
            for kind, base in bases:
                old_prefix = repo_relative(staged[kind]) + '/'
                new_prefix = repo_relative(base) + '/'
                meeting_slot.rewrite_artifact_paths(
                    report.tables if kind == 'tables' else report.figures, old_prefix, new_prefix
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
            output_base: 표 출력의 WG 디렉터리(`tables/RAN3`). 회의 디렉터리 `RAN3_{num}`를 그 아래 생성한다.
            figure_base: 그림 출력의 WG 디렉터리(`figures/RAN3`). 회의 디렉터리 `RAN3_{num}`를 그 아래 생성한다.
                None 이면 그림 파일을 쓰지 않는다(그림 항목은 남는다)
        """
        meeting_num = self.meeting_id.replace("RAN3#", "")

        # Step 1: Parse TOC (with Heading fallback for TOC-less documents)
        toc_entries = parse_toc_from_docx(self.docx_path)

        # Fallback: TOC 없으면 Heading에서 Agenda 번호 직접 추출
        toc_fallback_used = False
        if not toc_entries:
            toc_entries = self._extract_agenda_from_headings()
            toc_fallback_used = bool(toc_entries)

        # Step 2: Build sections (with RAN3 heading support)
        matcher = AgendaMatcher(toc_entries)
        sections = self._build_sections(matcher, toc_fallback_used=toc_fallback_used)

        # Step 3: Extract decisions (no equation conversion)
        doc = docx_text.open_document(self.docx_path)
        extractor = DecisionExtractor(sections, docx_path=self.docx_path)
        agreements, conclusions, working_assumptions = extractor.extract_decisions(
            docx_text.body_paragraphs(doc), self.meeting_id
        )

        # Step 4: Extract Moderator summaries (Spec §4.5) — RAN3 고유
        summary_extractor = SummaryExtractor(sections)
        summaries = summary_extractor.extract_summaries(docx_text.body_paragraphs(doc), self.meeting_id)

        # Step 5: Extract tables
        tbl_dir = (
            output_base / f"RAN3_{meeting_num}" if output_base else None
        )
        meeting_slot.reset(tbl_dir)
        tables = extract_tables_from_docx(self.docx_path, self.meeting_id, tbl_dir)

        # Step 6: 표와 같이 지정된 회의 출력 디렉터리를 초기화한 뒤 그림을 추출한다.
        fig_dir = (
            figure_base / f"RAN3_{meeting_num}" if figure_base else None
        )
        meeting_slot.reset(fig_dir)
        figures = extract_figures_from_docx(self.docx_path, self.meeting_id, fig_dir)

        return ParsedReport(
            meeting_id=self.meeting_id,
            docx_path=repo_relative(self.docx_path),
            parsed_at=datetime.now().isoformat(),
            toc_entries=toc_entries,
            sections=sections,
            agreements=agreements,
            conclusions=conclusions,
            working_assumptions=working_assumptions,
            summaries=summaries,
            tables=tables,
            figures=figures,
        )

    def _extract_agenda_from_headings(self) -> list:
        """목차가 없으면 제목 텍스트에서 의제 번호와 제목을 추출한다.

        Spec §4.7: Heading 없는 보고서(RAN3#121-bis)도 처리한다.
        - 1차: Heading/MiniHeading 문단에서 'N.N 제목'을 추출한다.
        - 2차: 1차 결과가 없으면 200자 이하이며 굵은 run을 포함한 문단에서 추출한다.
          이 단계의 후보 선택은 문단 스타일을 제한하지 않는다.
        """
        from models import TocEntry

        AGENDA_RE = agenda_number.HEAD

        doc = docx_text.open_document(self.docx_path)
        entries = []

        # 1차: Heading/MiniHeading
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

        if entries:
            return entries

        # 2차: Heading 없는 보고서 (RAN3#121-bis) — Normal 스타일 문단 스캔
        # 'N.N 제목' 패턴 + 볼드 Run 힌트
        for p in docx_text.body_paragraphs(doc):
            text = docx_text.final_text(p)
            if not text or len(text) > 200:
                continue
            m = AGENDA_RE.match(text) if agenda_number.own(text) else None
            if not m:
                continue
            # 볼드 힌트: 문단 내 Run 중 하나라도 볼드면 heading 후보
            has_bold = any(r.bold for r in p.runs if r.bold is not None)
            if not has_bold:
                continue
            num = m.group(1)
            level = num.count('.') + 1
            entries.append(TocEntry(
                agenda_number=num,
                title=m.group(2).strip(),
                level=min(level, 6),
            ))

        return entries

    def _build_sections(
        self, matcher: AgendaMatcher, toc_fallback_used: bool = False
    ) -> list[Section]:
        """Build sections from document headings.

        Spec §4.7: RAN3 Heading 스타일 매핑 규칙
        - Heading 1~6: 해당 Heading 번호를 heading_level로 저장
        - Heading 9: Agenda 하위 레벨 (level 6으로 매핑)
        - MiniHeading: Agenda 하위 레벨 (level 6으로 매핑)
        - SubHeading: 본문 텍스트로 처리 → section 생성 안 함
        - Heading 8: 무시
        - Proposal, Normal5, FP, TH, TT: 본문 텍스트 (Agenda 아님)
        - toc 2~5: TOC용이므로 section 생성 안 함 (toc_parser가 따로 처리)

        Normal-only fallback (`toc_fallback_used=True` and no Heading /
        MiniHeading paragraph carries an agenda number):
        treat Normal paragraphs that start with a well-formed agenda number AND
        contain at least one bold run as pseudo-headings. This mirrors the TOC
        fallback logic in _extract_agenda_from_headings(), which scans bold
        Normal paragraphs only in that case, so the resulting sections are
        aligned with the TOC entries already collected.
        """
        AGENDA_RE = agenda_number.HEAD

        sections = []
        builder = SectionBuilder(matcher)

        doc = docx_text.open_document(self.docx_path)
        paragraphs_raw = list(docx_text.body_paragraphs(doc))
        paragraphs = [
            (docx_text.final_text(p), p.style.name if p.style else "")
            for p in paragraphs_raw
        ]

        # 목차가 없다는 것만으로는 볼드 Normal 문단을 제목으로 읽지 않는다. 목차 대신 쓴 항목이
        # Heading 에서 나왔으면(_extract_agenda_from_headings 1차) Heading 아래 본문의
        # 번호 매긴 볼드 문단(요구사항 목록 등)이 의제로 읽히기 때문이다. 2차와 같은 조건일 때만 쓴다.
        normal_fallback = toc_fallback_used and not any(
            (style.startswith("Heading") or style == "MiniHeading")
            and agenda_number.own(text) and AGENDA_RE.match(text)
            for text, style in paragraphs if text
        )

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
                        continue  # Spec §4.7: Heading 8 무시
                    elif h_level == 9:
                        level = 6  # Spec §4.7: Heading 9 → 하위 레벨
                    elif 1 <= h_level <= 6:
                        level = h_level

            # RAN3 추가 스타일
            elif style_lower == 'miniheading':
                level = 6  # Spec §4.7: MiniHeading → 하위 레벨

            # Normal-style pseudo-heading fallback (RAN3-121-bis.docx 등)
            # Only active when no Heading carries an agenda number (see above).
            elif normal_fallback and style_lower == 'normal':
                m = AGENDA_RE.match(text) if agenda_number.own(text) else None
                if m and len(text) <= 200:
                    has_bold = any(
                        r.bold for r in paragraphs_raw[idx].runs if r.bold is not None
                    )
                    if has_bold:
                        num = m.group(1)
                        level = min(num.count('.') + 1, 6)

            # SubHeading, Proposal, Normal5, FP, TH, TT → 본문 텍스트 (Spec §4.7)
            # toc 2~5 → toc_parser가 별도 처리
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
        """Phase-1의 파일명 규칙으로 수집된 보고서의 회의 ID를 읽는다.

        `Final_Report_RAN3-<라벨>`에서 라벨을 추출해 `TSGR3_<라벨>` 형식으로
        공용 함수에 전달한다. Phase-10에서 만든 파일명을 같은 규칙으로 읽으며,
        개최 형식 표시(`-e`)도 Phase-1에서 판독한 값으로 유지한다.
        """
        stem = path.stem
        for sep in ("-", "_"):
            marker = f"RAN3{sep}"
            if marker in stem:
                read = _phase1_meeting_id(f"TSGR3_{stem.split(marker, 1)[1]}")
                if read:
                    return read
        return f"RAN3#{stem}"


def parse_report(
    docx_path: Path,
    meeting_id: Optional[str] = None,
    output_base: Optional[Path] = None,
    figure_base: Optional[Path] = None,
    *, output_path: Optional[Path] = None,
) -> ParsedReport:
    """Parse a RAN3 Final Report."""
    parser = ReportParser(docx_path, meeting_id)
    return parser.parse(output_base=output_base, figure_base=figure_base, output_path=output_path)


def _report_bytes(report: ParsedReport, output_path: Path) -> bytes:
    """Serialize the complete report before replacing any published output."""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2).encode('utf-8')


def save_report(report: ParsedReport, output_path: Path) -> None:
    """Save the complete JSON while preserving the previous file on failure."""
    meeting_slot.save_bytes_atomic(output_path, _report_bytes(report, output_path))


GenerationRecoveryError = meeting_slot.GenerationRecoveryError


def _publish_generation(report, work: Path, bases, output_path) -> None:
    if output_path is not None:
        output_path = Path(output_path)
    meeting = report.meeting_id.replace('RAN3#', '')
    pairs = []
    for kind, base in bases:
        staged = work / kind / 'RAN3' / f'RAN3_{meeting}'
        target = base / f'RAN3_{meeting}'
        staged.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(base.resolve()):
            raise ValueError(f'Artifact parent outside output base: {target}')
        pairs.append((staged, target))
    meeting_slot.publish_generation(
        work, pairs, report_path=output_path,
        report_bytes=_report_bytes(report, output_path) if output_path is not None else None,
    )
