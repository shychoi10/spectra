#!/usr/bin/env python3
"""02_kg_vdb_crosscheck.py — TSG_RAN KG(Neo4j 7692)↔VDB(Qdrant tsgran_tr_sections) 정합 교차검증.

VDB tsgran_tr_sections 전 포인트를 scroll하여 distinct trNumber 집합을 모으고, KG의
TechnicalReport.trNumber 집합과 정확히 일치하는지(대칭차 0) 검증한다. TSG_RAN KG는
Section 노드를 두지 않으므로(절 본문=VDB 소관) 교차검증 granularity = TR-number.
VDB 쪽은 파싱 산출물(vectordb/parsed/tr/TSG_RAN/*/chunks.json)과도 맞춘다 — 포인트 수,
chunkId 집합, 같은 chunkId 의 본문이 모두 파싱 결과와 같아야 한다. 기대값을 상수로 박아 두면
재파싱 뒤 같은 수 · 같은 id 로 본문만 바뀐 포인트를 못 보고, 수가 바뀌면 맞는 적재도 실패로 읽는다.

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-9/README.md (KG↔VDB 정합 검증 절차)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport
Cycle: TSG_RAN TR ingestion — DEFER kg_link CQ를 실행 가능 standalone 검증으로 구현.
배경: 두 저장소가 동일 TR 모집단(10종)을 가리키는지 어휘-독립 집합 동치로 확증.
LLM 호출: 없음(순수 집합 비교, 임베딩/합성/판정 0건).

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py

Output: logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
from datetime import datetime
from pathlib import Path

from neo4j import GraphDatabase
from qdrant_client import QdrantClient

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402

NEO4J_URI = axis.bolt_uri("TSG_RAN")
NEO4J_AUTH = credentials.neo4j_auth()
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
COLLECTION = "tsgran_tr_sections"
PARSED_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "TSG_RAN"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-9" / "kg_vdb_crosscheck.json"


def collect_vdb(client: QdrantClient) -> dict:
    """VDB 전 포인트 scroll → distinct trNumber 집합 + TR별 청크 수 + 총 포인트 수."""
    per_tr: dict[str, int] = {}
    texts: dict[str, str] = {}
    total = 0
    next_offset = None
    while True:
        points, next_offset = client.scroll(
            collection_name=COLLECTION,
            limit=256,
            offset=next_offset,
            with_payload=["trNumber", "chunkId", "text"],
            with_vectors=False,
        )
        for p in points:
            payload = p.payload or {}
            total += 1
            texts[payload.get("chunkId") or f"<no chunkId: point {p.id}>"] = payload.get("text")
            tr = payload.get("trNumber")
            if tr is None:
                continue
            per_tr[tr] = per_tr.get(tr, 0) + 1
        if next_offset is None:
            break
    return {"trNumbers": set(per_tr.keys()), "perTr": per_tr, "pointCount": total,
            "texts": texts}


def collect_parsed() -> dict[str, str]:
    """파싱 산출물 chunkId → 본문. VDB 가 맞춰야 할 기대값의 출처."""
    texts: dict[str, str] = {}
    for f in sorted(PARSED_DIR.glob("*/chunks.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        # 쓰는 곳(tr-parser/01_parse_tr_chunks.py)은 늘 {"chunks": [...]} 꼴이다. 다른 꼴을
        # 0 건으로 삼키면 그 TR 의 청크가 기대값에서 빠져 VDB 쪽만 남은 것으로 읽힌다.
        if not (isinstance(data, dict) and "chunks" in data):
            raise ValueError(f"chunks.json 의 꼴을 모른다 — {f}: 'chunks' 열쇠가 있는 객체가 아니다")
        for c in data["chunks"]:
            texts[c["chunkId"]] = c.get("text")
    return texts


def collect_kg(driver) -> set[str]:
    """KG TechnicalReport.trNumber 집합."""
    with driver.session(default_access_mode="READ") as session:
        rows = session.run(
            "MATCH (t:TechnicalReport) RETURN t.trNumber AS tr"
        )
        return {r["tr"] for r in rows if r["tr"] is not None}


def main() -> int:
    qclient = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        vdb = collect_vdb(qclient)
        kg_set = collect_kg(driver)
    finally:
        driver.close()
    parsed = collect_parsed()

    vdb_set = vdb["trNumbers"]
    only_in_vdb = sorted(vdb_set - kg_set)
    only_in_kg = sorted(kg_set - vdb_set)
    set_match = (len(only_in_vdb) == 0 and len(only_in_kg) == 0)
    expected_points = len(parsed)
    count_match = (vdb["pointCount"] == expected_points)
    only_in_vdb_chunks = sorted(set(vdb["texts"]) - set(parsed))
    only_in_parsed_chunks = sorted(set(parsed) - set(vdb["texts"]))
    text_mismatch = sorted(cid for cid in set(parsed) & set(vdb["texts"])
                           if parsed[cid] != vdb["texts"][cid])
    parse_match = not (only_in_vdb_chunks or only_in_parsed_chunks or text_mismatch)
    overall_pass = set_match and count_match and parse_match and expected_points > 0

    result = {
        "metadata": {
            "checkedAt": datetime.now().isoformat(timespec="seconds"),
            "collection": COLLECTION,
            "neo4jUri": NEO4J_URI,
            "expectedPoints": expected_points,
            "expectedFrom": str(PARSED_DIR.relative_to(PROJECT_ROOT)),
        },
        "vdb": {
            "pointCount": vdb["pointCount"],
            "distinctTrCount": len(vdb_set),
            "trNumbers": sorted(vdb_set),
            "chunksPerTr": dict(sorted(vdb["perTr"].items())),
        },
        "kg": {
            "technicalReportCount": len(kg_set),
            "trNumbers": sorted(kg_set),
        },
        "crosscheck": {
            "setMatch": set_match,
            "countMatch": count_match,
            "onlyInVdb": only_in_vdb,
            "onlyInKg": only_in_kg,
            "parseMatch": parse_match,
            "chunksOnlyInVdb": only_in_vdb_chunks,
            "chunksOnlyInParsed": only_in_parsed_chunks,
            "textMismatch": text_mismatch,
            "pass": overall_pass,
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"VDB points: {vdb['pointCount']} (expected {expected_points} = parsed chunks) "
          f"countMatch={count_match}")
    print(f"parseMatch={parse_match} chunksOnlyInVdb={len(only_in_vdb_chunks)} "
          f"chunksOnlyInParsed={len(only_in_parsed_chunks)} textMismatch={len(text_mismatch)}")
    print(f"VDB distinct TR: {len(vdb_set)} | KG TechnicalReport: {len(kg_set)}")
    print(f"setMatch={set_match} onlyInVdb={only_in_vdb} onlyInKg={only_in_kg}")
    print(f"=> {'PASS' if overall_pass else 'FAIL'}  (written {OUTPUT_PATH})")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
