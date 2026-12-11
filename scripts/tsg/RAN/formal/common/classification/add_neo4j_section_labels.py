#!/usr/bin/env python3
"""
add_neo4j_section_labels.py — Neo4j RAN4 / RAN5에 v2.1 클래스 label 추가.

  - RAN4 (port 7690): :PerformanceRequirement / :ConformanceTest
  - RAN5 (port 7691): :ConformanceTest

RAN1~RAN3 에는 절 단위로 붙일 클래스 라벨이 없다. 그 WG 의 entity 는 Phase-3 entity 적재기가
따로 노드로 만든다.

사용:
  python3 scripts/tsg/RAN/formal/common/classification/add_neo4j_section_labels.py --dry-run
  python3 scripts/tsg/RAN/formal/common/classification/add_neo4j_section_labels.py --apply

LLM 호출: 0건

Spec: ontology/schema/tdoc-ontology.ttl v3.0 — entity layer 적재 정책 참조.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from neo4j import GraphDatabase

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 자격증명은 저장소 루트의 `.env` 를 공통 credentials 모듈로 읽는다.
# 호출부에 평문 기본값을 추가하면 공통 자격증명과 다른 값이 사용될 수 있다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

PLAN = {
    "RAN2": {
        "operations": [
            # RRCParameter · CapabilityItem · Procedure 는 entity 적재기가 별도 노드(granularity
            # = 'item')로 만든다. 절 전체에 붙일 클래스 라벨은 없다.
        ],
    },
    "RAN3": {
        "operations": [
            # 38.41x ASN.1 IE 와 절차는 entity 적재기가 RRCParameter · Procedure 노드로 만든다.
            # 절 전체에 붙일 클래스 라벨은 없다.
        ],
    },
    "RAN4": {
        "operations": [
            ("PerformanceRequirement",
             ["38.133", "38.101-1", "38.101-2", "38.101-3", "38.101-4", "38.101-5", "38.104"]),
            ("ConformanceTest",
             ["38.141-1", "38.141-2", "38.181"]),
        ],
    },
    "RAN5": {
        "operations": [
            ("ConformanceTest",
             ["38.508-1", "38.508-2", "38.509", "38.521-1", "38.521-2", "38.521-3", "38.521-4",
              "38.523-1", "38.523-3", "38.533"]),
        ],
    },
}


def stamp_labels(session, ran: str, apply: bool) -> list[dict]:
    """PLAN[ran] 의 클래스 라벨을 해당 spec 소속 Section 에 붙이고 (label, target, verified) 를 돌려준다.

    Phase-3 적재기가 적재 끝에 이것을 부른다. 라벨을 따로 돌리는 스크립트에만 두면
    재적재 때 새로 생긴 절이 라벨 없이 남는다.

    절 단위 라벨이므로 `granularity = 'section'` 도 함께 둔다(TS 설계서 Step 8: 옛 다중 라벨 노드는
    `section`, entity 적재기의 노드는 `item`). 이 값이 없으면 두 층위를 속성으로 가를 수 없다.
    """
    out = []
    for label, specs in PLAN[ran]["operations"]:
        # 대상은 소속 관계로 고른다. Section.specNumber 는 그 관계의 사본이고 쓰는 자리는 적재기
        # 하나다(정의: scripts/common/common/section_spec_number.py). 여기서 다시 쓰지 않는다.
        target = session.run("""
            MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
            WHERE sp.specNumber IN $specs
            RETURN count(sec) AS cnt
        """, specs=specs).single()["cnt"]
        row = {"ran": ran, "label": label, "specs": specs, "target": target}
        if apply and target > 0:
            row["applied"] = session.run(f"""
                MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
                WHERE sp.specNumber IN $specs
                SET sec:{label}, sec.granularity = 'section'
                RETURN count(sec) AS cnt
            """, specs=specs).single()["cnt"]
            row["verified"] = session.run(f"""
                MATCH (sec:{label})-[:BELONGS_TO_SPEC]->(sp:Spec)
                WHERE sp.specNumber IN $specs AND sec.granularity = 'section'
                RETURN count(sec) AS cnt
            """, specs=specs).single()["cnt"]
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    print("=" * 78)
    print("Neo4j v2.1 label 추가 — RAN4 PerformanceRequirement/ConformanceTest, RAN5 ConformanceTest")
    print("=" * 78)

    summary = []
    for ran, info in PLAN.items():
        if not info["operations"]:
            continue
        # 포트는 파티션별 레지스트리 선언을 참조한다. 별도 사본은 인스턴스 이동 후
        # 갱신이 누락될 수 있다. 이 경우 연결에 성공하더라도 다른 WG 그래프를 조회해
        # 빈 결과를 반환할 수 있다.
        uri = axis.bolt_uri(ran)
        print(f"\n[{ran}] {uri}")
        try:
            with GraphDatabase.driver(uri, auth=credentials.neo4j_auth()) as driver, driver.session() as s:
                for row in stamp_labels(s, ran, args.apply):
                    print(f"  {row['label']:25s} target Section nodes: {row['target']}  (specs={row['specs']})")
                    if "verified" in row:
                        print(f"    → applied={row['applied']}  verified={row['verified']}  "
                              f"{'✅' if row['verified'] == row['target'] else '🔴'}")
                    summary.append(row)
        except Exception as e:
            print(f"  🔴 connection/cypher error: {e}")
            return 1

    if not args.apply:
        print("\n[DRY RUN] 실제 SET 안 함.")
        return 0

    print("\n[Summary] Apply 결과:")
    for s in summary:
        status = "✅" if s.get("verified", 0) == s["target"] else "🔴"
        print(f"  {s['ran']}  :{s['label']:25s}  target={s['target']:6d}  verified={s.get('verified', 0):6d}  {status}")

    # 라벨이 대상 수만큼 붙지 않았으면 실패로 끝낸다 — 판정을 출력에만 두면 호출자가 모른다.
    return 0 if all(s.get("verified", 0) == s["target"] for s in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
