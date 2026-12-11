"""Offline checks for false-success boundaries in the validation commands."""
import ast
import json
from pathlib import Path
import tempfile
import unittest
import argparse
import contextlib
import io
import importlib.util
from datetime import datetime
from collections import defaultdict
import os
import sys
import time
import types
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[5] / 'common'))
from common.atomic_io import write_json_atomic


def extract(filename, names, *, directory=HERE):
    path = directory / filename
    tree = ast.parse(path.read_text())
    nodes = [node for node in tree.body if getattr(node, 'name', '') in names]
    env = dict(Path=Path, json=json, Config=object, SearchClient=object)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
    return env


class ValidationBoundaries(unittest.TestCase):
    def test_kg_command_uses_selected_wg_instance_and_collection(self):
        env = extract('03_validate_kg_consistency.py', {'main'})
        driver = Mock(side_effect=RuntimeError('synthetic stop before I/O'))
        axis = types.SimpleNamespace(WG_REGISTRY={'RAN1': {}, 'RAN5': {}},
            qdrant_collection=Mock(return_value='ran5_tdoc_chunks'),
            bolt_uri=Mock(return_value='bolt://synthetic:7691'))
        env.update(argparse=argparse, DEFAULT_WG='RAN1', WG_TDOC_PREFIX={'RAN1': 'R1-', 'RAN5': 'R5-'},
                   axis=axis, os=os, time=time, get_tdoc_prefix=lambda wg: 'R5-',
                   GraphDatabase=types.SimpleNamespace(driver=driver), NEO4J_AUTH=('synthetic', 'synthetic'))
        with patch.object(sys, 'argv', ['validate', '--wg', 'RAN5']), \
                patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(env['main'](), 1)
        axis.bolt_uri.assert_called_once_with('RAN5')
        axis.qdrant_collection.assert_called_once_with('RAN5', 'tdoc_chunks')
        self.assertEqual(driver.call_args.args[0], 'bolt://synthetic:7691')
        self.assertEqual(env['COLLECTION_NAME'], 'ran5_tdoc_chunks')

    def test_expected_empty_search_requires_empty_results(self):
        evaluate = extract('04_validate_search.py', {'evaluate_result'})['evaluate_result']
        cq = {'expected_tdocs': [], 'expect_empty': True}
        self.assertEqual(evaluate(cq, [])['status'], 'PASS')
        self.assertEqual(evaluate(cq, [
            dict(tdocNumber='R1-999999', score=.5)])['status'], 'FAIL')

    def test_unmarked_empty_labels_remain_unverified(self):
        evaluate = extract('04_validate_search.py', {'evaluate_result'})['evaluate_result']
        for hits in ([], [dict(tdocNumber='R1-999999', score=.5)]):
            with self.subTest(hits=hits):
                result = evaluate({'expected_tdocs': []}, hits)
                self.assertEqual(result['status'], 'UNVERIFIED_LABELS')
                self.assertIsNone(result['recall_at_k'])
                self.assertTrue(result['label_review_required'])

    def test_search_cli_defaults_collection_to_selected_wg(self):
        env = extract('04_validate_search.py', {'main'})
        env.update(argparse=argparse, sys=sys, DEFAULT_WG='RAN1', PROJECT_ROOT=Path('/synthetic'),
                   Config=lambda **kwargs: types.SimpleNamespace(**kwargs))
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for collection in (None, 'custom_tdocs'):
                with self.subTest(wg=wg, collection=collection):
                    run = Mock(return_value={'summary': {'fail': 0}})
                    env['run_validation'] = run
                    argv = ['validate', '--wg', wg]
                    if collection:
                        argv.extend(['--collection', collection])
                    with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
                        env['main']()
                    config = run.call_args.args[0]
                    self.assertEqual(config.collection_name, collection or f'{wg.lower()}_tdoc_chunks')
                    self.assertIn(wg, config.cq_dataset_path.parts)
                    self.assertIn(wg, config.output_path.parts)

    def search_environment(self, root, *, search_error=None, close_error=None, wg='RAN1'):
        directory = HERE.parents[2] / wg / 'phase-6/validation'
        env = extract('04_validate_search.py', {
            'run_validation', '_run_with_client', 'evaluate_result', 'main'}, directory=directory)
        atomic_path = HERE.parents[5] / 'common/common/atomic_io.py'
        spec = importlib.util.spec_from_file_location('validation_atomic_io', atomic_path)
        atomic = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(atomic)
        client = Mock()
        client.search.return_value = []
        client.search.side_effect = search_error
        client.close.side_effect = close_error
        config = types.SimpleNamespace(cq_dataset_path=root / 'seed.json',
            output_path=root / 'nested/report.json', qdrant_host='synthetic',
            qdrant_port=1, collection_name='synthetic')
        question = dict(id='edge', category='edge', question='synthetic',
                        search_query='synthetic', expected_tdocs=[], expect_empty=True)
        env.update(datetime=datetime, sys=sys, write_json_atomic=atomic.write_json_atomic,
                   load_cq_dataset=lambda _: ({}, [question]), SearchClient=lambda _: client)
        return env, config, client, atomic

    def test_search_report_success_error_and_recovery_close_client(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for error, status in ((None, 'PASS'), (RuntimeError('query failed'), 'ERROR'), (None, 'PASS')):
                with self.subTest(status=status, error=error):
                    env, config, client, _ = self.search_environment(root, search_error=error)
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = env['run_validation'](config)
                    self.assertEqual(result['results'][0]['status'], status)
                    self.assertEqual(json.loads(config.output_path.read_text()), result)
                    client.close.assert_called_once_with()

    def test_search_report_atomic_failure_and_interrupt_preserve_previous(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for error in (OSError('replace failed'), KeyboardInterrupt()):
                    with self.subTest(error=type(error).__name__):
                        env, config, client, atomic = self.search_environment(root, wg=wg)
                        config.output_path.parent.mkdir(parents=True, exist_ok=True)
                        config.output_path.write_bytes(b'previous report')
                        with patch.object(atomic.os, 'replace', side_effect=error), \
                                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(type(error)):
                            env['run_validation'](config)
                        self.assertEqual(config.output_path.read_bytes(), b'previous report')
                        self.assertEqual(list(config.output_path.parent.iterdir()), [config.output_path])
                        if wg == 'RAN1':
                            client.close.assert_called_once_with()
                        elif wg in ('RAN4', 'RAN5'):
                            client.qdrant.close.assert_called_once_with()
                env, config, client, _ = self.search_environment(root, wg=wg)
                with contextlib.redirect_stdout(io.StringIO()):
                    result = env['run_validation'](config)
                if wg == 'RAN2':
                    # RAN2는 정답 TDoc이 비어 있으면 기존 정책에 따라 라벨 검토를 요구한다.
                    self.assertEqual(result['summary']['pass'], 0)
                    self.assertEqual(result['summary']['unverified_labels'], 1)
                    self.assertEqual(result['results'][0]['status'], 'UNVERIFIED_LABELS')
                else:
                    self.assertEqual(result['summary']['pass'], 1)
                    self.assertEqual(result['results'][0]['status'], 'PASS')
                self.assertEqual(json.loads(config.output_path.read_text()), result)
                if wg == 'RAN1':
                    client.close.assert_called_once_with()
                elif wg in ('RAN4', 'RAN5'):
                    client.qdrant.close.assert_called_once_with()

    def test_search_interrupt_keeps_original_when_close_also_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            env, config, client, _ = self.search_environment(Path(temp),
                search_error=KeyboardInterrupt(), close_error=RuntimeError('close failed'))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
                env['run_validation'](config)
            self.assertFalse(config.output_path.exists())
            client.close.assert_called_once_with()

    def test_search_initialization_and_close_failures_surface(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            env, config, client, _ = self.search_environment(root, close_error=RuntimeError('close failed'))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'close failed'):
                env['run_validation'](config)
            self.assertEqual(json.loads(config.output_path.read_text())['summary']['pass'], 1)
            client.close.assert_called_once_with()
            previous = config.output_path.read_bytes()
            env['SearchClient'] = Mock(side_effect=RuntimeError('initialization failed'))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(env['run_validation'](config))
            self.assertEqual(config.output_path.read_bytes(), previous)

    def test_search_cli_failure_and_empty_input_keep_prior_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            env, config, client, _ = self.search_environment(root)
            env.update(argparse=argparse, DEFAULT_WG='RAN1', PROJECT_ROOT=root,
                       Config=lambda **_: config)
            config.output_path.parent.mkdir(parents=True)
            config.output_path.write_bytes(b'previous report')
            for result, code in ((None, 1), ({'summary': {'fail': 1}}, 1),
                    ({'summary': {'fail': 0, 'unverified_labels': 1}}, 1),
                    (RuntimeError('write failed'), 1), ({'summary': {'fail': 0}}, 0)):
                with self.subTest(result=result):
                    original = env['run_validation']
                    env['run_validation'] = Mock(side_effect=result) if isinstance(result, Exception) else Mock(return_value=result)
                    try:
                        with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                            if code:
                                with self.assertRaises(SystemExit) as exc:
                                    env['main']()
                                self.assertEqual(exc.exception.code, code)
                            else:
                                self.assertIsNone(env['main']())
                    finally:
                        env['run_validation'] = original
            env['load_cq_dataset'] = lambda _: ({}, [])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(env['run_validation'](config))
            client.close.assert_not_called()
            self.assertEqual(config.output_path.read_bytes(), b'previous report')

    def test_blank_identity_and_invalid_physical_counts_are_rejected(self):
        validate = extract('01_validate_data_integrity.py', {'validate_required_fields'})['validate_required_fields']
        base = dict(tdocNumber='R1-999999', meetingId='RAN1#999', metadata={
            key: '' for key in ('tdocNumber', 'meetingId', 'source', 'type', 'agendaItem', 'title')},
            chunks=[dict(chunkId='R1-999999-001', chunkIndex=1, sectionTitle='Overview', content='synthetic', tokenCount=2)])
        self.assertEqual(validate(base, base['tdocNumber']), [])
        for field, invalid in (('chunkId', ''), ('chunkId', ' '), ('chunkIndex', True),
                               ('chunkIndex', 0), ('tokenCount', -1), ('tokenCount', 2.5)):
            with self.subTest(field=field, invalid=invalid):
                row = {**base, 'chunks': [{**base['chunks'][0], field: invalid}]}
                self.assertTrue(validate(row, row['tdocNumber']))

    def test_integrity_main_reports_missing_document_and_malformed_ids_then_recovers(self):
        names = {'main', 'validate_required_fields', 'validate_chunk_ids',
                 'validate_token_range', '_existing_reference', 'validate_file_references'}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meeting = root / 'parsed/RAN1#999'
            good = meeting / 'R1-999999'
            good.mkdir(parents=True)
            missing = meeting / 'R1-999998'
            base = dict(tdocNumber=good.name, meetingId=meeting.name,
                metadata={key: '' for key in ('tdocNumber', 'meetingId', 'source', 'type', 'agendaItem', 'title')},
                chunks=[dict(chunkId='valid-1', chunkIndex=1, sectionTitle='Overview',
                             content='synthetic', tokenCount=100)])
            (good / 'chunks.json').write_text(json.dumps(base))
            env = extract('01_validate_data_integrity.py', names)
            env.update(argparse=argparse, sys=sys, time=time, datetime=datetime,
                       defaultdict=defaultdict, DEFAULT_WG='RAN1', MIN_TOKENS=100,
                       MAX_TOKENS=2000, LOG_DIR=root / 'logs', get_parsed_base=lambda _: meeting.parent,
                       write_json_atomic=write_json_atomic)
            def run():
                with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                    code = env['main']()
                reports = list((root / 'logs/RAN1/phase-6').glob('*.json'))
                return code, json.loads(max(reports, key=lambda p: p.stat().st_mtime_ns).read_text())
            self.assertEqual(run()[0], 0)
            missing.mkdir()
            code, report = run()
            self.assertEqual(code, 1)
            self.assertEqual(report['summary']['total_docs'], 2)
            self.assertEqual(len(report['read_errors']), 1)
            (missing / 'chunks.json').write_text(json.dumps({**base,
                'chunks': [{**base['chunks'][0], 'chunkId': 'valid-2'}]}))
            self.assertEqual(run()[0], 0)
            for invalid in (['bad'], {'bad': 'id'}):
                with self.subTest(invalid=invalid):
                    (good / 'chunks.json').write_text(json.dumps({**base,
                        'chunks': [{**base['chunks'][0], 'chunkId': invalid}]}))
                    code, report = run()
                    self.assertEqual(code, 1)
                    self.assertEqual(report['field_validation']['issues']['invalid_chunk_id:chunk_0'], 1)
                    self.assertEqual(report['chunkid_validation']['total_chunk_ids'], 1)
            (good / 'chunks.json').write_text(json.dumps(base))
            self.assertEqual(run()[0], 0)

    def test_integrity_report_failure_and_interrupt_preserve_prior_report(self):
        names = {'main', 'validate_required_fields', 'validate_chunk_ids',
                 'validate_token_range', '_existing_reference', 'validate_file_references'}
        import common.atomic_io as atomic
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parsed = root / 'parsed'
            parsed.mkdir()
            env = extract('01_validate_data_integrity.py', names)
            env.update(argparse=argparse, sys=sys, time=time,
                datetime=types.SimpleNamespace(now=lambda: datetime(2026, 1, 1)),
                defaultdict=defaultdict, DEFAULT_WG='RAN1', MIN_TOKENS=100,
                MAX_TOKENS=2000, LOG_DIR=root / 'logs', get_parsed_base=lambda _: parsed,
                write_json_atomic=write_json_atomic)
            def run():
                with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                    return env['main']()
            self.assertEqual(run(), 1)
            report = next((root / 'logs/RAN1/phase-6').glob('*.json'))
            previous = report.read_bytes()
            for operation in ('fsync', 'replace'):
                for error in (OSError('write failed'), KeyboardInterrupt()):
                    with self.subTest(operation=operation, error=type(error).__name__), \
                            patch.object(atomic.os, operation, side_effect=error), \
                            self.assertRaises(type(error)):
                        run()
                    self.assertEqual(report.read_bytes(), previous)
                    self.assertEqual(list(report.parent.iterdir()), [report])
                    self.assertEqual(run(), 1)
                    self.assertFalse(json.loads(report.read_text())['summary']['all_pass'])
                    previous = report.read_bytes()

    def sibling_environment(self, root, filename):
        env = extract(filename, {'main', '_run_with_client', '_run_with_clients', '_close_clients'})
        _, _, _, atomic = self.search_environment(root)
        fixed_time = types.SimpleNamespace(now=lambda: datetime(2026, 1, 1))
        qdrant, neo4j = Mock(), Mock()
        env.update(argparse=argparse, sys=sys, os=os, time=time, datetime=fixed_time,
            LOG_DIR=root, DEFAULT_WG='RAN1', QDRANT_HOST='synthetic', QDRANT_PORT=1,
            NEO4J_AUTH=('synthetic', 'synthetic'), WG_TDOC_PREFIX={'RAN1': 'R1-'},
            axis=types.SimpleNamespace(WG_REGISTRY={'RAN1': {}},
                qdrant_collection=lambda *a: 'synthetic', bolt_uri=lambda *a: 'synthetic'),
            get_tdoc_prefix=lambda _: 'R1-', QdrantClient=Mock(return_value=qdrant),
            GraphDatabase=types.SimpleNamespace(driver=Mock(return_value=neo4j)),
            write_json_atomic=atomic.write_json_atomic)
        if filename.startswith('02'):
            env.update(SINGLE_FILTER_TESTS={'type': [{}]}, COMBINED_FILTER_TESTS=[{}],
                test_single_filter=Mock(return_value=dict(accuracy='PASS', filter='x', count=1, description='synthetic')),
                test_combined_filter=Mock(return_value=dict(accuracy='PASS', id='x', description='synthetic', count=1)),
                calculate_coverage=Mock(return_value=dict(total_documents=1)))
            query_name = 'test_single_filter'
        else:
            env.update(validate_existence=Mock(return_value=dict(existence_rate=100, found_in_neo4j=1, not_found=0)),
                validate_metadata_consistency=Mock(return_value=dict(consistency={
                    'type': dict(match=1, mismatch=0, qdrant_empty=0)})),
                validate_coverage=Mock(return_value=dict(coverage_rate=100, neo4j_total=1,
                    qdrant_total=1, in_both=1, in_neo4j_only=0, in_qdrant_only=0)))
            query_name = 'validate_existence'
        return env, qdrant, neo4j, atomic, query_name

    def test_filter_and_kg_lifecycle_write_failure_interrupt_and_recovery(self):
        for filename in ('02_validate_metadata_filters.py', '03_validate_kg_consistency.py'):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                def run(env):
                    with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                        return env['main']()
                env, qdrant, neo4j, _, _ = self.sibling_environment(root, filename)
                self.assertEqual(run(env), 0)
                qdrant.close.assert_called_once_with()
                if filename.startswith('03'):
                    neo4j.close.assert_called_once_with()
                report = next((root / 'RAN1/phase-6').glob('*.json'))
                previous = report.read_bytes()
                for error in (OSError('replace failed'), KeyboardInterrupt()):
                    env, qdrant, neo4j, atomic, _ = self.sibling_environment(root, filename)
                    with patch.object(atomic.os, 'replace', side_effect=error), self.assertRaises(type(error)):
                        run(env)
                    self.assertEqual(report.read_bytes(), previous)
                    self.assertEqual(list(report.parent.iterdir()), [report])
                    qdrant.close.assert_called_once_with()
                    if filename.startswith('03'):
                        neo4j.close.assert_called_once_with()
                for error in (RuntimeError('query failed'), KeyboardInterrupt()):
                    env, qdrant, neo4j, _, query_name = self.sibling_environment(root, filename)
                    env[query_name].side_effect = error
                    qdrant.close.side_effect = RuntimeError('qdrant close failed')
                    neo4j.close.side_effect = RuntimeError('neo4j close failed')
                    with self.assertRaises(type(error)) as caught:
                        run(env)
                    self.assertIs(caught.exception, error)
                    self.assertEqual(report.read_bytes(), previous)
                    qdrant.close.assert_called_once_with()
                    if filename.startswith('03'):
                        neo4j.close.assert_called_once_with()
                env, qdrant, neo4j, _, _ = self.sibling_environment(root, filename)
                self.assertEqual(run(env), 0)
                self.assertTrue(json.loads(report.read_text())['summary']['overall_pass'])
                qdrant.close.assert_called_once_with()
                if filename.startswith('03'):
                    neo4j.close.assert_called_once_with()

    def test_kg_qdrant_initialization_failure_still_closes_neo4j(self):
        with tempfile.TemporaryDirectory() as temp:
            env, qdrant, neo4j, _, _ = self.sibling_environment(Path(temp), '03_validate_kg_consistency.py')
            env['QdrantClient'].side_effect = RuntimeError('qdrant init failed')
            with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(env['main'](), 1)
            neo4j.close.assert_called_once_with()
            qdrant.close.assert_not_called()

    def test_file_reference_requires_file_inside_extracted_directory(self):
        validate = extract('01_validate_data_integrity.py', {
            '_existing_reference', 'validate_file_references'})['validate_file_references']
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'figures/media').mkdir(parents=True)
            (root / 'outside.png').write_bytes(b'synthetic')
            (root / 'figures/media/ok.png').write_bytes(b'synthetic')
            for reference, expected in (('media/ok.png', 1), ('media', 0), ('../outside.png', 0)):
                with self.subTest(reference=reference):
                    (root / 'figures/index.json').write_text(json.dumps({
                        'figures': [{'filePath': reference}]}))
                    stats, errors = validate(root)
                    self.assertEqual(errors, [])
                    self.assertEqual(stats['figures_found'], expected)


if __name__ == '__main__':
    unittest.main()
