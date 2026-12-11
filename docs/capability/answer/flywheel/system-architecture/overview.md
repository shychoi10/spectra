# 질의응답 시스템의 구성과 개선 흐름

SPECTRA는 **공식 자료 → 로컬 KG·VDB → 근거 검색 → 승인 에이전트의 답변 → 검사·독립 검토**를
연결합니다. 이 문서는 각 구성의 역할과, 피드백을 어디에 반영할지 안내합니다.

처음 설치하고 질문하려면 [작업 시작 안내](../../../../common/process/internal_agent_workflow.md)와
[사용자 매뉴얼](../../../../common/process/internal_user_manual.md)을 먼저 읽으세요.
개선 주기의 진행 방법은 [개선 주기 안내](../README.md)에 있습니다.

## 현재 배포본에서 각 구성이 맡는 일

| 구성 | 역할 | 자세한 안내 |
|---|---|---|
| 수집·구축 | 각 PC에서 선택한 공식 원문을 받아 파싱하고 KG·VDB를 구축합니다 | [설치 안내](../../../../common/process/internal_install_guide.md) |
| 온톨로지·설정 | 클래스·속성·관계, 기능 카탈로그와 검색 어휘를 정의합니다 | [온톨로지 안내](../../../../common/process/internal_ontology_guide.md) |
| 검색·답변 | 스크립트가 근거와 식별정보를 모으고, 승인된 Claude Code·Codex가 원문을 읽어 답변을 작성합니다 | [질의응답 안내](../../README.md)와 [에이전트 연결](../../../../common/process/internal_agent_guide.md) |
| 검사·개선 | 검색 기록·인용·답변 해시를 대조하고 독립 검토의 피드백을 규칙·코드·검사에 반영합니다 | [개선 절차](../process/flywheel-process.md) |

