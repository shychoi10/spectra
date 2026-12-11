"""Standalone label CLI parses modes before credentials and closes failed clients."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT/'scripts/common'))
from common import credentials


def load_label_module():
    path = Path(__file__).with_name('add_neo4j_section_labels.py')
    spec = importlib.util.spec_from_file_location('_label_cli_synthetic', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LabelCli(unittest.TestCase):
    def test_import_is_available_before_credentials_are_configured(self):
        with patch.object(credentials, 'neo4j_password', side_effect=AssertionError('early credentials')):
            self.assertIn('RAN4', load_label_module().PLAN)

    def test_help_and_conflicting_modes_never_open_a_database(self):
        module = load_label_module()
        for flags, expected in ((['--help'], 0), (['--dry-run', '--apply'], 2)):
            with self.subTest(flags=flags), patch.object(module.GraphDatabase, 'driver') as driver, \
                 patch.object(credentials, 'neo4j_auth', side_effect=AssertionError('early credentials')), \
                 patch.object(sys, 'argv', ['labels.py', *flags]), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    module.main()
                self.assertEqual(caught.exception.code, expected)
                driver.assert_not_called()

    def test_database_failure_closes_session_and_driver(self):
        module = load_label_module()
        events = []
        @contextlib.contextmanager
        def session():
            try:
                yield SimpleNamespace()
            finally:
                events.append('session_closed')
        @contextlib.contextmanager
        def driver_context():
            try:
                yield SimpleNamespace(session=session)
            finally:
                events.append('driver_closed')
        auth = ('synthetic-user', 'synthetic-password')
        with patch.object(module, 'PLAN', {'RAN4': {'operations': [('ConformanceTest', [])]}}), \
             patch.object(module.credentials, 'neo4j_auth', return_value=auth), \
             patch.object(module.axis, 'bolt_uri', return_value='bolt://synthetic'), \
             patch.object(module.GraphDatabase, 'driver', return_value=driver_context()) as driver, \
             patch.object(module, 'stamp_labels', side_effect=RuntimeError('synthetic query failure')), \
             patch.object(sys, 'argv', ['labels.py']), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 1)
            driver.assert_called_once_with('bolt://synthetic', auth=auth)
        self.assertEqual(events, ['session_closed', 'driver_closed'])


if __name__ == '__main__':
    unittest.main()
