#!/usr/bin/env python3
"""Regressions for source-bound Procedure search metadata.

Spec: operations rulebook §3–4; existing source-unit assessment manifest.
Ontology: an individual action plan differs from messages, collections and hints.
Cycle: actual retained source fixtures → positive subset → guarded fake-store apply.
배경: legacy title/pseudo-code hints could reclassify reviewed SourceUnit records.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/classification -p test_classify_procedures.py
LLM 호출: none. Tests use an in-memory store; production data is unchanged.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import classify_procedures as c
from common import review_artifacts
from procedure_evidence import assess_source_units


class Store:
    def __init__(self, payloads, collection='ran2_ts_sections'):
        self.points = {i:SimpleNamespace(id=i, payload=copy.deepcopy(p), vector=[0.25, 0.75])
                       for i,p in enumerate(payloads, 1)}
        self.writes = []
        self.closed = False
        self.corrupt_vector = False
        self.collection = collection
        self.on_first_retrieve = None
        self.on_first_write = None

    def scroll(self, collection_name, **kwargs):
        return (list(self.points.values()) if collection_name==self.collection else []), None

    def retrieve(self, collection, ids, **kwargs):
        if self.on_first_retrieve:
            hook,self.on_first_retrieve=self.on_first_retrieve,None
            hook(self)
        return [self.points[i] for i in ids if i in self.points]

    def set_payload(self, *, collection_name, payload, points, wait):
        self.writes.append(points)
        for i in points:
            self.points[i].payload.update(payload)
            if self.corrupt_vector:
                self.points[i].vector = [1.0, 0.0]
        if self.on_first_write:
            hook,self.on_first_write=self.on_first_write,None
            hook(self)

    def delete_payload(self, *, collection_name, keys, points, wait):
        self.writes.append(points)
        for i in points:
            for key in keys:
                self.points[i].payload.pop(key,None)

    def close(self):
        self.closed = True


class ReviewedProcedureMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot=json.loads(review_artifacts.current_review_input(c.ROOT, 'procedure_source_population.json').read_text())
        group=next(g for g in snapshot['workingGroups'] if g['wg']=='RAN2')
        payloads=list({p['pointId']:p['payload'] for n in group['nodes'] for p in n['sourcePayloads']}.values())
        units=list(assess_source_units(payloads,'RAN2'))
        cls.procedure=copy.deepcopy(next(u['chunks'] for u in units if u['unitKind']=='individual_protocol_procedure'))
        cls.message=copy.deepcopy(next(u['chunks'] for u in units if u['unitKind']=='message_definition'))
        cls.multi=copy.deepcopy(next(u['chunks'] for u in units
            if u['unitKind']=='individual_protocol_procedure' and len(u['chunks'])>1))
        cls.nonprocedures=[]
        for group in snapshot['workingGroups']:
            payloads=list({p['pointId']:p['payload'] for n in group['nodes'] for p in n['sourcePayloads']}.values())
            for unit in assess_source_units(payloads,group['wg']):
                # Retain every originally assessed negative, including source-drift
                # cases that correctly become pending against this retained snapshot.
                assessment = unit['assessment']
                if assessment and assessment['unitKind'] not in ('individual_protocol_procedure','pending'):
                    cls.nonprocedures.append((group['wg'],copy.deepcopy(unit['chunks'])))

    def store(self, payloads=None):
        payloads=copy.deepcopy(self.procedure if payloads is None else payloads)
        for p in payloads:
            p['classType']='Section'
            p['unknownPreserved']={'value':7}
        return Store(payloads)

    def find(self, store):
        return c.find_v2_procedure_chunks(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'])

    def test_reviewed_message_definition_is_not_promoted(self):
        store=self.store(self.message)
        self.assertEqual(self.find(store),([],[]))
        self.assertEqual(store.writes,[])

    def test_unknown_action_plan_title_and_pseudocode_remain_candidates(self):
        store=self.store([dict(specNumber='38.321',sectionNumber='99.1',sectionTitle='UE procedure',
            chunkId='unreviewed',text='The UE shall act:\n1> if configured, transmit the message.',specReleases=['Rel-19'])])
        self.assertEqual(self.find(store),([],[]))
        for point in store.points.values():point.payload['classType']='Procedure'
        self.assertEqual(self.find(store),([],[]))

    def test_all_original_nonprocedure_units_remain_unqualified_even_with_legacy_label(self):
        self.assertEqual(len(self.nonprocedures),68)
        for wg,payloads in self.nonprocedures:
            with self.subTest(wg=wg,title=payloads[0].get('sectionTitle')):
                store=Store(payloads,wg.lower()+'_ts_sections')
                for point in store.points.values():point.payload['classType']='Procedure'
                self.assertEqual(c.find_v2_procedure_chunks(store,store.collection,c.PROCEDURE_SPECS[store.collection]),([],[]))

    def test_changed_body_or_edition_does_not_reuse_positive_assessment(self):
        for field,value in [('text','UE shall perform an unrelated procedure.'),('specReleases',['Rel-99'])]:
            with self.subTest(field=field):
                payloads=copy.deepcopy(self.procedure)
                payloads[0][field]=value
                self.assertEqual(self.find(self.store(payloads)),([],[]))

    def test_missing_source_chunk_does_not_validate_partial_unit(self):
        self.assertEqual(self.find(self.store(self.multi[:-1])),([],[]))

    def test_duplicate_chunk_under_another_point_id_remains_unqualified(self):
        payloads=copy.deepcopy(self.multi)
        payloads.append(copy.deepcopy(payloads[0]))
        self.assertEqual(self.find(self.store(payloads)),([],[]))

    def test_apply_keeps_body_vector_and_other_properties_with_full_preimages(self):
        store=self.store();before=copy.deepcopy(store.points)
        _,new=self.find(store)
        self.assertTrue(new)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'nested/journal.json'
            self.assertEqual(c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,path),len(new))
            receipt=json.loads(path.read_text())
            self.assertEqual(receipt['status'],'complete')
            self.assertEqual(len(receipt['before']),len(new))
        for i,point in store.points.items():
            self.assertEqual(point.vector,before[i].vector)
            self.assertEqual(point.payload,{**before[i].payload,'classType':'Procedure'})

    def test_source_or_manifest_drift_refuses_before_any_store_write(self):
        store=self.store();_,new=self.find(store)
        store.points[new[0]].payload['text']='Changed before apply.'
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError,'source population changed'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,Path(directory)/'source.json')
        self.assertEqual(store.writes,[])
        store=self.store();_,new=self.find(store)
        with tempfile.TemporaryDirectory() as directory,patch.object(c,'_sha',side_effect=['before','after']):
            with self.assertRaisesRegex(ValueError,'preimage changed'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,Path(directory)/'manifest.json')
        self.assertEqual(store.writes,[])

    def test_exact_readback_detects_vector_change_and_retains_failure_journal(self):
        store=self.store();_,new=self.find(store);store.corrupt_vector=True
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'journal.json'
            with self.assertRaisesRegex(ValueError,'exact readback'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,path)
            self.assertEqual(json.loads(path.read_text())['status'],'failed')

    @staticmethod
    def add_unreviewed_chunk(store):
        point=copy.deepcopy(next(iter(store.points.values())))
        point.id=max(store.points)+1
        point.payload['chunkId']='new-unreviewed-source-chunk'
        point.payload['text']='Additional unreviewed normative text.'
        store.points[point.id]=point

    def test_extra_source_chunk_during_preimage_refuses_before_first_write(self):
        store=self.store(self.multi);_,new=self.find(store)
        store.on_first_retrieve=self.add_unreviewed_chunk
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError,'Complete reviewed source unit changed'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,Path(directory)/'journal.json')
        self.assertEqual(store.writes,[])
        self.assertTrue(all(p.payload['classType']=='Section' for p in store.points.values()))

    def test_source_population_drift_after_write_restores_exact_own_metadata(self):
        for original_class in ['Section',None]:
            with self.subTest(original_class=original_class):
                store=self.store(self.multi)
                if original_class is None:
                    for p in store.points.values():p.payload.pop('classType')
                before=copy.deepcopy(store.points);_,new=self.find(store)
                store.on_first_write=self.add_unreviewed_chunk
                with tempfile.TemporaryDirectory() as directory:
                    path=Path(directory)/'journal.json'
                    with self.assertRaisesRegex(ValueError,'source receipt changed'):
                        c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,path)
                    receipt=json.loads(path.read_text())
                    self.assertEqual(receipt['rollbackState'],'complete')
                    self.assertEqual(set(receipt['rollbackRestoredPointIds']),set(new))
                for i,p in before.items():self.assertEqual(store.points[i],p)
                self.assertEqual(len(store.points),len(before)+1)

    def test_rollback_preserves_foreign_changed_point_and_reports_manual_boundary(self):
        store=self.store();_,new=self.find(store)
        store.on_first_write=lambda s:s.points[new[0]].payload.update(foreignChange='preserve')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'journal.json'
            with self.assertRaisesRegex(ValueError,'exact readback'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,path)
            receipt=json.loads(path.read_text())
            self.assertEqual(receipt['rollbackState'],'requires_review')
            self.assertEqual(receipt['rollbackSkippedPointIds'],[new[0]])
        self.assertEqual(store.points[new[0]].payload['foreignChange'],'preserve')

    def test_missing_point_during_rollback_does_not_skip_other_exact_postimages(self):
        store=self.store(self.multi);before=copy.deepcopy(store.points);_,new=self.find(store)
        store.on_first_write=lambda s:s.points.pop(new[0])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'journal.json'
            with self.assertRaisesRegex(ValueError,'disappeared'):
                c.apply_reviewed(store,'ran2_ts_sections',c.PROCEDURE_SPECS['ran2_ts_sections'],new,path)
            receipt=json.loads(path.read_text())
            self.assertEqual(receipt['rollbackState'],'requires_review')
            self.assertEqual([r['pointId'] for r in receipt['rollbackErrors']],[new[0]])
        for point_id in new[1:]:self.assertEqual(store.points[point_id],before[point_id])

    def test_default_and_explicit_dry_run_preserve_read_only_cli(self):
        for args in [[],['--dry-run']]:
            with self.subTest(args=args):
                store=self.store()
                with patch.object(c,'QdrantClient',return_value=store),patch('sys.argv',['classify_procedures.py',*args]),contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as result:c.main()
                self.assertEqual(result.exception.code,0)
                self.assertEqual(store.writes,[])
                self.assertTrue(store.closed)


if __name__=='__main__':
    unittest.main()
