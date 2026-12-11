# RAN3 Phase-9 Step-3: TR 검색 검증

`logs/tsg/RAN/formal/RAN3/phase-9/cq_test_dataset.json`의 질문으로 `ran3_tr_sections`를 검색합니다. 기대 TR 절과 `recall_at`은 자신이 구축한 범위에 맞춰 검토합니다.

## 판정 기준

| 모드 | 판정 |
|---|---|
| `prefix` | 동일 절 또는 `.`·`-` 경계를 둔 하위 절의 적중 비율이 0.5 이상이면 PASS |
| `exact_any` | 기대 절 ID 중 1개 이상 발견하면 PASS |
| `filter_check` | 필터와 반환 결과가 모두 존재하며 모든 payload가 조건과 일치하면 PASS |
| `noise_check` | `UNVERIFIED_LABELS`로 보류 |
| `none` | 검색이 필요 없는 질문으로 SKIP |
| 지원하지 않는 값 | UNKNOWN |

`prefix`·`exact_any`의 기대 절이 비어 있으면 `UNVERIFIED_LABELS`입니다. 검색 점수는 유한한 숫자여야 합니다. 질문·클라이언트가 준비되지 않으면 실패로 종료합니다.

DEFER를 제외한 유효 질문이 1개 이상이며 모두 PASS일 때 종료 코드 0입니다. SKIP·보류·알 수 없는 판정을 완료로 포함하지 않습니다. 결과 목록 일부의 표시 개수와 판정에 사용하는 `recall_at` 범위를 구분합니다.

## 실행과 결과 해석

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/validation/01_validate_search.py --collection ran3_tr_sections
```

결과는 같은 로그 폴더의 `cq_search_results.json`에 저장됩니다. 이전 실행과 비교하려면 입력·판본·검색 설정·결과를 함께 보관합니다.

필터로 선택한 전체 문서 수보다 검색 개수가 크면 모든 문서를 반환할 수 있습니다. 이 조건에서의 기대 절 발견은 검색 순위 품질과 구분해 해석합니다. 최종 답변 정확성·원문 인용·KG 연결은 [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)의 해당 검사를 따릅니다.

- [단계 안내](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
