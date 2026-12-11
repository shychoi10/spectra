#!/usr/bin/env python3
"""합성 사전으로 검색 패턴의 문자 일치와 WG·정확 키 선택을 확인한다."""

import copy
import os
from pathlib import Path
import re
import sys
import types
from unittest.mock import patch


def _load_module():
    source = Path(os.environ.get("SPECTRA_DOMAIN_UTILS", Path(__file__).with_name("domain_utils.py")))
    code = compile(source.read_text(encoding="utf-8"), str(source), "exec")
    module = types.ModuleType("_domain_utils_fixture")
    module.__file__ = str(source.resolve())
    native_axis = types.ModuleType("axis")
    native_axis.tree_path = lambda *a, **k: (_ for _ in ()).throw(AssertionError("native axis path requested"))
    saved_path = sys.path[:]
    try:
        with patch.dict(sys.modules, {"axis": native_axis}):
            exec(code, module.__dict__)
    finally:
        sys.path[:] = saved_path
    return module


LITERALS = [
    ("C++", "C+"), ("a.b", "aXb"), ("[", "]"), ("a|b", "a"),
    ("(beam)", "beam"), ("^$", ""), ("a\\b", "ab"),
    ("space term", "spaceXterm"), ("beam", "BEAM"), ("기술", "기술x"), ("", "x"),
]


def _pattern_case(module, term, forbidden, mode):
    entries = {term: {"ts_terms": []}} if mode == "empty-terms" else {}
    if mode == "disabled":
        entries = {term: {"ts_terms": ["disabled alias"]}}
    module._synonyms_cache = {"RAN1": entries}
    module.set_expansion_enabled(mode != "disabled")
    patterns = [module.expand_search_term(term, include_original=include) for include in (True, False)]
    assert patterns[0] == patterns[1], "unmapped fallback depends on include_original"
    for pattern in patterns:
        assert re.fullmatch(pattern, term) is not None, (term, pattern)
        assert re.fullmatch(pattern, forbidden) is None, (forbidden, pattern)
    return {"mode": mode, "term": term, "forbidden": forbidden, "patterns": patterns}


def _expanded_case(module, wg, include_original):
    module._synonyms_cache = {"RAN1": {"beam": {"ts_terms": ["TCI", "QCL"]}},
                              "RAN2": {"beam": {"ts_terms": ["C++", "a.b", "[x]"]}}}
    module.set_expansion_enabled(True)
    aliases = ["TCI", "QCL"] if wg == "ran1" else ["C++", "a.b", "[x]"]
    pattern = module.expand_search_term("beam", include_original=include_original, wg=wg)
    for term in aliases:
        assert re.fullmatch(pattern, term) is not None, (term, pattern)
    assert (re.fullmatch(pattern, "beam") is not None) == include_original
    for term in ["C+", "aXb", "x", "other"]:
        assert re.fullmatch(pattern, term) is None, (term, pattern)
    return {"wg": wg, "include_original": include_original, "aliases": aliases, "pattern": pattern}


def _lookup_case(module, query, wg, expected):
    def entry(label):
        return {"ts_terms": [label], "korean": ["한국어:" + label], "related_sections": ["fixture:" + label]}
    # Prefix collision deliberately precedes the exact key in insertion order.
    fixture = {"RAN1": {"codebook_typeII": entry("II"), "codebook_typeI": entry("I"),
                        "CSI": entry("CSI"), "LTM": entry("upper"), "ltm": entry("lower")},
               "RAN2": {"CSI": entry("RAN2")}, "merged": {"CSI": entry("merged")}}
    module._synonyms_cache = copy.deepcopy(fixture)
    module.set_expansion_enabled(True)
    actual = {"ts_terms": module.get_ts_terms(query, wg=wg),
              "korean": module.get_korean_terms(query, wg=wg),
              "related_sections": module.get_related_sections(query, wg=wg)}
    assert actual == entry(expected), (query, wg, actual)
    assert module._synonyms_cache == fixture, "lookup mutated dictionary"
    return {"query": query, "wg": wg, "expected": expected, "actual": actual}


def main():
    module = _load_module()
    cases = []
    for mode in ("unmapped", "disabled", "empty-terms"):
        for term, forbidden in LITERALS:
            cases.append((f"literal {mode} {term!r}", lambda m=mode, t=term, f=forbidden: _pattern_case(module, t, f, m)))
    for wg in ("ran1", "RAN2"):
        for include in (True, False):
            cases.append((f"expanded {wg} {include}", lambda w=wg, i=include: _expanded_case(module, w, i)))
    for query, wg, expected in [("codebook_typeI", None, "I"), ("CODEBOOK_TYPEI", None, "I"),
                                ("codebook_typeII", "ran1", "II"), ("csi", None, "CSI"),
                                ("LTM", None, "upper"), ("ltm", None, "lower"),
                                ("CSI", "ran2", "RAN2"), ("CSI", "merged", "merged")]:
        cases.append((f"lookup {query} {wg}", lambda q=query, w=wg, e=expected: _lookup_case(module, q, w, e)))
    failures = 0
    with patch("builtins.open", side_effect=AssertionError("dictionary file read requested")):
        for name, run in cases:
            try:
                run()
            except (AssertionError, re.error) as error:
                failures += 1
                print(f"FAIL {name}: {error}")
    print(f"{len(cases) - failures}/{len(cases)} PASS")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
