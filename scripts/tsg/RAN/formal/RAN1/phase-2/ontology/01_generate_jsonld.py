#!/usr/bin/env python3
"""01_generate_jsonld.py — Generate JSON-LD instances from parsed Phase-2 reports.

Spec: Uses "Resolution" terminology per Section 4.1.
Includes Figure, Table, Chart instances and embedded content properties.

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md
Ontology: Summary/SessionNotes share Tdoc identity and its functional belongsTo.
Cycle: parsed report -> source-registered role membership -> canonical JSON-LD.
배경: registered primary agendas and source-qualified report placements use separate predicates.
사용: python3 -B 01_generate_jsonld.py [--roles-only].
LLM calls: none.

Outputs:
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/resolutions_agreements.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/resolutions_conclusions.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/resolutions_working_assumptions.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/summaries.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/session_notes.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/figures.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/tables.jsonld
- ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/charts.jsonld
"""

import argparse
import json
from pathlib import Path
import sys
import tempfile


# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from decision_disposition import generate_for_wg
from role_agenda_evidence import role_assertion_id, evidence_document
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import publish_json_set, write_json_atomic  # noqa: E402
PARSED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_reports" / "RAN1"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN1"

# JSON-LD Context (Spec: Resolution terminology per Section 4.1, extensions)
CONTEXT = {
    "@vocab": "https://w3id.org/spectra#",
    "tdoc": "https://w3id.org/spectra#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "meeting": {"@id": "tdoc:meeting", "@type": "@id"},
    "agenda": {"@id": "tdoc:agenda", "@type": "@id"},
    "reportedUnderAgenda": {"@id": "tdoc:reportedUnderAgenda", "@type": "@id"},
    "references": {"@id": "tdoc:references", "@type": "@id"},
    "moderatedBy": {"@id": "tdoc:moderatedBy", "@type": "@id"},
    "chairedBy": {"@id": "tdoc:chairedBy", "@type": "@id"},
    "resolutionBelongsTo": {"@id": "tdoc:resolutionBelongsTo", "@type": "@id"},
    "madeAt": {"@id": "tdoc:madeAt", "@type": "@id"},
    # Embedded content relationships
    "hasFigure": {"@id": "tdoc:hasFigure", "@type": "@id"},
    "hasTable": {"@id": "tdoc:hasTable", "@type": "@id"},
    "hasChart": {"@id": "tdoc:hasChart", "@type": "@id"},
    "containedIn": {"@id": "tdoc:containedIn", "@type": "@id"},
}

def load_all_reports() -> list[dict]:
    """Load all parsed reports from phase-2 directory."""
    reports = []
    for path in sorted(PARSED_DIR.glob("RAN1_*.json")):
        with open(path, 'r', encoding='utf-8') as f:
            reports.append(json.load(f))
    return reports


def generate_resolution_id_uri(resolution_id: str) -> str:
    """Generate URI for resolution (Spec: Section 4.1)."""
    return f"tdoc:resolution/{resolution_id}"


def generate_meeting_uri(meeting_id: str) -> str:
    """Generate URI for meeting.

    Note: Must match Phase-1 Meeting URI format (underscore, not hyphen).
    Phase-1 uses: tdoc:meeting/RAN1_100
    """
    # 예: "RAN1#112" -> "tdoc:meeting/RAN1_112". Phase-1과 같은 접두사와 구분자를 쓴다.
    return f"tdoc:meeting/{meeting_id.replace('#', '_')}"


def generate_agenda_uri(meeting_id: str, agenda_item: str) -> str:
    """Phase-1과 같은 복합키 규칙으로 의제 URI를 생성한다.

    `phase-1/jsonld/02_reference_classes.py`의 `_agenda_meeting_part`와
    동일하게 회의 번호 끝의 `-e` 또는 `_e`를 제거한다. 회의 자체의 URI는
    개최 형식을 구분하므로 `generate_meeting_uri`에서 해당 접미사를 유지한다.
    """
    meeting_num = meeting_id.replace("RAN1#", "")
    if meeting_num.endswith("-e") or meeting_num.endswith("_e"):
        meeting_num = meeting_num[:-2]
    return f"tdoc:agenda/{meeting_num}-{agenda_item}"


