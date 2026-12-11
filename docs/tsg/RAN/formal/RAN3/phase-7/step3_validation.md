# Step-3: TS 검색 검증

`logs/tsg/RAN/formal/RAN3/phase-7/cq_test_dataset.json`의 질문으로 `ran3_ts_sections`를 검색합니다. 기본 검색은 `releaseAware=true`를 제외해 최신층을 대상으로 합니다. 선택한 규격·release에 맞는 기대 절을 준비한 뒤 실행합니다.

## 판정 기준

| `match_mode` | PASS 조건 또는 판정 |
|---|---|
| `filter_check` | 결과가 1건 이상이고 모든 반환 값이 지정 값과 일치 |
| `exact_any` | 기대 절 ID 중 1개 이상 발견 |
| `prefix` | 동일 절 또는 `.`·`-` 경계를 둔 하위 절에 적중한 기대 ID 비율이 0.5 이상 |
| `none` | 최고 점수가 `max_score` 미만 |
| `noise_check` | `UNVERIFIED_LABELS`로 기록하고 별도 검토 |
| 지원하지 않는 값 | `UNKNOWN` |

`exact_any`·`prefix`의 기대 절이 비어 있으면 `UNVERIFIED_LABELS`입니다. 질문이 비었거나 클라이언트를 준비하지 못해도 실행이 실패합니다. 모든 질문이 PASS일 때 종료 코드 0이며, 보류·알 수 없는 판정도 완료로 처리하지 않습니다.

판정 범위는 질문의 `recall_at`입니다. 화면과 결과의 요약 목록은 일부 항목만 보여 줄 수 있으므로 판정에 사용한 전체 범위와 구분합니다. 이 검사는 검색의 기대 절 적중을 측정합니다. 최종 답변의 정확성과 원문 인용은 답변 파이프라인에서 별도로 검토합니다.

## 결과 확인과 실행

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/validation/01_validate_search.py
```

결과는 `logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`에 저장됩니다. 같은 경로의 기존 결과를 교체하므로 비교할 실행 기록은 실행 전에 보관합니다. 저장 중 오류가 발생하면 해당 결과 파일의 이전 내용을 유지합니다.

KG 연결은 Phase-7 `sectionId`와 Phase-3의 release별 ID를 문자열로만 비교하지 않고, 규격 번호·절 번호·release를 함께 대조합니다. 원문 충실도·KG 연결 검사와 검색 관련성 검사는 각각의 결과를 확인합니다.

- [단계 안내](README.md)
- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
