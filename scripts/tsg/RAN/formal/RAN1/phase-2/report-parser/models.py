#!/usr/bin/env python3
"""
Phase-2 Report Parser Data Models

Defines data structures for TOC entries, sections, decisions, role information,
and embedded content (Figure, Table, Chart).
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[7]


def repo_relative(path) -> str:
    """저장소 내부 경로를 루트 기준 POSIX 상대경로로 변환한다.

    JSON·JSON-LD·그래프에 기록한 경로는 `PROJECT_ROOT / 값`으로 열 수 있다.
    저장소를 옮겨도 상대경로는 유지되며, 기존 절대경로도 같은 식으로 읽는다.
    루트 밖 경로는 저장소 기준으로 변환할 수 없으므로 입력 경로 문자열을 반환한다.
    """
    p = Path(path)
    try:
        return p.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(p)


class DecisionType(Enum):
    AGREEMENT = "Agreement"
    CONCLUSION = "Conclusion"
    WORKING_ASSUMPTION = "WorkingAssumption"


class RoleType(Enum):
    SESSION_NOTES = "SessionNotes"
    FL_SUMMARY = "FLSummary"
    MODERATOR_SUMMARY = "ModeratorSummary"


class SummaryType(Enum):
    FL = "FL"
    MODERATOR = "Moderator"


@dataclass
class TocEntry:
    """Table of Contents entry with agenda number and title."""
    agenda_number: str  # e.g., "8.1", "9.1.1.1"
    title: str  # 예: "Synthetic agenda topic"
    level: int  # 1-5, derived from toc style (toc 1 -> level 1)
    page_number: Optional[int] = None
    paragraph_index: int = 0  # Index in document


@dataclass
class Section:
    """Document section with agenda mapping."""
    agenda_number: str  # From TOC mapping
    title: str  # Heading text
    heading_level: int  # 1-5
    start_index: int  # Paragraph start index
    end_index: int  # Paragraph end index (exclusive)

    @property
    def paragraph_count(self) -> int:
        return self.end_index - self.start_index


@dataclass
class Decision:
    """Parsed decision (Agreement, Conclusion, or WorkingAssumption)."""
    decision_id: str  # e.g., "AGR-112-8.1-001"
    decision_type: DecisionType
    meeting_id: str  # e.g., "RAN1#112"
    agenda_item: str  # e.g., "8.1"
    content: str  # Decision content text
    paragraph_index: int  # Source paragraph index

    # Equation-enriched content (Spec: contentWithEquations)
    sequence: int = 0  # Order within same Agenda Item (1-based)
    content_with_equations: Optional[str] = None  # OMML→LaTeX inline ($...$)

    # Optional fields
    session_context: Optional[str] = None  # e.g., "Thursday session"
    note: Optional[str] = None
    has_ffs: bool = False  # For Further Study
    has_tbd: bool = False  # To Be Determined
    has_consensus: Optional[bool] = None  # For Conclusion only

    # References to Tdocs
    referenced_tdocs: list[str] = field(default_factory=list)  # e.g., ["R1-2302088"]
    # 결정이 차지한 본문 블록 범위 [시작, 끝) — 표지 줄 블록부터 본문 끝 앞 블록까지. 표 · 그림 · 차트의
    # paragraph_index 와 같은 블록 번호(`docx_text.iter_blocks`)라, 이 범위 안 표 · 그림 · 차트가 결정에 딸린 것이다
    body_blocks: Optional[list[int]] = None


@dataclass
class FigureInfo:
    """Extracted figure metadata (Spec: Section 4.7, 5.2)."""
    figure_id: str  # e.g., "FIG-112-001"
    meeting_id: str  # e.g., "RAN1#112"
    paragraph_index: int  # Source body block index from docx_text.iter_blocks

    # Optional (captioned figures have these; structural ones may not)
    caption: Optional[str] = None
    file_path: Optional[str] = None  # Path to extracted image file
    figure_number: Optional[str] = None  # e.g., "Figure 1"
    more_file_paths: list[str] = field(default_factory=list)  # 같은 그림의 추가 부품 파일


@dataclass
class TableInfo:
    """Extracted table metadata (Spec: Section 4.8, 5.2)."""
    table_id: str  # e.g., "TBL-112-001"
    meeting_id: str  # e.g., "RAN1#112"
    file_path: str  # Path to HTML file (Required per Spec)
    paragraph_index: int  # Source body block index from docx_text.iter_blocks

    # Optional
    caption: Optional[str] = None
    table_number: Optional[str] = None  # e.g., "Table 7.8-1"
    equations: list[str] = field(default_factory=list)  # LaTeX equations in cells


@dataclass
class ChartInfo:
    """Extracted chart metadata (Spec: Section 4.9, 5.3)."""
    chart_id: str  # e.g., "CHT-114b-001"
    meeting_id: str  # e.g., "RAN1#114b"
    caption: str  # Required per Spec
    chart_path: str  # Path to chart XML (Required per Spec)
    chart_type: str  # e.g., "scatterChart" (Required per Spec)
    paragraph_index: int  # Source body block index from docx_text.iter_blocks

    # Optional
    chart_number: Optional[str] = None  # e.g., "6.3.2-1"


@dataclass
class RoleInfo:
    """Parsed role information (SessionNotes, Summary)."""
    tdoc_number: str  # e.g., "R1-2302051"
    meeting_id: str  # e.g., "RAN1#112"
    title: str  # Full title text
    role_type: RoleType
    agenda_item: str  # e.g., "8.2"
    company: str  # e.g., "CMCC", "ZTE"
    paragraph_index: int  # Source paragraph index

    # For Summary only
    summary_type: Optional[SummaryType] = None  # FL or Moderator
    round_number: Optional[int] = None  # e.g., 1, 2


@dataclass
class ParsedReport:
    """Complete parsed report for a single meeting."""
    meeting_id: str  # e.g., "RAN1#112"
    docx_path: str
    parsed_at: str  # ISO timestamp

    # TOC mapping
    toc_entries: list[TocEntry] = field(default_factory=list)

    # Sections
    sections: list[Section] = field(default_factory=list)

    # Decisions
    agreements: list[Decision] = field(default_factory=list)
    conclusions: list[Decision] = field(default_factory=list)
    working_assumptions: list[Decision] = field(default_factory=list)

    # Role information
    session_notes: list[RoleInfo] = field(default_factory=list)
    fl_summaries: list[RoleInfo] = field(default_factory=list)
    moderator_summaries: list[RoleInfo] = field(default_factory=list)

    # Embedded content (Spec: Section 4.2)
    figures: list[FigureInfo] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)
    charts: list[ChartInfo] = field(default_factory=list)

    # Statistics
    @property
    def total_decisions(self) -> int:
        return len(self.agreements) + len(self.conclusions) + len(self.working_assumptions)

    @property
    def total_roles(self) -> int:
        return len(self.session_notes) + len(self.fl_summaries) + len(self.moderator_summaries)

    @property
    def total_embedded(self) -> int:
        return len(self.figures) + len(self.tables) + len(self.charts)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "meeting_id": self.meeting_id,
            "docx_path": self.docx_path,
            "parsed_at": self.parsed_at,
            "stats": {
                "toc_entries": len(self.toc_entries),
                "sections": len(self.sections),
                "agreements": len(self.agreements),
                "conclusions": len(self.conclusions),
                "working_assumptions": len(self.working_assumptions),
                "total_decisions": self.total_decisions,
                "session_notes": len(self.session_notes),
                "fl_summaries": len(self.fl_summaries),
                "moderator_summaries": len(self.moderator_summaries),
                "total_roles": self.total_roles,
                "figures": len(self.figures),
                "tables": len(self.tables),
                "charts": len(self.charts),
                "total_embedded": self.total_embedded,
            },
            "toc_entries": [
                {
                    "agenda_number": e.agenda_number,
                    "title": e.title,
                    "level": e.level,
                    "page_number": e.page_number,
                }
                for e in self.toc_entries
            ],
            "sections": [
                {
                    "agenda_number": s.agenda_number,
                    "title": s.title,
                    "heading_level": s.heading_level,
                    "start_index": s.start_index,
                    "end_index": s.end_index,
                }
                for s in self.sections
            ],
            "agreements": [self._decision_to_dict(d) for d in self.agreements],
            "conclusions": [self._decision_to_dict(d) for d in self.conclusions],
            "working_assumptions": [self._decision_to_dict(d) for d in self.working_assumptions],
            "session_notes": [self._role_to_dict(r) for r in self.session_notes],
            "fl_summaries": [self._role_to_dict(r) for r in self.fl_summaries],
            "moderator_summaries": [self._role_to_dict(r) for r in self.moderator_summaries],
            "figures": [self._figure_to_dict(f) for f in self.figures],
            "tables": [self._table_to_dict(t) for t in self.tables],
            "charts": [self._chart_to_dict(c) for c in self.charts],
        }

    def _decision_to_dict(self, d: Decision) -> dict:
        result = {
            "decision_id": d.decision_id,
            "decision_type": d.decision_type.value,
            "agenda_item": d.agenda_item,
            "content": d.content,
            "sequence": d.sequence,
            "paragraph_index": d.paragraph_index,
            "referenced_tdocs": d.referenced_tdocs,
            # 본문 블록 범위를 만들지 못하면 null을 기록한다. 필드가 없는 이전 파싱 결과와 구분한다.
            "body_blocks": d.body_blocks,
        }
        if d.content_with_equations:
            result["content_with_equations"] = d.content_with_equations
        if d.session_context:
            result["session_context"] = d.session_context
        if d.note:
            result["note"] = d.note
        if d.has_ffs:
            result["has_ffs"] = True
        if d.has_tbd:
            result["has_tbd"] = True
        if d.has_consensus is not None:
            result["has_consensus"] = d.has_consensus
        return result

    def _figure_to_dict(self, f: FigureInfo) -> dict:
        result = {
            "figure_id": f.figure_id,
            "paragraph_index": f.paragraph_index,
        }
        if f.caption:
            result["caption"] = f.caption
        if f.file_path:
            result["file_path"] = f.file_path
        if f.more_file_paths:
            result["more_file_paths"] = list(f.more_file_paths)
        if f.figure_number:
            result["figure_number"] = f.figure_number
        return result

    def _table_to_dict(self, t: TableInfo) -> dict:
        result = {
            "table_id": t.table_id,
            "file_path": t.file_path,
            "paragraph_index": t.paragraph_index,
        }
        if t.caption:
            result["caption"] = t.caption
        if t.table_number:
            result["table_number"] = t.table_number
        if t.equations:
            result["equations"] = t.equations
        return result

    def _chart_to_dict(self, c: ChartInfo) -> dict:
        result = {
            "chart_id": c.chart_id,
            "caption": c.caption,
            "chart_path": c.chart_path,
            "chart_type": c.chart_type,
            "paragraph_index": c.paragraph_index,
        }
        if c.chart_number:
            result["chart_number"] = c.chart_number
        return result

    def _role_to_dict(self, r: RoleInfo) -> dict:
        result = {
            "tdoc_number": r.tdoc_number,
            "title": r.title,
            "role_type": r.role_type.value,
            "agenda_item": r.agenda_item,
            "company": r.company,
            "paragraph_index": r.paragraph_index,
        }
        if r.summary_type:
            result["summary_type"] = r.summary_type.value
        if r.round_number is not None:
            result["round_number"] = r.round_number
        return result
