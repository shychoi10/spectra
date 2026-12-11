# RAN5 Phase-9 Step-3: 검색 검증

`validation/01_validate_search.py`가 선택한 TR 컬렉션과 `logs/tsg/RAN/formal/RAN5/phase-9/cq_test_dataset.json`의 기대 결과를 대조합니다. 데이터셋의 원문 근거와 라벨 검토 상태를 먼저 확인합니다. 결과는 같은 폴더의 `cq_search_results.json`에 저장합니다.

## 현재 판정

CQ의 `expected_section_ids`와 검색된 절 ID를 정확히 대조합니다. `min_score`를 충족한 결과에서 적중 비율 0.5 이상이고 `expected_min_rows` 이상을 찾으면 PASS, 일부만 찾으면 PARTIAL, 찾지 못하면 FAIL입니다. 기대 절이 비면 `UNVERIFIED_LABELS`입니다.

cosine 점수 하한은 반올림 전 `bi_score`에 적용합니다. 재정렬 결과에 `bi_score`가 없거나 점수·임계값이 유한한 숫자가 아니면 실패합니다. `rerank_score`는 cosine 하한과 비교하지 않습니다. 적용한 하한과 적격 결과 수는 결과 파일에 남깁니다.

파싱 검사는 파일의 필수 필드·토큰 정보를 확인합니다. KG K-01은 입력 TR의 존재, K-02는 `source_verified` TRImpact의 `IMPACTS_SPEC` 연결을 조회합니다. K-02는 영향 관계가 있는 TR의 목록을 보여 주는 검사이며 모든 입력 TR의 인과 관계를 증명하는 검사는 아닙니다.

파싱 상태 OK·CQ 전부 PASS·실행한 KG 검사 전부 PASS이면 종료 코드 0을 반환합니다. `--skip-kg`는 KG 검사를 생략한 실행으로 기록합니다. 빈 CQ·검색 초기화 실패·KG 조회 오류는 정식 통과로 세지 않습니다.

이 검증기는 `releaseAware=true` 포인트를 제외한 최신층을 검색합니다. `specReleases` 조건을 지정해도 같은 검색 범위에 적용되며, 과거 release의 추가 본문까지 조회하는 검증과 구분합니다. CQ의 `filter`에는 필드 조건 하나를 지정합니다. 표시한 상위 몇 건과 실제 판정에 사용한 전체 결과 수를 구분해 읽습니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/validation/01_validate_search.py
```

기존 결과 파일을 보존한 뒤 실행합니다. 실패·보류 항목은 입력 판본·본문·필터·기대 절을 대조해 해결하며 검색 결과에 맞춰 라벨을 바꾸지 않습니다. 생성 답변의 정확성은 별도 업무 실행에서 원문과 인용을 확인합니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28TR%29.md)에 있습니다.
