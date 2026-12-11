"""Actual descriptive LS reference syntax resolves only its leading document."""
import importlib.util
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdoc_reference_fields import described_liaison_target  # noqa: E402
import reconcile_liaison_references as reconciliation  # noqa: E402
from common import axis  # noqa: E402

ACTUAL = [
    ('R2-2004351 (R1-2003032) LS to RAN2 on NR-U ARFCN restriction for CGI reading', 'R2-2004351'),
    ('R3-221357 (R2-2201881) LS on UE location during initial access in NTN', 'R3-221357'),
    ('R5-193685 LS on New GSMA PRD NG.114 “Voice, Video & Messaging Services via 5GS”', 'R5-193685'),
]


def module(wg, script):
    path = axis.tree_path('scripts', wg=wg, phase=1, root=ROOT) / 'jsonld' / script
    # Each production CLI owns same-named WG-local imports in its own process.
    for name in ('tdoc_list_binding', 'meeting_id', 'date_swap', 'submitter_roles'):
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location('_reference_test_' + wg + path.stem, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class DescribedLiaisonReferenceTests(unittest.TestCase):
    def test_master_row_is_parsed_from_the_bytes_whose_digest_was_verified(self):
        from docx import Document
        from openpyxl import Workbook
        import decision_disposition

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            master = root / 'master.xlsx'
            book = Workbook()
            sheet = book.active
            sheet.title = 'Rows'
            text = 'R5-193685 LS on synthetic fixture'
            sheet.append(['Tdoc', 'replyTo'])
            sheet.append(['R5-999999', text])
            book.save(master)
            original = master.read_bytes()
            documents = []
            for role, number in [('reply', 'R5-999999'), ('incoming', 'R5-193685')]:
                path = root / (role + '.docx')
                doc = Document()
                doc.add_paragraph(number + ' synthetic own-document cover')
                doc.save(path)
                blocks, sha, _ = decision_disposition.source_blocks(str(path))
                documents.append(dict(path=path.name, role=role, sha256=sha,
                    locator='word/document.xml accepted body blocks [0,1)', quote=blocks[0]))
            review = dict(id='tdoc:R5-999999', target='R5-193685', actualDocuments=documents,
                sourceCell=dict(path=master.name, sha256=hashlib.sha256(original).hexdigest(),
                    sheet='Rows', row=2, field='replyTo', value=text,
                    tdocField='Tdoc', tdocValue='R5-999999'))
            for locator, quotation in [
                    ('word/document.xml accepted body blocks [999,999)', ''),
                    ('word/document.xml accepted body blocks [0,99)', documents[0]['quote']),
                    ('word/document.xml accepted body blocks [1,0)', '')]:
                invalid = deepcopy(review)
                invalid['actualDocuments'][0].update(locator=locator, quote=quotation)
                with self.subTest(locator=locator), self.assertRaises(ValueError):
                    reconciliation.validate_evidence(root, invalid)
            read_bytes = Path.read_bytes
            def replace_after_read(path):
                value = read_bytes(path)
                if path == master:
                    path.write_bytes(b'replacement workbook generation')
                return value
            with patch.object(Path, 'read_bytes', replace_after_read):
                reconciliation.validate_evidence(root, review)
            decision_disposition.source_blocks.cache_clear()

    def test_review_projection_keeps_original_literals_other_nodes_and_is_idempotent(self):
        text, target = ACTUAL[2]
        original = {'@context': {'tdoc': 'https://w3id.org/spectra#'}, '@graph': [
            {'@id': 'tdoc:R5-194764', 'replyTo': 'tdoc:' + quote(text),
             'tdoc:title': 'Original unchanged title', 'content': 'Original source body'},
            {'@id': 'tdoc:' + target, 'tdoc:title': 'Original incoming title'}]}
        before = deepcopy(original)
        review = dict(id='tdoc:R5-194764', target=target, property='replyTo',
                      sourceCell={'value': text})
        after, rows = reconciliation.project(original, [review])
        self.assertEqual(original, before)
        expected = deepcopy(original)
        expected['@graph'][0]['replyTo'] = 'tdoc:' + target
        self.assertEqual(after, expected)
        self.assertEqual(reconciliation.project(after, [review])[0], after)
        self.assertEqual(rows[0]['liveBefore'], 'tdoc:' + text)
        with self.assertRaises(ValueError):
            reconciliation.project(original, [dict(review, sourceCell={'value': 'different'})])

    def test_readback_requires_exact_unrelated_properties_and_original_incident_edges(self):
        rows = [dict(id='tdoc:R5-194764', target='tdoc:R5-193685', liveAfter='tdoc:R5-193685')]
        before = dict(nodes=[dict(id=rows[0]['id'], labels=['Tdoc'],
                                properties={'_replyTo': 'old', 'title': 'Source title'}),
                             dict(id=rows[0]['target'], labels=['Tdoc'], properties={})],
                      edges=[dict(eid='old', source=rows[0]['id'], target='tdoc:resolution/1',
                                  relation='REFERENCE', properties={'original': True})])
        after = deepcopy(before)
        after['nodes'][0]['properties']['_replyTo'] = rows[0]['liveAfter']
        after['edges'] += [dict(eid='new1', source=rows[0]['id'], target=rows[0]['target'],
                               relation='REPLY_TO', properties={}),
                           dict(eid='new2', source=rows[0]['target'], target=rows[0]['id'],
                               relation='REPLY_IN', properties={})]
        reconciliation.verify_after(before, after, rows)
        for field in ('title', '_replyTo'):
            corrupted = deepcopy(after)
            corrupted['nodes'][0]['properties'][field] = 'unexpected'
            with self.assertRaises(ValueError):
                reconciliation.verify_after(before, corrupted, rows)
        corrupted = deepcopy(after)
        corrupted['edges'][0]['properties']['original'] = False
        with self.assertRaises(ValueError):
            reconciliation.verify_after(before, corrupted, rows)

    def test_actual_leading_reference_and_optional_alias_resolve_primary_only(self):
        for text, primary in ACTUAL:
            for spelling in (text, 'tdoc:' + quote(text), 'https://w3id.org/spectra#' + quote(text)):
                with self.subTest(spelling=spelling):
                    self.assertEqual(described_liaison_target(spelling), primary)

    def test_external_titles_prose_and_additional_target_ids_are_not_reinterpreted(self):
        for text in ['COM 15 – LS 405 – E (R1-1611451)',
                     'LS response to R5-193685', 'R5-193685 / CAG-18-335',
                     'R5-193685 LS on reply to R5-194764',
                     'R5-193685 LS on item, R5-194764', 'R5-193685']:
            with self.subTest(text=text):
                self.assertIsNone(described_liaison_target(text))

    def test_all_five_producers_use_the_shared_grammar_and_preserve_other_reference_contracts(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            producer = module(wg, '03_tdoc_instances.py')
            for text, primary in ACTUAL:
                with self.subTest(wg=wg, text=text):
                    self.assertEqual(producer.parse_multi_tdoc_refs(text), [primary])
            self.assertEqual(producer.parse_multi_tdoc_refs('R5-175165, R5-175166'),
                             ['R5-175165', 'R5-175166'])
            external = 'COM 15 – LS 405 – E (R1-1611451)'
            self.assertEqual(producer.parse_multi_tdoc_refs(external), [external])

    def test_all_five_validators_reject_encoded_descriptive_ids_but_accept_resolved_primary(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            validator = module(wg, '04_validation.py')
            for text, primary in ACTUAL:
                for ref, expected in [('tdoc:' + quote(text), False), ('tdoc:' + primary, True)]:
                    nodes = [{'@id': 'tdoc:R5-999999', 'replyTo': ref}, {'@id': 'tdoc:' + primary}]
                    with self.subTest(wg=wg, ref=ref), patch.object(
                            validator, 'load_jsonld', return_value=nodes):
                        passed, stats, errors, notes = validator.validate_internal_references()
                        self.assertEqual(passed, expected)
                        self.assertEqual(stats['replyTo'], 1)


if __name__ == '__main__':
    unittest.main()
