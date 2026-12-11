#!/usr/bin/env python3
"""01_validate_email_vdb_cq.py — E층(이메일 심의) RAN4 Phase-2 VDB-stage CQ 게이트 검증 (S4)

Spec: docs/tsg/RAN/email/RAN4/phase-2/design-spec/email_vdb_specs.md §9 (CQ)
Ontology: ontology/schema/email-ontology.ttl — D tdoc-ontology.ttl 동결
Cycle: Email Layer E / E-2 / S4 (VDB 결과검수 게이트)
배경:
    E-2(VDB) self-judging CQ 8개(coverage / fk-integrity×2 / point-chunk-identity /
    token-bound / vector-config / anchor-signal-inheritance / chunk-distribution)를
    Qdrant(ran4_email_chunks) scroll + Neo4j(RAN4) 조인 + threads.jsonl 독립
    재스트림으로 실행. E-1 러너(01_validate_email_cq.py)는 Neo4j-only 라
    Qdrant scroll/count 가 섞인 E-2 를 못 돌리므로 별도 러너(중복 아님).
    각 CQ 는 actual/expected/pass 를 런타임 도출(하드코딩 임계값 금지 §0.1;
    고정 상수 = Cosine·HARD_MAX=7500 D-정합만 · 차원은 공간 선언). CQ1 의 empty 는 로더
    ##METRICS## 가 아니라 threads.jsonl 독립 재스트림으로 재계산(비순환).
    §3.5 게이트: CQ1~7 blocking 전부 PASS 아니면 exit 1(E-3 착수 금지). CQ8 기록형.
사용: python3 scripts/tsg/RAN/email/RAN4/phase-2/validation/01_validate_email_vdb_cq.py
LLM 호출: 없음
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, READ_ACCESS
from qdrant_client import QdrantClient

__version__ = "1.0.0"

# scripts/tsg/RAN/email/RAN4/phase-2/validation/ 에서 .git 보유 조상 = 저장소 루트
PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
URI = axis.bolt_uri("RAN4")

QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
COLLECTION = "ran4_email_chunks"

# D-정합 고정 상수 (임계값 아님 — 벡터 구성/토큰 상한 계약). 차원만은 여기 적지 않는다 —
# 컬렉션이 사는 공간의 선언 한 자리에서 읽는다. 리터럴로 박아 두면 공간을 다시 지어도 이 파일이
# 옛 차원을 든 채 남아, 게이트가 실물이 아니라 제 손글씨를 재게 된다(적재기와 같은 관용구).
from common.embedding_registry import encoder_for  # noqa: E402

EMBED_DIM = encoder_for(COLLECTION).dim
DISTANCE_NAME = "Cosine"
HARD_MAX = 7500

JSONL = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "email" / "RAN4" / "threads.jsonl"
LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "email" / "RAN4" / "phase-2"
LOAD_LOG = LOG_DIR / "load.log"
CQ_DATASET_PATH = LOG_DIR / "cq_test_dataset.json"
OUTPUT_PATH = LOG_DIR / "cq_vdb_results.json"

SCROLL_BATCH = 10000


# ---------------------------------------------------------------------------
# 독립 재측정 소스 (비순환)
# ---------------------------------------------------------------------------
def restream_empty_and_total() -> tuple[int, int, set[str]]:
    """정규 메일을 다시 읽어 메시지·빈 본문·전체 빈 본문 스레드를 독립 측정합니다."""
    summary = source_body_summary(JSONL)
    return summary["messages_total"], summary["messages_empty"], summary["empty_threads"]


def parse_metrics_chunks(load_log: Path) -> int | None:
    """load.log 의 ##METRICS## JSON 블록에서 chunks(=로더 산출 청크 수) 파싱."""
    if not load_log.exists():
        return None
    text = load_log.read_text(encoding="utf-8", errors="replace")
    idx = text.rfind("##METRICS##")
    if idx < 0:
        return None
    tail = text[idx + len("##METRICS##"):]
    brace = tail.find("{")
    if brace < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(tail[brace:])
    except json.JSONDecodeError:
        return None
    return obj.get("chunks")


