# RAN1 Phase-8 Step-3: 검증

## 공통 검색 전체 실행 결과

공통 검색 API를 실제 검증기로 실행한 저장 결과다. 검색 CQ와 KG 점검을 따로 집계하며 SKIP·DEFER를 원래 상태로 보존한다. 원본 청크·VDB 동기화는 각 측정 기록의 별도 범위를 적용한다.

이 전체 실행의 검색 CQ 결과는 다음과 같다.

| 모드 | 전체 | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 55 | 45 | 0 | 0 | 0 | 5 | 5 |
| norerank | 55 | 45 | 0 | 0 | 0 | 5 | 5 |

같은 실행의 KG 연결 점검 결과는 다음과 같다.

| 모드 | 전체 | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| norerank | 5 | 5 | 0 | 0 | 0 | 0 | 0 |

| 모드 | 저장 결과 | SHA256 |
|---|---|---|
| rerank | native 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/current_native_search/rerank.json`) | `f3e58b1d286cec42a76d4d725add98412d06f7cc3c443cd8ef4e9c8a019ff230` |
| norerank | native 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/current_native_search/norerank.json`) | `6d87faf15eace49a77c64367a7aeeca18991565777133084897f13566915c161` |

실행·입력 원본과 검증 기록의 SHA256은 다음과 같다.

| 근거 | SHA256 |
|---|---|
| 전체 native 실행 | `7a0389ff083a70c8672fcdf7e0e1b861eb033c71174cb6e5d53d9d2132eac368` |
| 실행 전 source pins | `444afeca85737e6a862496cee26085d22f0b40b96b402fe545ee7c32912f9bef` |
| 실행 후 source pins | `09b95af1fa5c401234f7c6653a754e74a6a937c06a81de7ac02e30608e4da165` |
| 최종 캡처 기록 | `1aa4bbda2406bbc59e61d15e787b31fb6477e55e0fe8252c83595c0cae79bb2f` |
| 회귀 확인 기록 | `130825a31240333859cf76b05936c5ac8f97a7b375b2de92605b0dc350a78bdb` |
| 최종 검토 승인 | `0820955b4673975276b94db3b52c013d457dfe69d134ccf6434b3c837083b3b5` |


## 이전 입력·실행별 측정 기록

이하 수치는 각 입력·실행 시점의 기록이다. 검색·KG·청크 집계를 실행별로 구분하며, 공통 검색 API의 전체 실행 결과는 위 표와 연결 근거를 사용한다.

저장된 청크는 12,506개입니다. 유형별 수는 body 10,379개, header 2,127개이며 TDoc 2,120개, 규격 22개, CR pack 522개입니다.

metadata와 parse stats의 공통 필드 비교 및 metadata와 청크 실측 개수 비교가 일치했습니다. 중복 ID 추가 행은 0개이며 빈 유효 본문은 0개입니다.

토큰 수는 저장된 tokenCount를 집계한 값이며 전수 재토큰화 결과가 아닙니다.

| 실행 모드 | 결과 구분 | CQ 수 | 실제 상태별 수 |
| --- | --- | ---: | --- |
| rerank | 검색 | 55 | DEFER 5개, FAIL 2개, PASS 43개, SKIP 5개 |
| rerank | KG | 5 | PASS 5개 |
| norerank | 검색 | 55 | DEFER 5개, FAIL 3개, PASS 42개, SKIP 5개 |
| norerank | KG | 5 | PASS 5개 |

두 실행 모드의 프로세스 종료코드는 각각 0으로 확인했습니다. CQ 실행의 정상 종료와 각 CQ의 PASS 판정은 별개입니다. 이 결과는 vector parity를 증명하지 않습니다.

근거: 5WG 청크·저장 토큰 집계의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), DB와 절 연결 집계 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/p8_links.json`), rerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json`), norerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/cq_norerank.json`), 5WG CQ 실행·결과 검증의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/cq_run_receipt.json`).

