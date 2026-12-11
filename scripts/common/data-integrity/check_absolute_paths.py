#!/usr/bin/env python3
"""check_absolute_paths.py — 홈-절대경로 리터럴의 선언 밖 잔존 검사.

배경
----
프로젝트 위치가 바뀌어도 실행할 수 있도록 경로는 실행 시점의 루트에서 상대경로로
조립한다(CLAUDE.md §5.6). 소스와 문서에 `/home/<user>/workspace/<repo>/...` 같은
호스트 절대경로가 남으면, 이관 뒤 파일을 찾지 못해 빈 결과를 낼 수 있다. 이 검사는
그 경로를 찾아 보고하며, 검사 대상의 부재와 실제 위반 0건을 구분한다.

불변식
------
추적 파일 본문에 홈-절대경로 리터럴이 있어서는 안 된다 — 아래 EXEMPT 에 사유
클래스와 함께 **선언된 자리**를 빼고.

왜 "현행 리포 루트 문자열" 이 아니라 홈-절대경로 전반인가
----------------------------------------------------
현행 루트만 찾으면 이동한 뒤에는 옛 루트 리터럴이 검색어에 걸리지 않아 게이트가
공허하게 통과한다("대상 0"과 "위반 0"은 리포트에서 같아 보인다). 홈 아래 절대경로
전반을 대상으로 삼으면 이동 전후 모두 같은 것을 본다.

면제 클래스
----------
RECORD    과거 사건의 기록 — 인용된 오류 메시지·측정 당시 실행 명령·코멘트 원문.
          기록은 그 시점 문법을 보존해야 하므로 고치지 않는다.
EXTERNAL  리포 밖 호스트 자원 중 `~`/`Path.home()` 으로도 표현할 수 없는 것.
TRACK_OPEN 별도 트랙이 작업 중이라 지금 손대지 않는 자리. 트랙 종료 후 정리 대상.

RECORD는 완료 실행 결과와 보존된 관측 프레임의 구조·원본 결속으로 구분한다.
닫힌 생성기 스키마, 실제 파일 바이트와 JSON 좌표는 과거 명령·응답·입력 위치의
기록 역할을 확인한다. 현재 설정과 별도 명령은 그 역할을 빌리지 못한다. 기록 역할은
관측 내용의 진실, 현재 원본의 존재, 독립성이나 명령 성공 인증과 구별한다.

RECORD·EXTERNAL 은 **건수까지** 선언한다. 면제 파일에 새 리터럴이 하나 늘면
건수가 어긋나 위반으로 잡힌다 — 파일 단위 백지 면제가 되지 않게 하는 장치다.
TRACK_OPEN 만 건수를 비워 둔다(그 트랙이 파일을 계속 고치는 중이므로).

본문 검사 0건이면 절대경로 위반 여부를 판정하지 않는다. 바이너리만 있으면
SKIP·exit 0, 추적된 본문을 열지 못한 항목이 있으면 ERROR·exit 2다.

사용:
    python3 check_absolute_paths.py            # 위반 시 exit 1
    python3 check_absolute_paths.py --verbose  # 면제분까지 전부 출력

Spec: CLAUDE.md §5.6 — 경로 표기 상대경로 원칙.
LLM 호출: 0건 (정합 검증 only).
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import fnmatch
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# 홈 아래 절대경로. `-home-sihyeon-...` 같은 평탄화 식별자나 `~/...` 는 걸리지 않는다.
# 접두 뒤에 경로 조각이 하나 이상 붙어야 한다 — 접두만 홀로 선 자리(이 파일의 정규식
# 원문, 설명문의 `/home/<user>/...` 같은 틀)는 어떤 자리도 가리키지 않으므로 경로가 아니다.
ABS_RE = re.compile(r"(?<![\w~.\-])(?:/home/|/Users/|/root/)(?=[^\s\"'`)\]},;|<>/])[^\s\"'`)\]},;|<>]*")

# (glob, 클래스, 건수 or None, 사유)
EXEMPT: list[tuple[str, str, int | None, str]] = [('docs/tsg/RAN/formal/RAN2/phase-10/README.md', 'RECORD', 1, '당시 파이프라인이 낸 실패 메시지를 원문 그대로 인용'), ('docs/common/process/implementation_process.md', 'RECORD', 1, "교훈 표의 '해결' 행 — 당시 실행한 docker 명령"), ('docs/tsg/build/phase-0/step_3_specs_download.md', 'RECORD', 1, 'parents[N] 오진단 기록 — 당시 호스트의 경로')]

# RECORD (§2.3): a completed subprocess observation, not executable configuration.
# Every field is checked below; neither a filename nor a historical flag suffices.
COMPLETED_EXECUTION_RECORD_FIELDS = {"argv", "executed_at", "returncode", "stdout", "stderr"}
_PLANNED_EXECUTION_WORDS = {"planned", "pending", "scheduled", "template", "configuration", "config",
                            "instructions", "instruction", "parameters", "next", "future"}


def exemption(rel: str):
    for pat, cls, count, why in EXEMPT:
        if fnmatch.fnmatch(rel, pat):
            return cls, count, why
    return None


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "-z"],
                         capture_output=True, check=True).stdout
    return [f for f in out.decode().split("\0") if f]



# Native collaboration task names are slash-delimited identifiers, not host paths.
# Receipt actors need a typed role and its exact source span. A document's
# explicit author attribution declares an identifier role, not execution truth.
# File/command fields retain the path invariant.
NATIVE_TASK = re.compile("/" + r"root/[a-z][a-z0-9_]*(?:/[a-z][a-z0-9_]*)*")
_NATIVE_COMPLETED_AT = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})"
_NATIVE_TIMESTAMP_SUBJECT = (r"(?:의" + _NATIVE_COMPLETED_AT + r"완료response는question\+rawsource만으로도출했다|"
                             r"는" + _NATIVE_COMPLETED_AT + r"에)")
_NATIVE_PROSE_SUFFIX = (r"(?:(?:가|이|은|는)\d+|(?:가|이|은|는|을|를|의|도|와|과|로|으로|에게|에서|이며|이고)|"
                        + _NATIVE_TIMESTAMP_SUBJECT + r")?[.,:!?]?")
SHA256 = re.compile(r"[0-9a-f]{64}")
_ACTOR_WORDS = {"agent", "reader", "reviewer", "worker", "task", "execution", "actor", "author", "executor", "collaborator"}
_ACTOR_FIELDS = {"read_by", "actual_reader", "reader", "reader_agent", "full_body_reader", "agent", "worker",
                 "reviewer", "actual_owner", "known_owner", "removed_by", "consumed_by", "executor", "actor", "sender"}
_RESPONSE_FIELDS = {"full_response", "response", "full_review_response", "full_original_response",
                    "full_independent_response", "complete_independent_response", "actual_full_response",
                    "independent_response", "independent_response_ko", "full_independent_response_ko",
                    "actual_full_independent_answer_ko", "full_actual_original_review_response"}
_CONTEXT_BEGIN=r"(?:^|_|(?-i:(?<=[a-z0-9])(?=[A-Z])))"
_CONTEXT_END=r"(?:$|_|(?-i:(?<=[a-z0-9])(?=[A-Z])))"
_CONTEXT_PREFIX=r"(?:(?:current|live|active|future|planned|pending|scheduled|next|run|execute))?"
_EXECUTION_WORDS=(r"command|commands|commandline|shellcommand|argv|args|argument|arguments|cmd|cwd|workdir|workingdir|working_dir|"
                  r"work_directory|working_directory|workingdirectory|env|environment|exec|execute|executable|shell|script|"
                  r"parameter|parameters|config|configuration|instruction|instructions|chdir")
_PATH_CONTEXT = re.compile(_CONTEXT_BEGIN+_CONTEXT_PREFIX+r"(?:"+_EXECUTION_WORDS+
    r"|workspace|filename|filepath|directory|directories|path|paths|url|uri|open|file|files)"+_CONTEXT_END,re.IGNORECASE)
_EXECUTION_CONTEXT = re.compile(_CONTEXT_BEGIN+_CONTEXT_PREFIX+r"(?:"+_EXECUTION_WORDS+r")"+_CONTEXT_END,re.IGNORECASE)


def _context_key(key):
    """Use word boundaries for snake_case, camelCase and punctuated keys."""
    key = re.sub(r"([A-Z]+)([A-Z][a-z])",r"\1_\2",key)
    key = re.sub(r"([a-z0-9])([A-Z])",r"\1_\2",key)
    return re.sub(r"[^a-z0-9]+","_",key.lower()).strip("_")


def _strict_json(text: str):
    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    def invalid(_value):
        raise ValueError("non-finite JSON number")
    def finite(value):
        number=float(value)
        if not math.isfinite(number):
            raise ValueError("non-finite JSON number")
        return number
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid,parse_float=finite)


def _actor_field(key: str) -> bool:
    words = set(key.split("_"))
    return (key in _ACTOR_FIELDS or ("native" in words and bool(words & _ACTOR_WORDS)) or
            bool(words & _ACTOR_WORDS) and
            bool(words & {"identity", "id", "name", "path", "task", "canonical", "actual", "exposed", "primary", "blind"}) or
            key.endswith(("_identity","_executor")) or
            key in {"actual_identity", "identity", "actual_parent", "parent_identity"})


def _structured_responses(record):
    """JSON response objects whose ordinary UTF-8 serialization matches its pin."""
    digests = {value for key, value in record.items() if key in {"full_response_sha256", "response_sha256"}
               and isinstance(value, str) and SHA256.fullmatch(value)}
    if not digests:
        return
    for key in _RESPONSE_FIELDS:
        value = record.get(key)
        if not isinstance(value, dict) or not value:
            continue
        for indent in (None, 2, 4):
            for ascii_only in (False, True):
                raw = json.dumps(value, ensure_ascii=ascii_only, indent=indent, allow_nan=False).encode("utf-8")
                if any(hashlib.sha256(raw + ending).hexdigest() in digests for ending in (b"", b"\n")):
                    yield value
                    break
            else:
                continue
            break


def _parsed_review_actor(record, rel):
    """A named actor in a retained parsed review, never original-byte auth.

    The separately named canonical digest binds the *current parsed object*.
    Its historical response digest is retained without claiming that the lost
    serialization was recovered. Only the two matching actor leaves acquire a
    role; review prose, source paths and unknown siblings remain live input.
    """
    required = {"role", "executor", "response_sha256", "full_response",
                "retained_response_canonical_sha256"}
    if not isinstance(record, dict) or set(record) != required or rel is None:
        return None
    payload = record["full_response"]
    fields = {"agent", "role", "status", "question_sha256", "independence", "source_root",
              "source_files", "instruction_files", "archetype", "own_conclusion", "claims",
              "case_matrix", "potential_missing_evidence", "uncertainties", "failures_and_limits",
              "delivery_guidance_from_derivation"}
    if not isinstance(payload, dict) or set(payload) != fields:
        return None
    actor, role = record["executor"], record["role"]
    if (not isinstance(actor, str) or not NATIVE_TASK.fullmatch(actor) or actor != payload["agent"] or
            not isinstance(role, str) or role != payload["role"] or
            not re.fullmatch(r"(?:(?:independent|additional)_)?(?:blind_derivation|refutation|adversarial_review|source_cross_check)", role) or
            not all(isinstance(record[k], str) and SHA256.fullmatch(record[k])
                    for k in ("response_sha256", "retained_response_canonical_sha256")) or
            not isinstance(payload["question_sha256"], str) or not SHA256.fullmatch(payload["question_sha256"])):
        return None
    if (not all(isinstance(payload[k], str) and payload[k]
                for k in ("status", "source_root", "own_conclusion", "delivery_guidance_from_derivation")) or
            not all(isinstance(payload[k], list) for k in
                    ("archetype", "claims", "case_matrix", "potential_missing_evidence", "uncertainties", "failures_and_limits"))):
        return None
    for key in ("source_files", "instruction_files"):
        if not isinstance(payload[key], list) or not payload[key] or not all(
                isinstance(row, dict) and set(row) == {"path", "sha256", "read_scope"} and
                all(isinstance(row[k], str) and row[k] for k in ("path", "read_scope")) and
                isinstance(row["sha256"], str) and SHA256.fullmatch(row["sha256"])
                for row in payload[key]):
            return None
    independence = payload["independence"]
    inputs = independence.get("initial_inputs") if isinstance(independence, dict) else None
    if (not isinstance(inputs, list) or not inputs or
            not all(isinstance(name, str) and re.fullmatch(r"00_[A-Za-z0-9_-]+\.md", name)
                    for name in inputs) or len(inputs) != len(set(inputs))):
        return None
    location = Path(rel)
    if (location.is_absolute() or ".." in location.parts or "\\" in rel or
            location.as_posix() != rel or location.parts[:4] != ("docs", "capability", "answer", "cases")):
        return None
    try:
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                               separators=(",", ":"), allow_nan=False).encode("utf-8")
        if hashlib.sha256(canonical).hexdigest() != record["retained_response_canonical_sha256"]:
            return None
        matches = 0
        for name in inputs:
            source = PROJECT_ROOT / location.parent / name
            if any(p.is_symlink() for p in (source, *source.parents)):
                return None
            matches += hashlib.sha256(source.read_bytes()).hexdigest() == payload["question_sha256"]
        if matches != 1:
            return None
    except (OSError, TypeError, ValueError, UnicodeError):
        return None
    return payload, actor


def _response_bound(record: dict, rel=None) -> bool:
    """A review payload has actual response text and its matching declared digest."""
    text_keys = _RESPONSE_FIELDS
    digests = {v for k, v in record.items() if isinstance(v, str) and
               k in {"full_response_sha256", "response_sha256", "report_sha256", "review_report_sha256",
                     "full_original_response_utf8_sha256"} and SHA256.fullmatch(v)}
    for key in ("report", "complete_report"):
        child = record.get(key)
        if isinstance(child, dict) and isinstance(child.get("sha256"), str):
            digests.add(child["sha256"])
    for key in text_keys:
        value = record.get(key)
        if isinstance(value, str) and value and hashlib.sha256(value.encode()).hexdigest() in digests:
            return True
    if next(_structured_responses(record), None) is not None:
        return True
    child = record.get("complete_report")
    if (isinstance(child, dict) and isinstance(child.get("full_response"), str) and bool(child["full_response"]) and
            hashlib.sha256(child["full_response"].encode()).hexdigest() == child.get("sha256")):
        return True
    if rel is not None:
        for key in text_keys:
            value = record.get(key)
            if isinstance(value, dict):
                selected = _bound_record(value, rel, {})
                if selected and isinstance(selected[2], str) and selected[2]:
                    return True
    return False


def _body_binding(record: dict) -> bool:
    """Typed whole-body coordinates and digest/count, without execution claims."""
    return (isinstance(record, dict) and
            any(isinstance(record.get(k), str) and bool(record[k]) for k in ("chunkId", "cid", "CID", "chunk_id")) and
            any(isinstance(record.get(k), str) and SHA256.fullmatch(record[k]) for k in
                ("body_sha256", "whole_body_sha256", "wholebody_sha256", "body_utf8_sha256", "text_utf8_sha256", "text_sha256", "sha256")) and
            any(type(record.get(k)) is int and record[k] >= 0 for k in
                ("char_len", "chars", "body_chars", "body_utf8_bytes", "read_chars", "chars_read", "readchars", "body_characters", "body_char_len", "unicode_character_length", "characters")))


def _native_task_name(value):
    """Normalize the existing explicit transport label for an actor identifier."""
    if not isinstance(value, str):
        return None
    candidate = value.removeprefix("native-agent:")
    return candidate if NATIVE_TASK.fullmatch(candidate) else None


def _completed_timestamp(value):
    """Parse a timezone-aware observation time, including calendar boundaries."""
    if not isinstance(value, str) or not re.fullmatch(_NATIVE_COMPLETED_AT, value):
        return None
    try:
        result = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
        return result if result.utcoffset() is not None else None
    except ValueError:
        return None


def _page_reader_binding(record, rel):
    """Classify a reader in a complete selected-text receipt with exact bytes.

    This binds attribution to the retained page text. It does not certify that
    the declared reading occurred, or that the whole source PDF was read.
    """
    if not isinstance(record, dict) or rel is None:
        return False
    required = {"reader", "path", "sha256", "scope", "disposition"}
    optional = {"chars", "chars_read", "read_chars", "completed_utc", "read_completed_utc",
                "read_started_utc", "pdf_page_one_based", "bytes", "completion_time_note"}
    if not required <= record.keys() <= required | optional:
        return False
    if not all(isinstance(record[k], str) and record[k] for k in required):
        return False
    completions = [record[k] for k in ("completed_utc", "read_completed_utc") if k in record]
    counts = [record[k] for k in ("chars", "chars_read", "read_chars") if k in record]
    if (len(completions) != 1 or _completed_timestamp(completions[0]) is None or
            not counts or not all(type(count) is int and count > 0 for count in counts) or
            not re.match(r"(?:whole|complete)\b", record["scope"], re.I) or
            not SHA256.fullmatch(record["sha256"])):
        return False
    if ("bytes" in record and (type(record["bytes"]) is not int or record["bytes"] <= 0) or
            "completion_time_note" in record and (not isinstance(record["completion_time_note"],str) or not record["completion_time_note"])):
        return False
    if record.get("read_started_utc") is not None:
        started = _completed_timestamp(record["read_started_utc"])
        if started is None or started > _completed_timestamp(completions[0]):
            return False
    if "pdf_page_one_based" in record and not (type(record["pdf_page_one_based"]) is int and record["pdf_page_one_based"] > 0):
        return False
    target = record["path"]
    location, source = Path(target), Path(rel)
    if (location.is_absolute() or ".." in location.parts or "\\" in target or
            location.as_posix() != target or location.suffix not in {".txt",".json"} or
            source.parts[:4] != ("docs", "capability", "answer", "cases") or
            location.parts[:3] != ("logs", "capability", "answer")):
        return False
    path = PROJECT_ROOT / location
    try:
        if any(p.is_symlink() for p in (path, *path.parents)):
            return False
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if location.suffix == ".json" and not isinstance(_strict_json(text),(dict,list)):
            return False
        return (hashlib.sha256(raw).hexdigest() == record["sha256"] and
                ("bytes" not in record or record["bytes"] == len(raw)) and all(count == len(text) for count in counts))
    except (OSError, ValueError, TypeError):
        return False


def _range_reader_binding(record, rel):
    """An inclusive line-range reader joins the whole original and exact span."""
    fields = {"reader","path","whole_text_sha256","lines_1based_inclusive","span_sha256",
              "chars_read","completed_utc","scope","disposition"}
    if not isinstance(record,dict) or set(record) != fields or rel is None:
        return False
    bounds = record["lines_1based_inclusive"]
    if (not all(isinstance(record[k],str) and record[k] for k in
                ("reader","path","whole_text_sha256","span_sha256","scope","disposition")) or
            not SHA256.fullmatch(record["whole_text_sha256"]) or not SHA256.fullmatch(record["span_sha256"]) or
            _completed_timestamp(record["completed_utc"]) is None or
            not re.match(r"entire selected line range\b",record["scope"],re.I) or
            type(record["chars_read"]) is not int or record["chars_read"] <= 0 or
            not isinstance(bounds,list) or len(bounds) != 2 or not all(type(n) is int for n in bounds) or
            not 1 <= bounds[0] <= bounds[1]):
        return False
    target = record["path"]
    location = Path(target)
    if (location.is_absolute() or ".." in location.parts or "\\" in target or location.as_posix() != target or
            location.suffix != ".txt" or Path(rel).parts[:4] != ("docs","capability","answer","cases") or
            location.parts[:3] != ("logs","capability","answer")):
        return False
    source = PROJECT_ROOT / location
    try:
        if any(p.is_symlink() for p in (source,*source.parents)):
            return False
        raw = source.read_bytes()
        lines = raw.decode("utf-8").splitlines(keepends=True)
        span = "".join(lines[bounds[0]-1:bounds[1]])
        return (bounds[1] <= len(lines) and hashlib.sha256(raw).hexdigest() == record["whole_text_sha256"] and
                len(span) == record["chars_read"] and hashlib.sha256(span.encode()).hexdigest() == record["span_sha256"])
    except (OSError,ValueError):
        return False


def _retained_artifact_bytes(reference, cache, suffix):
    """Read a normalized retained artifact with its existing exact digest."""
    if not isinstance(reference,dict) or set(reference) not in ({"path","sha256"},{"path","sha256","bytes"}):
        return None
    target,digest=reference["path"],reference["sha256"]
    if (not isinstance(target,str) or not isinstance(digest,str) or not SHA256.fullmatch(digest) or
            "bytes" in reference and (type(reference["bytes"]) is not int or reference["bytes"] < 0)):
        return None
    location=Path(target)
    if (location.is_absolute() or ".." in location.parts or "\\" in target or location.as_posix()!=target or
            location.suffix != suffix or location.parts[:3] != ("logs","capability","answer")):
        return None
    source=PROJECT_ROOT/location
    if any(p.is_symlink() for p in (source,*source.parents)):
        return None
    key=("raw",target,digest,reference.get("bytes"))
    if key not in cache:
        try:
            raw=source.read_bytes()
            cache[key]=raw if hashlib.sha256(raw).hexdigest()==digest and ("bytes" not in reference or len(raw)==reference["bytes"]) else None
        except OSError:
            cache[key]=None
    return cache[key]


def _official_page_ledger_actor(record, cache):
    """The declared reader of exact retained page text and its original PDF."""
    fields={"artifact","source_file","pdf_source","pdf_page_numbers_one_based","wholepage_text_sha256",
            "whole_char_count","readchars","complete_extracted_page_text_read","actual_reader_canonical_native_identity",
            "disposition","pdf_whole_document_read_claimed"}
    if not isinstance(record,dict) or set(record)!=fields:
        return False
    pages=record["pdf_page_numbers_one_based"]
    if (not _native_task_name(record["actual_reader_canonical_native_identity"]) or
            not all(isinstance(record[k],str) and record[k] for k in ("artifact","disposition")) or
            not isinstance(record["wholepage_text_sha256"],str) or not SHA256.fullmatch(record["wholepage_text_sha256"]) or
            record["complete_extracted_page_text_read"] is not True or record["pdf_whole_document_read_claimed"] is not False or
            not isinstance(pages,list) or not pages or not all(type(p) is int and p>0 for p in pages) or pages!=sorted(set(pages)) or
            not all(type(record[k]) is int and record[k]>0 for k in ("whole_char_count","readchars")) or
            not all(isinstance(record[k],dict) and set(record[k])=={"path","sha256","bytes"} for k in ("source_file","pdf_source"))):
        return False
    text=_retained_artifact_bytes(record["source_file"],cache,".txt")
    pdf=_retained_artifact_bytes(record["pdf_source"],cache,".pdf")
    try:
        return (text is not None and pdf is not None and hashlib.sha256(text).hexdigest()==record["wholepage_text_sha256"] and
                len(text.decode("utf-8"))==record["whole_char_count"]==record["readchars"])
    except UnicodeError:
        return False


def _source_page_reader_actor(record,document,rel,cache):
    """Join one quoted web page to the existing pinned native source receipt."""
    fields={"spec_id","locator","verbatim","status","source_url","artifact","retrieved_at","retrieved_at_basis",
            "pdf_sha256","page_text_sha256","page_text_chars","source_execution_identity","source_receipt"}
    pin=document.get("native_clean_blind_derivation") if isinstance(document,dict) else None
    if (not isinstance(record,dict) or set(record)!=fields or not isinstance(pin,dict) or
            set(pin)!={"path","sha256","full_record"} or record["source_receipt"]!=pin["path"] or
            not all(isinstance(record[k],str) and record[k] for k in fields-{"page_text_chars"}) or
            not _native_task_name(record["source_execution_identity"]) or record["status"]!="confirmed_official_pdf_page" or
            _completed_timestamp(record["retrieved_at"]) is None or type(record["page_text_chars"]) is not int or
            record["page_text_chars"]<=0 or len(record["verbatim"])!=record["page_text_chars"] or
            not all(SHA256.fullmatch(record[k]) for k in ("pdf_sha256","page_text_sha256")) or
            hashlib.sha256(record["verbatim"].encode()).hexdigest()!=record["page_text_sha256"]):
        return False
    bound=_bound_record({"path":pin["path"],"sha256":pin["sha256"],"json_pointer":""},rel,cache)
    if not bound:
        return False
    source=bound[2]
    source_fields={"schema","execution_identity","identity_basis","completion_state","created_at_utc","question_path",
        "question_sha256","source_only","forbidden_derivation_or_answer_inputs_opened","fresh_embedding_search_executed_by_this_agent",
        "fresh_graph_query_executed_by_this_agent","whole_body_chunk_count","whole_body_character_count","source_ledger",
        "official_documents","derivation_path","derivation_sha256","consumed_chunks_path","consumed_chunks_sha256",
        "review_pass_claimed","models_or_packages_or_database_writes","main_verdict","open_scope"}
    if (not isinstance(source,dict) or set(source)!=source_fields or
            source["schema"]!="independent_blind_derivation_receipt_v1" or source["source_only"] is not True or
            source["completion_state"]!="independent_full_response_written" or
            source["execution_identity"]!=record["source_execution_identity"] or source["created_at_utc"]!=record["retrieved_at"] or
            json.dumps(source,ensure_ascii=False,allow_nan=False)!=json.dumps(pin["full_record"],ensure_ascii=False,allow_nan=False) or
            not isinstance(source["official_documents"],list)):
        return False
    matches=0
    doc_fields={"source_ref","path","identity","pdf_sha256","total_pdf_pages","whole_pdf_read","read_pages"}
    page_fields={"pdf_page_1based","printed_page","whole_page_text_read","characters","utf8_sha256","disposition"}
    for doc in source["official_documents"]:
        if (not isinstance(doc,dict) or set(doc)!=doc_fields or doc["pdf_sha256"]!=record["pdf_sha256"] or
                type(doc["total_pdf_pages"]) is not int or doc["total_pdf_pages"]<=0 or doc["whole_pdf_read"] is not False or
                not isinstance(doc["read_pages"],list)):
            continue
        if _retained_artifact_bytes({"path":doc["path"],"sha256":doc["pdf_sha256"]},cache,".pdf") is None:
            continue
        for page in doc["read_pages"]:
            if (isinstance(page,dict) and set(page)==page_fields and page["whole_page_text_read"] is True and
                    type(page["pdf_page_1based"]) is int and 1<=page["pdf_page_1based"]<=doc["total_pdf_pages"] and
                    type(page["characters"]) is int and page["characters"]==record["page_text_chars"] and
                    page["utf8_sha256"]==record["page_text_sha256"]):
                matches+=1
    return matches==1


def _typed_actor(record: dict, key: str, ancestry=(), rel=None) -> bool:
    """Classify body-consumption/review actors; arbitrary hashes grant no role."""
    if not _actor_field(key) or any(w in key.split("_") for w in ("file", "filepath", "directory")):
        return False
    if key.endswith("_path"):
        return False  # Ambiguous filesystem fields need a separately proved identity frame.
    cid = any(isinstance(record.get(k), str) and bool(record[k]) for k in ("chunkId", "cid", "CID", "chunk_id"))
    keyed_body = (len(ancestry) >= 2 and ancestry[-2] == "chunks_body_hashes" and
                  bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", ancestry[-1])) and
                  set(record) == {"whole_body_sha256", "read_chars", "actual_reader"})
    body = (_body_binding(record) or keyed_body and
            any(isinstance(record.get(k), str) and SHA256.fullmatch(record[k]) for k in
                ("body_sha256", "whole_body_sha256", "wholebody_sha256", "body_utf8_sha256")) and
            any(type(record.get(k)) is int and record[k] >= 0 for k in
                ("char_len", "chars", "body_chars", "body_utf8_bytes", "read_chars", "readchars", "body_characters", "body_char_len", "unicode_character_length")))
    compact_body = (set(record) == {"chunkId", "reader", "sha256", "read_chars"} and cid and
                    isinstance(record.get("sha256"), str) and SHA256.fullmatch(record["sha256"]) and
                    type(record.get("read_chars")) is int and record["read_chars"] >= 0)
    if body or compact_body or key == "reader" and (_page_reader_binding(record, rel) or _range_reader_binding(record,rel)):
        return True
    schema = next((record[k] for k in ("schema", "artifact_kind", "role") if isinstance(record.get(k), str)), "")
    if (re.search(r"consumption|derivation|source.scope.adjudication", schema, re.I) and
            any(isinstance(record.get(k), list) and bool(record[k]) and all(_body_binding(row) for row in record[k])
                for k in ("source_consumption_ledger", "source_ledger", "body_ledger", "body_consumption", "body_consumption_ledger"))):
        return True
    if key in {"read_by", "reader"} or "reader" in key.split("_"):
        return bool(body)
    role_values = [record.get(k) for k in ("role", "actual_role", "review_kind", "review_type", "record_kind", "schema",
                                           "execution", "receipt_type", "artifact_type", "record_type", "kind", "receipt_kind", "mode")]
    if rel is not None:
        role_values += [bound[2] for value in role_values if isinstance(value, dict)
                        and (bound := _bound_record(value, rel, {}))]
    native_role = ("native" in key.split("_") or
                   any(isinstance(value, str) and re.search(
                       r"native|blind|review|refutation|adversarial|derivation|검토|에이전트", value, re.I) for value in role_values))
    return bool(native_role and _response_bound(record, rel))


def _native_actor(value, key, record, ancestry, rel=None) -> bool:
    return (_native_task_name(value) is not None and
            not any(_PATH_CONTEXT.search(k) or set(k.lower().split("_")) & _PLANNED_EXECUTION_WORDS for k in ancestry) and
            _typed_actor(record, key, ancestry, rel))


def _body_coordinates(record):
    """The exact whole-body identity, digest and character count in a receipt."""
    if not isinstance(record, dict):
        return None
    groups = (("chunkId", "cid", "CID", "chunk_id"),
              ("body_sha256", "whole_body_sha256", "wholebody_sha256", "body_utf8_sha256", "text_utf8_sha256", "text_sha256", "sha256"),
              ("char_len", "chars", "body_chars", "read_chars", "chars_read", "readchars", "body_characters", "body_char_len", "body_unicode_chars", "unicode_character_length", "characters", "whole_char_count"))
    values = [[record[k] for k in group if k in record] for group in groups]
    if (not all(values) or not all(isinstance(v,str) and v for v in values[0]) or
            not all(isinstance(v,str) and SHA256.fullmatch(v) for v in values[1]) or
            not all(type(v) is int and v > 0 for v in values[2]) or
            any(any(v != group[0] for v in group) for group in values)):
        return None
    return tuple(group[0] for group in values)


def _read_receipt_actor(record, body, rel):
    """A nested reader declaration tied to its existing source-body bytes."""
    if (not isinstance(record,dict) or not isinstance(body,dict) or rel is None or
            body.get("read_receipt") is not record or body.get("complete_returned_body_read") is not True or
            not (coordinates := _body_coordinates(body)) or
            not _native_task_name(record.get("canonical_native_agent_execution_identity")) or
            _completed_timestamp(record.get("completed_at")) is None):
        return None
    actor = _native_task_name(record["canonical_native_agent_execution_identity"])
    if set(record) == {"artifact","canonical_native_agent_execution_identity","completed_at","attestation_field","scope"}:
        if (record["attestation_field"] != "source_consumption_ledger" or not isinstance(record["scope"],str) or
                not record["scope"] or not isinstance(record["artifact"],dict)):
            return None
        bound = _bound_record(record["artifact"],rel,{})
        original = bound[2] if bound else None
        if (not isinstance(original,dict) or original.get("canonical_native_agent_execution_identity") != actor or
                original.get("completed_at") != record["completed_at"] or
                not isinstance(original.get("source_consumption_ledger"),list)):
            return None
        if any(_body_coordinates(row) == coordinates and row.get("complete_body_read") is True
               for row in original["source_consumption_ledger"] if isinstance(row,dict)):
            return actor
        return None
    fields = {"canonical_native_agent_execution_identity","completed_at","source_file","source_array_index",
              "raw_http_receipt_file","raw_http_receipt_line_1based","consumption_method"}
    if (set(record) != fields or type(record["source_array_index"]) is not int or record["source_array_index"] < 0 or
            type(record["raw_http_receipt_line_1based"]) is not int or record["raw_http_receipt_line_1based"] <= 0 or
            not isinstance(record["consumption_method"],str) or not record["consumption_method"]):
        return None
    paths = []
    for key in ("source_file","raw_http_receipt_file"):
        value = record[key]
        location = Path(value) if isinstance(value,str) else None
        if (location is None or location.is_absolute() or ".." in location.parts or "\\" in value or
                location.as_posix() != value or location.parts[:3] != ("logs","capability","answer")):
            return None
        path = PROJECT_ROOT / location
        if any(p.is_symlink() for p in (path,*path.parents)):
            return None
        paths.append(path)
    try:
        rows = _strict_json(paths[0].read_text("utf-8"))
        if not isinstance(rows,list) or record["source_array_index"] >= len(rows):
            return None
        source = rows[record["source_array_index"]]
        if not isinstance(source,dict) or not isinstance(source.get("text"),str):
            return None
        source_coordinates = (source.get("chunkId"),hashlib.sha256(source["text"].encode()).hexdigest(),len(source["text"]))
        if source_coordinates != coordinates:
            return None
        with paths[1].open(encoding="utf-8") as stream:
            for line_number,line in enumerate(stream,1):
                if line_number == record["raw_http_receipt_line_1based"]:
                    observed = _strict_json(line)
                    response = observed.get("response") if isinstance(observed,dict) else None
                    result = response.get("result") if isinstance(response,dict) else None
                    points = result.get("points") if isinstance(result,dict) else None
                    if isinstance(points,list):
                        for point in points:
                            payload = point.get("payload") if isinstance(point,dict) else None
                            if isinstance(payload,dict) and isinstance(payload.get("text"),str) and (
                                    payload.get("chunkId"),hashlib.sha256(payload["text"].encode()).hexdigest(),len(payload["text"])) == coordinates:
                                return actor
                    return None
        return None
    except (OSError, ValueError, UnicodeError):
        return None


def _sidecar_body_coordinates(rel):
    """Map validated raw body coordinates to their actual UTF-8 byte lengths."""
    location = Path(rel)
    if location.parts[:4] != ("docs","capability","answer","cases"):
        return {}
    path = PROJECT_ROOT / location.with_name("retrieval_log_bodies.jsonl")
    try:
        if any(p.is_symlink() for p in (path,*path.parents)):
            return {}
        result = {}
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = _strict_json(line)
                if (not isinstance(row,dict) or not isinstance(row.get("verbatim"),str) or
                        row.get("normalization") != "none"):
                    return {}
                coordinates = _body_coordinates(row)
                if (not coordinates or hashlib.sha256(row["verbatim"].encode()).hexdigest() != coordinates[1] or
                        len(row["verbatim"]) != coordinates[2]):
                    return {}
                result[coordinates] = len(row["verbatim"].encode())
        return result
    except (OSError,ValueError,UnicodeError):
        return {}


def _json_strings(text: str, document, *, keys=False):
    """Map parsed strings to exact spans; keys require an explicit record caller."""
    tokens = iter(re.finditer(r'"(?:[^"\\]|\\.)*"', text))
    def walk(value, path=(), records=()):
        if isinstance(value, dict):
            for key, child in value.items():
                token = next(tokens)
                if json.loads(token.group()) != key:
                    raise ValueError("JSON token order")
                if keys:
                    yield path + (key,), records + (value,), key, token.span()
                yield from walk(child, path + (key,), records + (value,))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                yield from walk(child, path + (index,), records + (value,))
        elif isinstance(value, str):
            token = next(tokens)
            if json.loads(token.group()) != value:
                raise ValueError("JSON value order")
            yield path, records, value, token.span()
    yield from walk(document)


def _retrieval_observation_frame(document,rel):
    """Verify the writer's answer/body bindings before using its record slots.

    This is an observation-container check, not an execution or research score.
    Unknown command/configuration fields receive no role from this frame.
    """
    if (not isinstance(document,dict) or type(document.get("schema_version")) is not int or
            document["schema_version"] != 2 or rel is None or Path(rel).name != "retrieval_log.json" or
            Path(rel).parts[:4] != ("docs","capability","answer","cases")):
        return False
    provenance,reads = document.get("provenance"),document.get("full_chunk_reads")
    if not isinstance(provenance,dict) or not isinstance(reads,dict):
        return False
    if (not isinstance(provenance.get("generated_by"),str) or not re.fullmatch(
            r"board_write_retrieval_log\.py \d+\.\d+\.\d+",provenance["generated_by"]) or
            _completed_timestamp(provenance.get("generated_at")) is None or
            _completed_timestamp(provenance.get("answer_sealed_at")) is None or
            _completed_timestamp(provenance["generated_at"])>_completed_timestamp(provenance["answer_sealed_at"]) or
            provenance.get("answer_hash_normalization") != "none (raw file bytes)" or
            provenance.get("answer_ref") != "01_spectra_answer.md" or
            set(reads) != {"note","bodies_ref","bodies_sha256","n_records","n_bodies","n_missing","records"} or
            not isinstance(reads["note"],str) or not isinstance(reads["records"],list) or
            not all(type(reads[k]) is int and reads[k]>=0 for k in ("n_records","n_bodies","n_missing")) or
            reads["n_bodies"] <= 0 or reads["n_records"] != len(reads["records"]) or
            reads["n_records"] != reads["n_bodies"]+reads["n_missing"]):
        return False
    answer = _captured_artifact_bytes(str(Path(rel).with_name(provenance["answer_ref"])),
                                     provenance.get("answer_sha256"),None,rel)
    name = reads["bodies_ref"]
    if not isinstance(name,str) or Path(name).name != name or name != "retrieval_log_bodies.jsonl":
        return False
    raw = _captured_artifact_bytes(str(Path(rel).with_name(name)),reads["bodies_sha256"],None,rel)
    if answer is None or raw is None:
        return False
    try:
        bodies = [_strict_json(line) for line in raw.decode().splitlines() if line.strip()]
        captured,listed,missing = Counter(),Counter(),0
        for row in bodies:
            if (not isinstance(row,dict) or set(row)!={"chunkId","collection","char_len","sha256","normalization","verbatim"} or
                    not all(isinstance(row[k],str) and row[k] for k in ("chunkId","collection","verbatim")) or
                    row["normalization"]!="none" or type(row["char_len"]) is not int or row["char_len"]!=len(row["verbatim"]) or
                    not isinstance(row["sha256"],str) or hashlib.sha256(row["verbatim"].encode()).hexdigest()!=row["sha256"]):
                return False
            captured[row["chunkId"],row["collection"],row["char_len"]]+=1
        for row in reads["records"]:
            if (not isinstance(row,dict) or set(row)!={"chunkId","collection","char_len","preserved"} or
                    not all(isinstance(row[k],str) and row[k] for k in ("chunkId","collection")) or
                    type(row["char_len"]) is not int or type(row["preserved"]) is not bool):
                return False
            if row["preserved"] and row["char_len"]>0:
                listed[row["chunkId"],row["collection"],row["char_len"]]+=1
            elif not row["preserved"] and row["char_len"]==0:
                missing+=1
            else:
                return False
        return len(bodies)==reads["n_bodies"] and missing==reads["n_missing"] and captured==listed
    except (ValueError,UnicodeError):
        return False


def _native_attribution_tokens(value):
    """Lexical author/reader declarations; these do not authenticate a person.

    Return the identifier alone. Commands, code and neighboring filenames do
    not acquire an identifier role from an attribution elsewhere in the text.
    """
    fence=None
    offset=0
    for line in value.splitlines(keepends=True):
        marker=re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$",line.rstrip("\r\n"))
        if marker:
            if fence:
                if marker[1][0]==fence[0] and len(marker[1])>=fence[1] and not marker[2].strip():
                    fence=None
            else:
                fence=(marker[1][0],len(marker[1]))
        elif not fence and not re.match(r"(?: {4}|\t|\s*>|\s*<)",line):
            for match in NATIVE_TASK.finditer(line):
                actor=match[0]
                before=line[:match.start()].rstrip(" `*")
                after=line[match.end():].lstrip(" `*")
                # A complete name, not the prefix of a filesystem operand.
                if match.end()<len(line) and line[match.end()] in "/._-":
                    continue
                if re.match(r"(?:를|을)?\s*(?:실행|열어|열기|삭제|복사)|(?:run|execute|open|delete|copy)\b",after,re.I):
                    continue
                if (after.startswith(("/","\\")) or re.search(r"^(?:is|serves? as|is used as|represents?|denotes?)\b[^.!?]*"
                        r"\b(?:directory|folder|filesystem|file\s*path|input path|output path)\b|"
                        r"^(?:은|는|을|를|이|가)?\s*(?:디렉토리|폴더|파일(?: 경로)?|경로)",after,re.I)):
                    continue
                header=re.search(r"(?:^|[.;]\s+)\s*(?:[-*]\s+)?(?:(?:actual|native|canonical|independent)\s+){0,3}"
                    r"(?:execution identity|task identity|reviewer(?: canonical)?(?: identity)?|reader|observer|검토자 실제 식별자)\s*:\s*"
                    r"(?:actual native execution\s*)?$",before,re.I)
                prose=re.search(r"(?:실제\s+(?:별도\s+)?native\s+(?:reviewer는|agent)|실제 검토자는 이 세션의 별도 native agent|"
                    r"(?:derivation|adjudication)\s+by\s+native\s+agent|"
                    r"full reads by the actual native child|"
                    r"(?:^|[.;]\s+)Executed by|Completed at "+_NATIVE_COMPLETED_AT+r" by|"
                    r"^Native collaboration agent|^native /root with separate native|"
                    r"^Actual fresh native reviewer spawned fork_turns=none as|"
                    r"^actual fresh fork_none|^Actual separate existing native agent|"
                    r"^Parent successfully dispatched existing|^Source-only decision agent|"
                    r"^Actual clean derivation by|confirmed by)\s*$",before,re.I)
                if header or prose:
                    yield offset+match.start(),offset+match.end()
        offset+=len(line)


def _encoded_native_spans(text,span,value,selected):
    """Map selected decoded identifier positions to the literal JSON token."""
    start,end=span
    literal=text[start:end]
    for match in NATIVE_TASK.finditer(literal):
        try:
            position=len(_strict_json(literal[:match.start()]+'"'))
        except ValueError:
            continue
        if (position,position+len(match[0])) in selected:
            yield start+match.start(),start+match.end()


def _collaboration_actor_slot(record,key):
    """Typed native transport observations, selecting an actor address only."""
    fields=set(record)
    if key=="recovery" and fields=={"event","recovery"}:
        return isinstance(record["event"],str) and re.search(r"followup_task.*not found",record["event"],re.I)
    if key=="remedy" and fields=={"at_phase","operation","actual_error","remedy"}:
        return (isinstance(record["operation"],str) and record["operation"].startswith("collaboration.followup_task") and
                isinstance(record["actual_error"],str) and "not found" in record["actual_error"])
    if key=="fallback" and fields=={"attempted_at_utc","interface","requested_task_name","requested_fork_turns",
                                     "actual_result","created_reviewer_identity","fallback"}:
        return (_completed_timestamp(record["attempted_at_utc"]) is not None and record["interface"]=="collaboration.spawn_agent" and
                record["requested_fork_turns"]=="none" and record["created_reviewer_identity"] is None and
                isinstance(record["actual_result"],str) and "thread limit reached" in record["actual_result"])
    if key=="actual_fallback" and fields=={"recorded_utc","source_only_delegation_attempts","actual_fallback"}:
        attempts=record["source_only_delegation_attempts"]
        return (_completed_timestamp(record["recorded_utc"]) is not None and isinstance(attempts,list) and attempts and
                all(isinstance(row,dict) and isinstance(row.get("tool"),str) and row["tool"] in
                    {"collaboration.followup_task","collaboration.spawn_agent"} and
                    isinstance(row.get("actual_error"),str) and row["actual_error"] and
                    row.keys()<={"tool","target","task_name","fork_turns","actual_error"} for row in attempts))
    if key=="target" and fields=={"recorded_at_utc","actual_failed_tool","target","actual_error","stage",
            "case_question_was_not_delivered_by_failed_call","review_or_PASS_claimed_from_preparation","actual_replacement_tool",
            "replacement_native_identity","replacement_fork_turns","replacement_started_real_governance_and_question_raw_source_task"}:
        return (_completed_timestamp(record["recorded_at_utc"]) is not None and record["actual_failed_tool"]=="collaboration.followup_task" and
                isinstance(record["actual_error"],str) and "not found" in record["actual_error"])
    if key=="actual_operation" and fields=={"at","actual_operation","actual_response","effect"}:
        return (_completed_timestamp(record["at"]) is not None and isinstance(record["actual_response"],str) and
                "not found" in record["actual_response"] and isinstance(record[key],str) and
                re.fullmatch(r"collaboration\.(?:followup_task|send_message) "+NATIVE_TASK.pattern,record[key]))
    if key=="next_action" and fields=={"at","actual_execution","classification","reason","response_sha256","no_overwrite_rename","next_action"}:
        return (_completed_timestamp(record["at"]) is not None and _native_task_name(record["actual_execution"]) and
                isinstance(record["response_sha256"],str) and SHA256.fullmatch(record["response_sha256"]))
    return False


def _identity_slots(text: str, document, rel=None):
    result = []
    bundles = {}
    parsed_reviews = {}
    sidecar_bodies = None
    page_artifacts = {}
    frame = _retrieval_observation_frame(document,rel)
    for path, records, value, span in _json_strings(text, document):
        if not path or not isinstance(path[-1], str) or not records or not isinstance(records[-1], dict):
            continue
        ancestry = [_context_key(k) for k in path[:-1] if isinstance(k, str)]
        if any(set(k.lower().split("_")) & (_PLANNED_EXECUTION_WORDS | {"live","active"}) or
               _EXECUTION_CONTEXT.search(k) for k in ancestry):
            continue
        if any("current" in key.split("_") for key in ancestry):
            # "Current review" is still an observed past response when its
            # exact output bytes are bound. It grants no role to live config.
            row=records[-1]
            if (frame and path[-1]=="full_response" and set(row)=={"path","sha256","bytes","full_response"} and
                    _captured_artifact_bytes(row["path"],row["sha256"],row["bytes"],rel)==value.encode()):
                tokens=set(_native_attribution_tokens(value))
                result.extend((text[a:b],(a,b)) for a,b in _encoded_native_spans(text,span,value,tokens))
            if (frame and path[-1]=="reader" and _native_task_name(value) and row.get("read") is True and
                    (coordinates:=_body_coordinates(row))):
                if sidecar_bodies is None:
                    sidecar_bodies=_sidecar_body_coordinates(rel)
                if coordinates in sidecar_bodies:
                    result.append((value,span))
            continue
        if not any(_PATH_CONTEXT.search(k) for k in ancestry):
            # In a verified writer frame, an actor slot is a declared name.
            # Authentication of the actor's reading/execution remains separate.
            clear_actor=(_actor_field(path[-1]) and not _PATH_CONTEXT.search(_context_key(path[-1])) and
                         not _EXECUTION_CONTEXT.search(_context_key(path[-1])))
            native_address=(path[-1]=="task_path" and len(path)>=2 and isinstance(path[-2],str) and
                {"native","identity"}<=set(_context_key(path[-2]).split("_")) and
                set(records[-1])=={"task_path","authority","role","model_identity"} and
                all(isinstance(v,str) and v for v in records[-1].values()) and
                re.search(r"native (?:NEW_TASK|collaboration).*collaboration\.list_agents",records[-1]["authority"]))
            if frame and (clear_actor or native_address) and _native_task_name(value):
                result.append((value,span))
                continue
            response_slot=(path[-1] in _RESPONSE_FIELDS or path[-1].endswith("_full_response") or
                           path[-1]=="preserved_full_domain_response")
            captured_markdown=(len(path)==2 and path[0]=="consolidated_execution_context" and
                               re.fullmatch(r"[A-Za-z0-9_.-]+\.md",path[-1]))
            actor_note=clear_actor
            communication=_collaboration_actor_slot(records[-1],path[-1])
            exposure=(path[-1]=="message_text" and set(records[-1]) in
                      ({"sender","delivery_timestamp_utc","message_text","effect"},
                       {"sender","delivery_timestamp_utc","delivery_timestamp_status","message_text","effect"}) and
                      records[-1].get("sender")=="/root" and records[-1].get("delivery_timestamp_utc") is None and
                      any(isinstance(row,dict) and row.get("status")=="source_based_collaborator_response_complete" and
                          _native_task_name(row.get("canonical_native_execution_identity")) and isinstance(row.get("response"),str) and
                          _captured_artifact_bytes(row.get("response_path"),row.get("response_sha256"),None,rel)==row["response"].encode()
                          for row in records[:-1]))
            cleanup=(path[-1]=="scope" and set(records[-1])=={"started_at","execution_identity","scope","files_before_deletion","already_absent",
                       "in_memory_embedding_adapter","planned_removed_paths","deletion_status","finished_at","actually_removed_paths"} and
                       _completed_timestamp(records[-1]["started_at"]) is not None and _completed_timestamp(records[-1]["finished_at"]) is not None and
                       _completed_timestamp(records[-1]["started_at"])<=_completed_timestamp(records[-1]["finished_at"]))
            if frame and (response_slot or captured_markdown or actor_note or communication or exposure or cleanup):
                tokens=set(_native_attribution_tokens(value))
                if communication and _native_task_name(value):
                    tokens.add((value.index("/root/"),value.index("/root/")+len(_native_task_name(value))))
                if communication and path[-1]=="actual_operation":
                    tokens.update((m.start(),m.end()) for m in NATIVE_TASK.finditer(value))
                result.extend((text[a:b],(a,b)) for a,b in _encoded_native_spans(text,span,value,tokens))
            if (path[-1]=="actual_reader_canonical_native_identity" and len(path)==4 and
                    path[:2] in {("period320_official_page_consumption","source_consumption_ledger"),
                                 ("period320_source_derivation_final_receipt","official_page_consumption_ledger")} and type(path[-2]) is int and
                    _official_page_ledger_actor(records[-1],page_artifacts) or
                    path[-1]=="source_execution_identity" and len(path)==3 and path[0]=="web_verification" and type(path[1]) is int and
                    _source_page_reader_actor(records[-1],document,rel,page_artifacts)):
                result.append((value,span))
                continue
            if (path[-1] == "consumption_actor" and _native_task_name(value) and
                    records[-1].get("fully_consumed") is True and
                    (coordinates := _body_coordinates(records[-1]))):
                if sidecar_bodies is None:
                    sidecar_bodies = _sidecar_body_coordinates(rel)
                if (coordinates in sidecar_bodies and type(records[-1].get("body_utf8_bytes")) is int and
                        records[-1]["body_utf8_bytes"] == sidecar_bodies[coordinates]):
                    result.append((value,span))
                    continue
            if (path[-1] == "full_body_read_method" and records[-1].get("full_body_read") is True and
                    (coordinates := _body_coordinates(records[-1])) and
                    (method := re.fullmatch(r"Entire text printed in an untruncated tool result and consumed by (.+)", value)) and
                    _native_task_name(method[1])):
                if sidecar_bodies is None:
                    sidecar_bodies = _sidecar_body_coordinates(rel)
                if coordinates in sidecar_bodies:
                    result.append((method[1],span))
                    continue
            if (path[-1] == "canonical_native_agent_execution_identity" and len(records) >= 2 and
                    isinstance(records[-2],dict) and _read_receipt_actor(records[-1],records[-2],rel)):
                result.append((value,span))
                continue
        if _native_task_name(value) is None or not _actor_field(path[-1]):
            continue
        parsed_bound = False
        if not any(_PATH_CONTEXT.search(k) for k in ancestry):
            for record in records:
                if not isinstance(record, dict):
                    continue
                if id(record) not in parsed_reviews:
                    parsed_reviews[id(record)] = _parsed_review_actor(record, rel)
                parsed = parsed_reviews[id(record)]
                if parsed:
                    payload, actor = parsed
                    parsed_bound |= value == actor and (
                        records[-1] is record and path[-1] == "executor" or
                        records[-1] is payload and path[-1] == "agent")
        structured_bound = any(isinstance(record, dict) and any(
            payload is records[-1] for payload in _structured_responses(record)) for record in records[:-1])
        bundled = False
        if rel is not None and not any(_PATH_CONTEXT.search(k) for k in ancestry):
            for record in records[:-1]:
                if (not isinstance(record, dict) or set(record) not in
                        ({"receipts", "responses"}, {"receipts", "full_responses"})):
                    continue
                if id(record) not in bundles:
                    bundles[id(record)] = list(_bundled_review_names(record, rel))
                bundled |= any(receipt is records[-1] and value in names
                               for receipt, names in bundles[id(record)])
        if (_native_actor(value, path[-1], records[-1], ancestry, rel) or
                structured_bound and not any(_PATH_CONTEXT.search(k) for k in ancestry) and
                value in _bound_identity_names(records[-1], response_payload=True) and _actor_field(path[-1]) or bundled or parsed_bound):
            result.append((value, span))
    return result


def _bundled_review_names(record, rel):
    """Join declared review actors to their exact retained response artifact.

    The closed receipts/responses frame is a role declaration. Matching original
    bytes bind its two sides; this does not prove the declared review occurred.
    """
    if (set(record) not in ({"receipts", "responses"}, {"receipts", "full_responses"}) or
            not isinstance(record["receipts"], list) or not record["receipts"] or
            not all(isinstance(row, dict) for row in record["receipts"])):
        return
    response_rows = record.get("responses", record.get("full_responses"))
    if not isinstance(response_rows, list) or not response_rows:
        return
    responses = []
    for response in response_rows:
        if not isinstance(response, dict) or set(response) != {"path", "bytes", "sha256", "full_response"}:
            continue
        target, digest, size, text = (response[k] for k in ("path", "sha256", "bytes", "full_response"))
        if not (isinstance(target, str) and isinstance(digest, str) and SHA256.fullmatch(digest) and
                type(size) is int and isinstance(text, str) and text):
            continue
        location = Path(target)
        source_parts = Path(rel).parts
        if (location.is_absolute() or ".." in location.parts or "\\" in target or
                target != location.as_posix() or len(source_parts) < 3 or
                location.parts[:3] != ("logs",) + source_parts[1:3]):
            continue
        path = PROJECT_ROOT / location
        if any(p.is_symlink() for p in (path, *path.parents)):
            continue
        raw = text.encode("utf-8")
        try:
            if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest or path.read_bytes() != raw:
                continue
        except OSError:
            continue
        responses.append({k: response[k] for k in ("path", "bytes", "sha256")})
    cache = {}
    for stored in record["receipts"]:
        receipt = stored
        if set(stored) == {"binding", "record"}:
            binding = stored["binding"]
            if not isinstance(binding, dict) or set(binding) != {"path", "bytes", "sha256"}:
                continue
            original = _bound_record(binding, rel, cache)
            if not original or not _same_json(stored["record"], original[2]):
                continue
            receipt = stored["record"]
            if not isinstance(receipt, dict):
                continue
        refs = list(receipt.get("own_artifacts", ())) if isinstance(receipt.get("own_artifacts"), list) else []
        if isinstance(receipt.get("artifacts"), list):
            refs.extend(receipt["artifacts"])
        if isinstance(receipt.get("full_response"), dict):
            refs.append(receipt["full_response"])
        bindings = receipt.get("bindings")
        if isinstance(bindings, dict):
            refs.extend(value for key, value in bindings.items() if re.fullmatch(r"(?:v\d+_)?full_response", key))
        if any(isinstance(ref, dict) and set(ref) == {"path", "bytes", "sha256"} and
               type(ref["bytes"]) is int and ref == response for ref in refs for response in responses):
            names = _bound_identity_names(receipt, response_payload=True)
            if names:
                yield receipt, names
                descriptor = receipt.get("native_identity")
                if isinstance(descriptor, dict) and descriptor.get("task_name") in names:
                    yield descriptor, {descriptor["task_name"]}


def _bound_record(reference: dict, rel: str, cache: dict):
    """Resolve one relative canonical JSON pointer with its exact byte bindings."""
    if set(reference) == {"path", "sha256", "bytes"}:
        reference = {**reference, "json_pointer": ""}
    if not {"path", "sha256", "json_pointer"} <= reference.keys():
        return None
    if set(reference) - {"path", "sha256", "json_pointer", "utf8_sha256", "utf8_bytes", "value_encoding",
                         "original_utf8_sha256", "original_utf8_bytes", "before_synthesis", "bytes"}:
        return None
    target, digest, pointer = (reference[k] for k in ("path", "sha256", "json_pointer"))
    if not (isinstance(target, str) and isinstance(digest, str) and SHA256.fullmatch(digest)
            and isinstance(pointer, str) and (pointer == "" or pointer.startswith("/"))):
        return None
    location = Path(target)
    source_parts = Path(rel).parts
    if (location.is_absolute() or ".." in location.parts or "\\" in target or
            target != location.as_posix() or len(source_parts) < 3 or
            location.parts[:3] != ("logs",) + source_parts[1:3] or location.suffix != ".json"):
        return None
    path = PROJECT_ROOT / location
    if any(p.is_symlink() for p in (path, *path.parents) if p != PROJECT_ROOT.parent):
        return None
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            return None
        if "bytes" in reference and (type(reference["bytes"]) is not int or reference["bytes"] != len(raw)):
            return None
        document = cache.get((target, digest))
        if document is None:
            document = _strict_json(raw.decode("utf-8"))
            cache[target, digest] = document
        raw_encoding = reference.get("value_encoding")
        if raw_encoding is not None and (raw_encoding != "raw_utf8" or pointer != ""):
            return None
        value = raw.decode("utf-8") if raw_encoding == "raw_utf8" else document
        keys = []
        for piece in pointer.split("/")[1:] if pointer else ():
            if re.search(r"~(?![01])", piece):
                return None
            key = piece.replace("~1", "/").replace("~0", "~")
            keys.append(key)
            if isinstance(value, dict):
                value = value[key]
            elif isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", key):
                value = value[int(key)]
            else:
                return None
        if raw_encoding is not None or "utf8_sha256" in reference or "utf8_bytes" in reference:
            if not isinstance(value, str):
                return None
            content = value.encode("utf-8")
            if (reference.get("utf8_sha256") != hashlib.sha256(content).hexdigest() or
                    type(reference.get("utf8_bytes")) is not int or reference["utf8_bytes"] != len(content)):
                return None
        if "original_utf8_sha256" in reference or "original_utf8_bytes" in reference:
            # A preserved original JSON wrapper binds the inner bytes as well as
            # its canonical containing file. These metadata grant no actor role.
            if not isinstance(value, dict) or not isinstance(value.get("content_utf8"), str):
                return None
            content = value["content_utf8"].encode("utf-8")
            if (reference.get("original_utf8_sha256") != hashlib.sha256(content).hexdigest() or
                    type(reference.get("original_utf8_bytes")) is not int or
                    reference["original_utf8_bytes"] != len(content)):
                return None
        if "before_synthesis" in reference and type(reference["before_synthesis"]) is not bool:
            return None
        return document, keys, value
    except (OSError, ValueError, KeyError, IndexError, TypeError, UnicodeError, RecursionError):
        return None



def _summary_actor(record):
    """The attributed name in a byte-bound historical summary, not execution auth.

    These cores describe review attribution. Unknown sibling values receive no
    classification, and local unbound JSON never acquires this historical role.
    """
    if not isinstance(record, dict):
        return None
    reviewer = record.get("reviewer")
    if isinstance(reviewer, str) and NATIVE_TASK.fullmatch(reviewer):
        mode, outcome = record.get("mode"), record.get("outcome")
        blind = (isinstance(mode, str) and "blind" in mode.lower() and "read-only" in mode.lower() and
                 (isinstance(outcome, str) or isinstance(record.get("actual_outcome"), (str, list, dict))))
        checked = (outcome in {"PASS", "FAIL"} if isinstance(outcome, str) else False) and (
            isinstance(record.get("observed_hashes"), dict) and bool(record["observed_hashes"]) or
            isinstance(record.get("observed_primary_sha256"), str) and SHA256.fullmatch(record["observed_primary_sha256"]))
        replaced = (isinstance(record.get("actual_result"), str) and
                    all(isinstance(record.get(k), str) and SHA256.fullmatch(record[k])
                        for k in ("reviewed_primary_sha256", "reviewed_trail_sha256")))
        if blind or checked or replaced:
            return "reviewer", reviewer
    identity = record.get("identity")
    match = re.fullmatch(r"native(?: collaboration)? (.+)", identity) if isinstance(identity, str) else None
    if match and NATIVE_TASK.fullmatch(match[1]) and isinstance(record.get("result"), str) and record["result"]:
        completed = any(type(record.get(k)) is bool for k in ("completed", "completed_v1"))
        received = isinstance(record.get("received_at"), str) and re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", record["received_at"])
        if completed or received:
            return "identity", match[1]
    return None


def _bound_summary_records(value, basename):
    """Read summaries only from an already hash-bound canonical selection."""
    if isinstance(value, str):
        try:
            value = _strict_json(value)
        except (ValueError, TypeError):
            return
    if isinstance(value, dict):
        if _summary_actor(value):
            yield basename, value
        wrapper = {"recorded_path", "sha256", "byte_len", "content_utf8", "format"}
        if set(value) == wrapper and isinstance(value["content_utf8"], str):
            body = value["content_utf8"].encode()
            if (type(value["byte_len"]) is int and len(body) == value["byte_len"] and
                    hashlib.sha256(body).hexdigest() == value["sha256"] and
                    isinstance(value["recorded_path"], str) and isinstance(value["format"], str) and
                    "json" in value["format"].lower()):
                yield from _bound_summary_records(value["content_utf8"], Path(value["recorded_path"]).name)
        for key, child in value.items():
            if not _PATH_CONTEXT.search(key) and isinstance(child, (dict, list)):
                yield from _bound_summary_records(child, basename)
    elif isinstance(value, list):
        for child in value:
            yield from _bound_summary_records(child, basename)


def _same_json(left, right):
    return json.dumps(left, sort_keys=True, ensure_ascii=False, separators=(",", ":")) == json.dumps(
        right, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _bound_role_names(value, keys):
    """Explicit historical actor-role declarations, without execution claims."""
    if (keys and keys[-1] == "agent_roles" and isinstance(value, dict) and
            set(value) == {"writer", "official_retrieval_helper", "blind", "adversarial"} and
            all(isinstance(name, str) and (name == "/root" or NATIVE_TASK.fullmatch(name))
                for name in value.values())):
        return {name for name in value.values() if NATIVE_TASK.fullmatch(name)}
    return set()


def _bound_identity_names(record, *, response_payload=False):
    """Names declared in a source-bound review's closed identity descriptor."""
    if not isinstance(record, dict):
        return set()
    # A preserved result-delivery payload names its sender explicitly. This
    # closed transport shape classifies that declaration, not execution truth.
    required = {"canonical_agent_id", "initial_prompt", "followup_messages", "full_response", "transport_receipt"}
    transport = record.get("transport_receipt")
    if (required <= record.keys() <= required | {"source_scope", "source_hashes"} and
            isinstance(record.get("canonical_agent_id"), str) and NATIVE_TASK.fullmatch(record["canonical_agent_id"]) and
            all(isinstance(record[k], str) and record[k] for k in ("initial_prompt", "full_response")) and
            isinstance(record["followup_messages"], list) and all(isinstance(v, str) for v in record["followup_messages"]) and
            isinstance(transport, dict) and set(transport) == {"transport", "received_at", "raw_request_utf8_sha256"} and
            isinstance(transport["transport"], str) and re.search(r"\bresult delivery\b", transport["transport"], re.I) and
            isinstance(transport["received_at"], str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", transport["received_at"]) and
            isinstance(transport["raw_request_utf8_sha256"], str) and SHA256.fullmatch(transport["raw_request_utf8_sha256"]) and
            ("source_scope" not in record or isinstance(record["source_scope"], str)) and
            ("source_hashes" not in record or isinstance(record["source_hashes"], dict) and all(
                isinstance(k, str) and isinstance(v, str) and SHA256.fullmatch(v) for k, v in record["source_hashes"].items()))):
        return {record["canonical_agent_id"]}
    kinds = [record.get(k) for k in ("schema", "schema_version", "kind", "receipt_kind", "artifact_type", "artifact_kind", "review_kind", "review_role", "role", "actual_role", "role_for_this_task")]
    if not any(isinstance(kind, str) and re.search(r"native|review|refutation|adversarial|derivation|consumption", kind, re.I) for kind in kinds):
        return set()
    def output_reference(value):
        return (isinstance(value, dict) and isinstance(value.get("path"), str) and value["path"] and
                isinstance(value.get("sha256"), str) and SHA256.fullmatch(value["sha256"]) and
                type(value.get("bytes")) is int and value["bytes"] >= 0)
    outputs = [record.get(k) for k in ("output", "response", "review_artifact")]
    if isinstance(record.get("output"), dict):
        outputs += list(record["output"].values())
    if (not response_payload and not any(isinstance(record.get(k), str) and bool(record[k]) for k in _RESPONSE_FIELDS)
            and not any(output_reference(value) for value in outputs)):
        return set()
    allowed = {"native_agent_name", "role", "parent_agent_name", "identity_source", "exact_backend_model_id", "native_uuid",
               "actual_agent_path", "actual_role", "system_identity", "exact_backend_model_identifier", "independent_model_api_call",
               "blind_eligible", "blind_result", "reason", "real_task_path", "parent_task_path", "native_review",
               "backend_model_id", "backend_model_id_note", "execution_interface", "canonical_task_path", "runtime_model",
               "canonical_task_identity", "parent_task_identity", "declared_agent_identity", "exact_runtime_model_id",
               "identity_limit", "canonical_identity", "runtime_model_reason", "canonical_task_name", "parent_task_name",
               "runtime", "reviewer_identity", "execution_dates_utc", "execution_dates_asia_seoul", "exact_start_timestamp",
               "start_timestamp_limitation", "receipt_written_at_utc", "work_directory", "tools_used",
               "external_network_calls_by_this_agent", "external_source_origin", "canonical_agent_name",
               "provider_run_id", "provider_model_id", "unavailable_fields_reason"}
    names = set()
    for key, value in record.items():
        if (_actor_field(key) and not key.endswith("_path") and
                not set(key.split("_")) & {"file", "filename", "filepath", "directory"} and
                isinstance(value, str) and NATIVE_TASK.fullmatch(value)):
            names.add(value)
    identity = record.get("native_identity")
    native_keys = {"task_name", "parent_task_name", "backend_model_id", "backend_model_id_reason", "mode",
                   "external_model_api_calls_by_this_agent", "new_db_queries_or_gpu_retrieval_pipeline_runs_by_this_agent"}
    if (isinstance(identity, dict) and set(identity) == native_keys and
            isinstance(identity["task_name"], str) and NATIVE_TASK.fullmatch(identity["task_name"]) and
            isinstance(identity["parent_task_name"], str) and
            (identity["parent_task_name"] == "/root" or NATIVE_TASK.fullmatch(identity["parent_task_name"])) and
            (identity["backend_model_id"] is None or isinstance(identity["backend_model_id"], str) and identity["backend_model_id"]) and
            all(isinstance(identity[k], str) and identity[k] for k in ("backend_model_id_reason", "mode")) and
            re.search(r"\bnative\b", identity["mode"], re.I) and
            all(type(identity[k]) is int and identity[k] >= 0 for k in
                ("external_model_api_calls_by_this_agent", "new_db_queries_or_gpu_retrieval_pipeline_runs_by_this_agent"))):
        names.add(identity["task_name"])
    for key in ("identity", "review_identity", "reviewer_identity", "reviewer", "actual_agent_identity", "execution_identity", "native_execution_identity"):
        identity = record.get(key)
        if not isinstance(identity, dict) or set(identity) - allowed:
            continue
        canonical_keys = {"canonical_task_path", "canonical_task_identity", "canonical_identity", "canonical_task_name", "canonical_agent_name"}
        if not any(isinstance(identity.get(k), str) and identity[k] for k in ("role", "actual_role")) and not canonical_keys & identity.keys():
            continue
        if not any(k in identity for k in ("identity_source", "system_identity", "execution_interface", "runtime_model", "exact_runtime_model_id", "runtime")):
            continue
        if any(not isinstance(v, (str, bool, type(None))) and not (
                field in {"execution_dates_utc", "execution_dates_asia_seoul", "tools_used"} and
                isinstance(v, list) and all(isinstance(item, str) for item in v)) for field, v in identity.items()):
            continue
        names.update(value for field, value in identity.items()
                     if field in {"native_agent_name", "actual_agent_path", "real_task_path"} | canonical_keys and
                     isinstance(value, str) and NATIVE_TASK.fullmatch(value))
    return names


def _receipt_context(document, rel):
    """Resolve compact pointers through a single explicit byte-bound root.

    This is an in-memory view of an existing receipt schema. It does not rewrite
    source JSON, and does not infer actor roles from pointer field names.
    """
    if not isinstance(document, dict):
        return document
    artifact = document.get("execution_receipts_artifact")
    if (not isinstance(artifact, dict) or
            set(artifact) != {"path", "sha256", "json_pointer", "reference_resolution"} or
            artifact.get("json_pointer") != "" or not isinstance(artifact.get("reference_resolution"), str)):
        return document
    anchor = {k: artifact[k] for k in ("path", "sha256", "json_pointer")}
    cache = {}
    if not _bound_record(anchor, rel, cache):
        return document
    def expand(value):
        if isinstance(value, dict):
            if "execution_receipt_pointer" in value:
                if set(value) - {"execution_receipt_pointer", "char_len", "utf8_sha256"}:
                    return value
                ref = {**anchor, "json_pointer": value["execution_receipt_pointer"]}
                bound = _bound_record(ref, rel, cache)
                if not bound:
                    return value
                if "char_len" in value or "utf8_sha256" in value:
                    content = bound[2]
                    if (not isinstance(content, str) or type(value.get("char_len")) is not int or
                            value["char_len"] != len(content) or
                            value.get("utf8_sha256") != hashlib.sha256(content.encode()).hexdigest()):
                        return value
                return ref
            return {k: expand(v) for k, v in value.items()}
        if isinstance(value, list):
            return [expand(v) for v in value]
        return value
    return expand(document)


def _retained_source_roles(document):
    """Role-only facts from exact retained catalog serializations.

    A named embedded artifact must match its original digest (and the freeze's
    byte count, when present). Only typed body-reader/closed catalog identity
    fields provide names. This classifies attribution, not actual consumption.
    Unregistered sibling artifacts and arbitrary prose never provide roles.
    """
    facts = {"counts": {}, "bodies": {}, "responses": {}, "labels": set()}
    if not isinstance(document, dict):
        return facts

    def retain(catalog):
        if not isinstance(catalog, dict):
            return
        rows = catalog.get("sources")
        count = catalog.get("body_count")
        if (catalog.get("source_only") is True and type(count) is int and count > 0 and
                type(catalog.get("full_body_consumption_count")) is int and
                catalog["full_body_consumption_count"] == count and
                isinstance(rows, list) and len(rows) == count and all(
                    isinstance(row, dict) and _body_binding(row) and
                    row.get("body_status") == "full_body_consumed" and
                    isinstance(row.get("full_body_reader"), str) and NATIVE_TASK.fullmatch(row["full_body_reader"]) and
                    isinstance(row.get("body_sha256"), str) and SHA256.fullmatch(row["body_sha256"]) and
                    isinstance(row.get("read_output_refs"), list) and bool(row["read_output_refs"]) and
                    all(isinstance(ref, str) and re.fullmatch(r"(?:exec_command:)?[A-Za-z0-9_-]+", ref) for ref in row["read_output_refs"]) and
                    all(type(row.get(k)) is int and row[k] > 0 for k in ("body_char_len", "body_utf8_bytes"))
                    for row in rows)):
            reader_counts = {}
            for row in rows:
                actor = row["full_body_reader"]
                reader_counts[actor] = reader_counts.get(actor, 0) + 1
                facts["bodies"].setdefault(actor, set()).add(
                    (row["body_sha256"], row["body_char_len"], row["body_utf8_bytes"], tuple(row["read_output_refs"])))
            for actor, count in reader_counts.items():
                facts["counts"].setdefault(actor, set()).add(count)
        identity, checks = catalog.get("agent_execution_identity"), catalog.get("checks")
        rows = catalog.get("records")
        if (catalog.get("schema") == "spectra-source-only-catalog-v1" and
                isinstance(identity, dict) and set(identity) == {"canonical_agent", "role", "primary_or_review_authored"} and
                isinstance(identity["canonical_agent"], str) and NATIVE_TASK.fullmatch(identity["canonical_agent"]) and
                isinstance(identity["role"], str) and re.fullmatch(
                    r"(?:Case\d+ )?retrieval and full-body consumption only", identity["role"]) and
                identity["primary_or_review_authored"] is False and isinstance(checks, dict) and
                type(checks.get("body_count")) is int and checks["body_count"] > 0 and
                isinstance(rows, list) and len(rows) == checks["body_count"] and all(
                    isinstance(row, dict) and _body_binding(row) and row.get("full_body_read") is True for row in rows)):
            facts["counts"].setdefault(identity["canonical_agent"], set()).add(checks["body_count"])

    context = document.get("consolidated_source_context")
    if isinstance(context, dict):
        for name, wrapper in context.items():
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.json", name) or
                    not isinstance(wrapper, dict) or set(wrapper) != {"sha256", "content", "original_serialization"}):
                continue
            serial = wrapper["original_serialization"]
            if (not isinstance(serial, dict) or set(serial) != {"encoding", "ensure_ascii", "indent", "trailing_newline", "raw_roundtrip_verified"} or
                    serial["encoding"] != "UTF-8" or type(serial["ensure_ascii"]) is not bool or
                    not (serial["indent"] is None or type(serial["indent"]) is int and serial["indent"] in (2, 4)) or
                    type(serial["trailing_newline"]) is not bool or serial["raw_roundtrip_verified"] is not True):
                continue
            raw = (json.dumps(wrapper["content"], ensure_ascii=serial["ensure_ascii"],
                              indent=serial["indent"], allow_nan=False) + ("\n" if serial["trailing_newline"] else "")).encode()
            if hashlib.sha256(raw).hexdigest() == wrapper["sha256"]:
                retain(wrapper["content"])

    context = document.get("consolidated_execution_context")
    if isinstance(context, dict):
        for freeze in context.values():
            if (not isinstance(freeze, dict) or set(freeze) != {"at", "canonical_agent", "body_count", "full_body_consumption_count",
                    "unaccounted_candidate_ids", "manifest", "only_confirmed_own_temporary_helpers", "images_created"} or
                    type(freeze["body_count"]) is not int or freeze["body_count"] <= 0 or
                    type(freeze["full_body_consumption_count"]) is not int or freeze["full_body_consumption_count"] != freeze["body_count"] or
                    freeze["unaccounted_candidate_ids"] != [] or not isinstance(freeze["manifest"], dict)):
                continue
            for name, pin in freeze["manifest"].items():
                if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.json", name) or
                        not isinstance(pin, dict) or set(pin) != {"sha256", "bytes"} or
                        type(pin["bytes"]) is not int or pin["bytes"] <= 0 or
                        not isinstance(pin["sha256"], str) or not SHA256.fullmatch(pin["sha256"])):
                    continue
                catalog = context.get(name)
                if (not isinstance(catalog, dict) or not isinstance(catalog.get("agent_execution_identity"), dict) or
                        catalog["agent_execution_identity"].get("canonical_agent") != freeze["canonical_agent"]):
                    continue
                if not isinstance(catalog.get("checks"), dict) or catalog["checks"].get("body_count") != freeze["body_count"]:
                    continue
                bound = False
                for indent in (None, 2, 4):
                    for ascii_only in (False, True):
                        raw = json.dumps(catalog, ensure_ascii=ascii_only, indent=indent, allow_nan=False).encode()
                        if any(len(raw + ending) == pin["bytes"] and hashlib.sha256(raw + ending).hexdigest() == pin["sha256"]
                               for ending in (b"", b"\n")):
                            bound = True
                if bound:
                    retain(catalog)
    return facts


