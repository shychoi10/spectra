#!/usr/bin/env python3
"""test_audit_integrity_regressions.py — source observation integrity regressions.

Spec: audit_answer.py claim-grounding contract.
Ontology: source receipts retain chunk identity and observation boundaries.
Cycle: synthetic nested receipts → gate predicates → assertions.
배경: independently retrieved bodies must not create a synthetic quote at their boundary.
사용: python3 -B -m unittest scripts.capability.answer.answer_pipeline.test_audit_integrity_regressions
LLM 호출: 0; local synthetic data only.
"""
import sys
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_answer as audit


class IntegrityRegressions(unittest.TestCase):
    def test_quote_must_fit_one_observation(self):
        cid = "AB-1000001-001"
        log = {"probes": [{"hits": [{"chunkId": cid, "text": "A complete first observation."},
                                    {"chunkId": cid, "text": "A separate second observation."}]}]}
        bodies = audit._retrieval_body_observations(log)[cid]
        self.assertEqual(len(bodies), 2)
        phantom = "first observation. A separate second"
        self.assertFalse(any(audit._span_in_body(phantom, body) for body in bodies))
        text = "## Claim-Grounding Ledger\n| claim | chunkId | verbatim span | status |\n|---|---|---|---|\n| claim | " + cid + " | " + phantom + " | loaded |\n"
        with patch.object(audit, "_qdrant_fullbody", return_value="A complete first observation."):
            self.assertFalse(audit.check_claim_grounding(text, log)["passed"])

    def test_nested_receipts_remain_visible(self):
        log = {"probes": [{"result": {"hits": [{"chunkId": "AB-1000001-001", "specNumber": "12.345", "sectionNumber": "7.2", "body": "own definition"}]}}]}
        records = audit._collect_receipt_records(log)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["section"], "7.2")
        self.assertIn("own definition", records[0]["text"])
        self.assertIn("/probes/0/result/hits/0", records[0]["bucket"])

    def test_indirect_statuses_are_not_direct(self):
        for status in ("indirect", "not loaded", "미적재", "out-of-corpus"):
            self.assertFalse(audit._ledger_status_is_direct(status))

    def test_transport_failure_is_not_cached_absence(self):
        with patch.dict(audit._QDRANT_FULLBODY_CACHE, {}, clear=True), \
             patch.object(audit, "_qdrant_all_collections", return_value=["a"]), \
             patch.object(audit, "_qdrant_post", side_effect=OSError("offline")):
            self.assertIsNone(audit._qdrant_fullbody("AB-1000001-001"))
            self.assertEqual(audit._QDRANT_FULLBODY_CACHE, {})
        with patch.dict(audit._QDRANT_FULLBODY_CACHE, {}, clear=True), \
             patch.object(audit, "_qdrant_all_collections", return_value=["a"]), \
             patch.object(audit, "_qdrant_post", return_value={"result": {"points": []}}) as query:
            self.assertEqual(audit._qdrant_fullbody("AB-1000001-001"), "")
            self.assertEqual(audit._qdrant_fullbody("AB-1000001-001"), "")
            query.assert_called_once()

    def test_body_cache_keeps_collection_and_endpoint_identity(self):
        response = {"result": {"points": [{"payload": {
            "chunkId": "AB-1000001-001", "text": "One source body."}}]}}
        with patch.dict(audit._QDRANT_FULLBODY_CACHE, {}, clear=True), \
                patch.object(audit, "_qdrant_post", return_value=response) as query:
            for collection in ("alpha", "alpha", "beta"):
                self.assertEqual(audit._qdrant_fullbody("AB-1000001-001", collection),
                                 "One source body.")
            self.assertEqual(query.call_count, 2)
            with patch.object(audit, "_QDRANT_URL", "https://synthetic.invalid"):
                self.assertEqual(audit._qdrant_fullbody("AB-1000001-001", "alpha"),
                                 "One source body.")
            self.assertEqual(query.call_count, 3)

    def test_toc_receipt_must_bind_claimed_spec_and_completion(self):
        text = "TS 38.999 has no explicit clause for the operation."
        check = audit.check_rule_30_clause_absence_toc_sweep
        for log in ({"toc_sweep": None}, {"toc_sweep": {"spec": "38.998", "sections_enumerated": 3, "candidates_read": ["x"]}}):
            self.assertFalse(check(text, log)["passed"])
        self.assertTrue(check(text, {"toc_sweep": {"spec": "38.999", "sections_enumerated": 3, "candidates_read": ["x"]}})["passed"])

    def test_artifact_headings_alone_do_not_complete_audit(self):
        headings = "## Operation×Layer Grid\n## Spec-structure axis derivation\n## Self-refutation log\n"
        self.assertFalse(audit.check_audit_trail_artifacts(headings)["passed"])
        valid = "## Operation×Layer Grid\n| op | layer |\n|---|---|\n| a | source read |\n## Spec-structure axis derivation\nAxis from source.\n## Self-refutation log\nCounterexample checked.\n"
        self.assertTrue(audit.check_audit_trail_artifacts(valid)["passed"])


