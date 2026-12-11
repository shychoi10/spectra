#!/usr/bin/env python3
"""10_normalize_threads.py — Phase-0 Transformation: 추출 스레드 → 정규 레코드 (WG 루트)

Phase-0 의 마지막 단계. `derived` 슬롯의 스레드(Subject-only draft, 메시지-내부 정제까지)를
Phase-1(KG)·Phase-2(VDB)가 소비할 **코퍼스-수준 정규 레코드**로 변환한다. 결정적·무 LLM.

작업(README §N1~N3, 사용자 확정 정책):
  N1 over-merge = 플래그-only(하드분리 X). generic 제목 + 큰 시간갭 + 다중 archive + 비-deliverable
     스레드를 overmerge_suspect 자문 속성으로 표시하되 병합은 유지(보수, under-merge 선호).
     판별자는 측정 근거로 도출(임의 임계값 아님): with_meeting 스레드 max_gap ≥90d=1·≥180d=0
     → 90d 는 정당 bracket 스레드가 실질적으로 끝나는 측정된 경계; deliverable_anchor(Rel-NN/spec-ref/
     WF/SR/LS/draft)는 합법 장기 단일-산출물 lineage(Draft SR for Rel-17 …)를 보호.
  N1 dedup = within-thread byte-identical 만(보수). (sender,subject,date,body) 완전동일 반복만 제거,
     duplicate_archive_codes 로 provenance 보존(무손실). cross-thread 동일은 제거 X(맥락모호).
  N2 정규 스키마 = 현 12+10키 동결 + D-앵커 정규형 가산(meeting_anchors/spec_anchors/participant_keys).
     spec_anchors 는 part suffix 를 보존한 문서 단위 정규형(38.521-1 ≠ 38.521-3; bare 는 family 언급에만).
     부 번호는 정본 TS/TR 목록(load_spec_catalog)에 있는 것만 인정하고, 없는 부 번호는 주 번호로 떨어뜨린다.
  N3 masking/결측 리포트 = 이메일 마스킹·빈 본문·round_num 충전율 등 측정치 정착.

산출: data/corpus/tsg/RAN/email/{wg}/{threads.jsonl, manifest.json, masking_missing_report.json}

Spec: docs/tsg/RAN/email/RAN1/phase-0/README.md (Transformation N1/N2/N3)
Ontology: ontology/schema/tdoc-ontology.ttl (E층 앵커 L⊆E×D 가 meeting_anchors/spec_anchors 소비)
Cycle: 해당 없음
배경: 추출 스레드는 이미 매우 깨끗(실측: over-merge 하드신호 0·within-dup 3건)하여 본 단계는
      경계 재작성이 아니라 스키마 정규화 + D-앵커 정규화 + 리포팅이 본질.
사용: python3 scripts/tsg/RAN/email/common/phase-0/10_normalize_threads.py --wg RAN1
LLM 호출: 없음 (순수 결정적 변환)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import fcntl
import shutil
import tempfile
from pathlib import Path
from io import BytesIO
from datetime import datetime, timezone

from common import WG_LIST_NAMES, WORKSPACE_ROOT, ARCHIVE_CODE_RE, axis, derived_path, unit_path, load_draft_thread

sys.path.insert(0, str(WORKSPACE_ROOT / 'scripts' / 'common' / 'common'))
from atomic_io import write_json_atomic

SCHEMA_VERSION = "1.0.0"

# --- D-앵커 / over-merge 판별 정규식 (characterize_overmerge.py 와 동일 어휘) ---
BRACKET_ID_PATTERN = re.compile(r"\[([^\]]+)\]")
MEETING_TOKEN_RE = re.compile(
    r"(?:ran\d?#)?(\d{2,3}(?:bis|ter|b)?(?:[-_]?e)?|ah[-_]?\w+)", re.IGNORECASE
)
# 회의 앵커 씨앗 문법: 회의 번호는 '#' · 'RANx' · 'Rx-' · AT/Pre/Post/Ext 접두 뒤나 단어의
# 머리에서만 읽고, 뒤에 숫자나 '.숫자'가 이어지면 회의가 아니다. 접두 없이 'NN_낱말' 꼴인
# 것은 RAN3 CB 주제 번호(24_Email024 · 1304_IAB)나 토론 번호(119_RxTxMeasureReport)다.
# MEETING_TOKEN_RE 처럼 토큰 어디서든 찾으면 [TS38.331]→38 · [R1-2101234]→210 ·
# [RP-201234]→201 · [NR15]→15 처럼 표준·문서·릴리스 번호의 숫자 조각이 회의 번호가 된다.
# 'RANx' 의 WG 숫자는 뒤에 구분자가 올 때만 떼어 낸다('RAN112' 를 RAN1 의 12 로 읽지 않는다).
# 'Rx-' 뒤의 번호는 2~3자리일 때만 회의다(R2-104 · R2-105bis; R2-1905412 는 Tdoc).
# 'Offline#NNN' 은 RAN2 오프라인 토론 번호라 '#' 접두로 읽지 않는다.
# 접두 없는 머리 태그의 '_e' 는 뒤에 '-' 가 이어질 때만 회의 접미다(100b_e-Prep-…).
# RAN3 CB 주제 번호는 '98_E' · '98_Email' 처럼 '_E' 로 끝나거나 낱말이 붙는다.
_MEETING_NUM = r"(\d{2,3}(?:bis|ter|b)?(?:[-_]?e(?![a-z]))?)(?!\d)(?!\.\d)"
_BARE_MEETING_NUM = r"(\d{2,3}(?:bis|ter|b)?(?:-?e(?![a-z])|_e(?=-))?)(?!\d)(?!\.\d)(?!_[a-z])"
MEETING_REF_RE = re.compile(
    r"(?:\bran\s*(?:\d(?=[\s_#-]))?[\s_#-]*|\bran\s*#\s*\d[-_]|\br\d[-_]"
    r"|\b(?:att?|pre|post|ext)[-_ ]?|(?<!offline)(?<!offline )#\s*)" + _MEETING_NUM
    + r"|(?<![\w.#-])" + _BARE_MEETING_NUM
    + r"|\b(?:nr[-_ ]?|lte[-_ ]?)?(ah[-_]?\w+)",
    re.IGNORECASE,
)
SPEC_REF_RE = re.compile(r"\b3[0-9]\.\d{3}\b")  # family base: over-merge deliverable signal + anchor base set
# 앵커 정규형 = part suffix 보존 (TS 38.101-1 / 38.521-3 / 37.717-31-11 은 각각 별개 문서).
# 좌측: 숫자·점 직전 금지("2038.101" 차단, "TS38.101" 허용) · suffix: 1~2자리 반복.
# 각 suffix 뒤에 단어문자(\w)나 ".숫자"가 오면 part 가 아니다 — 절 참조(38.214-5.2.2.2.3),
# 스펙 범위(38.212-38.213), 표 붙음(38.521-15G_V2X), URL 인코딩(38.717-2D02), 초안 라벨(38.872-0y)
# 이 전부 이 경로로 걸러지고 base 만 남는다.
# 단 "_" 와 "v+숫자"(판 표기)는 단어문자여도 경계로 본다 — 파일명 "37.716-11-11_V0.1.0" ·
# "38.719-01-01_CA" · "37.716-41-22v0.1.0" 에서 사슬 끝이 막혀 실재하지 않는 중간 부 번호
# (37.716-11 · 38.719-01) 로 잘리던 것을 막는다. 저자 본문에 적힌 부 번호 자체의 실재 여부
# (예: 본문 "TS 38.214-01")는 구문으로 판정할 수 없어 이 정규식의 범위 밖이고, 아래 어휘 검사
# (load_spec_catalog · demote_unattested_part)가 맡는다.
SPEC_ANCHOR_RE = re.compile(
    r"(?<![\d.])(3[0-9]\.\d{3}(?:-\d{1,2}(?!(?![vV]\d)[^\W_]|\.\d))*)(?!(?![vV]\d)[^\W_])"
)

# deliverable_anchor = 합법 장기 단일-산출물 lineage 를 over-merge 플래그에서 보호하는 신호.
_DELIVERABLE_RES = [
    re.compile(r"\brel[-\s]?\d+\b", re.IGNORECASE),   # Rel-17, Rel 16
    re.compile(r"\br\d{2}\b", re.IGNORECASE),         # R17
    SPEC_REF_RE,                                       # 38.213
    re.compile(r"\bwf\b|way\s*forward", re.IGNORECASE),
    re.compile(r"\bsr\b|status\s*report", re.IGNORECASE),
    re.compile(r"\bls\b|liaison", re.IGNORECASE),
    re.compile(r"\bdraft\b", re.IGNORECASE),
]

# --- 부 번호 실재성 어휘 ---
# 본문의 부 번호(38.214-01 처럼 구문상 part 꼴)가 실재하는 문서인지는 정규식으로 알 수 없다.
# 정본 = 3GPP 공식 명세 목록(List of Specifications 내려받기, data/inventory/RAN) — 전 시리즈의 TS/TR 번호를
# 부 번호까지 낱낱이 싣는다. 이 목록보다 늦게 생긴 번호를 놓치지 않도록, 형식 트랙 Phase-1 이 Tdoc 목록에서
# 확인한 명세 번호(specs.jsonld, 전 WG)를 더한다. 둘 다 이메일 앵커와 무관하게 만들어진 원본 자료이라 순환이 없다.
# 그래프의 Spec 허브는 이 앵커로 만들어지므로 어휘로 쓰지 않는다(자기 자신을 비준하게 된다).
# 공식 목록을 읽지 못하면 검사를 끄고(종전 동작) 경고만 낸다 — 보조 원본 자료만으로는 실재 부 번호를 다수 놓친다.
SPEC_INVENTORY_DIR = WORKSPACE_ROOT / "data" / "inventory" / "RAN"
SPEC_INVENTORY_GLOB = "List_of_Specifications_*.xlsx"
SPEC_INVENTORY_HEADER = "Spec number"
_CATALOG_NUM_RE = re.compile(r"^\d{2}\.\d{3}(?:-\d{1,2})*$")


def _rel(path) -> str:
    try:
        return str(path.relative_to(WORKSPACE_ROOT))
    except ValueError:
        return str(path)


def load_spec_catalog(inventory_dir=None, phase1_dir=None):
    """부 번호 검사용 명세 번호 어휘. (frozenset | None, provenance dict) 를 돌려준다.

    None = 공식 목록을 읽지 못함 → 호출부는 검사 없이 종전대로 동작한다(경고는 여기서 낸다).
    공식 목록 파일은 이름의 날짜가 가장 늦은 것 하나를 쓴다. 첫 열 머리가 SPEC_INVENTORY_HEADER 가
    아니면 형식이 바뀐 것이므로 읽지 못한 것으로 본다(엉뚱한 열을 어휘로 삼지 않는다).
    """
    inventory_dir = SPEC_INVENTORY_DIR if inventory_dir is None else inventory_dir
    if phase1_dir is None:
        phase1_dir = axis.tree_path("ontology_instances", tsg="RAN", track="formal", phase=1,
                                    root=WORKSPACE_ROOT)
    prov = {"primary": None, "supplements": [], "numbers": 0, "status": "unavailable"}

    def _off(reason):
        prov["reason"] = reason
        print(f"⚠ 명세 번호 어휘를 읽지 못함({reason}) — 부 번호 실재성 검사 없이 진행한다", file=sys.stderr)
        return None, prov

    files = sorted(inventory_dir.glob(SPEC_INVENTORY_GLOB)) if inventory_dir.is_dir() else []
    if not files:
        return _off(f"{_rel(inventory_dir)}/{SPEC_INVENTORY_GLOB} 없음")
    xlsx = files[-1]
    try:
        import openpyxl
        primary_bytes = xlsx.read_bytes()
        wb = openpyxl.load_workbook(BytesIO(primary_bytes), read_only=True)
        try:
            rows = wb.worksheets[0].iter_rows(values_only=True)
            header = next(rows, None)
            if not header or str(header[0]).strip() != SPEC_INVENTORY_HEADER:
                return _off(f"{_rel(xlsx)} 첫 열 머리 {header[0] if header else None!r} ≠ {SPEC_INVENTORY_HEADER!r}")
            known = {str(r[0]).strip() for r in rows if r and r[0] is not None}
        finally:
            wb.close()
    except Exception as exc:  # noqa: BLE001 — 어떤 읽기 실패든 검사를 끄는 쪽으로 간다
        return _off(f"{_rel(xlsx)} 읽기 실패: {type(exc).__name__}: {exc}")
    known = {n for n in known if _CATALOG_NUM_RE.match(n)}
    if not known:
        return _off(f"{_rel(xlsx)} 에 명세 번호 0건")
    prov["primary"] = {"path": _rel(xlsx), "sha256": hashlib.sha256(primary_bytes).hexdigest(), "numbers": len(known)}
    for jl in sorted(phase1_dir.glob("*/specs.jsonld")) if phase1_dir.is_dir() else []:
        try:
            supplement_bytes = jl.read_bytes()
            document = json.loads(supplement_bytes.decode('utf-8'))
            if not isinstance(document, dict) or not isinstance(document.get('@graph', []), list):
                raise ValueError('보조 어휘는 @graph 목록을 가진 객체여야 합니다')
            graph = document.get('@graph', [])
            if any(not isinstance(g, dict) for g in graph):
                raise ValueError('보조 어휘 @graph 항목은 객체여야 합니다')
            nums = {g['tdoc:specNumber'] for g in graph if isinstance(g.get('tdoc:specNumber'), str)
                    and _CATALOG_NUM_RE.fullmatch(g['tdoc:specNumber'])}
        except (OSError, ValueError) as exc:
            print(f"⚠ 보조 어휘 {_rel(jl)} 읽기 실패({type(exc).__name__}) — 공식 목록만으로 검사한다",
                  file=sys.stderr)
            continue
        prov["supplements"].append({"path": _rel(jl), "sha256": hashlib.sha256(supplement_bytes).hexdigest(), "numbers": len(nums),
                                    "added": len(nums - known)})
        known |= nums
    prov["numbers"] = len(known)
    prov["status"] = "active"
    return frozenset(known), prov


def demote_unattested_part(form: str, catalog) -> str:
    """부 번호 꼴 `form` 을 어휘로 검사한다. 있으면 그대로, 없으면 어휘에 있는 가장 긴 앞부분으로,
    그것도 없으면 주 번호(3N.NNN)로 떨어뜨린다. catalog=None(어휘 없음)이면 그대로 둔다."""
    if catalog is None or "-" not in form or form in catalog:
        return form
    cur = form
    while "-" in cur:
        cur = cur.rsplit("-", 1)[0]
        if "-" not in cur or cur in catalog:
            return cur
    return cur


OVERMERGE_GAP_DAYS = 90  # 측정 근거: with_meeting 스레드 max_gap ≥90d=1·≥180d=0 (정당 bracket 스레드 경계)


def parse_iso(s):
    """ISO 문자열 → tz-naive UTC datetime (혼합 tz 정규화)."""
    if not s or not isinstance(s, str):
        return None
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, OverflowError):
        return None
    return dt


def has_meeting_bracket(subject: str) -> bool:
    for b in BRACKET_ID_PATTERN.findall(subject or ""):
        if MEETING_TOKEN_RE.search(b):
            return True
    return False


def has_deliverable_anchor(subject: str) -> bool:
    s = subject or ""
    return any(rx.search(s) for rx in _DELIVERABLE_RES)


def meeting_anchors_from_brackets(bracket_ids) -> list:
    """bracket_ids 의 회의 토큰을 정규형으로 추출 (L⊆E×D 의 meeting 앵커 씨앗)."""
    # 회의 접미 '_e' 는 '-e' 로 맞춰 낸다. phase-3 앵커 생성기는 회의 키를 '-e' 꼴로만 읽고,
    # 예전에 저장된 스레드의 '98_e' 씨앗은 RAN3 CB 주제 번호(98_Email)에서 나온 것이라
    # 소비 쪽이 '_e' 를 받게 하면 그 거짓 씨앗이 회의 키가 된다.
    out = []
    for b in bracket_ids or []:
        m = MEETING_REF_RE.search(b or "")
        if m:
            tok = next(g for g in m.groups() if g).lower()
            if tok[0].isdigit():
                tok = tok.replace("_e", "-e")
            out.append(tok)
    return sorted(set(out))


def spec_anchors_from_refs(spec_refs, subject, messages=(), catalog=None, demoted=None) -> list:
    """spec_refs + subject 에서 TS/TR 번호를 정규형으로 (노이즈 제거) — part suffix 보존.

    base 집합 = SPEC_REF_RE(\\b3N.NNN\\b) 가 spec_refs + subject 에서 찾는 family 번호(기존과 동일 범위).
    각 base 에 대해 스레드 원문(subject + 메시지 subject/body_original)에서
    SPEC_ANCHOR_RE 로 suffix 형태(38.101-1, 37.717-31-11 …)를 복원한다. suffix 형태가 하나라도 있으면
    suffix 형태만 앵커로 내고 bare family 는 내지 않는다(multi-part family 에 "TS 38.101" 이라는 문서는
    없으므로 bare 는 part 를 잃은 절단형); suffix 형태가 전혀 없으면 bare 를 그대로 낸다(family 언급).
    같은 규칙을 재귀 적용해 더 긴 part 형태의 접두 형태(37.717-31 ← 37.717-31-11)도 제외한다.
    08_build_threads.py 의 SPEC_RE 는 suffix 를 한 단계만 저장하므로 두 단계 part 는 메시지 텍스트에서 복원.
    catalog(load_spec_catalog)가 주어지면 복원한 부 번호를 어휘로 검사해, 없는 부 번호는
    demote_unattested_part 로 떨어뜨린 뒤 위 규칙을 적용한다. demoted 가 list 면 (원형, 결과) 를 덧붙인다.

    ## Changelog
    - suffix 절단 결함 수정: 종전 \\b3N.NNN\\b findall 이 part suffix 를 삭제해 로더가 family stub 허브에
      결합하던 문제. base 집합·노이즈 제거 범위는 종전과 동일, suffix 만 보존.
    - suffix 복원 입력에서 spec_refs 제외: 절 참조·스펙 범위·표 붙음이 잘린 토큰으로 남아 part 로
      오인되던 오탐 클래스 제거(원문 문맥에서만 복원).
    - 부 번호 어휘 검사 추가: 본문에 적힌 실재하지 않는 부 번호가 앵커가 되던 클래스 제거.
    """
    base = set()
    for r in spec_refs or []:
        for m in SPEC_REF_RE.findall(str(r)):
            base.add(m)
    for m in SPEC_REF_RE.findall(subject or ""):
        base.add(m)
    if not base:
        return []
    # suffix 복원 입력에 spec_refs 를 넣지 않는다: 08_build_threads.py 의 SPEC_RE 가 이미 문맥을 버리고
    # 자른 토큰이라("38.214-5.2.2.2.3" → "38.214-5") 절 참조를 part 로 오인하게 만든다. 문맥이 남아 있는
    # 원문(subject + 메시지 subject/body_original)에서만 복원한다 — 08 이 스캔한 텍스트의 상위집합.
    parts = [subject or ""]
    for msg in messages or ():
        parts.append(msg.get("subject") or "")
        parts.append(msg.get("body_original") or "")
    found = set()
    for f in sorted(set(SPEC_ANCHOR_RE.findall("\n".join(parts)))):
        g = demote_unattested_part(f, catalog)
        if g != f and demoted is not None:
            demoted.append((f, g))
        found.add(g)
    out = set()
    for b in sorted(base):
        suffixed = {f for f in found if f.startswith(b + "-")}
        out.update(suffixed if suffixed else {b})
    # 같은 스레드에 더 긴 part 형태가 있으면 그 접두 형태는 part 를 잃은 절단형이므로 제외
    return sorted(f for f in out if not any(g.startswith(f + "-") for g in out))


def display_name(participant: str) -> str:
    """'Name <address>'에서 표시명 'Name'을 추출한다."""
    s = participant or ""
    if "<" in s:
        s = s.split("<", 1)[0]
    return s.strip().strip('"').strip()


def participant_key(participant: str) -> str:
    """표시명 정규화 키 = lowercase + 공백 collapse. 동명이인 = 알려진 한계(자동 병합/분리 없음)."""
    nm = display_name(participant).lower()
    return re.sub(r"\s+", " ", nm).strip()


def dedup_messages(messages):
    """within-thread byte-identical dedup (보수). (sender,subject,date,body) 완전동일 반복만 제거.
    keep-first, 제거분의 archive_code 를 kept 메시지 duplicate_archive_codes 로 보존(무손실)."""
    seen = {}
    kept = []
    removed = 0
    for m in messages or []:
        k = (
            m.get("sender_raw", ""),
            m.get("subject", ""),
            m.get("date_parsed", ""),
            m.get("body_original", ""),
        )
        if k in seen:
            removed += 1
            keeper = seen[k]
            dup_codes = keeper.setdefault("duplicate_archive_codes", [])
            ac = m.get("archive_code")
            if ac is not None:
                dup_codes.append(ac)
        else:
            mm = dict(m)
            seen[k] = mm
            kept.append(mm)
    return kept, removed


def build_record(d: dict, catalog=None, demoted=None) -> tuple:
    """정규 레코드 1건 빌드. (record, n_in, n_out, n_removed, overmerge_suspect, leak_count, empty_body) 반환.
    catalog · demoted 는 spec_anchors_from_refs 로 그대로 넘긴다."""
    msgs_in = d.get("messages", []) or []
    n_in = len(msgs_in)
    kept, removed = dedup_messages(msgs_in)
    n_out = len(kept)

    subject = d.get("subject", "") or d.get("thread_key", "")
    bracket_ids = d.get("bracket_ids", []) or []
    spec_refs = d.get("spec_refs", []) or []
    archive_codes = d.get("archive_codes", []) or []
    participants = d.get("participants", []) or []

    # over-merge 신호 (플래그-only, 4조건 AND)
    dates = sorted(x for x in (parse_iso(m.get("date_parsed")) for m in kept) if x)
    max_gap = 0.0
    if len(dates) >= 2:
        max_gap = max(
            (dates[i + 1] - dates[i]).total_seconds() / 86400.0
            for i in range(len(dates) - 1)
        )
    mbracket = has_meeting_bracket(subject)
    deliverable = has_deliverable_anchor(subject)
    n_arch = len(set(archive_codes))
    overmerge_suspect = (
        (not mbracket)
        and (max_gap >= OVERMERGE_GAP_DAYS)
        and (n_arch >= 2)
        and (not deliverable)
    )

    # 참여자 정규화 키 (표시명 기반)
    pkeys = sorted({participant_key(p) for p in participants if participant_key(p)})

    # masking/결측 카운트
    leak = sum(1 for p in participants if "[log in to unmask]" not in (p or "") and "@" in (p or ""))
    empty_body = sum(1 for m in kept if not (m.get("body_original") or "").strip())

    record = {
        # --- 동결 스키마 (12 thread-level 키 유지) ---
        "thread_key": d.get("thread_key"),
        "wg": d.get("wg"),
        "subject": d.get("subject"),
        "total_messages": n_out,            # dedup 반영된 보존 메시지 수
        "earliest_date": d.get("earliest_date"),
        "latest_date": d.get("latest_date"),
        "participants": participants,
        "participant_count": d.get("participant_count"),
        "archive_codes": archive_codes,
        "bracket_ids": bracket_ids,
        "spec_refs": spec_refs,
        "messages": kept,
        # --- 가산: D-앵커 정규형 (L⊆E×D 소비) ---
        "meeting_anchors": meeting_anchors_from_brackets(bracket_ids),
        "spec_anchors": spec_anchors_from_refs(spec_refs, subject, kept, catalog, demoted),
        "participant_keys": pkeys,
        # --- 가산: over-merge 자문 신호 (플래그-only) ---
        "overmerge_suspect": overmerge_suspect,
        "overmerge_signals": {
            "meeting_bracket": mbracket,
            "deliverable_anchor": deliverable,
            "max_gap_days": round(max_gap, 1),
            "n_archives": n_arch,
        },
        # --- 가산: dedup 회계 (무손실 추적) ---
        "messages_in": n_in,
        "dedup_removed": removed,
    }
    return record, n_in, n_out, removed, overmerge_suspect, leak, empty_body


class NormalizationRecoveryError(RuntimeError):
    """게시와 복구가 함께 실패하여 백업을 유지해야 하는 상태."""


def _source_thread(path, wg, seen_ids):
    value = load_draft_thread(path, wg)
    if value is None:
        return None
    if (not isinstance(value.get('subject'), str)
            or type(value.get('total_messages')) is not int
            or value['total_messages'] != len(value['messages'])):
        raise ValueError(f'스레드 WG·구조·메시지 수가 다릅니다: {path}')
    for name in ('participants', 'archive_codes', 'bracket_ids', 'spec_refs'):
        if not isinstance(value.get(name), list) or any(not isinstance(v, str) for v in value[name]):
            raise ValueError(f'스레드 {name} 문자열 목록이 다릅니다: {path}')
    if type(value.get('participant_count')) is not int or value['participant_count'] != len(value['participants']):
        raise ValueError(f'스레드 참여자 수가 다릅니다: {path}')
    for name in ('earliest_date', 'latest_date'):
        date = value.get(name)
        if date is not None and (not isinstance(date, str) or parse_iso(date) is None):
            raise ValueError(f'스레드 {name} 날짜 형식이 다릅니다: {path}')
    for index, message in enumerate(value['messages']):
        identity = message.get('msg_id')
        if (not isinstance(identity, str) or not identity or identity in seen_ids
                or type(message.get('index')) is not int or message['index'] != index):
            raise ValueError(f'스레드 메시지 신원·순서가 다릅니다: {path}')
        seen_ids.add(identity)
        for key in ('sender_raw', 'subject', 'date_str', 'body_original', 'archive_code'):
            if not isinstance(message.get(key), str):
                raise ValueError(f'메시지 {key} 문자열이 다릅니다: {path}')
        archive = ARCHIVE_CODE_RE.fullmatch(message['archive_code'])
        if not archive or not 1 <= int(archive.group(2)) <= 12:
            raise ValueError(f'메시지 archive_code가 다릅니다: {path}')
        date = message.get('date_parsed')
        if date is not None and (not isinstance(date, str) or parse_iso(date) is None):
            raise ValueError(f'메시지 날짜 형식이 다릅니다: {path}')
    return value


def _publish_generation(out_dir, work):
    """세 산출물을 모두 준비한 뒤 교체하고, 잡힌 실패는 역순 복구한다."""
    staged, installed = [], []
    for name in ('threads.jsonl', 'manifest.json', 'masking_missing_report.json'):
        target, source, backup = out_dir / name, work / name, work / ('previous-' + name)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f'정규 산출물 목적지가 일반 파일이 아닙니다: {target}')
        if target.exists():
            os.link(target, backup)
            source.chmod(target.stat().st_mode & 0o777)
        staged.append((target, source, backup if backup.exists() else None))
    try:
        for target, source, backup in staged:
            installed.append((target, backup))
            os.replace(source, target)
    except BaseException as original:
        errors = []
        for target, backup in reversed(installed):
            try:
                if backup is not None:
                    os.replace(backup, target)
                elif target.exists():
                    target.unlink()
            except BaseException as exc:
                errors.append(str(exc))
        if errors:
            raise NormalizationRecoveryError(f'정규 산출물 복구 실패; 백업 보존: {work}; {errors}') from original
        raise


def main():
    """반환값: 0 정상 · 1 입력/게시 오류. 잡힌 게시 실패는 기존 산출물을 복구한다."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", required=True, type=str.upper, choices=list(WG_LIST_NAMES))
    args = ap.parse_args()
    wg = args.wg

    threads_dir = derived_path(wg) / "threads"
    if threads_dir.is_symlink() or not threads_dir.is_dir():
        print(f"✗ [{wg}] 스레드 파일 없음: {threads_dir} — 08 을 먼저 돌린다. 산출물은 그대로 둔다.")
        return 1

    out_dir = unit_path(wg)
    if out_dir.is_symlink():
        print(f'✗ [{wg}] 정규 산출물 디렉토리가 심볼릭 링크입니다')
        return 1
    descriptor = os.open(threads_dir.parent, os.O_RDONLY)
    work, preserve = None, False
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        out_dir.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.normalize-', dir=out_dir))
        return _normalize(wg, threads_dir, out_dir, work)
    except NormalizationRecoveryError:
        preserve = True
        raise
    except (OSError, ValueError) as exc:
        print(f'✗ [{wg}] 정규화 입력/게시 오류: {exc}')
        return 1
    finally:
        try:
            if work is not None and not preserve:
                shutil.rmtree(work)
        finally:
            os.close(descriptor)


