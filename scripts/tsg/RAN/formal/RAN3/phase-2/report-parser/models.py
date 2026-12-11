#!/usr/bin/env python3
"""
Phase-2 RAN3 Report Parser Data Models

Spec: tdoc_ontology_specs(Final_report).md
- Resolution 계층: Agreement, Conclusion, WorkingAssumption
- Tdoc 확장: Summary (Moderator 기반) — RAN2에는 없음
- Embedded Content: Table · Figure (별도 Chart/Equation 클래스는 두지 않으며 이미지 추출 결과는 Figure로 저장)
- 본문은 content에 저장하고 contentWithEquations 필드는 사용하지 않음
- roundNumber 제거 (RAN3은 round 구분 없음, Moderator 단일 유형)
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[7]


def repo_relative(path) -> str:
    """기록에 남길 파일 경로를 저장소 루트 기준 POSIX 상대경로로 바꾼다.

    저장소 내부 파일은 이동 후에도 참조할 수 있도록 루트 기준 상대경로로 기록한다.
    읽는 쪽은 `PROJECT_ROOT / 값`으로 경로를 복원하며, 이전 기록의 절대경로도
    같은 식으로 처리할 수 있다. 저장소 밖의 출력 경로는 입력값을 그대로 반환한다.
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

    Spec §3.1: content에 본문과 수식 위치 표시를 저장한다.
    """
    decision_id: str  # e.g., "AGR-132-8.1-001"
    decision_type: DecisionType
    meeting_id: str  # e.g., "RAN3#132"
    agenda_item: str  # e.g., "8.1"
    content: str
    paragraph_index: int

    sequence: int = 0  # Order within same Agenda Item (1-based)

    # Optional fields
    session_context: Optional[str] = None
    note: Optional[str] = None
    has_ffs: bool = False  # For Further Study marker in decision content
    has_tbd: bool = False  # To Be Determined marker in decision content
    has_consensus: Optional[bool] = None  # For Conclusion only

    # References to Tdocs — Spec §4.1: R3-\d{6} 패턴
    referenced_tdocs: list[str] = field(default_factory=list)
    # 결정의 본문 블록 범위 [시작, 끝). 표·그림의 paragraph_index와 같은
    # docx_text.iter_blocks 기준이며 JSON-LD의 hasTable·hasFigure 연결에 사용한다.
    body_blocks: Optional[list[int]] = None


@dataclass
class ModeratorSummary:
    """Parsed Moderator Summary (Spec §4.5).

    RAN2에는 없음 (Moderator 1건으로 제외됨). RAN3 고유 클래스.
    summaryType은 "Moderator" 단일값 (roundNumber 제외).
    """
    summary_id: str  # e.g., "SUM-124-8.1-001"
    meeting_id: str  # e.g., "RAN3#124"
    agenda_item: str  # e.g., "8.1"
    paragraph_index: int

    summary_type: str = "Moderator"  # Spec §4.5: 고정값

    # moderatedBy → Company (Cardinality 0..1, 회사명 파싱 실패 시 null)
    moderator_company: Optional[str] = None

    # 원본 패턴 텍스트 (디버깅/검증용)
    raw_pattern: Optional[str] = None


@dataclass
class TableInfo:
    """Extracted table metadata.

    Spec §5.1: tableId, caption, filePath, tableNumber
    Spec: 별도 equations 필드 없이 표 HTML 파일을 참조한다.
    """
    table_id: str  # e.g., "TBL-132-001"
    meeting_id: str  # e.g., "RAN3#132"
    file_path: str  # Path to HTML file (Required per Spec)
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    table_number: Optional[str] = None


@dataclass
class FigureInfo:
    """Extracted figure metadata: RAN1 Figure와 같은 필드.

    Spec Step 4 §4.3: figureId, caption, filePath, figureNumber
    paragraph_index는 `docx_text.iter_blocks` 순서의 최상위 블록 번호다(표 셀 안 그림은 해당 표의 블록 번호).
    """
    figure_id: str  # e.g., "FIG-126-001"
    meeting_id: str  # e.g., "RAN3#126"
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    file_path: Optional[str] = None
    figure_number: Optional[str] = None
    more_file_paths: list[str] = field(default_factory=list)  # 같은 그림의 추가 부품 파일


@dataclass
class ParsedReport:
    """Complete parsed report for a single RAN3 meeting.

    RAN1 대비 제거: Role 정보, Chart, contentWithEquations
    """
    meeting_id: str  # e.g., "RAN3#132"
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

    # Summaries (Moderator) — Spec §4.5. RAN2에는 없음
    summaries: list[ModeratorSummary] = field(default_factory=list)

    # Embedded content: Table · Figure (Spec Step 4 §4.3)
    tables: list[TableInfo] = field(default_factory=list)
    figures: list[FigureInfo] = field(default_factory=list)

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
                "summaries": len(self.summaries),
                "tables": len(self.tables),
                "figures": len(self.figures),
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
            "summaries": [self._summary_to_dict(s) for s in self.summaries],
            "tables": [self._table_to_dict(t) for t in self.tables],
            "figures": [self._figure_to_dict(f) for f in self.figures],
        }

    def _summary_to_dict(self, s: ModeratorSummary) -> dict:
        result = {
            "summary_id": s.summary_id,
            "summary_type": s.summary_type,
            "agenda_item": s.agenda_item,
            "paragraph_index": s.paragraph_index,
        }
        if s.moderator_company:
            result["moderator_company"] = s.moderator_company
        if s.raw_pattern:
            result["raw_pattern"] = s.raw_pattern
        return result

    def _decision_to_dict(self, d: Decision) -> dict:
        result = {
            "decision_id": d.decision_id,
            "decision_type": d.decision_type.value,
            "agenda_item": d.agenda_item,
            "content": d.content,
            "sequence": d.sequence,
            "paragraph_index": d.paragraph_index,
            "referenced_tdocs": d.referenced_tdocs,
            # 본문 블록 인덱스를 만들지 못하면 null로 기록해 이 필드가 없는 이전 parsed JSON과 구분한다.
            "body_blocks": d.body_blocks,
        }
        # Spec §3.1: contentWithEquations 제거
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
        # 표 HTML 파일을 참조하며 별도 equations 속성은 두지 않는다.
        return result
