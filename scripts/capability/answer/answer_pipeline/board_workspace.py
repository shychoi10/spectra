#!/usr/bin/env python3
"""Read explicitly mapped local workspaces without changing services or collections.

Inventory separates stored corpus declarations, live Qdrant observations and unknown
coverage. Search runs each collection in its workspace's prepared Python environment
and keeps scores in that collection's result group. The mapping belongs to this CLI.
"""
from __future__ import annotations

import argparse
import contextlib
from dataclasses import asdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

SCHEMA = 1
CONFIG_BYTES = 1 << 20
METADATA_BYTES = 8 << 20
WORKER_BYTES = 2 << 20
STDERR_BYTES = 128 << 10
OUTPUT_BYTES = 8 << 20
MIN_MEMORY_BYTES = 2 << 30
PIPELINE = Path('scripts/capability/answer/answer_pipeline')
BOOTSTRAP = Path('scripts/common/bootstrap')
MANIFEST_NAMES = ('source-manifest.json', 'body-manifest.json', 'input-manifest.json',
                  'parsed-manifest.json', 'chunks-manifest.json')


class WorkspaceError(ValueError):
    """A fixed public code; exception text from dependencies is kept private."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WorkspaceError('duplicate_json_key')
        result[key] = value
    return result


def _read_json(path: Path, limit: int = CONFIG_BYTES):
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise WorkspaceError('metadata_too_large')
    return json.loads(raw, object_pairs_hook=_object), raw


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _kind(collection: str) -> str | None:
    return next((kind for kind in ('ts', 'tr') if collection.endswith(f'_{kind}_sections')), None)


def _endpoint(value: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(value)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or any(char.isspace() for char in value)
                or not re.fullmatch(r'[A-Za-z0-9/_\-.]*', parsed.path)
                or '..' in parsed.path.split('/')):
            raise ValueError()
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        if parsed.port == 0:
            raise ValueError()
        host = parsed.hostname.lower()
        host = f'[{host}]' if ':' in host else host
        return f'{parsed.scheme}://{host}:{port}' + parsed.path.rstrip('/')
    except (AttributeError, TypeError, ValueError):
        raise WorkspaceError('invalid_qdrant_endpoint') from None


def load_config(path: Path) -> list[dict]:
    try:
        value, _ = _read_json(path)
    except WorkspaceError:
        raise
    except (OSError, ValueError, UnicodeError):
        raise WorkspaceError('config_unreadable') from None
    if (not isinstance(value, dict) or set(value) != {'schema', 'workspaces'}
            or type(value['schema']) is not int or value['schema'] != SCHEMA
            or not isinstance(value['workspaces'], list) or not 1 <= len(value['workspaces']) <= 32):
        raise WorkspaceError('invalid_workspace_config')
    workspaces, identities, destinations = [], set(), {}
    for row in value['workspaces']:
        if (not isinstance(row, dict) or set(row) != {'id', 'root', 'qdrant', 'collections'}
                or not isinstance(row['id'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', row['id'])
                or row['id'] in identities or not isinstance(row['root'], str)):
            raise WorkspaceError('invalid_workspace_identity')
        root = Path(row['root']).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise WorkspaceError('workspace_root_unavailable')
        root = root.resolve()
        required = ('.git', PIPELINE / 'board_semantic_probe.py',
                    Path('scripts/common/common/embedding_registry.py'), BOOTSTRAP / 'resource_budget.py',
                    BOOTSTRAP / 'python_profiles.py', BOOTSTRAP / 'bounded_scope.py')
        if not all((root / item).exists() for item in required):
            raise WorkspaceError('workspace_code_unavailable')
        endpoint = _endpoint(row['qdrant'])
        mapping = row['collections']
        if not isinstance(mapping, dict) or not 1 <= len(mapping) <= 64:
            raise WorkspaceError('invalid_collection_mapping')
        actual_names = set()
        for logical, actual in mapping.items():
            if any(not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', name)
                   for name in (logical, actual)):
                raise WorkspaceError('invalid_collection_mapping')
            if (_kind(logical) or _kind(actual)) and _kind(logical) != _kind(actual):
                raise WorkspaceError('collection_kind_mismatch')
            if actual in actual_names:
                raise WorkspaceError('duplicate_collection_mapping')
            destination = endpoint, actual
            if destination in destinations and destinations[destination] != root:
                raise WorkspaceError('duplicate_destination_across_roots')
            destinations[destination] = root
            actual_names.add(actual)
        workspaces.append({**row, 'root': str(root), 'qdrant': endpoint})
        identities.add(row['id'])
    return workspaces


def _env_value(root: Path, key: str) -> str | None:
    path = root / '.env'
    if not path.exists():
        return None
    with path.open('rb') as handle:
        raw = handle.read(CONFIG_BYTES + 1)
    if len(raw) > CONFIG_BYTES:
        raise WorkspaceError('workspace_environment_too_large')
    result = None
    for line in raw.decode('utf-8').splitlines():
        line = line.strip()
        if line.startswith('export '):
            line = line[7:].lstrip()
        name, separator, value = line.partition('=')
        if separator and name.strip() == key:
            value = value.strip()
            result = value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in '\"\'' else value
    return result


def worker_environment(root: Path, source=None) -> dict[str, str]:
    source = os.environ if source is None else source
    # No API credentials, Python import paths, active venv or parent model profile.
    allowed = {'PATH', 'HOME', 'USER', 'LOGNAME', 'LANG', 'TZ', 'SYSTEMROOT', 'WINDIR',
               'SSL_CERT_FILE', 'SSL_CERT_DIR', 'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE',
               'HF_HOME', 'HF_HUB_CACHE', 'HUGGINGFACE_HUB_CACHE', 'TRANSFORMERS_CACHE'}
    env = {key: value for key, value in source.items() if key in allowed or key.startswith('LC_')}
    profile = _env_value(root, 'SPECTRA_EMBEDDING_CONFIG')
    if profile:
        path = Path(profile).expanduser()
        env['SPECTRA_EMBEDDING_CONFIG'] = str(path if path.is_absolute() else root / path)
    for key in ('HF_HOME', 'HF_HUB_CACHE', 'HUGGINGFACE_HUB_CACHE', 'TRANSFORMERS_CACHE'):
        value = _env_value(root, key)
        if value:
            path = Path(value).expanduser()
            env[key] = str(path if path.is_absolute() else root / path)
    raw_reserve = source.get('SPECTRA_MIN_AVAILABLE_MEMORY_BYTES', str(MIN_MEMORY_BYTES))
    if not re.fullmatch(r'0|[1-9][0-9]*', raw_reserve):
        raise WorkspaceError('invalid_memory_reserve')
    env.update(SPECTRA_MIN_AVAILABLE_MEMORY_BYTES=str(max(MIN_MEMORY_BYTES, int(raw_reserve))),
               HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1',
               HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false',
               OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2',
               NUMEXPR_NUM_THREADS='2', PYTHONDONTWRITEBYTECODE='1')
    return env


def _memory_checker(root: Path, reserve: int):
    budget = _module(root / BOOTSTRAP / 'resource_budget.py', '_workspace_resource_budget')

    def check():
        try:
            budget.require_memory(0, minimum_available_bytes=reserve)
        except (ValueError, OSError):
            raise WorkspaceError('memory_reserve_unavailable') from None
    return check


def _hash_metadata(root: Path, path: Path) -> dict:
    try:
        path.resolve().relative_to(root)
        if path.is_symlink() or not path.is_file():
            raise WorkspaceError('metadata_path_refused')
        digest, length = hashlib.sha256(), 0
        with path.open('rb') as handle:
            while chunk := handle.read(65536):
                length += len(chunk)
                if length > METADATA_BYTES:
                    raise WorkspaceError('metadata_too_large')
                digest.update(chunk)
        return {'path': path.relative_to(root).as_posix(), 'sha256': digest.hexdigest(), 'bytes': length}
    except ValueError:
        raise WorkspaceError('metadata_path_refused') from None


def workspace_metadata(root: Path) -> dict:
    """Hash selected manifest files themselves, without opening their source files."""
    result = {'scope': {'state': 'unconfirmed', 'sha256': None},
              'manifests': [], 'coverage': 'unconfirmed', 'complete': True}
    path = root / 'logs/common/bootstrap/scope.json'
    if not path.exists():
        return result
    proof = {'sha256': None}
    try:
        proof = _hash_metadata(root, path)
        scope, raw = _read_json(path, METADATA_BYTES)
        if hashlib.sha256(raw).hexdigest() != proof['sha256']:
            raise WorkspaceError('scope_changed_during_read')
        if not isinstance(scope, dict):
            raise WorkspaceError('invalid_scope')
        if scope.get('build_mode') != 'bounded':
            if scope.get('build_mode', 'full') != 'full':
                raise WorkspaceError('invalid_scope')
            result['scope'] = {**proof, 'state': 'declared', 'build_mode': 'full'}
            return result
        import bounded_scope
        bounded_scope.validate_selection(scope)
        selection = {key: scope[key] for key in ('build_mode', 'wgs', 'namespace', 'requested', 'selection')}
        if 'meeting_filters' in scope:
            selection['meeting_filters'] = scope['meeting_filters']
        result['scope'] = {**proof, 'state': 'declared', 'selection': selection}
        locations = set()
        for wg in scope['wgs']:
            for kind in scope['selection']['data_kinds']:
                if kind == 'tdoc':
                    locations.add(bounded_scope.work_dir(root, scope, wg))
                else:
                    if kind in ('TS', 'TR') and not bounded_scope.selected_documents(scope, wg, kind):
                        continue
                    locations.add(bounded_scope.material_work_dir(root, scope, wg, kind))
        for directory in sorted(locations):
            for name in MANIFEST_NAMES:
                candidate = directory / name
                if candidate.exists():
                    result['manifests'].append({**_hash_metadata(root, candidate), 'state': 'declared'})
        # Counts and metadata hashes alone do not establish live collection coverage.
        return result
    except Exception:
        result['complete'] = False
        result['scope'] = {**proof, 'state': 'error', 'error': 'scope_metadata_unavailable'}
        return result


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise WorkspaceError('qdrant_redirect_refused')


def qdrant_json(endpoint: str, path: str, body=None, timeout: float = 30.0):
    """Only explicit Qdrant metadata GET and read-only points query/scroll POST."""
    if not re.fullmatch(r'/collections/[A-Za-z0-9_.-]+(?:/points/(?:query|scroll))?', path):
        raise WorkspaceError('qdrant_read_path_refused')
    if body is not None and not path.endswith(('/points/query', '/points/scroll')):
        raise WorkspaceError('qdrant_write_refused')
    request = urllib.request.Request(endpoint + path,
                                     data=None if body is None else json.dumps(body, allow_nan=False).encode(),
                                     headers={'Content-Type': 'application/json'},
                                     method='GET' if body is None else 'POST')
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(WORKER_BYTES + 1)
    except WorkspaceError:
        raise
    except Exception:
        raise WorkspaceError('qdrant_read_failed') from None
    if len(raw) > WORKER_BYTES:
        raise WorkspaceError('qdrant_response_too_large')
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        raise WorkspaceError('qdrant_invalid_response') from None


def _inventory_collection(endpoint: str, logical: str, actual: str, registry) -> dict:
    row = {'logical_collection': logical, 'actual_collection': actual, 'complete': True}
    try:
        row['encoder'] = {'state': 'declared', **asdict(registry.encoder_for(actual))}
    except Exception:
        row['encoder'] = {'state': 'unconfirmed', 'error': 'encoder_declaration_unavailable'}
        row['complete'] = False
    try:
        value = qdrant_json(endpoint, f'/collections/{actual}')['result']
        config = value['config']
        if not isinstance(config, dict) or type(value.get('points_count')) is not int:
            raise ValueError()
        row['qdrant'] = {'state': 'observed', 'points_count': value['points_count'],
                         'config': {key: config[key] for key in ('params', 'hnsw_config', 'optimizer_config',
                                    'wal_config', 'quantization_config', 'strict_mode_config') if key in config}}
    except Exception:
        row['qdrant'] = {'state': 'unconfirmed', 'error': 'qdrant_observation_failed'}
        row['complete'] = False
    row['coverage'] = 'unconfirmed'
    return row


def _prepared_python(root: Path, profile: str | None) -> tuple[Path, str]:
    profiles = _module(root / BOOTSTRAP / 'python_profiles.py', '_workspace_python_profiles')
    try:
        selected = profiles.select_profile(profile, bootstrap_directory=root / BOOTSTRAP, environ={})
        environment = root / BOOTSTRAP / ('.venv-cpu' if selected == 'cpu' else '.venv')
        profiles.check_environment_profile(selected, environment, require_venv=True)
        executable = environment / 'bin/python'
        if not executable.is_file():
            raise ValueError()
        return executable, selected
    except Exception:
        raise WorkspaceError('workspace_python_unavailable_choose_profile') from None


def resolve_workspace_assets(root: Path, logical: str, payload: dict) -> dict:
    """Use this tool's resolver for a selected root, including older workspaces."""
    own_root = next(parent for parent in Path(__file__).resolve().parents if (parent / '.git').exists())
    package = '_workspace_tool_common'
    if package not in sys.modules:
        directory = own_root / 'scripts/common/common'
        spec = importlib.util.spec_from_file_location(package, directory / '__init__.py',
                                                     submodule_search_locations=[str(directory)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[package] = module
        spec.loader.exec_module(module)
    resolver = _module(own_root / 'scripts/common/common/document_assets.py', package + '.document_assets')
    return resolver.resolve_document_assets(root, logical, payload)


def worker(request: dict, prepared: bool = False) -> dict:
    workspace, action = request['workspace'], request['action']
    root = Path(workspace['root'])
    sys.path[:0] = [str(root / 'scripts/common'), str(root / BOOTSTRAP), str(root / PIPELINE)]
    if action == 'search' and not prepared:
        executable, profile = _prepared_python(root, request.get('profile'))
        env = dict(os.environ)
        env['SPECTRA_INSTALL_PROFILE'] = profile
        os.execve(str(executable), [str(executable), '-I', '-B', str(Path(__file__).resolve()),
                                   '_worker', '--request', request['_request_path'], '--prepared'], env)
    check_memory = _memory_checker(root, int(os.environ['SPECTRA_MIN_AVAILABLE_MEMORY_BYTES']))
    check_memory()
    metadata = workspace_metadata(root)
    result = {'schema': SCHEMA, 'workspace_id': workspace['id'], 'action': action,
              'root': str(root), 'metadata': metadata, 'complete': metadata['complete']}
    if action == 'fetch':
        logical, actual = request['logical_collection'], request['actual_collection']
        fetch = _module(root / PIPELINE / 'board_fetch_chunks.py', '_workspace_fetch_chunks')
        fetch.QDRANT = workspace['qdrant']
        payloads = []

        def capture(path, body, timeout=30.0):
            expected = {'filter': {'must': [{'key': 'chunkId', 'match': {'value': request['chunk_id']}}]},
                        'limit': 1, 'with_payload': True}
            if path != f'/collections/{actual}/points/scroll' or body != expected:
                raise WorkspaceError('chunk_lookup_contract_mismatch')
            value = qdrant_json(workspace['qdrant'], path, body, timeout)
            points = value['result']['points']
            if points:
                payload = points[0]['payload']
                if not isinstance(payload, dict) or payload.get('chunkId') != request['chunk_id']:
                    raise WorkspaceError('chunk_identity_mismatch')
                payloads.append(payload)
            return value

        fetch.qpost = capture
        try:
            found = fetch.fetch_one(actual, request['chunk_id'])
        except WorkspaceError:
            raise
        except Exception:
            raise WorkspaceError('workspace_fetch_failed') from None
        if found is None or len(payloads) != 1:
            raise WorkspaceError('chunk_not_found')
        if not isinstance(found, dict):
            raise WorkspaceError('fetch_result_invalid')
        # The current pure formatter also supports roots predating its TR fix.
        formatter = _module(Path(__file__).with_name('board_fetch_chunks.py'), '_workspace_current_fetch')
        found = formatter.chunk_from_payload(actual, payloads[0])
        result.update(logical_collection=logical, actual_collection=actual, chunkId=request['chunk_id'])
        result['chunk'] = found
        if request.get('include_assets'):
            result['payload'] = payloads[0]
        return result
    try:
        from common import embedding_registry as registry
    except Exception:
        raise WorkspaceError('embedding_profile_invalid_or_unavailable') from None
    if action == 'inventory':
        result['collections'] = [_inventory_collection(workspace['qdrant'], logical, actual, registry)
                                 for logical, actual in workspace['collections'].items()]
        result['complete'] &= all(row['complete'] for row in result['collections'])
        return result
    if action != 'search':
        raise WorkspaceError('unsupported_worker_action')
    logical, actual = request['logical_collection'], request['actual_collection']
    if request.get('release') is not None and _kind(actual) is None:
        raise WorkspaceError('release_filter_unsupported')
    if not metadata['complete']:
        raise WorkspaceError('scope_metadata_unavailable')
    try:
        enc = registry.encoder_for(actual)
        if enc.provider != 'local':
            raise ValueError()
    except Exception:
        raise WorkspaceError('encoder_declaration_unavailable') from None
    probe = _module(root / PIPELINE / 'board_semantic_probe.py', '_workspace_semantic_probe')
    probe.QDRANT = workspace['qdrant']
    probe.qpost = lambda path, body, timeout=30.0: qdrant_json(probe.QDRANT, path, body, timeout)
    check_memory()
    try:
        rows = probe.run_probes([{'name': workspace['id'] + ':' + logical, 'collection': actual,
                                 'query': request['query'], 'top': request['top'],
                                 'spec_filter': request.get('spec'), 'release_filter': request.get('release')}])
        row = rows[0]
        hits = row['hits']
        if not isinstance(hits, list) or len(hits) > request['top']:
            raise ValueError()
        if any(not isinstance(hit, dict) or not isinstance(hit.get('chunkId'), str) or not hit['chunkId']
               for hit in hits):
            raise WorkspaceError('search_hit_identity_unavailable')
    except WorkspaceError:
        raise
    except Exception:
        raise WorkspaceError('workspace_search_failed') from None
    check_memory()
    result.update(logical_collection=logical, actual_collection=actual, encoder={'state': 'declared', **asdict(enc)},
                  release_policy=row.get('release_policy'), retrieval_policy=row.get('retrieval_policy'),
                  hits=[{**hit, 'workspace_id': workspace['id'], 'actual_collection': actual,
                         'scope_sha256': metadata['scope']['sha256']} for hit in hits])
    return result


def run_worker(request: dict, *, timeout: float, stdout_limit=WORKER_BYTES,
               stderr_limit=STDERR_BYTES) -> dict:
    root = Path(request['workspace']['root'])
    env = worker_environment(root)
    own_root = next(parent for parent in Path(__file__).resolve().parents if (parent / '.git').exists())
    check_memory = _memory_checker(own_root, int(env['SPECTRA_MIN_AVAILABLE_MEMORY_BYTES']))
    check_memory()
    with tempfile.TemporaryDirectory(prefix='spectra-workspace-') as temporary:
        packet = Path(temporary) / 'request.json'
        packet.write_text(json.dumps(request, allow_nan=False), encoding='utf-8')
        process = subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                                    '_worker', '--request', str(packet)], cwd=root, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=True)
        stdout, stderr_bytes = bytearray(), 0
        started = last_memory_check = time.monotonic()
        try:
            with selectors.DefaultSelector() as selector:
                for stream in (process.stdout, process.stderr):
                    os.set_blocking(stream.fileno(), False)
                    selector.register(stream, selectors.EVENT_READ)
                while selector.get_map():
                    now = time.monotonic()
                    if now - started > timeout:
                        raise WorkspaceError('worker_timeout')
                    if now - last_memory_check >= 1:
                        check_memory()
                        last_memory_check = now
                    for key, _ in selector.select(min(0.2, max(0, timeout - (now - started)))):
                        data = os.read(key.fileobj.fileno(), 65536)
                        if not data:
                            selector.unregister(key.fileobj)
                            continue
                        if key.fileobj is process.stdout:
                            if len(stdout) + len(data) > stdout_limit:
                                raise WorkspaceError('worker_stdout_too_large')
                            stdout.extend(data)
                        else:
                            stderr_bytes += len(data)
                            if stderr_bytes > stderr_limit:
                                raise WorkspaceError('worker_stderr_too_large')
            process.wait(timeout=max(0.01, timeout - (time.monotonic() - started)))
            # Pipes are fully drained before accepting even a successful exit.
            if process.returncode != 0:
                raise WorkspaceError('worker_failed')
            try:
                value = json.loads(stdout, object_pairs_hook=_object)
                if (not isinstance(value, dict) or value.get('schema') != SCHEMA
                        or value.get('workspace_id') != request['workspace']['id']
                        or value.get('action') != request['action'] or type(value.get('complete')) is not bool):
                    raise ValueError()
            except (ValueError, UnicodeError):
                raise WorkspaceError('worker_invalid_output') from None
            return value
        except subprocess.TimeoutExpired:
            raise WorkspaceError('worker_timeout') from None
        finally:
            # The leader may exit while descendants keep its pipes open.
            # Reap our whole session even when poll() already reports its exit.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if process.poll() is None:
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()


