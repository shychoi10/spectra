# RAN1 Phase-7: TS 절 본문 VectorDB

RAN1 TS 8개의 절 본문을 `ran1_ts_sections`에 저장한다. 최신 release 본문과 다른 과거 release 본문은 별도 포인트로 다룬다. 디스크 최신판 청크는 저장된 `release`로 Phase-3의 release-키 Section과 대조한다.

## 입력과 단계

| 단계 | 입력과 처리 | 스크립트 | 상세 문서 |
|------|-------------|----------|-----------|
| Step-1 | 수집 원본에서 최신 release 본문을 골라 절별 청크 생성 | `ts-parser/01_parse_ts_sections.py` | [파싱](step1_ts_parsing.md) |
| | release별 본문을 SHA-256으로 묶어 추가 임베딩 계획 생성 | `ts-parser/05_parse_release_sections.py` | |
| Step-2 | 최신판 청크 임베딩·적재 | `qdrant/01_load_qdrant.py` | [적재](step2_qdrant_loading.md) |
| | 최신판 payload 보완·과거 release 포인트 추가 | `qdrant/02_load_release_points.py` | |
| Step-3 | CQ 검색·원문 표본 대조·KG 절 ID 비교 | `validation/01_validate_search.py`, `02_spot_check_text.py`, `03_validate_kg_connection.py` | [검증](step3_validation.md) |

입력은 `data/corpus/tsg/RAN/formal/TS/RAN1/source/{specNumber}/Rel-{N}/`과 대응하는 `derived/{specNumber}/Rel-{N}/`의 DOCX 본문에서 공용 `ts_release_slots` 규칙으로 고른다. 같은 파일명은 source가 우선한다. 어느 판과 파일을 실제로 읽었는지는 각 `chunks.json`의 `release`·`sourceFiles`에 남는다. `ontology/input/tsg/RAN/formal/TS/RAN1/`은 이 파서의 입력이 아니다. 대상은 38.201·38.202·38.211·38.212·38.213·38.214·38.215·38.291이다.

## 저장된 파싱·적재 비교 기록

아래는 문서에 기록된 읽기 비교다. 디스크 수치는 당시 `vectordb/parsed/ts/RAN1/parse_summary.json`과 TS별 `chunks.json`을 읽어 집계했고, Qdrant는 전체 포인트의 payload를 조회해 비교했다. 파서 실행이나 DB 쓰기는 수행하지 않았다. 현재 코드를 검토한 결과와 이 저장 상태의 관측을 구분한다.

| 항목 | 값 |
|------|----|
| 파싱 대상 TS | 8 |
| 메타 절 제외 후 전체 절 | 981 |
| Void / 컨테이너 | 9 / 150 |
| 청크 대상 절 | 822 |
| 어림 10,000토큰 이상으로 나눈 절 | 17 |
| 어림값은 그 미만이나 실제 토큰 상한 때문에 나눈 절 | 28 |
| 디스크 최신판 청크 | 1,169 |
| 중복 chunkId / 빈 본문 | 0 / 0 |
| Qdrant 최신판 / 과거 release / 합계 | 994 / 1,057 / 2,051 |
| 디스크 최신판에만 있는 chunkId | 175 |
| Qdrant 최신판에만 있는 chunkId | 0 |
| 같은 최신판 chunkId의 본문 불일치 | 726 |
| 추가 임베딩 계획 / 실제 과거 release 포인트 | 1,363 / 1,057 |
| 계획에만 있는 과거 release chunkId | 306 |
| 같은 과거 release chunkId의 본문 불일치 | 864 |

기록 당시 포인트 수를 읽기 전후 두 번 조회한 결과는 모두 2,051이었고, 디스크와 DB의 청크 수·본문에는 위 차이가 있었다. 현행 기본 적재기의 `--resume`도 ID 존재 여부를 비교해 재개한다. 같은 ID의 본문 변경을 반영할 때는 별도의 갱신 또는 세대 교체 절차를 적용한다.

### TS별 저장된 파싱 집계

| TS | 절 | Void | 컨테이너 | 청크 대상 | 어림 10K 이상 | 실제 상한 분할 | 청크 |
|----|----|------|----------|-----------|--------------|----------------|------|
| 38.201 | 29 | 0 | 5 | 24 | 0 | 0 | 24 |
| 38.202 | 25 | 0 | 6 | 19 | 0 | 0 | 19 |
| 38.211 | 272 | 1 | 78 | 193 | 2 | 1 | 230 |
| 38.212 | 174 | 2 | 20 | 152 | 6 | 4 | 283 |
| 38.213 | 134 | 0 | 7 | 127 | 5 | 10 | 218 |
| 38.214 | 214 | 4 | 19 | 191 | 4 | 13 | 279 |
| 38.215 | 74 | 2 | 2 | 70 | 0 | 0 | 70 |
| 38.291 | 59 | 0 | 13 | 46 | 0 | 0 | 46 |
| 합계 | 981 | 9 | 150 | 822 | 17 | 28 | 1,169 |

## release별 본문

`05_parse_release_sections.py`는 절 번호별로 release 사이의 본문이 같은 묶음을 찾는다. 최신판 본문을 포함한 묶음은 기존 포인트의 `specReleases`를 보완하고, 나머지는 새로 임베딩할 청크로 만든다. 분할 문서에서 같은 절 번호가 다시 나오면 `-dupN` 식별자를 보존한다. 계획 안의 chunkId가 겹치면 저장하지 않는다.

