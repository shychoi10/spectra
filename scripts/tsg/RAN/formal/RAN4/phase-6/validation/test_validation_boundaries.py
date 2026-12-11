"""Exercise validation scope, evidence requirements and connection cleanup offline."""
import argparse
import ast
import contextlib
from datetime import datetime
import io
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).parent


def function(filename, name, env):
    source = HERE / filename
    node = next(n for n in ast.parse(source.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module([node], []), str(source), 'exec'), env)
    return env[name]


class ValidationBoundaries(unittest.TestCase):
    def test_labels_require_evidence_and_declared_empty_results_are_checked(self):
        evaluate = function('04_validate_search.py', 'evaluate_result', {})
        result = [dict(tdocNumber='R4-999999', score=0.9)]
        for found in ([], result):
            self.assertEqual(evaluate({}, found)['status'], 'UNVERIFIED_LABELS')
        self.assertEqual(evaluate({'expect_empty': True}, [])['status'], 'PASS')
        self.assertEqual(evaluate({'expect_empty': True}, result)['status'], 'FAIL')
        self.assertEqual(evaluate({'expected_tdocs': ['R4-999999']}, result)['status'], 'PASS')

    def test_historical_filter_fixture_rejects_other_wg_before_connection(self):
        main = function('02_validate_metadata_filters.py', 'main', dict(
            argparse=argparse, DEFAULT_WG='RAN4'))
        with patch.object(sys, 'argv', ['filters', '--wg', 'RAN3']), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main()
        self.assertEqual(caught.exception.code, 2)

    def test_kg_query_failure_closes_both_clients_and_uses_selected_uri(self):
        neo4j, qdrant, axis = Mock(), Mock(), Mock()
        axis.bolt_uri.return_value = 'bolt://synthetic:7999'
        axis.qdrant_collection.return_value = 'ran5_tdoc_chunks'
        factory = Mock(return_value=neo4j)
        fail = Mock(side_effect=RuntimeError('synthetic query failure'))
        main = function('03_validate_kg_consistency.py', 'main', dict(
            argparse=argparse, DEFAULT_WG='RAN4', get_tdoc_prefix=lambda wg: 'R5-',
            axis=axis, GraphDatabase=types.SimpleNamespace(driver=factory),
            QdrantClient=lambda **kw: qdrant, NEO4J_AUTH=('synthetic', 'synthetic'),
            QDRANT_HOST='synthetic', QDRANT_PORT=1, time=time, datetime=datetime,
            validate_existence=fail))
        with patch.object(sys, 'argv', ['kg', '--wg', 'RAN5']), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'query failure'):
            main()
        axis.bolt_uri.assert_called_once_with('RAN5')
        self.assertEqual(factory.call_args.args[0], 'bolt://synthetic:7999')
        neo4j.close.assert_called_once_with()
        qdrant.close.assert_called_once_with()

    def test_search_case_structure_failure_still_closes_client(self):
        qdrant = Mock()
        run = function('04_validate_search.py', 'run_validation', dict(
            Config=object, load_cq_dataset=lambda path: ({}, [{}]),
            SearchClient=lambda config: types.SimpleNamespace(qdrant=qdrant)))
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyError):
            run(types.SimpleNamespace(cq_dataset_path=Path('synthetic'),
                                     qdrant_host='synthetic', qdrant_port=1))
        qdrant.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
