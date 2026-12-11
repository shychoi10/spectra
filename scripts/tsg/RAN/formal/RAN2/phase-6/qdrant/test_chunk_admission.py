#!/usr/bin/env python3
"""Reject ambiguous chunk identities before a selected generation is written."""
import ast
from pathlib import Path
import unittest
import types

SOURCE = Path(__file__).with_name('02_load_qdrant.py')


class ChunkAdmission(unittest.TestCase):
    def test_invalid_and_duplicate_identifiers_are_rejected(self):
        tree = ast.parse(SOURCE.read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in {'_accept_chunks', 'generate_point_id'}]
        env = {}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), env)
        accept = env['_accept_chunks']
        base = {'chunkId': 'R2-999999-001', 'tdocNumber': 'R2-999999',
                'chunkIndex': 1, 'content': 'Synthetic selected text'}
        for values in ({'chunkId': ''}, {'chunkId': ' '}, {'tdocNumber': ''},
                       {'chunkIndex': 0}, {'chunkIndex': True}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                accept([{**base, **values}])
        for chunks in ([base, base], [base, {**base, 'chunkId': 'different-id'}]):
            with self.subTest(chunks=chunks), self.assertRaises(ValueError):
                accept(chunks, require_unique=True)
        accept([base], require_unique=True)
        # Ownership filtering runs between structural admission and uniqueness.
        accept([base, base], require_unique=False)

    def test_metadata_updates_reject_duplicate_points_before_publication(self):
        loader_nodes = [n for n in ast.parse(SOURCE.read_text()).body
                        if isinstance(n, ast.FunctionDef)
                        and n.name in {'_accept_chunks', 'generate_point_id'}]
        env = {}
        exec(compile(ast.Module(body=loader_nodes, type_ignores=[]), str(SOURCE), 'exec'), env)
        update = SOURCE.with_name('03_update_metadata.py')
        node = next(n for n in ast.parse(update.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'load_metadata_from_chunks')
        base = {'chunkId': 'R2-999999-001', 'tdocNumber': 'R2-999999',
                'chunkIndex': 1, 'content': 'Synthetic selected text',
                'source': ['Synthetic'], 'release': 'Rel-19', 'agendaItem': '1',
                'title': 'Synthetic title', 'type': 'Discussion'}
        loader = types.SimpleNamespace(**env)
        loader.drop_misplaced = lambda chunks: (chunks, 0)
        values = dict(Path=Path, LOADER=loader,
                      META_FIELDS=('source', 'release', 'agendaItem', 'title', 'type'))
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(update), 'exec'), values)
        for chunks in ([base, base], [base, {**base, 'chunkId': 'different'}]):
            loader.load_chunks_from_directory = lambda path: chunks
            with self.assertRaises(ValueError):
                values['load_metadata_from_chunks'](Path('synthetic'))
        loader.load_chunks_from_directory = lambda path: [base]
        self.assertEqual(len(values['load_metadata_from_chunks'](Path('synthetic'))), 1)


if __name__ == '__main__':
    unittest.main()
