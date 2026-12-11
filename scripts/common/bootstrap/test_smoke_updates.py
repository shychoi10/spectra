#!/usr/bin/env python3
"""Small offline regression fixtures; these never claim live P10/P11 success."""
from __future__ import annotations

from copy import deepcopy
from contextlib import redirect_stdout
import ast
import hashlib
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts/common/common"))
sys.path.insert(0, str(ROOT / "scripts/common"))
import collection_sources as sources
from common.phase1_identity import tdoc_ids as phase1_tdoc_ids
import smoke_updates as smoke


def fixture_profile():
    profile = json.loads((HERE / "config/smoke_manifest.json").read_text())
    meeting = "TSGR1_115"
    prefix = "data/corpus/tsg/RAN/formal/meetings/RAN1/source/" + meeting + "/"
    rows = []
    for kind, relative in [("meeting_list", "Docs/TDoc_List_Meeting_RAN1#115.xlsx"),
                           ("tdoc", "Docs/R1-2311456.zip"),
                           ("report", "Report/Final_Minutes_report_RAN1#115_v100.zip")]:
        rows.append({"kind": kind, "source_path": prefix + relative, "bytes": 3,
                     "sha256": hashlib.sha256(b"abc").hexdigest(),
                     "url": "https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/" + meeting + "/" + quote(relative)})
    profile["formal_samples"] = {"wg": "RAN1", "meeting": meeting,
                                  "meeting_id": "RAN1#115", "inputs": rows}
    return profile


class Response:
    status_code = 200

    def __init__(self, data, url):
        self.data = data
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield self.data


