#!/usr/bin/env python3
"""
Parse RAN2 Final Reports — Orchestrator

Spec: tdoc_ontology_specs(Final_report).md §4

Parses every RAN2 Final Report in the input directory (bis 포함) and generates:
- Parsed JSON: ontology/output/tsg/RAN/formal/parsed_reports/RAN2/*.json
- Table HTML: ontology/output/tsg/RAN/formal/tables/RAN2/RAN2_{num}/*.html
- Figure image: ontology/output/tsg/RAN/formal/figures/RAN2/RAN2_{num}/*
- JSON-LD: ontology/output/tsg/RAN/formal/instances/phase-2/RAN2/*.jsonld

Usage:
  python 01_parse_all.py
  python 01_parse_all.py --meetings RAN2#132 RAN2#101bis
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
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN2" / "Final_Report"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN2"
TABLE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "tables" / "RAN2"
EMBEDDED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal"  # figures, tables, charts 공통 상위
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN2"


def get_all_reports() -> list[Path]:
    """Get all RAN2 Final Report files."""
    files = list(INPUT_DIR.glob("Final_Report_RAN2-*.docx"))
    return sorted(files, key=lambda p: p.stem)


def parse_single_report(docx_path: Path) -> dict:
    """Parse a single report and return summary stats."""
    try:
        meeting_id = ReportParser._extract_meeting_id(docx_path)
        output_path = OUTPUT_DIR / f"{meeting_id.replace('#', '_')}.json"
        report = parse_report(docx_path, meeting_id=meeting_id,
                              output_base=EMBEDDED_DIR, output_path=output_path)

        return {
            "meeting_id": report.meeting_id,
            "status": "success",
            "toc_entries": len(report.toc_entries),
            "sections": len(report.sections),
            "agreements": len(report.agreements),
            "conclusions": len(report.conclusions),
            "working_assumptions": len(report.working_assumptions),
            "total_decisions": report.total_decisions,
            "figures": len(report.figures),
            "tables": len(report.tables),
            "table_equations": sum(len(t.equations) for t in report.tables),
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
    """회의의 표·그림을 (본문 블록 번호, ID) 목록으로 모은다.

    블록 번호는 각 객체의 `paragraph_index`(`docx_text.iter_blocks` 번호, 칸 안 그림은 그 표의 블록 번호)이고,
    결정의 `body_blocks` 와 같은 좌표다. 블록 번호를 모르는 객체는 어느 결정에도 잇지 않는다.
    """
    return sorted((o["paragraph_index"], o[id_key]) for o in objs if o.get("paragraph_index") is not None)


def _embedded_in_decision(d: dict, blocks: list[tuple[int, str]], uri_prefix: str) -> list[str]:
    """결정 본문 블록 범위(`body_blocks`, [시작, 끝)) 안에 놓인 객체의 URI 를 블록 번호 차례로 돌려준다.

    hasTable · hasFigure는 회의록에서 결정 본문에 포함된 표·그림만 연결한다.
    본문의 표·그림 번호는 다른 문서를 참조하거나 같은 회의록에서 반복될 수 있으므로,
    연결 판정에는 캡션 번호 대신 본문 블록 위치를 사용한다.

    `body_blocks` 필드가 없는 과거 파싱 결과는 위치를 판정할 수 없어 거절한다.
    해당 회의를 다시 파싱해야 한다. 값이 null이면 본문 블록 목록을 만들지 못한
    문서이므로 표·그림을 연결하지 않는다.
    """
    if "body_blocks" not in d:
        raise ValueError(
            f"{d['decision_id']}: parsed JSON 에 body_blocks 칸이 없다 — 이 회의를 다시 파싱해야 한다")
    span = d["body_blocks"]
    if span is None:
        return []
    start, end = span
    return [f"{uri_prefix}{oid}" for block, oid in blocks if start <= block < end]


def _check_agenda_format(report) -> bool:
    """Check if all agenda items are in valid format."""
    # 의제 번호는 공용 agenda_number.NUMBER로 검사한다. 끝부분에 소문자가 붙은
    # 번호도 허용하며, 파서와 다른 별도 정규식을 사용하지 않는다.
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
    - figures.jsonld
    - tables.jsonld
    """
    generate_for_wg("RAN2", INSTANCES_DIR)
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    # Collect all parsed data
    all_agreements = []
    all_conclusions = []
    all_working_assumptions = []
    all_figures = []
    all_tables = []

    # 산출물은 parsed_reports 전체의 함수다. 증분 실행이 자기 범위만 적어 넣으면
    # 신원으로 정리하는 적재기(01_load_decisions.cleanup_stale_nodes)가 나머지 회의를
    # 지운다 — 파싱 범위와 무관하게 디스크에 있는 파싱 결과를 전부 읽는다.
    for json_path in sorted(OUTPUT_DIR.glob("RAN2_*.json")):
        meeting_id = json_path.stem.replace("_", "#", 1)

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        meeting_num = meeting_id.replace("RAN2#", "")
        # Spec Step 7 §4.1 · step2_neo4j.md 'Meeting ID 형식': madeAt → tdoc:meeting/RAN2_{num}
        meeting_uri = f"tdoc:meeting/RAN2_{meeting_num}"

        # hasTable · hasFigure: 결정 본문 블록 범위 안에 놓인 이 회의의 표 · 그림(`_embedded_in_decision`)
        table_blocks = _embedded_blocks(data.get("tables", []), "table_id")
        figure_blocks = _embedded_blocks(data.get("figures", []), "figure_id")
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

        for d, entry in meeting_resolutions:
            matched_tables = _embedded_in_decision(d, table_blocks, "tdoc:table/")
            if matched_tables:
                entry["hasTable"] = matched_tables
            matched_figures = _embedded_in_decision(d, figure_blocks, "tdoc:figure/")
            if matched_figures:
                entry["hasFigure"] = matched_figures

        # Figures
        for fg in data.get("figures", []):
            fig_entry = {
                "@id": f"tdoc:figure/{fg['figure_id']}",
                "@type": "Figure",
                "figureId": fg["figure_id"],
                "containedIn": meeting_uri,
            }
            if fg.get("caption"):
                fig_entry["caption"] = fg["caption"]
            if fg.get("file_path"):
                fig_entry["filePath"] = fg["file_path"]
            if fg.get("more_file_paths"):
                fig_entry["moreFilePaths"] = list(fg["more_file_paths"])
            if fg.get("figure_number"):
                fig_entry["figureNumber"] = fg["figure_number"]
            all_figures.append(fig_entry)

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
            if t.get("equations"):
                tbl_entry["equations"] = t["equations"]
            all_tables.append(tbl_entry)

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
        "hasFigure": {"@id": "tdoc:hasFigure", "@type": "@id"},
        "hasTable": {"@id": "tdoc:hasTable", "@type": "@id"},
        "containedIn": {"@id": "tdoc:containedIn", "@type": "@id"},
        # 결정 본문의 수식(OMML · 수식 OLE 개체 글)을 넣은 글
        "contentWithEquations": {"@id": "tdoc:contentWithEquations"},
    }

    # Save JSON-LD files
    _save_jsonld(INSTANCES_DIR / "resolutions_agreements.jsonld", context, all_agreements)
    _save_jsonld(INSTANCES_DIR / "resolutions_conclusions.jsonld", context, all_conclusions)
    _save_jsonld(INSTANCES_DIR / "resolutions_working_assumptions.jsonld", context, all_working_assumptions)
    _save_jsonld(INSTANCES_DIR / "figures.jsonld", context, all_figures)
    _save_jsonld(INSTANCES_DIR / "tables.jsonld", context, all_tables)

    print("\nJSON-LD generated:")
    print(f"  Agreements: {len(all_agreements)}")
    print(f"  Conclusions: {len(all_conclusions)}")
    print(f"  Working Assumptions: {len(all_working_assumptions)}")
    print(f"  Figures: {len(all_figures)}")
    print(f"  Tables: {len(all_tables)}")
    print(f"  Output: {INSTANCES_DIR}")