저장된 `vectordb/parsed/ts/RAN1/release-aware/release_groups.json`의 집계는 최신판 묶음 822개, 추가 묶음 861개, 추가 청크 1,363개다. 기본 검색은 `releaseAware=true`를 제외한다. release를 지정한 조회는 `specReleases` 필터가 별도로 필요하다.

`logs/common/RAN1/release-aware-migration/vdb_report.json`의 네 게이트 PASS는 청크 계획이 1,057개였던 적재 기록이다. 현재 코드에는 계획의 서로 다른 point ID 수와 실제 releaseAware 포인트 수를 비교하는 다섯 번째 게이트도 있다. 위 읽기 비교에서는 계획 1,363개와 실제 1,057개를 관측했다. 이번 코드 검토에서 정식 적재 게이트는 실행하지 않았다.

## 검증 기록과 이번 확인

| 검증 | 확인한 상태 |
|------|-------------|
| 예전 공간 CQ 저장 결과 | 29/29 PASS |
| 로컬 공간 CQ 저장 결과 | 25/29 PASS, 4 FAIL |
| 원문 표본 대조 저장 결과 | 40 PASS, WARN·FAIL·SKIP 0; 분할 절 연결 45/45 OK |
| 기록 당시 디스크 절 ID와 Phase-3 JSON-LD의 직접 일치 | 0/822; Phase-3 절 ID 3,949종 |
| 기록 당시 Qdrant 절 ID와 Phase-3 JSON-LD의 직접 일치 | 0/825 |

CQ와 표본 대조는 저장된 결과의 집계이며 이번에 새로 실행한 평가가 아니다. 표본 대조 기록은 현재 파싱 집계보다 앞서 만들어져 현재 청크 전체의 정합성을 보증하지 않는다. 검색 기대값·성공 기준·baseline은 바꾸지 않았다. 자세한 출처와 판정 방식은 [검증 문서](step3_validation.md)에 있다.

## 현재 코드와 설계의 차이

현행 파서는 공용 `count_tokens`로 실제 인코더 토큰 수를 재어 분할한다. 10,000토큰 이상은 `giantSections`, 그 미만이면서 공용 HARD_MAX를 넘는 절은 `hardMaxSections`에 집계한다. 위 표의 어림값 기반 집계는 저장된 파싱 기록이며, 현행 파서를 실행해 다시 집계한 값과 구분한다. Qdrant 본문의 실제 토큰 상한은 이번 검토에서 다시 측정하지 않았다.

Spec §3.2의 “10K 미만은 단일 청크”와 Appendix A의 고정 집계는 현재 구현·디스크 집계와 차이가 있다. 현행 실행은 공용 HARD_MAX 상한을 함께 적용하는 아래 분할 계약을 따른다. HARD_MAX의 번호도 공용 청크 기준 P7-V11과 이 Spec P7-V15가 다르다.

VectorDB 절 ID는 `{specNumber}-{sectionNumber}`, Phase-3 release-aware 절 ID는 `{specNumber}-Rel-{N}-{sectionNumber}`이다. 검증기는 디스크 최신판 `chunks.json`의 `specNumber`·`release`와 원 `sectionId`의 절 식별 부분으로 KG ID를 구성해 정확히 비교한다. 이미 release를 포함한 ID는 그대로 쓴다. 원 청크 ID와 Phase-3 신원 계약은 바꾸지 않는다. 판의 출처가 없거나 메타데이터가 모순되면 통과시키지 않으며 `specReleases`로 출처를 추측하지 않는다. 위의 0/822·0/825는 원 ID를 그대로 비교한 기존 기록이고, 이 연결 방식의 전체 corpus 결과는 새로 측정하지 않았다. 이 검사는 Qdrant payload나 과거 release 추가 계획의 적재 정합성을 검증하지 않는다.

`classType`은 별도 절차 분류기가 보완하는 메타데이터다. 기록 당시 컬렉션에서 이 필드가 있는 포인트는 0개였고, 분류 스크립트의 쓰기 실행은 수행하지 않았다.

별도 [절차 분류기](../../../../../../scripts/tsg/RAN/formal/common/classification/classify_procedures.py)는 검토된 개별 절차의 전체 원문 청크·제목·판본이 일치하는 포인트에 `Procedure` 검색 메타데이터를 부여한다. 기본 실행은 조회이며 `--apply`가 payload를 변경한다.

## 실행과 산출물

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/02_spot_check_text.py --seed 42
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/03_validate_kg_connection.py
```

위 명령은 산출물 또는 DB를 쓰므로 이번 검토에서는 실행하지 않았다. 기본 적재기의 `--recreate`는 새 세대를 적재한 뒤 기존 포인트를 정리하거나 임시 컬렉션을 원 이름으로 옮긴다. 교체 범위·실패 처리와 산출물 경로는 단계 문서에 있다.

## 관련 문서

- [TS VectorDB 설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
- [공용 청크 기준](../../../../build/standards/chunking_standards.md)
- [Phase-3 TS 구조](../phase-3/README.md)
- [Phase-6 기고문 VectorDB](../phase-6/README.md)
- [Phase-8 CR VectorDB](../phase-8/README.md)
- [Phase-9 TR VectorDB](../phase-9/README.md)
- [Phase-11 갱신](../phase-11/README.md)
