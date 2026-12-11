# Reranker Comparison and Current Settings

**English** · [한국어](../../../../tsg/build/known-limitations/reranker_decision.md)

**Scope.** Earlier reranker comparison covering Phases 7–9 across five WGs.<br>
**Decision at the time.** Keep optional support and defer universal adoption.<br>
**Current defaults.** All five WGs set `Config.use_rerank` to `True` for Phase 8 and `False` for Phases 7 and 9. The historical measurements below are distinct from a new evaluation of the current shared Phase-8 search path.

---

## 1. Models compared

| Model | Role in the record |
|-------|--------------------|
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | Comparison |
| `BAAI/bge-reranker-base` | Comparison and shared-module default |

---

## 2. A/B results

### 2.1 RAN1 Phase-8 NDCG@10

| Setting | NDCG@10 | semantic_pass |
|---------|--------:|--------------:|
| Baseline (no rerank) | **0.8744** | 50/55 (90.9%) |
| ms-marco rerank | 0.8513 | 48/55 (87.3%) |
| BGE rerank | 0.8809 | 48/55 (87.3%) |

BGE increased NDCG by 0.0065 from the baseline. The semantic pass count decreased by two to 48/55, matching ms-marco.

### 2.2 RAN1 Phase-8 CQ results (BGE reranker)

- S5-01 NDCG: **1.000** (PASS).
- S5-02 NDCG: **1.000** (PASS, previously FAIL).
- Phase B: **50/50 PASS** (previously 49/50).

In this RAN1 Phase-8 run, all 50 Phase B CQs passed.

### 2.3 BGE reranker results across the five WGs and Phases 7–9

| WG/Phase | BEFORE | AFTER (BGE) | Change |
|----------|--------|-------------|-------:|
| RAN1_p7 | 29/29 (100%) | 27/29 (93%) | **-2** |
| RAN2_p7 | 42/42 (100%) | 36/42 (85%) | **-6** |
| RAN3_p7 | 5/5 (100%) | 4/5 (80%) | **-1** |
| RAN4_p7 | 5/5 (100%) | 5/5 (100%) | 0 |
| RAN5_p7 | 6/6 (100%) | 5/6 (83%) | **-1** |
| RAN1_p8 | 49/50 (98%) | **50/50 (100%)** | **+1** |
| RAN2_p8 | 39/42 (93%) | 39/42 (93%) | 0 |
| RAN3_p8 | 5/5 (100%) | 5/5 (100%) | 0 |
| RAN4_p8 | 5/5 (100%) | **0/5 (0%)** | **-5** |
| RAN5_p8 | 6/6 (100%) | 1/6 (17%) | **-5** |
| RAN5_p9 | 6/6 (100%) | 4/6 (67%) | **-2** |

**Recorded impact:** one additional pass (S5-02) and **22 regressions**.

---

## 3. Regression analysis

Inputs, relevance labels, and rank changes contributed to the recorded outcome. These examples show changes for expected documents. They do not establish a cause in model training or performance across an entire domain.

### 3.1 Case evidence: S5-01 (generic) and S5-02 (specific)

Both examples are from scenario 5 of RAN1 Phase-8 CR vector search.

**S5-01 definition**

| Field | Value |
|-------|-------|
| Query | `"changes to section 5.2.1.1"` |
| Filter | `clausesAffected=5.2.1.1`, `specNumber=38.214` |
| Expected | R1-2504992, R1-2504993, R1-2504997 |
| Match mode | `contains_any` (pass if any expected result is in the top K) |
| Top K | 10 |

**Bi-encoder only.** Top-10 chunks: R1-2005164 (0.5607), R1-1907964 (0.4988), R1-2308743 (0.4769), R1-2504999 (0.4762), R1-1913655 (0.4685), R1-2007468 (0.4670), R1-2308718 (0.4665), **R1-2504997 (0.4655)**, R1-2401898 (0.4631), R1-2506671 (0.4629). The expected R1-2504997 ranked eighth, satisfied `contains_any`, and produced a **PASS**.

**Cross-encoder rerank.** Expected documents ranked 13 (R1-2504993), 24 (R1-2504997), and 26 (R1-2504992). None was in the top 10, resulting in **FAIL**.

**S5-02 comparison.** For the specific query `"HARQ-ACK sub-codebook DCI format 1_3 multi-PDSCH unicast"`, the expected document moved from bi-encoder rank 142 to cross-encoder rank 3. The reranker improved the expected result's rank in this more technically specific query.

**Interpretation.** Reranking pushed the expected S5-01 documents outside the top 10 and improved rank for the domain-specific S5-02 question. Fix the queries, candidate scope, and relevance selection method before subsequent comparisons.

