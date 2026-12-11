#!/usr/bin/env python3
"""test_runtime_state_paths.py — 증분 이력의 경로·조회·재개 계약을 격리 검증한다.

Spec: Phase-10 §2.2와 Phase-11 §2.3·§2.4·§4.1.
Ontology: 기존 상태 스키마와 선행 Task 판정을 유지한다.
Cycle: 설정 읽기 → 이력 조회 → 중단 후 재개.
배경: 기본 설정을 명시한 실행과 생략한 실행이 같은 이력을 사용해야 한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_runtime_state_paths.py
LLM 호출·DB·모델·네트워크: 없음. 소스만 임시 복사하고 합성 상태를 사용한다.
"""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
WGS = tuple(f"RAN{i}" for i in range(1, 6))


def _probe(root: Path, mode: str) -> None:
    """독립 프로세스에서 복사된 소스와 합성 JSON만 실행한다."""
    def blocked(*args, **kwargs):
        raise AssertionError("격리 시험이 외부 실행 또는 네트워크를 요청했습니다")

    socket.socket.connect = blocked
    socket.create_connection = blocked
    socket.socket = blocked
    subprocess.Popen = blocked
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda *args, **kwargs: False
    sys.modules["dotenv"] = dotenv
    credentials = types.ModuleType("common.credentials")
    credentials.secret = lambda name: "synthetic-fixture"
    sys.modules["common.credentials"] = credentials
    sys.path.insert(0, str(root / "scripts/common/common"))

    def load(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    def put(path: Path, value: dict) -> bytes:
        raw = (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return raw

    if mode in {"grammar", "grammar_invalid"}:
        for wg in WGS:
            state = root / "logs/tsg/RAN/formal" / wg / "phase-10/incremental_state.json"
            meetings = [f"{wg}#101", f"{wg}#101bis-e"]
            if mode == "grammar_invalid" and wg == "RAN1":
                meetings[0] = "RAN2#101"
            put(state, {"processed_meetings": meetings, "meeting_details": {}, "last_updated": "fixture"})
        import runpy
        grammar = root / "scripts/tsg/RAN/formal/common/phase-10/test_meeting_id_grammar.py"
        with patch.object(sys, "argv", [str(grammar), "--audit-local"]):
            runpy.run_path(str(grammar), run_name="__main__")
        return

    for wg in WGS:
        base = root / "scripts/tsg/RAN/formal" / wg
        p10 = load(f"fixture_{wg}_p10", base / "phase-10/core/config_loader.py")
        p11 = load(f"fixture_{wg}_p11", base / "phase-11/core/state_ext.py")
        config = load(f"fixture_{wg}_config", base / "phase-11/core/config_ext.py")
        expected10 = root / "logs/tsg/RAN/formal" / wg / "phase-10/incremental_state.json"
        expected11 = root / "logs/tsg/RAN/formal" / wg / "phase-11/phase11_state.json"
        canonical = base / "phase-10/config/pipeline_config.json"
        if mode == "defaults":
            assert p10.STATE_PATH == expected10
            assert p11.DEFAULT_STATE_PATH == expected11
            direct = config.Phase11Config()
            for selected in (direct.ts_docx_input_dir, direct.cr_csv_dir,
                             direct.cr_docx_input_dir, direct.tr_docx_input_dir,
                             direct.tr_impact_csv):
                assert wg in selected.parts, (wg, selected)
            for path in (None, canonical, canonical.parent / "../config/pipeline_config.json"):
                assert p10.state_path_for_config(path) == expected10
                cfg = config.load_phase11_config(path)
                assert cfg.state_file == expected11
                assert cfg.phase10_state_path == expected10
            assert not (root / "logs").exists(), "조회가 파일 또는 폴더를 만들었습니다"
        elif mode == "custom":
            custom = root / "custom" / wg / "pipeline_config.json"
            put(custom, {"scope": {"wg": wg}, "phase11": {}})
            cfg = config.load_phase11_config(custom)
            assert cfg.phase10_state_path == custom.parent / "incremental_state.json"
            assert cfg.phase10_state_path == p10.state_path_for_config(custom, wg=wg)
            assert cfg.state_file == expected11
            override = root / "explicit" / wg / "state.json"
            assert p10.StateManager(override)._path == override
            assert p11.Phase11StateManager(override)._path == override
            for explicit in (str(override), f"selected/{wg}/phase11.json"):
                put(custom, {"scope": {"wg": wg}, "phase11": {"state_file": explicit}})
                assert config.load_phase11_config(custom).state_file == root / explicit
            assert not (root / "logs").exists()
        elif mode == "readonly":
            for module, manager, path, value in (
                (p10, p10.StateManager, expected10, {"processed_meetings": [f"{wg}#101"], "meeting_details": {}, "last_updated": "fixture", "embedding_model_version": "old"}),
                (p11, p11.Phase11StateManager, expected11, {"ts_pipeline": {"38.211": {"tasks_completed": [1]}}, "cr_pipeline": {}, "tr_pipeline": {}, "last_updated": "fixture", "embedding_model_version": "old"}),
            ):
                raw = put(path, value)
                path.chmod(0o444)
                before = path.stat()
                with patch.object(module, "write_json_atomic", side_effect=blocked):
                    selected = manager()
                    assert "embedding_model_version" not in selected._data
                after = path.stat()
                assert path.read_bytes() == raw
                assert (before.st_ino, before.st_mtime_ns, before.st_mode) == (after.st_ino, after.st_mtime_ns, after.st_mode)
                missing = path.parent / "missing.json"
                with patch.object(module, "write_json_atomic", side_effect=blocked):
                    manager(missing)
                assert not missing.exists()
        elif mode == "resume":
            meeting = f"{wg}#101"
            state = p10.StateManager()
            state.start_meeting(meeting)
            state.complete_task(meeting, 1, {"count": 7})
            state.fail_task(meeting, 2, "synthetic interruption")
            resumed = p10.StateManager(p10.state_path_for_config(canonical))
            assert resumed.is_task_completed(meeting, 1)
            assert not resumed.is_task_completed(meeting, 2)
            assert resumed.get_meeting_detail(meeting).failure_reason == "synthetic interruption"
            resumed.complete_task(meeting, 2)
            resumed.complete_meeting(meeting)
            assert p10.StateManager().get_processed_meetings() == [meeting]
            state11 = p11.Phase11StateManager()
            for pipeline, target in (("ts", "38.211"), ("cr", meeting), ("tr", "38.900")):
                getattr(state11, f"start_{pipeline}")(target)
                if pipeline == "cr":
                    state11.complete_cr_task(target, 0, {"count": 1})
                getattr(state11, f"complete_{pipeline}_task")(target, 1, {"count": 7})
                getattr(state11, f"fail_{pipeline}_task")(target, 2, "synthetic interruption")
                replay = p11.Phase11StateManager()
                assert getattr(replay, f"is_{pipeline}_task_completed")(target, 1)
                assert not getattr(replay, f"is_{pipeline}_task_completed")(target, 2)
            assert set(p11.Phase11StateManager()._data) == {"ts_pipeline", "cr_pipeline", "tr_pipeline", "last_updated"}
            assert not (base / "phase-10/config/incremental_state.json").exists()
            assert not (base / "phase-11/config/phase11_state.json").exists()
        elif mode == "stale":
            from common.update_runtime import StaleStateError
            for manager, path, start in ((p10.StateManager, expected10, "start_meeting"),
                                         (p11.Phase11StateManager, expected11, "start_ts")):
                first, stale = manager(path), manager(path)
                getattr(first, start)("fixture-A")
                expected = path.read_bytes()
                try:
                    getattr(stale, start)("fixture-B")
                except StaleStateError:
                    pass
                else:
                    raise AssertionError("stale state was published")
                assert path.read_bytes() == expected
                fresh = manager(path)
                getattr(fresh, start)("fixture-B")
                assert path.read_bytes() != expected
        elif mode == "dependency":
            custom = root / "custom" / wg / "pipeline_config.json"
            put(custom, {"scope": {"wg": wg}})
            for path in (canonical, custom):
                cfg = config.load_phase11_config(path)
                state10 = p10.StateManager(p10.state_path_for_config(path, wg=wg))
                state10.complete_meeting(f"{wg}#101")
                state11 = p11.Phase11StateManager(expected11)
                state11.complete_ts_task("38.211", 1)
                tree = ast.parse((base / "phase-11/validation/pre_check.py").read_text())
                names = {"CheckResult", "check_v3_prerequisite_task", "check_v4_pipeline_dependency"}
                nodes = [node for node in tree.body if getattr(node, "name", "") in names]
                namespace = {"__name__": __name__, "dataclass": dataclass, "field": field, "Phase10StateManager": p10.StateManager, "Phase11StateManager": p11.Phase11StateManager, "Phase11Config": config.Phase11Config}
                exec(compile(ast.Module(body=nodes, type_ignores=[]), "isolated_pre_check", "exec"), namespace)
                assert namespace["check_v3_prerequisite_task"](state11, "ts", "38.211", 2).passed
                assert namespace["check_v4_pipeline_dependency"](state11, "cr", cfg).passed
                for malformed in (b"[", b"[]", b"null"):
                    cfg.phase10_state_path.write_bytes(malformed)
                    assert not namespace["check_v4_pipeline_dependency"](state11, "cr", cfg).passed
                cfg._phase10_state_file = root / "missing" / wg / "state.json"
                assert not namespace["check_v4_pipeline_dependency"](state11, "cr", cfg).passed
        elif mode == "atomic":
            for module, path in ((p10, expected10), (p11, expected11)):
                raw = put(path, {"original": "fixture"})
                path.chmod(0o640)
                for value, error in (({"invalid": object()}, TypeError), ({"valid": True}, OSError)):
                    context = patch.object(os, "replace", side_effect=OSError("synthetic replacement failure")) if error is OSError else patch.object(os, "fsync", wraps=os.fsync)
                    with context:
                        try:
                            module.write_json_atomic(path, value)
                        except error:
                            pass
                        else:
                            raise AssertionError("예상한 원자쓰기 실패가 없었습니다")
                    assert path.read_bytes() == raw
                    assert not list(path.parent.glob(f".{path.name}.*.tmp"))
                module.write_json_atomic(path, {"saved": True})
                assert json.loads(path.read_text()) == {"saved": True}
                assert path.stat().st_mode & 0o777 == 0o640
        elif mode == "cross_wg":
            for other in WGS:
                other_config = root / "scripts/tsg/RAN/formal" / other / "phase-10/config/pipeline_config.json"
                with patch.object(p10, "write_json_atomic", side_effect=blocked), \
                        patch.object(p11, "write_json_atomic", side_effect=blocked), \
                        patch.object(config._p10_mod, "write_json_atomic", side_effect=blocked):
                    if other == wg:
                        cfg = config.load_phase11_config(other_config)
                        expected = root / "logs/tsg/RAN/formal" / wg
                        assert cfg.state_file == expected / "phase-11/phase11_state.json"
                        assert cfg.phase10_state_path == expected / "phase-10/incremental_state.json"
                    else:
                        # WG별 기본 corpus·DB·컬렉션은 진입점에 고정되어 있다.
                        # 타WG의 이름만 바꾸면 서로 다른 범위가 연결되므로 로드부터 거절한다.
                        with patch.object(credentials, "secret", side_effect=blocked):
                            try:
                                config.load_phase11_config(other_config)
                            except ValueError as exc:
                                assert "scope.wg" in str(exc), str(exc)
                            else:
                                raise AssertionError(f"{wg} 진입점이 {other} 설정을 허용했습니다")
                assert not (root / "logs").exists(), "설정 조회 또는 거절이 상태를 만들었습니다"
        elif mode == "entrypoint":
            tree = ast.parse((base / "phase-10/pipelines/meeting_pipeline.py").read_text())
            main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
            custom = root / "custom" / wg / "pipeline_config.json"
            put(custom, {"scope": {"wg": wg}})
            default_raw = put(expected10, {"processed_meetings": [f"{wg}#101"], "meeting_details": {}, "last_updated": "fixture"})
            custom_state = custom.parent / "incremental_state.json"
            custom_raw = put(custom_state, {"processed_meetings": [f"{wg}#102"], "meeting_details": {}, "last_updated": "fixture"})
            calls = []

            class StateSelected(Exception):
                """실제 상태를 고른 직후 중단하여 서비스 진입을 차단한다."""

            def selected_state(path):
                calls.append((path, p10.load_state(path).get_processed_meetings()))
                raise StateSelected()

            namespace = {
                "argparse": argparse, "logging": logging, "Path": Path, "sys": sys,
                "PHASE10_DIR": base / "phase-10", "PROJECT_ROOT": root,
                "update_execution_lock": __import__("common.update_runtime", fromlist=["update_execution_lock"]).update_execution_lock,
                "UpdateInProgress": __import__("common.update_runtime", fromlist=["UpdateInProgress"]).UpdateInProgress,
                "validate_auto_arguments": __import__("common.update_runtime", fromlist=["validate_auto_arguments"]).validate_auto_arguments, "logger": logging.getLogger(f"fixture.{wg}"),
                "load_config": p10.load_config, "state_path_for_config": p10.state_path_for_config,
                "_init_log_base": lambda *args, **kwargs: None, "load_state": selected_state,
            }
            exec(compile(ast.Module(body=[main], type_ignores=[]), "isolated_meeting_main", "exec"), namespace)
            cases = (
                ([], expected10, [f"{wg}#101"]),
                (["--config", str(canonical.parent)], expected10, [f"{wg}#101"]),
                (["--config", "config"], expected10, [f"{wg}#101"]),
                (["--config", str(custom.parent)], custom_state, [f"{wg}#102"]),
            )
            for argv, expected_path, expected_meetings in cases:
                calls.clear()
                with patch.object(sys, "argv", ["meeting_pipeline", "--dry-run", *argv]):
                    try:
                        namespace["main"]()
                    except StateSelected:
                        pass
                    else:
                        raise AssertionError("상태 선택 경계까지 진입하지 않았습니다")
                assert calls == [(expected_path, expected_meetings)], (wg, argv, calls)
                assert expected10.read_bytes() == default_raw
                assert custom_state.read_bytes() == custom_raw
            assert not (base / "phase-10/config/incremental_state.json").exists()
        else:
            raise AssertionError(mode)
    print(f"{mode}: {len(WGS)} WG passed")


class Ran1StateShapeTests(unittest.TestCase):
    wg = 'RAN1'

    def setUp(self):
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)
        path = ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11/core/state_ext.py'
        spec = importlib.util.spec_from_file_location(f'_{self.wg.lower()}_state_shape_fixture', path)
        self.module = importlib.util.module_from_spec(spec)
        modules = patch.dict(sys.modules, {spec.name: self.module})
        modules.start()
        self.addCleanup(modules.stop)
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        spec.loader.exec_module(self.module)

    def test_rejects_malformed_task_history_without_writing_then_recovers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'state.json'
            for kind, target in (('ts', '38.211'), ('cr', 'ALL'), ('tr', '38.901')):
                for completed in ([True], [-1], ['1'], None, '1', [{}]):
                    with self.subTest(kind=kind, completed=completed):
                        value = {kind + '_pipeline': {target: {'tasks_completed': completed}}}
                        path.write_text(json.dumps(value))
                        before = path.read_bytes()
                        with self.assertRaisesRegex(ValueError, 'tasks_completed'):
                            self.module.load_phase11_state(path)
                        self.assertEqual(path.read_bytes(), before)
                        value[kind + '_pipeline'][target]['tasks_completed'] = [1]
                        path.write_text(json.dumps(value))
                        manager = self.module.load_phase11_state(path)
                        lookup = f'{self.wg}#101' if kind == 'cr' else target
                        self.assertTrue(getattr(manager, f'is_{kind}_task_completed')(lookup, 1))
            for value in ([], None, {'ts_pipeline': []}, {'cr_pipeline': {'ALL': []}}):
                path.write_text(json.dumps(value))
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    self.module.load_phase11_state(path)
                self.assertEqual(path.read_bytes(), before)

    def test_actual_atomic_write_faults_preserve_state_and_normal_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'state.json'
            for boundary in ('fsync', 'replace'):
                for fault in (OSError('atomic boundary'), KeyboardInterrupt()):
                    path.write_bytes(b'{"original": true}')
                    path.chmod(0o640)
                    with patch.object(self.module.os, boundary, side_effect=fault):
                        with self.assertRaises(type(fault)):
                            self.module.write_json_atomic(path, {'replacement': True})
                    self.assertEqual(path.read_bytes(), b'{"original": true}')
                    self.assertEqual(path.stat().st_mode & 0o777, 0o640)
                    self.assertFalse(list(path.parent.glob('.*.tmp')))
                    self.module.write_json_atomic(path, {'replacement': True})
                    self.assertEqual(json.loads(path.read_text()), {'replacement': True})
                    self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_actual_three_pipeline_lifecycle_clears_failure_after_successful_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'state.json'
            manager = self.module.load_phase11_state(path)
            self.assertFalse(path.exists())
            self.assertFalse(manager.has_any_ts_completed())
            for kind, target in (('ts', '38.211'), ('cr', f'{self.wg}#101'), ('tr', '38.901')):
                getattr(manager, f'reopen_{kind}')(target)
                getattr(manager, f'start_{kind}')(target)
                if kind == 'cr':
                    manager.complete_cr_task(target, 0, {'count': 1})
                getattr(manager, f'complete_{kind}_task')(target, 1, {'count': 1})
                self.assertTrue(getattr(manager, f'is_{kind}_task_completed')(target, 1))
                getattr(manager, f'fail_{kind}_task')(target, 1, 'old failure')
                self.assertFalse(getattr(manager, f'is_{kind}_task_completed')(target, 1))
                getattr(manager, f'complete_{kind}_task')(target, 1, {'count': 1})
                getattr(manager, f'complete_{kind}')(target)
                entry = getattr(manager, f'get_{kind}_entry')(target)
                self.assertEqual(entry['status'], 'completed')
                self.assertNotIn('failed_task', entry)
                self.assertNotIn('failure_reason', entry)
                if kind == 'cr':
                    self.assertEqual(manager.get_all_cr_completed_meetings(), [target])
                else:
                    getattr(manager, f'update_{kind}_version')(target, 'j00')
                    self.assertEqual(getattr(manager, f'get_{kind}_version')(target), 'j00')
                    self.assertEqual(getattr(manager, f'get_all_{kind}_versions')(), {target: 'j00'})
                getattr(manager, f'reopen_{kind}')(target)
                self.assertEqual(entry['status'], 'in_progress')
                self.assertIsNone(entry['completed_at'])
            self.assertTrue(manager.has_any_ts_completed())
            self.assertEqual(self.module.load_phase11_state(path)._data, manager._data)


class Ran2StateShapeTests(Ran1StateShapeTests):
    wg = 'RAN2'


class Ran3StateShapeTests(Ran1StateShapeTests):
    wg = 'RAN3'

    def test_state_write_errors_interrupts_reload_committed_data_and_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'state.json'
            replace = self.module.os.replace
            for kind, target in (('ts', '38.211'), ('cr', f'{self.wg}#101'), ('tr', '38.901')):
                for boundary in ('fsync', 'replace', 'after_replace'):
                    for error in (OSError, KeyboardInterrupt):
                        with self.subTest(kind=kind, boundary=boundary, error=error.__name__):
                            path.unlink(missing_ok=True)
                            manager = self.module.load_phase11_state(path)
                            getattr(manager, f'start_{kind}')(target)
                            getattr(manager, f'complete_{kind}_task')(target, 1, {'count': 1})
                            previous = path.read_bytes()

                            def action():
                                getattr(manager, f'complete_{kind}_task')(target, 2, {'count': 2})

                            def interrupted(source, destination):
                                replace(source, destination)
                                raise error('synthetic interruption after publication')

                            operation = 'replace' if boundary == 'after_replace' else boundary
                            effect = interrupted if boundary == 'after_replace' else error('synthetic write failure')
                            with patch.object(self.module.os, operation, side_effect=effect), self.assertRaises(error):
                                action()
                            fresh = self.module.load_phase11_state(path)
                            self.assertEqual(manager._data, fresh._data)
                            if boundary != 'after_replace':
                                self.assertEqual(path.read_bytes(), previous)
                            self.assertFalse(list(root.glob('.state.json.*.tmp')))
                            action()
                            self.assertEqual(manager._data, self.module.load_phase11_state(path)._data)
                            action()
                            self.assertEqual(manager._data, self.module.load_phase11_state(path)._data)


class Ran2StateShapeTests(Ran3StateShapeTests):
    wg = 'RAN2'


class Ran4StateShapeTests(Ran3StateShapeTests):
    wg = 'RAN4'


class Ran5StateShapeTests(Ran3StateShapeTests):
    wg = 'RAN5'


class RuntimeStatePathTests(unittest.TestCase):
    def run_probe(self, mode: str, expected_code: int = 0):
        with tempfile.TemporaryDirectory(prefix="spectra-state-contract-") as temporary:
            root = Path(temporary)
            (root / ".git").mkdir()
            sources = ["scripts/tsg/RAN/formal/common/phase-11/phase11_state.py", "scripts/common/common/axis.py", "scripts/common/common/update_runtime.py", "scripts/common/common/atomic_io.py", "scripts/common/common/tls_policy.py", "scripts/common/common/__init__.py", "scripts/tsg/RAN/formal/common/phase-10/test_meeting_id_grammar.py"]
            for wg in WGS:
                base = f"scripts/tsg/RAN/formal/{wg}"
                sources += [f"{base}/phase-10/core/config_loader.py", f"{base}/phase-10/config/pipeline_config.json", f"{base}/phase-10/pipelines/meeting_pipeline.py", f"{base}/phase-11/core/state_ext.py", f"{base}/phase-11/core/config_ext.py", f"{base}/phase-11/validation/pre_check.py"]
            for relative in sources:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / relative, target)
            result = subprocess.run([sys.executable, "-B", __file__, "--probe", str(root), mode], capture_output=True, text=True, timeout=30, env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
            self.assertEqual(result.returncode, expected_code, result.stdout + result.stderr)
            if mode in {"grammar", "grammar_invalid"}:
                self.assertEqual(result.stdout.count("처리 이력 2건 좁힘"), 5, result.stdout)
                expected_count = "113/114 통과" if mode == "grammar_invalid" else "114/114 통과"
                self.assertIn(expected_count, result.stdout)

    def test_default_config_explicit_or_omitted_uses_same_state(self):
        self.run_probe("defaults")

    def test_custom_config_cross_phase_and_explicit_state_overrides(self):
        self.run_probe("custom")

    def test_readonly_existing_and_missing_state_has_no_writes(self):
        self.run_probe("readonly")

    def test_completed_failed_tasks_resume_in_all_pipelines(self):
        self.run_probe("resume")

    def test_stale_managers_cannot_overwrite_newer_history(self):
        self.run_probe("stale")

    def test_cr_dependency_reads_matching_phase10_state(self):
        self.run_probe("dependency")

    def test_atomic_write_failure_preserves_previous_state_and_mode(self):
        self.run_probe("atomic")

    def test_same_wg_history_and_foreign_wg_rejection_before_credentials_or_state_writes(self):
        self.run_probe("cross_wg")

    def test_existing_meeting_grammar_reads_synthetic_runtime_history(self):
        self.run_probe("grammar")

    def test_meeting_grammar_rejects_foreign_wg_in_synthetic_runtime_history(self):
        self.run_probe("grammar_invalid", expected_code=1)

    def test_cli_entrypoint_selects_same_default_history_and_custom_history(self):
        self.run_probe("entrypoint")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--probe":
        _probe(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
