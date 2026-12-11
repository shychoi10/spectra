#!/usr/bin/env python3
"""Auxiliary ingestion validates identities and embeds the accepted text body.

Uses the existing isolated loader harness and synthetic encoder/client only.
"""
import unittest
import bisect
import sys
from pathlib import Path
from collections import Counter
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
import test_embedding_preflight as harness


class AuxiliaryInputContract(unittest.TestCase):
    def setUp(self):
        self.harness = harness.PreflightTests()
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)

    def test_content_body_is_embedded_and_becomes_searchable_text(self):
        ns, client, events = self.harness.environment(self.harness.root)
        ns['sync_collection'](client, 'synthetic', ns['local_encoder_for']('synthetic'),
                              [{'chunkId': 'synthetic-001', 'content': 'legacy body'}])
        self.assertEqual(['legacy body'], ns['embed_local'].call_args.args[1])
        self.assertEqual('legacy body', client.upsert.call_args.kwargs['points'][0]['payload']['text'])

    def test_invalid_identity_fails_before_collection_access(self):
        for value in (None, '', ' ', 42, True):
            ns, client, events = self.harness.environment(self.harness.root)
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'chunkId'):
                ns['sync_collection'](client, 'synthetic', ns['local_encoder_for']('synthetic'),
                                      [{'chunkId': value, 'text': 'body'}])
            self.assertEqual([], events)

    def test_nontext_body_fails_before_collection_access(self):
        ns, client, events = self.harness.environment(self.harness.root)
        with self.assertRaisesRegex(ValueError, 'text'):
            ns['sync_collection'](client, 'synthetic', ns['local_encoder_for']('synthetic'),
                                  [{'chunkId': 'synthetic-001', 'text': {'wrong': 'shape'}}])
        self.assertEqual([], events)

    def test_distinct_chunks_cannot_overwrite_the_same_derived_point(self):
        ns, client, events = self.harness.environment(self.harness.root)
        ns['generate_point_id'] = lambda _: 7
        with self.assertRaisesRegex(ValueError, 'identity collision'):
            ns['sync_collection'](client, 'synthetic', ns['local_encoder_for']('synthetic'),
                                  [{'chunkId': 'first', 'text': 'first body'},
                                   {'chunkId': 'second', 'text': 'second body'}])
        self.assertEqual([], events)
        client.upsert.assert_not_called()

    def test_asn1_uses_selected_encoder_and_exact_token_budget(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[6] / 'scripts/common'))
        body = 'Large ::= SEQUENCE {\n' + ''.join(
            f'    field{i} INTEGER (0..65535),\n' for i in range(30)) + '}'
        source = self.harness.root / 'source.docx'
        source.write_bytes(body.encode())
        for limit in (600, 2000):
            with self.subTest(limit=limit):
                encoder = SimpleNamespace(max_tokens=limit)
                registry = ModuleType('common.embedding_registry')
                registry.require_local = Mock(return_value=encoder)
                tokenizer = lambda text, **kw: {'input_ids': list(range(len(text)))}
                registry.load_local_tokenizer = Mock(return_value=tokenizer)
                ns = dict(bisect=bisect, re=__import__('re'), hashlib=harness.hashlib, Counter=Counter,
                          PROJECT_ROOT=self.harness.root, HARD_MAX_DEFAULT=6500,
                          count_tokens=lambda _: 1,
                          extract_docx_text_with_headings=lambda *a, **kw: (body, []))
                harness.isolated(harness.NAMES[0],
                                 ('extract_asn1_from_docx', '_duplicate_chunk_ids'), ns)
                with patch.dict(sys.modules, {'common.embedding_registry': registry}):
                    chunks = ns['extract_asn1_from_docx'](
                        [source], '38.413', collection_name='ran3_ts_asn1_chunks')
                registry.require_local.assert_called_once_with('ran3_ts_asn1_chunks')
                registry.load_local_tokenizer.assert_called_once_with(encoder)
                self.assertTrue(all(len(chunk['text']) <= limit for chunk in chunks))
                self.assertEqual(len(chunks) > 1, limit < len(body))

    def test_asn1_caller_passes_its_working_group_collection(self):
        spec = self.harness.root / '38.508-1'
        spec.mkdir()
        (spec / 'source.docx').write_bytes(b'synthetic document')
        producer = Mock(return_value=[{'chunkId': 'synthetic'}])
        ns = dict(axis=SimpleNamespace(tree_path=lambda *a, **kw: self.harness.root,
                                      qdrant_collection=lambda wg, suffix: wg.lower() + '_' + suffix),
                  extract_asn1_from_docx=producer)
        harness.isolated(harness.NAMES[0], ('apply_p11_to_wg',), ns)
        ns['apply_p11_to_wg']('RAN5', True)
        self.assertEqual(producer.call_args.kwargs['collection_name'], 'ran5_ts_asn1_chunks')


if __name__ == '__main__':
    unittest.main()
