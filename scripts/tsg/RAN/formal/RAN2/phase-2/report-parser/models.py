#!/usr/bin/env python3
"""
Phase-2 RAN2 Report Parser Data Models

Spec: tdoc_ontology_specs(Final_report).md
- Resolution 계층: Agreement, Conclusion, WorkingAssumption
- Embedded Content: Table, Figure. Chart 추출 필드는 제공하지 않으며, 차트 후보는 파서가 경고한다.
- Table equations: 표 칸의 OMML 수식 (RAN1 과 같은 규칙)
- 수식: 결정 본문의 수식(OMML · 수식 OLE 개체 글)은 contentWithEquations, 표 칸의 OMML 은 Table.equations
- Role 관련 제거 (Moderator/FL 없음)
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[7]


def repo_relative(path) -> str:
    """기록에 남길 파일 경로를 저장소 루트 기준 POSIX 상대경로로 바꾼다.

    루트 안의 경로는 저장소 이동 후에도 열 수 있도록 상대경로로 기록한다.
    파일을 여는 쪽은 `PROJECT_ROOT / 값`으로 경로를 구성한다. 이 연산은 기존 절대경로도 처리한다.
    루트 밖 경로(명령행으로 받은 외부 출력 디렉터리 등)는 입력 형태를 유지한다.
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


@dataclass
class TocEntry:
    """Table of Contents entry with agenda number and title."""
    agenda_number: str  # e.g., "8.1", "9.1.1.1"
    title: str
    level: int  # 1-6, derived from toc style
    page_number: Optional[int] = None
    paragraph_index: int = 0


@dataclass
class Section:
    """Document section with agenda mapping."""
    agenda_number: str
    title: str
    heading_level: int
    start_index: int
    end_index: int

    @property
    def paragraph_count(self) -> int:
        return self.end_index - self.start_index


@dataclass
class Decision:
    """Parsed decision (Agreement, Conclusion, or WorkingAssumption).

    Spec §3.1: content 는 수식 자리를 [EQUATION] 표지로 둔 글(검색용), content_with_equations 는
    수식을 $LaTeX$ · 수식 OLE 개체의 선형 글로 넣은 글(답변용). 수식이 없거나 두 글이 같으면 None.
    """
    decision_id: str  # e.g., "AGR-132-8.1-001"
    decision_type: DecisionType
    meeting_id: str  # e.g., "RAN2#132"
    agenda_item: str  # e.g., "8.1"
    content: str
    paragraph_index: int
    content_with_equations: Optional[str] = None

    sequence: int = 0  # Order within same Agenda Item (1-based)

    # Optional fields
    session_context: Optional[str] = None
    note: Optional[str] = None
    has_ffs: bool = False  # For Further Study (Agreement only)
    has_tbd: bool = False  # To Be Determined (Agreement only)
    has_consensus: Optional[bool] = None  # For Conclusion only

    # References to Tdocs — Spec §4.1: R2-\d{7} 패턴
    referenced_tdocs: list[str] = field(default_factory=list)
    # 결정이 차지한 본문 블록 범위 [시작, 끝) — 표지 줄 블록부터 본문 끝 앞 블록까지. 표 · 그림 · 차트의
    # paragraph_index 와 같은 블록 번호(`docx_text.iter_blocks`)라, 이 범위 안 표 · 그림 · 차트가 결정에 딸린 것이다
    body_blocks: Optional[list[int]] = None


@dataclass
class FigureInfo:
    """Extracted figure metadata."""
    figure_id: str  # e.g., "FIG-123-001"
    meeting_id: str  # e.g., "RAN2#123"
    paragraph_index: int  # Source block index in document body

    # Optional (captioned figures have these; structural ones may not)
    caption: Optional[str] = None
    file_path: Optional[str] = None  # Repo-relative path to extracted image file
    figure_number: Optional[str] = None  # e.g., "Figure 1"
    more_file_paths: list[str] = field(default_factory=list)  # 같은 그림의 추가 부품 파일


@dataclass
class TableInfo:
    """Extracted table metadata.

    Spec §5.1: tableId, caption, filePath, tableNumber, equations
    """
    table_id: str  # e.g., "TBL-132-001"
    meeting_id: str  # e.g., "RAN2#132"
    file_path: str  # Path to HTML file (Required per Spec)
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    table_number: Optional[str] = None
    equations: list[str] = field(default_factory=list)  # LaTeX equations in cells


@dataclass
class ParsedReport:
    """Complete parsed report for a single RAN2 meeting.

    RAN1 대비 없음: Role 정보, Chart
    """
    meeting_id: str  # e.g., "RAN2#132"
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

    # Embedded content — Figure, Table (Spec §4.2)
    figures: list[FigureInfo] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)

    @property
    def total_decisions(self) -> int:
        return len(self.agreements) + len(self.conclusions) + len(self.working_assumptions)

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
                "figures": len(self.figures),
                "tables": len(self.tables),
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
            "figures": [self._figure_to_dict(f) for f in self.figures],
            "tables": [self._table_to_dict(t) for t in self.tables],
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
            # 블록 번호 대응표가 없는 문서는 null로 기록해, 이 필드가 없는 이전 parsed JSON과 구분한다.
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
