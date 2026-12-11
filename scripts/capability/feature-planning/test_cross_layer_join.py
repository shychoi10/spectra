#!/usr/bin/env python3
"""회수·조인 입력의 필드별·컬렉션별 본문 보존 회귀 시험. 서비스 조회는 막는다.

실행: python3 -B scripts/capability/feature-planning/test_cross_layer_join.py
현재 케이스·원문 인용의 정확성·연구 결과를 검증하는 시험은 아니다.
"""
from pathlib import Path
import hashlib
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name("cross_layer_join.py")


def blocked(*args, **kwargs):
    raise AssertionError("Unmocked dependency access is forbidden")


def load_join_module(source):
    """실제 조인 모듈 전체를 실행하되 모든 프로젝트 의존성을 합성 모듈로 대체한다."""
    common = ModuleType("planning_common")
    common.ANSWER_PIPELINE = Path("synthetic-answer-pipeline")
    common.AXIS_MAP_PATH = Path("synthetic-axis-map.yaml")
    common.BODIES_NAME = "synthetic-bodies.json"
    common.body_entries = lambda entries: entries if isinstance(entries, list) else []
    common.body_text = lambda entry: entry.get("body", "")
    for name in ("body_of", "load_axis_map", "log_dir", "names", "qscroll", "write_json"):
        setattr(common, name, blocked)
    retrieve = ModuleType("retrieve")
    retrieve.extract_multi_hop_refs = blocked
    module = ModuleType("isolated_cross_layer_join")
    module.__file__ = str(source)
    with patch.dict(sys.modules, planning_common=common, retrieve=retrieve), \
            patch.object(sys, "path", list(sys.path)):
        exec(compile(source.read_bytes(), str(source), "exec"), module.__dict__)
    return module


def probe(collection, disposition="used"):
    return {"collection": collection, "collection_kind": "sections",
            "hits": [{"chunkId": "same-id", "disposition": disposition,
                      "spec": "synthetic-spec", "destination": collection}]}


