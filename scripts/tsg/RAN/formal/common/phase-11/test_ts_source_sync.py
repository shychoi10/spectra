#!/usr/bin/env python3
"""Interrupted TS source replacement preserves the previous local edition."""
import ast
import logging
import os
from pathlib import Path
import shutil
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
SOURCE = ROOT / 'scripts/tsg/RAN/formal/RAN3/phase-11/tasks/ts_kg.py'


class SourceSync(unittest.TestCase):
    def test_interrupted_placement_restores_displaced_edition(self):
        tree = ast.parse(SOURCE.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'sync_source')
        env = dict(Phase11Config=object, Path=Path, tempfile=tempfile, shutil=shutil,
                   os=os, logger=logging.getLogger('synthetic.ts.sync'),
                   orphan_conversions=lambda *args: [])
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), env)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            incoming = root / 'incoming'
            incoming.mkdir()
            (incoming / 'new.docx').write_bytes(b'new edition')
            env['TS_DIR'] = root / 'TS'
            old_dir = root / 'TS/RAN3/source/38.211/Rel-19'
            old_dir.mkdir(parents=True)
            (old_dir / 'old.docx').write_bytes(b'previous edition')
            config = types.SimpleNamespace(wg_name='RAN3', get_ts_docx_dir=lambda spec: incoming)
            real_replace = os.replace

            def interrupt_new_placement(source, target):
                if Path(source).parent.name == 'new':
                    raise KeyboardInterrupt('synthetic interruption before placement')
                return real_replace(source, target)

            with patch.object(os, 'replace', side_effect=interrupt_new_placement):
                with self.assertRaises(KeyboardInterrupt):
                    env['sync_source'](config, '38.211', 'Rel-19')
            self.assertEqual((old_dir / 'old.docx').read_bytes(), b'previous edition')
            self.assertFalse((old_dir / 'new.docx').exists())
            self.assertFalse(list(old_dir.glob('.sync-*')))
            self.assertEqual((incoming / 'new.docx').read_bytes(), b'new edition')

            for interrupted_parent in (old_dir.name, 'new'):
                def interrupt_after_rename(source, target):
                    real_replace(source, target)
                    if Path(source).parent.name == interrupted_parent:
                        raise KeyboardInterrupt('synthetic interrupt after rename')

                with self.subTest(after_rename=interrupted_parent):
                    with patch.object(os, 'replace', side_effect=interrupt_after_rename):
                        with self.assertRaises(KeyboardInterrupt):
                            env['sync_source'](config, '38.211', 'Rel-19')
                    self.assertEqual((old_dir / 'old.docx').read_bytes(), b'previous edition')
                    self.assertFalse((old_dir / 'new.docx').exists())
                    self.assertFalse(list(old_dir.glob('.sync-*')))

            def fail_placement_and_restore(source, target):
                if Path(source).parent.name == 'new':
                    raise KeyboardInterrupt('synthetic placement interruption')
                if Path(source).parent.name == 'previous':
                    raise OSError('synthetic restore failure')
                return real_replace(source, target)

            with patch.object(os, 'replace', side_effect=fail_placement_and_restore):
                with self.assertLogs('synthetic.ts.sync', level='ERROR'):
                    with self.assertRaisesRegex(OSError, 'restore failure'):
                        env['sync_source'](config, '38.211', 'Rel-19')
            backups = list(old_dir.glob('.sync-*/previous/old.docx'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b'previous edition')


if __name__ == '__main__':
    unittest.main()
