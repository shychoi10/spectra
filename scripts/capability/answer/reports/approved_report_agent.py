#!/usr/bin/env python3
"""현재 대화의 보고서 판단을 수용하고 선택한 승인 CLI의 호출 근거를 남긴다.

Spec: docs/common/process/internal_agent_guide.md; docs/capability/answer/reports/report_catalog.md.
Ontology: 기존 보고서 원문·포지션 JSON·수렴도·검증 계약을 유지한다.
Cycle: 실제 검색 → 승인 에이전트 판단 → 검증 → 보고서 렌더링.
배경: 현재 대화가 중간 구조화 판단과 서술을 수행하고 기존 검증으로 연결한다.
사용: report_call(prompt, max_tokens); parse_position_response(response, schema).
LLM 호출: 기본 session은 별도 호출 0건이며 명시한 cli 모드만 승인 CLI를 호출한다.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid


ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
COMMON = ROOT / "scripts/common/common"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
from approved_cli_process import invoke as _approved_invoke
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.atomic_io import write_json_atomic, write_text_atomic


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _strict_json(raw):
    """Keep one interpretation for source-bound JSON; duplicate keys are ambiguous."""
    def object_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f"JSON 중복 키: {key}")
            value[key] = item
        return value
    def nonfinite(value):
        raise ValueError(f"JSON 유한수가 아닌 상수: {value}")
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            return nonfinite(value)
        return number
    return json.loads(raw, object_pairs_hook=object_pairs, parse_constant=nonfinite,
                      parse_float=finite_float)


def _write(path: Path, value: dict) -> None:
    write_json_atomic(path, value)


def _invoke(argv: list[str], task: str, timeout: int) -> subprocess.CompletedProcess:
    """공용 승인 CLI의 시간 초과·중단·자식 회수 계약을 사용한다."""
    return _approved_invoke(argv, input=task, timeout=timeout, cwd=ROOT,
                            text=True, capture_output=True)


class ReportSessionError(SystemExit):
    """입력 오류가 생성기의 일반 예외 fallback으로 흐르는 것을 막는다."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(2)

    def __str__(self):
        return self.message


class ReportSessionPending(ReportSessionError):
    """현재 대화가 요청을 읽고 응답을 작성할 때까지 종료 코드 4로 대기한다."""

    def __init__(self, message: str):
        super().__init__(message)
        self.code = 4


def _evidence_directory() -> Path:
    evidence = Path(os.environ.get(
        "SPECTRA_REPORT_AGENT_LOG_DIR", str(ROOT / "logs/capability/answer/reports/agent-calls")
    ))
    if not evidence.is_absolute():
        evidence = ROOT / evidence
    evidence = evidence.resolve()
    if not evidence.is_relative_to(ROOT.resolve()):
        raise ValueError("보고서 호출 근거는 이 저장소 내부에 저장하세요")
    if not evidence.is_relative_to(ROOT.resolve() / "logs"):
        raise ValueError("보고서 호출 근거는 소스 선별에서 제외되는 저장소 logs 내부에 저장하세요")
    return evidence


