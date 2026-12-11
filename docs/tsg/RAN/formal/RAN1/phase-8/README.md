# RAN1 Phase-8: CR 본문 Vector DB

CR 문서의 변경 이유·요약을 header 청크로, 변경 본문을 body 청크로 나눠 `ran1_cr_chunks`에 적재한다. Phase-4 메타데이터와 `tdocNumber`, Phase-7 TS 절과 `sectionIds`로 연결한다.

## 공통 검색 전체 실행 요약

| 실행 모드 | 검색 CQ 전체 | PASS | FAIL | SKIP | DEFER | 별도 KG 점검 |
|---|---:|---:|---:|---:|---:|---|
| rerank | 55 | 45 | 0 | 5 | 5 | 5/5 PASS |
| norerank | 55 | 45 | 0 | 5 | 5 | 5/5 PASS |

공통 검색 API를 실제 검증기로 실행한 결과다. 모드별 결과 파일과 SHA256은 [검증 단계](step3_validation.md)에 있다. SKIP·DEFER는 PASS와 구분하며, 원본 청크·VDB 동기화 관측은 아래 개별 기록의 범위를 유지한다.


## 이전 입력·실행별 측정 기록

이하 청크·KG·검색 수치는 각 입력·실행 시점의 기록으로 보존한다. 현재 공통 검색 결과는 위 요약과 [검증 단계](step3_validation.md)의 전체 실행 근거를 사용한다.

저장된 청크는 12,506개입니다. 유형별 수는 body 10,379개, header 2,127개이며 TDoc 2,120개, 규격 22개, CR pack 522개입니다.

본문 저장 토큰 집계는 최솟값 51, 최댓값 6,468, 평균 1,472.02, 중앙값 1,230, 합계 15,278,135입니다. 토큰 수는 저장된 tokenCount를 집계한 값이며 전수 재토큰화 결과가 아닙니다.

Qdrant CR point는 12,506개이며 source의 유형별 개수와 일치합니다. TS point는 2,548개입니다. Neo4j의 TDoc 또는 CR 노드 존재 확인은 2,120/2,120, 규격은 22/22, CR pack은 522/522입니다.

source 절 식별자 1,013개에서 TS exact는 683개, prefix only는 50개, neither는 280개입니다. 규격 접두사 기준 in scope는 763개, out of scope는 250개입니다.

링크 수치는 순차 조회 집계입니다. 같은 개수의 내용 변화, 노드 유일성, TDoc의 소속 관계 또는 vector parity를 증명하지 않으며, TS 범위는 규격 접두사 기준으로 release와 version 일치를 판정하지 않습니다.

| 실행 모드 | 결과 구분 | CQ 수 | 실제 상태별 수 |
| --- | --- | ---: | --- |
| rerank | 검색 | 55 | DEFER 5개, FAIL 2개, PASS 43개, SKIP 5개 |
| rerank | KG | 5 | PASS 5개 |
| norerank | 검색 | 55 | DEFER 5개, FAIL 3개, PASS 42개, SKIP 5개 |
| norerank | KG | 5 | PASS 5개 |

두 실행 모드의 프로세스 종료코드는 각각 0으로 확인했습니다. CQ 실행의 정상 종료와 각 CQ의 PASS 판정은 별개입니다. 이 결과는 vector parity를 증명하지 않습니다.

근거: 5WG 청크·저장 토큰 집계의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), DB와 절 연결 집계 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/p8_links.json`), rerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json`), norerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/cq_norerank.json`), 5WG CQ 실행·결과 검증의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/cq_run_receipt.json`).


## 처리 단계

| 단계 | 스크립트 | 문서 |
|---|---|---|
| CR 파싱 | `cr-parser/01_parse_cr_chunks.py` | [파싱](step1_cr_parsing.md) |
| Qdrant 적재 | `qdrant/01_load_qdrant.py` | [적재](step2_qdrant_loading.md) |
| CQ·KG 검증 | `validation/01_validate_search.py` | [검증](step3_validation.md) |

스크립트 경로는 `scripts/tsg/RAN/formal/RAN1/phase-8/` 아래다. [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)의 baseline과 판정 기준은 유지한다.

## 저장된 파일·컬렉션 집계

