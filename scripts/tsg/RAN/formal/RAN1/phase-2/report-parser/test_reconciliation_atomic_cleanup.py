#!/usr/bin/env python3
"""A failed atomic replacement leaves the old file intact and no stale temp file."""
import ast
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

PHASE = Path(__file__).resolve().parents[1]


class ReconciliationAtomicCleanup(unittest.TestCase):
    def test_replace_failure_cleans_temporary_then_retry_succeeds(self):
        for relative, name in [('report-parser/reconcile_agendas.py', 'atomic_bytes'),
                               ('neo4j/reconcile_agenda_placements.py', 'atomic')]:
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temp:
                path = PHASE / relative
                nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
                         if isinstance(n, ast.FunctionDef) and n.name == name]
                ns = {'os': os, 'tempfile': tempfile, 'Path': Path}
                shared_path = PHASE.parents[1] / 'common/meeting_slot.py'
                spec = importlib.util.spec_from_file_location('atomic_cleanup_slot', shared_path)
                shared = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(shared)
                ns['save_bytes_atomic'] = shared.save_bytes_atomic
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
                target = Path(temp) / 'target.json'
                target.write_bytes(b'old')
                for boundary in ('fsync', 'replace'):
                    for error in (OSError, KeyboardInterrupt):
                        with self.subTest(boundary=boundary, error=error.__name__):
                            target.write_bytes(b'old')
                            with mock.patch.object(os, boundary, side_effect=error('synthetic failure')):
                                with self.assertRaises(error):
                                    ns[name](target, b'new')
                            self.assertEqual(target.read_bytes(), b'old')
                            self.assertEqual(list(Path(temp).iterdir()), [target])
                            for _ in range(2):
                                ns[name](target, b'new')
                                self.assertEqual(target.read_bytes(), b'new')
                                self.assertEqual(list(Path(temp).iterdir()), [target])


if __name__ == '__main__':
    unittest.main()
