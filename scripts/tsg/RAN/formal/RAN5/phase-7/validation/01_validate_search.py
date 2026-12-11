#!/usr/bin/env python3
"""
Phase-7 Step-3: TS Section Vector DB 검색 검증 (RAN5).

Spec: docs/tsg/RAN/formal/RAN5/phase-7/design-spec/tdoc_vectordb_specs(TS).md §4

Reads: logs/tsg/RAN/formal/RAN5/phase-7/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN5/phase-7/cq_search_results.json

사용법:
    python3 01_validate_search.py
"""

import json
import math
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.atomic_io import write_json_atomic  # noqa: E402
from common.embedding_registry import embed_local, local_encoder_for  # noqa: E402
from common.search_evidence import candidate_limit, select_body_evidence  # noqa: E402


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran5_ts_sections"
    top_k: int = 10
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-7" / "cq_test_dataset.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-7" / "cq_search_results.json"
    use_rerank: bool = False
    rerank_retrieve_k: int = 500


class SearchClient:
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
               spec_filter: str = None, level_filter: int = None) -> list[dict]:
        if top_k is None:
            top_k = self.config.top_k

        window = candidate_limit(top_k)
        query_vector = self.embed_query(query)

        conditions = []
        if spec_filter:
            conditions.append(
                FieldCondition(key="specNumber", match=MatchValue(value=spec_filter))
            )
        if level_filter is not None:
            conditions.append(
                FieldCondition(key="level", match=MatchValue(value=level_filter))
            )

        # 기본 검색 계약 = releaseAware 가산 포인트 제외 (latest 본문만; release-pinned
        # 조회는 specReleases 필터 별도 경로). docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 4 의 retrieval 항목.
        # must_not은 필드 부재 포인트를 통과시키므로 release-aware 미적재 컬렉션에도 안전.
        must_not = [FieldCondition(key="releaseAware", match=MatchValue(value=True))]
        query_filter = Filter(must=conditions or None, must_not=must_not)

        # 참조 문장을 걸러낼 후보를 확보하고, reranker가 있으면 그 후보 수도 함께 반영한다.
        retrieve_k = max(self.config.rerank_retrieve_k, window) if self.config.use_rerank else window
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

        candidates = select_body_evidence(candidates, text_keys=("content", "text", "asn1"))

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
                "sectionId": c.get("sectionId", ""),
                "specNumber": c.get("specNumber", ""),
                "sectionNumber": c.get("sectionNumber", ""),
                "sectionTitle": c.get("sectionTitle", ""),
                "level": c.get("level", 0),
                "chunkId": c.get("chunkId", ""),
                "chunkIndex": c.get("chunkIndex", 0),
                "totalChunks": c.get("totalChunks", 0),
                "text_preview": (c.get("content") or c.get("text", "") or "")[:200],
                "evidence_kind": c["evidence_kind"],
                "reference_targets": c["reference_targets"],
            })

        return formatted


