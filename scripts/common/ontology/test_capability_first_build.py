#!/usr/bin/env python3
"""Exercise capability first-build reconciliation using synthetic source receipts.

The complete production reconcile function runs with an in-memory Qdrant client
and a local embedding stub. Only disposable fixture files are written; source,
ledger, artifact and receipts live beneath one automatically removed directory.
Run: python3 -B -m unittest discover -s scripts/common/ontology -p test_capability_first_build.py
"""
from __future__ import annotations

import argparse
import ast
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common/phase-7'),
    str(ROOT / 'scripts/tsg/RAN/formal/common'), str(ROOT / 'scripts/common')]
import reconcile_capability_source_rows as repair
from common.embedding_registry import Encoder


class QdrantMemory:
    """Keep collection existence, full point images and mutation history in memory."""

    def __init__(self, *, exists=False, rows=None):
        self.exists = exists
        self.rows = deepcopy(rows or {})
        self.mutations = []
        self.after_upsert = None

    def collection_exists(self, collection):
        assert collection == repair.COLLECTION
        return self.exists

    def count(self, collection, **kwargs):
        assert self.collection_exists(collection)
        return SimpleNamespace(count=len(self.rows))

    def scroll(self, collection, **kwargs):
        assert self.collection_exists(collection)
        return [SimpleNamespace(**deepcopy(row)) for row in self.rows.values()], None

    def create_collection(self, collection, *, vectors_config):
        assert collection == repair.COLLECTION and not self.exists
        self.exists = True
        self.mutations.append(('create', vectors_config.model_dump()))

    def upsert(self, collection, *, points, **kwargs):
        assert self.collection_exists(collection)
        self.mutations.append(('upsert', [point.id for point in points]))
        for point in points:
            self.rows[str(point.id)] = {'id': point.id,
                'payload': deepcopy(point.payload), 'vector': deepcopy(point.vector)}
        hook, self.after_upsert = self.after_upsert, None
        if hook is not None:
            hook(self)

    def delete(self, collection, *, points_selector, **kwargs):
        assert self.collection_exists(collection)
        self.mutations.append(('delete', list(points_selector.points)))
        for point_id in points_selector.points:
            self.rows.pop(str(point_id), None)


