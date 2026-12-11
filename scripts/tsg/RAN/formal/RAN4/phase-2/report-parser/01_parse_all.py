#!/usr/bin/env python3
"""
Parse RAN4 Final Reports — Orchestrator

Spec: docs/tsg/RAN/formal/RAN4/phase-2/design-spec/tdoc_ontology_specs(Final_report).md §4

선택한 RAN4 최종 회의록을 파싱해 다음 파일을 생성한다.
- Parsed JSON: ontology/output/tsg/RAN/formal/parsed_reports/RAN4/*.json
- Table HTML: ontology/output/tsg/RAN/formal/tables/RAN4/RAN4_{num}/*.html
- Figure image: ontology/output/tsg/RAN/formal/figures/RAN4/RAN4_{num}/*
- Chart XML: ontology/output/tsg/RAN/formal/charts/RAN4/RAN4_{num}/*.xml
- JSON-LD: ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/*.jsonld

RAN3 대비 차이:
- Summary 없음 (Moderator 0건) → summaries.jsonld 미생성
- TDoc 패턴: R4-\\d{7} (7자리)

Usage:
  python 01_parse_all.py
  python 01_parse_all.py --meetings RAN4#98 RAN4#98bis
"""

import argparse
import json
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from report_parser import ReportParser, parse_report, save_report

# JSON-LD 파일 (RAN4: summaries.jsonld 없음)
JSONLD_FILES = (
    "resolutions_agreements.jsonld",
    "resolutions_conclusions.jsonld",
    "resolutions_working_assumptions.jsonld",
    "tables.jsonld",
    "figures.jsonld",
    "charts.jsonld",
)

JSONLD_CONTEXT = {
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
    "hasChart": {"@id": "tdoc:hasChart", "@type": "@id"},
    "containedIn": {"@id": "tdoc:containedIn", "@type": "@id"},
    # 결정 본문의 OMML 을 LaTeX 로 푼 글
    "contentWithEquations": {"@id": "tdoc:contentWithEquations"},
}

_CANONICAL_FN = None

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from decision_disposition import generate_for_wg
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN4" / "Final_Report"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN4"
TABLE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "tables" / "RAN4"
EMBEDDED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal"  # tables, figures, charts 공통 상위
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN4"

def get_all_reports() -> list[Path]:
    """Get all RAN4 Final Report files.

    입력 수집 단계가 선택한 최종 회의록을 모두 반환한다. 회의록의 Annex에 있는
    기고문 목록과 최종 회의록 본문은 수집 단계에서 구분한다.
    """
    files = list(INPUT_DIR.glob("Final_Report_RAN4-*.docx"))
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
            "tables": len(report.tables),
            "figures": len(report.figures),
            "charts": len(report.charts),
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
    """회의의 표 · 그림 · 차트를 (본문 블록 번호, ID) 목록으로 모은다.

    블록 번호는 각 객체의 `paragraph_index`(`docx_text.iter_blocks` 번호, 칸 안 그림은 그 표의 블록 번호)이고,
    결정의 `body_blocks` 와 같은 좌표다. 블록 번호를 모르는 객체는 어느 결정에도 잇지 않는다.
    """
    return sorted((o["paragraph_index"], o[id_key]) for o in objs if o.get("paragraph_index") is not None)


