"""원본 자료의 선언과 충돌할 때 운영 정합화가 쓰기를 계획하지 않는지 검사한다."""
import unittest

from reconcile_instance_contracts import plan_features, plan_revisions, plan_semantic_repairs
from entity_loader_common import extract_release_from_ie_name


class ASN1ReleaseSemanticsTests(unittest.TestCase):
    def test_normative_release_and_version_suffix_conventions(self):
        examples = {"Foo-r9": "Rel-9", "Foo-r9b": "Rel-9", "LTM-Config-r18": "Rel-18",
                    "UE-NR-Capability-v1530": "Rel-15", "AnElement-v10b0": "Rel-10",
                    "BandCombination-v15a0": "Rel-15", "Extension-v920": "Rel-9"}
        for name, release in examples.items():
            with self.subTest(name=name):
                self.assertEqual(extract_release_from_ie_name(name), release)

    def test_no_suffix_does_not_invent_an_introduction_release(self):
        for name in ("CodebookConfig", "Foo-v15", "Foo-v15a00", "Foo-r18-extra"):
            with self.subTest(name=name):
                self.assertIsNone(extract_release_from_ie_name(name))


class SemanticRolePlanTests(unittest.TestCase):
    def state(self):
        return {"summary_edges": [], "legacy_pack_references": [], "ie_releases": []}

    def test_summary_document_keeps_document_roles_and_edge_provenance(self):
        state = self.state()
        state["summary_edges"] = [{"relation": "MADE_AT", "labels": ["Tdoc", "Summary"],
                                   "targetLabels": ["Meeting"], "properties": {"source": "report"}}]
        change = plan_semantic_repairs(state)["summary_edges"][0]
        self.assertEqual(change["new_relation"], "PRESENTED_AT")
        self.assertEqual(change["properties"], {"source": "report"})
        state["summary_edges"][0]["labels"].append("Resolution")
        with self.assertRaises(ValueError):
            plan_semantic_repairs(state)

    def test_legacy_reference_preserves_value_without_changing_pack_membership(self):
        state = self.state()
        state["legacy_pack_references"] = [{"value": "RP-source", "preserved": None,
                                            "linked": ["RP-current"]}]
        self.assertEqual(plan_semantic_repairs(state)["legacy_pack_references"],
                         state["legacy_pack_references"])
        state["legacy_pack_references"][0]["preserved"] = "different"
        with self.assertRaises(ValueError):
            plan_semantic_repairs(state)

    def test_suffix_release_repairs_reject_conflicting_manual_values(self):
        state = self.state()
        state["ie_releases"] = [{"name": "UE-NR-Capability-v1530", "release": "Rel-v1530"},
                                 {"name": "BandCombination-v15a0", "release": None}]
        self.assertEqual([r["expected"] for r in plan_semantic_repairs(state)["ie_releases"]],
                         ["Rel-15", "Rel-15"])
        state["ie_releases"][0]["release"] = "Rel-19"
        with self.assertRaises(ValueError):
            plan_semantic_repairs(state)


class FeaturePlanTests(unittest.TestCase):
    def test_adds_canonical_name_without_renaming_legacy_identity(self):
        rows = [{"name": "Feature A", "featureName": None, "introducedInRelease": "Rel-16"}]
        self.assertEqual(plan_features(rows, {"Feature A": "Rel-16"}),
                         [{"name": "Feature A", "featureName": "Feature A"}])
        self.assertIsNone(rows[0]["featureName"])

    def test_already_reconciled_is_idempotent(self):
        rows = [{"name": "Feature A", "featureName": "Feature A", "introducedInRelease": "Rel-16"}]
        self.assertEqual(plan_features(rows, {"Feature A": "Rel-16"}), [])

    def test_empty_scope_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, "대상"):
            plan_features([], {})

    def test_catalog_name_release_and_alias_conflicts_are_rejected(self):
        for name, canonical, release in [("Other", None, "Rel-16"),
                                         ("Feature A", "Different", "Rel-16"),
                                         ("Feature A", None, "Rel-17")]:
            with self.subTest(name=name, canonical=canonical, release=release):
                with self.assertRaises(ValueError):
                    plan_features([{"name": name, "featureName": canonical,
                                    "introducedInRelease": release}], {"Feature A": "Rel-16"})


class RevisionPlanTests(unittest.TestCase):
    def row(self, declared="tdoc:correct"):
        return {"id": "tdoc:current", "declared": declared,
                "edges": [{"id": "tdoc:correct", "properties": {}},
                          {"id": "tdoc:stale", "properties": {"provenance": "old-inverse"}}]}

    def source(self, value="tdoc:correct"):
        return {"tdoc:current": {"isRevisionOf": value}}

    def test_deletes_only_source_disallowed_edges_and_keeps_restore_properties(self):
        row = self.row()
        result = plan_revisions([row], self.source())
        self.assertEqual(result, [{"id": "tdoc:current", "keep": "tdoc:correct",
                                  "remove": [{"id": "tdoc:stale", "properties": {"provenance": "old-inverse"}}]}])
        self.assertEqual(len(row["edges"]), 2)

    def test_source_object_reference_is_accepted(self):
        result = plan_revisions([self.row()], self.source({"@id": "tdoc:correct"}))
        self.assertEqual(result[0]["keep"], "tdoc:correct")

    def test_missing_or_conflicting_evidence_stops_reconciliation(self):
        for sources in [{}, self.source("tdoc:other"), self.source(None),
                        self.source(["tdoc:correct", "tdoc:stale"])]:
            with self.subTest(sources=sources):
                with self.assertRaises(ValueError):
                    plan_revisions([self.row()], sources)

    def test_missing_declared_target_cannot_be_repaired_by_arbitrary_selection(self):
        row = self.row("tdoc:absent")
        with self.assertRaisesRegex(ValueError, "타깃"):
            plan_revisions([row], self.source("tdoc:absent"))


if __name__ == "__main__":
    unittest.main()
