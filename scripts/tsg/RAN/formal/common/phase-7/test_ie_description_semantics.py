#!/usr/bin/env python3
"""test_ie_description_semantics.py — IE 설명의 신원·조건식 보존 회귀.

Spec: TS 38.331 field descriptions.
Ontology: IE 정의와 참조의 구별 및 청크 신원.
Cycle: 검색 본문 추출 회귀.
배경: 수식 조건을 원문 인용 판독과 구별하여 보존한다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-7 -p test_ie_description_semantics.py
LLM 호출: 없음.
"""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common/phase-7'), str(ROOT / 'scripts/capability/answer/answer_pipeline')]
import p1_1b_extract_ie_descriptions as producer
import catalog_helpers
from lxml import etree


class IEDescriptionSemantics(unittest.TestCase):
    def test_math_operand_and_table_span_survive_search_projection(self):
        xml = '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
          xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body><w:tbl><w:tr><w:tc>
          <w:p><w:r><w:t>ExampleConfig field descriptions</w:t></w:r></w:p>
          <w:p><w:r><w:t xml:space="preserve">If k &gt; </w:t></w:r><m:oMath><m:sSup><m:e><m:r><m:t>N</m:t></m:r></m:e>
          <m:sup><m:r><m:t>QCL</m:t></m:r></m:sup></m:sSup></m:oMath><w:r><w:t>, the bit shall be zero.</w:t></w:r>
          <w:del><w:r><w:delText>old requirement</w:delText></w:r></w:del></w:p>
          </w:tc></w:tr></w:tbl><w:p><w:r><w:t>Next source unit</w:t></w:r></w:p></w:body></w:document>'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.docx'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('word/document.xml', xml)
            current, spans = producer.extract_docx_text_with_tables(path)
            old, old_spans = producer.extract_docx_text_with_tables(path, include_math=False)
            self.assertEqual(current, producer.extract_docx_text(path))
            self.assertEqual(old, producer.extract_docx_text(path, include_math=False))
            rows = producer.extract_ie_descriptions(current, '38.331', spans)
            self.assertEqual(len(rows), 1)
            self.assertIn('k > N^QCL', rows[0]['body'])
            self.assertNotIn('old requirement', current)
            self.assertNotIn('Next source unit', rows[0]['body'])
            self.assertNotIn('N^QCL', old)
            self.assertGreater(spans[0][1], old_spans[0][1])
            para = etree.fromstring(xml.encode()).findall('.//' + producer._W_P)[1]
            self.assertNotIn('N^QCL', producer.docx_text.final_text(para))

    def test_shared_header_retains_named_definition_scope(self):
        text = 'EntryCondition, ExitCondition field descriptions\nentryEvaluation\n' + 'Conditional field behaviour. ' * 3
        rows = producer.extract_ie_descriptions(text, '38.331', [(0, len(text))])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['descriptionFor'], ['EntryCondition', 'ExitCondition'])
        self.assertEqual(rows[0]['sourceUnitKind'], 'field_descriptions')
        self.assertTrue(rows[0]['body'].startswith('ExitCondition field descriptions'))

    def test_inline_reference_preserves_bytes_without_definition_identity(self):
        note = 'NOTE: Common configuration is required (see TDD-UL-DL-SlotConfig field description for slotIndex in TS 38.331)'
        text = note + '\nSharedSpectrum\nNR_SharedSpectrum_ChannelAccessMode_Config_Type\nConfiguration according to TS 37.213'
        rows = producer.extract_ie_descriptions(text, '38.523-3', [(0, len(text))])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['sourceUnitKind'], 'reference_excerpt')
        # This case checks identity/text projection; tokenizer tests cover real counts.
        with patch.object(producer, 'count_tokens', return_value=1):
            chunk = producer.make_chunks(rows, '38.523-3')[0]
        self.assertEqual(chunk['asn1']['ieKind'], 'SOURCE_REFERENCE')
        self.assertEqual(chunk['referenceTargetSpec'], '38.331')
        self.assertEqual(chunk['text'], text[text.index('TDD-UL-DL-SlotConfig'):])
        self.assertEqual(chunk['chunkId'], '38.523-3-asn1-TDD-UL-DL-SlotConfig-desc-001')

    def test_prose_mention_is_not_a_definition_header(self):
        text = 'Different variants of ExampleConfig field descriptions are discussed below.\n' + 'Prose body. ' * 10
        self.assertEqual(producer.extract_ie_descriptions(text, '38.331', [(0, len(text))]), [])

    def test_header_only_occurrence_does_not_hide_later_valid_table(self):
        header = 'ExampleConfig field descriptions'
        short = header + '\n'
        valid = header + '\n' + ' '.join(['Required field behaviour.'] * 4)
        text = short + valid
        for spans in (None, [(0, len(short)), (len(short), len(text))]):
            with self.subTest(table_spans=spans):
                rows = producer.extract_ie_descriptions(text, '38.331', spans)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['body'], valid)
                self.assertEqual(rows[0]['ieName'], 'ExampleConfig')

    def test_repeated_valid_tables_keep_first_accepted_body(self):
        first = 'ExampleConfig field descriptions\n' + ' '.join(['First table body.'] * 4)
        second = 'ExampleConfig field descriptions\n' + ' '.join(['Second table body.'] * 4)
        text = first + '\n' + second
        spans = [(0, len(first)), (len(first) + 1, len(text))]
        rows = producer.extract_ie_descriptions(text, '38.331', spans)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['body'], first)

    def test_definition_catalog_excludes_reference_excerpts(self):
        point = SimpleNamespace(payload={'chunkId':'x', 'specNumber':'38.523-3', 'asn1':{'ieName':'TDD-UL-DL-SlotConfig','ieKind':'SOURCE_REFERENCE'},'text':'reference'})
        class Client:
            def scroll(self, **kwargs): return [point], None
        self.assertEqual(catalog_helpers.enumerate_ies_by_prefix(Client(), 'synthetic', 'TDD'), [])
        result = catalog_helpers.enumerate_ies_by_prefix(Client(), 'synthetic', 'TDD', include_source_references=True)
        self.assertEqual(result[0]['ieKind'], 'SOURCE_REFERENCE')

if __name__ == '__main__': unittest.main()
