#!/usr/bin/env python3
"""
5 WG x Phase-6/7/8/9 CQ LLM-as-a-Judge Relevance Evaluation (NDCG@10)

- 모든 WG (RAN1~5) 및 Phase-6/7/8/9 지원
- WG/Phase별 컬렉션/CQ 경로 매핑
- CQ 데이터셋 키 정규화 (questions/cqs, question/query, search_query/query, filters/filter)
- payload content key fallback (content/text)

Reads : logs/tsg/RAN/formal/{WG}/phase-{P}/cq_test_dataset.json
Reads : logs/tsg/RAN/formal/{WG}/phase-{P}/cq_search_results.json (recall 참고용)
        항목 목록은 `results` · `cq_results` · `searchResults` 중 하나이고, recall · status 는
        항목 바로 아래(Phase-6) 또는 `evaluation` 아래(Phase-7/8/9)에 있다. 출력의
        `recall_at_10` 은 검색 검증기가 기록한 recall 을 그대로 옮긴 값이며, recall 을 기록하지
        않은 검증 결과(RAN2 · RAN3 Phase-8)는 null 로 남기고 평균에서 뺀다.
Writes: logs/tsg/RAN/formal/{WG}/phase-{P}/cq_ndcg_results.json

핵심 원칙:
- 판정자에게 expected_tdocs 노출 금지 (정답 조작 방지)
- top-10 직접 재검색 (기존 results는 top-5만 저장되어 있을 수 있음)

판정자: 외부 LLM API 를 부르지 않는다(CLAUDE.md §1.2). 검색·프롬프트 구성·NDCG 계산만
이 모듈이 맡고, 1~5 판정은 **승인된 Codex·Claude 세션이 직접** 한다. 먼저 프롬프트를 저장해 판정한 뒤,
그 판정표를 입력해 지표를 계산한다. 판정표 없이
지표를 내는 경로는 없다(없는 판정을 기본값으로 메우면 NDCG 가 조작된다).

판정은 순위가 아니라 판정자가 본 프롬프트 전문(질문 · Doc ID · 제목 · 본문 발췌)의 sha256
(`fingerprint`)에 묶는다. 두 번째 실행에서는 검색을 다시 하므로 그사이 순위나 본문이 바뀔 수 있다.
순위로 묶으면 그 순위에 새로 온 문서나 본문이 바뀐 같은 ID 에 옛 판정이 붙는다. fingerprint 로
묶으면 같은 문서 · 본문은 순위가 바뀌어도 제 판정을 따라가고, 판정한 적 없는 결과는 멈춘다.

CLI 예:
  # 1걸음 — 검색 + 프롬프트 산출
  python3 scripts/common/cq/data-quality/llm_relevance_eval.py --phase 6 --wg RAN2 \
      --dump-prompts /tmp/ran2_p6_prompts.json
  # 2걸음 — 승인된 세션이 매긴 판정표로 NDCG 산출
  python3 scripts/common/cq/data-quality/llm_relevance_eval.py --phase 6 --wg RAN2 \
      --judgments /tmp/ran2_p6_judgments.json
"""

import hashlib
import json
import math
import sys
import argparse
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
from typing import Optional


# 프로젝트 루트 (scripts/common/cq/data-quality/ → project root, 4단계 위)
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_text_atomic

PROJECT_ROOT = axis.PROJECT_ROOT

#: 이 스크립트가 도는 TSG. **사유**: CQ 데이터셋(logs/tsg/{TSG}/formal/…)이 아직 RAN 에만 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)

# scripts/common — `common.embedding_registry` 와 재순위의 `llm_quality.reranker_module` 이 여기서 풀린다.
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.embedding_registry import embed_query_local  # noqa: E402
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny



# =============================================================================
# Phase별 설정 매트릭스
# =============================================================================

