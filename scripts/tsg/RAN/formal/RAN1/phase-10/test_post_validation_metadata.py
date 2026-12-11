#!/usr/bin/env python3
"""Meeting post-validation checks every stored chunk's identity."""
import ast
from dataclasses import dataclass, field
import io
import importlib.util
import logging
from pathlib import Path
import socket
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parent / 'validation/post_validate.py'
_SCROLL_SPEC = importlib.util.spec_from_file_location(
    'synthetic_post_validation_qdrant_generation',
    SOURCE.parents[6] / 'common/common/qdrant_generation.py')
_SCROLL_MODULE = importlib.util.module_from_spec(_SCROLL_SPEC)
_SCROLL_SPEC.loader.exec_module(_SCROLL_MODULE)
CHECK_SCROLL_PROGRESS = _SCROLL_MODULE.check_scroll_progress


class PostValidationMetadata(unittest.TestCase):
    source = SOURCE

    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)
        ns = dict(dataclass=dataclass, field=field, PipelineConfig=object, Path=Path,
                  logger=logging.getLogger('synthetic-post-validation'),
                  check_scroll_progress=CHECK_SCROLL_PROGRESS,
                  Filter=lambda **kw: kw, FieldCondition=lambda **kw: kw, MatchAny=lambda **kw: kw)
        nodes = [n for n in ast.parse(self.source.read_text(encoding='utf-8')).body
                 if isinstance(n, ast.ClassDef) and n.name in {'CQResult', 'ValidationReport', 'PostValidator'}]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(self.source), 'exec'), ns)
        self.validator = ns['PostValidator'](types.SimpleNamespace(qdrant_tdoc_collection='synthetic'), 'RAN1#1')
        self.validator._vdb_meeting_names = lambda: ['RAN1#1']
        self.client = Mock()
        self.validator._get_qdrant = lambda: self.client
        self.result_class = ns['CQResult']

    def points(self, payloads):
        return [types.SimpleNamespace(payload=payload) for payload in payloads]

    def test_missing_or_invalid_chunk_identity_fails(self):
        for value in [None, '', '  ', True, 42]:
            with self.subTest(value=value):
                self.client.scroll.return_value = (self.points([{'chunkId': value}]), None)
                self.assertFalse(self.validator._cq_v4().passed)

    def test_duplicates_across_pages_fail(self):
        self.client.scroll.side_effect = [(self.points([{'chunkId': 'same'}]), 'next'),
                                          (self.points([{'chunkId': 'same'}]), None)]
        self.assertFalse(self.validator._cq_v4().passed)

    def test_valid_identities_and_metadata_pass(self):
        self.client.scroll.return_value = (self.points([{'chunkId': 'one', 'tdocNumber': 'R1-1',
                                                         'meetingId': 'RAN1#1'}]), None)
        self.assertTrue(self.validator._cq_v4().passed)
        self.assertTrue(self.validator._cq_v2().passed)

    def test_ran4_ran5_chunk_identity_boundaries_and_retry(self):
        for wg in ('RAN4', 'RAN5'):
            source = SOURCE.parents[3] / wg / 'phase-10/validation/post_validate.py'
            tree = ast.parse(source.read_text(encoding='utf-8'))
            cls = next(node for node in tree.body
                       if isinstance(node, ast.ClassDef) and node.name == 'PostValidator')
            method = next(node for node in cls.body
                          if isinstance(node, ast.FunctionDef) and node.name == '_cq_v4')
            ns = dict(CQResult=self.result_class, check_scroll_progress=CHECK_SCROLL_PROGRESS,
                      Filter=lambda **kw: kw,
                      FieldCondition=lambda **kw: kw, MatchAny=lambda **kw: kw)
            exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), ns)
            client = Mock()
            validator = types.SimpleNamespace(
                _config=types.SimpleNamespace(qdrant_tdoc_collection='synthetic'),
                _get_qdrant=lambda: client, _vdb_meeting_names=lambda: ['synthetic-meeting'])
            def check(pages, passed):
                client.scroll.side_effect = pages
                self.assertEqual(ns['_cq_v4'](validator).passed, passed)
            for invalid in (None, '', '  ', True, 42, [], {}):
                with self.subTest(wg=wg, invalid=repr(invalid)):
                    check([(self.points([{'chunkId': invalid}]), None)], False)
            for payload in ({}, None):
                with self.subTest(wg=wg, missing=repr(payload)):
                    check([(self.points([payload]), None)], False)
            with self.subTest(wg=wg, case='duplicate-across-pages'):
                check([(self.points([{'chunkId': 'same'}]), 'next'),
                       (self.points([{'chunkId': 'same'}]), None)], False)
            with self.subTest(wg=wg, case='valid-after-empty-page'):
                check([([], 'next'), (self.points([{'chunkId': 'one'}, {'chunkId': 'two'}]), None)], True)
            with self.subTest(wg=wg, case='query-failure'):
                check([OSError('synthetic scroll failure')], False)
            for _ in range(2):
                with self.subTest(wg=wg, case='retry'):
                    check([(self.points([{'chunkId': 'valid'}]), None)], True)

    def test_nonstring_or_blank_metadata_fails_and_recovers(self):
        for key in ('tdocNumber', 'meetingId'):
            for invalid in (None, '', '  ', True, 42):
                with self.subTest(key=key, invalid=invalid):
                    payload = {'chunkId': 'one', 'tdocNumber': 'R1-1', 'meetingId': 'RAN1#1'}
                    payload[key] = invalid
                    self.client.scroll.return_value = (self.points([payload]), None)
                    self.assertFalse(self.validator._cq_v2().passed)
                    payload[key] = 'R1-1' if key == 'tdocNumber' else 'RAN1#1'
                    for _ in range(2):
                        self.assertTrue(self.validator._cq_v2().passed)

    def test_close_attempts_both_clients_on_error_and_interrupt(self):
        for point in ('driver', 'qdrant'):
            for error in (OSError('close failed'), KeyboardInterrupt()):
                with self.subTest(point=point, error=type(error).__name__):
                    driver, client = Mock(), Mock()
                    (driver if point == 'driver' else client).close.side_effect = error
                    self.validator._driver, self.validator._qdrant = driver, client
                    with self.assertRaises(type(error)):
                        self.validator.close()
                    self.assertIsNone(self.validator._driver)
                    self.assertIsNone(self.validator._qdrant)
                    driver.close.assert_called_once_with()
                    client.close.assert_called_once_with()
                    self.validator.close()
                    driver.close.assert_called_once_with()
                    client.close.assert_called_once_with()

    def test_run_all_attempts_cleanup_on_error_interrupt_and_repeated_calls(self):
        result = self.result_class('fixture', 'synthetic boundary', True)
        for point in ('kg', 'vdb'):
            for error in (OSError('query failed'), KeyboardInterrupt()):
                with self.subTest(point=point, error=type(error).__name__):
                    self.validator.run_kg_validation = Mock(return_value=[result])
                    self.validator.run_vdb_validation = Mock(return_value=[result])
                    method = self.validator.run_kg_validation if point == 'kg' else self.validator.run_vdb_validation
                    method.side_effect = error
                    driver, client = Mock(), Mock()
                    self.validator._driver, self.validator._qdrant = driver, client
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            self.validator.run_all()
                    else:
                        report = self.validator.run_all()
                        self.assertFalse(report.all_passed)
                        self.assertEqual(report.fail_count, 1)
                    driver.close.assert_called_once_with()
                    client.close.assert_called_once_with()
                    self.validator.close()
                    driver.close.assert_called_once_with()
                    client.close.assert_called_once_with()
                    method.side_effect = None
                    for _ in range(2):
                        self.assertTrue(self.validator.run_all().all_passed)

    def test_actual_all_predicates_dispatch_with_synthetic_query_rows(self):
        def cypher(query, **parameters):
            self.assertEqual(parameters, {'mid': 'RAN1#1'})
            if 'AS companies' in query:
                return [dict(companies=1, contacts=0, workItems=0, agendaItems=0, releases=0, specs=0)]
            if 'AS summaries' in query:
                return [dict(summaries=0, sessionNotes=0)]
            if 'AS figures' in query:
                return [dict(figures=0, tables=0, charts=0)]
            if 'AS candidates' in query:
                return [dict(candidates=1, linked=1, unlinked=0)]
            if 'WHERE cnt > 1' in query:
                return []
            if 'AS tdocNumbers' in query:
                return [dict(tdocNumbers=['R1-1'])]
            return [dict(cnt=1, status='complete')]
        self.validator._cypher = cypher
        self.client.count.return_value = types.SimpleNamespace(count=1)
        self.client.scroll.return_value = (self.points([dict(chunkId='one', tdocNumber='R1-1', meetingId='RAN1#1')]), None)
        for _ in range(2):
            report = self.validator.run_all()
            self.assertEqual(len(report.results), 13)
            self.assertEqual(len({r.cq_id for r in report.results}), 13)
            self.assertTrue(report.all_passed, report.summary())


