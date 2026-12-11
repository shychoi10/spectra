# RAN2 Phase-8: CR 본문 Vector DB

CR의 변경 이유와 요약, 변경 본문을 청크로 나누어 `ran2_cr_chunks`에 적재합니다.
Phase 4의 CR·TDoc 정보와 Phase 7의 TS 절 정보를 함께 조회할 수 있도록 문서 번호와
절 식별자를 저장합니다.

## 시작 조건과 단계

먼저 선택한 회의의 CR 원본을 내려받고 필요한 Word 변환을 마칩니다. Phase 4의
표지·CR 메타데이터를 준비하고, TS 절 연결까지 검사하려면 Phase 7의 해당 규격도
구축합니다. 원본·파싱 결과·DB는 각 PC에서 선택한 범위로 준비합니다.

| 단계 | 스크립트 | 확인할 내용 |
|---|---|---|
| [파싱](step1_cr_parsing.md) | `cr-parser/01_parse_cr_chunks.py` | 입력 분류, 본문·변경 추적·수식 처리, 청크와 통계 저장 |
| [적재](step2_qdrant_loading.md) | `qdrant/01_load_qdrant.py` | 로컬 모델, 대상 컬렉션, 재개와 본문 변경 처리 |
| [검증](step3_validation.md) | `validation/01_validate_search.py` | 파싱 구조, 검색 CQ 판정, KG와 TS 절 연결 |

스크립트 경로는 `scripts/tsg/RAN/formal/RAN2/phase-8/`입니다.
설계 기준은 [CR Vector DB 설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를
따릅니다. 현재 검색 CQ의 판정 방식과 필수 입력은 검증 문서에서 확인합니다.

## 출력과 결과 확인

파싱 결과는 `vectordb/parsed/cr/RAN2/ran2_cr_chunks.json`, 처리 통계는 같은 폴더의
`parse_stats.json`에 저장됩니다. 청크 수·TDoc 수·유형별 수·오류와 제외 분류는
자신의 실행 결과를 기준으로 확인합니다. 파일이 남아 있다는 사실만으로 이번 실행의
성공을 판단하지 말고, 실행 종료 상태와 해당 결과 파일을 함께 확인합니다.

검증 결과는 `logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json`에 저장됩니다.
`searchResults`, `parsingValidation`, `kgResults`를 구분해 확인하세요. 검색 판정과
문서 노드의 존재 확인은 서로 다른 항목입니다. 원문과 같은 내용인지, 검색된 절과
판본이 질문에 맞는지도 필요한 범위에서 별도로 대조합니다.

## 원본 요소 확인과 갱신

청크는 검색에 사용할 텍스트입니다. 표의 합친 셀, 그림 배치, 수식의 이차원 구조가
필요한 질문은 같은 판본의 원본을 함께 확인합니다. 자동 처리 범위는
[파싱 설명](step1_cr_parsing.md#본문표수식-처리), 확인 절차는
[사용자 안내의 원본 요소 확인](../../../../../common/process/internal_user_manual.md#source-assets)을
따릅니다.

같은 ID의 청크 본문을 다시 만들었다면 `--resume`만으로 갱신 완료를 판단하지 않습니다.
적재기의 기존 ID 처리 방식을 확인한 뒤 필요한 범위를 다시 적재하고 검증하세요.
새 회의의 CR 변경 반영은 [갱신 안내](../../../../../common/process/internal_update_guide.md)의
Phase 11 절차와 함께 진행합니다.
