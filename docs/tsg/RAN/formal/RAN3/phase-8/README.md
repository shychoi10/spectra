# RAN3 Phase-8: CR 본문 VectorDB 구축

CR의 변경 이유·요약을 header로, 변경 본문을 body로 나눠 `ran3_cr_chunks`에 적재합니다. Phase-4의 CR 메타데이터와 Phase-7의 TS 절을 연결해 검색 결과의 문서·규격·변경 절을 확인할 수 있습니다.

## 실행 순서와 선행 입력

| 순서 | 스크립트 | 작업 | 상세 |
|---|---|---|---|
| 1 | `cr-parser/01_parse_cr_chunks.py` | CR 본문 파싱·청크 생성 | [파싱](step1_cr_parsing.md) |
| 2 | `qdrant/01_load_qdrant.py` | 로컬 임베딩·Qdrant 적재 | [적재](step2_qdrant_loading.md) |
| 3 | `validation/01_validate_search.py` | 파싱 결과·검색 CQ·KG 연결 검사 | [검증](step3_validation.md) |

스크립트는 `scripts/tsg/RAN/formal/RAN3/phase-8/` 아래에 있습니다. 먼저 선택한 CR 원본을 받고 DOCX로 변환한 뒤 Phase-4 메타데이터를 준비합니다. KG 연결 검사에는 해당 범위의 Phase-1·4 그래프와 Phase-7 TS 컬렉션도 필요합니다.

원본·변환본·파싱 결과·DB는 각 PC에서 구축합니다. 처음에는 [설치 안내](../../../../../common/process/internal_install_guide.md)의 소량 검증으로 환경과 선택 범위를 확인합니다.

## 결과를 확인하는 방법

- `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json`과 `parse_stats.json`에서 입력 수·제외 사유·오류·청크 수를 확인합니다.
- 실제 청크의 `tdocNumber`·`specNumber`·`crNumber`와 원본 파일을 대조합니다. 표·그림·수식 확인은 [원본 활용 안내](../../../../../common/process/internal_user_manual.md#source-assets)를 따릅니다.
- 적재 리포트의 성공·실패 수와 현재 컬렉션을 확인합니다. `--resume`은 기존 ID를 건너뛰므로 본문 변경은 갱신 대상으로 따로 선택합니다.
- 검색·파싱·KG 검사는 `cq_search_results.json`의 각 결과를 구분해 읽습니다. 보류한 질문과 검색을 생략한 실행의 범위도 함께 기록합니다.

## 검색 기준을 바꿀 때

`criteria_gold` 질문은 정답을 단순 목록으로 고정하는 대신 CR 메타데이터·헤더 본문의 명시적 조건으로 정답 집합을 구성합니다. 자신의 범위에 질문을 추가할 때는 질의·필터·정답 조건을 함께 정의하고 결과를 보기 전에 검토합니다. 판정 방식과 완료 조건은 [검증](step3_validation.md), 검색 API의 역할은 [공통 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#cr-search-contract)에 있습니다.

- [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)
- [범위 변경과 유지보수](../../../../../common/process/internal_update_guide.md)
