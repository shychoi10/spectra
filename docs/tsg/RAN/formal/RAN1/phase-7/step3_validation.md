# Step-3: TS 검색·원문·KG 연결 검증

CQ 검색, 원문 표본 대조, Phase-3 절 ID 비교는 서로 다른 확인이다. 아래에서 저장된 평가와 이번 읽기 비교를 구분한다. 이번 검토에서는 평가 main을 실행하거나 기존 결과 파일을 덮어쓰지 않았다.

## CQ 검색의 저장 결과

입력은 `logs/tsg/RAN/formal/RAN1/phase-7/cq_test_dataset.json`의 29개 질문이다.

| 출처 | PASS | FAIL |
|------|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-7/cq_search_results.json` (예전 공간) | 29 | 0 |
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p7.json` (로컬 공간) | 25 | 4 |

| 분류 | 질문 | 예전 공간 PASS | 로컬 공간 PASS |
|------|------|----------------|----------------|
| 기술 키워드 | 6 | 6 | 6 |
| TS 필터 | 4 | 4 | 4 |
| 의미 검색 | 4 | 4 | 3 |
| 메타데이터 필터 | 4 | 4 | 4 |
| 예외 상황 | 6 | 6 | 5 |
| 답변 품질 이름의 검색 질문 | 5 | 5 | 3 |

로컬 저장 결과의 FAIL은 TS-CQ-7-1, TS-CQ-E-1, TS-CQ-LLM-003, TS-CQ-LLM-005다. “빔 관리” 두 질문의 최고 점수는 0.4707, 의미 없는 질의의 최고 점수는 0.4502(기준 0.3 미만), HARQ-ACK 질문은 0.5796이다. 결과 파일의 검색 목록은 상위 5개까지만 남지만 판정은 각 recall_at 범위를 사용한다. 이번에 새로 검색한 점수가 아니다.

### 현재 판정 함수

| 조건 | 판정 |
|------|------|
| 메타데이터 필터 분류 | 결과가 한 건 이상이고 모든 결과가 지정 값과 같으면 PASS |
| exact_any | 기대 sectionId 중 하나라도 발견하면 PASS |
| prefix | 정확히 같은 ID 또는 기대 ID 뒤에 `.`·`-` 경계가 이어지는 ID의 발견 비율이 0.5 이상이면 PASS; 기대 ID가 비면 UNVERIFIED_LABELS |
| none | 최고 점수가 max_score 미만이면 PASS |
| noise_check | 수동 검토가 필요한 UNVERIFIED_LABELS |
| 그 밖의 모드 | UNKNOWN |

각 질문의 `recall_at` 범위로 판정하고 저장 목록에는 상위 5개를 남긴다. `score_check` 등 표에 없는 모드는 UNKNOWN이다. 모든 질문이 PASS일 때 종료 코드 0, FAIL·UNKNOWN·UNVERIFIED_LABELS가 있으면 결과를 저장한 뒤 1을 반환한다. 질문이 없거나 클라이언트 초기화가 실패한 경우에는 결과를 쓰기 전에 1을 반환한다. 위 표는 현행 구현의 계약이며 앞의 저장된 평가 수치는 당시 실행 결과다.

“답변 품질” 분류도 검색 결과만 판정한다. `logs/tsg/RAN/formal/RAN1/phase-7/cq_ndcg_results.json`은 별도의 과거 LLM 관련도 기록으로 평균 nDCG@10 0.8243, 27/29 통과다. 이 값은 검색된 10건 안에서의 순서를 재는 값이며 실제 답변의 사실성을 검증한 결과가 아니다. 이 파일의 avg_recall_at_10=0.0은 저장된 CQ 결과와 별도로 검증해야 하며, 현재 검색 recall로 사용하지 않는다.

## 원문 표본 대조의 저장 결과

출처는 `logs/tsg/RAN/formal/RAN1/phase-7/spot_check_results.json`이다. seed 42, 표본 40개이고 결과 항목의 verdict를 직접 집계하면 PASS 40, WARN·FAIL·SKIP 0이다. 분할 절 연결 요약은 45/45 OK다.

