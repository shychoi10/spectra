#!/usr/bin/env python3
"""E-3 hard 앵커 슬레이트 초기화 — ②③④ 재생성의 선행 단계.

왜 필요한가 (Spec §7 "멱등 MERGE ≠ 키 재현"의 운영 귀결):
    ②는 MERGE (m)-[a:ANCHORS {context_chunk_id, entity_URI}]->(t) 만 수행하고 삭제하지
    않는다. 검색 규칙이 바뀌어 어떤 청크의 best-hit entity_URI 가 달라지면 MERGE 키가
    바뀌므로 새 앵커가 붙고 **옛 앵커는 남는다**. 그 잔존물은 (a) CQ-3-9 재유도 대조에서
    unexpected 로 잡히고 (b) ③의 θ 도출 분포를 오염시킨다. 따라서 "수정된 파이프라인의
    산출물"은 깨끗한 슬레이트 위 ②③④ 의 결과로만 정의된다.

범위: EmailMessage 발신 ANCHORS 중 channel IN {tdoc, resolution, section, meeting, agenda} = ②③④ 산출물 전용.
보존: easy(channel 없음) · contact(channel='contact') = E-1 산출이므로 건드리지 않는다.
      channel='cr'(04_generate_cr_anchors.py 산출)도 위 범위에 없으므로 이 스크립트가 지우지 않는다.
      두 집합의 판별자는 상태가 아니라 channel 유무다(Spec §8 CQ-3-7).
복원: ② + ③ + ④ 재실행, 임베딩 호출 0(저장된 벡터 재사용).

사용: python3 scripts/tsg/RAN/email/RAN5/phase-3/neo4j/00_reset_hard_anchors.py [--dry-run]
"""
import argparse
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
load_dotenv(ROOT / ".env")

NEO4J_URI = axis.bolt_uri("RAN5")
NEO4J_AUTH = credentials.neo4j_auth()
HARD_CHANNELS = ["tdoc", "resolution", "section", "meeting", "agenda"]
BATCH = 20000


def snapshot(sess):
    return [(r["ch"], r["st"], r["n"]) for r in sess.run(
        "MATCH ()-[a:ANCHORS]->() RETURN coalesce(a.channel,'<null>') AS ch, "
        "a.state AS st, count(*) AS n ORDER BY ch, st")]


def main():
    ap = argparse.ArgumentParser(description="E-3 hard 앵커 초기화 (②③④ 재생성 선행)")
    ap.add_argument("--dry-run", action="store_true", help="삭제 없이 대상 수만 측정")
    args = ap.parse_args()

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        t0 = time.time()
        with driver.session(default_access_mode=READ_ACCESS if args.dry_run else WRITE_ACCESS) as sess:
            print("--- 초기화 전 ---")
            for ch, st, n in snapshot(sess):
                print(f"  {ch:12s} {str(st):12s} {n:>7,}")
            target = sess.run("MATCH (:EmailMessage)-[a:ANCHORS]->() WHERE a.channel IN $chs "
                              "RETURN count(*) AS n", chs=HARD_CHANNELS).single()["n"]
            print(f"삭제 대상(hard channel) = {target:,}")
            if args.dry_run:
                print("dry-run — 삭제하지 않음")
                return

            deleted = 0
            while True:
                n = sess.run("MATCH (:EmailMessage)-[a:ANCHORS]->() WHERE a.channel IN $chs WITH a LIMIT $lim "
                             "DELETE a RETURN count(*) AS n",
                             chs=HARD_CHANNELS, lim=BATCH).single()["n"]
                deleted += n
                if n == 0:
                    break
            print(f"deleted={deleted:,}  elapsed={time.time()-t0:.1f}s")
            print("--- 초기화 후 전체 ANCHORS (이메일 easy · contact · cr 보존) ---")
            for ch, st, n in snapshot(sess):
                print(f"  {ch:12s} {str(st):12s} {n:>7,}")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
