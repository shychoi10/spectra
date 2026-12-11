"""Exercise the publish harness's actual exit consumers with synthetic boundaries.

Only the selected functions are compiled from the maintained harness. Declaration
readers and downstream probes are fixtures, so these regressions need no case
data, service, or production-module imports.
"""

import ast
import contextlib
import copy
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


HARNESS = Path(__file__).resolve().with_name("test_publish_assertions.py")
FUNCTIONS = {"synth_with", "raised", "exit_signal_probes",
             "declaration_removed_probe", "main"}

def additional_probes():
    """Actual main supplies the probe list; fixtures supply their boundary results."""
    tree = ast.parse(HARNESS.read_text(encoding="utf-8"))
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    names = {n.func.id for n in ast.walk(main) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id.endswith("_probes")}
    defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not names <= defined:
        raise AssertionError(f"main references missing probes: {sorted(names - defined)}")
    return tuple(sorted(names - {"exit_signal_probes"}))


OTHER_PROBES = additional_probes()
SIGNALS = (("empty", {"exit_code": ""}, True),
           ("none", {"exit_code": None}, True),
           ("zero", {"exit_code": 0}, True),
           ("normal", {}, False))
DOMAIN_FAILURE = ("fixture-domain", "fixture", "FAIL", "synthetic domain check")


def load_harness():
    """Keep actual control flow and replace only its external boundaries."""
    tree = ast.parse(HARNESS.read_text(encoding="utf-8"), filename=str(HARNESS))
    functions = [n for n in tree.body
                 if isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS]
    if {n.name for n in functions} != FUNCTIONS:
        raise AssertionError("publish harness functions changed")

    def assertion(_synth, record):
        if "exit_code" in record:
            raise SystemExit(record["exit_code"])

    cb = {"table": {"cell_domain": {"not_recovered": "NR", "other": "kept"}}}
    plan = SimpleNamespace(constraint_bounds=Mock(return_value=cb),
                           Doc=Mock(side_effect=lambda text: SimpleNamespace(text=text)))
    domain = SimpleNamespace(axis_heads=Mock(return_value=["fixture-head"]),
                             check_bounds_domain=Mock(return_value=DOMAIN_FAILURE))
    ns = {"copy": copy, "plan_doc": plan, "D": domain,
          "S": SimpleNamespace(assert_bounds_recovered=Mock(side_effect=assertion),
                               assert_citations_recorded=Mock(side_effect=assertion)),
          "CB": cb, "ITEM": "fixture-item", "NR": "NR",
          "PLAN_STUB": "synthetic plan", "RANGE_FOUND": {},
          "BOUNDS_CASES": [("bounds-" + name, "synthetic signal", {}, record, stop)
                           for name, record, stop in SIGNALS],
          "CITE_CASES": [("cite-" + name, "synthetic signal", {}, record, stop)
                         for name, record, stop in SIGNALS]}
    for name in OTHER_PROBES:
        ns[name] = Mock(return_value=[("fixture-" + name, True)])
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(HARNESS), "exec"), ns)
    return ns


