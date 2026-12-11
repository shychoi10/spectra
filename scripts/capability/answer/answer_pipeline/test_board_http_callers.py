#!/usr/bin/env python3
"""Offline caller contracts for board HTTP wrappers and chunk payload retrieval.

Whole production modules use the real shared JSON transport with mocked HTTP.
The semantic driver's encoder registry is stubbed; no model or credential is loaded.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))


class BoardHttpCallerTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.network = self.stack.enter_context(mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("offline test")))
        registry = types.ModuleType("common.embedding_registry")
        self.embed_local = registry.embed_local = mock.Mock(
            side_effect=AssertionError("encoder use is outside caller tests"))
        self.local_encoder_for = registry.local_encoder_for = mock.Mock(
            side_effect=AssertionError("encoder selection is outside caller tests"))
        self.modules = {}
        for name in ("board_semantic_probe", "board_fetch_chunks"):
            spec = importlib.util.spec_from_file_location(
                "spectra_" + name + "_http_test", Path(__file__).with_name(name + ".py"))
            module = importlib.util.module_from_spec(spec)
            dependencies = {"common.credentials": None, "board_semantic_probe": None,
                            "common.embedding_registry": registry if name == "board_semantic_probe" else None}
            environment = dict(os.environ)
            with mock.patch.object(sys, "path", list(sys.path)), \
                    mock.patch.dict(sys.modules, dependencies):
                spec.loader.exec_module(module)
            self.assertEqual(dict(os.environ), environment)
            module.QDRANT = "https://synthetic.invalid"
            self.modules[name] = module
        self.network.assert_not_called()

    def tearDown(self):
        self.embed_local.assert_not_called()
        self.local_encoder_for.assert_not_called()

    def test_default_url_payload_and_timeout(self):
        body = {"query": [0.1], "filter": {"value": "합성"}}
        for name, module in self.modules.items():
            with self.subTest(caller=name):
                response = mock.MagicMock()
                response.__enter__.return_value.read.return_value = b'{"result": {"points": []}}'
                with mock.patch("urllib.request.urlopen", return_value=response) as network:
                    self.assertEqual(module.qpost("/synthetic/points/query", body),
                                     {"result": {"points": []}})
                network.assert_called_once()
                request = network.call_args.args[0]
                self.assertEqual(request.full_url, "https://synthetic.invalid/synthetic/points/query")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.get_header("Content-type"), "application/json")
                self.assertEqual(request.data, json.dumps(body).encode())
                self.assertEqual(network.call_args.kwargs, {"timeout": 30.0})
                response.__exit__.assert_called_once_with(None, None, None)
        self.network.assert_not_called()

    def test_explicit_timeout_is_forwarded(self):
        for name, module in self.modules.items():
            with self.subTest(caller=name):
                response = mock.MagicMock()
                response.__enter__.return_value.read.return_value = b"{}"
                with mock.patch("urllib.request.urlopen", return_value=response) as network:
                    self.assertEqual(module.qpost("/synthetic", {}, timeout=2.5), {})
                self.assertEqual(network.call_args.kwargs, {"timeout": 2.5})
        self.network.assert_not_called()

    def test_serialization_failure_precedes_http(self):
        for name, module in self.modules.items():
            with self.subTest(caller=name), self.assertRaises(TypeError):
                module.qpost("/synthetic", {"bad": object()})
        self.network.assert_not_called()

    def test_network_exception_is_preserved(self):
        for name, module in self.modules.items():
            with self.subTest(caller=name):
                error = TimeoutError("synthetic unavailable")
                with mock.patch("urllib.request.urlopen", side_effect=error), \
                        self.assertRaises(TimeoutError) as caught:
                    module.qpost("/synthetic", {})
                self.assertIs(caught.exception, error)
        self.network.assert_not_called()

    def test_decode_error_propagates_and_closes_response(self):
        for name, module in self.modules.items():
            with self.subTest(caller=name):
                response = mock.MagicMock()
                response.__enter__.return_value.read.return_value = b"invalid synthetic JSON"
                with mock.patch("urllib.request.urlopen", return_value=response), \
                        self.assertRaises(json.JSONDecodeError):
                    module.qpost("/synthetic", {})
                response.__exit__.assert_called_once()
        self.network.assert_not_called()

    def test_fetch_exact_chunk_filter_and_payload_mapping(self):
        payload = {"chunkId": "synthetic-id", "specNumber": "52.001", "sectionNumber": "1",
                   "sectionTitle": "synthetic", "release": "R", "content": "synthetic body"}
        fetch = self.modules["board_fetch_chunks"]
        with mock.patch.object(fetch, "qpost", return_value={"result": {
                "points": [{"payload": payload}]}}) as post:
            result = fetch.fetch_one("synthetic_chunks", "synthetic-id")
        self.assertEqual(result, {"collection": "synthetic_chunks", "chunkId": "synthetic-id",
                                 "spec": "52.001", "section": "1", "sectionTitle": "synthetic",
                                 "release": "R", "text": "synthetic body", "char_len": 14})
        post.assert_called_once_with("/collections/synthetic_chunks/points/scroll", {
            "filter": {"must": [{"key": "chunkId", "match": {"value": "synthetic-id"}}]},
            "limit": 1, "with_payload": True})
        self.network.assert_not_called()

    def test_fetch_empty_points_returns_none(self):
        fetch = self.modules["board_fetch_chunks"]
        with mock.patch.object(fetch, "qpost", return_value={"result": {"points": []}}):
            self.assertIsNone(fetch.fetch_one("synthetic_chunks", "synthetic-id"))
        self.network.assert_not_called()

    def test_fetch_text_field_precedence_and_full_character_count(self):
        fetch = self.modules["board_fetch_chunks"]
        cases = [({"text": "합성 " * 100, "content": "other", "asn1": "other"}, "합성 " * 100),
                 ({"text": "", "content": "content", "asn1": "other"}, "content"),
                 ({"text": None, "content": "", "asn1": "asn1"}, "asn1"),
                 ({"text": {"nested": "metadata"}, "content": "real body"}, "real body"),
                 ({"text": ["metadata"], "content": 17, "asn1": "ASN.1 source"}, "ASN.1 source"),
                 ({"text": True, "asn1": {"ieKind": "type"}}, ""),
                 ({"text": " \n "}, " \n "), ({}, "")]
        for payload, text in cases:
            with self.subTest(payload=payload), mock.patch.object(fetch, "qpost", return_value={
                    "result": {"points": [{"payload": payload}]}}):
                result = fetch.fetch_one("synthetic_chunks", "synthetic-id")
            self.assertEqual(result["text"], text)
            self.assertEqual(result["char_len"], len(text))
        self.network.assert_not_called()

    def test_semantic_previews_use_text_fields_and_keep_structured_metadata(self):
        semantic = self.modules["board_semantic_probe"]
        cases = [({"chunkId": "synthetic-id", "text": "  합성\n 본문  "}, "합성 본문", None),
                 ({"text": {"metadata": "not prose"}, "content": "real body"}, "real body", None),
                 ({"text": [], "content": 17, "asn1": {"ieKind": "type"}}, "", "type"),
                 ({"asn1": "legacy ASN.1 body"}, "legacy ASN.1 body", None),
                 ({"text": "a" * 300, "content": "fallback"}, "a" * 280, None),
                 ({}, "", None)]
        for payload, preview, ie_kind in cases:
            with self.subTest(payload=payload), mock.patch.object(semantic, "qpost", return_value={
                    "result": {"points": [{"id": 1, "score": 0.75, "payload": payload}]}}):
                result = semantic.search("synthetic_asn1_chunks", [0.1])
            self.assertEqual(result[0]["text_head"], preview)
            self.assertEqual(result[0]["ieKind"], ie_kind)
            self.assertEqual(result[0]["pointId"], 1)
            self.assertEqual(result[0]["chunkId"], payload.get("chunkId"))
            self.assertEqual(result[0]["score"], 0.75)
        with mock.patch.object(semantic, "qpost", return_value={"result": {"points": [
                {"id": "synthetic-point", "score": 0.123456}]}}):
            result = semantic.search("synthetic_chunks", [0.1])
        self.assertEqual(result[0]["pointId"], "synthetic-point")
        self.assertEqual(result[0]["score"], 0.1235)
        self.assertIsNone(result[0]["chunkId"])
        self.assertEqual(result[0]["text_head"], "")
        self.network.assert_not_called()

    def test_non_object_payload_fails_in_both_callers(self):
        for payload in (None, [], "not an object", 17):
            for name, module in self.modules.items():
                with self.subTest(caller=name, payload=payload), \
                     mock.patch.object(module, "qpost", return_value={"result": {"points": [
                         {"id": 1, "score": 0.75, "payload": payload}]}}), \
                     self.assertRaisesRegex(ValueError, "payload"):
                    if name == "board_fetch_chunks":
                        module.fetch_one("synthetic_chunks", "synthetic-id")
                    else:
                        module.search("synthetic_chunks", [0.1])
        self.network.assert_not_called()

    def test_both_clis_preserve_previous_output_when_publication_fails(self):
        from common import atomic_io
        with tempfile.TemporaryDirectory(prefix="spectra-board-output-") as td:
            root = Path(td)
            source = root / "input.json"
            source.write_text("[]")
            output = root / "output.json"
            for name, module in self.modules.items():
                output.write_bytes(b'{"previous":true}\n')
                args = [name, "--spec" if name == "board_fetch_chunks" else "--probes",
                        str(source), "--out", str(output)]
                with self.subTest(caller=name), mock.patch.object(sys, "argv", args), \
                        contextlib.redirect_stderr(io.StringIO()), \
                        mock.patch.object(module, "load_env", create=True), \
                        mock.patch.object(module, "run_probes", return_value=[], create=True), \
                        mock.patch.object(atomic_io.os, "fsync", side_effect=OSError("synthetic failure")), \
                        self.assertRaises(OSError):
                    module.main()
                self.assertEqual(output.read_bytes(), b'{"previous":true}\n')
                self.assertEqual(set(root.iterdir()), {source, output})


if __name__ == "__main__":
    unittest.main(verbosity=2)