def _raw_response_roles(record):
    """Read only the typed identity of a strict, exact retained response object."""
    raw, digest, payload = record.get("response_raw_utf8"), record.get("response_sha256"), record.get("full_response")
    if (not isinstance(raw, str) or not raw or not isinstance(digest, str) or not SHA256.fullmatch(digest) or
            hashlib.sha256(raw.encode()).hexdigest() != digest or not isinstance(payload, dict)):
        return set()
    try:
        original = _strict_json(raw)
        if not _same_json(original, payload):
            return set()
    except (ValueError, TypeError):
        return set()
    names = _bound_identity_names(original, response_payload=True)
    identity = original.get("execution_identity")
    fields = {"native_agent_name", "parent_agent_name", "runtime_kind", "model_identity", "external_cli_invoked",
              "external_cli_execution_id", "other_reviewer_verdict", "start_timestamp", "completed_utc"}
    if (original.get("schema") == "spectra.native_blind_source_derivation_receipt.v1" and
            isinstance(identity, dict) and set(identity) == fields and
            isinstance(identity["native_agent_name"], str) and NATIVE_TASK.fullmatch(identity["native_agent_name"]) and
            identity["parent_agent_name"] == "/root" and identity["runtime_kind"] == "native Codex collaboration agent" and
            all(isinstance(identity[k], str) and identity[k] for k in ("model_identity", "start_timestamp", "completed_utc")) and
            identity["external_cli_invoked"] is False and identity["external_cli_execution_id"] is None and
            identity["other_reviewer_verdict"] is None):
        names.add(identity["native_agent_name"])
    return names


