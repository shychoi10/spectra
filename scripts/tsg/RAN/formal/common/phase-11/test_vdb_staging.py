#!/usr/bin/env python3
"""Reject incomplete TS/TR generations before publishing chunks or vectors."""
import ast
import argparse
import contextlib
from datetime import datetime, timezone
import io
import importlib.util
import gzip
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))


class VectorStaging(unittest.TestCase):
    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def test_all_wg_explicit_empty_ts_scope_returns_before_config_or_service_access(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for task in ('ts_kg', 'ts_vdb'):
                with self.subTest(wg=wg, task=task):
                    path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/tasks/{task}.py'
                    name = 'run_' + task
                    node = next(n for n in ast.parse(path.read_text()).body
                                if isinstance(n, ast.FunctionDef) and n.name == name)
                    ns = dict(Phase11Config=object, Phase11StateManager=object,
                              datetime=datetime, timezone=timezone)
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), ns)
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = ns[name](object(), object(), targets=[])
                    self.assertEqual(result['status'], 'NO_DATA')
                    self.assertEqual(result['processed_specs'], [])
                    self.assertEqual(result['failed_specs'], [])

    def test_all_wg_explicit_empty_tr_scope_returns_before_config_or_service_access(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for task in ('tr_kg', 'tr_vdb'):
                with self.subTest(wg=wg, task=task):
                    path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/tasks/{task}.py'
                    name = 'run_' + task
                    node = next(n for n in ast.parse(path.read_text()).body
                                if isinstance(n, ast.FunctionDef) and n.name == name)
                    ns = dict(Phase11Config=object, Phase11StateManager=object,
                              datetime=datetime, timezone=timezone)
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), ns)
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = ns[name](object(), object(), targets=[])
                    self.assertEqual(result['status'], 'NO_DATA')
                    self.assertEqual(result['processed_trs'], [])
                    self.assertEqual(result['failed_trs'], [])

    def test_release_jsonld_generation_publishes_one_set_and_restores_previous_files(self):
        from common import atomic_io
        names = ('sections.jsonld', 'ts_tables.jsonld', 'ts_figures.jsonld', 'spec_extensions.jsonld')
        for wg in ('RAN1', 'RAN2', 'RAN3'):
            path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-3/ts-parser/generate_ts_jsonld.py'
            node = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'main')
            for mode in ('normal', 'generation', 'publication'):
                with self.subTest(wg=wg, mode=mode), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    output = root / f'ontology/output/tsg/RAN/formal/instances/phase-3/{wg}/release-aware'
                    output.mkdir(parents=True)
                    previous = {name: ('old ' + name).encode() for name in names}
                    for name, value in previous.items():
                        (output / name).write_bytes(value)
                    def document(*args):
                        return {'@graph': [{'@id': 'synthetic'}]}
                    def figures(*args):
                        if mode == 'generation':
                            raise ValueError('synthetic generation error')
                        return document()
                    ns = dict(argparse=argparse, sys=sys, PROJECT_ROOT=root,
                              load_all_parsed=lambda _: [{'release': 'Rel-19'}],
                              build_referenced_by=lambda _: {}, build_contains=lambda *a: {},
                              generate_sections=document, generate_tables=document,
                              generate_figures=figures, generate_spec_extensions=document,
                              canonical_document=lambda data, **kw: data,
                              publish_json_set=atomic_io.publish_json_set)
                    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), 'exec'), ns)
                    real_replace = atomic_io.os.replace
                    def replace(source, destination):
                        if mode == 'publication' and Path(destination) == output / names[1] and Path(source).parent.name == 'new':
                            raise OSError('synthetic JSON-LD publication error')
                        return real_replace(source, destination)
                    with patch.object(sys, 'argv', ['synthetic', '--wg', wg]), \
                         patch.object(atomic_io.os, 'replace', side_effect=replace), \
                         contextlib.redirect_stdout(io.StringIO()):
                        if mode == 'normal':
                            ns['main']()
                        else:
                            with self.assertRaisesRegex((ValueError, OSError), 'synthetic'):
                                ns['main']()
                    self.assertEqual({p.name for p in output.iterdir()}, set(names))
                    if mode == 'normal':
                        self.assertTrue(all(json.loads((output / name).read_text()) == document() for name in names))
                    else:
                        self.assertEqual({name: (output / name).read_bytes() for name in names}, previous)

    def test_ran1_actual_tr_generation_lifecycle_and_retry(self):
        self.exercise_actual_generation('tr')

    def test_ran1_actual_ts_generation_lifecycle_and_retry(self):
        self.exercise_actual_generation('ts')

    def exercise_actual_generation(self, kind):
        base = ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-11'
        # Import the actual coordinator; parser/encoder/DB boundaries are replaced below.
        path = base / f'tasks/{kind}_vdb.py'
        spec = importlib.util.spec_from_file_location(f'_staging_actual_{kind}', path)
        task = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(task)
        state_spec = importlib.util.spec_from_file_location(f'_staging_actual_{kind}_state', base / 'core/state_ext.py')
        state_module = importlib.util.module_from_spec(state_spec)
        state_spec.loader.exec_module(state_module)
        number = '38.835' if kind == 'tr' else '38.211'
        owner_key = 'trNumber' if kind == 'tr' else 'specNumber'
        collection = f'synthetic_{kind}_sections'
        for mode in ('normal', 'empty', 'embedding', 'upsert', 'delete', 'encoder', 'interrupt', 'dryrun', 'prerequisite'):
            with self.subTest(kind=kind, mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                plan = root / 'ontology/config/ts_source_context_splits.json.gz'
                plan.parent.mkdir(parents=True)
                plan.write_bytes(gzip.compress(json.dumps({'records': []}).encode()))
                auxiliary = root / 'scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py'
                auxiliary.parent.mkdir(parents=True)
                auxiliary.write_text('# synthetic executable boundary')
                source = root / 'input'
                (source / number).mkdir(parents=True)
                output = root / f'parsed/{number}/chunks.json'
                output.parent.mkdir(parents=True)
                output.write_bytes(b'old chunks')
                state = state_module.Phase11StateManager(root / 'state.json')
                if mode != 'prerequisite':
                    getattr(state, f'complete_{kind}_task')(number, 1, {})
                    getattr(state, f'complete_{kind}')(number)
                active, events, store = [mode], [], {'old': 'legacy vector'}
                chunk = dict(text='Synthetic section', chunkId='chunk-1',
                             sectionNumber='1', sectionTitle='Scope', level=1, chunkIndex=1, totalChunks=1)
                chunk[owner_key] = number
                chunk['trSectionId' if kind == 'tr' else 'sectionId'] = number + '_1'
                def chunks(*args, **kwargs):
                    return ([] if active[0] == 'empty' else [chunk], {})
                parser = types.SimpleNamespace(load_tr_metadata=lambda: {number: {}},
                    discover_tr_files=lambda: {number: {'main': source / 'fixture.docx'}},
                    parse_tr_with_annexes=lambda *args: [], generate_chunks=chunks)
                parser.parse_ts_document = lambda *args: ([], {})
                parser.save_chunks = lambda data, stats, *args, **kwargs: output.write_text(json.dumps(data))
                def embed(texts):
                    events.append('embed')
                    if active[0] == 'interrupt':
                        raise KeyboardInterrupt()
                    return [] if active[0] == 'embedding' else [[1.0, 2.0] for _ in texts]
                def encoder(config):
                    if active[0] == 'encoder':
                        raise RuntimeError('fixture encoder')
                    return types.SimpleNamespace(embed_texts=embed)
                loader = types.SimpleNamespace(
                    Config=lambda **kwargs: types.SimpleNamespace(batch_size=1, embedding_model='synthetic', embedding_dim=2),
                    EmbeddingClient=encoder, generate_point_id=lambda chunk_id: chunk_id)
                def upsert(**kwargs):
                    events.append('upsert')
                    if active[0] == 'upsert':
                        raise RuntimeError('fixture upsert')
                    store.update({point.id: point.payload for point in kwargs['points']})
                def delete(**kwargs):
                    events.append('delete')
                    if active[0] == 'delete':
                        raise RuntimeError('fixture delete')
                    store.pop('old', None)
                def count(**kwargs):
                    boundary = kwargs['count_filter']
                    self.assertEqual(boundary.must[0].key, owner_key)
                    self.assertEqual(boundary.must[0].match.value, number)
                    self.assertEqual(boundary.must_not[0].key, 'releaseAware')
                    self.assertIs(boundary.must_not[0].match.value, True)
                    if active[0] != 'dryrun':
                        self.assertEqual(boundary.must_not[1].has_id, ['chunk-1'])
                    return types.SimpleNamespace(count=int('old' in store))
                client = types.SimpleNamespace(close=Mock(), upsert=upsert, delete=delete,
                    count=count,
                    get_collections=lambda: types.SimpleNamespace(collections=[types.SimpleNamespace(name=collection)]))
                config = types.SimpleNamespace(tr_docx_input_dir=source, parsed_dir=lambda kind: root / 'parsed',
                    ts_scope_specs=[number], wg_name='RAN1', qdrant_host='synthetic', qdrant_port=0,
                    neo4j_uri='bolt://synthetic:1', neo4j_user='synthetic', neo4j_password='synthetic', neo4j_database='neo4j')
                setattr(config, f'{kind}_collection', collection)
                runner = getattr(task, f'run_{kind}_vdb')
                with patch.object(task, 'PROJECT_ROOT', root), \
                     patch.object(task, '_import_phase9_parser' if kind == 'tr' else '_import_phase7_parser', return_value=parser), \
                     patch.object(task, '_import_phase7_qdrant', return_value=loader), \
                     patch('qdrant_client.QdrantClient', return_value=client), \
                     patch('subprocess.run', return_value=types.SimpleNamespace(returncode=0)), \
                     contextlib.ExitStack() as stack, \
                     contextlib.redirect_stdout(io.StringIO()):
                    if kind == 'ts':
                        stack.enter_context(patch.object(task, 'find_ts_docx_parts', return_value=('Rel-19', [source / 'fixture.docx'])))
                    if mode in ('encoder', 'interrupt'):
                        with self.assertRaises(RuntimeError if mode == 'encoder' else KeyboardInterrupt):
                            runner(config, state, [number])
                    else:
                        result = runner(config, state, [number], dry_run=mode == 'dryrun')
                        self.assertEqual(result['status'], 'FAILED' if mode in ('empty', 'embedding', 'upsert', 'delete') else 'SUCCESS')
                    client.close.assert_called_once()
                    if mode != 'normal':
                        self.assertFalse(getattr(state, f'is_{kind}_task_completed')(number, 2))
                        self.assertIn('old', store)
                    if mode in ('empty', 'encoder', 'dryrun', 'prerequisite'):
                        self.assertEqual(output.read_bytes(), b'old chunks')
                    if mode != 'prerequisite':
                        expected = 'completed' if mode in ('empty', 'encoder', 'dryrun') else 'in_progress'
                        self.assertEqual(getattr(state, f'get_{kind}_entry')(number)['status'], expected)
                    if mode in ('empty', 'embedding', 'encoder', 'interrupt', 'dryrun', 'prerequisite'):
                        self.assertNotIn('upsert', events)
                        self.assertNotIn('delete', events)
                    active[0] = 'normal'
                    if mode == 'prerequisite':
                        getattr(state, f'complete_{kind}_task')(number, 1, {})
                    for _ in range(2):
                        self.assertEqual(runner(config, state, [number])['status'], 'SUCCESS')
                        self.assertTrue(getattr(state, f'is_{kind}_task_completed')(number, 2))
                        self.assertEqual(list(store), ['chunk-1'])
                    self.assertEqual(client.close.call_count, 3)

    def test_all_wg_actual_tr_metadata_preflight_and_read_only_mode(self):
        """TR-2는 선택 메타데이터 누락 시 쓰기를 시작하지 않고 실패를 전달한다."""
        numbers = ('38.835', '38.836')
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            directory = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11'
            with patch.dict(sys.modules), patch.object(sys, 'path', [str(directory), *sys.path]):
                for name in tuple(sys.modules):
                    if name.split('.')[0] in {'core', 'tasks', 'validation', 'pipelines'}:
                        del sys.modules[name]
                task = importlib.import_module('tasks.tr_vdb')
                state_module = importlib.import_module('core.state_ext')
                pipeline = importlib.import_module('pipelines.tr_pipeline')
                tr_kg = importlib.import_module('tasks.tr_kg')
                for mode in ('normal', 'missing_all', 'missing_second', 'prerequisite',
                             'dryrun', 'dryrun_missing', 'state_failure'):
                    with self.subTest(wg=wg, mode=mode), tempfile.TemporaryDirectory() as temporary:
                        root = Path(temporary)
                        parsed = root / 'parsed'
                        source = root / 'input'
                        previous = {}
                        for number in numbers:
                            (source / number).mkdir(parents=True)
                            output = parsed / number / 'chunks.json'
                            output.parent.mkdir(parents=True)
                            previous[number] = ('previous ' + number).encode()
                            output.write_bytes(previous[number])
                        state = state_module.Phase11StateManager(root / 'state.json')
                        for number in numbers:
                            if mode != 'prerequisite':
                                state.complete_tr_task(number, 1, {})
                                state.complete_tr(number)
                        state_path = root / 'state.json'
                        previous_state = state_path.read_bytes() if state_path.exists() else None
                        metadata = {number: {} for number in numbers}
                        if mode in ('missing_all', 'dryrun_missing', 'prerequisite'):
                            metadata = {}
                        elif mode == 'missing_second':
                            metadata.pop(numbers[1])
                        def generate(sections, number, *args, **kwargs):
                            return [dict(text='Synthetic TR body', chunkId=number + '-1-001',
                                trNumber=number, trSectionId=number + '-1', sectionNumber='1',
                                sectionTitle='Scope', level=1, chunkIndex=1, totalChunks=1,
                                release='', status='')], {}
                        parse = Mock(side_effect=lambda *args: ([], {}) if wg == 'RAN5' else [])
                        generate_chunks = Mock(side_effect=generate)
                        parser = types.SimpleNamespace(
                            load_tr_metadata=Mock(return_value=metadata),
                            load_tr_meta_from_neo4j=Mock(return_value=metadata),
                            discover_tr_files=Mock(return_value={number: {'main': source / number / 'body.docx'}
                                                                for number in numbers}),
                            parse_tr_with_annexes=parse, parse_tr_for_vectordb=parse,
                            generate_chunks=generate_chunks)
                        encoded = Mock(side_effect=lambda texts: [[1.0, 0.0] for _ in texts])
                        encoder = Mock(return_value=types.SimpleNamespace(embed_texts=encoded))
                        loader = types.SimpleNamespace(
                            Config=lambda **kwargs: types.SimpleNamespace(
                                batch_size=1, embedding_model='synthetic', embedding_dim=2),
                            EmbeddingClient=encoder,
                            generate_point_id=lambda value: hashlib.md5(value.encode()).hexdigest())
                        store = {'old-' + number: {'trNumber': number} for number in numbers}
                        def upsert(**kwargs):
                            store.update({point.id: point.payload for point in kwargs['points']})
                        def delete(**kwargs):
                            number = kwargs['points_selector'].filter.must[0].match.value
                            store.pop('old-' + number, None)
                        client = types.SimpleNamespace(close=Mock(), upsert=Mock(side_effect=upsert),
                            delete=Mock(side_effect=delete), create_collection=Mock(),
                            count=Mock(return_value=types.SimpleNamespace(count=1)),
                            get_collections=Mock(return_value=types.SimpleNamespace(
                                collections=[types.SimpleNamespace(name='synthetic_tr_sections')])))
                        config = types.SimpleNamespace(wg_name=wg, tr_docx_input_dir=source,
                            parsed_dir=lambda kind: parsed, tr_collection='synthetic_tr_sections',
                            qdrant_host='synthetic', qdrant_port=0)
                        original_writer = task.write_json_atomic
                        with patch.object(task, '_import_phase9_parser', return_value=parser), \
                             patch.object(task, '_import_phase7_qdrant', return_value=loader), \
                             patch.object(tr_kg, 'find_tr_docx', side_effect=lambda config, number: source / number / 'body.docx'), \
                             patch.object(task, 'write_json_atomic', wraps=original_writer) as write, \
                             patch('qdrant_client.QdrantClient', return_value=client) as connect, \
                             contextlib.ExitStack() as stack, contextlib.redirect_stdout(io.StringIO()):
                            if mode == 'state_failure':
                                stack.enter_context(patch.object(state, 'is_tr_task_completed',
                                    side_effect=RuntimeError('synthetic state read failure')))
                                with self.assertRaisesRegex(RuntimeError, 'synthetic state read failure'):
                                    task.run_tr_vdb(config, state, list(numbers))
                                result = None
                            else:
                                result = task.run_tr_vdb(config, state, list(numbers),
                                                         dry_run=mode.startswith('dryrun'))
                        if mode == 'normal':
                            self.assertEqual(result['status'], 'SUCCESS')
                            self.assertEqual(result['processed_trs'], list(numbers))
                            self.assertEqual(parse.call_count, 2)
                            self.assertEqual(generate_chunks.call_count, 2)
                            self.assertEqual(write.call_count, 2)
                            self.assertEqual(client.upsert.call_count, 2)
                            self.assertEqual(client.delete.call_count, 2)
                            self.assertTrue(all(state.is_tr_task_completed(number, 2) for number in numbers))
                            self.assertTrue(all(not key.startswith('old-') for key in store))
                            for call in generate_chunks.call_args_list:
                                if wg == 'RAN5':
                                    self.assertEqual(call.args[2], {})
                                else:
                                    self.assertEqual(call.kwargs, {'release': '', 'status': ''})
                            client.close.assert_called_once()
                            continue
                        parse.assert_not_called()
                        generate_chunks.assert_not_called()
                        write.assert_not_called()
                        encoded.assert_not_called()
                        client.upsert.assert_not_called()
                        client.delete.assert_not_called()
                        client.create_collection.assert_not_called()
                        self.assertEqual(store, {'old-' + number: {'trNumber': number} for number in numbers})
                        self.assertEqual({number: (parsed / number / 'chunks.json').read_bytes() for number in numbers}, previous)
                        self.assertEqual(state_path.read_bytes() if state_path.exists() else None, previous_state)
                        self.assertTrue(all(not state.is_tr_task_completed(number, 2) for number in numbers))
                        if mode.startswith('missing'):
                            self.assertEqual(result['status'], 'FAILED')
                            expected = list(numbers) if mode == 'missing_all' else [numbers[1]]
                            self.assertEqual(result['failed_trs'], expected)
                            self.assertEqual(result['processed_trs'], [])
                            self.assertIn('메타데이터', result['reason'])
                            connect.assert_not_called()
                            encoder.assert_not_called()
                            # 실제 단독 TR-2 파이프라인의 실패 상태 기록도 확인한다.
                            pipeline._record_unfinished(state.fail_tr_task, 2, result,
                                                        done=pipeline._done_tr2(result))
                            self.assertTrue(all(state.get_tr_entry(number)['status'] == 'failed' for number in expected))
                        elif mode == 'state_failure':
                            connect.assert_not_called()
                            encoder.assert_not_called()
                        else:
                            self.assertEqual(result['status'], 'SUCCESS')
                            client.close.assert_called_once()
                            if mode.startswith('dryrun'):
                                encoder.assert_not_called()
                                self.assertEqual(client.count.call_count, 2)
                            else:
                                self.assertEqual(result['skipped_trs'], list(numbers))

    def test_all_wg_reviewed_ts_chunks_match_saved_embedded_and_upserted(self):
        from common.atomic_io import write_json_atomic
        from ts_source_context_split import sha
        def child(text):
            return dict(text=text, textSHA256=sha(text), coreText=text, tokens=len(text),
                        corePlainSHA256=sha(text), sourceRows=[], sourceIntervals=[], context=[])
        for wg in range(1, 6):
            base = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}'
            task_path = base / 'phase-11/tasks/ts_vdb.py'
            runner_node = next(n for n in ast.parse(task_path.read_text()).body
                               if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_vdb')
            save_path = base / 'phase-7/ts-parser/01_parse_ts_sections.py'
            save_node = next(n for n in ast.parse(save_path.read_text()).body
                             if isinstance(n, ast.FunctionDef) and n.name == 'save_chunks')
            for mode in ('split', 'empty_plan', 'fence', 'save_failure', 'auxiliary_failure'):
                with self.subTest(wg=wg, mode=mode), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    output = root / 'parsed/38.001/chunks.json'
                    output.parent.mkdir(parents=True)
                    output.write_bytes(b'previous complete chunks')
                    edition = [f'RAN{wg}', '38.001', 'Rel-19']
                    parent = dict(chunkId='38.001-1-001', sectionId='38.001-1',
                        specNumber='38.001', sectionNumber='1', sectionTitle='Synthetic',
                        level=1, parentSectionId='', chunkIndex=1, totalChunks=1,
                        text='alpha beta', tokenCount=10, chunkType='synthetic',
                        isAnnex=False, hasTables=False, hasFigures=False)
                    record = dict(edition=edition, sourceFences={} if mode != 'fence' else {'missing.docx': 'missing'},
                        producerChunkId=parent['chunkId'],
                        groups=[dict(children=[child('alpha '), child('beta')], sourceBindings=[])])
                    plan = root / 'ontology/config/ts_source_context_splits.json.gz'
                    plan.parent.mkdir(parents=True)
                    plan.write_bytes(gzip.compress(json.dumps({'records': [] if mode == 'empty_plan' else [record]}).encode()))
                    if mode not in ('fence', 'save_failure'):
                        aux = root / 'scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py'
                        aux.parent.mkdir(parents=True)
                        aux.write_text('# synthetic executable boundary')
                    saved_namespace = dict(Path=Path, datetime=datetime, PROJECT_ROOT=root,
                        OUTPUT_DIR=root / 'parsed', write_json_atomic=write_json_atomic)
                    exec(compile(ast.Module(body=[save_node], type_ignores=[]), str(save_path), 'exec'), saved_namespace)
                    generated = Mock(return_value=([parent], {}))
                    parser = types.SimpleNamespace(parse_ts_document=lambda *a: ([], {}),
                        generate_chunks=generated, save_chunks=saved_namespace['save_chunks'])
                    encoded, upserted = [], []
                    def embed(texts):
                        encoded.extend(texts)
                        return [[1.0, 0.0] for text in texts]
                    client = types.SimpleNamespace(close=Mock(), upsert=lambda **kw: upserted.extend(kw['points']),
                        get_collections=lambda: types.SimpleNamespace(collections=[types.SimpleNamespace(name='synthetic_ts_sections')]))
                    loader = types.SimpleNamespace(Config=lambda **kw: types.SimpleNamespace(
                        batch_size=2, embedding_model='synthetic', embedding_dim=2),
                        EmbeddingClient=lambda cfg: types.SimpleNamespace(embed_texts=embed),
                        generate_point_id=lambda cid: hashlib.md5(cid.encode()).hexdigest())
                    namespace = dict(Phase11Config=object, Phase11StateManager=object,
                        datetime=datetime, timezone=timezone, Path=Path, PROJECT_ROOT=root,
                        sys=sys, QDRANT_TIMEOUT=120, _import_phase7_parser=lambda cfg: parser,
                        _import_phase7_qdrant=lambda cfg: loader,
                        find_ts_docx_parts=lambda *a: ('Rel-19', []),
                        _capture_enrichment=lambda *a: {}, _capture_class_types=lambda *a: {},
                        delete_ts_from_vdb=lambda *a, **kw: 0,
                        _with_retry=lambda fn, *a, **kw: fn(*a, **kw))
                    exec(compile(ast.Module(body=[runner_node], type_ignores=[]), str(task_path), 'exec'), namespace)
                    config = types.SimpleNamespace(wg_name=f'RAN{wg}', ts_scope_specs=['38.001'],
                        qdrant_host='synthetic', qdrant_port=0, ts_collection='synthetic_ts_sections',
                        neo4j_uri='bolt://synthetic:1', neo4j_user='synthetic', neo4j_password='synthetic', neo4j_database='neo4j')
                    state = types.SimpleNamespace(is_ts_task_completed=lambda *a: True,
                                                  complete_ts_task=Mock(), reopen_ts=Mock())
                    with patch('qdrant_client.QdrantClient', return_value=client), \
                         patch('subprocess.run', return_value=types.SimpleNamespace(returncode=1 if mode == 'auxiliary_failure' else 0)) as auxiliary, \
                         contextlib.ExitStack() as stack, contextlib.redirect_stdout(io.StringIO()), \
                         contextlib.redirect_stderr(io.StringIO()):
                        if mode == 'save_failure':
                            stack.enter_context(patch('common.atomic_io.os.replace', side_effect=OSError('synthetic disk failure')))
                        result = namespace['run_ts_vdb'](config, state, ['38.001'])
                    client.close.assert_called_once()
                    if mode in ('fence', 'save_failure'):
                        self.assertEqual(result['status'], 'FAILED')
                        self.assertEqual(output.read_bytes(), b'previous complete chunks')
                        self.assertEqual(encoded, [])
                        self.assertEqual(upserted, [])
                        state.complete_ts_task.assert_not_called()
                        self.assertEqual(list(output.parent.iterdir()), [output])
                        continue
                    self.assertEqual(result['status'], 'PARTIAL' if mode == 'auxiliary_failure' else 'SUCCESS')
                    if mode == 'auxiliary_failure':
                        state.complete_ts_task.assert_not_called()
                        command = auxiliary.call_args.args[0]
                        self.assertEqual(command[-2:], ['--spec', '38.001'])
                    self.assertEqual(auxiliary.call_args.kwargs['env']['QDRANT_URL'], 'http://synthetic:0')
                    self.assertEqual(auxiliary.call_args.kwargs['env']['NEO4J_URI'], 'bolt://synthetic:1')
                    rows = json.loads(output.read_text())['chunks']
                    self.assertEqual(len(rows), 1 if mode == 'empty_plan' else 2)
                    self.assertEqual(encoded, [c['text'] for c in rows])
                    self.assertEqual([p.payload['chunkId'] for p in upserted], [c['chunkId'] for c in rows])
                    self.assertEqual([p.id for p in upserted], [loader.generate_point_id(c['chunkId']) for c in rows])
                    for chunk, point in zip(rows, upserted):
                        self.assertEqual(point.payload.get('sourceContext'), chunk.get('sourceContext'))
                        self.assertEqual(point.payload['chunkType'], chunk['chunkType'])
                        self.assertEqual(point.payload['totalChunks'], len(rows))
                    self.assertIn('source_context', generated.call_args.kwargs)

    def test_all_wg_ts_dry_run_only_counts_and_preserves_release_filter(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                path = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_vdb.py'
                node = next(n for n in ast.parse(path.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'delete_ts_from_vdb')
                namespace = {}
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), namespace)
                client = types.SimpleNamespace(count=Mock(return_value=types.SimpleNamespace(count=7)), delete=Mock())
                config = types.SimpleNamespace(ts_collection='synthetic_ts_sections')
                self.assertEqual(namespace['delete_ts_from_vdb'](client, config, '38.001', dry_run=True), 7)
                client.delete.assert_not_called()
                boundary = client.count.call_args.kwargs['count_filter']
                self.assertEqual(boundary.must[0].match.value, '38.001')
                self.assertEqual(boundary.must_not[0].key, 'releaseAware')
                self.assertIs(boundary.must_not[0].match.value, True)

    def test_ran1_explicit_empty_tr_scope_never_imports_parser_or_encoder(self):
        for kind in ('ts', 'tr'):
            with self.subTest(kind=kind):
                path = ROOT / f'scripts/tsg/RAN/formal/RAN1/phase-11/tasks/{kind}_vdb.py'
                spec = importlib.util.spec_from_file_location(f'_staging_empty_{kind}', path)
                task = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(task)
                with patch.object(task, '_import_phase9_parser' if kind == 'tr' else '_import_phase7_parser', side_effect=AssertionError('parser denied')), \
                     patch.object(task, '_import_phase7_qdrant', side_effect=AssertionError('encoder denied')), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(getattr(task, f'run_{kind}_vdb')(object(), object(), [])['status'], 'NO_DATA')

    def test_empty_replacement_preserves_prior_chunk_file(self):
        for wg in range(1, 6):
            path = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/tr_vdb.py'
            node = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'run_tr_vdb')
            good = {'text': 'Synthetic section', 'chunkId': 'section-1', 'trNumber': '38.835'}
            for chunks in ([], [{'text': ''}], [dict(good, text='  ')],
                           [good, dict(good, chunkId='section-2', text='')],
                           [good, dict(good)], [dict(good, trNumber='other')],
                           [dict(good, chunkId='')]):
                with self.subTest(wg=wg, chunks=chunks), tempfile.TemporaryDirectory() as temp:
                    parsed = Path(temp)
                    output = parsed / '38.835/chunks.json'
                    output.parent.mkdir()
                    output.write_bytes(b'prior local chunks')
                    writes = []
                    def write_json(path, data):
                        writes.append(path)
                        path.write_text(json.dumps(data))
                    client = types.SimpleNamespace(close=Mock(), get_collections=lambda: types.SimpleNamespace(
                        collections=[types.SimpleNamespace(name='synthetic_tr_sections')]))
                    qdrant = types.ModuleType('qdrant_client')
                    qdrant.QdrantClient = lambda **kwargs: client
                    generate = Mock(return_value=(chunks, {}))
                    parser = types.SimpleNamespace(load_tr_metadata=lambda: {'38.835': {}},
                        load_tr_meta_from_neo4j=lambda: {'38.835': {}},
                        parse_tr_for_vectordb=lambda *a: ([], {}) if wg == 5 else [],
                        parse_tr_with_annexes=lambda *a: [], generate_chunks=generate)
                    task = types.ModuleType('tasks.tr_kg')
                    task.find_tr_docx = lambda *a: parsed/'synthetic.docx'
                    env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                        timezone=timezone, QDRANT_TIMEOUT=120,
                        _import_phase9_parser=lambda *a: parser,
                        _import_phase7_qdrant=lambda *a: types.SimpleNamespace(
                            Config=lambda **k: object(), EmbeddingClient=lambda *a: object(),
                            generate_point_id=lambda chunk_id: chunk_id),
                        _discover_tr_files=lambda *a: {'38.835': {'main': parsed/'synthetic.docx'}},
                        write_json_atomic=write_json)
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
                    config = types.SimpleNamespace(tr_docx_input_dir=parsed, parsed_dir=lambda kind: parsed,
                        qdrant_host='synthetic', qdrant_port=0, tr_collection='synthetic_tr_sections')
                    state = types.SimpleNamespace(is_tr_task_completed=lambda *a: True)
                    with patch.dict(sys.modules, {'qdrant_client': qdrant, 'tasks.tr_kg': task}), contextlib.redirect_stdout(io.StringIO()):
                        result = env['run_tr_vdb'](config, state, ['38.835'])
                    generate.assert_called_once()
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertEqual(writes, [])
                    self.assertEqual(output.read_bytes(), b'prior local chunks')
                    client.close.assert_called_once()

    def test_ts_invalid_generation_never_saves_chunks_or_marks_complete(self):
        for wg in range(1, 6):
            path = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_vdb.py'
            node = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'run_ts_vdb')
            good = {'text': 'Synthetic section', 'chunkId': 'section-1', 'specNumber': '38.001'}
            for chunks in ([], [dict(good, text='  ')],
                           [good, dict(good, chunkId='section-2', text='')],
                           [good, dict(good)], [dict(good, specNumber='other')]):
                with self.subTest(wg=wg, chunks=chunks):
                    save, complete, closed = Mock(), Mock(), Mock()
                    client = types.SimpleNamespace(close=closed, get_collections=lambda: types.SimpleNamespace(
                        collections=[types.SimpleNamespace(name='synthetic_ts_sections')]))
                    qdrant = types.ModuleType('qdrant_client')
                    qdrant.QdrantClient = lambda **kwargs: client
                    parser = types.SimpleNamespace(parse_ts_document=lambda *a: ([], {}),
                        generate_chunks=lambda *a, **kw: (chunks, {}), save_chunks=save)
                    env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                        timezone=timezone, QDRANT_TIMEOUT=120, PROJECT_ROOT=Path('synthetic'),
                        _import_phase7_parser=lambda *a: parser,
                        _import_phase7_qdrant=lambda *a: types.SimpleNamespace(
                            Config=lambda **k: object(), EmbeddingClient=lambda *a: object(),
                            generate_point_id=lambda chunk_id: chunk_id),
                        find_ts_docx_parts=lambda *a: ('Rel-19', [Path('synthetic.docx')]),
                        _capture_enrichment=lambda *a: {}, _capture_class_types=lambda *a: {})
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
                    config = types.SimpleNamespace(ts_scope_specs=['38.001'], wg_name=f'RAN{wg}', qdrant_host='synthetic',
                        qdrant_port=0, ts_collection='synthetic_ts_sections')
                    state = types.SimpleNamespace(is_ts_task_completed=lambda *a: True,
                        complete_ts_task=complete)
                    with patch.dict(sys.modules, {'qdrant_client': qdrant}), \
                         patch('ts_source_context_publication.producer_source_context', return_value=None), \
                         patch('ts_source_context_publication.qualify_producer_chunks', side_effect=lambda rows, *a: rows), \
                         contextlib.redirect_stdout(io.StringIO()):
                        result = env['run_ts_vdb'](config, state, ['38.001'])
                    self.assertEqual(result['status'], 'FAILED')
                    save.assert_not_called()
                    complete.assert_not_called()
                    closed.assert_called_once()

    def test_encoder_initialization_failure_closes_all_clients(self):
        for wg in range(1, 6):
            for kind in ('ts', 'tr'):
                path = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/{kind}_vdb.py'
                node = next(n for n in ast.parse(path.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == f'run_{kind}_vdb')
                with self.subTest(wg=wg, kind=kind):
                    client = types.SimpleNamespace(close=Mock())
                    qdrant = types.ModuleType('qdrant_client')
                    qdrant.QdrantClient = lambda **kwargs: client
                    parser = types.SimpleNamespace(load_tr_metadata=lambda: {'38.001': {}},
                                                   load_tr_meta_from_neo4j=lambda: {'38.001': {}})
                    env = dict(Phase11Config=object, Phase11StateManager=object, datetime=datetime,
                        timezone=timezone, QDRANT_TIMEOUT=120,
                        _import_phase7_parser=lambda *a: parser, _import_phase9_parser=lambda *a: parser,
                        _import_phase7_qdrant=lambda *a: types.SimpleNamespace(Config=lambda **k: object(),
                            EmbeddingClient=Mock(side_effect=RuntimeError('synthetic encoder failure'))),
                        _discover_tr_files=lambda *a: {})
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
                    config = types.SimpleNamespace(qdrant_host='synthetic', qdrant_port=0,
                        ts_collection='synthetic_ts_sections', tr_collection='synthetic_tr_sections',
                        parsed_dir=lambda *a: Path('synthetic'), ts_scope_specs=['38.001'])
                    with patch.dict(sys.modules, {'qdrant_client': qdrant}), contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(RuntimeError, 'synthetic encoder failure'):
                            env[f'run_{kind}_vdb'](config, types.SimpleNamespace(
                                is_tr_task_completed=lambda *a: True), ['38.001'])
                    client.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
