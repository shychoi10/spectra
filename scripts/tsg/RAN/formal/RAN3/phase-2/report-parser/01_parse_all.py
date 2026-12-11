#!/usr/bin/env python3
"""
Parse RAN3 Final Reports — Orchestrator

Spec: tdoc_ontology_specs(Final_report).md §4

Parses every RAN3 Final Report in the input directory (bis 포함) and generates:
- Parsed JSON: ontology/output/tsg/RAN/formal/parsed_reports/RAN3/*.json
- Table HTML: ontology/output/tsg/RAN/formal/tables/RAN3/RAN3_{num}/*.html
- Figure files: ontology/output/tsg/RAN/formal/figures/RAN3/RAN3_{num}/FIG-{num}-{seq}.*
- JSON-LD: ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/*.jsonld

Usage:
  python 01_parse_all.py
  python 01_parse_all.py --meetings RAN3#132 RAN3#101bis
"""

import argparse
import json
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from report_parser import ReportParser, parse_report, save_report

_CANONICAL_FN = None

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from decision_disposition import generate_for_wg
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN3" / "Final_Report"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN3"
TABLE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "tables" / "RAN3"
FIGURE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "figures" / "RAN3"
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN3"


def get_all_reports() -> list[Path]:
    """Get all RAN3 Final Report files."""
    files = list(INPUT_DIR.glob("Final_Report_RAN3-*.docx"))
    return sorted(files, key=lambda p: p.stem)


def parse_single_report(docx_path: Path) -> dict:
    """Parse a single report and return summary stats."""
    try:
        meeting_id = ReportParser._extract_meeting_id(docx_path)
        output_path = OUTPUT_DIR / f"{meeting_id.replace('#', '_')}.json"
        report = parse_report(docx_path, meeting_id=meeting_id, output_base=TABLE_DIR,
                              figure_base=FIGURE_DIR, output_path=output_path)

        return {
            "meeting_id": report.meeting_id,
            "status": "success",
            "toc_entries": len(report.toc_entries),
            "sections": len(report.sections),
            "agreements": len(report.agreements),
            "conclusions": len(report.conclusions),
            "working_assumptions": len(report.working_assumptions),
            "total_decisions": report.total_decisions,
            "summaries": len(report.summaries),
            "tables": len(report.tables),
            "figures": len(report.figures),
            "agenda_format_valid": _check_agenda_format(report),
        }
    except Exception as e:
        import traceback
        return {
            "meeting_id": docx_path.stem,
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
        }


def _embedded_blocks(objs: list[dict], id_key: str) -> list[tuple[int, str]]:
    """회의의 표 · 그림을 (본문 블록 번호, ID) 목록으로 모은다.

    블록 번호는 각 객체의 `paragraph_index`(`docx_text.iter_blocks` 번호, 셀 안 그림은 해당 표의 블록 번호)이며,
    결정의 `body_blocks`와 같은 블록 목록을 기준으로 한다. 블록 번호가 없는 객체는 결정에 연결하지 않는다.
    """
    return sorted((o["paragraph_index"], o[id_key]) for o in objs if o.get("paragraph_index") is not None)


def _embedded_in_decision(d: dict, blocks: list[tuple[int, str]], uri_prefix: str) -> list[str]:
    """결정 본문 블록 범위(`body_blocks`, [시작, 끝)) 안에 놓인 객체의 URI 를 블록 번호 차례로 돌려준다.

    hasTable 연결은 결정 본문에 적힌 표 번호가 아니라 회의록의 블록 위치로 정한다.
    표 번호는 다른 문서를 참조하거나 회의록 안에서 반복될 수 있으므로 객체의 위치 판정에 사용하지 않는다.
    번호가 없는 표도 해당 결정의 블록 범위에 있으면 연결한다.

    `body_blocks` 필드가 없는 이전 parsed JSON은 객체의 본문 위치를 확인할 수 없어
    오류로 거절하며 해당 회의를 다시 파싱해야 한다. 값이 null이면(본문 블록 정보를
    만들지 못한 문서) 객체를 연결하지 않는다. 표 번호 대조로 대신 연결하지 않는다.
    """
    if "body_blocks" not in d:
        raise ValueError(
            f"{d['decision_id']}: parsed JSON 에 body_blocks 칸이 없다: 이 회의를 다시 파싱해야 한다")
    span = d["body_blocks"]
    if span is None:
        return []
    start, end = span
    return [f"{uri_prefix}{oid}" for block, oid in blocks if start <= block < end]