def execute(action: str, workspaces: list[dict], *, timeout: float = 300,
            profile=None, query=None, top=8, release=None, spec=None, collection=None, chunk_id=None,
            include_assets=False) -> dict:
    result = {'schema': SCHEMA, 'action': action, 'complete': True, 'workspaces': []}
    if action == 'search':
        result.update(query=query, ranking='within_collection', raw_scores_combined=False)
    accumulated_bytes = 0
    for workspace in workspaces:
        row = {'workspace_id': workspace['id'], 'root': workspace['root'], 'qdrant': workspace['qdrant'],
               'complete': True, 'collections': []}
        requests = ([{}] if action == 'inventory' else
                    [{'logical_collection': collection, 'actual_collection': workspace['collections'][collection]}]
                    if action == 'fetch' else
                    [{'logical_collection': logical, 'actual_collection': actual}
                     for logical, actual in workspace['collections'].items()])
        for target in requests:
            request = {'action': action, 'workspace': workspace, 'profile': profile,
                       'query': query, 'top': top, 'release': release, 'spec': spec,
                       'chunk_id': chunk_id, 'include_assets': include_assets, **target}
            try:
                if accumulated_bytes >= OUTPUT_BYTES - WORKER_BYTES:
                    raise WorkspaceError('output_budget_exhausted')
                observed = run_worker(request, timeout=timeout)
                accumulated_bytes += len(json.dumps(observed, ensure_ascii=False, allow_nan=False).encode())
                metadata = observed.pop('metadata', None)
                if 'metadata' in row and metadata is not None and metadata != row['metadata']:
                    raise WorkspaceError('workspace_metadata_changed_during_search')
                if metadata is not None:
                    row['metadata'] = metadata
                row['complete'] &= observed['complete']
                if 'error' in observed:
                    row['collections'].append({**target, 'complete': False, 'error': observed['error']})
                elif action == 'inventory':
                    row['collections'] = observed['collections']
                else:
                    if action == 'fetch' and include_assets:
                        payload = observed.pop('payload')
                        observed['document_assets'] = resolve_workspace_assets(
                            Path(workspace['root']), target['logical_collection'], payload)
                        observed['complete'] &= observed['document_assets']['state'] == 'resolved'
                        row['complete'] &= observed['complete']
                    row['collections'].append({key: value for key, value in observed.items()
                                               if key not in ('schema', 'action', 'workspace_id', 'root')})
            except Exception as exc:
                code = str(exc) if isinstance(exc, WorkspaceError) else 'workspace_operation_failed'
                row['collections'].append({**target, 'complete': False, 'error': code})
                row['complete'] = False
        result['complete'] &= row['complete']
        result['workspaces'].append(row)
    return result


