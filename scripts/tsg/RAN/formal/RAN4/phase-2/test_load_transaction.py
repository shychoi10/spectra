"""A failed replacement preserves the previous report graph generation."""
import ast
import contextlib
from copy import deepcopy
import importlib.util
import io
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch
import uuid

SOURCE = Path(__file__).parent / "neo4j/01_load_decisions.py"


class ReportTransaction(unittest.TestCase):
    def test_replacement_and_cleanup_share_one_commit(self):
        node = next(n for n in ast.parse(SOURCE.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == "main")
        for fail_at in ("node", "cleanup", "dispositions", None):
            if fail_at == "dispositions" and SOURCE.name == "03_load_embedded.py":
                continue
            with self.subTest(fail_at=fail_at):
                result = MagicMock()
                result.single.return_value = dict(agr=1, con=1, wa=1, tbl=1, cnt=1, fig=1, disc=1, fig_cnt=1, tbl_cnt=1, cht_cnt=1)
                result.__iter__.return_value = iter([])
                tx = MagicMock()
                tx.__enter__.return_value = tx
                tx.run.return_value = result
                session = MagicMock()
                session.__enter__.return_value = session
                session.run.return_value = result
                session.begin_transaction.return_value = tx
                session.execute_write.side_effect = lambda fn, *args: fn(session, *args)
                driver = SimpleNamespace(session=lambda: session, close=Mock())
                calls = []

                def writer(db, *args, **kw):
                    calls.append(db)
                    if fail_at == "node":
                        raise RuntimeError("synthetic node failure")

                def cleanup(db, *args, **kw):
                    calls.append(db)
                    if fail_at == "cleanup":
                        raise RuntimeError("synthetic cleanup failure")

                def dispositions(db, *args, transaction=None):
                    self.assertIs(transaction, tx)
                    calls.append(transaction)
                    if fail_at == "dispositions":
                        raise RuntimeError("synthetic disposition failure")
                    return {}

                files = {f"resolutions_{kind}.jsonld": [{"resolutionId": kind}]
                         for kind in ("agreements", "conclusions", "working_assumptions")}
                files.update({f"{kind}s.jsonld": [{f"{kind}Id": kind}]
                              for kind in ("table", "figure", "chart")})
                files['summaries.jsonld'] = []
                files['discussions.jsonld'] = [{'@id': 'tdoc:R5-000001', 'discussionText': 'Synthetic'}]
                env = dict(create_summary_relationships=lambda db, rows: calls.append(db) or [],
                           prepare_for_wg=lambda wg: [], _accept_inputs=lambda: files,
                           load_agenda_retention=lambda *a: {}, PROJECT_ROOT=Path("unused"),
                           NEO4J_URI="unused", NEO4J_USER="unused", NEO4J_PASSWORD="unused",
                           GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                           create_indexes=lambda db: None,
                           create_resolution_relationships=lambda db, rows: calls.append(db) or [],
                           backfill_agenda_items_and_rematch=lambda db, *a: calls.append(db) or
                           dict(valid_backfill=0, invalid_miss=0),
                           guarded_cleanup=cleanup, load_dispositions=dispositions,
                           prepare_disposition_indexes=lambda db: None,
                           finalize_disposition_transaction=lambda db, stats: {},
                           record_disposition_commit_failure=lambda stats, error: None,
                           reclaim_stale_edges=cleanup, sweep_orphan_backfill_agenda_items=None,
                           _ATTACHMENT_RELATIONS=(), uuid=uuid,
                           _AttachAccounting=lambda: SimpleNamespace(
                               expect=lambda *names: None, report=lambda: None))
                for name in ("cleanup_stale_resolutions", "cleanup_stale_nodes", "create_resolution_nodes",
                             "create_references_relationships", "create_table_nodes",
                             "create_table_relationships", "create_has_table_relationships",
                             "create_figure_nodes", "create_figure_relationships",
                             "create_contained_in_relationships", "create_has_embedded_relationships",
                             "create_has_figure_relationships", "create_summary_nodes", "create_chart_nodes",
                             "create_chart_relationships", "create_has_chart_relationships",
                             "create_conclusion_nodes", "create_about_tdoc_relationships",
                             "update_discussion_text", "remove_stale_discussion_text"):
                    env[name] = writer
                exec(compile(ast.Module([node], []), str(SOURCE), "exec"), env)
                with contextlib.redirect_stdout(io.StringIO()):
                    if fail_at:
                        with self.assertRaises(RuntimeError):
                            env["main"]()
                        tx.commit.assert_not_called()
                        self.assertIs(tx.__exit__.call_args.args[0], RuntimeError)
                    else:
                        env["main"]()
                        tx.commit.assert_called_once_with()
                self.assertTrue(calls)
                self.assertTrue(all(db is tx for db in calls))
                driver.close.assert_called_once_with()

    def test_actual_all_wg_main_renews_run_and_accounting_after_repeat_or_failure(self):
        """Run real main/relationship/reclaim functions with synthetic I/O boundaries.

        Queries are captured rather than interpreted as Cypher. Transaction
        commit/exception boundaries remain covered by the existing test above.
        """
        root = Path(__file__).resolve().parents[6]
        for number in range(1, 6):
            wg = f'RAN{number}'
            common = root / 'scripts/tsg/RAN/formal/common'
            path = root / f'scripts/tsg/RAN/formal/{wg}/phase-2/neo4j/01_load_decisions.py'
            with self.subTest(wg=wg), patch.object(
                    sys, 'path', [str(root / 'scripts/common'), str(common), *sys.path]), \
                    patch.dict(sys.modules), contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(socket.socket, 'connect', side_effect=AssertionError('network forbidden')), \
                    patch.object(socket, 'create_connection', side_effect=AssertionError('network forbidden')):
                from common import credentials
                spec = importlib.util.spec_from_file_location(f'synthetic_{wg}_report_loader', path)
                module = importlib.util.module_from_spec(spec)
                with patch.object(credentials, 'neo4j_password', return_value='synthetic'):
                    spec.loader.exec_module(module)
                original_relations = module.ATTACHMENTS._expected
                files = {f'resolutions_{kind}.jsonld': [{
                    'resolutionId': f'{kind}-999-7.1-001', 'content': 'Synthetic decision',
                    'sequence': 1, 'madeAt': f'tdoc:meeting/{wg}_999',
                    'resolutionBelongsTo': 'tdoc:agenda/999-7.1',
                    'references': [f'tdoc:R{number}-0000001'],
                }] for kind in ('agreements', 'conclusions', 'working_assumptions')}
                files.update({f'{kind}s.jsonld': [] for kind in ('table', 'figure', 'chart')})
                files['summaries.jsonld'] = []
                files['discussions.jsonld'] = []
                attempts = []
                failing = {'error': None}

                def driver_factory(*args, **kwargs):
                    result = MagicMock()
                    result.single.return_value = dict(
                        agr=1, con=1, wa=1, tbl=0, fig=0, disc=0, cnt=0, c=0,
                        n=1, match_type='exact')
                    result.__iter__.side_effect = lambda: iter(())
                    tx = MagicMock()
                    tx.__enter__.return_value = tx
                    captured = []

                    def run(query, **params):
                        captured.append((query, params))
                        if failing['error'] and 'MATCH (t:Tdoc {tdocNumber: $tdocNum})' in query:
                            error, failing['error'] = failing['error'], None
                            raise error('synthetic relationship transport')
                        return result

                    tx.run.side_effect = run
                    session = MagicMock()
                    session.__enter__.return_value = session
                    session.run.return_value = result
                    session.execute_write.side_effect = lambda callback, *a: callback(session, *a)
                    session.begin_transaction.return_value = tx
                    driver = SimpleNamespace(session=lambda: session, close=Mock())
                    attempts.append((driver, tx, captured))
                    return driver

                def cleanup(tx, project_root, actual_wg, reclaim, sweep, source=None):
                    self.assertEqual(actual_wg, wg)
                    return reclaim(tx)

                with patch.object(module, 'load_jsonld', side_effect=lambda name: deepcopy(files[name])), \
                        patch.object(module, 'prepare_for_wg', return_value=[]), \
                        patch.object(module, 'load_agenda_retention', return_value={}), \
                        patch.object(module, 'guarded_cleanup', side_effect=cleanup), \
                        patch.object(module, 'load_dispositions', return_value={}), \
                        patch.object(module, 'finalize_disposition_transaction', return_value={}), \
                        patch.object(module.GraphDatabase, 'driver', side_effect=driver_factory):
                    successful_rows = None
                    previous_run, previous_accounting = module.RUN, module.ATTACHMENTS
                    for _ in range(2):
                        module.main()
                        driver, tx, captured = attempts[-1]
                        self.assertNotEqual(module.RUN, previous_run)
                        self.assertIsNot(module.ATTACHMENTS, previous_accounting)
                        self.assertEqual(module.ATTACHMENTS._expected, original_relations)
                        runs = [params['run'] for _, params in captured if 'run' in params]
                        self.assertTrue(runs)
                        self.assertEqual(set(runs), {module.RUN})
                        self.assertEqual(sum('coalesce(r._run' in query for query, _ in captured),
                                         len(module.OWNED_EDGES))
                        if successful_rows is None:
                            successful_rows = deepcopy(module.ATTACHMENTS._rows)
                            self.assertGreater(successful_rows['MADE_AT'][0], 0)
                            self.assertGreater(successful_rows['REFERENCES'][0], 0)
                        self.assertEqual(module.ATTACHMENTS._rows, successful_rows)
                        tx.commit.assert_called_once_with()
                        driver.close.assert_called_once_with()
                        previous_run, previous_accounting = module.RUN, module.ATTACHMENTS
                    for error in (RuntimeError, KeyboardInterrupt):
                        failing['error'] = error
                        with self.subTest(error=error.__name__), self.assertRaises(error):
                            module.main()
                        driver, tx, captured = attempts[-1]
                        self.assertNotEqual(module.RUN, previous_run)
                        tx.commit.assert_not_called()
                        self.assertIs(tx.__exit__.call_args.args[0], error)
                        driver.close.assert_called_once_with()
                        failed_run, failed_accounting = module.RUN, module.ATTACHMENTS
                        self.assertGreater(failed_accounting._rows['MADE_AT'][0], 0)
                        module.main()
                        self.assertNotEqual(module.RUN, failed_run)
                        self.assertIsNot(module.ATTACHMENTS, failed_accounting)
                        self.assertEqual(module.ATTACHMENTS._rows, successful_rows)
                        driver, tx, captured = attempts[-1]
                        runs = [params['run'] for _, params in captured if 'run' in params]
                        self.assertEqual(set(runs), {module.RUN})
                        tx.commit.assert_called_once_with()
                        driver.close.assert_called_once_with()
                        previous_run = module.RUN


if __name__ == "__main__":
    unittest.main()
