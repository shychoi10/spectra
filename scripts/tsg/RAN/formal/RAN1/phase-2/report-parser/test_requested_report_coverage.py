#!/usr/bin/env python3
"""A requested report batch must be complete before parsing any meeting."""
import argparse
import ast
import contextlib
from datetime import datetime
import io
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

WG = os.environ.get('SPECTRA_TEST_WG', 'RAN1')
if WG not in {'RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'}:
    raise ValueError('SPECTRA_TEST_WG must select RAN1 through RAN5')
SOURCE = Path(__file__).parents[3] / WG / 'phase-2/report-parser/01_parse_all.py'


def functions():
    nodes = [n for n in ast.parse(SOURCE.read_text(encoding='utf-8')).body
             if isinstance(n, ast.FunctionDef) and n.name in ('_filter_reports', 'main')]
    ns = {'Path': Path, 'argparse': argparse, 'sys': sys, 'datetime': datetime,
          '_canonical_meeting_id': lambda value: value.replace('-e', ''),
          'ReportParser': types.SimpleNamespace(_extract_meeting_id=lambda p: p.stem)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns


class RequestedCoverage(unittest.TestCase):
    def test_partial_selection_stops_before_parsing(self):
        ns = functions()
        with tempfile.TemporaryDirectory() as temp:
            ns.update(OUTPUT_DIR=Path(temp), INPUT_DIR=Path(temp), EMBEDDED_DIR=Path(temp),
                      INSTANCES_DIR=Path(temp),
                      get_all_reports=lambda: [Path(f'{WG}#123.docx')],
                      parse_single_report=mock.Mock(side_effect=AssertionError('must not parse')))
            with mock.patch.object(sys, 'argv', ['parse', '--meetings', f'{WG}#123', f'{WG}#124']):
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as result:
                    ns['main']()
            self.assertEqual(result.exception.code, 2)
            ns['parse_single_report'].assert_not_called()

    def test_canonical_alias_counts_as_present(self):
        ns = functions()
        reports = [Path(f'{WG}#123.docx'), Path(f'{WG}#123b.docx')]
        self.assertEqual(ns['_filter_reports'](reports, [f'{WG}#123-e']), reports[:1])


if __name__ == '__main__':
    unittest.main()
