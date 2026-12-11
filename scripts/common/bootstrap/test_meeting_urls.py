#!/usr/bin/env python3
"""5WG 기존 진입점과 공통 회의 URL 수집기의 합성 회귀 검사.

Spec: docs/tsg/build/phase-0/step_1_meetings.md.
Ontology: 회의 목록·원문 URL 순서·공식 목록 SHA 계약.
Cycle: 공통화 후 WG별 출력과 실패 시 기존 기록 보존 확인.
배경: 실제 원문과 네트워크 없이 목록 탐색의 호환성을 검사한다.
사용: python3 -B -m unittest discover -s scripts/common/bootstrap -p test_meeting_urls.py
LLM 호출: 없음. HTTP는 합성 응답으로 대체한다.
"""
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import prepare_inputs as prep
from test_ftp_listing import page

sys.path.insert(0, str(prep.PHASE0))
import meeting_urls as common


class FixedClock:
    @staticmethod
    def now(*args):
        return datetime(2000, 1, 1, tzinfo=timezone.utc)


def load_wrapper(wg):
    path = common.axis.tree_path('scripts', wg=wg, phase=0) / 'meetings/collect_urls.py'
    spec = importlib.util.spec_from_file_location('_meeting_urls_' + wg, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MeetingURLsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-meeting-urls-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def configure(self, wg):
        module = load_wrapper(wg)
        module.MEETING_LIST_FILE = self.root / wg / 'meeting_list.txt'
        module.OUTPUT_FILE = self.root / wg / 'urls/urls_aria2.txt'
        module.BASE_DIR = 'source'
        module.MEETING_LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
        module.MEETING_LIST_FILE.write_text(
            f'{wg} fixture header\n==\nSource: fixture\nTotal: 2\n'
            f'TSGR{wg[-1]}_125\nTSGR{wg[-1]}_123\n')
        return module

    def responses(self, module):
        bodies = {}
        for name in module.load_meeting_list():
            base = module.BASE_URL + name + '/'
            report = 'Reports' if module.WG == 'RAN4' else 'Report'
            bodies[base] = (page(base, [('Docs', 'directory'), (report, 'directory')]), None)
            bodies[base + 'Docs'] = (page(base + 'Docs', [('z.zip', 'file'),
                ('History', 'directory'), ('a.zip', 'file')]), None)
            bodies[base + 'Docs/History'] = (page(base + 'Docs/History', [('b.zip', 'file')]), None)
            bodies[base + report] = (page(base + report, [('report.docx', 'file')]), None)
        return bodies

    def snapshot(self, module):
        return {p.relative_to(module.OUTPUT_FILE.parent).as_posix(): p.read_bytes()
                for p in module.OUTPUT_FILE.parent.rglob('*') if p.is_file()}

    def test_all_five_wrappers_and_explicit_common_cli_preserve_order_sha_and_output(self):
        for wg in common.axis.wgs_in(('RAN',)):
            with self.subTest(wg=wg):
                module = self.configure(wg)
                replies = self.responses(module)
                requested = []
                def fetch(url):
                    requested.append(url)
                    return replies[url]
                with patch.object(module, 'fetch_directory_listing', side_effect=fetch), \
                        patch.object(common, 'datetime', FixedClock), patch.object(common.time, 'sleep'), \
                        redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(module.main(), 0)
                previous, previous_calls, previous_text = self.snapshot(module), list(requested), output.getvalue()
                manifest = json.loads(previous['listing_manifest.json'])
                self.assertEqual(manifest['meeting_list_sha256'],
                                 hashlib.sha256(module.MEETING_LIST_FILE.read_bytes()).hexdigest())
                self.assertEqual(manifest['urls_sha256'], hashlib.sha256(previous['urls_aria2.txt']).hexdigest())
                urls = previous['urls_aria2.txt'].decode().splitlines()[::3]
                self.assertEqual([url.rsplit('/', 1)[-1] for url in urls],
                                 ['z.zip', 'b.zip', 'a.zip', 'report.docx'] * 2)
                self.assertIn('_125/', urls[0])
                self.assertIn('_123/', urls[4])
                settings = replace(common.CollectionSettings.for_wg(wg),
                    meeting_list_file=module.MEETING_LIST_FILE, output_file=module.OUTPUT_FILE,
                    base_dir=module.BASE_DIR)
                shutil.rmtree(module.OUTPUT_FILE.parent)
                requested.clear()
                with patch.object(common.CollectionSettings, 'for_wg', return_value=settings), \
                        patch.object(common.MeetingURLCollector, 'fetch_directory_listing',
                                     side_effect=fetch), \
                        patch.object(common, 'datetime', FixedClock), patch.object(common.time, 'sleep'), \
                        redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(common.main(['--wg', wg]), 0)
                self.assertEqual(self.snapshot(module), previous)
                self.assertEqual(requested, previous_calls)
                self.assertEqual(output.getvalue(), previous_text)

    def test_advertised_404_403_and_malformed_pages_preserve_existing_url_and_manifest(self):
        for wg in common.axis.wgs_in(('RAN',)):
            for problem in ((None, None), (None, 'HTTP 403'), ('<html>changed</html>', None)):
                with self.subTest(wg=wg, problem=problem):
                    module = self.configure(wg)
                    module.OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
                    module.OUTPUT_FILE.write_bytes(b'previous complete URL fixture\n')
                    manifest = module.OUTPUT_FILE.parent / 'listing_manifest.json'
                    manifest.write_bytes(b'previous complete manifest fixture\n')
                    replies = self.responses(module)
                    replies[module.BASE_URL + module.load_meeting_list()[0] + '/Docs'] = problem
                    with patch.object(module, 'fetch_directory_listing', side_effect=lambda url: replies[url]), \
                            patch.object(module.time, 'sleep'), redirect_stdout(io.StringIO()):
                        self.assertEqual(module.main(), 1)
                    self.assertEqual(module.OUTPUT_FILE.read_bytes(), b'previous complete URL fixture\n')
                    self.assertEqual(manifest.read_bytes(), b'previous complete manifest fixture\n')

    def test_depth_limit_is_shared_and_oversized_walk_cannot_publish(self):
        module = self.configure('RAN1')
        module.MAX_DEPTH = 0
        called = []
        replies = self.responses(module)
        def fetch(url):
            called.append(url)
            return replies[url]
        with patch.object(module, 'fetch_directory_listing', side_effect=fetch), \
                patch.object(module.time, 'sleep'), redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 1)
        self.assertFalse(any(url.endswith('/History') for url in called))
        self.assertFalse(module.OUTPUT_FILE.exists())

    def test_retry_timeout_and_request_identity_remain_wrapper_patchable(self):
        for wg in common.axis.wgs_in(('RAN',)):
            with self.subTest(wg=wg):
                module = self.configure(wg)
                module.TIMEOUT, module.RETRY_COUNT = 7, 2
                url = module.BASE_URL + module.load_meeting_list()[0] + '/'
                responses = [SimpleNamespace(status_code=503),
                             SimpleNamespace(status_code=200, url=url, content=b'fixture HTML')]
                headers = {'User-Agent': 'SPECTRA/1.0 (approved)'}
                with patch.object(common, 'source_headers', return_value=headers), \
                        patch.object(module.requests, 'get', side_effect=responses) as get, \
                        patch.object(module.time, 'sleep') as sleep:
                    self.assertEqual(module.fetch_directory_listing(url), (b'fixture HTML', None))
                self.assertEqual(get.call_count, 2)
                self.assertEqual(get.call_args.kwargs, {'timeout': 7, 'allow_redirects': False, 'headers': headers})
                sleep.assert_called_once_with(2)

    def test_per_wg_listing_state_stays_isolated_and_repeat_clears_previous_pages(self):
        first, second = self.configure('RAN1'), self.configure('RAN2')
        first.LISTING_PAGES.append({'fixture': 'stale page'})
        replies = self.responses(first)
        with patch.object(first, 'fetch_directory_listing', side_effect=lambda url: replies[url]), \
                patch.object(first.time, 'sleep'), redirect_stdout(io.StringIO()):
            self.assertEqual(first.main(), 0)
            count = len(first.LISTING_PAGES)
            self.assertEqual(first.main(), 0)
        self.assertEqual(len(first.LISTING_PAGES), count)
        self.assertFalse(any('fixture' in record for record in first.LISTING_PAGES))
        self.assertEqual(second.LISTING_PAGES, [])

    def test_common_cli_requires_explicit_supported_wg_before_http_or_files(self):
        for args in ([], ['--wg', 'SA1'], ['--wg', '../RAN1'], ['--w', 'RAN1']):
            with self.subTest(args=args), patch.object(common.requests, 'get',
                    side_effect=AssertionError('unexpected network')), \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                common.main(args)
            self.assertEqual(stopped.exception.code, 2)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
