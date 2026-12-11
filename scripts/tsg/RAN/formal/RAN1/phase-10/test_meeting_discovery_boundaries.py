#!/usr/bin/env python3
"""Meeting discovery rejects files and refuses to discard unique documents."""
import ast
import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
import logging
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[5]
sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common'))
from common.update_runtime import (  # noqa: E402
    UpdateInProgress, update_execution_lock, validate_auto_arguments,
)


def lifecycle_pipeline(wg):
    """실제 main과 자원 정리 함수만 읽고 원격 조회·적재 모듈은 가져오지 않는다."""
    base = HERE.parents[1] / wg / 'phase-10'
    mod = types.ModuleType('synthetic_' + wg)
    mod.__dict__.update(
        argparse=argparse, logging=logging, Path=Path, sys=sys, re=re,
        datetime=datetime, timezone=timezone, json=json, time=time,
        closing=contextlib.closing, contextmanager=contextlib.contextmanager,
        logger=logging.getLogger('synthetic-lifecycle'), EXIT_NOT_READY=3,
        PipelineConfig=object, StateManager=object,
        NewMeeting=types.SimpleNamespace,
        require_tls_verification=lambda value: None,
        requests=types.SimpleNamespace(Session=lambda: None),
        load_config=None, load_state=None, state_path_for_config=None,
        MeetingPipeline=None,
        PROJECT_ROOT=PROJECT_ROOT, UpdateInProgress=UpdateInProgress,
        update_execution_lock=update_execution_lock,
        validate_auto_arguments=validate_auto_arguments,
        write_json_atomic=lambda path, value: path.write_text(json.dumps(value)),
    )
    detector = base / 'core/change_detector.py'
    nodes = [n for n in ast.parse(detector.read_text()).body
             if isinstance(n, ast.ClassDef) and n.name == 'ChangeDetector']
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(detector), 'exec'), mod.__dict__)
    path = base / 'pipelines/meeting_pipeline.py'
    names = {'main', '_init_log_base', '_make_run_dir', '_setup_file_logging',
             '_file_logging_scope', '_append_history'}
    nodes = [n for n in ast.parse(path.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), mod.__dict__)
    return mod


def isolated(filename, names, namespace):
    path = HERE / 'core' / filename
    nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
             if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace


