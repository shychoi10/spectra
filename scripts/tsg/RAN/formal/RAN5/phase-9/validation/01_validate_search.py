#!/usr/bin/env python3
"""
Phase-9 Step-3: TR VectorDB Validation (RAN5).

3-Phase 검증:
  A. 파싱/적재 정합 — 청크 수, trNumber 분포, 메타 완전성
  B. 시맨틱 검색 — CQ query → Qdrant 검색 → expected sectionId 매칭
  C. KG 연계 — trNumber → Neo4j TechnicalReport 정합 + IMPACTS_SPEC 교차

사용법: python3 01_validate_search.py [--skip-kg]
"""

import json
import math
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass


PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.embedding_registry import embed_local, local_encoder_for  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# 저장소 루트 .env의 자격증명을 common.credentials로 읽는다.
# 개별 스크립트에 자격증명 기본값을 중복 저장하지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402


@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran5_tr_sections"
    top_k: int = 10
    neo4j_port: int = axis.bolt_port("RAN5")
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-9" / "cq_test_dataset.json"
    chunks_root: Path = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "RAN5"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-9" / "cq_search_results.json"
    skip_kg: bool = False
    use_rerank: bool = False
    rerank_retrieve_k: int = 500


class SearchClient:
    def __init__(self, config):
        self.config = config
        # 질의 벡터도 대상 컬렉션에 선언된 인코더로 만든다.
        # 차원이 같아도 서로 다른 인코더의 벡터는 검색 의미가 다를 수 있다.
        self.encoder = local_encoder_for(config.collection_name)
        from qdrant_client import QdrantClient

        self.qdrant = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)

    def embed_query(self, query):
        """컬렉션에 선언된 로컬 인코더로 질의를 임베딩한다.

        입력 한도에 따른 절단은 embed_local이 인코더 토크나이저로 처리한다.
        다른 토크나이저로 사전 절단하면 인코더의 실제 입력 한도와 다를 수 있다.
        """
        return embed_local(self.encoder, [query], batch_size=1, input_kind="query")[0]

    def search(self, query, filter_field=None, filter_value=None, top_k=None):
        from qdrant_client.http.models import Filter, FieldCondition, MatchValue
        if top_k is None:
            top_k = self.config.top_k
        vec = self.embed_query(query)
        # 기본 검색 계약 = releaseAware 가산 포인트 제외 (latest 본문만; release-pinned
        # 조회는 specReleases 필터 별도 경로). docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 4 의 retrieval 항목.
        must = None
        if filter_field and filter_value:
            must = [FieldCondition(key=filter_field, match=MatchValue(value=filter_value))]
        query_filter = Filter(
            must=must,
            must_not=[FieldCondition(key="releaseAware", match=MatchValue(value=True))],
        )

        # Reranker 사용 시 더 많은 후보 retrieve, 아니면 top_k만
        retrieve_k = max(self.config.rerank_retrieve_k, top_k) if self.config.use_rerank else top_k
        r = self.qdrant.query_points(
            collection_name=self.config.collection_name,
            query=vec, query_filter=query_filter,
            limit=retrieve_k, with_payload=True,
        )

        # Reranker 적용
        candidates = []
        for hit in r.points:
            p = hit.payload or {}
            c = dict(p)
            # CQ의 cosine 임계값은 표시용 반올림 전 점수에 적용한다.
            c["bi_score"] = hit.score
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
                "chunkId": c.get("chunkId", ""),
                "sectionId": c.get("sectionId", ""),
                "trNumber": c.get("trNumber", ""),
                "sectionTitle": c.get("sectionTitle", ""),
                "level": c.get("level", 0),
                "tokenCount": c.get("tokenCount", 0),
                "text_preview": (c.get("text", "") or "")[:150],
            })
        return formatted

    def get_count(self):
        return self.qdrant.get_collection(self.config.collection_name).points_count


# =============================================================================
# Phase A
# =============================================================================

