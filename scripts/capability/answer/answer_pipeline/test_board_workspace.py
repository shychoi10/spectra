#!/usr/bin/env python3
"""Offline regression checks for explicit read-only workspace federation."""
from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import types
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location('spectra_workspace_test', Path(__file__).with_name('board_workspace.py'))
workspace = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workspace)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-workspace-test-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.network = mock.patch('urllib.request.urlopen', side_effect=AssertionError('offline test'))
        self.network.start()
        self.addCleanup(self.network.stop)

    def write(self, root, relative, contents):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(contents), encoding='utf-8')
        return path

    def root(self, name='one', *, model='model-one'):
        root = self.base / name
        (root / '.git').mkdir(parents=True)
        self.write(root, workspace.BOOTSTRAP / 'resource_budget.py', '''
            def require_memory(required_bytes, *, minimum_available_bytes):
                assert required_bytes == 0 and minimum_available_bytes >= 2 << 30
        ''')
        self.write(root, workspace.BOOTSTRAP / 'python_profiles.py', '''
            def select_profile(profile, *, bootstrap_directory, environ):
                assert environ == {}
                return profile or 'cpu'
            def check_environment_profile(profile, environment, *, require_venv):
                assert profile == 'cpu' and require_venv
        ''')
        self.write(root, workspace.BOOTSTRAP / 'bounded_scope.py', '''
            def validate_selection(scope):
                return scope['selection']
            def work_dir(root, scope, wg):
                return root / 'logs/common/bootstrap/bounded' / scope['namespace'] / wg
            def material_work_dir(root, scope, wg, kind):
                return work_dir(root, scope, wg) / kind
            def selected_documents(scope, wg, kind):
                return [True]
        ''')
        self.write(root, 'scripts/common/common/__init__.py', '')
        self.write(root, 'scripts/common/common/embedding_registry.py', f'''
            from dataclasses import dataclass
            import json
            import os
            import types
            import urllib.request
            from pathlib import Path
            def offline(*args, **kwargs):
                raise OSError('offline synthetic worker')
            urllib.request.build_opener = lambda *args: types.SimpleNamespace(open=offline)
            assert 'OPENAI_API_KEY' not in os.environ
            assert 'NEO4J_PASSWORD' not in os.environ
            assert 'QDRANT_URL' not in os.environ
            assert os.environ['HF_HUB_OFFLINE'] == '1'
            @dataclass
            class Encoder:
                key: str = '{model}'
                provider: str = 'local'
                model: str = '{model}'
                revision: str = 'fixed'
                dim: int = 2
                max_tokens: int = 32
            def encoder_for(collection):
                profile = Path(os.environ['SPECTRA_EMBEDDING_CONFIG'])
                assert json.loads(profile.read_text())['model'] == '{model}'
                return Encoder()
            def local_encoder_for(collection):
                raise AssertionError('inventory must not load a model')
        ''')
        self.write(root, workspace.PIPELINE / 'board_semantic_probe.py', f'''
            import os
            from common.embedding_registry import encoder_for
            QDRANT = 'wrong-parent-endpoint'
            def run_probes(probes):
                assert os.environ['OMP_NUM_THREADS'] == '2'
                assert os.environ['TRANSFORMERS_OFFLINE'] == '1'
                assert QDRANT.startswith('http://127.0.0.1:')
                probe = probes[0]
                assert probe['query'] == 'purpose'
                assert probe['collection'] == 'ran1_trial_ts_sections'
                assert probe['release_filter'] == 'Rel-18'
                assert probe['spec_filter'] == '38.211'
                return [{{'hits': [{{'chunkId': 'same-chunk', 'score': 0.7,
                                   'text_head': encoder_for(probe['collection']).model}}],
                         'release_policy': 'pinned:Rel-18', 'retrieval_policy': {{'candidate_limit': 8}}}}]
        ''')
        self.write(root, '.env', 'SPECTRA_EMBEDDING_CONFIG=profile.json\nNEO4J_PASSWORD=private-value\n')
        self.write(root, 'profile.json', json.dumps({'model': model}))
        interpreter = root / workspace.BOOTSTRAP / '.venv-cpu/bin/python'
        interpreter.parent.mkdir(parents=True)
        interpreter.symlink_to(sys.executable)
        return root

    def row(self, root, identity='one', endpoint='http://127.0.0.1:6333'):
        return {'id': identity, 'root': str(root), 'qdrant': endpoint,
                'collections': {'ran1_ts_sections': 'ran1_trial_ts_sections'}}

    def config(self, rows):
        return self.write(self.base, 'config.json', json.dumps({'schema': 1, 'workspaces': rows}))

    def test_explicit_mapping_normalizes_endpoints_and_refuses_duplicate_backends(self):
        one, two = self.root(), self.root('two')
        value = workspace.load_config(self.config([self.row(one, endpoint='http://LOCALHOST:80/')]))
        self.assertEqual(value[0]['qdrant'], 'http://localhost:80')
        with self.assertRaisesRegex(workspace.WorkspaceError, '^duplicate_destination_across_roots$'):
            workspace.load_config(self.config([self.row(one), self.row(two, 'two')]))
        same_root = workspace.load_config(self.config([self.row(one), self.row(one, 'alias')]))
        self.assertEqual(len(same_root), 2)

    def test_schema_and_collection_kind_errors_are_explicit(self):
        root = self.root()
        for logical, actual in (('ran1_ts_sections', 'ran1_trial_tr_sections'),
                                ('ran1_tr_sections', 'opaque_collection'),
                                ('opaque_collection', 'ran1_trial_ts_sections')):
            row = self.row(root)
            row['collections'] = {logical: actual}
            with self.subTest(logical=logical, actual=actual), self.assertRaisesRegex(
                    workspace.WorkspaceError, '^collection_kind_mismatch$'):
                workspace.load_config(self.config([row]))
        path = self.write(self.base, 'duplicate.json', '{"schema":1,"schema":1,"workspaces":[]}')
        with self.assertRaisesRegex(workspace.WorkspaceError, '^duplicate_json_key$'):
            workspace.load_config(path)
        for endpoint in ('https://user:secret@localhost:6333', 'http://localhost/?token=secret',
                         'http://localhost/#secret', 'file:///tmp/qdrant'):
            with self.subTest(endpoint=endpoint), self.assertRaisesRegex(
                    workspace.WorkspaceError, '^invalid_qdrant_endpoint$'):
                workspace.load_config(self.config([self.row(root, endpoint=endpoint)]))

    def test_environment_removes_parent_profiles_credentials_and_honors_reserve(self):
        root = self.root()
        source = {'PATH': '/bin', 'HOME': str(self.base), 'OPENAI_API_KEY': 'secret',
                  'NEO4J_PASSWORD': 'secret', 'QDRANT_URL': 'wrong', 'VIRTUAL_ENV': '/wrong',
                  'SPECTRA_EMBEDDING_CONFIG': '/wrong', 'PYTHONPATH': '/wrong',
                  'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': str(4 << 30)}
        env = workspace.worker_environment(root, source)
        for key in ('OPENAI_API_KEY', 'NEO4J_PASSWORD', 'QDRANT_URL', 'VIRTUAL_ENV', 'PYTHONPATH'):
            self.assertNotIn(key, env)
        self.assertEqual(env['SPECTRA_EMBEDDING_CONFIG'], str(root / 'profile.json'))
        self.assertEqual(env['SPECTRA_MIN_AVAILABLE_MEMORY_BYTES'], str(4 << 30))
        self.assertEqual(env['HF_HUB_OFFLINE'], '1')
        self.assertEqual(env['OMP_NUM_THREADS'], '2')

    def test_search_uses_each_roots_code_profile_and_collection_in_separate_processes(self):
        one, two = self.root(model='first'), self.root('two', model='second')
        rows = workspace.load_config(self.config([self.row(one), self.row(two, 'two', 'http://127.0.0.1:6334')]))
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'parent-secret', 'NEO4J_PASSWORD': 'parent-secret',
                                          'QDRANT_URL': 'wrong', 'SPECTRA_EMBEDDING_CONFIG': '/wrong'}):
            result = workspace.execute('search', rows, query='purpose', top=1, release='Rel-18', spec='38.211', timeout=10)
        self.assertTrue(result['complete'], result)
        self.assertFalse(result['raw_scores_combined'])
        hits = [row['collections'][0]['hits'][0] for row in result['workspaces']]
        self.assertEqual([hit['text_head'] for hit in hits], ['first', 'second'])
        self.assertEqual([hit['workspace_id'] for hit in hits], ['one', 'two'])
        self.assertEqual({hit['chunkId'] for hit in hits}, {'same-chunk'})
        self.assertEqual({hit['actual_collection'] for hit in hits}, {'ran1_trial_ts_sections'})
        self.assertTrue(all('scope_sha256' in hit for hit in hits))

    def test_empty_success_and_partial_error_are_distinct_without_raw_error_text(self):
        root = self.root()
        row = self.row(root)
        row['collections']['ran1_tr_sections'] = 'ran1_trial_tr_sections'
        def run(request, **kwargs):
            if request['logical_collection'].endswith('_tr_sections'):
                raise RuntimeError('password=private-url-and-traceback')
            return {'complete': True, 'hits': [], 'metadata': {'scope': {'sha256': 'fixed'}},
                    'actual_collection': request['actual_collection']}
        with mock.patch.object(workspace, 'run_worker', side_effect=run):
            result = workspace.execute('search', [row], query='purpose')
        self.assertFalse(result['complete'])
        collections = result['workspaces'][0]['collections']
        self.assertEqual(collections[0]['hits'], [])
        self.assertTrue(collections[0]['complete'])
        self.assertFalse(collections[1]['complete'])
        self.assertNotIn('hits', collections[1])
        self.assertNotIn('private-url', json.dumps(result))

    def test_inventory_declaration_does_not_load_models_or_open_original_content(self):
        root = self.root()
        scope = {'build_mode': 'bounded', 'wgs': ['RAN1'], 'namespace': 'abc', 'requested': {'RAN1': None},
                 'selection': {'data_kinds': ['TS'], 'documents': [], 'specs': {}, 'releases': [], 'mail': None}}
        scope_path = self.write(root, 'logs/common/bootstrap/scope.json', json.dumps(scope))
        directory = 'logs/common/bootstrap/bounded/abc/RAN1/TS/'
        self.write(root, directory + 'body-manifest.json', '{"files":[{"path":"raw.docx"}]}')
        source = self.write(root, 'raw.docx', 'source must stay unopened')
        original_open = Path.open
        def guarded_open(path, *args, **kwargs):
            if path == source:
                self.fail('inventory opened an original document')
            return original_open(path, *args, **kwargs)
        fake = types.SimpleNamespace(
            validate_selection=lambda value: value['selection'], selected_documents=lambda *args: [True],
            material_work_dir=lambda *args: root / directory)
        with mock.patch.dict(sys.modules, {'bounded_scope': fake}), mock.patch.object(Path, 'open', guarded_open):
            metadata = workspace.workspace_metadata(root)
        self.assertTrue(metadata['complete'])
        self.assertEqual(metadata['scope']['sha256'], workspace.hashlib.sha256(scope_path.read_bytes()).hexdigest())
        self.assertEqual(len(metadata['manifests']), 1)
        self.assertEqual(metadata['coverage'], 'unconfirmed')
        registry = types.SimpleNamespace(encoder_for=lambda name: types.SimpleNamespace())
        registry.encoder_for = mock.Mock(side_effect=ValueError('private encoder error'))
        with mock.patch.object(workspace, 'qdrant_json', side_effect=TimeoutError('private connection error')):
            observed = workspace._inventory_collection('http://127.0.0.1:1', 'logical', 'actual', registry)
        self.assertFalse(observed['complete'])
        self.assertEqual(observed['qdrant']['state'], 'unconfirmed')
        self.assertNotIn('private', json.dumps(observed))

    def test_inventory_worker_imports_declaration_without_model_load(self):
        root = self.root()
        request = {'action': 'inventory', 'workspace': self.row(root)}
        with mock.patch.object(workspace, '_memory_checker', return_value=lambda: None):
            # The synthetic registry's local_encoder_for raises if it is ever called.
            result = workspace.run_worker(request, timeout=10)
        self.assertFalse(result['complete'])  # Offline endpoint observation is explicit.
        self.assertEqual(result['collections'][0]['encoder']['model'], 'model-one')
        self.assertEqual(result['collections'][0]['qdrant']['error'], 'qdrant_observation_failed')

    def test_assets_use_exact_physical_fetch_and_current_tools_document_resolver(self):
        root = self.root()
        # The selected workspace deliberately lacks the new document_assets module.
        self.write(root, 'scripts/common/common/embedding_registry.py',
                   "raise AssertionError('asset lookup must not import an encoder')")
        workspace.resolve_workspace_assets(root, 'ran1_ts_sections', {})
        axis = sys.modules['_workspace_tool_common.axis']
        source = axis.tree_path('corpus', wg='RAN1', doc_type='TS', slot='source', root=root) / 'source.docx'
        self.write(root, source.relative_to(root), 'private original document body')
        payload = {'chunkId': 'selected-chunk', 'text': 'private body',
                   'sourceFiles': [{'path': source.relative_to(root).as_posix()}]}
        self.write(root, workspace.PIPELINE / 'board_fetch_chunks.py', '''
            import json
            import types
            import urllib.request
            PAYLOAD = __PAYLOAD__
            class Response:
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    pass
                def read(self, limit):
                    return json.dumps({'result': {'points': [{'payload': PAYLOAD}]}}).encode()
            def open_read(request, timeout):
                assert request.get_method() == 'POST'
                assert request.full_url.endswith('/ran1_trial_ts_sections/points/scroll')
                assert json.loads(request.data) == {'filter': {'must': [
                    {'key': 'chunkId', 'match': {'value': 'selected-chunk'}}]},
                    'limit': 1, 'with_payload': True}
                return Response()
            urllib.request.build_opener = lambda *args: types.SimpleNamespace(open=open_read)
            def fetch_one(collection, chunk_id):
                response = qpost('/collections/' + collection + '/points/scroll', {
                    'filter': {'must': [{'key': 'chunkId', 'match': {'value': chunk_id}}]},
                    'limit': 1, 'with_payload': True})
                return response['result']['points'][0]['payload']
        '''.replace('__PAYLOAD__', repr(payload)))
        rows = workspace.load_config(self.config([self.row(root)]))
        result = workspace.execute('fetch', rows, collection='ran1_ts_sections', chunk_id='selected-chunk', timeout=10)
        self.assertTrue(result['complete'], result)
        selected = result['workspaces'][0]['collections'][0]
        self.assertEqual(selected['actual_collection'], 'ran1_trial_ts_sections')
        self.assertEqual(selected['chunkId'], 'selected-chunk')
        self.assertEqual(selected['chunk']['text'], 'private body')
        self.assertNotIn('document_assets', selected)
        self.assertNotIn('payload', selected)
        fetched = workspace.execute('fetch', rows, collection='ran1_ts_sections', chunk_id='selected-chunk',
                                    include_assets=True, timeout=10)
        self.assertTrue(fetched['complete'], fetched)
        selected = fetched['workspaces'][0]['collections'][0]
        self.assertEqual(selected['chunk']['text'], 'private body')
        self.assertEqual(selected['document_assets']['scope'], 'document')
        self.assertEqual(selected['document_assets']['state'], 'resolved')
        self.assertEqual(selected['document_assets']['files'][0]['path'], source.relative_to(root).as_posix())
        self.assertNotIn('private original document body', json.dumps(fetched))
        self.assertNotIn('payload', selected)

    def test_fetch_rejects_payload_identity_mismatch_before_returning_any_body(self):
        root = self.root()
        self.write(root, workspace.PIPELINE / 'board_fetch_chunks.py', '''
            def fetch_one(collection, chunk_id):
                qpost('/collections/' + collection + '/points/scroll', {
                    'filter': {'must': [{'key': 'chunkId', 'match': {'value': chunk_id}}]},
                    'limit': 1, 'with_payload': True})
        ''')
        request = {'action': 'fetch', 'workspace': self.row(root), 'logical_collection': 'ran1_ts_sections',
                   'actual_collection': 'ran1_trial_ts_sections', 'chunk_id': 'selected-chunk'}
        value = {'result': {'points': [{'payload': {'chunkId': 'different-chunk', 'text': 'private body'}}]}}
        with mock.patch.object(sys, 'path', list(sys.path)), mock.patch.object(
                workspace, 'qdrant_json', return_value=value), mock.patch.object(
                workspace, '_memory_checker', return_value=lambda: None), mock.patch.dict(
                os.environ, {'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': str(2 << 30)}):
            with self.assertRaisesRegex(workspace.WorkspaceError, '^chunk_identity_mismatch$'):
                workspace.worker(request)

    def test_fetch_normalizes_older_root_ts_tr_identity_and_optional_editions(self):
        root = self.root()
        self.write(root, workspace.PIPELINE / 'board_fetch_chunks.py', '''
            def fetch_one(collection, chunk_id):
                response = qpost('/collections/' + collection + '/points/scroll', {
                    'filter': {'must': [{'key': 'chunkId', 'match': {'value': chunk_id}}]},
                    'limit': 1, 'with_payload': True})
                payload = response['result']['points'][0]['payload']
                return {'spec': payload.get('specNumber'), 'text': payload['text'], 'legacy': True}
        ''')
        payload = {'chunkId': 'selected', 'specNumber': '38.211', 'trNumber': '38.900', 'text': 'full body',
                   'specReleases': ['Rel-18'], 'isLatest': False, 'releaseAware': True, 'sourceFile': 'source.docx'}
        value = {'result': {'points': [{'payload': payload}]}}
        for kind, expected in (('ts', '38.211'), ('tr', '38.900')):
            request = {'action': 'fetch', 'workspace': self.row(root), 'logical_collection': f'ran1_{kind}_sections',
                       'actual_collection': f'ran1_trial_{kind}_sections', 'chunk_id': 'selected'}
            with self.subTest(kind=kind), mock.patch.object(sys, 'path', list(sys.path)), mock.patch.object(
                    workspace, 'qdrant_json', return_value=value), mock.patch.object(
                    workspace, '_memory_checker', return_value=lambda: None), mock.patch.dict(
                    os.environ, {'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': str(2 << 30)}):
                result = workspace.worker(request)
            self.assertEqual(result['chunk']['spec'], expected)
            self.assertEqual(result['chunk']['text'], 'full body')
            self.assertEqual(result['chunk']['char_len'], len('full body'))
            self.assertEqual(result['chunk']['collection'], f'ran1_trial_{kind}_sections')
            for key in ('specReleases', 'isLatest', 'releaseAware', 'sourceFile'):
                self.assertEqual(result['chunk'][key], payload[key])

    def _program(self, program, *, stdout_limit=128, stderr_limit=128, timeout=3):
        self.program_number = getattr(self, 'program_number', 0) + 1
        root = self.root('program-' + str(self.program_number))
        real_popen = subprocess.Popen
        paths = []
        def launch(argv, **kwargs):
            paths.append(Path(argv[-1]).parent)
            return real_popen([sys.executable, '-I', '-B', '-c', program], **kwargs)
        with mock.patch.object(workspace.subprocess, 'Popen', side_effect=launch), mock.patch.object(
                workspace, '_memory_checker', return_value=lambda: None):
            try:
                return workspace.run_worker({'action': 'inventory', 'workspace': self.row(root)},
                                            timeout=timeout, stdout_limit=stdout_limit, stderr_limit=stderr_limit)
            finally:
                self.assertTrue(paths)
                self.assertFalse(paths[0].exists(), 'temporary request directory must be removed')

    def test_successful_exit_still_rejects_oversize_stdout_and_stderr(self):
        for stream, code in ((1, 'worker_stdout_too_large'), (2, 'worker_stderr_too_large')):
            with self.subTest(stream=stream), self.assertRaisesRegex(workspace.WorkspaceError, '^' + code + '$'):
                self._program(f'import os; os.write({stream}, b"x" * 4096)')

    def test_timeout_kills_worker_and_cleans_temporary_request(self):
        with self.assertRaisesRegex(workspace.WorkspaceError, '^worker_timeout$'):
            self._program('import time; time.sleep(10)', timeout=0.1)

    def test_timeout_reaps_descendant_after_leader_exits(self):
        pid_path = self.base / 'descendant.pid'
        program = ('import subprocess, sys; from pathlib import Path; '
                   'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]); '
                   f'Path({str(pid_path)!r}).write_text(str(child.pid))')
        with self.assertRaisesRegex(workspace.WorkspaceError, '^worker_timeout$'):
            self._program(program, timeout=0.3)
        pid = int(pid_path.read_text())
        status = Path(f'/proc/{pid}/stat')
        deadline = time.monotonic() + 1
        while status.exists() and status.read_text().split()[2] != 'Z' and time.monotonic() < deadline:
            time.sleep(0.01)  # SIGKILL delivery is asynchronous for the reparented child.
        if status.exists():
            self.assertEqual(status.read_text().split()[2], 'Z', 'descendant must have stopped')

    def test_nonzero_or_invalid_worker_output_is_sanitized(self):
        for program, code in (('import sys; print("private error", file=sys.stderr); sys.exit(1)', 'worker_failed'),
                              ('print("private invalid result")', 'worker_invalid_output')):
            with self.subTest(code=code), self.assertRaisesRegex(workspace.WorkspaceError, '^' + code + '$'):
                self._program(program)

    def test_qdrant_transport_rejects_writes_and_caps_response(self):
        with self.assertRaisesRegex(workspace.WorkspaceError, '^qdrant_write_refused$'):
            workspace.qdrant_json('http://127.0.0.1:1', '/collections/a', {'vectors': {}})
        with self.assertRaisesRegex(workspace.WorkspaceError, '^qdrant_read_path_refused$'):
            workspace.qdrant_json('http://127.0.0.1:1', '/collections/a/points/delete', {})
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'x' * (workspace.WORKER_BYTES + 1)
        opener = mock.Mock()
        opener.open.return_value = response
        with mock.patch.object(workspace.urllib.request, 'build_opener', return_value=opener), self.assertRaisesRegex(
                workspace.WorkspaceError, '^qdrant_response_too_large$'):
            workspace.qdrant_json('http://127.0.0.1:1', '/collections/a')
        response.__enter__.return_value.read.assert_called_once_with(workspace.WORKER_BYTES + 1)


if __name__ == '__main__':
    unittest.main()
