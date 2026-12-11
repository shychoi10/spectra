#!/usr/bin/env python3
"""04_generate_cr_anchors.py — E-3 S4: 결정론 보조 채널(CR 인용면) 앵커 생성

Spec: docs/tsg/RAN/email/RAN5/phase-3/design-spec/hard_anchor_spec.md
  §1(보조 채널)·§4.2(결정론 상수)·§5(엣지 스키마)·§7(ON CREATE SET 키-선점 보존)·§9(EP-1)
Ontology: ontology/schema/email-ontology.ttl (D 코어 동결 — ANCHORS 후보 엣지 가산만)
Cycle: Email Layer E-3 (hard 앵커) S4
배경: E-6 S0 프로브가 email 이 인용한 distinct CR 과 앵커된 CR 사이의 recall 격차를
  실측했다(A-1). 처분 = meeting/agenda(03)와 동형의 결정론 채널 `cr` 신설: email 청크
  payload `bracketIds`의 tdoc 표면형(R[1-5]-\\d{6,7}, 대문자 정규화)을 CR.tdocNumber와
  정확 매칭(toUpper 조인 → entity_URI = 노드 저장값 그대로, 스펙 §1·§5).
  relevance_score는 하드코딩이 아니라 S1 전량 프로브 실측 동의율(cr_agree_tdoc,
  cr_channel_s1_probe.json)에서 round(agree/total, 6)로 도출하고(스펙 §4.2), 전량 런은
  같은 구성으로 동의율을 재계측해 기준치와 다르면 드리프트로 중단한다. CR 노드
  대부분이 :Tdoc 이중라벨이라 의미 tdoc 채널이 같은 (context_chunk_id, entity_URI)
  키를 이미 점유한 페어가 존재하므로 MERGE + ON CREATE SET만 사용해 기존 의미 엣지를
  덮지 않는다(스펙 §7 — 의미 우선 보존). EP-1 경계는 CR tdocNumber 전건 R5-/R5S 접두
  단언으로 강제(위반 시 중단).
사용: python3 scripts/tsg/RAN/email/RAN5/phase-3/neo4j/04_generate_cr_anchors.py [--limit N]
LLM 호출: 0 (결정론 키 매칭만 — 임베딩·질의 호출도 없음)
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import importlib.util
import json
import re
import sys
import time
from contextlib import closing
from pathlib import Path

from neo4j import GraphDatabase
from qdrant_client import QdrantClient

# S3 스크립트의 접속·상수를 그대로 재사용(설정 drift 0)
_S3_PATH = Path(__file__).resolve().parent / "01_generate_hard_anchors.py"
_spec = importlib.util.spec_from_file_location("hard_anchor_s3", _S3_PATH)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)
from common.atomic_io import write_json_atomic

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PROBE_STATS = _ROOT / "logs/tsg/RAN/email/RAN5/phase-3/verification/cr_channel_s1_probe.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-3/s4_cr_channel_stats.json"
BATCH = 4000

RX_TDOC = re.compile(r"^R[1-5]-\d{6,7}$", re.I)

# 스펙 §7: ON CREATE SET만 — 의미 tdoc 채널이 같은 (cid, uri) 키를 점유한 기존 엣지 보존
CY_CR = (
    "UNWIND $rows AS r "
    "MATCH (t:CR {tdocNumber: r.tn}) "
    "MERGE (m:EmailMessage {id: r.mid}) "
    "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
    "ON CREATE SET a.relevance_score=$rel, a.temporal_validity=$ts, a.source_tier=$tier, "
    "a.state=$state, a.channel='cr', a.match_key=r.mk "
    "RETURN count(*) AS n_total, "
    "sum(CASE WHEN a.channel='cr' THEN 1 ELSE 0 END) AS n_cr, "
    "sum(CASE WHEN a.channel='tdoc' THEN 1 ELSE 0 END) AS n_tdoc_preserved")


def preload(driver):
    """CR toUpper→저장값 조인 맵(+EP-1·FK 단언) / 의미 tdoc 채널 cid→top-1 맵."""
    with driver.session() as s:
        # MERGE MATCH (t:CR {tdocNumber}) 가 라벨 전량 스캔이 되지 않도록 필수 인덱스 보장.
        # 인덱스 부재 시 페어당 O(CR수) 스캔 → 대형 WG 에서 2패스 정지. 멱등.
        s.run("CREATE INDEX cr_tdocnumber IF NOT EXISTS "
              "FOR (c:CR) ON (c.tdocNumber)").consume()
        s.run("CALL db.awaitIndexes(180)").consume()
        n_null = s.run("MATCH (c:CR) WHERE c.tdocNumber IS NULL "
                       "RETURN count(c) AS n").single()["n"]
        if n_null != 0:
            sys.exit(f"ABORT(FK): tdocNumber null CR {n_null}건 — 앵커 생성 중단")
        non_r5 = s.run("MATCH (c:CR) WHERE NOT (toUpper(c.tdocNumber) STARTS WITH 'R5-' OR toUpper(c.tdocNumber) STARTS WITH 'R5S') "
                       "RETURN count(c) AS n").single()["n"]
        if non_r5 != 0:
            sys.exit(f"ABORT(EP-1): R5-/R5S 접두가 아닌 CR {non_r5}건 — 앵커 생성 중단")
        join_map = {}
        for r in s.run("MATCH (c:CR) RETURN toUpper(c.tdocNumber) AS up, "
                       "c.tdocNumber AS stored"):
            if (not isinstance(r["up"], str) or not isinstance(r["stored"], str)
                    or not r["stored"].strip() or r["up"] != r["stored"].upper()
                    or not r["up"].startswith(("R5-", "R5S"))):
                raise ValueError("CR tdocNumber 조인 키가 올바르지 않음")
            if r["up"] in join_map:
                sys.exit(f"ABORT(FK): toUpper 충돌 tdocNumber {r['up']} — 앵커 생성 중단")
            join_map[r["up"]] = r["stored"]
        # 의미 tdoc 채널 엣지 전량: cid → 타깃 tdocNumber(대문자) — 동의율 재계측용
        top1 = {}
        for r in s.run("MATCH (:EmailMessage)-[a:ANCHORS {channel:'tdoc'}]->(t) "
                       "RETURN a.context_chunk_id AS cid, toUpper(t.tdocNumber) AS tn"):
            if any(not isinstance(r[key], str) or not r[key].strip() for key in ("cid", "tn")):
                raise ValueError("semantic tdoc cid/tdocNumber 문자열 필요")
            if r["cid"] in top1 and top1[r["cid"]] != r["tn"]:
                raise ValueError(f"semantic tdoc targets disagree: {r['cid']}")
            top1[r["cid"]] = r["tn"]
        live_before = s.run(
            "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel='cr' AND r.state='candidate' "
            "RETURN count(r) AS n").single()["n"]
    print(f"[preload] cr_nodes={len(join_map)} semantic_tdoc_edges={len(top1)} "
          f"live_cr_before={live_before}")
    return join_map, top1, live_before


def flush(sess, rows, rel, run_ts, cnt):
    if not rows:
        return
    cnt["submitted"] += len(rows)
    rec = sess.run(CY_CR, rows=rows, rel=rel, ts=run_ts,
                   tier=s3.SOURCE_TIER, state=s3.STATE).single()
    cnt["matched"] += rec["n_total"]
    cnt["written_cr"] += rec["n_cr"]
    cnt["tdoc_preserved"] += rec["n_tdoc_preserved"]


def run(limit: int | None):
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    t0 = time.time()
    probe = json.loads(PROBE_STATS.read_text())
    basis = probe.get("cr_agree_tdoc") if isinstance(probe, dict) else None
    if (not isinstance(basis, dict) or type(basis.get("agree")) is not int
            or type(basis.get("total")) is not int
            or not 0 <= basis["agree"] <= basis["total"] or basis["total"] <= 0):
        raise ValueError("CR 프로브 정수 동의 수 0 <= agree <= total, total > 0 필요")
    rel = round(basis["agree"] / basis["total"], 6)
    if not (0.0 < rel < 1.0):
        sys.exit(f"ABORT: 동의율 도출값 범위 위반 rel_cr={rel} (스펙 §4.2)")
    print(f"[rates] cr={rel} (PRIMARY=cr_agree_tdoc {basis['agree']}/{basis['total']})")

    run_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with closing(QdrantClient(host="localhost", port=6333, timeout=120)) as qc:
        email_total = qc.count(s3.EMAIL_COLL, exact=True).count
        scan = s3.EmailPointScan(email_total)
        if type(email_total) is not int or email_total < 0:
            raise ValueError("email 포인트 수는 0 이상 정수여야 함")
        with closing(GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)) as driver:
            join_map, top1, live_before = preload(driver)

            cnt = {"chunks_scanned": 0, "chunks_citing_cr": 0,
                   "submitted": 0, "matched": 0, "written_cr": 0, "tdoc_preserved": 0}
            crs_matched = set()
            agree, total = 0, 0
            rows = []
            offset = None

            # 1패스: 페어 수집 + 동의율 재계측(쓰기는 재계측 검증 뒤 — 스펙 §4.2 드리프트 가드)
            while True:
                pts, offset = qc.scroll(
                    s3.EMAIL_COLL,
                    limit=min(2000, limit - cnt["chunks_scanned"]) if limit is not None else 2000,
                    offset=offset,
                    with_payload=["chunkId", "messageId", "bracketIds"], with_vectors=False)
                scan.next_offset(offset)
                for p in pts:
                    if limit is not None and cnt["chunks_scanned"] >= limit:
                        break
                    pl = scan.payload(p.id, p.payload)
                    cid, mid = pl["chunkId"], pl["messageId"]
                    cnt["chunks_scanned"] += 1
                    ids = pl.get("bracketIds")
                    if ids is None:
                        ids = []
                    if isinstance(ids, str):
                        ids = [ids]
                    if not isinstance(ids, list) or any(not isinstance(value, str) for value in ids):
                        raise ValueError("bracketIds must be a string or list of strings")
                    cited = {b.strip().upper() for b in ids
                             if b and RX_TDOC.match(b.strip())} & join_map.keys()
                    if not cited:
                        continue
                    cnt["chunks_citing_cr"] += 1
                    crs_matched.update(cited)
                    t1 = top1.get(cid)
                    if t1 is not None:
                        total += 1
                        agree += int(t1 in cited)
                    for up in sorted(cited):
                        stored = join_map[up]
                        rows.append({"mid": mid, "cid": cid, "uri": stored,
                                     "tn": stored, "mk": up})
                if cnt["chunks_scanned"] and cnt["chunks_scanned"] % 50000 < 2000:
                    print(f"  progress: chunks={cnt['chunks_scanned']} "
                          f"pairs={len(rows)} ({round(time.time() - t0)}s)")
                if offset is None or (limit is not None and cnt["chunks_scanned"] >= limit):
                    break

            scan.finish(qc.count(s3.EMAIL_COLL, exact=True).count, limit=limit)
            if limit is None and (agree, total) != (basis["agree"], basis["total"]):
                sys.exit(f"ABORT(드리프트): 전량 재계측 동의율 {agree}/{total} ≠ "
                         f"프로브 기준 {basis['agree']}/{basis['total']} — 상수 재도출 필요")

            # 2패스: 배치 쓰기 (ON CREATE SET — 스펙 §7)
            with driver.session() as sess:
                for i in range(0, len(rows), BATCH):
                    flush(sess, rows[i:i + BATCH], rel, run_ts, cnt)
                live_after = sess.run(
                    "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel='cr' AND r.state='candidate' "
                    "RETURN count(r) AS n").single()["n"]

    out = {"run_ts": run_ts,
           "relevance_basis": {"cr": {"rate": rel, "primary": "cr_agree_tdoc",
                                      **basis,
                                      "recount": {"agree": agree, "total": total}}},
           **cnt,
           "distinct_crs_matched": len(crs_matched),
           "live_candidate_counts": {"cr": live_after},
           "live_cr_before": live_before,
           "created_new": live_after - live_before,
           "write_discrepancy": {"cr": cnt["submitted"] - cnt["matched"]},
           "elapsed_sec": round(time.time() - t0, 1)}
    # 스모크(--limit)는 정본 전량-런 기록을 덮지 않도록 별도 파일에 기록
    out_path = (OUT_PATH.with_name(OUT_PATH.stem + ".smoke.json")
                if limit is not None else OUT_PATH)
    write_json_atomic(out_path, out)
    print("##METRICS##")
    print(json.dumps(out, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="E-3 S4 결정론 cr 채널 앵커 생성")
    ap.add_argument("--limit", type=int, default=None,
                    help="스캔 청크 수 상한(스모크 전용 — 동의율 드리프트 가드 생략)")
    args = ap.parse_args()
    # 전량 여부를 limit is None 하나로 가른다(드리프트 가드 · scroll 중단 · 출력 경로가 같은 술어).
    if args.limit is not None and args.limit <= 0:
        ap.error("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    run(args.limit)


if __name__ == "__main__":
    main()
