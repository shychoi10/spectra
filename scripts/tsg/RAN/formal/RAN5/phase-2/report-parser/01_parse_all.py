#!/usr/bin/env python3
"""
Parse RAN5 Final Reports — Orchestrator

Spec: docs/tsg/RAN/formal/RAN5/phase-2/design-spec/tdoc_ontology_specs(Final_report).md Step 7 §4

Parses every RAN5 Final Report in the input directory and generates:
- Parsed JSON: ontology/output/tsg/RAN/formal/parsed_reports/RAN5/*.json
- Table HTML: ontology/output/tsg/RAN/formal/tables/RAN5/RAN5_{num}/*.html
- Figure files: ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{num}/FIG-{num}-{seq}.*
- JSON-LD: ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/*.jsonld

RAN4 대비 차이:
- Conclusion만 추출 (Agreement/WA 제외)
- Discussion 텍스트 추출 (RAN5 고유) → discussions.jsonld
- TDoc 패턴: R5-\\d{6} (6자리)
- bis 미팅 없음, 빈 파일 없음

Usage:
  python 01_parse_all.py
  python 01_parse_all.py --meetings RAN5#98 RAN5#100
"""

import argparse
import json
import re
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
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN5" / "Final_Report"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN5"
TABLE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "tables" / "RAN5"
FIGURE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "figures" / "RAN5"
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN5"

# RAN5: 빈 파일 없음, 스킵 대상 없음


