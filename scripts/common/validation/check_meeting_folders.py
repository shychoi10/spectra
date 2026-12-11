#!/usr/bin/env python3
"""
Meeting Folder Audit
====================
Checks:
  1. Folder naming consistency (그 파티션이 선언한 회의 폴더 접두 + 회의번호)
  2. Cross-slot consistency (source → derived)
  3. TDoc List presence per meeting
  4. Final Report ↔ derived slot correspondence
  5. Duplicate meeting number detection
  6. bis/b suffix consistency

축(TSG·WG·접두·트리 문법)은 이 파일이 알지 않는다 — `scripts/common/common/axis.py`
레지스트리에 묻는다. 접두를 `f"TSGR{wg[-1]}_"` 로 짓던 자리가 여기 있었고, 그 산술은
RAN 다섯에서만 우연히 맞았다(설계 = `docs/common/improvement-plans/tsg_axis_design.md` D2).
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic

PROJECT_ROOT = axis.PROJECT_ROOT

#: 인자 없이 부를 때 도는 범위. 넓히는 것은 검증 절차의 변경이므로 여기서 하지 않는다 —
#: 다른 파티션은 `--tsg`/`--wg` 로 **명시해서** 부른다.
DEFAULT_SCOPE = ("RAN2", "RAN3", "RAN4", "RAN5")


def meetings_dir(wg: str, slot: str) -> Path:
    """그 WG 의 회의 코퍼스 슬롯."""
    return axis.tree_path("corpus", wg=wg, doc_type="meetings", slot=slot)


def ont_meetings_dir(wg: str) -> Path:
    """그 WG 의 회의 온톨로지 입력 디렉토리."""
    return axis.tree_path("ontology_input", wg=wg, doc_type="meetings")


def final_report_re(wg: str) -> re.Pattern:
    """`Final_Report_{WG}-{num}{suffix}.docx`. WG 이름은 레지스트리가 준다."""
    return re.compile(rf"^Final_Report_{re.escape(wg)}-(\d+)(.*?)\.docx$", re.IGNORECASE)


def tdoc_list_re(wg: str) -> re.Pattern:
    """`TDoc_List_Meeting_{WG}#{num}` 및 TDoc 접두 축약형(`R2-119`) 둘 다 받는다."""
    short = axis.tdoc_prefix(wg).rstrip("-")
    return re.compile(rf"(?:{re.escape(wg)}|{re.escape(short)})[#_-](\d+)", re.IGNORECASE)


def list_dirs(d: Path) -> list[str]:
    """List subdirectories (meeting folders) under d, excluding files."""
    if not d.exists():
        return []
    return sorted([
        f.name for f in d.iterdir()
        if f.is_dir()
    ])


def list_files(d: Path) -> list[str]:
    """List files under d."""
    if not d.exists():
        return []
    return sorted([f.name for f in d.iterdir() if f.is_file()])


def parse_folder_name(name: str, wg: str) -> dict | None:
    """회의 폴더명을 성분으로 가른다. 그 WG 의 접두가 아니면 None.

    `axis.strip_meeting_prefix()`는 긴 접두부터 대소문자를 구분하지 않고
    대조합니다. RAN5의 `TSGR5__`를 짧은 `TSGR5_`로 잘못 분리하지 않습니다.
    """
    rest = axis.strip_meeting_prefix(name, wg)
    if rest is None:
        return None
    m = re.match(r"^(\d+)(.*)$", rest)
    if not m:
        return None
    return {
        "wg": wg,
        "meeting_num": int(m.group(1)),
        "suffix": m.group(2) or "",
        "original": name,
    }


def owning_partition(name: str) -> str | None:
    """이 폴더명이 어느 파티션의 접두를 쓰는가. 어디에도 안 맞으면 None."""
    for w in axis.ALL_PARTITIONS:
        if parse_folder_name(name, w) is not None:
            return w
    return None


def normalize_meeting_key(parsed: dict) -> str:
    """Create a normalized key for cross-slot comparison."""
    suffix = parsed["suffix"].lower().replace("-", "").replace("_", "")
    return f"{parsed['wg']}_{parsed['meeting_num']}_{suffix}"


def extract_tdoc_list_meeting_num(filename: str, wg: str) -> int | None:
    """Extract meeting number from TDoc List filename."""
    m = tdoc_list_re(wg).search(filename)
    if m:
        return int(m.group(1))
    return None


def extract_final_report_key(filename: str, wg: str) -> tuple[int, str] | None:
    """Extract (meeting_num, suffix) from Final Report filename."""
    m = final_report_re(wg).match(filename)
    if m:
        num = int(m.group(1))
        suffix = m.group(2) or ""
        return (num, suffix.lower().strip("-").strip("_"))
    return None


def check_naming_consistency(wg: str, folders: list[str]) -> dict:
    """Check 1: Folder naming consistency."""
    prefixes = axis.meeting_folder_prefixes(wg)
    issues = []
    parsed_all = []

    for f in folders:
        if f == "meeting_list.txt":
            continue
        parsed = parse_folder_name(f, wg)
        if parsed is None:
            owner = owning_partition(f)
            if owner is None:
                issues.append({
                    "folder": f,
                    "issue": "DOES_NOT_MATCH_PATTERN",
                    "detail": "Does not match {prefix}{num} pattern for any declared partition",
                })
                continue
            issues.append({
                "folder": f,
                "issue": "WRONG_PREFIX",
                "detail": f"Expected one of {list(prefixes)} ({wg}), got a {owner} folder",
            })
            parsed = parse_folder_name(f, owner)

        parsed_all.append(parsed)

        # Check for unusual suffixes
        suffix = parsed["suffix"]
        # Known patterns: bis, Bis, -e, _e, -cancelled, _Berlin, etc.
        if suffix:
            # Normalize for analysis
            s_lower = suffix.lower().replace("-", "").replace("_", "")
            known_suffixes = [
                "bis", "bise", "e", "cancelled",
            ]
            # Location suffixes (RAN5 pattern)
            location_keywords = [
                "berlin", "reno", "athens", "busan", "gothenburg",
                "spokane", "ljubljana", "electronic", "toulouse",
                "incheon", "chicago", "fukuoka", "maastricht",
                "orlando", "malta", "bangalore", "dallas",
            ]
            is_known = any(s_lower == k for k in known_suffixes)
            is_location = any(loc in s_lower for loc in location_keywords)
            # Special: e-suffix combined with other things
            is_e_variant = s_lower.endswith("e") and len(s_lower) <= 5

            if not (is_known or is_location or is_e_variant):
                issues.append({
                    "folder": f,
                    "issue": "UNUSUAL_SUFFIX",
                    "detail": f"Suffix '{suffix}' is not a common pattern",
                })

    # Check double underscore (RAN5 pattern: TSGR5__100_Toulouse)
    for f in folders:
        if "__" in f:
            issues.append({
                "folder": f,
                "issue": "DOUBLE_UNDERSCORE",
                "detail": "Contains double underscore (non-standard)",
            })

    return {
        "total_folders": len([f for f in folders if f != "meeting_list.txt"]),
        "parse_failures": len([i for i in issues if i["issue"] == "DOES_NOT_MATCH_PATTERN"]),
        "issues": issues,
    }


def check_cross_slot_consistency(wg: str) -> dict:
    """Check 2: Cross-slot consistency (source/derived)."""
    source = set(list_dirs(meetings_dir(wg, "source")))
    derived = set(list_dirs(meetings_dir(wg, "derived")))

    # Remove non-folder items
    for s in [source, derived]:
        s.discard("meeting_list.txt")

    # Normalize keys for fuzzy matching
    def make_norm_map(folders):
        nm = {}
        for f in folders:
            parsed = parse_folder_name(f, wg)
            if parsed:
                key = normalize_meeting_key(parsed)
                nm[key] = f
            else:
                nm[f] = f  # fallback: use as-is
        return nm

    source_norm = make_norm_map(source)
    derived_norm = make_norm_map(derived)

    # Exact match analysis
    in_source_not_derived = sorted(source - derived)
    in_derived_not_source = sorted(derived - source)

    # Normalized match analysis (handle naming variants)
    source_keys = set(source_norm.keys())
    derived_keys = set(derived_norm.keys())

    norm_in_source_not_derived = [source_norm[k] for k in sorted(source_keys - derived_keys)]
    norm_in_derived_not_source = [derived_norm[k] for k in sorted(derived_keys - source_keys)]

    return {
        "source_count": len(source),
        "derived_count": len(derived),
        "exact_match": {
            "in_source_not_derived": in_source_not_derived,
            "in_derived_not_source": in_derived_not_source,
        },
        "normalized_match": {
            "in_source_not_derived": norm_in_source_not_derived,
            "in_derived_not_source": norm_in_derived_not_source,
        },
    }


def check_tdoc_list_presence(wg: str) -> dict:
    """Check 3: TDoc List presence for each meeting."""
    raw_folders = list_dirs(meetings_dir(wg, "source"))
    tdoc_files = list_files(ont_meetings_dir(wg) / "TDoc_List")

    # Extract meeting numbers from TDoc List files
    tdoc_meeting_nums = set()
    tdoc_detail = []
    for f in tdoc_files:
        num = extract_tdoc_list_meeting_num(f, wg)
        if num is not None:
            tdoc_meeting_nums.add(num)
            tdoc_detail.append({"file": f, "meeting_num": num})
        else:
            tdoc_detail.append({"file": f, "meeting_num": None, "issue": "CANNOT_PARSE_MEETING_NUM"})

    # Extract meeting numbers from raw folders
    raw_meeting_nums = set()
    for f in raw_folders:
        parsed = parse_folder_name(f, wg)
        if parsed:
            raw_meeting_nums.add(parsed["meeting_num"])

    meetings_without_tdoc = sorted(raw_meeting_nums - tdoc_meeting_nums)
    tdoc_without_meeting = sorted(tdoc_meeting_nums - raw_meeting_nums)

    return {
        "tdoc_list_files": len(tdoc_files),
        "raw_meeting_numbers": sorted(raw_meeting_nums),
        "tdoc_meeting_numbers": sorted(tdoc_meeting_nums),
        "meetings_without_tdoc_list": meetings_without_tdoc,
        "tdoc_without_raw_meeting": tdoc_without_meeting,
        "unparseable_tdoc_files": [d for d in tdoc_detail if d.get("issue")],
        "naming_anomalies": [d["file"] for d in tdoc_detail if " " in d["file"]],
    }


def check_final_report_correspondence(wg: str) -> dict:
    """Check 4: Final Report ↔ derived slot correspondence."""
    reports = list_files(ont_meetings_dir(wg) / "Final_Report")
    ext_folders = list_dirs(meetings_dir(wg, "derived"))

    # Parse final report meeting numbers
    report_nums = set()
    report_detail = []
    for r in reports:
        parsed = extract_final_report_key(r, wg)
        if parsed:
            report_nums.add(parsed[0])
            report_detail.append({"file": r, "meeting_num": parsed[0], "suffix": parsed[1]})
        else:
            report_detail.append({"file": r, "meeting_num": None, "issue": "CANNOT_PARSE"})

    # Parse extracted folder meeting numbers
    ext_nums = set()
    for f in ext_folders:
        parsed = parse_folder_name(f, wg)
        if parsed:
            ext_nums.add(parsed["meeting_num"])

    reports_without_extracted = sorted(report_nums - ext_nums)
    extracted_without_report = sorted(ext_nums - report_nums)

    return {
        "final_reports": len(reports),
        "extracted_folders": len(ext_folders),
        "reports_without_extracted_folder": reports_without_extracted,
        "extracted_without_final_report": extracted_without_report,
        "unparseable_reports": [d for d in report_detail if d.get("issue")],
    }


def check_duplicates(wg: str) -> dict:
    """Check 5: Duplicate meeting numbers (e.g., 101 and 101bis)."""
    all_slots = {}
    for slot in ("source", "derived"):
        folders = list_dirs(meetings_dir(wg, slot))
        by_num = defaultdict(list)
        for f in folders:
            parsed = parse_folder_name(f, wg)
            if parsed:
                by_num[parsed["meeting_num"]].append(f)
        # Only report numbers with multiple folders
        duplicates = {str(k): v for k, v in sorted(by_num.items()) if len(v) > 1}
        all_slots[slot] = duplicates

    return all_slots


def check_bis_consistency(wg: str) -> dict:
    """Check 6: bis/b suffix consistency across both slots."""
    bis_variants = defaultdict(list)  # variant → [folder_name, ...]
    all_folders = []

    for slot in ("source", "derived"):
        for f in list_dirs(meetings_dir(wg, slot)):
            parsed = parse_folder_name(f, wg)
            if parsed and parsed["suffix"]:
                suffix = parsed["suffix"]
                s_lower = suffix.lower().replace("-", "").replace("_", "")
                all_folders.append((slot, f, suffix))
                if "bis" in s_lower or s_lower == "b":
                    bis_variants[suffix].append(f"{slot}/{f}")

    # Categorize bis styles
    styles = set()
    placements, spellings = set(), set()
    for suffix in bis_variants.keys():
        s = suffix.lower()
        if "bis" in s:
            if s.startswith("bis"):
                placements.add("bis_prefix")
            elif "bis" in s:
                placements.add("bis_suffix")
            # Check case
            if "Bis" in suffix:
                spellings.add("Bis_capitalized")
            elif "BIS" in suffix:
                spellings.add("BIS_uppercase")
            elif "bis" in suffix:
                spellings.add("bis_lowercase")
        if suffix.lower().strip("-_") == "b":
            placements.add("b_only")

    styles = placements | spellings

    # Check e-suffix patterns
    e_patterns = set()
    for f in all_folders:
        suffix = f[2]
        if "e" in suffix.lower() or "E" in suffix.lower():
            # Normalize
            if "-e" in suffix:
                e_patterns.add("-e")
            elif "_e" in suffix:
                e_patterns.add("_e")

    return {
        "bis_variants_found": dict(bis_variants),
        "bis_styles": sorted(styles),
        "e_suffix_patterns": sorted(e_patterns),
        "is_consistent": len(placements) <= 1 and len(spellings) <= 1 and len(e_patterns) <= 1,
    }


def report_path(scope: tuple[str, ...]) -> Path:
    """감사한 WG 범위를 출력 파일명에 표시합니다.

    기본 범위보다 좁은 실행은 별도 파일에 저장해 기본 보고서를 보존합니다.
    """
    base = PROJECT_ROOT / "logs" / "common" / "audit"
    if tuple(scope) == DEFAULT_SCOPE:
        return base / "meeting_folder_audit.json"
    return base / f"meeting_folder_audit_{'-'.join(scope)}.json"


def run_audit(scope: tuple[str, ...] = DEFAULT_SCOPE):
    """Run full audit across the given partitions."""
    results = {
        "audit_summary": {
            "project_root": str(PROJECT_ROOT),
            "wgs_audited": list(scope),
        },
        "per_wg": {},
    }

    total_issues = 0

    for wg in scope:
        print(f"\n{'='*60}")
        print(f"  AUDITING {wg}")
        print(f"{'='*60}")

        wg_result = {}

        # 1. Naming consistency
        print("\n[1] Folder Naming Consistency...")
        raw_folders = list_dirs(meetings_dir(wg, "source"))
        naming = check_naming_consistency(wg, raw_folders)
        wg_result["naming_consistency"] = naming
        n_issues = len(naming["issues"])
        total_issues += n_issues
        print(f"    Total folders (source): {naming['total_folders']}")
        print(f"    Parse failures: {naming['parse_failures']}")
        print(f"    Issues: {n_issues}")
        for issue in naming["issues"]:
            print(f"      - [{issue['issue']}] {issue['folder']}: {issue['detail']}")

        # 2. Cross-slot consistency
        print("\n[2] Cross-Slot Consistency...")
        cross = check_cross_slot_consistency(wg)
        wg_result["cross_slot_consistency"] = cross
        print(f"    source={cross['source_count']}, derived={cross['derived_count']}")
        em = cross["exact_match"]
        for key, val in em.items():
            if val:
                total_issues += len(val)
                print(f"    {key}: {val}")

        # 3. TDoc List presence
        print("\n[3] TDoc List Presence...")
        tdoc = check_tdoc_list_presence(wg)
        wg_result["tdoc_list_presence"] = tdoc
        print(f"    TDoc List files: {tdoc['tdoc_list_files']}")
        if tdoc["meetings_without_tdoc_list"]:
            total_issues += len(tdoc["meetings_without_tdoc_list"])
            print(f"    Meetings WITHOUT TDoc List: {tdoc['meetings_without_tdoc_list']}")
        else:
            print("    All meetings have TDoc List: OK")
        if tdoc["tdoc_without_raw_meeting"]:
            print(f"    TDoc List without raw folder: {tdoc['tdoc_without_raw_meeting']}")
        if tdoc["naming_anomalies"]:
            total_issues += len(tdoc["naming_anomalies"])
            print(f"    Naming anomalies (spaces in filename): {tdoc['naming_anomalies']}")
        if tdoc["unparseable_tdoc_files"]:
            print(f"    Unparseable TDoc files: {[d['file'] for d in tdoc['unparseable_tdoc_files']]}")

        # 4. Final Report correspondence
        print("\n[4] Final Report ↔ Derived Slot Correspondence...")
        fr = check_final_report_correspondence(wg)
        wg_result["final_report_correspondence"] = fr
        print(f"    Final Reports: {fr['final_reports']}, Extracted folders: {fr['extracted_folders']}")
        if fr["reports_without_extracted_folder"]:
            total_issues += len(fr["reports_without_extracted_folder"])
            print(f"    Reports WITHOUT extracted folder: {fr['reports_without_extracted_folder']}")
        else:
            print("    All reports have extracted folders: OK")
        if fr["extracted_without_final_report"]:
            total_issues += len(fr["extracted_without_final_report"])
            print(f"    Extracted WITHOUT final report: {fr['extracted_without_final_report']}")

        # 5. Duplicate detection
        print("\n[5] Duplicate Meeting Numbers...")
        dups = check_duplicates(wg)
        wg_result["duplicate_meeting_numbers"] = dups
        has_dups = False
        for slot, d in dups.items():
            if d:
                has_dups = True
                for num, folders in d.items():
                    print(f"    [{slot}] Meeting #{num}: {folders}")
        if not has_dups:
            print("    No unexpected duplicates")

        # 6. bis/b suffix consistency
        print("\n[6] bis/b Suffix Consistency...")
        bis = check_bis_consistency(wg)
        wg_result["bis_suffix_consistency"] = bis
        print(f"    bis styles: {bis['bis_styles']}")
        print(f"    e-suffix patterns: {bis['e_suffix_patterns']}")
        print(f"    Consistent: {'YES' if bis['is_consistent'] else 'NO'}")
        if not bis["is_consistent"]:
            total_issues += 1
            for variant, folders in bis["bis_variants_found"].items():
                print(f"      '{variant}': {len(folders)} occurrences")

        wg_result["issue_count"] = sum([
            len(naming["issues"]),
            sum(len(v) for v in em.values()),
            len(tdoc.get("meetings_without_tdoc_list", [])),
            len(tdoc.get("naming_anomalies", [])),
            len(fr.get("reports_without_extracted_folder", [])),
            len(fr.get("extracted_without_final_report", [])),
            0 if bis["is_consistent"] else 1,
        ])

        results["per_wg"][wg] = wg_result

    # Summary
    print(f"\n{'='*60}")
    print("  AUDIT SUMMARY")
    print(f"{'='*60}")
    for wg in scope:
        r = results["per_wg"][wg]
        print(f"  {wg}: {r['naming_consistency']['total_folders']} meetings, {r['issue_count']} issues")
    print(f"\n  Total issues found: {total_issues}")

    results["audit_summary"]["total_issues"] = total_issues

    # Save results
    out_path = report_path(scope)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(out_path, json.dumps(results, indent=2, ensure_ascii=False))
    print(f"\n  Results saved to: {out_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    axis.add_tsg_argument(ap)
    ap.add_argument("--wg", type=str, default=None, choices=axis.ALL_PARTITIONS,
                    help="한 파티션만 감사한다")
    args = ap.parse_args()
    scope = (axis.resolve_scope(args.tsg, args.wg, include_plenary=True)
             if (args.tsg or args.wg) else DEFAULT_SCOPE)
    run_audit(scope)


if __name__ == "__main__":
    main()
