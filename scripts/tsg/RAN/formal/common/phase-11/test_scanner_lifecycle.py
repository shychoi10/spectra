#!/usr/bin/env python3
"""HTTP 스캐너의 응답·세션을 정상 종료와 중단 경계에서 닫는다."""
import ast
from datetime import datetime, timezone
import importlib.util
import logging
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import install_full_update_scope

sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_collection import run_collection
WG = os.environ.get("SPECTRA_TEST_WG", "RAN1")
BASE = ROOT / f"scripts/tsg/RAN/formal/{WG}/phase-11"


def function(path, name, environment):
    tree = ast.parse(path.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[node], type_ignores=[])
    environment.update(run_collection=run_collection,
                       _check_tr_impact_csv=lambda *_: False)
    exec(compile(module, str(path), "exec"), environment)
    return environment[name]


class ScannerLifecycleTests(unittest.TestCase):
    def setUp(self):
        install_full_update_scope(self)
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def load_scanner(self):
        spec = importlib.util.spec_from_file_location(f"_lifecycle_scanner_{WG}", BASE / "core/ftp_scanner.py")
        module = importlib.util.module_from_spec(spec)
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        with patch.dict(sys.modules, {spec.name: module}):
            spec.loader.exec_module(module)
        return module

    def test_http_responses_and_owned_session_close(self):
        module = self.load_scanner()
        session = Mock()
        response = Mock(text='<a href="38211-j00.zip">document</a>', status_code=200)
        session.get.return_value = session.head.return_value = response
        with patch.object(module.requests, "Session", return_value=session):
            scanner = module.FTPScanner("https://synthetic.invalid/38_series")
        self.assertEqual(scanner._fetch_directory("38.211"), ["38211-j00.zip"])
        response.close.assert_called_once()
        response.close.reset_mock()
        self.assertTrue(scanner.check_connectivity())
        response.close.assert_called_once()
        response.close.reset_mock()
        interruption = KeyboardInterrupt("synthetic response interruption")
        response.raise_for_status.side_effect = interruption
        with self.assertRaises(KeyboardInterrupt) as caught:
            scanner._fetch_directory("38.211")
        self.assertIs(caught.exception, interruption)
        response.close.assert_called_once()
        scanner.close()
        session.close.assert_called_once()

    def test_version_case_and_actual_scan_error_recovery(self):
        module = self.load_scanner()
        session = Mock()
        response = Mock(text='<a href="38211-j20.zip">old</a><a href="38211-S10.ZIP">new</a>')
        session.get.return_value = response
        with patch.object(module.requests, 'Session', return_value=session):
            scanner = module.FTPScanner('https://synthetic.invalid/38_series')
        self.addCleanup(scanner.close)
        for _ in range(2):
            result = scanner.scan_versions(['38.211'], {'38.211': 's10'})[0]
            self.assertEqual((result.ftp_version, result.zip_filename, result.changed),
                             ('s10', '38211-S10.ZIP', False))
        self.assertEqual(response.close.call_count, 2)
        for failure in (module.requests.RequestException('fixture'), KeyboardInterrupt()):
            response.close.reset_mock()
            response.raise_for_status.side_effect = failure
            if isinstance(failure, KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    scanner.scan_versions(['38.211'], {})
            else:
                result = scanner.scan_versions(['38.211'], {})[0]
                self.assertTrue(result.error)
                self.assertFalse(result.changed)
            response.close.assert_called_once()
            response.raise_for_status.side_effect = None
            result = scanner.scan_versions(['38.211'], {})[0]
            self.assertEqual((result.ftp_version, result.changed, result.is_new), ('s10', True, True))
        response.text = '<a href="other-j00.zip">wrong document</a>'
        result = scanner.scan_versions(['38.211'], {})[0]
        self.assertTrue(result.error)
        self.assertFalse(result.changed)
        self.assertEqual(scanner._doc_dir_url('37.324'),
                         'https://synthetic.invalid/37_series/37.324')

    def test_all_wgs_compare_uppercase_versions_without_false_change(self):
        for number in range(1, 6):
            wg = f"RAN{number}"
            path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/core/ftp_scanner.py"
            spec = importlib.util.spec_from_file_location(f"_case_scanner_{wg}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            session = Mock()
            response = Mock(text='<a href="38211-j20.zip">old</a><a href="38211-S10.ZIP">new</a>')
            session.get.return_value = response
            with patch.object(module.requests, "Session", return_value=session):
                scanner = module.FTPScanner("https://synthetic.invalid/38_series")
            try:
                for version in ("s10", "S10"):
                    with self.subTest(wg=wg, version=version):
                        selected = scanner.scan_versions(["38.211"], {"38.211": version})[0]
                        self.assertEqual((selected.ftp_version, selected.zip_filename, selected.changed),
                                         ("s10", "38211-S10.ZIP", False))
            finally:
                scanner.close()
            session.close.assert_called_once()

    def test_collectors_close_scanner_on_success_dry_run_and_interruption(self):
        for kind in ("ts", "tr"):
            for mode in ("success", "dry_run", "interrupt"):
                with self.subTest(kind=kind, mode=mode):
                    scanner = Mock()
                    scanner.scan_versions.return_value = [SimpleNamespace(
                        doc_number="38.211", error="", changed=True,
                        state_version="", ftp_version="j00", is_new=False,
                        zip_filename="38211-j00.zip")]
                    scanner.download_and_extract.return_value = {
                        "status": "SUCCESS", "docx_files": ["synthetic.docx"]}
                    interruption = KeyboardInterrupt("synthetic scan interruption")
                    if mode == "interrupt":
                        scanner.scan_versions.side_effect = interruption
                    scanner_module = ModuleType("core.ftp_scanner")
                    scanner_module.FTPScanner = Mock(return_value=scanner)
                    state = Mock()
                    getattr(state, f"get_all_{kind}_versions").return_value = {}
                    getattr(state, f"get_{kind}_entry").return_value = None
                    config = SimpleNamespace(
                        ts_scope_specs=["38.211"], ftp_root_url="synthetic", ftp_timeout=1,
                        ftp_verify_ssl=True, get_ts_docx_dir=lambda _: Path("synthetic"),
                        get_tr_docx_dir=lambda _: Path("synthetic"))
                    environment = {"datetime": datetime, "timezone": timezone,
                                   "logger": logging.getLogger(__name__)}
                    run = function(BASE / f"tasks/{kind}_collect.py", f"run_{kind}_collect", environment)
                    with patch.dict(sys.modules, {"core.ftp_scanner": scanner_module}):
                        if mode == "interrupt":
                            with self.assertRaises(KeyboardInterrupt) as caught:
                                run(config, state, ["38.211"])
                            self.assertIs(caught.exception, interruption)
                        else:
                            self.assertEqual(run(config, state, ["38.211"], dry_run=mode == "dry_run")["status"], "SUCCESS")
                    scanner.close.assert_called_once()

    def test_precheck_closes_on_early_return_and_interruption(self):
        for mode in ("success", "unreachable", "interrupt"):
            with self.subTest(mode=mode):
                scanner = Mock()
                scanner.check_connectivity.return_value = mode == "success"
                interruption = KeyboardInterrupt("synthetic HEAD interruption")
                if mode == "interrupt":
                    scanner.check_connectivity.side_effect = interruption
                module = ModuleType("core.ftp_scanner")
                module.FTPScanner = Mock(return_value=scanner)
                run = function(BASE / "validation/pre_check.py", "check_v7_ftp_portal", {
                    "Phase11Config": object, "CheckResult": SimpleNamespace})
                config = SimpleNamespace(ftp_root_url="synthetic", ftp_timeout=1, ftp_verify_ssl=True)
                with patch.dict(sys.modules, {"core.ftp_scanner": module}):
                    if mode == "interrupt":
                        with self.assertRaises(KeyboardInterrupt) as caught:
                            run(config, "ts", 0)
                        self.assertIs(caught.exception, interruption)
                    else:
                        self.assertEqual(run(config, "ts", 0).passed, mode == "success")
                scanner.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
