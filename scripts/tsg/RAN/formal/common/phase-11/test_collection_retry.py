#!/usr/bin/env python3
"""TS/TR 수집 버전과 전체 완료 이력을 구분하여 재시도 대상을 검증한다.

Spec: Phase-11 TS-0/TR-0 변경 감지와 전체 실행 완료 조건.
Ontology: 수집 버전은 보존하고 미완료 KG·VDB 작업을 다음 실행에 연결한다.
Cycle: 합성 수집 완료 → 뒤 단계 실패 → 같은 원격 버전 재시도.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_collection_retry.py
LLM·네트워크·DB·모델 호출: 없음. 임시 상태와 스캐너 대역만 사용한다.
"""
import importlib.util
import contextlib
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import install_full_update_scope


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class CollectionRetryTests(unittest.TestCase):
    def setUp(self):
        install_full_update_scope(self)
        for target, name in ((socket.socket, "connect"), (socket, "create_connection")):
            guard = patch.object(target, name, side_effect=AssertionError("network denied"))
            guard.start()
            self.addCleanup(guard.stop)
        temporary = tempfile.TemporaryDirectory(prefix="spectra-p11-collection-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def fixture(self, wg, kind, version="j00"):
        base = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11"
        state_module = load(f"_retry_state_{wg}_{kind}", base / "core/state_ext.py")
        collect = load(f"_retry_collect_{wg}_{kind}", base / f"tasks/{kind}_collect.py")
        state_path = self.root / f"{wg}-{kind}.json"
        state = state_module.Phase11StateManager(state_path)
        document = "38.999" if kind == "ts" else "38.998"
        config = SimpleNamespace(
            ts_scope_specs=[document], ftp_root_url="synthetic", ftp_timeout=1,
            ftp_verify_ssl=True, tr_impact_csv=self.root / "impact.csv",
            get_ts_docx_dir=lambda number: self.root / number,
            get_tr_docx_dir=lambda number: self.root / number,
        )
        calls = []

        class Scanner:
            def __init__(self, **kwargs):
                pass

            def close(self):
                pass

            def scan_versions(self, specs, versions):
                return [SimpleNamespace(
                    doc_number=number, error="", changed=versions.get(number) != version,
                    state_version=versions.get(number, ""), ftp_version=version,
                    is_new=not versions.get(number), zip_filename="fixture.zip",
                ) for number in specs]

            def download_and_extract(self, number, filename, destination):
                calls.append((number, filename, destination))
                return {"status": "SUCCESS", "docx_files": ["fixture.docx"]}

        scanner_module = ModuleType("core.ftp_scanner")
        scanner_module.FTPScanner = Scanner
        return collect, state, document, config, scanner_module, calls

    def seed(self, state, kind, document, status):
        getattr(state, f"complete_{kind}_task")(document, 0, {"version": "j00"})
        getattr(state, f"update_{kind}_version")(document, "j00")
        if status == "completed":
            getattr(state, f"complete_{kind}")(document)
        elif status == "failed":
            getattr(state, f"fail_{kind}_task")(document, 1, "synthetic KG interruption")

    def test_unchanged_incomplete_work_retries_without_becoming_a_new_document(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for kind in ("ts", "tr"):
                for status in ("in_progress", "failed"):
                    with self.subTest(wg=wg, kind=kind, status=status):
                        collect, state, document, config, scanner, calls = self.fixture(wg, kind)
                        self.seed(state, kind, document, status)
                        with patch.dict(sys.modules, {"core.ftp_scanner": scanner}):
                            result = getattr(collect, f"run_{kind}_collect")(config, state, [document])
                        self.assertEqual(result["status"], "SUCCESS")
                        self.assertEqual(result["collected_count"], 1)
                        self.assertEqual(result["unchanged_count"], 0)
                        self.assertEqual(len(calls), 1)
                        entry = getattr(state, f"get_{kind}_entry")(document)
                        self.assertEqual(entry["status"], "in_progress")
                        self.assertEqual(entry["version"], "j00")
                        self.assertIsNone(entry["completed_at"])
                        self.assertNotIn("failure_reason", entry)
                        if kind == "tr":
                            self.assertEqual(result["new_trs"], [])

    def test_unchanged_completed_work_is_skipped_without_rewriting_state(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for kind in ("ts", "tr"):
                with self.subTest(wg=wg, kind=kind):
                    collect, state, document, config, scanner, calls = self.fixture(wg, kind)
                    self.seed(state, kind, document, "completed")
                    before = state._path.read_bytes()
                    with patch.dict(sys.modules, {"core.ftp_scanner": scanner}):
                        result = getattr(collect, f"run_{kind}_collect")(config, state, [document])
                    self.assertEqual(result["collected_count"], 0)
                    self.assertEqual(result["unchanged_count"], 1)
                    self.assertEqual(calls, [])
                    self.assertEqual(state._path.read_bytes(), before)

    def test_new_version_reopens_previous_completion_after_successful_collection(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for kind in ("ts", "tr"):
                with self.subTest(wg=wg, kind=kind):
                    collect, state, document, config, scanner, calls = self.fixture(wg, kind, "j10")
                    self.seed(state, kind, document, "completed")
                    with patch.dict(sys.modules, {"core.ftp_scanner": scanner}):
                        result = getattr(collect, f"run_{kind}_collect")(config, state, [document])
                    self.assertEqual(result["collected_count"], 1)
                    entry = getattr(state, f"get_{kind}_entry")(document)
                    self.assertEqual(entry["status"], "in_progress")
                    self.assertIsNone(entry["completed_at"])
                    self.assertEqual(entry["version"], "j10")
                    self.assertEqual(len(calls), 1)

    def test_pending_dry_run_reports_retry_and_preserves_state_bytes(self):
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for kind in ("ts", "tr"):
                with self.subTest(wg=wg, kind=kind):
                    collect, state, document, config, scanner, calls = self.fixture(wg, kind)
                    self.seed(state, kind, document, "failed")
                    before = state._path.read_bytes()
                    with patch.dict(sys.modules, {"core.ftp_scanner": scanner}):
                        result = getattr(collect, f"run_{kind}_collect")(
                            config, state, [document], dry_run=True)
                    self.assertEqual(result["collected_count"], 1)
                    self.assertTrue(result["collected"][0]["dry_run"])
                    self.assertEqual(calls, [])
                    self.assertEqual(state._path.read_bytes(), before)

    def test_ran1_tr_kg_rejects_invalid_parser_identity_before_publication(self):
        base = ROOT / "scripts/tsg/RAN/formal/RAN1/phase-11"
        task = load("_retry_tr_kg_ran1", base / "tasks/tr_kg.py")
        state_module = load("_retry_tr_kg_state", base / "core/state_ext.py")
        for index, invalid in enumerate(([], {}, {"trNumber": "38.998"})):
            with self.subTest(parser_result=invalid):
                root = self.root / str(index)
                source = root / "input"
                (source / "38.999").mkdir(parents=True)
                parsed = root / "parsed"
                parsed.mkdir()
                output = parsed / "tr_metadata.json"
                before = b'{"technicalReports":[{"trNumber":"38.997","trTitle":"keep"}]}'
                output.write_bytes(before)
                state = state_module.Phase11StateManager(root / "state.json")
                config = SimpleNamespace(
                    tr_docx_input_dir=source, get_tr_docx_dir=lambda number: source / number,
                    parsed_dir=lambda kind: parsed)
                parser = SimpleNamespace(parse_single_tr=lambda directory, numbers: invalid)
                with patch.object(task, "_import_phase5_parser", return_value=parser), \
                     patch.object(task, "run_jsonld_generation", return_value=True) as jsonld, \
                     patch.object(task, "run_neo4j_load", return_value=True) as neo4j, \
                     patch.object(task.subprocess, "run", side_effect=AssertionError("child denied")), \
                     contextlib.redirect_stdout(io.StringIO()):
                    result = task.run_tr_kg(config, state, ["38.999"])
                    self.assertEqual(result["status"], "FAILED")
                    self.assertEqual(result["failed_trs"], ["38.999"])
                    self.assertEqual(result["processed_trs"], [])
                    self.assertFalse(state.is_tr_task_completed("38.999", 1))
                    self.assertEqual(output.read_bytes(), before)
                    jsonld.assert_not_called()
                    neo4j.assert_not_called()
                    parser.parse_single_tr = lambda directory, numbers: {
                        "trNumber": "38.999", "trTitle": "fixture"}
                    for _ in range(2):
                        result = task.run_tr_kg(config, state, ["38.999"])
                        self.assertEqual(result["status"], "SUCCESS")
                        self.assertTrue(state.is_tr_task_completed("38.999", 1))
                        self.assertEqual([d["trNumber"] for d in json.loads(output.read_text())["technicalReports"]],
                                         ["38.997", "38.999"])
                    self.assertEqual(jsonld.call_count, 2)
                    self.assertEqual(neo4j.call_count, 2)

    def test_ran1_tr_kg_empty_targets_do_not_expand_to_all_inputs(self):
        base = ROOT / "scripts/tsg/RAN/formal/RAN1/phase-11"
        task = load("_retry_tr_kg_empty", base / "tasks/tr_kg.py")
        with patch.object(task, "_import_phase5_parser", side_effect=AssertionError("parser denied")), \
             patch.object(task, "get_all_tr_numbers", side_effect=AssertionError("scope expansion")), \
             contextlib.redirect_stdout(io.StringIO()):
            result = task.run_tr_kg(object(), object(), [])
        self.assertEqual(result["status"], "NO_DATA")
        self.assertEqual(result["processed_trs"], [])

    def test_all_wg_explicit_empty_collection_targets_skip_state_and_scanner(self):
        scanner = ModuleType("core.ftp_scanner")
        scanner.FTPScanner = lambda **kwargs: self.fail("empty scope must not construct scanner")
        for wg in (f"RAN{i}" for i in range(1, 6)):
            for kind in ("ts", "tr"):
                with self.subTest(wg=wg, kind=kind):
                    path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/tasks/{kind}_collect.py"
                    collect = load(f"_retry_{wg}_{kind}_empty", path)
                    # Bare objects expose neither config nor state APIs. An explicit
                    # empty selection must return before reading either dependency.
                    with patch.dict(sys.modules, {"core.ftp_scanner": scanner}):
                        result = getattr(collect, f"run_{kind}_collect")(object(), object(), [])
                    self.assertEqual(result["status"], "SUCCESS")
                    self.assertEqual(result["total_scanned"], 0)
                    self.assertEqual(result["collected"], [])
                    if kind == "tr":
                        self.assertEqual(result["new_trs"], [])


if __name__ == "__main__":
    unittest.main()
