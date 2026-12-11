"""CR HTTP responses close after success, retry, early return and interruption."""

import ast
import hashlib
import importlib.util
import json
import os
import io
import logging
import re
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import requests


ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_cr_collection import TSGDownloader as SharedTSGDownloader


def downloader_class(wg):
    source = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-11/tasks/cr_collect.py"
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "TSGDownloader")
    spec = importlib.util.spec_from_file_location("cr_atomic_io", ROOT / "scripts/common/common/atomic_io.py")
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    spec = importlib.util.spec_from_file_location("cr_zip_names", ROOT / "scripts/common/common/zip_names.py")
    names = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(names)
    namespace = {
        "_TSGDownloader": SharedTSGDownloader,
        "requests": requests, "Path": Path, "MAX_RETRIES": 3,
        "require_tls_verification": lambda value: value,
        "re": re, "logger": logging.getLogger(__name__), "shutil": shutil,
        "zipfile": zipfile, "hashlib": hashlib, "json": json, "os": os,
        "write_json_atomic": writer.write_json_atomic,
        "zip_names": names,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), namespace)
    return namespace["TSGDownloader"]


class CRResponseLifecycleTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def make_downloader(self, wg, response):
        session = Mock()
        session.get.return_value = response
        with patch.object(requests, "Session", return_value=session):
            instance = downloader_class(wg)("https://example.invalid/ftp")
        return instance, session

    def test_portal_response_closes_on_return_and_interruption(self):
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            for interrupted in (False, True):
                with self.subTest(wg=wg, interrupted=interrupted):
                    response = Mock(text="window.location.href='https://example.invalid/file.zip'")
                    downloader, _ = self.make_downloader(wg, response)
                    if interrupted:
                        with patch.object(re, "search", side_effect=KeyboardInterrupt):
                            with self.assertRaises(KeyboardInterrupt):
                                downloader.extract_ftp_url("https://example.invalid/portal")
                    else:
                        self.assertEqual(downloader.extract_ftp_url("https://example.invalid/portal"),
                                         "https://example.invalid/file.zip")
                    response.close.assert_called_once_with()

    def test_head_and_connectivity_response_close_on_status_access(self):
        class InterruptedResponse:
            def __init__(self):
                self.close = Mock()

            @property
            def status_code(self):
                raise KeyboardInterrupt

        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            for interrupted in (False, True):
                for operation in ("guess", "connectivity"):
                    with self.subTest(wg=wg, interrupted=interrupted, operation=operation):
                        response = InterruptedResponse() if interrupted else Mock(status_code=200)
                        downloader, _ = self.make_downloader(wg, response)
                        with patch.object(requests, "head", return_value=response):
                            call = (lambda: downloader.guess_ftp_url("RP-250001")) if operation == "guess" else downloader.check_tsg_ftp_connectivity
                            if interrupted:
                                with self.assertRaises(KeyboardInterrupt):
                                    call()
                            else:
                                self.assertTrue(call())
                        response.close.assert_called_once_with()

    def test_stream_response_closes_and_staging_is_removed(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("document.docx", b"synthetic document")
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            for mode in ("success", "missing", "interrupted", "retry"):
                with self.subTest(wg=wg, mode=mode), tempfile.TemporaryDirectory() as directory:
                    response = Mock(status_code=200)
                    response.iter_content.return_value = [payload.getvalue()]
                    if mode == "missing":
                        response.status_code = 404
                        response.raise_for_status.side_effect = requests.HTTPError(response=response)
                    elif mode == "interrupted":
                        response.iter_content.side_effect = KeyboardInterrupt
                    elif mode == "retry":
                        response.raise_for_status.side_effect = requests.HTTPError(response=response)
                    downloader, _ = self.make_downloader(wg, response)
                    dest = Path(directory) / "TSG"
                    call = lambda: downloader.download_zip("https://example.invalid/RP-250001.zip", dest)
                    if mode == "interrupted":
                        with self.assertRaises(KeyboardInterrupt):
                            call()
                    else:
                        self.assertEqual(call()["status"], {"success": "SUCCESS", "missing": "MISSING", "retry": "FAILED"}[mode])
                    self.assertEqual(response.close.call_count, 3 if mode == "retry" else 1)
                    self.assertFalse((Path(directory) / ".RP-250001.partial").exists())


    def _assert_partial_pack_receipt_conflict_and_retry(self, wg, modes):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, 'w') as archive:
            archive.writestr('a.docx', b'synthetic document a')
            archive.writestr('b.doc', b'synthetic document b')
        for mode in modes:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                response = Mock(status_code=200)
                response.iter_content.return_value = [payload.getvalue()]
                downloader, session = self.make_downloader(wg, response)
                dest = Path(temp) / 'TSG'
                pack = dest / 'RP-250001'
                pack.mkdir(parents=True)
                (pack / 'unrelated.txt').write_bytes(b'preserve user file')
                if mode == 'conflict': (pack / 'a.docx').write_bytes(b'existing original')
                real_link = os.link
                def link(source, target):
                    if Path(target).name == 'b.doc':
                        if mode == 'linked_interrupt': real_link(source, target)
                        raise OSError('synthetic link failure') if mode == 'link_error' else KeyboardInterrupt()
                    return real_link(source, target)
                writer = downloader.download_zip.__globals__['write_json_atomic']
                def write_receipt(path, value):
                    if Path(path).parent == pack:
                        raise KeyboardInterrupt() if mode == 'receipt_interrupt' else OSError('synthetic receipt failure')
                    return writer(path, value)
                with patch.object(os, 'link', side_effect=link if mode in ('interrupt', 'link_error', 'linked_interrupt') else real_link), \
                        patch.dict(downloader.download_zip.__globals__, {'write_json_atomic': write_receipt if mode in ('receipt_error', 'receipt_interrupt') else writer}):
                    if mode in ('interrupt', 'linked_interrupt', 'receipt_interrupt'):
                        with self.assertRaises(KeyboardInterrupt):
                            downloader.download_zip('https://example.invalid/RP-250001.zip', dest)
                    else:
                        result = downloader.download_zip('https://example.invalid/RP-250001.zip', dest)
                        self.assertEqual(result['status'], 'SUCCESS' if mode == 'legacy' else 'FAILED')
                self.assertEqual((pack / 'unrelated.txt').read_bytes(), b'preserve user file')
                if mode == 'conflict':
                    self.assertEqual((pack / 'a.docx').read_bytes(), b'existing original')
                    (pack / 'a.docx').unlink()  # Fixture repairs its own conflicting bytes.
                if mode in ('interrupt', 'link_error', 'linked_interrupt', 'receipt_error', 'receipt_interrupt'):
                    self.assertFalse((pack / 'a.docx').exists())
                    self.assertFalse((pack / '.collection.json').exists())
                self.assertFalse((Path(temp) / '.RP-250001.partial').exists())
                result = downloader.download_zip('https://example.invalid/RP-250001.zip', dest)
                self.assertIn(result['status'], ('SUCCESS', 'SKIPPED'))
                calls = session.get.call_count
                for _ in range(2):
                    self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'SKIPPED')
                self.assertEqual(session.get.call_count, calls)
                (pack / 'a.docx').unlink()
                self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'SUCCESS')
                self.assertEqual((pack / 'a.docx').read_bytes(), b'synthetic document a')
                original = (pack / 'a.docx').read_bytes()
                (pack / 'a.docx').write_bytes(b'local conflicting bytes')
                self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'FAILED')
                self.assertEqual((pack / 'a.docx').read_bytes(), b'local conflicting bytes')
                (pack / 'a.docx').write_bytes(original)
                self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'SKIPPED')
                downloader.close()
                session.close.assert_called_once()

    def test_all_wg_partial_pack_receipt_conflict_and_retry(self):
        for number in range(1, 6):
            with self.subTest(wg=f"RAN{number}"):
                self._assert_partial_pack_receipt_conflict_and_retry(f"RAN{number}",
                    ("legacy", "conflict", "interrupt", "link_error", "linked_interrupt",
                     "receipt_error", "receipt_interrupt"))

    def test_all_wg_stream_archive_and_receipt_hashes(self):
        for number in range(1, 6):
            with self.subTest(wg=f"RAN{number}"):
                self._assert_streams_archive_and_receipt_hashes(f"RAN{number}")

    def _assert_streams_archive_and_receipt_hashes(self, wg):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, 'w') as archive:
            archive.writestr('a/document.docx', b'synthetic document')
            archive.writestr('b/document.docx', b'synthetic document')
        response = Mock(status_code=200)
        response.iter_content.return_value = [payload.getvalue()]
        downloader, session = self.make_downloader(wg, response)
        original_read = zipfile.ZipExtFile.read
        def bounded_read(stream, size=-1):
            self.assertGreater(size, 0, 'archive member requires a bounded read')
            return original_read(stream, size)
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / 'TSG'
            with patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('whole ZIP member read')), \
                    patch.object(zipfile.ZipExtFile, 'read', bounded_read), \
                    patch.object(Path, 'read_bytes', side_effect=AssertionError('whole receipt document read')):
                self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'SUCCESS')
                calls = session.get.call_count
                self.assertEqual(downloader.download_zip('https://example.invalid/RP-250001.zip', dest)['status'], 'SKIPPED')
                self.assertEqual(session.get.call_count, calls)
            self.assertEqual((dest / 'RP-250001/document.docx').read_bytes(), b'synthetic document')
            self.assertFalse((Path(temp) / '.RP-250001.partial').exists())
        downloader.close()
        session.close.assert_called_once()

    def test_ran4_streams_member_hashing_and_extraction(self):
        for case in ('hash', 'copy', 'identical', 'conflict'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                payload = io.BytesIO()
                with zipfile.ZipFile(payload, 'w') as archive:
                    archive.writestr('a/document.docx', b'synthetic document')
                    if case in ('identical', 'conflict'):
                        archive.writestr('b/document.docx', b'synthetic document' if case == 'identical' else b'conflicting document')
                response = Mock(status_code=200)
                response.iter_content.return_value = [payload.getvalue()]
                downloader, session = self.make_downloader('RAN4', response)
                self.addCleanup(downloader.close)
                namespace = downloader.download_zip.__globals__
                spec = importlib.util.spec_from_file_location('stream_zip_names', ROOT / 'scripts/common/common/zip_names.py')
                names = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(names)
                namespace['zip_names'] = names
                actual_zip = zipfile.ZipFile
                reads = []
                owner = self
                class BoundedReader:
                    def __init__(self, source): self.source = source
                    def __enter__(self): return self
                    def __exit__(self, *args): self.source.close()
                    def read(self, size=-1):
                        owner.assertGreater(size, 0, 'member reads must have a bound')
                        owner.assertLessEqual(size, 64 * 1024)
                        reads.append(size)
                        return self.source.read(size)
                class Archive:
                    def __init__(self, *args, **kwargs): self.inner = actual_zip(*args, **kwargs)
                    def __enter__(self): return self
                    def __exit__(self, *args): self.inner.close()
                    def __getattr__(self, name): return getattr(self.inner, name)
                    def open(self, *args, **kwargs): return BoundedReader(self.inner.open(*args, **kwargs))
                    def read(self, *args, **kwargs):
                        owner.assertEqual(case, 'copy', 'hash must stream through open')
                        return self.inner.read(*args, **kwargs)
                dest = Path(temp) / 'TSG'
                with patch.object(namespace['zipfile'], 'ZipFile', Archive):
                    result = downloader.download_zip('https://example.invalid/RP-250001.zip', dest)
                self.assertTrue(reads, result)
                self.assertEqual(result['status'], 'FAILED' if case == 'conflict' else 'SUCCESS')
                if case != 'conflict':
                    self.assertEqual((dest / 'RP-250001/document.docx').read_bytes(), b'synthetic document')
                else:
                    self.assertFalse((dest / 'RP-250001').exists())
                self.assertFalse((Path(temp) / '.RP-250001.partial').exists())
                response.close.assert_called_once_with()

    def test_ran1_actual_collector_rejects_empty_pack_and_completes_verified_retry(self):
        with patch.dict(sys.modules), patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-fixture'}):
            old_path = sys.path[:]
            self.addCleanup(lambda: sys.path.__setitem__(slice(None), old_path))
            for key in list(sys.modules):
                if key.split('.')[0] in ('tasks', 'core'): del sys.modules[key]
            sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-11'))
            module = __import__('tasks.cr_collect', fromlist=['run_cr_collect'])
            state_module = __import__('core.state_ext', fromlist=['load_phase11_state'])
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                csv_dir = root / 'csv'
                csv_dir.mkdir()
                (csv_dir / 'cr_list.csv').write_text(
                    'spec_number,cr_number,wg_meeting,tsg_tdoc,target_release,tsg_ftp_url\n'
                    '38.214,1,RAN1#101,RP-250001,Rel-18,https://example.invalid/RP-250001.zip\n')
                config = types.SimpleNamespace(cr_csv_dir=csv_dir, wg_name='RAN1',
                    cr_tsg_ftp_url='https://example.invalid', ftp_timeout=1, ftp_verify_ssl=True,
                    cr_docx_input_dir=root / 'docs')
                pack = config.cr_docx_input_dir / 'Rel-18/TSG/RP-250001'
                pack.mkdir(parents=True)
                (pack / 'unrelated.txt').write_bytes(b'preserve')
                state = state_module.load_phase11_state(root / 'state.json')
                response, session = Mock(status_code=200), Mock()
                session.get.return_value = response
                payload = io.BytesIO()
                with zipfile.ZipFile(payload, 'w') as archive: archive.writestr('readme.txt', b'empty documents')
                response.iter_content.return_value = [payload.getvalue()]
                with patch.object(module, '_refresh_cr_csv', return_value=None), \
                        patch.object(module.requests, 'Session', return_value=session):
                    result = module.run_cr_collect(config, state, ['RAN1#101'])
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertFalse(state.is_cr_task_completed('RAN1#101', 0))
                    payload = io.BytesIO()
                    with zipfile.ZipFile(payload, 'w') as archive: archive.writestr('a.docx', b'synthetic document')
                    response.iter_content.return_value = [payload.getvalue()]
                    for _ in range(2):
                        self.assertEqual(module.run_cr_collect(config, state, ['RAN1#101'])['status'], 'SUCCESS')
                        self.assertTrue(state.is_cr_task_completed('RAN1#101', 0))
                self.assertEqual((pack / 'unrelated.txt').read_bytes(), b'preserve')
                self.assertEqual(session.close.call_count, 3)


if __name__ == "__main__":
    unittest.main()