def _emit(value: dict) -> bool:
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(raw) > OUTPUT_BYTES:
        raw = b'{"schema":1,"complete":false,"error":"output_too_large"}'
        complete = False
    else:
        complete = value.get('complete', False)
    sys.stdout.buffer.write(raw + b'\n')
    return complete


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('inventory', 'search', 'fetch'):
        command = commands.add_parser(action)
        command.add_argument('--config', type=Path, required=True)
        command.add_argument('--timeout', type=float, default=300, help='seconds per collection worker')
        command.add_argument('--profile', choices=('cpu', 'gpu'), help='choose a prepared root venv for search')
        if action == 'search':
            command.add_argument('--query', required=True)
            command.add_argument('--top', type=int, default=8)
            command.add_argument('--release', help='Rel-N; supported by TS/TR section collections')
            command.add_argument('--spec')
        if action == 'fetch':
            command.add_argument('--workspace', required=True, help='configured workspace id')
            command.add_argument('--collection', required=True, help='configured logical collection')
            command.add_argument('--chunk-id', required=True)
            command.add_argument('--assets', action='store_true', help='also resolve document-level local assets')
    internal = commands.add_parser('_worker', help=argparse.SUPPRESS)
    internal.add_argument('--request', type=Path, required=True)
    internal.add_argument('--prepared', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.action == '_worker':
            request, _ = _read_json(args.request)
            request['_request_path'] = str(args.request)
            with contextlib.redirect_stdout(sys.stderr):
                try:
                    value = worker(request, args.prepared)
                except Exception as exc:
                    code = str(exc) if isinstance(exc, WorkspaceError) else 'workspace_operation_failed'
                    value = {'schema': SCHEMA, 'action': request['action'],
                             'workspace_id': request['workspace']['id'], 'complete': False, 'error': code}
                    try:
                        value['metadata'] = workspace_metadata(Path(request['workspace']['root']))
                    except Exception:
                        pass
            # An operational failure remains JSON; the parent distinguishes empty success.
            _emit(value)
            return 0
        if not 0 < args.timeout <= 3600:
            raise WorkspaceError('invalid_worker_timeout')
        if args.action == 'search':
            if not args.query.strip() or len(args.query) > 4096 or not 1 <= args.top <= 100:
                raise WorkspaceError('invalid_search_request')
            if args.release is not None and not re.fullmatch(r'Rel-[1-9][0-9]*', args.release):
                raise WorkspaceError('invalid_release_filter')
            if args.spec is not None and not re.fullmatch(r'\d{2}\.\d{3}(?:-\d+)*', args.spec):
                raise WorkspaceError('invalid_spec_filter')
        workspaces = load_config(args.config)
        if args.action == 'fetch':
            workspaces = [row for row in workspaces if row['id'] == args.workspace]
            if len(workspaces) != 1 or args.collection not in workspaces[0]['collections']:
                raise WorkspaceError('workspace_collection_unavailable')
            if not args.chunk_id or len(args.chunk_id) > 512 or any(ord(char) < 32 for char in args.chunk_id):
                raise WorkspaceError('invalid_chunk_identity')
        value = execute(args.action, workspaces, timeout=args.timeout, profile=args.profile,
                        **({key: getattr(args, key) for key in ('query', 'top', 'release', 'spec')}
                           if args.action == 'search' else
                           {'collection': args.collection, 'chunk_id': args.chunk_id,
                            'include_assets': getattr(args, 'assets', False)}
                           if args.action == 'fetch' else {}))
        return 0 if _emit(value) else 1
    except Exception as exc:
        code = str(exc) if isinstance(exc, WorkspaceError) else 'workspace_operation_failed'
        _emit({'schema': SCHEMA, 'action': args.action, 'complete': False, 'error': code})
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
