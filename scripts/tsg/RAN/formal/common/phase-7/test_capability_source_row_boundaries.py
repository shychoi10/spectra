#!/usr/bin/env python3
"""Synthetic physical-row receipts: edition, location and parsed-byte boundaries.

No corpus, model or database access; all Word inputs live in temporary directories.
"""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from lxml import etree

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability_source_rows as native


class PhysicalRowBoundaries(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'source.docx'
        self.manifest = self.root / 'manifest.json'
        self.header = ['Definitions for parameters', 'Per', 'M']
        self.cells = ['exampleFeature', 'UE', 'A complete synthetic capability definition.']
        paragraph = lambda text: '<w:p><w:r><w:t>' + text + '</w:t></w:r></w:p>'
        row = lambda cells: '<w:tr>' + ''.join('<w:tc>' + paragraph(c) + '</w:tc>' for c in cells) + '</w:tr>'
        self.xml = ('<w:document xmlns:w="' + native.d.W_NS + '"><w:body>' +
                    paragraph('3GPP TS 38.306 V1.2.30') + paragraph('5.1 Parameters') +
                    '<w:tbl>' + row(self.header) + row(self.cells) + '</w:tbl></w:body></w:document>').encode()
        with ZipFile(self.source, 'w') as archive:
            archive.writestr('word/document.xml', self.xml)
            archive.writestr('word/styles.xml', '<w:styles xmlns:w="' + native.d.W_NS + '"/>')
        self.raw = self.source.read_bytes()
        tree = etree.fromstring(self.xml)
        table = tree.find('.//{' + native.d.W_NS + '}tbl')
        digest = native.sha_bytes
        section = {'sectionId': '38.306-5.1', 'sectionNumber': '5.1', 'sectionTitle': 'Parameters', 'level': 2}
        body = native.row_line(self.cells)
        record = {'sourceUnitKey': {'sourcePath': 'source.docx', 'sourceSHA256': digest(self.raw),
                  'table': 0, 'acceptedRow': 1, 'sectionId': section['sectionId'], 'sectionNumber': '5.1'},
                  'headerRow': 0, 'sourceTableXMLSHA256': digest(etree.tostring(table)),
                  'sourceHeadingQuote': '5.1 Parameters', 'sourceBaseRowSHA256': digest(body.encode()),
                  'sourceSearchRowSHA256': digest(body.encode()), 'nativeLabel': 'exampleFeature',
                  'expectedSearchTextSHA256': digest(('Columns: ' + native.row_line(self.header) + '\n' + body).encode()),
                  'section': section, 'chunkId': '38.306-cap-5.1-exampleFeature-001', 'sourceLocator': 'table 0 row 1'}
        self.ledger = {'schema': 1, 'wg': 'RAN2', 'spec': '38.306', 'source': {'path': 'source.docx',
                       'sha256': digest(self.raw), 'version': '1.2.30', 'release': 'Rel-1'},
                       'expectedSourceRows': 1, 'expectedSourceTables': 1,
                       'editionPolicy': 'exact selected source', 'records': [record]}

    def replay(self, ledger=None):
        self.manifest.write_text(json.dumps(ledger or self.ledger), encoding='utf-8')
        with patch.object(native, 'count_tokens', return_value=20):
            return native.native_chunks(self.root, manifest=self.manifest)

    def test_exact_source_reconstructs_complete_row(self):
        self.assertEqual(['exampleFeature'], self.replay()[0]['capability']['members'])

    def test_version_prefix_is_not_an_exact_edition(self):
        self.ledger['source']['version'] = '1.2.3'
        with self.assertRaisesRegex(ValueError, 'cover/version/release'):
            self.replay()

    def test_negative_and_boolean_coordinates_do_not_alias_physical_rows(self):
        for name, value in [('table', -1), ('table', False), ('acceptedRow', -1),
                            ('acceptedRow', True), ('headerRow', False)]:
            ledger = deepcopy(self.ledger)
            record = ledger['records'][0]
            target = record if name == 'headerRow' else record['sourceUnitKey']
            target[name] = value
            with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, 'coordinate'):
                self.replay(ledger)

    def test_zip_parser_receives_the_hashed_payload_not_a_second_path_read(self):
        actual_zip = native.zipfile.ZipFile
        inputs = []
        def observe(payload, *args, **kwargs):
            inputs.append(payload)
            return actual_zip(payload, *args, **kwargs)
        with patch.object(native.zipfile, 'ZipFile', side_effect=observe):
            self.replay()
        self.assertIsInstance(inputs[0], io.BytesIO)
        self.assertEqual(self.raw, inputs[0].getvalue())

    def test_source_path_stays_within_the_selected_root(self):
        self.ledger['source']['path'] = str(self.source.resolve())
        self.ledger['records'][0]['sourceUnitKey']['sourcePath'] = str(self.source.resolve())
        with self.assertRaisesRegex(ValueError, 'source path'):
            self.replay()


if __name__ == '__main__':
    unittest.main()
