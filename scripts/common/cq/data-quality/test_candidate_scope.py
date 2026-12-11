"""Partial or altered generated input is rejected before any service call."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_all
import generate_candidates
import generate_tier4
import reference_integrity


class CandidateScopeTests(unittest.TestCase):
    def test_phase_scope_does_not_accept_boolean_or_float_equivalence(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'input.json'
            expected = [{'id': 'Q1', 'cypher': 'RETURN 1'}]
            declaration = [('T1', path, 'RAN1', 1, expected)]
            with patch.object(run_all, 'declared_candidates', return_value=declaration), \
                    patch.object(run_all, 'execute') as query:
                for phase in (True, 1.0, '1', None):
                    path.write_text(json.dumps({'metadata': {'wg': 'RAN1', 'phase': phase},
                                                'questions': expected}))
                    with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, 'metadata scope'):
                        run_all.load_candidates()
                query.assert_not_called()

    def test_count_observation_does_not_truncate_or_coerce_values(self):
        for value in (True, 1.9, '1', -1, None):
            with self.subTest(value=value), patch.object(generate_candidates, 'query_dict', return_value=({'v': value}, None)):
                observed, error = generate_candidates.query_scalar(1, 'fixture')
                self.assertIsNone(observed)
                self.assertTrue(error)
        with patch.object(generate_candidates, 'query_dict', return_value=({'v': 0}, None)):
            self.assertEqual(generate_candidates.query_scalar(1, 'fixture'), (0, None))

    def test_missing_file_stops_before_query(self):
        with tempfile.TemporaryDirectory() as name:
            declarations = [('T1', Path(name)/'absent.json', 'RAN1', 1, [{'id':'Q1','cypher':'RETURN 1'}])]
            with patch.object(run_all, 'declared_candidates', return_value=declarations), \
                    patch.object(run_all, 'execute') as query, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(run_all.main(), 1)
                query.assert_not_called()

    def test_complete_input_accepted_but_altered_query_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'input.json'
            expected = [{'id':'Q1','cypher':'RETURN 1'}]
            declarations = [('T1', path, 'RAN1', 1, expected)]
            payload = {'metadata': {'wg':'RAN1','phase':1}, 'questions':expected}
            path.write_text(json.dumps(payload))
            with patch.object(run_all, 'declared_candidates', return_value=declarations):
                self.assertEqual(len(run_all.load_candidates()), 1)
                payload['questions'] = [{'id':'Q1','cypher':'RETURN 99'}]
                path.write_text(json.dumps(payload))
                with self.assertRaisesRegex(ValueError, 'queries differ'):
                    run_all.load_candidates()

    def test_typed_declaration_is_required_and_tamper_rejected_before_query(self):
        expected = [generate_candidates.make_phase1_cqs('RAN1')[0]]
        edits = [None, {}, {'kind': 'invented'},
                 {**expected[0]['evaluation'], 'wg': 'RAN2'},
                 {**expected[0]['evaluation'], 'max_defects': 1},
                 {**expected[0]['evaluation'], 'version': True},
                 {**expected[0]['evaluation'], 'observation': 'backfill_orphans'},
                 {**expected[0]['evaluation'], 'unknown': 'field'}]
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'input.json'
            declaration = [('T1', path, 'RAN1', 1, expected)]
            with patch.object(run_all, 'declared_candidates', return_value=declaration), \
                    patch.object(run_all, 'execute') as query:
                path.write_text(json.dumps({'metadata': {'wg': 'RAN1', 'phase': 1},
                                            'questions': expected}))
                self.assertEqual(len(run_all.load_candidates()), 1)
                for evaluation in edits:
                    with self.subTest(evaluation=evaluation):
                        question = copy.deepcopy(expected[0])
                        if evaluation is None:
                            del question['evaluation']
                        else:
                            question['evaluation'] = evaluation
                        path.write_text(json.dumps({'metadata': {'wg': 'RAN1', 'phase': 1},
                                                    'questions': [question]}))
                        with self.assertRaises(ValueError):
                            run_all.load_candidates()
                query.assert_not_called()

    def test_evaluation_cannot_be_added_to_a_numeric_question(self):
        expected = [{'id': 'Q1', 'cypher': 'RETURN 1'}]
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'input.json'
            payload = {'metadata': {'wg': 'RAN2', 'phase': 1}, 'questions': [
                {**expected[0], 'evaluation': reference_integrity.evaluation_spec('all_orphans')}]}
            path.write_text(json.dumps(payload))
            with patch.object(run_all, 'declared_candidates',
                              return_value=[('T1', path, 'RAN2', 1, expected)]):
                with self.assertRaises(ValueError):
                    run_all.load_candidates()

    def test_only_two_ran1_questions_use_source_grounded_evaluation(self):
        typed = {}
        for generator in (generate_candidates, generate_tier4):
            for (wg, phase), questions in generator.build_questions().items():
                for question in questions:
                    if 'evaluation' in question:
                        self.assertEqual((wg, phase), ('RAN1', 1))
                        typed[question['id']] = question
        self.assertEqual(set(typed), {'CQ-RAN1-P1-DQ-01', 'CQ-RAN1-P1-DQ-T4-04'})
        for identifier, observation, column in (
                ('CQ-RAN1-P1-DQ-01', 'all_orphans', 'raw_orphan_count'),
                ('CQ-RAN1-P1-DQ-T4-04', 'backfill_orphans', 'raw_backfill_orphan_count')):
            question = typed[identifier]
            self.assertEqual(question['evaluation'], reference_integrity.evaluation_spec(observation))
            self.assertTrue(question['cypher'].endswith('RETURN count(n) AS ' + column))
            self.assertNotIn('threshold', question['cypher'])
            self.assertNotIn('WITH count(n)', question['cypher'])
        self.assertEqual(generate_candidates.BASELINES['RAN1']['orphan'], 72)
        self.assertEqual(generate_candidates.orphan_ceiling(generate_candidates.BASELINES['RAN1']), 79)

    def test_preflight_reports_raw_growth_and_uses_the_shared_verdict(self):
        baseline = {'RAN1': copy.deepcopy(generate_candidates.BASELINES['RAN1'])}
        observation = {'status': 'PASS', 'reason': 'source and references verified',
                       'raw_orphan_count': 1295, 'raw_backfill_orphan_count': 5,
                       'explained_count': 1295, 'defect_count': 0, 'defects': [],
                       'source_generation_errors': [], 'evidence': {}}
        output = io.StringIO()
        with patch.object(generate_candidates, 'BASELINES', baseline), \
                patch.object(generate_candidates, 'LIVE_CHECKS', generate_candidates.LIVE_CHECKS[:1]), \
                patch.object(generate_candidates.reference_integrity, 'evaluate',
                             return_value=observation) as evaluate, \
                patch.object(generate_candidates, 'query_scalar') as scalar, \
                contextlib.redirect_stdout(output):
            self.assertEqual(generate_candidates.verify_baselines(), [])
            scalar.assert_not_called()
            self.assertEqual(evaluate.call_args.args[1], 'RAN1')
            self.assertIs(evaluate.call_args.args[3], generate_candidates.query_dict)
        self.assertIn('1295', output.getvalue())
        self.assertIn('+1223', output.getvalue())
        self.assertIn('historical_raw_gate=<= 79', output.getvalue())

    def test_source_generation_failure_blocks_even_with_zero_raw_count(self):
        observation = {'status': 'FAIL', 'reason': 'canonical source generation differs',
                       'raw_orphan_count': 0, 'raw_backfill_orphan_count': 0,
                       'explained_count': 0, 'defect_count': 1, 'defects': [],
                       'source_generation_errors': [{'kind': 'generation_mismatch'}], 'evidence': {}}
        baseline = {'RAN1': copy.deepcopy(generate_candidates.BASELINES['RAN1'])}
        with patch.object(generate_candidates, 'BASELINES', baseline), \
                patch.object(generate_candidates, 'LIVE_CHECKS', generate_candidates.LIVE_CHECKS[:1]), \
                patch.object(generate_candidates.reference_integrity, 'evaluate', return_value=observation), \
                contextlib.redirect_stdout(io.StringIO()):
            failures = generate_candidates.verify_baselines()
            self.assertEqual(failures[0]['kind'], 'reference_integrity')
            self.assertEqual(failures[0]['evaluation'], observation)
            self.assertEqual(generate_candidates.report_and_abort(failures), 1)

    def test_unverifiable_reference_source_is_a_blocking_result_not_a_crash(self):
        observation = {'status': 'FAIL', 'reason': 'source unavailable',
                       'raw_orphan_count': None, 'raw_backfill_orphan_count': None,
                       'explained_count': 0, 'defect_count': 1, 'defects': [],
                       'source_generation_errors': [{'kind': 'unverifiable_reference_contract'}],
                       'evidence': {}}
        with patch.object(generate_candidates, 'BASELINES', {'RAN1': generate_candidates.BASELINES['RAN1']}), \
                patch.object(generate_candidates, 'LIVE_CHECKS', generate_candidates.LIVE_CHECKS[:1]), \
                patch.object(generate_candidates.reference_integrity, 'evaluate', return_value=observation), \
                contextlib.redirect_stdout(io.StringIO()):
            failures = generate_candidates.verify_baselines()
            self.assertEqual(failures[0]['live'], None)
            self.assertEqual(generate_candidates.report_and_abort(failures), 1)

    def test_typed_runner_dispatch_keeps_defects_blocking_and_numeric_queries_unchanged(self):
        question = generate_candidates.make_phase1_cqs('RAN1')[0]
        result = {'status': 'FAIL', 'reason': 'missing expected edge', 'raw_orphan_count': 1295,
                  'raw_backfill_orphan_count': 5, 'explained_count': 1294, 'defect_count': 1,
                  'defects': [{'kind': 'missing_expected_edge'}], 'source_generation_errors': [],
                  'evidence': {}}
        with patch.object(run_all.reference_integrity, 'evaluate', return_value=result) as evaluate, \
                patch.object(run_all, 'execute', return_value=('PASS', [1], None)) as numeric:
            self.assertEqual(run_all.evaluate_candidate('RAN1', question),
                             ('FAIL', result, result['reason']))
            numeric.assert_not_called()
            self.assertIs(evaluate.call_args.args[3], run_all.execute_dict)
            self.assertEqual(run_all.evaluate_candidate('RAN2', {'cypher': 'RETURN 1'}),
                             ('PASS', [1], None))
            numeric.assert_called_once_with(run_all.PORTS['RAN2'], 'RETURN 1')


if __name__ == '__main__':
    unittest.main()