# Phase-별 collection suffix 및 payload key 힌트.
# content_keys는 payload에서 본문을 찾을 키 우선순위.
PHASE_CONFIG = {
    6: {
        "name": "TDoc VDB",
        "collection_suffix": "_tdoc_chunks",
        "content_keys": ["content", "text"],
        "id_key_candidates": ["tdocNumber", "chunkId"],
        "title_key_candidates": ["title", "sectionTitle"],
    },
    7: {
        "name": "TS Section VDB",
        "collection_suffix": "_ts_sections",
        "content_keys": ["text", "content"],
        "id_key_candidates": ["sectionId", "chunkId"],
        "title_key_candidates": ["sectionTitle"],
    },
    8: {
        "name": "CR VDB",
        "collection_suffix": "_cr_chunks",
        "content_keys": ["text", "content", "bodySnippet"],
        "id_key_candidates": ["tdocNumber", "crNumber", "chunkId"],
        "title_key_candidates": ["title", "sectionTitle"],
    },
    9: {
        "name": "TR Section VDB",
        "collection_suffix": "_tr_sections",
        "content_keys": ["text", "content"],
        "id_key_candidates": ["trSectionId", "chunkId"],
        "title_key_candidates": ["sectionTitle"],
    },
}


# =============================================================================
# CQ 정규화
# =============================================================================

def normalize_question(raw: dict) -> dict:
    """
    WG/Phase마다 키가 다르다:
      id/cq_id, question/query, search_query/query, filters/filter
    단일 스키마로 정규화한다.
    """
    if not isinstance(raw, dict):
        raise ValueError("CQ 항목은 객체여야 합니다")
    cq_id = raw.get("id") or raw.get("cq_id") or ""

    # question 텍스트: question 우선, 없으면 query 사용
    question = raw.get("question") or raw.get("query") or ""

    # search_query 없으면 query 또는 question 재사용
    search_query = raw.get("search_query") or raw.get("query") or question

    # 필터 단/복수
    filters = raw.get("filters") or raw.get("filter") or {}

    if not isinstance(cq_id, str) or not isinstance(question, str) or not question.strip():
        raise ValueError("CQ 식별자는 문자열, 질문은 비어 있지 않은 문자열이어야 합니다")
    if not isinstance(search_query, str) or not search_query.strip() or not isinstance(filters, dict):
        raise ValueError("CQ 검색 질의와 필터 형식을 확인하세요")

    return {
        "id": cq_id,
        "category": raw.get("category", ""),
        "question": question,
        "search_query": search_query,
        "filters": filters if isinstance(filters, dict) else {},
    }


def load_cq_dataset(path: Path) -> tuple[list[dict], dict]:
    """CQ 데이터셋 읽어 (정규화된 질문 리스트, metadata) 반환."""
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)

    if not isinstance(d, dict):
        raise ValueError("CQ 데이터셋은 객체여야 합니다")
    metadata = d.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("CQ metadata는 객체여야 합니다")
    # question list 키: questions / cqs 둘 중 하나
    raw_list = d.get("questions")
    if raw_list is None:
        raw_list = d.get("cqs", [])
    if not isinstance(raw_list, list) or not raw_list:
        raise ValueError("CQ 질문 목록은 비어 있지 않은 배열이어야 합니다")

    questions = [normalize_question(q) for q in raw_list]
    ids = [q["id"] or f"CQ-{i:03d}" for i, q in enumerate(questions, 1)]
    if len(ids) != len(set(ids)):
        raise ValueError("CQ 식별자가 중복됩니다")
    return questions, metadata


# =============================================================================
# 설정
# =============================================================================

@dataclass
class Config:
    phase: int
    wg: str  # "RAN1" ~ "RAN5"

    qdrant_host: str = "localhost"
    qdrant_port: int = 6333

    top_k: int = 10
    semantic_pass_threshold: float = 0.6

    #: 승인된 세션이 매긴 판정표(`"<cq_id>#<rank>": {"score": 1~5, "fingerprint": ...}`). 없으면 지표를 내지 않는다.
    judgments_path: Optional[Path] = None
    #: 판정 프롬프트 저장 경로. 지정하면 검색·프롬프트 산출까지만 수행한다.
    dump_prompts_path: Optional[Path] = None

    use_rerank: bool = False
    rerank_retrieve_k: int = 200

    @property
    def collection_name(self) -> str:
        suffix = PHASE_CONFIG[self.phase]["collection_suffix"]
        return f"{self.wg.lower()}{suffix}"

    @property
    def cq_dataset_path(self) -> Path:
        return axis.tree_path("logs", wg=self.wg, phase=self.phase) / "cq_test_dataset.json"

    @property
    def existing_results_path(self) -> Path:
        return axis.tree_path("logs", wg=self.wg, phase=self.phase) / "cq_search_results.json"

    @property
    def output_path(self) -> Path:
        return axis.tree_path("logs", wg=self.wg, phase=self.phase) / "cq_ndcg_results.json"


