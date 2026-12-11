#!/usr/bin/env python3
"""validate_release_integrity.py — release-aware parsed-JSON 무결성 검증 (RAN4, Phase-3 Stage 4)

release-키 parsed JSON(`ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_*_Rel-*.json` +
parse_summary_release.json)을 직접 읽어 구조 무결성 + Release Integrity(R1~R6)를 검증한다.
RAN4는 generate_ts_jsonld.py가 없고 neo4j 로더가 parsed JSON을 직접 소비하므로, 검증도
JSON-LD가 아니라 parsed JSON을 대상으로 한다. RAN2 validate_ts_jsonld.py §10.1b R1~R6과
등가의 검사를 parsed JSON 기준으로 재구현.

⚠️ 하이픈 spec(38.101-1 등): sectionId = `38.101-1-Rel-15-5.2`. release-token 앵커 regex =
`-(Rel-\\d+)-`, spec 분리는 `rsplit` 기반(split on '-Rel-' → [0]).

Spec:     docs/tsg/RAN/formal/RAN4/phase-3/design-spec/tdoc_ontology_specs(TS).md §10 (release-aware)
Ontology: tdoc-ontology.ttl (Spec=(specNumber,release))
Cycle:    release-aware-redesign (RAN1 pilot → RAN4)
배경:     기존 validate는 단일-release 카운트 임계값 가정. release별 다버전으로 무효화.
          RAN4 파이프라인은 parsed JSON 직접 적재 → 검증 대상도 parsed JSON.
입력:     ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_{spec}_{release}.json + parse_summary_release.json
사용:     python3 scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/validate_release_integrity.py [--wg RAN4]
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

# sectionId = "{specNumber}-{release}-{sectionNumber}"; specNumber may contain
# hyphens (38.101-1). "-Rel-NN-" is the distinctive anchor.
SID_RE = re.compile(r"^(.+?)-(Rel-\d+)-(.+)$")


def split_sid(sid: str):
    """('38.101-1', 'Rel-15', '5.2') 또는 None. 하이픈 spec 안전 (non-greedy 앞부분 +
    명시 release 앵커). spec에 release 토큰이 없으므로 첫 '-Rel-NN-' 가 유일 분리점."""
    m = SID_RE.match(sid)
    return (m.group(1), m.group(2), m.group(3)) if m else None


def load_release_files(parsed_dir: Path) -> list[tuple[Path, dict]]:
    """ts_{spec}_Rel-*.json 전부 로드 (parse_summary_release.json 제외)."""
    out = []
    for p in sorted(parsed_dir.glob("ts_*_Rel-*.json")):
        with open(p, "r", encoding="utf-8") as f:
            out.append((p, json.load(f)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="release-aware parsed-JSON 무결성 검증 (RAN4)")
    ap.add_argument("--wg", default="RAN4")
    args = ap.parse_args()
    wg = args.wg

    parsed_dir = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg
    summary_path = parsed_dir / "parse_summary_release.json"

    print("=" * 70)
    print(f"Stage 4 (release-aware): Validate parsed JSON — {wg}")
    print("=" * 70)
    print()

    files = load_release_files(parsed_dir)
    if not files:
        print(f"FAIL: no ts_*_Rel-*.json files in {parsed_dir}")
        sys.exit(1)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    errors: list[str] = []
    warnings: list[str] = []

    # 전 파일 집계
    all_specrels = {}   # "{spec}_{release}" -> data
    file_release = {}   # path -> release derived from filename (dir release)
    spec_release_set: set[tuple[str, str]] = set()
    # release-wide section-id 집계: Section→Section references는 같은 release의
    # 다른 spec 파일을 가리킬 수 있으므로(parser가 release-scoped로 resolve) per-file이
    # 아니라 release 단위 section-id 집합으로 target 존재를 검사해야 한다.
    release_section_ids: dict[str, set] = {}
    for path, data in files:
        key = f"{data['spec_number']}_{data['release']}"
        if key in all_specrels:
            errors.append(f"{path.name}: duplicate spec/release input: {key}")
        if path.name != f"ts_{key}.json":
            errors.append(f"{path.name}: filename does not match declared spec/release: {key}")
        if not data["sections"]:
            errors.append(f"{path.name}: no parsed sections")
        all_specrels[key] = data
        spec_release_set.add((data["spec_number"], data["release"]))
        release_section_ids.setdefault(data["release"], set()).update(
            s["sectionId"] for s in data["sections"]
        )
        # filename: ts_{spec}_{Rel-NN}.json → 마지막 '_Rel-' 기준
        stem = path.stem  # ts_38.101-1_Rel-15
        m = re.search(r"_(Rel-\d+)$", stem)
        file_release[path] = m.group(1) if m else None

    # =====================================================================
    # §1 Integrity Validation (구조; 각 파일 내 uniqueness, parent/target 존재)
    # =====================================================================
    print("[§1] Integrity Validation (per-file structure)")
    print("-" * 60)

    # sectionId/tableId/figureId uniqueness — 각 파일 내 (release-키라 파일 간은 자연 분리)
    dup_section = dup_table = dup_figure = 0
    for path, data in files:
        for label, items, key, hit in [
            ("sectionId", data["sections"], "sectionId", "sec"),
            ("tableId", data["tables"], "tableId", "tbl"),
            ("figureId", data["figures"], "figureId", "fig"),
        ]:
            ids = [it[key] for it in items]
            dupes = [i for i, c in Counter(ids).items() if c > 1]
            if dupes:
                errors.append(f"{path.name}: duplicate {label}: {dupes[:5]}")
                if hit == "sec":
                    dup_section += len(dupes)
                elif hit == "tbl":
                    dup_table += len(dupes)
                else:
                    dup_figure += len(dupes)
    if dup_section == 0:
        print(f"  PASS: sectionId unique within each of {len(files)} files")
    else:
        print(f"  FAIL: {dup_section} duplicate sectionId(s)")
    if dup_table == 0:
        print(f"  PASS: tableId unique within each file")
    else:
        print(f"  FAIL: {dup_table} duplicate tableId(s)")
    if dup_figure == 0:
        print(f"  PASS: figureId unique within each file")
    else:
        print(f"  FAIL: {dup_figure} duplicate figureId(s)")

    # parentSectionId 존재 (같은 파일 내), non-root만
    bad_parent = 0
    for path, data in files:
        ids = {s["sectionId"] for s in data["sections"]}
        for s in data["sections"]:
            pid = s.get("parentSectionId")
            if pid is not None and pid not in ids:
                bad_parent += 1
                errors.append(f"{path.name}: parentSectionId not found: {pid}")
    if bad_parent == 0:
        print(f"  PASS: all non-root parentSectionId targets exist within file")
    else:
        print(f"  FAIL: {bad_parent} parentSectionId target(s) missing")

    # non-root section: level>1 must have parentSectionId
    missing_parent = 0
    for path, data in files:
        for s in data["sections"]:
            if s["level"] > 1 and not s.get("parentSectionId"):
                missing_parent += 1
                warnings.append(f"{path.name}: level>1 without parent: {s['sectionId']}")
    if missing_parent == 0:
        print(f"  PASS: all level>1 sections have a parentSectionId")
    else:
        print(f"  WARN: {missing_parent} level>1 section(s) without parentSectionId")

    # 명세 §parentSection 계약: 최상위 Section 은 parentSection = null(level 1), parentSection 은
    # Irreflexive · Asymmetric. 공통 절 계층(`ts_section_number.build_hierarchy`)이 번호 조상과
    # 스타일 대체 부모를 함께 쓰면 두 절이 서로를 부모로 가질 수 있는데, 위 존재 검사는 이를 통과시킨다.
    # 길이 3 이상의 고리는 이 계약이 금지하는 것이 아니므로 여기서 보지 않는다.
    level1_with_parent = self_parent = mutual_parent = 0
    for path, data in files:
        parent = {s["sectionId"]: s.get("parentSectionId") for s in data["sections"]}
        for s in data["sections"]:
            sid, pid = s["sectionId"], s.get("parentSectionId")
            if not pid:
                continue
            if s["level"] == 1:
                level1_with_parent += 1
                errors.append(f"{path.name}: level-1 section with parentSectionId: {sid} -> {pid}")
            if pid == sid:
                self_parent += 1
                errors.append(f"{path.name}: section is its own parent: {sid}")
            elif parent.get(pid) == sid and sid < pid:
                mutual_parent += 1
                errors.append(f"{path.name}: mutual parentSectionId: {sid} <-> {pid}")
    if level1_with_parent == 0:
        print("  PASS: no level-1 section has a parentSectionId")
    else:
        print(f"  FAIL: {level1_with_parent} level-1 section(s) with parentSectionId")
    if self_parent + mutual_parent == 0:
        print("  PASS: parentSectionId irreflexive and asymmetric")
    else:
        print(f"  FAIL: {self_parent} self-parent, {mutual_parent} mutual-parent pair(s)")

    # table/figure sectionId targets exist within same file
    bad_tf_target = 0
    for path, data in files:
        ids = {s["sectionId"] for s in data["sections"]}
        for t in data["tables"]:
            tgt = t.get("sectionId")
            if tgt is not None and tgt not in ids:
                bad_tf_target += 1
                errors.append(f"{path.name}: tableId {t['tableId']} -> missing section {tgt}")
        for f in data["figures"]:
            tgt = f.get("sectionId")
            if tgt is not None and tgt not in ids:
                bad_tf_target += 1
                errors.append(f"{path.name}: figureId {f['figureId']} -> missing section {tgt}")
    if bad_tf_target == 0:
        print(f"  PASS: all table/figure sectionId targets exist within file")
    else:
        print(f"  FAIL: {bad_tf_target} table/figure section target(s) missing")

    # references (Section→Section) targets exist within the same RELEASE
    # (intra-spec 대다수 + cross-spec 소수; 둘 다 같은 release 안에서 resolve 되어야 한다.
    #  cross-release leak는 R4에서 별도 검사.)
    bad_ref_target = 0
    self_ref = 0
    for path, data in files:
        rel = data["release"]
        rel_ids = release_section_ids[rel]
        for s in data["sections"]:
            sid = s["sectionId"]
            for r in s.get("references", []):
                if r == sid:
                    self_ref += 1
                if r not in rel_ids:
                    bad_ref_target += 1
                    errors.append(f"{path.name}: references target missing: {sid} -> {r}")
    if bad_ref_target == 0:
        print(f"  PASS: all referencesSection targets exist within same release")
    else:
        print(f"  FAIL: {bad_ref_target} referencesSection target(s) missing")
    if self_ref == 0:
        print(f"  PASS: no self-references (irreflexive)")
    else:
        errors.append(f"{self_ref} self-reference(s)")
        print(f"  FAIL: {self_ref} self-reference(s)")
    print()

    # =====================================================================
    # §2 Release Integrity (R1~R6)
    # =====================================================================
    print("[§2] Release Integrity (R1~R6)")
    print("-" * 60)

    # R1: every sectionId carries a -Rel-NN- token
    r1_bad = 0
    for path, data in files:
        for s in data["sections"]:
            if split_sid(s["sectionId"]) is None:
                r1_bad += 1
                errors.append(f"R1 {path.name}: sectionId without -Rel-NN-: {s['sectionId']}")
    if r1_bad == 0:
        n = sum(len(d["sections"]) for _, d in files)
        print(f"  PASS: R1 — all {n} sectionIds carry a -Rel-NN- token")
    else:
        print(f"  FAIL: R1 — {r1_bad} sectionId(s) without -Rel-NN- token")

    # R2: every sectionId in ts_{spec}_{release}.json carries exactly {release}
    r2_bad = 0
    for path, data in files:
        frel = data["release"]
        for s in data["sections"]:
            parts = split_sid(s["sectionId"])
            if not parts or parts[1] != frel:
                r2_bad += 1
                errors.append(f"R2 {path.name}: sectionId release != {frel}: {s['sectionId']}")
    if r2_bad == 0:
        print(f"  PASS: R2 — every sectionId carries its file's release")
    else:
        print(f"  FAIL: R2 — {r2_bad} sectionId(s) with wrong release")

    # R3: every sectionId carries the file's {spec} number (hyphen-safe)
    r3_bad = 0
    for path, data in files:
        fspec = data["spec_number"]
        for s in data["sections"]:
            parts = split_sid(s["sectionId"])
            if not parts or parts[0] != fspec:
                r3_bad += 1
                errors.append(f"R3 {path.name}: sectionId spec != {fspec}: {s['sectionId']}")
    if r3_bad == 0:
        print(f"  PASS: R3 — every sectionId carries its file's spec number")
    else:
        print(f"  FAIL: R3 — {r3_bad} sectionId(s) with wrong spec number")

    # R4: no references (Section→Section) edge points to a different release
    r4_bad = 0
    for path, data in files:
        frel = data["release"]
        for s in data["sections"]:
            for r in s.get("references", []):
                parts = split_sid(r)
                if parts and parts[1] != frel:
                    r4_bad += 1
                    errors.append(f"R4 {path.name}: cross-release ref {s['sectionId']} -> {r}")
    if r4_bad == 0:
        print(f"  PASS: R4 — no cross-release referencesSection edges (leak = 0)")
    else:
        print(f"  FAIL: R4 — {r4_bad} cross-release referencesSection edge(s)")

    # R5: specVersion present and read from the cover + file release == derived dir release
    #     "unknown" 은 cover 를 못 읽었다는 뜻이다. Spec 은 release 마다 cover 의 final 버전을
    #     싣도록 정하므로 경고로 넘기면 버전 잃은 Spec 노드가 PASS 로 적재된다.
    #     + (spec,release) section counts match summary
    r5_bad = 0
    unknown_ver = 0
    per = summary.get("per_spec_release", {})
    for path, data in files:
        ver = data.get("specVersion")
        if not ver:
            r5_bad += 1
            errors.append(f"R5 {path.name}: specVersion missing field")
        elif ver == "unknown":
            unknown_ver += 1
            r5_bad += 1
            errors.append(f"R5 {path.name}: specVersion=unknown (cover 미판독)")
        # file release vs filename-derived release
        if file_release.get(path) != data["release"]:
            r5_bad += 1
            errors.append(f"R5 {path.name}: file release {file_release.get(path)} != json {data['release']}")
        # section count vs summary
        key = f"{data['spec_number']}_{data['release']}"
        info = per.get(key)
        if info is None:
            r5_bad += 1
            errors.append(f"R5 {path.name}: not in summary per_spec_release ({key})")
        elif info["sections"] != len(data["sections"]):
            r5_bad += 1
            errors.append(f"R5 {key}: section count {len(data['sections'])} != summary {info['sections']}")
    if r5_bad == 0:
        print("  PASS: R5 — specVersion read from cover, file release matches dir, counts match summary")
    else:
        print(f"  FAIL: R5 — {r5_bad} release/version/count inconsistency(ies) ({unknown_ver} unknown specVersion)")

    # R6: every referencesSpec resolves to an EXISTING version of the target spec.
    #     Release-aware semantics — a section that references another spec points to
    #     that spec's *current* version at the source's release: the same release if
    #     the target has it, else the target's highest available release <= the
    #     source release ("current version of the other spec"), else (target was
    #     introduced after the source) the target's lowest available release.
    #     Requiring the *same* release is wrong: e.g. a Rel-19 section referencing a
    #     spec that froze at Rel-18 legitimately resolves to that spec's Rel-18.
    #     A TRUE violation is only (a) a malformed referencesSpec value, or
    #     (b) a target spec entirely absent from this WG's corpus — the latter is a
    #     cross-WG reference, resolved at the global graph level, reported as INFO
    #     (not a failure). This resolution is a parsed-JSON check only: the loader
    #     (neo4j/01_load_ts_structure.py load_refs_spec) links every referencesSpec
    #     to the abstract hub Spec (specRelease IS NULL), release-blind.
    spec_to_releases: dict[str, set] = {}
    for sp, rel in spec_release_set:
        spec_to_releases.setdefault(sp, set()).add(rel)

    def _rel_num(rel: str) -> int:
        m = re.search(r"Rel-(\d+)", rel or "")
        return int(m.group(1)) if m else -1

    def _resolve_ref_release(tgt_spec: str, src_rel: str):
        rels = spec_to_releases.get(tgt_spec)
        if not rels:
            return ("external", None)                   # cross-WG / out-of-corpus
        if src_rel in rels:
            return ("same", src_rel)
        le = [r for r in rels if _rel_num(r) <= _rel_num(src_rel)]
        if le:
            return ("fallback", max(le, key=_rel_num))  # highest <= source
        return ("forward", min(rels, key=_rel_num))     # target newer than source

    r6_bad = r6_same = r6_fallback = r6_forward = r6_external = 0
    total_refspec = 0
    external_specs: set[str] = set()
    for path, data in files:
        frel = data["release"]
        for s in data["sections"]:
            for tgt_spec in s.get("referencesSpec", []):
                total_refspec += 1
                if not isinstance(tgt_spec, str) or not re.fullmatch(r"\d{2}\.\d{3}(?:-\d{1,2}){0,2}", tgt_spec):
                    r6_bad += 1
                    errors.append(
                        f"R6 {path.name}: malformed referencesSpec {tgt_spec!r} "
                        f"(source {s['sectionId']})")
                    continue
                kind, _resolved = _resolve_ref_release(tgt_spec, frel)
                if kind == "same":
                    r6_same += 1
                elif kind == "external":
                    r6_external += 1
                    external_specs.add(tgt_spec)
                elif kind == "fallback":
                    r6_fallback += 1
                else:
                    r6_forward += 1
    if r6_bad == 0:
        print(f"  PASS: R6 — all {total_refspec} referencesSpec have valid identifiers; "
              f"in-corpus targets resolve ({r6_same} same-release, {r6_fallback} nearest <= source, "
              f"{r6_forward} target's lowest release > source)")
    else:
        print(f"  FAIL: R6 — {r6_bad} malformed referencesSpec value(s) (of {total_refspec})")
    if r6_external:
        print(f"  INFO: R6 — {r6_external} referencesSpec to {len(external_specs)} "
              f"out-of-corpus spec(s) (cross-WG, resolved at graph level): "
              f"{sorted(external_specs)[:8]}")
    print()

    # =====================================================================
    # §3 Statistics — parse_summary_release.json 실측 대조
    # =====================================================================
    print("[§3] Statistics (vs parse_summary_release.json)")
    print("-" * 60)
    tot = summary["total"]
    tot_sec = sum(len(d["sections"]) for _, d in files)
    tot_tbl = sum(len(d["tables"]) for _, d in files)
    tot_fig = sum(len(d["figures"]) for _, d in files)
    tot_void = sum(1 for _, d in files for s in d["sections"] if s.get("isVoid"))
    tot_ref = sum(len(s.get("references", [])) for _, d in files for s in d["sections"])
    tot_refspec = sum(len(s.get("referencesSpec", [])) for _, d in files for s in d["sections"])
    for label, got, exp in [
        ("spec_releases", len(files), tot["spec_releases"]),
        ("sections", tot_sec, tot["sections"]),
        ("tables", tot_tbl, tot["tables"]),
        ("figures", tot_fig, tot["figures"]),
        ("void_sections", tot_void, tot["void_sections"]),
        ("references", tot_ref, tot["references"]),
        ("references_spec", tot_refspec, tot["references_spec"]),
    ]:
        if got == exp:
            print(f"  PASS: {label}: {got} == summary {exp}")
        else:
            errors.append(f"{label} count {got} != summary {exp}")
            print(f"  FAIL: {label}: {got} != summary {exp}")

    # per-(spec,release) section count cross-check (independent recount)
    per_mismatch = 0
    for path, data in files:
        key = f"{data['spec_number']}_{data['release']}"
        info = per.get(key, {})
        if info.get("sections") != len(data["sections"]):
            per_mismatch += 1
    if per_mismatch == 0:
        print(f"  PASS: all {len(files)} (spec,release) section counts match summary")
    else:
        errors.append(f"{per_mismatch} (spec,release) section count mismatch(es)")
        print(f"  FAIL: {per_mismatch} (spec,release) section count mismatch(es)")
    print()

    # =====================================================================
    # §4 Per-release coverage (INFO)
    # =====================================================================
    print("[§4] Release coverage (INFO)")
    print("-" * 60)
    by_rel: dict[str, int] = defaultdict(int)
    for _, d in files:
        by_rel[d["release"]] += 1
    for rel in sorted(by_rel):
        print(f"  {rel}: {by_rel[rel]} spec(s)")
    specs = sorted({d["spec_number"] for _, d in files})
    print(f"  distinct specs: {len(specs)} | files: {len(files)}")
    print()

    # =====================================================================
    # Final Result
    # =====================================================================
    print("=" * 70)
    if errors:
        print(f"VALIDATION FAILED: {len(errors)} error(s)")
        for e in errors[:30]:
            print(f"  ERROR: {e}")
        if len(errors) > 30:
            print(f"  ... ({len(errors) - 30} more)")
    else:
        print("VALIDATION PASSED")
    if warnings:
        print(f"\n  {len(warnings)} warning(s) (non-blocking).")
    print("=" * 70)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
