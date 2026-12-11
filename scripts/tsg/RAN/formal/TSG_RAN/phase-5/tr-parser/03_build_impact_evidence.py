#!/usr/bin/env python3
"""03_build_impact_evidence.py — TR impact/conclusion 절 → TS 절 corpus 의미검색(two-hop 증거 수집).

로컬 임베딩 검색으로 현재 TR/TS Section VDB에서 two-hop 증거 팩을 만든다.
이 팩은 05의 고정된 topical 판정 규칙으로 이어지며, 런타임 LLM 판정 호출은 없다:

  Stage A1 (source endpoint): 각 TR의 impact/conclusion/recommendation 절을 자신의 TR Section
    VDB(tsgran_tr_sections, trNumber 필터)에서 제목 패턴과 의미검색으로 조회한다.
    선택한 TR 절을 TS 검색 질의로 사용한다(score-bearing → §0.6).
  Stage A2 (target endpoint): 그 impact 절 본문을 질의로 5개 TS Section VDB(ran{1..5}_ts_sections,
    isLatest 본문)에 cross-WG 의미검색 → corpus-grounded 후보 타깃 절(specNumber/sectionNumber/
    chunkId + cosine score). plenary TR은 WG 횡단 영향이므로 5 WG 전부 탐색.
  질의별 귀무(null): 코사인의 기준선은 질의마다 다르다 — 같은 컬렉션의 결정적 isLatest 표본에 대한
    한 질의의 평균 코사인이 TR 절에 따라 0.48~0.53으로 달라진다. 동일한 코사인 임계값은
    기준선이 낮은 TR의 후보를 더 많이 제외할 수 있어, 질의 × 컬렉션마다 그 컬렉션의 결정적
    isLatest 표본에 대한 코사인 평균·표준편차를 재고, 후보마다 z = (cos − 평균) / 표준편차 를 적는다.
    판정(05)은 이 z에 임계값을 적용한다.

산출 = TR별 증거 팩(logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/{trNumber}.json) + 컴팩트 _summary.json.
이 팩을 읽고 엣지를 채택/undetermined 판정하는 단계(Stage B)는 05 스크립트다.
A2 후보는 주제적 corroboration이며
relation=topical_semantic_candidate로 정직히 표시한다(§0.5: 날조 금지, undetermined 허용).

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-9/design-spec/tr_vectordb_spec.md (TR Section VDB 검색 계약)
Ontology: ontology/schema/tdoc-ontology.ttl — TRImpact / TechnicalReport
Cycle: TSG_RAN TR ingestion → 현재 corpus 증거 manifest → 고정 topical 판정.
배경: hand-CSV의 (spec,section) 지정에는 원문 출처가 없었다. 본 단계는 TR 절과
      TS 검색 결과의 식별자·본문 미리보기·점수를 저장해 각 후보의 조회 근거를 제공한다.
LLM 호출: 합성·판정 0건. 쿼리 임베딩만 만들고, 새로 만드는 임베딩은 로컬 전용이다
          (CLAUDE.md §1.2 — 외부 임베딩 API 사용 금지). 어느 인코더로 임베딩할지는
          이 파일이 고르지 않고 컬렉션의 선언(scripts/common/common/embedding_registry.py)이
          고른다 — 컬렉션마다 벡터 공간이 다를 수 있기 때문이다.

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/03_build_impact_evidence.py
"""
from __future__ import annotations

__version__ = "1.0.0"

import re
import json
import logging
from pathlib import Path

import numpy as np

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue
import sys
from impact_evidence_contract import begin_build, finish_build, atomic_json

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
# 인코더 토큰 한도에 따른 입력 절단은 scripts/common/common의 등록소 함수를 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.embedding_registry import embed_query_local, encoder_for  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TR_PARSED = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "TSG_RAN" / "tr_documents.json"
OUT_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-5" / "impact-evidence"

SOURCE_COLLECTION = "tsgran_tr_sections"
TS_COLLECTIONS = {  # cross-WG target endpoints (release-aware, isLatest 본문)
    "RAN1": "ran1_ts_sections",
    "RAN2": "ran2_ts_sections",
    "RAN3": "ran3_ts_sections",
    "RAN4": "ran4_ts_sections",
    "RAN5": "ran5_ts_sections",
}