임베딩은 [현재 모델 프로필](../../../../common/process/internal_embedding_guide.md)의 로컬 인코더를
사용합니다. 데이터 범위·모델·컬렉션과 기능 완료 상태는 각 PC의 실제 구축·실행 결과로 확인합니다.
기능 기획과 보고서도 같은 기반의 활용 예시이며, [개인 기능 확장 절차](../../../../common/process/internal_agent_workflow.md#7-제공된-예시에서-자신의-기능으로-발전시킨다)에
따라 새로운 분석이나 스킬을 연결할 수 있습니다.

## 개발 당시의 구조와 설계 기록

아래 기록은 **1차 개선 주기 종료 시점**의 구조·수치·실행 경로를 보존합니다.
기록 안의 ‘현재’·‘다음 주기’는 당시 시점을 뜻합니다. 새 설치의 실행 순서와 모델·데이터
범위는 위 안내에서 확인합니다.

<details>
<summary>1차 개선 주기의 구조도·데이터 흐름·측정값·후속 설계 후보</summary>

# Autonomous Flywheel — System Architecture Overview

본 문서는 SPECTRA의 답변 시스템 + 자율 진화 layer 구조. **1차 cycle 종료 시점 스냅샷**이다.

> ⚠️ **현재 상태는 [README.md](../README.md) 참조**: 본 문서의 수치(v2.0+v2.1 / 10 audit tools / 20 features / 100 Feature 노드 등)는 cycle-01 기준이며, 이후 cycle-03에서 **Ontology v3.0 / 12 audit tools / 22 features / 110 Feature 노드**로 진화함. Layer 구조 개념은 유효하나 수치는 README의 누적 baseline이 정본.

---

## 1. Layer 구조

```
┌──────────────────────────────────────────────────────────────────────┐
│ Layer 6: External Validation (표준 엔지니어 spot-check)              │ ← cycle ⑧
│ ─────────────────────────────────────────────────────────────────── │
│ Layer 5: Audit infrastructure (10 audit tools)                        │ ← cycle ⑤⑦
│ ─────────────────────────────────────────────────────────────────── │
│ Layer 4: Answer system (Claude LLM 직접)                            │ ← cycle ④
│   ├─ system_prompt                                                   │
│   ├─ generate_answer (Phase D pipeline)                          │
│   ├─ retrieve (vocab + Feature catalog + cross-WG)               │
│   └─ catalog_helpers (IE/section/cap enum)                          │
│ ─────────────────────────────────────────────────────────────────── │
│ Layer 3: Ontology + Knowledge (v2.0 + v2.1)                         │ ← cycle ③
│   ├─ tdoc-ontology.ttl (6 신규 클래스)                                │
│   ├─ tdoc-ontology-shapes.ttl (SHACL)                               │
│   ├─ feature_catalog.yaml (20 verified)                             │
│   ├─ domain_synonyms (BASE + 5 RAN, 216 capability_aliases)         │
│   └─ Q_CONFIG (Q1-Q4 cross-WG seed)                                 │
│ ─────────────────────────────────────────────────────────────────── │
│ Layer 2: KG + Vector Store                                           │ ← (5 RAN 기반)
│   ├─ Qdrant (48,399 classified chunks)                              │
│   └─ Neo4j 5 RAN (51,135 v2 labels + 100 :Feature nodes)            │
│ ─────────────────────────────────────────────────────────────────── │
│ Layer 1: Raw data (5 RAN docs/tsg/RAN/formal/RAN1-5/ × Phase 0-11)       │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 2. 답변 시스템 데이터 흐름

```
Question (e.g., "Rel-16 eType-II codebook")
  │
  ▼
┌──────────────────────────────────────────────────┐
│ generate_answer.build_v3_retrieval_log()      │
│   1. v2 base retrieval log load                   │
│   2. search_with_catalog_enum:                    │
│      - IE prefixes (Q_CONFIG.ie_prefixes)         │
│      - section_prefixes (cross-WG, Rule 23)       │
│      - capability_patterns                         │
│   3. infer_chapter_topic (spec_chapter_map)       │
│   4. build_vocab_snapshot:                        │
│      - identify_activated_groups (synonyms)       │
│      - expand_query_with_synonyms                 │
│      - identify_relevant_features (Feature catalog)│
│      - vocab_gaps disclosure                      │
└──────────────────────────────────────────────────┘
  │
  ▼ v3_log + _domain_vocab + matched_features
┌──────────────────────────────────────────────────┐
│ system_prompt + v3_log                           │
│  → Claude 세션 (LLM 역할)                         │
│  → 답변 markdown + audit trail                   │
└──────────────────────────────────────────────────┘
  │
  ▼
┌──────────────────────────────────────────────────┐
│ Auto audit (audit_answer.py)                     │
│ Self-eval (6-axis + defect coverage)             │
└──────────────────────────────────────────────────┘
  │
  ▼ docs/capability/answer/evaluation/answers/spectra_v{N}_{label}/
External validation (cycle ⑧)
```

---

## 3. 시스템 진화 — Layer 깊어짐 (cycle 누적 효과)

cycle 마다 결함 유형에 대응하는 시스템 구성 요소(규칙·검사 도구·온톨로지 등)를 추가한 기록:

| Cycle | 추가된 시스템 layer | 누적 영향 |
|---|---|---|
| Pre-cycle (v1.0) | 기본 답변 시스템 (Rule 1-12) | 단일 layer |
| 1차 cycle (Q1-Q3) | v2.0+v2.1 ontology / SHACL / 사전 / Feature catalog / Rule 13-24 / 10 audit tools | **6 layer 추가** |
| 2차 cycle (Q4+ 예정) | 다음 cycle에 결정 — 새 결함 type → 새 layer | (추가) |

→ 결함을 답변 한 건에서 고치고 끝내지 않고, 그 유형에 대응하는 구성 요소를 규칙·검사·온톨로지 같은 시스템 층에 추가한다. 다음 cycle 은 그 추가분이 들어간 상태에서 시작한다.

---

## 4. Autonomous 원칙

cycle 단계별 수행 주체와 외부 의존 여부:

| 작업 | 외부 의존? |
|---|---|
| 답변 생성 (cycle ④) | **Claude Code 세션** — 외부 LLM API 를 쓰지 않는다 (AGENTS.md §1.2) |
| 결함 진단 (cycle ②) | Claude 자체 (5-phase α/β/γ/δ/ε 패턴) |
| 시스템 fix (cycle ③) | Claude 자체 (코드 + 데이터 + ontology) |
| 답변 audit (cycle ⑤) | 10 audit 도구 자동 (Rule 기반) |
| 정합 update (cycle ⑦) | `audit_docs_consistency.py` 자동 |
| **외부 의존만은 유지** | **표준 엔지니어 spot-check (cycle ⑧)** — Claude self-bias 한계 |

→ 8 단계 중 7 단계가 autonomous. cycle ⑧만 외부 input 필요 (self-bias 통제 위해 의도적 유지).

---

## 5. Self-bias 통제 메커니즘

Claude가 답변 + 평가 + 진화 모두 수행 = self-bias 강함. 시스템적 통제:

1. **self-bias 표지는 audit trail 에만 둔다** (system_prompt Rule 24 — 답변 본문에는 노출 금지, `audit_answer.py` 가 양쪽을 검사)
2. **Audit 도구는 Claude 외부 logic** (Rule grep, retrieval cross-check, baseline 회귀 등 — Claude 판단 X)
3. **Feature catalog 100% retrieval cross-check** (`validate_feature_catalog.py`) — Claude curation의 self-bias를 Qdrant 실측으로 통제
4. **외부 검수 cycle ⑧ 의무** — ground truth는 표준 엔지니어
5. **6-axis self-score는 ground truth 아님** (메모리 `feedback_accuracy_denominator_inflation`)

---

## 6. Future evolution 방향 (다음 cycle 후보)

| 영역 | 의미 |
|---|---|
| BM25 hybrid indexing | semantic + keyword 혼합 검색 — D6 결함 |
| RAN별 spec body deep alias 확장 | F-2.1 본격 (현재 시범 30 group) |
| Verifier loop 활성화 | 답변 자동 cross-check — 외부 LLM 호출 없이 Claude 세션이 직접 한다(§1.2). Stage 2 |
| Q5+ 새 use case 추가 | 새 결함 type → 새 system layer |

본 영역은 다음 cycle ② 단계에서 표준 엔지니어 피드백 또는 자체 진단으로 활성화.

</details>