def _embedded_in_decision(d: dict, blocks: list[tuple[int, str]], uri_prefix: str) -> list[str]:
    """결정 본문 블록 범위(`body_blocks`, [시작, 끝)) 안에 놓인 객체의 URI 를 블록 번호 차례로 돌려준다.

    hasTable · hasFigure · hasChart는 결정이 원문에서 차지하는 블록 범위로 연결한다.
    본문에 인용한 번호는 다른 문서의 그림이나 표를 가리킬 수 있고, 회의록에 같은
    번호가 반복되거나 번호 없는 객체가 포함될 수도 있어 연결 기준으로 사용하지 않는다.

    `body_blocks` 필드가 없는 과거 parsed JSON은 재파싱하도록 거절한다.
    필드가 null이면 해당 문서의 블록 위치를 확인할 수 없어 관계를 생성하지 않는다.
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
    # 의제 번호는 common/agenda_number.py의 정규식으로 검사한다. 마지막 구간에 소문자가 붙은
    # 번호(`11.4.6a`)도 허용한다. 여기서 별도 정규식을 사용하면 같은 번호의 유효성 판정이
    # 공통 파서와 달라질 수 있다.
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


def _meeting_entries(data: dict) -> dict[str, list[dict]]:
    """회의 하나의 parsed JSON에서 JSON-LD 파일별 엔트리를 생성한다.

    전체 모드(`generate_jsonld`)와 증분 모드(`generate_jsonld_incremental`)가 이 함수를
    함께 호출해 같은 필드 생성 규칙을 적용한다.
    """
    entries: dict[str, list[dict]] = {name: [] for name in JSONLD_FILES}
    meeting_id = data["meeting_id"]
    meeting_num = meeting_id.replace("RAN4#", "")
    meeting_uri = f"tdoc:meeting/RAN4_{meeting_num}"

    # hasTable · hasFigure · hasChart: 결정 본문 블록 범위 안에 놓인 이 회의의 객체(`_embedded_in_decision`)
    table_blocks = _embedded_blocks(data.get("tables", []), "table_id")
    figure_blocks = _embedded_blocks(data.get("figures", []), "figure_id")
    chart_blocks = _embedded_blocks(data.get("charts", []), "chart_id")

    meeting_resolutions: list[tuple[dict, dict]] = []

    # Agreements
    for d in data.get("agreements", []):
        entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "Agreement")
        if d.get("has_ffs"):
            entry["hasFFS"] = True
        if d.get("has_tbd"):
            entry["hasTBD"] = True
        entries["resolutions_agreements.jsonld"].append(entry)
        meeting_resolutions.append((d, entry))

    # Conclusions
    for d in data.get("conclusions", []):
        entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "Conclusion")
        if d.get("has_consensus") is not None:
            entry["hasConsensus"] = d["has_consensus"]
        entries["resolutions_conclusions.jsonld"].append(entry)
        meeting_resolutions.append((d, entry))

    # Working Assumptions
    for d in data.get("working_assumptions", []):
        entry = _build_resolution_jsonld(d, meeting_uri, meeting_num, "WorkingAssumption")
        entries["resolutions_working_assumptions.jsonld"].append(entry)
        meeting_resolutions.append((d, entry))

    # 관련 블록 ID를 번호순으로 연결한다. 같은 입력의 JSON-LD 순서를 유지하기 위한 처리다.
    for d, entry in meeting_resolutions:
        matched_tables = _embedded_in_decision(d, table_blocks, "tdoc:table/")
        matched_figures = _embedded_in_decision(d, figure_blocks, "tdoc:figure/")
        matched_charts = _embedded_in_decision(d, chart_blocks, "tdoc:chart/")
        if matched_tables:
            entry["hasTable"] = matched_tables
        if matched_figures:
            entry["hasFigure"] = matched_figures
        if matched_charts:
            entry["hasChart"] = matched_charts

    # RAN4: Summary 없음 (Moderator 0건)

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
        entries["tables.jsonld"].append(tbl_entry)

    # Figures
    for f in data.get("figures", []):
        fig_entry = {
            "@id": f"tdoc:figure/{f['figure_id']}",
            "@type": "Figure",
            "figureId": f["figure_id"],
            "containedIn": meeting_uri,
        }
        if f.get("caption"):
            fig_entry["caption"] = f["caption"]
        if f.get("file_path"):
            fig_entry["filePath"] = f["file_path"]
        if f.get("more_file_paths"):
            fig_entry["moreFilePaths"] = list(f["more_file_paths"])
        if f.get("figure_number"):
            fig_entry["figureNumber"] = f["figure_number"]
        entries["figures.jsonld"].append(fig_entry)

    # Charts
    for c in data.get("charts", []):
        cht_entry = {
            "@id": f"tdoc:chart/{c['chart_id']}",
            "@type": "Chart",
            "chartId": c["chart_id"],
            "containedIn": meeting_uri,
        }
        if c.get("caption"):
            cht_entry["caption"] = c["caption"]
        if c.get("file_path"):
            cht_entry["filePath"] = c["file_path"]
        if c.get("chart_number"):
            cht_entry["chartNumber"] = c["chart_number"]
        entries["charts.jsonld"].append(cht_entry)

    return entries


def generate_jsonld() -> None:
    """디스크에 저장된 RAN4 파싱 결과 전체로 JSON-LD를 생성한다.

    RAN4에는 Summary 유형이 없어 summaries.jsonld를 만들지 않는다.
    전체 모드는 이번 실행의 파싱 목록 대신 OUTPUT_DIR의 RAN4_*.json 전부를 읽는다.
    이에 따라 디스크에서 삭제되거나 별도로 수정된 회의 결과도 재생성에 반영한다.
    입력 파일이 없으면 기존 JSON-LD를 보존하고 종료한다. 증분 모드는
    generate_jsonld_incremental에서 처리한다.
    """
    parsed_paths = sorted(OUTPUT_DIR.glob("RAN4_*.json"))
    if not parsed_paths:
        raise SystemExit(f"파싱된 회의 0건: {OUTPUT_DIR}; 기존 JSON-LD를 보존합니다")
    generate_for_wg("RAN4", INSTANCES_DIR, root=PROJECT_ROOT)
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    graphs: dict[str, list[dict]] = {name: [] for name in JSONLD_FILES}
    for json_path in parsed_paths:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not data.get("meeting_id"):
            continue
        for name, entries in _meeting_entries(data).items():
            graphs[name].extend(entries)

    # Save JSON-LD files (RAN4: summaries.jsonld 없음)
    for name in JSONLD_FILES:
        _save_jsonld(INSTANCES_DIR / name, JSONLD_CONTEXT, graphs[name])

    print("\nJSON-LD generated:")
    print(f"  Agreements: {len(graphs['resolutions_agreements.jsonld'])}")
    print(f"  Conclusions: {len(graphs['resolutions_conclusions.jsonld'])}")
    print(f"  Working Assumptions: {len(graphs['resolutions_working_assumptions.jsonld'])}")
    print(f"  Tables: {len(graphs['tables.jsonld'])}")
    print(f"  Figures: {len(graphs['figures.jsonld'])}")
    print(f"  Charts: {len(graphs['charts.jsonld'])}")
    print(f"  Output: {INSTANCES_DIR}")


def _agenda_meeting_part(meeting_num: str) -> str:
    """Phase-1 의제 URI 규칙에 맞게 회의 번호 끝의 -e 또는 _e를 제거한다.
    madeAt의 회의 ID는 개최 형식 구분을 유지한다. 의제 참조에서 이 접미사를
    남기면 첫 하이픈으로 분리하는 적재기가 의제 번호를 e-5.1로 읽을 수 있다."""
    if meeting_num.endswith("-e") or meeting_num.endswith("_e"):
        return meeting_num[:-2]
    return meeting_num


def _build_resolution_jsonld(
    d: dict, meeting_uri: str, meeting_num: str, res_type: str
) -> dict:
    """Build JSON-LD entry for a resolution.

    Spec §3.1: contentWithEquations 포함 — 결정 본문에 OMML 이 든 Resolution 만.
    수식이 없는 Resolution은 content_with_equations=None → JSON-LD에서 제외.
    """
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

    # contentWithEquations: 수식 포함 Resolution에만 저장
    if d.get("content_with_equations"):
        entry["contentWithEquations"] = d["content_with_equations"]

    if d.get("session_context"):
        entry["sessionContext"] = d["session_context"]
    if d.get("note"):
        entry["note"] = d["note"]

    # References — Spec §4.1: R4-\d{7} 패턴
    refs = d.get("referenced_tdocs", [])
    if refs:
        entry["references"] = [f"tdoc:{ref}" for ref in refs]

    return entry


def _save_jsonld(path: Path, context: dict, graph: list) -> None:
    data = {"@context": context, "@graph": graph}
    write_text_atomic(path, json.dumps(canonical_document(data, wg='RAN4'), ensure_ascii=False, indent=2))


def generate_jsonld_incremental(results: list[dict]) -> None:
    """기존 JSON-LD에서 선택한 회의의 항목을 교체하고 다른 회의는 유지한다.

    대상 회의의 항목은 전체 모드와 같은 `_meeting_entries`로 생성하며,
    `@context`도 전체 모드와 같은 값을 쓴다.
    """
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

    # 증분 대상 미팅 ID 수집
    target_meetings = set()
    for r in results:
        if r["status"] == "success":
            meeting_num = r["meeting_id"].replace("RAN4#", "")
            target_meetings.add(f"tdoc:meeting/RAN4_{meeting_num}")

    if not target_meetings:
        print("\n[증분] 대상 미팅 없음, JSON-LD 변경 없음")
        return

    new_entries: dict[str, list[dict]] = {name: [] for name in JSONLD_FILES}
    for r in results:
        if r["status"] != "success":
            continue
        json_path = OUTPUT_DIR / f"{r['meeting_id'].replace('#', '_')}.json"
        if not json_path.exists():
            raise SystemExit(f"증분 대상의 parsed JSON 없음: {json_path}; 기존 JSON-LD를 보존합니다")
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if data.get("meeting_id") != r["meeting_id"]:
            raise SystemExit(f"증분 대상 meeting_id 불일치: {json_path}")
        for name, entries in _meeting_entries(data).items():
            new_entries[name].extend(entries)

    # 기존 파일 로드 → 대상 미팅 제거 → 새 엔트리 추가
    # 있는 파일에서 `@graph` 목록을 읽지 못하면 기존 항목을 0 으로 보고 새 회의 항목만으로 덮어써
    # 다른 회의 데이터를 지운다. 그래서 쓰기 전에 여섯 파일을 모두 읽어 보고 하나라도 그러면 멈춘다.
    # 파일이 없을 때(첫 생성)만 빈 목록으로 시작한다.
    existing: dict[str, list] = {}
    for fname in JSONLD_FILES:
        path = INSTANCES_DIR / fname
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            graph = data.get("@graph") if isinstance(data, dict) else None
            if not isinstance(graph, list):
                raise SystemExit(f"기존 JSON-LD 의 @graph 목록을 읽지 못함: {path}")
        else:
            graph = []
        existing[fname] = graph

    generate_for_wg("RAN4", INSTANCES_DIR, root=PROJECT_ROOT)

    for fname in JSONLD_FILES:
        path = INSTANCES_DIR / fname
        graph = existing[fname]

        # 대상 미팅 엔트리 제거 (madeAt 또는 containedIn으로 매칭)
        filtered = [e for e in graph
                    if e.get("madeAt") not in target_meetings
                    and e.get("containedIn") not in target_meetings]

        # 새 엔트리 추가
        filtered.extend(new_entries[fname])

        _save_jsonld(path, JSONLD_CONTEXT, filtered)

    added = sum(len(v) for v in new_entries.values())
    print(f"\n[증분] JSON-LD 갱신: 대상 미팅 {len(target_meetings)}개, 엔트리 {added}건 추가/교체")


def _canonical_meeting_id(meeting_id: str) -> str:
    """Phase-1 meeting_id.canonical_meeting_id로 회의 ID를 정규화한다.
    함수는 한 번 불러와 캐시한다. 과거 중복 구현의 규칙 차이로 같은 회의가
    두 노드로 생성된 이력이 있어 Phase-1 함수를 직접 사용한다."""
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
    """파일명에서 파서가 읽은 회의 ID와 요청 ID를 Phase-1 규칙으로 정규화해 비교한다.
    과거 단순 문자열 포함 비교는 56개 입력에서 9회의 보고서를 누락했고,
    17회는 일반 회의와 bis 회의의 보고서를 함께 선택했다. 현재는 파서의
    _extract_meeting_id와 공통 정규화 함수를 사용해 정확히 일치하는 ID를 고른다."""
    wanted = {_canonical_meeting_id(mid) for mid in meeting_ids}
    return [r for r in reports
            if _canonical_meeting_id(ReportParser._extract_meeting_id(r)) in wanted]


def main():
    parser = argparse.ArgumentParser(description="Parse RAN4 Final Reports")
    parser.add_argument(
        "--meetings", nargs="+", default=None,
        help="증분 모드: 파싱할 회의 ID (예: RAN4#98 RAN4#98bis)",
    )
    args = parser.parse_args()

    incremental = args.meetings is not None

    reports = get_all_reports()
    if not reports:
        print(f"[FAIL] 입력 보고서 0건: {INPUT_DIR}")
        sys.exit(2)
    if incremental:
        reports = _filter_reports(reports, args.meetings)
        present = {_canonical_meeting_id(ReportParser._extract_meeting_id(r)) for r in reports}
        missing = sorted({_canonical_meeting_id(mid) for mid in args.meetings} - present)
        if missing:
            # 요청한 회의를 모두 확인한 뒤에 파싱한다.
            print(f"[FAIL] 지정된 회의의 보고서가 입력에 없습니다: {missing}")
            print("       입력 디렉토리:", INPUT_DIR)
            print("       입력에 있는 보고서:",
                  ", ".join(r.stem for r in get_all_reports()[:8]), "...")
            sys.exit(2)
        print(f"증분 모드: {len(reports)}개 보고서 파싱")
    else:
        print(f"Found {len(reports)} RAN4 Final Reports")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # 표 디렉토리는 실제 표가 있을 때 추출기가 만든다.
    INSTANCES_DIR.mkdir(parents=True, exist_ok=True)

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
            tbl_str = f", tbl={result['tables']}" if result.get('tables') else ""
            print(f"[{i}/{len(reports)}] {result['meeting_id']}: "
                  f"{result['total_decisions']} decisions{tbl_str}")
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
    # 증분 모드는 선택한 회의의 항목만 교체하고 다른 회의의 기존 항목을 유지한다.
    if incremental:
        generate_jsonld_incremental(results)
    else:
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
        "total_tables": sum(r.get("tables", 0) for r in success_results),
        "total_figures": sum(r.get("figures", 0) for r in success_results),
        "total_charts": sum(r.get("charts", 0) for r in success_results),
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
    print(f"Tables: {totals['total_tables']}")
    print(f"Figures: {totals['total_figures']}")
    print(f"Charts: {totals['total_charts']}")
    print(f"Table equations: {totals['total_table_equations']}")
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
            "wg": "RAN4",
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
