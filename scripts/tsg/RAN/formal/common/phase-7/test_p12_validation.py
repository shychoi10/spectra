#!/usr/bin/env python3
"""test_p12_validation.py — validation before writing synthetic chunk files.

Spec: docs/tsg/build/standards/extraction_policy.md.
Ontology: unique chunk identities and preserved chunk metadata.
Cycle: split → validate → atomically write inside a TemporaryDirectory.
배경: 크기·신원 검증 실패 시 원본을 보존하는 회귀를 검사한다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-7 -p test_p12_validation.py
LLM 호출: 0건. Execute current production writer/helper AST functions with
synthetic splitting and validation mocks; actual corpus imports stay outside scope.
"""
import ast
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


class WriteValidationTests(unittest.TestCase):
    def setUp(self):
        source = PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in ("_duplicate_chunk_ids", "apply_p12_to_spec", "_write_json_atomic")]
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.src = self.base / "synthetic-spec" / "chunks.json"
        self.src.parent.mkdir()
        self.original_chunks = [{"chunkId": "synthetic-original", "sectionId": "synthetic-section"}]
        self.split_chunks = [
            {"chunkId": "synthetic-split-1", "sectionId": "synthetic-section"},
            {"chunkId": "synthetic-split-2", "sectionId": "synthetic-section"},
        ]
        self.ns = {
            "json": json, "hashlib": hashlib, "os": os, "tempfile": tempfile, "Path": Path,
            "Counter": Counter, "HARD_MAX_DEFAULT": 100,
            "axis": SimpleNamespace(tree_path=mock.Mock(return_value=self.base)),
            "split_existing_chunk": mock.Mock(side_effect=lambda chunk, **kw: copy.deepcopy(self.split_chunks)),
            "renumber_chunk_indices": mock.Mock(),
            "validate_chunk_size": mock.Mock(return_value={"pass": True, "maxToken": 50}),
        }
        self.assertEqual({n.name for n in nodes},
                         {"_duplicate_chunk_ids", "apply_p12_to_spec", "_write_json_atomic"})
        isolated = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
        exec(compile(isolated, str(source), "exec"), self.ns)
        self.apply = self.ns["apply_p12_to_spec"]

    def write_original(self, dictionary=False):
        data = {"chunks": self.original_chunks, "custom": "synthetic-preserved"} if dictionary else self.original_chunks
        self.src.write_text(json.dumps(data), encoding="utf-8")
        self.original_bytes = self.src.read_bytes()

    def assert_original_preserved(self):
        self.assertEqual(self.src.read_bytes(), self.original_bytes)
        self.assertEqual(list(self.src.parent.iterdir()), [self.src])

    def invalid_apply(self, dictionary=False):
        self.write_original(dictionary)
        self.ns["validate_chunk_size"].return_value = {"pass": False, "maxToken": 101}
        with self.assertRaisesRegex(RuntimeError, "청크 크기 검증 실패"):
            self.apply("synthetic-wg", "synthetic-spec", False)
        self.assert_original_preserved()

    def test_invalid_list_refuses_before_backup_or_overwrite(self):
        self.invalid_apply()

    def test_invalid_dictionary_refuses_before_backup_or_overwrite(self):
        self.invalid_apply(dictionary=True)

    def test_valid_list_still_writes_with_original_backup(self):
        self.write_original()
        info = self.apply("synthetic-wg", "synthetic-spec", False)
        self.assertEqual(json.loads(self.src.read_text()), self.split_chunks)
        self.assertEqual(self.src.with_suffix(".json.bak").read_bytes(), self.original_bytes)
        self.assertEqual(info["wrote"], str(self.src))

    def test_valid_dictionary_preserves_custom_fields_and_stats(self):
        self.write_original(dictionary=True)
        self.apply("synthetic-wg", "synthetic-spec", False)
        result = json.loads(self.src.read_text())
        self.assertEqual(result["custom"], "synthetic-preserved")
        self.assertEqual(result["chunks"], self.split_chunks)
        self.assertEqual(result["stats"], {"p12_originalChunks": 1, "p12_resultChunks": 2,
                                         "p12_splitCount": 1})

    def test_invalid_dry_run_reports_failure_without_writes(self):
        self.write_original()
        self.ns["validate_chunk_size"].return_value = {"pass": False, "maxToken": 101}
        info = self.apply("synthetic-wg", "synthetic-spec", True)
        self.assertFalse(info["afterValidation"])
        self.assertNotIn("wrote", info)
        self.assert_original_preserved()

    def test_duplicate_identity_guard_still_refuses(self):
        self.write_original()
        self.split_chunks[1]["chunkId"] = self.split_chunks[0]["chunkId"]
        with self.assertRaisesRegex(RuntimeError, "chunkId 가 겹친다"):
            self.apply("synthetic-wg", "synthetic-spec", False)
        self.assert_original_preserved()
        self.ns["validate_chunk_size"].assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
