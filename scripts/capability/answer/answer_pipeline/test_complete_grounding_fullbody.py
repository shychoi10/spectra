#!/usr/bin/env python3
"""실제 grounding 기록 경로를 작은 ledger와 모형 본문으로 검증한다."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock


audit = SimpleNamespace(
    _LEDGER_MARKERS=(), _LEDGER_NULL_CHUNK={"-"},
    _slice_heading_block=lambda text, markers: text,
    _parse_ledger_rows=lambda text: [["claim", "fixture-id", "new source evidence", "direct"]],
    _clean_cell=lambda text: text,
    _retrieval_body_observations=lambda log: {},
    _chunk_collection_map=lambda log: {"fixture-id": "fixture_chunks"},
    _ledger_status_is_direct=lambda status: status == "direct",
    _span_in_body=lambda span, body, **kwargs: span in body,
    _qdrant_fullbody=lambda *args: "new source evidence\n",
)
spec = importlib.util.spec_from_file_location(
    "spectra_grounding_offline", Path(__file__).with_name("complete_grounding_fullbody.py"))
grounding = importlib.util.module_from_spec(spec)
with mock.patch.dict(sys.modules, {"audit_answer": audit}), \
        mock.patch("urllib.request.urlopen", side_effect=AssertionError("no HTTP")):
    spec.loader.exec_module(grounding)


class GroundingPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-grounding-output-")
        self.addCleanup(temporary.cleanup)
        self.case = Path(temporary.name)
        self.log = self.case / "retrieval_log.json"
        self.original = {"case": "fixture", "grounding_fullbody": {
            "chunks": [{"chunkId": "previous", "text": "previous evidence"}]}}
        self.log.write_text(json.dumps(self.original) + "\n")
        self.log.chmod(0o640)
        (self.case / "fixture_audit_trail.md").write_text("fixture ledger")
        self.before = {p.name: p.read_bytes() for p in self.case.iterdir()}

    def test_actual_process_merges_and_preserves_previous_chunk(self):
        self.assertEqual(grounding.process_case(self.case)[0], "ok")
        stored = json.loads(self.log.read_text())
        chunks = stored["grounding_fullbody"]["chunks"]
        self.assertEqual(chunks[0], self.original["grounding_fullbody"]["chunks"][0])
        self.assertEqual(chunks[1]["text"], "new source evidence\n")
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o640)

    def test_fsync_and_replace_failure_preserve_existing_log_without_staging_files(self):
        from common import atomic_io
        for operation in ("fsync", "replace"):
            with self.subTest(operation=operation), mock.patch.object(
                    atomic_io.os, operation, side_effect=OSError("synthetic failure")), self.assertRaises(OSError):
                grounding.process_case(self.case)
            self.assertEqual({p.name: p.read_bytes() for p in self.case.iterdir()}, self.before)

    def test_dry_run_does_not_write(self):
        self.assertEqual(grounding.process_case(self.case, dry_run=True)[0], "ok")
        self.assertEqual({p.name: p.read_bytes() for p in self.case.iterdir()}, self.before)

    def test_span_cannot_cross_two_retained_body_observations(self):
        with mock.patch.object(audit, "_retrieval_body_observations", return_value={
                "fixture-id": ["new source", "evidence"]}), \
                mock.patch.object(audit, "_qdrant_fullbody", return_value="new source") as fetch:
            status, _ = grounding.process_case(self.case)
        self.assertEqual(status, "refuse")
        fetch.assert_called_once_with("fixture-id", "fixture_chunks")
        self.assertEqual({p.name: p.read_bytes() for p in self.case.iterdir()}, self.before)

    def test_complete_retained_observation_skips_live_fetch_and_writes(self):
        with mock.patch.object(audit, "_retrieval_body_observations", return_value={
                "fixture-id": ["an unrelated body", "new source evidence"]}), \
                mock.patch.object(audit, "_qdrant_fullbody") as fetch:
            self.assertEqual(grounding.process_case(self.case)[0], "skip")
        fetch.assert_not_called()
        self.assertEqual({p.name: p.read_bytes() for p in self.case.iterdir()}, self.before)

    def test_no_direct_rows_is_reported_as_no_adjudication(self):
        with mock.patch.object(audit, "_ledger_status_is_direct", return_value=False), \
                mock.patch.object(audit, "_qdrant_fullbody") as fetch:
            status, detail = grounding.process_case(self.case)
        self.assertEqual(status, "skip")
        self.assertIn("검사 대상 0건", detail)
        fetch.assert_not_called()
        self.assertEqual({p.name: p.read_bytes() for p in self.case.iterdir()}, self.before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
