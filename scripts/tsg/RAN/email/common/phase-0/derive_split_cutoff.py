#!/usr/bin/env python3
"""derive_split_cutoff.py — Phase-0 Transformation N1 over-merge 분리 컷오프 데이터 도출 (read-only)

확정 정책(사용자 게이트): over-merge 스레드는 *큰 시간 갭* AND *bracket 발산*이 함께일 때만 분리
(보수, under-merge 선호). 이 스크립트는 그 "큰 갭" 컷오프를 *데이터에서* 도출하기 위한 근거를 측정한다.
임계값을 *설정하지 않고*: (1) bracket 어휘 분포 → meeting-id 판별 휴리스틱 근거화,
(2) 인접 메시지 경계의 gap 분포를 meeting-id 발산 여부로 조건화, (3) 후보 컷오프별 분리 민감도 +
분리 후보 표본을 출력해 표본검증 가능케 한다. §0.1 임의 임계값 금지 — 분포·민감도만 산출.

Spec: docs/tsg/RAN/email/RAN1/phase-0/README.md (Transformation N1: 스레드 단위 확정)
Ontology: 해당 없음 (Phase-0 정규화 전 측정)
Cycle: 해당 없음
배경: 메일 헤더 체인(In-Reply-To/References) 부재 → Subject-only draft 스레드가 generic 제목을
      다른 회의/연도에 재사용(over-merge). per-message subject 의 bracket(`[98b-NR-26]` 등)에서
      meeting-id 를 재추출, 인접 메시지 사이 gap 과 meeting-id 발산을 결합해 경계를 도출한다.
사용: python3 scripts/tsg/RAN/email/common/phase-0/derive_split_cutoff.py --wg RAN1
LLM 호출: 없음 (순수 집계, read-only)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone

from common import WG_LIST_NAMES, WORKSPACE_ROOT, audit_log_path, derived_path, load_draft_thread

sys.path.insert(0, str(WORKSPACE_ROOT / 'scripts' / 'common' / 'common'))
from atomic_io import write_json_atomic

# 08_build_threads.py 와 동일한 bracket 추출(일관성)
BRACKET_ID_PATTERN = re.compile(r"\[([^\]]+)\]")

# meeting-id 후보 토큰: RAN 회의번호(90 / 90bis / 90b / 98b / 102-e / AH1807 / AHNR ...)
# 데이터-도출 휴리스틱(아래 bracket_vocab 으로 검증). 회의 식별 핵심 = 선두 숫자(+bis/b/e) 또는 AH.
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


def percentiles(values, ps=(0, 10, 25, 50, 75, 90, 95, 97, 99, 100)):
    if not values:
        return {str(p): None for p in ps}
    s = sorted(values)
    n = len(s)
    out = {}
    for p in ps:
        if p == 0:
            out[str(p)] = round(s[0], 2)
        elif p == 100:
            out[str(p)] = round(s[-1], 2)
        else:
            idx = min(n - 1, int(round((p / 100.0) * (n - 1))))
            out[str(p)] = round(s[idx], 2)
    return out


def msg_brackets(subject: str):
    """메시지 subject 에서 raw bracket 문자열 집합."""
    return [b.strip() for b in BRACKET_ID_PATTERN.findall(subject or "")]


def meeting_ids(brackets):
    """bracket 집합에서 meeting-id 토큰 집합(소문자 정규화). 회의 미식별이면 빈 집합."""
    ids = set()
    for b in brackets:
        m = MEETING_TOKEN_RE.search(b)
        if m:
            ids.add(m.group(1).lower().replace("_", "-"))
    return ids


def _source_thread(path, wg):
    value = load_draft_thread(path, wg)
    if value is None:
        return None
    for message in value['messages']:
        date = message.get('date_parsed')
        if (not isinstance(message.get('subject'), str)
                or (date is not None and (not isinstance(date, str) or parse_iso(date) is None))):
            raise ValueError(f'메시지 주제·날짜 형식이 다릅니다: {path}')
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", required=True, type=str.upper, choices=list(WG_LIST_NAMES))
    ap.add_argument("--sample-cap", type=int, default=80, help="분리후보 표본 최대 출력 수")
    args = ap.parse_args()
    if args.sample_cap < 0:
        ap.error('--sample-cap은 0 이상이어야 합니다')
    wg = args.wg

    threads_dir = derived_path(wg) / "threads"
    thread_files = sorted(threads_dir.glob("*.json"))
    if threads_dir.is_symlink() or not thread_files:
        print(f"✗ [{wg}] 스레드 파일 없음: {threads_dir}")
        return 1

    bracket_vocab = Counter()
    meeting_vocab = Counter()

    # 인접쌍 gap, 발산여부로 조건화
    gaps_divergent = []      # meeting-id 발산 경계의 gap(일)
    gaps_nondivergent = []   # 비발산 경계의 gap(일)
    n_pairs = 0
    n_div_pairs = 0

    # 후보 컷오프 민감도: 발산 경계에서 gap >= cutoff 인 스레드/경계 수
    CANDIDATE_CUTOFFS = [7, 14, 21, 30, 45, 60, 90, 120, 180, 365]
    split_threads_at = {c: set() for c in CANDIDATE_CUTOFFS}     # 분리 발생 스레드
    split_boundaries_at = {c: 0 for c in CANDIDATE_CUTOFFS}      # 분리 경계 수

    split_samples = []  # gap 30일 이상인 발산 경계의 표본 (gap_days, before/after_meetings, thread_key)

    n_parse_failed = 0
    n_source_threads = 0
    for tf in thread_files:
        try:
            d = _source_thread(tf, wg)
        except (OSError, ValueError):
            n_parse_failed += 1
            continue
        if d is None:
            continue
        n_source_threads += 1
        msgs = d['messages']

        # bracket/meeting 어휘 집계(전 메시지)
        for m in msgs:
            bl = msg_brackets(m.get("subject", ""))
            for b in bl:
                bracket_vocab[b] += 1
            for mid in meeting_ids(bl):
                meeting_vocab[mid] += 1

        if len(msgs) < 2:
            continue

        # 시간순 정렬 (date_parsed)
        rows = []
        for m in msgs:
            dt = parse_iso(m.get("date_parsed"))
            if dt is None:
                continue
            rows.append((dt, meeting_ids(msg_brackets(m.get("subject", "")))))
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: r[0])

        cum_before = set()
        for i in range(len(rows) - 1):
            cum_before |= rows[i][1]
            after = rows[i + 1][1]
            gap = (rows[i + 1][0] - rows[i][0]).total_seconds() / 86400.0
            n_pairs += 1
            # 발산 = after 가 meeting-id 를 갖고, 그 중 누적-before 에 없는 새 회의가 있고,
            #       after 가 before 와 공유 회의 없음 (= 회의 맥락이 바뀜)
            divergent = bool(after) and after.isdisjoint(cum_before) and len(cum_before) > 0
            if divergent:
                gaps_divergent.append(gap)
                n_div_pairs += 1
                for c in CANDIDATE_CUTOFFS:
                    if gap >= c:
                        split_threads_at[c].add(tf.name)
                        split_boundaries_at[c] += 1
                if gap >= 30 and len(split_samples) < args.sample_cap:
                    split_samples.append({
                        "gap_days": round(gap, 1),
                        "before_meetings": sorted(cum_before)[:8],
                        "after_meetings": sorted(after)[:8],
                        "thread_key": (d.get("thread_key") or "")[:90],
                    })
            else:
                gaps_nondivergent.append(gap)

    report = {
        "wg": wg,
        "n_draft_threads": n_source_threads,
        "n_parse_failed": n_parse_failed,
        "n_adjacent_pairs": n_pairs,
        "n_divergent_pairs": n_div_pairs,
        "divergent_pair_pct": round(100.0 * n_div_pairs / n_pairs, 2) if n_pairs else 0,
        "bracket_vocab_top": bracket_vocab.most_common(50),
        "meeting_vocab_top": meeting_vocab.most_common(40),
        "meeting_vocab_size": len(meeting_vocab),
        "gap_pctile_divergent": percentiles(gaps_divergent),
        "gap_pctile_nondivergent": percentiles(gaps_nondivergent),
        "cutoff_sensitivity": {
            str(c): {
                "threads_split": len(split_threads_at[c]),
                "boundaries_split": split_boundaries_at[c],
            } for c in CANDIDATE_CUTOFFS
        },
        "split_samples_ge30d": split_samples,
    }

    if n_parse_failed or not n_source_threads:
        print(f'✗ 유효 스레드 {n_source_threads}개, 읽지 못한 파일 {n_parse_failed}개 — 기존 관측 보고서를 유지한다')
        return 1

    out_dir = audit_log_path()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"split_cutoff_derivation_{wg}.json"
    write_json_atomic(out_path, report)

    # 콘솔에는 핵심 요약만(payload 절약)
    summary = {k: report[k] for k in (
        "wg", "n_draft_threads", "n_adjacent_pairs", "n_divergent_pairs",
        "divergent_pair_pct", "meeting_vocab_size",
        "gap_pctile_divergent", "gap_pctile_nondivergent", "cutoff_sensitivity",
    )}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n[written] {out_path.relative_to(WORKSPACE_ROOT)}  (bracket_vocab/meeting_vocab/split_samples 포함)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
