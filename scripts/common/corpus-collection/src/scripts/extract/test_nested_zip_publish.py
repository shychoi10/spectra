"""Nested ZIP publication preserves destinations and removes temporary trees."""
import logging
from pathlib import Path
import tempfile
import unittest
import zipfile
import io
from unittest.mock import patch
import subprocess

import extract_nested_zips as nested
import extract_common as common
import retry_failed as retry


class NestedZipPublishTests(unittest.TestCase):
    def test_existing_destination_symlink_cannot_redirect_publication(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            extracted, outside = root / 'extracted', root / 'outside'
            extracted.mkdir()
            outside.mkdir()
            retained = outside / 'member.txt'
            retained.write_text('original')
            (extracted / 'nested').symlink_to(outside, target_is_directory=True)
            archive = extracted / 'fixture.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('first.txt', 'first')
                z.writestr('nested/member.txt', 'replacement')
            with self.assertLogs(level=logging.ERROR):
                result = nested.extract_zip_inplace(archive)
            self.assertEqual(result[0], 'error')
            self.assertEqual(retained.read_text(), 'original')
            self.assertFalse((extracted / 'first.txt').exists())
            self.assertFalse(list(extracted.glob(nested.STAGE_PREFIX + '*')))

    def test_safe_nested_members_are_published(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            archive = root / 'fixture.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('nested/member.txt', 'fixture')
            self.assertEqual(nested.extract_zip_inplace(archive)[0], 'success')
            self.assertEqual((root / 'nested/member.txt').read_text(), 'fixture')
            self.assertFalse(list(root.glob(nested.STAGE_PREFIX + '*')))

    def test_mac_prefix_regular_files_are_published(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            archive = root/'fixture.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('__MACOSX-important.txt', 'regular document')
                z.writestr('__MACOSX/._metadata', 'metadata')
            self.assertEqual(nested.extract_zip_inplace(archive)[0], 'success')
            self.assertEqual((root/'__MACOSX-important.txt').read_text(), 'regular document')
            self.assertFalse((root/'__MACOSX').exists())


class ExtractionResumeTests(unittest.TestCase):
    def test_retry_interrupted_publication_restores_previous_destination(self):
        for move in ('previous', 'merged'):
            for after_move in (False, True):
                for failure in (OSError, KeyboardInterrupt):
                    with self.subTest(move=move, after_move=after_move, failure=failure), \
                            tempfile.TemporaryDirectory() as name:
                        root = Path(name)
                        source, dest = root/'fixture.zip', root/'output'
                        source_bytes = b'synthetic fallback source'
                        source.write_bytes(source_bytes)
                        dest.mkdir()
                        (dest/'old.txt').write_bytes(b'retained previous bytes')

                        def fake_7z(argv, **kwargs):
                            unpacked = Path(next(arg[2:] for arg in argv if arg.startswith('-o')))
                            (unpacked/'new.txt').write_bytes(b'new bytes')
                            return subprocess.CompletedProcess(argv, 0, '', '')

                        replace = retry.os.replace
                        failed = False

                        def interrupted_replace(src, target):
                            nonlocal failed
                            selected = ((move == 'previous' and Path(target).name == 'previous')
                                        or (move == 'merged' and Path(src).name == 'merged'))
                            if selected and not failed:
                                failed = True
                                if after_move:
                                    replace(src, target)
                                raise failure('synthetic publication interruption')
                            return replace(src, target)

                        with patch.object(retry.subprocess, 'run', side_effect=fake_7z), \
                                patch.object(retry.os, 'replace', side_effect=interrupted_replace):
                            if failure is KeyboardInterrupt:
                                with self.assertRaises(KeyboardInterrupt):
                                    retry.extract_with_7z(source, dest)
                            else:
                                with self.assertLogs(level=logging.ERROR):
                                    self.assertFalse(retry.extract_with_7z(source, dest))
                        self.assertTrue(failed)
                        self.assertEqual((dest/'old.txt').read_bytes(), b'retained previous bytes')
                        self.assertFalse((dest/'new.txt').exists())
                        self.assertEqual(source.read_bytes(), source_bytes)
                        self.assertFalse(list(root.glob('.output.retry-*')))
                        with patch.object(retry.subprocess, 'run', side_effect=fake_7z):
                            self.assertTrue(retry.extract_with_7z(source, dest))
                        self.assertEqual((dest/'new.txt').read_bytes(), b'new bytes')
                        self.assertEqual((dest/'old.txt').read_bytes(), b'retained previous bytes')

    def test_retry_failed_rollback_keeps_previous_bytes_in_work_directory(self):
        for publication_completed in (False, True):
            with self.subTest(publication_completed=publication_completed), \
                    tempfile.TemporaryDirectory() as name:
                root = Path(name)
                source, dest = root/'fixture.zip', root/'output'
                source.write_bytes(b'synthetic fallback source')
                dest.mkdir()
                (dest/'old.txt').write_bytes(b'retained previous bytes')

                def fake_7z(argv, **kwargs):
                    unpacked = Path(next(arg[2:] for arg in argv if arg.startswith('-o')))
                    (unpacked/'new.txt').write_bytes(b'new bytes')
                    return subprocess.CompletedProcess(argv, 0, '', '')

                replace = retry.os.replace

                def failed_rollback(src, target):
                    if Path(src).name == 'merged':
                        if publication_completed:
                            replace(src, target)
                        raise KeyboardInterrupt('synthetic publication interruption')
                    if Path(src).name == 'previous':
                        raise OSError('synthetic rollback failure')
                    return replace(src, target)

                with patch.object(retry.subprocess, 'run', side_effect=fake_7z), \
                        patch.object(retry.os, 'replace', side_effect=failed_rollback), \
                        self.assertLogs(level=logging.ERROR):
                    self.assertFalse(retry.extract_with_7z(source, dest))
                work, = root.glob('.output.retry-*')
                self.assertEqual((work/'previous/old.txt').read_bytes(), b'retained previous bytes')
                self.assertFalse(dest.exists())
                self.assertEqual(source.read_bytes(), b'synthetic fallback source')

    def test_unsafe_and_normalized_duplicate_members_fail_before_any_write(self):
        for names in [('safe.txt', '../escape.txt'), ('a.txt', './a.txt'), ('safe.txt', 'C:/drive.txt')]:
            with self.subTest(names=names), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                archive = root/'fixture.zip'
                with zipfile.ZipFile(archive, 'w') as z:
                    for member in names:
                        z.writestr(member, 'fixture')
                output = root/'output'
                output.mkdir()
                with zipfile.ZipFile(archive) as z, self.assertRaises(ValueError):
                    common.extract_checked(z, output)
                self.assertEqual(list(output.iterdir()), [])

    def test_partial_flat_and_recursive_cache_is_preserved_and_refused(self):
        for recursive in (False, True):
            with self.subTest(recursive=recursive), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                source, extracted = root/'source', root/'extracted'
                source.mkdir()
                archive = source/'bundle.zip'
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr('a.txt', 'a')
                    z.writestr('b.txt', 'b')
                dest = extracted/'bundle'
                dest.mkdir(parents=True)
                (dest/'a.txt').write_text('a')
                run = common._extract_zip_recursive if recursive else common._extract_zip_flat
                with self.assertLogs(level=logging.ERROR):
                    result = run(archive, source, extracted)
                self.assertEqual(result[0] if recursive else result, 'error')
                self.assertEqual((dest/'a.txt').read_text(), 'a')
                self.assertFalse((dest/'b.txt').exists())
                # A separately restored complete cache is authenticated on retry.
                (dest/'b.txt').write_text('b')
                result = run(archive, source, extracted)
                self.assertEqual(result[0] if recursive else result, 'skipped')

    def test_existing_outer_cache_finishes_nested_work_and_depth_limit_fails(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, extracted = root/'source', root/'extracted'
            source.mkdir()
            inner = io.BytesIO()
            with zipfile.ZipFile(inner, 'w') as z:
                z.writestr('member.txt', 'complete')
            archive = source/'bundle.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('inner.zip', inner.getvalue())
            with self.assertLogs(level=logging.ERROR):
                result = common._extract_zip_recursive(archive, source, extracted, max_depth=0)
            self.assertEqual(result[0], 'error')
            self.assertFalse((extracted/'bundle').exists())
            self.assertFalse(list(extracted.glob('.*.extract-*')))
            dest = extracted/'bundle'
            dest.mkdir()
            (dest/'inner.zip').write_bytes(inner.getvalue())
            result = common._extract_zip_recursive(archive, source, extracted)
            self.assertEqual(result[0], 'skipped')
            self.assertEqual((dest/'inner/member.txt').read_text(), 'complete')
            self.assertEqual(common._extract_zip_recursive(archive, source, extracted)[0], 'skipped')


if __name__ == '__main__':
    unittest.main()
