#!/usr/bin/env python3
"""Wheel resolution source-boundary tests; no network or pip calls.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: public wheel fixture → mutated URL/hash/path → refusal.
LLM calls: 0. Network access: 0.
"""
from __future__ import annotations
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
SPEC = importlib.util.spec_from_file_location("prefetch_python_wheels", Path(__file__).with_name("prefetch_python_wheels.py"))
prefetch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prefetch)


class WheelBoundaryTests(unittest.TestCase):
    def report(self):
        return {"version": "1", "install": [{"metadata": {"name": "sample", "version": "1.0"},
                  "download_info": {"url": "https://files.pythonhosted.org/packages/sample-1.0-py3-none-any.whl",
                                    "archive_info": {"hashes": {"sha256": "a" * 64}}}}]}

    def test_official_hashed_wheel_is_selected(self):
        self.assertEqual(prefetch.wheel_rows(self.report(), Path("/new/wheelhouse"))[0]["name"], "sample")

    def test_non_pypi_insecure_and_authenticated_urls_are_refused(self):
        for url in ("https://other.invalid/sample.whl", "http://files.pythonhosted.org/sample.whl", "https://user:secret" + chr(64) + "files.pythonhosted.org/sample.whl"):
            report = self.report()
            report["install"][0]["download_info"]["url"] = url
            with self.assertRaisesRegex(ValueError, "official_pypi_https"):
                prefetch.wheel_rows(report, Path("/new/wheelhouse"))

    def test_source_archives_and_encoded_path_escape_are_refused(self):
        for suffix in ("sample.tar.gz", "..%2Foutside.whl"):
            report = self.report()
            report["install"][0]["download_info"]["url"] = "https://files.pythonhosted.org/" + suffix
            with self.assertRaisesRegex(ValueError, "wheel_only"):
                prefetch.wheel_rows(report, Path("/new/wheelhouse"))

    def test_missing_hash_and_duplicate_filename_are_refused(self):
        report = self.report()
        report["install"][0]["download_info"]["archive_info"]["hashes"] = {}
        with self.assertRaisesRegex(ValueError, "sha256_missing"):
            prefetch.wheel_rows(report, Path("/new/wheelhouse"))
        report = self.report()
        report["install"].append(copy.deepcopy(report["install"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate_resolution"):
            prefetch.wheel_rows(report, Path("/new/wheelhouse"))

    def test_local_wheel_must_be_in_explicit_wheelhouse(self):
        report = self.report()
        report["install"][0]["download_info"]["url"] = "file:///another/sample.whl"
        with self.assertRaisesRegex(ValueError, "outside_explicit_wheelhouse"):
            prefetch.wheel_rows(report, Path("/new/wheelhouse"))

    def test_dry_run_uses_only_report_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = root / "report.json"
            report.write_text(json.dumps(self.report()))
            output = io.StringIO()
            with patch("sys.argv", ["prefetch_python_wheels.py", "--report", str(report), "--wheelhouse", str(root / "cache")]), patch.object(prefetch, "prepare_wheel", side_effect=AssertionError("network")), contextlib.redirect_stdout(output):
                self.assertEqual(prefetch.main(), 0)
            self.assertEqual(json.loads(output.getvalue())["state"], "dry_run")
            self.assertFalse((root / "cache").exists())

    def test_transfer_mode_environment_and_cli_preview_without_downloads(self):
        for explicit, expected in ((None, "full"), ("range", "range"), ("auto", "auto")):
            with self.subTest(explicit=explicit), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                report = root / "report.json"
                report.write_text(json.dumps(self.report()))
                argv = ["prefetch_python_wheels.py", "--report", str(report), "--wheelhouse", str(root / "wheels")]
                if explicit is not None:
                    argv += ["--transfer-mode", explicit]
                output = io.StringIO()
                with patch("sys.argv", argv), patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": "full"}), \
                     patch.object(prefetch, "verified_wheel_size", side_effect=AssertionError("network")), \
                     patch.object(prefetch, "prepare_wheel", side_effect=AssertionError("transfer")), \
                     contextlib.redirect_stdout(output):
                    self.assertEqual(prefetch.main(), 0)
                self.assertEqual(json.loads(output.getvalue())["requested_transfer_mode"], expected)
                self.assertFalse((root / "wheels").exists())

    def test_invalid_transfer_mode_stops_before_input_network_and_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            argv = ["prefetch_python_wheels.py", "--execute", "--report", str(root / "missing.json"),
                    "--wheelhouse", str(root / "wheels")]
            output = io.StringIO()
            with patch("sys.argv", argv), patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": "unsupported"}), \
                 patch.object(prefetch, "select_profile", side_effect=AssertionError("profile input")), \
                 patch.object(prefetch, "verified_wheel_size", side_effect=AssertionError("network")), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(prefetch.main(), 1)
            self.assertEqual(json.loads(output.getvalue())["reason"], "invalid_wheel_transfer_mode")
            self.assertEqual(list(root.iterdir()), [])
            with self.assertRaisesRegex(ValueError, "invalid_wheel_transfer_mode"):
                prefetch.prepare_wheel({}, root / "wheels", 1, transfer_mode="unsupported")
            self.assertEqual(list(root.iterdir()), [])

    def test_prefetch_forwards_transfer_policy_and_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report, receipt = root / "report.json", root / "receipt.json"
            report.write_text(json.dumps(self.report()))
            verified = {"name": "sample", "bytes": 1, "requested_transfer_mode": "full", "transfer_mode": "full"}
            with patch("sys.argv", ["prefetch_python_wheels.py", "--execute", "--report", str(report),
                                    "--wheelhouse", str(root / "wheels"), "--receipt", str(receipt),
                                    "--transfer-mode", "full"]), \
                 patch.object(prefetch, "prepare_wheel", return_value=verified) as prepare, \
                 patch.object(prefetch, "verified_wheel_size", return_value=1), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(prefetch.main(), 0)
            self.assertEqual(prepare.call_args.kwargs["transfer_mode"], "full")
            saved = json.loads(receipt.read_text())
            self.assertEqual(saved["requested_transfer_mode"], "full")
            self.assertEqual(saved["wheels"][0]["transfer_mode"], "full")

    def test_prepare_wheel_records_actual_transfer_and_rechecks_cache(self):
        contents = b"synthetic verified wheel"
        for requested, actual in (("auto", "full"), ("range", "range"), ("full", "full")):
            with self.subTest(requested=requested), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                row = prefetch.wheel_rows(self.report(), root)[0]
                row.update(verified_bytes=len(contents), sha256=hashlib.sha256(contents).hexdigest())
                def download(url, partial, size, sha, **kwargs):
                    self.assertEqual((size, sha), (len(contents), row["sha256"]))
                    self.assertEqual(kwargs["transfer_mode"], requested)
                    partial.write_bytes(contents)
                    return {"transfer_mode": actual}
                with patch.object(prefetch, "download_verified", side_effect=download) as transfer, \
                     contextlib.redirect_stdout(io.StringIO()):
                    result = prefetch.prepare_wheel(row, root, 2, transfer_mode=requested)
                    self.assertEqual(result["requested_transfer_mode"], requested)
                    self.assertEqual(result["transfer_mode"], actual)
                    self.assertFalse(result["reused_verified_wheel"])
                    reused = prefetch.prepare_wheel(row, root, 2, transfer_mode="full")
                    self.assertTrue(reused["reused_verified_wheel"])
                    self.assertIsNone(reused["transfer_mode"])
                    self.assertEqual(transfer.call_count, 1)
                    (root / row["filename"]).write_bytes(b"corrupted")
                    with self.assertRaisesRegex(ValueError, "existing_wheel_size_or_sha256_mismatch"):
                        prefetch.prepare_wheel(row, root, 2, transfer_mode="full")

    def test_receipt_write_failure_preserves_previous_file_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report, receipt = root / 'report.json', root / 'receipt.json'
            report.write_text(json.dumps(self.report()))
            receipt.write_bytes(b'previous\n')
            verified = {'name': 'sample', 'bytes': 1}
            with patch('sys.argv', ['prefetch_python_wheels.py', '--execute', '--report', str(report),
                                   '--wheelhouse', str(root / 'wheels'), '--receipt', str(receipt)]), \
                    patch.object(prefetch, 'prepare_wheel', return_value=verified), \
                    patch.object(prefetch, 'verified_wheel_size', return_value=1), \
                    patch('os.replace', side_effect=OSError('replace failed')), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(prefetch.main(), 1)
            self.assertEqual(receipt.read_bytes(), b'previous\n')
            self.assertFalse(list(root.glob('.*.tmp')))

    def test_changed_resolution_cannot_publish_receipt_for_unprocessed_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report, receipt = root / "report.json", root / "receipt.json"
            report.write_text(json.dumps(self.report()))
            receipt.write_bytes(b"retained")
            def changed(row, wheelhouse, connections, **kwargs):
                report.write_text('{}')
                return {"name": "sample", "bytes": 1}
            with patch("sys.argv", ["prefetch_python_wheels.py", "--execute", "--report", str(report),
                                    "--wheelhouse", str(root / "wheels"), "--receipt", str(receipt)]), \
                 patch.object(prefetch, "prepare_wheel", side_effect=changed), \
                 patch.object(prefetch, "verified_wheel_size", return_value=1), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(prefetch.main(), 1)
            self.assertEqual(receipt.read_bytes(), b"retained")


if __name__ == "__main__":
    unittest.main()
