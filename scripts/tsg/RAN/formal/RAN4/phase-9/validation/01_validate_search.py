#!/usr/bin/env python3
"""
Phase-9 Step-3: TR Section Vector DB 검색 검증

Spec: docs/tsg/RAN/formal/RAN4/phase-9/design-spec/tdoc_vectordb_specs(TR).md §4

RAN4 CQ 데이터셋 (v2.1, 5 CQs, 1 카테고리: 기술키워드검색)
- RAN4-TR-CQ-001~005: prefix match mode (recall ≥ 0.5 strict)
- 이전 RAN3 docstring "27 CQs, 6 카테고리"는 sed 복사 잔재 (정정 완료)

Reads: logs/tsg/RAN/formal/RAN4/phase-9/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN4/phase-9/cq_search_results.json

사용법:
    python3 01_validate_search.py [--collection ran4_tr_sections]
"""

import json
import math
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.embedding_registry import embed_local, local_encoder_for  # noqa: E402
from common.atomic_io import write_json_atomic


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran4_tr_sections"  # Spec Step-3 상세 §3.5 · 이름은 step2_qdrant_loading.md
    top_k: int = 10
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-9" / "cq_test_dataset.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-9" / "cq_search_results.json"
    use_rerank: bool = False
    rerank_retrieve_k: int = 500


class SearchClient:
    """Qdrant 검색 클라이언트 (Phase-7 패턴 + Phase-9 필터 확장)"""

    def __init__(self, config: Config):
        self.config = config
        # 질의 벡터도 대상 컬렉션에 선언된 인코더로 만든다.
        # 차원이 같아도 서로 다른 인코더의 벡터는 검색 의미가 다를 수 있다.
        self.encoder = local_encoder_for(config.collection_name)
        self.qdrant = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port
        )

    def embed_query(self, query: str) -> list[float]:
        """컬렉션에 선언된 로컬 인코더로 질의를 임베딩한다.

        입력 한도에 따른 절단은 embed_local이 인코더 토크나이저로 처리한다.
        다른 토크나이저로 사전 절단하면 인코더의 실제 입력 한도와 다를 수 있다.
        """
        return embed_local(self.encoder, [query], batch_size=1, input_kind="query")[0]

    def search(self, query: str, top_k: int = None,
               filters: dict = None) -> list[dict]:
        """Phase-9 확장 검색: trNumber, release, status, isAnnex, level 필터 지원"""
        if top_k is None:
            top_k = self.config.top_k

        query_vector = self.embed_query(query)

        # 필터 구성 (Phase-9 확장)
        conditions = []
        if filters:
            if "trNumber" in filters:
                conditions.append(
                    FieldCondition(key="trNumber",
                                   match=MatchValue(value=filters["trNumber"]))
                )
            if "release" in filters:
                conditions.append(
                    FieldCondition(key="release",
                                   match=MatchValue(value=filters["release"]))
                )
            if "status" in filters:
                conditions.append(
                    FieldCondition(key="status",
                                   match=MatchValue(value=filters["status"]))
                )
            if "isAnnex" in filters:
                conditions.append(
                    FieldCondition(key="isAnnex",
                                   match=MatchValue(value=filters["isAnnex"]))
                )
            if "level" in filters:
                conditions.append(
                    FieldCondition(key="level",
                                   match=MatchValue(value=filters["level"]))
                )

        # 기본 검색 계약 = releaseAware 가산 포인트 제외 (latest 본문만; release-pinned
        # 조회는 specReleases 필터 별도 경로). tr-release-aware-plan.md §"retrieval 계약".
        # must_not은 필드 부재 포인트를 통과시키므로 release-aware 미적재 컬렉션에도 안전.
        must_not = [FieldCondition(key="releaseAware", match=MatchValue(value=True))]
        query_filter = Filter(must=conditions or None, must_not=must_not)

        # Reranker 사용 시 더 많은 후보 retrieve, 아니면 top_k만
        retrieve_k = max(self.config.rerank_retrieve_k, top_k) if self.config.use_rerank else top_k
        results = self.qdrant.query_points(
            collection_name=self.config.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=retrieve_k,
            with_payload=True
        )

        # Reranker 적용
        candidates = []
        for hit in results.points:
            p = hit.payload or {}
            c = dict(p)
            c["bi_score"] = round(hit.score, 4)
            candidates.append(c)

        if self.config.use_rerank and candidates:
            from llm_quality.reranker_module import Reranker
            rr = Reranker.shared()
            candidates = rr.rerank(query, candidates, top_k=top_k, mode="rerank_only")
        else:
            candidates = candidates[:top_k]

        formatted = []
        for c in candidates:
            formatted.append({
                "score": round(c.get("rerank_score", c.get("bi_score", 0)), 4),
                "bi_score": c.get("bi_score", 0),
                "rerank_score": round(c.get("rerank_score", 0), 4) if "rerank_score" in c else None,
                "trSectionId": c.get("trSectionId", ""),
                "trNumber": c.get("trNumber", ""),
                "sectionNumber": c.get("sectionNumber", ""),
                "sectionTitle": c.get("sectionTitle", ""),
                "level": c.get("level", 0),
                "release": c.get("release", ""),
                "status": c.get("status", ""),
                "isAnnex": c.get("isAnnex", False),
                "chunkId": c.get("chunkId", ""),
                "chunkIndex": c.get("chunkIndex", 0),
                "totalChunks": c.get("totalChunks", 0),
                "sourceFile": c.get("sourceFile", ""),
                "text_preview": (c.get("text", "") or "")[:200],
            })

        return formatted