def get_all_reports() -> list[Path]:
    """Get all RAN5 Final Report files."""
    files = list(INPUT_DIR.glob("Final_Report_RAN5-*.docx"))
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
            "conclusions": len(report.conclusions),
            "total_decisions": report.total_decisions,
            "discussions": len(report.discussions),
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

    블록 번호는 각 객체의 `paragraph_index`(`docx_text.iter_blocks` 번호, 칸 안 그림은 그 표의 블록 번호)이고,
    결정의 `body_blocks` 와 같은 좌표다. 블록 번호를 모르는 객체는 어느 결정에도 잇지 않는다.
    """
    return sorted((o["paragraph_index"], o[id_key]) for o in objs if o.get("paragraph_index") is not None)


def _embedded_in_decision(d: dict, blocks: list[tuple[int, str]], uri_prefix: str) -> list[str]:
    """결정 본문 블록 범위(`body_blocks`, [시작, 끝)) 안에 놓인 객체의 URI 를 블록 번호 차례로 돌려준다.

    hasTable 연결은 결정 본문에 적힌 `Table N` 번호가 아니라 회의록 안 위치로 정한다. 번호로 맞추면 결정이
    인용한 다른 문서(TS · TR · Tdoc)의 번호와 회의록 자체의 번호를 가르지 못하고, 번호 없는 표는 놓치고, 같은
    번호가 여러 번 나오면 하나만 남기거나(옛 규칙은 마지막 표만 남겼다) 전부에
    잇는다. RAN1#111 의 AGR-111-9.7.1-002 는 본문의 "Table 6.1.1-x"(TR 에 넣을 표 이름)에서 `6.1.1` 을 읽어
    캡션이 "Table 6.1.1" 인 회의록 표 19개 전부에 이어졌지만, 그 결정 본문 안에 놓인 표는 하나다.

    > 주의: `body_blocks` 칸이 없는 parsed JSON 은 이 칸을 싣기 전에 파싱한 것이라 위치를 알 수 없다. 번호 매칭으로
    > 돌아가지 않고 멈춘다: 그 회의를 다시 파싱해야 한다. 칸 값이 null 이면(블록 표를 만들지 못한 문서) 잇지 않는다.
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
    # 주의: 의제 번호 문법은 `common/agenda_number.py` 한 자리가 정한다. 마지막 마디에 소문자가 붙은
    # 번호(`11.4.6a`)도 원문 목차와 제목에 실제로 적힌 의제라서 받아야 한다. 여기에 좁은 꼴을 따로
    # 적으면 바르게 읽은 회의록을 형식 위반으로 센다.
    common = str(Path(__file__).resolve().parents[3] / "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from agenda_number import NUMBER
    valid_pattern = re.compile(rf'^{NUMBER}$|^UNKNOWN$')
    for d in report.conclusions:
        if not valid_pattern.match(d.agenda_item):
            return False
    return True


def generate_jsonld() -> None:
    """Generate JSON-LD files from parsed reports.

    RAN5: Conclusion만 + Discussion (RAN5 고유)
    Agreement/WA/Summary jsonld 미생성
    figures.jsonld: RAN1 Figure 와 같은 꼴(figureId · containedIn · caption · filePath · figureNumber)
    """
    parsed_paths = sorted(OUTPUT_DIR.glob("RAN5_*.json"))
    if not parsed_paths:
        raise SystemExit(f"파싱된 회의 0건: {OUTPUT_DIR}; 기존 JSON-LD를 보존합니다")
    generate_for_wg("RAN5", INSTANCES_DIR, root=PROJECT_ROOT)
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    all_conclusions = []
    all_tables = []
    all_figures = []
    all_discussions: dict[str, dict] = {}

    # 산출물은 parsed_reports 전체의 함수다. 증분 실행이 자기 범위만 적어 넣으면
    # 신원으로 정리하는 적재기(01_load_decisions.cleanup_stale_nodes)가 나머지 회의를
    # 지운다 — 파싱 범위와 무관하게 디스크에 있는 파싱 결과를 전부 읽는다.
    for json_path in parsed_paths:
        meeting_id = json_path.stem.replace("_", "#", 1)

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        meeting_num = meeting_id.replace("RAN5#", "")
        meeting_uri = f"tdoc:meeting/RAN5_{meeting_num}"

        # hasTable: 결정 본문 블록 범위 안에 놓인 이 회의의 표(`_embedded_in_decision`)
        table_blocks = _embedded_blocks(data.get("tables", []), "table_id")
        # hasFigure: 결정 본문 블록 범위 안에 놓인 이 회의의 그림: RAN1 hasFigure 와 같은 위치 규칙
        figure_blocks = _embedded_blocks(data.get("figures", []), "figure_id")

        # Conclusions
        for d in data.get("conclusions", []):
            entry = _build_resolution_jsonld(d, meeting_uri, meeting_num)
            # Spec Step 5 §3.2: hasFFS/hasTBD/hasConsensus 모두 Conclusion
            if d.get("has_consensus") is not None:
                entry["hasConsensus"] = d["has_consensus"]
            if d.get("has_ffs"):
                entry["hasFFS"] = True
            if d.get("has_tbd"):
                entry["hasTBD"] = True

            matched_tables = _embedded_in_decision(d, table_blocks, "tdoc:table/")
            if matched_tables:
                entry["hasTable"] = matched_tables
            matched_figures = _embedded_in_decision(d, figure_blocks, "tdoc:figure/")
            if matched_figures:
                entry["hasFigure"] = matched_figures

            all_conclusions.append(entry)

        # Discussions (RAN5 고유)
        # Tdoc 하나에 discussionText 하나다. 한 Tdoc 이 여러 회의에서 논의되면 회의 안과 같은
        # 규칙(가장 긴 글, decision_extractor.extract_discussions)으로 하나만 남긴다: 둘을 다 실으면
        # 적재기의 SET 이 파일 차례로 뒤 것을 남긴다.
        for d in data.get("discussions", []):
            key = f"tdoc:{d['tdoc_number']}"
            kept = all_discussions.get(key)
            if kept is None or len(d["text"]) > len(kept["discussionText"]):
                all_discussions[key] = {"@id": key, "discussionText": d["text"]}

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
        "aboutTdoc": {"@id": "tdoc:aboutTdoc", "@type": "@id"},
        "resolutionBelongsTo": {"@id": "tdoc:resolutionBelongsTo", "@type": "@id"},
        "madeAt": {"@id": "tdoc:madeAt", "@type": "@id"},
        "hasTable": {"@id": "tdoc:hasTable", "@type": "@id"},
        "hasFigure": {"@id": "tdoc:hasFigure", "@type": "@id"},
        "containedIn": {"@id": "tdoc:containedIn", "@type": "@id"},
    }

    # Save JSON-LD files (RAN5: Conclusion + Discussion + Table + Figure)
    _save_jsonld(INSTANCES_DIR / "resolutions_conclusions.jsonld", context, all_conclusions)
    _save_jsonld(INSTANCES_DIR / "discussions.jsonld", context, list(all_discussions.values()))
    _save_jsonld(INSTANCES_DIR / "tables.jsonld", context, all_tables)
    _save_jsonld(INSTANCES_DIR / "figures.jsonld", context, all_figures)

    print("\nJSON-LD generated:")
    print(f"  Conclusions: {len(all_conclusions)}")
    print(f"  Discussions: {len(all_discussions)}")
    print(f"  Tables: {len(all_tables)}")
    print(f"  Figures: {len(all_figures)}")
    print(f"  Output: {INSTANCES_DIR}")


def _agenda_meeting_part(meeting_num: str) -> str:
    """의제 URI 의 미팅 부분 — Phase-1 `_agenda_meeting_part` 와 같은 규칙 (RAN5 전용).

    의제 신원의 주인은 Phase-1 이다(`phase-1/jsonld/02_reference_classes.py`).
    거기서 복합키의 미팅 부분은 `-e`/`_e` 를 뗀 표기이고, 이 URI 는 그 신원을
    가리키는 참조이므로 같은 규칙으로 깎는다. 미팅 자체를 가리키는 `madeAt`
    은 깎지 않는다 — 그쪽은 개최 형식을 구분한다.

    깎지 않으면 적재기가 `tdoc:agenda/…` 를 첫 하이픈에서 가르면서 의제 번호가
    `e-5.1` 로 밀리고, 짝을 못 찾은 자리에 backfill 이 AgendaItem 을 새로 만든다.
    """
    if meeting_num.endswith("-e") or meeting_num.endswith("_e"):
        return meeting_num[:-2]
    return meeting_num