def _check_agenda_format(report) -> bool:
    """Check if all agenda items are in valid format."""
    # 의제 번호는 `common/agenda_number.py`의 공용 문법으로 검사한다.
    # 마지막 숫자 뒤에 소문자가 붙는 번호(`11.4.6a`)도 허용하므로 별도의 제한된 패턴을 두지 않는다.
    import re
    common = str(Path(__file__).resolve().parents[3] / "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from agenda_number import NUMBER
    valid_pattern = re.compile(rf'^{NUMBER}$|^UNKNOWN$')
    for d in report.agreements + report.conclusions + report.working_assumptions:
        if not valid_pattern.match(d.agenda_item):
            return False
    return True


def generate_jsonld() -> None:
    """Generate JSON-LD files from parsed reports.

    Spec §5: JSON-LD 형식
    - resolutions_agreements.jsonld
    - resolutions_conclusions.jsonld
    - resolutions_working_assumptions.jsonld
    - tables.jsonld
    - summaries.jsonld
    - figures.jsonld: RAN1 Figure와 같은 필드(figureId · containedIn · caption · filePath · figureNumber)
    """
    generate_for_wg("RAN3", INSTANCES_DIR)
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    # Collect all parsed data
    all_agreements = []
    all_conclusions = []
    all_working_assumptions = []
    all_summaries = []
    all_tables = []
    all_figures = []

    # JSON-LD는 parsed_reports 전체로 생성한다. 증분 실행도 선택 회의의 파싱만 갱신한 뒤
    # 기존 회의를 포함한 모든 파싱 결과를 읽는다. 선택 회의만 JSON-LD에 넣으면
    # 01_load_decisions.cleanup_stale_nodes가 나머지 회의의 노드를 삭제할 수 있다.
    for json_path in sorted(OUTPUT_DIR.glob("RAN3_*.json")):
        meeting_id = json_path.stem.replace("_", "#", 1)

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        meeting_num = meeting_id.replace("RAN3#", "")
        # Spec §4.1: madeAt → tdoc:meeting/RAN3_{num}
        meeting_uri = f"tdoc:meeting/RAN3_{meeting_num}"

        # (parsed 결정, Resolution 엔트리) 를 이 미팅에 한정해 수집 (hasTable 연결 시 사용)
        meeting_resolutions: list[tuple[dict, dict]] = []

        # Agreements
        for d in data.get("agreements", []):
            entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "Agreement")
            if d.get("has_ffs"):
                entry["hasFFS"] = True
            if d.get("has_tbd"):
                entry["hasTBD"] = True
            all_agreements.append(entry)
            meeting_resolutions.append((d, entry))

        # Conclusions
        for d in data.get("conclusions", []):
            entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "Conclusion")
            if d.get("has_consensus") is not None:
                entry["hasConsensus"] = d["has_consensus"]
            all_conclusions.append(entry)
            meeting_resolutions.append((d, entry))

        # Working Assumptions
        for d in data.get("working_assumptions", []):
            entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "WorkingAssumption")
            all_working_assumptions.append(entry)
            meeting_resolutions.append((d, entry))

        # hasTable: 결정 본문 블록 범위 안에 놓인 이 회의의 표(`_embedded_in_decision`)
        table_blocks = _embedded_blocks(data.get("tables", []), "table_id")
        for d, entry in meeting_resolutions:
            matched_tables = _embedded_in_decision(d, table_blocks, "tdoc:table/")
            if matched_tables:
                entry["hasTable"] = matched_tables

        # hasFigure: 결정 본문 블록 범위 안에 놓인 이 회의의 그림: RAN1 hasFigure 와 같은 위치 규칙
        figure_blocks = _embedded_blocks(data.get("figures", []), "figure_id")
        for d, entry in meeting_resolutions:
            matched_figures = _embedded_in_decision(d, figure_blocks, "tdoc:figure/")
            if matched_figures:
                entry["hasFigure"] = matched_figures

        # Summaries (Moderator) — Spec §4.5
        for s in data.get("summaries", []):
            sum_entry = {
                "@id": f"tdoc:summary/{s['summary_id']}",
                "@type": ["Tdoc", "Summary"],
                "summaryType": s.get("summary_type", "Moderator"),
                "belongsTo": f"tdoc:agenda/{_agenda_meeting_part(meeting_num)}-{s['agenda_item']}",
                "presentedAt": meeting_uri,
            }
            if s.get("moderator_company"):
                sum_entry["moderatedBy"] = f"tdoc:company/{s['moderator_company']}"
            all_summaries.append(sum_entry)

        # Tables
        for t in data.get("tables", []):
            tbl_entry = {
                "@id": f"tdoc:table/{t['table_id']}",
                "@type": "Table",
                "tableId": t["table_id"],
                "containedIn": meeting_uri,
                "filePath": t.get("file_path", ""),
            }
            if t.get("caption"):
                tbl_entry["caption"] = t["caption"]
            if t.get("table_number"):
                tbl_entry["tableNumber"] = t["table_number"]
            all_tables.append(tbl_entry)

        # Figures
        for fig in data.get("figures", []):
            fig_entry = {
                "@id": f"tdoc:figure/{fig['figure_id']}",
                "@type": "Figure",
                "figureId": fig["figure_id"],
                "containedIn": meeting_uri,
            }
            if fig.get("caption"):
                fig_entry["caption"] = fig["caption"]
            if fig.get("file_path"):
                fig_entry["filePath"] = fig["file_path"]
            if fig.get("more_file_paths"):
                fig_entry["moreFilePaths"] = list(fig["more_file_paths"])
            if fig.get("figure_number"):
                fig_entry["figureNumber"] = fig["figure_number"]
            all_figures.append(fig_entry)

    # Build JSON-LD context
    context = {
        "@vocab": "https://w3id.org/spectra#",
        "tdoc": "https://w3id.org/spectra#",
        "xsd": "http://www.w3.org/2001/XMLSchema#",
        "meeting": {"@id": "tdoc:meeting", "@type": "@id"},
        "agenda": {"@id": "tdoc:agenda", "@type": "@id"},
        "references": {"@id": "tdoc:references", "@type": "@id"},
        "resolutionBelongsTo": {"@id": "tdoc:resolutionBelongsTo", "@type": "@id"},
        "madeAt": {"@id": "tdoc:madeAt", "@type": "@id"},
        "hasTable": {"@id": "tdoc:hasTable", "@type": "@id"},
        "hasFigure": {"@id": "tdoc:hasFigure", "@type": "@id"},
        "containedIn": {"@id": "tdoc:containedIn", "@type": "@id"},
        "moderatedBy": {"@id": "tdoc:moderatedBy", "@type": "@id"},
    }

    # Save JSON-LD files
    _save_jsonld(INSTANCES_DIR / "resolutions_agreements.jsonld", context, all_agreements)
    _save_jsonld(INSTANCES_DIR / "resolutions_conclusions.jsonld", context, all_conclusions)
    _save_jsonld(INSTANCES_DIR / "resolutions_working_assumptions.jsonld", context, all_working_assumptions)
    _save_jsonld(INSTANCES_DIR / "summaries.jsonld", context, all_summaries)
    _save_jsonld(INSTANCES_DIR / "tables.jsonld", context, all_tables)
    _save_jsonld(INSTANCES_DIR / "figures.jsonld", context, all_figures)

    print("\nJSON-LD generated:")
    print(f"  Agreements: {len(all_agreements)}")
    print(f"  Conclusions: {len(all_conclusions)}")
    print(f"  Working Assumptions: {len(all_working_assumptions)}")
    print(f"  Summaries (Moderator): {len(all_summaries)}")
    print(f"  Tables: {len(all_tables)}")
    print(f"  Figures: {len(all_figures)}")
    print(f"  Output: {INSTANCES_DIR}")


