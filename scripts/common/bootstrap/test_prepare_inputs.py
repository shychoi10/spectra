#!/usr/bin/env python3
"""test_prepare_inputs.py — 원본 자료→파싱 입력 준비와 최초 CR 수용을 임시 fixture로 검사한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3
Ontology: Phase-1/2/5 파일 입력 및 기존 CR 완결 계약
Cycle: 사내 설치 준비
배경: 네트워크·서비스·실제 DB 없이 파일 인계의 성공/거절 경로를 확인한다.
사용: PYTHONDONTWRITEBYTECODE=1 python3 scripts/common/bootstrap/test_prepare_inputs.py
LLM 호출: 없음
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_inputs as prep
import stage_graph as sg
import check_input_stage_order as input_order
import check_stage_graph as stage_check


def document(path: Path, spec="38.889", kind="TR", version="19.0.0", release=19,
             title="Fixture title") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    for text in (f"3GPP {kind} {spec} V{version}", "Technical Report" if kind == "TR" else "Technical Specification",
                 "3rd Generation Partnership Project;", "Technical Specification Group Radio Access Network;",
                 "NR;", title, f"(Release {release})"):
        doc.add_paragraph(text)
    doc.add_heading("1 Scope", level=1)
    doc.add_paragraph("Fixture scope text.")
    doc.save(path)
    return path


def mapping(root: Path, specs=None):
    target = root / "data/inventory/RAN/wg_spec_mapping.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(specs or {"RAN1": {"TS": [], "TR": ["38.889"]}}))


class InputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meeting_module = prep.load_module(
            prep.PROJECT_ROOT / "scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py",
            "_bootstrap_meeting_test")
        # 실제 crawler는 import 시 정본 매핑을 요구한다. 호스트 data/ 대신 격리된
        # git root에 동일 소스와 최소 매핑 fixture를 두어 production guard를 그대로 검증한다.
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.crawler_fixture_root = Path(temporary.name)
        (cls.crawler_fixture_root / ".git").mkdir()
        source = prep.PHASE0 / "crawl_by_spec.py"
        isolated = cls.crawler_fixture_root / source.relative_to(prep.PROJECT_ROOT)
        isolated.parent.mkdir(parents=True)
        isolated.write_bytes(source.read_bytes())
        mapping(cls.crawler_fixture_root, {"RAN1": {"TS": ["38.211"], "TR": []}})
        original_path = sys.path.copy()
        try:
            cls.crawler = prep.load_module(isolated, "_bootstrap_cr_test")
        finally:
            sys.path[:] = original_path

    def test_cr_mapping_uses_fixture_and_missing_mapping_still_stops(self):
        self.assertEqual(self.crawler.PROJECT_ROOT, self.crawler_fixture_root)
        self.assertEqual(self.crawler.WG_SPECS, {"RAN1": ["38.211"]})
        with patch.object(self.crawler, "MAPPING_JSON", self.root / "absent-mapping.json"):
            with self.assertRaises(SystemExit):
                self.crawler._load_wg_specs()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def tr_document(self, filename="38889-j00.docx"):
        return document(self.root / prep.FORMAL / "TR/RAN1/source/38.889" / filename)

    def meeting(self, folder="TSGR1_123"):
        report = self.root / prep.FORMAL / "meetings/RAN1/derived" / folder / "Report"
        report.mkdir(parents=True)
        book = Workbook()
        sheet = book.active
        sheet.title = "TDoc_List"
        sheet.append(["TDoc", "Title", "Source", "Type", "Agenda item", "TDoc Status"])
        sheet.append(["R1-2500001", "Fixture contribution", "Example Co", "Discussion", "1", "available"])
        book.save(report / "TDoc_List_Final.xlsx")
        doc = Document()
        doc.add_paragraph("Final meeting report RAN1 #123")
        doc.add_paragraph("R1-2500001")
        doc.save(report / "RAN1_123_final_report.docx")
        source = self.root / prep.FORMAL / "meetings/RAN1/source"
        source.mkdir(parents=True, exist_ok=True)
        (source / "meeting_list.txt").write_text(folder + "\n")
        return report

    def test_real_phase10_promotion_produces_consumable_names_and_exact_bytes(self):
        source = self.meeting()
        real_loader = self.meeting_module._phase1_module
        def no_existing_aliases():
            parser = real_loader()
            parser.load_company_aliases = lambda: (_ for _ in ()).throw(AssertionError("host aliases accessed"))
            return parser
        with patch.object(self.meeting_module, "PROJECT_ROOT", self.root), \
                patch.object(self.meeting_module, "_phase1_module", side_effect=no_existing_aliases):
            result = prep.prepare_meetings(self.root, "RAN1", module=self.meeting_module)
        self.assertEqual(len(result["outputs"]), 2)
        target = self.root / prep.INPUT / "meetings/RAN1"
        tdoc = target / "TDoc_List/TDoc_List_TSGR1_123.xlsx"
        with prep.identity_only_probes(self.meeting_module):
            self.assertGreater(self.meeting_module._phase1_tdoc_yield(tdoc), 0)
        self.assertEqual(prep.digest(tdoc), prep.digest(source / "TDoc_List_Final.xlsx"))
        self.assertEqual(prep.digest(target / "Final_Report/Final_Report_RAN1-123.docx"),
                         prep.digest(source / "RAN1_123_final_report.docx"))

    def test_all_meetings_are_preflighted_before_any_copy(self):
        self.meeting()
        source = self.root / prep.FORMAL / "meetings/RAN1/source/meeting_list.txt"
        source.write_text("TSGR1_123\nTSGR1_124\n")
        (self.root / prep.FORMAL / "meetings/RAN1/derived/TSGR1_124").mkdir()
        with patch.object(self.meeting_module, "PROJECT_ROOT", self.root):
            with self.assertRaises(ValueError):
                prep.prepare_meetings(self.root, "RAN1", module=self.meeting_module)
        self.assertFalse((self.root / prep.INPUT / "meetings/RAN1").exists())

    def test_tdoc_only_promotion_uses_real_list_without_final_report(self):
        source = self.meeting()
        (source / "RAN1_123_final_report.docx").unlink()
        with patch.object(self.meeting_module, "PROJECT_ROOT", self.root):
            result = prep.prepare_meetings(self.root, "RAN1", module=self.meeting_module,
                                          require_final_report=False)
        self.assertEqual(len(result["outputs"]), 1)
        self.assertEqual(len(result["meetings"][0]["selected_sources"]), 1)
        target = self.root / prep.INPUT / "meetings/RAN1"
        self.assertFalse((target / "Final_Report").exists())
        self.assertEqual(prep.digest(target / "TDoc_List/TDoc_List_TSGR1_123.xlsx"),
                         prep.digest(source / "TDoc_List_Final.xlsx"))

    def test_full_promotion_still_requires_final_report(self):
        source = self.meeting()
        (source / "RAN1_123_final_report.docx").unlink()
        with patch.object(self.meeting_module, "PROJECT_ROOT", self.root):
            with self.assertRaisesRegex(ValueError, "사전 검사"):
                prep.prepare_meetings(self.root, "RAN1", module=self.meeting_module)
        self.assertFalse((self.root / prep.INPUT / "meetings/RAN1").exists())

    def test_scope_cannot_escape_source_tree(self):
        source = self.root / prep.FORMAL / "meetings/RAN1/source"
        source.mkdir(parents=True)
        (source / "meeting_list.txt").write_text("../outside\n")
        with self.assertRaises(ValueError):
            prep.selected_meetings(self.root, "RAN1")

    def test_tr_uses_spec_directories_and_preserves_original_sha(self):
        mapping(self.root)
        source = self.tr_document()
        before = prep.digest(source)
        report = prep.prepare_tr(self.root, "RAN1")
        target = self.root / prep.INPUT / "TR/RAN1/38.889/38889-j00.docx"
        self.assertEqual(prep.digest(target), before)
        self.assertEqual(prep.digest(source), before)
        self.assertEqual(report["missing_flat_specs"], [])
        self.assertEqual(report["documents"][0]["source"]["sha256"], before)

    def test_doc_named_ooxml_is_converted_without_soffice_or_source_change(self):
        mapping(self.root)
        source = self.tr_document("38889-j00.doc")
        before = prep.digest(source)
        with patch.object(prep.subprocess, "run", side_effect=AssertionError("no conversion process")):
            report = prep.prepare_tr(self.root, "RAN1")
        self.assertEqual(prep.digest(source), before)
        self.assertEqual(report["documents"][0]["document"]["path"],
                         "data/corpus/tsg/RAN/formal/TR/RAN1/derived/38.889/38889-j00.docx")

    def test_tr_failed_replacement_preserves_previous_input_and_receipt(self):
        mapping(self.root)
        self.tr_document()
        prep.prepare_tr(self.root, "RAN1")
        target = self.root / prep.INPUT / "TR/RAN1/38.889/38889-j00.docx"
        receipt = self.root / prep.EVIDENCE / "tr-RAN1.json"
        previous, previous_receipt = target.read_bytes(), receipt.read_bytes()
        document(self.root / prep.FORMAL / "TR/RAN1/source/38.889/38889-j00.docx",
                 title="Updated fixture")
        with patch.object(prep.os, "replace", side_effect=OSError("fixture interrupted")):
            with self.assertRaises(OSError):
                prep.prepare_tr(self.root, "RAN1")
        self.assertEqual(target.read_bytes(), previous)
        self.assertEqual(receipt.read_bytes(), previous_receipt)
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_tr_fixed_temporary_symlink_is_preserved(self):
        mapping(self.root)
        source = self.tr_document()
        target = self.root / prep.INPUT / "TR/RAN1/38.889/38889-j00.docx"
        target.parent.mkdir(parents=True)
        external = self.root / "preserved.txt"
        external.write_bytes(b"preserved fixture\n")
        temporary = target.with_name(f".{target.name}.tmp")
        temporary.symlink_to(external)
        prep.prepare_tr(self.root, "RAN1")
        self.assertEqual(target.read_bytes(), source.read_bytes())
        self.assertEqual(external.read_bytes(), b"preserved fixture\n")
        self.assertTrue(temporary.is_symlink())

    def test_unmanaged_tr_is_not_overwritten(self):
        mapping(self.root)
        self.tr_document()
        target = document(self.root / prep.INPUT / "TR/RAN1/38.889/38889-j00.docx", title="Previous unmanaged")
        before = target.read_bytes()
        with self.assertRaises(ValueError):
            prep.prepare_tr(self.root, "RAN1")
        self.assertEqual(target.read_bytes(), before)

    def test_managed_tr_replacement_removes_only_previous_copy(self):
        mapping(self.root)
        old = self.tr_document()
        prep.prepare_tr(self.root, "RAN1")
        # update_tr replaces its latest flat source set; the preparation owns only its input copies.
        old.unlink()
        new = self.tr_document("38889-k00.docx")
        prep.prepare_tr(self.root, "RAN1")
        target = self.root / prep.INPUT / "TR/RAN1/38.889"
        self.assertEqual([p.name for p in target.glob("*.docx")], [new.name])
        self.assertTrue(new.exists())

    def test_missing_tr_specs_remain_explicit(self):
        mapping(self.root, {"RAN1": {"TS": [], "TR": ["38.889", "38.818"]}})
        self.tr_document()
        result = prep.prepare_tr(self.root, "RAN1")
        self.assertEqual(result["missing_flat_specs"], ["38.818"])

    def test_titles_are_regenerated_from_literal_cover_with_provenance(self):
        mapping(self.root)
        source = self.tr_document()
        report = prep.prepare_titles(self.root)
        target = json.loads((self.root / "ontology/input/spec_titles.json").read_text())
        self.assertEqual(target["specs"], {"38.889": "NR; Fixture title"})
        self.assertEqual(report["entries"]["38.889"]["document"]["sha256"], prep.digest(source))
        prep.prepare_titles(self.root)  # only this producer's unchanged output can be updated

    def test_cover_identity_and_ts_release_are_verified(self):
        path = document(self.root / "wrong.docx", spec="38.888")
        with self.assertRaises(ValueError):
            prep.cover_metadata(path, "TR", "38.889")
        path = document(self.root / "wrong-release.docx", kind="TS", version="18.0.0", release=19)
        with self.assertRaises(ValueError):
            prep.cover_metadata(path, "TS", "38.889")

    def test_unmanaged_spec_titles_are_not_overwritten(self):
        mapping(self.root)
        self.tr_document()
        path = self.root / "ontology/input/spec_titles.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"specs":{"38.889":"Existing"}}')
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            prep.prepare_titles(self.root)
        self.assertEqual(path.read_bytes(), before)

    def cr_rows(self, number="0001"):
        return [{"spec_number": "38.211", "cr_number": number, "revision": "-", "target_release": "Rel-19"}]

    def cr_patch(self, batches, statuses=None):
        crawler = self.crawler
        current = iter(copy.deepcopy(batches))
        def fetch(wg, release):
            crawler.LAST_SPEC_STATUS.clear()
            crawler.LAST_SPEC_STATUS.update(statuses or {"38.211": {"status": "complete", "rows": 1, "pager_total": 1}})
            return next(current)
        return fetch

    def test_cr_first_seed_requires_two_complete_identical_passes(self):
        fetch = self.cr_patch([self.cr_rows(), self.cr_rows()])
        with patch.object(self.crawler, "PROJECT_ROOT", self.root), patch.object(self.crawler, "WG_SPECS", {"RAN1": ["38.211"]}), \
                patch.object(self.crawler, "fetch_release", side_effect=fetch) as called:
            report = prep.prepare_cr(self.root, "RAN1", releases=["Rel-19"], accept_first=True, crawler=self.crawler)
        self.assertEqual(called.call_count, 2)
        self.assertEqual(report["releases"][0]["independent_passes"], 2)
        self.assertEqual(report["releases"][0]["status"], "accepted")
        self.assertTrue((self.root / prep.FORMAL / "change-requests/RAN1/source/Rel-19/metadata/cr_list.csv").exists())

    def test_cr_first_seed_disagreement_never_writes(self):
        fetch = self.cr_patch([self.cr_rows(), self.cr_rows("0002")])
        with patch.object(self.crawler, "PROJECT_ROOT", self.root), patch.object(self.crawler, "WG_SPECS", {"RAN1": ["38.211"]}), \
                patch.object(self.crawler, "fetch_release", side_effect=fetch):
            with self.assertRaises(ValueError):
                prep.prepare_cr(self.root, "RAN1", releases=["Rel-19"], accept_first=True, crawler=self.crawler)
        self.assertFalse(list(self.root.rglob("cr_list.csv")))

    def test_cr_unconfirmed_or_partial_spec_is_rejected(self):
        for status in ({"status": "unconfirmed_empty", "rows": 0, "pager_total": None},
                       {"status": "complete", "rows": True, "pager_total": 1},
                       {"status": "complete", "rows": 1, "pager_total": True},
                       {"status": "complete", "rows": -1, "pager_total": -1},
                       {"status": "complete", "rows": 1, "pager_total": 2},
                       {"status": "complete", "rows": 2, "pager_total": 2}):
            with self.subTest(status=status):
                with patch.object(self.crawler, "WG_SPECS", {"RAN1": ["38.211"]}), \
                        patch.object(self.crawler, "LAST_SPEC_STATUS", {"38.211": status}):
                    with self.assertRaises(ValueError):
                        prep.validate_cr_batch(self.crawler, "RAN1", "Rel-19", self.cr_rows())

    def test_cr_existing_key_loss_protection_remains(self):
        with patch.object(self.crawler, "PROJECT_ROOT", self.root), patch.object(self.crawler, "WG_SPECS", {"RAN1": ["38.211"]}):
            target = self.crawler.release_csv_path("RAN1", "Rel-19")
            self.crawler.write_release_csv(self.cr_rows(), target, accept_first_seed=True)
            before = target.read_bytes()
            with patch.object(self.crawler, "fetch_release", side_effect=self.cr_patch([self.cr_rows("0002")])):
                with self.assertRaises(RuntimeError):
                    prep.prepare_cr(self.root, "RAN1", releases=["Rel-19"], accept_first=True, crawler=self.crawler)
            self.assertEqual(target.read_bytes(), before)

    def test_cr_no_implicit_first_seed_acceptance(self):
        with patch.object(self.crawler, "PROJECT_ROOT", self.root), patch.object(self.crawler, "fetch_release") as called:
            with self.assertRaises(ValueError):
                prep.prepare_cr(self.root, "RAN1", releases=["Rel-19"], crawler=self.crawler)
        called.assert_not_called()


class StageOrderTests(unittest.TestCase):
    def test_checker_rejects_early_neo4j_and_missing_promotion(self):
        steps = sg.expand(sg.load())
        self.assertEqual(input_order.validate(steps), [])
        neo4j = next(step for step in steps if step.key == "infra.neo4j@RAN1")
        early = [neo4j] + [step for step in steps if step is not neo4j]
        self.assertTrue(any("infra.neo4j@RAN1" in error for error in input_order.validate(early)))
        missing = [step for step in steps if step.key != "p0.prepare.tr@TSG_RAN"]
        self.assertTrue(any("p0.prepare.tr@TSG_RAN" in error for error in input_order.validate(missing)))

    def test_bootstrap_file_and_neo4j_dependencies(self):
        steps = sg.expand(sg.load())
        order = {step.key: i for i, step in enumerate(steps)}
        for wg in prep.WGS:
            with self.subTest(wg=wg):
                self.assertLess(order[f"p0.prepare.meetings@{wg}"], order[f"p1.jsonld.company@{wg}"])
                self.assertLess(order[f"p0.prepare.titles@common"], order[f"p1.jsonld.reference@{wg}"])
                self.assertLess(order[f"p1.jsonld.validate@{wg}"], order[f"infra.neo4j@{wg}"])
                self.assertLess(order[f"infra.neo4j@{wg}"], order[f"p1.load@{wg}"])
                self.assertLess(order[f"p0.prepare.tr@{wg}"], order[f"p5.parse@{wg}"])
        self.assertLess(order["p5.tsgran.jsonld@TSG_RAN"], order["infra.neo4j.tsgran@TSG_RAN"])
        self.assertLess(order["infra.neo4j.tsgran@TSG_RAN"], order["p5.tsgran.load@TSG_RAN"])
        self.assertLess(order["infra.qdrant@common"], order["p5.tsgran.impact_evidence@TSG_RAN"])
        for step in steps:
            if step.stage_id.startswith("p0.prepare.") or step.stage_id == "p0.cr.crawl":
                self.assertTrue(step.outputs, step.key)
                self.assertEqual(stage_check.check_args(step), [], step.key)


if __name__ == "__main__":
    unittest.main()
