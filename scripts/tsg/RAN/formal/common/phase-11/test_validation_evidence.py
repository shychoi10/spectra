#!/usr/bin/env python3
"""Completion requires measured CQ evidence across every working group."""
import ast
import argparse
import contextlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import install_full_update_scope


class ValidationEvidence(unittest.TestCase):
    def test_empty_and_skipped_reports_do_not_claim_completion(self):
        for wg in range(1, 6):
            for phase in (10, 11):
                with self.subTest(wg=wg, phase=phase):
                    path = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-{phase}/validation/post_validate.py"
                    tree = ast.parse(path.read_text())
                    names = {"CQResult", "ValidationReport"}
                    nodes = [node for node in tree.body
                             if isinstance(node, ast.ClassDef) and node.name in names]
                    env = dict(dataclass=dataclass, field=field)
                    exec(compile(ast.Module(nodes, []), str(path), "exec"), env)
                    report = env["ValidationReport"](**(
                        dict(meeting_id="sample") if phase == 10 else dict(pipeline="TS", target="sample")))
                    result = env["CQResult"]
                    self.assertFalse(report.all_passed)
                    if phase == 11:
                        report.results.append(result("skip", "needs external evidence", True, status="SKIP"))
                        self.assertFalse(report.all_passed)
                    report.results.append(result("measured", "actual evidence", True))
                    self.assertTrue(report.all_passed)
                    report.results.append(result("failed", "missing required evidence", False))
                    self.assertFalse(report.all_passed)

    def test_unknown_pipeline_is_rejected_before_dispatch(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                path = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-11/validation/post_validate.py"
                tree = ast.parse(path.read_text())
                cls = next(node for node in tree.body
                           if isinstance(node, ast.ClassDef) and node.name == "Phase11PostValidator")
                method = next(node for node in cls.body
                              if isinstance(node, ast.FunctionDef) and node.name == "run_all")
                env = dict(ValidationReport=object)
                exec(compile(ast.Module([method], []), str(path), "exec"), env)
                class Dispatcher:
                    def run_ts(self, target, tasks): return ("ts", target, tasks)
                    def run_cr(self, target, tasks): return ("cr", target, tasks)
                    def run_tr(self, target, tasks): return ("tr", target, tasks)
                validator = Dispatcher()
                with self.assertRaisesRegex(ValueError, "지원하지 않는"):
                    env["run_all"](validator, "typo", "sample")
                for pipeline in ("TS", "CR", "TR"):
                    self.assertEqual(env["run_all"](validator, pipeline, "sample", ["selected"]),
                                     (pipeline.lower(), "sample", ["selected"]))


class EntityTaskCQBoundaries(unittest.TestCase):
    """실제 WG별 CQ 분기와 완료 판정에 합성 조회 응답을 연결한다."""

    def setUp(self):
        path = patch.object(sys, 'path', [str(ROOT / 'scripts/common'), *sys.path])
        path.start()
        self.addCleanup(path.stop)
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def validator(self, wg):
        path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/validation/post_validate.py'
        nodes = [n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef)
                 and n.name in {'CQResult', 'ValidationReport', 'Phase11PostValidator'}]
        env = dict(dataclass=dataclass, field=field, Phase11Config=object)
        exec(compile(ast.Module(nodes, []), str(path), 'exec'), env)
        return env['Phase11PostValidator'](SimpleNamespace(wg_name=wg)), env

    def test_supported_cli_tasks_dispatch_nonempty_cq_and_empty_selection_stays_empty(self):
        for wg in (f'RAN{i}' for i in range(1, 6)):
            validator, env = self.validator(wg)
            for name in dir(validator):
                if name.startswith('cq_'):
                    setattr(validator, name, lambda target, name=name:
                            env['CQResult'](name, 'synthetic dispatch', True))
            for kind in ('ts', 'cr', 'tr'):
                path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/pipelines/{kind}_pipeline.py'
                node = next(n for n in ast.parse(path.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'build_parser')
                scope = {'argparse': argparse}
                exec(compile(ast.Module([node], []), str(path), 'exec'), scope)
                parser = scope['build_parser']()
                action = next(a for a in parser._actions if a.dest == 'task')
                for task in action.choices:
                    with self.subTest(wg=wg, kind=kind, task=task):
                        report = validator.run_all(kind, '38.211', [f'{kind.upper()}-{task}'])
                        self.assertTrue(report.all_passed)
                        self.assertTrue(report.results)
                self.assertEqual(validator.run_all(kind, '38.211', []).results, [])

    def test_entity_queries_feed_actual_finalizer_without_full_completion(self):
        with patch.object(sys, 'path', [str(ROOT / 'scripts/common'), *sys.path]):
            from common.update_finalization import finalize_pipeline
        for wg in (f'RAN{i}' for i in range(1, 6)):
            for targets in (['38.211'], ['38.211', '38.212']):
                for sections, entities, invalid, expected in (
                        (1, 0, 0, 'SUCCESS'), (1, 3, 0, 'SUCCESS'),
                        (1, 3, 1, 'FAILED'), (0, 0, 0, 'FAILED')):
                    with self.subTest(wg=wg, targets=targets, sections=sections,
                                      entities=entities, invalid=invalid):
                        validator, _ = self.validator(wg)
                        queries = []
                        def query(text, **params):
                            queries.append((text, params))
                            self.assertIn(params['spec'], targets)
                            if 'AS entity_count' in text:
                                self.assertIn("e.specNumber=$spec", text)
                                self.assertIn("e.granularity='item'", text)
                                self.assertIn('[:definedInSection]', text)
                                self.assertIn('((e:CapabilityItem OR e:Procedure) AND size(sections)=0)', text)
                                self.assertNotIn('size(sections) <> 1', text)
                                self.assertIn('[:BELONGS_TO_SPEC]->(:Spec {specNumber:$spec})', text)
                                for label in ('RRCParameter', 'CapabilityItem', 'Procedure',
                                              'PerformanceRequirement', 'ConformanceTest'):
                                    self.assertIn('e:' + label, text)
                                return [{'entity_count': entities, 'invalid_count': invalid}]
                            self.assertIn('BELONGS_TO_SPEC', text)
                            return [{'cnt': sections}]
                        validator._cypher = query
                        path = ROOT / f'scripts/tsg/RAN/formal/{wg}/phase-11/pipelines/ts_pipeline.py'
                        node = next(n for n in ast.parse(path.read_text()).body
                                    if isinstance(n, ast.FunctionDef) and n.name == '_resolve_cq_targets')
                        env = {}
                        exec(compile(ast.Module([node], []), str(path), 'exec'), env)
                        target = targets[0] if len(targets) == 1 else 'ALL'
                        complete, save, history = Mock(), Mock(), Mock()
                        logger = logging.Logger('synthetic-entity-cq')
                        logger.disabled = True
                        with contextlib.redirect_stdout(io.StringIO()):
                            status = finalize_pipeline(
                                None, None, datetime.now(timezone.utc),
                                {'TS-3': {'status': 'SUCCESS', 'processed_specs': list(targets)}},
                                ['TS-3'], 'SUCCESS', target, validator._config,
                                complete=([], complete), pipeline='TS',
                                Phase11PostValidator=lambda config: validator,
                                _resolve_cq_targets=env['_resolve_cq_targets'],
                                summarize_cq=lambda rows: str(len(rows)),
                                save_validation_report=save, _print_metrics=Mock(),
                                append_history=history, remove_file_handler=Mock(), logger=logger)
                        self.assertEqual(status, expected)
                        complete.assert_not_called()
                        self.assertEqual(len(queries), 2 * len(targets))
                        save.assert_called_once()
                        rows = save.call_args.args[3]
                        self.assertEqual([row['cq_id'] for row in rows],
                                         ['CQ-TS-K1', 'CQ-TS-E1'] * len(targets))
                        self.assertTrue(all(row['status'] != 'SKIP' for row in rows))
                        self.assertEqual(history.call_args.kwargs['status'], expected)

    def test_entity_count_response_failure_and_retry(self):
        bad_rows = ([], [{'entity_count': 1}],
                    [{'entity_count': True, 'invalid_count': 0}],
                    [{'entity_count': 1.0, 'invalid_count': 0}],
                    [{'entity_count': 1, 'invalid_count': False}],
                    [{'entity_count': -1, 'invalid_count': 0}],
                    [{'entity_count': 1, 'invalid_count': 2}],
                    [{'entity_count': 1, 'invalid_count': 0}] * 2)
        for wg in (f'RAN{i}' for i in range(1, 6)):
            validator, _ = self.validator(wg)
            for rows in bad_rows:
                with self.subTest(wg=wg, rows=rows):
                    validator._cypher = lambda *a, **kw: rows
                    with self.assertRaises(ValueError):
                        validator.cq_ts_e1('38.211')
                    validator._cypher = lambda *a, **kw: [{'entity_count': 1, 'invalid_count': 0}]
                    self.assertTrue(validator.cq_ts_e1('38.211').passed)
            validator._cypher = Mock(side_effect=OSError('synthetic entity query failure'))
            with self.assertRaises(OSError):
                validator.cq_ts_e1('38.211')
            validator._cypher = lambda *a, **kw: [{'entity_count': 0, 'invalid_count': 0}]
            self.assertTrue(validator.cq_ts_e1('38.211').passed)

    def test_multiple_definition_sections_and_rrc_spec_fallback_are_allowed(self):
        # The fake transport accounts for explicit source graphs; assertions on the
        # actual query retain the ontology's optional links and many-to-many range.
        cases = (
            ({'Procedure'}, [('Section', '38.211'), ('Section', '38.211')], True),
            ({'CapabilityItem'}, [('Section', '38.211'), ('Section', '38.211')], True),
            ({'RRCParameter'}, [], True),
            ({'PerformanceRequirement'}, [], True),
            ({'ConformanceTest'}, [], True),
            ({'Procedure'}, [], False),
            ({'RRCParameter', 'CapabilityItem'}, [], False),
            ({'Procedure'}, [('Section', '38.212')], False),
            ({'RRCParameter'}, [('Spec', '38.211')], False),
        )
        for wg in (f'RAN{i}' for i in range(1, 6)):
            validator, _ = self.validator(wg)
            for labels, links, expected in cases:
                with self.subTest(wg=wg, labels=labels, links=links):
                    def query(text, **params):
                        self.assertIn('((e:CapabilityItem OR e:Procedure) AND size(sections)=0)', text)
                        self.assertIn('NOT s:Section', text)
                        self.assertNotIn('size(sections) <> 1', text)
                        invalid = (bool(labels & {'CapabilityItem', 'Procedure'}) and not links
                                   or any(kind != 'Section' or spec != params['spec'] for kind, spec in links))
                        return [{'entity_count': 1, 'invalid_count': int(bool(invalid))}]
                    validator._cypher = query
                    self.assertEqual(validator.cq_ts_e1('38.211').passed, expected)


class Ran1PostValidationBoundaries(unittest.TestCase):
    wg = 'RAN1'

    def setUp(self):
        install_full_update_scope(self)
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        path = ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11/validation/post_validate.py'
        spec = importlib.util.spec_from_file_location('_ran1_actual_post_validation', path)
        module = importlib.util.module_from_spec(spec)
        modules = patch.dict(sys.modules, {spec.name: module})
        modules.start()
        self.addCleanup(modules.stop)
        spec.loader.exec_module(module)
        self.module = module

    def load_precheck(self):
        path = ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11/validation/pre_check.py'
        spec = importlib.util.spec_from_file_location('_ran1_actual_pre_validation', path)
        module = importlib.util.module_from_spec(spec)
        modules = patch.dict(sys.modules, {spec.name: module})
        modules.start()
        self.addCleanup(modules.stop)
        spec.loader.exec_module(module)
        return module

    def test_actual_precheck_rejects_invalid_targets_before_transport_then_retry(self):
        module = self.load_precheck()
        self.assertFalse(module.PreCheckReport().all_passed)
        for targets in (['38.835\n'], [''], [None], [True], '38.835'):
            with self.subTest(targets=targets), \
                    patch.object(module, 'check_v1_connectivity', side_effect=AssertionError('transport attempted')):
                report = module.run_pre_checks(object(), object(), 'tr', targets, task_num=0)
                self.assertFalse(report.all_passed)
                self.assertEqual([c.check_id for c in report.checks], ['V-0', 'V-2'])
        self.assertFalse(module.check_v2_params(object(), 'unknown').passed)
        for _ in range(2):
            for targets in (None, [], ['38.835'], ['38.716-01-01']):
                self.assertTrue(module.check_v2_params(object(), 'tr', targets).passed)

    def test_actual_precheck_impact_path_requires_file_then_retry(self):
        module = self.load_precheck()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'impact.csv'
            config = SimpleNamespace(tr_impact_csv=path)
            self.assertFalse(module.check_v6_tr_impact_csv(config, 'tr').passed)
            path.mkdir()
            self.assertFalse(module.check_v6_tr_impact_csv(config, 'tr').passed)
            path.rmdir()
            for _ in range(2):
                path.write_text('synthetic existence fixture')
                self.assertTrue(module.check_v6_tr_impact_csv(config, 'tr').passed)

    def test_actual_collection_prechecks_fake_connectivity_failure_close_and_retry(self):
        module = self.load_precheck()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'synthetic.csv'
            path.write_text('synthetic existence fixture')
            config = SimpleNamespace(neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic',
                qdrant_host='synthetic', qdrant_port=0, ftp_root_url='synthetic', ftp_timeout=1,
                ftp_verify_ssl=True, cr_crawler_script=path, cr_tsg_ftp_url='synthetic',
                tr_impact_csv=path, phase10_state_path=Path(temp) / 'uncreated_state',
                validate_spec_number=lambda value: (value == '38.211', 'synthetic spec'),
                base=SimpleNamespace(validate_meeting_id=lambda value: (value == 'RAN1#123', 'synthetic meeting')))
            for pipeline, target in (('ts', '38.211'), ('tr', '38.835'), ('cr', 'RAN1#123')):
                for mode in ('normal', 'neo4j', 'qdrant', 'ftp', 'interrupt'):
                    with self.subTest(pipeline=pipeline, mode=mode):
                        driver = SimpleNamespace(verify_connectivity=Mock(), close=Mock())
                        client = SimpleNamespace(get_collections=Mock(), close=Mock())
                        scanner = SimpleNamespace(check_connectivity=Mock(return_value=True),
                            check_tsg_ftp_connectivity=Mock(return_value=True), close=Mock())
                        if mode == 'neo4j':
                            driver.verify_connectivity.side_effect = OSError('synthetic Neo4j')
                        if mode == 'qdrant':
                            client.get_collections.side_effect = OSError('synthetic Qdrant')
                        if mode in ('ftp', 'interrupt'):
                            check = scanner.check_tsg_ftp_connectivity if pipeline == 'cr' else scanner.check_connectivity
                            check.side_effect = OSError('synthetic FTP') if mode == 'ftp' else KeyboardInterrupt()
                        ftp = SimpleNamespace(FTPScanner=lambda **kw: scanner)
                        cr = SimpleNamespace(TSGDownloader=lambda **kw: scanner)
                        state = SimpleNamespace(has_any_ts_completed=lambda: True)
                        with patch('neo4j.GraphDatabase.driver', return_value=driver), \
                                patch('qdrant_client.QdrantClient', return_value=client), \
                                patch.dict(sys.modules, {'core.ftp_scanner': ftp, 'tasks.cr_collect': cr}), \
                                patch.object(module, 'Phase10StateManager', return_value=SimpleNamespace(get_processed_meetings=lambda: ['RAN1#123'])):
                            if mode == 'interrupt':
                                with self.assertRaises(KeyboardInterrupt):
                                    module.run_pre_checks(config, state, pipeline, [target], 0)
                            else:
                                report = module.run_pre_checks(config, state, pipeline, [target], 0)
                                self.assertEqual(report.all_passed, mode == 'normal')
                                self.assertEqual(len(report.checks), 8)
                            driver.close.assert_called_once()
                            client.close.assert_called_once()
                            scanner.close.assert_called_once()
                            driver.verify_connectivity.side_effect = None
                            client.get_collections.side_effect = None
                            scanner.check_connectivity.side_effect = None
                            scanner.check_tsg_ftp_connectivity.side_effect = None
                            for _ in range(2):
                                self.assertTrue(module.run_pre_checks(config, state, pipeline, [target], 0).all_passed)
                            self.assertEqual(scanner.close.call_count, 3)

    def test_explicit_empty_selection_never_constructs_transports(self):
        with self.module.Phase11PostValidator(object()) as validator:
            for pipeline in ('TS', 'CR', 'TR'):
                report = validator.run_all(pipeline, 'fixture', [])
                self.assertEqual(report.results, [])
                self.assertFalse(report.all_passed)
            self.assertIsNone(validator._driver)
            self.assertIsNone(validator._qdrant)

    def test_collection_file_checks_reject_directories_then_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / 'fake.docx').mkdir()
            config = SimpleNamespace(get_ts_docx_dir=lambda _: directory,
                                     get_tr_docx_dir=lambda _: directory)
            validator = self.module.Phase11PostValidator(config)
            for method in (validator.cq_ts_c1, validator.cq_tr_c1):
                self.assertFalse(method('fixture').passed)
            for _ in range(2):
                (directory / 'actual.DOCX').write_bytes(b'synthetic existence fixture')
                for method in (validator.cq_ts_c1, validator.cq_tr_c1):
                    result = method('fixture')
                    self.assertTrue(result.passed)
                    self.assertEqual(result.value, 1)
                self.assertNotIn('fake.docx', validator.cq_ts_c2('fixture').value)
                self.assertNotIn('fake.docx', validator.cq_tr_c2('fixture').value)

    def test_actual_all_cq_dispatch_transport_failure_orphan_response_and_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / 'fixture.docx').write_bytes(b'synthetic existence fixture')
            config = SimpleNamespace(get_ts_docx_dir=lambda _: directory,
                get_tr_docx_dir=lambda _: directory, cr_docx_input_dir=directory,
                ts_collection='synthetic_ts', tr_collection='synthetic_tr', cr_collection='synthetic_cr',
                neo4j_uri='synthetic', neo4j_user='synthetic', neo4j_password='synthetic',
                neo4j_database='synthetic', qdrant_host='synthetic', qdrant_port=0)
            active = [None]
            def query(text, **params):
                if active[0] == 'query_error':
                    raise OSError('synthetic read failed')
                if 'AS entity_count' in text:
                    return [{'entity_count': 1, 'invalid_count': 0}]
                if text.startswith('UNWIND'):
                    return ([{'sid': sid, 'exists': True} for sid in params['ids']]
                            if active[0] is None else active[0])
                if 'AS pack' in text:
                    return [{'pack': 1, 'cnt': 1}]
                if 'AS total_with_clauses' in text:
                    return [{'total_with_clauses': 1, 'with_relation': 1}]
                if 'AS title' in text:
                    return [{'num': '38.835', 'title': 'Fixture', 'ver': '1', 'status': 'draft'}]
                if 'AS dupes' in text:
                    return [{'dupes': 0}]
                if 'AS orphans' in text:
                    return [{'orphans': 0}]
                return [{'cnt': 0 if 's.level' in text else 1}]
            session = Mock()
            session.__enter__ = Mock(return_value=session)
            session.__exit__ = Mock(return_value=False)
            session.execute_read.side_effect = lambda callback: callback(SimpleNamespace(run=query))
            driver = SimpleNamespace(session=Mock(return_value=session), close=Mock())
            point = SimpleNamespace(payload={'sectionId': '38.211-1', 'specNumber': '38.211',
                'trNumber': '38.835', 'trSectionId': '38.835_1', 'tdocNumber': 'R1-1'})
            client = SimpleNamespace(close=Mock(), count=lambda **kw: SimpleNamespace(count=1),
                get_collection=lambda *a: SimpleNamespace(points_count=1), scroll=lambda **kw: ([point], None))
            def run(pipeline, target):
                with self.module.Phase11PostValidator(config) as validator:
                    return validator.run_all(pipeline, target)
            with patch.object(self.module.GraphDatabase, 'driver', return_value=driver), \
                    patch.object(self.module, 'QdrantClient', return_value=client):
                for _ in range(2):
                    for pipeline, target, count in (('TS', '38.211', 11), ('CR', 'RAN1#123', 7), ('TR', '38.835', 10)):
                        report = run(pipeline, target)
                        self.assertEqual(len(report.results), count)
                        self.assertTrue(report.all_passed)
                bad_rows = ([], [{'sid': 'other', 'exists': True}],
                    [{'sid': '38.211-1', 'exists': True}] * 2,
                    [{'sid': '38.211-1', 'exists': None}], [{'sid': '38.211-1', 'exists': 1}])
                for rows in bad_rows:
                    active[0] = rows
                    with self.assertRaises(ValueError):
                        run('TS', '38.211')
                    active[0] = None
                    self.assertTrue(run('TS', '38.211').all_passed)
                active[0] = [{'sid': '38.211-1', 'exists': False}]
                self.assertFalse(run('TS', '38.211').all_passed)
                active[0] = 'query_error'
                with self.assertRaises(OSError):
                    run('TS', '38.211')
                active[0] = None
                self.assertTrue(run('TS', '38.211').all_passed)
            self.assertEqual(driver.close.call_count, 19)
            self.assertEqual(client.close.call_count, 18)
            for call in driver.session.call_args_list:
                self.assertEqual(call.kwargs['default_access_mode'], 'READ')

    def test_close_error_and_interrupt_still_close_both_then_repeat(self):
        for fault in (OSError('synthetic close'), KeyboardInterrupt()):
            validator = self.module.Phase11PostValidator(object())
            driver, client = Mock(), Mock()
            driver.close.side_effect = fault
            validator._driver, validator._qdrant = driver, client
            with self.assertRaises(type(fault)):
                validator.close()
            driver.close.assert_called_once()
            client.close.assert_called_once()
            validator.close()
            self.assertIsNone(validator._driver)
            self.assertIsNone(validator._qdrant)