# =============================================================================
# 평가기
# =============================================================================

def prompt_fingerprint(prompt: str) -> str:
    """판정자가 본 프롬프트 전문의 sha256. 판정은 이 값에 묶는다(모듈 docstring)."""
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def load_judgments(raw: dict) -> dict[tuple[str, str], int]:
    """판정표 {"<cq_id>#<rank>": {"score": 1~5, "fingerprint": ...}} → {(cq_id, fingerprint): score}.

    키의 순위는 사람이 읽기 위한 표시이며 판정을 연결할 때는 사용하지 않는다. fingerprint 가 없는 판정
    (순위에만 붙은 정수)은 어느 문서 · 본문을 판정했는지 알 수 없으므로 받지 않는다.
    같은 결과에 다른 점수를 준 판정 두 개도 받지 않는다.
    """
    if not isinstance(raw, dict):
        raise ValueError("판정표는 객체여야 합니다")
    out: dict[tuple[str, str], int] = {}
    for key, v in raw.items():
        cq_id = str(key).rsplit("#", 1)[0]
        if not isinstance(v, dict) or "fingerprint" not in v or "score" not in v:
            raise ValueError(
                f"판정표 {key}: score 와 fingerprint 가 둘 다 있어야 한다. 순위만으로는 판정이 "
                "어느 문서 · 본문에 대한 것인지 알 수 없다. --dump-prompts 산출의 fingerprint 를 함께 기록하세요."
            )
        score = v["score"]
        if isinstance(score, bool) or not isinstance(score, int) or score not in (1, 2, 3, 4, 5):
            raise ValueError(f"판정값이 1~5 정수가 아니다: {key}={score!r}")
        fp = v["fingerprint"]
        if not isinstance(fp, str) or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
            raise ValueError(f"판정표 {key}: fingerprint는 소문자 SHA-256이어야 합니다")
        if out.get((cq_id, fp), score) != score:
            raise ValueError(f"판정표 {key}: 같은 결과(fingerprint {fp[:12]})에 다른 점수가 이미 있다")
        out[(cq_id, fp)] = score
    return out


