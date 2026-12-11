#!/usr/bin/env python3
"""Archive commands use unique jobs and remove temporary inputs on preflight failure.

The production functions are isolated with mocked downloads and temporary paths.
"""
import argparse
import ast
import importlib.util
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext, redirect_stdout
import io
import logging
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
import zipfile
from unittest.mock import Mock, patch

WG = os.environ.get("SPECTRA_TEST_WG", "RAN1")
if WG not in {f"RAN{i}" for i in range(1, 6)}:
    raise ValueError("unsupported WG")
HERE = Path(__file__).resolve().parents[2] / WG / "phase-0"


def functions(relative, names, namespace):
    tree = ast.parse((HERE / relative).read_text(encoding='utf-8'))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(HERE / relative), 'exec'), namespace)
    return namespace


class ArchiveExecutionBoundaries(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        capture = redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def test_preflight_failure_removes_owned_aria_input(self):
        source = self.root / 'input.txt'
        source.write_text('https://example.invalid/input.zip\n')
        actual_named = tempfile.NamedTemporaryFile
        path = HERE / 'change-requests/03_download_with_aria2c.py'
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path.copy())
        spec = importlib.util.spec_from_file_location(f'actual_aria_preflight_{WG}', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with (patch.object(module._download.tempfile, 'NamedTemporaryFile',
                           side_effect=lambda *a, **kw: actual_named(*a, dir=self.root, **kw)),
              patch.object(module, 'unshare_aria2c_targets',
                           side_effect=RuntimeError('synthetic preflight')) as prepare,
              patch.object(module._download.subprocess, 'run') as download):
            with self.assertRaisesRegex(RuntimeError, 'synthetic preflight'):
                module.download_with_aria2c(source, self.root / 'run.log', 'synthetic')
            prepare.assert_called_once()
            download.assert_not_called()
        self.assertEqual([source], list(self.root.iterdir()))

    def test_repeated_meeting_targets_submit_each_archive_once(self):
        archive = self.root / 'input.zip'
        archive.touch()
        report = self.root / 'report.docx'
        report.touch()
        reader = Mock(return_value=('success', archive.name, 0))
        copier = Mock(return_value='copied')
        class Progress:
            def __init__(self, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def update(self, n): pass
        namespace = {'argparse': argparse, 'SOURCE_DIR': self.root, 'EXTRACT_DIR': self.root / 'derived',
                     'WORKSPACE_ROOT': self.root, 'setup_logging': Mock(), 'logging': logging,
                     'zips_under': lambda pattern: [archive], 'report_files': lambda target: [report],
                     'copy_report_file': copier,
                     'extract_zip_recursive': reader, 'ThreadPoolExecutor': ThreadPoolExecutor,
                     'as_completed': as_completed, 'tqdm': Progress, 'write_failures': Mock(return_value=None)}
        functions('extract/extract_meetings.py', ['main'], namespace)
        meeting = f'TSGR{WG[3:]}_1'
        with patch.object(sys, 'argv', ['extract', '--meeting', meeting, '--meeting', meeting]):
            self.assertEqual(0, namespace['main']())
        self.assertEqual(1, reader.call_count)
        copier.assert_called_once_with(report)

    def test_local_extraction_failure_exits_nonzero_and_retry_preserves_source(self):
        path = HERE / 'extract/extract_meetings.py'
        spec = importlib.util.spec_from_file_location('actual_meeting_boundary_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        source, derived, logs = (self.root / name for name in ('source', 'derived', 'logs'))
        meeting = f'TSGR{WG[3:]}_1'
        docs = source / meeting / 'Docs'
        docs.mkdir(parents=True)
        logs.mkdir()
        archive = docs / 'R1-1.zip'
        with zipfile.ZipFile(archive, 'w') as container:
            container.writestr('input.txt', 'valid')
        original = archive.read_bytes()
        destination = derived / meeting / 'Docs/R1-1'
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b'existing file')
        with (patch.object(module, 'SOURCE_DIR', source), patch.object(module, 'EXTRACT_DIR', derived),
              patch.object(module, 'LOG_DIR', logs), patch.object(module, 'WORKSPACE_ROOT', self.root),
              patch.object(module, 'setup_logging'), patch.object(sys, 'argv', ['extract', '--workers', '1'])):
            self.assertEqual(module.main(), 1)
            self.assertEqual(destination.read_bytes(), b'existing file')
            self.assertIn('\nerror\tzip\t', next(logs.glob('failures_*.tsv')).read_text())
            destination.unlink()
            with patch.object(module.zip_names, 'extractall', side_effect=PermissionError('synthetic write')):
                self.assertEqual(module.main(), 1)
            self.assertFalse(destination.exists())
            self.assertEqual(module.main(), 0)
            extracted = destination / 'input.txt'
            self.assertEqual(extracted.read_text(), 'valid')
            timestamp = extracted.stat().st_mtime_ns
            self.assertEqual(module.main(), 0)
            self.assertEqual(extracted.stat().st_mtime_ns, timestamp)
        self.assertEqual(archive.read_bytes(), original)

    def test_interrupted_extraction_removes_partial_output_before_resume(self):
        if WG not in {"RAN2", "RAN3"}:
            self.skipTest("RAN2/RAN3 extraction lifecycle")
        for filename in ("extract_crs.py", "extract_meetings.py"):
            path = HERE / "extract" / filename
            spec = importlib.util.spec_from_file_location("actual_interrupt_" + filename[:-3], path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            source, derived = self.root / filename / "source", self.root / filename / "derived"
            meeting = f"TSGR{WG[3:]}_1"
            archive = source / meeting / "Docs/sample.zip"
            archive.parent.mkdir(parents=True)
            with zipfile.ZipFile(archive, "w") as container:
                container.writestr("body.txt", "complete")
            original = archive.read_bytes()
            destination = derived / meeting / "Docs/sample"
            def interrupt(container, target):
                target.mkdir(parents=True, exist_ok=True)
                (target / "partial.txt").write_text("partial")
                raise KeyboardInterrupt("synthetic stop")
            with patch.object(module, "SOURCE_DIR", source), patch.object(module, "EXTRACT_DIR", derived):
                for route in ("zip", "7z", "rar"):
                    extract = interrupt if route == "zip" else Mock(side_effect=zipfile.BadZipFile("synthetic fallback"))
                    seven = (patch.object(module, "extract_with_7z", side_effect=lambda archive, target: interrupt(None, target))
                             if route == "7z" else patch.object(module, "extract_with_7z", return_value=False))
                    rar = (patch.object(module.rar_archive, "extract", side_effect=lambda archive, target: interrupt(None, target))
                           if route == "rar" else nullcontext())
                    with self.subTest(filename=filename, route=route), \
                            patch.object(module.zip_names, "extractall", side_effect=extract), seven, rar, \
                            self.assertRaises(KeyboardInterrupt):
                        module.extract_zip_recursive(archive)
                    self.assertFalse(destination.exists())
                module.extract_zip_recursive(archive)
                self.assertEqual((destination / "body.txt").read_text(), "complete")
                self.assertFalse((destination / "partial.txt").exists())
                before = (destination / "body.txt").stat().st_mtime_ns
                module.extract_zip_recursive(archive)
                self.assertEqual((destination / "body.txt").stat().st_mtime_ns, before)
                self.assertEqual(archive.read_bytes(), original)

    @unittest.skipUnless(WG in {"RAN2", "RAN3"}, "RAN2/RAN3 phase-10 extraction lifecycle")
    def test_phase10_partial_extraction_cleanup_and_retry(self):
        path = HERE.parent / "phase-10/data-collection/02_extract_meeting.py"
        for key in [k for k in sys.modules if k == "core" or k.startswith("core.")]:
            del sys.modules[key]
        spec = importlib.util.spec_from_file_location("actual_phase10_extraction_fixture", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as container:
            container.writestr("body.txt", "complete")
        for location in ("Docs", "Report", "inner"):
            for error_type in (PermissionError, KeyboardInterrupt):
                root = self.root / location / error_type.__name__
                source, derived = root / "source", root / "derived"
                archive = source / "TSGR2_1" / ("Report" if location == "Report" else "Docs") / "sample.zip"
                archive.parent.mkdir(parents=True)
                if location == "inner":
                    with zipfile.ZipFile(archive, "w") as container:
                        container.writestr("inner.zip", payload.getvalue())
                else:
                    archive.write_bytes(payload.getvalue())
                original = archive.read_bytes()
                destination = derived / "TSGR2_1" / archive.parent.name / "sample"
                if location == "inner":
                    destination /= "inner"
                actual_extract = module.zip_names.extractall

                def fail(container, target):
                    if location == "inner" and Path(container.filename).name != "inner.zip":
                        return actual_extract(container, target)
                    (target / "partial.txt").write_text("partial")
                    raise error_type("synthetic phase10 write failure")

                with (self.subTest(location=location, error=error_type.__name__),
                      patch.object(module, "_configure_wg"), patch.object(module, "SOURCE_DIR", source),
                      patch.object(module, "DERIVED_DIR", derived),
                      patch.object(sys, "argv", [str(path), "TSGR2_1"]),
                      patch.object(module, "extract_with_7z", return_value=False)):
                    with patch.object(module.zip_names, "extractall", side_effect=fail):
                        if error_type is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                module.main()
                        else:
                            self.assertEqual(module.main(), 1)
                    self.assertFalse(destination.exists())
                    self.assertEqual(archive.read_bytes(), original)
                    self.assertEqual(module.main(), 0)
                    self.assertEqual((destination / "body.txt").read_text(), "complete")
                    self.assertFalse((destination / "partial.txt").exists())
                    timestamp = (destination / "body.txt").stat().st_mtime_ns
                    self.assertEqual(module.main(), 0)
                    self.assertEqual((destination / "body.txt").stat().st_mtime_ns, timestamp)
                    self.assertEqual(archive.read_bytes(), original)

    def test_phase0_and_phase10_ole_detection_uses_bounded_reads(self):
        magic = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
        marker = 'EncryptedPackage'.encode('utf-16-le')
        limit = io.DEFAULT_BUFFER_SIZE

        class BoundedStream(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or size > limit:
                    raise AssertionError(f'unbounded document read: {size}')
                return super().read(size)

        paths = (
            HERE / 'transform/01_transform_doc_to_docx.py',
            HERE.parent / 'phase-10/data-collection/03_transform_meeting.py',
        )
        for path in paths:
            tree = ast.parse(path.read_text())
            function = next(node for node in tree.body
                            if isinstance(node, ast.FunctionDef) and node.name == 'ole_named_docx')
            namespace = {'Path': Path, 'io': io, 'OLE_MAGIC': magic}
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
            for body, expected in (
                (b'ordinary bytes', None),
                (magic + b'x' * (2 * limit), 'word97'),
                (magic + marker, 'irm'),
                (magic + b'x' * (limit - 15) + marker + b'z' * limit, 'irm'),
                (magic + b'x' * (3 * limit) + marker, 'irm'),
            ):
                with self.subTest(path=path.relative_to(HERE.parent), expected=expected, size=len(body)):
                    source = types.SimpleNamespace(open=lambda mode: BoundedStream(body))
                    self.assertEqual(namespace['ole_named_docx'](source), expected)

    @unittest.skipUnless(WG == "RAN3", "RAN3 phase-10 bounded nested ZIP inspection")
    def test_phase10_nested_zip_streams_and_cleans_payloads_on_failure(self):
        import shutil
        import zlib
        from functools import lru_cache

        namespace = dict(Path=Path, zipfile=zipfile, io=io, tempfile=tempfile,
                         shutil=shutil, zlib=zlib, lru_cache=lru_cache)
        functions('../phase-10/data-collection/03_transform_meeting.py',
                  ['infos_member_names', 'archive_member_names', 'nested_member_names'], namespace)
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, 'w') as archive:
            archive.writestr('document.docx', b'small synthetic document')
        source = self.root / 'outer.zip'
        with zipfile.ZipFile(source, 'w') as archive:
            archive.writestr('inner.zip', inner.getvalue())
        previous = source.read_bytes()
        real_temporary_file = tempfile.TemporaryFile

        for fault in (None, OSError('copy failed'), KeyboardInterrupt()):
            with self.subTest(fault=type(fault).__name__):
                payloads = []

                def temporary_file(*args, **kwargs):
                    handle = real_temporary_file(*args, **kwargs)
                    payloads.append(handle)
                    return handle

                namespace['nested_member_names'].cache_clear()
                copying = (patch.object(shutil, 'copyfileobj', side_effect=fault)
                           if fault is not None else nullcontext())
                try:
                    with patch.object(tempfile, 'TemporaryFile', side_effect=temporary_file), \
                         patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('whole nested member read')), \
                         copying:
                        if isinstance(fault, KeyboardInterrupt):
                            with self.assertRaises(KeyboardInterrupt):
                                namespace['nested_member_names'](source, ('inner',))
                        else:
                            result = namespace['nested_member_names'](source, ('inner',))
                            self.assertEqual(result, None if fault else frozenset({'document.docx'}))
                finally:
                    self.assertTrue(all(handle.closed for handle in payloads))
                    self.assertEqual(source.read_bytes(), previous)

    @unittest.skipUnless(WG == "RAN3", "RAN3 phase-10 native publication")
    def test_phase10_native_replacement_preserves_previous_bytes_on_error(self):
        path = HERE.parent / 'phase-10/data-collection/03_transform_meeting.py'
        spec = importlib.util.spec_from_file_location('actual_phase10_native_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        meeting = self.root / 'TSGR3_1'
        meeting.mkdir()
        source, output = meeting / 'native.doc', meeting / 'native.docx'

        def write_docx(target, body):
            with zipfile.ZipFile(target, 'w') as container:
                container.writestr('word/document.xml', f'<document>{body}</document>')
                application = 'Microsoft Office Word' if target == source else 'LibreOffice'
                container.writestr('docProps/app.xml', f'<Application>{application}</Application>')

        with (patch.object(module, '_configure_wg'), patch.object(module, 'DERIVED_DIR', self.root),
              patch.object(module, 'check_libreoffice', return_value='unused-soffice'),
              patch.object(sys, 'argv', [str(path), meeting.name])):
            for error in (OSError, KeyboardInterrupt):
                write_docx(source, 'original')
                write_docx(output, 'previous')
                original, previous = source.read_bytes(), output.read_bytes()
                with self.subTest(error=error.__name__), \
                        patch.object(module, 'link_or_copy', side_effect=error('synthetic staging failure')):
                    if error is KeyboardInterrupt:
                        with self.assertRaises(KeyboardInterrupt):
                            module.main()
                    else:
                        self.assertEqual(module.main(), 1)
                    self.assertEqual(source.read_bytes(), original)
                    self.assertTrue(output.exists())
                    self.assertEqual(output.read_bytes(), previous)
            for fallback in (False, True):
                (meeting / 'native.doc.docx').unlink(missing_ok=True)
                write_docx(output, 'previous')
                link = (patch.object(Path, 'hardlink_to', side_effect=OSError('hard links unavailable'))
                        if fallback else nullcontext())
                with self.subTest(copy_fallback=fallback), link:
                    self.assertEqual(module.main(), 0)
                    self.assertEqual(output.read_bytes(), source.read_bytes())
                    self.assertEqual(set(meeting.iterdir()), {source, output})
                    self.assertEqual(module.main(), 0)
                    self.assertEqual(set(meeting.iterdir()), {source, output})

    @unittest.skipUnless(WG == "RAN3", "RAN3 phase-10 DOCX integrity")
    def test_phase10_rejects_corrupt_reused_and_native_docx(self):
        path = HERE.parent / 'phase-10/data-collection/03_transform_meeting.py'
        spec = importlib.util.spec_from_file_location('actual_phase10_integrity_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        source, output = self.root / 'input.doc', self.root / 'output.docx'
        source.write_bytes(b'synthetic conversion input')
        with patch.object(module.subprocess, 'Popen') as process:
            for kind in ('missing', 'xml', 'crc'):
                with zipfile.ZipFile(output, 'w') as container:
                    if kind != 'missing':
                        container.writestr('word/document.xml', '<document>' if kind == 'xml'
                                           else '<document>validbody</document>')
                if kind == 'crc':
                    output.write_bytes(output.read_bytes().replace(b'validbody', b'wrongbody'))
                original = (source.read_bytes(), output.read_bytes())
                with self.subTest(kind=kind):
                    self.assertEqual(module.convert_to_docx(source, output, 'unused-soffice'),
                                     module.OUTCOME_ERROR)
                    self.assertEqual((source.read_bytes(), output.read_bytes()), original)
            with zipfile.ZipFile(output, 'w') as container:
                container.writestr('word/document.xml', '<document/>')
            valid = output.read_bytes()
            self.assertEqual(module.convert_to_docx(source, output, 'unused-soffice'), module.OUTCOME_OK)
            self.assertEqual(output.read_bytes(), valid)
            process.assert_not_called()
        meeting = self.root / 'TSGR3_1'
        meeting.mkdir()
        native = meeting / 'native.doc'
        with zipfile.ZipFile(native, 'w') as container:
            container.writestr('word/document.xml', '<document>')
        original = native.read_bytes()
        with (patch.object(module, '_configure_wg'), patch.object(module, 'DERIVED_DIR', self.root),
              patch.object(module, 'check_libreoffice', return_value='unused-soffice'),
              patch.object(sys, 'argv', [str(path), meeting.name])):
            self.assertEqual(module.main(), 1)
            self.assertEqual(native.read_bytes(), original)
            self.assertEqual(set(meeting.iterdir()), {native})

    @unittest.skipUnless(WG == "RAN1", "RAN1 aggregate statistics interface")
    def test_transform_requires_selected_inputs_and_resets_rerun_counts(self):
        path = HERE / 'transform/01_transform_doc_to_docx.py'
        spec = importlib.util.spec_from_file_location('actual_transform_boundary_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cr, meetings, logs = (self.root / name for name in ('cr/derived', 'meetings/derived', 'logs'))

        def run(target):
            with patch.object(sys, 'argv', ['transform', '--target', target, '--workers', '1']):
                return module.main()

        with (patch.object(module, 'CR_DERIVED_DIR', cr), patch.object(module, 'MEETING_DERIVED_DIR', meetings),
              patch.object(module, 'PROJECT_ROOT', self.root), patch.object(module, 'LOG_DIR', logs),
              patch.object(module, 'check_libreoffice', return_value=True) as available,
              patch.object(module, 'ProcessPoolExecutor', ThreadPoolExecutor)):
            self.assertEqual(run('all'), 1)
            available.assert_not_called()
            cr.mkdir(parents=True)
            self.assertEqual(run('change-requests'), 1)
            (cr / 'Rel-18').mkdir()
            meetings.mkdir(parents=True)
            self.assertEqual(run('meetings'), 1)
            document = meetings / 'native.doc'
            with zipfile.ZipFile(document, 'w') as container:
                container.writestr('word/document.xml', '<document/>')
            original = document.read_bytes()
            for _ in range(2):
                self.assertEqual(run('meetings'), 0)
                self.assertEqual(module.stats['total_files'], 1)
                self.assertEqual(document.read_bytes(), original)
                self.assertTrue(document.with_suffix('.docx').samefile(document))
            self.assertEqual(run('all'), 0)
            previous = (logs / 'transform_stats.json').read_bytes()
            with patch.object(module, 'MEETING_DERIVED_DIR', self.root / 'absent'):
                self.assertEqual(run('meetings'), 1)
            self.assertEqual((logs / 'transform_stats.json').read_bytes(), previous)

    @unittest.skipUnless(WG == "RAN1", "RAN1 aggregate statistics interface")
    def test_transform_rejects_corrupt_reused_and_native_docx_preserving_bytes(self):
        path = HERE / 'transform/01_transform_doc_to_docx.py'
        spec = importlib.util.spec_from_file_location('actual_transform_docx_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        meetings = self.root / 'meetings/derived'
        meetings.mkdir(parents=True)
        source, output = meetings / 'sample.doc', meetings / 'sample.docx'
        source.write_bytes(b'synthetic native conversion input')

        def write_docx(target, document=None):
            with zipfile.ZipFile(target, 'w') as container:
                container.writestr('docProps/app.xml', '<Application>LibreOffice</Application>')
                if document is not None:
                    container.writestr('word/document.xml', document)

        with (patch.object(module, 'MEETING_DERIVED_DIR', meetings),
              patch.object(module, 'PROJECT_ROOT', self.root), patch.object(module, 'LOG_DIR', self.root / 'logs'),
              patch.object(module, 'check_libreoffice', return_value=True),
              patch.object(module, 'ProcessPoolExecutor', ThreadPoolExecutor),
              patch.object(sys, 'argv', ['transform', '--target', 'meetings', '--workers', '1']),
              patch.object(module.subprocess, 'Popen') as process):
            for kind in ('missing', 'xml', 'crc'):
                write_docx(output, None if kind == 'missing' else '<document>validbody</document>')
                if kind == 'xml':
                    write_docx(output, '<document>')
                elif kind == 'crc':
                    output.write_bytes(output.read_bytes().replace(b'validbody', b'wrongbody'))
                original = (source.read_bytes(), output.read_bytes())
                self.assertEqual(module.main(), 1, kind)
                self.assertEqual(len(module.stats['errors']), 1)
                self.assertEqual(original, (source.read_bytes(), output.read_bytes()))
            write_docx(output, '<document/>')
            good = output.read_bytes()
            for _ in range(2):
                self.assertEqual(module.main(), 0)
                self.assertEqual(module.stats['skipped_already_converted'], 1)
                self.assertEqual(output.read_bytes(), good)
            source.unlink()
            write_docx(output, '<document>')
            invalid = output.read_bytes()
            self.assertEqual(module.main(), 1)
            self.assertEqual(output.read_bytes(), invalid)
            write_docx(output, '<document/>')
            self.assertEqual(module.main(), 0)
            process.assert_not_called()

    @unittest.skipUnless(WG in {"RAN2", "RAN3"}, "RAN2/RAN3 target statistics interface")
    def test_transform_target_inputs_and_docx_integrity_preserve_rerun_bytes(self):
        path = HERE / 'transform/01_transform_doc_to_docx.py'
        spec = importlib.util.spec_from_file_location('actual_transform_target_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        meetings, cr, logs = (self.root / name for name in ('meetings', 'cr', 'logs'))
        with (patch.object(module, 'TARGETS', {'meetings': meetings, 'change-requests': cr}),
              patch.object(module, 'LOG_DIR', logs),
              patch.object(module, 'check_libreoffice', return_value=True) as available,
              patch.object(module, 'ProcessPoolExecutor', ThreadPoolExecutor),
              patch.object(module.subprocess, 'Popen') as process,
              patch.object(sys, 'argv', ['transform', '--target', 'meetings', '--workers', '1'])):
            self.assertEqual(module.main(), 1)
            meetings.mkdir()
            self.assertEqual(module.main(), 1)
            available.assert_not_called()
            self.assertFalse(logs.exists())
            source, output = meetings / 'sample.doc', meetings / 'sample.docx'
            source.write_bytes(b'synthetic native source')

            def write_docx(document):
                with zipfile.ZipFile(output, 'w') as container:
                    container.writestr('docProps/app.xml',
                                       '<Properties><Application>LibreOffice</Application></Properties>')
                    if document is not None:
                        container.writestr('word/document.xml', document)

            for kind in ('missing', 'xml', 'crc'):
                write_docx(None if kind == 'missing' else '<document>validbody</document>')
                if kind == 'xml':
                    write_docx('<document>')
                elif kind == 'crc':
                    output.write_bytes(output.read_bytes().replace(b'validbody', b'wrongbody'))
                original = (source.read_bytes(), output.read_bytes())
                self.assertFalse(module.convert_doc_to_docx(source, output)['success'])
                self.assertFalse(module.copy_docx(output, output)['success'])
                self.assertEqual(module.main(), 1)
                self.assertEqual(original, (source.read_bytes(), output.read_bytes()))
            write_docx('<document/>')
            good = output.read_bytes()
            for _ in range(2):
                self.assertEqual(module.main(), 0)
                self.assertEqual(output.read_bytes(), good)
            source.unlink()
            self.assertEqual(module.main(), 0)
            report = next(logs.glob('transform_stats_*.json'))
            previous = report.read_bytes()
            with patch.object(sys, 'argv', ['transform', '--target', 'all']):
                self.assertEqual(module.main(), 1)
            self.assertEqual(report.read_bytes(), previous)
            process.assert_not_called()

    def _all_transform_modules(self):
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path.copy())
        for wg in (f"RAN{i}" for i in range(1, 6)):
            path = Path(__file__).resolve().parents[2] / wg / 'phase-0/transform/01_transform_doc_to_docx.py'
            spec = importlib.util.spec_from_file_location(f'actual_transform_{wg}_{self._testMethodName}', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            directory = self.root / wg
            directory.mkdir()
            yield wg, module, directory

    def test_native_docx_replacement_preserves_previous_bytes_on_interruption(self):
        for wg, module, directory in self._all_transform_modules():
            source, output = directory / 'native.doc', directory / 'native.docx'
            for target, body in ((source, 'original'), (output, 'previous')):
                with zipfile.ZipFile(target, 'w') as container:
                    container.writestr('word/document.xml', f'<document>{body}</document>')
            output.chmod(0o640)
            original, previous = source.read_bytes(), output.read_bytes()
            with (patch.object(module, 'is_own_derivative', return_value=True),
                  patch.object(module, 'is_libreoffice_output', return_value=True)):
                for error in (OSError, KeyboardInterrupt):
                    for stage in ('copy', 'fsync', 'replace', 'link-replace'):
                        def partial_copy(src, dest):
                            Path(dest).write_bytes(b'partial')
                            raise error('synthetic interrupted copy')
                        if stage == 'copy':
                            fail = patch.object(module.shutil, 'copy2', side_effect=partial_copy)
                        else:
                            operation = 'replace' if stage == 'link-replace' else stage
                            fail = patch.object(module.os, operation, side_effect=error('synthetic interruption'))
                        link = (patch.object(Path, 'hardlink_to', side_effect=OSError('cross device'))
                                if stage != 'link-replace' else nullcontext())
                        with self.subTest(wg=wg, error=error.__name__, stage=stage), fail, link:
                            if error is KeyboardInterrupt:
                                with self.assertRaises(KeyboardInterrupt):
                                    module.copy_docx(source, output)
                            else:
                                self.assertFalse(module.copy_docx(source, output)['success'])
                        self.assertEqual(source.read_bytes(), original)
                        self.assertEqual(output.read_bytes(), previous)
                        self.assertEqual(output.stat().st_mode & 0o777, 0o640)
                        self.assertEqual(set(directory.iterdir()), {source, output})
                self.assertTrue(module.copy_docx(source, output)['success'])
                self.assertTrue(output.samefile(source))
                self.assertTrue(module.copy_docx(source, output)['skipped'])
                output.unlink()
                with zipfile.ZipFile(output, 'w') as container:
                    container.writestr('word/document.xml', '<document>previous</document>')
                with patch.object(Path, 'hardlink_to', side_effect=OSError('cross device')):
                    self.assertTrue(module.copy_docx(source, output)['copied'])
                self.assertFalse(output.samefile(source))
                self.assertEqual(output.read_bytes(), original)
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(set(directory.iterdir()), {source, output})

    def test_all_wg_native_and_reused_docx_require_crc_and_xml_validation(self):
        for wg, module, directory in self._all_transform_modules():
            source, output = directory / 'source.doc', directory / 'output.docx'
            source.write_bytes(b'synthetic native conversion input')

            def write_docx(target, document):
                with zipfile.ZipFile(target, 'w') as container:
                    container.writestr('docProps/app.xml', '<Application>Microsoft Office Word</Application>')
                    if document is not None:
                        container.writestr('word/document.xml', document)

            native = directory / 'native.doc'
            write_docx(native, '<document>original</document>')
            native_bytes = native.read_bytes()
            with patch.object(module.subprocess, 'Popen') as process:
                for kind in ('missing', 'xml', 'crc'):
                    write_docx(output, None if kind == 'missing' else '<document>validbody</document>')
                    if kind == 'xml':
                        write_docx(output, '<document>')
                    elif kind == 'crc':
                        output.write_bytes(output.read_bytes().replace(b'validbody', b'wrongbody'))
                    previous = source.read_bytes(), output.read_bytes(), native.read_bytes()
                    with self.subTest(wg=wg, kind=kind), \
                            patch.object(module, 'is_own_derivative', return_value=False):
                        self.assertFalse(module.convert_doc_to_docx(source, output)['success'])
                        self.assertFalse(module.copy_docx(output, output)['success'])
                        self.assertFalse(module.copy_docx(native, output)['success'])
                    self.assertEqual((source.read_bytes(), output.read_bytes(), native.read_bytes()), previous)
                write_docx(output, '<document>previous</document>')
                valid_output = output.read_bytes()
                self.assertTrue(module.convert_doc_to_docx(source, output)['skipped'])
                for kind in ('not-zip', 'xml', 'crc'):
                    native.write_bytes(native_bytes)
                    if kind == 'not-zip':
                        native.write_bytes(b'not a DOCX archive')
                    elif kind == 'xml':
                        write_docx(native, '<document>')
                    else:
                        native.write_bytes(native.read_bytes().replace(b'original', b'corrupt!'))
                    invalid_native = native.read_bytes()
                    absent = directory / 'absent.docx'
                    with self.subTest(wg=wg, invalid_native=kind):
                        self.assertFalse(module.copy_docx(native, output)['success'])
                        self.assertFalse(module.copy_docx(native, absent)['success'])
                    self.assertEqual(native.read_bytes(), invalid_native)
                    self.assertEqual(output.read_bytes(), valid_output)
                    self.assertFalse(absent.exists())
                process.assert_not_called()
            self.assertEqual(set(directory.iterdir()), {source, output, native})

    def test_all_wg_native_copy_preserves_source_and_user_owned_destinations(self):
        for wg, module, directory in self._all_transform_modules():
            source, output = directory / 'native.doc', directory / 'user.docx'
            for target, body in ((source, 'original'), (output, 'user-owned')):
                with zipfile.ZipFile(target, 'w') as container:
                    container.writestr('word/document.xml', f'<document>{body}</document>')
            previous = source.read_bytes(), output.read_bytes()
            for own, libreoffice in ((False, True), (True, False), (False, False)):
                with (self.subTest(wg=wg, own=own, libreoffice=libreoffice),
                      patch.object(module, 'is_own_derivative', return_value=own),
                      patch.object(module, 'is_libreoffice_output', return_value=libreoffice),
                      patch.object(module, 'link_or_copy') as publish):
                    self.assertTrue(module.copy_docx(source, output)['skipped'])
                    self.assertTrue(module.copy_docx(source, source)['skipped'])
                    publish.assert_not_called()
                self.assertEqual((source.read_bytes(), output.read_bytes()), previous)
            symlink = directory / 'linked.docx'
            symlink.symlink_to(output)
            with self.subTest(wg=wg, destination='symlink'), self.assertRaises(ValueError):
                module.link_or_copy(source, symlink)
            self.assertTrue(symlink.is_symlink())
            self.assertEqual((source.read_bytes(), output.read_bytes()), previous)
            self.assertEqual(set(directory.iterdir()), {source, output, symlink})

    @unittest.skipUnless(WG in {"RAN2", "RAN3"}, "RAN2/RAN3 worker preflight")
    def test_transform_rejects_nonpositive_workers_before_scanning(self):
        namespace = {'argparse': argparse, 'WG': WG, 'datetime': __import__('datetime').datetime,
                     'TARGETS': Mock(), 'check_libreoffice': Mock()}
        functions('transform/01_transform_doc_to_docx.py', ['main'], namespace)
        for workers in ('0', '-1'):
            with self.subTest(workers=workers), patch.object(sys, 'argv', ['transform', '--workers', workers]), \
                    self.assertRaises(SystemExit) as failure:
                namespace['main']()
            self.assertEqual(failure.exception.code, 2)
        self.assertEqual(namespace['TARGETS'].mock_calls, [])
        namespace['check_libreoffice'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