def evaluate_cq(cq: dict, results: list[dict]) -> dict:
    """CQ 결과 평가 (Phase-9 확장: filter_check, trSectionId 기반)"""
    for index, row in enumerate(results):
        score = row.get("score") if isinstance(row, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Result {index}: score must be finite")
    match_mode = cq.get("match_mode", "prefix")
    expected = cq.get("expected_sections", [])
    recall_at = cq.get("recall_at", 10)
    filters = cq.get("filters", {})

    found_ids = [r["trSectionId"] for r in results[:recall_at]]
    top_score = results[0]["score"] if results else 0.0

    # filter_check: 모든 결과가 필터 조건을 만족하는지
    if match_mode == "filter_check":
        all_match = bool(filters) and bool(results)
        violations = []
        if not filters:
            violations.append("filter_check requires non-empty filters")
        if not results:
            violations.append("filter_check requires at least one result")
        for r in results:
            for key, val in filters.items():
                actual = r.get(key)
                if actual != val:
                    all_match = False
                    violations.append(f"{r['trSectionId']}: {key}={actual} (expected {val})")
        return {
            "status": "PASS" if all_match else "FAIL",
            "filters": filters,
            "total_results": len(results),
            "all_match": all_match,
            "violations": violations[:3],
            "top_score": top_score,
        }

    # noise_check: 존재하지 않는 키워드 또는 일반적 키워드
    if match_mode == "noise_check":
        max_score = cq.get("max_score", 0.3)
        if max_score:
            status = "PASS" if top_score < max_score else "WARN"
        else:
            status = "UNVERIFIED_LABELS"
        return {
            "status": status,
            "top_score": top_score,
            "max_score": max_score,
            "total_results": len(results),
            "note": "noise level check",
        }

    # none: 검색 불필요 (KG 무결성 등)
    if match_mode == "none":
        return {
            "status": "SKIP",
            "note": "no search needed for this CQ type",
        }

    # prefix: expected의 trSectionId가 found의 prefix인지
    if match_mode == "prefix":
        hits = []
        for exp in expected:
            for found in found_ids:
                if found == exp or found.startswith(exp + ".") or found.startswith(exp + "-"):
                    hits.append(found)
                    break
        recall = len(hits) / len(expected) if expected else 0.0
        status = ("PASS" if recall >= 0.5 else "FAIL") if expected else "UNVERIFIED_LABELS"
        return {
            "status": status,
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    # exact_any: expected 중 하나라도 found에 있으면 PASS
    if match_mode == "exact_any":
        hits = [e for e in expected if e in found_ids]
        recall = len(hits) / len(expected) if expected else 0.0
        status = ("PASS" if hits else "FAIL") if expected else "UNVERIFIED_LABELS"
        return {
            "status": status,
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    return {"status": "UNKNOWN", "top_score": top_score}


def run_validation(config: Config):
    """전체 검증 실행"""
    print("=" * 60)
    print("Phase-9 TR Section Vector DB Search Validation")
    print("=" * 60)

    # CQ 로드
    with open(config.cq_path, 'r', encoding='utf-8') as f:
        dataset = json.load(f)
    questions = dataset["questions"]
    if not questions:
        print("  [ERROR] CQ 데이터셋이 비어 있습니다.")
        return 1
    print(f"\n  CQ 데이터셋: {len(questions)}개")

    # DEFER CQ 분리
    active_cqs = [q for q in questions if not q.get("defer", False)]
    defer_cqs = [q for q in questions if q.get("defer", False)]
    print(f"  Phase 1 (즉시 실행): {len(active_cqs)}개")
    print(f"  DEFER (KG/CrossDB/LLM): {len(defer_cqs)}개")

    # 클라이언트 초기화
    try:
        client = SearchClient(config)
        print(f"  Qdrant 연결 OK ({config.qdrant_host}:{config.qdrant_port})")
    except Exception as e:
        print(f"  [ERROR] {e}")
        return 1

    try:
        # 검증 실행 (Phase 1만)
        results = []
        stats = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
        category_stats = {}

        print(f"\n{'─' * 60}")
        print("  Phase 1: 기본 시맨틱 검색 (KG 불필요)")
        print(f"{'─' * 60}")

        for cq in active_cqs:
            cq_id = cq["id"]
            category = cq["category"]
            query = cq["search_query"]
            filters = cq.get("filters", {})
            recall_at = cq.get("recall_at", 10)

            # 검색 실행
            search_results = client.search(
                query=query,
                top_k=recall_at,
                filters=filters if filters else None,
            )

            # 평가
            eval_result = evaluate_cq(cq, search_results)
            status = eval_result["status"]

            # 통계 업데이트
            stats[status] = stats.get(status, 0) + 1
            if category not in category_stats:
                category_stats[category] = {"PASS": 0, "FAIL": 0, "WARN": 0}
            category_stats[category][status] = category_stats[category].get(status, 0) + 1

            # 결과 출력
            top_score = eval_result.get("top_score", 0)
            print(f"  [{status}] {cq_id}: score={top_score:.3f} "
                  f"| {cq.get('question', '')[:45]}")

            results.append({
                "cq_id": cq_id,
                "category": category,
                "question": cq.get("question", ""),
                "search_query": query,
                "filters": filters,
                "search_results": search_results[:5],
                "evaluation": eval_result,
            })

        # DEFER CQ 기록
        for cq in defer_cqs:
            results.append({
                "cq_id": cq["id"],
                "category": cq["category"],
                "question": cq.get("question", ""),
                "search_query": cq.get("search_query", ""),
                "filters": cq.get("filters", {}),
                "search_results": [],
                "evaluation": {
                    "status": "DEFER",
                    "reason": cq.get("defer_reason", "infrastructure dependency"),
                },
            })

        # 요약 출력
        active_total = len(active_cqs)
        pass_count = stats.get("PASS", 0)
        fail_count = stats.get("FAIL", 0)
        warn_count = stats.get("WARN", 0)

        print(f"\n{'=' * 60}")
        print("  Summary (Phase 1 only):")
        print(f"    Active CQs: {active_total}")
        print(f"    PASS: {pass_count} | FAIL: {fail_count} | WARN: {warn_count}")
        print(f"    Pass rate: {pass_count*100//active_total}%"
              if active_total else "    No active CQs")
        print(f"    DEFER: {len(defer_cqs)}")
        print("\n  Category breakdown:")
        for cat, st in sorted(category_stats.items()):
            p = st.get("PASS", 0)
            f = st.get("FAIL", 0)
            w = st.get("WARN", 0)
            total_cat = p + f + w
            print(f"    {cat}: {p}/{total_cat} PASS"
                  + (f" ({w} WARN)" if w else "")
                  + (f" ({f} FAIL)" if f else ""))

        # 결과 저장
        output = {
            "metadata": {
                "validationDate": datetime.now().isoformat(),
                "collection": config.collection_name,
                "totalCQs": len(questions),
                "activeCQs": active_total,
                "deferCQs": len(defer_cqs),
                "passCount": pass_count,
                "failCount": fail_count,
                "unknownCount": stats.get("UNKNOWN", 0),
                "warnCount": warn_count,
                "passRate": round(pass_count / active_total * 100, 1) if active_total else 0,
            },
            "categoryStats": category_stats,
            "results": results,
        }

        config.output_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(config.output_path, output)

        print(f"\n  Results saved: {config.output_path}")
        print(f"{'=' * 60}")
        # bootstrap gate는 보고서의 실패를 종료 코드로 받는다.
        return 0 if active_total > 0 and pass_count == active_total else 1

    finally:
        client.qdrant.close()


def main():
    parser = argparse.ArgumentParser(description="Phase-9 검색 검증")
    parser.add_argument("--collection", default="ran4_tr_sections")
    args = parser.parse_args()

    config = Config(collection_name=args.collection)
    return run_validation(config)


if __name__ == "__main__":
    sys.exit(main())
