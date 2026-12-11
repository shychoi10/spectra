#!/usr/bin/env python3
"""
Phase-8 Step-3: CR Vector DB 검색 검증 (RAN2)

Spec: docs/tsg/RAN/formal/RAN2/phase-8/design-spec/tdoc_vectordb_specs(CR).md §4

3-Phase 검증:
  Phase A: 파싱 검증 — 청크 수, strategy 분포, 메타데이터 완전성
  Phase B: 시맨틱 검색 검증 — CQ query → Qdrant 검색 → expected 매칭
  Phase C: KG 연계 검증 — clausesAffected → sectionId 매핑 정합

Reads: logs/tsg/RAN/formal/RAN2/phase-8/cq_test_dataset.json, vectordb/parsed/cr/RAN2/ran2_cr_chunks.json
Writes: logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json

사용법:
    python3 01_validate_search.py [--collection ran2_cr_chunks] [--skip-kg]
"""

import functools
import json
import random
import math
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass


PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.embedding_registry import embed_local, local_encoder_for  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

# 저장소 루트 .env의 자격증명을 common.credentials로 읽는다.
# 개별 스크립트에 자격증명 기본값을 중복 저장하지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402

# CR 검색 CQ 의 기준 정의 정답(`cr_cq_gold`)과 TDoc 단위 순위 판정(`cr_tdoc_ranking`)은 다섯 WG 가 함께 쓴다.
_FORMAL_COMMON = Path(__file__).resolve().parents[3] / "common"
if str(_FORMAL_COMMON) not in sys.path:
    sys.path.insert(0, str(_FORMAL_COMMON))
import cr_cq_gold  # noqa: E402
import cr_tdoc_ranking  # noqa: E402

_GOLD_CACHE: dict = {}


def evaluate_criteria_gold(client, cq: dict) -> dict:
    """`match_mode = criteria_gold` CQ 를 TDoc 단위 상위 10 개의 정밀도로 판정한다.

    정답은 `cr_cq_gold.build`가 Neo4j phase-4 CR 메타데이터와 Qdrant 헤더 청크로 구성한다.
    Neo4j 연결이 필요하며 컬렉션별로 한 번 구성한 결과를 캐시한다. 기존 정답은 같은 임베딩의 검색 결과나
    제목 CONTAINS 결과에서 선택했다(`cr_cq_gold` 모듈 설명). 데이터셋의 질의·필터는
    `cr_cq_gold.CRITERIA`의 같은 CQ와 일치해야 하며 다르면 판정을 중단한다.
    """
    coll = client.config.collection_name
    if coll not in _GOLD_CACHE:
        _GOLD_CACHE[coll] = cr_cq_gold.build("RAN2", coll)
    return cr_tdoc_ranking.evaluate_with_gold(client, cq, _GOLD_CACHE[coll])


# 수백 MB인 CR 청크 파일도 한 청크씩 읽는다(`iter_chunks`).
# `load_slim_chunks`는 검증에 쓰지 않는 본문(`text`·`content`)을 제거하고
# 해당 값의 존재 여부를 `hasText`에 기록한다. 본문이 필요한 검증은 `iter_chunks`를 사용한다.
_DEC = json.JSONDecoder()
_TEXT_KEYS = ("text", "content")


def iter_chunks(path: Path):
    """청크 파일의 `chunks` 배열 원소를 하나씩 돌려준다(파일 전체를 메모리에 올리지 않는다)."""
    import json_stream
    yield from json_stream.iter_array(path, "chunks")


@functools.lru_cache(maxsize=None)
def load_slim_chunks(path: Path) -> list[dict]:
    """본문 글을 뺀 청크 목록. 글이 있었는지는 `hasText` 에 남는다."""
    slim = []
    for c in iter_chunks(path):
        has_text = any(c.get(k) for k in _TEXT_KEYS)
        for k in _TEXT_KEYS:
            c.pop(k, None)
        c["hasText"] = has_text
        slim.append(c)
    return slim


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran2_cr_chunks"
    top_k: int = 10
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-8" / "cq_test_dataset.json"
    chunks_path: Path = PROJECT_ROOT / "vectordb" / "parsed" / "cr" / "RAN2" / "ran2_cr_chunks.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-8" / "cq_search_results.json"
    skip_kg: bool = False
    use_rerank: bool = True  # Phase-8 검색 검증의 기본값: 후보 rerank_retrieve_k개의 순위를 cross-encoder 점수로 다시 정한다
    rerank_retrieve_k: int = 500
    search_cache_root: Path | None = None
    search_manifest_path: Path | None = None
    search_manifest_sha256: str | None = None


# =============================================================================
# 검색 클라이언트 (Phase-7 패턴)
# =============================================================================

class SearchClient:
    """Qdrant 검색 클라이언트."""

    def __init__(self, config: Config):
        self.config = config
        # 질의 벡터도 대상 컬렉션에 선언된 인코더로 만든다.
        # 차원이 같아도 서로 다른 인코더의 벡터는 검색 의미가 다를 수 있다.
        self.encoder = local_encoder_for(config.collection_name)
        from qdrant_client import QdrantClient

        self.qdrant = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
        )

    def embed_query(self, query: str) -> list[float]:
        """컬렉션에 선언된 로컬 인코더로 질의를 임베딩한다.

        입력 한도에 따른 절단은 embed_local이 인코더 토크나이저로 처리한다.
        다른 토크나이저로 사전 절단하면 인코더의 실제 입력 한도와 다를 수 있다.
        """
        return embed_local(self.encoder, [query], batch_size=1, input_kind="query")[0]

    def search(self, query: str, top_k: int = None, filters: dict = None) -> list[dict]:
        """공통 검색기로 검색하고 실제 원점수와 순위 점수를 구분한다."""
        return cr_tdoc_ranking.search_formatted(
            self, query, top_k=top_k, filters=filters,
            content_profile=False)

    def get_collection_count(self) -> int:
        """컬렉션 포인트 수 조회."""
        info = self.qdrant.get_collection(self.config.collection_name)
        return info.points_count


# =============================================================================
# Phase A: 파싱 검증
# =============================================================================

