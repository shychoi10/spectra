#!/usr/bin/env python3
"""test_fresh_domain_vocabulary.py — 입력 자료의 범위와 새 도메인 사전 생산을 검증한다.

Spec: docs/common/process/internal_deployment_readiness.md 원본 자료에서 재구축.
Ontology: 현 Section/CR/TR 파서·JSON-LD 및 도메인 사전 스키마.
Cycle: 임시 설치에서 01 → 02 → 03 → 04 → 05 → 08.
배경: 배포에 과거 추출 사전을 포함하지 않아도 수동 의미필드를 유지해야 한다.
사용: python3 -m unittest discover -s scripts/tsg/RAN/domain-vocab -p test_fresh_domain_vocabulary.py -v
LLM 호출: 없음. 네트워크·서비스 호출 없음. 파일 쓰기는 임시 디렉토리만 사용.
"""
from __future__ import annotations

import contextlib
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / ".git").exists())
sys.path.insert(0, str(HERE))
import curated_vocabulary as curated
import phase3_sections as sections
import atomic_io


def load_module(name):
    path = HERE / name
    spec = importlib.util.spec_from_file_location("fixture_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EXTRACT = load_module("01_extract_section_domains.py")
CR = load_module("02_extract_cr_domains.py")
TR = load_module("03_extract_tr_domains.py")
MERGE = load_module("04_merge_domain_synonyms.py")
VALIDATE = load_module("05_validate_mapping.py")
MERGE_WGS = load_module("08_merge_wg_synonyms.py")
AUDIT = load_module("audit_capability_mapping_coverage.py")
BASE_TRANSFER = load_module("apply_base_to_ran.py")


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class FreshVocabularyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for module in (curated, sections, EXTRACT, CR, TR, MERGE, VALIDATE):
            self.stack.enter_context(patch.object(module, "PROJECT_ROOT", self.root))
        self.stack.enter_context(patch.object(curated.axis, "tree_path", self.tree))
        self.stack.enter_context(patch.object(MERGE_WGS, "WG_CONFIG_ROOT", self.root / "ontology/config/tsg/RAN/formal"))
        self.stack.enter_context(patch.object(MERGE_WGS, "OUTPUT_FILE", self.root / "ontology/config/domain_synonyms_merged.json"))
        self.stack.enter_context(patch.object(BASE_TRANSFER, "BASE_PATH", self.root / "ontology/config/domain_synonyms_base.json"))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        source = ROOT / "ontology/config/domain_synonyms_base.json"
        target = self.root / "ontology/config/domain_synonyms_base.json"
        target.parent.mkdir(parents=True)
        shutil.copyfile(source, target)
        for i in range(1, 6):
            folder = self.config(f"RAN{i}")
            folder.mkdir(parents=True)
            for name in ("domain_keywords.json", "domain_synonyms_base.json"):
                shutil.copyfile(ROOT / folder.relative_to(self.root) / name, folder / name)

    def config(self, wg):
        return self.root / "ontology/config/tsg/RAN/formal" / wg

    def tree(self, kind, *, wg=None, tsg=None, phase=None, doc_type=None, **kwargs):
        if kind == "ontology_config":
            return self.config(wg) if wg else self.config("RAN1").parent
        if kind == "ontology_output":
            return self.root / "ontology/output/tsg/RAN/formal" / doc_type / wg
        if kind == "ontology_instances":
            return self.root / "ontology/output/tsg/RAN/formal/instances" / f"phase-{phase}" / wg
        if kind == "scripts":
            return ROOT / "scripts/tsg/RAN/formal" / wg / f"phase-{phase}"
        raise AssertionError((kind, kwargs))

    def sources(self, wg):
        path = self.config(wg) / "domain_keywords.json"
        keywords = json.loads(path.read_text())
        domain, terms = next(iter(keywords["section_domain_keywords"].items()))
        keywords["new_domain_keywords"]["Fixture_New"] = {"keywords": ["fresh terminology"], "description": "Fresh fixture domain"}
        put(path, keywords)
        put(self.tree("ontology_output", wg=wg, doc_type="parsed_ts") / "ts_38.999_Rel-18.json", {
            "spec_number": "38.999", "release": "Rel-18", "sections": [{
                "sectionId": "38.999-Rel-18-1", "sectionNumber": "1", "sectionTitle": terms[0], "level": 1}]})
        cr_input = CR._resolve_paths(wg)[0]
        if cr_input.suffix == ".jsonld":
            put(cr_input, {"@graph": [{"@id": "tdoc:fixture", "modifiesSection": ["38.999-Rel-18-1"],
                                      "tdoc:reasonForChange": terms[0], "tdoc:summaryOfChange": terms[0]}]})
        else:
            put(cr_input, {"documents": [{"tdoc_number": "fixture", "spec_number": "38999",
                                           "clauses_affected": "1", "reason_for_change": terms[0]}]})
        tr, impacts, unified, parsed, _, _ = TR._resolve_paths(wg)
        if parsed is not None:
            put(parsed / "tr_documents.json", [{"trNumber": "38.999", "trTitle": "fresh terminology", "scope": "fresh terminology"}])
            put(parsed / "tr_impacts.json", [{"trNumber": "38.999", "impactType": "NewSection",
                                              "impactsSpec": "38.999", "impactsSection": "1", "impactDescription": "fresh terminology"}])
        else:
            prefix = "" if wg == "RAN1" else "tdoc:"
            reports = [{"@id": "tr:38.999", "@type": "TechnicalReport", prefix + "trTitle": "fresh terminology", prefix + "scope": "fresh terminology"}]
            effects = [{"@id": "impact:fixture", "@type": "TRImpact", prefix + "impactOfTR": "tr:38.999",
                        prefix + "impactType": "NewSection", prefix + "impactsSpec": "spec:38.999",
                        prefix + "affectedSection": "1", prefix + "impactDescription": "fresh terminology"}]
            if wg == "RAN1":
                put(tr, {"@graph": reports})
                put(impacts, {"@graph": effects})
            else:
                put(unified, {"@graph": reports + effects})
        # Synthetic incorporation receipt keeps this fixture on the same gate as
        # production; no real evidence is fabricated or written outside scratch.
        decision = self.root / "synthetic-incorporation.txt"
        decision.write_text("Synthetic test-only decision: fresh terminology is added as new section 1.")
        evidence = {"kind": "incorporation", "path": decision.name,
                    "sha256": hashlib.sha256(decision.read_bytes()).hexdigest(),
                    "quote": decision.read_text(), "locator": "synthetic fixture paragraph"}
        put(self.root / f"ontology/input/tsg/RAN/formal/TR/{wg}/tr_impact_evidence.json", {
            "schema": 1, "wg": wg, "claims": [{
                "claim": {"trNumber": "38.999", "impactType": "NewSection", "impactsSpec": "38.999", "impactsSection": "1"},
                "status": "verified", "reviewExplanation": "Synthetic fixture only.",
                "verifiedImpactDescription": "fresh terminology",
                "verifiedImpactScope": "new_section",
                "scopeAssessment": {"scope": "new_section",
                    "explanation": "The synthetic decision explicitly adds a new section numbered 1.",
                    "evidence": [evidence]},
                "incorporationEvidence": evidence}]})
        return domain

    def build(self, wg):
        domain = self.sources(wg)
        self.assertFalse((self.config(wg) / "domain_synonyms.json").exists())
        for module in (EXTRACT, CR):
            with patch.object(sys, "argv", [module.__file__, "--wg", wg]):
                module.main()
        TR.main(["--wg", wg])
        result = MERGE.main(["--wg", wg, "--fresh"])
        report = VALIDATE.generate_report(wg)
        return domain, result, report

    def test_fresh_each_wg_from_curated_and_upstream_sources(self):
        for i in range(1, 6):
            wg = f"RAN{i}"
            with self.subTest(wg=wg):
                domain, result, report = self.build(wg)
                self.assertIn("38.999-1", result["synonyms"][domain]["related_sections"])
                self.assertEqual(result["synonyms"]["Fixture_New"]["source"], "phase-5-tr")
                self.assertEqual(result["synonyms"]["Fixture_New"]["source_trs"], ["38.999"])
                self.assertEqual(report["enhanced_synonyms"]["dead_auto_sections"], {})
                coverage = AUDIT.audit_synonym_file(self.config(wg) / "domain_synonyms.json", wg)
                self.assertEqual(coverage["critical_term_registered"], coverage["critical_term_total"])
                self.assertGreater(coverage["capability_alias_count"], 0)

    def test_fresh_does_not_read_previous_dictionary(self):
        self.build("RAN2")
        put(self.config("RAN2") / "domain_synonyms.json", {"synonyms": {"Historical_Only": {"ts_terms": ["historical term"]}}})
        result = MERGE.main(["--wg", "RAN2", "--fresh"])
        self.assertNotIn("Historical_Only", result["synonyms"])

    def test_incremental_preserves_local_manual_fields(self):
        self.build("RAN2")
        path = self.config("RAN2") / "domain_synonyms.json"
        data = json.loads(path.read_text())
        data["synonyms"]["Local_Manual"] = {"description": "local", "ts_terms": ["local"], "capability_aliases": {"local": ["local-r18"]}}
        put(path, data)
        result = MERGE.main(["--wg", "RAN2"])
        self.assertEqual(result["synonyms"]["Local_Manual"], data["synonyms"]["Local_Manual"])

    def test_missing_stage_input_preserves_previous_dictionary(self):
        self.build("RAN2")
        path = self.config("RAN2") / "domain_synonyms.json"
        before = path.read_bytes()
        (self.config("RAN2") / "tr_new_domains.json").unlink()
        with self.assertRaises(FileNotFoundError):
            MERGE.main(["--wg", "RAN2", "--fresh"])
        self.assertEqual(before, path.read_bytes())

    def test_missing_section_map_preserves_previous_cr_index(self):
        self.sources("RAN2")
        output = self.config("RAN2") / "cr_domain_index.json"
        output.write_text("previous CR index", encoding="utf-8")
        with patch.object(sys, "argv", [CR.__file__, "--wg", "RAN2"]):
            with self.assertRaises(FileNotFoundError):
                CR.main()
        self.assertEqual(output.read_text(encoding="utf-8"), "previous CR index")

    def test_section_map_requires_a_mapping_object(self):
        path = self.config("RAN2") / "section_domain_mapping.json"
        for invalid in ({}, [], {"section_to_domain": []}):
            with self.subTest(invalid=invalid):
                put(path, invalid)
                with self.assertRaises(ValueError):
                    CR.load_section_domain_map(path)
        put(path, {"section_to_domain": {}})
        self.assertEqual(CR.load_section_domain_map(path), {})

    def test_quality_issue_metric_counts_distinct_domains(self):
        self.build("RAN2")
        path = self.config("RAN2") / "domain_synonyms.json"
        data = json.loads(path.read_text())
        data["synonyms"]["incomplete"] = {"description": "", "ts_terms": []}
        put(path, data)
        report = VALIDATE.generate_report("RAN2")
        validation = report["enhanced_synonyms"]
        self.assertEqual(validation["domains_with_issues"], ["incomplete"])
        self.assertEqual(len(validation["issues"]), 2)
        self.assertEqual(report["overall_metrics"]["quality"]["domains_with_issues"], 1)

    def test_missing_curated_boundary_is_refused(self):
        path = self.config("RAN2") / "domain_synonyms_base.json"
        data = json.loads(path.read_text())
        del data["metadata"]["source_boundary"]
        put(path, data)
        with self.assertRaises(ValueError):
            curated.load_curated("RAN2")

    def test_authored_body_alias_evidence_hash_detects_drift(self):
        path = self.config("RAN2") / "domain_synonyms_base.json"
        data = json.loads(path.read_text())
        data["synonyms"]["rrc_reconfiguration"]["ts_terms"].append("unreviewed term")
        put(path, data)
        with self.assertRaisesRegex(ValueError, "해시 불일치"):
            curated.load_curated("RAN2")

    def test_declared_keyword_update_is_used_without_seed_copy(self):
        path = self.config("RAN2") / "domain_keywords.json"
        data = json.loads(path.read_text())
        data["section_domain_keywords"]["handover"].append("new declared term")
        put(path, data)
        self.assertIn("new declared term", curated.load_curated("RAN2")["synonyms"]["handover"]["ts_terms"])

    def test_global_base_is_unchanged_and_global_aliases_preserved(self):
        path = self.root / "ontology/config/domain_synonyms_base.json"
        original = path.read_bytes()
        global_data = json.loads(original)
        for i in range(1, 6):
            wg = f"RAN{i}"
            data = curated.load_curated(wg)
            for group in json.loads((self.config(wg) / "domain_synonyms_base.json").read_text())["metadata"]["global_groups"]:
                for field in ("capability_aliases", "related_ies_38_331", "related_wids"):
                    if field in global_data["synonyms"][group]:
                        self.assertEqual(data["synonyms"][group][field], global_data["synonyms"][group][field])
                self.assertTrue(set(global_data["synonyms"][group].get("ts_terms", [])) <= set(data["synonyms"][group]["ts_terms"]))
                self.assertTrue(set(global_data["synonyms"][group].get("related_sections", [])) <= set(data["synonyms"][group]["related_sections"]))
        self.assertEqual(original, path.read_bytes())

    def test_curated_boundary_contains_only_declared_terms_or_immutable_manual_entries(self):
        for i in range(1, 6):
            folder = self.config(f"RAN{i}")
            data = json.loads((folder / "domain_synonyms_base.json").read_text())
            keywords = json.loads((folder / "domain_keywords.json").read_text())
            for group, info in data["synonyms"].items():
                evidence = data["metadata"]["provenance"]["groups"][group]
                if evidence["kind"] == "authored-body-alias":
                    self.assertEqual(evidence["commit"], "f97061da3ecac577f937adf68ab1de3de202838b")
                    serialized = json.dumps(info, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
                    self.assertEqual(evidence["entry_sha256"], hashlib.sha256(serialized).hexdigest())
                    continue
                declared = []
                for key in ("section_domain_keywords", "text_domain_keywords", "new_domain_keywords"):
                    values = keywords.get(key, {}).get(group, [])
                    declared += values.get("keywords", []) if isinstance(values, dict) else values
                self.assertTrue(set(info.get("ts_terms", [])) <= set(declared), group)
                self.assertNotIn("related_sections", info, group)
                self.assertNotEqual(info.get("source"), "phase-5-tr")

    def test_tr_prefixed_properties_produce_domain_and_section(self):
        self.sources("RAN3")
        result = TR.main(["--wg", "RAN3"])
        self.assertEqual(result["new_domains"]["Fixture_New"]["related_sections"], ["38.999-1"])
        self.assertEqual(result["new_domains"]["Fixture_New"]["impact_types"], ["NewSection"])

    def test_actual_upstream_jsonld_generators_feed_extractor(self):
        for wg in ("RAN2", "RAN3"):
            self.sources(wg)
            path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-5/tr-parser/02_generate_tr_jsonld.py"
            spec = importlib.util.spec_from_file_location("fixture_upstream_" + wg, path)
            generator = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(generator)
            reports = generator.generate_tr_instances([{
                "trNumber": "38.999", "trVersion": "18.0.0", "trTitle": "fresh terminology", "trStatus": "Published",
                "targetRelease": "Rel-18", "scope": "fresh terminology", "conclusions": "fresh terminology"}])
            with patch.object(generator, "PROJECT_ROOT", self.root):
                effects = generator.generate_impact_instances([{
                    "trNumber": "38.999", "impactsSpec": "38.999", "impactsSection": "1",
                    "impactType": "NewSection", "impactDescription": "fresh terminology"}])
            put(TR._resolve_paths(wg)[2], {"@graph": reports + effects})
            result = TR.main(["--wg", wg])
            self.assertEqual(result["new_domains"]["Fixture_New"]["related_sections"], ["38.999-1"])

    def test_pending_impact_does_not_become_a_dictionary_assertion(self):
        self.sources("RAN3")
        receipt = self.root / "ontology/input/tsg/RAN/formal/TR/RAN3/tr_impact_evidence.json"
        manifest = json.loads(receipt.read_text()); manifest["claims"][0]["status"] = "pending"
        put(receipt, manifest)
        output = self.config("RAN3") / "tr_new_domains.json"; output.write_text("previous dictionary")
        with self.assertRaisesRegex(ValueError, "출처 검증 대기"):
            TR.main(["--wg", "RAN3"])
        self.assertEqual(output.read_text(), "previous dictionary")

    def test_missing_tr_input_is_an_error(self):
        self.sources("RAN3")
        TR._resolve_paths("RAN3")[2].unlink()
        with self.assertRaises(FileNotFoundError):
            TR.main(["--wg", "RAN3"])
        self.assertFalse((self.config("RAN3") / "tr_new_domains.json").exists())

    def test_wg_merge_honors_scope_and_preserves_aliases(self):
        self.build("RAN2")
        put(self.config("RAN3") / "domain_synonyms.json", {"synonyms": {"Unselected": {"description": "unselected"}}})
        scope = self.root / "scope.json"
        put(scope, {"wgs": ["RAN2", "TSG_RAN"]})
        MERGE_WGS.main(["--scope-file", str(scope)])
        result = json.loads(MERGE_WGS.OUTPUT_FILE.read_text())
        self.assertEqual(result["metadata"]["source_wgs"], ["RAN2"])
        self.assertNotIn("Unselected", result["synonyms"])
        self.assertEqual(result["synonyms"]["ltm"]["capability_aliases"], curated.load_curated("RAN2")["synonyms"]["ltm"]["capability_aliases"])

    def test_missing_selected_wg_preserves_merged_file(self):
        self.build("RAN2")
        output = MERGE_WGS.OUTPUT_FILE
        output.write_text("previous merged bytes")
        with self.assertRaises(FileNotFoundError):
            MERGE_WGS.main(["--wgs", "RAN2", "RAN3"])
        self.assertEqual(output.read_text(), "previous merged bytes")

    def test_merge_nested_aliases_and_string_korean(self):
        for wg, alias, korean, context in (("RAN2", "cap-a", "용어", "first"), ("RAN3", "cap-b", ["다른 용어"], "second")):
            put(self.config(wg) / "domain_synonyms.json", {"synonyms": {"shared": {"description": "shared", "ts_terms": ["term"],
                "korean": korean, "capability_aliases": {"term": [alias]}, "related_ies_38_331": [alias], "context": context}}})
        MERGE_WGS.main(["--wgs", "RAN2", "RAN3"])
        entry = json.loads(MERGE_WGS.OUTPUT_FILE.read_text())["synonyms"]["shared"]
        self.assertEqual(entry["capability_aliases"], {"term": ["cap-a", "cap-b"]})
        self.assertEqual(entry["korean"], ["용어", "다른 용어"])
        self.assertEqual(entry["wg_field_variants"]["context"], {"RAN2": "first", "RAN3": "second"})

    def test_source_fingerprints_bind_curated_files(self):
        data = curated.load_curated("RAN2")
        for source in data["metadata"]["curated_sources"]:
            self.assertEqual(source["sha256"], hashlib.sha256((self.root / source["path"]).read_bytes()).hexdigest())

    def test_single_wg_does_not_require_other_wg_sections(self):
        self.build("RAN4")
        self.assertFalse(self.tree("ontology_output", wg="RAN1", doc_type="parsed_ts").exists())

    def test_actual_writers_preserve_files_and_permissions_on_failure_in_each_wg(self):
        for i in range(1, 6):
            wg = f"RAN{i}"
            self.build(wg)
            MERGE_WGS.main(["--wgs", wg])

            def extract(module):
                with patch.object(sys, "argv", [module.__file__, "--wg", wg]):
                    return module.main()

            writers = (
                ("section", self.config(wg) / "section_domain_mapping.json", lambda: extract(EXTRACT)),
                ("cr", self.config(wg) / "cr_domain_index.json", lambda: extract(CR)),
                ("tr", self.config(wg) / "tr_new_domains.json", lambda: TR.main(["--wg", wg])),
                ("merge", self.config(wg) / "domain_synonyms.json", lambda: MERGE.main(["--wg", wg, "--fresh"])),
                ("report", VALIDATE._resolve_paths(wg)[-1], lambda: VALIDATE.generate_report(wg)),
                ("wg-merge", MERGE_WGS.OUTPUT_FILE, lambda: MERGE_WGS.main(["--wgs", wg])),
                ("base-transfer", self.config(wg) / "domain_synonyms.json",
                 lambda: BASE_TRANSFER.apply_to_ran(i, dry_run=False)),
            )
            for name, output, run in writers:
                if name == "base-transfer":
                    data = json.loads(output.read_text())
                    data["synonyms"].pop(BASE_TRANSFER.NEW_GROUPS[0], None)
                    put(output, data)
                output.chmod(0o640)
                before = output.read_bytes()
                names = {path.name for path in output.parent.iterdir()}
                for operation in ("fsync", "replace"):
                    for error in (OSError, KeyboardInterrupt):
                        with self.subTest(wg=wg, writer=name, operation=operation, error=error.__name__):
                            with patch.object(atomic_io.os, operation, side_effect=error("synthetic write failure")) as call:
                                with self.assertRaises(error):
                                    run()
                            self.assertGreater(call.call_count, 0)
                            self.assertEqual(output.read_bytes(), before)
                            self.assertEqual(output.stat().st_mode & 0o777, 0o640)
                            self.assertEqual({path.name for path in output.parent.iterdir()}, names)
                run()
                self.assertEqual(output.stat().st_mode & 0o777, 0o640)
                self.assertTrue(output.read_bytes().endswith(b"\n"))
                self.assertIsInstance(json.loads(output.read_text()), dict)

    def test_curated_writer_rejects_invalid_json_and_symlinks_in_each_wg(self):
        for i in range(1, 6):
            wg = f"RAN{i}"
            path = self.config(wg) / "synthetic-output.json"
            path.write_bytes(b"previous bytes\n")
            path.chmod(0o640)
            names = {entry.name for entry in path.parent.iterdir()}
            for value, error in (({"value": object()}, TypeError),
                                 ({"value": float("nan")}, ValueError),
                                 ({"value": float("inf")}, ValueError)):
                with self.subTest(wg=wg, invalid=error.__name__):
                    with self.assertRaises(error):
                        curated.write_json(path, value)
                    self.assertEqual(path.read_bytes(), b"previous bytes\n")
                    self.assertEqual(path.stat().st_mode & 0o777, 0o640)
                    self.assertEqual({entry.name for entry in path.parent.iterdir()}, names)
            alias = path.with_name("synthetic-alias.json")
            alias.symlink_to(path.name)
            with self.subTest(wg=wg, symlink=True):
                with self.assertRaisesRegex(ValueError, "심볼릭 링크"):
                    curated.write_json(alias, {"value": "replacement"})
                self.assertTrue(alias.is_symlink())
                self.assertEqual(path.read_bytes(), b"previous bytes\n")


if __name__ == "__main__":
    unittest.main()