def _build_resolution_jsonld(
    d: dict, meeting_uri: str, meeting_num: str
) -> dict:
    """Build JSON-LD entry for a Conclusion."""
    rid = d["decision_id"]
    agenda = d["agenda_item"]

    entry = {
        "@id": f"tdoc:resolution/{rid}",
        "@type": ["Resolution", "Conclusion"],
        "resolutionId": rid,
        "content": d["content"],
        "resolutionBelongsTo": f"tdoc:agenda/{_agenda_meeting_part(meeting_num)}-{agenda}",
        "madeAt": meeting_uri,
        "sequence": d["sequence"],
    }

    if d.get("session_context"):
        entry["sessionContext"] = d["session_context"]
    if d.get("note"):
        entry["note"] = d["note"]

    # References — Spec §4.1: R5-\d{6} 패턴
    refs = d.get("referenced_tdocs", [])
    if refs:
        entry["references"] = [f"tdoc:{ref}" for ref in refs]

    # Conclusion 이 놓인 Tdoc 항목: 본문 속 번호(references)와 따로 싣는다
    if d.get("subject_tdoc"):
        entry["aboutTdoc"] = f"tdoc:{d['subject_tdoc']}"

    return entry


def _save_jsonld(path: Path, context: dict, graph: list) -> None:
    data = {"@context": context, "@graph": graph}
    write_text_atomic(path, json.dumps(canonical_document(data, wg='RAN5'), ensure_ascii=False, indent=2))


def _canonical_meeting_id(meeting_id: str) -> str:
    """보유형 → 정본형. 규칙은 phase-1 의 유일한 정의를 그대로 부른다.

    같은 계산을 여기 다시 적으면 두 자리가 말없이 갈라진다 — phase-1 `meeting_id.py`
    가 제 안에 이 규칙을 두 벌 들고 있던 시절, 갈라진 두 벌 때문에 회의 하나가 두
    노드로 앉았다. 규칙은 한 자리에 남기고 부르기만 한다.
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
    """요청한 회의의 보고서만 고른다 — 견주기 직전에 양쪽 이름을 접는다.

    옛 규칙은 회의 ID 의 `#` 를 `-` 로 바꾼 문자열이 파일명 안에 들어 있는지 보았다.
    문자열 포함이라 두 방향으로 어긋난다.

    지금 입력 35건에는 두 방향 모두 걸리는 짝이 없다. 없어서 안전한 것이지
    규칙이 옳아서가 아니다 — 보고서는 계속 들어오고, 다른 네 WG 에서는 이미
    걸렸다.
    규칙을 새로 짓지 않는다. 파일명 → 회의 ID 는 **파싱이 실제로 쓸 규칙**
    (`ReportParser._extract_meeting_id`)으로 읽고, 개최 형식 표시는 phase-1 의 정본
    규칙으로 양쪽에서 접는다. 고르는 규칙과 파싱하는 규칙이 한 벌이므로 둘이 갈라질
    자리가 없다.
    """
    wanted = {_canonical_meeting_id(mid) for mid in meeting_ids}
    return [r for r in reports
            if _canonical_meeting_id(ReportParser._extract_meeting_id(r)) in wanted]


def main():
    parser = argparse.ArgumentParser(description="Parse RAN5 Final Reports")
    parser.add_argument(
        "--meetings", nargs="+", default=None,
        help="증분 모드: 파싱할 회의 ID (예: RAN5#98 RAN5#100)",
    )
    args = parser.parse_args()

    incremental = args.meetings is not None

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # 표 자리(TABLE_DIR)는 표를 쓸 때 table_extractor 가 만든다: 미리 만들면 표가 0 장인 WG 에 빈 폴더가 남는다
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
            # Check the complete request before parsing the first meeting.
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {missing}")
            print("       입력 디렉토리:", INPUT_DIR)
            print("       입력에 있는 보고서:",
                  ", ".join(r.stem for r in get_all_reports()[:8]), "...")
            sys.exit(2)
        print(f"증분 모드: {len(reports)}개 보고서 파싱")
    else:
        print(f"Found {len(reports)} RAN5 Final Reports")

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
            disc_str = f", disc={result['discussions']}" if result.get('discussions') else ""
            tbl_str = f", tbl={result['tables']}" if result.get('tables') else ""
            tbl_str += f", fig={result['figures']}" if result.get('figures') else ""
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"{result['total_decisions']} conclusions{disc_str}{tbl_str}")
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
        "total_conclusions": sum(r["conclusions"] for r in success_results),
        "total_decisions": sum(r["total_decisions"] for r in success_results),
        "total_discussions": sum(r.get("discussions", 0) for r in success_results),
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
    print(f"  Conclusions: {totals['total_conclusions']}")
    print(f"  Total: {totals['total_decisions']}")
    print(f"Discussions (RAN5 고유): {totals['total_discussions']}")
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
            "wg": "RAN5",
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
