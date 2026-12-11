# RAN3 Phase-8 Step-3: 검색·파싱·KG 검증

파싱 결과, 검색 CQ, KG 연결을 나누어 검사합니다. 입력은 `logs/tsg/RAN/formal/RAN3/phase-8/cq_test_dataset.json`, 결과는 같은 폴더의 `cq_search_results.json`입니다. 자신의 구축 범위에 맞는 질문과 정답 조건으로 실행합니다.

## 검색 판정

`criteria_gold` 질문은 공통 `cr_cq_gold.py`의 규격·작업 항목·절·category·release·키워드 조건을 Phase-4 CR 메타데이터와 Qdrant 헤더에 적용해 정답 집합을 구성합니다. 벡터 유사도는 정답 구성에 사용하지 않습니다.

모집단은 헤더가 있고 CQ 필터를 만족하는 TDoc입니다. 제목으로 조건을 만족한 정답은 `strict`, 제목 또는 표지의 변경 이유·요약으로 만족한 정답은 `lenient`로 보고합니다. 판정은 서로 다른 TDoc 상위 10개에서 `lenient` 적중 수를 사용합니다.

| 모드 | 판정 |
|---|---|
| `criteria_precision_at_k` | 실제 적중 수가 `k_min` 이상이면 PASS |
| `filter_conformance` | 모집단 전체가 정답일 때, 반환이 1건 이상이고 모든 payload가 필터와 일치하면 PASS |
| `not_testable` | 빈 모집단·정답 없음·현재 모집단에서 구분 가능한 문턱 없음이면 SKIP |

`k_min`은 모집단에서 비복원 추출로 최대 10개를 뽑을 때 해당 수 이상 맞힐 확률이 1/20 이하인 가장 작은 수입니다. 기저율·모집단·정답 수를 결과와 함께 읽습니다. `filter_conformance`는 필터 준수를 확인하며 순위 품질과 구분합니다. SKIP·DEFER는 PASS에 포함하지 않습니다.

질의·필터가 정답 조건과 다르면 실행을 중단합니다. 결과를 본 뒤 기준을 고친 질문은 `amended_post_hoc`로 분리합니다. 두 검색 API의 역할과 rerank·cache·점수 계약은 [공통 검색 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#cr-search-contract)을 따릅니다.

## 파싱과 KG 검사

`parsingValidation`에서 청크 필드·타입·토큰·전략 통계를 확인합니다. KG 검사는 TDoc·CR·규격·CR pack·TS 절의 연결을 대조합니다. 표본 검사와 전체 집계는 각 결과에 기록된 범위로 해석합니다. 설계상 제외한 TS 절과 실제 누락을 구분합니다.

원문 내용·메타데이터의 정확성과 최종 답변 품질은 [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)의 해당 검사를 함께 적용합니다. 검색 PASS만으로 다른 검사까지 완료한 것으로 해석하지 않습니다.

## 실행과 완료 조건

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/validation/01_validate_search.py
```

파싱 상태가 OK이고 SKIP·DEFER를 제외한 검색 CQ가 1개 이상이며 모두 PASS이고, KG 점검도 1개 이상이며 모두 PASS일 때 종료 코드 0입니다. `--skip-kg`를 명시한 실행에서는 KG 조건을 생략하며 그 범위로 결과를 해석합니다. 빈 CQ·초기화 실패는 기존 결과를 보존하고 실패로 종료합니다.

정답 집합은 실행 시점의 Neo4j·Qdrant에서 구성하므로, 비교할 때는 입력·판본·모집단·설정도 함께 기록합니다. 각 PC의 현재 결과를 기준으로 완료를 판단합니다.

- [단계 안내](README.md)
- [파싱](step1_cr_parsing.md)
- [적재](step2_qdrant_loading.md)