| 항목 | 해당 실행에서 집계한 값 |
|---|---:|
| 파서가 기록한 중복 제거 후 입력 | 2,179개 |
| 파서가 기록한 오류 | 0개 |
| 파서가 CR이 아니라고 분류한 입력 | 60개 = TSG 직접 제출 59 + CR 서식 없음 1 |
| 청크가 있는 서로 다른 TDoc | 2,120개 |
| 디스크 청크 | 12,506개 = header 2,127 + body 10,379 |
| 청크 파일 크기 | 63,335,058바이트 |
| Qdrant 포인트 수 | 12,513개 = header 2,127 + body 10,386 |
| Qdrant의 서로 다른 TDoc | 재측정하지 않음 |
| 파일·Qdrant 모두에 있는 ID | 재측정하지 않음 |
| 같은 ID이지만 본문이 다름 | 재측정하지 않음 |
| ID와 본문 모두 같음 | 재측정하지 않음 |
| 파일에만 있는 ID | 재측정하지 않음 |
| Qdrant에만 있는 ID | 재측정하지 않음 |

Qdrant 점 12,513개와 header·body 수는 점 수와 `chunkType` 필터 count 로 다시 셌다. 파일보다 body 가 7개 많다. ID·본문 해시 대조와 Qdrant의 중복 `chunkId`는 컬렉션 전체 payload 순회가 필요해 재측정하지 않았다. 다시 적재한 컬렉션에 검색 CQ 를 다시 실행한 결과는 아래 「저장된 검증 결과」에 있다.

파일의 중복 `chunkId`와 빈 본문은 각각 0개다. 본문 `tokenCount`는 최소 51, 최대 6,468, 평균 1,472.02, 중앙값 1,230다. 50 미만은 0개이고 73개는 5,000을 넘는다. `chunkSectionId`가 있는 본문 청크는 8,049개다. 변경 추적 표시가 있는 CR 에서 표시 없는 절을 뺀 CR 은 337개, 뺀 절은 1,899개다(`parse_stats.json` 의 `unchangedSectionsOmitted`).

필수 필드 누락은 `tdocNumber`·`specNumber`·`crNumber`·`text` 모두 0개다. header 기준 `workItem`·`meeting`·`category`·`source`·`title`은 각각 0개, `clausesAffected`는 24개가 비었고 `crPackId`가 빈 header는 0개다. `title`·`crPackId`·`tsgMeeting`은 header 청크에만 싣고 body 청크에는 비워 둔다. 메타데이터 완전성 100%로 적지 않는다.

## 분할 전략

| 전략 | 집계 당시의 분류 조건 | 서로 다른 TDoc | 청크 |
|---|---|---:|---:|
| A | 본문 100토큰 미만 | 22 | 22 |
| B | 본문 100 이상 2,000토큰 미만 | 1,385 | 2,770 |
| C | 본문 2,000토큰 이상, heading 2개 이상 | 597 | 9,245 |
| D | 나머지 긴 본문 | 116 | 469 |

분류·분할의 토큰 수는 글자 수를 4로 나눈 어림값이다. 마지막 `enforce_hard_max`는 CR별 header/body에 따로 적용하며 실제 토크나이저로 센 `tokenCount`를 남긴다. header도 다시 나뉠 수 있으므로 header 수와 CR 수를 같은 값으로 취급하지 않는다.

## 저장된 검증 결과

CQ 입력은 `logs/tsg/RAN/formal/RAN1/phase-8/cq_test_dataset.json`의 55개이며 그중 28개가 `criteria_gold` 판정이다. 나머지는 `filter_only` 7, `metadata_check` 5, `strategy_check` 4, `any` 1, 교차 검색 2와 관찰용·토큰 점검 모드 8개다. `cq_search_results.json` 은 이 데이터셋으로 현재 컬렉션에 다시 실행한 결과이고, 같은 실행의 파싱 점검은 그 실행 시점 파일 12,513개(header 2,127, body 10,386)를 대상으로 했고, 지금 파일은 12,506개다.

| 결과 파일 | 검색 행 | 별도 KG 행 |
|---|---|---|
| `logs/tsg/RAN/formal/RAN1/phase-8/cq_search_results.json` | 43 PASS, 2 FAIL, 5 SKIP(not_testable), 5 DEFER | 4 PASS, 1 WARN |

> 아래 행은 기대 TDoc 목록과 recall 로 판정하던 이전 방식의 기록이다. 현재 criteria_gold 판정과 비교할 수 없으며 현재 검색 품질의 근거로 쓰지 않는다.