def _receipt_actors(document, rel: str, *, quoted_records=None, actor_receipts=None) -> set[str]:
    """Actors in local typed records and exact bound canonical record selections."""
    document = _receipt_context(document, rel)
    facts = _retained_source_roles(document)
    actors = set(facts["counts"])
    if actor_receipts is not None:
        actor_receipts.update(facts)
    cache = {}
    visited = set()
    def walk(value, ancestry=(), bound_source=False):
        if any(set(k.lower().split("_")) & _PLANNED_EXECUTION_WORDS for k in ancestry):
            return
        if isinstance(value, dict):
            if not any(_PATH_CONTEXT.search(k) for k in ancestry):
                raw_names = _raw_response_roles(value)
                actors.update(raw_names)
                if actor_receipts is not None:
                    for name in raw_names:
                        actor_receipts["responses"].setdefault(name, set()).add(value["response_sha256"])
                actors.update(name for _receipt, names in _bundled_review_names(value, rel) for name in names)
                parsed = _parsed_review_actor(value, rel)
                if parsed:
                    actors.add(parsed[1])
            if bound_source and not any(_PATH_CONTEXT.search(k) for k in ancestry):
                actors.update(_bound_identity_names(value))
            if not any(_PATH_CONTEXT.search(k) for k in ancestry) and _response_bound(value, rel):
                # Preserve a typed local review's role when only its scalar
                # identity/response leaves have been moved to canonical storage.
                normalized = dict(value)
                for field in _RESPONSE_FIELDS | {"identity", "review_identity", "reviewer_identity", "reviewer", "actual_agent_identity", "execution_identity", "native_execution_identity"}:
                    child = value.get(field)
                    if isinstance(child, dict):
                        resolved = _bound_record(child, rel, cache)
                        if resolved:
                            normalized[field] = resolved[2]
                        else:
                            normalized[field] = {k: (bound[2] if isinstance(v, dict) and (bound := _bound_record(v, rel, cache)) else v)
                                                 for k, v in child.items()}
                actors.update(_bound_identity_names(normalized))
            consumption = value.get("consumption")
            if (not any(_PATH_CONTEXT.search(k) for k in ancestry) and isinstance(consumption, dict) and
                    set(consumption) == {"complete_full_retrieved_body_read", "read_by", "method"} and
                    consumption["complete_full_retrieved_body_read"] is True and
                    isinstance(consumption["method"], str) and consumption["method"] and
                    _native_actor(consumption.get("read_by"), "read_by", value, ancestry, rel)):
                actors.add(consumption["read_by"])
            for key, child in value.items():
                if _native_actor(child, key, value, ancestry, rel):
                    actors.add(_native_task_name(child))
                if isinstance(child, dict) and not any(_PATH_CONTEXT.search(k) for k in ancestry):
                    resolved_actor = _bound_record(child, rel, cache)
                    if resolved_actor and _native_actor(resolved_actor[2], key, value, ancestry, rel):
                        actors.add(_native_task_name(resolved_actor[2]))
                if isinstance(child, (dict, list)):
                    if (not any(_PATH_CONTEXT.search(k) for k in ancestry) and
                            any(child is payload for payload in _structured_responses(value))):
                        actors.update(_bound_identity_names(child, response_payload=True))
                    walk(child, ancestry + (key,), bound_source)
            whole_json = set(value) == {"path", "sha256", "bytes"}
            identity = tuple(value.get(k, "" if whole_json and k == "json_pointer" else None)
                             for k in ("path", "sha256", "json_pointer"))
            safe = not any(_PATH_CONTEXT.search(k) for k in ancestry)
            bound = None
            if safe and all(isinstance(v, str) for v in identity) and identity not in visited:
                visited.add(identity)
                bound = _bound_record(value, rel, cache)
            if bound:
                original, keys, selected = bound
                historical_safe = not any(_PATH_CONTEXT.search(key) for key in keys)
                if historical_safe:
                    role_names = _bound_role_names(selected, keys)
                    actors.update(role_names)
                    if actor_receipts is not None:
                        actor_receipts["labels"].update(role_names)
                    actors.update(_bound_identity_names(selected))
                historical = list(_bound_summary_records(selected, Path(value["path"]).name)) if historical_safe else []
                if historical_safe and isinstance(selected, str) and keys:
                    summary_parent = original
                    for key in keys[:-1]:
                        summary_parent = summary_parent[int(key)] if isinstance(summary_parent, list) else summary_parent[key]
                    if _summary_actor(summary_parent):
                        historical.append((Path(value["path"]).name, summary_parent))
                for source_name, summary in historical:
                    actors.add(_summary_actor(summary)[1])
                    if quoted_records is not None and not any(name == source_name and _same_json(summary, prior)
                                                              for name, prior in quoted_records):
                        quoted_records.append((source_name, summary))
                # A selected identity string needs the actual original field context.
                if isinstance(selected, str) and keys:
                    parent = original
                    for key in keys[:-1]:
                        parent = parent[int(key)] if isinstance(parent, list) else parent[key]
                    if isinstance(parent, dict) and _native_actor(selected, keys[-1], parent, keys[:-1], rel):
                        actors.add(selected)
                elif isinstance(selected, (dict, list)):
                    walk(selected, tuple(keys), True)
        elif isinstance(value, list):
            for child in value:
                walk(child, ancestry, bound_source)
    walk(document)
    return actors