def _session_report_call(prompt: str, max_tokens: int) -> str:
    """고정 요청 폴더를 준비하고 현재 대화가 작성한 동일 요청의 응답을 검증한다."""
    proof = None
    previous = None
    directory = None
    try:
        evidence = _evidence_directory()
        raw = prompt.encode("utf-8")
        digest = _sha(raw)
        adapter_digest = _sha(Path(__file__).read_bytes())
        directory = evidence / f"session-{digest}-{max_tokens}"
        if directory.is_symlink() or not directory.resolve().is_relative_to(ROOT.resolve() / "logs"):
            raise ValueError("현재 대화 작업 폴더는 logs 안의 실제 디렉터리여야 합니다")
        directory.mkdir(parents=True, exist_ok=True)
        files = {name: directory / name for name in
                 ("prompt.txt", "request.json", "response.json", "response.txt", "receipt.json")}
        for path in files.values():
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("현재 대화 작업 파일은 실제 일반 파일이어야 합니다")
        request = {
            "schema": 1, "mode": "session", "prompt_sha256": digest,
            "requested_max_tokens": max_tokens,
            "response_template": {"schema": 1, "agent": "", "prompt_sha256": digest,
                                  "requested_max_tokens": max_tokens, "text": ""},
        }
        if files["receipt.json"].exists():
            previous = _strict_json(files["receipt.json"].read_bytes())
            if (not isinstance(previous, dict) or type(previous.get("schema")) is not int
                    or previous["schema"] != 1 or previous.get("mode") != "session"
                    or previous.get("status") not in {"awaiting_response", "failed", "returned"}
                    or previous.get("report_validation") != "pending"
                    or previous.get("prompt_sha256") != digest
                    or type(previous.get("requested_max_tokens")) is not int
                    or previous["requested_max_tokens"] != max_tokens):
                raise ValueError("현재 대화 실행 기록의 요청 신원 또는 단계 상태가 다릅니다")
            receipt_fields = {"schema", "mode", "status", "prompt_sha256", "request_sha256",
                              "adapter_sha256", "requested_max_tokens", "report_validation"}
            if previous["status"] == "returned":
                receipt_fields.update(("agent", "response_envelope_sha256", "response_sha256"))
            elif previous["status"] == "failed":
                receipt_fields.add("error_type")
            if set(previous) != receipt_fields:
                raise ValueError("현재 대화 실행 기록의 단계와 응답 근거가 다릅니다")
            if previous.get("adapter_sha256") != adapter_digest:
                raise ValueError("보고서 응답 수용 코드가 변경됐습니다. 기존 근거를 보존하고 새 로그 폴더에서 검토하세요")
            if not files["prompt.txt"].is_file() or not files["request.json"].is_file():
                raise ValueError("기록한 현재 대화 요청 파일이 누락됐습니다")
        if files["prompt.txt"].exists():
            if files["prompt.txt"].read_bytes() != raw:
                raise ValueError("현재 대화의 저장 프롬프트 SHA256이 다릅니다")
        else:
            write_text_atomic(files["prompt.txt"], prompt, overwrite=False)
        if files["request.json"].exists():
            if _strict_json(files["request.json"].read_bytes()) != request:
                raise ValueError("현재 대화의 저장 요청 계약이 다릅니다")
        else:
            write_json_atomic(files["request.json"], request, overwrite=False)
        request_raw = files["request.json"].read_bytes()
        if previous is not None and previous.get("request_sha256") != _sha(request_raw):
            raise ValueError("현재 대화 요청 파일의 SHA256이 실행 기록과 다릅니다")
        proof = {
            "schema": 1, "mode": "session", "status": "awaiting_response",
            "prompt_sha256": digest, "request_sha256": _sha(request_raw),
            "adapter_sha256": adapter_digest,
            "requested_max_tokens": max_tokens, "report_validation": "pending",
        }
        if not files["response.json"].exists():
            if previous is not None and previous["status"] == "returned":
                raise ValueError("수신 기록이 있는 현재 대화 응답 파일이 누락됐습니다")
            _write(files["receipt.json"], proof)
            location = directory.relative_to(ROOT.resolve()).as_posix()
            message = (
                f"보고서 현재 대화 판단 대기 (종료 코드 4): {location}\n"
                "현재 대화 에이전트가 prompt.txt의 원문·작성 규칙과 request.json을 읽고, "
                "response_template에 실제 agent와 text를 채워 같은 폴더의 response.json으로 저장하세요.\n"
                "그다음 작업 폴더·자료 범위·인자를 유지하여 방금 실행한 보고서 명령을 다시 실행하세요. "
                "응답 수용 뒤 원래 보고서 검증과 독립 검토로 완료를 확인합니다."
            )
            print(message, file=sys.stderr)
            raise ReportSessionPending(message)
        response_raw = files["response.json"].read_bytes()
        value = _strict_json(response_raw)
        fields = {"schema", "agent", "prompt_sha256", "requested_max_tokens", "text"}
        if (not isinstance(value, dict) or set(value) != fields
                or type(value.get("schema")) is not int or value["schema"] != 1
                or value["prompt_sha256"] != digest
                or type(value["requested_max_tokens"]) is not int
                or value["requested_max_tokens"] != max_tokens):
            raise ValueError("현재 대화 응답의 스키마·프롬프트 SHA256·요청 한도가 다릅니다")
        if not isinstance(value["agent"], str) or not value["agent"].strip():
            raise ValueError("현재 대화 응답의 실제 작성 신원이 없습니다")
        text = value["text"]
        if not isinstance(text, str) or not text.strip() or "(PENDING:" in text:
            raise ValueError("현재 대화의 보고서 응답이 비었거나 미완료입니다")
        response_digest = _sha(response_raw)
        text_digest = _sha(text.encode("utf-8"))
        if previous is not None and previous["status"] == "returned":
            if (previous.get("agent") != value["agent"]
                    or previous.get("response_envelope_sha256") != response_digest
                    or previous.get("response_sha256") != text_digest
                    or not files["response.txt"].is_file()
                    or _sha(files["response.txt"].read_bytes()) != text_digest):
                raise ValueError("수신 기록이 있는 응답은 보존하고 새 로그 폴더에서 다시 작성하세요")
        if (files["prompt.txt"].read_bytes() != raw
                or files["request.json"].read_bytes() != request_raw
                or files["response.json"].read_bytes() != response_raw):
            raise ValueError("현재 대화 응답 검증 중 입력이 변경됐습니다")
        if files["response.txt"].exists():
            if files["response.txt"].read_bytes() != text.encode("utf-8"):
                raise ValueError("현재 대화 응답 본문 파일의 SHA256이 다릅니다")
        else:
            write_text_atomic(files["response.txt"], text, overwrite=False)
        proof.update(status="returned", agent=value["agent"],
                     response_envelope_sha256=response_digest, response_sha256=text_digest)
        _write(files["receipt.json"], proof)
        return text
    except Exception as exc:
        record_error = ""
        try:
            if proof is not None and (previous is None or previous["status"] != "returned"):
                for key in ("agent", "response_envelope_sha256", "response_sha256"):
                    proof.pop(key, None)
                proof.update(status="failed", error_type=type(exc).__name__)
                _write(directory / "receipt.json", proof)
        except Exception as record_exc:
            # Keep a write failure outside generators' ordinary fallback paths.
            record_error = f" (실패 기록 저장 오류: {type(record_exc).__name__})"
        message = f"보고서 현재 대화 입력 검증 실패: {exc}{record_error}"
        print(message, file=sys.stderr)
        raise ReportSessionError(message) from None


