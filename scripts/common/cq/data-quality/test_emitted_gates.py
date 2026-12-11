#!/usr/bin/env python3
"""CQ generator ambiguity must fail before replacing any candidate file.

Spec: scripts/common/cq/README.md generation and rebaseline contract.
Ontology: candidate question IDs and human baseline evidence.
Cycle: offline producer regression.
Uses temporary synthetic inputs; no service or existing log is opened.
"""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import emitted_gates as gates
import run_all
import generate_candidates


class GeneratorInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.question = {"id": "Q1", "category": "synthetic", "question": "Fixture?", "cypher": "RETURN 1"}
        self.grouped = {("RAN1", 1): [deepcopy(self.question)],
                        ("RAN2", 1): [deepcopy(self.question)]}
        for wg, phase in self.grouped:
            self.path(wg, phase).write_text(json.dumps({
                "metadata": {"baseline_note": "human evidence"},
                "questions": [{**self.question, "baseline_note": "human question evidence"}]}))

    def path(self, wg, phase):
        return self.root / f"{wg}-{phase}.json"

    def run_generator(self, **flags):
        with redirect_stdout(io.StringIO()):
            return gates.run(self.grouped, self.path, lambda wg, phase: {"wg": wg, "phase": phase},
                             verify_only=flags.get("verify_only", False),
                             rebaseline=flags.get("rebaseline", False), label="synthetic",
                             literal_name="synthetic generator", note_place="synthetic register")

    def test_duplicate_disk_ids_fail_before_any_write_even_with_rebaseline(self):
        bad = self.path("RAN2", 1)
        payload = json.loads(bad.read_text())
        # The old dict comprehension kept the second Q1, hid the first query,
        # and permitted both files to be replaced without a gate_changed row.
        payload["questions"].insert(0, {**self.question, "cypher": "RETURN 99"})
        bad.write_text(json.dumps(payload))
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        for flags in ({}, {"verify_only": True}, {"rebaseline": True}):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_generator(**flags), 1)
                self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_duplicate_literal_ids_fail_before_any_write(self):
        self.grouped[("RAN2", 1)].append(deepcopy(self.question))
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        self.assertEqual(self.run_generator(rebaseline=True), 1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_duplicate_json_members_fail_before_any_write_at_every_depth(self):
        questions = json.dumps([self.question])
        hidden = json.dumps([{**self.question, "id": "HIDDEN", "cypher": "RETURN 99"}])
        # JSON's default parser keeps only the last key, hiding scientific or
        # human evidence before the question-ID guard can inspect it.
        payloads = (
            '{"metadata":{},"questions":' + hidden + ',"questions":' + questions + '}',
            '{"metadata":{"baseline_note":"hidden"},"metadata":{},"questions":' + questions + '}',
            '{"metadata":{},"questions":[{"id":"Q1","category":"synthetic",'
            '"question":"Fixture?","cypher":"RETURN 99","cypher":"RETURN 1"}]}',
            '{"metadata":{"baseline_note":"first","baseline_note":"last"},"questions":' + questions + '}',
        )
        for raw in payloads:
            for flags in ({}, {"verify_only": True}, {"rebaseline": True}):
                with self.subTest(raw=raw, flags=flags):
                    self.path("RAN2", 1).write_text(raw)
                    before = {p: p.read_bytes() for p in self.root.iterdir()}
                    self.assertEqual(self.run_generator(**flags), 1)
                    self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_malformed_later_file_fails_before_earlier_file_is_replaced(self):
        for questions in (None, {}, [False], [{"id": ["Q1"]}], [{"id": " "}]):
            with self.subTest(questions=questions):
                self.path("RAN2", 1).write_text(json.dumps({"metadata": {}, "questions": questions}))
                before = {p: p.read_bytes() for p in self.root.iterdir()}
                self.assertEqual(self.run_generator(), 1)
                self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_normal_generation_preserves_human_baseline_evidence(self):
        self.assertEqual(self.run_generator(), 0)
        for path in self.root.iterdir():
            payload = json.loads(path.read_text())
            self.assertEqual(payload["metadata"]["baseline_note"], "human evidence")
            self.assertEqual(payload["questions"][0]["baseline_note"], "human question evidence")

    def test_verify_only_requires_every_declared_file(self):
        self.path("RAN2", 1).unlink()
        before = self.path("RAN1", 1).read_bytes()
        self.assertEqual(self.run_generator(verify_only=True), 1)
        self.assertEqual(self.path("RAN1", 1).read_bytes(), before)
        self.assertFalse(self.path("RAN2", 1).exists())
        self.assertEqual(self.run_generator(), 0)
        self.assertTrue(self.path("RAN2", 1).exists())

    def test_later_serialization_failure_preserves_all_files_and_literal_inputs(self):
        self.grouped[("RAN2", 1)][0]["baseline_note"] = float("nan")
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        literal = deepcopy(self.grouped)
        self.assertEqual(self.run_generator(), 1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})
        self.assertNotIn("baseline_note", self.grouped[("RAN1", 1)][0])
        self.assertEqual(self.grouped[("RAN2", 1)][0].keys(), literal[("RAN2", 1)][0].keys())

    def test_replace_failure_preserves_destination_and_cleans_temporary_file(self):
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        with patch("scripts.common.common.atomic_io.os.replace", side_effect=OSError("fixture replace failure")):
            self.assertEqual(self.run_generator(), 1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_evaluation_changes_are_blocking_including_removal_and_json_types(self):
        spec = {"kind": "source_grounded_reference_integrity", "version": 1,
                "wg": "RAN1", "observation": "all_orphans", "max_defects": 0}
        cases = (({}, {"evaluation": spec}), ({"evaluation": spec}, {}),
                 ({"evaluation": {**spec, "version": True}}, {"evaluation": spec}),
                 ({"evaluation": {**spec, "max_defects": 1}}, {"evaluation": spec}),
                 ({"evaluation": None}, {}), ({}, {"evaluation": None}))
        for old, fresh in cases:
            with self.subTest(old=old, fresh=fresh):
                payload = {"metadata": {}, "questions": [{**self.question, **old}]}
                self.path("RAN1", 1).write_text(json.dumps(payload))
                self.grouped[("RAN1", 1)] = [{**self.question, **fresh}]
                before = {p: p.read_bytes() for p in self.root.iterdir()}
                with redirect_stdout(io.StringIO()):
                    problems = gates.compare(self.grouped, self.path, "synthetic")
                self.assertEqual([(p["kind"], p["field"]) for p in problems],
                                 [("gate_changed", "evaluation")])
                self.assertEqual(self.run_generator(), 1)
                self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_evaluation_rebaseline_preserves_human_evidence(self):
        spec = {"kind": "source_grounded_reference_integrity", "version": 1,
                "wg": "RAN1", "observation": "all_orphans", "max_defects": 0}
        self.grouped[("RAN1", 1)][0]["evaluation"] = spec
        self.assertEqual(self.run_generator(rebaseline=True), 0)
        payload = json.loads(self.path("RAN1", 1).read_text())
        self.assertEqual(payload["questions"][0]["evaluation"], spec)
        self.assertEqual(payload["metadata"]["baseline_note"], "human evidence")
        self.assertEqual(payload["questions"][0]["baseline_note"], "human question evidence")


class TypedRunnerTests(unittest.TestCase):
    def test_numeric_runner_rejects_null_and_nonfinite_measurements_without_requiring_integer_average(self):
        cases = [([0], 'PASS'), ([4.1, 25, 475], 'PASS'),
                 ([None], 'FAIL'), ([0, None], 'FAIL'), ([True], 'FAIL'),
                 (['0'], 'FAIL'), ([-1], 'FAIL'), ([float('nan')], 'FAIL'),
                 ([float('inf')], 'FAIL'), ([0, float('nan')], 'FAIL')]
        for row, expected in cases:
            payload = {'results': [{'columns': [f'v{i}' for i in range(len(row))],
                                    'data': [{'row': row}]}]}
            with self.subTest(row=row), \
                    patch.object(run_all.credentials, 'neo4j_http_authorization', return_value='fixture'), \
                    patch.object(run_all.urllib.request, 'urlopen',
                                 return_value=io.StringIO(json.dumps(payload))):
                status, values, error = run_all.execute(1, 'fixture')
                self.assertEqual(status, expected)
                self.assertEqual(error is None, expected == 'PASS')
        payload = {'results': [{'columns': ['c'], 'data': []}]}
        with patch.object(run_all.credentials, 'neo4j_http_authorization', return_value='fixture'), \
                patch.object(run_all.urllib.request, 'urlopen',
                             return_value=io.StringIO(json.dumps(payload))):
            self.assertEqual(run_all.execute(1, 'fixture'), ('NO_DATA', [], None))

    def test_aggregate_response_ambiguity_is_rejected_by_both_consumers(self):
        bad_results = (
            {"columns": ["v"], "data": [{"row": [0]}, {"row": [100]}]},
            {"columns": ["v", "v"], "data": [{"row": [0, 100]}]},
            {"columns": ["v", "hidden"], "data": [{"row": [0]}]},
            {"columns": ["v"], "data": [{"row": [0, 100]}]},
            {"columns": [False], "data": [{"row": [0]}]},
            {"columns": [], "data": [{"row": []}]},
            {"columns": ["v"], "data": {}},
        )
        payloads = [{"results": [result]} for result in bad_results]
        payloads.extend(([], {"results": []}, {"results": [bad_results[0], bad_results[0]]}))
        for payload in payloads:
            for consumer in (run_all.execute_dict, generate_candidates.query_dict):
                with self.subTest(payload=payload, consumer=consumer.__module__), \
                        patch.object(run_all.credentials, 'neo4j_http_authorization', return_value='fixture'), \
                        patch.object(run_all.urllib.request, 'urlopen',
                                     return_value=io.StringIO(json.dumps(payload))):
                    value, error = consumer(1, 'RETURN 1')
                    self.assertIsNone(value)
                    self.assertTrue(error)
        payload = {"results": [{"columns": ["v"], "data": [{"row": [0]}]}]}
        with patch.object(run_all.credentials, 'neo4j_http_authorization', return_value='fixture'), \
                patch.object(run_all.urllib.request, 'urlopen',
                             return_value=io.StringIO(json.dumps(payload))) as request:
            self.assertEqual(generate_candidates.query_dict(1, 'RETURN 0'), ({'v': 0}, None))
            self.assertEqual(request.call_args.kwargs['timeout'], 60)

    def test_credentials_failure_is_a_failed_result_before_network_access(self):
        for consumer in (run_all.execute_dict, generate_candidates.query_dict, run_all.execute):
            with self.subTest(consumer=consumer.__name__), \
                    patch.object(run_all.credentials, 'neo4j_http_authorization',
                                 side_effect=ValueError('fixture missing credentials')), \
                    patch.object(run_all.urllib.request, 'urlopen') as request:
                result = consumer(1, 'RETURN 1')
                self.assertIn('fixture missing credentials', result[-1])
                request.assert_not_called()

    def test_result_publication_failure_preserves_old_report_and_allows_retry(self):
        payload = {'metadata': {'wg': 'RAN1', 'phase': 1},
                   'questions': [{'id': 'Q1', 'cypher': 'RETURN 1'}]}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            report = root / 'logs/common/cq-data-quality/last_run_results.json'
            report.parent.mkdir(parents=True)
            before = b'previous complete report\n'
            with patch.object(run_all.axis, 'PROJECT_ROOT', root), \
                    patch.object(run_all, 'load_candidates', return_value=[('T1', payload)]), \
                    patch.object(run_all, 'execute', return_value=('PASS', [1], None)), \
                    redirect_stdout(io.StringIO()), patch('sys.stderr', new_callable=io.StringIO):
                atomic_os = run_all.write_text_atomic.__globals__['os']
                for fault in (OSError('fixture fsync'), KeyboardInterrupt()):
                    report.write_bytes(before)
                    with patch.object(atomic_os, 'fsync', side_effect=fault):
                        if isinstance(fault, KeyboardInterrupt):
                            with self.assertRaises(KeyboardInterrupt):
                                run_all.main()
                        else:
                            self.assertEqual(run_all.main(), 1)
                    self.assertEqual(report.read_bytes(), before)
                    self.assertEqual(list(report.parent.iterdir()), [report])
                    self.assertEqual(run_all.main(), 0)
                    self.assertEqual(json.loads(report.read_text())['summary'],
                                     {'PASS': 1, 'NO_DATA': 0, 'FAIL': 0})

    def test_named_column_adapter_retains_raw_observations_and_fails_on_errors(self):
        responses = (
            ({"results": [{"columns": ["raw_orphan_count"],
                           "data": [{"row": [1295]}]}]}, {"raw_orphan_count": 1295}),
            ({"errors": [{"code": "synthetic error"}]}, None),
            ({"results": [{"columns": ["nodes"], "data": []}]}, None),
            ({"results": []}, None),
        )
        for response, expected in responses:
            with self.subTest(response=response), \
                    patch.object(run_all.credentials, 'neo4j_http_authorization', return_value='Basic fixture'), \
                    patch.object(run_all.urllib.request, "urlopen",
                                 return_value=io.StringIO(json.dumps(response))):
                value, error = run_all.execute_dict(17475, "RETURN 1")
                self.assertEqual(value, expected)
                self.assertEqual(error is None, expected is not None)

    def test_typed_verdict_errors_fail_closed_without_using_the_numeric_runner(self):
        question = {"id": "synthetic", "cypher": "RETURN 1", "evaluation": {}}
        for result in (None, {}, {"status": "NO_DATA"}, {"status": "PASS", "bad": {1}}):
            with self.subTest(result=result), \
                    patch.object(run_all.reference_integrity, "evaluate", return_value=result), \
                    patch.object(run_all, "execute") as numeric:
                status, value, error = run_all.evaluate_candidate("RAN1", question)
                self.assertEqual((status, value["status"]), ("FAIL", "FAIL"))
                self.assertIn("typed evaluation failed", error)
                numeric.assert_not_called()

    def test_evaluator_exit_is_a_failed_gate(self):
        question = {"id": "synthetic", "cypher": "RETURN 1", "evaluation": {}}
        with patch.object(run_all.reference_integrity, "evaluate", side_effect=SystemExit(2)):
            status, value, error = run_all.evaluate_candidate("RAN1", question)
        self.assertEqual((status, value["defect_count"]), ("FAIL", 1))
        self.assertIn("typed evaluation failed", error)


class TypedDriftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[2] / "data-integrity/detect_baseline_drift.py"
        spec = importlib.util.spec_from_file_location("synthetic_baseline_drift", path)
        cls.drift = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.drift)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.typed = {"id": "typed", "cypher": "RETURN 1", "evaluation": {}}
        self.numeric = {"id": "numeric", "cypher":
                        "MATCH (n) WITH count(n) AS amount WHERE amount >= 1 AND amount <= 2 RETURN amount"}

    def run_drift(self, result=None, *, error=None, questions=None):
        payload = {"metadata": {"wg": "RAN1", "phase": 1},
                   "questions": questions if questions is not None else [self.typed, self.numeric]}
        output = io.StringIO()
        with patch.object(self.drift, "PROJECT_ROOT", self.root), \
                patch.object(self.drift.axis, "tree_path", return_value=self.root / "logs/fixture"), \
                patch.object(self.drift._cq, "load_candidates", return_value=[("T1", payload)]), \
                patch.object(self.drift, "execute", return_value=({"amount": 2}, None)) as execute, \
                patch.object(self.drift._cq.reference_integrity, "evaluate",
                             return_value=result, side_effect=error) as evaluate, \
                redirect_stdout(output):
            code = self.drift.main()
            self.assertIs(evaluate.call_args.args[3], execute)
        report = json.loads((self.root / "logs/common/data-integrity/baseline_drift_report.json").read_text())
        return code, report, output.getvalue()

    def test_raw_growth_is_reported_and_numeric_thresholds_keep_their_meaning(self):
        result = {"status": "PASS", "reason": "source verified", "raw_orphan_count": 1295,
                  "raw_backfill_orphan_count": 5, "defect_count": 0}
        code, report, output = self.run_drift(result)
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"total": 2, "evaluated": 2, "in_range": 1,
                                           "drift": 0, "skipped": 0, "typed_pass": 1, "typed_fail": 0})
        self.assertEqual(report["typed_evaluations"][0]["evaluation"], result)
        self.assertIn("raw_orphan_count=1295 raw_backfill_orphan_count=5 defect_count=0", output)

    def test_failed_typed_gate_blocks_even_with_zero_raw_counts(self):
        result = {"status": "FAIL", "reason": "source generation mismatch", "raw_orphan_count": 0,
                  "raw_backfill_orphan_count": 0, "defect_count": 1}
        code, report, _ = self.run_drift(result)
        self.assertEqual(code, 1)
        self.assertEqual(report["summary"]["typed_fail"], 1)
        self.assertEqual(report["summary"]["skipped"], 0)

    def test_evaluator_exception_is_a_failed_gate_rather_than_a_skip(self):
        code, report, _ = self.run_drift(error=RuntimeError("synthetic source read failure"))
        self.assertEqual(code, 1)
        self.assertEqual(report["summary"]["typed_fail"], 1)
        self.assertEqual(report["summary"]["skipped"], 0)
        self.assertIn("synthetic source read failure", report["typed_evaluations"][0]["evaluation"]["reason"])

    def test_candidate_input_failure_prevents_queries_and_report_writes(self):
        with patch.object(self.drift, "PROJECT_ROOT", self.root), \
                patch.object(self.drift._cq, "load_candidates", side_effect=ValueError("missing evaluation")), \
                patch.object(self.drift, "execute") as execute, \
                patch.object(self.drift._cq, "evaluate_typed") as evaluate, \
                redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(self.drift.main(), 1)
            execute.assert_not_called()
            evaluate.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_gate_display_preserves_strict_and_not_equal_operators(self):
        predicates = {"amount": [(">", 1), ("<", 3), ("<>", 2)]}
        self.assertEqual(self.drift.render_gate(predicates),
                         "amount>1 AND amount<3 AND amount<>2")

    def test_raw_query_uses_shared_response_validation_and_keeps_timeout(self):
        responses = (
            ({"columns": ["amount"], "data": [{"row": [2]}]}, {"amount": 2}),
            ({"columns": ["amount"], "data": [{"row": [2]}, {"row": [9]}]}, None),
            ({"columns": ["amount", "amount"], "data": [{"row": [2, 9]}]}, None),
            ({"columns": ["amount"], "data": [{"row": []}]}, None),
        )
        cq = self.drift._cq
        for response, expected in responses:
            with self.subTest(response=response), \
                    patch.object(cq.credentials, 'neo4j_http_authorization', return_value='fixture'), \
                    patch.object(cq.urllib.request, 'urlopen',
                                 return_value=io.StringIO(json.dumps({'results': [response]}))) as request:
                value, error = self.drift.execute(1, 'RETURN 2')
                self.assertEqual(value, expected)
                self.assertEqual(error is None, expected is not None)
                self.assertEqual(request.call_args.kwargs['timeout'], 60)

    def test_report_failure_preserves_previous_bytes_and_cleans_temporary_file(self):
        payload = {"metadata": {"wg": "RAN1", "phase": 1}, "questions": [self.numeric]}
        report = self.root / 'logs/common/data-integrity/baseline_drift_report.json'
        report.parent.mkdir(parents=True)
        before = b'previous complete report\n'
        with patch.object(self.drift, 'PROJECT_ROOT', self.root), \
                patch.object(self.drift.axis, 'tree_path', return_value=self.root / 'logs/fixture'), \
                patch.object(self.drift._cq, 'load_candidates', return_value=[('T1', payload)]), \
                patch.object(self.drift, 'execute', return_value=({'amount': 2}, None)), \
                redirect_stdout(io.StringIO()):
            atomic_os = self.drift.write_json_atomic.__globals__['os']
            for operation in ('fsync', 'replace'):
                for error in (OSError('fixture publication'), KeyboardInterrupt()):
                    report.write_bytes(before)
                    with patch.object(atomic_os, operation, side_effect=error), \
                            self.assertRaises(type(error)):
                        self.drift.main()
                    self.assertEqual(report.read_bytes(), before)
                    self.assertEqual(list(report.parent.iterdir()), [report])
                    self.assertEqual(self.drift.main(), 0)

    def test_invalid_numeric_measurement_is_unevaluated_and_fails(self):
        payload = {"metadata": {"wg": "RAN1", "phase": 1}, "questions": [self.numeric]}
        for value in (None, False, "2", [], float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=repr(value)), \
                    patch.object(self.drift, "PROJECT_ROOT", self.root), \
                    patch.object(self.drift.axis, "tree_path", return_value=self.root / "logs/fixture"), \
                    patch.object(self.drift._cq, "load_candidates", return_value=[("T1", payload)]), \
                    patch.object(self.drift, "execute", return_value=({"amount": value}, None)), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(self.drift.main(), 1)
                report = json.loads((self.root / "logs/common/data-integrity/baseline_drift_report.json").read_text())
                self.assertEqual((report["summary"]["evaluated"], report["summary"]["skipped"]), (0, 1))
                self.assertIn("finite numeric", report["skipped"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
