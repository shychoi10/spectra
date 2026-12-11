"""cr_channel_s1_probe.py — A-1 처분(전용 결정론 `cr` 채널) S1 설계 실측 프로브.

배경: E-6 S0 프로브(기록 = logs/tsg/RAN/email/RAN1/phase-6/s0_cr_anchor_recall.json)가 email 이 인용한 distinct CR 과
앵커된 CR 사이의 recall 격차를 실측했다. 처분 = meeting/agenda(03_generate_deterministic_anchors.py)와
동형의 결정론 채널 `cr` 신설. 본 프로브는 spec 개정 전에 설계를 결정하는 양을 실측한다:
  (1) CR 노드 토폴로지 — :Tdoc 이중라벨 여부, tdocNumber 유일성(모호 tdocNumber 수),
      R3- 접두 분포, null 수 → entity_URI FK 적격성과 EP-1형 assert 설계.
  (2) 결정론 페어 볼륨 — (chunk, CR)·(message, CR) distinct 페어, distinct CR
      (신설 후 recall 상한), 청크당 인용 CR 분포.
  (3) MERGE 키 충돌 — 의미 tdoc 채널 엣지와 (context_chunk_id, entity_URI)가 겹치는
      페어 수(= ON CREATE SET 가 보호해야 할 기존 엣지 수).
  (4) 동의율 — meeting_agree_tdoc 동형: CR을 인용한 청크 중 의미 tdoc 채널 top-1이
      그 인용 CR을 가리키는 비율 → cr 채널 relevance 상수의 도출 근거.

읽기 전용: Qdrant scroll(payload만) + Neo4j MATCH. 그래프/컬렉션 쓰기 0. LLM 호출 0.
"""
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402  자격증명 정본 = 저장소 루트 .env
sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-3"))
from semantic_anchors import EmailPointScan  # noqa: E402

BASE = "http://localhost:6333"
COLL = "ran3_email_chunks"
PAGE = 512
URI = axis.bolt_uri("RAN3")

RX_TDOC = re.compile(r"^R[1-5]-\d{6,7}$", re.I)

