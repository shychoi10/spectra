#!/usr/bin/env python3
"""audit_doc_inline_dates.py — docs 본문 inline 날짜/버전라벨 검출 (prose 규칙 → blocking 게이트).

Spec: 메모리 feedback_no_version_labels_in_doc_body / CLAUDE.md feedback 인덱스.
Ontology: 해당 없음 (문서 lint).
Cycle: 2026-06-11 — status 본문의 날짜 표기 규칙을 반복 위반한 사례에 대응해
  정규식 검사를 추가했다. run_all에서는 이 lint의 strict 모드를 실행한다.
배경: 규칙은 "본문 status 에는 날짜 금지, 날짜는 changelog(변경 이력) 날짜 열 / Appendix(부록) /
  git / migration_report 에만". prose 로만 존재해 commit 전 기계적 차단이 없었음.
사용:
  python3 scripts/common/data-integrity/audit_doc_inline_dates.py            # report only (exit 0)
  python3 scripts/common/data-integrity/audit_doc_inline_dates.py --strict   # 위반 1건+ → exit 1
LLM 호출: 0건 (정규식 기반 문서 검사).

검사 정의 (구조 속성만 — 임의 임계값 없음):
  D-01 (BLOCKING)  docs/**/*.md 본문 prose 의 ISO 날짜 YYYY-MM-DD.
       허용(위반 아님): ① 표 행의 첫 데이터 셀(changelog 날짜 열을 위한 허용이지만 표의 종류는
       가리지 않는다)  ② 헤딩에 `ALLOW_SECTION` 어휘(이력 · History · Changelog · Change Log ·
       Appendix · 부록 · 마감 · 일정 · Deadline · Schedule · Timeline · Key Dates)가 든 섹션 하위
       ③ 코드 펜스(```) 내부
       ④ inline 코드(`...`) 내부  ⑤ 파일명/경로 토큰(/ 포함 또는 .tar.gz/.json/.md 등 확장자)
       ⑥ frontmatter/`key: value` 형태의 date 필드
       ⑦ provenance 전용 파일(*audit_trail*, 00_original_question*, 00_question_structured*
          — 날짜가 곧 기록 목적인 파일).
       ⑧ 날짜가 든 표 칸에 `SCHEDULE_MARK` 일정 표지(마감 · 제출일 · deadline 등)가 있거나 줄에
          `DATE_SPAN` 기간 표기(YYYY-MM-DD ~ YYYY-MM)가 있는 경우.
       ⑨ 매개변수의 UTC 기준시각·단위 정의가 같은 줄의 규범 절 인용 및 로컬에 보존된
          해시 일치 원문·확인 기록과 연결되는 경우. 날짜·파일별 허용목록은 사용하지 않는다.
  D-02 (ADVISORY)  본문의 bare 버전 라벨 vN.N(.N) — 단 ontology/SemVer 문맥(owl:version·
       versionInfo·priorVersion·SemVer·schema_version) 및 코드/파일명/허용섹션 제외.
       오탐 위험(정당한 TTL v3.0.0 논의)이 있어 보고만 — blocking 아님.

baseline-freeze (audit_script_header.py "신규 100% strict, 기존은 만질 때 정정" 컨벤션):
  기존 레거시 위반(2026-06-11 기준 1,500+건, Phase-0~2 시기 기록)은 baseline JSON 에
  동결하고 --strict 는 **baseline 밖 신규 위반만** 차단한다. baseline 키 = 파일+날짜+
  snippet(라인번호 제외 → 라인 이동에 강건; 레거시 줄을 *수정*하면 snippet 이 바뀌어
  신규로 검출 = 만질 때 정정 강제). baseline 자동 갱신 금지(§5.2) — 갱신은
  --write-baseline 명시 실행만.

scope: docs/**/*.md 만. memory/ 는 제외(메모리는 절대 날짜 변환이 규칙이라 날짜가 정당)."""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import hashlib
import json
import re
import sys
from bisect import bisect_right
from datetime import date
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
DOCS_DIR = PROJECT_ROOT / "docs"
BASELINE_PATH = PROJECT_ROOT / "docs" / "common" / "baselines" / "doc_inline_dates_baseline.json"
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic  # noqa: E402

# 날짜가 곧 기록 목적인 provenance 전용 파일 — 검사 제외
FILE_ALLOW = re.compile(
    r"audit_trail|00_original_question|00_question_structured|00_question_only|"
    r"regen_regression_diagnosis")
