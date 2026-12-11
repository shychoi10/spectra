#!/usr/bin/env python3
"""부분 범위의 용량·연결 대상 판정과 모델 수신 전 자원 검사를 검증한다.

Spec: docs/common/process/internal_install_guide.md.
Ontology: 해당 없음. 현재 자원 관측과 전체 구축 참고량을 구분한다.
Cycle: 설치 전 점검 → 자원 부족 거절 → 모델 수신 보류.
사용: python3 -B scripts/common/bootstrap/test_resource_doctor.py
LLM·네트워크·DB·모델 호출: 없음.
"""
from contextlib import ExitStack, redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import ANY, patch
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parent))
import doctor
import bounded_scope
import resource_budget
import run_smoke
import stage_graph


class ResourceDoctorTests(unittest.TestCase):
    def test_small_scope_can_fail_an_explicit_free_space_reserve(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            stack.enter_context(patch.dict(os.environ, {'SPECTRA_MIN_FREE_BYTES': '20000000000'}, clear=True))
            stack.enter_context(patch.object(doctor, 'PROJECT_ROOT', root))
            stack.enter_context(patch.object(doctor, 'docker_root', return_value=None))
            stack.enter_context(patch.object(stage_graph, 'load_scope', return_value={'full': False}))
            stack.enter_context(patch.object(resource_budget.shutil, 'disk_usage', return_value=SimpleNamespace(free=30e9)))
            report = doctor.Report()
            doctor.check_disk(report)
            self.assertEqual(report.count('FAIL'), 0)
            self.assertIn('최대 사용량은 미측정', report.rows[0]['detail'])
            self.assertEqual(report.rows[-1]['status'], 'OK')
            with patch.object(resource_budget.shutil, 'disk_usage', return_value=SimpleNamespace(free=19e9)):
                report = doctor.Report()
                doctor.check_disk(report)
            self.assertEqual(report.rows[-1]['status'], 'FAIL')

    def test_partial_memory_observation_is_not_reported_as_complete(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(resource_budget, 'memory_snapshot', return_value={
                'state': 'partial', 'available_bytes': 10 * 2**30, 'cgroup_state': 'unavailable'}):
            report = doctor.Report()
            doctor.check_resources(report)
        self.assertEqual(report.rows[0]['status'], 'WARN')
        self.assertIn('읽지 못했다', report.rows[0]['detail'])

    def test_unknown_memory_with_an_explicit_reserve_is_refused(self):
        with patch.dict(os.environ, {'SPECTRA_MIN_AVAILABLE_MEMORY_BYTES': '1'}, clear=True), \
                patch.object(resource_budget, 'memory_snapshot', return_value={'state': 'unknown', 'available_bytes': None}):
            report = doctor.Report()
            doctor.check_resources(report)
        self.assertEqual(report.rows[0]['status'], 'FAIL')

    def test_resource_failure_prevents_model_download(self):
        with ExitStack() as stack:
            stack.enter_context(patch.object(sys, 'argv', ['doctor', '--fetch-model', '--smoke', '--no-network']))
            stack.enter_context(redirect_stdout(io.StringIO()))
            for name in ('check_agent', 'check_python', 'check_tools', 'check_gpu', 'check_disk',
                         'check_ports', 'check_env', 'check_model'):
                stack.enter_context(patch.object(doctor, name))
            stack.enter_context(patch.object(doctor, 'check_resources',
                side_effect=lambda report: report.add('memory', 'FAIL', 'memory', 'synthetic low memory')))
            fetch = stack.enter_context(patch.object(doctor, 'fetch_model'))
            self.assertEqual(doctor.main(), 1)
            fetch.assert_not_called()


class ScopeNetworkTests(unittest.TestCase):
    """자료별 실제 DAG를 펼치고 연결 결과만 대체해 무관한 서버 차단을 검사한다."""

    @staticmethod
    def scope(kind, wg='RAN1'):
        requested = {wg: [115, 115] if kind in ('tdoc', 'meetings') else None}
        base = dict(wgs=[wg], requested=requested, full=False, company_min_tdocs=10,
                    meetings={}, written={})
        options = dict(build_mode='bounded', wgs=[wg], requested=requested)
        if kind in ('TS', 'TR'):
            options.update(data_kinds=[kind], specs=[wg + ':38.211'], releases=[18])
        elif kind == 'CR':
            options['cr_packs'] = [wg + ':18:https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip']
        elif kind == 'email':
            options['mail_messages'] = [wg + ':2311C:88b80529.2311C']
        else:
            options['data_kinds'] = [kind]
        return {**base, **bounded_scope.selection_from_options(**options)}

    def test_every_wg_and_bounded_material_requires_only_its_actual_source_host(self):
        for wg in bounded_scope.TDOC_WGS:
            for kind in bounded_scope.KINDS:
                with self.subTest(wg=wg, kind=kind):
                    targets = doctor.network_targets_for_scope(self.scope(kind, wg))
                    self.assertEqual({row[0] for row in targets},
                                     {'PyPI', 'ETSI 메일 목록' if kind == 'email' else '3GPP FTP'})

    def test_mixed_ts_tr_and_releases_do_not_add_portal_or_email_dependencies(self):
        wgs = ['RAN1', 'RAN3']
        requested = {wg: None for wg in wgs}
        scope = dict(wgs=wgs, requested=requested, full=False, company_min_tdocs=10,
            **bounded_scope.selection_from_options(build_mode='bounded', wgs=wgs, requested=requested,
                documents=['RAN1:TS:38.211:18', 'RAN1:TR:38.843:17', 'RAN3:TS:38.460:19']))
        self.assertEqual({row[0] for row in doctor.network_targets_for_scope(scope)},
                         {'PyPI', '3GPP FTP'})

    def test_full_build_uses_declared_network_steps_and_portal_collector(self):
        scope = {'build_mode': 'full', 'wgs': ['RAN2'], 'full': False}
        self.assertEqual(doctor.network_targets_for_scope(scope), list(doctor.NETWORK_TARGETS))
        graph = stage_graph.load()
        graph['stages'] = [row for row in graph['stages']
                           if row.get('network') != 'etsi'
                           and row['id'] != 'p0.cr.crawl']
        with patch.object(stage_graph, 'load', return_value=graph):
            self.assertEqual({row[0] for row in doctor.network_targets_for_scope(scope)},
                             {'PyPI', '3GPP FTP'})

    def test_smoke_ignores_saved_business_scope_and_portal(self):
        report, calls = self.check(None, smoke=True)
        self.assertEqual(report.count('FAIL'), 0)
        self.assertNotIn(doctor.NETWORK_TARGETS[0][1], calls)
        self.assertIn(doctor.NETWORK_TARGETS[2][1], calls)
        self.assertNotIn(doctor.NETWORK_TARGETS[1][1], calls)
        self.assertEqual(report.rows[0]['what'], '3GPP 회의 목록(Phase-10)')

    def test_smoke_doctor_uses_actual_listing_reader_and_distinguishes_auth_page(self):
        import requests

        folder = 'https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/TSGR1_115/'
        listing = b'<table><tr><td></td><td></td><td><a href="Report/">Report</a></td><td></td><td></td></tr></table>'
        proxy_page = (b'<form>Sign in</form><table><tr><td></td><td></td><td>'
                      b'<a class="file" href="private-proxy-fixture">Sign in</a></td><td></td><td></td></tr></table>')
        for payload, expected_status in ((listing, 'OK'), (proxy_page, 'FAIL')):
            output = io.StringIO()
            with self.subTest(expected_status=expected_status), redirect_stdout(output):
                response = requests.Response()
                response.status_code = 200
                response.url = folder
                response._content = payload
                report = doctor.Report()
                with patch.dict(os.environ, {'SPECTRA_HTTP_USER_AGENT': 'SPECTRA/1.0'}), \
                        patch.object(requests.Session, 'get', return_value=response) as get:
                    doctor.check_smoke_meeting_listing(report)
                get.assert_called_once_with(folder, timeout=30)
                self.assertEqual(output.getvalue(), '')
                self.assertEqual(len(report.rows), 1)
                self.assertEqual(report.rows[0]['status'], expected_status)
                if expected_status == 'FAIL':
                    self.assertIn('회의록 폴더를 찾지 못했습니다', report.rows[0]['detail'])
                    self.assertNotIn('Sign in', report.rows[0]['detail'])
                else:
                    self.assertIn('실제 수집기 GET', report.rows[0]['detail'])

    def test_smoke_doctor_rejects_invalid_identity_before_request_without_echo(self):
        import requests

        report = doctor.Report()
        with patch.dict(os.environ, {'SPECTRA_HTTP_USER_AGENT': 'private-invalid-fixture'}), \
                patch.object(requests.Session, 'get') as get:
            doctor.check_smoke_meeting_listing(report)
        get.assert_not_called()
        self.assertEqual(report.count('FAIL'), 1)
        self.assertIn('SPECTRA_HTTP_USER_AGENT', report.rows[0]['detail'])
        self.assertNotIn('private-invalid-fixture', report.rows[0]['detail'])

    def check(self, scope, *, blocked=(), smoke=False):
        calls = []
        def reach(url):
            calls.append(url)
            return (False, 'synthetic DNS timeout') if url in blocked else (True, 'HTTP 401')
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            if smoke:
                stack.enter_context(patch.object(stage_graph, 'load_scope', side_effect=AssertionError(
                    'smoke must not read business scope')))
            else:
                stack.enter_context(patch.object(stage_graph, 'load_scope', return_value=scope))
            listing = stack.enter_context(patch.object(run_smoke, 'probe_meeting_listing',
                                                        return_value='RAN1 TSGR1_115'))
            stack.enter_context(patch.object(doctor, 'reach', side_effect=reach))
            stack.enter_context(patch.object(doctor, 'hf_cache_dir', return_value=Path(directory)))
            stack.enter_context(patch.object(doctor, 'docker_images', return_value=['pinned-image']))
            stack.enter_context(patch.object(doctor.shutil, 'which', return_value=None))
            stack.enter_context(patch.object(doctor, 'proxy_note', return_value='synthetic proxy'))
            report = doctor.Report()
            doctor.check_network(report, smoke=smoke)
            self.assertEqual(listing.call_count, int(smoke))
        return report, calls

    def test_email_scope_succeeds_when_unrelated_3gpp_hosts_are_blocked(self):
        blocked = [row[1] for row in doctor.NETWORK_TARGETS[:2]]
        report, calls = self.check(self.scope('email'), blocked=blocked)
        self.assertEqual(report.count('FAIL'), 0)
        self.assertTrue(set(blocked).isdisjoint(calls))

    def test_selected_source_connection_failure_remains_blocking(self):
        for kind, row in (('email', doctor.NETWORK_TARGETS[2]), ('TS', doctor.NETWORK_TARGETS[0])):
            with self.subTest(kind=kind):
                report, calls = self.check(self.scope(kind), blocked=[row[1]])
                self.assertEqual(report.count('FAIL'), 1)
                self.assertIn(row[1], calls)
                self.assertEqual([r['what'] for r in report.rows if r['status'] == 'FAIL'], [row[0]])

    def test_shell_registry_failure_defers_image_receipt_to_daemon(self):
        report, calls = self.check(self.scope('TS'), blocked=[doctor.DOCKER_REGISTRY_URL])
        self.assertEqual(report.count('FAIL'), 0)
        self.assertIn(doctor.DOCKER_REGISTRY_URL, calls)
        docker = next(row for row in report.rows if row['what'] == 'Docker Hub')
        self.assertEqual(docker['status'], 'WARN')
        self.assertIn('Docker daemon', docker['detail'])

    def test_no_scope_checks_common_installation_hosts_and_reports_scope_pending(self):
        report, calls = self.check(None)
        self.assertEqual(report.count('FAIL'), 0)
        self.assertEqual(set(calls), {doctor.NETWORK_TARGETS[3][1], doctor.HF_URL, doctor.DOCKER_REGISTRY_URL})
        self.assertTrue(any(row['what'] == '자료 서버 선택' and row['status'] == 'WARN' for row in report.rows))

    def test_invalid_saved_scope_is_refused_before_external_probes(self):
        for scope in ({}, {'wgs': ['unknown']}, {'wgs': ['RAN1'], 'build_mode': 'typo'},
                      {'wgs': ['RAN1'], 'build_mode': 'bounded', 'selection': {}}):
            with self.subTest(scope=scope):
                report, calls = self.check(scope)
                self.assertEqual(report.count('FAIL'), 1)
                self.assertFalse(calls)

    def test_unavailable_scope_dependencies_fail_without_external_probes(self):
        import builtins
        original_import = builtins.__import__
        def import_module(name, *args, **kwargs):
            if name == 'stage_graph':
                raise ImportError('synthetic missing scope dependency')
            return original_import(name, *args, **kwargs)
        with patch.object(builtins, '__import__', side_effect=import_module), \
                patch.object(doctor, 'reach') as reach:
            report = doctor.Report()
            doctor.check_network(report)
        self.assertEqual(report.count('FAIL'), 1)
        self.assertIn('synthetic missing scope dependency', report.rows[0]['detail'])
        reach.assert_not_called()

    def test_http_status_is_not_misreported_as_a_connection_failure(self):
        for code in (401, 403, 503):
            with self.subTest(code=code), patch.object(doctor.urllib.request, 'urlopen',
                    side_effect=urllib.error.HTTPError('https://example.invalid', code, 'synthetic', {}, None)):
                self.assertEqual(doctor.reach('https://example.invalid'), (True, f'HTTP {code}'))

    def test_agent_only_and_no_network_do_not_run_scope_network_checks(self):
        for arguments in (['--agent-only'], ['--no-network'], ['--no-network', '--smoke']):
            with self.subTest(arguments=arguments), ExitStack() as stack:
                stack.enter_context(patch.object(sys, 'argv', ['doctor', *arguments]))
                stack.enter_context(redirect_stdout(io.StringIO()))
                agent = stack.enter_context(patch.object(doctor, 'check_agent', side_effect=lambda report, **kw:
                                                         report.add('agent', 'OK', 'synthetic agent')))
                stack.enter_context(patch.object(doctor, 'check_python', side_effect=lambda report, **kw:
                                                 report.add('python', 'OK', 'synthetic Python')))
                for name in ('check_tools', 'check_gpu', 'check_disk', 'check_resources',
                             'check_ports', 'check_env', 'check_model'):
                    stack.enter_context(patch.object(doctor, name))
                check = stack.enter_context(patch.object(doctor, 'check_network'))
                self.assertEqual(doctor.main(), 0)
                check.assert_not_called()
                if '--agent-only' in arguments:
                    agent.assert_called_once_with(ANY, probe=False)
                else:
                    agent.assert_not_called()


if __name__ == '__main__':
    unittest.main()