def _agenda_meeting_part(meeting_num: str) -> str:
    """의제 URI의 회의 부분에서 `-e`/`_e` 접미사를 제거한다(RAN3 전용).

    Phase-1 `jsonld/02_reference_classes.py`의 `_agenda_meeting_part`와 같은 규칙이다.
    AgendaItem의 복합키는 접미사를 제외하므로 이 의제를 참조하는 URI도 이에 맞춘다.
    회의 자체를 참조하는 `madeAt` URI는 개최 형식 구분을 위해 접미사를 유지한다.

    의제 URI에 `-e`가 남으면 적재기가 회의와 의제 번호를 분리할 때 `e-5.1`을
    의제 번호로 읽어 기존 AgendaItem과 연결하지 못할 수 있다.
    """
    if meeting_num.endswith("-e") or meeting_num.endswith("_e"):
        return meeting_num[:-2]
    return meeting_num


def _build_resolution_jsonld(
    d: dict, meeting_uri: str, meeting_num: str, res_type: str
) -> dict:
    """Build JSON-LD entry for a resolution."""
    rid = d["decision_id"]
    agenda = d["agenda_item"]

    entry = {
        "@id": f"tdoc:resolution/{rid}",
        "@type": ["Resolution", res_type],
        "resolutionId": rid,
        "content": d["content"],
        "resolutionBelongsTo": f"tdoc:agenda/{_agenda_meeting_part(meeting_num)}-{agenda}",
        "madeAt": meeting_uri,
        "sequence": d["sequence"],
    }

    # Optional fields
    if d.get("session_context"):
        entry["sessionContext"] = d["session_context"]
    if d.get("note"):
        entry["note"] = d["note"]

    # References — Spec §4.1: R3-\d{6} 패턴
    refs = d.get("referenced_tdocs", [])
    if refs:
        entry["references"] = [f"tdoc:{ref}" for ref in refs]

    return entry


