#!/usr/bin/env python3
"""parse_ts_docx.py — release-aware TS DOCX 파서 (Phase-3 Stage 2)

3GPP TS docx를 (spec, release) 전수 순회로 파싱해 Section/Table/Figure·계층·
교차참조를 추출한다. release-aware: spec당 release별 final 전부 파싱,
sectionId = {specNumber}-{release}-{sectionNumber}. 대용량 RF/conformance spec은
zip이 여러 docx로 분할되므로(_cover/_s* 파트) 본문 파트를 첫 섹션번호로 정렬·병합한다.

Spec:     docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md (release-aware)
Ontology: tdoc-ontology.ttl (Spec=(specNumber,release), specInRelease/specRelease)
Cycle:    release-aware-redesign (RAN1 pilot)
배경:     기존 파서는 spec당 단일 docx(최신) 가정. release별 다버전·멀티파트로 재작성.
          release/version 정본 = cover page(ts_cover_metadata.cover_release/version).
입력:     data/corpus/tsg/RAN/formal/TS/{WG}/source/{spec}/{release}/{...}.docx
출력:     ontology/output/tsg/RAN/formal/parsed_ts/{WG}/ts_{spec}_{release}.json  (release-키, 비파괴)
          ontology/output/tsg/RAN/formal/parsed_ts/{WG}/parse_summary_release.json
사용:     python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/parse_ts_docx.py [--wg RAN1]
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
# Config — Spec §4 (기존 파서와 동일, 검증된 추출 규칙)
# =============================================================================
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5,
    "H6": 6, "Heading 6": 6,
    "Heading 8": 1, "Heading 9": 1,  # Annex headings -> level 1
}
ANNEX_STYLES = {"Heading 8", "Heading 9"}


# 번호의 첫 토큰은 숫자로 시작하거나 부록 문자(대문자 한두 자 + 숫자)다. 단어는 번호가 아니다 —
# 원문의 "Table Table A.7.6.11.1.1-4" 같은 겹친 표지에서 두 번째 표지 단어를 번호로 읽지 않게 한다.
_NUM = r'(?:[0-9][A-Za-z0-9]*|[A-Z]{1,2}[0-9]*[a-z]?)(?:\.[0-9]+[a-zA-Z]?)*(?:-[0-9]+[a-zA-Z]?)*'
# 조판 흔적으로 표지 단어가 겹친 캡션("Table Table …")은 한 번으로 접는다.
_DOUBLED_LABEL_RE = re.compile(r'^(Table|Figure)\s+(?=\1\b)')
TABLE_CAPTION_RE = re.compile(rf'^Table\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
FIGURE_CAPTION_RE = re.compile(rf'^Figure\s+({_NUM})\s*:\s*(.+)$', re.DOTALL)
TABLE_NOCOLON_RE = re.compile(rf'^Table\s+({_NUM})\s*$')
TABLE_SPACE_RE = re.compile(rf'^Table\s+({_NUM})\s+(.+)$', re.DOTALL)
FIGURE_NOCOLON_RE = re.compile(rf'^Figure\s+({_NUM})\s*$')
FIGURE_SPACE_RE = re.compile(rf'^Figure\s+({_NUM})\s+(.+)$', re.DOTALL)

# 절 인용(같은 문서·다른 문서)의 읽기 규칙은 5 WG 공통 `common/ts_citation.py` 한 자리에 있다.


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
    release: str                       # Rel-NN
    spec_version: str = "unknown"      # cover page 정본 (해당 release final)
    parts: list[str] = field(default_factory=list)  # 병합한 본문 docx 파트명
    sections: list[SectionData] = field(default_factory=list)
    tables: list[TableData] = field(default_factory=list)
    figures: list[FigureData] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# =============================================================================
# Extraction helpers — Spec §4 (기존 파서 로직 재사용)
# =============================================================================
def is_valid_section_number(sec_num: str) -> bool:
    """이 파서가 절로 세우는 번호인가. 파서 자신과 사전 스캔(`prescan_corpus_shape`)이 같이 부른다."""
    return ts_section_number.is_section_number(sec_num)


def parse_heading_text(text: str, style: str) -> tuple[str, str]:
    text = text.strip()
    if style in ANNEX_STYLES:
        return ts_section_number.split_annex_heading(text)
    # 번호 문법 · 정규화 · 범위 제목 거절은 5 WG 공통 `common/ts_section_number.py` 한 자리에 있다.
    return ts_section_number.split_heading(text)


def _normalize(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip()


def extract_table_info(text: str) -> tuple[str, str | None] | None:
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
    if '-' in num:
        return num.split('-', 1)[0]
    return num


def find_section_for_element(element_number: str, sid_prefix: str,
                             section_map: dict[str, SectionData]) -> str | None:
    """table/figure 번호 → 포함 섹션 id. sid_prefix = '{spec}-{release}-'. Spec §4.5."""
    target_num = number_to_section_number(element_number)
    if not target_num:
        return None
    target_id = f"{sid_prefix}{target_num}"
    if target_id in section_map:
        return target_id
    parts = target_num.split('.')
    while len(parts) > 1:
        parts.pop()
        parent_id = f"{sid_prefix}{'.'.join(parts)}"
        if parent_id in section_map:
            return parent_id
    if target_num and target_num[0].isupper() and target_num[0].isalpha():
        letter_id = f"{sid_prefix}{target_num[0]}"
        if letter_id in section_map:
            return letter_id
    return None


def detect_void_sections(sections: list[SectionData]) -> int:
    count = 0
    for s in sections:
        title = s.section_title
        if ts_section_number.is_void_text(title):
            s.is_void = True
            count += 1
            continue
        non_empty = [p.strip() for p in s._body_paragraphs if p.strip()]
        if non_empty and all(p.lower().rstrip('.') == 'void' for p in non_empty):
            s.is_void = True
            count += 1
    return count


def extract_references(section: SectionData, sid_prefix: str, scope_specs: set[str],
                       all_section_ids: set[str], bibliography: dict[str, str]) -> list[str]:
    """본문 텍스트에서 섹션 참조 추출. 동일 release 내에서만 해소. Spec §4.4."""
    body_text = " ".join(section._body_paragraphs)
    # 표는 셀별로 읽어 앞 셀의 문서 번호가 다음 셀의 `clause N`에 적용되지 않게 한다.
    cells = [] if ts_citation.is_change_history_section(section.section_title) else section._table_cells
    texts = [body_text, *cells]
    if not any(t.strip() for t in texts):
        return []
    own_spec = sid_prefix.split('-Rel-')[0]
    rel_token = _release_of(section.section_id)  # 'Rel-NN' — cross-TS도 동일 release로 해소
    # 다른 문서의 절 인용을 먼저 떼어 낸 뒤에만 자기 문서 절을 읽는다(ts_citation 참고).
    refs = set().union(*(ts_citation.resolve(t, bibliography, own_spec, rel_token,
                                             section.section_id, scope_specs, all_section_ids)
                         for t in texts))
    return sorted(refs)


def _release_of(section_id: str) -> str:
    """'{spec}-{Rel-NN}-{num}' → 'Rel-NN'."""
    m = re.search(r'-(Rel-\d+)-', section_id)
    return m.group(1) if m else ""


# =============================================================================
# release 디렉토리 → 본문 파트 탐색 + 정렬
# =============================================================================
def find_body_parts(rel_dir: Path) -> list[Path]:
    """release 디렉토리의 본문 docx 파트. 멀티파트는 _cover 제외 전부, 단일은 그것."""
    # 고르는 규칙은 Phase-7 · Phase-11 과 같은 `ts_release_slots.body_parts` 한 자리에 있다.
    # 두 파서가 같은 release 를 다른 파일로 읽으면 KG 절과 Vector DB 청크가 다른 판을 가리킨다.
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


def parse_part_elements(docx_path: Path, sid_prefix: str,
                        warnings: list[str],
                        seq: ts_section_number.HeadingSequence | None = None) -> tuple[list[SectionData], list[TableData],
                                                      list[FigureData]]:
    """WG별 제목·캡션 정책으로 공통 DOCX 본문 파서를 실행한다."""
    policy = TSPartPolicy(
        heading_levels=HEADING_LEVEL_MAP, parse_heading=parse_heading_text,
        valid_section_number=is_valid_section_number,
        extract_table=extract_table_info, extract_figure=extract_figure_info,
        make_section=SectionData, make_table=TableData, make_figure=FigureData,
        deduplicate_captions=False, warn_unmatched_captions=True,
    )
    return _parse_part_elements(docx_path, sid_prefix, warnings, {}, set(), set(), seq,
                                policy=policy)


def parse_spec_release(spec_number: str, release: str, rel_dir: Path) -> TSParseResult:
    """한 (spec, release): 본문 파트 전부 파싱 → 첫 섹션번호 정렬 병합 → 계층/매핑."""
    result = TSParseResult(spec_number=spec_number, release=release)
    sid_prefix = f"{spec_number}-{release}-"

    cover_doc = _find_doc(rel_dir)
    result.spec_version = (cover_version(cover_doc) if cover_doc else None) or "unknown"

    body_parts = find_body_parts(rel_dir)
    if not body_parts:
        result.warnings.append("No body docx parts found")
        return result

    parsed_parts = []  # (sort_key, part_name, sections, tables, figures)
    seq = ts_section_number.HeadingSequence()
    for part in body_parts:
        secs, tbls, figs = parse_part_elements(part, sid_prefix, result.warnings, seq=seq)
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


def to_output_dict(r: TSParseResult) -> dict:
    return {
        "spec_number": r.spec_number,
        "release": r.release,
        "specVersion": r.spec_version,
        "parts": r.parts,
        "parse_date": datetime.now().isoformat(),
        "stats": {
            "sections": len(r.sections),
            "tables": len(r.tables),
            "figures": len(r.figures),
            "void_sections": sum(1 for s in r.sections if s.is_void),
            "total_references": sum(len(s.references) for s in r.sections),
        },
        "sections": [
            {"sectionId": s.section_id, "sectionNumber": s.section_number,
             "sectionTitle": s.section_title, "level": s.level, "isVoid": s.is_void,
             "parentSectionId": s.parent_section_id, "childSectionIds": s.child_section_ids,
             "references": s.references}
            for s in r.sections
        ],
        "tables": [
            {"tableId": t.table_id, "tableNumber": t.table_number,
             "tableCaption": t.table_caption, "sectionId": t.section_id}
            for t in r.tables
        ],
        "figures": [
            {"figureId": f.figure_id, "figureNumber": f.figure_number,
             "figureCaption": f.figure_caption, "sectionId": f.section_id}
            for f in r.figures
        ],
        "warnings": r.warnings,
    }


# =============================================================================
# Main
# =============================================================================
def main() -> None:
    ap = argparse.ArgumentParser(description="release-aware TS DOCX 파서")
    ap.add_argument("--wg", default="RAN1", choices=[f"RAN{i}" for i in range(1, 6)])
    args = ap.parse_args()
    wg = args.wg

    wg_source = TS_DIR / wg / "source"
    out_dir = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print(f"Stage 2 (release-aware): TS DOCX Parser — {wg}")
    print("=" * 70)

    # 파싱 대상·본문이 없는 release·인용 범위는 5WG 공통 ts_release_slots로 결정한다.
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
    for release, rlist in sorted(by_release.items()):
        ids = {s.section_id for r in rlist for s in r.sections}
        for r in rlist:
            sid_prefix = f"{r.spec_number}-{r.release}-"
            # [n] → 문서 번호. `clause N of [n]` 꼴이 어느 문서를 가리키는지는 References 절이 정한다.
            bib = ts_citation.build_bibliography(
                [para for sec in r.sections if ts_citation.is_references_section(sec.section_title)
                 for para in sec._body_paragraphs])
            for s in r.sections:
                s.references = extract_references(s, sid_prefix, scope_specs, ids, bib)
            total_refs += sum(len(s.references) for s in r.sections)
    print(f"  Total references: {total_refs}")

    # -- Output: one file per (spec, release) --
    print("\n[Output] Saving release-keyed parsed data...")
    # JSON-LD 생성기가 건너뛴 release의 이전 결과를 읽지 않도록, 결과 게시와 함께 해당 파일을 제거한다.
    publications = [(out_dir / f"ts_{spec}_{release}.json", None)
                    for spec, release, _reason in skipped_pairs]
    for r in results:
        out_path = out_dir / f"ts_{r.spec_number}_{r.release}.json"
        publications.append((out_path, json.dumps(to_output_dict(r), ensure_ascii=False,
                                                 indent=2, allow_nan=False)))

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
                  "void_sections": tot_void, "references": total_refs, "warnings": tot_warn},
        "excluded_specs": [{"spec": s, "reason": rsn} for s, rsn in excluded_specs],
        "skipped_spec_releases": [
            {"spec": s, "release": rel, "reason": rsn}
            for s, rel, rsn in skipped_pairs
        ],
        "per_spec_release": {
            f"{r.spec_number}_{r.release}": {
                "version": r.spec_version, "parts": len(r.parts),
                "sections": len(r.sections), "tables": len(r.tables),
                "figures": len(r.figures), "warnings": len(r.warnings)}
            for r in results
        },
    }
    publications.append((out_dir / "parse_summary_release.json",
                         json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)))
    # release 갱신·건너뛴 release 제거·요약을 함께 게시하고 중단 시 이전 묶음을 복원한다.
    publish_text_set(publications)

    print("\n" + "=" * 70)
    print(f"  spec-releases: {len(results)} | specs: {len(scope_specs)}")
    print(f"  Sections: {tot_sec} | Tables: {tot_tbl} | Figures: {tot_fig} | "
          f"Void: {tot_void} | Refs: {total_refs} | Warnings: {tot_warn}")
    print("=" * 70)


if __name__ == "__main__":
    main()