# A1 structural selector: impact/conclusion류 절 TITLE(어휘-독립 신호, 임베딩 결과 아님 → §0.5).
IMPACT_TITLE_RE = re.compile(
    r"(conclus|recommend|impact|affect|way\s*forward|agreement|"
    r"consideration|summary|normative|stage\s*3|specification\s+impact)",
    re.IGNORECASE,
)
A1_SEMANTIC_TOPK = 6   # generic impact probe로 보강 회수(구조 매칭과 union)
A2_TOPK_PER_WG = 5     # 각 TS 컬렉션 후보 수
NULL_PER_COLLECTION = 1000   # 질의별 귀무 표본: 컬렉션마다 isLatest 청크를 id 순으로 앞에서 이만큼
EMBED_CHARS = 2000     # impact 절 질의 길이 캡(임베딩 dilution 방지)


# =============================================================================
# 임베딩 입력 한도
# =============================================================================
# 인코더 입력 한도에 따른 절단은 등록소의 임베딩 함수가 해당 토크나이저로 처리한다.
# 다른 토크나이저로 사전 절단하면 실제 입력 한도와 다를 수 있다.
# 아래 EMBED_CHARS는 인코더 토큰 한도와 별개로 질의에 포함할 문자 수를 제한한다.


class NullModel:
    """컬렉션별 isLatest 표본 벡터로 질의 유사도의 평균과 표준편차를 계산한다.

    표본은 scroll의 ID 순서로 읽은 앞부분이다. ID는 청크 내용의 해시다.
    familySize는 대상 컬렉션들의 실제 isLatest 청크 수 합계이며 05 단계의 임계값 계산에 사용한다.
    """

    def __init__(self, qc: QdrantClient):
        latest = Filter(must=[FieldCondition(key="isLatest", match=MatchValue(value=True))])
        self.samples: dict[str, np.ndarray] = {}
        self.latest_counts: dict[str, int] = {}
        for coll in TS_COLLECTIONS.values():
            self.latest_counts[coll] = qc.count(coll, count_filter=latest, exact=True).count
            if self.latest_counts[coll] <= 0:
                raise ValueError(f'{coll}: fresh isLatest TS 본문이 없음; Phase-7 생산을 먼저 확인하세요')
            vecs, offset = [], None
            while len(vecs) < NULL_PER_COLLECTION:
                pts, offset = qc.scroll(coll, scroll_filter=latest, limit=256, offset=offset,
                                        with_payload=False, with_vectors=True)
                vecs.extend(p.vector for p in pts)
                if offset is None:
                    break
            m = np.asarray(vecs[:NULL_PER_COLLECTION], dtype=np.float32)
            if m.ndim != 2 or len(m) < 2 or not np.isfinite(m).all():
                raise ValueError(f'{coll}: 귀무 표본 벡터가 없거나 불완전함')
            norms = np.linalg.norm(m, axis=1, keepdims=True)
            if (norms <= 0).any():
                raise ValueError(f'{coll}: 0 벡터 귀무 표본')
            self.samples[coll] = m / norms

    def stats(self, collection: str, vec: list[float]) -> tuple[float, float]:
        q = np.asarray(vec, dtype=np.float32)
        if (not np.isfinite(q).all() or np.linalg.norm(q) <= 0
                or q.ndim != 1 or q.shape[0] != self.samples[collection].shape[1]):
            raise ValueError(f'{collection}: 질의 벡터가 귀무 표본 공간과 다름')
        s = self.samples[collection] @ (q / np.linalg.norm(q))
        if not np.isfinite(s).all() or float(s.std()) <= 0:
            raise ValueError(f'{collection}: 귀무 점수 분산이 0 또는 비정상')
        return float(s.mean()), float(s.std())

    def describe(self) -> dict:
        return {
            "sample": "per collection, first isLatest points in id order",
            "perCollection": {c: len(m) for c, m in self.samples.items()},
            "latestChunks": self.latest_counts,
            "familySize": sum(self.latest_counts.values()),
        }


class Embedder:
    """대상 컬렉션에 선언된 인코더로 질의를 임베딩한다.

    질의마다 대상 컬렉션을 embed_query_local에 전달한다. 컬렉션마다 인코더가 다를 수
    있으며, 벡터 차원이 같더라도 서로 다른 인코더의 벡터는 검색에 재사용하지 않는다.
    """

    def embed(self, collection: str, text: str) -> list[float]:
        return embed_query_local(collection, text)


def load_trs() -> list[dict]:
    with open(TR_PARSED, encoding="utf-8") as f:
        return json.load(f)["documents"]


