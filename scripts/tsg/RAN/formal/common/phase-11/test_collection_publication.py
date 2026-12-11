#!/usr/bin/env python3
"""Collected Word inputs survive interruption and a failed restoration, across all WGs."""
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import collection_publication as publication


class PublicationTests(unittest.TestCase):
    def scanner(self, wg, body_name='38211-j00.docx', members=None):
        path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/core/ftp_scanner.py'
        spec = importlib.util.spec_from_file_location(f'publication_{wg}', path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        scanner = module.FTPScanner('https://synthetic.invalid/38_series')
        self.addCleanup(scanner._session.close)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as zipped:
            for name, content in (members if members is not None else [(body_name, b'synthetic new input')]):
                zipped.writestr(name, content)
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def raise_for_status(self): pass
            def iter_content(self, **kwargs): return [archive.getvalue()]
        scanner._session.get = lambda *args, **kwargs: Response()
        return scanner

    def fixture(self, directory):
        target = Path(directory) / 'inputs'
        target.mkdir()
        (target / '38211-old.docx').write_bytes(b'original input')
        (target / 'unrelated.txt').write_bytes(b'keep')
        return target

    def test_interruption_restores_original_and_cleans_owned_temporary_directories(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                scanner = self.scanner(f'RAN{wg}')
                actual_replace = publication.os.replace
                def interrupted(source, destination):
                    if Path(source).parent.name == 'unpacked':
                        raise KeyboardInterrupt('synthetic interruption')
                    return actual_replace(source, destination)
                with patch.object(publication.os, 'replace', side_effect=interrupted):
                    with self.assertRaises(KeyboardInterrupt):
                        scanner.download_and_extract('38.211', '38211-j00.zip', target)
                self.assertEqual((target / '38211-old.docx').read_bytes(), b'original input')
                self.assertEqual((target / 'unrelated.txt').read_bytes(), b'keep')
                self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})

    def test_failed_restoration_retains_preimage_outside_automatic_cleanup(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                scanner = self.scanner(f'RAN{wg}')
                actual_replace = publication.os.replace
                def failed(source, destination):
                    if Path(source).parent.name == 'unpacked' or '.recovery-' in Path(source).parent.name:
                        raise OSError('synthetic install/restore failure')
                    return actual_replace(source, destination)
                with patch.object(publication.os, 'replace', side_effect=failed), self.assertLogs(publication.logger, level='ERROR'):
                    result = scanner.download_and_extract('38.211', '38211-j00.zip', target)
                self.assertEqual(result['status'], 'FAILED')
                recovery = list(Path(temp).glob('.inputs.recovery-*'))
                self.assertEqual(len(recovery), 1)
                self.assertIn(str(recovery[0]), result['error'])
                self.assertEqual((recovery[0] / '38211-old.docx').read_bytes(), b'original input')
                self.assertEqual((target / 'unrelated.txt').read_bytes(), b'keep')
                self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs', recovery[0].name})

    def test_interrupt_without_add_note_preserves_type_and_recovery_location(self):
        class LegacyInterrupt(KeyboardInterrupt):
            add_note = None
        with tempfile.TemporaryDirectory() as temp:
            target = self.fixture(temp)
            unpacked = Path(temp) / 'unpacked'
            unpacked.mkdir()
            (unpacked / 'new.docx').write_bytes(b'new')
            actual_replace = publication.os.replace
            def failed(source, destination):
                if Path(source).parent == unpacked:
                    raise LegacyInterrupt('synthetic legacy interruption')
                if '.recovery-' in Path(source).parent.name:
                    raise OSError('synthetic restore failure')
                return actual_replace(source, destination)
            with patch.object(publication.os, 'replace', side_effect=failed), self.assertLogs(publication.logger, level='ERROR'):
                with self.assertRaises(LegacyInterrupt) as caught:
                    publication.publish_collected_documents(unpacked, target, ['new.docx'])
            recovery = list(Path(temp).glob('.inputs.recovery-*'))
            self.assertEqual(len(recovery), 1)
            self.assertIn(str(recovery[0]), str(caught.exception))
            self.assertEqual((recovery[0] / '38211-old.docx').read_bytes(), b'original input')

    def test_success_replaces_old_set_and_removes_recovery_directory(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                result = self.scanner(f'RAN{wg}').download_and_extract('38.211', '38211-j00.zip', target)
                self.assertEqual(result['status'], 'SUCCESS')
                self.assertEqual((target / '38211-j00.docx').read_bytes(), b'synthetic new input')
                self.assertFalse((target / '38211-old.docx').exists())
                self.assertEqual((target / 'unrelated.txt').read_bytes(), b'keep')
                self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})

    def test_ran2_rejects_neighbor_document_body_then_recovers(self):
        for body_name in ('382110-j00.docx', '138211-j00.docx', '38211-1-j00.docx'):
            with self.subTest(body_name=body_name), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                scanner = self.scanner('RAN2', body_name)
                for _ in range(2):
                    result = scanner.download_and_extract('38.211', '38211-j00.zip', target)
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertEqual((target / '38211-old.docx').read_bytes(), b'original input')
                    self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})
                scanner = self.scanner('RAN2')
                for _ in range(2):
                    result = scanner.download_and_extract('38.211', '38211-j00.zip', target)
                    self.assertEqual(result['status'], 'SUCCESS')
                    self.assertEqual((target / '38211-j00.docx').read_bytes(), b'synthetic new input')
                    self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})

    def test_ran2_exact_archive_body_allows_numeric_versions_and_named_parts(self):
        for number, archive, body in (
                ('38.211', '38211-800.zip', '38211-800.docx'),
                ('38.211', '38211-j00.zip', 'nested/38211-J00.DOCX'),
                ('38.211', '38211-j00.zip', '38211-j00_annex.docx'),
                ('38.760-1', '38760-1-j00.zip', '38760-1-j00.docx')):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                result = self.scanner('RAN2', body).download_and_extract(number, archive, target)
                self.assertEqual(result['status'], 'SUCCESS')
                self.assertEqual((target / Path(body).name).read_bytes(), b'synthetic new input')
                self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})

    def test_every_wg_streams_member_hashing_and_extraction(self):
        for number in range(1, 6):
            with self.subTest(wg=f"RAN{number}"):
                self._assert_streams_member_hashing_and_extraction(f"RAN{number}")

    def _assert_streams_member_hashing_and_extraction(self, wg):
        content = b'synthetic new input'
        for case in ('hash', 'copy', 'identical', 'conflict'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                target = self.fixture(temp)
                members = [('a/38211-j00.docx', content)]
                if case in ('identical', 'conflict'):
                    members.append(('b/38211-j00.docx', content if case == 'identical' else b'different'))
                scanner = self.scanner(wg, members=members)
                module = sys.modules[f'publication_{wg}']
                actual_zip = zipfile.ZipFile
                reads = []
                testcase = self

                class BoundedReader:
                    def __init__(self, source): self.source = source
                    def __enter__(self): return self
                    def __exit__(self, *args): self.source.close()
                    def read(self, size=-1):
                        testcase.assertGreater(size, 0, 'member read must have a bounded size')
                        testcase.assertLessEqual(size, 64 * 1024)
                        reads.append(size)
                        return self.source.read(size)

                class Archive:
                    def __init__(self, *args, **kwargs): self.inner = actual_zip(*args, **kwargs)
                    def __enter__(self): return self
                    def __exit__(self, *args): self.inner.close()
                    def __getattr__(self, name): return getattr(self.inner, name)
                    def open(self, *args, **kwargs): return BoundedReader(self.inner.open(*args, **kwargs))
                    def read(self, *args, **kwargs):
                        # Copy case isolates extraction from the old full-member hash read.
                        testcase.assertEqual(case, 'copy', 'hash must stream through open()')
                        return self.inner.read(*args, **kwargs)

                with patch.object(module.zipfile, 'ZipFile', Archive):
                    result = scanner.download_and_extract('38.211', '38211-j00.zip', target)
                self.assertTrue(reads)
                if case == 'conflict':
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertEqual((target / '38211-old.docx').read_bytes(), b'original input')
                else:
                    self.assertEqual(result['status'], 'SUCCESS')
                    self.assertEqual(result['docx_files'], ['38211-j00.docx'])
                    self.assertEqual((target / '38211-j00.docx').read_bytes(), content)
                    self.assertFalse((target / '38211-old.docx').exists())
                self.assertEqual((target / 'unrelated.txt').read_bytes(), b'keep')
                self.assertEqual({p.name for p in Path(temp).iterdir()}, {'inputs'})


if __name__ == '__main__':
    unittest.main()
