#!/usr/bin/env python3
"""generate_ts_jsonld.py — release-aware JSON-LD 생성 (RAN3, Phase-3)

release-키 parsed TS(ts_{spec}_{release}.json)에서 Section/TSTable/TSFigure/Spec
인스턴스를 JSON-LD로 생성한다. Spec IRI = tdoc:spec/{num_}/{release},
Spec 노드에 specInRelease(→tdoc:release/Rel_NN)·specRelease·specVersion 부착.
sectionId가 이미 release를 포함하므로 section/table/figure URI는 그대로 prefix만 붙인다.
RAN3 고유: referencesSpec(Section→Spec, TS-only 참조)는 동일 release Spec IRI로 매핑.

Spec:     docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md (release-aware §7-§9)
Ontology: tdoc-ontology.ttl (Spec=(specNumber,release), specInRelease/specRelease)
입력:     ontology/output/tsg/RAN/formal/parsed_ts/RAN3/ts_{spec}_{release}.json
출력:     ontology/output/tsg/RAN/formal/instances/phase-3/RAN3/release-aware/{sections,ts_tables,
          ts_figures,spec_extensions}.jsonld
사용:     python3 scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/generate_ts_jsonld.py [--wg RAN3]
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import publish_json_set  # noqa: E402

CONTEXT = {
    "@vocab": "https://w3id.org/spectra#",
    "tdoc": "https://w3id.org/spectra#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "belongsToSpec": {"@id": "tdoc:belongsToSpec", "@type": "@id"},
    "hasSection": {"@id": "tdoc:hasSection", "@type": "@id"},
    "parentSection": {"@id": "tdoc:parentSection", "@type": "@id"},
    "hasSubSection": {"@id": "tdoc:hasSubSection", "@type": "@id"},
    "referencesSection": {"@id": "tdoc:referencesSection", "@type": "@id"},
    "referencedBySection": {"@id": "tdoc:referencedBySection", "@type": "@id"},
    "referencesSpec": {"@id": "tdoc:referencesSpec", "@type": "@id"},  # RAN3 고유
    "containsTable": {"@id": "tdoc:containsTable", "@type": "@id"},
    "containsFigure": {"@id": "tdoc:containsFigure", "@type": "@id"},
    "tableInSection": {"@id": "tdoc:tableInSection", "@type": "@id"},
    "figureInSection": {"@id": "tdoc:figureInSection", "@type": "@id"},
    "specInRelease": {"@id": "tdoc:specInRelease", "@type": "@id"},
}


# ---------------------------------------------------------------------------
# URI generators (Spec §3.2, release-aware)
# ---------------------------------------------------------------------------
def section_uri(section_id: str) -> str:
    """tdoc:section/38.413-Rel-15-5.1.3.2 (sectionId가 이미 release 포함)."""
    return f"tdoc:section/{section_id}"


def table_uri(table_id: str) -> str:
    return f"tdoc:ts_table/{table_id}"


def figure_uri(figure_id: str) -> str:
    return f"tdoc:ts_figure/{figure_id}"


def spec_uri(spec_number: str, release: str) -> str:
    """tdoc:spec/38_413/Rel-15 (one node per (specNumber, release))."""
    return f"tdoc:spec/{spec_number.replace('.', '_')}/{release}"


def release_uri(release: str) -> str:
    """기존 Release 노드와 같은 IRI 형식(tdoc:release/Rel_15)을 생성한다."""
    return f"tdoc:release/{release.replace('-', '_')}"


# ---------------------------------------------------------------------------
# Load release-keyed parsed TS
# ---------------------------------------------------------------------------
def load_all_parsed(parsed_dir: Path) -> list[dict]:
    """release-키 파일(ts_{spec}_Rel-NN.json)만 로드한다."""
    results = []
    for path in sorted(parsed_dir.glob("ts_*_Rel-*.json")):
        with open(path, "r", encoding="utf-8") as f:
            results.append(json.load(f))
    return results


# ---------------------------------------------------------------------------
# Reverse indices (Spec §6.1)
# ---------------------------------------------------------------------------
def build_referenced_by(parsed_list: list[dict]) -> dict[str, list[str]]:
    rev: dict[str, list[str]] = defaultdict(list)
    for ts in parsed_list:
        for sec in ts["sections"]:
            for tgt in sec.get("references", []):
                rev[tgt].append(sec["sectionId"])
    return dict(rev)


def build_contains(parsed_list: list[dict], key: str, id_key: str) -> dict[str, list[str]]:
    rev: dict[str, list[str]] = defaultdict(list)
    for ts in parsed_list:
        for el in ts[key]:
            if el.get("sectionId"):
                rev[el["sectionId"]].append(el[id_key])
    return dict(rev)


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------
def generate_sections(parsed_list, referenced_by, contains_table, contains_figure) -> dict:
    instances = []
    for ts in parsed_list:
        release = ts["release"]
        spec_ref = spec_uri(ts["spec_number"], release)
        for sec in ts["sections"]:
            sid = sec["sectionId"]
            inst: dict = {
                "@id": section_uri(sid),
                "@type": "Section",
                "sectionId": sid,
                "sectionNumber": sec["sectionNumber"],
                "sectionTitle": sec["sectionTitle"],
                "level": sec["level"],
                "isVoid": sec["isVoid"],
                "belongsToSpec": spec_ref,
                # 소속 Spec 의 specNumber 사본 (정의: scripts/common/common/section_spec_number.py)
                "specNumber": ts["spec_number"],
            }
            if sec["parentSectionId"]:
                inst["parentSection"] = section_uri(sec["parentSectionId"])
            if sec["childSectionIds"]:
                inst["hasSubSection"] = [section_uri(c) for c in sec["childSectionIds"]]
            if sec.get("references"):
                inst["referencesSection"] = [section_uri(r) for r in sec["references"]]
            # RAN3 고유: referencesSpec (Section→Spec TS-only) — 동일 release Spec IRI로 매핑
            if sec.get("referencesSpec"):
                inst["referencesSpec"] = [spec_uri(s, release) for s in sec["referencesSpec"]]
            if sid in referenced_by:
                inst["referencedBySection"] = [section_uri(r) for r in referenced_by[sid]]
            if sid in contains_table:
                inst["containsTable"] = [table_uri(t) for t in contains_table[sid]]
            if sid in contains_figure:
                inst["containsFigure"] = [figure_uri(f) for f in contains_figure[sid]]
            instances.append(inst)
    return {"@context": CONTEXT, "@graph": instances}


def generate_tables(parsed_list) -> dict:
    instances = []
    for ts in parsed_list:
        for tbl in ts["tables"]:
            inst: dict = {
                "@id": table_uri(tbl["tableId"]),
                "@type": "TSTable",
                "tableId": tbl["tableId"],
                "tableNumber": tbl["tableNumber"],
            }
            if tbl.get("tableCaption"):
                inst["tableCaption"] = tbl["tableCaption"]
            if tbl.get("sectionId"):
                inst["tableInSection"] = section_uri(tbl["sectionId"])
            instances.append(inst)
    return {"@context": CONTEXT, "@graph": instances}


def generate_figures(parsed_list) -> dict:
    instances = []
    for ts in parsed_list:
        for fig in ts["figures"]:
            inst: dict = {
                "@id": figure_uri(fig["figureId"]),
                "@type": "TSFigure",
                "figureId": fig["figureId"],
                "figureNumber": fig["figureNumber"],
            }
            if fig.get("figureCaption"):
                inst["figureCaption"] = fig["figureCaption"]
            if fig.get("sectionId"):
                inst["figureInSection"] = section_uri(fig["sectionId"])
            instances.append(inst)
    return {"@context": CONTEXT, "@graph": instances}


def generate_spec_extensions(parsed_list) -> dict:
    """Spec 노드 = (specNumber, release). hasSection(level-1) + specInRelease/
    specRelease/specVersion."""
    instances = []
    for ts in parsed_list:
        spec_num = ts["spec_number"]
        release = ts["release"]
        level1 = [s["sectionId"] for s in ts["sections"] if s["level"] == 1]
        inst = {
            "@id": spec_uri(spec_num, release),
            "@type": "Spec",
            "specNumber": spec_num,
            "inReleaseOf": f"tdoc:spec/{spec_num.replace('.', '_')}",
            "specInRelease": release_uri(release),   # → Release 노드
            "specRelease": release,                  # denormalized 'Rel-NN'
        }
        if level1:
            inst["hasSection"] = [section_uri(sid) for sid in level1]
        if ts.get("specVersion") and ts["specVersion"] != "unknown":
            inst["specVersion"] = ts["specVersion"]
        instances.append(inst)
    return {"@context": CONTEXT, "@graph": instances}


def save_jsonld(data: dict, out_dir: Path, filename: str, wg: str = "RAN3") -> None:
    out_path = out_dir / filename
    publish_json_set([(out_path, canonical_document(data, wg=wg))])
    print(f"  {filename}: {len(data['@graph'])} instances "
          f"({out_path.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    ap = argparse.ArgumentParser(description="release-aware TS JSON-LD 생성 (RAN3)")
    ap.add_argument("--wg", default="RAN3")
    args = ap.parse_args()
    wg = args.wg

    parsed_dir = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg
    out_dir = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / wg / "release-aware"

    print("=" * 70)
    print(f"Phase-3 release-aware JSON-LD 생성 — {wg}")
    print("=" * 70)

    parsed_list = load_all_parsed(parsed_dir)
    print(f"\n[1/5] Loaded {len(parsed_list)} release-keyed TS files")
    if not parsed_list:
        # 입력이 없으면 빈 그래프로 기존 산출물을 덮어쓰지 않고 실패로 끝낸다(호출자는 종료 코드만 본다).
        sys.exit(f"ERROR: {parsed_dir} 에 ts_*_Rel-*.json 이 없습니다")
    out_dir.mkdir(parents=True, exist_ok=True)

    referenced_by = build_referenced_by(parsed_list)
    contains_table = build_contains(parsed_list, "tables", "tableId")
    contains_figure = build_contains(parsed_list, "figures", "figureId")
    print(f"[2/5] referencedBy={len(referenced_by)} containsTable={len(contains_table)} "
          f"containsFigure={len(contains_figure)}")

    print("[3/5] Sections...")
    sections = generate_sections(parsed_list, referenced_by, contains_table, contains_figure)

    print("[4/5] Tables/Figures...")
    tables = generate_tables(parsed_list)
    figures = generate_figures(parsed_list)

    print("[5/5] Spec extensions (release-aware)...")
    extensions = generate_spec_extensions(parsed_list)
    publish_json_set([(out_dir / name, canonical_document(data, wg=wg))
                      for name, data in (("sections.jsonld", sections),
                                         ("ts_tables.jsonld", tables),
                                         ("ts_figures.jsonld", figures),
                                         ("spec_extensions.jsonld", extensions))])

    n_spec = len(extensions["@graph"])
    releases = sorted({ts["release"] for ts in parsed_list})
    ref_spec_count = sum(
        len(inst.get("referencesSpec", [])) for inst in sections["@graph"]
        if isinstance(inst.get("referencesSpec"), list))
    print("\n" + "=" * 70)
    print(f"  Spec nodes (specNumber×release): {n_spec} | releases: {', '.join(releases)}")
    print(f"  Sections: {len(sections['@graph'])} | Tables: {len(tables['@graph'])} | "
          f"Figures: {len(figures['@graph'])} | referencesSpec: {ref_spec_count}")
    print(f"  Output: {out_dir}")
    print("=" * 70)


if __name__ == "__main__":
    main()
