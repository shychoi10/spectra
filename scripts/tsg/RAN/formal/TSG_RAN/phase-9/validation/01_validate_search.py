#!/usr/bin/env python3
"""01_validate_search.py — TSG_RAN tsgran_tr_sections CQ 기반 시맨틱 검색 검증(recall 채점 + 무결성 선검사).

설계된 CQ 데이터셋(logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json — expected_sections는 절 TITLE
구조에서 도출, §0.5 순환논증 회피)으로 의미검색 recall을 채점하고, 동시에 포인트 수(= 파싱 산출 청크 수)·
모든 포인트의 필수 payload 필드를 선검사한다. RAN2 phase-9 검증기와 동일 평가 계약
(prefix/exact_any/filter_check/noise_check/none). TSG_RAN은 reranker 미사용 → 해당 경로 제거.

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-9/README.md (검색 검증 절차)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport / Section
Cycle: TSG_RAN TR ingestion — probe 검증기를 CQ recall 측정기로 확장(설계 CQ 데이터셋 신설).
배경: 6번째 동급 타깃의 파싱 청크가 설계 CQ에 대해 recall>=0.5로 retrievable + payload 정합 확인.
LLM 호출: 합성·판정 0건. 쿼리 임베딩만 만들고, 새로 만드는 임베딩은 로컬 전용이다
      (CLAUDE.md §1.2 — 외부 임베딩 API 사용 금지). 어느 인코더로 임베딩할지는
      scripts/common/common/embedding_registry.py에 등록된 컬렉션별 인코더 설정을 따른다.

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/01_validate_search.py

Output: logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_search_results.json
Exit: 0 = 무결성 통과 + 관측된 active CQ 존재 + FAIL/UNKNOWN/SKIP 0건; 그 외 1.
"""
from __future__ import annotations

__version__ = "2.0.0"

import sys
import json
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.embedding_registry import embed_local, local_encoder_for  # noqa: E402


# 무결성 선검사: 모든 포인트 payload에 존재해야 할 필수 필드.
REQUIRED_PAYLOAD_FIELDS = [
    "chunkId", "trSectionId", "trNumber", "sectionNumber", "sectionTitle",
    "level", "release", "status", "isAnnex", "sourceFile",
    "chunkIndex", "totalChunks", "text", "tokenCount",
]


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "tsgran_tr_sections"
    top_k: int = 10
    # 기대 포인트 수는 파싱 산출물의 청크 수다. 상수로 저장하면 재파싱 후 실제 청크 수와 달라질 수 있다.
    parsed_dir: Path = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "TSG_RAN"
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-9" / "cq_test_dataset.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-9" / "cq_search_results.json"


def _validated_filters(filters: dict | None) -> dict:
    """지원하는 payload 필드와 scalar 타입을 확인한 뒤 검색에 적용한다."""
    if filters is None:
        return {}
    if not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    types = {"trNumber": str, "release": str, "status": str,
             "isAnnex": bool, "level": int}
    for key, value in filters.items():
        expected = types.get(key)
        if expected is None:
            raise ValueError(f"unsupported filter field: {key}")
        if type(value) is not expected:
            raise ValueError(f"unsupported filter value for {key}: {value!r}")
        if expected is str and not value.strip():
            raise ValueError(f"empty filter value for {key}")
        if key == "level" and value < 0:
            raise ValueError("level filter must be nonnegative")
    return filters


