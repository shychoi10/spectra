# RAN4 Phase-9 Step-3: 검색 검증

`validation/01_validate_search.py`가 선택한 TR 컬렉션과 `logs/tsg/RAN/formal/RAN4/phase-9/cq_test_dataset.json`의 기대 결과를 대조합니다. 데이터셋의 원문 근거와 라벨 검토 상태를 먼저 확인합니다. 결과는 같은 폴더의 `cq_search_results.json`에 저장합니다.

## 현재 판정

| 조건 | 판정 |
|---|---|
| `filter_check` | 비어 있지 않은 필터와 결과가 있고 모든 payload가 조건을 만족하면 PASS |
| `noise` | `max_score`가 지정된 경우 최고 점수와 비교, 지정하지 않으면 `UNVERIFIED_LABELS` |
| `none` | SKIP |
| `prefix` | 절 번호 경계를 지킨 적중 비율 0.5 이상이면 PASS |
| `exact_any` | 기대 절 하나 이상을 찾으면 PASS |
| 비어 있는 기대 절 | `UNVERIFIED_LABELS` |
| 지원하지 않는 모드 | `UNKNOWN` |

점수는 유한한 숫자인지 검사합니다. `noise`의 임계값 초과 결과는 WARN이며 통과로 세지 않습니다. SKIP·DEFER를 제외한 실제 평가 대상이 한 건 이상이고 전부 PASS일 때 종료 코드 0을 반환합니다.

기본 검색은 `releaseAware=true` 포인트를 제외합니다. 특정 release 조회에는 `specReleases` 조건을 사용합니다. 표시한 상위 몇 건과 실제 판정에 사용한 전체 결과 수를 구분해 읽습니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/validation/01_validate_search.py
```

기존 결과 파일을 보존한 뒤 실행합니다. 실패·보류 항목은 입력 판본·본문·필터·기대 절을 대조해 해결하며 검색 결과에 맞춰 라벨을 바꾸지 않습니다. 생성 답변의 정확성은 별도 업무 실행에서 원문과 인용을 확인합니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28TR%29.md)에 있습니다.
