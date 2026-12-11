#!/usr/bin/env python3
"""
Role Extractor - Extract SessionNotes, FL Summary, Moderator Summary

Parses Normal-style paragraphs for role information (CQ4 support).
Pattern: TdocID \t Title \t Role (Company)

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md
Ontology: Summary and SessionNotes extend Tdoc; belongsTo is primary membership.
Cycle: Phase 2. The report heading locates a role; its title preserves topic coverage.
Usage: ReportParser._extract_roles; direct CLI inspects one DOCX.
LLM calls: none.
"""

import re
import sys
from pathlib import Path
from typing import Optional


from models import RoleInfo, RoleType, SummaryType
from annex import paragraph_annex_start

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import decision_marks  # noqa: E402
import docx_text  # noqa: E402


# Pattern for TDoc ID
# 공백이나 하이픈 표기가 다른 번호도 읽고 decision_marks.canonical_tdoc으로 정규화한다.
# 번호 뒤에 붙은 하이픈 하나도 허용한다. 아래 제목 예문은 모두 설명용 합성 데이터다.
TDOC = decision_marks.tdoc_number(r"\d", "7")
TDOC_ID_PATTERN = re.compile(rf'^({TDOC})')

# Pattern for Session Notes
# Example: "R1-9900001\tSession notes for example topic\tAd-hoc Chair (Example Company)"
# Note: Use [^\t]+ to match until tab, then role pattern at end
SESSION_NOTES_PATTERN = re.compile(
    rf'^({TDOC})-?\s+([Ss]ession [Nn]otes[^\t]+)\s+((?:Ad-?[Hh]oc\s*[Cc]hair|Moderator)\s*\([^)]+\))\s*$'
)

# Pattern for FL Summary
# Example: "R1-9900002\tFL summary of example topic\tModerator (Example Company)"
SUMMARY_SOURCE_PATTERN = r'(?:Moderator|Feature [Ll]ead)\s*\([^)]+\)'

FL_SUMMARY_PATTERN = re.compile(
    rf'^({TDOC})-?\s+((?:FL|Feature [Ll]ead)\s+[Ss]ummary.+?)\s+({SUMMARY_SOURCE_PATTERN})\s*$'
)

# Pattern for Moderator Summary
# Example: "R1-9900003\tModerator Summary of example topic\tModerator (Example Company)"
MODERATOR_SUMMARY_PATTERN = re.compile(
    rf'^({TDOC})-?\s+(Moderator\s+[Ss]ummary.+?)\s+({SUMMARY_SOURCE_PATTERN})\s*$'
)

# Pattern to extract company from role text
COMPANY_PATTERN = re.compile(r'\(([^)]+)\)')

# Pattern to extract round number
ROUND_PATTERN = re.compile(r'#(\d+)')
ROUND_WORD_PATTERN = re.compile(r'\bRound\s+(\d+)\b')

# Template text to filter out (not actual TDocs)
TEMPLATE_FILTERS = [
    "To be used for sharing updates",
    "to be discussed in online/offline",
    "tdoc number of the moderator summary",
]


