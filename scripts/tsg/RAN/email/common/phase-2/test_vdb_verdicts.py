#!/usr/bin/env python3
"""Synthetic E-2 coverage and point-count counterexamples across all five WGs.

Spec: E-2 CQ1 independent source coverage, CQ4 point count, CQ6 vector space.
Ontology: EmailMessage and email chunk payload. No source, model or DB mutation.
Cycle: actual WG entry modules → shared verdicts; service failure lifecycle.
"""
from __future__ import annotations
import importlib.util
from contextlib import redirect_stdout
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import credentials
from common import embedding_registry


class VerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with (patch('dotenv.load_dotenv'),
              patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')),
              patch.object(embedding_registry, 'encoder_for', return_value=type('Encoder', (), {'dim': 8})())):
            for wg in range(1, 6):
                path = ROOT / f'scripts/tsg/RAN/email/RAN{wg}/phase-2/validation/01_validate_email_vdb_cq.py'
                spec = importlib.util.spec_from_file_location(f'e2_verdict_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def verdicts(self, module, *, total=1, empty=0, kg=1, points=1, scanned=1, metrics=1, distance='Cosine'):
        ids = {'m'} if kg else set()
        qd = {'msg_ids': ids if points else set(), 'sender_keys': set(), 'thread_specs': {},
              'msg_total_chunks': {'m': 1} if points else {}, 'max_token': 1, 'scrolled': scanned}
        return module.build_verdicts((kg, ids, set(), {}), qd, empty, total, metrics,
                                     points, 8, distance, set())

    def test_independent_source_must_exist_and_match_kg(self):
        for module in self.modules:
            self.assertTrue(self.verdicts(module)['CQ1']['pass'])
            self.assertFalse(self.verdicts(module, total=0, kg=0, points=0, scanned=0, metrics=0)['CQ1']['pass'])
            self.assertFalse(self.verdicts(module, total=2)['CQ1']['pass'])
            # A real source made entirely of empty bodies legitimately produces zero chunks.
            self.assertTrue(self.verdicts(module, total=1, empty=1, points=0, scanned=0, metrics=0)['CQ1']['pass'])

    def test_scroll_count_and_metrics_type_cannot_hide_incomplete_measurement(self):
        for module in self.modules:
            self.assertTrue(self.verdicts(module)['CQ4']['pass'])
            self.assertFalse(self.verdicts(module, scanned=0)['CQ4']['pass'])
            for metrics in (True, '1', None, -1):
                self.assertFalse(self.verdicts(module, metrics=metrics)['CQ4']['pass'])

    def test_source_body_summary_is_shared_and_rejects_corrupt_input(self):
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / 'threads.jsonl'
            records = [dict(thread_key='empty', messages=[dict(body_original='', body_original_len=0)]),
                       dict(thread_key='body', messages=[dict(body_original='text', body_original_len=4)]),
                       dict(thread_key='mixed', messages=[dict(body_original='', body_original_len=0),
                                                         dict(body_original=' ', body_original_len=1)])]
            for module in self.modules:
                with self.subTest(wg=module.COLLECTION), patch.object(module, 'JSONL', source):
                    original = ''.join(json.dumps(row) + '\n' for row in records)
                    source.write_text(original)
                    self.assertEqual(module.restream_empty_and_total(), (4, 2, {'empty'}))
                    mutations = [[], records + [records[0]],
                        [dict(records[0], thread_key=None)], [dict(records[0], messages=[])],
                        [dict(records[0], messages=[dict(body_original='lost', body_original_len=0)])],
                        [dict(records[0], messages=[dict(body_original='', body_original_len=True)])]]
                    for invalid in mutations:
                        source.write_text(''.join(json.dumps(row) + '\n' for row in invalid))
                        with self.assertRaises(ValueError): module.restream_empty_and_total()
                    source.write_text(original + '{truncated')
                    with self.assertRaises(ValueError): module.restream_empty_and_total()
                    source.write_text(original)
                    self.assertEqual(module.restream_empty_and_total(), (4, 2, {'empty'}))

    def test_distance_requires_the_declared_value(self):
        for module in self.modules:
            self.assertTrue(self.verdicts(module, distance='cosine')['CQ6']['pass'])
            self.assertFalse(self.verdicts(module, distance='NotCosine')['CQ6']['pass'])

    def test_kg_query_failure_closes_driver(self):
        for module in self.modules:
            driver = MagicMock()
            driver.session.return_value.__enter__.return_value.run.side_effect = RuntimeError('synthetic KG failure')
            with (patch.object(module.GraphDatabase, 'driver', return_value=driver),
                  patch.object(module.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')),
                  patch.object(module, 'load_dotenv')):
                with self.assertRaisesRegex(RuntimeError, 'synthetic KG failure'):
                    module.fetch_neo4j()
            driver.close.assert_called_once()
            if hasattr(module, 'READ_ACCESS'):
                driver.session.assert_called_once_with(default_access_mode=module.READ_ACCESS)

    def test_every_wg_main_metadata_payload_and_output_lifecycle(self):
        for module in self.modules:
            with self.subTest(module=module.__name__):
                self.check_main_lifecycle(module)

    def check_main_lifecycle(self, module):
        dataset = json.loads((ROOT / 'ontology/config/tsg/RAN/email/common/e2_cq_questions.json').read_text())
        payload = dict(messageId='m', senderKey='sender', threadKey='thread',
                       tokenCount=1, totalChunks=1, specAnchors=['38.211'])
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, questions, load_log, output = [root / f for f in ('threads.jsonl', 'dataset.json', 'load.log', 'result.json')]
            source.write_text(json.dumps({'thread_key': 'thread', 'messages': [
                {'body_original': 'text', 'body_original_len': 4}]}) + '\n')
            questions.write_text(json.dumps(dataset))
            load_log.write_text('##METRICS##\n{"chunks":1}\n')
            client = MagicMock()
            client.count.return_value.count = 1
            client.get_collection.return_value.config.params.vectors = SimpleNamespace(
                size=8, distance=SimpleNamespace(value='Cosine'))
            client.scroll.return_value = ([SimpleNamespace(id=1, payload=payload)], None)
            driver = MagicMock()
            session = driver.session.return_value.__enter__.return_value

            class Rows(list):
                def single(self):
                    return self[0]

            def query(cypher):
                if "count(m)" in cypher:
                    return Rows([{"n": 1}])
                if "m.id AS id" in cypher:
                    return Rows([{"id": "m"}])
                if "delegateId AS d" in cypher:
                    return Rows([{"d": "sender"}])
                if "collect(sp.specNumber) AS specs" in cypher:
                    return Rows([{"tk": "thread", "specs": ["38.211"]}])
                raise AssertionError("Unexpected synthetic query: " + cypher)

            session.run.side_effect = query

            def invoke():
                client.reset_mock()
                driver.reset_mock()
                with patch.object(module, 'PROJECT_ROOT', root), patch.object(module, 'JSONL', source), \
                     patch.object(module, 'CQ_DATASET_PATH', questions), patch.object(module, 'LOAD_LOG', load_log), \
                     patch.object(module, 'OUTPUT_PATH', output), patch.object(module, 'QdrantClient', return_value=client) as factory, \
                     patch.object(module.GraphDatabase, 'driver', return_value=driver) as graph_factory, \
                     patch.object(module.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                     patch.object(module, 'load_dotenv'), redirect_stdout(io.StringIO()):
                    try:
                        return module.main(), factory.call_count
                    finally:
                        self.assertEqual(client.close.call_count, factory.call_count)
                        self.assertEqual(driver.close.call_count, graph_factory.call_count)
                        if graph_factory.call_count:
                            if hasattr(module, 'READ_ACCESS'):
                                driver.session.assert_called_once_with(default_access_mode=module.READ_ACCESS)
                            else:
                                driver.session.assert_called_once_with()

            self.assertEqual(invoke()[0], 0)
            normal = output.read_bytes()
            self.assertEqual(invoke()[0], 0)
            self.assertEqual(output.read_bytes(), normal)
            result = json.loads(normal)
            self.assertEqual(result['metadata']['blocking_total'], 7)
            self.assertEqual([r['status'] for r in result['results']], ['PASS'] * 7 + ['RECORD'])
            for key, value in [('senderKey', None), ('tokenCount', True), ('tokenCount', float('nan')),
                               ('tokenCount', -1), ('totalChunks', 0), ('specAnchors', '38.211')]:
                bad = {**payload, key: value}
                client.scroll.return_value = ([SimpleNamespace(id=1, payload=bad)], None)
                with self.subTest(payload=(key, value)), self.assertRaises(ValueError):
                    invoke()
                self.assertEqual(output.read_bytes(), normal)
            client.scroll.return_value = ([SimpleNamespace(id=1, payload={**payload, 'tokenCount': module.HARD_MAX + 1})], None)
            self.assertEqual(invoke()[0], 1)
            self.assertEqual(json.loads(output.read_bytes())['metadata']['blocking_fail'], 1)
            client.scroll.return_value = ([SimpleNamespace(id=1, payload=payload)], None)
            self.assertEqual(invoke()[0], 0)
            self.assertEqual(output.read_bytes(), normal)
            bad_datasets = [dict(questions=dataset['questions'] + [dataset['questions'][0]]), {},
                            dict(questions=dataset['questions'][:-1]), dict(questions=[None])]
            for field, value in [('id', 'unknown'), ('question', ''), ('blocking', True)]:
                changed = copy.deepcopy(dataset)
                changed['questions'][-1][field] = value
                bad_datasets.append(changed)
            for changed in bad_datasets:
                questions.write_text(json.dumps(changed))
                self.assertEqual(invoke(), (1, 0))
                self.assertEqual(output.read_bytes(), normal)
            questions.write_text(json.dumps(dataset))
            for stage in ('session', 'query'):
                for error_type in (OSError, KeyboardInterrupt):
                    target = driver.session if stage == 'session' else session.run
                    target.side_effect = error_type('synthetic KG ' + stage)
                    with self.subTest(stage=stage, error_type=error_type), self.assertRaises(error_type):
                        invoke()
                    self.assertEqual(output.read_bytes(), normal)
                    target.side_effect = None if stage == 'session' else query
                    self.assertEqual(invoke()[0], 0)
            for stage in ('count', 'get_collection', 'scroll'):
                for error_type in (OSError, KeyboardInterrupt):
                    getattr(client, stage).side_effect = error_type('synthetic ' + stage)
                    with self.subTest(stage=stage, error_type=error_type), self.assertRaisesRegex(error_type, stage):
                        invoke()
                    self.assertEqual(output.read_bytes(), normal)
                    getattr(client, stage).side_effect = None
                    self.assertEqual(invoke()[0], 0)
            for stage in ('fsync', 'replace'):
                for error_type in (OSError, KeyboardInterrupt):
                    with self.subTest(stage=stage, error_type=error_type), \
                         patch('common.atomic_io.os.' + stage, side_effect=error_type('publish')), \
                         self.assertRaisesRegex(error_type, 'publish'):
                        invoke()
                    self.assertEqual(output.read_bytes(), normal)
                    self.assertFalse(list(root.glob('.*.tmp')))
                    self.assertEqual(invoke()[0], 0)

    def test_every_wg_per_message_chunk_counts_are_measured(self):
        for module in self.modules:
            with self.subTest(module=module.__name__):
                self.check_point_counts(module)

    def check_point_counts(self, module):
        payload = dict(messageId='m', senderKey='sender', threadKey='thread',
                       tokenCount=1, specAnchors=[])
        client = MagicMock()
        for counts in ((1, 1), (1, 2), (2, 2)):
            client.scroll.return_value = ([SimpleNamespace(id=i, payload={**payload, 'totalChunks': count})
                                           for i, count in enumerate(counts)], None)
            if counts == (2, 2):
                self.assertEqual(module.scroll_qdrant(client)['msg_total_chunks'], {'m': 2})
            else:
                with self.assertRaises(ValueError):
                    module.scroll_qdrant(client)


if __name__ == '__main__':
    unittest.main()
