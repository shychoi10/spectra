#!/usr/bin/env python3
"""02_load_release_points.py — RAN4 tr_sections release-aware payload 갱신 + divergent 청크 가산 임베딩.

Spec: docs/tsg/RAN/formal/RAN4/phase-9/design-spec/tdoc_vectordb_specs(TR).md + tr-release-aware-plan.md §3 Stage 4
Ontology: Qdrant ran4_tr_sections payload 확장 (specReleases:list / isLatest:bool / releaseAware:bool) — TS와 동일 계약.
Cycle: tr-release-aware (TS release-aware 패턴의 선별 TR 확장)
배경: tr-parser/02_parse_release_chunks.py 산출(release_groups.json) 기반.
  ① 최신층(기존 latest-only) 포인트: isLatest=true + TR별 기본 specReleases
     (living TR=[newest], 그 외=기존 release payload 값 1원소 리스트 — 단일-release TR은
      latest-only가 이미 release-정확하므로 균일 검색 계약만 부여)
  ② living TR latest 그룹: specReleases=[본문 동일 release들] 정밀 갱신
  ③ divergent 과거 그룹: 신규 임베딩(컬렉션 선언 인코더) + isLatest=false + releaseAware=true
  롤백 = releaseAware=true 포인트 일괄 삭제 + snapshot 복구.
사용:
  python3 scripts/tsg/RAN/formal/RAN4/phase-9/qdrant/02_load_release_points.py [--resume] [--skip-snapshot]
LLM 호출: 합성·판정 0건. 임베딩은 이 호스트에서 직접 만든다(CLAUDE.md §1.2 — 외부
      임베딩 API 사용 금지). 어느 인코더로 만들지는 이 파일이 고르지 않고 **컬렉션의
      선언**(scripts/common/common/embedding_registry.py)이 고른다 — 같은 디렉토리의
      Phase-9 로더에서 EmbeddingClient 를 그대로 가져다 쓰므로 선언 한 자리가 둘 다 정한다.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

PROJECT_ROOT = Path(__file__).resolve().parents[7]
WG = "RAN4"
COLLECTION = "ran4_tr_sections"
GROUPS_PATH = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / WG / "release-aware" / "release_groups.json"
REPORT_PATH = PROJECT_ROOT / "logs" / "common" / WG / "release-aware-migration" / "tr_vdb_report.json"

# 같은 디렉토리의 Phase-9 로더 모듈 재사용 (EmbeddingClient/Config/generate_point_id)
_P9_PATH = Path(__file__).parent / "01_load_qdrant.py"
_spec = importlib.util.spec_from_file_location("p9_loader", _P9_PATH)
p9 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p9)
from common.atomic_io import write_json_atomic

BATCH = 30
TEXT_KEY = "text"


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


def sec_filter(tr: str, sec_num: str) -> qm.Filter:
    return latest_layer(
        qm.FieldCondition(key="trNumber", match=qm.MatchValue(value=tr)),
        qm.FieldCondition(key="sectionNumber", match=qm.MatchValue(value=sec_num)),
    )


def count(client: QdrantClient, flt: qm.Filter | None = None) -> int:
    return client.count(COLLECTION, count_filter=flt, exact=True).count


def existing_tr_releases(client: QdrantClient) -> dict[str, set]:
    """기존 포인트의 (trNumber → {release 값}) 실측 수집."""
    rels: dict[str, set] = {}
    offset = None
    while True:
        pts, offset = client.scroll(
            COLLECTION, limit=2000, offset=offset,
            with_payload=["trNumber", "release"], with_vectors=False)
        for p in pts:
            rels.setdefault(p.payload.get("trNumber"), set()).add(p.payload.get("release"))
        if offset is None:
            break
    return rels


def _accept_release_plan(data: dict) -> None:
    """선택한 WG의 비어 있지 않은 계획을 컬렉션 쓰기 전에 확인한다."""
    if not isinstance(data, dict) or data.get("wg") != WG:
        raise ValueError("계획의 WG가 적재 대상과 다릅니다")
    trs = data.get("trs")
    latest, embed = data.get("latest_groups"), data.get("embed_groups")
    if not isinstance(trs, dict) or not trs:
        raise ValueError("계획의 TR 목록이 비어 있습니다")
    if not isinstance(latest, list) or not isinstance(embed, list) or not (latest or embed):
        raise ValueError("계획의 절 그룹이 비어 있거나 목록 형식이 아닙니다")
    for meta in trs.values():
        if not isinstance(meta, dict) or not isinstance(meta.get("newest"), str) or not meta["newest"].strip():
            raise ValueError("TR의 최신 release가 없습니다")
    chunks = []
    for group in latest + embed:
        if not isinstance(group, dict) or group.get("tr") not in trs:
            raise ValueError("그룹의 TR이 계획에 없습니다")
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
            if not isinstance(chunk, dict) or chunk.get("trNumber") != group["tr"] or chunk.get("sectionNumber") != group["sectionNumber"]:
                raise ValueError("청크가 소속 그룹의 TR·절 번호와 다릅니다")
            text = chunk.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("임베딩 청크의 본문이 비어 있습니다")
            chunks.append(chunk)
    p9._accept_chunks(chunks)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true", help="기존 releaseAware 포인트 스킵")
    ap.add_argument("--skip-snapshot", action="store_true")
    args = ap.parse_args()

    data = json.loads(GROUPS_PATH.read_text())
    _accept_release_plan(data)
    planned_points = len({p9.generate_point_id(c["chunkId"]) for g in data["embed_groups"] for c in g["chunks"]})
    # 인코더 초기화가 실패하면 snapshot·인덱스·payload 변경 전에 멈춘다.
    cfg = p9.Config()
    emb = p9.EmbeddingClient(cfg)
    client = QdrantClient(host=cfg.qdrant_host, port=cfg.qdrant_port, timeout=120)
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

        # 0b) payload 인덱스 (멱등)
        for field, ftype in [("trNumber", qm.PayloadSchemaType.KEYWORD),
                             ("sectionNumber", qm.PayloadSchemaType.KEYWORD),
                             ("isLatest", qm.PayloadSchemaType.BOOL),
                             ("releaseAware", qm.PayloadSchemaType.BOOL),
                             ("specReleases", qm.PayloadSchemaType.KEYWORD)]:
            client.create_payload_index(COLLECTION, field_name=field, field_schema=ftype)

        # 1) 최신층 기본값: isLatest=true + TR별 기본 specReleases
        client.set_payload(COLLECTION, payload={"isLatest": True}, points=latest_layer())
        living = set(data["trs"])
        tr_rels = existing_tr_releases(client)
        skipped_no_release = []
        for tr, rels in sorted(tr_rels.items()):
            if tr in living:
                default = [data["trs"][tr]["newest"]]
            else:
                vals = sorted(r for r in rels if r)
                if not vals:
                    skipped_no_release.append(tr)  # release 메타 부재 TR — specReleases 미부여
                    continue
                default = [vals[-1]]
            client.set_payload(
                COLLECTION, payload={"specReleases": default},
                points=latest_layer(qm.FieldCondition(
                    key="trNumber", match=qm.MatchValue(value=tr))))
        print(f"  기본 specReleases: TR {len(tr_rels) - len(skipped_no_release)}/{len(tr_rels)}건"
              f" (release 메타 부재 제외: {skipped_no_release})")

        # 2) living TR latest 그룹 → specReleases 정밀 갱신
        print(f"  latest 그룹 payload 갱신: {len(data['latest_groups'])}건")
        for i, g in enumerate(data["latest_groups"], 1):
            client.set_payload(COLLECTION, payload={"specReleases": g["releases"]},
                               points=sec_filter(g["tr"], g["sectionNumber"]))
            if i % 200 == 0:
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

        n_upserted, n_failed = 0, 0
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            texts = [c.get(TEXT_KEY, "") for c in batch]
            embeddings = emb.embed_texts(texts)
            if embeddings is None or len(embeddings) != len(batch):
                raise ValueError("임베딩 결과 수와 청크 수가 다릅니다.")
            points = []
            for c, vec in zip(batch, embeddings):
                if vec is None:
                    n_failed += 1
                    continue
                payload = {k: v for k, v in c.items() if not k.startswith("_")}
                payload.update({"specReleases": c["_specReleases"],
                                "isLatest": False, "releaseAware": True})
                points.append(qm.PointStruct(
                    id=p9.generate_point_id(c["chunkId"]), vector=vec, payload=payload))
            if points:
                client.upsert(COLLECTION, points=points, wait=True)
                n_upserted += len(points)
            if (i // BATCH) % 5 == 0:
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
        ok = (n_latest == n_base) and (n_after == n_base + n_ra) \
            and n_failed == 0 and accounted == len(todo) and n_ra == planned_points
        report = {
            "wg": WG, "collection": COLLECTION,
            "points_before": n_before, "latest_layer_before": n_base,
            "points_after": n_after,
            "isLatest_true": n_latest, "releaseAware_new": n_ra,
            "embed_failed": n_failed,
            "latest_groups_updated": len(data["latest_groups"]),
            "embed_chunks_planned": len(all_chunks),
            "default_specReleases_skipped_no_release_meta": skipped_no_release,
            "gates": {
                "latest_count_preserved": n_latest == n_base,
                "total_is_sum": n_after == n_base + n_ra,
                "no_embed_failures": n_failed == 0,
                "todo_accounted": accounted == len(todo),
                "releaseAware_matches_plan": n_ra == planned_points,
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
