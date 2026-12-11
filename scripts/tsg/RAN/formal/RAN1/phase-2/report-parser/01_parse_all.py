#!/usr/bin/env python3
"""
Parse Final Reports with TOC-based agenda mapping.

Includes equation conversion, figure/chart/table extraction.

Usage:
  전체 파싱:  python 01_parse_all.py
  증분 파싱:  python 01_parse_all.py --meetings RAN1#123 RAN1#122b

Outputs:
- ontology/output/tsg/RAN/formal/parsed_reports/RAN1/*.json
- ontology/output/tsg/RAN/formal/parsed_reports/RAN1/_summary_report.json (전체 모드만)
- ontology/output/tsg/RAN/formal/figures/RAN1/RAN1_{num}/ (extracted images)
- ontology/output/tsg/RAN/formal/tables/RAN1/RAN1_{num}/ (HTML files)
- ontology/output/tsg/RAN/formal/charts/RAN1/RAN1_{num}/ (chart XML)
"""

import argparse
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from report_parser import ReportParser, parse_report, save_report


_CANONICAL_FN = None

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / 'scripts' / 'common'))
from common.atomic_io import write_json_atomic

INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN1" / "Final_Report"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN1"
EMBEDDED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal"


def get_all_reports() -> list[Path]:
    """Phase-10에서 준비한 Final Report DOCX 목록을 반환한다.

    이 단계는 python-docx가 읽는 `.docx` 파일을 선택한다. 매크로 문서의
    본문을 `.docx` 패키지로 준비하는 처리는 Phase-10 변환 단계가 담당한다.
    """
    return sorted(INPUT_DIR.glob("Final_Report_RAN1-*.docx"), key=lambda p: p.stem)


