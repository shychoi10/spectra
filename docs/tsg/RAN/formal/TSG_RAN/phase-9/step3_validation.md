# TSG_RAN Phase-9 Step-3: Validation

검증기는 둘이다. ① 설계 CQ 로 의미검색을 채점하고 그 전에 적재 무결성을 검사한다. ② Neo4j · Qdrant · 파싱 결과를 대조한다.

## ① CQ 의미검색 — `01_validate_search.py`

### 설계 CQ 데이터셋

- 정본: `logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json` (active 29 + 보류 7 = 36).
- `expected_sections` 는 절 **제목** 구조에서 정했다. 임베딩 검색 결과를 정답으로 쓰면 검색이 스스로를 채점하게 된다.
- 보류 7건: scenario_4/5/6(TRImpact · TR 간 참조 · DB 간 질의), kg_link(②가 대신 본다), llm(답변 합성).

### 판정 규칙

| match_mode | 판정 |
|---|---|
| `prefix` | 상위 `recall_at`(기본 10)개 결과의 `trSectionId`가 기대 ID와 같거나 그 뒤에 `.`·`-`로 이어지는 하위 ID이면 맞힌 것으로 센다. 기대 절·검색 결과가 있고 맞힌 기대 절 비율이 0.5 이상이면 PASS |
| `exact_any` | 기대 절 가운데 하나라도 결과에 그대로 있으면 PASS |
| `filter_check` | 결과가 1건 이상이고 모두 필터 조건을 만족하면 PASS. 결과가 0건이면 필터를 시험하지 못한 것이라 FAIL |
| `noise_check` | 결과가 없거나 최고 점수가 `max_score`(없으면 0.3) 미만이면 PASS, 아니면 WARN |
| `none` | SKIP |

검색어가 빈 CQ 는 검색하지 않고 SKIP 이다.

Qdrant 나 임베딩 모델 초기화 실패는 종료 코드 1로 멈춘다. 현행 정상 실행 경로는 결과를 저장한 뒤 적재 무결성 통과·active CQ와 실제 관측 존재·FAIL/UNKNOWN/SKIP 0건이면 0, 그 외에는 1을 반환한다. WARN은 허용한다.

### 적재 무결성 검사

채점 전에 다음을 본다.

- 파싱 청크 수가 1개 이상이고 포인트 수가 파싱 청크 수(`vectordb/parsed/tr/TSG_RAN/*/chunks.json` 의 합)와 같은가. 기대값은 코드에 적지 않고 파싱 산출물에서 읽는다.
- 모든 포인트의 payload 에 필수 14필드(`chunkId` · `trSectionId` · `trNumber` · `sectionNumber` · `sectionTitle` · `level` · `release` · `status` · `isAnnex` · `sourceFile` · `chunkIndex` · `totalChunks` · `text` · `tokenCount`)가 있는가. 표본이 아니라 모든 포인트를 훑는다.

전수 scroll 수와 포인트 수도 같아야 한다. 검사에 걸려도 채점은 이어서 하고, 결과 파일의 `integrityGate` 에 남긴다.

### 결과 (`cq_search_results.json`)

아래는 저장된 마지막 실행 결과다. 재파싱 전의 파싱과 지금보다 느슨했던 규칙에서 나왔다.

| 카테고리 | CQ | PASS | FAIL | WARN |
|---|---:|---:|---:|---:|
| scenario_1 (키워드) | 8 | 8 | 0 | 0 |
| scenario_2 (TR + 키워드) | 4 | 4 | 0 | 0 |
| scenario_3 (release · status 필터) | 3 | 3 | 0 | 0 |
| scenario_7 (한국어) | 4 | 4 | 0 | 0 |
| filter (필터) | 4 | 4 | 0 | 0 |
| edge (경계 사례) | 6 | 5 | 0 | 1 |
| **Active** | **29** | **28** | **0** | **1** |

적재 무결성 검사는 포인트 507 / 파싱 청크 507, 빠진 필드 0 으로 PASS 였다.