class SearchClient:
    """Qdrant 검색 클라이언트 (Phase-9 TR Section 패턴, reranker 미사용)."""

    def __init__(self, config: Config):
        self.config = config
        # 질의 벡터도 대상 컬렉션에 선언된 인코더로 만든다.
        # 차원이 같아도 서로 다른 인코더의 벡터는 검색 의미가 다를 수 있다.
        self.encoder = local_encoder_for(config.collection_name)
        self.qdrant = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)

    def embed_query(self, query: str) -> list[float]:
        """컬렉션에 선언된 로컬 인코더로 질의를 임베딩한다.

        입력 한도에 따른 절단은 embed_local이 인코더 토크나이저로 처리한다.
        다른 토크나이저로 사전 절단하면 인코더의 실제 입력 한도와 다를 수 있다.
        """
        return embed_local(self.encoder, [query], batch_size=1, input_kind="query")[0]

    def search(self, query: str, top_k: int | None = None,
               filters: dict | None = None) -> list[dict]:
        """trNumber/release/status/isAnnex/level 필터 지원 시맨틱 검색."""
        filters = _validated_filters(filters)
        if top_k is None:
            top_k = self.config.top_k
        query_vector = self.embed_query(query)

        conditions = []
        if filters:
            for key in ("trNumber", "release", "status", "isAnnex", "level"):
                if key in filters:
                    conditions.append(
                        FieldCondition(key=key, match=MatchValue(value=filters[key]))
                    )

        # 기본 검색 계약: releaseAware 가산 포인트 제외(latest 본문만). must_not은 해당 필드
        # 부재 포인트를 통과시키므로 release-aware 미적재 컬렉션(tsgran_tr_sections)에도 안전.
        must_not = [FieldCondition(key="releaseAware", match=MatchValue(value=True))]
        query_filter = Filter(must=conditions or None, must_not=must_not)

        results = self.qdrant.query_points(
            collection_name=self.config.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=top_k,
            with_payload=True,
        )

        formatted = []
        for hit in results.points:
            c = hit.payload or {}
            formatted.append({
                "score": round(hit.score, 4),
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
    """CQ 결과 평가 (RAN2 phase-9와 동일 계약)."""
    match_mode = cq.get("match_mode", "prefix")
    expected = cq.get("expected_sections", [])
    recall_at = cq.get("recall_at", 10)
    filters = cq.get("filters", {})

    found_ids = [r["trSectionId"] for r in results[:recall_at]]
    top_score = results[0]["score"] if results else 0.0

    # filter_check: 모든 결과가 필터 조건을 만족하는지
    if match_mode == "filter_check":
        violations = []
        try:
            filters = _validated_filters(filters)
        except ValueError as exc:
            violations.append(str(exc))
            filters = {}
        if not filters:
            violations.append("filter_check requires at least one supported filter")
        if not results:
            violations.append("filter_check requires at least one result")
        for r in results:
            for key, val in filters.items():
                if r.get(key) != val:
                    violations.append(f"{r['trSectionId']}: {key}={r.get(key)} (expected {val})")
        all_match = not violations
        return {
            "status": "PASS" if all_match and results else "FAIL",
            "filters": filters,
            "total_results": len(results),
            "all_match": all_match,
            "violations": violations[:3],
            "top_score": top_score,
        }

    # noise_check: 노이즈/엣지 케이스 (낮은 score 기대). 결과가 없으면 잡음도 없다.
    # max_score 0 은 「결과가 없어야 한다」는 뜻이다(데이터셋 E-2 의 success_criteria).
    # 0 을 「한도 없음」으로 읽으면 결과가 몇 건이 오든 PASS 가 되어 검사가 틀릴 수 없다.
    if match_mode == "noise_check":
        max_score = cq.get("max_score", 0.3)
        if not results:
            status = "PASS"
        else:
            status = "PASS" if top_score < max_score else "WARN"
        return {
            "status": status,
            "top_score": top_score,
            "max_score": max_score,
            "total_results": len(results),
            "note": "noise level check",
        }

    # none: 검색 불필요 (DEFER 류)
    if match_mode == "none":
        return {"status": "SKIP", "note": "no search needed for this CQ type"}

    # prefix: 같은 절 ID 또는 '.'·'-'로 구분된 하위 ID의 회수율이 0.5 이상이면 PASS.
    if match_mode == "prefix":
        hits = []
        for exp in expected:
            for found in found_ids:
                if found == exp or found.startswith(exp + ".") or found.startswith(exp + "-"):
                    hits.append(found)
                    break
        recall = len(hits) / len(expected) if expected else 0.0
        return {
            "status": "PASS" if expected and hits and recall >= 0.5 else "FAIL",
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    # exact_any: expected 중 하나라도 found에 정확히 있으면 PASS
    if match_mode == "exact_any":
        hits = [e for e in expected if e in found_ids]
        recall = len(hits) / len(expected) if expected else 1.0
        return {
            "status": "PASS" if hits else "FAIL",
            "expected": expected,
            "found_sections": found_ids[:5],
            "hits": hits,
            "recall": round(recall, 2),
            "top_score": top_score,
        }

    return {"status": "UNKNOWN", "top_score": top_score}


def count_parsed_chunks(parsed_dir: Path) -> int:
    """파싱 산출물(*/chunks.json)의 청크 수. VDB 가 맞춰야 할 포인트 수의 출처."""
    total = 0
    for f in sorted(parsed_dir.glob("*/chunks.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        if not (isinstance(data, dict) and "chunks" in data):
            raise ValueError(f"chunks.json 형식 오류 — {f}: 'chunks' 필드가 있는 객체가 필요하다")
        total += len(data["chunks"])
    return total


def integrity_gate(client: SearchClient, config: Config) -> dict:
    """무결성 선검사: 포인트 수 == 파싱 산출 청크 수 + 모든 포인트에 필수 payload 필드 present."""
    info = client.qdrant.get_collection(config.collection_name)
    points_count = info.points_count
    expected_points = count_parsed_chunks(config.parsed_dir)
    count_ok = expected_points > 0 and points_count == expected_points

    missing_by_field: dict[str, int] = {}
    scanned = 0
    offset = None
    while True:
        points, offset = client.qdrant.scroll(
            collection_name=config.collection_name, limit=256, offset=offset,
            with_payload=True, with_vectors=False,
        )
        for p in points:
            scanned += 1
            keys = set((p.payload or {}).keys())
            for f in REQUIRED_PAYLOAD_FIELDS:
                if f not in keys:
                    missing_by_field[f] = missing_by_field.get(f, 0) + 1
        if offset is None:
            break

    gate = {
        "pointsCount": points_count,
        "expectedPoints": expected_points,
        "countMatch": count_ok,
        "scannedPoints": scanned,
        "missingPayloadFields": missing_by_field,
        "pass": count_ok and scanned == points_count and not missing_by_field,
    }
    mark = "PASS" if gate["pass"] else "REVIEW"
    print(f"\n  [무결성] 포인트 {points_count}/{expected_points} "
          f"countMatch={count_ok} 훑은 포인트 {scanned} "
          f"missingFields={missing_by_field or '없음'} → {mark}")
    return gate


def run_validation(config: Config) -> int:
    print("=" * 60)
    print("Phase-9 TSG_RAN TR Section CQ 기반 검색 검증")
    print("=" * 60)

    with open(config.cq_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)
    questions = dataset["questions"]
    active_cqs = [q for q in questions if not q.get("defer", False)]
    defer_cqs = [q for q in questions if q.get("defer", False)]
    print(f"\n  CQ 데이터셋: {len(questions)}개 "
          f"(active {len(active_cqs)} / DEFER {len(defer_cqs)})")

    try:
        client = SearchClient(config)
        print(f"  Qdrant 연결 OK ({config.qdrant_host}:{config.qdrant_port})")
    except Exception as e:
        print(f"  [ERROR] {e}")
        sys.exit(1)

    gate = integrity_gate(client, config)

    results = []
    stats = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
    category_stats: dict[str, dict] = {}

    print(f"\n{'─' * 60}")
    print("  CQ 시맨틱 검색 (active)")
    print(f"{'─' * 60}")

    for cq in active_cqs:
        cq_id = cq["id"]
        category = cq["category"]
        query = cq["search_query"]
        filters = cq.get("filters", {})
        recall_at = cq.get("recall_at", 10)

        if not query.strip():
            # 검색을 보내지 않았으므로 관측한 것이 없다. PASS 로 세면 검증하지 않은 것이 통과로 잡힌다.
            eval_result = {
                "status": "SKIP",
                "top_score": 0.0,
                "total_results": 0,
                "note": "empty query → skip embedding",
            }
            search_results = []
        else:
            try:
                search_results = client.search(
                    query=query, top_k=recall_at,
                    filters=filters,
                )
                eval_result = evaluate_cq(cq, search_results)
            except Exception as e:
                eval_result = {"status": "FAIL", "error": str(e), "top_score": 0.0}
                search_results = []

        status = eval_result["status"]
        stats[status] = stats.get(status, 0) + 1
        cs = category_stats.setdefault(category, {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0})
        cs[status] = cs.get(status, 0) + 1

        top_score = eval_result.get("top_score", 0)
        print(f"  [{status}] {cq_id}: score={top_score:.3f} | {cq.get('question', '')[:42]}")

        results.append({
            "cq_id": cq_id,
            "category": category,
            "question": cq.get("question", ""),
            "search_query": query,
            "filters": filters,
            "search_results": search_results[:5],
            "evaluation": eval_result,
        })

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
                "reason": cq.get("defer_reason", "not applicable to TSG_RAN"),
            },
        })

    active_total = len(active_cqs)
    pass_count = stats.get("PASS", 0)
    fail_count = stats.get("FAIL", 0)
    warn_count = stats.get("WARN", 0)
    skip_count = stats.get("SKIP", 0)

    print(f"\n{'=' * 60}")
    print("  Summary (active CQs):")
    print(f"    Active: {active_total} | PASS {pass_count} | FAIL {fail_count} "
          f"| WARN {warn_count} | SKIP {skip_count}")
    if active_total:
        print(f"    Pass rate: {round(pass_count / active_total * 100, 1)}%")
    print(f"    DEFER: {len(defer_cqs)}")
    print("\n  Category breakdown:")
    for cat, st in sorted(category_stats.items()):
        p, fl, w = st.get("PASS", 0), st.get("FAIL", 0), st.get("WARN", 0)
        tot = p + fl + w + st.get("SKIP", 0)
        extra = (f" ({w} WARN)" if w else "") + (f" ({fl} FAIL)" if fl else "")
        print(f"    {cat}: {p}/{tot} PASS{extra}")

    unknown_count = stats.get("UNKNOWN", 0)
    observed = pass_count + fail_count + warn_count + unknown_count
    success = (gate.get("pass") is True and active_total > 0 and observed > 0
               and fail_count == 0 and unknown_count == 0 and skip_count == 0)
    overall_status = "PASS" if success else (
        "NOT_TESTABLE" if active_total == 0 or observed == 0 else "FAIL")
    output = {
        "metadata": {
            "validationDate": datetime.now().isoformat(),
            "collection": config.collection_name,
            "integrityGate": gate,
            "totalCQs": len(questions),
            "activeCQs": active_total,
            "deferCQs": len(defer_cqs),
            "passCount": pass_count,
            "failCount": fail_count,
            "warnCount": warn_count,
            "skipCount": skip_count,
            "unknownCount": unknown_count,
            "overallStatus": overall_status,
            "passRate": round(pass_count / active_total * 100, 1) if active_total else 0,
        },
        "categoryStats": category_stats,
        "results": results,
    }
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config.output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n  Results saved: {config.output_path}")
    print("=" * 60)
    # 결과 JSON은 그대로 보존하고 bootstrap의 종료 코드 gate에 판정을 전달한다.
    return 0 if success else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase-9 TSG_RAN CQ 검색 검증")
    parser.add_argument("--collection", default="tsgran_tr_sections")
    args = parser.parse_args()
    return run_validation(Config(collection_name=args.collection))


if __name__ == "__main__":
    sys.exit(main())
