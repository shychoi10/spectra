"""Quotation, edition and judgment guards for presentation-only rebinding.

Spec: procedure_source_assessments.json; exact source quotation contract.
Ontology: a display repair preserves the assessed source unit and its judgment.
Cycle: bound preimage → exact role projection → negative edition/body checks.
배경: 첨자 복구와 의미 판정 변경을 구분한다.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_rebind_procedure_presentations.py
LLM 호출: 없음.
"""
from copy import deepcopy
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import rebind_procedure_presentations as repair


class PresentationBinding(unittest.TestCase):
    def test_receipt_hashes_exact_parsed_bytes_when_inputs_change_after_read(self):
        before, plan, points = self.fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, plan_path, prepared = (root / name for name in
                                              ('manifest.json', 'plan.json', 'points.json.gz'))
            manifest.write_text(json.dumps(before))
            # CRLF is also part of the input's byte identity.
            plan_raw = json.dumps(plan, indent=2).replace('\n', '\r\n').encode()
            prepared_raw = gzip.compress(json.dumps(points).encode(), mtime=0)
            plan_path.write_bytes(plan_raw)
            prepared.write_bytes(prepared_raw)
            original_loads, original_decompress = json.loads, gzip.decompress
            def loads(raw, *args, **kwargs):
                result = original_loads(raw, *args, **kwargs)
                if raw == plan_raw:
                    plan_path.write_bytes(b'concurrent plan edit')
                return result
            def decompress(raw):
                result = original_decompress(raw)
                prepared.write_bytes(b'concurrent prepared edit')
                return result
            output = root / 'result'
            with patch.object(repair, 'MANIFEST', manifest), \
                 patch.object(repair.json, 'loads', side_effect=loads), \
                 patch.object(repair.gzip, 'decompress', side_effect=decompress), \
                 patch.object(sys, 'argv', ['rebind', '--plan', str(plan_path),
                       '--prepared', str(prepared), '--output', str(output)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                repair.main()
            receipt = json.loads((output / 'receipt.json').read_bytes())
            self.assertEqual(receipt['planSHA256'], hashlib.sha256(plan_raw).hexdigest())
            self.assertEqual(receipt['preparedFileSHA256'], hashlib.sha256(prepared_raw).hexdigest())
            self.assertEqual(json.loads(manifest.read_text()), before)

    def test_verification_failure_closes_qdrant_client(self):
        with tempfile.TemporaryDirectory() as temporary:
            manifest = Path(temporary) / 'manifest.json'
            manifest.write_text('{broken')
            client = Mock()
            with patch('qdrant_client.QdrantClient', return_value=client):
                with self.assertRaises(ValueError):
                    repair.verify(manifest)
            client.close.assert_called_once_with()

    def fixture(self):
        old = 'Apply X2 now.'
        new = 'Apply X<sub>2</sub> now.'
        chunk = {'pointId': 7, 'chunkId': '38.1-1-001', 'textSha256': repair.hs(old),
                 'specReleases': ['Rel-18']}
        entry = {'wg': 'RAN1', 'specNumber': '38.1', 'sectionNumber': '1',
                 'procedureName': 'Apply', 'unitKind': 'individual_protocol_procedure',
                 'sourceChunks': [chunk], 'sourceSectionTextSha256': repair.digest([chunk]),
                 'sourceQuote': 'X2', 'sourceQuoteLocator': {'pointId': 7, 'startChar': 6, 'endChar': 8},
                 'reviewExplanation': 'The source defines an action.', 'evidenceStatus': 'source_verified'}
        row = {k: entry[k] for k in ('wg', 'specNumber', 'sectionNumber', 'procedureName')}
        row.update(assessmentIndex=0, priorUnitKind=entry['unitKind'], sharedReleasePartitionBindings=[],
                   uniformChangedBindings=[{'pointId': 7, 'chunkId': chunk['chunkId'],
                                            'oldBodySHA256': repair.hs(old), 'proposedBodySHA256': repair.hs(new)}],
                   quoteRebinding={'originalQuoteSHA256': repair.hs('X2'),
                                   'sourceQuoteLocator': deepcopy(entry['sourceQuoteLocator']),
                                   'status': 'exact_role_projected_quote_available_for_review',
                                   'candidateQuote': 'X<sub>2</sub>', 'candidateQuoteSHA256': repair.hs('X<sub>2</sub>'),
                                   'newStartChar': 6, 'newEndChar': 19, 'actualNewOccurrences': 1})
        points = [{'collection': 'ran1_ts_sections', 'pointId': 7, 'oldBodySHA256': repair.hs(old),
                   'newPayload': {'chunkId': chunk['chunkId'], 'text': new, 'specReleases': ['Rel-18']}}]
        return {'assessments': [entry]}, {'records': [row]}, points

    def test_exact_quote_updates_hash_and_span_and_preserves_judgment(self):
        before, plan, points = self.fixture()
        after, changes = repair.rebind(before, plan, points)
        entry = after['assessments'][0]
        self.assertEqual(entry['sourceQuote'], 'X<sub>2</sub>')
        self.assertEqual(entry['sourceSectionTextSha256'], repair.digest(entry['sourceChunks']))
        self.assertEqual(entry['reviewExplanation'], before['assessments'][0]['reviewExplanation'])
        self.assertEqual(entry['unitKind'], before['assessments'][0]['unitKind'])
        self.assertEqual(before['assessments'][0]['sourceQuote'], 'X2')
        self.assertEqual(len(changes), 1)

    def test_changed_release_and_stale_body_cannot_reuse_judgment(self):
        for mutation in ('release', 'body'):
            before, plan, points = self.fixture()
            if mutation == 'release':
                points[0]['newPayload']['specReleases'] = ['Rel-19']
            else:
                points[0]['newPayload']['text'] += ' altered'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                repair.rebind(before, plan, points)

    def test_projection_cannot_change_source_words_or_fabricate_locator(self):
        for mutation in ('words', 'locator'):
            before, plan, points = self.fixture()
            q = plan['records'][0]['quoteRebinding']
            if mutation == 'words':
                q['candidateQuote'] = 'Y<sub>2</sub>'
                q['candidateQuoteSHA256'] = repair.hs(q['candidateQuote'])
            else:
                q['newStartChar'] = 0
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                repair.rebind(before, plan, points)

    def test_partition_requires_separate_source_judgment(self):
        before, plan, points = self.fixture()
        plan['records'][0]['sharedReleasePartitionBindings'] = [{'release': 'Rel-17'}]
        with self.assertRaises(ValueError):
            repair.rebind(before, plan, points)


if __name__ == '__main__':
    unittest.main()
