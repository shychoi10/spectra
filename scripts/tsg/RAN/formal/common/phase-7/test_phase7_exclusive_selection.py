#!/usr/bin/env python3
"""test_phase7_exclusive_selection.py — exclusive auxiliary CLI selection.

Spec: docs/tsg/build/standards/extraction_policy.md.
Ontology: ASN.1, IE description, and capability auxiliary collections.
Cycle: parse selection flags → invoke mocked step runner.
배경: 상충하는 단계 선택이 실행 전에 거부되는 회귀를 검사한다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-7 -p test_phase7_exclusive_selection.py
LLM 호출: 0건. Execute the current production main AST with its actual step
registry; child scripts and subprocess execution are replaced by a mock.
"""
import argparse
import ast
import contextlib
import io
import re
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


class SelectionTests(unittest.TestCase):
    def setUp(self):
        source = PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py"
        text = source.read_text(encoding="utf-8")
        tree = ast.parse(text)
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        steps = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "AUX_STEPS" for t in n.targets))
        self.run_step = mock.Mock(return_value=0)
        ns = {"argparse": argparse, "re": re, "__doc__": ast.get_docstring(tree),
              "AUX_STEPS": ast.literal_eval(steps), "run_step": self.run_step}
        isolated = ast.fix_missing_locations(ast.Module(body=[main], type_ignores=[]))
        exec(compile(isolated, str(source), "exec"), ns)
        self.main = ns["main"]

    def invoke(self, *flags):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["synthetic", "--wg", "RAN2", *flags]), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return self.main()

    def assert_conflict(self, *flags):
        with self.assertRaises(SystemExit) as exc:
            self.invoke(*flags)
        self.assertEqual(exc.exception.code, 2)
        self.run_step.assert_not_called()

    def test_asn1_and_descriptions_conflict(self):
        self.assert_conflict("--asn1-only", "--descriptions-only")

    def test_asn1_and_capabilities_conflict(self):
        self.assert_conflict("--asn1-only", "--capabilities-only")

    def test_descriptions_and_capabilities_conflict(self):
        self.assert_conflict("--descriptions-only", "--capabilities-only")

    def test_default_selects_all_three_dry_run(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.run_step.call_args_list, [
            mock.call("apply_p1_to_wg.py", "RAN2", False),
            mock.call("p1_1b_extract_ie_descriptions.py", "RAN2", False),
            mock.call("p1_1c_extract_capability_rows.py", "RAN2", False),
        ])

    def test_asn1_only_selects_one(self):
        self.assertEqual(self.invoke("--asn1-only"), 0)
        self.run_step.assert_called_once_with("apply_p1_to_wg.py", "RAN2", False)

    def test_descriptions_only_selects_one(self):
        self.assertEqual(self.invoke("--descriptions-only"), 0)
        self.run_step.assert_called_once_with("p1_1b_extract_ie_descriptions.py", "RAN2", False)

    def test_capabilities_only_selects_one(self):
        self.assertEqual(self.invoke("--capabilities-only", "--apply"), 0)
        self.run_step.assert_called_once_with("p1_1c_extract_capability_rows.py", "RAN2", True)

    def test_derived_refresh_is_selected_with_scoped_targets_for_ran3_and_ran5(self):
        for wg, second in (("RAN3", "apply_p1_to_wg.py"),
                           ("RAN5", "p1_1b_extract_ie_descriptions.py")):
            with self.subTest(wg=wg):
                self.run_step.reset_mock()
                with mock.patch.object(sys, "argv", ["synthetic", "--wg", wg, "--apply", "--spec", "38.413"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.main(), 0)
                self.assertEqual(self.run_step.call_args_list, [
                    mock.call("apply_p1_to_wg.py:p12", wg, True, targets=["38.413"]),
                    mock.call(second, wg, True)])

    def test_derived_refresh_failure_is_reported_and_other_steps_are_attempted(self):
        self.run_step.side_effect = [1, 0]
        with mock.patch.object(sys, "argv", ["synthetic", "--wg", "RAN3", "--apply"]), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.main(), 1)
        self.assertEqual(self.run_step.call_count, 2)

    def test_scoped_derived_command_preserves_base_and_never_runs_asn1(self):
        path = PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py"
        tree = ast.parse(path.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_step")
        runner = mock.Mock(return_value=types.SimpleNamespace(returncode=0))
        ns = dict(sys=sys, SCRIPT_DIR=path.parent, PROJECT_ROOT=PROJECT_ROOT,
                  subprocess=types.SimpleNamespace(run=runner))
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), "exec"), ns)
        for apply in (False, True):
            with self.subTest(apply=apply), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ns["run_step"]("apply_p1_to_wg.py:p12", "RAN3", apply,
                                               targets=["38.413", "38.423"]), 0)
                command = runner.call_args.args[0]
                self.assertIn("--preserve-base", command)
                self.assertIn("--skip-p11", command)
                self.assertNotIn("--skip-p12", command)
                self.assertEqual(command.count("--spec"), 2)
                self.assertEqual("--dry-run" in command, not apply)

    def test_invalid_spec_refuses_before_any_auxiliary_step(self):
        self.assert_conflict("--spec", "../../outside")


if __name__ == "__main__":
    unittest.main(verbosity=2)
