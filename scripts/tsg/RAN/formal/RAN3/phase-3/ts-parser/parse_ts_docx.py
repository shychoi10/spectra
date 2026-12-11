#!/usr/bin/env python3
"""parse_ts_docx.py — release-aware TS DOCX 파서 (RAN3, Phase-3 Stage 2)

3GPP RAN3 TS docx를 (spec, release) 전수 순회로 파싱해 Section/Table/Figure·계층·
교차참조(+TS-only Section→Spec)를 추출한다. release-aware: spec당 release별 final
전부 파싱, sectionId = {specNumber}-{release}-{sectionNumber}. release/version 정본 =
cover page(ts_cover_metadata). RAN3 고유 추출 로직(ASN.1 정의명 섹션, TH/TF 중복 ID 해소,
referencesSpec, Heading 7)은 그대로 보존.

Spec:     docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md (release-aware)
Ontology: tdoc-ontology.ttl (Spec=(specNumber,release), specInRelease/specRelease)
Cycle:    release-aware-redesign (RAN1 pilot → RAN3)
배경:     기존 파서는 spec당 단일 docx(최신) 가정. release별 다버전·멀티파트로 재작성.
입력:     data/corpus/tsg/RAN/formal/TS/RAN3/source/{spec}/{release}/{...}.docx
          (개발 당시 범위: 25 TS, 38.4xx 계열)
출력:     ontology/output/tsg/RAN/formal/parsed_ts/RAN3/ts_{spec}_{release}.json
          (현재 파싱 결과·건너뛴 release의 이전 결과 삭제·요약을 함께 게시)
          ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary_release.json
사용:     python3 scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/parse_ts_docx.py [--wg RAN3]
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import publish_text_set  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
from ts_cover_metadata import _find_doc, cover_version  # noqa: E402
from ts_release_slots import body_parts, release_scope  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import ts_citation  # noqa: E402
import ts_section_number  # noqa: E402
import docx_text  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-3"))
from ts_part_parser import TSPartPolicy, parse_part_elements as _parse_part_elements  # noqa: E402

TS_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS"


# =============================================================================
# Configuration (release-aware: scope_specs는 main에서 디렉토리로 산출,
#                version은 cover page(ts_cover_metadata)에서 추출)
# =============================================================================


# Spec Step 5 §3.1: Heading style -> level mapping
# Spec: Heading 1~7 → level 1~7, Heading 8 → level 1 (Annex 대제목)
# 개발 당시 RAN3 TS(38.4xx 계열)에서 Heading 7은 0건이었다. 스타일을 쓰는 후속 입력도 처리하도록 유지한다.
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5, "Heading 6": 6,
    "Heading 7": 7,   # 개발 당시 RAN3 입력에서는 관측되지 않은 스타일이다.
    "H6": 6,
    "Heading 8": 1,    # Annex 대제목 → level 1
    # Heading 9: RAN3 TS에 0건. 제거.
}

# Spec Step 5 §3.1: 제외 스타일
# TH(Table캡션/메시지제목), NO(NOTE), ZA/ZB/ZT/ZU(표지) — HEADING_LEVEL_MAP에 없으면 자동 스킵
ANNEX_STYLES = {"Heading 8"}  # RAN3: Heading 9는 0건

# Regex: section number validation (Spec Step 6 §13.3)
# Body 번호 규칙: 숫자(.숫자[a-zA-Z][숫자])*(.대문자)? (예: 5.3.5.13b1 패턴 허용)
# ASN.1 정의명 패턴 — 대문자로 시작하는 CamelCase + 하이픈 결합
# RAN3 TS(38.413/423/473)에서는 ASN.1 코드가 PL 스타일로 기재되어 Section 미생성될 수 있음.
# 패턴 자체는 Spec 공통 규칙으로 보존(다른 ASN.1 정의명 헤딩 대비).
# 예: NR-RRC-Definitions, BCCH-BCH-Message, SL-MeasResultsCandRelay-r17
ASN1_NAME_RE = re.compile(r'^[A-Z][A-Za-z0-9]+([-][A-Za-z0-9]+)*$')


# Regex: Table/Figure number pattern
# Handles: 5.1.3.2-1, 6.3.2.5A-1, 6.3.1.1.2-3A, A.1-1, 10.2A-1
# 번호의 첫 토큰은 숫자로 시작하거나 부록 문자(대문자 한두 자 + 숫자)다. 단어는 번호가 아니다 —
# 원문의 "Table Table A.7.6.11.1.1-4" 같은 겹친 표지에서 두 번째 표지 단어를 번호로 읽지 않게 한다.
_NUM = r'(?:[0-9][A-Za-z0-9]*|[A-Z]{1,2}[0-9]*[a-z]?)(?:\.[0-9]+[a-zA-Z]?)*(?:-[0-9]+[a-zA-Z]?)*'
# 조판 흔적으로 표지 단어가 겹친 캡션("Table Table …")은 한 번으로 접는다.
_DOUBLED_LABEL_RE = re.compile(r'^(Table|Figure)\s+(?=\1\b)')

# Regex: Table/Figure caption (Spec Step 7 §4.2, §4.3)
TABLE_CAPTION_RE = re.compile(rf'^Table\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
FIGURE_CAPTION_RE = re.compile(rf'^Figure\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)

# Captions without colon
TABLE_NOCOLON_RE = re.compile(rf'^Table\s+({_NUM})\s*$')
TABLE_SPACE_RE = re.compile(rf'^Table\s+({_NUM})\s+(.+)$', re.DOTALL)
FIGURE_NOCOLON_RE = re.compile(rf'^Figure\s+({_NUM})\s*$')
FIGURE_SPACE_RE = re.compile(rf'^Figure\s+({_NUM})\s+(.+)$', re.DOTALL)

# Regex: Reference patterns (Spec Step 7 §4.4)
# 같은 문서와 다른 문서의 절 인용은 5WG 공통 `common/ts_citation.py`로 해석한다.
# TS-only 패턴은 TS 38.\d{3} + TS 37.\d{3} 둘 다 허용한다. RAN3 scope는 전량 38.4xx이므로
# 37.xxx는 scope_specs 필터에서 자연 배제된다.
# Spec Step 7 §4.4: TS-only 참조 (clause 없이 TS 번호만 언급) → referencesSpec (Section→Spec)
REF_CROSS_TS_ONLY = re.compile(r'TS\s*(38|37)\.(\d{3})')


# =============================================================================
# Data classes
# =============================================================================

@dataclass
class SectionData:
    section_id: str
    section_number: str
    section_title: str
    level: int
    is_void: bool = False
    parent_section_id: str | None = None
    child_section_ids: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    references_spec: list[str] = field(default_factory=list)  # Spec §4.4: TS-only 참조 (Section→Spec)
    _body_paragraphs: list[str] = field(default_factory=list, repr=False)
    _table_cells: list[str] = field(default_factory=list, repr=False)


@dataclass
class TableData:
    table_id: str
    table_number: str
    table_caption: str | None = None
    section_id: str | None = None
    enclosing_section_id: str | None = None  # 캡션이 실제로 놓인 절


@dataclass
class FigureData:
    figure_id: str
    figure_number: str
    figure_caption: str | None = None
    section_id: str | None = None
    enclosing_section_id: str | None = None  # 캡션이 실제로 놓인 절


@dataclass
class TSParseResult:
    spec_number: str
    release: str = ""                  # Rel-NN
    spec_version: str = "unknown"      # cover page 정본 (해당 release final)
    parts: list[str] = field(default_factory=list)  # 병합한 본문 docx 파트명
    sections: list[SectionData] = field(default_factory=list)
    tables: list[TableData] = field(default_factory=list)
    figures: list[FigureData] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# =============================================================================
# Parsing functions
# =============================================================================

def is_valid_section_number(sec_num: str) -> bool:
    """파서와 사전 스캔에서 공통으로 사용하는 절 번호·ASN.1 정의명 판정이다."""
    return (ts_section_number.is_section_number(sec_num)
            or bool(ASN1_NAME_RE.match(sec_num)))


def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    """Extract sectionNumber and sectionTitle from heading text.

    Spec Step 7 §4.1:
    - Annex: "Annex A (informative): Change history" -> ("A", "Change history")
    - Body:  "5.1.3\tCSI-RS configuration" -> ("5.1.3", "CSI-RS configuration")
    """
    text = text.strip()

    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)

    # WG 확장: "–\tBCCH-BCH-Message" (em dash + tab + ASN.1 정의명) → 정의명을 sectionNumber로 사용
    if '\t' in text:
        dash, _, name = text.partition('\t')
        if dash.strip() in ('\u2013', '-'):
            return name.strip(), name.strip()

    # 절 번호 문법·정규화·범위 제목 거절은 5WG 공통 ts_section_number 모듈에 따른다.
    return ts_section_number.split_heading(text)


def _normalize(text: str) -> str:
    """Normalize paragraph text: collapse whitespace including soft line breaks."""
    return re.sub(r'\s+', ' ', text).strip()


def extract_table_info(text: str) -> tuple[str, str | None] | None:
    """Extract table number and caption from TH paragraph."""
    text = _normalize(text)
    text = _DOUBLED_LABEL_RE.sub('', text)
    if not text:
        return None

    m = TABLE_CAPTION_RE.match(text)
    if m:
        return m.group(1), _normalize(m.group(2))

    m = TABLE_NOCOLON_RE.match(text)
    if m:
        return m.group(1), None

    m = TABLE_SPACE_RE.match(text)
    if m:
        return m.group(1), _normalize(m.group(2))

    return None


def extract_figure_info(text: str) -> tuple[str, str | None] | None:
    """Extract figure number and caption from TF paragraph."""
    text = _normalize(text)
    text = _DOUBLED_LABEL_RE.sub('', text)
    if not text:
        return None

    m = FIGURE_CAPTION_RE.match(text)
    if m:
        return m.group(1), _normalize(m.group(2))

    m = FIGURE_NOCOLON_RE.match(text)
    if m:
        return m.group(1), None

    m = FIGURE_SPACE_RE.match(text)
    if m:
        return m.group(1), _normalize(m.group(2))

    return None


def number_to_section_number(num: str) -> str:
    """Map table/figure number -> containing section number.

    Spec Step 7 §4.5: remove trailing -N to get section number.
    """
    if '-' in num:
        return num.split('-', 1)[0]
    return num


def find_section_for_element(element_number: str, sid_prefix: str,
                             section_map: dict[str, SectionData]) -> str | None:
    """Find containing section for a table/figure. sid_prefix = '{spec}-{release}-'.

    Spec Step 7 §4.5:
    1. Direct match: sectionNumber = numberWithoutDash
    2. Fallback: try parent section numbers
    3. Final: return None (log warning)
    """
    target_num = number_to_section_number(element_number)
    if not target_num:
        return None

    # Direct match
    target_id = f"{sid_prefix}{target_num}"
    if target_id in section_map:
        return target_id

    # Fallback: try parent sections by removing trailing components
    parts = target_num.split('.')
    while len(parts) > 1:
        parts.pop()
        parent_num = '.'.join(parts)
        parent_id = f"{sid_prefix}{parent_num}"
        if parent_id in section_map:
            return parent_id

    # For annex sections: try just the letter
    if target_num and target_num[0].isupper() and target_num[0].isalpha():
        letter_id = f"{sid_prefix}{target_num[0]}"
        if letter_id in section_map:
            return letter_id

    return None


def detect_void_sections(sections: list[SectionData]) -> int:
    """Detect void sections. Returns count.

    Spec Step 5 §3.1: isVoid = true when title or body only contains "Void" text.
    """
    count = 0
    for s in sections:
        # Check title
        title = s.section_title
        if ts_section_number.is_void_text(title):
            s.is_void = True
            count += 1
            continue

        # Check body paragraphs
        non_empty = [p.strip() for p in s._body_paragraphs if p.strip()]
        if non_empty and all(p.lower().rstrip('.') == 'void' for p in non_empty):
            s.is_void = True
            count += 1

    return count


def extract_references(section: SectionData, sid_prefix: str, scope_specs: set[str],
                       all_section_ids: set[str], bibliography: dict[str, str]) -> tuple[list[str], list[str]]:
    """Extract section references and TS-only references from body text.
    동일 release 내에서만 해소 (release-aware).

    Spec Step 7 §4.4: clause/subclause/Section/Annex/cross-TS patterns.
    Returns: (references_section, references_spec)
      - references_section: Section→Section 참조 ({spec}-{release}-{num})
      - references_spec: Section→Spec TS-only 참조 (bare specNumber; 생성기가 동일 release Spec IRI로 매핑)
    """
    body_text = " ".join(section._body_paragraphs)
    # 표 셀을 각각 해석하여 한 셀의 문서 번호와 다른 셀의 clause 번호가 결합되는 것을 막는다.
    cells = [] if ts_citation.is_change_history_section(section.section_title) else section._table_cells
    texts = [body_text, *cells]
    if not any(t.strip() for t in texts):
        return [], []

    own_spec = sid_prefix.split('-Rel-')[0]
    rel_token = _release_of(section.section_id)  # 'Rel-NN' — cross-TS도 동일 release로 해소
    # 다른 문서의 절 인용을 먼저 떼어 낸 뒤에만 자기 문서 절을 읽는다(ts_citation 참고).
    refs = set().union(*(ts_citation.resolve(t, bibliography, own_spec, rel_token,
                                             section.section_id, scope_specs, all_section_ids)
                         for t in texts))

    # Spec Step 7 §4.4: TS-only 참조 (clause 없이 TS 번호만) → referencesSpec
    spec_refs: set[str] = set()
    for m in REF_CROSS_TS_ONLY.finditer(" | ".join(texts)):
        target_spec = f"{m.group(1)}.{m.group(2)}"
        if target_spec != own_spec and target_spec in scope_specs:
            spec_refs.add(target_spec)

    return sorted(refs), sorted(spec_refs)


def _release_of(section_id: str) -> str:
    """'{spec}-{Rel-NN}-{num}' → 'Rel-NN'."""
    m = re.search(r'-(Rel-\d+)-', section_id)
    return m.group(1) if m else ""


# =============================================================================
# Main parsing logic
# =============================================================================

def find_body_parts(rel_dir: Path) -> list[Path]:
    """release 디렉터리에서 표지 전용 파일을 제외한 본문 DOCX 파트를 선택한다."""
    # Phase-7·Phase-11과 같은 선택 규칙을 적용해 KG와 Vector DB의 원본 파일 범위를 맞춘다.
    return body_parts(rel_dir)


def secnum_key(num: str) -> tuple:
    """섹션번호 자연정렬 키: 본문(0) < 부속서(1), 각 컴포넌트 (숫자, 알파)."""
    if not num:
        return (2,)
    annex = 1 if num[0].isalpha() else 0
    comps = []
    for part in num.replace('-', '.').split('.'):
        m = re.match(r'^(\d+)?([A-Za-z]*)$', part)
        if m:
            comps.append((int(m.group(1)) if m.group(1) else -1, m.group(2) or ""))
        else:
            comps.append((-1, part))
    return (annex, tuple(comps))


def parse_part_elements(docx_path: Path, sid_prefix: str, warnings: list[str],
                        section_by_id: dict[str, SectionData], table_id_set: set[str],
                        figure_id_set: set[str],
                        seq: ts_section_number.HeadingSequence | None = None) -> tuple[list[SectionData],
                                                          list[TableData], list[FigureData]]:
    """WG별 제목·캡션 정책으로 공통 DOCX 본문 파서를 실행한다."""
    policy = TSPartPolicy(
        heading_levels=HEADING_LEVEL_MAP, parse_heading=parse_heading_text,
        valid_section_number=is_valid_section_number,
        extract_table=extract_table_info, extract_figure=extract_figure_info,
        make_section=SectionData, make_table=TableData, make_figure=FigureData,
    )
    return _parse_part_elements(docx_path, sid_prefix, warnings, section_by_id,
                                table_id_set, figure_id_set, seq, policy=policy)


def parse_spec_release(spec_number: str, release: str, rel_dir: Path) -> TSParseResult:
    """한 규격·release의 본문 파트를 파싱하고 첫 절 번호순으로 병합해 계층과 소속을 계산한다."""
    result = TSParseResult(spec_number=spec_number, release=release)
    sid_prefix = f"{spec_number}-{release}-"

    cover_doc = _find_doc(rel_dir)
    result.spec_version = (cover_version(cover_doc) if cover_doc else None) or "unknown"

    body_parts = find_body_parts(rel_dir)
    if not body_parts:
        result.warnings.append("No body docx parts found")
        return result

    # dedup 세트는 (spec,release) 단위로 공유 (멀티파트 간 중복 ID 해소)
    section_by_id: dict[str, SectionData] = {}
    table_id_set: set[str] = set()
    figure_id_set: set[str] = set()

    parsed_parts = []  # (sort_key, part_name, sections, tables, figures)
    seq = ts_section_number.HeadingSequence()
    for part in body_parts:
        secs, tbls, figs = parse_part_elements(
            part, sid_prefix, result.warnings,
            section_by_id, table_id_set, figure_id_set, seq=seq)
        first_num = secs[0].section_number if secs else ""
        parsed_parts.append((secnum_key(first_num), part.name, secs, tbls, figs))

    parsed_parts.sort(key=lambda x: x[0])
    for _, pname, secs, tbls, figs in parsed_parts:
        result.parts.append(pname)
        result.sections.extend(secs)
        result.tables.extend(tbls)
        result.figures.extend(figs)

    section_map = {s.section_id: s for s in result.sections}
    ts_section_number.build_hierarchy(result.sections)
    void_count = detect_void_sections(result.sections)

    for t in result.tables:
        t.section_id = t.enclosing_section_id or find_section_for_element(t.table_number, sid_prefix, section_map)
        if not t.section_id:
            result.warnings.append(f"Table {t.table_number}: no containing section")
    for f in result.figures:
        f.section_id = f.enclosing_section_id or find_section_for_element(f.figure_number, sid_prefix, section_map)
        if not f.section_id:
            result.warnings.append(f"Figure {f.figure_number}: no containing section")

    print(f"  {spec_number} {release} ({len(body_parts)} part): "
          f"sec={len(result.sections)} tbl={len(result.tables)} fig={len(result.figures)} "
          f"void={void_count} V{result.spec_version}")
    return result


def to_output_dict(result: TSParseResult) -> dict:
    """Convert parse result to JSON-serializable dict (excludes body text)."""
    return {
        "spec_number": result.spec_number,
        "release": result.release,
        "specVersion": result.spec_version,
        "parts": result.parts,
        "parse_date": datetime.now().isoformat(),
        "stats": {
            "sections": len(result.sections),
            "tables": len(result.tables),
            "figures": len(result.figures),
            "void_sections": sum(1 for s in result.sections if s.is_void),
            "total_references": sum(len(s.references) for s in result.sections),
            "total_references_spec": sum(len(s.references_spec) for s in result.sections),
        },
        "sections": [
            {
                "sectionId": s.section_id,
                "sectionNumber": s.section_number,
                "sectionTitle": s.section_title,
                "level": s.level,
                "isVoid": s.is_void,
                "parentSectionId": s.parent_section_id,
                "childSectionIds": s.child_section_ids,
                "references": s.references,
                "referencesSpec": s.references_spec,
            }
            for s in result.sections
        ],
        "tables": [
            {
                "tableId": t.table_id,
                "tableNumber": t.table_number,
                "tableCaption": t.table_caption,
                "sectionId": t.section_id,
            }
            for t in result.tables
        ],
        "figures": [
            {
                "figureId": f.figure_id,
                "figureNumber": f.figure_number,
                "figureCaption": f.figure_caption,
                "sectionId": f.section_id,
            }
            for f in result.figures
        ],
        "warnings": result.warnings,
    }


# =============================================================================
# Main
# =============================================================================

def main() -> None:
    ap = argparse.ArgumentParser(description="release-aware TS DOCX 파서 (RAN3)")
    ap.add_argument("--wg", default="RAN3")
    args = ap.parse_args()
    wg = args.wg

    wg_source = TS_DIR / wg / "source"
    out_dir = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print(f"Stage 2 (release-aware): TS DOCX Parser — {wg}")
    print("  Spec: docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md")
    print("=" * 70)

    # 파싱 대상·본문이 미추출된 release·참조 규격 범위를 공통 ts_release_slots로 결정한다.
    scope = release_scope(wg_source, find_body_parts)
    if not scope.pairs and not scope.skipped:
        raise SystemExit("ERROR: 처리할 TS release 입력이 없습니다. 기존 결과는 유지합니다.")
    scope_specs = scope.scope_specs
    excluded_specs = scope.excluded_specs
    skipped_pairs = scope.skipped

    if excluded_specs:
        print(f"\n[Excluded specs] {len(excluded_specs)} (no Rel-* subdirs):")
        for spec, reason in excluded_specs:
            print(f"  - {spec}: {reason}")
    if skipped_pairs:
        print(f"\n[Skipped (spec,release)] {len(skipped_pairs)} (본문 docx 미추출):")
        for spec, release, reason in skipped_pairs:
            print(f"  - {spec} {release}: {reason}")

    # -- Pass 1: parse each (spec, release) --
    print(f"\n[Pass 1] Parsing {len(scope.pairs)} (spec,release) dirs...")
    results: list[TSParseResult] = []
    for spec, release, rel_dir in scope.pairs:
        results.append(parse_spec_release(spec, release, rel_dir))

    # -- Pass 2: references, resolved within each release --
    print("\n[Pass 2] Extracting references (release-scoped)...")
    by_release: dict[str, list[TSParseResult]] = {}
    for r in results:
        by_release.setdefault(r.release, []).append(r)
    total_refs = 0
    total_spec_refs = 0
    for release, rlist in sorted(by_release.items()):
        release_specs = {r.spec_number for r in rlist}
        ids = {s.section_id for r in rlist for s in r.sections}
        for r in rlist:
            sid_prefix = f"{r.spec_number}-{r.release}-"
            # [n] → 문서 번호. `clause N of [n]` 꼴이 어느 문서를 가리키는지는 References 절이 정한다.
            bib = ts_citation.build_bibliography(
                [para for sec in r.sections if ts_citation.is_references_section(sec.section_title)
                 for para in sec._body_paragraphs])
            for s in r.sections:
                refs, s_refs = extract_references(s, sid_prefix, release_specs, ids, bib)
                s.references = refs
                s.references_spec = s_refs
            total_refs += sum(len(s.references) for s in r.sections)
            total_spec_refs += sum(len(s.references_spec) for s in r.sections)
    print(f"  Total section references: {total_refs}")
    print(f"  Total spec references (TS-only): {total_spec_refs}")

    # -- Output: one file per (spec, release) --
    print("\n[Output] Saving release-keyed parsed data...")
    # 건너뛴 release의 이전 결과 삭제도 새 결과·요약과 같은 묶음으로 준비한다.
    publications = [(out_dir / f"ts_{spec}_{release}.json", None)
                    for spec, release, _reason in skipped_pairs]
    for r in results:
        out_path = out_dir / f"ts_{r.spec_number}_{r.release}.json"
        publications.append((out_path, json.dumps(to_output_dict(r), ensure_ascii=False, indent=2)))

    # -- Summary --
    tot_sec = sum(len(r.sections) for r in results)
    tot_tbl = sum(len(r.tables) for r in results)
    tot_fig = sum(len(r.figures) for r in results)
    tot_void = sum(1 for r in results for s in r.sections if s.is_void)
    tot_warn = sum(len(r.warnings) for r in results)
    summary = {
        "parse_date": datetime.now().isoformat(),
        "wg": wg,
        "total": {"spec_releases": len(results), "specs": len(scope_specs),
                  "sections": tot_sec, "tables": tot_tbl, "figures": tot_fig,
                  "void_sections": tot_void, "references": total_refs,
                  "references_spec": total_spec_refs, "warnings": tot_warn},
        "excluded_specs": [{"spec": s, "reason": rsn} for s, rsn in excluded_specs],
        "skipped_spec_releases": [
            {"spec": s, "release": rel, "reason": rsn}
            for s, rel, rsn in skipped_pairs
        ],
        "per_spec_release": {
            f"{r.spec_number}_{r.release}": {
                "version": r.spec_version, "parts": len(r.parts),
                "sections": len(r.sections), "tables": len(r.tables),
                "figures": len(r.figures),
                "references_spec": sum(len(s.references_spec) for s in r.sections),
                "warnings": len(r.warnings)}
            for r in results
        },
    }
    publications.append((out_dir / "parse_summary_release.json",
                         json.dumps(summary, ensure_ascii=False, indent=2)))
    # 교체나 삭제가 중단되면 공용 게시 함수가 이전 파일 묶음을 복원한다.
    publish_text_set(publications)

    print("\n" + "=" * 70)
    print(f"  spec-releases: {len(results)} | specs: {len(scope_specs)}")
    print(f"  Sections: {tot_sec} | Tables: {tot_tbl} | Figures: {tot_fig} | "
          f"Void: {tot_void} | Refs: {total_refs} | SpecRefs: {total_spec_refs} | "
          f"Warnings: {tot_warn}")
    print("=" * 70)


if __name__ == "__main__":
    main()
