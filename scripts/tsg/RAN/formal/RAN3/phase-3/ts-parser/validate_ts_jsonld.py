#!/usr/bin/env python3
"""validate_ts_jsonld.py — release-aware JSON-LD 무결성 검증 (RAN3, Phase-3)

release-키 JSON-LD(`instances/phase-3/{WG}/release-aware/`)를 Spec §10 규칙으로 검증한다.
§10.1 구조 무결성(유일성·부모·대상 존재·자기 참조), §10.1b release 무결성(sectionId/belongsToSpec
release 일치, Section specNumber = 소속 Spec specNumber, cross-release 참조 0, Spec 노드
specInRelease/specRelease/specVersion 정합),
§10.2 parse_summary_release.json 실측 카운트 대조, §10.3 계층 일관성.
RAN3 고유 R6: referencesSpec(Section→Spec)의 동일 release Spec 대상을 검증한다.
--reference-hubs를 지정하면 해당 Phase-1 JSON-LD에서 확인한 추상 Spec hub도 허용한다.

Spec:     docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md §10 (release-aware)
Ontology: tdoc-ontology.ttl (Spec=(specNumber,release), specInRelease/specRelease)
입력:     instances/phase-3/{WG}/release-aware/{sections,ts_tables,ts_figures,spec_extensions}.jsonld
          + parsed_ts/{WG}/parse_summary_release.json (실측 대조 기준)
사용:     python3 scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/validate_ts_jsonld.py [--wg RAN3]
LLM 호출: 없음

Returns exit code 0 if all checks pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import require_core_rdf_targets  # noqa: E402
from ontology.jsonld_context import SPECTRA_NAMESPACE  # noqa: E402
from rdflib import Literal, RDF, URIRef  # noqa: E402

# sectionId = "{specNumber}-{release}-{sectionNumber}"; specNumber may contain
# hyphens (38.101-1). "-Rel-NN-" is the distinctive anchor.
SID_RE = re.compile(r"^(.+?)-(Rel-\d+)-(.+)$")


def uri_to_id(uri: str) -> str:
    """tdoc:section/38.413-Rel-15-5 → 38.413-Rel-15-5"""
    return uri.rsplit("/", 1)[-1]


def split_sid(sid: str):
    """('38.413', 'Rel-15', '5.1.3') 또는 None."""
    m = SID_RE.match(sid)
    return (m.group(1), m.group(2), m.group(3)) if m else None


def spec_uri_release(uri: str) -> str:
    """tdoc:spec/38_413/Rel-15 → 'Rel-15'."""
    return uri.rsplit("/", 1)[-1]


def spec_uri_num(uri: str) -> str:
    """tdoc:spec/38_413/Rel-15 → '38_413'."""
    parts = uri.split("/")
    return parts[-2] if len(parts) >= 2 else ""


def load_jsonld(instances_dir: Path, filename: str) -> dict:
    with open(instances_dir / filename, "r", encoding="utf-8") as f:
        data = json.load(f)
        require_core_rdf_targets(data)
        return data


def load_reference_hubs(path: Path) -> set[str]:
    """Read exact, release-blind Spec identities from the actual Phase-1 output."""
    document = json.loads(path.read_text(encoding="utf-8"))
    rows = document.get("@graph") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("reference hubs require a non-empty JSON-LD @graph")
    hubs, numbers = set(), set()
    for row in rows:
        if not isinstance(row, dict) or row.get("@type") not in ("Spec", "tdoc:Spec"):
            raise ValueError("reference hubs must contain only explicitly typed Spec nodes")
        fields = [key for key in ("specNumber", "tdoc:specNumber") if key in row]
        number = row[fields[0]] if len(fields) == 1 else None
        if not isinstance(number, str) or re.fullmatch(r"\d{2}\.\d{3}(?:-\d+)*", number) is None:
            raise ValueError("reference hub requires one canonical specNumber")
        identity = "tdoc:spec/" + number.replace(".", "_")
        if row.get("@id") != identity:
            raise ValueError("reference hub @id must match its canonical specNumber")
        if identity in hubs or number in numbers:
            raise ValueError("duplicate reference hub @id or specNumber")
        if any(key in row for name in ("specRelease", "inReleaseOf", "specInRelease")
               for key in (name, "tdoc:" + name)):
            raise ValueError("reference hub must be release-blind")
        hubs.add(identity)
        numbers.add(number)
    graph = require_core_rdf_targets(document)
    spec_type = URIRef(SPECTRA_NAMESPACE + "Spec")
    spec_number = URIRef(SPECTRA_NAMESPACE + "specNumber")
    subjects = {URIRef(SPECTRA_NAMESPACE + identity[len("tdoc:"):]) for identity in hubs}
    if set(graph.subjects(RDF.type, spec_type)) != subjects:
        raise ValueError("reference hub RDF Spec targets differ from the declared identities")
    for identity in hubs:
        subject = URIRef(SPECTRA_NAMESPACE + identity[len("tdoc:"):])
        values = list(graph.objects(subject, spec_number))
        expected_number = identity[len("tdoc:spec/"):].replace("_", ".")
        if len(values) != 1 or not isinstance(values[0], Literal) or str(values[0]) != expected_number:
            raise ValueError("reference hub RDF specNumber differs from its declared identity")
        if any(next(graph.objects(subject, URIRef(SPECTRA_NAMESPACE + name)), None) is not None
               for name in ("specRelease", "inReleaseOf", "specInRelease")):
            raise ValueError("reference hub RDF target must be release-blind")
    return hubs


def main():
    ap = argparse.ArgumentParser(description="release-aware TS JSON-LD 검증 (RAN3)")
    ap.add_argument("--wg", default="RAN3")
    ap.add_argument("--reference-hubs", type=Path,
                    help="TS-only 참조의 실제 추상 Spec hub가 담긴 Phase-1 specs.jsonld")
    args = ap.parse_args()
    wg = args.wg
    try:
        reference_hubs = load_reference_hubs(args.reference_hubs) if args.reference_hubs else set()
    except (OSError, ValueError) as error:
        print(f"VALIDATION FAILED: invalid --reference-hubs: {error}")
        sys.exit(1)

    instances_dir = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / wg / "release-aware")
    summary_path = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg / "parse_summary_release.json")

    print("=" * 70)
    print(f"Phase-3 release-aware JSON-LD 검증 — {wg}")
    print("=" * 70)
    print()

    sections = load_jsonld(instances_dir, "sections.jsonld")["@graph"]
    tables = load_jsonld(instances_dir, "ts_tables.jsonld")["@graph"]
    figures = load_jsonld(instances_dir, "ts_figures.jsonld")["@graph"]
    extensions = load_jsonld(instances_dir, "spec_extensions.jsonld")["@graph"]
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    if not sections or not extensions:
        print("VALIDATION FAILED: Section and Spec instances are required; check the parser and JSON-LD generation steps.")
        sys.exit(1)

    errors: list[str] = []

    section_by_id = {s["sectionId"]: s for s in sections}
    all_section_ids = set(section_by_id.keys())

    # =====================================================================
    # §10.1 Integrity Validation (release-agnostic 구조)
    # =====================================================================
    print("[§10.1] Integrity Validation")
    print("-" * 50)

    for label, items, key in [
        ("sectionId", sections, "sectionId"),
        ("tableId", tables, "tableId"),
        ("figureId", figures, "figureId"),
    ]:
        ids = [it[key] for it in items]
        dupes = [i for i, c in Counter(ids).items() if c > 1]
        if dupes:
            errors.append(f"Duplicate {label}: {dupes[:10]}")
            print(f"  FAIL: {len(dupes)} duplicate {label}")
        else:
            print(f"  PASS: All {len(ids)} {label} unique")

    missing_parent = [s["sectionId"] for s in sections
                      if s["level"] > 1 and "parentSection" not in s]
    if missing_parent:
        errors.append(f"Level>1 without parentSection: {missing_parent[:10]}")
        print(f"  FAIL: {len(missing_parent)} sections (level>1) without parentSection")
    else:
        n = sum(1 for s in sections if s["level"] > 1)
        print(f"  PASS: All {n} sections (level>1) have parentSection")

    bad_parent = [(s["sectionId"], uri_to_id(s["parentSection"]))
                  for s in sections if "parentSection" in s
                  and uri_to_id(s["parentSection"]) not in all_section_ids]
    if bad_parent:
        errors.append(f"parentSection targets missing: {bad_parent[:10]}")
        print(f"  FAIL: {len(bad_parent)} parentSection targets not found")
    else:
        print("  PASS: All parentSection targets exist")

    spec_node_ids = {ext["@id"] for ext in extensions}
    no_spec = [s["sectionId"] for s in sections if s.get("belongsToSpec") not in spec_node_ids]
    if no_spec:
        errors.append(f"belongsToSpec targets missing: {no_spec[:10]}")
        print(f"  FAIL: {len(no_spec)} belongsToSpec targets not found")
    else:
        print(f"  PASS: All {len(sections)} belongsToSpec targets exist")

    for label, items, link, idk in [
        ("tableInSection", tables, "tableInSection", "tableId"),
        ("figureInSection", figures, "figureInSection", "figureId"),
    ]:
        bad = [(it[idk], uri_to_id(it[link])) for it in items
               if link in it and uri_to_id(it[link]) not in all_section_ids]
        if bad:
            errors.append(f"{label} targets missing: {bad[:10]}")
            print(f"  FAIL: {len(bad)} {label} targets not found")
        else:
            mapped = sum(1 for it in items if link in it)
            print(f"  PASS: All {mapped} {label} targets exist")

    self_refs, bad_refs = [], []
    for s in sections:
        refs = s.get("referencesSection", [])
        if isinstance(refs, str):
            refs = [refs]
        sid = s["sectionId"]
        for r in refs:
            tid = uri_to_id(r)
            if tid == sid:
                self_refs.append(sid)
            if tid not in all_section_ids:
                bad_refs.append((sid, tid))
    if self_refs:
        errors.append(f"Self-references: {self_refs[:10]}")
        print(f"  FAIL: {len(self_refs)} self-references")
    else:
        print("  PASS: No self-references (Irreflexive)")
    if bad_refs:
        errors.append(f"referencesSection targets missing: {bad_refs[:10]}")
        print(f"  FAIL: {len(bad_refs)} referencesSection targets not found")
    else:
        total_refs = sum(len(s.get("referencesSection", []))
                         for s in sections
                         if isinstance(s.get("referencesSection"), list))
        print(f"  PASS: All {total_refs} referencesSection targets exist")
    print()

    # =====================================================================
    # §10.1b Release Integrity
    # =====================================================================
    print("[§10.1b] Release Integrity")
    print("-" * 50)

    # R1. sectionId가 release 토큰을 포함 (형식 준수)
    bad_fmt = [s["sectionId"] for s in sections if split_sid(s["sectionId"]) is None]
    if bad_fmt:
        errors.append(f"sectionId missing release token: {bad_fmt[:10]}")
        print(f"  FAIL: {len(bad_fmt)} sectionIds without -Rel-NN- token")
    else:
        print(f"  PASS: All {len(sections)} sectionIds carry -Rel-NN- release token")

    # R2. belongsToSpec release == sectionId release (cross-release 오염 0)
    rel_mismatch = []
    for s in sections:
        parts = split_sid(s["sectionId"])
        if not parts:
            continue
        _, sid_rel, _ = parts
        spec_rel = spec_uri_release(s["belongsToSpec"])
        if sid_rel != spec_rel:
            rel_mismatch.append((s["sectionId"], spec_rel))
    if rel_mismatch:
        errors.append(f"belongsToSpec release != sectionId release: {rel_mismatch[:10]}")
        print(f"  FAIL: {len(rel_mismatch)} sections with release mismatch")
    else:
        print("  PASS: belongsToSpec release == sectionId release (all)")

    # R3. belongsToSpec specNumber == sectionId specNumber
    spec_mismatch = []
    for s in sections:
        parts = split_sid(s["sectionId"])
        if not parts:
            continue
        sid_spec, _, _ = parts
        if sid_spec.replace(".", "_") != spec_uri_num(s["belongsToSpec"]):
            spec_mismatch.append((s["sectionId"], s["belongsToSpec"]))
    if spec_mismatch:
        errors.append(f"belongsToSpec specNumber mismatch: {spec_mismatch[:10]}")
        print(f"  FAIL: {len(spec_mismatch)} sections with specNumber mismatch")
    else:
        print("  PASS: belongsToSpec specNumber == sectionId specNumber (all)")

    # R3b. Section.specNumber == 소속 Spec 노드의 specNumber (정의: scripts/common/common/section_spec_number.py)
    spec_numbers = {ext["@id"]: ext.get("specNumber") for ext in extensions}
    copy_mismatch = [(s["sectionId"], s.get("specNumber"), spec_numbers.get(s.get("belongsToSpec")))
                     for s in sections
                     if s.get("specNumber") is None
                     or s.get("specNumber") != spec_numbers.get(s.get("belongsToSpec"))]
    if copy_mismatch:
        errors.append(f"Section specNumber missing or != owner Spec specNumber: {copy_mismatch[:10]}")
        print(f"  FAIL: {len(copy_mismatch)} sections without the owner Spec specNumber")
    else:
        print("  PASS: Section specNumber == owner Spec specNumber (all)")

    # R4. cross-release 참조 누출 0 (referencesSection target release == source release)
    cross_rel_refs = []
    for s in sections:
        src = split_sid(s["sectionId"])
        if not src:
            continue
        src_rel = src[1]
        refs = s.get("referencesSection", [])
        if isinstance(refs, str):
            refs = [refs]
        for r in refs:
            tgt = split_sid(uri_to_id(r))
            if tgt and tgt[1] != src_rel:
                cross_rel_refs.append((s["sectionId"], uri_to_id(r)))
    if cross_rel_refs:
        errors.append(f"cross-release reference edges: {cross_rel_refs[:10]}")
        print(f"  FAIL: {len(cross_rel_refs)} references cross release boundary")
    else:
        print("  PASS: All references stay within same release")

    # R5. Spec 노드 specInRelease/specRelease/specVersion 정합
    bad_spec_node = []
    for ext in extensions:
        rel_str = ext.get("specRelease")
        in_rel = ext.get("specInRelease", "")
        spec_seg_rel = spec_uri_release(ext["@id"])
        if not rel_str or not in_rel:
            bad_spec_node.append((ext["@id"], "missing specRelease/specInRelease"))
        elif in_rel != f"tdoc:release/{rel_str.replace('-', '_')}":
            bad_spec_node.append((ext["@id"], f"specInRelease={in_rel} vs {rel_str}"))
        elif spec_seg_rel != rel_str:
            bad_spec_node.append((ext["@id"], f"IRI release {spec_seg_rel} vs {rel_str}"))
        elif not ext.get("specVersion"):
            # 생성기는 cover 를 못 읽은 release 에 specVersion 을 싣지 않는다 — 그 노드는 버전을 잃는다.
            bad_spec_node.append((ext["@id"], "missing specVersion (cover 미판독)"))
    if bad_spec_node:
        errors.append(f"Spec node release/version inconsistency: {bad_spec_node[:10]}")
        print(f"  FAIL: {len(bad_spec_node)} Spec nodes with release/version inconsistency")
    else:
        print(f"  PASS: All {len(extensions)} Spec nodes consistent (specInRelease/specRelease/IRI/specVersion)")

    # R6. 기본은 동일 release variant. 명시한 실제 Phase-1 hub는 정확한 IRI로만 허용.
    bad_refspec = []
    total_refspec = 0
    for s in sections:
        src = split_sid(s["sectionId"])
        if not src:
            continue
        src_rel = src[1]
        rspec = s.get("referencesSpec", [])
        if isinstance(rspec, str):
            rspec = [rspec]
        for r in rspec:
            total_refspec += 1
            if r in reference_hubs:
                continue
            tgt_rel = spec_uri_release(r)
            if tgt_rel != src_rel:
                bad_refspec.append((s["sectionId"], r, "release mismatch"))
            elif r not in spec_node_ids:
                bad_refspec.append((s["sectionId"], r, "target Spec node missing"))
    if bad_refspec:
        errors.append(f"referencesSpec integrity: {bad_refspec[:10]}")
        print(f"  FAIL: {len(bad_refspec)} referencesSpec edges invalid (of {total_refspec})")
    else:
        targets = "within-release or verified abstract hubs" if args.reference_hubs else "within-release"
        print(f"  PASS: All {total_refspec} referencesSpec edges {targets} & target exists")
    print()

    # =====================================================================
    # §10.2 Statistics — parse_summary_release.json 실측 대조 (grounded)
    # =====================================================================
    print("[§10.2] Statistics (vs parse_summary_release.json)")
    print("-" * 50)
    tot = summary["total"]
    for label, got, exp in [
        ("Sections", len(sections), tot["sections"]),
        ("TSTable", len(tables), tot["tables"]),
        ("TSFigure", len(figures), tot["figures"]),
        ("Spec nodes", len(extensions), tot["spec_releases"]),
    ]:
        if got == exp:
            print(f"  PASS: {label}: {got} == summary {exp}")
        else:
            errors.append(f"{label} count {got} != summary {exp}")
            print(f"  FAIL: {label}: {got} != summary {exp}")

    # level-1 count == hasSection edges
    level1 = [s for s in sections if s["level"] == 1]
    total_has = sum(len(ext.get("hasSection", [])) for ext in extensions
                    if isinstance(ext.get("hasSection"), list))
    if len(level1) == total_has:
        print(f"  PASS: Level-1 {len(level1)} == hasSection edges {total_has}")
    else:
        errors.append(f"Level-1 {len(level1)} != hasSection {total_has}")
        print(f"  FAIL: Level-1 {len(level1)} != hasSection {total_has}")

    orphans = [s["sectionId"] for s in sections
               if s["level"] > 1 and "parentSection" not in s]
    if orphans:
        errors.append(f"Orphan sections: {orphans[:10]}")
        print(f"  FAIL: {len(orphans)} orphan sections")
    else:
        print("  PASS: No orphan sections")

    # per-(spec,release) 카운트 대조
    per = summary.get("per_spec_release", {})
    sec_by_specrel: dict[str, int] = defaultdict(int)
    for s in sections:
        parts = split_sid(s["sectionId"])
        if parts:
            sec_by_specrel[f"{parts[0]}_{parts[1]}"] += 1
    per_mismatch = []
    for key, info in per.items():
        if sec_by_specrel.get(key, 0) != info["sections"]:
            per_mismatch.append((key, sec_by_specrel.get(key, 0), info["sections"]))
    if per_mismatch:
        errors.append(f"per-(spec,release) section mismatch: {per_mismatch[:10]}")
        print(f"  FAIL: {len(per_mismatch)} (spec,release) section count mismatches")
    else:
        print(f"  PASS: All {len(per)} (spec,release) section counts match summary")
    print()

    # =====================================================================
    # §10.3 Hierarchy Consistency
    # =====================================================================
    print("[§10.3] Hierarchy Consistency")
    print("-" * 50)

    level_violations = []
    for s in sections:
        children = s.get("hasSubSection", [])
        if isinstance(children, str):
            children = [children]
        for c in children:
            child = section_by_id.get(uri_to_id(c))
            if child and child["level"] != s["level"] + 1:
                level_violations.append((s["sectionId"], s["level"],
                                         uri_to_id(c), child["level"]))
    if level_violations:
        errors.append(f"Child level != parent level + 1: {level_violations[:10]}")
        print(f"  FAIL: {len(level_violations)} child levels != parent level + 1")
    else:
        print("  PASS: All child levels = parent level + 1")

    l1_with_parent = [s["sectionId"] for s in sections
                      if s["level"] == 1 and "parentSection" in s]
    if l1_with_parent:
        errors.append(f"Level-1 with parentSection: {l1_with_parent[:10]}")
        print(f"  FAIL: {len(l1_with_parent)} level-1 sections have parentSection")
    else:
        print(f"  PASS: All {len(level1)} level-1 sections have no parentSection")

    empty_specs = [ext["@id"] for ext in extensions if not ext.get("hasSection")]
    if empty_specs:
        errors.append(f"Spec nodes without top-level hasSection: {empty_specs[:10]}")
        print(f"  FAIL: {len(empty_specs)} Spec nodes without top-level hasSection")

    has_section_ids = {uri_to_id(u) for ext in extensions
                       for u in ext.get("hasSection", [])}
    non_l1 = [sid for sid in has_section_ids
              if (sec := section_by_id.get(sid)) and sec["level"] != 1]
    if non_l1:
        errors.append(f"Non-level-1 in hasSection: {non_l1[:10]}")
        print(f"  FAIL: {len(non_l1)} non-level-1 sections in hasSection")
    else:
        print("  PASS: Only level-1 sections in hasSection")

    # Check the actual Spec -> level-1 Section pairs as well as their count.
    # Equal counts alone can hide missing, duplicated or cross-Spec targets.
    has_section_edges = set()
    for ext in extensions:
        targets = ext.get("hasSection", [])
        if isinstance(targets, str):
            targets = [targets]
        has_section_edges.update((ext["@id"], uri_to_id(target)) for target in targets)
    expected_section_edges = {(sec["belongsToSpec"], sec["sectionId"]) for sec in level1}
    if has_section_edges != expected_section_edges:
        mismatch = sorted(has_section_edges.symmetric_difference(expected_section_edges))
        errors.append(f"hasSection/belongsToSpec level-1 mismatch: {mismatch[:10]}")
        print(f"  FAIL: hasSection level-1 membership mismatch ({len(mismatch)} pairs)")
    else:
        print(f"  PASS: hasSection matches every level-1 Section's Spec ({len(has_section_edges)} pairs)")

    # inverse symmetry checks
    def symmetry(fwd_key, items_fwd, inv_link, items_inv, inv_id, name):
        fwd, inv = set(), set()
        for s in items_fwd:
            sid = s["sectionId"]
            vals = s.get(fwd_key, [])
            if isinstance(vals, str):
                vals = [vals]
            for v in vals:
                fwd.add((sid, uri_to_id(v)))
        for it in items_inv:
            if inv_link in it:
                inv.add((uri_to_id(it[inv_link]), it[inv_id]))
        if fwd != inv:
            diff = fwd.symmetric_difference(inv)
            errors.append(f"{name} asymmetry: {len(diff)} edges")
            print(f"  FAIL: {name} asymmetry ({len(diff)} edges)")
        else:
            print(f"  PASS: {name} symmetric ({len(fwd)} edges)")

    symmetry("hasSubSection", sections, "parentSection", sections, "sectionId",
             "hasSubSection/parentSection")
    symmetry("containsTable", sections, "tableInSection", tables, "tableId",
             "containsTable/tableInSection")
    symmetry("containsFigure", sections, "figureInSection", figures, "figureId",
             "containsFigure/figureInSection")
    print()

    # =====================================================================
    # Per-(spec,release) Breakdown
    # =====================================================================
    print("[Per-(spec,release) Breakdown]")
    print("-" * 50)
    tbl_by_specrel: dict[str, int] = defaultdict(int)
    for t in tables:
        if "tableInSection" in t:
            sid = uri_to_id(t["tableInSection"])
            parts = split_sid(sid)
            if parts:
                tbl_by_specrel[f"{parts[0]}_{parts[1]}"] += 1
    fig_by_specrel: dict[str, int] = defaultdict(int)
    void_by_specrel: dict[str, int] = defaultdict(int)
    for s in sections:
        parts = split_sid(s["sectionId"])
        if not parts:
            continue
        k = f"{parts[0]}_{parts[1]}"
        if s.get("containsFigure"):
            fig_by_specrel[k] += len(s["containsFigure"])
        if s.get("isVoid"):
            void_by_specrel[k] += 1

    print(f"  {'spec_release':<22} {'Sec':>5} {'Tbl':>5} {'Fig':>5} {'Void':>5}")
    print(f"  {'-'*22} {'-'*5:>5} {'-'*5:>5} {'-'*5:>5} {'-'*5:>5}")
    for key in sorted(sec_by_specrel.keys()):
        print(f"  {key:<22} {sec_by_specrel[key]:>5} {tbl_by_specrel.get(key,0):>5} "
              f"{fig_by_specrel.get(key,0):>5} {void_by_specrel.get(key,0):>5}")

    # release coverage (INFO)
    rels = sorted({split_sid(s["sectionId"])[1] for s in sections
                   if split_sid(s["sectionId"])})
    specs = sorted({split_sid(s["sectionId"])[0] for s in sections
                    if split_sid(s["sectionId"])})
    print(f"\n  Specs: {len(specs)} | Releases: {', '.join(rels)}")
    print()

    # =====================================================================
    # Final Result
    # =====================================================================
    print("=" * 70)
    if errors:
        print(f"VALIDATION FAILED: {len(errors)} error(s)")
        for e in errors:
            print(f"  ERROR: {e}")
    else:
        print("VALIDATION PASSED")
    print("=" * 70)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