def _agenda_meeting_part(meeting_num: str) -> str:
    """의제 URI의 회의 번호에서 전자회의 접미사를 제거한다(RAN2 전용).

    Phase-1 `_agenda_meeting_part`와 같은 규칙으로 끝의 `-e` 또는 `_e`를 제거해
    기존 AgendaItem을 참조한다. Meeting 자체를 가리키는 madeAt은 개최 형식을
    보존하므로 변경하지 않는다.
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

    # Optional fields — contentWithEquations 는 수식이 든 Resolution 에만
    if d.get("content_with_equations"):
        entry["contentWithEquations"] = d["content_with_equations"]
    if d.get("session_context"):
        entry["sessionContext"] = d["session_context"]
    if d.get("note"):
        entry["note"] = d["note"]

    # References — Spec §4.1: R2-\d{7} 패턴
    refs = d.get("referenced_tdocs", [])
    if refs:
        entry["references"] = [f"tdoc:{ref}" for ref in refs]

    return entry


def _save_jsonld(path: Path, context: dict, graph: list) -> None:
    data = {"@context": context, "@graph": graph}
    serialized = json.dumps(canonical_document(data, wg='RAN2'), ensure_ascii=False, indent=2)
    write_text_atomic(path, serialized)


def _canonical_meeting_id(meeting_id: str) -> str:
    """Phase-1의 canonical_meeting_id를 호출해 회의 ID를 정규화한다.

    정규화 함수를 처음 호출할 때 불러와 재사용하며, 별도 변환 규칙을 정의하지 않는다.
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
    """파일명과 요청 ID를 같은 규칙으로 정규화해 해당 회의의 보고서만 선택한다.

    파일명의 회의 ID는 ReportParser._extract_meeting_id로 읽고, 요청 ID와 함께
    Phase-1의 canonical_meeting_id로 정규화한 뒤 완전 일치로 비교한다.
    따라서 일반 회의를 선택했을 때 번호가 같은 bis 회의가 함께 선택되지 않는다.

    이전 부분 문자열 방식의 58개 입력 검사에서는 18개 회의가 요청하지 않은
    보고서까지 선택했다. 이 수치는 당시 입력의 관측값이다.
    """
    wanted = {_canonical_meeting_id(mid) for mid in meeting_ids}
    return [r for r in reports
            if _canonical_meeting_id(ReportParser._extract_meeting_id(r)) in wanted]


