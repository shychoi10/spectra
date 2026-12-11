#!/usr/bin/env python3
"""01_direct_channel_theta.py — E-5 S6 직접-질문→E 채널 θ_E 도출(데이터-도출, answer-agnostic).

Spec: docs/tsg/RAN/email/RAN1/phase-5/design-spec/direct_query_channel_spec.md (binding).
계승: E-4 s3_theta 도출 규율(θ=실측 분포 유도, 임의 임계 금지) + board_semantic_probe.py 임베딩 경로.

무엇을/왜:
  기존 심의-맥락 주입(E-5 S3/S4, hard/easy)은 D(Neo4j) 엔티티에서 ANCHORS 역조인으로 E를
  회수한다 → E 회수 recall ⊆ D 회수 recall(직교 D-회수의 상류 한계). 자연어 질문이 정답 D
  엔티티에 도달하지 못하면 정답 이메일도 회수 불가. 본 채널은 질문을 직접 임베딩해 E corpus
  (ran1_email_chunks)를 벡터검색 → 점수 게이트 θ_E 로 심의 청크를 주입한다(D 미경유). 이로써
  E⊥D 를 강화한다: 새 구조 조인 0(ANCHORS 여전히 유일 교차), E 가 질문에서 D 없이 도달 가능.

θ_E 도출 원칙(§0.1 임의 임계 금지 · answer-agnostic → teaching-to-the-test 아님):
  θ_E = 고정 예시 질문 × point-ID 순 청크 표본(알려진 정답 ID 제외) 코사인의 경험적 p99.
  운영 질문·전체 코퍼스의 FPR은 별도 검증으로 측정한다.
  정답 청크 점수를 보기 전에 고정된 규칙(p99)으로 결정 — 정답 점수는 분리 '검증'에만 사용(튜닝 X).
  limit safety-cap = D-side s3_injection_manifest global_topk_p99 재사용(별도 임의값 신설 X).

LLM 호출: 임베딩만이고 로컬 인코더다(CLAUDE.md §1.2 — 외부 임베딩 API 금지). chat 0.
읽기전용: Qdrant scroll/query, Neo4j 미사용, KG write 0. 산출 = s6_direct_channel_manifest.json.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PIPELINE = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline"
LOGDIR = PROJECT_ROOT / "logs/tsg/RAN/email/RAN1/phase-5"
PROBES = LOGDIR / "verification/direct_channel_probes.json"
D_MANIFEST = LOGDIR / "s3_injection_manifest.json"
OUT = LOGDIR / "s6_direct_channel_manifest.json"

QDRANT = "http://localhost:6333"
COLL = "ran1_email_chunks"
NULL_SAMPLE = 5000          # 결정적 scroll 표본 크기(무작위성 없이 재현 가능; 5000×2질문=10000 null)
SCROLL_PAGE = 1000
DEEP_SEARCH = 2048          # 정답 rank + θ_E 통과 청크 수 검증용 심층검색 깊이(도출 아님, 검증)

sys.path.insert(0, str(PIPELINE))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
import board_semantic_probe as bsp  # noqa: E402
from common.embedding_registry import local_encoder_for  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/email/common/phase-5"))
from prepare_direct_channel_probes import Refused, ReviewPending, read_probes  # noqa: E402


def qpost(path: str, body: dict, timeout: float = 60.0) -> dict:
    req = urllib.request.Request(
        QDRANT + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    if (a.ndim != 1 or b.ndim != 1 or not a.size or a.shape != b.shape
            or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("직접 채널 벡터는 같은 차원의 유한 숫자 배열이어야 합니다")
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    denominator = na * nb
    if not np.isfinite(denominator) or denominator <= 0:
        raise ValueError("직접 채널 벡터의 norm은 유한 양수여야 합니다")
    score = float(np.dot(a, b) / denominator)
    if not np.isfinite(score):
        raise ValueError("직접 채널 코사인은 유한 숫자여야 합니다")
    return score


def fetch_vector(chunk_id: str) -> list[float] | None:
    """payload chunkId 로 단일 포인트 벡터 조회(정답 청크 정확 코사인용)."""
    body = {"filter": {"must": [{"key": "chunkId", "match": {"value": chunk_id}}]},
            "limit": 1, "with_payload": False, "with_vector": True}
    pts = qpost(f"/collections/{COLL}/points/scroll", body).get("result", {}).get("points", [])
    return pts[0]["vector"] if pts else None


def deep_search(vec: list[float], depth: int, score_threshold: float | None = None) -> list[dict]:
    body = {"query": vec, "limit": depth, "with_payload": ["chunkId"]}
    if score_threshold is not None:
        body["score_threshold"] = score_threshold
    return qpost(f"/collections/{COLL}/points/query", body).get("result", {}).get("points", [])


def collection_points() -> int:
    """모집단 크기는 실행 시점에 잰다 — 리터럴로 박아 두면 공간을 다시 지었을 때 이 기록만
    옛 모집단을 가리킨 채 남는다(아래 embed_model 이 리터럴을 피한 것과 같은 이유)."""
    r = qpost("/collections/%s/points/count" % COLL, {"exact": True}).get("result", {})
    count = r.get("count")
    if type(count) is not int or count <= 0:
        raise ValueError("직접 채널 컬렉션 point 수는 양의 정수여야 합니다")
    return count


def null_sample_vectors(exclude_ids: set[str], n: int) -> list[np.ndarray]:
    """결정적 scroll(포인트 id 순 — RNG 무관)로 알려진 정답 ID를 제외한 청크 표본 수집."""
    vecs: list[np.ndarray] = []
    offset = None
    while len(vecs) < n:
        body = {"limit": SCROLL_PAGE, "with_payload": ["chunkId"], "with_vector": True}
        if offset is not None:
            body["offset"] = offset
        res = qpost(f"/collections/{COLL}/points/scroll", body).get("result", {})
        pts = res.get("points", [])
        if not pts:
            break
        for p in pts:
            cid = p.get("payload", {}).get("chunkId")
            if cid in exclude_ids:
                continue
            vecs.append(np.asarray(p["vector"], dtype=np.float64))
            if len(vecs) >= n:
                break
        offset = res.get("next_page_offset")
        if offset is None:
            break
    return vecs


def main() -> int:
    try:
        probes = read_probes(PROJECT_ROOT)
    except Refused as exc:
        print(json.dumps({"status": "local_review_pending" if isinstance(exc, ReviewPending) else "refused",
                          "detail": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    examples = probes["examples"]
    d_man = json.loads(D_MANIFEST.read_text(encoding="utf-8"))
    limit_cap = d_man["hard"]["global_topk_p99"]
    if type(limit_cap) is not int or not 0 < limit_cap <= DEEP_SEARCH:
        raise ValueError(f"global_topk_p99는 1..{DEEP_SEARCH} 정수여야 합니다; 심층검색 깊이와 계약을 확인하세요")

    # 1) 질문 임베딩(로컬 인코더) + 정답 청크 벡터 → 정확 코사인 + rank(검증용)
    answer_ids = {ex["answer_chunkId"] for ex in examples}
    q_vecs, verify = {}, []
    for ex in examples:
        qv = np.asarray(bsp.embed(ex["question"], COLL), dtype=np.float64)
        q_vecs[ex["name"]] = qv
        av = fetch_vector(ex["answer_chunkId"])
        ans_cos = cosine(qv, np.asarray(av, dtype=np.float64)) if av is not None else None
        hits = deep_search(qv.tolist(), DEEP_SEARCH)
        rank = next((i + 1 for i, h in enumerate(hits)
                     if h.get("payload", {}).get("chunkId") == ex["answer_chunkId"]), None)
        verify.append({
            "name": ex["name"], "answer_chunkId": ex["answer_chunkId"],
            "answer_cosine": round(ans_cos, 6) if ans_cos is not None else None,
            "answer_rank_in_deep_search": rank, "deep_search_depth": DEEP_SEARCH,
            "top1_score": round(hits[0]["score"], 6) if hits else None,
            "score_at_depth": round(hits[-1]["score"], 6) if hits else None,
        })

    # 2) answer-agnostic null: 결정적 표본 벡터 × 두 질문 코사인 pooled → 분포
    sample = null_sample_vectors(answer_ids, NULL_SAMPLE)
    if not sample:
        raise ValueError("직접 채널 null 표본이 비어 있습니다")
    pooled, per_q = [], {}
    for name, qv in q_vecs.items():
        c = [cosine(qv, s) for s in sample]
        per_q[name] = c
        pooled.extend(c)
    if not pooled:
        raise ValueError("직접 채널 질문과 null 표본의 코사인 분포가 비어 있습니다")
    arr = np.asarray(pooled)

    def pct(p): return round(float(np.percentile(arr, p)), 6)
    null_stats = {
        "n_sample_chunks": len(sample), "n_pooled_cosines": len(pooled),
        "min": round(float(arr.min()), 6), "p50": pct(50), "p90": pct(90),
        "p95": pct(95), "p99": pct(99), "max": round(float(arr.max()), 6),
        "mean": round(float(arr.mean()), 6),
    }
    theta_e = null_stats["p99"]

    # 3) 검증(도출 아님): 정답이 θ_E 를 넘고 주입 집합(≤limit_cap)에 드는가 → 채널 해결 여부.
    #    주입 메커니즘: 1차 게이트 = θ_E(score_threshold). θ_E 통과 청크 수가 limit_cap 초과 시
    #    cap 이 실효 바닥(effective_floor = rank=limit_cap 청크 점수) → answer 는 상위 limit_cap 안에
    #    들어야 실제 주입. 이 값들로 '깔끔(clean)' vs '한계적(marginal)' 을 실측 구분(과대주장 방지).
    for ex, v in zip(examples, verify):
        qv = q_vecs[ex["name"]]
        cleared = deep_search(qv.tolist(), DEEP_SEARCH, score_threshold=theta_e)
        n_clear = len(cleared)
        # DEEP_SEARCH 로 θ_E 통과분을 다 못 담을 수 있음(>DEEP_SEARCH) — 그 경우 하한만 확정.
        v["n_clearing_theta_E"] = n_clear
        v["n_clearing_is_lower_bound"] = (n_clear >= DEEP_SEARCH)
        cap_hit = cleared[limit_cap - 1] if n_clear >= limit_cap else None
        v["effective_floor"] = round(cap_hit["score"], 6) if cap_hit else theta_e
        v["cap_binds"] = bool(n_clear > limit_cap)   # cap 이 실효 선별자인가(θ_E 아님)
        # 정답이 실제 주입되는가 = θ_E 넘김 ∧ 상위 limit_cap 안(=주입집합 멤버)
        rank = v["answer_rank_in_deep_search"]
        v["clears_theta_E"] = (v["answer_cosine"] is not None and v["answer_cosine"] >= theta_e)
        v["within_limit_cap"] = (rank is not None and rank <= limit_cap)
        v["resolvable_by_channel"] = bool(v["clears_theta_E"] and v["within_limit_cap"])
        # 한계성 라벨: cap 안 하위 1/3(≥ 2/3·cap rank)이면 marginal, 아니면 clean(실측 구분).
        v["resolution_quality"] = (
            "unresolved" if not v["resolvable_by_channel"]
            else "marginal" if (rank is not None and rank >= (2 * limit_cap) // 3)
            else "clean")

    manifest = {
        "spec": "docs/tsg/RAN/email/RAN1/phase-5/design-spec/direct_query_channel_spec.md",
        "purpose": "직접-질문→E 의미 주입 채널의 점수 게이트 θ_E 와 limit safety-cap. "
                   "E⊥D: 질문→Qdrant 벡터검색만(D 미경유), ANCHORS 여전히 유일 교차, 새 구조 조인 0.",
        "theta_E": {
            "value": theta_e,
            "derivation": "고정 예시 질문 × point-ID 순 표본(알려진 정답ID 제외) 코사인 pooled 분포의 경험적 p99",
            "interpretation": "선택한 pooled 표본의 경험적 p99. 운영 질문·전체 코퍼스의 FPR은 독립 검증으로 측정한다.",
            "rule_fixed_before_answers": True,
            "null_distribution": null_stats,
            "null_provenance": {
                "collection": COLL, "points_total": collection_points(),
                "sample_method": "결정적 scroll(포인트 id 순, RNG 무관) 상위 %d 청크(정답 2건 제외)" % NULL_SAMPLE,
                "cosine": "cosine(question_embedding, chunk_vector), 두 예시 질문 pooled",
                # 모델명을 리터럴로 박지 않는다 — 선언이 바뀌면 이 기록만 옛 공간을 가리킨 채 남는다.
                "embed_model": local_encoder_for(COLL).model,
            },
        },
        "limit_cap": {
            "value": limit_cap,
            "derivation": "D-side s3_injection_manifest hard.global_topk_p99 재사용(별도 임의값 신설 X)",
            "provenance": "logs/tsg/RAN/email/RAN1/phase-5/s3_injection_manifest.json#hard.global_topk_p99",
            "role": "safety-cap only — 1차 선별자는 θ_E(score_threshold); limit 은 병리적 대량주입 방지",
        },
        "verification_answer_agnostic": {
            "note": "정답 청크는 θ_E 도출에 미사용(분리 '검증'에만). EX1/EX2 해결 여부는 튜닝이 아닌 실측 결과.",
            "examples": verify,
        },
        "invariants": {
            "llm_calls": "1 embedding per question (로컬 인코더; chat 합성 0)",
            "kg_write": 0, "read_only": True,
            "e_perp_d": "새 구조 조인 0 — ANCHORS 유일 교차 유지, 질문→E 가 D 없이 도달(E⊥D 강화)",
            "code_literals": "none — θ_E·limit_cap 은 본 매니페스트에서 로드(코드 리터럴 0, CQ AST 가드)",
        },
    }
    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

    print("=" * 78)
    print("E-5 S6 — 직접-질문→E 채널 θ_E 도출(answer-agnostic)")
    print("=" * 78)
    print(f"null(n={null_stats['n_pooled_cosines']}): min={null_stats['min']} p50={null_stats['p50']} "
          f"p90={null_stats['p90']} p99={null_stats['p99']} max={null_stats['max']}")
    print(f"θ_E = p99(null) = {theta_e}  |  limit_cap = {limit_cap}")
    for v in verify:
        print(f"  {v['name']}: answer_cos={v['answer_cosine']} rank={v['answer_rank_in_deep_search']} "
              f"n_clear_θ={v['n_clearing_theta_E']}{'+' if v['n_clearing_is_lower_bound'] else ''} "
              f"eff_floor={v['effective_floor']} cap_binds={v['cap_binds']} "
              f"→ resolvable={v['resolvable_by_channel']} ({v['resolution_quality']})")
    print(f"\n→ {OUT.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
