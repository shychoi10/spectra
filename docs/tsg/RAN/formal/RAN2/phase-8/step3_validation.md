# RAN2 Phase-8 Step-3: 검증

## 현재 공통 검색 결과

검색 단위·순위 결합·CE·원점수·cache 계약은 [CR 검색 공통 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#cr-search-contract)을 따릅니다. 아래 표는 연결된 최종 native 실행의 실제 검색 CQ와 KG 판정입니다. 원문 파싱·VDB 동기화·LLM 품질 측정은 각각의 근거 범위를 따르며, SKIP·DEFER는 원래 판정으로 보존합니다.

현재 검색 CQ 실측은 다음과 같다.

| 모드 | 전체 | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 42 | 42 | 0 | 0 | 0 | 0 | 0 |
| norerank | 42 | 42 | 0 | 0 | 0 | 0 | 0 |

현재 KG 연결 점검 실측은 다음과 같다.

| 모드 | 전체 | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 5 | 4 | 0 | 1 | 0 | 0 | 0 |
| norerank | 5 | 4 | 0 | 1 | 0 | 0 | 0 |

| 모드 | 현재 결과 | SHA256 |
|---|---|---|
| rerank | native 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/current_native_search/rerank.json`) | `f8b04f6f33766eefb3da34d8344007017a832d35600d8625bf9444c0d24cf5de` |
| norerank | native 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/current_native_search/norerank.json`) | `bdd6f8745cd1e454663a188500418e27d15591fb840f1baab698ab447ce96cf1` |

기록된 실행 결과·전후 원본 해시·회귀 기록의 SHA256은 다음과 같다.

| 근거 | SHA256 |
|---|---|
| 전체 native 실행 | `7a0389ff083a70c8672fcdf7e0e1b861eb033c71174cb6e5d53d9d2132eac368` |
| 실행 전 source pins | `444afeca85737e6a862496cee26085d22f0b40b96b402fe545ee7c32912f9bef` |
| 실행 후 source pins | `09b95af1fa5c401234f7c6653a754e74a6a937c06a81de7ac02e30608e4da165` |
| 최종 결과 기록 | `1aa4bbda2406bbc59e61d15e787b31fb6477e55e0fe8252c83595c0cae79bb2f` |
| 회귀 확인 기록 | `130825a31240333859cf76b05936c5ac8f97a7b375b2de92605b0dc350a78bdb` |
| 최종 검토 승인 | `0820955b4673975276b94db3b52c013d457dfe69d134ccf6434b3c837083b3b5` |

## 이전 입력의 측정 기록

아래 수치와 원인 설명은 각 문단이 연결한 입력·실행의 측정 기록입니다. 당시 검색 구현과 판정은 해당 기록의 범위로 읽고, 현행 검색 API는 위 공통 계약과 현재 공통 검색 결과를 기준으로 확인합니다.

저장된 청크는 53,377개입니다. 유형별 수는 body 47,421개, header 5,956개이며 TDoc 5,939개, 규격 28개, CR pack 602개입니다.

metadata와 parse stats의 공통 필드 비교 및 metadata와 청크 실측 개수 비교가 일치했습니다. 중복 ID 추가 행은 0개이며 빈 유효 본문은 0개입니다.

토큰 수는 저장된 tokenCount를 집계한 값이며 전수 재토큰화 결과가 아닙니다.

| 실행 모드 | 결과 구분 | CQ 수 | 실제 상태별 수 |
| --- | --- | ---: | --- |
| rerank | 검색 | 42 | FAIL 2개, PASS 40개 |
| rerank | KG | 5 | PASS 4개, WARN 1개 |
| norerank | 검색 | 42 | FAIL 6개, PASS 36개 |
| norerank | KG | 5 | PASS 4개, WARN 1개 |

두 실행 모드의 프로세스 종료코드는 각각 0으로 확인했습니다. CQ 실행의 정상 종료와 각 CQ의 PASS 판정은 별개입니다. 이 결과는 vector parity를 증명하지 않습니다.

별도로 공급된 엄격 감사 사실은 종료코드 1을 기록했습니다. 기존과 동일한 DEL 태그 경고는 12청크이며, 개수 불일치는 12청크, 순서만 오류는 0청크입니다.