| 결과 파일 | 검색 행 | 별도 KG 행 |
|---|---|---|
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p8.json` | 50 PASS, 5 DEFER | 4 PASS, 1 WARN |

이전 방식 기록의 파싱 점검은 11,956개를 대상으로 했으며 현재 파일의 검증이 아니다.

criteria_gold CQ 28개 중 criteria_precision_at_k 18개(PASS 16, FAIL 2), filter_conformance 5개(PASS 5), not_testable 5개다. not_testable 은 PASS 에 넣지 않는다. 결과를 본 뒤 기준을 고친 CQ(`amended_post_hoc`)는 0개다. FAIL 은 S5-02 와 H-04 이며, CQ별 모집단·정답 수·문턱·적중 수와 판정 한계는 [검증](step3_validation.md)에 있다.

검색의 K-01 부터 K-05 까지의 DEFER 는 뒤의 `kgResults` 에서 처리하는 표지다. metadata 의 `passCount` 43, `warnCount` 0, `failCount` 2 는 검색 행만 센 수이고 KG 행은 `kgChecks`(PASS 4, WARN 1)에 따로 있다. `skipCount` 10 에는 not_testable 5 와 DEFER 5 가 함께 들어가며 not_testable 수는 `notTestableCount` 5 로 따로 남는다. 검증기 출력 요약은 PASS / (전체 − SKIP − DEFER) = 43/45 이며 WARN 은 분자에 넣지 않는다.

`any` 1개, `noise_check`, `strategy_a_check` 의 PASS 는 결과 존재 또는 관찰 기록이며 의미 정확성의 증거로 쓰지 않는다. criteria_gold 의 filter_conformance PASS 도 필터 준수만 뜻한다. 이런 PASS 의 수는 8개다.

`cq_ndcg_results.json` 은 `scripts/common/cq/data-quality/llm_relevance_eval.py` 가 만든 별도 LLM 관련성 평가다. 자체 청크 단위 검색으로 nDCG@10 을 재며 자체 통과 문턱(`semantic_pass_threshold` 0.6)을 쓴다. CQ 판정 규칙이 아니다. recall 은 `cq_search_results.json` 의 `evaluation.recall` 에서 읽는데 criteria_gold 결과에는 이 칸이 없으므로 다시 돌리면 recall 칸은 비게 된다. 기록값 nDCG@10 0.8809, 자체 기준 통과 48/55. 이 평가는 현재 컬렉션으로 다시 실행하지 않았으므로 이 값으로 현재 파일의 검색 품질이나 재임베딩 필요성을 단정하지 않는다.

## 저장된 연결 상태 확인

- `tdocNumber` 2,120개 모두 Neo4j의 CR 또는 Tdoc 노드에 존재한다. 등록된 회의로 제한하면 1,121/1,121이며 나머지 999개를 제외하는 것은 기존 K-01의 범위 제한이다.
- 서로 다른 `specNumber` 22개 모두 존재하지만 대응 Spec 노드는 67개다. 기존 K-02의 행 수 비교는 릴리스별 여러 노드를 중복 집계할 수 있다.
- `crPackId` 522개 모두 Neo4j의 CRPack 노드에 존재한다.
- 파일의 서로 다른 `sectionIds` 1,013개 중 현재 Phase-7에 같은 ID가 있는 것은 683개, 같은 ID는 없고 하위 절 prefix가 있는 것은 50개다. 나머지는 280개다. Phase-7에 해당 Spec이 있는 ID는 763개, 범위 밖 ID는 250개다.

이 조회는 노드·ID의 존재를 확인했다. 변경된 절의 의미 일치나 K-05 관계 검증 전체의 통과를 뜻하지 않는다. 기존 K-03은 20개 표본과 제한된 fallback 순회, K-05는 최대 10개 CR의 `MODIFIES` 관계 존재를 확인한다.

## 집계 근거와 후속 대조

위 수치는 `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` 로 다시 셌고 기록은 `logs/tsg/RAN/formal/RAN1/phase-8/direct_counts.json` 이다. 청크 파일은 한 청크씩 차례로 읽고, Neo4j 는 읽기 세션으로 조회하고, Qdrant 는 점 수 · `chunkType` 필터 count · Phase-7 `ran1_ts_sections` payload 순회만 했다. 청크 파일은 Phase-4 의 CR 신원·팩 수정 뒤 다시 파싱한 것이다. Qdrant 청크의 서로 다른 TDoc 과 ID·본문 대조는 컬렉션 전체 payload 순회가 필요해 재측정하지 않았다. 검색 CQ 결과 `cq_search_results.json` 은 다시 적재한 컬렉션으로 다시 만들었고, `cq_ndcg_results.json` 은 다시 만들지 않았다.

해당 실행의 토큰·메타데이터 점검, 저장 CQ 의 고정 범위와 파일의 차이, 표본·관계 존재와 의미 일치의 구분은 연결된 기록과 결정 큐에서 추적한다. 검색 CQ 28개는 기대 TDoc 목록 대신 실행 시 기준으로 정답을 만드는 criteria_gold 로 바꾸었고, RAN1 에는 결과를 본 뒤 기준을 고친 CQ 가 없다. CQ와 설계 기준을 결과에 맞춰 갱신하지 않는다.