class UpdateContracts(unittest.TestCase):
    def setUp(self):
        # All fixture files disappear with this directory, including failure paths.
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-update-regression-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        temporary_root = patch.object(tempfile, "gettempdir", return_value=str(self.root))
        temporary_root.start()
        self.addCleanup(temporary_root.stop)

    def workbook(self, directory, number=1):
        from openpyxl import Workbook
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"TDoc_List_TSGR{number}_115.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["TDoc", "Title", "Source", "Type", "Agenda item", "TDoc Status",
                      "Spec", "Release", "Version", "Revised to"])
        sheet.append([f"R{number}-2500001", "Fixture", "Samsung Electronics", "Discussion", "1", "available",
                      "", "", "", ""])
        workbook.save(path)
        workbook.close()
        return path

    def identity_pipeline(self, number):
        path = ROOT / f"scripts/tsg/RAN/formal/RAN{number}/phase-10/pipelines/meeting_pipeline.py"
        wanted = {"_phase1_module", "_phase1_tdoc_ids", "_file_digest"}
        nodes = [node for node in ast.parse(path.read_text()).body
                 if isinstance(node, ast.FunctionDef) and node.name in wanted]
        self.assertEqual({node.name for node in nodes}, wanted)
        namespace = {"__file__": str(path), "Path": Path, "sys": sys,
                     "shutil": shutil, "hashlib": hashlib,
                     "logger": logging.getLogger(__name__), "_P1_IDS_CACHE": {},
                     "phase1_tdoc_ids": phase1_tdoc_ids}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    def test_actual_five_wg_identity_probes_work_before_company_catalog_exists(self):
        local_imports = ("tdoc_list_binding", "meeting_id", "date_swap", "submitter_roles")
        for number in range(1, 6):
            with self.subTest(wg=number):
                previous_path = sys.path[:]
                previous_modules = {name: sys.modules.pop(name, None) for name in local_imports}
                try:
                    namespace = self.identity_pipeline(number)
                    parser = namespace["_phase1_module"]()
                    source = self.workbook(self.root / f"RAN{number}", number)
                    original_bytes = source.read_bytes()
                    missing = self.root / f"absent-company-catalog-{number}"
                    with patch.object(parser, "INTERMEDIATE_DIR", missing), self.assertRaises(SystemExit):
                        parser.load_company_aliases()
                    namespace["_phase1_module"] = lambda: parser
                    with patch.object(parser, "load_company_aliases", side_effect=AssertionError("identity probe loaded company catalog")) as loader:
                        ids = namespace["_phase1_tdoc_ids"](source)
                    self.assertEqual(len(ids), 1)
                    self.assertTrue(any(f"R{number}-2500001" in value for value in ids))
                    loader.assert_not_called()
                    self.assertFalse(missing.exists())
                    self.assertEqual(source.read_bytes(), original_bytes)
                finally:
                    sys.path[:] = previous_path
                    for name, previous in previous_modules.items():
                        sys.modules.pop(name, None)
                        if previous is not None:
                            sys.modules[name] = previous

    def test_original_normalizer_publishes_real_company_mapping_after_identity_probe(self):
        previous_path = sys.path[:]
        try:
            namespace = self.identity_pipeline(1)
            parser = namespace["_phase1_module"]()
            source = self.workbook(self.root / "selected-workbook")
            identity = phase1_tdoc_ids(parser, source)
            path = ROOT / "scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/01_company_normalization.py"
            spec = importlib.util.spec_from_file_location("_update_real_company_normalizer", path)
            normalizer = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(normalizer)
            intermediate = self.root / "actual-normalization"
            # The production entry point loads a fresh parser after input probes.
            parser = namespace["_phase1_module"]()
            with patch.object(parser, "INTERMEDIATE_DIR", intermediate):
                with self.assertRaises(SystemExit):
                    parser.load_company_aliases()
                with patch.object(normalizer, "INPUT_DIR", source.parent), \
                        patch.object(normalizer, "INTERMEDIATE_DIR", intermediate), redirect_stdout(io.StringIO()):
                    normalizer.main(["--min-company-tdocs", "1"])
                mapping = parser.load_company_aliases()
                self.assertEqual(mapping["samsung electronics"], "Samsung")
                with redirect_stdout(io.StringIO()):
                    rows, _ = parser.process_file(source, mapping)
                self.assertEqual({row['@id'].split(':', 1)[-1] for row in rows}, identity)
                self.assertEqual(rows[0]["submittedBy"], ["tdoc:company/Samsung"])
                catalog = intermediate / "RAN1/phase-1/company_aliases_significant.json"
                self.assertTrue(json.loads(catalog.read_text())["Samsung"]["aliases"])
        finally:
            sys.path[:] = previous_path

    def selection(self, wg="RAN1"):
        meeting = "TSGR" + wg[-1] + "_115"
        relative = "Docs/R" + wg[-1] + "-2311456.zip"
        base = f"https://www.3gpp.org/ftp/tsg_ran/WG{wg[-1]}_RL{wg[-1]}/"
        value = {"schema": 1, "scope": "selected_files", "wg": wg,
                 "meeting": meeting, "files": [{"path": relative, "bytes": 3,
                     "sha256": hashlib.sha256(b"abc").hexdigest(),
                     "url": base + meeting + "/" + relative}]}
        return value, base, meeting

    def load(self, value, wg="RAN1", base=None, meeting=None):
        _, default_base, default_meeting = self.selection(wg)
        path = self.root / "sources.json"
        path.write_text(json.dumps(value))
        return sources.load_meeting_sources(path, wg=wg, meeting=meeting or default_meeting,
                                            base_url=base or default_base)

    def test_update_plan_and_input_scope(self):
        profile = fixture_profile()
        smoke.validate_profile(profile)
        planned = smoke.plan(profile)
        self.assertEqual(len(planned), 6)
        self.assertTrue(all(row["id"].startswith("updates.") for row in planned))
        self.assertEqual([row["id"] for row in planned if row["before_formal"]],
                         ["updates.prepare", "updates.p10.collect"])
        for mutate in [lambda p: p["formal_samples"].update(meeting_id="RAN1#116"),
                       lambda p: p["formal_samples"]["inputs"].append(p["formal_samples"]["inputs"][1]),
                       lambda p: p["formal_samples"]["inputs"][0].update(bytes=50 * 1024 * 1024),
                       lambda p: p["formal_samples"]["inputs"][0].update(url="http://www.3gpp.org/x")]:
            candidate = deepcopy(profile)
            mutate(candidate)
            with self.assertRaises(ValueError):
                smoke.validate_profile(candidate)

    def test_prepare_pins_exact_original_input_scope(self):
        config = self.root / smoke.P10 / "config/pipeline_config.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({"scope": {"wg": "RAN1"}}))
        receipt = smoke.run_step("updates.prepare", self.root, fixture_profile())
        self.assertEqual(receipt["selected_bytes"], 9)
        selected = json.loads((self.root / smoke.SOURCE_MANIFEST).read_text())
        self.assertEqual(self.load(selected)["scope"], "selected_files")
        actual = json.loads((self.root / smoke.CONFIG).read_text())
        self.assertEqual(actual["phase11"]["ts"]["scope_specs"], ["38.211"])
        self.assertEqual(set(actual["phase11"]["ts"]["pinned_archives"]), {"38.211"})

    def test_selection_identity_and_empty_duplicate_path_hash_guards_for_each_wg(self):
        for number in range(1, 6):
            wg = "RAN" + str(number)
            value, base, meeting = self.selection(wg)
            with self.subTest(wg=wg):
                self.assertEqual(self.load(value, wg=wg)["meeting"], meeting)
                negatives = []
                for key, bad in [("wg", "RAN9"), ("meeting", meeting + "../x"), ("files", [])]:
                    row = deepcopy(value);row[key] = bad;negatives.append(row)
                row = deepcopy(value);row["files"].append(row["files"][0]);negatives.append(row)
                for key, bad in [("path", "Docs/../escape.zip"), ("path", "/escape"),
                                 ("sha256", "g" * 64), ("bytes", 0),
                                 ("bytes", sources.MAX_FILE_BYTES + 1),
                                 ("url", "https://www.3gpp.org.evil/x")]:
                    row = deepcopy(value);row["files"][0][key] = bad;negatives.append(row)
                for bad in negatives:
                    with self.assertRaises(ValueError):self.load(bad, wg=wg)

    def test_original_downloader_cli_rejects_foreign_selection_before_collection_for_each_wg(self):
        value, _, _ = self.selection()
        value["wg"] = "RAN9"
        manifest = self.root / "rejected.json"
        manifest.write_text(json.dumps(value))
        for number in range(1, 6):
            path = ROOT / f"scripts/tsg/RAN/formal/RAN{number}/phase-10/data-collection/01_download_meeting.py"
            result = subprocess.run([sys.executable, "-B", str(path), f"TSGR{number}_115",
                                     "--wg", "RAN" + str(number), "--source-manifest", str(manifest),
                                     "--skip-report-check"], cwd=ROOT, capture_output=True, text=True,
                                    timeout=10, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("identity differs", result.stderr)
            self.assertNotIn("FTP 스캔", result.stdout)

    def test_selected_transfer_reuse_and_byte_hash_receipts(self):
        value, _, _ = self.selection()
        selection = self.load(value)
        session = Mock();session.get.return_value = Response(b"abc", selection["files"][0]["url"])
        target = self.root / "meeting"
        first = sources.collect_meeting_sources(selection, target, session)
        self.assertEqual(first["files"][0]["status"], "downloaded")
        self.assertFalse(first["whole_meeting_downloaded"])
        self.assertEqual(session.get.call_count, 1)
        kwargs = session.get.call_args.kwargs
        self.assertTrue(kwargs["verify"])
        self.assertFalse(kwargs["allow_redirects"])
        second = sources.collect_meeting_sources(selection, target, session)
        self.assertEqual(second["files"][0]["status"], "verified_existing")
        self.assertEqual(session.get.call_count, 1)

    def test_dry_run_has_zero_get_and_zero_downloaded_files(self):
        value, _, _ = self.selection()
        session = Mock()
        actual = sources.collect_meeting_sources(self.load(value), self.root / "meeting", session, dry_run=True)
        self.assertEqual(actual["files"][0]["status"], "planned")
        session.get.assert_not_called()
        self.assertFalse((self.root / "meeting").exists())

    def test_transfer_uses_requests_canonical_url(self):
        value, _, _ = self.selection()
        pin = value["files"][0]
        requested_url = pin["url"].replace("/Docs/", "/%44ocs%2f")
        response_url = pin["url"].replace("/Docs/", "/Docs%2F")
        session = Mock()
        session.get.return_value = Response(b"abc", response_url)
        target = self.root / "body.zip"
        sources.download_verified(session, requested_url, target, pin)
        self.assertEqual(target.read_bytes(), b"abc")
        self.assertEqual(session.get.call_args.args[0], requested_url)

    def test_transfer_overflow_hash_failure_and_symlink_preserve_original(self):
        value, _, _ = self.selection()
        pin = value["files"][0]
        target = self.root / "body.zip"
        for invalid in [b"abcd", b"abd", b"ab"]:
            target.write_bytes(b"old")
            session = Mock();session.get.return_value = Response(invalid, pin["url"])
            with self.assertRaises(ValueError):sources.download_verified(session, pin["url"], target, pin)
            session.get.assert_called_once()
            self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(list(self.root.glob(".pinned-*")), [])
        linked = self.root / "linked"
        linked.symlink_to(target)
        with self.assertRaises(ValueError):sources.download_verified(Mock(), pin["url"], linked, pin)

    def test_archive_contracts_include_multipart_and_reject_foreign_or_unbounded(self):
        pin = {"filename": "38101-1-j50.zip", "bytes": 3, "sha256": "a" * 64}
        sources.validate_archive_pins({"38.101-1": pin}, specs=["38.101-1"])
        for bad in [{"38.211": pin}, {"38.101-1": dict(pin, filename="../x.zip")},
                    {"38.101-1": dict(pin, sha256="bad")}, {"38.101-1": dict(pin, bytes=True)}]:
            with self.assertRaises(ValueError):sources.validate_archive_pins(bad)

    def test_actual_scanner_pinned_selection_and_zip_extraction_for_each_wg(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("38211-j50.docx", b"offline fixture body")
        payload = archive.getvalue()
        pin = {"filename": "38211-j50.zip", "bytes": len(payload),
               "sha256": hashlib.sha256(payload).hexdigest()}
        for number in range(1, 6):
            wg = "RAN" + str(number)
            path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-11/core/ftp_scanner.py"
            name = "_smoke_update_scanner_" + wg
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec);sys.modules[name] = module
            previous = sys.path[:]
            try:
                spec.loader.exec_module(module)
                scanner = module.FTPScanner("https://www.3gpp.org/ftp/Specs/archive/38_series",
                                            pinned_archives={"38.211": pin})
                self.addCleanup(scanner.close)
                scanner._fetch_directory = Mock(return_value=["38211-j50.zip", "38211-j99.zip"])
                scan = scanner.scan_versions(["38.211"], {})
                self.assertEqual(scan[0].zip_filename, "38211-j50.zip")
                scanner._fetch_directory.reset_mock()
                with self.assertRaises(ValueError):scanner.scan_versions(["38.212"], {})
                scanner._fetch_directory.assert_not_called()
                scanner._session.close()
                scanner._session = Mock()
                scanner._session.get.side_effect = lambda url, **_kwargs: Response(payload, url)
                dest = self.root / wg
                result = scanner.download_and_extract("38.211", "38211-j50.zip", dest)
                self.assertEqual(result["status"], "SUCCESS", result)
                self.assertEqual((dest / "38211-j50.docx").read_bytes(), b"offline fixture body")
                self.assertEqual(result["source"]["sha256"], pin["sha256"])
                scanner._session.get.reset_mock()
                result = scanner.download_and_extract("38.211", "38211-j99.zip", dest)
                self.assertEqual(result["status"], "FAILED")
                scanner._session.get.assert_not_called()
            finally:
                sys.path[:] = previous
                sys.modules.pop(name, None)

    def test_selected_completion_cannot_skip_whole_meeting_auto_discovery_for_each_wg(self):
        for number in range(1, 6):
            wg = "RAN" + str(number)
            path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-10/core/config_loader.py"
            name = "_smoke_update_state_" + wg
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec);sys.modules[name] = module
            previous = sys.path[:]
            try:
                with patch("dotenv.load_dotenv"):
                    spec.loader.exec_module(module)
                selected_id, full_id = wg + "#115", wg + "#116"
                state_path = self.root / (wg + "-state.json")
                state_path.write_text(json.dumps({"processed_meetings": [selected_id, full_id],
                    "meeting_details": {
                        selected_id: {"status": "completed", "tasks_completed": [1, 2, 3, 4],
                                      "task_results": {"task_1": {"collection_scope": "selected_files"}}},
                        full_id: {"status": "completed", "tasks_completed": [1, 2, 3, 4],
                                  "task_results": {"task_1": {"transformed_files": 5}}}}}))
                state = module.StateManager(state_path)
                self.assertEqual(state.get_processed_meetings(), [full_id])
                # The original Task API replaces Task-1 metrics after a real full collection.
                state.complete_task(selected_id, 1, {"transformed_files": 5})
                state.complete_meeting(selected_id)
                self.assertEqual(state.get_processed_meetings(), [selected_id, full_id])
                # Old e-meeting aliases receive the same guard.
                data = json.loads(state_path.read_text())
                data["meeting_details"][selected_id]["task_results"]["task_1"] = {
                    "collection": {"scope": "selected_files"}}
                data["processed_meetings"] = [selected_id + "-e", full_id]
                state_path.write_text(json.dumps(data))
                self.assertEqual(module.StateManager(state_path).get_processed_meetings(), [full_id])
            finally:
                sys.path[:] = previous
                sys.modules.pop(name, None)

    def test_post_cq_cannot_pass_missing_duplicate_or_failed_rows(self):
        rows = [{"cq_id": name, "passed": True, "value": 1} for name in smoke.P10_CQS]
        receipt = smoke._cq_receipt({"cq_results": rows}, smoke.P10_CQS)
        self.assertEqual(len(receipt["measured"]), 13)
        for bad in [rows[:-1], rows + [rows[0]], [dict(row, passed=False) for row in rows]]:
            with self.assertRaises(ValueError):smoke._cq_receipt({"cq_results": bad}, smoke.P10_CQS)

    def test_post_cq_requires_actual_sample_populations_in_both_original_formats(self):
        for expected, population_id, status in [(smoke.P10_CQS, "CQ-V1", None),
                                                 (smoke.TS_CQS, "CQ-TS-V1", "")]:
            rows = [{"cq_id": name, "passed": True, "value": 1} for name in expected]
            if status is not None:
                for row in rows:
                    row["status"] = status
            actual = smoke._cq_receipt({"cq_results": rows}, expected)
            self.assertEqual(actual["populations"][population_id], 1)
            for change in ({"value": 0}, {"value": True}, {"value": "1"}, {"value": None},
                           {"status": "SKIP"}, {"status": "FAIL"}):
                changed = deepcopy(rows)
                next(row for row in changed if row["cq_id"] == population_id).update(change)
                with self.subTest(population=population_id, change=change), self.assertRaises(ValueError):
                    smoke._cq_receipt({"cq_results": changed}, expected)
            for invalid in [rows[:-1] + [None], [dict(row, status="SKIP") for row in rows]]:
                with self.assertRaises(ValueError):
                    smoke._cq_receipt({"cq_results": invalid}, expected)

    def test_update_task_metrics_accept_idempotent_reuse_and_require_actual_work(self):
        p10 = {"metrics": {
            "task_1": {"collection_scope": "selected_files"},
            "task_2": {"total_nodes": 4, "total_relationships": 3, "new_nodes": 0},
            "task_3": {"agreements": 1, "conclusions": 0, "working_assumptions": 0},
            "task_4": {"input_chunks": 2, "upserted_points": 0, "skipped_points": 2,
                       "collection_total": 2, "embed_failed": 0}}}
        p11 = {"metrics": {
            "TS-0": {"collected": [{"spec": "38.211"}]},
            "TS-1": {"status": "SUCCESS", "processed_specs": ["38.211"],
                     "failed_specs": [], "skipped_specs": [], "kg_sections_created": 2},
            "TS-2": {"status": "SUCCESS", "processed_specs": ["38.211"],
                     "failed_specs": [], "skipped_specs": [], "vdb_points_created": 2,
                     "embedding_failures": 0},
            "TS-3": {"status": "SUCCESS"}}}
        mutations = [
            (p10, "p10", "task_2", "total_nodes", 0),
            (p10, "p10", "task_2", "total_relationships", 0),
            (p10, "p10", "task_3", "agreements", 0),
            (p10, "p10", "task_4", "input_chunks", 0),
            (p10, "p10", "task_4", "skipped_points", 0),
            (p10, "p10", "task_4", "collection_total", 0),
            (p10, "p10", "task_4", "embed_failed", 1),
            (p10, "p10", "task_4", "input_chunks", True),
            (p11, "p11", "TS-1", "processed_specs", []),
            (p11, "p11", "TS-1", "kg_sections_created", 0),
            (p11, "p11", "TS-2", "vdb_points_created", 0),
            (p11, "p11", "TS-2", "failed_specs", ["38.211"]),
            (p11, "p11", "TS-2", "status", "NO_DATA"),
            (p11, "p11", "TS-2", "embedding_failures", 1),
            *[(p11, "p11", "TS-3", "status", status)
              for status in (None, "FAILED", "SKIPPED", "NO_DATA")],
        ]
        for report, phase in [(p10, "p10"), (p11, "p11")]:
            self.assertIs(smoke._task_metrics(report, phase), report["metrics"])
            for task in report["metrics"]:
                changed = deepcopy(report)
                changed["metrics"][task] = {}
                with self.subTest(phase=phase, empty_task=task), self.assertRaises(ValueError):
                    smoke._task_metrics(changed, phase)
        for report, phase, task, key, value in mutations:
            changed = deepcopy(report)
            changed["metrics"][task][key] = value
            with self.subTest(phase=phase, task=task, key=key, value=value), self.assertRaises(ValueError):
                smoke._task_metrics(changed, phase)


if __name__ == "__main__":
    unittest.main()
