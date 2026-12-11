#!/usr/bin/env python3
"""Metadata reconciliation source-body preservation regressions.

Spec: Phase-4/6/8 metadata projection and guarded source identity reconciliation.
Ontology: body provenance, document identities and section foreign keys.
Cycle: streaming fixtures → source identity projection → exact preservation checks.
배경: metadata updates preserve unknown fields and reject ambiguous source bindings.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_reconcile_tdoc_source_metadata.py.
LLM 호출: none. Local temporary fixtures only.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import reconcile_tdoc_source_metadata as reconciliation


class ArtifactProjectionTests(unittest.TestCase):
    def test_resume_groups_only_identical_deltas_and_rejects_unrelated_point_changes(self):
        before=[dict(id=i,payload=dict(text='Original body',unknown=[i],type='other'),vector=[1.0,0.0]) for i in [1,2,3]]
        changes=[dict(id=p['id'],afterPayload={**p['payload'],'type':'CR'},delta={'type':'CR'}) for p in before]
        current=deepcopy(before);current[0]['payload']['type']='CR'
        groups=reconciliation.remaining_payload_groups(before,current,changes)
        self.assertEqual(groups,[{'delta':{'type':'CR'},'ids':[2,3]}])
        for field,value in [('vector',[0.0,1.0]),('payload',dict(text='Changed body',unknown=[2],type='CR'))]:
            changed=deepcopy(current);changed[1][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                reconciliation.remaining_payload_groups(before,changed,changes)
        with self.assertRaises(ValueError):reconciliation.remaining_payload_groups(before,current[:-1],changes)
        for p in current:p['payload']['type']='CR'
        self.assertEqual(reconciliation.remaining_payload_groups(before,current,changes),[])

    def test_stream_preserves_bodies_order_unknown_values_and_is_idempotent(self):
        rows = [dict(tdocNumber='R5-corrected', chunkId='stable-1', text='Source body 1',
                     specNumber='36.521-3', crNumber='CR0290r2', release='Rel-17',
                     sectionIds=['36.521-3-4', '36.521-30-4'], unknown={'x': [1, 2]}),
                dict(tdocNumber='R5-untouched', chunkId='stable-2', text='Source body 2',
                     unknown=['keep', 9])]
        source = {'unknownBefore': {'preserve': True}, 'chunks': rows,
                  'unknownAfter': ['original', {'nested': 'value'}]}
        fields = {'R5-corrected': {'spec_number': '38.508-1', 'release': 'Rel-18', 'cr_number': '0129'}}
        before = deepcopy(source)
        with tempfile.TemporaryDirectory() as directory:
            original = Path(directory) / 'source.json'; projected = Path(directory) / 'projected.json'
            original.write_text(json.dumps(source))
            receipt = reconciliation.project_cr_file(original, fields, projected)
            after = json.loads(projected.read_text())
            self.assertEqual(json.loads(original.read_text()), before)
            self.assertEqual(list(after), list(source))
            self.assertEqual(after['unknownBefore'], source['unknownBefore'])
            self.assertEqual(after['unknownAfter'], source['unknownAfter'])
            self.assertEqual(after['chunks'][1], rows[1])
            self.assertEqual(after['chunks'][0]['text'], rows[0]['text'])
            self.assertEqual(after['chunks'][0]['chunkId'], rows[0]['chunkId'])
            self.assertEqual(after['chunks'][0]['unknown'], rows[0]['unknown'])
            self.assertEqual(after['chunks'][0]['sectionIds'], ['38.508-1-4', '36.521-30-4'])
            self.assertEqual(after['chunks'][0]['crNumber'], 'CR0129r2')
            readback = reconciliation.project_cr_file(projected, fields)
            self.assertEqual(readback['changed'], [])
            self.assertEqual(readback['allProjectedRowsSha256'], receipt['allProjectedRowsSha256'])
            self.assertEqual(readback['unknownTopLevelValuesSha256'], receipt['unknownTopLevelValuesSha256'])

    def test_opaque_section_chunk_reference_requires_explicit_resolution(self):
        value = {'chunks': [dict(tdocNumber='R5-x', chunkId='stable', text='body',
                                  specNumber='36.521-3', sectionChunkIds=['opaque-vector-id'])]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.json'; path.write_text(json.dumps(value))
            with self.assertRaisesRegex(ValueError, 'explicit source re-resolution'):
                reconciliation.project_cr_file(path, {'R5-x': {'spec_number': '38.508-1'}})
            self.assertEqual(json.loads(path.read_text()), value)

    def test_truncation_duplicate_keys_and_trailing_values_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.json'
            for raw in ['{"chunks":[', '{"chunks":[],"chunks":[]}', '{"chunks":[]} true', '{}']:
                with self.subTest(raw=raw):
                    path.write_text(raw)
                    with self.assertRaises((ValueError, json.JSONDecodeError)):
                        reconciliation.project_cr_file(path, {})
                    self.assertEqual(path.read_text(), raw)

    def test_source_sha_fence_rejects_changed_evidence(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / 'source'; path.write_text('reviewed source')
            fences = {path.relative_to(ROOT).as_posix(): reconciliation.sha(path)}
            reconciliation.source_fence(fences)
            path.write_text('different source')
            with self.assertRaisesRegex(ValueError, 'SHA fence changed'):
                reconciliation.source_fence(fences)


if __name__ == '__main__':
    unittest.main()