def _author_attribution_spans(text):
    """The author slot immediately following an H1 is an attribution, not a path.

    Preserve the declared identity without certifying who authored or read the
    document. A later mention, code block or instruction is not this metadata
    slot. Only the backticked canonical name acquires the identifier role.
    """
    offset = 0
    heading = False
    for line in text.splitlines(keepends=True):
        if not line.strip():
            offset += len(line)
            continue
        if not heading:
            if not re.fullmatch(r"# [^\r\n]+[\r\n]*",line):
                return []
            heading = True
        else:
            match = re.match(r"작성 주체: `(" + NATIVE_TASK.pattern + r")`(?=\.(?:\s|$)|\s*$)",line)
            return [(offset + match.start(1),offset + match.end(1))] if match else []
        offset += len(line)
    return []


def identifier_spans(rel: str, text: str) -> list[tuple[int, int]]:
    """Classify exact actor spans, keeping source text and counted exceptions intact."""
    try:
        source = PROJECT_ROOT / rel
        if source.is_absolute() and any(p.is_symlink() for p in (source, *source.parents)):
            return []
        if Path(rel).suffix == ".json":
            document = _strict_json(text)
            return [span for _value, span in _identity_slots(text, document, rel)]
        if Path(rel).suffix != ".md":
            return []
        author_spans = _author_attribution_spans(text)
        ledger = PROJECT_ROOT / Path(rel).with_name("retrieval_log.json")
        if any(p.is_symlink() for p in (ledger, *ledger.parents)) or not ledger.is_file():
            return author_spans
        document = _strict_json(ledger.read_text("utf-8"))
        quoted_records = []
        actor_receipts = {}
        actors = _receipt_actors(document, rel, quoted_records=quoted_records, actor_receipts=actor_receipts)
        spans = list(author_spans)
        offset = 0
        fence = None
        html_literals = []
        html_comment = False
        blockquote = False
        actor_columns = set()
        lines = text.splitlines(keepends=True)
        code_spans = list(re.finditer(r"(?<![\\`])(`+)(?!`)(.*?)(?<!`)\1(?!`)", text, re.S))
        for line_index, line in enumerate(lines):
            fence_line = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
            in_fence = fence is not None
            if fence is not None:
                if (fence_line and fence_line[1][0] == fence[0] and
                        len(fence_line[1]) >= fence[1] and not fence_line[2].strip()):
                    fence = None
            elif fence_line and not html_literals and not html_comment:
                fence = (fence_line[1][0], len(fence_line[1]))
                in_fence = True
            literal_html = bool(html_literals or html_comment)
            tags = () if in_fence else re.finditer(r"<!--|-->|</?(?:pre|code|blockquote|script|style|textarea)\b(?:[^>]*>|[^>]*$)", line, re.I)
            for tag in tags:
                literal_html = True
                token = tag[0].lower()
                if token == "<!--":
                    html_comment = True
                elif token == "-->":
                    html_comment = False
                elif not html_comment:
                    name = re.match(r"</?(\w+)", token)[1]
                    if token.startswith("</"):
                        if token.endswith(">") and name in html_literals:
                            html_literals.remove(name)
                    elif not token.endswith("/>"):
                        html_literals.append(name)
            # Preserve the usual actor-only single-backtick markup, but never
            # treat a sentence inside a quotation or larger code span as prose.
            quoted_spans = list(re.finditer(r'(["\'])(?:\\.|(?!\1).)*\1|“[^”]*”|‘[^’]*’', line))
            if not line.strip():
                blockquote = False
            elif re.match(r"\s*>", line):
                blockquote = True
            if not line.lstrip().startswith("|"):
                actor_columns = set()
            separators = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
            cells = [line[a + 1:b].strip() for a, b in zip(separators, separators[1:])]
            separator_cells = []
            if line_index + 1 < len(lines):
                next_bars = [m.start() for m in re.finditer(r"(?<!\\)\|", lines[line_index + 1])]
                separator_cells = [lines[line_index + 1][a + 1:b].strip() for a, b in zip(next_bars, next_bars[1:])]
            if (cells and len(separator_cells) == len(cells) and
                    all(re.fullmatch(r":?-{3,}:?", cell) for cell in separator_cells)):
                actor_columns = set()
                if any("sha256" in c.lower().replace(" ", "") for c in cells):
                    actor_columns = {i for i, cell in enumerate(cells)
                                     if (_actor_field(cell.lower().replace(" ", "_").strip("`")) or
                                         cell.lower().strip() == "actual read/acquisition basis")}
            if not in_fence and not re.match(r"(?: {4}|\t)", line):
                quote = re.match(r"\s*-\s+([A-Za-z0-9_.-]+\.json):\s+", line)
                if quote:
                    fragment = line[quote.end():].rstrip("\r\n")
                    try:
                        decoded = _strict_json(fragment)
                        pinned = [record for name, record in quoted_records
                                  if name == quote[1] and _same_json(record, decoded)]
                        if pinned:
                            actor_key, actor_value = _summary_actor(decoded)
                            for path, _records, value, (a, b) in _json_strings(fragment, decoded):
                                if path == (actor_key,) and value in {actor_value, "native " + actor_value, "native collaboration " + actor_value}:
                                    start = fragment[a:b].find(actor_value)
                                    if start >= 0:
                                        spans.append((offset + quote.end() + a + start, offset + quote.end() + a + start + len(actor_value)))
                    except (ValueError, TypeError, StopIteration):
                        pass
                for match in ABS_RE.finditer(line):
                    value = match.group()
                    candidates = [actor for actor in actors if value.startswith(actor) and re.fullmatch(
                        _NATIVE_PROSE_SUFFIX, value[len(actor):])]
                    if candidates:
                        value = max(candidates, key=len)
                    before = line[:match.start()].rstrip(" `*")
                    # A role announcement is a closed sentence prefix, not any prose
                    # whose final word happens to be "native" or "reader".
                    actor_context = re.search(
                        r"(?:^|[.!?|]\s+)(?:the\s+)?"
                        r"(?:(?:actual|separate|additional|initial|independent|contextual|source-only|fresh-only|read-only|completed)\s+){0,4}"
                        r"(?:native(?: task| execution| reader| blind derivation| identity| agent| strict blind agent)?|reviewer|reader|worker|"
                        r"source consumer|source ledger by)\s*$|"
                        r"(?:^|[.!?]\s+)Blind reviewer is actual native agent\s*$|"
                        r"(?:^|[.!?]\s+)Supplemental independent source-only derivation:\s*actual native\s*$|"
                        r"(?:^|[.!?]\s+)(?:Blind derivation|Source cross-check):\s*actual native\s*$|"
                        r"(?:^|[.!?]\s+)(?:Clean blind는 실제 native|별도 실제 native)\s*$|"
                        r"(?:^|[.!?]\s+)(?:독립 blind는 실제 native|독립 exact-primary refutation은 실제 별도)\s*$|"
                        r"(?:^|[.!?]\s+)(?:(?:독립 blind는 실제|Exact-primary refutation은 실제 별도)\s+fresh fork_none native|"
                        r"Actual freshfork_none native|최종 실제 별도 native)\s*$|"
                        r"(?:^|[.!?;]\s+)clean native\s*$|"
                        r"(?:^|,\s+)(?:실제 새 fork_none)\s*$|"
                        r"(?:^|[.!?]\s+)(?:Observer:|Executed by|Completed at \d{4}-\d{2}-\d{2}T[0-9:.+Z-]+ by)\s*$|"
                        r"(?:^|[.!?]\s+)(?:독립 blind 실행:|Separate refutation은)\s*$|"
                        r"(?:^|[.!?]\s+)(?:실제\s+)?(?:별도 실행|독립 blind 실행|동일 reviewer|reviewer|native(?: identity| 실행)?)\s*$|"
                        r"(?:^|[|;]\s*)(?:actual\s+)?full-body read \d+/\d+ by\s*$",
                        before, re.IGNORECASE)
                    after = line[match.start() + len(value):].lstrip(" `")
                    role_predicate = (not after.strip(".,:;!? \r\n") or bool(re.match(
                        _NATIVE_TIMESTAMP_SUBJECT + r"(?:[.!?]|\s|$)", after)) or bool(re.match(
                        r"(?:completed|executed|performed|reopened|used|saw|read|reviewed|confirmed|verified|received|derived|reused|rejected|returned|found|precede)\b|"
                        r"was\s+(?:completed|executed|performed)\b|;\s*(?:completed(?: at)?\s+\d{4}-\d{2}-\d{2}T|question-only intake,)"
                        r"|,\s*full response(?=\s|와|[.,:;]|$)"
                        r"|"
                        r",\s*(?:with|reused|completed|executed|fork_turns=none)\b|"
                        r",\s*완료 \d{4}-\d{2}-\d{2}T[0-9:.+Z-]+이며 source-only 입력으로 수행했습니다|"
                        r"subsequently derived from question/raw sources only before this primary\b|"
                        r",\s*(?:question/source-only,\s*completed before primary synthesis|independently read)\b|"
                        r"is\s+NOT blind eligible\b|[.!?]\s|"
                        r"(?:가|이|은|는|을|를|의|도|와|과|로|으로|에게|에서|이며|이고)(?:\s|[.,:!?]|[^A-Za-z0-9_/])", after, re.IGNORECASE)))
                    if re.search(r"(?:^|[|;]\s*)(?:actual\s+)?full-body read \d+/\d+ by\s*$", before, re.I):
                        role_predicate = role_predicate or after.startswith(";")
                    body_table_actor = bool(cells and re.search(r";\s*reader\s*$", before, re.I) and
                                            re.match(r";\s*(?:current(?:_child)?_native_full_body_read|exact_body_hash_binding_to_completed_prior_native_full_read)\s*(?:\||$)", after) and
                                            re.search(r"[0-9a-f]{64}\s*/\s*\d+\s+chars\b", line))
                    body_bullet_actor = bool(re.search(r";\s*actualreader\s*$", before, re.I) and after.startswith(";") and
                                             re.match(r"\s*-\s+\S+/\S+:\s+SHA256 [0-9a-f]{64},\s*\d+chars;", line))
                    declared_identity = bool(
                        (re.search(r"(?:^|[.!?]\s+)Required clean derivation identity is\s*$", before, re.I) and
                         re.match(r"\*\*,\s*supported by (?:the )?native execution record\b", after, re.I)) or
                        (re.search(r"(?:^|[.!?]\s+)Source checker identity\s*$", before, re.I) and
                         re.match(r"and this trail author are separate roles\b", after, re.I)) or
                        (re.search(r"(?:^|[.!?]\s+)The separate\s*$", before, re.I) and
                         re.match(r"\*\*\s+artifact is an? (?:exposed )?source-based collaborator\b", after, re.I)) or
                        (re.search(r"\bclean blind는\s*$", before, re.I) and re.match(r"이며(?:\s|[.,])", after)))
                    completion_subject = bool(
                        (re.search(r"(?:^|[.!?]\s+)실제\s*$", before) and
                         re.match(r"(?:은|는|이|가)\s*(?:최종)?\d+\s*전체(?:[\d,]+자를\s*(?:읽|다시 열)|와\s+공식[0-9.\s및]+전체[\d,]+자를\s*다시 열)", after)) or
                        (re.search(r"\band\s+the\s+completed separate native blind derivation\s*$", before, re.I) and
                         re.match(r"precede primary synthesis\b", after)) or
                        (re.search(r"(?:^|[.!?]\s+)실제 별도\s*$", before) and
                         re.match(r"의\s+[A-Za-z0-9_.-]+(?:·json)?\s+완료 후 primary synthesis", after)) or
                        (re.search(r"(?:^|[.!?]\s+)Catalog\d+개의 추가 본문은\s*$", before) and
                         re.match(r"가 actual fetch\d+/\d+ 후[\d,]+chars 전부 읽었다", after)) or
                        (re.search(r"(?:^|[.!?]\s+)(?:새\s+)?GPU 의미검색과 전체 원문 회수 후\s*$", before) and
                         re.match(r"가 질문과 새 원문으로 별도 유도를 마쳤고(?:,|\s)", after)))
                    # The actor is the grammatical subject of a review/body-read
                    # receipt. A verb that uses the same token as a file stays live.
                    subject = re.search(r"(?:^\s*(?:\d+\.\s*)?|[,.:]\s+)`?$", line[:match.start()])
                    attributed_subject = bool(subject and re.match(
                        r"(?:의\s+(?:실제 blind 도출|독립 read-only artifact 검토)|"
                        r"(?:가|이|도)\s+(?:독립적으로\s*)?\d+(?:/\d+)?\s*(?:unique chunks|일치))", after))
                    # Closed role labels are allowed only for a name already bound
                    # to the paired ledger's canonical declaration/receipt.
                    role_label = (re.search(r"(?:^\s*>?\s*|[.]\s+)(?:작성자|독립 blind|독립 adversarial|Reader):\s*$", before)
                                  and re.match(r"^(?:$|[.;,](?:\s|$))", after))
                    identity_list = re.search(r"(?:^|[.!?]\s+)native 식별자는\s+", line[:match.start()])
                    if identity_list:
                        segment = line[identity_list.end():]
                        end = re.search(r"(?:이며|이다|입니다)(?:\s|[.])", segment)
                        declared = segment[:end.start()] if end else ""
                        names = re.findall("`(" + NATIVE_TASK.pattern + ")`", declared)
                        rest = re.sub("`" + NATIVE_TASK.pattern + "`", "", declared)
                        identity_list = bool(names and all(name in actors for name in names) and
                                             re.fullmatch(r"[\s,]*", rest) and match.start() < identity_list.end() + len(declared))
                    in_actor_column = any(
                        i in actor_columns and cells[i].strip("`") == value and
                        separators[i] < match.start() < separators[i + 1]
                        for i in range(len(cells)))
                    active_file_use = re.search(
                        r"\b(?:command|argv|cwd|filepath|filename)\s*[:=]|"
                        r"\b(?:open|write|read|load|save|store|create|delete|remove)\s+(?:\w+\s+){0,3}(?:file|path|directory|folder)\b|"
                        r"실행 명령|파일(?:을|에|로|에서)?\s*(?:열|쓰|저장)", before, re.IGNORECASE)
                    filesystem_predicate = re.search(
                        r"\b(?:is|serves? as|acts? as|used as|represents?|denotes?|means?)\b[^.!?]*"
                        r"\b(?:folder|directory|filesystem|file\s*path|destination|input path|output path)\b|"
                        r"\b(?:should|must|can|will|is to)\b[^.!?]*(?:\bpassed to\b|\bopen\s*\()|"
                        r"\bis where\s+(?:the\s+)?files?\s+(?:are\s+|is\s+)?(?:saved|stored|written|read|loaded)\b|"
                        r"^(?:은|는|을|를|의|이|가)?\s*(?:(?:입력|출력|작업)\s*)?(?:디렉토리|폴더|파일(?: 경로)?|경로|위치)(?:에|를|로|에서|이다)",
                        after, re.IGNORECASE)
                    catalog_subject = bool(
                        re.search(r"(?:^|[.!?;]\s+)(?:Sourceworker|native source reader|Agent)\s*$", before, re.I) and
                        (consumed := re.match(r"(?:consumed\s*(\d+)(?: identities)?|fully consumed all (\d+) bodies below)[.;]", after)) and
                        int(consumed[1] or consumed[2]) in actor_receipts["counts"].get(value, set()))
                    raw_response_subject = bool(
                        re.search(r"(?:^|[.!?]\s+)Clean\s*$", before) and
                        (response := re.match(r"response ([0-9a-f]{64}) was actually persisted\d{2}:\d{2}:\d{2}(?:\.\d+)?Z while primary/trail were absent\.", after)) and
                        response[1] in actor_receipts["responses"].get(value, set()))
                    blind_subject = bool(
                        re.search(r"(?:^|[.!?]\s+)실제 독립 도출\s*$", before) and
                        re.match(r"는 질문부터 시작해\d+개 본문을 읽고 답변을 만들었다\.", after) and
                        actor_receipts["responses"].get(value))
                    catalog_body = bool(
                        re.search(r"(?:^|[.!?]\s+)Reader\s*$", before) and
                        (body := re.match(r", output ((?:exec_command:)?[A-Za-z0-9_-]+(?:, (?:exec_command:)?[A-Za-z0-9_-]+)*)\. Exact SHA256 `([0-9a-f]{64})`; (\d+) characters / (\d+) UTF8 bytes; point `[^`]+`\.", after)) and
                        (body[2], int(body[3]), int(body[4]), tuple(body[1].split(", "))) in actor_receipts["bodies"].get(value, set()))
                    quoted = any(span.start() <= match.start() < span.end() for span in quoted_spans)
                    quoted |= any(span.start() <= offset + match.start() < span.end() and
                                  not (span[1] == "`" and span[2].strip() == value) for span in code_spans)
                    retained_subject = catalog_subject or raw_response_subject or blind_subject or catalog_body
                    # A quoted historical JSON field was classified separately
                    # above. Free prose in quotes/code never borrows actor roles.
                    # The closed canonical role-map label remains an explicit
                    # declaration, including its existing Markdown quote style.
                    prose = not quoted and not literal_html and (not blockquote or (
                        role_label and value in actor_receipts["labels"]))
                    if (value in actors and ((actor_context and role_predicate) or in_actor_column or body_table_actor or body_bullet_actor or declared_identity or completion_subject or attributed_subject or role_label or identity_list or retained_subject)
                            and prose and not active_file_use and not filesystem_predicate):
                        spans.append((offset + match.start(), offset + match.start() + len(value)))
            offset += len(line)
        return spans
    except (OSError, ValueError, TypeError, StopIteration, RecursionError):
        return []


