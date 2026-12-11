#!/usr/bin/env python3
"""
Agenda Matcher - Match Heading titles to Agenda numbers using TOC mapping

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md
Ontology: tdoc:AgendaItem, tdoc:belongsTo, tdoc:resolutionBelongsTo.
Cycle: Phase 2 source parsing. Repeated titles use their parent heading context.
배경: repeated heading titles require their source parent and level context.
사용: imported by report_parser.py; direct CLI inspects one DOCX.
LLM calls: none.

제목 자신의 번호 -> Exact -> Prefix -> Fuzzy
제목 글이 번호로 시작하면 그 번호가 의제다(agenda_number.own).
목차 제목 대조는 번호가 없는 제목에만 쓴다 — 목차는 깊이를 잘라 싣고 같은 제목이 여러 의제에 되풀이된다.
1. Exact match: Heading title == TOC title
2. Prefix match: First N characters match (for truncation)
3. Fuzzy match: difflib SequenceMatcher 유사도 (for minor differences)
"""

import re
import sys
from pathlib import Path
from typing import Optional
from difflib import SequenceMatcher

from models import TocEntry, Section

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402


class AgendaMatcher:
    """
    Matches Heading titles to Agenda numbers using TOC mapping.

    제목 자신의 번호가 먼저이고, 번호가 없는 제목에만 목차 제목 대조를 쓴다:
    1. Exact match
    2. Prefix match (for truncation)
    3. Fuzzy match (for punctuation differences)
    """

    def __init__(
        self,
        toc_entries: list[TocEntry],
        prefix_threshold: int = 40,
        fuzzy_threshold: float = 0.85
    ):
        """
        Initialize matcher with TOC entries.

        Args:
            toc_entries: List of TOC entries from toc_parser
            prefix_threshold: Minimum characters for prefix matching
            fuzzy_threshold: Minimum similarity ratio for fuzzy matching
        """
        self.toc_entries = toc_entries
        self.prefix_threshold = prefix_threshold
        self.fuzzy_threshold = fuzzy_threshold

        # Build lookup tables
        self._title_to_agenda: dict[str, list[str]] = {}
        self._normalized_title_to_agenda: dict[str, list[str]] = {}
        self._agenda_levels: dict[str,set[int]] = {}
        self._title_level_agendas: dict[tuple[str,int],list[str]] = {}
        self._normalized_level_agendas: dict[tuple[str,int],list[str]] = {}

        for entry in toc_entries:
            title = entry.title
            agenda = entry.agenda_number

            # Exact match table
            self._title_to_agenda.setdefault(title, []).append(agenda)
            self._agenda_levels.setdefault(agenda,set()).add(entry.level)
            self._title_level_agendas.setdefault((title,entry.level),[]).append(agenda)

            # Normalized match table (lowercase, strip punctuation)
            normalized = self._normalize_title(title)
            self._normalized_title_to_agenda.setdefault(normalized, []).append(agenda)
            self._normalized_level_agendas.setdefault((normalized,entry.level),[]).append(agenda)

    def _choose_agenda(self, candidates: list[str], parent_agenda: Optional[str],
                       heading_level: Optional[int] = None) -> Optional[str]:
        """Resolve repeated TOC titles only when their parent selects one branch."""
        unique = set(candidates)
        if heading_level is not None:
            unique = {a for a in unique if heading_level in self._agenda_levels.get(a,set())}
        if parent_agenda and parent_agenda != "UNKNOWN":
            in_branch = {a for a in unique if a.startswith(parent_agenda + '.')}
            if len(in_branch) == 1:
                return next(iter(in_branch))
            return None
        if len(unique) == 1:
            return next(iter(unique))
        return None

    def match(self, heading_title: str, parent_agenda: Optional[str] = None,
              heading_level: Optional[int] = None) -> Optional[str]:
        """
        Find agenda number for a heading title.

        Args:
            heading_title: The heading text to match

        Returns:
            Agenda number if found, None otherwise
        """
        if not heading_title:
            return None

        # 제목이 스스로 적은 번호가 그 절의 의제다(agenda_number.own). 목차 제목 대조는 번호가 없는 제목에만 쓴다.
        own = agenda_number.own(heading_title)
        if own:
            return own

        # Exact match
        if heading_title in self._title_to_agenda:
            candidates=(self._title_to_agenda[heading_title] if heading_level is None else
                        self._title_level_agendas.get((heading_title,heading_level),[]))
            return self._choose_agenda(candidates,parent_agenda,heading_level)

        # Normalized exact match
        normalized = self._normalize_title(heading_title)
        if normalized in self._normalized_title_to_agenda:
            candidates=(self._normalized_title_to_agenda[normalized] if heading_level is None else
                        self._normalized_level_agendas.get((normalized,heading_level),[]))
            return self._choose_agenda(candidates,parent_agenda,heading_level)

        # Prefix match (for truncation cases)
        prefix_result = self._prefix_match(heading_title, parent_agenda, heading_level)
        if prefix_result:
            return prefix_result

        # Fuzzy match (for minor differences)
        fuzzy_result = self._fuzzy_match(heading_title, parent_agenda, heading_level)
        if fuzzy_result:
            return fuzzy_result

        return None

    def match_with_fallback(
        self,
        heading_title: str,
        parent_agenda: Optional[str] = None,
        heading_level: Optional[int] = None
    ) -> str:
        """
        Match with fallback to parent agenda or UNKNOWN.

        Args:
            heading_title: The heading text to match
            parent_agenda: Parent section's agenda number for inheritance

        Returns:
            Matched agenda number, parent agenda, or "UNKNOWN"
        """
        result = self.match(heading_title, parent_agenda, heading_level)
        if result:
            return result

        if parent_agenda:
            return parent_agenda

        return "UNKNOWN"

    def _normalize_title(self, title: str) -> str:
        """Normalize title for comparison: lowercase, strip trailing punctuation."""
        normalized = title.lower().strip()
        # Remove trailing period, common difference
        normalized = normalized.rstrip('.')
        # Normalize whitespace
        normalized = ' '.join(normalized.split())
        return normalized

    @staticmethod
    def _meeting_boundary(title: str) -> Optional[str]:
        """Opening and closing denote different meeting events despite shared words."""
        words = set(re.findall(r'[a-z]+', title.lower()))
        if 'meeting' not in words:
            return None
        events = words & {'opening', 'closing'}
        return next(iter(events)) if len(events) == 1 else None

    def _prefix_match(self, heading_title: str, parent_agenda: Optional[str] = None,
                      heading_level: Optional[int] = None) -> Optional[str]:
        """
        Find match using prefix comparison.

        Handles cases where heading is truncated compared to TOC.
        """
        heading_lower = heading_title.lower()

        # Check if any TOC title starts with heading
        candidates = []
        for title, agendas in self._title_to_agenda.items():
            if heading_level is not None:
                agendas=self._title_level_agendas.get((title,heading_level),[])
            title_lower = title.lower()

            # Heading is prefix of TOC title
            if title_lower.startswith(heading_lower) and len(heading_lower) >= self.prefix_threshold:
                candidates.extend(agendas)

            # TOC title is prefix of heading
            if heading_lower.startswith(title_lower) and len(title_lower) >= self.prefix_threshold:
                candidates.extend(agendas)

        return self._choose_agenda(candidates, parent_agenda, heading_level)

    def _fuzzy_match(self, heading_title: str, parent_agenda: Optional[str] = None,
                     heading_level: Optional[int] = None) -> Optional[str]:
        """
        Find match using fuzzy string comparison.

        Uses SequenceMatcher for similarity ratio.
        """
        best_matches = []
        best_ratio = 0.0

        heading_lower = heading_title.lower()
        heading_boundary = self._meeting_boundary(heading_title)

        for title, agendas in self._title_to_agenda.items():
            if heading_level is not None:
                agendas = self._title_level_agendas.get((title,heading_level),[])
            if parent_agenda and parent_agenda != "UNKNOWN":
                agendas = [a for a in agendas if a.startswith(parent_agenda + '.')]
            if not agendas:
                continue
            title_lower = title.lower()
            title_boundary = self._meeting_boundary(title)
            if heading_boundary and title_boundary and heading_boundary != title_boundary:
                continue
            ratio = SequenceMatcher(None, heading_lower, title_lower).ratio()

            if ratio > best_ratio and ratio >= self.fuzzy_threshold:
                best_ratio = ratio
                best_matches = list(agendas)
            elif ratio == best_ratio and ratio >= self.fuzzy_threshold:
                best_matches.extend(agendas)

        return self._choose_agenda(best_matches, parent_agenda, heading_level)


