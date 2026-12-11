#!/usr/bin/env python3
"""회의 추가 계획·부분 실패·재개·초기 자료 보존을 합성 자료로 검사한다.

Spec: docs/common/process/internal_update_guide.md 제한 회의 추가 구축.
Ontology: 회의·TDoc 신원과 누적 KG·VDB 출처를 대조한다.
Cycle: 초기 완료 fixture → 다음 회의 계획 → 추가 세대 → 재시도.
배경: 초기 완료 계약이 부분 실패나 범위 확장으로 덮어써지지 않도록 검사한다.
사용: PYTHONDONTWRITEBYTECODE=1 python3 -B test_bounded_meeting_update.py
LLM·네트워크·실제 DB·모델 호출 없음. DB checkpoint와 처리기만 격리한다.
"""
from contextlib import ExitStack, nullcontext, redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import bounded_meeting_update as update
import bounded_scope as bs
import stage_graph as sg
from bootstrap_runtime import Refused, file_manifest


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-update-')))
        self.here = self.root / 'scripts/common/bootstrap'
        seeds = self.here / 'seeds'
        seeds.mkdir(parents=True)
        for number in range(1, 6):
            (seeds / f'meeting_list_ran{number}.txt').write_text(
                '\n'.join(f'TSGR{number}_{value}' for value in range(114, 119)) + '\n')
        self.stack.enter_context(patch.object(update, 'HERE', self.here))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.scope = self.write_initial('RAN1')

    def write(self, path: Path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content) if isinstance(content, dict) else content, encoding='utf-8')
        return path

    def write_initial(self, wg):
        folder = f'TSGR{wg[-1]}_115'
        source = sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=self.root)
        meeting_list = self.write(source / 'meeting_list.txt', folder + '\n')
        self.source = self.write(source / folder / 'Docs/one.zip', 'original archive')
        self.derived = self.write(sg.axis.tree_path('corpus', wg=wg, doc_type='meetings',
                                 slot='derived', root=self.root) / folder / 'Docs/one.docx', 'original converted')
        self.list_file = self.write(sg.axis.tree_path('ontology_input', wg=wg, doc_type='meetings',
                                   root=self.root) / 'TDoc_List' / f'TDoc_List_{folder}.xlsx', 'original list')
        self.count_file = self.write(self.root / f'logs/common/bootstrap/formal-p1-contracts/{wg}/expected-counts.json',
                                     {'fixture': 'initial immutable count contract'})
        scope = {'wgs': [wg], 'requested': {wg: [115, 115]}, 'company_min_tdocs': 10,
                 'full': False, 'meetings': {wg: [folder]},
                 'written': file_manifest(self.root, [meeting_list])}
        scope.update(bs.selection_from_options(build_mode='bounded', data_kinds=['tdoc'],
                     wgs=[wg], requested=scope['requested']))
        self.scope_path = self.write(self.root / update.SCOPE, scope)
        self.resources = {'neo4j': {'id': 'fixture-store', 'nodes': 1}, 'qdrant': {'count': 1}}
        self.initial = {'context': {'scope': scope},
                        'steps': {step.key: {'status': 'done', 'exit': 0}
                                  for step in sg.expand_for_scope(sg.load(), scope)},
                        'artifacts': file_manifest(self.root, [self.source, self.derived, self.list_file]),
                        'resources': deepcopy(self.resources)}
        self.state_path = self.write(self.root / update.INITIAL_STATE, self.initial)
        work = bs.work_dir(self.root, scope, wg)
        self.write(work / 'receipts/cq.json', {'result': {'passed': True}})
        return scope

    def proposed(self, text='RAN1:116-116', **kwargs):
        return update.plan(self.root, scope_option=text, **kwargs)

    def mocks_for_execute(self, *, fail_vectors=False, mutate_source=False):
        import run_bootstrap as runtime
        import bounded_meetings as meetings
        import common.operation_targets as targets
        import common.update_runtime as locks
        import resource_preflight as resource
        self.calls = []
        wg = self.scope['wgs'][0]
        config = SimpleNamespace(wg=wg, source_manifest=None, qdrant_host='localhost', qdrant_port=6333,
                                 qdrant_tdoc_collection=sg.axis.qdrant_collection(wg, 'tdoc_chunks'))
        normalizer = update.load_normalizer(wg)
        owner = self

        class Worker:
            def __init__(self, config, state, meeting_id, *, ftp_folder):
                self.folder = ftp_folder

            def _task_1_collect(self, *, tdoc_only):
                owner.assertTrue(tdoc_only)
                owner.calls.append(('collect', self.folder))
                base = sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=owner.root)
                owner.write(base / self.folder / 'Docs/new.zip', 'new archive')
                if mutate_source:
                    owner.source.write_text('unapproved mutation')
                return {'downloaded': 1}

            def _task_2_kg_tdoc(self, *, before_load):
                before_load()
                owner.calls.append(('kg', self.folder))
                owner.resources['neo4j']['nodes'] += 1
                return {'tdocs': 2}

            def _task_4_vdb_tdoc(self, *, workers):
                owner.assertEqual(workers, 1)
                owner.calls.append(('vectors', self.folder))
                if fail_vectors:
                    raise Refused('fixture interruption')
                owner.resources['qdrant']['count'] += 1
                return {'points': 1}

        module = SimpleNamespace(load_config=lambda: config, MeetingPipeline=Worker,
                                 normalize_meeting_id=normalizer)
        for obj, name, value in (
            (runtime, 'resource_checkpoint', lambda: deepcopy(self.resources)),
            (runtime, 'child_env', lambda: {}),
            (update, 'load_pipeline', lambda root, group: module),
            (update, 'attach_runner', lambda *args: None),
            (update, 'check_model_identity', lambda state: None),
            (update, 'code_manifest', lambda root: {'fixture.py': 'stable'}),
            (targets, 'canonical_neo4j_errors', lambda config, group: []),
            (locks, 'update_execution_lock', lambda root, group: nullcontext()),
            (resource, 'preflight', lambda **kwargs: {'environment': {}}),
            (resource, 'runtime_monitor', lambda *args: lambda: None),
            (meetings, 'source_manifest', lambda *args: {'files': file_manifest(self.root, [self.source])}),
            (meetings, 'body_manifest', lambda *args: {'files': file_manifest(self.root, [self.derived])}),
            (update, 'validate_connected', lambda *args: {'passed': True}),
            (update, 'run_connected', lambda *args: update.validate_connected(args[0], wg)),
            (update, 'validate_cumulative', lambda *args: {'passed': True, 'vector_chunks': 2}),
            (update, 'run_cq', lambda *args: {'passed': True, 'vector_chunks': 2}),
        ):
            self.stack.enter_context(patch.object(obj, name, value))

    def test_plan_is_read_only_and_never_connects_to_services(self):
        before = file_manifest(self.root, [path for path in self.root.rglob('*') if path.is_file()])
        with patch('socket.socket', side_effect=AssertionError('plan cannot open a socket')):
            result = self.proposed('RAN1:116-117')
        self.assertEqual(result['selection']['meetings'], ['TSGR1_116', 'TSGR1_117'])
        self.assertEqual((result['execute'], result['writes'], result['network']), (False, 0, 0))
        self.assertEqual(before, file_manifest(self.root, [path for path in self.root.rglob('*') if path.is_file()]))

    def test_future_exact_folder_works_for_all_five_wgs_without_seed_edit(self):
        for wg in bs.TDOC_WGS:
            with self.subTest(wg=wg):
                self.scope = self.write_initial(wg)
                seed = self.here / 'seeds' / f'meeting_list_{wg.lower()}.txt'
                before = seed.read_bytes()
                result = self.proposed(wg, meetings=[f'{wg}:TSGR{wg[-1]}_999-e'])
                self.assertEqual(result['selection']['meeting_ids'], [f'{wg}#999'])
                self.assertEqual(result['selection']['meetings'], [f'TSGR{wg[-1]}_999-e'])
                self.assertEqual(seed.read_bytes(), before)

    def test_unbounded_open_ranges_existing_or_noncanonical_targets_refused(self):
        for text, kwargs in [('RAN1', {}), ('RAN1:116-', {}), ('RAN1:-117', {}),
                ('RAN1:115-115', {}), ('RAN2:116-116', {}), ('RAN1:117-999', {}),
                ('RAN1', {'meetings': ['RAN1:TSGR1_116/../../elsewhere']}),
                ('RAN1', {'meetings': ['RAN1:TSGR2_116']}),
                ('RAN1', {'meetings': ['RAN1:TSGR1_116', 'RAN1:TSGR1_116-e']})]:
            with self.subTest(text=text, kwargs=kwargs), self.assertRaises((Refused, ValueError)):
                self.proposed(text, **kwargs)

    def test_partial_initial_done_records_are_not_completed_build(self):
        self.initial['steps'] = {next(iter(self.initial['steps'])): {'status': 'done', 'exit': 0}}
        self.write(self.state_path, self.initial)
        with self.assertRaisesRegex(Refused, '모든 단계'):
            self.proposed()

    def test_initial_stage_done_with_nonzero_exit_is_refused(self):
        self.initial['steps'][next(iter(self.initial['steps']))]['exit'] = 1
        self.write(self.state_path, self.initial)
        with self.assertRaises(Refused):
            self.proposed()

    def test_execute_appends_separate_generation_and_preserves_initial_contracts(self):
        self.mocks_for_execute()
        immutable = file_manifest(self.root, [self.scope_path, self.state_path, self.source,
                                            self.derived, self.list_file, self.count_file])
        result = update.execute(self.root, self.proposed())
        self.assertTrue(result['passed'])
        self.assertEqual(result['coverage'], 'tdoc_only')
        self.assertEqual([kind for kind, _ in self.calls], ['collect', 'kg', 'vectors'])
        self.assertEqual(immutable, file_manifest(self.root, [self.root / path for path in immutable]))
        history = update.read_json(self.root, update.history_path(self.root, self.scope))
        self.assertNotIn('active', history)
        self.assertIn(str(self.count_file.relative_to(self.root)), history['frozen'])
        self.assertEqual(history['completed'][0]['meetings'], ['TSGR1_116'])
        with self.assertRaisesRegex(Refused, '이미 구축'):
            self.proposed()
        self.assertEqual(self.proposed('RAN1:117-117')['cumulative_meetings']['RAN1'],
                         ['TSGR1_115', 'TSGR1_116', 'TSGR1_117'])

    def check_resource_policy(self, overrides, expected_reserve):
        """실제 자원 검사와 기록을 사용하고 DB·daemon 조회만 합성한다."""
        import run_bootstrap as runtime
        import resource_budget
        import resource_preflight as resource
        real_preflight, real_monitor = resource.preflight, resource.runtime_monitor
        real_attach = update.attach_runner
        self.mocks_for_execute()
        venv = self.here / '.venv-cpu'
        self.write(venv / '.spectra-python-profile.json', {'schema': 1, 'profile': 'cpu'})
        source_env = {'VIRTUAL_ENV': str(self.root / 'other/.venv'), **overrides}
        original_env = dict(source_env)
        environments, monitors, preflight_args = [], [], []

        def checked_preflight(**kwargs):
            environments.append(kwargs['environ'])
            preflight_args.append(kwargs)
            return real_preflight(**kwargs)

        def checked_monitor(root, environment, env):
            self.assertIs(env, environments[0])
            check = real_monitor(root, environment, env)
            monitors.append(check)
            return check

        with patch.object(runtime, 'child_env', return_value=source_env), \
                patch.object(sys, 'prefix', str(venv)), \
                patch.object(resource, 'preflight', side_effect=checked_preflight), \
                patch.object(resource, 'runtime_monitor', side_effect=checked_monitor), \
                patch.object(resource, 'collect_storage_paths', return_value={'paths': {'fixture': str(self.root)}}), \
                patch.object(resource_budget, 'memory_snapshot', return_value={'available_bytes': 16 * 1024 ** 3}) as memory, \
                patch.object(update, 'attach_runner', wraps=real_attach) as attach:
            self.assertTrue(update.execute(self.root, self.proposed())['passed'])
            env = environments[0]
            policy = resource_budget.read_policy(env)
            self.assertEqual(policy['minimum_available_bytes'], expected_reserve)
            self.assertEqual(env['SPECTRA_INSTALL_PROFILE'], 'cpu')
            for key, value in overrides.items():
                self.assertEqual(env[key], value)
            checkpoint = json.loads(preflight_args[0]['state_path'].read_text())
            self.assertEqual(checkpoint['contract']['policy']['minimum_available_bytes'], expected_reserve)
            self.assertEqual(checkpoint['contract']['policy']['minimum_free_bytes'], policy['minimum_free_bytes'])
            self.assertEqual(checkpoint['contract']['policy']['maximum_new_bytes'], policy['maximum_new_bytes'])
            self.assertEqual(len(attach.call_args_list), 3)
            self.assertTrue(all(call.args[3] is env for call in attach.call_args_list))
            self.assertEqual(source_env, original_env)
            memory.return_value = {'available_bytes': expected_reserve - 1}
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, 'memory_budget_exceeded'):
                monitors[0]()
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, 'memory_budget_exceeded'):
                real_preflight(**preflight_args[0])
            changed = {**preflight_args[0], 'environ': {**env,
                       'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': str(expected_reserve + 1)}}
            with self.assertRaisesRegex(ValueError, 'resource_checkpoint_contract_changed'):
                real_preflight(**changed)

    def test_direct_update_applies_default_memory_reserve_to_preflight_monitor_and_children(self):
        self.check_resource_policy({}, 2 * 1024 ** 3)

    def test_direct_update_preserves_explicit_memory_and_disk_budgets(self):
        self.check_resource_policy({'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': str(3 * 1024 ** 3),
                                    'SPECTRA_MIN_FREE_BYTES': '1048576',
                                    'SPECTRA_MAX_NEW_BYTES': '33554432',
                                    'SPECTRA_INSTALL_PROFILE': 'cpu'}, 3 * 1024 ** 3)

    def test_direct_update_profile_override_must_match_actual_python_environment(self):
        venv = self.here / '.venv-cpu'
        self.write(venv / '.spectra-python-profile.json', {'schema': 1, 'profile': 'cpu'})
        runtime = SimpleNamespace(child_env=lambda: {'SPECTRA_INSTALL_PROFILE': 'gpu'})
        with self.assertRaisesRegex(ValueError, 'python_environment_profile_mismatch'):
            update.resource_environment(runtime, venv)

    def test_partial_failure_requires_retry_and_does_not_repeat_completed_stages(self):
        self.mocks_for_execute(fail_vectors=True)
        proposal = self.proposed()
        with self.assertRaisesRegex(Refused, 'fixture interruption'):
            update.execute(self.root, proposal)
        history = update.read_json(self.root, update.history_path(self.root, self.scope))
        self.assertEqual(history['active']['done'], ['collect:TSGR1_116', 'kg'])
        with self.assertRaisesRegex(Refused, '--retry'):
            update.execute(self.root, self.proposed())
        self.mocks_for_execute()
        result = update.execute(self.root, self.proposed(), retry=True)
        self.assertTrue(result['passed'])
        self.assertEqual(self.calls, [('vectors', 'TSGR1_116')])

    def test_source_mutation_is_detected_and_cannot_be_accepted_by_retry(self):
        self.mocks_for_execute(mutate_source=True)
        with self.assertRaisesRegex(Refused, '보존 원문'):
            update.execute(self.root, self.proposed())
        with self.assertRaisesRegex(Refused, '보존 원문'):
            update.execute(self.root, self.proposed(), retry=True)

    def test_initial_contract_change_after_plan_is_refused_before_load(self):
        self.mocks_for_execute()
        proposal = self.proposed()
        self.initial['extra'] = 'changed after planning'
        self.write(self.state_path, self.initial)
        with patch.object(update, 'load_pipeline', side_effect=AssertionError('must refuse before load')):
            with self.assertRaisesRegex(Refused, '계획을 확인한 뒤'):
                update.execute(self.root, proposal)
        self.assertEqual(self.calls, [])

    def test_company_filter_must_match_current_kg_and_preserve_attachment_fallback(self):
        metadata = {'R1-260001': {'title': 'Parent title', 'sources': ['Company A', 'Company B']},
                    'R1-260001x': {'title': '', 'sources': []}}
        update.validate_company_sources([
            {'tdocNumber': 'R1-260001x', 'source': ['Company B', 'Company A']}], metadata)
        with self.assertRaisesRegex(Refused, '제출 회사'):
            update.validate_company_sources([
                {'tdocNumber': 'R1-260001x', 'source': ['Old Company']}], metadata)
        # 원래 파서와 같이 자체 제목이 있는 첨부는 부모 회사 목록으로 덮지 않는다.
        metadata['R1-260001x']['title'] = 'Attachment title'
        update.validate_company_sources([{'tdocNumber': 'R1-260001x', 'source': []}], metadata)
        with self.assertRaises(Refused):
            update.validate_company_sources([
                {'tdocNumber': 'R1-260001x', 'source': 'Company A'}], metadata)

    def test_connected_shacl_failure_prevents_kg_write_and_stays_retryable(self):
        self.mocks_for_execute()
        with patch.object(update, 'validate_connected', side_effect=Refused('connected SHACL fixture')):
            with self.assertRaisesRegex(Refused, 'connected SHACL'):
                update.execute(self.root, self.proposed())
        self.assertEqual(self.resources['neo4j']['nodes'], 1)
        self.assertEqual(self.calls, [('collect', 'TSGR1_116')])
        self.assertTrue(update.execute(self.root, self.proposed(), retry=True)['passed'])

    def test_internal_cq_requires_inherited_bootstrap_lock_before_any_network(self):
        with patch.object(update, 'inherited_lock_fd', return_value=None):
            with self.assertRaisesRegex(Refused, '상속된 구축 잠금'):
                update.check_active_generation(self.root, 'unowned-generation')

    def test_child_execution_inherits_lock_and_uses_resource_monitor_and_private_log(self):
        import run_bootstrap as runtime
        script = self.write(self.root / 'fixture-child.py',
            'import os\nprint("password=fixture-secret")\n'
            'assert os.fstat(int(os.environ["SPECTRA_BOOTSTRAP_LOCK_FD"]))\n'
            'print("##METRICS##{\\"points\\": 1}")\n')
        directory = self.root / 'private-stage'
        directory.mkdir()
        worker = SimpleNamespace(_METRICS_MARKER='##METRICS##')
        monitor = Mock()
        with update.bootstrap_lock(self.root):
            env = {**os.environ, 'NEO4J_PASSWORD': 'fixture-secret'}
            update.attach_runner(worker, self.root, directory, env, monitor, runtime)
            result = worker._run_script(script)
        self.assertEqual(result, {'points': 1})
        self.assertGreaterEqual(monitor.call_count, 2)
        log = next(directory.glob('*.log'))
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        self.assertNotIn('fixture-secret', log.read_text())

    def test_public_cli_does_not_print_unexpected_exception_values(self):
        stream = io.StringIO()
        with patch.object(sys, 'argv', ['update', '--scope', 'RAN1:116-116']), \
                patch.object(update, 'plan', side_effect=ValueError('password=fixture-secret')), \
                redirect_stderr(stream):
            self.assertEqual(update.main(), 1)
        self.assertIn('ValueError', stream.getvalue())
        self.assertNotIn('fixture-secret', stream.getvalue())

    def test_before_load_child_allows_phase1_outputs_but_refuses_source_mutation(self):
        generated = sg.axis.tree_path('ontology_instances', wg='RAN1', phase=1,
                                      root=self.root) / 'tdocs.jsonld'
        generated = str(generated.relative_to(self.root))
        source = str(self.source.relative_to(self.root))
        update.verify_phase1_changes(self.root, 'RAN1', {generated: 'before', source: 'same'},
                                     {generated: 'after', source: 'same'})
        with self.assertRaisesRegex(Refused, '생성 영역 밖'):
            update.verify_phase1_changes(self.root, 'RAN1', {generated: 'before', source: 'before'},
                                         {generated: 'after', source: 'changed'})


if __name__ == '__main__':
    unittest.main()
