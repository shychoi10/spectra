#!/usr/bin/env python3
"""characterize_overmerge.py — over-merge 모집단 특성화 (read-only)

derive_split_cutoff.py 에서 "스레드 내부 bracket 발산 0건"을 확인 → over-merge 는 bracket 발산이
아니라 *bracket 없는 generic 제목*이 시간에 걸쳐 재사용되는 부류라는 가설. 이를 직접 검증한다:
multi-message 스레드를 (subject 회의-bracket 유무) × (max_gap 밴드)로 교차분류하고, 큰-gap 스레드의
thread_key·archive·span 표본을 출력해 표본검증한다. §0.1 — 분류·분포만, 임계값 미설정.

Spec: docs/tsg/RAN/email/RAN1/phase-0/README.md (Transformation N1)
Ontology: 해당 없음
Cycle: 해당 없음
배경: thread_key 가 bracket 포함 subject 로 만들어져 스레드 내 bracket 동일 → 회의-발산은 thread 간
      현상. over-merge 진짜 신호 = generic(bracket 없음) + 큰 시간 갭 + archive(달력월) 다수.
사용: python3 scripts/tsg/RAN/email/common/phase-0/characterize_overmerge.py --wg RAN1
LLM 호출: 없음 (순수 집계, read-only)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone

from common import WG_LIST_NAMES, WORKSPACE_ROOT, audit_log_path, derived_path, load_draft_thread

sys.path.insert(0, str(WORKSPACE_ROOT / 'scripts' / 'common' / 'common'))
from atomic_io import write_json_atomic

BRACKET_ID_PATTERN = re.compile(r"\[([^\]]+)\]")
MEETING_TOKEN_RE = re.compile(r"(?:ran\d?#)?(\d{2,3}(?:bis|ter|b)?(?:[-_]?e)?|ah[-_]?\w+)", re.IGNORECASE)


def parse_iso(s):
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


def _source_thread(path, wg):
    """생성 스레드를 검사하고 사용자 JSON은 집계 대상에서 제외한다."""
    value = load_draft_thread(path, wg)
    if value is None:
        return None
    if (not isinstance(value.get('subject'), str)
            or not isinstance(value.get('archive_codes'), list)
            or any(not isinstance(v, str) for v in value['archive_codes'])):
        raise ValueError('스레드 WG·주제·메시지·아카이브 구조가 다릅니다')
    for message in value['messages']:
        date = message.get('date_parsed')
        if date is not None and (not isinstance(date, str) or parse_iso(date) is None):
            raise ValueError('메시지 날짜 형식이 다릅니다')
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", required=True, type=str.upper, choices=list(WG_LIST_NAMES))
    ap.add_argument("--sample-cap", type=int, default=60)
    args = ap.parse_args()
    if args.sample_cap < 0:
        ap.error('--sample-cap은 0 이상이어야 합니다')
    wg = args.wg

    threads_dir = derived_path(wg) / "threads"
    thread_files = sorted(threads_dir.glob("*.json"))
    if threads_dir.is_symlink() or not thread_files:
        print(f"✗ [{wg}] 스레드 파일 없음: {threads_dir}")
        return 1

    GAP_BANDS = [30, 60, 90, 180, 365, 730]
    # 교차표: gap_band → {with_meeting, no_meeting}
    crosstab = {str(g): {"with_meeting": 0, "no_meeting": 0} for g in GAP_BANDS}
    crosstab["multi_total"] = {"with_meeting": 0, "no_meeting": 0}

    samples_nomeeting = []   # 큰 gap & meeting 없음 (진짜 over-merge 후보)
    samples_withmeeting = [] # 큰 gap & meeting 있음 (분리 위험 — 보수성 검증)
    unreadable = []
    source_threads = eligible_threads = 0

    for tf in thread_files:
        try:
            d = _source_thread(tf, wg)
        except (OSError, ValueError):
            unreadable.append(tf.name)
            continue
        if d is None:
            continue
        source_threads += 1
        msgs = d.get("messages", []) or []
        if len(msgs) < 2:
            continue

        dates = sorted(x for x in (parse_iso(m.get("date_parsed")) for m in msgs) if x)
        if len(dates) < 2:
            continue
        eligible_threads += 1
        gaps = [(dates[i + 1] - dates[i]).total_seconds() / 86400.0 for i in range(len(dates) - 1)]
        max_gap = max(gaps)
        span = (dates[-1] - dates[0]).total_seconds() / 86400.0

        subj = d.get("subject", "") or d.get("thread_key", "")
        wm = has_meeting_bracket(subj)
        key = "with_meeting" if wm else "no_meeting"

        crosstab["multi_total"][key] += 1
        for g in GAP_BANDS:
            if max_gap >= g:
                crosstab[str(g)][key] += 1

        if max_gap >= 60:
            rec = {
                "thread_key": (d.get("thread_key") or "")[:80],
                "max_gap_days": round(max_gap, 1),
                "span_days": round(span, 1),
                "n_msgs": len(msgs),
                "n_archives": len(set(d.get("archive_codes", []) or [])),
                "archive_codes": (d.get("archive_codes", []) or [])[:8],
            }
            if wm and len(samples_withmeeting) < args.sample_cap:
                samples_withmeeting.append(rec)
            elif not wm and len(samples_nomeeting) < args.sample_cap:
                samples_nomeeting.append(rec)

    report = {
        "wg": wg,
        "source_threads": source_threads,
        "date_eligible_threads": eligible_threads,
        "crosstab_maxgap_x_meetingbracket": crosstab,
        "note": "with_meeting=thread subject 에 회의 bracket 존재; no_meeting=generic(회의태그 없음).",
        "unreadable_thread_files": unreadable,
        "samples_nomeeting_ge60d": samples_nomeeting,
        "samples_withmeeting_ge60d": samples_withmeeting,
    }

    if unreadable or not source_threads:
        print(f'✗ 유효 스레드 {source_threads}개, 읽지 못한 파일 {unreadable} — 기존 관측 보고서를 유지한다')
        return 1

    out_dir = audit_log_path()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"overmerge_characterization_{wg}.json"
    write_json_atomic(out_path, report)

    summary = {"wg": wg, "crosstab_maxgap_x_meetingbracket": crosstab,
               "n_samples_nomeeting_ge60d": len(samples_nomeeting),
               "n_samples_withmeeting_ge60d": len(samples_withmeeting),
               "n_unreadable_thread_files": len(unreadable)}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n[written] {out_path.relative_to(WORKSPACE_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
