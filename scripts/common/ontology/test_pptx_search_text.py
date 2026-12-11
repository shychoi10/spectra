#!/usr/bin/env python3
"""test_pptx_search_text.py — verify editable slide search preservation.

Spec: native Phase-6 DrawingML search text and original identity quote boundary.
Ontology: source slide order and document / chunk identities are preserved.
Cycle: source XML fixtures → search renderer → source-specific replay checks.
배경: glyph, baseline and editable compatibility math are separate text roles.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_pptx_search_text.py
LLM 호출: 없음. XML fixtures and retained local presentation bytes only.
"""
from pathlib import Path
import sys
import unittest

from lxml import etree

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import pptx_search_text as renderer
from tdoc_document_supplements import _native_blocks


def xml(text):
    return etree.fromstring((f'<root xmlns:a="{renderer.NS["a"]}" '
        f'xmlns:p="{renderer.NS["p"]}" xmlns:m="{renderer.NS["m"]}" '
        f'xmlns:mc="{renderer.NS["mc"]}" '
        'xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main">'
        + text + '</root>').encode())[0]


class SearchTextTests(unittest.TestCase):
    def test_symbol_decoding_precedes_explicit_script_and_numeric_symbol_stays_numeric(self):
        paragraph = xml('<a:p><a:r><a:rPr baseline="-25000"><a:latin typeface="Symbol"/>'
            '</a:rPr><a:t>D</a:t></a:r><a:r><a:rPr><a:latin typeface="Symbol"/>'
            '</a:rPr><a:t>0.3</a:t></a:r></a:p>')
        before = etree.tostring(paragraph)
        self.assertEqual(renderer.paragraph_text(paragraph), '<sub>Δ</sub>0.3')
        self.assertEqual(etree.tostring(paragraph), before)

    def test_baseline_zero_and_soft_break_have_separate_roles(self):
        self.assertEqual(renderer.paragraph_text(xml('<a:p><a:r><a:rPr baseline="0"/>'
            '<a:t>2</a:t></a:r><a:br/><a:fld><a:rPr baseline="20000"/>'
            '<a:t>3</a:t></a:fld></a:p>')), '2\v<sup>3</sup>')

    def test_math_keeps_fraction_operands_sign_and_order(self):
        paragraph = xml('<a:p><a:r><a:t>x=</a:t></a:r><a14:m><m:oMath><m:sSup>'
            '<m:e><m:r><m:t>10</m:t></m:r></m:e><m:sup><m:r><m:t>−</m:t></m:r>'
            '<m:f><m:num><m:r><m:t>SNR</m:t></m:r></m:num>'
            '<m:den><m:r><m:t>10</m:t></m:r></m:den></m:f></m:sup>'
            '</m:sSup></m:oMath></a14:m><a:r><a:t> dB</a:t></a:r></a:p>')
        self.assertEqual(renderer.paragraph_text(paragraph), 'x=10^(−SNR/10) dB')

    def test_choice_emits_editable_content_once_and_ignores_fallback(self):
        shape = xml('<mc:AlternateContent><mc:Choice Requires="a14"><p:sp><p:txBody>'
            '<a:p><a:r><a:t>editable</a:t></a:r></a:p></p:txBody></p:sp>'
            '</mc:Choice><mc:Fallback><p:sp><p:txBody><a:p><a:r><a:t>duplicate</a:t>'
            '</a:r></a:p></p:txBody></p:sp></mc:Fallback></mc:AlternateContent>')
        self.assertEqual(renderer.shape_paragraphs(shape), ['editable'])
        shape.find(renderer.MC + 'Choice').set('Requires', 'unknown')
        with self.assertRaises(ValueError):
            renderer.shape_paragraphs(shape)

    def test_nonempty_group_fails_closed_while_empty_group_adds_no_spacing(self):
        self.assertEqual(renderer.shape_paragraphs(xml('<p:grpSp/>')), [])
        with self.assertRaises(ValueError):
            renderer.shape_paragraphs(xml('<p:grpSp><a:t>unreviewed</a:t></p:grpSp>'))

    def test_blank_table_cell_position_and_multiline_text_are_retained(self):
        shape = xml('<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr>'
            '<a:tc><a:txBody><a:p/></a:txBody></a:tc>'
            '<a:tc><a:txBody><a:p><a:r><a:t>−41</a:t></a:r></a:p>'
            '<a:p><a:r><a:t>dBm</a:t></a:r></a:p></a:txBody></a:tc>'
            '</a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>')
        self.assertEqual(renderer.shape_paragraphs(shape), [' | −41\ndBm'])

    def test_actual_source_formula_and_identity_quote_are_independent(self):
        import hashlib
        path = ROOT / ('data/corpus/tsg/RAN/formal/meetings/RAN5/derived/'
            'TSGR5_82_Athens/Docs/R5-192663/R5-192663 WF on Noise impact_v8.pptx')
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(sha, 'd21159be9ce9055491ba53cf4980ae18749b1194c7699b166fc7646fdb273e6d')
        legacy = _native_blocks(str(path), sha)
        search = renderer.search_blocks(path)
        self.assertEqual(set(legacy), set(search))
        self.assertEqual(legacy['presentation slide 1'], search['presentation slide 1'])
        self.assertIn('28.0 - Δ<sub>ChBW</sub>', search['presentation slide 6'])
        self.assertIn('36.1 - Δ<sub>ChBW</sub>', search['presentation slide 6'])
        self.assertIn('10log_10(1+10^(−(𝑆𝑁𝑅_𝑡𝑜𝑡𝑎𝑙)/10))', search['presentation slide 8'])
        self.assertIn('10log_10(ChBW[𝑀𝐻𝑧]/400[𝑀𝐻𝑧])', search['presentation slide 8'])
        self.assertIn('SNRtotal [dB] = <UL signal level>[dBm]', search['presentation slide 8'])
        self.assertEqual(legacy, _native_blocks(str(path), sha))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha)


if __name__ == '__main__':
    unittest.main()
