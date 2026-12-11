# RAN5 Phase-6 Step-3: TDoc 검증

`validation/`의 네 검사기로 파싱 산출·검색·payload 필터·KG 연결을 각각 확인합니다. 결과는 `logs/tsg/RAN/formal/RAN5/phase-6/`에 남깁니다. 자신의 입력 범위와 실행 시점이 일치하는 리포트를 사용합니다.

| 검사 | 스크립트 | 확인할 내용 |
|---|---|---|
| 파싱 무결성 | `01_validate_data_integrity.py` | 문서·청크·필수 값·토큰 분포·그림과 표 파일 참조 |
| CQ 검색 | `04_validate_search.py` | 질의·필터·기대 TDoc·검토된 라벨과 실제 결과 |
| payload 필터 | `02_validate_metadata_filters.py` | 실제 payload로 만든 양성·음성·복합 조건 |
| KG 연결 | `03_validate_kg_consistency.py` | 선택 WG의 Neo4j와 Qdrant 식별자·유형·커버리지 |

## 판정과 범위

파싱 검사는 문서와 청크가 각각 한 건 이상인지, 읽기 오류와 필수 값 결함이 없는지 확인합니다. `chunkIndex`·`tokenCount`는 정수 범위를 검사하며 boolean을 정수 값으로 허용하지 않습니다. 그림·표의 파일 실재 비율과 추가 파일 경로도 함께 검사합니다. 저장된 `tokenCount` 분포와 실제 인코더 재계산은 구분합니다.

`topic_search`는 기대 TDoc을 하나 이상 찾으면 PASS입니다. 그 밖의 유형은 해당 기대 집합과 유형별 판정으로 확인합니다. 의도적 빈 결과는 `expect_empty`로 명시합니다. 기대 목록이 비었거나 `label_review_required`가 있으면 `UNVERIFIED_LABELS`로 보류하며, 이를 PASS로 세지 않습니다. 질문별 기대 집합의 적중률과 PASS 질문 비율도 구분해 읽습니다.

필터 검사는 실제 컬렉션 payload의 지원 필드로 사례를 만들며, 양성 결과·정확성 표본이 비거나 검사할 양성 사례가 없으면 실패합니다. `--historical-fixtures`는 별도로 보존한 고정 사례표를 사용하는 옵션입니다. 표본 커버리지 수치와 통과 조건을 구분합니다.

KG 검사는 WG 레지스트리의 주소를 따르고 다른 WG 포트로 연결되는 설정을 거절합니다. 결과에는 검사한 표본과 필드별 연결 상태를 함께 남깁니다. 존재·유형 검사를 원문 의미의 전체 검증으로 확대해 해석하지 않습니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-6/validation/01_validate_data_integrity.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-6/validation/04_validate_search.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-6/validation/02_validate_metadata_filters.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-6/validation/03_validate_kg_consistency.py
```

검사는 순차 실행합니다. 실패 항목은 원문·청크·메타데이터·필터·기대값을 대조해 해결하고 같은 범위를 재검사합니다. 파싱·적재 절차는 [Step-1](step1_parsing.md)과 [Step-2](step2_loading.md)에 있습니다.
