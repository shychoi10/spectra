"""Required TS structure links gate each spec commit; optional Release stays optional."""
import argparse
import ast
import contextlib
import io
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest import mock

SOURCE = Path(__file__).parent / 'neo4j/01_load_ts_structure.py'
FORMAL_ROOT = Path(__file__).resolve().parents[2]


class StructureTransaction(unittest.TestCase):
    def _main_before_first_write(self, wg, driver, create_indexes):
        """실제 WG main을 실행하며 입력 읽기와 DB I/O만 대체한다."""
        source = FORMAL_ROOT / wg / 'phase-3/neo4j/01_load_ts_structure.py'
        tree = ast.parse(source.read_text())
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        env = dict(argparse=argparse, sys=sys, time=time, Path=Path,
                   NEO4J_URI='unused', NEO4J_USER='unused', NEO4J_PASSWORD='unused',
                   BATCH_SIZE=1, OWNED_REL_TYPES=[],
                   GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                   load_jsonld=lambda name: [],
                   load_all_parsed=lambda: [dict(spec_number='38.101-1', release='Rel-19',
                                                 sections=[], tables=[], figures=[])],
                   create_indexes=create_indexes, reconcile_structure=lambda *a: ({}, {}))
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(source), 'exec'), env)
        return env['main']

    def test_connectivity_interrupt_survives_close_failure_all_five_wgs(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for close_error_type in (RuntimeError, KeyboardInterrupt, SystemExit):
                with self.subTest(wg=wg, close_error=close_error_type.__name__):
                    interrupted = KeyboardInterrupt('connectivity interrupted')
                    driver = SimpleNamespace(
                        verify_connectivity=mock.Mock(side_effect=interrupted),
                        session=mock.Mock(), close=mock.Mock(side_effect=close_error_type('close failed')))
                    create_indexes = mock.Mock()
                    main = self._main_before_first_write(wg, driver, create_indexes)
                    with mock.patch.object(sys, 'argv', ['loader']), contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(KeyboardInterrupt) as raised:
                            main()
                    self.assertIs(raised.exception, interrupted)
                    driver.verify_connectivity.assert_called_once_with()
                    driver.close.assert_called_once_with()
                    driver.session.assert_not_called()
                    create_indexes.assert_not_called()

    def test_index_interrupt_survives_close_failure_all_five_wgs(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for close_error_type in (RuntimeError, KeyboardInterrupt, SystemExit):
                with self.subTest(wg=wg, close_error=close_error_type.__name__):
                    interrupted = KeyboardInterrupt('index creation interrupted')
                    session = mock.MagicMock()
                    session.__enter__.return_value = session
                    driver = SimpleNamespace(
                        verify_connectivity=mock.Mock(), session=mock.Mock(return_value=session),
                        close=mock.Mock(side_effect=close_error_type('close failed')))
                    create_indexes = mock.Mock(side_effect=interrupted)
                    main = self._main_before_first_write(wg, driver, create_indexes)
                    with mock.patch.object(sys, 'argv', ['loader']), contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(KeyboardInterrupt) as raised:
                            main()
                    self.assertIs(raised.exception, interrupted)
                    driver.verify_connectivity.assert_called_once_with()
                    create_indexes.assert_called_once_with(session)
                    driver.close.assert_called_once_with()
                    session.begin_transaction.assert_not_called()

    def test_close_failure_alone_is_propagated_all_five_wgs(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for error_type in (RuntimeError, KeyboardInterrupt, SystemExit):
                with self.subTest(wg=wg, close_error=error_type.__name__):
                    close_error = error_type('close failed')
                    session = mock.MagicMock()
                    session.__enter__.return_value = session
                    driver = SimpleNamespace(
                        verify_connectivity=mock.Mock(), session=mock.Mock(return_value=session),
                        close=mock.Mock(side_effect=close_error))
                    create_indexes = mock.Mock()
                    main = self._main_before_first_write(wg, driver, create_indexes)
                    with mock.patch.object(sys, 'argv', ['loader', '--dry-run']), contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(error_type) as raised:
                            main()
                    self.assertIs(raised.exception, close_error)
                    driver.close.assert_called_once_with()
                    create_indexes.assert_not_called()
                    session.begin_transaction.assert_not_called()

    def test_required_missing_and_optional_release(self):
        tree = ast.parse(SOURCE.read_text())
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        for missing in ('hub', 'section', 'top-level', 'release', None):
            with self.subTest(missing=missing):
                tx = SimpleNamespace(commit=mock.Mock())
                session = mock.MagicMock()
                session.__enter__.return_value = session
                session.begin_transaction.return_value = tx
                driver = SimpleNamespace(verify_connectivity=lambda: None,
                                         session=lambda: session, close=mock.Mock())
                env = dict(argparse=argparse, sys=sys, time=time, NEO4J_URI='unused',
                    NEO4J_USER='unused', NEO4J_PASSWORD='unused', BATCH_SIZE=1, OWNED_REL_TYPES=[],
                    GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                    load_all_parsed=lambda: [dict(spec_number='38.101-1', release='Rel-19',
                        sections=[dict(sectionId='38.101-1-Rel-19-1', parentSectionId=None)],
                        tables=[], figures=[])],
                    create_indexes=lambda db: None, reconcile_structure=lambda *a: ({}, {}),
                    load_release_spec_nodes=lambda *a: (1, int(missing != 'hub'), int(missing != 'release')),
                    load_sections=lambda *a: (1, int(missing != 'section')),
                    _touches=lambda *a: True, load_hierarchy=lambda *a: 0, load_has_section=lambda *a: int(missing != 'top-level'),
                    load_tables=lambda *a: (0, 0), load_figures=lambda *a: (0, 0),
                    load_refs_section=lambda *a: 0, load_refs_spec=lambda *a: 0,
                    stamp_labels=lambda *a, **kw: [])
                exec(compile(ast.Module(body=[main], type_ignores=[]), str(SOURCE), 'exec'), env)
                with mock.patch.object(sys, 'argv', ['loader']), contextlib.redirect_stdout(io.StringIO()):
                    if missing in ('hub', 'section', 'top-level'):
                        with self.assertRaises(RuntimeError):
                            env['main']()
                        tx.commit.assert_not_called()
                    else:
                        env['main']()
                        tx.commit.assert_called_once_with()
                driver.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
