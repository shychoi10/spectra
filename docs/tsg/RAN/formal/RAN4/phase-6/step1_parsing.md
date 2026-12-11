# RAN4 Phase-6 Step-1: TDoc 본문 파싱

다운로드·변환한 TDoc에서 절별 본문 청크와 그림·표·수식 정보를 생성합니다. 첫 검증은 문서 한 건으로 시작하고, 파싱 결과와 원본을 대조한 뒤 범위를 늘립니다.

## TDoc 한 건만 파싱·보강하기

[공통 단일 문서 재추출 절차](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract)를 따릅니다. `TDOC_PARSER`는 `scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser`, TDoc 번호는 실제 `R4-…` 값으로 지정합니다. 원본 회의 폴더와 03이 출력한 `RAN4#…` ID를 대조한 뒤 같은 문서를 03~07에서 순차 처리합니다.

파싱·보강은 로컬 산출물을 갱신합니다. Qdrant 반영 범위는 [Step-2 적재 안내](step2_loading.md)에서 별도로 확인합니다.

## 입력 선택과 식별

직속 DOCX·DOCM이 없는 묶음은 정해진 조건에서 하위 폴더를 탐색합니다. 표지와 본문이 함께 있으면 본문을 우선하고, 같은 문서의 배포 DOCX와 변환본이 있으면 공통 `docx_pick` 규칙으로 하나를 고릅니다. TDoc 번호는 폴더 이름을 공통 규칙으로 정규화하며 의미 있는 접미부는 보존합니다.

같은 회의의 여러 TDoc이 바이트가 같은 문서를 담고 있으면 KG 제목과 문서 식별 근거로 소유 문서를 대조합니다. 자기 문서가 별도로 확인되면 `documents.json`에 선택을 남기고 후속 그림·수식 단계도 같은 파일을 엽니다. 소유권을 확인하기 위한 Neo4j 연결이 실패하면 본문 파싱도 중단합니다.

첨부 번호는 확인된 부모 TDoc의 메타데이터로 보완합니다. `_createdBy='phase-6-backfill'` placeholder와 KG에 아예 없는 문서는 구분해 처리합니다. 문서 목록에 나타난 누락·중복·placeholder를 확인한 뒤 다음 단계로 진행합니다.

## 그림·표·수식과 청크

본문 청크와 함께 그림·표의 색인·원본 파일 경로를 저장합니다. 그림 부품 이름이 충돌하면 전체 부품 경로로 구분합니다. 복합 그림의 추가 파일과 비이미지 원본은 [TDoc 본문과 그림의 공통 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures)을 따릅니다.

`equations.json`은 본문에서 읽은 OMML·OLE 수식의 출처와 선형 표현을 기록합니다. OMML의 LaTeX·MathML 변환과 OLE 수식의 선형 추출은 구분합니다. OLE 항목의 LaTeX·MathML은 빈 값일 수 있고, 그림으로 저장한 수식의 처리는 별도 원본 확인이 필요합니다. 상세 절차는 [추출 정책](../../../../build/standards/extraction_policy.md)에 있습니다.

CR 양식·Text Proposal의 분리와 작은 청크 병합은 최종 `sectionTitle`과 `content`에 영향을 줍니다. 원하는 절 제목과 변경 본문이 유지되는지 선택 문서에서 확인합니다. 파서 코드를 바꾼 경우에는 실행 중인 작업을 마친 뒤 03부터 다시 처리하고 04~07·적재·검증을 이어갑니다. `--resume`은 기존 결과를 건너뛰므로 변경을 적용할 대상에는 사용하지 않습니다.

## 산출물

```text
vectordb/parsed/tdocs/RAN4/{meetingId}/{tdocNumber}/
  chunks.json
  figures/index.json, figures/media/
  tables/index.json, tables/html/
  equations.json
```

실제 문서·청크·그림·수식 수는 자신의 실행 리포트에서 확인합니다. 다음 단계는 [메타데이터와 Qdrant 적재](step2_loading.md)입니다.
