# TSG_RAN Phase-9: TR Section VectorDB Construction + 검증

## 개요

TSG_RAN 연구 보고서(study TR) 10종의 **절 본문**을 그 절이 속한 TR 제목 · 절 제목과 함께 임베딩해 Qdrant 컬렉션 `tsgran_tr_sections` 에 넣고 의미검색을 제공한다. Phase-5 Neo4j(`TechnicalReport` 노드, bolt 7692)와는 `trNumber` 로 잇는다. 이 Phase 는 세 단계다.

1. 절 본문을 잘라(청킹) 적재한다.
2. 설계 CQ 로 검색이 맞는 절을 찾는지 확인한다.
3. Neo4j 와 Qdrant 가 같은 TR 10종을 가리키는지 대조한다.

## 데이터 소스

| 소스 | 형태 | 용도 |
|------|------|------|
| TR docx (10종, `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/`) | 정형 (Heading 스타일) | 절 본문 추출 · 청킹 |
| Phase-5 Neo4j (7692) | 정형 | `trNumber` 로 release · status 연결 |

## 작업 단계

```
TSG_RAN Phase-9: TR Section VectorDB
├── Step-1: TR 파싱과 청킹
│   └── 절 본문 추출 + 청킹 (아주 긴 절은 나눔)        → 506 청크
│
├── Step-2: Qdrant 적재
│   └── 임베딩 + tsgran_tr_sections 적재               → 507 포인트 (재파싱 전 적재)
│
└── Step-3: 검증
    ├── 01: CQ 의미검색 (active 29) + 적재 무결성 검사
    └── 02: Neo4j ↔ Qdrant 대조 (trNumber 집합 · 청크 ID · 본문)
```

이 문서의 수치는 저장된 실행·대조 기록이다. 당시 Qdrant 컬렉션은 재파싱 전 결과를 담고 있었다. 아래 「기록된 재파싱 후 상태」에서 관측 범위를 설명한다.

## 문서 구조

```
docs/tsg/RAN/formal/TSG_RAN/phase-9/
├── README.md                  # 이 문서
├── step1_tr_parsing.md        # Step-1 (절 청킹)
├── step2_qdrant_loading.md    # Step-2 (임베딩 + 적재)
├── step3_validation.md        # Step-3 (CQ 검증 + Neo4j ↔ Qdrant 대조)
└── design-spec/
    └── tr_vectordb_spec.md    # 설계 문서 (payload 스키마 · 임베딩 · CQ 검증 기준 · 한계)

scripts/tsg/RAN/formal/TSG_RAN/phase-9/
├── tr-parser/01_parse_tr_chunks.py     # 절 본문 추출 + 청킹
├── qdrant/01_load_qdrant.py            # 임베딩 + tsgran_tr_sections 적재
└── validation/
    ├── 01_validate_search.py           # CQ 채점 + 적재 무결성 검사
    └── 02_kg_vdb_crosscheck.py         # Neo4j ↔ Qdrant trNumber 집합 대조

vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json   # 파싱 결과
vectordb/parsed/tr/TSG_RAN/parse_summary.json       # 파싱 요약
logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json           # 설계 CQ 데이터셋 (정본)
logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_search_results.json         # CQ 검증 결과
logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json         # Neo4j ↔ Qdrant 대조 결과
logs/tsg/RAN/formal/TSG_RAN/phase-9/01_parse_tr_chunks.log         # 파싱 로그
```

## 파싱 결과 (`parse_summary.json`)

| TR | 절 | 빈 절 제외 | 상위 절 제외 | 청크 대상 | 아주 긴 절 | 청크 | Annex | Introduction |
|----|-----:|-----:|-----:|-----:|-----:|-----:|-----:|-----:|
| 38.805 | 25 | 0 | 11 | 14 | 0 | 14 | 0 | 1 |
| 38.807 | 48 | 1 | 6 | 41 | 0 | 41 | 0 | 0 |
| 38.811 | 152 | 0 | 37 | 115 | 1 | 130 | 2 | 0 |
| 38.845 | 13 | 0 | 2 | 11 | 0 | 11 | 1 | 0 |
| 38.848 | 46 | 0 | 9 | 37 | 0 | 37 | 1 | 1 |
| 38.882 | 13 | 0 | 2 | 11 | 0 | 11 | 5 | 0 |
| 38.893 | 11 | 0 | 2 | 9 | 0 | 9 | 0 | 1 |
| 38.912 | 156 | 0 | 32 | 124 | 0 | 124 | 1 | 0 |
| 38.913 | 83 | 8 | 9 | 66 | 0 | 66 | 0 | 0 |
| 38.914 | 69 | 0 | 6 | 63 | 0 | 63 | 0 | 1 |
| **합계** | **616** | **9** | **116** | **491** | **1** | **506** | **10** | **4** |

