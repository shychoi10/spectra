# RAN2 Phase-9 Step-3: TR 검색 검증

질문 데이터셋을 사용해 `ran2_tr_sections`의 최신층 검색을 검사합니다.
입력은 `logs/tsg/RAN/formal/RAN2/phase-9/cq_test_dataset.json`이며, 결과는 같은
폴더의 `cq_search_results.json`에 저장됩니다. 질문·기대 절·필터가 자신이 구축한
범위를 대상으로 하는지 먼저 확인합니다.

## 판정 규칙

| 방식 | 판정 |
|---|---|
| `prefix` | 기대 ID와 같거나 그 하위 절 경계에 맞는 ID의 적중 비율이 0.5 이상이면 PASS |
| `exact_any` | 기대 절 중 하나 이상을 찾으면 PASS |
| `filter_check` | 필터와 결과가 모두 있고 모든 결과가 필터값과 일치하면 PASS |
| `noise_check` | 검토된 정답 기준이 필요한 `UNVERIFIED_LABELS`로 기록 |
| `none` | 검색을 수행할 필요가 없는 항목을 `SKIP`으로 기록 |

`prefix`·`exact_any`의 기대 절 목록이 비어 있으면 `UNVERIFIED_LABELS`입니다.
점수는 유한한 숫자여야 합니다. `defer`로 지정한 질문은 실행 대상에서 제외해
`DEFER`로 기록하며, 실제 평가한 질문의 통과와 구분합니다.

검색은 `search_query`, 필터, `recall_at`을 사용하고 `releaseAware=true`인 과거층을
제외합니다. 절 ID의 상위 다섯 건을 표시하더라도 판정은 질문이 지정한 검색 범위로
수행합니다. 여기서 recall은 기대 절 중 찾은 절의 비율이며 Precision@5와는 다릅니다.

## 실행과 결과 해석

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-9/validation/01_validate_search.py --collection ran2_tr_sections
```

실행은 기존 결과 파일을 갱신합니다. 질문이 없거나 초기화에 실패하면 종료 코드 1로
끝납니다. 실행 대상이 한 건 이상이고 그 항목이 모두 PASS 또는 명시적 SKIP일 때
종료 코드 0을 반환합니다. FAIL·미검증·보류 상태를 검색 성공 건수에 합치지 않습니다.

검색 CQ는 답변 생성의 정확성이나 KG 연결 전체를 대신 평가하지 않습니다. 질문이
필요로 하는 판본·절과 원문 근거를 대조하고, KG·교차 DB 업무는 해당 검증도 함께
수행하세요. 결과를 본 뒤 정답이나 임계값을 바꿔 기존 결과를 통과시키지 않습니다.

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
