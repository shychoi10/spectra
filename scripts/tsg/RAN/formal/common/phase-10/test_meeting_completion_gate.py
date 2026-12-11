#!/usr/bin/env python3
"""새 회의 완료 표시·CQ·자동 감지 오류를 합성 입력으로 검증한다.

Spec: WG별 phase-10 design-spec/new_meeting_update.md의 완료·오류 계약.
Ontology: 회의 ID와 처리 이력의 정합성.
Cycle: 모형 Task → 실제 CQ 종료 판정 → 임시 상태·이력 → 재감지.
배경: CQ나 원격 조회 실패를 정상 완료로 기록하지 않도록 확인한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py
LLM·네트워크·DB·기존 데이터: 접근하지 않는다. 실제 함수와 임시 파일만 사용한다.
"""
import argparse
import ast
import contextlib
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.update_runtime import (read_state_document, save_state_checked,
                                   update_execution_lock, UpdateInProgress, validate_auto_arguments)
from common.operation_targets import explicit_meeting_folder


def definitions(path, names, *, class_methods=None):
    nodes = []
    for node in ast.parse(path.read_text()).body:
        if not isinstance(node, (ast.FunctionDef, ast.ClassDef)) or node.name not in names:
            continue
        if class_methods and isinstance(node, ast.ClassDef) and node.name in class_methods:
            node.body = [member for member in node.body
                         if ((isinstance(member, ast.FunctionDef)
                              and member.name in class_methods[node.name])
                             or (isinstance(member, ast.Assign)
                                 and any(isinstance(target, ast.Name)
                                         and target.id in class_methods[node.name]
                                         for target in member.targets)))]
        nodes.append(node)
    if {node.name for node in nodes} != names:
        raise AssertionError(f"필수 정의 누락: {path}")
    return compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(path), "exec")


def production(wg, root):
    """운영 정의를 읽되 import 시의 서비스·모델·실제 설정 접근을 생략한다."""
    with patch.object(sys, "path", [str(ROOT / "scripts/common"), *sys.path]):
        from common.atomic_io import write_json_atomic as _write_json_atomic
    base = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-10"
    env = dict(globals(), WG=wg, PROJECT_ROOT=root, STATE_PATH=root / "state.json",
               _write_json_atomic=_write_json_atomic,
               HISTORY_PATH=root / "history.json", PHASE10_DIR=base,
               recorded_company_min_tdocs=lambda root: 10,
               EXIT_NOT_READY=3, _NOT_READY_MARKER="[NOT_READY]",
               LOG_BASE=root, PipelineConfig=SimpleNamespace,
               logger=logging.getLogger("meeting-completion-test"))
    exec(definitions(base / "core/config_loader.py", {
        "normalize_meeting_id", "canonicalize_meeting_id", "write_json_atomic",
        "MeetingState", "StateManager", "extract_meeting_number",
    }), env)
    methods = {"__init__", "run_task", "run_all", "_get_task_results", "_run_post_validation", "validate",
               "_task_2_kg_tdoc", "_task_4_vdb_tdoc", "_run_script", "_METRICS_MARKER"}
    exec(definitions(base / "pipelines/meeting_pipeline.py", {
        "MeetingPipeline", "_NotReady", "_append_history", "_save_validation_report", "main",
        "_echo_folded", "_not_ready_reason",
    }, class_methods={"MeetingPipeline": methods}), env)
    exec(definitions(base / "core/change_detector.py", {"ChangeDetector", "NewMeeting"}), env)
    return env


class CompletionGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-meeting-gate-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.stack.enter_context(patch.object(logging.getLogger("meeting-completion-test"), "disabled", True))

    def setup_wg(self, wg):
        root = self.root / wg
        root.mkdir(exist_ok=True)
        env = production(wg, root)
        state = env["StateManager"](root / "state.json")
        config = SimpleNamespace(wg=wg, source_dir=root / "source", meeting_end=102,
                                 meeting_start=100, ftp_base_url="https://example.invalid/",
                                 logs_dir=root / "logs")
        pipeline = env["MeetingPipeline"](config, state, f"{wg}#101", ftp_folder="fixture")
        for number in range(1, 5):
            setattr(pipeline, ("_task_1_collect", "_task_2_kg_tdoc", "_task_3_kg_resolution",
                               "_task_4_vdb_tdoc")[number - 1], lambda: {"synthetic": True})
        return env, state, config, pipeline, root

    def test_optional_connected_gate_runs_before_load_and_full_task2_stays_compatible(self):
        for number in range(1, 6):
            with self.subTest(wg=number):
                env, _, _, pipeline, _ = self.setup_wg(f'RAN{number}')
                events = []
                pipeline._run_script = lambda path, *args, **kwargs: events.append(path.name) or {'ok': True}
                task = env['MeetingPipeline']._task_2_kg_tdoc
                task(pipeline)
                self.assertEqual(events, ['01_company_normalization.py', '02_reference_classes.py',
                    '03_tdoc_instances.py', 'validate_formal_shacl.py', '01_load_kg.py'])
                events.clear()
                task(pipeline, before_load=lambda: events.append('connected'))
                self.assertEqual(events[-2:], ['connected', '01_load_kg.py'])
                events.clear()
                def reject():
                    raise ValueError('connected failure fixture')
                with self.assertRaises(ValueError):
                    task(pipeline, before_load=reject)
                self.assertNotIn('01_load_kg.py', events)

    def test_bounded_parse_and_media_worker_limit_is_explicit_and_full_default_is_preserved(self):
        for number in range(1, 6):
            with self.subTest(wg=number):
                wg = f'RAN{number}'
                env, _, config, pipeline, _ = self.setup_wg(wg)
                config.qdrant_tdoc_collection = wg.lower() + '_tdoc_chunks'
                meeting_dirs = [f'{wg}#101', f'{wg}#101b']
                env['parsed_meeting_dir_names'] = lambda *args, **kwargs: meeting_dirs
                calls = []
                pipeline._run_script = lambda path, args=None, description='': calls.append((path.name, args)) or {}
                task = env['MeetingPipeline']._task_4_vdb_tdoc
                task(pipeline)
                media_scripts = ['04_enhance_figures.py', '05_enhance_equations.py',
                                 '06_update_chunks.py', '07_rechunk_all.py']
                expected_scripts = ['03_parse_full_scope.py',
                                    *[name for name in media_scripts for _ in meeting_dirs],
                                    '02_load_qdrant.py']
                self.assertEqual([name for name, _ in calls], expected_scripts)
                for name, args in calls:
                    self.assertNotIn('--workers', args, name)
                for workers in (1, 3):
                    calls.clear()
                    task(pipeline, workers=workers)
                    self.assertEqual([name for name, _ in calls], expected_scripts)
                    for name, args in calls[:-1]:
                        self.assertEqual(args[args.index('--workers') + 1], str(workers), name)
                        self.assertEqual(args.count('--workers'), 1, name)
                    self.assertIn(wg, calls[0][1])
                    for index, (_, args) in enumerate(calls[1:-1]):
                        self.assertEqual(args[args.index('--meeting') + 1],
                                         meeting_dirs[index % len(meeting_dirs)])
                    self.assertNotIn('--workers', calls[-1][1])
                calls.clear()
                with self.assertRaises(ValueError):
                    task(pipeline, workers=0)
                self.assertEqual(calls, [])

    def validator(self, env, meeting_id, *, mode="pass", events=None):
        events = events if events is not None else []
        results = [] if mode == "empty" else [SimpleNamespace(
            cq_id="CQ-fixture", description="synthetic", passed=mode != "fail", detail="", value=1)]
        report = SimpleNamespace(meeting_id=meeting_id, results=results,
                                 pass_count=sum(r.passed for r in results),
                                 all_passed=all(r.passed for r in results))

        class Validator:
            def __init__(self, *_):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                events.append("validator_closed")
                if mode == "close_error":
                    raise RuntimeError("synthetic close error")

            def run_all(self):
                events.append("cq_ran")
                if mode == "query_error":
                    raise RuntimeError("synthetic query error")
                return report

        env["PostValidator"] = Validator

    def test_ran1_state_write_errors_interrupts_reload_committed_data_and_retry(self):
        self.check_state_write_errors_interrupts_reload_and_retry("RAN1")

    def test_task2_checks_current_jsonld_before_loading_without_resealing_counts(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, _, pipeline, root = self.setup_wg(wg)
                del pipeline._task_2_kg_tdoc  # setup_wg의 대체 함수 대신 실제 Task2를 호출한다.
                phase1 = root / f"scripts/tsg/RAN/formal/{wg}/phase-1"
                expected = [
                    [sys.executable, str(phase1 / "jsonld/01_company_normalization.py"),
                     "--min-company-tdocs", "10"],
                    [sys.executable, str(phase1 / "jsonld/02_reference_classes.py")],
                    [sys.executable, str(phase1 / "jsonld/03_tdoc_instances.py")],
                    [sys.executable, str(root / "scripts/common/bootstrap/validate_formal_shacl.py"),
                     "--wg", wg, "--phase", "1"],
                    [sys.executable, str(phase1 / "neo4j/01_load_kg.py")],
                ]
                calls = []

                def run(command, **kwargs):
                    calls.append(command)
                    self.assertEqual(kwargs, {"cwd": str(Path(command[1]).parent),
                                              "capture_output": True, "text": True})
                    output = (pipeline._METRICS_MARKER + '{"nodes":2}\n'
                              if command == expected[-1] else "")
                    return subprocess.CompletedProcess(command, 0, output, "")

                with patch.object(env["subprocess"], "run", side_effect=run), \
                        patch.object(state, "complete_task", wraps=state.complete_task) as complete:
                    self.assertTrue(pipeline.run_task(2))
                self.assertEqual(calls, expected)
                complete.assert_called_once_with(pipeline._meeting_id, 2, results={"nodes": 2})
                self.assertEqual(state.get_meeting_detail(pipeline._meeting_id).tasks_completed, [2])

    def test_task2_failed_shacl_blocks_load_and_task_completion(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, _, pipeline, _ = self.setup_wg(wg)
                del pipeline._task_2_kg_tdoc
                calls = []

                def run(command, **kwargs):
                    calls.append(command)
                    is_shacl = Path(command[1]).name == "validate_formal_shacl.py"
                    return subprocess.CompletedProcess(
                        command, 1 if is_shacl else 0, "",
                        "synthetic SHACL constraint failure" if is_shacl else "")

                with patch.object(env["subprocess"], "run", side_effect=run), \
                        patch.object(state, "complete_task", wraps=state.complete_task) as complete:
                    self.assertFalse(pipeline.run_task(2))
                self.assertEqual([Path(command[1]).name for command in calls], [
                    "01_company_normalization.py", "02_reference_classes.py",
                    "03_tdoc_instances.py", "validate_formal_shacl.py"])
                self.assertEqual(calls[-1][-4:], ["--wg", wg, "--phase", "1"])
                complete.assert_not_called()
                detail = state.get_meeting_detail(pipeline._meeting_id)
                self.assertNotIn(2, detail.tasks_completed)
                self.assertEqual(detail.status, "failed")

    def test_ran2_state_write_errors_interrupts_reload_committed_data_and_retry(self):
        self.check_state_write_errors_interrupts_reload_and_retry("RAN2")

    def test_ran3_root_scan_requires_directory_classification(self):
        from bs4 import BeautifulSoup
        from urllib.parse import unquote

        env, state, config, _, _ = self.setup_wg("RAN3")
        detector_type = env["ChangeDetector"]
        detector = detector_type.__new__(detector_type)
        detector._config, detector._state = config, state
        config.ftp_verify_ssl, config.ftp_timeout = True, 1
        for label, listing, expected in (
                ("files only", ({"TSGR3_101"}, set()), []),
                ("typed directories", ({"TSGR3_102"}, {"TSGR3_101"}), ["TSGR3_101"]),
                ("empty listing", (set(), set()), [])):
            with self.subTest(listing=label), patch.object(
                    detector, "_list_entries", return_value=listing):
                self.assertEqual(detector._scan_ftp_root(), expected)

        env.update(BeautifulSoup=BeautifulSoup, unquote=unquote,
                   requests=SimpleNamespace(RequestException=RuntimeError),
                   require_tls_verification=lambda value: value)
        response = SimpleNamespace(
            text='<a href="https://example.invalid/TSGR3_101">TSGR3_101</a>',
            raise_for_status=lambda: None)
        detector._session = SimpleNamespace(get=lambda *args, **kwargs: response)
        with self.subTest(listing="unclassified root links"), self.assertRaises(RuntimeError):
            detector._scan_ftp_root()

    def test_ran3_state_write_errors_interrupts_reload_committed_data_and_retry(self):
        self.check_state_write_errors_interrupts_reload_and_retry("RAN3")

    def check_state_write_errors_interrupts_reload_and_retry(self, wg):
        env, _, _, _, root = self.setup_wg(wg)
        meeting = f"{wg}#101"
        state_type = env["StateManager"]
        path = root / "state.json"
        operations = {
            "start": lambda state: state.start_meeting(meeting),
            "task": lambda state: state.complete_task(meeting, 2, {"nodes": 2}),
            "complete": lambda state: state.complete_meeting(meeting),
            "fail": lambda state: state.fail_task(meeting, 1, "synthetic"),
            "defer": lambda state: state.defer_task(meeting, 1, "synthetic"),
        }
        replace = os.replace
        for name, action in operations.items():
            for boundary in ("fsync", "replace", "after_replace"):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(action=name, boundary=boundary, error=error.__name__):
                        path.unlink(missing_ok=True)
                        state = state_type(path)
                        state.start_meeting(meeting)
                        state.complete_task(meeting, 1, {"nodes": 1})
                        if name in {"start", "fail", "defer"}:
                            state.complete_meeting(meeting)
                        previous = path.read_bytes()
                        def interrupted(source, destination):
                            replace(source, destination)
                            raise error("synthetic interruption after publication")
                        operation = "replace" if boundary == "after_replace" else boundary
                        effect = interrupted if boundary == "after_replace" else error("synthetic write failure")
                        with patch.object(os, operation, side_effect=effect), self.assertRaises(error):
                            action(state)
                        fresh = state_type(path)
                        self.assertEqual(state._data, fresh._data)
                        if boundary != "after_replace":
                            self.assertEqual(path.read_bytes(), previous)
                        self.assertFalse(list(root.glob(".state.json.*.tmp")))
                        action(state)
                        self.assertEqual(state._data, state_type(path)._data)
                        action(state)
                        self.assertEqual(state._data, state_type(path)._data)
        path.unlink()
        state = state_type(path)
        with patch.object(os, "fsync", side_effect=KeyboardInterrupt("synthetic first write")), \
                self.assertRaises(KeyboardInterrupt):
            state.start_meeting(meeting)
        self.assertFalse(path.exists())
        self.assertEqual(state._data, state_type(path)._data)
        state.complete_task(meeting, 1)
        previous = path.read_bytes()
        with self.assertRaises(TypeError):
            state.complete_task(meeting, 2, {"unserializable": object()})
        self.assertEqual(path.read_bytes(), previous)
        self.assertEqual(state._data, state_type(path)._data)
        state.complete_task(meeting, 2, {"nodes": 2})
        self.assertEqual(state.get_meeting_detail(meeting).tasks_completed, [1, 2])

    def test_completion_follows_passed_cq_report_and_validator_close(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, _, pipeline, root = self.setup_wg(wg)
                events = []
                self.validator(env, pipeline._meeting_id, events=events)
                original = state.complete_meeting

                def complete(meeting_id):
                    self.assertEqual(events, ["cq_ran", "validator_closed"])
                    self.assertTrue((root / "validation_report.json").is_file())
                    original(meeting_id)

                state.complete_meeting = complete
                self.assertTrue(pipeline.run_all(skip_validate=True, run_dir=root))
                self.assertEqual(state.get_processed_meetings(), [pipeline._meeting_id])
                self.assertEqual(json.loads((root / "history.json").read_text())[-1]["status"], "success")

    def test_failed_empty_and_error_cq_never_records_completion(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            for mode in ("fail", "empty", "query_error", "close_error", "report_error"):
                with self.subTest(wg=wg, mode=mode):
                    env, state, _, pipeline, root = self.setup_wg(wg)
                    self.validator(env, pipeline._meeting_id, mode=mode)
                    if mode == "report_error":
                        env["_save_validation_report"] = lambda *a, **k: (_ for _ in ()).throw(
                            OSError("synthetic report write error"))
                    self.assertFalse(pipeline.run_all(skip_validate=True, run_dir=root))
                    self.assertEqual(state.get_processed_meetings(), [])
                    detail = state.get_meeting_detail(pipeline._meeting_id)
                    self.assertEqual(detail.tasks_completed, [1, 2, 3, 4])
                    self.assertEqual(detail.status, "in_progress")
                    self.assertEqual(json.loads((root / "history.json").read_text())[-1]["status"], "partial")

    def test_retry_removes_old_completed_alias_and_remains_detectable(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, config, pipeline, root = self.setup_wg(wg)
                state._data["processed_meetings"] = [f"{wg}#101-e"]
                self.validator(env, pipeline._meeting_id, mode="fail")
                self.assertFalse(pipeline.run_all(skip_validate=True, run_dir=root))
                self.assertEqual(state._data["processed_meetings"], [])
                detector = object.__new__(env["ChangeDetector"])
                detector._config, detector._state = config, state
                detector._scan_ftp_root = lambda: [f"TSGR{wg[-1]}_101"]
                detector._check_final_report = lambda _: {"status": "COMPLETE"}
                self.assertEqual([m.meeting_id for m in detector.scan_new_meetings()], [pipeline._meeting_id])

    def test_stale_processed_list_uses_current_detail_without_writing(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                _, state, _, _, root = self.setup_wg(wg)
                state._data["processed_meetings"] = [f"{wg}#{n}-e" for n in range(101, 106)]
                state._data["meeting_details"] = {
                    f"{wg}#{n}": {"status": status}
                    for n, status in zip(range(101, 105), ("failed", "in_progress", "not_ready", "completed"))
                }
                self.assertEqual(state.get_processed_meetings(), [f"{wg}#104", f"{wg}#105"])
                self.assertFalse((root / "state.json").exists())

    def test_dry_run_preserves_files_and_skips_cq(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                _, state, _, pipeline, root = self.setup_wg(wg)
                pipeline._dry_run = True
                pipeline._run_post_validation = lambda **_: self.fail("dry run called CQ")
                self.assertTrue(pipeline.run_all(skip_validate=True))
                self.assertEqual(list(root.iterdir()), [])
                self.assertEqual(state.get_processed_meetings(), [])

    def test_standalone_task_interrupt_reopens_old_completion_and_preserves_prerequisites(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            for dry_run in (False, True):
                with self.subTest(wg=wg, dry_run=dry_run):
                    _, state, _, pipeline, root = self.setup_wg(wg)
                    meeting = pipeline._meeting_id
                    state.start_meeting(meeting)
                    for task in (1, 2, 3, 4):
                        state.complete_task(meeting, task, {"synthetic": True})
                    state.complete_meeting(meeting)
                    previous = (root / "state.json").read_bytes()
                    pipeline._dry_run = dry_run
                    def interrupted():
                        detail = state.get_meeting_detail(meeting)
                        self.assertEqual(detail.status, "completed" if dry_run else "in_progress")
                        self.assertEqual(detail.tasks_completed, [1, 2, 3, 4])
                        raise KeyboardInterrupt("synthetic interruption during standalone task")
                    pipeline._task_2_kg_tdoc = interrupted
                    with self.assertRaises(KeyboardInterrupt):
                        pipeline.run_task(2)
                    if dry_run:
                        self.assertEqual((root / "state.json").read_bytes(), previous)
                    else:
                        self.assertEqual(state.get_processed_meetings(), [])

    def test_successful_retry_supersedes_failed_alias_detail(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, _, pipeline, root = self.setup_wg(wg)
                state._data["processed_meetings"] = [f"{wg}#101-e"]
                state._data["meeting_details"] = {f"{wg}#101-e": {"status": "failed"}}
                self.validator(env, pipeline._meeting_id)
                self.assertTrue(pipeline.run_all(skip_validate=True, run_dir=root))
                self.assertEqual(state.get_processed_meetings(), [f"{wg}#101"])
                self.assertEqual(state._data["meeting_details"][f"{wg}#101-e"]["status"], "failed")

    def test_scan_errors_propagate_and_successful_empty_or_not_ready_remains_empty(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, config, _, _ = self.setup_wg(wg)
                detector = object.__new__(env["ChangeDetector"])
                detector._config, detector._state = config, state
                detector._list_entries = lambda _: None
                with self.assertRaises(RuntimeError):
                    detector.scan_new_meetings()
                detector._list_entries = lambda _: (set(), set())
                self.assertEqual(detector.scan_new_meetings(), [])
                folder = f"TSGR{wg[-1]}_101"
                detector._scan_ftp_root = lambda: [folder]
                detector._check_final_report = lambda _: {"status": "ERROR", "reason": "synthetic"}
                with self.assertRaises(RuntimeError):
                    detector.scan_new_meetings()
                detector._check_final_report = lambda _: {"status": "NOT_READY"}
                self.assertEqual(detector.scan_new_meetings(), [])
                detector._scan_ftp_root = lambda: [folder, folder + "-e"]
                detector._list_docs = lambda _: None
                with self.assertRaises(RuntimeError):
                    detector.scan_new_meetings()

    def test_report_subfolder_http_error_is_not_ignored(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, _, config, _, _ = self.setup_wg(wg)
                env["minutes_recognizer"] = SimpleNamespace(find_report_dirs=lambda _: ["Report"])
                detector = object.__new__(env["ChangeDetector"])
                detector._config = config
                listing = iter([(set(), {"Report"}), ({"report.docx"}, {"History"}), None])
                detector._list_entries = lambda _: next(listing)
                self.assertEqual(detector._check_final_report("fixture")["status"], "ERROR")

    def test_auto_cli_returns_nonzero_when_scan_fails(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, state, config, _, _ = self.setup_wg(wg)
                env.update(load_config=lambda _: config, load_state=lambda _: state,
                           state_path_for_config=lambda *a, **k: None,
                           _init_log_base=lambda *a, **k: None,
                           ChangeDetector=lambda *a: SimpleNamespace(close=lambda: None, scan_new_meetings=lambda **k: (
                               _ for _ in ()).throw(RuntimeError("synthetic HTTP failure"))))
                with patch.object(sys, "argv", ["meeting_pipeline", "--auto", "--dry-run"]):
                    with self.assertRaises(SystemExit) as raised:
                        env["main"]()
                self.assertEqual(raised.exception.code, 1)

    def test_auto_cli_rejects_ambiguous_scope_before_config_or_state_access(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            for flags in (["--auto", f"{wg}#101"], ["--auto", "--task", "1"],
                          ["--auto", "--validate-only"]):
                with self.subTest(wg=wg, flags=flags):
                    env, _, _, _, _ = self.setup_wg(wg)
                    def unexpected(*args, **kwargs):
                        self.fail("ambiguous auto selection reached configuration or state")
                    env.update(load_config=unexpected, load_state=unexpected)
                    with patch.object(sys, "argv", ["meeting_pipeline", *flags]):
                        with self.assertRaises(SystemExit) as raised:
                            env["main"]()
                    self.assertEqual(raised.exception.code, 2)

    def test_cli_rejects_unsafe_meeting_ids_before_log_or_state_access(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            env, _, config, _, _ = self.setup_wg(wg)
            def unexpected(*args, **kwargs):
                self.fail("invalid meeting ID reached log/state access")
            env.update(load_config=lambda _: config, state_path_for_config=unexpected,
                       _init_log_base=unexpected, load_state=unexpected, PostValidator=unexpected)
            for meeting_id in (f"{wg}#101/../../outside", f"{wg}#101\\outside",
                               f"{wg}#101\n", "RAN9#101", f"{wg}_101"):
                for flags in ([], ["--validate-only"]):
                    with self.subTest(wg=wg, meeting_id=meeting_id, flags=flags):
                        with patch.object(sys, "argv", ["meeting_pipeline", meeting_id, *flags]):
                            with self.assertRaises(SystemExit) as raised:
                                env["main"]()
                        self.assertEqual(raised.exception.code, 2)

    def test_cli_rejects_ambiguous_ftp_folder_before_config_access(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            for flags in (["--auto"], [], [f"{wg}#101", "--validate-only"]):
                with self.subTest(wg=wg, flags=flags):
                    env, _, _, _, _ = self.setup_wg(wg)
                    env["load_config"] = lambda *_: self.fail("invalid folder mode read config")
                    with patch.object(sys, "argv", ["meeting_pipeline", *flags,
                                                   "--ftp-folder", f"TSGR{wg[-1]}_101-e"]):
                        with self.assertRaises(SystemExit) as raised:
                            env["main"]()
                    self.assertEqual(raised.exception.code, 2)

    def test_explicit_ftp_folder_rejects_other_meetings_or_paths_before_state_access(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            env, _, config, _, _ = self.setup_wg(wg)
            env.update(load_config=lambda _: config,
                       state_path_for_config=lambda *a, **k: self.fail("invalid folder accessed state"),
                       _init_log_base=lambda *a, **k: self.fail("invalid folder created logs"))
            for folder in ("", ".", "..", "../TSGR1_101", "/TSGR1_101",
                           f"TSGR{wg[-1]}_101/../102", f"TSGR{wg[-1]}_101\\child",
                           f"TSGR{wg[-1]}_101\n", f"TSGR{wg[-1]}_102", "TSGR9_101",
                           f"TSGR{wg[-1]}_101bis", f"TSGR{wg[-1]}_101-cancelled"):
                with self.subTest(wg=wg, folder=folder):
                    with patch.object(sys, "argv", ["meeting_pipeline", f"{wg}#101",
                                                   "--ftp-folder", folder, "--dry-run"]):
                        with self.assertRaises(SystemExit) as raised:
                            env["main"]()
                    self.assertEqual(raised.exception.code, 2)

    def test_manual_cli_passes_exact_folder_to_pipeline_without_normalizing_raw_name(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            folder = f"TSGR{wg[-1]}_101-e"
            with self.subTest(wg=wg):
                env, state, config, _, _ = self.setup_wg(wg)
                calls = []

                def pipeline(*args, **kwargs):
                    calls.append((args, kwargs))
                    return SimpleNamespace(validate=lambda **_: (True, ""),
                                           run_all=lambda **_: True)

                env.update(load_config=lambda _: config, load_state=lambda _: state,
                           state_path_for_config=lambda *a, **k: None,
                           _init_log_base=lambda *a, **k: None,
                           _file_logging_scope=lambda *_: contextlib.nullcontext(),
                           MeetingPipeline=pipeline)
                with patch.object(sys, "argv", ["meeting_pipeline", f"{wg}#101",
                                               "--ftp-folder", folder, "--dry-run"]):
                    env["main"]()
                self.assertEqual(calls, [((config, state, f"{wg}#101"),
                                         {"dry_run": True, "ftp_folder": folder})])

    def test_validate_only_requires_nonempty_cq_and_allows_historical_meeting(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            for mode in ("empty", "fail", "pass"):
                with self.subTest(wg=wg, mode=mode):
                    env, state, config, _, root = self.setup_wg(wg)
                    meeting_id = f"{wg}#1a"  # Outside current incremental range, valid syntax.
                    self.validator(env, meeting_id, mode=mode)
                    env.update(load_config=lambda _: config, load_state=lambda _: state,
                               state_path_for_config=lambda *a, **k: None,
                               _init_log_base=lambda *a, **k: None)
                    with patch.object(sys, "argv", ["meeting_pipeline", meeting_id, "--validate-only"]):
                        if mode == "pass":
                            env["main"]()
                        else:
                            with self.assertRaises(SystemExit) as raised:
                                env["main"]()
                            self.assertEqual(raised.exception.code, 1)
                    report = json.loads((root / f"validation_{wg}_1a.json").read_text())
                    self.assertEqual(report["meeting_id"], meeting_id)
                    self.assertEqual(state.get_processed_meetings(), [])

    def test_config_scope_matches_fixed_wg_defaults_before_credentials(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, _, _, _, root = self.setup_wg(wg)
                credential_calls = []
                env.update(PROJECT_ROOT=root, CONFIG_PATH=root / "config.json",
                           axis=SimpleNamespace(bolt_uri=lambda value: f"bolt://{value}",
                                                ftp_url=lambda value, **_: f"https://{value}/",
                                                tree_path=lambda *a, **k: root / "synthetic"),
                           require_tls_verification=lambda value: value,
                           credentials=SimpleNamespace(secret=lambda name: credential_calls.append(name) or "fixture"))
                path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-10/core/config_loader.py"
                exec(definitions(path, {"PipelineConfig"}), env)
                config_path = root / "config.json"
                for foreign in ("RAN9", None, "", "RAN1" if wg != "RAN1" else "RAN2"):
                    config_path.write_text(json.dumps({"scope": {"wg": foreign}}))
                    with self.assertRaisesRegex(ValueError, "scope.wg"):
                        env["PipelineConfig"].load(config_path)
                self.assertEqual(credential_calls, [])
                for scope in ({}, {"wg": wg, "meeting_range": {"start": 100, "end": 102}}):
                    config_path.write_text(json.dumps({"scope": scope}))
                    config = env["PipelineConfig"].load(config_path)
                    self.assertEqual(config.wg, wg)
                    self.assertEqual(config.neo4j_uri, f"bolt://{wg}")
                    self.assertEqual(config.qdrant_tdoc_collection, f"{wg.lower()}_tdoc_chunks")
                    self.assertFalse(config.validate_meeting_id(f"{wg}#101\n")[0])
                self.assertEqual((config.meeting_start, config.meeting_end), (100, 102))

    def test_fixed_name_cq_report_preserves_previous_bytes_and_mode_on_write_failure(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg):
                env, _, _, _, root = self.setup_wg(wg)
                filename = f"validation_{wg}_101.json"
                path = root / filename
                prior = b'{"previous_report":"retained"}\n'
                path.write_bytes(prior)
                path.chmod(0o640)
                report = SimpleNamespace(meeting_id=f"{wg}#101", results=[SimpleNamespace(
                    cq_id="CQ-fixture", description="synthetic", passed=True, detail="", value=1)],
                    pass_count=1)
                for failure in ("serialization", "fsync", "replace"):
                    with self.subTest(failure=failure):
                        metrics = {"invalid": object()} if failure == "serialization" else {}
                        operation = (contextlib.nullcontext() if failure == "serialization" else
                                     patch.object(env["os"], failure, side_effect=OSError("synthetic disk failure")))
                        with operation, self.assertRaises(TypeError if failure == "serialization" else OSError):
                            env["_save_validation_report"](root, report, metrics, filename=filename)
                        self.assertEqual(path.read_bytes(), prior)
                        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
                        self.assertEqual(list(root.iterdir()), [path])
                env["_save_validation_report"](root, report, {}, filename=filename)
                self.assertEqual(json.loads(path.read_text())["cq_summary"], "1/1 PASS")
                self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_loader_target_mismatch_stops_before_connections_tasks_or_state_writes(self):
        for wg in (f"RAN{n}" for n in range(1, 6)):
            with self.subTest(wg=wg), patch.dict(os.environ, {"NEO4J_USER": "fixture-user"}, clear=True):
                env, state, config, pipeline, root = self.setup_wg(wg)
                expected_uri = f"bolt://localhost:{7686 + int(wg[-1])}"
                env.update(axis=SimpleNamespace(PROJECT_ROOT=root, bolt_uri=lambda _: expected_uri),
                           credentials=SimpleNamespace(neo4j_password=lambda: "synthetic-password",
                                                       MissingCredential=RuntimeError))
                exec(definitions(ROOT / "scripts/common/common/operation_targets.py", {
                    "bounded_update_scope", "canonical_neo4j_errors", "phase10_target_errors"}), env)
                config.neo4j_uri, config.neo4j_user = expected_uri, "fixture-user"
                config.neo4j_password, config.neo4j_database = "synthetic-password", "neo4j"
                config.qdrant_host, config.qdrant_port = "localhost", 6333
                config.qdrant_tdoc_collection = "custom_registered_collection"
                config.validate_meeting_id = lambda _: (True, "")
                connections = []
                env["run_pre_check"] = lambda *a, **k: connections.append("connect") or SimpleNamespace(all_ok=True)
                env["check_embedding_space"] = lambda *a, **k: connections.append("dimension") or (True, "")
                self.assertTrue(pipeline.validate()[0])
                self.assertEqual(connections, ["connect", "dimension"])
                state.start_meeting = lambda _: self.fail("unsupported target wrote meeting state")
                for name, replacement in (("neo4j_uri", "bolt://other.invalid:9999"),
                                          ("neo4j_user", "other-user"),
                                          ("neo4j_password", "other-password"),
                                          ("neo4j_database", "other-database"),
                                          ("qdrant_host", "other.invalid"), ("qdrant_port", 9999)):
                    with self.subTest(field=name):
                        original = getattr(config, name)
                        setattr(config, name, replacement)
                        connections.clear()
                        self.assertFalse(pipeline.run_all(run_dir=root))
                        self.assertEqual(connections, [])
                        self.assertEqual(list(root.iterdir()), [])
                        setattr(config, name, original)
                with patch.dict(os.environ, {"NEO4J_URI": "bolt://other.invalid:9999"}):
                    connections.clear()
                    self.assertFalse(pipeline.run_all(run_dir=root))
                    self.assertEqual(connections, [])
                    self.assertEqual(list(root.iterdir()), [])
                    self.assertEqual(env["phase10_target_errors"](config, (1,)), [])
                    self.assertEqual(env["phase10_target_errors"](config, (2,)), [])
                config.neo4j_uri = "bolt://other.invalid:9999"
                self.assertEqual(env["phase10_target_errors"](config, (4,)), [])
                config.neo4j_uri = expected_uri
                with patch.dict(os.environ, {"NEO4J_USER": ""}):
                    config.neo4j_user = ""
                    self.assertTrue(env["phase10_target_errors"](config, (2,)))


if __name__ == "__main__":
    unittest.main()