# CLAUDE.md §0.7 strip-금지 예외: 기록이 본질인 전용 파일/디렉토리
# (교훈·baseline 스냅샷·release notes·flywheel cycle 기록·평가 기록·release 마일스톤 추적)
PATH_ALLOW = ('docs/common/process/implementation_process.md', 'docs/common/process/lessons_learned.md', 'docs/common/baselines/', 'docs/capability/answer/flywheel/cycles/', 'docs/capability/answer/evaluation/evaluations/')

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
VER_LABEL = re.compile(r"(?<![\w.])v\d+\.\d+(?:\.\d+)?(?![\w.])")
BACKTICK_RUN = re.compile(r"`+")

# 헤딩 텍스트가 이 중 하나를 포함하면 그 섹션 하위에서는 날짜 허용
ALLOW_SECTION = re.compile(
    r"이력|History|Changelog|Change\s*Log|Appendix|부록|"
    r"마감|일정|Deadline|Schedule|Timeline|Key\s*Dates",
    re.IGNORECASE,
)
# D-01 면제 클래스 "날짜가 곧 데이터" — 변경 시점 스탬프가 아니라 날짜 자체가 내용인 경우.
#   (a) 외부 일정 약속: 같은 셀(표) 또는 같은 줄(산문)에 마감/통지/리버털 같은 일정 어휘가 붙음
#   (b) 측정된 기간: YYYY-MM-DD ~ YYYY-MM 형태의 span (회의 이력 span 등 실측값)
# 근접 판정은 임의 문자수가 아니라 구조 단위(표 셀 / 줄)로만 한다.
SCHEDULE_MARK = re.compile(
    r"마감|일자|제출일|통지|리버털|초록|deadline|due\b|AoE|notification|rebuttal|camera[- ]ready",
    re.IGNORECASE)
DATE_SPAN = re.compile(r"\d{4}-\d{2}-\d{2}\s*[~\u2013\u2014]\s*\d{4}-\d{2}")
# 파일명/경로 토큰 판정 (확장자 또는 / 포함)
PATH_EXT = re.compile(r"\.(?:tar\.gz|tgz|gz|zip|json|jsonl|md|ya?ml|csv|log|txt|png|jpe?g|pdf|docx?|ttl|py)\b")
# key: value 형태의 date 필드 (frontmatter / 인라인 메타).
# 다단어 키("Evaluation date") · blockquote(>) · bold(**) 허용. 단 키의 마지막 토큰이
# date/일자/일시/시점일 때만 — "Last Updated" 같은 유지보수 스탬프는 매치되지 않음(검사 대상 유지).
DATE_KEY = re.compile(
    r"^\s*(?:>\s*)?[-*]?\s*(?:\*\*)?\s*(?:\w+[ \t]+){0,2}(?:date|일자|일시|시점)\s*(?:\*\*)?\s*[:=]",
    re.IGNORECASE)


@lru_cache(maxsize=None)
def _normative_epoch_sources(path: Path) -> tuple[dict, ...]:
    """Read locally retained, hash-bound normative extracts beside a document.

    This lint checks a date's role in the cited text. It does not certify the
    publisher's authenticity or replace the answer pipeline's source audit.
    """
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate source record key")
            result[key] = value
        return result
    def finite(value):
        raise ValueError("nonfinite source record number")
    try:
        record = json.loads(path.with_name("retrieval_log.json").read_text(),
                            object_pairs_hook=unique, parse_constant=finite)
    except (OSError, ValueError, TypeError, RecursionError):
        return ()
    if (not isinstance(record, dict) or not isinstance(record.get("external_normative_source_bodies"), list)
            or not isinstance(record.get("web_verification"), list)):
        return ()
    result = []
    for row in record.get("external_normative_source_bodies", []):
        if (not isinstance(row, dict) or not isinstance(row.get("body"), str)
                or not isinstance(row.get("spec_id"), str) or not isinstance(row.get("locator"), str)
                or not isinstance(row.get("sha256"), str)):
            continue
        try:
            if hashlib.sha256(row["body"].encode()).hexdigest() != row["sha256"]:
                continue
        except UnicodeError:
            continue
        if not any(isinstance(receipt, dict) and receipt.get("outcome") == "confirmed"
                   and receipt.get("spec_id") == row["spec_id"] and receipt.get("locator") == row["locator"]
                   and receipt.get("verbatim_sha256") == row["sha256"] and receipt.get("verbatim") == row["body"]
                   for receipt in record["web_verification"]):
            continue
        result.append(row)
    return tuple(result)


