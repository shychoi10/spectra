#!/usr/bin/env python3
"""Offline lifecycle regressions for the current retrieval integration tests.

Execute the two actual test_retrieve methods with synthetic declarations, clients,
builders and project files. The surrounding integration module stays unimported.
Each test owns its temporary project and scratch directory, including failure paths.
Run: python3 -B -m unittest scripts.capability.answer.answer_pipeline.test_retrieval_test_lifecycle
"""
import ast
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
SOURCE_PATH = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline/test_retrieve.py"
METHODS = {
    "TestDomainVocabIntegration": "test_v3_log_contains_domain_vocab_field",
    "TestCrossWGRetrieval": "test_asn1_dispatch_targets_a_partition_that_has_asn1",
}


class RetrievalTestLifecycleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.sandbox = Path(temporary.name)
        self.project = self.sandbox / "project"
        self.scratch = self.sandbox / "scratch"
        self.scratch.mkdir()
        log_dir = self.project / "logs/capability/answer/improvements"
        log_dir.mkdir(parents=True)
        self.base_log = log_dir / "q1_retrieval_log.json"
        self.base_log.write_bytes(b"synthetic preexisting base log\n")
        self.old_output = log_dir / "q1_retrieval_log_v3_test.json"
        self.old_output.write_bytes(b"synthetic preexisting output\n")
        self.paths = []
        self.temporary_directories = []
        self.builder_failure = None
        self.asn1_partitions = ["RAN3"]
        self.built_log = {
            "_domain_vocab": {
                "ran_number": 1, "activated_synonym_groups": [],
                "expanded_queries": [], "vocab_gaps": [],
            },
            "metadata": {"augmentations": ["domain_vocab_snapshot"]},
        }
        self.list_collections = mock.Mock(return_value=types.SimpleNamespace(
            collections=[types.SimpleNamespace(name="ran3_ts_asn1_chunks")]))
        self.close = mock.Mock()
        self.client = mock.Mock(return_value=types.SimpleNamespace(
            get_collections=self.list_collections, close=self.close))
        self.dispatch = mock.Mock(return_value="ran3_ts_asn1_chunks")
        self.builder = mock.Mock(side_effect=self.build_log)
        self.modules = {
            "qdrant_client": types.ModuleType("qdrant_client"),
            "retrieve": types.ModuleType("retrieve"),
            "generate_answer": types.ModuleType("generate_answer"),
        }
        self.modules["qdrant_client"].QdrantClient = self.client
        self.modules["retrieve"].get_collection_for_spec = self.dispatch
        self.modules["generate_answer"].build_v3_retrieval_log = self.builder
        fake_tempfile = types.ModuleType("tempfile")
        fake_tempfile.TemporaryDirectory = self.temporary_directory
        tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"), filename=str(SOURCE_PATH))
        selected = [node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name in {"_wg_label_number", "_live_qdrant"}]
        self.assertEqual({node.name for node in selected}, {"_wg_label_number", "_live_qdrant"})
        for name, method in METHODS.items():
            classes = [node for node in tree.body
                       if isinstance(node, ast.ClassDef) and node.name == name]
            self.assertEqual(len(classes), 1)
            cls = classes[0]
            cls.body = [node for node in cls.body
                        if isinstance(node, ast.FunctionDef) and node.name == method]
            self.assertEqual(len(cls.body), 1)
            selected.append(cls)
        namespace = {"unittest": unittest, "Path": Path, "re": re,
                     "tempfile": fake_tempfile, "PROJECT_ROOT": self.project}
        exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])),
                     str(SOURCE_PATH), "exec"), namespace)
        self.classes = {name: namespace[name] for name in METHODS}

    def temporary_directory(self, *args, **kwargs):
        self.assertNotIn("dir", kwargs)
        temporary = tempfile.TemporaryDirectory(*args, dir=self.scratch, **kwargs)
        self.addCleanup(temporary.cleanup)
        self.temporary_directories.append(Path(temporary.name))
        return temporary

    def build_log(self, question, output, **kwargs):
        output = Path(output)
        self.paths.append(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"synthetic builder output\n")
        if self.builder_failure is not None:
            raise self.builder_failure
        return self.built_log

    def run_method(self, class_name, expected, message=None):
        before = {path.relative_to(self.project): path.read_bytes()
                  for path in self.project.rglob("*") if path.is_file()}
        case = self.classes[class_name](METHODS[class_name])
        if class_name == "TestCrossWGRetrieval":
            case.entries = {
                "38.331": {"role": "rrc", "in_corpus": True},
                "38.211": {"role": "phy", "in_corpus": True},
            }
            case.raw = {"asn1_partitions": self.asn1_partitions}
            case.expected_wg = {"38.331": 3, "38.211": 1}
        result = unittest.TestResult()
        with mock.patch.dict(sys.modules, self.modules):
            case.run(result)
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(
            (len(result.failures), len(result.errors), len(result.skipped)),
            {"PASS": (0, 0, 0), "FAIL": (1, 0, 0),
             "ERROR": (0, 1, 0), "SKIP": (0, 0, 1)}[expected],
            result.failures + result.errors + result.skipped,
        )
        if message is not None:
            records = result.failures + result.errors + result.skipped
            self.assertRegex(records[0][1], message)
        after = {path.relative_to(self.project): path.read_bytes()
                 for path in self.project.rglob("*") if path.is_file()}
        self.assertEqual(after, before, "integration test changed preexisting project files")
        self.assertEqual(list(self.scratch.iterdir()), [], "integration test left scratch storage")
        return result

    def assert_client_checked(self):
        self.client.assert_called_once_with(host="localhost", port=6333, timeout=2)
        self.list_collections.assert_called_once_with()
        self.close.assert_called_once_with()

    def run_output(self, expected, message=None):
        self.run_method("TestDomainVocabIntegration", expected, message)
        self.assert_client_checked()
        self.builder.assert_called_once()
        self.assertEqual(self.builder.call_args.args[0], "Q1")
        self.assertEqual(self.builder.call_args.kwargs, {
            "question_text": "Rel-16 Enhanced Type-II codebook eType-II"})
        self.assertEqual(len(self.paths), 1)
        output = self.paths[0]
        self.assertEqual(len(self.temporary_directories), 1)
        self.assertEqual(output.parent, self.temporary_directories[0])
        self.assertIn(self.scratch, output.parents)
        self.assertNotIn(self.project, output.parents)
        self.assertEqual(output.name, "q1_retrieval_log_v3_test.json")
        self.assertFalse(output.exists())
        self.assertFalse(output.parent.exists())

    def run_asn1(self, expected, message=None):
        self.run_method("TestCrossWGRetrieval", expected, message)
        self.assert_client_checked()
        self.builder.assert_not_called()
        self.assertEqual(self.paths, [])
        self.assertEqual(self.temporary_directories, [])

    def test_output_success_preserves_project_and_removes_scratch(self):
        self.run_output("PASS")

    def test_output_assertion_failure_preserves_project_and_removes_scratch(self):
        self.built_log.pop("_domain_vocab")
        self.run_output("FAIL", "_domain_vocab field")

    def test_output_augmentation_failure_preserves_project_and_removes_scratch(self):
        self.built_log["metadata"]["augmentations"] = []
        self.run_output("FAIL", "domain_vocab_snapshot")

    def test_output_builder_error_preserves_project_and_removes_scratch(self):
        self.builder_failure = RuntimeError("synthetic builder failure after write")
        self.run_output("ERROR", "synthetic builder failure after write")

    def test_output_builder_skip_preserves_project_and_removes_scratch(self):
        self.builder_failure = unittest.SkipTest("synthetic builder skip after write")
        self.run_output("SKIP", "synthetic builder skip after write")

    def test_output_unavailable_client_skips_before_building(self):
        self.list_collections.side_effect = RuntimeError("synthetic unavailable client")
        self.run_method("TestDomainVocabIntegration", "SKIP", "synthetic unavailable client")
        self.assert_client_checked()
        self.builder.assert_not_called()
        self.assertEqual(self.temporary_directories, [])

    def test_output_missing_base_log_skips_before_building(self):
        self.base_log.unlink()
        self.run_method("TestDomainVocabIntegration", "SKIP", "v2 base log")
        self.assert_client_checked()
        self.builder.assert_not_called()
        self.assertEqual(self.temporary_directories, [])

    def test_asn1_live_partition_passes_and_checks_all_declared_specs(self):
        self.run_asn1("PASS")
        self.assertEqual(self.dispatch.call_args_list, [
            mock.call("38.211", kind="asn1_chunks"),
            mock.call("38.331", kind="asn1_chunks"),
            mock.call("38.331", kind="asn1_chunks"),
        ])

    def test_asn1_missing_live_partition_is_failure(self):
        self.list_collections.return_value = types.SimpleNamespace(collections=[])
        self.run_asn1("FAIL", "Qdrant 실측과 불일치")
        self.dispatch.assert_not_called()

    def test_asn1_transport_error_uses_declared_partition(self):
        self.list_collections.side_effect = RuntimeError("synthetic transport failure")
        self.run_asn1("PASS")
        self.assertEqual(self.dispatch.call_count, 3)

    def test_asn1_explicit_skip_propagates(self):
        self.list_collections.side_effect = unittest.SkipTest("synthetic explicit skip")
        self.run_asn1("SKIP", "synthetic explicit skip")
        self.dispatch.assert_not_called()

    def test_asn1_dispatch_to_unavailable_partition_is_failure(self):
        self.dispatch.return_value = "ran1_ts_asn1_chunks"
        self.run_asn1("FAIL", "부재 collection")

    def test_asn1_dispatch_error_remains_error(self):
        self.dispatch.side_effect = RuntimeError("synthetic dispatch failure")
        self.run_asn1("ERROR", "synthetic dispatch failure")

    def test_asn1_rrc_stays_in_its_own_allowed_partition(self):
        self.asn1_partitions = ["RAN1", "RAN3"]
        self.list_collections.return_value = types.SimpleNamespace(collections=[
            types.SimpleNamespace(name="ran1_ts_asn1_chunks"),
            types.SimpleNamespace(name="ran3_ts_asn1_chunks"),
        ])
        self.dispatch.return_value = "ran1_ts_asn1_chunks"
        self.run_asn1("FAIL", "role=rrc spec")


if __name__ == "__main__":
    unittest.main(verbosity=2)
