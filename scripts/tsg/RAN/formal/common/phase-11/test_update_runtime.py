#!/usr/bin/env python3
"""증분 갱신의 프로세스 잠금·상태 충돌·CLI 거절을 합성 입력으로 검사한다.

Spec: WG별 Phase-10/11의 실행 이력과 단일 실행 계약.
Ontology: WG 간 갱신을 분리하고 동일 WG의 중복 쓰기를 거절한다.
Cycle: 실제 잠금 획득 → 독립 프로세스 충돌 → 종료 후 재획득.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_update_runtime.py
DB·모델·네트워크·기존 데이터 접근은 없다. 모든 산출물은 임시 폴더에 둔다.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
from datetime import datetime, timezone
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import update_runtime as runtime
sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_cr_kg import run_cr_kg as shared_cr_kg
from phase11_cr_vdb import run_cr_vdb as shared_cr_vdb
from phase11_ts_entity import (record_completion as shared_entity_record,
                               run_ts_entity as shared_ts_entity)


class UpdateRuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-update-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        selected = patch.object(runtime.tempfile, "gettempdir", return_value=str(self.root))
        selected.start()
        self.addCleanup(selected.stop)

    def attempt(self, wg):
        code = """
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from common.update_runtime import update_execution_lock, UpdateInProgress
try:
    with update_execution_lock(Path(sys.argv[2]), sys.argv[3]):
        print('acquired')
