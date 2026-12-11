# RAN2 Phase-6: TDoc 본문 검색

RAN2 회의 기고문(TDoc)을 파싱해 `ran2_tdoc_chunks`에 적재합니다. 본문 검색과 함께 Phase-1 KG의 회사·회의·release·안건 정보를 사용합니다. 원본과 DB는 각 PC에서 선택한 범위로 구축하며, 현재 상태는 자신의 파싱·적재·검증 결과에서 확인합니다.

## 단계와 입력

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | DOCX·DOCM 본문 파싱, 표·그림·수식 추출과 청킹 | [파싱](step1_parsing.md) |
| Step-2 | KG 메타데이터 보강, 로컬 임베딩과 Qdrant 적재 | [적재](step2_loading.md) |
| Step-3 | 원본·본문·검색 결과·필터·KG 연결 검사 | [검증](step3_validation.md) |

입력 문서는 `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/<회의>/Docs/<TDoc 번호>/`에서 선택합니다. 해당 문서의 Phase-1 KG 적재를 먼저 마칩니다. KG 연결·필수 메타데이터가 부족하면 파싱 단계의 오류를 확인하고 앞 단계부터 보완합니다.

실행 도구는 RAN2용 진입점이므로 RAN2 스크립트 경로를 사용합니다. Neo4j 주소는 공통 엔드포인트 검사로 확인합니다. 다른 WG의 등록 포트를 가리키는 환경변수는 접속 전에 거절하므로, 사용자 지정 주소를 쓸 때도 실제 DB의 WG를 확인합니다.

## 처음에는 한 문서로 확인하기

[설치 안내](../../../../../common/process/internal_install_guide.md)의 소량 검증과 자원 확인을 먼저 수행합니다. 실제 TDoc 한 건은 [Step-1의 선택 실행](step1_parsing.md#tdoc-한-건만-파싱보강하기)으로 처리합니다. `--tdoc`는 번호를, `--meetings`는 원본 회의 폴더를 선택합니다. 후속 보강 단계의 `--meeting`에는 파싱 결과의 회의 ID를 사용합니다.

03~07 파싱·보강 뒤에 Step-2를 진행합니다. 파싱에 사용한 선택 조건이 적재기의 전체 범위를 자동으로 좁히지는 않으므로, 소량 검증용 작업 소스와 적재 범위를 먼저 확인합니다. `--recreate`는 컬렉션을 교체하는 옵션이므로 백업과 교체 대상이 정해진 작업에서 사용합니다.

## RAN2 문서를 읽는 규칙

- 문단이 10,000개를 넘는 Running CR 등 큰 문서는 XML을 직접 읽는 경로를 사용합니다. 처음에는 작업자 수를 1로 정하고 메모리를 확인합니다.
- 표지와 규격 초안이 함께 있으면 본문 후보를 고릅니다. 중첩 ZIP 폴더, 같은 문서의 DOC·DOCX 사본, 같은 회의의 중복 문서는 공통 선택 규칙을 적용합니다.
- RAN2 번호와 다른 WG가 발급한 번호의 폴더는 제외 사유와 함께 기록합니다. 첨부 접미사가 붙은 문서는 원래 번호와 구분해 보존합니다.
- `bis`·전자회의 표기는 원본 폴더와 파싱 회의 ID를 대조합니다. 변환 예시는 Step-1에 있습니다.

본문 선택과 표·그림·수식의 보존 조건은 [공통 처리 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures)을 따릅니다.

## 산출물과 완료 확인

문서별 결과는 `vectordb/parsed/tdocs/RAN2/<meetingId>/<tdocNumber>/`에 있습니다. `chunks.json`, `figures/index.json`, `tables/index.json`, `equations.json`을 실제 원본과 대조합니다. 표·그림·수식의 표현 범위와 필요한 원본을 여는 방법은 [구성 안내](../../../../../common/process/internal_components.md#document-assets)를 참고합니다.

검증은 필수 필드와 파일의 존재, 검색 CQ, 메타데이터 필터, KG 연결을 각각 확인합니다. 비어 있는 검사 집합이나 `UNVERIFIED`는 완료 근거로 사용하지 않습니다. 현재 입력·판본에 맞는 CQ와 실행 기록을 함께 확인하며, 다른 PC의 과거 건수를 현재 목표값으로 사용하지 않습니다.

TDoc 청크의 문서 유형과 TS 본문 분류용 `RRCParameter`·`CapabilityItem`·`Procedure`·`PerformanceRequirement`·`ConformanceTest`는 별도 개념입니다. Feature의 원문 근거는 [검토 입력 안내](../../../../../../ontology/config/README.md)에 따라 준비합니다.

## 관련 문서

- [설계 배경](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
- [새 회의 반영](../phase-10/README.md)
- [원본 요소 확인](../../../../../common/process/internal_user_manual.md#source-assets)
- [갱신·재임베딩 안내](../../../../../common/process/internal_update_guide.md)
