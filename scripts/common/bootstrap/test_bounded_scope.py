#!/usr/bin/env python3
"""선택 TS의 실제 파서·참조·SHACL과 입력 오염·재개 경계를 합성 자료로 검사한다.

Spec: docs/common/process/internal_install_guide.md 범위 선택.
Ontology: 실제 표지 → Spec/Release 허브 → release별 Section → 벡터 출처.
Cycle: 임시 원문 ZIP/DOCX → 선택 manifest → 기존 파서·검증기.
LLM·네트워크·DB·모델 호출 없음. 토큰 함수는 합성 자료용 stub으로 대체한다.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import gzip
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
from urllib.parse import urlsplit
import zipfile

import bounded_scope as bs
import bounded_ts as ts
from bootstrap_runtime import Refused, file_hash
import stage_graph as sg
import prepare_scope as prepare


def selected_scope(spec='38.214'):
    base = {'wgs': ['RAN1'], 'requested': {'RAN1': None}, 'company_min_tdocs': 10,
            'full': False, 'meetings': {}, 'written': {}}
    return {**base, **bs.selection_from_options(build_mode='bounded', data_kinds=['TS'],
            specs=['RAN1:' + spec], releases=[18], wgs=base['wgs'],
            requested=base['requested'])}


def selected_meeting_scope(wg='RAN1', interval=None, filters=None):
    requested = {wg: [115, 116] if interval is None else interval}
    base = {'wgs': [wg], 'requested': requested, 'company_min_tdocs': 10,
            'full': False, 'meetings': {wg: [f'TSGR{wg[-1]}_115', f'TSGR{wg[-1]}_116']}, 'written': {}}
    if filters:
        base['meeting_filters'] = filters
    return {**base, **bs.selection_from_options(build_mode='bounded', data_kinds=['tdoc'],
            wgs=base['wgs'], requested=requested, meeting_filters=filters)}


class IndependentMaterialSelectionTests(unittest.TestCase):
    def selection(self, wg='RAN1', kind='CR', **change):
        requested = {wg: [115, 115] if kind == 'meetings' else None}
        options = dict(build_mode='bounded', wgs=[wg], requested=requested)
        if kind == 'CR':
            options['cr_packs'] = [wg + ':18:https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip']
        elif kind == 'email':
            options['mail_messages'] = [wg + ':2311C:88b80529.2311C']
        else:
            options['data_kinds'] = ['meetings']
        options.update(change)
        material = bs.selection_from_options(**options)
        return dict(wgs=[wg], requested=requested, full=False, meetings={}, written={},
                    company_min_tdocs=10, **material)

    def test_each_material_and_wg_has_a_separate_pinned_identity(self):
        identities = set()
        for wg in bs.TDOC_WGS:
            for kind in ('CR', 'email', 'meetings'):
                with self.subTest(wg=wg, kind=kind):
                    scope = self.selection(wg, kind)
                    self.assertEqual(bs.validate_selection(scope)['data_kinds'], [kind])
                    self.assertEqual(bs.selected_documents(scope), [])
                    self.assertFalse(bs.is_spec_scope(scope))
                    self.assertNotIn(scope['namespace'], identities)
                    identities.add(scope['namespace'])
                    self.assertEqual(bs.selection_from_options(previous=scope, wgs=[wg],
                        requested=scope['requested']), {key: scope[key] for key in ('build_mode', 'selection', 'namespace')})
                    with tempfile.TemporaryDirectory() as directory:
                        self.assertEqual(bs.material_work_dir(Path(directory), scope, wg, kind).name, kind)

    def test_cr_selection_rejects_remote_origin_path_and_release_confusion(self):
        url = 'https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip'
        authority = '{userinfo}@{host}'.format(userinfo='user:secret', host='www.3gpp.org')
        for invalid in (url.replace('https:', 'http:'), url.replace('www.3gpp.org', authority),
                        url.replace('www.3gpp.org', 'www.3gpp.org.evil.test'),
                        url.replace('Docs/', 'Docs/../Docs/'), url+'?token=secret', url+'#fragment'):
            with self.subTest(url=invalid), self.assertRaises(Refused):
                self.selection(cr_packs=['RAN1:18:' + invalid])
        for change in ({'cr_packs': ['RAN1:36:' + url]}, {'cr_packs': ['RAN2:18:' + url]},
                       {'cr_packs': ['RAN1:18:' + url] * 2}, {'specs': ['RAN1:38.211']},
                       {'mail_messages': ['RAN1:2311C:88b80529.2311C']}):
            with self.subTest(change=change), self.assertRaises(Refused):
                self.selection(**change)

    def test_email_selection_checks_native_archive_identity_and_explicit_scope(self):
        scope = self.selection(kind='email', mail_messages=['RAN1:2311C_2:88b80529.2311C_2'])
        self.assertEqual(scope['selection']['mail']['messages'][0]['archive_code'], '2311C_2')
        for values in (['RAN1:2311:88b80529.2311'], ['RAN1:2313C:88b80529.2313C'],
                       ['RAN1:2311C:88b80529.2311D'], ['RAN2:2311C:88b80529.2311C'],
                       ['RAN1:2311C:88b80529.2311C'] * 2):
            with self.subTest(values=values), self.assertRaises(Refused):
                self.selection(kind='email', mail_messages=values)
        with self.assertRaises(Refused):
            self.selection(kind='email', mail_from='2026-01-01')

    def test_exact_mail_limit_is_total_across_selected_wgs(self):
        self.assertEqual(bs.EMAIL_MAX_MESSAGES, 32)
        for wgs in (['RAN1'], ['RAN1', 'RAN2']):
            options = dict(build_mode='bounded', wgs=wgs, requested={wg: None for wg in wgs})
            rows = [f'{wgs[n % len(wgs)]}:2311C:m{n}.2311C' for n in range(33)]
            with self.subTest(wgs=wgs):
                selected = bs.selection_from_options(**options, mail_messages=rows[:32])
                self.assertEqual(len(selected['selection']['mail']['messages']), 32)
                with self.assertRaisesRegex(Refused, '32개'):
                    bs.selection_from_options(**options, mail_messages=rows)

    def test_new_dags_require_all_actions_and_do_not_change_full_build(self):
        graph = sg.load()
        original = deepcopy(graph)
        for kind, key, prefix in (('CR', 'bounded_cr_stages', 'bounded.cr.'),
                                 ('email', 'bounded_email_stages', 'bounded.email.'),
                                 ('meetings', 'bounded_report_stages', 'bounded.meeting_reports.')):
            for wg in bs.TDOC_WGS:
                with self.subTest(kind=kind, wg=wg):
                    scope = self.selection(wg, kind)
                    if kind == 'meetings':
                        scope['meetings'] = {wg: ['TSGR' + wg[-1] + '_115']}
                    steps = sg.expand_for_scope(graph, scope)
                    self.assertEqual({step.wg for step in steps}, {wg})
                    self.assertTrue(all(step.stage_id.startswith(prefix) for step in steps))
                    self.assertEqual(steps[-1].stage_id, prefix + 'cq')
                    self.assertEqual([step.stage_id for step in steps], [row['id'] for row in graph[key]])
                    self.assertFalse(any('{scope_namespace}' in item['path']
                        for step in steps for item in [*step.inputs, *step.outputs]))
                    with self.assertRaisesRegex(ValueError, '선행'):
                        sg.require_scope_dependencies(graph, scope, steps[1:], {'steps': {}})
                    missing = deepcopy(graph)
                    missing[key] = [row for row in missing[key] if row['id'] != prefix + 'shacl']
                    with self.assertRaisesRegex(ValueError, '필수 단계'):
                        sg.expand_for_scope(missing, scope)
        self.assertEqual(graph, original)
        self.assertEqual(sg.expand_for_scope(graph, None), sg.expand(graph))

    def test_malformed_scope_is_rejected_without_untyped_exceptions(self):
        self.assertFalse(bs.is_spec_scope({'build_mode': 'bounded', 'selection': None}))
        for field, value in (('wgs', [[]]), ('requested', []), ('meeting_filters', {'RAN1': {}})):
            scope = self.selection()
            scope[field] = value
            with self.subTest(field=field), self.assertRaises(Refused):
                bs.validate_selection(scope)


class SelectionTests(unittest.TestCase):
    def test_meeting_preparation_supports_all_rans_and_only_promotes_selected_folders(self):
        stores = sg.SEED_STORE
        for wg in bs.TDOC_WGS:
            with self.subTest(wg=wg), ExitStack() as stack:
                root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-meeting-prepare-')))
                seeds = root / 'scripts/common/bootstrap/seeds'
                seeds.mkdir(parents=True)
                names, identities = [], set()
                for folder in sg.meeting_names((stores / f'meeting_list_{wg.lower()}.txt').read_text(), wg):
                    identity = sg.meeting_identity(folder, wg)
                    if identity and identity not in identities:
                        identities.add(identity)
                        names.append(folder)
                    if len(names) == 2:
                        break
                self.assertEqual(len(names), 2)
                (seeds / f'meeting_list_{wg.lower()}.txt').write_text('\n'.join(names) + '\n')
                receipt = root / 'logs/common/bootstrap/scope.json'
                for obj, name, value in ((prepare, 'PROJECT_ROOT', root),
                        (prepare, 'STATE_FILE', receipt.with_name('state.json')),
                        (sg, 'PROJECT_ROOT', root), (sg, 'SCOPE_FILE', receipt),
                        (sg, 'SEED_STORE', seeds), (sg.axis, 'PROJECT_ROOT', root)):
                    stack.enter_context(patch.object(obj, name, value))
                stack.enter_context(redirect_stdout(io.StringIO()))
                args = ['prepare', '--build-mode', 'bounded', '--scope', wg, '--data-kind', 'tdoc']
                for folder in names:
                    args.extend(['--meeting', f'{wg}:{folder}'])
                with patch.object(sys, 'argv', args):
                    self.assertEqual(prepare.main(), 0)
                original = receipt.read_bytes()
                scope = json.loads(original)
                self.assertEqual(scope['meetings'], {wg: names})
                self.assertEqual(list(scope['written']),
                    [f'data/corpus/tsg/RAN/formal/meetings/{wg}/source/meeting_list.txt'])
                with patch.object(sys, 'argv', ['prepare']):
                    self.assertEqual(prepare.main(), 0)
                self.assertEqual(receipt.read_bytes(), original)

    def test_meeting_selection_supports_every_ran_and_reuses_the_same_contract(self):
        for wg in bs.TDOC_WGS:
            with self.subTest(wg=wg):
                scope = selected_meeting_scope(wg)
                self.assertTrue(bs.is_tdoc_scope(scope))
                self.assertEqual(bs.validate_selection(scope),
                                 {'data_kinds': ['tdoc'], 'specs': {}, 'releases': [], 'mail': None})
                self.assertEqual(bs.selection_from_options(previous=scope, wgs=scope['wgs'],
                    requested=scope['requested']),
                    {key: scope[key] for key in ('build_mode', 'selection', 'namespace')})
        self.assertFalse(bs.is_tdoc_scope(selected_scope()))

    def test_meeting_selection_accepts_exact_folders_and_scope_identity_covers_every_condition(self):
        defaults = dict(build_mode='bounded', data_kinds=['tdoc'], wgs=['RAN1'],
                        requested={'RAN1': None},
                        meeting_filters={'RAN1': {'include': ['TSGR1_115-e', 'TSGR1_115bis']}})
        selected = bs.selection_from_options(**defaults)
        for change in ({'requested': {'RAN1': [115, 115]}},
                       {'meeting_filters': {'RAN1': {'include': ['TSGR1_115bis']}}},
                       {'company_min_tdocs': 1}):
            with self.subTest(change=change):
                self.assertNotEqual(bs.selection_from_options(**{**defaults, **change})['namespace'],
                                    selected['namespace'])
        multiple = bs.selection_from_options(build_mode='bounded', data_kinds=['tdoc'],
            wgs=['RAN1', 'RAN4'], requested={'RAN1': [115, 116], 'RAN4': None},
            meeting_filters={'RAN4': {'include': ['TSGR4_115']}})
        self.assertEqual(multiple['selection']['specs'], {})

    def test_meeting_selection_refuses_unbounded_or_mixed_inputs_before_any_io(self):
        defaults = dict(build_mode='bounded', data_kinds=['tdoc'],
                        wgs=['RAN1'], requested={'RAN1': [115, 116]})
        changes = [dict(requested={'RAN1': None}), dict(requested={'RAN1': [115, None]}),
            dict(requested={'RAN1': [None, 116]}), dict(requested={'RAN1': [116, 115]}),
            dict(requested={'RAN1': [True, 115]}), dict(wgs=['TSG_RAN'], requested={'TSG_RAN': [115, 116]}),
            dict(wgs=[]), dict(wgs=['RAN1', 'RAN1']), dict(requested={}), dict(data_kinds=['meetings', 'tdoc']),
            dict(data_kinds=['TS', 'tdoc']), dict(specs=['RAN1:38.214']), dict(releases=[18]),
            dict(mail_from='2026-01-01'), dict(meeting_filters={'RAN2': {'include': ['TSGR2_115']}}),
            dict(meeting_filters={'RAN1': {'include': ['TSGR2_115']}}),
            dict(meeting_filters={'RAN1': {'include': ['TSGR1_115/../other']}}),
            dict(meeting_filters={'RAN1': {'include': ['TSGR1_115'], 'exclude': ['TSGR1_115']}})]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(Refused):
                bs.selection_from_options(**{**defaults, **change})
        with self.assertRaises(Refused):
            bs.require_allowed_spec(selected_meeting_scope(), 'RAN1', 'TS', '38.214', 18)

    def test_preparation_uses_only_inventory_and_reuses_pinned_selection(self):
        with ExitStack() as stack:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-bounded-prepare-')))
            seeds = root / 'scripts/common/bootstrap/seeds'
            seeds.mkdir(parents=True)
            shutil.copyfile(sg.SEED_STORE / 'wg_spec_mapping_ran.json', seeds / 'wg_spec_mapping_ran.json')
            receipt = root / 'logs/common/bootstrap/scope.json'
            for obj, name, value in ((prepare, 'PROJECT_ROOT', root),
                    (prepare, 'STATE_FILE', receipt.with_name('state.json')),
                    (sg, 'PROJECT_ROOT', root), (sg, 'SCOPE_FILE', receipt),
                    (sg, 'SEED_STORE', seeds), (sg.axis, 'PROJECT_ROOT', root)):
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(redirect_stdout(io.StringIO()))
            with patch.object(sys, 'argv', ['prepare', '--scope', 'RAN1', '--build-mode', 'bounded',
                    '--data-kind', 'TS', '--spec', 'RAN1:38.214', '--release', '18']):
                self.assertEqual(prepare.main(), 0)
            previous = receipt.read_bytes()
            scope = json.loads(previous)
            self.assertEqual(list(scope['written']), ['data/inventory/RAN/wg_spec_mapping.json'])
            self.assertEqual(scope['meetings'], {})
            with patch.object(sys, 'argv', ['prepare']):
                self.assertEqual(prepare.main(), 0)
            self.assertEqual(receipt.read_bytes(), previous)
            receipt.with_name('state.json').write_text('{"steps":{"bounded.ts.preflight@RAN1":{"status":"done"}}}')
            with patch.object(sys, 'argv', ['prepare', '--release', '19', '--data-kind', 'TS',
                                          '--spec', 'RAN1:38.214']):
                self.assertEqual(prepare.main(), 2)
            self.assertEqual(receipt.read_bytes(), previous)

    def test_same_selection_reuses_identity_and_full_legacy_schema(self):
        scope = selected_scope()
        self.assertEqual(bs.selection_digest(scope),
                         '198d3eb9737cc1b77985560c5c66e409b840dfba75609d4ea19fc7602533963d')
        material = bs.selection_from_options(previous=scope, wgs=scope['wgs'],
                    requested=scope['requested'])
        self.assertEqual(material, {key: scope[key] for key in ('build_mode', 'selection', 'namespace')})
        legacy = {'wgs': ['RAN1'], 'requested': {'RAN1': None}}
        self.assertEqual(bs.selection_from_options(previous=legacy, wgs=['RAN1'],
                                                  requested={'RAN1': None}), {})
        self.assertEqual(bs.selection_from_options(build_mode='full', wgs=['RAN1'],
                                                  requested={'RAN1': None}), {'build_mode': 'full'})

    def test_new_selection_requires_a_mode_without_inferring_full_from_wg_or_meeting(self):
        for requested, filters in (({'RAN1': None}, {}), ({'RAN1': [115, 115]}, {}),
                ({'RAN1': None}, {'RAN1': {'include': ['TSGR1_115']}})):
            with self.subTest(requested=requested, filters=filters), \
                    self.assertRaisesRegex(Refused, '--build-mode bounded'):
                bs.selection_from_options(wgs=['RAN1'], requested=requested,
                                          meeting_filters=filters)

    def test_legacy_and_explicit_full_scopes_only_inherit_mode_for_the_same_contract(self):
        legacy = {'wgs': ['RAN1'], 'requested': {'RAN1': [110, 110]},
                  'meeting_filters': {'RAN1': {'include': ['TSGR1_110']}},
                  'company_min_tdocs': 10}
        defaults = dict(wgs=legacy['wgs'], requested=legacy['requested'],
                        meeting_filters=legacy['meeting_filters'], company_min_tdocs=10)
        for previous in (legacy, {**legacy, 'build_mode': 'full'}):
            with self.subTest(previous=previous):
                result = bs.selection_from_options(previous=previous, **defaults)
                self.assertEqual(result, {'build_mode': 'full'} if 'build_mode' in previous else {})
                for change in ({'requested': {'RAN1': None}}, {'meeting_filters': {}},
                               {'company_min_tdocs': 1}, {'wgs': ['RAN1', 'RAN2']}):
                    with self.subTest(change=change), self.assertRaisesRegex(Refused, '--build-mode full'):
                        bs.selection_from_options(previous=previous, **{**defaults, **change})
                self.assertEqual(bs.selection_from_options(previous=previous, build_mode='full',
                                 **{**defaults, 'requested': {'RAN1': None}}), {'build_mode': 'full'})

    def test_unsupported_or_ambiguous_selection_is_refused_early(self):
        defaults = dict(build_mode='bounded', data_kinds=['TS'], specs=['RAN1:38.214'],
                        releases=[18], wgs=['RAN1'], requested={'RAN1': None})
        changes = [dict(data_kinds=['CR']), dict(data_kinds=['TS', 'email']),
            dict(wgs=['TSG_RAN'], requested={'TSG_RAN': None}, specs=['TSG_RAN:38.101-1']),
            dict(releases=[17, 18]), dict(releases=[18, 18]), dict(specs=[]),
            dict(specs=['RAN1:38.214', 'RAN1:38.214']), dict(mail_from='2026-01-01'),
            dict(requested={'RAN1': [115, 115]}),
            dict(meeting_filters={'RAN1': {'include': ['TSGR1_115'], 'exclude': []}}),
            dict(build_mode='full')]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(Refused):
                bs.selection_from_options(**{**defaults, **change})

    def test_namespace_and_update_identity_are_scope_bound(self):
        scope = selected_scope()
        bs.require_allowed_spec(scope, 'RAN1', 'TS', '38.214', 'Rel-18')
        for args in [('RAN1', 'TS', '38.213', 18), ('RAN1', 'TS', '38.214', 19),
                     ('RAN1', 'TR', '38.214', 18)]:
            with self.subTest(args=args), self.assertRaises(Refused):
                bs.require_allowed_spec(scope, *args)
        scope['selection']['releases'] = [19]
        with self.assertRaisesRegex(Refused, 'namespace'):
            bs.validate_selection(scope)

    def test_dag_keeps_all_gates_and_cannot_skip_unfinished_dependencies(self):
        graph = sg.load()
        before = deepcopy(graph)
        steps = sg.expand_for_scope(graph, selected_scope())
        self.assertEqual([step.stage_id for step in steps], ['bounded.ts.' + a for a in ts.ACTIONS])
        with self.assertRaisesRegex(ValueError, '선행'):
            sg.require_scope_dependencies(graph, selected_scope(), steps[4:], {'steps': {}})
        sg.require_scope_dependencies(graph, selected_scope(), steps, {'steps': {}})
        next_steps = sg.expand_for_scope(graph, selected_scope('38.213'))
        self.assertNotEqual(steps[0].outputs, next_steps[0].outputs)
        self.assertEqual(graph, before)
        self.assertEqual(sg.expand_for_scope(graph, None), sg.expand(graph))
        graph['bounded_stages'].pop(6)
        with self.assertRaisesRegex(ValueError, '필수 단계'):
            sg.expand_for_scope(graph, selected_scope())

    def test_meeting_dag_is_scoped_to_the_selected_wgs_and_keeps_the_full_graph_unchanged(self):
        import bounded_meetings as meetings
        self.assertEqual(meetings.ACTIONS,
                         ('preflight', 'urls', 'download', 'transform', 'inputs', 'counts', 'jsonld', 'shacl',
                          'provision', 'load', 'parse', 'media', 'metadata', 'embed', 'cq'))
        graph = sg.load()
        original = deepcopy(graph)
        for wg in bs.TDOC_WGS:
            with self.subTest(wg=wg):
                scope = selected_meeting_scope(wg)
                steps = sg.expand_for_scope(graph, scope)
                self.assertEqual([step.stage_id for step in steps],
                                 ['bounded.meetings.' + action for action in meetings.ACTIONS])
                self.assertEqual({step.wg for step in steps}, {wg})
                self.assertTrue(all('TSGR' + wg[-1] + '_115' in step.processing_scope for step in steps))
                receipts = [item['path'] for step in steps for item in step.outputs
                            if '/receipts/' in item['path']]
                self.assertEqual(len(receipts), len(steps))
                self.assertTrue(all(scope['namespace'] in path for path in receipts))
                self.assertTrue(all('{scope_namespace}' not in item['path']
                                    for step in steps for item in [*step.inputs, *step.outputs]))
                self.assertEqual(sg.bounded_registry(graph, scope), graph['bounded_meeting_stages'])
                without_counts = deepcopy(graph)
                without_counts['bounded_meeting_stages'] = [row for row in without_counts['bounded_meeting_stages']
                                                          if row['id'] != 'bounded.meetings.counts']
                with self.assertRaisesRegex(ValueError, '필수 단계'):
                    sg.expand_for_scope(without_counts, scope)
        self.assertEqual(graph, original)
        self.assertEqual(sg.expand_for_scope(graph, None), sg.expand(graph))
        self.assertEqual([step.stage_id for step in sg.expand_for_scope(graph, selected_scope())],
                         ['bounded.ts.' + action for action in ts.ACTIONS])

    def test_meeting_dag_resumes_after_completed_listing_and_refuses_skipped_or_other_wg_dependencies(self):
        graph, scope = sg.load(), selected_meeting_scope()
        steps = sg.expand_for_scope(graph, scope)
        state = {'steps': {step.key: {'status': 'done'} for step in steps[:2]}}
        sg.require_scope_dependencies(graph, scope, steps[:2], {'steps': {}})
        sg.require_scope_dependencies(graph, scope, steps[2:], state)
        for records in ({}, {steps[1].key: {'status': 'failed'}},
                        {'bounded.meetings.urls@RAN2': {'status': 'done'}}):
            with self.subTest(records=records), self.assertRaisesRegex(ValueError, '선행'):
                sg.require_scope_dependencies(graph, scope, steps[2:], {'steps': records})
        foreign = sg.expand_for_scope(graph, selected_scope())[:1]
        with self.assertRaisesRegex(ValueError, 'DAG 밖'):
            sg.require_scope_dependencies(graph, scope, foreign, {'steps': {}})
        for change in ({'run': 'bounded_ts.py'}, {'wgs': ['RAN1']}, {'requires': []},
                       {'args': ['--wg', '{WG}', '--action', 'embed']}):
            altered = deepcopy(graph)
            altered['bounded_meeting_stages'][2].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '처리기|선행'):
                sg.expand_for_scope(altered, scope)

    def test_meeting_manifest_validates_files_scope_folders_and_wg_without_ts_pairs(self):
        with tempfile.TemporaryDirectory(prefix='spectra-meeting-manifest-') as directory:
            root, scope = Path(directory), selected_meeting_scope()
            body = root / 'data/selected.txt'
            body.parent.mkdir()
            body.write_text('synthetic selected meeting content')
            path = bs.work_dir(root, scope, 'RAN1') / 'source-manifest.json'
            path.parent.mkdir(parents=True)
            manifest = {'schema': 1, 'scope_digest': bs.selection_digest(scope),
                        'wg': 'RAN1', 'meetings': scope['meetings']['RAN1'],
                        'files': {'data/selected.txt': file_hash(body)}}
            path.write_text(json.dumps(manifest))
            self.assertEqual(bs.validate_manifest(root, scope, path), manifest)
            metadata = {key: value for key, value in manifest.items() if key != 'meetings'}
            path.write_text(json.dumps(metadata))
            self.assertEqual(bs.validate_manifest(root, scope, path), metadata)
            for change in ({'wg': 'RAN2'}, {'meetings': ['TSGR1_117']}, {'scope_digest': '0' * 64},
                           {'files': {}}, {'files': {'../outside': '0' * 64}},
                           {'files': {'data/selected.txt': '0' * 64}}):
                with self.subTest(change=change), self.assertRaises(Refused):
                    path.write_text(json.dumps({**manifest, **change}))
                    bs.validate_manifest(root, scope, path)
            path.write_text(json.dumps(manifest))
            body.write_text('changed content')
            with self.assertRaisesRegex(Refused, '파일이 바뀌었다'):
                bs.validate_manifest(root, scope, path)


class SyntheticTSTests(unittest.TestCase):
    def setUp(self):
        from docx import Document
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-bounded-ts-')))
        self.scope = selected_scope()
        self.locations = ts.paths(self.root, self.scope)
        directory = self.locations['source'] / '38.214/Rel-18'
        directory.mkdir(parents=True)
        self.document = directory / '38214-i00.docx'
        doc = Document()
        doc.add_paragraph('3GPP TS 38.214 V18.0.0')
        doc.add_paragraph('Technical Specification Group Radio Access Network')
        doc.add_paragraph('Synthetic bounded procedure')
        doc.add_paragraph('(Release 18)')
        doc.add_heading('1 Scope', 1)
        doc.add_paragraph('This synthetic document specifies a bounded test procedure.')
        doc.add_heading('2 Definitions', 1)
        doc.add_paragraph('Synthetic terms are defined for this test.')
        doc.add_heading('2.1 Term', 2)
        doc.add_paragraph('A synthetic term has an explicit local definition.')
        doc.save(self.document)
        self.archive = directory / '38214-i00.zip'
        with zipfile.ZipFile(self.archive, 'w') as bundle:
            bundle.write(self.document, self.document.name)
        self.mapping = self.root / 'data/inventory/RAN/wg_spec_mapping.json'
        ts.save_json(self.root, self.mapping, {'RAN1': {'TS': ['38.214']}})
        self.plan = self.root / 'ontology/config/ts_source_context_splits.json.gz'
        self.plan.parent.mkdir(parents=True, exist_ok=True)
        self.plan.write_bytes(gzip.compress(json.dumps({'records': [], 'sourceSections': []}).encode()))
        downloader = ts.load_module(ts.PHASE0 / 'download_ts_releases.py', 'synthetic_release_downloader')
        contract = {'wg': 'RAN1', 'doc_type': 'TS', 'specs': ['38.214'],
                    'min_release': None, 'max_release': None, 'releases': [18], 'dry_run': False}
        self.receipt = downloader.selection_receipt_path(self.root, 'spec-archive-TS-RAN1', contract, full=False)
        ts.save_json(self.root, self.receipt, {'schema': 1, 'kind': 'release-archive',
            'wg': 'RAN1', 'doc_type': 'TS', 'status': 'complete', 'dry_run': False,
            'mapping_sha256': file_hash(self.mapping), 'selected_specs': ['38.214'],
            'selection': {k: contract[k] for k in ('min_release', 'max_release', 'releases')},
            'specs': [{'spec': '38.214', 'selected_release_finals': [
                {'release': 'Rel-18', 'version': '18.0.0', 'filename': self.archive.name}]}]})
        self.cli = self.stack.enter_context(patch.object(ts, 'run_cli', side_effect=self.original_cli))
        self.stack.enter_context(redirect_stdout(io.StringIO()))

    def original_cli(self, root, relative, *args):
        if relative.name == 'validate_ts_jsonld.py':
            validator = ts.load_module(relative, 'synthetic_original_ts_validator')
            with patch.object(validator, 'PROJECT_ROOT', root), patch.object(sys, 'argv', ['validate', *args]):
                with self.assertRaises(SystemExit) as exit_value:
                    validator.main()
                self.assertEqual(exit_value.exception.code, 0)
        elif relative.name not in {'download_ts_releases.py', 'transform_ts_doc_to_docx.py'}:
            self.fail('Unexpected external process: ' + str(relative))

    def build_body(self):
        ts.download(self.root, self.scope)
        ts.transform(self.root, self.scope)

    def build_instances(self):
        self.build_body()
        ts.references(self.root, self.scope)
        ts.parse(self.root, self.scope)
        ts.jsonld(self.root, self.scope)

    def test_real_cover_parser_jsonld_and_connected_shacl(self):
        self.build_instances()
        source = ts.source_manifest(self.root, self.scope)
        self.assertEqual(source['pairs'][0]['version'], '18.0.0')
        spec = json.loads((self.locations['references'] / 'specs.jsonld').read_text())['@graph'][0]
        self.assertEqual(spec['tdoc:specNumber'], '38.214')
        self.assertEqual(spec['tdoc:specTitle'], 'Synthetic bounded procedure')
        self.assertEqual(spec['@type'], 'tdoc:Spec')
        release = json.loads((self.locations['references'] / 'releases.jsonld').read_text())['@graph'][0]
        self.assertEqual(release['tdoc:releaseName'], 'Rel-18')
        self.assertFalse((self.root / 'ontology/input/spec_titles.json').exists())
        parsed = ts.parsed_documents(self.root, self.scope)
        self.assertEqual([s['sectionId'] for s in parsed[0]['sections']],
                         ['38.214-Rel-18-1', '38.214-Rel-18-2', '38.214-Rel-18-2.1'])
        for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
            target = self.root / 'ontology/schema' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ts.ROOT / 'ontology/schema' / name, target)
        report = ts.shacl(self.root, self.scope)
        self.assertTrue(report['passed'])
        self.assertFalse(report['full_corpus_CQ_executed'])

    def test_original_reference_loader_reads_generated_files_through_declared_mount(self):
        self.build_instances()
        from common import credentials
        from neo4j import GraphDatabase
        queries = []
        driver_context = MagicMock()
        driver = driver_context.__enter__.return_value
        session = driver.session.return_value.__enter__.return_value
        def run(query, params):
            queries.append(query)
            return [SimpleNamespace(data=lambda: {'count': 1})]
        session.run.side_effect = run
        with patch.object(credentials, 'neo4j_auth', return_value=('neo4j', 'synthetic')), \
                patch('dotenv.load_dotenv', return_value=False), \
                patch.object(GraphDatabase, 'driver', return_value=driver_context), \
                patch.object(ts, 'run_cli') as cli:
            report = ts.load(self.root, self.scope)
        self.assertFalse(report['manual_cypher_patch'])
        self.assertIn('load_spec_release_references', report['reference_loader'])
        cli.assert_called_once_with(self.root, ts.FORMAL / 'phase-3/neo4j/01_load_ts_structure.py')
        self.assertEqual(len(queries), 2)
        provisioner = ts.load_module(Path('scripts/common/infra/provision_neo4j_instance.py'),
                                     'synthetic_reference_provisioner')
        with patch.object(provisioner.axis, 'PROJECT_ROOT', self.root):
            plan = provisioner.build_plan('RAN1', 1)
        self.assertEqual(plan['mount_source'], self.locations['references'])
        for query, name, key in zip(queries, ('releases.jsonld', 'specs.jsonld'),
                                    ('tdoc:releaseName', 'tdoc:specNumber')):
            url = sg.axis.import_url('RAN1', 1, name)
            self.assertIn(json.dumps(url), query)
            container_path = Path(plan['import_root']) / urlsplit(url).path.lstrip('/')
            relative = container_path.relative_to(plan['mount_target'])
            actual = json.loads((plan['mount_source'] / relative).read_text())
            self.assertEqual(len(actual['@graph']), 1)
            self.assertIn(key, actual['@graph'][0])
        queries.clear()
        # The optional mount contract leaves the existing full loader default intact.
        sys.modules['bounded_reference_loader'].load_spec_release_references(driver)
        self.assertTrue(all('file:///import/output/instances/phase-1/RAN1/' in query for query in queries))

    def test_reference_artifacts_must_retain_actual_cover_identity_and_title(self):
        self.build_instances()
        target = self.locations['references'] / 'specs.jsonld'
        spec = json.loads(target.read_text())
        spec['@graph'][0]['tdoc:specTitle'] = 'A different title'
        ts.save_json(self.root, target, spec)
        with self.assertRaisesRegex(Refused, 'Phase1 Spec'):
            ts.instance_documents(self.root, self.scope)

    def test_original_vector_parser_consumes_same_verified_body(self):
        self.build_instances()
        original = ts.load_module
        def load(relative, name):
            module = original(relative, name)
            if relative.name == '01_parse_ts_sections.py':
                module.PROJECT_ROOT = self.root
                module.SOURCE_DIR = self.locations['source']
                module.OUTPUT_DIR = self.locations['chunks']
                module._encoder_tokens = lambda value: len(value.split())
                import common.chunker as chunker
                self.stack.enter_context(patch.object(chunker, 'count_tokens', side_effect=lambda value, **_: len(value.split())))
            return module
        with patch.object(ts, 'load_module', side_effect=load):
            result = ts.chunks(self.root, self.scope)
        self.assertEqual(result['documents'], 1)
        rows = ts.chunk_documents(self.root, self.scope)
        self.assertEqual(rows[0]['sourceFiles'], ts.body_manifest(self.root, self.scope)['pairs'][0]['body_files'])
        self.assertTrue(all(ts.kg_section_id('38.214', 'Rel-18', c['sectionId']).startswith('38.214-Rel-18-')
                            for c in rows[0]['chunks']))
        target = self.locations['chunks'] / '38.214/chunks.json'
        document = json.loads(target.read_text())
        document['chunks'][0]['sectionId'] = '38.214-999'
        ts.save_json(self.root, target, document)
        with self.assertRaisesRegex(Refused, 'KG Section'):
            ts.chunk_documents(self.root, self.scope)

    def test_extracted_body_must_match_official_zip_members(self):
        self.document.write_bytes(b'changed after extraction')
        with self.assertRaisesRegex(Refused, 'ZIP.*SHA'):
            ts.download(self.root, self.scope)
        self.assertFalse((self.locations['work'] / 'source-manifest.json').exists())

    def test_official_receipt_mapping_and_selected_pairs_are_bound(self):
        self.mapping.write_text('{}')
        with self.assertRaisesRegex(Refused, '수집 기록'):
            ts.download(self.root, self.scope)

    def test_original_source_context_guard_accepts_actual_sha_and_refuses_changed_review(self):
        self.build_body()
        record = {'edition': ['RAN1', '38.214', 'Rel-18'],
                  'sourceFences': {self.document.relative_to(self.root).as_posix(): file_hash(self.document)}}
        self.plan.write_bytes(gzip.compress(json.dumps({'records': [record]}).encode()))
        report = ts.source_context(self.root, self.scope)
        self.assertEqual(report['editions'][0]['reviewed_records'], 1)
        record['sourceFences'][self.document.relative_to(self.root).as_posix()] = '0' * 64
        self.plan.write_bytes(gzip.compress(json.dumps({'records': [record]}).encode()))
        with self.assertRaisesRegex(Refused, '문맥 계획 SHA'):
            ts.source_context(self.root, self.scope)

    def test_manifest_rejects_added_spec_release_and_changed_body(self):
        self.build_body()
        for name in ('38.213/Rel-18/extra.docx', '38.214/Rel-19/extra.docx'):
            extra = self.locations['source'] / name
            extra.parent.mkdir(parents=True, exist_ok=True)
            extra.write_text('outside')
            with self.subTest(name=name), self.assertRaises(Refused):
                ts.body_manifest(self.root, self.scope)
            extra.unlink()
        self.document.write_bytes(b'changed')
        with self.assertRaisesRegex(Refused, '바뀌었다'):
            ts.body_manifest(self.root, self.scope)

    def test_initial_workspace_preserves_existing_data(self):
        with self.assertRaisesRegex(Refused, '기존 파일'):
            ts.require_empty_workspace(self.root, self.scope)
        self.assertTrue(self.archive.exists())


if __name__ == '__main__':
    unittest.main()