class SupplementalLedgerRegressions(unittest.TestCase):
    cid = "AB-1000001-001"
    other = "CD-2000002-001"
    quote = "The receiver shall retain the configured observation window."
    other_quote = "A separate source defines the independent reporting interval."

    def setUp(self):
        self.log = {"hits": [{"chunkId": self.cid, "text": self.quote},
                             {"chunkId": self.other, "text": self.other_quote}]}
        self.main = ("## Claim-Grounding Ledger\n"
                     "| claim | chunkId | verbatim span | status |\n|---|---|---|---|\n"
                     f"| Existing support | {self.other} | {self.other_quote} | loaded |\n")
        self.table = ("## Additional source definitions\n"
                      "| claim | chunkId | verbatim span | status |\n|---|---|---|---|\n"
                      f"| Direct definition | {self.cid} | {self.quote} | loaded |\n")
        self.answer = f'> "{self.quote}" [source]\n'
        patcher = patch.object(audit, "_qdrant_fullbody", return_value="")
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_typed_supplement_is_checked_by_grounding_and_quote_readers(self):
        trail = self.main + self.table
        self.assertEqual(len(audit._claim_grounding_ledger_rows(trail)), 2)
        self.assertTrue(audit.check_claim_grounding(trail, self.log)["passed"])
        self.assertTrue(audit.check_answer_quote_provenance(self.answer, self.log, trail)["passed"])

    def test_unrelated_fenced_malformed_and_extra_column_tables_do_not_bind(self):
        for table in (self.table.replace("verbatim span", "notes"),
                      "```markdown\n" + self.table + "```\n",
                      self.table.replace("|---|---|---|---|", "|---|---|---|"),
                      self.table.replace("| status |", "| status | notes |")):
            with self.subTest(table=table[:100]):
                self.assertFalse(audit.check_answer_quote_provenance(
                    self.answer, self.log, self.main + table)["passed"])

    def test_fence_delimiter_identity_length_and_main_heading_do_not_bind_examples(self):
        for opening, false_close in (("```text", "~~~"), ("````text", "```"),
                                     ("~~~text", "```"), ("```text", "```suffix")):
            for table in (self.table, self.table.replace("Additional source definitions", "Claim-Grounding Ledger")):
                with self.subTest(opening=opening, false_close=false_close, main="Claim-Grounding" in table):
                    text = self.main + opening + "\n" + false_close + "\n" + table
                    self.assertEqual(audit._claim_grounding_ledger_rows(text),
                                     audit._claim_grounding_ledger_rows(self.main))
                    self.assertFalse(audit.check_answer_quote_provenance(self.answer, self.log, text)["passed"])
        for opening, closing in (("```text", "````"), ("~~~~text", "~~~~")):
            text = self.main + opening + "\nexample\n" + closing + "\n" + self.table
            self.assertTrue(audit.check_answer_quote_provenance(self.answer, self.log, text)["passed"])
        indented = "\n".join("    " + line for line in self.table.splitlines())
        self.assertFalse(audit.check_answer_quote_provenance(self.answer, self.log, self.main + indented)["passed"])

    def test_indirect_unknown_chunk_and_wrong_body_cannot_launder_quote(self):
        for table in (self.table.replace("| loaded |", "| indirect |"),
                      self.table.replace(self.cid, "EF-3000003-001"),
                      self.table.replace(self.cid, self.other)):
            with self.subTest(table=table[-120:]):
                self.assertFalse(audit.check_answer_quote_provenance(
                    self.answer, self.log, self.main + table)["passed"])
        for table in (self.table.replace(self.cid, "EF-3000003-001"),
                      self.table.replace(self.cid, self.other),
                      self.table.replace("| loaded |", "| unknown |")):
            self.assertFalse(audit.check_claim_grounding(self.main + table, self.log)["passed"])

    def test_activity_projection_keeps_original_binding_and_rejects_new_or_negative_authority(self):
        source = self.main.replace(self.other_quote, self.other_quote + " " + self.quote)
        activity = self.table.replace(self.cid, self.other).replace("| loaded |", "| Complete source consumed; wording retained. |")
        self.log["hits"][1]["text"] += " " + self.quote
        self.assertEqual(audit._claim_grounding_ledger_rows(source + activity),
                         audit._claim_grounding_ledger_rows(source))
        self.assertTrue(audit.check_claim_grounding(source + activity, self.log)["passed"])
        for invalid in (activity.replace(self.other, self.cid),
                        activity.replace(self.quote, "A new unobserved source sentence shall apply."),
                        activity.replace("Complete source consumed; wording retained.", "unsupported retained"),
                        activity.replace("Complete source consumed; wording retained.", "indirect retained"),
                        activity.replace("Complete source consumed; wording retained.", "no source consumed"),
                        activity.replace("Complete source consumed; wording retained.", "missing source retained"),
                        activity.replace("Complete source consumed; wording retained.", "failed source reopened"),
                        activity.replace("Complete source consumed; wording retained.", "out-of-corpus retained"),
                        activity.replace("Complete source consumed; wording retained.", "not consumed")):
            with self.subTest(invalid=invalid[-120:]):
                self.assertGreater(len(audit._claim_grounding_ledger_rows(source + invalid)), 1)
        # The original source still has to show the full span after projection removal.
        self.log["hits"][1]["text"] = self.other_quote
        self.assertFalse(audit.check_claim_grounding(source + activity, self.log)["passed"])

    def test_supplemental_direct_source_keeps_consumption_obligation(self):
        self.log["hits"][0]["text"] += (" The receiver shall also preserve the independent timer state "
                                        "until the pending observation procedure has completed.")
        result = audit.check_fetched_body_consumption(self.answer, self.log, self.main + self.table)
        self.assertFalse(result["passed"])
        self.assertTrue(any(self.cid in line for line in result["violations"]), result)

    def test_external_source_body_is_distinct_from_an_indirect_corpus_row(self):
        handle = "official_source"
        record = {"artifact": handle, "verbatim": self.quote, "status": "external-normative",
                  "source_url": "https://example.org/published-standard.pdf",
                  "verbatim_sha256": hashlib.sha256(self.quote.encode()).hexdigest()}
        self.log["web_verification"] = [record]
        self.log["hits"].append({"chunkId": handle, "text": self.quote})
        external = self.table.replace(self.cid, "web:" + handle).replace("| loaded |", "| external-normative |")
        self.assertTrue(audit.check_answer_quote_provenance(self.answer, self.log, self.main + external)["passed"])
        for key, value in (("artifact", "different_source"), ("verbatim_sha256", "0" * 64),
                           ("status", "indirect"), ("verbatim", self.other_quote)):
            original = copy.deepcopy(record)
            record[key] = value
            self.assertFalse(audit.check_answer_quote_provenance(self.answer, self.log, self.main + external)["passed"])
            record.clear()
            record.update(original)
        record["verbatim"] = self.other_quote
        record["verbatim_sha256"] = hashlib.sha256(self.other_quote.encode()).hexdigest()
        self.assertFalse(audit.check_answer_quote_provenance(self.answer, self.log, self.main + external)["passed"])


