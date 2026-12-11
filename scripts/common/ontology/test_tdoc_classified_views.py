#!/usr/bin/env python3
"""test_tdoc_classified_views.py — guarded native CR body recovery regressions.

Spec: source-owned CR body preparation, byte fences and incremental vector identity.
Ontology: original CR body identity and independently assessed disposition.
Cycle: source point fixture → identity/preimage guard → retained or added projection.
배경: a restored CR class must retrieve its source without replacing occupied bodies.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_tdoc_classified_views.py.
LLM 호출: none. Temporary files and local pure guards only.
"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'.git').exists())
sys.path.insert(0,str(ROOT/'scripts/tsg/RAN/formal/common'))
import reconcile_tdoc_classified_views as c
import tdoc_classification_views as views


class ClassifiedViewsTests(unittest.TestCase):
    def test_source_identity_correction_adds_native_body_only_when_explicitly_selected(self):
        correction=dict(target='R4-2017238',meetingId='RAN4#97-e',recoverNativeBody=True,
            review=dict(actualDocumentEvidence=[dict(path='actual.docx',sha256='boundsha',quote=
                '| 38.133 | CR | 1356 | rev | 1 | Current version: | 16.5.0 |\n'
                '| Release: | Rel-16 |')]))
        with patch.object(views,'validated_classifications',return_value=[]), \
             patch.object(views,'validated_corrections',return_value=[correction]), \
             patch('cr_form.form_fields',return_value=dict(title='Actual source title',category='F')), \
             patch('docx_text.open_document'):
            rows=views.source_body_rows(ROOT,'RAN4')
            self.assertEqual(views.source_fields(rows[0])['cr_number'],'1356')
            self.assertEqual(rows[0]['coverIdentity']['sha256'],'boundsha')
            self.assertNotIn('evidenceStatus',rows[0])
            correction['recoverNativeBody']=False
            self.assertEqual(views.source_body_rows(ROOT,'RAN4'),[])

    def test_only_absent_point_ids_are_added(self):
        first=dict(chunkId='a',text='actual text',unknown=[1])
        second=dict(chunkId='b',text='other source text')
        old={11:dict(id=11,payload=first,vector=[1.0,0.0])}
        self.assertEqual(c.validate_new_points({11:first,12:second},old),{12:second})
        self.assertEqual(old[11]['vector'],[1.0,0.0])

    def test_occupied_body_or_unknown_field_change_is_rejected(self):
        want=dict(chunkId='a',text='retained text',unknown=[1])
        for changed in [dict(want,text='different source'),dict(want,unknown=[2])]:
            with self.subTest(changed=changed), self.assertRaises(RuntimeError):
                c.validate_new_points({11:want},{11:dict(id=11,payload=changed,vector=[1.0])})
        with self.assertRaises(RuntimeError):
            c.validate_new_points({11:want},{12:dict(id=12,payload=want,vector=[1.0])})

    def test_source_sha_change_blocks_prepared_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'source.docx';p.write_bytes(b'actual original')
            fence={'source.docx':c.sha(p)}
            with patch.object(c,'ROOT',root):
                c.check_fence(fence)
                p.write_bytes(b'replaced')
                with self.assertRaises(RuntimeError):c.check_fence(fence)

    def test_durable_prepared_bytes_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'preimage.gz';c.durable_blob(path,b'original')
            with self.assertRaises(FileExistsError):c.durable_blob(path,b'other')
            self.assertEqual(path.read_bytes(),b'original')

if __name__=='__main__':unittest.main()
