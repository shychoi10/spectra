#!/usr/bin/env python3
"""s2_probe_qdrant_join.py — E-5 S2 Qdrant 조인 무결성 프로브(읽기 전용, RAN1)

anchor_injection_spec.md §2.3(context_chunk_id == ran1_email_chunks.chunkId, payload
filter fetch; point-id ≠ chunkId) · §3 · §5.1 레코드 필드를 라이브로 검증한다:
  (A) 컬렉션 info: points_count · vector(size/distance)
  (B) point-id(int) ≠ payload.chunkId(문자열) · payload key 전수
  (C) 앵커 context_chunk_id 표본 → payload chunkId 필터 fetch 라운드트립(조인 유일성)
      + §5.1 레코드 필드(roundNum·senderKey·sentDate·subject·text) 회수 가능성

읽기 전용(scroll/get 만). 앵커 cid 표본은 s2_anchor_inventory.json 에서 로드.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
QDRANT = "http://localhost:6333"
COLL = "ran1_email_chunks"
INV_PATH = _ROOT / "logs/tsg/RAN/email/RAN1/phase-5/verification/s2_anchor_inventory.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN1/phase-5/verification/s2_qdrant_join.json"


def _get(path):
    with urllib.request.urlopen(f"{QDRANT}{path}", timeout=30) as r:
        return json.load(r)


def _post(path, body):
    req = urllib.request.Request(
        f"{QDRANT}{path}", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_by_chunkid(cid, fields):
    body = {"filter": {"must": [{"key": "chunkId", "match": {"value": cid}}]},
            "limit": 3, "with_payload": fields, "with_vector": False}
    return _post(f"/collections/{COLL}/points/scroll", body)["result"]["points"]


def main():
    out = {"qdrant": QDRANT, "collection": COLL}

    info = _get(f"/collections/{COLL}")["result"]
    vc = info["config"]["params"]["vectors"]
    out["collection_info"] = {
        "status": info["status"], "points_count": info["points_count"],
        "vector_size": vc.get("size"), "distance": vc.get("distance")}

    # 임의 1점: id vs chunkId + payload keys
    p0 = _post(f"/collections/{COLL}/points/scroll",
               {"limit": 1, "with_payload": True, "with_vector": False}
               )["result"]["points"][0]
    out["sample_point"] = {
        "id": p0["id"], "id_type": type(p0["id"]).__name__,
        "payload_chunkId": p0["payload"].get("chunkId"),
        "id_equals_chunkId": str(p0["id"]) == str(p0["payload"].get("chunkId")),
        "payload_keys": sorted(p0["payload"].keys())}

    # 앵커 cid 표본 → 조인 라운드트립
    inv = json.loads(INV_PATH.read_text())
    cids = [c["cid"] for c in inv.get("cid_samples", [])]
    rec_fields = ["chunkId", "threadKey", "roundNum", "senderKey", "sentDate",
                  "subject", "text"]
    joins = []
    for cid in cids:
        pts = fetch_by_chunkid(cid, rec_fields)
        entry = {"cid": cid, "hits": len(pts), "unique": len(pts) == 1}
        if pts:
            pl = pts[0]["payload"]
            entry["record"] = {
                "pointId": pts[0]["id"],
                "roundNum": pl.get("roundNum"), "senderKey": pl.get("senderKey"),
                "sentDate": pl.get("sentDate"),
                "subject": (pl.get("subject") or "")[:60],
                "has_text": bool(pl.get("text")),
                "text_len": len(pl.get("text") or "")}
        joins.append(entry)
    out["join_roundtrip"] = joins
    out["join_summary"] = {
        "n_probed": len(joins),
        "n_hit": sum(1 for j in joins if j["hits"] >= 1),
        "n_unique": sum(1 for j in joins if j["unique"]),
        "all_fields_present": all(
            j.get("record", {}).get("sentDate") is not None
            and j.get("record", {}).get("has_text") for j in joins if j["hits"])}

    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print("collection_info:", out["collection_info"])
    print("sample_point.id_equals_chunkId:", out["sample_point"]["id_equals_chunkId"],
          "| id_type:", out["sample_point"]["id_type"])
    print("payload_keys:", out["sample_point"]["payload_keys"])
    print("join_summary:", out["join_summary"])
    for j in joins:
        r = j.get("record", {})
        print(f"  {j['cid']:24s} hits={j['hits']} unique={j['unique']} "
              f"round={r.get('roundNum')} sentDate={r.get('sentDate')} "
              f"text_len={r.get('text_len')} subj={r.get('subject','')!r}")
    print(f"\n기록 → {OUT_PATH.relative_to(_ROOT)}")


if __name__ == "__main__":
    main()