- 「빈 절」은 본문이 없는 절, 「상위 절」은 하위 절만 묶고 자기 본문이 없는 절(Container)이다. 둘을 합쳐 125개를 뺐다.
- 「아주 긴 절」은 10,000 토큰을 넘는 절이다. 38.811 에 하나 있고, 2,000 토큰 단위로 나눠서 청크 대상 115개가 청크 130개가 됐다.
- 청크 506개의 `chunkId` 는 모두 다르다(중복 0).

## Qdrant 적재

| 항목 | 값 |
|------|-----|
| 컬렉션 | `tsgran_tr_sections` |
| 포인트 수 | 507 (재파싱 전 파싱 청크 수. 기록된 재파싱 청크 506 과 다르다) |
| 임베딩 모델 | `BAAI/bge-m3` (1024차원, cosine, 이 호스트의 GPU) |
| 임베딩 텍스트 | `3GPP TR {trNumber}: {TR 제목}` · `{절 번호} {절 제목}` · 본문 (payload `text` 는 본문 원문) |
| 서로 다른 trNumber | 10 |

## 검증 결과

### Step-3 ①: CQ 의미검색

설계 CQ 데이터셋(`cq_test_dataset.json`, active 29 · 보류 7)으로 검색을 채점한다. 기대 절(`expected_sections`)은 임베딩 검색 결과가 아니라 절 **제목** 구조에서 정했다. 검색 결과를 정답으로 쓰면 스스로를 채점하는 셈이 되기 때문이다.

채점 방식(`match_mode`)은 다음과 같다.

- `prefix`: 상위 `recall_at`(기본 10)개 결과에서 기대 절을 찾은 비율이 0.5 이상이면 PASS
- `exact_any`: 기대 절 가운데 하나라도 결과에 그대로 있으면 PASS
- `filter_check`: 결과가 1건 이상이고 모두 필터 조건을 만족하면 PASS. 결과가 0건이면 필터를 시험하지 못한 것이므로 FAIL
- `noise_check`: 결과가 없거나 최고 점수가 `max_score`(없으면 0.3) 미만이면 PASS, 아니면 WARN
- 검색어가 빈 CQ 는 검색하지 않고 SKIP 이다

| 분류 | CQ 수 | PASS | FAIL | WARN |
|----------|------:|-----:|-----:|-----:|
| 기술 키워드 (1) | 8 | 8 | 0 | 0 |
| TR + 키워드 (2) | 4 | 4 | 0 | 0 |
| Status · Release 필터 (3) | 3 | 3 | 0 | 0 |
| 한국어 질의 (7) | 4 | 4 | 0 | 0 |
| 메타데이터 필터 (F) | 4 | 4 | 0 | 0 |
| 경계 사례 (E) | 6 | 5 | 0 | 1 |
| **Active 합계** | **29** | **28** | **0** | **1** |
| 보류 (4 · 5 · 6 · kg_link · llm) | 7 | — | — | — |

위 표는 `cq_search_results.json` 에 남은 마지막 실행 결과로, 재파싱 전 파싱과 지금보다 느슨했던 채점 규칙에서 나왔다. 그때는 검색어가 빈 CQ-E-1 을 검색 없이 PASS 로 셌다. 저장된 결과를 지금 규칙으로 다시 판정하면 CQ-E-1 만 SKIP 으로 바뀌고 나머지는 그대로다(PASS 27 · SKIP 1 · WARN 1).

PASS 가 아닌 것은 CQ-E-4 한 건이다.

| CQ | 결과 | 내용 |
|---|---|---|
| **TSGTR-CQ-E-4** (잡음 질의 `!@#$%^&*()`) | WARN | 최고 점수 0.4000 (`38.912-8.3.2.1.1`), 기준은 `max_score` 0.4 미만 |

본문만 임베딩하던 때는 26/29 였고 CQ-1-2 · CQ-E-5 가 FAIL 이었다. 두 건이 바뀐 자리는 다음과 같다.

| CQ | 본문만 임베딩 | 제목을 붙여 임베딩 |
|---|---|---|
| **TSGTR-CQ-1-2** (ambient IoT 전력 소비 · 에너지 하베스팅) | FAIL — 기대 `38.848-5.1` 16위, 상위는 4.3 · 6.1.3 · A · 5.9 | PASS — `38.848-5.1` 4위(0.6738), 같은 주제의 6.1.1 「Device power consumption」 3위 |
| **TSGTR-CQ-E-5** (38.848 introduction · scope) | FAIL — Scope(`38.848-1`) 14위 | PASS — Scope 8위(0.4559), Introduction 18위 (`prefix` 기준 recall 0.5) |
| **TSGTR-CQ-E-4** (잡음 질의) | WARN — 최고 점수 0.4747 | WARN — 최고 점수 0.4000 |