class Ran3PostValidationBoundaries(Ran1PostValidationBoundaries):
    wg = 'RAN3'


class Ran1LoggingEvidence(unittest.TestCase):
    wg = 'RAN1'

    def setUp(self):
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)
        credentials = patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-fixture'})
        credentials.start()
        self.addCleanup(credentials.stop)
        path = ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11/core'
        name = f'_{self.wg.lower()}_logging_evidence_core'
        spec = importlib.util.spec_from_file_location(name, path / '__init__.py',
                                                     submodule_search_locations=[str(path)])
        package = importlib.util.module_from_spec(spec)
        modules = patch.dict(sys.modules, {name: package})
        modules.start()
        self.addCleanup(modules.stop)
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        spec.loader.exec_module(package)
        self.module = importlib.import_module(name + '.logging_ext')
        self.root = logging.getLogger()
        handlers, level = self.root.handlers[:], self.root.level
        self.root.handlers = [logging.NullHandler()]
        self.root.setLevel(logging.WARNING)
        def restore_logging():
            for handler in self.root.handlers[:]:
                self.root.removeHandler(handler)
                handler.close()
            self.root.handlers = handlers
            self.root.setLevel(level)
        self.addCleanup(restore_logging)

    def test_setup_error_and_interrupt_cleanup_then_normal_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            for fault in (OSError('log setup failed'), KeyboardInterrupt()):
                with self.subTest(fault=type(fault).__name__):
                    before = self.root.handlers[:]
                    created = []
                    file_handler = logging.FileHandler
                    def create_handler(*args, **kwargs):
                        handler = file_handler(*args, **kwargs)
                        created.append(handler)
                        return handler
                    with patch.object(self.module.logger, 'info', side_effect=fault), \
                            patch.object(logging, 'FileHandler', side_effect=create_handler):
                        with self.assertRaises(type(fault)):
                            self.module.setup_file_logging(Path(temp))
                    self.assertEqual(self.root.handlers, before)
                    self.assertEqual(self.root.level, logging.WARNING)
                    self.assertIsNone(created[0].stream)
                    handler = self.module.setup_file_logging(Path(temp))
                    self.assertEqual(self.root.level, logging.DEBUG)
                    self.module.remove_file_handler(handler)
                    self.assertIsNone(handler.stream)
                    self.assertEqual(self.root.level, logging.WARNING)

    def test_close_faults_and_overlapping_handlers_restore_level(self):
        with tempfile.TemporaryDirectory() as temp:
            for fault in (OSError('close failed'), KeyboardInterrupt()):
                handler = self.module.setup_file_logging(Path(temp))
                close = handler.close
                def failed_close():
                    close()
                    raise fault
                with patch.object(handler, 'close', side_effect=failed_close):
                    with self.assertRaises(type(fault)):
                        self.module.remove_file_handler(handler)
                self.assertNotIn(handler, self.root.handlers)
                self.assertEqual(self.root.level, logging.WARNING)
                self.module.remove_file_handler(handler)
            for order in ((0, 1), (1, 0)):
                handlers = [self.module.setup_file_logging(Path(temp)) for _ in range(2)]
                self.module.remove_file_handler(handlers[order[0]])
                self.assertEqual(self.root.level, logging.DEBUG)
                self.module.remove_file_handler(handlers[order[1]])
                self.assertEqual(self.root.level, logging.WARNING)

    def test_actual_report_history_and_serialization_failure_preserve_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(self.module, 'PROJECT_ROOT', Path(temp)):
            directory = self.module.make_run_dir('TS', '38.201', wg=self.wg)
            self.assertEqual(directory.parent, Path(temp) / f'logs/tsg/RAN/formal/{self.wg}/phase-11')
            results = [{'passed': True}, {'passed': True, 'status': 'SKIP'}]
            self.module.save_validation_report(directory, 'TS', '38.201', results, {'count': 1})
            report = directory / 'validation_report.json'
            self.assertEqual(json.loads(report.read_text())['cq_summary'], '1/2 PASS, 1 SKIP')
            self.assertEqual(self.module.summarize_cq([]), 'N/A')
            before = report.read_bytes()
            with self.assertRaises(TypeError):
                self.module.save_validation_report(directory, 'TS', '38.201', results, {'invalid': object()})
            self.assertEqual(report.read_bytes(), before)
            self.assertFalse(list(directory.glob('.*.tmp')))
            self.module.save_validation_report(directory, 'TS', '38.201', results, {'count': 2})
            for _ in range(2):
                self.module.append_history('TS', '38.201', 1, 'synthetic', ['TS-1'],
                                           'SUCCESS', '1/2 PASS, 1 SKIP', {}, wg=self.wg)
            history = directory.parent / 'update_history.json'
            self.assertEqual(len(json.loads(history.read_text())), 2)
            before = history.read_bytes()
            with self.assertRaises(TypeError):
                self.module.append_history('TS', '38.201', 1, 'synthetic', [], 'FAILED',
                                           'N/A', {'invalid': object()}, wg=self.wg)
            self.assertEqual(history.read_bytes(), before)
            self.module.append_history('TS', '38.201', 1, 'synthetic', [], 'SUCCESS', 'N/A', {}, wg=self.wg)
            self.assertEqual(len(json.loads(history.read_text())), 3)


class Ran2LoggingEvidence(Ran1LoggingEvidence):
    wg = 'RAN2'


class Ran3LoggingEvidence(Ran1LoggingEvidence):
    wg = 'RAN3'


if __name__ == "__main__":
    unittest.main()
