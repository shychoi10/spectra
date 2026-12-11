#!/usr/bin/env python3
"""
Phase-6 Vector DB 검색 검증 스크립트
Spec: docs/tsg/RAN/formal/RAN5/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md §4

CQ 데이터셋의 검색 쿼리를 실행하고 결과를 검증합니다.

Reads: logs/tsg/RAN/formal/RAN5/phase-6/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN5/phase-6/cq_search_results.json

사용법:
    python 04_validate_search.py [--collection ran5_tdoc_chunks] [--wg RAN5]
"""

import json
import sys
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny

# 프로젝트 루트
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.atomic_io import write_json_atomic
from common.embedding_registry import (  # noqa: E402
    embed_local,
    encoder_for,
    local_encoder_for,
)

# .env 파일 로드
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_WG = "RAN5"


def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg


# =============================================================================
# 설정
# =============================================================================

@dataclass
class Config:
    """설정"""
    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran5_tdoc_chunks"

    # 임베딩 — 모델을 여기 적지 않는다. 컬렉션이 어느 벡터 공간에 사는지는
    # embedding_registry 가 선언하고, 질의는 반드시 그 공간에서 만들어져야 한다.
    # (다른 공간의 벡터로 검색하면 차원이 맞는 한 Qdrant 는 거절하지 않고
    #  뜻 없는 이웃을 돌려준다.)

    # 검색
    top_k: int = 10

    def __post_init__(self):
        self.encoder = encoder_for(self.collection_name)

    @property
    def embedding_model(self) -> str:
        return self.encoder.model

    # 경로
    cq_dataset_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-6" / "cq_test_dataset.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-6" / "cq_search_results.json"


# =============================================================================
# 검색 클라이언트
# =============================================================================

class SearchClient:
    """Qdrant 검색 클라이언트"""

    def __init__(self, config: Config):
        self.config = config

        # 질의는 컬렉션이 사는 공간에서 만들어야 한다. 로컬 공간만 허용하므로
        # 선언이 원격을 가리키면 검증을 시작하지 않는다 — 다른 공간의 벡터로
        # 검색하면 차원만 맞으면 Qdrant 가 받아서 뜻 없는 이웃을 돌려준다.
        local_encoder_for(config.collection_name)  # 긴 검증 전에 먼저 깨지게

        # Qdrant 클라이언트
        self.qdrant = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port
        )

    def embed_query(self, query: str) -> list[float]:
        """쿼리 임베딩 생성 — 컬렉션이 선언한 공간에서 만든다."""
        return embed_local(self.config.encoder, [query], batch_size=1, input_kind="query")[0]

    def search(
        self,
        query: str,
        top_k: int = None,
        source_filter: list[str] = None,
        doc_type_filter: str = None,
        release_filter: str = None,
        agenda_item_filter: str = None,
        meeting_id_filter: str = None
    ) -> list[dict]:
        """시맨틱 검색"""
        if top_k is None:
            top_k = self.config.top_k

        # 쿼리 임베딩
        query_vector = self.embed_query(query)

        # 필터 구성
        filter_conditions = []

        if source_filter:
            filter_conditions.append(
                FieldCondition(
                    key="source",
                    match=MatchAny(any=source_filter)
                )
            )

        if doc_type_filter:
            filter_conditions.append(
                FieldCondition(
                    key="type",
                    match=MatchValue(value=doc_type_filter)
                )
            )

        if release_filter:
            filter_conditions.append(
                FieldCondition(
                    key="release",
                    match=MatchValue(value=release_filter)
                )
            )

        if agenda_item_filter:
            filter_conditions.append(
                FieldCondition(
                    key="agendaItem",
                    match=MatchValue(value=agenda_item_filter)
                )
            )

        if meeting_id_filter:
            filter_conditions.append(
                FieldCondition(
                    key="meetingId",
                    match=MatchValue(value=meeting_id_filter)
                )
            )

        query_filter = Filter(must=filter_conditions) if filter_conditions else None

        # 검색 실행
        results = self.qdrant.query_points(
            collection_name=self.config.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=top_k,
            with_payload=True
        )

        # 결과 포맷팅
        formatted = []
        for hit in results.points:
            payload = hit.payload
            formatted.append({
                "score": round(hit.score, 4),
                "tdocNumber": payload.get("tdocNumber", ""),
                "meetingId": payload.get("meetingId", ""),
                "type": payload.get("type", ""),
                "sectionTitle": payload.get("sectionTitle", ""),
                "source": payload.get("source", []),
                "release": payload.get("release", ""),
                "agendaItem": payload.get("agendaItem", ""),
                "content_preview": (payload.get("content", "") or "")[:300]
            })

        return formatted


# =============================================================================
# 검증 로직
# =============================================================================

