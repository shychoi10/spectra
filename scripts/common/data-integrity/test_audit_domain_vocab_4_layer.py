#!/usr/bin/env python3
"""합성 producer 응답으로 L4 판정과 strict 종료코드를 확인한다.

실제 사전·axis·답변 파이프라인이나 subprocess를 실행하지 않는다.
import 때에는 감사 모듈을 불러오거나 시나리오를 실행하지 않는다.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch


def _load_gate():
    path = Path(os.environ.get(
        "SPECTRA_DOMAIN_VOCAB_AUDIT",
        str(Path(__file__).with_name("audit_domain_vocab_4_layer.py")),
    ))
    spec = importlib.util.spec_from_file_location("domain_vocab_audit_fixture", path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def _healthy(ran="BASE", registered=12, aliases=1):
    return {
        "ran": ran,
        "critical_term_registered": registered,
        "critical_term_total": 12,
        "capability_alias_count": aliases,
    }


def _cases():
    healthy = [_healthy("BASE"), *[_healthy(f"RAN{n}") for n in range(1, 6)]]
    cases = [
        ("healthy six", healthy, 0, True, None),
        ("50 percent boundary", [_healthy(registered=6)], 0, True, None),
    ]
    for n, item in enumerate(healthy):
        mixed = [dict(a) for a in healthy]
        mixed[n] = {"ran": item["ran"], "status": "🔴 FILE NOT FOUND"}
        cases.append((f"missing {item['ran']} among healthy", mixed, 0, False,
                      f"{item['ran']}: 🔴 FILE NOT FOUND"))
    cases.extend([
        ("load error among healthy", [_healthy(), {"ran": "RAN2", "status": "🔴 LOAD ERROR: fixture"}],
         0, False, "RAN2: 🔴 LOAD ERROR: fixture"),
        ("all errors", [{"ran": "BASE", "status": "🔴 FILE NOT FOUND"}],
         0, False, "BASE: 🔴 FILE NOT FOUND"),
        ("empty response", [], 0, False, "capability_aliases total = 0"),
        ("zero aliases", [_healthy(aliases=0)], 0, False, "capability_aliases total = 0"),
        ("low coverage", [_healthy(registered=5)], 0, False, "Some dict < 50% critical coverage"),
        ("invalid JSON", "invalid fixture", 0, False, "audit script output not JSON"),
        ("producer error", "", 2, False, "synthetic producer error"),
        ("returncode one with data", [_healthy()], 1, True, None),
        ("aggregate aliases policy", [_healthy(aliases=0), _healthy("RAN1")], 0, True, None),
    ])
    for value in ({}, None, True, 1):
        cases.append((f"invalid top-level {value!r}", value, 0, False,
                      "audit script output must be an array"))
    for value in (None, [], {"status": 1}):
        cases.append((f"invalid row {value!r}", [value], 0, False,
                      "invalid dictionary audit record"))
    for field in ('critical_term_registered', 'critical_term_total', 'capability_alias_count'):
        for value in (True, -1, 1.5, '1', None):
            row = dict(_healthy(), **{field: value})
            cases.append((f"invalid {field} {value!r}", [row], 0, False,
                          "invalid dictionary counts"))
    for row in (_healthy(registered=13), dict(_healthy(), critical_term_total=0)):
        cases.append(("invalid critical count bounds", [row], 0, False,
                      "invalid dictionary counts"))
    return cases


def _response(data, code):
    stdout = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return subprocess.CompletedProcess([], code, stdout, "synthetic producer error" if code == 2 else "")


def _assert_call(gate, mock):
    mock.assert_called_once_with(
        [sys.executable, str(gate.PROJECT_ROOT / "scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py"), "--json"],
        capture_output=True, text=True, cwd=gate.PROJECT_ROOT,
    )


def _check_dictionary(gate, data, code):
    with patch.object(gate.subprocess, "run", return_value=_response(data, code)) as mock:
        result = gate.check_l4_dictionary()
        _assert_call(gate, mock)
    return result


def _check_main(gate, data, strict):
    good = {"layer": "synthetic L1-L3", "passed": True, "metric": "fixture", "violation": None}
    output = io.StringIO()
    with contextlib.ExitStack() as stack:
        for name in ("check_l1_code", "check_l2_llm_context", "check_l3_system_prompt"):
            stack.enter_context(patch.object(gate, name, return_value=good))
        mock = stack.enter_context(patch.object(gate.subprocess, "run", return_value=_response(data, 0)))
        stack.enter_context(patch.object(sys, "argv", ["audit_domain_vocab_4_layer.py", *(["--strict"] if strict else [])]))
        stack.enter_context(contextlib.redirect_stdout(output))
        try:
            gate.main()
        except SystemExit as exc:
            code = exc.code
        else:
            raise AssertionError("main must exit explicitly")
        _assert_call(gate, mock)
    return code, output.getvalue()


def main():
    gate = _load_gate()
    failed = 0
    count = 0
    for name, data, code, passed, violation in _cases():
        count += 1
        result = _check_dictionary(gate, data, code)
        ok = result["passed"] is passed and (
            result["violation"] is None if violation is None
            else isinstance(result["violation"], str) and violation in result["violation"]
        )
        print(f"{'PASS' if ok else 'FAIL'} {name}: {result}")
        failed += not ok
    for strict in (False, True):
        for broken in (False, True):
            count += 1
            data = [_healthy()]
            if broken:
                data.append({"ran": "RAN3", "status": "🔴 LOAD ERROR: main fixture"})
            code, output = _check_main(gate, data, strict)
            ok = code == (1 if strict and broken else 0)
            ok = ok and f"4-layer audit: {3 if broken else 4}/4 layers passed" in output
            if broken:
                ok = ok and "RAN3: 🔴 LOAD ERROR: main fixture" in output
            print(f"{'PASS' if ok else 'FAIL'} main strict={strict} broken={broken} exit={code}")
            failed += not ok
    print(f"{count - failed}/{count} PASS; synthetic producer responses only")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