- CQ-3-3(6G 시나리오 · 요구사항)은 원래 `status = Draft` 필터로 38.914 를 골랐다. 38.914 의 입력이 승인 판본(20.0.0)으로 바뀌어 TR 10종이 모두 Completed 가 되자 이 필터가 아무것도 고르지 못해 결과 0건으로 FAIL 이었다. 검색이 아니라 데이터셋의 전제가 낡은 것이므로, 기대 TR(38.914)은 그대로 두고 필터만 같은 TR 하나를 고르는 `release = Rel-20` 으로 바꿨다. Rel-20 TR 은 38.914 하나뿐이다(파싱 산출 청크의 `release` 값으로 확인).
- CQ-E-4 의 `max_score: 0.4` 는 예전 임베딩 공간(1536차원)의 점수 분포에서 잡은 값이다. 잡음 질의의 점수 바닥은 인코더마다 다르다. 한 CQ 를 통과시키려고 기준을 옮기지 않고, 필요하면 지금 공간의 잡음 분포를 재서 새로 정한다.
- CQ-1-2 · CQ-E-5 가 FAIL 이던 까닭은 인코더가 아니라 임베딩한 텍스트에 있었다. `38.848-5.1` 본문은 Device A/B/C 의 전력 목표값만 적고 「Ambient IoT」 · 「energy harvesting」 을 한 번도 쓰지 않는다. `38.848-1` 본문에는 「scope」 라는 낱말이 없다. 본문만 임베딩하면 그 절이 어느 TR 의 어떤 절인지가 벡터에 남지 않아, TR 의 주제나 절의 역할을 묻는 질의로 그 절을 검색하지 못한다. 기대 절 하나에 절 제목만 붙여 봤을 때는 0.01~0.02 오르는 데 그쳤다(`38.848-5.1` 0.595 → 0.610). 그래서 모든 청크에 TR 제목(Phase-5 인스턴스 `tr_ontology.jsonld` 의 `trTitle`)과 절 번호 · 제목을 붙여 다시 임베딩했다. 질의와 기대 절은 바꾸지 않았고, 바꾼 것은 적재기의 임베딩 텍스트뿐이다. 이 컬렉션은 답변 파이프라인의 의미검색 probe 가 그대로 읽으므로, 검증기만 좋아진 것이 아니라 실제 검색이 바뀐다.

**현행 종료 조건**: 적재 무결성 통과, active CQ와 실제 관측 존재, FAIL·UNKNOWN·SKIP 0건이면 0을 반환한다. WARN은 허용하며, 나머지는 결과를 저장하고 1을 반환한다.

**적재 무결성 검사**: 검증기는 먼저 포인트 수가 파싱 산출 청크 수(`vectordb/parsed/tr/TSG_RAN/*/chunks.json` 의 합)와 같은지, 모든 포인트의 payload 에 필수 필드 14개가 있는지 본다. 기대값은 코드에 적지 않고 파싱 산출물에서 읽으며, 표본이 아니라 모든 포인트를 훑는다. 마지막 실행에서는 507 / 507, 빠진 필드 0 으로 PASS 였다. 기록된 재파싱 결과는 506 청크여서 당시 507포인트와 개수가 달랐다.

#### 한국어 질의 개선 방향

한국어 질의 성능은 검증기가 아니라 실제 답변 파이프라인에서 다룬다. 상세는 [`english_canonical_retrieval.md`](../../../../../capability/answer/standards/english_canonical_retrieval.md).

- **기본 — 영어로 바꿔 검색.** corpus 와 임베딩 대상이 영어이므로, 어떤 언어의 질문이든 답변 세션이 검색 전에 영어로 옮겨 검색하고, 마지막 답변만 질문자의 언어로 쓴다. 다섯 WG 와 TSG_RAN 의 한국어 포함 CQ 59건에서 영어 검색어의 순위가 한국어 원문보다 나은 경우가 23건, 나쁜 경우가 8건이었다(상세 문서 §1.2).
- **보조 — 도메인 사전의 한국어 표기 참고.** 운영 `retrieve.py` 의 동의어 매처가 도메인 사전 항목의 `korean` 표기도 함께 읽어, 질문과 대응하는 사전 항목을 맥락으로 적는다. 검색 질의로는 쓰지 않는다.
- **측정 — 검증기는 원래 질의 그대로.** `01_validate_search.py` 는 질의를 번역하거나 사전으로 늘리지 않고 Qdrant 에 그대로 보낸다. 인코더 자체의 한국어 검색 능력을 재기 위해서다.