class BoundSourceTocRegressions(unittest.TestCase):
    spec = "38.999"
    cid = "38.999-7.2-001"
    body = "The source describes the configured observation procedure in full."
    stamp = "2020-01-02T03:04:05+00:00"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "case").mkdir()
        (self.root / "evidence").mkdir()
        self.answer_path = self.root / "case/answer.md"
        self.question = self.bind("case/question.md", b"The actual case question.")
        self.snapshot = [{"spec": self.spec, "complete": True, "row_count": 1,
                          "rows": [{"specNumber": self.spec, "sectionNumber": "7.2", "sectionTitle": "Observation procedure"}],
                          "parameters": {"spec": self.spec}, "query": audit._COMPLETE_SECTION_QUERY,
                          "retrieved_at": self.stamp}]
        self.run = {"completed_at": self.stamp, "toc_sweep": "toc.json", "toc_scope": [self.spec]}
        self.log = {"question_identity": {"questions": [self.question]},
                    "human_full_body_consumption": {"records": [{"chunkId": self.cid,
                        "chars_displayed": len(self.body), "read_chars": len(self.body),
                        "text_sha256": hashlib.sha256(self.body.encode()).hexdigest(),
                        "whole_body_consumed": True, "reader_identity": "source-reader", "completed_utc": self.stamp}]},
                    "full_chunk_reads": {"n_records": 1, "n_bodies": 1, "n_missing": 0,
                                         "records": [{"chunkId": self.cid, "text": self.body}]},
                    "raw_corpus_manifests": [{"question": self.question, "raw_metadata_refs": []}]}
        self.refresh()
        patcher = patch.object(audit, "PROJECT_ROOT", self.root)
        self.addCleanup(patcher.stop)
        patcher.start()

    def bind(self, path, raw):
        (self.root / path).write_bytes(raw)
        return {"path": path, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

    def refresh(self):
        self.log["raw_corpus_manifests"][0]["raw_metadata_refs"] = [
            self.bind("evidence/toc.json", json.dumps(self.snapshot).encode()),
            self.bind("evidence/run.json", json.dumps(self.run).encode())]

    def check(self):
        return audit.check_rule_30_clause_absence_toc_sweep(
            f"TS {self.spec} has no explicit clause for the operation.", self.log, self.answer_path)

    def test_complete_bound_pack_and_actual_full_read_discharge_same_spec(self):
        self.assertTrue(self.check()["passed"])
        self.assertEqual(audit._bound_source_toc_specs(self.log, self.answer_path), {self.spec})

    def test_snapshot_mutations_are_not_completed_unfiltered_toc(self):
        original = copy.deepcopy(self.snapshot)
        mutations = [("complete", False), ("row_count", 2), ("row_count", True),
                     ("parameters", {"spec": "38.998"}), ("query", audit._COMPLETE_SECTION_QUERY + " LIMIT 1"),
                     ("retrieved_at", "2999-01-01T00:00:00Z"),
                     ("retrieved_at", "2020-01-02T03:04:06+00:00"), ("rows", [])]
        for key, value in mutations:
            with self.subTest(key=key, value=value):
                self.snapshot = copy.deepcopy(original)
                self.snapshot[0][key] = value
                self.refresh()
                self.assertFalse(self.check()["passed"])

    def test_wrong_spec_wrong_section_partial_scope_and_incomplete_run_fail(self):
        self.snapshot[0]["rows"][0]["sectionNumber"] = "8.1"
        self.refresh()
        self.assertFalse(self.check()["passed"])
        self.snapshot[0]["rows"][0]["sectionNumber"] = "7.2"
        for run in ({"completed_at": self.stamp, "toc_sweep": "toc.json", "toc_scope": [self.spec, "38.998"]},
                    {"completed_at": None, "toc_sweep": "toc.json", "toc_scope": [self.spec]},
                    {"completed_at": self.stamp, "toc_sweep": "../evidence/toc.json", "toc_scope": [self.spec]}):
            self.run = run
            self.refresh()
            self.assertFalse(self.check()["passed"])
        self.assertFalse(audit.check_rule_30_clause_absence_toc_sweep(
            "TS 38.998 has no explicit clause for this operation.", self.log, self.answer_path)["passed"])

    def test_full_read_and_body_identity_are_required(self):
        original = copy.deepcopy(self.log)
        for key, value in (("whole_body_consumed", False), ("read_chars", 1),
                           ("chars_displayed", True), ("text_sha256", "0" * 64),
                           ("reader_identity", ""), ("completed_utc", "2020-02-31T00:00:00Z"),
                           ("read_started_utc", "2021-01-01T00:00:00Z")):
            self.log = copy.deepcopy(original)
            self.log["human_full_body_consumption"]["records"][0][key] = value
            with self.subTest(key=key):
                self.assertFalse(self.check()["passed"])
        self.log = copy.deepcopy(original)
        self.log["full_chunk_reads"]["records"][0]["text"] = self.body + " changed"
        self.assertFalse(self.check()["passed"])

    def test_other_case_missing_toc_hash_only_and_tampered_pack_fail(self):
        self.assertFalse(audit._bound_source_toc_specs(self.log, self.root / "other/answer.md"))
        self.assertFalse(audit._bound_source_toc_specs(self.log, None))
        (self.root / "evidence/toc.json").write_text("[]")
        self.assertFalse(self.check()["passed"])
        self.refresh()
        (self.root / "evidence/toc.json").unlink()
        self.assertFalse(self.check()["passed"])
        self.refresh()
        self.log["raw_corpus_manifests"][0]["raw_metadata_refs"] = []
        self.assertFalse(self.check()["passed"])

    def test_malformed_containers_and_bool_counts_fail_closed(self):
        original = copy.deepcopy(self.log)
        for key, value in (("human_full_body_consumption", None), ("question_identity", []),
                           ("full_chunk_reads", False), ("raw_corpus_manifests", {})):
            self.log = copy.deepcopy(original)
            self.log[key] = value
            self.assertFalse(self.check()["passed"])
        self.log = copy.deepcopy(original)
        self.log["full_chunk_reads"]["n_records"] = True
        self.assertFalse(self.check()["passed"])

    def test_interpretation_boundary_does_not_hide_actual_absence(self):
        interpretation = "TS 38.999의 의무를 추가하는 **규정으로 해석할 수는 없습니다**."
        self.assertTrue(audit.check_rule_30_clause_absence_toc_sweep(interpretation, {})["passed"])
        for text in (interpretation + " TS 38.999에 규정은 없습니다.",
                     "TS 38.999의 규정은 해당 동작에 관해 확인되지 않았습니다.",
                     "TS 38.999에 요구하는 조항이 존재하지 않습니다."):
            self.assertFalse(audit.check_rule_30_clause_absence_toc_sweep(text, {})["passed"], text)
        self.assertEqual(audit._clause_absence_specs("TS 38.141-1/2, TS 38.999"), {"38.141-1", "38.141-2", "38.999"})


class BoundOfficialPdfRegressions(unittest.TestCase):
    quote = "The default field defaults shall apply."
    stamp = "2020-01-02T03:04:05+00:00"
    context = "[web: ETSI TS138999 V1.2.3, PDFp1 (official_pdf)]"

    @staticmethod
    def pdf_bytes(spacing=-180, tail="lts shall apply.", rotation=90):
        # Two text runs print one word; the plain extractor inserts a spurious space.
        # The rotated page requires geometry normalization before layout extraction.
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        writer = PdfWriter()
        page = writer.add_blank_page(792, 612)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(("BT /F1 12 Tf 0 1 -1 0 740 50 Tm (ETSI TS 138 999 V1.2.3) Tj "
                         f"0 -30 Td [(The default field defau) {spacing} ({tail})] TJ ET").encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
        if rotation:
            page.rotate(rotation)
        writer.add_blank_page(792, 612)
        result = io.BytesIO()
        writer.write(result)
        return result.getvalue()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "case").mkdir()
        self.answer_path = self.root / "case/answer.md"
        question = b"The actual case question."
        (self.root / "case/question.md").write_bytes(question)
        self.log = {"case": "case", "case_identity": {"question_ref": "question.md",
                    "question_sha256": hashlib.sha256(question).hexdigest()},
                    "hits": [{"chunkId": "AB-1000001-001", "text": self.quote}],
                    "web_verification": [{"spec_id": "38.999", "artifact_handle": "official_pdf",
                        "source_url": "https://www.etsi.org/deliver/etsi_ts/138900_138999/138999/01.02.03_60/ts_138999v010203p.pdf",
                        "retrieved_at": self.stamp, "http_status": 200, "content_type": "application/pdf",
                        "whole_pdf_download_hashed": True, "edition": "ETSI TS 138 999 V1.2.3",
                        "current_local_path": "source.pdf", "pdf_pages": 2}]}
        self.rebind(self.pdf_bytes())
        patcher = patch.object(audit, "PROJECT_ROOT", self.root)
        self.addCleanup(patcher.stop)
        patcher.start()
        live = patch.object(audit, "_qdrant_fullbody", return_value="")
        self.addCleanup(live.stop)
        live.start()

    def rebind(self, raw):
        from pypdf import PdfReader
        (self.root / "source.pdf").write_bytes(raw)
        record = self.log["web_verification"][0]
        record["n_bytes"] = len(raw)
        record["sha256"] = hashlib.sha256(raw).hexdigest()
        text = PdfReader(io.BytesIO(raw)).pages[0].extract_text()
        record["selected_complete_pages"] = [{"pdf_page_one_based": 1, "text": text,
                                               "sha256": hashlib.sha256(text.encode()).hexdigest()}]

    def check(self, context=None):
        return audit._verified_pdf_quote(self.quote, context or self.context, self.log, self.answer_path, {})

    def test_actual_rotated_pdf_plain_receipt_then_geometry_quote(self):
        self.assertIn("defau lts", self.log["web_verification"][0]["selected_complete_pages"][0]["text"])
        self.assertTrue(self.check())
        # Coincidental presence in a corpus body must not change the disclosed source.
        answer = f'> "{self.quote}" {self.context}\n'
        self.assertTrue(audit.check_answer_quote_provenance(answer, self.log, "", self.answer_path)["passed"])
        self.log["hits"][0]["text"] = "A different complete corpus observation."
        self.assertTrue(audit.check_answer_quote_provenance(answer, self.log, "", self.answer_path)["passed"])

    def test_document_edition_page_handle_and_official_source_must_join(self):
        for context in (self.context.replace("138999", "138998"), self.context.replace("1.2.3", "1.2.4"),
                        self.context.replace("PDFp1", "PDFp2"), self.context.replace("official_pdf", "other_pdf"),
                        self.context.replace("web:", "source:"),
                        self.context.replace("PDFp1", "PDFp1, TS138998 V1.2.4 (other_pdf)")):
            with self.subTest(context=context):
                self.assertFalse(self.check(context))
        original = copy.deepcopy(self.log)
        for key, value in (("source_url", original["web_verification"][0]["source_url"].replace("www.etsi.org", "example.org")),
                           ("spec_id", "38.998"), ("edition", "V1.2.4"), ("http_status", 404),
                           ("whole_pdf_download_hashed", False), ("retrieved_at", "2999-01-01T00:00:00Z"),
                           ("n_bytes", True), ("pdf_pages", 1), ("current_local_path", "../source.pdf"),
                           ("artifact_handle", {}), ("source_url", []), ("current_local_path", [])):
            self.log = copy.deepcopy(original)
            self.log["web_verification"][0][key] = value
            with self.subTest(key=key):
                self.assertFalse(self.check())

    def test_plain_page_receipt_is_verified_before_any_layout_fallback(self):
        original = copy.deepcopy(self.log)
        for key, value in (("text", "ETSI TS 138 999 V1.2.3 " + self.quote), ("sha256", "0" * 64),
                           ("pdf_page_one_based", 2)):
            self.log = copy.deepcopy(original)
            page = self.log["web_verification"][0]["selected_complete_pages"][0]
            page[key] = value
            if key == "text":
                page["sha256"] = hashlib.sha256(value.encode()).hexdigest()
            with self.subTest(key=key):
                self.assertFalse(self.check())
        self.log = copy.deepcopy(original)
        self.log["web_verification"][0]["selected_complete_pages"] = []
        self.assertFalse(self.check())

    def test_cached_pdf_does_not_lend_another_receipt_its_page_count(self):
        cache = {}
        self.assertTrue(audit._verified_pdf_quote(self.quote, self.context, self.log, self.answer_path, cache))
        self.log["web_verification"][0]["pdf_pages"] = 1
        self.assertFalse(audit._verified_pdf_quote(self.quote, self.context, self.log, self.answer_path, cache))

    def test_changed_pdf_reflow_different_words_and_real_word_boundary_fail(self):
        self.rebind(self.pdf_bytes(tail="lts shall not apply."))
        self.assertFalse(self.check())
        self.rebind(self.pdf_bytes(spacing=-400))
        self.assertFalse(self.check())
        self.rebind(self.pdf_bytes(rotation=0))
        self.assertFalse(self.check())

    def older_external_receipt(self):
        web = self.log["web_verification"][0]
        quote = "The default field defau lts shall apply."
        body = "--- PDF page 1 ---\n" + web["selected_complete_pages"][0]["text"]
        record = {"artifact": "official_pdf", "spec_id": "38.999 V1.2.3", "locator": "§7.2",
                  "status": "external-normative", "source_url": web["source_url"],
                  "pdf_path": "source.pdf", "pdf_sha256": web["sha256"],
                  "verbatim": body, "retrieved_at": self.stamp}
        retained = {"chunkId": "official_pdf", "body": body, "sha256": hashlib.sha256(body.encode()).hexdigest(),
                    "source_url": record["source_url"], "pdf_sha256": record["pdf_sha256"],
                    "spec_id": record["spec_id"], "locator": record["locator"]}
        self.log["web_verification"] = [record]
        self.log["external_normative_source_bodies"] = [retained]
        row = ["Source definition", "web:official_pdf", quote, "external-normative"]
        return quote, row, record, retained

    def test_older_external_receipt_replays_own_actual_pdf_and_body_digest(self):
        quote, row, record, retained = self.older_external_receipt()
        def check():
            bodies = audit._retrieval_body_observations(self.log)
            return audit._verified_external_pdf_ledger_quote(quote, "TS 38.999 V1.2.3 §7.2", row, self.log, bodies, {})
        self.assertTrue(check())
        original = copy.deepcopy(self.log)
        for key, value in (("artifact", "other_pdf"), ("status", "indirect"), ("pdf_sha256", "0" * 64),
                           ("pdf_path", "../source.pdf"), ("source_url", record["source_url"].replace("www.etsi.org", "example.org")),
                           ("spec_id", "38.998 V1.2.3"), ("edition", "V1.2.4"),
                           ("selected_complete_pages", []), ("http_status", 404),
                           ("pdf_bytes", True), ("pdf_pages", 1),
                           ("pdf_page_one_based", 2), ("verbatim", record["verbatim"].replace("page 1", "page 2"))):
            self.log = copy.deepcopy(original)
            self.log["web_verification"][0][key] = value
            with self.subTest(web=key):
                self.assertFalse(check())
        for key, value in (("chunkId", "other_pdf"), ("sha256", "0" * 64),
                           ("source_url", "https://example.org/other.pdf"), ("pdf_sha256", "0" * 64),
                           ("body", quote), ("locator", "§7.3")):
            self.log = copy.deepcopy(original)
            self.log["external_normative_source_bodies"][0][key] = value
            with self.subTest(body=key):
                self.assertFalse(check())
        self.log = copy.deepcopy(original)
        (self.root / "source.pdf").write_bytes(b"%PDF-1.7 not a real PDF")
        record = self.log["web_verification"][0]
        record["pdf_sha256"] = hashlib.sha256((self.root / "source.pdf").read_bytes()).hexdigest()
        self.log["external_normative_source_bodies"][0]["pdf_sha256"] = record["pdf_sha256"]
        self.assertFalse(check())

    def test_older_pdf_receipt_cannot_borrow_a_different_body_page_or_pdf(self):
        original = copy.deepcopy(self.log)
        quote, row, record, retained = self.older_external_receipt()
        def check(context="TS 38.999 V1.2.3 §7.2"):
            return audit._verified_external_pdf_ledger_quote(quote, context, row, self.log,
                audit._retrieval_body_observations(self.log), {})
        self.assertFalse(check("TS 38.999 V1.2.3 PDFp2 §7.2"))
        self.assertFalse(check("[web: TS 38.999 V1.2.3 PDFp1 (other_pdf)]"))
        self.assertFalse(check("[web: TS 38.999 V1.2.3 PDFp1 (official_pdf), (other_pdf)]"))
        self.assertTrue(check("[web: TS 38.999 V1.2.3 PDFp1 (official_pdf)]"))
        self.assertFalse(check("TS 38.999 V1.2.3 §9.9"))
        self.assertTrue(check("TS 38.999 V1.2.3 §7.2.1"))
        record["verbatim"] = record["verbatim"].replace(quote, "A different observation is preserved.")
        retained["body"] = record["verbatim"]
        retained["sha256"] = hashlib.sha256(retained["body"].encode()).hexdigest()
        self.assertFalse(check())
        self.log["external_normative_source_bodies"].append({"chunkId": "other_pdf", "body": quote})
        self.assertFalse(check())
        self.log = copy.deepcopy(original)
        quote, row, record, retained = self.older_external_receipt()
        raw = self.pdf_bytes(tail="lts shall not apply.")
        (self.root / "source.pdf").write_bytes(raw)
        record["pdf_sha256"] = retained["pdf_sha256"] = hashlib.sha256(raw).hexdigest()
        self.assertFalse(check())

    def test_fake_hash_only_tampering_symlink_and_other_case_fail(self):
        original = copy.deepcopy(self.log)
        (self.root / "source.pdf").write_bytes(b"not a PDF")
        self.assertFalse(self.check())
        fake = b"%PDF-1.7 fake structure with no actual page"
        (self.root / "source.pdf").write_bytes(fake)
        self.log["web_verification"][0].update(n_bytes=len(fake), sha256=hashlib.sha256(fake).hexdigest())
        self.assertFalse(self.check())
        self.log = copy.deepcopy(original)
        self.rebind(self.pdf_bytes())
        (self.root / "source.pdf").rename(self.root / "actual.pdf")
        (self.root / "source.pdf").symlink_to(self.root / "actual.pdf")
        self.assertFalse(self.check())
        (self.root / "source.pdf").unlink()
        (self.root / "actual.pdf").rename(self.root / "source.pdf")
        self.assertFalse(audit._verified_pdf_quote(self.quote, self.context, self.log,
                                                self.root / "other/answer.md", {}))
        self.log["case_identity"]["question_sha256"] = "0" * 64
        self.assertFalse(self.check())


if __name__ == "__main__":
    unittest.main()
