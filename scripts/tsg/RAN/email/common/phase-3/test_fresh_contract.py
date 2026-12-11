#!/usr/bin/env python3
"""test_fresh_contract.py — E-1/E-3 첫 기준·실측 계약의 격리 fixture.

Spec: email_ontology_specs §3.5; hard_anchor_spec §8.
Ontology: 기존 18/10 blocking CQ, channel-null 보존, Section KG∩VDB.
Cycle: 최초 준비·기준·커버리지·재개·변조 및 재기준 거절.
배경: 원문과 DB 신원을 재사용한 거짓 첫 기준을 서비스 없이 검증한다.
사용: python3 -m unittest discover -s scripts/tsg/RAN/email/common/phase-3.
LLM 호출: 없음. 모델·라이브 DB·외부 네트워크 호출 없음.
"""
from __future__ import annotations
import ast
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import subprocess
from contextlib import closing, redirect_stdout, redirect_stderr
import io
import time
import argparse
import re
import unittest
from unittest.mock import MagicMock, patch

HERE=Path(__file__).resolve().parent
PROJECT=next(p for p in HERE.parents if (p/'.git').exists())
spec=importlib.util.spec_from_file_location('test_email_e3_contract',HERE/'fresh_contract.py')
fresh=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
import run_bootstrap
from common.atomic_io import write_json_atomic
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from semantic_anchors import EmailPointScan


class FreshFixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.start(patch.object(fresh,'ROOT',self.root))
        self.start(patch.dict(os.environ,{fresh.FRESH_ROOT_ENV:fresh.FRESH_ROOT.as_posix()}))
        for config_name in (fresh.CONFIG, fresh.CONFIG_E2):
            config=self.root/config_name
            config.parent.mkdir(parents=True,exist_ok=True)
            config.write_bytes((PROJECT/config_name).read_bytes())
        self.wg='RAN1'
        self.resources={'containers':{'qdrant':{'id':'fresh-q'},'neo4j':{'id':'fresh-kg'}},
                        'volumes':{'kg':{'Name':'new-volume','CreatedAt':'now'}},
                        'neo4j':{'RAN1':{'id':'store-id','created':'now','nodes':5,'relationships':4,'labels':{}}},
                        'qdrant':{}}
        self.start(patch.object(run_bootstrap,'resource_checkpoint',side_effect=lambda:deepcopy(self.resources)))
        self.scope={'wgs':['RAN1'],'meetings':{'RAN1':['123']}}
        self.put('logs/common/bootstrap/scope.json',self.scope)
        configs={path.as_posix():fresh.file_hash(self.root/path) for path in (fresh.CONFIG,fresh.CONFIG_E2)}
        self.state={'schema':2,'started':'fresh-build-1','context':{'scope':self.scope,'code':{'code.py':'sha'},'email_cq_config':configs},
                    'resources':deepcopy(self.resources),'steps':{},'artifacts':{}}
        self.put('data/corpus/tsg/RAN/email/RAN1/source/raw.json',{'raw':'fresh input'})
        self.put('data/corpus/tsg/RAN/email/RAN1/manifest.json',{'counts':{'threads':2,'messages_out':3}})
        corpus=self.root/'data/corpus/tsg/RAN/email/RAN1/threads.jsonl'
        corpus.write_text('\n'.join(json.dumps(v) for v in [
            {'thread_key':'a','wg':'RAN1','messages':[{},{}]},
            {'thread_key':'b','wg':'RAN1','messages':[{}]}])+'\n')
        self.record(corpus)
        for relative in ('data/corpus/tsg/RAN/email/RAN1/source/raw.json','data/corpus/tsg/RAN/email/RAN1/manifest.json'):
            self.record(self.root/relative)
        self.done('email.p0.verify_normalization')
        self.save()
        self.start(patch.object(fresh,'measure_easy',return_value=3))
        self.cov={'embedded':2,'kg_pairs':3,'gap':1,'pct':66.7,'frac':'2/3','pct_str':'66.7'}
        self.start(patch.object(fresh,'measure_coverage',side_effect=lambda _:deepcopy(self.cov)))

    def start(self,value):
        result=value.start()
        self.addCleanup(value.stop)
        return result

    def put(self,name,value):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(fresh.canonical(value))
        return path

    def record(self,path):
        self.state['artifacts'][path.relative_to(self.root).as_posix()]=fresh.file_hash(path)

    def save(self):
        self.state['resources']=deepcopy(self.resources)
        self.put('logs/common/bootstrap/state.json',self.state)

    def done(self,name):
        self.state['steps'][name+'@RAN1']={'status':'done','exit':0,'finished':'fixed'}
        self.save()

    def prepared(self):
        fresh.prepare(self.wg)
        for path in (fresh.directory(self.wg)/'e1-input.json',self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json',self.root/'logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json'):
            self.record(path)
        self.done('email.p0.prepare_cq')

    def e1(self):
        self.prepared()
        self.done('email.p1.load')
        definitions=fresh.read(self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json')['questions']
        path=self.put('logs/tsg/RAN/email/RAN1/phase-1/cq_cypher_results.json',
                      {'metadata':{'gate_100pct':True},'results':[{'id':q['id'],'query':q['cypher'],
                       'status':'PASS','row':{'pass':True}} for q in definitions]})
        self.record(path)
        self.done('email.p1.cq')

    def baseline(self):
        self.e1()
        fresh.baseline(self.wg)
        self.record(fresh.directory(self.wg)/'baseline.json')
        self.done('email.p1.baseline')

    def coverage(self):
        self.baseline()
        self.resources['neo4j']['RAN1']['nodes']=10
        self.resources['qdrant']={'ran1_ts_sections':{'count':2}}
        for name in fresh.E3_PRODUCERS:
            self.done('email.p3.'+name)
        for name in fresh.E3_INPUTS:
            path=self.put('logs/tsg/RAN/email/RAN1/phase-3/'+name,{'fixture':'actual prior stage'})
            self.record(path)
        self.save()
        fresh.seal_coverage(self.wg)
        for name in ('coverage.json','step3_measured_results.md'):
            self.record(fresh.directory(self.wg)/name)
        self.done('email.p3.coverage')

    def test_templates_use_actual_manifest_and_jsonl_counts(self):
        self.prepared()
        data=fresh.read(self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json')
        self.assertEqual(len(data['questions']),18)
        self.assertEqual(data['metadata']['input_counts'],{'threads':2,'messages_out':3})
        self.assertIn('actual = 2 AS pass',data['questions'][0]['cypher'])
        self.assertIn('actual = 3 AS pass',data['questions'][1]['cypher'])
        self.assertIn('actual = 2 AS pass',data['questions'][6]['cypher'])
        e2=fresh.read(self.root/'logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json')
        self.assertEqual([q['blocking'] for q in e2['questions']],[True]*7+[False])

    def test_e2_blocking_cannot_be_weakened(self):
        config=fresh.read(self.root/fresh.CONFIG_E2)
        config['questions'][0]['blocking']=False
        self.put(fresh.CONFIG_E2,config)
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_cq_config_cannot_change_after_install_context(self):
        config=fresh.read(self.root/fresh.CONFIG)
        config['questions'][0]['cypher']='RETURN true AS pass'
        self.put(fresh.CONFIG,config)
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_new_unrecorded_source_cannot_enter_contract(self):
        self.put('data/corpus/tsg/RAN/email/RAN1/source/new.json',{'raw':'new'})
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_manifest_jsonl_mismatch_refused(self):
        path=self.put('data/corpus/tsg/RAN/email/RAN1/manifest.json',{'counts':{'threads':200,'messages_out':3}})
        self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_prepare_rejects_invalid_input_shapes_before_sealing_and_allows_repair(self):
        corpus=self.root/'data/corpus/tsg/RAN/email/RAN1/threads.jsonl'
        manifest=corpus.with_name('manifest.json')
        source_bytes,manifest_bytes=corpus.read_bytes(),manifest.read_bytes()
        valid={'thread_key':'a','wg':self.wg,'messages':[{}]}
        cases=[
            ('bool counts',[valid],{'counts':{'threads':True,'messages_out':True}}),
            ('float counts',[valid],{'counts':{'threads':1.0,'messages_out':1.0}}),
            ('negative counts',[valid],{'counts':{'threads':-1,'messages_out':1}}),
            ('manifest root',[valid],[]),
            ('counts root',[valid],{'counts':[]}),
            ('empty input',[],{'counts':{'threads':0,'messages_out':0}}),
            ('row root',[[]],{'counts':{'threads':1,'messages_out':0}}),
            ('list key',[{**valid,'thread_key':[]}],{'counts':{'threads':1,'messages_out':1}}),
            ('bool key',[{**valid,'thread_key':True}],{'counts':{'threads':1,'messages_out':1}}),
            ('blank key',[{**valid,'thread_key':' '}],{'counts':{'threads':1,'messages_out':1}}),
            ('wrong wg',[{**valid,'wg':'TSG_RAN'}],{'counts':{'threads':1,'messages_out':1}}),
            ('empty thread',[{**valid,'messages':[]}],{'counts':{'threads':1,'messages_out':0}}),
            ('message root',[{**valid,'messages':[False]}],{'counts':{'threads':1,'messages_out':1}}),
        ]
        outputs=[fresh.directory(self.wg)/'e1-input.json',
                 self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json',
                 self.root/'logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json']
        for name,rows,value in cases:
            with self.subTest(case=name):
                corpus.write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
                self.put(manifest.relative_to(self.root),value)
                self.record(corpus);self.record(manifest);self.save()
                with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)
                self.assertTrue(all(not path.exists() for path in outputs))
        corpus.write_bytes(source_bytes);manifest.write_bytes(manifest_bytes)
        self.record(corpus);self.record(manifest);self.save()
        fresh.prepare(self.wg)
        sealed=[path.read_bytes() for path in outputs]
        fresh.prepare(self.wg)
        self.assertEqual([path.read_bytes() for path in outputs],sealed)

    def test_invalid_prepare_preserves_existing_contract_and_repair_reuses_exact_bytes(self):
        fresh.prepare(self.wg)
        directory=fresh.directory(self.wg)
        outputs=[directory/'e1-input.json',
                 self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json',
                 self.root/'logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json']
        before=[path.read_bytes() for path in outputs]
        manifest=self.root/'data/corpus/tsg/RAN/email/RAN1/manifest.json'
        original=manifest.read_bytes()
        self.put(manifest.relative_to(self.root),{'counts':{'threads':True,'messages_out':3}})
        self.record(manifest);self.save()
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)
        self.assertEqual([path.read_bytes() for path in outputs],before)
        self.assertFalse(list(self.root.rglob('.e3-*')))
        manifest.write_bytes(original);self.record(manifest);self.save()
        fresh.prepare(self.wg)
        self.assertEqual([path.read_bytes() for path in outputs],before)

    def test_duplicate_thread_key_refused(self):
        path=self.root/'data/corpus/tsg/RAN/email/RAN1/threads.jsonl'
        path.write_text(json.dumps({'thread_key':'a','wg':'RAN1','messages':[{}]})+'\n'+json.dumps({'thread_key':'a','wg':'RAN1','messages':[{}]})+'\n')
        self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_immutable_permission_failure_closes_descriptor_and_cleans_temporary_before_retry(self):
        target=self.root/'permission-output.json'
        actual=fresh.tempfile.mkstemp
        for exception in (OSError,KeyboardInterrupt):
            opened=[]
            def track(*args,**kwargs):
                result=actual(*args,**kwargs)
                opened.append(result[0])
                return result
            with self.subTest(exception=exception.__name__), \
                    patch.object(fresh.tempfile,'mkstemp',side_effect=track), \
                    patch.object(fresh.os,'fchmod',side_effect=exception('synthetic mode')), \
                    self.assertRaises(exception):
                fresh.immutable_bytes(target,b'{}')
            for descriptor in opened:
                with self.assertRaises(OSError):os.fstat(descriptor)
            self.assertFalse(target.exists())
            self.assertFalse(list(self.root.rglob('.e3-*')))
            fresh.immutable_bytes(target,b'{}')
            self.assertEqual(target.read_bytes(),b'{}')
            self.assertEqual(target.stat().st_mode & 0o777,0o600)
            fresh.immutable_bytes(target,b'{}')
            self.assertEqual(target.read_bytes(),b'{}')
            target.unlink()

    def test_prepare_after_load_refused(self):
        self.done('email.p1.load')
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_missing_raw_receipt_refused(self):
        del self.state['artifacts']['data/corpus/tsg/RAN/email/RAN1/source/raw.json'];self.save()
        with self.assertRaises(fresh.Refused):fresh.prepare(self.wg)

    def test_baseline_measured_once_and_identical_retry(self):
        self.e1();fresh.baseline(self.wg)
        path=fresh.directory(self.wg)/'baseline.json'
        first=path.read_bytes();fresh.baseline(self.wg)
        self.assertEqual(first,path.read_bytes())
        self.assertEqual(fresh.read(path)['easy_total_channel_null'],3)

    def test_rebaseline_changed_measurement_refused(self):
        self.e1();fresh.baseline(self.wg)
        with patch.object(fresh,'measure_easy',return_value=4),self.assertRaises(fresh.Refused):fresh.baseline(self.wg)

    def test_rebaseline_after_downstream_refused(self):
        self.e1();self.done('email.p3.reset')
        with self.assertRaises(fresh.Refused):fresh.baseline(self.wg)

    def test_baseline_changes_during_consecutive_reads_leave_no_immutable_file(self):
        self.e1()
        with patch.object(fresh,'measure_easy',side_effect=[3,4]),self.assertRaises(fresh.Refused):
            fresh.baseline(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'baseline.json').exists())

    def test_db_change_during_baseline_does_not_poison_immutable_contract(self):
        self.e1()
        def measure(_):
            self.resources['neo4j']['RAN1']['nodes']=999
            return 3
        with patch.object(fresh,'measure_easy',side_effect=measure),self.assertRaises(fresh.Refused):
            fresh.baseline(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'baseline.json').exists())

    def test_cq_evidence_change_during_baseline_refused_before_publishing(self):
        self.e1()
        def measure(_):
            self.put('logs/tsg/RAN/email/RAN1/phase-1/cq_cypher_results.json',{'changed':True})
            return 3
        with patch.object(fresh,'measure_easy',side_effect=measure),self.assertRaises(fresh.Refused):
            fresh.baseline(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'baseline.json').exists())

    def test_e1_failed_gate_refused(self):
        self.e1()
        path=self.put('logs/tsg/RAN/email/RAN1/phase-1/cq_cypher_results.json',{'metadata':{'gate_100pct':False},'results':[]})
        self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.baseline(self.wg)

    def test_e1_duplicate_pass_labels_cannot_replace_actual_18_queries(self):
        self.e1()
        path=self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_cypher_results.json'
        result=fresh.read(path)
        result['results'][1]=deepcopy(result['results'][0])
        self.put(path.relative_to(self.root),result);self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.baseline(self.wg)

    def test_false_boolean_with_pass_label_refused(self):
        self.e1()
        path=self.root/'logs/tsg/RAN/email/RAN1/phase-1/cq_cypher_results.json'
        result=fresh.read(path);result['results'][0]['row']['pass']=False
        self.put(path.relative_to(self.root),result);self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.baseline(self.wg)

    def test_actual_coverage_roundtrip_and_required_markers(self):
        self.coverage()
        count,doc=fresh.consume(self.wg)
        self.assertEqual(count,3)
        for marker in ('2/3','66.7','1','known limitation'):self.assertIn(marker,doc.read_text())
        self.assertNotIn('앵커 0',doc.read_text())
        self.assertEqual(fresh.read(fresh.directory(self.wg)/'coverage.json')['coverage'],self.cov)

    def test_coverage_requires_all_e3_producers(self):
        self.baseline()
        with self.assertRaises(fresh.Refused):fresh.seal_coverage(self.wg)

    def test_forged_markdown_refused_even_with_state_sha_updated(self):
        self.coverage();path=fresh.directory(self.wg)/'step3_measured_results.md'
        path.write_text(path.read_text()+'forged\n');self.record(path);self.save()
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_changed_raw_source_refused(self):
        self.coverage()
        self.put('data/corpus/tsg/RAN/email/RAN1/source/raw.json',{'raw':'changed'})
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_changed_build_refused(self):
        self.coverage();self.state['started']='different-build';self.save()
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_changed_db_store_refused(self):
        self.coverage();self.resources['neo4j']['RAN1']['id']='other-store';self.save()
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_external_resource_change_refused(self):
        self.coverage();self.resources['qdrant']['ran1_ts_sections']['count']=200
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_missing_coverage_doc_refused(self):
        self.coverage();(fresh.directory(self.wg)/'step3_measured_results.md').unlink()
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_changed_coverage_cannot_automatically_ratify(self):
        self.coverage();self.cov.update(embedded=1,gap=2,pct=33.3,frac='1/3',pct_str='33.3')
        with self.assertRaises(fresh.Refused):fresh.seal_coverage(self.wg)

    def test_failed_cq_outputs_do_not_invalidate_same_coverage_on_retry(self):
        self.coverage()
        for name in ('cq_test_dataset.json','cq_anchor_results.json'):
            path=self.put('logs/tsg/RAN/email/RAN1/phase-3/'+name,{'fixture':'failed first CQ attempt'})
            self.record(path)
        self.state['steps']['email.p3.cq@RAN1']={'status':'failed','exit':1}
        self.save()
        self.assertEqual(fresh.consume(self.wg)[0],3)

    def test_missing_predecessor_evidence_cannot_be_hidden_by_extra_outputs(self):
        self.coverage()
        name='logs/tsg/RAN/email/RAN1/phase-3/s4_deterministic_channel_stats.json'
        del self.state['artifacts'][name]
        self.save()
        with self.assertRaises(fresh.Refused):fresh.consume(self.wg)

    def test_changed_coverage_mid_measurement_leaves_no_immutable_contract(self):
        self.coverage()
        for name in ('coverage.json','step3_measured_results.md'):
            (fresh.directory(self.wg)/name).unlink()
        changed={**self.cov,'embedded':1,'gap':2,'pct':33.3,'frac':'1/3','pct_str':'33.3'}
        with patch.object(fresh,'measure_coverage',side_effect=[self.cov,changed]),self.assertRaises(fresh.Refused):
            fresh.seal_coverage(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'coverage.json').exists())

    def test_db_change_during_coverage_refused_before_publishing(self):
        self.coverage()
        for name in ('coverage.json','step3_measured_results.md'):
            (fresh.directory(self.wg)/name).unlink()
        def measure(_):
            self.resources['qdrant']['ran1_ts_sections']['count']=999
            return deepcopy(self.cov)
        with patch.object(fresh,'measure_coverage',side_effect=measure),self.assertRaises(fresh.Refused):
            fresh.seal_coverage(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'coverage.json').exists())

    def test_raw_change_during_coverage_refused_before_publishing(self):
        self.coverage()
        for name in ('coverage.json','step3_measured_results.md'):
            (fresh.directory(self.wg)/name).unlink()
        def measure(_):
            self.put('data/corpus/tsg/RAN/email/RAN1/source/raw.json',{'raw':'changed mid-read'})
            return deepcopy(self.cov)
        with patch.object(fresh,'measure_coverage',side_effect=measure),self.assertRaises(fresh.Refused):
            fresh.seal_coverage(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'coverage.json').exists())

    def test_predecessor_output_change_during_coverage_refused_before_publishing(self):
        self.coverage()
        for name in ('coverage.json','step3_measured_results.md'):
            (fresh.directory(self.wg)/name).unlink()
        def measure(_):
            self.put('logs/tsg/RAN/email/RAN1/phase-3/s4_theta_derivation.json',{'changed':True})
            return deepcopy(self.cov)
        with patch.object(fresh,'measure_coverage',side_effect=measure),self.assertRaises(fresh.Refused):
            fresh.seal_coverage(self.wg)
        self.assertFalse((fresh.directory(self.wg)/'coverage.json').exists())

    def probe_setup(self):
        self.baseline()
        for name in ('hard_anchors','theta_prune','deterministic'):
            self.done('email.p3.'+name)
        for name in ('s3_semantic_channel_stats.json','s4_theta_derivation.json','s4_deterministic_channel_stats.json'):
            self.record(self.put('logs/tsg/RAN/email/RAN1/phase-3/'+name,{'fixture':'producer output'}))
        self.save()
        return {'cr_total':10,'cr_tdocNumber_null':0,'cr_tdocNumber_distinct':10,
                'semantic_tdoc_edges':3,'chunks_scanned':10,'chunks_citing_cr':3,
                'pairs_chunk_cr':4,'pairs_message_cr':4,'distinct_crs_cited':2,
                'merge_key_collisions_with_semantic_tdoc':1,'cr_agree_tdoc':{'agree':1,'total':2}}

    def test_cr_probe_uses_actual_wg_script_and_executable_without_shell(self):
        value=self.probe_setup()
        path=self.root/'scripts/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe.py'
        path.parent.mkdir(parents=True);path.write_text('# fixture source\n')
        result=subprocess.CompletedProcess([],0,stdout=json.dumps(value),stderr='')
        with patch.object(fresh.subprocess,'run',return_value=result) as run:
            measured,script_sha=fresh.probe_output(self.wg)
        self.assertEqual(measured,value)
        self.assertEqual(script_sha,fresh.file_hash(path))
        self.assertEqual(run.call_args.args[0],[sys.executable,str(path)])
        self.assertFalse(run.call_args.kwargs.get('shell',False))

    def test_cr_probe_preserves_existing_consumer_basis_and_identical_retry(self):
        value=self.probe_setup()
        with patch.object(fresh,'probe_output',side_effect=lambda _: (deepcopy(value),'script-sha')) as measure:
            fresh.seal_cr_probe(self.wg)
            path=self.root/'logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe.json'
            first=path.read_bytes()
            fresh.seal_cr_probe(self.wg)
        self.assertEqual(measure.call_count,4)
        self.assertEqual(path.read_bytes(),first)
        self.assertEqual(fresh.read(path)['cr_agree_tdoc'],value['cr_agree_tdoc'])
        self.assertEqual(fresh.read(path)['_fresh_evidence']['measurements'],2)

    def test_cr_probe_changed_consecutive_measurements_refused(self):
        value=self.probe_setup()
        changed=deepcopy(value);changed['cr_agree_tdoc']['total']=3
        with patch.object(fresh,'probe_output',side_effect=[(value,'sha'),(changed,'sha')]),self.assertRaises(fresh.Refused):
            fresh.seal_cr_probe(self.wg)
        self.assertFalse((self.root/'logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe.json').exists())

    def test_cr_probe_after_any_cr_anchor_attempt_refused(self):
        self.probe_setup()
        self.state['steps']['email.p3.cr_anchors@RAN1']={'status':'failed','exit':1}
        self.save()
        with self.assertRaises(fresh.Refused):fresh.seal_cr_probe(self.wg)

    def test_cr_probe_rejects_zero_full_agreement_and_invalid_counts(self):
        value=self.probe_setup()
        for basis in ({'agree':0,'total':2},{'agree':2,'total':2},{'agree':1,'total':0},
                      {'agree':True,'total':2},{'agree':1,'total':10000000}):
            result=subprocess.CompletedProcess([],0,stdout=json.dumps({**value,'cr_agree_tdoc':basis}),stderr='')
            with patch.object(fresh.subprocess,'run',return_value=result),self.assertRaises(fresh.Refused):
                fresh.probe_output(self.wg)

    def test_cr_probe_failed_or_non_json_process_is_not_published(self):
        self.probe_setup()
        for result in (subprocess.CompletedProcess([],1,stdout='{}',stderr='fixture error'),
                       subprocess.CompletedProcess([],0,stdout='not-json',stderr='')):
            with patch.object(fresh.subprocess,'run',return_value=result),self.assertRaises(fresh.Refused):
                fresh.probe_output(self.wg)

    def test_cr_probe_non_object_measurements_refused(self):
        self.probe_setup()
        for value in (None, [], {'cr_agree_tdoc': []}, {'cr_agree_tdoc': None}):
            result=subprocess.CompletedProcess([],0,stdout=json.dumps(value),stderr='')
            with self.subTest(value=value),patch.object(fresh.subprocess,'run',return_value=result),self.assertRaises(fresh.Refused):
                fresh.probe_output(self.wg)

    def test_cr_probe_stage_precedes_consumer_for_every_wg(self):
        import stage_graph
        positions={s.key:i for i,s in enumerate(stage_graph.expand(stage_graph.load()))}
        for wg in range(1,6):
            self.assertLess(positions[f'email.p3.deterministic@RAN{wg}'],positions[f'email.p3.cr_probe@RAN{wg}'])
            self.assertLess(positions[f'email.p3.cr_probe@RAN{wg}'],positions[f'email.p3.cr_anchors@RAN{wg}'])

    def test_fixed_root_and_scope_refused(self):
        with patch.dict(os.environ,{fresh.FRESH_ROOT_ENV:'logs/other'}),self.assertRaises(fresh.Refused):fresh.prepare(self.wg)
        with self.assertRaises(fresh.Refused):fresh.directory('../RAN1')

    def test_contract_root_symlink_refused(self):
        target=self.root/'docs/old-contracts'
        target.mkdir(parents=True)
        base=self.root/fresh.FRESH_ROOT
        base.parent.mkdir(parents=True,exist_ok=True)
        base.symlink_to(target,target_is_directory=True)
        with self.assertRaises(fresh.Refused):fresh.directory(self.wg)

    def test_coverage_function_is_actual_intersection(self):
        for wg in range(1,6):
            path=PROJECT/f'scripts/tsg/RAN/email/RAN{wg}/phase-3/validation/01_validate_hard_anchor_cq.py'
            module=ast.parse(path.read_text())
            functions=[node for node in module.body if isinstance(node,ast.FunctionDef) and node.name=='measure_section_coverage']
            rows=[{'spec':'38.211','sn':'4.1'},{'spec':'38.211','sn':'4.1'},{'spec':'38.211','sn':'4.2'},{'spec':None,'sn':'x'}]
            class Session:
                def __init__(self, **kwargs):
                    self.kwargs = kwargs
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def run(self,*args):return rows
            ns={'READ_ACCESS': 'READ', 'TS_SECTIONS_COLL':'fixture','scroll_points':lambda *args:iter([(1,{'specNumber':'38.211','sectionNumber':'4.1'}),(2,{'specNumber':'other','sectionNumber':'x'})])}
            exec(compile(ast.Module(body=functions,type_ignores=[]),str(path),'exec'),ns)
            cov=ns['measure_section_coverage'](None,SimpleNamespace(session=Session))
            self.assertEqual(cov,{'embedded':1,'kg_pairs':3,'gap':2,'pct':33.3,'frac':'1/3','pct_str':'33.3'})