def recorded_execution_spans(rel: str, text: str) -> list[tuple[int, int]]:
    """Literal locations in closed completed-process observations (§2.3).

    An unexecuted command, an active command ancestor, or an unknown field never
    inherits RECORD. The serialized values remain untouched. This classification
    reports a record role; it does not authenticate its declared execution.
    """
    location = Path(rel)
    if (location.parts[:4] != ("docs", "capability", "answer", "cases") or
            location.name != "retrieval_log.json"):
        return []
    source = PROJECT_ROOT / location
    if any(p.is_symlink() for p in (source, *source.parents)):
        return []
    try:
        document = _strict_json(text)
        declared = set()
        def walk(value, ancestry=()):
            if isinstance(value, dict):
                fields = set(value)
                extra = fields - COMPLETED_EXECUTION_RECORD_FIELDS
                argv = value.get("argv")
                if (not any(_PATH_CONTEXT.search(k) or set(k.lower().split("_")) & _PLANNED_EXECUTION_WORDS
                            for k in ancestry) and
                        COMPLETED_EXECUTION_RECORD_FIELDS <= fields and
                        extra <= {"stage", "answer_sha256", "completed_at", "log_input_sha256"} and
                        isinstance(argv, list) and argv and
                        all(isinstance(arg, str) for arg in argv) and argv[0] and
                        _completed_timestamp(value["executed_at"]) is not None and
                        type(value["returncode"]) is int and
                        all(isinstance(value[k], str) for k in ("stdout", "stderr")) and
                        ("stage" not in value or isinstance(value["stage"], str) and value["stage"]) and
                        ("answer_sha256" not in value or isinstance(value["answer_sha256"], str) and
                         SHA256.fullmatch(value["answer_sha256"])) and
                        ("log_input_sha256" not in value or isinstance(value["log_input_sha256"],str) and
                         SHA256.fullmatch(value["log_input_sha256"])) and
                        ("completed_at" not in value or _completed_timestamp(value["completed_at"]) is not None and
                         _completed_timestamp(value["executed_at"]) <= _completed_timestamp(value["completed_at"]))):
                    declared.add(id(value))
                for key, child in value.items():
                    if isinstance(child, (dict, list)):
                        walk(child, ancestry + (key,))
            elif isinstance(value, list):
                for child in value:
                    walk(child, ancestry)
        walk(document)
        spans = []
        for path, records, _value, span in _json_strings(text, document):
            if (path and path[-1] in {"stdout", "stderr"} and id(records[-1]) in declared or
                    len(path) >= 2 and path[-2] == "argv" and
                    len(records) >= 2 and id(records[-2]) in declared):
                spans.append(span)
        return spans
    except (OSError, ValueError, TypeError, StopIteration, RecursionError):
        return []