def _normative_epoch_date(line: str, match: re.Match, sources: tuple[dict, ...]) -> bool:
    """A sourced parameter's UTC origin and unit make a date a definition value.

    The date, parameter, time unit, specification and clause must agree with a
    retained normative extract. A nearby source citation or an 'epoch' label
    alone never changes the role of a maintenance or verification timestamp.
    """
    try:
        value = date.fromisoformat(match.group())
    except ValueError:
        return False
    boundaries = list(re.finditer(r"(?<=[.!?。])\s+", line))
    start = max((item.end() for item in boundaries if item.end() <= match.start()), default=0)
    end = min((item.start() for item in boundaries if item.start() >= match.end()), default=len(line))
    sentence = line[start:end].replace("**", "")
    before, _, after = sentence.partition(match.group())
    field = re.search(r"(?:^|\s)([A-Za-z][A-Za-z0-9_-]*(?:\s+(?:threshold|timestamp|timer|counter|time))?)"
                      r"(?:는|은|의|:)?\s*$", before, re.IGNORECASE)
    unit = re.search(r"\b(\d+(?:\.\d+)?)\s*(ms|us|ns|s|seconds?|milliseconds?|microseconds?|nanoseconds?)\b", after, re.IGNORECASE)
    if (field is None or unit is None or not re.search(r"(?<![A-Za-z0-9_])UTC(?![A-Za-z0-9_])", after)
            or not re.search(r"기준(?:으로|인|시각|시간)?|\b(?:since|epoch|origin|reference\s+time)\b", after, re.IGNORECASE)):
        return False
    citations = set()
    for citation in re.finditer(r"\[([^\]]+)\]", line):
        references = list(re.finditer(r"\b(?:TS|TR)\s*(\d{2}\.\d{3})\b", citation.group(1)))
        for i, reference in enumerate(references):
            end = references[i + 1].start() if i + 1 < len(references) else len(citation.group(1))
            for clause in re.findall(r"§\s*(\d+(?:\.\d+)+)", citation.group(1)[reference.end():end]):
                citations.add((reference.group(1), clause))
    if not citations:
        return False
    normalized_field = re.sub(r"[^a-z0-9]", "", field.group(1).lower())
    units = {"s": "seconds?", "second": "seconds?", "seconds": "seconds?",
             "ms": "(?:ms|milliseconds?)", "millisecond": "(?:ms|milliseconds?)", "milliseconds": "(?:ms|milliseconds?)",
             "us": "(?:us|microseconds?)", "microsecond": "(?:us|microseconds?)", "microseconds": "(?:us|microseconds?)",
             "ns": "(?:ns|nanoseconds?)", "nanosecond": "(?:ns|nanoseconds?)", "nanoseconds": "(?:ns|nanoseconds?)"}
    source_unit = re.compile(r"\b" + re.escape(unit.group(1)) + r"\s*" + units[unit.group(2).lower()] + r"\b", re.IGNORECASE)
    month = value.strftime("%B")
    source_date = re.compile(r"(?:" + re.escape(value.isoformat()) + r"|\b" + str(value.day)
                             + r"\s+" + month + r",?\s+" + str(value.year) + r"\b|\b" + month
                             + r"\s+" + str(value.day) + r",?\s+" + str(value.year) + r"\b)", re.IGNORECASE)
    for source in sources:
        if not any(re.search(r"(?<!\d)" + re.escape(spec) + r"(?!\d)", source["spec_id"])
                   and re.search(r"(?<![\d.])" + re.escape(clause) + r"(?![\d.])", source["locator"])
                   for spec, clause in citations):
            continue
        for fragment in re.split(r"(?<=[.!?。])\s+", source["body"]):
            headings = list(re.finditer(
                r"(?m)(?:^|\n)\s*([A-Za-z][A-Za-z0-9_-]*)\s+(?=The field\b)", fragment))
            field_fragments = [fragment[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(fragment)]
                               for i, heading in enumerate(headings)
                               if re.sub(r"[^a-z0-9]", "", heading.group(1).lower()) == normalized_field]
            for section in field_fragments:
                definition = re.search(
                    r"\bcounts?\b(?P<quantity>[^.!?]*?)\bin\s+(?P<unit>\d+(?:\.\d+)?\s*"
                    r"(?:ms|us|ns|s|seconds?|milliseconds?|microseconds?|nanoseconds?))\s+units?\s+since\b"
                    r"(?P<origin>[^.!?]*)", section, re.IGNORECASE)
                if (definition is not None and re.search(r"\bUTC\b", definition["quantity"])
                        and source_unit.fullmatch(definition["unit"])
                        and source_date.search(definition["origin"])):
                    return True
    return False