# ---------------------------------------------------------------------------
# Neo4j 조인 소스
# ---------------------------------------------------------------------------
def fetch_neo4j():
    load_dotenv(PROJECT_ROOT / ".env")
    driver = GraphDatabase.driver(URI, auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            kg_msg_count = s.run(
                "MATCH (m:EmailMessage) RETURN count(m) AS n").single()["n"]
            msg_ids = {r["id"] for r in s.run(
                "MATCH (m:EmailMessage) RETURN m.id AS id")}
            delegate_ids = {r["d"] for r in s.run(
                "MATCH (d:Delegate) RETURN d.delegateId AS d")}
            anchors: dict[str, set[str]] = {}
            for r in s.run(
                "MATCH (th:EmailThread)-[:ANCHORS]->(sp:Spec) "
                "RETURN th.threadKey AS tk, collect(sp.specNumber) AS specs"
            ):
                anchors[r["tk"]] = set(r["specs"])
    finally:
        driver.close()
    return kg_msg_count, msg_ids, delegate_ids, anchors


# ---------------------------------------------------------------------------
# Qdrant scroll 집계
# ---------------------------------------------------------------------------
def scroll_qdrant(client: QdrantClient):
    msg_ids: set[str] = set()
    sender_keys: set[str] = set()
    thread_specs: dict[str, set[str]] = {}
    msg_total_chunks: dict[str, int] = {}
    msg_point_counts: dict[str, int] = {}
    max_token = 0
    scrolled = 0
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            with_payload=["messageId", "senderKey", "threadKey",
                          "totalChunks", "tokenCount", "specAnchors"],
            with_vectors=False,
            limit=SCROLL_BATCH,
            offset=offset,
        )
        for p in points:
            pl = p.payload or {}
            if not isinstance(pl, dict) or any(
                    not isinstance(pl.get(key), str) or not pl[key].strip()
                    for key in ("messageId", "senderKey", "threadKey")):
                raise ValueError(f"Point {p.id}: messageId/senderKey/threadKey must be nonempty strings")
            if type(pl.get("tokenCount")) is not int or pl["tokenCount"] < 0:
                raise ValueError(f"Point {p.id}: tokenCount must be a nonnegative integer")
            if type(pl.get("totalChunks")) is not int or pl["totalChunks"] < 1:
                raise ValueError(f"Point {p.id}: totalChunks must be a positive integer")
            if not isinstance(pl.get("specAnchors"), list) or any(
                    not isinstance(value, str) for value in pl["specAnchors"]):
                raise ValueError(f"Point {p.id}: specAnchors must be a string list")
            scrolled += 1
            mid = pl["messageId"]
            msg_ids.add(mid)
            if mid in msg_total_chunks and msg_total_chunks[mid] != pl["totalChunks"]:
                raise ValueError(f"Message {mid}: inconsistent totalChunks")
            msg_total_chunks.setdefault(mid, pl["totalChunks"])
            msg_point_counts[mid] = msg_point_counts.get(mid, 0) + 1
            sender_keys.add(pl["senderKey"])
            max_token = max(max_token, pl["tokenCount"])
            thread_specs.setdefault(pl["threadKey"], set()).update(pl["specAnchors"])
        if offset is None:
            break
    if msg_point_counts != msg_total_chunks:
        raise ValueError("Per-message point counts differ from declared totalChunks")
    return {
        "msg_ids": msg_ids,
        "sender_keys": sender_keys,
        "thread_specs": thread_specs,
        "msg_total_chunks": msg_total_chunks,
        "max_token": max_token,
        "scrolled": scrolled,
    }


def vector_config(client: QdrantClient) -> tuple[int | None, str | None]:
    info = client.get_collection(COLLECTION)
    vectors = info.config.params.vectors
    size = getattr(vectors, "size", None)
    dist = getattr(vectors, "distance", None)
    dist_name = getattr(dist, "value", None) or (str(dist) if dist is not None else None)
    return size, dist_name


# ---------------------------------------------------------------------------
# CQ 판정 (self-judging: 각 항목 actual/expected/pass)
# ---------------------------------------------------------------------------
# WG별 경로·공간 선언을 유지하고 공통 CQ 판정은 한 곳에서 관리한다.
_PHASE2_COMMON = PROJECT_ROOT / "scripts/tsg/RAN/email/common/phase-2"
if str(_PHASE2_COMMON) not in sys.path:
    sys.path.insert(0, str(_PHASE2_COMMON))
from vdb_verdicts import build_verdicts as _build_verdicts, source_body_summary  # noqa: E402


def build_verdicts(neo, qd, empty_body, total_streamed, metrics_chunks,
                   point_count, vec_size, vec_dist, all_empty_body_threads):
    return _build_verdicts(
        neo, qd, empty_body, total_streamed, metrics_chunks,
        point_count, vec_size, vec_dist, all_empty_body_threads,
        embed_dim=EMBED_DIM, distance_name=DISTANCE_NAME, hard_max=HARD_MAX)


