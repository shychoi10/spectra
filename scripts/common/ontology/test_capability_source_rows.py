#!/usr/bin/env python3
"""test_capability_source_rows.py — source identity and consumer regression tests.

Spec: complete physical row / literal members / guarded reconciliation contracts.
Ontology: shared source definition preserves distinct member values and editions.
Cycle: actual source reconstruction → mutation guards → isolated consumers.
배경: native rows must survive prose grammar and overlap boundaries.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_capability_source_rows.py
LLM 호출: 없음. Actual source is read only; Qdrant tests use an in-memory client.
"""
from __future__ import annotations

from copy import deepcopy
from contextlib import redirect_stdout
import gzip
import io
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common/phase-7'),
    str(ROOT / 'scripts/capability/feature-planning'),
    str(ROOT / 'scripts/capability/answer/answer_pipeline'),
    str(ROOT / 'scripts/common/common'), str(ROOT / 'scripts/common')]
import capability_source_rows as native
import reconcile_capability_source_rows as repair
from capability_members import source_members, defines_member


class MemoryClient:
    def __init__(self, rows):
        self.rows, self.writes = deepcopy(rows), 0

    def count(self, *args, **kwargs):
        return SimpleNamespace(count=len(self.rows))

    def scroll(self, *args, **kwargs):
        return [SimpleNamespace(**r) for r in self.rows.values()], None

    def upsert(self, collection, points, **kwargs):
        self.writes += 1
        for p in points:
            self.rows[str(p.id)] = p.model_dump()

    def delete(self, collection, points_selector, **kwargs):
        self.writes += 1
        for key in points_selector.points:
            self.rows.pop(str(key), None)


class SourceRowContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = native.native_chunks(ROOT)
        proposal = ROOT / 'logs/common/RAN2/verification/ontology-system-review/cq-shortfall-followup/capability_native_row_repair_proposal.json.gz'
        cls.approved = json.load(gzip.open(proposal, 'rt'))['records']

    def test_all_native_rows_match_approved_source_replay(self):
        self.assertEqual(1996, len(self.rows))
        self.assertEqual(1996, len({native.point_id(r['chunkId']) for r in self.rows}))
        for row, proof in zip(self.rows, self.approved):
            self.assertEqual((proof['chunkId'], proof['newText'], proof['tokens']),
                (row['chunkId'], row['text'], row['tokenCount']))
            self.assertEqual(tuple(row['capability']['members']), source_members(row))
        self.assertEqual(49, sum(len(r['capability']['members']) > 1 for r in self.rows))

    def test_joint_row_preserves_distinct_respective_values(self):
        row = next(r for r in self.rows if 'pdsch-RE-MappingFR2-PerSymbol' in r['capability']['members'])
        self.assertTrue(defines_member(row, 'pdsch-RE-MappingFR2-PerSlot'))
        self.assertIn('respectively', row['text'])
        self.assertIn('n6', row['text'])
        self.assertIn('n16', row['text'])
        self.assertEqual('literal_member_of_joint_source_definition', row['capability']['memberRelation'])

    def test_mention_and_tampered_receipt_are_not_definitions(self):
        row = deepcopy(next(r for r in self.rows if len(r['capability']['members']) > 1))
        member = row['capability']['members'][0]
        row['text'] += '\nforeign context'
        self.assertFalse(defines_member(row, member))
        row = deepcopy(self.rows[0]); row['capability']['members'].append('unrelated-r19')
        self.assertFalse(defines_member(row, 'unrelated-r19'))
        self.assertFalse(defines_member({'text': self.rows[0]['text']}, self.rows[0]['capability']['feature']))

    def test_empty_columns_and_nested_separators_are_retained(self):
        self.assertEqual('band |  | value', native.row_line(['band', '', 'value']))
        self.assertEqual('inner ; next | UE', native.row_line(['inner ; next', 'UE']))

    def test_source_edition_is_not_inferred_from_member_suffix(self):
        row = deepcopy(next(r for r in self.rows if 'handoverLTE-5GC-r17' in r['capability']['members']))
        self.assertEqual('Rel-19', row['capability']['source']['sourceRelease'])
        self.assertTrue(defines_member(row, 'handoverLTE-5GC-r17'))
        row['specReleases'] = ['Rel-17']
        self.assertFalse(defines_member(row, 'handoverLTE-5GC-r17'))
        row['specReleases'] = ['Rel-19']
        row['capability']['source']['sourceVersion'] = '18.0.0'
        self.assertFalse(defines_member(row, 'handoverLTE-5GC-r17'))

    def test_unknown_payload_and_capability_fields_survive(self):
        old = {'foreign': {'k': [1, True]}, 'capability': {'foreignMetadata': 3}}
        new = repair.desired_payload(self.rows[0], old)
        self.assertEqual(old['foreign'], new['foreign'])
        self.assertEqual(3, new['capability']['foreignMetadata'])
        self.assertEqual({'foreign': {'k': [1, True]}, 'capability': {'foreignMetadata': 3}}, old)

    def test_definition_site_member_query_and_downstream_gate(self):
        definition = importlib.import_module('definition_sites')
        gate = importlib.import_module('check_feature_span_provenance')
        row = next(r for r in self.rows if 'maxBW-Preference-r17' in r['capability']['members'])
        kind = {'resolution': {'by': 'exact_field', 'field': 'capability.feature', 'member_field': 'capability.members'},
            'definition_site': {'collection': 'ran2_ts_capabilities', 'spec': '38.306'}}
        with patch.object(definition.planning_common, 'qscroll', return_value=[row]) as query:
            hits = definition._hits_for(kind, 'maxBW-Preference-r17')
        self.assertEqual(1, len(hits))
        self.assertIn('should', query.call_args.args[1][0])
        self.assertTrue(defines_member(hits[0], 'maxBW-Preference-r17'))
        corpus = SimpleNamespace(by_length=lambda: ['ran2_ts_capabilities'], points=lambda coll, cid: [row])
        self.assertEqual(1, len(gate._site_confirms(corpus, row['chunkId'], 'maxBW-Preference-r17', 'ue_capability', kind)))
        self.assertEqual([], gate._site_confirms(corpus, row['chunkId'], 'notAMember', 'ue_capability', kind))

    def test_release_registry_keeps_bare_and_tagged_members_separate(self):
        registry = importlib.import_module('release_registry')
        row = next(r for r in self.rows if r['capability']['members'] == ['handoverLTE-5GC', 'handoverLTE-5GC-r17'])
        declaration = {'suffix_form': r'-r(\d+)$', 'sources': [
            {'collection': 'ran2_ts_capabilities', 'name_field': 'capability.members', 'name_form': r'^(\S+)$'}]}
        registry.index.cache_clear()
        with patch.object(registry, 'declaration', return_value=declaration), \
             patch.object(registry.planning_common, 'live_collections', return_value=['ran2_ts_capabilities']), \
             patch.object(registry.planning_common, 'qscroll_all', return_value=[row]):
            self.assertTrue(registry.index()['handoverLTE-5GC']['bare_seen'])
            self.assertEqual(frozenset({17}), registry.index()['handoverLTE-5GC']['releases'])
            self.assertIsNone(registry.min_release('handoverLTE-5GC'))
            self.assertEqual(17, registry.min_release('handoverLTE-5GC-r17'))
        registry.index.cache_clear()

    def test_definition_receipt_collector_carries_literal_members(self):
        answer = importlib.import_module('audit_answer')
        row = next(r for r in self.rows if len(r['capability']['members']) > 1)
        record = answer._collect_receipt_records({'used': [row]})[0]
        self.assertTrue(defines_member(record['capabilityPayload'], row['capability']['members'][1]))

    def test_existing_source_ledger_cli_checks_identity_then_replays_every_row(self):
        producer = importlib.import_module('p1_1c_extract_capability_rows')
        bootstrap = importlib.import_module('capability_source_bootstrap')
        with patch.object(sys, 'argv', ['p1_1c_extract_capability_rows.py','--wg','RAN2','--spec','38.306']), \
             patch.object(bootstrap, 'prepare', return_value=native.ledger_path(ROOT)) as prepare, \
             patch.object(producer, 'native_chunks', return_value=self.rows) as replay, redirect_stdout(io.StringIO()):
            producer.main()
        prepare.assert_called_once_with(ROOT, 'RAN2', '38.306', publish=False)
        replay.assert_called_once_with(ROOT,'RAN2','38.306')