def _observed_artifact_path(value, rel):
    """Locate an original artifact by its unchanged repository suffix.

    A historical home prefix is retained as an observation, not used as a
    current host locator. The caller still has to check the actual byte hash.
    """
    if not isinstance(value,str) or not ABS_RE.fullmatch(value):
        return None
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or "\\" in value or path.as_posix() != value:
        return None
    candidates = []
    for index in range(2,len(path.parts)):
        suffix = path.parts[index:]
        if suffix[:4] == ("docs","capability","answer","cases"):
            if suffix[:-1] != Path(rel).parent.parts:
                continue
        elif suffix[:3] != ("logs","capability","answer"):
            continue
        candidates.append(PROJECT_ROOT.joinpath(*suffix))
    if len(candidates) != 1:
        return None
    source = candidates[0]
    return None if any(p.is_symlink() for p in (source,*source.parents)) else source


def _post_close_hash_paths(document, rel):
    """Closed, completed before/after observations bound to unchanged bytes."""
    row = document.get("post_close_verification_followup_write")
    response = document.get("post_close_read_only_verification")
    fields = {"canonical_native_task","authorized_scope","started_at","prior_read_only_response_preserved_unchanged",
              "writes_performed_in_this_followup","written_file","log_sha256_before_followup",
              "response_canonical_parsed_json_sha256","audit_record_policy","neutrality_rerun","neutrality_reason",
              "own_temporary_files_created","completed_at","actual_audit_returncodes",
              "unchanged_artifact_sha256_checks","final_log_hash_storage"}
    response_fields = {"receipt_kind","canonical_native_task","persisted_at","full_response",
                       "canonical_parsed_json_sha256","canonicalization","original_wire_byte_sha256_claimed"}
    if (not isinstance(row,dict) or set(row) != fields or not isinstance(response,dict) or set(response) != response_fields):
        return set()
    actor = row["canonical_native_task"]
    started, completed, persisted = (_completed_timestamp(v) for v in
        (row["started_at"],row["completed_at"],response["persisted_at"]))
    payload = response["full_response"]
    if (not isinstance(actor,str) or not NATIVE_TASK.fullmatch(actor) or actor != response["canonical_native_task"] or
            not isinstance(payload,dict) or payload.get("agent") != actor or
            started is None or completed is None or persisted is None or not persisted <= started <= completed or
            row["written_file"] != rel or row["prior_read_only_response_preserved_unchanged"] is not True or
            row["writes_performed_in_this_followup"] is not True or row["neutrality_rerun"] is not False or
            row["own_temporary_files_created"] != [] or response["original_wire_byte_sha256_claimed"] is not False or
            response["receipt_kind"] != "native collaboration response" or
            response["canonicalization"] != "UTF-8 json.dumps(full_response, ensure_ascii=False, sort_keys=True, separators=(comma,colon), allow_nan=False), no trailing newline" or
            not all(isinstance(row[k],str) and row[k] for k in
                    ("authorized_scope","audit_record_policy","neutrality_reason","final_log_hash_storage")) or
            not isinstance(row["actual_audit_returncodes"],list) or len(row["actual_audit_returncodes"]) != 2 or
            not all(type(code) is int for code in row["actual_audit_returncodes"]) or
            not all(isinstance(row[k],str) and SHA256.fullmatch(row[k]) for k in
                    ("log_sha256_before_followup","response_canonical_parsed_json_sha256"))):
        return set()
    canonical = json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
    if (hashlib.sha256(canonical).hexdigest() != row["response_canonical_parsed_json_sha256"] or
            response["canonical_parsed_json_sha256"] != row["response_canonical_parsed_json_sha256"]):
        return set()
    checks = row["unchanged_artifact_sha256_checks"]
    if (not isinstance(checks,dict) or set(checks) != {"count","before","after","mismatches"} or
            type(checks["count"]) is not int or checks["count"] <= 0 or
            not isinstance(checks["before"],dict) or len(checks["before"]) != checks["count"] or
            checks["before"] != checks["after"] or checks["mismatches"] != []):
        return set()
    for value,digest in checks["before"].items():
        source = _observed_artifact_path(value,rel)
        if (source is None or not isinstance(digest,str) or not SHA256.fullmatch(digest) or
                hashlib.sha256(source.read_bytes()).hexdigest() != digest):
            return set()
    return {("post_close_verification_followup_write","unchanged_artifact_sha256_checks",phase)
            for phase in ("before","after")}


def _frozen_original_paths(document):
    """Original inline artifacts pinned by an existing, closed source freeze."""
    context = document.get("consolidated_execution_context")
    if not isinstance(context,dict):
        return set()
    selected = set()
    fields = {"at","canonical_agent","body_count","full_body_consumption_count","unaccounted_candidate_ids",
              "manifest","only_confirmed_own_temporary_helpers","images_created"}
    for freeze in context.values():
        if (not isinstance(freeze,dict) or set(freeze) != fields or _completed_timestamp(freeze["at"]) is None or
                not isinstance(freeze["canonical_agent"],str) or not NATIVE_TASK.fullmatch(freeze["canonical_agent"]) or
                type(freeze["body_count"]) is not int or freeze["body_count"] <= 0 or
                type(freeze["full_body_consumption_count"]) is not int or
                freeze["full_body_consumption_count"] != freeze["body_count"] or freeze["unaccounted_candidate_ids"] != [] or
                not all(isinstance(freeze[k],list) and all(isinstance(v,str) for v in freeze[k])
                        for k in ("only_confirmed_own_temporary_helpers","images_created")) or
                not isinstance(freeze["manifest"],dict) or not freeze["manifest"]):
            continue
        for name,pin in freeze["manifest"].items():
            if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:json|md)",name) or
                    set(re.split(r"[^a-z]+",name.lower())) & _PLANNED_EXECUTION_WORDS or
                    not isinstance(pin,dict) or set(pin) != {"sha256","bytes"} or
                    not isinstance(pin["sha256"],str) or not SHA256.fullmatch(pin["sha256"]) or
                    type(pin["bytes"]) is not int or pin["bytes"] <= 0):
                continue
            value = context.get(name)
            candidates = []
            if name.endswith(".md") and isinstance(value,str):
                candidates.append(value.encode())
            elif name.endswith(".json") and isinstance(value,(dict,list)):
                for indent in (None,2,4):
                    for ascii_only in (False,True):
                        raw = json.dumps(value,indent=indent,ensure_ascii=ascii_only,allow_nan=False).encode()
                        candidates.extend(raw + ending for ending in (b"",b"\n"))
            if any(len(raw) == pin["bytes"] and hashlib.sha256(raw).hexdigest() == pin["sha256"] for raw in candidates):
                selected.add(("consolidated_execution_context",name))
    return selected


def _raw_review_paths(document):
    """Original response quotations in the maintained closed receipt shapes.

    The original UTF-8 digest gives only the stored quotation a RECORD role.
    A parsed sibling gets that role only when its types and key order agree;
    instructions, added metadata, and unbound copies remain ordinary input.
    """
    required = {"response_raw_utf8","response_sha256","full_response"}
    shapes = [required, required | {"role"}, required | {"scope"}, required | {"role","scope"},
              required | {"role","scope","required_changes"}, required | {"role","raw_serialization_recovery"},
              required | {"role","actual_first_failure_trace_message"},
              {"response_raw_utf8","response_sha256","execution_identity","counts","scope"}]
    selected = set()
    def walk(value,path=()):
        if isinstance(value,dict):
            ancestry = [key for key in path if isinstance(key,str)]
            active = any(_PATH_CONTEXT.search(key) or set(key.lower().split("_")) &
                         (_PLANNED_EXECUTION_WORDS | {"current","live"}) for key in ancestry)
            declared_position = (len(path) == 2 and path[0] == "independent_reviews" and type(path[1]) is int or
                len(path) == 1 and path[0] in {"operative_source_only_independent_check","post_close_prior_four_byte_verification"} or
                len(path) == 2 and path[0] == "consolidated_execution_context" and isinstance(path[1],str) and
                re.fullmatch(r"[A-Za-z0-9_.-]+\.json",path[1]))
            if declared_position and not active and set(value) in shapes:
                raw,digest = value["response_raw_utf8"],value["response_sha256"]
                valid = (isinstance(raw,str) and raw and isinstance(digest,str) and SHA256.fullmatch(digest) and
                         hashlib.sha256(raw.encode()).hexdigest() == digest and
                         ("full_response" not in value or isinstance(value["full_response"],dict)) and
                         ("role" not in value or isinstance(value["role"],str) and value["role"]) and
                         ("scope" not in value or isinstance(value["scope"],(str,dict)) and bool(value["scope"])) and
                         ("required_changes" not in value or isinstance(value["required_changes"],list)))
                recovery = value.get("raw_serialization_recovery")
                if valid and "raw_serialization_recovery" in value:
                    valid &= (isinstance(recovery,dict) and set(recovery) == {"at","method","reconstructed_raw_bytes",
                        "historical_response_sha256_exact_match","original_scratch_deletion_history_preserved"} and
                        _completed_timestamp(recovery["at"]) is not None and isinstance(recovery["method"],str) and bool(recovery["method"]) and
                        type(recovery["reconstructed_raw_bytes"]) is int and recovery["reconstructed_raw_bytes"] == len(raw.encode()) and
                        recovery["historical_response_sha256_exact_match"] is True and
                        recovery["original_scratch_deletion_history_preserved"] is True)
                trace = value.get("actual_first_failure_trace_message")
                if valid and "actual_first_failure_trace_message" in value:
                    valid &= (isinstance(trace,dict) and set(trace) == {"native_agent","message"} and
                              isinstance(trace["native_agent"],str) and NATIVE_TASK.fullmatch(trace["native_agent"]) and
                              isinstance(trace["message"],str) and bool(trace["message"]))
                if valid:
                    try:
                        original = _strict_json(raw)
                        if not isinstance(original,dict) or not original:
                            raise ValueError("response must be an object")
                        selected.add(path + ("response_raw_utf8",))
                        if "full_response" in value:
                            if (isinstance(value["full_response"],dict) and
                                    json.dumps(original,ensure_ascii=False,allow_nan=False) ==
                                    json.dumps(value["full_response"],ensure_ascii=False,allow_nan=False)):
                                selected.add(path + ("full_response",))
                        elif all(isinstance(value[k],dict) and json.dumps(value[k],ensure_ascii=False,allow_nan=False) ==
                                 json.dumps(original.get(k),ensure_ascii=False,allow_nan=False) for k in ("execution_identity","counts")):
                            # These two exact copies are observations from the
                            # same byte-bound original, never arbitrary peers.
                            selected.update(path + (k,) for k in ("execution_identity","counts"))
                    except (ValueError,TypeError):
                        pass
            for key,child in value.items():
                if isinstance(child,(dict,list)):
                    walk(child,path + (key,))
        elif isinstance(value,list):
            for index,child in enumerate(value):
                walk(child,path + (index,))
    walk(document)
    return selected


def _retained_response_paths(document,rel):
    """Existing review/failure quotations whose full text equals retained bytes."""
    selected = set()
    def walk(value,path=()):
        if isinstance(value,dict):
            ancestry = [key for key in path if isinstance(key,str)]
            declared = bool(path and isinstance(path[0],str) and re.search(
                r"(?:^|_)(?:reviews?|failures?|reports?|receipts?)(?:_|$)",path[0]))
            active = any(_PATH_CONTEXT.search(key) or set(key.lower().split("_")) &
                         (_PLANNED_EXECUTION_WORDS | {"current","live"}) for key in ancestry)
            if declared and not active and set(value) == {"path","bytes","sha256","full_response"}:
                target,digest,size,text = (value[k] for k in ("path","sha256","bytes","full_response"))
                if (isinstance(target,str) and isinstance(digest,str) and SHA256.fullmatch(digest) and
                        type(size) is int and size >= 0 and isinstance(text,str)):
                    location = Path(target)
                    if (not location.is_absolute() and ".." not in location.parts and "\\" not in target and
                            location.as_posix() == target and location.suffix in {".txt",".md"} and
                            location.parts[:3] == ("logs","capability","answer")):
                        source = PROJECT_ROOT / location
                        try:
                            if not any(p.is_symlink() for p in (source,*source.parents)):
                                raw = source.read_bytes()
                                if len(raw) == size and hashlib.sha256(raw).hexdigest() == digest and text.encode() == raw:
                                    selected.add(path + ("full_response",))
                        except (OSError,ValueError):
                            pass
            for key,child in value.items():
                if isinstance(child,(dict,list)):
                    walk(child,path + (key,))
        elif isinstance(value,list):
            for index,child in enumerate(value):
                walk(child,path + (index,))
    walk(document)
    return selected


def _captured_artifact_coordinate(target, digest, size, rel):
    """Validate an original artifact coordinate, independently of its lifetime.

    Closed observation schemas use this lexical role for earlier inputs and
    outputs. Reading or authenticating those bytes remains a separate step.
    """
    if (not isinstance(target,str) or not isinstance(digest,str) or not SHA256.fullmatch(digest) or
            size is not None and (type(size) is not int or size < 0)):
        return None
    location = Path(target)
    if location.is_absolute():
        source = _observed_artifact_path(target,rel)
    else:
        valid = (".." not in location.parts and "\\" not in target and location.as_posix() == target and
                 (location.parts[:3] == ("logs","capability","answer") or
                  location.parent == Path(rel).parent))
        source = PROJECT_ROOT / location if valid else None
    if source is None or any(p.is_symlink() for p in (source,*source.parents)):
        return None
    return source


def _captured_artifact_bytes(target, digest, size, rel):
    """Read an observed artifact through its unchanged repository suffix."""
    source = _captured_artifact_coordinate(target,digest,size,rel)
    if source is None:
        return None
    try:
        raw = source.read_bytes()
        if hashlib.sha256(raw).hexdigest() == digest and (size is None or len(raw) == size):
            return raw
    except OSError:
        pass
    return None


