"""Shared identity and safe HTTP diagnostics for official source collection."""
from __future__ import annotations

from collections.abc import Mapping
from email.message import Message
import os
import re
import ssl
from urllib.error import HTTPError, URLError

if __package__:
    from .credentials import env_file_values
else:
    from credentials import env_file_values

SOURCE_USER_AGENT_ENV = "SPECTRA_HTTP_USER_AGENT"
DEFAULT_SOURCE_USER_AGENT = "SPECTRA/1.0"
_USER_AGENT = re.compile(re.escape(DEFAULT_SOURCE_USER_AGENT) + r"(?: \([A-Za-z0-9._-]{1,40}\))?")
_AUTH_HEADERS = ("WWW-Authenticate", "Proxy-Authenticate", "Server")
_CONNECT_AUTH = re.compile(r"\bTunnel connection failed:\s*407\b", re.IGNORECASE)


def source_user_agent() -> str:
    """Read the process override or repository .env, using the default when blank."""
    value = os.environ.get(SOURCE_USER_AGENT_ENV)
    if value is None:
        try:
            value = env_file_values().get(SOURCE_USER_AGENT_ENV)
        except (OSError, UnicodeError):
            raise ValueError(f"{SOURCE_USER_AGENT_ENV} 설정을 위해 저장소 루트 .env를 읽지 못했습니다.") from None
    if value is None or value == "":
        return DEFAULT_SOURCE_USER_AGENT
    if not _USER_AGENT.fullmatch(value):
        raise ValueError(
            f"{SOURCE_USER_AGENT_ENV}에는 SPECTRA/1.0 또는 "
            "SPECTRA/1.0 (승인된-라벨) 형식만 사용할 수 있습니다. "
            "라벨은 영문자, 숫자, 점, 밑줄, 하이픈으로 1~40자를 지정하세요."
        )
    return value


def source_headers() -> dict[str, str]:
    """Return the identity header without changing proxy, CA, or TLS settings."""
    return {"User-Agent": source_user_agent()}


def describe_response_failure(response) -> str:
    """Describe the status and header presence without exposing header values."""
    status = getattr(response, "status_code", getattr(response, "code", None))
    headers = getattr(response, "headers", None)
    names = ({name.lower() for name in headers if isinstance(name, str)}
             if isinstance(headers, (Mapping, Message)) else set())
    status_text = f"HTTP {status}" if type(status) is int and 100 <= status <= 599 else "HTTP 상태 확인 불가"
    if status == 407:
        status_text += " 프록시 인증 필요"
    summary = ", ".join(f"{name} {'있음' if name.lower() in names else '없음'}" for name in _AUTH_HEADERS)
    return f"{status_text} ({summary})"


def _connect_auth_detail() -> str:
    return "HTTPS 프록시 터널 연결 거절 (CONNECT HTTP 407, 프록시 인증 필요, 응답 헤더 확인 불가)"


def describe_request_failure(error: Exception) -> str:
    """Report transport failures without emitting URLs, credentials, or server text."""
    response = getattr(error, "response", None)
    if response is not None:  # requests.Response is false for HTTP error statuses.
        return describe_response_failure(response)
    if isinstance(error, HTTPError):
        return describe_response_failure(error)
    if isinstance(error, URLError):
        if isinstance(error.reason, ssl.SSLError):
            return "TLS 연결 또는 인증서 검증 실패"
        if isinstance(error.reason, TimeoutError):
            return "HTTP 요청 시간 초과"
        if isinstance(error.reason, OSError) and _CONNECT_AUTH.search(str(error.reason)):
            return _connect_auth_detail()
        return "HTTP 연결 실패 (HTTP 응답 없음)"

    from requests import exceptions as http_errors

    if isinstance(error, http_errors.ProxyError):
        # During HTTPS CONNECT, requests may expose the status only in the exception.
        if _CONNECT_AUTH.search(str(error)):
            return _connect_auth_detail()
        return "프록시 연결 실패 (HTTP 상태와 응답 헤더 확인 불가)"
    if isinstance(error, (http_errors.SSLError, ssl.SSLError)):
        return "TLS 연결 또는 인증서 검증 실패"
    if isinstance(error, (http_errors.Timeout, TimeoutError)):
        return "HTTP 요청 시간 초과"
    if isinstance(error, http_errors.ChunkedEncodingError):
        return "HTTP 전송이 완료되기 전에 연결이 끊겼습니다"
    if isinstance(error, http_errors.ConnectionError):
        return "HTTP 연결 실패 (HTTP 응답 없음)"
    return "HTTP 요청 실패 (HTTP 상태 확인 불가)"
