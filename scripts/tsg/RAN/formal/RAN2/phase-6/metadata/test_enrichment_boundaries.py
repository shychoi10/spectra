#!/usr/bin/env python3
"""Exercise metadata publication and CLI failure without a database."""
import argparse
import ast
from contextlib import ExitStack, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common.atomic_io import write_json_atomic
from common import credentials, service_endpoints

SOURCE = Path(__file__).with_name('01_enrich_metadata.py')


def functions(**values):
    names = {'update_chunks_files', 'main'}
    nodes = [n for n in ast.parse(SOURCE.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    env = dict(argparse=argparse, Path=Path, json=json, sys=sys, time=time,
               __file__=str(SOURCE), PROJECT_ROOT=ROOT, WG='RAN2', TDOC_PREFIX='R2-',
               NEO4J_URI='synthetic', NEO4J_AUTH=('test', 'test'),
               parent_tdoc_number=lambda value: value,
               write_json_atomic=write_json_atomic)
    env.update(values)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), env)
    return env


def actual_enrichment(wg):
    """WG의 실제 모듈을 읽고, import 시 자격증명 조회만 합성 값으로 대체한다."""
    source = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-6/metadata/01_enrich_metadata.py'
    spec = importlib.util.spec_from_file_location(f'enrichment_boundary_{wg}', source)
    module = importlib.util.module_from_spec(spec)
    with patch.object(credentials, 'neo4j_auth', return_value=('synthetic', 'synthetic')), \
         patch.object(service_endpoints, 'neo4j_uri', return_value='bolt://synthetic.invalid:1'):
        spec.loader.exec_module(module)
    return module


