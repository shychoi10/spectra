#!/usr/bin/env python3
"""
Summary (Moderator) Extractor for RAN3 Final Reports

Spec §4.5: Moderator 기반 Summary 클래스
- RAN3 보고서의 Moderator 표기를 구조화하고 의제에 연결한다.

식별 패턴:
- `(COMPANY - moderator)`: 회사명 뒤에 moderator 레이블
- `(moderator - COMPANY)`: moderator 레이블 뒤에 회사명
- 대소문자 무시 (moderator/Moderator/MODERATOR)

Spec §4.8 Null 처리:
- 회사명 파싱 실패 시 moderator_company = None
"""

import re
import sys
from pathlib import Path
from typing import Optional

from models import ModeratorSummary, Section
from annex import paragraph_annex_start

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import docx_text  # noqa: E402


# Spec §4.5: Moderator 패턴 (대소문자 무시)
# Pattern 1: (COMPANY - moderator)
MODERATOR_PATTERN_COMPANY_FIRST = re.compile(
    r'\(\s*([^()\-]+?)\s*-\s*moderator\s*\)',
    re.IGNORECASE,
)
# Pattern 2: (moderator - COMPANY)
MODERATOR_PATTERN_MODERATOR_FIRST = re.compile(
    r'\(\s*moderator\s*-\s*([^()\-]+?)\s*\)',
    re.IGNORECASE,
)


class SummaryExtractor:
    """Extract Moderator summaries from RAN3 document paragraphs.

    Strategy: scan paragraphs for `(COMPANY - moderator)` and `(moderator - COMPANY)` patterns.
    Link to Agenda via section mapping (same as DecisionExtractor).
    """

    def __init__(self, sections: list[Section]):
        self.sections = sections
        self._section_by_index: dict[int, Section] = {}
        for section in sections:
            for idx in range(section.start_index, section.end_index):
                self._section_by_index[idx] = section

    def extract_summaries(
        self, paragraphs: list, meeting_id: str
    ) -> list[ModeratorSummary]:
        """제목으로 판정된 `Annex X` 문단 이전의 본문에서 Moderator 요약을 추출한다."""
        summaries = []
        paragraphs = paragraphs[:paragraph_annex_start(paragraphs)]
        counters: dict[str, int] = {}  # agenda -> count
        meeting_num = meeting_id.replace("RAN3#", "")

        for idx, para in enumerate(paragraphs):
            text = docx_text.final_text(para)
            if not text or 'moderator' not in text.lower():
                continue

            # Try both patterns
            matches = []
            for m in MODERATOR_PATTERN_COMPANY_FIRST.finditer(text):
                matches.append(('company_first', m))
            for m in MODERATOR_PATTERN_MODERATOR_FIRST.finditer(text):
                matches.append(('moderator_first', m))

            if not matches:
                continue

            # 두 표기 형식이 섞여 있어도 원문 순서로 식별자를 부여한다.
            matches.sort(key=lambda item: item[1].start())

            # Get agenda for this paragraph
            agenda = self._get_agenda_for_index(idx)

            # Process each moderator occurrence in the paragraph
            for kind, m in matches:
                company_raw = m.group(1).strip()
                company = self._clean_company_name(company_raw)

                # Generate summary_id — Spec §3.3: SUM-{meeting}-{agenda}-{seq}
                counters[agenda] = counters.get(agenda, 0) + 1
                seq = counters[agenda]
                summary_id = f"SUM-{meeting_num}-{agenda}-{seq:03d}"

                summaries.append(ModeratorSummary(
                    summary_id=summary_id,
                    meeting_id=meeting_id,
                    agenda_item=agenda,
                    paragraph_index=idx,
                    summary_type="Moderator",
                    moderator_company=company,
                    raw_pattern=m.group(0),
                ))

        return summaries

    def _get_agenda_for_index(self, para_index: int) -> str:
        if para_index in self._section_by_index:
            return self._section_by_index[para_index].agenda_number

        closest = None
        for section in self.sections:
            if section.start_index <= para_index:
                closest = section
            else:
                break
        return closest.agenda_number if closest else "UNKNOWN"

    # Placeholder patterns (template text, not actual companies)
    _PLACEHOLDERS = {
        'company owner', 'company', 'owner', 'name', 'organization', 'org',
        'moderator', 'tbd', 'to be determined', 'xxx', 'xyz',
    }

    @staticmethod
    def _clean_company_name(raw: str) -> Optional[str]:
        """Clean and validate extracted company name.

        Spec §4.8: 회사명 파싱 실패 시 null 허용.
        Placeholder 텍스트 (template 문구)는 None 반환.
        """
        if not raw:
            return None
        # Strip common artifacts
        cleaned = raw.strip().strip(',').strip('.').strip()
        # Reject if too short or looks invalid
        if len(cleaned) < 2 or len(cleaned) > 100:
            return None
        # Reject if contains newlines (likely parsing bleed)
        if '\n' in cleaned:
            return None
        # Reject placeholder template text (e.g., "Company Owner")
        if cleaned.lower() in SummaryExtractor._PLACEHOLDERS:
            return None
        return cleaned
