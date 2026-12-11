#!/usr/bin/env python3
"""Explicit TS validation requires a real selected Section/Spec population."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

WG = os.environ.get('SPECTRA_TEST_WG', 'RAN1')
JSONLD_WGS = ('RAN1', 'RAN2', 'RAN3')
if WG not in JSONLD_WGS:
    raise ValueError('SPECTRA_TEST_WG must select RAN1 through RAN3')
SOURCE = Path(__file__).parents[3] / WG / 'phase-3/ts-parser/validate_ts_jsonld.py'


def run_validation(empty, *, duplicate_spec=False, section_spec_number='38.214',
                   owner_spec_number='38.214', output=None):
    spec = importlib.util.spec_from_file_location('synthetic_ts_validation', SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    section = {'sectionId': '38.214-Rel-19-1', 'sectionNumber': '1', 'sectionTitle': 'Synthetic',
               'level': 1, 'belongsToSpec': 'tdoc:spec/38_214/Rel-19',
               'specNumber': section_spec_number}
    extension = {'@id': 'tdoc:spec/38_214/Rel-19', 'specRelease': 'Rel-19',
                 'specInRelease': 'tdoc:release/Rel_19', 'specVersion': '19.0.0',
                 'hasSection': ['tdoc:section/38.214-Rel-19-1'],
                 'specNumber': owner_spec_number}
    if section_spec_number is None:
        section.pop('specNumber')
    if owner_spec_number is None:
        extension.pop('specNumber')
    graphs = {'sections.jsonld': [] if empty else [section], 'ts_tables.jsonld': [],
              'ts_figures.jsonld': [], 'spec_extensions.jsonld': [] if empty else [extension]}
    if duplicate_spec:
        second = {**section, 'sectionId': '38.214-Rel-19-2', 'sectionNumber': '2'}
        graphs['sections.jsonld'].append(second)
        graphs['spec_extensions.jsonld'].append({**extension,
            'hasSection': ['tdoc:section/' + second['sectionId']]})
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        summary = root / 'ontology/output/tsg/RAN/formal/parsed_ts' / WG / 'parse_summary_release.json'
        summary.parent.mkdir(parents=True)
        count = 2 if duplicate_spec else int(not empty)
        summary.write_text(json.dumps({'total': {'sections': count, 'tables': 0,
            'figures': 0, 'spec_releases': count}, 'per_spec_release': {}}))
        with mock.patch.object(module, 'PROJECT_ROOT', root), \
                mock.patch.object(module, 'load_jsonld', side_effect=lambda _dir, name: {'@graph': graphs[name]}), \
                mock.patch.object(sys, 'argv', ['validate', '--wg', WG]), \
                contextlib.redirect_stdout(output if output is not None else io.StringIO()):
            try:
                module.main()
            except SystemExit as exc:
                return exc.code
        raise AssertionError('validator must exit explicitly')


class SelectedTSValidation(unittest.TestCase):
    def test_one_selected_section_passes(self):
        for wg in JSONLD_WGS:
            with self.subTest(wg=wg), mock.patch.dict(globals(), WG=wg,
                    SOURCE=Path(__file__).parents[3] / wg / 'phase-3/ts-parser/validate_ts_jsonld.py'):
                self.assertEqual(run_validation(False), 0)

    def test_all_empty_graphs_and_zero_summary_fail(self):
        for wg in JSONLD_WGS:
            with self.subTest(wg=wg), mock.patch.dict(globals(), WG=wg,
                    SOURCE=Path(__file__).parents[3] / wg / 'phase-3/ts-parser/validate_ts_jsonld.py'):
                self.assertEqual(run_validation(True), 1)

    def test_section_and_owner_spec_numbers_must_be_present_and_match(self):
        for wg in JSONLD_WGS:
            for section, owner in ((None, '38.214'), ('38.214', None),
                                   ('38.999', '38.214'), ('38.214', '38.999')):
                with self.subTest(wg=wg, section=section, owner=owner), \
                        mock.patch.dict(globals(), WG=wg, SOURCE=Path(__file__).parents[3] /
                                        wg / 'phase-3/ts-parser/validate_ts_jsonld.py'):
                    output = io.StringIO()
                    self.assertEqual(run_validation(False, section_spec_number=section,
                                                    owner_spec_number=owner, output=output), 1)
                    self.assertIn('Section specNumber missing or != owner Spec specNumber',
                                  output.getvalue())

    def test_ran1_duplicate_spec_identity_fails_even_when_counts_match(self):
        # This method exercises RAN1 directly, independent of the suite's WG.
        with mock.patch.dict(globals(), WG='RAN1', SOURCE=Path(__file__).parents[3] /
                             'RAN1/phase-3/ts-parser/validate_ts_jsonld.py'):
            output = io.StringIO()
            self.assertEqual(run_validation(False, duplicate_spec=True, output=output), 1)
            self.assertIn('Duplicate Spec @id', output.getvalue())
            self.assertNotIn('Section specNumber missing or != owner Spec specNumber',
                             output.getvalue())


if __name__ == '__main__':
    unittest.main()
