#!/usr/bin/env python3
"""Offline corpus membership regressions using synthetic responses and directories.

The target and shared HTTP helper require only the standard library. No corpus, service,
credential, or research result is used; unexpected URL access fails the test.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_spec = importlib.util.spec_from_file_location(
    "spectra_membership_offline_test", Path(__file__).with_name("corpus_membership.py"))
tool = importlib.util.module_from_spec(_spec)
with mock.patch.object(sys, "path", list(sys.path)), mock.patch(
        "urllib.request.urlopen", side_effect=AssertionError("offline test")) as load_network:
    _spec.loader.exec_module(tool)
load_network.assert_not_called()


class MembershipHttpTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.object(tool, "QDRANT", "https://synthetic.invalid"))
        self.response = mock.MagicMock()
        self.response.__enter__.return_value.read.return_value = b'{"result": {"points": []}}'
        self.network = self.stack.enter_context(mock.patch(
            "urllib.request.urlopen", return_value=self.response))

    def test_post_preserves_url_payload_and_sixty_second_timeout(self):
        body = {"filter": {"value": "합성"}}
        self.assertEqual(tool._qpost("/synthetic/points/scroll", body),
                         {"result": {"points": []}})
        self.network.assert_called_once()
        request = self.network.call_args.args[0]
        self.assertEqual(request.full_url, "https://synthetic.invalid/synthetic/points/scroll")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(request.data, json.dumps(body).encode())
        self.assertEqual(self.network.call_args.kwargs, {"timeout": 60})
        self.response.__exit__.assert_called_once_with(None, None, None)

    def test_serialization_failure_precedes_http(self):
        with self.assertRaises(TypeError):
            tool._qpost("/synthetic", {"bad": object()})
        self.network.assert_not_called()

    def test_network_exception_is_preserved(self):
        error = TimeoutError("synthetic unavailable")
        self.network.side_effect = error
        with self.assertRaises(TimeoutError) as caught:
            tool._qpost("/synthetic", {})
        self.assertIs(caught.exception, error)

    def test_decode_error_propagates_and_closes_response(self):
        self.response.__enter__.return_value.read.return_value = b"invalid synthetic JSON"
        with self.assertRaises(json.JSONDecodeError):
            tool._qpost("/synthetic", {})
        self.response.__exit__.assert_called_once()


class MembershipTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(mock.patch.object(tool, "PROJECT_ROOT", self.root))
        self.network = self.stack.enter_context(mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("offline test")))
        self.qget = self.stack.enter_context(mock.patch.object(
            tool, "_qget", return_value={"result": {"collections": [
                {"name": "synthetic_chunks"}]}}))
        self.empty = {"result": {"points": []}}
        self.hit = {"result": {"points": [{"payload": {"chunkId": "synthetic-id"}}]}}
        self.qpost = self.stack.enter_context(mock.patch.object(
            tool, "_qpost", return_value=self.empty))

    def tearDown(self):
        self.network.assert_not_called()

    def run_main(self, *specs):
        out = self.root / "receipt.json"
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["corpus_membership.py", *specs,
                                            "--out", str(out)]), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = tool.main()
        return code, out, stdout.getvalue(), stderr.getvalue()

    def assert_incomplete(self, responses):
        self.qpost.side_effect = responses
        with self.assertRaisesRegex(RuntimeError, "Incomplete spec lookup"):
            tool.collection_hits("synthetic_chunks", "52.001")
        self.assertEqual(self.qpost.call_count, 2)

    def test_complete_empty_lookup_returns_out(self):
        result = tool.membership("52.001", ["synthetic_chunks"])
        self.assertEqual(result["verdict"], "OUT")
        self.assertEqual(result["qdrant_hits"], [])
        self.assertEqual(result["disk_dirs"], [])
        self.assertEqual(result["collections_searched"], 1)
        self.assertEqual(self.qpost.call_count, 2)
        for call, field in zip(self.qpost.call_args_list, tool.SPEC_FIELDS):
            path, body = call.args
            self.assertEqual(path, "/collections/synthetic_chunks/points/scroll")
            self.assertEqual(body, {"filter": {"must": [{"key": field,
                                  "match": {"value": "52.001"}}]},
                                  "limit": 1, "with_payload": ["chunkId", field]})

    def test_first_field_error_prevents_negative(self):
        self.assert_incomplete([TimeoutError("synthetic unavailable"), self.empty])

    def test_second_field_error_prevents_negative(self):
        self.assert_incomplete([self.empty, TimeoutError("synthetic unavailable")])

    def test_all_field_errors_prevent_negative(self):
        self.assert_incomplete([TimeoutError("synthetic one"), TimeoutError("synthetic two")])

    def test_second_field_hit_after_error_establishes_presence(self):
        self.qpost.side_effect = [TimeoutError("synthetic unavailable"), self.hit]
        result = tool.collection_hits("synthetic_chunks", "52.001")
        self.assertEqual(result, {"collection": "synthetic_chunks", "field": "trNumber",
                                  "sample_chunkId": "synthetic-id"})
        self.assertEqual(self.qpost.call_count, 2)

    def test_first_field_hit_stops_further_probes(self):
        self.qpost.return_value = self.hit
        result = tool.collection_hits("synthetic_chunks", "52.001")
        self.assertEqual(result["field"], "specNumber")
        self.assertEqual(result["sample_chunkId"], "synthetic-id")
        self.assertEqual(self.qpost.call_count, 1)

    def test_synthetic_disk_directory_is_presence(self):
        relative = Path(tool.DISK_ROOTS[0]) / "WG3" / "source" / "52.001"
        (self.root / relative).mkdir(parents=True)
        result = tool.membership("52.001", ["synthetic_chunks"])
        self.assertEqual(result["verdict"], "IN")
        self.assertEqual(result["qdrant_hits"], [])
        self.assertEqual(result["disk_dirs"], [relative.as_posix()])

    def test_incomplete_cli_publishes_no_receipt(self):
        self.qpost.side_effect = [self.empty, TimeoutError("synthetic unavailable")]
        code, out, stdout, stderr = self.run_main("52.001")
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        self.assertEqual(stdout, "")
        self.assertIn("판정 보류", stderr)

    def test_failed_cli_preserves_existing_output(self):
        out = self.root / "receipt.json"
        out.write_text("existing synthetic receipt", encoding="utf-8")
        self.qpost.side_effect = [TimeoutError("synthetic one"), TimeoutError("synthetic two")]
        code, same_out, stdout, stderr = self.run_main("52.001")
        self.assertEqual(code, 1)
        self.assertEqual(same_out, out)
        self.assertEqual(out.read_text(encoding="utf-8"), "existing synthetic receipt")
        self.assertEqual(stdout, "")
        self.assertIn("판정 보류", stderr)

    def test_batch_failure_publishes_no_partial_receipt(self):
        self.qpost.side_effect = [self.empty, self.empty,
                                 TimeoutError("synthetic one"), TimeoutError("synthetic two")]
        code, out, stdout, stderr = self.run_main("52.001", "52.002")
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        self.assertEqual(stdout, "")
        self.assertIn("판정 보류", stderr)

    def test_collection_listing_failure_publishes_no_receipt(self):
        self.qget.side_effect = TimeoutError("synthetic unavailable")
        code, out, stdout, stderr = self.run_main("52.001")
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        self.assertEqual(stdout, "")
        self.assertIn("판정 보류", stderr)
        self.qpost.assert_not_called()

    def test_complete_cli_receipt_keeps_schema(self):
        code, out, stdout, stderr = self.run_main("52.001")
        self.assertEqual(code, 0)
        receipt = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(set(receipt), {"tool", "collections", "results"})
        self.assertEqual(receipt["tool"], "corpus_membership.py")
        self.assertEqual(receipt["collections"], ["synthetic_chunks"])
        self.assertEqual(len(receipt["results"]), 1)
        self.assertEqual(set(receipt["results"][0]), {"spec", "verdict", "qdrant_hits",
                                                     "disk_dirs", "collections_searched", "method"})
        self.assertEqual(receipt["results"][0]["verdict"], "OUT")
        self.assertEqual(stdout, "")
        self.assertIn("receipt ->", stderr)

    def test_path_components_cannot_be_mistaken_for_spec_directories(self):
        (self.root / tool.DISK_ROOTS[0] / "WG1/source").mkdir(parents=True)
        for spec in ("..", ".", "../other", "/tmp", "bad\\name", "bad\nname", ""):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "spec 식별자"):
                tool.membership(spec, ["synthetic_chunks"])
        self.qpost.assert_not_called()

    def test_publication_failure_preserves_previous_receipt_without_staging_files(self):
        from common import atomic_io
        out = self.root / "receipt.json"
        out.write_bytes(b'{"previous":true}\n')
        with mock.patch.object(atomic_io.os, "fsync", side_effect=OSError("synthetic failure")), \
                self.assertRaises(OSError):
            self.run_main("52.001")
        self.assertEqual(out.read_bytes(), b'{"previous":true}\n')
        self.assertEqual(list(self.root.iterdir()), [out])


if __name__ == "__main__":
    unittest.main(verbosity=2)