def main():
    out = {}
    drv = GraphDatabase.driver(URI, auth=credentials.neo4j_auth())

    try:
        # ---------- (1) CR topology ----------
        with drv.session(default_access_mode=READ_ACCESS) as s:
            out["cr_total"] = s.run("MATCH (c:CR) RETURN count(c) AS n").single()["n"]
            out["cr_and_tdoc_label"] = s.run(
                "MATCH (c:CR) WHERE c:Tdoc RETURN count(c) AS n").single()["n"]
            out["cr_tdocNumber_null"] = s.run(
                "MATCH (c:CR) WHERE c.tdocNumber IS NULL RETURN count(c) AS n").single()["n"]
            out["cr_tdocNumber_distinct"] = s.run(
                "MATCH (c:CR) WHERE c.tdocNumber IS NOT NULL "
                "RETURN count(DISTINCT toUpper(c.tdocNumber)) AS n").single()["n"]
            amb = s.run(
                "MATCH (c:CR) WHERE c.tdocNumber IS NOT NULL "
                "WITH toUpper(c.tdocNumber) AS tn, count(*) AS k WHERE k > 1 "
                "RETURN count(*) AS groups, sum(k) AS nodes").single()
            out["cr_tdocNumber_ambiguous"] = {"groups": amb["groups"], "nodes": amb["nodes"]}
            out["cr_tdocNumber_prefix"] = {
                r["p"]: r["n"] for r in s.run(
                    "MATCH (c:CR) WHERE c.tdocNumber IS NOT NULL "
                    "RETURN left(toUpper(c.tdocNumber), 3) AS p, count(*) AS n ORDER BY n DESC")}
            cr_set = {r["tn"] for r in s.run(
                "MATCH (c:CR) WHERE c.tdocNumber IS NOT NULL "
                "RETURN DISTINCT toUpper(c.tdocNumber) AS tn")}

            # 의미 tdoc 채널 엣지 전량: context_chunk_id -> 타깃 tdocNumber (단일 쿼리, dict화)
            top1 = {}
            for r in s.run("MATCH (:EmailMessage)-[a:ANCHORS {channel:'tdoc'}]->(t) "
                           "RETURN a.context_chunk_id AS cid, toUpper(t.tdocNumber) AS tn"):
                cid, tn = r["cid"], r["tn"]
                if not isinstance(cid, str) or not cid.strip() or not isinstance(tn, str) or not tn.strip():
                    raise ValueError("Semantic top-1 chunk/tdoc identity is missing")
                if cid in top1 and top1[cid] != tn:
                    raise ValueError(f"Contradictory semantic top-1 targets: {cid}")
                top1[cid] = tn
            out["semantic_tdoc_edges"] = len(top1)

        # ---------- (2)(3)(4) Qdrant scroll ----------
        def request_result(operation, body):
            req = urllib.request.Request(f"{BASE}/collections/{COLL}/points/{operation}",
                                         data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=60) as response:
                return json.load(response)["result"]

        def count_points():
            count = request_result("count", {"exact": True})["count"]
            if type(count) is not int or count < 0:
                raise ValueError("Email point count must be a nonnegative integer")
            return count

        def scroll(offset):
            body = {"limit": PAGE, "with_payload": ["chunkId", "messageId", "bracketIds"],
                    "with_vector": False}
            if offset is not None:
                body["offset"] = offset
            r = request_result("scroll", body)
            return r["points"], r.get("next_page_offset")

        scan = EmailPointScan(count_points())
        n_chunks = 0
        chunks_citing_cr = 0
        pair_cids = set()          # (cid, crTn)
        messages = set()
        crs = set()
        agree = 0
        total = 0
        merge_collisions = 0       # (cid, crTn) 페어 중 의미 tdoc 엣지가 같은 키를 이미 점유
        cited_per_chunk = Counter()
        offset = None
        while True:
            pts, offset = scroll(offset)
            scan.next_offset(offset)
            for p in pts:
                if not isinstance(p, dict):
                    raise ValueError("Email point must be an object")
                pl = scan.payload(p.get("id"), p.get("payload"))
                cid, mid = pl["chunkId"], pl["messageId"]
                n_chunks += 1
                ids = pl.get("bracketIds")
                if ids is None:
                    ids = []
                if isinstance(ids, str):
                    ids = [ids]
                if not isinstance(ids, list) or any(not isinstance(value, str) for value in ids):
                    raise ValueError("bracketIds must be a string or list of strings")
                cited = {b.strip().upper() for b in ids
                         if b and RX_TDOC.match(b.strip())} & cr_set
                if not cited:
                    continue
                chunks_citing_cr += 1
                cited_per_chunk[len(cited)] += 1
                crs.update(cited)
                messages.update((mid, tn) for tn in cited)
                t1 = top1.get(cid)
                for tn in cited:
                    pair_cids.add((cid, tn))
                    if t1 == tn:
                        merge_collisions += 1
                if t1 is not None:
                    total += 1
                    agree += int(t1 in cited)
            if offset is None:
                break
            if n_chunks and n_chunks % 51200 == 0:
                print(f"...scanned {n_chunks}", file=sys.stderr)

        scan.finish(count_points())
        out.update({
            "chunks_scanned": n_chunks,
            "chunks_citing_cr": chunks_citing_cr,
            "cited_cr_count_per_chunk": dict(sorted(cited_per_chunk.items())),
            "pairs_chunk_cr": len(pair_cids),
            "pairs_message_cr": len(messages),
            "distinct_crs_cited": len(crs),
            "merge_key_collisions_with_semantic_tdoc": merge_collisions,
            "cr_agree_tdoc": {"agree": agree, "total": total},
        })
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        drv.close()


if __name__ == "__main__":
    main()
