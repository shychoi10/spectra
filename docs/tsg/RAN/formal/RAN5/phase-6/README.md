# RAN5 Phase-6: TDoc 본문 검색

RAN5 회의 기고문(TDoc)의 본문을 파싱해 `ran5_tdoc_chunks`에 적재합니다. 단말 적합성 시험과 시험 절차에 관한 기고문을 의미 검색하고, Phase-1 KG의 회사·회의·release·안건 정보로 결과를 좁힙니다. 자료와 DB는 각 PC에서 선택한 범위로 구축합니다.

## 단계와 입력

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | DOCX·DOCM 본문 파싱, 표·그림·수식 추출과 청킹 | [파싱](step1_parsing.md) |
| Step-2 | KG 메타데이터 보강, 로컬 임베딩과 Qdrant 적재 | [적재](step2_loading.md) |
| Step-3 | 원본·본문·검색 결과·필터·KG 연결 검사 | [검증](step3_validation.md) |

입력은 `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/<회의>/Docs/<TDoc 번호>/`입니다. DOC 원본은 Phase-0에서 DOCX로 변환하고, 해당 문서의 Phase-1 KG 적재를 먼저 마칩니다. 제목·제출처가 모두 비었거나 KG 연결이 부족한 경우에는 파싱 오류와 앞 단계의 적재 결과를 확인합니다. 명시적으로 등록한 KG 보충 노드와 첨부 번호의 처리 조건은 [공통 계약](../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures)을 따릅니다.

WG에 맞는 스크립트 경로와 DB를 사용합니다. 파서·메타데이터 보강·KG 검증은 공통 엔드포인트 검사를 거칩니다. 다른 WG의 등록 포트를 가리키는 환경변수는 접속 전에 거절하므로, 사용자 지정 주소도 실제 DB의 WG와 함께 확인합니다.

## 처음에는 한 문서로 확인하기

[설치 안내](../../../../../common/process/internal_install_guide.md)의 소량 검증과 자원 확인을 먼저 수행합니다. 실제 자료 한 건은 [Step-1의 선택 실행](step1_parsing.md#tdoc-한-건만-파싱보강하기)으로 처리합니다. `--tdoc`는 번호를, `--meetings`는 원본 회의 폴더를 선택합니다. 후속 보강 단계의 `--meeting`에는 03이 출력한 회의 ID를 사용합니다.

03~07의 파싱·보강 뒤에 Step-2를 진행합니다. 파싱의 선택 조건과 적재기의 실행 범위는 각각 확인합니다. 처음에는 소량 검증용 작업 소스를 사용하고, 적재 대상 컬렉션을 확인합니다. `--recreate`는 컬렉션을 교체하므로 백업과 교체 대상이 정해진 작업에서 사용합니다.

## RAN5 자료를 처리할 때

회의 폴더의 장소 접미사와 이중 밑줄은 파싱 회의 ID로 변환합니다. 예를 들어 `TSGR5_86_Electronic`은 `RAN5#86-e`, `TSGR5__101_Chicago`는 `RAN5#101`이 됩니다.

표지와 본문이 함께 있는 묶음, 중첩 ZIP 폴더, DOC·DOCX 사본, 같은 회의의 중복 문서는 공통 선택 규칙을 적용합니다. 발급 WG가 다른 TDoc 번호는 제외 사유를 기록하고, 첨부 접미사가 붙은 번호는 별도 식별자로 보존합니다. 실제 폴더와 파싱 ID를 대조한 뒤 회의 범위를 늘립니다.

작업자 수는 1부터 시작해 메모리를 확인하며 늘립니다. 문서 한 건의 파싱이 오래 걸리면 해당 문서의 크기·형식·오류를 먼저 확인합니다. 같은 출력 폴더를 여러 실행이 동시에 갱신하지 않도록 합니다.

## 검토한 보충 문서 반영

각 PC에서 표지·회의록 항목·원본 SHA를 대조해 준비한 보충 목록은 `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json`에 둡니다. 이 목록과 원본은 로컬 구축 자료입니다. 03 파서는 선택한 회의의 검증된 Word 보충 문서도 읽습니다.

`tdoc_supplement_vectors.py --wg RAN5`는 기존 결과와 비교하고, `--apply`에서 실제 파서와 등록된 로컬 인코더로 변경을 반영한 뒤 payload·벡터를 다시 읽어 확인합니다. 검증된 PPTX·XLSX와 원본·변환본 대응을 기록한 XLS는 `--native-only`로 별도 선택합니다. 슬라이드·시트·셀 좌표를 본문에 보존하며, 일반 Word 파싱과 CR 적재의 범위는 각각 유지합니다. 실행 전 목록의 검토 근거와 적용할 TDoc 범위를 확인합니다. 자세한 입력 조건은 [설계서 §2.6](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)을 참고합니다.

## 산출물과 완료 확인

결과는 `vectordb/parsed/tdocs/RAN5/<meetingId>/<tdocNumber>/`에 있습니다. `chunks.json`, `figures/index.json`, `tables/index.json`, `equations.json`을 해당 원본과 대조합니다. 표 HTML, 그림 파일·원본 부품, OMML·OLE 수식과 LaTeX의 표현 범위는 [구성 안내](../../../../../common/process/internal_components.md#document-assets)를 참고합니다.

무결성·검색 CQ·메타데이터 필터·KG 정합성 검사는 서로 다른 조건을 확인합니다. 완료 판정에는 현재 입력·판본·모델에 맞는 검사 항목과 실행 기록을 사용합니다. 비어 있는 검사 집합과 `UNVERIFIED`는 완료 근거로 사용하지 않습니다. 설계서에 보관된 과거 DB 건수나 검색 점수는 현재 PC의 목표값과 구분합니다.

TDoc 청크의 문서 유형과 TS 본문 분류용 `RRCParameter`·`CapabilityItem`·`Procedure`·`PerformanceRequirement`·`ConformanceTest`는 별도 개념입니다. Feature 정의와 관계를 추가할 때는 [검토 입력 안내](../../../../../../ontology/config/README.md)에 따라 원문 근거를 준비합니다.

## 관련 문서

- [설계 배경과 기존 관측 기록](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
- [새 회의 반영](../phase-10/README.md)
- [원본 요소 확인](../../../../../common/process/internal_user_manual.md#source-assets)
- [갱신·재임베딩 안내](../../../../../common/process/internal_update_guide.md)