근거: 5WG 청크·저장 토큰 집계의 RAN2 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), DB와 절 연결 집계 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_links.json`), rerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json`), norerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_norerank.json`), 5WG CQ 실행·결과 검증의 RAN2 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/cq_run_receipt.json`).

파싱 파일 통계, 검색 CQ, KG 연결을 분리해 기록한다. 현재 파일은 53,377개, 컬렉션은 53,373개로 수가 다르며(ID·본문 대조는 지금 세대로 다시 재지 않았다), 저장된 검색 CQ 결과는 현재 컬렉션 `ran2_cr_chunks` 에서 실행한 것이다.

## 유지한 기준

명세 §4.2의 메타데이터 정확성·KG 연결·타입 분리·전략 분할 100%, §4.7의 A/B 100%·C 95%·D 90%·전체 청크 ±10%, §4.10의 TDoc·CRPack·범위 내 절 매핑 100%를 유지한다. §4.11의 정확성·완전성·출처·환각 없음은 별도 LLM 답변 검증 항목이다.

설계 Appendix baseline은 총 청크 213,394, 절 매핑 5,608/5,663 CR, 입력 8,326→5,721→5,663이다. 그 바이트를 유지하고 현황만 별도로 기록했다.

전략 CQ(ST-01부터 ST-04)의 기대 수는 A 61/B 2,695/C 2,502/D 681(±20%), 전체 청크(ST-05) 범위는 53,372의 ±10%인 48,034부터 58,710까지다. 예전 기대 수 A 19/B 2,052/C 1,714/D 1,079와 범위 170,000부터 220,000까지는 변경 추적 표시가 있는 CR 에서 표시 없는 절을 빼는 규칙([파싱](step1_cr_parsing.md))이 들어오기 전 세대의 값이다. 지금 파일에서 절을 뺀 CR 1,215개의 청크는 25,401개, 나머지 4,724개의 청크는 27,971개다. 그 세대 쪽 값(전체 215,674개, 같은 TDoc 들의 188,076개 · 27,598개)은 재측정하지 않았다. 이 차이가 파싱 규칙의 변화임을 확인한 뒤 기대 수를 새 세대 실측으로 다시 잡았다. RAN1 은 같은 규칙 뒤에도 예전 기대 수 안에 있어 바꾸지 않았다. E-01의 CQ 기준은 0.35 미만이며 명세는 0.3 미만이다.

> 주의: 기대 수는 실측을 따라 다시 잡은 회귀 감지값이라 그것만으로는 전략의 모양을 검증하지 못한다. 그래서 `evaluate_strategy_check` 가 명세 §4.7 S-1 · S-2 를 CR 마다 직접 본다. 전략 A 인 CR 의 본문 청크는 0개, B 는 정확히 1개, C · D 는 1개 이상이어야 하며 하나라도 어긋나면 수와 상관없이 FAIL 이다(`shapeBroken`). S-3(본문 수 = 절 수)과 S-4(본문 수 ≈ 본문 토큰 / 조각 목표)는 저장된 청크로 다시 셀 수 없다. C 는 작은 절을 이웃에 합치고, D 는 문단 경계에서만 끊어 HARD_MAX 를 넘는 문단만 강제로 쪼개기 때문이다. 현재 파일에서 C 이면서 본문이 1개인 CR 은 150개, D 이면서 본문이 1개인 CR 은 100개다. D 쪽의 예로 R2-1817386 의 본문은 4,910토큰짜리 표 한 문단이다.

현재 본문 토큰은 최소 50, 최대 6,491이고 50 미만은 0개다. 필수 필드 누락은 tdocNumber 0 · specNumber 0 · crNumber 0 · text 0개다. 값 존재 집계와 메타데이터 정확성 평가는 다르며 정확성 100%를 새로 측정하지 않았다.

## CQ와 저장 결과

| 카테고리 | 입력 수 |
|---|---:|
| scenario_1 | 6 |
| scenario_2 | 3 |
| scenario_3 | 3 |
| scenario_4 | 3 |
| scenario_5 | 2 |
| scenario_6 | 2 |
| scenario_7 | 3 |
| filter | 5 |
| edge | 6 |
| header_body | 4 |
| strategy | 5 |