class PublishAssertionSignalTests(unittest.TestCase):
    def setUp(self):
        self.ns = load_harness()
        self.plan = self.ns["plan_doc"]
        self.original_bounds = self.plan.constraint_bounds
        self.original_declaration = copy.deepcopy(self.ns["CB"])

    def run_main(self):
        # Declaration behavior has its own direct tests; main receives its result.
        self.ns["declaration_removed_probe"] = Mock(return_value=(True, DOMAIN_FAILURE))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = self.ns["main"]()
        return code, output.getvalue()

    def test_actual_main_consumes_all_signals_in_both_assertion_suites(self):
        code, output = self.run_main()
        self.assertEqual(code, 0, output)
        for prefix in ("bounds", "cite"):
            for name, _record, _stop in SIGNALS:
                self.assertEqual(output.count(f"[PASS] {prefix}-{name} —"), 1, output)
        for name in ("normal", "empty", "none", "zero"):
            self.assertEqual(output.count(f"[PASS] exit-signal-{name}"), 1, output)
        self.assertIn("SystemExit (사유 문자열 없음)", output)
        self.assertEqual(self.ns["S"].assert_bounds_recovered.call_count, 4)
        self.assertEqual(self.ns["S"].assert_citations_recorded.call_count, 4)
        for probe in OTHER_PROBES:
            self.ns[probe].assert_called_once_with()

    def test_main_rejects_unexpected_stop_in_each_assertion_suite(self):
        for key, prefix in (("BOUNDS_CASES", "bounds"), ("CITE_CASES", "cite")):
            original = self.ns[key]
            for name, record, stop in SIGNALS:
                if not stop:
                    continue
                with self.subTest(suite=key, signal=name):
                    self.ns[key] = [(prefix + "-unexpected", "must return", {}, record, False)]
                    code, output = self.run_main()
                    self.assertEqual(code, 1, output)
                    self.assertIn(f"[FAIL] {prefix}-unexpected —", output)
            self.ns[key] = original

    def test_main_rejects_a_missing_stop_in_each_assertion_suite(self):
        for key, prefix in (("BOUNDS_CASES", "bounds"), ("CITE_CASES", "cite")):
            original = self.ns[key]
            with self.subTest(suite=key):
                self.ns[key] = [(prefix + "-missing", "must stop", {}, {}, True)]
                code, output = self.run_main()
                self.assertEqual(code, 1, output)
                self.assertIn(f"[FAIL] {prefix}-missing —", output)
            self.ns[key] = original

    def test_actual_exit_signal_probes_require_all_four_outcomes(self):
        self.assertEqual(self.ns["exit_signal_probes"](),
                         [(name, True) for name in ("normal", "empty", "none", "zero")])

    def test_raised_preserves_stop_and_reason_separately(self):
        for name, record, stop in SIGNALS:
            with self.subTest(signal=name):
                def invoke():
                    if "exit_code" in record:
                        raise SystemExit(record["exit_code"])
                reason = str(record["exit_code"]) if stop else ""
                self.assertEqual(self.ns["raised"](invoke), (stop, reason))

    def test_declaration_probe_consumes_signals_and_restores_original_reader(self):
        seen = []

        def assertion(synth, record):
            stripped = self.plan.constraint_bounds()
            seen.append(copy.deepcopy(stripped))
            self.assertNotIn("not_recovered", stripped["table"]["cell_domain"])
            self.assertEqual(synth["axes"]["mac"]["bounds"][0]["min"], "NR")
            if "exit_code" in record:
                raise SystemExit(record["exit_code"])

        self.ns["S"].assert_bounds_recovered.side_effect = assertion
        for name, record, stop in SIGNALS:
            with self.subTest(signal=name):
                self.ns["RANGE_FOUND"] = record
                quiet, row = self.ns["declaration_removed_probe"]()
                self.assertEqual(quiet, not stop)
                self.assertEqual(row, DOMAIN_FAILURE)
                self.assertIs(self.plan.constraint_bounds, self.original_bounds)
                self.assertEqual(self.ns["CB"], self.original_declaration)
        self.assertEqual(len(seen), 4)
        self.assertTrue(all(s["table"]["cell_domain"] == {"other": "kept"} for s in seen))
        doc = self.ns["D"].axis_heads.call_args.args[0]
        self.assertEqual(doc.text, self.ns["PLAN_STUB"])
        self.ns["D"].check_bounds_domain.assert_called_with(doc, ["fixture-head"])

    def test_declaration_restores_reader_when_assertion_errors(self):
        problem = RuntimeError("synthetic assertion failure")
        self.ns["S"].assert_bounds_recovered.side_effect = problem
        with self.assertRaises(RuntimeError) as caught:
            self.ns["declaration_removed_probe"]()
        self.assertIs(caught.exception, problem)
        self.assertIs(self.plan.constraint_bounds, self.original_bounds)
        self.assertEqual(self.ns["CB"], self.original_declaration)
        self.ns["D"].check_bounds_domain.assert_not_called()

    def test_declaration_restores_reader_when_domain_checker_errors(self):
        problem = RuntimeError("synthetic domain failure")
        self.ns["D"].check_bounds_domain.side_effect = problem
        with self.assertRaises(RuntimeError) as caught:
            self.ns["declaration_removed_probe"]()
        self.assertIs(caught.exception, problem)
        self.assertIs(self.plan.constraint_bounds, self.original_bounds)
        self.assertEqual(self.ns["CB"], self.original_declaration)

    def test_main_requires_a_downstream_declaration_failure(self):
        self.ns["declaration_removed_probe"] = Mock(
            return_value=(True, ("fixture-domain", "fixture", "PASS", "synthetic")))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.ns["main"]()
        self.assertEqual(code, 1, output.getvalue())
        self.assertIn("[FAIL] not_recovered 선언 제거", output.getvalue())

    def test_current_additional_probe_failures_reach_main_status(self):
        for probe in OTHER_PROBES:
            with self.subTest(probe=probe):
                self.ns[probe].return_value = [("fixture-" + probe, False)]
                code, output = self.run_main()
                self.assertEqual(code, 1, output)
                self.assertIn("[FAIL] fixture-" + probe, output)
                self.ns[probe].return_value = [("fixture-" + probe, True)]


if __name__ == "__main__":
    unittest.main()
