# RAN2 Phase-7 Step-3: TS 검색 검증

선택한 범위의 TS 청크가 질문에 맞는 절을 찾는지 확인합니다. 검증기는
`ran2_ts_sections`에서 `releaseAware=true`인 과거 판본 포인트를 제외하고 최신층을
검색합니다. release별 검색이 필요한 업무는 판본을 지정하는 검색 경로도 별도로 확인합니다.

## 입력과 실행

질문 데이터셋은 `logs/tsg/RAN/formal/RAN2/phase-7/cq_test_dataset.json`입니다.
자신이 구축한 규격·절 범위와 정답 근거를 확인하고 실행하세요. 데이터셋에 적힌 정답을
검색 결과에 맞춰 바꾸는 방식으로 통과율을 높이지 않습니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/validation/01_validate_search.py
```

결과는 같은 폴더의 `cq_search_results.json`에 저장됩니다. 기존 결과를 보관할 필요가
있으면 실행 전에 별도 보관합니다. 질문별 `recall_at` 범위에서 판정하고, 검색 결과의
상세 목록에는 상위 다섯 건을 기록합니다.

## 판정 방식

| 모드 | 판정 |
|---|---|
| `filter_check` | 결과가 있고 모든 반환 값이 지정 필터 값과 같으면 PASS |
| `exact_any` | 기대 절 ID 중 하나 이상을 찾으면 PASS |
| `prefix` | 기대 ID와 같거나 그 하위 절 경계에 맞는 ID의 적중 비율이 0.5 이상이면 PASS |
| `none` | 최고 점수가 질문의 `max_score`보다 낮으면 PASS |
| `noise_check` | 수동 검토가 필요한 `UNVERIFIED_LABELS`로 기록 |
| 그 밖의 모드 | `UNKNOWN`으로 기록 |

`exact_any`·`prefix`의 기대 절 목록이 비어 있으면 `UNVERIFIED_LABELS`입니다.
검증기는 전체 질문이 PASS일 때만 종료 코드 0을 반환합니다. 빈 질문 목록, 연결 실패,
FAIL 또는 미검증 상태를 정상 통과로 해석하지 않습니다.

## 결과 해석과 KG 연결

검색 CQ는 저장된 정답·필터 기준을 검사합니다. 데이터셋에 “답변 품질”이라는 분류가
있어도 이 도구가 실제 답변 생성의 정확성을 평가하는 것은 아닙니다. 자신의 결과에서
질문 수, 상태별 수, 검색된 문서·절·판본을 함께 확인하세요.

KG 연결은 Phase 3의 release를 포함한 식별자와 Phase 7의 절 ID 표기가 다를 수 있으므로
문자열 집합의 단순 일치만으로 판단하지 않습니다. 별도 KG 정합성 검사를 함께 실행해
규격 번호·절 번호·판본에 맞는 노드를 찾는지 확인합니다.

- [개요](README.md)
- [파싱](step1_ts_parsing.md)
- [적재](step2_qdrant_loading.md)
- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
