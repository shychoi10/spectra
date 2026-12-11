"""Discriminating full email-shape fixtures; no DB, network or private mail."""
import ast
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import validate_email_shacl as gate
from rdflib import Graph, RDF


class EmailShaclTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = Graph().parse(gate.ROOT / 'ontology/schema/email-ontology.ttl')
        cls.shapes = gate.normalize_string_literals(Graph().parse(gate.ROOT / 'ontology/schema/email-ontology-shapes.ttl'))

    def record(self):
        return {'wg': 'RAN2', 'thread_key': 'thread-test', 'subject': 'Test',
                'total_messages': 1, 'earliest_date': '2026-11-09T00:00:00Z',
                'latest_date': '2026-11-09T00:00:00Z', 'participant_count': 1,
                'overmerge_suspect': False, 'messages': [
                    {'msg_id': 'message1', 'index': 0, 'archive_code': 'A1',
                     'sender_raw': 'Example Sender <masked>', 'subject': 'Test',
                     'date_parsed': '2026-11-09T00:00:00Z', 'round_num': None}]}

    def test_all_structural_shape_targets_are_actually_visited(self):
        data = gate.project_thread(self.record(), self.schema)
        targets = set(self.shapes.objects(None, gate.SH.targetClass))
        self.assertEqual(targets, {gate.EMAIL.EmailThread, gate.EMAIL.EmailMessage, gate.EMAIL.Delegate})
        self.assertEqual({cls for cls in data.objects(None, RDF.type)}, targets)
        self.assertEqual(gate.validate_thread(self.record(), self.schema, self.shapes), 3)

    def test_main_writes_atomic_receipt_with_initially_absent_log_parent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / 'corpus'
            corpus.mkdir()
            (corpus / 'threads.jsonl').write_text(json.dumps(self.record()) + '\n')
            output = root / 'logs/email/RAN2/phase-0'
            self.assertFalse(output.exists())
            def tree_path(kind, **kwargs):
                return corpus if kind == 'corpus' else output
            with patch.object(gate.axis, 'tree_path', side_effect=tree_path), redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(['--wg', 'RAN2']), 0)
            receipt = json.loads((output / 'shacl-structure.json').read_text())
            self.assertTrue(receipt['passed'])
            self.assertEqual(receipt['threads'], 1)
            self.assertEqual(receipt['focus_node_visits'], 3)
            self.assertEqual(receipt['deferred_shape_constraints'], 0)
            self.assertEqual({path.name for path in output.iterdir()}, {'shacl-structure.json'})

    def test_required_message_and_delegate_identity_are_enforced(self):
        for field in ('archive_code', 'sender_raw'):
            record = self.record()
            record['messages'][0][field] = None
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.validate_thread(record, self.schema, self.shapes)

    def test_negative_message_index_is_rejected_by_the_authoritative_shape(self):
        record = self.record()
        record['messages'][0]['index'] = -1
        with self.assertRaisesRegex(ValueError, 'Email SHACL failure'):
            gate.validate_thread(record, self.schema, self.shapes)

    def test_optional_absent_date_is_preserved(self):
        record = self.record()
        record['earliest_date'] = record['latest_date'] = record['messages'][0]['date_parsed'] = None
        self.assertEqual(gate.validate_thread(record, self.schema, self.shapes), 3)

    def test_native_type_mismatch_is_not_coerced_to_valid_literal(self):
        record = self.record()
        record['total_messages'] = '1'
        with self.assertRaisesRegex(ValueError, 'integer required'):
            gate.validate_thread(record, self.schema, self.shapes)

    def test_repeated_sender_preserves_loader_first_name_surface(self):
        record = self.record()
        second = deepcopy(record['messages'][0])
        second.update(msg_id='message2', index=1, sender_raw='EXAMPLE SENDER <masked>')
        record['messages'].append(second)
        record['total_messages'] = 2
        self.assertEqual(gate.validate_thread(record, self.schema, self.shapes), 4)

    def test_empty_thread_fails_cardinality(self):
        record = self.record()
        record['messages'] = []
        with self.assertRaisesRegex(ValueError, 'Email SHACL failure'):
            gate.validate_thread(record, self.schema, self.shapes)

    def test_duplicate_message_identity_is_rejected(self):
        record = self.record()
        record['messages'].append(deepcopy(record['messages'][0]))
        with self.assertRaisesRegex(ValueError, 'duplicate message identity'):
            gate.validate_thread(record, self.schema, self.shapes)

    def test_every_wg_loader_uses_the_shared_property_mapping(self):
        for number in range(1, 6):
            path = gate.ROOT / f'scripts/tsg/RAN/email/RAN{number}/phase-1/neo4j/01_load_email_kg.py'
            tree = ast.parse(path.read_text())
            imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == 'email_kg_rows']
            self.assertEqual(len(imports), 1)
            self.assertTrue({'to_message', 'to_thread'} <= {alias.name for alias in imports[0].names})
            self.assertFalse(any(isinstance(node, ast.FunctionDef) and node.name in {'to_message', 'to_thread', 'participant_key'} for node in ast.walk(tree)))


if __name__ == '__main__':
    unittest.main()