`validation/01_validate_search.py`는 파일 파싱 통계(Phase A), 검색 CQ(Phase B), KG·TS 연결(Phase C)을 처리한다. 당시 파일은 12,506개, Qdrant 는 12,513개로 점 수가 다르다(ID·본문 대조는 재측정하지 않았다). 저장된 `cq_search_results.json` 은 다시 적재한 해당 컬렉션에 다시 실행한 결과이며, 같은 실행의 파싱 점검도 12,513개(header 2,127, body 10,386)를 대상으로 했다.

## 기준과 당시 파일

기존 단계 문서의 최소 본문 토큰 50, 최대 5,000, 필수 메타 누락 0 기준을 유지한다. 설계 명세의 메타·KG·타입·전략 목표 100%, 전략 A/B 100%·C 95%·D 90%, 전체 청크 ±10%, LLM 정확도·완전성 80% 이상·출처 100%·환각 0은 별도 설계 기준이다. 이번 정리에서 기준과 baseline을 바꾸지 않았다.

| 항목 | 당시 직접 집계 | 기존 단계 기준과 비교 |
|---|---:|---|
| 총 청크 | 12,506 | 고정 baseline과 독립적으로 기록 |
| 서로 다른 TDoc | 2,120 | header 수와 다름 |
| header / body | 2,127 / 10,379 | 타입별 집계 |
| 최소 본문 토큰 | 51 | 50 미만 0개 |
| 최대 본문 토큰 | 6,468 | 5,000 초과 73개 |
| 필수 메타 누락 | 0 | 0 기준 충족 |

CQ 데이터셋의 ST-05 범위는 10,000~13,000, ST-06 상한은 11,000, ST-07 하한은 50이다. 당시 파일을 이 기준과 대조하면 총 청크 12,506은 ST-05 범위 안에 있고, 본문 최대 6,468은 ST-06 상한 아래, 본문 최소 51은 ST-07 하한 이상이다(다시 실행한 CQ 에서도 ST-05, ST-06, ST-07 은 PASS 다). 문서의 5,000 기준과 CQ의 11,000 기준은 서로 다르다. 전략 CQ의 기대 수 A 18/B 1,258/C 503/D 102와 코드의 ±20%도 그대로 둔다. 결과에 맞춰 기대 수·범위를 바꾸지 않는다. 이 후속 측정의 A 22/B 1,385/C 597/D 116은 모두 그 범위 안이며 다시 실행한 ST-01 부터 ST-04 까지도 PASS, `shapeBroken` 0이다.

> 주의: 기대 수만으로는 전략의 모양을 검증하지 못하므로 `evaluate_strategy_check` 가 명세 §4.8 S-1 · S-2 를 CR 마다 직접 본다. 전략 A 인 CR 의 본문 청크는 0개, B 는 정확히 1개, C · D 는 1개 이상이어야 하며 하나라도 어긋나면 수와 상관없이 FAIL 이다(`shapeBroken`). 모양이 맞고 CR 수만 허용 범위를 벗어나면 WARN 이다. 당시 파일에서 어긋난 CR 은 0개다. S-3 · S-4 는 저장된 청크로 다시 셀 수 없다(C 는 작은 절을 합치고 D 는 HARD_MAX 를 넘는 문단만 강제로 쪼갠다).

과거 68개 CR 단계의 기록은 청크 576개, header 68, body 508, 전략 A/B/C/D = 0/19/45/4, 본문 토큰 57~4,804였다. 68개 CR 단계의 기대 수와 후속 측정 파일을 구분한다. 설계 명세의 baseline은 원문 그대로 보존했다.

## CQ 입력과 저장 결과

입력은 `logs/tsg/RAN/formal/RAN1/phase-8/cq_test_dataset.json`의 55개다.

| 카테고리 | CQ 수 |
|---|---:|
| scenario_1~7 | 6 / 4 / 4 / 3 / 3 / 2 / 4 |
| filter / edge / header_body | 6 / 7 / 4 |
| kg_link / strategy | 5 / 7 |

