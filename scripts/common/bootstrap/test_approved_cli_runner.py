#!/usr/bin/env python3
"""test_approved_cli_runner.py — 승인 CLI의 실패·출력·권한 분리를 검사한다.

Spec: docs/common/process/internal_agent_guide.md.
Ontology: 작성·독립 검토 JSON의 신원과 실패 전파.
Cycle: 사내 에이전트 연결.
배경: 외부 계정 없이 CLI 어댑터가 진행 로그와 결과·진단을 섞지 않는지 확인한다.
사용: python3 -B scripts/common/bootstrap/test_approved_cli_runner.py
LLM 호출: 없음. 출력 계약 fixture와 실제 로컬 자식 프로세스로 중단을 확인한다.
"""
import json
import io
import os
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path
import unittest
import tempfile
import venv
from unittest.mock import patch
from contextlib import ExitStack, redirect_stderr, redirect_stdout

import approved_cli_runner as runner
import doctor


class RunnerTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("SPECTRA_AGENT_MODEL", None)
        os.environ.pop("SPECTRA_AGENT_PROBE_BUDGET_SECONDS", None)

    def test_default_commands_keep_existing_argv_without_model_override(self):
        output = Path("fixture-final.txt")
        with patch.object(runner.shutil, "which", side_effect=lambda agent: f"/fixture/{agent}"):
            for agent in ("codex", "claude"):
                for mode in ("json", "task"):
                    with self.subTest(agent=agent, mode=mode):
                        if agent == "codex":
                            expected = ["/fixture/codex", "--no-daemon", "--ask-for-approval", "never", "exec",
                                        "--ephemeral", "--skip-git-repo-check", "--cd", str(Path.cwd().resolve()),
                                        "--color", "never", "--sandbox", "read-only" if mode == "json" else "workspace-write",
                                        "--output-last-message", str(output)]
                            if mode == "task":
                                expected += ["-c", "sandbox_workspace_write.network_access=true"]
                            expected += ["-"]
                        else:
                            expected = ["/fixture/claude", "-p", "--output-format", "json", "--no-session-persistence",
                                        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                                        "--settings", '{"disableAllHooks":true}']
                            expected += (["--tools", "Read", "--allowedTools", "Read"] if mode == "json" else
                                         ["--tools", "Read,Write,Edit,Bash,Glob,Grep,WebSearch,WebFetch,Agent,Skill"])
                        self.assertEqual(runner.command(agent, mode, output), expected)

    def test_model_override_is_one_opaque_argument_for_each_agent_and_mode(self):
        model = "organization approved/model:fixture;$CONFIG$(ignored)"
        with patch.object(runner.shutil, "which", side_effect=lambda agent: f"/fixture/{agent}"):
            for agent in ("codex", "claude"):
                for mode in ("json", "task"):
                    with self.subTest(agent=agent, mode=mode):
                        baseline = runner.command(agent, mode, Path("final.txt"))
                        with patch.dict(os.environ, {"SPECTRA_AGENT_MODEL": model}):
                            argv = runner.command(agent, mode, Path("final.txt"))
                        self.assertEqual(argv.count("--model"), 1)
                        model_index = argv.index("--model")
                        self.assertEqual(argv[model_index + 1], model)
                        self.assertEqual(argv[:model_index] + argv[model_index + 2:], baseline)
                        self.assertEqual(len(argv), len(baseline) + 2)

    def test_invalid_model_values_are_rejected_before_cli_invocation(self):
        values = ("", " ", "--other-option", "-m other", " approved", "approved ",
                  "approved\nother", "approved\r\nother", "approved\x00other", "approved\tother",
                  "approved\x7fother", "approved\u2028other")
        for agent in ("codex", "claude"):
            for mode in ("json", "task"):
                for index, model in enumerate(values):
                    with self.subTest(agent=agent, mode=mode, case=index), \
                            patch.object(runner.os, "environ", {**os.environ, "SPECTRA_AGENT_MODEL": model}), \
                            patch.object(runner, "invoke") as execute:
                        with self.assertRaisesRegex(ValueError, "SPECTRA_AGENT_MODEL"):
                            runner.run(agent, mode, "Fixture task")
                        execute.assert_not_called()

    def test_invalid_model_diagnostic_never_contains_the_supplied_value(self):
        value = "private-model-value\n--private-option"
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"SPECTRA_AGENT_MODEL": value}), \
                patch.object(sys, "argv", ["approved_cli_runner.py", "--agent", "claude"]), \
                patch.object(sys, "stdin", io.StringIO("Fixture task")), \
                patch.object(runner, "invoke") as execute, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(runner.main(), 1)
        execute.assert_not_called()
        self.assertIn("SPECTRA_AGENT_MODEL", stderr.getvalue())
        self.assertNotIn("private-model-value", stdout.getvalue() + stderr.getvalue())
        self.assertNotIn("private-option", stdout.getvalue() + stderr.getvalue())

    def test_failure_classification_preserves_only_safe_categories(self):
        cases = {
            "API Error: Connection error. secret-token": "network_transient",
            "socket hang up; ECONNRESET; private-host": "network_transient",
            "getaddrinfo EAI_AGAIN private-host": "network_transient",
            "HTTP 401 invalid API key secret": "auth",
            "authentication_error: Connection error": "auth",
            "API Error: 403; fetch failed": "auth",
            "self signed certificate; fetch failed": "tls",
            "CERTIFICATE_VERIFY_FAILED": "tls",
            "request timed out": "timeout",
            "getaddrinfo ENOTFOUND private-host": "network",
            "error: unexpected argument '--private-option' found": "cli_usage",
            "unknown option '--private-option'": "cli_usage",
            "Claude Code cannot be launched inside another Claude Code session.": "nested_session",
            "spawn private-command ENOENT": "local_process",
            "EACCES: permission denied, open 'private-file'": "local_process",
            "permission denied": "unknown",
            "access denied": "unknown",
            "unrecognized error; private account data": "unknown",
        }
        for diagnostic, expected in cases.items():
            with self.subTest(category=expected, diagnostic=diagnostic):
                failure = type("Result", (), {"returncode": 1, "stdout": "", "stderr": diagnostic})()
                with patch.object(runner.shutil, "which", return_value="/fixture/claude"), \
                        patch.object(runner, "invoke", return_value=failure):
                    with self.assertRaises(runner.CliFailure) as caught:
                        runner.run("claude", "json", "Task")
                self.assertEqual(caught.exception.category, expected)
                self.assertEqual(runner.reported_failure(str(caught.exception)), expected)
                self.assertEqual(runner.reported_failure_details(str(caught.exception)),
                                 {"source": "child_cli", "agent": "claude", "category": expected,
                                  "child_exit": 1, "adapter_exit": 1})
                self.assertNotIn(diagnostic, str(caught.exception))
        self.assertEqual(runner.reported_failure("unstructured private stderr"), "unknown")
        self.assertEqual(runner.reported_failure("[SPECTRA_AGENT_FAILURE:invented]"), "unknown")

    def test_structured_child_failures_preserve_only_observed_exit_and_safe_enums(self):
        diagnostic = "private account token https://private.example/model/private-model"
        for agent in ("claude", "codex"):
            for code in (7, -9):
                with self.subTest(agent=agent, child_exit=code), \
                        patch.object(runner.shutil, "which", return_value="/private/account/cli"), \
                        patch.object(runner, "invoke", return_value=subprocess.CompletedProcess(
                            ["private-command"], code, diagnostic, diagnostic)):
                    with self.assertRaises(runner.CliFailure) as caught:
                        runner.run(agent, "json", "private task")
                text = str(caught.exception)
                self.assertEqual(runner.reported_failure_details(text),
                                 {"source": "child_cli", "agent": agent, "category": "unknown",
                                  "child_exit": code, "adapter_exit": 1})
                self.assertIn("현재 대화와 별도로 실행한", text)
                self.assertNotIn("private", text)

    def test_structured_failure_reader_rejects_untrusted_fields_and_keeps_legacy_marker(self):
        fallback = {"source": "unknown", "agent": None, "category": "auth",
                    "child_exit": None, "adapter_exit": None}
        valid = {"source": "child_cli", "agent": "codex", "category": "auth",
                 "child_exit": 7, "adapter_exit": 1}
        marker = "[SPECTRA_AGENT_FAILURE:auth]"
        self.assertEqual(runner.reported_failure_details(marker), fallback)
        self.assertEqual(runner.reported_failure_details("private unstructured diagnostic"),
                         {**fallback, "category": "unknown"})
        invalid = [None, [], {}, {**valid, "source": "private-account"},
                   {**valid, "agent": "private-account"}, {**valid, "category": "tls"},
                   {**valid, "child_exit": True}, {**valid, "child_exit": "7"},
                   {**valid, "adapter_exit": True}, {**valid, "adapter_exit": 0},
                   {**valid, "stderr": "private account token"}]
        for index, value in enumerate(invalid):
            with self.subTest(case=index):
                text = marker + "\n[" + runner.FAILURE_DETAILS_MARKER + json.dumps(value) + "]"
                self.assertEqual(runner.reported_failure_details(text), fallback)
                self.assertNotIn("private", json.dumps(runner.reported_failure_details(text)))
        for suffix in ("{broken}", json.dumps(valid)[:-1], "x" * 2049, "[" * 1000 + "]" * 1000):
            text = marker + "\n[" + runner.FAILURE_DETAILS_MARKER + suffix + "]"
            self.assertEqual(runner.reported_failure_details(text), fallback)

    def test_adapter_exceptions_report_safe_failure_metadata_without_raw_exception(self):
        cases = [(PermissionError(13, "private account token", "/private/account/cli"), "local_process"),
                 (FileNotFoundError(2, "private token", "/private/account/cli"), "local_process"),
                 (ValueError("https://private.example/private-token"), "unknown")]
        for exception, category in cases:
            stderr = io.StringIO()
            with self.subTest(category=category), \
                    patch.object(sys, "argv", ["approved_cli_runner.py", "--agent", "claude"]), \
                    patch.object(sys, "stdin", io.StringIO("private task")), \
                    patch.object(runner, "run", side_effect=exception), redirect_stderr(stderr):
                self.assertEqual(runner.main(), 1)
            self.assertEqual(runner.reported_failure_details(stderr.getvalue()),
                             {"source": "adapter", "agent": "claude", "category": category,
                              "child_exit": None, "adapter_exit": 1})
            self.assertNotIn("private", stderr.getvalue())

    def test_interrupted_adapter_reports_its_exit_without_inventing_a_child_exit(self):
        stderr = io.StringIO()
        with patch.object(sys, "argv", ["approved_cli_runner.py", "--agent", "codex"]), \
                patch.object(sys, "stdin", io.StringIO("Task")), \
                patch.object(runner, "run", side_effect=KeyboardInterrupt), redirect_stderr(stderr):
            self.assertEqual(runner.main(), 130)
        self.assertEqual(runner.reported_failure_details(stderr.getvalue()),
                         {"source": "adapter", "agent": "codex", "category": "interrupted",
                          "child_exit": None, "adapter_exit": 130})

    def test_plain_stdout_echo_does_not_establish_network_failure(self):
        diagnostic = "Analyze the following text: Connection error; fetch failed"
        failure = subprocess.CompletedProcess([], 1, diagnostic, "unrecognized execution error")
        self.assertEqual(runner.process_failure_category(failure), "unknown")
        failure.stdout = json.dumps({"is_error": False, "result": diagnostic})
        self.assertEqual(runner.process_failure_category(failure), "unknown")
        failure.stdout = json.dumps({"is_error": True, "result": "API Error: Connection error"})
        self.assertEqual(runner.process_failure_category(failure), "network_transient")
        failure.stderr = "HTTP 401 authentication failed"
        self.assertEqual(runner.process_failure_category(failure), "auth")
        failure.stderr = "fetch failed"
        failure.stdout = json.dumps({"is_error": True, "result": "HTTP 401 authentication failed"})
        self.assertEqual(runner.process_failure_category(failure), "auth")

    def test_claude_error_envelope_carries_safe_network_diagnosis(self):
        response = type("Result", (), {"returncode": 0, "stderr": "", "stdout": json.dumps({
            "is_error": True, "errors": ["API Error: Connection error. private-host"],
            "result": "private credential"})})()
        with patch.object(runner.shutil, "which", return_value="/fixture/claude"), \
                patch.object(runner, "invoke", return_value=response):
            with self.assertRaises(runner.CliFailure) as caught:
                runner.run("claude", "json", "Task")
        self.assertEqual(caught.exception.category, "network_transient")
        self.assertEqual(runner.reported_failure_details(str(caught.exception)),
                         {"source": "child_cli", "agent": "claude", "category": "network_transient",
                          "child_exit": 0, "adapter_exit": 1})
        self.assertNotIn("private", str(caught.exception))

    def test_adapter_timeout_emits_safe_timeout_marker(self):
        stderr = io.StringIO()
        with patch.object(sys, "argv", ["approved_cli_runner.py", "--agent", "claude"]), \
                patch.object(sys, "stdin", io.StringIO("Task")), \
                patch.object(runner, "run", side_effect=subprocess.TimeoutExpired(
                    "private command", 180, stderr="private credential")), redirect_stderr(stderr):
            self.assertEqual(runner.main(), 1)
        self.assertEqual(runner.reported_failure(stderr.getvalue()), "timeout")
        self.assertNotIn("private", stderr.getvalue())

    def test_codex_final_file_and_actual_invocation_identity(self):
        def execute(argv, **kwargs):
            self.assertIn("read-only", argv)
            self.assertEqual(argv[argv.index("--cd") + 1], str(Path.cwd().resolve()))
            self.assertNotIn("--ignore-user-config", argv)
            self.assertNotIn("--ignore-rules", argv)
            self.assertNotIn("danger-full-access", argv)
            output = Path(argv[argv.index("--output-last-message") + 1])
            output.write_text('{"agent":"invented-label","ready":true}')
            return type("Result", (), {"returncode": 0, "stdout": "unrelated progress", "stderr": ""})()
        with patch.object(runner.shutil, "which", return_value="/usr/bin/codex"), \
                patch.object(runner, "invoke", side_effect=execute):
            value = json.loads(runner.run("codex", "json", "Read and judge sources."))
        self.assertTrue(value["ready"])
        self.assertRegex(value["agent"], r"^codex:[0-9a-f-]{36}$")

    def test_agent_failure_does_not_expose_cli_diagnostic(self):
        failure = type("Result", (), {"returncode": 1, "stdout": "private account data", "stderr": "credential bytes private-model-value"})()
        with patch.dict(os.environ, {"SPECTRA_AGENT_MODEL": "private-model-value"}), \
                patch.object(runner.shutil, "which", return_value="/usr/bin/codex"), \
                patch.object(runner, "invoke", return_value=failure):
            with self.assertRaisesRegex(ValueError, "exit 1") as caught:
                runner.run("codex", "json", "Task")
        self.assertNotIn("private", str(caught.exception))
        self.assertNotIn("credential bytes", str(caught.exception))
        self.assertNotIn("private-model-value", str(caught.exception))

    def test_claude_envelope_requires_success_and_one_json_object(self):
        response = subprocess.CompletedProcess([], 0, "", "")
        with patch.object(runner.shutil, "which", return_value="/usr/bin/claude"), \
                patch.object(runner, "invoke", return_value=response):
            for result in ('{"ready":true}', '```json\n{"ready":true}\n```',
                           '  \r\n```json\r\n{"ready":true}\r\n```\r\n'):
                with self.subTest(result=result):
                    response.stdout = json.dumps({"is_error": False, "result": result})
                    self.assertEqual(json.loads(runner.run("claude", "json", "Task")), {"ready": True})
                    self.assertEqual(runner.run("claude", "task", "Task"), result)
            response.stdout = json.dumps({"is_error": True, "result": '```json\n{"ready":true}\n```'})
            with self.assertRaisesRegex(runner.CliFailure, "오류 응답"):
                runner.run("claude", "json", "Task")

    def test_claude_json_rejects_prose_multiple_blocks_and_non_objects(self):
        block = '```json\n{"ready":true}\n```'
        response = subprocess.CompletedProcess([], 0, "", "")
        with patch.object(runner.shutil, "which", return_value="/usr/bin/claude"), \
                patch.object(runner, "invoke", return_value=response):
            for result in ("secret diagnostic\n" + block, block + "\nsecret diagnostic",
                           block + "\n" + block, '```json\n[{"ready":true}]\n```',
                           '```json\n{"ready":true}\n{"ready":false}\n```'):
                with self.subTest(result=result):
                    response.stdout = json.dumps({"is_error": False, "result": result})
                    with self.assertRaises(runner.CliFailure) as caught:
                        runner.run("claude", "json", "Task")
                    self.assertEqual(caught.exception.category, "response")
                    self.assertNotIn("secret diagnostic", str(caught.exception))

    def test_missing_executable_empty_task_and_openrouter_endpoint_are_rejected(self):
        with patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "찾을 수"):
                runner.command("codex", "json", Path("final.txt"))
        with self.assertRaisesRegex(ValueError, "비었습니다"):
            runner.run("codex", "json", " ")
        with patch.dict(os.environ, {"OPENAI_BASE_URL": "https://openrouter.ai/api/v1"}):
            with self.assertRaisesRegex(ValueError, "직접 인증"):
                runner.run("codex", "json", "Task")

    def test_claude_task_supports_independent_review_and_project_skills(self):
        with patch.object(runner.shutil, "which", return_value="/usr/bin/claude"):
            task = runner.command("claude", "task", Path("final.txt"))
            judge = runner.command("claude", "json", Path("final.txt"))
        tools = set(task[task.index("--tools") + 1].split(","))
        self.assertTrue({"Agent", "Skill", "Glob", "Grep", "Read", "Write", "Bash"} <= tools)
        self.assertEqual(judge[judge.index("--tools") + 1], "Read")
        self.assertNotIn("--dangerously-skip-permissions", task)
        self.assertNotIn("--permission-mode", task)
        self.assertNotIn("--allowedTools", task)

    def test_actual_claude_child_separates_session_marker_and_preserves_organization_env(self):
        with tempfile.TemporaryDirectory() as temporary:
            fake = Path(temporary) / "claude"
            fake.write_text(f"#!{sys.executable}\n" +
                "import json,os,sys\n" +
                "sys.stdin.read()\n" +
                "assert 'CLAUDECODE' not in os.environ\n" +
                "assert os.environ['SPECTRA_TEST_COMPANY_SETTING'] == 'approved'\n" +
                "assert os.environ['NODE_EXTRA_CA_CERTS'] == '/company/test-ca.pem'\n" +
                "assert sys.argv.count('--model') == 1\n" +
                "assert sys.argv[sys.argv.index('--model')+1] == os.environ['SPECTRA_AGENT_MODEL']\n" +
                "print(json.dumps({'is_error':False,'result':'{\"ready\":true}'}))\n")
            fake.chmod(0o700)
            with patch.dict(os.environ, {"CLAUDECODE": "1", "SPECTRA_TEST_COMPANY_SETTING": "approved",
                                         "NODE_EXTRA_CA_CERTS": "/company/test-ca.pem",
                                         "SPECTRA_AGENT_MODEL": "approved-company-model:fixture"}), \
                    patch.object(runner.shutil, "which", return_value=str(fake)):
                self.assertTrue(json.loads(runner.run("claude", "json", "Task"))["ready"])
                self.assertEqual(os.environ["CLAUDECODE"], "1")

    def test_actual_task_adapters_share_prepared_input_root_venv_and_safe_results(self):
        """Exercise the real task preparer, configuration argv and both child protocols."""
        with tempfile.TemporaryDirectory(prefix="spectra-task-adapters-") as temporary:
            root = Path(temporary)
            (root / ".git").mkdir()
            bootstrap = root / "scripts/common/bootstrap"
            common = root / "scripts/common/common"
            bootstrap.mkdir(parents=True)
            common.mkdir(parents=True)
            source = Path(runner.__file__).parent
            for name in ("approved_cli_runner.py", "prepare_agent_task.py"):
                shutil.copyfile(source / name, bootstrap / name)
            shutil.copyfile(source.parent / "common/approved_cli_process.py", common / "approved_cli_process.py")
            for name in ("approved_agent_claude_task.json", "approved_agent_codex_task.json"):
                destination = bootstrap / "config" / name
                destination.parent.mkdir(exist_ok=True)
                shutil.copyfile(source / "config" / name, destination)
            environment_root = root / "fixture-venv"
            venv.EnvBuilder(with_pip=False).create(environment_root)
            python = environment_root / "bin/python"
            fake = '''import hashlib,json,os,pathlib,subprocess,sys
task = sys.stdin.read()
if os.environ.get('SPECTRA_TEST_EXIT'):
    print('private fixture diagnostic')
    print('private fixture credential', file=sys.stderr)
    raise SystemExit(7)
child = subprocess.run(['python3','-B','-c',
    'import json,sys; print(json.dumps({"executable":sys.executable,"prefix":sys.prefix}))'],
    check=True,capture_output=True,text=True)
result = json.dumps({'stdin_sha256':hashlib.sha256(task.encode('utf-8')).hexdigest(),
    'cwd':str(pathlib.Path.cwd()),'path_first':os.environ['PATH'].split(os.pathsep)[0],
    'virtual_env':os.environ.get('VIRTUAL_ENV'),'child_python':json.loads(child.stdout),
    'session_marker':os.environ.get('CLAUDECODE'),
    'company_setting':os.environ.get('SPECTRA_TEST_COMPANY_SETTING'),
    'company_ca':os.environ.get('NODE_EXTRA_CA_CERTS')})
if pathlib.Path(sys.argv[0]).name == 'codex':
    assert '--cd' in sys.argv and sys.argv[sys.argv.index('--cd')+1] == str(pathlib.Path.cwd())
    pathlib.Path(sys.argv[sys.argv.index('--output-last-message')+1]).write_text(result)
    print('unrelated fixture progress')
else:
    assert '--tools' in sys.argv and 'Agent' in sys.argv[sys.argv.index('--tools')+1]
    print(json.dumps({'is_error':False,'result':result,'diagnostic':'unrelated fixture progress'}))
'''
            for agent in ("claude", "codex"):
                executable = environment_root / "bin" / agent
                executable.write_text(f"#!{python} -B\n" + fake)
                executable.chmod(0o700)
            # Run preparation inside the actual venv, so runner_env is exercised
            # rather than patched. No real CLI, model, database or network is used.
            driver = '''import hashlib,json,pathlib,sys
root=pathlib.Path.cwd()
sys.path.insert(0,str(root/'scripts/common/bootstrap'))
import prepare_agent_task as task
for reference in {task.COMMON_GUIDE,*task.REFERENCES['answer']}:
    path=root/reference; path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text('Fixture operational contract.\\n')
question=root/'question.md'; question.write_text('Fixture question: verify the local adapter contract.\\n')
prepared=task.prepare('answer',question,'fixture_case',root/'logs/task')
content=prepared.read_text(encoding='utf-8')
environment=task.runner_env()
results={}
for agent in ('claude','codex'):
    config=root/'scripts/common/bootstrap/config'/f'approved_agent_{agent}_task.json'
    argv=task.runner_argv(config)
    success=task.invoke(argv,input=content,cwd=root,env=environment,timeout=15)
    failure=task.invoke(argv,input=content,cwd=root,
        env={**environment,'SPECTRA_TEST_EXIT':'7'},timeout=15)
    results[agent]={'returncode':success.returncode,'stdout':success.stdout,'stderr':success.stderr,
        'failure_returncode':failure.returncode,'failure_stdout':failure.stdout,'failure_stderr':failure.stderr}
print(json.dumps({'expected_sha256':hashlib.sha256(prepared.read_bytes()).hexdigest(),
    'task':json.loads(prepared.with_name('task.json').read_text()),'results':results}))
'''
            environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CLAUDECODE="parent-session",
                               SPECTRA_TEST_COMPANY_SETTING="approved", NODE_EXTRA_CA_CERTS="/company/test-ca.pem")
            result = runner.invoke([str(python), "-B", "-c", driver], cwd=root,
                                   env=environment, timeout=30, check=True)
            observed = json.loads(result.stdout)
            self.assertEqual(observed["task"]["status"], "prepared")
            self.assertEqual(observed["task"]["python_executable"], "fixture-venv/bin/python")
            for agent, record in observed["results"].items():
                with self.subTest(agent=agent):
                    self.assertEqual(record["returncode"], 0, record["stderr"])
                    response = json.loads(record["stdout"])
                    self.assertEqual(response["stdin_sha256"], observed["expected_sha256"])
                    self.assertEqual(response["cwd"], str(root))
                    self.assertEqual(response["path_first"], str(environment_root / "bin"))
                    self.assertEqual(response["virtual_env"], str(environment_root))
                    self.assertEqual(response["child_python"]["executable"], str(environment_root / "bin/python3"))
                    self.assertEqual(response["child_python"]["prefix"], str(environment_root))
                    self.assertEqual(response["session_marker"], None if agent == "claude" else "parent-session")
                    self.assertEqual(response["company_setting"], "approved")
                    self.assertEqual(response["company_ca"], "/company/test-ca.pem")
                    self.assertNotIn("unrelated fixture progress", record["stdout"])
                    self.assertEqual(record["failure_returncode"], 1)
                    self.assertIn("exit 7", record["failure_stderr"])
                    self.assertNotIn("private fixture", record["failure_stdout"] + record["failure_stderr"])
            self.assertEqual(list(root.rglob("__pycache__")), [])

    def test_claude_rejects_malformed_or_ambiguous_success_envelopes(self):
        response = type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        with patch.object(runner.shutil, "which", return_value="/usr/bin/claude"), \
                patch.object(runner, "invoke", return_value=response):
            for value in ([], None, {"result": "{}"}, {"is_error": "false", "result": "{}"},
                          {"is_error": False, "result": None}):
                with self.subTest(value=value):
                    response.stdout = json.dumps(value)
                    with self.assertRaises(ValueError):
                        runner.run("claude", "json", "Task")

    def test_task_permissions_are_explicit_and_do_not_bypass_sandbox(self):
        with patch.object(runner.shutil, "which", return_value="/usr/bin/codex"):
            argv = runner.command("codex", "task", Path("final.txt"))
        self.assertIn("workspace-write", argv)
        self.assertIn("sandbox_workspace_write.network_access=true", argv)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", argv)

    def test_doctor_detects_missing_cli_and_redacts_failed_authentication(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / 'runner.json'
            config.write_text(json.dumps({'argv': ['python3', 'scripts/common/bootstrap/approved_cli_runner.py',
                                                  '--agent', 'codex', '--mode', 'json']}))
            with patch.dict(os.environ, {'SPECTRA_AGENT_RUNNER_CONFIG': str(config)}):
                with patch.object(doctor.shutil, 'which', side_effect=lambda name: None if name == 'codex' else '/usr/bin/python3'):
                    report = doctor.Report()
                    doctor.check_agent(report, probe=True)
                    self.assertEqual(report.count('FAIL'), 1)
                failure = type('Result', (), {'returncode': 1, 'stdout': 'private account data', 'stderr': 'private credential'})()
                with patch.object(doctor.shutil, 'which', return_value='/usr/bin/command'), \
                        patch.object(runner, 'invoke', return_value=failure):
                    report = doctor.Report()
                    doctor.check_agent(report, probe=True)
                    self.assertEqual(report.count('FAIL'), 1)
                    self.assertNotIn('private', json.dumps(report.rows))

    def test_doctor_requires_json_adapter_and_successful_preparation_response(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / 'runner.json'
            argv = ['python3', 'scripts/common/bootstrap/approved_cli_runner.py', '--agent', 'codex', '--mode', 'task']
            config.write_text(json.dumps({'argv': argv}))
            with patch.dict(os.environ, {'SPECTRA_AGENT_RUNNER_CONFIG': str(config)}), \
                    patch.object(doctor.shutil, 'which', return_value='/usr/bin/command'), \
                    patch.object(runner, 'invoke') as execute:
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                self.assertEqual(report.count('FAIL'), 1)
                execute.assert_not_called()
                argv[-1] = 'json'
                config.write_text(json.dumps({'argv': argv}))
                execute.return_value.returncode = 0
                execute.return_value.stdout = '{"ready":true}'
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                self.assertEqual(report.count('FAIL'), 0)
                self.assertEqual(report.count('OK'), 2)


class DoctorConfigurationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name) / 'private-account-runner.json'
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ))
        os.environ['SPECTRA_AGENT_RUNNER_CONFIG'] = str(self.config)
        stack.enter_context(patch.object(doctor.credentials, 'env_file_values', return_value={}))
        self.which = stack.enter_context(patch.object(doctor.shutil, 'which', return_value='/fixture/command'))
        self.invoke = stack.enter_context(patch.object(runner, 'invoke'))

    def assert_failure(self, expected):
        report = doctor.Report()
        doctor.check_agent(report, probe=True)
        self.assertEqual(report.count('FAIL'), 1)
        self.assertIn(expected, report.rows[-1]['detail'])
        self.assertNotIn('private-account', json.dumps(report.rows))
        self.invoke.assert_not_called()

    def test_missing_setting_distinguishes_standalone_doctor_from_installer(self):
        os.environ.pop('SPECTRA_AGENT_RUNNER_CONFIG')
        self.assert_failure('doctor 단독 점검')

    def test_inline_json_is_rejected_without_disclosing_or_opening_it(self):
        for value in ('{"type":"stdin_json_runner","executable":"private-account"}',
                      '  ["private-account"]'):
            with self.subTest(value=value), patch.dict(os.environ, {'SPECTRA_AGENT_RUNNER_CONFIG': value}), \
                    patch.object(Path, 'read_text', side_effect=AssertionError('inline JSON is not a path')):
                self.assert_failure('JSON 문자열이 아닌 파일 경로')

    def test_unreadable_config_does_not_disclose_its_path(self):
        self.assert_failure('파일 존재·읽기 권한')

    def test_invalid_json_or_wrong_schema_is_rejected_without_disclosure(self):
        for value in ('private-account', '{"type":"stdin_json_runner","executable":"private-account"}',
                      '{"argv":[]}', '["private-account"]'):
            with self.subTest(value=value):
                self.config.write_text(value)
                self.assert_failure('{"argv": [...]}')

    def test_missing_runner_executable_is_distinct_from_missing_cli(self):
        self.config.write_text(json.dumps({'argv': ['private-account-runner']}))
        self.which.return_value = None
        self.assert_failure('argv[0] 실행 파일')

    def test_sdk_marker_does_not_substitute_for_an_installed_cli(self):
        self.config.write_text(json.dumps({'argv': ['python3', str(Path(runner.__file__)),
                                                  '--agent', 'claude', '--mode', 'json']}))
        self.which.side_effect = lambda name: None if name == 'claude' else '/fixture/python'
        with patch.dict(os.environ, {'CLAUDE_AGENT_SDK_VERSION': 'private-account-sdk'}):
            self.assert_failure('command -v claude')

    def test_task_mode_cannot_be_used_for_the_readiness_probe(self):
        self.config.write_text(json.dumps({'argv': ['python3', str(Path(runner.__file__)),
                                                  '--agent', 'claude', '--mode', 'task']}))
        self.assert_failure('--mode json')


class DoctorProbeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        config = Path(self.temporary.name) / "runner.json"
        config.write_text(json.dumps({"argv": ["python3", str(Path(runner.__file__)),
                                               "--agent", "claude", "--mode", "json"]}))
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"SPECTRA_AGENT_RUNNER_CONFIG": str(config)}))
        os.environ.pop("SPECTRA_AGENT_MODEL", None)
        os.environ.pop("SPECTRA_AGENT_PROBE_BUDGET_SECONDS", None)
        stack.enter_context(patch.object(doctor.shutil, "which", return_value="/fixture/command"))
        self.sleep = stack.enter_context(patch.object(doctor.time, "sleep"))
        self.clock = stack.enter_context(patch.object(doctor.time, "monotonic", return_value=0))

    def result(self, category=None, *, stdout=""):
        stderr = (f"[SPECTRA_AGENT_FAILURE:{category}] private diagnostic" if category else "private diagnostic")
        return subprocess.CompletedProcess([], 1 if category else 0, stdout, stderr)

    def test_configured_budget_is_shared_by_both_attempts(self):
        self.clock.side_effect = [10, 11, 14, 20]
        with patch.dict(os.environ, {"SPECTRA_AGENT_PROBE_BUDGET_SECONDS": "300"}), \
                patch.object(runner, "invoke", side_effect=[self.result("network_transient"),
                             self.result(stdout='{"ready":true}')]) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        self.assertEqual([call.kwargs["timeout"] for call in execute.call_args_list], [299, 290])
        self.assertEqual(report.count("FAIL"), 0)
        self.sleep.assert_called_once_with(2)

    def test_configured_budget_boundaries(self):
        for budget in ("1", "3600"):
            with self.subTest(budget=budget), \
                    patch.dict(os.environ, {"SPECTRA_AGENT_PROBE_BUDGET_SECONDS": budget}), \
                    patch.object(runner, "invoke", return_value=self.result(stdout='{"ready":true}')) as execute:
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                self.assertEqual(report.count("FAIL"), 0)
                self.assertEqual(execute.call_args.kwargs["timeout"], int(budget))

    def test_invalid_budget_refuses_without_call_or_value_disclosure(self):
        for value in ("", "0", "-1", "3601", "1.5", "nan", "inf", " 300", "300\n", "9" * 32, "private-budget"):
            with self.subTest(value=value), \
                    patch.dict(os.environ, {"SPECTRA_AGENT_PROBE_BUDGET_SECONDS": value}), \
                    patch.object(runner, "invoke") as execute:
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                self.assertEqual(report.count("FAIL"), 1)
                self.assertIn("SPECTRA_AGENT_PROBE_BUDGET_SECONDS", report.rows[-1]["detail"])
                self.assertNotIn("private-budget", json.dumps(report.rows))
                execute.assert_not_called()
        self.sleep.assert_not_called()

    def test_budget_is_only_used_by_the_explicit_connection_probe(self):
        with patch.dict(os.environ, {"SPECTRA_AGENT_PROBE_BUDGET_SECONDS": "invalid"}), \
                patch.object(runner, "invoke") as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=False)
        self.assertEqual(report.count("FAIL"), 0)
        execute.assert_not_called()

    def test_configured_budget_exhaustion_keeps_the_gate_failed(self):
        self.clock.side_effect = [0, 0, 1, 301]
        with patch.dict(os.environ, {"SPECTRA_AGENT_PROBE_BUDGET_SECONDS": "300"}), \
                patch.object(runner, "invoke", return_value=self.result("network_transient")) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        execute.assert_called_once()
        self.sleep.assert_called_once_with(2)
        self.assertEqual(report.count("FAIL"), 1)
        self.assertIn("300초", report.rows[-1]["detail"])
        self.assertIn("추가 호출을 시작하지 않았다", report.rows[-1]["detail"])

    def test_transient_network_failure_retries_once_then_accepts_ready(self):
        self.clock.side_effect = [0, 0, 1, 3]
        with patch.object(runner, "invoke", side_effect=[self.result("network_transient"),
                          self.result(stdout='{"ready":true}')]) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        self.assertEqual(execute.call_count, 2)
        self.assertEqual([c.kwargs["timeout"] for c in execute.call_args_list], [180, 177])
        self.sleep.assert_called_once_with(2)
        self.assertEqual(report.count("FAIL"), 0)
        self.assertIn("1회 재시도", report.rows[-1]["detail"])
        self.assertNotIn("private", json.dumps(report.rows))

    def test_repeated_network_failure_remains_a_failed_gate_after_two_calls(self):
        with patch.object(runner, "invoke", return_value=self.result("network_transient")) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(report.count("FAIL"), 1)
        self.assertIn("호출 2회", report.rows[-1]["detail"])

    def test_nontransient_and_unknown_failures_never_retry_or_expose_output(self):
        for category in ("auth", "tls", "network", "timeout", "unknown", "invented",
                         "cli_usage", "nested_session", "local_process", "response", "configuration", "interrupted"):
            with self.subTest(category=category), \
                    patch.object(runner, "invoke", return_value=self.result(category)) as execute:
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                execute.assert_called_once()
                self.assertEqual(report.count("FAIL"), 1)
                self.assertNotIn("private", json.dumps(report.rows))
        self.sleep.assert_not_called()

    def test_doctor_reports_child_origin_and_actual_exit_without_raw_diagnostic(self):
        failure = runner.CliFailure('cli_usage', 'fixed summary', agent='claude',
                                    child_exit=7, source='child_cli')
        result = subprocess.CompletedProcess([], 1, '', str(failure) + '\nprivate token and URL')
        with patch.object(runner, 'invoke', return_value=result) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        execute.assert_called_once()
        detail = report.rows[-1]['detail']
        self.assertIn('별도 CLI claude', detail)
        self.assertIn('runner 종료 코드 1, CLI 종료 코드 7', detail)
        self.assertIn('현재 대화의 연결 상태와는 별개', detail)
        self.assertNotIn('private', json.dumps(report.rows))

    def test_doctor_does_not_invent_child_exit_or_cause_for_unclassified_runner(self):
        with patch.object(runner, 'invoke', return_value=self.result('unknown')):
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        detail = report.rows[-1]['detail']
        self.assertIn('실패 위치 미확인', detail)
        self.assertIn('runner 종료 코드 1', detail)
        self.assertNotIn('CLI 종료 코드', detail)
        self.assertNotIn('private', json.dumps(report.rows))

    def test_time_budget_exhaustion_does_not_start_another_call(self):
        self.clock.side_effect = [0, 0, 179]
        with patch.object(runner, "invoke", return_value=self.result("network_transient")) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        execute.assert_called_once()
        self.sleep.assert_not_called()
        self.assertEqual(report.count("FAIL"), 1)

    def test_budget_expiring_during_retry_delay_prevents_the_second_call(self):
        self.clock.side_effect = [0, 0, 1, 181]
        with patch.object(runner, "invoke", return_value=self.result("network_transient")) as execute:
            report = doctor.Report()
            doctor.check_agent(report, probe=True)
        execute.assert_called_once()
        self.sleep.assert_called_once_with(2)
        self.assertEqual(report.count("FAIL"), 1)
        self.assertIn("추가 호출을 시작하지 않았다", report.rows[-1]["detail"])

    def test_timeout_invalid_json_and_value_errors_never_retry(self):
        failures = [subprocess.TimeoutExpired("private command", 180, stderr="private token"),
                    ValueError("private token"), OSError("private command"),
                    self.result(stdout="private invalid json"), self.result(stdout='{"ready":false}'),
                    self.result(stdout="[]"), self.result(stdout="true")]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__), \
                    patch.object(runner, "invoke", side_effect=[failure]) as execute:
                report = doctor.Report()
                doctor.check_agent(report, probe=True)
                execute.assert_called_once()
                self.assertEqual(report.count("FAIL"), 1)
                self.assertNotIn("private", json.dumps(report.rows))
        self.sleep.assert_not_called()

    def test_doctor_main_keeps_nonzero_exit_on_connection_failure(self):
        with patch.object(sys, "argv", ["doctor.py", "--agent-only", "--probe-agent"]), \
                patch.object(runner, "invoke", return_value=self.result("auth")), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(doctor.main(), 1)


