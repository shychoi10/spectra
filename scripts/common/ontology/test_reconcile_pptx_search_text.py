#!/usr/bin/env python3
"""test_reconcile_pptx_search_text.py — repair ownership and rollback guards.

Spec: selective native Tdoc source repair, full-preimage exact readback.
Ontology: stable IDs, unknown payload values and foreign writes are preserved.
Cycle: injected write/read failures → owned rollback or foreign-state rejection.
배경: a partial network write must be distinguishable from another writer.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_reconcile_pptx_search_text.py
LLM 호출: 없음. An in-memory client and temporary artifact fixtures only.
"""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import reconcile_pptx_search_text as repair


class Client:
    def __init__(self, row):
        self.row = deepcopy(row)
        self.writes = 0

    def retrieve(self, *args, **kwargs):
        return [SimpleNamespace(**self.row)]

    def upsert(self, collection, points, **kwargs):
        self.row = points[0].model_dump(include={'id', 'payload', 'vector'})
        self.writes += 1


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.old = {'id': 10, 'payload': {'content': 'original', 'unknown': [None, 3]}, 'vector': [0.0, 1.0]}
        self.new = {**deepcopy(self.old), 'payload': {**self.old['payload'], 'content': 'restored'}, 'vector': [1.0, 0.0]}

    def test_owned_point_and_artifact_roll_back_exactly(self):
        client = Client(self.new)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'chunks.json'
            path.write_bytes(b'after')
            repair.rollback_owned(client, 'test', {'10': self.old}, {'10': self.new}, ['10'], [(path, b'before', b'after')])
            self.assertEqual(client.row, self.old)
            self.assertEqual(path.read_bytes(), b'before')
            self.assertEqual(client.writes, 1)

    def test_submitted_but_unwritten_point_is_left_alone(self):
        client = Client(self.old)
        repair.rollback_owned(client, 'test', {'10': self.old}, {'10': self.new}, ['10'], [])
        self.assertEqual(client.writes, 0)

    def test_foreign_payload_or_vector_is_not_overwritten(self):
        for field, value in [('payload', {'content': 'foreign'}), ('vector', [0.5, 0.5])]:
            with self.subTest(field=field):
                client = Client({**self.new, field: value})
                with self.assertRaisesRegex(ValueError, 'foreign point'):
                    repair.rollback_owned(client, 'test', {'10': self.old}, {'10': self.new}, ['10'], [])
                self.assertEqual(client.writes, 0)

    def test_foreign_artifact_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'chunks.json'
            path.write_bytes(b'foreign')
            with self.assertRaisesRegex(ValueError, 'foreign artifact'):
                repair.rollback_owned(Client(self.old), 'test', {'10': self.old}, {'10': self.new}, [], [(path, b'before', b'after')])
            self.assertEqual(path.read_bytes(), b'foreign')

    def test_readback_requires_exact_payload_population_and_float32(self):
        repair.assert_snapshot({'10': self.new}, {'10': self.new})
        for actual in [{}, {'10': {**self.new, 'vector': [1.0, 0.0000001]}},
                       {'10': {**self.new, 'payload': {**self.new['payload'], 'unknown': [None, '3']}}}]:
            with self.assertRaises(ValueError):
                repair.assert_snapshot(actual, {'10': self.new})


if __name__ == '__main__':
    unittest.main()
