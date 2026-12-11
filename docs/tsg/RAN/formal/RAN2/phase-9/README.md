# RAN2 Phase-9: TR 절 Vector DB

TR 본문을 절 단위 청크로 만들어 `ran2_tr_sections`에 적재합니다.
Phase 5의 `TechnicalReport`와 연결하는 키는 `trNumber`이며, `trSectionId`는
파서가 만든 절 식별자입니다.

## 입력과 실행 경로

| 단계 | 입력 | 스크립트 |
|---|---|---|
| [최신판 파싱](step1_tr_parsing.md) | `ontology/input/tsg/RAN/formal/TR/RAN2/`와 Phase 5의 `tr_documents.json` | `tr-parser/01_parse_tr_chunks.py` |
| [최신판 적재](step2_qdrant_loading.md) | `vectordb/parsed/tr/RAN2/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| [검색 검증](step3_validation.md) | `logs/tsg/RAN/formal/RAN2/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |
| release 계획 생성 | `data/corpus/tsg/RAN/formal/TR/RAN2/source/{TR}/Rel-*/`와 최신 입력 | `tr-parser/02_parse_release_chunks.py` |
| release 적재 | `vectordb/parsed/tr/RAN2/release-aware/release_groups.json` | `qdrant/02_load_release_points.py` |

스크립트 경로는 `scripts/tsg/RAN/formal/RAN2/phase-9/`입니다. 먼저 선택한 TR의
원본과 Phase 5 메타데이터를 준비합니다. 과거 release까지 활용하려면 필요한 판본을
추가로 수집하고 release 계획 생성·적재를 순서대로 실행합니다.

## 결과 확인과 갱신

최신판 청크 파일과 `parse_summary.json`에서 규격별 입력·절·청크 수를 확인합니다.
release 계획에서는 최신판과 같은 본문을 공유하는 묶음, 별도 임베딩이 필요한 묶음을
구분합니다. 일부 판본을 읽지 못한 실행을 전체 구축 완료로 판단하지 않습니다.

파일과 DB를 비교할 때는 최신층과 `releaseAware=true`인 과거층을 나누고, ID뿐 아니라
본문·판본 정보도 대조합니다. `--resume`은 같은 ID의 본문 변경을 감지하지 않습니다.
최신 로더로 컬렉션을 교체했다면 과거층의 release 적재도 다시 진행합니다.

검색 CQ 결과는 자신의 데이터 범위와 실행에서 확인합니다. PASS, 실패, 미검증, 보류
항목을 구분하고 필요한 판본·절을 실제로 찾는지 확인하세요. 표·그림·수식의 해석은
[원본 요소 확인](../../../../../common/process/internal_user_manual.md#source-assets) 절차를
함께 따릅니다.

- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