class RoleExtractor:
    """
    Extract role information from document paragraphs.

    Detects:
    - Session Notes (Ad-hoc Chair)
    - FL Summary (Moderator)
    - Moderator Summary (Moderator)
    """

    def __init__(self, meeting_id: str, sections: Optional[list] = None,
                 toc_agendas: Optional[set] = None):
        """
        Initialize extractor.

        Args:
            meeting_id: Meeting ID for context
            sections: report_parser 가 만든 절. 실제 본문 위치로 보고 의제를 찾는다
            toc_agendas: 이전 호출과 호환되는 회의 목차 번호. 제목의 coverage는 원문 제목에 보존한다
        """
        self.meeting_id = meeting_id
        self.sections = sections or []
        self.toc_agendas = toc_agendas or set()
        self._seen_tdocs: set[tuple[str, str]] = set()  # Deduplicate within one extraction.

    def extract_roles(
        self,
        paragraphs: list
    ) -> tuple[list[RoleInfo], list[RoleInfo], list[RoleInfo]]:
        """
        Extract all role information from paragraphs.

        제목 꼴 `Annex X` 문단부터 끝까지의 부록(Tdoc 목록 등)은 읽지 않는다.

        Args:
            paragraphs: List of docx paragraphs

        Returns:
            Tuple of (session_notes, fl_summaries, moderator_summaries)
        """
        session_notes = []
        fl_summaries = []
        moderator_summaries = []
        self._seen_tdocs.clear()
        paragraphs = paragraphs[:paragraph_annex_start(paragraphs)]

        for idx, para in enumerate(paragraphs):
            style = para.style.name.lower() if para.style else ""

            # Only process Normal style paragraphs
            if style != 'normal':
                continue

            text = docx_text.final_text(para)

            # Skip if doesn't start with TDoc ID
            if not TDOC_ID_PATTERN.match(text):
                continue

            # Skip template text
            if self._is_template_text(text):
                continue

            # Try each pattern
            role_info = self._try_session_notes(text, idx)
            if role_info:
                if self._add_if_unique(role_info):
                    session_notes.append(role_info)
                continue

            role_info = self._try_fl_summary(text, idx)
            if role_info:
                if self._add_if_unique(role_info):
                    fl_summaries.append(role_info)
                continue

            role_info = self._try_moderator_summary(text, idx)
            if role_info:
                if self._add_if_unique(role_info):
                    moderator_summaries.append(role_info)

        return session_notes, fl_summaries, moderator_summaries

    def _is_template_text(self, text: str) -> bool:
        """Check if text is template/boilerplate."""
        text_lower = text.lower()
        return any(template.lower() in text_lower for template in TEMPLATE_FILTERS)

    def _add_if_unique(self, role_info: RoleInfo) -> bool:
        """Add role if not duplicate. Returns True if added."""
        key = (role_info.tdoc_number, self.meeting_id)
        if key in self._seen_tdocs:
            return False
        self._seen_tdocs.add(key)
        return True

    def _try_session_notes(self, text: str, para_index: int) -> Optional[RoleInfo]:
        """Try to parse as Session Notes."""
        match = SESSION_NOTES_PATTERN.match(text)
        if not match:
            return None

        tdoc_number = decision_marks.canonical_tdoc(match.group(1))
        title = match.group(2).strip()
        role_text = match.group(3)

        company = self._extract_company(role_text)
        agenda = self._extract_agenda(title, para_index)

        return RoleInfo(
            tdoc_number=tdoc_number,
            meeting_id=self.meeting_id,
            title=title,
            role_type=RoleType.SESSION_NOTES,
            agenda_item=agenda,
            company=company,
            paragraph_index=para_index,
        )

    def _try_fl_summary(self, text: str, para_index: int) -> Optional[RoleInfo]:
        """Try to parse as FL Summary."""
        match = FL_SUMMARY_PATTERN.match(text)
        if not match:
            return None

        tdoc_number = decision_marks.canonical_tdoc(match.group(1))
        title = match.group(2).strip()
        role_text = match.group(3)

        company = self._extract_company(role_text)
        agenda = self._extract_agenda(title, para_index)
        round_number = self._extract_round(title)

        return RoleInfo(
            tdoc_number=tdoc_number,
            meeting_id=self.meeting_id,
            title=title,
            role_type=RoleType.FL_SUMMARY,
            agenda_item=agenda,
            company=company,
            paragraph_index=para_index,
            summary_type=SummaryType.FL,
            round_number=round_number,
        )

    def _try_moderator_summary(self, text: str, para_index: int) -> Optional[RoleInfo]:
        """Try to parse as Moderator Summary."""
        match = MODERATOR_SUMMARY_PATTERN.match(text)
        if not match:
            return None

        tdoc_number = decision_marks.canonical_tdoc(match.group(1))
        title = match.group(2).strip()
        role_text = match.group(3)

        company = self._extract_company(role_text)
        agenda = self._extract_agenda(title, para_index)
        round_number = self._extract_round(title)

        return RoleInfo(
            tdoc_number=tdoc_number,
            meeting_id=self.meeting_id,
            title=title,
            role_type=RoleType.MODERATOR_SUMMARY,
            agenda_item=agenda,
            company=company,
            paragraph_index=para_index,
            summary_type=SummaryType.MODERATOR,
            round_number=round_number,
        )

    @staticmethod
    def _extract_company(role_text: str) -> str:
        """Extract company name from role text like 'Moderator (Example Company)'.

        - (CompanyName) → CompanyName
        - (CompanyName, ...) → CompanyName (first comma-separated part)

        괄호 안 문자열에서 첫 쉼표 앞의 회사 표기를 사용한다. 따라서 법인 접미사나
        계열사, 공동 사회자 회사가 쉼표 뒤에 적혀 있어도 첫 회사만 반환한다.
        moderatedBy/chairedBy는 Company 하나를 참조하므로 여러 회사를 반환하지 않는다.
        """
        match = COMPANY_PATTERN.search(role_text)
        if not match:
            return "UNKNOWN"
        return match.group(1).split(",")[0].strip()

    def _extract_agenda(self, title: str, para_index: int) -> str:
        """Return report placement, keeping title coverage in the unchanged title.

        Session notes may cover several child agendas while being registered under
        their parent. A title's first topic is therefore not primary membership.
        The JSON-LD producer binds primary membership to the Phase-1 registration.
        """
        return self._agenda_at(para_index)

    def _agenda_at(self, para_index: int) -> str:
        """문단 위치에서 가장 가까운 앞 절의 의제(DecisionExtractor._get_agenda_for_index 와 같은 규칙)."""
        closest = None
        for section in self.sections:
            if section.start_index <= para_index:
                closest = section
            else:
                break
        return closest.agenda_number if closest else "UNKNOWN"

    def _extract_round(self, title: str) -> Optional[int]:
        """Extract round number from title like 'FL summary #1'."""
        match = ROUND_PATTERN.search(title) or ROUND_WORD_PATTERN.search(title)
        if match:
            return int(match.group(1))
        return None