def generate_tdoc_uri(tdoc_number: str) -> str:
    """Generate URI for TDoc."""
    return f"tdoc:{tdoc_number}"


def load_registered_role_agendas(path: Path | None = None) -> dict[str, str]:
    """Read the primary Tdoc membership owned by the Phase-1 source ledger.

    Role titles and their report placement describe the role in context. They
    share the Tdoc's identity, so their functional primary membership must use
    the same registration rather than introduce another discussion assignment.
    """
    path = path or (PROJECT_ROOT / "ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld")
    document = json.loads(path.read_text(encoding="utf-8"))
    result = {}
    for node in document["@graph"]:
        target = node.get("belongsTo")
        if target is None:
            continue
        if isinstance(target, dict):
            target = target.get("@id")
        if not isinstance(target, str) or not target.startswith("tdoc:agenda/"):
            raise ValueError(f"Invalid primary agenda for {node.get('@id')}: {target!r}")
        key = node["@id"]
        if key in result and result[key] != target:
            raise ValueError(f"Conflicting Phase-1 primary agenda for {key}")
        result[key] = target
    return result


def _primary_role_agenda(role: dict, registered_agendas: dict[str, str]) -> str:
    key = generate_tdoc_uri(role["tdoc_number"])
    if key not in registered_agendas:
        raise ValueError(f"Role primary membership requires Phase-1 source registration: {key}")
    return registered_agendas[key]


def generate_company_uri(company_name: str) -> str:
    """Generate URI for company."""
    # Normalize company name for URI
    normalized = company_name.strip().replace(" ", "_").replace("/", "_")
    return f"tdoc:company/{normalized}"


def generate_figure_uri(figure_id: str) -> str:
    """Generate URI for figure instance."""
    return f"tdoc:figure/{figure_id}"


def generate_table_uri(table_id: str) -> str:
    """Generate URI for table instance."""
    return f"tdoc:table/{table_id}"


def generate_chart_uri(chart_id: str) -> str:
    """Generate URI for chart instance."""
    return f"tdoc:chart/{chart_id}"


def _build_embedded_lookup(report: dict) -> tuple[list, list, list]:
    """회의의 그림 · 표 · 차트를 (본문 블록 번호, ID) 목록으로 모은다.

    블록 번호는 각 객체의 `paragraph_index`(`docx_text.iter_blocks` 번호, 칸 안 그림은 그 표의 블록 번호)이고,
    결정의 `body_blocks` 와 같은 좌표다. 블록 번호를 모르는 객체는 어느 결정에도 잇지 않는다.

    Returns:
        (figure_blocks, table_blocks, chart_blocks) — 각각 블록 번호 차례로 정렬한 (block, id) 목록
    """
    def blocks(key: str, id_key: str) -> list[tuple[int, str]]:
        return sorted((o["paragraph_index"], o[id_key]) for o in report.get(key, [])
                      if o.get("paragraph_index") is not None)

    return blocks("figures", "figure_id"), blocks("tables", "table_id"), blocks("charts", "chart_id")