### 판정 정의

검색 CQ 중 `match_mode = criteria_gold` 인 항목은 정답을 데이터셋에 적지 않는다. 검증기는 실행할 때 `scripts/tsg/RAN/formal/common/cr_cq_gold.py` 의 CQ별 기준(Spec, Work Item, 절, category, Release, 키워드)을 Neo4j phase-4 CR 메타데이터와 Qdrant 헤더 청크 payload 에 대 보아 정답 집합을 만든다. 벡터 유사도는 정답을 만드는 데 쓰지 않는다.

모집단 F 는 헤더 청크가 있는 TDoc 가운데 CQ 필터(`chunkType` 제외)를 만족하는 것이다. 제목이 기준을 만족하면 strict, 제목 또는 표지의 Reason for change, Summary of change 가 만족하면 lenient 정답이다. 판정은 lenient 로 하고 strict 는 함께 보고한다.

순위는 TDoc 단위로 센다(`scripts/tsg/RAN/formal/common/cr_tdoc_ranking.py`). 같은 TDoc 은 가장 높은 청크 한 자리만 차지하고, 서로 다른 TDoc 상위 10개 중 lenient 정답 수를 본다(정밀도의 분모는 10).

통과 문턱 k_min 은 F 에서 서로 다른 TDoc n = min(10, |F|) 개를 무작위로 뽑았을 때 k 개 이상 맞힐 확률이 1/20 이하인 가장 작은 k 다. 순위가 서로 다른 TDoc 이므로 이 확률은 비복원 추출, 곧 초기하 분포 P[Hypergeom(|F|, |lenient|, n) ≥ k] 이고 유리수로 정확히 셈한다. 1/20 은 관례이며 데이터에서 끌어낸 값이 아니다. 기저율 p0 = |lenient| / |F| 는 함께 보고한다.

판정 모드는 정답 집합에서 정해진다.

1. `criteria_precision_at_k`: 상위 10개의 lenient 적중 수가 k_min 이상이면 PASS, 아니면 FAIL.
2. `filter_conformance` (p0 = 1, 필터를 통과한 문서가 모두 정답): 하나 이상 돌려주고 돌려준 TDoc 의 payload 가 모두 CQ 필터를 만족하면 PASS. payload 가 없는 TDoc 은 위반으로 센다. 이 모드는 검색 품질을 재지 못한다.
3. `not_testable`: F 가 비었거나, p0 = 0 이거나, 맞힐 수 있는 가장 큰 수 min(n, |lenient|) 까지 꼬리 확률이 1/20 이하로 내려가는 k 가 없을 때다. 상태는 SKIP(`skip_reason = not_testable`)이다. not_testable CQ 는 따로 보고하며 어떤 경우에도 PASS 로 세지 않는다.

비교를 위해 청크 단위 상위 10개의 서로 다른 TDoc 수와 적중 수(`chunk_unit`)를 함께 남긴다. 결과를 본 뒤 기준을 고친 CQ 는 `amended_post_hoc` 에 까닭이 남으며 따로 보고한다. 데이터셋의 질의나 필터가 기준과 다르면 판정하지 않고 멈춘다.

