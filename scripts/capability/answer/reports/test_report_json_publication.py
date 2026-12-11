#!/usr/bin/env python3
"""실제 보고서 검사·CLI·JSON 저장 함수를 서비스 없이 실행해 오류와 복구를 검사한다."""
import ast
import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import atomic_io
from common.markdown_structure import fence_mask


class ReportJsonPublicationTests(unittest.TestCase):
    def test_block_result_uses_atomic_publication_and_preserves_summary(self):
        source = Path(__file__).with_name("validate_block_report.py")
        tree = ast.parse(source.read_text())
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == "save_json_result"]
        self.assertEqual(len(nodes), 1)
        scope = {"Path": Path, "BlockValidation": object,
                 "write_json_atomic": atomic_io.write_json_atomic, "print": lambda *args, **kwargs: None}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), scope)
        finding = SimpleNamespace(check_id="fixture", layer=1, severity="FAIL", description="source mismatch",
                                  expected="original", actual="different", detail="fixture")
        validation = SimpleNamespace(block_id="fixture", findings=[finding], pass_count=0, warn_count=0, fail_count=1)
        with tempfile.TemporaryDirectory(prefix="spectra-report-json-") as directory:
            output = Path(directory) / "validation.json"
            output.write_bytes(b'{"previous":true}\n')
            for operation in ("fsync", "replace"):
                with self.subTest(operation=operation), mock.patch.object(
                        atomic_io.os, operation, side_effect=OSError("synthetic failure")), self.assertRaises(OSError):
                    scope["save_json_result"]([validation], output)
                self.assertEqual(output.read_bytes(), b'{"previous":true}\n')
                self.assertEqual(list(Path(directory).iterdir()), [output])
            scope["save_json_result"]([validation], output)
            result = json.loads(output.read_text())
            self.assertEqual(result["summary"], {"total_blocks": 1, "total_findings": 1,
                                                "total_pass": 0, "total_warn": 0, "total_fail": 1})
            self.assertEqual(result["blocks"]["fixture"]["findings"][0]["actual"], "different")