def _captured_record_paths(document,rel):
    """Preserved captures and exact copies of byte-bound completed records.

    A capture is data about an earlier artifact, rather than a command to run.
    Its bytes, typed JSON and source coordinates establish that role; they do
    not certify the reported process, reading, independence or scientific claim.
    Only a captured value is selected, never unrelated metadata alongside it.
    """
    selected, sources, raw_sources = set(), {}, set()
    frame = _retrieval_observation_frame(document,rel)
    cache = {}
    encode = lambda value: json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    def active(path):
        return any(_PATH_CONTEXT.search(key) or _EXECUTION_CONTEXT.search(key) or set(key.split("_")) &
                   (_PLANNED_EXECUTION_WORDS | {"current","live","active"})
                   for key in (_context_key(k) for k in path if isinstance(k,str)))
    def observed(value):
        if not isinstance(value,dict):
            return False
        if manifest(value):
            return True
        # The maintained finalizer emits a closed, completed receipt. Its
        # planned_commands are an earlier plan captured inside that result,
        # rather than present command configuration.
        finalizer = {"schema","started_at","runner","python","case_dir","status","immutable_inputs",
                     "initial_log","planned_commands","stages","first_failure","integrity_failures",
                     "seal_attempted","review_receipts","semantic_review_status","hash_scope","final_log",
                     "final_answer_binding_matches_bytes","completed_at"}
        if set(value) == finalizer and value["schema"] == "spectra_unchanged_cli_finalization_v1":
            def pin(item):
                return (isinstance(item,dict) and set(item)=={"path","bytes","sha256"} and
                        isinstance(item["path"],str) and bool(item["path"]) and type(item["bytes"]) is int and item["bytes"]>=0 and
                        isinstance(item["sha256"],str) and SHA256.fullmatch(item["sha256"]))
            def inputs(item):
                return (isinstance(item,dict) and all(isinstance(k,str) and pin(v) and v["path"]==k for k,v in item.items()))
            def plan(item):
                return (isinstance(item,dict) and set(item)=={"name","phase","argv"} and
                        all(isinstance(item[k],str) and item[k] for k in ("name","phase")) and
                        isinstance(item["argv"],list) and bool(item["argv"]) and all(isinstance(v,str) for v in item["argv"]))
            started,completed = (_completed_timestamp(value[k]) for k in ("started_at","completed_at"))
            stage_fields = {"name","phase","argv","started_at","cwd","timeout_seconds","timed_out",
                            "actual_process_exit_code","exception","completed_at","elapsed_seconds","stdout","stderr",
                            "exit_code","advisory_and_unknown_lines","log_before","log_after","immutable_inputs_after"}
            return (started is not None and completed is not None and started<=completed and
                    value["status"] in {"all_commands_exit0_and_answer_bytes_sealed","command_failure_preserved",
                        "immutable_input_or_log_scope_changed","incomplete_or_unsealed"} and
                    pin(value["runner"]) and all(isinstance(value[k],str) for k in ("python","case_dir","semantic_review_status","hash_scope")) and
                    inputs(value["immutable_inputs"]) and pin(value["initial_log"]) and pin(value["final_log"]) and
                    type(value["seal_attempted"]) is bool and type(value["final_answer_binding_matches_bytes"]) is bool and
                    isinstance(value["planned_commands"],list) and all(plan(v) for v in value["planned_commands"]) and
                    isinstance(value["review_receipts"],list) and all(pin(v) for v in value["review_receipts"]) and
                    value["integrity_failures"]==[] and
                    (value["first_failure"] is None or isinstance(value["first_failure"],dict) and
                     set(value["first_failure"])=={"stage","exit_code","stdout","stderr"} and
                     isinstance(value["first_failure"]["stage"],str) and type(value["first_failure"]["exit_code"]) is int and
                     pin(value["first_failure"]["stdout"]) and pin(value["first_failure"]["stderr"])) and
                    isinstance(value["stages"],list) and bool(value["stages"]) and
                    all(isinstance(stage,dict) and stage_fields<=stage.keys()<=stage_fields|{"log_change_within_expected_scope"} and
                        ("log_change_within_expected_scope" not in stage or type(stage["log_change_within_expected_scope"]) is bool) and
                        type(stage.get("exit_code")) is int and
                        all(isinstance(stage[k],str) for k in ("name","phase","cwd")) and
                        type(stage["timed_out"]) is bool and type(stage["actual_process_exit_code"]) is int and
                        type(stage["timeout_seconds"]) in (int,float) and stage["timeout_seconds"]>0 and
                        type(stage["elapsed_seconds"]) in (int,float) and stage["elapsed_seconds"]>=0 and
                        (stage["exception"] is None or isinstance(stage["exception"],str)) and
                        isinstance(stage["advisory_and_unknown_lines"],list) and all(isinstance(v,str) for v in stage["advisory_and_unknown_lines"]) and
                        pin(stage["log_before"]) and pin(stage["log_after"]) and inputs(stage["immutable_inputs_after"]) and
                        isinstance(stage.get("argv"),list) and bool(stage["argv"]) and
                        all(isinstance(arg,str) for arg in stage["argv"]) and
                        _completed_timestamp(stage.get("started_at")) is not None and
                        _completed_timestamp(stage.get("completed_at")) is not None and
                        _completed_timestamp(stage["started_at"])<=_completed_timestamp(stage["completed_at"]) and
                        all(pin(stage.get(k)) for k in ("stdout","stderr")) for stage in value["stages"]))
        def unsafe(item):
            if isinstance(item,dict):
                return any((_PATH_CONTEXT.search(_context_key(key)) or _EXECUTION_CONTEXT.search(_context_key(key)) or
                    set(_context_key(key).split("_")) & {"current","live","active","config","configuration","instructions","instruction","future","planned","pending","scheduled"}) or
                    unsafe(child) for key,child in item.items())
            return isinstance(item,list) and any(unsafe(child) for child in item)
        if unsafe(value):
            return False
        status = value.get("status")
        if isinstance(status,str) and status.lower() in {"active","current","live","pending","planned","scheduled"}:
            return False
        timed = any(_completed_timestamp(v) is not None for k,v in value.items() if isinstance(k,str) and
                    (k in {"at","created_utc","finished_at","persisted_at"} or
                     re.search(r"(?:^|_)(?:completed|created|recorded|verified)(?:_|$)",k)))
        if not timed:
            return False
        identities = any(_actor_field(k) and _native_task_name(v) for k,v in value.items())
        def bodies(item):
            if isinstance(item,dict):
                return bool(_body_coordinates(item)) or any(bodies(child) for child in item.values())
            return isinstance(item,list) and any(bodies(child) for child in item)
        response = any(isinstance(value.get(k),str) and SHA256.fullmatch(value[k])
                       for k in ("full_response_sha256","response_sha256","review_report_sha256"))
        return identities and (bodies(value) or response)
    def remember(value):
        if observed(value):
            sources[encode(value)] = value
    def bound(reference):
        if not isinstance(reference,dict):
            return None
        normalized = reference
        if set(reference) == {"path","sha256"}:
            normalized = {**reference,"json_pointer":""}
        result = _bound_record(normalized,rel,cache)
        if result:
            remember(result[0])
        return result
    def normal(value):
        if isinstance(value,dict):
            if set(value) == {"execution_receipt_reference"}:
                result = bound(value["execution_receipt_reference"])
                if result:
                    return result[2]
            if set(value) == {"path","bytes","sha256","full_text"} and isinstance(value["full_text"],str):
                raw = value["full_text"].encode()
                if (_captured_artifact_coordinate(value["path"],value["sha256"],value["bytes"],rel) is not None and
                        type(value["bytes"]) is int and len(raw)==value["bytes"] and
                        hashlib.sha256(raw).hexdigest()==value["sha256"]):
                    return {key:item for key,item in value.items() if key != "full_text"}
            return {key:normal(child) for key,child in value.items()}
        if isinstance(value,list):
            return [normal(child) for child in value]
        return value
    def projection(view,original):
        if type(view) is not type(original):
            return False
        if isinstance(view,dict):
            return bool(view) and view.keys()<=original.keys() and all(projection(child,original[key]) for key,child in view.items())
        if isinstance(view,list):
            return len(view)==len(original) and all(projection(a,b) for a,b in zip(view,original))
        return view==original
    def manifest(value):
        fields={"completed_at","question_sha256","probes_sha256","probes","question_file","service",
                "driver_hashes","probe_count","fetched_count","missing_count","gpu_receipt_count",
                "neo4j_preflight","toc_sweep","toc_scope","note"}
        return (isinstance(value,dict) and set(value)==fields and _completed_timestamp(value["completed_at"]) is not None and
                all(isinstance(value[k],str) and SHA256.fullmatch(value[k]) for k in ("question_sha256","probes_sha256")) and
                all(isinstance(value[k],str) and value[k] for k in ("probes","question_file","service","neo4j_preflight","toc_sweep","note")) and
                re.fullmatch(r"https?://[^\s]+",value["service"]) is not None and
                all(type(value[k]) is int and value[k]>=0 for k in ("probe_count","fetched_count","missing_count","gpu_receipt_count")) and
                isinstance(value["toc_scope"],list) and all(isinstance(v,str) and v for v in value["toc_scope"]) and
                isinstance(value["driver_hashes"],dict) and bool(value["driver_hashes"]) and
                all(isinstance(k,str) and re.fullmatch(r"[A-Za-z0-9_.-]+\.py",k) and
                    isinstance(v,str) and SHA256.fullmatch(v) for k,v in value["driver_hashes"].items()))
    def completed_review(value):
        fields={"schema_version","review_kind","native_execution_identity","question_path","question_sha256",
                "reviewed_candidate_path","reviewed_candidate_sha256","reviewed_candidate_bytes","candidate_unchanged_at_receipt",
                "review_report_path","review_report_sha256","full_response","findings","source_files","reopened_body_bindings",
                "independence_disclosure","audit_gate_used_as_verdict","mutations","completed_at_utc"}
        if not (isinstance(value,dict) and set(value)==fields and type(value["schema_version"]) is int and value["schema_version"]==1 and
                _completed_timestamp(value["completed_at_utc"]) is not None and
                all(isinstance(value[k],str) and value[k] for k in ("review_kind","full_response","independence_disclosure","mutations")) and
                all(isinstance(value[k],str) and SHA256.fullmatch(value[k]) for k in
                    ("question_sha256","reviewed_candidate_sha256","review_report_sha256")) and
                type(value["reviewed_candidate_bytes"]) is int and value["reviewed_candidate_bytes"]>=0 and
                type(value["candidate_unchanged_at_receipt"]) is bool and type(value["audit_gate_used_as_verdict"]) is bool and
                isinstance(value["source_files"],list) and bool(value["source_files"]) and
                all(isinstance(row,dict) and set(row)=={"path","sha256","bytes","read_scope"} and
                    isinstance(row["path"],str) and isinstance(row["read_scope"],str) and row["read_scope"] and
                    isinstance(row["sha256"],str) and SHA256.fullmatch(row["sha256"]) and
                    type(row["bytes"]) is int and row["bytes"]>=0 for row in value["source_files"]) and
                isinstance(value["findings"],list) and all(isinstance(row,dict) and set(row)=={"id","disposition","summary"} and
                    all(isinstance(v,str) for v in row.values()) for row in value["findings"]) and
                isinstance(value["reopened_body_bindings"],list) and all(isinstance(row,dict) and
                    set(row)=={"chunk_id","text_sha256_actual","record_text_sha256","record_payload_sha256"} and
                    isinstance(row["chunk_id"],str) and row["chunk_id"] and all(isinstance(row[k],str) and SHA256.fullmatch(row[k])
                        for k in ("text_sha256_actual","record_text_sha256","record_payload_sha256")) for row in value["reopened_body_bindings"])):
            return False
        identity=value["native_execution_identity"]
        identity_fields={"canonical_agent_name","identity_source","provider_run_id","provider_model_id","unavailable_fields_reason"}
        return (isinstance(identity,dict) and set(identity)==identity_fields and _native_task_name(identity["canonical_agent_name"]) and
                all(identity[k] is None or isinstance(identity[k],str) for k in identity_fields-{"canonical_agent_name"}) and
                _captured_artifact_coordinate(value["question_path"],value["question_sha256"],None,rel) is not None and
                _captured_artifact_coordinate(value["reviewed_candidate_path"],value["reviewed_candidate_sha256"],value["reviewed_candidate_bytes"],rel) is not None and
                _captured_artifact_coordinate(value["review_report_path"],value["review_report_sha256"],None,rel) is not None and
                hashlib.sha256(value["full_response"].encode()).hexdigest()==value["review_report_sha256"])
    def verified_source(value):
        fields={"schema","verification_completed_at","reader","source_url","source_identity","source_pdf","http_receipt",
                "web_tool_receipt","section","printed_page","physical_pdf_page","zero_based_pdf_page","full_page_text",
                "full_page_read_characters","full_page_read_method","full_page_visual","paragraph_file","paragraph_extraction",
                "paragraph_full_text","verified_proposition","scope","bounded_context_observation","existing_ledger_changed","live_case_changed"}
        pins={"source_pdf","http_receipt","web_tool_receipt","full_page_text","full_page_visual","paragraph_file"}
        if not (isinstance(value,dict) and set(value)==fields and value["schema"]=="spectra_official_source_bounded_verification_v1" and
                _completed_timestamp(value["verification_completed_at"]) is not None and _native_task_name(value["reader"]) and
                all(type(value[k]) is int and value[k]>=0 for k in ("printed_page","physical_pdf_page","zero_based_pdf_page","full_page_read_characters")) and
                value["physical_pdf_page"]==value["zero_based_pdf_page"]+1 and
                type(value["existing_ledger_changed"]) is bool and type(value["live_case_changed"]) is bool and
                all(isinstance(value[k],str) and value[k] for k in fields-pins-{"printed_page","physical_pdf_page","zero_based_pdf_page",
                    "full_page_read_characters","existing_ledger_changed","live_case_changed"})):
            return False
        actual={}
        for key in pins:
            pin=value[key]
            if (not isinstance(pin,dict) or set(pin)!={"path","bytes","sha256"} or
                    _captured_artifact_coordinate(pin["path"],pin["sha256"],pin["bytes"],rel) is None):
                return False
            if key=="source_pdf":
                if (not isinstance(pin["path"],str) or type(pin["bytes"]) is not int or pin["bytes"]<=0 or
                        not isinstance(pin["sha256"],str) or not SHA256.fullmatch(pin["sha256"])):
                    return False
                continue
            raw=_captured_artifact_bytes(pin["path"],pin["sha256"],pin["bytes"],rel)
            if raw is None:
                # A pruned output keeps its original locator. An existing
                # conflicting artifact cannot stand in for those old bytes.
                if key=="http_receipt" or _captured_artifact_coordinate(pin["path"],pin["sha256"],pin["bytes"],rel).exists():
                    return False
            actual[key]=raw
        http=_strict_json(actual["http_receipt"].decode())
        http_fields={"schema","started_at","completed_at","elapsed_seconds","requested_url","final_url","method","http_status",
                     "response_headers","body_bytes","body_sha256","reader","purpose","body"}
        if (not isinstance(http,dict) or set(http)!=http_fields or http["schema"]!="spectra_actual_http_source_acquisition_v1" or
                _completed_timestamp(http["started_at"]) is None or _completed_timestamp(http["completed_at"]) is None or
                not (_completed_timestamp(http["started_at"])<=_completed_timestamp(http["completed_at"])<=_completed_timestamp(value["verification_completed_at"])) or
                http["reader"]!=value["reader"] or http["requested_url"]!=value["source_url"] or
                http["method"]!="GET" or type(http["http_status"]) is not int or http["http_status"]!=200 or
                not _same_json(http["body"],value["source_pdf"]) or type(http["body_bytes"]) is not int or
                http["body_bytes"]!=value["source_pdf"]["bytes"] or http["body_sha256"]!=value["source_pdf"]["sha256"]):
            return False
        paragraph=value["paragraph_full_text"].encode()
        paragraph_pin=value["paragraph_file"]
        if (len(paragraph)!=paragraph_pin["bytes"] or hashlib.sha256(paragraph).hexdigest()!=paragraph_pin["sha256"]):
            return False
        page=actual["full_page_text"]
        return (page is None or len(page.decode())==value["full_page_read_characters"] and
                value["paragraph_full_text"].strip() in page.decode())
    def source_functions(value):
        base={"at","actor","executed_adapter_sha256","functions"}
        details={"registry_contracts","health_after","embedding_count","probe_count","actual_hit_count","query_sha_matches",
                 "first_query_sha_check","embedding_receipt_checks"}
        if not (isinstance(value,dict) and base<=value.keys()<=base|details and
                _completed_timestamp(value["at"]) is not None and _native_task_name(value["actor"]) and
                isinstance(value["executed_adapter_sha256"],str) and SHA256.fullmatch(value["executed_adapter_sha256"]) and
                isinstance(value["functions"],dict) and value["functions"]):
            return False
        if value.keys() & details:
            if not details<=value.keys():
                return False
            contracts,health,check,receipts=(value[k] for k in ("registry_contracts","health_after","first_query_sha_check","embedding_receipt_checks"))
            if (not all(type(value[k]) is int and value[k]>=0 for k in ("embedding_count","probe_count","actual_hit_count")) or
                    type(value["query_sha_matches"]) is not bool or not isinstance(contracts,dict) or not contracts or
                    not all(isinstance(k,str) and isinstance(row,dict) and set(row)=={"key","provider","model","dim","max_tokens","revision"} and
                        all(isinstance(row[k],str) and row[k] for k in ("key","provider","model","revision")) and
                        all(type(row[k]) is int and row[k]>0 for k in ("dim","max_tokens")) for k,row in contracts.items()) or
                    not isinstance(health,dict) or set(health)!={"provider","model","revision","device","dim","normalization"} or
                    not all(isinstance(health[k],str) and health[k] for k in ("provider","model","revision","device")) or
                    type(health["dim"]) is not int or health["dim"]<=0 or type(health["normalization"]) is not bool or
                    not isinstance(check,dict) or set(check)!={"observed_result","tool_chunk_id","comparison","actual_shape","effect"} or
                    type(check["observed_result"]) is not bool or not all(isinstance(check[k],str) for k in check if k!="observed_result") or
                    not isinstance(receipts,list)):
                return False
            for row in receipts:
                if (not isinstance(row,dict) or set(row)!={"probe","expected_query_sha256","actual_query_sha256","matches","local_cuda_model_dim_norm","norm","vector_sha256"} or
                        not isinstance(row["probe"],str) or not all(isinstance(row[k],str) and SHA256.fullmatch(row[k]) for k in ("expected_query_sha256","vector_sha256")) or
                        not isinstance(row["actual_query_sha256"],list) or not row["actual_query_sha256"] or
                        not all(isinstance(v,str) and SHA256.fullmatch(v) for v in row["actual_query_sha256"]) or
                        type(row["matches"]) is not bool or type(row["local_cuda_model_dim_norm"]) is not bool or
                        type(row["norm"]) not in (int,float) or row["norm"]<=0):
                    return False
        for name,row in value["functions"].items():
            if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*",name) or
                    not isinstance(row,dict) or set(row)!={"file","raw_utf8","source_sha256"} or
                    not all(isinstance(row[k],str) and row[k] for k in row) or
                    hashlib.sha256(row["raw_utf8"].encode()).hexdigest()!=row["source_sha256"]):
                return False
            old=Path(row["file"])
            suffix=("scripts","capability","answer","answer_pipeline",name.split(".")[0]+".py")
            if (not old.is_absolute() or old.parts[-5:]!=suffix or ".." in old.parts or "\\" in row["file"] or
                    old.as_posix()!=row["file"]):
                return False
            try:
                parsed=ast.parse(row["raw_utf8"])
                if (len(parsed.body)!=1 or not isinstance(parsed.body[0],(ast.FunctionDef,ast.AsyncFunctionDef)) or
                        parsed.body[0].name!=name.split(".")[1]):
                    return False
            except (SyntaxError,ValueError):
                return False
        return True
    def collect(value,path=()):
        # A captured filename is a coordinate, so "command-receipts.json"
        # does not turn its preserved parsed view into a current command.
        if (len(path)==2 and path[0]=="consolidated_source_context" and isinstance(path[1],str) and
                re.fullmatch(r"[A-Za-z0-9_.-]+\.json",path[1]) and isinstance(value,dict) and
                set(value) in ({"sha256","content","raw_utf8"},{"sha256","content","raw_utf8","original_serialization"})):
            raw,digest=value["raw_utf8"],value["sha256"]
            if (isinstance(raw,str) and isinstance(digest,str) and SHA256.fullmatch(digest) and
                    hashlib.sha256(raw.encode()).hexdigest()==digest and isinstance(value["content"],(dict,list))):
                original=_strict_json(raw)
                remember(original)
                selected.add(path+("content",))
        if active(path):
            return
        if isinstance(value,dict):
            if frame and manifest(value):
                selected.update(path+(key,) for key in ("probes","question_file"))
            if frame and completed_review(value):
                selected.update(path+(key,) for key in ("question_path","reviewed_candidate_path","review_report_path"))
                selected.update(path+("source_files",index,"path") for index in range(len(value["source_files"])))
            if frame and verified_source(value):
                selected.update(path+(key,"path") for key in
                    ("source_pdf","http_receipt","web_tool_receipt","full_page_text","full_page_visual","paragraph_file"))
            if frame and source_functions(value):
                selected.update(path+("functions",key,"file") for key in value["functions"])
            inventory_fields={"schema","canonical_native_agent_execution_identity","identity_basis","completed_at","role","allowed_scope",
                "question_input","current_log_at_inventory","inventory","fetch_spec","fullbody_array","raw_fetch_receipts",
                "source_counts","source_consumption_ledger","source_version_scope","integration","limitations"}
            if (frame and set(value)==inventory_fields and value["schema"]=="spectra_native_catalog_hit_consumption_v1" and
                    _completed_timestamp(value["completed_at"]) is not None and _native_task_name(value["canonical_native_agent_execution_identity"]) and
                    isinstance(value["current_log_at_inventory"],dict) and set(value["current_log_at_inventory"])=={"path","sha256"}):
                result=bound(value["inventory"])
                pin=value["current_log_at_inventory"]
                fields={"native_agent","current_log","log_sha256","probe_record_count","hit_lists","all_unique_hit_ids",
                        "rank1_unaccounted","unaccounted","audit_fetched_ids_before","audit_retrieval_chunk_ids"}
                if (result and isinstance(result[2],dict) and set(result[2])==fields and
                        result[2]["native_agent"]==value["canonical_native_agent_execution_identity"] and
                        result[2]["current_log"]==pin["path"] and result[2]["log_sha256"]==pin["sha256"] and
                        isinstance(pin["sha256"],str) and SHA256.fullmatch(pin["sha256"]) and
                        _observed_artifact_path(pin["path"],rel)==PROJECT_ROOT/rel):
                    selected.add(path+("current_log_at_inventory","path"))
            # Full stream aliases must agree with the immutable bytes named by
            # the same closed completed process receipt.
            if set(value)=={"receipt","record","stdout_full","stderr_full"}:
                result=bound(value["receipt"])
                record=value["record"]
                fields={"argv","started_utc","completed_utc","elapsed_seconds","exit_code","stdout","stderr"}
                if (result and encode(result[2])==encode(record) and isinstance(record,dict) and set(record)==fields and
                        isinstance(record["argv"],list) and record["argv"] and all(isinstance(v,str) for v in record["argv"]) and
                        _completed_timestamp(record["started_utc"]) is not None and _completed_timestamp(record["completed_utc"]) is not None and
                        _completed_timestamp(record["started_utc"])<=_completed_timestamp(record["completed_utc"]) and
                        type(record["exit_code"]) is int and type(record["elapsed_seconds"]) in (int,float) and record["elapsed_seconds"]>=0):
                    for stream in ("stdout","stderr"):
                        pin=record[stream];full=value[stream+"_full"]
                        if (isinstance(pin,dict) and set(pin)=={"path","bytes","sha256"} and isinstance(full,str) and
                                _captured_artifact_bytes(pin["path"],pin["sha256"],pin["bytes"],rel)==full.encode()):
                            selected.add(path+(stream+"_full",))
            if set(value)=={"ref","sha256","record"}:
                result=bound({"path":value["ref"],"sha256":value["sha256"]})
                record=value["record"]
                fields={"observed_at","operation","exit_code","stderr","failed_script","mutation_scope","cause","correction"}
                captured = (result is not None and encode(result[2])==encode(record))
                if not captured and frame and isinstance(record,dict):
                    # The inline parsed original can bind the original receipt
                    # bytes directly after its separate file has been pruned.
                    original=_captured_artifact_coordinate(value["ref"],value["sha256"],None,rel)
                    raw=(json.dumps(record,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
                    captured=(original is not None and original.suffix==".json" and not original.exists() and
                              hashlib.sha256(raw).hexdigest()==value["sha256"])
                if (captured and isinstance(record,dict) and set(record)==fields and
                        _completed_timestamp(record["observed_at"]) is not None and type(record["exit_code"]) is int and
                        all(isinstance(record[k],str) for k in ("operation","stderr","mutation_scope","cause","correction")) and
                        isinstance(record["failed_script"],dict) and set(record["failed_script"])=={"path","sha256"} and
                        _captured_artifact_coordinate(record["failed_script"]["path"],record["failed_script"]["sha256"],None,rel) is not None):
                    selected.add(path+("record","stderr"))
            if {"binding","record"}<=value.keys():
                result=bound(value["binding"])
                record=value["record"]
                if (result and encode(result[2])==encode(record) and isinstance(record,dict) and
                        record.get("schema")=="native-review-exposure-receipt-v1" and
                        _completed_timestamp(record.get("recorded_at_utc")) is not None and
                        _native_task_name(record.get("native_task_identity")) and isinstance(record.get("event"),dict)):
                    event=record["event"]
                    fields={"tool","arguments","purpose","unexpected_result","exposed_agent","full_exposed_message_verbatim","file_opened","observation_boundary"}
                    if (set(event)==fields and event["tool"]=="collaboration.list_agents" and event["arguments"]=={} and
                            all(isinstance(event[k],str) for k in ("purpose","unexpected_result","exposed_agent","full_exposed_message_verbatim","observation_boundary")) and
                            _native_task_name(event["exposed_agent"]) and type(event["file_opened"]) is bool):
                        selected.add(path+("record","event","full_exposed_message_verbatim"))
            if set(value)=={"receipt_binding","full_receipt","full_failed_trail_binding"}:
                result=bound(value["receipt_binding"])
                record=value["full_receipt"]
                fields={"actual_recovered_utc","scope","recovered_path","recovered_sha256","bytes","original_actual_receipt",
                        "actual_original_record","exact_original_hash_and_size_match","ledger_snapshot"}
                if (result and encode(result[2])==encode(record) and isinstance(record,dict) and set(record)==fields and
                        _completed_timestamp(record["actual_recovered_utc"]) is not None and record["exact_original_hash_and_size_match"] is True and
                        isinstance(record["actual_original_record"],dict) and set(record["actual_original_record"])=={"path","bytes","sha256"}):
                    pin=record["actual_original_record"]
                    recovered=_captured_artifact_bytes(record["recovered_path"],record["recovered_sha256"],record["bytes"],rel)
                    if (recovered is not None and pin["sha256"]==record["recovered_sha256"] and type(pin["bytes"]) is int and
                            pin["bytes"]==len(recovered) and _observed_artifact_path(pin["path"],rel)==
                            PROJECT_ROOT/Path(rel).with_name("01_spectra_answer_audit_trail.md")):
                        selected.add(path+("full_receipt","actual_original_record","path"))
            # Enrichment's observed manifest is an exact view of its bound
            # completed run. Artifact inputs retain their original coordinates.
            if set(value)=={"run","manifest","observed_manifest_fields","artifacts","status"}:
                result=bound(value["manifest"])
                if (result and manifest(result[2]) and encode(result[2])==encode(value["observed_manifest_fields"]) and
                        isinstance(value["artifacts"],dict)):
                    for key,pin in value["artifacts"].items():
                        if (isinstance(pin,dict) and set(pin)=={"path","bytes","sha256"} and
                                _captured_artifact_bytes(pin["path"],pin["sha256"],pin["bytes"],rel) is not None):
                            selected.add(path+("artifacts",key,"path"))
            if set(value) in ({"path","sha256","full_record"},{"path","bytes","sha256","full_record"}):
                reference = {key:item for key,item in value.items() if key != "full_record"}
                result = bound(reference)
                if result and observed(result[2]) and encode(result[2]) == encode(value["full_record"]):
                    selected.add(path + ("full_record",))
            if {"receipt_path","receipt_sha256","receipt"} <= value.keys():
                result = bound({"path":value["receipt_path"],"sha256":value["receipt_sha256"]})
                if result and observed(result[2]) and encode(result[2]) == encode(value["receipt"]):
                    selected.add(path + ("receipt",))
            if set(value) == {"receipt_ref","receipt_sha256","actual_status","stages"}:
                result = bound({"path":value["receipt_ref"],"sha256":value["receipt_sha256"]})
                if (result and observed(result[2]) and value["actual_status"]==result[2].get("status") and
                        projection(normal(value["stages"]),result[2].get("stages"))):
                    selected.add(path + ("stages",))
            if set(value) == {"execution_receipt_reference"}:
                bound(value["execution_receipt_reference"])
            if set(value) in ({"path","sha256"},{"path","bytes","sha256"}):
                raw = _captured_artifact_bytes(value["path"],value["sha256"],value.get("bytes"),rel)
                if raw is not None:
                    raw_sources.add(raw)
                    if Path(value["path"]).suffix == ".json":
                        bound(value)
            # A regeneration event retains literal prior artifacts. Neither
            # its reason nor any current sibling is part of the raw quotation.
            containers = {"artifacts","previous_generation","previous_generated_files"} & value.keys()
            if len(containers)==1:
                field = next(iter(containers))
                fields = {"at","reason",field}
                rows = value[field]
                valid = (fields<=value.keys()<=fields|{"answer_sha256_after","trail_sha256_after"} and
                         _completed_timestamp(value.get("at")) is not None and
                         isinstance(value.get("reason"),str) and bool(value["reason"]) and
                         isinstance(rows,list) and bool(rows) and all(isinstance(v,str) and SHA256.fullmatch(v)
                             for k,v in value.items() if k.endswith("_sha256_after")))
                if valid:
                    for index,row in enumerate(rows):
                        if (not isinstance(row,dict) or set(row) not in ({"name","sha256","raw_utf8"},{"path","sha256","raw_utf8"}) or
                                not isinstance(row.get("name",row.get("path")),str) or not isinstance(row["raw_utf8"],str) or
                                not isinstance(row["sha256"],str) or not SHA256.fullmatch(row["sha256"]) or
                                hashlib.sha256(row["raw_utf8"].encode()).hexdigest()!=row["sha256"]):
                            valid=False
                            break
                if valid:
                    selected.update(path+(field,index,"raw_utf8") for index in range(len(rows)))
            for key,child in value.items():
                if isinstance(child,(dict,list)):
                    collect(child,path + (key,))
        elif isinstance(value,list):
            for index,child in enumerate(value):
                collect(child,path + (index,))
    collect(document)
    # Compacted references and exact captured stdout/stderr are reversible
    # storage views. Comparing the resulting full record preserves every other
    # original field, including its JSON types and key order.
    for key,value in document.items():
        if not active((key,)) and isinstance(value,dict) and encode(normal(value)) in sources:
            selected.add((key,))
    def responses(value,path=()):
        if active(path):
            return
        if isinstance(value,dict):
            for key,child in value.items():
                if key in _RESPONSE_FIELDS and isinstance(child,str) and child.encode() in raw_sources:
                    selected.add(path + (key,))
                if isinstance(child,(dict,list)):
                    responses(child,path + (key,))
        elif isinstance(value,list):
            for index,child in enumerate(value):
                responses(child,path + (index,))
    responses(document)
    return selected


def recorded_original_spans(rel: str, text: str) -> list[tuple[int, int]]:
    """Preserved source quotations and bound historical observation coordinates.

    A quoted parsed view is data even when it differs from its raw original;
    original-byte identity is a separate property. Closed capture roles and
    their actual bindings select only record slots. Current neighboring
    commands remain live and do not inherit a quotation's role.
    """
    location = Path(rel)
    if (location.parts[:4] != ("docs", "capability", "answer", "cases") or
            location.name != "retrieval_log.json"):
        return []
    source = PROJECT_ROOT / location
    if any(p.is_symlink() for p in (source, *source.parents)):
        return []
    try:
        document = _strict_json(text)
        if not isinstance(document, dict):
            return []
        selected = (_frozen_original_paths(document) | _post_close_hash_paths(document,rel) |
                    _raw_review_paths(document) | _retained_response_paths(document,rel) |
                    _captured_record_paths(document,rel))
        def bound_raw(row, raw_key, digest_key):
            return (isinstance(row.get(raw_key), str) and isinstance(row.get(digest_key), str) and
                    SHA256.fullmatch(row[digest_key]) and
                    hashlib.sha256(row[raw_key].encode()).hexdigest() == row[digest_key])
        context = document.get("consolidated_source_context")
        if isinstance(context, dict):
            for name, row in context.items():
                if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:json|md)", name) or
                        not isinstance(row, dict)):
                    continue
                fields = set(row)
                if fields == {"sha256", "raw_utf8", "scope"}:
                    if isinstance(row["scope"], str) and row["scope"] and bound_raw(row,"raw_utf8","sha256"):
                        selected.add(("consolidated_source_context", name, "raw_utf8"))
                    continue
                if fields not in ({"sha256","content","raw_utf8"}, {"sha256","content","original_serialization"},
                                   {"sha256","content","original_serialization","raw_utf8"}):
                    continue
                raw_bound = bound_raw(row,"raw_utf8","sha256")
                raw = row["raw_utf8"].encode() if raw_bound else None
                serial = row.get("original_serialization")
                if serial is not None:
                    if (not isinstance(serial,dict) or set(serial) != {"encoding","ensure_ascii","indent","trailing_newline","raw_roundtrip_verified"} or
                            serial["encoding"] != "UTF-8" or type(serial["ensure_ascii"]) is not bool or
                            not (serial["indent"] is None or type(serial["indent"]) is int and serial["indent"] in (2,4)) or
                            type(serial["trailing_newline"]) is not bool or serial["raw_roundtrip_verified"] is not True):
                        continue
                    reconstructed = (json.dumps(row["content"], ensure_ascii=serial["ensure_ascii"], indent=serial["indent"],
                                                allow_nan=False) + ("\n" if serial["trailing_newline"] else "")).encode()
                    if (hashlib.sha256(reconstructed).hexdigest() != row["sha256"] or
                            "raw_utf8" in row and reconstructed != raw):
                        continue
                    raw = reconstructed
                if raw is None:
                    continue
                if raw_bound:
                    selected.add(("consolidated_source_context", name, "raw_utf8"))
                try:
                    parsed = _strict_json(raw.decode("utf-8"))
                    # Key order and JSON types are part of this parsed copy.
                    if json.dumps(parsed, ensure_ascii=False, allow_nan=False) == json.dumps(row["content"], ensure_ascii=False, allow_nan=False):
                        selected.add(("consolidated_source_context", name, "content"))
                except (ValueError, TypeError, UnicodeError):
                    pass
        snapshots = document.get("historical_generation_snapshots")
        if isinstance(snapshots, list):
            fields = {"original_live_path","staging_path_observed","sha256","stat_at_staging_observation","raw_utf8","purpose"}
            for index,row in enumerate(snapshots):
                if not isinstance(row,dict) or set(row) != fields or not bound_raw(row,"raw_utf8","sha256"):
                    continue
                stat = row["stat_at_staging_observation"]
                if (not isinstance(stat,dict) or set(stat) != {"inode","mode","mtime_ns","size"} or
                        not all(type(stat[k]) is int and stat[k] >= 0 for k in stat) or
                        stat["size"] != len(row["raw_utf8"].encode()) or
                        not isinstance(row["purpose"],str) or not row["purpose"]):
                    continue
                good_paths = True
                for key,prefix in (("original_live_path",("docs","capability","answer","cases")),
                                   ("staging_path_observed",("logs","capability","answer"))):
                    value = row[key]
                    p = Path(value) if isinstance(value,str) else None
                    good_paths &= p is not None and not p.is_absolute() and ".." not in p.parts and "\\" not in value and p.as_posix() == value and p.parts[:len(prefix)] == prefix
                if good_paths:
                    selected.add(("historical_generation_snapshots",index,"raw_utf8"))
        history = document.get("new_generation_history")
        if isinstance(history,list):
            required = {"at","reason","prior_primary_sha256","prior_primary_raw_utf8"}
            optional = {"prior_trail_sha256","prior_trail_raw_utf8","review_sha256","prior_audit_receipts",
                        "prior_integrity_receipts","prior_current_integrity_execution","prior_official_hash_seal_execution",
                        "actual_failure_native_output"}
            for index,row in enumerate(history):
                if (not isinstance(row,dict) or not required <= row.keys() <= required | optional or
                        _completed_timestamp(row["at"]) is None or not isinstance(row["reason"],str) or not row["reason"] or
                        not bound_raw(row,"prior_primary_raw_utf8","prior_primary_sha256")):
                    continue
                if any(not isinstance(value,str) or not SHA256.fullmatch(value) for key,value in row.items() if key.endswith("_sha256")):
                    continue
                if "prior_trail_raw_utf8" in row and not bound_raw(row,"prior_trail_raw_utf8","prior_trail_sha256"):
                    continue
                selected.add(("new_generation_history",index,"prior_primary_raw_utf8"))
                if "prior_trail_raw_utf8" in row:
                    selected.add(("new_generation_history",index,"prior_trail_raw_utf8"))
        return [span for path,_records,_value,span in _json_strings(text,document,keys=True)
                if any(path[:len(prefix)] == prefix for prefix in selected)]
    except (OSError, ValueError, TypeError, StopIteration, RecursionError):
        return []


