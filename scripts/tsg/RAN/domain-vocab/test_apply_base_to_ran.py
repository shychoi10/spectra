#!/usr/bin/env python3
"""합성 JSON 파일로 BASE 선택 그룹의 저장·보존·모드·종료 정책을 확인한다.

실제 사전과 axis는 실행하지 않으며 import 때 gate를 로드하지 않는다.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import types
from copy import deepcopy
from datetime import date
from pathlib import Path
from unittest.mock import patch


class _File:
    def __init__(self, name, files, calls):
        self.name, self.files, self.calls = name, files, calls

    def __truediv__(self, name):
        return _File(f"{self.name}/{name}", self.files, self.calls)

    def __str__(self):
        return self.name

    def exists(self):
        self.calls.append(["exists", self.name])
        return self.name in self.files

    def read_text(self):
        self.calls.append(["read", self.name])
        return self.files[self.name]

    def write_text(self, text):
        self.calls.append(["write", self.name, text])
        self.files[self.name] = text
        return len(text)


class _Date:
    @staticmethod
    def today():
        return date(2000, 1, 2)


def _load_gate():
    path = Path(os.environ.get("SPECTRA_BASE_TRANSFER",
                              str(Path(__file__).with_name("apply_base_to_ran.py"))))
    axis = types.ModuleType("axis")
    namespace = {"__file__": str(path), "__name__": "base_transfer_fixture"}
    with patch.dict(sys.modules, {"axis": axis}), patch.object(sys, "path", list(sys.path)):
        exec(compile(path.read_bytes(), str(path), "exec"), namespace)
    return types.SimpleNamespace(**namespace)


def _invoke(gate, base, documents, args=None, ran=1, dry_run=False, repeat=False):
    files = {"BASE.json": json.dumps(base, ensure_ascii=False)}
    files.update({f"fixture/RAN{n}/domain_synonyms.json": json.dumps(d, ensure_ascii=False)
                  for n, d in documents.items()})
    before = dict(files)
    calls = []
    axis = types.SimpleNamespace(tree_path=lambda kind, wg: _File(f"fixture/{wg}", files, calls))
    output, error = io.StringIO(), io.StringIO()
    namespace = gate.main.__globals__
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    with patch.dict(namespace, {"BASE_PATH": _File("BASE.json", files, calls), "axis": axis,
                               "date": _Date, "write_json": write_json}), \
         patch.object(sys, "argv", ["apply_base_to_ran.py", *(args or [])]), \
         contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
        result = None
        try:
            if args is None:
                result = gate.apply_to_ran(ran, dry_run=dry_run)
                if repeat:
                    result = gate.apply_to_ran(ran, dry_run=dry_run)
            else:
                result = gate.main()
        except SystemExit as exc:
            code = exc.code
        else:
            code = 0
    return {"input": before, "files": files, "calls": calls, "result": result,
            "exit": code, "stdout": output.getvalue(), "stderr": error.getvalue()}


def main():
    gate = _load_gate()
    group = gate.NEW_GROUPS[0]
    base = {"synonyms": {group: {"terms": ["synthetic"], "aliases": ["fixture"]},
                         "outside_selection": {"terms": ["outside"]}}}
    doc = {"synonyms": {}, "metadata": {"version": "2.3.4"}, "kept": "fixture"}
    passed = failed = 0

    def case(name, documents, *, args=None, dry_run=False, repeat=False, empty_base=False,
             expected_exit=0, expected_writes=0, missing_key=False, preserve=False,
             expected_version="2.4.0"):
        nonlocal passed, failed
        actual = _invoke(gate, {"synonyms": {}} if empty_base else base, documents,
                         args=args, dry_run=dry_run, repeat=repeat)
        writes = [c for c in actual["calls"] if c[0] == "write"]
        ok = actual["exit"] == expected_exit and len(writes) == expected_writes
        ok = ok and actual["files"]["BASE.json"] == actual["input"]["BASE.json"]
        if expected_writes == 0:
            ok = ok and actual["input"] == actual["files"]
        for n, original in documents.items():
            key = f"fixture/RAN{n}/domain_synonyms.json"
            final = json.loads(actual["files"][key])
            if expected_writes and (args is not None or n == 1):
                wanted = deepcopy(original)
                synonyms = wanted.setdefault("synonyms", {})
                if group not in synonyms:
                    synonyms[group] = deepcopy(base["synonyms"][group])
                    meta = wanted.setdefault("metadata", {})
                    meta.update(version=expected_version, updated="2000-01-02")
                    meta.setdefault("enhancement_log", []).append({
                        "version": expected_version, "date": "2000-01-02",
                        "what": "BASE critical group 1건 추가 (apply_base_to_ran.py)", "added_groups": [group]})
                ok = ok and final == wanted and "outside_selection" not in final.get("synonyms", {})
            if preserve:
                ok = ok and final == original
            if missing_key and not dry_run:
                ok = ok and group in final.get("synonyms", {})
        if repeat:
            ok = ok and actual["result"]["added"] == [] and actual["result"]["existing"] == [group]
        elif args is None:
            expected_added = [] if empty_base or preserve else [group]
            expected_existing = [group] if preserve and not empty_base else []
            ok = ok and actual["result"]["added"] == expected_added
            ok = ok and actual["result"]["existing"] == expected_existing
        if expected_exit == 2:
            ok = ok and actual["calls"] == [] and actual["stdout"] == ""
        if expected_exit == 1:
            ok = ok and "file not found" in actual["stdout"]
        print(f"{'PASS' if ok else 'FAIL'} {name} exit={actual['exit']} writes={len(writes)}")
        passed += ok
        failed += not ok

    all_docs = {n: deepcopy(doc) for n in range(1, 6)}
    case("default dry-run", all_docs, args=[])
    case("explicit dry-run", all_docs, args=["--dry-run"])
    case("apply all five", all_docs, args=["--apply"], expected_writes=5)
    case("apply once", {1: doc}, expected_writes=1)
    case("apply twice preserves version", {1: doc}, repeat=True, expected_writes=1)
    case("missing synonyms persists", {1: {"kept": "fixture"}}, missing_key=True,
         expected_writes=1, expected_version="2.1.0")
    case("missing synonyms dry-run", {1: {"kept": "fixture"}}, missing_key=True, dry_run=True)
    existing = {"synonyms": {group: {"terms": ["existing"]}}, "metadata": {"version": "2.3.4"}}
    case("existing group preserved", {1: existing}, preserve=True)
    case("no selected BASE groups", {1: doc}, empty_base=True, preserve=True)
    invalid = deepcopy(doc)
    invalid["metadata"]["version"] = "unknown"
    case("invalid version fallback", {1: invalid}, expected_writes=1, expected_version="2.1.0")
    for n in range(1, 6):
        remaining = {k: v for k, v in all_docs.items() if k != n}
        case(f"missing RAN{n} apply reports failure", remaining, args=["--apply"], expected_exit=1, expected_writes=4)
        case(f"missing RAN{n} dry-run reports failure", remaining, args=["--dry-run"], expected_exit=1)
    case("conflicting modes dry first", all_docs, args=["--dry-run", "--apply"], expected_exit=2)
    case("conflicting modes apply first", all_docs, args=["--apply", "--dry-run"], expected_exit=2)
    print(f"{passed}/{passed + failed} PASS; synthetic files only")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
