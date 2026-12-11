#!/usr/bin/env python3
"""e4_s2_probe2_temporal_axis.py — E-4 S2 후속 프로브: era_start 시간축 + Δ653 정산 (RAN1)

Spec: docs/tsg/RAN/email/RAN1/phase-4/design-spec/anchor_health_spec.md §2.2
배경: 1차 프로브에서 Meeting 노드에 시점 속성 부재(keys 5종 = 번호·id 계열만) 확인.
      §2.2 계약 "keys() 실측 후 확정, 도출 불능이면 정직 보고 후 재설계" 이행:
      ① Tdoc 노드 자체의 날짜류 속성 실측 ② TARGET_RELEASE 전 라벨 조합 breakdown
      (S0 LIMIT 4 아티팩트 정산) ③ meetingNumberInt 축의 release 단조성 예비 확인.
사용: python3 e4_s2_probe2_temporal_axis.py
LLM 호출: 없음
"""
from __future__ import annotations

import importlib.util
import json
from contextlib import closing
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_spec = importlib.util.spec_from_file_location(
    "s3mod", _ROOT / "scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py"
)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)

from neo4j import GraphDatabase  # noqa: E402


def q(sess, cypher, **params):
    return [dict(r) for r in sess.run(cypher, **params)]


def sec(t):
    print(f"\n=== {t} ===", flush=True)


def main():
    driver = GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)
    with closing(driver), driver.session() as sess:
        sec("Q1. Tdoc property keys 전수 (전 노드 UNWIND)")
        rows = q(sess, """
            MATCH (t:Tdoc) UNWIND keys(t) AS k
            RETURN k, count(*) AS n ORDER BY n DESC, k""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("Q2. TARGET_RELEASE 전 라벨 조합 breakdown (LIMIT 없음 — Δ653 정산)")
        rows = q(sess, """
            MATCH (a)-[r:TARGET_RELEASE]->(b)
            RETURN labels(a) AS from_l, labels(b) AS to_l, count(*) AS n
            ORDER BY n DESC""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("Q3. release별 최소 meetingNumberInt (era 축 후보 — 단조성 예비)")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(r:Release)
            MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
            RETURN r.releaseName AS rel, min(m.meetingNumberInt) AS min_mtg,
                   max(m.meetingNumberInt) AS max_mtg, count(*) AS n_edges
            ORDER BY rel""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("Q4. TARGET_RELEASE Tdoc의 PRESENTED_AT 커버리지")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(:Release)
            WITH DISTINCT t
            RETURN count(t) AS tdocs,
                   sum(CASE WHEN exists{ (t)-[:PRESENTED_AT]->(:Meeting) }
                       THEN 1 ELSE 0 END) AS with_presented_at""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("Q5. active 앵커 temporal_validity 값 형태 샘플 (비교 축 대조)")
        rows = q(sess, """
            MATCH ()-[a:ANCHORS]->() WHERE a.state='active'
            RETURN a.temporal_validity AS tv, count(*) AS n
            ORDER BY n DESC LIMIT 5""")
        print(json.dumps(rows, ensure_ascii=False, default=str))

        sec("Q6. active 앵커→Spec 허브의 스레드 측 회의 앵커 동시보유율 (ordinal 축 대안)")
        rows = q(sess, """
            MATCH (e)-[a:ANCHORS]->(h:Spec) WHERE a.state='active'
            WITH DISTINCT e
            RETURN count(e) AS threads_on_spec_hubs,
                   sum(CASE WHEN exists{ (e)-[am:ANCHORS]->(:Meeting)
                       WHERE am.state='active' } THEN 1 ELSE 0 END)
                     AS with_meeting_anchor""")
        print(json.dumps(rows, ensure_ascii=False))

    print("\nS2_PROBE2_DONE", flush=True)


if __name__ == "__main__":
    main()