def _find_embedded_refs(
    decision: dict,
    fig_blocks: list[tuple[int, str]],
    tbl_blocks: list[tuple[int, str]],
    cht_blocks: list[tuple[int, str]],
) -> tuple[list[str], list[str], list[str]]:
    """결정 본문 블록 범위(`body_blocks`, [시작, 끝)) 안의 그림·표·차트를 찾는다.

    객체의 본문 위치를 사용하므로 결정이 다른 문서의 표·그림 번호를 인용해도
    회의록의 동명 객체에 연결하지 않는다. 본문 범위 안의 번호 없는 객체도 포함한다.

    `body_blocks`가 없는 이전 parsed JSON은 위치를 확인할 수 없어 거절한다.
    해당 회의를 report-parser로 다시 파싱해야 한다. 값이 null이면 본문 블록
    범위를 만들지 못한 문서이므로 내장 객체와의 연결을 생성하지 않는다.

    Returns:
        (figure_uris, table_uris, chart_uris): 본문 블록 순서로 정렬한 URI 목록.
    """
    if "body_blocks" not in decision:
        raise ValueError(
            f"{decision['decision_id']}: parsed JSON 에 body_blocks 칸이 없다 — "
            "report-parser 로 이 회의를 다시 파싱해야 한다")
    span = decision["body_blocks"]
    if span is None:
        return [], [], []
    start, end = span

    def inside(pairs: list[tuple[int, str]], make_uri) -> list[str]:
        return [make_uri(oid) for block, oid in pairs if start <= block < end]

    return (inside(fig_blocks, generate_figure_uri), inside(tbl_blocks, generate_table_uri),
            inside(cht_blocks, generate_chart_uri))


def _build_resolution_instance(
    decision: dict,
    rdf_types: list[str],
    meeting_id: str,
    meeting_uri: str,
    fig_lookup: list,
    tbl_lookup: list,
    cht_lookup: list,
) -> dict:
    """Build a resolution instance dict with embedded content references."""
    instance = {
        "@id": generate_resolution_id_uri(decision["decision_id"]),
        "@type": rdf_types,
        "resolutionId": decision["decision_id"],
        "content": decision["content"],
        "resolutionBelongsTo": generate_agenda_uri(meeting_id, decision["agenda_item"]),
        "madeAt": meeting_uri,
    }

    # sequence (1-based order within agenda item)
    if decision.get("sequence", 0) > 0:
        instance["sequence"] = decision["sequence"]

    # contentWithEquations (LaTeX inline)
    if decision.get("content_with_equations"):
        instance["contentWithEquations"] = decision["content_with_equations"]

    # Optional fields
    if decision.get("has_ffs"):
        instance["hasFFS"] = True
    if decision.get("has_tbd"):
        instance["hasTBD"] = True
    if decision.get("has_consensus") is not None:
        instance["hasConsensus"] = decision["has_consensus"]
    if decision.get("session_context"):
        instance["sessionContext"] = decision["session_context"]
    if decision.get("note"):
        instance["note"] = decision["note"]

    # References to TDocs
    if decision.get("referenced_tdocs"):
        refs = [generate_tdoc_uri(t) for t in decision["referenced_tdocs"]]
        instance["references"] = refs if len(refs) > 1 else refs[0]

    # Embedded content references (hasFigure, hasTable, hasChart) — 결정 본문 블록 범위 안의 객체
    fig_uris, tbl_uris, cht_uris = _find_embedded_refs(decision, fig_lookup, tbl_lookup, cht_lookup)
    if fig_uris:
        instance["hasFigure"] = fig_uris if len(fig_uris) > 1 else fig_uris[0]
    if tbl_uris:
        instance["hasTable"] = tbl_uris if len(tbl_uris) > 1 else tbl_uris[0]
    if cht_uris:
        instance["hasChart"] = cht_uris if len(cht_uris) > 1 else cht_uris[0]

    return instance


