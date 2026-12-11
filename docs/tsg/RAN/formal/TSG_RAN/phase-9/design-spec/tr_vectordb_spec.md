# phase-9: TSG_RAN TR Section VectorDB — 절 본문 의미검색 + 설계 CQ 검증 (TR)

이 문서의 입력·청크·평가 건수는 개발 당시 측정 결과입니다. 각 PC의 결과는
선택한 TR와 모델에 따라 달라지며 [Phase-9 안내](../README.md)의 절차로 확인합니다.

## Step 1: Domain과 Scope

### 1.1 Domain

TSG_RAN study TR 10종의 **절(Section) 본문 텍스트**를 그 절의 TR 제목 · 절 제목과 함께 Qdrant 컬렉션 `tsgran_tr_sections`에 임베딩하여 의미검색을 제공하고, 설계 CQ로 recall을 검증한다.

### 1.2 KG 연동

Phase-5 KG(`TechnicalReport`, bolt 7692)와 **`trNumber` 키**로 조인한다(KG에 Section 노드 없음 → join granularity = TR-number). 신규 컬렉션 외 신규 온톨로지 설계 없음.

---

## Step 2: 청킹 규칙

- 제목 스타일과 번호·문서 순서로 절을 식별하고, 존재하는 가장 가까운 번호상 조상으로 Section 트리를 복원한다. 본문 없는 **Container/Void 섹션은 제외**한다. 번호 복원과 본문 스타일 제목의 판정은 [Step-1의 계층·문서 순서](../step1_tr_parsing.md#계층--문서-순서)를 따른다.
- **Giant Section(>10K 토큰)**은 2K 토큰 단위로 분할(이웃 조각은 100 토큰 가량 겹침) → 청크 수 > 청크대상 섹션 수 가능.
- 실측: 616 섹션 → 제외 125(Void 9 + Container 116) → 청크대상 491 → Giant 1건(38.811) 분할 → **총 청크 506**(중복 chunkId 0).

---

## Step 3: payload 스키마 (검색 계약, 14필드)

각 포인트는 다음 14필드를 **전부** 보유해야 한다(Step 5.3 의 적재 무결성 검사가 결손 0 을 본다).

| 필드 | 의미 |
| --- | --- |
| `chunkId` | 청크 고유 ID (`{trSectionId}-NNN`) |
| `trSectionId` | `{trNumber}-{sectionNumber}` (예 `38.811-4.7`, `38.882-A.2`) |
| `trNumber` | TR 번호 (KG join 키) |
| `sectionNumber` / `sectionTitle` / `level` | 절 식별·계층 |
| `release` / `status` | Phase-5 KG와 동기 |
| `isAnnex` | annex 여부 |
| `sourceFile` / `chunkIndex` / `totalChunks` | 추적 |
| `text` / `tokenCount` | 본문·토큰수 |

---

## Step 4: 임베딩 계약

| 항목 | 값 |
| --- | --- |
| 모델 | `embedding_registry.py`의 컬렉션 선언으로 선택. 기본 선언은 `BAAI/bge-m3` (1024d, cosine) |
| 경유 | 이 호스트의 GPU — [AGENTS.md §1.2](../../../../../../../AGENTS.md)에 따라 로컬 모델을 사용한다. LLM 합성/판정 호출 0건 |
| 임베딩 텍스트 | `3GPP TR {trNumber}: {trTitle}` + `{sectionNumber} {sectionTitle}` + 본문. `trTitle` 은 Phase-5 인스턴스 `tr_ontology.jsonld` 의 `TechnicalReport` 노드에서 읽고, 없으면 적재를 멈춘다 |
| payload `text` | 본문 원문 (제목 줄 없음) |

---

## Step 5: 설계 CQ 검증 계약

### 5.1 데이터셋

- SSoT: `logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json` — active **29** + defer **7** = 36.
- `expected_sections`는 절 **TITLE/구조**라는 독립 신호에서 도출(임베딩 검색 결과를 정답으로 쓰지 않음 → [AGENTS.md §0.5](../../../../../../../AGENTS.md)의 근거 분리).
- DEFER 7: scenario_4(TRImpact — Phase-5 가 Neo4j 에 적재하고 적재기 verify 로 검사, 이 검증기는 Qdrant 검색만 봄) · scenario_5/6(TR간참조·Cross-DB — KG에 미구현), kg_link(→ `02_kg_vdb_crosscheck.py`로 실행), llm(승인 에이전트의 답변 합성).

### 5.2 평가 계약 (RAN2 phase-9 미러)

| match_mode | 판정 |
| --- | --- |
| `prefix` | found가 expected와 같거나 expected 뒤에 `.`·`-`로 이어지는 하위 ID이면 검색 성공; recall=hits/len(expected); 기대 절·검색 결과가 있고 recall≥0.5 → PASS |
| `exact_any` | expected id 중 하나라도 정확히 찾음 → PASS |
| `filter_check` | 결과가 1건 이상이고 모두 필터 조건 정확 만족 → PASS, 아니면 FAIL |
| `noise_check` | max_score 기준 noise 억제 확인 |
| `none` | SKIP |

### 5.3 적재 무결성 검사 (검증기 통합)

파싱 청크 수가 1개 이상이고 pointsCount와 같으며, 전수 scroll 수가 pointsCount와 같고 모든 포인트 14필드 결손이 0이면 PASS다. 결과는 `integrityGate`에 기록하며, 검사 결과와 함께 CQ 채점을 이어간다. 검색어가 빈 CQ는 SKIP으로 기록한다.

### 5.4 종료 조건과 저장된 평가

- 현행 CLI는 무결성 통과·active CQ와 실제 관측 존재·FAIL/UNKNOWN/SKIP 0건이면 0을 반환한다. WARN은 허용하며, 그 외에는 결과를 저장하고 1을 반환한다.
- 저장된 마지막 실행은 Active **28/29 PASS(96.6%)** · WARN 1(CQ-E-4) — 로컬 `bge-m3` 공간, 위 Step 4 의 임베딩 텍스트로 잰 값이고, TR 재파싱 전의 컬렉션에서 나왔다. 본문만 임베딩하던 때는 26/29 였다(CQ-1-2 · CQ-E-5 FAIL). 자리별 실측과 지금 상태는 [../README.md](../README.md) · [../step3_validation.md](../step3_validation.md).
- FAIL 은 **쿼리 교체·임계값 튜닝으로 PASS 판정을 조작하지 않고** FAIL 로 남긴다(FAIL 을 합리화하거나 시험에 맞추지 않는다). CQ-E-4 의 `max_score` 는 이전 공간의 유사도 분포에서 정한 값이다. 현행 기술적 재검토는 [AGENTS.md §3.1](../../../../../../../AGENTS.md)에 따라 원문·현행 Spec·실행 코드·실측 근거와 영향 범위를 대조해 에이전트가 직접 판단하며, 실제 변경은 재측정·반례·회귀 검사로 검증한다. 이 안내 정정은 기존 기준·판정·측정값을 바꾸지 않는다.
- **업무 검색과 평가 입력의 구분**: 실제 답변 세션은 검색 의도를 영문 검색어로 옮겨 검색한다(PRIMARY). `retrieve.py`의 한국어 사전 확장(FLOOR)은 용어 맥락을 기록한다. 검증기 `01_validate_search.py`는 원래 CQ 검색어를 그대로 사용해 해당 입력 조건의 검색 능력을 측정한다(MEASUREMENT). 각 역할과 측정 조건은 [영문 검색어 정책](../../../../../../capability/answer/standards/english_canonical_retrieval.md)에 정리되어 있다.

상세 결과·표 [../README.md](../README.md), [../step3_validation.md](../step3_validation.md).