def _selftest_epochs() -> int:
    """Exercise sourced definition values and nearby decorative-date counterexamples."""
    from unittest.mock import patch
    samples = []
    def check(want, line, sources):
        for match in ISO_DATE.finditer(line):
            samples.append((want, _normative_epoch_date(line, match, sources)))
    for epoch in ("1900-01-01", "1970-01-01", "2000-02-29"):
        parsed = date.fromisoformat(epoch)
        body = ("timerX-Threshold The field counts UTC seconds in 10 ms units since 00:00:00 on "
                + str(parsed.day) + " " + parsed.strftime("%B") + ", " + str(parsed.year) + ".")
        source = {"spec_id": "99.001 Release 20", "locator": "§1.2 timerX-Threshold field description",
                  "body": body, "sha256": hashlib.sha256(body.encode()).hexdigest()}
        receipt = {"outcome": "confirmed", "spec_id": source["spec_id"], "locator": source["locator"],
                   "verbatim": body, "verbatim_sha256": source["sha256"]}
        line = "timerX threshold는 " + epoch + " UTC를 기준으로 10 ms 단위입니다. [TS 99.001 §1.2]"
        record = {"external_normative_source_bodies": [source], "web_verification": [receipt]}
        path = PROJECT_ROOT / "docs/common/epoch-example.md"
        with patch.object(Path, "read_text", return_value=json.dumps(record)):
            _normative_epoch_sources.cache_clear()
            sources = _normative_epoch_sources(path)
            check(True, line, sources)
            check(True, line.replace("10 ms", "**10 ms**"), sources)
            check(True, line.replace("timerX threshold", "timerXThreshold"), sources)
            for field in ("X threshold", "timerX", "threshold", "The field", "UTC seconds", "x"):
                check(False, line.replace("timerX threshold", field), sources)
            check(False, line.replace("[TS 99.001 §1.2]", "[TS 99.001 §9.9] [TS 99.002 §1.2]"), sources)
            check(False, line.replace("[TS 99.001 §1.2]", "[TS 99.001 §9.9; TS 99.002 §1.2]"), sources)
            unrelated_unit = body.replace("10 ms", "20 ms").removesuffix(".") + ", compared with 10 ms units of another parameter."
            check(False, line, (dict(source, body=unrelated_unit),))
            for changed in (line.replace(epoch, "2026-10-28"), line.replace(epoch, "2001-02-29"),
                            line.replace("10 ms", "20 ms"), line.replace("UTC", "local"),
                            line.replace("timerX", "unknown"), line.replace("99.001", "99.002"),
                            line.replace("§1.2", "§1.3"), line.replace("[TS 99.001 §1.2]", ""),
                            "확인 시각은 " + epoch + " UTC입니다. [TS 99.001 §1.2]",
                            "Epoch: " + epoch + " UTC. [TS 99.001 §1.2]"):
                check(False, changed, sources)
            check(False, line, ())
        for replacement in (dict(source, sha256="0" * 64), dict(source, body=body + " changed")):
            changed = dict(record, external_normative_source_bodies=[replacement])
            with patch.object(Path, "read_text", return_value=json.dumps(changed)):
                _normative_epoch_sources.cache_clear()
                check(False, line, _normative_epoch_sources(path))
        for replacement in (dict(receipt, outcome="failed"), dict(receipt, spec_id="99.002"),
                            dict(receipt, verbatim_sha256="0" * 64), dict(receipt, verbatim=body + " changed")):
            with patch.object(Path, "read_text", return_value=json.dumps(dict(record, web_verification=[replacement]))):
                _normative_epoch_sources.cache_clear()
                check(False, line, _normative_epoch_sources(path))
        for raw in ('{"web_verification":[],"web_verification":[]}', '{"external_normative_source_bodies":null}'):
            with patch.object(Path, "read_text", return_value=raw):
                _normative_epoch_sources.cache_clear()
                check(False, line, _normative_epoch_sources(path))
    _normative_epoch_sources.cache_clear()
    failures = sum(want != got for want, got in samples)
    print(f"epoch definition counterexamples: {len(samples)} cases, {failures} mismatches")
    return 1 if failures else 0


