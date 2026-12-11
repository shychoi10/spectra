#!/usr/bin/env python3
"""e4_s2_probe3_date_axis.py — E-4 S2 날짜축 프로브: reservationDate 형식클래스 + 경계 회의 median (RAN1)

Spec: docs/tsg/RAN/email/RAN1/phase-4/design-spec/anchor_health_spec.md §2.2 (era_start)
배경: 프로브 2에서 Tdoc→Meeting 관계=PRESENTED_AT, Meeting 노드 시점 속성 부재를 실측
      → Tdoc.reservationDate가 유일한 날짜축. 값이 이질 문자열(ISO / 미국식 M/D/Y AM-PM /
      D/M/Y 24h 제로패딩 / junk "1902-06-22")이라 Cypher min()/max()=사전식=시간적으로
      무의미함을 실증하고, 대안 2단계 era_start(경계 회의 = release별 min meetingNumberInt
      → 그 회의 전체 Tdoc reservationDate 형식클래스 파싱 후 median_low)를 검증한다.
      형식클래스 판별 근거(실측 표본이 규칙을 고정): AM/PM 클래스 "11/30/2025 1:50:47 PM"
      (월 30 불가)→M/D/Y; 24h 제로패딩 클래스 "31/07/2025 09:21:33"(월 31 불가)→D/M/Y.
      전 쿼리 read-only.
사용: python3 e4_s2_probe3_date_axis.py
LLM 호출: 없음
"""
from __future__ import annotations

import importlib.util
import json
import re
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_spec = importlib.util.spec_from_file_location(
    "s3mod", _ROOT / "scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py"
)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)

from neo4j import GraphDatabase  # noqa: E402

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")
AMPM_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4}) (\d{1,2}):(\d{2}):(\d{2}) (AM|PM)$")
DMY24_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4}) (\d{2}):(\d{2}):(\d{2})$")


def parse_reservation(v):
    """형식클래스별 결정론 파싱 → (datetime|None, 클래스명).

    클래스 규칙은 값 단위 추측이 아니라 클래스 단위 실측 표본으로 고정한다(모호값
    "05/06/…"도 소속 클래스 규칙을 따름). 비파싱 값은 None(제외 + 카운트 보고).
    """
    if ISO_RE.match(v):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None, "unparsed"
        # offset 이 붙은 값은 같은 순간의 UTC 로 바꾼 뒤 표기를 뗀다. 표기만 떼면
        # +09:00 은 9시간 늦게, -05:00 은 aware 로 남아 정렬에서 naive 와 섞인다.
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt, "iso"
    m = AMPM_RE.match(v)
    if m:
        mo, d, y, hh, mi, ss, ap = m.groups()
        if not 1 <= int(hh) <= 12:
            return None, "unparsed"
        h24 = int(hh) % 12 + (12 if ap == "PM" else 0)
        try:
            return datetime(int(y), int(mo), int(d), h24, int(mi), int(ss)), "ampm_mdy"
        except ValueError:
            return None, "unparsed"
    m = DMY24_RE.match(v)
    if m:
        d, mo, y, hh, mi, ss = m.groups()
        try:
            return datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss)), "dmy24"
        except ValueError:
            return None, "unparsed"
    return None, "unparsed"


def median_low(sorted_vals):
    """하위 중앙값(결정론; datetime 산술평균 회피)."""
    return sorted_vals[(len(sorted_vals) - 1) // 2]


def q(sess, cypher, **params):
    return [dict(r) for r in sess.run(cypher, **params)]


def sec(t):
    print(f"\n=== {t} ===", flush=True)


def main():
    driver = GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)
    with closing(driver), driver.session() as sess:
        sec("R1. reservationDate 값 형태 표본 (형식클래스 이질성)")
        rows = q(sess, """
            MATCH (t:Tdoc) WHERE t.reservationDate IS NOT NULL
            WITH t.reservationDate AS v
            WITH v, CASE
              WHEN v =~ '\\\\d{4}-\\\\d{2}-\\\\d{2}T.*' THEN 'iso'
              WHEN v =~ '\\\\d{1,2}/\\\\d{1,2}/\\\\d{4} \\\\d{1,2}:\\\\d{2}:\\\\d{2} (AM|PM)' THEN 'ampm'
              WHEN v =~ '\\\\d{2}/\\\\d{2}/\\\\d{4} \\\\d{2}:\\\\d{2}:\\\\d{2}' THEN 'dmy24'
              ELSE 'other' END AS cls
            RETURN cls, count(*) AS n, min(v) AS sample_min, max(v) AS sample_max
            ORDER BY n DESC""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("R2. release별 사전식 min/max (문자열 min 무의미 실증)")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(r:Release)
            WHERE t.reservationDate IS NOT NULL
            RETURN r.releaseName AS rel, min(t.reservationDate) AS lex_min,
                   max(t.reservationDate) AS lex_max, count(*) AS n
            ORDER BY rel""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("R3. TARGET_RELEASE Tdoc의 reservationDate 결측")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(:Release)
            WITH DISTINCT t
            RETURN count(t) AS tdocs,
                   sum(CASE WHEN t.reservationDate IS NULL THEN 1 ELSE 0 END) AS null_cnt""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("R4. release별 경계 회의 M_r = min(meetingNumberInt) (정수축)")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(r:Release)
            MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
            RETURN r.releaseName AS rel, min(m.meetingNumberInt) AS boundary_mtg
            ORDER BY rel""")
        print(json.dumps(rows, ensure_ascii=False))
        boundary_mtgs = sorted({r["boundary_mtg"] for r in rows})

        sec("R5. 경계 회의별 reservationDate 파싱 → 클래스 분포·파싱률·median_low")
        for mtg in boundary_mtgs:
            vals = q(sess, """
                MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumberInt: $mtg})
                WHERE t.reservationDate IS NOT NULL
                RETURN t.reservationDate AS v""", mtg=mtg)
            parsed, cls_cnt, unparsed = [], {}, 0
            for row in vals:
                dt, cls = parse_reservation(row["v"])
                cls_cnt[cls] = cls_cnt.get(cls, 0) + 1
                if dt is None:
                    unparsed += 1
                else:
                    parsed.append(dt)
            parsed.sort()
            out = {
                "mtg": mtg, "n_values": len(vals), "classes": cls_cnt,
                "unparsed": unparsed,
                "parsed_min": parsed[0].isoformat() if parsed else None,
                "parsed_median_low": median_low(parsed).isoformat() if parsed else None,
                "parsed_max": parsed[-1].isoformat() if parsed else None,
            }
            print(json.dumps(out, ensure_ascii=False))

    print("\nS2_PROBE3_DONE", flush=True)


if __name__ == "__main__":
    main()
