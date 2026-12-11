#!/usr/bin/env python3
"""TS-only references resolve to a Spec present in the source release."""
import argparse
import ast
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name('parse_ts_docx.py')
sys.path.insert(0, str(SOURCE.resolve().parents[7] / 'scripts' / 'common'))
from common.atomic_io import publish_text_set


class ReferenceScope(unittest.TestCase):
    def test_parser_omits_unavailable_release_and_retains_same_release_reference(self):
        tree = ast.parse(SOURCE.read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in {'main', 'extract_references', '_release_of'}]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            releases = [('38.401', 'Rel-19'), ('38.413', 'Rel-18'), ('38.423', 'Rel-19')]
            parsed = {}
            for spec, release in releases:
                sec = SimpleNamespace(section_id=f'{spec}-{release}-1', section_title='Scope',
                    _body_paragraphs=['TS 38.413 and TS 38.423'], _table_cells=[],
                    references=[], references_spec=[], is_void=False)
                parsed[(spec, release)] = SimpleNamespace(spec_number=spec, release=release,
                    sections=[sec], tables=[], figures=[], warnings=[], parts=[], spec_version='19.0.0')
            citation = SimpleNamespace(resolve=lambda *args: set(),
                is_change_history_section=lambda title: False,
                is_references_section=lambda title: False, build_bibliography=lambda paragraphs: {})
            scope = SimpleNamespace(pairs=[(*key, root) for key in releases], skipped=[],
                excluded_specs=[], scope_specs={spec for spec, _ in releases})
            env = dict(argparse=argparse, PROJECT_ROOT=root, TS_DIR=root,
                Path=Path, re=re, json=json, datetime=datetime, ts_citation=citation,
                publish_text_set=publish_text_set,
                SectionData=object, TSParseResult=object,
                REF_CROSS_TS_ONLY=re.compile(r'TS\s*(38|37)\.(\d{3})'),
                find_body_parts=lambda path: [], release_scope=lambda *args: scope,
                parse_spec_release=lambda spec, release, path: parsed[(spec, release)],
                to_output_dict=lambda result: {'referencesSpec': result.sections[0].references_spec})
            exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), env)
            with patch('sys.argv', [str(SOURCE)]), redirect_stdout(io.StringIO()):
                env['main']()
            section = parsed[('38.401', 'Rel-19')].sections[0]
            self.assertEqual(section.references_spec, ['38.423'])
            output = root / 'ontology/output/tsg/RAN/formal/parsed_ts/RAN3/ts_38.401_Rel-19.json'
            self.assertEqual(json.loads(output.read_text())['referencesSpec'], ['38.423'])


if __name__ == '__main__':
    unittest.main()