class RelevanceEvaluator:
    def __init__(self, config: Config):
        self.config = config
        self.phase_cfg = PHASE_CONFIG[config.phase]

        # (cq_id, fingerprint) -> 1~5
        self.judgments: dict[tuple[str, str], int] = {}
        self.used_judgments: set[tuple[str, str]] = set()
        if config.judgments_path is not None:
            raw = json.loads(Path(config.judgments_path).read_text(encoding="utf-8"))
            self.judgments = load_judgments(raw)

        self.qdrant = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
        )

    # ------- 검색 -------
    def embed_query(self, query: str) -> list[float]:
        # 컬렉션에 등록된 로컬 모델로 질의를 임베딩한다.
        return embed_query_local(self.config.collection_name, query)

    def _build_filter(self, filters: dict) -> Optional[Filter]:
        """Qdrant Filter 빌드. dict value가 list면 MatchAny, 그 외는 MatchValue."""
        if not filters:
            return None
        conds = []
        for k, v in filters.items():
            if v is None or v == "":
                continue
            if isinstance(v, list):
                if len(v) == 0:
                    continue
                conds.append(FieldCondition(key=k, match=MatchAny(any=v)))
            else:
                conds.append(FieldCondition(key=k, match=MatchValue(value=v)))
        if not conds:
            return None
        return Filter(must=conds)

    def search(self, query: str, top_k: int, filters: dict) -> list[dict]:
        if not query:
            return []
        query_vector = self.embed_query(query)
        qfilter = self._build_filter(filters)

        retrieve_k = max(getattr(self.config, "rerank_retrieve_k", 0), top_k) if getattr(self.config, "use_rerank", False) else top_k
        results = self.qdrant.query_points(
            collection_name=self.config.collection_name,
            query=query_vector,
            query_filter=qfilter,
            limit=retrieve_k,
            with_payload=True,
        )

        # Reranker (optional)
        if getattr(self.config, "use_rerank", False) and results.points:
            from llm_quality.reranker_module import Reranker
            cands = [{"score": h.score, **(h.payload or {})} for h in results.points]
            cands = Reranker.shared().rerank(query, cands, top_k=top_k, mode="rerank_only")
            class _Hit:
                def __init__(s, sc, pl):
                    s.score = sc; s.payload = pl
            results_points = [_Hit(c.get("rerank_score", c.get("score",0)), c) for c in cands]
        else:
            results_points = results.points

        formatted = []
        for hit in results_points:
            p = hit.payload or {}

            # id/title/content는 phase별 우선순위로 fallback
            doc_id = ""
            for k in self.phase_cfg["id_key_candidates"]:
                if p.get(k):
                    doc_id = str(p.get(k))
                    break

            title = ""
            for k in self.phase_cfg["title_key_candidates"]:
                if p.get(k):
                    title = str(p.get(k))
                    break

            content = ""
            for k in self.phase_cfg["content_keys"]:
                if p.get(k):
                    content = str(p.get(k))
                    break

            formatted.append({
                "score": round(hit.score, 4),
                "doc_id": doc_id,
                "title": title,
                "content": content,
                # 원본 payload 일부 참고 값 보존
                "tdocNumber": p.get("tdocNumber", ""),
                "sectionId": p.get("sectionId", ""),
                "trSectionId": p.get("trSectionId", ""),
                "specNumber": p.get("specNumber", ""),
                "sectionTitle": p.get("sectionTitle", ""),
            })
        return formatted

    # ------- LLM Judge -------
    def build_prompt(self, question: str, result: dict) -> str:
        doc_id = result.get("doc_id", "N/A") or "N/A"
        title = (result.get("title", "") or "N/A")[:200]
        snippet = (result.get("content", "") or "")[:500]

        return (
            "You are a 3GPP standardization expert evaluator.\n\n"
            f"Question: {question}\n\n"
            "Search Result:\n"
            f"- Doc ID: {doc_id}\n"
            f"- Title: {title}\n"
            f"- Content snippet: {snippet}\n\n"
            "Rate this result's relevance to the question on a 1-5 scale:\n"
            "5 = Directly answers the question\n"
            "4 = Highly relevant, contains key concepts\n"
            "3 = Somewhat relevant, related topic\n"
            "2 = Marginally relevant\n"
            "1 = Not relevant\n\n"
            "Respond with only a single digit (1-5)."
        )

    def judge_relevance(self, cq_id: str, rank: int, prompt: str) -> int:
        """승인된 세션이 이 프롬프트에 기록한 1~5 판정을 읽는다.

        빠진 자리를 기본값으로 메우지 않는다 — 그러면 판정이 없는 순위가 NDCG 에
        점수로 들어가 지표가 조작된다. 다른 결과의 판정을 순위로 옮겨 붙이지도 않는다.
        없으면 그 자리에서 멈춘다.
        """
        key = (cq_id, prompt_fingerprint(prompt))
        if key not in self.judgments:
            raise KeyError(
                f"판정 없음: {cq_id}#{rank} (fingerprint {key[1][:12]}). 이 순위에 지금 온 결과"
                "(문서 · 본문)를 판정한 기록이 없다. 1걸음 뒤 검색 결과가 바뀌었으면 --dump-prompts 로 "
                "다시 받아 판정하라(빠진 판정을 기본값으로 메우거나 옛 판정을 순위로 옮겨 붙이지 않는다)."
            )
        self.used_judgments.add(key)
        return self.judgments[key]


