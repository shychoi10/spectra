# Reranker 비교 기록과 현행 설정

**범위**: Phase-7/8/9 × 5 WG의 기존 reranker 비교 기록
**당시 결정**: 전체 기본 적용을 보류하고 선택 사용 코드를 유지했다.
**현행 설정**: 5 WG의 Phase-8 `Config.use_rerank`는 `True`, Phase-7/9는 `False`다. 아래 수치는 당시 비교 결과이며, 현재 Phase-8 공통 검색 경로의 평가와 구분한다.

---

## 1. 시도한 reranker 모델

| 모델 | 기록에서의 용도 |
|------|------|
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | 비교 모델 |
| `BAAI/bge-reranker-base` | 비교 모델·공통 모듈 기본값 |

---

## 2. A/B 측정 결과

### 2.1 RAN1 Phase-8 NDCG@10 평가
| 설정 | NDCG@10 | semantic_pass |
|------|--------:|--------------:|
| Baseline (no rerank) | **0.8744** | 50/55 (90.9%) |
| ms-marco rerank | 0.8513 | 48/55 (87.3%) |
| BGE rerank | 0.8809 | 48/55 (87.3%) |

→ Baseline 대비 BGE의 NDCG는 +0.0065, semantic_pass는 50/55에서 48/55로 2건 감소했다. ms-marco와 BGE의 semantic_pass는 같다.

### 2.2 RAN1 Phase-8 CQ 결과 (BGE-reranker)
- S5-01 NDCG = **1.000** (PASS)
- S5-02 NDCG = **1.000** (PASS, 원래 FAIL이었음)
- Phase B: **50/50 PASS** (이전 49/50)

→ 이 RAN1 Phase-8 실행에서 Phase B의 50개 CQ가 모두 통과했다.

### 2.3 5 WG × Phase 7/8/9 전수 적용 결과 (BGE-reranker)

| WG/Phase | BEFORE | AFTER (BGE) | Δ |
|----------|--------|-------------|--:|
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

**총 영향**: +1 (S5-02 fix) vs **-22 (회귀)**

---

## 3. 회귀 원인 분석

당시 입력·정답 선정·순위 변화가 함께 결과에 영향을 주었다. 아래 사례는 기대 문서의 순위 변화를 보여준다.
이 기록만으로 모델의 학습 특성이나 특정 도메인 전체의 성능을 원인으로 확정하지 않는다.

### 3.1 사례 증거 — S5-01(generic) vs S5-02(specific)

기대 문서의 순위 변화를 사례별로 기록한 측정이다. 두 케이스 모두 RAN1 Phase-8(CR Vector DB) 시나리오 5.

**S5-01 케이스 정의**

| 항목 | 값 |
|------|-----|
| Query | `"changes to section 5.2.1.1"` |
| Filter | `clausesAffected=5.2.1.1`, `specNumber=38.214` |
| Expected | R1-2504992, R1-2504993, R1-2504997 |
| Match mode | `contains_any` (top-K 중 expected 하나라도 있으면 PASS) |
| Top-K | 10 |

**Bi-encoder only** — top-10 chunks: R1-2005164(0.5607), R1-1907964(0.4988), R1-2308743(0.4769),
R1-2504999(0.4762), R1-1913655(0.4685), R1-2007468(0.4670), R1-2308718(0.4665),
**R1-2504997(0.4655)** ←★, R1-2401898(0.4631), R1-2506671(0.4629).
R1-2504997 이 rank 8 → `contains_any` 만족 → **PASS**.

**Cross-encoder rerank** — expected 의 cross-encoder rank: R1-2504993=13, R1-2504997=24, R1-2504992=26.
top-10 에 expected 없음 → **FAIL**.

**대조 (S5-02 — specific query)** — query `"HARQ-ACK sub-codebook DCI format 1_3 multi-PDSCH unicast"`
는 bi-encoder rank 142 → cross-encoder rank 3으로 개선됐다. 이 사례에서는 구체적인 기술
검색어를 사용했을 때 기대 문서의 순위가 높아졌다.

**해석**: 이 일반형 검색어에서는 cross-encoder 적용 후 기대 문서가 상위 10개 밖으로 이동했다.
구체적인 기술 용어를 포함한 S5-02에서는 기대 문서 순위가 높아졌다. 후속 비교는 검색어·후보 범위·정답 선정
조건을 함께 고정해 수행한다.

### 3.2 융합 모드 5종 × 두 케이스

| 모드 | S5-01 | S5-02 |
|------|:-:|:-:|
| Bi-encoder only | **PASS** | FAIL |
| Cross-encoder only (rerank_only) | FAIL | **PASS** |
| Best-rank (min(bi_rank, ce_rank)) | FAIL | FAIL |
| RRF (Reciprocal Rank Fusion) | PASS | FAIL |
| Union (top-K bi ∪ top-K ce) | FAIL | PASS |

**비교한 다섯 모드에서는 두 사례가 동시에 PASS한 설정이 없었다.** 쿼리 유형별 모드 선택은 §6 R1의 후속 검토 항목이다.