def evaluate_cq(cq: dict, results: list[dict]) -> dict:
    for index, hit in enumerate(results):
        score = hit.get("score") if isinstance(hit, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Search result {index}: score must be a finite number")
    match_mode = cq.get("match_mode", "exact_any")
    expected = cq.get("expected_sections", [])
    recall_at = cq.get("recall_at", 10)

    found_ids = [r["sectionId"] for r in results[:recall_at]]
    top_score = results[0]["score"] if results else 0.0

    # 필터 정확성 테스트
    if match_mode == "filter_check":
        field = cq.get("expected_filter_field", "")
        value = cq.get("expected_filter_value", "")
        all_match = all(r.get(field, "") == value for r in results) if results else False
        return {
            "status": "PASS" if all_match else "FAIL",
            "filter_field": field,
            "filter_value": value,
            "total_results": len(results),
            "all_match": all_match,
            "top_score": top_score,
        }

    # 엣지 케이스: 존재하지 않는 키워드
    if match_mode == "none":
        max_score = cq.get("max_score", 0.3)
        status = "PASS" if top_score < max_score else "FAIL"
        return {
            "status": status,
            "top_score": top_score,
            "max_score": max_score,
        }

    # 노이즈 체크
    if match_mode == "noise_check":
        return {
            "status": "UNVERIFIED_LABELS",
            "top_score": top_score,
            "total_results": len(results),
            "note": "noise level check - manual review",
        }

    if match_mode in ("prefix", "exact_any") and not expected:
        return {"status": "UNVERIFIED_LABELS", "top_score": top_score,
                "note": "expected_sections를 지정한 뒤 판정합니다"}

    # prefix 매칭
    if match_mode == "prefix":
        hits = []
        for exp in expected:
            for found in found_ids:
                if found == exp or found.startswith(exp + ".") or found.startswith(exp + "-"):
                    hits.append(found)
                    break
        recall = len(hits) / len(expected) if expected else 1.0
        status = "PASS" if recall >= 0.5 else "FAIL"
        return {
            "status": status,
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    # exact_any
    if match_mode == "exact_any":
        hits = [e for e in expected if e in found_ids]
        recall = len(hits) / len(expected) if expected else 1.0
        status = "PASS" if hits else "FAIL"
        return {
            "status": status,
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    return {"status": "UNKNOWN", "top_score": top_score}


def run_validation(config: Config) -> int:
    print("=" * 60)
    print("Phase-7 TS Section Vector DB Search Validation (RAN5)")
    print("=" * 60)

    with open(config.cq_path, 'r', encoding='utf-8') as f:
        dataset = json.load(f)
    questions = dataset["questions"]
    print(f"\n  CQ 데이터셋: {len(questions)}개")
    if not questions:
        print("  [ERROR] CQ 데이터셋이 비어 있습니다.")
        return 1

    try:
        client = SearchClient(config)
        print(f"  Qdrant 클라이언트 준비 ({config.qdrant_host}:{config.qdrant_port})")
    except Exception as e:
        print(f"  [ERROR] {e}")
        return 1

    results = []
    stats = {"PASS": 0, "FAIL": 0, "UNKNOWN": 0}
    category_stats = {}

    print(f"\n{'─' * 60}")

    for cq in questions:
        cq_id = cq["id"]
        category = cq["category"]
        query = cq["search_query"]
        filters = cq.get("filters", {})
        recall_at = cq.get("recall_at", 10)

        search_results = client.search(
            query=query,
            top_k=recall_at,
            spec_filter=filters.get("specNumber"),
            level_filter=filters.get("level"),
        )

        eval_result = evaluate_cq(cq, search_results)
        status = eval_result["status"]

        stats[status] = stats.get(status, 0) + 1
        if category not in category_stats:
            category_stats[category] = {"PASS": 0, "FAIL": 0}
        category_stats[category][status] = category_stats[category].get(status, 0) + 1

        marker = "PASS" if status == "PASS" else "FAIL"
        top_score = eval_result.get("top_score", 0)
        print(f"  [{marker}] {cq_id}: score={top_score:.3f} "
              f"| {cq.get('question', '')[:50]}")

        results.append({
            "cq_id": cq_id,
            "category": category,
            "question": cq.get("question", ""),
            "search_query": query,
            "filters": filters,
            "search_results": search_results[:5],
            "evaluation": eval_result,
        })

    total = len(questions)
    pass_count = stats.get("PASS", 0)
    fail_count = stats.get("FAIL", 0)

    print(f"\n{'=' * 60}")
    print(f"  Summary: {pass_count}/{total} PASS ({pass_count*100//total}%)")
    print(f"  PASS: {pass_count} | FAIL: {fail_count}")
    print("\n  Category breakdown:")
    for cat, st in sorted(category_stats.items()):
        p = st.get("PASS", 0)
        f = st.get("FAIL", 0)
        print(f"    {cat}: {p}/{p+f} PASS")

    output = {
        "metadata": {
            "validationDate": datetime.now().isoformat(),
            "collection": config.collection_name,
            "totalCQs": total,
            "passCount": pass_count,
            "failCount": fail_count,
            "unknownCount": stats.get("UNKNOWN", 0),
            "passRate": round(pass_count / total * 100, 1) if total else 0,
        },
        "categoryStats": category_stats,
        "results": results,
    }

    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(config.output_path, output)

    print(f"\n  Results saved: {config.output_path}")
    print(f"{'=' * 60}")
    # bootstrap gate는 보고서의 실패를 종료 코드로 받는다.
    return 0 if pass_count == total else 1


def main() -> int:
    config = Config()
    return run_validation(config)


if __name__ == "__main__":
    sys.exit(main())
