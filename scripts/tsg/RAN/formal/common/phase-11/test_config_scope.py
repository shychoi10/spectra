"""Explicit scopes and selected paths preserve exact TS scope semantics."""
import ast
from dataclasses import dataclass, field
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]


class ConfigScope(unittest.TestCase):
    def load_fixture(self, root, ts):
        path = ROOT / 'scripts/tsg/RAN/formal/RAN5/phase-11/core/config_ext.py'
        node = next(n for n in ast.parse(path.read_text()).body
                    if isinstance(n, ast.ClassDef) and n.name == 'Phase11Config')
        env = dict(__name__=__name__, dataclass=dataclass, field=field, Path=Path,
            PROJECT_ROOT=root, json=json, PipelineConfig=object,
            load_config=lambda path: types.SimpleNamespace(wg='RAN5', ftp_verify_ssl=True),
            _p10_mod=types.SimpleNamespace(state_path_for_config=lambda *a, **kw: root/'state.json'),
            require_tls_verification=lambda value: value,
            axis=types.SimpleNamespace(ftp_url=lambda *a, **kw: 'https://synthetic.invalid/',
                plenary_of=lambda *a: 'RAN', tree_path=lambda *a, **kw: root/'logs'))
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
        config_path = root/'config.json'
        config_path.write_text(json.dumps({'phase11': {'ts': ts}}))
        return env['Phase11Config'].load(config_path)

    def test_autodiscovery_uses_overridden_directory_and_explicit_empty_stays_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'selected/38.001').mkdir(parents=True)
            config = self.load_fixture(root, {'docx_input_dir': 'selected'})
            self.assertEqual(config.ts_scope_specs, ['38.001'])
            self.assertEqual(config.wg_name, 'RAN5')
            for attr in ('cr_csv_dir', 'cr_docx_input_dir', 'tr_docx_input_dir', 'tr_impact_csv'):
                self.assertIn('RAN5', getattr(config, attr).parts)
            config = self.load_fixture(root, {'docx_input_dir': 'selected', 'scope_specs': []})
            self.assertEqual(config.ts_scope_specs, [])

    def test_rejects_invalid_scope_before_using_it(self):
        for scope in (None, '38.001', [' '], [1], ['38.001', '38.001']):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as temp:
                with self.assertRaisesRegex(ValueError, 'scope_specs'):
                    self.load_fixture(Path(temp), {'scope_specs': scope})


class Ran1ConfigScope(unittest.TestCase):
    wg = 'RAN1'

    def setUp(self):
        for name in ('socket.socket.connect', 'socket.create_connection'):
            guard = patch(name, side_effect=AssertionError('synthetic test: transport denied'))
            guard.start()
            self.addCleanup(guard.stop)
        credentials = patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-fixture'})
        credentials.start()
        self.addCleanup(credentials.stop)
        path = ROOT / f'scripts/tsg/RAN/formal/{self.wg}/phase-11/core/config_ext.py'
        name = f'_{self.wg.lower()}_config_scope_fixture'
        spec = importlib.util.spec_from_file_location(name, path)
        self.module = importlib.util.module_from_spec(spec)
        modules = patch.dict(sys.modules, {name: self.module})
        modules.start()
        self.addCleanup(modules.stop)
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        spec.loader.exec_module(self.module)

    def test_actual_loader_rejects_malformed_scope_then_recovers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'config.json'
            for scope in (None, '38.201', [' '], [1], [True], [{}], [['38.201']],
                          ['38.201', '38.201']):
                with self.subTest(scope=scope):
                    path.write_text(json.dumps({'phase11': {'ts': {'scope_specs': scope}}}))
                    before = path.read_bytes()
                    with self.assertRaisesRegex(ValueError, 'scope_specs'):
                        self.module.load_phase11_config(path)
                    self.assertEqual(path.read_bytes(), before)
                    path.write_text(json.dumps({'phase11': {'ts': {'scope_specs': ['38.201']}}}))
                    config = self.module.load_phase11_config(path)
                    self.assertEqual(config.validate_spec_number('38.201'), (True, ''))
                    self.assertFalse(config.validate_spec_number('38.2')[0])

    def test_actual_defaults_explicit_empty_and_public_path_helpers(self):
        config = self.module.load_phase11_config()
        self.assertEqual(config.wg_name, self.wg)
        self.assertEqual(config.ts_collection, f'{self.wg.lower()}_ts_sections')
        self.assertEqual(config.phase10_state_path, config._phase10_state_file)
        self.assertEqual(config.get_ts_docx_dir('38.201'), config.ts_docx_input_dir / '38.201')
        self.assertEqual(config.get_tr_docx_dir('38.901'), config.tr_docx_input_dir / '38.901')
        for kind in ('ts', 'tr', 'ts_vdb', 'tr_vdb'):
            self.assertIn(self.wg, config.parsed_dir(kind).parts)
        with self.assertRaises(ValueError):
            config.parsed_dir('invalid')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'config.json'
            path.write_text(json.dumps({'phase11': {'ts': {'scope_specs': []}}}))
            config = self.module.load_phase11_config(path)
            self.assertEqual(config.ts_scope_specs, [])
            self.assertFalse(config.validate_spec_number('38.201')[0])


class Ran2ConfigScope(Ran1ConfigScope):
    wg = 'RAN2'


if __name__ == '__main__':
    unittest.main()
