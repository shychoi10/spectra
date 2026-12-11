#!/usr/bin/env python3
"""Native Word recovery: XML validity, preserved text and publication boundaries.

Spec: common/native_word_conversion.py; retained native Word evidence contract.
Ontology: accepted source text and source SHA precede assertion validation.
Cycle: structural export errors → source-preserving recovery → readback.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_native_word_conversion.py
LLM 호출: 없음. Temporary files and a converter stub only.
"""
import json
import importlib.util
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'scripts/tsg/RAN/formal/common'))
import native_word_conversion as conversion


def docx(path, *, text='<document/>', metadata='<Properties/>'):
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml', text)
        archive.writestr('docProps/app.xml', metadata)


class NativeWordConversionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base/'native.doc'
        self.source.write_bytes(b'preserved native fixture')
        self.produced = self.base/'converted.docx'

    def test_malformed_full_document_is_rejected_even_with_valid_zip(self):
        docx(self.produced, text='<document><paragraph></run></document>')
        with self.assertRaises(ET.ParseError):
            conversion.validate_docx(self.produced)

    def test_malformed_other_part_is_rejected(self):
        docx(self.produced, metadata='<Properties>')
        with self.assertRaises(ET.ParseError):
            conversion.validate_docx(self.produced)

    def test_zip_without_main_document_is_rejected(self):
        with zipfile.ZipFile(self.produced, 'w') as archive:
            archive.writestr('other.xml', '<other/>')
        with self.assertRaises(ValueError):
            conversion.validate_docx(self.produced)

    def test_rendered_comparison_preserves_values_punctuation_and_operators(self):
        self.assertTrue(conversion.require_same_rendered_text('cafe\u0301\t10 ms', 'café 10\nms')['equal'])
        for changed in ('value 11', 'value -10', 'value ≤10', 'value10x'):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                conversion.require_same_rendered_text('value 10', changed)

    def test_valid_direct_export_keeps_its_exact_bytes(self):
        docx(self.produced)
        before = self.produced.read_bytes()
        target = self.base/'published.docx'
        with patch.object(conversion.subprocess, 'Popen', side_effect=AssertionError('Unexpected converter')):
            self.assertIsNone(conversion.publish_validated_conversion(self.produced, target, self.source))
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(self.source.read_bytes(), b'preserved native fixture')
        self.assertFalse(Path(str(target)+'.conversion.json').exists())

    def recovered_process(self, command, **kwargs):
        class Process:
            pid = 2147483647  # 이 대역은 실제 프로세스나 그룹을 만들지 않는다.
            returncode = 0
            stdout = stderr = None
            def wait(instance, timeout=None):
                return instance.returncode
            def communicate(instance, timeout):
                output = Path(command[command.index('--output')+1])
                receipt = Path(command[command.index('--receipt')+1])
                docx(output)
                data = dict(status='verified', sourceSha256=conversion.sha256(self.source),
                            outputSha256=conversion.sha256(output), strictXml=True, redlinesAfter=0,
                            acceptedRenderedText={'equal': True})
                data.update(self.receipt_changes)
                receipt.write_text(json.dumps(data))
                return '', ''
        return Process()

    def test_recovery_publication_keeps_native_and_binds_receipt(self):
        docx(self.produced, text='<malformed>')
        target = self.base/'published.docx'
        self.receipt_changes = {}
        with patch.object(conversion.subprocess, 'Popen', side_effect=self.recovered_process), \
             patch.object(conversion.os, 'getpgid', side_effect=ProcessLookupError), \
             patch.object(conversion.os, 'killpg'):
            result = conversion.publish_validated_conversion(self.produced, target, self.source)
        self.assertEqual(result['sourceSha256'], conversion.sha256(self.source))
        self.assertEqual(result['output'], str(target))
        self.assertTrue(Path(str(target)+'.conversion.json').exists())
        conversion.validate_docx(target)

    def test_false_or_stale_recovery_receipt_cannot_publish(self):
        for changes in ({'sourceSha256': '0'*64}, {'acceptedRenderedText': {'equal': False}},
                        {'redlinesAfter': 1}, {'outputSha256': '0'*64}):
            with self.subTest(changes=changes):
                docx(self.produced, text='<malformed>')
                before = self.produced.read_bytes()
                self.receipt_changes = changes
                target = self.base/'published.docx'
                with patch.object(conversion.subprocess, 'Popen', side_effect=self.recovered_process), \
                     patch.object(conversion.os, 'getpgid', side_effect=ProcessLookupError), \
                     patch.object(conversion.os, 'killpg'):
                    with self.assertRaises(ValueError):
                        conversion.publish_validated_conversion(self.produced, target, self.source)
                self.assertFalse(target.exists())
                self.assertEqual(self.produced.read_bytes(), before)


class ReleaseWordConversionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        path = ROOT/'scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py'
        spec = importlib.util.spec_from_file_location('release_word_fixture', path)
        self.release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.release)
        self.release.PROJECT_ROOT = self.base
        self.source = self.base/'data/corpus/tsg/RAN/formal/TS/RAN1/source/38.100/Rel-19/native.doc'
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b'\xd0\xcf\x11\xe0native fixture')
        self.original = self.source.read_bytes()
        self.target = self.release.output_path(self.source)
        self.target.parent.mkdir(parents=True)
        self.neighbor = self.target.parent/'unrelated.bin'
        self.neighbor.write_bytes(b'preserve unrelated output')

    def fake_converter(self, mode, *, concurrent=None):
        def popen(command, **kwargs):
            directory = Path(command[command.index('--outdir')+1])
            output = directory/self.source.with_suffix('.docx').name
            if mode == 'start_error':
                output.write_bytes(b'partial before start error')
                raise OSError('fake converter start failure')
            class Process:
                pid = -12345
                returncode = 1 if mode == 'failed' else 0
                def communicate(instance, timeout):
                    if mode in ('failed', 'timeout', 'nonzip'):
                        output.write_bytes(b'partial converter output')
                    elif mode == 'bad_crc':
                        docx(output)
                        output.write_bytes(output.read_bytes().replace(b'<document/>', b'<documEnt/>', 1))
                    elif mode == 'bad_part':
                        docx(output, metadata='<Properties>')
                    elif mode == 'empty_xml':
                        docx(output, text='')
                    elif mode == 'malformed_xml':
                        docx(output, text='<document>')
                    elif mode == 'empty':
                        output.write_bytes(b'')
                    elif mode == 'missing_main':
                        with zipfile.ZipFile(output, 'w') as archive:
                            archive.writestr('other.xml', '<other/>')
                    elif mode != 'missing':
                        docx(output)
                    if concurrent is not None:
                        concurrent()
                    if mode == 'timeout':
                        raise subprocess.TimeoutExpired(command, timeout)
                    return '', 'fake converter failure' if mode == 'failed' else ''
                def kill(instance):
                    pass
                def wait(instance, timeout=None):
                    return instance.returncode
            return Process()
        return popen

    def assert_preserved(self):
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(self.neighbor.read_bytes(), b'preserve unrelated output')
        self.assertEqual(sorted(p.name for p in self.target.parent.iterdir()),
                         sorted(['unrelated.bin'] + (['native.docx'] if self.target.exists() else [])))

    def test_release_failed_partial_is_retryable_and_never_published(self):
        for mode in ('failed', 'timeout', 'start_error', 'nonzip', 'bad_crc', 'bad_part', 'empty_xml',
                     'malformed_xml', 'empty', 'missing', 'missing_main'):
            with self.subTest(mode=mode):
                self.target.unlink(missing_ok=True)
                with patch.object(self.release.subprocess, 'Popen', side_effect=self.fake_converter(mode)), \
                        patch.object(self.release.os, 'killpg'), patch.object(self.release.os, 'getpgid', return_value=1):
                    result = self.release.convert_one(str(self.source))
                expected = 'timeout' if mode == 'timeout' else 'error' if mode == 'start_error' else 'fail'
                self.assertEqual(result['status'], expected)
                self.assertFalse(self.target.exists())
                self.assertEqual(self.release.find_doc_files('RAN1'), [self.source])
                self.assert_preserved()
                with patch.object(self.release.subprocess, 'Popen', side_effect=self.fake_converter('valid')):
                    self.assertEqual(self.release.convert_one(str(self.source))['status'], 'ok')
                conversion.validate_docx(self.target)
                self.target.unlink()

    def test_release_existing_invalid_is_reported_without_modification(self):
        for raw in (b'', b'old partial'):
            with self.subTest(raw=raw):
                self.target.write_bytes(raw)
                with patch.object(self.release.subprocess, 'Popen', side_effect=AssertionError('Existing target modified')):
                    result = self.release.convert_one(str(self.source))
                self.assertEqual(result['status'], 'fail')
                self.assertEqual(self.target.read_bytes(), raw)
                self.assertEqual(self.release.find_doc_files('RAN1'), [self.source])
                self.assert_preserved()
        docx(self.target, text='<document>')
        old = self.target.read_bytes()
        self.assertEqual(self.release.convert_one(str(self.source))['status'], 'fail')
        self.assertEqual(self.target.read_bytes(), old)
        self.target.unlink()
        companion = self.source.with_suffix('.docx')
        companion.write_bytes(b'partial shipped counterpart')
        self.assertEqual(self.release.find_doc_files('RAN1'), [self.source])
        docx(companion)
        self.assertEqual(self.release.find_doc_files('RAN1'), [])

    def test_release_success_and_named_copy_are_stable(self):
        with patch.object(self.release.subprocess, 'Popen', side_effect=self.fake_converter('valid')):
            self.assertEqual(self.release.convert_one(str(self.source))['status'], 'ok')
        before = self.target.read_bytes()
        conversion.validate_docx(self.target)
        with patch.object(self.release.subprocess, 'Popen', side_effect=AssertionError('Already complete')):
            self.assertEqual(self.release.convert_one(str(self.source))['status'], 'skip')
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(self.release.find_doc_files('RAN1'), [])
        self.assert_preserved()
        self.target.unlink()
        docx(self.source)
        self.original = self.source.read_bytes()
        link = self.release.os.link
        for fallback in (False, True):
            with self.subTest(copy_fallback=fallback):
                def named_link(source, destination):
                    if fallback and Path(source) == self.source:
                        raise OSError('Fake cross-device source link')
                    return link(source, destination)
                with patch.object(self.release.subprocess, 'Popen', side_effect=AssertionError('Named OOXML reencoded')), \
                        patch.object(self.release.os, 'link', side_effect=named_link):
                    result = self.release.convert_one(str(self.source))
                self.assertEqual(result, {'doc': str(self.source), 'status': 'ok', 'named_only': True})
                self.assertEqual(self.target.read_bytes(), self.original)
                self.assert_preserved()
                self.target.unlink()

    def test_release_concurrent_output_is_never_overwritten(self):
        foreign = b'other session output'
        with patch.object(self.release.subprocess, 'Popen',
                          side_effect=self.fake_converter('valid', concurrent=lambda: self.target.write_bytes(foreign))):
            result = self.release.convert_one(str(self.source))
        self.assertEqual(result['status'], 'error')
        self.assertEqual(self.target.read_bytes(), foreign)
        self.assert_preserved()
        self.target.unlink()
        docx(self.source)
        self.original = self.source.read_bytes()
        link = self.release.os.link
        def raced_link(source, destination):
            if Path(destination) == self.target:
                self.target.write_bytes(foreign)
            return link(source, destination)
        with patch.object(self.release.os, 'link', side_effect=raced_link):
            result = self.release.convert_one(str(self.source))
        self.assertEqual(result['status'], 'error')
        self.assertEqual(self.target.read_bytes(), foreign)
        self.assert_preserved()


class ReleaseSlotCaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        phase0 = ROOT / 'scripts/tsg/RAN/formal/common/phase-0'
        with patch.object(sys, 'path', [str(phase0), *sys.path]):
            import ts_release_slots
            import ts_cover_metadata
            import transform_ts_doc_to_docx
        self.slots = ts_release_slots
        self.cover = ts_cover_metadata
        self.release = transform_ts_doc_to_docx
        root = patch.object(self.release, 'PROJECT_ROOT', self.base)
        root.start()
        self.addCleanup(root.stop)

    def release_dir(self, wg):
        path = self.base / f'data/corpus/tsg/RAN/formal/TS/{wg}/source/38.100/Rel-19'
        path.mkdir(parents=True)
        return path

    def test_mixed_case_body_files_keep_release_in_scope_for_every_wg(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                directory = self.release_dir(wg)
                bodies = [directory / name for name in ('body_s1.docx', 'body_s2.DOCX', 'body_s3.DoCx')]
                for path in bodies:
                    docx(path)
                cover = directory / 'body_cover.DOCX'
                docx(cover)
                (directory / 'directory.DOCX').mkdir()
                before = {path: path.read_bytes() for path in (*bodies, cover)}
                self.assertEqual(self.slots.release_docx(directory), sorted([*bodies, cover]))
                self.assertEqual(self.slots.body_parts(directory), bodies)
                scope = self.slots.release_scope(directory.parent.parent, self.slots.body_parts)
                self.assertEqual(scope.pairs, [('38.100', 'Rel-19', directory)])
                self.assertEqual(scope.scope_specs, {'38.100'})
                self.assertEqual(scope.skipped, [])
                self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_extension_aliases_preserve_source_and_existing_lowercase_priority(self):
        directory = self.release_dir('RAN1')
        derived = self.slots.twin_slot(directory)
        derived.mkdir(parents=True)
        source = directory / 'shared.DOCX'
        lower, upper = directory / 'same.docx', directory / 'same.DOCX'
        distinct = [directory / 'Title.DOCX', directory / 'title.docx']
        for path in (source, lower, upper, *distinct, derived / 'shared.docx'):
            docx(path)
        (directory / 'folder.docx').mkdir()
        self.assertEqual(self.slots.release_docx(directory), sorted([source, lower, *distinct]))
        self.assertTrue(upper.is_file())
        self.assertTrue((derived / 'shared.docx').is_file())

    def test_native_discovery_and_existing_counterparts_accept_case_without_converter(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                directory = self.release_dir(wg)
                originals = [directory / 'first.DOC', directory / 'second.doc']
                for path in originals:
                    path.write_bytes(b'synthetic native input')
                (directory / 'folder.DOC').mkdir()
                (directory / 'folder.doc').mkdir()
                before = {path: path.read_bytes() for path in originals}
                self.assertEqual(self.release.find_doc_files(wg), originals)
                self.assertEqual(self.release.output_path(originals[0]).name, 'first.docx')
                docx(directory / 'first.DoCx')
                self.assertEqual(self.release.find_doc_files(wg), [originals[1]])
                derived = self.slots.twin_slot(directory)
                derived.mkdir(parents=True)
                docx(derived / 'second.DOCX')
                self.assertEqual(self.release.find_doc_files(wg), [])
                (directory / 'second.docx').write_bytes(b'invalid shipped companion')
                self.assertEqual(self.release.find_doc_files(wg), [])
                self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_orphan_cleanup_uses_surviving_native_case_and_exact_removal_names(self):
        directory = self.release_dir('RAN1')
        derived = self.slots.twin_slot(directory)
        derived.mkdir(parents=True)
        for name in ('keep.DOC', 'remove.DOC', 'both.doc', 'both.DOC'):
            (directory / name).write_bytes(b'synthetic native input')
        for name in ('keep.DocX', 'remove.DOCX', 'both.DOCX', 'orphan.docx'):
            docx(derived / name)
        (derived / 'directory.DOCX').mkdir()
        self.assertEqual(self.slots.orphan_conversions(directory, {'remove.DOC', 'both.doc'}),
                         [derived / 'orphan.docx', derived / 'remove.DOCX'])

    def test_uppercase_named_ooxml_publishes_without_converter_or_source_rename(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                directory = self.release_dir(wg)
                source = directory / 'body.DOC'
                docx(source)
                before = source.read_bytes()
                target = self.release.output_path(source)
                with patch.object(self.release.subprocess, 'Popen', side_effect=AssertionError('Unexpected converter')):
                    self.assertEqual(self.release.convert_one(str(source)),
                                     {'doc': str(source), 'status': 'ok', 'named_only': True})
                self.assertEqual(source.read_bytes(), before)
                self.assertEqual(target.name, 'body.docx')
                self.assertEqual(target.read_bytes(), before)
                self.assertEqual(self.slots.release_docx(directory), [target])
                self.assertEqual(self.release.find_doc_files(wg), [])

    def test_cover_selection_and_reading_keep_actual_uppercase_filename(self):
        directory = self.release_dir('RAN1')
        path = directory / 'body.DOCX'
        docx(path, text='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                       '<w:body><w:p><w:r><w:t>3GPP TS 38.100 V19.0.0</w:t></w:r></w:p>'
                       '<w:p><w:r><w:t>(Release 19)</w:t></w:r></w:p></w:body></w:document>')
        before = path.read_bytes()
        self.assertEqual(self.cover._find_doc(directory), path)
        self.assertEqual(self.cover.cover_release(path), 'Rel-19')
        self.assertEqual(self.cover.cover_version(path), '19.0.0')
        self.assertEqual(path.read_bytes(), before)
        path.unlink()
        native = directory / 'body.DOC'
        native.write_bytes(b'synthetic native input')
        (directory / 'directory.doc').mkdir()
        self.assertEqual(self.cover._find_doc(directory), native)
        self.assertIsNone(self.cover._find_doc(directory / 'missing'))



if __name__ == '__main__':
    unittest.main()
