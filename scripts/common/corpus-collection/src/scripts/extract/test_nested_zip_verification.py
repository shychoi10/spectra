"""Deletion eligibility requires the complete extracted content."""
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
import contextlib
import io

from nested_zip_verification import verify_extracted_zip
import delete_extracted_nested_zips as cleanup


class NestedZipVerificationTests(unittest.TestCase):
    def test_empty_or_partial_stem_directory_does_not_prove_extraction(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root/'bundle.zip'
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('a.txt',b'a')
                archive.writestr('b.txt',b'b')
            (root/'bundle').mkdir()
            self.assertFalse(verify_extracted_zip(path)[0])
            (root/'bundle/a.txt').write_bytes(b'a')
            self.assertFalse(verify_extracted_zip(path)[0])
            (root/'bundle/b.txt').write_bytes(b'b')
            self.assertTrue(verify_extracted_zip(path)[0])

    def test_in_place_matching_bytes_pass_but_same_size_wrong_bytes_fail(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root/'bundle.zip'
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('a.txt',b'expected')
            (root/'a.txt').write_bytes(b'expected')
            self.assertTrue(verify_extracted_zip(path)[0])
            (root/'a.txt').write_bytes(b'different')
            self.assertFalse(verify_extracted_zip(path)[0])

    def test_unsafe_or_empty_archives_are_retained(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'bundle.zip'
            with zipfile.ZipFile(path,'w'):
                pass
            self.assertFalse(verify_extracted_zip(path)[0])
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('../outside.txt',b'a')
            self.assertFalse(verify_extracted_zip(path)[0])

    def test_stem_directory_symlink_cannot_prove_local_extraction(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            local, outside = root/'local', root/'outside'
            local.mkdir()
            outside.mkdir()
            path = local/'bundle.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('a.txt', b'fixture')
            (outside/'a.txt').write_bytes(b'fixture')
            (local/'bundle').symlink_to(outside, target_is_directory=True)
            self.assertFalse(verify_extracted_zip(path)[0])
            self.assertTrue(path.exists())

    def test_cleanup_failure_status_preserves_archive_and_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            extracted = root/'data/data_extracted'
            extracted.mkdir(parents=True)
            path = extracted/'bundle.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('a.txt', b'fixture')
            (extracted/'a.txt').write_bytes(b'fixture')
            with patch.object(cleanup, 'WORKSPACE_ROOT', root), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cleanup.delete_extracted_nested_zips(), 0)
                self.assertEqual(cleanup.delete_extracted_nested_zips(False, False), 2)
                self.assertTrue(path.exists())
                with patch.object(Path, 'unlink', side_effect=OSError('fixture failure')):
                    self.assertEqual(cleanup.delete_extracted_nested_zips(False, True), 1)
                self.assertTrue(path.exists())
                with patch.object(Path, 'unlink', side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        cleanup.delete_extracted_nested_zips(False, True)
                self.assertTrue(path.exists())
                self.assertEqual(cleanup.delete_extracted_nested_zips(False, True), 0)
                self.assertFalse(path.exists())
                self.assertEqual((extracted/'a.txt').read_bytes(), b'fixture')


class MetadataBoundaryTests(unittest.TestCase):
    def test_normal_mac_prefix_files_require_extracted_bytes(self):
        for member in ['__MACOSX-important.txt', '__MACOSX']:
            with self.subTest(member=member), tempfile.TemporaryDirectory() as name:
                root=Path(name);archive=root/'nested.zip'
                with zipfile.ZipFile(archive,'w') as stream:
                    stream.writestr('a.txt','present')
                    stream.writestr(member,'only original copy')
                    stream.writestr('__MACOSX/._a.txt','discardable metadata')
                (root/'a.txt').write_text('present')
                self.assertFalse(verify_extracted_zip(archive)[0])
                (root/member).write_text('only original copy')
                self.assertTrue(verify_extracted_zip(archive)[0])


if __name__ == '__main__':
    unittest.main()
