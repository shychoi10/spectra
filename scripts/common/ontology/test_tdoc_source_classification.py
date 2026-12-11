#!/usr/bin/env python3
"""test_tdoc_source_classification.py — source class and projection semantic regressions.

Spec: selected-source classification, identity and independent document disposition.
Ontology: assigned CR form versus placeholder; source facts versus report disposition.
Cycle: retained cover/report fixture → validate/overlay → reject changed or foreign evidence.
배경: a reservation's generic spreadsheet class must follow its own source, without approval inference.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_tdoc_source_classification.py.
LLM 호출: none. Temporary files and local parser fixtures only.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import tdoc_source_classification as c
from tdoc_source_metadata import overlay_chunk, overlay_record


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cover = ['3GPP TSG-RAN Working Group 4 #101-e\tR4-2120001', '',
            '| CHANGE REQUEST |\n| 38.101-1 | CR | 0937 | rev | 1 | Current version: | 15.1.0 |',
            '| Title: | A source-owned CR |\n| Category: | F | Release: | Rel-15 |']
        self.report = ['R4-2120001\tA source owned CR',
            'Type: CR\tFor: Endorsement\n38.101-1 v15.1.0 CR-0937 rev 2 Cat: F (Rel-15)',
            'Decision: The document was endorsed.']
        self.views = {}
        def source(name, blocks):
            p = self.root / name; p.write_text(json.dumps(blocks))
            sha = hashlib.sha256(p.read_bytes()).hexdigest()
            self.views[str(p.resolve())] = (blocks, sha, [])
            return sha
        cs, rs = source('own.docx', self.cover), source('report.docx', self.report)
        fields = {'@type': ('tdoc:Tdoc', 'tdoc:CR'), 'tdoc:type': ('other', 'CR'),
            'modifies': (None, 'tdoc:spec/38_101-1'), 'tdoc:crNumber': (None, '0937'),
            'tdoc:crRevision': (None, '1'), 'targetRelease': (None, 'tdoc:release/Rel_15'),
            'tdoc:crCategory': (None, 'F')}
        self.row = dict(target='R4-2120001', meetingId='RAN4#101-e', scope='own_source',
            deltas=[dict(field=k, before=b, sourceBackedValue=a) for k, (b, a) in fields.items()],
            coverIdentity=dict(path='own.docx', sha256=cs),
            review={'actualDocumentEvidence': [dict(path='own.docx', sha256=cs,
                locator=f'word/document.xml accepted body blocks [{i},{i+1})', quote=x)
                for i, x in enumerate(self.cover)]},
            reportEntry=dict(path='report.docx', sourceSHA256=rs, meeting='RAN4#101-e',
                startBlock=0, endBlockExclusive=3,
                entry=[dict(block=i, text=x) for i, x in enumerate(self.report)]))
        self.mock = patch('decision_disposition.source_blocks', side_effect=lambda p: self.views[p])
        self.mock.start(); self.addCleanup(self.mock.stop)

    def test_assigned_cr_class_does_not_promote_disposition_or_report_revision(self):
        c.validate_classification(self.root, self.row)
        node = {'@id': 'tdoc:R4-2120001', '@type': 'tdoc:Tdoc', 'tdoc:type': 'other',
                'tdoc:status': 'reserved', 'tdoc:for': 'Discussion', 'unknown': {'keep': True}}
        refs = {'specs': [{'@id': 'tdoc:spec/38_101-1'}], 'releases': [{'@id': 'tdoc:release/Rel_15'}]}
        with patch.object(c, 'validated_classifications', return_value=[self.row]):
            changes = c.apply_source_classifications(self.root, 'RAN4', [node], refs, {'RAN4#101-e'})
            self.assertEqual(len(changes), 7)
            self.assertEqual(c.apply_source_classifications(self.root, 'RAN4', [node], refs, {'RAN4#101-e'}), [])
        self.assertEqual(node['tdoc:crRevision'], '1')
        self.assertEqual(node['tdoc:status'], 'reserved')
        self.assertEqual(node['tdoc:for'], 'Discussion')
        self.assertEqual(node['unknown'], {'keep': True})

    def test_placeholder_or_foreign_cover_cannot_become_assigned_cr(self):
        for old, new in [('0937', '0000'), ('R4-2120001', 'R4-2120002')]:
            with self.subTest(value=new):
                row = copy.deepcopy(self.row)
                blocks = [x.replace(old, new) for x in self.cover]
                path = self.root / 'own.docx'; path.write_text(json.dumps(blocks))
                sha = hashlib.sha256(path.read_bytes()).hexdigest(); self.views[str(path.resolve())] = (blocks, sha, [])
                row['coverIdentity']['sha256'] = sha
                for i, evidence in enumerate(row['review']['actualDocumentEvidence']): evidence.update(sha256=sha, quote=blocks[i])
                with self.assertRaises(ValueError): c.validate_classification(self.root, row)

    def test_report_identity_or_unsupported_delta_is_rejected(self):
        for field, value in [('tdoc:crRevision', '2'), ('tdoc:status', 'agreed')]:
            row = copy.deepcopy(self.row)
            row['deltas'].append(dict(field=field, before=None, sourceBackedValue=value))
            with self.assertRaises(ValueError): c.validate_classification(self.root, row)
        row = copy.deepcopy(self.row); row['reportEntry']['entry'][1]['text'] += 'tampered'
        with self.assertRaises(ValueError): c.validate_classification(self.root, row)

    def test_no_endpoint_or_unreviewed_preimage_writes(self):
        node = {'@id': 'tdoc:R4-2120001', '@type': 'tdoc:LS', 'tdoc:type': 'other'}
        with patch.object(c, 'validated_classifications', return_value=[self.row]):
            with self.assertRaises(ValueError): c.apply_source_classifications(self.root, 'RAN4', [node], {}, None)

    def test_report_other_requires_its_bound_source_adjudication(self):
        row = copy.deepcopy(self.row)
        blocks = [self.report[0].replace('A source owned CR', 'A differently described CR'),
                  self.report[1].replace('Type: CR', 'Type: other').replace('Cat: F', 'Cat: -'), self.report[2]]
        path = self.root / 'report.docx'; path.write_text(json.dumps(blocks))
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.views[str(path.resolve())] = (blocks, sha, [])
        row['reportEntry'].update(sourceSHA256=sha, entry=[dict(block=i,text=x) for i,x in enumerate(blocks)])
        with self.assertRaises(ValueError): c.validate_classification(self.root, row)
        proof = dict(records=[dict(target=row['target'], review=dict(sourceDocumentType='assigned_CR_form'),
            sourceCover=row['coverIdentity'], reportEntry=row['reportEntry'])])
        proof_path = self.root / 'adjudication.json'; proof_path.write_text(json.dumps(proof))
        row['identityAdjudication'] = dict(path='adjudication.json', sha256=hashlib.sha256(proof_path.read_bytes()).hexdigest())
        row['classificationContract'] = dict(titleComparison='explicit_source_identity_adjudication')
        c.validate_classification(self.root,row)
        proof_path.write_text(json.dumps(dict(records=[])))
        with self.assertRaises(ValueError): c.validate_classification(self.root,row)

    def test_adjudication_for_another_document_cannot_override_report_type(self):
        row = copy.deepcopy(self.row)
        proof = dict(records=[dict(target='R4-2120002', review=dict(sourceDocumentType='assigned_CR_form'),
            sourceCover=row['coverIdentity'], reportEntry=row['reportEntry'])])
        path = self.root / 'wrong-proof.json'; path.write_text(json.dumps(proof))
        row['identityAdjudication'] = dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        row['classificationContract'] = dict(titleComparison='explicit_source_identity_adjudication')
        # A foreign proof adds no authority; existing literal evidence still
        # validates the unchanged CR report and its own revision only.
        c.validate_classification(self.root,row)
        row['deltas'].append(dict(field='tdoc:status', before='reserved',sourceBackedValue='agreed'))
        with self.assertRaises(ValueError): c.validate_classification(self.root,row)

    def test_relocated_adjudication_keeps_the_actual_cover_report_contract(self):
        from common import review_artifacts
        row = copy.deepcopy(self.row)
        blocks = [self.report[0].replace('A source owned CR', 'A differently described CR'),
                  self.report[1].replace('Type: CR', 'Type: other').replace('Cat: F', 'Cat: -'),
                  self.report[2]]
        path = self.root / 'report.docx'
        path.write_text(json.dumps(blocks))
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.views[str(path.resolve())] = (blocks, sha, [])
        row['reportEntry'].update(sourceSHA256=sha, entry=[dict(block=i, text=x)
                                                        for i, x in enumerate(blocks)])
        proof = dict(records=[dict(target=row['target'], review=dict(sourceDocumentType='assigned_CR_form'),
                                  sourceCover=row['coverIdentity'], reportEntry=row['reportEntry'])])
        relative = ('logs/common/verification/ontology_system_review/'
                    'non_cr_report_assigned_cr_classification_proofs.json')
        current = self.root / review_artifacts.relocated_coordinate(relative)
        current.parent.mkdir(parents=True)
        current.write_text(json.dumps(proof))
        row['identityAdjudication'] = dict(path=relative, sha256=hashlib.sha256(current.read_bytes()).hexdigest())
        row['classificationContract'] = dict(titleComparison='explicit_source_identity_adjudication')
        before = copy.deepcopy(row)
        self.assertEqual(c.validate_classification(self.root, row), row)
        self.assertEqual(row, before)
        current.write_text(json.dumps(dict(records=[])))
        with self.assertRaises(ValueError):
            c.validate_classification(self.root, row)

    def test_new_source_inputs_use_verified_current_coordinates_and_dependency_sha(self):
        from common import review_artifacts
        relative = ('logs/common/verification/ontology_system_review/'
                    'non_cr_report_assigned_cr_classification_proofs.json')
        current_relative = review_artifacts.relocated_coordinate(relative).as_posix()
        current = self.root / current_relative
        current.parent.mkdir(parents=True)
        current.write_text('{}')
        sha = hashlib.sha256(current.read_bytes()).hexdigest()
        row = copy.deepcopy(self.row)
        row['identityAdjudication'] = dict(path=relative, sha256=sha)
        ledger = self.root / 'ledger.json'
        ledger.write_text('{}')
        helper = self.root / 'scripts/common/common/review_artifacts.py'
        helper.parent.mkdir(parents=True)
        helper.write_text('retained fixture helper bytes')
        with patch.object(c, 'ledger_path', return_value=ledger), \
                patch.object(c, 'validated_classifications', return_value=[row]):
            inputs = c.source_inputs(self.root, 'RAN4', None)
            self.assertNotIn(relative, inputs)
            self.assertEqual(inputs[current_relative], sha)
            self.assertEqual(inputs['scripts/common/common/review_artifacts.py'],
                             hashlib.sha256(helper.read_bytes()).hexdigest())
            self.assertEqual(inputs['own.docx'], row['coverIdentity']['sha256'])
            self.assertEqual(inputs['report.docx'], row['reportEntry']['sourceSHA256'])
            self.assertTrue(all(hashlib.sha256((self.root / name).read_bytes()).hexdigest() == value
                                for name, value in inputs.items()))
            # Two recorded aliases resolving to one current input are ambiguous,
            # even when they claim the same SHA and only the current file exists.
            row['retainedSourceInventory'] = [dict(path=current_relative, sha256=sha)]
            with self.assertRaisesRegex(ValueError, 'Ambiguous classification source coordinates'):
                c.source_inputs(self.root, 'RAN4', None)
            row.pop('retainedSourceInventory')
            original = self.root / relative
            original.parent.mkdir(parents=True)
            original.write_bytes(current.read_bytes())
            with self.assertRaises(ValueError):
                c.source_inputs(self.root, 'RAN4', None)

    def test_new_source_inputs_reject_changed_sources_instead_of_omitting_them(self):
        row = copy.deepcopy(self.row)
        ledger = self.root / 'ledger.json'
        ledger.write_text('{}')
        with patch.object(c, 'ledger_path', return_value=ledger), \
                patch.object(c, 'validated_classifications', return_value=[row]):
            (self.root / 'own.docx').write_text('changed original bytes')
            with self.assertRaises(ValueError):
                c.source_inputs(self.root, 'RAN4', None)

    def test_metadata_projection_preserves_body_id_and_independent_revision(self):
        chunk = dict(chunkId='stable', text='unchanged body', unknown=[1, 2], type='other', release='')
        fields = dict(document_type='CR', release='Rel-15', category='F')
        after = overlay_chunk(chunk, fields, tdoc=True)
        self.assertEqual(after, {**chunk, 'type': 'CR', 'release': 'Rel-15'})
        record = dict(cr_number='0290r2', rev=None, title='kept', category='B')
        overlay_record(record, dict(document_type='CR', category='F', cr_number='0291'))
        self.assertEqual(record, dict(cr_number='0291r2', rev=None, title='kept', category='F'))

    def test_selected_target_input_is_retained_unique_and_wg_bound(self):
        path = self.root / 'targets.json'
        path.write_text(json.dumps(['R4-2120001']))
        targets, fences = c.target_selection(self.root, 'RAN4', path)
        self.assertEqual(targets, ('R4-2120001',))
        self.assertEqual(fences, {'targets.json': hashlib.sha256(path.read_bytes()).hexdigest()})
        for values in [[], ['R4-2120001', 'R4-2120001'], ['R3-2120001']]:
            path.write_text(json.dumps(values))
            with self.assertRaises(ValueError): c.target_selection(self.root, 'RAN4', path)

    def test_subset_checks_global_duplicates_and_rechecks_cached_source_bytes(self):
        path = self.root / 'ledger.json'
        unrelated = copy.deepcopy(self.row); unrelated['target'] = 'R4-2120002'
        ledger = dict(schema=1, wg='RAN4', records=[self.row, unrelated])
        path.write_text(json.dumps(ledger))
        with patch.object(c, 'ledger_path', return_value=path):
            rows = c.validated_classifications(self.root, 'RAN4', selected_targets=('R4-2120001',))
            self.assertEqual([r['target'] for r in rows], ['R4-2120001'])
            (self.root / 'own.docx').write_text('changed bytes after cached validation')
            with self.assertRaises(ValueError):
                c.validated_classifications(self.root, 'RAN4', selected_targets=('R4-2120001',))
            ledger['records'].append(unrelated)
            path.write_text(json.dumps(ledger))
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                c.validated_classifications(self.root, 'RAN4', selected_targets=('R4-2120001',))

    def test_explicit_ts_prefix_and_later_title_remain_source_bound(self):
        row = copy.deepcopy(self.row)
        blocks = self.cover[:3] + ['', '', '', '', '', self.cover[3]]
        blocks[2] = blocks[2].replace('| 38.101-1 |', '| TS38.101-1 |')
        path = self.root / 'own.docx'; path.write_text(json.dumps(blocks))
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.views[str(path.resolve())] = (blocks, sha, [])
        row['coverIdentity']['sha256'] = sha
        row['review']['actualDocumentEvidence'] = [dict(path=path.name, sha256=sha,
            locator=f'word/document.xml accepted body blocks [{i},{i+1})', quote=text)
            for i,text in enumerate(blocks)]
        c.validate_classification(self.root, row)

    def test_source_metadata_conflict_requires_exact_assessment_and_preserves_report(self):
        row = copy.deepcopy(self.row)
        blocks = [x.replace('CR-0937', 'CR-0938') for x in self.report]
        path = self.root / 'report.docx'; path.write_text(json.dumps(blocks))
        sha = hashlib.sha256(path.read_bytes()).hexdigest(); self.views[str(path.resolve())] = (blocks, sha, [])
        row['reportEntry'].update(sourceSHA256=sha, entry=[dict(block=i,text=x) for i,x in enumerate(blocks)])
        row['classificationContract'] = dict(titleComparison='explicit_source_identity_adjudication',
                                            reportComparison='retained_own_form_metadata')
        with self.assertRaises(ValueError): c.validate_classification(self.root, row)
        proof = dict(records=[dict(target=row['target'], sourceCover=row['coverIdentity'], reportEntry=row['reportEntry'],
            review=dict(sourceDocumentType='assigned_CR_form',actualCoverTuple=dict(spec='38.101-1',crNumber='0937',revision='1'),
                        reportTuple=dict(spec='38.101-1',crNumber='0938',revision='2')))])
        p = self.root / 'proof.json'; p.write_text(json.dumps(proof))
        row['identityAdjudication'] = dict(path=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        c.validate_classification(self.root,row)
        self.assertEqual(next(d['sourceBackedValue'] for d in row['deltas'] if d['field']=='tdoc:crNumber'),'0937')
        self.assertIn('CR-0938',row['reportEntry']['entry'][1]['text'])
        row['classificationContract']['reportComparison']='report_metadata'
        with self.assertRaises(ValueError): c.validate_classification(self.root,row)

    def test_specification_adjudication_is_bound_to_its_actual_ts_and_cr_quotes(self):
        row = copy.deepcopy(self.row)
        blocks = [x.replace('38.101-1', '38.101-3') for x in self.report]
        report_path = self.root / 'report.docx'; report_path.write_text(json.dumps(blocks))
        sha = hashlib.sha256(report_path.read_bytes()).hexdigest()
        self.views[str(report_path.resolve())] = (blocks, sha, [])
        row['reportEntry'].update(sourceSHA256=sha, entry=[dict(block=i,text=x) for i,x in enumerate(blocks)])
        row['classificationContract'] = dict(titleComparison='explicit_source_identity_adjudication',
                                            reportComparison='retained_own_form_metadata')
        proof = dict(records=[dict(target=row['target'],sourceCover=row['coverIdentity'],reportEntry=row['reportEntry'],
            review=dict(sourceDocumentType='assigned_CR_form',actualCoverTuple=dict(spec='38.101-1',crNumber='0937',revision='1'),
                        reportTuple=dict(spec='38.101-3',crNumber='0937',revision='2')))])
        identity = self.root / 'identity.json'; identity.write_text(json.dumps(proof))
        row['identityAdjudication'] = dict(path=identity.name,sha256=hashlib.sha256(identity.read_bytes()).hexdigest())
        ts = self.root / 'TS.docx'; ts.write_text('TS 38.101-3 clause heading')
        ts_sha = hashlib.sha256(ts.read_bytes()).hexdigest()
        self.views[str(ts.resolve())] = ([ts.read_text()],ts_sha,[])
        assessment = dict(target=row['target'],reportEntry=row['reportEntry'],
            sourceCoverDiscrepancy=dict(literalValue='38.101-1',adjudicatedTargetSpec='38.101-3'),
            actualCRSourceEvidence=[row['review']['actualDocumentEvidence'][3]],
            sourceSpecificationEvidence=[dict(path=ts.name,sha256=ts_sha,
                locator='word/document.xml accepted body blocks [0,1)',quote=ts.read_text())])
        path = self.root / 'spec-review.json'; path.write_text(json.dumps(assessment))
        row['sourceSpecificationAdjudication'] = dict(path=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        next(d for d in row['deltas'] if d['field']=='modifies')['sourceBackedValue']='tdoc:spec/38_101-3'
        c.validate_classification(self.root,row)
        ts.write_text('different TS bytes')
        with self.assertRaises(ValueError): c.validate_classification(self.root,row)


if __name__ == '__main__':
    unittest.main()
