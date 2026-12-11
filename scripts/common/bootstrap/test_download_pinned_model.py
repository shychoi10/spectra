#!/usr/bin/env python3
"""Pinned downloader refusal and cache tests without network access.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: mutated metadata/cache fixture → refusal → valid content proof.
LLM calls: 0. Network access: 0.
"""
from __future__ import annotations
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("download_pinned_model", Path(__file__).with_name("download_pinned_model.py"))
download = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(download)


class PinnedDownloaderTests(unittest.TestCase):
    def fixture_contract(self, root):
        payloads = {"weights.bin": b"fixture weights", "config.json": b"{}\n"}
        contracts = {"weights.bin": hashlib.sha256(payloads["weights.bin"]).hexdigest(),
                     "config.json": hashlib.sha1(b"blob 3\0" + payloads["config.json"]).hexdigest()}
        repository = root / ("models--" + download.BGE_M3_REPO.replace("/", "--"))
        return payloads, contracts, repository

    def test_revision_etag_and_size_are_all_required(self):
        valid = dict(commit_hash="a" * 40, etag='"' + "b" * 64 + '"', size=12)
        self.assertEqual(download.check_metadata(SimpleNamespace(**valid), "b" * 64, "a" * 40)["bytes"], 12)
        for key, value in (("commit_hash", "c" * 40), ("etag", "c" * 64), ("size", None), ("size", 0)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                download.check_metadata(SimpleNamespace(**{**valid, key: value}), "b" * 64, "a" * 40)

    def test_git_blob_hash_differs_from_plain_sha1(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "config.json"
            path.write_bytes(b"{}\n")
            expected = hashlib.sha1(b"blob 3\0{}\n").hexdigest()
            self.assertEqual(download.hash_file(path, expected), expected)
            self.assertNotEqual(expected, hashlib.sha1(path.read_bytes()).hexdigest())

    def test_symlink_escape_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "cache"
            root.mkdir()
            (root / "blobs").symlink_to(Path(temporary))
            with self.assertRaisesRegex(ValueError, "cache_path_escape"):
                download.safe_path(root, "blobs", "payload")

    def test_mutated_snapshot_is_preserved_and_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            blob, target = root / "blob", root / "snapshot" / "config.json"
            blob.write_bytes(b"correct")
            target.parent.mkdir()
            target.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "existing_snapshot_content_mismatch"):
                download.link_snapshot(blob, target, root, hashlib.sha256(b"correct").hexdigest())
            self.assertEqual(target.read_bytes(), b"changed")

    def test_snapshot_uses_relative_verified_blob_link(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            blob, target = root / "blob", root / "snapshot" / "config.json"
            blob.write_bytes(b"correct")
            download.link_snapshot(blob, target, root, hashlib.sha256(b"correct").hexdigest())
            self.assertTrue(target.is_symlink())
            self.assertEqual(target.read_bytes(), b"correct")

    def test_contract_rejects_path_traversal_and_bad_hashes(self):
        for name, digest in (("../payload", "a" * 64), ("/payload", "a" * 64), ("payload", "bad")):
            with self.assertRaises(ValueError):
                download.check_contract({name: digest})

    def test_signed_download_urls_are_redacted(self):
        self.assertNotIn("secret", download.sanitize_line("failed https://cdn.invalid/file?token=secret retry"))

    def test_receipt_replace_failure_preserves_previous_file_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / 'receipt.json'
            receipt.write_bytes(b'previous\n')
            with patch('sys.argv', ['download_pinned_model.py', '--execute', '--receipt', str(receipt)]), \
                    patch.object(download, 'download_model', return_value={'state': 'pinned_model_verified'}), \
                    patch.object(download.os, 'replace', side_effect=OSError('replace failed')), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(download.main(), 1)
            self.assertEqual(receipt.read_bytes(), b'previous\n')
            self.assertEqual(list(Path(temporary).iterdir()), [receipt])

    def test_receipt_symlink_preserves_target(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target, receipt = root / 'target.json', root / 'receipt.json'
            target.write_bytes(b'preserved\n')
            receipt.symlink_to(target)
            with patch('sys.argv', ['download_pinned_model.py', '--execute', '--receipt', str(receipt)]), \
                    patch.object(download, 'download_model', return_value={'state': 'pinned_model_verified'}), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(download.main(), 1)
            self.assertTrue(receipt.is_symlink())
            self.assertEqual(target.read_bytes(), b'preserved\n')

    def test_default_dry_run_does_not_import_network_libraries(self):
        output = io.StringIO()
        with patch("sys.argv", ["download_pinned_model.py"]), patch.object(download, "download_model", side_effect=AssertionError("network")), contextlib.redirect_stdout(output):
            self.assertEqual(download.main(), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "dry_run")

    def test_complete_pinned_snapshot_is_verified_without_network_library(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            payloads, contracts, repository = self.fixture_contract(cache)
            snapshot = repository / "snapshots" / download.BGE_M3_REVISION
            snapshot.mkdir(parents=True)
            for name, payload in payloads.items():
                (snapshot / name).write_bytes(payload)
            with patch.object(download, "BGE_M3_FILES", contracts), patch.dict(sys.modules, {"huggingface_hub": None}):
                report = download.download_model(cache)
            self.assertEqual(report["transport"], "verified-cache")
            self.assertFalse(report["network_required"])
            self.assertTrue(all(row["sha256"] for row in report["files"]))
            (snapshot / "weights.bin").write_bytes(b"changed")
            with patch.object(download, "BGE_M3_FILES", contracts), self.assertRaisesRegex(ValueError, "snapshot_size_or_hash"):
                download.download_model(cache)

    def test_contract_and_receipt_hashes_use_one_payload_read(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            payloads, contracts, repository = self.fixture_contract(cache)
            snapshot = repository / "snapshots" / download.BGE_M3_REVISION
            snapshot.mkdir(parents=True)
            for name, payload in payloads.items():
                (snapshot / name).write_bytes(payload)
            original_open, reads = Path.open, []
            def tracked_open(path, *args, **kwargs):
                if args and args[0] == "rb":
                    reads.append(path.name)
                return original_open(path, *args, **kwargs)
            with patch.object(download, "BGE_M3_FILES", contracts), \
                    patch.object(Path, "open", tracked_open):
                report = download.verified_snapshot(cache, transport="verified-cache", connections=None)
            self.assertCountEqual(reads, list(payloads))
            for row in report["files"]:
                self.assertEqual(row["sha256"], hashlib.sha256(payloads[row["path"]]).hexdigest())
                self.assertEqual(row["hash"], contracts[row["path"]])
                self.assertEqual(row["bytes"], len(payloads[row["path"]]))

    def test_alternate_preferred_weights_are_preserved_and_refused_without_network(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            payloads, contracts, repository = self.fixture_contract(cache)
            snapshot = repository / "snapshots" / download.BGE_M3_REVISION
            snapshot.mkdir(parents=True)
            for name, payload in payloads.items():
                (snapshot / name).write_bytes(payload)
            for name in ("model.safetensors", "pytorch_model.bin.index.json"):
                with self.subTest(name=name):
                    alternate = snapshot / name
                    alternate.write_bytes(b"alternate")
                    with patch.object(download, "BGE_M3_FILES", contracts), \
                         patch.dict(sys.modules, {"huggingface_hub": None}), \
                         self.assertRaisesRegex(ValueError, "unpinned_preferred_model_weights"):
                        download.download_model(cache)
                    self.assertEqual(alternate.read_bytes(), b"alternate")
                    alternate.unlink()

    def test_aria_uses_shared_process_cleanup_and_redacts_output(self):
        def stream(argv, callback):
            self.assertEqual(argv[0], "aria2c")
            callback("failed https://cdn.invalid/file?token=secret\n")
            return 1
        output = io.StringIO()
        with patch.object(download, "stream_command", side_effect=stream), \
             contextlib.redirect_stdout(output), self.assertRaisesRegex(ValueError, "aria2_download_failed"):
            download.aria_download("https://example.invalid/file", Path("payload"), "a" * 64, 2)
        self.assertNotIn("secret", output.getvalue())

    def test_automatic_aria_failure_cleans_completed_aria_under_blob_lock(self):
        held_locks = set()
        class Lock:
            def __init__(self, path, timeout):
                self.path = Path(path)
            def __enter__(self):
                self.path.touch()
                held_locks.add(self.path)
            def __exit__(self, *args):
                held_locks.remove(self.path)
                return False
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            payloads, contracts, repository = self.fixture_contract(cache)
            refs = repository / "refs"
            refs.mkdir(parents=True)
            (refs / "main").write_text("another-existing-revision")
            blobs = repository / "blobs"
            blobs.mkdir()
            unrelated = blobs / ("f" * 64 + ".incomplete")
            unrelated.write_bytes(b"another transfer")
            unrelated_control = unrelated.with_name(unrelated.name + ".aria2")
            unrelated_control.write_bytes(b"another control file")
            metadata = lambda url, timeout: SimpleNamespace(commit_hash=download.BGE_M3_REVISION,
                         etag=contracts[url], size=len(payloads[url]))
            hub = SimpleNamespace(get_hf_file_metadata=metadata, hf_hub_url=lambda repo, filename, revision: filename,
                                  snapshot_download=lambda *args, **kwargs: self.fail("unexpected HF fallback"))
            observed, aria_files, range_locks, cleaned = [], [], [], []
            def aria(url, path, expected, connections):
                path.write_bytes(b"preserve failed aria partial")
                control = path.with_name(path.name + ".aria2")
                control.write_bytes(b"preserve failed aria control")
                aria_files.extend([path, control])
                raise ValueError("aria2_download_failed_partial_preserved")
            def http(url, path, size, expected, *, transfer_mode, connections):
                self.assertEqual(transfer_mode, "auto")
                observed.append(path.name)
                range_lock = path.with_name(path.name + ".download.lock")
                range_lock.touch()
                range_locks.append(range_lock)
                path.write_bytes(payloads[url])
                path.with_name(path.name + ".ranges.json").write_text("consumed journal fixture")
                return {"transfer_mode": "full" if url == "weights.bin" else "range"}
            original_unlink = Path.unlink
            def unlink(path, *args, **kwargs):
                if path in aria_files:
                    digest = path.name.split(".", 1)[0]
                    self.assertIn(cache / ".locks" / repository.name / (digest + ".lock"), held_locks)
                    self.assertEqual(download.hash_file(blobs / digest, digest), digest)
                    name = next(name for name, expected in contracts.items() if expected == digest)
                    self.assertEqual((repository / "snapshots" / download.BGE_M3_REVISION / name).read_bytes(), payloads[name])
                    cleaned.append(path)
                return original_unlink(path, *args, **kwargs)
            modules = {"huggingface_hub": hub, "filelock": SimpleNamespace(FileLock=Lock)}
            with patch.object(download, "BGE_M3_FILES", contracts), patch.object(download.shutil, "which", return_value="aria2c"), patch.object(download, "aria_download", side_effect=aria), patch.object(download, "download_verified", side_effect=http), patch.dict(sys.modules, modules), patch.object(Path, "unlink", unlink):
                report = download.download_model(cache)
            self.assertEqual(report["transport"], "mixed")
            self.assertEqual(report["transports"], ["http-full", "http-range"])
            self.assertTrue(all(name.endswith(".ranges.incomplete") for name in observed))
            self.assertEqual((refs / "main").read_text(), "another-existing-revision")
            self.assertCountEqual(cleaned, aria_files)
            self.assertTrue(all(not path.exists() for path in aria_files))
            self.assertFalse(list(repository.rglob("*.ranges.json")))
            self.assertEqual(unrelated.read_bytes(), b"another transfer")
            self.assertEqual(unrelated_control.read_bytes(), b"another control file")
            self.assertTrue(all(path.is_file() for path in range_locks))
            self.assertTrue(list((cache / ".locks").rglob("*.lock")))

    def test_unsuccessful_http_fallback_preserves_aria_resume_files(self):
        cases = (("transfer", ValueError, "fixture transfer failed"),
                 ("interrupt", KeyboardInterrupt, "fixture interrupted"),
                 ("size", ValueError, "downloaded_size_or_content_hash_mismatch"),
                 ("hash", ValueError, "downloaded_size_or_content_hash_mismatch"),
                 ("link", ValueError, "fixture link failed"))
        for failure, error_type, message in cases:
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                cache = Path(temporary)
                payloads, contracts, repository = self.fixture_contract(cache)
                digest = contracts["weights.bin"]
                aria_partial = repository / "blobs" / (digest + ".incomplete")
                aria_control = aria_partial.with_name(aria_partial.name + ".aria2")
                http_partial = repository / "blobs" / (digest + ".ranges.incomplete")
                http_journal = http_partial.with_name(http_partial.name + ".ranges.json")
                hub = SimpleNamespace(
                    get_hf_file_metadata=lambda url, timeout: SimpleNamespace(
                        commit_hash=download.BGE_M3_REVISION, etag=contracts[url], size=len(payloads[url])),
                    hf_hub_url=lambda repo, filename, revision: filename,
                    snapshot_download=lambda *args, **kwargs: self.fail("unexpected HF fallback"))
                def aria(url, path, expected, connections):
                    path.write_bytes(b"preserve aria payload")
                    aria_control.write_bytes(b"preserve aria control")
                    raise ValueError("aria2_download_failed_partial_preserved")
                def http(url, path, size, expected, *, transfer_mode, connections):
                    self.assertEqual(transfer_mode, "auto")
                    payload = payloads[url]
                    if failure == "size":
                        payload = payload[:-1]
                    elif failure == "hash":
                        payload = b"x" * len(payload)
                    path.write_bytes(payload)
                    http_journal.write_text("preserve HTTP journal")
                    if failure == "transfer":
                        raise ValueError(message)
                    if failure == "interrupt":
                        raise KeyboardInterrupt(message)
                    return {"transfer_mode": "range"}
                modules = {"huggingface_hub": hub,
                           "filelock": SimpleNamespace(FileLock=lambda *args, **kwargs: contextlib.nullcontext())}
                with patch.object(download, "BGE_M3_FILES", contracts), \
                        patch.object(download.shutil, "which", return_value="aria2c"), \
                        patch.object(download, "aria_download", side_effect=aria), \
                        patch.object(download, "download_verified", side_effect=http), \
                        patch.object(download, "link_snapshot", wraps=download.link_snapshot,
                                     side_effect=ValueError(message) if failure == "link" else None), \
                        patch.dict(sys.modules, modules), self.assertRaisesRegex(error_type, message):
                    download.download_model(cache)
                self.assertEqual(aria_partial.read_bytes(), b"preserve aria payload")
                self.assertEqual(aria_control.read_bytes(), b"preserve aria control")
                if failure == "link":
                    self.assertEqual((repository / "blobs" / digest).read_bytes(), payloads["weights.bin"])
                else:
                    self.assertTrue(http_partial.is_file())
                    self.assertEqual(http_journal.read_text(), "preserve HTTP journal")
                    self.assertFalse((repository / "blobs" / digest).exists())

    def test_file_changed_during_hash_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "payload"
            path.write_bytes(b"payload")
            before = path.stat()
            after = SimpleNamespace(st_size=before.st_size, st_mtime_ns=before.st_mtime_ns + 1, st_ino=before.st_ino)
            with patch.object(Path, "stat", side_effect=[before, after]), self.assertRaisesRegex(ValueError, "changed_during_hash"):
                download.hash_file(path, hashlib.sha256(b"payload").hexdigest())

    def test_proxy_ignoring_range_uses_verified_full_transfer_only_in_auto(self):
        for transport in ("auto", "http-range"):
            with self.subTest(transport=transport), tempfile.TemporaryDirectory() as temporary:
                cache = Path(temporary)
                payloads, contracts, repository = self.fixture_contract(cache)
                def metadata(url, timeout):
                    name = url.rsplit("/", 1)[1]
                    return SimpleNamespace(commit_hash=download.BGE_M3_REVISION,
                                           etag=contracts[name], size=len(payloads[name]))
                hub = SimpleNamespace(
                    get_hf_file_metadata=metadata,
                    hf_hub_url=lambda repo, filename, revision: f"https://example.invalid/{filename}",
                    snapshot_download=lambda *args, **kwargs: self.fail("unexpected HF fallback"))
                requests = []
                @contextlib.contextmanager
                def proxy_get(url, *, headers, timeout, stream):
                    name = url.rsplit("/", 1)[1]
                    payload = payloads[name]
                    requests.append((name, "Range" in headers))
                    yield SimpleNamespace(status_code=200, headers={"Content-Length": str(len(payload))},
                                          iter_content=lambda chunk_size: iter((payload,)))
                with patch.object(download, "BGE_M3_FILES", contracts), \
                        patch.object(download.shutil, "which", return_value=None), \
                        patch.dict(sys.modules, {"huggingface_hub": hub}), \
                        patch("requests.get", side_effect=proxy_get), \
                        contextlib.redirect_stdout(io.StringIO()):
                    if transport == "http-range":
                        with self.assertRaisesRegex(ValueError, "range_status_200"):
                            download.download_model(cache, transport=transport)
                        self.assertEqual(requests, [("weights.bin", True)])
                        self.assertFalse((repository / "blobs" / contracts["weights.bin"]).exists())
                        continue
                    report = download.download_model(cache)
                self.assertEqual(requests, [(name, ranged) for name in payloads for ranged in (True, False)])
                self.assertEqual(report["transport"], "http-full")
                self.assertEqual(report["connections"], 1)
                self.assertFalse(report["tls_verification_disabled"])
                self.assertTrue(all(row["match"] for row in report["files"]))
                for name, payload in payloads.items():
                    self.assertEqual((repository / "blobs" / contracts[name]).read_bytes(), payload)
                self.assertFalse(list(repository.rglob("*.ranges.json")))


if __name__ == "__main__":
    unittest.main()
