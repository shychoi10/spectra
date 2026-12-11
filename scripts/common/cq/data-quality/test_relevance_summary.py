"""A perfectly ordered set of irrelevant hits cannot assert semantic success."""
import ast
import contextlib
from datetime import datetime
import hashlib
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest


class RelevanceSummaryTests(unittest.TestCase):
    def test_recall_input_preserves_null_and_rejects_invalid_measurements_before_search(self):
        source = Path(__file__).with_name('llm_relevance_eval.py')
        tree = ast.parse(source.read_text())
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name in {'load_existing_recall', 'run_evaluation'}]
        clients = []
        env = dict(Path=Path, json=json, math=math, Config=object,
                   Optional=__import__('typing').Optional,
                   PHASE_CONFIG={6: {'name': 'fixture'}},
                   RelevanceEvaluator=lambda config: clients.append(config),
                   load_cq_dataset=lambda p: ([{'id': 'Q1'}], {}))
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root / 'recall.json'
            config = SimpleNamespace(phase=6, wg='RAN1', cq_dataset_path=root/'cq.json',
                                     existing_results_path=path)
            config.cq_dataset_path.write_text('{}')
            self.assertEqual(env['load_existing_recall'](path), {})
            malformed = [[], {'results': {}}, {'results': [None]},
                         {'results': [{'id': 'Q1'}, {'id': 'Q1'}]},
                         {'results': [{'id': 'Q1', 'evaluation': []}]}]
            malformed.extend({'results': [{'id': 'Q1', 'recall_at_10': value}]}
                             for value in (True, '0.5', -0.1, 1.1, 10**400, float('nan'), float('inf')))
            for payload in malformed:
                path.write_text(json.dumps(payload))
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    env['load_existing_recall'](path)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertIsNone(env['run_evaluation'](config))
            self.assertEqual(clients, [])
            for key, row, expected in (
                    ('results', {'id': 'Q1', 'recall_at_10': 0}, 0),
                    ('cq_results', {'cq_id': 'Q1', 'evaluation': {'recall': 1, 'status': 'PASS'}}, 1),
                    ('searchResults', {'id': 'Q1', 'evaluation': {'status': 'UNKNOWN'}}, None)):
                path.write_text(json.dumps({key: [row]}))
                self.assertEqual(env['load_existing_recall'](path)['Q1']['recall_at_k'], expected)
            path.write_text('{')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(env['run_evaluation'](config))
            self.assertEqual(clients, [])

    def test_dataset_rejects_empty_malformed_and_colliding_question_ids(self):
        source = Path(__file__).with_name('llm_relevance_eval.py')
        tree = ast.parse(source.read_text())
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name in {'normalize_question', 'load_cq_dataset', 'load_judgments'}]
        env = {'Path': Path, 'json': json}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'input.json'
            cases = [[], {}, {'questions': []}, {'questions': [None]},
                     {'questions': [{'question': ' '}]},
                     {'questions': [{'id': 'same', 'question': 'Q'}, {'id': 'same', 'question': 'Q2'}]},
                     {'questions': [{'question': 'Q'}, {'id': 'CQ-001', 'question': 'Q2'}]},
                     {'questions': [{'question': 'Q', 'filters': ['unsupported']}]}]
            for value in cases:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    path.write_text(json.dumps(value))
                    env['load_cq_dataset'](path)
            path.write_text(json.dumps({'cqs': [{'cq_id': 'one', 'query': 'fixture'}]}))
            self.assertEqual(env['load_cq_dataset'](path)[0][0]['id'], 'one')
        for value in ([], {'CQ1#1': {'score': 3, 'fingerprint': 'not-a-digest'}}):
            with self.subTest(judgments=value), self.assertRaises(ValueError):
                env['load_judgments'](value)

    def test_low_relevance_is_not_semantic_success_or_model_replacement_evidence(self):
        # Execute the real evaluator orchestration with an offline search/judge.
        # Imports of local embedding runtimes are deliberately outside this test.
        source = Path(__file__).with_name('llm_relevance_eval.py')
        tree = ast.parse(source.read_text())
        names = {'dcg', 'ndcg_at_k', 'prompt_fingerprint', 'run_evaluation', '_evaluate_questions'}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]

        closed = []

        class OfflineEvaluator:
            judgments = {}
            used_judgments = set()
            def __init__(self, config):
                self.qdrant = SimpleNamespace(close=lambda: closed.append(True))
            def search(self, *args):
                return [{'doc_id': f'D{i}', 'score': 0.1} for i in range(10)]
            def build_prompt(self, *args):
                return 'fixture'
            def judge_relevance(self, *args):
                return 1

        env = dict(write_text_atomic=lambda p, text: p.write_text(text), math=math, hashlib=hashlib, json=json, datetime=datetime, Config=object,
                   Optional=__import__('typing').Optional, Path=Path,
                   PHASE_CONFIG={6: {'name': 'fixture'}}, RelevanceEvaluator=OfflineEvaluator,
                   load_cq_dataset=lambda p: ([{'id': 'CQ1', 'question': 'Q', 'search_query': 'Q'}], {}),
                   load_existing_recall=lambda p: {})
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            dataset = root/'input.json'
            dataset.write_text('{}')
            config = SimpleNamespace(phase=6, wg='RAN1', cq_dataset_path=dataset,
                    existing_results_path=root/'old.json', output_path=root/'out.json',
                    collection_name='fixture', top_k=10, semantic_pass_threshold=0.6,
                    dump_prompts_path=None, judgments_path=root/'judgments.json')
            with contextlib.redirect_stdout(io.StringIO()):
                result = env['run_evaluation'](config)
            self.assertEqual(result['summary']['avg_ndcg_at_10'], 1.0)
            self.assertIsNone(result['results'][0]['semantic_pass'])
            self.assertIsNone(result['summary']['semantic_pass_ratio'])
            self.assertEqual(result['summary']['reembed_recommendation'], 'REQUIRES_CONTROLLED_COMPARISON')
            self.assertEqual(closed, [True])


if __name__ == '__main__':
    unittest.main()