def parse_single_report(docx_path: Path) -> dict:
    """Parse a single report and return summary stats."""
    try:
        meeting_id = ReportParser._extract_meeting_id(docx_path)
        output_path = OUTPUT_DIR / f"{meeting_id.replace('#', '_')}.json"
        report = parse_report(docx_path, output_base=EMBEDDED_DIR,
                              output_path=output_path)

        # Count equations
        all_decisions = report.agreements + report.conclusions + report.working_assumptions
        with_equations = sum(1 for d in all_decisions if d.content_with_equations)

        return {
            "meeting_id": report.meeting_id,
            "status": "success",
            "toc_entries": len(report.toc_entries),
            "sections": len(report.sections),
            "agreements": len(report.agreements),
            "conclusions": len(report.conclusions),
            "working_assumptions": len(report.working_assumptions),
            "total_decisions": report.total_decisions,
            "session_notes": len(report.session_notes),
            "fl_summaries": len(report.fl_summaries),
            "moderator_summaries": len(report.moderator_summaries),
            "total_roles": report.total_roles,
            "figures": len(report.figures),
            "tables": len(report.tables),
            "charts": len(report.charts),
            "total_embedded": report.total_embedded,
            "with_equations": with_equations,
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


def _check_agenda_format(report) -> bool:
    """Check if all agenda items are in valid format (no H1-xxx)."""
    # 의제 번호 문법은 `common/agenda_number.py`에서 가져온다. 마지막 번호의 소문자 접미사
    # (`11.4.6a`)도 지원하므로 이 단계에서 더 좁은 정규식을 별도로 정의하지 않는다.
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


def _canonical_meeting_id(meeting_id: str) -> str:
    """회의 별칭을 Phase-1의 정규화 규칙으로 변환한다.

    Phase-1의 `meeting_id.py`를 한 번 불러와 함수를 재사용한다. 이 단계에서
    별도 규칙을 구현하지 않아 회의 선택과 Phase-1 식별자가 일치하게 한다.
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
    """요청 회의와 같은 정본 ID를 가진 보고서만 선택한다.

    요청 ID와 파일명에서 추출한 ID를 Phase-1 규칙으로 정규화한 뒤 정확히
    비교한다. 파일명 해석은 실제 파싱과 같은 `ReportParser._extract_meeting_id`를 쓴다.

    과거 입력 60건에서는 파일명 부분 문자열로 선택하던 방식 때문에 19개
    회의의 선택에 다른 회의 보고서도 포함됐다. 예를 들어 `RAN1#100`은
    `RAN1-100b`와 구분해야 하므로 부분 문자열 비교를 사용하지 않는다.
    """
    wanted = {_canonical_meeting_id(mid) for mid in meeting_ids}
    return [r for r in reports
            if _canonical_meeting_id(ReportParser._extract_meeting_id(r)) in wanted]


def main():
    """Main function to parse reports."""
    parser = argparse.ArgumentParser(description="Parse Final Reports")
    parser.add_argument(
        "--meetings", nargs="+", default=None,
        help="증분 모드: 파싱할 회의 ID (예: RAN1#123 RAN1#122b). "
             "미지정 시 전체 파싱.",
    )
    args = parser.parse_args()

    incremental = args.meetings is not None

    # Create output directories
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Get reports
    reports = get_all_reports()
    if not reports:
        print(f"[FAIL] 입력 보고서 0건: {INPUT_DIR}")
        sys.exit(2)
    if incremental:
        reports = _filter_reports(reports, args.meetings)
        present = {_canonical_meeting_id(ReportParser._extract_meeting_id(r)) for r in reports}
        missing = sorted({_canonical_meeting_id(mid) for mid in args.meetings} - present)
        if missing:
            # 요청 전체를 확인한 뒤 파싱한다. 일부만 성공하면 누락 회의가 다음 단계로 넘어간다.
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {missing}")
            print("       입력 디렉토리:", INPUT_DIR)
            print("       입력에 있는 보고서:",
                  ", ".join(r.stem for r in get_all_reports()[:8]), "...")
            sys.exit(2)
        print(f"증분 모드: {len(reports)}개 보고서 파싱 ({', '.join(args.meetings)})")
    else:
        print(f"Found {len(reports)} Final Reports")

    print(f"Output: {OUTPUT_DIR}")
    print(f"Embedded: {EMBEDDED_DIR}/{{figures,tables,charts}}/")

    # Parse reports (sequential for Pandoc equation conversion stability)
    results = []
    errors = []

    print("Parsing sequentially (equation + figure + table extraction)...")
    start_time = datetime.now()

    for i, docx_path in enumerate(reports, 1):
        result = parse_single_report(docx_path)
        results.append(result)

        if result["status"] == "success":
            eq_str = f", eq={result['with_equations']}" if result.get('with_equations') else ""
            emb_str = f", emb={result['total_embedded']}" if result.get('total_embedded') else ""
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"{result['total_decisions']} decisions, {result['total_roles']} roles"
                  f"{eq_str}{emb_str}")
        else:
            errors.append(result)
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: ERROR - {result.get('error', 'Unknown')}")

    elapsed = (datetime.now() - start_time).total_seconds()
    print(f"\nCompleted in {elapsed:.1f}s")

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
        "total_session_notes": sum(r["session_notes"] for r in success_results),
        "total_fl_summaries": sum(r["fl_summaries"] for r in success_results),
        "total_moderator_summaries": sum(r["moderator_summaries"] for r in success_results),
        "total_roles": sum(r["total_roles"] for r in success_results),
        "total_figures": sum(r.get("figures", 0) for r in success_results),
        "total_tables": sum(r.get("tables", 0) for r in success_results),
        "total_charts": sum(r.get("charts", 0) for r in success_results),
        "total_embedded": sum(r.get("total_embedded", 0) for r in success_results),
        "total_with_equations": sum(r.get("with_equations", 0) for r in success_results),
        "agenda_format_valid_count": sum(1 for r in success_results if r.get("agenda_format_valid", False)),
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
    print(f"  With equations: {totals['total_with_equations']}")
    print("Roles:")
    print(f"  Session Notes: {totals['total_session_notes']}")
    print(f"  FL Summaries: {totals['total_fl_summaries']}")
    print(f"  Moderator Summaries: {totals['total_moderator_summaries']}")
    print(f"  Total: {totals['total_roles']}")
    print("Embedded Content:")
    print(f"  Figures: {totals['total_figures']}")
    print(f"  Tables: {totals['total_tables']}")
    print(f"  Charts: {totals['total_charts']}")
    print(f"  Total: {totals['total_embedded']}")
    print(f"Agenda format valid: {totals['agenda_format_valid_count']}/{totals['total_meetings']}")
    if errors:
        print(f"Errors: {len(errors)}")
        for err in errors:
            print(f"  - {err['meeting_id']}: {err.get('error', 'Unknown')}")

    # Save summary report (전체 모드만 — 증분 모드에서는 부분 통계이므로 덮어쓰지 않음)
    if not incremental:
        summary = {
            "parsed_at": datetime.now().isoformat(),
            "version": "v3",
            "totals": totals,
            "results": results,
        }

        summary_path = OUTPUT_DIR / "_summary_report.json"
        write_json_atomic(summary_path, summary)

        print(f"\nSummary saved to {summary_path}")
    else:
        print("\n증분 모드: _summary_report.json 갱신 건너뜀 (전체 모드에서만 생성)")

    if errors:
        # 실패한 회의는 예전 parsed JSON 이 그대로 남아 있어, 0 으로 끝나면 다음 단계가 그것을 적재한다
        sys.exit(1)


if __name__ == "__main__":
    main()