except UpdateInProgress:
    print('refused')
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code, str(ROOT / "scripts/common"), str(self.root), wg],
            env={**os.environ, "TMPDIR": str(self.root)},
            capture_output=True, text=True, timeout=10, check=True,
        )
        return result.stdout.strip()

    def test_same_wg_conflicts_across_processes_and_other_wg_runs(self):
        with runtime.update_execution_lock(self.root, "RAN4"):
            self.assertEqual(self.attempt("RAN4"), "refused")
            self.assertEqual(self.attempt("RAN5"), "acquired")
        self.assertEqual(self.attempt("RAN4"), "acquired")

    def test_exception_releases_lock_and_resolved_roots_share_it(self):
        with self.assertRaisesRegex(RuntimeError, "fixture"):
            with runtime.update_execution_lock(self.root, "RAN1"):
                with self.assertRaises(runtime.UpdateInProgress):
                    with runtime.update_execution_lock(self.root / "sub/..", "RAN1"):
                        self.fail("duplicate acquired")
                raise RuntimeError("fixture")
        with runtime.update_execution_lock(self.root, "RAN1"):
            pass

    def test_main_locks_enclose_state_read_and_final_writes_for_all_wgs(self):
        for index in range(1, 6):
            base = ROOT / f"scripts/tsg/RAN/formal/RAN{index}"
            paths = [base / "phase-10/pipelines/meeting_pipeline.py"]
            paths.extend(base / f"phase-11/pipelines/{kind}_pipeline.py" for kind in ("ts", "cr", "tr"))
            for path in paths:
                with self.subTest(path=path):
                    main = next(n for n in ast.parse(path.read_text()).body
                                if isinstance(n, ast.FunctionDef) and n.name == "main")
                    locks = [n for n in ast.walk(main) if isinstance(n, ast.With)
                             and any(isinstance(item.context_expr, ast.Call)
                                     and getattr(item.context_expr.func, "id", "") == "update_execution_lock"
                                     for item in n.items)]
                    self.assertEqual(len(locks), 1)
                    calls = [n for n in ast.walk(main) if isinstance(n, ast.Call)
                             and getattr(n.func, "id", "") in {"load_state", "load_phase11_state"}]
                    self.assertTrue(calls)
                    self.assertTrue(all(locks[0].lineno < n.lineno <= locks[0].end_lineno for n in calls))
                    # The entire remainder of main, including early exits and finalization,
                    # belongs to this with block. Its following handler only reports refusal.
                    outer = main.body[-1]
                    self.assertIsInstance(outer, ast.Try)
                    self.assertEqual(outer.body, [locks[0]])

    def test_auto_rejects_explicit_meeting_task_and_validation(self):
        parser = argparse.ArgumentParser()
        for explicit, task, validate in ((["RAN1#101"], None, False), ([], 1, False), ([], None, True)):
            args = argparse.Namespace(auto=True, task=task, validate_only=validate)
            with self.subTest(explicit=explicit, task=task, validate=validate):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                    runtime.validate_auto_arguments(parser, args, explicit)
                self.assertEqual(raised.exception.code, 2)
        runtime.validate_auto_arguments(parser, argparse.Namespace(auto=True, task=None), [])
        runtime.validate_auto_arguments(parser, argparse.Namespace(auto=False, task=2), ["RAN1#101"])

    def test_phase11_actual_cli_refuses_auto_mixtures_before_any_operation(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for pipeline in ("ts", "tr", "cr"):
                source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/pipelines/{pipeline}_pipeline.py"
                explicit = f"{wg}#123" if pipeline == "cr" else "38.211"
                for mixture in ([explicit], ["--task", "1"], ["--validate-only"]):
                    with self.subTest(wg=wg, pipeline=pipeline, mixture=mixture):
                        operations = {name: Mock(side_effect=AssertionError(f"operation started: {name}"))
                                      for name in ("load_phase11_config", "load_phase11_state",
                                                   "update_execution_lock", "run_pre_checks",
                                                   "make_run_dir", "setup_file_logging")}
                        env = dict(argparse=argparse, Path=Path, PROJECT_ROOT=ROOT, sys=sys,
                                   UpdateInProgress=runtime.UpdateInProgress, **operations)
                        self.definitions(source, {"main", "build_parser"}, env)
                        with patch.object(sys, "argv", [str(source), "--auto", *mixture]), \
                             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                            env["main"]()
                        self.assertEqual(raised.exception.code, 2)
                        for operation in operations.values():
                            operation.assert_not_called()

    def state(self, wg, family, key):
        source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/core/state_ext.py"
        name = f"_runtime_state_{wg}_{family}"
        spec = importlib.util.spec_from_file_location(name, source)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        self.addCleanup(sys.modules.pop, name, None)
        spec.loader.exec_module(module)
        path = self.root / f"{wg}_{family}.json"
        state = module.Phase11StateManager(path)
        getattr(state, f"start_{family}")(key)
        getattr(state, f"complete_{family}")(key)
        return state, path

    def definitions(self, source, names, env):
        # Keep exercising WG entrypoints while executing their shared implementations
        # with the same injected filesystem, child-process and state dependencies.
        env.update(_run_cr_vdb=shared_cr_vdb, _run_ts_entity=shared_ts_entity,
                   record_completion=shared_entity_record)
        nodes = [n for n in ast.parse(source.read_text()).body
                 if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in nodes}, set(names))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), env)

    def test_tr_kg_reopens_before_first_publish_and_preserves_no_data_and_dry_run(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for mode in ("interrupt", "no_data", "dry_run"):
                with self.subTest(wg=wg, mode=mode):
                    key = "38.835"
                    state, path = self.state(wg, "tr", key)
                    before = path.read_bytes()
                    folder = self.root / wg / key
                    folder.mkdir(parents=True, exist_ok=True)
                    config = SimpleNamespace(get_tr_docx_dir=lambda _: folder,
                                             parsed_dir=lambda _: self.root / wg / "parsed")
                    parser = SimpleNamespace(parse_single_tr=lambda folder, numbers:
                                             None if mode == "no_data" else {"trNumber": key, "trTitle": "Synthetic"})
                    def publish(*args, **kwargs):
                        self.assertEqual(json.loads(path.read_text())["tr_pipeline"][key]["status"], "in_progress")
                        raise KeyboardInterrupt("synthetic first publication interruption")
                    env = dict(Phase11Config=object, Phase11StateManager=object,
                        datetime=datetime, timezone=timezone, json=json,
                        _import_phase5_parser=lambda _: parser, get_all_tr_numbers=lambda _: [key],
                        write_json_atomic=publish, run_jsonld_generation=Mock(), run_neo4j_load=Mock())
                    source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/tasks/tr_kg.py"
                    self.definitions(source, {"run_tr_kg"}, env)
                    with contextlib.redirect_stdout(io.StringIO()):
                        if mode == "interrupt":
                            with self.assertRaises(KeyboardInterrupt):
                                env["run_tr_kg"](config, state, [key])
                            self.assertEqual(state.get_tr_entry(key)["status"], "in_progress")
                        else:
                            result = env["run_tr_kg"](config, state, [key], dry_run=mode == "dry_run")
                            self.assertEqual(result["status"], "NO_DATA" if mode == "no_data" else "SUCCESS")
                            self.assertEqual(path.read_bytes(), before)
                    env["run_jsonld_generation"].assert_not_called()
                    env["run_neo4j_load"].assert_not_called()

    def test_cr_batch_reopens_all_completed_meetings_before_child_and_dry_run_is_unchanged(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for family, phase in (("cr_kg", 4), ("cr_vdb", 8)):
                with self.subTest(wg=wg, task=family):
                    key = f"{wg}#123"
                    state, path = self.state(wg, "cr", key)
                    state.start_cr(f"{wg}#124")
                    state.complete_cr(f"{wg}#124")
                    before = path.read_bytes()
                    source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/tasks/{family}.py"
                    config = SimpleNamespace(wg_name=wg, phase_script=lambda p, folder, name:
                        ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-{p}" / folder / name)
                    def child(*args, **kwargs):
                        self.assertEqual(state.get_all_cr_completed_meetings(), [])
                        self.assertTrue(all(v["status"] == "in_progress"
                                            for v in json.loads(path.read_text())["cr_pipeline"].values()))
                        raise KeyboardInterrupt("synthetic child interruption")
                    env = dict(Phase11Config=object, Phase11StateManager=object,
                        _run_cr_kg=shared_cr_kg,
                        datetime=datetime, timezone=timezone, Path=Path, PROJECT_ROOT=ROOT, sys=sys,
                        child_environment=lambda _: {}, subprocess=SimpleNamespace(run=child),
                        _cr_input_root_mismatch=lambda _: None,
                        cr_inputs=SimpleNamespace(derived_dir=lambda _: self.root))
                    names = next((node.value for node in ast.parse(source.read_text()).body
                                  if isinstance(node, ast.Assign) and any(
                                      getattr(target, "id", "") == "STEP_NAMES" for target in node.targets)), None)
                    if names is not None:
                        env["STEP_NAMES"] = ast.literal_eval(names)
                    self.definitions(source, {f"run_{family}", f"_get_phase{phase}_scripts"}, env)
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(env[f"run_{family}"](config, state, [key], dry_run=True)["status"], "SUCCESS")
                        self.assertEqual(path.read_bytes(), before)
                        with self.assertRaises(KeyboardInterrupt):
                            env[f"run_{family}"](config, state, [key])
                    self.assertEqual(state.get_all_cr_completed_meetings(), [])

    def test_entity_task_reopens_targets_before_child_and_forwards_selected_config(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            with self.subTest(wg=wg):
                key = "38.211"
                state, path = self.state(wg, "ts", key)
                before = path.read_bytes()
                runner = self.root / "99_run_all.py"
                runner.write_text("# synthetic runner")
                config = SimpleNamespace(wg_name=wg, neo4j_uri="neo4j://custom.invalid:17687",
                    neo4j_user="synthetic", neo4j_password="synthetic", neo4j_database="neo4j",
                    qdrant_host="custom.invalid", qdrant_port=16333, ts_collection="synthetic_ts")
                calls = []
                def child(*args, **kwargs):
                    calls.append(kwargs["env"])
                    self.assertEqual(state.get_ts_entry(key)["status"], "in_progress")
                    raise KeyboardInterrupt("synthetic entity interruption")
                env = dict(datetime=datetime, timezone=timezone, ENTITY_LOADER_DIR=self.root, sys=sys,
                    logger=logging.getLogger("synthetic-entity"), subprocess=SimpleNamespace(run=child,
                    TimeoutExpired=subprocess.TimeoutExpired))
                source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/tasks/ts_entity.py"
                self.definitions(source, {"run_ts_entity", "_record"}, env)
                # A dry-run child may inspect the DB but never changes the state.
                dry_child = Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
                with patch.object(env["subprocess"], "run", dry_child):
                    self.assertEqual(env["run_ts_entity"](config, state, [key], dry_run=True)["status"], "SUCCESS")
                self.assertEqual(path.read_bytes(), before)
                with self.assertRaises(KeyboardInterrupt):
                    env["run_ts_entity"](config, state, [key])
                self.assertEqual(calls[0]["NEO4J_URI"], config.neo4j_uri)
                self.assertEqual(calls[0]["QDRANT_URL"], "http://custom.invalid:16333")
                self.assertEqual(calls[0]["SPECTRA_TS_COLLECTION"], "synthetic_ts")

    def test_standalone_ts3_uses_explicit_targets_or_configured_scope(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for targets in (["38.211"], []):
                with self.subTest(wg=wg, targets=targets):
                    config = SimpleNamespace(wg_name=wg, state_file=self.root / "unused.json",
                                             ts_scope_specs=["38.213", "38.214"])
                    called = []
                    def entity(config, state, targets, **kwargs):
                        called.append(list(targets))
                        return {"status": "SUCCESS"}
                    env = dict(argparse=argparse, Path=Path, PROJECT_ROOT=ROOT, sys=sys, datetime=datetime, timezone=timezone,
                        update_execution_lock=runtime.update_execution_lock, UpdateInProgress=runtime.UpdateInProgress,
                        load_phase11_config=lambda _: config, load_phase11_state=lambda _: Mock(),
                        run_pre_checks=lambda **_: SimpleNamespace(all_passed=True, print_report=lambda: None),
                        make_run_dir=lambda *a, **kw: self.root, setup_file_logging=lambda _: None,
                        run_ts_entity=entity, _finalize=lambda *a, **kw: "SUCCESS")
                    prechecks = Mock(return_value=SimpleNamespace(all_passed=True, print_report=lambda: None))
                    env['run_pre_checks'] = prechecks
                    source = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/pipelines/ts_pipeline.py"
                    self.definitions(source, {"main", "build_parser", "_done_ts2", "_done_this_run", "_record_unfinished",
                                              "_overall_status", "_failed"}, env)
                    env["_TASK_STATUSES"] = ("SUCCESS", "PARTIAL", "FAILED", "NO_DATA", "SKIPPED")
                    with patch.object(sys, "argv", [str(source), *targets, "--task", "3"]), \
                         contextlib.redirect_stdout(io.StringIO()):
                        env["main"]()
                    self.assertEqual(called, [targets or config.ts_scope_specs])
                    self.assertEqual(prechecks.call_args.kwargs['targets'], targets or config.ts_scope_specs)
                    called.clear()
                    prechecks.reset_mock()
                    config.ts_scope_specs = []
                    with patch.object(sys, "argv", [str(source), "--task", "3"]), \
                         contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as caught:
                            env['main']()
                    self.assertEqual(caught.exception.code, 2)
                    self.assertEqual(called, [])
                    prechecks.assert_not_called()

    def test_entity_task_reports_exact_success_failure_and_empty_scopes(self):
        runner = self.root / '99_run_all.py'
        runner.write_text('# synthetic runner')
        for wg in (f'RAN{i}' for i in range(1, 6)):
            config = SimpleNamespace(wg_name=wg, neo4j_uri='bolt://synthetic.invalid:17687',
                neo4j_user='synthetic', neo4j_password='synthetic', neo4j_database='neo4j',
                qdrant_host='synthetic.invalid', qdrant_port=16333, ts_collection='synthetic_ts')
            child = Mock(return_value=SimpleNamespace(returncode=0, stdout='', stderr=''))
            env = dict(datetime=datetime, timezone=timezone, ENTITY_LOADER_DIR=self.root, sys=sys,
                logger=logging.getLogger('synthetic-entity'), subprocess=SimpleNamespace(
                    run=child, TimeoutExpired=subprocess.TimeoutExpired))
            path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/tasks/ts_entity.py'
            self.definitions(path, {'run_ts_entity', '_record'}, env)
            state = Mock()
            targets = ['38.211', '38.212']
            result = env['run_ts_entity'](config, state, targets)
            self.assertEqual(result['processed_specs'], targets)
            self.assertEqual(result['failed_specs'], [])
            self.assertEqual(state.complete_ts_task.call_count, 2)
            for failure in (SimpleNamespace(returncode=1, stdout='', stderr='synthetic failure'),
                            subprocess.TimeoutExpired('synthetic', 1)):
                child.reset_mock()
                child.side_effect = failure if isinstance(failure, BaseException) else None
                child.return_value = failure
                result = env['run_ts_entity'](config, state, targets)
                self.assertEqual(result['status'], 'FAILED')
                self.assertEqual(result['processed_specs'], [])
                self.assertEqual(result['failed_specs'], targets)
            child.reset_mock()
            for targets in ([], None):
                result = env['run_ts_entity'](config, state, targets)
                self.assertEqual(result['status'], 'FAILED')
                child.assert_not_called()


if __name__ == "__main__":
    unittest.main()