# =============================================================================
# NDCG
# =============================================================================

def dcg(scores: list[int], k: int) -> float:
    return sum((2 ** s - 1) / math.log2(i + 2) for i, s in enumerate(scores[:k]))


def ndcg_at_k(scores: list[int], k: int = 10) -> float:
    # 이상 순위를 같은 결과의 점수를 다시 정렬해 만든다. 그래서 이 값은 받은 결과의 순서만 재고
    # 관련도의 높낮이는 재지 않는다 — 10건이 모두 1점(관련 없음)이어도 1.0 이다.
    # 관련도는 결과의 `avg_relevance` · `max_relevance` 로 본다.
    ideal = sorted(scores, reverse=True)
    idcg = dcg(ideal, k)
    if idcg <= 0:
        return 0.0
    return dcg(scores, k) / idcg


# =============================================================================
# 기존 recall 로드 (옵션)
# =============================================================================

def load_existing_recall(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("기존 recall 결과는 객체여야 합니다")
    out = {}
    # Phase-6 은 항목 바로 아래, Phase-7/8/9 는 `evaluation` 아래에 recall · status 를 둔다.
    # recall 이 없으면 0 으로 메우지 않고 None 으로 둔다(0 은 「하나도 못 찾음」이라는 값이다).
    results = next((data[key] for key in ("results", "cq_results", "searchResults") if key in data), [])
    if not isinstance(results, list):
        raise ValueError("기존 recall 결과 목록은 배열이어야 합니다")
    for r in results:
        if not isinstance(r, dict):
            raise ValueError("기존 recall 항목은 객체여야 합니다")
        cq_id = r.get("id") or r.get("cq_id")
        if not isinstance(cq_id, str) or not cq_id.strip() or cq_id in out:
            raise ValueError("기존 recall 식별자는 중복 없는 문자열이어야 합니다")
        ev = r.get("evaluation", {})
        if not isinstance(ev, dict):
            raise ValueError("기존 recall evaluation은 객체여야 합니다")
        recall = r.get("recall_at_k", r.get("recall_at_10", ev.get("recall")))
        if recall is not None and (isinstance(recall, bool) or not isinstance(recall, (int, float))
                                   or not 0 <= recall <= 1 or not math.isfinite(recall)):
            raise ValueError("기존 recall은 0~1 범위의 유한 수 또는 null이어야 합니다")
        status = r.get("status") or ev.get("status") or "UNKNOWN"
        if not isinstance(status, str):
            raise ValueError("기존 recall status는 문자열이어야 합니다")
        out[cq_id] = {
            "recall_at_k": recall,
            "status": status,
        }
    return out


# =============================================================================
# 메인
# =============================================================================

def run_evaluation(config: Config) -> Optional[dict]:
    phase_cfg = PHASE_CONFIG[config.phase]
    print("=" * 72)
    print(f"Phase-{config.phase} {config.wg} CQ LLM-as-a-Judge NDCG@10 "
          f"({phase_cfg['name']})")
    print("=" * 72)

    if not config.cq_dataset_path.exists():
        print(f"[SKIP] CQ dataset not found: {config.cq_dataset_path}")
        return None

    try:
        questions, metadata = load_cq_dataset(config.cq_dataset_path)
        existing_recall = load_existing_recall(config.existing_results_path)
    except (OSError, ValueError) as exc:
        print(f"[ERROR] 평가 입력을 확인하세요: {exc}")
        return None
    if not questions:
        print(f"[SKIP] 질문 목록 비어있음: {config.cq_dataset_path}")
        return None

    print(f"\nCQ 데이터셋: {len(questions)}개 (v{metadata.get('version', '1.0')})")
    print("판정자     : 승인된 세션(직접) — 외부 LLM 호출 0")
    print(f"Collection : {config.collection_name}")

    print(f"기존 recall 결과: {len(existing_recall)}개 로드")

    try:
        evaluator = RelevanceEvaluator(config)
        print("Qdrant 클라이언트 초기화 OK\n")
    except Exception as e:
        print(f"초기화 실패: {e}")
        return None

    try:
        return _evaluate_questions(config, phase_cfg, questions, metadata, existing_recall, evaluator)
    finally:
        evaluator.qdrant.close()


def _evaluate_questions(config, phase_cfg, questions, metadata, existing_recall, evaluator):
    results = []
    dumped_prompts: list[dict] = []
    search_errors: list[dict] = []
    print("-" * 72)

    for i, cq in enumerate(questions, 1):
        cq_id = cq["id"] or f"CQ-{i:03d}"
        question = cq["question"]
        search_query = cq["search_query"] or question
        filters = cq.get("filters", {}) or {}

        q_preview = question[:60] if question else "(no question)"
        print(f"\n[{i:2d}/{len(questions)}] {cq_id}: {q_preview}")

        # 1) top-K 재검색
        try:
            search_results = evaluator.search(search_query, config.top_k, filters)
        except Exception as e:
            print(f"  [ERROR] 검색 실패: {e}")
            search_errors.append({"cq_id": cq_id, "error": str(e)})
            results.append({
                "cq_id": cq_id,
                "category": cq.get("category", ""),
                "question": question,
                "search_query": search_query,
                "filters": filters,
                "ndcg_at_10": None,
                "relevance_scores": [],
                "recall_at_10": existing_recall.get(cq_id, {}).get("recall_at_k"),
                "existing_status": existing_recall.get(cq_id, {}).get("status", "UNKNOWN"),
                "semantic_pass": None,
                "error": str(e),
                "top_results_preview": [],
            })
            continue

        if not search_results:
            print("  [WARN] 검색 결과 0건")

        # 2) 프롬프트 산출 모드에서는 판정 입력 없이 프롬프트만 저장한다.
        if config.dump_prompts_path is not None:
            for j, r in enumerate(search_results):
                prompt = evaluator.build_prompt(question or search_query, r)
                dumped_prompts.append({
                    "key": f"{cq_id}#{j + 1}",
                    "cq_id": cq_id,
                    "rank": j + 1,
                    "doc_id": r["doc_id"],
                    "fingerprint": prompt_fingerprint(prompt),
                    "prompt": prompt,
                })
            print(f"  프롬프트 {len(search_results)}건 적립")
            continue

        relevance_scores = []
        preview = []
        for j, r in enumerate(search_results):
            prompt = evaluator.build_prompt(question or search_query, r)
            score = evaluator.judge_relevance(cq_id, j + 1, prompt)
            relevance_scores.append(score)
            preview.append({
                "rank": j + 1,
                "doc_id": r["doc_id"],
                "fingerprint": prompt_fingerprint(prompt),
                "title_preview": (r.get("title", "") or "")[:80],
                "vector_score": r["score"],
                "relevance": score,
            })
            print(f"  rank{j+1:2d} {r['doc_id']:18s} rel={score} vec={r['score']:.3f}")

        # 3) 지표
        ndcg = ndcg_at_k(relevance_scores, k=10) if relevance_scores else 0.0
        existing = existing_recall.get(cq_id, {})
        recall = existing.get("recall_at_k")
        existing_status = existing.get("status", "UNKNOWN")
        ranking_pass = ndcg >= config.semantic_pass_threshold
        semantic_pass = None  # Retrieved-set ordering alone does not establish semantic adequacy.

        results.append({
            "cq_id": cq_id,
            "category": cq.get("category", ""),
            "question": question,
            "search_query": search_query,
            "filters": filters,
            "ndcg_at_10": round(ndcg, 4),
            "relevance_scores": relevance_scores,
            "avg_relevance": round(sum(relevance_scores) / len(relevance_scores), 3)
            if relevance_scores else 0.0,
            "max_relevance": max(relevance_scores) if relevance_scores else 0,
            "recall_at_10": recall,
            "existing_status": existing_status,
            "semantic_pass": semantic_pass,
            "ranking_pass": ranking_pass,
            "semantic_status": "NOT_ASSESSED_BY_RANKING_METRIC",
            "top_results_preview": preview,
        })

        marker = "RANKING_PASS" if ranking_pass else "RANKING_FAIL"
        recall_txt = "-" if recall is None else f"{recall:.2f}"
        print(f"  => NDCG@10={ndcg:.3f} [{marker}]  recall@10={recall_txt} "
              f"(prev={existing_status})")

    # 3.5) 프롬프트 산출 모드는 지표를 계산하지 않고 반환한다.
    if config.dump_prompts_path is not None:
        out_p = Path(config.dump_prompts_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(out_p, json.dumps({
            "phase": config.phase, "wg": config.wg,
            "collection": config.collection_name,
            "judgment_scale": "1~5 (높을수록 관련)",
            "how_to_use": "각 key 에 {\"score\": 1~5, \"fingerprint\": 같은 항목의 fingerprint} 를 기록한 "
                          "JSON 을 --judgments 로 입력하세요. 판정은 fingerprint(판정자가 본 프롬프트)에 묶인다.",
            "prompts": dumped_prompts,
            "errors": search_errors,
        }, ensure_ascii=False, indent=2, allow_nan=False))
        print(f"\n프롬프트 {len(dumped_prompts)}건 -> {out_p}")
        if search_errors:
            print(f"[ERROR] 검색 실패 {len(search_errors)}건 — 프롬프트 집합이 불완전하다: "
                  + ", ".join(e["cq_id"] for e in search_errors))
            return {"mode": "dump_prompts", "status": "ERROR", "count": len(dumped_prompts),
                    "errors": search_errors, "path": str(out_p)}
        return {"mode": "dump_prompts", "count": len(dumped_prompts), "path": str(out_p)}

    # 4) 요약
    if not results:
        print("[ERROR] 결과 없음")
        return None

    measured = [r for r in results if not r.get("error")]
    if search_errors:
        # 서비스 실패는 품질 측정이 아니다. 측정되지 않은 CQ 를 0 으로 평균에 넣으면
        # 「모델 교체」 권고가 장애에서 나온다. 판정을 내지 않고, 기존 결과 파일도
        # 덮어쓰지 않으며, 비-0 으로 끝낸다.
        print("\n" + "=" * 72)
        print(f"[ERROR] 검색 실패 {len(search_errors)}/{len(results)}건 — 품질 판정 없음, "
              f"결과 파일 미기록 ({config.output_path})")
        for e in search_errors:
            print(f"  {e['cq_id']}: {e['error']}")
        print("=" * 72)
        return {"status": "ERROR", "error_count": len(search_errors), "errors": search_errors,
                "measured_count": len(measured)}

    avg_ndcg = sum(r["ndcg_at_10"] for r in measured) / len(measured)
    recalls = [r["recall_at_10"] for r in measured if r.get("recall_at_10") is not None]
    avg_recall = sum(recalls) / len(recalls) if recalls else None
    n_ranking_pass = sum(1 for r in measured if r.get("ranking_pass"))
    ranking_pass_ratio = n_ranking_pass / len(measured)

    reembed_rec = "REQUIRES_CONTROLLED_COMPARISON"
    interp = ("NDCG는 검색된 결과의 순서를 측정한다. 관련도 원점수 분포와 범위가 같은 "
              "대조 실험을 함께 검토하여 검색·임베딩 개선을 결정한다.")

    output = {
        "metadata": {
            "phase": config.phase,
            "wg": config.wg,
            "phase_name": phase_cfg["name"],
            "collection": config.collection_name,
            "source_dataset_version": metadata.get("version"),
            "evaluation_date": datetime.now().isoformat(),
            "judge": "승인된 세션(직접 판정) — 외부 LLM 호출 0",
            "judgments_source": str(config.judgments_path),
            "judgment_binding": "sha256(판정 프롬프트 전문)",
            "unused_judgments": len(evaluator.judgments) - len(evaluator.used_judgments),
            "top_k": config.top_k,
            "ranking_pass_threshold": config.semantic_pass_threshold,
            "total_cqs": len(questions),
        },
        "summary": {
            "avg_ndcg_at_10": round(avg_ndcg, 4),
            "avg_recall_at_10": round(avg_recall, 4) if avg_recall is not None else None,
            "semantic_pass_count": None,
            "ranking_pass_count": n_ranking_pass,
            "semantic_pass_ratio": None,
            "ranking_pass_ratio": round(ranking_pass_ratio, 4),
            "error_count": 0,
            "reembed_recommendation": reembed_rec,
            "interpretation": interp,
        },
        "results": results,
    }

    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(config.output_path, json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
    unused = len(evaluator.judgments) - len(evaluator.used_judgments)
    if unused:
        print(f"\n판정표에 있으나 이번 검색 결과와 맞지 않아 쓰지 않은 판정: {unused}개")

    # 콘솔 테이블
    print("\n" + "=" * 72)
    print(f"NDCG@10 결과 (Phase-{config.phase} {config.wg})")
    print("=" * 72)
    print(f"{'cq_id':<14} {'recall@10':>10} {'NDCG@10':>9} {'rank_pass':>9} {'prev':>10}")
    print("-" * 72)
    for r in results:
        prev = (r.get("existing_status", "-") or "-")[:8]
        rc = r.get("recall_at_10")
        rc_txt = "-" if rc is None else f"{rc:.2f}"
        print(f"{r['cq_id']:<14} {rc_txt:>10} {r['ndcg_at_10']:>9.3f} "
              f"{'PASS' if r['ranking_pass'] else 'FAIL':>9} {prev:>10}")

    print("\n" + "=" * 72)
    print("요약")
    print("=" * 72)
    print(f"  평균 NDCG@10       : {avg_ndcg:.3f}")
    print(f"  평균 recall@10     : {'-' if avg_recall is None else f'{avg_recall:.3f}'}")
    print(f"  ranking_pass       : {n_ranking_pass}/{len(results)} "
          f"({ranking_pass_ratio * 100:.1f}%)")
    print("  semantic adequacy  : 관련도 원점수와 독립 대조로 판단")
    print(f"  순위 진단 임계값   : NDCG >= {config.semantic_pass_threshold}")
    print(f"  재임베딩 1차 판정  : {reembed_rec}")
    print(f"  해석               : {interp}")
    print(f"\n  저장: {config.output_path}")
    print("=" * 72)

    return output


def main():
    parser = argparse.ArgumentParser(description="5 WG x Phase-6/7/8/9 LLM-judge NDCG@10 평가")
    parser.add_argument("--phase", type=int, required=True, choices=[6, 7, 8, 9])
    parser.add_argument("--wg", required=True, choices=list(WGS))
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=6333)
    parser.add_argument("--dump-prompts", type=Path, default=None,
                        help="검색 + 판정 프롬프트 산출까지만 하고 멈춘다(지표 미산출)")
    parser.add_argument("--judgments", type=Path, default=None,
                        help="승인된 세션이 매긴 판정표 JSON "
                             "({\"<cq_id>#<rank>\": {\"score\": 1~5, \"fingerprint\": \"<sha256>\"}})")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--rerank", action="store_true", help="Enable cross-encoder reranker")
    parser.add_argument("--rerank-retrieve-k", type=int, default=200)
    args = parser.parse_args()

    if args.top_k < 1 or args.rerank_retrieve_k < 1:
        parser.error("검색 건수는 양의 정수로 지정하세요")

    if (args.dump_prompts is None) == (args.judgments is None):
        parser.error("--dump-prompts 와 --judgments 중 정확히 하나를 지정하세요. "
                     "판정표 없이 NDCG 를 내는 경로는 없다(조작 방지).")

    config = Config(
        phase=args.phase,
        wg=args.wg,
        qdrant_host=args.host,
        qdrant_port=args.port,
        judgments_path=args.judgments,
        dump_prompts_path=args.dump_prompts,
        top_k=args.top_k,
        use_rerank=args.rerank,
        rerank_retrieve_k=args.rerank_retrieve_k,
    )

    out = run_evaluation(config)
    if out is None or out.get("status") == "ERROR":
        sys.exit(1)


if __name__ == "__main__":
    main()
