#!/usr/bin/env python3
"""Fresh CR collection uses its crawler to create CSVs before reading them."""
import ast
import csv
import importlib.util
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
WG = os.environ.get('SPECTRA_TEST_WG', 'RAN2')
SOURCE = ROOT / 'scripts/tsg/RAN/formal' / WG / 'phase-11'


def functions(path, names, env):
    tree = ast.parse(path.read_text())
    nodes = [node for node in tree.body if getattr(node, 'name', '') in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
    return env


def collector(wg):
    """실제 WG 진입점을 로드하되 다른 WG의 core 모듈을 재사용하지 않는다."""
    source = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-11'
    with patch.dict(sys.modules), patch.object(sys, 'path', [str(source), *sys.path]):
        for name in tuple(sys.modules):
            if name == 'core' or name.startswith('core.'):
                del sys.modules[name]
        spec = importlib.util.spec_from_file_location(
            f'test_cr_collector_{wg}', source / 'tasks/cr_collect.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class InitialScope(unittest.TestCase):
    def setUp(self):
        ua = "SPECTRA/1.0 (unit-test)"
        env = patch.dict(os.environ, {"SPECTRA_HTTP_USER_AGENT": ua})
        env.start()
        self.addCleanup(env.stop)
        self.head_options = {"timeout": 10, "headers": {"User-Agent": ua}, "allow_redirects": True}
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)

    def test_precheck_accepts_crawler_without_existing_csv_and_rejects_missing_crawler(self):
        @dataclass
        class Result:
            check_id: str
            passed: bool
            description: str
            message: str = ''
        module = types.ModuleType('tasks.cr_collect')
        class Downloader:
            def __init__(self, **kwargs): pass
            def close(self): pass
            def check_tsg_ftp_connectivity(self): return True
        module.TSGDownloader = Downloader
        env = dict(Phase11Config=object, CheckResult=Result)
        functions(SOURCE / 'validation/pre_check.py', {'check_v7_ftp_portal'}, env)
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {'tasks.cr_collect': module}):
            root = Path(temp)
            crawler = root / 'crawler.py'
            crawler.write_text('# synthetic crawler')
            cfg = types.SimpleNamespace(cr_crawler_script=crawler, cr_csv_dir=root / 'missing',
                                        cr_tsg_ftp_url='synthetic', ftp_timeout=1, ftp_verify_ssl=True)
            self.assertTrue(env['check_v7_ftp_portal'](cfg, 'cr', 0).passed)
            crawler.unlink()
            self.assertFalse(env['check_v7_ftp_portal'](cfg, 'cr', 0).passed)

    def test_collection_creates_csv_before_reading_and_dry_run_preserves_missing_directory(self):
        module = collector(WG)
        events = []
        class Downloader:
            def __init__(self, **kwargs): pass
            def close(self): events.append('closed')
            def download_zip(self, url, dest):
                events.append('download')
                dest.mkdir(parents=True)
                (dest / 'synthetic.docx').write_bytes(b'synthetic')
                return {'status': 'SUCCESS', 'docx_files': ['synthetic.docx']}
        module.TSGDownloader = Downloader
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = types.SimpleNamespace(cr_csv_dir=root / 'missing', wg_name=WG,
                cr_docx_input_dir=root / 'derived', cr_tsg_ftp_url='synthetic', ftp_timeout=1, ftp_verify_ssl=True)
            state = types.SimpleNamespace(fail_cr_task=lambda *args: events.append('failed'),
                reopen_cr=lambda *args: events.append('reopen'),
                complete_cr_task=lambda *args: events.append('completed'))
            result = module.run_cr_collect(cfg, state, [f'{WG}#999'], dry_run=True)
            self.assertEqual(result['status'], 'FAILED')
            self.assertEqual(events, [])
            self.assertFalse(cfg.cr_csv_dir.exists())
            def refresh(config):
                events.append('refresh')
                config.cr_csv_dir.mkdir()
                with (config.cr_csv_dir / 'cr_list.csv').open('w') as stream:
                    fields = ['spec_number', 'cr_number', 'wg_meeting', 'tsg_tdoc', 'tsg_ftp_url', 'target_release']
                    writer = csv.DictWriter(stream, fieldnames=fields)
                    writer.writeheader()
                    writer.writerow(dict(zip(fields, ['38.211', '1', f'{WG}#999', 'RP-999999', 'synthetic.zip', 'Rel-19'])))
                return None
            module._refresh_cr_csv = refresh
            result = module.run_cr_collect(cfg, state, [f'{WG}#999'])
            self.assertEqual(result['status'], 'SUCCESS')
            self.assertEqual(events, ['refresh', 'reopen', 'download', 'completed', 'closed'])

    def test_all_wg_release_directory_names_require_numeric_release(self):
        for number in range(1, 6):
            module = collector(f'RAN{number}')
            for value in ("", "Rel-", "Rel-19/../../other", "Rel-foo", "../Rel-19"):
                with self.subTest(wg=number, release=value):
                    self.assertIsNone(module._detect_release_dir({"target_release": value}))
            self.assertEqual(module._detect_release_dir({"target_release": " Rel-19 "}), "Rel-19")

    def test_all_wg_tsg_metadata_supports_future_and_electronic_meetings(self):
        for number in range(1, 6):
            module = collector(f'RAN{number}')
            with patch.object(module.requests, 'Session', return_value=Mock()):
                downloader = module.TSGDownloader('https://example.invalid/ftp')
            try:
                for meeting in ('RAN#114', 'RAN #114'):
                    with self.subTest(wg=number, meeting=meeting):
                        response = Mock(status_code=200)
                        with patch.object(module.requests, 'head', return_value=response) as head:
                            url = downloader.guess_ftp_url('RP-260001', tsg_meeting=meeting)
                        self.assertEqual(url, 'https://example.invalid/ftp/TSGR_114/Docs/RP-260001.zip')
                        head.assert_called_once_with(url, **self.head_options)
                        response.close.assert_called_once_with()
                for meeting in ('RAN#90-e', 'RAN#90e', 'RAN#90_e', 'RAN#90-Electronic'):
                    with self.subTest(wg=number, meeting=meeting):
                        responses = [Mock(status_code=404), Mock(status_code=200)]
                        with patch.object(module.requests, 'head', side_effect=responses) as head:
                            url = downloader.guess_ftp_url('RP-200001', tsg_meeting=meeting)
                        self.assertEqual(url, 'https://example.invalid/ftp/TSGR_90_e/Docs/RP-200001.zip')
                        self.assertEqual([call.args[0] for call in head.call_args_list], [
                            'https://example.invalid/ftp/TSGR_90-e/Docs/RP-200001.zip', url])
                        self.assertEqual([call.kwargs for call in head.call_args_list], [self.head_options] * 2)
                        for response in responses:
                            response.close.assert_called_once_with()
            finally:
                downloader.close()

    def test_tsg_metadata_never_falls_back_to_another_meeting(self):
        for number in range(1, 6):
            module = collector(f'RAN{number}')
            with patch.object(module.requests, 'Session', return_value=Mock()):
                downloader = module.TSGDownloader('https://example.invalid/ftp')
            try:
                for meeting in ('RAN1#114', 'TSGR_114/../110', 'RAN#0', 'RAN#114/Docs'):
                    with self.subTest(wg=number, meeting=meeting), patch.object(module.requests, 'head') as head:
                        self.assertIsNone(downloader.guess_ftp_url('RP-260001', tsg_meeting=meeting))
                        head.assert_not_called()
                response = Mock(status_code=404)
                with patch.object(module.requests, 'head', return_value=response) as head:
                    self.assertIsNone(downloader.guess_ftp_url('RP-260001', tsg_meeting='RAN#114'))
                head.assert_called_once_with('https://example.invalid/ftp/TSGR_114/Docs/RP-260001.zip',
                                             **self.head_options)
                response.close.assert_called_once_with()
                response = Mock(status_code=404)
                with patch.object(module.requests, 'head', return_value=response) as head:
                    self.assertIsNone(downloader.guess_ftp_url('RP-260001'))
                self.assertEqual([call.args[0] for call in head.call_args_list], [
                    f'https://example.invalid/ftp/TSGR_{meeting}/Docs/RP-260001.zip'
                    for meeting in (110, 109, 108, 107)])
                self.assertEqual(response.close.call_count, 4)
            finally:
                downloader.close()

    def test_all_wg_collection_preserves_url_priority_and_csv_meeting(self):
        for number in range(1, 6):
            module = collector(f'RAN{number}')
            for mode in ('csv-url', 'portal-url', 'meeting', 'later-row-meeting', 'invalid-meeting'):
                with self.subTest(wg=number, mode=mode), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    wg = f'RAN{number}'
                    row = dict(spec_number='38.001', cr_number='1', wg_meeting=f'{wg}#999',
                               tsg_tdoc='RP-260001', tsg_meeting='RAN#114', target_release='Rel-19',
                               tsg_ftp_url='', tsg_tdoc_url='')
                    if mode == 'csv-url':
                        row.update(tsg_ftp_url='https://example.invalid/from-csv.zip',
                                   tsg_tdoc_url='https://example.invalid/portal')
                    elif mode == 'portal-url':
                        row['tsg_tdoc_url'] = 'https://example.invalid/portal'
                    elif mode == 'invalid-meeting':
                        row['tsg_meeting'] = 'RAN1#114'
                    rows = [row]
                    if mode == 'later-row-meeting':
                        rows = [dict(row, tsg_meeting=''), dict(row, cr_number='2')]
                    with (root / 'cr_list.csv').open('w', newline='', encoding='utf-8') as stream:
                        writer = csv.DictWriter(stream, fieldnames=list(row))
                        writer.writeheader()
                        writer.writerows(rows)
                    cfg = types.SimpleNamespace(cr_csv_dir=root, wg_name=wg,
                        cr_docx_input_dir=root / 'derived', cr_tsg_ftp_url='https://example.invalid/ftp',
                        ftp_timeout=1, ftp_verify_ssl=True)
                    state = types.SimpleNamespace(reopen_cr=Mock(), fail_cr_task=Mock(), complete_cr_task=Mock())
                    session = Mock()
                    session.get.return_value = Mock(text="window.location.href='https://example.invalid/from-portal.zip'")
                    response = Mock(status_code=200)
                    with patch.object(module, '_refresh_cr_csv', return_value=None), \
                         patch.object(module.requests, 'Session', return_value=session), \
                         patch.object(module.requests, 'head', return_value=response) as head, \
                         patch.object(module.TSGDownloader, 'download_zip',
                                      return_value={'status': 'SUCCESS', 'docx_files': ['fixture.docx']}) as download:
                        result = module.run_cr_collect(cfg, state, [f'{wg}#999'])
                    session.close.assert_called_once_with()
                    if mode == 'invalid-meeting':
                        self.assertEqual(result['status'], 'FAILED')
                        state.fail_cr_task.assert_called_once()
                        state.complete_cr_task.assert_not_called()
                        head.assert_not_called()
                        download.assert_not_called()
                        continue
                    self.assertEqual(result['status'], 'SUCCESS')
                    state.complete_cr_task.assert_called_once()
                    state.fail_cr_task.assert_not_called()
                    expected = {'csv-url': 'https://example.invalid/from-csv.zip',
                                'portal-url': 'https://example.invalid/from-portal.zip'}.get(
                                    mode, 'https://example.invalid/ftp/TSGR_114/Docs/RP-260001.zip')
                    download.assert_called_once_with(expected, root / 'derived/Rel-19/TSG')
                    if mode == 'portal-url':
                        session.get.assert_called_once()
                        session.get.return_value.close.assert_called_once_with()
                    else:
                        session.get.assert_not_called()
                    if mode in ('csv-url', 'portal-url'):
                        head.assert_not_called()
                    else:
                        head.assert_called_once()
                        response.close.assert_called_once_with()

    def test_malformed_csv_prevents_all_downloads(self):
        for wg in range(1, 6):
            module = collector(f'RAN{wg}')
            def forbidden(**kwargs):
                self.fail('Downloader constructed before all CSVs were validated')
            module.TSGDownloader = forbidden
            module._refresh_cr_csv = lambda config: None
            for malformed in ('', 'spec_number,cr_number\n38.001,1\n',
                    'spec_number,cr_number,wg_meeting,tsg_tdoc\n38.001,1\n',
                    'spec_number,cr_number,wg_meeting,tsg_tdoc\n38.001,1,RAN5#999,RP-1,extra\n'):
                with self.subTest(wg=wg, malformed=malformed), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    (root/'cr_list.csv').write_text(malformed)
                    cfg = types.SimpleNamespace(cr_csv_dir=root, wg_name=f'RAN{wg}')
                    failed = []
                    state = types.SimpleNamespace(fail_cr_task=lambda *args: failed.append(args))
                    result = module.run_cr_collect(cfg, state, [f'RAN{wg}#999'])
                    self.assertEqual(result['status'], 'FAILED')
                    self.assertEqual(len(failed), 1)


if __name__ == '__main__':
    unittest.main()