---

## 4. 당시 결정과 현행 적용

### 당시 결정 — 전체 기본 적용 보류

**근거**:
- 정확성 최우선 원칙: 1개 PASS (+1) 위해 22개 회귀 (-22)는 명백한 손실
- 당시 결정에 인용된 기존 검색 평가값은 NDCG 0.857이었다. 이 값은 해당 평가의 수치로 보존하며, reranker 비교의 조건별 결과는 §2를 따른다. 재임베딩 여부는 [재임베딩 정책](../standards/reembedding_policy.md)의 선별 검토 절차로 판단한다.
- S5-02 1건은 §5.3 에 Known Limitation 으로 등재

### 현재 설정과 실행 경로

15개 검증기의 `Config.use_rerank` 선언은 다음과 같다.

| 검증 경로 | RAN1~5 기본값 |
|---|---|
| Phase-7 TS 검색 | `False` |
| Phase-8 CR 검색 | `True` |
| Phase-9 TR 검색 | `False` |

설정 이름은 Python의 `Config` 필드다. 대표 Phase-7/8 CLI에는 `--rerank` 옵션이 없으므로 해당 필드를 CLI 옵션으로 해석하지 않는다.
Phase-8은 공통 `cr_tdoc_ranking.py` → `cr_search_adapter.py` 경로로 검색하며, 실제 밀집검색 점수와 cross-encoder 점수를 구분해 기록한다.
모델 기본값과 장치는 `reranker_module.py`의 `RERANKER_MODEL`·`RERANKER_DEVICE`를 따른다.

→ 향후 query 분류기, BGE fine-tune, 또는 신규 reranker 모델 시도 시 즉시 활용 가능.

---

## 5. 당시 적용 기록

### 5.1 코드 변경
- `scripts/common/llm_quality/reranker_module.py` 신규 (BGE-reranker, RRF/best_rank/union 모드 지원)
- `scripts/common/cq/data-quality/llm_relevance_eval.py` reranker 옵션 추가 (--rerank, --rerank-retrieve-k)
- 15 × `scripts/tsg/RAN/formal/RAN*/phase-{7,8,9}/validation/01_validate_search.py` reranker 옵션 추가 (default OFF)
- 4 × `scripts/tsg/RAN/formal/RAN{2,3,4}/phase-8/validation/01_validate_search.py` K-3 in-scope filter + parent fallback (별건)

### 5.2 CQ 결과 (Reranker OFF, 당시 측정값. WG별 결과 파일은 `logs/tsg/RAN/formal/{WG}/phase-{7,8,9}/cq_search_results.json`)
| WG/Phase | 결과 |
|----------|------|
| Phase-7 | 100% / 100% / 100% / 100% / 100% (5 WG 모두 baseline 회복) |
| Phase-8 | 49/50, 39/42, 5/5, 5/5, 6/6 |
| Phase-9 | (baseline 유지 — 별도 재실행 필요 시) |

### 5.3 Known Limitations
- **S5-02 (RAN1 Phase-8)**: HARQ-ACK sub-codebook query에서 R1-2504972가 bi-encoder rank 142 (top-50 밖). Cross-encoder는 rank 3으로 끌어올리지만 다른 회귀 유발. 후속 평가는 질문 의도·독립 정답 근거·후보 범위를 먼저 고정해 수행한다.
- **S5-01 (RAN1 Phase-8)**: Generic phrasal query "changes to section 5.2.1.1"의 의미 모호성. Reranker 채택 시 FAIL되는 케이스 (당시 baseline은 PASS).

두 케이스의 rank 단위 측정과 융합 모드 비교는 §3.1 · §3.2.

---

## 6. 향후 작업 (별건)

| ID | 항목 | 우선순위 |
|:-:|------|:-:|
| R1 | Query 분류기 (specific vs generic) → mode 적응 | P2 |
| R2 | BGE-reranker fine-tune (3GPP 도메인 학습 데이터) | P3 |
| R3 | S5-02 질문 의도·독립 정답 근거 재검토 | P1 |
| R4 | 로컬 reranker 대안의 동일 조건 비교 | P3 |
| R5 | Hybrid scoring — score 정규화 후 가중 결합(α × bi + β × ce) + 가중치 그리드 서치 | P3 |
| R6 | S5-01 관련성 기준·독립 정답 선정 절차 검토 | P1 |

---

## 7. 결론

> 기존 5 WG × 3 Phase 평가에서 BGE-reranker는 RAN1 S5-02의 기대 문서 순위를 높였고, 전체 비교에서는 22개 회귀가 기록됐다.
> 당시에는 전체 기본 적용을 보류했다. 현행 기본값과 검색 경로는 §4를 따른다.
> 1건의 S5-02 FAIL은 Known Limit으로 문서화.
> RAN4 Phase-8 은 5/5 로 재검증했다(나머지 WG·Phase 값은 §5.2, Phase-8 은 100% 가 아닌 WG 가 있다).
