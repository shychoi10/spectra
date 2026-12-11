#!/usr/bin/env python3
"""Transfer integrity tests with in-memory responses and a small local TLS fixture.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: valid payload → changed range/journal → safe refusal.
LLM calls: 0. External network access: 0; one local HTTPS server fixture.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import errno
import hashlib
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

SPEC = importlib.util.spec_from_file_location("bounded_download", Path(__file__).with_name("bounded_download.py"))
bounded = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bounded)
import resource_budget


class BoundedTransferTests(unittest.TestCase):
    payload = b"a" * 65536 + b"b" * 65536 + b"tail"

    def test_interrupted_chunks_resume_only_after_rehash(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            digest = hashlib.sha256(self.payload).hexdigest()
            calls = []
            def fake_fetch(url, start, end, total):
                calls.append(start)
                return self.payload[start:end + 1]
            with patch.object(bounded, "fetch_chunk", side_effect=fake_fetch):
                report = bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload), digest, chunk_bytes=65536)
                self.assertEqual(report["state"], "bounded_download_verified")
                calls.clear()
                bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload), digest, chunk_bytes=65536)
                self.assertEqual(calls, [])
                output.write_bytes(b"x" + self.payload[1:])
                with self.assertRaisesRegex(ValueError, "resume_chunk_hash"):
                    bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload), digest, chunk_bytes=65536)

    def test_wrong_final_content_is_preserved_and_refused(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(bounded, "fetch_chunk", return_value=b"wrong"):
            output = Path(temporary) / "payload"
            with self.assertRaisesRegex(ValueError, "complete_range_payload_hash"):
                bounded.download_ranges("https://example.invalid/pinned", output, 5, hashlib.sha256(b"right").hexdigest())
            self.assertEqual(output.read_bytes(), b"wrong")

    def test_changed_size_or_url_cannot_reuse_journal(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            digest = hashlib.sha256(self.payload).hexdigest()
            with patch.object(bounded, "fetch_chunk", side_effect=lambda url, start, end, total: self.payload[start:end + 1]):
                bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload), digest, chunk_bytes=65536)
            for url, size in (("https://example.invalid/changed", len(self.payload)), ("https://example.invalid/pinned", 5)):
                with self.assertRaisesRegex(ValueError, "resume_contract_mismatch"):
                    bounded.download_ranges(url, output, size, digest, chunk_bytes=65536)

    def test_unjournalled_partial_and_insecure_url_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            output.write_bytes(b"keep")
            with self.assertRaisesRegex(ValueError, "unjournalled"):
                bounded.download_ranges("https://example.invalid/pinned", output, 4, hashlib.sha256(b"keep").hexdigest())
            for url in ("http://example.invalid/file", "https://user:secret" + chr(64) + "example.invalid/file"):
                with self.assertRaisesRegex(ValueError, "verified_public_https"):
                    bounded.download_ranges(url, output, 4, hashlib.sha256(b"keep").hexdigest())

    def test_seeded_prefix_still_requires_complete_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            seed, output = root / "seed", root / "payload"
            seed.write_bytes(self.payload[:65536])
            with patch.object(bounded, "fetch_chunk", side_effect=lambda url, start, end, total: self.payload[start:end + 1]):
                result = bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload), hashlib.sha256(self.payload).hexdigest(), chunk_bytes=65536, seed_prefix=seed)
            self.assertEqual(result["resumed_chunks"], 1)
            self.assertEqual(output.read_bytes(), self.payload)

    def test_server_must_return_exact_partial_extent_and_length(self):
        class Response:
            def __init__(self, status, extent, payload):
                self.status_code, self.headers, self.payload = status, {"Content-Range": extent}, payload
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def iter_content(self, block_size):
                yield self.payload
        for status, extent, payload, error in ((200, "bytes 0-3/4", b"data", "range_status_200"),
                                               (206, "bytes 1-4/5", b"data", "range_response_extent_mismatch"),
                                               (206, "bytes 0-3/4", b"shorter", "range_response_too_large"),
                                               (206, "bytes 0-3/4", b"bad", "retries_exhausted:range_response_truncated")):
            fake = SimpleNamespace(get=lambda *args, **kwargs: Response(status, extent, payload), RequestException=RuntimeError)
            with patch.dict("sys.modules", {"requests": fake}), self.assertRaisesRegex(ValueError, error):
                bounded.fetch_chunk("https://example.invalid/pinned", 0, 3, 4, retries=1)

    def test_permanent_status_and_range_contract_fail_without_retries(self):
        class Response:
            def __init__(self, status):
                self.status_code = status
                self.headers = {"Content-Range": "bytes 0-3/4"}
            def __enter__(self): return self
            def __exit__(self, *args): return False
        for status in (200, 401, 403, 404, 416):
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)
            with self.subTest(status=status), patch.dict("sys.modules", {"requests": fake}), \
                 patch.object(fake, "get", return_value=Response(status)) as get, \
                 patch.object(bounded.time, "sleep") as sleep:
                with self.assertRaisesRegex(ValueError, "range_status_" + str(status)):
                    bounded.fetch_chunk("https://example.invalid/pinned", 0, 3, 4)
                get.assert_called_once()
                sleep.assert_not_called()

    def test_transient_status_retries_then_accepts_the_exact_range(self):
        class Response:
            def __init__(self, status):
                self.status_code = status
                self.headers = {"Content-Range": "bytes 0-3/4"}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def iter_content(self, block_size): yield b"data"
        for status in (429, 500, 502, 503, 504):
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)
            with self.subTest(status=status), patch.dict("sys.modules", {"requests": fake}), \
                 patch.object(fake, "get", side_effect=[Response(status), Response(206)]) as get, \
                 patch.object(bounded.time, "sleep") as sleep:
                self.assertEqual(bounded.fetch_chunk("https://example.invalid/pinned", 0, 3, 4), b"data")
                self.assertEqual(get.call_count, 2)
                sleep.assert_called_once_with(1)

    def test_two_writers_share_one_verified_transfer(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            entered, release, calls = threading.Event(), threading.Event(), []
            def fetch(url, start, end, total):
                calls.append(start)
                entered.set()
                self.assertTrue(release.wait(5))
                return self.payload[start:end + 1]
            def transfer():
                return bounded.download_ranges("https://example.invalid/pinned", output,
                       len(self.payload), hashlib.sha256(self.payload).hexdigest(), chunk_bytes=65536)
            with patch.object(bounded, "fetch_chunk", side_effect=fetch), ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(transfer)
                self.assertTrue(entered.wait(5))
                second = pool.submit(transfer)
                time.sleep(0.1)
                release.set()
                reports = [first.result(), second.result()]
            self.assertEqual(len(calls), 3)
            self.assertEqual(sorted(row["resumed_chunks"] for row in reports), [0, 3])
            self.assertEqual(output.read_bytes(), self.payload)

    def test_file_changed_during_hash_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "payload"
            path.write_bytes(self.payload)
            before = path.stat()
            after = SimpleNamespace(st_size=before.st_size, st_mtime_ns=before.st_mtime_ns + 1, st_ino=before.st_ino)
            with patch.object(Path, "stat", side_effect=[before, after]), self.assertRaisesRegex(ValueError, "changed_during_hash"):
                bounded.content_hash(path, hashlib.sha256(self.payload).hexdigest())

    def test_malformed_journal_is_refused_before_payload_changes_or_network(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            output.write_bytes(b"keep")
            url = "https://example.invalid/pinned"
            digest = hashlib.sha256(b"keep").hexdigest()
            contract = {"size": 4, "expected_hash": digest, "chunk_bytes": 65536,
                        "source_url_sha256": hashlib.sha256(url.encode()).hexdigest()}
            journal = output.with_name("payload.ranges.json")
            for state, error in (([], "schema"), ({**contract, "completed": []}, "schema"),
                                 ({**contract, "completed": {"00": digest}}, "index"),
                                 ({**contract, "completed": {"0": None}}, "chunk_hash")):
                with self.subTest(state=state), patch.object(bounded, "fetch_chunk") as fetch:
                    journal.write_text(json.dumps(state))
                    with self.assertRaisesRegex(ValueError, "range_journal_" + error):
                        bounded.download_ranges(url, output, 4, digest, chunk_bytes=65536)
                    fetch.assert_not_called()
                    self.assertEqual(output.read_bytes(), b"keep")

    def test_transfer_queue_stays_within_connection_limit(self):
        payload = b"chunk" * 65536
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            original_wait = bounded.wait
            queued = []
            def inspect_wait(futures, **kwargs):
                queued.append(len(futures))
                return original_wait(futures, **kwargs)
            with patch.object(bounded, "wait", side_effect=inspect_wait), \
                 patch.object(bounded, "fetch_chunk", side_effect=lambda url, start, end, total: payload[start:end + 1]):
                bounded.download_ranges("https://example.invalid/pinned", output, len(payload),
                                        hashlib.sha256(payload).hexdigest(), chunk_bytes=65536, connections=2)
            self.assertTrue(queued)
            self.assertLessEqual(max(queued), 2)
            self.assertEqual(output.read_bytes(), payload)

    def test_low_space_stops_before_payload_or_network_and_preserves_other_files(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(resource_budget.shutil, "disk_usage", return_value=SimpleNamespace(free=0)), \
             patch.object(bounded, "fetch_chunk") as fetch:
            root = Path(temporary)
            output, other = root / "payload", root / "other-model"
            other.write_bytes(b"keep")
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                        hashlib.sha256(self.payload).hexdigest(), chunk_bytes=65536)
            fetch.assert_not_called()
            self.assertFalse(output.exists())
            self.assertFalse(output.with_name("payload.ranges.json").exists())
            self.assertEqual(other.read_bytes(), b"keep")

    def test_space_loss_between_batches_preserves_verified_checkpoint_for_resume(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            digest = hashlib.sha256(self.payload).hexdigest()
            original_check, checks = bounded.DiskBudget.check, []
            def check(budget, requests):
                checks.append(1)
                if len(checks) == 4:
                    raise resource_budget.ResourceBudgetError("disk_budget_blocked", {"state": "blocked"})
                return original_check(budget, requests)
            fetch = lambda url, start, end, total: self.payload[start:end + 1]
            with patch.object(bounded, "fetch_chunk", side_effect=fetch), \
                 patch.object(bounded.DiskBudget, "check", new=check):
                with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                    bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                            digest, connections=1, chunk_bytes=65536)
            journal = output.with_name("payload.ranges.json")
            self.assertEqual(list(json.loads(journal.read_text())["completed"]), ["0"])
            with patch.object(bounded, "fetch_chunk", side_effect=fetch) as network:
                report = bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                                 digest, connections=1, chunk_bytes=65536)
            self.assertEqual(report["resumed_chunks"], 1)
            self.assertEqual(network.call_count, 2)
            self.assertEqual(output.read_bytes(), self.payload)

    def test_enospc_keeps_old_journal_and_payload_then_resumes(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            other = Path(temporary) / "other-data"
            other.write_bytes(b"keep")
            digest = hashlib.sha256(self.payload).hexdigest()
            original_save, saves = bounded.save_journal, []
            def save(path, state):
                saves.append(1)
                if len(saves) == 3:
                    raise OSError(errno.ENOSPC, "synthetic disk full")
                original_save(path, state)
            fetch = lambda url, start, end, total: self.payload[start:end + 1]
            with patch.object(bounded, "fetch_chunk", side_effect=fetch), \
                 patch.object(bounded, "save_journal", side_effect=save):
                with self.assertRaises(OSError) as raised:
                    bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                            digest, connections=1, chunk_bytes=65536)
                self.assertEqual(raised.exception.errno, errno.ENOSPC)
            journal = output.with_name("payload.ranges.json")
            self.assertEqual(list(json.loads(journal.read_text())["completed"]), ["0"])
            self.assertEqual(output.read_bytes()[:65536], self.payload[:65536])
            self.assertEqual(other.read_bytes(), b"keep")
            with patch.object(bounded, "fetch_chunk", side_effect=fetch):
                report = bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                                 digest, connections=1, chunk_bytes=65536)
            self.assertEqual(report["resumed_chunks"], 1)
            self.assertEqual(output.read_bytes(), self.payload)
            self.assertEqual(other.read_bytes(), b"keep")

    def test_sparse_resume_accounts_for_unallocated_payload_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "payload"
            digest = hashlib.sha256(self.payload).hexdigest()
            with output.open("wb") as stream:
                stream.truncate(len(self.payload))
            state = {"size": len(self.payload), "expected_hash": digest, "chunk_bytes": 65536,
                     "source_url_sha256": hashlib.sha256(b"https://example.invalid/pinned").hexdigest(),
                     "completed": {}}
            output.with_name("payload.ranges.json").write_text(json.dumps(state))
            with patch.object(resource_budget.shutil, "disk_usage", return_value=SimpleNamespace(free=65536)), \
                 patch.object(bounded, "fetch_chunk") as fetch:
                with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                    bounded.download_ranges("https://example.invalid/pinned", output, len(self.payload),
                                            digest, chunk_bytes=65536)
                fetch.assert_not_called()
            self.assertEqual(output.stat().st_size, len(self.payload))
            self.assertEqual(json.loads(output.with_name("payload.ranges.json").read_text())["completed"], {})


class ProxyTransferTests(unittest.TestCase):
    """A proxy may ignore Range; size, hash and resource checks still apply."""

    url = "https://example.invalid/pinned.whl"
    payload = b"verified-wheel-payload"

    class Response:
        def __init__(self, payload, *, status=200, headers=None):
            self.status_code = status
            self.headers = {"Content-Length": str(len(payload)), **(headers or {})}
            self.payload = payload

        def __enter__(self): return self
        def __exit__(self, *args): return False

        def iter_content(self, block_size):
            for start in range(0, len(self.payload), block_size):
                yield self.payload[start:start + block_size]

    def transfer(self, output, *, transfer_mode="auto", payload=None, **kwargs):
        payload = self.payload if payload is None else payload
        return bounded.download_verified(self.url, output, len(payload),
            hashlib.sha256(payload).hexdigest(), transfer_mode=transfer_mode,
            connections=1, chunk_bytes=65536, **kwargs)

    def checkpoint(self, root):
        """Create a matching, verified first chunk and an incomplete second chunk."""
        output = root / "payload"
        payload = b"a" * 65536 + b"remaining"
        original = payload[:65536] + b"\0" * (len(payload) - 65536)
        output.write_bytes(original)
        journal = output.with_name("payload.ranges.json")
        journal.write_text(json.dumps({"size": len(payload),
            "expected_hash": hashlib.sha256(payload).hexdigest(), "chunk_bytes": 65536,
            "source_url_sha256": hashlib.sha256(self.url.encode()).hexdigest(),
            "completed": {"0": hashlib.sha256(payload[:65536]).hexdigest()}}))
        return output, journal, payload

    def test_auto_switches_only_ignored_range_to_verified_full_request(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict("sys.modules", {"requests": fake}), \
             patch.object(fake, "get", side_effect=lambda *args, **kwargs: self.Response(self.payload)) as get:
            output = Path(temporary) / "payload"
            report = self.transfer(output)
            self.assertEqual(output.read_bytes(), self.payload)
            self.assertEqual(report["transfer_mode"], "full")
            self.assertEqual(get.call_count, 2)
            self.assertIn("Range", get.call_args_list[0].kwargs["headers"])
            self.assertNotIn("Range", get.call_args_list[1].kwargs["headers"])
            for call in get.call_args_list:
                self.assertIs(call.kwargs["stream"], True)
                self.assertIsNot(call.kwargs.get("verify"), False)

    def test_explicit_range_refuses_http_200_without_full_request(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict("sys.modules", {"requests": fake}), \
             patch.object(fake, "get", return_value=self.Response(self.payload)) as get:
            with self.assertRaises(bounded.RangeNotSupportedError):
                self.transfer(Path(temporary) / "payload", transfer_mode="range")
            get.assert_called_once()

    def test_auto_does_not_hide_authentication_or_invalid_partial_extent(self):
        for status, headers in ((401, {}), (403, {}), (404, {}),
                                (206, {"Content-Range": "bytes 1-2/99"})):
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)
            with self.subTest(status=status), tempfile.TemporaryDirectory() as temporary, \
                 patch.dict("sys.modules", {"requests": fake}), \
                 patch.object(fake, "get", return_value=self.Response(self.payload, status=status, headers=headers)) as get:
                with self.assertRaises(ValueError) as raised:
                    self.transfer(Path(temporary) / "payload")
                self.assertNotIsInstance(raised.exception, bounded.RangeNotSupportedError)
                get.assert_called_once()
                self.assertIn("Range", get.call_args.kwargs["headers"])

    def test_full_hash_failure_preserves_verified_range_checkpoint(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}):
            root = Path(temporary)
            output, journal, payload = self.checkpoint(root)
            before = output.read_bytes(), journal.read_bytes()
            unrelated = root / "other-wheel"
            unrelated.write_bytes(b"keep")
            wrong = b"x" + payload[1:]
            with patch.object(fake, "get", return_value=self.Response(wrong)) as get:
                with self.assertRaises(ValueError):
                    self.transfer(output, transfer_mode="full", payload=payload)
            self.assertEqual((output.read_bytes(), journal.read_bytes()), before)
            self.assertEqual(unrelated.read_bytes(), b"keep")
            self.assertNotIn("Range", get.call_args.kwargs["headers"])
            self.assertLessEqual({path.name for path in root.iterdir()},
                {"payload", "payload.ranges.json", "payload.download.lock", "other-wheel"})

    def test_full_completion_is_rehashed_and_reused_before_caller_publication(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}):
            output = Path(temporary) / "wheel.ranges.incomplete"
            with patch.object(fake, "get", return_value=self.Response(self.payload)) as get:
                self.transfer(output, transfer_mode="full")
                get.assert_called_once()
            before = output.read_bytes(), output.with_name(output.name + ".ranges.json").read_bytes()
            with patch.object(fake, "get") as get:
                report = self.transfer(output, transfer_mode="full")
                get.assert_not_called()
            self.assertEqual(report["transfer_mode"], "full")
            self.assertEqual((output.read_bytes(), output.with_name(output.name + ".ranges.json").read_bytes()), before)
            # A same-size change must trigger a fresh verified full response.
            output.write_bytes(b"x" + self.payload[1:])
            with patch.object(fake, "get", return_value=self.Response(self.payload)) as get:
                self.transfer(output, transfer_mode="full")
                get.assert_called_once()
            self.assertEqual(output.read_bytes(), self.payload)

    def test_full_retries_transient_errors_and_cleans_only_its_temporary_files(self):
        for case in ("connection", "rate-limit", "exhausted"):
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary, \
                 patch.dict("sys.modules", {"requests": fake}), patch.object(bounded.time, "sleep") as sleep:
                root = Path(temporary)
                output, journal, payload = self.checkpoint(root)
                before = output.read_bytes(), journal.read_bytes()
                unrelated = root / "other-wheel"
                unrelated.write_bytes(b"keep")

                class InterruptedResponse(self.Response):
                    def iter_content(self, block_size):
                        yield payload[:65536]
                        raise RuntimeError("synthetic connection interruption")

                responses = ([InterruptedResponse(payload)] * 3 if case == "exhausted"
                             else [self.Response(b"", status=429), self.Response(payload)] if case == "rate-limit"
                             else [InterruptedResponse(payload), self.Response(payload)])
                with patch.object(fake, "get", side_effect=responses) as get:
                    if case == "exhausted":
                        with self.assertRaisesRegex(ValueError, "full_retries_exhausted"):
                            self.transfer(output, transfer_mode="full", payload=payload)
                        self.assertEqual((output.read_bytes(), journal.read_bytes()), before)
                    else:
                        self.transfer(output, transfer_mode="full", payload=payload)
                        self.assertEqual(output.read_bytes(), payload)
                    self.assertEqual(get.call_count, 3 if case == "exhausted" else 2)
                    self.assertTrue(all("Range" not in call.kwargs["headers"] for call in get.call_args_list))
                self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2] if case == "exhausted" else [1])
                self.assertEqual(unrelated.read_bytes(), b"keep")
                self.assertLessEqual({path.name for path in root.iterdir()},
                    {"payload", "payload.ranges.json", "payload.download.lock", "other-wheel"})

        with self.subTest(case="initial-journal-failure"), tempfile.TemporaryDirectory() as temporary, \
             patch.object(bounded, "save_journal", side_effect=OSError(errno.ENOSPC, "synthetic journal failure")):
            root = Path(temporary)
            output, unrelated = root / "payload", root / "other-wheel"
            unrelated.write_bytes(b"keep")
            with self.assertRaises(OSError):
                self.transfer(output, transfer_mode="full")
            self.assertFalse(output.exists())
            self.assertFalse(output.with_name("payload.ranges.json").exists())
            self.assertEqual(unrelated.read_bytes(), b"keep")

    def test_full_size_and_encoding_failures_preserve_checkpoint(self):
        for case in ("short", "long", "declared-size", "encoding"):
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary, \
                 patch.dict("sys.modules", {"requests": fake}), patch.object(bounded.time, "sleep"):
                root = Path(temporary)
                output, journal, payload = self.checkpoint(root)
                before = output.read_bytes(), journal.read_bytes()
                body = payload[:-1] if case == "short" else payload + b"x" if case == "long" else payload
                headers = {"Content-Length": str(len(payload) + 1 if case == "declared-size" else len(payload))}
                if case == "encoding":
                    headers["Content-Encoding"] = "gzip"
                with patch.object(fake, "get", side_effect=lambda *args, **kwargs: self.Response(body, headers=headers)):
                    with self.assertRaises(ValueError):
                        self.transfer(output, transfer_mode="full", payload=payload)
                self.assertEqual((output.read_bytes(), journal.read_bytes()), before)

    def test_full_rejects_different_range_contract_before_network(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}), \
             patch.object(fake, "get") as get:
            output, journal, payload = self.checkpoint(Path(temporary))
            before = output.read_bytes(), journal.read_bytes()
            with self.assertRaisesRegex(ValueError, "resume_contract_mismatch"):
                self.transfer(output, transfer_mode="full", payload=b"x" + payload[1:])
            get.assert_not_called()
            self.assertEqual((output.read_bytes(), journal.read_bytes()), before)

    def test_full_checks_free_space_before_network(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}), \
             patch.object(resource_budget.shutil, "disk_usage", return_value=SimpleNamespace(free=0)), \
             patch.object(fake, "get") as get:
            output = Path(temporary) / "payload"
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                self.transfer(output, transfer_mode="full")
            get.assert_not_called()
            self.assertFalse(output.exists())

    def test_full_checks_memory_before_network(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        refused = resource_budget.ResourceBudgetError("memory_budget_blocked", {"state": "blocked"})
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}), \
             patch.object(bounded, "require_memory", side_effect=refused), \
             patch.object(fake, "get") as get:
            output = Path(temporary) / "payload"
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "memory_budget_blocked"):
                self.transfer(output, transfer_mode="full")
            get.assert_not_called()
            self.assertFalse(output.exists())

    def test_full_checks_growth_budget_for_complete_new_copy(self):
        fake = SimpleNamespace(get=None, RequestException=RuntimeError)
        with tempfile.TemporaryDirectory() as temporary, patch.dict("sys.modules", {"requests": fake}), \
             patch.object(fake, "get") as get:
            output, journal, payload = self.checkpoint(Path(temporary))
            before = output.read_bytes(), journal.read_bytes()
            with self.assertRaises(resource_budget.ResourceBudgetError):
                self.transfer(output, transfer_mode="full", payload=payload,
                              maximum_new_bytes=len(payload) - 1)
            get.assert_not_called()
            self.assertEqual((output.read_bytes(), journal.read_bytes()), before)

    def test_auto_retains_valid_range_resume_and_records_actual_mode(self):
        with tempfile.TemporaryDirectory() as temporary:
            output, journal, payload = self.checkpoint(Path(temporary))
            with patch.object(bounded, "fetch_chunk", side_effect=lambda url, start, end, total: payload[start:end + 1]) as fetch:
                report = self.transfer(output, payload=payload)
                self.assertEqual(report["transfer_mode"], "range")
                self.assertEqual(report["resumed_chunks"], 1)
                self.assertEqual(fetch.call_count, 1)
            with patch.object(bounded, "fetch_chunk") as fetch:
                report = self.transfer(output, payload=payload)
                fetch.assert_not_called()
                self.assertEqual(report["transfer_mode"], "range")
                self.assertEqual(report["resumed_chunks"], 2)
            self.assertEqual(output.read_bytes(), payload)

    def test_auto_fallback_keeps_initial_disk_allocation_budget(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "payload"
            unit = os.statvfs(root).f_frsize or os.statvfs(root).f_bsize
            chunk_bytes = max(65536, 4 * unit)
            payload = b"a" * (3 * chunk_bytes)
            digest = hashlib.sha256(payload).hexdigest()
            fake = SimpleNamespace(get=None, RequestException=RuntimeError)

            def free_space(path):
                used = sum(resource_budget.allocated_bytes(item) for item in root.iterdir() if item.is_file())
                return SimpleNamespace(free=1024 * 1024 * 1024 - used)

            def fetch(url, start, end, total):
                if start == 0:
                    return payload[start:end + 1]
                raise bounded.RangeNotSupportedError("range_status_200")

            with patch.dict("sys.modules", {"requests": fake}), \
                 patch.object(resource_budget.shutil, "disk_usage", side_effect=free_space), \
                 patch.object(bounded, "fetch_chunk", side_effect=fetch), \
                 patch.object(fake, "get", return_value=self.Response(payload)) as full_request:
                # This can fund one range payload and both journal versions,
                # but not a separate full copy alongside the completed chunk.
                with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                    bounded.download_verified(self.url, output, len(payload), digest,
                        transfer_mode="auto", connections=1, chunk_bytes=chunk_bytes,
                        maximum_new_bytes=len(payload) + 2 * unit)
                full_request.assert_not_called()
            state = json.loads(output.with_name("payload.ranges.json").read_text())
            self.assertEqual(list(state["completed"]), ["0"])
            self.assertEqual(output.read_bytes()[:chunk_bytes], payload[:chunk_bytes])


class LocalTlsProxyTransferTests(unittest.TestCase):
    """Exercise supported and ignored HTTPS ranges without external services."""

    @unittest.skipUnless(shutil.which("openssl"), "local TLS fixture needs openssl")
    def test_synthetic_wheel_supported_and_ignored_ranges_over_tls(self):
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("sample/__init__.py", "VALUE = 1\n")
            archive.writestr("sample-1.0.dist-info/WHEEL", "Wheel-Version: 1.0\nTag: py3-none-any\n")
        payload, observed = wheel.getvalue(), []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                requested = self.headers.get("Range")
                observed.append(requested)
                body = payload
                if self.path.startswith("/range/") and requested:
                    start, end = map(int, requested.removeprefix("bytes=").split("-"))
                    body = payload[start:end + 1]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{len(payload)}")
                else:
                    self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args): pass

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cert, key = root / "ca.pem", root / "key.pem"
            subprocess.run([shutil.which("openssl"), "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                environment = {"REQUESTS_CA_BUNDLE": str(cert),
                               "NO_PROXY": "localhost,127.0.0.1", "no_proxy": "localhost,127.0.0.1"}
                with patch.dict(os.environ, environment, clear=True):
                    extent = "bytes=0-" + str(len(payload) - 1)
                    for mode, route, actual_mode, expected_ranges in (
                            ("auto", "ignore", "full", [extent, None]),
                            ("full", "ignore", "full", [None]),
                            ("auto", "range", "range", [extent]),
                            ("range", "range", "range", [extent])):
                        observed.clear()
                        output = root / (mode + "-" + route + ".whl")
                        report = bounded.download_verified(
                            "https://127.0.0.1:" + str(server.server_port) + "/" + route + "/sample.whl",
                            output, len(payload), hashlib.sha256(payload).hexdigest(),
                            transfer_mode=mode, connections=1, chunk_bytes=65536)
                        self.assertEqual(output.read_bytes(), payload)
                        self.assertEqual(report["transfer_mode"], actual_mode)
                        self.assertIs(report["tls_verification_disabled"], False)
                        self.assertEqual(observed, expected_ranges)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
