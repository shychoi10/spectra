#!/usr/bin/env python3
"""e4_s2_verification_probe.py — E-4 S2 spec 검증용 read-only 라이브 프로브 (RAN1)

Spec: docs/tsg/RAN/email/RAN1/phase-4/design-spec/anchor_health_spec.md §2.2(era_start 술어)·§7(TDS)
배경: S2 D-항목(술어 실행가능성) 판정 — spec §2.2가 전제하는 MADE_AT(Tdoc→Meeting) 경로,
      Meeting 시점 속성, IN_RELEASE_OF 변형의 release 정렬 속성(specRelease)이 라이브 KG에
      실재하는지 직접 측정 + 핵심 수치(9,234/522,646/45/83,006/13) 재측정. 전 쿼리 read-only.
사용: python3 e4_s2_verification_probe.py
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
        sec("P1. 핵심 수치 라이브 재측정")
        rows = q(sess, """
            CALL () { MATCH ()-[a:ANCHORS]->() WHERE a.state='active' RETURN count(*) AS n }
            RETURN 'anchors_active' AS k, n
            UNION ALL
            CALL () { MATCH ()-[a:ANCHORS]->() WHERE a.state='candidate' RETURN count(*) AS n }
            RETURN 'anchors_candidate' AS k, n
            UNION ALL
            CALL () { MATCH ()-[r:IN_RELEASE_OF]->() RETURN count(*) AS n }
            RETURN 'in_release_of_edges' AS k, n
            UNION ALL
            CALL () { MATCH ()-[r:TARGET_RELEASE]->() RETURN count(*) AS n }
            RETURN 'target_release_edges' AS k, n
            UNION ALL
            CALL () { MATCH (r:Release) RETURN count(*) AS n }
            RETURN 'release_nodes' AS k, n""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("P2. Tdoc↔Meeting 관계 타입·방향 전수 (양방향)")
        rows = q(sess, """
            MATCH (t:Tdoc)-[r]->(m:Meeting)
            RETURN 'Tdoc->Meeting' AS dir, type(r) AS rel, count(*) AS n
            UNION ALL
            MATCH (m:Meeting)-[r]->(t:Tdoc)
            RETURN 'Meeting->Tdoc' AS dir, type(r) AS rel, count(*) AS n""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("P3. Meeting property keys 전수 (노드 단위 UNWIND)")
        rows = q(sess, """
            MATCH (m:Meeting) UNWIND keys(m) AS k
            RETURN k, count(*) AS n ORDER BY n DESC, k""")
        print(json.dumps(rows, ensure_ascii=False))
        rows = q(sess, "MATCH (m:Meeting) RETURN count(m) AS meeting_nodes")
        print(json.dumps(rows, ensure_ascii=False))

        sec("P4. Meeting 시점 속성 샘플 (키 실측 후 값 형태 확인)")
        rows = q(sess, """
            MATCH (m:Meeting) WITH m LIMIT 5
            RETURN m{.*} AS props""")
        print(json.dumps(rows, ensure_ascii=False, default=str))

        sec("P5. TARGET_RELEASE Tdoc의 Meeting 경로 커버리지")
        rows = q(sess, """
            MATCH (t:Tdoc)-[:TARGET_RELEASE]->(:Release)
            WITH DISTINCT t
            RETURN count(t) AS tdocs_with_target_release,
                   count{ (t)-[:MADE_AT]->(:Meeting) } AS madeat_edge_total,
                   sum(CASE WHEN exists{ (t)-[:MADE_AT]->(:Meeting) } THEN 1 ELSE 0 END)
                     AS tdocs_with_madeat""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("P6. IN_RELEASE_OF 변형 property keys + 정렬 속성 샘플 (앵커 허브 한정)")
        rows = q(sess, """
            MATCH ()-[a:ANCHORS]->(h:Spec)
            WITH DISTINCT h
            MATCH (v)-[:IN_RELEASE_OF]->(h)
            UNWIND keys(v) AS k
            RETURN k, count(*) AS n ORDER BY n DESC, k""")
        print(json.dumps(rows, ensure_ascii=False))
        rows = q(sess, """
            MATCH ()-[a:ANCHORS]->(h:Spec)
            WITH DISTINCT h
            MATCH (v)-[:IN_RELEASE_OF]->(h)
            RETURN h.specNumber AS hub, v.specRelease AS specRelease,
                   v.specVersion AS specVersion
            ORDER BY hub, specRelease""")
        print(json.dumps(rows, ensure_ascii=False))

        sec("P7. Release 노드 값 전수 (R_max 정렬 가능성)")
        rows = q(sess, """
            MATCH (r:Release) RETURN r.id AS id, r.releaseName AS releaseName
            ORDER BY id""")
        print(json.dumps(rows, ensure_ascii=False))

    print("\nS2_PROBE_DONE", flush=True)


if __name__ == "__main__":
    main()