def generate_agreements_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for Agreement instances (Spec: Section 4.1)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)
        fig_lookup, tbl_lookup, cht_lookup = _build_embedded_lookup(report)

        for agr in report.get("agreements", []):
            instance = _build_resolution_instance(
                agr, ["Resolution", "Agreement"],
                meeting_id, meeting_uri, fig_lookup, tbl_lookup, cht_lookup
            )
            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def generate_conclusions_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for Conclusion instances (Spec: Section 4.1)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)
        fig_lookup, tbl_lookup, cht_lookup = _build_embedded_lookup(report)

        for con in report.get("conclusions", []):
            instance = _build_resolution_instance(
                con, ["Resolution", "Conclusion"],
                meeting_id, meeting_uri, fig_lookup, tbl_lookup, cht_lookup
            )
            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def generate_working_assumptions_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for WorkingAssumption instances (Spec: Section 4.1)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)
        fig_lookup, tbl_lookup, cht_lookup = _build_embedded_lookup(report)

        for wa in report.get("working_assumptions", []):
            instance = _build_resolution_instance(
                wa, ["Resolution", "WorkingAssumption"],
                meeting_id, meeting_uri, fig_lookup, tbl_lookup, cht_lookup
            )
            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def prepare_role_placements(reports):
    """Re-read accepted source headings before publishing report-placement edges."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'report-parser'))
    from reconcile_agendas import source_sections, repair_report, role_placement_records, sha

    def one(report):
        source = PROJECT_ROOT / report['docx_path']
        before = source.read_bytes()
        sections, paragraphs, toc = source_sections(source, include_toc=True)
        _, changes = repair_report(report, sections)
        if changes:
            raise ValueError(f'Stale parsed source agenda placements: {report["meeting_id"]}')
        rows = role_placement_records(report, sections, paragraphs, toc, sha(before))
        if sha(source.read_bytes()) != sha(before):
            raise ValueError(f'Role source changed during validation: {source}')
        return rows

    records = [row for report in reports for row in one(report)]
    return {row['assertionId']: row for row in records}


def _add_reported_placement(instance, role, meeting, placements):
    key = role_assertion_id(meeting, role)
    if key not in placements:
        raise ValueError(f'Missing actual source placement receipt: {key}')
    receipt = placements[key]
    if receipt['evidenceStatus'] == 'source_verified':
        instance['reportedUnderAgenda'] = receipt['agendaId']


def generate_summaries_jsonld(reports: list[dict], registered_agendas: dict[str, str] | None = None,
                              placements=None) -> dict:
    """Generate JSON-LD for Summary instances (FL and Moderator)."""
    instances = []
    if registered_agendas is None:
        registered_agendas = load_registered_role_agendas()
    for report in reports:
        for role in report.get('fl_summaries', []) + report.get('moderator_summaries', []):
            _primary_role_agenda(role, registered_agendas)
    if placements is None:
        placements = prepare_role_placements(reports)

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)

        # FL Summaries
        for fl in report.get("fl_summaries", []):
            instance = {
                "@id": generate_tdoc_uri(fl["tdoc_number"]),
                "@type": "Summary",
                "tdocNumber": fl["tdoc_number"],
                "title": fl["title"],
                "summaryType": "FL",
                "meeting": meeting_uri,
                "moderatedBy": generate_company_uri(fl["company"]),
            }

            instance["agenda"] = _primary_role_agenda(fl, registered_agendas)
            _add_reported_placement(instance, fl, meeting_id, placements)
            if fl.get("round_number") is not None:
                instance["roundNumber"] = fl["round_number"]

            instances.append(instance)

        # Moderator Summaries
        for mod in report.get("moderator_summaries", []):
            instance = {
                "@id": generate_tdoc_uri(mod["tdoc_number"]),
                "@type": "Summary",
                "tdocNumber": mod["tdoc_number"],
                "title": mod["title"],
                "summaryType": "Moderator",
                "meeting": meeting_uri,
                "moderatedBy": generate_company_uri(mod["company"]),
            }

            instance["agenda"] = _primary_role_agenda(mod, registered_agendas)
            _add_reported_placement(instance, mod, meeting_id, placements)
            if mod.get("round_number") is not None:
                instance["roundNumber"] = mod["round_number"]

            instances.append(instance)

    return {
        "@context": CONTEXT,
        "@graph": instances
    }


def generate_session_notes_jsonld(reports: list[dict], registered_agendas: dict[str, str] | None = None,
                                  placements=None) -> dict:
    """Generate JSON-LD for SessionNotes instances."""
    instances = []
    if registered_agendas is None:
        registered_agendas = load_registered_role_agendas()
    for report in reports:
        for role in report.get('session_notes', []):
            _primary_role_agenda(role, registered_agendas)
    if placements is None:
        placements = prepare_role_placements(reports)

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)

        for sn in report.get("session_notes", []):
            instance = {
                "@id": generate_tdoc_uri(sn["tdoc_number"]),
                "@type": "SessionNotes",
                "tdocNumber": sn["tdoc_number"],
                "title": sn["title"],
                "meeting": meeting_uri,
                "chairedBy": generate_company_uri(sn["company"]),
            }

            instance["agenda"] = _primary_role_agenda(sn, registered_agendas)
            _add_reported_placement(instance, sn, meeting_id, placements)

            instances.append(instance)

    return {
        "@context": CONTEXT,
        "@graph": instances
    }


def generate_figures_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for Figure instances (Spec: Section 4.7, 5.2)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)

        for fig in report.get("figures", []):
            instance = {
                "@id": generate_figure_uri(fig["figure_id"]),
                "@type": "Figure",
                "figureId": fig["figure_id"],
                "containedIn": meeting_uri,
            }

            if fig.get("caption"):
                instance["caption"] = fig["caption"]
            if fig.get("file_path"):
                instance["filePath"] = fig["file_path"]
            if fig.get("more_file_paths"):
                instance["moreFilePaths"] = list(fig["more_file_paths"])
            if fig.get("figure_number"):
                instance["figureNumber"] = fig["figure_number"]

            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def generate_tables_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for Table instances (Spec: Section 4.8, 5.2)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)

        for tbl in report.get("tables", []):
            instance = {
                "@id": generate_table_uri(tbl["table_id"]),
                "@type": "Table",
                "tableId": tbl["table_id"],
                "containedIn": meeting_uri,
                "filePath": tbl["file_path"],
            }

            if tbl.get("caption"):
                instance["caption"] = tbl["caption"]
            if tbl.get("table_number"):
                instance["tableNumber"] = tbl["table_number"]
            if tbl.get("equations"):
                instance["equations"] = tbl["equations"]

            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def generate_charts_jsonld(reports: list[dict]) -> dict:
    """Generate JSON-LD for Chart instances (Spec: Section 4.9, 5.3)."""
    instances = []

    for report in reports:
        meeting_id = report["meeting_id"]
        meeting_uri = generate_meeting_uri(meeting_id)

        for cht in report.get("charts", []):
            instance = {
                "@id": generate_chart_uri(cht["chart_id"]),
                "@type": "Chart",
                "chartId": cht["chart_id"],
                "containedIn": meeting_uri,
                "caption": cht["caption"],
                "chartPath": cht["chart_path"],
                "chartType": cht["chart_type"],
            }

            if cht.get("chart_number"):
                instance["chartNumber"] = cht["chart_number"]

            instances.append(instance)

    return {"@context": CONTEXT, "@graph": instances}


def save_jsonld(data: dict, filename: str) -> None:
    """Save JSON-LD to file."""
    output_path = OUTPUT_DIR / filename
    write_json_atomic(output_path, canonical_document(data, wg='RAN1'))
    print(f"Saved {len(data['@graph'])} instances to {output_path}")


def _publish_generation(documents, *, include_dispositions=False):
    """Prepare the complete generation before replacing any previous artifact."""
    prepared = [(OUTPUT_DIR / name, canonical_document(data, wg='RAN1'))
                for name, data in documents]
    if include_dispositions:
        OUTPUT_DIR.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.phase2-generation-', dir=OUTPUT_DIR.parent) as directory:
            staged = Path(directory)
            generate_for_wg('RAN1', staged, root=PROJECT_ROOT)
            for name in ('decision_dispositions.jsonld', 'resolutions_document_dispositions.jsonld'):
                prepared.append((OUTPUT_DIR / name, json.loads((staged / name).read_text(encoding='utf-8'))))
            publish_json_set(prepared)
    else:
        publish_json_set(prepared)
    for path, data in prepared:
        print(f"Saved {len(data['@graph'])} instances to {path}")


def main(argv=None):
    """Generate all JSON-LD files (v3 with embedded content)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles-only", action="store_true", help="Regenerate the two role artifacts using Phase-1 primary membership")
    args = parser.parse_args(argv)
    print("Loading parsed reports...")
    reports = load_all_reports()
    print(f"Loaded {len(reports)} reports")
    if not reports:
        raise SystemExit(f"입력 파일 0건 — {PARSED_DIR} 에 parsed JSON 이 없다. 빈 목록으로 계속하면 "
                         "빈 jsonld 가 정상 결과처럼 저장되므로 여기서 멈춘다")

    # Both role populations preflight before any derived artifact is written.
    registered_agendas = load_registered_role_agendas()
    for report in reports:
        for category in ('fl_summaries', 'moderator_summaries', 'session_notes'):
            for role in report.get(category, []):
                _primary_role_agenda(role, registered_agendas)
    placements = prepare_role_placements(reports)
    summaries = generate_summaries_jsonld(reports, registered_agendas, placements)
    session_notes = generate_session_notes_jsonld(reports, registered_agendas, placements)
    role_evidence = evidence_document(placements.values(), CONTEXT)
    documents = [('summaries.jsonld', summaries), ('session_notes.jsonld', session_notes),
                 ('role_agenda_evidence.jsonld', role_evidence)]
    if args.roles_only:
        _publish_generation(documents)
        return

    # Check if v3 data is available
    has_embedded = any(
        r.get("figures") or r.get("tables") or r.get("charts")
        for r in reports
    )
    print(f"Embedded content: {'available' if has_embedded else 'not available'}")

    # Generate JSON-LD files (Spec: Resolution terminology per Section 4.1)
    print("\nGenerating JSON-LD instances...")

    # Agreements
    agreements = generate_agreements_jsonld(reports)

    # Conclusions
    conclusions = generate_conclusions_jsonld(reports)

    # Working Assumptions
    was = generate_working_assumptions_jsonld(reports)

    # Embedded content
    figures = generate_figures_jsonld(reports)

    tables = generate_tables_jsonld(reports)

    charts = generate_charts_jsonld(reports)
    documents.extend([
        ('resolutions_agreements.jsonld', agreements),
        ('resolutions_conclusions.jsonld', conclusions),
        ('resolutions_working_assumptions.jsonld', was),
        ('figures.jsonld', figures), ('tables.jsonld', tables), ('charts.jsonld', charts),
    ])
    _publish_generation(documents, include_dispositions=True)

    # Count v3-specific properties
    eq_count = sum(
        1 for r in reports
        for dtype in ["agreements", "conclusions", "working_assumptions"]
        for d in r.get(dtype, [])
        if d.get("content_with_equations")
    )
    seq_count = sum(
        1 for r in reports
        for dtype in ["agreements", "conclusions", "working_assumptions"]
        for d in r.get(dtype, [])
        if d.get("sequence", 0) > 0
    )

    # Summary
    resolution_count = (
        len(agreements["@graph"]) +
        len(conclusions["@graph"]) +
        len(was["@graph"])
    )
    role_count = len(summaries["@graph"]) + len(session_notes["@graph"])
    embedded_count = (
        len(figures["@graph"]) +
        len(tables["@graph"]) +
        len(charts["@graph"])
    )
    total = resolution_count + role_count + embedded_count

    print(f"\n{'='*60}")
    print(f"Total instances generated: {total}")
    print("  Resolutions:")
    print(f"    Agreements: {len(agreements['@graph'])}")
    print(f"    Conclusions: {len(conclusions['@graph'])}")
    print(f"    Working Assumptions: {len(was['@graph'])}")
    print(f"    Subtotal: {resolution_count}")
    print(f"    With equations: {eq_count}")
    print(f"    With sequence: {seq_count}")
    print("  Roles:")
    print(f"    Summaries: {len(summaries['@graph'])}")
    print(f"    Session Notes: {len(session_notes['@graph'])}")
    print(f"    Subtotal: {role_count}")
    print("  Embedded Content:")
    print(f"    Figures: {len(figures['@graph'])}")
    print(f"    Tables: {len(tables['@graph'])}")
    print(f"    Charts: {len(charts['@graph'])}")
    print(f"    Subtotal: {embedded_count}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