### 3.2 Five fusion modes across both cases

| Mode | S5-01 | S5-02 |
|------|:-:|:-:|
| Bi-encoder only | **PASS** | FAIL |
| Cross-encoder only (rerank_only) | FAIL | **PASS** |
| Best rank (min(bi_rank, ce_rank)) | FAIL | FAIL |
| RRF (reciprocal rank fusion) | PASS | FAIL |
| Union (top-K bi ∪ top-K ce) | FAIL | PASS |

**None of these five configurations passed both cases.** §6 R1 records query-dependent mode selection as possible follow-up.

---

## 4. Original decision and current use

### Original decision: defer universal adoption

- The comparison gained one pass and lost 22, so it favored keeping the then-default behavior.
- The original decision referred to an earlier search NDCG of 0.857. Keep that score tied to its evaluation. See §2 for the reranker results by condition. Review re-embedding decisions using the [re-embedding policy](../standards/reembedding_policy.md).
- §5.3 records S5-02 as a known limitation.

### Current defaults and search path

The 15 validation scripts declare the following `Config.use_rerank` defaults.

| Search validation | RAN1–5 default |
|-------------------|----------------|
| Phase-7 TS search | `False` |
| Phase-8 CR search | `True` |
| Phase-9 TR search | `False` |

This is a Python `Config` field. The representative Phase-7 and Phase-8 commands do not accept a `--rerank` flag. Phase 8 calls shared `cr_tdoc_ranking.py` and `cr_search_adapter.py`, which retain separate dense retrieval and cross-encoder scores. Model and device defaults follow `RERANKER_MODEL` and `RERANKER_DEVICE` in `reranker_module.py`.

The module remains available for future query classification, BGE fine-tuning, or alternative reranker comparisons.

---

## 5. Historical change record

### 5.1 Code changes at the time

- Added `scripts/common/llm_quality/reranker_module.py` for BGE reranking and RRF, best_rank, and union modes.
- Added `--rerank` and `--rerank-retrieve-k` to `scripts/common/cq/data-quality/llm_relevance_eval.py`.
- Added optional reranking with default OFF to 15 `scripts/tsg/RAN/formal/RAN*/phase-{7,8,9}/validation/01_validate_search.py` scripts.
- The record also listed four changes to `scripts/tsg/RAN/formal/RAN{2,3,4}/phase-8/validation/01_validate_search.py` for K-3 filtering and parent fallback, an independent change.

### 5.2 Recorded CQ results with reranking disabled (per-WG files in logs/tsg/RAN/formal/{WG}/phase-{7,8,9}/cq_search_results.json)

| WG/Phase | Result |
|----------|--------|
| Phase-7 | 100% / 100% / 100% / 100% / 100% (all five regained baseline) |
| Phase-8 | 49/50, 39/42, 5/5, 5/5, 6/6 |
| Phase-9 | Baseline retained. Rerun separately if needed. |

### 5.3 Known limitations

- **S5-02 (RAN1 Phase-8).** For the HARQ-ACK sub-codebook query, the bi-encoder ranked R1-2504972 at 142 (outside the top 50). The cross-encoder advanced it to rank 3 but regressed other cases. Future evaluations should predefine question intent, independent relevance evidence, and the candidate set.
- **S5-01 (RAN1 Phase-8).** The generic phrase "changes to section 5.2.1.1" was ambiguous. It passed in the recorded baseline and failed with the reranker.

See §3.1 and §3.2 for ranks and fusion results.

---

## 6. Follow-up options

| ID | Work | Priority |
|:-:|------|:-:|
| R1 | Classify specific and generic queries to choose modes | P2 |
| R2 | Fine-tune the BGE reranker on 3GPP-domain training data | P3 |
| R3 | Recheck S5-02 question intent and independent relevance evidence | P1 |
| R4 | Compare local reranker alternatives under the same conditions | P3 |
| R5 | Normalize scores and evaluate weighted hybrid scoring (α × bi + β × ce) with a grid search | P3 |
| R6 | Review S5-01 relevance criteria and independent label selection | P1 |

---

## 7. Conclusion

> In the earlier five-WG, three-phase evaluation, BGE reranking improved the expected rank for RAN1 S5-02. The comparison recorded 22 regressions.
> The original decision deferred universal adoption. See §4 for current defaults and search paths.
> S5-02 remained a documented known limitation.
> RAN4 Phase 8 was revalidated at 5/5. Other WG and phase results are in §5.2, with some Phase-8 WGs below 100%.
