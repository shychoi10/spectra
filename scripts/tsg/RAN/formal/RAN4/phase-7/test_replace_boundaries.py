"""Small offline generation replacement checks using actual loader functions."""
import ast
import contextlib
import functools
import io
import os
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[6]
WG = os.environ.get('SPECTRA_TEST_WG', 'RAN4')
SOURCE = ROOT / 'scripts/tsg/RAN/formal' / WG / 'phase-7/qdrant/01_load_qdrant.py'


def extract(names, env):
    nodes = [node for node in ast.parse(SOURCE.read_text()).body if getattr(node, 'name', '') in names]
    exec(compile(ast.Module(nodes, []), str(SOURCE), 'exec'), env)
    return env


class ReplaceBoundaries(unittest.TestCase):
    def test_incomplete_generation_never_prunes_previous_points(self):
        good = dict(chunkId='synthetic-1', specNumber='38.101', text='Synthetic content')
        for chunks in ([good, {**good, 'chunkId': 'synthetic-2', 'text': ''}], [good]):
            with self.subTest(mixed_empty=len(chunks) == 2):
                manager = Mock(upserted={123}, mode='in_place')
                manager.get_collection_info.return_value = dict(points_count=1)
                config = types.SimpleNamespace(collection_name='synthetic', embedding_model='local',
                    embedding_dim=1, parsed_base=Path('/synthetic'), encoder=types.SimpleNamespace(provider='local'), batch_size=2)
                env = extract({'load_to_qdrant'}, dict(
                    Config=object, _abandon_staging_on_error=lambda fn: fn,
                    load_all_chunks=lambda *a, **kw: chunks, _accept_chunks=lambda rows: None,
                    EmbeddingClient=lambda cfg: object(), QdrantManager=lambda cfg: manager,
                    process_batch=lambda *args: ([], 0), time=time))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(env['load_to_qdrant'](config, recreate=True), 1)
                manager.finish_replace.assert_not_called()
                if len(chunks) == 2:
                    manager.create_collection.assert_not_called()
                else:
                    manager.abandon_replace.assert_called_once()

    def test_owned_client_is_closed_and_original_interruption_survives(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                opened, closed = [], []
                def close():
                    closed.append(True)
                    if cancel:
                        raise RuntimeError('synthetic close error')
                env = extract({'_abandon_staging_on_error', 'QdrantManager'}, dict(
                    functools=functools, _STAGING_OPEN=opened, Config=object, PointStruct=object,
                    QDRANT_TIMEOUT=1, qdrant_generation=types.SimpleNamespace(STAGING='staging'),
                    QdrantClient=lambda **kw: types.SimpleNamespace(close=close)))
                original = KeyboardInterrupt('synthetic cancellation')
                def load():
                    env['QdrantManager'](types.SimpleNamespace(qdrant_host='synthetic',
                        qdrant_port=1, collection_name='synthetic'))
                    if cancel:
                        raise original
                    return 0
                run = env['_abandon_staging_on_error'](load)
                if cancel:
                    with self.assertRaises(KeyboardInterrupt) as caught:
                        run()
                    self.assertIs(caught.exception, original)
                else:
                    self.assertEqual(run(), 0)
                self.assertEqual(closed, [True])
                self.assertEqual(opened, [])


if __name__ == '__main__':
    unittest.main()
