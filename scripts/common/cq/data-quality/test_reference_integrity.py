"""Adversarial source-grounded reference tests, without a database or log output.

Spec: docs/tsg/build/process/orphan_detection_guide.md.
Ontology: existing AgendaItem/Spec identities.
Cycle: authentic projection -> missing/altered/ambiguous observation -> fail closed.
"""
from copy import deepcopy
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import hashlib

import reference_integrity as ri


def agenda(identity="tdoc:agenda/1-7.3"):
    return {"label": "AgendaItem", "properties": {
        "id": identity, "meetingNumber": "1", "agendaNumber": "7.3",
        "agendaDescription": "Other"},
        "owned_properties": ("id", "meetingNumber", "agendaNumber", "agendaDescription")}


def live(node, element="a", orphan=True):
    return {"element_id": element, "labels": [node["label"]],
            "properties": deepcopy(node["properties"]), "orphan": orphan}


def question(observation="all_orphans"):
    identity, category, query = ri.QUESTION_SCOPES[observation]
    return {"id": identity, "category": category, "cypher": query,
            "evaluation": ri.evaluation_spec(observation)}


class ReferenceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.identity = "tdoc:agenda/1-7.3"
        self.node = agenda(self.identity)
        self.contract = ri.ReferenceContract({self.identity: self.node}, {self.identity: []})

    def result(self, nodes, observation="all_orphans"):
        return ri.evaluate_nodes(self.contract, nodes, observation)

    def test_authentic_unconnected_reference_keeps_raw_count_and_marker(self):
        row = live(self.node)
        row["properties"]["_createdBy"] = "phase-2-backfill"
        before = deepcopy(row)
        for observation in ri.OBSERVATIONS:
            result = self.result([row], observation)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["raw_orphan_count"], 1)
            self.assertEqual(result["raw_backfill_orphan_count"], 1)
            self.assertEqual(result["explained_count"], 1)
            self.assertEqual(result["defect_count"], 0)
        self.assertEqual(row, before)

    def test_missing_identity_or_description_cannot_be_explained(self):
        for key in ("id", "meetingNumber", "agendaNumber", "agendaDescription"):
            row = live(self.node)
            del row["properties"][key]
            with self.subTest(key=key):
                result = self.result([row])
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["explained_count"], 0)
                self.assertEqual(result["raw_orphan_count"], 1)

    def test_real_id_with_changed_content_or_types_fails(self):
        for key, value in (("agendaDescription", "Different heading"),
                           ("agendaNumber", "7.4"), ("meetingNumber", "2"),
                           ("meetingNumber", 1), ("agendaDescription", ["Other"])):
            row = live(self.node)
            row["properties"][key] = value
            with self.subTest(key=key, value=value):
                self.assertEqual(self.result([row])["status"], "FAIL")

    def test_unknown_id_label_or_extra_label_fail_closed(self):
        variants = []
        row = live(self.node); row["properties"]["id"] = "tdoc:agenda/999-7.3"; variants.append(row)
        row = live(self.node); row["labels"] = ["UnknownReference"]; variants.append(row)
        row = live(self.node); row["labels"].append("Tdoc"); variants.append(row)
        for row in variants:
            with self.subTest(row=row):
                self.assertEqual(self.result([row])["status"], "FAIL")

    def test_connected_duplicate_id_is_still_detected(self):
        result = self.result([live(self.node), live(self.node, "connected", orphan=False)])
        self.assertEqual(result["raw_orphan_count"], 1)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("missing_or_duplicate_identity", result["defects"][0]["reasons"])

    def test_deleted_required_reference_cannot_improve_raw_orphan_result(self):
        for observation in ri.OBSERVATIONS:
            result = self.result([], observation)
            self.assertEqual(result["raw_orphan_count"], 0)
            self.assertEqual(result["raw_backfill_orphan_count"], 0)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["identity_defects"], [{"kind": "missing_required_reference",
                                                         "id": self.identity}])

    def test_connected_wrong_label_duplicate_is_globally_detected(self):
        other = live(self.node, "connected_wrong_label", orphan=False)
        other["labels"] = ["OtherEntity"]
        for orphan in (True, False):
            result = self.result([live(self.node, orphan=orphan), other])
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["identity_defects"], [{"kind": "duplicate_reference_identity",
                                                         "id": self.identity, "observed_count": 2}])

    def test_required_reference_class_cannot_disappear_on_a_connected_node(self):
        row = live(self.node, orphan=False)
        row["labels"] = ["OtherEntity"]
        result = self.result([row])
        self.assertEqual(result["raw_orphan_count"], 0)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["identity_defects"][0]["kind"], "required_reference_label_mismatch")

    def test_connected_reference_content_from_other_producers_is_not_redefined(self):
        row = live(self.node, orphan=False)
        row["properties"]["agendaDescription"] = "An independently enriched description"
        result = self.result([row])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["raw_orphan_count"], 0)
        self.assertEqual(result["identity_defects"], [])

    def test_connected_duplicate_composite_is_still_detected(self):
        other = live(self.node, "connected", orphan=False)
        other["properties"]["id"] = "tdoc:agenda/wrong"
        result = self.result([live(self.node), other])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("duplicate_agenda_composite", result["defects"][0]["reasons"])

    def test_deleted_last_expected_edge_remains_a_defect(self):
        self.contract.expected_incident_edges[self.identity] = [
            ("tdoc:R1-123", "BELONGS_TO", self.identity)]
        result = self.result([live(self.node)])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("source_declares_missing_incident_edges", result["defects"][0]["reasons"])

    def test_missing_edge_coverage_is_not_an_empty_expected_set(self):
        self.contract.expected_incident_edges.clear()
        result = self.result([live(self.node)])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("incident_edge_coverage_missing", result["defects"][0]["reasons"])

    def test_canonical_named_file_is_not_source_generation_proof(self):
        self.contract.source_generation_errors = [{
            "kind": "canonical_producer_generation_mismatch", "id": "tdoc:spec/25_708"}]
        result = self.result([live(self.node)])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["defect_count"], 1)
        self.assertEqual(len(result["source_generation_errors"]), 1)

    def test_optional_spec_title_absence_must_match_current_producer(self):
        identity = "tdoc:spec/36_276"
        node = {"label": "Spec", "properties": {"id": identity, "specNumber": "36.276"},
                "owned_properties": ("id", "specNumber", "specVersion", "specTitle")}
        contract = ri.ReferenceContract({identity: node}, {identity: []})
        row = live(node)
        self.assertEqual(ri.evaluate_nodes(contract, [row])["status"], "PASS")
        row["properties"]["specTitle"] = "An ungrounded old title"
        self.assertEqual(ri.evaluate_nodes(contract, [row])["status"], "FAIL")

    def test_backfill_scope_keeps_unselected_raw_orphan_visible(self):
        row = live(self.node)
        result = self.result([row], "backfill_orphans")
        self.assertEqual(result["raw_orphan_count"], 1)
        self.assertEqual(result["raw_backfill_orphan_count"], 0)
        self.assertEqual(result["status"], "PASS")

    def test_malformed_observations_and_duplicate_element_rejected(self):
        for rows in ([{**live(self.node), "orphan": 0}],
                     [live(self.node), live(self.node)],
                     [{**live(self.node), "properties": []}],
                     [{**live(self.node), "element_id": None}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.result(rows)

    def test_typed_contract_version_scope_and_threshold_cannot_be_changed(self):
        specs = [None, {}, {**ri.evaluation_spec(), "max_defects": 1},
                 {**ri.evaluation_spec(), "max_defects": False},
                 {**ri.evaluation_spec(), "version": True},
                 {**ri.evaluation_spec(), "version": 1.0},
                 {**ri.evaluation_spec(), "version": 2},
                 {**ri.evaluation_spec(), "kind": "unknown"},
                 {**ri.evaluation_spec(), "observation": "unknown"},
                 {**ri.evaluation_spec(), "skip": True}]
        with patch.object(ri, "_inventory") as inventory:
            for spec in specs:
                result = ri.evaluate(Path.cwd(), "RAN1", {"evaluation": spec}, lambda *a: None)
                self.assertEqual(result["status"], "FAIL")
            result = ri.evaluate(Path.cwd(), "RAN2", {"evaluation": ri.evaluation_spec()}, lambda *a: None)
            self.assertEqual(result["status"], "FAIL")
            inventory.assert_not_called()

    def test_duplicate_json_members_and_reference_identity_are_rejected(self):
        with self.assertRaises(ValueError):
            ri._unique_object([("@id", "a"), ("@id", "b")])
        row = {"@id": self.identity, "@type": "tdoc:AgendaItem",
               "tdoc:meetingNumber": "1", "tdoc:agendaNumber": "7.3",
               "tdoc:agendaDescription": "Other"}
        with self.assertRaises(ValueError):
            ri._index_graph([row, row])
        other = {**row, "@id": "tdoc:agenda/other"}
        with self.assertRaises(ValueError):
            ri._index_graph([row, other])
        with self.assertRaisesRegex(ValueError, "observable source namespace"):
            ri._index_graph([{**row, "@id": "unknown:reference/1-7.3"}])

    def test_changed_source_invalidates_cache_and_keeps_raw_failure_observation(self):
        cached = deepcopy(self.contract)
        cached.input_sha256 = {"source": "old"}
        with patch.dict(ri._CACHE, {str(Path.cwd()): cached}, clear=True), \
                patch.object(ri, "_inventory", return_value={"source": "changed"}), \
                patch.object(ri, "build_contract", side_effect=ValueError("source SHA drift")):
            result = ri.evaluate(Path.cwd(), "RAN1", question(),
                                 lambda *a: ({"nodes": [live(self.node)]}, None))
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["raw_orphan_count"], 1)
        self.assertEqual(result["raw_backfill_orphan_count"], 0)
        self.assertIn("source SHA drift", result["reason"])

    def test_network_failure_is_distinct_from_source_failure(self):
        with patch.object(ri, "_inventory") as inventory:
            result = ri.evaluate(Path.cwd(), "RAN1", question(),
                                 lambda *a: (None, "network unavailable"))
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["raw_orphan_count"])
        self.assertIn("network unavailable", result["reason"])
        inventory.assert_not_called()

    def test_source_mutation_during_query_cannot_pass(self):
        cached = deepcopy(self.contract); cached.input_sha256 = {"source": "old"}
        with patch.dict(ri._CACHE, {str(Path.cwd()): cached}, clear=True), \
                patch.object(ri, "_inventory", side_effect=[{"source": "old"}, {"source": "changed"}]):
            result = ri.evaluate(Path.cwd(), "RAN1", question(),
                                 lambda *a: ({"nodes": [live(self.node)]}, None))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("changed", result["reason"])

    def test_question_scope_tamper_is_rejected_before_source_or_query(self):
        with patch.object(ri, "_inventory") as inventory:
            for key, value in (("id", "CQ-RAN2-P1-DQ-01"), ("category", "unknown"),
                               ("cypher", "RETURN 0 AS raw_orphan_count")):
                altered = {**question(), key: value}
                self.assertEqual(ri.evaluate(Path.cwd(), "RAN1", altered, lambda *a: None)["status"], "FAIL")
            inventory.assert_not_called()

    def test_other_producer_backfill_is_checked_and_recovery_remains_outside_scope(self):
        row = live(self.node)
        row["properties"]["_createdBy"] = "phase-5-backfill"
        self.assertEqual(self.result([row], "backfill_orphans")["raw_backfill_orphan_count"], 1)
        row["properties"]["_createdBy"] = "phase-5-backfill-recovery"
        result = self.result([row], "backfill_orphans")
        self.assertEqual(result["raw_backfill_orphan_count"], 0)
        self.assertEqual(result["raw_orphan_count"], 1)

    def test_word_line_break_is_extracted_and_changed_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            inner = io.BytesIO()
            xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                   '<w:p><w:r><w:t>3GPP TR 38.760-1 V0.1.0</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>Technical Specification Group Radio Access Network;</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>Study on 6G Radio;</w:t><w:br/><w:t>RAN1 Aspects</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>(Release 20)</w:t></w:r></w:p></w:body></w:document>')
            with zipfile.ZipFile(inner, "w") as archive:
                archive.writestr("word/document.xml", xml)
            path = root / "draft.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("38760-1-010.docx", inner.getvalue())
            entry = {"file": "draft.zip", "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                     "member": "38760-1-010.docx", "method": "docx-cover",
                     "header": "3GPP TR 38.760-1 V0.1.0", "release": "Rel-20",
                     "title_raw": "Study on 6G Radio; RAN1 Aspects"}
            self.assertEqual(ri._cover_title(entry, root)[0], entry["title_raw"])
            wrong = {**entry, "title_raw": "A fabricated title"}
            with self.assertRaises(ValueError): ri._cover_title(wrong, root)
            path.write_bytes(path.read_bytes() + b"changed")
            with self.assertRaises(ValueError): ri._cover_title(entry, root)

    def test_actual_draft_release_and_archive_code_are_bound_without_id_exceptions(self):
        entry = {"header": "3GPP TR 38.760-1 V0.1.0 (2026-02)", "doc_type": "TR",
                 "version": "0.1.0", "release": "Rel-20", "member": "38760-1-010_cl.docx"}
        ri._verify_title_identity(entry, "38.760-1")
        ri._verify_title_identity({**entry, "member": "38760-1.010.docx"}, "38.760-1")
        for altered in ({**entry, "member": "38760-1-100.docx"},
                        {**entry, "version": "0.2.0"}, {**entry, "doc_type": "TS"},
                        {**entry, "header": "3GPP TR 38.760-1 V19.1.0", "version": "19.1.0"}):
            with self.subTest(entry=altered), self.assertRaises(ValueError):
                ri._verify_title_identity(altered, "38.760-1")

    def test_dependency_scope_follows_transitive_imports_and_ignores_neighbor_tests(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry, helper, leaf = (root / value for value in
                                   ("producer.py", "ri_fixture_helper.py", "ri_fixture_leaf.py"))
            entry.write_text("import ri_fixture_helper\n")
            helper.write_text("import ri_fixture_leaf\n")
            leaf.write_text("VALUE = 'original'\n")
            neighbor = root / "test_unrelated.py"
            neighbor.write_text("A = 1\n")
            def inputs():
                return {p.name: ri._sha(p) for p in ri._dependency_sources(root, {entry}, (root,))}
            before = inputs()
            self.assertEqual(set(before), {entry.name, helper.name, leaf.name})
            neighbor.write_text("A = 2\n")
            self.assertEqual(inputs(), before)
            leaf.write_text("VALUE = 'altered'\n")
            self.assertNotEqual(inputs()[leaf.name], before[leaf.name])
            leaf.unlink()
            with self.assertRaisesRegex(ValueError, "unresolved source import"):
                inputs()

    def test_new_imports_are_discovered_and_dynamic_targets_cannot_disappear(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry, helper = root / "producer.py", root / "ri_fixture_dynamic.py"
            entry.write_text("VALUE = 1\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry})
            helper.write_text("VALUE = 2\n")
            entry.write_text("import importlib\nimportlib.import_module('ri_fixture_dynamic')\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, helper})
            helper.unlink()
            with self.assertRaisesRegex(ValueError, "unresolved source import"):
                ri._dependency_sources(root, {entry}, (root,))

    def test_local_package_initializers_and_missing_children_are_checked(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            package = root / "ri_fixture_package"
            package.mkdir()
            init, helper, entry = package / "__init__.py", package / "helper.py", root / "producer.py"
            init.write_text("VALUE = 1\n")
            helper.write_text("VALUE = 2\n")
            entry.write_text("from ri_fixture_package import helper\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, init, helper})
            helper.unlink()
            with self.assertRaisesRegex(ValueError, "unresolved local package import"):
                ri._dependency_sources(root, {entry}, (root,))

    def test_cover_separator_normalization_preserves_meaningful_punctuation(self):
        self.assertEqual(ri._mapped_title("Title;\n subtitle; "), "Title; subtitle")
        self.assertNotEqual(ri._mapped_title("Title; subtitle;"), "Title subtitle")

    def test_historical_path_mapping_and_lookup_are_not_source_readers(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry = root / 'producer.py'
            entry.write_text("from types import MappingProxyType\n"
                             "ALIASES = MappingProxyType({'retired.py': 'retained.py'})\n"
                             "LOOKUP = ALIASES['retired.py']\n"
                             "def locate(key):\n    return ALIASES[key]\n"
                             "NOTE = 'another_missing.py'\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry})

    def test_mapping_value_used_by_a_loader_is_a_required_source(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry, target = root / 'producer.py', root / 'chosen.py'
            target.write_text('VALUE = 1\n')
            entry.write_text("from types import MappingProxyType\n"
                "from importlib.util import spec_from_file_location as load_spec\n"
                "paths = MappingProxyType({'chosen': 'chosen.py', 'unused': 'not_executed.py'})\n"
                "load_spec('producer', paths['chosen'])\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target})
            target.unlink()
            with self.assertRaisesRegex(ValueError, 'unresolved source file'):
                ri._dependency_sources(root, {entry}, (root,))

    def test_dynamic_path_wrapper_keeps_transitive_added_and_removed_sources(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry, target, leaf = (root / p for p in ('producer.py', 'chosen.py', 'new_leaf.py'))
            target.write_text('VALUE = 1\n')
            entry.write_text("from pathlib import Path\nimport importlib.util as loading\n"
                "def load(path):\n    return loading.spec_from_file_location('producer', path)\n"
                "target = Path(__file__).parent / 'chosen.py'\nload(target)\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target})
            leaf.write_text('VALUE = 2\n')
            target.write_text('import new_leaf\n')
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target, leaf})
            leaf.unlink()
            with self.assertRaisesRegex(ValueError, 'unresolved source import'):
                ri._dependency_sources(root, {entry}, (root,))

    def test_explicit_code_fingerprint_collection_keeps_each_source_required(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry, first, second = (root / p for p in ('producer.py', 'first.py', 'second.py'))
            first.write_text('VALUE = 1\n'); second.write_text('VALUE = 2\n')
            entry.write_text("from pathlib import Path\nimport hashlib\n"
                "def rule_paths():\n    return {Path(__file__).with_name(p) for p in ('first.py', 'second.py')}\n"
                "fences = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in rule_paths()}\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, first, second})
            second.unlink()
            with self.assertRaisesRegex(ValueError, 'unresolved source file'):
                ri._dependency_sources(root, {entry}, (root,))

    def test_source_ast_reader_and_run_path_require_the_actual_file(self):
        for operation in ("ast.parse(path.read_text())", "runpy.run_path(path)",
                          "exec(compile(path.read_text(), str(path), 'exec'))"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as name:
                root = Path(name); entry = root / 'producer.py'; target = root / 'chosen.py'
                target.write_text('VALUE = 1\n')
                entry.write_text("from pathlib import Path\nimport ast, runpy\n"
                                 "path = Path(__file__).parent / 'chosen.py'\n" + operation + '\n')
                self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target})
                target.unlink()
                with self.assertRaisesRegex(ValueError, 'unresolved source file'):
                    ri._dependency_sources(root, {entry}, (root,))

    def test_callable_alias_of_source_loader_keeps_missing_target_blocking(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); entry = root / 'producer.py'; target = root / 'chosen.py'
            target.write_text('VALUE = 1\n')
            entry.write_text("import importlib.util\nloader = importlib.util.spec_from_file_location\n"
                             "alias = loader\nalias('producer', 'chosen.py')\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target})
            target.unlink()
            with self.assertRaisesRegex(ValueError, 'unresolved source file'):
                ri._dependency_sources(root, {entry}, (root,))

    def test_bound_reader_method_keeps_code_fingerprint_source_required(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); entry = root / 'producer.py'; target = root / 'chosen.py'
            target.write_text('VALUE = 1\n')
            entry.write_text("from pathlib import Path\n"
                "class Reader:\n    def load(self, path):\n        return path.read_bytes()\n"
                "reader = Reader()\nreader.load(Path(__file__).with_name('chosen.py'))\n")
            self.assertEqual(ri._dependency_sources(root, {entry}, (root,)), {entry, target})
            target.unlink()
            with self.assertRaisesRegex(ValueError, 'unresolved source file'):
                ri._dependency_sources(root, {entry}, (root,))


if __name__ == "__main__":
    unittest.main()