def main() -> int:
    with open(CQ_DATASET_PATH, encoding="utf-8") as f:
        dataset = json.load(f)
    rows = dataset.get("questions") if isinstance(dataset, dict) else None
    expected_ids = {f"CQ{i}" for i in range(1, 9)}
    if not isinstance(rows, list) or any(
            not isinstance(q, dict) or not isinstance(q.get("id"), str)
            or any(not isinstance(q.get(key), str) or not q[key].strip()
                   for key in ("category", "question")) for q in rows):
        print("[ERROR] CQ questions must be objects with nonempty id/category/question strings")
        return 1
    questions = {q["id"]: q for q in rows}
    if len(rows) != len(questions) or set(questions) != expected_ids or questions["CQ8"].get("blocking") is not False:
        print("[ERROR] CQ1–CQ8 must each occur once, with CQ8 record-only")
        return 1

    # §7의 CQ1~7은 모두 필수 차단 검사다. 빠지거나 기록형으로 강등되면 측정 전에 중단한다.
    missing_blocking = [f"CQ{i}" for i in range(1, 8)
                        if questions.get(f"CQ{i}", {}).get("blocking") is not True]
    if missing_blocking:
        print(f"[ERROR] 필수 blocking CQ 선언 누락: {', '.join(missing_blocking)}")
        return 1

    print("=" * 80)
    print(f"E층 CQ 게이트: RAN4 Phase-2 VDB-stage {len(questions)}개 (self-judging, Qdrant×Neo4j×stream)")
    print("=" * 80)

    print("[1] threads.jsonl 독립 재스트림 (empty/total, 비순환)…")
    total_streamed, empty_body, all_empty_tk = restream_empty_and_total()
    print(f"    total_streamed={total_streamed}  empty_body={empty_body}  "
          f"all_empty_body_threads={len(all_empty_tk)}")

    print("[2] load.log ##METRICS##.chunks 파싱…")
    metrics_chunks = parse_metrics_chunks(LOAD_LOG)
    print(f"    metrics_chunks={metrics_chunks}")

    print("[3] Neo4j 조인 (EmailMessage/Delegate/ANCHORS)…")
    neo = fetch_neo4j()
    print(f"    kg_message_count={neo[0]}  message_ids={len(neo[1])}  "
          f"delegates={len(neo[2])}  anchored_threads={len(neo[3])}")

    print("[4] Qdrant scroll 집계…")
    client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
    try:
        point_count = client.count(collection_name=COLLECTION, exact=True).count
        vec_size, vec_dist = vector_config(client)
        qd = scroll_qdrant(client)
    finally:
        client.close()
    print(f"    point_count={point_count}  scrolled={qd['scrolled']}  "
          f"distinct_messageId={len(qd['msg_ids'])}  max_token={qd['max_token']}  "
          f"vectors=({vec_size},{vec_dist})")

    verdicts = build_verdicts(neo, qd, empty_body, total_streamed, metrics_chunks,
                              point_count, vec_size, vec_dist, all_empty_tk)

    print()
    print("=" * 80)
    results = []
    blocking_fail = 0
    blocking_total = 0
    for cq_id, q in questions.items():
        vd = verdicts[cq_id]
        blocking = q.get("blocking", False)
        if blocking:
            blocking_total += 1
        if vd["pass"] is True:
            status = "PASS"
        elif vd["pass"] is False:
            status = "FAIL"
            if blocking:
                blocking_fail += 1
        else:
            status = "RECORD"
        marker = {"PASS": "✅", "FAIL": "❌", "RECORD": "📝"}[status]
        tag = "blocking" if blocking else "record"
        print(f"{marker} [{cq_id}] {status} · {tag} · {q['category']} · "
              f"actual={vd['actual']} expected={vd['expected']}")
        results.append({
            "id": cq_id, "category": q["category"], "blocking": blocking,
            "question": q["question"], "status": status,
            "actual": vd["actual"], "expected": vd["expected"],
            "pass": vd["pass"], "detail": vd["detail"],
        })

    gate_pass = blocking_fail == 0
    print("=" * 80)
    print(f"blocking PASS {blocking_total - blocking_fail}/{blocking_total} · "
          f"gate_100pct={gate_pass}")
    print("=" * 80)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(OUTPUT_PATH, {
            "metadata": {
                "version": __version__,
                "dataset": str(CQ_DATASET_PATH.relative_to(PROJECT_ROOT)),
                "collection": COLLECTION,
                "blocking_total": blocking_total,
                "blocking_fail": blocking_fail,
                "gate_100pct": gate_pass,
            },
            "results": results,
        })
    print(f"\n결과 저장: {OUTPUT_PATH.relative_to(PROJECT_ROOT)}")

    if not gate_pass:
        print(f"\n🔴 게이트 실패: blocking {blocking_fail}건 FAIL → 다음 단계 금지 (§3.5)")
        return 1
    print("\n🟢 게이트 통과: blocking 전부 PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
