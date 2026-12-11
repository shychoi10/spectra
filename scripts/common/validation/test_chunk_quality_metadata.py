"""Offline token-metadata repair tests using temporary receipts and a fake client."""
import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import qdrant_client
import validate_chunk_quality as quality


class MetadataRepairTests(unittest.TestCase):
    def client(self, payload):
        client = Mock()
        client.count.return_value = SimpleNamespace(count=1)
        client.scroll.return_value = ([SimpleNamespace(id=7, payload=copy.deepcopy(payload))], None)
        client.retrieve.side_effect = lambda *a, **kw: [SimpleNamespace(id=7, payload=copy.deepcopy(payload))]
        client.set_payload.side_effect = lambda *a, payload: None
        return client

    def test_dry_run_uses_nonblank_content_and_closes_client(self):
        client = self.client({'text': ' ', 'content': 'actual body', 'tokenCount': 0})
        with patch.object(qdrant_client, 'QdrantClient', return_value=client), \
                patch.object(quality, 'count_tokens', side_effect=len) as tokenize:
            report = quality.repair_zero_token_counts('ran1_ts_sections')
        self.assertEqual(report['changes'], 1)
        tokenize.assert_called_once_with('actual body')
        client.set_payload.assert_not_called()
        client.close.assert_called_once()

    def test_malformed_body_closes_client_without_writing(self):
        client = self.client({'text': ['invalid'], 'tokenCount': 0})
        with patch.object(qdrant_client, 'QdrantClient', return_value=client):
            with self.assertRaises((ValueError, RuntimeError)):
                quality.repair_zero_token_counts('ran1_ts_sections')
        client.close.assert_called_once()
        client.set_payload.assert_not_called()

    def test_apply_creates_durable_preimage_before_metadata_write(self):
        original = {'text': 'actual body', 'tokenCount': 0, 'chunkId': 'keep'}
        payload = copy.deepcopy(original)
        client = self.client(payload)
        client.retrieve.side_effect = lambda *a, **kw: [SimpleNamespace(id=7, payload=copy.deepcopy(payload))]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def mutate(*args, payload: dict, points, **kwargs):
                journals = list(root.rglob('points.json'))
                self.assertEqual(len(journals), 1)
                self.assertEqual(json.loads(journals[0].read_text())[0]['before'], original)
                updated = dict(original, **payload)
                client.retrieve.side_effect = lambda *a, **kw: [SimpleNamespace(id=7, payload=copy.deepcopy(updated))]
            client.set_payload.side_effect = mutate
            with patch.object(qdrant_client, 'QdrantClient', return_value=client), \
                    patch.object(quality, 'PROJECT_ROOT', root), \
                    patch.object(quality, 'count_tokens', return_value=3):
                result = quality.repair_zero_token_counts('ran1_ts_sections', apply=True)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(result['changes'], 1)
        client.close.assert_called_once()

    def test_repeated_scroll_offset_is_rejected_and_client_closed(self):
        client = self.client({'text': 'body', 'tokenCount': 0})
        client.scroll.return_value = ([], 7)
        client.scroll.side_effect = [( [], 7), ([], 7), RuntimeError('unbounded scroll')]
        with patch.object(qdrant_client, 'QdrantClient', return_value=client):
            with self.assertRaisesRegex(ValueError, 'offset'):
                quality.repair_zero_token_counts('ran1_ts_sections')
        self.assertEqual(client.scroll.call_count, 2)
        client.close.assert_called_once()


class CollectionScanContractTests(unittest.TestCase):
    """Run the actual 5WG validation routes with a synthetic REST transport."""

    @staticmethod
    def point(identity, text="synthetic body"):
        return {"id": identity, "payload": {"chunkId": str(identity), "text": text}}

    @staticmethod
    def page(points, offset=None):
        return {"result": {"points": points, "next_page_offset": offset}}

    def run_route(self, wg, counts, pages):
        count_values, page_values = iter(counts), iter(pages)
        requests_seen = []
        main_collection = quality.axis.qdrant_collections(wg)["ts_sections"]

        def post(url, *, json, timeout):
            self.assertEqual(timeout, 120)
            self.assertIn(f"/collections/{main_collection}/points/", url)
            requests_seen.append((url, dict(json)))
            if url.endswith("/count"):
                self.assertEqual(json, {"exact": True})
                value = next(count_values)
                body = {"result": {"count": value}}
            else:
                self.assertTrue(url.endswith("/scroll"))
                self.assertFalse(json["with_vector"])
                body = next(page_values)
            if isinstance(body, Exception):
                raise body
            return Mock(status_code=200, json=Mock(return_value=body))

        with patch.object(quality.requests, "post", side_effect=post), \
                patch.object(quality, "collection_exists", side_effect=lambda name: name == main_collection), \
                patch.object(quality, "validate_chunk_size", return_value={
                    "pass": True, "maxToken": 2, "violations": []}) as measure, \
                contextlib.redirect_stdout(io.StringIO()):
            result = quality.validate_wg(wg, hard_max=100, report_only=False)
        return result, measure, requests_seen

    def test_all_workgroups_read_full_population_across_empty_middle_page(self):
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg):
                points = [self.point(1), self.point(2)]
                result, measure, calls = self.run_route(wg, [2, 2], [
                    self.page(points[:1], 10), self.page([], 20), self.page(points[1:])])
                self.assertTrue(result["pass"])
                measure.assert_called_once_with([p["payload"] for p in points], hard_max=100)
                self.assertEqual(sum(url.endswith("/count") for url, _ in calls), 2)
                self.assertEqual([body.get("offset") for url, body in calls if url.endswith("/scroll")],
                                 [None, 10, 20])

    def test_all_workgroups_reject_incomplete_duplicate_or_changed_population_before_tokenization(self):
        scenarios = {
            "early_end": ([2, 2], [self.page([self.point(1)])]),
            "count_changed": ([1, 2], [self.page([self.point(1)])]),
            "duplicate_in_page": ([2], [self.page([self.point(1), self.point(1)])]),
            "duplicate_across_pages": ([2], [self.page([self.point(1)], 10), self.page([self.point(1)])]),
            "offset_loop": ([2], [self.page([], 10), self.page([], 10)]),
            "excess_population": ([1], [self.page([self.point(1), self.point(2)])]),
            "missing_terminal_offset": ([1], [{"result": {"points": [self.point(1)]}}]),
            "invalid_result": ([1], [{"result": []}]),
            "invalid_points": ([1], [self.page({})]),
            "missing_id": ([1], [self.page([{"payload": {"text": "body"}}])]),
            "invalid_payload": ([1], [self.page([{"id": 1, "payload": []}])]),
            "boolean_id": ([1], [self.page([self.point(True)])]),
            "blank_id": ([1], [self.page([self.point(" ")])]),
            "unhashable_id": ([1], [self.page([self.point([])])]),
            "boolean_offset": ([1], [self.page([], True)]),
            "invalid_count": ([True], []),
            "negative_count": ([-1], []),
        }
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            for case, (counts, pages) in scenarios.items():
                with self.subTest(wg=wg, case=case):
                    result, measure, _ = self.run_route(wg, counts, pages)
                    self.assertFalse(result["pass"])
                    self.assertEqual(result["reason"], "scroll_error")
                    measure.assert_not_called()

    def test_all_workgroups_keep_empty_collection_distinct_from_a_successful_quality_check(self):
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg):
                result, measure, _ = self.run_route(wg, [0, 0], [self.page([])])
                self.assertFalse(result["pass"])
                self.assertEqual(result["reason"], "no_chunks")
                measure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
