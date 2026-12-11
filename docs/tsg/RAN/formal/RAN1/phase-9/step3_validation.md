# RAN1 Phase-9 Step-3: 검증

입력은 `logs/tsg/RAN/formal/RAN1/phase-9/cq_test_dataset.json`, 출력은 `cq_search_results.json`이다. 현재 데이터셋은 검색 39개와 KG 연결 4개로 총 43개이며, 예전 문서의 Active 26·보류 17 분류는 현재 실행 상태와 다르다.

## 현재 판정 규칙

| 방식 | CQ 수 | 현재 구현 |
|---|---:|---|
| `prefix` | 31 | 절 ID가 기대값과 같거나 기대값 뒤에 `.` 또는 `-`가 이어지면 hit. recall 0.5 이상 PASS, 빈 기대값은 `UNVERIFIED_LABELS` |
| `filter_check` | 5 | 필터와 검색 결과가 모두 있고 반환 필드가 필터값과 같으면 PASS |
| `noise_check` | 3 | CQ의 max_score보다 작으면 PASS, 같거나 크면 WARN. max_score가 0이면 `UNVERIFIED_LABELS` |
| `none` | 4 | K-1~4는 Neo4j와 Qdrant로 별도 판정 |

검색은 `search_query`를 임베딩한 벡터와 설정된 필터를 사용하며 `releaseAware=true`를 제외한다. scenario_4~6도 이 컬렉션 안에서 벡터 검색으로 실행한다. 설계의 KG 탐색·다른 컬렉션 교차와 자연어 답변 품질은 각각의 평가 범위로 대조한다. LLM 질문의 현행 CQ 판정도 기대 절이 검색되는지 측정한다.

검색 결과의 score는 유한한 수여야 하며 boolean·NaN·무한대는 입력 오류로 거절한다.

## 저장된 검색 결과

| 기록 | 결과 |
|---|---|
| `logs/tsg/RAN/formal/RAN1/phase-9/cq_search_results.json` | 43 PASS |
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p9.json` | 36 PASS · 4 FAIL · 3 WARN |

아래 표는 저장된 로컬 기록의 FAIL·WARN 항목을 보여 준다.

| CQ | 저장된 로컬 결과 |
|---|---|
| TR-CQ-3-1 | FAIL, top score 0.5694, recall 0.0 |
| TR-CQ-7-4 | FAIL, top score 0.679, recall 0.0 |
| TR-CQ-E-1 | WARN, top score 0.44, recall 해당 없음 |
| TR-CQ-E-2 | WARN, top score 0.5513, recall 해당 없음 |
| TR-CQ-E-3 | WARN, top score 0.5557, recall 해당 없음 |
| TR-CQ-LLM-1 | FAIL, top score 0.6713, recall 0.0 |
| TR-CQ-LLM-3 | FAIL, top score 0.6894, recall 0.0 |

## KG 점검의 범위

K-1은 Qdrant TR 키의 KG 존재, K-4는 버전이 0.0.0이 아닌 KG TR의 포인트 존재를 검사한다. 저장된 전수 키 비교에서 파일·Qdrant TR 26개가 모두 KG에 있다. release·status는 별도 메타데이터 대조로 판정한다.

K-2·3은 정렬 없는 `LIMIT 10` TR을 고르고 Qdrant 첫 포인트와 release·status를 비교해 80% 이상이면 PASS다. 전수 메타데이터 정확성 100%라는 설계 기준을 대체하지 않는다. K-1·4의 빈 집합 PASS, 중복 KG 노드, release 포인트 포함 범위도 점검 대상이다.

## 종료와 평가 기록

CQ 없음·클라이언트 초기화 실패는 1로 끝나며 기존 결과 파일을 보존한다. Active CQ가 한 개 이상이고 모두 PASS면 종료 코드 0, 그 밖의 판정은 1이다. 생성한 Qdrant 클라이언트는 정상·오류·중단 때 닫으며 먼저 발생한 예외를 보존한다. 결과는 원자적으로 교체해 저장 실패·중단 때 기존 보고서를 유지한다. 실행별 판정과 근거는 저장된 보고서에서 확인한다.

`cq_ndcg_results.json`은 이전 공간의 LLM 관련도 평가 기록으로 평균 nDCG@10 0.8366, recall 0.0을 담는다. 지금 파일이나 지금 벡터 공간의 품질 측정으로 옮기지 않는다. 저장된 recall 0의 원인은 이 검토에서 재실행으로 검증하지 않았다. 같은 검색 결과의 점수를 재정렬해 계산하는 nDCG는 후보 순서 지표이며, 관련 문서 검색 재현율이나 생성 답변 품질을 대신하지 않는다.

[설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)의 메타데이터·KG 정확성 100%와 자연어 답변 기준을 유지한다. 현행 판정 규칙과 K-2·3의 표본 검사는 위 범위로 해석하며, 전수 설계 기준의 충족은 해당 범위의 별도 대조로 확인한다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/validation/01_validate_search.py --collection ran1_tr_sections
```

이 명령은 검색을 실행하고 결과 파일을 교체한다.

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
