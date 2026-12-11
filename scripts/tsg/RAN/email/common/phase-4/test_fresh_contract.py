#!/usr/bin/env python3
"""test_fresh_contract.py — E-4 최초 측정 기록을 합성 입력으로 검증한다.

Spec: 각 WG anchor_health_spec §2·§11; internal_deployment_readiness.
Ontology: 기존 scope·transition·audit·tds·sci·ccr 계약 의미와 10 blocking CQ.
Cycle: 최초 준비·전이·멱등 확인·기록 저장·재실행·기록 변경 거부.
배경: 실제 DB·메일·모델 없이 첫 설치의 기록 보존과 오류 전파를 검사한다.
사용: python3 -m unittest discover -s scripts/tsg/RAN/email/common/phase-4 -p 'test_*.py'.
LLM 호출: 없음. 외부 네트워크·서비스 호출 없음.
"""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import io
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
PROJECT = next(p for p in HERE.parents if (p / ".git").exists())
_spec = importlib.util.spec_from_file_location("test_email_e4_fresh", HERE / "initialize_fresh_contract.py")
fresh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fresh)


class FreshFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.stack = []
        for target, value in (("ROOT", self.root),):
            self.start(patch.object(fresh, target, value))
        self.start(patch.dict(os.environ, {fresh.contract.FRESH_ROOT_ENV: fresh.FRESH_ROOT.as_posix()}))
        self.wg = "RAN1"
        self.directory = self.root / fresh.FRESH_ROOT / self.wg
        config = self.root / fresh.CONFIG
        config.parent.mkdir(parents=True)
        config.write_bytes((PROJECT / fresh.CONFIG).read_bytes())
        for wg in range(1, 6):
            relative = Path(f"scripts/tsg/RAN/email/RAN{wg}/phase-4/verification/cq_probe_anchor_health.py")
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((PROJECT / relative).read_bytes())
        self.audit = dict(nodes=25, rels=20, anchors_total=20, active=8, stale=0, candidate=12)
        self.scope = dict(hubs_total=1, hubs_decidable=1, population=8, population_decidable=8,
                          decidable={"38.1": 8}, undecidable={})
        self.transition = dict(stale_total=3, si_value=.375, release_supersession_exempt=False)
        self.evidence = dict(era_starts={"Rel-20": "2025-01-01T00:00:00"},
                             predicate_stale=3, live_stale=0, transition_applied=False)
        self.ident = {"build_id": "2026-10-26T00:00:00+00:00", "sources": {"source.json": "fake"}}
        self.state = {"steps": {}}
        self.stats = fresh.phase4(self.wg) / "s3_release_supersession_si_stats.json"
        self.runs = 0
        self.failure = None
        self.m01 = SimpleNamespace(STATS_PATH=self.stats, main=self.run_original,
                                   measure_audit=self.measure_audit)
        self.start(patch.object(fresh, "module", side_effect=self.modules))
        self.start(patch.object(fresh, "measure_scope", side_effect=lambda _: self.live()))
        self.start(patch.object(fresh, "identity", side_effect=lambda _: (deepcopy(self.ident), self.state)))
        self.start(patch.object(fresh, "qdrant_counts", return_value=(
            {"ts_sections_points": 4, "email_chunks_points": 10}, {"method": "fixture exact"})))

    def start(self, mock):
        result = mock.start()
        self.addCleanup(mock.stop)
        return result

    def live(self):
        evidence = deepcopy(self.evidence)
        evidence.update(live_stale=self.audit["stale"], transition_applied=self.audit["stale"] == self.transition["stale_total"])
        return dict(scope=deepcopy(self.scope), transition=deepcopy(self.transition),
                    audit=deepcopy(self.audit), measure=evidence)

    def modules(self, wg, prefix, **kwargs):
        if prefix == "01":
            return self.m01
        if prefix == "02":
            return SimpleNamespace(measure_tds_section=lambda: (
                dict(points=4, groups=2, multi_groups=2, all_pairs=2), {"collection": "fixture_ts"}))
        if prefix == "03":
            groups = {ch: {ch: [ch + "a", ch + "b", ch + "c", ch + "d"]}
                      for ch in fresh.contract.SEM_CHANNELS}
            groups["easy"] = {"easy": [f"thread{i}" for i in range(8)]}
            return SimpleNamespace(measure_sci_section=lambda: (
                {"points": 10, "channels": {
                    **{ch: {"entities": 1, "edges": 4, "pairs": 6, "d_max": 4}
                       for ch in fresh.contract.SEM_CHANNELS},
                    "easy": {"entities": 1, "edges": 8, "pairs": 28, "d_max": 8}},
                 "total_pairs": 46, "easy_states": {"active": self.audit["active"], "stale": self.audit["stale"]},
                 "easy_exempt": 0, "easy_vector_pairs": 28,
                 **fresh.contract.sci_measurement_samples(groups, set())}, {"collection": "fixture_email"}))
        if prefix == "05":
            audit = dict(nodes=self.audit["nodes"], rels=self.audit["rels"],
                         anchors=self.audit["anchors_total"],
                         states={key: self.audit[key] for key in ("active", "stale", "candidate")},
                         candidate_channels={ch: 4 for ch in fresh.contract.SEM_CHANNELS})
            driver = MagicMock()
            driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {
                "n": 4, "cbm": 0, "cmm": 0, "cbtd": 2}
            return SimpleNamespace(NEO4J_URI="fixture", NEO4J_AUTH=("x", "x"), READ_ACCESS="READ",
                                   GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                                   run_audit=lambda session: deepcopy(audit))
        return SimpleNamespace(measure_ccr_section=lambda: (
            {"naive": {"Spec": {"population": 1, "covered": 1, "ccr": 0.0}},
             "states": {k: self.audit[k] for k in ("active", "stale", "candidate")},
             "cr_dual": {"cr_pop": 1, "dual": 1}, "ts_points": 4,
             "pairs": {"kg": 2, "embedded": 2, "unembedded": 0, "embedded_only": 0}}, {"ts_collection": "fixture_ts"}))

    def measure_audit(self, audit):
        rec = fresh.read(self.stats)
        return ({"stored": rec["audit_after"], "live": deepcopy(audit)},
                {"record_sha256": fresh.file_hash(self.stats)})

    def done(self, stage):
        self.state["steps"][f"email.p4.{stage}@{self.wg}"] = {"status": "done", "exit": 0}

    def prepare(self):
        fresh.prepare(self.wg, deepcopy(self.ident), self.state)
        self.done("prepare_contract")

    def transition_run(self, idempotent=False):
        fresh.execute_transition(self.wg, deepcopy(self.ident), self.state, idempotent=idempotent)
        self.done("verify_supersession" if idempotent else "supersession")

    def run_original(self, argv):
        self.runs += 1
        if self.failure == "before_main":
            raise SystemExit("fixture interrupted before original main")
        before = deepcopy(self.audit)
        if self.failure == "partial_transition":
            self.audit.update(active=7, stale=1)
            raise SystemExit("fixture interrupted during original SET loop")
        self.audit.update(fresh.expected_after(self.audit, self.transition))
        rec = {"run_ts": fresh.now(), "version": "fixture_original",
               "audit_before": before, "audit_after": deepcopy(self.audit),
               "si": {"numerator_stale": self.transition["stale_total"],
                      "si_value": self.transition["si_value"],
                      "denominator_decidable_population": self.scope["population_decidable"]},
               "idempotency": {"residual_active_satisfying_predicate": 0},
               "invariants": {"active_plus_stale_preserved": True, "stale_outside_decidable_hubs": 0}}
        self.stats.parent.mkdir(parents=True, exist_ok=True)
        if self.failure == "partial_json":
            self.stats.write_text('{"audit_before":')
            raise SystemExit("fixture interrupted while writing JSON")
        self.stats.write_text(json.dumps(rec))
        if self.failure == "after_stats":
            raise SystemExit("fixture interrupted before receipt")

    def full(self):
        self.prepare()
        self.transition_run()
        self.transition_run(idempotent=True)
        fresh.seal(self.wg, deepcopy(self.ident), self.state)

    def test_dataset_rejects_stale_or_missing_producer_pin(self):
        path = self.root / fresh.CONFIG
        original = fresh.read(path)
        for pins in ({**original["predicate_ast_sha256"], "RAN1": "0" * 64}, {}, None):
            value = deepcopy(original)
            value["predicate_ast_sha256"] = pins
            path.write_text(json.dumps(value))
            with self.subTest(pins=pins), self.assertRaises(fresh.Refused):
                fresh.dataset()

    def test_transition_record_rejects_noninteger_counts_and_preserves_saved_bytes(self):
        plan = dict(scope=deepcopy(self.scope), transition=deepcopy(self.transition),
                    measure=deepcopy(self.evidence), audit_before=deepcopy(self.audit),
                    expected_after=fresh.expected_after(self.audit, self.transition))
        self.run_original([])
        saved = self.stats.read_bytes()
        original = fresh.read(self.stats)
        fresh.valid_record(original, plan, idempotent=False)
        for value in (None, [], False):
            with self.subTest(record=value), self.assertRaises(fresh.Refused):
                fresh.valid_record(value, plan, idempotent=False)
        cases = [
            ('audit_before', 'stale', False), ('audit_after', 'stale', 3.0),
            ('si', 'numerator_stale', 3.0), ('si', 'denominator_decidable_population', 8.0),
            ('idempotency', 'residual_active_satisfying_predicate', False),
            ('invariants', 'stale_outside_decidable_hubs', False),
        ]
        for group, key, value in cases:
            changed = deepcopy(original)
            changed[group][key] = value
            with self.subTest(group=group, key=key), self.assertRaises(fresh.Refused):
                fresh.valid_record(changed, plan, idempotent=False)
            self.assertEqual(self.stats.read_bytes(), saved)
            fresh.valid_record(original, plan, idempotent=False)
        for group in ('si', 'invariants', 'idempotency'):
            for value in (None, []):
                changed = deepcopy(original)
                changed[group] = value
                with self.subTest(group=group, value=value), self.assertRaises(fresh.Refused):
                    fresh.valid_record(changed, plan, idempotent=False)
                self.assertEqual(self.stats.read_bytes(), saved)

    def test_immutable_permission_failures_close_fd_preserve_bytes_and_retry(self):
        target = self.root / 'immutable-permission.json'
        actual = fresh.tempfile.mkstemp
        for exception in (OSError, KeyboardInterrupt):
            opened = []
            def track(*args, **kwargs):
                result = actual(*args, **kwargs)
                opened.append(result[0])
                return result
            with self.subTest(exception=exception.__name__), \
                    patch.object(fresh.tempfile, 'mkstemp', side_effect=track), \
                    patch.object(fresh.os, 'fchmod', side_effect=exception('synthetic mode')), \
                    self.assertRaises(exception):
                fresh.immutable(target, {'fixture': 1})
            for descriptor in opened:
                with self.assertRaises(OSError): os.fstat(descriptor)
            self.assertFalse(target.exists())
            self.assertFalse(list(self.root.rglob('.e4-*')))
            fresh.immutable(target, {'fixture': 1})
            before = target.read_bytes()
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(fresh.Refused): fresh.immutable(target, {'fixture': 2})
            self.assertEqual(target.read_bytes(), before)
            fresh.immutable(target, {'fixture': 1})
            self.assertEqual(target.read_bytes(), before)
            target.unlink()

    def test_initial_measurement_identity_drift_leaves_no_plan_and_repair_retries(self):
        original = deepcopy(self.ident)
        def drifting_measure(_):
            live = self.live()
            self.ident['build_id'] = 'changed-during-measurement'
            return live
        with patch.object(fresh, 'measure_scope', side_effect=drifting_measure), \
                self.assertRaises(fresh.Refused):
            fresh.prepare(self.wg, original, self.state)
        self.assertFalse((self.directory / 'plan.json').exists())
        self.assertFalse((self.directory / fresh.contract.CONTRACT_NAME).exists())
        self.assertFalse((fresh.phase4(self.wg) / 'cq_test_dataset.json').exists())
        self.ident = original
        self.prepare()
        saved = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.prepare()
        self.assertEqual({p: p.read_bytes() for p in saved}, saved)

    def test_dataset_rejects_source_change_without_repinning(self):
        path = self.root / "scripts/tsg/RAN/email/RAN1/phase-4/verification/cq_probe_anchor_health.py"
        path.write_text(path.read_text().replace("def cq3():", "def cq3():\n    return None"))
        with self.assertRaises(fresh.Refused):
            fresh.dataset()

    def test_missing_producer_refuses_before_immutable_dataset_creation(self):
        path = self.root / "scripts/tsg/RAN/email/RAN1/phase-4/verification/cq_probe_anchor_health.py"
        path.unlink()
        with self.assertRaises(fresh.Refused):
            self.prepare()
        self.assertFalse((fresh.phase4(self.wg) / "cq_test_dataset.json").exists())

    def test_fresh_all_seven_sections_and_ten_blocking_dataset(self):
        self.full()
        doc = fresh.read(self.directory / fresh.contract.CONTRACT_NAME)
        self.assertEqual(len(doc["ratifications"]), 2)
        self.assertEqual({key for entry in doc["ratifications"] for key in entry["sections"]}, fresh.SECTIONS)
        sections = doc["ratifications"][-1]["sections"]
        self.assertEqual(sections["audit"]["manifest"]["audit"]["nodes"], 25)
        self.assertEqual(sections["sci"]["eligible_entities"], {ch: 1 for ch in fresh.contract.SCI_CHANNELS})
        self.assertEqual(len(sections["sci"]["samples"]), 4)
        data = fresh.read(fresh.phase4(self.wg) / "cq_test_dataset.json")
        self.assertEqual(len(data["questions"]), 10)
        self.assertTrue(all(q["blocking"] for q in data["questions"]))
        first = fresh.read(self.directory / "first_transition.json")
        second = fresh.read(self.directory / "idempotent_transition.json")
        self.assertEqual(first["initial_audit"]["active"], 8)
        self.assertEqual(first["record"]["audit_before"]["active"], 8)
        self.assertEqual(first["record"]["audit_after"]["active"], 5)
        self.assertEqual(second["record"]["audit_before"], second["record"]["audit_after"])
        self.assertEqual(self.runs, 2)

    def test_repeated_prepare_and_seal_preserve_bytes_and_sequence(self):
        self.full()
        files = {p: p.read_bytes() for p in self.directory.rglob("*") if p.is_file()}
        self.prepare()
        self.transition_run()
        self.transition_run(idempotent=True)
        fresh.seal(self.wg, deepcopy(self.ident), self.state)
        self.assertEqual(files, {p: p.read_bytes() for p in files})
        self.assertEqual(self.runs, 2)

    def test_transition_interruption_recovers_existing_first_stats_without_rerun(self):
        self.prepare()
        self.failure = "after_stats"
        with self.assertRaises(SystemExit): self.transition_run()
        record = self.stats.read_bytes()
        self.failure = None
        self.transition_run()
        self.assertEqual(self.runs, 1)
        self.assertEqual(self.stats.read_bytes(), record)
        self.assertEqual(fresh.read(self.directory / "first_transition.json")["record_sha256"], fresh.file_hash(self.stats))

    def test_partial_property_transition_keeps_original_plan_audit(self):
        self.prepare()
        self.failure = "partial_transition"
        with self.assertRaises(SystemExit): self.transition_run()
        self.failure = None
        self.transition_run()
        first = fresh.read(self.directory / "first_transition.json")
        self.assertEqual(first["initial_audit"]["active"], 8)
        self.assertEqual(first["record"]["audit_before"]["active"], 7)
        self.assertEqual(len(first["attempts"]), 2)
        self.assertEqual(first["record"]["audit_after"]["active"], 5)

    def test_partial_stats_are_preserved_before_retry(self):
        self.prepare()
        self.failure = "partial_json"
        with self.assertRaises(SystemExit): self.transition_run()
        partial = self.stats.read_bytes()
        self.failure = None
        self.transition_run()
        receipts = list((self.directory / "attempts").glob("transition-partial-*.receipt"))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(bytes.fromhex(fresh.read(receipts[0])["bytes_hex"]), partial)

    def test_idempotent_interruption_recovers_without_third_main(self):
        self.prepare(); self.transition_run()
        self.failure = "after_stats"
        with self.assertRaises(SystemExit): self.transition_run(idempotent=True)
        first_bytes = (self.directory / "first_transition.json").read_bytes()
        self.failure = None
        self.transition_run(idempotent=True)
        self.assertEqual(self.runs, 2)
        self.assertEqual((self.directory / "first_transition.json").read_bytes(), first_bytes)

    def test_idempotent_retry_with_unchanged_first_stats_runs_original(self):
        self.prepare(); self.transition_run()
        self.failure = "before_main"
        with self.assertRaises(SystemExit): self.transition_run(idempotent=True)
        self.failure = None
        self.transition_run(idempotent=True)
        self.assertEqual(self.runs, 3)
        self.assertEqual(len(fresh.read(self.directory / "idempotent_transition.json")["attempts"]), 2)

    def test_seal_recovery_after_contract_append_preserves_two_entries(self):
        self.prepare(); self.transition_run(); self.transition_run(idempotent=True)
        original = fresh.immutable
        def interrupted(path, value):
            if path.name == "sealed.json": raise SystemExit("fixture after append")
            return original(path, value)
        with patch.object(fresh, "immutable", side_effect=interrupted):
            with self.assertRaises(SystemExit): fresh.seal(self.wg, deepcopy(self.ident), self.state)
        before = (self.directory / fresh.contract.CONTRACT_NAME).read_bytes()
        fresh.seal(self.wg, deepcopy(self.ident), self.state)
        self.assertEqual((self.directory / fresh.contract.CONTRACT_NAME).read_bytes(), before)
        self.assertEqual(len(fresh.read(self.directory / fresh.contract.CONTRACT_NAME)["ratifications"]), 2)

    def test_cq_dataset_drift_refused_before_seal(self):
        self.prepare(); self.transition_run(); self.transition_run(idempotent=True)
        path = fresh.phase4(self.wg) / "cq_test_dataset.json"
        data = fresh.read(path); data["questions"][0]["blocking"] = False; path.write_text(json.dumps(data))
        with self.assertRaises(fresh.Refused): fresh.seal(self.wg, deepcopy(self.ident), self.state)
        self.assertEqual(len(fresh.read(self.directory / fresh.contract.CONTRACT_NAME)["ratifications"]), 1)

    def test_source_or_build_identity_drift_refused(self):
        self.prepare()
        for key in ("build_id", "sources"):
            changed = deepcopy(self.ident); changed[key] = "changed"
            with self.assertRaises(fresh.Refused): fresh.execute_transition(self.wg, changed, self.state, idempotent=False)
        self.assertEqual(self.runs, 0)

    def test_scope_predicate_and_conservation_drift_refused(self):
        self.prepare()
        cases = ((self.scope, "population", 9), (self.transition, "stale_total", 4), (self.audit, "nodes", 26))
        for mapping, key, value in cases:
            old = mapping[key]; mapping[key] = value
            with self.assertRaises(fresh.Refused): self.transition_run()
            mapping[key] = old
        self.assertEqual(self.runs, 0)

    def test_prior_unbound_logs_refused_without_contract_creation(self):
        self.stats.parent.mkdir(parents=True)
        self.stats.write_text('{"old":"historical"}')
        with self.assertRaises(fresh.Refused): self.prepare()
        self.assertFalse((self.directory / "plan.json").exists())

    def test_unreceipted_stats_after_prepare_refused_without_overwrite(self):
        self.prepare()
        self.stats.parent.mkdir(parents=True, exist_ok=True); self.stats.write_text('{"foreign":true}')
        before = self.stats.read_bytes()
        with self.assertRaises(fresh.Refused): self.transition_run()
        self.assertEqual(self.stats.read_bytes(), before)
        self.assertEqual(self.runs, 0)

    def test_missing_e4_prerequisite_refused(self):
        self.prepare(); self.state["steps"].clear()
        with self.assertRaises(fresh.Refused): self.transition_run()
        self.assertEqual(self.runs, 0)

    def test_seal_mismatch_refuses_automatic_reratification(self):
        self.full()
        before = (self.directory / fresh.contract.CONTRACT_NAME).read_bytes()
        with patch.object(fresh, "qdrant_counts", return_value=({"ts_sections_points": 99, "email_chunks_points": 10}, {})):
            with self.assertRaises(fresh.Refused): fresh.seal(self.wg, deepcopy(self.ident), self.state)
        self.assertEqual((self.directory / fresh.contract.CONTRACT_NAME).read_bytes(), before)

    def test_first_receipt_or_actual_stats_tamper_refused(self):
        self.prepare(); self.transition_run(); self.transition_run(idempotent=True)
        first = self.directory / "first_transition.json"
        data = fresh.read(first); data["record"]["audit_after"]["nodes"] += 1
        first.write_text(json.dumps(data))
        with self.assertRaises(fresh.Refused): fresh.seal(self.wg, deepcopy(self.ident), self.state)
        self.assertEqual(len(fresh.read(self.directory / fresh.contract.CONTRACT_NAME)["ratifications"]), 1)

    def test_ran5_release_exemption_measured_as_none_and_zero_transition(self):
        self.wg = "RAN5"; self.directory = self.root / fresh.FRESH_ROOT / self.wg
        self.stats = fresh.phase4(self.wg) / "s3_release_supersession_si_stats.json"
        self.m01.STATS_PATH = self.stats
        self.transition.update(stale_total=0, si_value=None, release_supersession_exempt=True,
                               era_inversions=[[17, 18]])
        self.full()
        val, _ = fresh.contract.current(self.wg, "transition", self.directory / fresh.contract.CONTRACT_NAME)
        self.assertTrue(val["release_supersession_exempt"])
        self.assertIsNone(val["si_value"])
        self.assertEqual(self.audit["active"], 8)
        self.assertEqual(self.runs, 2)

    def test_invalid_blocking_config_refused_before_plan_written(self):
        cfg = fresh.read(self.root / fresh.CONFIG); cfg["questions"][4]["blocking"] = False
        (self.root / fresh.CONFIG).write_text(json.dumps(cfg))
        with self.assertRaises(fresh.Refused): self.prepare()
        self.assertFalse((self.directory / "plan.json").exists())

    def test_legacy_contract_root_stays_default_and_fresh_requires_explicit_root(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("docs/tsg/RAN/email/RAN1/phase-4", str(fresh.contract.contract_path("RAN1")))
            with self.assertRaises(fresh.Refused): fresh.wg_dir("RAN1")
        with patch.dict(os.environ, {fresh.contract.FRESH_ROOT_ENV: "docs/old"}):
            with self.assertRaises(fresh.Refused): fresh.wg_dir("RAN1")


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        change = patch.object(fresh, "ROOT", self.root); change.start(); self.addCleanup(change.stop)
        self.wg = "RAN1"
        self.scope = {"wgs": [self.wg], "written": {}}
        self.resources = {"neo4j": {self.wg: {"store_id": "new-store", "counts": {"EmailThread": 3}}},
                          "qdrant": {"ran1_email_chunks": {"count": 10, "config": {"size": 1024}}}}
        import run_bootstrap
        probe = patch.object(run_bootstrap, "resource_checkpoint", return_value=deepcopy(self.resources))
        self.probe = probe.start(); self.addCleanup(probe.stop)
        self.state = {"schema": 2, "started": "fresh-build-1", "context": {"scope": self.scope, "model": {"revision": "fixed"}},
                      "resources": self.resources, "artifacts": {}, "steps": {
                          f"email.p3.{stage}@RAN1": {"status": "done", "exit": 0, "finished": "measured"}
                          for stage in fresh.E3}}
        for name in ("data/corpus/tsg/RAN/email/RAN1/source/messages/a.json",
                     "data/corpus/tsg/RAN/email/RAN1/threads.jsonl",
                     "logs/tsg/RAN/email/RAN1/phase-3/s4_theta_derivation.json"):
            path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text("{}")
            self.state["artifacts"][name] = fresh.file_hash(path)
        cfg = self.root / fresh.CONFIG; cfg.parent.mkdir(parents=True); cfg.write_bytes((PROJECT / fresh.CONFIG).read_bytes())
        path = self.root / "logs/common/bootstrap/scope.json"; path.parent.mkdir(parents=True); path.write_text(json.dumps(self.scope))
        self.save()

    def save(self):
        (self.root / "logs/common/bootstrap/state.json").write_text(json.dumps(self.state))

    def test_identity_binds_build_scope_sources_e3_and_actual_store_collection(self):
        value, _ = fresh.identity(self.wg)
        self.assertEqual(value["build_id"], "fresh-build-1")
        self.assertEqual(value["resources"], self.resources)
        self.assertEqual(len(value["sources"]), 3)
        self.assertEqual(len(value["e3_steps"]), 7)
        self.assertEqual(value["scope_sha256"], fresh.file_hash(self.root / "logs/common/bootstrap/scope.json"))

    def test_source_sha_drift_and_missing_source_receipt_refused(self):
        path = self.root / "data/corpus/tsg/RAN/email/RAN1/source/messages/a.json"
        path.write_text('{"changed":true}')
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)
        path.write_text("{}")
        self.state["artifacts"].pop("data/corpus/tsg/RAN/email/RAN1/source/messages/a.json"); self.save()
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)

    def test_incomplete_e3_and_scope_mismatch_refused(self):
        key = "email.p3.cq@RAN1"
        self.state["steps"][key]["status"] = "failed"; self.save()
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)
        self.state["steps"][key]["status"] = "done"; self.save()
        (self.root / "logs/common/bootstrap/scope.json").write_text('{"wgs":["RAN2"]}')
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)

    def test_store_or_collection_checkpoint_mismatch_and_connection_failure_refused(self):
        changed = deepcopy(self.resources); changed["neo4j"]["RAN1"]["store_id"] = "other-store"
        self.probe.return_value = changed
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)
        changed = deepcopy(self.resources); changed["qdrant"]["ran1_email_chunks"]["count"] += 1
        self.probe.return_value = changed
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)
        self.probe.side_effect = fresh.Refused("fixture unavailable")
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)

    def test_old_unfingerprinted_state_and_absent_actual_db_refused(self):
        self.state["schema"] = 1; self.save()
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)
        self.state["schema"] = 2; self.state["resources"] = {}; self.save(); self.probe.return_value = {}
        with self.assertRaises(fresh.Refused): fresh.identity(self.wg)


