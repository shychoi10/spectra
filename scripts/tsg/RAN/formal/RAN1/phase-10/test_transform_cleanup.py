#!/usr/bin/env python3
"""Interrupted conversion reaps a real owned child and removes temporary folders."""
import ast
import zipfile
from lxml import etree
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'scripts/common/bootstrap/process_stream.py').is_file())
sys.path.insert(0, str(ROOT / 'scripts/common/bootstrap'))
from process_stream import stop_process_group


class TransformCleanup(unittest.TestCase):
    def test_keyboard_interrupt_reaps_child_and_temporary_directories(self):
        cases = [(wg, 'phase-0/transform/01_transform_doc_to_docx.py', 'convert_doc_to_docx')
                 for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5')]
        cases.extend((wg, 'phase-10/data-collection/03_transform_meeting.py', 'convert_to_docx')
                     for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'))
        for wg, relative, function in cases:
            with self.subTest(wg=wg, relative=relative), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = root / 'sample.doc'
                source.write_bytes(b'synthetic')
                child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
                                         start_new_session=True, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True)
                def interrupted(**kwargs):
                    raise KeyboardInterrupt('synthetic interruption')
                child.communicate = interrupted
                fake_subprocess = types.SimpleNamespace(Popen=lambda *a, **kw: child,
                    PIPE=subprocess.PIPE, TimeoutExpired=subprocess.TimeoutExpired)
                ns = dict(Path=Path, os=os, shutil=shutil, subprocess=fake_subprocess,
                          tempfile=types.SimpleNamespace(mkdtemp=lambda **kw: tempfile.mkdtemp(dir=root, **kw)),
                          CONVERT_TIMEOUT_SEC=1, stop_process_group=stop_process_group,
                          OUTCOME_OK='ok', OUTCOME_TIMEOUT='timeout', OUTCOME_ERROR='error')
                path = ROOT / 'scripts/tsg/RAN/formal' / wg / relative
                nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
                         if isinstance(n, ast.FunctionDef) and n.name == function]
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
                args = [source, root / 'output.docx']
                if function == 'convert_to_docx': args.append('synthetic-soffice')
                try:
                    with self.assertRaises(KeyboardInterrupt):
                        ns[function](*args)
                    self.assertIsNotNone(child.poll())
                    self.assertEqual([source], list(root.iterdir()))
                finally:
                    if child.poll() is None: stop_process_group(child)
                    child.stdout.close()
                    child.stderr.close()


    def test_repackage_preserves_foreign_partial_and_cleans_interrupted_temporary(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            path = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-10/data-collection/03_transform_meeting.py'
            nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
                     if isinstance(n, ast.FunctionDef) and n.name == 'repackage_docm_to_docx']
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source, output = root / 'sample.docm', root / 'sample.docx'
                foreign = root / 'sample.docx.part'
                foreign.write_bytes(b'foreign in-progress file')
                with zipfile.ZipFile(source, 'w') as archive:
                    archive.writestr('word/document.xml', b'<document/>')
                ns = dict(Path=Path, tempfile=tempfile, zipfile=zipfile, shutil=shutil,
                          etree=etree, _VBA_PARTS=set())
                if any(isinstance(node, ast.FunctionDef) and node.name == 'valid_docx'
                       for node in ast.parse(path.read_text(encoding='utf-8')).body):
                    ns['valid_docx'] = runpy.run_path(str(path), run_name='cleanup_dependency')['valid_docx']
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
                self.assertTrue(ns['repackage_docm_to_docx'](source, output))
                self.assertEqual(foreign.read_bytes(), b'foreign in-progress file')
                with zipfile.ZipFile(output) as archive:
                    self.assertEqual(archive.read('word/document.xml'), b'<document/>')
                output.unlink()
                with zipfile.ZipFile(source, 'w') as archive:
                    archive.writestr('word/document.xml', b'<document/>')
                    archive.writestr('[Content_Types].xml', b'<Types/>')
                def interrupted(*args):
                    raise KeyboardInterrupt('synthetic interruption')
                ns['_rewrite_content_types'] = interrupted
                with self.assertRaises(KeyboardInterrupt):
                    ns['repackage_docm_to_docx'](source, output)
                self.assertFalse(output.exists())
                self.assertEqual(set(root.iterdir()), {source, foreign})


if __name__ == '__main__':
    unittest.main()