class OwnedRollbackContract(unittest.TestCase):
    def setUp(self):
        self.before = {str(k): {'id': k, 'payload': {'text': str(k)}, 'vector': [1.0, 0.0]} for k in (1, 2)}
        self.desired = deepcopy(self.before)
        self.desired['1']['payload']['text'] = 'new'
        del self.desired['2']
        self.desired['3'] = {'id': 3, 'payload': {'text': 'new3'}, 'vector': [0.0, 1.0]}

    def test_owned_replace_add_remove_all_restore(self):
        q = MemoryClient(self.desired)
        repair.restore_owned(q, self.before, self.desired, ['1', '3'], ['2'], [])
        repair.assert_snapshot(q.rows, self.before)

    def test_foreign_touched_payload_blocks_all_rollback_writes(self):
        q = MemoryClient(self.desired); q.rows['1']['payload']['foreign'] = 1
        with self.assertRaisesRegex(ValueError, 'foreign touched'):
            repair.restore_owned(q, self.before, self.desired, ['1', '3'], ['2'], [])
        self.assertEqual(0, q.writes)

    def test_timeout_before_mutation_still_restores_preimage(self):
        q = MemoryClient(self.before)
        repair.restore_owned(q, self.before, self.desired, ['1', '3'], ['2'], [])
        repair.assert_snapshot(q.rows, self.before)

    def test_foreign_unrelated_point_blocks_rollback(self):
        q = MemoryClient(self.desired); q.rows['4'] = {'id': 4, 'payload': {}, 'vector': [1.0, 0.0]}
        with self.assertRaisesRegex(ValueError, 'foreign point'):
            repair.restore_owned(q, self.before, self.desired, ['1', '3'], ['2'], [])
        self.assertEqual(0, q.writes)


if __name__ == '__main__':
    unittest.main()
