#!/usr/bin/env python3
"""Cross-encoder reranker module for Phase-6/7/8/9 search validation.

Usage:
    from llm_quality.reranker_module import Reranker
    rr = Reranker()  # lazy-load on first .rerank() call
    reranked = rr.rerank(query, candidates, top_k=10)
    # candidates: list of dicts with 'text' or 'content' key
"""
from typing import List, Dict, Optional
import os
import math

os.environ.setdefault("REQUESTS_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")
os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/certs/ca-certificates.crt")


_MODEL_NAME = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")


class Reranker:
    _instance = None

    def __init__(self, model_name: str = _MODEL_NAME):
        self.model_name = model_name
        self._model = None

    @classmethod
    def shared(cls) -> "Reranker":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            device = os.getenv("RERANKER_DEVICE", "cpu")
            self._model = CrossEncoder(self.model_name, max_length=512, device=device)
        return self._model

    @staticmethod
    def _doc_text(c: Dict) -> str:
        for k in ("text", "content", "sectionTitle", "title"):
            v = c.get(k)
            if v:
                return str(v)[:2000]
        return ""

    def rerank(self, query: str, candidates: List[Dict], top_k: Optional[int] = None,
               mode: str = "rrf", rrf_k: int = 60) -> List[Dict]:
        """Rerank candidates using cross-encoder scores and the selected ordering.

        - rerank_only: pure cross-encoder ordering
        - rrf: combine bi-encoder rank + cross-encoder rank (default, robust to generic queries)
          Requires `score` or `bi_score` field in candidates for bi-encoder ranking.
        - best_rank: order by the better of the bi-encoder and cross-encoder ranks.
        - union: combine the top-k candidates from both rankings, deduplicate by chunkId,
          then order by best_rank and return at most top_k candidates.
        - top_k=None keeps all results; top_k=0 returns without loading the model.
        """
        if not candidates:
            return []
        if mode not in {'rerank_only', 'rrf', 'best_rank', 'union'}:
            raise ValueError(f'지원하지 않는 rerank 모드: {mode}')
        if top_k is not None and (not isinstance(top_k, int) or top_k < 0):
            raise ValueError('top_k는 0 이상의 정수 또는 None이어야 합니다')
        if not isinstance(rrf_k, int) or rrf_k < 0:
            raise ValueError('rrf_k는 0 이상의 정수여야 합니다')
        if top_k == 0:
            return []
        bi_scores = {}
        if mode != 'rerank_only':
            for candidate in candidates:
                score = candidate.get('score', candidate.get('bi_score', 0.0))
                if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
                    raise ValueError('bi-encoder 점수는 유한한 수여야 합니다')
                bi_scores[id(candidate)] = score
        model = self._load()
        pairs = [(query, self._doc_text(c)) for c in candidates]
        scores = [float(s) for s in model.predict(pairs, show_progress_bar=False)]
        if len(scores) != len(candidates) or not all(math.isfinite(s) for s in scores):
            raise ValueError('reranker 점수 수가 후보 수와 다르거나 유한하지 않습니다')
        for c, s in zip(candidates, scores):
            c["rerank_score"] = s

        if mode == "rerank_only":
            candidates.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
            return candidates[:top_k] if top_k is not None else candidates

        # 양쪽 ranking 계산
        bi_sorted = sorted(candidates, key=lambda x: bi_scores[id(x)], reverse=True)
        bi_rank = {id(c): i+1 for i, c in enumerate(bi_sorted)}
        ce_sorted = sorted(candidates, key=lambda x: x.get("rerank_score", 0.0), reverse=True)
        ce_rank = {id(c): i+1 for i, c in enumerate(ce_sorted)}
        for c in candidates:
            br = bi_rank[id(c)]
            cr = ce_rank[id(c)]
            c["bi_rank"] = br
            c["ce_rank"] = cr
            c["rrf_score"] = 1.0/(rrf_k + br) + 1.0/(rrf_k + cr)
            c["best_rank"] = min(br, cr)

        if mode == "best_rank":
            candidates.sort(key=lambda x: (x.get("best_rank", 9999), -x.get("rerank_score", 0)))
            return candidates[:top_k] if top_k is not None else candidates

        if mode == "union":
            # Recall 우선: bi top-K ∪ rerank top-K, 중복 제거 (chunk id 기준), best_rank 순서
            k = len(candidates) if top_k is None else top_k
            bi_top = bi_sorted[:k]
            ce_top = ce_sorted[:k]
            seen, merged = set(), []
            for c in bi_top + ce_top:
                cid = c.get("chunkId") or id(c)
                if cid not in seen:
                    seen.add(cid)
                    merged.append(c)
            merged.sort(key=lambda x: (x.get("best_rank", 9999), -x.get("rerank_score", 0)))
            return merged[:top_k] if top_k is not None else merged

        # RRF: 두 결과를 균형있게 융합 (default)
        candidates.sort(key=lambda x: x.get("rrf_score", 0.0), reverse=True)
        return candidates[:top_k] if top_k is not None else candidates


def rerank(query: str, candidates: List[Dict], top_k: Optional[int] = None,
           mode: str = "rrf") -> List[Dict]:
    return Reranker.shared().rerank(query, candidates, top_k, mode=mode)