42개 CQ 중 25개는 `criteria_gold` 로 판정한다(정의는 위 판정 정의). 현재 검증기는 rerank 를 켜 두어(`use_rerank = True`) 후보 청크 최대 500개를 cross-encoder 로 다시 줄 세운 뒤 TDoc 마다 첫 자리만 남겨 서로 다른 TDoc 상위 10개를 만들고, 결과에 후보 청크 수(`rerank_pool_size`)를 남긴다. 저장 결과도 rerank 를 거쳤다. criteria_gold 25개의 `rerank_pool_size` 는 S4-03(필터 결과 477개) 하나를 빼고 모두 500이다. 나머지는 `filter_only` 6, `strategy_check` 4, 교차 검색 2와 `low_score`, `noise_check`, `header_higher`, `body_higher`, `total_check` 이다. `noise_check` 는 관찰용 PASS 다. `header_higher` 와 `body_higher` 는 같은 질의를 chunkType 마다 따로 검색해 타입별 cross-encoder 최고 점수를 비교하고, 기대와 반대 타입이 이기면 WARN 이다. 이 재정렬이 실패하면 그 타입 검색 결과의 최고 점수로 대신하는데, `client.search` 가 이미 rerank 를 거친 결과를 돌려주므로 이 값도 bi-encoder 점수가 아니라 첫 rerank 의 cross-encoder 점수다. header/body 점수 비교는 두 타입 모두 유효한 유한 점수를 반환한 경우에만 수행하며, 한쪽이 비거나 유효 점수가 없으면 WARN이다. 유효한 두 최고 점수가 같으면 `>=` 비교로 PASS가 된다. 필터 결과와 타입별 최고 점수 비교는 검색의 의미 정확성과 구분한다.

### 별도 저장 결과

`logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json` 은 현재 컬렉션 `ran2_cr_chunks` 에서 실행한 결과다. 같은 실행의 파싱 검증(`parsingValidation`)은 실행 시점의 청크 파일에서 청크 53,377개(header 5,956 + body 47,421), 서로 다른 TDoc 5,939개, 필수 필드 누락 0을 읽었다. 전략 CQ ST-01부터 ST-04의 실측은 A 59 · B 2,697 · C 2,502 · D 681(모두 허용 범위 안 PASS)이고 ST-05는 53,377이다. 같은 때 컬렉션 `ran2_cr_chunks` 의 점 수는 53,373으로 청크 파일보다 4개 적다. 청크 파일을 다시 만든 세대 차이이며 Qdrant 재동기 과제에 묶여 있다.

42개 CQ 중 PASS 41, FAIL 1, WARN 0, SKIP 0이다(metadata 의 `passCount` · `failCount` · `warnCount` · `skipCount` · `notTestableCount` 와 `searchResults` 의 `evaluation.status` 를 다시 센 값이 같다). 별도 KG 행은 PASS 4, WARN 1이다.

| CQ | 모드 | 모집단 | lenient 정답 | p0 | k_min | lenient 적중 | strict 적중 | 판정 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| S1-01 | `criteria_precision_at_k` | 5,939 | 74 | 0.0125 | 2 | 3 | 2 | PASS |
| S1-02 | `criteria_precision_at_k` | 5,939 | 149 | 0.0251 | 2 | 2 | 1 | PASS |
| S1-03 | `criteria_precision_at_k` | 5,939 | 61 | 0.0103 | 2 | 0 | 0 | FAIL |
| S1-04 | `criteria_precision_at_k` | 5,939 | 80 | 0.0135 | 2 | 3 | 0 | PASS |
| S1-05 | `criteria_precision_at_k` | 5,939 | 110 | 0.0185 | 2 | 7 | 3 | PASS |
| S1-06 | `criteria_precision_at_k` | 5,939 | 760 | 0.1280 | 4 | 5 | 5 | PASS |
| S2-01 | `criteria_precision_at_k` | 1,619 | 674 | 0.4163 | 8 | 10 | 10 | PASS |
| S2-02 | `filter_conformance` | 198 | 198 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S2-03 | `filter_conformance` | 121 | 121 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S3-01 | `criteria_precision_at_k` | 2,156 | 453 | 0.2101 | 5 | 8 | 8 | PASS |
| S3-02 | `filter_conformance` | 691 | 691 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S3-03 | `criteria_precision_at_k` | 641 | 131 | 0.2044 | 5 | 6 | 1 | PASS |
| S4-01 | `criteria_precision_at_k` | 779 | 27 | 0.0347 | 2 | 4 | 0 | PASS |
| S4-02 | `criteria_precision_at_k` | 4,138 | 1,921 | 0.4642 | 8 | 10 | 10 | PASS |
| S4-03 | `filter_conformance` | 16 | 16 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S5-01 | `filter_conformance` | 11 | 11 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S5-02 | `filter_conformance` | 144 | 144 | 1.0000 | 해당 없음 | 10 | 10 | PASS |
| S7-01 | `criteria_precision_at_k` | 5,939 | 198 | 0.0333 | 2 | 9 | 3 | PASS |
| S7-02 | `criteria_precision_at_k` | 5,939 | 174 | 0.0293 | 2 | 9 | 1 | PASS |
| S7-03 | `criteria_precision_at_k` | 5,939 | 63 | 0.0106 | 2 | 7 | 2 | PASS |
| E-03 | `criteria_precision_at_k` | 2,156 | 210 | 0.0974 | 4 | 4 | 0 | PASS |
| E-04 | `criteria_precision_at_k` | 5,939 | 31 | 0.0052 | 2 | 2 | 1 | PASS |
| E-05 | `criteria_precision_at_k` | 5,939 | 198 | 0.0333 | 2 | 10 | 9 | PASS |
| H-03 | `criteria_precision_at_k` | 5,939 | 652 | 0.1098 | 4 | 10 | 10 | PASS |
| H-04 | `criteria_precision_at_k` | 5,939 | 652 | 0.1098 | 4 | 5 | 4 | PASS |

