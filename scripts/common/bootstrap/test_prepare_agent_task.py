#!/usr/bin/env python3
"""test_prepare_agent_task.py — 작업팩의 증거·덮어쓰기 보호·CLI 전달을 검증한다.

Spec: docs/common/process/internal_agent_guide.md.
Ontology: 해당 없음 (에이전트 작업 전달).
Cycle: 사내 배포 준비.
배경: 작업 준비를 답변 완료로 오인하거나 기존 케이스를 덮어쓰지 않도록 한다.
사용: python -m unittest discover -s scripts/common/bootstrap -p test_prepare_agent_task.py
LLM 호출: 0건. 외부 CLI는 mock으로 대체한다.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import prepare_agent_task as task


class AgentTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for relative in {task.COMMON_GUIDE, *(x for paths in task.REFERENCES.values() for x in paths)}:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('fixture doctrine\n')
        self.input = self.root / 'question.md'
        self.input.write_text('질문: 표준 근거를 확인하세요.\n', encoding='utf-8')
        self.output = self.root / 'logs/task'

    def prepare(self, kind='answer', case_id='local_case'):
        return task.prepare(kind, self.input, case_id, self.output, self.root)

    def test_original_input_and_rules_are_hashed(self):
        path = self.prepare()
        manifest = json.loads((path.parent / 'task.json').read_text())
        self.assertEqual(manifest['input_sha256'], hashlib.sha256(self.input.read_bytes()).hexdigest())
        self.assertEqual((path.parent / 'input.md').read_bytes(), self.input.read_bytes())
        self.assertEqual(manifest['status'], 'prepared')
        self.assertEqual(manifest['case_dir'], 'docs/capability/answer/cases/local_case')
        for reference in manifest['references']:
            self.assertEqual(reference['sha256'], hashlib.sha256((self.root / reference['path']).read_bytes()).hexdigest())
        self.assertFalse((self.root / manifest['case_dir']).exists())

    def test_feature_pack_uses_current_pipeline(self):
        content = self.prepare('feature-planning').read_text()
        self.assertIn('scripts/capability/feature-planning/run_case.py', content)
        self.assertIn('--case-id local_case', content)
        self.assertIn('PENDING', content)
        self.assertIn('synthesis.json 수정 → synthesize.py 재렌더링', content)
        self.assertIn('--close --evidence-workflow', content)

    def write_evidence_input(self, kind):
        if kind == 'answer-maintenance':
            def unit(text, edition):
                return {'unit_id': 'rule', 'text': text,
                        'provenance': {'source_id': 'local-rule', 'edition': edition,
                                       'locator': 'synthetic-clause',
                                       'sha256': hashlib.sha256(text.encode()).hexdigest()}}
            value = {'schema': 1, 'question': 'What happens when enabled?', 'context': 'Enabled.',
                     'old_answer': 'Retain the value.', 'old_units': [unit('Retain the value.', 'OLD')],
                     'new_units': [unit('Retain and report the value.', 'NEW')]}
        else:
            value = {'question': 'What happens when enabled?', 'initial_answer': 'Retain the value.',
                     'source_units': [{'unit_id': 'rule', 'document_id': 'local-rule', 'version': 'NEW',
                                       'locator': 'synthetic-clause', 'native_text': 'When enabled, retain the value.',
                                       'text': 'When enabled, retain the value.'}],
                     'initial_unit_ids': ['rule'], 'added_unicode_character_budget': 0}
        self.input.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return value

    def test_evidence_kinds_validate_json_preserve_input_and_use_answer_case_paths(self):
        for kind, mode in task.EVIDENCE_KINDS.items():
            with self.subTest(kind=kind):
                self.output = self.root / 'logs' / kind
                original = self.write_evidence_input(kind)
                raw = self.input.read_bytes()
                path = self.prepare(kind)
                manifest = json.loads(path.with_name('task.json').read_text())
                self.assertEqual(path.with_name('input.json').read_bytes(), raw)
                self.assertFalse(path.with_name('input.md').exists())
                self.assertEqual(json.loads(path.with_name('input.json').read_text()), original)
                self.assertEqual(manifest['input_sha256'], hashlib.sha256(raw).hexdigest())
                self.assertEqual(manifest['case_dir'], 'docs/capability/answer/cases/local_case')
                self.assertEqual(manifest['input_file'], 'input.json')
                self.assertEqual(manifest['workflow_mode'], mode)
                self.assertEqual(manifest['workflow_dir'], f'logs/{kind}/workflow')
                self.assertFalse((self.root / manifest['case_dir']).exists())
                self.assertFalse((self.root / manifest['workflow_dir']).exists())
                content = path.read_text()
                self.assertIn(f'--mode {mode}', content)
                self.assertIn(f'--input logs/{kind}/input.json', content)
                self.assertIn(f'--output logs/{kind}/workflow', content)
                self.assertNotIn('--runner-config APPROVED_JSON_CONFIG', content)
                self.assertIn('--resume --response SESSION_RESPONSE_JSON', content)
                self.assertIn('awaiting_session_result(종료 코드 4)', content)
                self.assertIn('response_template', content)
                self.assertIn('현재 대화에서 다음 명령을 실행', content)
                self.assertIn('approved_agent_codex_json.json', content)
                self.assertIn('--seal-answer --evidence-workflow', content)
                self.assertIn('ready_for_independent_review', content)
                self.assertIn('독립적인 최초 답변 생성과 구분', content)
                self.assertIn('실제 로컬 검색·KG 조회', content)
                self.assertNotIn('Retain and report the value.', content)

    def test_evidence_input_must_be_strict_json_and_validate_before_any_output(self):
        for kind in task.EVIDENCE_KINDS:
            for raw in ('not JSON', '{"question":"one","question":"two"}',
                        '{"question":"one","value":NaN}', '{"question":"one","value":1e9999}', '{}'):
                with self.subTest(kind=kind, raw=raw):
                    self.input.write_text(raw)
                    with self.assertRaises(ValueError):
                        self.prepare(kind)
                    self.assertFalse(self.output.exists())

    def test_evidence_source_mismatch_or_initial_supply_error_rejects_before_writing(self):
        for kind in task.EVIDENCE_KINDS:
            with self.subTest(kind=kind):
                value = self.write_evidence_input(kind)
                if kind == 'answer-maintenance':
                    value['new_units'][0]['text'] += 'changed without updating the digest'
                else:
                    value['initial_unit_ids'] = ['unknown-source']
                self.input.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    self.prepare(kind)
                self.assertFalse(self.output.exists())

    def test_evidence_kinds_preserve_existing_answer_case(self):
        existing = self.root / 'docs/capability/answer/cases/local_case'
        existing.mkdir(parents=True)
        retained = existing / 'existing.md'
        retained.write_text('original')
        for kind in task.EVIDENCE_KINDS:
            with self.subTest(kind=kind):
                self.write_evidence_input(kind)
                with self.assertRaisesRegex(ValueError, '케이스가 이미'):
                    self.prepare(kind)
                self.assertEqual(retained.read_text(), 'original')
                self.assertFalse(self.output.exists())

    def test_evidence_kinds_do_not_dispatch_models_during_preparation(self):
        for kind in task.EVIDENCE_KINDS:
            with self.subTest(kind=kind), patch.object(task, 'invoke') as invoke:
                self.output = self.root / 'logs' / kind
                self.write_evidence_input(kind)
                self.prepare(kind)
                invoke.assert_not_called()

    def test_venv_interpreter_remains_venv_symlink_in_pack_and_child_environment(self):
        executable = self.root / 'scripts/common/bootstrap/.venv/bin/python'
        executable.parent.mkdir(parents=True)
        executable.symlink_to(sys.executable)
        with patch.object(task.sys, 'executable', str(executable)), \
                patch.object(task.sys, 'prefix', str(executable.parent.parent)), \
                patch.object(task.sys, 'base_prefix', '/system-python'), \
                patch.dict(task.os.environ, {'PATH':'/system-bin'}, clear=True):
            path = self.prepare('feature-planning')
            env = task.runner_env()
        self.assertIn('scripts/common/bootstrap/.venv/bin/python scripts/capability/feature-planning/run_case.py', path.read_text())
        self.assertEqual(json.loads(path.with_name('task.json').read_text())['python_executable'], 'scripts/common/bootstrap/.venv/bin/python')
        self.assertEqual(env['PATH'].split(os.pathsep), [str(executable.parent), '/system-bin'])
        self.assertEqual(env['VIRTUAL_ENV'], str(executable.parent.parent))

    def test_report_pack_uses_local_report_contract(self):
        path = self.prepare('report')
        self.assertIn('--no-llm', path.read_text())
        manifest = json.loads((path.parent / 'task.json').read_text())
        self.assertEqual(manifest['case_dir'], 'logs/capability/answer/reports/local_case')

    def test_status_is_read_only_and_cli_return_is_separate_from_acceptance(self):
        path = self.prepare()
        before = path.with_name('task.json').read_bytes()
        result = task.task_status(path.parent, self.root)
        self.assertTrue(result['inputs_unchanged'])
        self.assertEqual(result['execution']['state'], 'not_run')
        self.assertEqual(path.with_name('task.json').read_bytes(), before)
        task.record_execution(path.parent, 'returned', exit_code=0)
        result = task.task_status(path.parent, self.root)
        self.assertEqual(result['preparation'], 'prepared')
        self.assertEqual(result['execution']['state'], 'returned')
        self.assertEqual(result['acceptance'], 'requires_artifact_audit_and_independent_review')
        self.input.write_text('changed source input')
        # A task pack retains the copied input. Editing the original is harmless.
        self.assertTrue(task.task_status(path.parent, self.root)['inputs_unchanged'])
        path.with_name('input.md').write_text('changed task input')
        self.assertFalse(task.task_status(path.parent, self.root)['inputs_unchanged'])

    def test_status_rejects_reference_escape_and_detects_changed_rules(self):
        path = self.prepare()
        (self.root / task.REFERENCES['answer'][0]).write_text('changed rules')
        self.assertFalse(task.task_status(path.parent, self.root)['inputs_unchanged'])
        manifest = path.with_name('task.json')
        value = json.loads(manifest.read_text())
        value['input_file'] = '../outside.md'
        manifest.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, '범위'):
            task.task_status(path.parent, self.root)

    def test_report_pack_uses_session_results_with_optional_cli_and_data_only_boundary(self):
        path = self.prepare('report')
        content = path.read_text()
        self.assertIn('SPECTRA_AGENT_RUNNER_CONFIG', content)
        self.assertIn('approved_agent_codex_json.json', content)
        self.assertIn('approved_agent_claude_json.json', content)
        self.assertIn('SPECTRA_REPORT_AGENT_MODE=session', content)
        self.assertIn('별도 CLI 자동 위임을 선택한 경우에만 SPECTRA_REPORT_AGENT_MODE=cli', content)
        self.assertIn('출력된 request.json·prompt.txt를 현재 대화에서 읽으세요', content)
        self.assertIn('response.json', content)
        self.assertIn('종료 코드 4', content)
        self.assertIn('SPECTRA_REPORT_AGENT_LOG_DIR=logs/capability/answer/reports/local_case/agent-calls', content)
        self.assertIn('완성 보고서는 --no-llm 없이', content)
        self.assertIn('이 모드에서는 에이전트 판단', content)
        self.assertIn('독립 검토자', content)
        self.assertIn('returned 값이나 생성기의 exit 0만으로', content)
        manifest = json.loads(path.with_name('task.json').read_text())
        reference = next(x for x in manifest['references'] if x['path'].endswith('/approved_report_agent.py'))
        self.assertEqual(reference['sha256'], hashlib.sha256((self.root / reference['path']).read_bytes()).hexdigest())
        self.assertFalse((self.root / manifest['case_dir']).exists())

    def test_existing_pack_is_preserved(self):
        path = self.prepare()
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(path.read_bytes(), original)

    def test_existing_final_case_is_preserved(self):
        (self.root / 'docs/capability/answer/cases/local_case').mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_pack_cannot_create_or_add_files_under_final_case_trees(self):
        for relative in ('docs/capability/answer/cases/local_case',
                         'docs/capability/feature-planning/cases/existing/new_task',
                         'logs/capability/answer/reports/existing/new_task'):
            with self.subTest(relative=relative):
                output = self.root / relative
                output.parent.mkdir(parents=True, exist_ok=True)
                with self.assertRaises(ValueError):
                    task.prepare('answer', self.input, 'local_case', output, self.root)
                self.assertFalse(output.exists())

    def test_source_and_repository_root_outputs_are_rejected_without_writes(self):
        before = {p.relative_to(self.root).as_posix(): p.read_bytes()
                  for p in self.root.rglob('*') if p.is_file()}
        for relative in ('scripts/common/bootstrap/agent_tasks/local_case',
                         'ontology/config/agent_tasks/local_case', 'agent_tasks/local_case'):
            with self.subTest(relative=relative), self.assertRaisesRegex(ValueError, 'logs 내부'):
                task.prepare('answer', self.input, 'local_case', self.root / relative, self.root)
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): p.read_bytes()
                                 for p in self.root.rglob('*') if p.is_file()})
        self.assertFalse((self.root / 'ontology').exists())
        self.assertFalse((self.root / 'agent_tasks').exists())

    def test_logs_link_to_source_is_rejected_before_any_output_write(self):
        source = self.root / 'scripts/common/bootstrap'
        source.mkdir(parents=True, exist_ok=True)
        logs = self.root / 'logs'
        logs.mkdir()
        link = logs / 'agent_tasks'
        link.symlink_to(source, target_is_directory=True)
        before = sorted(p.name for p in source.iterdir())
        with self.assertRaisesRegex(ValueError, 'logs 내부'):
            task.prepare('answer', self.input, 'local_case', link / 'local_case', self.root)
        self.assertEqual(before, sorted(p.name for p in source.iterdir()))
        link.unlink()
        logs.rmdir()
        logs.symlink_to(source, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'logs 내부'):
            task.prepare('answer', self.input, 'local_case', logs / 'local_case', self.root)
        self.assertEqual(before, sorted(p.name for p in source.iterdir()))

    def test_existing_feature_retrieval_log_id_is_preserved(self):
        log = self.root / 'logs/capability/feature-planning/local_case/step0_feature_resolve.json'
        log.parent.mkdir(parents=True)
        log.write_text('{"original": true}')
        with self.assertRaises(ValueError):
            self.prepare('feature-planning')
        self.assertEqual(log.read_text(), '{"original": true}')
        self.assertFalse(self.output.exists())

    def test_traversal_id_rejected_before_output(self):
        with self.assertRaises(ValueError):
            self.prepare(case_id='../existing')
        self.assertFalse(self.output.exists())

    def test_missing_rule_rejected_before_output(self):
        (self.root / task.COMMON_GUIDE).unlink()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_empty_input_rejected(self):
        self.input.write_text('   \n')
        with self.assertRaises(ValueError):
            self.prepare()

    def test_runner_config_is_argv_and_preserves_literal_characters(self):
        config = self.root / 'runner.json'
        config.write_text(json.dumps({'argv': ['approved-cli', 'literal $(echo secret); argument']}))
        self.assertEqual(task.runner_argv(config), ['approved-cli', 'literal $(echo secret); argument'])
        config.write_text('{"argv": "shell command"}')
        with self.assertRaises(ValueError):
            task.runner_argv(config)

    def test_prepare_does_not_invoke_runner(self):
        with patch.object(task, 'ROOT', self.root), \
             patch.object(task, 'prepare', return_value=self.root / 'task.md'), \
             patch.object(task, 'invoke') as run:
            rc = task.main(['--kind', 'answer', '--input', str(self.input), '--case-id', 'local_case', '--output', str(self.output)])
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_explicit_run_uses_stdin_cwd_and_propagates_exit(self):
        config = self.root / 'runner.json'
        config.write_text('{"argv": ["approved-cli", "--stdin"]}')
        prepared = self.prepare()
        with patch.object(task, 'ROOT', self.root), patch.object(task, 'prepare', return_value=prepared), \
             patch.object(task, 'invoke', return_value=subprocess.CompletedProcess([], 7)) as run:
            rc = task.main(['--kind', 'answer', '--input', str(self.input), '--case-id', 'local_case',
                            '--output', str(self.output), '--runner-config', str(config), '--run'])
        self.assertEqual(rc, 7)
        self.assertEqual(run.call_args.args[0], ['approved-cli', '--stdin'])
        self.assertEqual(run.call_args.kwargs['input'], prepared.read_text())
        self.assertEqual(run.call_args.kwargs['cwd'], self.root)
        self.assertFalse(run.call_args.kwargs['capture_output'])
        self.assertEqual(run.call_args.kwargs['env']['PATH'].split(os.pathsep)[0], str(Path(task.sys.executable).absolute().parent))
        self.assertNotIn('shell', run.call_args.kwargs)

    def test_launch_failure_and_user_interrupt_have_distinct_execution_states(self):
        config = self.root / 'runner.json'
        config.write_text('{"argv": ["approved-cli", "--stdin"]}')
        prepared = self.prepare()
        arguments = ['--kind', 'answer', '--input', str(self.input), '--case-id', 'local_case',
                     '--output', str(self.output), '--runner-config', str(config), '--run']
        for error, expected_state in ((OSError('fixture launcher secret'), 'failed'),
                                      (KeyboardInterrupt(), 'interrupted')):
            with self.subTest(state=expected_state), patch.object(task, 'ROOT', self.root), \
                    patch.object(task, 'prepare', return_value=prepared), \
                    patch.object(task, 'invoke', side_effect=error), redirect_stderr(io.StringIO()):
                if isinstance(error, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        task.main(arguments)
                else:
                    self.assertEqual(task.main(arguments), 2)
            value = json.loads(prepared.with_name('task.json').read_text())
            self.assertEqual(value['status'], 'prepared')
            self.assertEqual(value['execution']['state'], expected_state)
            self.assertIsNone(value['execution']['exit_code'])
            self.assertNotIn('fixture launcher secret', json.dumps(value))
            self.assertEqual(task.task_status(prepared.parent, self.root)['acceptance'],
                             'requires_artifact_audit_and_independent_review')

    def test_builtin_json_missing_or_duplicate_modes_stop_before_pack_or_call(self):
        invalid_modes = [[], ['--mode', 'json'], ['--mode=json'], ['--mode'],
                         ['--mode', 'task', '--mode', 'task'],
                         ['--mode', 'task', '--mode=json'],
                         ['--mode=json', '--mode=task'],
                         ['--mode', 'task', '--m=json']]
        config = self.root / 'runner.json'
        for agent in ('claude', 'codex'):
            for modes in invalid_modes:
                with self.subTest(agent=agent, modes=modes):
                    argv = ['python3', 'scripts/common/bootstrap/approved_cli_runner.py',
                            '--agent', agent, *modes]
                    config.write_text(json.dumps({'argv': argv}))
                    with patch.object(task, 'ROOT', self.root), \
                            patch.object(task, 'prepare') as prepare, \
                            patch.object(task, 'invoke') as invoke, redirect_stderr(io.StringIO()):
                        rc = task.main(['--kind', 'answer', '--input', str(self.input),
                                        '--case-id', 'local_case', '--output', str(self.output),
                                        '--runner-config', str(config), '--run'])
                    self.assertEqual(rc, 2)
                    prepare.assert_not_called()
                    invoke.assert_not_called()
                    self.assertFalse(self.output.exists())
                    self.assertFalse((self.root / 'docs/capability/answer/cases/local_case').exists())

    def test_both_builtin_task_runners_accept_explicit_task_mode(self):
        prepared = self.prepare()
        config = self.root / 'runner.json'
        for agent in ('claude', 'codex'):
            for modes in (['--mode', 'task'], ['--mode=task']):
                with self.subTest(agent=agent, modes=modes):
                    argv = ['python3', 'scripts/common/bootstrap/approved_cli_runner.py',
                            '--agent', agent, *modes]
                    config.write_text(json.dumps({'argv': argv}))
                    with patch.object(task, 'ROOT', self.root), \
                            patch.object(task, 'prepare', return_value=prepared), \
                            patch.object(task, 'invoke', return_value=subprocess.CompletedProcess([], 0)) as invoke:
                        rc = task.main(['--kind', 'answer', '--input', str(self.input),
                                        '--case-id', 'local_case', '--output', str(self.output),
                                        '--runner-config', str(config), '--run'])
                    self.assertEqual(rc, 0)
                    self.assertEqual(invoke.call_args.args[0], argv)
                    self.assertEqual(invoke.call_args.kwargs['input'], prepared.read_text())

    def test_custom_runner_keeps_its_own_mode_and_literal_adapter_argument(self):
        prepared = self.prepare()
        config = self.root / 'runner.json'
        for argv in (['approved-cli', '--mode', 'json'],
                     ['approved-cli', '--input-name', 'approved_cli_runner.py'],
                     ['python3', 'company_runner.py', '--input-name', 'approved_cli_runner.py']):
            with self.subTest(argv=argv):
                config.write_text(json.dumps({'argv': argv}))
                with patch.object(task, 'ROOT', self.root), \
                        patch.object(task, 'prepare', return_value=prepared), \
                        patch.object(task, 'invoke', return_value=subprocess.CompletedProcess([], 0)) as invoke:
                    rc = task.main(['--kind', 'answer', '--input', str(self.input),
                                    '--case-id', 'local_case', '--output', str(self.output),
                                    '--runner-config', str(config), '--run'])
                self.assertEqual(rc, 0)
                self.assertEqual(invoke.call_args.args[0], argv)


if __name__ == '__main__':
    unittest.main()
