#!/usr/bin/env python3
"""test_loader_preflight.py — E-2 입력·임베딩 실패의 쓰기 경계 검사.

Spec: E-2 입력 신원·본문 SHA·청크 수지 계약.
Ontology: EmailMessage.id와 Qdrant 청크 payload.
Cycle: 임시 정규 이메일 → 실제 다섯 WG 실행 함수 → stub 임베딩·DB.
배경: 공백 입력과 뒤쪽 손상, 누락 벡터가 컬렉션 정리나 성공으로 이어지는지 검사한다.
사용: python3 -B scripts/tsg/RAN/email/common/phase-2/test_loader_preflight.py
LLM 호출: 없음. 모델·DB·네트워크·호스트 .env를 사용하지 않는다.
"""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 레거시 신원 이전 도구는 개발 저장소에만 포함될 수 있다. 현재 적재기는 항상 검사한다.
LEGACY_MIGRATIONS_AVAILABLE = all(
    (ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-2/qdrant/03_migrate_identity_vectors.py").is_file()
    for wg in range(1, 6)
)


class LoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaders = []
        with tempfile.TemporaryDirectory() as name:
            registry = Path(name) / "fixture.json"
            registry.write_text(json.dumps({
                "encoders": {"e2-fixture": {"model": "fixture/local-model", "revision": "a" * 40,
                    "dim": 8, "max_tokens": 32}}, "collections": {"e2_fixture_chunks": "e2-fixture"}}))
            with patch.dict(os.environ, {"SPECTRA_EMBEDDING_CONFIG": str(registry)}), patch("dotenv.load_dotenv"):
                for wg in range(1, 6):
                    path = ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-2/qdrant/01_load_email_chunks.py"
                    spec = importlib.util.spec_from_file_location(f"e2_preflight_{wg}", path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    cls.loaders.append(module)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "threads.jsonl"
        self.row = {"wg": "__WG__", "thread_key": "synthetic-thread", "messages": [{"msg_id": "aa11.2601A",
            "sender_raw": "Synthetic Delegate", "body_original": "synthetic content", "body_original_len": 17}]}

    def fixture_text(self, module, text):
        """합성 레코드의 WG 자리만 실제 진입점의 WG로 채운다."""
        return text.replace('"__WG__"', json.dumps(Path(module.__file__).parents[2].name))

    def write_input(self, module, *rows):
        self.path.write_text(self.fixture_text(
            module, "\n".join(json.dumps(row) for row in rows) + "\n"))

    def test_manager_settings_remain_local_to_each_wg_facade(self):
        # 한 WG의 연결 설정을 바꾸어도 다른 WG의 살아 있는 관리자가 바뀌면 안 된다.
        with patch('qdrant_client.QdrantClient', side_effect=lambda **kw: MagicMock()):
            managers = [module.QdrantManager() for module in self.loaders]
        for module, manager in zip(self.loaders, managers):
            self.assertEqual(manager.name, module.COLLECTION)
            self.assertEqual(manager._settings().collection, module.COLLECTION)
            self.assertEqual(manager._settings().dimension, module.EMBED_DIM)
        targets = [manager._settings() for manager in managers]
        with patch.object(self.loaders[0], 'COLLECTION', 'fixture_changed_chunks'), \
                patch.object(self.loaders[0], 'QDRANT_PORT', 16333):
            self.assertEqual(managers[0]._settings().collection, 'fixture_changed_chunks')
            self.assertEqual(managers[0]._settings().port, 16333)
            self.assertEqual([manager._settings() for manager in managers[1:]], targets[1:])
        self.assertEqual([manager._settings() for manager in managers], targets)

    def test_retry_uses_each_facades_current_wait_limit_and_sleep(self):
        from qdrant_client.http.exceptions import ResponseHandlingException
        for module in self.loaders:
            with self.subTest(collection=module.COLLECTION):
                failure = ResponseHandlingException(RuntimeError('synthetic transport failure'))
                operation = MagicMock(side_effect=[failure, 'ok'])
                with patch.object(module, 'QDRANT_TIMEOUT', 0), \
                        patch.object(module.time, 'sleep') as sleep, redirect_stdout(io.StringIO()):
                    with self.assertRaises(ResponseHandlingException):
                        module._with_retry(operation, 'input', token='fixture')
                    sleep.assert_not_called()
                operation = MagicMock(side_effect=[failure, 'ok'])
                with patch.object(module, 'QDRANT_TIMEOUT', 1), \
                        patch.object(module.time, 'sleep') as sleep, redirect_stdout(io.StringIO()):
                    self.assertEqual(module._with_retry(operation, 'input', token='fixture'), 'ok')
                    sleep.assert_called_once_with(1.0)
                    self.assertEqual(operation.call_count, 2)
                    operation.assert_called_with('input', token='fixture')

    def test_blank_invalid_later_record_and_wrong_body_count_do_not_open_collection(self):
        row = json.loads(json.dumps(self.row))
        row["messages"][0]["body_original_len"] = 0
        for text in ("\n  \n", json.dumps(self.row) + '\n{"truncated":', json.dumps(row)):
            for module in self.loaders:
                self.path.write_text(self.fixture_text(module, text))
                with self.subTest(collection=module.COLLECTION), patch.object(module, "JSONL", self.path), \
                     patch.object(module, "EmbeddingClient") as embed, patch.object(module, "QdrantManager") as manager:
                    with self.assertRaises(ValueError), redirect_stdout(io.StringIO()):
                        module.run(estimate=False, recreate=False, prune_absent=True)
                    embed.assert_not_called()
                    manager.assert_not_called()

    def test_all_workgroups_reject_missing_wrong_or_mixed_identity_before_clients(self):
        for module in self.loaders:
            wg = Path(module.__file__).parents[2].name
            valid = json.loads(self.fixture_text(module, json.dumps(self.row)))
            wrong = dict(valid, wg="RAN2" if wg == "RAN1" else "RAN1")
            missing = {key: value for key, value in valid.items() if key != "wg"}
            for case, rows in (("wrong", [wrong]), ("missing", [missing]),
                               ("mixed", [valid, dict(wrong, thread_key="later-thread")]),
                               ("later missing", [valid, dict(missing, thread_key="later-thread")])):
                self.path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
                original = self.path.read_bytes()
                for estimate, recreate, prune in ((False, False, False), (False, True, False),
                                                 (False, False, True), (True, False, False)):
                    with self.subTest(collection=module.COLLECTION, case=case,
                                      estimate=estimate, recreate=recreate, prune=prune), \
                            patch.object(module, "JSONL", self.path), \
                            patch.object(module, "EmbeddingClient") as embed, \
                            patch.object(module, "QdrantManager") as manager, \
                            patch.object(module, "message_chunks") as chunks, redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(ValueError, "스레드 wg"):
                            module.run(estimate=estimate, recreate=recreate, prune_absent=prune)
                        embed.assert_not_called()
                        manager.assert_not_called()
                        chunks.assert_not_called()
                        self.assertEqual(self.path.read_bytes(), original)
            self.write_input(module, self.row)
            original = self.path.read_bytes()
            manager, embed = MagicMock(), MagicMock()
            manager.count.return_value = 1
            manager.prune_parents.return_value = manager.prune_absent.return_value = 0
            embed.embed_texts.return_value = [[0.1] * module.EMBED_DIM]
            payload = {"tokenCount": 2, "textSha256": "a" * 64}
            with patch.object(module, "JSONL", self.path), \
                    patch.object(module, "EmbeddingClient", return_value=embed), \
                    patch.object(module, "QdrantManager", return_value=manager), \
                    patch.object(module, "message_chunks", return_value=[
                        ("synthetic#0", "synthetic content", payload)]), redirect_stdout(io.StringIO()):
                for _ in range(2):
                    module.run(estimate=False, recreate=False, prune_absent=True)
            self.assertEqual(manager.upsert.call_count, 2)
            self.assertEqual(manager.prune_absent.call_count, 2)
            self.assertEqual(manager.client.close.call_count, 2)
            self.assertEqual(self.path.read_bytes(), original)

    def test_missing_vector_fails_before_upsert_or_parent_pruning(self):
        for module in self.loaders:
            self.write_input(module, self.row)
            manager, embed = MagicMock(), MagicMock()
            embed.embed_texts.return_value = [None]
            payload = {"tokenCount": 2, "textSha256": "a" * 64}
            with self.subTest(collection=module.COLLECTION), patch.object(module, "JSONL", self.path), \
                 patch.object(module, "EmbeddingClient", return_value=embed), \
                 patch.object(module, "QdrantManager", return_value=manager), \
                 patch.object(module, "message_chunks", return_value=[("synthetic#0", "synthetic content", payload)]):
                with self.assertRaisesRegex(RuntimeError, "missing vector"), redirect_stdout(io.StringIO()):
                    module.run(estimate=False, recreate=False)
                manager.upsert.assert_not_called()
                manager.prune_parents.assert_not_called()
                manager.prune_absent.assert_not_called()

    def test_zero_output_refuses_before_model_or_collection_for_every_wg_and_mode(self):
        empty = json.loads(json.dumps(self.row))
        empty["messages"][0].update(body_original="", body_original_len=0)
        for row in (empty, self.row):
            for module in self.loaders:
                self.write_input(module, row)
                for recreate, prune in ((False, False), (True, False), (False, True)):
                    with self.subTest(collection=module.COLLECTION, empty_body=row is empty,
                                      recreate=recreate, prune=prune), \
                            patch.object(module, "JSONL", self.path), \
                            patch.object(module, "message_chunks", return_value=[]), \
                            patch.object(module, "EmbeddingClient") as embed, \
                            patch.object(module, "QdrantManager") as manager, \
                            redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(ValueError, "청크가 0개"):
                            module.run(estimate=False, recreate=recreate, prune_absent=prune)
                        embed.assert_not_called()
                        manager.assert_not_called()

    def test_empty_parent_cleanup_remains_when_another_parent_has_valid_chunks(self):
        empty = json.loads(json.dumps(self.row))
        empty["thread_key"] = "empty-thread"
        empty["messages"][0].update(body_original="", body_original_len=0)
        for module in self.loaders:
            self.write_input(module, empty, self.row)
            manager, embed = MagicMock(), MagicMock()
            manager.prune_parents.return_value = 1
            manager.count.return_value = 1
            embedded_batches = []

            def embed_batch(texts):
                embedded_batches.append(list(texts))
                return [[0.1] * module.EMBED_DIM for _ in texts]

            embed.embed_texts.side_effect = embed_batch
            payload = {"tokenCount": 2, "textSha256": "a" * 64}
            with self.subTest(collection=module.COLLECTION), \
                    patch.object(module, "JSONL", self.path), \
                    patch.object(module, "EmbeddingClient", return_value=embed), \
                    patch.object(module, "QdrantManager", return_value=manager), \
                    patch.object(module, "message_chunks", return_value=[
                        ("synthetic#0", "synthetic content", payload)]) as chunks, \
                    redirect_stdout(io.StringIO()):
                module.run(estimate=False, recreate=False)
            chunks.assert_called_once()
            embed.embed_texts.assert_called_once()
            self.assertEqual(embedded_batches, [["synthetic content"]])
            manager.upsert.assert_called_once()
            manager.prune_parents.assert_called_once()
            parents = manager.prune_parents.call_args.args[1]
            self.assertEqual(parents["empty-thread"], set())
            self.assertEqual(parents["synthetic-thread"], {module.generate_point_id("synthetic#0")})
            manager.client.close.assert_called_once()

    def test_preflight_chunking_failure_closes_input_before_opening_clients(self):
        for module in self.loaders:
            self.write_input(module, self.row)
            for error in (OSError, KeyboardInterrupt):
                closed = []

                def stream(path):
                    try:
                        yield json.loads(self.fixture_text(module, json.dumps(self.row)))
                    finally:
                        closed.append(True)

                with self.subTest(collection=module.COLLECTION, error=error.__name__), \
                        patch.object(module, "JSONL", self.path), \
                        patch.object(module, "stream_threads", side_effect=stream), \
                        patch.object(module, "message_chunks", side_effect=error("synthetic chunking failure")), \
                        patch.object(module, "EmbeddingClient") as embed, \
                        patch.object(module, "QdrantManager") as manager, \
                        redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(error, "synthetic chunking failure"):
                        module.run(estimate=False, recreate=True)
                    self.assertEqual(closed, [True])
                    embed.assert_not_called()
                    manager.assert_not_called()

    def test_estimate_reports_zero_output_without_model_or_collection(self):
        empty = json.loads(json.dumps(self.row))
        empty["messages"][0].update(body_original="", body_original_len=0)
        for module in self.loaders:
            self.write_input(module, empty)
            with self.subTest(collection=module.COLLECTION), \
                    patch.object(module, "JSONL", self.path), \
                    patch.object(module, "EmbeddingClient") as embed, \
                    patch.object(module, "QdrantManager") as manager, \
                    redirect_stdout(io.StringIO()) as output:
                module.run(estimate=True, recreate=True)
                self.assertIn('"chunks": 0', output.getvalue())
                embed.assert_not_called()
                manager.assert_not_called()

    def test_estimate_accepts_valid_input_without_model_or_collection(self):
        for module in self.loaders:
            self.write_input(module, self.row)
            with patch.object(module, "JSONL", self.path), patch.object(module, "EmbeddingClient") as embed, \
                 patch.object(module, "QdrantManager") as manager, patch.object(
                     module, "message_chunks", return_value=[("fixture#0", "synthetic content", {"tokenCount": 2})]), \
                 redirect_stdout(io.StringIO()) as output:
                module.run(estimate=True, recreate=False)
                self.assertIn('"chunks": 1', output.getvalue())
                embed.assert_not_called()
                manager.assert_not_called()


    def test_all_wg_close_clients_and_abandon_failed_replacement(self):
        for index in range(5):
            with self.subTest(collection=self.loaders[index].COLLECTION):
                self.check_client_lifecycle(self.loaders[index])

    def test_all_wg_promotion_failure_preserves_complete_staging_and_closes_client(self):
        for module in self.loaders:
            self.write_input(module, self.row)
            for failure in ('validation', 'delete_original', 'create', 'copy', 'final_count', 'delete_staging', 'embedding'):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(collection=module.COLLECTION, failure=failure, error=error.__name__):
                        name = module.COLLECTION
                        stage = module.qdrant_generation.staging_name(name)
                        class Client:
                            def __init__(self):
                                self.data = {name: {7: SimpleNamespace(id=7, vector=[1.], payload={})}, stage: {}}
                                self.closed = False
                            def get_collections(self):
                                return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.data])
                            def get_collection(self, n):
                                return SimpleNamespace(points_count=len(self.data[n]))
                            def count(self, collection_name, exact=True):
                                count = len(self.data[collection_name])
                                if ((failure == 'validation' and collection_name == stage)
                                        or (failure == 'final_count' and collection_name == name)):
                                    count = 0
                                return SimpleNamespace(count=count)
                            def delete_collection(self, n):
                                if ((failure == 'delete_original' and n == name)
                                        or (failure == 'delete_staging' and n == stage)):
                                    raise error('synthetic collection deletion failure')
                                self.data.pop(n)
                            def create_collection(self, collection_name, **kwargs):
                                if failure == 'create' and collection_name == name:
                                    raise error('synthetic create failure')
                                self.data[collection_name] = {}
                            def create_payload_index(self, **kwargs): pass
                            def upsert(self, collection_name, points):
                                if failure == 'copy' and collection_name == name:
                                    raise error('synthetic copy failure')
                                self.data[collection_name].update((p.id, p) for p in points)
                            def scroll(self, collection_name, **kwargs):
                                return list(self.data[collection_name].values()), None
                            def close(self): self.closed = True
                        client = Client()
                        manager = object.__new__(module.QdrantManager)
                        manager.client, manager.name = client, stage
                        manager.mode, manager._promotion_attempted = module.qdrant_generation.STAGING, False
                        manager._settings = lambda: SimpleNamespace(collection=name, dimension=8)
                        manager._generation = lambda: module.qdrant_generation
                        manager._retry = lambda: lambda fn, *args, **kwargs: fn(*args, **kwargs)
                        manager.open_target = lambda **kwargs: None
                        manager.prune_parents = lambda *args: 0
                        embed = MagicMock()
                        embed.embed_texts.return_value = [[.1] * 8]
                        if failure == 'embedding': embed.embed_texts.side_effect = error('synthetic embedding failure')
                        payload = dict(tokenCount=2, textSha256='a' * 64, threadKey=self.row['thread_key'])
                        expected_error = RuntimeError if failure in ('validation', 'final_count') else error
                        with patch.object(module, 'JSONL', self.path), \
                                patch.object(module, 'EmbeddingClient', return_value=embed), \
                                patch.object(module, 'QdrantManager', return_value=manager), \
                                patch.object(module, 'message_chunks', return_value=[('synthetic#0', 'synthetic content', payload)]), \
                                redirect_stdout(io.StringIO()):
                            with self.assertRaises(expected_error): module.run(estimate=False, recreate=True)
                        self.assertTrue(client.closed)
                        if failure == 'embedding':
                            self.assertNotIn(stage, client.data)
                        else:
                            self.assertEqual(len(client.data[stage]), 1)
                            self.assertTrue(manager._promotion_attempted)
                            # Repeated cleanup cannot remove the recovery generation.
                            with redirect_stdout(io.StringIO()): manager.abandon_replace()
                            self.assertEqual(len(client.data[stage]), 1)
                        if failure in ('embedding', 'validation', 'delete_original'):
                            self.assertEqual(set(client.data[name]), {7})

    def test_ran5_close_interruptions_and_retry(self):
        module = self.loaders[4]
        self.check_client_lifecycle(module)
        self.write_input(module, self.row)
        original = self.path.read_bytes()
        for operation in ("open_target", "upsert", "prune_parents", "finish_replace", "count"):
            for error in (OSError, KeyboardInterrupt):
                manager, embed = MagicMock(), MagicMock()
                manager.mode = "staging"
                manager.count.return_value = 1
                manager.prune_parents.return_value = 0
                manager.finish_replace.return_value = 1
                embed.embed_texts.return_value = [[0.0] * module.EMBED_DIM]
                payload = {"tokenCount": 2, "textSha256": "a" * 64}
                with self.subTest(operation=operation, error=error.__name__), \
                     patch.object(module, "JSONL", self.path), \
                     patch.object(module, "EmbeddingClient", return_value=embed), \
                     patch.object(module, "QdrantManager", return_value=manager), \
                     patch.object(module, "message_chunks", return_value=[("synthetic#0", "synthetic content", payload)]), \
                     redirect_stdout(io.StringIO()):
                    getattr(manager, operation).side_effect = error("synthetic transport failure")
                    with self.assertRaises(error):
                        module.run(estimate=False, recreate=True)
                    manager.client.close.assert_called_once()
                    manager.abandon_replace.assert_called_once()
                    self.assertEqual(self.path.read_bytes(), original)
                    getattr(manager, operation).side_effect = None
                    manager.reset_mock()
                    for _ in range(2):
                        module.run(estimate=False, recreate=True)
                    self.assertEqual(manager.client.close.call_count, 2)
                    self.assertEqual(manager.finish_replace.call_count, 2)
                    self.assertEqual(manager.upsert.call_count, 2)
                    manager.abandon_replace.assert_not_called()
                    self.assertEqual(self.path.read_bytes(), original)

    def check_client_lifecycle(self, module):
        self.write_input(module, self.row)
        for failure in (None, "open", "embedding", "cleanup"):
            manager, embed = MagicMock(), MagicMock()
            manager.mode = "staging"
            manager.count.return_value = 1
            manager.prune_parents.return_value = 0
            manager.finish_replace.return_value = 1
            embed.embed_texts.return_value = [[0.0] * module.EMBED_DIM]
            if failure == "open":
                manager.open_target.side_effect = OSError("synthetic open failure")
            elif failure in ("embedding", "cleanup"):
                embed.embed_texts.side_effect = OSError("synthetic embedding failure")
            if failure == "cleanup":
                manager.abandon_replace.side_effect = RuntimeError("synthetic cleanup failure")
            payload = {"tokenCount": 2, "textSha256": "a" * 64}
            with self.subTest(failure=failure), patch.object(module, "JSONL", self.path), \
                 patch.object(module, "EmbeddingClient", return_value=embed), \
                 patch.object(module, "QdrantManager", return_value=manager), \
                 patch.object(module, "message_chunks", return_value=[("synthetic#0", "synthetic content", payload)]), \
                 redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
                if failure:
                    with self.assertRaisesRegex(OSError, "synthetic (open|embedding) failure"):
                        module.run(estimate=False, recreate=True)
                    manager.abandon_replace.assert_called_once()
                    manager.finish_replace.assert_not_called()
                else:
                    module.run(estimate=False, recreate=True)
                    manager.finish_replace.assert_called_once()
                    manager.abandon_replace.assert_not_called()
                manager.client.close.assert_called_once()


    @unittest.skipUnless(LEGACY_MIGRATIONS_AVAILABLE, "선택적 레거시 신원 이전 도구가 포함된 저장소에서 실행")
    def test_all_migrations_check_source_and_close_after_write_failure(self):
        for index in range(5):
            with self.subTest(collection=self.loaders[index].COLLECTION):
                self.check_migration_lifecycle(self.loaders[index], index + 1)

    def migration_module(self, loader, wg):
        path = ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-2/qdrant/03_migrate_identity_vectors.py"
        spec = importlib.util.spec_from_file_location(f"e2_ran{wg}_migration", path)
        migration = importlib.util.module_from_spec(spec)
        with patch("dotenv.load_dotenv"):
            spec.loader.exec_module(migration)
        migration.L = loader
        return migration

    @unittest.skipUnless(LEGACY_MIGRATIONS_AVAILABLE, "선택적 레거시 신원 이전 도구가 포함된 저장소에서 실행")
    def test_migrations_create_fresh_report_parent_and_preserve_receipt_on_failure(self):
        for wg, loader in enumerate(self.loaders, 1):
            migration = self.migration_module(loader, wg)
            report = self.path.parent / f"ran{wg}/nested/receipt.json"
            result = {"collection": loader.COLLECTION, "mode": "apply"}
            with self.subTest(collection=loader.COLLECTION), patch.object(migration, "REPORT", report), \
                 patch.object(migration, "run", return_value=result), redirect_stdout(io.StringIO()):
                with patch("sys.argv", ["migration"]):
                    migration.main()
                self.assertFalse(report.parent.exists())
                with patch("sys.argv", ["migration", "--apply"]):
                    migration.main()
                    self.assertEqual(json.loads(report.read_text()), result)
                    original = report.read_bytes()
                    for operation in ("fsync", "replace"):
                        for error in (OSError, KeyboardInterrupt):
                            with patch(f"common.atomic_io.os.{operation}", side_effect=error("publish")), \
                                 self.assertRaises(error):
                                migration.main()
                            self.assertEqual(report.read_bytes(), original)
                            self.assertFalse(list(report.parent.glob(".*.tmp")))
                            migration.main()
                            self.assertEqual(report.read_bytes(), original)

    def check_migration_lifecycle(self, loader, wg):
        migration = self.migration_module(loader, wg)
        valid = self.fixture_text(loader, json.dumps(self.row) + "\n")
        row = json.loads(valid)
        wrong = dict(row, wg="RAN2" if wg == 1 else "RAN1")
        missing = {key: value for key, value in row.items() if key != "wg"}
        for rows in ([wrong], [missing], [row, dict(wrong, thread_key="later-thread")]):
            self.path.write_text("\n".join(json.dumps(item) for item in rows) + "\n")
            original = self.path.read_bytes()
            for apply in (False, True):
                with patch.object(loader, "QdrantManager") as constructor:
                    with self.assertRaisesRegex(ValueError, "스레드 wg"):
                        migration.run(apply, self.path)
                    constructor.assert_not_called()
                    self.assertEqual(self.path.read_bytes(), original)
        self.path.write_text(valid + '{"broken":\n')
        with patch.object(loader, "QdrantManager") as constructor:
            with self.assertRaises(ValueError):
                migration.run(True, self.path)
            constructor.assert_not_called()
        self.path.write_text(valid)
        payload = {"tokenCount": 2, "textSha256": "a" * 64}
        for failure in (True, False, False):
            manager = MagicMock()
            manager.client.get_collections.return_value.collections = [type("Collection", (), {"name": loader.COLLECTION})()]
            manager.existing_payloads.return_value = {}
            if failure:
                manager.upsert.side_effect = OSError("synthetic migration write")
            with patch.object(loader, "QdrantManager", return_value=manager), \
                 patch.object(loader, "message_chunks", return_value=[("fixture#0", "synthetic content", payload)]), \
                 patch.object(migration, "old_points_by_text", return_value={"a" * 64: [0.0] * loader.EMBED_DIM}), \
                 redirect_stdout(io.StringIO()):
                if failure:
                    with self.assertRaisesRegex(OSError, "migration write"):
                        migration.run(True, self.path)
                else:
                    self.assertEqual(migration.run(True, self.path)["migrated_vector_reused"], 1)
                manager.client.close.assert_called_once()


class PayloadRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaders = []
        for wg in range(1, 6):
            path = ROOT / f"scripts/tsg/RAN/email/RAN{wg}/phase-2/qdrant/02_refresh_spec_anchor_payload.py"
            spec = importlib.util.spec_from_file_location(f"e2_refresh_{wg}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls.loaders.append(module)

    def test_invalid_source_fails_before_client_or_receipt_write(self):
        with tempfile.TemporaryDirectory() as name:
            source, report = Path(name) / "threads.jsonl", Path(name) / "receipt.json"
            report.write_text("previous receipt")
            for module in self.loaders:
                row = {"wg": Path(module.__file__).parents[2].name,
                       "thread_key": "fixture", "spec_anchors": ["38.331"]}
                for contents in ("\n", json.dumps(row) + "\n" + json.dumps(row),
                                 json.dumps({**row, "spec_anchors": "38.331"})):
                    source.write_text(contents)
                    with self.subTest(wg=module.COLLECTION, contents=contents), \
                         patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                         patch("sys.argv", ["refresh"]), patch("qdrant_client.QdrantClient") as client:
                        with self.assertRaises(ValueError):
                            module.main()
                        client.assert_not_called()
                        self.assertEqual(report.read_text(), "previous receipt")

    def test_empty_or_changed_population_does_not_pass_or_replace_receipt(self):
        before = {"fixture": {"points": 1, "variants": {("old",)}, "point_ids": {0}}}
        changed = {"unknown": {"points": 1, "variants": {()}, "point_ids": {1}}}
        with tempfile.TemporaryDirectory() as name:
            report = Path(name) / "receipt.json"
            for scans in ((({}, 0),), ((before, 1), (changed, 1))):
                for module in self.loaders:
                    report.write_text("previous receipt")
                    with self.subTest(wg=module.COLLECTION, scans=scans), \
                         patch.object(module, "REPORT", report), patch.object(module, "target_anchors", return_value={"fixture": []}), \
                         patch.object(module, "scan_collection", side_effect=scans), \
                         patch("sys.argv", ["refresh"]), patch("qdrant_client.QdrantClient"), redirect_stdout(io.StringIO()):
                        self.assertEqual(module.main(), 1)
                        self.assertEqual(report.read_text(), "previous receipt")

    def test_normal_refresh_updates_only_payload_and_writes_receipt(self):
        before = {"fixture": {"points": 2, "variants": {("old",)}, "point_ids": {0, 1}}}
        after = {"fixture": {"points": 2, "variants": {("38.331",)}, "point_ids": {0, 1}}}
        with tempfile.TemporaryDirectory() as name:
            for module in self.loaders:
                root = Path(name)
                report = root / "receipt.json"
                with patch.object(module, "REPORT", report), patch.object(module, "_ROOT", root), \
                     patch.object(module, "target_anchors", return_value={"fixture": ["38.331"]}), \
                     patch.object(module, "scan_collection", side_effect=[(before, 2), (after, 2)]), \
                     patch("sys.argv", ["refresh"]), patch("qdrant_client.QdrantClient") as constructor, \
                     redirect_stdout(io.StringIO()):
                    self.assertEqual(module.main(), 0)
                    constructor.return_value.set_payload.assert_called_once()
                    constructor.return_value.upsert.assert_not_called()
                    self.assertEqual(json.loads(report.read_text())["threads_updated"], 1)

    def test_every_wg_dry_run_publication_preserves_receipt_and_closes_client(self):
        for module in self.loaders:
            with self.subTest(collection=module.COLLECTION):
                self.check_refresh_lifecycle(module)

    def test_ran5_actual_refresh_scroll_update_failure_and_retry(self):
        from types import SimpleNamespace
        module = self.loaders[4]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, report = root / "threads.jsonl", root / "receipt.json"
            source.write_text(json.dumps({"wg": "RAN5", "thread_key": "fixture", "spec_anchors": ["38.331"]}) + "\n")
            report.write_text("previous receipt")

            def invoke(mode="normal", error=None):
                client = MagicMock()
                anchors = ["old"]
                calls = 0

                def scroll(**kwargs):
                    nonlocal calls
                    calls += 1
                    if mode == "scroll":
                        raise error("synthetic scroll")
                    if mode == "empty":
                        return [], None
                    key = "unknown" if mode == "unknown" else "fixture"
                    point = SimpleNamespace(id=0 if kwargs["offset"] is None else 1,
                                            payload={"threadKey": key, "specAnchors": list(anchors)})
                    return [point], "page2" if kwargs["offset"] is None else None

                def update(**kwargs):
                    if mode == "write":
                        raise error("synthetic payload write")
                    anchors[:] = kwargs["payload"]["specAnchors"]

                client.count.return_value = SimpleNamespace(count=0 if mode == "empty" else 2)
                client.scroll.side_effect = scroll
                client.set_payload.side_effect = update
                with patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                     patch.object(module, "_ROOT", root), patch.object(module.time, "time", return_value=0.0), \
                     patch("sys.argv", ["refresh"]), patch("qdrant_client.QdrantClient", return_value=client), \
                     redirect_stdout(io.StringIO()):
                    try:
                        result = module.main()
                    finally:
                        client.close.assert_called_once()
                if mode == "normal":
                    self.assertEqual(calls, 4)
                    client.set_payload.assert_called_once()
                    client.upsert.assert_not_called()
                return result

            self.assertEqual(invoke(), 0)
            normal = report.read_bytes()
            self.assertEqual(json.loads(normal)["points_scanned"], 2)
            for mode in ("empty", "unknown"):
                self.assertEqual(invoke(mode), 1)
                self.assertEqual(report.read_bytes(), normal)
                self.assertEqual(invoke(), 0)
            for mode in ("scroll", "write"):
                for error in (OSError, KeyboardInterrupt):
                    with self.assertRaises(error):
                        invoke(mode, error)
                    self.assertEqual(report.read_bytes(), normal)
                    self.assertEqual(invoke(), 0)
                    self.assertEqual(report.read_bytes(), normal)
            self.assertEqual(source.read_text(), json.dumps({"wg": "RAN5", "thread_key": "fixture", "spec_anchors": ["38.331"]}) + "\n")

    def test_every_wg_anchor_input_is_local_before_client_and_matching_input_retries(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, report = root / "threads.jsonl", root / "receipt.json"
            for module in self.loaders:
                wg = Path(module.__file__).parents[2].name
                other_wg = "RAN2" if wg == "RAN1" else "RAN1"
                row = {"wg": wg, "thread_key": "fixture", "spec_anchors": ["38.331"]}
                missing = {key: value for key, value in row.items() if key != "wg"}
                cases = ([missing], [{**row, "wg": other_wg}],
                         [row, {**row, "thread_key": "later", "wg": other_wg}],
                         [row, {**missing, "thread_key": "later"}])
                for rows in cases:
                    source.write_text("".join(json.dumps(record) + "\n" for record in rows))
                    original = source.read_bytes()
                    for args in ([], ["--dry-run"]):
                        report.write_text("previous receipt")
                        with self.subTest(wg=wg, rows=rows, args=args), \
                             patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                             patch("sys.argv", ["refresh"] + args), \
                             patch("qdrant_client.QdrantClient") as constructor:
                            with self.assertRaisesRegex(ValueError, "선택 WG"):
                                module.main()
                            constructor.assert_not_called()
                            self.assertEqual(report.read_text(), "previous receipt")
                            self.assertEqual(source.read_bytes(), original)
                            self.assertFalse((root / "receipt.dryrun.json").exists())
                # 앵커 전용 입력은 본문·메시지 목록 없이도 해당 WG에서 정상 갱신할 수 있다.
                source.write_text(json.dumps(row) + "\n")
                original = source.read_bytes()
                for attempt in range(2):
                    client = MagicMock()
                    client.count.return_value = SimpleNamespace(count=1)
                    client.scroll.side_effect = [
                        ([SimpleNamespace(id=0, payload={"threadKey": "fixture", "specAnchors": ["old"]})], None),
                        ([SimpleNamespace(id=0, payload={"threadKey": "fixture", "specAnchors": ["38.331"]})], None)]
                    with self.subTest(wg=wg, attempt=attempt), \
                         patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                         patch.object(module, "_ROOT", root), patch("sys.argv", ["refresh"]), \
                         patch("qdrant_client.QdrantClient", return_value=client), redirect_stdout(io.StringIO()):
                        self.assertEqual(module.main(), 0)
                        client.set_payload.assert_called_once()
                        self.assertEqual(client.set_payload.call_args.kwargs["payload"], {"specAnchors": ["38.331"]})
                        client.close.assert_called_once()
                        self.assertEqual(json.loads(report.read_text())["threads_updated"], 1)
                        self.assertEqual(source.read_bytes(), original)
                # 선택 WG를 지정하지 않는 범용 입력 API의 기존 최소 필드 계약도 유지한다.
                source.write_text(json.dumps(missing) + "\n")
                self.assertEqual(module.read_target_anchors(source), {"fixture": ["38.331"]})

    def test_every_wg_complete_scan_handles_empty_middle_and_preserves_filter(self):
        points = [SimpleNamespace(id=i, payload={"threadKey": "fixture", "specAnchors": []}) for i in range(2)]
        for module in self.loaders:
            with self.subTest(wg=module.COLLECTION):
                client = MagicMock()
                client.count.return_value = SimpleNamespace(count=2)
                client.scroll.side_effect = [([points[0]], "empty"), ([], "last"), ([points[1]], None)]
                with patch.object(module, "SCROLL_BATCH", 17):
                    observed, count = module.scan_collection(client)
                self.assertEqual(count, 2)
                self.assertEqual(observed["fixture"], {"points": 2, "variants": {()}, "point_ids": {0, 1}})
                self.assertEqual(client.count.call_count, 2)
                for call in client.count.call_args_list:
                    self.assertEqual(call.kwargs, {"collection_name": module.COLLECTION, "count_filter": None, "exact": True})
                for call in client.scroll.call_args_list:
                    self.assertEqual(call.kwargs["collection_name"], module.COLLECTION)
                    self.assertEqual(call.kwargs["limit"], 17)
                    self.assertIsNone(call.kwargs["scroll_filter"])
                    self.assertFalse(call.kwargs["with_vectors"])
                self.assertEqual([call.kwargs["offset"] for call in client.scroll.call_args_list], [None, "empty", "last"])

                client = MagicMock()
                client.count.return_value = SimpleNamespace(count=0)
                client.scroll.return_value = ([], None)
                self.assertEqual(module.scan_collection(client), ({}, 0))
                self.assertEqual(client.count.call_count, 2)

                selected = object()
                client = MagicMock()
                client.count.return_value = SimpleNamespace(count=1)
                client.scroll.return_value = ([points[0]], None)
                self.assertEqual(module.scan_anchor_population(
                    client, collection=module.COLLECTION, batch=17, payload_filter=selected)[1], 1)
                for call in client.count.call_args_list:
                    self.assertIs(call.kwargs["count_filter"], selected)
                self.assertIs(client.scroll.call_args.kwargs["scroll_filter"], selected)

    def test_every_wg_invalid_first_scan_preserves_reports_and_performs_no_writes(self):
        def point(identity, payload=None):
            return SimpleNamespace(id=identity, payload={"threadKey": "fixture", "specAnchors": ["old"]}
                                   if payload is None else payload)

        first, second = point(0), point(1)
        cases = [
            ("early_end", [3, 3], [([first, second], None)]),
            ("duplicate_id", [2], [([first], "next"), ([first], None)]),
            ("repeated_offset", [2], [([first], "next"), ([], "next")]),
            ("changed_count", [2, 3], [([first, second], None)]),
            ("too_many_points", [1], [([first, second], None)]),
            ("payload_missing", [1], [([SimpleNamespace(id=0, payload=None)], None)]),
        ]
        for invalid in (True, -1, "", []):
            cases.append((f"invalid_offset_{invalid!r}", [2], [([first], invalid)]))
        for invalid in (None, True, -1, "", 0.5):
            cases.append((f"invalid_id_{invalid!r}", [1], [([point(invalid)], None)]))
        for invalid in (None, True, -1, 1.5):
            cases.append((f"invalid_count_{invalid!r}", [invalid], []))
        for payload in ([], {}, {"threadKey": ""},
                        {"threadKey": "fixture", "specAnchors": "38.331"},
                        {"threadKey": "fixture", "specAnchors": [42]}):
            cases.append((f"invalid_payload_{payload!r}", [1], [([point(0, payload)], None)]))

        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, report = root / "threads.jsonl", root / "receipt.json"
            dry_report = root / "receipt.dryrun.json"
            for module in self.loaders:
                source.write_text(json.dumps({"wg": Path(module.__file__).parents[2].name,
                    "thread_key": "fixture", "spec_anchors": ["38.331"]}) + "\n")
                original = source.read_bytes()
                for reason, counts, pages in cases:
                    client = MagicMock()
                    client.count.side_effect = [SimpleNamespace(count=count) for count in counts]
                    client.scroll.side_effect = pages
                    report.write_text("previous receipt")
                    dry_report.write_text("previous dry-run receipt")
                    with self.subTest(wg=module.COLLECTION, reason=reason), \
                         patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                         patch("sys.argv", ["refresh"]), \
                         patch("qdrant_client.QdrantClient", return_value=client), redirect_stdout(io.StringIO()):
                        with self.assertRaises(ValueError):
                            module.main()
                        client.set_payload.assert_not_called()
                        client.upsert.assert_not_called()
                        client.delete.assert_not_called()
                        client.close.assert_called_once()
                        self.assertEqual(report.read_text(), "previous receipt")
                        self.assertEqual(dry_report.read_text(), "previous dry-run receipt")
                        self.assertEqual(source.read_bytes(), original)

    def test_every_wg_post_update_scan_rejects_incomplete_or_replaced_identity(self):
        before = [SimpleNamespace(id=i, payload={"threadKey": "fixture", "specAnchors": ["old"]}) for i in (0, 1)]
        after = [SimpleNamespace(id=i, payload={"threadKey": "fixture", "specAnchors": ["38.331"]}) for i in (0, 1, 2)]
        cases = [("identity_replaced", [2, 2, 2, 2], [after[0], after[2]], False),
                 ("early_end", [2, 2, 2, 2], [after[0]], True),
                 ("changed_count", [2, 2, 2, 3], after[:2], True)]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source, report = root / "threads.jsonl", root / "receipt.json"
            for module in self.loaders:
                source.write_text(json.dumps({"wg": Path(module.__file__).parents[2].name,
                    "thread_key": "fixture", "spec_anchors": ["38.331"]}) + "\n")
                for reason, counts, observed, raises in cases:
                    client = MagicMock()
                    client.count.side_effect = [SimpleNamespace(count=count) for count in counts]
                    client.scroll.side_effect = [(before, None), (observed, None)]
                    report.write_text("previous receipt")
                    with self.subTest(wg=module.COLLECTION, reason=reason), \
                         patch.object(module, "JSONL", source), patch.object(module, "REPORT", report), \
                         patch("sys.argv", ["refresh"]), \
                         patch("qdrant_client.QdrantClient", return_value=client), redirect_stdout(io.StringIO()):
                        if raises:
                            with self.assertRaises(ValueError):
                                module.main()
                        else:
                            self.assertEqual(module.main(), 1)
                        client.set_payload.assert_called_once()
                        client.close.assert_called_once()
                        self.assertEqual(report.read_text(), "previous receipt")
                        self.assertFalse((root / "receipt.dryrun.json").exists())

    def check_refresh_lifecycle(self, module):
        before = {"fixture": {"points": 1, "variants": {("old",)}, "point_ids": {0}}}
        after = {"fixture": {"points": 1, "variants": {("38.331",)}, "point_ids": {0}}}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            report = root / "receipt.json"
            report.write_text("previous receipt")

            def invoke(args, scans):
                with patch.object(module, "REPORT", report), patch.object(module, "_ROOT", root), \
                     patch.object(module, "target_anchors", return_value={"fixture": ["38.331"]}), \
                     patch.object(module, "scan_collection", side_effect=scans), \
                     patch("sys.argv", ["refresh"] + args), patch("qdrant_client.QdrantClient") as constructor, \
                     redirect_stdout(io.StringIO()):
                    try:
                        return module.main(), constructor.return_value
                    finally:
                        constructor.return_value.close.assert_called_once()

            result, client = invoke(["--dry-run"], [(before, 1)])
            self.assertEqual(result, 0)
            client.set_payload.assert_not_called()
            self.assertEqual(report.read_text(), "previous receipt")
            self.assertTrue(json.loads((root / "receipt.dryrun.json").read_text())["dry_run"])
            self.assertEqual(invoke([], [(before, 1), (after, 1)])[0], 0)
            normal = report.read_bytes()
            with self.assertRaisesRegex(OSError, "scroll"):
                invoke([], OSError("synthetic scroll failure"))
            self.assertEqual(report.read_bytes(), normal)
            for operation in ("fsync", "replace"):
                for error in (OSError, KeyboardInterrupt):
                    with patch(f"common.atomic_io.os.{operation}", side_effect=error("publish")), \
                         self.assertRaises(error):
                        invoke([], [(after, 1), (after, 1)])
                    self.assertEqual(report.read_bytes(), normal)
                    self.assertFalse(list(root.glob(".*.tmp")))
                    self.assertEqual(invoke([], [(before, 1), (after, 1)])[0], 0)
                    self.assertEqual(report.read_bytes(), normal)
            result, client = invoke([], [(after, 1), (after, 1)])
            self.assertEqual(result, 0)
            client.set_payload.assert_not_called()


if __name__ == "__main__":
    unittest.main()