def scan(rel: str, *, roles: dict | None = None) -> list[tuple[int, str]] | str:
    """읽은 본문의 위반 위치 목록을 반환하고, 읽지 못한 경우는 사유를 반환한다.

    빈 목록은 본문을 읽었으며 위반을 찾지 못했다는 뜻이다. `BINARY`는 본문 검사에서
    제외한 바이너리, `ABSENT`는 추적 항목의 읽기 실패, `INVALID_UTF8`은 디코딩 실패다.
    main은 이 상태를 각각 집계해 실제 본문 검사 수와 종료 코드를 결정한다.
    """
    p = PROJECT_ROOT / rel
    try:
        raw = p.read_bytes()
    except OSError:                   # 추적되지만 디스크에 없다(삭제 대기 등)
        return "ABSENT"
    if b"\0" in raw[:8192]:          # 바이너리 — 본문 검사 대상 아님
        return "BINARY"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "INVALID_UTF8"
    # Counted historical declarations retain their literal population.
    spans = identifier_spans(rel, text) if exemption(rel) is None and ABS_RE.search(text) else []
    records = recorded_execution_spans(rel, text) if exemption(rel) is None and ABS_RE.search(text) else []
    originals = recorded_original_spans(rel, text) if exemption(rel) is None and ABS_RE.search(text) else []
    hits = []
    offset = 0
    for i, line in enumerate(text.splitlines(keepends=True), 1):
        for m in ABS_RE.finditer(line):
            start, end = offset + m.start(), offset + m.end()
            if any(a <= start and (end <= b or start < b and re.fullmatch(
                    _NATIVE_PROSE_SUFFIX, text[b:end])) for a, b in spans):
                if roles is not None:
                    roles["native_identifier"] = roles.get("native_identifier", 0) + 1
            elif any(a <= start and end <= b for a, b in records):
                if roles is not None:
                    roles["historical_execution"] = roles.get("historical_execution", 0) + 1
            elif any(a <= start and end <= b for a, b in originals):
                if roles is not None:
                    roles["historical_original"] = roles.get("historical_original", 0) + 1
            else:
                hits.append((i, m.group(0)))
        offset += len(line)
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description="홈-절대경로 리터럴 검사 (CLAUDE.md §5.6)")
    ap.add_argument("--verbose", action="store_true", help="면제분까지 전부 출력")
    args = ap.parse_args()

    files = tracked_files()
    if not files:
        print("[ERROR] 추적 파일 0건 — 검사 대상이 없다(게이트 공허 통과 방지).")
        return 2

    violations: list[str] = []
    exempt_seen: dict[str, int] = {}
    total = 0
    roles = {"native_identifier": 0, "historical_execution": 0, "historical_original": 0}
    unseen: dict[str, int] = {"BINARY": 0, "ABSENT": 0, "INVALID_UTF8": 0}

    for rel in files:
        hits = scan(rel, roles=roles)
        if isinstance(hits, str):
            unseen[hits] += 1
            continue
        if not hits:
            continue
        total += len(hits)
        ex = exemption(rel)
        if ex is None:
            for ln, text in hits:
                violations.append(f"{rel}:{ln}: {text}")
            continue
        cls, expect, why = ex
        exempt_seen[rel] = len(hits)
        if expect is not None and len(hits) != expect:
            violations.append(
                f"{rel}: 면제 선언 {expect}건인데 실제 {len(hits)}건 "
                f"— 선언을 갱신하거나 새로 늘어난 자리를 고칠 것 ({cls}: {why})")
        if args.verbose:
            for ln, text in hits:
                print(f"  [면제 {cls}] {rel}:{ln}: {text}")

    print(f"추적 {len(files)}건 = 본문 검사 {len(files) - sum(unseen.values())}건 "
          f"+ 바이너리 제외 {unseen['BINARY']}건 + 디스크 부재 {unseen['ABSENT']}건 "
          f"+ UTF-8 해독 실패 {unseen['INVALID_UTF8']}건 "
          f"· 홈-절대경로 {total}건 · native 실행주체 식별자 {roles['native_identifier']}건 "
          f"· 완료 실행 RECORD {roles['historical_execution']}건 "
          f"· 증거 결속 기록 RECORD {roles['historical_original']}건 "
          f"(면제 선언 파일 {len(exempt_seen)}건에서 {sum(exempt_seen.values())}건)")

    if violations:
        print(f"\n[FAIL] 선언 밖 홈-절대경로 {len(violations)}건:")
        for v in violations:
            print(f"  {v}")
        print("\n리포 안을 가리키면 상대경로로 고치고(CLAUDE.md §5.6), "
              "기록·외부 자원이면 이 스크립트 EXEMPT 에 사유와 함께 선언할 것.")
        return 1

    if unseen["ABSENT"] or unseen["INVALID_UTF8"]:
        coverage = "본문 검사 0건" if len(files) == sum(unseen.values()) else "본문 검사 미완료"
        print(f"[ERROR] {coverage} — 추적된 본문을 읽거나 해독하지 못해 판정할 수 없다.")
        return 2

    if len(files) == sum(unseen.values()):
        print("[SKIP] 본문 검사 0건 — 바이너리 제외만 있어 절대경로를 판정하지 않는다.")
        return 0

    print("[PASS] 선언 밖 홈-절대경로 0건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
