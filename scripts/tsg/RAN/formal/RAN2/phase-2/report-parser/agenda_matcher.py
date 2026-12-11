#!/usr/bin/env python3
"""
Agenda Matcher for RAN2 — Match Heading titles to Agenda numbers using TOC mapping

제목 자신의 번호 -> Exact -> Prefix -> Fuzzy
제목의 명시적 의제 번호를 우선하고, 번호가 없는 제목은 목차와 대조한다.
"""

import sys
from pathlib import Path
from typing import Optional
from difflib import SequenceMatcher

from models import TocEntry, Section

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import agenda_number  # noqa: E402


class AgendaMatcher:
    """Matches Heading titles to Agenda numbers using TOC mapping."""

    def __init__(
        self,
        toc_entries: list[TocEntry],
        prefix_threshold: int = 40,
        fuzzy_threshold: float = 0.85,
    ):
        self.toc_entries = toc_entries
        self.prefix_threshold = prefix_threshold
        self.fuzzy_threshold = fuzzy_threshold

        self._title_to_agenda: dict[str, list[tuple[str, int]]] = {}
        self._normalized_title_to_agenda: dict[str, list[tuple[str, int]]] = {}
        self._number_to_title: dict[str, str] = {}

        for entry in toc_entries:
            candidate = (entry.agenda_number, entry.level)
            self._title_to_agenda.setdefault(entry.title, []).append(candidate)
            normalized = self._normalize_title(entry.title)
            self._normalized_title_to_agenda.setdefault(normalized, []).append(candidate)
            self._number_to_title.setdefault(entry.agenda_number, normalized)

    def match(
        self, heading_title: str, parent_agenda: Optional[str] = None,
        heading_level: Optional[int] = None,
    ) -> Optional[str]:
        if not heading_title:
            return None

        # 제목 앞에 명시된 번호를 우선하고, 번호가 없으면 목차와 대조한다.
        own = agenda_number.own(heading_title)
        if own:
            return own

        # Exact match
        if heading_title in self._title_to_agenda:
            return agenda_number.choose_agenda(
                self._title_to_agenda[heading_title], parent_agenda, heading_level)

        # Normalized exact match
        normalized = self._normalize_title(heading_title)
        if normalized in self._normalized_title_to_agenda:
            return agenda_number.choose_agenda(
                self._normalized_title_to_agenda[normalized], parent_agenda, heading_level)

        # Prefix match
        prefix_result = self._prefix_match(heading_title, parent_agenda, heading_level)
        if prefix_result:
            return prefix_result

        # Fuzzy match
        fuzzy_result = self._fuzzy_match(heading_title, parent_agenda, heading_level)
        if fuzzy_result:
            return fuzzy_result

        return None

    def restated_entry(self, text: str) -> Optional[str]:
        """문단이 목차 항목 하나를 번호와 제목 그대로 되풀이하면 그 번호를, 아니면 None 을 준다.

        번호만 일치하는 축약 제목과 목차에 없는 번호는 받지 않는다.
        """
        number = agenda_number.own(text)
        m = agenda_number.HEAD.match(text.strip()) if number else None
        if not m or number not in self._number_to_title:
            return None
        return number if self._normalize_title(m.group(2)) == self._number_to_title[number] else None

    def match_with_fallback(
        self, heading_title: str, parent_agenda: Optional[str] = None,
        heading_level: Optional[int] = None,
    ) -> str:
        result = self.match(heading_title, parent_agenda, heading_level)
        if result:
            return result
        if parent_agenda:
            return parent_agenda
        return "UNKNOWN"

    def _normalize_title(self, title: str) -> str:
        normalized = title.lower().strip().rstrip('.')
        return ' '.join(normalized.split())

    def _prefix_match(
        self, heading_title: str, parent_agenda: Optional[str] = None,
        heading_level: Optional[int] = None,
    ) -> Optional[str]:
        heading_lower = heading_title.lower()
        candidates = []
        for title, agendas in self._title_to_agenda.items():
            title_lower = title.lower()
            if title_lower.startswith(heading_lower) and len(heading_lower) >= self.prefix_threshold:
                candidates.extend(agendas)
            if heading_lower.startswith(title_lower) and len(title_lower) >= self.prefix_threshold:
                candidates.extend(agendas)
        return agenda_number.choose_agenda(candidates, parent_agenda, heading_level)

    def _fuzzy_match(
        self, heading_title: str, parent_agenda: Optional[str] = None,
        heading_level: Optional[int] = None,
    ) -> Optional[str]:
        best_candidates = []
        best_ratio = 0.0
        heading_lower = heading_title.lower()
        for title, agendas in self._title_to_agenda.items():
            eligible = [
                candidate for candidate in agendas
                if agenda_number.choose_agenda([candidate], parent_agenda, heading_level)
            ]
            if not eligible:
                continue
            ratio = SequenceMatcher(None, heading_lower, title.lower()).ratio()
            if ratio > best_ratio and ratio >= self.fuzzy_threshold:
                best_ratio = ratio
                best_candidates = list(eligible)
            elif ratio == best_ratio and ratio >= self.fuzzy_threshold:
                best_candidates.extend(eligible)
        return agenda_number.choose_agenda(best_candidates, parent_agenda, heading_level)


class SectionBuilder:
    """Build sections from document paragraphs using AgendaMatcher."""

    def __init__(self, matcher: AgendaMatcher):
        self.matcher = matcher
        self._current_agenda_stack: list[tuple[int, str]] = []

    def process_heading(
        self, heading_title: str, heading_level: int, paragraph_index: int
    ) -> Section:
        parent_agenda = self._get_parent_agenda(heading_level)
        agenda_number = self.matcher.match_with_fallback(
            heading_title, parent_agenda, heading_level)
        self._update_agenda_stack(heading_level, agenda_number)

        return Section(
            agenda_number=agenda_number,
            title=heading_title,
            heading_level=heading_level,
            start_index=paragraph_index,
            end_index=paragraph_index,
        )

    def _get_parent_agenda(self, level: int) -> Optional[str]:
        for stack_level, stack_agenda in reversed(self._current_agenda_stack):
            if stack_level < level:
                return stack_agenda
        return None

    def _update_agenda_stack(self, level: int, agenda: str) -> None:
        self._current_agenda_stack = [
            (l, a) for l, a in self._current_agenda_stack if l < level
        ]
        self._current_agenda_stack.append((level, agenda))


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

    제목의 Heading 수준이 부모 의제보다 높거나 제목이 비어 있으면 의제 스택에서 부모를 찾지 못할 수 있다.
    이때 앞 의제의 하위 번호나 같은 부모의 다음 번호가 뒤에 있을 때만 앞 의제를 상속한다.
    번호가 역순이거나 뒤 의제가 없거나 최상위 의제 사이인 경우에는 UNKNOWN을 유지한다.
    """
    agenda_number.inherit_unnumbered(sections, _continues)
