#!/usr/bin/env python3
"""
Phase-2 RAN5 Report Parser Data Models

Spec: docs/tsg/RAN/formal/RAN5/phase-2/design-spec/tdoc_ontology_specs(Final_report).md
- Resolution 계층: Conclusion만. WG의 현행 출력 수량은 Phase-2 README·step1_parsing.md의 판본별 기록을 따른다.
- hasFFS/hasTBD/hasConsensus 모두 Conclusion에 통합
- Embedded Content: Table · Figure (Chart/Equation 제외: 차트는 그림 경로가 그림으로 가진다)
- discussionText: Tdoc 속성 확장. 회의별 원본 수와 JSON-LD dedup 후 수를 구분한다(Phase-2 문서).
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[7]


def repo_relative(path) -> str:
    """기록에 남길 파일 경로를 저장소 루트 기준 POSIX 상대경로로 바꾼다.

    저장소는 다른 자리로 옮겨질 수 있으므로 parsed JSON · JSON-LD · 그래프 속성에는
    루트 아래 상대경로만 남긴다. 파일을 여는 쪽은 `PROJECT_ROOT / 값` 으로 다시 잇는다.
    이 식은 값이 절대경로여도 그대로 통하므로 예전 기록도 같은 방법으로 열린다.
    루트 밖 경로(명령행으로 받은 바깥 출력 디렉토리 등)는 기준이 없으므로 받은 그대로 둔다.
    """
    p = Path(path)
    try:
        return p.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(p)


class DecisionType(Enum):
    CONCLUSION = "Conclusion"


@dataclass
class TocEntry:
    """Table of Contents entry with agenda number and title."""
    agenda_number: str  # e.g., "8.1", "9.1.1.1"
    title: str
    level: int  # 1-8, derived from TOC style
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
    """Parsed Conclusion.

    Spec Step 5 §3.2: hasFFS/hasTBD/hasConsensus 모두 Conclusion에 통합
    Spec Step 5 §3.1: content만 사용 (contentWithEquations 제거, 수식 0건)
    """
    decision_id: str  # e.g., "CON-98-8.1-001"
    decision_type: DecisionType
    meeting_id: str  # e.g., "RAN5#98"
    agenda_item: str  # e.g., "8.1"
    content: str
    paragraph_index: int

    sequence: int = 0  # Order within same Agenda Item (1-based)

    # Optional fields
    session_context: Optional[str] = None
    note: Optional[str] = None

    # Spec Step 5 §3.2: 세 속성 모두 Conclusion에 통합
    has_ffs: bool = False
    has_tbd: bool = False
    has_consensus: Optional[bool] = None

    # References to Tdocs: Spec Step 7 §4.1: R5-\d{6} 패턴 (6자리)
    referenced_tdocs: list[str] = field(default_factory=list)
    # Conclusion 이 놓인 Tdoc 항목의 번호(본문에 적힌 번호가 아니라 그 결론이 다루는 Tdoc). 항목 밖이면 None
    subject_tdoc: Optional[str] = None
    # 결정이 차지한 본문 블록 범위 [시작, 끝): 표지 줄 블록부터 본문 끝 앞 블록까지. 표 · 그림 · 차트의
    # paragraph_index 와 같은 블록 번호(`docx_text.iter_blocks`)라, 이 범위 안 표 · 그림 · 차트가 결정에 딸린 것이다
    body_blocks: Optional[list[int]] = None


@dataclass
class DiscussionInfo:
    """TDoc discussion text (RAN5 고유).

    Spec Step 7 §4.3: 50자 초과 텍스트만 저장.
    """
    tdoc_number: str  # e.g., "R5-241234"
    meeting_id: str  # e.g., "RAN5#98"
    text: str
    paragraph_index: int


@dataclass
class TableInfo:
    """Extracted table metadata.

    Spec Step 5 §5.1: tableId, caption, filePath, tableNumber
    """
    table_id: str  # e.g., "TBL-98-001"
    meeting_id: str  # e.g., "RAN5#98"
    file_path: str  # Path to HTML file (Required per Spec)
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    table_number: Optional[str] = None


@dataclass
class FigureInfo:
    """Extracted figure metadata: RAN1 Figure 와 같은 칸.

    Spec Step 4 §4.3: figureId, caption, filePath, figureNumber
    paragraph_index 는 `docx_text.iter_blocks` 차례의 최상위 블록 번호다(표 칸 안 그림은 그 표의 블록 번호).
    """
    figure_id: str  # e.g., "FIG-103-001"
    meeting_id: str  # e.g., "RAN5#103"
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    file_path: Optional[str] = None
    figure_number: Optional[str] = None
    more_file_paths: list[str] = field(default_factory=list)  # 같은 그림의 추가 부품 파일


@dataclass
class ParsedReport:
    """Complete parsed report for a single RAN5 meeting.

    RAN4 대비 차이:
    - Agreement/WorkingAssumption 제거 (Conclusion만)
    - discussions 추가 (RAN5 고유: discussionText)
    """
    meeting_id: str  # e.g., "RAN5#98"
    docx_path: str
    parsed_at: str  # ISO timestamp

    # TOC mapping
    toc_entries: list[TocEntry] = field(default_factory=list)

    # Sections
    sections: list[Section] = field(default_factory=list)

    # Decisions — Conclusion만
    conclusions: list[Decision] = field(default_factory=list)

    # Discussion texts (RAN5 고유)
    discussions: list[DiscussionInfo] = field(default_factory=list)

    # Embedded content: Table · Figure (Spec Step 4 §4.3)
    tables: list[TableInfo] = field(default_factory=list)
    figures: list[FigureInfo] = field(default_factory=list)

    @property
    def total_decisions(self) -> int:
        return len(self.conclusions)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "meeting_id": self.meeting_id,
            "docx_path": self.docx_path,
            "parsed_at": self.parsed_at,
            "stats": {
                "toc_entries": len(self.toc_entries),
                "sections": len(self.sections),
                "conclusions": len(self.conclusions),
                "total_decisions": self.total_decisions,
                "discussions": len(self.discussions),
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
            "conclusions": [self._decision_to_dict(d) for d in self.conclusions],
            "discussions": [self._discussion_to_dict(d) for d in self.discussions],
            "tables": [self._table_to_dict(t) for t in self.tables],
            "figures": [self._figure_to_dict(f) for f in self.figures],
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
            "subject_tdoc": d.subject_tdoc,
            # 블록 표를 만들지 못한 문서는 null: 칸이 없는 parsed JSON(이 칸을 싣기 전 파싱)과 가른다
            "body_blocks": d.body_blocks,
        }
        if d.session_context:
            result["session_context"] = d.session_context
        if d.note:
            result["note"] = d.note
        # Spec Step 5 §3.2: 세 속성 모두 Conclusion
        if d.has_ffs:
            result["has_ffs"] = True
        if d.has_tbd:
            result["has_tbd"] = True
        if d.has_consensus is not None:
            result["has_consensus"] = d.has_consensus
        return result

    @staticmethod
    def _discussion_to_dict(d: DiscussionInfo) -> dict:
        return {
            "tdoc_number": d.tdoc_number,
            "text": d.text,
            "paragraph_index": d.paragraph_index,
        }

    @staticmethod
    def _figure_to_dict(f: FigureInfo) -> dict:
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

    @staticmethod
    def _table_to_dict(t: TableInfo) -> dict:
        result = {
            "table_id": t.table_id,
            "file_path": t.file_path,
            "paragraph_index": t.paragraph_index,
        }
        if t.caption:
            result["caption"] = t.caption
        if t.table_number:
            result["table_number"] = t.table_number
        return result
