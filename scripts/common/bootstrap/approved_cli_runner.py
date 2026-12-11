#!/usr/bin/env python3
"""approved_cli_runner.py — 승인된 Codex/Claude CLI를 표준입력 계약에 연결한다.

Spec: docs/common/process/internal_agent_guide.md 승인 CLI 연결.
Ontology: TR 판정 JSON과 기존 기능 작업의 의미·검증 계약을 유지한다.
Cycle: 승인 에이전트 작성·독립 검토·사용 기능 실행.
배경: API 키나 OpenRouter 없이 설치된 승인 CLI의 인증을 사용한다.
사용: --agent codex|claude --mode json|task (task 지시는 stdin).
LLM 호출: 지정한 승인 CLI만 호출한다. json은 읽기 전용, task는 작업 영역 쓰기.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import uuid



ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts" / "common" / "common"))
from approved_cli_process import AgentInterrupted, invoke  # noqa: E402


FAILURE_MARKER = "SPECTRA_AGENT_FAILURE:"
FAILURE_DETAILS_MARKER = "SPECTRA_AGENT_FAILURE_DETAILS:"
FAILURE_HINTS = {
    "auth": "인증·조직 접근 거절 신호를 확인했습니다. CLI 로그인과 회사 승인 설정을 확인하세요",
    "tls": "인증서 검증 실패 신호를 확인했습니다. 승인 CLI의 CA·TLS 설정을 확인하세요",
    "network_transient": "통신 연결 실패 신호를 확인했습니다. CLI의 프록시·접속 상태를 확인하세요",
    "network": "네트워크 접근 실패 신호를 확인했습니다. DNS·프록시·접속 허용 설정을 확인하세요",
    "timeout": "승인 CLI 요청의 제한 시간이 지났습니다. 접속 상태와 CLI 응답 지연을 확인하세요",
    "cli_usage": "별도 승인 CLI가 명령 옵션을 거절했습니다. 같은 CLI의 --version·--help와 지원 옵션을 확인하세요",
    "nested_session": "별도 승인 CLI가 중첩 세션을 거절했습니다. 자식 실행 환경과 CLI 세션 설정을 확인하세요",
    "local_process": "별도 승인 CLI의 로컬 실행·파일 접근 오류 신호를 확인했습니다. 실행 파일·PATH·파일 권한을 확인하세요",
    "response": "별도 승인 CLI의 최종 응답 형식이 계약과 다릅니다. JSON 모드와 최종 결과 생성을 확인하세요",
    "configuration": "별도 승인 CLI 실행 설정을 확인하세요. 작업 입력·모델 설정·승인 인증 경로를 사용하세요",
    "interrupted": "별도 승인 CLI 실행이 중단됐습니다. 기존 작업의 종료 상태를 확인한 뒤 재실행하세요",
    "unknown": "현재 대화와 별도로 실행한 승인 CLI·어댑터의 실패입니다. 원인은 확정하지 못했습니다. CLI 버전·실행 설정과 안전한 진단 코드를 확인하세요",
}


class CliFailure(ValueError):
    """원문 출력 대신 허용된 실패 분류만 상위 진단에 전달한다."""

    def __init__(self, category: str, summary: str, *, agent: str | None = None,
                 child_exit: int | None = None, source: str = "adapter", adapter_exit: int = 1):
        self.category = category if category in FAILURE_HINTS else "unknown"
        self.details = {
            "source": source if source in ("child_cli", "adapter") else "adapter",
            "agent": agent if agent in ("claude", "codex") else None,
            "category": self.category,
            "child_exit": child_exit if type(child_exit) is int else None,
            "adapter_exit": adapter_exit if adapter_exit in (1, 130) and type(adapter_exit) is int else 1,
        }
        details = json.dumps(self.details, separators=(",", ":"))
        super().__init__(f"{summary} [{FAILURE_MARKER}{self.category}] {FAILURE_HINTS[self.category]}"
                         f"\n[{FAILURE_DETAILS_MARKER}{details}]")


def failure_category(diagnostic: str) -> str:
    """CLI 오류 신호를 분류하며 토큰·URL·계정 정보는 반환하지 않는다."""
    text = diagnostic.lower()
    if re.search(r"cannot be launched inside another claude code session|nested claude code sessions", text):
        return "nested_session"
    if re.search(r"(?:unknown|unrecognized) (?:option|argument)s?\b|unexpected argument\b|invalid option --", text):
        return "cli_usage"
    if re.search(r"\b(?:enoent|eacces|eperm)\b|failed to spawn|cannot execute", text):
        return "local_process"
    if re.search(r"unauthorized|authentication[_ ](?:failed|error|required)|unable to authenticate|not logged in|"
                 r"login required|invalid[_ ]api[_ ]key|"
                 r"(?:http|status(?: code)?|api error)\s*[:=]?\s*(?:401|403)\b|"
                 r"(?:token|credentials?) (?:has |have )?expired", text):
        return "auth"
    if re.search(r"certificate[_ ]verify[_ ]failed|self[- ]signed certificate|"
                 r"unable to (?:verify|get local issuer)|cert_has_expired|"
                 r"err_tls_cert_altname_invalid|certificate has expired", text):
        return "tls"
    if re.search(r"request timed out|request timeout|api timeout|timeout_error", text):
        return "timeout"
    if re.search(r"econnreset|eai_again|etimedout|connection reset|socket hang up|"
                 r"temporary failure in name resolution|network is unreachable|"
                 r"(?:network|connection) error|fetch failed|failed to connect|"
                 r"unable to connect|stream disconnected before completion", text):
        return "network_transient"
    if re.search(r"enotfound|econnrefused|name or service not known|"
                 r"could not resolve (?:host|proxy)|proxy authentication required", text):
        return "network"
    return "unknown"


def process_failure_category(result: subprocess.CompletedProcess) -> str:
    """stderr와 명시적 오류 응답만 읽고 일반 stdout의 작업·프롬프트는 제외한다."""
    diagnostic = result.stderr or ""
    try:
        envelope = json.loads(result.stdout or "")
    except (ValueError, TypeError):
        return failure_category(diagnostic)
    if isinstance(envelope, dict) and envelope.get("is_error") is True:
        diagnostic += "\n" + json.dumps({key: envelope.get(key) for key in ("errors", "result")})
    return failure_category(diagnostic)


def reported_failure(stderr: str) -> str:
    """어댑터의 고정 진단 코드만 읽고 그 외 오류 내용은 원인 불명으로 둔다."""
    match = re.search(r"\[" + FAILURE_MARKER + r"([a-z_]+)\]", stderr)
    return match[1] if match and match[1] in FAILURE_HINTS else "unknown"


def reported_failure_details(stderr: str) -> dict:
    """허용된 진단 필드만 반환한다. 기존 marker만 있으면 관측하지 않은 값은 비운다."""
    result = {"source": "unknown", "agent": None, "category": reported_failure(stderr),
              "child_exit": None, "adapter_exit": None}
    prefix = "[" + FAILURE_DETAILS_MARKER
    for line in stderr.splitlines():
        if not line.startswith(prefix) or not line.endswith("]") or len(line) > 2048:
            continue
        try:
            value = json.loads(line[len(prefix):-1])
        except (ValueError, TypeError, RecursionError):
            continue
        if (not isinstance(value, dict) or set(value) != set(result)
                or value.get("category") != result["category"]
                or value.get("source") not in ("child_cli", "adapter")
                or value.get("agent") not in (None, "claude", "codex")
                or (value.get("child_exit") is not None and type(value["child_exit"]) is not int)
                or type(value.get("adapter_exit")) is not int or value["adapter_exit"] not in (1, 130)):
            continue
        return {key: value[key] for key in result}
    return result


def command(agent: str, mode: str, output: Path) -> list[str]:
    model = os.environ.get("SPECTRA_AGENT_MODEL")
    model_args = []
    if model is not None:
        if (not model or model != model.strip() or model.startswith("-")
                or len(model.splitlines()) != 1
                or any(ord(character) < 32 or ord(character) == 127 for character in model)):
            raise CliFailure("configuration", "SPECTRA_AGENT_MODEL에는 비어 있지 않은 승인 모델명을 지정하세요. 앞뒤 공백·선행 '-'·개행·제어문자는 사용할 수 없습니다", agent=agent)
        # 모델명은 회사 CLI가 해석한다. 쉘 해석 없이 하나의 인자로 전달한다.
        model_args = ["--model", model]
    executable = shutil.which(agent)
    if not executable:
        raise CliFailure("local_process", "승인 CLI를 찾을 수 없습니다", agent=agent)
    if agent == "codex":
        # 최종 응답은 별도 파일로 받고 진행 스트림을 JSON 결과와 섞지 않는다.
        args = [executable, "--no-daemon", "--ask-for-approval", "never", "exec",
                "--ephemeral", "--skip-git-repo-check",
                "--cd", str(Path.cwd().resolve()),
                "--color", "never", "--sandbox", "read-only" if mode == "json" else "workspace-write",
                "--output-last-message", str(output)]
        if mode == "task":
            args += ["-c", "sandbox_workspace_write.network_access=true"]
        return args + model_args + ["-"]
    args = [executable, "-p", "--output-format", "json", "--no-session-persistence",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--settings", '{"disableAllHooks":true}']
    if mode == "json":
        args += ["--tools", "Read", "--allowedTools", "Read"]
    else:
        # CLI 자체 승인 정책을 유지한다. 회사 설정에서 허용한 도구만 실행한다.
        args += ["--tools", "Read,Write,Edit,Bash,Glob,Grep,WebSearch,WebFetch,Agent,Skill"]
    return args + model_args


def run(agent: str, mode: str, task: str, *, timeout: int = 3600) -> str:
    if not task.strip():
        raise CliFailure("configuration", "표준입력 작업이 비었습니다", agent=agent)
    for name in ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"):
        if "openrouter" in os.environ.get(name, "").lower():
            raise CliFailure("configuration", "승인 CLI의 직접 인증 경로를 사용하세요", agent=agent)
    invocation = f"{agent}:{uuid.uuid4()}"
    with tempfile.TemporaryDirectory(prefix="spectra-agent-result-") as temporary:
        output = Path(temporary) / "final.txt"
        prompt = task
        if mode == "json":
            prompt += (f"\nExecution identity: {invocation}. Return one JSON object only. "
                       "Use this exact identity for its agent field. Read files required by this task; "
                       "do not modify files, execute database writes, or inspect credentials.\n")
        environment = None
        if agent == "claude":
            # 공식 Claude Agent SDK와 같이 자식 CLI의 부모 세션 표지만 분리한다.
            # https://github.com/anthropics/claude-agent-sdk-python/blob/main/src/claude_agent_sdk/_internal/transport/subprocess_cli.py
            environment = {key: value for key, value in os.environ.items() if key != "CLAUDECODE"}
        result = invoke(command(agent, mode, output), input=prompt, text=True,
                        capture_output=True, timeout=timeout, env=environment)
        if result.returncode:
            # CLI의 출력에는 계정·진단 정보가 포함될 수 있다. 상위에는 종류·exit만 전달한다.
            raise CliFailure(process_failure_category(result),
                             f"승인 CLI 실행 실패(exit {result.returncode})",
                             agent=agent, child_exit=result.returncode, source="child_cli")
        if agent == "codex":
            if not output.is_file():
                raise CliFailure("response", "Codex 최종 응답 파일이 없습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli")
            try:
                final = output.read_text(encoding="utf-8")
            except OSError:
                raise CliFailure("local_process", "Codex 최종 응답 파일을 읽지 못했습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli") from None
            except UnicodeError:
                raise CliFailure("response", "Codex 최종 응답 파일의 UTF-8 형식이 유효하지 않습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli") from None
        else:
            try:
                envelope = json.loads(result.stdout)
            except (ValueError, TypeError):
                raise CliFailure("response", "Claude 최종 응답 JSON 형식이 유효하지 않습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli") from None
            if not isinstance(envelope, dict) or envelope.get("is_error") is not False:
                diagnostic = ({key: envelope.get(key) for key in ("errors", "result")}
                              if isinstance(envelope, dict) and envelope.get("is_error") is True else {})
                category = failure_category(json.dumps(diagnostic)) if diagnostic else "response"
                raise CliFailure(category, "Claude 승인 CLI가 오류 응답을 반환했습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli")
            final = envelope.get("result")
            if not isinstance(final, str):
                raise CliFailure("response", "Claude 최종 응답 문자열이 없습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli")
        if mode == "json":
            if agent == "claude":
                # 최종 응답 전체를 감싼 Markdown JSON 코드 블록 한 개를 허용한다.
                fenced = re.fullmatch(r"```json[ \t]*\r?\n(.*)\r?\n```", final.strip(), re.DOTALL)
                if fenced:
                    final = fenced[1]
            try:
                value = json.loads(final)
            except (ValueError, TypeError):
                raise CliFailure("response", "승인 CLI의 최종 응답 JSON 형식이 유효하지 않습니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli") from None
            if not isinstance(value, dict):
                raise CliFailure("response", "승인 CLI의 최종 응답은 JSON 객체여야 합니다",
                                 agent=agent, child_exit=result.returncode, source="child_cli")
            if "agent" in value:
                value["agent"] = invocation
            return json.dumps(value, ensure_ascii=False)
        if not final.strip():
            raise CliFailure("response", "승인 CLI의 최종 응답이 비었습니다",
                             agent=agent, child_exit=result.returncode, source="child_cli")
        return final


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--agent", required=True, choices=("codex", "claude"))
    parser.add_argument("--mode", choices=("json", "task"), default="json")
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout은 양수여야 합니다")
    def interrupted(signum, frame):
        raise AgentInterrupted()

    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        print(run(args.agent, args.mode, sys.stdin.read(), timeout=args.timeout))
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc, CliFailure):
            failure = exc
        elif isinstance(exc, subprocess.TimeoutExpired):
            failure = CliFailure("timeout", "승인 CLI 제한 시간 초과", agent=args.agent)
        elif isinstance(exc, OSError):
            failure = CliFailure("local_process", "승인 CLI 실행 또는 결과 파일 접근 실패", agent=args.agent)
        else:
            failure = CliFailure("unknown", "승인 CLI 실행 또는 응답 처리 오류", agent=args.agent)
        print(f"[FAIL] {failure}", file=sys.stderr)
        return failure.details["adapter_exit"]
    except (AgentInterrupted, KeyboardInterrupt):
        failure = CliFailure("interrupted", "승인 CLI 실행 중단", agent=args.agent, adapter_exit=130)
        print(f"[FAIL] {failure}", file=sys.stderr)
        return 130
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    raise SystemExit(main())