이 기록은 현재 파싱 집계보다 앞서 만들어져 현재 1,169개 청크 전체의 정합성을 보증하지 않는다. 이번 검토에서는 원문 표본 대조를 새로 실행하지 않았다.

검증기는 기준 글을 파서의 본문 읽기 함수와 별도로 추출하지만 글상자 선택·기호 글꼴 대응표 등 일부 처리는 공유한다. 기본 유사도 기준은 PASS 0.95·WARN 0.80이며 수식·표 비율에 따라 조정한다. 문서 순서와 새 절 승격 처리는 파서와 완전히 같지 않아 판정 기준의 독립성과 적용 범위는 별도 문제다.

표·그림 캡션도 본문과 같이 OMML 텍스트와 전처리된 수식 개체의 글을 포함해 대조한다.
수식이 있는 캡션은 수식 포함 여부와 문단 수 집계에도 반영한다. `--wg`로 고른 RAN1~5에
같은 검증기를 적용하며, 표본을 문서별로 묶어 현재 DOCX 한 개만 재사용한다.
여러 파일로 나뉜 규격의 반복 절 번호는 `sourceFiles` 순서와 `-dupN` 식별자로 선택한다.

## KG 절 ID 읽기 비교

기록 당시 `vectordb/parsed/ts/RAN1/`의 청크 대상 절 ID는 822종이고, `ontology/output/tsg/RAN/formal/instances/phase-3/RAN1/release-aware/sections.jsonld`의 절 ID는 3,949종이었다. 두 집합의 그대로 일치하는 값은 0개였으며, Qdrant의 절 ID 825종과 비교한 경우에도 0개였다.

Phase-7 ID는 `{specNumber}-{sectionNumber}`, Phase-3 release-aware ID는 `{specNumber}-Rel-{N}-{sectionNumber}`이다. 위 수치는 원 ID를 그대로 비교한 기존 기록이다. JSON-LD와 Qdrant를 읽은 결과이며 Neo4j의 모든 노드·속성을 대조한 결과가 아니다. ID 계약을 변경하지 않았다.

`logs/tsg/RAN/formal/RAN1/phase-7/kg_connection_results.json`의 FAIL 0/822는 Phase-3 절 수가 3,942였던 저장 기록이다. 위에 기록한 읽기 비교에서도 일치 0개지만 Phase-3 수는 다르다. 검증 스크립트는 디스크 최신판 청크 파일에 기록된 `specNumber`·`release`와 절 식별 부분으로 KG ID를 구성하고, 로더가 읽는 release-aware JSON-LD에 그 정확한 ID가 있는지 비교한다. 이미 release가 붙은 ID는 유지하며, 다른 spec·release나 문자열 접두 일치로 대신하지 않는다. release가 없는 base ID, 형식 불량·중복 chunkId·명시 메타데이터 모순은 실패한다. 옛 배열 입력은 ID 자체에 release가 있는 경우만 비교할 수 있다. 실제 빈 입력은 FAIL이고, Phase-3 파일이 없으면 결과를 새로 쓰지 않는다. PASS가 아니면 기존대로 종료 코드 1을 낸다. 전체 corpus의 이 방식 매칭률은 새로 측정하지 않았다.

## 청크 상한 확인

현행 파서는 실제 인코더 토큰 수가 HARD_MAX를 넘는 절을 나누고, `tokenCount`에도 실제 측정값을 저장한다. 기본 적재기는 저장할 본문으로 이 값을 다시 센다. 기존 청크 파일의 수치는 생성 당시 계산 방식과 함께 해석한다. Qdrant 본문의 실제 토큰 수는 이번 검토에서 다시 측정하지 않았다.

## 실행과 결과 경로

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py --collection ran1_ts_sections
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/02_spot_check_text.py --seed 42
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/03_validate_kg_connection.py
```

각 명령은 같은 phase-7 로그 디렉토리의 cq_search_results.json·spot_check_results.json·kg_connection_results.json을 쓴다. 특히 첫 명령은 저장된 예전 공간 CQ 결과를 덮어쓴다. 이번 정리에서는 실행하지 않았다.

## 관련 문서

- [README](README.md)
- [파싱](step1_ts_parsing.md)
- [적재](step2_qdrant_loading.md)
- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