class SectionBuilder:
    """
    Build sections from document paragraphs using AgendaMatcher.
    """

    def __init__(self, matcher: AgendaMatcher):
        self.matcher = matcher
        self._current_agenda_stack: list[tuple[int, str]] = []  # (level, agenda)

    def process_heading(
        self,
        heading_title: str,
        heading_level: int,
        paragraph_index: int,
        source_parent_agenda: Optional[str] = None
    ) -> Section:
        """
        Process a heading and create a Section with correct agenda number.

        Args:
            heading_title: The heading text
            heading_level: Heading level (1-5)
            paragraph_index: Index of heading paragraph

        Returns:
            Section with matched agenda number
        """
        # Find parent agenda for fallback
        parent_agenda = self._get_parent_agenda(heading_level)
        if (source_parent_agenda and parent_agenda and parent_agenda!='UNKNOWN'
                and not source_parent_agenda.startswith(parent_agenda+'.')):
            source_parent_agenda=None

        # Match heading to agenda
        agenda_number = source_parent_agenda or self.matcher.match_with_fallback(
            heading_title, parent_agenda, heading_level)

        # Update agenda stack
        self._update_agenda_stack(heading_level, agenda_number)

        return Section(
            agenda_number=agenda_number,
            title=heading_title,
            heading_level=heading_level,
            start_index=paragraph_index,
            end_index=paragraph_index  # Will be updated when next section starts
        )

    def _get_parent_agenda(self, level: int) -> Optional[str]:
        """Get the agenda number of the parent section."""
        for stack_level, stack_agenda in reversed(self._current_agenda_stack):
            if stack_level < level:
                return stack_agenda
        return None

    def _update_agenda_stack(self, level: int, agenda: str) -> None:
        """Update the agenda stack when entering a new section."""
        # Remove all entries at same or deeper level
        self._current_agenda_stack = [
            (l, a) for l, a in self._current_agenda_stack if l < level
        ]
        # Add current
        self._current_agenda_stack.append((level, agenda))