class RealSourceTests(unittest.TestCase):
    def setUp(self):
        # 측정 모듈의 import-time auth는 명시적 fixture만 사용한다. 호스트 .env와
        # 실제 서비스는 이 시험의 입력이 아니며, 호출되면 즉시 실패한다.
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        registry = Path(temporary.name) / "embedding-fixture.json"
        registry.write_text(json.dumps({
            "encoders": {"e4-fixture": {"model": "fixture/local-model",
                "revision": "a" * 40, "dim": 8, "max_tokens": 32}},
            "collections": {"e4_fixture_extra_chunks": "e4-fixture"},
        }))
        env = patch.dict(os.environ, {
            "NEO4J_USER": "fixture-user",
            "NEO4J_PASSWORD": "fixture-not-a-service-credential",
            "SPECTRA_EMBEDDING_CONFIG": str(registry),
        })
        env.start()
        self.addCleanup(env.stop)
        with patch.object(sys, "path", [str(PROJECT / "scripts/common"), *sys.path]):
            from common import credentials
        from neo4j import GraphDatabase
        for guard in (
            patch.object(credentials, "env_file_values", side_effect=AssertionError("host .env forbidden")),
            patch.object(GraphDatabase, "driver", side_effect=AssertionError("DB forbidden")),
            patch.object(socket.socket, "connect", side_effect=AssertionError("socket forbidden")),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def test_measurement_import_for_all_wgs_has_no_contract_or_service_call_and_main_refuses(self):
        # 기존 측정 함수를 import하고 driver/socket을 금지하여 eager current 회피를 검증한다.
        from neo4j import GraphDatabase
        with patch.dict(os.environ, {fresh.contract.FRESH_ROOT_ENV: "logs/fixture-no-contract"}), patch.object(
                GraphDatabase, "driver", side_effect=AssertionError("DB forbidden")), patch.object(
                    socket.socket, "connect", side_effect=AssertionError("socket forbidden")):
            for wg in range(1, 6):
                for prefix in ("01", "02", "03", "04"):
                    with self.subTest(wg=wg, prefix=prefix):
                        module = fresh.module(f"RAN{wg}", prefix)
                        self.assertTrue(module._EMAIL_E4_MEASUREMENT_ONLY)
                        with self.assertRaises(SystemExit): module.main([])
                        self.assertFalse(any(key.startswith("EXPECTED") for key in vars(module)))

    def test_original_temporal_predicate_and_ran5_exemption_are_used(self):
        from datetime import datetime
        for wg in range(1, 6):
            module = fresh.module(f"RAN{wg}", "01")
            rows = [{"hub": "38.1", "n_anchor": 2, "variant_releases": ["Rel-20"]}]
            edges = [{"state": "active", "tv": "2020-01-01T00:00:00Z"},
                     {"state": "active", "tv": "2025-01-01T00:00:00+09:00"}]
            audit = dict(nodes=3, rels=2, anchors_total=2, active=2, stale=0, candidate=0)
            eras = {f"Rel-{n}": (datetime(2002+n, 1, 1), {"era_start": f"{2002+n}-01-01T00:00:00"}) for n in range(16, 21)}
            def query(_session, cypher, **kwargs):
                return edges if cypher == module.CY_HUB_EDGES else [{"rel": "Rel-20", "boundary_mtg": 10}]
            with patch.object(module, "q", side_effect=query), patch.object(module, "derive_era_starts", return_value=eras), patch.object(module, "_stored_si_record", return_value=None):
                value, evidence = module.measure_transition(object(), rows, audit)
                self.assertEqual(value["stale_total"], 1)
                self.assertEqual(value["si_value"], .5)
                self.assertFalse(evidence["transition_applied"])
                inverted = deepcopy(eras); inverted["Rel-18"] = (datetime(2030, 1, 1), {"era_start": "2030-01-01T00:00:00"})
                with patch.object(module, "derive_era_starts", return_value=inverted):
                    if wg == 5:
                        value, _ = module.measure_transition(object(), rows, audit)
                        self.assertTrue(value["release_supersession_exempt"])
                        self.assertEqual(value["stale_total"], 0)
                        self.assertIsNone(value["si_value"])
                    else:
                        with self.assertRaises(SystemExit): module.measure_transition(object(), rows, audit)

    def test_ran3_scope_and_boundary_ambiguity_refuse_before_ratification(self):
        module = fresh.module('RAN3', '01')
        row = {'hub': '38.1', 'n_anchor': 1, 'variant_releases': ['Rel-20']}
        for rows in ([row, row], [{**row, 'hub': None}], [{**row, 'n_anchor': True}],
                     [{**row, 'variant_releases': ['invalid']}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError): module._scope_of(rows)
        for rows in ([], [{'rel': 'Rel-20', 'boundary_mtg': True}],
                     [{'rel': None, 'boundary_mtg': 10}],
                     [{'rel': 'Rel-20', 'boundary_mtg': 10}] * 2):
            with self.subTest(rows=rows), patch.object(module, 'q', return_value=rows), self.assertRaises(ValueError):
                module.measure_transition(object(), [row], {'stale': 0})
        with patch.object(module, 'q', return_value=[{'rel': 'Rel-20', 'boundary_mtg': 10}]):
            self.assertEqual(module.boundary_rows(object())[0]['boundary_mtg'], 10)

    def test_ran1_tds_actual_main_identity_publication_and_retry(self):
        self.check_tds_actual_main_identity_publication_and_retry('RAN1')

    def test_ran2_tds_actual_main_identity_publication_and_retry(self):
        self.check_tds_actual_main_identity_publication_and_retry('RAN2')

    def test_ran3_tds_actual_main_identity_publication_and_retry(self):
        self.check_tds_actual_main_identity_publication_and_retry('RAN3')

    def test_ran4_tds_actual_main_identity_publication_and_retry(self):
        self.check_tds_actual_main_identity_publication_and_retry('RAN4')

    def test_ran5_tds_actual_main_identity_publication_and_retry(self):
        self.check_tds_actual_main_identity_publication_and_retry('RAN5')

    def check_tds_actual_main_identity_publication_and_retry(self, wg):
        module = fresh.module(wg, '02')
        points = [dict(id=i, payload=dict(specNumber='38.201', sectionNumber='4.1',
            chunkIndex=1, sectionId='38.201-4.1', specReleases=[f'Rel-{14+i}']), vector=vector)
            for i, vector in enumerate(([1., 0.], [0., 1.], [-1., 0.]), 1)]
        points.append(dict(id=4, payload=dict(specNumber='38.202', sectionNumber='1',
            chunkIndex=1, sectionId='38.202-1', specReleases=[]), vector=[1., 0.]))
        mode, values, closed, responses = {'case': 'normal'}, deepcopy(points), [], []
        def urlopen(request, **kwargs):
            if mode['case'] in ('http', 'http_interrupt'):
                raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('synthetic HTTP')
            body = json.loads(request.data)
            offset = body.get('offset')
            chunk = values[:2] if offset is None else values[2:]
            chunk = deepcopy(chunk)
            if not body['with_vector']:
                for row in chunk: row.pop('vector', None)
            following = 'page2' if offset is None or mode['case'] == 'offset' else None
            response = io.BytesIO(json.dumps({'result': dict(points=chunk, next_page_offset=following)}).encode())
            responses.append(response)
            return response
        class Driver:
            def session(self, **kwargs):
                if kwargs != dict(default_access_mode=module.READ_ACCESS):
                    raise AssertionError('TDS requires READ access')
                if mode['case'] in ('session', 'session_interrupt'):
                    raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('synthetic session')
                return self
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def run(self, query):
                self_query = module.CY_ANCHORED_SECTIONS
                if query != self_query: raise AssertionError(query)
                if mode['case'] in ('query', 'query_interrupt'):
                    raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('synthetic query')
                return [{'sid': None if mode['case'] == 'graph_sid' else '38.201-Rel-15-4.1'}]
            def close(self): closed.append(True)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            target = td / 'stats.json'
            with (patch.multiple(module, _EMAIL_E4_MEASUREMENT_ONLY=False, _ROOT=td,
                    STATS_PATH=target, EXPECTED_POINTS=4, EXPECTED_GROUPS=1,
                    EXPECTED_MULTI_GROUPS=1, EXPECTED_ALL_PAIRS=3, create=True),
                  patch.object(module.urllib.request, 'urlopen', side_effect=urlopen),
                  patch.object(module.GraphDatabase, 'driver', side_effect=lambda *a, **kw: Driver()) as connect,
                  redirect_stdout(io.StringIO())):
                def run():
                    module.main([])
                    return json.loads(target.read_text())
                report = run()
                self.assertEqual((report['pairs_adjacent'], report['pairs_all_c_n_2'],
                    report['pairs_tds_basis'], report['anchored_intersection']['intersection_count']), (2, 3, 2, 1))
                previous = target.read_bytes()
                run()
                self.assertEqual(target.read_bytes(), previous)
                value, _ = module.measure_tds_section()
                self.assertEqual(value, dict(points=4, groups=1, multi_groups=1, all_pairs=3))
                for case in ('duplicate', 'bool_index', 'string_split', 'missing_sid', 'variant_sid',
                        'bad_release', 'bad_vector', 'http', 'http_interrupt', 'offset',
                        'session', 'session_interrupt', 'query', 'query_interrupt', 'graph_sid'):
                    mode['case'], values = case, deepcopy(points)
                    if case == 'duplicate': values[1]['id'] = values[0]['id']
                    if case == 'bool_index': values[0]['payload']['chunkIndex'] = True
                    if case == 'string_split': values[0]['payload']['_v2Split'] = 'false'
                    if case == 'missing_sid': values[0]['payload']['sectionId'] = None
                    if case == 'variant_sid': values[1]['payload']['sectionId'] = '38.201-different'
                    if case == 'bad_release': values[0]['payload']['specReleases'] = ['Rel-15', None]
                    if case == 'bad_vector': values[0]['vector'] = [True, 0.]
                    close_before = len(closed)
                    with self.subTest(wg=wg, case=case), self.assertRaises((ValueError, OSError, SystemExit, KeyboardInterrupt)):
                        run()
                    self.assertEqual(target.read_bytes(), previous)
                    self.assertEqual(len(closed) - close_before, int(case in (
                        'session', 'session_interrupt', 'query', 'query_interrupt', 'graph_sid')))
                    if case in ('duplicate', 'bool_index', 'string_split', 'missing_sid', 'variant_sid', 'bad_release'):
                        with self.assertRaises((ValueError, SystemExit)):
                            module.measure_tds_section()
                    mode['case'], values = 'normal', deepcopy(points)
                    run()
                    self.assertEqual(target.read_bytes(), previous)
                mode['case'], values = 'normal', deepcopy(points)
                for boundary in ('fsync', 'replace'):
                    for fault in (OSError, KeyboardInterrupt):
                        with patch('common.atomic_io.os.' + boundary, side_effect=fault('publication')), self.assertRaises(fault):
                            run()
                        self.assertEqual(target.read_bytes(), previous)
                        self.assertEqual(list(td.glob('.stats.json.*.tmp')), [])
                        run()
                self.assertEqual(target.read_bytes(), previous)
                values[0]['payload']['_v2Split'] = True
                report = run()
                self.assertEqual((report['pairs_adjacent'], report['pairs_tds_basis'], report['pairs_excluded']), (2, 1, 1))
                self.assertEqual(report['groups'][0]['pairs'][0]['excluded_reasons'], ['v2split-endpoint'])
                values = deepcopy(points)
                run()
                self.assertEqual(target.read_bytes(), previous)
                self.assertEqual(points[0]['payload'].get('_v2Split'), None)
                self.assertEqual(len(closed), connect.call_count)
                self.assertTrue(all(response.closed for response in responses))

    def test_ran3_actual_transition_rolls_back_late_failures_and_retries(self):
        module = fresh.module('RAN3', '01')
        initial = {hub: [{'threadKey': hub, 'state': 'active', 'tv': '2020-01-01T00:00:00Z'}]
                   for hub in ('H1', 'H2')}
        class Store:
            def __init__(self, failure):
                self.edges, self.failure = deepcopy(initial), failure
                self.closed = self.commits = self.writes = 0
            def session(self): return self
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def begin_transaction(self): return Transaction(self)
            def close(self): self.closed += 1
        class Transaction:
            def __init__(self, store): self.store, self.edges = store, deepcopy(store.edges)
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def commit(self):
                self.store.edges = deepcopy(self.edges)
                self.store.commits += 1
            def run(self, query, **params):
                store = self.store
                if query == module.CY_AUDIT:
                    stale = sum(e['state'] == 'stale' for rows in self.edges.values() for e in rows)
                    return [dict(nodes=6, rels=4 if store.failure == 'audit' and store.writes else 3,
                        anchors_total=3, active=2-stale, stale=stale, candidate=1)]
                if query == module.CY_SCOPE:
                    return [dict(hub=h, n_anchor=1, variant_releases=['Rel-20']) for h in self.edges]
                if query == module.CY_BOUNDARY: return [dict(rel='Rel-20', boundary_mtg=10)]
                if query == module.CY_MEETING_DATES: return [dict(v='2021-01-01T00:00:00Z')]
                if query == module.CY_HUB_EDGES: return deepcopy(self.edges[params['hub']])
                if query == module.CY_TRANSITION:
                    store.writes += 1
                    if store.failure == 'second' and params['hub'] == 'H2': raise OSError('second write')
                    rows = [r for r in self.edges[params['hub']] if r['state'] == 'active']
                    for row in rows: row['state'] = 'stale'
                    return [{'n': len(rows)}]
                raise AssertionError(query)
        ratified = dict(hubs_total=2, hubs_decidable=2, population=2, population_decidable=2,
                        decidable={'H1': 1, 'H2': 1}, undecidable={})
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'stats.json'
            for failure in ('second', 'audit', 'publish', None):
                store = Store(failure)
                target.write_bytes(b'previous complete record')
                with (patch.object(module, '_EMAIL_E4_MEASUREMENT_ONLY', False),
                      patch.object(module, '_ROOT', Path(td)), patch.object(module, 'STATS_PATH', target),
                      patch.object(module, 'load_ratified_scope', return_value=ratified),
                      patch.object(module.GraphDatabase, 'driver', return_value=store),
                      patch('common.atomic_io.os.replace', wraps=os.replace) as replace,
                      redirect_stdout(io.StringIO())):
                    if failure == 'publish': replace.side_effect = OSError('publish')
                    if failure:
                        with self.assertRaises((OSError, SystemExit)): module.main([])
                        self.assertEqual(target.read_bytes(), b'previous complete record')
                        self.assertEqual(store.commits, int(failure == 'publish'))
                        self.assertEqual(store.edges == initial, failure != 'publish')
                        replace.side_effect = None
                        store.failure = None
                    module.main([])
                    report = json.loads(target.read_text())
                    self.assertEqual(report['si']['si_value'], 1.)
                    writes = store.writes
                    module.main([])
                    self.assertEqual(store.writes, writes)
                    self.assertTrue(all(r['new_stale'] == 0 for r in json.loads(target.read_text())['per_hub']))
                    self.assertFalse(list(Path(td).glob('.*.tmp')))
                self.assertEqual(store.closed, 3 if failure else 2)

    def test_original_cq_all_ten_predicates_and_blocking_unchanged(self):
        import ast
        import hashlib
        expected = json.loads((PROJECT / fresh.CONFIG).read_text())["predicate_ast_sha256"]
        for wg in range(1, 6):
            name = f"scripts/tsg/RAN/email/RAN{wg}/phase-4/verification/cq_probe_anchor_health.py"
            tree = ast.parse((PROJECT / name).read_text())
            names = [f"cq{i}" for i in range(1, 11)] + ["finalize"]
            chosen = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names
                      or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ORDER" for t in n.targets)]
            actual = hashlib.sha256(ast.dump(ast.Module(body=chosen, type_ignores=[]), include_attributes=False).encode()).hexdigest()
            self.assertEqual(actual, expected[f"RAN{wg}"])
            self.assertEqual(len([n for n in chosen if isinstance(n, ast.FunctionDef)]), 11)


if __name__ == "__main__":
    unittest.main()