def extract_roles_from_docx(
    docx_path: Path,
    meeting_id: str
) -> tuple[list[RoleInfo], list[RoleInfo], list[RoleInfo]]:
    """
    Extract role information from a DOCX file.

    Args:
        docx_path: Path to DOCX file
        meeting_id: Meeting ID

    Returns:
        Tuple of (session_notes, fl_summaries, moderator_summaries)
    """
    doc = docx_text.open_document(docx_path)
    extractor = RoleExtractor(meeting_id)
    return extractor.extract_roles(docx_text.body_paragraphs(doc))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python role_extractor.py <docx_path>")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    # 회의는 파이프라인(report_parser)과 같은 규칙으로 읽는다 — 파일 이름의 마지막 `-` 뒤 토막을 떼면
    # `Final_Report_RAN1-100-e` 가 `RAN1#e` 가 되고, 정본 회의 ID 와 다른 ID · 파일 이름이 나온다
    from report_parser import ReportParser
    meeting_id = ReportParser._extract_meeting_id(docx_path)

    session_notes, fl_summaries, mod_summaries = extract_roles_from_docx(docx_path, meeting_id)

    print(f"Extracted from {docx_path.name}:")
    print(f"  Session Notes: {len(session_notes)}")
    print(f"  FL Summaries: {len(fl_summaries)}")
    print(f"  Moderator Summaries: {len(mod_summaries)}")

    print("\nSample Session Notes:")
    for sn in session_notes[:3]:
        print(f"  {sn.tdoc_number}: {sn.title[:50]}... -> {sn.company}")

    print("\nSample FL Summaries:")
    for fl in fl_summaries[:3]:
        print(f"  {fl.tdoc_number}: {fl.title[:50]}... -> {fl.company}")