class FiveWGPostValidationScrollProgress(unittest.TestCase):
    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def _validator(self, wg):
        source = SOURCE.parents[3] / wg / 'phase-10/validation/post_validate.py'
        nodes = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
                 if isinstance(node, ast.ClassDef)
                 and node.name in {'CQResult', 'ValidationReport', 'PostValidator'}]
        ns = dict(dataclass=dataclass, field=field, PipelineConfig=object, Path=Path,
                  logger=logging.getLogger('synthetic-post-validation-scroll'),
                  check_scroll_progress=CHECK_SCROLL_PROGRESS,
                  Filter=lambda **kw: kw, FieldCondition=lambda **kw: kw, MatchAny=lambda **kw: kw)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), ns)
        meeting = f'{wg}#1'
        tdoc = f'R{wg[-1]}-100001'
        client = Mock()
        validator = ns['PostValidator'](types.SimpleNamespace(qdrant_tdoc_collection='synthetic'), meeting)
        validator._get_qdrant = lambda: client
        validator._vdb_meeting_names = lambda: [meeting]
        validator._cypher = Mock(return_value=[{'tdocNumbers': [tdoc]}])
        validator._explain_kg_only = Mock(return_value=({}, [], ''))
        point = types.SimpleNamespace(payload={'chunkId': 'synthetic-chunk',
                                              'tdocNumber': tdoc, 'meetingId': meeting})
        return validator, client, point

    def _pages(self, client, pages):
        position = 0

        def scroll(**kwargs):
            nonlocal position
            if position >= len(pages):
                raise AssertionError('bounded fake source exhausted')
            page = pages[position]
            position += 1
            return page

        client.scroll.reset_mock(side_effect=True)
        client.scroll.side_effect = scroll

    def test_all_workgroups_reject_repeated_and_cyclic_offsets(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for method in ('_cq_v2', '_cq_v3', '_cq_v4'):
                for offsets in (('A', 'A'), ('A', 'B', 'A')):
                    with self.subTest(wg=wg, method=method, offsets=offsets):
                        validator, client, _ = self._validator(wg)
                        self._pages(client, [([], offset) for offset in offsets])
                        result = getattr(validator, method)()
                        self.assertFalse(result.passed)
                        self.assertIn('continuation offset이 반복되었습니다', result.detail)
                        self.assertNotIn('bounded fake source exhausted', result.detail)
                        self.assertEqual(client.scroll.call_count, len(offsets))

    def test_all_workgroups_accept_empty_middle_page_terminal_and_repeated_calls(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for method in ('_cq_v2', '_cq_v3', '_cq_v4'):
                validator, client, point = self._validator(wg)
                for attempt in range(2):
                    with self.subTest(wg=wg, method=method, attempt=attempt):
                        self._pages(client, [([], 'A'), ([], 'B'), ([point], None)])
                        result = getattr(validator, method)()
                        self.assertTrue(result.passed, result.detail)
                        self.assertEqual(client.scroll.call_count, 3)
                        self.assertEqual([call.kwargs['offset'] for call in client.scroll.call_args_list],
                                         [None, 'A', 'B'])
                        for call in client.scroll.call_args_list:
                            self.assertEqual(call.kwargs['collection_name'], 'synthetic')
                            self.assertEqual(call.kwargs['scroll_filter'],
                                             {'must': [{'key': 'meetingId', 'match': {'any': [f'{wg}#1']}}]})

    def test_all_workgroups_recover_after_repeated_offset_failure(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for method in ('_cq_v2', '_cq_v3', '_cq_v4'):
                with self.subTest(wg=wg, method=method):
                    validator, client, point = self._validator(wg)
                    self._pages(client, [([], 'A'), ([], 'A')])
                    failed = getattr(validator, method)()
                    self.assertFalse(failed.passed)
                    self.assertIn('continuation offset이 반복되었습니다', failed.detail)
                    self.assertEqual(client.scroll.call_count, 2)
                    self._pages(client, [([], 'A'), ([point], None)])
                    result = getattr(validator, method)()
                    self.assertTrue(result.passed, result.detail)
                    self.assertEqual(client.scroll.call_count, 2)


class RAN3PostValidationMetadata(PostValidationMetadata):
    source = SOURCE.parents[3] / 'RAN3/phase-10/validation/post_validate.py'

    def test_unreadable_classification_uses_bounded_reads(self):
        magic = bytes.fromhex('d0cf11e0a1b11ae1')

        class BoundedStream(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or size > io.DEFAULT_BUFFER_SIZE:
                    raise AssertionError(f'unbounded document read: {size}')
                return super().read(size)

        marker = 'EncryptedPackage'.encode('utf-16-le')
        cases = [
            (b'', '읽기불가(0바이트)'),
            (magic + b'x' * (io.DEFAULT_BUFFER_SIZE * 2), '미변환(.docx 이름의 Word 97-2003)'),
            (magic + marker, '읽기불가(IRM 암호화)'),
            (magic + b'x' * (512 + io.DEFAULT_BUFFER_SIZE - len(magic) - 1) + marker,
             '읽기불가(IRM 암호화)'),
            (b'NASCA DRM FILE', '읽기불가(DRM 래퍼)'),
            (b'%TSD-wrapper', '읽기불가(DRM 래퍼)'),
            (b'plain invalid file', '읽기불가(ZIP 아님)'),
        ]
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            source = SOURCE.parents[3] / wg / 'phase-10/validation/post_validate.py'
            node = next(n for n in ast.parse(source.read_text(encoding='utf-8')).body
                        if isinstance(n, ast.FunctionDef) and n.name == '_unreadable_verdict')
            ns = dict(Path=Path, _OLE_MAGIC=magic, io=io)
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
            for body, expected in cases:
                with self.subTest(wg=wg, expected=expected, size=len(body)), \
                     patch('zipfile.is_zipfile', return_value=False), \
                     patch.object(Path, 'read_bytes', side_effect=AssertionError('whole-file read')), \
                     patch.object(Path, 'open', side_effect=lambda *a, **kw: BoundedStream(body)):
                    self.assertEqual(ns['_unreadable_verdict'](Path('synthetic.docx')), expected)
            with self.subTest(wg=wg, case='zip-does-not-read-body'), \
                 patch('zipfile.is_zipfile', return_value=True), \
                 patch.object(Path, 'read_bytes', side_effect=AssertionError('whole-file read')) as read, \
                 patch.object(Path, 'open', side_effect=AssertionError('unexpected open')) as opened:
                self.assertEqual(ns['_unreadable_verdict'](Path('synthetic.docx')), '')
                read.assert_not_called()
                opened.assert_not_called()
            with self.subTest(wg=wg, case='read-oserror'), \
                 patch('zipfile.is_zipfile', return_value=False), \
                 patch.object(Path, 'read_bytes', side_effect=OSError('synthetic read failure')), \
                 patch.object(Path, 'open', side_effect=OSError('synthetic read failure')):
                self.assertEqual(ns['_unreadable_verdict'](Path('synthetic.docx')), '')


class FiveWGPreCheckCleanup(unittest.TestCase):
    def _assert_probe_cleanup(self, probe):
        from contextlib import nullcontext

        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            source = SOURCE.parents[3] / wg / 'phase-10/validation/pre_check.py'
            nodes = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
                     if (isinstance(node, ast.FunctionDef) and node.name in
                         {'check_neo4j', 'check_qdrant', 'run_pre_check'})
                     or (isinstance(node, ast.ClassDef) and node.name == 'PreCheckResult')]
            cases = ((None, None),
                     (OSError('query fixture failure'), None),
                     (None, OSError('close fixture failure')),
                     (OSError('query fixture failure'), OSError('close fixture failure')),
                     (KeyboardInterrupt('primary fixture interrupt'), OSError('close fixture failure')),
                     (KeyboardInterrupt('primary fixture interrupt'), KeyboardInterrupt('cleanup interrupt')),
                     (SystemExit('primary fixture exit'), OSError('close fixture failure')),
                     (None, KeyboardInterrupt('cleanup interrupt')),
                     (None, SystemExit('cleanup exit')),
                     (OSError('query fixture failure'), KeyboardInterrupt('cleanup interrupt')))
            for body_error, close_error in cases:
                with self.subTest(wg=wg, probe=probe, body=type(body_error).__name__,
                                  close=type(close_error).__name__):
                    session = types.SimpleNamespace(execute_read=Mock(return_value={'n': 1}))
                    driver = types.SimpleNamespace(session=Mock(return_value=nullcontext(session)), close=Mock())
                    client = types.SimpleNamespace(get_collections=Mock(), close=Mock())
                    selected = driver if probe == 'neo4j' else client
                    action = session.execute_read if probe == 'neo4j' else client.get_collections
                    action.side_effect = body_error
                    selected.close.side_effect = close_error
                    graph = types.SimpleNamespace(driver=Mock(return_value=driver))
                    qdrant = Mock(return_value=client)
                    config = types.SimpleNamespace(neo4j_uri='synthetic', neo4j_user='synthetic',
                                                   neo4j_password='synthetic', neo4j_database='synthetic',
                                                   qdrant_host='synthetic', qdrant_port=1)
                    ns = dict(dataclass=dataclass, PipelineConfig=object, GraphDatabase=graph,
                              QdrantClient=qdrant, logger=logging.getLogger('synthetic-precheck'))
                    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), ns)
                    interruption = next((error for error in (body_error, close_error)
                                         if isinstance(error, BaseException)
                                         and not isinstance(error, Exception)), None)
                    if interruption is not None:
                        with self.assertRaises(type(interruption)) as caught:
                            ns['run_pre_check'](config)
                        self.assertIs(caught.exception, interruption)
                        if probe == 'neo4j':
                            qdrant.assert_not_called()
                            client.close.assert_not_called()
                        else:
                            driver.close.assert_called_once_with()
                    else:
                        report = ns['run_pre_check'](config)
                        self.assertEqual(getattr(report, probe + '_ok'),
                                         body_error is None and close_error is None)
                        other_probe = 'qdrant' if probe == 'neo4j' else 'neo4j'
                        self.assertTrue(getattr(report, other_probe + '_ok'))
                        self.assertEqual(report.all_ok, body_error is None and close_error is None)
                        reason = getattr(report, probe + '_error')
                        if close_error is not None:
                            self.assertIn(str(close_error), reason)
                        if body_error is not None:
                            self.assertIn(str(body_error), reason)
                        graph.driver.assert_called_once()
                        qdrant.assert_called_once()
                        driver.close.assert_called_once_with()
                        client.close.assert_called_once_with()
                    selected.close.assert_called_once_with()
                    action.assert_called_once()

    def test_neo4j_cleanup_preserves_probe_result_and_primary_interrupt(self):
        self._assert_probe_cleanup('neo4j')

    def test_qdrant_cleanup_preserves_probe_result_and_primary_interrupt(self):
        self._assert_probe_cleanup('qdrant')


class FiveWGPhase11PreCheckCleanup(unittest.TestCase):
    def setUp(self):
        for target, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(target, name, side_effect=AssertionError('network denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def _load_checks(self, wg):
        source = SOURCE.parents[3] / wg / 'phase-11/validation/pre_check.py'
        nodes = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
                 if (isinstance(node, ast.FunctionDef) and node.name in
                     {'check_v1_connectivity', 'check_v7_ftp_portal'})
                 or (isinstance(node, ast.ClassDef) and node.name == 'CheckResult')]
        ns = dict(dataclass=dataclass, Phase11Config=object)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), ns)
        return ns

    def _assert_probe_cleanup(self, probe, pipeline=None):
        import sys

        cases = ((None, None),
                 (OSError('query fixture failure'), None),
                 (None, OSError('close fixture failure')),
                 (OSError('query fixture failure'), OSError('close fixture failure')),
                 (KeyboardInterrupt('primary fixture interrupt'), OSError('close fixture failure')),
                 (KeyboardInterrupt('primary fixture interrupt'), KeyboardInterrupt('cleanup interrupt')),
                 (SystemExit('primary fixture exit'), OSError('close fixture failure')),
                 (SystemExit('primary fixture exit'), SystemExit('cleanup exit')),
                 (None, KeyboardInterrupt('cleanup interrupt')),
                 (None, SystemExit('cleanup exit')),
                 (OSError('query fixture failure'), KeyboardInterrupt('cleanup interrupt')),
                 (OSError('query fixture failure'), SystemExit('cleanup exit')))
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            ns = self._load_checks(wg)
            for body_error, close_error in cases:
                with self.subTest(wg=wg, probe=probe, pipeline=pipeline,
                                  body=type(body_error).__name__, close=type(close_error).__name__):
                    driver = types.SimpleNamespace(verify_connectivity=Mock(), close=Mock())
                    client = types.SimpleNamespace(get_collections=Mock(), close=Mock())
                    scanner = types.SimpleNamespace(check_connectivity=Mock(return_value=True), close=Mock())
                    downloader = types.SimpleNamespace(
                        check_tsg_ftp_connectivity=Mock(return_value=True), close=Mock())
                    selected, action = {
                        'neo4j': (driver, driver.verify_connectivity),
                        'qdrant': (client, client.get_collections),
                        'ftp': (scanner, scanner.check_connectivity),
                        'cr': (downloader, downloader.check_tsg_ftp_connectivity),
                    }[probe]
                    action.side_effect = body_error
                    selected.close.side_effect = close_error
                    graph = types.SimpleNamespace(driver=Mock(return_value=driver))
                    qdrant = Mock(return_value=client)
                    ftp = Mock(return_value=scanner)
                    tsg = Mock(return_value=downloader)
                    config = types.SimpleNamespace(
                        neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic',
                        qdrant_host='synthetic', qdrant_port=1,
                        ftp_root_url='synthetic', cr_tsg_ftp_url='synthetic',
                        ftp_timeout=1, ftp_verify_ssl=True,
                        cr_crawler_script=types.SimpleNamespace(is_file=Mock(return_value=True)))
                    modules = {
                        'neo4j': types.ModuleType('neo4j'),
                        'qdrant_client': types.ModuleType('qdrant_client'),
                        'core': types.ModuleType('core'),
                        'core.ftp_scanner': types.ModuleType('core.ftp_scanner'),
                        'tasks': types.ModuleType('tasks'),
                        'tasks.cr_collect': types.ModuleType('tasks.cr_collect'),
                    }
                    modules['neo4j'].GraphDatabase = graph
                    modules['qdrant_client'].QdrantClient = qdrant
                    modules['core.ftp_scanner'].FTPScanner = ftp
                    modules['tasks.cr_collect'].TSGDownloader = tsg

                    def call():
                        if probe in ('neo4j', 'qdrant'):
                            return ns['check_v1_connectivity'](config, 'ts')
                        return ns['check_v7_ftp_portal'](config, pipeline or 'cr')

                    interruption = next((error for error in (body_error, close_error)
                                         if isinstance(error, BaseException)
                                         and not isinstance(error, Exception)), None)
                    with patch.dict(sys.modules, modules):
                        if interruption is not None:
                            with self.assertRaises(type(interruption)) as caught:
                                call()
                            self.assertIs(caught.exception, interruption)
                            if probe == 'neo4j':
                                qdrant.assert_not_called()
                                client.close.assert_not_called()
                        else:
                            result = call()
                            self.assertEqual(result.passed, body_error is None and close_error is None)
                            for error in (body_error, close_error):
                                if error is not None:
                                    self.assertIn(str(error), result.message)
                        action.assert_called_once_with()
                        selected.close.assert_called_once_with()
                        if probe == 'neo4j':
                            graph.driver.assert_called_once_with(
                                config.neo4j_uri, auth=(config.neo4j_user, config.neo4j_password))
                        elif probe == 'qdrant':
                            qdrant.assert_called_once_with(
                                host=config.qdrant_host, port=config.qdrant_port, check_compatibility=False)
                            driver.close.assert_called_once_with()
                        elif probe == 'ftp':
                            ftp.assert_called_once_with(
                                ftp_root_url=config.ftp_root_url, timeout=1, verify_ssl=True)
                        else:
                            tsg.assert_called_once_with(
                                tsg_ftp_url=config.cr_tsg_ftp_url, timeout=1, verify_ssl=True)

                        # 같은 함수의 재호출은 앞선 오류나 중단 상태를 이어받지 않는다.
                        action.side_effect = None
                        selected.close.side_effect = None
                        for _ in range(2):
                            self.assertTrue(call().passed)

    def test_neo4j_cleanup_preserves_error_and_primary_interrupt(self):
        self._assert_probe_cleanup('neo4j')

    def test_qdrant_cleanup_preserves_error_and_primary_interrupt(self):
        self._assert_probe_cleanup('qdrant')

    def test_ts_tr_ftp_cleanup_preserves_error_and_primary_interrupt(self):
        for pipeline in ('ts', 'tr'):
            self._assert_probe_cleanup('ftp', pipeline)

    def test_cr_ftp_cleanup_preserves_error_and_primary_interrupt(self):
        self._assert_probe_cleanup('cr')


if __name__ == '__main__':
    unittest.main()
