#!/usr/bin/env python3
"""
Phase-9 Step-3: TR Section Vector DB 검색 검증

Spec: docs/tsg/RAN/formal/RAN1/phase-9/design-spec/tdoc_vectordb_specs(TR).md §4

데이터셋의 CQ 43개를 모두 실행한다(defer 표시가 붙은 CQ 는 없다). 묶음별 수:
- 시나리오 1 ~ 7: 6 · 4 · 3 · 2 · 2 · 3 · 4개
- F: 메타데이터 필터링 4개, E: 엣지 케이스 6개, LLM: 5개
- K: KG 무결성 4개 (match_mode none, Neo4j 로 판정)

Reads: logs/tsg/RAN/formal/RAN1/phase-9/cq_test_dataset.json
Writes: logs/tsg/RAN/formal/RAN1/phase-9/cq_search_results.json

사용법:
    python3 01_validate_search.py [--collection ran1_tr_sections]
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

# 자격증명은 공통 credentials 모듈에서 저장소 루트의 `.env`를 읽어 가져온다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran1_tr_sections"  # Spec §3.8 (컬렉션명 = RAN1 phase-11 [P11-V04])
    top_k: int = 10
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-9" / "cq_test_dataset.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-9" / "cq_search_results.json"
    use_rerank: bool = False
    rerank_retrieve_k: int = 500


class SearchClient:
    """Qdrant 검색 클라이언트 (Phase-7 패턴 + Phase-9 필터 확장)"""

    def __init__(self, config: Config):
        self.config = config
        # 컬렉션에 등록된 인코더를 사용해 질의와 저장 벡터의 임베딩 공간을 맞춘다.
        self.encoder = local_encoder_for(config.collection_name)
        self.qdrant = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port
        )

    def embed_query(self, query: str) -> list[float]:
        """등록된 로컬 인코더와 해당 토크나이저의 길이 제한으로 질의를 임베딩한다."""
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


def _evaluate_kg_link(cq_id: str, config, search_client) -> dict:
    """KG link 검증: Neo4j ↔ Qdrant 대조."""
    try:
        from neo4j import GraphDatabase
        qdrant = search_client.qdrant
        with GraphDatabase.driver(axis.bolt_uri("RAN1"),
                                  auth=credentials.neo4j_auth()) as driver:
            with driver.session(default_access_mode="READ") as session:
                def read(query, **params):
                    return session.execute_read(lambda tx: list(tx.run(query, **params)))

                if cq_id == "TR-CQ-K-1":
                    # 모든 chunk trNumber → Neo4j TechnicalReport 존재
                    all_trs = set()
                    total_chunks = 0
                    missing_tr_chunks = 0
                    offset = None
                    while True:
                        pts, offset = qdrant.scroll(
                            config.collection_name, limit=100, offset=offset,
                            with_payload=True, with_vectors=False)
                        for p in pts:
                            total_chunks += 1
                            tr = (p.payload or {}).get("trNumber", "")
                            if tr:
                                all_trs.add(tr)
                            else:
                                missing_tr_chunks += 1
                        if offset is None:
                            break
                    found = 0
                    for tr in all_trs:
                        r = read(
                            "MATCH (t:TechnicalReport {trNumber: $n}) RETURN count(t) AS c",
                            n=tr)
                        if r[0]["c"] > 0:
                            found += 1
                    return {
                        "status": "PASS" if total_chunks > 0 and missing_tr_chunks == 0 and found == len(all_trs) else "WARN",
                        "top_score": 0,
                        "found": found, "total": len(all_trs),
                        "total_chunks": total_chunks, "missing_tr_chunks": missing_tr_chunks,
                    }

                elif cq_id == "TR-CQ-K-4":
                    # 실내용 있는 TR (trVersion != "0.0.0") → Qdrant 청크 존재
                    # 0.0.0은 Study Item placeholder (TR 본문 미작성), Vector DB 적재 대상 외
                    r = read("""
                        MATCH (t:TechnicalReport)
                        WHERE t.trVersion IS NOT NULL AND t.trVersion <> '0.0.0'
                        RETURN t.trNumber AS tn
                    """)
                    neo4j_trs = [rec["tn"] for rec in r]
                    found = 0
                    missing = []
                    for tr in neo4j_trs:
                        cnt = qdrant.count(config.collection_name, count_filter=Filter(
                            must=[FieldCondition(key="trNumber", match=MatchValue(value=tr))]))
                        if cnt.count > 0:
                            found += 1
                        else:
                            missing.append(tr)
                    return {
                        "status": "PASS" if neo4j_trs and found == len(neo4j_trs) else "WARN",
                        "top_score": 0,
                        "found": found, "total": len(neo4j_trs),
                        "missing": missing,
                        "note": "Excludes Study Item placeholders (trVersion=0.0.0)",
                    }

                elif cq_id in ("TR-CQ-K-2", "TR-CQ-K-3"):
                    # K-2: release 일치 (TR-[:TARGET_RELEASE]-(Release) → releaseName)
                    # K-3: status 일치 (TR.trStatus)
                    field = "release" if cq_id == "TR-CQ-K-2" else "status"
                    if field == "release":
                        r = read("""
                            MATCH (t:TechnicalReport)-[:TARGET_RELEASE]->(rel:Release)
                            RETURN t.trNumber AS tn, rel.releaseName AS val
                        """)
                    else:
                        r = read("""
                            MATCH (t:TechnicalReport)
                            RETURN t.trNumber AS tn, t.trStatus AS val
                        """)
                    expected = {}
                    for rec in r:
                        if rec["tn"] and rec["val"]:
                            expected.setdefault(rec["tn"], set()).add(rec["val"])
                    matched = 0
                    total = 0
                    offset = None
                    while True:
                        pts, offset = qdrant.scroll(
                            config.collection_name, limit=100, offset=offset,
                            scroll_filter=Filter(must_not=[FieldCondition(
                                key="releaseAware", match=MatchValue(value=True))]),
                            with_payload=True, with_vectors=False)
                        for point in pts:
                            payload = point.payload or {}
                            tr_num = payload.get("trNumber", "")
                            value = payload.get(field)
                            if value and value in expected.get(tr_num, set()):
                                matched += 1
                            total += 1
                        if offset is None:
                            break
                    return {
                        "status": "PASS" if total > 0 and matched == total else "WARN",
                        "top_score": 0,
                        "matched": matched, "total": total,
                        "field": field,
                    }

    except Exception as e:
        return {"status": "WARN", "top_score": 0, "error": str(e)}


def evaluate_cq(cq: dict, results: list[dict]) -> dict:
    """CQ 결과 평가 (Phase-9 확장: filter_check, trSectionId 기반)"""
    for index, hit in enumerate(results):
        score = hit.get("score") if isinstance(hit, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Search result {index}: score must be a finite number")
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
    print(f"  Active CQ: {len(active_cqs)}개")
    print(f"  DEFER (KG/CrossDB/LLM): {len(defer_cqs)}개")

    # 클라이언트 초기화
    try:
        client = SearchClient(config)
        print(f"  Qdrant 연결 OK ({config.qdrant_host}:{config.qdrant_port})")
    except Exception as e:
        print(f"  [ERROR] {e}")
        return 1

    try:
        # 활성 CQ의 검색·KG 연결 검증
        results = []
        stats = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
        category_stats = {}

        print(f"\n{'─' * 60}")
        print("  활성 CQ: 시맨틱 검색·KG 연결 검증")
        print(f"{'─' * 60}")

        for cq in active_cqs:
            cq_id = cq["id"]
            category = cq["category"]
            query = cq["search_query"]
            filters = cq.get("filters", {})
            recall_at = cq.get("recall_at", 10)

            # match_mode가 none인 경우: kg_link는 Neo4j 검증, DEFER는 건너뛰기
            match_mode = cq.get("match_mode", "prefix")
            if match_mode == "none":
                success_criteria = cq.get("success_criteria", "")
                if success_criteria == "DEFER":
                    eval_result = {"status": "SKIP", "top_score": 0, "reason": "DEFER: " + cq.get("note", "")}
                elif category == "kg_link":
                    eval_result = _evaluate_kg_link(cq_id, config, client)
                else:
                    eval_result = {"status": "DEFER", "top_score": 0, "reason": "unknown none-mode CQ"}
                status = eval_result["status"]
                stats[status] = stats.get(status, 0) + 1
                if category not in category_stats:
                    category_stats[category] = {"PASS": 0, "FAIL": 0, "WARN": 0}
                category_stats[category][status] = category_stats[category].get(status, 0) + 1
                print(f"  [{status}] {cq_id}: score=0.000 "
                      f"| {cq.get('question', '')[:45]}")
                results.append({
                    "cq_id": cq_id, "category": category,
                    "question": cq.get("question", ""),
                    "search_query": query, "filters": filters,
                    "search_results": [],
                    "evaluation": eval_result,
                })
                continue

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
        print("  Summary (Active CQs):")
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

    finally:
        active_error = sys.exc_info()[0] is not None
        try:
            client.qdrant.close()
        except BaseException:
            if not active_error:
                raise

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
    write_text_atomic(config.output_path, json.dumps(output, ensure_ascii=False, indent=2))

    print(f"\n  Results saved: {config.output_path}")
    print(f"{'=' * 60}")
    # bootstrap gate는 보고서의 실패를 종료 코드로 받는다.
    return 0 if active_total > 0 and pass_count == active_total else 1


def main():
    parser = argparse.ArgumentParser(description="Phase-9 검색 검증")
    parser.add_argument("--collection", default="ran1_tr_sections")
    args = parser.parse_args()

    config = Config(collection_name=args.collection)
    return run_validation(config)


if __name__ == "__main__":
    sys.exit(main())
