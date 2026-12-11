#!/usr/bin/env python3
"""02_load_release_points.py — RAN4 ts_sections release-aware payload 갱신 + divergent 청크 가산 임베딩.

Spec: docs/tsg/RAN/formal/RAN4/phase-7/design-spec/tdoc_vectordb_specs(TS).md + release-aware-redesign-plan.md
Ontology: Qdrant ran4_ts_sections payload 확장 (specReleases:list / isLatest:bool / releaseAware:bool).
Cycle: 2026-06-11 — KG release-aware 완료 후 VDB 보강. 사용자 지시("Qdrant까지 다 해야지").
배경: ts-parser/05_parse_release_sections.py 산출(release_groups.json) 기반.
  ① 기존 latest-only 포인트(재임베딩 0): isLatest=true + specReleases=[본문 동일 release들]
  ② divergent 과거 그룹: 신규 임베딩(컬렉션이 선언한 공간) + isLatest=false + releaseAware=true
  롤백 = releaseAware=true 포인트 일괄 삭제 + snapshot 복구.
사용:
  python3 scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/02_load_release_points.py [--resume] [--skip-snapshot]
LLM 호출: 합성·판정 0건. 임베딩은 로컬 전용이다(CLAUDE.md §1.2). 어느 인코더로 만들지를
      이 파일이 고르지 않는다 — 같은 디렉토리의 01 이 세운 Config 를 그대로 끌어 쓰고,
      그 Config 가 **컬렉션의 선언**(scripts/common/common/embedding_registry.py)을 따른다.
      적재 묶음 크기도 같은 자리에서 온다. 망 접속 0 건이다.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import hashlib
import importlib.util
import json
import sys
import time
from collections import Counter
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

PROJECT_ROOT = Path(__file__).resolve().parents[7]
WG = "RAN4"
COLLECTION = "ran4_ts_sections"
GROUPS_PATH = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / WG / "release-aware" / "release_groups.json"
REPORT_PATH = PROJECT_ROOT / "logs" / "common" / WG / "release-aware-migration" / "vdb_report.json"

# 같은 디렉토리의 Phase-7 로더 모듈 재사용 (EmbeddingClient/Config/generate_point_id)
_P7_PATH = Path(__file__).parent / "01_load_qdrant.py"
_spec = importlib.util.spec_from_file_location("p7_loader", _P7_PATH)
p7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p7)
from common.atomic_io import write_json_atomic

# 적재 배치 크기는 01_load_qdrant.Config의 기본값을 사용한다(로컬 128, 원격 30).
# 인코더의 미세 배치 크기는 이 적재 배치 크기와 별도다.
# 이 WG의 기존 payload 키 (신규 포인트 동일 스키마 유지; text 키 사용)
TEXT_KEY = "text"
EXTRA_KEYS: list[str] = []
# RAN4 컬렉션은 classType enrichment 보유 — 신규 포인트는 같은 (spec, 절)의
# 기존 포인트에서 복사 (절 단위 분류이므로 release 간 동일 가정이 보수적 기본값)
COPY_FROM_EXISTING = ["classType"]


# Qdrant 요청 제한 시간과 재시도 사이 누적 대기 시간의 상한(초).
# 누적 대기 시간에는 요청 처리 시간이 포함되지 않는다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """이 적재기의 대기 한도와 시간 함수를 공통 재시도에 전달한다."""
    from common.qdrant_retry import call_with_retry
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)


class _RetryingClient:
    """클라이언트 메서드 호출에 _with_retry의 재시도 규칙을 적용한다.

    __getattr__로 얻은 속성이 호출 가능하면 재시도 함수로 감싸고, 다른 속성은 그대로 반환한다.
    """

    def __init__(self, inner):
        self._inner = inner

    def __getattr__(self, name):
        attr = getattr(self._inner, name)
        if not callable(attr):
            return attr

        def call(*a, **kw):
            return _with_retry(attr, *a, **kw)

        return call


def build_extras_lookup(client: QdrantClient) -> dict[tuple[str, str], dict]:
    """(specNumber, sectionNumber) → 기존 포인트의 enrichment 키 값."""
    lookup: dict[tuple[str, str], dict] = {}
    offset = None
    while True:
        pts, offset = client.scroll(
            COLLECTION, limit=2000, offset=offset,
            with_payload=["specNumber", "sectionNumber"] + COPY_FROM_EXISTING,
            with_vectors=False)
        for p in pts:
            key = (p.payload.get("specNumber"), p.payload.get("sectionNumber"))
            if key not in lookup:
                extras = {k: p.payload[k] for k in COPY_FROM_EXISTING if k in p.payload}
                if extras:
                    lookup[key] = extras
        if offset is None:
            break
    return lookup


def latest_layer(*must: qm.FieldCondition) -> qm.Filter:
    """최신층(기존 latest-only 적재분)만 고르는 필터.

    과거 release 포인트(releaseAware=true)는 아래 3) 에서 isLatest=false 와
    specReleases=[그 본문을 공유하는 release 들]을 이미 갖춘 채로 들어온다. 기본값을
    까는 갱신이 그 층까지 닿으면, 그 포인트가 이미 있는 재실행(--resume 포함)에서
    isLatest 가 true 로, specReleases 가 최신 쪽 release 로 덮인다. 그래서 기본값 ·
    latest 그룹 갱신과 게이트의 「적재 전 최신층」 수는 모두 이 필터로 범위를 묶는다.
    releaseAware 키가 없는 포인트(최신층)는 must_not 에 걸리지 않으므로 그대로 고른다.
    """
    return qm.Filter(
        must=list(must),
        must_not=[qm.FieldCondition(key="releaseAware", match=qm.MatchValue(value=True))])


def sec_filter(spec: str, sec_num: str) -> qm.Filter:
    return latest_layer(
        qm.FieldCondition(key="specNumber", match=qm.MatchValue(value=spec)),
        qm.FieldCondition(key="sectionNumber", match=qm.MatchValue(value=sec_num)),
    )


def point_id(chunk_id: str) -> int:
    return int(hashlib.md5(chunk_id.encode()).hexdigest()[:16], 16)


def count(client: QdrantClient, flt: qm.Filter | None = None) -> int:
    return client.count(COLLECTION, count_filter=flt, exact=True).count


def _accept_release_plan(data: dict) -> None:
    """선택한 WG의 비어 있지 않은 계획을 컬렉션 쓰기 전에 확인한다."""
    if not isinstance(data, dict) or data.get("wg") != WG:
        raise ValueError("계획의 WG가 적재 대상과 다릅니다")
    specs = data.get("specs")
    latest, embed = data.get("latest_groups"), data.get("embed_groups")
    if not isinstance(specs, dict) or not specs:
        raise ValueError("계획의 규격 목록이 비어 있습니다")
    if not isinstance(latest, list) or not isinstance(embed, list) or not (latest or embed):
        raise ValueError("계획의 절 그룹이 비어 있거나 목록 형식이 아닙니다")
    for meta in specs.values():
        if not isinstance(meta, dict) or not isinstance(meta.get("newest"), str) or not meta["newest"].strip():
            raise ValueError("규격의 최신 release가 없습니다")
    chunks = []
    for group in latest + embed:
        if not isinstance(group, dict) or group.get("spec") not in specs:
            raise ValueError("그룹의 규격이 계획에 없습니다")
        if not isinstance(group.get("sectionNumber"), str) or not group["sectionNumber"].strip():
            raise ValueError("그룹의 절 번호가 없습니다")
        releases = group.get("releases")
        if not isinstance(releases, list) or not releases or any(not isinstance(r, str) or not r.strip() for r in releases):
            raise ValueError("그룹의 release 목록이 비어 있거나 형식이 잘못되었습니다")
    for group in embed:
        rows = group.get("chunks")
        if not isinstance(rows, list) or not rows:
            raise ValueError("임베딩 그룹의 청크가 비어 있습니다")
        for chunk in rows:
            if not isinstance(chunk, dict) or chunk.get("specNumber") != group["spec"] or chunk.get("sectionNumber") != group["sectionNumber"]:
                raise ValueError("청크가 소속 그룹의 규격·절 번호와 다릅니다")
            text = chunk.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("임베딩 청크의 본문이 비어 있습니다")
            chunks.append(chunk)
    p7._accept_chunks(chunks)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true", help="기존 releaseAware 포인트 스킵")
    ap.add_argument("--skip-snapshot", action="store_true")
    args = ap.parse_args()

    data = json.loads(GROUPS_PATH.read_text())
    _accept_release_plan(data)
    # point id 는 chunkId 의 해시다. 계획 안에서 chunkId(또는 그 해시)가 겹치면 뒤엣것이
    # 앞엣것을 조용히 덮는데, 아래 수지는 upsert 한 수로 세므로 이 손실을 보지 못한다.
    # 그래서 컬렉션에 무엇이든 쓰기 전에 막는다.
    planned_ids = [c["chunkId"] for g in data["embed_groups"] for c in g["chunks"]]
    dup_ids = sorted(k for k, v in Counter(planned_ids).items() if v > 1)
    n_planned_points = len({point_id(k) for k in planned_ids})
    if dup_ids or n_planned_points != len(planned_ids):
        print(f"[{WG}] 🔴 임베딩 계획의 식별자가 겹칩니다 — 적재하지 않습니다."
              f" chunkId 중복 {len(dup_ids)}개 {dup_ids[:5]} ·"
              f" 청크 {len(planned_ids)} / 서로 다른 point id {n_planned_points}")
        return 1
    # 인코더 초기화가 실패하면 snapshot·인덱스·payload를 쓰기 전에 멈춘다.
    _cfg = p7.Config()
    emb = p7.EmbeddingClient(_cfg)
    BATCH = _cfg.batch_size
    client = _RetryingClient(
        QdrantClient(host="localhost", port=6333, timeout=QDRANT_TIMEOUT))
    try:
        n_before = count(client)
        # 게이트가 비교하는 기준은 적재 전 최신층의 수다. 첫 적재에서는 n_before 와 같고,
        # 재실행에서는 앞 회차가 넣은 releaseAware 포인트를 뺀 수다.
        n_base = count(client, latest_layer())
        print(f"[{WG}] {COLLECTION}: {n_before} points (before; 최신층 {n_base})")

        # 0) snapshot (§3.6 step 5)
        if not args.skip_snapshot:
            snap = client.create_snapshot(collection_name=COLLECTION)
            print(f"  snapshot: {snap.name}")

        # 0b) payload 인덱스 (filter 기반 set_payload·release-pinned 검색 성능; 멱등)
        for field, ftype in [("specNumber", qm.PayloadSchemaType.KEYWORD),
                             ("sectionNumber", qm.PayloadSchemaType.KEYWORD),
                             ("isLatest", qm.PayloadSchemaType.BOOL),
                             ("releaseAware", qm.PayloadSchemaType.BOOL),
                             ("specReleases", qm.PayloadSchemaType.KEYWORD)]:
            try:
                client.create_payload_index(COLLECTION, field_name=field, field_schema=ftype)
            except Exception:
                pass  # 이미 존재

        # 1) 최신층 기본값: isLatest=true (기존 latest-only 의미 보존; 신규 포인트는 false로 들어옴)
        client.set_payload(COLLECTION, payload={"isLatest": True}, points=latest_layer())
        # spec별 기본 specReleases=[newest] (그룹 미매칭 drift 포인트의 보수적 기본값)
        for spec, meta in data["specs"].items():
            client.set_payload(
                COLLECTION, payload={"specReleases": [meta["newest"]]},
                points=latest_layer(qm.FieldCondition(
                    key="specNumber", match=qm.MatchValue(value=spec))))

        # 2) latest 그룹 → specReleases 정밀 갱신
        print(f"  latest 그룹 payload 갱신: {len(data['latest_groups'])}건")
        for i, g in enumerate(data["latest_groups"], 1):
            client.set_payload(COLLECTION, payload={"specReleases": g["releases"]},
                               points=sec_filter(g["spec"], g["sectionNumber"]))
            if i % 500 == 0:
                print(f"    {i}/{len(data['latest_groups'])}")

        # 3) divergent 그룹 신규 임베딩 + upsert
        all_chunks: list[dict] = []
        for g in data["embed_groups"]:
            for c in g["chunks"]:
                c["_specReleases"] = g["releases"]
                all_chunks.append(c)
        done_ids: set[str] = set()
        if args.resume:
            offset = None
            while True:
                pts, offset = client.scroll(
                    COLLECTION, scroll_filter=qm.Filter(must=[qm.FieldCondition(
                        key="releaseAware", match=qm.MatchValue(value=True))]),
                    limit=1000, offset=offset, with_payload=["chunkId"], with_vectors=False)
                done_ids.update(p.payload["chunkId"] for p in pts)
                if offset is None:
                    break
            print(f"  resume: 기존 releaseAware {len(done_ids)}건 스킵")
        todo = [c for c in all_chunks if c["chunkId"] not in done_ids]
        print(f"  신규 임베딩 대상: {len(todo)} / {len(all_chunks)} 청크")

        extras_lookup = build_extras_lookup(client)
        print(f"  enrichment 복사 lookup: {len(extras_lookup)}절")

        n_upserted, n_failed = 0, 0
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            texts = [(c.get("text") or c.get("content", "")) for c in batch]
            embeddings = emb.embed_texts(texts)
            if len(embeddings) != len(batch):
                raise ValueError(f"임베딩/청크 수 불일치: {len(embeddings)} / {len(batch)}")
            points = []
            for c, vec in zip(batch, embeddings):
                if vec is None:
                    n_failed += 1
                    continue
                payload = {
                    "chunkId": c["chunkId"],
                    "sectionId": c["sectionId"],
                    "specNumber": c["specNumber"],
                    "sectionNumber": c["sectionNumber"],
                    "sectionTitle": c.get("sectionTitle", ""),
                    "level": c.get("level", 0),
                    "parentSectionId": c.get("parentSectionId", ""),
                    "chunkIndex": c.get("chunkIndex", 1),
                    "totalChunks": c.get("totalChunks", 1),
                    TEXT_KEY: c.get("text") or c.get("content", ""),
                    "tokenCount": p7.count_tokens(c.get("text") or c.get("content", "")),
                    "specReleases": c["_specReleases"],
                    "isLatest": False,
                    "releaseAware": True,
                }
                if "sourceContext" in c:
                    payload["sourceContext"] = c["sourceContext"]
                for k in EXTRA_KEYS:
                    if k in c:
                        payload[k] = c[k]
                payload.update(extras_lookup.get(
                    (c["specNumber"], c["sectionNumber"]), {}))
                points.append(qm.PointStruct(
                    id=point_id(c["chunkId"]),
                    vector=vec, payload=payload))
            if points:
                client.upsert(COLLECTION, points=points, wait=True)
                n_upserted += len(points)
            if (i // BATCH) % 20 == 0:
                print(f"    embed {min(i+BATCH,len(todo))}/{len(todo)} (upserted {n_upserted})")

        # 임베딩 대상과 실제로 컬렉션에 들어간 것의 수지. 버리는 자리가 하나 늘었는데
        # 세는 이름을 붙이지 않으면 그 청크는 어느 수에도 나타나지 않는다 — 합이
        # 어긋나야 그 사실이 드러난다.
        accounted = n_upserted + n_failed
        if accounted != len(todo):
            print(f"  ⚠️ 청크 수지 불일치: 대상 {len(todo)} ≠ 적재 {n_upserted}"
                  f" + 임베딩 실패 {n_failed} = {accounted}")

        # 4) 검증
        n_after = count(client)
        n_latest = count(client, qm.Filter(must=[qm.FieldCondition(
            key="isLatest", match=qm.MatchValue(value=True))]))
        n_ra = count(client, qm.Filter(must=[qm.FieldCondition(
            key="releaseAware", match=qm.MatchValue(value=True))]))
        # 컬렉션에 실제로 있는 releaseAware 포인트가 계획과 같은 수인지 본다. upsert 호출 수는
        # 덮어쓰인 포인트도 세므로, 저장된 수와 계획을 직접 맞대야 손실이 드러난다.
        ra_matches_plan = n_ra == n_planned_points
        ok = (n_latest == n_base) and (n_after == n_base + n_ra) \
            and n_failed == 0 and accounted == len(todo) and ra_matches_plan
        report = {
            "wg": WG, "collection": COLLECTION,
            "points_before": n_before, "latest_layer_before": n_base,
            "points_after": n_after,
            "isLatest_true": n_latest, "releaseAware_new": n_ra,
            "embed_failed": n_failed,
            "latest_groups_updated": len(data["latest_groups"]),
            "embed_chunks_planned": len(all_chunks),
            "embed_points_planned": n_planned_points,
            "gates": {
                "latest_count_preserved": n_latest == n_base,
                "total_is_sum": n_after == n_base + n_ra,
                "no_embed_failures": n_failed == 0,
                "todo_accounted": accounted == len(todo),
                "releaseAware_matches_plan": ra_matches_plan,
            },
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(REPORT_PATH, report)
        print(f"\n[{WG}] after={n_after} (최신층 {n_base} + releaseAware {n_ra}) | "
              f"isLatest=true {n_latest} | failed {n_failed}")
        print(f"  게이트: {report['gates']} → {'✅' if ok else '🔴'}")
        print(f"  리포트: {REPORT_PATH}")
        return 0 if ok else 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
