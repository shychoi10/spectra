#!/usr/bin/env python3
"""배포용 교훈 투영·역사 보존·실제 feedback 추가 경계의 오프라인 회귀.

Spec: .claude/skills/flywheel-cycle/SKILL.md; docs/capability/feature-planning/steps/process.md.
Ontology: 원래 gate 함수를 그대로 실행하며 결함·무검증을 통과로 바꾸지 않는다.
Cycle: 원본·staging tmp fixture만 사용하며 실제 기능 인수와 분리한다.
배경: 제외 사례의 역사와 새 PC 실행 기록은 서로 다른 증거다.
사용: python3 -B -m unittest discover -s scripts/capability/feature-planning -p test_flywheel_distribution.py -v.
LLM 호출: 없음. DB·네트워크·모델 사용 없음.
"""
from __future__ import annotations

import copy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

import prepare_flywheel_distribution as distribution


HERE = Path(__file__).resolve().parent


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-flywheel-distribution-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.source, self.target = self.base / "source", self.base / "target"
        for root in (self.source, self.target):
            (root / ".git").mkdir(parents=True)
            (root / distribution.LESSONS).mkdir(parents=True)
            (root / distribution.GATE.parent).mkdir(parents=True)
            for name in (distribution.GATE.name, "count_gate_rows.py"):
                shutil.copy2(HERE / name, root / distribution.GATE.parent / name)
            (root / "scripts/runner.py").write_text("GATES = ['check_feature_flywheel_store.py']\n")
        self.docs = {
            "taxonomy.yaml": {"categories": [{"id": "FP-R1", "description": "original rule"}], "total_categories": 1},
            "rule_registry.yaml": {"rules": [{"id": "FP-R1", "status": "enforced",
                "gate_path": str(distribution.GATE), "enforcement_path": "scripts/runner.py"}]},
            "patterns.yaml": {"patterns": [{"id": "FP-P-001", "root_cause_category": "FP-R1",
                "fix_recipe": "FP-FR-001", "discovered_in": "fp-cycle-00 original feedback",
                "severity": "major", "affected_components": [
                    "docs/capability/feature-planning/cases/PRIVATE/<revision>/plan.md §4 · scripts/runner.py (entry)",
                    str(distribution.BASE / "cycles")]}], "total_patterns": 1},
            "fix_recipes.yaml": {"recipes": [{"id": "FP-FR-001", "status": "enforced",
                "applies_to_patterns": ["FP-P-001"], "layers": {"doctrine": {
                    "location": str(distribution.BASE / "cycles/fp-cycle-00/defect-fix-log.md") + " §2"}}}],
                "total_recipes": 1},
            "antipatterns.yaml": {"antipatterns": [], "near_misses": [], "total_antipatterns": 0},
            "stats.yaml": {"cycles": [{"id": "fp-cycle-00", "status": "open", "name": "original",
                "defects_found": ["FP-P-001"], "trigger_case": "PRIVATE"}], "cumulative": {
                "total_cycles": 1, "total_taxonomy_categories": 1, "total_patterns": 1,
                "total_fix_recipes": 1, "total_antipatterns": 0, "total_near_misses": 0, "total_gates": 1}},
        }
        self.write_sources()

    def write_sources(self):
        rows = []
        for name, doc in self.docs.items():
            relative = distribution.LESSONS / name
            raw = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False).encode()
            for root in (self.source, self.target):
                (root / relative).write_bytes(raw)
            rows.append({"path": str(relative), "sha256": distribution.sha(raw)})
        rows.append({"path": str(distribution.GATE), "sha256": distribution.sha((self.source / distribution.GATE).read_bytes())})
        (self.source / "internal_release_manifest.json").write_text(json.dumps({"files": rows}))

    def prepare(self):
        return distribution.prepare_distribution(self.source, self.target)

    def rows(self):
        gate = distribution.load_gate(self.target)
        docs, missing = gate.load_store()
        self.assertFalse(missing)
        return (gate.check_ids(docs) + gate.check_refs(docs) + gate.check_parity(docs)
                + gate.check_counters(docs) + gate.check_enforcement(docs) + gate.check_cycles(docs)
                + gate.check_evidence_paths(docs))

    def feedback(self, text="Independent review observed the original missing distribution evidence."):
        path = self.target / "review-feedback.txt"
        path.write_text(text)
        return path

    def test_store_loader_rejects_malformed_records_and_recovers_after_read_error(self):
        gate = distribution.load_gate(self.target)
        path = self.target / distribution.LESSONS / "taxonomy.yaml"
        original = path.read_bytes()
        malformed = [b"", b"[]", b"false", b"[", b"\xff"]
        for key, value in (("categories", None), ("categories", {}),
                           ("categories", [None]), ("categories", [{}]),
                           ("categories", [{"id": 1}]), ("categories", [{"id": "  "}]),
                           ("total_categories", True), ("total_categories", -1),
                           ("cumulative", []), ("compounding_metrics", "invalid"),
                           ("cumulative", {"total_patterns": True}),
                           ("compounding_metrics", {"total_patterns": -1}),
                           ("cumulative", {"recipes_by_status": []}),
                           ("cumulative", {"patterns_by_root_cause": {1: 0}}),
                           ("compounding_metrics", {"patterns_by_cycle": {"cycle": True}}),
                           ("compounding_metrics", {"patterns_by_severity": {"high": -1}}),
                           ("cumulative", {"gate_rows": {"blocking": True}})):
            doc = copy.deepcopy(self.docs["taxonomy.yaml"])
            doc[key] = value
            malformed.append(yaml.safe_dump(doc).encode())
        with patch.object(sys, "argv", [str(gate.__file__)]):
            for raw in malformed:
                with self.subTest(raw=raw):
                    path.write_bytes(raw)
                    with contextlib.redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(gate.main(), 1)
                    self.assertIn("[FAIL] blocking store/artifact.store_files", output.getvalue())
                    self.assertIn("store.nothing_adjudicated", output.getvalue())
                    path.write_bytes(original)
                    self.assertEqual(gate.load_store(), (self.docs, []))
            for name, (key, _) in gate.COUNTERS.items():
                candidate = self.target / distribution.LESSONS / name
                raw = candidate.read_bytes()
                for value in ({}, [None], [{"id": ""}]):
                    with self.subTest(file=name, primary=value):
                        doc = copy.deepcopy(self.docs[name])
                        doc[key] = value
                        candidate.write_text(yaml.safe_dump(doc))
                        with contextlib.redirect_stdout(io.StringIO()) as output:
                            self.assertEqual(gate.main(), 1)
                        self.assertIn("store.nothing_adjudicated", output.getvalue())
                        candidate.write_bytes(raw)
                        self.assertEqual(gate.load_store(), (self.docs, []))
            read_text = Path.read_text
            def unavailable(candidate, *args, **kwargs):
                if candidate == path:
                    raise PermissionError("fixture unreadable store")
                return read_text(candidate, *args, **kwargs)
            with patch.object(Path, "read_text", unavailable):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(gate.main(), 1)
                self.assertIn("PermissionError", output.getvalue())
            self.assertEqual(gate.load_store(), (self.docs, []))

    def test_runner_comments_docstrings_and_similar_names_are_not_tool_registrations(self):
        gate = distribution.load_gate(self.target)
        path = self.target / "scripts/runner.py"
        original = path.read_bytes()
        for source in ("# check_feature_flywheel_store.py\n",
                       "'''check_feature_flywheel_store.py'''\n",
                       "def note():\n    '''check_feature_flywheel_store.py'''\n",
                       "GATES=['check_feature_flywheel_store.py_extra']\n",
                       "GATES=[\n"):
            with self.subTest(source=source):
                path.write_text(source)
                rows = gate.check_enforcement(self.docs)
                self.assertEqual(rows[0][2], "FAIL")
                path.write_bytes(original)
                self.assertEqual(gate.check_enforcement(self.docs)[0][2], "PASS")
        read_text = Path.read_text
        def unavailable(candidate, *args, **kwargs):
            if candidate == path:
                raise PermissionError("fixture unavailable runner")
            return read_text(candidate, *args, **kwargs)
        with patch.object(Path, "read_text", unavailable):
            self.assertEqual(gate.check_enforcement(self.docs)[0][2], "FAIL")
        self.assertEqual(gate.check_enforcement(self.docs)[0][2], "PASS")

    def test_original_rules_ids_refs_enforcement_status_counts_and_prose_are_preserved(self):
        proof = self.prepare()
        self.assertEqual(proof["initial_local_cycles"], 0)
        self.assertEqual(proof["historical_cycles"], ["fp-cycle-00"])
        self.assertEqual(len(proof["excluded_citations"]), 2)
        current = {name: yaml.safe_load((self.target / distribution.LESSONS / name).read_text())
                   for name in distribution.FILES}
        for name in ("taxonomy.yaml", "rule_registry.yaml", "antipatterns.yaml"):
            self.assertEqual(current[name], self.docs[name])
        citation = current["patterns.yaml"]["patterns"][0]["affected_components"][0]
        self.assertEqual(citation, "(삭제됨) " + self.docs["patterns.yaml"]["patterns"][0]["affected_components"][0])
        provenance = json.loads((self.target / distribution.BASE / "cycles/fp-cycle-00/historical-provenance.json").read_text())
        self.assertEqual(current["stats.yaml"], distribution.project_statistics(self.docs))
        self.assertEqual(provenance["cycle"], current["stats.yaml"]["cycles"][0])
        self.assertEqual(provenance["original_cycle_record_sha256"],
                         distribution.sha(distribution.canonical(self.docs["stats.yaml"]["cycles"][0])))
        self.assertFalse(provenance["local_execution"])
        self.assertFalse(provenance["replay_verified"])
        self.assertFalse(provenance["completion_claim"])
        self.assertTrue(all(row[2] == "PASS" for row in self.rows()))
        self.assertEqual(distribution.verify_distribution(self.target)[1], [])

    def test_historical_projection_excludes_review_prose_and_preserves_original_bytes(self):
        private = "SYNTHETIC INTERNAL REVIEW BODY"
        self.docs["stats.yaml"]["cycles"][0].update(
            name=private, scope=private, open_items=[private], closure_condition=private)
        self.docs["stats.yaml"].update(health={"notes": private}, self_audit=[private])
        self.write_sources()
        path = self.source / distribution.LESSONS / "stats.yaml"
        before = path.read_bytes()
        proof = self.prepare()
        stats = yaml.safe_load((self.target / distribution.LESSONS / "stats.yaml").read_text())
        provenance = self.target / distribution.BASE / "cycles/fp-cycle-00/historical-provenance.json"
        self.assertNotIn(private, provenance.read_text())
        self.assertNotIn(private, (self.target / distribution.LESSONS / "stats.yaml").read_text())
        self.assertEqual(set(stats), {"cycles", "cumulative"})
        self.assertEqual(set(stats["cycles"][0]), {"id", "status", "source_record_sha256"})
        self.assertEqual(stats["cumulative"], self.docs["stats.yaml"]["cumulative"])
        self.assertEqual(proof["source_files"][str(distribution.LESSONS / "stats.yaml")], distribution.sha(before))
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(all(row[2] == "PASS" for row in self.rows()))
        distribution.verify_distribution(self.target)

    def test_statistics_projection_preserves_zero_counts_and_rejects_invalid_counts(self):
        self.docs["stats.yaml"]["cumulative"]["recipes_by_status"] = {"enforced": 1, "deprecated": 0}
        projected = distribution.project_statistics(self.docs)
        self.assertEqual(projected["cumulative"], self.docs["stats.yaml"]["cumulative"])
        for value in (True, -1, "1"):
            with self.subTest(value=value):
                self.docs["stats.yaml"]["cumulative"]["recipes_by_status"]["deprecated"] = value
                with self.assertRaisesRegex(ValueError, "계수 형식"):
                    distribution.project_statistics(self.docs)

        for value in (None, [], False):
            with self.subTest(cumulative=value):
                self.docs["stats.yaml"]["cumulative"] = value
                with self.assertRaisesRegex(ValueError, "계수 형식"):
                    distribution.project_statistics(self.docs)

    def test_historical_record_sha_and_minimal_fields_remain_bound_after_file_rehash(self):
        self.prepare()
        relative = str(distribution.BASE / "cycles/fp-cycle-00/historical-provenance.json")
        path = self.target / relative
        original = json.loads(path.read_text())
        manifest = self.target / distribution.MANIFEST
        proof = json.loads(manifest.read_text())
        for mutation in ("record_hash", "source_stats", "private_body", "status"):
            with self.subTest(mutation=mutation):
                value = copy.deepcopy(original)
                if mutation == "record_hash":
                    value["cycle"]["source_record_sha256"] = "0" * 64
                    value["original_cycle_record_sha256"] = "0" * 64
                elif mutation == "source_stats":
                    value["source_stats_sha256"] = "0" * 64
                elif mutation == "private_body":
                    value["original_cycle"] = {"scope": "SYNTHETIC PRIVATE BODY"}
                else:
                    value["cycle"]["status"] = "closed"
                raw = distribution.canonical(value)
                path.write_bytes(raw)
                changed = copy.deepcopy(proof)
                changed["projected_files"][relative] = distribution.sha(raw)
                manifest.write_bytes(distribution.canonical(changed))
                with self.assertRaisesRegex(ValueError, "역사 cycle|통계·역사"):
                    distribution.verify_distribution(self.target)

    def test_original_and_already_prepared_staging_cannot_be_overwritten(self):
        with self.assertRaisesRegex(ValueError, "분리"):
            distribution.prepare_distribution(self.source, self.source)
        self.prepare()
        with self.assertRaisesRegex(ValueError, "덮어쓸"):
            self.prepare()

    def test_exporter_records_support_post_copy_pre_manifest_generation(self):
        manifest = self.source / "internal_release_manifest.json"
        records = json.loads(manifest.read_text())["files"]
        manifest.unlink()
        proof = distribution.prepare_distribution(self.source, self.target, source_records=records)
        self.assertIsNone(proof["source_manifest_sha256"])
        self.assertEqual(proof["source_identity_kind"], "exporter_file_inventory")
        self.assertEqual(proof["initial_local_cycles"], 0)

    def prepared_input(self):
        """과거 기록 8건을 가진 배포본과 해당 배포 manifest를 합성한다."""
        original = self.docs["stats.yaml"]["cycles"][0]
        self.docs["stats.yaml"]["cycles"] = [dict(original, id=f"fp-cycle-{i:02d}") for i in range(8)]
        self.docs["stats.yaml"]["cumulative"]["total_cycles"] = 8
        self.write_sources()
        proof = self.prepare()
        public = self.target
        paths = set(proof["projected_files"]) | {str(distribution.MANIFEST), str(distribution.GATE)}
        records = [{"path": relative, "sha256": distribution.sha((public / relative).read_bytes())}
                   for relative in sorted(paths)]
        release = {"files": [], "generated_files": records, "feature_flywheel_projection": proof}
        (public / "internal_release_manifest.json").write_bytes(distribution.canonical(release))
        return public, proof, records

    def reexport_target(self, public, name="reexport"):
        target = self.base / name
        # exporter의 선별 단계는 배포 proof와 provenance를 복사하지 않는다.
        for relative in [*(distribution.LESSONS / value for value in distribution.FILES),
                         distribution.GATE, distribution.GATE.with_name("count_gate_rows.py"),
                         Path("scripts/runner.py")]:
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((public / relative).read_bytes())
        (target / ".git").mkdir()
        return target

    def reseal_public_fixture(self, public):
        """형식 검사를 독립 검증하도록 합성 manifest의 현재 해시만 갱신한다."""
        path = public / "internal_release_manifest.json"
        release = json.loads(path.read_text())
        release["feature_flywheel_projection"] = json.loads((public / distribution.MANIFEST).read_text())
        for row in release["generated_files"]:
            row["sha256"] = distribution.sha((public / row["path"]).read_bytes())
        path.write_bytes(distribution.canonical(release))

    def test_reexport_preserves_all_ten_historical_metadata_files_and_original_hashes(self):
        public, proof, records = self.prepared_input()
        target = self.reexport_target(public)
        paths = {str(distribution.LESSONS / "stats.yaml"), str(distribution.MANIFEST)} | {
            str(distribution.BASE / "cycles" / value / "historical-provenance.json")
            for value in proof["historical_cycles"]}
        self.assertEqual(len(paths), 10)
        original = {name: (public / name).read_bytes() for name in paths}
        result = distribution.prepare_distribution(public, target, source_records=records)
        self.assertEqual(result, proof)
        self.assertEqual(result["excluded_citations"], proof["excluded_citations"])
        self.assertEqual(original, {name: (target / name).read_bytes() for name in paths})
        self.assertEqual(distribution.verify_distribution(target), (proof, []))
        (target / "internal_release_manifest.json").write_bytes(
            (public / "internal_release_manifest.json").read_bytes())
        third = self.reexport_target(target, "third-export")
        distribution.prepare_distribution(target, third, source_records=records)
        self.assertEqual(original, {name: (third / name).read_bytes() for name in paths})

    def test_reexport_rejects_missing_or_tampered_prior_metadata_before_writing(self):
        public, proof, records = self.prepared_input()
        target = self.reexport_target(public)
        before = {path.relative_to(target).as_posix(): path.read_bytes()
                  for path in target.rglob("*") if path.is_file()}
        for relative in (str(distribution.MANIFEST), str(distribution.LESSONS / "stats.yaml"),
                         str(distribution.BASE / "cycles/fp-cycle-00/historical-provenance.json")):
            path = public / relative
            raw = path.read_bytes()
            path.write_bytes(raw + b"\n")
            with self.assertRaises(ValueError):
                distribution.prepare_distribution(public, target, source_records=records)
            self.assertEqual(before, {p.relative_to(target).as_posix(): p.read_bytes()
                                      for p in target.rglob("*") if p.is_file()})
            path.write_bytes(raw)
        manifest = public / "internal_release_manifest.json"
        raw = manifest.read_bytes()
        manifest.unlink()
        with self.assertRaisesRegex(ValueError, "일반 파일"):
            distribution.prepare_distribution(public, target, source_records=records)
        manifest.write_bytes(raw)
        (public / distribution.MANIFEST).unlink()
        with self.assertRaisesRegex(ValueError, "검증한 기존 배포 이력"):
            distribution.prepare_distribution(public, target, source_records=records)
        self.assertEqual(before, {p.relative_to(target).as_posix(): p.read_bytes()
                                  for p in target.rglob("*") if p.is_file()})

    def test_reexport_rejects_resealed_private_metadata_and_local_feedback(self):
        public, proof, records = self.prepared_input()
        target = self.reexport_target(public)
        manifest = public / distribution.MANIFEST
        raw_manifest, raw_release = manifest.read_bytes(), (public / "internal_release_manifest.json").read_bytes()
        mutations = [dict(proof, private_review="SYNTHETIC PRIVATE BODY"),
                     dict(proof, initial_local_cycles=True), dict(proof, kind="unreviewed"),
                     dict(proof, excluded_citations=[dict(proof["excluded_citations"][0],
                         historical_source_metadata=dict(availability="not_supplied", body="PRIVATE"))]),
                     dict(proof, projected_files={})]
        for value in mutations:
            manifest.write_bytes(distribution.canonical(value))
            self.reseal_public_fixture(public)
            with self.assertRaises((ValueError, KeyError)):
                distribution.prepare_distribution(public, target, source_records=records)
            self.assertFalse((target / distribution.MANIFEST).exists())
            manifest.write_bytes(raw_manifest)
            (public / "internal_release_manifest.json").write_bytes(raw_release)
        stats = public / distribution.LESSONS / "stats.yaml"
        raw_stats = stats.read_bytes()
        value = yaml.safe_load(raw_stats)
        value["private_notes"] = "SYNTHETIC PRIVATE BODY"
        stats.write_text(yaml.safe_dump(value))
        altered = copy.deepcopy(proof)
        altered["projected_files"][str(distribution.LESSONS / "stats.yaml")] = distribution.sha(stats.read_bytes())
        manifest.write_bytes(distribution.canonical(altered))
        self.reseal_public_fixture(public)
        with self.assertRaisesRegex(ValueError, "통계의 공개 형식"):
            distribution.prepare_distribution(public, target)
        stats.write_bytes(raw_stats)
        manifest.write_bytes(raw_manifest)
        (public / "internal_release_manifest.json").write_bytes(raw_release)
        feedback = public / "actual-feedback.txt"
        feedback.write_text("Actual synthetic feedback requiring a local review.")
        distribution.append_cycle(public, "fp-cycle-new-local", feedback, "Local feedback")
        self.reseal_public_fixture(public)
        self.assertEqual(len(distribution.verify_distribution(public)[1]), 1)
        with self.assertRaisesRegex(ValueError, "로컬 feedback"):
            distribution.prepare_distribution(public, target)
        self.assertFalse((target / distribution.MANIFEST).exists())

    def test_missing_operational_code_is_never_converted_to_historical_absence(self):
        self.docs["patterns.yaml"]["patterns"][0]["affected_components"].append("scripts/required-missing.py")
        self.write_sources()
        with self.assertRaisesRegex(ValueError, "미승인"):
            self.prepare()
        self.assertFalse((self.target / distribution.MANIFEST).exists())

    def test_source_manifest_and_staging_tampering_are_rejected(self):
        path = self.source / distribution.LESSONS / "taxonomy.yaml"
        path.write_text(path.read_text() + "# changed\n")
        with self.assertRaisesRegex(ValueError, "동결 원본 SHA"):
            self.prepare()
        self.write_sources()
        path = self.target / distribution.LESSONS / "taxonomy.yaml"
        path.write_text(path.read_text() + "# changed\n")
        with self.assertRaisesRegex(ValueError, "staging"):
            self.prepare()

    def test_history_metadata_is_sha_only_without_private_body_copy(self):
        history = self.base / "history"
        relative = distribution.BASE / "cycles/fp-cycle-00/defect-fix-log.md"
        path = history / relative
        path.parent.mkdir(parents=True)
        private = "PRIVATE BODY MUST NEVER BE DISTRIBUTED"
        path.write_text(private)
        proof = distribution.prepare_distribution(self.source, self.target, history)
        files = list((self.target / distribution.BASE).rglob("*"))
        self.assertFalse(any(private in p.read_text() for p in files if p.is_file()))
        item = next(c for c in proof["excluded_citations"] if c["source_path_sha256"] == distribution.sha(str(relative).encode()))
        self.assertEqual(item["historical_source_metadata"]["sha256"], distribution.sha(private.encode()))
        self.assertFalse((self.target / relative).exists())
        # 배포 manifest에도 원래 사례명·경로 대신 분류와 SHA만 기록한다.
        metadata = distribution.canonical(proof["excluded_citations"]).decode()
        self.assertNotIn("PRIVATE", metadata)
        self.assertNotIn(str(relative), metadata)
        for item in proof["excluded_citations"]:
            self.assertEqual(set(item), {"reference_kind", "source_path_sha256",
                                         "citation_identity_sha256", "historical_source_metadata"})
        on_disk = json.loads((self.target / distribution.MANIFEST).read_text())
        self.assertEqual(on_disk["excluded_citations"], proof["excluded_citations"])
        directory = history / "PRIVATE-DIRECTORY"
        directory.mkdir()
        (directory / "PRIVATE-FILENAME.txt").write_text(private)
        first = distribution.history_identity(history, "PRIVATE-DIRECTORY")
        self.assertEqual(set(first), {"availability", "inventory_sha256", "file_count"})
        self.assertEqual(first["file_count"], 1)
        self.assertNotIn("PRIVATE", distribution.canonical(first).decode())
        (directory / "PRIVATE-FILENAME.txt").rename(directory / "RENAMED-PRIVATE.txt")
        self.assertNotEqual(distribution.history_identity(history, "PRIVATE-DIRECTORY")["inventory_sha256"],
                            first["inventory_sha256"])

    def test_actual_feedback_appends_open_cycle_without_claiming_completion(self):
        self.prepare()
        original = distribution.project_statistics(self.docs)["cycles"]
        feedback = self.feedback()
        commit = distribution.append_cycle(self.target, "fp-cycle-new-01", feedback, "Independent review")
        self.assertEqual(commit["sequence"], 1)
        current = yaml.safe_load((self.target / distribution.LESSONS / "stats.yaml").read_text())
        self.assertEqual(current["cycles"][:-1], original)
        self.assertEqual(current["cycles"][-1]["status"], "open")
        self.assertEqual(current["cumulative"]["total_cycles"], 2)
        self.assertTrue(all(row[2] == "PASS" for row in self.rows()))
        self.assertEqual(len(distribution.verify_distribution(self.target)[1]), 1)
        record = json.loads((self.target / commit["cycle_record_path"]).read_text())
        self.assertFalse(record["quality_accepted"])
        self.assertFalse(record["local_execution_completed"])
        with self.assertRaisesRegex(ValueError, "덮어쓸"):
            distribution.append_cycle(self.target, "fp-cycle-new-01", feedback, "again")

    def test_empty_external_or_changed_feedback_cannot_create_or_extend_cycle_history(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError, "실제 feedback"):
            distribution.append_cycle(self.target, "fp-cycle-new", self.feedback("  "), "Review")
        external = self.base / "external.txt"
        external.write_text("external")
        with self.assertRaisesRegex(ValueError, "실제 feedback"):
            distribution.append_cycle(self.target, "fp-cycle-new", external, "Review")
        feedback = self.feedback()
        distribution.append_cycle(self.target, "fp-cycle-new", feedback, "Review")
        feedback.write_text("changed")
        with self.assertRaisesRegex(ValueError, "feedback이 변경"):
            distribution.append_cycle(self.target, "fp-cycle-next", feedback, "Next review")

    def test_rehashed_commit_cannot_rebind_feedback_away_from_record_and_stats(self):
        self.prepare()
        feedback = self.feedback()
        distribution.append_cycle(self.target, "fp-cycle-new", feedback, "Review")
        path = self.target / distribution.BASE / "local-cycle-commits/000001.json"
        commit = json.loads(path.read_text())
        feedback.write_text("Changed actual feedback after the append")
        commit["feedback_sha256"] = distribution.sha(feedback.read_bytes())
        path.write_bytes(distribution.canonical(commit))
        with self.assertRaisesRegex(ValueError, "의미와 열린 상태"):
            distribution.verify_distribution(self.target)

    def test_rehashed_record_cannot_claim_completion_or_disagree_with_cycle_stats(self):
        self.prepare()
        feedback = self.feedback()
        commit = distribution.append_cycle(self.target, "fp-cycle-new", feedback, "Review")
        path = self.target / distribution.BASE / "local-cycle-commits/000001.json"
        record_path = self.target / commit["cycle_record_path"]
        original = json.loads(record_path.read_text())
        for key in ("quality_accepted", "local_execution_completed", "historical_record"):
            with self.subTest(flag=key):
                record = copy.deepcopy(original)
                record[key] = True
                raw = distribution.canonical(record)
                record_path.write_bytes(raw)
                commit["cycle_record_sha256"] = distribution.sha(raw)
                path.write_bytes(distribution.canonical(commit))
                with self.assertRaisesRegex(ValueError, "의미와 열린 상태"):
                    distribution.verify_distribution(self.target)
        record = copy.deepcopy(original)
        record["cycle"]["name"] = "Different row with a rehashed record"
        raw = distribution.canonical(record)
        record_path.write_bytes(raw)
        commit["cycle_record_sha256"] = distribution.sha(raw)
        path.write_bytes(distribution.canonical(commit))
        with self.assertRaisesRegex(ValueError, "통계.*의미"):
            distribution.verify_distribution(self.target)

    def test_same_rule_count_with_changed_content_is_rejected(self):
        self.prepare()
        path = self.target / distribution.LESSONS / "taxonomy.yaml"
        current = yaml.safe_load(path.read_text())
        current["categories"][0]["description"] = "weakened"
        path.write_text(yaml.safe_dump(current))
        with self.assertRaisesRegex(ValueError, "신원 변조"):
            distribution.verify_distribution(self.target)

    def test_interruption_and_old_commit_deletion_are_fail_closed(self):
        self.prepare()
        feedback = self.feedback()
        atomic = distribution.atomic
        def interrupted(path, data):
            if path.suffix == ".json" and "local-cycle-commits" in path.parts:
                raise OSError("fixture interruption before commit")
            return atomic(path, data)
        with patch.object(distribution, "atomic", side_effect=interrupted), self.assertRaises(OSError):
            distribution.append_cycle(self.target, "fp-cycle-new", feedback, "Review")
        with self.assertRaisesRegex(ValueError, "신원 변조"):
            distribution.append_cycle(self.target, "fp-cycle-next", feedback, "Next review")

    def test_interruption_before_stats_write_is_rejected(self):
        self.prepare()
        feedback = self.feedback()
        atomic = distribution.atomic
        def interrupted(path, data):
            if path.name == "stats.yaml":
                raise OSError("fixture interruption before stats")
            return atomic(path, data)
        with patch.object(distribution, "atomic", side_effect=interrupted), self.assertRaises(OSError):
            distribution.append_cycle(self.target, "fp-cycle-new", feedback, "Review")
        with self.assertRaisesRegex(ValueError, "중단된 cycle"):
            distribution.verify_distribution(self.target)

    def exporter(self):
        path = HERE.parents[2] / "scripts/common/bootstrap/prepare_internal_release.py"
        spec = importlib.util.spec_from_file_location("_flywheel_exporter_fixture", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_actual_exporter_projection_metadata_and_original_production_gate_pass(self):
        # 소스 코드·공개 계약 문서만 복사한다. 기존 사례/원문/DB/인벤토리는 읽지 않는다.
        doc = Path("docs/capability/feature-planning/steps/process.md")
        for root in (self.source, self.target):
            for path in HERE.glob("*.py"):
                shutil.copy2(path, root / distribution.GATE.parent / path.name)
            (root / doc).parent.mkdir(parents=True)
            shutil.copy2(HERE.parents[2] / doc, root / doc)
        code = '''import json,check_feature_flywheel_store as g
census=g.count_gate_rows.census();b={r for d in census.values() for r in d['blocking']};a={r for d in census.values() for r in d['advisory']}-b
print(json.dumps({'blocking':len(b),'advisory_only':len(a),'named_in_falsification_source':len({r for r in b if r in g._falsification_sources()})}))'''
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=self.source / distribution.GATE.parent,
                                text=True, capture_output=True, check=True)
        self.docs["stats.yaml"]["cumulative"]["gate_rows"] = json.loads(result.stdout)
        self.write_sources()
        records = json.loads((self.source / "internal_release_manifest.json").read_text())["files"]
        helper = distribution.GATE.parent / "prepare_flywheel_distribution.py"
        records.append({"path": str(helper), "sha256": distribution.sha((self.source / helper).read_bytes())})
        proof = self.exporter().prepare_feature_flywheel(self.source, self.target, records)
        self.assertEqual(proof["source_identity_kind"], "exporter_file_inventory")
        self.assertEqual(proof["initial_local_cycles"], 0)
        self.assertEqual(proof["historical_cycles"], ["fp-cycle-00"])
        result = subprocess.run([sys.executable, "-B", str(self.target / distribution.GATE)],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FAIL 0", result.stdout)
        self.assertIn("SKIP 0", result.stdout)

    def test_actual_exporter_refuses_missing_required_helper_or_partial_yaml(self):
        records = json.loads((self.source / "internal_release_manifest.json").read_text())["files"]
        exporter = self.exporter()
        self.assertIsNone(exporter.prepare_feature_flywheel(self.source, self.target, []))
        with self.assertRaisesRegex(ValueError, "incomplete_feature"):
            exporter.prepare_feature_flywheel(self.source, self.target, records)
        helper = distribution.GATE.parent / "prepare_flywheel_distribution.py"
        incomplete = [r for r in records if not r["path"].endswith("stats.yaml")]
        incomplete.append({"path": str(helper), "sha256": "missing-fixture"})
        with self.assertRaisesRegex(ValueError, "incomplete_feature"):
            exporter.prepare_feature_flywheel(self.source, self.target, incomplete)

    def test_live_gate_still_rejects_restored_excluded_case_and_missing_historical_record(self):
        self.prepare()
        restored = self.target / "docs/capability/feature-planning/cases/PRIVATE"
        restored.mkdir(parents=True)
        self.assertTrue(any(row[0] == "store.evidence_paths" and row[2] == "FAIL" for row in self.rows()))
        restored.rmdir()
        shutil.rmtree(self.target / distribution.BASE / "cycles/fp-cycle-00")
        self.assertTrue(any(row[0] == "store.open_cycle_records" and row[2] == "FAIL" for row in self.rows()))


if __name__ == "__main__":
    unittest.main()
