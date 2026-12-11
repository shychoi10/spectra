"""Offline checks that incomplete selected CR input preserves the previous generation."""
import ast
import argparse
import os
import sys
import contextlib
import hashlib
import io
import logging
import json
import math
from pathlib import Path
import tempfile
import time
import types
import unittest
import functools
import importlib.util
import zipfile
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[6]
WG = os.environ.get('SPECTRA_TEST_WG', 'RAN1')
if WG not in {'RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'}:
    raise ValueError('Unknown WG')
HERE = ROOT / 'scripts/tsg/RAN/formal' / WG / 'phase-8'


def extract(path, names, env, preserve_decorators=False):
    nodes = [node for node in ast.parse(path.read_text()).body
             if getattr(node, "name", "") in names]
    for node in nodes:
        if isinstance(node, ast.FunctionDef) and not preserve_decorators:
            node.decorator_list = []
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return env


class PartialGeneration(unittest.TestCase):
    def assert_atomic_artifact(self, module, target, call, expected_result, *, wg):
        """실제 writer의 실패·중단에서 한 파일의 바이트·권한·임시 정리를 검사한다."""
        import common.atomic_io as atomic
        for operation in ('fsync', 'replace'):
            for error in (OSError('synthetic artifact write failure'), KeyboardInterrupt()):
                with self.subTest(wg=wg, target=target.name,
                                  operation=operation, error=type(error).__name__):
                    previous = target.read_bytes()
                    target.chmod(0o640)
                    siblings = set(target.parent.iterdir())

                    def write(path, value):
                        if Path(path) == target:
                            with patch.object(atomic.os, operation, side_effect=error):
                                return atomic.write_json_atomic(path, value)
                        return atomic.write_json_atomic(path, value)

                    with patch.object(module, 'write_json_atomic', side_effect=write), \
                            contextlib.redirect_stdout(io.StringIO()), \
                            self.assertRaises(type(error)) as caught:
                        call()
                    self.assertIs(caught.exception, error)
                    self.assertEqual(target.read_bytes(), previous)
                    self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                    self.assertEqual(set(target.parent.iterdir()), siblings)
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(call(), expected_result)
                    self.assertTrue(json.loads(target.read_text()))
                    self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                    self.assertEqual(set(target.parent.iterdir()), siblings)

    def test_actual_five_wg_main_rejects_required_unconverted_cr_and_allows_repair(self):
        """실제 선택·제외·파일별 저장 경계를 거쳐 입력·쓰기 실패와 재시도를 검사한다."""
        formal = ROOT / 'scripts/tsg/RAN/formal'
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for suffix in ('.doc', '.docx'):
                with self.subTest(wg=wg, suffix=suffix), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    slots = {item: root / 'inputs' / item for item in
                             ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5')}
                    for slot in slots.values():
                        (slot / 'Rel-19/TSG/RP-999999').mkdir(parents=True)
                    pack = slots[wg] / 'Rel-19/TSG/RP-999999'
                    p4, output, logs = root / 'phase4', root / 'output', root / 'logs'
                    for directory in (p4, output, logs):
                        directory.mkdir()
                    prefix = 'R' + wg[-1] + '-'
                    digits = 6 if wg in ('RAN3', 'RAN5') else 7
                    def tdoc(number):
                        return prefix + str(2600000 + number)[-digits:]
                    def name(number, extension):
                        return f'38211_CR000{number}_(Rel-19)_{tdoc(number)}{extension}'
                    def docx(path):
                        with zipfile.ZipFile(path, 'w') as archive:
                            archive.writestr('word/document.xml',
                                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                '<w:body><w:p><w:r><w:t>Synthetic CR body</w:t></w:r></w:p></w:body></w:document>')
                    good = pack / name(1, '.docx')
                    bad = pack / name(2, suffix)
                    docx(good)
                    bad.write_bytes(b'unconverted CR')
                    attachment = pack / name(3, '.doc')
                    no_form = pack / name(4, '.doc')
                    cover = pack / (good.stem + ' Cover page.doc')
                    pack_cover = pack / 'RP-999999_cover.doc'
                    other = pack / ('R2-2600999.doc' if wg != 'RAN2' else 'R1-2600999.doc')
                    for path in (attachment, no_form, cover, pack_cover, other):
                        path.write_bytes(b'explicitly excluded input')
                    records = [dict(tdoc_number=tdoc(i), spec_number='38.211', cr_number=f'000{i}',
                                    rev='0', source_path=str(path.relative_to(root)),
                                    title='Synthetic change', release='Rel-19')
                               for i, path in ((1, good), (2, bad))]
                    record_key = 'cr_documents' if wg == 'RAN1' else 'documents'
                    metadata = {record_key: records, 'metadata': {
                        'cr_folder_attachments': {str(attachment.relative_to(root)): tdoc(1)},
                        'no_cr_form': {str(no_form.relative_to(root)): tdoc(4)}}}
                    (p4 / 'cr_documents.json').write_text(json.dumps(metadata))
                    previous = {output / f'{wg.lower()}_cr_chunks.json': b'previous chunks',
                                (logs if wg == 'RAN5' else output) / 'parse_stats.json': b'previous stats'}
                    for path, value in previous.items():
                        path.write_bytes(value)

                    path = formal / wg / 'phase-8/cr-parser/01_parse_cr_chunks.py'
                    spec = importlib.util.spec_from_file_location('cr_gate_' + wg, path)
                    module = importlib.util.module_from_spec(spec)
                    with patch.dict(sys.modules), patch.object(sys, 'path', list(sys.path)), \
                            contextlib.ExitStack() as stack:
                        sys.modules[spec.name] = module
                        spec.loader.exec_module(module)
                        for key, value in dict(PROJECT_ROOT=root, INPUT_DIR=slots[wg],
                                               OUTPUT_DIR=output, LOG_DIR=logs).items():
                            stack.enter_context(patch.object(module, key, value))
                        if wg == 'RAN5':
                            stack.enter_context(patch.object(module, 'PHASE4_META', p4 / 'cr_documents.json'))
                        else:
                            stack.enter_context(patch.object(module, 'PHASE4_DIR', p4))
                            stack.enter_context(patch.object(module, 'configure_logging', lambda: None))
                        stack.enter_context(patch.object(module.cr_inputs, 'derived_dir', side_effect=slots.__getitem__))
                        stack.enter_context(patch.object(module.cr_other_wg, '_ROOT', root))
                        stack.enter_context(patch.object(module, '_harden_per_cr', side_effect=lambda chunks: chunks))
                        stack.enter_context(patch.object(sys, 'argv', ['parse', '--sequential']))
                        if wg == 'RAN5':
                            def read(filename):
                                target = module.cr_identity.CRIdentity(wg, p4, slots[wg], module._name_tdoc).resolve(Path(filename))
                                form = module.CRFormData(tdoc_number=target[2], spec_number=target[0],
                                    title='Synthetic change', reason='A clear reason for this synthetic change.',
                                    summary='The synthetic change updates the selected clause.', clauses='1')
                                return form, ('Synthetic changed body ' * 30, [], False, False), '', 0
                            parse = stack.enter_context(patch.object(module._Reader, 'read', side_effect=read))
                            stack.enter_context(patch.object(module.tsg_cr_decision, 'sheet_cr_label',
                                                            side_effect=lambda label, *args: label))
                        else:
                            def parse_input(path, *args, **kwargs):
                                target = module.identity().resolve(path)
                                return [module.CRChunk(chunkId=target[2] + '-header', chunkType='header',
                                    tdocNumber=target[2], specNumber=target[0], crNumber=target[1],
                                    strategy='A', text='Synthetic structured CR fields', tokenCount=8)]
                            parse = stack.enter_context(patch.object(module, 'parse_single_cr', side_effect=parse_input))
                        module.cr_other_wg._slot.cache_clear()
                        try:
                            with contextlib.redirect_stdout(io.StringIO()):
                                self.assertEqual(module.main(), 1)
                            parse.assert_not_called()
                            for path, value in previous.items():
                                self.assertEqual(path.read_bytes(), value)
                            # 실제 변환본 이름을 준비한 뒤 같은 입력 수집·main으로 재실행한다.
                            repaired = bad.with_suffix('.docx')
                            docx(repaired)
                            module.cr_other_wg._slot.cache_clear()
                            with contextlib.redirect_stdout(io.StringIO()):
                                self.assertEqual(module.main(), 0)
                            self.assertEqual(parse.call_count, 2)
                            payload = json.loads((output / f'{wg.lower()}_cr_chunks.json').read_text())
                            self.assertEqual({c['tdocNumber'] for c in payload['chunks']}, {tdoc(1), tdoc(2)})
                            for excluded in (attachment, no_form, cover, pack_cover, other):
                                self.assertEqual(excluded.read_bytes(), b'explicitly excluded input')
                            source_bytes = {path: path.read_bytes() for path in
                                            (good, bad, repaired, attachment, no_form, cover, pack_cover, other)}
                            for target in previous:
                                self.assert_atomic_artifact(module, target, module.main, 0, wg=wg)
                            if wg == 'RAN2':
                                checkpoint = output / 'cr_chunks_partial.json'
                                checkpoint.write_bytes(b'previous checkpoint\n')
                                self.assert_atomic_artifact(module, checkpoint,
                                    lambda: module._save_partial(payload['chunks'], checkpoint, []), None,
                                    wg=wg)
                            for source, value in source_bytes.items():
                                self.assertEqual(source.read_bytes(), value)
                        finally:
                            module.cr_other_wg._slot.cache_clear()

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 CR parser atomic artifact contract')
    def test_parser_artifact_failures_preserve_each_previous_file_and_allow_retry(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chunk = types.SimpleNamespace(strategy='A', chunkType='header', tokenCount=1,
                                          tdocNumber='R1-1', specNumber='38.211')
            attachments = types.SimpleNamespace(NO_FORM_KEY='noForm', recorded_no_form=lambda _: [],
                split_unidentified=lambda *args: ({'tsg_direct': [], 'folder_attachment': []}, []))
            env = dict(configure_logging=lambda: None, log=Mock(),
                load_phase4_metadata=lambda: ({}, {}), collect_cr_files=lambda: [root / 'synthetic.docx'],
                parse_single_cr=lambda *args, **kwargs: [chunk], cr_attachments=attachments,
                PROJECT_ROOT=root, PHASE4_DIR=root, OUTPUT_DIR=root, _FOLDER_TDOC_RE=None,
                Path=Path, asdict=vars, _harden_per_cr=lambda rows: rows,
                docx_text=types.SimpleNamespace(strict_parts_read=lambda: 0),
                write_json_atomic=atomic.write_json_atomic)
            main = extract(HERE / 'cr-parser/01_parse_cr_chunks.py', {'main'}, env)['main']
            self.assertEqual(main(), 0)
            for target in (root / 'ran1_cr_chunks.json', root / 'parse_stats.json'):
                for operation in ('fsync', 'replace'):
                    for error in (OSError('write failed'), KeyboardInterrupt()):
                        previous = target.read_bytes()
                        siblings = set(root.iterdir())
                        def write(path, value):
                            if path == target:
                                with patch.object(atomic.os, operation, side_effect=error):
                                    return atomic.write_json_atomic(path, value)
                            return atomic.write_json_atomic(path, value)
                        env['write_json_atomic'] = write
                        with self.subTest(target=target.name, operation=operation, error=type(error).__name__), \
                                self.assertRaises(type(error)):
                            main()
                        self.assertEqual(target.read_bytes(), previous)
                        self.assertEqual(set(root.iterdir()), siblings)
                        env['write_json_atomic'] = atomic.write_json_atomic
                        self.assertEqual(main(), 0)
                        self.assertTrue(json.loads(target.read_text()))

    def test_partial_cr_parse_preserves_previous_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / f"{WG.lower()}_cr_chunks.json"
            output.write_text("previous generation")
            chunk = types.SimpleNamespace(strategy="A", chunkType="header", tokenCount=1,
                                          tdocNumber="R1-1", specNumber="38.211")
            def parse(path, *args, **kwargs):
                if path.name == "bad.docx":
                    raise ValueError("synthetic damaged CR")
                return [chunk]
            attachments = types.SimpleNamespace(
                NO_FORM_KEY="noForm", recorded_no_form=lambda path: [],
                split_unidentified=lambda *args: ({"tsg_direct": [], "folder_attachment": []}, []))
            env = dict(log=logging.getLogger("synthetic-cr"), configure_logging=lambda: None,
                       load_phase4_metadata=lambda: ({}, {}),
                       collect_cr_files=lambda: [root / "good.docx", root / "bad.docx"],
                       parse_single_cr=parse, cr_attachments=attachments, PROJECT_ROOT=root,
                       PHASE4_DIR=root, OUTPUT_DIR=root, _FOLDER_TDOC_RE=None, Path=Path,
                       argparse=argparse, time=time, asdict=lambda chunk: vars(chunk))
            if WG == 'RAN4':
                env['collect_cr_files'] = lambda *args: ([root / 'good.docx', root / 'bad.docx'], {})
                env['identity'] = lambda: types.SimpleNamespace(resolve=lambda path: ('38.211', 'CR0001', 'R1-1'))
            main = extract(HERE / "cr-parser/01_parse_cr_chunks.py", {"main"}, env)["main"]
            with patch.object(sys, "argv", ["parse", "--sequential"]), self.assertLogs("synthetic-cr", level="ERROR"):
                self.assertEqual(main(), 1)
            self.assertEqual(output.read_text(), "previous generation")
            self.assertEqual(list(root.iterdir()), [output])

    def test_unlabelled_checks_do_not_report_relevance_success(self):
        evaluate = extract(HERE / "validation/01_validate_search.py", {"evaluate_cq"},
                           dict(math=math))["evaluate_cq"]
        for mode in ("noise_check", "strategy_a_check", "contains_any"):
            with self.subTest(mode=mode):
                row = dict(tdocNumber="R1-1", chunkType="header", score=.8)
                self.assertEqual(evaluate({"match_mode": mode}, [row])["status"], "UNVERIFIED_LABELS")
        self.assertEqual(evaluate({"match_mode": "filter_only"}, [])["status"], "FAIL")

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 header/body score comparison admission')
    def test_score_comparison_requires_both_result_types(self):
        evaluate = extract(HERE / 'validation/01_validate_search.py', {'evaluate_cq'},
                           dict(math=math))['evaluate_cq']
        header = dict(chunkType='header', score=.8)
        body = dict(chunkType='body', score=.4)
        for mode in ('header_higher', 'body_higher'):
            for rows in ([], [header], [body]):
                with self.subTest(mode=mode, rows=rows):
                    self.assertEqual(evaluate({'match_mode': mode}, rows)['status'], 'FAIL')
        self.assertEqual(evaluate({'match_mode': 'header_higher'}, [header, body])['status'], 'PASS')
        self.assertEqual(evaluate({'match_mode': 'body_higher'}, [header, body])['status'], 'WARN')

    def test_failed_validation_propagates_to_exit_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cq_path = root / "cqs.json"
            cq_path.write_text(json.dumps({"cqs": [dict(cq_id="test", category="test", query="synthetic")]}))
            config = types.SimpleNamespace(cq_path=cq_path, chunks_path=cq_path, skip_kg=True)
            for status, parsing_status, expected in (("PASS", "OK", 0), ("FAIL", "OK", 1),
                                                      ("WARN", "OK", 1), ("PASS", "FAIL", 1)):
                client = types.SimpleNamespace(get_collection_count=lambda: 1, search=lambda **kw: [], qdrant=Mock())
                load_chunks = functools.lru_cache(maxsize=None)(lambda path: [{}])
                env = dict(Config=object, json=json, sys=sys, load_slim_chunks=load_chunks, _GOLD_CACHE={},
                           validate_parsing=lambda path: {"status": parsing_status},
                           validate_parsing_from_chunks=lambda chunks: {"status": parsing_status},
                           SearchClient=lambda cfg: client, evaluate_cq=lambda *args: {"status": status},
                           save_results=lambda *args: None)
                main = extract(HERE / "validation/01_validate_search.py", {"run_validation", "_run_with_client"}, env)["run_validation"]
                with self.subTest(status=status, parsing=parsing_status), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(config), expected)

    def reentrant_validator(self, wg, root, generation):
        """실제 파싱·CQ 실행·저장은 유지하고 DB 검색과 gold 조회만 대역으로 둔다."""
        from datetime import datetime
        with patch.object(sys, 'path', [str(ROOT / 'scripts/common'),
                str(ROOT / 'scripts/tsg/RAN/formal/common'), *sys.path]):
            import json_stream
            from common.atomic_io import write_json_atomic
        config = types.SimpleNamespace(cq_path=root / 'questions.json',
            chunks_path=root / 'chunks.json', skip_kg=True,
            collection_name=wg.lower() + '_cr_chunks', output_path=root / 'results/report.json')
        questions = [dict(cq_id=f'S-{index}', category='synthetic', query='synthetic',
                          match_mode='criteria_gold') for index in (1, 2)]
        config.cq_path.write_text(json.dumps({'cqs': questions, 'questions': questions}))
        builds = []

        def build(actual_wg, collection):
            self.assertEqual(actual_wg, wg)
            self.assertEqual(collection, config.collection_name)
            builds.append(generation['value'])
            return {'generation': generation['value']}

        class Client:
            def __init__(self, config):
                self.config = config
                self.qdrant = Mock()

            def get_collection_count(self):
                return generation['value']

        env = dict(Config=object, SearchClient=Client, Path=Path, json=json, sys=sys,
            functools=functools, datetime=datetime, _TEXT_KEYS=('text', 'content'),
            _DEC=json.JSONDecoder(), _GOLD_CACHE={}, json_stream=json_stream,
            iter_array=json_stream.iter_array, write_json_atomic=write_json_atomic,
            cr_cq_gold=types.SimpleNamespace(build=build),
            cr_tdoc_ranking=types.SimpleNamespace(evaluate_with_gold=lambda client, cq, gold:
                dict(status='PASS', goldGeneration=gold['generation'])))
        source = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-8/validation/01_validate_search.py'
        extract(source, {'iter_chunks', 'load_slim_chunks', 'validate_parsing',
            'validate_parsing_from_chunks', 'evaluate_criteria_gold', 'run_validation',
            '_run_with_client', 'save_results'}, env, preserve_decorators=True)
        return config, env, builds

    def test_five_wg_validation_rereads_replaced_chunk_file_each_run(self):
        """동일 경로를 갱신한 두 번째 실행이 새 청크의 실제 개수를 기록해야 한다."""
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                generation = {'value': 1}
                config, env, _ = self.reentrant_validator(wg, Path(temp), generation)
                for number in (1, 2):
                    generation['value'] = number
                    rows = [dict(chunkId=f'chunk-{index}', tdocNumber=f'{wg}-{index}',
                        specNumber='38.211', crNumber='1', text='Synthetic changed clause',
                        content='Synthetic changed clause', chunkType='body', strategy='B',
                        tokenCount=5) for index in range(number)]
                    config.chunks_path.write_text(json.dumps({'chunks': rows}))
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(env['run_validation'](config), 0)
                    result = json.loads(config.output_path.read_text())
                    self.assertEqual(result['parsingValidation']['total_chunks'], number)

    def test_five_wg_validation_rebuilds_gold_once_per_run(self):
        """같은 실행의 CQ 두 개는 gold를 공유하고 다음 실행은 새 gold를 조회한다."""
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp:
                generation = {'value': 1}
                config, env, builds = self.reentrant_validator(wg, Path(temp), generation)
                config.chunks_path.write_text(json.dumps({'chunks': [dict(chunkId='chunk',
                    tdocNumber=f'{wg}-1', specNumber='38.211', crNumber='1', text='Synthetic body',
                    content='Synthetic body', chunkType='body', strategy='B', tokenCount=3)]}))
                for number in (1, 2):
                    generation['value'] = number
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(env['run_validation'](config), 0)
                    result = json.loads(config.output_path.read_text())
                    self.assertEqual([r['evaluation']['goldGeneration']
                                      for r in result['searchResults']], [number, number])
                    self.assertEqual(builds, list(range(1, number + 1)))

    def test_five_wg_validation_report_preserves_previous_on_storage_failure(self):
        """실제 보고서 저장 함수의 실패·중단과 정상 재시도를 WG별로 검사한다."""
        from datetime import datetime
        with patch.object(sys, 'path', [str(ROOT / 'scripts/common'), *sys.path]):
            import common.atomic_io as atomic
        parsing = {'status': 'OK', 'total_chunks': 1}
        searches = [{'evaluation': {'status': 'PASS'}}, {'evaluation': {'status': 'FAIL'}}]
        kg = [{'status': 'WARN'}]
        questions = [{'cq_id': 'first'}, {'cq_id': 'second'}]
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with tempfile.TemporaryDirectory() as temp:
                target = Path(temp) / 'report.json'
                config = types.SimpleNamespace(output_path=target,
                    collection_name=wg.lower() + '_cr_chunks')
                source = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-8/validation/01_validate_search.py'
                env = dict(Config=object, json=json, datetime=datetime,
                           write_json_atomic=atomic.write_json_atomic)
                save = extract(source, {'save_results'}, env)['save_results']
                for operation in ('fsync', 'replace'):
                    for error in (OSError('synthetic report write failure'), KeyboardInterrupt()):
                        with self.subTest(wg=wg, operation=operation, error=type(error).__name__):
                            target.write_bytes(b'previous validation report\n')
                            target.chmod(0o640)
                            siblings = set(target.parent.iterdir())
                            with patch.object(atomic.os, operation, side_effect=error), \
                                    contextlib.redirect_stdout(io.StringIO()), \
                                    self.assertRaises(type(error)) as caught:
                                save(config, parsing, searches, kg, questions)
                            self.assertIs(caught.exception, error)
                            self.assertEqual(target.read_bytes(), b'previous validation report\n')
                            self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                            self.assertEqual(set(target.parent.iterdir()), siblings)
                            with contextlib.redirect_stdout(io.StringIO()):
                                save(config, parsing, searches, kg, questions)
                            report = json.loads(target.read_text())
                            self.assertEqual(report['parsingValidation'], parsing)
                            self.assertEqual(report['searchResults'], searches)
                            self.assertEqual(report['kgResults'], kg)
                            self.assertEqual(report['metadata']['collection'], config.collection_name)
                            self.assertEqual(report['metadata']['totalCQs'], 2)
                            self.assertEqual(report['metadata']['passCount'], 1)
                            self.assertEqual(report['metadata']['failCount'], 1)
                            self.assertEqual(report['metadata']['kgChecks'], {'total': 1, 'WARN': 1})
                            self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                            self.assertEqual(set(target.parent.iterdir()), siblings)

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 CR validator owned client contract')
    def test_validator_closes_on_count_query_and_report_failures(self):
        sys.path.insert(0, str(ROOT / 'scripts/common'))
        import common.atomic_io as atomic
        from datetime import datetime
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cq_path = root / 'questions.json'
            cq_path.write_text(json.dumps({'cqs': [dict(cq_id='synthetic', category='synthetic',
                                                       query='synthetic')]}))
            config = types.SimpleNamespace(cq_path=cq_path, chunks_path=cq_path, skip_kg=True,
                                           output_path=root / 'nested/report.json', collection_name='synthetic')
            client = Mock()
            client.get_collection_count.return_value = 1
            client.search.return_value = []
            load_chunks = functools.lru_cache(maxsize=None)(lambda path: [{}])
            env = dict(Config=object, SearchClient=lambda _: client, json=json, sys=sys, datetime=datetime,
                load_slim_chunks=load_chunks, _GOLD_CACHE={}, validate_parsing=lambda _: dict(status='OK'),
                evaluate_cq=lambda *args: dict(status='PASS'), write_json_atomic=atomic.write_json_atomic)
            main = extract(HERE / 'validation/01_validate_search.py',
                           {'run_validation', '_run_with_client', 'save_results'}, env)['run_validation']
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(config), 0)
                client.qdrant.close.assert_called_once_with()
                for operation in ('fsync', 'replace'):
                    for error in (OSError('write failed'), KeyboardInterrupt()):
                        previous = config.output_path.read_bytes()
                        client.reset_mock()
                        with patch.object(atomic.os, operation, side_effect=error), self.assertRaises(type(error)):
                            main(config)
                        client.qdrant.close.assert_called_once_with()
                        self.assertEqual(config.output_path.read_bytes(), previous)
                        self.assertEqual(list(config.output_path.parent.iterdir()), [config.output_path])
                        self.assertEqual(main(config), 0)
                for stage in ('count', 'query'):
                    for error in (OSError('service failed'), KeyboardInterrupt()):
                        client.reset_mock()
                        target = client.get_collection_count if stage == 'count' else client.search
                        target.side_effect = error
                        if stage == 'count' and isinstance(error, OSError):
                            self.assertEqual(main(config), 1)
                        else:
                            client.qdrant.close.side_effect = RuntimeError('close failed')
                            with self.assertRaises(type(error)) as caught:
                                main(config)
                            self.assertIs(caught.exception, error)
                        client.qdrant.close.assert_called_once_with()
                        target.side_effect = None
                        client.qdrant.close.side_effect = None

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 KG validator owned vector client contract')
    def test_kg_vector_client_closes_on_success_error_and_interrupt(self):
        import qdrant_client
        config = types.SimpleNamespace(qdrant_host='synthetic', qdrant_port=0)
        env = dict(Config=object, sys=sys,
            axis=types.SimpleNamespace(bolt_uri=lambda _: 'synthetic'),
            credentials=types.SimpleNamespace(neo4j_auth=lambda: ('synthetic', 'synthetic')))
        validate = extract(HERE / 'validation/01_validate_search.py', {'validate_kg_links'}, env)['validate_kg_links']
        graph = types.SimpleNamespace(GraphDatabase=types.SimpleNamespace(driver=Mock(side_effect=OSError('offline'))))
        for error in (None, OSError('query failed'), KeyboardInterrupt()):
            client = Mock()
            client.scroll.return_value = ([], None)
            if error is not None:
                client.scroll.side_effect = error
            if isinstance(error, KeyboardInterrupt):
                client.close.side_effect = RuntimeError('close failed')
            with self.subTest(error=type(error).__name__), patch.dict(sys.modules, {'neo4j': graph}), \
                    patch.object(qdrant_client, 'QdrantClient', return_value=client), \
                    contextlib.redirect_stdout(io.StringIO()):
                if isinstance(error, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt) as caught:
                        validate([], config)
                    self.assertIs(caught.exception, error)
                else:
                    self.assertEqual(len(validate([], config)), 5)
                client.close.assert_called_once_with()

    def loader(self, path, load_chunks, manager=None):
        config = types.SimpleNamespace(chunks_path=path, collection_name="synthetic", batch_size=1,
                                       embedding_model="synthetic", embedding_dim=1,
                                       encoder=types.SimpleNamespace(provider="local"))
        env = dict(Config=object, hashlib=hashlib, time=time,
                   CHUNK_TYPES={"header": ("header",), "body": ("body", "body_section")},
                   load_chunks=load_chunks, EmbeddingClient=lambda cfg: object(),
                   QdrantManager=lambda cfg: manager,
                   process_batch=lambda client, texts, chunks: ([types.SimpleNamespace(id=1)], 0))
        functions = extract(HERE / "qdrant/01_load_qdrant.py",
                            {"generate_point_id", "load_to_qdrant"}, env)
        return config, functions["load_to_qdrant"]

    def test_duplicate_or_blank_identity_fails_before_client_initialization(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "chunks.json"
            path.touch()
            for ids in (["x", "x"], [" "]):
                config, load = self.loader(path, lambda *args: iter([
                    dict(chunkId=identity, chunkType="body", text="synthetic") for identity in ids]))
                with self.subTest(ids=ids), contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(ValueError):
                        load(config)

    def test_changed_input_count_abandons_before_pruning(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "chunks.json"
            path.touch()
            rows = [dict(chunkId="first", chunkType="body", text="synthetic"),
                    dict(chunkId="second", chunkType="body", text="synthetic")]
            reads = iter([rows, rows[:1]])
            class Manager:
                def __init__(self):
                    self.upserted, self.abandoned, self.finished = set(), False, False
                def create_collection(self, **kwargs):
                    pass
                def upsert_points(self, points):
                    self.upserted.update(point.id for point in points)
                def abandon_replace(self):
                    self.abandoned = True
                def finish_replace(self):
                    self.finished = True
                    return 0
                def get_collection_info(self):
                    return {"points_count": 1}
            manager = Manager()
            config, load = self.loader(path, lambda *args: iter(next(reads)), manager)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(load(config, recreate=True))
            self.assertTrue(manager.abandoned)
            self.assertFalse(manager.finished)

    def test_ran1_blank_default_stops_before_clients(self):
        if WG != 'RAN1':
            self.skipTest('RAN1 loader contract')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'chunks.json'
            path.touch()
            for recreate in (False, True):
                config, load = self.loader(path, lambda *args: iter([
                    dict(chunkId='blank', chunkType='body', text=' \n ')]))
                load.__globals__['EmbeddingClient'] = Mock(side_effect=AssertionError('opened model'))
                load.__globals__['QdrantManager'] = Mock(side_effect=AssertionError('opened client'))
                with self.subTest(recreate=recreate), contextlib.redirect_stdout(io.StringIO()):
                    self.assertFalse(load(config, recreate=recreate))
                load.__globals__['EmbeddingClient'].assert_not_called()
                load.__globals__['QdrantManager'].assert_not_called()

    def test_ran1_loader_closes_owned_client_and_preserves_original_error(self):
        if WG != 'RAN1':
            self.skipTest('RAN1 loader contract')
        # Block connection creation before evaluating the actual source. Models and
        # Qdrant transport are doubles; the decorator, manager constructor/close,
        # abandonment, batching and loader body execute from the current file.
        with patch('socket.socket.connect', side_effect=AssertionError('network blocked')), \
                patch('socket.create_connection', side_effect=AssertionError('network blocked')), \
                tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'chunks.json'
            path.touch()
            rows = [dict(chunkId=str(i), chunkType='body', text='synthetic') for i in range(2)]
            for case in ('normal', 'embed_error', 'interrupt', 'info_error',
                         'close_error', 'embed_and_close_error'):
                events, clients = [], []
                original = KeyboardInterrupt('stop') if case == 'interrupt' else RuntimeError('embed')
                close_error = RuntimeError('close')
                fail_embedding = [case in ('embed_error', 'interrupt', 'embed_and_close_error')]

                class Client:
                    def __init__(self, **kwargs):
                        self.closed = 0
                        clients.append(self)
                    def close(self):
                        self.closed += 1
                        events.append('close')
                        if case in ('close_error', 'embed_and_close_error'):
                            raise close_error
                    def delete_collection(self, name):
                        events.append(('delete', name))

                class Encoder:
                    def __init__(self, config):
                        self.calls = 0
                    def embed_texts(self, texts):
                        self.calls += 1
                        if self.calls == 2 and fail_embedding[0]:
                            fail_embedding[0] = False
                            raise original
                        return [[1.0] for _ in texts]

                env = dict(Config=object, hashlib=hashlib, time=time, sys=sys,
                           functools=functools, _STAGING_OPEN=[], QdrantClient=Client,
                           QDRANT_TIMEOUT=1, PointStruct=types.SimpleNamespace,
                           load_chunks=lambda *args: iter(rows), EmbeddingClient=Encoder,
                           qdrant_generation=types.SimpleNamespace(STAGING='staging'),
                           _with_retry=lambda fn, *args, **kwargs: fn(*args, **kwargs))
                extract(HERE / 'qdrant/01_load_qdrant.py',
                        {'_abandon_staging_on_error', 'QdrantManager', 'generate_point_id',
                         'process_batch', 'load_to_qdrant'}, env, preserve_decorators=True)
                actual_manager = env['QdrantManager']

                class Manager(actual_manager):
                    def create_collection(self, **kwargs):
                        self.mode, self.name = 'staging', 'synthetic__replace_staging'
                    def upsert_points(self, points):
                        self.upserted.update(point.id for point in points)
                    def finish_replace(self):
                        events.append('finish')
                        self.promoting = True
                        return len(self.upserted)
                    def get_collection_info(self):
                        if case == 'info_error':
                            raise RuntimeError('lookup')
                        return {'points_count': len(self.upserted)}

                env['QdrantManager'] = Manager
                config = types.SimpleNamespace(chunks_path=path, collection_name='synthetic',
                                               batch_size=1, embedding_model='synthetic', embedding_dim=1,
                                               qdrant_host='blocked', qdrant_port=1,
                                               encoder=types.SimpleNamespace(provider='local'))
                load = env['load_to_qdrant']
                with self.subTest(case=case), contextlib.redirect_stdout(io.StringIO()):
                    if case in ('embed_error', 'interrupt', 'embed_and_close_error', 'close_error'):
                        with self.assertRaises(BaseException) as caught:
                            load(config, recreate=True)
                        self.assertIs(caught.exception, close_error if case == 'close_error' else original)
                    else:
                        self.assertEqual(load(config, recreate=True), case == 'normal')
                    self.assertEqual(clients[0].closed, 1)
                    self.assertEqual(env['_STAGING_OPEN'], [])
                    if case in ('embed_error', 'interrupt', 'embed_and_close_error'):
                        self.assertIn(('delete', 'synthetic__replace_staging'), events)
                        self.assertNotIn('finish', events)
                    # Retry using the same module state and a fresh owned client.
                    if case in ('normal', 'embed_error', 'interrupt'):
                        self.assertTrue(load(config, recreate=True))
                        self.assertEqual(clients[-1].closed, 1)
                        self.assertEqual(env['_STAGING_OPEN'], [])


if __name__ == "__main__":
    unittest.main()