criteria_gold CQ 25개 중 criteria_precision_at_k 19개(PASS 18, FAIL 1), filter_conformance 6개(PASS 6), not_testable 0개다. not_testable 은 PASS 에 넣지 않는다. 사후 수정 CQ 1개(S1-03)는 따로 적는다.

FAIL 1개는 criteria_precision_at_k 의 S1-03(lenient 적중 0, strict 적중 0, k_min 2, 모집단 5,939, lenient 정답 61)이다. 정답 TDoc 은 rerank 후보 500 안에 있고 bi-encoder 순서만으로는 상위 10에 들지만 cross-encoder 가 상위 10 밖으로 내린다. 후보 풀이 아니라 순위 단계의 검색 결함이며, 정답 기준(38.331)을 결과에 맞춰 넓히지 않는다. `low_score` 의 E-01은 top_score 0.0163으로 기준(max_score 0.35 미만) 안이라 PASS 다. criteria_gold 가 아닌 17개는 모두 PASS 다.

S1-03은 결과를 본 뒤 기준을 고친 CQ다(`amended_post_hoc`). 현재 기준은 "MBS/multicast keyword in 38.331"이고, `amended_post_hoc` 에 남은 까닭은 "맨 'broadcast' 와 작업 항목 소속만으로 posSIB broadcast · 여러 작업 항목을 단 UE capability CR 이 들어왔다; 글에 MBS 또는 multicast 를 요구한다"이다. 수정한 기준으로 FAIL(lenient 적중 0, k_min 2)이다. 사후 수정 CQ 이므로 기준을 다시 고쳐 PASS 로 만들지 않는다.

검증기 출력 요약은 PASS / (전체 − SKIP − DEFER) 이며 WARN 은 통과에 넣지 않는다. 저장 metadata 의 `skipCount` 는 SKIP 과 DEFER 를 합친 수이고 `notTestableCount` 는 `skip_reason = not_testable` 인 검색 CQ 수다. 따라서 not_testable 은 분모에서 빠지고 PASS 에도 들어가지 않는다. criteria_gold 는 WARN 을 내지 않는다.

### 이전 방식 기록

> 아래 행은 기대 TDoc 목록과 recall 로 판정하던 이전 방식의 기록이다. 현재 criteria_gold 판정과 비교할 수 없으며 현재 검색 품질의 근거로 쓰지 않는다.