def read_chunks(path: Path) -> list[dict]:
    """chunks.json이 목록이면 그대로, 객체이면 chunks 필드 값을 반환한다.

    phase-11 갱신(tr_vdb.py)은 최상위 목록을 저장하므로 두 형식을 처리한다.
    이외의 형식은 ValueError를 발생시킨다. chunks 필드 값의 자료형은 여기서 검사하지 않는다.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "chunks" in data:
        return data["chunks"]
    raise ValueError(
        f"chunks.json 형식 오류 — {path}: 최상위 목록 또는 'chunks' 필드가 있는 객체가 필요합니다"
    )


def validate_parsing(config):
    print("\n" + "=" * 60)
    print("Phase A: Parsing Validation")
    print("=" * 60)

    all_chunks = []
    per_tr = {}
    for tr_dir in sorted(config.chunks_root.iterdir()):
        if tr_dir.is_dir():
            p = tr_dir / "chunks.json"
            if p.exists():
                tr_chunks = read_chunks(p)
                per_tr[tr_dir.name] = len(tr_chunks)
                all_chunks.extend(tr_chunks)

    print(f"\n  총 청크: {len(all_chunks)}")
    for tr, n in sorted(per_tr.items()):
        print(f"    {tr}: {n}")

    # 메타 완전성
    missing = {"trNumber": 0, "sectionId": 0, "trTitle": 0, "trVersion": 0, "text": 0}
    for c in all_chunks:
        for f in missing:
            if not c.get(f):
                missing[f] += 1
    print("  메타 누락:")
    for f, n in missing.items():
        status = "OK" if n == 0 else f"WARN ({n})"
        print(f"    {f}: {status}")

    if not all_chunks:
        raise ValueError("검증할 파싱 청크가 없습니다")
    token_counts = [c.get("tokenCount", 0) for c in all_chunks]
    print(f"  토큰: min={min(token_counts)}, max={max(token_counts)}, avg={sum(token_counts)//len(token_counts)}")

    return {
        "status": "OK" if not any(missing.values()) else "FAIL", "total_chunks": len(all_chunks),
        "per_tr": per_tr, "missing_fields": missing,
    }


# =============================================================================
# Phase B
# =============================================================================

def evaluate_cq(cq, results):
    """Cosine 하한을 충족한 결과의 절 ID로 기존 recall을 판정한다.

    rerank_score는 cross-encoder 점수이므로 min_score와 비교하지 않는다.
    재정렬 이전 형식의 score-only 결과는 cosine 점수로 읽는다.
    """
    min_score = cq.get("min_score")
    if "min_score" in cq and (
        isinstance(min_score, bool) or not isinstance(min_score, (int, float))
        or not math.isfinite(min_score) or not -1 <= min_score <= 1
    ):
        raise ValueError("min_score must be a finite cosine similarity between -1 and 1")
    minimum_rows = cq.get("expected_min_rows", 1)
    if isinstance(minimum_rows, bool) or not isinstance(minimum_rows, int) or minimum_rows < 1:
        raise ValueError("expected_min_rows must be a positive integer")

    qualified = []
    for index, hit in enumerate(results):
        score = hit.get("score") if isinstance(hit, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Search result {index}: score must be a finite number")
        if min_score is not None:
            if "bi_score" in hit:
                cosine = hit["bi_score"]
            elif hit.get("rerank_score") is None:
                cosine = score
            else:
                raise ValueError(f"Search result {index}: min_score requires a cosine bi_score")
            if isinstance(cosine, bool) or not isinstance(cosine, (int, float)) or not math.isfinite(cosine):
                raise ValueError(f"Search result {index}: bi_score must be a finite number")
            if cosine < min_score:
                continue
        qualified.append(hit)
    expected = cq.get("expected_section_ids", [])
    found = [r["sectionId"] for r in results]
    qualified_ids = {r["sectionId"] for r in qualified}
    top_score = results[0]["score"] if results else 0.0
    if not expected:
        return {"status": "UNVERIFIED_LABELS", "top_score": top_score}
    hits = [e for e in expected if e in qualified_ids]
    recall = len(hits) / len(expected)
    passed = recall >= 0.5 and len(qualified) >= minimum_rows
    status = "PASS" if passed else ("PARTIAL" if recall > 0 else "FAIL")
    return {
        "status": status, "expected": expected, "found": found[:5],
        "hits": hits, "recall": round(recall, 2), "top_score": top_score,
        "min_score": min_score, "score_field": "bi_score" if min_score is not None else "score",
        "qualified_rows": len(qualified), "expected_min_rows": minimum_rows,
    }


def phase_b(config):
    print("\n" + "=" * 60)
    print("Phase B: Semantic Search")
    print("=" * 60)

    with open(config.cq_path) as f:
        cqs = json.load(f)["questions"]
    if not cqs:
        raise ValueError("검증할 CQ가 없습니다")

    for cq in cqs:
        filters = cq.get("filter", {})
        if not isinstance(filters, dict) or len(filters) > 1:
            raise ValueError("CQ filter는 조건이 최대 한 개인 객체여야 합니다")

    client = SearchClient(config)
    print(f"  Qdrant 포인트: {client.get_count()}")

    results = []
    stats = {"PASS": 0, "FAIL": 0, "PARTIAL": 0}

    for cq in cqs:
        flt = cq.get("filter", {})
        filter_field = None
        filter_value = None
        if flt:
            filter_field, filter_value = list(flt.items())[0]
        qdrant_results = client.search(
            cq["query"], filter_field=filter_field, filter_value=filter_value,
        )
        ev = evaluate_cq(cq, qdrant_results)
        stats[ev["status"]] = stats.get(ev["status"], 0) + 1
        desc = cq.get("description", "")[:45]
        print(f"  [{ev['status']:7s}] {cq['cq_id']}: {ev['top_score']} | {desc}")
        results.append({
            "cq_id": cq["cq_id"], "query": cq["query"],
            "filter": flt, "evaluation": ev,
        })

    print(f"\n  Phase B: {stats.get('PASS',0)}/{len(cqs)} PASS, "
          f"{stats.get('PARTIAL',0)} PARTIAL, {stats.get('FAIL',0)} FAIL")
    return results, stats


# =============================================================================
# Phase C
# =============================================================================

def phase_c(config, chunks):
    print("\n" + "=" * 60)
    print("Phase C: KG Link Validation")
    print("=" * 60)

    results = []
    try:
        from neo4j import GraphDatabase
        if config.neo4j_port != axis.bolt_port("RAN5"):
            raise ValueError("Neo4j 포트가 RAN5 레지스트리와 다릅니다. axis와 인프라 설정을 함께 확인하세요.")
        with GraphDatabase.driver(
            axis.bolt_uri("RAN5"),
            auth=credentials.neo4j_auth(),
        ) as driver, driver.session(default_access_mode="READ") as session:
            # K-1: trNumber → TechnicalReport
            trs = set(c["trNumber"] for c in chunks if c.get("trNumber"))
            r = session.execute_read(lambda tx: list(tx.run(
                "UNWIND $trs AS t "
                "OPTIONAL MATCH (tr:TechnicalReport {trNumber: t}) "
                "RETURN t, tr IS NOT NULL AS found", trs=list(trs),
            )))
            found = sum(1 for rec in r if rec["found"])
            k1 = "PASS" if found == len(trs) else "WARN"
            print(f"  [K-1] trNumber → TechnicalReport: {found}/{len(trs)} ({k1})")
            results.append({"cq_id": "K-01", "status": k1, "found": found, "total": len(trs)})

            # K-2: IMPACTS_SPEC 교차 — TR이 영향 주는 Spec 확인
            r = session.execute_read(lambda tx: list(tx.run(
                "MATCH (tr:TechnicalReport)-[:HAS_TR_IMPACT]->(i:TRImpact {evidenceStatus:'source_verified'})-[:IMPACTS_SPEC]->(s:Spec) "
                "RETURN tr.trNumber AS tr, count(DISTINCT s) AS specs"
            )))
            impact_map = {rec["tr"]: rec["specs"] for rec in r}
            print("  [K-2] HAS_TR_IMPACT → IMPACTS_SPEC 연결 (TR별):")
            for tr, n in sorted(impact_map.items()):
                print(f"         {tr}: {n}개 Spec 영향")
            k2 = "PASS" if impact_map else "WARN"
            results.append({"cq_id": "K-02", "status": k2, "impact_map": impact_map})

    except Exception as e:
        print(f"  [WARN] Neo4j 연결 실패: {e}")
        results.append({"cq_id": "K-01", "status": "SKIP", "reason": str(e)})

    return results


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-kg", action="store_true")
    args = parser.parse_args()
    config = Config(skip_kg=args.skip_kg)

    print("=" * 60)
    print("Phase-9 TR VectorDB Validation (RAN5)")
    print("=" * 60)

    parsing = validate_parsing(config)

    search_results, b_stats = phase_b(config)

    chunks = []
    for tr_dir in sorted(config.chunks_root.iterdir()):
        if tr_dir.is_dir():
            p = tr_dir / "chunks.json"
            if p.exists():
                chunks.extend(read_chunks(p))

    kg_results = []
    if not config.skip_kg:
        kg_results = phase_c(config, chunks)

    output = {
        "metadata": {
            "validationDate": datetime.now().isoformat(),
            "collection": config.collection_name,
            "phase_b_stats": b_stats,
        },
        "parsingValidation": parsing,
        "searchResults": search_results,
        "kgResults": kg_results,
    }
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(config.output_path, json.dumps(output, ensure_ascii=False, indent=2))
    print(f"\n  결과 저장: {config.output_path}")
    search_ok = bool(search_results) and all(r["evaluation"].get("status") == "PASS" for r in search_results)
    kg_ok = config.skip_kg or (bool(kg_results) and all(r.get("status") == "PASS" for r in kg_results))
    return 0 if parsing.get("status") == "OK" and search_ok and kg_ok else 1


if __name__ == "__main__":
    sys.exit(main())
