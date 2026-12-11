"""Exercise actual health probes with isolated records and in-memory clients."""
from contextlib import redirect_stdout
from copy import deepcopy
import argparse
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import scope_contract

PROJECT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())


class AnchorHealthBoundaryTests(unittest.TestCase):
    def load(self, wg):
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/verification/cq_probe_anchor_health.py'
        spec = importlib.util.spec_from_file_location(f'anchor_health_fixture_{wg}', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_import_and_qdrant_ratification_need_no_measurement_records_or_graph(self):
        def add_arguments(parser, sections):
            parser.add_argument('--ratify-qdrant', action='store_true')
            parser.add_argument('--basis')
        contract = SimpleNamespace(add_ratify_args=add_arguments,
            selected_sections=lambda parser, args, sections: args.ratify_qdrant)
        source = SimpleNamespace(WG='fixture', scope_contract=contract)
        for wg in range(1, 6):
            with patch.object(Path, 'read_text', side_effect=AssertionError('unexpected record read')):
                module = self.load(wg)
                with (patch.object(module, 'load_module', return_value=source),
                      patch.object(module, 'load_inputs') as inputs,
                      patch.object(module.GraphDatabase, 'driver') as connect,
                      patch.object(module, 'ratify_qdrant') as ratify):
                    module.run(['--ratify-qdrant', '--basis', 'synthetic'])
                    inputs.assert_not_called()
                    connect.assert_not_called()
                    ratify.assert_called_once_with('synthetic')

    def test_vector_reproduction_rejects_invalid_dimensions_and_nonfinite_values(self):
        for wg in range(1, 6):
            module = self.load(wg)
            self.assertEqual(module._cos([1., 0.], [1., 0.]), 1.)
            for left, right in (([], []), ([1.], [1., 0.]), ([0.], [1.]),
                                ([float('nan')], [1.]), ([float('inf')], [1.]),
                                ([True], [1.]), ([1e308], [1e308])):
                with self.assertRaises(ValueError):
                    module._cos(left, right)
            module.m03 = SimpleNamespace(COLLECTION='fixture', VEC_DIM=2)
            for vector in ([0., 0.], [1.], [float('nan'), 1.]):
                with patch.object(module, 'scroll_by', return_value=[dict(vector=vector)]):
                    with self.assertRaises(ValueError):
                        module._semantic_rep('fixture')
                    with self.assertRaises(ValueError):
                        module._easy_rep('fixture')

    def test_nonfinite_stored_tds_cannot_be_reported_as_zero_error_pass(self):
        for wg in range(1, 6):
            module = self.load(wg)
            pair = dict(from_point=1, to_point=2, tds=0.)
            module.TDS = dict(points_scrolled=2, groups=[dict(pairs=[pair])])
            module.QDRANT_PTS = dict(ts_sections_points=2)
            with (patch.object(module, 'coll_count', return_value=2),
                  patch.object(module, 'retrieve_vec', return_value=[1., 0.]),
                  redirect_stdout(io.StringIO())):
                module.guard('CQ-4-5', module.cq5)
                self.assertEqual(module.RESULTS[-1]['status'], 'PASS')
                for bad in (float('nan'), float('inf'), True, '0'):
                    pair['tds'] = bad
                    module.guard('CQ-4-5', module.cq5)
                    self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')

    def test_prerequisites_precede_driver_and_system_exit_is_recorded_and_closed(self):
        def add_arguments(parser, sections):
            parser.add_argument('--basis')
        source = SimpleNamespace(WG='fixture', NEO4J_URI='fixture', NEO4J_AUTH=('x', 'x'),
            scope_contract=SimpleNamespace(add_ratify_args=add_arguments,
                selected_sections=lambda *args: False))
        def abort():
            raise SystemExit('synthetic measurement failure')
        for wg in range(1, 6):
            module = self.load(wg)
            with (patch.object(module, 'load_module', return_value=source),
                  patch.object(module, 'load_inputs', side_effect=ValueError('missing prerequisite')),
                  patch.object(module.GraphDatabase, 'driver') as connect):
                with self.assertRaisesRegex(ValueError, 'missing prerequisite'):
                    module.run([])
                connect.assert_not_called()
            driver = MagicMock()
            with (patch.object(module, 'load_module', return_value=source),
                  patch.object(module, 'load_inputs'),
                  patch.object(module.GraphDatabase, 'driver', return_value=driver),
                  patch.object(module, 'ORDER', [('CQ-4-1', abort)]),
                  patch.object(module, 'finalize', return_value=False),
                  redirect_stdout(io.StringIO())):
                with self.assertRaises(SystemExit) as exit_result:
                    module.run([])
                self.assertEqual(exit_result.exception.code, 1)
                self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
                driver.close.assert_called_once()

    def test_duplicate_question_ids_cannot_complete_the_gate(self):
        for wg in range(1, 6):
            module = self.load(wg)
            with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
                module.P4 = Path(directory)
                module.RESULTS = [dict(id=cid, status='PASS', detail='fixture') for cid, _ in module.ORDER]
                self.assertTrue(module.finalize())
                module.RESULTS[-1]['id'] = module.RESULTS[0]['id']
                self.assertFalse(module.finalize())

    def test_five_workgroups_reproduce_current_scope_samples_and_exclude_only_empty_threads(self):
        from common import credentials
        vectors = {
            'a': [1., 0.], 'b': [0., 1.], 'c': [1., 0.],
            'd': [.6, .8], 'e': [-1., 0.], 'f': [.8, .6],
        }
        groups = dict(tdoc={'fresh-tdoc': ['a', 'b', 'c']},
                      resolution={'fresh-resolution': ['a', 'd', 'b']},
                      section={'fresh-section': ['a', 'e', 'b']},
                      easy={'fresh-spec': ['thread-a', 'thread-f', 'thread-d', 'empty-thread']})
        frozen = scope_contract.sci_measurement_samples(groups, {'empty-thread'})
        self.assertEqual(frozen['samples'][-1]['n'], 3)
        self.assertIn('empty-thread', frozen['samples'][-1]['source_members'])
        self.assertNotIn('empty-thread', frozen['samples'][-1]['members'])
        for wg in range(1, 6):
            module = self.load(wg)
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as td:
                directory = Path(td)
                with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
                    sci_module = scope_contract.load_measurement(PROJECT /
                        f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/03_sci_semantic_cohesion.py')
                sci_module.VEC_DIM = 2
                entities = []
                for sample in frozen['samples']:
                    values = [vectors[m.replace('thread-', '')] for m in sample['members']]
                    matrix = sci_module.np.asarray(values, dtype=float)
                    mu, var = sci_module.entity_mu_var(matrix)
                    entities.append(dict(channel=sample['channel'], entity_URI=sample['entity_URI'],
                                         n=len(values), mu=mu, var=var))
                std_mu = float(sci_module.np.std([e['mu'] for e in entities]))
                std_var = float(sci_module.np.std([e['var'] for e in entities]))
                alpha = std_mu / std_var
                for entity in entities: entity['sci'] = entity['mu'] - alpha * entity['var']
                sci = dict(entities=entities, alpha=dict(value=alpha, std_mu=std_mu,
                    std_sigma2=std_var, entities_used=4), identity_crosscheck=dict(all_pass=True))
                contract_path = directory / 'scope-contract.json'
                sections = dict(scope={}, transition={}, audit={}, qdrant={}, sci=deepcopy(frozen))
                def save_contract():
                    contract_path.write_text(json.dumps(dict(wg=f'RAN{wg}',
                        ratifications=[dict(seq=1, sections=sections)])))
                save_contract()
                for name in ('s3_release_supersession_si_stats.json', 's3_theta_manifest.json', 's3_tds_stats.json'):
                    (directory / name).write_text('{}')
                sci_path = directory / 's3_sci_stats.json'
                sci_path.write_text(json.dumps(sci))
                (directory / 'cq_test_dataset.json').write_text(json.dumps(dict(
                    questions=[dict(id=cid) for cid, _ in module.ORDER])))
                module.m01 = SimpleNamespace(WG=f'RAN{wg}', scope_contract=scope_contract)
                module.drv = MagicMock()
                def scroll(_collection, key, identity):
                    if identity == 'empty-thread':
                        raise AssertionError('empty-body exemption must not request a vector')
                    return [dict(id=identity, vector=vectors[identity.replace('thread-', '')])]
                with (patch.object(scope_contract, 'contract_path', return_value=contract_path),
                      patch.object(module, 'P4', directory),
                      patch.object(module, 'load_module', side_effect=[sci_module, SimpleNamespace()]),
                      patch.object(sci_module, 'fetch_channel_groups', return_value=(groups, {})),
                      patch.object(module, 'scroll_by', side_effect=scroll), redirect_stdout(io.StringIO())):
                    module.load_inputs()
                    module.guard('CQ-4-6', module.cq6)
                    self.assertEqual(module.RESULTS[-1]['status'], 'PASS')
                    self.assertEqual(len(module.RESULTS[-1]['actual']['sample_checks']), 4)
                    for bad in ([], frozen['samples'][:-1]):
                        sections['sci']['samples'] = bad
                        save_contract()
                        with self.assertRaises(ValueError): scope_contract.sci_sample_contract(f'RAN{wg}', entities)
                    sections['sci'] = deepcopy(frozen)
                    save_contract()
                    # A real missing member remains a failure; it is not treated as the known empty thread.
                    changed = deepcopy(groups)
                    changed['easy']['fresh-spec'].remove('thread-d')
                    with patch.object(sci_module, 'fetch_channel_groups', return_value=(changed, {})):
                        module.guard('CQ-4-6', module.cq6)
                    self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
                    missing = deepcopy(entities[1:])
                    with self.assertRaises(ValueError): scope_contract.sci_sample_contract(f'RAN{wg}', missing)
                    invalid = deepcopy(entities)
                    invalid[0]['sci'] = float('nan')
                    with self.assertRaises(ValueError): scope_contract.sci_sample_contract(f'RAN{wg}', invalid)

    def test_sci_sample_selection_is_stable_and_rejects_an_empty_channel(self):
        groups = {ch: {'z': ['b', 'a'], 'a': ['d', 'c']} for ch in scope_contract.SCI_CHANNELS}
        first = scope_contract.sci_measurement_samples(groups, set())
        reordered = {ch: dict(reversed(list(rows.items()))) for ch, rows in groups.items()}
        self.assertEqual(scope_contract.sci_measurement_samples(reordered, set()), first)
        self.assertEqual([sample['entity_URI'] for sample in first['samples']], ['a'] * 4)
        for empty in ({}, {'only-one-member': ['a']}):
            groups['section'] = empty
            with self.assertRaises(ValueError): scope_contract.sci_measurement_samples(groups, set())


if __name__ == '__main__':
    unittest.main()
