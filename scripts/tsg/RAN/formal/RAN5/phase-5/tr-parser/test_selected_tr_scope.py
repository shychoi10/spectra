#!/usr/bin/env python3
"""Selected RAN5 reports retain cover provenance and matching impact records."""
import ast
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).with_name('01_parse_tr_docs.py')
sys.path.insert(0, str(SOURCE.parents[7] / 'scripts/common'))
from common.atomic_io import write_text_atomic  # noqa: E402


def function(name, env):
    env.setdefault('Path', Path)
    node = next(n for n in ast.parse(SOURCE.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), env)
    return env[name]


class SelectedTRScope(unittest.TestCase):
    def test_mapping_only_contains_selected_reports(self):
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            root = Path(td)
            (root / '38.999').mkdir()
            output = root / 'output'
            report = dict(trNumber='38.999', trVersion='19.0.0', trStatus='Completed',
                          scope='Synthetic scope', conclusions='', referencesTR=[])
            env = dict(os=os, json=json, write_text_atomic=write_text_atomic,
                       TR_INPUT_DIR=root, OUTPUT_DIR=output,
                       PROJECT_ROOT=root, extract_tr_number=lambda name: name,
                       parse_single_tr=lambda *a: report,
                       load_impact_mapping=lambda: [dict(trNumber=n, impactType='NoChange')
                                                    for n in ('38.998', '38.999')],
                       write_study_assertions_document=lambda *a: None)
            function('main', env)()
            impacts = json.loads((output / 'tr_impacts.json').read_text())
            self.assertEqual([row['trNumber'] for row in impacts], ['38.999'])
            previous = (output / 'tr_documents.json').read_bytes()
            (root / '38.998').mkdir()
            env['parse_single_tr'] = lambda path, *a: None if path.name == '38.998' else report
            with self.assertRaises(SystemExit):
                env['main']()
            self.assertEqual((output / 'tr_documents.json').read_bytes(), previous)

    def test_cover_release_overrides_filename_release(self):
        env = dict(os=SimpleNamespace(listdir=lambda _: ['38999-i00.docx']),
                   select_main_docx_filename=lambda *a: '38999-i00.docx',
                   extract_tr_number=lambda _: '38.999',
                   extract_version_and_release=lambda _: ('18.0.0', 'Rel-18'),
                   docx_text=SimpleNamespace(open_document=lambda _: object()),
                   extract_version_release_from_cover=lambda _: ('19.1.0', 'Rel-19'),
                   infer_tr_status=lambda _: 'Completed', extract_heading1_sections=lambda _: {},
                   extract_scope=lambda _: '', extract_conclusions=lambda _: '',
                   extract_title=lambda *a: 'Synthetic title',
                   extract_rp_numbers=lambda *a, **kw: (None, None),
                   extract_tr_references=lambda *a: [])
        result = function('parse_single_tr', env)(Path('38.999'), '38.999', {'38.999'})
        self.assertEqual((result['trVersion'], result['targetRelease']), ('19.1.0', 'Rel-19'))


if __name__ == '__main__':
    unittest.main()
