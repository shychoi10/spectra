# RAN3 Phase-7: TS 본문 VectorDB 구축

RAN3 TS의 절별 본문을 청크로 나누고 `ran3_ts_sections`에 적재합니다. 최신판 검색과 release를 지정한 검색을 지원하며, 각 실행에서 선택한 원본·파싱 결과·검색 검증 결과로 구축 상태를 확인합니다.

## 입력과 실행 순서

| 순서 | 스크립트 | 작업 | 상세 |
|---|---|---|---|
| 1 | `ts-parser/01_parse_ts_sections.py` | 최신 release 본문 파싱·청크 생성 | [파싱](step1_ts_parsing.md) |
| 2 | `ts-parser/05_parse_release_sections.py` | release별 본문을 비교해 추가 적재 계획 생성 | [파싱](step1_ts_parsing.md) |
| 3 | `qdrant/01_load_qdrant.py` | 최신판 임베딩·적재 | [적재](step2_qdrant_loading.md) |
| 4 | `qdrant/02_load_release_points.py` | 최신판 payload 보완·과거 release 본문 추가 | [적재](step2_qdrant_loading.md) |
| 5 | `validation/01_validate_search.py` | CQ 검색·판정 결과 저장 | [검증](step3_validation.md) |

규격·release 범위는 `data/corpus/tsg/RAN/formal/TS/RAN3/source/{specNumber}/Rel-{N}/`에서 선택합니다. 실제 본문 DOCX 후보는 이 폴더와 대응하는 `derived/{specNumber}/Rel-{N}/`에서 함께 찾으며, 같은 파일명의 DOCX가 양쪽에 있으면 source를 우선합니다. 공통 `ts_release_slots`가 표지·정리판을 구분해 본문 파트를 고르고, 최신판은 본문 후보가 있는 가장 높은 release 번호를 선택합니다. 최신판 파서의 대상은 코드의 `TS_SPECS`이며, 실제 읽은 release와 파일 목록은 각 `chunks.json`의 `release`·`sourceFiles`에 기록됩니다. Phase-11 수집 대상과 Phase-7 파싱 대상은 별도 설정이므로, 범위를 바꿀 때 두 목록을 함께 확인합니다.

## 구축 결과를 확인하는 방법

- `vectordb/parsed/ts/RAN3/parse_summary.json`에서 처리한 규격·절·청크와 제외 항목을 확인합니다.
- 규격별 `chunks.json`에서 원본 경로·본문·청크 ID를 확인합니다. 표·그림·수식은 [원본 확인 방법](../../../../../common/process/internal_user_manual.md#source-assets)을 함께 따릅니다.
- `release-aware/release_groups.json`과 release 적재 리포트의 처리 수·게이트를 대조합니다.
- 검색 결과는 `logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`에 저장됩니다. 실제 선택 범위에 맞는 기대 절과 판본을 사용합니다.

`--resume`은 기존 point ID를 기준으로 건너뜁니다. 같은 ID의 본문이 바뀐 경우에는 갱신할 범위를 정해 다시 적재합니다. 과거 실행의 건수나 PASS 기록은 각 PC의 현재 구축 결과와 별도로 해석합니다.

Phase-7의 `sectionId`와 Phase-3의 release별 절 ID는 형식이 다릅니다. KG 연결은 규격 번호·절 번호·release를 함께 대조하는 공통 연결 검사로 확인합니다.

공통 분류기 `scripts/tsg/RAN/formal/common/classification/classify_procedures.py`는 원문 전체·제목·판본이 검토 기록과 일치하는 개별 절차에 `classType=Procedure`를 부여합니다. 기본 적재와 별도로 실행하며, 현재 PC의 원문에 맞는 검토 기록을 준비한 뒤 조회 결과를 확인하고 적용합니다.

## 실행

저장소 루트에서 실행합니다. 처음에는 [설치 안내](../../../../../common/process/internal_install_guide.md)의 소량 검증과 범위 설정을 먼저 진행합니다.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/validation/01_validate_search.py
```

`--recreate`를 사용할 때는 백업과 교체 범위를 먼저 확인합니다. 최신판 교체 뒤에는 release 적재도 다시 수행해 선택한 판본별 본문을 맞춥니다. 컬렉션 교체의 여러 DB 작업은 하나의 트랜잭션으로 묶이지 않습니다.

## 관련 문서

- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
- [갱신 안내](../../../../../common/process/internal_update_guide.md)
