#!/usr/bin/env python3
"""test_phase1_count_contract.py — 새 원본 자료 기준의 예상 건수와 원래 JSON-LD 검증의 독립 fixture.

Spec: Phase-1 Step 7 §6·§11; source count·warning 최초 확정 계약.
Ontology: 11개 클래스, 같은 TDoc 중복 병합, Contact 범위, 기존 속성·참조·enum 술어.
Cycle: synthetic XLSX → 원본 자료의 예상 식별정보 → 기존 01/02/03/04 → 누락·변조 거절.
배경: 개발 snapshot이나 실제 output 계수의 복사가 새 PC 인수 기준이 되지 않게 한다.
사용: python3 -m unittest discover -s scripts/common/bootstrap -p test_phase1_count_contract.py
LLM 호출: 없음. 임시 파일만 사용하며 DB·모델·네트워크 접근 없음.
"""
from contextlib import redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/common/common'))
import axis
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import phase1_count_contract as p


class CountContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path_patch = patch.object(sys, 'path', sys.path.copy())
        path_patch.start()
        self.addCleanup(path_patch.stop)
        # Each fixture supplies its own common package. Restore both that package
        # and JSON-LD modules that retain common.axis after this test finishes.
        namespaces = ('common', 'ontology')
        def shared_name(name):
            return any(name == prefix or name.startswith(prefix + '.') for prefix in namespaces)
        saved_modules = {name: module for name, module in sys.modules.items() if shared_name(name)}
        def restore_modules():
            for name in tuple(sys.modules):
                if shared_name(name):
                    sys.modules.pop(name)
            sys.modules.update(saved_modules)
        self.addCleanup(restore_modules)
        for name in saved_modules:
            sys.modules.pop(name)
        self.root = Path(self.temp.name)
        (self.root / '.git').mkdir()
        for wg in [f'RAN{i}' for i in range(1, 6)]:
            relative = axis.tree_path('scripts', wg=wg, phase=1, root=ROOT).relative_to(ROOT) / 'jsonld'
            shutil.copytree(ROOT / relative, self.root / relative, ignore=shutil.ignore_patterns('__pycache__'))
        relative = Path('scripts/tsg/RAN/formal/common')
        (self.root / relative).mkdir(parents=True)
        for name in ('contact_scope.py', 'phase1_count_contract.py', 'tdoc_source_supplements.py',
                     'tdoc_source_identity_corrections.py', 'tdoc_source_classification.py',
                     'agenda_source_supplements.py', 'tdoc_revision_evidence.py',
                     'tdoc_reference_fields.py'):
            shutil.copy2(ROOT / relative / name, self.root / relative / name)
        # WG helpers import these shared implementations from the fixture tree.
        shared_phase1 = relative / 'phase-1'
        (self.root / shared_phase1).mkdir()
        for name in ('submitter_role_rules.py', 'date_columns.py'):
            shutil.copy2(ROOT / shared_phase1 / name, self.root / shared_phase1 / name)
        shared_io = Path('scripts/common/common')
        (self.root / shared_io).mkdir(parents=True)
        for name in ('__init__.py', 'atomic_io.py', 'axis.py', 'review_artifacts.py', 'rdf_terms.py'):
            shutil.copy2(ROOT / shared_io / name, self.root / shared_io / name)
        title = self.root / 'ontology/input/spec_titles.json'
        title.parent.mkdir(parents=True)
        title.write_text('{"specs":{"38.211":"Physical channels and modulation"}}')
        self.scope = {'wgs': ['RAN1'], 'meetings': {'RAN1': ['RAN1_115']}}
        self.make_wg('RAN1')
        self.refresh_state()
        self.env = patch.dict(os.environ, {p.ENV: p.CONTRACT_ROOT.as_posix()})
        self.env.start(); self.addCleanup(self.env.stop)

    def make_wg(self, wg):
        import pandas as pd
        n = wg[-1]
        target = axis.tree_path('ontology_input', wg=wg, doc_type='meetings', root=self.root) / 'TDoc_List'
        target.mkdir(parents=True)
        source = target / f'TDoc_List_TSGR{n}_115.xlsx'
        rows = [{'TDoc': f'R{n}-260{i:03}', 'Title': f'Fixture document {i}',
                 'Type': 'CR' if i == 1 else 'LS out' if i == 2 else 'discussion',
                 'TDoc Status': 'agreed', 'Reservation date': '2026-01-01T10:00:00',
                 'Uploaded': '2026-01-01T10:00:00', 'Source': 'Samsung Electronics',
                 'Contact': 'Fixture Contact', 'Contact ID': 'contact-1',
                 'Release': 'Rel-19', 'Related WIs': 'WI1', 'Agenda item': '1.1',
                 'Agenda item description': 'Fixture agenda', 'Spec': '38.211',
                 'For': 'Discussion', 'To': 'RAN1', 'Cc': 'RAN2', 'Version': '19.0.0'}
                for i in range(1, 13)]
        # 같은 TDoc의 추가 판본은 신규 문서·Contact로 세지 않는다.
        rows.append({**rows[0], 'Contact': 'Other fixture contact', 'Contact ID': 'orphan-contact'})
        pd.DataFrame(rows).to_excel(source, index=False)
        raw = axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=self.root) / f'RAN{n}_115' / source.name
        raw.parent.mkdir(parents=True)
        shutil.copy2(source, raw)
        self.write_meeting_manifest(wg, source, raw)
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, wg) as (company, _, _, _):
            company.main([])

    def write_meeting_manifest(self, wg, source, raw):
        def record(path):
            return {'path': path.relative_to(self.root).as_posix(), 'sha256': p.file_hash(path),
                    'size_bytes': path.stat().st_size}
        value = {'kind': 'meeting-inputs', 'wg': wg, 'meetings': [
            {'folder': f'{wg}_115', 'meeting_id': f'{wg}#115', 'selected_sources': [record(raw)]}],
            'excluded': [], 'outputs': [record(source)]}
        path = self.root / f'logs/common/bootstrap/inputs/meetings-{wg}.json'
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value))

    def refresh_state(self):
        scope_path = self.root / p.SCOPE
        scope_path.parent.mkdir(parents=True, exist_ok=True)
        scope_path.write_text(json.dumps(self.scope))
        state = {'schema': 2, 'started': 'fixture-source-count-build', 'context': {'scope': self.scope},
                 'steps': {}, 'artifacts': {}}
        for wg in self.scope['wgs']:
            identity, _ = p.source_identity(self.root, wg, scope_path)
            state['artifacts'].update(identity['sources'])
            for step in ('p0.prepare.meetings', 'p1.jsonld.company'):
                state['steps'][step + '@' + wg] = {'status': 'done', 'exit': 0}
        (self.root / p.STATE).write_text(json.dumps(state))

    def seal(self, wg='RAN1', **kwargs):
        with redirect_stdout(io.StringIO()):
            return p.prepare(self.root, wg, self.root / p.SCOPE, **kwargs)

    def mark_sealed(self, wg):
        state = p.read(self.root, self.root / p.STATE)
        state['steps']['p1.prepare.counts@' + wg] = {'status': 'done', 'exit': 0}
        path = p.contract_path(self.root, wg)
        state['artifacts'][path.relative_to(self.root).as_posix()] = p.file_hash(path)
        (self.root / p.STATE).write_text(json.dumps(state))

    def stub_prediction(self, *_):
        return {'expected_counts': {name: 0 for name in p.CLASSES},
                'expected_identity_sha256': {name: p.digest([]) for name in p.CLASSES},
                'expected_warning_axes': [], 'authored_allowed_warning_axes': [],
                'source_validation_sha256': {name: p.digest([]) for name in ('props', 'refs', 'enum')},
                'method': 'selected-source-normalization-identity-sets-before-jsonld'}

    def use_bounded_meetings(self, data_kind='tdoc'):
        import bounded_scope as bs
        self.scope.update(build_mode='bounded', full=False,
            requested={wg: [115, 115] for wg in self.scope['wgs']},
            selection={'data_kinds': [data_kind], 'specs': {}, 'releases': [], 'mail': None})
        self.scope['namespace'] = bs.selection_digest(self.scope)[:16]
        self.refresh_state()
        state = p.read(self.root, self.root / p.STATE)
        stage = 'bounded.meeting_reports.transform' if data_kind == 'meetings' else 'bounded.meetings.inputs'
        state['steps'] = {f'{stage}@{wg}': {'status': 'done', 'exit': 0}
                          for wg in self.scope['wgs']}
        (self.root / p.STATE).write_text(json.dumps(state))

    def mark_bounded_sealed(self, wg, data_kind='tdoc'):
        self.mark_sealed(wg)
        state = p.read(self.root, self.root / p.STATE)
        stage = 'bounded.meeting_reports.parse' if data_kind == 'meetings' else 'bounded.meetings.counts'
        state['steps'][f'{stage}@{wg}'] = state['steps'].pop(f'p1.prepare.counts@{wg}')
        (self.root / p.STATE).write_text(json.dumps(state))

    def test_bounded_meeting_counts_match_original_generators_for_all_five_wgs(self):
        import bounded_meetings as meetings
        schema = self.root / 'ontology/schema'
        schema.mkdir(parents=True)
        for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
            shutil.copy2(ROOT / 'ontology/schema' / name, schema / name)
        for i in range(2, 6):
            wg = f'RAN{i}'; self.scope['wgs'].append(wg); self.scope['meetings'][wg] = [f'{wg}_115']
            self.make_wg(wg)
        self.use_bounded_meetings()
        for wg in self.scope['wgs']:
            with self.subTest(wg=wg):
                contract = self.seal(wg)
                self.mark_bounded_sealed(wg)
                self.assertEqual(p.load_expected_counts(self.root, wg, {}), contract['expected_counts'])
                with redirect_stdout(io.StringIO()), p.wg_modules(self.root, wg) as (_, reference, tdoc, validator):
                    reference.main(); tdoc.main()
                    self.assertTrue(validator.validate_instance_count()[0])
                    self.assertEqual(validator.main(), 0)
                self.assertTrue(meetings.validate_connected_documents(self.root,
                    meetings.read_instance_documents(self.root, wg))['passed'])

    def test_bounded_meeting_contract_rejects_uncompleted_input_stage(self):
        self.use_bounded_meetings()
        state = p.read(self.root, self.root / p.STATE)
        state['steps']['bounded.meetings.inputs@RAN1']['status'] = 'running'
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, '선행 입력'):
            self.seal(predictor=self.stub_prediction)

    def test_report_metadata_counts_match_original_generators_for_all_five_wgs(self):
        for i in range(2, 6):
            wg = f'RAN{i}'
            self.scope['wgs'].append(wg)
            self.scope['meetings'][wg] = [f'{wg}_115']
            self.make_wg(wg)
        self.use_bounded_meetings('meetings')
        for wg in self.scope['wgs']:
            with self.subTest(wg=wg):
                contract = self.seal(wg)
                self.assertEqual(contract['expected_counts']['Meeting'], 1)
                self.assertEqual(contract['expected_counts']['Tdoc'], 10)
                self.mark_bounded_sealed(wg, 'meetings')
                with redirect_stdout(io.StringIO()), p.wg_modules(self.root, wg) as (_, reference, tdoc, validator):
                    reference.main()
                    tdoc.main()
                    self.assertEqual(validator.main(), 0)
                self.assertEqual(p.load_expected_counts(self.root, wg, {}), contract['expected_counts'])

    def test_report_contract_rejects_wrong_prerequisite_or_completion_stage(self):
        self.use_bounded_meetings('meetings')
        state_path = self.root / p.STATE
        state = p.read(self.root, state_path)
        state['steps'] = {'bounded.meetings.inputs@RAN1': {'status': 'done', 'exit': 0}}
        state_path.write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, 'bounded.meeting_reports.transform'):
            self.seal(predictor=self.stub_prediction)
        self.use_bounded_meetings('meetings')
        self.seal(predictor=self.stub_prediction)
        self.mark_bounded_sealed('RAN1')
        with self.assertRaisesRegex(p.Refused, '완료 상태'):
            p.load_expected_counts(self.root, 'RAN1', {})
        self.mark_bounded_sealed('RAN1', 'meetings')
        self.assertEqual(p.load_expected_counts(self.root, 'RAN1', {}), self.stub_prediction()['expected_counts'])

    def test_report_jsonld_started_prevents_retrospective_count_contract(self):
        self.use_bounded_meetings('meetings')
        state = p.read(self.root, self.root / p.STATE)
        state['steps']['bounded.meeting_reports.jsonld@RAN1'] = {'status': 'running'}
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, '생성·검증이 시작'):
            self.seal(predictor=self.stub_prediction)

    def test_bounded_meeting_connected_shacl_uses_generated_references_without_fake_titles(self):
        import bounded_meetings as meetings
        self.use_bounded_meetings()
        (self.root / 'ontology/input/spec_titles.json').write_text('{"specs":{}}')
        self.use_bounded_meetings()
        self.seal()
        self.mark_bounded_sealed('RAN1')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN1') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main()
            self.assertEqual(validator.main(), 0)
        schema = self.root / 'ontology/schema'
        schema.mkdir(parents=True)
        for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
            shutil.copy2(ROOT / 'ontology/schema' / name, schema / name)
        documents = meetings.read_instance_documents(self.root, 'RAN1')
        result = meetings.validate_connected_documents(self.root, documents)
        self.assertTrue(result['passed'])
        self.assertGreater(result['triples'], 0)
        # A release-keyed variant must retain the actual reference-class hub.
        documents.append({'@context': documents[0]['@context'], '@graph': [{
            '@id': 'tdoc:spec/38_211/Rel-19', '@type': 'tdoc:Spec', 'specNumber': '38.211',
            'specRelease': 'Rel-19', 'inReleaseOf': 'tdoc:spec/38_211',
            'specInRelease': 'tdoc:release/Rel_19'}]})
        self.assertTrue(meetings.validate_connected_documents(self.root, documents)['passed'])
        without_hubs = [{**document, '@graph': [row for row in document['@graph']
            if row.get('@id') != 'tdoc:spec/38_211']} for document in documents]
        with self.assertRaises(meetings.Refused):
            meetings.validate_connected_documents(self.root, without_hubs)

    def test_bounded_meeting_contract_requires_its_own_count_completion(self):
        self.use_bounded_meetings()
        self.seal(predictor=self.stub_prediction)
        self.mark_sealed('RAN1')
        with self.assertRaisesRegex(p.Refused, '완료 상태'):
            p.load_expected_counts(self.root, 'RAN1', {})
        self.mark_bounded_sealed('RAN1')
        self.assertEqual(p.load_expected_counts(self.root, 'RAN1', {}), self.stub_prediction()['expected_counts'])

    def test_bounded_meeting_source_and_contract_sha_must_match_runner(self):
        self.use_bounded_meetings()
        state = p.read(self.root, self.root / p.STATE)
        name = next(name for name in state['artifacts'] if name.startswith('ontology/input/'))
        state['artifacts'][name] = '0' * 64
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, 'SHA'):
            self.seal(predictor=self.stub_prediction)
        self.use_bounded_meetings()
        self.seal(predictor=self.stub_prediction)
        self.mark_bounded_sealed('RAN1')
        state = p.read(self.root, self.root / p.STATE)
        state['artifacts'][p.contract_path(self.root, 'RAN1').relative_to(self.root).as_posix()] = '0' * 64
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, 'SHA'):
            p.load_expected_counts(self.root, 'RAN1', {})

    def test_bounded_meeting_consumer_started_before_first_count_is_rejected(self):
        self.use_bounded_meetings()
        state = p.read(self.root, self.root / p.STATE)
        state['steps']['bounded.meetings.jsonld@RAN1'] = {'status': 'running'}
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, '생성·검증이 시작'):
            self.seal(predictor=self.stub_prediction)

    def test_full_contract_does_not_accept_bounded_meeting_stage_alias(self):
        self.refresh_state()
        state = p.read(self.root, self.root / p.STATE)
        state['steps'] = {'bounded.meetings.inputs@RAN1': {'status': 'done', 'exit': 0}}
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, 'p0.prepare.meetings'):
            self.seal(predictor=self.stub_prediction)

    def test_all_five_wgs_source_expectations_precede_and_match_original_generators(self):
        for i in range(2, 6):
            wg = f'RAN{i}'; self.scope['wgs'].append(wg); self.scope['meetings'][wg] = [f'{wg}_115']
            self.make_wg(wg)
        self.refresh_state()
        for wg in self.scope['wgs']:
            with self.subTest(wg=wg):
                contract = self.seal(wg)
                expected = contract['expected_counts']
                self.assertEqual((expected['Tdoc'], expected['CR'], expected['LS']), (10, 1, 1))
                self.assertEqual(expected['Contact'], 1)
                self.assertEqual(expected['Company'], 1)
                self.assertFalse(axis.tree_path('ontology_instances', wg=wg, phase=1, root=self.root).exists())
                self.mark_sealed(wg)
                with redirect_stdout(io.StringIO()), p.wg_modules(self.root, wg) as (_, reference, tdoc, validator):
                    reference.main(); tdoc.main()
                    self.assertTrue(validator.validate_instance_count()[0])
                    self.assertEqual(validator.main(), 0)
                self.assertEqual(self.seal(wg), contract)

    def test_independent_ran2_one_document_uses_scoped_company_minimum(self):
        import pandas as pd
        shutil.rmtree(self.root / 'ontology/intermediate/tsg/RAN/formal/RAN1')
        self.scope = {'wgs': ['RAN2'], 'meetings': {'RAN2': ['RAN2_115']}, 'company_min_tdocs': 1}
        self.make_wg('RAN2')
        source = next((self.root / 'ontology/input/tsg/RAN/formal/meetings/RAN2').rglob('*.xlsx'))
        frame = pd.read_excel(source).iloc[[2]].copy()
        frame['Source'] = 'Synthetic Tiny/Company'
        frame.to_excel(source, index=False)
        raw = next((self.root / 'data/corpus/tsg/RAN/formal/meetings/RAN2').rglob('*.xlsx'))
        shutil.copy2(source, raw)
        self.write_meeting_manifest('RAN2', source, raw)
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN2') as (company, _, _, _):
            company.main(['--min-company-tdocs', '1'])
        self.refresh_state()
        contract = self.seal('RAN2')
        self.assertEqual(contract['expected_counts']['Company'], 1)
        self.assertEqual(contract['expected_counts']['Tdoc'], 1)
        self.assertFalse(contract['source_identity']['optional_company_sources'])
        self.assertNotIn('p1.jsonld.company@RAN1', p.read(self.root, self.root / p.STATE)['steps'])
        self.mark_sealed('RAN2')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN2') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main()
            self.assertEqual(validator.main(), 0)
        # The scoped minimum participates in the sealed source identity.
        self.scope['company_min_tdocs'] = 10
        self.refresh_state()
        with patch.object(p, 'predict_from_sources') as predict:
            with self.assertRaises(p.Refused):
                self.seal('RAN2')
            predict.assert_not_called()

    def test_unselected_existing_ran1_aliases_are_bound_as_auxiliary_input(self):
        self.scope = {'wgs': ['RAN2'], 'meetings': {'RAN2': ['RAN2_115']}}
        self.make_wg('RAN2'); self.refresh_state()
        contract = self.seal('RAN2')
        auxiliary = 'ontology/intermediate/tsg/RAN/formal/RAN1/phase-1/company_aliases_significant.json'
        self.assertEqual(contract['source_identity']['optional_company_sources'], [auxiliary])
        state = p.read(self.root, self.root / p.STATE)
        self.assertNotIn('p1.jsonld.company@RAN1', state['steps'])
        (self.root / auxiliary).write_text('{}')
        with self.assertRaises(p.Refused):
            self.seal('RAN2')

    def test_missing_and_extra_input_workbook_refused(self):
        target = next((self.root / 'ontology/input').rglob('*.xlsx'))
        saved = target.read_bytes(); target.unlink()
        with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)
        target.write_bytes(saved); shutil.copy2(target, target.with_name('extra.xlsx'))
        with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)

    def test_source_sha_scope_and_manifest_changes_refused(self):
        manifest = self.root / 'logs/common/bootstrap/inputs/meetings-RAN1.json'
        value = p.read(self.root, manifest)
        targets = [self.root / value['meetings'][0]['selected_sources'][0]['path'],
                   self.root / value['outputs'][0]['path']]
        for target in targets:
            original = target.read_bytes(); target.write_bytes(original + b'changed')
            with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)
            target.write_bytes(original)
        (self.root / p.SCOPE).write_text('{"wgs":["RAN1"],"meetings":{"RAN1":["RAN1_116"]}}')
        with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)

    def test_predecessor_failure_missing_exit_and_artifact_mismatch_refused(self):
        original = p.read(self.root, self.root / p.STATE)
        mutations = [lambda s: s['steps']['p1.jsonld.company@RAN1'].update(exit=1),
                     lambda s: s['steps']['p1.jsonld.company@RAN1'].pop('exit'),
                     lambda s: s.update(artifacts={}),
                     lambda s: s['context'].update(scope={'wgs': ['RAN2']})]
        for mutation in mutations:
            state = copy.deepcopy(original); mutation(state)
            (self.root / p.STATE).write_text(json.dumps(state))
            with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)

    def test_state_code_scope_source_drift_during_prediction_refused(self):
        paths = [self.root / p.STATE, self.root / p.SCOPE,
                 self.root / 'scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/meeting_id.py',
                 next((self.root / 'ontology/input').rglob('*.xlsx'))]
        for path in paths:
            before = path.read_bytes()
            def predictor(*args):
                path.write_bytes(before + b' ')
                return self.stub_prediction(*args)
            with self.assertRaises(p.Refused): self.seal(predictor=predictor)
            path.write_bytes(before)
            self.assertFalse(p.contract_path(self.root, 'RAN1').exists())

    def test_first_seal_after_output_or_consumer_started_is_refused(self):
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld'
        target.parent.mkdir(parents=True); target.write_text('{"@graph":[]}')
        with self.assertRaisesRegex(p.Refused, '최초 기대수 계약을 새로 저장할 수 없다'): self.seal(predictor=self.stub_prediction)
        target.unlink()
        state = p.read(self.root, self.root / p.STATE)
        state['steps']['p1.jsonld.reference@RAN1'] = {'status': 'failed', 'exit': 1}
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaisesRegex(p.Refused, '최초 기대수 계약을 새로 저장할 수 없다'): self.seal(predictor=self.stub_prediction)

    def test_immutable_contract_tamper_and_new_build_are_refused(self):
        self.seal(predictor=self.stub_prediction); self.mark_sealed('RAN1')
        self.assertEqual(p.load_expected_counts(self.root, 'RAN1', {}), self.stub_prediction()['expected_counts'])
        contract = p.contract_path(self.root, 'RAN1'); value = p.read(self.root, contract)
        value['expected_counts']['Tdoc'] += 1; contract.write_text(json.dumps(value))
        with self.assertRaises(p.Refused): p.load_expected_counts(self.root, 'RAN1', {})
        with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)

    def test_shared_normalization_rule_changes_invalidate_the_independent_contract(self):
        from common import atomic_io, axis as fixture_axis
        self.assertEqual(Path(atomic_io.__file__), self.root / 'scripts/common/common/atomic_io.py')
        self.assertEqual(Path(fixture_axis.__file__), self.root / 'scripts/common/common/axis.py')
        helpers = [f'scripts/tsg/RAN/formal/common/phase-1/{name}'
                   for name in ('date_columns.py', 'submitter_role_rules.py')]
        helpers.append('scripts/common/common/atomic_io.py')
        for wg in (f'RAN{i}' for i in range(1, 6)):
            with self.subTest(wg=wg):
                self.assertTrue(set(helpers) <= p.normalization_rules(self.root, wg).keys())
        contract = self.seal(predictor=self.stub_prediction)
        self.mark_sealed('RAN1')
        rules = p.normalization_rules(self.root, 'RAN1')
        contract_path = p.contract_path(self.root, 'RAN1')
        saved_contract = contract_path.read_bytes()
        for name in helpers:
            with self.subTest(helper=name):
                path = self.root / name
                original = path.read_bytes()
                try:
                    path.write_bytes(original + b'\n# Synthetic rule-file revision.\n')
                    changed = p.normalization_rules(self.root, 'RAN1')
                    self.assertEqual(set(changed), set(rules))
                    self.assertEqual({key for key in rules if changed[key] != rules[key]}, {name})
                    with self.assertRaises(p.Refused):
                        p.validated_contract(self.root, 'RAN1')
                    with self.assertRaises(p.Refused):
                        p.load_expected_counts(self.root, 'RAN1', {})
                    with self.assertRaises(p.Refused):
                        self.seal(predictor=self.stub_prediction)
                    self.assertEqual(contract_path.read_bytes(), saved_contract)
                finally:
                    path.write_bytes(original)
                self.assertEqual(p.normalization_rules(self.root, 'RAN1'), rules)
                self.assertEqual(p.validated_contract(self.root, 'RAN1'), contract)

    def test_missing_jsonld_rows_are_rejected(self):
        self.seal(); self.mark_sealed('RAN1')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN1') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main()
            target = validator.OUTPUT_DIR / 'tdocs.jsonld'; doc = json.loads(target.read_text())
            doc['@graph'].pop(); target.write_text(json.dumps(doc))
            with self.assertRaisesRegex(p.Refused, '클래스별 신원'): validator.validate_instance_count()
            with self.assertRaisesRegex(p.Refused, '클래스별 신원'): validator.main()

    def test_same_count_replaced_identity_is_rejected(self):
        self.seal(); self.mark_sealed('RAN1')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN1') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main()
            target = validator.OUTPUT_DIR / 'tdocs.jsonld'; doc = json.loads(target.read_text())
            doc['@graph'][0]['@id'] = 'tdoc:R1-different'
            target.write_text(json.dumps(doc))
            with self.assertRaisesRegex(p.Refused, '클래스별 신원'): validator.validate_instance_count()

    def test_output_changed_after_the_last_predicate_is_rejected(self):
        self.seal(); self.mark_sealed('RAN1')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN1') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main()
            original = validator.validate_enum_values
            def change_after_measurement():
                result = original()
                target = validator.OUTPUT_DIR / 'tdocs.jsonld'; doc = json.loads(target.read_text())
                doc['@graph'].pop(); target.write_text(json.dumps(doc))
                return result
            validator.validate_enum_values = change_after_measurement
            with self.assertRaisesRegex(p.Refused, '검증 중 실제 JSON-LD'): validator.main()

    def test_new_build_cannot_rebaseline_an_existing_contract(self):
        self.seal(predictor=self.stub_prediction); self.mark_sealed('RAN1')
        state = p.read(self.root, self.root / p.STATE); state['started'] = 'different-build'
        (self.root / p.STATE).write_text(json.dumps(state))
        with self.assertRaises(p.Refused): p.load_expected_counts(self.root, 'RAN1', {})
        with self.assertRaises(p.Refused): self.seal(predictor=self.stub_prediction)

    def test_same_allowed_warning_axis_new_output_defect_is_rejected(self):
        import pandas as pd
        self.scope['wgs'].append('RAN2'); self.scope['meetings']['RAN2'] = ['RAN2_115']
        self.make_wg('RAN2')
        source = next((self.root / 'ontology/input/tsg/RAN/formal/meetings/RAN2').rglob('*.xlsx'))
        frame = pd.read_excel(source); frame.loc[2, 'Type'] = 'source_invalid_enum'
        frame.to_excel(source, index=False)
        raw = next((self.root / 'data/corpus/tsg/RAN/formal/meetings/RAN2').rglob('*.xlsx'))
        shutil.copy2(source, raw); self.write_meeting_manifest('RAN2', source, raw); self.refresh_state()
        contract = self.seal('RAN2'); self.assertEqual(contract['expected_warning_axes'], ['enum'])
        self.mark_sealed('RAN2')
        with redirect_stdout(io.StringIO()), p.wg_modules(self.root, 'RAN2') as (_, reference, tdoc, validator):
            reference.main(); tdoc.main(); self.assertEqual(validator.main(), 0)
            target = validator.OUTPUT_DIR / 'tdocs.jsonld'; doc = json.loads(target.read_text())
            doc['@graph'][3]['tdoc:type'] = 'new_output_invalid_enum'
            target.write_text(json.dumps(doc))
            self.assertFalse(validator.validate_enum_values()[0])
            with self.assertRaisesRegex(p.Refused, '속성·참조·enum 검증 근거'): validator.main()

    def test_new_source_failure_axis_cannot_become_an_allowed_warning(self):
        import pandas as pd
        source = next((self.root / 'ontology/input').rglob('*.xlsx'))
        frame = pd.read_excel(source); frame.loc[0, 'Type'] = 'invented_invalid_enum'
        frame.to_excel(source, index=False)
        raw = next((self.root / 'data/corpus').rglob('*.xlsx')); shutil.copy2(source, raw)
        self.write_meeting_manifest('RAN1', source, raw); self.refresh_state()
        with self.assertRaisesRegex(p.Refused, 'authored 허용 범위 밖'): self.seal()

    def test_legacy_snapshot_and_fixed_root_remain_supported(self):
        with patch.dict(os.environ, {}, clear=True):
            legacy = {'Tdoc': 99}
            self.assertIs(p.load_expected_counts(self.root, 'RAN1', legacy), legacy)
            self.assertEqual(p.load_warning_axes(self.root, 'RAN1', {'enum'}), {'enum'})
        with patch.dict(os.environ, {p.ENV: '/tmp/other-contract'}):
            with self.assertRaises(p.Refused): p.contract_path(self.root, 'RAN1')

    def test_bootstrap_seals_report_only_agendas_before_reference_generation(self):
        from docx import Document
        common = Path('scripts/tsg/RAN/formal/common')
        parser = Path('scripts/tsg/RAN/formal/RAN1/phase-2/report-parser')
        bootstrap = Path('scripts/common/bootstrap')
        for directory in (common, parser, Path('scripts/common/common')):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
            for path in (ROOT / directory).glob('*.py'):
                shutil.copy2(path, self.root / directory / path.name)
        (self.root / bootstrap).mkdir(parents=True)
        for name in ('prepare_phase1_counts.py', 'bootstrap_runtime.py'):
            shutil.copy2(ROOT / bootstrap / name, self.root / bootstrap / name)
        # doc_fields shares the production source/derived slot resolver.
        slot_helper = common / 'phase-0/ts_release_slots.py'
        (self.root / slot_helper).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / slot_helper, self.root / slot_helper)
        report = self.root / 'ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/Final_Report_RAN1-115.docx'
        report.parent.mkdir()
        document = Document()
        document.add_paragraph('2. Fixture report-only agenda', style='Heading 1')
        document.save(report)
        receipt_path = self.root / 'logs/common/bootstrap/inputs/meetings-RAN1.json'
        receipt = p.read(self.root, receipt_path)
        receipt['outputs'].append({'path': report.relative_to(self.root).as_posix(),
                                  'sha256': p.file_hash(report), 'size_bytes': report.stat().st_size})
        receipt_path.write_text(json.dumps(receipt))
        self.refresh_state()
        command = '''
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
sys.path.extend(json.loads(sys.argv[3]))
sys.path.insert(0, sys.argv[2])
sys.path.insert(0, str(root / 'scripts/common/bootstrap'))
import prepare_phase1_counts as bootstrap
try:
    bootstrap.prepare_counts(root, 'RAN1', root / 'logs/common/bootstrap/scope.json')
except ValueError as exc:
    assert 'required before sealing' in str(exc), str(exc)
else:
    raise AssertionError('Count sealing accepted a missing source agenda ledger')
assert not (root / 'logs/common/bootstrap/formal-p1-contracts/RAN1/expected-counts.json').exists()
bootstrap.prepare_agendas(root, 'RAN1', root / 'logs/common/bootstrap/scope.json')
contract = bootstrap.prepare_counts(root, 'RAN1', root / 'logs/common/bootstrap/scope.json')
ledger = root / 'ontology/input/tsg/RAN/formal/meetings/RAN1/agenda_source_supplements.json'
assert contract['expected_counts']['AgendaItem'] == 2, contract['expected_counts']
assert json.loads(ledger.read_text())['records'][0]['id'] == 'tdoc:agenda/115-2', ledger.read_text()
assert not (root / 'ontology/output').exists()
assert ledger.relative_to(root).as_posix() in contract['source_identity']['sources']
assert bootstrap.prepare_counts(root, 'RAN1', root / 'logs/common/bootstrap/scope.json') == contract
print('SOURCE_AGENDA_BOOTSTRAP_OK')
'''
        # Keep module/environment isolation while retaining this interpreter's
        # installed dependencies, including user-site installations such as openpyxl.
        dependency_paths = [path for path in sys.path
                            if Path(path).name in ('site-packages', 'dist-packages')]
        result = subprocess.run([sys.executable, '-I', '-B', '-c', command, str(self.root),
                                 str(ROOT / 'scripts/common'), json.dumps(dependency_paths)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('SOURCE_AGENDA_BOOTSTRAP_OK', result.stdout)

    def test_bootstrap_rejects_changed_promoted_source_before_creating_ledger(self):
        import prepare_phase1_counts as bootstrap
        receipt = p.read(self.root, self.root / 'logs/common/bootstrap/inputs/meetings-RAN1.json')
        source = self.root / receipt['outputs'][0]['path']
        source.write_bytes(source.read_bytes() + b'changed')
        with patch.object(bootstrap, 'prepare_source_ledger') as create:
            with self.assertRaises(p.Refused):
                bootstrap.prepare_counts(self.root, 'RAN1', self.root / p.SCOPE)
            create.assert_not_called()
        self.assertFalse((self.root / 'ontology/input/tsg/RAN/formal/meetings/RAN1/agenda_source_supplements.json').exists())


if __name__ == '__main__':
    unittest.main()
