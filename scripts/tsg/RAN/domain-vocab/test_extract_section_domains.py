#!/usr/bin/env python3
"""합성 Section으로 제외 집계·매핑 우선순위·검증 커버리지를 확인한다."""

import copy
import os
from pathlib import Path
import sys
import types
from unittest.mock import patch


def _load_modules():
    directory = Path(__file__).resolve().parent
    sources = [Path(os.environ.get("SPECTRA_SECTION_EXTRACT", directory / "01_extract_section_domains.py")),
               directory / "05_validate_mapping.py"]
    fake_axis = types.ModuleType("axis")
    fake_sections = types.ModuleType("phase3_sections")

    def forbidden(*a, **k):
        raise AssertionError("native axis/Section reader requested")

    fake_axis.tree_path = forbidden
    for name in ("load_sections", "all_section_keys", "base_curated_sections", "dead_auto_sections"):
        setattr(fake_sections, name, forbidden)
    modules, saved_path = [], sys.path[:]
    try:
        with patch.dict(sys.modules, {"axis": fake_axis, "phase3_sections": fake_sections}):
            for source in sources:
                module = types.ModuleType("_section_fixture_" + source.stem)
                module.__file__ = str(source.resolve())
                exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), module.__dict__)
                modules.append(module)
    finally:
        sys.path[:] = saved_path
    return modules


def _section(key, title="", level=1):
    return {"sectionId": key, "sectionTitle": title, "level": level}


def _cases():
    keywords = {"beam": ["beam"], "control": ["control"]}
    # Each expected row is (primaryDomain, titleDomains, numberDomain); counts are
    # override/title/number/unmapped, independent of the implementation's counters.
    return [
        ("excluded", [_section("38.331-5.1", "beam control")], keywords, {"38.331": "number"},
         {"38.331": "__NONE__"}, [(None, ["beam", "control"], "number")], (0, 0, 0, 1), 0.0),
        ("excluded-prefix", [_section("38.331-5.1.2")], {}, {"38.331": "number"},
         {"38.331-5.1": "__NONE__"}, [(None, [], "number")], (0, 0, 0, 1), 0.0),
        ("specific-override", [_section("38.331-5.1.2", "beam")], keywords, {},
         {"38.331": "__NONE__", "38.331-5.1": "forced"}, [("forced", ["beam"], None)], (1, 0, 0, 0), 100.0),
        ("specific-exclusion", [_section("38.331-5.1.2", "beam")], keywords, {},
         {"38.331": "forced", "38.331-5.1": "__NONE__"}, [(None, ["beam"], None)], (0, 0, 0, 1), 0.0),
        ("title-priority", [_section("38.331-5.1", "beam control")], keywords, {"38.331": "number"},
         {}, [("beam", ["beam", "control"], "number")], (0, 1, 0, 0), 100.0),
        ("number-depth", [_section("38.101-1-6.2.1")], {},
         {"38.101-1": "root", "38.101-1-6": "parent", "38.101-1-6.2": "specific"},
         {}, [("specific", [], "specific")], (0, 0, 1, 0), 100.0),
        ("override-boundary", [_section("38.331-5.10", "beam")], keywords, {},
         {"38.331-5.1": "__NONE__"}, [("beam", ["beam"], None)], (0, 1, 0, 0), 100.0),
        ("unmapped", [_section("38.331-9", "other")], keywords, {},
         {}, [(None, [], None)], (0, 0, 0, 1), 0.0),
        ("empty", [], keywords, {}, {}, [], (0, 0, 0, 0), 0),
        ("missing-id", [_section("", "beam")], keywords, {}, {}, [], (0, 0, 0, 0), 0),
        ("keyword-boundary", [_section("38.331-1", "physical"), _section("38.331-2", "SIC")],
         {"sic": ["SIC"]}, {}, {}, [(None, [], None), ("sic", ["sic"], None)], (0, 1, 0, 1), 50.0),
        ("mixed", [_section("38.331-1", "beam"), _section("38.331-2"), _section("38.331-3", "beam"),
                   _section("38.331-4"), _section("38.331-5"), _section("", "beam")], keywords,
         {"38.331-4": "number"}, {"38.331-1": "__NONE__", "38.331-2": "forced"},
         [(None, ["beam"], None), ("forced", [], None), ("beam", ["beam"], None),
          ("number", [], "number"), (None, [], None)], (1, 1, 1, 2), 60.0),
    ]


def _invoke(producer, validator, case):
    name, sections, keywords, numbers, overrides, expected, counts, coverage = case
    inputs = copy.deepcopy([sections, keywords, numbers, overrides])
    result = producer.analyze_sections(sections, keywords, numbers, overrides)
    with patch.object(validator, "load_json", return_value=copy.deepcopy(result)):
        validation = validator.validate_section_mapping(Path("fixture.json"))
    return {"case": name, "inputs": inputs, "inputs_after": [sections, keywords, numbers, overrides],
            "result": result, "validation": validation}


def _assert_case(row, case):
    name, sections, keywords, numbers, overrides, expected, counts, coverage = case
    assert row["inputs"] == row["inputs_after"], row
    valid = [s for s in sections if s["sectionId"]]
    mapping, reverse = {}, {}
    for section, (primary, titles, number) in zip(valid, expected, strict=True):
        key, title, level = section["sectionId"], section["sectionTitle"], section["level"]
        mapping[key] = {"sectionTitle": title, "level": level, "primaryDomain": primary,
                        "titleDomains": titles, "numberDomain": number}
        if primary is not None:
            reverse.setdefault(primary, []).append(section)
    assert row["result"]["section_to_domain"] == mapping, row
    assert row["result"]["domain_to_sections"] == reverse, row
    override, title, number, unmapped = counts
    assert row["result"]["statistics"] == {"total_sections": len(valid), "mapped_by_override": override,
        "mapped_by_title": title, "mapped_by_number": number, "unmapped": unmapped,
        "domains_found": sorted(reverse)}, row
    mapped = sum(primary is not None for primary, titles, number in expected)
    assert row["validation"] == {"total_sections": len(valid), "mapped_sections": mapped,
        "unmapped_sections": len(valid) - mapped, "coverage_rate": coverage,
        "domains_found": len(reverse), "domain_distribution": {k: len(v) for k, v in reverse.items()}}, row


def main():
    producer, validator = _load_modules()
    cases, failures = _cases(), 0
    for case in cases:
        try:
            _assert_case(_invoke(producer, validator, case), case)
        except AssertionError as error:
            failures += 1
            print(f"FAIL {case[0]}: {error}")
    print(f"{len(cases) - failures}/{len(cases)} PASS")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
