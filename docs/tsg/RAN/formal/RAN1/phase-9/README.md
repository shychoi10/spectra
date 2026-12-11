# RAN1 Phase-9: TR 절 VectorDB

TR 본문을 절 단위 청크로 만들어 `ran1_tr_sections`에 적재한다. Phase-5 `TechnicalReport`와 연결하는 키는 `trNumber`이며, TR 절의 `trSectionId`는 청크에서 만든 식별자다. 검색 CQ와 자연어 답변 품질은 별도 검증 대상이다.

## 입력과 실행 경로

| 단계 | 입력 | 스크립트 |
|---|---|---|
| Step-1 | `ontology/input/tsg/RAN/formal/TR/RAN1/`와 Phase-5 `tr_metadata.json` | `tr-parser/01_parse_tr_chunks.py` |
| Step-2 | `vectordb/parsed/tr/RAN1/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| Step-3 | `logs/tsg/RAN/formal/RAN1/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |
| release 묶기 | `data/corpus/tsg/RAN/formal/TR/RAN1/source/{TR}/Rel-*/`와 최신 입력 | `tr-parser/02_parse_release_chunks.py` |
| release 적재 | `vectordb/parsed/tr/RAN1/release-aware/release_groups.json` | `qdrant/02_load_release_points.py` |

스크립트 경로는 `scripts/tsg/RAN/formal/RAN1/phase-9/` 아래다. 파싱과 적재의 상세 절차는 각 Step 문서에서 설명한다.

## 입력·컬렉션 측정 기록

다음 수치는 저장된 입력·컬렉션 측정 기록이다. 당시 청크 파일과 Qdrant payload를 벡터 없이 전수 조회하고 Neo4j는 읽기 트랜잭션으로 조회했다. CQ는 기존 결과 파일을 집계했다. 실행별 입력과 결과를 함께 비교하며, `latest`는 `releaseAware=true`를 제외한 층을 뜻한다.

| 항목 | 실측 |
|---|---:|
| 청크 파일이 있는 TR | 26 |
| 파일 청크 / 고유 절 | 3,323 / 2,726 |
| 중복 청크 ID / 빈 본문 | 0 / 0 |
| Qdrant 전체 / 최신층 / release 층 | 3,242 / 3,143 / 99 |
| 파일과 최신층의 공통 ID | 3,081 |
| 파일에만 있는 ID / 최신층에만 있는 ID | 242 / 62 |
| 공통 ID 중 본문이 다른 청크 | 1,317 |
| 파일 TR / Qdrant TR의 KG 키 누락 | 0 / 0 |

이 측정의 `parse_summary.json`은 TR 26개, 절 3,538개, 제외 812개, 청크 대상 절 2,726개, giant 절 21개, 최종 청크 3,323개를 기록한다. 최종 청크 수는 파일 전수 집계와 같다. 38.742 파일은 사전과 `stats`를 담는 형식이며 청크 58개다. 같은 측정의 Qdrant에는 이 TR이 49포인트이므로 파일과 적재 상태를 실행별로 구분한다.

당시 파일의 저장된 `tokenCount`는 최소 2, 최대 6,467, 50 미만 230개다. 현행 파서의 giant 분기는 글자 수 ÷ 4 추정치를 쓰고, `enforce_hard_max`는 인코더 토크나이저로 다시 세어 최종 필드를 쓴다. 이 측정은 저장된 토큰 필드의 집계이며 벡터 입력 잘림의 별도 검사는 포함하지 않았다.

## release 계획과 적재 기록

측정 당시 `release_groups.json`은 최신 본문 묶음 493개, 다른 본문 묶음 94개, 임베딩 대상 청크 139개를 담는다. 계획의 `parse_failures` 36은 해당 계획의 입력별 파싱 상태와 함께 확인한다.

저장된 적재 리포트는 3,143 → 3,242포인트, 신규 99포인트, 네 게이트 통과를 기록한다. 같은 측정의 release 층도 99포인트이지만, 비교한 계획에는 40개 ID가 더 있고 공통 99개 가운데 62개는 본문이 다르다. 적재 리포트의 PASS는 그 실행 범위로 해석하고 계획 139개와의 일치 여부는 별도로 대조한다.

적재기의 기본 payload 갱신은 `releaseAware=true`를 제외한다. `--resume`은 청크 ID로 기존 포인트를 건너뛰므로 같은 ID의 본문·payload 변경은 별도로 대조한다. 기본 적재기의 `--recreate`는 release 층까지 교체 범위에 포함하며, 같은 포인트를 기본 적재로 다시 쓰면 release 적재가 붙인 필드도 새 payload 기준으로 바뀐다. 본문이 있는 선택 청크를 모델·클라이언트 생성 전에 확인하고, 정상·오류·중단 경로에서 소유 클라이언트를 닫는다.

## 저장된 CQ 기록

| 기록 | 결과 | 위치 |
|---|---|---|
| 이전 공간 검색 | 43 PASS | `logs/tsg/RAN/formal/RAN1/phase-9/cq_search_results.json` |
| 로컬 공간 재검증 | 36 PASS · 4 FAIL · 3 WARN | `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p9.json` |

저장된 CQ 데이터셋은 43개다. 현행 prefix 판정은 절 경계를 비교하고 빈 기대값은 `UNVERIFIED_LABELS`로 기록한다. filter 판정은 필터와 반환 결과가 모두 있고 모든 값이 맞으면 PASS다. 활성 CQ가 하나 이상이고 모두 PASS인 실행은 종료 코드 0을 반환한다. KG의 release·status 점검은 최대 10개 TR에서 각 1포인트를 비교하는 표본 검사다. 자세한 결과와 범위는 [Step-3](step3_validation.md)에 있으며, 위 저장 결과와 파일 3,323개의 재검색은 실행을 구분한다.

## 설계 기준과 구현 대조

[설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)의 Appendix A와 성공 기준은 유지한다. P9-V03·V08의 2,967과 위 측정의 파일 3,323개를 입력·실행별로 구분한다. References 하위 절 처리와 표만 있는 절의 void 판정은 파서 원문·회귀로 확인할 항목이다. 설계의 전수 KG 기준은 위 표본 점검과 별도로 검증한다.

## 관련 문서

- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
