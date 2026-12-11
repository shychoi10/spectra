#!/usr/bin/env python3
"""
Phase-2 RAN4 Report Parser Data Models

Spec: docs/tsg/RAN/formal/RAN4/phase-2/design-spec/tdoc_ontology_specs(Final_report).md
- Resolution 계층: Agreement, Conclusion, WorkingAssumption
- Summary 제외 (Moderator 0건) — RAN3에는 있음
- Embedded Content: Table + Figure + Chart (RAN1 규칙)
- 수식: 결정 본문의 OMML 은 contentWithEquations, 표 칸의 OMML 은 Table.equations
  (입력 보고서의 OMML 실측: m:oMath 534 · m:oMathPara 78, 24개 보고서)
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

    Spec Step 5 §3.1 (contentWithEquations) · phase-2 README 'RAN4 에서 정한 설계' ([EQUATION] 마커), 실측 수치 반영:
    - content: [EQUATION] 마커로 수식 대체 (검색용)
    - content_with_equations: $LaTeX$ 인라인 포함 (렌더링/LLM용)
    - RAN4 실측 (DOCX OMML 태그): 510 m:oMath + 70 m:oMathPara = 580
      (RAN4-78~96 19개 미팅 분포, 374 paragraph)
    """
    decision_id: str  # e.g., "AGR-98-8.1-001"
    decision_type: DecisionType
    meeting_id: str  # e.g., "RAN4#98"
    agenda_item: str  # e.g., "8.1"
    content: str
    paragraph_index: int

    # contentWithEquations 복원 (RAN4 OMML 580건 실측)
    content_with_equations: Optional[str] = None

    sequence: int = 0  # Order within same Agenda Item (1-based)

    # Optional fields
    session_context: Optional[str] = None
    note: Optional[str] = None
    has_ffs: bool = False  # For Further Study (Agreement only)
    has_tbd: bool = False  # To Be Determined (Agreement only)
    has_consensus: Optional[bool] = None  # For Conclusion only

    # References to Tdocs — Spec §4.1: R4-\d{7} 패턴 (7자리)
    referenced_tdocs: list[str] = field(default_factory=list)
    # 결정이 차지한 본문 블록 범위 [시작, 끝) — 표지 줄 블록부터 본문 끝 앞 블록까지. 표 · 그림 · 차트의
    # paragraph_index 와 같은 블록 번호(`docx_text.iter_blocks`)라, 이 범위 안 표 · 그림 · 차트가 결정에 딸린 것이다
    body_blocks: Optional[list[int]] = None


# RAN4: Summary 클래스 없음 (Moderator 0건). ModeratorSummary dataclass 불필요.


@dataclass
class TableInfo:
    """Extracted table metadata.

    Spec §5.1: tableId, caption, filePath, tableNumber, equations
    """
    table_id: str  # e.g., "TBL-98-001"
    meeting_id: str  # e.g., "RAN4#98"
    file_path: str  # Path to HTML file (Required per Spec)
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    table_number: Optional[str] = None
    equations: list[str] = field(default_factory=list)  # 표 칸 OMML 을 글로 푼 것 (문단 차례)


@dataclass
class FigureInfo:
    """Extracted figure metadata.

    Spec Step 4 §4.3: figureId, caption, filePath, figureNumber
    모든 WG 공통 규칙을 따른다: 캡션이 붙은 그림과 `docx_figures.report_units` 가 고른 그림 단위를 받고,
    표지(`cover_end` 앞)와 부록 첫 블록부터 뒤는 뺀다. 실측 개수는 Phase-2 README 와 Spec 이 적는다.
    """
    figure_id: str  # e.g., "FIG-98-001"
    meeting_id: str  # e.g., "RAN4#98"
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    file_path: Optional[str] = None
    figure_number: Optional[str] = None
    more_file_paths: list[str] = field(default_factory=list)  # 같은 그림의 추가 부품 파일


@dataclass
class ChartInfo:
    """Extracted chart metadata.

    Spec Step 4 §4.3: chartId, caption, filePath, chartNumber
    Figure 와 같은 규칙을 따른다(표지 · 부록 제외). 실측 개수는 Phase-2 README 와 Spec 이 적는다.
    """
    chart_id: str  # e.g., "CHT-98-001"
    meeting_id: str
    paragraph_index: int

    # Optional
    caption: Optional[str] = None
    file_path: Optional[str] = None
    chart_number: Optional[str] = None


@dataclass
class ParsedReport:
    """Complete parsed report for a single RAN4 meeting.

    RAN3 대비 제거: Summary (Moderator 0건)
    RAN1 과 같은 것: Figure · Chart · Table.equations · contentWithEquations
    """
    meeting_id: str  # e.g., "RAN4#98"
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

    # RAN4: Summary 없음 (Moderator 0건)

    # Embedded content — Figure/Chart/Table (RAN4 실측 존재 확인 후 복원)
    tables: list[TableInfo] = field(default_factory=list)
    figures: list[FigureInfo] = field(default_factory=list)
    charts: list[ChartInfo] = field(default_factory=list)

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
                "tables": len(self.tables),
                "figures": len(self.figures),
                "charts": len(self.charts),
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
            "tables": [self._table_to_dict(t) for t in self.tables],
            "figures": [self._figure_to_dict(f) for f in self.figures],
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
            # 블록 표를 만들지 못한 문서는 null — 칸이 없는 parsed JSON(이 칸을 싣기 전 파싱)과 가른다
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

    def _chart_to_dict(self, c: ChartInfo) -> dict:
        result = {
            "chart_id": c.chart_id,
            "paragraph_index": c.paragraph_index,
        }
        if c.caption:
            result["caption"] = c.caption
        if c.file_path:
            result["file_path"] = c.file_path
        if c.chart_number:
            result["chart_number"] = c.chart_number
        return result
