#!/usr/bin/env python3
"""보고서 현재 대화·선택 CLI 입력과 무효·빈 포지션 구분의 경계를 검사한다.

Spec: docs/common/process/internal_agent_guide.md; docs/capability/answer/reports/report_catalog.md.
Ontology: 원래 보고서 프롬프트·포지션·검증 의미를 유지한다.
Cycle: 현재 대화 준비·재개와 선택 CLI 연결의 오프라인 경계 회귀.
배경: 프로세스 실패나 잘못된 JSON을 중립 포지션으로 처리하면 호출 실패와 정상 분석 결과를 구분할 수 없다.
사용: python3 -B -m unittest discover -s scripts/capability/answer/reports -p test_approved_report_agent.py -v.
LLM 호출: 0건. 프로세스를 모의하여 호출 경계를 검사하며, 실제 승인 CLI 연결 확인과 구분한다.
"""
from __future__ import annotations

import ast
from collections import defaultdict
import copy
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

import approved_report_agent as agent


REPORTS = Path(__file__).resolve().parent


class RunnerBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-report-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.config = self.root / "runner.json"
        self.config.write_text(json.dumps({"argv": ["approved-json-cli", "literal $(not-shell)"]}))
        self.addCleanup(patch.stopall)
        patch.object(agent, "ROOT", self.root).start()
        patch.dict(agent.os.environ, {"SPECTRA_AGENT_RUNNER_CONFIG": str(self.config),
                                      "SPECTRA_REPORT_AGENT_MODE": "cli"}, clear=True).start()

    def invoke(self, text="본문입니다.\n"):
        result = subprocess.CompletedProcess([], 0, json.dumps({"agent": "fixture:explicit", "text": text}), "")
        with patch.object(agent, "_invoke", return_value=result) as run:
            returned = agent.report_call("원문 요청\n[source] evidence", 1234)
        return returned, run

    def receipts(self):
        return [json.loads(p.read_text()) for p in self.root.glob("logs/**/receipt.json")]

    def test_original_prompt_and_response_survive_json_envelope_exactly(self):
        raw = '{"positions": [], "reasoning": "명시적 포지션 없음"}\n'
        returned, run = self.invoke(raw)
        self.assertEqual(returned, raw)
        self.assertEqual(run.call_args.args[0], ["approved-json-cli", "literal $(not-shell)"])
        self.assertEqual(run.call_args.args[2], 3600)
        payload = json.loads(run.call_args.args[1].split("\n", 1)[1])
        self.assertEqual(payload, {"requested_max_tokens": 1234, "report_prompt": "원문 요청\n[source] evidence"})
        proof = self.receipts()[0]
        self.assertEqual(proof["status"], "returned")
        self.assertEqual(proof["agent"], "fixture:explicit")
        self.assertEqual(proof["response_sha256"], agent._sha(raw.encode()))
        envelope = json.dumps({"agent": "fixture:explicit", "text": raw})
        self.assertEqual(proof["response_envelope_sha256"], agent._sha(envelope.encode()))

    def test_explicit_approved_config_is_required_for_optional_cli_mode(self):
        with patch.dict(agent.os.environ, {"SPECTRA_REPORT_AGENT_MODE": "cli"}, clear=True), \
                patch.object(agent, "_invoke") as run:
            with self.assertRaisesRegex(ValueError, "SPECTRA_AGENT_RUNNER_CONFIG"):
                agent.report_call("request")
        run.assert_not_called()

    def test_openrouter_and_invalid_argv_do_not_launch(self):
        for env in ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"):
            with self.subTest(env=env), patch.dict(agent.os.environ, {env: "https://openrouter.example"}):
                with self.assertRaisesRegex(ValueError, "직접 인증"):
                    agent.report_call("request")
        self.config.write_text('{"argv": "shell command"}')
        with patch.object(agent, "_invoke") as run, self.assertRaisesRegex(ValueError, "argv"):
            agent.report_call("request")
        run.assert_not_called()

    def test_cli_failure_does_not_copy_stdout_stderr_or_argv(self):
        sentinel = "fixture-secret-never-copy"
        result = subprocess.CompletedProcess([], 19, sentinel, sentinel)
        with patch.object(agent, "_invoke", return_value=result):
            with self.assertRaisesRegex(ValueError, "exit 19") as context:
                agent.report_call("request")
        proof = self.receipts()[0]
        self.assertEqual(proof["status"], "failed")
        self.assertNotIn(sentinel, str(context.exception) + json.dumps(proof))
        self.assertFalse(any(self.root.glob("logs/**/response.txt")))

    def test_timeout_hides_command_values(self):
        with patch.object(agent, "_invoke", side_effect=subprocess.TimeoutExpired(["secret-in-command"], 1)):
            with self.assertRaisesRegex(ValueError, "제한 시간") as context:
                agent.report_call("request")
        self.assertNotIn("secret-in-command", str(context.exception))
        self.assertEqual(self.receipts()[0]["status"], "failed")

    def test_invalid_envelope_empty_identity_and_pending_are_rejected(self):
        for value in ([], {}, {"agent": "", "text": "answer"}, {"agent": "fixture", "text": ""},
                      {"agent": "fixture", "text": "(PENDING: 승인 에이전트 작성)"}):
            with self.subTest(value=value):
                result = subprocess.CompletedProcess([], 0, json.dumps(value), "")
                with patch.object(agent, "_invoke", return_value=result), self.assertRaises(ValueError):
                    agent.report_call("request")
        self.assertTrue(all(p["status"] == "failed" for p in self.receipts()))

    def test_config_change_during_invocation_is_rejected(self):
        def changed(*args, **kwargs):
            self.config.write_text('{"argv": ["changed-runner"]}')
            return subprocess.CompletedProcess([], 0, '{"agent":"fixture","text":"answer"}', "")
        with patch.object(agent, "_invoke", side_effect=changed), self.assertRaisesRegex(ValueError, "설정이 변경"):
            agent.report_call("request")

    def test_external_evidence_path_is_rejected_before_launch(self):
        with patch.dict(agent.os.environ, {"SPECTRA_REPORT_AGENT_LOG_DIR": str(self.root.parent / "outside")}):
            with patch.object(agent, "_invoke") as run, self.assertRaisesRegex(ValueError, "저장소 내부"):
                agent.report_call("request")
        run.assert_not_called()

    def test_source_evidence_paths_are_rejected_before_files_or_cli_calls(self):
        before = {p.relative_to(self.root).as_posix(): p.read_bytes()
                  for p in self.root.rglob('*') if p.is_file()}
        for relative in ('scripts/common/bootstrap/agent-calls', 'ontology/config/agent-calls',
                         'agent-calls'):
            with self.subTest(relative=relative), patch.dict(agent.os.environ, {
                    'SPECTRA_REPORT_AGENT_LOG_DIR': str(self.root / relative)}):
                with patch.object(agent, '_invoke') as run, self.assertRaisesRegex(ValueError, 'logs 내부'):
                    agent.report_call('private work request')
                run.assert_not_called()
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): p.read_bytes()
                                 for p in self.root.rglob('*') if p.is_file()})
        self.assertFalse((self.root / 'scripts').exists())
        self.assertFalse((self.root / 'ontology').exists())
        self.assertFalse((self.root / 'agent-calls').exists())

    def test_logs_symlinks_to_source_are_rejected_before_files_or_cli_calls(self):
        source = self.root / 'scripts/common/bootstrap'
        source.mkdir(parents=True)
        logs = self.root / 'logs'
        logs.mkdir()
        link = logs / 'agent-calls'
        link.symlink_to(source, target_is_directory=True)
        for evidence in (link, logs):
            if evidence == logs:
                link.unlink()
                logs.rmdir()
                logs.symlink_to(source, target_is_directory=True)
            with self.subTest(evidence=evidence), patch.dict(agent.os.environ, {
                    'SPECTRA_REPORT_AGENT_LOG_DIR': str(evidence)}):
                with patch.object(agent, '_invoke') as run, self.assertRaisesRegex(ValueError, 'logs 내부'):
                    agent.report_call('private work request')
                run.assert_not_called()
            self.assertEqual(list(source.iterdir()), [])

    def test_custom_evidence_directory_under_logs_preserves_original_response(self):
        evidence = self.root / 'logs/capability/answer/reports/local_case/agent-calls'
        with patch.dict(agent.os.environ, {'SPECTRA_REPORT_AGENT_LOG_DIR': str(evidence)}):
            returned, run = self.invoke('original report response')
        self.assertEqual(returned, 'original report response')
        run.assert_called_once()
        receipts = list(evidence.glob('*/receipt.json'))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(json.loads(receipts[0].read_text())['status'], 'returned')


    def test_duplicate_config_and_envelope_keys_are_rejected(self):
        self.config.write_text('{"argv":["first"],"argv":["second"]}')
        with patch.object(agent, '_invoke') as invoke, self.assertRaisesRegex(ValueError, '중복 키'):
            agent.report_call('request')
        invoke.assert_not_called()
        self.config.write_text('{"argv":["fixture"]}')
        result = subprocess.CompletedProcess([], 0, '{"agent":"fixture","text":"first","text":"second"}', '')
        with patch.object(agent, '_invoke', return_value=result), self.assertRaisesRegex(ValueError, '중복 키'):
            agent.report_call('request')
        self.assertEqual(self.receipts()[0]['status'], 'failed')
        self.assertFalse(any(self.root.glob('logs/**/response.txt')))

    def test_position_duplicate_keys_and_nonfinite_values_are_invalid(self):
        for raw in ('{"positions":[],"positions":[],"reasoning":"explicit empty"}',
                    '{"positions":[],"reasoning":"explicit empty","extra":NaN}',
                    '{"positions":[],"reasoning":"explicit empty","extra":Infinity}',
                    '{"positions":[],"reasoning":"explicit empty","extra":1e999}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                agent.parse_position_response(raw, 'bw-scs-object')
        self.assertEqual(agent.parse_position_response('{"positions":[],"reasoning":"explicit empty"}', 'bw-scs-object')['positions'], [])


class CurrentSessionBoundaryTests(unittest.TestCase):
    """현재 대화의 고정 요청·응답으로 재개하고 별도 프로세스를 호출하지 않는다."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-report-session-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.addCleanup(patch.stopall)
        patch.object(agent, "ROOT", self.root).start()
        patch.dict(agent.os.environ, {"SPECTRA_AGENT_RUNNER_CONFIG": "/unused/private-config.json",
                                      "PRIVATE_SENTINEL": "never-record-private-env"}, clear=True).start()
        self.launch = patch.object(agent, "_invoke", side_effect=AssertionError("CLI forbidden")).start()
        self.addCleanup(self.launch.assert_not_called)

    def directory(self, prompt="원문 요청\n[source] evidence", budget=1234):
        return self.root / "logs/capability/answer/reports/agent-calls" / (
            f"session-{agent._sha(prompt.encode('utf-8'))}-{budget}")

    def prepare(self, prompt="원문 요청\n[source] evidence", budget=1234):
        with redirect_stderr(io.StringIO()) as output, self.assertRaises(agent.ReportSessionPending) as pending:
            agent.report_call(prompt, budget)
        self.assertEqual(pending.exception.code, 4)
        self.assertIn("같은 폴더의 response.json", output.getvalue())
        self.assertIn("보고서 명령을 다시 실행", output.getvalue())
        self.assertNotIn("never-record-private-env", output.getvalue())
        return self.directory(prompt, budget)

    def respond(self, directory, text='{"positions":[],"reasoning":"원문 검토"}\n'):
        response = json.loads((directory / "request.json").read_text())["response_template"]
        response.update(agent="fixture:current-session", text=text)
        (directory / "response.json").write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
        return response

    def reject(self, prompt="원문 요청\n[source] evidence", budget=1234):
        with redirect_stderr(io.StringIO()), self.assertRaises(agent.ReportSessionError) as failure:
            try:
                agent.report_call(prompt, budget)
            except Exception:
                self.fail("현재 대화 오류가 일반 예외 fallback으로 처리됐습니다")
        self.assertEqual(failure.exception.code, 2)

    def test_default_session_ignores_runner_config_and_reuses_stable_pending_request(self):
        directory = self.prepare()
        before = {p.name: p.read_bytes() for p in directory.iterdir()}
        self.assertEqual(self.prepare(), directory)
        self.assertEqual(before, {p.name: p.read_bytes() for p in directory.iterdir()})
        self.assertEqual(list(directory.parent.iterdir()), [directory])
        self.assertEqual((directory / "prompt.txt").read_text(), "원문 요청\n[source] evidence")
        proof = json.loads((directory / "receipt.json").read_text())
        self.assertEqual((proof["mode"], proof["status"], proof["report_validation"]),
                         ("session", "awaiting_response", "pending"))
        self.assertFalse((directory / "response.txt").exists())
        self.assertNotIn("PRIVATE_SENTINEL", json.dumps(proof))
        self.assertNotIn("never-record-private-env", json.dumps(proof))

    def test_original_response_and_request_hashes_survive_replay_without_cli(self):
        directory = self.prepare()
        response = self.respond(directory)
        raw = (directory / "response.json").read_bytes()
        for _ in range(2):
            self.assertEqual(agent.report_call("원문 요청\n[source] evidence", 1234), response["text"])
        proof = json.loads((directory / "receipt.json").read_text())
        self.assertEqual((proof["status"], proof["report_validation"]), ("returned", "pending"))
        self.assertEqual(proof["agent"], response["agent"])
        self.assertEqual(proof["response_envelope_sha256"], agent._sha(raw))
        self.assertEqual(proof["response_sha256"], agent._sha(response["text"].encode()))
        self.assertEqual(proof["request_sha256"], agent._sha((directory / "request.json").read_bytes()))
        self.assertEqual((directory / "response.txt").read_text(), response["text"])
        self.assertEqual(agent.parse_position_response(response["text"], "bw-scs-object")["positions"], [])

    def test_prompt_and_requested_budget_select_distinct_tasks(self):
        first = self.prepare("source A", 1234)
        self.respond(first, "source A의 분석입니다.")
        self.assertEqual(agent.report_call("source A", 1234), "source A의 분석입니다.")
        self.assertNotEqual(self.prepare("source B", 1234), first)
        self.assertNotEqual(self.prepare("source A", 1235), first)
        self.assertEqual(len(list(first.parent.iterdir())), 3)

    def test_invalid_response_cannot_return_or_enter_generator_fallback(self):
        directory = self.prepare()
        response = self.respond(directory)
        invalid = [[], {}, {**response, "extra": True}, {**response, "schema": True},
                   {**response, "schema": 2}, {**response, "prompt_sha256": "0" * 64},
                   {**response, "requested_max_tokens": True}, {**response, "requested_max_tokens": 1235},
                   {**response, "agent": " "}, {**response, "text": ""},
                   {**response, "text": "(PENDING: current session)"}]
        for value in invalid:
            with self.subTest(value=value):
                (directory / "response.json").write_text(json.dumps(value), encoding="utf-8")
                self.reject()
                self.assertEqual(json.loads((directory / "receipt.json").read_text())["status"], "failed")
                self.assertFalse((directory / "response.txt").exists())
        for raw in ('{"schema":1,"schema":1}', '{"x":NaN}', '{"x":1e999}'):
            with self.subTest(raw=raw):
                (directory / "response.json").write_text(raw, encoding="utf-8")
                self.reject()
        self.respond(directory, "입력을 바로잡아 검토한 분석입니다.")
        self.assertEqual(agent.report_call("원문 요청\n[source] evidence", 1234), "입력을 바로잡아 검토한 분석입니다.")

    def test_prompt_request_and_receipt_state_mutations_are_rejected(self):
        directory = self.prepare()
        self.respond(directory)
        for filename, replacement in (("prompt.txt", b"changed source"),
                                       ("request.json", b"{}")):
            path = directory / filename
            before = path.read_bytes()
            path.write_bytes(replacement)
            self.reject()
            path.write_bytes(before)
        receipt = directory / "receipt.json"
        before = receipt.read_bytes()
        for change in ({"status": "complete"}, {"report_validation": "complete"},
                       {"schema": True}, {"requested_max_tokens": True},
                       {"request_sha256": "0" * 64}, {"adapter_sha256": "0" * 64},
                       {"status": "returned"}, {"status": "failed"}):
            value = json.loads(before)
            value.update(change)
            receipt.write_text(json.dumps(value), encoding="utf-8")
            self.reject()
            receipt.write_bytes(before)

    def test_receipt_write_failures_do_not_enter_generator_fallback(self):
        for state in ("pending", "valid-response", "invalid-response"):
            with self.subTest(state=state):
                prompt = "receipt write failure: " + state
                directory = self.prepare(prompt)
                if state == "valid-response":
                    self.respond(directory, "검토한 원문 분석입니다.")
                elif state == "invalid-response":
                    (directory / "response.json").write_text("{}", encoding="utf-8")
                before = (directory / "receipt.json").read_bytes()
                with patch.object(agent, "_write", side_effect=PermissionError("fixture receipt denied")):
                    self.reject(prompt)
                self.assertEqual((directory / "receipt.json").read_bytes(), before)

    def test_returned_stage_and_adapter_identity_cannot_be_replaced(self):
        directory = self.prepare()
        self.respond(directory)
        agent.report_call("원문 요청\n[source] evidence", 1234)
        receipt = directory / "receipt.json"
        before = receipt.read_bytes()
        for change in ({"status": "awaiting_response"}, {"status": "failed"},
                       {"agent": "changed actor"}, {"adapter_sha256": "0" * 64}):
            value = json.loads(before)
            value.update(change)
            receipt.write_text(json.dumps(value), encoding="utf-8")
            changed = receipt.read_bytes()
            with self.subTest(change=change):
                self.reject()
                self.assertEqual(receipt.read_bytes(), changed)
            receipt.write_bytes(before)
        changed_adapter = self.root / "changed_adapter.py"
        changed_adapter.write_text("changed adapter fixture", encoding="utf-8")
        with patch.object(agent, "__file__", str(changed_adapter)):
            self.reject()
        self.assertEqual(receipt.read_bytes(), before)

    def test_received_response_and_its_receipt_are_preserved_on_mutation_or_loss(self):
        for filename in ("response.json", "response.txt"):
            for remove in (False, True):
                prompt = f"source for {filename}/{remove}"
                directory = self.prepare(prompt)
                self.respond(directory, "검토한 원문 분석입니다.")
                agent.report_call(prompt, 1234)
                before = (directory / "receipt.json").read_bytes()
                path = directory / filename
                if remove:
                    path.unlink()
                elif filename.endswith("json"):
                    value = json.loads(path.read_text())
                    value["text"] = "changed response"
                    path.write_text(json.dumps(value), encoding="utf-8")
                else:
                    path.write_text("changed response", encoding="utf-8")
                with self.subTest(filename=filename, remove=remove):
                    self.reject(prompt)
                    self.assertEqual((directory / "receipt.json").read_bytes(), before)

    def test_session_paths_and_files_keep_source_and_external_data_untouched(self):
        for location in (self.root / "scripts/session-calls", self.root.parent / "outside-session-calls"):
            with self.subTest(location=location), patch.dict(os.environ, {"SPECTRA_REPORT_AGENT_LOG_DIR": str(location)}):
                self.reject()
            self.assertFalse(location.exists())
        directory = self.prepare()
        protected = self.root / "protected.txt"
        protected.write_text("retained", encoding="utf-8")
        (directory / "response.json").symlink_to(protected)
        self.reject()
        self.assertEqual(protected.read_text(), "retained")

    def test_all_seven_generators_accept_session_responses_through_the_common_boundary(self):
        filenames = [f"generate_{name}_report.py" for name in
                     ("meeting", "trend", "csi_port", "feature_decision", "modulation_decision", "block")]
        filenames.append("generate_premeeting_review.py")
        meeting = ast.parse((REPORTS / "generate_meeting_report.py").read_text())
        base = next(n for n in meeting.body if isinstance(n, ast.FunctionDef) and n.name == "_llm_call")
        shared = {}
        exec(compile(ast.Module(body=[base], type_ignores=[]), "meeting", "exec"), shared)
        imported = types.ModuleType("generate_meeting_report")
        imported._llm_call = shared["_llm_call"]
        for filename in filenames:
            with self.subTest(filename=filename):
                tree = ast.parse((REPORTS / filename).read_text())
                function = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_llm_call"), None)
                if function is None:
                    statement = next(n for n in tree.body if isinstance(n, ast.ImportFrom)
                                     and n.module == "generate_meeting_report"
                                     and any(a.name == "_llm_call" for a in n.names))
                    function = ast.copy_location(ast.ImportFrom(module=statement.module,
                        names=[ast.alias(name="_llm_call")], level=statement.level), statement)
                namespace = {}
                module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
                with patch.dict(sys.modules, {"generate_meeting_report": imported}):
                    exec(compile(module, filename, "exec"), namespace)
                caller = namespace["_llm_call"]
                before = set(self.root.glob("logs/**/session-*"))
                with redirect_stderr(io.StringIO()), self.assertRaises(agent.ReportSessionPending):
                    caller(f"original source for {filename}", max_tokens=4321)
                directory, = set(self.root.glob("logs/**/session-*")) - before
                self.assertTrue((directory / "prompt.txt").read_text().endswith(f"original source for {filename}"))
                self.respond(directory, "현재 대화가 검토한 분석입니다.")
                self.assertEqual(caller(f"original source for {filename}", max_tokens=4321),
                                 "현재 대화가 검토한 분석입니다.")


class ProcessGroupBoundaryTests(unittest.TestCase):
    def test_shared_runner_receives_exact_task_deadline_and_repository_boundary(self):
        result = subprocess.CompletedProcess([], 0, "exact response\n", "")
        with patch.object(agent, "_approved_invoke", return_value=result) as invoke:
            self.assertIs(agent._invoke(["approved-fixture"], "original task", 123), result)
        invoke.assert_called_once_with(["approved-fixture"], input="original task", timeout=123,
                                       cwd=agent.ROOT, text=True, capture_output=True)

    def test_timeout_from_shared_process_group_runner_is_preserved(self):
        timeout = subprocess.TimeoutExpired(["approved-fixture"], 1)
        with patch.object(agent, "_approved_invoke", side_effect=timeout):
            with self.assertRaises(subprocess.TimeoutExpired) as raised:
                agent._invoke(["approved-fixture"], "task", 1)
        self.assertIs(raised.exception, timeout)

    def test_cancellation_from_shared_process_group_runner_is_preserved(self):
        cancellation = KeyboardInterrupt()
        with patch.object(agent, "_approved_invoke", side_effect=cancellation):
            with self.assertRaises(KeyboardInterrupt) as raised:
                agent._invoke(["approved-fixture"], "task", 1)
        self.assertIs(raised.exception, cancellation)


class StructuredPositionTests(unittest.TestCase):
    def test_genuine_empty_positions_remain_valid(self):
        self.assertEqual(agent.parse_position_response('{"positions":[],"reasoning":"none"}', "bw-scs-object")["positions"], [])
        self.assertEqual(agent.parse_position_response("[]", "bw-scs-array"), [])
        self.assertEqual(agent.parse_position_response("[]", "modulation-array"), [])
        empty = {"technique_stances": [], "primary_preference": "neutral", "qam_orders": [],
                 "complexity_note": "not_mentioned", "reasoning": "none"}
        self.assertEqual(agent.parse_position_response(json.dumps(empty), "modulation-object"), empty)

    def test_invalid_json_or_missing_schema_is_not_an_empty_position(self):
        for schema, raw in (("bw-scs-object", "PENDING"), ("bw-scs-object", "{}"),
                            ("bw-scs-object", '{"positions":"none","reasoning":"none"}'),
                            ("bw-scs-array", "{}"), ("bw-scs-array", "[42]"),
                            ("modulation-object", "{}"), ("modulation-array", "null")):
            with self.subTest(schema=schema, raw=raw), self.assertRaises(ValueError):
                agent.parse_position_response(raw, schema)

    def test_bw_scs_fields_and_declared_confidence_and_stance_are_checked(self):
        position = {"band_context": "all bands", "value": "200MHz", "stance": "ffs",
                    "confidence": "medium", "evidence": "FFS: whether 200MHz is feasible"}
        value = {"positions": [position], "reasoning": "source says FFS"}
        self.assertEqual(agent.parse_position_response(json.dumps(value), "bw-scs-object"), value)
        for key, bad in (("confidence", "invented"), ("stance", "invented"), ("evidence", None)):
            changed = {"positions": [{**position, key: bad}], "reasoning": "source"}
            with self.subTest(key=key), self.assertRaises(ValueError):
                agent.parse_position_response(json.dumps(changed), "bw-scs-object")

    def test_modulation_claims_are_strings_and_fenced_original_json_is_supported(self):
        item = {"technique": "GS", "subtypes": ["1D-NUC"], "stance": "support_study",
                "performance_claims": ["0.5 dB at 256QAM"], "evidence_quote": "source quotation"}
        value = [{"company": "example", "technique_stances": [item], "primary_preference": "GS", "reasoning": "source"}]
        self.assertEqual(agent.parse_position_response("```json\n" + json.dumps(value) + "\n```", "modulation-array"), value)
        item["performance_claims"] = [0.5]
        with self.assertRaises(ValueError):
            agent.parse_position_response(json.dumps(value), "modulation-array")

    def test_claim_identity_value_and_evidence_cannot_disappear_as_empty_strings(self):
        bw = {"company": "example", "preferred_value": "200MHz", "band_context": "",
              "stance": "support", "confidence": "high", "evidence_quote": "source", "reasoning": ""}
        mod = {"company": "example", "primary_preference": "neutral", "reasoning": "",
               "technique_stances": [{"technique": "GS", "stance": "support_study",
                                      "evidence_quote": "source", "subtypes": [], "performance_claims": []}]}
        for field in ("company", "preferred_value", "evidence_quote"):
            with self.subTest(schema="bw", field=field), self.assertRaisesRegex(ValueError, "비었습니다"):
                agent.parse_position_response(json.dumps([{**bw, field: " \n"}]), "bw-scs-array")
        for field in ("technique", "stance", "evidence_quote"):
            changed = {**mod, "technique_stances": [{**mod["technique_stances"][0], field: " "}]}
            with self.subTest(schema="mod", field=field), self.assertRaisesRegex(ValueError, "비었습니다"):
                agent.parse_position_response(json.dumps([changed]), "modulation-array")
        with self.assertRaisesRegex(ValueError, "비었습니다"):
            agent.parse_position_response(json.dumps([{**mod, "company": ""}]), "modulation-array")
        for field in ("value", "evidence"):
            row = {"band_context": "", "value": "200MHz", "stance": "support",
                   "confidence": "high", "evidence": "source", field: ""}
            with self.subTest(schema="bw-object", field=field), self.assertRaisesRegex(ValueError, "비었습니다"):
                agent.parse_position_response(json.dumps({"positions": [row], "reasoning": ""}), "bw-scs-object")
        self.assertEqual(agent.parse_position_response(json.dumps([bw]), "bw-scs-array"), [bw])
        self.assertEqual(agent.parse_position_response(json.dumps([mod]), "modulation-array"), [mod])
        self.assertEqual(agent.parse_position_response('{"positions":[],"reasoning":""}', "bw-scs-object")["positions"], [])

    def test_both_generator_retry_boundaries_stop_after_invalid_second_response(self):
        for name in ("generate_feature_decision_report.py", "generate_modulation_decision_report.py"):
            with self.subTest(name=name):
                source = ast.parse((REPORTS / name).read_text())
                function = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "_parse_json_with_retry")
                namespace = {"time": types.SimpleNamespace(sleep=Mock()), "_llm_call": Mock(return_value="invalid")}
                exec(compile(ast.Module(body=[function], type_ignores=[]), name, "exec"), namespace)
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "재시도도 실패"):
                    namespace["_parse_json_with_retry"]("invalid", "original", "example", "parameter", "vdb")
                self.assertEqual(namespace["_llm_call"].call_count, 1)
                self.assertTrue(namespace["_llm_call"].call_args.args[0].startswith("original\n\n"))

    def test_five_implementations_and_two_importers_share_the_approved_boundary(self):
        implementations = ("meeting", "csi_port", "feature_decision", "modulation_decision", "block")
        for label in implementations:
            name = f"generate_{label}_report.py"
            tree = ast.parse((REPORTS / name).read_text())
            function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_llm_call")
            namespace = {}
            exec(compile(ast.Module(body=[function], type_ignores=[]), name, "exec"), namespace)
            with patch.object(agent, "report_call", return_value="approved response") as call:
                self.assertEqual(namespace["_llm_call"]("original prompt", max_tokens=4321), "approved response")
            if label == "csi_port":
                call.assert_called_once()
                forwarded = call.call_args.args[0]
                self.assertTrue(forwarded.startswith("근거 해석 기준: "))
                self.assertTrue(forwarded.endswith("\n\noriginal prompt"))
                self.assertIn("대상 Release의 규격 조문, CR 반영 상태와 후속 결정", forwarded)
                self.assertIn("입력 근거와 작성자의 제안을 구분", forwarded)
                self.assertEqual(call.call_args.kwargs, {"max_tokens": 4321})
            else:
                call.assert_called_once_with("original prompt", max_tokens=4321)
        for name in ("generate_trend_report.py", "generate_premeeting_review.py"):
            tree = ast.parse((REPORTS / name).read_text())
            self.assertTrue(any(isinstance(n, ast.ImportFrom) and n.module == "generate_meeting_report"
                                and any(x.name == "_llm_call" for x in n.names) for n in tree.body))


class SavedMeetingAnalysisTests(unittest.TestCase):
    """실제 main/renderer/검사기를 쓰되 원본 자료 추출·CLI·socket은 격리한다."""

    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {"NEO4J_PASSWORD": "fixture-unused-password"}, clear=True), \
                patch("dotenv.load_dotenv", return_value=False):
            cls.report = importlib.import_module("generate_meeting_report")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-meeting-analysis-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.addCleanup(patch.stopall)
        patch.object(self.report, "_project_root", self.root).start()
        patch.object(self.report.axis, "tree_path", return_value=self.root / "absent-config").start()
        patch("socket.socket.connect", side_effect=AssertionError("network forbidden")).start()
        self.extract = patch.object(self.report, "extract_all", side_effect=AssertionError("DB forbidden")).start()

        self.cli = patch.object(self.report, "_llm_call", side_effect=AssertionError("CLI forbidden")).start()
        agendas = ["10.1", "10.2", "10.3", "10.5", "10.6", "11.1", "8.2", "7.1"]
        self.data = {
            "info": {"meetingNumber": "RAN1#122b", "workingGroup": "RAN1"},
            "tdocStats": {"total": 2, "statusBreakdown": [["noted", 2]],
                          "topCompanies": [{"company": "Example", "count": 2}]},
            "companyContribution": [{"company": "Example", "submitted": 2, "agrReferenced": 3},
                                    {"company": "Zero", "submitted": 0, "agrReferenced": 0}],
            "moderators": [{"moderator": "Example"}],
            "agreements": [{"id": f"AGR-{i}", "agendaNumber": ai,
                            "content": f"검증 대상 {i}의 합의입니다.", "hasFFS": i == 0}
                           for i, ai in enumerate(agendas)],
            "conclusions": [{"id": "CON-1", "agendaNumber": "10.1", "content": "확정된 결론입니다."}],
            "workingAssumptions": [{"id": "WA-1", "agendaNumber": "11.1", "content": "잠정 가정입니다."}],
            "agendaItems": [], "referencedTdocs": [],
            "specMentions": {"38.211": {"count": 1, "agendaItems": ["10.1"]}},
        }
        groups = [self.report.group_by_domain(self.data[k])
                  for k in ("agreements", "conclusions", "workingAssumptions")]
        domains = {}
        for domain in sorted(set().union(*(set(g) for g in groups))):
            rows = [g.get(domain, []) for g in groups]
            domains[domain] = {"llm_text": "#### 분석\n제공된 원문의 합의를 설명합니다.",
                               **dict(zip(("agr_count", "con_count", "wa_count"), map(len, rows))),
                               "agenda_items": sorted({r["agendaNumber"] for part in rows for r in part})}
        self.analysis = {"source_data_path": "source_data.json", "source_data_sha256": "",
                         "meeting": "RAN1#122b", "domain_syntheses": domains,
                         "llm_sections": {k: "#### 분석\n제공된 원본 자료 범위의 분석입니다."
                                          for k in ("executive", "competitor", "strategy")}}
        self.source = self.root / "source_data.json"
        self.path = self.root / "analysis.json"
        self.save()

    def test_source_table_row_citations_require_the_exact_resolution_identity(self):
        known = {"AGR-116-7.1-001", "DOC-116-e-R2-2110023-b1195",
                 "DOC-116-e-R2-2110023-t12518-r3"}
        self.assertEqual(self.report._check_numerical_accuracy(
            " ".join(sorted(known)), "domain_synthesis", {"resolution_ids": known}), [])
        unknown = "DOC-116-e-R2-2110023-t12518-r99"
        findings = self.report._check_numerical_accuracy(
            " ".join(sorted(known)) + " " + unknown,
            "domain_synthesis", {"resolution_ids": known})
        self.assertEqual(len(findings), 1)
        self.assertIn(unknown, findings[0].message)

    def save(self):
        self.source.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        self.analysis["source_data_sha256"] = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.save_analysis()

    def save_analysis(self):
        self.path.write_text(json.dumps(self.analysis, ensure_ascii=False), encoding="utf-8")

    def read(self):
        return self.report._read_saved_analysis(self.path, "RAN1#122b")

    def main(self, *args):
        with redirect_stdout(io.StringIO()):
            self.report.main(["RAN1#122b", *map(str, args)])

    def test_saved_cli_runs_eleven_original_validators_and_final_sweep_without_db_or_cli(self):
        before = {p: p.read_bytes() for p in (self.path, self.source)}
        output = self.root / "revised"
        with patch.object(self.report, "validate_llm_output", wraps=self.report.validate_llm_output) as validate, \
                patch.object(self.report, "validate_final_report", wraps=self.report.validate_final_report) as final:
            self.main("--analysis-json", self.path, "--output-dir", output)
        self.assertEqual(validate.call_count, 11)
        self.assertEqual([c.args[1] for c in validate.call_args_list],
                         ["domain_synthesis"] * 8 + ["executive", "competitor", "strategy"])
        self.assertEqual(validate.call_args_list[-3].args[2],
                         {"agr_cnt": 8, "con_cnt": 1, "wa_cnt": 1, "ffs_cnt": 1,
                          "tdoc_total": 2, "total_resolutions": 10})
        self.assertEqual(validate.call_args_list[-2].args[2],
                         {"mod_data": {"Example": 1}, "company_data": self.data["companyContribution"]})
        self.assertEqual(validate.call_args_list[-1].args[2],
                         {"spec_mentions": self.data["specMentions"], "ffs_cnt": 1})
        for call, domain in zip(validate.call_args_list[:8], self.analysis["domain_syntheses"]):
            expected = {r["id"] for key in ("agreements", "conclusions", "workingAssumptions")
                        for r in self.data[key] if self.report.classify_agenda_item(r["agendaNumber"]) == domain}
            self.assertEqual(call.args[2], {"resolution_ids": expected})
        final.assert_called_once()
        self.extract.assert_not_called()
        self.cli.assert_not_called()
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        proof = json.loads((output / "render_provenance.json").read_text())
        self.assertEqual((proof["mode"], proof["approved_cli_calls"], proof["database_queries"], proof["per_call_validations"]),
                         ("saved_analysis_rerender", 0, 0, 11))
        report = (output / "meeting_report_RAN1_122b.md").read_text()
        self.assertIn("신규 LLM 호출 0", report)

    def test_source_bytes_sha_and_meeting_must_match(self):
        self.source.write_bytes(self.source.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.read()
        self.save()
        for target in (self.analysis, self.data["info"]):
            field = "meeting" if target is self.analysis else "meetingNumber"
            original = target[field]
            target[field] = "RAN1#999"
            self.save()
            with self.assertRaisesRegex(ValueError, "meeting"):
                self.read()
            target[field] = original

    def test_unknown_missing_and_domain_metadata_are_rejected(self):
        original = copy.deepcopy(self.analysis)
        changes = [lambda a: a.update(extra=True), lambda a: a.pop("meeting"),
                   lambda a: a["llm_sections"].pop("strategy"),
                   lambda a: a["domain_syntheses"].pop(next(iter(a["domain_syntheses"]))),
                   lambda a: next(iter(a["domain_syntheses"].values())).update(agr_count=True),
                   lambda a: next(iter(a["domain_syntheses"].values())).update(agenda_items=["99"]),
                   lambda a: next(iter(a["domain_syntheses"].values())).update(extra="ignored")]
        for change in changes:
            self.analysis = copy.deepcopy(original)
            change(self.analysis)
            self.save_analysis()
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.read()

    def test_empty_and_failure_prefix_are_not_saved_analysis(self):
        for value in ("", " \n", "(LLM 호출 실패: exit 1)", " \n(LLM 합성 비활성화: no agent)"):
            with self.subTest(value=value):
                self.analysis["llm_sections"]["executive"] = value
                self.save_analysis()
                with self.assertRaises(ValueError):
                    self.read()

    def test_relative_source_containment_and_symlinks_are_rejected(self):
        original = self.analysis["source_data_path"]
        for value in (str(self.source), "../../outside.json"):
            self.analysis["source_data_path"] = value
            self.save_analysis()
            with self.assertRaises((ValueError, FileNotFoundError)):
                self.read()
        alias = self.root / "alias.json"
        alias.symlink_to(self.source)
        self.analysis["source_data_path"] = alias.name
        self.save_analysis()
        with self.assertRaisesRegex(ValueError, "일반 파일"):
            self.read()
        self.analysis["source_data_path"] = original
        self.save_analysis()
        analysis_alias = self.root / "analysis-alias.json"
        analysis_alias.symlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "일반 파일"):
            self.report._read_saved_analysis(analysis_alias, "RAN1#122b")

    def test_rerender_requires_new_output_and_rejects_no_llm_combination(self):
        original = self.path.read_bytes()
        for args in (("--analysis-json", self.path),
                     ("--analysis-json", self.path, "--output-dir", self.root),
                     ("--analysis-json", self.path, "--no-llm")):
            with self.subTest(args=args), patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as err:
                self.main(*args)
            self.assertEqual(err.exception.code, 2)
        self.assertEqual(self.path.read_bytes(), original)
        self.extract.assert_not_called()
        self.cli.assert_not_called()

    def test_source_or_analysis_mutation_during_render_blocks_publication(self):
        for target in (self.source, self.path):
            self.save()
            output = self.root / "unpublished"
            original = self.report.build_report
            def mutate(*args):
                report = original(*args)
                target.write_bytes(target.read_bytes() + b" ")
                return report
            with self.subTest(target=target), patch.object(self.report, "build_report", side_effect=mutate), \
                    self.assertRaisesRegex(ValueError, "변경"):
                self.main("--analysis-json", self.path, "--output-dir", output)
            self.assertFalse(output.exists())

    def test_normal_generation_keeps_eleven_calls_and_persists_reusable_inputs(self):
        output = self.root / "normal"
        self.extract.side_effect = None
        self.extract.return_value = self.data
        self.cli.side_effect = None
        self.cli.return_value = "#### 분석\n원본 자료에 따른 분석입니다."
        with patch.object(self.report.time, "sleep"), \
                patch.object(self.report, "validate_llm_output", wraps=self.report.validate_llm_output) as validate:
            self.main("--output-dir", output)
        self.assertEqual((self.extract.call_count, self.cli.call_count, validate.call_count), (1, 11, 11))
        normal_contexts = [(c.args[1], c.args[2]) for c in validate.call_args_list]
        saved = list(output.glob("analysis-*/analysis.json"))
        self.assertEqual(len(saved), 1)
        data, analysis, _ = self.report._read_saved_analysis(saved[0], "RAN1#122b")
        self.assertEqual((data, len(analysis["domain_syntheses"])), (self.data, 8))
        self.cli.reset_mock()
        with patch.object(self.report, "validate_llm_output", wraps=self.report.validate_llm_output) as validate:
            self.main("--analysis-json", saved[0], "--output-dir", self.root / "rerender")
        self.cli.assert_not_called()
        self.assertEqual([(c.args[1], c.args[2]) for c in validate.call_args_list], normal_contexts)

    def test_current_session_waits_then_runs_original_checks_and_render_without_cli(self):
        output = self.root / "session-report"
        self.extract.side_effect = None
        self.extract.return_value = self.data
        self.cli.side_effect = agent.report_call
        with patch.object(agent, "ROOT", self.root), patch.dict(os.environ, {}, clear=True), \
                patch.object(agent, "_invoke", side_effect=AssertionError("CLI forbidden")) as launch, \
                patch.object(self.report.time, "sleep"), \
                patch.object(self.report, "validate_llm_output", wraps=self.report.validate_llm_output) as validate, \
                patch.object(self.report, "validate_final_report", wraps=self.report.validate_final_report) as final:
            for count in range(1, 12):
                with redirect_stderr(io.StringIO()), self.assertRaises(agent.ReportSessionPending) as pending:
                    self.main("--output-dir", output)
                self.assertEqual(pending.exception.code, 4)
                self.assertFalse((output / "meeting_report_RAN1_122b.md").exists())
                tasks = list(self.root.glob("logs/**/session-*"))
                self.assertEqual(len(tasks), count)
                waiting = [d for d in tasks if json.loads((d / "receipt.json").read_text())["status"] == "awaiting_response"]
                self.assertEqual(len(waiting), 1)
                directory = waiting[0]
                response = json.loads((directory / "request.json").read_text())["response_template"]
                response.update(agent="fixture:current-session", text="#### 분석\n원본 자료에 따른 분석입니다.")
                (directory / "response.json").write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
            validate.reset_mock()
            self.main("--output-dir", output)
        launch.assert_not_called()
        self.assertEqual(validate.call_count, 11)
        final.assert_called_once()
        self.assertTrue((output / "meeting_report_RAN1_122b.md").is_file())
        self.assertEqual(len(list(output.glob("analysis-*/analysis.json"))), 1)
        tasks = list(self.root.glob("logs/**/session-*"))
        self.assertEqual(len(tasks), 11)
        self.assertTrue(all(json.loads((d / "receipt.json").read_text())["status"] == "returned" for d in tasks))
        self.assertTrue(all(json.loads((d / "receipt.json").read_text())["report_validation"] == "pending" for d in tasks))

    def test_company_units_keep_distinct_agreement_index_and_agenda_classification_counts(self):
        text = self.report.build_report(self.data, {}, None)
        self.assertIn("| 1 | Example | 2 | 3 | 150.0 |", text)
        self.assertIn("| 2 | Zero | 0 | 0 | 0.0 |", text)
        self.assertIn("| Rel-19 | 2 | 0 | 0 | 2 |", text)
        self.assertIn("| Rel-20 | 5 | 1 | 0 | 6 |", text)
        self.assertIn("| 6G (Rel-21+) | 1 | 0 | 1 | 2 |", text)
        self.assertIn("개별 기고문의 표준 버전 분포와 구분", text)
        tx = Mock()
        tx.run.return_value = []
        self.report.fetch_company_contribution(tx, "RAN1#122b")
        self.assertIn("count(DISTINCT a) AS agrReferenced", tx.run.call_args.args[0])
        self.assertIn("count(DISTINCT t) AS submitted", tx.run.call_args.args[0])

    def test_summary_scope_and_company_units_reach_normal_prompts(self):
        self.cli.side_effect = None
        self.cli.return_value = "분석입니다."
        with redirect_stdout(io.StringIO()), patch.object(self.report.time, "sleep"):
            self.report.generate_llm_sections(self.data, {})
        executive, competitor, strategy = [c.args[0] for c in self.cli.call_args_list]
        self.assertIn("앞 25개", executive)
        self.assertIn("회의 전체에 일정이 없다고 단정하지", executive)
        self.assertIn("제출 100건당 150.0건", competitor)
        self.assertIn("서로 다른 Agreement 수", competitor)
        self.assertIn("기고문 채택률이 아닙니다", competitor)
        self.assertIn("앞 4,000자", strategy)
        self.assertIn("회의 전체의 일정 부재로 단정하지", strategy)

    def test_agenda_components_keep_neighboring_numbers_separate(self):
        expected = {"10.1": "AI/ML 기반 CSI 압축", "10.1.2": "AI/ML 기반 CSI 압축",
                    "8.1.4": "AI/ML 기반 CSI 압축", "8.11": "NTN 비지상 네트워크",
                    "11": "6G 무선 인터페이스", "11.2": "6G 무선 인터페이스",
                    "10.10": "Rel-19 Maintenance 및 기타", "8.20": "Rel-19 Maintenance 및 기타"}
        for agenda, domain in expected.items():
            with self.subTest(agenda=agenda):
                self.assertEqual(self.report.classify_agenda_item(agenda), domain)

    def test_owned_graph_driver_closes_after_session_on_each_query_failure(self):
        tree = ast.parse((REPORTS / "generate_meeting_report.py").read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "extract_all")
        for failure in (OSError, KeyboardInterrupt):
            for position in range(10):
                with self.subTest(failure=failure.__name__, position=position):
                    events = []
                    session = Mock()
                    context = Mock()
                    context.__enter__ = Mock(return_value=session)
                    context.__exit__ = Mock(side_effect=lambda *a: events.append("session_exit"))
                    driver = Mock()
                    driver.session.return_value = context
                    driver.close.side_effect = lambda: events.append("driver_close")
                    session.execute_read.side_effect = [{"fixture": True}] * position + [failure("fixture")]
                    namespace = {n.id: Mock() for n in ast.walk(function)
                                 if isinstance(n, ast.Name) and n.id.startswith("fetch_")}
                    namespace["get_driver"] = Mock(return_value=driver)
                    exec(compile(ast.Module(body=[function], type_ignores=[]), "meeting", "exec"), namespace)
                    with self.assertRaises(failure):
                        namespace["extract_all"]("RAN1#122b")
                    self.assertEqual(events, ["session_exit", "driver_close"])
                    driver.close.assert_called_once_with()
        for missing in (False, True):
            driver = Mock()
            context = Mock(__enter__=Mock(return_value=Mock()), __exit__=Mock(return_value=False))
            driver.session.return_value = context
            context.__enter__.return_value.execute_read.return_value = {} if missing else {"fixture": True}
            namespace["get_driver"] = Mock(return_value=driver)
            with redirect_stdout(io.StringIO()):
                data = namespace["extract_all"]("RAN1#122b")
            self.assertEqual(len(data), 0 if missing else 10)
            driver.close.assert_called_once_with()

    def test_render_preserves_math_distinctions_and_uses_present_appendix_links(self):
        self.assertEqual(self.report.latex_to_readable('1\t2\n3\t4'), '1 2\n3 4')
        self.assertEqual(self.report.latex_to_readable('R1-2\t507297'), 'R1-2507297')
        self.assertEqual(self.report.latex_to_readable('R4-21\t03133'), 'R4-2103133')
        self.assertEqual(self.report.latex_to_readable('R1-123456\t7'), 'R1-123456 7')
        self.assertEqual(self.report.latex_to_readable('R1-2507297\t2'), 'R1-2507297 2')
        self.assertEqual(self.report.latex_to_readable('pre bold text'), 'pre bold text')
        self.assertEqual(self.report.latex_to_readable(r"$\overline{x}$"), "overline(x)")
        self.assertEqual(self.report.latex_to_readable(r"$\sout{old}$"), "[삭제: old]")
        converted = {
            r'$\frac{a}{b}$': '((a)/(b))',
            r'$\frac{a+b}{c+d}$': '((a+b)/(c+d))',
            r'$\frac{a}{\frac{b+c}{d+e}}$': '((a)/(((b+c)/(d+e))))',
            r'$\frac{\frac{a}{b}}{c+d}$': '((((a)/(b)))/(c+d))',
            r'$\hat{x}$': r'\hat{x}',
            r'$\binom{n}{k}$': r'\binom{n}{k}',
            r'$\operatorname{rank}(A)$': r'\operatorname{rank}(A)',
            r'$\sqrt[3]{x}$': r'\sqrt[3]{x}',
            r'$\sqrt{a_{1}}$': r'\sqrt{a_{1}}',
            r'$\alphabeta{x}$': r'\alphabeta{x}',
        }
        for original, expected in converted.items():
            with self.subTest(formula=original):
                self.assertEqual(self.report.latex_to_readable(original), expected)
        self.assertTrue(self.report._has_formula(r"\hat{x}"))
        data = copy.deepcopy(self.data)
        data["agreements"] = [{"id": "AGR-A", "agendaNumber": "10.1", "content": "a\tb"},
                              {"id": "AGR-B", "agendaNumber": "10.1", "content": "ab"}]
        data["tdocStats"] = {"total": 0, "statusBreakdown": [], "topCompanies": []}
        text = self.report.build_report(data, {}, None)
        self.assertNotIn("와 동일", text)
        self.assertNotIn("[부록 C:", text)
        self.assertNotIn("[부록 D:", text)
        self.assertIn("| **합계** | **0** | **—** |", text)
        data["agreements"][0]["content"] = r"$\alpha$"
        text = self.report.build_report(data, {}, None, {"RAN1": "WG 1"})
        self.assertIn("[부록 C:", text)
        self.assertIn("[부록 D:", text)

    def test_analysis_json_rejects_ambiguous_numbers_keys_and_invalid_meeting_info(self):
        for raw in ('{"meeting":1,"meeting":2}', '{"x":NaN}', '{"x":1e999}'):
            with self.subTest(raw=raw):
                self.path.write_text(raw)
                with self.assertRaises(ValueError):
                    self.read()
        self.save()
        original = self.source.read_text()
        for raw in (original.replace('"info": {', '"extra": NaN, "info": {', 1),
                    original.replace('"info": {', '"extra": 1e999, "info": {', 1),
                    original.replace('"meetingNumber":', '"meetingNumber": "duplicate", "meetingNumber":', 1)):
            self.source.write_text(raw)
            self.analysis["source_data_sha256"] = hashlib.sha256(self.source.read_bytes()).hexdigest()
            self.save_analysis()
            with self.subTest(source_json=raw[:50]), self.assertRaises(ValueError):
                self.read()
        for info in (None, [], "RAN1#122b"):
            self.data["info"] = info
            self.save()
            with self.subTest(info=info), self.assertRaisesRegex(ValueError, "meeting"):
                self.read()

    def test_failed_analysis_snapshot_removes_only_its_new_directory(self):
        from common import atomic_io
        parent = self.root / "snapshots"
        parent.mkdir()
        existing = parent / "analysis-existing"
        existing.mkdir()
        (existing / "source_data.json").write_text("retained")
        for error in (OSError, KeyboardInterrupt):
            for operation in ("fsync", "replace"):
                real_operation = getattr(atomic_io.os, operation)
                for position in (1, 2):
                    calls = 0
                    def inject(*args):
                        nonlocal calls
                        calls += 1
                        if calls == position:
                            raise error("fixture")
                        return real_operation(*args)
                    with self.subTest(error=error.__name__, operation=operation, position=position), \
                            patch.object(atomic_io.os, operation, side_effect=inject), self.assertRaises(error):
                        self.report._save_analysis_inputs(parent, "RAN1#122b", self.data,
                                                         self.analysis["domain_syntheses"], self.analysis["llm_sections"])
                    self.assertEqual(list(parent.iterdir()), [existing])
                    self.assertEqual((existing / "source_data.json").read_text(), "retained")
        self.report._save_analysis_inputs(parent, "RAN1#122b", self.data,
                                         self.analysis["domain_syntheses"], self.analysis["llm_sections"])
        self.assertEqual(len(list(parent.glob("analysis-*/analysis.json"))), 1)

    def test_failed_report_write_preserves_previous_report_and_cleans_temporary(self):
        from common import atomic_io
        output = self.root / "normal-atomic"
        output.mkdir()
        target = output / "meeting_report_RAN1_122b.md"
        target.write_text("previous report")
        self.extract.side_effect = None
        self.extract.return_value = self.data
        for error in (OSError, KeyboardInterrupt):
            for operation in ("fsync", "replace"):
                with self.subTest(error=error.__name__, operation=operation), \
                        patch.object(atomic_io.os, operation, side_effect=error("fixture")), self.assertRaises(error):
                    self.main("--no-llm", "--output-dir", output)
                self.assertEqual(target.read_text(), "previous report")
                self.assertEqual(list(output.iterdir()), [target])
        self.main("--no-llm", "--output-dir", output)
        self.assertIn("# 3GPP", target.read_text())


class CompanyMetricUnitTests(unittest.TestCase):
    """원래 보고서 생성기의 회사 표·집계 AST를 실행하며 DB와 모델은 불러오지 않는다."""

    def function(self, filename, name, **namespace):
        tree = ast.parse((REPORTS / filename).read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        exec(compile(ast.Module(body=[function], type_ignores=[]), filename, "exec"), namespace)
        return namespace[name]

    def company_table(self, filename, name, heading, data, **namespace):
        tree = ast.parse((REPORTS / filename).read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        def literal(node):
            return (node.value.args[0].value if isinstance(node, ast.Expr)
                    and isinstance(node.value, ast.Call) and node.value.args
                    and isinstance(node.value.args[0], ast.Constant) else None)
        start = next(i for i, n in enumerate(function.body) if literal(n) == heading)
        if filename == "generate_premeeting_review.py":
            end = next(i for i in range(start + 1, len(function.body))
                       if literal(function.body[i]) == "### 2.3 Agenda Item별 Resolution 분포")
        else:
            end = next(i + 1 for i in range(start + 1, len(function.body))
                       if isinstance(function.body[i], ast.If)
                       and isinstance(function.body[i].test, ast.Name)
                       and function.body[i].test.id == "reflection_data")
        scope = {"L": [], "data": data, **namespace}
        if filename == "generate_premeeting_review.py":
            scope["_is_focus_company"] = self.function(filename, "_is_focus_company")
        exec(compile(ast.Module(body=function.body[start:end], type_ignores=[]), filename, "exec"), scope)
        return "\n".join(scope["L"])

    def test_premeeting_actual_table_keeps_zero_and_over_hundred_index_and_influence(self):
        data = {"companyBreakdown": [{"company": "Example", "submitted": 2, "agrReferenced": 3},
                                     {"company": "Zero", "submitted": 0, "agrReferenced": 0}]}
        text = self.company_table("generate_premeeting_review.py", "build_report",
                                  "### 2.2 회사별 기고 현황 (Top 20)", data, focus_company=None)
        self.assertIn("| 1 | Example | 2 | 3 | 150.0 | █████ 1.00 |", text)
        self.assertIn("| 2 | Zero | 0 | 0 | 0.0 | ░░░░░ 0.00 |", text)
        self.assertIn("서로 다른 Agreement 수", text)
        self.assertIn("기고문 채택률과 구분", text)
        tx = Mock()
        tx.run.return_value = []
        self.function("generate_premeeting_review.py", "fetch_company_breakdown")(tx, "RAN1#122b")
        query = tx.run.call_args.args[0]
        self.assertIn("count(DISTINCT t) AS submitted", query)
        self.assertIn("count(DISTINCT a) AS agrReferenced", query)

    def test_trend_original_aggregator_preserves_cross_meeting_reference_index(self):
        rows = [{"company": "Example", "mn": "RAN1#122b", "totalTdocs": 2, "reflectedTdocs": 3},
                {"company": "Zero", "mn": "RAN1#122b", "totalTdocs": 0, "reflectedTdocs": 0}]
        result = self.function("generate_trend_report.py", "aggregate_company_reflections",
                               defaultdict=defaultdict)(rows, ["RAN1#122b"])
        self.assertEqual(result, [("Example", {"RAN1#122b": {"total": 2, "reflected": 3, "rate": 150.0}}, 150.0),
                                  ("Zero", {"RAN1#122b": {"total": 0, "reflected": 0, "rate": 0}}, 0)])
        for builder, heading in (("build_report_strategy", "## 부록 E: Company 참조 Tdoc 지표"),
                                 ("build_report_manager", "## 부록 C: Company 참조 Tdoc 지표")):
            text = self.company_table("generate_trend_report.py", builder, heading, {},
                                      aggregated={"reflectionData": result})
            self.assertIn("| Example | 2 | 3 | 150.0 |", text)
            self.assertIn("| Zero | 0 | 0 | 0.0 |", text)
            self.assertIn("참조 Tdoc의 제출 회의를 제한하지 않는 집계", text)
            self.assertIn("기고문 채택률과 구분", text)
        tx = Mock()
        tx.run.return_value = []
        self.function("generate_trend_report.py", "fetch_company_reflections")(tx, ["RAN1#122b"])
        query = tx.run.call_args.args[0]
        self.assertIn("count(DISTINCT ref) AS reflectedTdocs", query)
        self.assertIn("count(DISTINCT t) AS totalTdocs", query)
        self.assertNotIn("PRESENTED_AT", query.split("OPTIONAL MATCH", 1)[1])

    def test_trend_strategy_prompt_uses_reference_units_without_adoption_claim(self):
        tree = ast.parse((REPORTS / "generate_trend_report.py").read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                        and n.name == "generate_llm_strategy_report")
        prompt = next(n.value for n in function.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "prompt" for t in n.targets))
        literal_text = "".join(n.value for n in prompt.values if isinstance(n, ast.Constant))
        self.assertIn("제출 100건당 참조 Tdoc", literal_text)
        self.assertIn("참조 Tdoc의 제출 회의를 제한하지 않는 집계", literal_text)
        self.assertIn("참조 관계를 기고문 채택이나 기술적 우수성 판정으로 해석하지", literal_text)
        self.assertNotIn("기고 채택률", literal_text)


class BlockReportCliTests(unittest.TestCase):
    def test_partial_and_total_failures_reach_cli_exit_status(self):
        import argparse
        import sys
        source = REPORTS / 'generate_block_report.py'
        tree = ast.parse(source.read_text())
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        entrypoint = tree.body[-1]
        configs = {'A': {'chain': 'RX'}, 'B': {'chain': 'RX'}, 'C': {'chain': 'TX'}}
        scenarios = ((['--block', 'A'], ['A'], set(), 0),
                     (['--block', 'A'], ['A'], {'A'}, 1),
                     (['--all'], ['A', 'B', 'C'], set(), 0),
                     (['--all'], ['A', 'B', 'C'], {'B'}, 1),
                     (['--chain', 'RX'], ['A', 'B'], {'B'}, 1),
                     (['--all'], ['A', 'B', 'C'], {'A', 'B', 'C'}, 1),
                     ([], [], set(), 2))
        for arguments, selected, failing, expected in scenarios:
            with self.subTest(arguments=arguments, failing=sorted(failing)):
                def generate(block, meeting, args):
                    if block in failing:
                        raise RuntimeError('synthetic producer failure')
                    return 'synthetic-report.md'
                producer = Mock(side_effect=generate)
                namespace = {'__name__': '__main__', 'argparse': argparse,
                             'load_block_config': Mock(return_value=configs),
                             'generate_one_block': producer}
                output = io.StringIO()
                with patch.object(sys, 'argv',
                                  [str(source), '--meeting', 'RAN1#122b', *arguments]), \
                     redirect_stdout(output), patch('sys.stderr', new_callable=io.StringIO):
                    try:
                        exec(compile(ast.Module(body=[main, entrypoint], type_ignores=[]),
                                     str(source), 'exec'), namespace)
                    except SystemExit as exc:
                        code = exc.code
                    else:
                        code = 0
                self.assertEqual(code, expected)
                self.assertEqual([call.args[0] for call in producer.call_args_list], selected)
                if failing:
                    self.assertIn('생성 실패', output.getvalue())


class BlockLatestLayerSearchTests(unittest.TestCase):
    """블록·CSI 실제 검색 함수의 최신 TS/TR 범위와 다른 자료의 기존 범위를 검사한다."""

    SOURCES = ("generate_block_report.py", "generate_csi_port_report.py")

    def query_filter(self, filename, collection, filters=None):
        import math
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        source = REPORTS / filename
        tree = ast.parse(source.read_text())
        node = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "VectorDBClient")
        transport = Mock()
        transport.query_points.return_value = types.SimpleNamespace(points=[])
        embed = Mock(return_value=[0.25, 0.75])
        factory = Mock(return_value=transport)
        namespace = {"QdrantClient": factory, "Filter": Filter,
                     "FieldCondition": FieldCondition, "MatchValue": MatchValue,
                     "embed_query_local": embed, "math": math,
                     "VDB_KEY_TDOC": "ran1_tdoc_chunks", "VDB_KEY_TS": "ran1_ts_sections",
                     "VDB_KEY_CR": "ran1_cr_chunks", "VDB_KEY_TR": "ran1_tr_sections"}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec",
                     dont_inherit=True), namespace)
        with redirect_stdout(io.StringIO()):
            client = namespace["VectorDBClient"]()
        close = getattr(client, "close", None)
        self.addCleanup(close if callable(close) else client.client.close)
        rows = client.search(collection, "synthetic query", filters=filters)
        self.assertEqual(rows, [])
        transport.query_points.assert_called_once()
        call = transport.query_points.call_args
        self.assertEqual(call.kwargs["collection_name"], collection)
        self.assertEqual(call.kwargs["query"], [0.25, 0.75])
        embed.assert_called_once_with(collection, "synthetic query")
        return call.kwargs["query_filter"]

    def assert_latest_only(self, query_filter):
        self.assertIsNotNone(query_filter)
        self.assertEqual([(condition.key, condition.match.value)
                          for condition in query_filter.must_not], [("releaseAware", True)])

    def test_ts_and_tr_default_queries_exclude_historical_release_points(self):
        for filename in self.SOURCES:
            for collection in ("ran1_ts_sections", "ran1_tr_sections"):
                with self.subTest(filename=filename, collection=collection):
                    query_filter = self.query_filter(filename, collection)
                    self.assert_latest_only(query_filter)
                    self.assertFalse(query_filter.must)

    def test_latest_layer_keeps_explicit_ts_and_tr_payload_conditions(self):
        for filename in self.SOURCES:
            for collection, field, value in (("ran1_ts_sections", "specNumber", "38.211"),
                                             ("ran1_tr_sections", "trNumber", "38.901")):
                with self.subTest(filename=filename, collection=collection):
                    query_filter = self.query_filter(filename, collection, {field: value})
                    self.assert_latest_only(query_filter)
                    self.assertEqual([(condition.key, condition.match.value)
                                      for condition in query_filter.must], [(field, value)])

    def test_tdoc_and_cr_keep_existing_unfiltered_and_meeting_filtered_queries(self):
        for filename in self.SOURCES:
            for collection, field in (("ran1_tdoc_chunks", "meetingId"),
                                      ("ran1_cr_chunks", "meeting")):
                with self.subTest(filename=filename, collection=collection):
                    self.assertIsNone(self.query_filter(filename, collection))
                    query_filter = self.query_filter(filename, collection, {field: "RAN1#123"})
                    self.assertFalse(query_filter.must_not)
                    self.assertEqual([(condition.key, condition.match.value)
                                      for condition in query_filter.must], [(field, "RAN1#123")])


class BlockAppendixIntegrityTests(unittest.TestCase):
    """실제 파서·범위 필터·KG 검사를 합성 조회 결과와 대조한다."""

    def setUp(self):
        import re
        from dataclasses import dataclass
        from common.markdown_structure import fence_mask

        source = REPORTS / "validate_block_report.py"
        names = {"Finding", "BlockReportParser", "layer1_data_integrity", "_verify_kg_counts"}
        nodes = [node for node in ast.parse(source.read_text()).body
                 if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names]
        self.assertEqual(len(nodes), len(names))
        self.scope = {"Path": Path, "re": re, "sys": sys, "dataclass": dataclass,
                      "fence_mask": fence_mask, "__file__": str(source),
                      "__name__": "block_appendix_integrity_fixture"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec",
                     dont_inherit=True), self.scope)

        producer = REPORTS / "generate_block_report.py"
        names = {"_vdb_queries_by_collection", "expand_block_keywords",
                 "fetch_block_agreements", "fetch_block_conclusions", "filter_by_primary_keywords"}
        nodes = [node for node in ast.parse(producer.read_text()).body
                 if isinstance(node, ast.FunctionDef) and node.name in names or
                 isinstance(node, ast.Assign) and any(
                     isinstance(target, ast.Name) and target.id == "_VDB_QUERY_CONFIG_KEYS"
                     for target in node.targets)]
        self.assertEqual(len(nodes), len(names) + 1)
        self.producer = types.ModuleType("generate_block_report")
        self.producer.get_ts_terms = lambda _: []
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(producer), "exec",
                     dont_inherit=True), self.producer.__dict__)
        self.producer.fetch_block_crs = Mock(return_value={"target": [], "recent": [], "history": []})
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-block-appendix-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "report.md"
        original_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), original_path))
        self.agreements = [self.row("AGR-A"), self.row("AGR-B")]
        self.conclusions = [self.row("CON-A"), self.row("WA-B")]

    @staticmethod
    def row(identifier, *, meeting="RAN1#122b", content="block primary decision"):
        return {"id": identifier, "meeting": meeting, "content": content, "hasFFS": False}

    def evaluate(self, appendix_a=None, appendix_b=None, *, use_kg=True, query_failure=False):
        appendix_a = [row["id"] for row in self.agreements] if appendix_a is None else appendix_a
        appendix_b = [row["id"] for row in self.conclusions] if appendix_b is None else appendix_b
        # 헤더는 중복을 넣기 전의 실제 선택 범위 건수로 고정한다.
        a_count = sum(row["meeting"] == "RAN1#122b" and "block" in row["content"] and
                      "noise" not in row["content"] and "primary" in row["content"]
                      for row in self.agreements)
        b_count = sum(row["meeting"] == "RAN1#122b" and "block" in row["content"] and
                      "noise" not in row["content"] and "primary" in row["content"]
                      for row in self.conclusions)
        lines = ["**블록**: RX-D — 합성 보고서", "**미팅**: RAN1#122b",
                 f"| 블록 관련 Agreement | {a_count}건 | FFS: 0건 |",
                 f"| Conclusion/WA | {b_count}건 |",
                 "| 관련 CR | 총 0건 | 이번 미팅 0 | 최근 0 | 이력 0 |",
                 "| 관련 TR | 0건 |", "| 미팅 전체 TDoc | 0건 |", "---",
                 "## 부록 A: Agreement 전체 목록"]
        lines += [f"| {i} | {identifier} | RAN1#122b |" for i, identifier in enumerate(appendix_a, 1)]
        lines += ["## 부록 B: Conclusion / WorkingAssumption 전체 목록"]
        lines += [f"| {i} | {identifier} | RAN1#122b |" for i, identifier in enumerate(appendix_b, 1)]
        self.path.write_text("\n".join(lines) + "\n")
        parsed = self.scope["BlockReportParser"](self.path)
        self.driver = MagicMock()
        session = self.driver.session.return_value.__enter__.return_value = Mock()
        session.execute_read.side_effect = lambda function, *args: function(session, *args)

        def run(query, **parameters):
            if query_failure:
                raise RuntimeError("synthetic query failure")
            self.assertIn("m.meetingNumber = $meeting", query)
            self.assertIn("NOT", query)
            self.assertEqual(parameters, {"regex": ".*block.*", "noise_regex": ".*noise.*",
                                          "meeting": "RAN1#122b"})
            rows = self.agreements if "a.resolutionId AS id" in query else self.conclusions
            return [dict(row) for row in rows if row["meeting"] == parameters["meeting"] and
                    "block" in row["content"] and "noise" not in row["content"]]

        session.run.side_effect = run
        neo4j = types.ModuleType("neo4j")
        neo4j.READ_ACCESS = "READ"
        config = {"neo4j_regex": ".*block.*", "noise_regex": ".*noise.*",
                  "primary_keywords": ["primary"]}
        with patch.dict(sys.modules, {"generate_block_report": self.producer, "neo4j": neo4j}):
            return self.scope["layer1_data_integrity"](parsed, self.driver if use_kg else None, config)

    def test_each_appendix_rejects_duplicate_identifiers_without_kg(self):
        for keyword, identifier, check in (("appendix_a", "AGR-A", "L1-05-duplicates"),
                                            ("appendix_b", "CON-A", "L1-06-duplicates")):
            with self.subTest(appendix=keyword):
                findings = self.evaluate(**{keyword: [identifier, identifier]}, use_kg=False)
                self.assertEqual(next(row.severity for row in findings if row.check_id == check), "FAIL")
                self.driver.session.assert_not_called()

    def test_equal_row_counts_cannot_replace_missing_identity_with_duplicate(self):
        for keyword, identifier, check, count_check in (
            ("appendix_a", "AGR-A", "L1-07", "L1-05"),
            ("appendix_b", "CON-A", "L1-09", "L1-06"),
        ):
            with self.subTest(appendix=keyword):
                findings = self.evaluate(**{keyword: [identifier, identifier]})
                self.assertEqual(next(row.severity for row in findings if row.check_id == count_check), "PASS")
                failure = next(row for row in findings if row.check_id == check)
                self.assertEqual(failure.severity, "FAIL")
                self.assertIn("누락 1건", failure.detail)

    def test_matching_empty_and_nonempty_populations_pass(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                if empty:
                    self.agreements, self.conclusions = [], []
                findings = self.evaluate()
                self.assertFalse(any(row.severity == "FAIL" for row in findings))
                for check in ("L1-07", "L1-09"):
                    self.assertEqual(next(row.severity for row in findings if row.check_id == check), "PASS")

    def test_each_appendix_rejects_missing_extra_and_substituted_ids(self):
        for keyword, first, second, check in (("appendix_a", "AGR-A", "AGR-B", "L1-07"),
                                               ("appendix_b", "CON-A", "WA-B", "L1-09")):
            for identifiers in ([first], [first, second, "OUTSIDE"], [first, "OUTSIDE"]):
                with self.subTest(appendix=keyword, ids=identifiers):
                    findings = self.evaluate(**{keyword: identifiers})
                    self.assertEqual(next(row.severity for row in findings if row.check_id == check), "FAIL")

    def test_kg_identity_population_uses_same_meeting_and_block_filters(self):
        for rows in (self.agreements, self.conclusions):
            rows.extend([self.row("OTHER-MEETING", meeting="RAN1#121"),
                         self.row("NOISE", content="block primary noise"),
                         self.row("OTHER-BLOCK", content="unrelated primary decision"),
                         self.row("NO-PRIMARY", content="block secondary decision")])
        findings = self.evaluate(appendix_a=["AGR-A", "AGR-B"], appendix_b=["CON-A", "WA-B"])
        self.assertFalse(any(row.severity == "FAIL" for row in findings))
        self.assertEqual(self.driver.session.return_value.__enter__.return_value.run.call_count, 2)

    def test_query_failure_is_fail_not_empty_population(self):
        findings = self.evaluate(query_failure=True)
        failure = next(row for row in findings if row.check_id == "L1-KG")
        self.assertEqual(failure.severity, "FAIL")
        self.assertFalse(any(row.check_id in {"L1-07", "L1-09"} and row.severity == "PASS"
                             for row in findings))


class BlockCoverageHeaderTests(unittest.TestCase):
    """실제 파서의 미회수 헤더는 0건과 구분하여 검증 결과로 남긴다."""

    def setUp(self):
        import re
        from dataclasses import dataclass
        from common.markdown_structure import fence_mask

        source = REPORTS / "validate_block_report.py"
        tree = ast.parse(source.read_text())
        names = {"Finding", "BlockReportParser", "layer4_coverage"}
        nodes = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))
                 and n.name in names]
        self.assertEqual(len(nodes), len(names))
        self.scope = {"Path": Path, "re": re, "dataclass": dataclass,
                      "fence_mask": fence_mask,
                      "__name__": "block_coverage_header_fixture"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec",
                     dont_inherit=True), self.scope)
        self.temporary = tempfile.TemporaryDirectory(prefix="spectra-block-header-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "report.md"
        self.vdb = (("vdb_tdoc", "TDoc 원문 검색", "TDoc 원문"),
                    ("vdb_ts", "TS 조문 검색", "TS Section"),
                    ("vdb_cr", "CR 변경 본문 검색", "CR 변경 본문"),
                    ("vdb_tr", "TR 연구 검색", "TR Section"))

    def evaluate(self, missing=(), count=0, appendix=True):
        lines = ["> | FFS: 0건 |", "> | 관련 CR | 총 0건 |", "> | 관련 TR | 0건 |"]
        lines += [f"> | {label} | {count}건 |" for key, label, _ in self.vdb
                  if key not in missing]
        lines += ["## 부록 C: VectorDB"]
        if count and appendix:
            lines += [label for _, _, label in self.vdb]
        self.path.write_text("\n".join(lines) + "\n")
        parser = self.scope["BlockReportParser"](self.path)
        before = copy.deepcopy(parser.header)
        rows = self.scope["layer4_coverage"](parser)
        self.assertEqual(parser.header, before)
        return parser, rows

    def test_each_missing_vdb_header_is_reported_as_failure(self):
        for key, _, _ in self.vdb:
            with self.subTest(key=key):
                parser, rows = self.evaluate(missing=(key,))
                self.assertIsNone(parser.header[key])
                failures = [r for r in rows if r.check_id == "L4-04-header"]
                self.assertEqual(len(failures), 1)
                self.assertEqual(failures[0].severity, "FAIL")
                self.assertIn(key, failures[0].detail)

    def test_all_missing_vdb_headers_remain_missing(self):
        keys = [key for key, _, _ in self.vdb]
        parser, rows = self.evaluate(missing=keys)
        self.assertTrue(all(parser.header[key] is None for key in keys))
        failure = next(r for r in rows if r.check_id == "L4-04-header")
        self.assertEqual(failure.severity, "FAIL")
        self.assertTrue(all(key in failure.detail for key in keys))

    def test_zero_and_nonzero_vdb_counts_preserve_existing_verdicts(self):
        for count in (0, 2):
            with self.subTest(count=count):
                parser, rows = self.evaluate(count=count)
                self.assertTrue(all(parser.header[key] == count for key, _, _ in self.vdb))
                self.assertFalse(any(r.severity == "FAIL" for r in rows))
                self.assertEqual(next(r.severity for r in rows if r.check_id == "L4-04"), "PASS")

    def test_missing_header_keeps_other_used_collection_findings(self):
        for missing in ((), ("vdb_tdoc",)):
            with self.subTest(missing=missing):
                _, rows = self.evaluate(missing=missing, count=2, appendix=False)
                self.assertEqual(next(r.severity for r in rows if r.check_id == "L4-04"), "WARN")
                self.assertEqual(any(r.check_id == "L4-04-header" and r.severity == "FAIL"
                                     for r in rows), bool(missing))


if __name__ == "__main__":
    unittest.main()
