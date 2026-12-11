#!/usr/bin/env python3
"""test_update_tr_transaction.py — TR 배치 중단과 복구 자료 보존 회귀.

Spec: docs/tsg/build/standards/extraction_policy.md.
Ontology: TR 원문 슬롯의 기존 바이트 및 이전 판 이력 보존.
Cycle: synthetic response → isolated production AST → interrupted publication.
배경: 파일 이동 전후에 중단되거나 복구가 실패해도 기존 파일의 바이트를 보존한다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-0 -p test_update_tr_transaction.py
LLM 호출: 0건. 실제 HTTP·ZIP/XML·원문·서비스 대신 가짜 응답과 임시 일반 바이트를 쓴다.
"""
from pathlib import Path
import ast
import builtins
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import os
import shutil
import socket
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
SOURCE = PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-0/update_tr.py"
class Rollback(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.records, self.roots, self.external_attempts = [], [], []
        def deny(*args, **kwargs):
            self.external_attempts.append("external operation")
            raise AssertionError("external operation denied")
        self.stack.enter_context(patch.object(socket.socket, "connect", deny))
        self.stack.enter_context(patch.object(socket, "create_connection", deny))
        self.stack.enter_context(patch.object(os, "killpg", deny, create=True))
        for name in ("Popen", "run", "call", "check_call", "check_output"):
            self.stack.enter_context(patch.object(subprocess, name, deny))
        original_import = builtins.__import__
        def guarded_import(name, *args, **kwargs):
            if name.split(".")[0] in {"requests", "httpx", "urllib", "neo4j", "qdrant_client", "torch", "transformers", "uno"}:
                return deny()
            return original_import(name, *args, **kwargs)
        self.stack.enter_context(patch.object(builtins, "__import__", guarded_import))
        self.source_bytes = SOURCE.read_bytes()
        tree = ast.parse(self.source_bytes)
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "download_and_extract")
        self.code = compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec")

    def test_publication_boundaries(self):
        for case in ('publish_interrupt', 'old_after_interrupt', 'publish_after_interrupt', 'history_after_interrupt', 'publish_oserror', 'normal', 'recovery_interrupt'):
            with self.subTest(case=case):
                with tempfile.TemporaryDirectory(prefix='f3656-fake-') as temporary:
                    base = Path(temporary)
                    self.roots.append(base)
                    dest = base / 'source'
                    dest.mkdir()
                    original = {'native.doc': b'old original document',
                                'old.zip': b'old original archive',
                                'older.DOC': b'old uppercase native document',
                                'older.DOCX': b'old uppercase document',
                                'older.DoCx': b'old mixed-case document',
                                'OLDER.ZIP': b'old uppercase archive',
                                'unrelated.bin': b'old unrelated bytes'}
                    for name, value in original.items():
                        (dest / name).write_bytes(value)
                    # DOCX처럼 이름 붙은 디렉터리와 내부 첨부 파일은 교체 대상이 아닙니다.
                    attachment = dest / 'assets.docx' / 'keep.bin'
                    attachment.parent.mkdir()
                    attachment.write_bytes(b'old attachment bytes')
                    primary = KeyboardInterrupt('synthetic transaction interrupt')
                    fired, moves, recovery_fired = [], [], []
                    def replace(source, target):
                        source, target = Path(source), Path(target)
                        if case == 'recovery_interrupt' and fired and source.parent.name == 'previous' and target.name == 'native.doc' and not recovery_fired:
                            recovery_fired.append('restore denied')
                            raise OSError('synthetic recovery failure')
                        boundary = ('old_after_interrupt' if target.parent.name == 'previous' and source.name == 'native.doc'
                                    else 'publication' if source.parent.name == 'unpacked'
                                    else 'history_after_interrupt' if source.name == 'previous' and target.parent.name == '.history' else None)
                        fault = not fired and ((case in ('publish_interrupt', 'publish_after_interrupt', 'publish_oserror', 'recovery_interrupt') and boundary == 'publication') or case == boundary)
                        moves.append([str(source.relative_to(base)), str(target.relative_to(base))])
                        if fault and case in ('publish_interrupt', 'publish_oserror', 'recovery_interrupt'):
                            fired.append(case)
                            raise OSError('synthetic publication error') if case == 'publish_oserror' else primary
                        os.replace(source, target)
                        if fault:
                            fired.append(case)
                            raise primary
                    class FakeZip:
                        def __init__(self, *a, **kw): pass
                        def __enter__(self): return self
                        def __exit__(self, *a): return False
                        def testzip(self): return None
                        def namelist(self): return ['native.doc']
                    def extract(archive, unpacked):
                        (unpacked / 'native.doc').write_bytes(b'new synthetic document')
                    response = types.SimpleNamespace(status_code=200, content=b'new synthetic archive', url='https://fixture.invalid/new.zip')
                    ns = dict(Path=Path, io=io, tempfile=tempfile, datetime=datetime, timezone=timezone, hashlib=hashlib,
                              os=types.SimpleNamespace(environ=os.environ, replace=replace), shutil=shutil,
                              SESSION=types.SimpleNamespace(get=lambda *a, **kw: response, headers={}),
                              LAST_SPEC_RESULT={}, source_headers=lambda: {'User-Agent': 'SPECTRA/1.0'},
                              _get_ftp_series=lambda _: 'https://fixture.invalid',
                              zipfile=types.SimpleNamespace(ZipFile=FakeZip, BadZipFile=ValueError), extractall_unshared=extract)
                    exec(self.code, ns)
                    result, caught = None, None
                    log = io.StringIO()
                    with contextlib.redirect_stdout(log):
                        try:
                            result = ns['download_and_extract']('38.100', 'new.zip', dest)
                        except BaseException as exc:
                            caught = exc
                    state = {str(p.relative_to(dest)): p.read_bytes().hex() for p in dest.rglob('*') if p.is_file()}
                    self.records.append(dict(case=case, fired=fired, result=result, caught=type(caught).__name__ if caught else None,
                                        primary_identity=caught is primary, files_hex=state, moves=moves, log=log.getvalue()))
                    self.assertEqual((dest / 'unrelated.bin').read_bytes(), original['unrelated.bin'])
                    self.assertEqual(attachment.read_bytes(), b'old attachment bytes')
                    if case != 'recovery_interrupt':
                        self.assertFalse(list(dest.glob('.update-*')))
                    if case == 'recovery_interrupt':
                        self.assertIs(caught, primary)
                        self.assertTrue(recovery_fired, 'rollback was not attempted')
                        copies = [p for p in dest.rglob('*') if p.is_file() and p.read_bytes() == original['native.doc']]
                        self.assertTrue(copies, 'old bytes lost during recovery failure')
                        self.assertTrue(list(dest.glob('.update-*')), 'recovery directory was deleted')
                        self.assertIn(str(dest), log.getvalue())
                    elif case == 'normal':
                        self.assertIsNone(caught)
                        self.assertIs(result, True)
                        self.assertEqual((dest / 'native.doc').read_bytes(), b'new synthetic document')
                        self.assertEqual((dest / 'new.zip').read_bytes(), response.content)
                        history_values = [p.read_bytes() for p in (dest / '.history').rglob('*') if p.is_file()]
                        for name, value in original.items():
                            if Path(name).suffix.lower() in {'.zip', '.doc', '.docx'}:
                                self.assertIn(value, history_values)
                                if name != 'native.doc':
                                    self.assertFalse((dest / name).exists())
                        self.assertEqual([p.name for p in dest.iterdir()
                                          if p.is_file() and p.suffix.lower() in {'.doc', '.docx'}],
                                         ['native.doc'])
                    else:
                        if case == 'publish_oserror':
                            self.assertIsNone(caught)
                            self.assertIs(result, False)
                        else:
                            self.assertIs(caught, primary)
                        for name, value in original.items():
                            self.assertTrue((dest / name).exists(), name + ' missing after rollback')
                            self.assertEqual((dest / name).read_bytes(), value)
                        self.assertFalse((dest / 'new.zip').exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