class CapabilityFirstBuild(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix='capability-first-build-', dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.source = self.base / 'synthetic-source.docx'
        self.source.write_bytes(b'synthetic source bytes, never parsed as a real document')
        self.ledger_path = self.base / 'capability_source_rows.json'
        self.artifact = self.base / 'capability_rows.json'
        self.chunks = [self.chunk('alpha-r17', 1), self.chunk('beta, beta-r17', 2)]
        self.ledger = {'schema': 1, 'wg': 'RAN2', 'spec': '38.306',
            'source': {'path': str(self.source.relative_to(ROOT)),
                'sha256': repair.sha(self.source), 'version': '19.0.0', 'release': 'Rel-19'},
            'records': [], 'boundedRetirePointIds': [],
            # This fixture has no adjudicated legacy collection to migrate.
            'initialPayloadPopulationSHA256': None}
        self.ledger_path.write_text(json.dumps(self.ledger))
        for chunk in self.chunks:
            self.assertEqual(tuple(chunk['capability']['members']), repair.source_members(chunk))
        self.client = QdrantMemory()
        self.encoder = Encoder('synthetic', 'local', 'synthetic/no-model', 1024, 8192, 'fixture')
        self.embed = Mock(side_effect=lambda enc, texts, **kwargs:
            [[1.0] + [0.0] * (enc.dim - 1) for text in texts])
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for owner, name, value in (
            (repair.native, 'ledger_path', lambda root: self.ledger_path),
            (repair.native, 'native_chunks', lambda root: deepcopy(self.chunks)),
            (repair, 'QdrantClient', Mock(side_effect=lambda **kwargs: self.client)),
            (repair, 'ARTIFACT', self.artifact),
            (repair, 'require_local', Mock(return_value=self.encoder)),
            (repair, 'load_local_tokenizer', Mock(return_value=lambda text, **kwargs:
                {'input_ids': list(range(len(text.split()) + 2))})),
            (repair, 'embed_local', self.embed),
            (repair, 'model_files', Mock(return_value=[])),
        ):
            self.stack.enter_context(patch.object(owner, name, value))
        self.assertEqual(ROOT, repair.ROOT)

    def chunk(self, label, row):
        native = repair.native
        header = ['Definitions for parameters', 'Per', 'M', 'Description']
        cells = [label, 'UE', '', 'A synthetic complete definition.']
        body = native.row_line(cells)
        text = 'Columns: ' + native.row_line(header) + '\n' + body
        members = native.literal_members(label)
        parent = '38.306-4.2'
        return {'chunkId': f'38.306-cap-4.2-row{row}-1', 'sectionId': f'38.306-cap-4.2-row{row}',
            'specNumber': '38.306', 'specReleases': ['Rel-19'], 'isLatest': True,
            'sectionNumber': '4.2', 'sectionTitle': 'Synthetic capabilities', 'level': 2,
            'parentSectionId': parent, 'chunkIndex': 1, 'totalChunks': 1,
            'text': text, 'tokenCount': len(text.split()),
            'capability': {'feature': label, 'members': members, 'spec': '38.306',
                'memberRelation': 'literal_member_of_joint_source_definition' if len(members) > 1 else 'literal_source_label',
                'source': {'sourcePath': str(self.source.relative_to(ROOT)),
                    'sourceSHA256': repair.sha(self.source), 'sourceVersion': '19.0.0',
                    'sourceRelease': 'Rel-19', 'editionPolicy': 'synthetic selected edition',
                    'table': 0, 'acceptedRow': row, 'headerRow': 0,
                    'locator': f'synthetic table 0 row {row}', 'sourceSectionId': parent,
                    'headerCells': header, 'rowCells': cells,
                    'rowTextSHA256': native.sha_bytes(body.encode()),
                    'searchTextSHA256': native.sha_bytes(text.encode()),
                    'tableXMLSHA256': native.sha_bytes(b'synthetic table')}}}

    def run_reconcile(self, name='run'):
        return repair.reconcile(self.base / name, apply=True)

    def receipt(self, name='run'):
        return json.loads((self.base / name / 'receipt.json').read_text())

    def point_images(self):
        return {str(repair.native.point_id(chunk['chunkId'])):
            {'id': repair.native.point_id(chunk['chunkId']), 'payload': deepcopy(chunk),
             'vector': [1.0] + [0.0] * (self.encoder.dim - 1)} for chunk in self.chunks}

    def assert_native_population(self):
        self.assertEqual(self.point_images(), self.client.rows)
        for point in self.client.rows.values():
            self.assertEqual(tuple(point['payload']['capability']['members']),
                repair.source_members(point['payload']))

    def test_absent_collection_builds_native_rows_and_resume_does_not_embed(self):
        report = self.run_reconcile()
        self.assertEqual('complete', report['status'])
        self.assertTrue(report['freshPopulation'])
        self.assertFalse(report['collectionExisted'])
        self.assertEqual([chunk['text'] for chunk in self.chunks], self.embed.call_args.args[1])
        self.assert_native_population()
        artifact_bytes = self.artifact.read_bytes()
        self.assertEqual(self.chunks, json.loads(artifact_bytes)['chunks'])
        self.assertEqual(self.ledger['source'], json.loads(artifact_bytes)['source'])
        self.assertEqual(repair.sha(self.ledger_path), json.loads(artifact_bytes)['ledgerSHA256'])
        self.assertEqual(['create', 'upsert'], [kind for kind, _ in self.client.mutations])
        creates = [value for kind, value in self.client.mutations if kind == 'create']
        self.assertEqual(1024, creates[0]['size'])
        self.embed.reset_mock()
        self.client.mutations.clear()
        resumed = self.run_reconcile('resume')
        self.assertEqual('complete', resumed['status'])
        self.assertFalse(resumed['freshPopulation'])
        self.assertEqual(0, resumed['changedOrNewPoints'])
        self.embed.assert_not_called()
        self.assertEqual([], self.client.mutations)
        self.assertEqual(artifact_bytes, self.artifact.read_bytes())
        self.assert_native_population()

    def test_existing_empty_collection_is_populated_without_recreating_it(self):
        self.client.exists = True
        report = self.run_reconcile()
        self.assertTrue(report['freshPopulation'])
        self.assertTrue(report['collectionExisted'])
        self.assertEqual(['upsert'], [kind for kind, _ in self.client.mutations])
        self.assert_native_population()

    def test_embedding_failure_precedes_all_collection_and_artifact_mutations(self):
        self.artifact.write_bytes(b'preexisting artifact')
        self.embed.side_effect = RuntimeError('synthetic encoder failure')
        with self.assertRaisesRegex(RuntimeError, 'synthetic encoder failure'):
            self.run_reconcile()
        self.assertFalse(self.client.exists)
        self.assertEqual({}, self.client.rows)
        self.assertEqual([], self.client.mutations)
        self.assertEqual(b'preexisting artifact', self.artifact.read_bytes())

    def test_commit_failure_removes_only_new_owned_points(self):
        self.artifact.write_bytes(b'preexisting artifact')

        def timeout_after_commit(client):
            raise RuntimeError('synthetic committed timeout')

        self.client.after_upsert = timeout_after_commit
        with self.assertRaisesRegex(RuntimeError, 'synthetic committed timeout'):
            self.run_reconcile()
        self.assertEqual({}, self.client.rows)
        self.assertTrue(self.client.exists)  # Rollback removes owned points, not a shared collection.
        self.assertEqual(b'preexisting artifact', self.artifact.read_bytes())
        self.assertEqual('rolled_back_exact_owned_preimages', self.receipt()['status'])
        self.assertTrue(self.receipt()['createdEmptyCollectionRetained'])
        deleted = next(value for kind, value in self.client.mutations if kind == 'delete')
        self.assertEqual(set(map(int, self.point_images())), set(deleted))

    def test_post_write_source_fence_restores_exact_artifact_and_points(self):
        self.artifact.write_bytes(b'canonical artifact preimage\n')
        self.client.exists = True
        self.client.after_upsert = lambda client: self.source.write_bytes(b'changed synthetic source')
        with self.assertRaisesRegex(ValueError, 'source/code fence changed:'):
            self.run_reconcile()
        self.assertEqual({}, self.client.rows)
        self.assertEqual(b'canonical artifact preimage\n', self.artifact.read_bytes())
        self.assertEqual('rolled_back_exact_owned_preimages', self.receipt()['status'])
        self.assertFalse(self.receipt()['createdEmptyCollectionRetained'])
        self.assertEqual(['upsert', 'delete'], [kind for kind, _ in self.client.mutations])

    def test_source_fence_after_embedding_prevents_collection_creation(self):
        def source_drift(enc, texts, **kwargs):
            self.source.write_bytes(b'changed before any collection write')
            return [[1.0] + [0.0] * (enc.dim - 1) for text in texts]

        self.embed.side_effect = source_drift
        with self.assertRaisesRegex(ValueError, 'source/code fence changed:'):
            self.run_reconcile()
        self.assertFalse(self.client.exists)
        self.assertEqual([], self.client.mutations)
        self.assertFalse(self.artifact.exists())

    def test_foreign_population_is_rejected_and_preserved(self):
        self.client.exists = True
        self.client.rows = {'7': {'id': 7, 'payload': {'chunkId': 'foreign', 'text': 'foreign'},
            'vector': [1.0] + [0.0] * (self.encoder.dim - 1)}}
        before = deepcopy(self.client.rows)
        with self.assertRaisesRegex(ValueError, 'collection differs from initial or reconstructed'):
            self.run_reconcile()
        self.assertEqual(before, self.client.rows)
        self.assertEqual([], self.client.mutations)
        self.embed.assert_not_called()
        self.assertFalse(self.artifact.exists())

    def test_foreign_payload_in_native_population_is_rejected_and_preserved(self):
        self.client.exists = True
        self.client.rows = self.point_images()
        next(iter(self.client.rows.values()))['payload']['text'] = 'foreign source body'
        before = deepcopy(self.client.rows)
        with self.assertRaisesRegex(ValueError, 'foreign payload drift'):
            self.run_reconcile()
        self.assertEqual(before, self.client.rows)
        self.assertEqual([], self.client.mutations)
        self.embed.assert_not_called()
        self.assertFalse(self.artifact.exists())

    def test_foreign_postimage_blocks_rollback_without_overwriting_it(self):
        self.artifact.write_bytes(b'preexisting artifact')

        def foreign_after_commit(client):
            next(iter(client.rows.values()))['payload']['text'] = 'concurrent foreign body'
            raise RuntimeError('synthetic concurrent commit failure')

        self.client.after_upsert = foreign_after_commit
        with self.assertRaisesRegex(RuntimeError, 'synthetic concurrent commit failure'):
            self.run_reconcile()
        self.assertIn('concurrent foreign body', [row['payload']['text'] for row in self.client.rows.values()])
        self.assertEqual(['create', 'upsert'], [kind for kind, _ in self.client.mutations])
        self.assertEqual(b'preexisting artifact', self.artifact.read_bytes())
        receipt = self.receipt()
        self.assertEqual('failed_preserved_preimages', receipt['status'])
        self.assertIn('foreign touched payload/vector', receipt['rollbackError'])

    def test_invalid_member_receipt_is_rejected_before_embedding_or_mutation(self):
        self.chunks[0]['capability']['source']['sourceSectionId'] = 'unrelated-source-parent'
        with self.assertRaisesRegex(ValueError, 'member receipt does not bind'):
            self.run_reconcile()
        self.assertEqual([], self.client.mutations)
        self.embed.assert_not_called()
        self.assertFalse(self.artifact.exists())


class CapabilityPreparationCaller(unittest.TestCase):
    """Run the actual CLI main while replacing only its execution boundaries."""

    def setUp(self):
        directory = TemporaryDirectory(prefix='capability-first-build-', dir=ROOT)
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.ledger = self.base / 'existing-ledger.json'
        self.ledger.write_bytes(b'{"existing": true}\n')
        self.events = []
        self.prepare = Mock(side_effect=lambda *args:
            self.events.append('prepare') or self.ledger)
        self.native_chunks = Mock(side_effect=lambda *args:
            self.events.append('native_chunks') or [
                {'chunkId': 'synthetic-cap-row-1', 'tokenCount': 1, 'text': 'synthetic row'}])
        self.reconcile = Mock(side_effect=lambda *args, **kwargs:
            self.events.append('reconcile') or {'status': 'complete', 'pointsAfter': 1})
        self.ledger_path = Mock(return_value=self.ledger)
        self.modules = {
            'capability_source_rows': SimpleNamespace(ledger_path=self.ledger_path),
            'capability_source_bootstrap': SimpleNamespace(prepare=self.prepare),
            'reconcile_capability_source_rows': SimpleNamespace(reconcile=self.reconcile),
        }
        path = ROOT / 'scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py'
        tree = ast.parse(path.read_text(), filename=str(path))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
        namespace = {'__file__': str(path), 'PROJECT_ROOT': ROOT, 'Path': Path,
            'argparse': argparse, 'json': json, 'datetime': datetime, 'timezone': timezone,
            'native_chunks': self.native_chunks}
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(path), 'exec'), namespace)
        self.main = namespace['main']

    def call_main(self):
        argv = ['p1_1c_extract_capability_rows.py', '--wg', 'RAN2', '--spec', '38.306',
            '--apply', '--output', str(self.base / 'output')]
        with patch.dict(sys.modules, self.modules), patch.object(sys, 'argv', argv), \
             redirect_stdout(io.StringIO()):
            return self.main()

    def test_existing_ledger_is_prepared_before_native_on_every_apply(self):
        ledger_before = self.ledger.read_bytes()
        self.call_main()
        self.call_main()
        self.assertEqual(['prepare', 'native_chunks', 'reconcile'] * 2, self.events)
        self.assertEqual(2, self.prepare.call_count)
        self.prepare.assert_called_with(ROOT, 'RAN2', '38.306')
        self.native_chunks.assert_called_with(ROOT, 'RAN2', '38.306')
        self.reconcile.assert_called_with(self.base / 'output', apply=True)
        self.assertEqual(ledger_before, self.ledger.read_bytes())

    def test_existing_ledger_prepare_failure_stops_native_and_database_boundary(self):
        ledger_before = self.ledger.read_bytes()
        self.prepare.side_effect = ValueError('synthetic selected source drift')
        with self.assertRaisesRegex(ValueError, 'synthetic selected source drift'):
            self.call_main()
        self.prepare.assert_called_once_with(ROOT, 'RAN2', '38.306')
        self.native_chunks.assert_not_called()
        self.reconcile.assert_not_called()
        self.assertEqual(ledger_before, self.ledger.read_bytes())
        self.assertFalse((self.base / 'output').exists())


if __name__ == '__main__':
    unittest.main()