- 그때 규칙은 검색어가 빈 CQ-E-1 을 검색 없이 PASS 로 셌다. 저장된 결과를 지금 규칙으로 다시 판정하면 CQ-E-1 만 SKIP 으로 바뀌고 나머지 판정은 그대로다(PASS 27 · SKIP 1 · WARN 1).
- 당시 재파싱 결과는 506 청크여서 기존 507포인트와 개수가 달랐다([README](README.md#기록된-재파싱-후-상태)).

### CQ-E-4 — 잡음 질의의 기준 점수

CQ-E-4(`!@#$%^&*()`)의 최고 점수는 0.4000(`38.912-8.3.2.1.1`)으로, `max_score` 0.4 미만이라는 조건을 넘지 못해 WARN 이다.

`max_score: 0.4` 는 예전 임베딩 공간(1536차원)의 점수 분포에서 잡은 값이다. 정규화 코사인의 잡음 바닥은 인코더마다 다르고 `bge-m3` 쪽이 더 높다. 한 CQ 를 통과시키려고 기준을 옮기지 않는다. 기준을 바꾸는 것은 검증 절차를 바꾸는 일이고, 바꾸려면 지금 공간의 잡음 분포를 재서 새로 정한다.

### CQ-1-2 · CQ-E-5 — 본문만 임베딩한 탓이었다

두 CQ 는 TR 의 주제나 절의 역할을 묻는데, 기대 절의 본문에는 그 말이 없다. `38.848-5.1` 본문은 Device A/B/C 의 전력 목표값만 적고 「Ambient IoT」 · 「energy harvesting」 을 쓰지 않는다. `38.848-1` 본문에는 「scope」 라는 낱말이 없다. 본문만 임베딩하면 그 절이 어느 TR 의 어떤 절인지가 벡터에 남지 않는다.

기대 절 하나에만 절 제목을 붙여 본 측정에서는 유사도가 0.01~0.02 오르는 데 그쳤다(`38.848-5.1` 0.595 → 0.610). 그래서 모든 청크의 임베딩 텍스트에 TR 제목과 절 번호 · 제목을 붙여 다시 적재했다. 질의 · 기대 절 · 기준 점수는 바꾸지 않았다.

| CQ | 본문만 | 제목을 붙인 뒤 |
|---|---|---|
| TSGTR-CQ-1-2 | FAIL — `38.848-5.1` 16위, top 0.6775 | PASS — `38.848-5.1` 4위(0.6738), top 0.7314 (`38.848-A`) |
| TSGTR-CQ-E-5 | FAIL — `38.848-1` 14위, top 0.4974 | PASS — `38.848-1` 8위(0.4559), `38.848-Introduction` 18위, recall 0.5 |
| TSGTR-CQ-E-4 | WARN — top 0.4747 | WARN — top 0.4000 |

나머지 26개 CQ 는 두 경우 모두 PASS 였다. 이 컬렉션은 답변 파이프라인의 의미검색 probe 가 직접 읽으므로, 이 변경은 검증기만이 아니라 실제 검색 결과를 바꾼다.

질의를 바꾸거나 기준 점수를 옮겨 PASS 를 만들지 않는다. FAIL 을 합리화하는 것이고 시험에 맞춘 것이지 검색이 좋아진 것이 아니기 때문이다. CQ-E-4 의 WARN 도 그대로 둔다.

## ② Neo4j ↔ Qdrant 대조 — `02_kg_vdb_crosscheck.py`

Neo4j 에 Section 노드가 없으므로 Neo4j 와는 TR 번호로 대조한다. 파싱 결과와는 청크 단위로 대조한다.

| 비교 | PASS 조건 |
|---|---|
| `setMatch` | Qdrant 의 서로 다른 `trNumber` 집합 = Neo4j `TechnicalReport.trNumber` 집합 |
| `countMatch` | Qdrant 포인트 수 = 파싱 청크 수 |
| `parseMatch` | Qdrant 에만 있는 청크 · 파싱에만 있는 청크 · payload `text` 가 파싱 본문과 다른 청크가 모두 0 |

셋이 모두 PASS 이고 파싱 청크가 1개 이상이어야 PASS 이고, FAIL 이면 종료 코드 1 로 끝난다. 결과는 `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json` 에 남는다. 저장된 결과는 재파싱 전의 PASS 다.

당시 Qdrant · Neo4j · 파싱을 읽어 같은 대조를 했을 때(결과 파일은 쓰지 않았다) 다음과 같아 FAIL 이다.

| 비교 | 값 |
|---|---|
| `trNumber` 집합 | Qdrant 10 · Neo4j 10, 차이 없음 |
| 포인트 수 | 507, 파싱 청크 506 |
| Qdrant 에만 있는 청크 | 1 (`38.811-6.7.2-017`) |
| 본문이 다른 청크 | 119 |

## 실행

```
python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/01_validate_search.py
python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py
```