class MeetingDiscoveryBoundaries(unittest.TestCase):
    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)
        ns = isolated('config_loader.py', ['normalize_meeting_id', 'extract_meeting_number'],
                      {'re': re, 'WG': 'RAN1'})
        ns.update(PipelineConfig=object, StateManager=object,
                  NewMeeting=lambda **kwargs: types.SimpleNamespace(**kwargs),
                  logger=logging.getLogger('synthetic-meeting-discovery'))
        isolated('change_detector.py', ['ChangeDetector'], ns)
        self.normalize = ns['normalize_meeting_id']
        self.detector = object.__new__(ns['ChangeDetector'])
        self.detector._config = types.SimpleNamespace(wg='RAN1', meeting_start=1, meeting_end=999)
        self.detector._state = types.SimpleNamespace(get_processed_meetings=lambda: [])

    def test_archive_or_path_names_do_not_become_meetings(self):
        for raw in ['TSGR1_123.zip', 'TSGR1_123.docx', 'TSGR1_123/Docs', 'TSGR1_123?x=1']:
            with self.subTest(raw=raw):
                self.assertEqual('', self.normalize(raw))
        for raw, expected in [('TSGR1_123', 'RAN1#123'), ('TSGR1_123-e', 'RAN1#123'),
                              ('TSGR1_123_eBis', 'RAN1#123bis')]:
            self.assertEqual(expected, self.normalize(raw))

    def test_unique_documents_in_duplicate_folder_stop_selection(self):
        self.detector._scan_ftp_root = lambda: ['TSGR1_123', 'TSGR1_123_e']
        self.detector._list_docs = lambda folder: ({'a.zip', 'b.zip', 'c.zip'} if folder.endswith('_e')
                                                  else {'a.zip', 'unique.zip'})
        with self.assertRaisesRegex(RuntimeError, 'unique.zip'):
            self.detector.scan_new_meetings(check_reports=False)

    def test_subset_folder_can_be_safely_collapsed(self):
        self.detector._scan_ftp_root = lambda: ['TSGR1_123', 'TSGR1_123_e']
        self.detector._list_docs = lambda folder: ({'a.zip', 'b.zip'} if folder.endswith('_e')
                                                  else {'a.zip'})
        found = self.detector.scan_new_meetings(check_reports=False)
        self.assertEqual([('RAN1#123', 'TSGR1_123_e')],
                         [(m.meeting_id, m.ftp_folder) for m in found])

    def _run_main(self, mode, fault=None, scan_fault=None, dry_run=False, wg='RAN1'):
        mod = lifecycle_pipeline(wg)
        root = logging.getLogger()
        handlers, level = list(root.handlers), root.level
        handler_levels = {handler: handler.level for handler in handlers}
        null = logging.NullHandler()
        root.addHandler(null)
        installed = []
        setup = mod._setup_file_logging
        session = types.SimpleNamespace(headers={}, close=unittest.mock.Mock())
        meeting = types.SimpleNamespace(meeting_id=f'{wg}#900', ftp_folder=f'TSGR{wg[-1]}_900',
                                        report_status='COMPLETE')
        found = [] if mode == 'empty' else [meeting]

        def setup_logging(run_dir):
            handler = setup(run_dir)
            installed.append(handler)
            return handler

        def boundary(name, result):
            if fault and fault[0] == name:
                if isinstance(fault[1], BaseException):
                    raise fault[1]
                return fault[1]
            return result

        class Pipeline:
            _deferred = None
            def __init__(self, *args, **kwargs):
                boundary('construct', None)
            def validate(self, **kwargs):
                return boundary('validate', (True, ''))
            def validate_task(self, task):
                return boundary('validate_task', (True, ''))
            def run_task(self, task):
                return boundary('run_task', True)
            def run_all(self, **kwargs):
                return boundary('run_all', True)
            def _get_task_results(self):
                return {}

        try:
            with tempfile.TemporaryDirectory() as temporary, contextlib.ExitStack() as stack:
                base = Path(temporary)
                config = types.SimpleNamespace(wg=wg, logs_dir=base / 'logs', ftp_verify_ssl=True)
                argv = ['pipeline', '--auto'] if mode in ('auto', 'empty') else ['pipeline', f'{wg}#900']
                if mode == 'task':
                    argv += ['--task', '1']
                if dry_run:
                    argv += ['--dry-run']
                stack.enter_context(patch.object(sys, 'argv', argv))
                stack.enter_context(patch.object(mod, 'load_config', return_value=config))
                stack.enter_context(patch.object(mod, 'PROJECT_ROOT', base))
                stack.enter_context(patch.object(tempfile, 'gettempdir', return_value=str(base)))
                stack.enter_context(patch.object(mod, 'load_state', return_value=object()))
                stack.enter_context(patch.object(mod, 'state_path_for_config', return_value=base / 'state.json'))
                stack.enter_context(patch.object(mod.requests, 'Session', return_value=session))
                stack.enter_context(patch.object(mod.ChangeDetector, 'scan_new_meetings',
                                                side_effect=scan_fault, return_value=found))
                stack.enter_context(patch.object(mod, 'MeetingPipeline', Pipeline))
                stack.enter_context(patch.object(mod, '_setup_file_logging', side_effect=setup_logging))
                append = mod._append_history
                stack.enter_context(patch.object(mod, '_append_history',
                                                side_effect=lambda *a: (boundary('history', None), append(*a))[-1]))
                result = None
                try:
                    with contextlib.redirect_stderr(io.StringIO()):
                        mod.main()
                except BaseException as error:
                    result = error
                self.assertEqual(set(root.handlers), set(handlers + [null]))
                self.assertTrue(all(handler.stream is None for handler in installed))
                self.assertEqual(root.level, level)
                self.assertEqual(session.close.call_count, int(mode in ('auto', 'empty')))
                self.assertEqual(len(installed), int(not dry_run and mode != 'empty' and scan_fault is None))
                if dry_run:
                    self.assertFalse(config.logs_dir.exists())
                return result
        finally:
            for handler in list(root.handlers):
                if handler not in handlers:
                    root.removeHandler(handler)
                    handler.close()
            root.setLevel(level)
            for handler, handler_level in handler_levels.items():
                handler.setLevel(handler_level)

    def test_actual_auto_scan_closes_session_on_empty_failure_interrupt_and_retry(self):
        for error in (None, RuntimeError('scan failed'), ValueError('invalid scan'), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                actual = self._run_main('empty', scan_fault=error)
                if isinstance(error, RuntimeError):
                    self.assertIsInstance(actual, SystemExit)
                    self.assertEqual(actual.code, 1)
                elif error is not None:
                    self.assertIsInstance(actual, type(error))
                else:
                    self.assertIsNone(actual)
                self.assertIsNone(self._run_main('empty'))

    def test_actual_main_logging_closes_on_errors_interrupts_and_retry(self):
        for mode, point in (('manual', 'validate'), ('manual', 'run_all'),
                            ('task', 'validate_task'), ('task', 'run_task'),
                            ('task', 'history'), ('auto', 'construct'), ('auto', 'run_all')):
            for error in (OSError('injected'), KeyboardInterrupt()):
                with self.subTest(mode=mode, point=point, error=type(error).__name__):
                    self.assertIsInstance(self._run_main(mode, fault=(point, error)), type(error))
                    self.assertIsNone(self._run_main(mode))

    def test_actual_main_rejected_and_dry_run_paths(self):
        for mode, point, value in (('manual', 'validate', (False, 'invalid')),
                                   ('task', 'validate_task', (False, 'invalid task')),
                                   ('task', 'run_task', False), ('auto', 'run_all', False)):
            with self.subTest(mode=mode, point=point):
                result = self._run_main(mode, fault=(point, value))
                self.assertIsInstance(result, SystemExit)
                self.assertEqual(result.code, 1)
        for mode in ('manual', 'task', 'auto'):
            self.assertIsNone(self._run_main(mode, dry_run=True))

    def _logging_faults(self, wg):
        mod = lifecycle_pipeline(wg)
        root = logging.getLogger()
        handlers, level = list(root.handlers), root.level
        real_handler = logging.FileHandler
        for point in ('setup', 'close'):
            for error in (OSError('logging failed'), KeyboardInterrupt()):
                owned = []
                def create(*args, **kwargs):
                    handler = real_handler(*args, **kwargs)
                    owned.append(handler)
                    return handler
                with self.subTest(point=point, error=type(error).__name__), tempfile.TemporaryDirectory() as tmp:
                    try:
                        with patch.object(logging, 'FileHandler', side_effect=create):
                            with self.assertRaises(type(error)):
                                if point == 'setup':
                                    with patch.object(mod.logger, 'info', side_effect=error):
                                        with mod._file_logging_scope(Path(tmp)):
                                            self.fail('setup should raise')
                                else:
                                    with mod._file_logging_scope(Path(tmp)):
                                        real_close = owned[-1].close
                                        def close():
                                            real_close()
                                            raise error
                                        owned[-1].close = close
                        self.assertEqual(root.handlers, handlers)
                        self.assertEqual(root.level, level)
                        self.assertTrue(all(handler.stream is None for handler in owned))
                    finally:
                        for handler in owned:
                            root.removeHandler(handler)
                            handler.close = real_handler.close.__get__(handler)
                            real_handler.close(handler)
                        root.setLevel(level)

    def test_actual_file_logging_setup_and_close_faults_restore_root(self):
        self._logging_faults('RAN1')

    def test_lifecycle_fixture_uses_real_shared_execution_lock(self):
        mod = lifecycle_pipeline('RAN1')
        self.assertIs(mod.update_execution_lock, update_execution_lock)
        self.assertIs(mod.validate_auto_arguments, validate_auto_arguments)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            with patch.object(tempfile, 'gettempdir', return_value=str(base)):
                with update_execution_lock(base, 'RAN1'):
                    with self.assertRaises(UpdateInProgress):
                        with mod.update_execution_lock(base, 'RAN1'):
                            self.fail('concurrent acquisition must be refused')
                # An interrupted or finished owner releases the same actual lock.
                with mod.update_execution_lock(base, 'RAN1'):
                    pass

    def test_other_wg_main_and_session_cleanup(self):
        for wg in ('RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for mode, fault, scan_fault, dry_run in (
                    ('manual', None, None, False),
                    ('manual', ('validate', OSError('injected')), None, False),
                    ('auto', ('construct', KeyboardInterrupt()), None, False),
                    ('empty', None, ValueError('invalid scan'), False),
                    ('empty', None, None, False),
                    ('task', ('history', OSError('history failed')), None, False),
                    ('auto', None, None, True)):
                with self.subTest(wg=wg, mode=mode, fault=fault, scan_fault=scan_fault,
                                  dry_run=dry_run):
                    result = self._run_main(mode, fault=fault, scan_fault=scan_fault,
                                            dry_run=dry_run, wg=wg)
                    expected = fault[1] if fault else scan_fault
                    if expected is None:
                        self.assertIsNone(result)
                    else:
                        self.assertIsInstance(result, type(expected))
            with self.subTest(wg=wg, stage='logging setup and close failures'):
                self._logging_faults(wg)


if __name__ == '__main__':
    unittest.main()