def validate_parsing_from_chunks(chunks: list[dict]) -> dict:
    """파싱 결과 검증 (dedup된 chunks 리스트 기반, 교훈 24)."""
    print("\n" + "=" * 60)
    print("Phase A: Parsing Validation (dedup)")
    print("=" * 60)

    total = len(chunks)
    print(f"\n  총 청크 (dedup): {total}")

    strategy_dist = {}
    for c in chunks:
        s = c.get("strategy", "?")
        strategy_dist[s] = strategy_dist.get(s, 0) + 1

    print("  Strategy 분포:")
    for s in sorted(strategy_dist.keys()):
        print(f"    {s}: {strategy_dist[s]}")

    type_dist = {}
    for c in chunks:
        ct = c.get("chunkType", "?")
        type_dist[ct] = type_dist.get(ct, 0) + 1

    print("  ChunkType 분포:")
    for ct in sorted(type_dist.keys()):
        print(f"    {ct}: {type_dist[ct]}")

    unique_tdocs = set(c.get("tdocNumber", "") for c in chunks if c.get("tdocNumber"))
    print(f"  Unique CR: {len(unique_tdocs)}")

    missing_fields = {"tdocNumber": 0, "specNumber": 0, "crNumber": 0, "text": 0}
    for c in chunks:
        for field in missing_fields:
            if not (c.get("hasText") if field in _TEXT_KEYS else c.get(field)):
                missing_fields[field] += 1

    print("  메타데이터 누락:")
    for field, count in missing_fields.items():
        status = "OK" if count == 0 else f"WARN ({count})"
        print(f"    {field}: {status}")

    token_counts = [c.get("tokenCount", 0) for c in chunks if c.get("chunkType") == "body"]
    if token_counts:
        print(f"  본문 토큰: min={min(token_counts)}, max={max(token_counts)}, "
              f"avg={sum(token_counts)//len(token_counts)}")

    return {
        "status": "OK" if total and not any(missing_fields.values()) else "FAIL",
        "total_chunks": total,
        "unique_crs": len(unique_tdocs),
        "strategy_distribution": strategy_dist,
        "type_distribution": type_dist,
        "missing_fields": missing_fields,
        "body_token_range": {
            "min": min(token_counts) if token_counts else 0,
            "max": max(token_counts) if token_counts else 0,
        },
    }


def validate_parsing(chunks_path: Path) -> dict:
    """파싱 결과 검증 (ran2_cr_chunks.json 기반)."""
    print("\n" + "=" * 60)
    print("Phase A: Parsing Validation")
    print("=" * 60)

    if not chunks_path.exists():
        print(f"  [ERROR] 파일 없음: {chunks_path}")
        return {"status": "ERROR", "message": "chunks file not found"}

    chunks = load_slim_chunks(chunks_path)
    total = len(chunks)

    print(f"\n  총 청크: {total}")

    # Strategy 분포
    strategy_dist = {}
    for c in chunks:
        s = c.get("strategy", "?")
        strategy_dist[s] = strategy_dist.get(s, 0) + 1

    print("  Strategy 분포:")
    for s in sorted(strategy_dist.keys()):
        print(f"    {s}: {strategy_dist[s]}")

    # ChunkType 분포
    type_dist = {}
    for c in chunks:
        ct = c.get("chunkType", "?")
        type_dist[ct] = type_dist.get(ct, 0) + 1

    print("  ChunkType 분포:")
    for ct in sorted(type_dist.keys()):
        print(f"    {ct}: {type_dist[ct]}")

    # CR 수 (unique tdoc_number)
    unique_tdocs = set(c.get("tdocNumber", "") for c in chunks if c.get("tdocNumber"))
    print(f"  Unique CR: {len(unique_tdocs)}")

    # 메타데이터 완전성
    missing_fields = {"tdocNumber": 0, "specNumber": 0, "crNumber": 0, "text": 0}
    for c in chunks:
        for field in missing_fields:
            if not (c.get("hasText") if field in _TEXT_KEYS else c.get(field)):
                missing_fields[field] += 1

    print("  메타데이터 누락:")
    for field, count in missing_fields.items():
        status = "OK" if count == 0 else f"WARN ({count})"
        print(f"    {field}: {status}")

    # 토큰 범위
    token_counts = [c.get("tokenCount", 0) for c in chunks if c.get("chunkType") == "body"]
    if token_counts:
        print(f"  본문 토큰: min={min(token_counts)}, max={max(token_counts)}, "
              f"avg={sum(token_counts)//len(token_counts)}")

    return {
        "status": "OK" if total and not any(missing_fields.values()) else "FAIL",
        "total_chunks": total,
        "unique_crs": len(unique_tdocs),
        "strategy_distribution": strategy_dist,
        "type_distribution": type_dist,
        "missing_fields": missing_fields,
        "body_token_range": {
            "min": min(token_counts) if token_counts else 0,
            "max": max(token_counts) if token_counts else 0,
        },
    }


# =============================================================================
# Phase B: 시맨틱 검색 검증
# =============================================================================

