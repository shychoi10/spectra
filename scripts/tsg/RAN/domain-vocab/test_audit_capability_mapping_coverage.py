#!/usr/bin/env python3
"""합성 감사 행으로 JSON/일반 출력과 strict 종료 정책을 확인한다.

실제 axis·사전 파일·DB를 실행하지 않으며 import 때에는 gate를 로드하지 않는다.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import types
from pathlib import Path
from unittest.mock import patch


def _load_gate():
    path = Path(os.environ.get("SPECTRA_CAPABILITY_AUDIT",
                              str(Path(__file__).with_name("audit_capability_mapping_coverage.py"))))
    axis = types.ModuleType("axis")
    axis.tree_path = lambda kind, wg: Path("fixture") / wg
    namespace = {"__file__": str(path), "__name__": "capability_audit_fixture"}
    with patch.dict(sys.modules, {"axis": axis}), patch.object(sys, "path", list(sys.path)):
        exec(compile(path.read_bytes(), str(path), "exec"), namespace)
    return types.SimpleNamespace(**namespace)


def _healthy(ran="RAN5", registered=12, aliases=1):
    return {"ran": ran, "path": "synthetic.json", "version": "fixture",
            "synonym_groups": 1, "total_ts_terms": 12, "capability_alias_count": aliases,
            "spec_mappings_count": 0, "work_item_mappings_count": 0,
            "critical_term_registered": registered, "critical_term_total": 12,
            "critical_term_status": {f"synthetic-term-{n}": {"registered": n < registered,
                                                           "expected_capability_alias": "fixture-alias"}
                                     for n in range(12)}}


def _run(gate, audits, args):
    output = io.StringIO()
    namespace = gate.main.__globals__
    calls = []
    def audit(path, ran):
        row = dict(next(rows))
        assert ran == row["ran"], (ran, row["ran"])
        expected = (gate.PROJECT_ROOT / "ontology/config/domain_synonyms_base.json" if ran == "BASE"
                    else Path("fixture") / ran / "domain_synonyms.json")
        assert path == expected, (path, expected)
        calls.append({"path": str(path), "ran": ran})
        return row
    with patch.dict(namespace, {"audit_synonym_file": audit}), \
         patch.object(sys, "argv", ["audit_capability_mapping_coverage.py", *args]), \
         contextlib.redirect_stdout(output):
        rows = iter(audits)
        try:
            result = gate.main()
        except SystemExit as exc:
            code = exc.code
        else:
            code = result or 0
        try:
            next(rows)
        except StopIteration:
            pass
        else:
            raise AssertionError("not all synthetic rows consumed")
    return code, output.getvalue(), calls


def main():
    gate = _load_gate()
    count = failed = 0
    kinds = [("healthy", [_healthy()], False),
             ("50 percent", [_healthy(registered=6)], False),
             ("zero aliases", [_healthy(aliases=0)], True),
             ("low coverage", [_healthy(registered=5)], True),
             ("missing", [{"ran": "RAN5", "status": "🔴 FILE NOT FOUND", "path": "fixture.json"}], True),
             ("load error", [{"ran": "RAN5", "status": "🔴 LOAD ERROR: fixture", "path": "fixture.json"}], True)]
    all_healthy = [_healthy("BASE"), *[_healthy(f"RAN{n}") for n in range(1, 6)]]
    mixed = [dict(a) for a in all_healthy]
    mixed[2] = {"ran": "RAN2", "status": "🔴 FILE NOT FOUND", "path": "fixture.json"}
    kinds.append(("all WG mixed missing", mixed, True))
    kinds.append(("all WG healthy", all_healthy, False))
    for name, audits, broken in kinds:
        for json_mode in (False, True):
            for strict in (False, True):
                count += 1
                args = (["--ran", "5"] if len(audits) == 1 else [])
                args += (["--json"] if json_mode else []) + (["--strict"] if strict else [])
                code, stdout, calls = _run(gate, audits, args)
                assert len(calls) == len(audits)
                ok = code == (1 if strict and broken else 0)
                if json_mode:
                    ok = ok and stdout == json.dumps(audits, ensure_ascii=False, indent=2) + "\n"
                elif broken:
                    ok = ok and "🔴" in stdout
                else:
                    ok = ok and "Coverage OK" in stdout
                print(f"{'PASS' if ok else 'FAIL'} {name} JSON={json_mode} strict={strict} exit={code}")
                failed += not ok
    print(f"{count - failed}/{count} PASS; synthetic audit rows only")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