def child_parent_receipts(headings, matcher):
    """Bind a missing TOC parent through its actual direct child headings.

    Only exact title/level child matches within the next peer-heading boundary
    participate. Every direct child must support one common immediate agenda
    parent. A preface with no children provides no such evidence.
    """
    result={}
    for position,(index,level,title) in enumerate(headings):
        if agenda_number.own(title) or any(
                e.level==level and matcher._normalize_title(e.title)==matcher._normalize_title(title)
                for e in matcher.toc_entries):
            continue
        children=[]
        for child in headings[position+1:]:
            if child[1]<=level:
                break
            if child[1]==level+1:
                children.append(child)
        candidates=None; evidence=[]
        for child_index,child_level,child_title in children:
            entries=[e for e in matcher.toc_entries if e.level==child_level
                     and matcher._normalize_title(e.title)==matcher._normalize_title(child_title)
                     and '.' in e.agenda_number]
            parents={e.agenda_number.rsplit('.',1)[0] for e in entries}
            candidates=parents if candidates is None else candidates & parents
            evidence.append((child_index,entries))
        if len(candidates or ())!=1:
            continue
        parent=next(iter(candidates))
        # An explicitly numbered child is part of the source contract too.
        if any(agenda_number.own(text) and not agenda_number.own(text).startswith(parent+'.')
               for _,_,text in children):
            continue
        result[index]={'agenda':parent,'children':[
            (at,[e for e in entries if e.agenda_number.rsplit('.',1)[0]==parent])
            for at,entries in evidence]}
    return result


def build_sections(headings, matcher, paragraph_count):
    """Use the same complete source topology in fresh parsing and reconciliation."""
    hints=child_parent_receipts(headings,matcher)
    builder=SectionBuilder(matcher); sections=[]
    for index,level,title in headings:
        if sections:
            sections[-1].end_index=index
        sections.append(builder.process_heading(title,level,index,
            source_parent_agenda=hints.get(index,{}).get('agenda')))
    if sections:
        sections[-1].end_index=paragraph_count
    inherit_unnumbered(sections)
    return sections


if __name__ == "__main__":
    # Test matching
    from toc_parser import parse_toc_from_docx

    if len(sys.argv) < 2:
        print("Usage: python agenda_matcher.py <docx_path>")
        sys.exit(1)

    docx_path = Path(sys.argv[1])
    entries = parse_toc_from_docx(docx_path)

    matcher = AgendaMatcher(entries)

    # 합성 제목으로 완전 일치·잘린 제목·끝 문장부호 차이의 진단 출력을 확인한다.
    test_titles = [
        "Synthetic feature evaluation and scheduling assumptions",
        "Synthetic feature evaluation and scheduling",  # Truncated
        "Synthetic feature evaluation and scheduling assumptions.",  # Extra period
    ]

    print("Testing matches:")
    for title in test_titles:
        result = matcher.match(title)
        print(f"  '{title[:50]}...' -> {result}")


def _agenda_key(agenda: str) -> tuple:
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in agenda.split('.'))


def _continues(prev: str, nxt: str) -> bool:
    """nxt 가 prev 의제 안에서 앞으로 이어지는 번호인가(prev 의 하위이거나, 부모가 같은 다음 번호)."""
    if nxt.startswith(prev + '.'):
        return True
    if '.' not in prev or '.' not in nxt:
        return False
    return nxt.rsplit('.', 1)[0] == prev.rsplit('.', 1)[0] and _agenda_key(nxt) > _agenda_key(prev)


def inherit_unnumbered(sections: list[Section]) -> None:
    """UNKNOWN 이 된 제목 절에, 앞뒤 번호가 그 절이 한 의제 안에 있음을 보일 때만 앞 의제를 준다.

    번호 없는 소제목의 Heading 수준이 의제 제목보다 높거나 제목 문단이 비어 있으면,
    부모 의제를 찾지 못해 UNKNOWN이 될 수 있다. 앞 의제 P와 뒤 의제 N이 같은 의제
    안에서 순서대로 이어질 때만 P를 상속한다. N이 P의 하위 번호이거나, 부모 번호가
    같고 P보다 뒤의 번호이면 이 조건을 충족한다. 번호가 역순이거나 뒤 의제가 없는
    구간은 UNKNOWN으로 유지한다. 최상위 의제 번호 사이의 구간도 별도 의제일 수
    있으므로 상속하지 않는다.
    """
    agenda_number.inherit_unnumbered(sections, _continues)
