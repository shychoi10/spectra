#!/usr/bin/env python3
"""다섯 WG의 CQ 실행을 임시 데이터와 모형 Neo4j로 검증한다."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import credentials
from common import atomic_io
from neo4j import GraphDatabase, READ_ACCESS


class CqTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with patch("dotenv.load_dotenv"), patch.object(
                credentials, "neo4j_auth", side_effect=AssertionError("import read credentials")), patch.object(
                GraphDatabase, "driver", side_effect=AssertionError("import connected")):
            for wg in range(1, 6):
                path = ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-1/validation/01_validate_email_cq.py"
                spec = importlib.util.spec_from_file_location(f"cq_fixture_{wg}", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dataset = self.root / "dataset.json"
        self.output = self.root / "result.json"
        self.question = {"id": "q1", "category": "fixture", "question": "fixture?", "cypher": "RETURN true AS pass"}

    def run_module(self, module, driver):
        with (patch.object(module, "PROJECT_ROOT", self.root),
              patch.object(module, "CQ_DATASET_PATH", self.dataset),
              patch.object(module, "OUTPUT_PATH", self.output),
              patch.object(module, "load_dotenv"),
              patch.object(credentials, "neo4j_auth", return_value=("fixture", "fixture")),
              patch.object(GraphDatabase, "driver", return_value=driver) as connect,
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            rc = module.run_validation()
        return rc, connect

    def test_malformed_empty_or_duplicate_dataset_preserves_previous_result(self):
        for body in ("{", "[]", '{}', '{"questions": []}',
                     json.dumps({"questions": [self.question, {}]}),
                     json.dumps({"questions": [self.question, self.question]})):
            self.dataset.write_text(body)
            for module in self.modules:
                self.output.write_text("previous result")
                driver = MagicMock()
                rc, connect = self.run_module(module, driver)
                self.assertEqual(rc, 1)
                connect.assert_not_called()
                self.assertEqual(self.output.read_text(), "previous result")

    def test_only_one_boolean_true_row_passes_and_query_errors_are_recorded(self):
        self.dataset.write_text(json.dumps({"questions": [self.question]}))
        for records, expected in (([{"pass": True}], 0), ([{"pass": 1}], 1),
                                  ([{"pass": False}], 1), ([], 1),
                                  ([{"pass": True}, {"pass": True}], 1),
                                  (RuntimeError("synthetic query failure"), 1)):
            for module in self.modules:
                driver = MagicMock()
                query = driver.session.return_value.__enter__.return_value.run
                if isinstance(records, Exception):
                    query.side_effect = records
                else:
                    query.return_value = records
                rc, connect = self.run_module(module, driver)
                self.assertEqual(rc, expected)
                connect.assert_called_once()
                driver.close.assert_called_once()
                report = json.loads(self.output.read_text())
                self.assertEqual(report["metadata"]["gate_100pct"], expected == 0)
                self.assertEqual(len(report["results"]), 1)

    def test_session_failure_closes_driver_and_preserves_previous_result(self):
        self.dataset.write_text(json.dumps({"questions": [self.question]}))
        for module in self.modules:
            self.output.write_text("previous result")
            driver = MagicMock()
            driver.session.side_effect = RuntimeError("synthetic session failure")
            with self.assertRaisesRegex(RuntimeError, "synthetic session failure"):
                self.run_module(module, driver)
            driver.close.assert_called_once()
            self.assertEqual(self.output.read_text(), "previous result")

    def test_read_sessions_and_atomic_publication_recover_after_errors(self):
        self.dataset.write_text(json.dumps({"questions": [self.question]}))
        for module in self.modules:
            driver = MagicMock()
            driver.session.return_value.__enter__.return_value.run.return_value = [{"pass": True}]
            self.assertEqual(self.run_module(module, driver)[0], 0)
            driver.session.assert_called_once_with(default_access_mode=READ_ACCESS)
            expected = self.output.read_bytes()
            for operation in ("fsync", "replace"):
                for error in (OSError, KeyboardInterrupt):
                    driver.reset_mock()
                    with patch.object(atomic_io.os, operation, side_effect=error("synthetic publication")):
                        with self.assertRaises(error):
                            self.run_module(module, driver)
                    driver.close.assert_called_once()
                    self.assertEqual(self.output.read_bytes(), expected)
                    self.assertEqual(list(self.root.glob(".result.json.*.tmp")), [])
                    self.assertEqual(self.run_module(module, driver)[0], 0)
                    self.assertEqual(self.output.read_bytes(), expected)
            temporary_file = atomic_io.tempfile.NamedTemporaryFile
            for error in (OSError, KeyboardInterrupt):
                class PartialWrite:
                    def __init__(self, *args, **kwargs):
                        self.stream = temporary_file(*args, **kwargs)

                    def __enter__(self):
                        self.stream.__enter__()
                        return self

                    def __exit__(self, *args):
                        return self.stream.__exit__(*args)

                    def __getattr__(self, name):
                        return getattr(self.stream, name)

                    def write(self, text):
                        self.stream.write(text[:10])
                        raise error("synthetic partial publication")

                driver.reset_mock()
                with patch.object(atomic_io.tempfile, "NamedTemporaryFile", PartialWrite):
                    with self.assertRaises(error):
                        self.run_module(module, driver)
                driver.close.assert_called_once()
                self.assertEqual(self.output.read_bytes(), expected)
                self.assertEqual(list(self.root.glob(".result.json.*.tmp")), [])
                self.assertEqual(self.run_module(module, driver)[0], 0)
                self.assertEqual(self.output.read_bytes(), expected)

    def test_interruption_and_nonfinite_query_values_preserve_previous_result(self):
        self.dataset.write_text(json.dumps({"questions": [self.question]}))
        for module in self.modules:
            for result in (KeyboardInterrupt("synthetic query"), [{"pass": True, "actual": float("nan")}]):
                self.output.write_text("previous result")
                driver = MagicMock()
                query = driver.session.return_value.__enter__.return_value.run
                if isinstance(result, BaseException):
                    query.side_effect = result
                    error = KeyboardInterrupt
                else:
                    query.return_value = result
                    error = ValueError
                with self.assertRaises(error):
                    self.run_module(module, driver)
                driver.close.assert_called_once()
                self.assertEqual(self.output.read_text(), "previous result")


if __name__ == "__main__":
    unittest.main()
