#!/usr/bin/env python3
"""Selected TR builds retain their population and stop on missing selected inputs."""
import ast
import contextlib
import io
import json
from pathlib import Path
import tempfile
import sys
from datetime import datetime
import unittest

BASE = Path(__file__).parent


def function(filename, name, env):
    path = BASE / filename
    node = next(n for n in ast.parse(path.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
    return env[name]


class SelectedTRScope(unittest.TestCase):
    def test_parser_rejects_zero_and_partial_selected_population(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            env = dict(TR_INPUT_DIR=root, parse_single_tr=lambda *args: None)
            parse = function('01_parse_tr_docs.py', 'parse_all_trs', env)
            with self.assertRaisesRegex(ValueError, '입력 폴더'):
                parse()
            (root / '38.999').mkdir()
            (root / '38.998').mkdir()
            env['parse_single_tr'] = lambda folder, _: (
                {'trStatus': 'Draft', 'scope': '', 'conclusions': ''}
                if folder.name == '38.999' else None)
            with self.assertRaisesRegex(ValueError, '38.998'):
                parse()

    def test_generator_filters_other_tr_mapping_without_ts_index(self):
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path.copy())
        sys.path.insert(0, str(BASE.parents[6] / 'scripts/common'))
        from common.atomic_io import publish_text_set
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            selected = [{'trNumber': '38.999'}]
            impacts = [{'trNumber': number, 'impactsSpec': '38.214'}
                       for number in ('38.999', '38.998')]
            def assertions(*args, output_path):
                output_path.write_text('{"@graph":[]}')
                return output_path
            env = dict(OUTPUT_DIR=root, PROJECT_ROOT=root, CONTEXT={}, json=json, datetime=datetime,
                       tempfile=tempfile, Path=Path, publish_text_set=publish_text_set,
                       load_tr_metadata=lambda: selected, load_impact_mapping=lambda: impacts,
                       check_existing_specs=lambda: set(),
                       generate_tr_impact_id=lambda tr, spec, sec: tr+'-'+spec,
                       create_technical_report_instance=lambda tr, ids: {'@id': tr['trNumber'], 'hasTRImpact': ids},
                       create_tr_impact_instance=lambda impact: {'@id': impact['trNumber']},
                       create_dynamic_instances=lambda *args: [],
                       write_study_assertions_document=assertions,
                       canonical_document=lambda data, **kwargs: data)
            main = function('02_generate_tr_jsonld.py', 'main', env)
            main()
            rows = json.loads((root / 'tr_impacts.jsonld').read_text())['@graph']
            self.assertEqual(rows, [{'@id': '38.999'}])
            meta = json.loads((root / 'generation_metadata.json').read_text())['statistics']
            self.assertEqual((meta['sourceImpactRows'], meta['selectedImpactRows']), (2, 1))
            original = (root / 'tr_impacts.jsonld').read_bytes()
            selected.clear()
            with self.assertRaisesRegex(ValueError, '비었거나'):
                main()
            self.assertEqual((root / 'tr_impacts.jsonld').read_bytes(), original)

    def test_validator_empty_population_fails(self):
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path.copy())
        sys.path.insert(0, str(BASE.parents[6] / 'scripts/common'))
        from common.atomic_io import write_json_atomic
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            env = dict(LOGS_DIR=root, INSTANCE_DIR=root, PHASE1_SPECS=root/'specs.jsonld',
                       json=json, datetime=datetime, load_graph=lambda *args: [],
                       write_json_atomic=write_json_atomic)
            main = function('03_validate_jsonld.py', 'main', env)
            self.assertEqual(main(), 1)
            self.assertEqual(json.loads((root/'jsonld_validation_report.json').read_text())['status'], 'FAIL')


if __name__ == '__main__':
    unittest.main()