scenario 합계는 26개다. 별도 KG 결과를 검색 CQ 수에 더해 PASS 비율을 계산하지 않는다.

| 저장 파일 | 검색 상태 | KG 상태 | 저장 당시 파싱 청크 |
|---|---|---|---:|
| `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json` | 43 PASS, 2 FAIL, 5 SKIP(not_testable), 5 DEFER | 4 PASS, 1 WARN | 12,513 |

> 아래 행은 기대 TDoc 목록과 recall 로 판정하던 이전 방식의 기록이다. 현재 criteria_gold 판정과 비교할 수 없으며 현재 검색 품질의 근거로 쓰지 않는다.

| 저장 파일 | 검색 상태 | KG 상태 | 저장 당시 파싱 청크 |
|---|---|---|---:|
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p8.json` | 50 PASS, 5 DEFER | 4 PASS, 1 WARN | 11,956 |

두 파일 모두 검색 K-01 부터 K-05 까지는 DEFER 로 표기하고 `kgResults` 에 실제 KG 점검을 따로 저장했다. 당시 파일의 metadata `passCount` 43, `failCount` 2 는 검색 행만 센 수이고, `skipCount` 10 은 not_testable 5 와 DEFER 5 를 합친 수다(`notTestableCount` 5). 검증기 출력 요약은 PASS / (전체 − SKIP − DEFER) = 43/45 이다.

criteria_gold CQ 의 결과는 다음과 같다. 순위는 RAN1 의 rerank 경로로 만든 TDoc 단위 상위 10개다.

| CQ | 모드 | 모집단 | lenient 정답 | p0 | k_min | lenient 적중 | strict 적중 | 판정 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| S1-01 | criteria_precision_at_k | 2,120 | 7 | 0.0033 | 1 | 4 | 0 | PASS |
| S1-02 | not_testable | 20 | 1 | 0.0500 | 없음 | 0 | 0 | SKIP(not_testable) |
| S1-03 | criteria_precision_at_k | 2,120 | 8 | 0.0038 | 1 | 4 | 2 | PASS |
| S1-04 | filter_conformance | 6 | 6 | 1.0000 | 없음 | 6 | 6 | PASS |
| S1-05 | not_testable | 8 | 2 | 0.2500 | 없음 | 2 | 1 | SKIP(not_testable) |
| S1-06 | criteria_precision_at_k | 2,120 | 35 | 0.0165 | 2 | 8 | 2 | PASS |
| S2-01 | criteria_precision_at_k | 26 | 11 | 0.4231 | 7 | 10 | 4 | PASS |
| S2-03 | not_testable | 14 | 4 | 0.2857 | 없음 | 4 | 4 | SKIP(not_testable) |
| S2-04 | filter_conformance | 25 | 25 | 1.0000 | 없음 | 10 | 10 | PASS |
| S3-01 | criteria_precision_at_k | 741 | 195 | 0.2632 | 6 | 9 | 8 | PASS |
| S3-02 | criteria_precision_at_k | 713 | 192 | 0.2693 | 6 | 10 | 8 | PASS |
| S3-03 | criteria_precision_at_k | 247 | 36 | 0.1457 | 4 | 4 | 3 | PASS |
| S3-04 | not_testable | 171 | 0 | 0.0000 | 없음 | 0 | 0 | SKIP(not_testable) |
| S4-01 | criteria_precision_at_k | 254 | 12 | 0.0472 | 3 | 7 | 2 | PASS |
| S4-02 | criteria_precision_at_k | 1,592 | 94 | 0.0590 | 3 | 8 | 5 | PASS |
| S4-03 | filter_conformance | 7 | 7 | 1.0000 | 없음 | 7 | 7 | PASS |
| S5-01 | filter_conformance | 21 | 21 | 1.0000 | 없음 | 10 | 10 | PASS |
| S5-02 | criteria_precision_at_k | 53 | 4 | 0.0755 | 3 | 1 | 0 | FAIL |
| S5-03 | filter_conformance | 48 | 48 | 1.0000 | 없음 | 10 | 10 | PASS |
| S7-01 | criteria_precision_at_k | 2,120 | 35 | 0.0165 | 2 | 8 | 2 | PASS |
| S7-02 | criteria_precision_at_k | 2,120 | 4 | 0.0019 | 1 | 3 | 0 | PASS |
| S7-03 | criteria_precision_at_k | 2,120 | 49 | 0.0231 | 2 | 8 | 6 | PASS |
| S7-04 | criteria_precision_at_k | 2,120 | 8 | 0.0038 | 1 | 4 | 2 | PASS |
| E-04 | not_testable | 6 | 2 | 0.3333 | 없음 | 2 | 0 | SKIP(not_testable) |
| E-05 | criteria_precision_at_k | 2,120 | 8 | 0.0038 | 1 | 4 | 2 | PASS |
| E-06 | criteria_precision_at_k | 2,120 | 47 | 0.0222 | 2 | 5 | 2 | PASS |
| H-03 | criteria_precision_at_k | 2,120 | 29 | 0.0137 | 2 | 7 | 7 | PASS |
| H-04 | criteria_precision_at_k | 2,120 | 12 | 0.0057 | 2 | 1 | 0 | FAIL |

criteria_gold CQ 28개 중 criteria_precision_at_k 18개(PASS 16), filter_conformance 5개(PASS 5), not_testable 5개다. not_testable 은 PASS 에 넣지 않는다. 사후 수정 CQ 는 0개다(28개 모두 `amended_post_hoc` 가 비어 있다). filter_conformance 5개의 `filter_violations` 는 모두 비어 있다.

`cq_ndcg_results.json` 은 `scripts/common/cq/data-quality/llm_relevance_eval.py` 가 만든 별도 LLM 관련성 평가다. 자체 청크 단위 검색으로 nDCG@10 을 재며 자체 통과 문턱(`semantic_pass_threshold` 0.6)을 쓴다. CQ 판정 규칙이 아니다. recall 은 `cq_search_results.json` 의 `evaluation.recall` 에서 읽는데 criteria_gold 결과에는 이 칸이 없으므로 다시 돌리면 recall 칸은 비게 된다. 기록값 nDCG@10 0.8809, 자체 기준 통과 48/55. 이 평가는 현재 컬렉션으로 다시 실행하지 않았다.

## 판정이 확인하는 범위

검색 CQ 중 `match_mode = criteria_gold` 인 항목은 정답을 데이터셋에 적지 않는다. 검증기는 실행할 때 `scripts/tsg/RAN/formal/common/cr_cq_gold.py` 의 CQ별 기준(Spec, Work Item, 절, category, Release, 키워드)을 Neo4j phase-4 CR 메타데이터와 Qdrant 헤더 청크 payload 에 대 보아 정답 집합을 만든다. 벡터 유사도는 정답을 만드는 데 쓰지 않는다.

모집단 F 는 헤더 청크가 있는 TDoc 가운데 CQ 필터(`chunkType` 제외)를 만족하는 것이다. 제목이 기준을 만족하면 strict, 제목 또는 표지의 Reason for change, Summary of change 가 만족하면 lenient 정답이다. 판정은 lenient 로 하고 strict 는 함께 보고한다.

순위는 TDoc 단위로 센다(`scripts/tsg/RAN/formal/common/cr_tdoc_ranking.py`). 같은 TDoc 은 가장 높은 청크 한 자리만 차지하고, 서로 다른 TDoc 상위 10개 중 lenient 정답 수를 본다(정밀도의 분모는 10).

통과 문턱 k_min 은 F 에서 서로 다른 TDoc n = min(10, |F|) 개를 무작위로 뽑았을 때 k 개 이상 맞힐 확률이 1/20 이하인 가장 작은 k 다. 순위가 서로 다른 TDoc 이므로 이 확률은 비복원 추출, 곧 초기하 분포 P[Hypergeom(|F|, |lenient|, n) ≥ k] 이고 유리수로 정확히 셈한다. 1/20 은 관례이며 데이터에서 끌어낸 값이 아니다. 기저율 p0 = |lenient| / |F| 는 함께 보고한다.

판정 모드는 정답 집합에서 정해진다.

1. `criteria_precision_at_k`: 상위 10개의 lenient 적중 수가 k_min 이상이면 PASS, 아니면 FAIL.
2. `filter_conformance` (p0 = 1, 필터를 통과한 문서가 모두 정답): 하나 이상 돌려주고 돌려준 TDoc 의 payload 가 모두 CQ 필터를 만족하면 PASS. payload 가 없는 TDoc 은 위반으로 센다. 이 모드는 검색 품질을 재지 못한다.
3. `not_testable`: F 가 비었거나, p0 = 0 이거나, 맞힐 수 있는 가장 큰 수 min(n, |lenient|) 까지 꼬리 확률이 1/20 이하로 내려가는 k 가 없을 때다. 상태는 SKIP(`skip_reason = not_testable`)이다. not_testable CQ 는 따로 보고하며 어떤 경우에도 PASS 로 세지 않는다.

비교를 위해 청크 단위 상위 10개의 서로 다른 TDoc 수와 적중 수(`chunk_unit`)를 함께 남긴다. 결과를 본 뒤 기준을 고친 CQ 는 `amended_post_hoc` 에 까닭이 남으며 따로 보고한다. 데이터셋의 질의나 필터가 기준과 다르면 판정하지 않고 멈춘다.

이 저장 실행의 RAN1 경로는 `use_rerank`를 켜고 후보 청크 500개를 cross-encoder로 다시 줄 세운 뒤 TDoc마다 첫 자리만 남겼다. 결과에 후보 청크 수(`rerank_pool_size`)가 남는다.

다른 모드는 다음을 확인한다.

- `criteria_gold` 는 위 정의대로 판정한다.
- `any`는 결과 존재를 본다. `filter_only`는 `verify_filter`가 있으면 지정 필드를, 생략하면 CQ의 `filters` 전부를 각 반환 결과와 대조한다. 결과가 하나 이상이고 모든 필드가 일치하면 PASS이며, 빈 결과·필드 누락·값 불일치·대조할 필터가 없는 결과는 FAIL이다.
- `noise_check`와 `strategy_a_check`는 관찰 정보를 `UNVERIFIED_LABELS`로 저장한다. `contains_any`도 기대 TDoc 목록이 없으면 같은 상태로 기록한다. 이 상태는 종료 판정에서 PASS로 집계하지 않는다.
- `header_higher`와 `body_higher`는 같은 검색 결과 안에서 각 타입의 최고 점수를 비교하고, 기대와 반대 타입이 이기면 WARN 이다. rerank 를 켜면 비교하는 점수는 rerank 점수다. 두 타입 중 하나라도 결과가 없으면 FAIL이다.
- `low_score`는 최고 점수가 `max_score`보다 낮으면 PASS, 아니면 FAIL 이다.
- `metadata_check`는 DEFER 를 내고 판정을 KG 점검으로 넘긴다. DEFER 는 출력 요약의 분모에서 빠진다.
- `strategy_check`, `total_check`, 최대·최소 토큰 점검은 디스크의 파싱 파일을 쓴다. `strategy_check`는 모양이 어긋나면 FAIL, 수가 허용 범위를 벗어나면 WARN 이다. `total_check`는 범위를 벗어나면 FAIL 이다. 최대·최소 토큰 점검은 chunkType `body` 청크만 세며 위반이 있으면 WARN 이다.
- CR→TS 교차 점검은 기대 TDoc 이 검색 결과에 없으면 FAIL 이다. 있으면 그 CR 의 `clausesAffected` 가운데 `{Spec}-{절}`이 기대 prefix 로 시작하는 절을 찾는다. 현재 절 경계는 정확히 일치하거나 뒤에 `.` 또는 `-`가 이어지는 경우로 비교한다. 예를 들어 `5.1`은 `5.1.2`와 맞고 `5.10`과 구분된다. 맞는 절이 없으면 기대 prefix 그대로 같은 Spec 의 TS 절을 찾으므로 그때의 PASS 는 CR 의 절과 무관하다. TS 절이 있으면 PASS, 없으면 WARN 이다. TS→CR 은 TS 절을 필터로 가져온 뒤 그 절 번호를 `clausesAffected`로 가진 CR 청크를 필터 조회해, 기대 TDoc 이 있으면 PASS, 없으면 WARN 이다. 이 PASS를 의미 일치의 검증으로 표현하지 않는다.

이전 기록의 검색 CQ 28개는 기대 TDoc 목록 판정에서 criteria_gold 판정으로 전환한 실행이다. 현행 모드별 판정과 종료 조건은 이 절과 아래 실행 절을 따른다.

## 판정 한계

- 표지가 상투 문구인 CR 은 lenient 에서 빠진다(R1-2504972). lenient 는 제목과 표지의 Reason for change, Summary of change 만 보므로, 변경 글은 주제에 맞아도 표지가 상투 문구이면 정답이 되지 않는다. R1-2504972 는 S5-02 의 상위 1위이지만 이 까닭으로 lenient 정답이 아니다. 변경 글을 lenient 근거로 넣으면 S5-02 정답이 4개에서 11개로, S1-06 이 35개에서 69개로 늘지만 S1-06 에 더해지는 34개 중 24개가 변경 글이 2만 자를 넘는 묶음 CR 이고 표본 5개 중 3개는 낱말 하나만 우연히 맞았다. 이 CR 을 넣으려고 근접창이나 길이 상한을 새로 정하는 것은 결과를 보고 기준을 고르는 일이므로 기준은 `cr_cq_gold.py` 그대로 두고 `amended_post_hoc` 도 바꾸지 않는다. S5-02 는 모집단 53, lenient 정답 4, k_min 3 에 lenient 적중 1 로 FAIL 이다.
- H-04 는 body 청크를 찾는 CQ 로 모집단 2,120, lenient 정답 12(strict 4), k_min 2 인데 상위 10개의 lenient 적중이 1(R1-2504989)이라 FAIL 이다. 검색 한계로 기록하며 기준과 문턱은 바꾸지 않는다.

## KG 점검

당시 읽기 전용 조회에서 TDoc 노드 존재는 2,120/2,120, Spec 존재는 22/22, CRPack 존재는 522/522다. 이 집계는 K-01 부터 K-05 까지와 별도로 센 값이다. 다시 실행한 `kgResults` 는 K-01 PASS 1,121/1,121, K-02 WARN(Spec 22개에 노드 67개), K-03 PASS 표본 20/20(대상 절 ID 766개), K-04 PASS 522/522, K-05 PASS 10/10(38 계열이 아닌 Spec 의 CR 43개 제외)이다.

현행 K-01은 등록된 RAN1 회의에 속한 TDoc으로 범위를 줄인다. K-02는 `specNumber` 키마다 노드 존재 여부를 한 번씩 센다. 위 K-02 WARN은 여러 릴리스 노드의 행 수를 세던 이전 실행의 기록이다. K-03은 정렬된 절 ID에서 고정 시드로 최대 20개를 뽑고, TS의 Spec 목록과 하위 절 fallback 조회를 끝 페이지까지 읽는다. Phase-7 파서의 설계상 제외 절은 따로 집계하고 나머지 누락으로 WARN을 판정한다. K-05는 최대 10개 CR에 `MODIFIES`→Spec 관계가 있는지 보고 80% 이상이면 PASS다. 이 점검은 노드·관계·절 ID의 연결 범위를 확인한다. K-01·K-02·K-04·K-05는 범위 내 대상이 0개이면 WARN이다. K-03은 대상 절이 없으면 SKIP, 설계 제외 후 판정 대상이 0개이면 WARN으로 기록한다.

당시 측정한 파일의 서로 다른 절 ID는 1,013개다. Phase-7 절 ID 집합과 대조하면 exact 683개, exact 없이 하위 절이 있는 값 50개, 둘 다 없는 값 280개다. Spec 범위 안 763개와 범위 밖 250개를 나눠 기록했다. 분류 정의는 `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` 와 같고, Phase-7 집합은 컬렉션 payload 를 순회하지 않고 적재 입력 파일 `vectordb/parsed/ts/RAN1/*/chunks.json` 과 `release-aware/release_groups.json` 에서 모았다. 두 파일의 점 합 2,548 이 `ran1_ts_sections` 점 수와 같고, exact 683 과 범위 안 763 은 컬렉션의 `sectionId` · `specNumber` 필터 count 로 따로 센 값과 같다. 이 문단의 수치는 당시 측정 기록이며 집계 근거는 아래의 `direct_counts.json`에서 확인한다. 표본 PASS로 전체 무결성을 주장하지 않는다.

## 실행과 종료 상태

```bash
python3 -B scripts/tsg/RAN/formal/RAN1/phase-8/validation/01_validate_search.py
python3 -B scripts/tsg/RAN/formal/RAN1/phase-8/validation/01_validate_search.py --skip-kg
```

실행은 `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json`을 덮어쓴다. 당시 파일은 KG 점검을 포함한 첫 번째 명령으로 만든 결과다(`kgResults` 5행). 빈 CQ나 초기화 실패는 종료 코드 1이며 앞 결과를 유지한다. criteria_gold 정답을 만들지 못하거나 데이터셋의 질의·필터가 기준과 다르면 예외로 멈추고 결과를 쓰지 않는다. 청크 파일이 없으면 파싱 점검을 ERROR 로 남기고 실행은 이어 간다. 현행 종료 코드는 파싱 점검이 `OK`이고, SKIP·DEFER를 뺀 유효 검색 CQ가 하나 이상이며 모두 PASS이고, KG 점검도 하나 이상 모두 PASS이면 0이다. `--skip-kg`는 KG 조건을 생략한다. 그 밖에는 진단 결과를 저장하고 1로 종료한다. 따라서 검색 FAIL·WARN·UNVERIFIED_LABELS나 파싱 오류·KG 미충족은 종료 코드에 반영된다. 위 과거 실행의 종료 코드 0은 당시 구현의 관측으로 보존한다. criteria_gold 판정은 실행 때 Neo4j 와 Qdrant 를 읽어 정답을 다시 만들므로 두 저장소가 바뀌면 같은 데이터셋이라도 모집단과 k_min 이 달라질 수 있다. not_testable은 SKIP으로 저장하고 유효 검색 CQ에서 제외한다. 유효 CQ가 0개이면 종료 코드는 1이다.

검색 CQ, 파싱 검증, KG 점검(`searchResults`, `parsingValidation`, `kgResults`)의 근거는 `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json` 이다. 이 파일에 없는 직접 집계와 읽기 전용 조회 값은 `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` 로 다시 셌고 기록은 `logs/tsg/RAN/formal/RAN1/phase-8/direct_counts.json` 이다. 청크 파일은 한 청크씩 차례로 읽고, Neo4j 는 읽기 세션으로 조회하고, Qdrant 는 점 수 · `chunkType` 필터 count · Phase-7 `ran1_ts_sections` payload 순회만 했다. Qdrant 청크 전체 payload 순회가 필요한 값(서로 다른 TDoc, ID·본문 대조)은 재측정하지 않았다. [README](README.md), [파싱](step1_cr_parsing.md), [적재](step2_qdrant_loading.md), [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 참조한다.


> 주의: 두 검색 API의 검색 단위·순위 결합·CE·원점수·cache 계약은 [CR 검색 공통 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#cr-search-contract)을 따른다.