def evaluate_cq(cq: dict, results: list[dict], chunks_data: list[dict] = None,
                client: "SearchClient" = None) -> dict:
    """CQ 결과 평가 — match_mode별 분기."""
    for index, hit in enumerate(results):
        score = hit.get("score") if isinstance(hit, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Search result {index}: score must be a finite number")
    match_mode = cq.get("match_mode", "contains_any")
    top_score = results[0]["score"] if results else 0.0

    # --- skip ---
    if match_mode == "skip":
        return {"status": "SKIP", "reason": "Cross-DB (Phase-7 필요)"}

    # --- cross_db_cr_to_ts: CR 검색 후 clausesAffected/specNumber로 ts_sections 교차 검색 ---
    # RAN1 검증기의 CR→TS 검색 절차를 RAN2 Phase-7 컬렉션에 적용한다.
    if match_mode == "cross_db_cr_to_ts":
        expected = cq.get("expected_tdocs", [])
        expected_prefix = cq.get("expected_section_prefix", "")
        ts_collection = cq.get("ts_collection", "ran2_ts_sections")

        found_tdocs = [r["tdocNumber"] for r in results]
        cr_hits = [e for e in expected if e in found_tdocs]
        if not cr_hits:
            return {
                "status": "FAIL",
                "reason": "CR not found in cr_chunks",
                "expected": expected,
                "found_tdocs": found_tdocs[:5],
                "top_score": top_score,
            }

        target_cr = None
        for r in results:
            if r["tdocNumber"] in cr_hits:
                target_cr = r
                break

        spec_num = target_cr.get("specNumber", "")
        clauses = target_cr.get("clausesAffected", [])

        if not spec_num or not clauses:
            return {
                "status": "WARN",
                "reason": "CR found but no specNumber/clausesAffected metadata",
                "cr_tdoc": target_cr["tdocNumber"],
                "top_score": top_score,
            }

        try:
            from qdrant_client.http.models import Filter, FieldCondition, MatchValue
            clause_list = clauses if isinstance(clauses, list) else [str(clauses)]
            matching_clause = None
            for cl in clause_list:
                if f"{spec_num}-{cl}".startswith(expected_prefix):
                    matching_clause = cl
                    break
            clause_query = matching_clause or (clause_list[0] if clause_list else "")
            section_id_prefix = f"{spec_num}-{clause_query}" if matching_clause else expected_prefix

            # paginated scroll: spec 별 전체 sections (limit=50은 큰 spec에 부족)
            ts_points = []
            scroll_offset = None
            while True:
                ts_results = client.qdrant.scroll(
                    collection_name=ts_collection,
                    scroll_filter=Filter(must=[
                        FieldCondition(key="specNumber", match=MatchValue(value=spec_num)),
                    ]),
                    limit=2000,
                    offset=scroll_offset,
                    with_payload=True,
                    with_vectors=False,
                )
                ts_points.extend(ts_results[0])
                scroll_offset = ts_results[1]
                if scroll_offset is None:
                    break
            ts_hits = [p for p in ts_points
                       if (p.payload.get("sectionId", "") or "").startswith(section_id_prefix)]

            return {
                "status": "PASS" if ts_hits else "WARN",
                "cr_tdoc": target_cr["tdocNumber"],
                "spec": spec_num,
                "clause": clause_query,
                "section_id_prefix": section_id_prefix,
                "ts_hits": len(ts_hits),
                "ts_total_for_spec": len(ts_points),
                "top_score": top_score,
            }
        except Exception as e:
            return {
                "status": "WARN",
                "reason": f"ts_sections lookup failed: {e}",
                "top_score": top_score,
            }

    # --- cross_db_ts_to_cr: TS section 텍스트로 cr_chunks 시맨틱 검색 ---
    if match_mode == "cross_db_ts_to_cr":
        expected = cq.get("expected_tdocs", [])
        ts_collection = cq.get("ts_collection", "ran2_ts_sections")
        ts_filter = cq.get("ts_section_filter", {})

        try:
            from qdrant_client.http.models import Filter, FieldCondition, MatchValue

            conditions = []
            for k, v in ts_filter.items():
                conditions.append(FieldCondition(key=k, match=MatchValue(value=v)))

            ts_results = client.qdrant.scroll(
                collection_name=ts_collection,
                scroll_filter=Filter(must=conditions) if conditions else None,
                limit=5,
                with_payload=True,
                with_vectors=False,
            )
            ts_points = ts_results[0]

            if not ts_points:
                return {
                    "status": "WARN",
                    "reason": "No matching section in ts_sections",
                    "ts_filter": ts_filter,
                    "top_score": 0.0,
                }

            section_text = ts_points[0].payload.get("text", "")[:500]
            if not section_text:
                return {
                    "status": "WARN",
                    "reason": "Section text empty",
                    "top_score": 0.0,
                }

            section_num = ts_filter.get("sectionNumber", "")
            if section_num:
                cr_filter = Filter(must=[
                    FieldCondition(key="clausesAffected", match=MatchValue(value=section_num))
                ])
                # paginated scroll — limit=100은 인기 clause(수천 chunks)에서 부족
                found_tdocs_set = set()
                scroll_offset = None
                while True:
                    cr_results_scroll = client.qdrant.scroll(
                        collection_name=cq.get("cr_collection", "ran2_cr_chunks"),
                        scroll_filter=cr_filter,
                        limit=2000,
                        offset=scroll_offset,
                        with_payload=True,
                        with_vectors=False,
                    )
                    for p in cr_results_scroll[0]:
                        tn = p.payload.get("tdocNumber", "")
                        if tn:
                            found_tdocs_set.add(tn)
                    scroll_offset = cr_results_scroll[1]
                    if scroll_offset is None:
                        break
                found_tdocs = sorted(found_tdocs_set)
            else:
                found_tdocs = []
            hits = [e for e in expected if e in found_tdocs]

            return {
                "status": "PASS" if hits else "WARN",
                "expected": expected,
                "found_tdocs": found_tdocs[:10],
                "hits": hits,
                "section_text_preview": section_text[:100],
                "top_score": ts_points[0].payload.get("tokenCount", 0) if ts_points else 0,
            }
        except Exception as e:
            return {
                "status": "WARN",
                "reason": f"Cross-DB ts→cr failed: {e}",
                "top_score": 0.0,
            }

    # --- contains_any: expected_tdocs 중 하나라도 top-K에 있으면 PASS ---
    if match_mode == "contains_any":
        expected = cq.get("expected_tdocs", [])
        found_tdocs = [r["tdocNumber"] for r in results]

        if not expected:
            # 정답 라벨이 비어 있으면 검색 결과를 기록하고 UNVERIFIED_LABELS를 반환한다.
            return {
                "status": "UNVERIFIED_LABELS",
                "top_score": top_score,
                "found_tdocs": found_tdocs[:5],
                "note": "expected_tdocs labels require review",
            }

        hits = [e for e in expected if e in found_tdocs]
        return {
            "status": "PASS" if hits else "FAIL",
            "expected": expected,
            "found_tdocs": found_tdocs[:5],
            "hits": hits,
            "recall": round(len(hits) / len(expected), 2),
            "top_score": top_score,
        }

    # --- any: 결과 존재 확인 ---
    if match_mode == "any":
        return {
            "status": "PASS" if results else "FAIL",
            "top_score": top_score,
            "total_results": len(results),
        }

    # --- filter_only: 필터 필드 값 일치 확인 ---
    if match_mode == "filter_only":
        verify_field = cq.get("verify_filter", "")
        expected_value = cq.get("filters", {}).get(verify_field, "")

        if not results:
            return {
                "status": "FAIL",
                "note": "no results to check filter accuracy",
                "top_score": 0.0,
            }

        all_match = all(r.get(verify_field, "") == expected_value for r in results)
        return {
            "status": "PASS" if all_match else "FAIL",
            "filter_field": verify_field,
            "expected_value": expected_value,
            "total_results": len(results),
            "all_match": all_match,
            "top_score": top_score,
        }

    # --- low_score: 낮은 유사도 확인 ---
    if match_mode == "low_score":
        max_score = cq.get("max_score", 0.3)
        return {
            "status": "PASS" if top_score < max_score else "FAIL",
            "top_score": top_score,
            "max_score": max_score,
        }

    # --- noise_check: 노이즈 수준 기록 ---
    if match_mode == "noise_check":
        return {
            "status": "UNVERIFIED_LABELS",
            "top_score": top_score,
            "total_results": len(results),
            "note": "manual relevance review required",
        }

    # --- strategy_a_check: Strategy A CR은 헤더만 ---
    if match_mode == "strategy_a_check":
        chunk_types = [r["chunkType"] for r in results]
        # 전략별 필터와 검토한 정답이 있어야 검색 품질을 판정할 수 있다.
        return {
            "status": "UNVERIFIED_LABELS",
            "top_score": top_score,
            "chunk_types": chunk_types[:5],
            "note": "Strategy A check — results should be header-heavy",
        }

    # --- header_higher / body_higher: chunkType 분리 + cross-encoder 재정렬 ---
    # header와 body를 각각 검색하고 같은 질의의 cross-encoder 최고 점수를 비교한다.
    def _rerank_chunktype_best(query, chunk_type, top_k=20):
        results = client.search(query, top_k=top_k,
                                filters={**cq.get("filters",{}), "chunkType": chunk_type})
        if not results:
            return None, None
        bi_best = max(r["score"] for r in results)
        try:
            import sys as _s
            from pathlib import Path as _P
            _s.path.insert(0, str(_P(__file__).resolve().parents[7] / "scripts" / "common"))
            from llm_quality.reranker_module import Reranker
            rr_results = Reranker.shared().rerank(query, [dict(r) for r in results], top_k=top_k, mode="rerank_only")
            rr_best = max((c.get("rerank_score", 0) for c in rr_results), default=bi_best)
        except Exception:
            raise
        return bi_best, rr_best

    if match_mode == "header_higher":
        bi_h, rr_h = _rerank_chunktype_best(cq.get("query",""), "header")
        bi_b, rr_b = _rerank_chunktype_best(cq.get("query",""), "body")
        return {
            "status": "PASS" if rr_h is not None and rr_b is not None and rr_h >= rr_b else "WARN",
            "best_header_score": rr_h,
            "best_body_score": rr_b,
            "bi_header_score": bi_h,
            "bi_body_score": bi_b,
            "top_score": top_score,
            "note": "header should score higher for 'why' queries (BGE rerank)",
        }

    if match_mode == "body_higher":
        bi_h, rr_h = _rerank_chunktype_best(cq.get("query",""), "header")
        bi_b, rr_b = _rerank_chunktype_best(cq.get("query",""), "body")
        return {
            "status": "PASS" if rr_h is not None and rr_b is not None and rr_b >= rr_h else "WARN",
            "best_header_score": rr_h,
            "best_body_score": rr_b,
            "bi_header_score": bi_h,
            "bi_body_score": bi_b,
            "top_score": top_score,
            "note": "body should score higher for 'what changed' queries (BGE rerank)",
        }

    # --- metadata_check: KG 연계 검증 (Phase C) ---
    if match_mode == "metadata_check":
        return {"status": "DEFER", "note": "KG check deferred to Phase C"}

    # --- strategy_check: 파싱 데이터 기반 전략 분포 ---
    if match_mode == "strategy_check":
        return evaluate_strategy_check(cq, chunks_data)

    # --- total_check: 전체 청크 수 범위 ---
    if match_mode == "total_check":
        return evaluate_total_check(cq, chunks_data)

    # --- max_token_check: 최대 토큰 제한 ---
    if match_mode == "max_token_check":
        return evaluate_max_token_check(cq, chunks_data)

    # --- min_token_check: 최소 토큰 제한 ---
    if match_mode == "min_token_check":
        return evaluate_min_token_check(cq, chunks_data)

    return {"status": "UNKNOWN", "top_score": top_score}


def evaluate_strategy_check(cq: dict, chunks: list[dict]) -> dict:
    """Strategy 분포 검증."""
    if not chunks:
        return {"status": "FAIL", "note": "no chunks data"}

    expected_strategy = cq.get("expected_strategy", "")
    expected_count = cq.get("expected_count", 0)

    # Strategy별 unique CR 수 (header chunk 기준으로 CR 1건)
    strategy_crs = set()
    body_count: dict[str, int] = {}
    for c in chunks:
        if c.get("strategy") == expected_strategy and c.get("chunkType") == "header":
            strategy_crs.add(c.get("tdocNumber", ""))
        elif c.get("chunkType") == "body":
            body_count[c.get("tdocNumber", "")] = body_count.get(c.get("tdocNumber", ""), 0) + 1

    actual = len(strategy_crs)
    # ±20% 허용 범위
    low = int(expected_count * 0.8)
    high = int(expected_count * 1.2) + 1

    # 주의: 수만 보면 전략이 뜻하는 모양이 깨져도 통과한다. Spec §4.7 S-1 · S-2 는 CR 마다 본문 청크 수가
    # 정해져 있으므로(A 0개, B 1개) 하나라도 어긋나면 FAIL 이다. C · D 는 본문이 1개 이상이어야 한다는 것만
    # 본다 — C 는 작은 절을 이웃에 합치고 D 는 문단 경계에서만 끊어(HARD_MAX 를 넘는 문단만 강제로 쪼갠다)
    # 저장된 청크로는 절 수 · 조각 목표와의 일치를 다시 셀 수 없다.
    def shape_ok(n: int) -> bool:
        return n == 0 if expected_strategy == "A" else n == 1 if expected_strategy == "B" else n >= 1
    broken = sorted(t for t in strategy_crs if not shape_ok(body_count.get(t, 0)))

    if broken:
        status = "FAIL"
    else:
        status = "PASS" if low <= actual <= high else "WARN"
    return {
        "status": status,
        "strategy": expected_strategy,
        "expected": expected_count,
        "actual": actual,
        "tolerance": f"{low}-{high}",
        "shapeBroken": len(broken),
        "shapeBrokenSample": broken[:5],
    }


def evaluate_total_check(cq: dict, chunks: list[dict]) -> dict:
    """전체 청크 수 범위 검증."""
    if not chunks:
        return {"status": "FAIL", "note": "no chunks data"}

    expected_range = cq.get("expected_range", [0, 9999])
    actual = len(chunks)

    return {
        "status": "PASS" if expected_range[0] <= actual <= expected_range[1] else "FAIL",
        "expected_range": expected_range,
        "actual": actual,
    }


def evaluate_max_token_check(cq: dict, chunks: list[dict]) -> dict:
    """본문 청크 최대 토큰 검증."""
    if not chunks:
        return {"status": "FAIL", "note": "no chunks data"}

    max_limit = cq.get("max_body_tokens", 5000)
    body_tokens = [c.get("tokenCount", 0) for c in chunks if c.get("chunkType") == "body"]

    if not body_tokens:
        return {"status": "PASS", "note": "no body chunks"}

    max_actual = max(body_tokens)
    violations = sum(1 for t in body_tokens if t > max_limit)

    return {
        "status": "PASS" if violations == 0 else "WARN",
        "max_limit": max_limit,
        "max_actual": max_actual,
        "violations": violations,
        "total_body_chunks": len(body_tokens),
    }


def evaluate_min_token_check(cq: dict, chunks: list[dict]) -> dict:
    """청크 최소 토큰 검증 (Strategy A 제외)."""
    if not chunks:
        return {"status": "FAIL", "note": "no chunks data"}

    min_limit = cq.get("min_body_tokens", 50)
    # Strategy A의 header는 매우 짧을 수 있으므로 body만 검증
    body_tokens = [c.get("tokenCount", 0) for c in chunks
                   if c.get("chunkType") == "body"]

    if not body_tokens:
        return {"status": "PASS", "note": "no body chunks"}

    min_actual = min(body_tokens)
    violations = sum(1 for t in body_tokens if t < min_limit)

    return {
        "status": "PASS" if violations == 0 else "WARN",
        "min_limit": min_limit,
        "min_actual": min_actual,
        "violations": violations,
        "total_body_chunks": len(body_tokens),
    }


# =============================================================================
# Phase C: KG 연계 검증
# =============================================================================

def load_phase7_ts_parser():
    """Phase-7 TS 절 파서 모듈을 불러온다. K-03은 이 모듈의 설계 제외 판정 함수를 사용한다."""
    import importlib.util
    path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-7" / "ts-parser" / "01_parse_ts_sections.py"
    spec = importlib.util.spec_from_file_location("ran2_phase7_ts_parser", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def phase7_design_exclusions(p7, spec_number: str, section_numbers: set[str]) -> dict[str, str | None]:
    """절 번호마다 Phase-7 이 설계상 청크로 싣지 않은 사유를 돌려준다. 설계 제외가 아니면 None.

    입력은 Phase-7 과 같은 판(`ts_release_slots.latest_release`)의 본문 파트이고, 제목 판정 · 제외 판정은 Phase-7
    파서의 함수(`HEADING_LEVEL_MAP` · `docx_text.heading_styled_role` · `parse_heading_text` · `is_excluded_heading` ·
    `ts_section_number.is_void_text` · `is_asn1_heading`)를 그대로 부른다. 사유는 셋이다.
      - `is_excluded_heading` 이 돌려준 값(References · 변경 이력)
      - void: 제목이 비운 절이거나, 해당 제목에 직접 속한 본문 문단이 있고 모두 비운 절 표시다
      - asn1: 해당 제목에 직접 속한 본문(문단·표)이 없고 하위 제목에 ASN.1 정의 절(대시로 시작하는 제목)이 있다.
        Phase-7 은 그 정의 절을 빼므로 상위 절은 내용 없는 절로 남아 청크가 되지 않는다
    판에 그 번호의 제목이 없거나, 해당 제목의 본문이 있는데 비운 절이 아니면 None 이다. 그런 절은 실제 누락으로 센다.
    """
    out: dict[str, str | None] = {n: None for n in section_numbers}
    picked = p7.ts_release_slots.latest_release(p7.SOURCE_DIR / spec_number)
    if picked is None:
        return out
    _, parts = picked
    is_asn1 = getattr(p7, "is_asn1_heading", None)  # ASN.1 정의 절 제외가 없는 WG 파서에는 이 함수가 없다
    heads: list[dict] = []
    for part in parts:
        doc = p7.docx_text.open_document(str(part))
        for child in p7.docx_text.iter_blocks(doc.element.body):
            tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
            if tag == "tbl":
                if heads:
                    heads[-1]["tables"] += 1
                continue
            if tag != "p":
                continue
            para = p7.Paragraph(child, doc)
            style = para.style.name if para.style else ""
            text = p7.docx_text.final_text(para)
            role = p7.docx_text.heading_styled_role(style, text) if style in p7.HEADING_LEVEL_MAP else None
            if style in p7.HEADING_LEVEL_MAP and not role and text:
                num, title = p7.parse_heading_text(text, style)
                heads.append({"level": p7.HEADING_LEVEL_MAP[style], "num": num, "title": title,
                              "asn1": bool(is_asn1 and is_asn1(text)), "paras": [], "tables": 0})
            elif heads and text.strip():
                heads[-1]["paras"].append(text.strip())
    first = {}
    for i, h in enumerate(heads):
        if h["num"] and not h["asn1"]:
            first.setdefault(h["num"], i)
    for num in section_numbers:
        i = first.get(num)
        if i is None:
            continue
        h = heads[i]
        reason = p7.is_excluded_heading(num, h["title"])
        if reason:
            out[num] = reason
            continue
        if p7.ts_section_number.is_void_text(h["title"]) or (
                h["paras"] and all(p7.ts_section_number.is_void_text(p) for p in h["paras"])):
            out[num] = "void"
            continue
        if h["paras"] or h["tables"]:
            continue
        j = i + 1
        while j < len(heads) and (heads[j]["asn1"] or heads[j]["level"] > h["level"]):
            if heads[j]["asn1"]:
                out[num] = "asn1"
                break
            j += 1
    return out


def validate_kg_links(chunks: list[dict], config: Config) -> list[dict]:
    """KG 연계 검증 — Neo4j + Phase-7 Qdrant 교차 확인."""
    print("\n" + "=" * 60)
    print("Phase C: KG Link Validation")
    print("=" * 60)

    results = []

    # K-1: tdocNumber → Neo4j CR 노드 존재
    try:
        from neo4j import GraphDatabase
        with GraphDatabase.driver(axis.bolt_uri("RAN2"),
                                  auth=credentials.neo4j_auth()) as driver:
            with driver.session(default_access_mode="READ") as session:
                def read(query, **params):
                    return session.execute_read(lambda tx: list(tx.run(query, **params)))

                # K-1: tdocNumber
                tdocs = set(c.get("tdocNumber", "") for c in chunks if c.get("tdocNumber"))
                result = read(
                    "UNWIND $tdocs AS t "
                    "OPTIONAL MATCH (n {tdocNumber: t}) "
                    "WHERE n:CR OR n:Tdoc "
                    "WITH t, count(n) > 0 AS found "
                    "RETURN t, found",
                    tdocs=list(tdocs),
                )
                found_count = sum(1 for r in result if r["found"])
                total = len(tdocs)
                k1_status = "PASS" if total > 0 and found_count == total else "WARN"
                print(f"  [K-1] tdocNumber → Neo4j: {found_count}/{total} ({k1_status})")
                results.append({
                    "cq_id": "K-01", "status": k1_status,
                    "found": found_count, "total": total,
                })

                # K-2: specNumber
                specs = set(c.get("specNumber", "") for c in chunks if c.get("specNumber"))
                result = read(
                    "UNWIND $specs AS s "
                    "OPTIONAL MATCH (sp:Spec {specNumber: s}) "
                    # 같은 키로 여러 노드가 조회되어도 키마다 한 행과 존재 여부를 반환한다.
                    "WITH s, count(sp) > 0 AS found "
                    "RETURN s, found",
                    specs=list(specs),
                )
                found_count = sum(1 for r in result if r["found"])
                total = len(specs)
                k2_status = "PASS" if total > 0 and found_count == total else "WARN"
                print(f"  [K-2] specNumber → Neo4j: {found_count}/{total} ({k2_status})")
                results.append({
                    "cq_id": "K-02", "status": k2_status,
                    "found": found_count, "total": total,
                })

                # K-4: crPackId
                packs = set(c.get("crPackId", "") for c in chunks
                            if c.get("crPackId") and c.get("chunkType") == "header")
                result = read(
                    "UNWIND $packs AS p "
                    "OPTIONAL MATCH (cp:CRPack {crPackId: p}) "
                    # 같은 키로 여러 노드가 조회되어도 키마다 한 행과 존재 여부를 반환한다.
                    "WITH p, count(cp) > 0 AS found "
                    "RETURN p, found",
                    packs=list(packs),
                )
                found_count = sum(1 for r in result if r["found"])
                total = len(packs)
                k4_status = "PASS" if total > 0 and found_count == total else "WARN"
                print(f"  [K-4] crPackId → Neo4j: {found_count}/{total} ({k4_status})")
                results.append({
                    "cq_id": "K-04", "status": k4_status,
                    "found": found_count, "total": total,
                })

                # K-5: clausesAffected 일관성
                # in-scope filter (RAN2의 Phase-3 적재 대상인 38.*만). cross-WG는 별도 카운트.
                all_cr = [c for c in chunks
                          if c.get("chunkType") == "header" and c.get("clausesAffected")]
                cr_with_clauses = [c for c in all_cr if c.get("specNumber", "").startswith("38.")]
                cross_wg = len(all_cr) - len(cr_with_clauses)
                matched = 0
                for cr in cr_with_clauses[:10]:  # 샘플 10건 (in-scope만)
                    tdoc = cr.get("tdocNumber", "")
                    r = read(
                        "MATCH (cr:CR {tdocNumber: $tdoc})-[:MODIFIES_SECTION]->(s:Section) "
                        "RETURN count(s) AS cnt",
                        tdoc=tdoc,
                    )
                    record = r[0] if r else None
                    if record and record["cnt"] > 0:
                        matched += 1
                sample = min(10, len(cr_with_clauses))
                k5_status = "PASS" if sample > 0 and matched == sample else "WARN"
                print(f"  [K-5] clausesAffected consistency: {matched}/{sample} ({k5_status}) [in-scope; cross-WG excluded: {cross_wg}]")
                results.append({
                    "cq_id": "K-05", "status": k5_status,
                    "matched": matched, "sample": sample, "cross_wg_excluded": cross_wg,
                })
    except Exception as e:
        print(f"  [WARN] Neo4j 연결 실패, K-1/K-2/K-4/K-5 건너뜀: {e}")
        for kid in ["K-01", "K-02", "K-04", "K-05"]:
            results.append({"cq_id": kid, "status": "SKIP", "reason": str(e)})

    # K-3: sectionIds → Phase-7 ts_sections Qdrant
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.http.models import Filter, FieldCondition, MatchValue

        qdrant = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)

        # Phase-7 ts_sections에 적재된 in-scope spec 집합 (paginated)
        ts_specs = set()
        scroll_offset = None
        while True:
            res = qdrant.scroll(
                collection_name="ran2_ts_sections",
                limit=2000,
                with_payload=["specNumber"],
                with_vectors=False,
                offset=scroll_offset,
            )
            for p in res[0]:
                sn = p.payload.get("specNumber")
                if sn:
                    ts_specs.add(sn)
            scroll_offset = res[1]
            if scroll_offset is None:
                break

        # in-scope sectionIds만 수집 (cross-series 참조는 별도 카운트)
        all_section_ids = set()
        cross_series_ids = set()
        for c in chunks:
            for sid in c.get("sectionIds", []):
                # sid = "{spec}-{절}". spec 자체에 하이픈이 있을 수 있어(38.101-1) 첫 하이픈에서
                # 끊지 않고, 적재된 spec 가운데 sid 앞머리와 맞는 가장 긴 것을 쓴다.
                spec = max((s for s in ts_specs if sid.startswith(s + "-")), key=len, default="")
                if spec in ts_specs:
                    all_section_ids.add(sid)
                else:
                    cross_series_ids.add(sid)

        if all_section_ids:
            found = 0
            missing_by_spec: dict[str, list[str]] = {}
            # 집합의 차례는 문자열 해시 시드에 따라 실행마다 달라 [:20] 표본이 매번 바뀌었다. 정렬한 뒤 고정 시드로 고른다.
            sample_ids = random.Random(0).sample(sorted(all_section_ids), min(20, len(all_section_ids)))  # 샘플 20건 (in-scope)
            for sid in sample_ids:
                result = qdrant.scroll(
                    collection_name="ran2_ts_sections",
                    scroll_filter=Filter(must=[
                        FieldCondition(key="sectionId", match=MatchValue(value=sid))
                    ]),
                    limit=1,
                    with_payload=False,
                    with_vectors=False,
                )
                # Fallback: chunks의 sectionId는 base section이지만 ts_sections는 leaf sub-section만.
                # sub-spec 정확 split + sectionId 자체 prefix check.
                if not result[0]:
                    if "-" in sid:
                        # 절 번호에도 하이픈이 포함될 수 있어(A.1-1) 마지막 하이픈이 아니라
                        # 앞에서 고른 spec 을 쓴다.
                        spec_part = max((s for s in ts_specs if sid.startswith(s + "-")),
                                        key=len, default=sid.rsplit("-", 1)[0])
                        # 해당 spec의 포인트를 페이지 끝까지 조회해 하위 절을 찾는다(페이지당 2000개).
                        prefix = f"{sid}."
                        spec_offset = None
                        while not result[0]:
                            page, spec_offset = qdrant.scroll(
                                collection_name="ran2_ts_sections",
                                scroll_filter=Filter(must=[
                                    FieldCondition(key="specNumber", match=MatchValue(value=spec_part))
                                ]),
                                limit=2000, offset=spec_offset, with_payload=["sectionId"], with_vectors=False,
                            )
                            for p in page:
                                if (p.payload.get("sectionId", "") or "").startswith(prefix):
                                    result = ([p], None)
                                    break
                            if spec_offset is None:
                                break
                if result[0]:
                    found += 1
                else:
                    miss_spec = max((s for s in ts_specs if sid.startswith(s + "-")), key=len, default="")
                    missing_by_spec.setdefault(miss_spec, []).append(sid)

            # Phase-7 이 설계상 청크로 싣지 않는 절(References · 비운 절 · ASN.1 정의 하위 절만 있는 절)은 ts_sections 에
            # 없는 것이 정상이다. 그 판정은 Phase-7 파서 함수로 하고 따로 센다. 그 밖의 누락만 WARN 근거로 남긴다.
            design_excluded_by_reason: dict[str, int] = {}
            missing_ids: list[str] = []
            classification_error = None
            if missing_by_spec:
                try:
                    p7 = load_phase7_ts_parser()
                    for miss_spec, sids in sorted(missing_by_spec.items()):
                        if not miss_spec:
                            missing_ids.extend(sids)
                            continue
                        reasons = phase7_design_exclusions(p7, miss_spec, {sid[len(miss_spec) + 1:] for sid in sids})
                        for sid in sids:
                            reason = reasons.get(sid[len(miss_spec) + 1:])
                            if reason:
                                design_excluded_by_reason[reason] = design_excluded_by_reason.get(reason, 0) + 1
                            else:
                                missing_ids.append(sid)
                except Exception as e:
                    # 판정을 못 하면 설계 제외로 빼지 않고 전부 실제 누락으로 둔다.
                    classification_error = f"{type(e).__name__}: {e}"
                    design_excluded_by_reason = {}
                    missing_ids = [sid for sids in missing_by_spec.values() for sid in sids]
            design_excluded = sum(design_excluded_by_reason.values())
            judged = len(sample_ids) - design_excluded
            k3_status = "PASS" if judged > 0 and not missing_ids else "WARN"
            print(f"  [K-3] sectionIds → ts_sections: {found}/{judged} ({k3_status}) [in-scope 표본 {len(sample_ids)}; Phase-7 설계 제외 {design_excluded} {design_excluded_by_reason}; 실제 누락 {len(missing_ids)}; cross-series excluded: {len(cross_series_ids)}]")
            results.append({
                "cq_id": "K-03", "status": k3_status,
                "found": found, "sample": len(sample_ids),
                "in_scope_section_ids": len(all_section_ids),
                "cross_series_section_ids": len(cross_series_ids),
                "judged": judged,
                "design_excluded": design_excluded,
                "design_excluded_by_reason": design_excluded_by_reason,
                "missing": len(missing_ids),
                "missing_ids": missing_ids,
                "classification_error": classification_error,
            })
        else:
            print("  [K-3] in-scope sectionIds 없음 → SKIP")
            results.append({"cq_id": "K-03", "status": "SKIP", "reason": "no in-scope sectionIds",
                            "cross_series_section_ids": len(cross_series_ids)})
    except Exception as e:
        print(f"  [WARN] Phase-7 Qdrant 확인 실패: {e}")
        results.append({"cq_id": "K-03", "status": "SKIP", "reason": str(e)})

    return results


# =============================================================================
# 메인 검증
# =============================================================================

def run_validation(config: Config):
    """전체 검증 실행."""
    # 같은 프로세스의 새 실행은 갱신된 청크와 gold를 다시 읽는다.
    load_slim_chunks.cache_clear()
    _GOLD_CACHE.clear()
    print("=" * 60)
    print("Phase-8 RAN2 CR Vector DB Validation")
    print("=" * 60)

    # CQ 데이터셋 로드
    with open(config.cq_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)
    cqs = dataset["cqs"]
    if not cqs:
        print("  [ERROR] CQ 데이터셋이 비어 있습니다.")
        return 1
    print(f"\n  CQ 데이터셋: {len(cqs)}개")

    # 청크 데이터 로드 + dedup (교훈 24: CRPack 중복 배포)
    chunks_data = []
    if config.chunks_path.exists():
        raw_chunks = load_slim_chunks(config.chunks_path)
        seen_ids = {}
        for c in raw_chunks:
            cid = c.get("chunkId", "")
            if cid not in seen_ids:
                seen_ids[cid] = c
        chunks_data = list(seen_ids.values())
        if len(raw_chunks) != len(chunks_data):
            print(f"  청크 dedup: {len(raw_chunks)} → {len(chunks_data)} "
                  f"({len(raw_chunks) - len(chunks_data)}건 중복 제거)")

    # =========================
    # Phase A: 파싱 검증 (dedup된 chunks_data 사용)
    # =========================
    # 청크 파일이 없으면 0건을 OK 로 집계하지 않고 다른 WG 사본처럼 ERROR 로 남긴다.
    if config.chunks_path.exists():
        parsing_result = validate_parsing_from_chunks(chunks_data)
    else:
        parsing_result = validate_parsing(config.chunks_path)

    # =========================
    # Phase B: 시맨틱 검색 검증
    # =========================
    print("\n" + "=" * 60)
    print("Phase B: Semantic Search Validation")
    print("=" * 60)

    try:
        client = SearchClient(config)
        total_points = client.get_collection_count()
        print(f"  Qdrant 연결 OK — {total_points} 포인트")
    except Exception as e:
        print(f"  [ERROR] Qdrant 연결 실패: {e}")
        print("  Phase B/C 건너뜀")
        return 1

    search_results = []
    stats = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0, "DEFER": 0}
    category_stats = {}

    print(f"\n{'─' * 60}")

    for cq in cqs:
        cq_id = cq["cq_id"]
        category = cq["category"]
        query = cq["query"]
        match_mode = cq.get("match_mode", "contains_any")
        filters = cq.get("filters", {})

        # strategy/total/token 검증은 Qdrant 불필요 → 파싱 데이터 기반
        if match_mode in ("strategy_check", "total_check", "max_token_check", "min_token_check"):
            eval_result = evaluate_cq(cq, [], chunks_data, client)
        elif match_mode == "metadata_check":
            eval_result = evaluate_cq(cq, [], chunks_data, client)
        elif match_mode == "skip":
            eval_result = evaluate_cq(cq, [], chunks_data, client)
        elif match_mode == "criteria_gold":
            eval_result = evaluate_criteria_gold(client, cq)
        else:
            # Qdrant 시맨틱 검색 실행
            results = client.search(query=query, filters=filters)
            eval_result = evaluate_cq(cq, results, chunks_data, client)

        status = eval_result["status"]
        stats[status] = stats.get(status, 0) + 1

        if category not in category_stats:
            category_stats[category] = {}
        category_stats[category][status] = category_stats[category].get(status, 0) + 1

        # 출력
        marker = {"PASS": "PASS", "FAIL": "FAIL", "WARN": "WARN",
                   "SKIP": "SKIP", "DEFER": "DEFR"}.get(status, "????")
        top_score = eval_result.get("top_score", eval_result.get("actual", "-"))
        desc = cq.get("description", "")[:45]
        print(f"  [{marker}] {cq_id:6s}: {str(top_score):>6s} | {desc}")

        search_results.append({
            "cq_id": cq_id,
            "category": category,
            "query": query,
            "match_mode": match_mode,
            "filters": filters,
            "evaluation": eval_result,
        })

    # Phase B 요약
    total = len(cqs)
    pass_count = stats.get("PASS", 0)
    warn_count = stats.get("WARN", 0)
    fail_count = stats.get("FAIL", 0)
    skip_count = stats.get("SKIP", 0)
    defer_count = stats.get("DEFER", 0)
    effective = total - skip_count - defer_count

    print(f"\n{'=' * 60}")
    # 주의: WARN 은 기준을 넘지 못한 판정이므로 통과 수에 넣지 않는다. 분자는 PASS 만 센다.
    print(f"  Phase B Summary: {pass_count}/{effective} PASS "
          f"(WARN: {warn_count}, FAIL: {fail_count}, "
          f"SKIP: {skip_count}, DEFER: {defer_count})")
    print("\n  카테고리별:")
    for cat, st in sorted(category_stats.items()):
        parts = [f"{k}:{v}" for k, v in sorted(st.items())]
        print(f"    {cat}: {', '.join(parts)}")

    # =========================
    # Phase C: KG 연계 검증
    # =========================
    kg_results = []
    if not config.skip_kg and chunks_data:
        kg_results = validate_kg_links(chunks_data, config)
    elif config.skip_kg:
        print("\n  [Phase C] --skip-kg 옵션으로 건너뜀")
    else:
        print("\n  [Phase C] 청크 데이터 없어 건너뜀")

    # 결과 저장
    save_results(config, parsing_result, search_results, kg_results, cqs)
    search_ok = effective > 0 and pass_count == effective
    kg_ok = config.skip_kg or (bool(kg_results) and all(r.get("status") == "PASS" for r in kg_results))
    return 0 if parsing_result.get("status") == "OK" and search_ok and kg_ok else 1