def _code_spans(line: str) -> list[tuple[int, int]]:
    """Match equal-width inline delimiters; escaped opening ticks remain prose."""
    runs = list(BACKTICK_RUN.finditer(line))
    by_width = {}
    for position, run in enumerate(runs):
        by_width.setdefault(len(run.group()), []).append(position)
    spans = []
    index = 0
    while index < len(runs):
        opening = runs[index]
        start = opening.start()
        while start > 0 and line[start - 1] == "\\":
            start -= 1
        if (opening.start() - start) % 2:
            index += 1
            continue
        same_width = by_width[len(opening.group())]
        next_position = bisect_right(same_width, index)
        if next_position == len(same_width):
            index += 1
            continue
        closing = same_width[next_position]
        spans.append((opening.start(), runs[closing].end()))
        index = closing + 1
    return spans


def _in_spans(idx: int, spans: list[tuple[int, int]]) -> bool:
    return any(s <= idx < e for s, e in spans)


def _first_cell_range(line: str) -> tuple[int, int] | None:
    """표 행이면 첫 데이터 셀(날짜 열) 의 [start,end) 범위. 아니면 None."""
    stripped = line.lstrip()
    if not stripped.startswith("|"):
        return None
    # '|' 위치들
    bars = [i for i, ch in enumerate(line) if ch == "|"]
    if len(bars) < 2:
        return None
    # 첫 셀 = bars[0]+1 .. bars[1]
    return (bars[0] + 1, bars[1])


def _cell_at(line: str, idx: int) -> str:
    """표 행이면 idx 가 속한 셀 텍스트, 아니면 줄 전체 (면제 판정의 구조 단위)."""
    stripped = line.lstrip()
    if not stripped.startswith("|"):
        return line
    bars = [i for i, ch in enumerate(line) if ch == "|"]
    for a, b in zip(bars, bars[1:]):
        if a < idx < b:
            return line[a + 1:b]
    return line


def _token_at(line: str, idx: int) -> str:
    """idx 를 포함하는 공백구분 토큰."""
    start = idx
    while start > 0 and not line[start - 1].isspace():
        start -= 1
    end = idx
    while end < len(line) and not line[end].isspace():
        end += 1
    return line[start:end]


