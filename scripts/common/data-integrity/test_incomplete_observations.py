"""test_incomplete_observations.py — Read failures and folded candidates remain visible."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

import audit_doc_inline_dates as inline_dates
import check_corpus_input_promotion as promotion
import check_spec_hub_identity as hubs
import check_tdoc_absence_accounting as absence
import check_tdoc_input_coverage as coverage
import check_tdoc_identifier_hygiene as hygiene
import check_tdoc_number_issuer as issuer
import check_kg_output_parity as output_parity
import check_kg_parsed_tdoc_parity as parsed_parity
import check_kg_tdoc_identity as tdoc_identity
import check_meeting_archive_crc as meeting_crc
import check_meeting_consistency as meeting_consistency
import check_meeting_extractor_parity as extractor_parity
import check_meeting_regenerability as regenerability
import check_vdb_tree_parity as vector_parity
import validate_tdoc_list_xlsx as workbooks


@contextlib.contextmanager
def publication_failure(stage, error):
    """기존 atomic writer의 실제 부분쓰기 또는 게시 전 실패를 주입한다."""
    from common import atomic_io
    original = atomic_io.tempfile.NamedTemporaryFile
    def partial(*args, **kwargs):
        stream = original(*args, **kwargs)
        def fail(text):
            stream.file.write(text[:3])
            stream.file.flush()
            raise error('synthetic partial write')
        stream.write = fail
        return stream
    failing = (patch.object(atomic_io.tempfile, 'NamedTemporaryFile', side_effect=partial)
               if stage == 'write' else patch.object(atomic_io.os, stage, side_effect=error('synthetic')))
    with failing:
        yield


class TdocIdentityBoundaryTests(unittest.TestCase):
    def test_spec_hubs_keep_native_metadata_failures_and_close_read_session(self):
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        invalid = (36.3, True, [], {}, '38.211\n', '３８.２１１')
        session.run.return_value = [dict(specNumber=value, id='wrong', eid=str(i))
                                    for i, value in enumerate(invalid)] + [
            dict(specNumber=None, id=None, eid='missing'),
            dict(specNumber='38.211', id=0, eid='bad-id'),
            dict(specNumber='36.714-00-00', id='tdoc:spec/36_714-00-00', eid='good')]
        with patch.object(hubs.GraphDatabase, 'driver', return_value=driver), \
                patch.object(hubs.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            result = hubs.check_wg('RAN1')
            self.assertEqual(len(result['malformed']), len(invalid))
            self.assertEqual(result['numberless'], ['missing'])
            self.assertEqual(result['truncated'][0]['id'], 0)
            driver.session.assert_called_with(default_access_mode='READ')
            driver.close.assert_called_once_with()
            for error in (OSError('fixture session'), KeyboardInterrupt()):
                driver.reset_mock()
                session.run.side_effect = error
                with self.assertRaises(type(error)):
                    hubs.check_wg('RAN1')
                driver.close.assert_called_once_with()

    def test_spec_hub_report_failure_keeps_old_file_and_zero_targets_fail(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            report = root / 'logs/common/data-integrity/spec_hub_identity_check.json'
            report.parent.mkdir(parents=True)
            result = dict(wg='RAN1', hubs=1, split=[], truncated=[], malformed=[], numberless=[])
            with patch.multiple(hubs, PROJECT_ROOT=root, BOLT_PORTS={'RAN1': 1}), \
                    patch.object(hubs, 'check_wg', return_value=result), \
                    contextlib.redirect_stdout(io.StringIO()):
                for stage in ('write', 'fsync', 'replace'):
                    for error in (OSError, KeyboardInterrupt):
                        report.write_bytes(b'previous complete report')
                        with publication_failure(stage, error), self.assertRaises(error):
                            hubs.main(['check'])
                        self.assertEqual(report.read_bytes(), b'previous complete report')
                        self.assertEqual(set(report.parent.iterdir()), {report})
                        self.assertEqual(hubs.main(['check']), 0)
                with patch.object(hubs, 'BOLT_PORTS', {}):
                    self.assertEqual(hubs.main(['check']), 1)

    def test_hygiene_rejects_malformed_or_cross_document_chunk_identity(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target = root / 'RAN1/m/R1-1/chunks.json'
            target.parent.mkdir(parents=True)
            valid = {'tdocNumber': 'R1-1', 'chunks': [
                {'chunkId': 'R1-1-001'}, {'chunkId': 'R1-1-1000'},
                {'chunkId': 'R1-1-001-002'}]}
            target.write_text(json.dumps(valid))
            self.assertEqual(hygiene.scan(root), ([], 1, 3))
            empty = root / 'RAN1/m/R1-2/chunks.json'
            empty.parent.mkdir(parents=True)
            empty.write_text(json.dumps({'tdocNumber': 'R1-2', 'chunks': []}))
            self.assertEqual(hygiene.scan(root), ([], 2, 3))
            empty.unlink()
            empty.parent.rmdir()
            for value in ([], None, {}, {'tdocNumber': False},
                          {**valid, 'tdocNumber': 'R2-2'},
                          {**valid, 'chunks': None}, {**valid, 'chunks': []},
                          {**valid, 'chunks': [False]},
                          {**valid, 'chunks': [{'chunkId': 'R1-1-001'}, {}]},
                          {**valid, 'chunks': [{'chunkId': 'R2-2-001'}]},
                          {**valid, 'chunks': [{'chunkId': 'R1-1-x01'}]}):
                with self.subTest(value=value):
                    target.write_text(json.dumps(value))
                    self.assertTrue(hygiene.scan(root)[0])
            target.write_bytes(b'\xff')
            self.assertTrue(hygiene.scan(root)[0])
            target.write_text(json.dumps(valid))
            with patch('sys.argv', ['check', '--base', str(root)]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hygiene.main(), 0)

    @contextlib.contextmanager
    def baseline_fixture(self, module, root):
        baseline = root / 'baseline.json'
        report = dict(ready=True, absent=[], union=1, produced=1, owners={},
                      non_tdoc=0, unreadable=[])
        field = 'known' if module is absence else 'absent'
        good = {field: {'RAN1': {}} if module is absence else {}}
        boundary = (patch.object(module, 'survey', return_value={'RAN1': {}})
                    if module is absence else patch.object(module, 'scan', return_value=report))
        with patch.multiple(module, WGS=['RAN1'], BASELINE=baseline, PROJECT_ROOT=root), \
                boundary, contextlib.redirect_stdout(io.StringIO()):
            yield baseline, field, good

    @staticmethod
    def main(module, freeze=False):
        with patch('sys.argv', ['check'] + (['--freeze'] if freeze else [])):
            return module.main()

    def test_baselines_validate_scope_shape_duplicates_and_read_errors(self):
        for module in (absence, coverage):
            with tempfile.TemporaryDirectory() as name, self.baseline_fixture(module, Path(name)) as fixture:
                baseline, field, good = fixture
                bad_groups = [False, ['x'], {'unknown': []}, {'phantom': [True]},
                              {'phantom': ['x', 'x']}]
                if module is coverage:
                    bad_groups = [False, {}, [True], [' '], ['x', 'x']]
                values = [b'{}', b'[]', b'broken', b'\xff',
                          json.dumps({field: {'RAN2': {}}}).encode(),
                          ('{"%s":{},"%s":{}}' % (field, field)).encode()]
                values += [json.dumps({field: {'RAN1': group}}).encode() for group in bad_groups]
                for value in values:
                    with self.subTest(module=module.__name__, value=value):
                        baseline.write_bytes(value)
                        self.assertEqual(self.main(module), 1)
                        self.assertEqual(baseline.read_bytes(), value)
                        baseline.write_text(json.dumps(good))
                        self.assertEqual(self.main(module), 0)
                before = baseline.read_bytes()
                real_read = Path.read_text
                def fail(path, *args, **kwargs):
                    if path == baseline:
                        raise PermissionError('synthetic baseline read failure')
                    return real_read(path, *args, **kwargs)
                with patch.object(Path, 'read_text', fail):
                    self.assertEqual(self.main(module), 1)
                self.assertEqual(baseline.read_bytes(), before)
                self.assertEqual(self.main(module), 0)

    def test_baseline_publication_failure_interrupt_and_retry_preserve_previous(self):
        for module in (absence, coverage):
            with tempfile.TemporaryDirectory() as name, self.baseline_fixture(module, Path(name)) as fixture:
                baseline, _, _ = fixture
                for exists in (False, True):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            with self.subTest(module=module.__name__, exists=exists, stage=stage, error=error):
                                baseline.unlink(missing_ok=True)
                                old = b'previous bytes\xff' if exists else None
                                if exists:
                                    baseline.write_bytes(old)
                                with publication_failure(stage, error):
                                    if error is KeyboardInterrupt:
                                        with self.assertRaises(KeyboardInterrupt):
                                            self.main(module, True)
                                    else:
                                        self.assertEqual(self.main(module, True), 1)
                                self.assertEqual(baseline.read_bytes() if baseline.exists() else None, old)
                                self.assertEqual(set(baseline.parent.iterdir()), {baseline} if exists else set())
                                self.assertEqual(self.main(module, True), 0)
                                self.assertEqual(self.main(module), 0)

    def test_all_produced_identities_on_one_line_are_observed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'tdocs.jsonld').write_text(
                '{"@graph":[{"tdoc:tdocNumber":"R1-1"},{"tdoc:tdocNumber":"R1-2"}]}')
            with patch.object(coverage, 'phase1_instances', return_value=root):
                self.assertEqual(coverage.produced('RAN1'), {'R1-1', 'R1-2'})

    def test_issuer_native_values_client_cleanup_and_atomic_report(self):
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        session.run.return_value = [{'n': v} for v in ('R1-1', True, 7, 'R2-2')]
        with patch.object(issuer.GraphDatabase, 'driver', return_value=driver), \
                patch.object(issuer.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            self.assertEqual(issuer.check_kg('RAN1'), (4, ['7', 'R2-2', 'True']))
            driver.close.assert_called_once_with()
            driver.session.assert_called_with(default_access_mode='READ')
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            out = root / 'logs/common/data-integrity/tdoc_number_issuer_check.json'
            out.parent.mkdir(parents=True)
            with patch.multiple(issuer, PROJECT_ROOT=root, BOLT_PORTS={'RAN1': 0}), \
                    patch.object(issuer, 'check_kg', return_value=(1, [])), \
                    patch.object(issuer, 'check_tree', return_value=(1, [])), \
                    contextlib.redirect_stdout(io.StringIO()):
                for stage in ('write', 'fsync', 'replace'):
                    for error in (OSError, KeyboardInterrupt):
                        out.write_bytes(b'previous')
                        with publication_failure(stage, error):
                            if error is KeyboardInterrupt:
                                with self.assertRaises(KeyboardInterrupt):
                                    issuer.main(['check'])
                            else:
                                self.assertEqual(issuer.main(['check']), 1)
                        self.assertEqual(out.read_bytes(), b'previous')
                        self.assertEqual(set(out.parent.iterdir()), {out})
                        self.assertEqual(issuer.main(['check']), 0)
                with patch.object(issuer, 'BOLT_PORTS', {}):
                    self.assertEqual(issuer.main(['check']), 1)


class IncompleteObservationTests(unittest.TestCase):
    @contextlib.contextmanager
    def _regenerability_fixture(self, root):
        base = root / 'scripts/phase-1/jsonld'
        base.mkdir(parents=True)
        shared = (Path(__file__).parents[2] /
                  'tsg/RAN/formal/RAN1/phase-1/jsonld/meeting_id.py')
        (base / 'meeting_id.py').write_bytes(shared.read_bytes())
        # Only input-rule AST literals are audited; no spreadsheet loader is run.
        (base / '03_tdoc_instances.py').write_text('files = (".xlsx", ".xlsm")\n')
        files = root / 'input/TDoc_List'
        files.mkdir(parents=True)
        observed = files / 'TDoc_List_TSGR1_127.xlsx'
        observed.touch()
        baseline = root / 'baseline.json'
        baseline.write_text('{"irreproducible":{"RAN1":[]}}')
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        session.run.return_value.value.return_value = ['RAN1#127']
        def tree(kind, **kwargs):
            return root / ('scripts/phase-1' if kind == 'scripts' else 'input')
        with patch.multiple(regenerability, PROJECT_ROOT=root, BASELINE=baseline,
                            BOLT_PORTS={'RAN1': 0}), \
                patch.object(regenerability.axis, 'tree_path', side_effect=tree), \
                patch.object(regenerability.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                patch('neo4j.GraphDatabase.driver', return_value=driver), \
                contextlib.redirect_stdout(io.StringIO()):
            yield base, files, observed, baseline, driver, session

    def test_meeting_regenerability_actual_observation_contract_and_retry(self):
        with tempfile.TemporaryDirectory() as name, self._regenerability_fixture(Path(name)) as fixture:
            base, files, observed, baseline, driver, session = fixture
            def main(freeze=False):
                with patch('sys.argv', ['check'] + (['--freeze'] if freeze else [])):
                    return regenerability.main()
            old = baseline.read_bytes()
            self.assertEqual(main(), 0)
            driver.session.assert_called_with(default_access_mode='READ')
            observed.unlink()
            self.assertEqual(main(True), 1)
            self.assertEqual(baseline.read_bytes(), old)
            observed.touch()
            self.assertEqual(main(), 0)
            for bad in ([], [None], [True], [1], [''], [' '], 'RAN1#127'):
                session.run.return_value.value.return_value = bad
                self.assertEqual(main(True), 1)
                self.assertEqual(baseline.read_bytes(), old)
            session.run.return_value.value.return_value = ['RAN1#127']
            for boundary in (driver.session, session.run):
                for error in (OSError, KeyboardInterrupt):
                    driver.reset_mock()
                    boundary.side_effect = error('synthetic observation failure')
                    try:
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                main(True)
                        else:
                            self.assertEqual(main(True), 1)
                        driver.close.assert_called_once_with()
                        self.assertEqual(baseline.read_bytes(), old)
                    finally:
                        boundary.side_effect = None
                    self.assertEqual(main(), 0)
            loader = base / '03_tdoc_instances.py'
            source = loader.read_bytes()
            for bad in (b'files = (".xls",)', b'files =', b'\xff'):
                loader.write_bytes(bad)
                self.assertEqual(main(True), 1)
                self.assertEqual(baseline.read_bytes(), old)
            loader.write_bytes(source)
            self.assertEqual(main(), 0)
            real_read, real_iter = Path.read_text, Path.iterdir
            for boundary in ('loader', 'inventory'):
                for error in (PermissionError, KeyboardInterrupt):
                    def read(path, *args, **kwargs):
                        if path == loader:
                            raise error('synthetic unreadable loader')
                        return real_read(path, *args, **kwargs)
                    def inventory(path):
                        if path == files:
                            raise error('synthetic unreadable inventory')
                        return real_iter(path)
                    target = patch.object(Path, 'read_text', read) if boundary == 'loader' else patch.object(Path, 'iterdir', inventory)
                    with target:
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                main(True)
                        else:
                            self.assertEqual(main(True), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                    self.assertEqual(main(), 0)
            with patch.object(regenerability, 'BOLT_PORTS', {}):
                self.assertEqual(main(True), 1)
            # Identical counts with a different lost identity must still fail.
            session.run.return_value.value.return_value = ['RAN1#128']
            baseline.write_text('{"irreproducible":{"RAN1":["RAN1#129"]}}')
            self.assertEqual(main(), 1)
            baseline.write_text('{"irreproducible":{"RAN1":["RAN1#128"]}}')
            self.assertEqual(main(), 0)

    def test_meeting_regenerability_baseline_shape_atomic_publication_and_bindings(self):
        with tempfile.TemporaryDirectory() as name, self._regenerability_fixture(Path(name)) as fixture:
            _, _, _, baseline, _, _ = fixture
            def main(freeze=False):
                with patch('sys.argv', ['check'] + (['--freeze'] if freeze else [])):
                    return regenerability.main()
            good = b'{"irreproducible":{"RAN1":[]}}'
            for bad in (b'{}', b'[]', b'broken', b'\xff',
                        b'{"irreproducible":{}}', b'{"irreproducible":{"RAN1":[],"RAN2":[]}}',
                        b'{"irreproducible":{"RAN1":false}}', b'{"irreproducible":{"RAN1":[true]}}',
                        b'{"irreproducible":{"RAN1":[" "]}}',
                        b'{"irreproducible":{"RAN1":["m","m"]}}',
                        b'{"irreproducible":{"RAN1":["lost"],"RAN1":[]}}'):
                baseline.write_bytes(bad)
                self.assertEqual(main(), 1)
                self.assertEqual(baseline.read_bytes(), bad)
                baseline.write_bytes(good)
                self.assertEqual(main(), 0)
            baseline.unlink()
            self.assertEqual(main(), 1)
            old = b'previous binary baseline\xff\n'
            for exists in (False, True):
                for stage in ('write', 'fsync', 'replace'):
                    for error in (OSError, KeyboardInterrupt):
                        baseline.unlink(missing_ok=True)
                        if exists:
                            baseline.write_bytes(old)
                        with publication_failure(stage, error):
                            if error is KeyboardInterrupt:
                                with self.assertRaises(KeyboardInterrupt):
                                    main(True)
                            else:
                                self.assertEqual(main(True), 1)
                        self.assertEqual(baseline.read_bytes() if baseline.exists() else None,
                                         old if exists else None)
                        self.assertEqual(set(baseline.parent.iterdir()),
                                         {baseline, baseline.parent / 'input', baseline.parent / 'scripts'}
                                         if exists else {baseline.parent / 'input', baseline.parent / 'scripts'})
                        self.assertEqual(main(True), 0)
                        self.assertEqual(json.loads(baseline.read_text())['irreproducible'], {'RAN1': []})
                        self.assertEqual(main(), 0)
            table = {'unlabelled.xlsx': 'RAN1#127'}
            module = SimpleNamespace(FILENAME_MEETING_BINDINGS=table,
                                     extract_meeting_from_filename=Mock(return_value=None))
            self.assertEqual(regenerability.check_bindings(module, set(table), {'RAN1#127'}), [])
            self.assertIs(module.FILENAME_MEETING_BINDINGS, table)
            for error in (OSError, KeyboardInterrupt):
                module.extract_meeting_from_filename.side_effect = error('synthetic parser failure')
                with self.assertRaises(error):
                    regenerability.check_bindings(module, set(table), {'RAN1#127'})
                self.assertIs(module.FILENAME_MEETING_BINDINGS, table)
            module.extract_meeting_from_filename.side_effect = None
            self.assertTrue(regenerability.check_bindings(module, set(), {'RAN1#127'}))
            self.assertTrue(regenerability.check_bindings(module, set(table), {'RAN1#128'}))
            module.extract_meeting_from_filename.return_value = 'RAN1#127'
            self.assertTrue(regenerability.check_bindings(module, set(table), {'RAN1#127'}))

    @contextlib.contextmanager
    def _meeting_extractor_fixture(self, root):
        base = root / 'scripts/phase-1/jsonld'
        base.mkdir(parents=True)
        shared = (Path(__file__).parents[2] /
                  'tsg/RAN/formal/RAN1/phase-1/jsonld/meeting_id.py')
        (base / 'meeting_id.py').write_bytes(shared.read_bytes())
        (base / '02_reference_classes.py').write_text(
            'from meeting_id import extract_meeting_from_filename as extract\n'
            'def extract_meeting_from_filename(name):\n    return extract(name), "RAN1"\n')
        (base / '03_tdoc_instances.py').write_text('from meeting_id import extract_meeting_from_filename\n')
        files = root / 'input/TDoc_List'
        files.mkdir(parents=True)
        observed = files / 'TDoc_List_TSGR1_127.xlsx'
        observed.touch()  # Filename-only audit; workbook parsing is a separate contract.
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        session.run.return_value.single.return_value = {'c': 0}
        session.run.return_value.value.return_value = []
        def tree(kind, **kwargs):
            return root / ('scripts' if kind == 'scripts' else 'input')
        with patch.multiple(extractor_parity, WGS=['RAN1'], BOLT_PORTS={'RAN1': 0}), \
                patch.object(extractor_parity.axis, 'tree_path', side_effect=tree), \
                patch.object(extractor_parity.credentials, 'neo4j_password', return_value='fixture'), \
                patch('neo4j.GraphDatabase.driver', return_value=driver), \
                patch.dict('sys.modules'), contextlib.redirect_stdout(io.StringIO()):
            yield base, files, observed, driver, session

    def test_meeting_extractor_actual_loader_input_scope_and_parser_recovery(self):
        with tempfile.TemporaryDirectory() as name, self._meeting_extractor_fixture(Path(name)) as fixture:
            base, files, observed, driver, session = fixture
            main = lambda: extractor_parity.main(['check', '--no-kg'])
            self.assertEqual(main(), 0)
            driver.session.assert_not_called()
            observed.unlink()
            self.assertEqual(main(), 1)
            files.rmdir()
            self.assertEqual(main(), 1)
            files.mkdir()
            observed.touch()
            self.assertEqual(main(), 0)
            shared = base / 'meeting_id.py'
            original = shared.read_text()
            shared.write_text('def extract_meeting_from_filename(name):\n    return None\n')
            self.assertEqual(main(), 1)
            private_name = files / 'Observed_1.xlsx'
            observed.rename(private_name)
            shared.write_text('def extract_meeting_from_filename(name):\n'
                              '    return "RAN1#127" if name == "Observed_1.xlsx" else None\n')
            self.assertEqual(main(), 1)  # No supported adversarial fixture.
            private_name.rename(observed)
            shared.write_text(original)
            self.assertEqual(main(), 0)
            for error in (PermissionError, KeyboardInterrupt):
                real_iter = Path.iterdir
                def fail(path):
                    if path == files:
                        raise error('synthetic filename inventory failure')
                    return real_iter(path)
                with patch.object(Path, 'iterdir', fail):
                    if error is KeyboardInterrupt:
                        with self.assertRaises(KeyboardInterrupt):
                            main()
                    else:
                        self.assertEqual(main(), 1)
                self.assertEqual(main(), 0)
            shared.unlink()
            self.assertEqual(main(), 1)
            shared.write_text(original)
            self.assertEqual(main(), 0)
            for invalid in (True, '', (), ('RAN1#1',), 1):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    extractor_parity.id_of(invalid)

    def test_meeting_extractor_requested_kg_failures_close_and_offline_is_explicit(self):
        with tempfile.TemporaryDirectory() as name, self._meeting_extractor_fixture(Path(name)) as fixture:
            _, _, _, driver, session = fixture
            main = lambda *args: extractor_parity.main(['check', *args])
            self.assertEqual(main(), 0)
            driver.session.assert_called_with(default_access_mode='READ')
            for count in (True, -1, 1.5, '0', None, 1):
                session.run.return_value.single.return_value = {'c': count}
                self.assertEqual(main(), 1)
            session.run.return_value.single.return_value = {'c': 0}
            for boundary in (driver.session, session.run):
                for error in (OSError, KeyboardInterrupt):
                    driver.reset_mock()
                    boundary.side_effect = error('synthetic KG observation failure')
                    try:
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                main()
                        else:
                            self.assertEqual(main(), 1)
                        driver.close.assert_called_once_with()
                        driver.reset_mock()
                        self.assertEqual(main('--no-kg'), 0)
                        driver.session.assert_not_called()
                    finally:
                        boundary.side_effect = None
                    self.assertEqual(main(), 0)

    @contextlib.contextmanager
    def _meeting_consistency_fixture(self, root):
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        node = dict(number='RAN1#1', canonical='RAN1#1', id='m1', tdocs=1, live=1)
        session.run.return_value = [node]
        hits = [dict(value='RAN1#1', count=2)]
        responses = []
        def response(*args, **kwargs):
            stream = io.BytesIO(json.dumps({'result': {'hits': hits}}).encode())
            responses.append(stream)
            return stream
        with patch.multiple(meeting_consistency, PROJECT_ROOT=root, BOLT_PORTS={'RAN1': 0}), \
                patch.object(meeting_consistency.GraphDatabase, 'driver', return_value=driver), \
                patch.object(meeting_consistency.credentials, 'neo4j_password', return_value='fixture'), \
                patch.object(meeting_consistency.urllib.request, 'urlopen', side_effect=response) as http, \
                patch.object(meeting_consistency, 'folder_facts', return_value={}), \
                contextlib.redirect_stdout(io.StringIO()):
            yield session, driver, node, hits, responses, http

    def test_meeting_consistency_actual_observation_shapes_and_predicates(self):
        with tempfile.TemporaryDirectory() as name, self._meeting_consistency_fixture(Path(name)) as fixture:
            session, driver, node, hits, responses, _ = fixture
            main = lambda *args: meeting_consistency.main(['check', *args])
            self.assertEqual(main(), 0)
            driver.session.assert_called_with(default_access_mode=meeting_consistency.READ_ACCESS)
            session.run.return_value = []
            self.assertEqual(main(), 1)
            session.run.return_value = [node]
            for field, values in {'id': [None, '', True], 'number': [' ', 1],
                                  'canonical': ['', False], 'tdocs': [True, -1, 1.5],
                                  'live': [True, -1, 2]}.items():
                original = node[field]
                for value in values:
                    with self.subTest(field=field, value=value):
                        node[field] = value
                        self.assertEqual(main(), 1)
                        node[field] = original
                        self.assertEqual(main(), 0)
            session.run.return_value = [node, dict(node)]
            self.assertEqual(main(), 1)
            session.run.return_value = [node]
            for bad in ([dict(value='RAN1#1', count=True)], [dict(value='RAN1#1', count=0)],
                        [dict(value='RAN1#1', count=-1)], [dict(value='RAN1#1', count=1.5)],
                        [dict(value='', count=1)], [dict(value=True, count=1)], [1],
                        [dict(value='RAN1#1', count=1)] * 2):
                with self.subTest(hits=bad):
                    hits[:] = bad
                    self.assertEqual(main(), 1)
            hits[:] = [dict(value='RAN1#1', count=2)]
            with patch.object(meeting_consistency, 'FACET_LIMIT', 1):
                self.assertEqual(main(), 1)
            hits[:] = []
            self.assertEqual(main(), 0)  # D remains report-only unless --strict.
            self.assertEqual(main('--strict'), 1)
            hits[:] = [dict(value='RAN1#1', count=2), dict(value='RAN1#1-e', count=1)]
            report = meeting_consistency.check_wg('RAN1')
            self.assertEqual(report['split_names'], {'RAN1#1': ['RAN1#1', 'RAN1#1-e']})
            self.assertEqual(report['vdb_points'], 3)
            self.assertEqual(main(), 0)
            twin = dict(node, id='m2')
            session.run.return_value = [node, twin]
            self.assertEqual(main(), 1)  # B: two live nodes share a canonical meeting.
            twin['live'] = 0
            self.assertEqual(main(), 0)  # Withdrawn-only meeting remains excluded from B.
            session.run.return_value = [node]
            with patch.object(meeting_consistency, 'folder_facts', return_value={(1, False): ['TSGR1_1_e']}):
                self.assertEqual(main(), 1)  # E: a face-to-face claim disagrees with disk facts.
            node['canonical'] = 'RAN1#2'
            self.assertEqual(main(), 1)  # A/C; no thresholds or normalization changed.
            node['canonical'] = 'RAN1#1'
            self.assertTrue(responses)
            self.assertTrue(all(response.closed for response in responses))

    def test_meeting_consistency_read_service_interruption_and_atomic_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            with self._meeting_consistency_fixture(root) as fixture:
                session, driver, _, _, responses, http = fixture
                for boundary in (driver.session, session.run, http):
                    original = boundary.side_effect
                    for error in (OSError, KeyboardInterrupt):
                        driver.reset_mock()
                        boundary.side_effect = error('synthetic service failure')
                        try:
                            with self.subTest(boundary=boundary, error=error):
                                if error is KeyboardInterrupt:
                                    with self.assertRaises(KeyboardInterrupt):
                                        meeting_consistency.main(['check'])
                                else:
                                    self.assertEqual(meeting_consistency.main(['check']), 1)
                        finally:
                            boundary.side_effect = original
                        driver.close.assert_called_once_with()
                        self.assertIs(boundary.side_effect, original)
                        self.assertEqual(meeting_consistency.main(['check']), 0)
                out = root / 'logs/common/data-integrity/meeting_consistency_check.json'
                old = b'previous meeting report\n'
                for exists in (True, False):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            out.unlink(missing_ok=True)
                            if exists:
                                out.write_bytes(old)
                            with self.subTest(exists=exists, stage=stage, error=error), publication_failure(stage, error):
                                if error is KeyboardInterrupt:
                                    with self.assertRaises(KeyboardInterrupt):
                                        meeting_consistency.main(['check'])
                                else:
                                    self.assertEqual(meeting_consistency.main(['check']), 1)
                            self.assertEqual(out.read_bytes() if out.exists() else None, old if exists else None)
                            self.assertEqual(set(out.parent.iterdir()), {out} if exists else set())
                            self.assertEqual(meeting_consistency.main(['check']), 0)
                            self.assertEqual(json.loads(out.read_text())[0]['vdb_points'], 2)
                self.assertTrue(all(response.closed for response in responses))

    def test_meeting_crc_denied_walk_and_missing_selected_scope_fail_and_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            archive = root / 'RAN1/source/meeting/input.docx'
            archive.parent.mkdir(parents=True)
            with zipfile.ZipFile(archive, 'w') as stream:
                stream.writestr('body.txt', 'synthetic document')
            hidden = archive.parent / 'hidden'
            hidden.mkdir()
            (hidden / 'input.xlsx').write_bytes(archive.read_bytes())
            def tree(kind, *, wg, slot, **kwargs):
                return root / wg / slot
            real_scandir = meeting_crc.os.scandir
            with patch.object(meeting_crc, 'PROJECT_ROOT', root), \
                    patch.object(meeting_crc.axis, 'tree_path', side_effect=tree), \
                    patch.object(meeting_crc, 'seven_zip_reads', side_effect=AssertionError('external CLI denied')), \
                    patch('sys.argv', ['check', '--wg', 'RAN1']), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(meeting_crc.main(), 0)
                for error in (PermissionError, KeyboardInterrupt):
                    def failed(path):
                        if Path(path) == hidden:
                            raise error('synthetic unreadable directory')
                        return real_scandir(path)
                    with self.subTest(error=error), patch.object(meeting_crc.os, 'scandir', side_effect=failed):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                meeting_crc.main()
                        else:
                            self.assertEqual(meeting_crc.main(), 1)
                    self.assertEqual(meeting_crc.main(), 0)
                with patch('sys.argv', ['check', '--wg', 'RAN1', '--wg', 'RAN2']):
                    self.assertEqual(meeting_crc.main(), 1)
                    repaired = root / 'RAN2/source/meeting/input.docx'
                    repaired.parent.mkdir(parents=True)
                    repaired.write_bytes(archive.read_bytes())
                    self.assertEqual(meeting_crc.main(), 0)
                with patch.object(meeting_crc.os, 'listdir', side_effect=PermissionError('synthetic')):
                    self.assertEqual(meeting_crc.main(), 1)
                self.assertEqual(meeting_crc.main(), 0)

    def test_meeting_crc_selection_and_crc_fallback_keep_contract(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, derived = (root / slot / 'meeting' for slot in ('source', 'derived'))
            source.mkdir(parents=True)
            derived.mkdir(parents=True)
            archive = source / 'input.docx'
            with zipfile.ZipFile(archive, 'w') as stream:
                stream.writestr('body.txt', 'synthetic document')
            valid = archive.read_bytes()
            (source / 'plain.pdf').write_bytes(b'plain non-ZIP fixture')
            excluded = [source / 'Docs/tdoc.zip', derived / 'Docs/package/unpacked.docx']
            for path in excluded:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'PK\x03\x04broken')
            direct = derived / 'Docs/direct.xlsx'
            direct.write_bytes(valid)
            def tree(kind, *, slot, **kwargs):
                return root / slot
            with patch.object(meeting_crc, 'PROJECT_ROOT', root), \
                    patch.object(meeting_crc.axis, 'tree_path', side_effect=tree), \
                    patch.object(meeting_crc, 'seven_zip_reads', return_value=False) as fallback:
                self.assertEqual(meeting_crc.scan('RAN1'), (2, []))
                fallback.assert_not_called()
                archive.write_bytes(valid.replace(b'synthetic document', b'Synthetic document', 1))
                count, bad = meeting_crc.scan('RAN1')
                self.assertEqual(count, 2)
                self.assertEqual(len(bad), 1)
                self.assertIn('CRC', bad[0][1])
                fallback.assert_called_once_with(archive)
                fallback.return_value = True
                self.assertEqual(meeting_crc.scan('RAN1'), (2, []))
                archive.write_bytes(valid)
                self.assertEqual(meeting_crc.scan('RAN1'), (2, []))
            for result, expected in ((SimpleNamespace(returncode=0), True),
                                     (SimpleNamespace(returncode=1), False),
                                     (OSError('missing 7z'), False),
                                     (meeting_crc.subprocess.TimeoutExpired('fixture', 600), False)):
                kwargs = {'side_effect': result} if isinstance(result, BaseException) else {'return_value': result}
                with self.subTest(result=result), patch.object(meeting_crc.subprocess, 'run', **kwargs):
                    self.assertEqual(meeting_crc.seven_zip_reads(archive), expected)

    @contextlib.contextmanager
    def _tdoc_identity_fixture(self, root):
        driver, session = Mock(), Mock()
        driver.session.return_value.__enter__ = Mock(return_value=session)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        session.run.return_value.single.return_value = {'c': 1}
        predicates = {name: Mock(return_value=[]) for name in (
            'noncanonical_numbers', 'stale_nodes', 'drifted_anchor_keys',
            'parallel_presented_at')}
        with patch.multiple(tdoc_identity, PROJECT_ROOT=root, BOLT_PORTS={'RAN1': 0}), \
                patch.object(tdoc_identity.GraphDatabase, 'driver', return_value=driver), \
                patch.object(tdoc_identity.credentials, 'neo4j_auth', return_value=('fixture', 'fixture')), \
                patch.multiple(tdoc_identity.backfill_provenance, **predicates), \
                contextlib.redirect_stdout(io.StringIO()):
            yield session, driver, predicates

    def test_tdoc_identity_actual_aggregate_and_invariants(self):
        with tempfile.TemporaryDirectory() as name, \
                self._tdoc_identity_fixture(Path(name)) as (session, driver, predicates):
            for total in (True, False, -1, 1.5, '1', None, 0, 1):
                with self.subTest(total=repr(total)):
                    session.run.return_value.single.return_value = {'c': total}
                    driver.reset_mock()
                    self.assertEqual(tdoc_identity.main(['check', '--wg', 'RAN1']),
                                     0 if type(total) is int and total > 0 else 1)
                    driver.close.assert_called_once_with()
                    driver.session.assert_called_once_with(default_access_mode='READ')
            session.run.return_value.single.return_value = {'c': 1}
            defects = {
                'noncanonical_numbers': ['bad number'],
                'stale_nodes': [dict(name='old', twin='new', verdict='stale', reason='', edges=[])],
                'drifted_anchor_keys': [dict(key='old', number='new', fixable=True)],
                'parallel_presented_at': [dict(name='tdoc', meeting='m', verdict='duplicate', reason='')],
            }
            for predicate, rows in defects.items():
                with self.subTest(predicate=predicate):
                    predicates[predicate].return_value = rows
                    self.assertEqual(tdoc_identity.main(['check']), 1)
                    predicates[predicate].return_value = []
                    self.assertEqual(tdoc_identity.main(['check']), 0)

    def test_tdoc_identity_session_and_query_failure_close_and_retry(self):
        with tempfile.TemporaryDirectory() as name, \
                self._tdoc_identity_fixture(Path(name)) as (session, driver, predicates):
            for boundary in (driver.session, session.run, predicates['stale_nodes']):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(boundary=boundary, error=error):
                        driver.reset_mock()
                        boundary.side_effect = error('synthetic observation failure')
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                tdoc_identity.main(['check'])
                        else:
                            self.assertEqual(tdoc_identity.main(['check']), 1)
                        driver.close.assert_called_once_with()
                        boundary.side_effect = None
                        self.assertEqual(tdoc_identity.main(['check']), 0)

    def test_tdoc_identity_atomic_publication_preserves_previous_report_and_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            out = root / 'logs/common/data-integrity/kg_tdoc_identity_check.json'
            out.parent.mkdir(parents=True)
            old = b'previous observation\n'
            with self._tdoc_identity_fixture(root) as (_, driver, _):
                for exists in (False, True):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            with self.subTest(exists=exists, stage=stage, error=error):
                                out.unlink(missing_ok=True)
                                if exists:
                                    out.write_bytes(old)
                                driver.reset_mock()
                                with publication_failure(stage, error):
                                    if error is KeyboardInterrupt:
                                        with self.assertRaises(KeyboardInterrupt):
                                            tdoc_identity.main(['check'])
                                    else:
                                        self.assertEqual(tdoc_identity.main(['check']), 1)
                                driver.close.assert_called_once_with()
                                self.assertEqual(out.read_bytes() if out.exists() else None,
                                                 old if exists else None)
                                self.assertEqual(set(out.parent.iterdir()), {out} if exists else set())
                                self.assertEqual(tdoc_identity.main(['check']), 0)
                                self.assertEqual(json.loads(out.read_text())[0]['tdocs'], 1)
                                self.assertEqual(set(out.parent.iterdir()), {out})

    def test_output_parity_jsonld_identity_and_input_failure_recovery(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            phase1, phase2 = root / 'phase1', root / 'phase2'
            phase1.mkdir()
            phase2.mkdir()
            meetings, tdocs = phase1 / 'meetings.jsonld', phase1 / 'tdocs.jsonld'
            good_meetings = {'@graph': [{'@id': 'm'}]}
            good_tdocs = {'@graph': [{'@id': 't', 'presentedAt': 'm'}]}
            baseline = root / 'baseline.json'
            old = b'{"known":{"RAN1":{}}}\n'
            kg = dict(meetings={'m'}, tdocs={'t': ('m', 'fixture')}, stale=[], missing=[],
                      reported=set(), report_missing=[], report_only=0)
            def reset():
                meetings.write_text(json.dumps(good_meetings))
                tdocs.write_text(json.dumps(good_tdocs))
                baseline.write_bytes(old)
            def tree(kind, *, phase, **kwargs):
                return phase1 if phase == 1 else phase2
            with patch.multiple(output_parity, PROJECT_ROOT=root, BASELINE=baseline,
                                BOLT_PORTS={'RAN1': 0}), \
                    patch.object(output_parity.axis, 'tree_path', side_effect=tree), \
                    patch.object(output_parity, 'kg_side', return_value=kg), \
                    contextlib.redirect_stdout(io.StringIO()):
                reset()
                with patch('sys.argv', ['check']):
                    self.assertEqual(output_parity.main(), 0)
                for bad in (b'broken', b'\xff', b'{}', b'[]', b'{"@graph":{}}',
                            b'{"@graph":[1]}', b'{"@graph":[{"@id":true}]}',
                            b'{"@graph":[{"@id":""}]}',
                            b'{"@graph":[{"@id":"m"},{"@id":"m"}]}'):
                    for args in (['check'], ['check', '--freeze']):
                        reset()
                        meetings.write_bytes(bad)
                        with self.subTest(bad=bad, args=args), patch('sys.argv', args):
                            self.assertEqual(output_parity.main(), 1)
                        self.assertEqual(baseline.read_bytes(), old)
                for bad in ({'@graph': [{'@id': 't'}]},
                            {'@graph': [{'@id': 't', 'presentedAt': True}]},
                            {'@graph': [{'@id': 't', 'presentedAt': ' '}]}):
                    reset()
                    tdocs.write_text(json.dumps(bad))
                    with patch('sys.argv', ['check', '--freeze']):
                        self.assertEqual(output_parity.main(), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                reset()
                tdocs.unlink()
                with patch('sys.argv', ['check', '--freeze']):
                    self.assertEqual(output_parity.main(), 1)
                self.assertEqual(baseline.read_bytes(), old)
                reset()
                report = phase2 / 'summaries.jsonld'
                report.write_text('{"@graph":[1]}')
                with patch('sys.argv', ['check', '--freeze']):
                    self.assertEqual(output_parity.main(), 1)
                self.assertEqual(baseline.read_bytes(), old)
                report.unlink()
                with patch('sys.argv', ['check']):
                    self.assertEqual(output_parity.main(), 0)

    def _parity_baseline_shape(self, module, identity_class, observed):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            baseline = root / 'baseline.json'
            with patch.multiple(module, PROJECT_ROOT=root, BASELINE=baseline), \
                    patch.object(module, 'survey', return_value=observed), \
                    patch('sys.argv', ['check']), contextlib.redirect_stdout(io.StringIO()):
                for bad in (b'broken', b'\xff', b'[]', b'{}',
                            b'{"known":{"RAN1":[]}}',
                            b'{"known":{"RAN1":{"unknown_class":["lost"]}}}',
                            b'{"known":{"RAN1":{"tdoc_absent":true}}}',
                            b'{"known":{"RAN1":{"tdoc_absent":[true]}}}',
                            b'{"known":{"RAN1":{"tdoc_absent":[" "]}}}',
                            b'{"known":{"RAN1":{"tdoc_absent":["t","t"]}}}',
                            b'{"known":{"RAN1":{},"RAN2":{}}}', b'{"known":{}}',
                            b'{"known":{"RAN1":{"tdoc_absent":["missing"]}}}'):
                    bad = bad.replace(b'tdoc_absent', identity_class.encode())
                    baseline.write_bytes(bad)
                    with self.subTest(bad=bad):
                        self.assertEqual(module.main(), 1)
                    self.assertEqual(baseline.read_bytes(), bad)
                baseline.write_text('{"known":{"RAN1":{}}}')
                self.assertEqual(module.main(), 0)

    def test_output_parity_baseline_shape_and_wg_coverage(self):
        self._parity_baseline_shape(output_parity, 'tdoc_absent', ({'RAN1': {}}, []))

    def test_parsed_parity_baseline_shape_and_wg_coverage(self):
        self._parity_baseline_shape(parsed_parity, 'absent', {'RAN1': {}})

    def _parity_atomic_publication(self, module, observed):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            baseline = root / 'baseline.json'
            old = b'previous bytes\n'
            with patch.multiple(module, PROJECT_ROOT=root, BASELINE=baseline), \
                    patch.object(module, 'survey', return_value=observed), \
                    patch('sys.argv', ['check', '--freeze']), contextlib.redirect_stdout(io.StringIO()):
                for exists in (True, False):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            baseline.unlink(missing_ok=True)
                            if exists:
                                baseline.write_bytes(old)
                            with self.subTest(exists=exists, stage=stage, error=error.__name__), \
                                    publication_failure(stage, error):
                                if error is KeyboardInterrupt:
                                    with self.assertRaises(KeyboardInterrupt):
                                        module.main()
                                else:
                                    self.assertEqual(module.main(), 1)
                            self.assertEqual(baseline.read_bytes() if baseline.exists() else None,
                                             old if exists else None)
                            self.assertFalse(list(root.glob('.*.tmp')))
                            self.assertEqual(module.main(), 0)
                            self.assertEqual(json.loads(baseline.read_text()), {'known': {'RAN1': {}}})

    def test_output_parity_atomic_failure_preserves_baseline_and_retries(self):
        self._parity_atomic_publication(output_parity, ({'RAN1': {}}, []))

    def test_parsed_parity_atomic_failure_preserves_baseline_and_retries(self):
        self._parity_atomic_publication(parsed_parity, {'RAN1': {}})

    def test_output_parity_read_session_closes_on_errors_and_interruption(self):
        class Result(list):
            def single(self):
                return self[0]
            def data(self):
                return list(self)
        def rows(query):
            if 'elementId(t) AS node' in query:
                return Result([{'tdoc': 'R1-1', 'meeting': 'RAN1#1', 'node': 'n1'}])
            if 'MATCH (m:Meeting) RETURN' in query:
                return Result([{'id': 'm'}])
            if 'RETURN t.id AS id, t._presentedAt' in query:
                return Result([{'id': 't', 'declared': 'm', 'by': None}])
            return Result([{'c': 0}]) if 'RETURN count(*) AS c' in query else Result()
        session = SimpleNamespace(run=Mock(side_effect=rows))
        driver = SimpleNamespace(session=Mock(return_value=contextlib.nullcontext(session)), close=Mock())
        for module, method, expected in (
                (output_parity, output_parity.kg_side, {'m'}),
                (parsed_parity, parsed_parity.kg_meetings, {'ran11': {'R1-1'}})):
            with patch.object(module.GraphDatabase, 'driver', return_value=driver), \
                    patch.object(module.credentials, 'neo4j_password', return_value='fixture'):
                def read():
                    result = method('RAN1')
                    return result['meetings'] if module is output_parity else result[0]
                driver.close.reset_mock()
                self.assertEqual(read(), expected)
                driver.session.assert_called_with(default_access_mode=module.READ_ACCESS)
                driver.close.assert_called_once()
                for stage in ('session', 'query'):
                    for error in (OSError, KeyboardInterrupt):
                        driver.close.reset_mock()
                        target, attribute = (driver, 'session') if stage == 'session' else (session, 'run')
                        with self.subTest(module=module.__name__, stage=stage, error=error.__name__), \
                                patch.object(target, attribute, side_effect=error('synthetic')), \
                                self.assertRaises(error):
                            read()
                        driver.close.assert_called_once()
                        driver.close.reset_mock()
                        self.assertEqual(read(), expected)
                        driver.close.assert_called_once()

    def test_parsed_parity_missing_unreadable_and_empty_scope_recovery(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            parsed = root / 'parsed'
            folder = parsed / 'RAN1' / 'RAN1#1' / 'R1-1'
            baseline = root / 'baseline.json'
            old = b'{"known":{"RAN1":{}}}\n'
            baseline.write_bytes(old)
            with patch.multiple(parsed_parity, PROJECT_ROOT=root, BASELINE=baseline,
                                PARSED_ROOT=parsed, BOLT_PORTS={'RAN1': 0}), \
                    patch.object(parsed_parity, 'kg_meetings', return_value=({'ran11': {'R1-1'}}, {})) as kg, \
                    contextlib.redirect_stdout(io.StringIO()):
                for args in (['check'], ['check', '--freeze']):
                    with patch('sys.argv', args):
                        self.assertEqual(parsed_parity.main(), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                    kg.assert_not_called()
                folder.mkdir(parents=True)
                with patch('sys.argv', ['check']):
                    self.assertEqual(parsed_parity.main(), 0)
                real_iter = Path.iterdir
                for error in (PermissionError, KeyboardInterrupt):
                    def denied(path):
                        if path == folder.parent:
                            raise error('synthetic unreadable meeting')
                        return real_iter(path)
                    with patch.object(Path, 'iterdir', denied), patch('sys.argv', ['check', '--freeze']):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                parsed_parity.main()
                        else:
                            self.assertEqual(parsed_parity.main(), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                    with patch('sys.argv', ['check']):
                        self.assertEqual(parsed_parity.main(), 0)
                # 다른 WG에 자료가 있어도 빈 WG의 관측을 완료로 세지 않는다.
                with patch.object(parsed_parity, 'BOLT_PORTS', {'RAN1': 0, 'RAN2': 0}), \
                        patch.object(parsed_parity, 'parsed_meetings', side_effect=[({'ran11': {'R1-1'}}, {}), ({}, {})]), \
                        patch('sys.argv', ['check', '--freeze']):
                    self.assertEqual(parsed_parity.main(), 1)
                self.assertEqual(baseline.read_bytes(), old)

    def test_parsed_parity_attachment_requires_matching_header_and_package_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            parsed = root / 'parsed'
            unit = 'R1-1x'
            output = parsed / 'RAN1' / 'RAN1#1' / unit / 'chunks.json'
            output.parent.mkdir(parents=True)
            header = dict(tdocNumber=unit, meetingId='RAN1#1',
                          metadata=dict(tdocNumber=unit, meetingId='RAN1#1'), chunks=[])
            output.write_text(json.dumps(header, indent=2))
            corpus = root / 'corpus'
            docs = corpus / 'RAN1#1' / 'Docs'
            direct, parent = docs / unit, docs / 'R1-1'
            source = direct / 'body.docx'
            nested = parent / unit / source.name
            source.parent.mkdir(parents=True)
            nested.parent.mkdir(parents=True)
            source.write_bytes(b'synthetic selected document')
            nested.write_bytes(source.read_bytes())
            parser = SimpleNamespace(convert_meeting_id=lambda name, wg: name,
                                     tdoc_number_of=lambda name: name,
                                     tdoc_dir_for=lambda base, name: base / name,
                                     tdoc_documents=lambda path: [path / 'body.docx'])
            owners = {'R1-1': {'node': {'ran11'}}}
            with patch.object(parsed_parity, 'PARSED_ROOT', parsed), \
                    patch.object(parsed_parity, '_phase6_parser', return_value=parser), \
                    patch.object(parsed_parity.axis, 'tree_path', return_value=corpus):
                self.assertEqual(parsed_parity.attachment_owner('RAN1', 'ran11', unit, owners)[0], 'R1-1')
                nested.write_bytes(b'different bytes')
                self.assertIsNone(parsed_parity.attachment_owner('RAN1', 'ran11', unit, owners)[0])
                nested.write_bytes(source.read_bytes())
                for bad in (b'broken', b'\xff', b'{"chunks":[]}'):
                    output.write_bytes(bad)
                    self.assertIsNone(parsed_parity.attachment_owner('RAN1', 'ran11', unit, owners)[0])
                output.write_text(json.dumps(header, indent=2))
                for bad_owners in ({}, {'R1-1': {'node': {'other'}}},
                                   {'R1-1': {'n1': {'ran11'}, 'n2': {'ran11'}}}):
                    self.assertIsNone(parsed_parity.attachment_owner('RAN1', 'ran11', unit, bad_owners)[0])
                with patch.object(parsed_parity, '_file_sha', side_effect=KeyboardInterrupt), \
                        self.assertRaises(KeyboardInterrupt):
                    parsed_parity.attachment_owner('RAN1', 'ran11', unit, owners)
                self.assertEqual(parsed_parity.attachment_owner('RAN1', 'ran11', unit, owners)[0], 'R1-1')

    def test_unreadable_document_neither_passes_nor_overwrites_baseline(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            docs = root / 'docs'
            docs.mkdir()
            document = docs / 'guide.md'
            document.write_bytes(b'\xff')
            baseline = root / 'baseline.json'
            baseline.write_text('previous baseline')
            for arguments in (['check'], ['check', '--strict'], ['check', '--write-baseline']):
                with (patch.object(inline_dates, 'PROJECT_ROOT', root),
                      patch.object(inline_dates, 'DOCS_DIR', docs),
                      patch.object(inline_dates, 'BASELINE_PATH', baseline),
                      patch('sys.argv', arguments), contextlib.redirect_stdout(io.StringIO())):
                    self.assertEqual(inline_dates.main(), 1)
                self.assertEqual(baseline.read_text(), 'previous baseline')

    def test_document_fences_preserve_nested_shorter_fences_and_tildes(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            document = root / 'guide.md'
            source = '~~~~python\nExample 2000-01-01\n~~~\nExample 2000-01-02\n~~~~\n'
            source += '````markdown\n```python\nExample 2000-01-03\n```\n````\n'
            source += 'Outside 2000-01-04\n'
            document.write_text(source)
            with patch.object(inline_dates, 'PROJECT_ROOT', root):
                violations, _ = inline_dates.scan_file(document)
            self.assertEqual(len(violations), 1)
            self.assertIn('2000-01-04', violations[0]['key'])

    def test_date_baseline_failure_preserves_previous_and_allows_retry(self):
        from common import atomic_io
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            docs = root / 'docs'
            docs.mkdir()
            (docs / 'guide.md').write_text('Current status 2000-01-04\n')
            baseline = root / 'baseline.json'
            previous = '{"keys":["retained"]}\n'
            for stage in ('fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    baseline.write_text(previous)
                    with self.subTest(stage=stage, error=error.__name__), \
                            patch.multiple(inline_dates, PROJECT_ROOT=root, DOCS_DIR=docs,
                                           BASELINE_PATH=baseline), \
                            patch('sys.argv', ['check', '--write-baseline']), \
                            contextlib.redirect_stdout(io.StringIO()):
                        with patch.object(atomic_io.os, stage, side_effect=error('synthetic')), \
                                self.assertRaises(error):
                            inline_dates.main()
                        self.assertEqual(baseline.read_text(), previous)
                        self.assertFalse(list(root.glob('.*.tmp')))
                        self.assertEqual(inline_dates.main(), 0)
                        keys = json.loads(baseline.read_text())['keys']
                        self.assertEqual(len(keys), 1)
                        self.assertIn('2000-01-04', keys[0])

    def test_date_inline_code_uses_equal_width_and_unescaped_opening(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            document = root / 'guide.md'
            for text, expected in (("Example ``a ` 2000-01-01``.\n", 0),
                                   ("Example ```a `` 2000-01-01```.\n", 0),
                                   (r"Example \`2000-01-01`." + "\n", 1),
                                   ("Example ``2000-01-01`.\n", 1)):
                document.write_text(text)
                with self.subTest(text=text), patch.object(inline_dates, 'PROJECT_ROOT', root):
                    self.assertEqual(len(inline_dates.scan_file(document)[0]), expected)

    def test_date_file_allowance_does_not_cover_suffix_siblings(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for relative, expected in (
                    ('docs/common/process/implementation_process.md', 0),
                    ('docs/common/process/implementation_process.md_extra.md', 1),
                    ('docs/publication/release-notes/entry.md', 0),
                    ('docs/publication/release-notes-copy/entry.md', 1)):
                document = root / relative
                document.parent.mkdir(parents=True, exist_ok=True)
                document.write_text('Current status 2000-01-01\n')
                with self.subTest(path=relative), patch.object(inline_dates, 'PROJECT_ROOT', root):
                    self.assertEqual(len(inline_dates.scan_file(document)[0]), expected)

    def test_empty_input_coverage_neither_passes_nor_freezes(self):
        empty = dict(ready=True, absent=[], union=0, produced=0, owners={}, non_tdoc=0, unreadable=[])
        with tempfile.TemporaryDirectory() as name:
            baseline = Path(name) / "baseline.json"
            baseline.write_text('{"absent": {}}')
            for arguments in (["check"], ["check", "--freeze"]):
                with patch.object(coverage, "WGS", ["RAN1"]), \
                     patch.object(coverage, "scan", return_value=empty), patch.object(coverage, "BASELINE", baseline), \
                     patch("sys.argv", arguments), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(coverage.main(), 1)
                self.assertEqual(baseline.read_text(), '{"absent": {}}')
            with patch.object(coverage, "WGS", ["RAN1"]), \
                 patch.object(coverage, "scan", return_value={**empty, "union": 1, "produced": 1}), \
                 patch.object(coverage, "BASELINE", baseline), patch("sys.argv", ["check"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(coverage.main(), 0)

    def test_empty_kg_surveys_are_not_successful_measurements(self):
        no_absence = {key: [] for key in absence.CLASSES}
        scale = {key: 0 for key in ("physical", "listed", "kg", "parsed", "nonstandard", "unreadable")}
        with patch.object(absence, "WGS", ["RAN1"]), patch.object(
                absence, "survey_wg", return_value=(no_absence, scale)), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "0건"):
                absence.survey()
        with patch.object(parsed_parity, "BOLT_PORTS", {"RAN1": 0}), \
             patch.object(parsed_parity, "kg_meetings", return_value=({}, {})), \
             patch.object(parsed_parity, "parsed_meetings", return_value=({}, {})), \
             contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "0건"):
                parsed_parity.survey()
        with patch.object(output_parity, "BOLT_PORTS", {"RAN1": 0}), \
             patch.object(output_parity, "output_side", return_value=None), \
             contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "0건"):
                output_parity.survey()

    def test_failed_kg_observation_preserves_baselines_in_normal_and_freeze_modes(self):
        with tempfile.TemporaryDirectory() as name:
            for module in (absence, parsed_parity, output_parity):
                baseline = Path(name) / "baseline.json"
                baseline.write_text("previous baseline")
                for arguments in (["check"], ["check", "--freeze"]):
                    with patch.object(module, "survey", side_effect=RuntimeError("0건")), \
                         patch.object(module, "BASELINE", baseline), patch("sys.argv", arguments), \
                         contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(module.main(), 1)
                    self.assertEqual(baseline.read_text(), "previous baseline")

    def test_one_parsed_document_is_still_a_valid_observation(self):
        with patch.object(parsed_parity, "BOLT_PORTS", {"RAN1": 0}), \
             patch.object(parsed_parity, "kg_meetings", return_value=({"m": {"R1-1"}}, {})), \
             patch.object(parsed_parity, "parsed_meetings", return_value=({"m": {"R1-1"}}, {})), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(parsed_parity.survey(), {"RAN1": {}})
        with tempfile.TemporaryDirectory() as name:
            where, empty, unread, collisions = vector_parity.scan_tree(Path(name))
            self.assertFalse(where or empty or collisions)
            self.assertEqual(len(unread), 1)

    def test_empty_promotion_observation_preserves_baseline(self):
        result = dict(ready=True, corpus=0, produced=0, lost={}, hollow=[], unreadable_names=[])
        child = SimpleNamespace(returncode=0, stdout=promotion.RESULT_MARK + json.dumps(result), stderr="")
        with tempfile.TemporaryDirectory() as name:
            baseline = Path(name) / "baseline.json"
            baseline.write_text("previous baseline")
            for arguments in (["check"], ["check", "--freeze"]):
                with patch.object(promotion, "WGS", ["RAN1"]), \
                     patch.object(promotion.subprocess, "run", return_value=child), \
                     patch.object(promotion, "BASELINE", baseline), patch("sys.argv", arguments), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(promotion.main(), 1)
                self.assertEqual(baseline.read_text(), "previous baseline")

    def test_promotion_outputs_parse_all_meetings_and_reject_unreadable_shapes(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            meetings, tdocs = root / 'meetings.jsonld', root / 'tdocs.jsonld'
            graph = [{'@id': f'tdoc:meeting/RAN1_{n}',
                      'tdoc:meetingNumber': f'RAN1#{n}'} for n in (1, 2)]
            meetings.write_text(json.dumps({'@graph': graph}))
            valid = {'@graph': [{'presentedAt': n['@id']} for n in graph]}
            with patch.object(promotion, 'phase1_instances', return_value=root):
                for indent in (None, 2):
                    tdocs.write_text(json.dumps(valid, indent=indent))
                    self.assertEqual(promotion.produced_meetings('RAN1'), {'RAN1#1', 'RAN1#2'})
                for data in (b'broken', b'\xff', b'{}', b'{"@graph":[1]}',
                             b'{"@graph":[{"presentedAt":true}]}'):
                    tdocs.write_bytes(data)
                    with self.subTest(data=data), self.assertRaises((ValueError, UnicodeError)):
                        promotion.produced_meetings('RAN1')
                tdocs.unlink()
                with self.assertRaises(ValueError):
                    promotion.produced_meetings('RAN1')
                meetings.unlink()
                self.assertIsNone(promotion.produced_meetings('RAN1'))

    def test_promotion_baseline_atomic_failures_retry_and_child_contract(self):
        result = dict(ready=True, corpus=1, produced=0, lost={'RAN1#3': 1},
                      hollow=[], unreadable_names=[])
        child = SimpleNamespace(returncode=0, stdout=promotion.RESULT_MARK + json.dumps(result), stderr='')
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            baseline = root / 'baseline.json'
            old = b'{"unpromoted":{"RAN1":{"RAN1#3":"retained reason"}}}\n'
            with patch.multiple(promotion, PROJECT_ROOT=root, BASELINE=baseline, WGS=['RAN1']), \
                    patch.object(promotion.subprocess, 'run', return_value=child), \
                    contextlib.redirect_stdout(io.StringIO()):
                for exists in (True, False):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            baseline.unlink(missing_ok=True)
                            if exists:
                                baseline.write_bytes(old)
                            with self.subTest(exists=exists, stage=stage, error=error.__name__), \
                                    patch('sys.argv', ['check', '--freeze']):
                                with publication_failure(stage, error):
                                    if error is KeyboardInterrupt:
                                        with self.assertRaises(KeyboardInterrupt):
                                            promotion.main()
                                    else:
                                        self.assertEqual(promotion.main(), 1)
                                self.assertEqual(baseline.read_bytes() if baseline.exists() else None,
                                                 old if exists else None)
                                self.assertFalse(list(root.glob('.*.tmp')))
                                self.assertEqual(promotion.main(), 0)
                                if not exists:
                                    with patch('sys.argv', ['check']):
                                        self.assertEqual(promotion.main(), 1)
                for bad in ([], {'ready': 1}, {**result, 'corpus': True},
                            {**result, 'lost': {'RAN1#3': -1}}, {**result, 'hollow': 'bad'}):
                    baseline.write_bytes(old)
                    child.stdout = promotion.RESULT_MARK + json.dumps(bad)
                    with patch('sys.argv', ['check', '--freeze']):
                        self.assertEqual(promotion.main(), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                child.stdout = promotion.RESULT_MARK + json.dumps(result)
                for data in (b'[]', b'{}', b'broken', b'\xff',
                             b'{"unpromoted":{"RAN1":{"RAN1#3":""}}}'):
                    baseline.write_bytes(data)
                    with patch('sys.argv', ['check', '--freeze']):
                        self.assertEqual(promotion.main(), 1)
                    self.assertEqual(baseline.read_bytes(), data)
                baseline.write_bytes(old)
                with patch('sys.argv', ['check']):
                    self.assertEqual(promotion.main(), 0)

    def test_promotion_nested_discovery_failure_and_ownership_boundary(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            folder = root / 'derived' / 'TSGR1_1'
            for path in ('Docs/tdoc_list.xlsx', 'Docs/attachment/tdoc_list.xlsx',
                         'Report/package/tdoc_list.xlsx'):
                target = folder / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
            with patch.object(promotion, 'corpus_meetings_root', return_value=root), \
                    patch.object(promotion, 'input_suffixes', return_value=('.xlsx',)):
                found = promotion.corpus_meetings('RAN1')['TSGR1_1']
                self.assertEqual({p.relative_to(folder).as_posix() for p in found},
                                 {'Docs/tdoc_list.xlsx', 'Report/package/tdoc_list.xlsx'})
                original = promotion.os.scandir
                for error in (PermissionError, KeyboardInterrupt):
                    def fail(path):
                        if Path(path).name == 'package':
                            raise error('synthetic discovery error')
                        return original(path)
                    with patch.object(promotion.os, 'scandir', side_effect=fail), \
                            self.assertRaises(error):
                        promotion.corpus_meetings('RAN1')
                self.assertEqual(promotion.corpus_meetings('RAN1')['TSGR1_1'], found)

    def test_workbook_read_failure_is_visible_without_strict(self):
        result = {"wg": "RAN1", "total": 1, "good": 0, "other_sheet": 0,
                  "bad_participant_list": [], "unknown": [],
                  "error": [{"file": "broken.xlsx", "error": "synthetic read failure"}]}
        with tempfile.TemporaryDirectory() as name, patch.object(
                workbooks, "PROJECT_ROOT", Path(name)), patch.object(
                workbooks, "audit_wg", return_value=result), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(workbooks.main(["classify", "--wg", "RAN1"]), 1)
        self.assertIn("broken.xlsx: synthetic read failure", output.getvalue())

    def test_workbook_closes_when_header_reading_fails(self):
        workbook = Mock()
        workbook.sheetnames = ["fixture"]
        workbook.__getitem__ = Mock(side_effect=ValueError("synthetic sheet error"))
        with patch.object(workbooks.openpyxl, "load_workbook", return_value=workbook):
            category, detail = workbooks.classify(Path("fixture.xlsx"))
        self.assertEqual(category, "Error")
        self.assertIn("synthetic sheet error", detail["error"])
        workbook.close.assert_called_once()

    def test_promotion_parser_failure_is_not_hollow_input(self):
        def fail(*args):
            raise ValueError('bad workbook')
        module = SimpleNamespace(process_file=fail, load_company_aliases=lambda: {})
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'source.xlsx'
            path.write_bytes(b'fixture')
            with self.assertRaisesRegex(RuntimeError, 'Cannot measure promoted input'):
                promotion.yield_of(module, path, 'TDoc_List_RAN1_1.xlsx')

    def _promotion_result(self, folders, yields, produced=()):
        path = (promotion.phase1_dir('RAN1') / 'meeting_id.py')
        spec = importlib.util.spec_from_file_location('fixture_real_meeting_id', path)
        meeting_id = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(meeting_id)
        parser = SimpleNamespace()
        calls = []

        def measure(module, path, as_name):
            self.assertIs(module, parser)
            calls.append((path.name, as_name))
            result = yields[path.name]
            if isinstance(result, Exception):
                raise result
            return result

        def load(path, alias):
            return meeting_id if path.name == 'meeting_id.py' else parser

        with patch.object(promotion, '_load', side_effect=load), \
                patch.object(promotion, 'produced_meetings', return_value=set(produced)), \
                patch.object(promotion, 'input_suffixes', return_value=('.xlsx',)), \
                patch.object(promotion, 'corpus_meetings', return_value=folders), \
                patch.object(promotion, 'yield_of', side_effect=measure):
            result = promotion.run_wg('RAN1')
        return result, calls

    def test_folded_promotion_folders_keep_each_original_name(self):
        folders = [('TSGR1_100', [Path('good.xlsx')]),
                   ('TSGR1_100_e', [Path('empty.xlsx')])]
        for ordered in (folders, list(reversed(folders))):
            with self.subTest(order=[folder for folder, _ in ordered]):
                result, calls = self._promotion_result(
                    dict(ordered), {'good.xlsx': 7, 'empty.xlsx': 0})
                self.assertEqual(result['lost'], {'RAN1#100': 7})
                self.assertEqual(result['hollow'], [])
                self.assertEqual(result['corpus'], 2)
                self.assertEqual(calls, [(paths[0].name, f'TDoc_List_{folder}.xlsx')
                                         for folder, paths in ordered])

    def test_folded_promotion_controls_keep_hollow_and_produced_meanings(self):
        cases = [
            ({'TSGR1_100': [Path('good.xlsx')]}, {'good.xlsx': 7}, (), {'RAN1#100': 7}, []),
            ({'TSGR1_100': [Path('empty.xlsx')], 'TSGR1_100_e': [Path('empty_e.xlsx')]},
             {'empty.xlsx': 0, 'empty_e.xlsx': 0}, (), {}, ['RAN1#100']),
            ({'TSGR1_100': [Path('good.xlsx')], 'TSGR1_100_e': [Path('empty.xlsx')]},
             {'good.xlsx': 7, 'empty.xlsx': 0}, ('RAN1#100',), {}, []),
        ]
        for folders, yields, produced, lost, hollow in cases:
            with self.subTest(folders=folders, produced=produced):
                result, calls = self._promotion_result(folders, yields, produced)
                self.assertEqual(result['lost'], lost)
                self.assertEqual(result['hollow'], hollow)
                self.assertEqual(len(calls), 0 if produced else len(folders))

    def test_folded_promotion_parser_failure_stays_visible(self):
        folders = {'TSGR1_100': [Path('broken.xlsx')],
                   'TSGR1_100_e': [Path('empty.xlsx')]}
        with self.assertRaisesRegex(RuntimeError, 'broken canonical candidate'):
            self._promotion_result(folders, {'broken.xlsx': RuntimeError(
                'broken canonical candidate'), 'empty.xlsx': 0})

    def test_unreadable_workbook_blocks_freezing(self):
        report = dict(ready=True, absent=[], union=0, produced=0, owners={}, non_tdoc=0,
                      unreadable=['broken.xlsx'])
        with tempfile.TemporaryDirectory() as name:
            baseline = Path(name)/'baseline.json'
            with patch.object(coverage, 'WGS', ['RAN1']), patch.object(coverage, 'scan', return_value=report), \
                    patch.object(coverage, 'BASELINE', baseline), patch('sys.argv', ['check', '--freeze']), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(coverage.main(), 1)
            self.assertFalse(baseline.exists())

    def test_unreadable_list_blocks_absence_classification(self):
        with patch.object(absence, 'physical_tdocs', return_value=({}, {}, 0)), \
                patch.object(absence.coverage, 'per_file_tdocs', return_value=({}, ['broken.xlsx'], 0)):
            with self.assertRaisesRegex(RuntimeError, 'prevent absence classification'):
                absence.survey_wg('RAN1')

    def test_two_hubs_with_the_same_id_are_detected(self):
        driver = Mock()
        driver.session.return_value.__enter__ = Mock(return_value=driver)
        driver.session.return_value.__exit__ = Mock(return_value=False)
        driver.run.return_value = [dict(specNumber='38.331', id='tdoc:spec/38_331', eid=str(i)) for i in (1,2)]
        with patch.object(hubs.GraphDatabase, 'driver', return_value=driver):
            self.assertEqual(hubs.check_wg('RAN1')['split'], ['38.331'])

    def test_vanished_baseline_class_fails_strict(self):
        path = Path(__file__).parents[3]/'scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py'
        spec = importlib.util.spec_from_file_location('fixture_classtype_audit', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = {'ran1_ts_sections': {'total': 10, 'classTypes': {'(unset)': 10}}}
        with patch.object(module, 'QdrantClient'), patch.object(module, 'audit_qdrant', return_value=result), \
                patch('sys.argv', ['audit', '--strict', '--qdrant-only']), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            module.main()
        self.assertEqual(stopped.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