def _normalize(wg, threads_dir, out_dir, work):
    catalog, catalog_prov = load_spec_catalog()
    jsonl_path = out_dir / "threads.jsonl"
    tmp_path = work / 'threads.jsonl'

    n_threads = 0
    tot_in = tot_out = tot_removed = 0
    n_overmerge = 0
    tot_participant_inst = 0
    tot_leak = 0
    tot_empty_body = 0
    n_parse_fail = 0
    overmerge_samples = []
    n_demoted_threads = 0
    demoted_forms = {}

    seen_ids = set()
    with tmp_path.open("w", encoding="utf-8") as fh:
        for tf in sorted(threads_dir.glob('*.json')):
            d = _source_thread(tf, wg, seen_ids)
            if d is None:
                continue
            demoted = []
            rec, n_in, n_out, removed, om, leak, empty_body = build_record(d, catalog, demoted)
            if demoted:
                n_demoted_threads += 1
                for f, g in demoted:
                    demoted_forms[f"{f}→{g}"] = demoted_forms.get(f"{f}→{g}", 0) + 1
            fh.write(json.dumps(rec, ensure_ascii=False, allow_nan=False) + "\n")
            n_threads += 1
            tot_in += n_in
            tot_out += n_out
            tot_removed += removed
            tot_participant_inst += len(d.get("participants", []) or [])
            tot_leak += leak
            tot_empty_body += empty_body
            if om:
                n_overmerge += 1
                if len(overmerge_samples) < 30:
                    overmerge_samples.append({
                        "thread_key": (rec["thread_key"] or "")[:80],
                        "max_gap_days": rec["overmerge_signals"]["max_gap_days"],
                        "n_archives": rec["overmerge_signals"]["n_archives"],
                        "n_msgs": rec["total_messages"],
                    })

        fh.flush()
        os.fsync(fh.fileno())
    if not n_threads:
        raise ValueError('정규화할 유효 스레드가 없습니다')

    manifest = {
        "wg": wg,
        "schema_version": SCHEMA_VERSION,
        "source": f"{threads_dir.relative_to(WORKSPACE_ROOT)}/*.json",
        "output": str(jsonl_path.relative_to(WORKSPACE_ROOT)),
        "counts": {
            "threads": n_threads,
            "parse_failures": n_parse_fail,
            "messages_in": tot_in,
            "messages_out": tot_out,
            "dedup_removed": tot_removed,
            "overmerge_suspect_threads": n_overmerge,
            "spec_part_demoted_threads": n_demoted_threads,
        },
        "thread_schema": {
            "frozen_keys": [
                "thread_key", "wg", "subject", "total_messages", "earliest_date",
                "latest_date", "participants", "participant_count", "archive_codes",
                "bracket_ids", "spec_refs", "messages",
            ],
            "added_keys": [
                "meeting_anchors", "spec_anchors", "participant_keys",
                "overmerge_suspect", "overmerge_signals", "messages_in", "dedup_removed",
            ],
            "message_added_keys_optional": ["duplicate_archive_codes"],
        },
        "policies": {
            "over_merge": "flag-only (overmerge_suspect), no hard-split",
            "overmerge_discriminator": "(not meeting_bracket) and (max_gap_days>=90) and (n_archives>=2) and (not deliverable_anchor)",
            "dedup": "within-thread byte-identical (sender,subject,date,body); keep-first; provenance=duplicate_archive_codes",
            "participant_key": "normalized display-name; 동명이인 = known limitation (no auto merge/split)",
            "schema": "freeze existing draft schema + additive only (MINOR)",
            "spec_part_vocabulary": ("part number kept only if in official spec list ∪ formal Phase-1 specs; "
                                     "otherwise demoted to longest attested prefix or family base; "
                                     "list unreadable → no check (warning)"),
        },
        "overmerge_samples": overmerge_samples,
        "spec_catalog": dict(catalog_prov, demoted_forms=dict(sorted(demoted_forms.items()))),
    }
    write_json_atomic(work / 'manifest.json', manifest)

    masking_report = {
        "wg": wg,
        "participant_instances": tot_participant_inst,
        "email_plaintext_leaks": tot_leak,
        "email_masked_pct": round(100.0 * (tot_participant_inst - tot_leak) / tot_participant_inst, 4) if tot_participant_inst else None,
        "empty_body_messages": tot_empty_body,
        "empty_body_pct": round(100.0 * tot_empty_body / tot_out, 4) if tot_out else None,
        "messages_in": tot_in,
        "messages_out": tot_out,
        "dedup_removed": tot_removed,
        "note": "identity masking = publish-time only; internal record store retains real display names. "
                "email_masked_pct measures participant address masking; email_plaintext_leaks counts unmasked addresses. "
                "participant key = normalized display-name.",
    }
    write_json_atomic(work / 'masking_missing_report.json', masking_report)
    _publish_generation(out_dir, work)

    print(json.dumps({"wg": wg, **manifest["counts"],
                      "email_plaintext_leaks": tot_leak,
                      "empty_body_messages": tot_empty_body}, ensure_ascii=False, indent=2))
    print(f"\n[written] {jsonl_path}")
    print(f"[written] {out_dir / 'manifest.json'}")
    print(f"[written] {out_dir / 'masking_missing_report.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