def scroll_tr_sections(qc: QdrantClient, tr_number: str) -> list[dict]:
    """해당 TR의 모든 절 payload 회수(벡터 불필요)."""
    out, offset = [], None
    flt = Filter(must=[FieldCondition(key="trNumber", match=MatchValue(value=tr_number))])
    while True:
        pts, offset = qc.scroll(
            collection_name=SOURCE_COLLECTION, scroll_filter=flt,
            limit=256, with_payload=True, offset=offset,
        )
        out.extend((p.payload or {}) for p in pts)
        if offset is None:
            break
    return out


def select_impact_sections(qc: QdrantClient, emb: Embedder, tr: dict) -> list[dict]:
    """A1: 구조(절 TITLE) 매칭 ∪ generic impact 의미검색(trNumber 필터)."""
    tr_number, tr_title = tr["trNumber"], tr.get("trTitle", "")
    all_secs = scroll_tr_sections(qc, tr_number)

    chosen: dict[str, dict] = {}
    for pl in all_secs:
        title = pl.get("sectionTitle", "") or ""
        if IMPACT_TITLE_RE.search(title):
            sid = pl.get("trSectionId", "")
            chosen[sid] = {
                "trSectionId": sid,
                "sectionNumber": pl.get("sectionNumber", ""),
                "sectionTitle": title,
                "isAnnex": pl.get("isAnnex", False),
                "text": pl.get("text", "") or "",
                "selectedBy": "title",
                "probeScore": None,
            }

    # 의미검색 보강: title-match가 못 잡은 impact 진술(예 38.805/38.913/38.914 title 부재) 회수.
    probe = (f"{tr_title}. Conclusions, recommendations and impact on NR specifications; "
             f"affected layers and required normative changes.")
    vec = emb.embed(SOURCE_COLLECTION, probe)
    flt = Filter(
        must=[FieldCondition(key="trNumber", match=MatchValue(value=tr_number))],
        must_not=[FieldCondition(key="releaseAware", match=MatchValue(value=True))],
    )
    hits = qc.query_points(
        collection_name=SOURCE_COLLECTION, query=vec, query_filter=flt,
        limit=A1_SEMANTIC_TOPK, with_payload=True,
    ).points
    for h in hits:
        pl = h.payload or {}
        sid = pl.get("trSectionId", "")
        if sid in chosen:
            chosen[sid]["probeScore"] = round(h.score, 4)
            if chosen[sid]["selectedBy"] == "title":
                chosen[sid]["selectedBy"] = "title+semantic"
        else:
            chosen[sid] = {
                "trSectionId": sid,
                "sectionNumber": pl.get("sectionNumber", ""),
                "sectionTitle": pl.get("sectionTitle", "") or "",
                "isAnnex": pl.get("isAnnex", False),
                "text": pl.get("text", "") or "",
                "selectedBy": "semantic",
                "probeScore": round(h.score, 4),
            }
    # 후보는 절 단위다. 제목/semantic에서 고른 절의 모든 분할 청크를 순서대로 복원한다.
    for sid, section in chosen.items():
        chunks = [pl for pl in all_secs if pl.get("trSectionId", "") == sid and not pl.get("releaseAware")]
        if chunks:
            chunks.sort(key=lambda pl: (int(pl.get("chunkIndex", 0)), str(pl.get("chunkId", ""))))
            section["text"] = "\n".join(pl.get("text", "") or "" for pl in chunks)
    return list(chosen.values())


def search_ts_candidates(qc: QdrantClient, emb: "Embedder", null: NullModel, text: str) -> list[dict]:
    """A2: impact 절 벡터로 5개 TS 컬렉션(isLatest 본문) cross-WG 의미검색."""
    cands = []
    latest = Filter(must=[FieldCondition(key="isLatest", match=MatchValue(value=True))])
    for wg, coll in TS_COLLECTIONS.items():
        # 각 컬렉션에 선언된 인코더로 질의 벡터를 생성한다.
        # 차원이 같더라도 다른 인코더의 질의 벡터를 재사용하지 않는다.
        vec = emb.embed(coll, text)
        mean, sd = null.stats(coll, vec)
        hits = qc.query_points(
            collection_name=coll, query=vec, query_filter=latest,
            limit=A2_TOPK_PER_WG, with_payload=True,
        ).points
        for h in hits:
            pl = h.payload or {}
            cands.append({
                "wg": wg,
                "specNumber": pl.get("specNumber", ""),
                "sectionNumber": pl.get("sectionNumber", ""),
                "sectionTitle": pl.get("sectionTitle", "") or "",
                "chunkId": pl.get("chunkId", ""),
                "specReleases": pl.get("specReleases", []),
                "score": round(h.score, 4),
                "z": round((h.score - mean) / sd, 4),
                "null": {"mean": round(mean, 4), "sd": round(sd, 4)},
                "text_preview": (pl.get("text", "") or "")[:160],
                "relation": "topical_semantic_candidate",  # 인과 아님 — Stage B가 판정
            })
    return cands


