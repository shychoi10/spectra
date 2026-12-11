"""TR audit fixtures exercise input accounting and client cleanup without services."""
import argparse
import ast
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


def functions():
    path = Path(__file__).with_name('audit_tr_impact_grounding.py')
    tree = ast.parse(path.read_text())
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                and node.name in {'audit_wg', 'main'}]
    env = dict(argparse=argparse, QdrantClient=object, WGS=['RAN1'], Counter=Counter,
               EDITING_TYPES={'NewTS', 'NewSection', 'ExtendSection'},
               axis=SimpleNamespace(qdrant_collection=lambda *args: 'fixture_tr'),
               M03=SimpleNamespace(), M05=SimpleNamespace(null_floors=lambda packs: {},
                   adjudicate_tr=lambda pack, floors: ([], [])),
               logger=Mock(), load_titles=lambda wg: {}, tr_in_corpus=lambda *args: False)
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), env)
    return env


class TRAuditContract(unittest.TestCase):
    def test_nochange_without_target_and_absent_corpus_are_accounted(self):
        env = functions()
        env['load_hand_csv'] = lambda wg: [
            {'trNumber': '38.001', 'impactType': 'NoChange', 'impactsSpec': ''},
            {'trNumber': '38.002', 'impactType': 'NewTS', 'impactsSpec': '38.211'}]
        result = env['audit_wg'](None, None, None, 'RAN1')
        self.assertEqual(result['handRows'], 2)
        self.assertEqual(result['corpusAbsentTR'], ['38.001', '38.002'])
        self.assertEqual(result['eligibleEditingPairs'], 0)
        self.assertIsNone(result['topicalCorroborationRate'])
        self.assertEqual(result['handOnly'], 2)

    def test_invalid_or_conflicting_csv_types_stop_before_search(self):
        for rows in ([{'trNumber': '', 'impactType': 'NewTS', 'impactsSpec': '38.211'}],
                     [{'trNumber': '38.001', 'impactType': 'NewTS', 'impactsSpec': ''}],
                     [{'trNumber': '38.001', 'impactType': kind, 'impactsSpec': '38.211'}
                      for kind in ('NewTS', 'ExtendSection')]):
            env = functions()
            env['load_hand_csv'] = lambda wg: rows
            search = env['tr_in_corpus'] = Mock()
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                env['audit_wg'](None, None, None, 'RAN1')
            search.assert_not_called()

    def test_client_closes_when_audit_fails(self):
        env = functions()
        client = Mock()
        env['QdrantClient'] = Mock(return_value=client)
        env['run_audit'] = Mock(side_effect=ValueError('fixture'))
        from unittest.mock import patch
        with patch('sys.argv', ['audit', '--wg', 'RAN1']), self.assertRaises(ValueError):
            env['main']()
        client.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
