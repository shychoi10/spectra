#!/usr/bin/env python3
"""test_reconcile_procedure_sources.py — preserve assessed source relationships.

Spec: Procedure source-assessment contract and guarded graph reconciliation.
Ontology: refreshing provenance preserves a matching typed source relationship.
Cycle: full graph preimage → guarded update → identity/property preservation.
배경: 판정 manifest SHA 갱신이 관계 신원·근거 속성을 교체하지 않도록 한다.
사용: unittest discover -s scripts/common/ontology -p test_reconcile_procedure_sources.py.
LLM 호출: 없음. Tests use in-memory transaction responses.
"""
from copy import deepcopy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import reconcile_procedure_sources as repair


class SourceRelationPreservation(unittest.TestCase):
    def test_journal_identifies_consumed_manifest_after_a_concurrent_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, journal = root / 'manifest.json', root / 'journal.json'
            original = b'{"assessments": []}\r\n'
            manifest.write_bytes(original)
            original_loads = json.loads
            def loads(value, *args, **kwargs):
                result = original_loads(value, *args, **kwargs)
                if value in (original, original.decode()):
                    manifest.write_bytes(b'{"assessments": [], "concurrent": true}')
                return result
            driver = MagicMock()
            with patch.object(repair, 'MANIFEST', manifest), \
                 patch.object(repair, 'RAN_CONFIGS', {'RAN1': SimpleNamespace()}), \
                 patch.object(repair, 'verify_sources', return_value=0), \
                 patch.object(repair, 'get_neo4j', return_value=driver), \
                 patch.object(repair, 'snapshot', return_value=[]), \
                 patch.object(repair.json, 'loads', side_effect=loads), \
                 patch.object(sys, 'argv', ['reconcile', '--out', str(journal)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                repair.main()
            report = json.loads(journal.read_text())
            self.assertEqual(report['manifestSha256'], hashlib.sha256(original).hexdigest())
            self.assertFalse(report['workingGroups'][0]['committed'])

    def test_source_verification_failure_closes_qdrant(self):
        client = MagicMock()
        client.retrieve.side_effect = RuntimeError('synthetic retrieval failure')
        entry = {'sourceChunks': [{'pointId': 7}]}
        with patch.object(repair, 'get_qdrant', return_value=client):
            with self.assertRaises(RuntimeError):
                repair.verify_sources('RAN1', [entry])
        client.close.assert_called_once_with()

    def fixture(self, confirmed=True):
        label = 'Procedure' if confirmed else 'SourceUnit'
        kind = 'definedInSection' if confirmed else 'SOURCE_UNIT_IN_SECTION'
        node = {'elementId': 'node', 'labels': [label],
                'properties': {'sourceUnitAssessmentSha256': 'before'},
                'relationships': [{'id': 'retained-edge', 'outgoing': True, 'type': kind,
                    'properties': {'sourceLocator': 'authored evidence'},
                    'targetId': 'section', 'targetLabels': ['Section'],
                    'targetProperties': {'sectionId': '38.1-Rel-18-1'}}]}
        change = {'elementId': 'node', 'confirmed': confirmed,
                  'sectionId': '38.1-Rel-18-1', 'procedureName': 'Reviewed source',
                  'properties': {'sourceUnitAssessmentSha256': 'after'}}
        return node, change

    def test_manifest_refresh_preserves_edge_identity_and_evidence_for_both_types(self):
        for confirmed in (True, False):
            with self.subTest(confirmed=confirmed):
                node, change = self.fixture(confirmed)
                before, after = [node], [deepcopy(node)]
                expected = dict(change['properties'])
                expected['procedureName' if confirmed else 'sourceUnitTitle'] = change['procedureName']
                after[0]['properties'].update(expected)
                session = MagicMock()
                tx = session.begin_transaction.return_value.__enter__.return_value
                tx.run.return_value.single.return_value = {'n': 1}
                with patch.object(repair, 'snapshot', side_effect=[before, after]):
                    observed = repair.apply_plan(session, before, [change])
                queries = [c.args[0] for c in tx.run.call_args_list]
                self.assertFalse(any('DELETE' in q or 'MERGE' in q for q in queries))
                writes = [c for c in tx.run.call_args_list if 'SET' in c.args[0]]
                self.assertEqual(len(writes), 1)
                self.assertEqual(writes[0].kwargs['props'], expected)
                self.assertEqual(observed[0]['relationships'], node['relationships'])
                tx.commit.assert_called_once()

    def test_other_endpoint_duplicate_or_type_requires_explicit_reconciliation(self):
        for mutation in ('endpoint', 'duplicate', 'type', 'label'):
            node, change = self.fixture()
            if mutation == 'endpoint':
                change['sectionId'] = '38.1-Rel-19-1'
            elif mutation == 'duplicate':
                node['relationships'].append(deepcopy(node['relationships'][0]))
            elif mutation == 'type':
                node['relationships'][0]['type'] = 'DEFINED_IN_SECTION'
            else:
                node['labels'].append('SourceUnit')
            with self.subTest(mutation=mutation):
                self.assertFalse(repair.source_relation_unchanged(node, change))

    def test_foreign_graph_drift_stops_before_any_update(self):
        node, change = self.fixture()
        actual = deepcopy(node)
        actual['relationships'][0]['properties']['sourceLocator'] = 'foreign edit'
        session = MagicMock()
        tx = session.begin_transaction.return_value.__enter__.return_value
        with patch.object(repair, 'snapshot', return_value=[actual]), self.assertRaises(ValueError):
            repair.apply_plan(session, [node], [change])
        tx.run.assert_not_called()
        tx.commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
