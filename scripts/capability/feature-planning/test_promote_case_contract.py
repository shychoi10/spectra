#!/usr/bin/env python3
"""Promotion is a fresh derived input, preserving source and prior case bytes."""
from contextlib import redirect_stdout
import io
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import promote_case as promote
from common import atomic_io


class PromotionContract(unittest.TestCase):
    def test_lane_participants_preserve_source_and_reject_atomic_mismatch(self):
        row = {"text": "UE reports to DU", "actor": "gNB-DU", "peer": "UE",
               "means": ["l1_measurement_report"], "evidence": ["source"]}
        doc = {"procedure_lanes": [{"id": "lane", "steps": [deepcopy(row)]}]}
        edit = {"expected_count": 1, "rows": [{"row": 1, "expected": deepcopy(row), "actor": "UE", "peer": "gNB-DU"}]}
        target = deepcopy(doc)
        self.assertEqual(promote._apply_lane_step_participants(target, {"lane": edit}), 1)
        expected = deepcopy(doc)
        expected["procedure_lanes"][0]["steps"][0].update(actor="UE", peer="gNB-DU")
        self.assertEqual(target, expected)
        bad_edits = []
        for fields in ({"actor": "unknown"}, {"peer": "unknown"}, {"peer": None},
                       {"actor": ""}, {"text": "changed"}, {"row": True},
                       {"expected": {**row, "evidence": []}}):
            bad = deepcopy(edit);bad["rows"][0].update(fields);bad_edits.append(bad)
        bad_edits.append({**deepcopy(edit), "expected_count": 2})
        bad = deepcopy(edit);bad["rows"].append({**deepcopy(edit["rows"][0]), "peer": "unknown"});bad_edits.append(bad)
        for bad in bad_edits:
            target = deepcopy(doc)
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                promote._apply_lane_step_participants(target, {"lane": bad})
            self.assertEqual(target, doc)

    def test_artifact_mention_edit_preserves_step_and_rejects_atomic_mismatch(self):
        row = {"text": "fixture-A 없음", "evidence": ["source"], "actor": "UE"}
        doc = {"procedure_lanes": [{"id": "lane", "steps": [deepcopy(row), {"text": "keep"}]}]}
        mentions = [{"kind": "rrc_ie", "name": "fixture-A", "role": "not_used", "verbatim": "fixture-A 없음"}]
        edit = {"expected_count": 2, "rows": [{"row": 1, "expected": deepcopy(row), "artifact_mentions": mentions}]}
        good = deepcopy(doc)
        self.assertEqual(promote._apply_lane_artifact_mentions(good, {"lane": edit}), 1)
        expected = deepcopy(doc)
        expected["procedure_lanes"][0]["steps"][0]["artifact_mentions"] = mentions
        self.assertEqual(good, expected)
        invalid = []
        for key, value in (("expected_count", 1), ("unknown", "x")):
            invalid.append({**deepcopy(edit), key: value})
        for fields in ({"row": 3}, {"row": True}, {"expected": {**row, "evidence": []}},
                       {"artifact_mentions": [{**mentions[0], "role": "used"}]}, {"unknown": "x"}):
            bad = deepcopy(edit)
            bad["rows"][0].update(fields)
            invalid.append(bad)
        bad = deepcopy(edit)
        bad["rows"].append({**deepcopy(bad["rows"][0]), "row": 3})
        invalid.append(bad)
        for bad in invalid:
            target = deepcopy(doc)
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                promote._apply_lane_artifact_mentions(target, {"lane": bad})
            self.assertEqual(target, doc)
        with self.assertRaises(SystemExit):
            promote._apply_lane_artifact_mentions(deepcopy(doc), {"missing": edit})

    def invoke(self, src, dst, delta, *extra):
        with patch.object(sys, 'argv', ['promote','--from',str(src),'--to',str(dst),'--delta',str(delta),*extra]), redirect_stdout(io.StringIO()):
            return promote.main()

    def test_existing_source_destination_and_symlink_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src=root/'old'; src.mkdir(); source=src/'synthesis.json'; source.write_text('{"case_id":"old","axes":{}}')
            delta=root/'delta.json'; delta.write_text('{"from_case_id":"old","case_id":"new"}')
            existing=root/'existing'; existing.mkdir(); saved=existing/'synthesis.json'; saved.write_text('preserve target')
            alias=root/'alias'; alias.symlink_to(src, target_is_directory=True)
            original={p:p.read_bytes() for p in (source,saved,delta)}
            for dst in (src,existing,alias):
                with self.subTest(dst=dst), self.assertRaises(SystemExit): self.invoke(src,dst,delta)
                self.assertEqual({p:p.read_bytes() for p in original},original)
            fresh=root/'fresh'; self.assertEqual(self.invoke(src,fresh,delta),0)
            self.assertEqual(json.loads((fresh/'synthesis.json').read_text())['case_id'],'new')
            self.assertEqual(source.read_bytes(),original[source])

    def test_same_identity_unknown_operation_and_invalid_id_create_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/'old';src.mkdir();(src/'synthesis.json').write_text('{"case_id":"old"}')
            delta=root/'delta.json';dst=root/'fresh'
            for fields in ({'case_id':'old'}, {'case_id':'new','lane_reoder':{}}, {'case_id':'../escape'}):
                delta.write_text(json.dumps({'from_case_id':'old',**fields}))
                with self.subTest(fields=fields), self.assertRaises(SystemExit): self.invoke(src,dst,delta)
                self.assertFalse(dst.exists())


    def test_reorder_requires_actual_integer_indices_and_preserves_anchor_mapping(self):
        lane={'id':'lane','steps':[{'text':'first'},{'text':'second'}]}
        for bad in ([True,2], [1.5,2], {'1':'first','2':'second'}):
            with self.subTest(bad=bad), self.assertRaises(SystemExit): promote._check_reorder(lane,bad)
        doc={'procedure_lanes':[lane], 'axes':{'axis':{'completion':[{'anchor':{'lane':'lane','steps':[1]}}]}}}
        report=promote._apply_reorder(doc,{'lane':[2,1]})
        self.assertEqual([s['text'] for s in lane['steps']], ['second','first'])
        self.assertEqual(doc['axes']['axis']['completion'][0]['anchor']['steps'],[2])
        self.assertEqual(report,{'lanes':1,'anchors_moved':1})

    def test_failed_or_interrupted_publication_preserves_source_and_allows_retry(self):
        for failure in (OSError('simulated write failure'), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                src = root / 'old'
                src.mkdir()
                source = src / 'synthesis.json'
                source.write_text('{"case_id":"old","axes":{}}', encoding='utf-8')
                delta = root / 'delta.json'
                delta.write_text('{"from_case_id":"old","case_id":"new"}', encoding='utf-8')
                original = {p: p.read_bytes() for p in (source, delta)}
                dst = root / 'fresh'
                with patch.object(atomic_io.os, 'fsync', side_effect=failure):
                    with self.assertRaises(type(failure)):
                        self.invoke(src, dst, delta)
                self.assertFalse(dst.exists())
                self.assertEqual({p: p.read_bytes() for p in original}, original)
                self.assertEqual(self.invoke(src, dst, delta), 0)
                self.assertEqual(json.loads((dst / 'synthesis.json').read_text())['case_id'], 'new')
                self.assertEqual([p.name for p in dst.iterdir()], ['synthesis.json'])

    def test_cleanup_preserves_files_created_by_another_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'old'
            src.mkdir()
            (src / 'synthesis.json').write_text('{"case_id":"old","axes":{}}', encoding='utf-8')
            delta = root / 'delta.json'
            delta.write_text('{"from_case_id":"old","case_id":"new"}', encoding='utf-8')
            dst = root / 'fresh'

            def interrupt(_descriptor):
                (dst / 'other.txt').write_text('preserve', encoding='utf-8')
                raise OSError('simulated interruption')

            with patch.object(atomic_io.os, 'fsync', side_effect=interrupt), self.assertRaises(OSError):
                self.invoke(src, dst, delta)
            self.assertEqual([(p.name, p.read_text()) for p in dst.iterdir()], [('other.txt', 'preserve')])

    def test_current_delta_requires_exact_source_and_preserves_other_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp); source=src/'synthesis.json'; delta=src/'delta.json'
            doc={'case_id':'current','axes':{'axis':{'open_items':['old'], 'actions':['keep']}}}
            source.write_text(json.dumps(doc)); original=source.read_bytes()
            delta.write_text(json.dumps({'from_case_id':'current','case_id':'current',
                                         'axis_open_items':{'axis':['evidence-scoped uncertainty']}}))
            for expected in ('', '0'*64):
                with self.assertRaises(SystemExit):
                    self.invoke(src,src,delta,'--in-place','--expected-sha256',expected)
                self.assertEqual(source.read_bytes(),original)
            self.assertEqual(self.invoke(src,src,delta,'--in-place','--expected-sha256',
                                        hashlib.sha256(original).hexdigest()),0)
            doc['axes']['axis']['open_items']=['evidence-scoped uncertainty']
            self.assertEqual(json.loads(source.read_text()),doc)

    def test_current_delta_rejects_drift_invalid_items_and_write_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp); source=src/'synthesis.json'; delta=src/'delta.json'
            source.write_text('{"case_id":"current","axes":{"axis":{"open_items":["old"]}}}')
            original=source.read_bytes(); digest=hashlib.sha256(original).hexdigest()
            for items in ({'missing':['new']}, {'axis':'not a list'}, {'axis':[None]}, []):
                delta.write_text(json.dumps({'from_case_id':'current','case_id':'current','axis_open_items':items}))
                with self.assertRaises(SystemExit): self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
                self.assertEqual(source.read_bytes(),original)
            delta.write_text('{"from_case_id":"current","case_id":"current","axis_open_items":{"axis":["new"]}}')
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('simulated write failure')):
                with self.assertRaises(OSError): self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_bytes(),original)
            apply=promote._apply_open_items
            def concurrent(doc, per):
                source.write_text('concurrent writer')
                return apply(doc,per)
            with patch.object(promote,'_apply_open_items',side_effect=concurrent):
                with self.assertRaises(SystemExit): self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_text(),'concurrent writer')

    def test_glossary_changes_only_existing_unique_meanings(self):
        doc={'appendix_terms':[{'term':'MR-DC','meaning':'old','source':'preserve'},
                         {'term':'NR-DC','meaning':'unchanged'}], 'axes':{'keep':True}}
        self.assertEqual(promote._apply_glossary_meanings(doc,{'MR-DC':'reviewed definition'}),1)
        self.assertEqual(doc,{'appendix_terms':[{'term':'MR-DC','meaning':'reviewed definition','source':'preserve'},
                                         {'term':'NR-DC','meaning':'unchanged'}], 'axes':{'keep':True}})
        for invalid in ([], {'missing':'definition'}, {'MR-DC':''}, {'MR-DC':None}, {'':'definition'}):
            before=json.dumps(doc)
            with self.subTest(invalid=invalid), self.assertRaises(SystemExit):
                promote._apply_glossary_meanings(doc,invalid)
            self.assertEqual(json.dumps(doc),before)
        duplicate={'appendix_terms':[{'term':'term','meaning':'one'},{'term':'term','meaning':'two'}]}
        with self.assertRaises(SystemExit): promote._apply_glossary_meanings(duplicate,{'term':'new'})
        self.assertEqual([row['meaning'] for row in duplicate['appendix_terms']],['one','two'])
        with self.assertRaises(SystemExit):
            promote._apply_glossary_meanings(doc,{'MR-DC':'would change','missing':'reject all'})
        self.assertEqual(doc['appendix_terms'][0]['meaning'],'reviewed definition')

    def test_current_glossary_publication_keeps_drift_and_atomic_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp); source=src/'synthesis.json'; delta=src/'delta.json'
            source.write_text('{"case_id":"current","appendix_terms":[{"term":"term","meaning":"old"}]}')
            original=source.read_bytes(); digest=hashlib.sha256(original).hexdigest()
            delta.write_text('{"from_case_id":"current","case_id":"current","glossary_meanings":{"term":"new"}}')
            with self.assertRaises(SystemExit):
                self.invoke(src,src,delta,'--in-place','--expected-sha256','0'*64)
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('simulated write failure')):
                with self.assertRaises(OSError): self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_bytes(),original)
            apply=promote._apply_glossary_meanings
            def concurrent(doc, meanings):
                source.write_text('concurrent glossary writer')
                return apply(doc,meanings)
            with patch.object(promote,'_apply_glossary_meanings',side_effect=concurrent):
                with self.assertRaises(SystemExit): self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_text(),'concurrent glossary writer')
            source.write_bytes(original)
            self.assertEqual(self.invoke(src,src,delta,'--in-place','--expected-sha256',digest),0)
            self.assertEqual(json.loads(source.read_text())['appendix_terms'][0]['meaning'],'new')


    def test_completion_observations_preserve_row_identity_and_all_other_claims(self):
        row={'reading':'implementation','outcome':'success','observation':'incorrect must',
             'evidence':['stored-note'], 'anchor':None,'actor':'UE-MAC'}
        original={'axes':{'mac':{'completion':[row, {'observation':'preserve'}],
                                 'actions':['preserve claim']}}}
        doc=deepcopy(original)
        change={'mac':{'expected_count':2,'rows':[
            {'row':1,'expected':deepcopy(row),'observation':'NOTE recommends; shall remains'}]}}
        self.assertEqual(promote._apply_completion_observations(doc,change),1)
        doc['axes']['mac']['completion'][0]['observation']='incorrect must'
        self.assertEqual(doc,original)
        invalids=[[], {'missing':change['mac']},
                  {'mac':{**change['mac'],'expected_count':3}},
                  {'mac':{**change['mac'],'expected_count':True}},
                  {'mac':{**change['mac'],'extra':True}},
                  {'mac':{'expected_count':2,'rows':[]}}]
        edit=change['mac']['rows'][0]
        for field,value in [('row',True),('row',0),('row',3),('expected',{}),
                            ('observation',''),('observation',None),('evidence',['changed'])]:
            invalids.append({'mac':{'expected_count':2,'rows':[{**edit,field:value}]}})
        invalids.append({'mac':{'expected_count':2,'rows':[edit,edit]}})
        invalids.append({'mac':{'expected_count':2,'rows':[edit,{**edit,'row':2}]}})
        for invalid in invalids:
            doc=deepcopy(original)
            with self.subTest(invalid=invalid),self.assertRaises(SystemExit):
                promote._apply_completion_observations(doc,invalid)
            self.assertEqual(doc,original)

    def test_current_completion_publication_checks_sha_drift_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp);source=src/'synthesis.json';delta=src/'delta.json'
            row={'observation':'old','evidence':['keep'],'actor':'UE-MAC'}
            doc={'case_id':'current','axes':{'mac':{'completion':[row]}}}
            source.write_text(json.dumps(doc));original=source.read_bytes()
            digest=hashlib.sha256(original).hexdigest()
            delta.write_text(json.dumps({'from_case_id':'current','case_id':'current',
                'axis_completion_observations':{'mac':{'expected_count':1,'rows':[
                    {'row':1,'expected':row,'observation':'source-aligned'}]}}}))
            with self.assertRaises(SystemExit):
                self.invoke(src,src,delta,'--in-place','--expected-sha256','0'*64)
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_bytes(),original)
            apply=promote._apply_completion_observations
            def concurrent(doc,edits):
                source.write_text('other writer')
                return apply(doc,edits)
            with patch.object(promote,'_apply_completion_observations',side_effect=concurrent):
                with self.assertRaises(SystemExit):
                    self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_text(),'other writer')
            source.write_bytes(original)
            self.assertEqual(self.invoke(src,src,delta,'--in-place','--expected-sha256',digest),0)
            doc['axes']['mac']['completion'][0]['observation']='source-aligned'
            self.assertEqual(json.loads(source.read_text()),doc)

    def test_lane_text_uses_exact_row_count_and_preserves_claims(self):
        row={'text':'wrong message','actor':'target','evidence':['Xn body'],'precondition':{'text':'keep'}}
        original={'procedure_lanes':[{'id':'xn','steps':[row]}],'axes':{'keep':True}}
        edit={'row':1,'expected':row,'text':'HANDOVER SUCCESS'}
        valid={'xn':{'expected_count':1,'rows':[edit]}}
        doc=deepcopy(original)
        self.assertEqual(promote._apply_lane_step_texts(doc,valid),1)
        doc['procedure_lanes'][0]['steps'][0]['text']='wrong message'
        self.assertEqual(doc,original)
        invalids=[[],{'missing':valid['xn']},{'xn':{**valid['xn'],'expected_count':2}}]
        for field,value in [('row',True),('row',2),('expected',{}),('text',''),('text',None),('actor','changed')]:
            invalids.append({'xn':{'expected_count':1,'rows':[{**edit,field:value}]}})
        invalids.extend([{'xn':{'expected_count':1,'rows':[edit,edit]}},
                         {'xn':valid['xn'],'missing':valid['xn']}])
        for change in invalids:
            doc=deepcopy(original)
            with self.subTest(change=change),self.assertRaises(SystemExit):
                promote._apply_lane_step_texts(doc,change)
            self.assertEqual(doc,original)
        duplicate=deepcopy(original);duplicate['procedure_lanes']*=2
        with self.assertRaises(SystemExit):promote._apply_lane_step_texts(duplicate,valid)

    def test_lane_publication_preserves_source_on_drift_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp);source=src/'synthesis.json';delta=src/'delta.json'
            row={'text':'old','evidence':['keep'],'actor':'target'}
            doc={'case_id':'current','procedure_lanes':[{'id':'xn','steps':[row]}]}
            source.write_text(json.dumps(doc));original=source.read_bytes();digest=hashlib.sha256(original).hexdigest()
            delta.write_text(json.dumps({'from_case_id':'current','case_id':'current',
                'lane_step_texts':{'xn':{'expected_count':1,'rows':[{'row':1,'expected':row,'text':'HANDOVER SUCCESS'}]}}}))
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_bytes(),original)
            apply=promote._apply_lane_step_texts
            def concurrent(doc,edits):
                source.write_text('other writer')
                return apply(doc,edits)
            with patch.object(promote,'_apply_lane_step_texts',side_effect=concurrent):
                with self.assertRaises(SystemExit):self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_text(),'other writer')
            source.write_bytes(original)
            self.assertEqual(self.invoke(src,src,delta,'--in-place','--expected-sha256',digest),0)
            doc['procedure_lanes'][0]['steps'][0]['text']='HANDOVER SUCCESS'
            self.assertEqual(json.loads(source.read_text()),doc)

    def test_bounds_dedup_keeps_distinct_evidence_and_is_all_or_nothing(self):
        row={'item':'same','min':'1','evidence':['source1'],'actor':'NW'}
        other={**row,'evidence':['source2']}
        original={'axes':{'a':{'bounds':[row,other,deepcopy(row)],'actions':['keep']}}}
        doc=deepcopy(original)
        self.assertEqual(promote._apply_bounds_deduplicate(doc,{'a':original['axes']['a']['bounds']}),1)
        self.assertEqual(doc,{'axes':{'a':{'bounds':[row,other],'actions':['keep']}}})
        for change in ([],{'missing':[]},{'a':[row]},{'a':original['axes']['a']['bounds'],'missing':[]}):
            doc=deepcopy(original)
            with self.subTest(change=change),self.assertRaises(SystemExit):promote._apply_bounds_deduplicate(doc,change)
            self.assertEqual(doc,original)
        with self.assertRaises(SystemExit):promote._apply_bounds_deduplicate(doc,{'a':[row,other]})

    def test_bound_corrections_preserve_evidence_and_reject_partial_application(self):
        row={'item':'cell indicator','min':'0','max':'4','unit':'wrong width','evidence':['TS'],'actor':'PHY'}
        original={'axes':{'phy':{'bounds':[row],'premise':['keep']}}}
        edit={'row':1,'expected':row,'changes':{'unit':'ceil(log2(C+1))','novelty':{'verdict':'undecided'}}}
        valid={'phy':{'expected_count':1,'rows':[edit]}}
        doc=deepcopy(original)
        self.assertEqual(promote._apply_bounds_corrections(doc,valid),1)
        self.assertEqual(doc['axes']['phy']['bounds'][0],{**row,**edit['changes']})
        invalids=[[],{'absent':valid['phy']},{'phy':{**valid['phy'],'expected_count':True}},
            {'phy':{**valid['phy'],'expected_count':2}},
            {'phy':{'expected_count':1,'rows':[edit,edit]}}, {'phy':valid['phy'],'absent':valid['phy']}]
        for fields in ({'evidence':[]},{'min':'1'},{'actor':'NW'},{'unit':''},{'unit':3},{'novelty':[]},{}):
            invalids.append({'phy':{'expected_count':1,'rows':[{**edit,'changes':fields}]}})
        for key,value in [('row',True),('row',0),('expected',{}),('extra',True)]:
            invalids.append({'phy':{'expected_count':1,'rows':[{**edit,key:value}]}})
        for change in invalids:
            doc=deepcopy(original)
            with self.subTest(change=change),self.assertRaises(SystemExit):promote._apply_bounds_corrections(doc,change)
            self.assertEqual(doc,original)

    def test_premise_correction_is_exact_all_or_nothing(self):
        original={'axes':{'a':{'premise':['old','keep'],'bounds':[{'evidence':['TS']}]}}}
        valid={'a':{'expected':['old','keep'],'replacement':['scope corrected','keep']}}
        doc=deepcopy(original)
        self.assertEqual(promote._apply_axis_premises(doc,valid),1)
        doc['axes']['a']['premise']=['old','keep'];self.assertEqual(doc,original)
        for change in ([],{'missing':valid['a']},{'a':{'expected':['drift'],'replacement':['new']}},
                {'a':{'expected':['old','keep'],'replacement':['new']}},
                {'a':{'expected':['old','keep'],'replacement':['',None]}},
                {'a':valid['a'],'missing':valid['a']}):
            doc=deepcopy(original)
            with self.subTest(change=change),self.assertRaises(SystemExit):promote._apply_axis_premises(doc,change)
            self.assertEqual(doc,original)

    def test_value_corrections_atomic_failure_and_input_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp);source=src/'synthesis.json';delta=src/'delta.json'
            row={'item':'cell indicator','unit':'old','evidence':['keep']}
            doc={'case_id':'current','axes':{'a':{'bounds':[row],'premise':['old']}}}
            source.write_text(json.dumps(doc));original=source.read_bytes();digest=hashlib.sha256(original).hexdigest()
            delta.write_text(json.dumps({'from_case_id':'current','case_id':'current',
                'axis_bounds_corrections':{'a':{'expected_count':1,'rows':[{'row':1,'expected':row,'changes':{'unit':'new'}}]}},
                'axis_premises':{'a':{'expected':['old'],'replacement':['scope corrected']}}}))
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_bytes(),original)
            apply=promote._apply_axis_premises
            def concurrent(doc,edits):
                source.write_text('other writer')
                return apply(doc,edits)
            with patch.object(promote,'_apply_axis_premises',side_effect=concurrent):
                with self.assertRaises(SystemExit):self.invoke(src,src,delta,'--in-place','--expected-sha256',digest)
            self.assertEqual(source.read_text(),'other writer')
            source.write_bytes(original)
            self.assertEqual(self.invoke(src,src,delta,'--in-place','--expected-sha256',digest),0)
            doc['axes']['a']['bounds'][0]['unit']='new';doc['axes']['a']['premise']=['scope corrected']
            self.assertEqual(json.loads(source.read_text()),doc)

    def test_open_decisions_correction_preserves_owners_and_rejects_unsupported_fields(self):
        row={'question':'no timer','why_kind':'spec_silent','owner':'phy','decider':'PHY','evidence':['old']}
        original={'open_decisions':[row], 'axes':{'keep':True}}
        after={**row,'question':'compare Rel-18 and CLTM timer applicability',
               'why_kind':'search_unconfirmed','evidence':['old','actual timer clause']}
        valid={'expected':[row],'replacement':[after]}
        doc=deepcopy(original);self.assertEqual(promote._apply_open_decision_corrections(doc,valid),1)
        self.assertEqual(doc,{'open_decisions':[after],'axes':{'keep':True}})
        invalids=[[],{'expected':[],'replacement':[]},{**valid,'replacement':[]},{**valid,'extra':True}]
        for key,value in [('owner','other'),('decider','other'),('question',''),('why_kind','invented'),
                          ('evidence',[]),('evidence',['dup','dup']),('evidence',[None]),('extra',True)]:
            invalids.append({**valid,'replacement':[{**after,key:value}]})
        for edit in invalids:
            doc=deepcopy(original)
            with self.subTest(edit=edit),self.assertRaises(SystemExit):promote._apply_open_decision_corrections(doc,edit)
            self.assertEqual(doc,original)

if __name__ == '__main__': unittest.main(verbosity=2)
