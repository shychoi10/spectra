#!/usr/bin/env python3
"""
Phase-8 Step-3: CR Vector DB 검색 검증 (RAN5)

3-Phase 검증:
  Phase A: 파싱 검증 — 청크 수, strategy 분포, 메타데이터 완전성
  Phase B: 시맨틱 검색 검증 — CQ query → Qdrant 검색 → expected 매칭
  Phase C: KG 연계 검증 — tdocNumber/specNumber → Neo4j 매핑 정합

Reads: logs/tsg/RAN/formal/RAN5/phase-8/cq_test_dataset.json, vectordb/parsed/cr/RAN5/ran5_cr_chunks.json
Writes: logs/tsg/RAN/formal/RAN5/phase-8/cq_search_results.json

사용법:
    python3 01_validate_search.py [--skip-kg]
"""

import functools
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

    > 주의: 이 CQ 들의 정답은 데이터셋에 적지 않는다. 옛 정답은 같은 임베딩의 검색 결과나 제목 CONTAINS 몇 건에서
    > 골라 검색 품질을 재지 못했다(`cr_cq_gold` 머리글). 정답은 실행할 때 `cr_cq_gold.build` 가 Neo4j phase-4 CR
    > 메타데이터와 Qdrant 헤더 청크로 다시 만들므로 Neo4j 가 떠 있어야 한다. 기준을 실행마다 한 번만 만든다.
    > 데이터셋의 질의 글이나 필터를 고치면 `cr_cq_gold.CRITERIA` 의 같은 CQ 도 함께 고쳐야 한다(다르면 판정하지
    > 않고 멈춘다).
    """
    coll = client.config.collection_name
    if coll not in _GOLD_CACHE:
        _GOLD_CACHE[coll] = cr_cq_gold.build("RAN5", coll)
    return cr_tdoc_ranking.evaluate_with_gold(client, cq, _GOLD_CACHE[coll])


# 주의: CR 청크 파일은 WG 에 따라 수백 MB 다. json.load 로 통째로 읽으면 본문 글까지 한꺼번에 올라가
# 메모리가 파일 크기의 몇 배가 되고 기계가 멈출 수 있다. 청크를 하나씩 읽고(`iter_chunks`), 검증이
# 쓰지 않는 본문 글(`text` · `content`)은 빼고 글이 있었는지만 `hasText` 로 남긴다(`load_slim_chunks`).
# 본문 글을 읽는 검증을 새로 넣으면 그 검증은 `iter_chunks` 로 한 청크씩 읽어야 한다.
_DEC = json.JSONDecoder()
_TEXT_KEYS = ("text", "content")


def iter_chunks(path: Path):
    """청크 파일의 `chunks` 배열 원소를 하나씩 돌려준다(파일 전체를 메모리에 올리지 않는다)."""
    with open(path, "r", encoding="utf-8") as f:
        buf = ""
        while '"chunks"' not in buf:
            more = f.read(1 << 20)
            if not more:
                return
            buf += more
        buf = buf[buf.index("[", buf.index('"chunks"')) + 1:]
        while True:
            buf = buf.lstrip(" \n\r\t,")
            if buf.startswith("]"):
                return
            try:
                obj, end = _DEC.raw_decode(buf)
            except json.JSONDecodeError:
                more = f.read(1 << 22)
                if not more:
                    raise
                buf += more
                continue
            yield obj
            buf = buf[end:]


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
    collection_name: str = "ran5_cr_chunks"
    top_k: int = 10
    neo4j_port: int = axis.bolt_port("RAN5")
    cq_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-8" / "cq_test_dataset.json"
    chunks_path: Path = PROJECT_ROOT / "vectordb" / "parsed" / "cr" / "RAN5" / "ran5_cr_chunks.json"
    output_path: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-8" / "cq_search_results.json"
    skip_kg: bool = False
    use_rerank: bool = True  # Phase-8 검색 검증의 기본값: 후보 rerank_retrieve_k개의 순위를 cross-encoder 점수로 다시 정한다
    rerank_retrieve_k: int = 500
    search_cache_root: Path | None = None
    search_manifest_path: Path | None = None
    search_manifest_sha256: str | None = None


# =============================================================================
# 검색 클라이언트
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
            content_profile=True)

    def get_collection_count(self) -> int:
        info = self.qdrant.get_collection(self.config.collection_name)
        return info.points_count


# =============================================================================
# Phase A: 파싱 검증
# =============================================================================

def validate_parsing(chunks_path: Path) -> dict:
    """파싱 결과 검증."""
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

    # Unique CR
    unique_tdocs = set(c.get("tdocNumber", "") for c in chunks if c.get("tdocNumber"))
    print(f"  Unique CR: {len(unique_tdocs)}")

    # 메타데이터 완전성
    missing_fields = {"tdocNumber": 0, "specNumber": 0, "content": 0}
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
    }


# =============================================================================
# Phase B: 시맨틱 검색 검증
# =============================================================================

def evaluate_cq(cq: dict, results: list[dict]) -> dict:
    """CQ 결과 평가."""
    for index, hit in enumerate(results):
        score = hit.get("score") if isinstance(hit, dict) else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Search result {index}: score must be a finite number")
    match_mode = cq.get("match_mode", "contains_any")
    top_score = results[0]["score"] if results else 0.0

    if match_mode == "contains_any":
        expected = cq.get("expected_tdocs", [])
        found_tdocs = [r["tdocNumber"] for r in results]

        if not expected:
            return {
                "status": "UNVERIFIED_LABELS",
                "top_score": top_score,
                "found_tdocs": found_tdocs[:5],
            }

        hits = [e for e in expected if e in found_tdocs]
        recall_val = len(hits) / len(expected) if expected else 0
        STRICT_THRESHOLD = 0.5
        if recall_val >= STRICT_THRESHOLD:
            phase_status = "PASS"
        elif recall_val > 0:
            phase_status = "PARTIAL"
        else:
            phase_status = "FAIL"
        return {
            "status": phase_status,
            "expected": expected,
            "found_tdocs": found_tdocs[:5],
            "hits": hits,
            "recall": round(recall_val, 2),
            "top_score": top_score,
        }

    return {"status": "UNKNOWN", "top_score": top_score}


# =============================================================================
# Phase C: KG 연계 검증
# =============================================================================

def validate_kg_links(chunks: list[dict], config: Config) -> list[dict]:
    """KG 연계 검증 — Neo4j 교차 확인."""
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
        ) as driver:
            with driver.session(default_access_mode="READ") as session:
                def read(query, **params):
                    return session.execute_read(lambda tx: list(tx.run(query, **params)))

                # K-1: tdocNumber → Neo4j CR 노드
                tdocs = set(c.get("tdocNumber", "") for c in chunks if c.get("tdocNumber"))
                sample_tdocs = list(tdocs)[:100]
                result = read(
                    "UNWIND $tdocs AS t "
                    "OPTIONAL MATCH (cr:CR {tdocNumber: t}) "
                    "RETURN t, cr IS NOT NULL AS found",
                    tdocs=sample_tdocs,
                )
                found_count = sum(1 for r in result if r["found"])
                total = len(sample_tdocs)
                k1_status = "PASS" if found_count >= total * 0.9 else "WARN"
                print(f"  [K-1] tdocNumber → Neo4j: {found_count}/{total} ({k1_status})")
                results.append({
                    "cq_id": "K-01", "status": k1_status,
                    "found": found_count, "total": total,
                })

                # K-2: specNumber → Neo4j Spec 노드
                # cross-WG spec (RAN5 본업 외)을 in-scope/cross-series로 분리.
                #   이 검사는 38.5xx (conformance test) + 38.9xx (TR series)를 in-scope로 분류한다.
                #   다른 WG 본업 (38.1xx/2xx/3xx, 36.xxx, 34.xxx)은 RAN5 KG에 등재 안 됨이 정상.
                all_specs = set(c.get("specNumber", "") for c in chunks if c.get("specNumber"))
                in_scope_specs = {s for s in all_specs if s.startswith("38.5") or s.startswith("38.9")}
                cross_wg_specs = all_specs - in_scope_specs
                result = read(
                    "UNWIND $specs AS s "
                    "OPTIONAL MATCH (sp:Spec {specNumber: s}) "
                    # 같은 키의 노드가 여럿이면(Spec 은 hub 와 release 노드가 같은 specNumber 를 가진다) OPTIONAL MATCH 가
                    # 행을 여럿 돌려 found 가 total 을 넘는다. 키마다 한 행으로 센다.
                    "WITH s, count(sp) > 0 AS found "
                    "RETURN s, found",
                    specs=list(in_scope_specs),
                )
                found_count = sum(1 for r in result if r["found"])
                total = len(in_scope_specs)
                k2_status = "PASS" if found_count == total else "WARN"
                print(f"  [K-2] specNumber → Neo4j: {found_count}/{total} ({k2_status}) [in-scope; cross-WG excluded: {len(cross_wg_specs)}]")
                results.append({
                    "cq_id": "K-02", "status": k2_status,
                    "found": found_count, "total": total,
                    "in_scope_specs": total,
                    "cross_wg_specs": len(cross_wg_specs),
                    "cross_wg_sample": sorted(list(cross_wg_specs)),
                })
    except Exception as e:
        print(f"  [WARN] Neo4j 연결 실패: {e}")
        for kid in ["K-01", "K-02"]:
            results.append({"cq_id": kid, "status": "SKIP", "reason": str(e)})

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
    print("Phase-8 CR Vector DB Validation (RAN5)")
    print("=" * 60)

    # CQ 데이터셋 로드
    with open(config.cq_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)
    cqs = dataset.get("questions", [])
    if not cqs:
        print("  [ERROR] CQ 데이터셋이 비어 있습니다.")
        return 1
    print(f"\n  CQ 데이터셋: {len(cqs)}개")

    # 청크 데이터 로드
    chunks_data = []
    if config.chunks_path.exists():
        chunks_data = load_slim_chunks(config.chunks_path)

    # Phase A
    parsing_result = validate_parsing(config.chunks_path)

    # Phase B
    print("\n" + "=" * 60)
    print("Phase B: Semantic Search Validation")
    print("=" * 60)

    try:
        client = SearchClient(config)
        total_points = client.get_collection_count()
        print(f"  Qdrant 연결 OK — {total_points} 포인트")
    except Exception as e:
        print(f"  [ERROR] Qdrant 연결 실패: {e}")
        return 1

    search_results = []
    stats = {"PASS": 0, "FAIL": 0, "WARN": 0, "PARTIAL": 0, "SKIP": 0}

    for cq in cqs:
        cq_id = cq["cq_id"]
        query = cq["query"]

        if cq.get("match_mode") == "criteria_gold":
            eval_result = evaluate_criteria_gold(client, cq)
        else:
            results = client.search(query=query, filters=cq.get("filters") or {})
            eval_result = evaluate_cq(cq, results)

        status = eval_result["status"]
        stats[status] = stats.get(status, 0) + 1

        top_score = eval_result.get("top_score", "-")
        desc = cq.get("description", "")[:45]
        print(f"  [{status:7s}] {cq_id}: {str(top_score):>6s} | {desc}")

        search_results.append({
            "cq_id": cq_id,
            "category": cq.get("category", ""),
            "query": query,
            "evaluation": eval_result,
        })

    # Phase B 요약
    total = len(cqs)
    pass_count = stats.get("PASS", 0)
    partial_count = stats.get("PARTIAL", 0)
    fail_count = stats.get("FAIL", 0)
    skip_count = stats.get("SKIP", 0)
    # 주의: 판정할 수 없는 CQ(SKIP, 정답 기준이 우연과 가를 수 없는 not_testable 포함)는 분모에서 뺀다.
    effective = total - skip_count

    print(f"\n{'=' * 60}")
    print(f"  Phase B: {pass_count}/{effective} PASS, "
          f"{partial_count} PARTIAL, {fail_count} FAIL, {skip_count} SKIP")

    # Phase C
    kg_results = []
    if not config.skip_kg and chunks_data:
        kg_results = validate_kg_links(chunks_data, config)
    elif config.skip_kg:
        print("\n  [Phase C] --skip-kg 옵션으로 건너뜀")

    save_results(config, parsing_result, search_results, kg_results, cqs)
    search_ok = effective > 0 and pass_count == effective
    kg_ok = config.skip_kg or (bool(kg_results) and all(r.get("status") == "PASS" for r in kg_results))
    return 0 if parsing_result.get("status") == "OK" and search_ok and kg_ok else 1


def save_results(config: Config, parsing_result: dict, search_results: list,
                 kg_results: list, cqs: list):
    """검증 결과 JSON 저장."""
    # totalCQs 는 데이터셋의 검색 CQ 수이므로 판정 수도 검색 결과로만 센다.
    # KG 연결 점검은 데이터셋에 없는 항목이라 kgChecks 에 따로 둔다(섞으면 PASS 가 분모를 넘는다).
    all_evals = [r.get("evaluation", r) for r in search_results]
    pass_count = sum(1 for e in all_evals if e.get("status") == "PASS")
    fail_count = sum(1 for e in all_evals if e.get("status") == "FAIL")
    warn_count = sum(1 for e in all_evals if e.get("status") in ("WARN", "PARTIAL"))
    skip_count = sum(1 for e in all_evals if e.get("status") == "SKIP")
    kg_checks = {"total": len(kg_results)}
    for r in kg_results:
        st = r.get("evaluation", r).get("status") or "UNKNOWN"
        kg_checks[st] = kg_checks.get(st, 0) + 1

    output = {
        "metadata": {
            "validationDate": datetime.now().isoformat(),
            "collection": config.collection_name,
            "totalCQs": len(cqs),
            "passCount": pass_count,
            "failCount": fail_count,
            "warnCount": warn_count,
            "skipCount": skip_count,
            "notTestableCount": sum(1 for e in all_evals if e.get("skip_reason") == "not_testable"),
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
    parser = argparse.ArgumentParser(description="Phase-8 CR Vector DB 검증 (RAN5)")
    parser.add_argument("--skip-kg", action="store_true",
                        help="Phase C KG 연계 검증 건너뜀")
    args = parser.parse_args()
    config = Config(skip_kg=args.skip_kg)
    return run_validation(config)


if __name__ == "__main__":
    sys.exit(main())
