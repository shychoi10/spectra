#!/usr/bin/env python3
"""Exercise actual Phase-11 finalizers with synthetic CQ reports, without services.

The five-WG empty-scope cases import the actual task modules and common engines.
The finalizer cases use AST extraction and in-memory callbacks.
RAN1 CR/TR/TS mains additionally connect actual configuration, state, logging and report
files in temporary directories; task execution and CQ transport remain synthetic.
"""
import ast
import argparse
import contextlib
from datetime import datetime, timezone
import importlib
import io
import json
import logging
import os
import sys
from pathlib import Path
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import install_full_update_scope

sys.path.insert(0, str(ROOT / "scripts/common"))
from common.update_finalization import finalize_pipeline
from common.update_runtime import update_execution_lock, UpdateInProgress
PASS = {"cq_id": "CQ-test", "passed": True, "status": ""}
FAIL = dict(PASS, passed=False)
SKIP = dict(FAIL, status="SKIP")


class EmptyTaskScopeTests(unittest.TestCase):
    def setUp(self):
        install_full_update_scope(self)

    @contextlib.contextmanager
    def actual_task(self, wg, kind, step):
        """Load one WG's real task without reusing another WG's core package."""
        source = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-11"
        with patch.dict(sys.modules), \
                patch.object(sys, "path", [str(source), *sys.path]), \
                patch.dict(os.environ, {"NEO4J_PASSWORD": "synthetic-fixture"}):
            for name in tuple(sys.modules):
                if name.split(".")[0] in ("core", "tasks", "validation", "pipelines"):
                    del sys.modules[name]
            yield importlib.import_module(f"tasks.{kind}_{step}")

    def test_explicit_empty_scope_never_expands_or_constructs_transports(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr"):
                for step in ("collect", "kg", "vdb"):
                    with self.subTest(wg=wg, kind=kind, step=step):
                        name = f"run_{kind}_{step}"
                        denied = Mock(side_effect=AssertionError("empty scope attempted work"))
                        # A nonempty default makes accidental `targets or default` observable.
                        config = SimpleNamespace(ts_scope_specs=["38.999"], parsed_dir=denied)
                        with self.actual_task(wg, kind, step) as module, \
                                contextlib.ExitStack() as guards:
                            for target in ("socket.socket.connect", "socket.create_connection",
                                           "common.chunk_projection.require_chunk_projection"):
                                guards.enter_context(patch(target, denied))
                            if step == "collect":
                                scanner = importlib.import_module("core.ftp_scanner")
                                guards.enter_context(patch.object(scanner, "FTPScanner", denied))
                            if hasattr(module, "GraphDatabase"):
                                guards.enter_context(patch.object(module.GraphDatabase, "driver", denied))
                            for helper in ("get_all_tr_numbers", "_import_phase5_parser",
                                           "_import_phase7_parser", "_import_phase7_qdrant",
                                           "_import_phase9_parser"):
                                if hasattr(module, helper):
                                    guards.enter_context(patch.object(module, helper, denied))
                            with contextlib.redirect_stdout(io.StringIO()):
                                result = getattr(module, name)(config, object(), [])
                        self.assertEqual(result["status"], "SUCCESS" if step == "collect" else "NO_DATA")
                        if step == "collect":
                            self.assertEqual(result["total_scanned"], 0)
                            self.assertEqual(result["collected"], [])
                        else:
                            self.assertEqual(result["processed_specs" if kind == "ts" else "processed_trs"], [])
                        denied.assert_not_called()


class Report:
    def __init__(self, rows):
        self.results = [dict(row) for row in rows]

    def to_list(self):
        return list(self.results)

    def summary(self):
        return "synthetic CQ report"


def finalizer(wg, kind, reports, failure=None):
    path = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-11/pipelines/{kind}_pipeline.py"
    nodes = [n for n in ast.parse(path.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name in ("_finalize", "_resolve_cq_targets")]
    events = []

    class Validator:
        def __init__(self, config):
            pass

        def __enter__(self):
            events.append("open")
            if failure == "open":
                raise RuntimeError("synthetic open failure")
            return self

        def __exit__(self, *args):
            events.append("close")
            if failure == "close":
                raise RuntimeError("synthetic close failure")

        def run_all(self, pipeline, target, tasks):
            events.append(("validate", target))
            rows = reports[target]
            if isinstance(rows, Exception):
                raise rows
            return Report(rows)

    def save(*args):
        events.append("report")
        if failure == "report":
            raise OSError("synthetic report failure")

    def record(target):
        events.append(("complete", target))

    logger = logging.Logger("completion-cq-test")
    logger.disabled = True
    env = {"Path": Path, "logging": logging, "datetime": datetime, "timezone": timezone,
           "logger": logger, "Phase11PostValidator": Validator,
           "finalize_pipeline": finalize_pipeline,
           "update_execution_lock": update_execution_lock, "UpdateInProgress": UpdateInProgress,
           "save_validation_report": Mock(side_effect=save), "summarize_cq": lambda rows: str(len(rows)),
           "_print_metrics": Mock(), "append_history": Mock(), "remove_file_handler": Mock(),
           "sys": SimpleNamespace(argv=[])}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return env, events, record


class CompletionGateTests(unittest.TestCase):
    def invoke(self, wg, kind, reports, *, target="ALL", ready=None, failure=None):
        env, events, record = finalizer(wg, kind, reports, failure)
        ready = list(reports) if ready is None else ready
        task_results = {"collect": {"collected": [{"spec": target} for target in reports]}}
        with contextlib.redirect_stdout(io.StringIO()):
            status = env["_finalize"](
                Path("unused"), object(), datetime.now(timezone.utc), task_results,
                [kind.upper() + "-1"], "SUCCESS", target,
                SimpleNamespace(wg_name=f"RAN{wg}"), complete=(ready, record))
        self.assertEqual(env["append_history"].call_args.kwargs["status"], status)
        env["remove_file_handler"].assert_called_once()
        return status, events, env

    def test_failed_or_empty_cq_never_completes(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr", "cr"):
                for rows in ([FAIL], [], [SKIP]):
                    with self.subTest(wg=wg, kind=kind, rows=rows):
                        status, events, _ = self.invoke(wg, kind, {"A": rows}, target="A")
                        self.assertEqual(status, "FAILED")
                        self.assertFalse(any(isinstance(e, tuple) and e[0] == "complete" for e in events))

    def test_pass_evidence_completes_after_publication_and_close(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr", "cr"):
                for rows in ([PASS], [PASS, SKIP]):
                    with self.subTest(wg=wg, kind=kind, rows=rows):
                        status, events, _ = self.invoke(wg, kind, {"A": rows}, target="A")
                        self.assertEqual(status, "SUCCESS")
                        self.assertGreater(events.index(("complete", "A")), events.index("report"))
                        self.assertGreater(events.index(("complete", "A")), events.index("close"))

    def test_mixed_specs_preserve_only_successful_target_completion(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr"):
                for bad in ([FAIL], [], RuntimeError("synthetic target failure")):
                    for bad_first in (False, True):
                        with self.subTest(wg=wg, kind=kind, bad=bad, bad_first=bad_first):
                            reports = {"B": bad, "A": [PASS]} if bad_first else {"A": [PASS], "B": bad}
                            status, events, _ = self.invoke(wg, kind, reports)
                            self.assertEqual(status, "PARTIAL")
                            self.assertEqual([e for e in events if isinstance(e, tuple) and e[0] == "complete"],
                                             [("complete", "A")])

    def test_report_or_context_failure_holds_all_completion(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr", "cr"):
                for failure in ("open", "close", "report"):
                    with self.subTest(wg=wg, kind=kind, failure=failure):
                        status, events, _ = self.invoke(wg, kind, {"A": [PASS]}, target="A", failure=failure)
                        self.assertEqual(status, "FAILED")
                        self.assertNotIn(("complete", "A"), events)

    def test_cr_global_report_keeps_existing_meeting_completion_scope(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                status, events, _ = self.invoke(wg, "cr", {"ALL": [PASS]}, ready=["M1", "M2"])
                self.assertEqual(status, "SUCCESS")
                self.assertIn(("complete", "M1"), events)
                self.assertIn(("complete", "M2"), events)

    def test_auto_without_changes_exits_success_without_cq_or_completion(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr"):
                for requested in ([], ["38.123"]):
                    with self.subTest(wg=wg, kind=kind, requested=requested):
                        env, events, _ = finalizer(wg, kind, {})
                        path = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-11/pipelines/{kind}_pipeline.py"
                        nodes = [node for node in ast.parse(path.read_text()).body
                                 if isinstance(node, ast.FunctionDef)
                                 and node.name in ("build_parser", "main", "_failed")]
                        config = SimpleNamespace(wg_name=f"RAN{wg}", state_file=Path("unused"))
                        state = Mock()
                        result = {"status": "SUCCESS", "collected": [], "failed": [],
                                  "collected_count": 0, "failed_count": 0, "total_scanned": 1,
                                  "unchanged_count": 1, "skipped": ["38.123"]}
                        argv = ["pipeline", "--auto", *requested]
                        env.update({
                            "argparse": argparse,
                            "PROJECT_ROOT": ROOT,
                            "load_phase11_config": Mock(return_value=config),
                            "load_phase11_state": Mock(return_value=state),
                            "run_pre_checks": Mock(return_value=SimpleNamespace(
                                all_passed=True, print_report=Mock())),
                            "make_run_dir": Mock(return_value=Path("unused")),
                            "setup_file_logging": Mock(return_value=object()),
                            f"run_{kind}_collect": Mock(return_value=result),
                            "_get_all_tr_numbers": Mock(return_value=[]),
                            "_TASK_STATUSES": ("SUCCESS", "PARTIAL", "FAILED", "NO_DATA", "SKIPPED"),
                            "sys": sys,
                        })
                        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
                        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                             contextlib.redirect_stderr(io.StringIO()):
                            if requested:
                                with self.assertRaises(SystemExit) as raised:
                                    env["main"]()
                                self.assertEqual(raised.exception.code, 2)
                                env["load_phase11_config"].assert_not_called()
                                env["load_phase11_state"].assert_not_called()
                                env["run_pre_checks"].assert_not_called()
                                env[f"run_{kind}_collect"].assert_not_called()
                                continue
                            env["main"]()
                        self.assertEqual(events, [])
                        history = env["append_history"].call_args.kwargs
                        self.assertEqual(history["status"], "SUCCESS")
                        self.assertEqual(history["target_id"], "ALL")
                        self.assertEqual(history["cq_result"], "NO_CHANGES")
                        self.assertEqual(history["wg"], f"RAN{wg}")
                        self.assertEqual(history["tasks_run"], [kind.upper() + "-0"])
                        state.complete_ts.assert_not_called()
                        state.complete_tr.assert_not_called()
                        env["remove_file_handler"].assert_called_once()

    def test_no_changes_flag_requires_exact_empty_successful_auto_scope(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr"):
                task = kind.upper() + "-0"
                base = {"status": "SUCCESS", "collected": [], "failed": [], "failed_count": 0, "collected_count": 0,
                        "total_scanned": 1, "unchanged_count": 1, "skipped": ["A"]}
                cases = [
                    ({task: {k: v for k, v in base.items() if k != "total_scanned"}}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, total_scanned=True)}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, total_scanned=-1)}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, unchanged_count=0)}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, skipped=[])}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, collected=[{"spec": "A"}])}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, failed=["A"])}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, failed_count=1)}, [task], "SUCCESS", "ALL", None),
                    ({task: dict(base, status="PARTIAL")}, [task], "SUCCESS", "ALL", None),
                    ({task: base}, [task], "SUCCESS", "A", None),
                    ({task: base}, [task, kind.upper() + "-1"], "SUCCESS", "ALL", None),
                    ({task: base, "extra": base}, [task], "SUCCESS", "ALL", None),
                    ({task: base}, [task], "SUCCESS", "ALL", (["ALL"], Mock())),
                ]
                for results, tasks, status, target, complete in cases:
                    with self.subTest(wg=wg, kind=kind, results=results, tasks=tasks, target=target):
                        env, events, _ = finalizer(wg, kind, {"ALL": [SKIP], "A": [SKIP]})
                        with contextlib.redirect_stdout(io.StringIO()):
                            actual = env["_finalize"](
                                Path("unused"), None, datetime.now(timezone.utc), results,
                                tasks, status, target, SimpleNamespace(wg_name=f"RAN{wg}"),
                                complete=complete, no_changes=True)
                        self.assertEqual(actual, "FAILED")
                        self.assertIn("open", events)
                        if complete:
                            complete[1].assert_not_called()

    def test_empty_checked_scope_is_no_targets_and_missing_proof_cannot_claim_success(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr"):
                task = kind.upper() + "-0"
                good = {"status": "SUCCESS", "collected": [], "failed": [], "failed_count": 0,
                        "collected_count": 0, "total_scanned": 0, "unchanged_count": 0, "skipped": []}
                for result, expected in ((good, "SUCCESS"),
                                         ({k: v for k, v in good.items() if k != "total_scanned"}, "FAILED"),
                                         (dict(good, collected_count=1), "FAILED"),
                                         (dict(good, failed_count=False), "FAILED")):
                    with self.subTest(wg=wg, kind=kind, result=result):
                        env, events, _ = finalizer(wg, kind, {"ALL": [PASS]})
                        with contextlib.redirect_stdout(io.StringIO()):
                            actual = env["_finalize"](
                                Path("unused"), None, datetime.now(timezone.utc), {task: result},
                                [task], "SUCCESS", "ALL", SimpleNamespace(wg_name=f"RAN{wg}"), no_changes=True)
                        self.assertEqual(actual, expected)
                        history = env["append_history"].call_args.kwargs
                        if expected == "SUCCESS":
                            self.assertEqual(history["cq_result"], "NO_TARGETS")
                            self.assertEqual(events, [])
                        else:
                            self.assertNotIn(history["cq_result"], ("NO_TARGETS", "NO_CHANGES"))

    def test_cq_without_completion_callback_still_returns_failure(self):
        for wg in range(1, 6):
            for kind in ("ts", "tr", "cr"):
                with self.subTest(wg=wg, kind=kind):
                    env, _, _ = finalizer(wg, kind, {"A": [FAIL]})
                    with contextlib.redirect_stdout(io.StringIO()):
                        status = env["_finalize"](
                            Path("unused"), None, datetime.now(timezone.utc), {},
                            [kind.upper() + "-1"], "SUCCESS", "A", SimpleNamespace(wg_name=f"RAN{wg}"))
                    self.assertEqual(status, "FAILED")


class Ran1ActualMainTests(unittest.TestCase):
    """Actual main/config/state/logging; task and CQ transports are synthetic."""

    wg = "RAN1"

    def setUp(self):
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)
        credentials = patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-fixture'})
        credentials.start()
        self.addCleanup(credentials.stop)
        modules = patch.dict(sys.modules)
        modules.start()
        self.addCleanup(modules.stop)
        for key in list(sys.modules):
            if key.split('.')[0] in ('core', 'pipelines', 'validation', 'tasks'):
                del sys.modules[key]
        self.events = []
        self.mode = 'success'
        self.rows = [PASS]
        self.auxiliary_status = 'SUCCESS'
        self.entity_status = 'SUCCESS'
        for name in ('tasks', 'validation'):
            package = ModuleType(name)
            package.__path__ = []
            sys.modules[name] = package
        precheck = ModuleType('validation.pre_check')
        precheck.run_pre_checks = Mock(return_value=SimpleNamespace(all_passed=True, print_report=Mock()))
        sys.modules[precheck.__name__] = precheck
        outer = self
        class Validator:
            def __init__(self, config): pass
            def __enter__(self): outer.events.append('cq_open'); return self
            def __exit__(self, *args): outer.events.append('cq_close')
            def run_all(self, *args): outer.events.append('cq'); return Report(outer.rows)
        postcheck = ModuleType('validation.post_validate')
        postcheck.Phase11PostValidator = Validator
        sys.modules[postcheck.__name__] = postcheck
        def collect(config, state, meetings, dry_run=False):
            self.events.append('collect')
            if not dry_run:
                for meeting in meetings or []:
                    state.reopen_cr(meeting)
                    state.complete_cr_task(meeting, 0, {'count': 1})
            return {'status': 'SUCCESS', 'failed': []}
        def load_task(number, config, state, meetings, dry_run=False):
            self.events.append(f'task{number}')
            if number == 1:
                if self.mode == 'error': raise OSError('synthetic task failure')
                if self.mode == 'interrupt': raise KeyboardInterrupt()
                if self.mode == 'failed': return {'status': 'FAILED', 'error': 'synthetic failed result'}
            if not dry_run:
                state.complete_cr_task('ALL', number, {'count': 1})
            return {'status': 'SUCCESS'}
        for name, function in (('cr_collect', collect),
                               ('cr_kg', lambda *a, **kw: load_task(1, *a, **kw)),
                               ('cr_vdb', lambda *a, **kw: load_task(2, *a, **kw))):
            module = ModuleType('tasks.' + name)
            setattr(module, 'run_' + name, function)
            sys.modules[module.__name__] = module
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        sys.path.insert(0, str(ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11'))
        self.pipeline = importlib.import_module('pipelines.cr_pipeline')
        self.logging = importlib.import_module('core.logging_ext')
        self.state = importlib.import_module('core.state_ext')
        root = logging.getLogger()
        handlers, level = root.handlers[:], root.level
        root.handlers = [logging.NullHandler()]
        root.setLevel(logging.WARNING)
        def restore_logging():
            for handler in root.handlers[:]:
                root.removeHandler(handler)
                handler.close()
            root.handlers = handlers
            root.setLevel(level)
        self.addCleanup(restore_logging)

    def run_main(self, root, arguments):
        config = root / 'config.json'
        config.write_text(json.dumps({'phase11': {'state_file': str(root / 'state.json')}}))
        with patch.object(self.logging, 'PROJECT_ROOT', root), \
                patch.object(sys, 'argv', ['cr_pipeline', '--config', str(config), *arguments]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.pipeline.main()

    def use_spec_pipeline(self, kind="tr", *, partial=False, omit_vdb=False, no_changes=False, empty_scope=False):
        processed_key = 'processed_specs' if kind == 'ts' else 'processed_trs'
        failed_key = 'failed_specs' if kind == 'ts' else 'failed_trs'
        def collect(config, state, targets=None, dry_run=False):
            self.events.append('collect_' + kind)
            if empty_scope:
                return {'status': 'SUCCESS', 'total_scanned': 0, 'unchanged_count': 0,
                        'skipped': [], 'collected_count': 0, 'failed_count': 0,
                        'collected': [], 'failed': [], 'new_trs': []}
            return {'status': 'SUCCESS', 'total_scanned': 1, 'unchanged_count': int(no_changes),
                    'skipped': ['38.900'] if no_changes else [], 'collected_count': 0 if no_changes else 2,
                    'failed_count': 0, 'collected': [] if no_changes else [
                {'spec': name} for name in targets or ['38.769', '38.770']],
                'failed': [], 'new_trs': []}
        def kg(config, state, targets=None, dry_run=False):
            names = targets or ['38.769', '38.770']
            done = names[:1] if partial else names
            failed = names[1:] if partial else []
            self.events.append(('kg_' + kind, tuple(names)))
            if not dry_run:
                for name in done:
                    getattr(state, 'start_' + kind)(name)
                    getattr(state, 'complete_' + kind + '_task')(name, 1, {'count': 1})
            return {'status': 'PARTIAL' if failed else 'SUCCESS',
                    processed_key: done, failed_key: failed}
        def vdb(config, state, targets=None, dry_run=False):
            self.events.append(('vdb_' + kind, tuple(targets or [])))
            if self.mode == 'interrupt': raise KeyboardInterrupt()
            done = [] if omit_vdb else targets or []
            if not dry_run:
                for name in done:
                    getattr(state, 'complete_' + kind + '_task')(name, 2, {'count': 1})
            return {'status': 'SUCCESS', processed_key: done, failed_key: [],
                    'auxiliary_status': self.auxiliary_status}
        def entity(config, state, targets=None, dry_run=False):
            self.events.append(('entity_ts', tuple(targets or [])))
            return {'status': self.entity_status}
        functions = [(kind + '_collect', collect), (kind + '_kg', kg), (kind + '_vdb', vdb)]
        if kind == 'ts': functions.append(('ts_entity', entity))
        for name, function in functions:
            module = ModuleType('tasks.' + name)
            setattr(module, 'run_' + name, function)
            sys.modules[module.__name__] = module
        self.pipeline = importlib.import_module('pipelines.' + kind + '_pipeline')
        for name, function in functions:
            setattr(self.pipeline, 'run_' + name, function)

    def test_actual_tr_main_partial_scope_stale_state_and_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prior = self.state.load_phase11_state(root / 'state.json')
            for name in ('38.769', '38.770'):
                prior.start_tr(name)
                prior.complete_tr_task(name, 1, {})
                prior.complete_tr_task(name, 2, {})
                prior.complete_tr(name)
            self.use_spec_pipeline(partial=True)
            with self.assertRaises(SystemExit) as caught:
                self.run_main(root, ['38.769', '38.770'])
            self.assertEqual(caught.exception.code, 1)
            self.assertIn(('vdb_tr', ('38.769',)), self.events)
            actual = self.state.load_phase11_state(root / 'state.json')
            self.assertEqual(actual.get_tr_entry('38.769')['status'], 'completed')
            self.assertEqual(actual.get_tr_entry('38.770')['status'], 'failed')
            self.use_spec_pipeline()
            for _ in range(2):
                self.run_main(root, ['38.769', '38.770'])
                actual = self.state.load_phase11_state(root / 'state.json')
                for name in ('38.769', '38.770'):
                    self.assertEqual(actual.get_tr_entry(name)['status'], 'completed')
                    self.assertNotIn('failure_reason', actual.get_tr_entry(name))

    def test_actual_tr_main_missing_vdb_interrupt_and_no_changes(self):
        for mode in ('omitted', 'interrupt'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                self.use_spec_pipeline(omit_vdb=mode == 'omitted')
                self.mode = mode
                with self.assertRaises(KeyboardInterrupt if mode == 'interrupt' else SystemExit):
                    self.run_main(root, ['38.769'])
                actual = self.state.load_phase11_state(root / 'state.json')
                self.assertNotEqual(actual.get_tr_entry('38.769')['status'], 'completed')
                self.assertFalse(any(isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers))
                self.mode = 'success'
                self.use_spec_pipeline()
                self.run_main(root, ['38.769'])
                self.assertEqual(self.state.load_phase11_state(root / 'state.json')
                                 .get_tr_entry('38.769')['status'], 'completed')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.use_spec_pipeline(no_changes=True)
            self.events.clear()
            self.run_main(root, ['--auto'])
            self.assertEqual(self.events, ['collect_tr'])
            self.assertFalse((root / 'state.json').exists())
            history = root / f'logs/tsg/RAN/formal/{self.wg}/phase-11/update_history.json'
            self.assertEqual(json.loads(history.read_text())[-1]['cq_result'], 'NO_CHANGES')

    def test_actual_ts_main_scope_auxiliary_entity_and_retry(self):
        for failure in ('partial', 'auxiliary', 'entity', 'interrupt'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                self.events.clear()
                self.use_spec_pipeline('ts', partial=failure == 'partial')
                self.auxiliary_status = 'FAILED' if failure == 'auxiliary' else 'SUCCESS'
                self.entity_status = 'FAILED' if failure == 'entity' else 'SUCCESS'
                self.mode = 'interrupt' if failure == 'interrupt' else 'success'
                with self.assertRaises(KeyboardInterrupt if failure == 'interrupt' else SystemExit):
                    self.run_main(root, ['38.769', '38.770'])
                actual = self.state.load_phase11_state(root / 'state.json')
                if failure == 'partial':
                    self.assertIn(('vdb_ts', ('38.769',)), self.events)
                    self.assertIn(('entity_ts', ('38.769',)), self.events)
                    self.assertEqual(actual.get_ts_entry('38.769')['status'], 'completed')
                else:
                    self.assertNotEqual(actual.get_ts_entry('38.769')['status'], 'completed')
                self.assertNotEqual(actual.get_ts_entry('38.770')['status'], 'completed')
                self.mode = self.auxiliary_status = self.entity_status = 'SUCCESS'
                self.use_spec_pipeline('ts')
                for _ in range(2):
                    self.run_main(root, ['38.769', '38.770'])
                    for name in ('38.769', '38.770'):
                        self.assertEqual(self.state.load_phase11_state(root / 'state.json')
                                         .get_ts_entry(name)['status'], 'completed')
                self.assertFalse(any(isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers))

    def test_actual_auto_empty_scope_preserves_completed_state_without_cq(self):
        for kind in ('ts', 'tr'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                state_path = root / 'state.json'
                state = self.state.load_phase11_state(state_path)
                getattr(state, f'complete_{kind}_task')('38.769', 0, {'version': 'j00'})
                getattr(state, f'update_{kind}_version')('38.769', 'j00')
                getattr(state, f'complete_{kind}')('38.769')
                before = state_path.read_bytes()
                self.use_spec_pipeline(kind, empty_scope=True)
                self.events.clear()
                self.run_main(root, ['--auto'])
                self.assertEqual(self.events, ['collect_' + kind])
                self.assertEqual(state_path.read_bytes(), before)
                history = root / f'logs/tsg/RAN/formal/{self.wg}/phase-11/update_history.json'
                record = json.loads(history.read_text())[-1]
                self.assertEqual(record['status'], 'SUCCESS')
                self.assertEqual(record['cq_result'], 'NO_TARGETS')
                self.assertEqual(record['metrics'][kind.upper() + '-0']['total_scanned'], 0)
                self.assertEqual(list(root.rglob('validation_report.json')), [])

    def test_actual_ts_main_auto_uses_collected_scope_and_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.use_spec_pipeline('ts')
            self.run_main(root, ['--auto'])
            self.assertIn(('vdb_ts', ('38.769', '38.770')), self.events)
            self.assertIn(('entity_ts', ('38.769', '38.770')), self.events)
            self.assertEqual(self.state.load_phase11_state(root / 'state.json')
                             .get_ts_entry('38.769')['status'], 'completed')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.use_spec_pipeline('ts')
            self.run_main(root, ['--dry-run', '38.769'])
            self.assertFalse((root / 'state.json').exists())
            self.assertFalse((root / 'logs').exists())

    def test_actual_manual_main_failure_interrupt_and_successful_retry(self):
        for mode in ('failed', 'error', 'interrupt'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                self.mode, self.rows = mode, [PASS]
                expected = SystemExit if mode == 'failed' else OSError if mode == 'error' else KeyboardInterrupt
                with self.assertRaises(expected) as caught:
                    self.run_main(root, [f'{self.wg}#101'])
                if mode == 'failed': self.assertEqual(caught.exception.code, 1)
                state = self.state.load_phase11_state(root / 'state.json')
                self.assertNotEqual(state.get_cr_entry(f'{self.wg}#101')['status'], 'completed')
                self.assertEqual(logging.getLogger().level, logging.WARNING)
                self.assertFalse(any(isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers))
                self.mode = 'success'
                for _ in range(2):
                    self.run_main(root, [f'{self.wg}#101'])
                    state = self.state.load_phase11_state(root / 'state.json')
                    self.assertEqual(state.get_cr_entry(f'{self.wg}#101')['status'], 'completed')
                    self.assertNotIn('failure_reason', state.get_cr_entry(f'{self.wg}#101'))
                history = root / f'logs/tsg/RAN/formal/{self.wg}/phase-11/update_history.json'
                records = json.loads(history.read_text())
                self.assertEqual([r['status'] for r in records],
                                 ['CANCELLED' if mode == 'interrupt' else 'FAILED', 'SUCCESS', 'SUCCESS'])

    def test_actual_auto_detection_then_no_changes_and_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'incremental_state.json').write_text(json.dumps({
                'processed_meetings': [f'{self.wg}#101'], 'meeting_details': {}}))
            self.run_main(root, ['--auto'])
            state = self.state.load_phase11_state(root / 'state.json')
            self.assertEqual(state.get_all_cr_completed_meetings(), [f'{self.wg}#101'])
            self.events.clear()
            self.run_main(root, ['--auto'])
            self.assertEqual(self.events, [])
            history = root / f'logs/tsg/RAN/formal/{self.wg}/phase-11/update_history.json'
            self.assertEqual(json.loads(history.read_text())[-1]['cq_result'], 'N/A')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.run_main(root, ['--dry-run', f'{self.wg}#101'])
            self.assertFalse((root / 'state.json').exists())
            self.assertFalse((root / 'logs').exists())

    def test_actual_main_cq_failure_precheck_rejection_and_validated_only_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.rows = [FAIL]
            with self.assertRaises(SystemExit) as caught:
                self.run_main(root, [f'{self.wg}#101'])
            self.assertEqual(caught.exception.code, 1)
            state = self.state.load_phase11_state(root / 'state.json')
            self.assertNotEqual(state.get_cr_entry(f'{self.wg}#101')['status'], 'completed')
            self.rows = [PASS]
            self.run_main(root, [f'{self.wg}#101'])
            self.assertEqual(self.state.load_phase11_state(root / 'state.json')
                             .get_cr_entry(f'{self.wg}#101')['status'], 'completed')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = self.pipeline.run_pre_checks.return_value
            report.all_passed = False
            with self.assertRaises(SystemExit) as caught:
                self.run_main(root, [f'{self.wg}#101'])
            self.assertEqual(caught.exception.code, 1)
            report.all_passed = True
            with self.assertRaises(SystemExit) as caught:
                self.run_main(root, ['--validate-only', f'{self.wg}#101'])
            self.assertEqual(caught.exception.code, 0)
            self.assertFalse((root / 'state.json').exists())
            self.assertFalse((root / 'logs').exists())

    def test_actual_auto_unreadable_history_fails_preserves_bytes_and_recovers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prior = root / 'incremental_state.json'
            prior.write_bytes(b'[]')
            self.events.clear()
            with self.assertRaises(SystemExit) as caught:
                self.run_main(root, ['--auto'])
            self.assertEqual(caught.exception.code, 1)
            self.assertEqual(self.events, [])
            self.assertEqual(prior.read_bytes(), b'[]')
            self.assertFalse((root / 'state.json').exists())
            prior.write_text(json.dumps({'processed_meetings': [f'{self.wg}#101'], 'meeting_details': {}}))
            self.run_main(root, ['--auto'])
            self.assertEqual(self.state.load_phase11_state(root / 'state.json')
                             .get_all_cr_completed_meetings(), [f'{self.wg}#101'])


class Ran2ActualMainTests(Ran1ActualMainTests):
    wg = "RAN2"

if __name__ == "__main__":
    unittest.main()