class JoinCollectionTests(unittest.TestCase):
    source = SOURCE

    def setUp(self):
        self.join = load_join_module(self.source)

    def test_distinct_collections_keep_their_bodies_and_same_source_deduplicates(self):
        sweep = {"axes": [
            {"axis_id": "axis-a", "probes": [probe("col-a"), probe("col-b"), probe("col-a")]},
            {"axis_id": "axis-b", "probes": [probe("col-a")]},
        ]}
        bodies = {"same-id": [{"collection": "col-a", "body": "first body"},
                              {"collection": "col-b", "body": "second body"}]}
        rows = self.join.collect_chunks(sweep, bodies)
        self.assertEqual([(r["axis_id"], r["collection"], r["body"]) for r in rows],
                         [("axis-a", "col-a", "first body"),
                          ("axis-a", "col-b", "second body"),
                          ("axis-b", "col-a", "first body")])
        self.assertEqual([r["destination"] for r in rows], ["col-a", "col-b", "col-a"])

    def test_empty_first_collection_does_not_hide_later_collection(self):
        sweep = {"axes": [{"axis_id": "axis-a", "probes": [probe("empty"), probe("full")]}]}
        bodies = {"same-id": [{"collection": "full", "body": "available body"}]}
        with patch.object(self.join, "_fetch_body", return_value="") as fetch:
            rows = self.join.collect_chunks(sweep, bodies)
        fetch.assert_called_once_with("empty", "same-id", "sections")
        self.assertEqual([(r["collection"], r["body"]) for r in rows],
                         [("full", "available body")])

    def test_offline_missing_body_fails_without_retrieval(self):
        sweep = {"axes": [{"axis_id": "a", "probes": [probe("missing")]}]}
        with patch.object(self.join, "_fetch_body") as fetch:
            with self.assertRaisesRegex(ValueError, "오프라인 원문 캐시"):
                self.join.collect_chunks(sweep, {}, offline=True)
            fetch.assert_not_called()

    def test_dropped_hit_does_not_supply_or_reserve_a_body(self):
        sweep = {"axes": [{"axis_id": "axis-a",
                           "probes": [probe("col-a", "dropped"), probe("col-a"),
                                      probe("col-b", "dropped")]}]}
        bodies = {"same-id": [{"collection": "col-a", "body": "used body"},
                              {"collection": "col-b", "body": "dropped body"}]}
        rows = self.join.collect_chunks(sweep, bodies)
        self.assertEqual([(r["collection"], r["body"]) for r in rows], [("col-a", "used body")])

    def test_conflicting_held_bodies_fail_before_fetch_and_repaired_input_recovers(self):
        sweep = {"axes": [{"axis_id": "axis-a", "probes": [probe("col-a")]}]}
        entries = [{"collection": "col-a", "body": "first body"},
                   {"collection": "col-a", "body": "different body"}]
        with patch.object(self.join, "_fetch_body") as fetch:
            with self.assertRaisesRegex(ValueError, "보관 본문이 서로 다릅니다"):
                self.join.collect_chunks(sweep, {"same-id": entries})
            fetch.assert_not_called()
        entries[1]["body"] = "first body"
        self.assertEqual(self.join.collect_chunks(sweep, {"same-id": entries})[0]["body"],
                         "first body")

    def test_retrieval_requires_unique_matching_point(self):
        point = {"chunkId": "same-id", "text": "retrieved body"}
        with patch.object(self.join, "body_of", side_effect=lambda p, *_: p["text"]):
            for points, error in (([point, point], "원문 점이 여러 개"),
                                  ([dict(point, chunkId="other-id")], "chunkId가 다릅니다")):
                with self.subTest(points=points), patch.object(self.join, "qscroll", return_value=points):
                    with self.assertRaisesRegex(ValueError, error):
                        self.join._fetch_body("col-a", "same-id", "sections")
            with patch.object(self.join, "qscroll", return_value=[point]) as query:
                self.assertEqual(self.join._fetch_body("col-a", "same-id", "sections"),
                                 "retrieved body")
                self.assertEqual(query.call_args.kwargs["limit"], 2)
            with patch.object(self.join, "qscroll", return_value=[]):
                self.assertEqual(self.join._fetch_body("col-a", "same-id", "sections"), "")


