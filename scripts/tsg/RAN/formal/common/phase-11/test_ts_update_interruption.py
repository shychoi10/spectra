#!/usr/bin/env python3
"""TS update cancellation restores deleted scopes and preserves the interruption."""
import ast
import contextlib
from datetime import datetime, timezone
import io
import importlib.util
import json
import logging
from pathlib import Path
import socket
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))


class UpdateInterruption(unittest.TestCase):
    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def test_ran1_actual_parse_contract_holds_delete_and_retries(self):
        base = ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-11'
        def load(name, path):
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            return module
        task = load('_actual_ts_kg_contract', base / 'tasks/ts_kg.py')
        state_module = load('_actual_ts_kg_state', base / 'core/state_ext.py')
        valid = dict(spec_number='38.211', release='Rel-19', stats={'sections': 1},
                     sections=[{'sectionId': '38.211-Rel-19-1'}])
        bad = [dict(valid, stats={'sections': count}) for count in (-1, '0', True, 0)]
        bad += [dict(valid, sections=[]), dict(valid, spec_number='38.999'),
                dict(valid, release='Rel-18'), [], dict(valid, stats=[]), dict(valid, sections={})]
        for document in bad:
            with self.subTest(document=document), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = root / 'input'
                source.mkdir()
                (source / 'fixture.docx').write_bytes(b'synthetic incoming document')
                parsed = root / 'parsed'
                parsed.mkdir()
                output = parsed / 'ts_38.211_Rel-19.json'
                output.write_text(json.dumps(document))
                events = []
                class Result:
                    def __iter__(self): return iter([])
                    def single(self): return {'cnt': 1}
                class Session:
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                    def begin_transaction(self): return self
                    def commit(self): events.append('commit')
                    def run(self, query, **kwargs):
                        if 'DETACH DELETE' in query:
                            events.append('delete')
                        return Result()
                driver = types.SimpleNamespace(verify_connectivity=lambda: None,
                    session=Session, close=lambda: events.append('close'))
                config = types.SimpleNamespace(ts_scope_specs=['38.211'], wg_name='RAN1',
                    get_ts_docx_dir=lambda number: source, parsed_dir=lambda kind: parsed,
                    neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic')
                state = state_module.Phase11StateManager(root / 'state.json')
                with patch.object(task.GraphDatabase, 'driver', return_value=driver), \
                     patch.object(task, 'find_cover_docx', return_value=source / 'fixture.docx'), \
                     patch.object(task, 'detect_release_version', return_value=('Rel-19', '19.0.0')), \
                     patch.object(task, 'existing_source_version', return_value=None), \
                     patch.object(task, 'require_unbound_sections'), \
                     patch.object(task, 'TS_DIR', root / 'TS'), \
                     patch.object(task, 'capture_external_edges', return_value=[]), \
                     patch.object(task, 'edge_capture_paths', return_value=(root / 'capture.json', root / 'pending.json')), \
                     patch.object(task, 'run_release_parse', return_value=True), \
                     patch.object(task, 'run_jsonld_generation', return_value=True) as jsonld, \
                     patch.object(task, 'validate_ts_inputs', return_value=True), \
                     patch.object(task, 'run_neo4j_load', return_value=True) as loader, \
                     patch.object(task, 'snapshot_ts_scope', return_value={'nodes': [], 'rels': []}), \
                     patch.object(task, 'repoint_external_edges', return_value={'recreated': 0, 'dropped': 0, 'unmatched': 0, 'by_rel': {}}), \
                     patch.object(task.subprocess, 'run', side_effect=AssertionError('child denied')), \
                     contextlib.redirect_stdout(io.StringIO()):
                    result = task.run_ts_kg(config, state, ['38.211'])
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertNotIn('delete', events)
                    self.assertEqual(events, ['close'])
                    jsonld.assert_not_called()
                    loader.assert_not_called()
                    self.assertFalse(state.is_ts_task_completed('38.211', 1))
                    output.write_text(json.dumps(valid))
                    for _ in range(2):
                        result = task.run_ts_kg(config, state, ['38.211'])
                        self.assertEqual(result['status'], 'SUCCESS')
                        self.assertTrue(state.is_ts_task_completed('38.211', 1))
                    self.assertEqual(events.count('delete'), 6)
                    self.assertEqual(events.count('close'), 3)

    def test_ts_build_gate_runs_structure_then_shacl_and_handles_failures(self):
        from ts_structure_reconcile import validate_ts_inputs
        import subprocess
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            config = types.SimpleNamespace(wg_name=wg,
                phase_script=lambda phase, directory, filename: ROOT / 'synthetic' / filename)
            for failures, expected, calls in (([0, 0], True, 2), ([1], False, 1), ([0, 1], False, 2)):
                results = [types.SimpleNamespace(returncode=code, stdout='synthetic', stderr='') for code in failures]
                with self.subTest(wg=wg, failures=failures), patch('subprocess.run', side_effect=results) as run, \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(validate_ts_inputs(config, ROOT), expected)
                    self.assertEqual(run.call_count, calls)
                    validator = ('validate_release_integrity.py' if wg in ('RAN4', 'RAN5')
                                 else 'validate_ts_jsonld.py')
                    self.assertTrue(run.call_args_list[0].args[0][1].endswith(validator))
                    self.assertEqual(run.call_args_list[0].args[0][-2:], ['--wg', wg])
                    if calls == 2:
                        self.assertEqual(run.call_args_list[1].args[0][-4:], ['--wg', wg, '--phase', '3'])
            for error in (OSError('synthetic launch error'), subprocess.TimeoutExpired('synthetic', 1)):
                with self.subTest(wg=wg, error=type(error).__name__), \
                     patch('subprocess.run', side_effect=error), contextlib.redirect_stdout(io.StringIO()):
                    self.assertFalse(validate_ts_inputs(config, ROOT))

    def task_module(self, wg):
        """WG별 core import를 분리하고 실제 TS-1 진입점을 읽습니다."""
        directory = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11'
        importlib.import_module('neo4j')
        with patch.dict(sys.modules), patch.object(sys, 'path', [str(directory), *sys.path]):
            for name in tuple(sys.modules):
                if name == 'core' or name.startswith('core.'):
                    del sys.modules[name]
            spec = importlib.util.spec_from_file_location(f'_ts_gate_{wg}', directory / 'tasks/ts_kg.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

    def test_actual_five_wg_gates_precede_scope_writes_and_preserve_dry_run(self):
        """실제 TS-1과 공유 검사를 실행하고 자식 프로세스·그래프 I/O만 대체합니다."""
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for scenario in ('success', 'checkpoint_success', 'checkpoint_tamper',
                             'structure_fail', 'shacl_fail',
                             'structure_interrupt', 'shacl_interrupt', 'dry_run'):
                with self.subTest(wg=wg, scenario=scenario), tempfile.TemporaryDirectory() as temp:
                    task, root, events = self.task_module(wg), Path(temp), []
                    (root / 'ts_38.211_Rel-19.json').write_text(json.dumps({
                        'spec_number': '38.211', 'release': 'Rel-19',
                        'stats': {'sections': 1}, 'sections': [{'sectionId': '38.211-Rel-19-1'}]}))
                    config = types.SimpleNamespace(wg_name=wg, ts_scope_specs=['38.211'],
                        parsed_dir=lambda kind: root, neo4j_uri='bolt://synthetic.invalid:17687',
                        neo4j_user='synthetic', neo4j_password='synthetic-secret', neo4j_database='neo4j',
                        qdrant_host='synthetic.invalid', qdrant_port=16333,
                        phase_script=lambda phase, folder, filename: ROOT / 'scripts/tsg/RAN/formal'
                            / wg / f'phase-{phase}' / folder / filename)
                    class Session:
                        def __enter__(self): return self
                        def __exit__(self, *args): pass
                        def begin_transaction(self): return self
                        def commit(self): events.append('commit')
                        def run(self, *args, **kwargs):
                            return types.SimpleNamespace(single=lambda: {'cnt': 1})
                    driver = types.SimpleNamespace(verify_connectivity=lambda: None,
                        session=Session, close=lambda: events.append('close'))
                    state = types.SimpleNamespace(reopen_ts=Mock(),
                        complete_ts_task=Mock(side_effect=lambda *args: events.append('complete')))
                    validator = ('validate_release_integrity.py' if wg in ('RAN4', 'RAN5')
                                 else 'validate_ts_jsonld.py')
                    checkpoint = {'manifest': 'fixture/manifest.json', 'sha256': '1' * 64}
                    def reference_gate(config, root, driver, validate):
                        if not validate(config, root):
                            return False
                        return checkpoint if scenario.startswith('checkpoint_') else True
                    commands = []
                    def child(command, **kwargs):
                        name = Path(command[1]).name
                        stage = {validator: 'structure', 'validate_formal_shacl.py': 'shacl',
                                 'parse_ts_docx.py': 'parse', 'generate_ts_jsonld.py': 'jsonld',
                                 '01_load_ts_structure.py': 'load'}[name]
                        commands.append((stage, command, kwargs))
                        events.append(stage)
                        if scenario == stage + '_interrupt':
                            raise KeyboardInterrupt('synthetic gate interruption')
                        return types.SimpleNamespace(returncode=int(scenario == stage + '_fail'),
                                                     stdout='', stderr='synthetic validation failure')
                    def delete(*args, **kwargs):
                        if not kwargs.get('dry_run'):
                            events.append('delete')
                        return dict(sections_deleted=1, tables_deleted=0, figures_deleted=0)
                    def snapshot(*args):
                        events.append('snapshot')
                        return {'nodes': [], 'rels': []}
                    with patch.object(task.GraphDatabase, 'driver', return_value=driver), \
                         patch.object(task, 'find_cover_docx', return_value=root / 'synthetic.docx'), \
                         patch.object(task, 'detect_release_version', return_value=('Rel-19', '19.0.0')), \
                         patch.object(task, 'existing_source_version', return_value=None), \
                         patch.object(task, 'require_unbound_sections'), \
                         patch.object(task, 'sync_source', return_value=dict(new_release_dir=False, copied=[], removed=[])), \
                         patch.object(task, 'capture_external_edges', return_value=[]), \
                         patch.object(task, 'edge_capture_paths', return_value=(root / 'capture', root / 'pending')), \
                         patch.object(task, 'delete_ts_from_kg', side_effect=delete), \
                         patch.object(task, 'snapshot_ts_scope', side_effect=snapshot), \
                         patch.object(task, 'repoint_external_edges', return_value=dict(recreated=0, dropped=0,
                                                                                      unmatched=0, by_rel={})), \
                         patch('ts_update_references.validate_and_load_references',
                               side_effect=reference_gate), \
                         patch('ts_update_references.reference_checkpoint', return_value=(
                               dict(checkpoint, sha256='2' * 64) if scenario == 'checkpoint_tamper' else checkpoint)), \
                         patch.object(task.subprocess, 'run', side_effect=child), \
                         contextlib.redirect_stdout(io.StringIO()):
                        if scenario.endswith('_interrupt'):
                            with self.assertRaisesRegex(KeyboardInterrupt, 'synthetic gate interruption'):
                                task.run_ts_kg(config, state, ['38.211'])
                        else:
                            result = task.run_ts_kg(config, state, ['38.211'], dry_run=scenario == 'dry_run')
                            self.assertEqual(result['status'], 'FAILED' if scenario.endswith(('_fail', '_tamper'))
                                             else 'SUCCESS')
                    self.assertEqual(events[-1], 'close')
                    if scenario in ('success', 'checkpoint_success', 'checkpoint_tamper'):
                        expected = ['parse'] + ([] if wg in ('RAN4', 'RAN5') else ['jsonld'])
                        expected += ['structure', 'shacl', 'snapshot', 'delete', 'commit', 'load']
                        expected += ([] if scenario == 'checkpoint_tamper' else ['complete']) + ['close']
                        self.assertEqual(events, expected)
                        if scenario == 'checkpoint_tamper':
                            state.complete_ts_task.assert_not_called()
                            self.assertIn('checkpoint', result['reason'])
                        else:
                            details = {'version': '19.0.0', 'release': 'Rel-19'}
                            if scenario == 'checkpoint_success':
                                details['reference_inputs'] = checkpoint
                                self.assertEqual(result['reference_inputs'], checkpoint)
                            state.complete_ts_task.assert_called_once_with('38.211', 1, details)
                    else:
                        for mutation in ('snapshot', 'delete', 'commit', 'load', 'complete'):
                            self.assertNotIn(mutation, events)
                        state.complete_ts_task.assert_not_called()
                        if scenario == 'dry_run':
                            self.assertEqual(events, ['close'])
                            state.reopen_ts.assert_not_called()
                        elif scenario.startswith('structure_'):
                            self.assertNotIn('shacl', events)
                    for stage, command, kwargs in commands:
                        if stage in ('structure', 'shacl'):
                            self.assertEqual(command[2:], ['--wg', wg, '--phase', '3']
                                             if stage == 'shacl' else ['--wg', wg])
                            self.assertEqual(kwargs, dict(cwd=str(ROOT), capture_output=True,
                                                          text=True, timeout=1800))

    def test_all_wg_ts_loader_receives_selected_endpoint_and_child_environment(self):
        import subprocess
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                source = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/tasks/ts_kg.py'
                node = next(n for n in ast.parse(source.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'run_neo4j_load')
                config = types.SimpleNamespace(wg_name=wg, neo4j_uri='bolt://synthetic-neo4j:17687',
                    neo4j_user='synthetic-user', neo4j_password='synthetic-secret', neo4j_database='neo4j',
                    qdrant_host='synthetic-qdrant', qdrant_port=16333, ts_collection='synthetic_ts',
                    phase_script=lambda *parts: ROOT.joinpath('synthetic', *map(str, parts)))
                ns = dict(Phase11Config=object, Path=Path, PROJECT_ROOT=ROOT, sys=sys, subprocess=subprocess)
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
                with patch('subprocess.run', return_value=types.SimpleNamespace(returncode=0)) as run, \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertTrue(ns['run_neo4j_load'](config))
                command = run.call_args.args[0]
                self.assertEqual(command[command.index('--neo4j-uri') + 1], config.neo4j_uri)
                self.assertNotIn(config.neo4j_password, command)
                env = run.call_args.kwargs['env']
                self.assertEqual(env['NEO4J_PASSWORD'], config.neo4j_password)
                self.assertEqual(env['QDRANT_URL'], 'http://synthetic-qdrant:16333')
                self.assertEqual(env['SPECTRA_UPDATE_WG'], wg)

    def test_direct_ts_failed_gate_prevents_delete_load_and_completion(self):
        for wg in (4, 5):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as folder:
                parsed = Path(folder)
                (parsed / 'ts_38.001_Rel-19.json').write_text(json.dumps({
                    'spec_number': '38.001', 'release': 'Rel-19',
                    'stats': {'sections': 1}, 'sections': [{'sectionId': '38.001-Rel-19-1'}]}))
                source = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_kg.py'
                node = next(n for n in ast.parse(source.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_kg')
                class Session:
                    def __enter__(self): return self
                    def __exit__(self, *a): pass
                driver = types.SimpleNamespace(verify_connectivity=lambda: None, session=Session, close=Mock())
                deletes, loads, completed, gate = [], Mock(), Mock(), Mock(return_value=False)
                def delete(*args, **kwargs):
                    if not kwargs.get('dry_run'):
                        deletes.append('write')
                    return dict(sections_deleted=1, tables_deleted=0, figures_deleted=0)
                env = dict(Phase11Config=object, Phase11StateManager=object,
                    datetime=datetime, timezone=timezone, Path=Path, json=json, PROJECT_ROOT=ROOT,
                    logger=logging.getLogger('ts-direct-gate'),
                    GraphDatabase=types.SimpleNamespace(driver=lambda *a, **kw: driver),
                    find_cover_docx=lambda *a: parsed/'synthetic.docx',
                    detect_release_version=lambda *a: ('Rel-19', '19.0.0'),
                    _ver_tuple=lambda value: tuple(map(int, value.split('.'))),
                    existing_source_version=lambda *a: None, require_unbound_sections=lambda *a: None,
                    sync_source=lambda *a, **kw: dict(new_release_dir=False, copied=['new.docx'], removed=[]),
                    capture_external_edges=lambda *a: [], edge_capture_paths=lambda *a: (parsed/'capture', parsed/'pending'),
                    merge_pending_capture=lambda current, pending: (current, 0),
                    delete_ts_from_kg=delete, run_release_parse=lambda *a: True,
                    validate_direct_ts_inputs=gate, run_jsonld_generation=Mock(), run_neo4j_load=loads)
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
                config = types.SimpleNamespace(ts_scope_specs=['38.001'], parsed_dir=lambda *a: parsed,
                    neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic')
                with contextlib.redirect_stdout(io.StringIO()):
                    result = env['run_ts_kg'](config, types.SimpleNamespace(complete_ts_task=completed, reopen_ts=Mock()))
                self.assertEqual(result['status'], 'FAILED')
                gate.assert_called_once_with(config, ROOT, driver)
                self.assertEqual(deletes, [])
                loads.assert_not_called()
                completed.assert_not_called()
                driver.close.assert_called_once()

    def test_ran1_empty_scope_never_opens_driver(self):
        source = ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-11/tasks/ts_kg.py'
        node = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_kg')
        env = dict(Phase11Config=object, Phase11StateManager=object,
                   datetime=datetime, timezone=timezone)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(env['run_ts_kg'](object(), object(), [])['status'], 'NO_DATA')

    def test_connectivity_failure_also_closes_driver(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                source = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_kg.py'
                node = next(n for n in ast.parse(source.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_kg')
                closed = []
                def fail():
                    raise RuntimeError('synthetic connection failure')
                driver = types.SimpleNamespace(verify_connectivity=fail, close=lambda: closed.append(True))
                env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                    timezone=timezone, GraphDatabase=types.SimpleNamespace(driver=lambda *a, **kw: driver))
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
                config = types.SimpleNamespace(ts_scope_specs=['38.211'], parsed_dir=lambda *a: Path('synthetic'),
                    neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic')
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'connection failure'):
                    env['run_ts_kg'](config, object())
                self.assertEqual(closed, [True])

    def exercise(self, wg, interrupt_at):
        source = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_kg.py'
        node = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_kg')
        events = []
        class Transaction:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def commit(self):
                events.append('commit')
                if interrupt_at == 'commit':
                    raise KeyboardInterrupt('synthetic post-commit interruption')
        class Session:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def begin_transaction(self): return Transaction()
        class Driver:
            def verify_connectivity(self): pass
            def session(self): return Session()
            def close(self): events.append('close')
        def load(config):
            events.append('load')
            raise KeyboardInterrupt('synthetic loader interruption')
        def restore(driver, snapshots, plan, metrics, cause):
            self.assertEqual(snapshots, {'38.211': {'nodes': ['prior section'], 'rels': []}})
            events.append('restore')
        counts = dict(sections_deleted=1, tables_deleted=0, figures_deleted=0)
        with tempfile.TemporaryDirectory() as temp:
            parsed = Path(temp)
            (parsed / 'ts_38.211_Rel-19.json').write_text(json.dumps({
                'spec_number': '38.211', 'release': 'Rel-19',
                'stats': {'sections': 1}, 'sections': [{'sectionId': '38.211-Rel-19-1'}]}))
            config = types.SimpleNamespace(ts_scope_specs=['38.211'], parsed_dir=lambda kind: parsed,
                neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic')
            env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                timezone=timezone, Path=Path, json=json, logger=logging.getLogger('ts-cancel-test'),
                GraphDatabase=types.SimpleNamespace(driver=lambda *a, **k: Driver()),
                find_cover_docx=lambda *a: parsed / 'synthetic.docx',
                detect_release_version=lambda *a: ('Rel-19', '19.0.0'),
                _ver_tuple=lambda value: tuple(map(int, value.split('.'))),
                existing_source_version=lambda *a: None, require_unbound_sections=lambda *a: None,
                sync_source=lambda *a, **k: dict(new_release_dir=False, copied=['new.docx'], removed=[]),
                capture_external_edges=lambda *a: [], edge_capture_paths=lambda *a: (parsed/'capture', parsed/'pending'),
                merge_pending_capture=lambda current, pending: (current, 0),
                delete_ts_from_kg=lambda *a, **k: counts,
                run_release_parse=lambda *a: True, run_jsonld_generation=lambda *a: True,
                validate_ts_inputs=lambda *a: True,
                validate_direct_ts_inputs=lambda *a: True, PROJECT_ROOT=ROOT,
                snapshot_ts_scope=lambda *a: {'nodes': ['prior section'], 'rels': []},
                run_neo4j_load=load, restore_deleted_scopes=restore)
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
            with contextlib.redirect_stdout(io.StringIO()), self.assertLogs('ts-cancel-test', level='ERROR'):
                state = types.SimpleNamespace(reopen_ts=lambda spec: events.append('reopen'))
                with self.assertRaises(KeyboardInterrupt):
                    env['run_ts_kg'](config, state)
        self.assertEqual(events[0], 'reopen')
        self.assertEqual(events.count('reopen'), 1)
        self.assertIn('restore', events)
        self.assertEqual(events[-1], 'close')

    def test_pipeline_interruption_is_finalized_without_claiming_completion(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        from common.update_runtime import update_execution_lock, UpdateInProgress
        for wg in range(1, 6):
            for kind in ('ts', 'tr', 'cr'):
                with self.subTest(wg=wg, pipeline=kind):
                    source = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/pipelines/{kind}_pipeline.py'
                    node = next(n for n in ast.parse(source.read_text()).body
                                if isinstance(n, ast.FunctionDef) and n.name == 'main')
                    args = types.SimpleNamespace(specs=['38.211'], trs=['38.835'], meetings=[f'RAN{wg}#132'],
                                                 config=None, task=0, auto=False, dry_run=False, validate_only=False)
                    finalized = []
                    def collect(*args, **kwargs):
                        raise KeyboardInterrupt('synthetic collector interruption')
                    def finalize(*args, **kwargs):
                        finalized.append(args[5])
                        return args[5]
                    env = dict(Path=Path, PROJECT_ROOT=ROOT, datetime=datetime, timezone=timezone,
                        build_parser=lambda: types.SimpleNamespace(parse_args=lambda: args),
                        load_phase11_config=lambda *a: types.SimpleNamespace(state_file=Path('synthetic'), wg_name=f'RAN{wg}'),
                        load_phase11_state=lambda *a: object(),
                        run_pre_checks=lambda **k: types.SimpleNamespace(all_passed=True, print_report=lambda: None),
                        make_run_dir=lambda *a, **k: Path('synthetic'), setup_file_logging=lambda *a: object(),
                        update_execution_lock=update_execution_lock, UpdateInProgress=UpdateInProgress,
                        _finalize=finalize)
                    env[f'run_{kind}_collect'] = collect
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
                    with tempfile.TemporaryDirectory() as temporary, patch('tempfile.gettempdir', return_value=temporary):
                        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
                            env['main']()
                        # 중단 예외가 발생해도 실제 OS 잠금이 해제되어야 한다.
                        with update_execution_lock(ROOT, f'RAN{wg}'):
                            pass
                    self.assertEqual(finalized, ['CANCELLED'])

    def test_cancellation_after_commit_and_during_load_restores_scope(self):
        for wg in range(1, 6):
            for boundary in ('commit', 'load'):
                with self.subTest(wg=wg, boundary=boundary):
                    self.exercise(wg, boundary)

    def test_unmatched_external_edges_keep_retry_capture_and_hold_completion(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                parsed = Path(temp)
                (parsed / 'ts_38.211_Rel-19.json').write_text(json.dumps({
                    'spec_number': '38.211', 'release': 'Rel-19',
                    'stats': {'sections': 1}, 'sections': [{'sectionId': '38.211-Rel-19-1'}]}))
                pending = parsed / 'pending.json'
                edges = [{'src': 'synthetic-missing-source', 'sectionNumber': '1'}]
                events = []
                class Transaction:
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                    def commit(self): events.append('commit')
                class Session:
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                    def begin_transaction(self): return Transaction()
                    def run(self, *args, **kwargs):
                        return types.SimpleNamespace(single=lambda: {'cnt': 1})
                driver = types.SimpleNamespace(verify_connectivity=lambda: None,
                    session=Session, close=lambda: events.append('close'))
                config = types.SimpleNamespace(ts_scope_specs=['38.211'], parsed_dir=lambda *a: parsed,
                    neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic')
                env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                    timezone=timezone, Path=Path, json=json, logger=logging.getLogger('ts-edge-test'),
                    GraphDatabase=types.SimpleNamespace(driver=lambda *a, **k: driver),
                    find_cover_docx=lambda *a: parsed / 'synthetic.docx',
                    detect_release_version=lambda *a: ('Rel-19', '19.0.0'),
                    _ver_tuple=lambda value: tuple(map(int, value.split('.'))),
                    existing_source_version=lambda *a: None, require_unbound_sections=lambda *a: None,
                    sync_source=lambda *a, **k: dict(new_release_dir=False, copied=[], removed=[]),
                    capture_external_edges=lambda *a: edges,
                    edge_capture_paths=lambda *a: (parsed / 'capture.json', pending),
                    merge_pending_capture=lambda current, previous: (current, 0),
                    write_json_atomic=lambda path, value, **k: path.write_text(json.dumps(value)),
                    delete_ts_from_kg=lambda *a, **k: dict(sections_deleted=1, tables_deleted=0, figures_deleted=0),
                    run_release_parse=lambda *a: True, run_jsonld_generation=lambda *a: True,
                    validate_ts_inputs=lambda *a: True,
                validate_direct_ts_inputs=lambda *a: True, PROJECT_ROOT=ROOT,
                    snapshot_ts_scope=lambda *a: {'nodes': [], 'rels': []}, run_neo4j_load=lambda *a: True,
                    repoint_external_edges=lambda *a: dict(recreated=0, dropped=0, unmatched=1, by_rel={}))
                source = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_kg.py'
                node = next(n for n in ast.parse(source.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_kg')
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
                state = types.SimpleNamespace(complete_ts_task=lambda *a: events.append('completed'),
                    reopen_ts=lambda spec: events.append('reopen'))
                with contextlib.redirect_stdout(io.StringIO()):
                    result = env['run_ts_kg'](config, state)
                self.assertTrue(pending.is_file(), 'Unmatched source edges must retain the retry capture')
                self.assertEqual(json.loads(pending.read_text()), edges)
                self.assertEqual(result['status'], 'FAILED')
                self.assertIn('38.211', result['failed_specs'])
                self.assertIn('미연결', result['reason'])
                self.assertNotIn('completed', events)
                self.assertEqual(events[-1], 'close')


if __name__ == '__main__':
    unittest.main()
