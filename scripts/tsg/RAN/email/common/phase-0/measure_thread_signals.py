#!/usr/bin/env python3
"""measure_thread_signals.py — Phase-0 Transformation 전 스레드-단위 신호분포 측정 (read-only)

E층 정규화(Transformation)의 스레드 단위 정의·dedup 임계값을 *데이터에서* 도출하기 위해
draft 스레드(08_build_threads.py 의 Subject-only 그룹화) 코퍼스의 신호 분포만 측정한다.
임계값을 *설정하지 않고* 분포(percentile/히스토그램)만 산출한다 — §0.1 임의 임계값 금지.

Spec: docs/tsg/RAN/email/email_layer_plan.md (정규화 N1: 스레드 단위 정의 + dedup)
Ontology: 해당 없음 (Phase-0 정규화 전 측정 단계)
Cycle: 해당 없음
배경: 메일 헤더 체인(In-Reply-To/References) 부재 → 스레드 경계는 가용 신호 결합으로 추론.
      over-merge(같은 제목이 다른 회의/연도에 재사용)·over-split(제목 미세변형으로 한 대화 분리)
      ·cross-archive 재게시 dedup 의 분포를 측정해 임계값 도출 근거를 확보한다.
사용: python3 scripts/tsg/RAN/email/common/phase-0/measure_thread_signals.py --wg RAN1
LLM 호출: 없음 (순수 집계, read-only)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

from common import WG_LIST_NAMES, WORKSPACE_ROOT, audit_log_path, derived_path, load_draft_thread, ARCHIVE_CODE_RE

sys.path.insert(0, str(WORKSPACE_ROOT / 'scripts' / 'common' / 'common'))
from atomic_io import write_json_atomic

WORD_RE = re.compile(r"[a-z0-9]+")


def percentiles(values, ps=(0, 10, 25, 50, 75, 90, 95, 99, 100)):
    """numpy 없이 정렬-인덱스 percentile."""
    if not values:
        return {str(p): None for p in ps}
    s = sorted(values)
    n = len(s)
    out = {}
    for p in ps:
        if p == 0:
            out[str(p)] = s[0]
        elif p == 100:
            out[str(p)] = s[-1]
        else:
            idx = min(n - 1, int(round((p / 100.0) * (n - 1))))
            out[str(p)] = s[idx]
    return out


def parse_iso(s):
    if not s or not isinstance(s, str):
        return None
    try:
        dt = datetime.fromisoformat(s)
        # tz-aware/naive 혼재 → UTC 정규화 후 naive 통일 (차이 계산용)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, OverflowError):
        return None
    return dt


def deep_subject_key(subject: str) -> str:
    """over-split 프록시: 소문자+영숫자 토큰만 — 미세변형(구두점/대소문자/괄호) 흡수."""
    return "".join(WORD_RE.findall((subject or "").lower()))


def sender_display(sender_raw: str) -> str:
    """마스킹된 이메일 제거 후 표시명만 (참여자 키 = 표시명 기반)."""
    if not sender_raw:
        return ""
    name = re.sub(r"<[^>]*>", "", sender_raw)
    name = name.replace("[log in to unmask]", "")
    return re.sub(r"\s+", " ", name).strip().lower()


def body_hash(body: str) -> str:
    norm = re.sub(r"\s+", " ", (body or "")).strip().lower()
    return hashlib.md5(norm.encode("utf-8", "replace")).hexdigest()[:16]


def _source_thread(path, wg):
    value = load_draft_thread(path, wg)
    if value is None:
        return None
    if not isinstance(value.get('subject'), str):
        raise ValueError(f'스레드 주제는 문자열이어야 합니다: {path}')
    for key in ('bracket_ids', 'archive_codes'):
        if not isinstance(value.get(key), list) or any(not isinstance(v, str) for v in value[key]):
            raise ValueError(f'스레드 {key} 문자열 목록이 다릅니다: {path}')
    for message in value['messages']:
        if any(not isinstance(message.get(k), str) for k in ('subject', 'sender_raw', 'body_original', 'archive_code')):
            raise ValueError(f'메시지 문자열 형식이 다릅니다: {path}')
        archive = ARCHIVE_CODE_RE.fullmatch(message['archive_code'])
        if not archive or not 1 <= int(archive.group(2)) <= 12:
            raise ValueError(f'메시지 아카이브 코드가 다릅니다: {path}')
        date, round_num = message.get('date_parsed'), message.get('round_num')
        if (date is not None and (not isinstance(date, str) or parse_iso(date) is None)) or (round_num is not None and type(round_num) is not int):
            raise ValueError(f'메시지 날짜·라운드 형식이 다릅니다: {path}')
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", required=True, type=str.upper, choices=list(WG_LIST_NAMES))
    args = ap.parse_args()
    wg = args.wg

    threads_dir = derived_path(wg) / "threads"
    thread_files = sorted(threads_dir.glob("*.json"))
    if threads_dir.is_symlink() or not thread_files:
        print(f"✗ [{wg}] 스레드 파일 없음: {threads_dir}")
        return 1

    n_threads = 0
    size_hist = Counter()
    span_days = []          # multi-msg thread 시간 전체 폭(일)
    max_gap_days = []       # multi-msg thread 인접 메시지 최대 간격(일)
    distinct_brackets = []  # thread 당 distinct bracket_id 수
    distinct_archives = []  # thread 당 distinct archive_code 수
    round_present = 0
    round_total_msgs = 0
    msgs_with_round = 0

    deep_key_to_threads = defaultdict(set)   # over-split 프록시: deep key → {thread_file}
    dup_sig_archives = defaultdict(set)      # dedup 프록시: 메시지 시그니처 → {archive_code}
    dup_sig_count = Counter()                # 시그니처 등장 횟수
    dup_sig_ac_count = Counter()             # (시그니처, archive_code) 등장 횟수
    total_msgs = 0

    n_parse_failed = 0
    for tf in thread_files:
        try:
            d = _source_thread(tf, wg)
        except (OSError, ValueError):
            n_parse_failed += 1
            continue
        if d is None:
            continue
        n_threads += 1
        msgs = d['messages']
        size = len(msgs)
        size_hist[size] += 1
        total_msgs += size

        distinct_brackets.append(len(set(d.get("bracket_ids", []) or [])))
        distinct_archives.append(len(set(d.get("archive_codes", []) or [])))
        deep_key_to_threads[deep_subject_key(d.get("thread_key") or d.get("subject", ""))].add(tf.name)

        dates = [parse_iso(m.get("date_parsed")) for m in msgs]
        dates = [x for x in dates if x is not None]
        if len(dates) >= 2:
            dates.sort()
            span_days.append((dates[-1] - dates[0]).total_seconds() / 86400.0)
            gaps = [(dates[i + 1] - dates[i]).total_seconds() / 86400.0 for i in range(len(dates) - 1)]
            max_gap_days.append(max(gaps))

        for m in msgs:
            round_total_msgs += 1
            if m.get("round_num") is not None:
                msgs_with_round += 1
            sig = "|".join([
                sender_display(m.get("sender_raw", "")),
                deep_subject_key(m.get("subject", "")),
                body_hash(m.get("body_original", "")),
            ])
            ac = m.get("archive_code", "")
            dup_sig_archives[sig].add(ac)
            dup_sig_count[sig] += 1
            dup_sig_ac_count[(sig, ac)] += 1

        if any(m.get("round_num") is not None for m in msgs):
            round_present += 1

    # over-split 프록시: 한 deep-key 에 draft thread 가 2개 이상 = 병합 후보
    oversplit_groups = {k: v for k, v in deep_key_to_threads.items() if len(v) >= 2}
    oversplit_extra_threads = sum(len(v) - 1 for v in oversplit_groups.values())

    # dedup 프록시: 동일 시그니처가 2+ archive_code 에 등장 = cross-archive 재게시 후보 (보수적)
    cross_archive_dups = {s: acs for s, acs in dup_sig_archives.items() if len(acs) >= 2}
    cross_archive_dup_msgs = sum(dup_sig_count[s] for s in cross_archive_dups)
    # 같은 archive 내 동일 시그니처(완전중복 재크롤 후보). archive 를 가르지 않고 세면
    # cross-archive 재게시까지 섞여 위 cross 수치와 이중으로 잡힌다.
    intra_dup_msgs = sum(c - 1 for c in dup_sig_ac_count.values() if c >= 2)
    # archive 를 가리지 않고 센 같은 시그니처의 반복 수 (cross + intra 가 섞인 값)
    all_extra_dup_msgs = sum(c - 1 for c in dup_sig_count.values() if c >= 2)

    # 크기 버킷
    buckets = {"1": 0, "2-5": 0, "6-10": 0, "11-50": 0, "51+": 0}
    for sz, cnt in size_hist.items():
        if sz <= 1:
            buckets["1"] += cnt
        elif sz <= 5:
            buckets["2-5"] += cnt
        elif sz <= 10:
            buckets["6-10"] += cnt
        elif sz <= 50:
            buckets["11-50"] += cnt
        else:
            buckets["51+"] += cnt

    report = {
        "wg": wg,
        "n_draft_threads": n_threads,
        "n_parse_failed": n_parse_failed,
        "total_messages_in_threads": total_msgs,
        "thread_size_buckets": buckets,
        "thread_size_pctile": percentiles(
            [s for s, c in size_hist.items() for _ in range(c)]
        ),
        "multi_msg_threads": len(span_days),
        "span_days_pctile": {k: round(v, 2) if isinstance(v, float) else v
                             for k, v in percentiles(span_days).items()},
        "max_gap_days_pctile": {k: round(v, 2) if isinstance(v, float) else v
                                for k, v in percentiles(max_gap_days).items()},
        "distinct_bracket_ids_pctile": percentiles(distinct_brackets),
        "distinct_archive_codes_pctile": percentiles(distinct_archives),
        "round_num": {
            "threads_with_any_round": round_present,
            "msgs_with_round": msgs_with_round,
            "msgs_total": round_total_msgs,
            "msg_round_coverage_pct": round(100.0 * msgs_with_round / round_total_msgs, 2) if round_total_msgs else 0,
        },
        "oversplit_proxy": {
            "deep_key_collision_groups": len(oversplit_groups),
            "extra_threads_if_merged": oversplit_extra_threads,
            "note": "deep-key=소문자 영숫자 토큰만. 2+ draft thread 가 같은 deep-key=병합 후보(프록시, 표본검증 필요).",
        },
        "dedup_proxy": {
            "cross_archive_dup_signatures": len(cross_archive_dups),
            "cross_archive_dup_messages": cross_archive_dup_msgs,
            "intra_archive_extra_dup_messages": intra_dup_msgs,
            "any_archive_extra_dup_messages": all_extra_dup_msgs,
            "note": "시그니처=표시명+deep제목+정규본문해시. 2+ archive_code 등장=cross-archive 재게시 후보(보수적, 표본검증 필요).",
        },
    }

    if n_parse_failed or not n_threads:
        print(f'✗ 유효 스레드 {n_threads}개, 읽지 못한 파일 {n_parse_failed}개 — 기존 관측 보고서를 유지한다')
        return 1

    out_dir = audit_log_path()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"thread_signals_{wg}.json"
    write_json_atomic(out_path, report)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n[written] {out_path.relative_to(WORKSPACE_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
