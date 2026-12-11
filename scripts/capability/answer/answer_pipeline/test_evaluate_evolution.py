#!/usr/bin/env python3
"""Offline checks that surface counts never certify answer quality.

Execute actual isolated evaluator functions on synthetic temporary answers.
Only synthetic temporary YAML/answers are read; the spec registry is a fixture.
No private answer, model or service is loaded.
"""
from __future__ import annotations

import ast
import argparse
import io
import re
import sys
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import atomic_io


class EvolutionReportTests(unittest.TestCase):
    def setUp(self):
        self.root = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
        source = Path(__file__).with_name("evaluate_evolution.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        names = {"validate_regression_patterns", "load_regression_patterns",
                 "cited_wg_distribution", "metrics_for_answer", "detect_regressions",
                 "compare_pair", "aggregate_results", "render_report", "answer_key", "discover_pairs", "main"}
        selected = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in selected}, names)
        meanings = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == "METRIC_MEANINGS"
                                for t in n.targets))
        meanings = ast.literal_eval(meanings)
        self.ns = {"re": re, "Counter": Counter, "Path": Path,
                   "argparse": argparse, "sys": sys, "yaml": yaml,
                   "write_text_atomic": atomic_io.write_text_atomic,
                   "PROJECT_ROOT": self.root,
                   "REGRESSION_PATTERNS_PATH": self.root / "synthetic-patterns.yaml",
                   "METRIC_MEANINGS": meanings, "METRIC_KEYS": list(meanings),
                   "_SPEC_REF_RE": re.compile(r"(10\.001|20\.001)"),
                   "spec_registry": SimpleNamespace(wg_for_spec=lambda spec, default=None:
                       {"10.001": "SYNTHETIC1", "20.001": "SYNTHETIC2"}.get(spec, default))}
        module = ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[]))
        exec(compile(module, str(source), "exec"), self.ns)
        self.temp = TemporaryDirectory(prefix="spectra-evolution-synthetic-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.patterns = [{"pattern": "SYNTHETIC_ERROR", "exclude_context_markers": [],
                          "context": "synthetic literal match"}]

    def pair(self, previous, current, patterns=None):
        prev, curr = self.base / "previous.md", self.base / "current.md"
        if previous is not None:
            prev.write_text(previous, encoding="utf-8")
        curr.write_text(current, encoding="utf-8")
        return self.ns["compare_pair"](prev, curr, self.patterns if patterns is None else patterns)

    def report(self, results, patterns=None):
        total = self.ns["aggregate_results"](results)
        return self.ns["render_report"](results, total, "synthetic-prev", "synthetic-curr",
                                         self.patterns if patterns is None else patterns)

    def test_more_markers_do_not_prove_quality(self):
        result = self.pair("synthetic", "```asn1\ninvalid synthetic body\nRule 19\n"
                           "matched_features 10.001 20.001 self-bias")
        self.assertGreater(result["diff"]["asn1_blocks"], 0)
        report = self.report([result])
        self.assertIn("품질 개선 판정: 미실행", report)
        self.assertNotIn("**진화 입증**", report)

    def test_no_patterns_is_an_unexecuted_check(self):
        report = self.report([self.pair("synthetic", "Rule 19", patterns=[])], patterns=[])
        self.assertIn("회귀 검사 미실행", report)
        self.assertIn("설정된 패턴이 없음", report)
        self.assertNotIn("**회귀 0건**", report)

    def test_no_answers_is_an_unexecuted_check(self):
        report = self.report([])
        self.assertIn("회귀 검사 미실행", report)
        self.assertIn("비교 대상 답변이 없음", report)
        self.assertIn("품질 개선 판정: 미실행", report)

    def test_literal_match_is_reported_without_a_quality_verdict(self):
        result = self.pair("synthetic", "SYNTHETIC_ERROR")
        self.assertEqual(len(result["regressions"]), 1)
        report = self.report([result])
        self.assertIn("문자열 패턴 일치 1건", report)
        self.assertIn("품질 개선 판정: 미실행", report)

    def test_missing_previous_answer_is_disclosed(self):
        result = self.pair(None, "```asn1\nsynthetic")
        self.assertIsNone(result["prev_file"])
        self.assertEqual(result["diff"]["asn1_blocks"], 1)
        report = self.report([result])
        self.assertIn("이전 답변 없음: 1건", report)
        self.assertIn("품질 개선 판정: 미실행", report)

    def test_optional_previous_path_and_missing_current_are_distinct(self):
        current = self.base / "current.md"
        current.write_text("synthetic", encoding="utf-8")
        self.assertIsNone(self.ns["compare_pair"](None, current)["prev_file"])
        with self.assertRaises(FileNotFoundError):
            self.ns["compare_pair"](None, self.base / "missing.md")

    def test_pair_discovery_preserves_unique_keys_and_rejects_ambiguity(self):
        previous, current = self.base / "prev", self.base / "curr"
        previous.mkdir()
        current.mkdir()
        (previous / "q1_old.md").write_text("synthetic previous")
        (current / "Q1_new.md").write_text("synthetic current")
        (current / "custom.md").write_text("synthetic custom")
        (current / "directory.md").mkdir()
        discover = self.ns["discover_pairs"]
        self.assertEqual(discover(previous, current), [
            (None, current / "custom.md"), (previous / "q1_old.md", current / "Q1_new.md")])
        for directory, name in ((previous, "Q1_other.md"), (current, "q1_other.md")):
            duplicate = directory / name
            duplicate.write_text("synthetic ambiguous")
            with self.subTest(directory=directory), self.assertRaisesRegex(ValueError, "ambiguous answer key q1"):
                discover(previous, current)
            duplicate.unlink()
        for absent in ("prev", "curr"):
            with self.subTest(absent=absent), self.assertRaisesRegex(ValueError, "directory does not exist"):
                discover(self.base / "missing" if absent == "prev" else previous,
                         self.base / "missing" if absent == "curr" else current)

    def test_numeric_metrics_and_aggregation_are_retained(self):
        result = self.pair("Rule 1", "Rule 1\nRule 2\n```asn1\n10.001 20.001")
        total = self.ns["aggregate_results"]([result])
        self.assertEqual(result["curr_metrics"]["rule_mentions"], 2)
        self.assertEqual(result["diff"]["rule_mentions"], 1)
        self.assertEqual(total["diff"]["asn1_blocks"], 1)
        self.assertEqual(total["curr"]["cross_wg_cites"], 1)
        self.assertEqual(total["regression_count"], 0)
        self.assertIn("| `rule_mentions` | 1 | 2 | +1 |", self.report([result]))

    def test_empty_literal_and_invalid_patterns_refuse_without_an_unbounded_search(self):
        bad = [None, {}, "pattern", [None], [{}],
               [dict(self.patterns[0], pattern="")],
               [dict(self.patterns[0], pattern=0)],
               [dict(self.patterns[0], context=[])],
               [dict(self.patterns[0], exclude_context_markers="skip")],
               [dict(self.patterns[0], exclude_context_markers=[""])],
               [dict(self.patterns[0], exclude_context_markers=[False])],
               [{"pattern": "", "context": "would hang", "exclude_context_markers": ["skip"]}]]
        # Bound the original empty-literal/exclusion loop so a regression fails
        # this test instead of leaving the test process spinning indefinitely.
        def budget(frame, event, arg):
            if event == "line" and frame.f_code.co_name == "detect_regressions":
                budget.remaining -= 1
                if budget.remaining <= 0:
                    raise AssertionError("literal search failed to terminate")
            return budget
        for patterns in bad:
            with self.subTest(patterns=patterns):
                budget.remaining = 1000
                previous = sys.gettrace()
                try:
                    sys.settrace(budget)
                    with self.assertRaises(ValueError):
                        self.ns["detect_regressions"]("skip SYNTHETIC_ERROR", patterns)
                finally:
                    sys.settrace(previous)

    def test_literal_search_and_later_unexcluded_match_are_preserved(self):
        patterns = [dict(self.patterns[0], exclude_context_markers=["SKIP"])]
        result = self.ns["detect_regressions"]("SKIP SYNTHETIC_ERROR" + "x" * 400 + " SYNTHETIC_ERROR", patterns)
        self.assertEqual(len(result), 1)
        self.assertNotIn("SKIP", result[0]["snippet"])
        literal = [dict(self.patterns[0], pattern=".*")]
        self.assertEqual(self.ns["detect_regressions"]("plain text", literal), [])
        self.assertEqual(len(self.ns["detect_regressions"]("literal .* text", literal)), 1)

    def test_empty_and_missing_pattern_documents_keep_unexecuted_behavior(self):
        source = self.base / "patterns.yaml"
        self.assertEqual(self.ns["load_regression_patterns"](source), [])
        for raw in ("", "{}", "patterns: []"):
            source.write_text(raw, encoding="utf-8")
            with self.subTest(raw=raw):
                self.assertEqual(self.ns["load_regression_patterns"](source), [])

    def test_cli_bad_patterns_refuse_before_answers_and_preserve_existing_output(self):
        source, output = self.base / "patterns.yaml", self.base / "report.md"
        output.write_bytes(b"existing synthetic report")
        discover = Mock(side_effect=AssertionError("answers must not be discovered"))
        self.ns["discover_pairs"] = discover
        args = ["evaluate_evolution.py", "--prev-dir", str(self.base / "previous"),
                "--curr-dir", str(self.base / "current"), "--output", str(output),
                "--regression-patterns", str(source)]
        for raw in ("[]", "false", "0", "patterns: null", "patterns: {}", "[",
                    yaml.safe_dump({"patterns": [dict(self.patterns[0], pattern="")]})):
            source.write_text(raw, encoding="utf-8")
            with self.subTest(raw=raw), patch.object(sys, "argv", args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exit_result:
                    self.ns["main"]()
                self.assertEqual(exit_result.exception.code, 2)
                self.assertEqual(output.read_bytes(), b"existing synthetic report")
        discover.assert_not_called()

    def test_custom_pattern_path_is_reported_by_the_actual_cli(self):
        source, output = self.base / "selected.yaml", self.base / "report.md"
        source.write_text(yaml.safe_dump({"patterns": self.patterns}), encoding="utf-8")
        self.ns["discover_pairs"] = Mock(return_value=[])
        args = ["evaluate_evolution.py", "--prev-dir", "synthetic-prev", "--curr-dir", "synthetic-curr",
                "--output", str(output), "--regression-patterns", str(source)]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as exit_result:
                self.ns["main"]()
        self.assertEqual(exit_result.exception.code, 0)
        self.assertIn(f"(`{source}`)", output.read_text())
        self.assertNotIn("(`synthetic-patterns.yaml`)", output.read_text())

    def test_default_and_repository_pattern_labels_remain_relative(self):
        total = self.ns["aggregate_results"]([])
        render = self.ns["render_report"]
        self.assertIn("(`synthetic-patterns.yaml`)", render([], total, "prev", "curr", []))
        self.assertIn("(`selected/patterns.yaml`)", render(
            [], total, "prev", "curr", [], self.root / "selected/patterns.yaml"))

    def test_cli_rejects_input_overwrite_and_preserves_report_on_publication_failure(self):
        previous, current = self.base / "prev", self.base / "curr"
        previous.mkdir()
        current.mkdir()
        answer = current / "q1.md"
        answer.write_bytes(b"original synthetic answer")
        source = self.base / "patterns.yaml"
        source.write_text(yaml.safe_dump({"patterns": self.patterns}))
        for target in (answer, source):
            original = target.read_bytes()
            args = ["evaluate", "--prev-dir", str(previous), "--curr-dir", str(current),
                    "--output", str(target), "--regression-patterns", str(source)]
            with self.subTest(target=target), patch.object(sys, "argv", args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    self.ns["main"]()
                self.assertEqual(raised.exception.code, 2)
            self.assertEqual(target.read_bytes(), original)
        output = self.base / "report.md"
        output.write_bytes(b"previous synthetic report")
        args[args.index("--output") + 1] = str(output)
        with patch.object(sys, "argv", args), patch.object(
                atomic_io.os, "replace", side_effect=OSError("synthetic publication failure")), \
                self.assertRaisesRegex(OSError, "synthetic publication failure"):
            self.ns["main"]()
        self.assertEqual(output.read_bytes(), b"previous synthetic report")
        self.assertEqual(answer.read_bytes(), b"original synthetic answer")
        self.assertEqual(set(self.base.iterdir()), {previous, current, source, output})

    def test_cli_report_is_kept_outside_discovery_and_repeated_runs_keep_the_same_pairs(self):
        previous, current = self.base / "prev", self.base / "curr"
        previous.mkdir()
        current.mkdir()
        (current / "q1.md").write_text("synthetic answer")
        source = self.base / "patterns.yaml"
        source.write_text(yaml.safe_dump({"patterns": self.patterns}))
        args = ["evaluate", "--prev-dir", str(previous), "--curr-dir", str(current),
                "--output", "unused", "--regression-patterns", str(source)]
        for directory in (previous, current):
            output = directory / "report.md"
            args[args.index("--output") + 1] = str(output)
            with self.subTest(directory=directory), patch.object(sys, "argv", args), \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                self.ns["main"]()
            self.assertEqual(raised.exception.code, 2)
            self.assertFalse(output.exists())
        output = self.base / "report.md"
        args[args.index("--output") + 1] = str(output)
        reports = []
        for _ in range(2):
            with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()), \
                    self.assertRaises(SystemExit) as raised:
                self.ns["main"]()
            self.assertEqual(raised.exception.code, 0)
            reports.append(output.read_bytes())
            self.assertEqual(self.ns["discover_pairs"](previous, current), [(None, current / "q1.md")])
        self.assertEqual(reports[0], reports[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
