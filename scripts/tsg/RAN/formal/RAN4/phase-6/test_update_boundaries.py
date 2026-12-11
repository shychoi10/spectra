"""Offline checks for selected chunk updates and metadata publication."""
import argparse
import ast
from collections import defaultdict
from datetime import datetime
import contextlib
import functools
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).parent
ROOT = HERE.resolve().parents[5]
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common.atomic_io import write_json_atomic
from common.tdoc_number import parent_tdoc_number


def functions(path, names, env):
    nodes = [n for n in ast.parse(path.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(nodes, []), str(path), 'exec'), env)
    return env


class UpdateBoundaries(unittest.TestCase):
    def test_figure_write_cancellation_preserves_old_file_and_cleans_temporary(self):
        write = functions(HERE / 'tdoc-parser/04_enhance_figures.py', {'write_media'},
                          dict(Path=Path, os=os, tempfile=tempfile))['write_media']
        with tempfile.TemporaryDirectory() as temp:
            media = Path(temp) / 'media'
            media.mkdir()
            output = media / 'synthetic.png'
            output.write_bytes(b'previous')
            with patch.object(os, 'replace', side_effect=KeyboardInterrupt('synthetic cancellation')):
                with self.assertRaises(KeyboardInterrupt):
                    write(media, {'media/synthetic.png': types.SimpleNamespace(blob=b'new')})
            self.assertEqual(output.read_bytes(), b'previous')
            self.assertEqual([p.name for p in media.iterdir()], ['synthetic.png'])

    def test_loader_closes_owned_client_after_success_or_original_failure(self):
        source = HERE / 'qdrant/02_load_qdrant.py'
        nodes = [n for n in ast.parse(source.read_text()).body
                 if getattr(n, 'name', '') in {'_abandon_staging_on_error', 'QdrantManager'}]
        for fail in (False, True):
            for close_fails in (False, True):
                with self.subTest(fail=fail, close_fails=close_fails):
                    events, opened = [], []
                    def close():
                        events.append('closed')
                        if close_fails:
                            raise RuntimeError('synthetic close failure')
                    env = dict(functools=functools, _STAGING_OPEN=opened,
                               Config=object, PointStruct=object, QDRANT_TIMEOUT=30,
                               QdrantClient=lambda **kw: types.SimpleNamespace(close=close),
                               qdrant_generation=types.SimpleNamespace(STAGING='staging'))
                    exec(compile(ast.Module(nodes, []), str(source), 'exec'), env)
                    original = KeyboardInterrupt('synthetic cancellation')
                    def load():
                        env['QdrantManager'](types.SimpleNamespace(
                            qdrant_host='synthetic', qdrant_port=1, collection_name='synthetic'))
                        if fail:
                            raise original
                        return 0
                    run = env['_abandon_staging_on_error'](load)
                    if fail:
                        with self.assertRaises(KeyboardInterrupt) as caught:
                            run()
                        self.assertIs(caught.exception, original)
                    elif close_fails:
                        with self.assertRaisesRegex(RuntimeError, 'close failure'):
                            run()
                    else:
                        self.assertEqual(run(), 0)
                    self.assertEqual(events, ['closed'])
                    self.assertEqual(opened, [])

    def test_enrichment_preserves_bytes_on_bad_value_and_uses_selected_wg(self):
        source = HERE / 'metadata/01_enrich_metadata.py'
        project = Mock(side_effect=lambda *args: args[-1])
        projection = types.ModuleType('tdoc_body_source_metadata')
        projection.project = project
        env = functions(source, {'update_chunks_files'}, dict(
            Path=Path, json=json, sys=sys, PROJECT_ROOT=ROOT,
            __file__=str(source), parent_tdoc_number=parent_tdoc_number,
            write_json_atomic=write_json_atomic))
        with tempfile.TemporaryDirectory() as temp, patch.dict(
                sys.modules, tdoc_body_source_metadata=projection):
            base = Path(temp)
            output = base / 'RAN5#999/R5-9999999/chunks.json'
            output.parent.mkdir(parents=True)
            meta = dict(source=['Synthetic'], release='Rel-19', agendaItem='1',
                        title='Synthetic title', customExtension='preserved')
            output.write_text(json.dumps(dict(metadata=meta, chunks=[])))
            values = {'R5-9999999': {**meta, 'type': 'discussion'}}
            stats = env['update_chunks_files'](base, values, wg='RAN5')
            self.assertEqual(stats['updated'], 1)
            self.assertEqual(project.call_args.args[1], 'RAN5')
            self.assertEqual(json.loads(output.read_text())['metadata']['customExtension'], 'preserved')
            # Make a new update necessary, then fail serialization before replacement.
            data = json.loads(output.read_text())
            data['metadata']['type'] = ''
            output.write_text(json.dumps(data))
            before = output.read_bytes()
            values['R5-9999999']['type'] = object()
            stats = env['update_chunks_files'](base, values, wg='RAN5')
            self.assertEqual(len(stats['errors']), 1)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in output.parent.iterdir()), ['chunks.json'])

    def test_short_embedding_result_is_rejected_before_point_creation(self):
        source = HERE / 'qdrant/02_load_qdrant.py'
        env = functions(source, {'process_batch'}, dict(
            EmbeddingClient=object, PointStruct=object))
        encoder = types.SimpleNamespace(embed_texts=lambda texts: [])
        with self.assertRaisesRegex(ValueError, 'Embedding/chunk cardinality'):
            env['process_batch'](encoder, ['text'], [{}])

    def test_all_metadata_fields_are_published_and_client_is_closed(self):
        source = HERE / 'qdrant/03_update_metadata.py'
        payload = dict(source=['Synthetic'], release='Rel-19', agendaItem='1',
                       title='Synthetic', type='discussion', registeredTitle='Registered',
                       coverSourceTitle='Cover', sourceMetadataStatus='verified',
                       bodySourceMetadata={'sourceSha256': 'synthetic'})
        client = Mock()
        client.get_collection.return_value = types.SimpleNamespace(points_count=1)
        with tempfile.TemporaryDirectory() as temp:
            env = functions(source, {'main'}, dict(
                argparse=argparse, DEFAULT_WG='RAN4', WG_COLLECTION={},
                get_parsed_base=lambda wg: Path(temp), time=time,
                QdrantClient=lambda **kw: client, QDRANT_HOST='synthetic', QDRANT_PORT=1,
                load_metadata_from_chunks=lambda base: {123: payload},
                defaultdict=defaultdict, json=json, BATCH_SIZE=10,
                LOG_DIR=Path(temp), datetime=datetime))
            with patch.object(sys, 'argv', ['update']), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(env['main'](), 0)
            self.assertEqual(client.set_payload.call_args.kwargs['payload'], payload)
            client.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