def load_cq_dataset(path: Path) -> tuple[dict, list[dict]]:
    """CQ 데이터셋 로드"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["metadata"], data["questions"]


def evaluate_result(cq: dict, search_results: list[dict]) -> dict:
    """
    검색 결과 평가 (recall_threshold 지원)

    Returns:
        {
            "status": "PASS" | "PARTIAL" | "FAIL" | "UNVERIFIED_LABELS",
            "found_tdocs": [...],
            "missing_tdocs": [...],
            "recall_at_k": float | None,
            "top_score": float,
            "cq_type": str,
            "recall_threshold": int
        }
    """
    expected_tdocs = cq.get("expected_tdocs", [])
    cq_type = cq.get("cq_type", "topic_search")
    recall_threshold = cq.get("recall_threshold", 10)

    found_tdocs = [r["tdocNumber"] for r in search_results]
    unique_found = list(dict.fromkeys(found_tdocs))  # 중복 제거, 순서 유지

    # 예상 Tdoc 중 찾은 것
    hits = [t for t in expected_tdocs if t in unique_found]
    missing = [t for t in expected_tdocs if t not in unique_found]

    # 검토 대상으로 표시한 과거 라벨은 검색 결과를 보존하며 품질 판정을 보류한다.
    if cq.get("label_review_required"):
        return {"status": "UNVERIFIED_LABELS", "found_tdocs": unique_found[:recall_threshold],
                "missing_tdocs": missing, "recall_at_k": None,
                "top_score": search_results[0]["score"] if search_results else 0.0,
                "cq_type": cq_type, "recall_threshold": recall_threshold,
                "label_review_required": True,
                "evaluation_scope": cq.get("evaluation_scope", "candidate-conditioned historical regression")}

    # Recall@K 계산
    if expected_tdocs:
        recall = len(hits) / len(expected_tdocs)
    else:
        recall = (1.0 if not search_results else 0.0) if cq.get("expect_empty") else None

    # 최고 점수
    top_score = search_results[0]["score"] if search_results else 0.0

    # 상태 결정 (cq_type에 따른 평가)
    if not expected_tdocs:
        status = ("PASS" if not search_results else "FAIL") if cq.get("expect_empty") else "UNVERIFIED_LABELS"
    elif recall >= 1.0:
        status = "PASS"
    elif recall > 0:
        # PARTIAL도 PASS로 처리 (expected_tdocs 중 하나라도 찾으면)
        if cq_type in ("topic_search", "comparison"):
            status = "PASS"  # 주제/비교 검색은 하나만 찾아도 PASS
        else:
            status = "PARTIAL"
    else:
        status = "FAIL"

    return {
        "status": status,
        "found_tdocs": unique_found[:recall_threshold],
        "missing_tdocs": missing,
        "recall_at_k": round(recall, 2) if recall is not None else None,
        "top_score": top_score,
        "cq_type": cq_type,
        "recall_threshold": recall_threshold
    }


def run_validation(config: Config) -> dict:
    """전체 검증 실행"""
    print("=" * 70)
    print("Phase-6 Vector DB 검색 검증")
    print("=" * 70)

    # CQ 데이터셋 로드
    metadata, questions = load_cq_dataset(config.cq_dataset_path)
    print(f"\n📋 CQ 데이터셋: {len(questions)}개 (v{metadata.get('version', '1.0')})")
    if not questions:
        # 0개를 검사한 결과는 통과가 아니다. 이전 결과 파일도 덮어쓰지 않는다.
        print("❌ CQ 데이터셋에 질문이 없음 — 검사 0건")
        return None

    # 검색 클라이언트 초기화
    try:
        client = SearchClient(config)
        print(f"✅ Qdrant 연결 성공 ({config.qdrant_host}:{config.qdrant_port})")
    except Exception as e:
        print(f"❌ Qdrant 연결 실패: {e}")
        return None

    try:
        # 검증 실행
        results = []
        category_stats = {}
        pass_count = 0
        partial_count = 0
        fail_count = 0
        unverified_count = 0

        print("\n" + "-" * 70)

        for i, cq in enumerate(questions, 1):
            cq_id = cq["id"]
            category = cq["category"]
            question = cq["question"]
            search_query = cq["search_query"]
            filters = cq.get("filters", {})

            # 필터 파싱
            source_filter = filters.get("source")
            doc_type_filter = filters.get("type")
            release_filter = filters.get("release")
            agenda_item_filter = filters.get("agendaItem")
            meeting_id_filter = filters.get("meetingId")

            # recall_threshold 지원
            recall_threshold = cq.get("recall_threshold", 10)

            try:
                # 검색 실행 (recall_threshold 사용)
                search_results = client.search(
                    query=search_query,
                    top_k=recall_threshold,
                    source_filter=source_filter,
                    doc_type_filter=doc_type_filter,
                    release_filter=release_filter,
                    agenda_item_filter=agenda_item_filter,
                    meeting_id_filter=meeting_id_filter
                )

                # 평가
                evaluation = evaluate_result(cq, search_results)
                status = evaluation["status"]

                if status == "PASS":
                    pass_count += 1
                    marker = "✅ PASS"
                elif status == "PARTIAL":
                    partial_count += 1
                    marker = "🟡 PARTIAL"
                elif status == "UNVERIFIED_LABELS":
                    unverified_count += 1
                    marker = "⏸ UNVERIFIED_LABELS"
                else:
                    fail_count += 1
                    marker = "❌ FAIL"

                results.append({
                    "id": cq_id,
                    "category": category,
                    "question": question,
                    "search_query": search_query,
                    "filters": filters,
                    "expected_tdocs": cq.get("expected_tdocs", []),
                    **evaluation,
                    "search_results": search_results[:5],  # 상위 5개만 저장
                })

                recall_text = "N/A" if evaluation["recall_at_k"] is None else f"{evaluation['recall_at_k']:.2f}"
                print(f"  [{i:2d}/{len(questions)}] {cq_id} {marker:12s} "
                      f"Recall={recall_text} "
                      f"Top={evaluation['top_score']:.3f}")

            except Exception as e:
                # 아래 카테고리 통계가 이 질문의 판정을 읽으므로 여기서 정한다(정하지 않으면 앞 질문의 판정이 다시 쓰인다).
                status = "ERROR"
                fail_count += 1
                results.append({
                    "id": cq_id,
                    "category": category,
                    "question": question,
                    "search_query": search_query,
                    "filters": filters,
                    "expected_tdocs": cq.get("expected_tdocs", []),
                    "status": "ERROR",
                    "error": str(e),
                    "found_tdocs": [],
                    "missing_tdocs": cq.get("expected_tdocs", []),
                    "recall_at_k": 0.0,
                    "top_score": 0.0,
                    "search_results": [],
                })
                print(f"  [{i:2d}/{len(questions)}] {cq_id} ❌ ERROR   {str(e)[:50]}")

            # 카테고리별 통계
            if category not in category_stats:
                category_stats[category] = {"pass": 0, "partial": 0, "fail": 0, "error": 0}
            status_key = status.lower() if status != "ERROR" else "error"
            category_stats[category][status_key] = category_stats[category].get(status_key, 0) + 1

        # 결과 저장
        output = {
            "metadata": {
                **metadata,
                "validation_date": datetime.now().isoformat(),
                "qdrant_host": config.qdrant_host,
                "collection": config.collection_name,
            },
            "summary": {
                "total": len(questions),
                "pass": pass_count,
                "partial": partial_count,
                "fail": fail_count,
                "unverified_labels": unverified_count,
                "pass_rate": round(pass_count / len(questions) * 100, 1) if questions else 0,
                "success_rate": round((pass_count + partial_count) / len(questions) * 100, 1) if questions else 0,
            },
            "category_summary": category_stats,
            "results": results,
        }

        config.output_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(config.output_path, output)

        # 요약 출력
        print("\n" + "=" * 70)
        print("검증 결과 요약")
        print("=" * 70)
        print(f"\n총 테스트: {len(questions)}개")
        print(f"  ✅ PASS:    {pass_count} ({pass_count/len(questions)*100:.1f}%)")
        print(f"  🟡 PARTIAL: {partial_count} ({partial_count/len(questions)*100:.1f}%)")
        print(f"  ❌ FAIL:    {fail_count} ({fail_count/len(questions)*100:.1f}%)")
        print(f"  ⏸ UNVERIFIED_LABELS: {unverified_count}")
        print(f"\n성공률 (PASS+PARTIAL): {(pass_count + partial_count)/len(questions)*100:.1f}%")

        print("\n카테고리별 결과:")
        for cat, stats in sorted(category_stats.items()):
            total = sum(stats.values())
            p = stats.get("pass", 0)
            print(f"  {cat:30s}: {p}/{total} PASS ({p/total*100:.0f}%)")

        print(f"\n📁 결과 저장: {config.output_path}")
        print("=" * 70)

        return output
    finally:
        client.qdrant.close()


# =============================================================================
# CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Phase-6 Vector DB 검색 검증")
    parser.add_argument(
        "--collection",
        default=None,
        help="Qdrant 컬렉션 이름"
    )
    parser.add_argument(
        "--host",
        default="localhost",
        help="Qdrant 호스트"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=6333,
        help="Qdrant 포트"
    )
    parser.add_argument(
        "--wg",
        type=str,
        default=DEFAULT_WG,
        help=f"Working Group (기본: {DEFAULT_WG})"
    )

    args = parser.parse_args()

    wg = args.wg
    config = Config(
        collection_name=args.collection or f"{wg.lower()}_tdoc_chunks",
        qdrant_host=args.host,
        qdrant_port=args.port,
        cq_dataset_path=PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / wg / "phase-6" / "cq_test_dataset.json",
        output_path=PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / wg / "phase-6" / "cq_search_results.json",
    )

    result = run_validation(config)
    if result is None:
        sys.exit(1)

    # FAIL이 있으면 exit code 1
    if result["summary"]["fail"] > 0 or result["summary"].get("unverified_labels", 0) > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
