#!/usr/bin/env python3
"""실제 열거·파티션 함수가 구조 메타데이터를 본문으로 사용하지 않는지 검사한다."""
from types import SimpleNamespace
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import catalog_helpers as catalog
import probe_entity_partitions as partitions
import generate_answer
import verifier_loop as verifier


def client(payloads):
    return SimpleNamespace(scroll=mock.Mock(return_value=(
        [SimpleNamespace(payload=payload) for payload in payloads], None)))


class CatalogPayloadTests(unittest.TestCase):
    def setUp(self):
        self.network = mock.patch("urllib.request.urlopen", side_effect=AssertionError("no HTTP"))
        self.network.start()
        self.addCleanup(self.network.stop)

    @staticmethod
    def catalog_cases():
        return (
            (catalog.enumerate_ies_by_prefix, "Prefix", {"asn1": {"ieName": "Prefix"}}),
            (catalog.enumerate_sections_by_prefix, "1", {"sectionNumber": "1"}),
            (catalog.enumerate_capabilities_by_pattern, "capability", {
                "chunkId": "source", "text": "capability-r18 INTEGER"}),
        )

    def test_repeated_offset_fails_instead_of_looping_or_returning_a_partial_catalog(self):
        for operation, term, payload in self.catalog_cases():
            with self.subTest(operation=operation.__name__):
                point = SimpleNamespace(payload=payload)
                qc = SimpleNamespace(scroll=mock.Mock(side_effect=[
                    ([point], "repeated"), ([point], "repeated"),
                    RuntimeError("synthetic stop to bound the failing implementation")]))
                with self.assertRaisesRegex(RuntimeError, "repeated catalog offset"):
                    operation(qc, "fixture", term, spec="52.001")
                self.assertEqual(qc.scroll.call_count, 2)

    def test_invalid_result_limit_fails_before_any_scroll(self):
        for operation, term, payload in self.catalog_cases():
            for limit in (0, -1, True, "1"):
                with self.subTest(operation=operation.__name__, limit=limit):
                    qc = client([payload])
                    with self.assertRaises(ValueError):
                        operation(qc, "fixture", term, spec="52.001", limit=limit)
                    qc.scroll.assert_not_called()

    def test_later_page_failure_is_not_reported_as_complete(self):
        for operation, term, payload in self.catalog_cases():
            with self.subTest(operation=operation.__name__):
                qc = SimpleNamespace(scroll=mock.Mock(side_effect=[
                    ([SimpleNamespace(payload=payload)], "next"), OSError("synthetic failure")]))
                with self.assertRaisesRegex(RuntimeError, "incomplete catalog scroll"):
                    operation(qc, "fixture", term, spec="52.001")

    def test_two_page_enumeration_and_bounded_result_limit(self):
        for operation, term, payload in self.catalog_cases():
            with self.subTest(operation=operation.__name__):
                point = SimpleNamespace(payload=payload)
                qc = SimpleNamespace(scroll=mock.Mock(side_effect=[([], "next"), ([point], None)]))
                self.assertEqual(len(operation(qc, "fixture", term, spec="52.001")), 1)
                self.assertEqual(qc.scroll.call_count, 2)
                qc = SimpleNamespace(scroll=mock.Mock(return_value=([point], "next")))
                self.assertEqual(len(operation(qc, "fixture", term, spec="52.001", limit=1)), 1)
                qc.scroll.assert_called_once()

    def test_asn1_legacy_body_and_invalid_names_are_distinct_from_metadata(self):
        qc = client([
            {"asn1": "Legacy ::= INTEGER", "text": "Legacy ::= INTEGER"},
            {"asn1": ["metadata"]}, {"asn1": {"ieName": ["bad"]}},
            {"asn1": {"ieName": "Prefix", "ieKind": "type"}, "text": {"metadata": "skip"}},
            {"asn1": {"ieName": "Prefix-r18", "ieKind": "type"}, "text": "real body"},
        ])
        result = catalog.enumerate_ies_by_prefix(qc, "fixture_asn1", "Prefix", spec="52.001")
        self.assertEqual([(r["ieName"], r["text"]) for r in result],
                         [("Prefix", ""), ("Prefix-r18", "real body")])
        qc.scroll.assert_called_once()

    def test_section_preview_keeps_text_contract_and_skips_invalid_section_names(self):
        qc = client([
            {"sectionNumber": ["1"], "text": "bad name"},
            {"sectionNumber": "1.10", "text": {"metadata": "skip"}, "content": "not text"},
            {"sectionNumber": "1.2", "text": "  source\n"},
        ])
        result = catalog.enumerate_sections_by_prefix(qc, "fixture_sections", "1")
        self.assertEqual([(r["sectionNumber"], r["text_preview"]) for r in result],
                         [("1.2", "  source\n"), ("1.10", "")])

    def test_capability_pattern_uses_text_strings_and_retains_source_context(self):
        text = "preceding\ncapability-r18 INTEGER\nfollowing\nend"
        qc = client([
            {"chunkId": "metadata", "text": {"capability": "metadata"}},
            {"chunkId": "content", "content": "capability-r18"},
            {"chunkId": "real", "text": text},
        ])
        result = catalog.enumerate_capabilities_by_pattern(qc, "fixture_sections", "capability", spec="52.001")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["chunkId"], "real")
        self.assertEqual(result[0]["text_preview"], text)
        self.assertEqual(result[0]["matched_lines"], [text])
        self.assertEqual(result[0]["items_extracted"], ["capability-r18"])

    def test_capability_items_keep_exact_unsuffixed_seed_and_release_names(self):
        body = "codebookParameters and codebookParametersAddition-r18 are source names."
        qc = client([{"chunkId": "source", "text": body}])
        result = catalog.enumerate_capabilities_by_pattern(
            qc, "fixture_sections", "codebookParameters", spec="52.001")
        self.assertEqual(result[0]["items_extracted"],
                         ["codebookParameters", "codebookParametersAddition-r18"])
        self.assertEqual(result[0]["text_preview"], body)

    def test_capability_unsuffixed_kebab_seed_respects_identifier_boundaries(self):
        body = "tci-StateSwitchInd tci-StateSwitchIndOther prefix-tci-StateSwitchInd"
        qc = client([{"chunkId": "source", "text": body}])
        result = catalog.enumerate_capabilities_by_pattern(
            qc, "fixture_sections", "tci-StateSwitchInd", spec="52.001")
        self.assertEqual(result[0]["items_extracted"], ["tci-StateSwitchInd"])

    def test_generic_capability_word_requires_an_asn1_declaration(self):
        body = ("The capability support is described in the next section.\n"
                "capability INTEGER (0..1),\n"
                "  capability-base BOOLEAN OPTIONAL,\n"
                "capabilitySet ::= SEQUENCE {\n"
                "capabilityInformation is ordinary prose.\n")
        qc = client([{"chunkId": "source", "text": body}])
        result = catalog.enumerate_capabilities_by_pattern(
            qc, "fixture_sections", "capability", spec="52.001")
        self.assertEqual(result[0]["items_extracted"],
                         ["capability", "capability-base", "capabilitySet"])
        qc = client([{"chunkId": "prose", "text": "The capability support is available."}])
        result = catalog.enumerate_capabilities_by_pattern(
            qc, "fixture_sections", "capability", spec="52.001")
        self.assertEqual(result[0]["items_extracted"], [])

    def test_partition_snippet_skips_metadata_and_preserves_original_priority(self):
        cases = [({"content": "preferred", "text": "other"}, "preferred"),
                 ({"content": {"nested": "metadata"}, "text": "real\nbody"}, "real body"),
                 ({"text": ["metadata"], "bodySnippet": "fallback"}, "fallback"),
                 ({"content": {"nested": "metadata"}}, "")]
        for payload, expected in cases:
            with self.subTest(payload=payload), mock.patch.object(partitions, "_post", return_value={
                    "result": {"points": [{"payload": payload}]}}):
                result = partitions.probe_collection("fixture_chunks", "fixture")
            self.assertEqual(result["snippet"], expected)
            self.assertEqual(result["count"], 1)

    def test_malformed_partition_responses_cannot_prove_absence(self):
        malformed = ({}, {"result": {}}, {"result": {"points": None}},
                     {"result": {"points": {}}}, {"result": {"points": "bad"}},
                     {"result": {"points": [None]}},
                     {"result": {"points": [{"payload": None}]}})
        for response in malformed:
            with self.subTest(response=response), mock.patch.object(
                    partitions, "list_wg_collections", return_value=["ran5_fixture"]), \
                    mock.patch.object(partitions, "_post", return_value=response):
                result = partitions.probe("fixture", 5)
            self.assertEqual(result["verdict"], "INCONCLUSIVE")
            self.assertEqual(result["absent_from"], [])
            self.assertEqual(result["errored"], ["ran5_fixture"])
            self.assertEqual(len(result["details"][0]["errors"]), 4)

    def test_partition_errors_then_hit_and_complete_empty_keep_distinct_verdicts(self):
        empty = {"result": {"points": []}}
        hit = {"result": {"points": [{"payload": {"text": "original source"}}]}}
        with mock.patch.object(partitions, "list_wg_collections", return_value=["ran5_fixture"]):
            with mock.patch.object(partitions, "_post", side_effect=[{}, hit]) as post:
                result = partitions.probe("fixture", 5)
            self.assertEqual(result["verdict"], "RETRIEVABLE")
            self.assertEqual(result["details"][0]["snippet"], "original source")
            self.assertEqual(len(result["details"][0]["errors"]), 1)
            self.assertEqual(post.call_count, 2)
            with mock.patch.object(partitions, "_post", return_value=empty) as post:
                result = partitions.probe("fixture", 5)
            self.assertEqual(result["verdict"], "ABSENT-ALL-PARTITIONS")
            self.assertEqual(result["errored"], [])
            self.assertEqual(post.call_count, 4)

    def test_partition_inference_keeps_tsg_identity(self):
        with mock.patch.object(partitions, "list_wg_collections", return_value=[]) as listing:
            for wg in range(1, 6):
                self.assertEqual(partitions.probe(f"R{wg}-123456", None)["wg"], wg)
                listing.assert_called_with(wg)
            listing.reset_mock()
            with self.assertRaises(SystemExit):
                partitions.probe("S5-123456", None)
            listing.assert_not_called()
            self.assertEqual(partitions.probe("S5-123456", 5)["wg"], 5)

    def test_invalid_partition_scope_and_sample_stop_before_lookup(self):
        with mock.patch.object(partitions, "_get") as get, \
                mock.patch.object(partitions, "_post") as post:
            for wg in (0, 6, True, "1", 1.0):
                with self.subTest(wg=wg), self.assertRaises(ValueError):
                    partitions.probe("fixture", wg)
                with self.assertRaises(ValueError):
                    partitions.list_wg_collections(wg)
            for sample in (0, -1, True, "1", 1.0):
                with self.subTest(sample=sample), self.assertRaises(ValueError):
                    partitions.probe_collection("fixture", "id", sample=sample)
            for identifier in ("", " \n", None, ["id"]):
                with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                    partitions.probe(identifier, 1)
                with self.assertRaises(ValueError):
                    partitions.probe_collection("fixture", identifier)
            get.assert_not_called()
            post.assert_not_called()

    def test_section_grounding_uses_prose_not_structured_field_keys(self):
        with tempfile.TemporaryDirectory(prefix="spectra-section-evidence-") as directory:
            log = Path(directory) / "retrieval.json"
            for value in ({"1.2": "metadata"}, ["1.2"], 12, None):
                log.write_text(json.dumps({"chunks": [{"text": value}]}))
                with self.subTest(value=value):
                    self.assertEqual(generate_answer.validate_grounding("See §1.2", log)[
                        "ungrounded_sections"], ["1.2"])
            log.write_text(json.dumps({"chunks": [{"text": "See section 1.2 for the source"}]}))
            self.assertEqual(generate_answer.validate_grounding("See §1.2", log)["ungrounded_sections"], [])

    def test_grounding_does_not_coerce_structured_identifiers_into_source_references(self):
        with tempfile.TemporaryDirectory(prefix="spectra-invalid-identifiers-") as directory:
            log = Path(directory) / "retrieval.json"
            for value in (["source"], {"name": "source"}, 17, True, None):
                log.write_text(json.dumps({field: value for field in (
                    "chunkId", "deliberation_chunkId", "ieName", "sectionNumber", "section")}))
                with self.subTest(value=value):
                    result = generate_answer.validate_grounding(
                        "[chunkId=source] deliberation=thread#message#0 IE=Example §1.2", log)
                self.assertEqual(result["missing_chunk_ids"], ["source"])
                self.assertEqual(result["missing_deliberation_ids"], ["thread#message#0"])
                self.assertEqual(result["missing_ie_names"], ["Example"])
                self.assertEqual(result["ungrounded_sections"], ["1.2"])

    def test_grounding_identifier_prefix_is_distinct_from_the_cited_identifier(self):
        with tempfile.TemporaryDirectory(prefix="spectra-reference-boundaries-") as directory:
            log = Path(directory) / "retrieval.json"
            log.write_text(json.dumps({"text": "R1-123456 RAN1#123 11.20 1.20"}))
            result = generate_answer.validate_grounding("R1-12345 RAN1#12 §1.2", log)
            self.assertEqual(result["hallucinated_tdocs"], ["R1-12345"])
            self.assertEqual(result["hallucinated_meetings"], ["RAN1#12"])
            self.assertEqual(result["ungrounded_sections"], ["1.2"])
            log.write_text(json.dumps({"text": "R1-12345, RAN1#12. See section 1.2.3."}))
            result = generate_answer.validate_grounding("R1-12345 RAN1#12 §1.2", log)
            self.assertEqual(result["hallucinated_tdocs"], [])
            self.assertEqual(result["hallucinated_meetings"], [])
            self.assertEqual(result["ungrounded_sections"], [])

    def test_verifier_uses_nonempty_prose_and_skips_earlier_metadata(self):
        log = {"chunks": [{"chunkId": ["bad"], "text": "metadata"},
                          {"chunkId": "source", "text": {}},
                          {"chunkId": "source", "text": " \n", "text_preview": " source body\n"},
                          {"chunkId": "source", "text": "later observation"}]}
        self.assertEqual(verifier.extract_chunk_bodies("[chunkId=source]", log),
                         {"source": " source body\n"})

    def test_verifier_reports_missing_bodies_separately_from_absent_citations(self):
        empty = verifier.build_verify_prompt("No citation", {})
        missing = verifier.build_verify_prompt("[chunkId=source]", {
            "chunkId": "source", "text": {"source": "metadata"}})
        self.assertIsNone(empty["prompt"])
        self.assertIsNone(missing["prompt"])
        self.assertEqual(empty["missing_chunk_ids"], [])
        self.assertEqual(missing["missing_chunk_ids"], ["source"])
        self.assertNotEqual(empty["note"], missing["note"])

    def test_verifier_keeps_full_body_and_discloses_partial_prompt_evidence(self):
        body = "original source " * 150
        result = verifier.build_verify_prompt("[chunkId=source] [chunkId=missing]", {
            "chunkId": "source", "text": body})
        self.assertEqual(result["bodies"], {"source": body})
        self.assertEqual(result["cited_chunk_count"], 1)
        self.assertEqual(result["missing_chunk_ids"], ["missing"])
        self.assertIn("Missing source bodies: missing", result["prompt"])
        self.assertIn(body[:1500], result["prompt"])
        self.assertNotIn(body, result["prompt"])

    def test_verifier_cli_distinguishes_missing_evidence_without_writing_a_prompt(self):
        from contextlib import redirect_stdout
        import io
        import runpy
        import sys

        with tempfile.TemporaryDirectory(prefix="spectra-verifier-cli-") as directory:
            answer = Path(directory) / "answer.md"
            log = Path(directory) / "retrieval.json"
            log.write_text("{}")
            for text, code in (("No citation", 0), ("[chunkId=missing]", 2)):
                answer.write_text(text)
                with self.subTest(text=text), redirect_stdout(io.StringIO()), \
                        mock.patch.object(sys, "path", list(sys.path)), \
                        mock.patch.object(sys, "argv", [verifier.__file__, str(answer), str(log)]), \
                        self.assertRaises(SystemExit) as raised:
                    runpy.run_path(verifier.__file__, run_name="__main__")
                self.assertEqual(raised.exception.code, code)
                self.assertEqual(set(Path(directory).iterdir()), {answer, log})


if __name__ == "__main__":
    unittest.main(verbosity=2)
