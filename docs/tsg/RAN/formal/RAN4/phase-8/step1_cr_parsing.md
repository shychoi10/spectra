# RAN4 Phase-8 Step-1: CR 본문 파싱

`cover_sheets.json`과 `cr_documents.json`을 결합합니다. 제목·workItem은 양식 쪽을 우선하고, 변경 대상 절은 문서 메타데이터를 우선합니다. 메타데이터가 가리키는 CR 입력과 변환된 DOCX를 먼저 확인합니다. 처리해야 할 `.doc`가 변환되지 않은 경우에는 성공한 빈 파싱으로 넘기지 않고 입력 단계에서 거절합니다. 표지·식별된 보조 첨부파일은 그 역할에 따라 구분합니다.

## 내용 추출

CR 양식의 reason·summary·consequence·변경 대상 절·category·title을 헤더에, 실제 변경 제안을 본문에 담습니다. 변경 추적이 있는 삭제 내용과 숨겨진 텍스트를 문서의 표시 규칙에 맞춰 처리하며, OMML·OLE 수식·표·그림의 위치와 출처를 보존합니다. 상세 동작과 원본을 다시 여는 방법은 [추출 정책](../../../../build/standards/extraction_policy.md)을 참고합니다.

## 여러 본문 파일

`cr_attachments.continuations`는 같은 CR 폴더에 식별된 CR이 하나이고, 양식이 없는 동반 파일의 절 제목이 빠진 변경 대상 절과 일치할 때 후속 본문으로 사용합니다. `parse_single_cr`는 변경 대상 절 순서로 결합하고 통계에 continuation 처리를 남깁니다. 식별되지 않은 동반 파일을 TSG 직접 제출 CR로 승격하지 않습니다.

## 청크 전략

| 전략 | 조건과 처리 |
|---|---|
| A | 본문이 100토큰 미만이면 헤더 중심 청크로 처리 |
| B | 그 밖에 본문이 2,000토큰 미만이면 본문 한 청크 |
| C | 긴 본문에 절이 둘 이상이면 절 단위 분할 |
| D | 나머지 긴 본문은 2,000토큰·겹침 200토큰으로 분할 |

본문 분할 후 공통 `HARD_MAX` 6,500토큰을 검사합니다. 최소 50토큰 조건은 분할로 새로 생기는 짧은 조각을 다루는 조건이며 모든 원문 절의 길이를 보장하는 하한은 아닙니다. `totalChunks`에는 헤더도 포함됩니다.

청크는 `vectordb/parsed/cr/RAN4/ran4_cr_chunks.json`, 통계는 `vectordb/parsed/cr/RAN4/parse_stats.json`에 저장합니다. 파일별 원자적 저장이므로 중간 실패 때에는 청크 파일과 통계의 실행 범위를 함께 확인합니다.

다음 단계는 [Qdrant 적재](step2_qdrant_loading.md)입니다.
