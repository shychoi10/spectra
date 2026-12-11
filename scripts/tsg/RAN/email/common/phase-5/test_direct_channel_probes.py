#!/usr/bin/env python3
"""test_direct_channel_probes.py — E-5 원문·청크·중단재개 계약의 반례 fixture.

Spec: direct_query_channel_spec §7·§9 및 authored E5 질문 계약.
Ontology: 기존 EX1 marginal / EX2 clean 술어와 message identity.
Cycle: 새 PC 원문 준비 → probe 해소 → 기존 CQ.
배경: 과거 위치 ID·첫 청크·변조 입력을 새 정답으로 승격하는 경로를 차단한다.
사용: python3 -m unittest discover -s scripts/tsg/RAN/email/common/phase-5.
LLM 호출: 없음. 임시 파일·stub payload만 사용하며 모델·DB·네트워크 접근 없음.
"""
import copy
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import prepare_direct_channel_probes as p
import run_bootstrap as runner

_spec = importlib.util.spec_from_file_location(
    "e5_fixture_message_identity", p.ROOT / "scripts/tsg/RAN/email/common/phase-0/message_identity.py")
mi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mi)


class StubChunker:
    mode = "normal"

    @staticmethod
    def thread_anchor_fields(thread):
        return ([], [], [])

    @staticmethod
    def generate_point_id(cid):
        return int(hashlib.md5(cid.encode()).hexdigest()[:16], 16)

    def message_chunks(self, tk, message, anchors):
        text = message["body_original"]
        texts = ["unrelated first chunk", text]
        if self.mode == "split":
            texts = text.split("\n", 1)
        if self.mode == "duplicate":
            texts = [text, text]
        mid = mi.message_key(tk, message["msg_id"])
        return [(mi.chunk_key(mid, i), t,
                 {"chunkId": mi.chunk_key(mid, i), "messageId": mid, "threadKey": tk,
                  "archiveCode": message["archive_code"], "chunkIndex": i, "totalChunks": len(texts),
                  "text": t, "textSha256": p.sha(t.encode())}) for i, t in enumerate(texts)]


class ProbeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        # Artificial source identities and prose: deployment tests contain no real mail excerpts.
        self.config = {"schema": 1, "purpose": "synthetic local review fixture", "examples": [
            {"name": name, "question": f"Synthetic question {name}?", "topic": f"fixture-{name}",
             "evidence": {"thread_key": f"synthetic-thread-{name}", "msg_id": f"{mid}.{archive}",
                          "archive_code": archive, "url": f"https://example.invalid/{name}",
                          "required_quotes": [f"Artificial first passage {name}.",
                                              f"Artificial second passage {name}."],
                          "body_sha256": "0" * 64}}
            for name, mid, archive in (("EX1", "aa11", "2601A"), ("EX2", "bb22", "2601B"))],
            "provenance": {"expected_labels": {"EX1": "marginal", "EX2": "clean"}}}
        self.config["provenance"]["questions_sha256"] = p.question_digest(self.config)
        self.scope = self.root / "logs/common/bootstrap/scope.json"
        self.scope.parent.mkdir(parents=True)
        self.scope.write_text('{"wgs":["RAN1"]}')
        self.rows = []
        self.raw_paths = []
        self.chunker = StubChunker()
        for ex in self.config["examples"]:
            ev = ex["evidence"]
            body = "\n".join(ev["required_quotes"])
            ev["body_sha256"] = p.sha(body.encode())
            message = {"msg_id": ev["msg_id"], "archive_code": ev["archive_code"],
                       "index": 89, "body_original": body}
            row = {"thread_key": ev["thread_key"], "messages": [message]}
            self.rows.append(row)
            raw = self.root / p.CORPUS.parent / "source/messages" / ev["archive_code"] / (ev["msg_id"] + ".json")
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_text(json.dumps({"wg": "RAN1", "msg_id": ev["msg_id"],
                "archive_code": ev["archive_code"], "detail_url": ev["url"],
                "body_plain": body, "fetch_status": "ok"}))
            self.raw_paths.append(raw)
        (self.root / p.CONFIG).parent.mkdir(parents=True)
        self.write_config()
        self.write_corpus()
        state = {"schema": 2, "started": "fixture-build", "context": {
            "scope": json.loads(self.scope.read_text()),
            "email_cq_config": {p.CONFIG.as_posix(): p.file_hash(self.root / p.CONFIG)}},
            "steps": {k: {"status": "done", "exit": 0} for k in (
                "email.p2.embed@RAN1", "email.p5.inventory@RAN1",
                "email.p5.injection@RAN1", "email.p5.cq@RAN1")},
            "artifacts": {path.relative_to(self.root).as_posix(): p.file_hash(path)
                          for path in [self.root / p.CORPUS, *self.raw_paths]}}
        (self.root / p.STATE).write_text(json.dumps(state))
        self.points = {}
        for row in self.rows:
            for cid, text, payload in self.chunker.message_chunks(row["thread_key"], row["messages"][0], ([], [], [])):
                self.points[cid] = {"id": self.chunker.generate_point_id(cid), "payload": payload}

    def write_config(self):
        (self.root / p.CONFIG).write_text(json.dumps(self.config))

    def write_corpus(self):
        (self.root / p.CORPUS).write_text("\n".join(json.dumps(row) for row in self.rows) + "\n")

    def prepare(self, **kwargs):
        return p.prepare(self.root, self.scope, chunker=self.chunker,
            fetch=kwargs.pop("fetch", lambda cid: [copy.deepcopy(self.points[cid])] if cid in self.points else []),
            identity=kwargs.pop("identity", lambda: {"collection": p.COLLECTION, "points_count": 4, "config": {"dim": 1024}}),
            normalizer=kwargs.pop("normalizer", lambda root, path: json.loads(path.read_text())["body_plain"]),
            **kwargs)

    def test_authored_questions_and_original_labels_preserved(self):
        value = p.authored(self.root)
        self.assertEqual(value["provenance"]["expected_labels"], {"EX1": "marginal", "EX2": "clean"})
        self.assertEqual(value["examples"][0]["question"], "Synthetic question EX1?")
        self.assertEqual(value["examples"][0]["evidence"]["msg_id"], "aa11.2601A")

    def test_missing_or_empty_review_is_pending_before_corpus_or_database(self):
        (self.root / p.CORPUS).unlink()
        for value in (None, {"schema": 1, "status": "review_required", "examples": []}):
            if value is None:
                (self.root / p.CONFIG).unlink()
            else:
                (self.root / p.CONFIG).write_text(json.dumps(value))
            with self.assertRaisesRegex(p.ReviewPending, "local_review_pending"):
                self.prepare(fetch=lambda _: self.fail("DB must not be queried"))
            with self.assertRaises(p.ReviewPending):
                p.check_review(self.root)
        self.assertFalse((self.root / p.OUTPUT).exists())

    def test_local_source_review_does_not_measure_vectors_or_claim_cq_pass(self):
        with patch.object(p, "collection_identity", side_effect=AssertionError("DB")), \
             patch.object(p, "load_chunker", side_effect=AssertionError("embedding")):
            value = p.check_review(self.root,
                normalizer=lambda root, path: json.loads(path.read_text())["body_plain"])
        self.assertEqual(value["status"], "local_review_source_verified")
        self.assertEqual(value["cq_status"], "not_run")
        self.assertFalse(value["vector_measurement_performed"])
        self.assertEqual(value["config_sha256"], p.file_hash(self.root / p.CONFIG))
        self.assertFalse((self.root / p.OUTPUT).exists())
        self.config["provenance"]["expected_labels"]["EX1"] = "clean"
        self.write_config()
        with self.assertRaisesRegex(p.Refused, "원래 품질 계약"):
            p.check_review(self.root)

    def test_downstream_probes_require_same_review_before_any_measurement(self):
        with self.assertRaisesRegex(p.ReviewPending, "probe 준비"):
            p.read_probes(self.root)
        expected = self.prepare()
        self.assertEqual(p.read_probes(self.root), expected)
        output = self.root / p.OUTPUT
        changed = copy.deepcopy(expected)
        changed["examples"][0]["question"] += " changed"
        output.write_text(json.dumps(changed))
        with self.assertRaisesRegex(p.Refused, "질문·독립 원문"):
            p.read_probes(self.root)
        output.write_text(json.dumps(expected))
        (self.root / p.CONFIG).write_text((self.root / p.CONFIG).read_text() + " ")
        with self.assertRaisesRegex(p.Refused, "SHA·예시"):
            p.read_probes(self.root)

    def test_question_digest_is_explicit_and_quotes_identity_cannot_be_blank_or_shared(self):
        original = copy.deepcopy(self.config)
        digest = p.question_digest(self.config)
        self.config["examples"][0]["evidence"]["required_quotes"] += ["Other synthetic passage"]
        self.assertEqual(p.question_digest(self.config), digest)
        self.config["examples"][0]["question"] += " change"
        self.assertNotEqual(p.question_digest(self.config), digest)
        for quotes in ([], [" "], "string instead of list"):
            self.config = copy.deepcopy(original)
            self.config["examples"][0]["evidence"]["required_quotes"] = quotes
            self.write_config()
            with self.assertRaisesRegex(p.Refused, "축자 근거"):
                p.authored(self.root)
        self.config = copy.deepcopy(original)
        self.config["examples"][1]["evidence"] = copy.deepcopy(self.config["examples"][0]["evidence"])
        self.write_config()
        with self.assertRaisesRegex(p.Refused, "중복"):
            p.authored(self.root)

    def test_local_review_cli_digest_source_check_and_pending_are_distinct(self):
        with patch.object(p, "ROOT", self.root):
            stdout = io.StringIO()
            with patch.object(sys, "argv", ["prepare", "--question-digest", p.CONFIG.as_posix()]), \
                 redirect_stdout(stdout):
                self.assertEqual(p.main(), 0)
            value = json.loads(stdout.getvalue())
            self.assertEqual(value["questions_sha256"], self.config["provenance"]["questions_sha256"])
            self.assertFalse(value["source_review_performed"])
            stdout = io.StringIO()
            with patch.object(sys, "argv", ["prepare", "--check-review"]), \
                 patch.object(p, "normalize_raw", side_effect=lambda root, path:
                              json.loads(path.read_text())["body_plain"]), redirect_stdout(stdout):
                self.assertEqual(p.main(), 0)
            self.assertEqual(json.loads(stdout.getvalue())["cq_status"], "not_run")
            (self.root / p.CONFIG).unlink()
            stderr = io.StringIO()
            with patch.object(sys, "argv", ["prepare", "--check-review"]), redirect_stderr(stderr):
                self.assertEqual(p.main(), 2)
            self.assertEqual(json.loads(stderr.getvalue())["status"], "local_review_pending")

    def test_fresh_unique_evidence_chunk_uses_current_message_key_not_first_or_ordinal(self):
        value = self.prepare()
        for ex, row in zip(value["examples"], self.rows):
            self.assertEqual(ex["answer_chunkId"], mi.chunk_key(mi.message_key(row["thread_key"], row["messages"][0]["msg_id"]), 1))
            self.assertNotIn("#89#", ex["answer_chunkId"])
            self.assertEqual(ex["source_evidence"]["text_sha256"], ex["source_evidence"]["body_sha256"])
        self.assertEqual(self.prepare(), value)

    def test_split_quotes_and_duplicate_candidates_fail_without_probe_write(self):
        for mode in ("split", "duplicate"):
            self.chunker.mode = mode
            with self.assertRaisesRegex(p.Refused, "청크가 유일하지"):
                self.prepare()
            self.assertFalse((self.root / p.OUTPUT).exists())

    def test_missing_source_and_changed_body_are_rejected_before_qdrant(self):
        self.rows.pop(); self.write_corpus()
        with self.assertRaisesRegex(p.Refused, "원문 근거 미발견"):
            self.prepare(fetch=lambda _: self.fail("DB must not be queried"))
        self.rows[0]["messages"][0]["body_original"] += "changed"; self.write_corpus()
        with self.assertRaisesRegex(p.Refused, "본문 SHA"):
            self.prepare(fetch=lambda _: self.fail("DB must not be queried"))

    def test_actual_e0_normalization_must_reproduce_the_pinned_body(self):
        with self.assertRaisesRegex(p.Refused, "실제 E-0"):
            self.prepare(normalizer=lambda *_: "different cleaned body")

    def test_tampered_payload_text_sha_identity_point_and_missing_point_are_rejected(self):
        original = copy.deepcopy(self.points)
        for field in ("text", "textSha256", "messageId", "archiveCode", "threadKey", "id"):
            self.points = copy.deepcopy(original)
            for point in self.points.values():
                if field == "id": point["id"] += 1
                else: point["payload"][field] = "changed"
            with self.assertRaisesRegex(p.Refused, "포인트 신원"):
                self.prepare()
        with self.assertRaisesRegex(p.Refused, "포인트가 유일하지"):
            self.prepare(fetch=lambda _: [])

    def test_scope_config_corpus_raw_drift_during_fetch_is_rejected(self):
        for target in (self.scope, self.root / p.CONFIG, self.root / p.CORPUS, self.raw_paths[0], self.root / p.STATE):
            old = target.read_bytes()
            changed = False
            def fetch(cid):
                nonlocal changed
                if not changed:
                    changed = True; target.write_bytes(old + b" ")
                return [copy.deepcopy(self.points[cid])]
            with self.assertRaisesRegex(p.Refused, "준비 중"):
                self.prepare(fetch=fetch)
            target.write_bytes(old)
            self.assertFalse((self.root / p.OUTPUT).exists())

    def test_target_payload_and_collection_drift_during_preparation_are_rejected(self):
        n = 0
        def fetch(cid):
            nonlocal n
            n += 1
            value = copy.deepcopy(self.points[cid])
            if n > 2: value["payload"]["text"] += "change"
            return [value]
        with self.assertRaises(p.Refused): self.prepare(fetch=fetch)
        n = 0
        def identity():
            nonlocal n
            n += 1
            return {"points_count": n}
        with self.assertRaisesRegex(p.Refused, "준비 중"): self.prepare(identity=identity)

    def test_changed_existing_probe_is_preserved_and_question_change_fails(self):
        self.prepare(); output = self.root / p.OUTPUT
        output.write_text('{"manual":true}')
        with self.assertRaisesRegex(p.Refused, "기존 probe"):
            self.prepare()
        self.assertEqual(output.read_text(), '{"manual":true}')
        self.config["examples"][0]["question"] += " altered"; self.write_config()
        with self.assertRaisesRegex(p.Refused, "질문 SHA"):
            self.prepare()

    def test_unselected_scope_and_source_symlink_are_rejected(self):
        self.scope.write_text('{"wgs":["RAN2"]}')
        with self.assertRaisesRegex(p.Refused, "선택 범위 밖"):
            self.prepare()
        self.scope.write_text('{"wgs":["RAN1"]}')
        raw = self.raw_paths[0]; other = raw.with_suffix('.txt'); raw.rename(other); raw.symlink_to(other)
        with self.assertRaisesRegex(p.Refused, "symlink"):
            self.prepare()

    def test_missing_prior_cq_or_alien_build_and_artifact_receipts_are_rejected(self):
        original = json.loads((self.root / p.STATE).read_text())
        mutations = [lambda s: s["steps"].pop("email.p5.cq@RAN1"),
                     lambda s: s["steps"]["email.p5.cq@RAN1"].update(exit=1),
                     lambda s: s["steps"]["email.p5.cq@RAN1"].pop("exit"),
                     lambda s: s["context"].update(scope={"wgs": ["RAN2"]}),
                     lambda s: s["artifacts"].update({p.CORPUS.as_posix(): "wrong"})]
        for mutation in mutations:
            state = copy.deepcopy(original); mutation(state)
            (self.root / p.STATE).write_text(json.dumps(state))
            with self.assertRaises(p.Refused): self.prepare()
            self.assertFalse((self.root / p.OUTPUT).exists())

    def test_immutable_permission_failure_closes_fd_preserves_existing_and_retries(self):
        target = self.root / "permission-probe.json"
        original = p.tempfile.mkstemp
        for fault in (OSError, KeyboardInterrupt):
            descriptors = []
            def capture(*args, **kwargs):
                fd, name = original(*args, **kwargs)
                descriptors.append(fd)
                return fd, name
            with self.subTest(fault=fault.__name__), \
                 patch.object(p.tempfile, "mkstemp", side_effect=capture), \
                 patch.object(p.os, "fchmod", side_effect=fault("synthetic permission fault")):
                with self.assertRaises(fault):
                    p.immutable(self.root, target, {"fixture": True})
            for fd in descriptors:
                with self.assertRaises(OSError):
                    os.fstat(fd)
            self.assertFalse(target.exists())
            self.assertEqual(list(self.root.glob(".e5-probes-*")), [])
            p.immutable(self.root, target, {"fixture": True})
            prior = target.read_bytes()
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            p.immutable(self.root, target, {"fixture": True})
            with self.assertRaises(p.Refused):
                p.immutable(self.root, target, {"fixture": False})
            self.assertEqual(target.read_bytes(), prior)
            target.unlink()

    def test_actual_prepare_cli_publication_errors_preserve_sources_and_retry(self):
        with patch.object(p, "ROOT", self.root), \
             patch.object(p, "bootstrap_lock", side_effect=lambda _: nullcontext()), \
             patch.object(p, "load_chunker", return_value=self.chunker), \
             patch.object(p, "fetch_payload", side_effect=lambda cid: [copy.deepcopy(self.points[cid])]), \
             patch.object(p, "collection_identity", return_value={"fixture": True}), \
             patch.object(p, "normalize_raw", side_effect=lambda root, path:
                          json.loads(path.read_text())["body_plain"]), \
             patch.object(sys, "argv", ["prepare", "--wg", "RAN1", "--scope-file", str(self.scope)]), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(p.main(), 0)
            target = self.root / p.OUTPUT
            prior = target.read_bytes()
            sources = {path: path.read_bytes() for path in self.root.rglob("*")
                       if path.is_file() and path != target}
            self.assertEqual(p.main(), 0)
            self.assertEqual(target.read_bytes(), prior)
            for operation in ("fsync", "link"):
                for fault in (OSError, KeyboardInterrupt):
                    target.unlink()
                    with self.subTest(operation=operation, fault=fault.__name__), \
                         patch.object(p.os, operation, side_effect=fault("synthetic write fault")):
                        if fault is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                p.main()
                        else:
                            self.assertEqual(p.main(), 1)
                    self.assertFalse(target.exists())
                    self.assertEqual(list(target.parent.glob(".e5-probes-*")), [])
                    self.assertEqual({path: path.read_bytes() for path in sources}, sources)
                    self.assertEqual(p.main(), 0)
                    self.assertEqual(target.read_bytes(), prior)
            target.write_text('{"manual":true}')
            self.assertEqual(p.main(), 1)
            self.assertEqual(target.read_text(), '{"manual":true}')
            target.write_bytes(prior)
            self.assertEqual(p.main(), 0)


class BootstrapReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(patch.stopall)
        patch.object(runner, "PROJECT_ROOT", self.root).start()
        base = self.root / p.CONFIG.parent
        base.mkdir(parents=True)
        for name in ("e1_cq_templates.json", "e2_cq_questions.json", "e4_cq_questions.json"):
            (base / name).write_text('{}')
        (self.root / p.EXAMPLE_CONFIG).write_text(json.dumps(
            {"schema": 1, "status": "review_required", "examples": []}))
        self.direct = SimpleNamespace(stage_id="email.p5.prepare_probes")

    def test_missing_review_preserves_other_cq_hashes_and_allows_formal_selection(self):
        value = runner.email_review_context()
        self.assertEqual(len(value["files"]), 3)
        self.assertEqual(value["e5"]["status"], "local_review_pending")
        self.assertIn(p.EXAMPLE_CONFIG.as_posix(), value["e5"]["example"])
        runner.require_email_direct_review([SimpleNamespace(stage_id="p1.parse")])

    def test_direct_review_waits_before_model_db_or_state_and_empty_is_not_pass(self):
        for value in (None, {"schema": 1, "status": "review_required", "examples": []}):
            if value is not None:
                (self.root / p.CONFIG).write_text(json.dumps(value))
            with patch.object(runner, "execution_context") as context, \
                 patch.object(runner, "resource_checkpoint") as resources, \
                 patch.object(runner, "save_state") as state, \
                 patch.object(runner.stage_graph, "load_scope", return_value={}), \
                 patch.object(runner.cq_scope_preflight, "audit", return_value={}), \
                 patch.object(runner.cq_scope_preflight, "require"):
                with self.assertRaisesRegex(p.Refused, "local_review_pending"):
                    runner.execute([self.direct], {"steps": {}}, False)
            for mocked in (context, resources, state):
                mocked.assert_not_called()

    def test_actual_review_is_sha_bound_and_a_later_adoption_cannot_resume_old_context(self):
        before = runner.email_review_context()
        actual = self.root / p.CONFIG
        actual.write_text('{"schema":1,"examples":[{"name":"EX1"},{"name":"EX2"}]}')
        runner.require_email_direct_review([self.direct])
        after = runner.email_review_context()
        self.assertEqual(after["files"][p.CONFIG.as_posix()], p.file_hash(actual))
        self.assertEqual(after["e5"]["status"], "local_input_present")
        with self.assertRaisesRegex(p.Refused, "재개 신원"):
            runner.validate_resume([], {"schema": 2, "context": before}, after, {}, set(), {})
        actual.write_text(actual.read_text() + " ")
        self.assertNotEqual(runner.email_review_context()["files"], after["files"])


if __name__ == "__main__":
    unittest.main()
