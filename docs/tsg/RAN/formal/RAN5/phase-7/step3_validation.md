# RAN5 Phase-7 Step-3: 검색 검증

`validation/01_validate_search.py`가 CQ의 질의·필터·기대 절을 선택한 TS 컬렉션의 검색 결과와 대조합니다. CQ 데이터셋과 결과는 `logs/tsg/RAN/formal/RAN5/phase-7/`에서 관리합니다. 첫 구축에서는 자신의 범위에 맞는 데이터셋을 준비하고, 기존 결과를 보존한 뒤 실행합니다.

## 판정

점수는 유한한 숫자인지도 검사합니다. 기본 검색은 `releaseAware=true` 포인트를 제외합니다. 결과가 빈 경우와 기대값이 빈 경우를 구분합니다.

| 조건 | 판정 |
|---|---|
| `filter_check` | 비어 있지 않은 필터와 반환 결과가 있고 모든 payload가 필터를 만족하면 PASS |
| `none` | 최고 점수가 CQ의 `max_score` 미만이면 PASS |
| `noise` | `UNVERIFIED_LABELS`; 정답 검토 후 사용 |
| `prefix` | 절 번호의 `.`·`-` 경계를 지킨 적중 비율이 0.5 이상이면 PASS |
| `exact_any` | 기대 절을 하나 이상 찾으면 PASS |
| 비어 있는 기대 절 | `UNVERIFIED_LABELS` |
| 지원하지 않는 모드 | `UNKNOWN` |

결과 파일의 CQ별 상태와 검색된 절·점수를 확인합니다. 완료 판정에는 평가 대상이 한 건 이상이고 모든 대상이 PASS여야 합니다. `PARTIAL`·보류·알 수 없는 모드를 통과로 집계하지 않습니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/validation/01_validate_search.py
```

CQ 검색은 정해 둔 질의의 검색 동작을 검사합니다. 생성 답변의 정확성은 별도 업무 실행에서 원문·판본·인용을 대조해 확인합니다. 기준은 [설계 문서](design-spec/tdoc_vectordb_specs%28TS%29.md), 이전 단계는 [적재 안내](step2_qdrant_loading.md)에 있습니다.
