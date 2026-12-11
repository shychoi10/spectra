#!/usr/bin/env python3
"""e3_tiebreak_totalorder_probe.py — §4.1 전순서 규칙의 반증 시험 (읽기 전용)

재실행 전에 그래프를 건드리지 않고 확인해야 하는 두 가지를 실측한다.

  T1 전순서 폐쇄: 동점군(코사인 비트 동일) 안에서 tiebreak_key 가 **유일 최소**를 갖는가.
     키가 동률인 쌍이 하나라도 있으면 min() 은 다시 입력 순서에 의존 → 재실행 비결정론이
     남는다. 이것이 §4.1 이 주장하는 "전순서"의 반증 가능한 형태다.

  T2 신호의 방향: corroboration 이 갈라주는 동점군에서 규칙이 **인용된/일치하는** 쪽을
     고르는가 (기존 flip probe 가 근거로 든 R1-2108265 사례를 포함).

표본 = CQ-3-9 와 동일한 seeded 500 청크(SEED 1729) — 게이트가 보는 모집단과 같은 자리에서
잰다. 그래프 쓰기 없음.
"""
import importlib.util, json, random
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase
from qdrant_client import QdrantClient, models as qm

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

load_dotenv(ROOT / ".env")
_S3 = ROOT / "scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py"
_sp = importlib.util.spec_from_file_location("s3", _S3)
s3 = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(s3)

EMAIL_FIELDS = ["chunkId", "messageId", "subject", "bracketIds", "meetingAnchors"]
CHS = ("tdoc", "resolution", "section")
SEED, N = 1729, 500

qc = QdrantClient(url="http://localhost:6333", timeout=600)
drv = GraphDatabase.driver(axis.bolt_uri("RAN1"),
                           auth=credentials.neo4j_auth())

email_map, off = {}, None
while True:
    pts, off = qc.scroll(s3.EMAIL_COLL, limit=10000, offset=off,
                         with_payload=["chunkId"], with_vectors=False)
    for p in pts:
        email_map[(p.payload or {})["chunkId"]] = p.id
    if off is None:
        break
sample = random.Random(SEED).sample(sorted(email_map), N)
ids = [email_map[c] for c in sample]
pts = []
for i in range(0, len(ids), 200):
    pts.extend(qc.retrieve(s3.EMAIL_COLL, ids=ids[i:i + 200],
                           with_payload=EMAIL_FIELDS, with_vectors=True))

tdoc_set, res_meet, res_tokens, section_ids = s3.preload(drv)
vecs = [p.vector for p in pts]
hits_by_ch = {c: [] for c in CHS}
for ch in CHS:
    coll, fields = s3.CHANNELS[ch]
    for i in range(0, len(vecs), 128):
        hits_by_ch[ch].extend(qc.query_batch_points(coll, requests=[
            qm.QueryRequest(query=v, limit=s3.TOP_K, with_payload=fields)
            for v in vecs[i:i + 128]]))

tie_groups = 0
key_collisions = []          # T1 반증 증거: 동점군 안 키 동률 쌍
discriminated = Counter()    # T2: 어느 키에서 갈렸는가
examples = []

for i, p in enumerate(pts):
    hp_e = p.payload or {}
    cid = hp_e.get("chunkId")
    # 생성 스크립트 run() 과 동일한 방식으로 신호 입력을 만든다(재유도 동치).
    subj_toks = s3.tokenize(hp_e.get("subject") or "")
    br_tdocs = s3.extract_bracket_tdocs(hp_e.get("bracketIds"))
    meet_keys = {s3.norm_meet_key(t) for t in (hp_e.get("meetingAnchors") or [])} - {None}
    for ch in CHS:
        hits = hits_by_ch[ch][i].points
        if not hits:
            continue
        best = max(h.score for h in hits)
        tied = [h for h in hits if h.score == best]
        if len(tied) < 2:
            continue
        tie_groups += 1
        keys = [s3.tiebreak_key(h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens)
                for h in tied]
        if len(set(keys)) != len(keys):
            key_collisions.append((cid, ch, keys))
        chosen = min(zip(keys, tied), key=lambda kt: kt[0])
        # 어느 자리에서 갈렸는지 = 최소키와 다른 키가 처음 달라지는 인덱스
        others = [k for k in keys if k != chosen[0]]
        pos = None
        for k in others:
            for j in range(len(k)):
                if k[j] != chosen[0][j]:
                    pos = j if pos is None else min(pos, j)
                    break
        if pos is None:
            # 모든 키가 최소키와 같다 = T1 반증. 갈린 자리가 없으므로 위치를 세지 않는다.
            discriminated["undiscriminated"] += 1
            continue
        discriminated[["bracket", "meeting", "subject", "uri", "point_id"][pos]] += 1
        if pos in (0, 1) and len(examples) < 6:
            examples.append({
                "chunk": cid, "channel": ch, "score": best,
                "tie_size": len(tied),
                "bracketIds_cited": sorted(br_tdocs)[:4],
                "chosen_uri": chosen[0][3],
                "rejected_uris": [k[3] for k in others],
                "discriminated_at": ["bracket", "meeting", "subject", "uri", "point_id"][pos],
            })

print(json.dumps({
    "sample_chunks": N,
    "tie_groups_found": tie_groups,
    "T1_key_collisions_in_tie_group": len(key_collisions),   # 0 이어야 전순서
    "T2_discriminated_at": dict(discriminated),
    "examples": examples,
}, ensure_ascii=False, indent=2))
drv.close()
