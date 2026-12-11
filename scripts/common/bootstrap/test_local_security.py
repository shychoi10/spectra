#!/usr/bin/env python3
"""test_local_security.py — 로컬 배포의 CA 검증과 DB 포트 선언을 검증한다.

Spec: docs/common/process/internal_install_guide.md.
Ontology: 해당 없음 (네트워크 전송과 인프라 선언).
Cycle: 사내 배포 준비.
배경: 회사 CA는 표준 환경변수로 신뢰하고 DB는 로컬 인터페이스에 바인딩한다.
사용: python -m unittest discover -s scripts/common/bootstrap -p test_local_security.py
LLM 호출: 0건. 외부 통신·Docker 실행: 0건.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
import http.server
import importlib.util
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

import httpx
import requests
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())


@contextmanager
def local_tls_environment(**settings):
    """로컬 TLS 요청은 프록시를 거치지 않고, 종료 후 원래 환경을 복원한다."""
    with patch.dict(os.environ):
        for key in tuple(os.environ):
            if key.lower() in {'http_proxy', 'https_proxy', 'all_proxy'}:
                os.environ.pop(key)
        os.environ.update(NO_PROXY='localhost,127.0.0.1', no_proxy='localhost,127.0.0.1')
        os.environ.update(settings)
        yield


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    # Match direct script execution: sibling imports resolve from this script's
    # directory, then the fixture restores the caller's import search path.
    with patch.object(sys, 'path', [str(path.parent), *sys.path]):
        spec.loader.exec_module(module)
    return module


def neo4j_compose_paths():
    axis = load_module('spectra_axis_security_test', ROOT / 'scripts/common/common/axis.py')
    return [path for wg in axis.ALL_PARTITIONS
            for path in axis.tree_path('scripts', wg=wg).glob('phase-*/neo4j/docker-compose.yml')]


class QuietHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'local-ca-test')

    def log_message(self, *args):
        pass


class LocalSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.cert = Path(cls.temp.name) / 'ca.pem'
        key = Path(cls.temp.name) / 'key.pem'
        subprocess.run([
            'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1',
            '-keyout', str(key), '-out', str(cls.cert),
        ], check=True, capture_output=True)
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.cert, key)
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'https://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def test_untrusted_certificate_is_rejected(self):
        with local_tls_environment():
            for key in ('REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE', 'SSL_CERT_FILE', 'SSL_CERT_DIR'):
                os.environ.pop(key, None)
            with self.assertRaises(requests.exceptions.SSLError):
                requests.get(self.url, timeout=3)
            with self.assertRaises(httpx.ConnectError):
                httpx.get(self.url, timeout=3)

    def test_company_ca_environment_is_honored(self):
        with local_tls_environment(REQUESTS_CA_BUNDLE=str(self.cert), SSL_CERT_FILE=str(self.cert)):
            self.assertEqual(requests.get(self.url, timeout=3).text, 'local-ca-test')
            self.assertEqual(httpx.get(self.url, timeout=3).text, 'local-ca-test')

    def test_local_tls_environment_isolates_and_restores_inherited_proxies(self):
        inherited = {key: 'http://127.0.0.1:1' for key in
                     ('http_proxy', 'https_proxy', 'all_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY')}
        inherited.update(no_proxy='unrelated.invalid', NO_PROXY='different.invalid')
        with patch.dict(os.environ, inherited):
            with local_tls_environment(REQUESTS_CA_BUNDLE=str(self.cert), SSL_CERT_FILE=str(self.cert)):
                for key in inherited.keys() - {'no_proxy', 'NO_PROXY'}:
                    self.assertNotIn(key, os.environ)
                self.assertEqual(os.environ['no_proxy'], 'localhost,127.0.0.1')
                self.assertEqual(os.environ['NO_PROXY'], os.environ['no_proxy'])
                self.assertEqual(requests.get(self.url, timeout=3).text, 'local-ca-test')
                self.assertEqual(httpx.get(self.url, timeout=3).text, 'local-ca-test')
            for key, value in inherited.items():
                self.assertEqual(os.environ[key], value)

    def test_spec_urllib_contexts_verify_host_and_forward_standard_company_ca(self):
        folder = ROOT / 'scripts/common/corpus-collection/src/scripts/specs'
        names = ('collect_release_finals', 'verify_completeness_all', 'verify_release_finals')
        ca_directory = Path(self.temp.name) / 'hashed-ca'
        ca_directory.mkdir(exist_ok=True)
        subject_hash = subprocess.run(['openssl', 'x509', '-in', str(self.cert), '-hash', '-noout'],
                                      check=True, text=True, capture_output=True).stdout.strip()
        (ca_directory / f'{subject_hash}.0').symlink_to(self.cert)
        with local_tls_environment(SSL_CERT_FILE=str(self.cert), SSL_CERT_DIR=self.temp.name):
            for name in names:
                path = folder / f'{name}.py'
                context_assignment = next(node for node in ast.walk(ast.parse(path.read_text()))
                    if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == 'CTX' for target in node.targets))
                self.assertEqual(ast.unparse(context_assignment.value), 'ssl.create_default_context()')
                module_name = f'spectra_spec_tls_fixture_{name}'
                module = load_module(module_name, path)
                self.addCleanup(sys.modules.pop, module_name, None)
                self.assertEqual(module.CTX.verify_mode, ssl.CERT_REQUIRED)
                self.assertTrue(module.CTX.check_hostname)
                with module.urllib.request.urlopen(self.url, context=module.CTX, timeout=3) as response:
                    self.assertEqual(response.read(), b'local-ca-test')
                with patch.dict(os.environ, {'SSL_CERT_FILE': str(ca_directory / 'absent.pem'),
                                             'SSL_CERT_DIR': str(ca_directory)}):
                    directory_module_name = module_name + '_directory'
                    directory_module = load_module(directory_module_name, path)
                    self.addCleanup(sys.modules.pop, directory_module_name, None)
                    self.assertEqual(directory_module.CTX.verify_mode, ssl.CERT_REQUIRED)
                    self.assertTrue(directory_module.CTX.check_hostname)
                    with directory_module.urllib.request.urlopen(self.url, context=directory_module.CTX,
                                                                 timeout=3) as response:
                        self.assertEqual(response.read(), b'local-ca-test')
                response = MagicMock()
                response.read.return_value = b'<a href="38211-j50.zip">fixture</a>'
                response.__enter__.return_value = response
                with patch.object(module.urllib.request, 'urlopen', return_value=response) as open_url:
                    if name == 'collect_release_finals':
                        module._fetch('https://example.com/fixture', 3, retries=1)
                    elif name == 'verify_completeness_all':
                        module.fetch('https://example.com/fixture', retries=1)
                    else:
                        module.ftp_finals('38.211')
                open_url.assert_called_once()
                self.assertIs(open_url.call_args.kwargs['context'], module.CTX)
                # A certificate failure propagates from this verified context. There is no
                # retry with an unverified context or a different verification mode.
                with patch.object(module.urllib.request, 'urlopen',
                                  side_effect=ssl.SSLCertVerificationError('fixture untrusted CA')) as open_url, \
                     patch.object(module.time, 'sleep') if hasattr(module, 'time') else patch('time.sleep'):
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        if name == 'collect_release_finals':
                            module._fetch('https://example.com/fixture', 3, retries=1)
                        elif name == 'verify_completeness_all':
                            module.fetch('https://example.com/fixture', retries=1)
                        else:
                            module.ftp_finals('38.211')
                self.assertTrue(all(call.kwargs['context'] is module.CTX for call in open_url.call_args_list))

    def test_collectors_use_certificate_validation(self):
        bad = []
        roots = (ROOT / 'scripts/tsg', ROOT / 'scripts/common/corpus-collection')
        for folder in roots:
            for path in folder.rglob('*.py'):
                for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                    if not isinstance(node, ast.Call):
                        continue
                    for keyword in node.keywords:
                        if keyword.arg == 'verify' and isinstance(keyword.value, ast.Constant) and keyword.value.value is False:
                            bad.append(f'{path.relative_to(ROOT)}:{node.lineno}')
        self.assertEqual(bad, [])

    def test_compose_ports_are_loopback(self):
        paths = [ROOT / 'scripts/common/infra/qdrant/docker-compose.yml']
        paths += neo4j_compose_paths()
        self.assertEqual(len(paths), 7)
        for path in paths:
            document = yaml.safe_load(path.read_text())
            for service in document['services'].values():
                for port in service.get('ports', []):
                    self.assertTrue(port.startswith('127.0.0.1:'), f'{path}: {port}')

    def test_image_references_match_content_lock(self):
        locked = json.loads((ROOT / 'scripts/common/infra/images.lock.json').read_text())['images']
        module = load_module('spectra_image_lock_test', ROOT / 'scripts/common/infra/provision_neo4j_instance.py')
        self.assertEqual(module.IMAGE, locked['neo4j']['reference'])
        for path in neo4j_compose_paths():
            document = yaml.safe_load(path.read_text())
            for service in document['services'].values():
                self.assertEqual(service['image'], locked['neo4j']['reference'])
        qdrant = yaml.safe_load((ROOT / 'scripts/common/infra/qdrant/docker-compose.yml').read_text())
        self.assertEqual(qdrant['services']['qdrant']['image'], locked['qdrant']['reference'])

    def test_provisioning_binds_and_checks_host_address(self):
        module = load_module('spectra_provision_test', ROOT / 'scripts/common/infra/provision_neo4j_instance.py')
        plan = module.build_plan('RAN1', 1)
        ok = subprocess.CompletedProcess([], 0, '', '')
        with patch.object(module, 'docker', return_value=ok) as docker:
            module.create(plan, 'temporary-test-value')
        args = docker.call_args.args
        self.assertIn('127.0.0.1:7687:7687', args)
        self.assertIn('127.0.0.1:7474:7474', args)
        self.assertNotIn('temporary-test-value', ' '.join(args))
        mounts = [
            {'Type': 'bind', 'Destination': plan['mount_target'], 'Source': str(plan['mount_source']), 'RW': False},
            {'Type': 'volume', 'Destination': '/data', 'Name': plan['data_volume']},
            {'Type': 'volume', 'Destination': '/logs', 'Name': plan['logs_volume']},
        ]
        ports = {'7687/tcp': [{'HostIp': '0.0.0.0', 'HostPort': str(plan['bolt'])}],
                 '7474/tcp': [{'HostIp': '127.0.0.1', 'HostPort': str(plan['http'])}]}
        stdout = '|'.join(['running', plan['run_as'], plan['image'], json.dumps(ports), json.dumps(mounts)])
        with patch.object(module, 'docker', return_value=subprocess.CompletedProcess([], 0, stdout, '')), \
             patch.object(module, 'verify_import_url', return_value=[]):
            problems = module.verify(plan)
        self.assertEqual(len(problems), 1)
        self.assertIn('7687/tcp', problems[0])

    def test_provision_import_reads_real_nested_release_jsonld(self):
        module = load_module('spectra_nested_import_test', ROOT / 'scripts/common/infra/provision_neo4j_instance.py')
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'actual import'
            sample = source / 'release-aware' / 'sections.jsonld'
            sample.parent.mkdir(parents=True)
            sample.write_text('{"@graph": []}')
            plan = dict(module.build_plan('RAN1', 3), mount_source=source)
            with patch.object(module, 'docker', return_value=subprocess.CompletedProcess([], 0, '1', '')) as docker:
                self.assertEqual(module.verify_import_url(plan), [])
                query = docker.call_args.kwargs['input']
                self.assertIn('/phase-3/RAN1/release-aware/sections.jsonld', query)
                self.assertIn('CALL apoc.load.json(', query)
            with patch.object(module, 'docker', return_value=subprocess.CompletedProcess([], 1, '', 'actual read failed')):
                self.assertTrue(module.verify_import_url(plan))

    def test_provision_import_refuses_empty_and_outside_symlink(self):
        module = load_module('spectra_import_escape_test', ROOT / 'scripts/common/infra/provision_neo4j_instance.py')
        with tempfile.TemporaryDirectory() as tmp, patch.object(module, 'docker') as docker:
            source = Path(tmp) / 'import'; source.mkdir()
            plan = dict(module.build_plan('RAN1', 3), mount_source=source)
            self.assertTrue(module.verify_import_url(plan))
            outside = Path(tmp) / 'outside.jsonld'; outside.write_text('{}')
            (source / 'sections.jsonld').symlink_to(outside)
            self.assertTrue(module.verify_import_url(plan))
            docker.assert_not_called()




class BootstrapStepLogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_module('spectra_step_log_boundary_test',
                                 ROOT / 'scripts/common/bootstrap/run_bootstrap.py')

    @staticmethod
    def snapshot(base):
        return {str(p.relative_to(base)):
                ('symlink', os.readlink(p)) if p.is_symlink() else
                ('file', p.read_bytes()) if p.is_file() else ('directory',)
                for p in base.rglob('*')}

    def test_unsafe_log_paths_refuse_before_environment_child_or_writes(self):
        kinds = ('outside_parent', 'inside_parent', 'dangling_parent',
                 'outside_leaf', 'inside_leaf', 'dangling_leaf',
                 'absolute_key', 'traversal_key')
        for kind in kinds:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root = base / 'root'
                steps = root / 'logs/common/bootstrap/steps'
                steps.parent.mkdir(parents=True)
                outside = base / 'outside'
                inside = root / 'existing'
                outside.mkdir()
                inside.mkdir()
                stage_id, wg = 'probe', 'RAN1'
                log_name = f'{stage_id}@{wg}.log'
                for folder in (outside, inside):
                    (folder / log_name).write_bytes(b'preserve original')
                if kind.endswith('_parent'):
                    target = {'outside_parent': outside, 'inside_parent': inside,
                              'dangling_parent': outside / 'missing'}[kind]
                    steps.symlink_to(target, target_is_directory=True)
                elif kind.endswith('_leaf'):
                    steps.mkdir()
                    target = {'outside_leaf': outside / log_name,
                              'inside_leaf': inside / log_name,
                              'dangling_leaf': outside / 'missing.log'}[kind]
                    (steps / log_name).symlink_to(target)
                else:
                    stage_id = (str(outside / 'probe') if kind == 'absolute_key'
                                else '../../../../../outside/probe')
                step = self.runner.stage_graph.Step(stage_id, wg, 'gate',
                                                     root / 'child.py', [], None)
                before = self.snapshot(base)
                with patch.object(self.runner, 'PROJECT_ROOT', root), \
                     patch.object(self.runner, 'STEP_LOG_DIR', steps), \
                     patch.object(self.runner, 'child_env', return_value={}) as environment, \
                     patch.object(self.runner.subprocess, 'Popen') as child:
                    with self.assertRaises(self.runner.Refused):
                        self.runner.run_step(step)
                    environment.assert_not_called()
                    child.assert_not_called()
                self.assertEqual(self.snapshot(base), before)

    def test_normal_child_output_redaction_and_private_log(self):
        import io
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / 'child.py'
            script.write_text("print('normal output TOKEN123')\n")
            logs = root / 'logs/common/bootstrap/steps'
            stage_id, wg = 'probe', 'RAN1'
            step = self.runner.stage_graph.Step(stage_id, wg, 'gate', script, [], None)
            output = io.StringIO()
            env = dict(os.environ, DEMO_TOKEN='TOKEN123', PYTHONDONTWRITEBYTECODE='1')
            with patch.object(self.runner, 'PROJECT_ROOT', root), \
                 patch.object(self.runner, 'STEP_LOG_DIR', logs), \
                 patch.object(self.runner, 'child_env', return_value=env), \
                 patch('sys.stdout', output):
                code, elapsed = self.runner.run_step(step)
            log = logs / f'{stage_id}@{wg}.log'
            self.assertEqual(code, 0)
            self.assertGreaterEqual(elapsed, 0)
            self.assertEqual(output.getvalue(), 'normal output <redacted>\n')
            self.assertEqual(log.read_text(),
                             '# ' + sys.executable + ' child.py\nnormal output <redacted>\n')
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
