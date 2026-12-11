#!/usr/bin/env python3
"""test_validation_scratch_cleanup.py — cleanup on every validation exit path.

Spec: scripts/capability/answer/answer_pipeline/system_prompt.md.
Ontology: retrieved evidence blocks and validation summaries.
Cycle: merge synthetic retrieval blocks → validate → remove scratch storage.
배경: 직렬화·grounding·glossary 예외에서도 임시 파일을 정리하는지 검사한다.
사용: python3 -B -m unittest scripts.capability.answer.answer_pipeline.test_validation_scratch_cleanup.
LLM 호출: 0건. Execute the current production post_validate AST with synthetic
validators and controlled stdlib temporary storage; retrieval imports stay outside
this boundary. Each test owns and removes its outer TemporaryDirectory.
"""
import ast
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


class ValidationScratchCleanupTests(unittest.TestCase):
    def setUp(self):
        source = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline/generate_answer.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        nodes = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name == "post_validate"]
        self.assertEqual(len(nodes), 1)
        namespace = {"json": json, "Path": Path, "validate_grounding": self.validate_grounding}
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])),
                     str(source), "exec"), namespace)
        self.post_validate = namespace["post_validate"]
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name)
        self.paths = []
        self.calls = []
        self.failure = None
        self.expected_merged = {
            "chunkId": "synthetic-source", "v3_catalog_enum": {"ie_enums": []},
            "_deliberation_context": [{"text": "synthetic context"}],
            "_deliberation_direct": [],
        }
        self.log = {
            "v2_base": {"chunkId": "synthetic-source"},
            "v3_catalog_enum": {"ie_enums": []},
            "_deliberation_context": [{"text": "synthetic context"}],
            "_deliberation_direct": [], "_deliberation_threads": {"status": "unavailable"},
            "_domain_vocab": {"text": "synthetic seed only"},
            "_feature_auto_seeds": {"text": "synthetic seed only"},
        }
        self.grounding = {key: ["synthetic issue"] for key in (
            "hallucinated_tdocs", "hallucinated_meetings", "missing_chunk_ids",
            "missing_ie_names", "missing_deliberation_ids", "ungrounded_sections")}
        self.grounding_error = RuntimeError("synthetic grounding failure")
        self.glossary_error = RuntimeError("synthetic glossary failure")
        self.directory = tempfile.TemporaryDirectory

    def validate_grounding(self, answer, path):
        self.calls.append("grounding")
        self.paths.append(Path(path))
        self.assertEqual(answer, "synthetic answer")
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")), self.expected_merged)
        if self.failure == "grounding":
            raise self.grounding_error
        return self.grounding

    def detect_invented_labels(self, answer, merged):
        self.calls.append("glossary")
        self.assertEqual(answer, "synthetic answer")
        self.assertEqual(merged, self.expected_merged)
        if self.failure == "glossary":
            raise self.glossary_error
        return {"total_issues": 2}

    def directory_under_scratch(self, *args, **kwargs):
        self.assertNotIn("dir", kwargs)
        obj = self.directory(*args, dir=self.scratch, **kwargs)
        self.paths.append(Path(obj.name))
        return obj

    def invoke(self):
        fake_tempfile = types.ModuleType("tempfile")
        fake_tempfile.TemporaryDirectory = self.directory_under_scratch
        fake_glossary = types.ModuleType("glossary_check")
        fake_glossary.detect_invented_labels = self.detect_invented_labels
        with mock.patch.dict(sys.modules, {"tempfile": fake_tempfile, "glossary_check": fake_glossary}):
            return self.post_validate("synthetic answer", self.log)

    def assert_scratch_removed(self, expected_calls):
        self.assertTrue(self.paths)
        self.assertTrue(all(not path.exists() for path in self.paths), self.paths)
        self.assertEqual(list(self.scratch.iterdir()), [])
        self.assertEqual(self.calls, expected_calls)

    def test_success_preserves_merge_summary_and_removes_scratch(self):
        result = self.invoke()
        self.assertEqual(result, {
            "grounding": self.grounding, "glossary": {"total_issues": 2},
            "summary": {"real_hallucinations": 5, "section_ungrounded_v2": 1,
                        "deliberation_ungrounded": 1, "glossary_invented_labels_total": 2},
        })
        self.assert_scratch_removed(["grounding", "glossary"])

    def test_list_base_preserves_original_retrieval_rows_and_removes_scratch(self):
        base = [{"chunkId": "synthetic-source", "text": "original body"}]
        self.log["v2_base"] = base
        self.expected_merged.pop("chunkId")
        self.expected_merged["v2_base"] = base
        result = self.invoke()
        self.assertEqual(result["grounding"], self.grounding)
        self.assertEqual(self.log["v2_base"], base)
        self.assert_scratch_removed(["grounding", "glossary"])

    def test_invalid_base_is_rejected_without_validation_or_scratch_storage(self):
        for base in (None, "metadata", 7, True):
            with self.subTest(base=base):
                self.log["v2_base"] = base
                with self.assertRaisesRegex(ValueError, "v2_base"):
                    self.invoke()
                self.assertEqual(self.paths, [])
                self.assertEqual(self.calls, [])
                self.assertEqual(list(self.scratch.iterdir()), [])

    def test_grounding_failure_propagates_and_removes_scratch(self):
        self.failure = "grounding"
        with self.assertRaisesRegex(RuntimeError, "synthetic grounding failure") as caught:
            self.invoke()
        self.assertIs(caught.exception, self.grounding_error)
        self.assert_scratch_removed(["grounding"])

    def test_serialization_failure_propagates_and_removes_scratch(self):
        self.log["v2_base"]["unsupported"] = object()
        with self.assertRaisesRegex(TypeError, "JSON serializable"):
            self.invoke()
        self.assert_scratch_removed([])

    def test_glossary_failure_propagates_and_removes_scratch(self):
        self.failure = "glossary"
        with self.assertRaisesRegex(RuntimeError, "synthetic glossary failure") as caught:
            self.invoke()
        self.assertIs(caught.exception, self.glossary_error)
        self.assert_scratch_removed(["grounding", "glossary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