class JoinClassificationTests(unittest.TestCase):
    def setUp(self):
        self.join = load_join_module(SOURCE)
        self.refs = patch.object(self.join.retrieve, "extract_multi_hop_refs", return_value=[])
        self.refs.start()
        self.addCleanup(self.refs.stop)
        self.kinds = patch.object(self.join, "anchor_kinds", return_value={
            "signalling_message_or_procedure": {"schema_kind": "inter_node_message"},
            "mac_ce_name": {"schema_kind": "mac_ce"}})
        self.kinds.start()
        self.addCleanup(self.kinds.stop)

    @staticmethod
    def chunk(axis, text):
        return {"axis_id": axis, "chunkId": "chunk-" + axis,
                "collection": "collection-" + axis, "body": text}

    def test_allcaps_terms_are_recorded_without_message_claim(self):
        text = "LTM L1. LTM CSI. SCG LTM."
        joins, rejected = self.join.join([self.chunk("a", text), self.chunk("b", text)])
        self.assertEqual(joins, [])
        self.assertEqual({r["anchor"] for r in rejected}, {"LTM L1", "LTM CSI", "SCG LTM"})
        self.assertTrue(all(r["kind"] == "unclassified_term" and r["axes"] == ["a", "b"]
                            and "미분류" in r["reason"] for r in rejected))

    def test_network_node_and_topology_names_are_not_asn1_identifiers(self):
        terms = ["gNB-CU", "gNB-DU", "gNB-DUs", "gNB-CU-CP", "gNB-CU-UP",
                 "inter-gNB", "inter-gNB-DU", "intra-gNB-DU", "ng-eNB-CU", "eNB-DU"]
        text = ". ".join(terms) + "."
        # 공통 참조 추출기에서 entity로 추정해도 노드 자체를 IE로 승격하지 않는다.
        with patch.object(self.join.retrieve, "extract_multi_hop_refs", return_value=[
                {"kind": "entity", "ref": term} for term in terms]):
            joins, rejected = self.join.join([self.chunk("a", text), self.chunk("b", text)])
        self.assertEqual(joins, [])
        self.assertEqual({r["anchor"] for r in rejected}, set(terms))
        self.assertTrue(all(r["kind"] == "unclassified_term" for r in rejected))
        self.assertTrue(all(not self.join.is_ie_like(term) for term in terms))
        for row in rejected:
            self.assertIn("원문에 존재함", row["reason"])
            self.assertEqual({p["axis"] for p in row["pairs"]}, {"a", "b"})
            self.assertTrue(all(p["verbatim"] in text for p in row["pairs"]))

    def test_network_prefixed_actual_identifiers_keep_their_kind(self):
        terms = ["gNB-DU-UE-F1AP-ID", "gNB-CU-CP-UE-E1AP-ID", "gNB-DU-Config-r18",
                 "CandidateTCI-State-r18", "ltm-Config-r18"]
        for term in terms:
            self.assertTrue(self.join.is_ie_like(term), term)
        self.assertEqual({(r["anchor"], r["kind_id"]) for r in
                          self.join.extract_anchors(". ".join(terms) + ".")},
                         {(term, "asn1_ie_or_field") for term in terms})

    def test_actual_named_message_keeps_other_axis_reference_and_receipt(self):
        first = self.chunk("a", "Send the HANDOVER SUCCESS message to the source node.")
        second = self.chunk("b", "The source handles HANDOVER SUCCESS.")
        joins, rejected = self.join.join([first, second])
        self.assertEqual(rejected, [])
        self.assertEqual(len(joins), 1)
        row = joins[0]
        self.assertEqual((row["anchor"], row["kind"]), ("HANDOVER SUCCESS", "inter_node_message"))
        self.assertEqual({p["axis"] for p in row["pairs"]}, {"a", "b"})
        self.assertEqual(row["classification_evidence"], [{"axis": "a", "chunkId": "chunk-a",
            "collection": "collection-a", "verbatim": "HANDOVER SUCCESS message"}])
        for pair in row["pairs"]:
            self.assertIn(pair["verbatim"], first["body"] if pair["axis"] == "a" else second["body"])

    def test_other_name_and_metadata_title_do_not_certify_term(self):
        a = self.chunk("a", "LTM L1 and a HANDOVER SUCCESS message.")
        a["sectionTitle"] = "LTM L1 message"
        b = self.chunk("b", "LTM L1 remains a measurement expression.")
        joins, rejected = self.join.join([a, b])
        self.assertEqual(joins, [])
        row = next(r for r in rejected if r["anchor"] == "LTM L1")
        self.assertEqual(row["kind"], "unclassified_term")

    def test_mac_ce_and_message_names_keep_distinct_kinds(self):
        text = "LTM Cell Switch Command MAC CE. Send the ACCESS SUCCESS message."
        joins, rejected = self.join.join([self.chunk("a", text), self.chunk("b", text)])
        self.assertEqual(rejected, [])
        self.assertEqual({r["anchor"]: r["kind"] for r in joins},
                         {"LTM Cell Switch Command MAC CE": "mac_ce",
                          "ACCESS SUCCESS": "inter_node_message"})

    def test_current_publication_rejects_input_or_output_drift(self):
        for changed in ("input", "output", "producer", "wrong_sha"):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as folder:
                d = Path(folder)
                source = d / "producer.py"
                source.write_text("executed producer")
                sweep = d / "step1_layer_sweep.json"
                sweep.write_text("{}")
                output = d / "step2_cross_layer_join.json"
                output.write_text("old result")
                expected = hashlib.sha256(output.read_bytes()).hexdigest()
                if changed == "wrong_sha":
                    expected = "0" * 64
                def run(*args, **kwargs):
                    {"input": sweep, "output": output, "producer": source}[changed].write_text("changed")
                    return {}
                with patch.object(self.join, "__file__", str(source)), \
                        patch.object(self.join, "log_dir", return_value=d), \
                        patch.object(self.join, "run", side_effect=run) as execute, \
                        patch.object(self.join, "write_json") as write, \
                        patch.object(sys, "argv", ["cross_layer_join.py", "--case-id", "synthetic",
                                                  "--offline", "--expected-sha256", expected]):
                    with self.assertRaises(ValueError):
                        self.join.main()
                    write.assert_not_called()
                    if changed == "wrong_sha":
                        execute.assert_not_called()
                if changed != "output":
                    self.assertEqual(output.read_text(), "old result")


