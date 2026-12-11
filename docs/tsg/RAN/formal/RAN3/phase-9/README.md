# RAN3 Phase-9: TR 절 VectorDB

TR 절 본문을 청크로 만들어 `ran3_tr_sections`에 적재한다. Phase-5 `TechnicalReport`와의 연결 키는 `trNumber`이며 `trSectionId`는 파서의 절 식별자다.

## 입력과 실행 경로

| 단계 | 입력 | 스크립트 |
|---|---|---|
| 파싱 | `ontology/input/tsg/RAN/formal/TR/RAN3/`와 `ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json` | `tr-parser/01_parse_tr_chunks.py` |
| 적재 | `vectordb/parsed/tr/RAN3/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| 검증 | `logs/tsg/RAN/formal/RAN3/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |

스크립트 경로는 `scripts/tsg/RAN/formal/RAN3/phase-9/` 아래다. 이 단계에는 release별 추가 적재 스크립트가 등록돼 있지 않습니다.

## 구축 상태 확인

파싱 후 규격별 `chunks.json`과 `parse_summary.json`에서 실제 입력·제외 절·청크를 확인합니다. 적재 후에는 컬렉션의 ID·본문·release·status와 Phase-5 그래프의 `trNumber`를 대조합니다. `--resume`은 같은 ID의 변경 본문을 갱신하는 옵션이 아니므로, 변경 범위를 정해 다시 적재합니다.

RAN3에는 다른 WG의 release별 TR 추가 적재 경로가 등록돼 있지 않습니다. 기본 입력 폴더에서 선택한 TR을 처리하며, 과거 판본을 함께 검색하려면 수집 범위·release별 파싱·포인트 신원·검색 필터를 함께 설계하고 검증합니다. [갱신 안내](../../../../../common/process/internal_update_guide.md)를 참고합니다.

검색 검증은 [CQ 판정](step3_validation.md)을 따릅니다. 각 PC에서 선택한 원본과 실행 결과를 기준으로 완료를 판단하며, 메타데이터·KG 연결과 최종 답변 검증도 각각 확인합니다.

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
