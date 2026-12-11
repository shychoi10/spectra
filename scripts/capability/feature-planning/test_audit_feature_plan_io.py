#!/usr/bin/env python3
"""감사 입력 오류의 blocking 판정과 JSON 결과의 기존 파일 보존을 검사한다."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import audit_feature_plan as audit
from common import atomic_io


class AuditIoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-plan-audit-io-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in audit.CASE_FILES:
            (self.root / name).write_text("")

    def test_non_object_retrieval_logs_are_blocking_findings(self):
        for value in ([], None, "text", 42):
            (self.root / audit.LOG_NAME).write_text(json.dumps(value))
            with self.subTest(value=value):
                rows = audit.check_case(self.root)
                self.assertTrue(any(check == "artifact.retrieval_log" and
                                    tier == "blocking" and status == "FAIL"
                                    for check, tier, status, _ in rows))

    def test_failed_result_publication_preserves_previous_output(self):
        output = self.root / "audit.json"
        output.write_bytes(b'{"previous":true}\n')
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        with mock.patch.object(sys, "argv", ["audit", "--no-gates", "--json", str(output)]), \
                mock.patch.object(audit, "iter_cases", return_value=[self.root]), \
                mock.patch.object(audit, "check_case", return_value=[("case.fixture", "blocking", "PASS", "fixture")]), \
                mock.patch.object(audit, "check_gate_reachability", return_value=("gate.fixture", "blocking", "PASS", "fixture")), \
                mock.patch.object(audit.planning_common, "name_resolution_row", return_value=("name.fixture", "blocking", "PASS", "fixture")), \
                mock.patch.object(atomic_io.os, "fsync", side_effect=OSError("synthetic failure")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(OSError):
            audit.main()
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, before)

    def test_source_contract_read_errors_are_reported_by_actual_main(self):
        source = self.root / "doctrine.md"
        source.write_text("**(a) 실제항목**\n", encoding="utf-8")

        def run():
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["audit", "--no-gates"]), \
                    mock.patch.object(audit, "iter_cases", return_value=[]), \
                    mock.patch.object(audit, "registry_gates", return_value=[]), \
                    contextlib.redirect_stdout(out):
                return audit.main(), out.getvalue()

        with mock.patch.object(audit.plan_doc, "SECTION_DOCTRINE_PATH", source):
            self.assertEqual(run()[0], 0)
            source.write_bytes(b"\xff")
            rc, out = run()
            self.assertEqual(rc, 1)
            self.assertIn("case.axis_section_contract", out)
            source.write_text("**(a) 실제항목**\n", encoding="utf-8")
            read_text = Path.read_text
            for error in (PermissionError("denied"), KeyboardInterrupt("stop")):
                def fail_one(path, *args, **kwargs):
                    if path == source:
                        raise error
                    return read_text(path, *args, **kwargs)
                with mock.patch.object(Path, "read_text", fail_one):
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            run()
                    else:
                        self.assertEqual(run()[0], 1)
                self.assertEqual(run()[0], 0)
            source.unlink()
            source.mkdir()
            self.assertEqual(run()[0], 1)
            source.rmdir()
            source.symlink_to(self.root / "missing-source")
            self.assertEqual(run()[0], 1)
            source.unlink()
            self.assertEqual(run()[0], 0)

    def test_case_documents_are_strictly_read_once_and_recover(self):
        (self.root / audit.LOG_NAME).write_text('{"schema_version":3}', encoding="utf-8")
        targets = [self.root / name for name in audit.CASE_FILES if name != audit.LOG_NAME]
        read_text = Path.read_text
        for path in targets:
            path.write_bytes(b"\xff")
            rows = audit.check_case(self.root)
            self.assertIn(("artifact.case_files", "blocking", "FAIL"), [r[:3] for r in rows])
            path.write_text("# 정상 입력\n", encoding="utf-8")
            for error in (PermissionError("denied"), KeyboardInterrupt("stop")):
                def fail_one(candidate, *args, **kwargs):
                    if candidate == path:
                        raise error
                    return read_text(candidate, *args, **kwargs)
                with mock.patch.object(Path, "read_text", fail_one):
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            audit.check_case(self.root)
                    else:
                        self.assertEqual(audit.check_case(self.root)[0][2], "FAIL")
                self.assertEqual(audit.check_case(self.root)[0][2], "PASS")
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=read_text) as spy:
            audit.check_case(self.root)
        for target in targets:
            self.assertEqual(sum(call.args[0] == target for call in spy.call_args_list), 1)

    def reachability(self, gates):
        with mock.patch.object(audit, "__file__", str(self.root / "audit_feature_plan.py")), \
                mock.patch.object(audit, "registry_gates", return_value=gates):
            return audit.check_gate_reachability()

    def test_unreadable_gate_is_blocking_then_recovers(self):
        gate = self.root / "check_feature_fixture.py"
        gates = [("fixture", gate, "FIXTURE")]
        gate.write_bytes(b"\xff--case-dir")
        self.assertEqual(self.reachability(gates)[2], "FAIL")
        gate.write_text("# --case-dir\n", encoding="utf-8")
        original = Path.read_text

        def denied(path, *args, **kwargs):
            if path == gate:
                raise PermissionError("synthetic read failure")
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", denied):
            self.assertEqual(self.reachability(gates)[2], "FAIL")
        recovered = self.reachability(gates)
        self.assertEqual(recovered[2], "PASS")
        self.assertEqual(recovered, self.reachability(gates))

    def test_reachability_counts_only_case_gates(self):
        gate = self.root / "check_feature_case.py"
        gate.write_text("# --case-dir\n", encoding="utf-8")
        (self.root / "check_feature_store.py").write_text("# global store gate\n", encoding="utf-8")
        row = self.reachability([("fixture", gate, "FIXTURE")])
        self.assertEqual(row[2], "PASS")
        self.assertIn("게이트 1건", row[3])

    def test_case_gate_outside_registry_fails(self):
        (self.root / "check_feature_orphan.py").write_text("# --case-dir\n", encoding="utf-8")
        self.assertEqual(self.reachability([])[2], "FAIL")

    def test_zero_case_gates_is_skip(self):
        self.assertEqual(self.reachability([])[2], "SKIP")
        (self.root / "check_feature_store.py").write_text("# global store gate\n", encoding="utf-8")
        self.assertEqual(self.reachability([])[2], "SKIP")


if __name__ == "__main__":
    unittest.main(verbosity=2)
