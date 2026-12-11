#!/usr/bin/env python3
"""Offline entrypoint/output regressions; subprocesses and stores are synthetic."""
from contextlib import redirect_stdout
import io
import sys
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_case


class RunCaseContract(unittest.TestCase):
    def step(self, case, rc=0):
        with patch.object(run_case.subprocess, 'call', return_value=rc), redirect_stdout(io.StringIO()):
            return run_case.run_step(run_case.LAST_STEP, '6', 'synthesize.py', None, 'synthetic',
                                     'feature', 'synthetic', case, [], True)

    def test_complete_and_partial_final_artifacts(self):
        names = (run_case.synthesize.SCOPE_NAME, run_case.synthesize.PLAN_NAME,
                 run_case.synthesize.LEDGER_NAME, run_case.synthesize.LOG_NAME)
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            self.assertEqual(self.step(case)['rc'], 1)
            for name in names[:-1]: (case/name).write_text('synthetic')
            self.assertEqual(self.step(case)['missing_artifacts'], [names[-1]])
            (case/names[-1]).write_text('')
            self.assertEqual(self.step(case)['rc'], 1)
            (case/names[-1]).write_text('{}')
            self.assertTrue(self.step(case)['stale_output'])
            def fresh(*args, **kwargs):
                (case/names[-1]).write_text('{"fresh":true}')
                return 0
            with patch.object(run_case.subprocess, 'call', side_effect=fresh), redirect_stdout(io.StringIO()):
                result = run_case.run_step(run_case.LAST_STEP, '6', 'synthesize.py', None, 'synthetic', 'feature', 'synthetic', case, [], True)
            self.assertEqual(result['rc'], 0)

    def test_child_failure_stays_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.step(Path(tmp), 7)['rc'], 7)

    def test_child_bytecode_and_step_arguments(self):
        args = run_case._argv(0, 'feature_resolve.py', 'feature', 'case', Path('/synthetic'), ['anchor'], False)
        self.assertEqual(args[1], '-B')
        self.assertEqual(args[-2:], ['--anchor', 'anchor'])
        final = run_case._argv(6, 'synthesize.py', 'feature', 'case', Path('/synthetic'), [], True)
        self.assertIn('--case-dir', final)
        self.assertEqual(final[-2:], ['--feature', 'feature'])


    def test_unchanged_old_step_output_does_not_imply_new_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); output = root/'step.json'; output.write_text('old')
            with patch.object(run_case, 'log_dir', return_value=root), \
                    patch.object(run_case.subprocess, 'call', return_value=0), redirect_stdout(io.StringIO()):
                result = run_case.run_step(1, '1', 'layer_sweep.py', output.name, 'synthetic', '', 'synthetic', root, [], False)
            self.assertEqual(result['rc'], 1)
            self.assertTrue(result['stale_output'])
            self.assertEqual(output.read_text(), 'old')
            def update(*args, **kwargs):
                output.write_text('new')
                return 0
            with patch.object(run_case, 'log_dir', return_value=root), \
                    patch.object(run_case.subprocess, 'call', side_effect=update), redirect_stdout(io.StringIO()):
                result = run_case.run_step(1, '1', 'layer_sweep.py', output.name, 'synthetic', '', 'synthetic', root, [], False)
            self.assertEqual(result['rc'], 0)


    def test_invalid_resume_and_identity_never_start_child_or_create_logs(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run_case.planning_common, 'PROJECT_ROOT', Path(tmp)):
            for argv in (['run', '--case-id','../escape','--case-dir',tmp,'--close'],
                         ['run','--case-id','missing','--case-dir',tmp,'--resume-step','1']):
                with self.subTest(argv=argv), patch.object(sys, 'argv', argv), patch.object(run_case.subprocess, 'call') as child, redirect_stdout(io.StringIO()):
                    self.assertEqual(run_case.main(), 2)
                    child.assert_not_called()
            self.assertFalse((Path(tmp)/'logs').exists())

    def test_resume_feature_mismatch_fails_and_matching_resume_dispatches_once(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run_case.planning_common, 'PROJECT_ROOT', Path(tmp)):
            root = Path(tmp); log = run_case.log_dir('fixture')
            (log/run_case.synthesize.STEP_FILES['step0'][0]).write_text(json.dumps({'feature_keyword':'stored'}))
            for feature, expected in (('different',2), ('stored',0), ('',0)):
                argv=['run','--case-id','fixture','--case-dir',tmp,'--resume-step','1','--stop-step','1']
                if feature: argv += ['--feature', feature]
                with self.subTest(feature=feature), patch.object(sys, 'argv', argv), patch.object(run_case, 'run_step', return_value={'rc':0,'step':1,'module':'mock','seconds':0}) as step, redirect_stdout(io.StringIO()):
                    self.assertEqual(run_case.main(), expected)
                    self.assertEqual(step.call_count, 0 if expected else 1)
                    if not expected: self.assertEqual(step.call_args.args[5], 'stored')

    def test_close_cli_preserves_explicit_directory_and_bytecode_flag(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, 'argv', ['run','--case-id','fixture','--case-dir',tmp,'--close']), patch.object(run_case.subprocess, 'call', return_value=0) as child, redirect_stdout(io.StringIO()):
            self.assertEqual(run_case.main(),0)
            self.assertEqual(child.call_args.args[0][1], '-B')
            self.assertEqual(child.call_args.args[0][-3:], ['--case-dir', tmp, '--close'])

    def test_malformed_resume_input_never_dispatches_and_recovers_after_repair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run_case.planning_common, 'PROJECT_ROOT', Path(tmp)):
            path = run_case.log_dir('fixture') / run_case.synthesize.STEP_FILES['step0'][0]
            argv = ['run', '--case-id', 'fixture', '--case-dir', tmp,
                    '--resume-step', '1', '--stop-step', '1']
            payloads = [json.dumps({'feature_keyword': value}).encode('utf-8')
                        for value in (None, True, 7, [], {}, '', '   ')]
            payloads += [b'[]', b'{"feature_keyword":', b'\xff\xfe']
            for payload in payloads:
                path.write_bytes(payload)
                with self.subTest(payload=payload), patch.object(sys, 'argv', argv), \
                        patch.object(run_case, 'run_step') as child, redirect_stdout(io.StringIO()):
                    self.assertEqual(run_case.main(), 2)
                    child.assert_not_called()
                self.assertEqual(path.read_bytes(), payload)
            path.write_text('{"feature_keyword":"repaired"}', encoding='utf-8')
            with patch.object(sys, 'argv', argv), patch.object(run_case, 'run_step',
                    return_value={'rc': 0, 'step': 1, 'module': 'mock', 'seconds': 0}) as child, \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(run_case.main(), 0)
                self.assertEqual(child.call_count, 1)
                self.assertEqual(child.call_args.args[5], 'repaired')


    def test_close_requires_all_artifacts_before_stamping(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp); synth = run_case.synthesize
            (case/synth.PLAN_NAME).write_text('Complete synthetic plan')
            log = case/synth.LOG_NAME; log.write_text('{"provenance":{}}')
            original = log.read_bytes()
            with self.assertRaises(FileNotFoundError): synth.close_case(case)
            self.assertEqual(log.read_bytes(), original)
            (case/synth.SCOPE_NAME).write_text('Complete synthetic scope')
            (case/synth.LEDGER_NAME).write_text('')
            with self.assertRaises(FileNotFoundError): synth.close_case(case)
            self.assertEqual(log.read_bytes(), original)
            (case/synth.LEDGER_NAME).write_text('Complete synthetic ledger')
            self.assertTrue(synth.close_case(case)['closed'])
            self.assertEqual(json.loads(log.read_text())['provenance']['answer_sha256'], run_case.hashlib.sha256((case/synth.PLAN_NAME).read_bytes()).hexdigest())


    def test_empty_new_intermediate_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def empty(*args, **kwargs):
                (root/'step.json').write_bytes(b'')
                return 0
            with patch.object(run_case, 'log_dir', return_value=root), patch.object(run_case.subprocess, 'call', side_effect=empty), redirect_stdout(io.StringIO()):
                result=run_case.run_step(1,'1','mock.py','step.json','synthetic','','fixture',root,[],False)
            self.assertEqual(result['rc'],1)


if __name__ == '__main__': unittest.main(verbosity=2)