def save_results(config: Config, parsing_result: dict, search_results: list,
                 kg_results: list, cqs: list):
    """검증 결과 JSON 저장."""
    # 통계 집계. totalCQs 는 데이터셋의 검색 CQ 수이므로 판정 수도 검색 결과로만 센다.
    # KG 연결 점검(K-xx)은 데이터셋에 없는 항목이라 kgChecks 에 따로 둔다(섞으면 PASS 가 분모를 넘는다).
    pass_count = sum(1 for r in search_results
                     if r.get("evaluation", r).get("status") == "PASS")
    warn_count = sum(1 for r in search_results
                     if r.get("evaluation", r).get("status") == "WARN")
    fail_count = sum(1 for r in search_results
                     if r.get("evaluation", r).get("status") == "FAIL")
    skip_count = sum(1 for r in search_results
                     if r.get("evaluation", r).get("status") in ("SKIP", "DEFER"))
    kg_checks = {"total": len(kg_results)}
    for r in kg_results:
        st = r.get("status") or "UNKNOWN"
        kg_checks[st] = kg_checks.get(st, 0) + 1

    output = {
        "metadata": {
            "validationDate": datetime.now().isoformat(),
            "collection": config.collection_name,
            "totalCQs": len(cqs),
            "passCount": pass_count,
            "warnCount": warn_count,
            "failCount": fail_count,
            "skipCount": skip_count,
            "notTestableCount": sum(1 for r in search_results
                                    if r.get("evaluation", r).get("skip_reason") == "not_testable"),
            "kgChecks": kg_checks,
        },
        "parsingValidation": parsing_result,
        "searchResults": search_results,
        "kgResults": kg_results,
    }

    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(config.output_path, output)

    print(f"\n  결과 저장: {config.output_path}")
    print(f"{'=' * 60}")


def main():
    parser = argparse.ArgumentParser(description="Phase-8 CR Vector DB 검증 (RAN2)")
    parser.add_argument("--collection", default="ran2_cr_chunks",
                        help="Qdrant 컬렉션 이름 (기본: ran2_cr_chunks)")
    parser.add_argument("--skip-kg", action="store_true",
                        help="Phase C KG 연계 검증 건너뜀")

    args = parser.parse_args()
    config = Config(
        collection_name=args.collection,
        skip_kg=args.skip_kg,
    )
    return run_validation(config)


if __name__ == "__main__":
    sys.exit(main())