class ProbeLifecycleTests(unittest.TestCase):
    def _check_actual_probe_population(self, wg):
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/verification/cr_channel_s1_probe.py'
        spec = importlib.util.spec_from_file_location(f'ran{wg}_actual_probe_boundaries', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        driver = MagicMock()
        targets = [{'cid': 'c1', 'tn': f'R{wg}-123456'}, {'cid': 'c2', 'tn': f'R{wg}-654321'}]

        def query(text):
            if 'AS groups' in text:
                return SimpleNamespace(single=lambda: {'groups': 0, 'nodes': None})
            if 'AS p,' in text:
                return [{'p': f'R{wg}-', 'n': 1}]
            if 'DISTINCT toUpper(c.tdocNumber) AS tn' in text:
                return [{'tn': f'R{wg}-123456'}]
            if 'a.context_chunk_id AS cid' in text:
                return targets
            return SimpleNamespace(single=lambda: {'n': 0 if 'IS NULL' in text else 1})

        driver.session.return_value.__enter__.return_value.run.side_effect = query
        baseline = [{'id': i, 'payload': {'chunkId': f'c{i}', 'messageId': f'm{i}',
                     'bracketIds': [f'R{wg}-123456']}} for i in (1, 2)]
        pages = []
        responses = []

        def urlopen(request, timeout):
            self.assertEqual(timeout, 60)
            value = {'count': 2} if request.full_url.endswith('/count') else pages.pop(0)
            response = io.BytesIO(json.dumps({'result': value}).encode())
            responses.append(response)
            return response

        with patch.object(module.GraphDatabase, 'driver', return_value=driver), \
                patch.object(module.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                patch.object(module.urllib.request, 'urlopen', side_effect=urlopen):
            for failure in (None, 'empty-middle', 'duplicate', 'partial', 'bracket-type', 'ambiguous', None):
                points = deepcopy(baseline)
                targets[:] = [{'cid': 'c1', 'tn': f'R{wg}-123456'}, {'cid': 'c2', 'tn': f'R{wg}-654321'}]
                if failure == 'duplicate':
                    points[1]['payload']['chunkId'] = 'c1'
                if failure == 'bracket-type':
                    points[1]['payload']['bracketIds'] = False
                if failure == 'ambiguous':
                    targets.append({'cid': 'c1', 'tn': f'R{wg}-654321'})
                pages[:] = [{'points': points[:1] if failure == 'partial' else points,
                             'next_page_offset': None}]
                if failure == 'empty-middle':
                    pages.insert(0, {'points': [], 'next_page_offset': 9})
                output = io.StringIO()
                before = driver.close.call_count
                with redirect_stdout(output):
                    if failure not in (None, 'empty-middle'):
                        with self.assertRaises(ValueError):
                            module.main()
                        self.assertEqual(output.getvalue(), '')
                    else:
                        module.main()
                        result = json.loads(output.getvalue())
                        self.assertEqual(result['cr_agree_tdoc'], {'agree': 1, 'total': 2})
                        self.assertEqual(result['chunks_scanned'], 2)
                self.assertEqual(driver.close.call_count, before + 1)
                driver.session.assert_called_with(default_access_mode=module.READ_ACCESS)
            self.assertTrue(all(response.closed for response in responses))

    def test_other_workgroups_actual_probe_check_complete_population_and_ambiguous_targets(self):
        for wg in (1, 2, 3):
            with self.subTest(wg=wg):
                self._check_actual_probe_population(wg)

    def test_ran4_actual_probe_checks_complete_population_and_ambiguous_targets(self):
        self._check_actual_probe_population(4)

    def test_ran5_actual_probe_checks_complete_population_and_ambiguous_targets(self):
        self._check_actual_probe_population(5)

    def _check_actual_probe_faults(self, wg):
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/verification/cr_channel_s1_probe.py'
        spec = importlib.util.spec_from_file_location(f'ran{wg}_probe_faults', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        state = {'fault': None, 'exception': OSError, 'count_calls': 0}
        driver = MagicMock()
        responses = []

        def fail(stage):
            if state['fault'] == stage:
                raise state['exception']('synthetic ' + stage)

        def session(**kwargs):
            self.assertEqual(kwargs, {'default_access_mode': module.READ_ACCESS})
            fail('session')
            return driver.session_context

        def query(text):
            fail('query')
            if 'AS groups' in text:
                return SimpleNamespace(single=lambda: {'groups': 0, 'nodes': None})
            if 'AS p,' in text:
                return [{'p': f'R{wg}-', 'n': 1}]
            if 'DISTINCT toUpper(c.tdocNumber) AS tn' in text:
                return [{'tn': f'R{wg}-123456'}]
            if 'a.context_chunk_id AS cid' in text:
                return [{'cid': 'c1', 'tn': f'R{wg}-123456'}]
            return SimpleNamespace(single=lambda: {'n': 0 if 'IS NULL' in text else 1})

        driver.session.side_effect = session
        driver.session_context.__enter__.return_value.run.side_effect = query

        def urlopen(request, timeout):
            operation = request.full_url.rsplit('/', 1)[-1]
            fail(operation)
            if operation == 'count':
                state['count_calls'] += 1
                value = {'count': (True if state['fault'] == 'bool-count' else
                                  2 if state['fault'] == 'drift' and state['count_calls'] == 2 else 1)}
            else:
                payload = {'chunkId': 'c1', 'messageId': 'm1', 'bracketIds': [f'R{wg}-123456']}
                point = {'id': 1, 'payload': payload}
                if state['fault'] == 'bool-id':
                    point['id'] = True
                if state['fault'] == 'empty-id':
                    point['id'] = ''
                if state['fault'] == 'null-payload':
                    point['payload'] = None
                value = {'points': [point], 'next_page_offset': None}
                if state['fault'] == 'cycle':
                    value = {'points': [], 'next_page_offset': 9}
            response = io.BytesIO(json.dumps({'result': value}).encode())
            responses.append(response)
            return response

        def run(fault, exception=OSError):
            state.update(fault=fault, exception=exception, count_calls=0)
            output = io.StringIO()
            closes = driver.close.call_count
            with redirect_stdout(output):
                if fault:
                    expected = exception if fault in ('session', 'query', 'count', 'scroll') else ValueError
                    with self.assertRaises(expected):
                        module.main()
                    self.assertEqual(output.getvalue(), '')
                else:
                    module.main()
                    result = json.loads(output.getvalue())
                    self.assertEqual(result['cr_agree_tdoc'], {'agree': 1, 'total': 1})
                    self.assertEqual(result['pairs_chunk_cr'], 1)
            self.assertEqual(driver.close.call_count, closes + 1)

        with patch.object(module.GraphDatabase, 'driver', return_value=driver), \
                patch.object(module.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                patch.object(module.urllib.request, 'urlopen', side_effect=urlopen):
            run(None)
            for fault in ('session', 'query', 'count', 'scroll'):
                for exception in (OSError, KeyboardInterrupt):
                    run(fault, exception)
                    run(None)
            for fault in ('bool-count', 'drift', 'bool-id', 'empty-id', 'null-payload', 'cycle'):
                run(fault)
                run(None)
            self.assertTrue(all(response.closed for response in responses))

    def test_ran5_actual_probe_faults_preserve_stdout_close_and_retry(self):
        self._check_actual_probe_faults(5)

    def test_other_workgroup_actual_probe_faults_preserve_stdout_close_and_retry(self):
        for wg in (1, 2, 3, 4):
            with self.subTest(wg=wg):
                self._check_actual_probe_faults(wg)

    def test_import_is_read_only_and_query_error_closes_driver(self):
        for wg in range(1, 6):
            path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/verification/cr_channel_s1_probe.py'
            spec = importlib.util.spec_from_file_location(f'isolated_cr_probe_{wg}', path)
            module = importlib.util.module_from_spec(spec)
            with patch('neo4j.GraphDatabase.driver') as constructor, \
                 patch('urllib.request.urlopen') as network, patch('dotenv.load_dotenv') as env:
                spec.loader.exec_module(module)
                constructor.assert_not_called()
                network.assert_not_called()
                env.assert_not_called()
                driver = MagicMock()
                driver.session.return_value.__enter__.return_value.run.side_effect = RuntimeError('synthetic query failure')
                constructor.return_value = driver
                with patch.object(module.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                     self.assertRaisesRegex(RuntimeError, 'synthetic query failure'):
                    module.main()
                driver.close.assert_called_once()
                network.assert_not_called()


class DeterministicLimitTests(unittest.TestCase):
    generator = '03_generate_deterministic_anchors.py'

    def load_functions(self, wg, root):
        # 실제 run/main 본문을 실행한다. 접속 설정 모듈 import 대신 모형만 주입한다.
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/neo4j/{self.generator}'
        tree = ast.parse(path.read_text())
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in ('run', 'main')]
        stats = root / 'stats.json'
        stats.write_text(json.dumps({'cr_agree_tdoc': {'agree': 1, 'total': 2},
            'chunks_scanned': 3, 'complete': True,
            **{key: {'agree': 0, 'total': 0} for key in (
                'meeting_agree_tdoc', 'agenda_agree_tdoc', 'meeting_agree_resolution')}}))
        qc = MagicMock()
        qc.count.return_value.count = 3
        qc.scroll.return_value = ([SimpleNamespace(id=i, payload={
            'chunkId': f'c{i}', 'messageId': f'm{i}'}) for i in range(3)], None)
        driver = MagicMock()
        driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 0}
        ns = {'json': json, 'time': time, 'sys': sys, 'argparse': argparse, 'closing': closing,
              'S3_STATS': stats, 'PROBE_STATS': stats, 'write_json_atomic': write_json_atomic,
              'OUT_PATH': root / 'result.json', 'BATCH': 4000,
              'RX_TDOC': re.compile(r'^R[1-5]-\d{6,7}$', re.I),
              'QdrantClient': MagicMock(return_value=qc),
              'GraphDatabase': SimpleNamespace(driver=MagicMock(return_value=driver)),
              'preload': MagicMock(return_value=({}, {}, 0) if self.generator.startswith('04')
                                    else ({}, set(), set())),
              's3': SimpleNamespace(EMAIL_COLL='fixture', NEO4J_URI='fixture',
                                    NEO4J_AUTH=('fixture', 'fixture'),
                                    extract_subject_agendas=lambda _: set(),
                                    EmailPointScan=EmailPointScan, write_json_atomic=write_json_atomic)}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), ns)
        return ns, qc, driver

    def test_nonpositive_limits_rejected_before_input_or_services(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                ns, qc, driver = self.load_functions(wg, Path(td))
                ns['S3_STATS'].unlink()
                for limit in (0, -1):
                    with self.assertRaises(ValueError):
                        ns['run'](limit)
                    with patch.object(sys, 'argv', ['fixture', '--limit', str(limit)]), \
                            redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                        ns['main']()
                    self.assertEqual(result.exception.code, 2)
                ns['QdrantClient'].assert_not_called()
                ns['GraphDatabase'].driver.assert_not_called()

    def test_smoke_limit_is_exact_and_preserves_full_run_record(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                ns, qc, driver = self.load_functions(wg, Path(td))
                ns['OUT_PATH'].write_text('previous full run')
                with redirect_stdout(io.StringIO()):
                    ns['run'](1)
                self.assertEqual(qc.scroll.call_args.kwargs['limit'], 1)
                result = json.loads(Path(td, 'result.smoke.json').read_text())
                self.assertEqual(result['chunks_scanned'], 1)
                self.assertEqual(ns['OUT_PATH'].read_text(), 'previous full run')
                driver.close.assert_called_once()

    def test_preload_and_scroll_errors_close_driver(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                for failure in ('preload', 'scroll'):
                    ns, qc, driver = self.load_functions(wg, Path(td))
                    ns['OUT_PATH'].write_text('previous full run')
                    target = ns['preload'] if failure == 'preload' else qc.scroll
                    target.side_effect = RuntimeError('synthetic service failure')
                    with redirect_stdout(io.StringIO()), self.assertRaisesRegex(
                            RuntimeError, 'synthetic service failure'):
                        ns['run'](1)
                    driver.close.assert_called_once()
                    self.assertEqual(ns['OUT_PATH'].read_text(), 'previous full run')


    def test_all_workgroups_reject_incomplete_or_ambiguous_scans_before_publishing(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                for failure in ('duplicate-id', 'duplicate-chunk', 'missing-message',
                                'null-payload', 'partial-nonciting', 'cycle', 'drift'):
                    ns, qc, driver = self.load_functions(wg, Path(td))
                    points = deepcopy(qc.scroll.return_value[0])
                    ns['flush'] = MagicMock()
                    if failure == 'duplicate-id':
                        points[1].id = points[0].id
                    elif failure == 'duplicate-chunk':
                        points[1].payload['chunkId'] = points[0].payload['chunkId']
                    elif failure == 'missing-message':
                        points[1].payload.pop('messageId')
                    elif failure == 'null-payload':
                        points[1].payload = None
                    elif failure == 'partial-nonciting':
                        points.pop()
                    elif failure == 'cycle':
                        qc.scroll.side_effect = [([], 9), ([], 9)]
                    elif failure == 'drift':
                        qc.count.side_effect = [SimpleNamespace(count=3), SimpleNamespace(count=4)]
                    if failure != 'cycle':
                        qc.scroll.return_value = (points, None)
                    ns['OUT_PATH'].write_bytes(b'previous full run')
                    with self.subTest(wg=wg, failure=failure), redirect_stdout(io.StringIO()), \
                            self.assertRaises(ValueError):
                        ns['run'](None)
                    self.assertEqual(ns['OUT_PATH'].read_bytes(), b'previous full run')
                    ns['flush'].assert_not_called()
                    driver.close.assert_called_once()
                    qc.close.assert_called_once()
                    if failure == 'cycle':
                        self.assertEqual(qc.scroll.call_count, 2)

    def test_all_workgroups_accept_empty_middle_page_and_check_exact_population(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                ns, qc, driver = self.load_functions(wg, Path(td))
                points = deepcopy(qc.scroll.return_value[0])
                if self.generator.startswith('04'):
                    # 마지막 비인용 청크도 전량 스캔의 모집단에 포함한다.
                    for point, number in zip(points, ('123456', '654321')):
                        point.payload['bracketIds'] = [f'R{wg}-{number}']
                    ns['preload'].return_value = (
                        {f'R{wg}-{number}': f'R{wg}-{number}' for number in ('123456', '654321')},
                        {'c0': f'R{wg}-123456', 'c1': f'R{wg}-999999'}, 0)
                ns['flush'] = MagicMock()
                qc.scroll.side_effect = [([], 9), (points, None)]
                with self.subTest(wg=wg), redirect_stdout(io.StringIO()):
                    ns['run'](None)
                    self.assertEqual(json.loads(ns['OUT_PATH'].read_text())['chunks_scanned'], 3)
                    self.assertEqual(qc.scroll.call_count, 2)
                    self.assertEqual(qc.count.call_count, 2)
                    for call in qc.count.call_args_list:
                        self.assertEqual(call.kwargs, {'exact': True})
                    driver.close.assert_called_once()
                    qc.close.assert_called_once()

    def test_all_workgroups_reject_invalid_population_before_graph_connection(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                for count in (True, -1, 3.0):
                    ns, qc, driver = self.load_functions(wg, Path(td))
                    qc.count.return_value.count = count
                    with self.subTest(wg=wg, count=count), redirect_stdout(io.StringIO()):
                        with self.assertRaises(ValueError):
                            ns['run'](None)
                        ns['GraphDatabase'].driver.assert_not_called()
                        qc.close.assert_called_once()

    def test_reviewed_agreement_counts_preserve_rates_and_reject_corruption(self):
        if self.generator != '03_generate_deterministic_anchors.py':
            self.skipTest('deterministic agreement contract')
        with tempfile.TemporaryDirectory() as td:
            for wg in (1, 2, 3, 4, 5):
                for key in ('meeting_agree_tdoc', 'agenda_agree_tdoc', 'meeting_agree_resolution'):
                    for agree, total in ((-1, 2), (3, 2), (1, -1), (True, 2),
                                         (float('nan'), 2), (float('inf'), 2),
                                         ('1', 2), (1, None), (1, 2.0)):
                        ns, qc, driver = self.load_functions(wg, Path(td))
                        stats = json.loads(ns['S3_STATS'].read_text())
                        stats[key] = {'agree': agree, 'total': total}
                        ns['S3_STATS'].write_text(json.dumps(stats))
                        ns['OUT_PATH'].write_bytes(b'previous full run')
                        with self.subTest(wg=wg, key=key, agree=agree, total=total), self.assertRaises(ValueError):
                            ns['run'](None)
                        ns['QdrantClient'].assert_not_called()
                        ns['GraphDatabase'].driver.assert_not_called()
                        self.assertEqual(ns['OUT_PATH'].read_bytes(), b'previous full run')
                for agree, total, expected in ((1, 2, .5), (2, 2, .9999), (0, 0, None)):
                    ns, qc, driver = self.load_functions(wg, Path(td))
                    stats = json.loads(ns['S3_STATS'].read_text())
                    for key in ('meeting_agree_tdoc', 'agenda_agree_tdoc', 'meeting_agree_resolution'):
                        stats[key] = {'agree': agree, 'total': total}
                    ns['S3_STATS'].write_text(json.dumps(stats))
                    with redirect_stdout(io.StringIO()):
                        ns['run'](None)
                    first = json.loads(ns['OUT_PATH'].read_text())
                    self.assertEqual(first['relevance_basis']['meeting']['rate'], expected)
                    self.assertEqual(first['relevance_basis']['agenda']['rate'], expected)
                    with redirect_stdout(io.StringIO()):
                        ns['run'](None)
                    second = json.loads(ns['OUT_PATH'].read_text())
                    for field in ('relevance_basis', 'supported_channels', 'unsupported_channels', 'written'):
                        self.assertEqual(first[field], second[field])
                    self.assertEqual(qc.close.call_count, 2)
                    self.assertEqual(driver.close.call_count, 2)


    def test_ran5_actual_deterministic_preload_flush_and_retry(self):
        if self.generator != '03_generate_deterministic_anchors.py':
            self.skipTest('deterministic channel contract')
        from contextlib import ExitStack
        from common import atomic_io, credentials
        path = PROJECT / 'scripts/tsg/RAN/email/RAN5/phase-3/neo4j/03_generate_deterministic_anchors.py'
        spec = importlib.util.spec_from_file_location('ran5_actual_deterministic', path)
        module = importlib.util.module_from_spec(spec)
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            spec.loader.exec_module(module)
        points = [SimpleNamespace(id=i, payload=dict(chunkId=f'c{i}', messageId=f'm{i}',
            meetingAnchors=[key], subject='AI 4.1 AI 9.9'))
            for i, key in enumerate(('99', '100', '101'))]
        mode = dict(stage=None, error=OSError)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stats, output = root / 'stats.json', root / 'result.json'
            stats.write_text(json.dumps(dict(chunks_scanned=3, complete=True,
                **{key: dict(agree=1, total=2) for key in (
                    'meeting_agree_tdoc', 'agenda_agree_tdoc', 'meeting_agree_resolution')})))
            def run(limit=None):
                qc, driver = MagicMock(), MagicMock()
                submitted = []
                qc.count.return_value.count = 3
                qc.scroll.return_value = (deepcopy(points), None)
                def fail(stage):
                    if mode['stage'] == stage: raise mode['error']('synthetic ' + stage)
                def query(statement, **parameters):
                    fail('query')
                    if 'workingGroup' in statement:
                        return SimpleNamespace(single=lambda: dict(n=int(mode['stage'] == 'ep1')))
                    if 'RETURN m.id' in statement:
                        return [dict(id='m99', canon='RAN5#99'), dict(id='m100a', canon='RAN5#100'),
                                dict(id='m100b', canon='RAN5#100')]
                    if 'RETURN a.meetingNumber' in statement:
                        return [dict(mn='99', an='4.1')]
                    if statement.startswith('UNWIND'):
                        fail('meeting' if statement == module.CY_MEETING else 'agenda')
                        submitted.append((statement, parameters['rows'], parameters['rel']))
                        return SimpleNamespace(single=lambda: dict(n=len(parameters['rows'])))
                    self.assertIn('MATCH (:EmailMessage)-[r:ANCHORS]', statement)
                    return SimpleNamespace(single=lambda: dict(n=1))
                def session(**options):
                    fail('session')
                    current = MagicMock()
                    current.__enter__.return_value = current
                    current.run.side_effect = query
                    return current
                driver.session.side_effect = session
                qc.count.side_effect = lambda *a, **kw: (fail('count') or SimpleNamespace(count=3))
                qc.scroll.side_effect = lambda *a, **kw: (fail('scroll') or (deepcopy(points), None))
                with ExitStack() as stack:
                    for key, value in dict(S3_STATS=stats, OUT_PATH=output, BATCH=1).items():
                        stack.enter_context(patch.object(module, key, value))
                    stack.enter_context(patch.object(module, 'QdrantClient', return_value=qc))
                    stack.enter_context(patch.object(module.GraphDatabase, 'driver',
                        side_effect=lambda *a, **kw: (fail('connect') or driver)))
                    if mode['stage'] in ('fsync', 'replace'):
                        stack.enter_context(patch.object(atomic_io.os, mode['stage'],
                            side_effect=mode['error']('synthetic publication')))
                    stack.enter_context(patch.object(sys, 'argv', ['fixture'] +
                        (['--limit', str(limit)] if limit is not None else [])))
                    try:
                        with redirect_stdout(io.StringIO()): module.main()
                    finally:
                        qc.close.assert_called_once()
                        if mode['stage'] not in ('count', 'connect'): driver.close.assert_called_once()
                self.assertEqual(driver.session.call_args_list[0].kwargs,
                                 dict(default_access_mode=module.READ_ACCESS))
                return json.loads((root / ('result.smoke.json' if limit else 'result.json')).read_text()), submitted
            first, submitted = run()
            self.assertEqual(first['written'], dict(meeting=1, agenda=1))
            self.assertEqual(first['ambiguous_canonical_dropped'], 1)
            self.assertEqual(first['meeting_key_no_node'], 1)
            self.assertEqual(first['agenda_pair_no_node'], 1)
            self.assertTrue(all(rel == .5 for _, _, rel in submitted))
            normal = output.read_bytes()
            smoke, _ = run(1)
            self.assertEqual(smoke['chunks_scanned'], 1)
            self.assertEqual(output.read_bytes(), normal)
            for stage in ('count', 'connect', 'session', 'query', 'scroll', 'meeting', 'agenda', 'fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    mode.update(stage=stage, error=error)
                    with self.subTest(stage=stage, error=error), self.assertRaises(error): run()
                    self.assertEqual(output.read_bytes(), normal)
                    self.assertFalse(list(root.glob('.*.tmp')))
                    mode['stage'] = None
                    report, retried = run()
                    for value in (report, first):
                        value.pop('run_ts', None); value.pop('elapsed_sec', None)
                    self.assertEqual(report, first)
                    self.assertEqual(retried, submitted)
                    normal = output.read_bytes()
            mode['stage'] = 'ep1'
            with self.assertRaises(SystemExit): run()
            self.assertEqual(output.read_bytes(), normal)
            mode['stage'] = None
            original = deepcopy(points)
            for field, value in (('chunkId', True), ('messageId', ''),
                    ('meetingAnchors', '99'), ('meetingAnchors', [1]), ('subject', 1)):
                points[:] = deepcopy(original)
                points[0].payload[field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError): run()
                self.assertEqual(output.read_bytes(), normal)
            for malformed in (original[:2], [original[0], original[0], original[2]]):
                points[:] = deepcopy(malformed)
                with self.assertRaises(ValueError): run()
                self.assertEqual(output.read_bytes(), normal)
            points[:] = original
            self.assertEqual(run()[1], submitted)


class CrLimitTests(DeterministicLimitTests):
    generator = '04_generate_cr_anchors.py'

    def test_ran5_actual_cr_preload_preservation_drift_and_retry(self):
        from contextlib import ExitStack
        from common import atomic_io, credentials
        path = PROJECT / 'scripts/tsg/RAN/email/RAN5/phase-3/neo4j/04_generate_cr_anchors.py'
        spec = importlib.util.spec_from_file_location('ran5_actual_cr_channels', path)
        module = importlib.util.module_from_spec(spec)
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            spec.loader.exec_module(module)
        points = [SimpleNamespace(id=i, payload=dict(chunkId=f'c{i}', messageId=f'm{i}',
            bracketIds=[f'R5-12345{6+i}', f'r5-12345{6+i}'])) for i in range(2)]
        original_points = deepcopy(points)
        protected = dict(channel='tdoc', score=.8)
        edges = {('c0', 'r5-123456'): deepcopy(protected)}
        mode = dict(stage=None, error=OSError)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            basis, output = root / 'probe.json', root / 'result.json'
            basis.write_text(json.dumps(dict(cr_agree_tdoc=dict(agree=1, total=2))))
            def run(limit=None):
                qc, driver = MagicMock(), MagicMock()
                flushed = []
                def fail(stage):
                    if mode['stage'] == stage: raise mode['error']('synthetic ' + stage)
                def result(**row):
                    return SimpleNamespace(single=lambda: row, consume=lambda: None)
                def query(statement, **parameters):
                    fail('query')
                    if statement.startswith('CREATE INDEX') or statement.startswith('CALL db.await'):
                        fail('index')
                        return result()
                    if 'tdocNumber IS NULL' in statement: return result(n=int(mode['stage'] == 'null_fk'))
                    if 'WHERE NOT (' in statement: return result(n=int(mode['stage'] == 'ep1'))
                    if 'AS up' in statement:
                        rows = [dict(up='R5-123456', stored='r5-123456'),
                                dict(up='R5-123457', stored='R5-123457'), dict(up='R5S123', stored='R5S123')]
                        if mode['stage'] == 'duplicate_join': rows.append(rows[0])
                        return rows
                    if 'AS cid' in statement:
                        rows = [dict(cid='c0', tn='R5-123456'), dict(cid='c1', tn='R5-999999')]
                        if mode['stage'] == 'ambiguous_top1': rows.append(dict(cid='c0', tn='R5-123457'))
                        return rows
                    if statement.startswith('UNWIND'):
                        fail('write')
                        self.assertIn('ON CREATE SET', statement)
                        n_cr = n_tdoc = 0
                        for row in parameters['rows']:
                            key = (row['cid'], row['uri'])
                            edges.setdefault(key, dict(channel='cr', score=parameters['rel']))
                            n_cr += edges[key]['channel'] == 'cr'
                            n_tdoc += edges[key]['channel'] == 'tdoc'
                        flushed.extend(parameters['rows'])
                        return result(n_total=len(parameters['rows']), n_cr=n_cr, n_tdoc_preserved=n_tdoc)
                    self.assertIn('MATCH (:EmailMessage)-[r:ANCHORS]', statement)
                    return result(n=sum(edge['channel'] == 'cr' for edge in edges.values()))
                def session(**options):
                    fail('session')
                    current = MagicMock()
                    current.__enter__.return_value = current
                    current.run.side_effect = query
                    return current
                driver.session.side_effect = session
                qc.count.side_effect = lambda *a, **kw: (fail('count') or SimpleNamespace(count=2))
                qc.scroll.side_effect = lambda *a, **kw: (fail('scroll') or (deepcopy(points), None))
                with ExitStack() as stack:
                    for key, value in dict(PROBE_STATS=basis, OUT_PATH=output, BATCH=1).items():
                        stack.enter_context(patch.object(module, key, value))
                    stack.enter_context(patch.object(module, 'QdrantClient', return_value=qc))
                    stack.enter_context(patch.object(module.GraphDatabase, 'driver',
                        side_effect=lambda *a, **kw: (fail('connect') or driver)))
                    if mode['stage'] in ('fsync', 'replace'):
                        stack.enter_context(patch.object(atomic_io.os, mode['stage'],
                            side_effect=mode['error']('synthetic publication')))
                    stack.enter_context(patch.object(sys, 'argv', ['fixture'] +
                        (['--limit', str(limit)] if limit else [])))
                    try:
                        with redirect_stdout(io.StringIO()): module.main()
                    finally:
                        qc.close.assert_called_once()
                        if mode['stage'] not in ('count', 'connect'): driver.close.assert_called_once()
                return json.loads((root / ('result.smoke.json' if limit else 'result.json')).read_text()), flushed
            first, expected_rows = run()
            self.assertEqual(first['relevance_basis']['cr']['recount'], dict(agree=1, total=2))
            self.assertEqual((first['submitted'], first['written_cr'], first['tdoc_preserved']), (2, 1, 1))
            self.assertEqual(first['created_new'], 1)
            self.assertEqual(edges[('c0', 'r5-123456')], protected)
            self.assertEqual(run()[0]['created_new'], 0)
            normal = output.read_bytes()
            self.assertEqual(run(1)[0]['chunks_scanned'], 1)
            self.assertEqual(output.read_bytes(), normal)
            for stage in ('count', 'connect', 'session', 'query', 'index', 'scroll', 'write', 'fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    mode.update(stage=stage, error=error)
                    with self.subTest(stage=stage, error=error), self.assertRaises(error): run()
                    self.assertEqual(output.read_bytes(), normal)
                    self.assertFalse(list(root.glob('.*.tmp')))
                    self.assertEqual(edges[('c0', 'r5-123456')], protected)
                    mode['stage'] = None
                    report, rows = run()
                    self.assertEqual(rows, expected_rows)
                    self.assertEqual(report['created_new'], 0)
                    self.assertEqual(report['relevance_basis'], first['relevance_basis'])
                    normal = output.read_bytes()
            for stage, error in (('null_fk', SystemExit), ('ep1', SystemExit),
                    ('duplicate_join', SystemExit), ('ambiguous_top1', ValueError)):
                mode['stage'] = stage
                with self.subTest(stage=stage), self.assertRaises(error): run()
                self.assertEqual(output.read_bytes(), normal)
            mode['stage'] = None
            basis.write_text(json.dumps(dict(cr_agree_tdoc=dict(agree=1, total=3))))
            with self.assertRaises(SystemExit): run()
            self.assertEqual(output.read_bytes(), normal)
            basis.write_text(json.dumps(dict(cr_agree_tdoc=dict(agree=1, total=2))))
            for field, value in (('chunkId', True), ('messageId', ''), ('bracketIds', [1])):
                points[:] = deepcopy(original_points)
                points[0].payload[field] = value
                with self.subTest(field=field), self.assertRaises(ValueError): run()
                self.assertEqual(output.read_bytes(), normal)
            for malformed in (original_points[:1], [original_points[0], original_points[0]]):
                points[:] = deepcopy(malformed)
                with self.assertRaises(ValueError): run()
                self.assertEqual(output.read_bytes(), normal)
            points[:] = original_points
            self.assertEqual(run()[1], expected_rows)
            self.assertEqual(edges[('c0', 'r5-123456')], protected)

    def test_reviewed_probe_counts_reject_invalid_evidence_before_connection(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in (3, 4, 5):
                for agree, total in ((True, 2), (1, True), (1, 0), (-1, 2),
                                     (3, 2), (1, 2.0), (float('nan'), 2),
                                     (1, float('inf')), ('1', 2)):
                    ns, qc, driver = self.load_functions(wg, Path(td))
                    ns['PROBE_STATS'].write_text(json.dumps({'cr_agree_tdoc': {
                        'agree': agree, 'total': total}}))
                    with self.subTest(wg=wg, agree=agree, total=total), self.assertRaises(ValueError):
                        ns['run'](None)
                    ns['QdrantClient'].assert_not_called()
                    ns['GraphDatabase'].driver.assert_not_called()

    def test_full_run_drift_closes_driver_without_publishing(self):
        with tempfile.TemporaryDirectory() as td:
            for wg in range(1, 6):
                ns, qc, driver = self.load_functions(wg, Path(td))
                ns['OUT_PATH'].write_text('previous full run')
                with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    ns['run'](None)
                driver.close.assert_called_once()
                self.assertEqual(ns['OUT_PATH'].read_text(), 'previous full run')


class SemanticLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from common import credentials
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/neo4j/01_generate_hard_anchors.py'
                spec = importlib.util.spec_from_file_location(f'semantic_limit_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

        auth_patch = patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture'))
        auth_patch.start()
        cls.addClassCleanup(auth_patch.stop)

    def test_tdoc_prefix_and_anchor_policy_remain_local_to_each_wg(self):
        references = [f'R{wg}-123456' for wg in range(1, 6)]
        writers = []
        for wg, module in enumerate(self.modules, 1):
            with self.subTest(wg=wg):
                self.assertEqual(module.extract_bracket_tdocs(references),
                                 frozenset({f'R{wg}-123456'}))
                driver = MagicMock()
                writer = module.AnchorWriter(driver, 'synthetic-run')
                writers.append(writer)
                for value in (True, '0.8', float('nan'), float('inf')):
                    with self.assertRaises(SystemExit):
                        writer.add('tdoc', dict(mid='m', uri=references[wg-1], cid='c',
                            score=value, ch='tdoc'))
                driver.session.assert_not_called()
                self.assertEqual(writer.submitted['tdoc'], 0)
        first, second = self.modules[:2]
        self.assertIsNot(first.CYPHER, second.CYPHER)
        with patch.object(first, 'SOURCE_TIER', 'official'):
            with self.assertRaises(SystemExit):
                writers[0].add('tdoc', dict(mid='m', uri=references[0], cid='c', score=.8, ch='tdoc'))
            writers[1].add('tdoc', dict(mid='m', uri=references[1], cid='c', score=.8, ch='tdoc'))
        self.assertEqual(writers[0].submitted['tdoc'], 0)
        self.assertEqual(writers[1].submitted['tdoc'], 1)

    def test_invalid_limits_and_page_sizes_never_connect(self):
        for module in self.modules:
            with patch.object(module, 'QdrantClient') as qc, patch.object(module.GraphDatabase, 'driver') as driver:
                for limit, page_size in ((0, 1), (-1, 1), (None, 0), (None, -1)):
                    with self.assertRaises(ValueError):
                        module.run(limit, page_size)
                for flag in ('--limit', '--page-size'):
                    for value in ('0', '-1'):
                        with patch.object(sys, 'argv', ['fixture', flag, value]), \
                                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                            module.main()
                        self.assertEqual(result.exception.code, 2)
                qc.assert_not_called()
                driver.assert_not_called()

    def test_partial_limit_and_full_completion_write_separate_records(self):
        with tempfile.TemporaryDirectory() as td:
            for module in self.modules:
                for limit, expected, complete in ((1, 1, False), (None, 3, True), (5, 3, True)):
                    qc, driver = MagicMock(), MagicMock()
                    qc.count.return_value.count = 3
                    # 상한보다 많은 응답에도 처리 건수와 complete 판정이 정확해야 한다.
                    qc.scroll.return_value = ([SimpleNamespace(id=i, vector=[1.0], payload={
                        'chunkId': f'c{i}', 'messageId': f'm{i}'}) for i in range(3)], None)
                    qc.query_batch_points.side_effect = lambda collection, requests: [
                        SimpleNamespace(points=[]) for _ in requests]
                    target = Path(td) / 'result.json'
                    target.write_text('previous full run')
                    with (patch.object(module, 'STATS_PATH', target),
                          patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver', return_value=driver),
                          patch.object(module, 'preload', return_value=(set(), {}, {}, set())),
                          redirect_stdout(io.StringIO())):
                        module.run(limit, 128)
                    report_path = target if complete else target.with_name('result.smoke.json')
                    report = json.loads(report_path.read_text())
                    self.assertEqual(report['chunks_scanned'], expected)
                    self.assertEqual(report['complete'], complete)
                    self.assertTrue(all(len(call.kwargs['requests']) == expected
                                        for call in qc.query_batch_points.call_args_list))
                    self.assertEqual(qc.scroll.call_args.kwargs['limit'], min(128, limit) if limit else 128)
                    if not complete:
                        self.assertEqual(target.read_text(), 'previous full run')
                    driver.close.assert_called_once()

    def test_preload_and_scroll_failure_closes_driver(self):
        for module in self.modules:
            for failure in ('preload', 'scroll'):
                qc, driver = MagicMock(), MagicMock()
                qc.count.return_value.count = 1
                preload = MagicMock(return_value=(set(), {}, {}, set()))
                target = preload if failure == 'preload' else qc.scroll
                target.side_effect = RuntimeError('synthetic semantic failure')
                with (patch.object(module, 'QdrantClient', return_value=qc),
                      patch.object(module.GraphDatabase, 'driver', return_value=driver),
                      patch.object(module, 'preload', preload), redirect_stdout(io.StringIO()),
                      self.assertRaisesRegex(RuntimeError, 'synthetic semantic failure')):
                    module.run(1, 1)
                driver.close.assert_called_once()


    def test_all_wg_scores_connection_and_publication_lifecycle(self):
        for module in self.modules:
            with self.subTest(module=module.__name__):
                self.check_semantic_lifecycle(module)

    def check_semantic_lifecycle(self, module):
        tdoc_number = "R" + module.EMAIL_COLL.split("_")[0][3:] + "-123456"
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'stats.json'
            for failure in (None, True, float('inf'), float('nan'), '0.8', 'connect', 'scroll', 'publish', None):
                target.write_text('previous complete record')
                qc, driver = MagicMock(), MagicMock()
                qc.count.return_value.count = 1
                qc.scroll.return_value = ([SimpleNamespace(id=1, vector=[1., 0.], payload={
                    'chunkId': 'c', 'messageId': 'm'})], None)
                if failure == 'scroll':
                    qc.scroll.side_effect = OSError('synthetic scroll')
                score = .8 if failure in (None, 'connect', 'scroll', 'publish') else failure
                def hits(collection, requests):
                    if collection == module.CHANNELS['tdoc'][0]:
                        payload = {'tdocNumber': tdoc_number}
                    elif collection == module.CHANNELS['resolution'][0]:
                        payload = {'resolutionId': 'r'}
                    else:
                        payload = {'specNumber': '38.211', 'sectionNumber': '4.1', 'specReleases': ['Rel-17']}
                    return [SimpleNamespace(points=[SimpleNamespace(id=1, score=score, payload=payload)]) for _ in requests]
                qc.query_batch_points.side_effect = hits
                driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                with (patch.object(module, 'STATS_PATH', target), patch.object(module, 'QdrantClient', return_value=qc),
                      patch.object(module.GraphDatabase, 'driver', return_value=driver,
                                   side_effect=OSError('synthetic connect') if failure == 'connect' else None),
                      patch.object(module, 'preload', return_value=({tdoc_number}, {}, {}, {'38.211-Rel-17-4.1'})),
                      patch('common.atomic_io.os.replace', wraps=os.replace) as replace,
                      redirect_stdout(io.StringIO())):
                    if failure == 'publish':
                        replace.side_effect = OSError('synthetic publish')
                    if failure is None:
                        module.run(None, 1)
                        report = json.loads(target.read_text())
                        self.assertTrue(report['complete'])
                        self.assertEqual(report['submitted'], {ch: 1 for ch in module.CHANNELS})
                    else:
                        with self.assertRaises(OSError if failure in ('connect', 'scroll', 'publish') else ValueError):
                            module.run(None, 1)
                        self.assertEqual(target.read_text(), 'previous complete record')
                    qc.close.assert_called_once()
                    self.assertEqual(driver.close.call_count, 0 if failure == 'connect' else 1)
                    self.assertFalse(list(Path(td).glob('.*.tmp')))


    def test_all_wg_semantic_full_scan_accepts_empty_middle_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            for module in self.modules:
                with self.subTest(module=module.__name__):
                    target = Path(directory) / (module.EMAIL_COLL + '.json')
                    qc, driver = MagicMock(), MagicMock()
                    qc.count.return_value.count = 2
                    points = [SimpleNamespace(id=i, vector=[1., 0.], payload={
                        'chunkId': f'c{i}', 'messageId': f'm{i}'}) for i in (1, 2)]
                    qc.scroll.side_effect = [(points[:1], 10), ([], 20), (points[1:], None)]
                    qc.query_batch_points.side_effect = lambda collection, requests: [
                        SimpleNamespace(points=[]) for _ in requests]
                    with (patch.object(module, 'STATS_PATH', target),
                          patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver', return_value=driver),
                          patch.object(module, 'preload', return_value=(set(), {}, {}, set())),
                          redirect_stdout(io.StringIO())):
                        module.run(None, 1)
                    report = json.loads(target.read_text())
                    self.assertTrue(report['complete'])
                    self.assertEqual(report['chunks_scanned'], 2)
                    self.assertEqual(qc.scroll.call_count, 3)
                    self.assertEqual(qc.count.call_count, 2)
                    for call in qc.count.call_args_list:
                        self.assertEqual(call.args, (module.EMAIL_COLL,))
                        self.assertEqual(call.kwargs, {'exact': True})
                    driver.close.assert_called_once()
                    qc.close.assert_called_once()

    def test_all_wg_semantic_corrupt_population_cannot_publish_success(self):
        with tempfile.TemporaryDirectory() as directory:
            for module in self.modules:
                for failure in ('duplicate-id', 'duplicate-chunk', 'missing-message',
                                'null-payload', 'early-end', 'offset-loop', 'count-drift'):
                    with self.subTest(module=module.__name__, failure=failure):
                        target = Path(directory) / (module.EMAIL_COLL + '.json')
                        target.write_bytes(b'previous complete record')
                        qc, driver = MagicMock(), MagicMock()
                        qc.count.return_value.count = 2
                        points = [SimpleNamespace(id=i, vector=[1., 0.], payload={
                            'chunkId': f'c{i}', 'messageId': f'm{i}'}) for i in (1, 2)]
                        if failure == 'duplicate-id':
                            points[1].id = points[0].id
                        elif failure == 'duplicate-chunk':
                            points[1].payload['chunkId'] = points[0].payload['chunkId']
                        elif failure == 'missing-message':
                            points[1].payload.pop('messageId')
                        elif failure == 'null-payload':
                            points[1].payload = None
                        elif failure == 'early-end':
                            points.pop()
                        elif failure == 'count-drift':
                            qc.count.side_effect = [SimpleNamespace(count=2), SimpleNamespace(count=3)]
                        if failure == 'offset-loop':
                            qc.scroll.side_effect = [([], 10), ([], 10)]
                        elif failure == 'duplicate-id':
                            # A duplicate across pages must not impersonate the missing second point.
                            qc.scroll.side_effect = [(points[:1], 10), (points[1:], None)]
                        else:
                            qc.scroll.return_value = (points, None)
                        qc.query_batch_points.side_effect = lambda collection, requests: [
                            SimpleNamespace(points=[]) for _ in requests]
                        with (patch.object(module, 'STATS_PATH', target),
                              patch.object(module, 'QdrantClient', return_value=qc),
                              patch.object(module.GraphDatabase, 'driver', return_value=driver),
                              patch.object(module, 'preload', return_value=(set(), {}, {}, set())),
                              redirect_stdout(io.StringIO()), self.assertRaises(ValueError)):
                            module.run(None, 1)
                        self.assertEqual(target.read_bytes(), b'previous complete record')
                        self.assertFalse(target.with_name(target.stem + '.smoke.json').exists())
                        driver.session.assert_not_called()
                        driver.close.assert_called_once()
                        qc.close.assert_called_once()
                        if failure == 'offset-loop':
                            self.assertEqual(qc.scroll.call_count, 2)

    def test_all_wg_semantic_invalid_initial_count_precedes_graph_connection(self):
        for module in self.modules:
            for count in (True, -1, None, 1.5, '2'):
                with self.subTest(module=module.__name__, count=count):
                    qc = MagicMock()
                    qc.count.return_value.count = count
                    with (patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver') as driver,
                          redirect_stdout(io.StringIO()), self.assertRaises(ValueError)):
                        module.run(None, 1)
                    driver.assert_not_called()
                    qc.scroll.assert_not_called()
                    qc.close.assert_called_once()

    def test_ran5_actual_preload_writer_interruptions_and_retry(self):
        module = self.modules[4]
        with tempfile.TemporaryDirectory() as name:
            target = Path(name) / 'stats.json'
            qc, driver = MagicMock(), MagicMock()
            session = driver.session.return_value.__enter__.return_value
            qc.count.return_value.count = 1
            qc.scroll.return_value = ([SimpleNamespace(id=1, vector=[1., 0.], payload={
                'chunkId': 'c', 'messageId': 'm', 'subject': 'AI 9.3 radio',
                'bracketIds': ['R5-123456'], 'meetingAnchors': ['100b-e']})], None)

            class Rows(list):
                def single(self):
                    return self[0]

            written = {}

            def query(cypher, **kwargs):
                if 'RETURN t.tdocNumber AS tn' in cypher:
                    return Rows([{'tn': 'R5-123456'}])
                if 'collect(m.canonicalMeetingNumber)' in cypher:
                    return Rows([{'rid': 'r', 'ms': ['RAN5#100b-e']}])
                if 'r.content AS c' in cypher:
                    return Rows([{'rid': 'r', 'c': 'radio'}])
                if 'RETURN x.sectionId AS sid' in cypher:
                    return Rows([{'sid': '38.211-Rel-17-4.1'}])
                if 'UNWIND $rows AS r' in cypher:
                    for row in kwargs['rows']:
                        written[(row['mid'], row['cid'], row['uri'])] = dict(row)
                    return Rows([{'n': len(kwargs['rows'])}])
                raise AssertionError('Unexpected synthetic query: ' + cypher)

            def hits(collection, requests):
                if collection == module.CHANNELS['tdoc'][0]:
                    payload = {'tdocNumber': 'R5-123456', 'meetingId': 'RAN5#100b-e',
                               'agendaItem': '9.3', 'title': 'radio'}
                elif collection == module.CHANNELS['resolution'][0]:
                    payload = {'resolutionId': 'r'}
                else:
                    payload = {'specNumber': '38.211', 'sectionNumber': '4.1',
                               'specReleases': ['Rel-17', 'Rel-18'], 'sectionTitle': 'radio'}
                return [SimpleNamespace(points=[SimpleNamespace(id=1, score=.8, payload=payload)]) for _ in requests]

            session.run.side_effect = query
            qc.query_batch_points.side_effect = hits

            def invoke():
                driver.reset_mock()
                qc.reset_mock()
                with patch.object(module, 'STATS_PATH', target), patch.object(module, 'QdrantClient', return_value=qc), \
                     patch.object(module.GraphDatabase, 'driver', return_value=driver), \
                     patch.object(module.time, 'time', return_value=0.), \
                     patch.object(sys, 'argv', ['semantic', '--page-size', '1']), redirect_stdout(io.StringIO()):
                    try:
                        module.main()
                    finally:
                        driver.close.assert_called_once()
                        qc.close.assert_called_once()
                self.assertEqual(driver.session.call_args_list[0].kwargs, {'default_access_mode': module.READ_ACCESS})
                return json.loads(target.read_text())

            report = invoke()
            self.assertEqual(report['submitted'], {ch: 1 for ch in module.CHANNELS})
            self.assertEqual(report['written'], report['submitted'])
            self.assertEqual(report['section_variant_no_kg'], 1)
            self.assertEqual(report['meeting_agree_tdoc'], {'agree': 1, 'total': 1})
            self.assertEqual(report['meeting_agree_resolution'], {'agree': 1, 'total': 1})
            self.assertEqual(report['agenda_agree_tdoc'], {'agree': 1, 'total': 1})
            expected = dict(written)
            normal = target.read_bytes()
            for stage in ('session', 'query', 'write', 'batch', 'count', 'driver_close', 'fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(stage=stage, error=error.__name__):
                        if stage in ('fsync', 'replace'):
                            with patch('common.atomic_io.os.' + stage, side_effect=error('publish')), self.assertRaises(error):
                                invoke()
                        else:
                            method = {'session': driver.session, 'query': session.run,
                                      'write': session.run, 'batch': qc.query_batch_points,
                                      'count': qc.count, 'driver_close': driver.close}[stage]
                            if stage == 'write':
                                def fail_write(cypher, **kwargs):
                                    if 'UNWIND $rows AS r' in cypher:
                                        raise error('synthetic write')
                                    return query(cypher, **kwargs)
                                method.side_effect = fail_write
                            elif stage == 'count':
                                # Initial population succeeds; final read fails after the graph opens.
                                method.side_effect = [SimpleNamespace(count=1), error('synthetic count')]
                            else:
                                method.side_effect = error('synthetic ' + stage)
                            try:
                                with self.assertRaises(error):
                                    invoke()
                            finally:
                                method.side_effect = {'query': query, 'write': query, 'batch': hits}.get(stage)
                        self.assertEqual(target.read_bytes(), normal)
                        self.assertFalse(list(Path(name).glob('.*.tmp')))
                        invoke()
                        self.assertEqual(written, expected)
                        # run_ts is an execution timestamp; compare the rest of the report.
                        actual = json.loads(target.read_text())
                        baseline = json.loads(normal)
                        actual.pop('run_ts'); baseline.pop('run_ts')
                        self.assertEqual(actual, baseline)
                        normal = target.read_bytes()



class ThetaLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from common import credentials
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/neo4j/02_derive_theta_prune.py'
                spec = importlib.util.spec_from_file_location(f'theta_lifecycle_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_gate_failure_and_service_error_close_without_overwriting_report(self):
        with tempfile.TemporaryDirectory() as td:
            for module in self.modules:
                for failure in ('gate', 'count', 'population'):
                    target, stats = Path(td) / 'result.json', Path(td) / 'stats.json'
                    target.write_text('previous complete record')
                    stats.write_text(json.dumps({'chunks_scanned': 2,
                        'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                        'written': {ch: 1 for ch in module.s3.CHANNELS}}))
                    qc, driver = MagicMock(), MagicMock()
                    qc.count.return_value.count = 1 if failure == 'gate' else 2
                    if failure == 'count':
                        qc.count.side_effect = RuntimeError('synthetic count failure')
                    driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                    with (patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target),
                          patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver', return_value=driver),
                          patch.object(module, 'fetch_channel_scores', return_value=(
                              {ch: [.8] for ch in module.s3.CHANNELS}, [])),
                          patch.object(module, 'scroll_email_meta', return_value=([1], [frozenset()])),
                          patch.object(module, 'prune') as prune, redirect_stdout(io.StringIO())):
                        with self.assertRaises(RuntimeError if failure == 'count' else SystemExit):
                            module.run(False)
                        prune.assert_not_called()
                    driver.close.assert_called_once()
                    self.assertEqual(target.read_text(), 'previous complete record')

    def test_small_synthetic_dry_run_preserves_threshold_contract(self):
        with tempfile.TemporaryDirectory() as td:
            for module in self.modules:
                target, stats = Path(td) / 'result.json', Path(td) / 'stats.json'
                # 다섯 WG 모두 정본을 보존하는 별도 dry-run 출력 계약을 적용한다.
                target.write_bytes(b'previous complete record')
                stats.write_text(json.dumps({'chunks_scanned': 2,
                    'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                    'written': {ch: 1 for ch in module.s3.CHANNELS}}))
                qc, driver = MagicMock(), MagicMock()
                qc.count.return_value.count = 2
                driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                with (patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target),
                      patch.object(module, 'QdrantClient', return_value=qc),
                      patch.object(module.GraphDatabase, 'driver', return_value=driver),
                      patch.object(module, 'N_NOISE', 2), patch.object(module, 'N_PERM_REF', 2),
                      patch.object(module, 'fetch_channel_scores', return_value=(
                          {ch: [.8] for ch in module.s3.CHANNELS}, [('c', '38.211-Rel-17-1', .8)])),
                      patch.object(module, 'scroll_email_meta', return_value=([1, 2], [frozenset(), frozenset()])),
                      patch.object(module, 'retrieve_vectors', return_value={1: [1., 0.], 2: [0., 1.]}),
                      patch.object(module, 'top1_batch', return_value=[(1, .8), (2, .8)]),
                      redirect_stdout(io.StringIO())):
                    module.run(True)
                report_path = target.with_name('result.dryrun.json')
                report = json.loads(report_path.read_text())
                self.assertEqual(target.read_bytes(), b'previous complete record')
                qc.close.assert_called_once()
                self.assertTrue(report['dry_run'])
                self.assertEqual(report['noise_control']['pairing']['self_pair'], 0)
                self.assertEqual(report['prune']['deleted_below_theta'], {ch: 0 for ch in module.s3.CHANNELS})
                for channel in report['theta'].values():
                    self.assertEqual(channel['theta'], channel['noise_p95'])
                    self.assertEqual(channel['formula'], 'max(noise_p95, bimodal_valley)')
                driver.close.assert_called_once()

    @staticmethod
    def _theta_email_point(pid, **updates):
        payload = {'chunkId': f'chunk-{pid}', 'messageId': f'message-{pid}',
                   'meetingAnchors': ['101-e']}
        payload.update(updates)
        return SimpleNamespace(id=pid, payload=payload)

    def test_all_wg_theta_population_accepts_empty_middle_page_and_valid_keys(self):
        for module in self.modules:
            with self.subTest(module=module.__name__):
                qc = MagicMock()
                qc.count.return_value.count = 2
                qc.scroll.side_effect = [
                    ([self._theta_email_point(1)], 10),
                    ([], 20),
                    ([self._theta_email_point(2, meetingAnchors=['90bis', 'unrelated'])], None),
                ]
                ids, meets = module.scroll_email_meta(qc)
                self.assertEqual(ids, [1, 2])
                self.assertEqual(meets, [frozenset(['101']), frozenset(['90b'])])
                self.assertEqual(qc.count.call_count, 2)
                self.assertTrue(all(call.kwargs == {'exact': True} for call in qc.count.call_args_list))
                self.assertEqual([call.kwargs['offset'] for call in qc.scroll.call_args_list], [None, 10, 20])
                for call in qc.scroll.call_args_list:
                    self.assertEqual(call.kwargs['with_payload'], ['chunkId', 'messageId', 'meetingAnchors'])
                    self.assertIs(call.kwargs['with_vectors'], False)

    def test_all_wg_theta_population_rejects_invalid_count_before_scroll(self):
        for module in self.modules:
            for count in (True, -1, 2.0, '2'):
                with self.subTest(module=module.__name__, count=count):
                    qc = MagicMock()
                    qc.count.return_value.count = count
                    with self.assertRaises(ValueError):
                        module.scroll_email_meta(qc)
                    qc.scroll.assert_not_called()

    def test_all_wg_incomplete_metadata_scan_stops_before_thresholds_and_prune(self):
        partial = [self._theta_email_point(i) for i in range(2500)]
        cases = [
            ('premature terminal page', 3000, [(partial, None)], 3000),
            ('repeated offset', 2, [([self._theta_email_point(1)], 10), ([], 10)], 2),
            ('duplicate point id', 2, [([self._theta_email_point(1),
                self._theta_email_point(1, chunkId='different-chunk')], None)], 2),
            ('duplicate chunk id', 2, [([self._theta_email_point(1),
                self._theta_email_point(2, chunkId='chunk-1')], None)], 2),
            ('missing chunk id', 1, [([self._theta_email_point(1, chunkId=None)], None)], 1),
            ('missing message id', 1, [([self._theta_email_point(1, messageId=None)], None)], 1),
            ('non-object payload', 1, [([SimpleNamespace(id=1, payload=None)], None)], 1),
            ('non-list meeting anchors', 1, [([self._theta_email_point(1, meetingAnchors='101')], None)], 1),
            ('non-string meeting anchor', 1, [([self._theta_email_point(1, meetingAnchors=[101])], None)], 1),
            ('blank meeting anchor', 1, [([self._theta_email_point(1, meetingAnchors=[' '])], None)], 1),
            ('population changed', 2, [([self._theta_email_point(1), self._theta_email_point(2)], None)], 3),
        ]
        for module in self.modules:
            for failure, population, pages, final_population in cases:
                with self.subTest(module=module.__name__, failure=failure), tempfile.TemporaryDirectory() as td:
                    target, stats = Path(td) / 'theta.json', Path(td) / 'stats.json'
                    target.write_bytes(b'previous complete record')
                    stats.write_text(json.dumps({'chunks_scanned': population,
                        'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                        'written': {ch: 1 for ch in module.s3.CHANNELS}}))
                    qc, driver = MagicMock(), MagicMock()
                    qc.count.side_effect = [SimpleNamespace(count=population), SimpleNamespace(count=final_population)]
                    qc.scroll.side_effect = pages
                    driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                    with (patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target),
                          patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver', return_value=driver),
                          patch.object(module, 'fetch_channel_scores') as signal,
                          patch.object(module, 'retrieve_vectors') as vectors,
                          patch.object(module, 'prune') as prune,
                          redirect_stdout(io.StringIO())):
                        with self.assertRaises(ValueError):
                            module.run(False)
                        signal.assert_not_called()
                        vectors.assert_not_called()
                        prune.assert_not_called()
                    qc.close.assert_called_once()
                    driver.close.assert_called_once()
                    self.assertEqual(target.read_bytes(), b'previous complete record')
                    self.assertEqual(list(Path(td).glob('.*.tmp')), [])

    def test_reviewed_vector_inputs_reject_malformed_values(self):
        for module in self.modules:
            self.assertEqual(module.cosine([1., 0.], [1., 0.]), 1.)
            self.assertEqual(module.cosine([0., 0.], [1., 0.]), 0.)
            for a, b in (([], []), ([1.], [1., 0.]), ([True], [1.]),
                         ([float('inf')], [1.]), ([float('nan')], [1.]),
                         ([1e308], [1e308])):
                with self.subTest(module=module.__name__, a=a), self.assertRaises(ValueError):
                    module.cosine(a, b)

    def test_empty_distribution_and_singleton_pairing_have_clear_errors(self):
        import random
        for module in self.modules:
            with self.assertRaisesRegex(ValueError, 'distribution is empty'):
                module.fd_histogram([])
            with self.assertRaisesRegex(ValueError, 'at least two'):
                module.build_pairing(random.Random(1729), [frozenset()])

    def test_all_wg_numeric_boundaries_and_atomic_publication(self):
        for module in self.modules:
            with self.subTest(module=module.__name__):
                self.check_theta_numeric_lifecycle(module)

    def test_all_wg_invalid_top1_stops_before_prune_and_preserves_report(self):
        def point(score):
            return SimpleNamespace(points=[SimpleNamespace(id=1, score=score)])

        for module in self.modules:
            for failure, responses in (
                    ('short response', [point(.8)]),
                    ('NaN score', [point(float('nan')), point(.8)]),
                    ('infinite score', [point(.8), point(float('inf'))])):
                with self.subTest(module=module.__name__, failure=failure), tempfile.TemporaryDirectory() as td:
                    target, stats = Path(td) / 'theta.json', Path(td) / 'stats.json'
                    target.write_bytes(b'previous complete record')
                    stats.write_text(json.dumps({'chunks_scanned': 2,
                        'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                        'written': {ch: 1 for ch in module.s3.CHANNELS}}))
                    qc, driver = MagicMock(), MagicMock()
                    qc.count.return_value.count = 2
                    qc.query_batch_points.return_value = responses
                    driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                    with (patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target),
                          patch.object(module, 'QdrantClient', return_value=qc),
                          patch.object(module.GraphDatabase, 'driver', return_value=driver),
                          patch.object(module, 'N_NOISE', 2),
                          patch.object(module, 'fetch_channel_scores', return_value=(
                              {ch: [.8] for ch in module.s3.CHANNELS}, [('c', '38.211-Rel-17-1', .8)])),
                          patch.object(module, 'scroll_email_meta', return_value=([1, 2], [frozenset(), frozenset()])),
                          patch.object(module, 'retrieve_vectors', return_value={1: [1., 0.], 2: [0., 1.]}),
                          patch.object(module, 'prune') as prune, redirect_stdout(io.StringIO())):
                        with self.assertRaises(ValueError):
                            module.run(False)
                        prune.assert_not_called()
                    qc.close.assert_called_once()
                    driver.close.assert_called_once()
                    self.assertEqual(target.read_bytes(), b'previous complete record')
                    self.assertEqual(list(Path(td).glob('.*.tmp')), [])

    def check_theta_numeric_lifecycle(self, module):
        for value in (True, float('nan'), float('inf'), '0.8'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                module.fd_histogram([value])
            qc = MagicMock()
            qc.query_batch_points.return_value = [SimpleNamespace(
                points=[SimpleNamespace(id=1, score=value)])]
            with self.assertRaises(ValueError):
                module.top1_batch(qc, 'fixture', [[1., 0.]])
        qc.query_batch_points.return_value = []
        with self.assertRaisesRegex(ValueError, 'response count'):
            module.top1_batch(qc, 'fixture', [[1., 0.]])
        with tempfile.TemporaryDirectory() as td:
            target, stats = Path(td) / 'theta.json', Path(td) / 'stats.json'
            stats.write_text(json.dumps({'chunks_scanned': 2,
                'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                'written': {ch: 1 for ch in module.s3.CHANNELS}}))
            for failure in ('connect', 'publish', None, None):
                target.write_bytes(b'previous complete record')
                dry_target = target.with_name('theta.dryrun.json')
                dry_target.write_bytes(b'previous dry-run record')
                qc, driver = MagicMock(), MagicMock()
                qc.count.return_value.count = 2
                driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'n': 1}
                with (patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target),
                      patch.object(module, 'QdrantClient', return_value=qc),
                      patch.object(module.GraphDatabase, 'driver', return_value=driver,
                          side_effect=OSError('connect') if failure == 'connect' else None),
                      patch.object(module, 'N_NOISE', 2), patch.object(module, 'N_PERM_REF', 2),
                      patch.object(module, 'fetch_channel_scores', return_value=(
                          {ch: [.8] for ch in module.s3.CHANNELS}, [('c', '38.211-Rel-17-1', .8)])),
                      patch.object(module, 'scroll_email_meta', return_value=([1, 2], [frozenset(), frozenset()])),
                      patch.object(module, 'retrieve_vectors', return_value={1: [1., 0.], 2: [0., 1.]}),
                      patch.object(module, 'top1_batch', return_value=[(1, .8), (2, .8)]),
                      redirect_stdout(io.StringIO())):
                    if failure:
                        with self.assertRaisesRegex(OSError, failure):
                            if failure == 'publish':
                                with patch('common.atomic_io.os.replace', side_effect=OSError('publish')):
                                    module.run(True)
                            else:
                                module.run(True)
                    else:
                        module.run(True)
                        report = json.loads(dry_target.read_text())
                        self.assertTrue(report['dry_run'])
                self.assertEqual(target.read_bytes(), b'previous complete record')
                if failure:
                    self.assertEqual(dry_target.read_bytes(), b'previous dry-run record')
                self.assertEqual(list(Path(td).glob('.*.tmp')), [])
                qc.close.assert_called_once()
                if failure != 'connect':
                    driver.close.assert_called_once()


    def test_ran5_actual_theta_helpers_prune_publication_and_retry(self):
        module = self.modules[4]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            stats, target = root / 'stats.json', root / 'theta.json'
            stats.write_text(json.dumps({'chunks_scanned': 2,
                'write_discrepancy': {ch: 0 for ch in module.s3.CHANNELS},
                'written': {ch: 2 for ch in module.s3.CHANNELS}}))

            class Rows(list):
                def single(self):
                    return self[0]

            def invoke(*, dry=False, failure=None, error=OSError, counts=None):
                # Counts model a freshly regenerated S3 candidate population for each trial.
                counts = counts if counts is not None else {ch: 2 for ch in module.s3.CHANNELS}
                qc, driver = MagicMock(), MagicMock()
                session = driver.session.return_value.__enter__.return_value
                qc.count.return_value.count = 2
                qc.scroll.return_value = ([SimpleNamespace(id=i, payload={
                    'chunkId': f'chunk-{i}', 'messageId': f'message-{i}',
                    'meetingAnchors': [str(100+i)]}) for i in (1, 2)], None)
                qc.retrieve.side_effect = lambda collection, ids, **kwargs: [
                    SimpleNamespace(id=i, vector=[1., 0.]) for i in ids]
                qc.query_batch_points.side_effect = lambda collection, requests: [
                    SimpleNamespace(points=[SimpleNamespace(id=i, score=.8)]) for i, _ in enumerate(requests, 1)]
                deletions = []

                def query(cypher, **kwargs):
                    if 'DELETE r' in cypher:
                        self.assertIn('(:EmailMessage)', cypher)
                        if failure == 'prune' and kwargs.get('ch') == 'resolution':
                            raise error('synthetic prune')
                        ch = kwargs['ch']
                        n, counts[ch] = counts[ch], 0
                        deletions.append((ch, n))
                        return Rows([{'n': n}])
                    if 'RETURN count(r) AS n' in cypher:
                        return Rows([{'n': counts[kwargs['ch']]}])
                    if 'RETURN r.relevance_score AS s' in cypher:
                        return Rows([{'s': .8}, {'s': .8}])
                    if 'RETURN r.context_chunk_id AS cid' in cypher:
                        return Rows([{'cid': str(i), 'uri': '38.211-Rel-17-1', 's': .8} for i in (1, 2)])
                    raise AssertionError('Unexpected synthetic query: ' + cypher)

                session.run.side_effect = query
                methods = {'count': qc.count, 'session': driver.session, 'read': session.run,
                           'scroll': qc.scroll, 'retrieve': qc.retrieve, 'query': qc.query_batch_points}
                if failure in methods:
                    methods[failure].side_effect = error('synthetic ' + failure)
                with patch.object(module, 'S3_STATS', stats), patch.object(module, 'OUT_PATH', target), \
                     patch.object(module, 'N_NOISE', 2), patch.object(module, 'N_PERM_REF', 2), \
                     patch.object(module, 'QdrantClient', return_value=qc), \
                     patch.object(module.GraphDatabase, 'driver', return_value=driver), \
                     patch.object(sys, 'argv', ['theta'] + (['--dry-run'] if dry else [])), \
                     redirect_stdout(io.StringIO()):
                    try:
                        module.main()
                    finally:
                        qc.close.assert_called_once()
                        driver.close.assert_called_once()
                if dry:
                    self.assertFalse(deletions)
                    self.assertTrue(all(call.kwargs == {'default_access_mode': module.READ_ACCESS}
                                        for call in driver.session.call_args_list))
                return counts

            final_counts = invoke()
            self.assertEqual(final_counts, {ch: 0 for ch in module.s3.CHANNELS})
            baseline = json.loads(target.read_text())
            self.assertFalse(baseline['dry_run'])
            self.assertEqual(baseline['prune']['deleted_below_theta'], {ch: 2 for ch in module.s3.CHANNELS})
            self.assertEqual(baseline['prune']['post_counts'], final_counts)
            for channel in baseline['theta'].values():
                self.assertEqual(channel['theta'], 1.)
                self.assertEqual(channel['formula'], 'max(noise_p95, bimodal_valley)')
            normal = target.read_bytes()
            # A rerun after pruning needs upstream candidate regeneration; the gate preserves the report.
            with self.assertRaises(SystemExit):
                invoke(counts=final_counts)
            self.assertEqual(target.read_bytes(), normal)
            invoke(dry=True)
            self.assertEqual(target.read_bytes(), normal)
            self.assertTrue(json.loads(target.with_name('theta.dryrun.json').read_text())['dry_run'])
            for stage in ('count', 'session', 'read', 'scroll', 'retrieve', 'query', 'prune', 'fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(stage=stage, error=error.__name__):
                        if stage in ('fsync', 'replace'):
                            with patch('common.atomic_io.os.' + stage, side_effect=error('publish')), self.assertRaises(error):
                                invoke()
                        else:
                            with self.assertRaises(error):
                                invoke(failure=stage, error=error)
                        self.assertEqual(target.read_bytes(), normal)
                        self.assertFalse(list(root.glob('.*.tmp')))
                        invoke()
                        actual = json.loads(target.read_text())
                        expected = dict(baseline)
                        for key in ('run_ts', 'elapsed_sec'):
                            actual.pop(key); expected.pop(key)
                        self.assertEqual(actual, expected)
                        normal = target.read_bytes()



class HardCqLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from common import credentials, embedding_registry
        cls.modules = []
        with (patch('dotenv.load_dotenv'),
              patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')),
              patch.object(embedding_registry, 'encoder_for', return_value=SimpleNamespace(dim=8))):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-3/validation/01_validate_hard_anchor_cq.py'
                spec = importlib.util.spec_from_file_location(f'hard_cq_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_actual_coverage_bridge_accepts_read_access_keyword_and_closes(self):
        module = self.modules[3]
        qc, driver = MagicMock(), MagicMock()
        qc.scroll.return_value = ([SimpleNamespace(id=1, payload={
            'specNumber': '38.101', 'sectionNumber': '1'})], None)
        query = driver.session.return_value.__enter__.return_value.run
        query.return_value = [{'spec': '38.101', 'sn': '1'}]
        with patch.object(fresh, 'measurement_module', return_value=module), \
                patch.object(module, 'QdrantClient', return_value=qc), \
                patch.object(module.GraphDatabase, 'driver', return_value=driver) as connect:
            for failure in (None, OSError, KeyboardInterrupt, None):
                before = (qc.close.call_count, driver.close.call_count)
                query.side_effect = failure('fixture') if failure else None
                if failure:
                    with self.assertRaises(failure):
                        fresh.measure_coverage('RAN4')
                else:
                    self.assertEqual(fresh.measure_coverage('RAN4')['frac'], '1/1')
                self.assertEqual((qc.close.call_count, driver.close.call_count),
                                 (before[0] + 1, before[1] + 1))
            driver.session.assert_called_with(default_access_mode=module.READ_ACCESS)
            for failure in (OSError, KeyboardInterrupt):
                before = qc.close.call_count
                connect.side_effect = failure('fixture')
                with self.assertRaises(failure):
                    fresh.measure_coverage('RAN4')
                self.assertEqual(qc.close.call_count, before + 1)
            connect.side_effect = None
            self.assertEqual(fresh.measure_coverage('RAN4')['frac'], '1/1')

    def test_ran4_population_rejects_invalid_identity_and_contradictory_labels(self):
        self._check_population_identity_and_labels(self.modules[3])

    def test_ran5_population_rejects_invalid_identity_and_contradictory_labels(self):
        self._check_population_identity_and_labels(self.modules[4])

    def _check_population_identity_and_labels(self, module):
        qc, driver = MagicMock(), MagicMock()
        valid = SimpleNamespace(id=1, payload={'resolutionId': 'AGR-1', 'isAgreement': True})
        rows = driver.session.return_value.__enter__.return_value.run
        rows.return_value = [{'i': 'AGR-1'}]

        def check(expected):
            self.assertEqual(module.cq_3_1(qc, driver, {'resolutions': 1})['pass'], expected)
            self.assertEqual(module.cq_3_2(qc, driver, {'type_counts': {'AGR': 1}})['pass'], expected)

        qc.scroll.return_value = ([valid, valid], None)
        check(True)  # A resolution may have several chunks.
        for identity in (None, True, '', ' '):
            qc.scroll.return_value = ([valid, SimpleNamespace(id=2, payload={
                'resolutionId': identity, 'isAgreement': False})], None)
            check(False)
        qc.scroll.return_value = ([valid], None)
        rows.return_value = [{'i': 'AGR-1'}, {'i': 'AGR-1'}]
        check(False)
        rows.return_value = [{'i': 'AGR-1'}]
        qc.scroll.return_value = ([valid, SimpleNamespace(id=2, payload={
            'resolutionId': 'AGR-1', 'isAgreement': False})], None)
        self.assertFalse(module.cq_3_2(qc, driver, {'type_counts': {'AGR': 1}})['pass'])
        qc.scroll.return_value = ([SimpleNamespace(id=1, payload={
            'resolutionId': 'CON-1', 'isAgreement': False})], None)
        rows.return_value = []
        self.assertTrue(module.cq_3_2(qc, driver, {'type_counts': {'AGR': 0}})['pass'])
        qc.scroll.return_value = ([valid], None)
        rows.return_value = [{'i': 'AGR-1'}]
        check(True)

    def test_ran3_ran4_ran5_token_length_and_live_minimum_reject_malformed_values(self):
        for module in self.modules[2:5]:
            qc, driver = MagicMock(), MagicMock()
            qc.get_collection.return_value = SimpleNamespace(points_count=1, config=SimpleNamespace(
                params=SimpleNamespace(vectors=SimpleNamespace(
                    size=module.EMBED_DIM, distance=SimpleNamespace(value='Cosine')))))
            for value in (5, True, -1, float('nan'), float('inf'), '5', None):
                qc.scroll.return_value = ([SimpleNamespace(id=1, payload={'tokenLen': value},
                    vector=[1.] + [0.] * (module.EMBED_DIM - 1))], None)
                self.assertEqual(module.cq_3_3(qc, {'embed_failed': 0})['pass'], value == 5)
            qc.scroll.return_value = ([SimpleNamespace(id=1, payload={'tokenLen': 5},
                vector=[1.] + [0.] * (module.EMBED_DIM - 1))], None)
            self.assertFalse(module.cq_3_3(qc, {'embed_failed': False})['pass'])
            for vector in ([], [1.], [0.] * module.EMBED_DIM,
                           [float('nan')] * module.EMBED_DIM, [True] * module.EMBED_DIM,
                           [1.] + [0.] * (module.EMBED_DIM - 1)):
                qc.scroll.return_value = ([SimpleNamespace(id=1, payload={'tokenLen': 5}, vector=vector)], None)
                self.assertEqual(module.cq_3_3(qc, {'embed_failed': 0})['pass'],
                                 len(vector) == module.EMBED_DIM and vector[0] == 1. and type(vector[0]) is float)
            record = {'dry_run': False, 'theta': {ch: {'theta': .5, 'noise_p95': .5, 'valley': None}
                      for ch in module.SEMANTIC_CHANNELS},
                      'noise_control': {'channels': {ch: {'p95': .5} for ch in module.SEMANTIC_CHANNELS}},
                      'stoplist': {'entries': []},
                      'prune': {'post_counts': {ch: 1 for ch in module.SEMANTIC_CHANNELS}}}
            for value in (.8, True, None, float('nan'), float('inf')):
                driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'mn': value, 'n': 1}
                verdict = module.cq_3_8(driver, record)
                self.assertEqual(verdict['pass'], value == .8)
                json.dumps(verdict, allow_nan=False)

    def test_ran3_ran4_ran5_sample_comparison_rejects_wrong_identity_and_nonfinite_values(self):
        for module in self.modules[2:5]:
            point = SimpleNamespace(id=1, payload={'chunkId': 'c', 'messageId': 'm'}, vector=[1., 0.])
            row = {'cid': 'c', 'mid': 'm', 'ch': 'tdoc', 'uri': f'R{self.modules.index(module)+1}-123456', 'score': .8,
                   'cbm': False, 'cbtd': False, 'cmm': None, 'cso': None}
            theta = {'theta': {ch: {'theta': .5} for ch in module.SEMANTIC_CHANNELS},
                     'stoplist': {'entries': []}}
            cases = (None, 'score', 'signal', 'hit', 'retrieve', 'response', None)
            if module is self.modules[4]: cases += ('point_id',)
            for failure in cases:
                with self.subTest(failure=failure), patch.object(module.s3, 'preload', return_value=(set(), {}, {}, set())):
                    qc, driver = MagicMock(), MagicMock()
                    qc.retrieve.return_value = [point, point] if failure == 'retrieve' else [point]
                    if failure == 'point_id':
                        qc.retrieve.return_value = [SimpleNamespace(id=True, payload=point.payload, vector=point.vector)]
                    current = deepcopy(row)
                    if failure == 'score': current['score'] = float('nan')
                    if failure == 'signal': current['cbm'] = 'False'
                    driver.session.return_value.__enter__.return_value.run.return_value = [current]
                    def query(collection, requests):
                        if failure == 'response': return []
                        hits = [SimpleNamespace(id=8, payload={'tdocNumber': f'R{self.modules.index(module)+1}-123456'},
                                score=True if failure == 'hit' else .8)] if collection == module.s3.CHANNELS['tdoc'][0] else []
                        return [SimpleNamespace(points=hits) for _ in requests]
                    qc.query_batch_points.side_effect = query
                    if failure in ('hit', 'retrieve', 'response', 'point_id'):
                        with self.assertRaises(ValueError): module.cq_3_9(qc, driver, theta, {'c': 1}, 1)
                    else:
                        self.assertEqual(module.cq_3_9(qc, driver, theta, {'c': 1}, 1)['pass'], failure is None)

    def test_ran3_ran4_ran5_known_contact_channel_is_preserved_and_unknown_channel_fails(self):
        for module in self.modules[2:5]:
            driver = MagicMock()
            with patch.object(module, 'EASY_BASELINE', 1):
                for unknown in (False, True, False):
                    def query(statement, **parameters):
                        if 'r.channel IS NOT NULL' in statement:
                            self.assertIn('contact', parameters['chs'])
                            count = int(unknown)
                        else:
                            count = int('r.channel IS NULL' in statement and 'AND (' not in statement)
                        return SimpleNamespace(single=lambda: {'n': count})
                    driver.session.return_value.__enter__.return_value.run.side_effect = query
                    self.assertEqual(module.cq_3_7(driver)['pass'], not unknown)

    def test_ran1_ran2_live_and_sample_scores_require_finite_numbers(self):
        for module in self.modules[:2]:
            record = {'dry_run': False,
                      'theta': {ch: {'theta': .5, 'noise_p95': .5, 'valley': None}
                                for ch in module.SEMANTIC_CHANNELS},
                      'noise_control': {'channels': {ch: {'p95': .5} for ch in module.SEMANTIC_CHANNELS}},
                      'stoplist': {'entries': []},
                      'prune': {'post_counts': {ch: 1 for ch in module.SEMANTIC_CHANNELS}}}
            malformed = (None, True, '0.8', float('nan'), float('inf'))
            for minimum in (.8, *malformed):
                driver = MagicMock()
                driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {
                    'mn': minimum, 'n': 1}
                with self.subTest(module=module.__name__, minimum=minimum):
                    self.assertEqual(module.cq_3_8(driver, record)['pass'], minimum == .8)
            point = SimpleNamespace(id=1, payload={'chunkId': 'c', 'messageId': 'm'}, vector=[1., 0.])
            row = {'cid': 'c', 'mid': 'm', 'ch': 'tdoc', 'uri': 'R1-123456',
                   'score': .8, 'cbm': False, 'cbtd': False, 'cmm': None, 'cso': .25}
            cases = [('valid', .8)] + [(field, value) for field in ('score', 'cso', 'hit')
                                      for value in malformed]
            for field, value in cases:
                qc, driver = MagicMock(), MagicMock()
                qc.retrieve.return_value = [point]
                current = dict(row)
                if field in ('score', 'cso'):
                    current[field] = value
                driver.session.return_value.__enter__.return_value.run.return_value = [current]
                def query(collection, requests):
                    hits = [SimpleNamespace(id=8, payload={'tdocNumber': 'R1-123456', 'title': 'fixture'},
                                            score=value if field == 'hit' else .8)] \
                        if collection == module.s3.CHANNELS['tdoc'][0] else []
                    return [SimpleNamespace(points=hits) for _ in requests]
                qc.query_batch_points.side_effect = query
                with self.subTest(module=module.__name__, field=field, value=value), \
                        patch.object(module.s3, 'preload', return_value=(set(), {}, {}, set())), \
                        patch.object(module.s3, 'jaccard', return_value=.25):
                    if field == 'hit':
                        with self.assertRaises(ValueError):
                            module.cq_3_9(qc, driver, record, {'c': 1}, 1)
                    else:
                        self.assertEqual(module.cq_3_9(qc, driver, record, {'c': 1}, 1)['pass'],
                                         field == 'valid')

    def test_theta_nonfinite_or_inconsistent_noise_cannot_pass(self):
        for module in self.modules:
            record = {'dry_run': False, 'theta': {ch: {'theta': .5, 'noise_p95': .5, 'valley': None}
                      for ch in module.SEMANTIC_CHANNELS},
                      'noise_control': {'channels': {ch: {'p95': .5} for ch in module.SEMANTIC_CHANNELS}},
                      'stoplist': {'entries': []},
                      'prune': {'post_counts': {ch: 1 for ch in module.SEMANTIC_CHANNELS}}}
            driver = MagicMock()
            driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {'mn': .8, 'n': 1}
            self.assertTrue(module.cq_3_8(driver, record)['pass'])
            for field in ('theta', 'noise_p95', 'valley'):
                for value in (float('nan'), float('inf'), True):
                    malformed = deepcopy(record)
                    malformed['theta']['tdoc'][field] = value
                    self.assertFalse(module.cq_3_8(driver, malformed)['pass'])
            malformed = deepcopy(record)
            malformed['noise_control']['channels']['tdoc']['p95'] = .3
            self.assertFalse(module.cq_3_8(driver, malformed)['pass'])

    def test_bad_record_never_connects_and_scroll_failure_closes_driver(self):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for module in self.modules:
                for failure in ('record', 'scroll'):
                    with ExitStack() as stack:
                        stack.enter_context(patch.dict(os.environ, {'SPECTRA_EMAIL_E3_CONTRACT_ROOT': ''}))
                        stack.enter_context(patch.object(sys, 'argv', ['cq']))
                        stack.enter_context(redirect_stdout(io.StringIO()))
                        for attribute in ('EMBED_LOG', 'THETA_JSON_PATH', 'DET_STATS_PATH', 'CR_STATS_PATH'):
                            path = root / attribute
                            path.write_text('##METRICS##\n{}' if attribute == 'EMBED_LOG' else '{}')
                            stack.enter_context(patch.object(module, attribute, path))
                        if failure == 'record':
                            (root / 'THETA_JSON_PATH').write_text('{broken')
                        output = root / 'output.json'
                        output.write_text('previous complete record')
                        stack.enter_context(patch.object(module, 'OUTPUT_PATH', output))
                        qc = stack.enter_context(patch.object(module, 'QdrantClient'))
                        driver = MagicMock()
                        connect = stack.enter_context(patch.object(module.GraphDatabase, 'driver', return_value=driver))
                        if failure == 'scroll':
                            stack.enter_context(patch.object(module, 'scroll_points', side_effect=RuntimeError('synthetic scroll failure')))
                        with self.assertRaises(json.JSONDecodeError if failure == 'record' else RuntimeError):
                            module.main()
                        self.assertEqual(output.read_text(), 'previous complete record')
                        if failure == 'record':
                            qc.assert_not_called()
                            connect.assert_not_called()
                        else:
                            driver.close.assert_called_once()

    def test_ran5_actual_ten_predicates_main_errors_publication_and_retry(self):
        from contextlib import ExitStack
        from common import atomic_io
        module = self.modules[4]
        mode = dict(stage=None, error=OSError)
        vector = [1.] + [0.] * (module.EMBED_DIM - 1)
        email = SimpleNamespace(id=1, vector=vector, payload=dict(chunkId='c', messageId='m'))
        resolution = SimpleNamespace(id=2, vector=vector, payload=dict(
            resolutionId='AGR-1', isAgreement=True, tokenLen=4))
        uris = dict(tdoc='R5-123456', resolution='AGR-1', section='38.101-Rel-17-1')
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = {name: root / name for name in ('EMBED_LOG', 'THETA_JSON_PATH',
                'DET_STATS_PATH', 'CR_STATS_PATH', 'RESULTS_DOC', 'CQ_DATASET_PATH', 'OUTPUT_PATH')}
            paths['EMBED_LOG'].write_text('##METRICS##\n' + json.dumps(dict(
                resolutions=1, type_counts=dict(AGR=1), embed_failed=0)))
            paths['THETA_JSON_PATH'].write_text(json.dumps(dict(dry_run=False,
                theta={ch: dict(theta=.5, noise_p95=.5, valley=None) for ch in module.SEMANTIC_CHANNELS},
                noise_control=dict(channels={ch: dict(p95=.5) for ch in module.SEMANTIC_CHANNELS}),
                stoplist=dict(entries=[]), prune=dict(post_counts={ch: 1 for ch in module.SEMANTIC_CHANNELS}))))
            for name in ('DET_STATS_PATH', 'CR_STATS_PATH'): paths[name].write_text('{}')
            paths['RESULTS_DOC'].write_text('1/1 100.0% gap 0 known limitation')
            def run():
                qc, driver = MagicMock(), MagicMock()
                def fail(stage):
                    if mode['stage'] == stage: raise mode['error']('synthetic ' + stage)
                def one(**row): return SimpleNamespace(single=lambda: row)
                def query(statement, **parameters):
                    fail('query')
                    if 'resolutionId AS i' in statement: return [dict(i='AGR-1')]
                    if 'RETURN t.tdocNumber AS tn' in statement: return [dict(tn=uris['tdoc'])]
                    if 'collect(m.canonicalMeetingNumber)' in statement: return []
                    if 'r.content AS c' in statement: return [dict(rid='AGR-1', c='')]
                    if 'RETURN x.sectionId AS sid' in statement: return [dict(sid=uris['section'])]
                    if 'sp.specNumber AS spec' in statement: return [dict(spec='38.101', sn='1')]
                    if 'RETURN count(r) AS total,' in statement:
                        return one(total=3, n_missing=0, n_official=0, n_score_bad=0)
                    if 'RETURN r.channel AS ch' in statement:
                        return [dict(ch=ch, n=1) for ch in module.SEMANTIC_CHANNELS]
                    if 'RETURN DISTINCT r.context_chunk_id AS cid' in statement: return [dict(cid='c')]
                    if 'RETURN m.id AS mid' in statement:
                        return [dict(mid='m', cid='c', ch=ch, uri=uri, score=.8,
                            cbm=False, cbtd=False, cmm=None, cso=None) for ch, uri in uris.items()]
                    if 'min(r.relevance_score)' in statement: return one(mn=.8, n=1)
                    if 'RETURN count(r) AS n' in statement:
                        if 'ch' in parameters: return one(n=int(parameters['ch'] in module.SEMANTIC_CHANNELS))
                        if 'r.channel IS NULL' in statement:
                            return one(n=0 if 'AND (' in statement else 1)
                        if 'r.channel IS NOT NULL' in statement: return one(n=0)
                        if 'r.channel IN $chs' in statement:
                            return one(n=0 if 'NOT a:EmailMessage' in statement else 3)
                        return one(n=0)
                    raise AssertionError('Unhandled synthetic query: ' + statement)
                def session(**options):
                    fail('session')
                    self.assertEqual(options, dict(default_access_mode=module.READ_ACCESS))
                    result = MagicMock()
                    result.__enter__.return_value = result
                    result.run.side_effect = query
                    return result
                driver.session.side_effect = session
                def scroll(collection, **options):
                    fail('scroll')
                    if collection == module.s3.EMAIL_COLL:
                        return ([email, email] if mode['stage'] == 'duplicate' else [email], None)
                    if collection == module.RES_COLL:
                        point = deepcopy(resolution)
                        if mode['stage'] == 'token': point.payload['tokenLen'] = -1
                        return ([point], None)
                    return ([SimpleNamespace(id=3, payload=dict(specNumber='38.101', sectionNumber='1'))], None)
                def batch(collection, requests):
                    fail('batch')
                    ch = next(ch for ch, (coll, _) in module.s3.CHANNELS.items() if coll == collection)
                    payload = ({'tdocNumber': uris[ch]} if ch == 'tdoc' else
                        {'resolutionId': uris[ch]} if ch == 'resolution' else
                        dict(specNumber='38.101', sectionNumber='1', specReleases=['Rel-17']))
                    return [SimpleNamespace(points=[SimpleNamespace(id=8, score=.8, payload=payload)]) for _ in requests]
                qc.scroll.side_effect = scroll
                qc.retrieve.side_effect = lambda *a, **kw: (fail('retrieve') or [email])
                qc.query_batch_points.side_effect = batch
                qc.get_collection.side_effect = lambda *a, **kw: (fail('collection') or SimpleNamespace(
                    points_count=1, config=SimpleNamespace(params=SimpleNamespace(vectors=SimpleNamespace(
                        size=module.EMBED_DIM, distance=SimpleNamespace(value='Cosine'))))))
                with ExitStack() as stack:
                    stack.enter_context(patch.dict(os.environ, {'SPECTRA_EMAIL_E3_CONTRACT_ROOT': ''}))
                    for name, path in paths.items(): stack.enter_context(patch.object(module, name, path))
                    stack.enter_context(patch.object(module, 'EASY_BASELINE', 1))
                    stack.enter_context(patch.object(module, 'QdrantClient', return_value=qc))
                    stack.enter_context(patch.object(module.GraphDatabase, 'driver',
                        side_effect=lambda *a, **kw: (fail('connect') or driver)))
                    if mode['stage'] in ('fsync', 'replace'):
                        stack.enter_context(patch.object(atomic_io.os, mode['stage'],
                            side_effect=mode['error']('synthetic publication')))
                    stack.enter_context(patch.object(sys, 'argv', ['fixture', '--sample', '1']))
                    try:
                        with redirect_stdout(io.StringIO()): code = module.main()
                    finally:
                        qc.close.assert_called_once()
                        if mode['stage'] != 'connect': driver.close.assert_called_once()
                return code, json.loads(paths['OUTPUT_PATH'].read_text())
            code, first = run()
            self.assertEqual(code, 0, [(r['id'], r['actual']) for r in first['results'] if r['status'] != 'PASS'])
            self.assertEqual(len(first['results']), 10)
            self.assertTrue(all(row['status'] == 'PASS' for row in first['results']))
            mode['stage'] = 'token'
            code, failed = run()
            self.assertEqual(code, 1)
            self.assertEqual([r['id'] for r in failed['results'] if r['status'] == 'FAIL'], ['CQ-3-3'])
            mode['stage'] = None
            self.assertEqual(run()[0], 0)
            normal = paths['OUTPUT_PATH'].read_bytes()
            for stage in ('connect', 'session', 'scroll', 'query', 'collection', 'retrieve', 'batch', 'fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    mode.update(stage=stage, error=error)
                    with self.subTest(stage=stage, error=error), self.assertRaises(error): run()
                    self.assertEqual(paths['OUTPUT_PATH'].read_bytes(), normal)
                    self.assertFalse(list(root.glob('.*.tmp')))
                    mode['stage'] = None
                    code, report = run()
                    self.assertEqual(code, 0)
                    self.assertEqual(report['results'], first['results'])
                    normal = paths['OUTPUT_PATH'].read_bytes()
            mode['stage'] = 'duplicate'
            with self.assertRaises(ValueError): run()
            self.assertEqual(paths['OUTPUT_PATH'].read_bytes(), normal)
            mode['stage'] = None
            self.assertEqual(run()[0], 0)


if __name__=='__main__':unittest.main()
