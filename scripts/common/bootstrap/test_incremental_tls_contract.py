#!/usr/bin/env python3
"""5 WG 증분 수집기의 TLS 설정과 실제 requests 인자 계약을 검사한다.

Spec: docs/common/process/internal_install_guide.md 회사 인증서 설정.
Ontology: 해당 없음 (전송 설정; 기존 CQ와 데이터 판정은 유지).
Cycle: 설정 로드 → HTTP 호출 인자 확인 → 가짜 응답 처리.
배경: 변수로 전달한 False도 외부 수집기의 인증서 검증을 끄지 못한다.
사용: python3 -B -m unittest discover -s scripts/common/bootstrap -p test_incremental_tls_contract.py -v
LLM·실제 네트워크·DB 호출: 없음. 임시 합성 ZIP만 생성·해제한다.
"""
from contextlib import ExitStack
import ast
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import zipfile

import requests

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').is_dir())
sys.path.insert(0, str(ROOT / 'scripts/common/common'))
from axis import tree_path
from tls_policy import aria2_tls_options, require_tls_verification


def load(path, name, package=False):
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=[str(path.parent)] if package else None)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class IncrementalTLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_path = list(sys.path)
        cls.addClassCleanup(lambda: sys.path.__setitem__(slice(None), cls.original_path))
        cls.addClassCleanup(lambda: [sys.modules.pop(name, None) for name in list(sys.modules)
                                    if name.startswith('_tls_fixture_')])
        cls.modules = {}
        # Config imports keep their original dotenv behavior in production. Fixtures do not
        # read a developer .env and provide credentials only to the config parser below.
        with patch('dotenv.load_dotenv', return_value=False):
            for wg in (f'RAN{i}' for i in range(1, 6)):
                base = tree_path('scripts', wg=wg, root=ROOT)
                prefix = f'_tls_fixture_{wg}'
                p10 = base / 'phase-10/core'
                p10_package = load(p10 / '__init__.py', prefix + '_p10', True)
                config = load(p10 / 'config_loader.py', prefix + '_p10.config_loader')
                detector = load(p10 / 'change_detector.py', prefix + '_p10.change_detector')
                with patch.dict(sys.modules, {'core': p10_package, 'core.config_loader': config,
                        'core.minutes_recognizer': detector.minutes_recognizer}):
                    download = load(base / 'phase-10/data-collection/01_download_meeting.py',
                                    prefix + '_download')
                p11 = base / 'phase-11/core'
                package = load(p11 / '__init__.py', prefix + '_p11', True)
                extended = load(p11 / 'config_ext.py', prefix + '_p11.config_ext')
                scanner = load(p11 / 'ftp_scanner.py', prefix + '_p11.ftp_scanner')
                with patch.dict(sys.modules, {'core': package, 'core.config_ext': extended}):
                    collector = load(base / 'phase-11/tasks/cr_collect.py', prefix + '_cr_collect')
                cls.modules[wg] = SimpleNamespace(config=config, extended=extended,
                    detector=detector, scanner=scanner, collector=collector,
                    download=download, base=base)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-tls-fixture-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch('requests.sessions.Session.request',
                                  side_effect=AssertionError('Fixture attempted real HTTP')))

    def load_config(self, item, data, phase):
        path = self.directory / 'config.json'
        path.write_text(json.dumps(data))
        with patch.object(item.config.credentials, 'secret', return_value='fixture-only'):
            cls = item.config.PipelineConfig if phase == 10 else item.extended.Phase11Config
            return cls.load(path)

    @staticmethod
    def response(text='<a href="38211-j00.zip">file</a>', body=b''):
        response = MagicMock()
        response.text, response.status_code = text, 200
        response.iter_content.return_value = [body]
        response.__enter__.return_value = response
        return response

    @staticmethod
    def zip_bytes():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('38211-j00.docx', b'fixture-only-document-bytes')
        return buffer.getvalue()

    def test_only_literal_true_is_accepted(self):
        self.assertIs(require_tls_verification(), True)
        for value in (False, None, 0, 1, '', 'false', 'true', '/company/ca.pem', [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                require_tls_verification(value)

    def test_all_wg_shipped_configs_and_missing_keys_verify_tls(self):
        for wg, item in self.modules.items():
            data = json.loads((item.base / 'phase-10/config/pipeline_config.json').read_text())
            with self.subTest(wg=wg):
                self.assertIs(data['ftp']['verify_ssl'], True)
                for phase in (10, 11):
                    self.assertIs(self.load_config(item, data, phase).ftp_verify_ssl, True)
                    minimal = {'scope': {'wg': wg}}
                    self.assertIs(self.load_config(item, minimal, phase).ftp_verify_ssl, True)
                self.assertIs(item.config.PipelineConfig().ftp_verify_ssl, True)
                self.assertIs(item.extended.Phase11Config().ftp_verify_ssl, True)

    def test_explicit_invalid_config_and_constructor_values_are_rejected(self):
        for wg, item in self.modules.items():
            for invalid in (False, None, 0, 'false'):
                with self.subTest(wg=wg, invalid=invalid):
                    for phase in (10, 11):
                        with self.assertRaises(ValueError):
                            self.load_config(item, {'scope': {'wg': wg}, 'ftp': {'verify_ssl': invalid}}, phase)
                    with self.assertRaises(ValueError):
                        self.load_config(item, {'phase11': {'ftp': {'verify_ssl': invalid}}}, 11)
                    for cls in (item.config.PipelineConfig, item.extended.Phase11Config):
                        with self.assertRaises(ValueError): cls(ftp_verify_ssl=invalid)
                    for cls in (item.scanner.FTPScanner, item.collector.TSGDownloader):
                        with self.assertRaises(ValueError): cls('https://example.com/', verify_ssl=invalid)

    def test_loaded_config_reaches_detector_scanner_and_collector_requests_as_true(self):
        for wg, item in self.modules.items():
            config = self.load_config(item, {'scope': {'wg': wg}}, 11)
            detector = item.detector.ChangeDetector(config.base, None)
            scanner = item.scanner.FTPScanner(config.ftp_root_url, verify_ssl=config.ftp_verify_ssl)
            collector = item.collector.TSGDownloader(config.cr_tsg_ftp_url, verify_ssl=config.ftp_verify_ssl)
            with self.subTest(wg=wg), \
                 patch.object(detector._session, 'get', return_value=self.response('')) as dget, \
                 patch.object(scanner._session, 'get', return_value=self.response()) as sget, \
                 patch.object(scanner._session, 'head', return_value=self.response()) as shead, \
                 patch.object(collector._session, 'get', return_value=self.response(
                     "<script>window.location.href='https://example.com/fixture.zip'</script>")) as cget:
                self.assertEqual(detector._list_entries('https://example.com/'), (set(), set()))
                self.assertEqual(scanner._fetch_directory('38.211'), ['38211-j00.zip'])
                self.assertTrue(scanner.check_connectivity())
                self.assertEqual(collector.extract_ftp_url('https://example.com/portal'), 'https://example.com/fixture.zip')
                self.assertTrue(collector.check_tsg_ftp_connectivity())
                for mocked in (dget, sget, shead, cget):
                    self.assertTrue(mocked.called)
                    self.assertTrue(all(call.kwargs['verify'] is True for call in mocked.call_args_list))

    def test_zip_download_paths_also_verify_tls_before_using_fake_bytes(self):
        body = self.zip_bytes()
        for wg, item in self.modules.items():
            scanner = item.scanner.FTPScanner('https://example.com/38_series')
            collector = item.collector.TSGDownloader('https://example.com/TSG_RAN')
            with self.subTest(wg=wg), \
                 patch.object(scanner._session, 'get', return_value=self.response(body=body)) as sget, \
                 patch.object(collector._session, 'get', return_value=self.response(body=body)) as cget:
                first = scanner.download_and_extract('38.211', '38211-j00.zip', self.directory / wg / 'ts')
                second = collector.download_zip('https://example.com/RP-fixture.zip', self.directory / wg / 'cr')
                self.assertEqual(first['status'], 'SUCCESS')
                self.assertEqual(second['status'], 'SUCCESS')
                self.assertIs(sget.call_args.kwargs['verify'], True)
                self.assertIs(cget.call_args.kwargs['verify'], True)

    def test_late_mutation_is_rejected_before_request_and_tls_failure_has_no_false_fallback(self):
        for wg, item in self.modules.items():
            detector = item.detector.ChangeDetector(item.config.PipelineConfig(), None)
            scanner = item.scanner.FTPScanner('https://example.com/')
            collector = item.collector.TSGDownloader('https://example.com/')
            detector._config.ftp_verify_ssl = False
            scanner._verify = collector._verify = False
            for owner, invoke in ((detector, lambda: detector._list_entries('https://example.com/')),
                                  (scanner, lambda: scanner._fetch_directory('38.211')),
                                  (collector, lambda: collector.extract_ftp_url('https://example.com/'))):
                with self.subTest(wg=wg, consumer=type(owner).__name__), \
                     patch.object(owner._session, 'get') as get:
                    with self.assertRaises(ValueError): invoke()
                    get.assert_not_called()
            detector._config.ftp_verify_ssl = True
            scanner._verify = collector._verify = True
            for owner, invoke in ((detector, lambda: detector._list_entries('https://example.com/')),
                                  (scanner, lambda: scanner._fetch_directory('38.211')),
                                  (collector, lambda: collector.extract_ftp_url('https://example.com/'))):
                with patch.object(owner._session, 'get', side_effect=requests.exceptions.SSLError('fixture CA failure')) as get:
                    try: invoke()
                    except requests.exceptions.SSLError: pass
                    self.assertTrue(get.called)
                    self.assertTrue(all(call.kwargs['verify'] is True for call in get.call_args_list))

    def test_requests_environment_ca_selection_remains_standard(self):
        # merge_environment_settings is requests' own selection path; it makes no HTTP call.
        bundle = self.directory / 'approved-ca.pem'
        bundle.write_text('fixture CA path; no TLS handshake performed\n')
        for key in ('REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE'):
            with patch.dict(os.environ, {key: str(bundle)}, clear=True):
                session = requests.Session()
                settings = session.merge_environment_settings('https://example.com/', {}, False,
                                                               require_tls_verification(), None)
                self.assertEqual(settings['verify'], str(bundle))

    def test_all_network_verify_arguments_are_guarded_in_source(self):
        paths = {item.base / relative for item in self.modules.values()
                 for relative in ("phase-10/core/change_detector.py", "phase-11/core/ftp_scanner.py",
                                  "phase-11/tasks/cr_collect.py")}
        paths.add(ROOT / "scripts/tsg/RAN/formal/common/phase-11/phase11_ftp.py")
        paths.add(ROOT / "scripts/tsg/RAN/formal/common/phase-11/phase11_cr_collection.py")
        guarded = set()
        for path in sorted(paths):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Call):
                    for keyword in node.keywords:
                        if keyword.arg == "verify":
                            self.assertIsInstance(keyword.value, ast.Call)
                            self.assertIsInstance(keyword.value.func, ast.Name)
                            self.assertEqual(keyword.value.func.id, "require_tls_verification")
                            guarded.add((path, node.lineno))
        # Each WG detector keeps one callsite; the common CR and FTP collectors
        # contain three each. Every effective request retains its TLS guard.
        self.assertEqual(len(guarded), 11)

    def test_aria2_requires_verification_and_valid_explicit_ca_without_changing_environment(self):
        self.assertEqual(aria2_tls_options({}), ['--check-certificate=true'])
        certificate = self.directory / 'company ca.pem'
        certificate.write_text('fixture-only CA pathname\n')
        for key in ('REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE', 'SSL_CERT_FILE'):
            environment = {key: str(certificate)}
            before = dict(environment)
            self.assertEqual(aria2_tls_options(environment),
                             ['--check-certificate=true', '--ca-certificate=' + str(certificate)])
            self.assertEqual(environment, before)
        with self.assertRaises(ValueError):
            aria2_tls_options({'REQUESTS_CA_BUNDLE': str(self.directory / 'missing-ca.pem')})

    def test_all_ten_actual_aria2_argv_and_manual_instructions_keep_verification(self):
        certificate = self.directory / 'company ca.pem'
        certificate.write_text('fixture-only CA pathname\n')
        destination = self.directory / 'download.zip'
        destination.write_bytes(b'fixture-existing-target')
        for wg, item in self.modules.items():
            with self.subTest(wg=wg), \
                 patch.dict(os.environ, {'REQUESTS_CA_BUNDLE': str(certificate)}, clear=True), \
                 patch.object(item.download.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run, \
                 patch.object(item.download, 'unshare_aria2c_targets', return_value=[]), \
                 patch.object(item.download, 'held_files', return_value={'fixture.zip'}):
                self.assertTrue(item.download.fetch_fresh('https://example.com/fixture.zip', destination))
                self.assertTrue(item.download.run_aria2c(self.directory / 'input.txt',
                    self.directory / 'aria2.log', {'fixture.zip': 'https://example.com/fixture.zip'}, self.directory))
                self.assertEqual(run.call_count, 2)
                for call in run.call_args_list:
                    argv = call.args[0]
                    self.assertEqual(argv.count('--check-certificate=true'), 1)
                    self.assertIn('--ca-certificate=' + str(certificate), argv)
                    self.assertNotIn('--check-certificate=false', argv)
            text = (item.base / 'phase-10/data-collection/01_download_meeting.py').read_text()
            self.assertNotIn('--check-certificate=false', text)
            self.assertEqual(text.count('*aria2_tls_options()'), 3)


if __name__ == '__main__':
    unittest.main()
