"""Verify bounded document asset lookup using disposable synthetic files only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import document_assets as assets
from common.axis import tree_path


class DocumentAssetsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        self.root = self.temporary / "checkout"
        self.root.mkdir()
        self.payload = {"meetingId": "RAN1#116bis-e", "tdocNumber": "R1-2400001"}
        self.document = (tree_path("vectordb_parsed", wg="RAN1", doc_type="tdocs", root=self.root)
                         / self.payload["meetingId"] / self.payload["tdocNumber"])

    def write(self, path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body if isinstance(body, bytes) else body.encode())
        return path

    def index(self, kind, rows, *, directory=None, tdoc=None):
        directory = self.document if directory is None else directory
        path = directory / ("equations.json" if kind == "equations" else f"{kind}/index.json")
        return self.write(path, json.dumps({"tdocNumber": tdoc or self.payload["tdocNumber"], kind: rows}))

    def figure(self, path="media/image1.png", **extra):
        return {"figureId": "FIG-R1-2400001-001", "filePath": path, **extra}

    def resolve(self, collection="ran1_tdoc_chunks", payload=None):
        return assets.resolve_document_assets(self.root, collection, self.payload if payload is None else payload)

    def reasons(self, result):
        return {row["reason"] for row in result["unresolved"]}

    def test_tdoc_resolves_parts_tables_and_equation_locators_without_copying_bodies(self):
        main = self.write(self.document / "figures/media/image1.png", b"synthetic image")
        part = self.write(self.document / "figures/media/image2.png", b"synthetic part")
        drawing = self.write(self.document / "figures/media/drawing.xml", b"<drawing/>")
        table = self.write(self.document / "tables/html/table1.html", "<table>BODY PRIVATE FIXTURE</table>")
        self.index("figures", [self.figure(moreFilePaths=["media/image2.png", "media/drawing.xml"],
                                           caption="CAPTION PRIVATE FIXTURE")])
        self.index("tables", [{"tableId": "TBL-R1-2400001-001", "filePath": "html/table1.html"}])
        self.index("equations", [{"equationId": "EQ-R1-2400001-001", "source": "omml", "latex": "x",
            "text": "EQUATION PRIVATE FIXTURE", "mathml": f"<math xmlns='{assets._MATHML_NS}'>"
                f"<m:oMath xmlns:m='{assets._OMML_NS}'/></math>"},
            {"equationId": "EQ-R1-2400001-002", "source": "ole", "mathml": "", "latex": ""}])
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch.object(Path, "iterdir", side_effect=AssertionError("lookup must not scan directories")):
            result = self.resolve()
        self.assertEqual(result["state"], "resolved")
        self.assertEqual(result["scope"], "document")
        self.assertEqual(len(result["indexes"]), 3)
        self.assertEqual({row["path"] for row in result["files"]},
                         {p.relative_to(self.root).as_posix() for p in (main, part, drawing, table)})
        first = result["files"][0]
        self.assertEqual(first["sha256"], hashlib.sha256(main.read_bytes()).hexdigest())
        self.assertEqual(first["jsonPointer"], "/figures/0/filePath")
        self.assertEqual(result["files"][1]["jsonPointer"], "/figures/0/moreFilePaths/0")
        self.assertEqual(result["equations"][0]["mathmlStorage"], "omml_wrapped")
        self.assertEqual(result["equations"][0]["jsonPointer"], "/equations/0")
        self.assertTrue(result["equations"][0]["hasLatex"])
        self.assertEqual(result["equations"][1]["source"], "ole")
        self.assertEqual(result["equations"][1]["mathmlStorage"], "absent")
        self.assertNotIn("PRIVATE FIXTURE", json.dumps(result))
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})

    def test_exact_meeting_and_wg_are_used_without_normalizing_e_or_bis(self):
        selected = {"meetingId": "RAN2#100b-e", "tdocNumber": "R2-2400001"}
        directory = tree_path("vectordb_parsed", wg="RAN2", doc_type="tdocs", root=self.root)
        directory = directory / selected["meetingId"] / selected["tdocNumber"]
        path = self.index("figures", [], directory=directory, tdoc=selected["tdocNumber"])
        self.index("figures", [self.figure()])
        result = self.resolve("ran2_tdoc_chunks", selected)
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["indexes"][0]["path"], path.relative_to(self.root).as_posix())
        self.assertEqual(result["source"]["wg"], "RAN2")
        self.assertEqual(result["source"]["meetingId"], selected["meetingId"])

    def test_missing_or_cross_wg_identity_refuses_lookup(self):
        for payload in ({}, {**self.payload, "wg": "RAN2"},
                        {**self.payload, "meetingId": "RAN2#116"},
                        {**self.payload, "meetingId": "../RAN1#116"},
                        {**self.payload, "tdocNumber": "R2-2400001"}):
            with self.subTest(payload=payload), patch.object(assets.os, "open") as opened:
                result = self.resolve(payload=payload)
                self.assertEqual(result["state"], "unresolved")
                self.assertFalse(result["files"])
                opened.assert_not_called()

    def test_native_attachment_and_title_suffixes_keep_exact_document_identity(self):
        cases = (("RAN1", "R1-260001x"), ("RAN3", "R3-185310-1"),
                 ("RAN3", "R3-237153_attach_S2-2311681"), ("RAN4", "R4-2103133x"),
                 ("RAN1", "R1-260001 appendix"), ("RAN1", "r1-260001x"))
        for wg, tdoc in cases:
            with self.subTest(tdoc=tdoc):
                payload = {"meetingId": f"{wg}#116bis-e", "tdocNumber": tdoc}
                directory = (tree_path("vectordb_parsed", wg=wg, doc_type="tdocs", root=self.root)
                             / payload["meetingId"] / tdoc)
                source = self.write(directory / "figures/media/attachment.png", b"synthetic attachment")
                self.index("figures", [{"figureId": f"FIG-{tdoc}-001", "filePath": "media/attachment.png"}],
                           directory=directory, tdoc=tdoc)
                self.index("tables", [], directory=directory, tdoc=tdoc)
                self.index("equations", [], directory=directory, tdoc=tdoc)
                result = self.resolve(wg.lower() + "_tdoc_chunks", payload)
                self.assertEqual(result["state"], "resolved")
                self.assertEqual(result["source"]["tdocNumber"], tdoc)
                self.assertEqual(result["files"][0]["path"], source.relative_to(self.root).as_posix())

    def test_attachment_suffixes_cannot_change_paths_or_hide_controls(self):
        for tdoc in ("R1-260001x/../../escape", "R1-260001x\\escape", "R1-260001x\nhidden",
                     "R1-260001x\u200e", " R1-260001x", "R1-260001x%2e", ".R1-260001x",
                     "R1-260001" + "x" * 250, "R2-260001x"):
            with self.subTest(tdoc=tdoc), patch.object(assets.os, "open") as opened:
                result = self.resolve(payload={**self.payload, "tdocNumber": tdoc})
                self.assertEqual(result["state"], "unresolved")
                self.assertIn("tdoc_identity_missing_or_invalid", self.reasons(result))
                opened.assert_not_called()

    def test_malformed_json_duplicate_keys_and_wrong_owner_are_refused(self):
        path = self.document / "figures/index.json"
        malformed = ("not JSON", "[]", '{"tdocNumber":"R1-2400001","figures":NaN}',
                     '{"tdocNumber":"R1-2400001","figures":[],"figures":[]}',
                     '{"tdocNumber":"R1-2400002","figures":[]}')
        for raw in malformed:
            with self.subTest(raw=raw):
                self.write(path, raw)
                result = self.resolve()
                self.assertEqual(result["state"], "unresolved")
                self.assertFalse(result["indexes"])
                self.assertFalse(result["files"])

    def test_malformed_index_rows_and_equation_sources_are_refused(self):
        for row in ([], self.figure(moreFilePaths="media/other.png"),
                    self.figure(moreFilePaths=[{}]), self.figure(figureId="another document")):
            with self.subTest(row=row):
                self.index("figures", [row])
                result = self.resolve()
                self.assertFalse(result["indexes"])
        self.index("figures", [])
        self.index("equations", [{"equationId": "EQ-R1-2400001-001", "source": {"invalid": True}}])
        result = self.resolve()
        self.assertIn("invalid_equation_metadata", self.reasons(result))
        self.assertFalse(result["equations"])

    def test_oversized_index_and_excess_entries_are_rejected_before_assets(self):
        self.write(self.document / "figures/index.json", " " * 65)
        with patch.object(assets, "MAX_INDEX_BYTES", 64):
            result = self.resolve()
        self.assertIn("file_too_large", self.reasons(result))
        self.assertFalse(result["indexes"])
        self.index("figures", [self.figure(), self.figure(figureId="FIG-R1-2400001-002")])
        with patch.object(assets, "MAX_ENTRIES", 1):
            result = self.resolve()
        self.assertIn("invalid_index_entries", self.reasons(result))
        self.assertFalse(result["files"])

    def test_traversal_absolute_paths_and_symlink_assets_do_not_escape(self):
        outside = self.write(self.temporary / "SECRET-NAME.png", b"private outside root")
        for value in (str(outside), "../../../../SECRET-NAME.png", "media/SECRET-NAME\u202e.png", "media/escape.png"):
            with self.subTest(value=value):
                if value == "media/escape.png":
                    link = self.document / "figures/media/escape.png"
                    link.parent.mkdir(parents=True)
                    link.symlink_to(outside)
                self.index("figures", [self.figure(value)])
                result = self.resolve()
                self.assertFalse(result["files"])
                self.assertNotIn("SECRET-NAME", json.dumps(result))

    def test_symlink_index_and_parent_directory_are_refused(self):
        outside = self.write(self.temporary / "external/index.json", json.dumps({
            "tdocNumber": self.payload["tdocNumber"], "figures": []}))
        index = self.document / "figures/index.json"
        index.parent.mkdir(parents=True)
        index.symlink_to(outside)
        self.assertIn("file_unreadable_or_symlink", self.reasons(self.resolve()))
        index.unlink()
        index.parent.rmdir()
        index.parent.symlink_to(outside.parent, target_is_directory=True)
        result = self.resolve()
        self.assertIn("file_unreadable_or_symlink", self.reasons(result))
        self.assertFalse(result["indexes"])

    def test_exact_source_provenance_for_ts_tr_cr_and_email(self):
        for kind, suffix, doc_type in (("TS", "ts_sections", "TS"), ("TR", "tr_sections", "TR"),
                                       ("CR", "cr_chunks", "change-requests"), ("email", "email_chunks", None)):
            with self.subTest(kind=kind):
                base = (tree_path("corpus", wg="RAN1", track="email", slot="source", root=self.root)
                        if kind == "email" else tree_path("corpus", wg="RAN1", doc_type=doc_type,
                                                         slot="source", root=self.root))
                source = self.write(base / "fixture.json", b"synthetic original")
                relative = source.relative_to(self.root).as_posix()
                payload = {"sourceFiles": [relative], "sourceFile": source.name,
                           "password": "DO NOT COPY PRIVATE FIELD"}
                result = self.resolve("ran1_" + suffix, payload)
                self.assertEqual(result["state"], "resolved")
                self.assertEqual(len(result["files"]), 1)
                self.assertEqual(result["files"][0]["path"], relative)
                self.assertEqual(result["files"][0]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
                self.assertNotIn("PRIVATE FIELD", json.dumps(result))

    def test_tr_basename_uses_exact_axis_document_directory(self):
        source = self.write(tree_path("ontology_input", wg="RAN1", doc_type="TR", root=self.root)
                            / "38.999" / "38999-j00.docx", b"synthetic docx; no extraction")
        result = self.resolve("ran1_tr_sections", {"trNumber": "38.999", "sourceFile": source.name})
        self.assertEqual(result["state"], "resolved")
        self.assertEqual(result["files"][0]["path"], source.relative_to(self.root).as_posix())
        wrong = self.resolve("ran1_tr_sections", {"trNumber": "38.998", "sourceFile": source.name})
        self.assertEqual(wrong["state"], "unresolved")
        self.assertIn("file_missing", self.reasons(wrong))

    def test_missing_source_provenance_does_not_guess_from_spec_or_source_company(self):
        result = self.resolve("ran1_ts_sections", {"specNumber": "38.999", "source": ["PRIVATE COMPANY"]})
        self.assertEqual(result["state"], "unresolved")
        self.assertIn("source_provenance_missing", self.reasons(result))
        self.assertNotIn("PRIVATE COMPANY", json.dumps(result))

    def test_source_sha256_is_checked_and_mismatches_return_no_file(self):
        source = self.write(tree_path("corpus", wg="RAN1", doc_type="TS", slot="source", root=self.root)
                            / "fixture.docx", b"original bytes")
        reference = {"path": source.relative_to(self.root).as_posix(),
                     "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
        result = self.resolve("ran1_ts_sections", {"sourceFiles": [reference]})
        self.assertEqual(result["state"], "resolved")
        reference["sha256"] = "0" * 64
        result = self.resolve("ran1_ts_sections", {"sourceFiles": [reference]})
        self.assertFalse(result["files"])
        self.assertIn("source_sha256_mismatch", self.reasons(result))

    def test_source_outside_storage_hidden_files_and_urls_are_not_disclosed(self):
        outside = self.write(self.temporary / "SECRET-NAME.docx", b"outside")
        secret = self.write(self.root / ".env", b"SECRET=private")
        for value in (str(outside), str(secret), "README.md", "https://secret.example/private.docx",
                      "data/corpus/../../SECRET-NAME.docx"):
            with self.subTest(value=value):
                result = self.resolve("ran1_ts_sections", {"sourceFile": value})
                self.assertFalse(result["files"])
                rendered = json.dumps(result)
                self.assertNotIn("SECRET", rendered)
                self.assertNotIn("secret.example", rendered)

    def test_nonregular_source_and_cumulative_file_budget_are_refused(self):
        base = tree_path("corpus", wg="RAN1", doc_type="TS", slot="source", root=self.root)
        base.mkdir(parents=True)
        fifo = base / "pipe.json"
        os.mkfifo(fifo)
        result = self.resolve("ran1_ts_sections", {"sourceFile": fifo.relative_to(self.root).as_posix()})
        self.assertIn("not_a_regular_file", self.reasons(result))
        files = [self.write(base / name, b"four") for name in ("a.docx", "b.docx")]
        with patch.object(assets, "MAX_FILE_BYTES", 4), patch.object(assets, "MAX_TOTAL_BYTES", 7):
            result = self.resolve("ran1_ts_sections", {"sourceFiles": [p.relative_to(self.root).as_posix() for p in files]})
        self.assertEqual(result["state"], "partial")
        self.assertEqual(len(result["files"]), 1)
        self.assertIn("file_too_large", self.reasons(result))

    def test_unsupported_collection_and_malformed_provenance_are_explicit(self):
        self.assertIn("unsupported_logical_collection", self.reasons(self.resolve("ran1_other")))
        result = self.resolve("ran1_ts_sections", {"sourceFiles": {"not": "a list"}})
        self.assertEqual(result["state"], "unresolved")
        self.assertIn("invalid_source_provenance", self.reasons(result))


if __name__ == "__main__":
    unittest.main()