class MixedBodyFieldTests(unittest.TestCase):
    def setUp(self):
        import planning_common
        self.common = planning_common
        self.common.text_fields.cache_clear()
        self.addCleanup(self.common.text_fields.cache_clear)
        self.contract = patch.object(self.common, "contract", return_value={
            "body_field": "text", "body_fields": ["text", "content"],
            "spec_field": "specNumber"})
        self.contract.start()
        self.addCleanup(self.contract.stop)

    def test_each_payload_selects_its_actual_body(self):
        for field in ("text", "content"):
            self.assertEqual(self.common.body_of({field: "actual body"}, "mixed", "sections"),
                             "actual body")
        self.assertEqual(self.common.body_of({"text": "same", "content": "same"},
                                             "mixed", "sections"), "same")
        with self.assertRaisesRegex(ValueError, "본문 필드가 서로 다름"):
            self.common.body_of({"text": "first", "content": "second"}, "mixed", "sections")

    def test_structured_payload_does_not_replace_prose(self):
        with patch.object(self.common, "contract", return_value={"body_fields": ["asn1", "text"]}):
            self.assertEqual(self.common.body_of({"asn1": {"definition": "not prose"},
                                                  "text": "normative prose"}, "mixed", "asn1_chunks"),
                             "normative prose")

    def test_field_discovery_and_count_keep_and_within_each_body(self):
        def sample(path, request):
            field = request["with_payload"][0]
            self.assertEqual(request["filter"], {"must_not": [{"is_empty": {"key": field}}]})
            return {"result": {"points": [{"payload": {field: "sample"}}]}}

        with patch.object(self.common, "qpost", side_effect=sample) as query:
            self.assertEqual(self.common.text_fields("mixed", "sections"), ("text", "content"))
            self.assertEqual(query.call_count, 2)
        expected = [{"should": [
            {"must": [{"key": field, "match": {"text": token}} for token in ("alpha", "beta")]}
            for field in ("text", "content")]}]
        self.assertEqual(self.common.body_text_filter("mixed", "sections", ["alpha", "beta"]), expected)
        with patch.object(self.common, "qcount", side_effect=[3, 2]) as count:
            result = self.common.count_matched_total("mixed", "spec", ["alpha", "beta"])
        self.assertEqual((result["matched"], result["total"]), (2, 3))
        self.assertEqual(count.call_args_list[1].args[1],
                         [{"key": "specNumber", "match": {"value": "spec"}}] + expected)


class SupplementalQueryTests(unittest.TestCase):
    def test_mixed_case_query_tokens_keep_word_boundaries_and_identity_requirement(self):
        import layer_sweep
        import planning_common
        query = "LTM CSI acquisition 128 ports"
        tokens = planning_common.tokenize(query)
        body = "The UE uses CSI acquisition for LTM with no more than 128 NZP CSI-RS ports."
        self.assertEqual(layer_sweep._disposition(body, query, tokens, ["LTM"])[0], "used")
        for changed in [body.replace("128", "256"), body.replace("LTM", "XLTMX"),
                        body.replace("acquisition", "acquisitions")]:
            self.assertEqual(layer_sweep._disposition(changed, query, tokens, ["LTM"])[0],
                             "dropped")
        self.assertEqual(layer_sweep._disposition(body, query, tokens, ["DifferentFeature"])[0],
                         "dropped")


if __name__ == "__main__":
    unittest.main()
