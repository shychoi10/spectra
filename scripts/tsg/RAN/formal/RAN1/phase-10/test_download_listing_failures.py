#!/usr/bin/env python3
"""A failed listing cannot stand in for an empty meeting directory."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock

import requests

SOURCE = Path(__file__).resolve().parent / 'data-collection' / '01_download_meeting.py'
sys.path.insert(0, str(Path(__file__).resolve().parents[6] / 'scripts/common/common'))
from source_http import describe_request_failure


def load(names, namespace):
    names = {'_source_get', *names}
    nodes = [n for n in ast.parse(SOURCE.read_text(encoding='utf-8')).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace


class DownloadListingFailures(unittest.TestCase):
    def setUp(self):
        self.ns = dict(requests=requests, SESSION=Mock(), BASE_FTP_URL='https://example.invalid/',
                       Path=Path, unquote=lambda s: s,
                       describe_request_failure=describe_request_failure,
                       source_headers=lambda: {'User-Agent': 'SPECTRA/1.0'},
                       minutes_recognizer=types.SimpleNamespace(archived=lambda _: 0,
                           decide=lambda *_: {'status': 'COMPLETE'}))

    def test_report_root_access_failure_is_not_an_unpublished_report(self):
        self.ns['SESSION'].get.side_effect = requests.ConnectionError('synthetic outage')
        load(['discover_report_folders'], self.ns)
        with self.assertRaisesRegex(RuntimeError, '목록'):
            self.ns['discover_report_folders']('TSGR1_123')

    def test_report_root_keeps_status_but_omits_auth_challenge_and_exception_chain(self):
        response = requests.Response()
        response.status_code = 407
        response.headers["Proxy-Authenticate"] = "Basic realm=synthetic-private-value"
        self.ns["SESSION"].get.side_effect = requests.HTTPError(
            "synthetic-raw-exception", response=response
        )
        load(["discover_report_folders"], self.ns)
        with self.assertRaisesRegex(RuntimeError, "HTTP 407") as raised:
            self.ns["discover_report_folders"]("TSGR1_123")
        self.assertNotIn("synthetic-private-value", str(raised.exception))
        self.assertNotIn("synthetic-raw-exception", str(raised.exception))
        self.assertIn("Proxy-Authenticate 있음", str(raised.exception))
        self.assertTrue(raised.exception.__suppress_context__)
        self.ns["SESSION"].headers.update.assert_called_once_with({"User-Agent": "SPECTRA/1.0"})

    def test_docs_access_failure_is_not_an_empty_docs_directory(self):
        self.ns['SESSION'].get.side_effect = requests.ConnectionError('synthetic outage')
        load(['scan_ftp_flat'], self.ns)
        with self.assertRaisesRegex(RuntimeError, '목록'):
            self.ns['scan_ftp_flat']('https://example.invalid/TSGR1_123/Docs/')

    def test_nested_report_access_failure_is_an_error(self):
        self.ns.update(discover_report_folders=lambda _: ['Report'],
                       parse_listing=lambda *_: (['Final_Minutes.docx'], ['History'], {}))
        self.ns['SESSION'].get.side_effect = [types.SimpleNamespace(text='synthetic', raise_for_status=lambda: None),
                                             requests.ConnectionError('synthetic nested outage')]
        load(['check_final_report'], self.ns)
        self.assertEqual('ERROR', self.ns['check_final_report']('TSGR1_123')['status'])


if __name__ == '__main__':
    unittest.main()