def scan_file(path: Path) -> tuple[list[dict], list[dict]]:
    """(D-01 위반, D-02 advisory) 반환. 각 항목 = {"key": 라인번호-비의존 키, "display": 표시문자열}."""
    d01: list[dict] = []
    d02: list[dict] = []
    if FILE_ALLOW.search(path.name):
        return d01, d02
    rel_str = str(path.relative_to(PROJECT_ROOT))
    if any(rel_str == a or (a.endswith("/") and rel_str.startswith(a)) for a in PATH_ALLOW):
        return d01, d02
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"문서 읽기 실패: {rel_str}: {exc}") from exc

    rel = path.relative_to(PROJECT_ROOT)
    fence_char, fence_width = "", 0
    # 허용 섹션 스택: (heading_level, allowed_bool)
    stack: list[tuple[int, bool]] = []

    for i, line in enumerate(lines, 1):
        # CommonMark: a close fence uses the same character and at least the opening width.
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence_char:
            if (marker and marker[1][0] == fence_char
                    and len(marker[1]) >= fence_width and not marker[2].strip()):
                fence_char, fence_width = "", 0
            continue
        if marker and (marker[1][0] != "`" or "`" not in marker[2]):
            fence_char, fence_width = marker[1][0], len(marker[1])
            continue

        # 헤딩 처리 → 허용섹션 스택 갱신
        hm = re.match(r"^(#+)\s+(.*)", line)
        if hm:
            level = len(hm.group(1))
            text = hm.group(2)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, bool(ALLOW_SECTION.search(text))))
            # 헤딩 라인 자체도 날짜 있으면 검사 대상 (Appendix 헤딩이면 허용)
        allowed_section = any(a for _, a in stack)

        if allowed_section:
            continue
        if DATE_KEY.match(line):
            continue

        spans = _code_spans(line)
        first_cell = _first_cell_range(line)

        # D-01 ISO 날짜
        for m in ISO_DATE.finditer(line):
            idx = m.start()
            if _in_spans(idx, spans):
                continue
            if first_cell and first_cell[0] <= idx < first_cell[1]:
                continue  # changelog 날짜 열
            tok = _token_at(line, idx)
            if "/" in tok or PATH_EXT.search(tok):
                continue  # 파일명/경로
            if SCHEDULE_MARK.search(_cell_at(line, idx)) or DATE_SPAN.search(line):
                continue  # 날짜가 곧 데이터 (외부 일정 약속 / 실측 기간)
            if _normative_epoch_date(line, m, _normative_epoch_sources(path)):
                continue  # 규범 원문과 값·단위·매개변수·출처가 연결된 기준시각 상수
            snippet = line.strip()
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            # line·start·end 는 기준선 키에 들어가지 않는다. 정리 도구(clean_doc_bodies.py)가
            # 이 위반 날짜만 고치고 같은 줄의 허용 날짜는 건드리지 않도록 자리를 알려 준다.
            d01.append({
                "key": f"{rel}|{m.group(0)}|{snippet}",
                "display": f"{rel}:{i} — 본문 날짜 '{m.group(0)}': {snippet}",
                "line": i,
                "start": m.start(),
                "end": m.end(),
            })

        # D-02 버전 라벨 (advisory)
        for m in VER_LABEL.finditer(line):
            idx = m.start()
            if _in_spans(idx, spans):
                continue
            tok = _token_at(line, idx)
            if "/" in tok or PATH_EXT.search(tok):
                continue
            low = line.lower()
            if any(k in low for k in ("owl:version", "versioninfo", "versioniri",
                                      "priorversion", "semver", "schema_version",
                                      "__version__")):
                continue
            snippet = line.strip()
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            d02.append({
                "key": f"{rel}|{m.group(0)}|{snippet}",
                "display": f"{rel}:{i} — 본문 버전라벨 '{m.group(0)}': {snippet}",
            })

    return d01, d02


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true",
                    help="baseline 밖 신규 D-01 위반 1건+ → exit 1")
    ap.add_argument("--write-baseline", action="store_true",
                    help="현재 D-01 위반 전체를 baseline JSON 으로 동결 (명시 실행만, 자동 갱신 금지)")
    ap.add_argument("--show", type=int, default=40, help="각 카테고리 표시 최대 줄 수")
    ap.add_argument("--selftest", action="store_true", help="규범 기준시각 정의 반증만 메모리에서 실행")
    args = ap.parse_args()
    if args.selftest:
        return _selftest_epochs()

    all_d01: list[dict] = []
    all_d02: list[dict] = []
    failures = []
    for p in sorted(DOCS_DIR.rglob("*.md")):
        try:
            d01, d02 = scan_file(p)
        except RuntimeError as exc:
            failures.append(str(exc))
            continue
        all_d01.extend(d01)
        all_d02.extend(d02)
    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    if args.write_baseline:
        BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE_PATH,
            {"description": "audit_doc_inline_dates D-01 레거시 동결 키 (파일|날짜|snippet). "
                            "신규 위반만 --strict 차단. 갱신은 --write-baseline 명시 실행만.",
             "keys": sorted({v["key"] for v in all_d01})})
        print(f"baseline 동결: D-01 {len(all_d01)}건 → {BASELINE_PATH.relative_to(PROJECT_ROOT)}")
        return 0

    baseline: set[str] = set()
    if BASELINE_PATH.exists():
        baseline = set(json.loads(BASELINE_PATH.read_text())["keys"])
    new_d01 = [v for v in all_d01 if v["key"] not in baseline]

    print("=" * 70)
    print("audit_doc_inline_dates — docs 본문 inline 날짜/버전라벨")
    print("=" * 70)
    print(f"\n[D-01 BLOCKING] 본문 prose ISO 날짜: 총 {len(all_d01)}건 "
          f"(baseline 동결 {len(all_d01) - len(new_d01)} / 신규 {len(new_d01)})")
    for v in new_d01[: args.show]:
        print(f"  🔴 NEW {v['display']}")
    if len(new_d01) > args.show:
        print(f"  ... +{len(new_d01) - args.show}건")

    print(f"\n[D-02 ADVISORY] 본문 버전라벨 vN.N: {len(all_d02)}건 (보고만)")
    for v in all_d02[: args.show]:
        print(f"  🟡 {v['display']}")
    if len(all_d02) > args.show:
        print(f"  ... +{len(all_d02) - args.show}건")

    print(f"\n신규 D-01 {len(new_d01)}건 / 동결 {len(all_d01) - len(new_d01)}건 / D-02 advisory {len(all_d02)}건")
    if args.strict and new_d01:
        print("🔴 신규 D-01 위반으로 게이트 차단 (exit 1) — 날짜는 changelog 날짜 열/Appendix/audit_trail 로 이동")
        return 1
    print("✅ 신규 위반 0건" if not new_d01 else "🟡 신규 위반 있음 (report 모드)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
