#!/usr/bin/env python3
"""TR builds retain selected source coverage and the cover-declared release."""
import ast
import contextlib
import io
import json
import logging
from pathlib import Path
import re
import sys
import tempfile
import unittest

BASE = Path(__file__).parent


def function(filename, name, env):
    path = BASE / filename
    env.setdefault("Path", Path)
    node = next(n for n in ast.parse(path.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
    return env[name]


class SelectedTRScope(unittest.TestCase):
    def test_partial_parse_preserves_previous_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('38.998', '38.999'):
                (root / name).mkdir()
            output = root / 'tr_documents.json'
            output.write_text('previous output')
            env = dict(TR_INPUT_DIR=root, OUTPUT_DIR=root, re=re, json=json,
                logger=logging.getLogger('synthetic-tr'), extract_tr_number=lambda name: name,
                parse_single_tr=lambda path, _: None if path.name == '38.999' else {'trNumber': path.name})
            with self.assertRaises(SystemExit):
                function('01_parse_tr_docs.py', 'main', env)()
            self.assertEqual(output.read_text(), 'previous output')

    def test_mapping_is_restricted_to_selected_trs_and_invalid_population_preserves_output(self):
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path.copy())
        sys.path.insert(0, str(BASE.parents[6] / 'scripts/common'))
        from common.atomic_io import write_text_atomic
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temp)
            documents = [{'trNumber': '38.999'}]
            seen = []
            env = dict(OUTPUT_DIR=root, PROJECT_ROOT=root, json=json,
                logger=logging.getLogger('synthetic-tr'), load_tr_documents=lambda: documents,
                load_csv_mapping=lambda: [{'trNumber': number} for number in ('38.998', '38.999')],
                generate_tr_instances=lambda docs: [],
                generate_impact_instances=lambda rows: seen.extend(rows) or [],
                build_hasTRImpact=lambda trs, impacts: trs,
                canonical_document=lambda data, **kw: data,
                write_study_assertions_document=lambda *args: None,
                write_text_atomic=write_text_atomic)
            main = function('02_generate_tr_jsonld.py', 'main', env)
            main()
            self.assertEqual(seen, [{'trNumber': '38.999'}])
            before = (root / 'tr_ontology.jsonld').read_bytes()
            for values in ([], [{'trNumber': '38.999'}, {'trNumber': '38.999'}], [{'trNumber': ''}]):
                documents[:] = values
                with self.assertRaises(ValueError):
                    main()
                self.assertEqual((root / 'tr_ontology.jsonld').read_bytes(), before)

    def test_cover_release_overrides_conflicting_filename(self):
        env = dict(select_main_docx=lambda _: Path('38744-i00.docx'), extract_tr_number=lambda _: '38.744',
            extract_version_and_release=lambda _: ('18.0.0', 'Rel-18'),
            extract_version_release_from_cover=lambda _: ('19.1.0', 'Rel-19'),
            infer_tr_status=lambda *args: 'Living',
            docx_text=type('Reader', (), {'open_document': staticmethod(lambda _: object())}),
            extract_heading1_sections=lambda _: {}, extract_scope=lambda _: '', extract_conclusions=lambda _: '',
            extract_title=lambda *args: 'Synthetic', extract_rp_numbers=lambda *args, **kw: (None, None),
            extract_tr_references=lambda *args: [], logger=logging.getLogger('synthetic-tr'))
        result = function('01_parse_tr_docs.py', 'parse_single_tr', env)(Path('38.744'), {'38.744'})
        self.assertEqual((result['trVersion'], result['targetRelease']), ('19.1.0', 'Rel-19'))


if __name__ == '__main__':
    unittest.main()