@unittest.skipUnless(os.name == "posix", "배포 대상 WSL/Linux 프로세스 그룹 검사")
class ProcessLifecycleTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("SPECTRA_AGENT_MODEL", None)

    def assert_stopped(self, pid: int):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                # 회수 대기 zombie는 실행 중인 자식과 구분한다.
                state = Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1].split()[0]
            except FileNotFoundError:
                return
            if state == "Z":
                return
            time.sleep(0.01)
        self.fail(f"자식 프로세스가 실행 중입니다: {pid}")

    def child_program(self, marker: Path, *, finish: bool) -> str:
        child = ("import os,signal,time;"
                 "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                 f"open({str(marker)!r},'w').write(str(os.getpid()));"
                 "time.sleep(60)")
        return ("import subprocess,sys,time;"
                f"p=subprocess.Popen([sys.executable,'-c',{child!r}],"
                "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
                f"marker=__import__('pathlib').Path({str(marker)!r});"
                "exec('while not marker.exists(): time.sleep(0.01)');"
                + ("print('finished')" if finish else "time.sleep(60)"))

    def test_normal_response_reaps_detached_stdio_child(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / "child.pid"
            result = runner.invoke([sys.executable, "-c", self.child_program(marker, finish=True)],
                                   timeout=5)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), "finished")
            self.assert_stopped(int(marker.read_text()))

    def test_timeout_reaps_child_that_ignores_term(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / "child.pid"
            with self.assertRaises(subprocess.TimeoutExpired):
                runner.invoke([sys.executable, "-c", self.child_program(marker, finish=False)],
                              timeout=1)
            self.assert_stopped(int(marker.read_text()))

    def test_nonzero_check_and_stream_modes_keep_return_contract(self):
        result = runner.invoke([sys.executable, "-c", "import sys;print('out');print('err',file=sys.stderr)"])
        self.assertEqual((result.stdout.strip(), result.stderr.strip()), ("out", "err"))
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            runner.invoke([sys.executable, "-c", "raise SystemExit(7)"], check=True)
        self.assertEqual(caught.exception.returncode, 7)
        with self.assertRaises(ValueError):
            runner.invoke([sys.executable, "-c", "pass"], text=False)

    def test_outer_timeout_reaps_nested_adapter_and_cli_groups(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            marker = root / "child.pid"
            fake = root / "codex"
            fake.write_text(f"#!{sys.executable}\n" + self.child_program(marker, finish=False) + "\n")
            fake.chmod(0o700)
            environment = dict(os.environ, PATH=str(root) + os.pathsep + os.environ.get("PATH", ""))
            with self.assertRaises(subprocess.TimeoutExpired):
                runner.invoke([sys.executable, "-B", str(Path(runner.__file__).resolve()),
                               "--agent", "codex", "--mode", "json"],
                              input="Return JSON", env=environment, timeout=2)
            self.assert_stopped(int(marker.read_text()))


if __name__ == "__main__":
    unittest.main()
