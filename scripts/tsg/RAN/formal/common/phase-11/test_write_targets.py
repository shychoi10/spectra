#!/usr/bin/env python3
"""자동 갱신의 설정·하위 적재 대상 일치와 연결 전 차단을 합성 검증한다.

Spec: Phase-11 사전 검증 및 DB 반영 대상 계약.
Ontology: WG별 Neo4j·Qdrant 파티션을 유지한다.
Cycle: 실제 WG 기본 설정 → 설정 변형 → 실제 사전 검증의 차단 여부.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_write_targets.py
네트워크·DB·모델·원문 다운로드: 없음. 자격증명은 합성 값만 사용한다.
"""
from __future__ import annotations

import ast
import contextlib
from datetime import datetime, timezone
import io
from dataclasses import dataclass, field, replace
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import install_full_update_scope

sys.path.insert(0, str(ROOT / "scripts/common"))
from common import operation_targets
sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_cr_kg import run_cr_kg as shared_cr_kg
from phase11_cr_vdb import run_cr_vdb as shared_cr_vdb
from phase11_ts_entity import (record_completion as shared_entity_record,
                               run_ts_entity as shared_ts_entity)


class WriteTargetTests(unittest.TestCase):
    def setUp(self):
        install_full_update_scope(self)
        env = patch.dict(os.environ, {"NEO4J_USER": "neo4j", "NEO4J_PASSWORD": "synthetic-secret"})
        env.start()
        self.addCleanup(env.stop)
        for name in ("socket.socket.connect", "socket.create_connection"):
            guard = patch(name, side_effect=AssertionError("synthetic test: transport denied"))
            guard.start()
            self.addCleanup(guard.stop)

    def task_module(self, wg, task="cr_kg"):
        """실제 WG 진입점과 공통 엔진을 로드하고 core import를 WG마다 분리한다."""
        directory = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11"
        with patch.dict(sys.modules), patch.object(sys, "path", [str(directory), *sys.path]):
            for name in tuple(sys.modules):
                if name == "core" or name.startswith("core."):
                    del sys.modules[name]
            spec = importlib.util.spec_from_file_location(f"_{task}_{wg}", directory / f"tasks/{task}.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

    def test_all_wg_cr_kg_runs_build_gates_before_loader(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            with self.subTest(wg=wg):
                module, config, state = self.task_module(wg), self.config(wg), Mock()
                original = module._get_phase4_scripts(config)
                paths = [entry[0] for entry in original] if number == 5 else original
                expected = [*paths[:-1], ROOT / "scripts/common/bootstrap/validate_formal_structure.py",
                            ROOT / "scripts/common/bootstrap/validate_formal_shacl.py", paths[-1]]
                def child(command, **kwargs):
                    state.invalidate_cr_build_tasks.assert_called_once_with()
                    state.complete_cr_task.assert_not_called()
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                with patch.object(module.subprocess, "run", side_effect=child) as run, \
                        contextlib.redirect_stdout(io.StringIO()):
                    result = module.run_cr_kg(config, state, [f"{wg}#999"])
                self.assertEqual(result["status"], "SUCCESS")
                self.assertEqual([Path(call.args[0][1]) for call in run.call_args_list], expected)
                self.assertEqual(len(result["steps_completed"]), len(expected))
                for index, call in enumerate(run.call_args_list):
                    command = call.args[0]
                    self.assertEqual(command[0], sys.executable)
                    self.assertEqual(command[2:], ["--wg", wg, "--phase", "4"]
                                     if index in (len(expected) - 3, len(expected) - 2) else [])
                    self.assertEqual(call.kwargs["timeout"], 600 if number < 4 else 3600)
                    self.assertEqual(call.kwargs["cwd"], str(ROOT))
                    self.assertEqual(call.kwargs["env"]["SPECTRA_UPDATE_WG"], wg)
                state.complete_cr_task.assert_called_once_with("ALL", 1,
                    {"steps": result["steps_completed"]})

    def test_all_wg_cr_kg_rejects_parser_or_gate_failure_before_loading(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            module, config = self.task_module(wg), self.config(wg)
            original = module._get_phase4_scripts(config)
            paths = [entry[0] for entry in original] if number == 5 else original
            failures = [*paths[:-1], ROOT / "scripts/common/bootstrap/validate_formal_structure.py",
                        ROOT / "scripts/common/bootstrap/validate_formal_shacl.py"]
            for failing in failures:
                with self.subTest(wg=wg, failing=failing.name):
                    state = Mock()
                    def child(command, **kwargs):
                        return SimpleNamespace(returncode=int(Path(command[1]) == failing),
                                               stdout="", stderr="synthetic validation failure")
                    with patch.object(module.subprocess, "run", side_effect=child) as run, \
                            contextlib.redirect_stdout(io.StringIO()):
                        result = module.run_cr_kg(config, state, [f"{wg}#999"])
                    self.assertEqual(result["status"], "FAILED")
                    called = [Path(call.args[0][1]) for call in run.call_args_list]
                    self.assertEqual(called[-1], failing)
                    self.assertNotIn(paths[-1], called)
                    state.complete_cr_task.assert_not_called()

    def test_all_wg_cr_kg_missing_gate_and_dry_run_preserve_completion(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            module, config = self.task_module(wg), self.config(wg)
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temporary:
                state = Mock()
                with patch.object(module, "PROJECT_ROOT", Path(temporary)), \
                        patch.object(module.subprocess, "run",
                                     return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as run, \
                        contextlib.redirect_stdout(io.StringIO()):
                    result = module.run_cr_kg(config, state, [f"{wg}#999"], dry_run=True)
                    self.assertEqual(result["status"], "SUCCESS")
                    run.assert_not_called()
                    state.invalidate_cr_build_tasks.assert_not_called()
                    result = module.run_cr_kg(config, state, [f"{wg}#999"])
                self.assertEqual(result["status"], "FAILED")
                self.assertIn("validate_formal_structure.py", result["error"])
                original = module._get_phase4_scripts(config)
                loader = original[-1][0] if number == 5 else original[-1]
                self.assertNotIn(loader, [Path(call.args[0][1]) for call in run.call_args_list])
                state.complete_cr_task.assert_not_called()

    def successful_cr_state(self, module, directory, wg):
        """실제 WG 상태 관리자로 수집·KG·VDB 성공 이력을 임시 파일에 만든다."""
        path = directory / "phase11_state.json"
        state = module.Phase11StateManager(path)
        meetings = [f"{wg}#998", f"{wg}#999"]
        for meeting in meetings:
            state.start_cr(meeting)
            for task in (0, 1, 2):
                state.complete_cr_task(meeting, task, {"synthetic": task})
            state.complete_cr(meeting)
        state.reopen_cr(meetings[-1])
        for task in (1, 2):
            state.complete_cr_task("ALL", task, {"synthetic": task})
        state.complete_cr("ALL")
        failed_collection = f"{wg}#997"
        state.start_cr(failed_collection)
        state.fail_cr_task(failed_collection, 0, "synthetic collection failure")
        return state, path, meetings, failed_collection

    def cr_prerequisite(self, wg):
        """서비스 연결 없이 실제 WG의 CR-2 선행조건 함수를 불러온다."""
        path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/validation/pre_check.py"
        node = next(node for node in ast.parse(path.read_text()).body
                    if isinstance(node, ast.FunctionDef)
                    and node.name == "check_v3_prerequisite_task")
        env = self.precheck(wg)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)
        return env["check_v3_prerequisite_task"]

    def test_all_wg_cr_kg_failed_rebuild_invalidates_persisted_prerequisites(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            for failure in ("returncode", "exception", "timeout"):
                with self.subTest(wg=wg, failure=failure), tempfile.TemporaryDirectory() as temporary:
                    module, config = self.task_module(wg), self.config(wg)
                    state, path, meetings, failed_collection = self.successful_cr_state(
                        module, Path(temporary), wg)
                    before = json.loads(path.read_text())
                    prerequisite = self.cr_prerequisite(wg)
                    targets = [*meetings, f"{wg}#996"]
                    for target in targets:
                        self.assertTrue(prerequisite(state, "cr", target, 2).passed)

                    def assert_invalidated():
                        current = module.Phase11StateManager(path)
                        for target in targets:
                            self.assertFalse(prerequisite(current, "cr", target, 2).passed)
                            self.assertFalse(current.is_cr_task_completed(target, 2))
                        for target in (*meetings, "ALL"):
                            entry = current.get_cr_entry(target)
                            self.assertNotIn(1, entry["tasks_completed"])
                            self.assertNotIn(2, entry["tasks_completed"])
                            self.assertNotIn("task_1", entry["task_results"])
                            self.assertNotIn("task_2", entry["task_results"])
                            self.assertIsNone(entry["completed_at"])
                        for meeting in meetings:
                            entry = current.get_cr_entry(meeting)
                            self.assertEqual(entry["tasks_completed"], [0])
                            self.assertEqual(entry["task_results"]["task_0"],
                                             before["cr_pipeline"][meeting]["task_results"]["task_0"])
                        self.assertEqual(current.get_cr_entry(failed_collection),
                                         before["cr_pipeline"][failed_collection])
                        return current

                    def child(command, **kwargs):
                        assert_invalidated()
                        if failure == "exception":
                            raise OSError("synthetic subprocess failure")
                        if failure == "timeout":
                            raise module.subprocess.TimeoutExpired(command, kwargs["timeout"])
                        return SimpleNamespace(returncode=1, stdout="", stderr="synthetic parser failure")

                    with patch.object(module.subprocess, "run", side_effect=child), \
                            contextlib.redirect_stdout(io.StringIO()):
                        if failure == "returncode":
                            result = module.run_cr_kg(config, state, [meetings[0]])
                            self.assertEqual(result["status"], "FAILED")
                        else:
                            expected = OSError if failure == "exception" else module.subprocess.TimeoutExpired
                            with self.assertRaises(expected):
                                module.run_cr_kg(config, state, [meetings[0]])
                    state = assert_invalidated()
                    with patch.object(module.subprocess, "run",
                                      return_value=SimpleNamespace(returncode=0, stdout="", stderr="")), \
                            contextlib.redirect_stdout(io.StringIO()):
                        result = module.run_cr_kg(config, state, [meetings[0]])
                    self.assertEqual(result["status"], "SUCCESS")
                    current = module.Phase11StateManager(path)
                    for target in targets:
                        self.assertTrue(prerequisite(current, "cr", target, 2).passed)
                        self.assertFalse(current.is_cr_task_completed(target, 2))

    def test_all_wg_cr_kg_preflight_rejection_preserves_persisted_history(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            for refusal in ("dry_run", "input_root", "steps", "missing_script", "environment"):
                with self.subTest(wg=wg, refusal=refusal), tempfile.TemporaryDirectory() as temporary:
                    module, config = self.task_module(wg), self.config(wg)
                    state, path, meetings, _ = self.successful_cr_state(module, Path(temporary), wg)
                    before = path.read_bytes()
                    with contextlib.ExitStack() as stack:
                        run = stack.enter_context(patch.object(module.subprocess, "run"))
                        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                        if refusal == "input_root":
                            config.cr_docx_input_dir = Path(temporary) / "different-input"
                        elif refusal == "steps":
                            stack.enter_context(patch.object(module, "_get_phase4_scripts", return_value=[]))
                        elif refusal == "missing_script":
                            original = module._get_phase4_scripts(config)
                            missing = Path(temporary) / "missing_parser.py"
                            steps = ([(missing, "missing"), original[-1]] if number == 5
                                     else [missing, original[-1]])
                            stack.enter_context(patch.object(module, "_get_phase4_scripts", return_value=steps))
                        elif refusal == "environment":
                            stack.enter_context(patch.object(module, "child_environment",
                                                             side_effect=ValueError("synthetic environment")))
                        if refusal == "environment":
                            with self.assertRaises(ValueError):
                                module.run_cr_kg(config, state, [meetings[0]])
                        else:
                            result = module.run_cr_kg(
                                config, state, [meetings[0]], dry_run=refusal == "dry_run")
                            self.assertEqual(result["status"], "SUCCESS" if refusal == "dry_run" else "FAILED")
                        run.assert_not_called()
                    self.assertEqual(path.read_bytes(), before)

    def config(self, wg):
        path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/core/config_ext.py"
        spec = importlib.util.spec_from_file_location(f"_target_config_{wg}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module.load_phase11_config()

    def tr_inputs(self, root, wg, version):
        """원문 없이 WG별 TR 적재 입력과 실제 구조 검사기의 실행 경계를 준비한다."""
        spec = importlib.util.spec_from_file_location("_update_tr_structure_gate",
            ROOT / "scripts/common/bootstrap/validate_formal_structure.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        parsed = root / "ontology/output/tsg/RAN/formal/parsed_tr" / wg
        parsed.mkdir(parents=True)
        (parsed / "tr_impacts.json").write_text("[]", encoding="utf-8")
        source = root / "input"
        (source / "38.900").mkdir(parents=True)
        csv_path = root / "ontology/input/tsg/RAN/formal/TR" / wg / "tr_impact_mapping.csv"
        csv_path.parent.mkdir(parents=True)
        csv_path.write_text("trNumber,impactType,impactsSpec,impactsSection,impactDescription\n", encoding="utf-8")
        row = {"trNumber": "38.900", "trVersion": version, "trTitle": "Synthetic TR",
               "trStatus": "Completed", "targetRelease": "Rel-19"}

        def publish_graph():
            name, key = (("tr_metadata.json", "technicalReports") if wg == "RAN1" else
                         ("tr_documents.json", "documents"))
            documents = json.loads((parsed / name).read_text())
            documents = documents[key] if isinstance(documents, dict) else documents
            rows = [{**entry, "@id": "tr:" + entry["trNumber"], "@type": "TechnicalReport"}
                    for entry in documents]
            directory = gate.instance_dir(root, wg, 5)
            directory.mkdir(parents=True, exist_ok=True)
            outputs = (("technical_reports.jsonld", rows), ("tr_impacts.jsonld", [])) if wg == "RAN1" else (
                ("tr_ontology.jsonld", rows),)
            for filename, values in outputs:
                document = gate.canonical_document({"@graph": values})
                (directory / filename).write_text(json.dumps(document), encoding="utf-8")

        return gate, parsed, source, row, publish_graph

    def test_all_wg_tr_kg_validates_actual_structure_before_loading_and_completion(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            for version in ("19.0.0", 19, None, ""):
                with self.subTest(wg=wg, version=version), tempfile.TemporaryDirectory() as temporary:
                    gate, parsed, source, row, publish = self.tr_inputs(Path(temporary), wg, version)
                    module, config, state = self.task_module(wg, "tr_kg"), self.config(wg), Mock()
                    config.tr_docx_input_dir = source
                    parse = ((lambda directory, numbers: dict(row)) if number == 1 else
                             (lambda directory: dict(row)) if number in (2, 3) else
                             (lambda directory, name, numbers: dict(row)))
                    called, defects = [], []

                    def child(command, **kwargs):
                        script = Path(command[1])
                        called.append(script.name)
                        state.complete_tr_task.assert_not_called()
                        self.assertEqual(kwargs["env"]["SPECTRA_UPDATE_WG"], wg)
                        self.assertEqual(kwargs["cwd"], str(ROOT))
                        self.assertEqual(kwargs["timeout"], 1800)
                        if script.name == "02_generate_tr_jsonld.py":
                            publish()
                        elif script.name == "validate_formal_structure.py":
                            self.assertEqual(command[2:], ["--wg", wg, "--phase", "5"])
                            # Run the real loader-input validation on the bytes
                            # published above; only process launch is replaced.
                            try:
                                self.assertEqual(gate.validate_tr(Path(temporary), wg),
                                                 {"technical_reports": 1, "tr_impacts": 0})
                            except (OSError, ValueError, KeyError, TypeError) as error:
                                defects.append(str(error))
                                return SimpleNamespace(returncode=1, stdout="", stderr=str(error))
                        elif script.name == "validate_formal_shacl.py":
                            self.assertEqual(command[2:], ["--wg", wg, "--phase", "5"])
                        return SimpleNamespace(returncode=0, stdout="", stderr="")

                    with patch.object(config, "parsed_dir", return_value=parsed), \
                            patch.object(module, "_import_phase5_parser", return_value=SimpleNamespace(parse_single_tr=parse)), \
                            patch.object(module.subprocess, "run", side_effect=child), \
                            contextlib.redirect_stdout(io.StringIO()):
                        result = module.run_tr_kg(config, state, ["38.900"])
                    generated = [] if number == 5 else ["02_generate_tr_jsonld.py"]
                    if isinstance(version, str) and version:
                        self.assertEqual(result["status"], "SUCCESS")
                        self.assertEqual(called, [*generated, "validate_formal_structure.py",
                                                 "validate_formal_shacl.py", "01_load_tr_ontology.py"])
                        state.complete_tr_task.assert_called_once_with("38.900", 1, {"processed": True})
                        self.assertEqual(defects, [])
                    else:
                        self.assertEqual(result["status"], "FAILED")
                        self.assertEqual(called, [*generated, "validate_formal_structure.py"])
                        self.assertTrue(any("trVersion" in error for error in defects), defects)
                        state.complete_tr_task.assert_not_called()

    def test_all_wg_tr_kg_gate_exit_prevents_loader_and_completion(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            for failing in ("validate_formal_structure.py", "validate_formal_shacl.py"):
                with self.subTest(wg=wg, failing=failing), tempfile.TemporaryDirectory() as temporary:
                    _, parsed, source, row, _ = self.tr_inputs(Path(temporary), wg, "19.0.0")
                    module, config, state = self.task_module(wg, "tr_kg"), self.config(wg), Mock()
                    config.tr_docx_input_dir = source
                    called = []

                    def child(command, **kwargs):
                        called.append(Path(command[1]).name)
                        return SimpleNamespace(returncode=int(called[-1] == failing), stdout="", stderr="synthetic gate failure")

                    with patch.object(config, "parsed_dir", return_value=parsed), \
                            patch.object(module, "_import_phase5_parser", return_value=SimpleNamespace(parse_single_tr=lambda *args: row)), \
                            patch.object(module.subprocess, "run", side_effect=child), \
                            contextlib.redirect_stdout(io.StringIO()):
                        result = module.run_tr_kg(config, state, ["38.900"])
                    self.assertEqual(result["status"], "FAILED")
                    self.assertEqual(called[-1], failing)
                    self.assertNotIn("01_load_tr_ontology.py", called)
                    state.complete_tr_task.assert_not_called()

    def precheck(self, wg):
        path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/validation/pre_check.py"
        names = {"CheckResult", "PreCheckReport", "run_pre_checks"}
        nodes = [node for node in ast.parse(path.read_text()).body
                 if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names]
        env = {"dataclass": dataclass, "field": field,
               "Phase11Config": object, "Phase11StateManager": object,
               "phase11_target_errors": operation_targets.phase11_target_errors}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
        for name in ("check_v1_connectivity", "check_v2_params", "check_v3_prerequisite_task",
                     "check_v4_pipeline_dependency", "check_v5_embedding_space",
                     "check_v6_tr_impact_csv", "check_v7_ftp_portal"):
            env[name] = Mock(return_value=env["CheckResult"](name, True, "synthetic"))
        return env

    def test_all_default_wg_configs_reach_connectivity(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            for pipeline in ("ts", "cr", "tr"):
                for task in (None, 1, 2, 3):
                    with self.subTest(wg=wg, pipeline=pipeline, task=task):
                        env = self.precheck(wg)
                        report = env["run_pre_checks"](config, object(), pipeline, task_num=task)
                        self.assertTrue(report.all_passed)
                        env["check_v1_connectivity"].assert_called_once()

    def test_invalid_targets_are_rejected_before_any_connection_or_other_check(self):
        values = {"neo4j_uri": "https://invalid.invalid", "neo4j_user": "",
                  "neo4j_password": "", "neo4j_database": "other-db",
                  "qdrant_host": "http://invalid.invalid", "qdrant_port": 0}
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for pipeline in ("ts", "cr", "tr"):
                for name, value in [*values.items(),
                                    ("neo4j_uri", "bolt://custom.invalid:0"),
                                    ("neo4j_uri", "neo4j+s://custom.invalid:65536"),
                                    (f"{pipeline}_collection", "other_collection")]:
                    with self.subTest(wg=wg, pipeline=pipeline, field=name):
                        config = self.config(wg)
                        obj = config.base if name in values else config
                        setattr(obj, name, value)
                        env = self.precheck(wg)
                        report = env["run_pre_checks"](config, object(), pipeline)
                        self.assertFalse(report.all_passed)
                        self.assertEqual([c.check_id for c in report.checks], ["V-0"])
                        for key, check in env.items():
                            if key.startswith("check_v"):
                                check.assert_not_called()
                        self.assertNotIn("synthetic-secret", report.checks[0].message)

    def test_registered_custom_targets_reach_connectivity_and_child_environment(self):
        from common.embedding_registry import COLLECTION_ENCODER
        with patch.dict(COLLECTION_ENCODER, {"fixture_custom": COLLECTION_ENCODER["ran1_ts_sections"]}):
            for wg in (f"RAN{i}" for i in range(1, 6)):
                config = self.config(wg)
                config.base.neo4j_uri = "bolt://custom.invalid:17687"
                config.base.neo4j_user = "configured-user"
                config.base.neo4j_password = "configured-synthetic-secret"
                config.base.qdrant_host = "custom.invalid"
                config.base.qdrant_port = 16333
                for family in ("ts", "cr", "tr"):
                    setattr(config, f"{family}_collection", "fixture_custom")
                    env = self.precheck(wg)
                    self.assertTrue(env["run_pre_checks"](config, object(), family).all_passed)
                    env["check_v1_connectivity"].assert_called_once()
                inherited = dict(os.environ)
                child = operation_targets.child_environment(config)
                self.assertEqual(dict(os.environ), inherited)
                self.assertEqual(child["SPECTRA_UPDATE_WG"], wg)
                self.assertEqual(child["NEO4J_URI"], config.neo4j_uri)
                self.assertEqual(child["NEO4J_USER"], config.neo4j_user)
                self.assertEqual(child["NEO4J_PASSWORD"], config.neo4j_password)
                self.assertEqual(child["QDRANT_URL"], "http://custom.invalid:16333")
                with patch.dict(os.environ, child, clear=True):
                    self.assertEqual(operation_targets.child_neo4j_uri(wg, "default"), config.neo4j_uri)
                    self.assertEqual(operation_targets.child_neo4j_uri("OTHER", "default"), "default")
                    self.assertEqual(operation_targets.child_qdrant_settings(wg, "default"),
                                     ("custom.invalid", 16333, "fixture_custom"))
                    self.assertEqual(operation_targets.child_qdrant_settings("OTHER", "default"),
                                     ("localhost", 6333, "default"))

    def test_other_wg_default_collection_is_refused(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            config.ts_collection = "ran2_ts_sections" if wg == "RAN1" else "ran1_ts_sections"
            self.assertTrue(operation_targets.phase11_target_errors(config, "ts", None))
            config.ts_collection = config.cr_collection
            self.assertTrue(operation_targets.phase11_target_errors(config, "ts", None))
            config.ts_collection = f"{wg.lower()}_ts_sections"
            config.base.neo4j_uri = operation_targets.axis.bolt_uri("RAN2" if wg == "RAN1" else "RAN1")
            self.assertTrue(operation_targets.phase11_target_errors(config, "ts", None))

    def test_all_reserved_collections_are_protected_and_new_prefixed_names_remain_usable(self):
        from common.embedding_registry import BUILTIN_COLLECTIONS, COLLECTION_ENCODER
        self.assertTrue({"ran2_ts_asn1_chunks", "ran3_ts_sections_p12", "ran1_email_chunks"}
                        <= BUILTIN_COLLECTIONS)
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            for family in ("ts", "cr", "tr"):
                attr = f"{family}_collection"
                expected = getattr(config, attr)
                for reserved in BUILTIN_COLLECTIONS:
                    with self.subTest(wg=wg, family=family, collection=reserved):
                        setattr(config, attr, reserved)
                        errors = operation_targets.phase11_target_errors(config, family, None)
                        self.assertEqual(bool(errors), reserved != expected)
                new_name = f"{wg.lower()}_custom_{family}_fixture"
                with patch.dict(COLLECTION_ENCODER, {new_name: COLLECTION_ENCODER[expected]}):
                    self.assertNotIn(new_name, BUILTIN_COLLECTIONS)
                    setattr(config, attr, new_name)
                    self.assertEqual(operation_targets.phase11_target_errors(config, family, None), [])
                setattr(config, attr, expected)

    def test_local_other_wg_uri_aliases_are_rejected_before_connectivity(self):
        schemes = ("bolt", "bolt+s", "bolt+ssc", "neo4j", "neo4j+s", "neo4j+ssc")
        hosts = ("localhost", "LOCALHOST.", "127.0.0.1", "127.0.0.2", "[::1]", "[::ffff:127.0.0.1]")
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            for other in operation_targets.axis.wgs_of("RAN"):
                if other == wg:
                    continue
                port = operation_targets.axis.bolt_port(other)
                for scheme in schemes:
                    for host in hosts:
                        with self.subTest(wg=wg, uri=f"{scheme}://{host}:{port}"):
                            config.base.neo4j_uri = f"{scheme}://{host}:{port}"
                            env = self.precheck(wg)
                            self.assertFalse(env["run_pre_checks"](config, object(), "ts").all_passed)
                            for key, check in env.items():
                                if key.startswith("check_v"):
                                    check.assert_not_called()
                # Neo4j's omitted-port default also names RAN1's reserved local instance.
                if port == 7687:
                    config.base.neo4j_uri = "neo4j://[::1]"
                    self.assertTrue(operation_targets.phase11_target_errors(config, "ts", None))
                config.base.neo4j_uri = f"neo4j://custom.invalid:{port}"
                self.assertEqual(operation_targets.phase11_target_errors(config, "ts", None), [])
            for host in hosts:
                config.base.neo4j_uri = f"neo4j://{host}:{operation_targets.axis.bolt_port(wg)}"
                self.assertEqual(operation_targets.phase11_target_errors(config, "ts", None), [])

    def test_cr_and_tr_subprocesses_receive_actual_configured_targets(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            config.base.neo4j_uri = "bolt://custom.invalid:17687"
            config.base.neo4j_user = "configured-user"
            config.base.neo4j_password = "configured-synthetic-secret"
            config.base.qdrant_host = "custom.invalid"
            config.base.qdrant_port = 16333
            config.cr_collection = "fixture_custom"
            for task in ("cr_kg", "cr_vdb", "tr_kg"):
                with self.subTest(wg=wg, task=task):
                    path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/tasks/{task}.py"
                    names = {"_get_phase4_scripts", "_get_phase8_scripts", "run_cr_kg", "run_cr_vdb", "run_neo4j_load"}
                    tree = ast.parse(path.read_text())
                    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
                    runner = Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
                    env = dict(Phase11Config=object, Phase11StateManager=object,
                               _run_cr_kg=shared_cr_kg,
                               _run_cr_vdb=shared_cr_vdb,
                               datetime=datetime, timezone=timezone, sys=sys, PROJECT_ROOT=ROOT,
                               child_environment=operation_targets.child_environment,
                               _cr_input_root_mismatch=lambda _: None,
                               subprocess=SimpleNamespace(run=runner),
                               cr_inputs=SimpleNamespace(derived_dir=lambda _: Path("fixture/cr-inputs")))
                    step_names = next((n.value for n in tree.body if isinstance(n, ast.Assign)
                                       and any(getattr(t, "id", "") == "STEP_NAMES" for t in n.targets)), None)
                    if step_names:
                        env["STEP_NAMES"] = ast.literal_eval(step_names)
                    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
                    with contextlib.redirect_stdout(io.StringIO()):
                        if task == "tr_kg":
                            self.assertTrue(env["run_neo4j_load"](config))
                        else:
                            state = Mock()
                            state.get_all_cr_completed_meetings.return_value = []
                            result = env[f"run_{task}"](config, state, targets=["fixture-meeting"])
                            self.assertEqual(result["status"], "SUCCESS")
                            if task == "cr_vdb":
                                self.assertEqual(result["processing_scope"], "all_retained_cr_inputs")
                                self.assertEqual(result["input_root"], "fixture/cr-inputs")
                                self.assertEqual(result["requested_meetings"], ["fixture-meeting"])
                                self.assertEqual(result["meeting_ids"], ["fixture-meeting"])
                    self.assertTrue(runner.call_args_list)
                    for call in runner.call_args_list:
                        child = call.kwargs["env"]
                        self.assertEqual(child["NEO4J_URI"], config.neo4j_uri)
                        self.assertEqual(child["NEO4J_USER"], config.neo4j_user)
                        self.assertEqual(child["NEO4J_PASSWORD"], config.neo4j_password)
                        self.assertEqual(child["QDRANT_HOST"], config.qdrant_host)
                        self.assertEqual(child["QDRANT_PORT"], "16333")
                        self.assertEqual(child["SPECTRA_CR_COLLECTION"], config.cr_collection)
                        self.assertNotIn(config.neo4j_password, str(call.args[0]))

    def test_actual_cr_loader_defaults_and_neo4j_constants_consume_scoped_environment(self):
        from common.embedding_registry import COLLECTION_ENCODER, encoder_for
        with patch.dict(COLLECTION_ENCODER, {"fixture_custom": COLLECTION_ENCODER["ran1_cr_chunks"]}):
            for wg in (f"RAN{i}" for i in range(1, 6)):
                config = self.config(wg)
                config.base.neo4j_uri = "bolt://custom.invalid:17687"
                config.base.qdrant_host = "custom.invalid"
                config.base.qdrant_port = 16333
                config.cr_collection = "fixture_custom"
                with self.subTest(wg=wg), patch.dict(os.environ, operation_targets.child_environment(config), clear=True):
                    for phase, family in ((4, "cr"), (5, "tr")):
                        path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-{phase}/neo4j/01_load_{family}_ontology.py"
                        assign = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.Assign)
                                      and any(getattr(t, "id", "") == "NEO4J_URI" for t in n.targets))
                        env = dict(axis=operation_targets.axis, child_neo4j_uri=operation_targets.child_neo4j_uri)
                        exec(compile(ast.Module(body=[assign], type_ignores=[]), str(path), "exec"), env)
                        self.assertEqual(env["NEO4J_URI"], config.neo4j_uri)
                    path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-8/qdrant/01_load_qdrant.py"
                    tree = ast.parse(path.read_text())
                    nodes = [n for n in tree.body if (isinstance(n, ast.Assign)
                             and any(isinstance(t, ast.Tuple) and any(getattr(e, "id", "") == "_QDRANT_HOST" for e in t.elts)
                                     for t in n.targets)) or isinstance(n, ast.ClassDef) and n.name == "Config"]
                    env = dict(__name__=__name__, dataclass=dataclass, Path=Path, PROJECT_ROOT=ROOT,
                               child_qdrant_settings=operation_targets.child_qdrant_settings, encoder_for=encoder_for)
                    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
                    actual = env["Config"]()
                    self.assertEqual((actual.qdrant_host, actual.qdrant_port, actual.collection_name),
                                     ("custom.invalid", 16333, "fixture_custom"))
                    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
                    argument = next((n for n in ast.walk(main) if isinstance(n, ast.Call)
                                    and getattr(n.func, "attr", "") == "add_argument"
                                    and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == "--collection"), None)
                    if argument is None:
                        # RAN5 uses Config() directly, so the scoped dataclass defaults apply.
                        call = next(n for n in ast.walk(main) if isinstance(n, ast.Call)
                                    and getattr(n.func, "id", "") == "Config")
                        self.assertEqual(call.keywords, [])
                        continue
                    default = next(k.value for k in argument.keywords if k.arg == "default")
                    self.assertEqual(eval(compile(ast.Expression(default), str(path), "eval"), env), "fixture_custom")

    def test_collection_only_and_custom_input_state_paths_keep_their_contract(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            config.ts_docx_input_dir = Path("synthetic/input")
            config.state_file = Path("synthetic/state.json")
            self.assertEqual(operation_targets.phase11_target_errors(config, "ts", None), [])
            config.base.neo4j_uri = "bolt://other-host:17687"
            config.ts_collection = "other_collection"
            self.assertEqual(operation_targets.phase11_target_errors(config, "ts", 0), [])

    def test_entity_loader_defaults_consume_only_the_matching_update_environment(self):
        source = ROOT / "scripts/common/ontology/entity_loader_common.py"
        names = {"RANConfig", "get_qdrant", "get_neo4j"}
        nodes = [node for node in ast.parse(source.read_text()).body if
                 isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names
                 or isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "RAN_CONFIGS"
                 or isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_update_wg" for t in node.targets)
                 or isinstance(node, ast.If) and ast.unparse(node.test) == "_update_wg in RAN_CONFIGS"]
        for wg in (f"RAN{i}" for i in range(1, 6)):
            config = self.config(wg)
            config.base.neo4j_uri = "neo4j://custom.invalid:17687"
            config.base.qdrant_host = "custom.invalid"
            config.base.qdrant_port = 16333
            config.ts_collection = "synthetic_custom_sections"
            with self.subTest(wg=wg), patch.dict(os.environ, operation_targets.child_environment(config), clear=True):
                qdrant, driver = Mock(), Mock()
                env = dict(__name__=__name__, dataclass=dataclass, replace=replace, os=os,
                    axis=operation_targets.axis, credentials=SimpleNamespace(neo4j_auth=lambda: ("synthetic", "synthetic")),
                    GraphDatabase=SimpleNamespace(driver=driver), QdrantClient=qdrant,
                    child_neo4j_uri=operation_targets.child_neo4j_uri)
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), env)
                selected = env["RAN_CONFIGS"][wg]
                self.assertEqual(selected.sections_collection, config.ts_collection)
                env["get_qdrant"](selected)
                qdrant.assert_called_once_with(host="custom.invalid", port=16333)
                env["get_neo4j"](selected)
                self.assertEqual(driver.call_args.args[0], config.neo4j_uri)
                other = "RAN2" if wg == "RAN1" else "RAN1"
                untouched = env["RAN_CONFIGS"][other]
                self.assertEqual((untouched.qdrant_host, untouched.qdrant_port), ("localhost", 6333))
                self.assertEqual(untouched.sections_collection, f"{other.lower()}_ts_sections")
                env["get_neo4j"](untouched)
                self.assertEqual(driver.call_args.args[0], operation_targets.axis.bolt_uri(other))

    def test_missing_configured_password_is_reported_without_connection(self):
        config = self.config("RAN1")
        config.base.neo4j_password = ""
        env = self.precheck("RAN1")
        report = env["run_pre_checks"](config, object(), "ts")
        self.assertFalse(report.all_passed)
        self.assertNotIn("synthetic-secret", report.checks[0].message)
        env["check_v1_connectivity"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