def _save_jsonld(path: Path, context: dict, graph: list) -> None:
    data = {"@context": context, "@graph": graph}
    serialized = json.dumps(canonical_document(data, wg='RAN3'), ensure_ascii=False, indent=2)
    write_text_atomic(path, serialized)


def _canonical_meeting_id(meeting_id: str) -> str:
    """Phase-1 `meeting_id.py`의 공용 함수로 회의 ID를 정규화한다.

    보고서 선택과 Phase-1에서 같은 정규화 규칙을 사용하도록 함수를 한 번 불러와
    재사용한다. 이 파일에서 별도의 정규화 규칙을 정의하지 않는다.
    """
    global _CANONICAL_FN
    if _CANONICAL_FN is None:
        import importlib.util
        src = Path(__file__).resolve().parents[2] / "phase-1" / "jsonld" / "meeting_id.py"
        spec = importlib.util.spec_from_file_location("_p1_meeting_id", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CANONICAL_FN = mod.canonical_meeting_id
    return _CANONICAL_FN(meeting_id)


def _filter_reports(reports: list[Path], meeting_ids: list[str]) -> list[Path]:
    """요청 ID와 파일명에서 추출한 회의 ID를 정규화한 뒤 정확히 일치하는 보고서를 고른다.

    파일명의 회의 ID는 실제 파싱에서도 사용하는 `ReportParser._extract_meeting_id`로
    읽고, 양쪽 ID를 Phase-1의 공용 함수로 정규화한다.

    과거 문자열 포함 방식의 점검에서는 입력 51건 중 8개 회의를 선택하지 못했다.
    예를 들어 `RAN3#121bis`를 `Final_Report_RAN3-121-bis`와 연결하지 못했다.
    반대로 12개 회의는 선택 범위가 넓어졌으며, `RAN3#101`에 대해 일반 회의와
    `Final_Report_RAN3-101Bis`를 함께 선택하는 경우가 이에 해당했다.
    """
    wanted = {_canonical_meeting_id(mid) for mid in meeting_ids}
    return [r for r in reports
            if _canonical_meeting_id(ReportParser._extract_meeting_id(r)) in wanted]


def main():
    parser = argparse.ArgumentParser(description="Parse RAN3 Final Reports")
    parser.add_argument(
        "--meetings", nargs="+", default=None,
        help="증분 모드: 파싱할 회의 ID (예: RAN3#132 RAN3#101bis)",
    )
    args = parser.parse_args()

    incremental = args.meetings is not None

    reports = get_all_reports()
    if not reports:
        print(f"[FAIL] 입력 보고서 0건: {INPUT_DIR}")
        sys.exit(2)
    if incremental:
        available = {_canonical_meeting_id(ReportParser._extract_meeting_id(path)) for path in reports}
        missing = [meeting for meeting in args.meetings
                   if _canonical_meeting_id(meeting) not in available]
        if missing:
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {missing}")
            sys.exit(2)
        reports = _filter_reports(reports, args.meetings)
        if not reports:
            # 지정 회의에 해당하는 입력을 선택하지 못했으므로 미검증 상태로 종료한다.
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {args.meetings}")
            print("       입력 디렉토리:", INPUT_DIR)
            print("       입력에 있는 보고서:",
                  ", ".join(r.stem for r in get_all_reports()[:8]), "...")
            sys.exit(2)
        print(f"증분 모드: {len(reports)}개 보고서 파싱")
    else:
        print(f"Found {len(reports)} RAN3 Final Reports")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # 표 출력 디렉터리(TABLE_DIR)는 table_extractor가 표 파일을 저장할 때 생성한다.
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Output: {OUTPUT_DIR}")
    print(f"Tables: {TABLE_DIR}")
    print(f"Figures: {FIGURE_DIR}")

    # Parse reports sequentially
    results = []
    errors = []

    print("Parsing...")
    start_time = datetime.now()

    for i, docx_path in enumerate(reports, 1):
        result = parse_single_report(docx_path)
        results.append(result)

        if result["status"] == "success":
            tbl_str = f", tbl={result['tables']}" if result.get('tables') else ""
            tbl_str += f", fig={result['figures']}" if result.get('figures') else ""
            sum_str = f", mod={result['summaries']}" if result.get('summaries') else ""
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"{result['total_decisions']} decisions{sum_str}{tbl_str}")
        else:
            errors.append(result)
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"ERROR - {result.get('error', 'Unknown')}")

    elapsed = (datetime.now() - start_time).total_seconds()
    print(f"\nParsing completed in {elapsed:.1f}s")

    # 실패한 회의가 있으면 JSON-LD 를 만들지 않는다. 그 회의의 예전 parsed JSON 이 남아 있어
    # 새 결과와 섞인 JSON-LD 가 만들어지고, 다음 단계가 그것을 적재한다.
    if errors:
        print(f"[FAIL] 파싱 실패 {len(errors)}건 — JSON-LD 생성 전에 중단합니다")
        for err in errors:
            print(f"  - {err['meeting_id']}: {err.get('error', 'Unknown')}")
        sys.exit(1)

    # Generate JSON-LD
    generate_jsonld()

    # Calculate totals
    success_results = [r for r in results if r["status"] == "success"]

    totals = {
        "total_meetings": len(success_results),
        "total_toc_entries": sum(r["toc_entries"] for r in success_results),
        "total_sections": sum(r["sections"] for r in success_results),
        "total_agreements": sum(r["agreements"] for r in success_results),
        "total_conclusions": sum(r["conclusions"] for r in success_results),
        "total_working_assumptions": sum(r["working_assumptions"] for r in success_results),
        "total_decisions": sum(r["total_decisions"] for r in success_results),
        "total_summaries": sum(r.get("summaries", 0) for r in success_results),
        "total_tables": sum(r.get("tables", 0) for r in success_results),
        "total_figures": sum(r.get("figures", 0) for r in success_results),
        "agenda_format_valid_count": sum(1 for r in success_results if r.get("agenda_format_valid")),
        "errors": len(errors),
    }

    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"Meetings parsed: {totals['total_meetings']}")
    print(f"  TOC entries: {totals['total_toc_entries']}")
    print(f"  Sections: {totals['total_sections']}")
    print("Decisions:")
    print(f"  Agreements: {totals['total_agreements']}")
    print(f"  Conclusions: {totals['total_conclusions']}")
    print(f"  Working Assumptions: {totals['total_working_assumptions']}")
    print(f"  Total: {totals['total_decisions']}")
    print(f"Summaries (Moderator): {totals['total_summaries']}")
    print(f"Tables: {totals['total_tables']}")
    print(f"Figures: {totals['total_figures']}")
    print(f"Agenda format valid: {totals['agenda_format_valid_count']}/{totals['total_meetings']}")
    if errors:
        print(f"Errors: {len(errors)}")
        for err in errors:
            print(f"  - {err['meeting_id']}: {err.get('error', 'Unknown')}")

    # Save summary report
    if not incremental:
        summary = {
            "parsed_at": datetime.now().isoformat(),
            "version": "v1",
            "wg": "RAN3",
            "totals": totals,
            "results": results,
        }
        summary_path = OUTPUT_DIR / "_summary_report.json"
        write_text_atomic(summary_path, json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"\nSummary saved to {summary_path}")

    if errors:
        # 실패한 회의는 예전 parsed JSON 이 그대로 남아 있어, 0 으로 끝나면 다음 단계가 그것을 적재한다
        sys.exit(1)


if __name__ == "__main__":
    main()