def build_pack(qc: QdrantClient, emb: Embedder, null: NullModel, tr: dict) -> dict:
    tr_number = tr["trNumber"]
    impact_secs = select_impact_sections(qc, emb, tr)
    logger.info(f"  [{tr_number}] impact 절 {len(impact_secs)}개 선택 → TS cross-WG 검색")

    # specNumber+sectionNumber로 후보 집계(질의별 귀무로 보정한 z 가 가장 큰 것 유지 + driver 기록).
    agg: dict[tuple, dict] = {}
    for sec in impact_secs:
        q = (sec["sectionTitle"] + ". " + sec["text"]).strip()[:EMBED_CHARS]
        if not q:
            continue
        for c in search_ts_candidates(qc, emb, null, q):
            key = (c["specNumber"], c["sectionNumber"])
            prev = agg.get(key)
            if prev is None or c["z"] > prev["z"]:
                c = dict(c)
                c["drivenBy"] = {"trSectionId": sec["trSectionId"],
                                 "sectionTitle": sec["sectionTitle"]}
                agg[key] = c

    ts_candidates = sorted(agg.values(), key=lambda x: x["z"], reverse=True)
    # 출력에는 impact 절 본문의 앞 500자만 저장한다. 전체 본문은 원본 절에서 조회해야 한다.
    impact_out = [{
        "trSectionId": s["trSectionId"], "sectionNumber": s["sectionNumber"],
        "sectionTitle": s["sectionTitle"], "isAnnex": s["isAnnex"],
        "selectedBy": s["selectedBy"], "probeScore": s["probeScore"],
        "text_preview": s["text"][:500],
    } for s in impact_secs]

    return {
        "trNumber": tr_number,
        "trTitle": tr.get("trTitle", ""),
        "trStatus": tr.get("trStatus", ""),
        "targetRelease": tr.get("targetRelease", ""),
        "impactSections": impact_out,
        "tsCandidates": ts_candidates,
        "method": {
            "A1": "title-structural ∪ generic-impact semantic probe (trNumber-filtered)",
            "A2": "impact-section text → 5×ran{N}_ts_sections cross-WG semantic (isLatest)",
            "note": "A2=topical corroboration, NOT causal. Stage B(05) applies fixed topical rules.",
            "embedModel": {c: encoder_for(c).model
                           for c in [SOURCE_COLLECTION, *TS_COLLECTIONS.values()]},
            "nullModel": null.describe(),
        },
    }


def main():
    logger.info("=" * 64)
    logger.info("TSG_RAN Phase-5: TRImpact 증거 수집(two-hop, scripted retrieval)")
    logger.info("=" * 64)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = begin_build(PROJECT_ROOT, OUT_DIR)

    qc = QdrantClient(host="localhost", port=6333)
    emb = Embedder()
    null = NullModel(qc)
    trs = load_trs()
    logger.info(f"TR {len(trs)}종 · TS 타깃 컬렉션 {len(TS_COLLECTIONS)} (cross-WG)")

    summary = []
    for tr in trs:
        pack = build_pack(qc, emb, null, tr)
        out = OUT_DIR / f"{pack['trNumber']}.json"
        atomic_json(out, pack)
        top = pack["tsCandidates"][:5]
        summary.append({
            "trNumber": pack["trNumber"],
            "trTitle": pack["trTitle"],
            "targetRelease": pack["targetRelease"],
            "impactSectionCount": len(pack["impactSections"]),
            "tsCandidateCount": len(pack["tsCandidates"]),
            "topCandidates": [
                {"wg": c["wg"], "spec": c["specNumber"], "sec": c["sectionNumber"],
                 "title": c["sectionTitle"][:48], "score": c["score"], "z": c["z"]}
                for c in top
            ],
        })

    atomic_json(OUT_DIR / "_summary.json", summary)
    finish_build(PROJECT_ROOT, OUT_DIR, started)

    logger.info("-" * 64)
    for s in summary:
        logger.info(f"  {s['trNumber']} ({s['targetRelease']}): impact {s['impactSectionCount']} "
                    f"→ TS 후보 {s['tsCandidateCount']} (top {s['topCandidates'][0]['score'] if s['topCandidates'] else 0})")
    logger.info(f"\n✅ 증거 팩 {len(summary)}개 + _summary.json → {OUT_DIR}")


if __name__ == "__main__":
    main()