보조 경로의 회귀 테스트는 `scripts/capability/answer/answer_pipeline/test_retrieve.py` 에 있다.

### Step-3 ②: Neo4j ↔ Qdrant 대조

`02_kg_vdb_crosscheck.py` 는 `tsgran_tr_sections` 의 서로 다른 `trNumber` 집합과 Neo4j `TechnicalReport.trNumber` 집합이 같은지, 포인트의 청크 ID · 본문이 파싱 결과와 같은지 본다. 결과는 `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json` 에 남는다. 저장된 결과는 재파싱 전의 PASS 다.

당시 Qdrant 와 파싱을 읽어 같은 대조를 했을 때(파일은 쓰지 않았다) TR 번호 집합은 10개로 같지만, 당시 재파싱에 없는 포인트가 1개(`38.811-6.7.2-017`)이고 본문이 다른 청크가 119개라 FAIL 이다.

### 기록된 재파싱 후 상태

당시 TR 파싱을 다시 한 뒤 Qdrant 를 다시 적재하지 않았다. 그래서 컬렉션은 재파싱 전의 507 청크를 담고 있고, 당시 재파싱(506 청크)과 다음이 다르다.

- 38.811 의 아주 긴 절 6.7.2 가 17개에서 16개로 나뉘어, 포인트 `38.811-6.7.2-017` 이 지금 파싱에 없다
- 본문이 다른 청크가 119개다

현행 적재기(`01_load_qdrant.py`)의 기본 경로는 같은 청크 ID를 덮어쓰고 파싱에서 사라진 포인트를 경고한다. `--resume`은 ID 존재만 확인하므로 본문·payload 변경을 별도로 대조해야 한다. `--recreate`의 새 세대 완결 후 정리와 벡터 설정별 교체 절차는 [Step-2](step2_qdrant_loading.md#다시-적재할-때)에 설명한다. 위의 CQ 결과와 대조 결과는 모두 재파싱 전 상태에서 나온 값이다.

## 핵심 설계 결정

### 기대 절은 절 제목에서 정한다

검색 결과를 정답으로 쓰지 않기 위해, CQ 의 기대 절은 절 제목 · 구조라는 별도 신호에서 정하고 「그 절을 의미검색이 찾는가」를 시험한다.

### 검증 결과를 맞추려고 고치지 않는다

통과시키려고 질의를 바꾸거나 기준 점수를 옮기면 시험에 맞춘 것이지 검색이 좋아진 것이 아니다. 그래서 FAIL · WARN 은 그대로 두고 근거와 함께 이 README 에 남긴다. 한국어 질의의 개선은 검증기가 아니라 답변 파이프라인에서 한다.

CQ-1-2 · CQ-E-5 를 고친 것은 이 원칙의 예외가 아니다. 질의 · 기대 절 · 기준 점수는 그대로 두고 컬렉션에 넣는 임베딩 텍스트를 바꿨고, 그 컬렉션은 답변 파이프라인이 그대로 읽는다. 검증기만 통과하는 변경이 아니라 실제 검색이 달라지는 변경이다.

### 임베딩 텍스트에 TR 제목과 절 제목을 붙인다

절 본문만으로는 그 절이 어느 TR 의 어떤 절인지 알 수 없는 경우가 있다. TR 제목은 Phase-5 인스턴스(`tr_ontology.jsonld`)에서 읽어 Neo4j 와 같은 값을 쓰고, payload `text` 에는 본문 원문만 둔다. 그래서 KG ↔ VDB 대조의 본문 비교는 그대로 성립한다.

### Neo4j ↔ Qdrant 는 trNumber 집합으로 대조한다

Neo4j 에 Section 노드가 없어서(Phase-5 설계) 대조 단위는 TR 번호다. 두 저장소의 TR 번호 집합이 같은지로 같은 TR 을 가리키는지 확인한다.

## 관련 문서

- [설계 문서: TR Section VectorDB](design-spec/tr_vectordb_spec.md)
- [Step-1: TR Parsing & Chunking](step1_tr_parsing.md)
- [Step-2: Qdrant Loading](step2_qdrant_loading.md)
- [Step-3: Validation](step3_validation.md)
- [Phase-5: TR Ontology (Neo4j 구조, trNumber 연결)](../phase-5/README.md)
