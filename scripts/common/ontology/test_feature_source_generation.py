"""Feature locators and caches stay bound to the exact synthetic DOCX generation."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ontology import feature_grounding as grounding


def document(text):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        archive.writestr('word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:tbl><w:tr><w:tc><w:p><w:r><w:t>' + text +
            '</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
    return output.getvalue()


class FeatureSourceGenerationTests(unittest.TestCase):
    def test_paragraphs_and_hash_use_the_same_read_even_if_path_is_replaced(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'source.docx'
            original = document('firstCapability')
            path.write_bytes(original)
            native_read = Path.read_bytes
            def read(target):
                raw = native_read(target)
                if target == path:
                    target.write_bytes(document('otherCapability'))
                return raw
            with patch.object(Path, 'read_bytes', read):
                source = grounding.SourceDocument(path)
            self.assertEqual(source.sha256, hashlib.sha256(original).hexdigest())
            self.assertEqual(source.paragraphs[0].text, 'firstCapability')

    def test_source_and_definition_caches_refresh_without_manual_reset(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'source.docx'
            path.write_bytes(document('firstCapability'))
            grounding.source_text.cache_clear()
            grounding.current_capability_definitions.cache_clear()
            self.addCleanup(grounding.source_text.cache_clear)
            self.addCleanup(grounding.current_capability_definitions.cache_clear)
            with patch.object(grounding, 'ROOT', root), \
                 patch.object(grounding, 'CAPABILITY_SOURCE', 'source.docx'):
                old = grounding.source_text('source.docx')
                record = old.evidence([0], method='synthetic locator')
                self.assertIn('firstCapability', grounding.current_capability_definitions())
                path.write_bytes(document('otherCapability'))
                with self.assertRaisesRegex(ValueError, 'Source hash changed'):
                    grounding.validate_evidence(record)
                self.assertEqual(grounding.source_document('source.docx').paragraphs[0].text,
                                 'otherCapability')
                self.assertNotIn('firstCapability', grounding.current_capability_definitions())
                self.assertIn('otherCapability', grounding.current_capability_definitions())

    def test_batch_validation_reads_each_source_once_and_next_batch_refreshes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'source.docx'
            path.write_bytes(document('firstCapability'))
            with patch.object(grounding, 'ROOT', root):
                record = grounding.source_text('source.docx').evidence([0], method='fixture')
                native_read = Path.read_bytes
                reads = []
                def read(target):
                    reads.append(target)
                    return native_read(target)
                documents = {}
                with patch.object(Path, 'read_bytes', read):
                    for _ in range(100):
                        grounding.validate_evidence(record, documents=documents)
                self.assertEqual(reads, [path])
                path.write_bytes(document('otherCapability'))
                with self.assertRaisesRegex(ValueError, 'Source hash changed'):
                    grounding.validate_evidence(record, documents={})


    def test_evidence_locators_reject_alias_indices_and_empty_support(self):
        from types import SimpleNamespace
        source = SimpleNamespace(sha256='a' * 64, paragraphs=[
            SimpleNamespace(text='first'), SimpleNamespace(text='last')])
        record = {'evidencePath': 'synthetic.docx', 'evidenceSha256': source.sha256,
                  'evidenceLocator': {'paragraphs': [0]}, 'evidenceQuote': 'first'}
        documents = {'synthetic.docx': source}
        grounding.validate_evidence(record, documents=documents)
        for indices, quote in (([-1], 'last'), ([True], 'last'), ([], ''),
                               ([0, 0], 'first\nfirst'), ([2], 'outside'),
                               ('0', 'first'), ([0.0], 'first')):
            with self.subTest(indices=indices), self.assertRaisesRegex(
                    ValueError, 'Invalid source paragraph locator'):
                grounding.validate_evidence({**record,
                    'evidenceLocator': {'paragraphs': indices}, 'evidenceQuote': quote},
                    documents=documents)
        source.paragraphs[0].text = '   '
        with self.assertRaisesRegex(ValueError, 'Empty source quotation'):
            grounding.validate_evidence({**record, 'evidenceQuote': '   '}, documents=documents)

if __name__ == '__main__':
    unittest.main()
