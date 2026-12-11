#!/usr/bin/env python3
"""test_preprocess_contracts.py — P1.2 원본 보존과 메일 재시도 상태를 검사한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3.
Ontology: 기본 TS 청크와 파생 P1.2 컬렉션의 독립성.
Cycle: 신규 설치와 실패 재개.
배경: 전처리 재실행이 기본 청크의 의미나 완료 메시지를 바꾸지 않게 한다.
사용: python3 -B scripts/common/bootstrap/test_preprocess_contracts.py
LLM 호출: 없음.
"""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


p12 = load("_bootstrap_p12", ROOT / "scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py")
from common import chunker


class _FixtureTokenizer:
    """Deterministic byte IDs for file/receipt tests, independent of model assets.

    Production count/split code still runs; this fixture does not measure BGE
    tokenization quality or change its thresholds.
    """

    def __call__(self, text, *, add_special_tokens=False):
        if add_special_tokens:
            raise AssertionError("Chunk counts must exclude special tokens")
        return {"input_ids": list(text.encode("utf-8"))}


class P12Tests(unittest.TestCase):
    def setUp(self):
        tokenizer_patch = patch.object(chunker, "_TOKENIZER", _FixtureTokenizer())
        tokenizer_patch.start()
        self.addCleanup(tokenizer_patch.stop)
        tokenizer_error_patch = patch.object(chunker, "_TOKENIZER_ERR", None)
        tokenizer_error_patch.start()
        self.addCleanup(tokenizer_error_patch.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.source = self.base / "38.413/chunks.json"
        self.source.parent.mkdir()
        self.chunks = [{"chunkId": "38.413-1-1", "sectionId": "38.413-1", "chunkIndex": 1,
                        "text": "A protocol message is sent by the network. " * 800,
                        "specNumber": "38.413", "sectionNumber": "1", "totalChunks": 1}]
        self.source.write_text(json.dumps({"release": "Rel-19", "chunks": self.chunks}), encoding="utf-8")
        self.original = self.source.read_bytes()
        self.axis_patch = patch.object(p12.axis, "tree_path", return_value=self.base)
        self.axis_patch.start()
        self.addCleanup(self.axis_patch.stop)

    def test_derived_split_and_reindex_preserve_base_bytes(self):
        info = p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        self.assertGreater(info["newChunks"], info["originalChunks"])
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(self.source.with_suffix(".json.bak").exists())
        output = self.source.with_name("chunks_p12.json")
        copied = output.read_bytes()
        p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        self.assertEqual(output.read_bytes(), copied)
        result = p12.reindex_main_collection("RAN3", True, preserve_base=True)
        self.assertEqual(result["totalChunks"], info["newChunks"])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_no_split_still_creates_complete_derived_tree(self):
        self.chunks[0]["text"] = "Short clause."
        self.source.write_text(json.dumps({"release": "Rel-19", "chunks": self.chunks}))
        info = p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        self.assertEqual(info["splitCount"], 0)
        self.assertTrue(self.source.with_name("chunks_p12.json").is_file())
        self.assertEqual(p12.reindex_main_collection("RAN3", True, preserve_base=True)["totalChunks"], 1)

    def test_missing_or_changed_derived_input_is_rejected_before_collection_write(self):
        with self.assertRaisesRegex(RuntimeError, "누락"):
            p12.reindex_main_collection("RAN3", True, preserve_base=True)
        p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        output = self.source.with_name("chunks_p12.json")
        output.write_text("[]")
        with self.assertRaisesRegex(RuntimeError, "검증 기록과 다름"):
            p12.reindex_main_collection("RAN3", True, preserve_base=True)

    def test_changed_base_is_rejected_even_when_derived_file_is_unchanged(self):
        p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        self.source.write_bytes(self.original + b"\n")
        with self.assertRaisesRegex(RuntimeError, "검증 기록과 다름"):
            p12.reindex_main_collection("RAN3", True, preserve_base=True)

    def test_duplicate_ids_are_rejected_before_output(self):
        self.source.write_text(json.dumps([self.chunks[0], self.chunks[0]]))
        with self.assertRaisesRegex(RuntimeError, "겹친다"):
            p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        self.assertFalse(self.source.with_name("chunks_p12.json").exists())

    def test_scoped_derivative_refresh_forwards_release_and_preserves_other_specs(self):
        other = self.base / "38.423/chunks.json"
        other.parent.mkdir()
        other.write_bytes(b"unselected source must not be opened")
        info = p12.apply_p12_to_wg("RAN3", False, preserve_base=True, targets=["38.413"])
        client = Mock()
        with patch.dict(os.environ, {"QDRANT_URL": "http://synthetic-qdrant:16333"}), \
             patch.object(p12, "QdrantClient", return_value=client) as factory, \
             patch.object(p12, "local_encoder_for", return_value=object()), \
             patch.object(p12, "sync_collection", return_value={"points": info["specs"][0]["newChunks"]}) as sync:
            result = p12.reindex_main_collection("RAN3", False, preserve_base=True, targets=["38.413"])
        self.assertEqual(result["totalChunks"], info["specs"][0]["newChunks"])
        factory.assert_called_once_with(url="http://synthetic-qdrant:16333", timeout=p12.QDRANT_TIMEOUT)
        self.assertEqual(sync.call_args.kwargs, {"replace_specs": ["38.413"]})
        chunks = sync.call_args.args[3]
        self.assertTrue(chunks)
        self.assertTrue(all(c["specNumber"] == "38.413" and c["specReleases"] == ["Rel-19"]
                            and c["isLatest"] is True for c in chunks))
        client.close.assert_called_once_with()
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(other.with_name("chunks_p12.json").exists())

    def test_missing_release_or_missing_selected_spec_refuses_before_client(self):
        self.source.write_text(json.dumps({"chunks": self.chunks}))
        p12.apply_p12_to_spec("RAN3", "38.413", False, preserve_base=True)
        with patch.object(p12, "QdrantClient") as factory:
            with self.assertRaisesRegex(ValueError, "release"):
                p12.reindex_main_collection("RAN3", False, preserve_base=True, targets=["38.413"])
            with self.assertRaisesRegex(ValueError, "누락"):
                p12.reindex_main_collection("RAN3", False, preserve_base=True, targets=["38.423"])
        factory.assert_not_called()


class EmailRetryTests(unittest.TestCase):
    def test_only_incomplete_messages_are_refetched(self):
        directory = ROOT / "scripts/tsg/RAN/email/common/phase-0"
        common = load("_bootstrap_email_retry_common", directory / "common.py")
        with patch.dict(sys.modules, {"common": common}):
            email = load("_bootstrap_email_retry", directory / "03_crawl_message_detail.py")
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            out = source / "messages/2501A"
            out.mkdir(parents=True)
            statuses = {"ok": "ok", "absent": "no_body_url", "detail": "detail_failed",
                        "body": "body_failed", "unknown": None, "bad": "broken", "new": None}
            index = []
            for key, status in statuses.items():
                index.append({"msg_id": key, "archive_code": "2501A",
                              "detail_url": "https://list.etsi.org/scripts/wa.exe?A2="
                                            + common.WG_LIST_NAMES["RAN1"] + ";" + key})
                if key == "new":
                    continue
                path = out / f"{key}.json"
                path.write_text("{" if key == "bad" else json.dumps({"fetch_status": status,
                                                                             "archive_code": "2501A", "msg_id": key}))
            (source / "message_index.jsonl").write_text("\n".join(json.dumps(row) for row in index) + "\n")
            fetched = []
            def process(row, out_dir):
                fetched.append(row["msg_id"])
                return "ok"
            with patch.object(email, "source_path", return_value=source), \
                    patch.object(email, "process_message", side_effect=process):
                self.assertTrue(email.crawl_details_for_wg("RAN1", workers=1, retry_failed=True))
            self.assertEqual(set(fetched), {"detail", "body", "unknown", "bad", "new"})


class ScopeDependencyTests(unittest.TestCase):
    def test_required_wg_producers_are_selected(self):
        import stage_graph
        self.assertEqual(stage_graph.missing_scope_dependencies(["RAN1"]), {})
        for wg in ("RAN2", "RAN3", "RAN4", "RAN5"):
            self.assertEqual(stage_graph.missing_scope_dependencies([wg]), {})
        self.assertEqual(stage_graph.missing_scope_dependencies(["RAN1", "RAN2"]), {})
        self.assertEqual(stage_graph.missing_scope_dependencies(["TSG_RAN"]), {
            "TSG_RAN": ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]})


if __name__ == "__main__":
    unittest.main()