def main():
    parser = argparse.ArgumentParser(description="Parse RAN2 Final Reports")
    parser.add_argument(
        "--meetings", nargs="+", default=None,
        help="증분 모드: 파싱할 회의 ID (예: RAN2#132 RAN2#101bis)",
    )
    args = parser.parse_args()

    incremental = args.meetings is not None

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # TABLE_DIR은 실제 표 파일을 저장할 때 table_extractor가 생성한다.
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    reports = get_all_reports()
    if not reports:
        print(f"[FAIL] 입력 보고서 0건: {INPUT_DIR}")
        sys.exit(2)
    if incremental:
        reports = _filter_reports(reports, args.meetings)
        present = {_canonical_meeting_id(ReportParser._extract_meeting_id(r)) for r in reports}
        missing = sorted({_canonical_meeting_id(mid) for mid in args.meetings} - present)
        if missing:
            # Check every requested meeting before parsing the first one.
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {missing}")
            print("       입력 디렉토리:", INPUT_DIR)
            print("       입력에 있는 보고서:",
                  ", ".join(r.stem for r in get_all_reports()[:8]), "...")
            sys.exit(2)
        print(f"증분 모드: {len(reports)}개 보고서 파싱")
    else:
        print(f"Found {len(reports)} RAN2 Final Reports")

    print(f"Output: {OUTPUT_DIR}")
    print(f"Tables: {TABLE_DIR}")

    # Parse reports sequentially
    results = []
    errors = []

    print("Parsing...")
    start_time = datetime.now()

    for i, docx_path in enumerate(reports, 1):
        result = parse_single_report(docx_path)
        results.append(result)

        if result["status"] == "success":
            fig_str = f", fig={result['figures']}" if result.get('figures') else ""
            tbl_str = f", tbl={result['tables']}" if result.get('tables') else ""
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"{result['total_decisions']} decisions{fig_str}{tbl_str}")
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
        "total_figures": sum(r.get("figures", 0) for r in success_results),
        "total_tables": sum(r.get("tables", 0) for r in success_results),
        "total_table_equations": sum(r.get("table_equations", 0) for r in success_results),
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
    print(f"Figures: {totals['total_figures']}")
    print(f"Tables: {totals['total_tables']} (equations: {totals['total_table_equations']})")
    print(f"Agenda format valid: {totals['agenda_format_valid_count']}/{totals['total_meetings']}")

    # Save summary report
    if not incremental:
        summary = {
            "parsed_at": datetime.now().isoformat(),
            "version": "v1",
            "wg": "RAN2",
            "totals": totals,
            "results": results,
        }
        summary_path = OUTPUT_DIR / "_summary_report.json"
        write_text_atomic(summary_path, json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"\nSummary saved to {summary_path}")

if __name__ == "__main__":
    main()
