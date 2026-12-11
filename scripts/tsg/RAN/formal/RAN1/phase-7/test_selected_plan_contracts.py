"""Offline admission checks for a small TS selection and release migration plan."""
import ast
from collections import Counter, defaultdict
import contextlib
import functools
import hashlib
import importlib.util
import io
import math
import os
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[6]
WG = os.environ.get('SPECTRA_TEST_WG', 'RAN1')
if WG not in {'RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'}:
    raise ValueError('Unknown WG')
HERE = ROOT / 'scripts/tsg/RAN/formal' / WG / 'phase-7'


def extract(path, names, env):
    tree = ast.parse(path.read_text())
    nodes = [n for n in tree.body if getattr(n, 'name', '') in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
    return env


class SelectedPlanContracts(unittest.TestCase):
    @contextlib.contextmanager
    def actual_stage(self, wg, relative):
        """실제 WG 모듈을 읽고 테스트용 모듈 등록과 검색 경로만 복원한다."""
        path = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-7' / relative
        name = '_selected_plan_actual_' + wg + '_' + Path(relative).stem
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        previous = sys.modules.get(name)
        with patch.object(sys, 'path', list(sys.path)):
            sys.modules[name] = module
            try:
                spec.loader.exec_module(module)
                yield module
            finally:
                if previous is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = previous

    def test_actual_five_wg_reuse_section_token_count_before_split(self):
        """본문의 최초 토큰 수를 재사용하며 분할 후 청크는 각각 다시 계산한다."""
        body = 'Synthetic section body.'
        split_texts = ['First synthetic chunk.', 'Second synthetic chunk.']
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.actual_stage(wg, 'ts-parser/01_parse_ts_sections.py') as module:
                section = module.SectionChunk(
                    section_id='38.999-1', spec_number='38.999', section_number='1',
                    section_title='Synthetic heading', level=1,
                    body_paragraphs=[body], blocks=[body])
                for tokens, hard_max_sections, giant_sections in ((4, 0, 0), (6, 1, 0), (10, 0, 1)):
                    with self.subTest(wg=wg, tokens=tokens), \
                            patch.object(module, 'HARD_MAX', 5), \
                            patch.object(module, 'SPLIT_THRESHOLD', 10), \
                            patch.object(module, '_encoder_tokens',
                                         side_effect=lambda text: tokens if text == body else 2) as count, \
                            patch.object(module, 'split_giant_section', return_value=split_texts) as split:
                        chunks, stats = module.generate_chunks([section], '38.999')
                    expected_texts = split_texts if hard_max_sections or giant_sections else [body]
                    self.assertEqual([chunk['text'] for chunk in chunks], expected_texts)
                    self.assertEqual(stats['hardMaxSections'], hard_max_sections)
                    self.assertEqual(stats['giantSections'], giant_sections)
                    self.assertEqual([call.args[0] for call in count.call_args_list],
                                     [body] + (split_texts if split.called else []))
                    self.assertEqual([chunk['tokenCount'] for chunk in chunks],
                                     [2, 2] if split.called else [tokens])
                    if hard_max_sections or giant_sections:
                        split.assert_called_once_with([body])
                    else:
                        split.assert_not_called()

    def release_environment(self, root):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        from qdrant_client.http import models as qm
        client = Mock()
        config = types.SimpleNamespace(batch_size=1)
        plan = root / 'plan.json'
        plan.write_text(json.dumps(dict(wg=WG, specs={'38.211': {'newest': 'Rel-19'}},
            latest_groups=[dict(spec='38.211', sectionNumber='1', releases=['Rel-19'])],
            embed_groups=[])))
        env = dict(argparse=argparse, json=json, sys=sys, Counter=Counter, WG=WG,
            COLLECTION='synthetic', GROUPS_PATH=plan, REPORT_PATH=root / 'nested/report.json',
            QDRANT_TIMEOUT=120, QdrantClient=lambda **_: client, _RetryingClient=lambda c: c,
            p7=types.SimpleNamespace(Config=lambda: config, EmbeddingClient=lambda _: object()),
            _accept_release_plan=lambda _: None, point_id=lambda _: 1,
            qm=qm, count=Mock(side_effect=[1, 1, 1, 1, 0]),
            write_json_atomic=atomic.write_json_atomic)
        extract(HERE / 'qdrant/02_load_release_points.py',
                {'main', '_run_with_client', 'latest_layer', 'sec_filter'}, env)
        return env, client, atomic

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 release loader lifecycle contract')
    def test_release_loader_closes_on_query_failure_interrupt_and_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for stage, error in (('count', OSError('query failed')), ('count', KeyboardInterrupt()),
                                 ('index', OSError('index failed')), ('index', KeyboardInterrupt())):
                env, client, _ = self.release_environment(root)
                if stage == 'count':
                    env['count'].side_effect = error
                else:
                    client.create_payload_index.side_effect = error
                client.close.side_effect = RuntimeError('close failed')
                with patch.object(sys, 'argv', ['load', '--skip-snapshot']), \
                        contextlib.redirect_stdout(io.StringIO()), self.assertRaises(type(error)) as caught:
                    env['main']()
                self.assertIs(caught.exception, error)
                client.close.assert_called_once_with()
                client.set_payload.assert_not_called()
                self.assertFalse(env['REPORT_PATH'].exists())
            env, client, _ = self.release_environment(root)
            with patch.object(sys, 'argv', ['load', '--skip-snapshot']), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(env['main'](), 0)
            self.assertTrue(all(json.loads(env['REPORT_PATH'].read_text())['gates'].values()))
            client.close.assert_called_once_with()

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 release loader atomic report contract')
    def test_release_report_failed_write_keeps_prior_report_and_allows_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            env, client, _ = self.release_environment(root)
            with patch.object(sys, 'argv', ['load', '--skip-snapshot']), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(env['main'](), 0)
            report = env['REPORT_PATH']
            previous = report.read_bytes()
            for operation in ('fsync', 'replace'):
                for error in (OSError('write failed'), KeyboardInterrupt()):
                    env, client, atomic = self.release_environment(root)
                    with self.subTest(operation=operation, error=type(error).__name__), \
                            patch.object(atomic.os, operation, side_effect=error), \
                            patch.object(sys, 'argv', ['load', '--skip-snapshot']), \
                            contextlib.redirect_stdout(io.StringIO()), self.assertRaises(type(error)):
                        env['main']()
                    self.assertEqual(report.read_bytes(), previous)
                    self.assertEqual(list(report.parent.iterdir()), [report])
                    client.close.assert_called_once_with()

                    env, client, _ = self.release_environment(root)
                    with patch.object(sys, 'argv', ['load', '--skip-snapshot']), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(env['main'](), 0)
                    client.close.assert_called_once_with()

    def test_actual_five_wg_parser_summary_preserves_bytes_mode_and_cleans_temporary(self):
        # 이 검사는 각 main의 요약 파일 한 개에 대한 게시 경계를 검사한다.
        # DOCX 읽기와 규격별 청크 저장은 별도로 대체하여 파일 묶음의 원자성을 주장하지 않는다.
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.actual_stage(wg, 'ts-parser/01_parse_ts_sections.py') as module, \
                    tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                output = root / 'output'
                output.mkdir()
                number = module.TS_SPECS[0]
                part = root / 'source.docx'
                source_bytes = b'synthetic DOCX input boundary'
                part.write_bytes(source_bytes)
                target = output / 'parse_summary.json'
                prior_bytes = b'previous summary\n'
                stats = dict(totalSections=1, excludedVoid=0, excludedContainer=0,
                             chunkTargetSections=1, giantSections=0, totalChunks=1,
                             tokenDistribution={})
                chunk = dict(self.chunk(), specNumber=number)
                context_module = importlib.import_module('ts_source_context_publication')
                with patch.object(module, 'PROJECT_ROOT', root), \
                        patch.object(module, 'SOURCE_DIR', root / 'source'), \
                        patch.object(module, 'OUTPUT_DIR', output), \
                        patch.object(module, 'TS_SPECS', [number]), \
                        patch.object(module.ts_release_slots, 'latest_release', return_value=('Rel-19', [part])), \
                        patch.object(module, 'parse_ts_document', return_value=([], {'asn1_excluded': 0, 'warnings': []})), \
                        patch.object(context_module, 'producer_source_context', return_value=None), \
                        patch.object(module, 'generate_chunks', side_effect=lambda *args, **kwargs: ([chunk], dict(stats))), \
                        patch.object(module, 'save_chunks', return_value=output / 'unused-chunks.json'), \
                        contextlib.redirect_stdout(io.StringIO()):
                    for operation in ('fsync', 'replace'):
                        for error in (OSError('synthetic summary write failure'), KeyboardInterrupt()):
                            with self.subTest(wg=wg, operation=operation, error=type(error).__name__):
                                target.write_bytes(prior_bytes)
                                target.chmod(0o640)
                                siblings = set(output.iterdir())
                                with patch.object(atomic.os, operation, side_effect=error), \
                                        self.assertRaises(type(error)) as caught:
                                    module.main()
                                self.assertIs(caught.exception, error)
                                self.assertEqual(target.read_bytes(), prior_bytes)
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(output.iterdir()), siblings)
                                self.assertIsNone(module.main())
                                summary = json.loads(target.read_text())
                                self.assertEqual(summary['totalChunks'], 1)
                                self.assertEqual(set(summary['perSpec']), {number})
                                self.assertEqual(summary['sources'][number]['release'], 'Rel-19')
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(output.iterdir()), siblings)
                                self.assertEqual(part.read_bytes(), source_bytes)

    def test_actual_five_wg_search_report_preserves_bytes_mode_and_cleans_temporary(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.actual_stage(wg, 'validation/01_validate_search.py') as module, \
                    tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                cq_path = root / 'questions.json'
                cq_path.write_text(json.dumps({'questions': [dict(
                    id='synthetic', category='synthetic', search_query='synthetic',
                    match_mode='prefix', expected_sections=['38.211-1'])]}))
                input_bytes = cq_path.read_bytes()
                target = root / 'output/report.json'
                target.parent.mkdir()
                config = module.Config(cq_path=cq_path, output_path=target,
                    qdrant_host='synthetic', qdrant_port=0, collection_name=wg.lower() + '_ts_sections')
                client = Mock()
                client.search.return_value = [dict(sectionId='38.211-1', score=.9)]
                with patch.object(module, 'SearchClient', return_value=client), \
                        contextlib.redirect_stdout(io.StringIO()):
                    for operation in ('fsync', 'replace'):
                        for error in (OSError('synthetic report write failure'), KeyboardInterrupt()):
                            with self.subTest(wg=wg, operation=operation, error=type(error).__name__):
                                prior_bytes = b'previous search report\n'
                                target.write_bytes(prior_bytes)
                                target.chmod(0o640)
                                siblings = set(target.parent.iterdir())
                                with patch.object(atomic.os, operation, side_effect=error), \
                                        self.assertRaises(type(error)) as caught:
                                    module.run_validation(config)
                                self.assertIs(caught.exception, error)
                                self.assertEqual(target.read_bytes(), prior_bytes)
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(target.parent.iterdir()), siblings)
                                self.assertEqual(module.run_validation(config), 0)
                                report = json.loads(target.read_text())
                                self.assertEqual(report['metadata']['passCount'], 1)
                                self.assertEqual(report['results'][0]['evaluation']['status'], 'PASS')
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(target.parent.iterdir()), siblings)
                                self.assertEqual(cq_path.read_bytes(), input_bytes)

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 parser atomic output contract')
    def test_parser_chunk_summary_and_release_plan_preserve_previous_on_write_failure(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        from datetime import datetime
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            context = types.SimpleNamespace(qualify_producer_chunks=lambda rows, *args: rows,
                                            producer_source_context=lambda *args: None)
            common_env = dict(Path=Path, datetime=datetime, sys=sys, PROJECT_ROOT=root,
                              OUTPUT_DIR=root / 'out', write_json_atomic=atomic.write_json_atomic)
            save = extract(HERE / 'ts-parser/01_parse_ts_sections.py', {'save_chunks'}, common_env)['save_chunks']
            chunk = self.chunk()
            stats = dict(totalSections=1, excludedVoid=0, excludedContainer=0,
                         chunkTargetSections=1, giantSections=0, totalChunks=1, tokenDistribution={})
            common_env.update(TS_SPECS=['38.211'], SOURCE_DIR=root / 'raw',
                ts_release_slots=types.SimpleNamespace(latest_release=lambda _: ('Rel-19', [root / 'source.docx'])),
                parse_ts_document=lambda *args: ([], {}), generate_chunks=lambda *args, **kwargs: ([chunk], stats),
                save_chunks=lambda *args: root / 'unused.json')
            parse_main = extract(HERE / 'ts-parser/01_parse_ts_sections.py', {'main'}, common_env)['main']
            raw = root / 'raw/38.211/Rel-19'
            raw.mkdir(parents=True)
            release_env = dict(OUT_DIR=root / 'release', RAW_DIR=raw.parent.parent,
                WG=WG, Path=Path, sys=sys, Counter=Counter, defaultdict=defaultdict, hashlib=hashlib,
                p7=types.SimpleNamespace(TS_SPECS=['38.211']),
                release_dirs=lambda path: sorted(path.iterdir()), parse_release=lambda *args: [chunk],
                SourceContextError=type('SourceContextError', (Exception,), {}), rel_key=lambda value: value,
                write_json_atomic=atomic.write_json_atomic)
            release_main = extract(HERE / 'ts-parser/05_parse_release_sections.py', {'main'}, release_env)['main']
            calls = ((root / 'out/38.211/chunks.json', lambda: save([chunk], stats, '38.211', 'Rel-19', [root / 'source.docx'])),
                     (root / 'out/parse_summary.json', parse_main),
                     (root / 'release/release_groups.json', release_main))
            with patch.dict(sys.modules, {'ts_source_context_publication': context}), contextlib.redirect_stdout(io.StringIO()):
                for target, call in calls:
                    call()
                    for operation in ('fsync', 'replace'):
                        for error in (OSError('write failed'), KeyboardInterrupt()):
                            previous = target.read_bytes()
                            siblings = set(target.parent.iterdir())
                            with self.subTest(target=target.name, operation=operation, error=type(error).__name__), \
                                    patch.object(atomic.os, operation, side_effect=error), self.assertRaises(type(error)):
                                call()
                            self.assertEqual(target.read_bytes(), previous)
                            self.assertEqual(set(target.parent.iterdir()), siblings)
                            call()
                            self.assertTrue(json.loads(target.read_text()))

    @unittest.skipUnless(WG == "RAN1", "RAN1 phase6-specific exception contract")
    def test_short_embedding_response_stops_before_point_construction(self):
        env = extract(HERE.parent / 'phase-6/qdrant/02_load_qdrant.py', {'process_batch'},
                      dict(EmbeddingClient=object, PointStruct=object))
        client = types.SimpleNamespace(embed_texts=lambda texts: [])
        with self.assertRaisesRegex(ValueError, '임베딩/청크'):
            env['process_batch'](client, ['synthetic'], [{}])
        with self.assertRaisesRegex(ValueError, '본문/청크'):
            env['process_batch'](client, [], [{}])

    def test_search_section_boundaries_and_manual_review_status(self):
        evaluate = extract(HERE / 'validation/01_validate_search.py', {'evaluate_cq'}, dict(math=math))['evaluate_cq']
        question = dict(match_mode='prefix', expected_sections=['38.211-5.1'])
        self.assertEqual(evaluate(question, [dict(sectionId='38.211-5.10', score=.9)])['status'], 'FAIL')
        self.assertEqual(evaluate(question, [dict(sectionId='38.211-5.1.1', score=.9)])['status'], 'PASS')
        self.assertEqual(evaluate({'match_mode': 'noise_check'}, [])['status'], 'UNVERIFIED_LABELS')
        self.assertEqual(evaluate({'match_mode': 'prefix'}, [])['status'], 'UNVERIFIED_LABELS')

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 search validator lifecycle contract')
    def test_search_validator_closes_and_preserves_report_on_failure(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        from datetime import datetime
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cq_path = root / 'questions.json'
            question = dict(id='synthetic', category='synthetic', search_query='synthetic',
                            expected_sections=['38.211-1'])
            cq_path.write_text(json.dumps({'questions': [question]}))
            config = types.SimpleNamespace(cq_path=cq_path, output_path=root / 'nested/report.json',
                qdrant_host='synthetic', qdrant_port=0, collection_name='synthetic')
            client = Mock()
            client.search.return_value = [dict(sectionId='38.211-1', score=.9)]
            env = dict(Config=object, SearchClient=lambda _: client, json=json, sys=sys,
                       datetime=datetime, write_json_atomic=atomic.write_json_atomic)
            extract(HERE / 'validation/01_validate_search.py',
                    {'run_validation', '_run_with_client', 'evaluate_cq'}, env)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(env['run_validation'](config), 0)
                client.close.assert_called_once_with()
                report = config.output_path
                for operation in ('fsync', 'replace'):
                    for error in (OSError('write failed'), KeyboardInterrupt()):
                        previous = report.read_bytes()
                        client.reset_mock()
                        with patch.object(atomic.os, operation, side_effect=error), \
                                self.assertRaises(type(error)) as caught:
                            env['run_validation'](config)
                        self.assertIs(caught.exception, error)
                        client.close.assert_called_once_with()
                        self.assertEqual(report.read_bytes(), previous)
                        self.assertEqual(list(report.parent.iterdir()), [report])
                        self.assertEqual(env['run_validation'](config), 0)
                for error in (OSError('query failed'), KeyboardInterrupt()):
                    client.reset_mock()
                    client.search.side_effect = error
                    client.close.side_effect = RuntimeError('close failed')
                    with self.assertRaises(type(error)) as caught:
                        env['run_validation'](config)
                    self.assertIs(caught.exception, error)
                    client.close.assert_called_once_with()
                client.search.side_effect = None
                client.close.side_effect = None
                client.reset_mock()
                cq_path.write_text(json.dumps({'questions': []}))
                self.assertEqual(env['run_validation'](config), 1)
                client.search.assert_not_called()
                client.close.assert_not_called()

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 text and KG validator output contract')
    def test_text_and_kg_reports_preserve_previous_on_write_failure(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        from datetime import datetime
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chunk = self.chunk()
            ref = dict(text=chunk['text'], found=True, has_math=False,
                       omml_para_count=0, total_para_count=1, table_count=0)
            text_env = dict(json=json, sys=sys, datetime=datetime, OUTPUT_PATH=root / 'text/report.json',
                write_json_atomic=atomic.write_json_atomic, load_all_chunks=lambda: [chunk],
                select_samples=lambda rows, **kwargs: rows, find_docx_paths=lambda _: [root / 'synthetic.docx'],
                extract_sources_independent=lambda *args, open_document=None: ref, normalize_text=lambda text: text,
                compare_texts=lambda *args, **kwargs: dict(verdict='PASS', detail=''),
                validate_giant_section_connectivity=lambda _: [])
            text_main = extract(HERE / 'validation/02_spot_check_text.py', {'main'}, text_env)['main']
            sections = root / 'sections.jsonld'
            sections.write_text('{}')
            kg_env = dict(json=json, defaultdict=defaultdict, SECTIONS_JSONLD=sections, PARSED_TS_BASE=None,
                OUTPUT_PATH=root / 'kg/report.json', write_json_atomic=atomic.write_json_atomic,
                load_phase7_section_ids=lambda: {'38.211-Rel-19-1': ['synthetic']},
                load_phase3_section_ids=lambda: {'38.211-Rel-19-1'}, classify_mismatch=lambda *args: 'synthetic')
            kg_main = extract(HERE / 'validation/03_validate_kg_connection.py', {'main'}, kg_env)['main']
            with patch.object(sys, 'argv', ['validate']), contextlib.redirect_stdout(io.StringIO()):
                for env, call, expected in ((text_env, text_main, 0), (kg_env, kg_main, 'PASS')):
                    self.assertEqual(call(), expected)
                    report = env['OUTPUT_PATH']
                    for operation in ('fsync', 'replace'):
                        for error in (OSError('write failed'), KeyboardInterrupt()):
                            previous = report.read_bytes()
                            with patch.object(atomic.os, operation, side_effect=error), self.assertRaises(type(error)):
                                call()
                            self.assertEqual(report.read_bytes(), previous)
                            self.assertEqual(list(report.parent.iterdir()), [report])
                            self.assertEqual(call(), expected)

    @unittest.skipUnless((HERE / "validation/02_spot_check_text.py").is_file(), "WG has its own validation layout")
    def test_giant_connectivity_rejects_inconsistent_declared_chunk_counts(self):
        env = extract(HERE / 'validation/02_spot_check_text.py', {
            'exact_overlap', 'validate_giant_section_connectivity'}, {})
        rows = [dict(sectionId='38.211-1', chunkIndex=1, totalChunks=2, text='first\nshared'),
                dict(sectionId='38.211-1', chunkIndex=2, totalChunks=3, text='shared\nlast')]
        result = env['validate_giant_section_connectivity'](rows)
        self.assertFalse(result[0]['indices_correct'])

    def test_giant_connectivity_does_not_expand_untrusted_declared_count(self):
        """5WG 공통 검사기가 실제 청크 수에 비례해 인덱스 연속성을 대조한다."""
        # 비정상 선언을 실제 range/list로 확장하기 전에 대역에서 거절한다.
        # 이 반례는 거대한 목록을 할당하지 않으며 정상/누락/중복 인덱스도 함께 대조한다.
        def small_range(*args):
            if any(not isinstance(value, int) or abs(value) > 16 for value in args):
                self.fail('실제 청크 수 대신 외부 totalChunks 선언으로 범위를 확장했습니다')
            return range(*args)

        shared = ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-7/validation/02_spot_check_text.py'
        env = extract(shared, {'exact_overlap', 'validate_giant_section_connectivity'},
                      dict(range=small_range))
        cases = (([1], [1_000_000_000], False),
                 ([1, 2], [2, 2], True),
                 ([2, 1], [2, 2], True),
                 ([1, 3], [3, 3], False),
                 ([1, 1], [2, 2], False),
                 ([1, 2], [2, 3], False))
        for indices, declared, expected in cases:
            with self.subTest(indices=indices, declared=declared):
                rows = [dict(sectionId='38.999-1', chunkIndex=index,
                             totalChunks=total, text='synthetic\nshared')
                        for index, total in zip(indices, declared)]
                result = env['validate_giant_section_connectivity'](rows)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]['indices_correct'], expected)
                self.assertEqual(result[0]['actualChunks'], len(rows))
                self.assertEqual(result[0]['totalChunks'], declared[0])
                self.assertEqual(len(result[0]['overlap_checks']), max(0, len(rows) - 1))

    def loader(self):
        return extract(HERE / 'qdrant/01_load_qdrant.py', {'generate_point_id', '_accept_chunks'},
                       dict(hashlib=hashlib))

    def chunk(self, identity='38.211-1-001'):
        return dict(chunkId=identity, chunkIndex=1, level=1, sectionId='38.211-1',
                    sectionNumber='1', sectionTitle='Overview', specNumber='38.211',
                    text='Synthetic source.', totalChunks=1, isAnnex=False, hasTables=False, hasFigures=False)

    def test_empty_and_duplicate_point_identity_are_rejected(self):
        accept = self.loader()['_accept_chunks']
        accept([self.chunk()])
        for rows in ([self.chunk('')], [self.chunk(' ')], [self.chunk(), self.chunk()]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                accept(rows)

    @unittest.skipUnless(WG == "RAN1", "RAN1 loader admission and lifecycle contract")
    def test_loader_body_admission_failure_cleanup_and_retry(self):
        with patch.object(sys, 'path', [str(ROOT / 'scripts/common'), *sys.path]):
            from common.embedding_progress import EmbeddingProgress
        events = []
        chunks = [dict(chunkId='blank', specNumber='38.211', text='   ')]
        model_error = RuntimeError('synthetic embedding failure')
        fail_embedding = False
        env = dict(Config=object, EmbeddingClient=object, PointStruct=types.SimpleNamespace,
                   hashlib=hashlib, functools=functools, time=time, _STAGING_OPEN=[],
                   count_tokens=lambda text: 1, EmbeddingProgress=EmbeddingProgress)

        class Encoder:
            def __init__(self, config):
                events.append('encoder')

            def embed_texts(self, texts):
                if fail_embedding:
                    raise model_error
                return [[1.0] for text in texts]

        class Manager:
            def __init__(self, config):
                self.upserted = set()
                env['_STAGING_OPEN'].append(self)
                events.append('client')

            def create_collection(self, **kwargs):
                events.append('collection')

            def upsert_points(self, points):
                self.upserted.update(point.id for point in points)
                events.append('upsert')

            def get_collection_info(self):
                return {'points_count': len(self.upserted)}

            def abandon_replace(self):
                events.append('abandon')

            def close(self):
                events.append('close')

        env.update(EmbeddingClient=Encoder, QdrantManager=Manager,
                   load_all_chunks=lambda *args, **kwargs: chunks)
        extract(HERE / 'qdrant/01_load_qdrant.py', {
            'generate_point_id', '_accept_chunks', '_abandon_staging_on_error',
            'process_batch', 'load_to_qdrant'}, env)
        config = types.SimpleNamespace(collection_name='synthetic', embedding_model='synthetic',
                                       embedding_dim=1, parsed_base=Path('/synthetic'), batch_size=1,
                                       encoder=types.SimpleNamespace(provider='local'))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(env['load_to_qdrant'](config), 1)
            self.assertEqual(events, [])
            chunks[:] = [self.chunk()]
            fail_embedding = True
            for model_error in (model_error, KeyboardInterrupt()):
                events.clear()
                with self.assertRaises(type(model_error)) as caught:
                    env['load_to_qdrant'](config)
                self.assertIs(caught.exception, model_error)
                self.assertEqual(events[-2:], ['abandon', 'close'])
                self.assertNotIn('upsert', events)
                self.assertEqual(env['_STAGING_OPEN'], [])
            events.clear()
            fail_embedding = False
            self.assertEqual(env['load_to_qdrant'](config), 0)
            self.assertEqual(events, ['encoder', 'client', 'collection', 'upsert', 'close'])
            self.assertEqual(env['_STAGING_OPEN'], [])

    def test_plan_is_admitted_before_any_model_or_database_action(self):
        loader = self.loader()
        env = extract(HERE / 'qdrant/02_load_release_points.py', {'_accept_release_plan'},
                      dict(WG=WG, p7=types.SimpleNamespace(_accept_chunks=loader['_accept_chunks'])))
        accept = env['_accept_release_plan']
        group = dict(spec='38.211', sectionNumber='1', releases=['Rel-19'])
        plan = dict(wg=WG, specs={'38.211': {'newest': 'Rel-19'}}, latest_groups=[group], embed_groups=[])
        accept(plan)
        accept({**plan, 'latest_groups': [], 'embed_groups': [{**group, 'chunks': [self.chunk()]}]})
        for bad in ({**plan, 'specs': {}}, {**plan, 'latest_groups': []},
                    {**plan, 'wg': 'foreign-WG'},
                    {**plan, 'embed_groups': [{**group, 'chunks': [self.chunk('')]}]},
                    {**plan, 'embed_groups': [{**group, 'chunks': [{**self.chunk(), 'specNumber': '38.212'}]}]}):
            with self.subTest(plan=bad), self.assertRaises(ValueError):
                accept(bad)

    def test_failed_selected_release_preserves_previous_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw, out = root / 'raw', root / 'out'
            spec = raw / '38.211'
            (spec / 'Rel-18').mkdir(parents=True)
            (spec / 'Rel-19').mkdir()
            out.mkdir()
            previous = out / 'release_groups.json'
            previous.write_text('previous plan')
            def parse(number, release):
                if release.name == 'Rel-18':
                    raise ValueError('synthetic damaged selected release')
                return [self.chunk()]
            env = dict(OUT_DIR=out, RAW_DIR=raw, WG=WG, Path=Path, sys=sys,
                       Counter=Counter, defaultdict=defaultdict, hashlib=hashlib,
                       p7=types.SimpleNamespace(TS_SPECS=['38.211']),
                       release_dirs=lambda path: sorted(path.iterdir()),
                       parse_release=parse, SourceContextError=RuntimeError,
                       rel_key=lambda value: value)
            extract(HERE / 'ts-parser/05_parse_release_sections.py', {'main'}, env)
            with self.assertRaises(SystemExit) as exc:
                env['main']()
            self.assertEqual(exc.exception.code, 1)
            self.assertEqual(previous.read_text(), 'previous plan')


    def test_empty_selected_release_preserves_plan_and_normal_pair_groups(self):
        # 실제 WG 모듈의 main과 판본 선택·그룹 생성·저장 코드를 실행한다.
        # DOCX 파싱 결과만 대체하여 선택한 판본의 빈 결과를 재현한다.
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            path = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-7/ts-parser/05_parse_release_sections.py'
            name = f'_selected_release_plan_{wg}'
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            with patch.object(sys, 'path', list(sys.path)), patch.dict(sys.modules, {name: module}):
                spec.loader.exec_module(module)
                number = module.p7.TS_SPECS[0]
                for empty_release in (None, 'Rel-18', 'Rel-19'):
                    with self.subTest(wg=wg, empty_release=empty_release), tempfile.TemporaryDirectory() as temp:
                        root = Path(temp)
                        raw, out = root / 'raw', root / 'out'
                        for release in ('Rel-18', 'Rel-19'):
                            folder = raw / number / release
                            folder.mkdir(parents=True)
                            (folder / 'synthetic.docx').write_bytes(b'synthetic parser input')
                        out.mkdir()
                        previous = out / 'release_groups.json'
                        prior_bytes = b'previous plan\n'
                        previous.write_bytes(prior_bytes)

                        def parse(spec_number, release):
                            self.assertEqual(spec_number, number)
                            if release.name == empty_release:
                                return []
                            return [dict(self.chunk(), specNumber=number,
                                         sectionId=f'{number}-1', chunkId=f'{number}-1-001',
                                         text=release.name)]

                        with patch.object(module, 'RAW_DIR', raw), patch.object(module, 'OUT_DIR', out), \
                                patch.object(module, 'parse_release', side_effect=parse) as parse_mock, \
                                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                            if empty_release is not None:
                                with self.assertRaises(SystemExit) as caught:
                                    module.main()
                                self.assertEqual(caught.exception.code, 1)
                                self.assertEqual(previous.read_bytes(), prior_bytes)
                            else:
                                self.assertIsNone(module.main())
                                plan = json.loads(previous.read_text())
                                self.assertEqual(plan['wg'], wg)
                                self.assertEqual(plan['specs'][number]['releases'], ['Rel-18', 'Rel-19'])
                                self.assertEqual(plan['specs'][number]['newest'], 'Rel-19')
                                self.assertEqual(plan['latest_groups'],
                                                 [dict(spec=number, sectionNumber='1', releases=['Rel-19'])])
                                self.assertEqual(plan['embed_groups'][0]['releases'], ['Rel-18'])
                                self.assertEqual(plan['embed_groups'][0]['chunks'][0]['chunkId'],
                                                 f'{number}-Rel-18-1-001')
                                self.assertEqual(plan['stats']['sections_total'], 1)
                                self.assertEqual(plan['stats']['embed_chunks'], 1)
                        self.assertEqual([call.args[1].name for call in parse_mock.call_args_list],
                                         ['Rel-18', 'Rel-19'])


if __name__ == '__main__':
    unittest.main()