def report_call(prompt: str, max_tokens: int = 4000) -> str:
    """기존 프롬프트를 현재 대화에 준비하거나 선택한 승인 JSON runner에 전달한다.

    JSON runner의 text 필드 안에 원래 요청 형식(산문·JSON 객체·JSON 배열)을
    그대로 받는다. max_tokens는 기존 호출의 요청 메타데이터이며 CLI의 실제
    모델 한도를 변경하거나 성공 응답을 잘라 내지 않는다.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("보고서 프롬프트가 비었습니다")
    if type(max_tokens) is not int or max_tokens < 1:
        raise ValueError("보고서 응답 요청 한도는 양의 정수여야 합니다")
    mode = os.environ.get("SPECTRA_REPORT_AGENT_MODE", "session")
    if mode == "session":
        return _session_report_call(prompt, max_tokens)
    if mode != "cli":
        raise ValueError("SPECTRA_REPORT_AGENT_MODE는 session 또는 cli여야 합니다")
    for key in ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"):
        if "openrouter" in os.environ.get(key, "").lower():
            raise ValueError("승인 CLI의 직접 인증 경로를 사용하세요")
    configured = os.environ.get("SPECTRA_AGENT_RUNNER_CONFIG")
    if not configured:
        raise ValueError("SPECTRA_AGENT_RUNNER_CONFIG에 승인 JSON CLI 설정을 지정하세요")
    config_path = Path(configured)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config_raw = config_path.read_bytes()
    config = _strict_json(config_raw)
    argv = config.get("argv") if isinstance(config, dict) else None
    if not isinstance(argv, list) or not argv or any(
        not isinstance(x, str) or not x or "\x00" in x for x in argv
    ):
        raise ValueError("승인 CLI 설정은 비어 있지 않은 argv 문자열 배열이어야 합니다")
    timeout = int(os.environ.get("SPECTRA_REPORT_AGENT_TIMEOUT", "3600"))
    if timeout < 1:
        raise ValueError("SPECTRA_REPORT_AGENT_TIMEOUT은 양수여야 합니다")
    evidence = _evidence_directory()
    directory = evidence / uuid.uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    raw = prompt.encode("utf-8")
    (directory / "prompt.txt").write_bytes(raw)
    task = (
        "Execute the report request below using its supplied source evidence and original rules. "
        "Do not change the request, invent facts, inspect credentials, or modify files/databases. "
        "Return one JSON object with agent and text fields. The text string must contain exactly "
        "the response requested by report_prompt, including its original JSON format when requested. "
        "Do not replace a missing answer with a PENDING marker. "
        "The requested token budget is metadata, not permission to omit required evidence.\n"
        + json.dumps({"requested_max_tokens": max_tokens, "report_prompt": prompt}, ensure_ascii=False)
    )
    proof = {
        "schema": 1, "status": "started", "prompt_sha256": _sha(raw),
        "runner_config_sha256": _sha(config_raw),
        "adapter_sha256": _sha(Path(__file__).read_bytes()),
        "requested_max_tokens": max_tokens,
        "task_sha256": _sha(task.encode("utf-8")),
    }
    _write(directory / "receipt.json", proof)
    started = time.monotonic()
    try:
        try:
            result = _invoke(argv, task, timeout)
        except subprocess.TimeoutExpired:
            raise ValueError("보고서 승인 CLI 제한 시간 초과") from None
        except OSError:
            raise ValueError("보고서 승인 CLI 프로세스를 시작할 수 없습니다") from None
        if result.returncode:
            raise ValueError(f"보고서 승인 CLI 실행 실패(exit {result.returncode})")
        value = _strict_json(result.stdout)
        if not isinstance(value, dict) or not isinstance(value.get("agent"), str) or not value["agent"]:
            raise ValueError("승인 CLI의 실행 신원 JSON이 없습니다")
        text = value.get("text")
        if not isinstance(text, str) or not text.strip() or "(PENDING:" in text:
            raise ValueError("승인 CLI의 보고서 응답이 비었거나 미완료입니다")
        if config_path.read_bytes() != config_raw:
            raise ValueError("보고서 호출 중 승인 CLI 설정이 변경되었습니다")
        (directory / "response.txt").write_text(text, encoding="utf-8")
        proof.update(status="returned", agent=value["agent"],
                     response_envelope_sha256=_sha(result.stdout.encode("utf-8")),
                     response_sha256=_sha(text.encode("utf-8")))
        return text
    except Exception as exc:
        # CLI stderr/argv/env에는 인증 정보가 포함될 수 있으므로 복사하지 않는다.
        proof.update(status="failed", error_type=type(exc).__name__)
        raise
    finally:
        proof["elapsed_seconds"] = time.monotonic() - started
        _write(directory / "receipt.json", proof)


def _strings(value, field: str) -> None:
    if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
        raise ValueError(f"포지션 JSON {field}는 문자열 배열이어야 합니다")


def _required_strings(value: dict, fields: tuple[str, ...]) -> None:
    for field in fields:
        if not isinstance(value.get(field), str):
            raise ValueError(f"포지션 JSON {field} 문자열이 없습니다")


def _nonempty_strings(value: dict, fields: tuple[str, ...]) -> None:
    _required_strings(value, fields)
    for field in fields:
        if not value[field].strip():
            raise ValueError(f"포지션 JSON {field} 값이 비었습니다")


def _bw_position(value: dict, aggregate: bool) -> None:
    fields = (("company", "preferred_value", "band_context", "stance", "confidence", "evidence_quote", "reasoning")
              if aggregate else ("band_context", "value", "stance", "confidence", "evidence"))
    _required_strings(value, fields)
    _nonempty_strings(value, (("company", "preferred_value", "evidence_quote") if aggregate
                             else ("value", "evidence")))
    if value["confidence"] not in {"high", "medium", "low"}:
        raise ValueError("포지션 JSON confidence가 원래 선언에 없습니다")
    if value["stance"] not in {"propose", "support", "consensus", "analyze", "neutral", "ffs", "agreement"}:
        raise ValueError("포지션 JSON stance가 원래 선언에 없습니다")


def _mod_position(value: dict, aggregate: bool) -> None:
    _required_strings(value, (("company", "primary_preference", "reasoning") if aggregate
                              else ("primary_preference", "complexity_note", "reasoning")))
    if aggregate:
        _nonempty_strings(value, ("company",))
    if "qam_orders" in value:
        _strings(value["qam_orders"], "qam_orders")
    elif not aggregate:
        raise ValueError("포지션 JSON qam_orders가 없습니다")
    stances = value.get("technique_stances")
    if not isinstance(stances, list):
        raise ValueError("포지션 JSON technique_stances 배열이 없습니다")
    for item in stances:
        if not isinstance(item, dict):
            raise ValueError("포지션 JSON 기법 항목은 객체여야 합니다")
        _required_strings(item, ("technique", "stance", "evidence_quote"))
        _nonempty_strings(item, ("technique", "stance", "evidence_quote"))
        _strings(item.get("subtypes"), "subtypes")
        _strings(item.get("performance_claims"), "performance_claims")


def parse_position_response(response: str, schema: str):
    """무효 응답과 실제 빈 포지션을 구분해 원래 JSON 형식을 검사한다."""
    cleaned = response.strip()
    fence = re.fullmatch(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence:
        cleaned = fence.group(1)
    value = _strict_json(cleaned)
    if schema.endswith("-object"):
        if not isinstance(value, dict):
            raise ValueError("포지션 응답은 JSON 객체여야 합니다")
        if schema == "bw-scs-object":
            _required_strings(value, ("reasoning",))
            positions = value.get("positions")
            if not isinstance(positions, list):
                raise ValueError("포지션 JSON positions 배열이 없습니다")
            for item in positions:
                if not isinstance(item, dict):
                    raise ValueError("포지션 JSON 항목은 객체여야 합니다")
                _bw_position(item, False)
        elif schema == "modulation-object":
            _mod_position(value, False)
        else:
            raise ValueError("알 수 없는 포지션 JSON 계약입니다")
    elif schema in {"bw-scs-array", "modulation-array"}:
        if not isinstance(value, list):
            raise ValueError("포지션 응답은 JSON 배열이어야 합니다")
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("포지션 JSON 항목은 객체여야 합니다")
            (_bw_position if schema == "bw-scs-array" else _mod_position)(item, True)
    else:
        raise ValueError("알 수 없는 포지션 JSON 계약입니다")
    return value
