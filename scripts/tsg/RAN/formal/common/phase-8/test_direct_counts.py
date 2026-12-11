#!/usr/bin/env python3
"""Spec: Phase-8 direct counts; Ontology: CR chunk/token statistics; Cycle: consumer.
배경: header-only 정상 전략과 빈 모집단·잘못된 토큰 형식을 구분한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-8/test_direct_counts.py
LLM 호출: 0. 임시 JSON을 scan_chunks에 직접 전달한다.
"""
import json
import io
import os
from pathlib import Path
from contextlib import redirect_stdout
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import direct_counts


class DirectCountTests(unittest.TestCase):
    def scan(self, chunks):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'chunks.json'
            p.write_text(json.dumps({'chunks': chunks}))
            return direct_counts.scan_chunks(p)

    def test_empty_and_header_only_have_null_token_statistics(self):
        for chunks in ([], [{'chunkId':'h','chunkType':'header','tdocNumber':'R1-fixture','strategy':'A','text':'header'}]):
            result = self.scan(chunks)
            self.assertEqual(result['body'], 0)
            self.assertEqual(result['shapeBroken'], 0)
            self.assertEqual({k: result['bodyTokenCount'][k] for k in ('min','max','mean','median')}, dict.fromkeys(('min','max','mean','median')))

    def test_boolean_token_count_is_invalid_instead_of_one(self):
        result = self.scan([{'chunkId':'b','chunkType':'body','tokenCount':True,'text':'body'}])
        self.assertEqual(result['bodyTokenCount']['nonInt'], 1)
        self.assertIsNone(result['bodyTokenCount']['min'])

    def test_real_integer_population_preserves_distribution(self):
        result = self.scan([{'chunkId':str(n),'chunkType':'body','tokenCount':n,'text':'body'} for n in (10, 20, 6000)])
        stats = result['bodyTokenCount']
        self.assertEqual((stats['min'],stats['max'],stats['mean'],stats['median'],stats['lt50'],stats['gt5000']), (10,6000,2010.0,20,2,1))

    def fake_qdrant(self, client):
        package = ModuleType('qdrant_client')
        package.QdrantClient = Mock(return_value=client)
        models = ModuleType('qdrant_client.http.models')
        models.FieldCondition = models.Filter = models.MatchValue = SimpleNamespace
        return patch.dict(sys.modules, {'qdrant_client': package,
                                       'qdrant_client.http.models': models})

    def client(self):
        client = Mock()
        client.get_collection.return_value = SimpleNamespace(points_count=3)
        client.count.return_value = SimpleNamespace(count=1)
        return client

    def test_qdrant_closes_after_success_and_preserves_section_counts(self):
        client = self.client()
        point = SimpleNamespace(payload={'sectionId': '38.000-4.2', 'specNumber': '38.000'})
        client.scroll.side_effect = [([point], 'next'), ([], None)]
        with self.fake_qdrant(client), patch.object(direct_counts.axis, 'qdrant_collection',
                                                   side_effect=lambda wg, kind: kind):
            result = direct_counts.qdrant_counts('RAN1', {
                'section_ids': {'38.000-4.2', '38.000-4', '38.000-9', '99.000-1'}})
        self.assertEqual(result['tsPoints'], 1)
        self.assertEqual(result['sectionIds'], {'total': 4, 'exact': 1, 'prefixOnly': 1,
                                              'neither': 2, 'inScope': 3, 'outOfScope': 1})
        self.assertEqual(client.scroll.call_args_list[1].kwargs['offset'], 'next')
        client.close.assert_called_once_with()

    def test_qdrant_closes_after_each_stage_error_or_interrupt(self):
        for stage in ('get_collection', 'count', 'scroll'):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error):
                    client = self.client()
                    getattr(client, stage).side_effect = error('injected')
                    with self.fake_qdrant(client), patch.object(
                            direct_counts.axis, 'qdrant_collection', return_value='fake'):
                        with self.assertRaises(error):
                            direct_counts.qdrant_counts('RAN1', {'section_ids': set()})
                    client.close.assert_called_once_with()

    def test_qdrant_rejects_repeated_or_cyclic_cursor_before_sentinel(self):
        for cursors in (('same', 'same'), ('a', 'b', 'a')):
            with self.subTest(cursors=cursors):
                client = self.client()
                client.scroll.side_effect = [([], cursor) for cursor in cursors] + [
                    AssertionError('scroll must stop within three calls')]
                with self.fake_qdrant(client), patch.object(
                        direct_counts.axis, 'qdrant_collection', return_value='fake'):
                    with self.assertRaisesRegex(RuntimeError, 'Repeated Qdrant scroll offset'):
                        direct_counts.qdrant_counts('RAN1', {'section_ids': set()})
                self.assertEqual(client.scroll.call_count, len(cursors))
                client.close.assert_called_once_with()

    def test_main_atomic_failure_preserves_previous_and_retry_without_databases(self):
        import common.atomic_io as atomic_io
        for stage in ('fsync', 'replace'):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    parsed = root / 'parsed'
                    parsed.mkdir()
                    (parsed / 'ran1_cr_chunks.json').write_text('{"chunks":[]}', encoding='utf-8')
                    (parsed / 'parse_stats.json').write_text('{}', encoding='utf-8')
                    output_dir = root / 'out'
                    output_dir.mkdir()
                    out = output_dir / 'counts.json'
                    original = b'{"previous":true}\n'
                    out.write_bytes(original)
                    out.chmod(0o640)
                    args = ['direct_counts.py', '--wg', 'RAN1', '--out', str(out),
                            '--skip-neo4j', '--skip-qdrant']
                    with patch.object(direct_counts, 'PROJECT_ROOT', root), patch.object(
                            direct_counts.axis, 'tree_path', return_value=parsed), patch.object(
                            direct_counts, 'neo4j_counts', side_effect=AssertionError('database forbidden')), patch.object(
                            direct_counts, 'qdrant_counts', side_effect=AssertionError('database forbidden')), patch.object(
                            sys, 'argv', args), redirect_stdout(io.StringIO()):
                        with patch.object(atomic_io.os, stage, side_effect=error('injected')):
                            with self.assertRaises(error):
                                direct_counts.main()
                        self.assertEqual(out.read_bytes(), original)
                        self.assertEqual(out.stat().st_mode & 0o777, 0o640)
                        self.assertEqual(list(output_dir.iterdir()), [out])
                        with patch.object(atomic_io.os, 'fsync', wraps=os.fsync) as sync:
                            direct_counts.main()
                        sync.assert_called_once()
                    result = json.loads(out.read_text(encoding='utf-8'))
                    self.assertEqual((result['wg'], result['file']['chunks']), ('RAN1', 0))
                    self.assertNotIn('neo4j', result)
                    self.assertNotIn('qdrant', result)
                    self.assertEqual(out.stat().st_mode & 0o777, 0o640)
                    self.assertEqual(list(output_dir.iterdir()), [out])


if __name__ == '__main__': unittest.main()