class BlockValidationBoundaryTests(unittest.TestCase):
    """실제 main·파서·검사 함수를 실행하고 DB 전송 경계만 대체한다."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-block-validation-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.report = self.directory / "RAN1122b_RX_D_fixture.md"
        self.output = self.directory / "validation.json"
        self.text = (
            "**블록**: RX-D — Fixture\n**미팅**: RAN1#122b\n"
            "| 블록 관련 Agreement | 0건 |\n| FFS: 0건 |\n"
            "| Conclusion/WA | 0건 |\n"
            "| 관련 CR | 총 0건 (이번 미팅 0, 최근 0, 이력 0) |\n"
            "| 관련 TR | 0건 |\n| 미팅 전체 TDoc | 0건 |\n"
            "| TDoc 원문 검색 | 0건 |\n| TS 조문 검색 | 0건 |\n"
            "| CR 변경 본문 검색 | 0건 |\n| TR 연구 검색 | 0건 |\n"
        ) + "\n".join(f"## §{i} Fixture\n검사할 본문\n" for i in range(6))
        self.report.write_text(self.text, encoding="utf-8")

        source = Path(__file__).with_name("validate_block_report.py")
        nodes = [node for node in ast.parse(source.read_text()).body
                 if isinstance(node, (ast.ClassDef, ast.FunctionDef))]
        self.module = ModuleType("spectra_block_validation_fixture")
        self.module.__dict__.update(
            __file__=str(source), argparse=argparse, json=json, os=os, re=re, sys=sys,
            dataclass=dataclass, field=field, Path=Path, DEFAULT_REPORT_DIR=self.directory,
            BLOCK_IDS=["RX-A", "RX-B", "RX-C", "RX-D", "RX-E", "RX-F", "TX-A", "TX-B", "TX-C"],
            NEO4J_URI="bolt://fixture.invalid", write_json_atomic=atomic_io.write_json_atomic,
            fence_mask=fence_mask,
        )
        self.auth = mock.Mock(return_value=("fixture", "fixture"))
        self.module.credentials = SimpleNamespace(neo4j_auth=self.auth)
        self.session = mock.MagicMock()
        self.session.__enter__.return_value = self.session
        self.session.execute_read.side_effect = lambda function, *args: function(self.session, *args)
        self.session.run.return_value.single.return_value = {"cnt": 0}
        self.driver = mock.Mock()
        self.driver.session.return_value = self.session
        self.graph = mock.Mock()
        self.graph.driver.return_value = self.driver
        self.generator = ModuleType("generate_block_report")
        self.generator.load_block_config = mock.Mock(return_value={"id": "fixture"})
        self.generator.expand_block_keywords = lambda cfg: {"neo4j_regex": "fixture", "noise_regex": "none"}
        self.generator.fetch_block_agreements = lambda *args: []
        self.generator.fetch_block_conclusions = lambda *args: []
        self.generator.fetch_block_crs = lambda *args: {"target": [], "recent": [], "history": []}
        self.generator.filter_by_primary_keywords = lambda rows, keys: rows
        neo4j = ModuleType("neo4j")
        neo4j.GraphDatabase, neo4j.READ_ACCESS = self.graph, "READ"
        modules = {self.module.__name__: self.module, "neo4j": neo4j, "generate_block_report": self.generator}
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        original_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), original_path))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), self.module.__dict__)

    def invoke(self, offline=False, block="RX-D"):
        argv = ["validate_block_report", "--meeting", "RAN1#122b",
                "--report-dir", str(self.directory), "--output", str(self.output)]
        if block is not None:
            argv.extend(["--block", block])
        if offline:
            argv.append("--skip-neo4j")
        with mock.patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
            return self.module.main()

    def findings(self):
        return json.loads(self.output.read_text())["blocks"]["RX-D"]["findings"]

    def assert_failure(self, check_id):
        self.assertEqual(self.invoke(), 1)
        self.assertTrue(any(f["check_id"] == check_id and f["severity"] == "FAIL" for f in self.findings()))

    def test_explicit_offline_mode_needs_no_credentials_or_generator_config(self):
        with mock.patch.dict(sys.modules, {"generate_block_report": None}):
            self.assertEqual(self.invoke(offline=True), 0)
        self.auth.assert_not_called()
        self.graph.driver.assert_not_called()
        self.assertTrue(any(f["check_id"] == "L1-KG" and f["severity"] == "WARN" for f in self.findings()))

    def test_cr_verification_counts_identity_instead_of_spec_rows(self):
        self.generator.fetch_block_crs = lambda *args: {"target": [
            {"crNumber": "R1-fixture", "meeting": "RAN1#122b", "specNumber": "38.211"},
            {"crNumber": "R1-fixture", "meeting": "RAN1#122b", "specNumber": "38.212"}],
            "recent": [], "history": []}
        for count, expected_exit in ((2, 1), (1, 0)):
            with self.subTest(count=count):
                self.report.write_text(self.text.replace(
                    "총 0건 (이번 미팅 0, 최근 0, 이력 0)",
                    f"총 {count}건 (이번 미팅 {count}, 최근 0, 이력 0)"), encoding="utf-8")
                self.assertEqual(self.invoke(), expected_exit)
                finding = next(f for f in self.findings() if f["check_id"] == "L1-04")
                self.assertEqual(finding["actual"], "1")
                self.assertEqual(finding["severity"], "FAIL" if count == 2 else "PASS")

    def test_connected_mode_reads_and_closes(self):
        self.assertEqual(self.invoke(), 0)
        self.driver.close.assert_called_once_with()
        self.driver.session.assert_called_once_with(default_access_mode="READ")

    def test_actual_offline_cli_imports_without_credentials_or_network(self):
        bootstrap = r'''
import runpy, socket, sys
from unittest.mock import patch
def denied(*args, **kwargs):
    raise AssertionError("credentials or network must not be used in offline validation")
sys.path.insert(0, sys.argv.pop(1))
from common import credentials
source = sys.argv.pop(1)
sys.argv[0] = source
with patch.object(credentials, "neo4j_auth", denied), patch.object(socket.socket, "connect", denied), patch.object(socket, "create_connection", denied):
    runpy.run_path(source, run_name="__main__")
'''
        result = subprocess.run(
            [sys.executable, "-B", "-c", bootstrap, str(ROOT / "scripts/common"),
             str(Path(__file__).with_name("validate_block_report.py")), "--meeting", "RAN1#122b",
             "--report-dir", str(self.directory), "--skip-neo4j", "--output", str(self.output)],
            cwd=ROOT, env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.output.read_text())["summary"]["total_fail"], 0)

    def test_cross_block_findings_are_separate_from_report_count(self):
        second = self.directory / "RAN1122b_RX_E_fixture.md"
        second.write_text(self.text.replace("RX-D —", "RX-E —"), encoding="utf-8")
        self.assertEqual(self.invoke(block=None), 0)
        result = json.loads(self.output.read_text())
        self.assertEqual(result["summary"]["total_blocks"], 2)
        self.assertEqual(set(result["blocks"]), {"RX-D", "RX-E", "CROSS-BLOCK"})
        self.driver.close.assert_called_once_with()
        self.assertEqual(self.driver.session.call_count, 3)

    def test_connection_and_query_failures_are_failures_then_recover(self):
        for target in (self.driver.verify_connectivity, self.session.execute_read):
            with self.subTest(target=target):
                target.side_effect = OSError("synthetic transport failure")
                self.driver.close.reset_mock()
                self.assert_failure("L1-KG")
                self.driver.close.assert_called_once_with()
                target.side_effect = (lambda function, *args: function(self.session, *args)) if target is self.session.execute_read else None
                self.assertEqual(self.invoke(), 0)

    def test_missing_required_headers_fail_in_offline_mode(self):
        fragments = ["블록 관련 Agreement | 0건", "FFS: 0건", "Conclusion/WA | 0건",
                     "관련 CR | 총 0건", "이번 미팅 0", "최근 0", "이력 0", "관련 TR | 0건",
                     "미팅 전체 TDoc | 0건", "TDoc 원문 검색 | 0건", "TS 조문 검색 | 0건",
                     "CR 변경 본문 검색 | 0건", "TR 연구 검색 | 0건"]
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.report.write_text(self.text.replace(fragment, "missing"), encoding="utf-8")
                self.assertEqual(self.invoke(offline=True), 1)
                if fragment == "FFS: 0건":
                    self.assertTrue(any(f["check_id"] == "L4-01-header" and f["severity"] == "FAIL" for f in self.findings()))
        self.report.write_text(self.text, encoding="utf-8")
        self.assertEqual(self.invoke(offline=True), 0)

    def test_body_counts_cannot_replace_missing_headers(self):
        for delimiter in ("## §0 Fixture", "---\n## §0 Fixture"):
            with self.subTest(delimiter=delimiter):
                text = self.text.replace("| 블록 관련 Agreement | 0건 |\n", "")
                text = text.replace("## §0 Fixture", delimiter + "\n| 블록 관련 Agreement | 0건 |")
                self.report.write_text(text, encoding="utf-8")
                self.assertEqual(self.invoke(offline=True), 1)
                self.assertTrue(any(f["check_id"] == "L1-header" and f["severity"] == "FAIL" for f in self.findings()))
        self.report.write_text(self.text, encoding="utf-8")
        self.assertEqual(self.invoke(offline=True), 0)

    def test_fenced_content_and_duplicate_headers_cannot_supply_report_evidence(self):
        for fence in ("```", "~~~", "````", "   ~~~"):
            with self.subTest(fence=fence):
                self.report.write_text(fence + "markdown\n" + self.text + "\n" + fence, encoding="utf-8")
                self.assertEqual(self.invoke(offline=True), 1)
                header = "| 블록 관련 Agreement | 0건 |"
                self.report.write_text(self.text.replace(header, fence + "markdown\n" + header + "\n" + fence), encoding="utf-8")
                self.assertEqual(self.invoke(offline=True), 1)
        duplicates = ["| 블록 관련 Agreement | 999건 |", "| 블록 관련 Agreement | 0건 |",
                      "**미팅**: RAN1#999", "**블록**: RX-A — Fixture"]
        for duplicate in duplicates:
            with self.subTest(duplicate=duplicate):
                self.report.write_text(self.text.replace("## §0", duplicate + "\n## §0"), encoding="utf-8")
                self.assertEqual(self.invoke(offline=True), 1)
                self.assertTrue(any(f["check_id"] == "PARSE" and f["severity"] == "FAIL" for f in self.findings()))
        body = self.text.replace("검사할 본문", "")
        body = body.replace("## §2 Fixture\n", "## §2 Fixture\n```\n코드 예제만 존재\n```\n")
        self.report.write_text(body, encoding="utf-8")
        self.assertEqual(self.invoke(offline=True), 1)
        self.assertTrue(any(f["check_id"] == "L3-05" and f["severity"] == "FAIL" for f in self.findings()))
        self.report.write_text(self.text, encoding="utf-8")
        self.assertEqual(self.invoke(offline=True), 0)

    def test_header_identity_and_parse_failures_recover(self):
        for old, new, check in (("RAN1#122b", "RAN1#999", "INPUT-meeting"),
                                ("RX-D —", "RX-A —", "INPUT-block"),
                                ("**미팅**", "missing", "INPUT-meeting"),
                                ("**블록**", "missing", "INPUT-block")):
            with self.subTest(check=check, new=new):
                self.report.write_text(self.text.replace(old, new), encoding="utf-8")
                self.assert_failure(check)
        self.report.write_bytes(b"\xff")
        self.assert_failure("PARSE")
        self.report.write_text(self.text, encoding="utf-8")
        self.assertEqual(self.invoke(), 0)

    def test_inconsistent_header_counts_and_wrong_cr_period_fail(self):
        for old, new, check in (("이번 미팅 0", "이번 미팅 1", "L1-CR-tiers"),
                                ("FFS: 0건", "FFS: 1건", "L1-FFS-count")):
            with self.subTest(check=check):
                self.report.write_text(self.text.replace(old, new), encoding="utf-8")
                self.assert_failure(check)
        self.report.write_text(self.text.replace("총 0건 (이번 미팅 0", "총 1건 (이번 미팅 1"), encoding="utf-8")
        self.generator.fetch_block_crs = lambda *args: {"target": [], "recent": [{"crNumber": "R1-fixture", "meeting": "RAN1#121"}], "history": []}
        self.assert_failure("L1-04-target")
        self.assertTrue(any(f["check_id"] == "L1-04-recent" and f["severity"] == "FAIL" for f in self.findings()))
        self.report.write_text(self.text, encoding="utf-8")
        self.generator.fetch_block_crs = lambda *args: {"target": [], "recent": [], "history": []}
        self.assertEqual(self.invoke(), 0)

    def test_duplicate_reports_fail_before_connection_and_preserve_existing_result(self):
        self.output.write_bytes(b"previous")
        duplicate = self.report.with_name("RAN1122b_RX_D_duplicate.md")
        duplicate.write_text(self.text, encoding="utf-8")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.graph.driver.assert_not_called()
        duplicate.unlink()
        self.assertEqual(self.invoke(), 0)

    def test_missing_or_unreadable_config_fails_then_recovers(self):
        for value in ({}, [], None):
            with self.subTest(value=value):
                self.generator.load_block_config.return_value = value
                self.assert_failure("L1-config")
        self.generator.load_block_config.side_effect = OSError("synthetic config failure")
        self.assert_failure("L1-config")
        self.generator.load_block_config.side_effect = None
        self.generator.load_block_config.return_value = {"id": "fixture"}
        self.assertEqual(self.invoke(), 0)

    def test_interrupts_and_publication_failures_close_and_preserve_previous_result(self):
        targets = ((self.driver, "verify_connectivity"), (self.generator, "load_block_config"),
                   (self.session, "execute_read"), (self.module, "BlockReportParser"),
                   (self.module, "write_json_atomic"))
        for owner, name in targets:
            with self.subTest(name=name):
                self.output.write_bytes(b"previous")
                self.driver.close.reset_mock()
                with mock.patch.object(owner, name, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    self.invoke()
                self.driver.close.assert_called_once_with()
                self.assertEqual(self.output.read_bytes(), b"previous")
                self.assertEqual(self.invoke(), 0)
        for operation in ("fsync", "replace"):
            for exception in (OSError, KeyboardInterrupt):
                with self.subTest(operation=operation, exception=exception):
                    self.output.write_bytes(b"previous")
                    self.driver.close.reset_mock()
                    with mock.patch.object(atomic_io.os, operation, side_effect=exception("synthetic publication failure")), self.assertRaises(exception):
                        self.invoke()
                    self.driver.close.assert_called_once_with()
                    self.assertEqual(self.output.read_bytes(), b"previous")
                    self.assertEqual(sorted(p.name for p in self.directory.iterdir()), [self.report.name, self.output.name])
                    self.assertEqual(self.invoke(), 0)

    def test_cross_block_coverage_rejects_invalid_counts_and_query_failure(self):
        parsed = self.module.BlockReportParser(self.report)
        for count in (None, True, -1, 1.0, "1"):
            with self.subTest(count=count):
                self.session.run.return_value.single.return_value = {"cnt": count}
                findings = self.module.layer2_cross_block({"RX-D": parsed, "RX-E": parsed}, self.driver, "RAN1#122b")
                self.assertTrue(any(f.check_id == "L2-03" and f.severity == "FAIL" for f in findings))
        self.session.run.side_effect = OSError("synthetic count failure")
        findings = self.module.layer2_cross_block({"RX-D": parsed, "RX-E": parsed}, self.driver, "RAN1#122b")
        self.assertTrue(any(f.check_id == "L2-03" and f.severity == "FAIL" for f in findings))
        self.session.run.side_effect = None
        for count in (0, 2):
            self.session.run.return_value.single.return_value = {"cnt": count}
            findings = self.module.layer2_cross_block({"RX-D": parsed, "RX-E": parsed}, self.driver, "RAN1#122b")
            self.assertFalse(any(f.severity == "FAIL" for f in findings))
        parsed.appendix_a_ids = ["AGR-fixture-1", "AGR-fixture-2"]
        for count in (0, 1):
            self.session.run.return_value.single.return_value = {"cnt": count}
            findings = self.module.layer2_cross_block({"RX-D": parsed, "RX-E": parsed}, self.driver, "RAN1#122b")
            self.assertTrue(any(f.check_id == "L2-03" and f.severity == "FAIL" for f in findings))
        self.assertTrue(all(call.kwargs == {"default_access_mode": "READ"} for call in self.driver.session.call_args_list))


if __name__ == "__main__":
    unittest.main(verbosity=2)
