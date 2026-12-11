#!/usr/bin/env python3
"""test_capability_source_bootstrap.py — first-install source ledger contracts.

Spec: selected edition, producer-owned rows and exclusive publication.
Ontology: literal row members retain their complete source and NOTE context.
Cycle: synthetic Word source → bootstrap → actual native_chunks → fenced replay.
배경: first installation derives evidence without an existing database or ledger.
사용: python -B -m unittest discover -s scripts/common/ontology -p test_capability_source_bootstrap.py.
LLM 호출: 없음. Small synthetic DOCX files only; tokenizer is an in-memory stub.
"""
from __future__ import annotations

import json
import hashlib
import io
from contextlib import redirect_stdout
from zipfile import ZipFile
from lxml import etree
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from docx.enum.style import WD_STYLE_TYPE

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common/phase-7'),
               str(ROOT / 'scripts/tsg/RAN/formal/common')]
import capability_source_bootstrap as bootstrap
import capability_source_rows as native


def sample(path, *, version='19.0.0', heading=True, ambiguous=False,
           label='featureOne-r19', repeat_header=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    document.add_paragraph(f'3GPP TS 38.306 V{version}')
    role = document.styles.add_style('NativeScriptRole', WD_STYLE_TYPE.CHARACTER)
    role.font.superscript = True

    def table():
        value = document.add_table(rows=3, cols=5)
        for cell, text in zip(value.rows[0].cells,
                              ['Definitions for parameters', 'Per', 'M', 'E-UTRA', 'NR']):
            cell.text = text
        for cell, text in zip(value.rows[1].cells,
                              [label + '\nComplete native definition.', 'UE', 'No', '', 'Yes']):
            cell.text = text
        value.cell(1, 0).paragraphs[-1].add_run('1').style = role
        for cell, text in zip(value.rows[2].cells,
                              ['featureTwo,featureThree-r19\nValues n6, n16 respectively.',
                               'UE', 'No', 'Yes', 'Yes']):
            cell.text = text
        if repeat_header:
            for cell, text in zip(value.add_row().cells,
                                  ['Definitions for parameters', 'Per', 'M', 'E-UTRA', 'NR']):
                cell.text = text
            for cell, text in zip(value.add_row().cells,
                                  ['featureFour\nA complete second definition.', 'UE', 'No', '', 'Yes']):
                cell.text = text
        return value

    if heading:
        document.add_paragraph('4.2.7 Native capability definitions', style='Heading 3')
    table()
    document.add_paragraph('NOTE 1: The complete shared row retains its governing context.')
    if ambiguous:
        document.add_paragraph('4.2.8 Another owner', style='Heading 3')
        table()
    document.save(path)
    root = next(parent.parent for parent in path.parents if parent.name == 'data')
    with ZipFile(path) as archive:
        tree = etree.fromstring(archive.read('word/document.xml'))
    table_xml = tree.findall('.//{' + bootstrap.d.W_NS + '}tbl')[0]
    scope = {'schema': 1, 'wg': 'RAN2', 'spec': '38.306', 'records': [{
        'sourcePath': path.relative_to(root).as_posix(),
        'sourceSHA256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'table': 0, 'sourceTableXMLSHA256': hashlib.sha256(etree.tostring(table_xml)).hexdigest(),
        'noteSourcePlain': 'NOTE 1: The complete shared row retains its governing context.',
        'rows': [{'acceptedRow': 2, 'nativeLabel': 'featureTwo,featureThree-r19'}]}]}
    scopes = bootstrap._note_scope_path(root, 'RAN2', '38.306')
    scopes.parent.mkdir(parents=True, exist_ok=True)
    scopes.write_text(json.dumps(scope))


class CapabilitySourceBootstrapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-capability-bootstrap-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'data/corpus/tsg/RAN/formal/TS/RAN2/source/38.306/Rel-19/38306-j00.docx'
        sample(self.source)
        self.path = native.ledger_path(self.root)
        self.tokenizer = patch.object(native, 'count_tokens', side_effect=lambda text: len(text.split()))
        self.tokenizer.start()
        self.addCleanup(self.tokenizer.stop)

    def no_temporary_ledgers(self):
        self.assertEqual([], list(self.root.rglob('.capability-source-*.tmp')))

    def test_fresh_source_builds_exact_native_rows_and_reuses_original_bytes(self):
        source_before = self.source.read_bytes()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.path, bootstrap.prepare(self.root))
        raw, inode = self.path.read_bytes(), self.path.stat().st_ino
        ledger = json.loads(raw)
        self.assertEqual(bootstrap.KIND, ledger['kind'])
        self.assertEqual(('19.0.0', 'Rel-19'), (ledger['source']['version'], ledger['source']['release']))
        self.assertEqual((2, 1), (ledger['expectedSourceRows'], ledger['expectedSourceTables']))
        chunks = native.native_chunks(self.root)
        self.assertEqual(2, len(chunks))
        self.assertEqual(['featureOne-r19'], chunks[0]['capability']['members'])
        self.assertEqual(['featureTwo', 'featureThree-r19'], chunks[1]['capability']['members'])
        self.assertIn('n6, n16 respectively.', chunks[1]['text'])
        self.assertNotIn('NOTE 1:', chunks[0]['text'])
        self.assertIn('NOTE 1: The complete shared row retains its governing context.', chunks[1]['text'])
        self.assertIn('<sup>1</sup>', chunks[0]['text'])
        self.assertIn(' |  | ', chunks[0]['text'])
        self.assertTrue(all(c['parentSectionId'] == '38.306-4.2.7' for c in chunks))
        self.assertTrue(all(c['capability']['source']['sourceSHA256'] == ledger['source']['sha256'] for c in chunks))
        self.assertNotEqual(ledger['records'][0]['sourceBaseRowSHA256'],
                            ledger['records'][0]['sourceSearchRowSHA256'])
        bootstrap.prepare(self.root)
        self.assertEqual(raw, self.path.read_bytes())
        self.assertEqual(inode, self.path.stat().st_ino)
        self.assertEqual(source_before, self.source.read_bytes())
        self.no_temporary_ledgers()

    def test_fresh_cli_dry_run_replays_native_rows_without_publishing(self):
        import p1_1c_extract_capability_rows as producer
        before = {str(p.relative_to(self.root)): p.read_bytes()
                  for p in self.root.rglob('*') if p.is_file()}
        with patch.object(producer, 'PROJECT_ROOT', self.root), \
             patch.object(sys, 'argv', ['capabilities', '--wg', 'RAN2', '--spec', '38.306']), \
             patch.object(bootstrap, '_publish', side_effect=AssertionError('dry-run publication')), \
             patch.object(producer, 'native_chunks', wraps=native.native_chunks) as replay, \
             patch.object(producer, 'QdrantClient', side_effect=AssertionError('dry-run Qdrant')) as client, \
             patch.object(producer, 'local_encoder_for', side_effect=AssertionError('dry-run encoder')) as encoder, \
             redirect_stdout(io.StringIO()) as output:
            producer.main()
        self.assertIn('capability 행: 2', output.getvalue())
        replay.assert_called_once()
        temporary_manifest = replay.call_args.kwargs['manifest']
        self.assertFalse(temporary_manifest.exists())
        self.assertFalse(self.path.exists())
        self.assertEqual(before, {str(p.relative_to(self.root)): p.read_bytes()
                                 for p in self.root.rglob('*') if p.is_file()})
        client.assert_not_called()
        encoder.assert_not_called()

    def test_fresh_cli_dry_run_rejects_unresolved_note_scope_without_publication(self):
        import p1_1c_extract_capability_rows as producer
        bootstrap._note_scope_path(self.root, 'RAN2', '38.306').unlink()
        with patch.object(producer, 'PROJECT_ROOT', self.root), \
             patch.object(sys, 'argv', ['capabilities', '--wg', 'RAN2', '--spec', '38.306']), \
             patch.object(bootstrap, '_publish', side_effect=AssertionError('dry-run publication')):
            with self.assertRaisesRegex(ValueError, 'NOTE scope is unreviewed'):
                producer.main()
        self.assertFalse(self.path.exists())

    def test_multirow_note_without_explicit_scope_fails_before_publication(self):
        bootstrap._note_scope_path(self.root, 'RAN2', '38.306').unlink()
        with self.assertRaisesRegex(ValueError, 'NOTE scope is unreviewed'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_shipped_scope_is_sufficient_without_local_input_annotations(self):
        scope_path = bootstrap._note_scope_path(self.root, 'RAN2', '38.306')
        self.assertEqual('ontology/config/tsg/RAN/formal/RAN2/capability_source_note_scopes.json',
                         scope_path.relative_to(self.root).as_posix())
        old_path = self.root / 'ontology/input/tsg/RAN/formal/TS/RAN2/capability_source_note_scopes.json'
        self.assertFalse(old_path.exists())
        bootstrap.prepare(self.root)
        chunks = native.native_chunks(self.root)
        self.assertNotIn('NOTE 1:', chunks[0]['text'])
        self.assertIn('NOTE 1:', chunks[1]['text'])
        self.assertFalse(old_path.exists())
        self.assertEqual(scope_path.relative_to(self.root).as_posix(),
                         json.loads(self.path.read_bytes())['sourceNoteScopeInput']['path'])
        self.no_temporary_ledgers()

    def test_hash_only_scope_checks_fresh_note_without_shipping_its_text(self):
        path = bootstrap._note_scope_path(self.root, 'RAN2', '38.306')
        scope = json.loads(path.read_text())
        row = scope['records'][0]
        row['noteSourcePlainSHA256'] = hashlib.sha256(row.pop('noteSourcePlain').encode('utf-8')).hexdigest()
        path.write_text(json.dumps(scope))
        bootstrap.prepare(self.root)
        chunks = native.native_chunks(self.root)
        self.assertNotIn('NOTE 1:', chunks[0]['text'])
        self.assertIn('NOTE 1:', chunks[1]['text'])
        self.assertNotIn('noteSourcePlain', json.loads(path.read_text())['records'][0])
        self.no_temporary_ledgers()

    def test_changed_note_digest_refuses_publication_even_with_a_legacy_quote(self):
        path = bootstrap._note_scope_path(self.root, 'RAN2', '38.306')
        scope = json.loads(path.read_text())
        scope['records'][0]['noteSourcePlainSHA256'] = '0' * 64
        for keep_plain in (True, False):
            with self.subTest(keep_plain=keep_plain):
                if not keep_plain:
                    scope['records'][0].pop('noteSourcePlain')
                path.write_text(json.dumps(scope))
                with self.assertRaisesRegex(ValueError, 'NOTE scope is unreviewed'):
                    bootstrap.prepare(self.root)
                self.assertFalse(self.path.exists())
                self.no_temporary_ledgers()

    def test_changed_scope_before_publication_leaves_no_ledger(self):
        original = bootstrap._assert_inputs
        scope_path = bootstrap._note_scope_path(self.root, 'RAN2', '38.306')
        def change_scope(*args):
            scope_path.write_bytes(scope_path.read_bytes() + b' ')
            return original(*args)
        with patch.object(bootstrap, '_assert_inputs', side_effect=change_scope):
            with self.assertRaisesRegex(ValueError, 'selection or rules changed'):
                bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())
        self.no_temporary_ledgers()

    def test_scope_cannot_borrow_a_different_row_label(self):
        path = bootstrap._note_scope_path(self.root, 'RAN2', '38.306')
        scope = json.loads(path.read_text())
        scope['records'][0]['rows'][0]['nativeLabel'] = 'featureOne-r19'
        path.write_text(json.dumps(scope))
        with self.assertRaisesRegex(ValueError, 'row identity differs'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_existing_source_tampering_preserves_the_published_ledger(self):
        bootstrap.prepare(self.root)
        before = self.path.read_bytes()
        document = Document(self.source)
        document.tables[0].cell(1, 0).text += ' changed'
        document.save(self.source)
        with self.assertRaisesRegex(ValueError, 'existing capability ledger differs'):
            bootstrap.prepare(self.root)
        self.assertEqual(before, self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, 'source SHA changed'):
            native.native_chunks(self.root)
        self.no_temporary_ledgers()

    def test_new_selected_edition_preserves_the_existing_ledger(self):
        bootstrap.prepare(self.root)
        before = self.path.read_bytes()
        newer = self.source.parents[1] / 'Rel-20/38306-k00.docx'
        sample(newer, version='20.0.0')
        with self.assertRaisesRegex(ValueError, 'existing capability ledger differs'):
            bootstrap.prepare(self.root)
        self.assertEqual(before, self.path.read_bytes())

    def test_tampered_ledger_and_legacy_receipts_are_preserved(self):
        bootstrap.prepare(self.root)
        value = json.loads(self.path.read_bytes())
        value['records'][0]['sourceHeadingQuote'] = 'a foreign owner'
        self.path.write_text(json.dumps(value))
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'existing capability ledger differs'):
            bootstrap.prepare(self.root)
        self.assertEqual(before, self.path.read_bytes())

    def legacy_ledger(self):
        bootstrap.prepare(self.root)
        value = json.loads(self.path.read_bytes())
        del value['kind']
        del value['sourceRulesSHA256']
        value['records'][0]['chunkId'] = 'authored-native-row-001'
        value['boundedRetirePointIds'] = ['retained-legacy-id']
        value['initialPayloadPopulationSHA256'] = 'authored-maintenance-receipt'
        self.path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + '\n')
        return self.path.read_bytes()

    def test_authored_legacy_source_identity_preserves_ids_receipts_bytes_and_inode(self):
        before = self.legacy_ledger()
        inode = self.path.stat().st_ino
        self.assertEqual(self.path, bootstrap.prepare(self.root))
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(inode, self.path.stat().st_ino)
        chunks = native.native_chunks(self.root)
        self.assertEqual('authored-native-row-001', chunks[0]['chunkId'])
        self.assertEqual(['featureOne-r19'], chunks[0]['capability']['members'])
        self.assertEqual(['featureTwo', 'featureThree-r19'], chunks[1]['capability']['members'])
        self.assertIn('NOTE 1:', chunks[1]['text'])
        self.no_temporary_ledgers()

    def test_authored_legacy_changed_source_or_selected_edition_is_rejected(self):
        before = self.legacy_ledger()
        source_before = self.source.read_bytes()
        document = Document(self.source)
        document.tables[0].cell(1, 0).text += ' source changed'
        document.save(self.source)
        with self.assertRaisesRegex(ValueError, 'legacy capability ledger differs from selected source identity'):
            bootstrap.prepare(self.root)
        self.assertEqual(before, self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, 'source SHA changed'):
            native.native_chunks(self.root)
        self.source.write_bytes(source_before)
        sample(self.source.parents[1] / 'Rel-20/38306-k00.docx', version='20.0.0')
        with self.assertRaisesRegex(ValueError, 'legacy capability ledger differs from selected source identity'):
            bootstrap.prepare(self.root)
        self.assertEqual(before, self.path.read_bytes())
        self.no_temporary_ledgers()

    def test_table_without_owner_or_with_two_possible_owners_fails_closed(self):
        for options in ({'heading': False}, {'ambiguous': True}):
            with self.subTest(options=options):
                sample(self.source, **options)
                with self.assertRaisesRegex(ValueError, 'no unique producer section owner'):
                    bootstrap.prepare(self.root)
                self.assertFalse(self.path.exists())
        self.no_temporary_ledgers()

    def test_unsupported_literal_label_fails_before_ledger_publication(self):
        sample(self.source, label='a label with no explicit member')
        with self.assertRaisesRegex(ValueError, 'unsupported source label'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_unowned_duplicate_cannot_borrow_another_physical_tables_owner(self):
        from copy import deepcopy
        document = Document(self.source)
        unowned = deepcopy(document.tables[0]._tbl)
        first_heading = document.paragraphs[1]._p
        first_heading.addprevious(unowned)
        document.save(self.source)
        with self.assertRaisesRegex(ValueError, 'no unique producer section owner'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_repeated_physical_header_keeps_the_actual_row_indices(self):
        sample(self.source, repeat_header=True)
        bootstrap.prepare(self.root)
        ledger = json.loads(self.path.read_bytes())
        self.assertEqual([(1, 0), (2, 0), (4, 3)],
            [(r['sourceUnitKey']['acceptedRow'], r['headerRow']) for r in ledger['records']])
        self.assertEqual(['featureFour'], native.native_chunks(self.root)[-1]['capability']['members'])

    def test_cover_and_release_mismatch_fails_without_guessing(self):
        sample(self.source, version='18.0.0')
        with self.assertRaisesRegex(ValueError, 'cover edition differs'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_multiple_selected_body_parts_are_rejected(self):
        self.source.unlink()
        sample(self.source.with_name('38306-j00_s01.docx'))
        sample(self.source.with_name('38306-j00_s02.docx'))
        with self.assertRaisesRegex(ValueError, 'one unambiguous Word body'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())

    def test_source_or_rule_changes_before_publish_leave_no_ledger(self):
        original = bootstrap._assert_inputs
        def change_source(*args):
            self.source.write_bytes(self.source.read_bytes() + b'changed')
            return original(*args)
        with patch.object(bootstrap, '_assert_inputs', side_effect=change_source):
            with self.assertRaisesRegex(ValueError, 'selection or rules changed'):
                bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())
        sample(self.source)
        actual = bootstrap._rules()
        changed = {**actual, 'synthetic-rule': 'changed'}
        with patch.object(bootstrap, '_rules', side_effect=[actual, changed]):
            with self.assertRaisesRegex(ValueError, 'selection or rules changed'):
                bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())
        self.no_temporary_ledgers()

    def test_post_publish_source_change_removes_only_our_ledger(self):
        original = bootstrap._assert_inputs
        calls = 0
        def change_after_link(*args):
            nonlocal calls
            calls += 1
            if self.path.exists():
                self.source.write_bytes(self.source.read_bytes() + b'changed')
            return original(*args)
        with patch.object(bootstrap, '_assert_inputs', side_effect=change_after_link):
            with self.assertRaisesRegex(ValueError, 'selection or rules changed'):
                bootstrap.prepare(self.root)
        self.assertGreaterEqual(calls, 3)
        self.assertFalse(self.path.exists())
        self.no_temporary_ledgers()

    def test_foreign_concurrent_ledger_is_preserved(self):
        def concurrent(_temporary, path):
            path.write_bytes(b'foreign source ledger')
            raise FileExistsError(path)
        with patch.object(bootstrap.os, 'link', side_effect=concurrent):
            with self.assertRaisesRegex(ValueError, 'existing capability ledger differs'):
                bootstrap.prepare(self.root)
        self.assertEqual(b'foreign source ledger', self.path.read_bytes())
        self.no_temporary_ledgers()

    def test_foreign_replacement_after_link_is_preserved(self):
        original = bootstrap.os.link
        def replace_after_link(temporary, path):
            original(temporary, path)
            path.unlink()
            path.write_bytes(b'foreign replacement ledger')
        with patch.object(bootstrap.os, 'link', side_effect=replace_after_link):
            with self.assertRaisesRegex(ValueError, 'ledger changed during publication'):
                bootstrap.prepare(self.root)
        self.assertEqual(b'foreign replacement ledger', self.path.read_bytes())
        self.no_temporary_ledgers()

    def test_failed_publication_preserves_foreign_changes_and_original_error(self):
        for mode in ('own', 'inplace', 'replacement', 'deleted', 'unreadable'):
            with self.subTest(mode=mode):
                path = self.root / mode / 'ledger.json'
                encoded = b'our complete ledger'
                foreign = b'foreign in-place ledger'
                original_error = RuntimeError('source fence failed')
                calls = 0
                actual_read = Path.read_bytes

                def fence():
                    nonlocal calls
                    calls += 1
                    if calls == 2:
                        if mode == 'inplace':
                            path.write_bytes(foreign)
                        elif mode == 'replacement':
                            path.unlink()
                            path.write_bytes(encoded)
                        elif mode == 'deleted':
                            path.unlink()
                        raise original_error

                def read_bytes(selected):
                    if mode == 'unreadable' and selected == path:
                        raise PermissionError('concurrent ledger cannot be read')
                    return actual_read(selected)

                with patch.object(Path, 'read_bytes', read_bytes):
                    with self.assertRaises(RuntimeError) as caught:
                        bootstrap._publish(self.root, path, encoded, fence)
                self.assertIs(original_error, caught.exception)
                if mode in ('own', 'deleted'):
                    self.assertFalse(path.exists())
                else:
                    self.assertEqual(foreign if mode == 'inplace' else encoded,
                                     path.read_bytes())
                self.no_temporary_ledgers()

    def test_inplace_change_after_exclusive_link_is_preserved(self):
        original_link = bootstrap.os.link
        foreign = b'foreign in-place source ledger'

        def change_after_link(temporary, path):
            original_link(temporary, path)
            path.write_bytes(foreign)

        with patch.object(bootstrap.os, 'link', side_effect=change_after_link):
            with self.assertRaisesRegex(ValueError, 'ledger changed during publication'):
                bootstrap.prepare(self.root)
        self.assertEqual(foreign, self.path.read_bytes())
        self.no_temporary_ledgers()

    def test_escaping_source_symlink_is_rejected(self):
        outside = self.root / 'outside.docx'
        outside.write_bytes(self.source.read_bytes())
        self.source.unlink()
        self.source.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'has a symlink'):
            bootstrap.prepare(self.root)
        self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
