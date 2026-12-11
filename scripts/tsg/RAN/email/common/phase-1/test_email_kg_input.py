#!/usr/bin/env python3
"""test_email_kg_input.py — E-1 입력 오류의 기존 그래프 보존 회귀 검사.

Spec: E-1 입력 검사·앵커 멱등성 계약.
Ontology: EmailThread/EmailMessage/Delegate.
Cycle: 소량 합성 입력 → 다섯 WG 로더의 DB 접근 이전 검사.
배경: 빈 입력과 배치 뒤쪽 손상이 기존 앵커 삭제에 도달하지 않는지 확인한다.
사용: python3 -B scripts/tsg/RAN/email/common/phase-1/test_email_kg_input.py
LLM 호출: 없음. 임시 JSONL만 사용하며 DB·호스트 .env에 접근하지 않는다.
"""
from contextlib import nullcontext, redirect_stdout
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import credentials


class InputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaders = []
        with patch("dotenv.load_dotenv", side_effect=AssertionError("import read .env")), patch.object(
                credentials, "neo4j_auth", side_effect=AssertionError("import read credentials")):
            for wg in range(1, 6):
                path = ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-1/neo4j/01_load_email_kg.py"
                for optimization in (0, 2):
                    spec = importlib.util.spec_from_file_location(
                        f"e1_input_fixture_{wg}_{optimization}", path)
                    module = importlib.util.module_from_spec(spec)
                    exec(compile(path.read_text(), str(path), 'exec',
                                 optimize=optimization), module.__dict__)
                    cls.loaders.append(module)

    def setUp(self):
        # Some loaders resolve credentials at execution rather than import.
        # Keep both lifecycles isolated from the developer's local .env.
        auth = patch.object(credentials, "neo4j_auth", return_value=("fixture", "fixture"))
        auth.start()
        self.addCleanup(auth.stop)
        for module in self.loaders:
            environment = patch.object(module, 'load_dotenv')
            environment.start()
            self.addCleanup(environment.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "threads.jsonl"
        self.row = {"wg": "__WG__", "thread_key": "synthetic-thread", "spec_anchors": ["38.999"],
            "earliest_date": "2026-01-01T00:00:00+00:00",
            "latest_date": "2026-01-01T00:00:00+00:00",
            "messages": [{"msg_id": "aa11.2601A", "sender_raw": "Synthetic Delegate",
                "date_parsed": "2026-01-01T00:00:00+00:00", "index": 0}]}

    def fixture_text(self, module, text):
        """합성 레코드의 WG 자리만 실제 진입점의 WG로 채운다."""
        wg = Path(module.__file__).parents[2].name
        return text.replace('"__WG__"', json.dumps(wg))

    def write_input(self, module, *rows):
        self.path.write_text(self.fixture_text(
            module, "\n".join(json.dumps(row) for row in rows) + "\n"))

    def check_rejected_before_graph(self, text):
        for module in self.loaders:
            scoped_text = self.fixture_text(module, text)
            self.path.write_text(scoped_text)
            with self.subTest(wg=module.URI), patch.object(
                    module.GraphDatabase, "driver") as driver, patch.object(module, "run_write") as write:
                with self.assertRaises((ValueError, OSError)):
                    module.main(["--jsonl", str(self.path), "--prune-absent"])
                driver.assert_not_called()
                write.assert_not_called()
            self.assertEqual(self.path.read_text(), scoped_text)

    def test_empty_and_blank_input_never_reaches_anchor_pruning(self):
        for value in ("", "\n  \n"):
            self.check_rejected_before_graph(value)

    def test_invalid_record_after_first_batch_prevents_every_write(self):
        rows = []
        for n in range(501):
            row = copy.deepcopy(self.row)
            row["thread_key"] += str(n)
            rows.append(json.dumps(row))
        self.check_rejected_before_graph("\n".join(rows) + '\n{"truncated":')

    def test_invalid_shapes_dates_and_duplicate_identity_are_rejected(self):
        original = json.dumps(self.row) + "\n"
        mutations = [lambda r: r.update(thread_key=""),
            lambda r: r.update(messages=[]), lambda r: r.update(messages=[None]),
            lambda r: r.update(spec_anchors="38.999"),
            lambda r: r.update(latest_date="invalid-date"),
            lambda r: r.update(latest_date="9999-12-31T23:59:59-23:00"),
            lambda r: r["messages"][0].update(sender_raw=""),
            lambda r: r["messages"][0].update(msg_id=None),
            lambda r: r["messages"][0].update(date_parsed="invalid-date"),
            lambda r: r["messages"][0].update(date_parsed="0001-01-01T00:00:00+23:00"),
            lambda r: r["messages"].append(copy.deepcopy(r["messages"][0]))]
        for change in mutations:
            row = copy.deepcopy(self.row)
            change(row)
            self.check_rejected_before_graph(json.dumps(row) + "\n")
        self.check_rejected_before_graph("[]\n")
        self.check_rejected_before_graph(original + original)

    def test_valid_input_reaches_driver_after_preflight(self):
        for module in self.loaders:
            self.write_input(module, self.row)
            with patch.object(module.GraphDatabase, "driver", side_effect=RuntimeError("fixture reached driver")) as driver:
                with self.assertRaisesRegex(RuntimeError, "fixture reached driver"), redirect_stdout(io.StringIO()):
                    module.main(["--jsonl", str(self.path)])
                driver.assert_called_once()

    def test_workgroup_mismatch_missing_and_mixed_input_never_open_graph(self):
        for module in self.loaders:
            wg = Path(module.__file__).parents[2].name
            valid = copy.deepcopy(self.row)
            valid["wg"] = wg
            wrong = dict(valid, wg="RAN2" if wg == "RAN1" else "RAN1")
            missing = {key: value for key, value in valid.items() if key != "wg"}
            for case, rows in (("wrong", [wrong]), ("missing", [missing]),
                               ("mixed", [valid, dict(wrong, thread_key="later-thread")]),
                               ("later missing", [valid, dict(missing, thread_key="later-thread")])):
                self.path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
                original = self.path.read_bytes()
                for flags in ([], ["--prune-absent"], ["--dry-run"],
                              ["--prune-absent", "--dry-run"]):
                    with self.subTest(loader=module.__name__, case=case, flags=flags), \
                            patch.object(module.GraphDatabase, "driver") as driver, \
                            patch.object(module, "run_write") as write, redirect_stdout(io.StringIO()):
                        prior = module._READ_ONLY
                        with self.assertRaisesRegex(ValueError, "스레드 wg"):
                            module.main(["--jsonl", str(self.path), *flags])
                        driver.assert_not_called()
                        write.assert_not_called()
                        self.assertEqual(module._READ_ONLY, prior)
                        self.assertEqual(self.path.read_bytes(), original)
            self.write_input(module, self.row)
            with patch.object(module.GraphDatabase, "driver", side_effect=RuntimeError("matched WG")) as driver:
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError, "matched WG"), redirect_stdout(io.StringIO()):
                        module.main(["--jsonl", str(self.path)])
                self.assertEqual(driver.call_count, 2)

    def test_generic_validation_keeps_optional_workgroup_contract(self):
        row = {key: value for key, value in self.row.items() if key != "wg"}
        self.path.write_text(json.dumps(row) + "\n")
        module = self.loaders[0]
        summary = module.validate_input(self.path, module.message_identity.message_key, module.participant_key)
        self.assertEqual(summary["senders"], {module.participant_key("Synthetic Delegate")})

    def test_reference_requirements_fail_before_every_graph_write(self):
        cases = [("missing thread date", "latest_date", None, [{"id": "contact", "name": "Synthetic Delegate"}]),
                 ("missing sender date", "date_parsed", None, [{"id": "contact", "name": "Synthetic Delegate"}]),
                 ("missing contact id", None, None, [{"id": None, "name": "Synthetic Delegate"}]),
                 ("unmatched contact", None, None, [{"id": "other", "name": "Other Delegate"}])]
        for label, field, value, contacts in cases:
            row = copy.deepcopy(self.row)
            if field == "date_parsed":
                row["messages"][0][field] = value
            elif field:
                row[field] = value
            for module in self.loaders:
                self.write_input(module, row)
                driver = MagicMock()
                session = driver.session.return_value.__enter__.return_value
                session.run.side_effect = lambda query: ([{"num": "38.999"}]
                    if "sp:Spec" in query else contacts)
                with self.subTest(case=label, wg=module.URI), patch.object(
                        module.GraphDatabase, "driver", return_value=driver), patch.object(
                        module, "scalar", return_value=0), patch.object(module, "run_write") as write:
                    with self.assertRaises(ValueError), redirect_stdout(io.StringIO()):
                        module.main(["--jsonl", str(self.path), "--prune-absent"])
                    write.assert_not_called()
                    driver.close.assert_called_once()


    def test_dry_run_write_guard_precedes_driver_access_with_and_without_optimization(self):
        for module in self.loaders:
            with self.subTest(loader=module.__name__):
                previous = module._READ_ONLY
                driver = MagicMock()
                try:
                    module._READ_ONLY = True
                    with self.assertRaisesRegex(RuntimeError, 'dry-run 중 쓰기 호출'):
                        module.run_write(driver, 'CREATE (:Synthetic)')
                    driver.session.assert_not_called()
                finally:
                    module._READ_ONLY = previous

    def test_nested_wg_failure_preserves_each_read_only_guard_and_settings(self):
        for first, second in ((self.loaders[0], self.loaders[2]),
                              (self.loaders[1], self.loaders[3])):
            self.write_input(first, self.row)
            second_path = self.path.with_name("second.jsonl")
            second_path.write_text(self.fixture_text(second, json.dumps(self.row) + "\n"))
            driver = MagicMock()
            visits = []

            def nested_load(args, summary, settings, services):
                visits.append(settings.wg)
                if settings.wg == "RAN2":
                    self.assertEqual(settings.uri, second.URI)
                    self.assertTrue(second._READ_ONLY)
                    self.assertFalse(first._READ_ONLY)
                    with self.assertRaisesRegex(RuntimeError, "dry-run 중 쓰기 호출"):
                        services.write(driver, 'CREATE (:Synthetic)')
                    raise ValueError('nested WG fixture failure')
                self.assertEqual(settings.uri, first.URI)
                services.write(driver, 'CREATE (:Synthetic)')
                with self.assertRaisesRegex(ValueError, 'nested WG fixture failure'):
                    second.main(['--jsonl', str(second_path), '--dry-run'])
                self.assertFalse(first._READ_ONLY)
                self.assertFalse(second._READ_ONLY)
                services.write(driver, 'CREATE (:Synthetic)')
                return {'writes': driver.session.call_count}

            with patch.object(first, 'load_email_kg', side_effect=nested_load), \
                    patch.object(second, 'load_email_kg', side_effect=nested_load):
                self.assertEqual(first.main(['--jsonl', str(self.path)]), {'writes': 2})
            self.assertEqual(visits, ['RAN1', 'RAN2'])
            self.assertFalse(first._READ_ONLY)
            self.assertFalse(second._READ_ONLY)

    def test_company_surface_is_not_invented_from_sender_display_name(self):
        for module in self.loaders:
            row = module.to_message(self.row['messages'][0], self.row['thread_key'])
            self.assertEqual(row['nameSurface'], 'Synthetic Delegate')
            self.assertNotIn('companySurface', row)

    def test_every_wg_actual_main_normal_dry_run_lifecycle_and_retry(self):
        for module in self.loaders:
            with self.subTest(loader=module.__name__):
                self.exercise_loader(module)

    def exercise_loader(self, module):
        self.write_input(module, self.row)
        source_bytes = self.path.read_bytes()
        graph = dict(threads={}, messages={}, delegates={}, easy=set(), contact=set())
        writes, drivers, sessions = [], [], []
        failure = None
        crossing = ['ANCHORS']
        noncanonical, duplicate_hubs = set(), []
        class Result:
            def __init__(self, rows=(), value=0):
                self.rows, self.value = rows, value
            def __iter__(self): return iter(self.rows)
            def single(self): return [self.value]
            def consume(self):
                return SimpleNamespace(counters=SimpleNamespace(nodes_deleted=0, relationships_deleted=0))
        def query(cypher, **params):
            if failure is not None: raise failure
            if cypher.startswith('CREATE CONSTRAINT') or cypher in (
                    module.NODE_BATCH_CY, module.ANCHOR_BATCH_CY,
                    module.DROP_LEGACY_SAME_AS_CY, module.CONTACT_ANCHOR_CY, module.PRUNE_STALE_EASY_CY):
                writes.append(cypher)
                if cypher == module.NODE_BATCH_CY:
                    for thread in params['threads']:
                        graph['threads'][thread['threadKey']] = thread
                        for message in thread['messages']:
                            graph['messages'][message['id']] = message
                            graph['delegates'][message['delegateId']] = message['nameSurface']
                elif cypher == module.ANCHOR_BATCH_CY:
                    graph['easy'].update((row['threadKey'], spec) for row in params['rows'] for spec in row['targets'])
                elif cypher == module.PRUNE_STALE_EASY_CY:
                    graph['easy'].difference_update((row['tk'], row['sn']) for row in params['stale'])
                elif cypher == module.CONTACT_ANCHOR_CY:
                    graph['contact'].update((row['key'], row['contactId']) for row in params['rows'])
                return Result()
            if 'RETURN sp.specNumber AS num' in cypher: return Result([dict(num='38.999')])
            if 'RETURN c.id AS id' in cypher: return Result([dict(id='contact', name='Synthetic Delegate')])
            if 'RETURN th.threadKey AS tk' in cypher: return Result([dict(tk=tk, sn=sn) for tk, sn in graph['easy']])
            if cypher == module.DUP_HUB_CY: return Result(duplicate_hubs)
            if cypher == module.PRUNE_NONCANON_ANCHOR_CY:
                self.assertIn('$all_threads OR th.threadKey IN $thread_keys', cypher)
                scoped = {tk for tk in noncanonical if params['all_threads'] or tk in params['thread_keys']}
                noncanonical.difference_update(scoped)
                writes.append(cypher)
                return Result(value=len(scoped))
            if 'WHERE elementId(s) = eid' in cypher and 'RETURN count(a)' in cypher:
                self.assertIn('$all_threads OR th.threadKey IN $thread_keys', cypher)
                return Result(value=sum(params['all_threads'] or tk in params['thread_keys'] for tk in noncanonical))
            if cypher == module.GRAPH_THREADS_CY: return Result([dict(k=tk) for tk in graph['threads']])
            if cypher == module.GRAPH_MESSAGES_CY:
                return Result([dict(id=k, mid=row['messageId'], sent=[]) for k, row in graph['messages'].items()])
            if cypher == module.GRAPH_DELEGATES_CY:
                return Result([dict(k=k, anchors=[]) for k in graph['delegates']])
            if cypher == module.LEGACY_SAME_AS_MATCH + 'RETURN count(r)': return Result()
            if 'RETURN DISTINCT type(r) AS t' in cypher:
                return Result([dict(t=value) for value in crossing])
            if cypher == 'MATCH (n) RETURN count(n)':
                return Result(value=sum(len(graph[k]) for k in ('threads', 'messages', 'delegates')))
            for label, key in (('EmailThread', 'threads'), ('EmailMessage', 'messages'), ('Delegate', 'delegates')):
                if cypher == f'MATCH (n:{label}) RETURN count(n)': return Result(value=len(graph[key]))
            for relation, count in (('IN_THREAD', len(graph['messages'])), ('SENT_BY', len(graph['messages'])),
                                     ('SAME_AS_CONTACT', 0), ('ANCHORS', len(graph['easy']) + len(graph['contact']))):
                if cypher == f'MATCH ()-[r:{relation}]->() RETURN count(r)': return Result(value=count)
            raise AssertionError(cypher)
        session_failure = None
        def connect(*args, **kwargs):
            def session(**options):
                sessions.append(options)
                if session_failure is not None: raise session_failure
                return nullcontext(SimpleNamespace(run=query))
            driver = SimpleNamespace(session=session, closed=False)
            driver.close = lambda: setattr(driver, 'closed', True)
            drivers.append(driver)
            return driver
        with patch.object(module.GraphDatabase, 'driver', side_effect=connect), redirect_stdout(io.StringIO()):
            stats = module.main(['--jsonl', str(self.path)])
            self.assertEqual((stats['threads'], stats['messages'], stats['delegates'], stats['anchors']), (1, 1, 1, 2))
            self.assertEqual(stats['contact_relevance_score'], 1.)
            initial = copy.deepcopy(graph)
            before = len(writes)
            first_session = len(sessions)
            dry = module.main(['--jsonl', str(self.path), '--dry-run', '--prune-absent'])
            self.assertIn('dry_run', dry)
            self.assertEqual(len(writes), before)
            self.assertEqual(graph, initial)
            self.assertTrue(all(options == dict(default_access_mode=module.READ_ACCESS) for options in sessions[first_session:]))
            module.main(['--jsonl', str(self.path)])
            self.assertFalse(module._READ_ONLY)
            self.assertEqual(graph, initial)
            crossing[:] = ['ANCHORS', 'SAME_AS_CONTACT']
            with self.assertRaisesRegex(ValueError, 'E→D'):
                module.main(['--jsonl', str(self.path)])
            crossing[:] = ['ANCHORS']
            self.assertFalse(module._READ_ONLY)
            with patch.object(module, 'ANCHOR_TIER', 'official'):
                before = len(writes)
                with self.assertRaisesRegex(ValueError, 'source_tier'):
                    module.main(['--jsonl', str(self.path)])
                self.assertNotIn(module.ANCHOR_BATCH_CY, writes[before:])
            self.assertFalse(module._READ_ONLY)
            for location in ('session', 'query', 'write'):
                for error in (OSError, KeyboardInterrupt):
                    if location == 'session': session_failure = error('synthetic session')
                    elif location == 'query': failure = error('synthetic query')
                    try:
                        if location == 'write':
                            with patch.object(module, 'run_write', side_effect=error('synthetic write')):
                                with self.assertRaises(error): module.main(['--jsonl', str(self.path)])
                        else:
                            with self.assertRaises(error): module.main(['--jsonl', str(self.path)])
                    finally: session_failure = failure = None
                    self.assertEqual(self.path.read_bytes(), source_bytes)
                    module.main(['--jsonl', str(self.path)])
                    self.assertEqual(graph, initial)
            for error in (OSError, KeyboardInterrupt):
                failure = error('synthetic dry-run query')
                try:
                    with self.assertRaises(error):
                        module.main(['--jsonl', str(self.path), '--dry-run'])
                    self.assertFalse(module._READ_ONLY)
                finally:
                    failure = None
                module.main(['--jsonl', str(self.path)])
                self.assertEqual(graph, initial)
            module._READ_ONLY = True
            try:
                module.main(['--jsonl', str(self.path), '--dry-run'])
                self.assertTrue(module._READ_ONLY)
                module.main(['--jsonl', str(self.path)])
                self.assertTrue(module._READ_ONLY)
                for error in (OSError, KeyboardInterrupt):
                    failure = error('synthetic query with prior read-only state')
                    try:
                        with self.assertRaises(error):
                            module.main(['--jsonl', str(self.path), '--dry-run'])
                        self.assertTrue(module._READ_ONLY)
                    finally:
                        failure = None
            finally:
                module._READ_ONLY = False
            # A partial JSONL refresh removes stale anchors only for its own threads.
            graph['easy'].update({('unselected-thread', '38.999'),
                                  (self.row['thread_key'], '38.111')})
            module.main(['--jsonl', str(self.path)])
            self.assertIn(('unselected-thread', '38.999'), graph['easy'])
            self.assertNotIn((self.row['thread_key'], '38.111'), graph['easy'])
            self.assertIn((self.row['thread_key'], '38.999'), graph['easy'])
            # Duplicate Spec-hub repair follows the same selected-thread scope.
            noncanonical.update({self.row['thread_key'], 'unselected-thread'})
            duplicate_hubs.append(dict(canon=['canonical-id'], noncanon=['stub-id'], total=2, num='38.999'))
            module.main(['--jsonl', str(self.path), '--dry-run'])
            self.assertEqual(noncanonical, {self.row['thread_key'], 'unselected-thread'})
            module.main(['--jsonl', str(self.path)])
            self.assertEqual(noncanonical, {'unselected-thread'})
            self.assertTrue(all(driver.closed for driver in drivers))


if __name__ == "__main__":
    unittest.main()
