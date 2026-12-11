#!/usr/bin/env python3
"""Keep fetched TS/TR source identity consistent with semantic search, offline."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock


class BoardFetchChunkIdentityTests(unittest.TestCase):
    def setUp(self):
        self.network = mock.patch("urllib.request.urlopen", side_effect=AssertionError("offline test"))
        self.network.start()
        self.addCleanup(self.network.stop)
        spec = importlib.util.spec_from_file_location(
            "spectra_board_fetch_identity_test", Path(__file__).with_name("board_fetch_chunks.py"))
        self.fetch = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(self.fetch)

    def fetched(self, collection, payload):
        with mock.patch.object(self.fetch, "qpost", return_value={"result": {
                "points": [{"payload": payload}]}}):
            return self.fetch.fetch_one(collection, "synthetic-chunk")

    def test_assets_are_opt_in_and_receive_full_original_payload(self):
        payload = {"chunkId": "synthetic-chunk", "tdocNumber": "R1-000001",
                   "meetingId": "RAN1#120", "content": "Full source body"}
        response = {"result": {"points": [{"payload": payload}]}}
        assets = {"scope": "document", "state": "unresolved", "files": []}
        with mock.patch.object(self.fetch, "qpost", return_value=response), \
                mock.patch("common.document_assets.resolve_document_assets", return_value=assets) as resolver:
            plain = self.fetch.fetch_one("ran1_tdoc_chunks", "synthetic-chunk")
            resolver.assert_not_called()
            self.assertNotIn("document_assets", plain)
            enriched = self.fetch.fetch_one("ran1_tdoc_chunks", "synthetic-chunk", include_assets=True)
        resolver.assert_called_once_with(self.fetch.PROJECT_ROOT, "ran1_tdoc_chunks", payload)
        self.assertEqual(enriched["document_assets"], assets)
        self.assertEqual(enriched["text"], plain["text"])

    def test_asset_lookup_does_not_run_for_a_missing_chunk(self):
        with mock.patch.object(self.fetch, "qpost", return_value={"result": {"points": []}}), \
                mock.patch("common.document_assets.resolve_document_assets") as resolver:
            self.assertIsNone(self.fetch.fetch_one("ran1_tdoc_chunks", "missing", include_assets=True))
        resolver.assert_not_called()

    def test_collection_selects_identity_when_both_spec_keys_are_present(self):
        payload = {"chunkId": "synthetic-chunk", "specNumber": "38.211", "trNumber": "38.900",
                   "text": "Full source body"}
        for collection, expected in (("ran1_ts_sections", "38.211"),
                                     ("ran1_tr_sections", "38.900"),
                                     ("ran1_trial_ts_sections", "38.211"),
                                     ("ran1_trial_tr_sections", "38.900")):
            with self.subTest(collection=collection):
                self.assertEqual(self.fetched(collection, payload)["spec"], expected)

    def test_payload_formatter_is_pure_and_shared_with_fetch(self):
        payload = {"chunkId": "synthetic-chunk", "trNumber": "38.900", "content": "full\nbody",
                   "specReleases": ["Rel-18"], "isLatest": False}
        with mock.patch.object(self.fetch, "qpost", side_effect=AssertionError("formatter must not query")):
            projected = self.fetch.chunk_from_payload("ran1_tr_sections", payload)
        self.assertEqual(projected["spec"], "38.900")
        self.assertEqual(projected["text"], "full\nbody")
        self.assertEqual(projected, self.fetched("ran1_tr_sections", payload))

    def test_native_ts_and_tr_payloads_preserve_full_body_and_release(self):
        text = "Source line\n" * 100
        for collection, identity in (("ran1_ts_sections", {"specNumber": "38.211"}),
                                     ("ran1_tr_sections", {"trNumber": "38.900"})):
            with self.subTest(collection=collection):
                payload = {"chunkId": "synthetic-chunk", "sectionNumber": "5",
                           "sectionTitle": "Source heading", "release": "Rel-18", "text": text,
                           **identity}
                result = self.fetched(collection, payload)
                self.assertEqual(result, {
                    "collection": collection, "chunkId": "synthetic-chunk",
                    "spec": next(iter(identity.values())), "section": "5",
                    "sectionTitle": "Source heading", "release": "Rel-18",
                    "text": text, "char_len": len(text)})

    def test_wrong_family_key_does_not_fill_missing_source_identity(self):
        for collection, payload in (("ran1_tr_sections", {"specNumber": "38.211"}),
                                    ("ran1_ts_sections", {"trNumber": "38.900"})):
            with self.subTest(collection=collection):
                self.assertIsNone(self.fetched(collection, payload)["spec"])

    def test_optional_source_metadata_is_preserved_including_false_flags(self):
        for collection in ("ran1_ts_sections", "ran1_tr_sections"):
            for is_latest, release_aware in ((False, True), (True, False)):
                with self.subTest(collection=collection, isLatest=is_latest):
                    metadata = {"specReleases": ["Rel-16", "Rel-18"], "isLatest": is_latest,
                                "releaseAware": release_aware, "sourceFile": "local/source.docx"}
                    result = self.fetched(collection, {"text": "body", **metadata})
                    for key, value in metadata.items():
                        self.assertEqual(result[key], value)

    def test_missing_optional_source_metadata_is_not_inferred(self):
        for collection in ("ran1_ts_sections", "ran1_tr_sections"):
            with self.subTest(collection=collection):
                result = self.fetched(collection, {"text": "body", "release": "Rel-18"})
                self.assertTrue({"specReleases", "isLatest", "releaseAware", "sourceFile"}.isdisjoint(result))

    def test_empty_result_stays_a_miss_for_both_materials(self):
        for collection in ("ran1_ts_sections", "ran1_tr_sections"):
            with self.subTest(collection=collection), mock.patch.object(
                    self.fetch, "qpost", return_value={"result": {"points": []}}):
                self.assertIsNone(self.fetch.fetch_one(collection, "synthetic-chunk"))

    def test_query_errors_and_invalid_payloads_remain_errors_for_both_materials(self):
        for collection in ("ran1_ts_sections", "ran1_tr_sections"):
            error = TimeoutError("synthetic query failure")
            with self.subTest(collection=collection, failure="query"), mock.patch.object(
                    self.fetch, "qpost", side_effect=error), self.assertRaises(TimeoutError) as caught:
                self.fetch.fetch_one(collection, "synthetic-chunk")
            self.assertIs(caught.exception, error)
            with self.subTest(collection=collection, failure="payload"), self.assertRaises(ValueError):
                self.fetched(collection, ["metadata is not a payload object"])


if __name__ == "__main__":
    unittest.main()