class EnrichmentBoundaries(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        # PROJECT_ROOT는 임시 입력을 가리켜도 공용 구현은 실제 소스에서 가져온다.
        self.contexts.enter_context(patch.object(sys, 'path',
            [str(ROOT / 'scripts/tsg/RAN/formal/common'), *sys.path]))
        self.contexts.enter_context(patch('socket.create_connection', side_effect=AssertionError('network disabled')))
        self.contexts.enter_context(patch('socket.socket.connect', side_effect=AssertionError('network disabled')))

    def test_all_wg_actual_type_completion_and_dry_run(self):
        """type만 빈 입력을 보강하고, 완성된 입력과 dry-run의 기존 파일은 유지한다."""
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            module = actual_enrichment(wg)
            self.assertIs(module.write_json_atomic, write_json_atomic)
            for mode in ('missing_type', 'complete', 'dry_run'):
                with self.subTest(wg=wg, mode=mode), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    number = f'R{wg[-1]}-999999'
                    chunk = root / 'parsed' / f'{wg}#999' / number / 'chunks.json'
                    chunk.parent.mkdir(parents=True)
                    metadata = dict(source=['Synthetic'], release='Rel-19', agendaItem='1', title='Title')
                    if mode == 'complete':
                        metadata['type'] = 'Discussion'
                    before = json.dumps({'metadata': metadata, 'chunks': [{'text': '본문 유지'}]},
                                        ensure_ascii=False).encode()
                    chunk.write_bytes(before)
                    chunk.chmod(0o640)
                    # 임시 저장소에는 원문 출처 보정 목록이 없다. 실제 project()가 그대로 통과한다.
                    with patch.object(module, 'PROJECT_ROOT', root):
                        stats = module.update_chunks_files(root / 'parsed',
                            {number: {**metadata, 'type': 'Discussion'}}, dry_run=mode == 'dry_run')
                    self.assertEqual(stats['total'], 1)
                    self.assertEqual(stats['errors'], [])
                    self.assertEqual(chunk.stat().st_mode & 0o777, 0o640)
                    if mode == 'missing_type':
                        self.assertEqual(stats['updated'], 1)
                        result = json.loads(chunk.read_bytes())
                        self.assertEqual(result['metadata']['type'], 'Discussion')
                        self.assertEqual(result['chunks'], [{'text': '본문 유지'}])
                    else:
                        self.assertEqual(chunk.read_bytes(), before)
                        self.assertEqual(stats['already_complete'], int(mode == 'complete'))
                        self.assertEqual(stats['updated'], int(mode == 'dry_run'))
                    self.assertEqual({p.name for p in chunk.parent.iterdir()}, {'chunks.json'})

    def test_all_wg_actual_atomic_failures_preserve_bytes_permissions_and_other_files(self):
        """동기화·교체 오류와 중단은 기존 JSON과 권한을 보존하고 자신의 임시 파일을 지운다."""
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            module = actual_enrichment(wg)
            self.assertIs(module.write_json_atomic, write_json_atomic)
            for boundary in ('fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(wg=wg, boundary=boundary, error=error.__name__), \
                         tempfile.TemporaryDirectory() as directory:
                        root = Path(directory)
                        number = f'R{wg[-1]}-999999'
                        chunk = root / 'parsed' / f'{wg}#999' / number / 'chunks.json'
                        chunk.parent.mkdir(parents=True)
                        metadata = dict(source=['Synthetic'], release='Rel-19', agendaItem='1', title='Title')
                        before = json.dumps({'metadata': metadata, 'chunks': [{'text': '기존 본문'}]},
                                            ensure_ascii=False).encode()
                        chunk.write_bytes(before)
                        chunk.chmod(0o640)
                        other = chunk.parent / '.unrelated.tmp'
                        other.write_bytes(b'leave unchanged')
                        with patch.object(module, 'PROJECT_ROOT', root), \
                             patch(f'common.atomic_io.os.{boundary}', side_effect=error('synthetic publication failure')) as fail:
                            if error is KeyboardInterrupt:
                                with self.assertRaisesRegex(KeyboardInterrupt, 'synthetic publication failure'):
                                    module.update_chunks_files(root / 'parsed',
                                        {number: {**metadata, 'type': 'Discussion'}})
                            else:
                                stats = module.update_chunks_files(root / 'parsed',
                                    {number: {**metadata, 'type': 'Discussion'}})
                                self.assertEqual(stats['updated'], 0)
                                self.assertEqual(len(stats['errors']), 1)
                                self.assertIn('synthetic publication failure', stats['errors'][0]['error'])
                            fail.assert_called_once()
                        self.assertEqual(chunk.read_bytes(), before)
                        self.assertEqual(chunk.stat().st_mode & 0o777, 0o640)
                        self.assertEqual(other.read_bytes(), b'leave unchanged')
                        self.assertEqual({p.name for p in chunk.parent.iterdir()},
                                         {'chunks.json', '.unrelated.tmp'})

    def test_missing_type_is_enriched_and_failed_serialization_keeps_original(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            chunk = base / 'RAN2#999' / 'R2-999999' / 'chunks.json'
            chunk.parent.mkdir(parents=True)
            meta = dict(source=['Synthetic'], release='Rel-19', agendaItem='1', title='Title')
            original = json.dumps({'metadata': meta, 'chunks': []})
            chunk.write_text(original)
            project = types.ModuleType('tdoc_body_source_metadata')
            project.project = lambda *args: args[-1]
            before_path = sys.path[:]
            try:
                with patch.dict(sys.modules, {'tdoc_body_source_metadata': project}):
                    env = functions()
                    values = {**meta, 'type': 'Discussion'}
                    stats = env['update_chunks_files'](base, {'R2-999999': values})
                    self.assertEqual(stats['updated'], 1)
                    self.assertEqual(json.loads(chunk.read_text())['metadata']['type'], 'Discussion')
                    chunk.write_text(original)
                    values['type'] = object()
                    stats = env['update_chunks_files'](base, {'R2-999999': values})
                    self.assertEqual(len(stats['errors']), 1)
                    self.assertEqual(chunk.read_text(), original)
            finally:
                sys.path[:] = before_path

    def test_fetch_failure_returns_failure_and_closes_driver(self):
        closed = []
        driver = types.SimpleNamespace(close=lambda: closed.append(True))
        env = functions(GraphDatabase=types.SimpleNamespace(driver=lambda *a, **k: driver),
                        get_parsed_base=lambda: Path('synthetic'),
                        fetch_all_metadata=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('fetch')))
        with patch.object(sys, 'argv', ['enrich']), redirect_stdout(io.StringIO()):
            self.assertEqual(env['main'](), 1)
        self.assertEqual(closed, [True])

    def test_unlabelled_search_is_not_a_pass(self):
        source = SOURCE.parents[1] / 'validation/04_validate_search.py'
        node = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'evaluate_result')
        env = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
        for results in ([], [{'tdocNumber': 'R2-999999', 'score': 1.0}]):
            self.assertEqual(env['evaluate_result']({}, results)['status'], 'UNVERIFIED_LABELS')


if __name__ == '__main__':
    unittest.main()