| 이전 기록 | 검색 행 | 별도 KG 행 | 저장 파싱 청크 |
|---|---|---|---:|
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json` | {"PASS": 40, "FAIL": 1, "WARN": 1} | {"PASS": 2, "WARN": 3} | 213,394 |

- `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json`의 E-01: {"status": "FAIL", "top_score": 0.4697, "max_score": 0.35}
- `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json`의 ST-02: {"status": "WARN", "strategy": "B", "expected": 2052, "actual": 2544, "tolerance": "1641-2463"}

CR→TS 검증은 절 ID·prefix·Spec의 메타데이터 존재를, TS→CR은 clausesAffected를 조회한다. 후자의 top_score는 TS tokenCount다. 벡터 간 의미 일치 검증이라고 적지 않는다.

`cq_ndcg_results.json` 은 `scripts/common/cq/data-quality/llm_relevance_eval.py` 가 만든 별도 LLM 관련성 평가다. 자체 청크 단위 검색으로 nDCG@10 을 재며 자체 통과 문턱(`semantic_pass_threshold` 0.6)을 쓴다. CQ 판정 규칙이 아니다. recall 은 `cq_search_results.json` 의 `evaluation.recall` 에서 읽는데 criteria_gold 결과에는 이 칸이 없으므로 다시 돌리면 recall 칸은 비게 된다. 기록값 nDCG@10 0.8679, 자체 기준 통과 40/42, 평균 recall@10 0.0이다. 이 평가는 이번 검색 CQ 실행과 함께 다시 돌리지 않았으며, 현재 파일의 검색 품질이나 재임베딩 필요성을 이 값으로 단정하지 않는다.

## KG와 TS 연결

현재 읽기 전용 조회에서 CR/Tdoc 노드가 있는 TDoc은 5,939/5,939, Spec 번호는 28/28(대응 노드 92개), CRPack은 602/602개다. 없는 Spec과 CRPack은 0개다.

파일의 서로 다른 절 ID 2,897개를 Phase-7 절 ID 집합과 비교했다. exact 1,555개, exact 없이 하위 절 prefix만 있는 값 278개, 둘 다 없는 값 1,064개다. 해당 Spec이 Phase-7에 있는 값 1,970개와 범위 밖 927개를 구분했다. 분류 정의는 `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` 와 같다: exact 는 같은 `sectionId` 가 Phase-7 에 있는 값, prefix 는 exact 가 없고 어떤 Phase-7 ID 의 앞머리(점으로 나눈 앞부분)와 같은 값, 범위 안은 Phase-7 Spec 번호에 `-` 를 붙인 문자열로 시작하는 값이다. Phase-7 집합은 컬렉션 payload 를 순회하지 않고 적재 입력 파일 `vectordb/parsed/ts/RAN2/*/chunks.json` 과 `release-aware/release_groups.json` 에서 모았다. 두 파일의 점 합 4,817 이 `ran2_ts_sections` 점 수와 같고, exact 1,555 와 범위 안 1,970 은 컬렉션의 `sectionId` · `specNumber` 필터 count 로 따로 센 값과 같다. 이 문단의 수치는 당시 측정 기록이다. 전체 ID 존재 집계이며 절의 의미 일치 검증은 아니다.

K-01은 전체 TDoc의 CR/Tdoc 노드 존재를 확인한다. K-02는 Spec 번호마다 대응 노드가 하나라도 있는지를 한 행으로 센다. K-03은 Phase-7 `ran2_ts_sections` 에 있는 Spec 의 절 ID 를 정렬한 뒤 고정 시드로 20개를 고르고, exact 가 없으면 하위 절 prefix 를 페이지를 넘기며 찾는다. Phase-7 이 설계상 빼는 절(References · Void · ASN.1)은 Phase-7 파서 함수로 판정해 누락에서 빼고 따로 센다. K-05는 `38.` Spec의 앞 최대 10개 CR을 표본으로 삼고, 표본이 하나 이상이며 모든 표본 CR에 `MODIFIES_SECTION` 관계가 있을 때 PASS다. K-01·K-02·K-04는 확인할 키가 하나 이상이며 모두 조회된 경우에, K-03은 설계 제외 후 확인할 절이 하나 이상이며 모두 조회된 경우에 PASS다. 특정 절과 변경 내용의 일치 검사로 보지 않는다.

이번 실행의 KG 행은 K-01 5,939/5,939 PASS, K-02 28/28 PASS, K-04 602/602 PASS, K-05 표본 10개 중 10개 PASS(교차 WG 제외 1,258), K-03 WARN 이다. K-03은 표본 20개 중 설계 제외 1개(Void)를 뺀 19개에서 17개를 찾았고 실제 누락은 2개다(범위 내 절 ID 1,970, 범위 밖 927).

## 실행·종료 상태

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/validation/01_validate_search.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/validation/01_validate_search.py --skip-kg
```

입력은 `logs/tsg/RAN/formal/RAN2/phase-8/cq_test_dataset.json`, 결과는 같은 폴더의 `cq_search_results.json`이다. 실행은 앞 결과를 덮어쓴다. 빈 CQ·초기화 실패는 종료 코드 1이며 앞 결과를 유지한다. criteria_gold 정답을 만들지 못하거나 데이터셋의 질의·필터가 기준과 다르면 예외로 멈추고 결과를 쓰지 않는다. 청크 파일이 없으면 파싱 점검을 ERROR 로 남기고 실행은 이어 간다. 정상 실행은 파싱 상태가 OK이고, SKIP·DEFER를 뺀 검색 CQ가 하나 이상이며 모두 PASS이고, KG 점검도 하나 이상이며 모두 PASS일 때 종료 코드 0이다. `--skip-kg`이면 KG 조건을 생략하며, 그 밖에는 종료 코드 1이다. criteria_gold 판정은 실행 때 Neo4j 와 Qdrant 를 읽어 정답을 다시 만들므로 두 저장소가 바뀌면 같은 데이터셋이라도 모집단과 k_min 이 달라질 수 있다. not_testable 은 SKIP 으로 저장되며 유효 검색 CQ 분모에서 제외한다.

검색 CQ, 파싱 검증, KG 점검(`searchResults`, `parsingValidation`, `kgResults`)의 근거는 `logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json` 이다. 이 파일에 없는 직접 집계와 읽기 전용 조회 값은 `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` 로 다시 셌고 기록은 `logs/tsg/RAN/formal/RAN2/phase-8/direct_counts.json` 이다. 청크 파일은 한 청크씩 차례로 읽고, Neo4j 는 읽기 세션으로 조회하고, Qdrant 는 점 수 · `chunkType` 필터 count · Phase-7 `ran2_ts_sections` payload 순회만 했다. Qdrant 청크 전체 payload 순회가 필요한 값(서로 다른 TDoc, ID·본문 대조)은 재측정하지 않았다. [README](README.md), [파싱](step1_cr_parsing.md), [적재](step2_qdrant_loading.md), [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 참조한다.


## 본문 경계와 문자 복원 측정

본문 경계와 문자 복원을 반영한 측정은 이 절과 연결된 근거를 기준으로 읽습니다. 앞선 측정 절은 각 근거 파일에 대응하는 입력 이력을 보존합니다.

현재 청크 53,377개의 중복 ID는 0개이며 실제 토큰 한도 초과 청크는 0개입니다. 원문 경계 감사, 검색 DB 대조, KG와 절 연결 측정 및 두 모드 CQ를 같은 입력 세대의 근거로 연결했습니다.

| 실행 모드 | 결과 구분 | CQ 수 | 실제 상태별 수 |
| :--- | :--- | ---: | :--- |
| rerank | 검색 | 42 | PASS 40건, FAIL 2건 |
| rerank | KG | 5 | PASS 4건, WARN 1건 |
| norerank | 검색 | 42 | PASS 36건, FAIL 6건 |
| norerank | KG | 5 | PASS 4건, WARN 1건 |

파싱 판정은 두 모드 모두 OK이며 실제 프로세스 종료코드는 각각 0입니다. 각 검색 CQ와 KG 판정은 위 표와 결과 파일의 개별 상태를 따릅니다.

> 주의: 검색 CQ는 기존 데이터셋과 판정 기준으로 실행하며 명령 종료코드와 CQ 개별 판정을 구분합니다. 원문 경계 감사의 재토큰화, 저장 tokenCount 집계, 검색 및 KG 결과는 각각의 범위로 해석합니다. 입력 SHA와 실제 실행 기록으로 세대를 연결하며 이 절의 완료 범위는 RAN 수정과 연결된 검사입니다.

근거: 운영 청크 측정 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_measurement.json`), 본문 경계와 실제 반영 근거 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_repair.json`), KG와 절 연결 측정 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_links.json`), 검색 DB 대조 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_vdb.json`), rerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_rerank.json`), norerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_norerank.json`).
