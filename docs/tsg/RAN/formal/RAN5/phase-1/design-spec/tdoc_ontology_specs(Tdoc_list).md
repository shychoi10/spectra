# Phase-1: RAN5 TDoc List 온톨로지 설계

집계 기준: 문서 끝 Appendix 기준표는 로컬 구축 당시의 수량·Release 모집단이다. 새 PC에서는 선택한 입력으로 생성·적재한 뒤 수량과 CQ 결과를 다시 측정한다. 본문은 초기 설계 기록이며 현재 실행은 [Phase-1 안내](../README.md)를 함께 따른다. 본문의 파일 수·필드 분포·이전 범위는 설계 당시 관측 기록으로 읽는다. 직접 Tdoc 수는 전체 Tdoc 계열에서 CR·LS를 뺀 수이며, Meeting 커버리지는 Tdoc에 연결된 고유 Meeting 수 / 대상 Meeting 수다. Cardinality의 상한 1(0..1)은 빈값 허용과 양립한다.

## Step 1: Domain과 Scope 결정

> 방법 적용 요약: 대상 분야와 사용 목적, 답할 질문, 사용자와 유지관리자를 먼저 정합니다.

참고 방법: [Ontology Development 101 (Noy·McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). 아래 설계 요약은 이 방법을 제품 데이터 모델에 적용한 절차를 설명합니다.

---

## 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN5 회의 문서(Tdoc) 메타데이터와 그 관계**

이 설계는 RAN5 (Radio Access Network WG5) 입력 가운데 단말(UE)의 NR Conformance Testing 관련 문서와 시험 규격을 중심으로 구성한다.

주요 Specification:
- **38.508-1/2**: NR; UE conformance specification; Common test environments
- **38.521-1~5**: NR; UE conformance specification; Radio transmit and receive (Part 1-5)
- **38.522**: NR; UE conformance specification; Applicability of conformance tests
- **38.523-1~3**: NR; UE conformance specification; Protocol (Part 1-3)
- **38.533**: NR; UE conformance specification; Radio Resource Management (RRM)

총 15개 TS (38.5xx 시리즈, 서브파트 포함 55 DOCX) — Conformance Testing 전문 WG.

### 1.2 For what are we going to use the ontology?

**표준화 엔지니어의 업무 지원**:

- Tdoc 검색 및 필터링
- Tdoc 간 관계 추적 (revision, LS)
- 회사별/기술별 기고 분석
- 회의 결과 요약

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| **표준화 엔지니어** | Tdoc 검색, 관계 추적, 경쟁사 분석 |

### 1.4 데이터 소스

| Phase | 데이터 소스 | 범위 |
| --- | --- | --- |
| **Phase-1** | **Tdoc_list (Excel)** | 37개 미팅, TDocs [P1-V01] (dedup 기준) |

데이터 경로: TDoc List Excel 파일 (미팅별 `.xlsx`)

### 1.5 전제 조건

- 선택한 회의 범위의 TDoc List Excel 수집·배치 완료. Phase-1은 이 Excel을 입력으로 읽는다.
- 당시 설계 입력은 Excel 38개 파일이었다(#98은 두 벌). 새 PC에서는 선택 범위의 파일 목록을 확인한다.
- DOC→DOCX 변환은 TDoc 본문 처리용이며 Phase-1의 선행 조건과 별도로 진행한다. Final Report는 Phase-2의 입력으로 준비한다.

### 1.6 RAN5 주요 특성

| 항목 | 값 |
| --- | --- |
| TDoc 접두사 | R5-NNNNNN (6자리) |
| 미팅 폴더 | TSGR5__{N} (더블 언더스코어 #100+) |
| 미팅 범위 | #76~#112 (37개) |
| bis 접미사 | 없음 |
| TDoc List 스키마 | 31/36/41 (3종, 41컬럼=다른 컬럼명) |
| TDoc 총 수 | [P1-V01] |
| CR 비중 | 다수 (Conformance Testing 특성) |
| 핵심 TS | 38.5xx (Conformance Testing) |
| Source 복합값 | 복수 회사 공동 제출 존재 |
| CR revision | 일부 CR 보유 |

**RAN5 고유 특성**:
- **TDoc 번호 6자리**: `R5-\d{6}` 정규식 적용
- **CR 다수**: Conformance Testing 특성상 CR 비중이 압도적. Type 분포에 WI status report, WID new, WID revised, WI summary, ToR, SID new/revised 포함
- **41컬럼 파일 8개**: 완전히 다른 컬럼명(CRnbr, Doc-type, Decision 등) → 컬럼명 정규화 매핑 필수
- **3GU 포맷 파일 2개**: 미팅번호 미포함 (#108, #110 하드코딩 매핑)
- **3GU 파일 컬럼 차이**: `Tdoc`(소문자 d), `Rel`, `Specification`, `LS_To`, `LS_Cc`
- **bis 미팅 없음**: 정규화 대상 없음
- **CR category F 다수**: 거의 전부 F (Correction) 카테고리
- **agreed 최다**: Status 최다값
- **Agreement 최다**: For 최다값 (TDoc List 메타데이터 `For` 필드 라벨 기준. Final Report 본문의 `Agreement:` 헤딩 블록과는 별개 — Phase-2 §1.6에서는 Final Report 본문에 `Agreement:` 블록이 사실상 없어 제외 대상. 두 레이어가 서로 다르므로 혼동 금지)
- **전자회의 접미사 `-e`**: #86~#96 (11개)
- **JSON-LD 밖 노드**: Neo4j 에는 Phase-4 만 만든 CR 노드 [P1-V16] 가 있다. Tdoc 라벨 없이 CR 라벨만 달려 있어 [P1-V01] · [P1-V02] 에 들지 않는다

---

## 2. Scope 정의

### 2.1 포함 (In Scope)

| 포함 | 제외 |
| --- | --- |
| Tdoc 메타데이터 | TS/TR 본문 |
| Tdoc 간 관계 (revision, LS) | Final Report (Minutes) 본문 (Phase-2에서) |
| 회의 정보 | RAN5 외 WG 데이터 |
| 회사 정보 |  |
| Work Item / Agenda Item |  |
| Release 정보 |  |

### 2.2 데이터 품질 이슈

| 이슈 | 영향 | 처리 방안 |
| --- | --- | --- |
| **TDoc 번호 6자리** | 7자리 정규식과 불일치 | `R5-\d{6}` 전용 패턴 사용 |
| **41컬럼 파일 8개** | 컬럼명 완전 상이 (Tdoc, CRnbr, Decision 등) | 41→31 컬럼명 매핑 테이블 적용 |
| **3GU 파일 2개** | 파일명에 미팅번호 없음 | #108, #110 하드코딩 매핑 |
| **3GU 컬럼 차이** | Tdoc, Rel, Specification, LS_To, LS_Cc | 3GU→31 컬럼명 매핑 |
| **컬럼 수 시기별 변화** | 31→36→41 (3가지 스키마 혼재) | 컬럼명 정규화 후 통합 처리 |
| **Source 복합값** | Company 정규화 필요 | 쉼표 분리 + 별칭 사전 정규화 |
| **Contact 빈값** | Contact 연결 불가 | hasContact 관계 0..* 처리 |
| **Release 오염값** | "-", "R1997" 등 비정상 값 | Rel- 접두사 필터링 |
| **For 대소문자 혼재** | "discussion" vs "Discussion" 혼재 | 대소문자 정규화 |

---

## 3. Competency Questions

RAN5 TDoc List는 31개 기본 컬럼 구조를 기반으로 CQ 체계를 구성한다.

### CQ1. Tdoc 기본 검색

| # | Competency Question |
| --- | --- |
| 1-1 | 특정 회의에서 특정 Work Item 관련 Tdoc 목록은? |
| 1-2 | 특정 회의에서 특정 Agenda Item 관련 Tdoc 목록은? |
| 1-3 | 특정 회의에서 특정 회사가 제출한 Tdoc 목록은? |
| 1-4 | 특정 Release에서 논의된 Tdoc 목록은? |
| 1-5 | 특정 회의에서 승인/합의된 Tdoc 목록은? |
| 1-6 | 특정 Tdoc의 결정 결과(Status)는? |
| 1-7 | 특정 Tdoc의 목적(For)은? |
| 1-8 | 특정 Tdoc의 담당자(Contact)는? |
| 1-9 | 이번 회의 전체 Agenda 목록과 설명은? |

### CQ2. Tdoc 관계 추적

| # | Competency Question |
| --- | --- |
| 2-1 | 특정 Tdoc의 이전/이후 revision은? |
| 2-2 | 특정 LS가 어디서 왔고 어디로 갔나? |
| 2-3 | 특정 Tdoc이 어떤 LS의 답변(Reply)인가? |
| 2-4 | 특정 Tdoc이 어떤 TS/Spec을 변경하나? |
| 2-5 | 특정 CR의 카테고리와 영향 범위는? |
| 2-6 | 이번 회의에서 다음 회의로 연기된 Tdoc은? |
| 2-7 | 이번 회의에 들어온 LS 목록과 관련 Agenda Item은? |

*CQ2-5: CR category는 Phase-1 TDoc List에서 확보. Clauses Affected는 36컬럼 파일 10개에서 부분 확보 + 나머지는 Phase-4 CR 문서 파싱에서.*

### CQ3. 회사/경쟁사 분석

| # | Competency Question |
| --- | --- |
| 3-1 | 특정 회사가 특정 Work Item에서 낸 기고 목록은? |
| 3-2 | 특정 Agenda Item 관련 다른 회사 기고 목록은? |
| 3-3 | 특정 Work Item에서 회사별 기고 수는? |
| 3-4 | 특정 회사의 Tdoc 중 채택된 비율은? |
| 3-5 | 특정 Tdoc과 같은 Agenda Item에서 다른 회사가 낸 Tdoc 목록은? |
| 3-6 | 특정 회사의 주력 기술 영역(Work Item별 기고 분포)은? |

### CQ4. 히스토리/요약

| # | Competency Question |
| --- | --- |
| 4-1 | 특정 기술에서 우리 회사가 이전 회의들에서 낸 기고 목록은? |
| 4-2 | 이번 회의에서 우리 회사 기고 결과 요약은? |
| 4-3 | 특정 Agenda Item에서 아직 미결(not treated)인 Tdoc은? |

---

## 4. CQ 결과 규칙

### 4.1 정렬 기준 (Default Sort Order)

| CQ 그룹 | Primary Sort | Secondary Sort | 구현 속성 |
| --- | --- | --- | --- |
| CQ1. Tdoc 기본 검색 | Meeting 번호 DESC | Agenda 번호 ASC, TDoc 번호 DESC | `meetingNumberInt DESC` |
| CQ2. Tdoc 관계 추적 | TDoc 번호 DESC | - | `tdocNumber DESC` |
| CQ3. 회사/경쟁사 분석 | Count DESC (많은 순) | Company 이름 ASC | `count DESC` |
| CQ4. 히스토리/요약 | Meeting 번호 DESC | TDoc 번호 DESC | `meetingNumberInt DESC` |

*참고: "Meeting 번호 DESC"는 `meetingNumberInt` 속성으로 정렬해야 숫자 기반 정렬이 보장됨 (문자열 정렬 시 #99 > #100 문제 발생)*

기본값은 최신순(DESC)이다. 사용자가 오래된 순서나 처음부터의 흐름을 요청하면 ASC를 적용한다.

### 4.2 결과 개수 (Default Limit)

| CQ 유형 | 기본값 | 적용 CQ |
| --- | --- | --- |
| 목록 조회 | 10 | 1-1 ~ 1-5, 1-9, 2-1 ~ 2-3, 2-6 ~ 2-7, 3-1 ~ 3-2, 3-5, 4-1, 4-3 |
| 단일 조회 | 1 | 1-6 ~ 1-8, 2-4 ~ 2-5 |
| 집계/순위 | 10 | 3-3 ~ 3-4, 3-6, 4-2 |

---

## 5. CQ vs Tdoc 메타데이터 검증

RAN5 TDoc List 컬럼 구조(31개 기본)를 기반으로 CQ 답변 가능성을 검증한다.

| # | Competency Question | 필요한 데이터 | 컬럼 존재 | 답변 가능 | 비고 |
| --- | --- | --- | --- | --- | --- |
| **CQ1. Tdoc 기본 검색** | | | | | |
| 1-1 | 특정 회의에서 특정 Work Item 관련 Tdoc 목록은? | Meeting, Related WIs | ✅ | ✅ | Meeting은 파일명에서 추출 |
| 1-2 | 특정 회의에서 특정 Agenda Item 관련 Tdoc 목록은? | Meeting, Agenda item | ✅ | ✅ | 41컬럼: Agenda (번호만, 설명 없음) |
| 1-3 | 특정 회의에서 특정 회사가 제출한 Tdoc 목록은? | Meeting, Source | ✅ | ✅ | |
| 1-4 | 특정 Release에서 논의된 Tdoc 목록은? | Release | ✅ | ✅ | |
| 1-5 | 특정 회의에서 승인/합의된 Tdoc 목록은? | Meeting, TDoc Status | ✅ | ✅ | |
| 1-6 | 특정 Tdoc의 결정 결과(Status)는? | TDoc Status | ✅ | ✅ | |
| 1-7 | 특정 Tdoc의 목적(For)은? | For | ✅ | ✅ | |
| 1-8 | 특정 Tdoc의 담당자(Contact)는? | Contact | ✅ | ✅ | 빈값 일부 |
| 1-9 | 이번 회의 전체 Agenda 목록과 설명은? | Agenda item, description | ✅ | △ | 41컬럼 파일: 설명 없음 |
| **CQ2. Tdoc 관계 추적** | | | | | |
| 2-1 | 특정 Tdoc의 이전/이후 revision은? | Is revision of, Revised to | ✅ | ✅ | 41컬럼: Replaces/Replaced-by |
| 2-2 | 특정 LS가 어디서 왔고 어디로 갔나? | Original LS, To, Cc | ✅ | ✅ | |
| 2-3 | 특정 Tdoc이 어떤 LS의 답변(Reply)인가? | Reply to, Reply in | ✅ | ✅ | |
| 2-4 | 특정 Tdoc이 어떤 TS/Spec을 변경하나? | Spec | ✅ | ✅ | |
| 2-5 | 특정 CR의 카테고리와 영향 범위는? | CR category, Clauses Affected | △ | △ | Clauses Affected: 36컬럼 10개만 |
| 2-6 | 이번 회의에서 다음 회의로 연기된 Tdoc은? | TDoc Status (postponed) | ✅ | ✅ | |
| 2-7 | 이번 회의에 들어온 LS 목록과 관련 Agenda Item은? | Type (LS in), Agenda item | ✅ | ✅ | |
| **CQ3. 회사/경쟁사 분석** | | | | | |
| 3-1 ~ 3-6 | 회사/경쟁사 분석 | Source, Related WIs, Agenda, Status | ✅ | ✅ | Source 복합값 → 정규화 필수 |
| **CQ4. 히스토리/요약** | | | | | |
| 4-1 ~ 4-3 | 히스토리/요약 | 여러 회의 데이터, Source, Status, Agenda | ✅ | ✅ | |

---

## 6. 검증 결과

### 6.1 발견된 문제와 해결

| 문제 | 해당 CQ | 해결 방법 | 상태 |
| --- | --- | --- | --- |
| **Meeting 컬럼 없음** | 1-1, 1-2, 1-3, 1-5 | Meeting 클래스 추가. 파일명에서 회의 정보 추출 | ✅ 해결 |
| **여러 회의 데이터 필요** | 4-1 | 온톨로지 구조는 지원. 전체 미팅 데이터 로드 시 답변 가능 | △ 구조 지원 |
| **Clauses Affected 부분 확보** | 2-5 | 36컬럼 파일 10개에서 부분 확보. 나머지는 Phase-4 보완 | △ Phase-4 보완 |
| **TDoc 번호 6자리** | 전체 | `R5-\d{6}` 정규식 적용. Step 7에서 상세 정의 | ✅ 해결 |
| **41컬럼 파일 컬럼명** | 전체 | 컬럼명 매핑 테이블 (Step 7 §2.1~2.2). Step 7에서 상세 정의 | ✅ 해결 |
| **3GU 파일 미팅 매핑** | 전체 | TDoc 번호 범위로 확인: #108, #110. 하드코딩 | ✅ 해결 |
| **41컬럼 Agenda 설명 누락** | 1-9 | agendaDescription null 허용 (0..1로 변경) | ✅ 해결 |

### 6.2 결론

TDoc List 컬럼 구조가 3가지 스키마(31/36/41)로 분화되었으나, 핵심 컬럼은 모두 존재. 41컬럼 파일은 컬럼명을 매핑해 공통 필드를 조회한다. Agenda 설명과 CR 영향 조항은 실제 입력의 필드 존재 여부에 따라 답변 범위가 달라진다. 설계 CQ와 구현 검증 데이터셋의 대응은 Appendix A.2에 정리했다.
RAN5 특화 이슈(6자리 TDoc, 41컬럼 매핑, 3GU 파일, CR 다수)는 파싱 단계(Step 7)에서 처리.

---

## Step 2: 기존 Ontology 재사용 검토

> 방법 적용 요약: 기존 온톨로지에서 재사용할 개념과 이 프로젝트에서 확장할 부분을 검토합니다.

---

## 1. 검토 결과

이 설계는 공통 문서·조직 개념을 재사용하고, TDoc 고유 필드와 관계를 직접 정의한다.

| 설계 대상 | 적용 방식 |
| --- | --- |
| TDoc 고유 메타데이터·revision·LS 관계 | 이 명세의 클래스와 관계로 정의 |
| 공통 문서·조직·분류 개념 | 아래 Dublin Core·FOAF·SKOS 개념 참조 |

---

## 2. 재사용 가능한 기존 Ontology

| Ontology | 정의 | 우리 용도 |
| --- | --- | --- |
| **Dublin Core (DC)** | 문서 메타데이터 표준 (제목, 작성자, 날짜 등 15개 요소) | Tdoc 기본 속성 |
| **FOAF** | 사람/조직 표현 표준 | Company, Contact |
| **SKOS** | 계층적 분류 체계 표현 표준 (상위-하위 관계) | Agenda Item 계층 (참고) |

---

## 3. 재사용 매핑

| 우리 개념 | 기존 Ontology | 매핑 |
| --- | --- | --- |
| Tdoc 제목 | Dublin Core | dc:title |
| Tdoc 번호 | Dublin Core | dc:identifier |
| Tdoc 유형 | Dublin Core | dc:type |
| Tdoc 날짜 | Dublin Core | dc:date |
| Company | FOAF | foaf:Organization |
| Contact | FOAF | foaf:Person |
| Agenda 계층 | SKOS | skos:broader, skos:narrower (참고) |

---

## 4. 직접 정의해야 할 것 (3GPP 특화)

| 개념 | 데이터 소스 (Tdoc_list 컬럼) |
| --- | --- |
| Tdoc | TDoc, Title, Abstract |
| Meeting | 파일명/TDoc 번호에서 추출 |
| Work Item | Related WIs |
| Agenda Item | Agenda item, Agenda item description |
| Release | Release |
| Spec (TS/TR) | Spec, Version |
| Company | Source |
| Contact | Contact, Contact ID |
| LS 관계 | Reply to, To, Cc, Original LS, Reply in |
| Revision 관계 | Is revision of, Revised to |
| CR 관련 | CR, CR category (Clauses Affected는 Phase-4) |
| TDoc Status | TDoc Status |
| For (목적) | For |
| Type | Type |

---

## 5. 결론

| 구분 | 내용 |
| --- | --- |
| **재사용** | Dublin Core, FOAF, SKOS 개념 참조 |
| **신규 정의** | 3GPP 특화 클래스 및 관계 |
| **데이터 소스** | 모두 Tdoc_list 메타데이터로 커버 가능 ✅ |

---

## Step 3: 중요 용어 나열

> 방법 적용 요약: 표현할 개념과 설명에 필요한 용어를 모은 뒤 클래스와 속성 후보를 구분합니다.

---

## 1. Step 3 목적

- 도메인에서 나오는 **명사, 동사를 전부 나열**
- 아직 **클래스/속성 구분 없이** 후보 용어로 정리
- Tdoc_list로 **실제로 채울 수 있는지** 검증

---

## 2. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| 파일 | Tdoc_list Excel (37개 미팅, 38개 파일) |
| 경로 | TDoc List Excel 입력 디렉토리 (미팅별 `.xlsx`) |
| 스키마 | 31컬럼(20개, 3GU 2개 포함), 36컬럼(10개), 41컬럼(8개) |
| TDoc 총 수 | [P1-V01] (dedup) |

---

## 3. 용어 나열

### 3.1 클래스 후보

| 용어 | 데이터 소스 | 채울 수 있나? | 비고 |
| --- | --- | --- | --- |
| Tdoc | TDoc 컬럼 | ✅ | 상위 클래스 |
| CR | Type 컬럼 (CR, draftCR, pCR) | ✅ | Tdoc 하위 클래스. 다수 비중 |
| LS | Type 컬럼 (LS in, LS out) | ✅ | Tdoc 하위 클래스. 소수 비중 |
| Meeting | 파일명에서 추출 | ✅ | RAN5#{N} 패턴 |
| Company | Source 컬럼 | ✅ | 파싱/정규화 필요 (복합값 존재) |
| Contact | Contact 컬럼 | ✅ | 빈값 일부 |
| WorkItem | Related WIs 컬럼 | ✅ | 파싱 필요 |
| AgendaItem | Agenda item 컬럼 | ✅ | 41컬럼: Agenda (번호만) |
| Release | Release 컬럼 | ✅ | Rel-8~19 범위 (오염값 제외) |
| Spec | Spec 컬럼 | ✅ | |
| WorkingGroup | To, Cc에서 추출 | ✅ | 파싱 필요 |

### 3.2 Object Property 후보

| 용어 | 데이터 소스 | 설명 | 채울 수 있나? |
| --- | --- | --- | --- |
| submittedBy | Source | Tdoc → Company | ✅ |
| hasContact | Contact | Tdoc → Contact | ✅ |
| relatedTo | Related WIs | Tdoc → WorkItem (다대다) | ✅ |
| belongsTo | Agenda item | Tdoc → AgendaItem | ✅ |
| targetRelease | Release | Tdoc → Release | ✅ |
| modifies | Spec | CR → Spec | ✅ |
| presentedAt | 파일명 | Tdoc → Meeting | ✅ |
| isRevisionOf | Is revision of | Tdoc → Tdoc | ✅ |
| revisedTo | Revised to | Tdoc → Tdoc | ✅ |
| replyTo | Reply to | Tdoc → Tdoc | ✅ |
| originalLS | Original LS | LS → Tdoc | ✅ |
| replyIn | Reply in | Tdoc → Tdoc | ✅ |
| sentTo | To | LS → WorkingGroup (다대다) | ✅ |
| ccTo | Cc | LS → WorkingGroup (다대다) | ✅ |
| originatedFrom | Original LS에서 추출 | LS → WorkingGroup | ✅ |

### 3.3 Data Property 후보

| 용어 | 데이터 소스 | 대상 클래스 | 채울 수 있나? |
| --- | --- | --- | --- |
| tdocNumber | TDoc | Tdoc | ✅ |
| title | Title | Tdoc | ✅ |
| abstract | Abstract | Tdoc | ✅ |
| type | Type | Tdoc | ✅ |
| status | TDoc Status | Tdoc | ✅ |
| for | For | Tdoc | ✅ |
| reservationDate | Reservation date | Tdoc | ✅ |
| uploadedDate | Uploaded | Tdoc | ✅ |
| secretaryRemarks | Secretary Remarks | Tdoc | ✅ |
| contactId | Contact ID | Contact | ✅ |
| contactName | Contact | Contact | ✅ |
| agendaNumber | Agenda item | AgendaItem | ✅ |
| agendaDescription | Agenda item description | AgendaItem | ✅ (41컬럼 없음) |
| specNumber | Spec | Spec | ✅ |
| specVersion | Version | Spec | ✅ |
| crNumber | CR | CR | ✅ |
| crRevision | CR revision | CR | ✅ (일부 보유) |
| crCategory | CR category | CR | ✅ (F 다수) |
| clausesAffected | (36컬럼 파일 10개) | CR | △ 부분 확보 |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| direction | Type에서 추출 | LS | ✅ |
| specTitle | (외부 데이터/동적 생성) | Spec | ✅ |

### 3.4 CR 영향 범위 속성

| 용어 | 데이터 소스 | 대상 클래스 | 채울 수 있나? |
| --- | --- | --- | --- |
| affectsUICC | UICC | CR | ✅ (36컬럼 파일 10개만) |
| affectsME | ME | CR | ✅ (36컬럼 파일 10개만) |
| affectsRAN | RAN | CR | ✅ (36컬럼 파일 10개만) |
| affectsCN | CN | CR | ✅ (36컬럼 파일 10개만) |

### 3.5 Meeting 속성

| 용어 | 데이터 소스 | 대상 클래스 | 채울 수 있나? |
| --- | --- | --- | --- |
| meetingNumber | 파일명 (RAN5#{N}) | Meeting | ✅ |
| canonicalMeetingNumber | meetingNumber에서 정규화 | Meeting | ✅ |
| meetingNumberInt | canonicalMeetingNumber에서 추출 | Meeting | ✅ |
| workingGroup | "RAN5" 고정 | Meeting | ✅ |

### 3.6 기타 클래스 속성

| 용어 | 데이터 소스 | 대상 클래스 | 채울 수 있나? |
| --- | --- | --- | --- |
| companyName | Source 파싱 | Company | ✅ |
| aliases | Company 정규화 | Company | ✅ |
| workItemCode | Related WIs 파싱 | WorkItem | ✅ |
| releaseName | Release | Release | ✅ |
| wgName | To, Cc 파싱 | WorkingGroup | ✅ |

---

## 4. 제외 항목

| 컬럼 | 제외 이유 |
| --- | --- |
| Agenda item sort order | 정렬용, Ontology 불필요 |
| TDoc sort order within agenda item | 정렬용, Ontology 불필요 |
| 41컬럼 Flag1~4 | 내부 관리용 플래그, 의미 불명 |
| 41컬럼 IsCurrent | 모든 값 null |
| 41컬럼 Available | Boolean (접근가능 여부), Ontology 불필요 |
| 41컬럼 Done | 내부 관리용, Ontology 불필요 |
| 41컬럼 Withdrawn | status=withdrawn과 중복 |
| 41컬럼 headerForInfo/footerForInfo | 표시용 필드 |
| 41컬럼 ogLSattachments | 첨부파일 정보, Phase-1 범위 외 |

---

## 5. 파싱 필요 항목

| 컬럼 | 이유 | 예시 |
| --- | --- | --- |
| Source | 복합 값 | "Huawei, HiSilicon" → 2개 Company |
| Related WIs | 복합 값 | "NR_UEConTest_Perf-Core" → 1개 WorkItem |
| To | 복합 값 | "SA2, CT1" → 2개 WorkingGroup |
| Cc | 복합 값 | "RAN, SA2" → 2개 WorkingGroup |
| Release | 방어 필터 | "Rel-" 접두사 없는 값("-", "R1997") 필터링 |

### 5.1 RAN5 Type 분포

| Type | 처리 |
| --- | --- |
| **CR** | **CR (하위 클래스)** |
| discussion | Tdoc (상위 클래스) |
| pCR | CR (하위 클래스) |
| Work Plan | Tdoc (상위 클래스) |
| WI status report | Tdoc (상위 클래스) |
| other | Tdoc (상위 클래스) |
| WID new | Tdoc (상위 클래스) |
| report | Tdoc (상위 클래스) |
| LS in | LS (하위 클래스) |
| WID revised | Tdoc (상위 클래스) |
| LS out | LS (하위 클래스) |
| agenda | Tdoc (상위 클래스) |
| draft TS | Tdoc (상위 클래스) |
| WI summary | Tdoc (상위 클래스) |
| draftCR | CR (하위 클래스) |
| draft TR | Tdoc (상위 클래스) |
| ToR | Tdoc (상위 클래스) |
| SID revised | Tdoc (상위 클래스) |
| SID new | Tdoc (상위 클래스) |
| TS or TR cover | Tdoc (상위 클래스) |

총합 [P1-V01]. CR 클래스 총합(CR/pCR/draftCR 포함)은 [P1-V02] 참조. LS 클래스 총합(LS in·LS out 포함)은 [P1-V03] 참조.

**RAN5 고유 Type**: WI status report, WID new, WID revised, WI summary, ToR, SID new, SID revised — 모두 Tdoc(상위 클래스)로 처리. 별도 하위 클래스 불필요 (고유 속성 없음).

### 5.2 RAN5 Status 분포

| Status | 처리 |
| --- | --- |
| **agreed** | Data Property |
| revised | Data Property |
| withdrawn | Data Property |
| noted | Data Property |
| approved | Data Property |
| available | Data Property |
| reserved | Data Property |
| endorsed | Data Property |
| postponed | Data Property |
| not pursued | Data Property |
| for email approval | Data Property |
| not concluded | Data Property |
| not treated | Data Property |
| for email agreement | Data Property |
| rejected | Data Property |

**RAN5 고유 Status**: `for email approval`, `for email agreement`, `rejected` 등 이메일 기반 상태값.

### 5.3 RAN5 For 분포

| For | 처리 |
| --- | --- |
| **Agreement** | Data Property |
| Information | Data Property |
| Endorsement | Data Property |
| Approval | Data Property |
| Discussion | Data Property |
| Action | Data Property |
| Decision | Data Property |
| Presentation | Data Property |
| discussion | Data Property (**대소문자 혼재 → 정규화**) |

**RAN5 고유 For**: Action, Presentation. 소문자 "discussion"은 "Discussion"으로 정규화.

---

---

## Step 4: 클래스와 클래스 계층 정의

> 방법 적용 요약: 상위 개념에서 내려오거나 구체적 항목에서 묶어 올라가는 방식으로 계층을 설계합니다.

---

## 1. Step 4 목적

- Step 3에서 도출한 용어를 **클래스(Class)**로 구조화
- **클래스 간 계층(hierarchy)** 정의: 상속(is-a) 관계
- **인스턴스 판별 규칙** 정의: 어떤 Tdoc이 어떤 클래스에 속하는지

---

## 2. 클래스 계층

```
owl:Thing
├── Tdoc                          # Tdoc 메타데이터 (일반)
│   ├── CR                        # Change Request (type ∈ {CR, draftCR, pCR})
│   └── LS                        # Liaison Statement (type ∈ {LS out, LS in})
├── Meeting                       # 3GPP 회의
├── Company                       # 참여 회사/조직
├── Contact                       # 문서 담당자
├── WorkItem                      # 작업 항목 (WI)
├── AgendaItem                    # 안건 항목
├── Release                       # 3GPP Release
├── Spec                          # 기술 규격 (TS/TR)
└── WorkingGroup                  # 3GPP Working Group (LS 수/발신처)
```

### 2.1 클래스 설명

| 클래스 | 설명 | 인스턴스 소스 |
| --- | --- | --- |
| **Tdoc** | 3GPP RAN5 회의 문서. CR/LS를 제외한 일반 Tdoc | Type ∉ {CR, draftCR, pCR, LS out, LS in} |
| **CR** | Change Request. Tdoc의 하위 클래스 | Type ∈ {CR, draftCR, pCR} |
| **LS** | Liaison Statement. Tdoc의 하위 클래스 | Type ∈ {LS out, LS in} |
| **Meeting** | RAN5 회의 인스턴스 | 파일명에서 추출 (37개) |
| **Company** | Tdoc을 제출한 회사/조직 | Source 컬럼 정규화 |
| **Contact** | Tdoc 담당자 | Contact + Contact ID |
| **WorkItem** | 3GPP Work Item | Related WIs 컬럼 |
| **AgendaItem** | 회의 안건 | Agenda item + description |
| **Release** | 3GPP Release | Release 컬럼 |
| **Spec** | 기술 규격 (TS/TR) | Spec 컬럼 (CR의 modifies 대상) |
| **WorkingGroup** | 3GPP Working Group | To, Cc 컬럼 (LS 수/발신처) |

### 2.2 클래스 판별

| 조건 | 속성 | 값 | 클래스 |
| --- | --- | --- | --- |
| **Property** | type | 속성 | 설명 |
| Data Property | type | CR, draftCR, pCR | **CR** |
| Data Property | type | LS out, LS in | **LS** |
| Data Property | type | 그 외 전부 | **Tdoc** |

---

## Step 5: 클래스의 속성(Property) 정의

> 방법 적용 요약: 클래스별로 필요한 특성과 다른 대상에 대한 관계를 속성으로 정의합니다.

---

## 1. Property 종류

| 종류 | 설명 | 예시 |
| --- | --- | --- |
| **Data Property** | 객체의 속성값 | tdocNumber, title, status |
| **Object Property** | 다른 객체와의 관계 | submittedBy, relatedTo |

---

## 3. Tdoc 클래스 속성

### 3.1 Object Property

| 속성명 | Range | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| submittedBy | Company | Source | Tdoc을 제출한 회사/조직. 복수 회사가 공동 제출 가능 (복합값) |
| hasContact | Contact | Contact | Tdoc의 담당자 (빈값 가능) |
| relatedTo | WorkItem | Related WIs | Tdoc이 관련된 Work Item. 다대다 |
| belongsTo | AgendaItem | Agenda item | Tdoc이 논의되는 Agenda Item |
| targetRelease | Release | Release | Tdoc이 대상으로 하는 3GPP Release (Rel-8~19) |
| presentedAt | Meeting | 파일명 | Tdoc이 발표/논의된 3GPP 회의 |
| isRevisionOf | Tdoc | Is revision of | 이 Tdoc이 수정한 이전 버전 Tdoc |
| revisedTo | Tdoc | Revised to | 이 Tdoc을 수정한 이후 버전 Tdoc. isRevisionOf의 역관계 |
| replyTo | Tdoc | Reply to | 이 Tdoc이 답변하는 대상 Tdoc |
| replyIn | Tdoc | Reply in | 이 Tdoc에 대한 답변 Tdoc (replyTo의 역관계) |

### 3.2 Data Property

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| tdocNumber | String | TDoc | Tdoc의 고유 식별자. **형식: R5-NNNNNN (6자리)** |
| title | String | Title | Tdoc의 제목 |
| abstract | String | Abstract | Tdoc의 요약 |
| type | String (Enum) | Type | Tdoc의 유형 (§5.1 분포 참조) |
| status | String (Enum) | TDoc Status | 회의에서의 결정 결과 (§5.2 분포 참조) |
| for | String (Enum) | For | Tdoc의 목적/용도 (§5.3 분포 참조) |
| reservationDate | DateTime | Reservation date | Tdoc 번호 예약 일시 |
| uploadedDate | DateTime | Uploaded | Tdoc 파일 업로드 일시 |
| secretaryRemarks | String | Secretary Remarks | 회의 간사 메모(Secretary Remarks) |

---

## 4. CR 클래스 속성 (Tdoc 상속 + 추가)

### 4.1 추가 Object Property

| 속성명 | Range | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| modifies | Spec | Spec | CR이 변경을 요청하는 대상 기술 규격 (예: 38.521-1) |

### 4.2 추가 Data Property

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| crNumber | String | CR | CR의 공식 번호. draftCR/pCR은 이 값이 없음 |
| crCategory | String (Enum) | CR category | CR의 카테고리 (F 다수, A/B/D 극소수) |
| crRevision | String | CR revision | CR의 수정 횟수 (일부 CR만 보유) |
| clausesAffected | String | Clauses Affected (36컬럼 10개) | 영향받는 조항 번호 |
| tsgCRPack | String | TSG CR Pack | TSG에 제출되는 CR Pack 번호 |
| affectsUICC | Boolean | UICC (36컬럼) | UICC 영향 여부 |
| affectsME | Boolean | ME (36컬럼) | ME 영향 여부 |
| affectsRAN | Boolean | RAN (36컬럼) | RAN 영향 여부 |
| affectsCN | Boolean | CN (36컬럼) | CN 영향 여부 |

---

## 5. LS 클래스 속성 (Tdoc 상속 + 추가)

### 5.1 추가 Object Property

| 속성명 | Range | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| sentTo | WorkingGroup | To | LS의 수신 대상 Working Group. 복수 가능 |
| ccTo | WorkingGroup | Cc | LS의 참조 대상 Working Group. 복수 가능 |
| originalLS | Tdoc | Original LS | LS in의 경우, 다른 WG에서 보낸 원본 LS 문서 번호 |
| originatedFrom | WorkingGroup | Original LS에서 WG 추출 | LS in의 발신 Working Group |

### 5.2 추가 Data Property

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| direction | String (Enum) | Type에서 추출 | LS의 방향. in(수신), out(발신) |

---

## 6. 기타 클래스 속성

### 6.1 Meeting

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| meetingNumber | String | 파일명 | 회의 번호 원본 (예: RAN5#109, RAN5#86-e) |
| canonicalMeetingNumber | String | meetingNumber에서 정규화 | 정규화된 회의 번호. `-e` suffix 제거 |
| meetingNumberInt | Integer | canonicalMeetingNumber에서 추출 | 정렬용 숫자값 |
| workingGroup | String | "RAN5" 고정 | 회의를 주관하는 Working Group |

**Meeting ID 정규화 규칙 (RAN5 — bis 없음, `-e`만 처리)**:

| 원본 | canonicalMeetingNumber | meetingNumberInt | 설명 |
| --- | --- | --- | --- |
| RAN5#86-e | RAN5#86 | 86 | `-e` 제거 |
| RAN5#109 | RAN5#109 | 109 | 변경 없음 |
| RAN5#76 | RAN5#76 | 76 | 변경 없음 |

**RAN5 정규화**: bis 변종 없음. `-e` 제거만으로 정규화 완료.

### 6.2 Company

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| companyName | String | Source 파싱 | 회사/조직의 정규화된 대표 이름 |
| aliases | List<String> | company_aliases.json | 회사의 다른 이름/변형 목록 |

### 6.3 Contact

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| contactName | String | Contact | 담당자의 이름 |
| contactId | String | Contact ID | 3GPP 시스템에서의 담당자 고유 ID |

### 6.4 WorkItem

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| workItemCode | String | Related WIs 파싱 | Work Item의 코드명 |

### 6.5 AgendaItem

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| agendaNumber | String | Agenda item | Agenda Item의 번호 |
| agendaDescription | String | Agenda item description | Agenda Item의 설명 |

### 6.6 Release

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| releaseName | String | Release | 3GPP Release 버전명 (Rel-8~19 범위) |

### 6.7 Spec

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| specNumber | String | Spec | 기술 규격 번호 (예: 38.521-1, 38.533) |
| specVersion | String | Version | 규격의 버전 |
| specTitle | String | (외부 데이터/동적 생성) | 기술 규격 제목 |

### 6.8 WorkingGroup

| 속성명 | Type | 데이터 소스 | 설명 |
| --- | --- | --- | --- |
| wgName | String | To, Cc 파싱 | Working Group 이름 |

---

## 7. 전체 Object Property 목록

| # | 속성명 | Domain | Range | 설명 |
| --- | --- | --- | --- | --- |
| 1 | submittedBy | Tdoc | Company | Tdoc을 제출한 회사 |
| 2 | hasContact | Tdoc | Contact | Tdoc의 담당자 |
| 3 | relatedTo | Tdoc | WorkItem | Tdoc이 관련된 Work Item |
| 4 | belongsTo | Tdoc | AgendaItem | Tdoc이 속한 Agenda Item |
| 5 | targetRelease | Tdoc | Release | Tdoc의 대상 Release |
| 6 | presentedAt | Tdoc | Meeting | Tdoc이 발표된 회의 |
| 7 | isRevisionOf | Tdoc | Tdoc | 이전 버전 Tdoc |
| 8 | revisedTo | Tdoc | Tdoc | 이후 버전 Tdoc |
| 9 | replyTo | Tdoc | Tdoc | 답변 대상 Tdoc |
| 10 | replyIn | Tdoc | Tdoc | 답변 Tdoc |
| 11 | modifies | CR | Spec | CR이 수정하는 Spec |
| 12 | sentTo | LS | WorkingGroup | LS 수신처 |
| 13 | ccTo | LS | WorkingGroup | LS 참조처 |
| 14 | originalLS | LS | Tdoc | 원본 LS |
| 15 | originatedFrom | LS | WorkingGroup | LS 발신 WG |

---

## 8. 전체 Data Property 목록

| # | 속성명 | Domain | Type | 설명 |
| --- | --- | --- | --- | --- |
| 1 | tdocNumber | Tdoc | String | Tdoc 고유 식별자 (**R5-NNNNNN**) |
| 2 | title | Tdoc | String | Tdoc 제목 |
| 3 | abstract | Tdoc | String | Tdoc 요약 |
| 4 | type | Tdoc | String (Enum) | Tdoc 유형 |
| 5 | status | Tdoc | String (Enum) | 결정 결과 |
| 6 | for | Tdoc | String (Enum) | 목적 |
| 7 | reservationDate | Tdoc | DateTime | 예약 일시 |
| 8 | uploadedDate | Tdoc | DateTime | 업로드 일시 |
| 9 | secretaryRemarks | Tdoc | String | 회의 간사 메모 |
| 10 | crNumber | CR | String | CR 번호 |
| 11 | crCategory | CR | String (Enum) | CR 카테고리 |
| 12 | clausesAffected | CR | String | 영향받는 조항 |
| 13 | tsgCRPack | CR | String | TSG CR Pack |
| 14 | crRevision | CR | String | CR 수정 횟수 |
| 15 | affectsUICC | CR | Boolean | UICC 영향 |
| 16 | affectsME | CR | Boolean | ME 영향 |
| 17 | affectsRAN | CR | Boolean | RAN 영향 |
| 18 | affectsCN | CR | Boolean | CN 영향 |
| 19 | direction | LS | String (Enum) | LS 방향 |
| 20 | meetingNumber | Meeting | String | 회의 번호 원본 |
| 21 | canonicalMeetingNumber | Meeting | String | 정규화된 회의 번호 |
| 22 | meetingNumberInt | Meeting | Integer | 정렬용 숫자값 |
| 23 | workingGroup | Meeting | String | 주관 WG |
| 24 | companyName | Company | String | 회사명 |
| 25 | contactName | Contact | String | 담당자 이름 |
| 26 | contactId | Contact | String | 담당자 ID |
| 27 | workItemCode | WorkItem | String | Work Item 코드 |
| 28 | agendaNumber | AgendaItem | String | Agenda 번호 |
| 29 | agendaDescription | AgendaItem | String | Agenda 설명 |
| 30 | releaseName | Release | String | Release 버전명 |
| 31 | specNumber | Spec | String | Spec 번호 |
| 32 | specVersion | Spec | String | Spec 버전 |
| 33 | specTitle | Spec | String | Spec 제목 |
| 34 | wgName | WorkingGroup | String | WG 이름 |
| 35 | aliases | Company | List<String> | 회사 별칭 목록 |

---

## 9. Inverse Property (역관계)

| 속성 | 역속성 | 설명 |
| --- | --- | --- |
| isRevisionOf | revisedTo | A가 B의 revision이면, B는 A로 revised됨 |
| replyTo | replyIn | A가 B에 대한 답변이면, B는 A에서 답변됨 |

---

## Step 6: 제약조건(Facet) 정의

> 방법 적용 요약: 속성의 값 형식, 허용 범위와 개수를 명시해 입력과 검증 규칙을 맞춥니다.

---

## 1. Step 6 목적

- Step 5에서 정의한 속성의 **제약조건(Facet)** 정의
- **Cardinality**: 속성값 개수 (0..1, 1, 0..*, 1..*)
- **필수 여부**: 인스턴스 생성 시 반드시 값이 필요한지
- **Functional**: 단일값만 허용하는지
- **Inverse**: 역관계가 있는지
- **Enumeration**: 허용되는 값 목록

---

## 2. Facet 종류

| Facet | 설명 | 예시 |
| --- | --- | --- |
| **Cardinality** | 속성값 개수 | 0..1, 1, 0..*, 1..* |
| **Required** | 필수 여부 | ✅ / ❌ |
| **Functional** | 단일값만 허용 | ✅ (최대 1개) |
| **Inverse** | 역관계 | isRevisionOf ↔ revisedTo |

### Cardinality 표기법

| 표기 | 의미 | Required | Functional |
| --- | --- | --- | --- |
| 1 | 정확히 1개 | ✅ | ✅ |
| 0..1 | 0개 또는 1개 | ❌ | ✅ |
| 1..* | 1개 이상 | ✅ | ❌ |
| 0..* | 0개 이상 | ❌ | ❌ |

---

## 3. Tdoc 클래스 속성 제약조건

### 3.1 Object Property

| 속성명 | Domain | Range | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| submittedBy | Tdoc | Company | 0..* | ❌ | 복수 회사 공동 제출 가능 |
| hasContact | Tdoc | Contact | 0..* | ❌ | 빈값 존재 → 0..* |
| relatedTo | Tdoc | WorkItem | 0..* | ❌ | 일부 Tdoc은 Related WIs 없음 |
| belongsTo | Tdoc | AgendaItem | 0..1 | ❌ | 일부 빈값 존재 |
| targetRelease | Tdoc | Release | 0..1 | ❌ | "-" 등 비정상값 포함, Release 없음 가능 |
| presentedAt | Tdoc | Meeting | 1 | ✅ | 모든 Tdoc은 특정 회의에 속함 |
| isRevisionOf | Tdoc | Tdoc | 0..1 | ❌ | 최초 버전은 없음 |
| revisedTo | Tdoc | Tdoc | 0..* | ❌ | 분기 revision 가능 |
| replyTo | Tdoc | Tdoc | 0..* | ❌ | 복수 답변 가능 |
| replyIn | Tdoc | Tdoc | 0..* | ❌ | 복수 WG 답변 가능 |

### 3.2 Data Property

| 속성명 | Domain | Type | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| tdocNumber | Tdoc | String | 1 | ✅ | 고유 식별자 |
| title | Tdoc | String | 1 | ✅ | 모든 Tdoc에 제목 존재 |
| abstract | Tdoc | String | 0..1 | ❌ | 대부분 비어있음 |
| type | Tdoc | String (Enum) | 1 | ✅ | 모든 Tdoc에 유형 존재 |
| status | Tdoc | String (Enum) | 1 | ✅ | 모든 Tdoc에 상태 존재 |
| for | Tdoc | String (Enum) | 0..1 | ❌ | 일부 Tdoc은 For 없음 |
| reservationDate | Tdoc | DateTime | 0..1 | ❌ | 일부 없음 |
| uploadedDate | Tdoc | DateTime | 0..1 | ❌ | 미업로드 문서 가능 |
| secretaryRemarks | Tdoc | String | 0..1 | ❌ | 일부만 존재 |

---

## 4. CR 클래스 추가 속성 제약조건

### 4.1 Object Property

| 속성명 | Domain | Range | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| modifies | CR | Spec | 0..* | ❌ | draftCR/pCR 일부 Spec null(하한 0). 관측상 단일 Spec이나 모델상 복수 Spec 병기 가능 (ontology tdoc:modifies 다중값) |

### 4.2 Data Property

| 속성명 | Domain | Type | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | ❌ | draftCR은 CR 번호 미부여 |
| crCategory | CR | String (Enum) | 0..1 | ❌ | 일부 미지정 (F/A/B/D) |
| crRevision | CR | String | 0..1 | ❌ | 일부 CR만 보유 |
| clausesAffected | CR | String | 0..1 | ❌ | 36컬럼 파일(10개)에서만 |
| tsgCRPack | CR | String | 0..1 | ❌ | 승인된 CR만 |
| affectsUICC | CR | Boolean | 0..1 | ❌ | 36컬럼 파일만 |
| affectsME | CR | Boolean | 0..1 | ❌ | 36컬럼 파일만 |
| affectsRAN | CR | Boolean | 0..1 | ❌ | 36컬럼 파일만 |
| affectsCN | CR | Boolean | 0..1 | ❌ | 36컬럼 파일만 |

---

## 5. LS 클래스 추가 속성 제약조건

### 5.1 Object Property

| 속성명 | Domain | Range | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| sentTo | LS | WorkingGroup | 0..* | ❌ | TDoc List의 To 값 누락 가능. 발신 당시 수신처는 LS 원문과 별도 대조 |
| ccTo | LS | WorkingGroup | 0..* | ❌ | 참조는 선택사항 |
| originalLS | LS | Tdoc | 0..* | ❌ | LS in만. 한 LS in 이 원본 LS 여러 개를 함께 적는 경우가 있다 |
| originatedFrom | LS | WorkingGroup | 0..1 | ❌ | LS in만 |

### 5.2 Data Property

| 속성명 | Domain | Type | Cardinality | 필수 | 근거 |
| --- | --- | --- | --- | --- | --- |
| direction | LS | String (Enum) | 1 | ✅ | 모든 LS는 방향 있음 |

---

## 6. 기타 클래스 속성 제약조건

### 6.1 Meeting

| 속성명 | Type | Cardinality | 필수 |
| --- | --- | --- | --- |
| meetingNumber | String | 1 | ✅ |
| canonicalMeetingNumber | String | 1 | ✅ |
| meetingNumberInt | Integer | 1 | ✅ |
| workingGroup | String | 1 | ✅ |

### 6.2 Company

| 속성명 | Type | Cardinality | 필수 |
| --- | --- | --- | --- |
| companyName | String | 1 | ✅ |
| aliases | List<String> | 0..* | ❌ |

### 6.3 Contact

| 속성명 | Type | Cardinality | 필수 |
| --- | --- | --- | --- |
| contactName | String | 1 | ✅ |
| contactId | String | 1 | ✅ |

### 6.4~6.8: WorkItem, AgendaItem, Release, Spec, WorkingGroup

| 클래스 | 속성 | Type | Cardinality | 필수 |
| --- | --- | --- | --- | --- |
| WorkItem | workItemCode | String | 1 | ✅ |
| AgendaItem | agendaNumber | String | 1 | ✅ |
| AgendaItem | agendaDescription | String | 0..1 | ❌ |
| Release | releaseName | String | 1 | ✅ |
| Spec | specNumber | String | 1 | ✅ |
| Spec | specVersion | String | 0..1 | ❌ |
| Spec | specTitle | String | 0..1 | ❌ |
| WorkingGroup | wgName | String | 1 | ✅ |

---

## 7. Inverse Property (역관계)

| 속성 | 역속성 | 설명 |
| --- | --- | --- |
| isRevisionOf | revisedTo | revision 관계 |
| replyTo | replyIn | LS 답변 관계 |

---

## 8. Enumeration (열거형)

### 8.1 type (Tdoc 유형)

| 값 | 설명 |
| --- | --- |
| CR | 공식 Change Request |
| discussion | 일반 기술 제안/논의 문서 |
| pCR | Proposed CR |
| Work Plan | 작업 계획 |
| WI status report | Work Item 상태 보고 |
| other | 기타 문서 |
| WID new | 신규 Work Item 제안 |
| report | 보고서 |
| LS in | 수신 Liaison Statement |
| WID revised | 수정된 Work Item |
| LS out | 발신 Liaison Statement |
| agenda | 회의 안건표 |
| draft TS | Technical Specification 초안 |
| WI summary | Work Item 요약 |
| draftCR | Change Request 초안 |
| draft TR | Technical Report 초안 |
| ToR | Terms of Reference |
| SID revised | 수정된 Study Item |
| SID new | 신규 Study Item 제안 |
| TS or TR cover | TS/TR 표지 |

**RAN5 특성**: CR 라벨(CR+pCR+draftCR)이 압도적 다수, WI status report, WID new/revised, WI summary, ToR, SID new/revised 등 WI 관련 Type이 풍부하게 분포. (총 건수는 [P1-V01])

### 8.2 status (결정 상태)

| 값 | 설명 |
| --- | --- |
| agreed | 합의됨 |
| revised | 수정됨 |
| withdrawn | 철회됨 |
| noted | 참고로 접수됨 |
| approved | 공식 승인됨 |
| available | 접수됨 |
| reserved | 예약됨 |
| endorsed | 지지/승인됨 |
| postponed | 연기됨 |
| not pursued | 추진 중단 |
| for email approval | 이메일 승인 대기 |
| not concluded | 결론 미도출 |
| not treated | 미처리 |
| for email agreement | 이메일 합의 대기 |
| rejected | 거부됨 |

**RAN5 특성**: agreed 최다, for email approval/agreement, rejected 등 이메일 기반 상태값 존재.

### 8.3 for (문서 목적)

| 값 | 설명 |
| --- | --- |
| Agreement | 합의 요청 |
| Information | 정보 공유 |
| Endorsement | 지지 요청 |
| Approval | 승인 요청 |
| Discussion | 논의 요청 |
| Action | 조치 요청 |
| Decision | 결정 요청 |
| Presentation | 발표 |

**정규화**: 소문자 "discussion" → "Discussion"으로 정규화.

### 8.4 direction (LS 방향)

| 값 | 설명 |
| --- | --- |
| out | 발신 |
| in | 수신 |

### 8.5 crCategory (CR 카테고리)

| 값 | 설명 |
| --- | --- |
| F | Correction (오류 수정) |
| B | Addition of feature (기능 추가) |
| A | Mirror CR |
| D | Editorial change |

**RAN5 특성**: F가 압도적. Conformance Testing WG 특성상 대부분이 테스트 사양 오류 수정.

### 8.6 releaseName (Release 값)

| 값 |
| --- |
| Rel-16 |
| Rel-17 |
| Rel-18 |
| Rel-15 |
| Rel-14 |
| Rel-19 |
| Rel-13 |
| Rel-12 |
| Rel-11 |
| Rel-10 |
| Rel-8 |

**Release 범위**: Rel-8~19. "-" 및 "R1997" 등 비정상값은 필터링 대상.

---

## 9. 필수 속성 요약

### 9.1 필수 Data Property

| 클래스 | 필수 속성 |
| --- | --- |
| Tdoc | tdocNumber, title, type, status |
| CR | (상속) |
| LS | direction |
| Meeting | meetingNumber, canonicalMeetingNumber, meetingNumberInt, workingGroup |
| Company | companyName |
| Contact | contactName, contactId |
| WorkItem | workItemCode |
| AgendaItem | agendaNumber |
| Release | releaseName |
| Spec | specNumber |
| WorkingGroup | wgName |

### 9.2 필수 Object Property

| 클래스 | 필수 속성 |
| --- | --- |
| Tdoc | presentedAt |
| CR | — (modifies는 0..* — pCR Spec null로 하한 0, 복수 Spec 병기로 상한 *) |

---

## 10. Functional Property 요약

| 속성 | Domain | Range | 설명 |
| --- | --- | --- | --- |
| targetRelease | Tdoc | Release | 하나의 Release만 대상 |
| isRevisionOf | Tdoc | Tdoc | 이전 버전은 1개 |
| originatedFrom | LS | WorkingGroup | 발신 WG는 1개 |

`presentedAt` 은 Functional 이 아니다(0..*). Phase-1 원본 자료에서는 TDoc 마다 회의가 하나지만, Phase-2 회의 보고가 같은 번호의 Summary 를 다른 회의에도 붙이는 재상정이 그래프에 있다.

---

## Step 7: 인스턴스 생성 명세

> 방법 적용 요약: 클래스와 속성에 맞춰 개별 인스턴스를 만들고, 정의한 질문으로 결과를 검증합니다.

---

## 1. Step 7 목적

- Step 4~6에서 정의한 클래스, 속성, 제약조건을 기반으로 **인스턴스 생성 규칙** 정의
- **ID 생성 규칙**, **데이터 소스 매핑**, **변환 규칙**, **예시 인스턴스**
- 이 문서만으로 구현자가 파서를 작성할 수 있어야 함

---

## 2. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| 파일 | TDoc_List Excel (38개 파일, 3가지 스키마) |
| 경로 | TDoc List Excel 입력 디렉토리 (미팅별 `.xlsx`) |
| 스키마 | 31컬럼(20개, 3GU 2개 포함), 36컬럼(10개), 41컬럼(8개) |
| TDoc 총 수 | [P1-V01] (dedup 기준) |

### 2.1 컬럼명 정규화 매핑 (41컬럼 → 31컬럼)

41컬럼(마스터 로컬) 파일은 컬럼명이 완전히 다르므로 아래 매핑으로 정규화 후 처리:

| 41컬럼 원본 | 31컬럼 표준 | 비고 |
| --- | --- | --- |
| Tdoc | TDoc | 대소문자 차이 |
| Doc-type | Type | |
| Decision | TDoc Status | |
| Doc-for | For | |
| Replaces | Is revision of | 의미 동일 (이전 버전) |
| Replaced-by | Revised to | 의미 동일 (이후 버전) |
| CRnbr | CR | |
| CRrev | CR revision | |
| CRcat | CR category | |
| CRpack | TSG CR Pack | |
| WorkItem | Related WIs | |
| ReplyTo | Reply to | |
| ReplyIn | Reply in | |
| ContactID | Contact ID | |
| ReservationDate | Reservation date | |
| Available | Uploaded | Boolean→DateTime (Available=True → 날짜 없음, null 처리) |
| Agenda | Agenda item | 숫자형 (5.2 등) |
| originalLS | Original LS | |
| Version-Current | Version | |

**41컬럼 전용 컬럼 (무시)**:
- Done, Flag1~4, IsCurrent, Order-within-agenda-item, Report, Withdrawn, headerForInfo, footerForInfo, ogLSattachments, AvailabilityDate

**41컬럼에 없는 31컬럼 컬럼**:
- Agenda item description, Agenda item sort order, TDoc sort order within agenda item → null 처리

### 2.2 컬럼명 정규화 매핑 (3GU → 31컬럼)

3GU 포맷(2개 파일)도 일부 컬럼명이 다름:

| 3GU 원본 | 31컬럼 표준 | 비고 |
| --- | --- | --- |
| Tdoc | TDoc | 대소문자 차이 |
| Rel | Release | |
| Specification | Spec | |
| LS_To | To | |
| LS_Cc | Cc | |

### 2.3 3GU 파일 미팅 매핑

| 파일명 | TDoc 범위 | 매핑 미팅 | 근거 |
| --- | --- | --- | --- |
| tdocList_3GU_format_MMexport_2025-09-05_15h05.xlsx | R5-253700~255421 | **RAN5#108** | #107(~253653)과 #109(255500~) 사이 |
| tdocList_3GU_format_MMexport_2026-02-23_13h40.xlsx | R5-260001~261681 | **RAN5#110** | #109(~256994)와 #111(261700~) 사이 |

---

## 3. 인스턴스 현황

| 클래스 | 인스턴스 수 | 비고 |
| --- | --- | --- |
| Tdoc (직접) | [P1-V01] − [P1-V02] − [P1-V03] | [P1-V01] 은 Tdoc · CR · LS 를 합친 수 |
| CR | [P1-V02] | CR + draftCR + pCR |
| LS | [P1-V03] | LS in + LS out |
| Meeting | [P1-V04] | 파일명 기준 |
| Company | [P1-V05] | 정규화 후 |
| Contact | [P1-V06] | contactId dedup |
| WorkItem | [P1-V07] | Related WIs dedup |
| AgendaItem | [P1-V08] | meeting + agendaNumber dedup |
| Release | [P1-V09] | Rel-N dedup |
| Spec | [P1-V10] | specNumber dedup |
| WorkingGroup | [P1-V11] | wgName dedup |

---

## 4. 생성 순서

| 순서 | 클래스 | 이유 |
| --- | --- | --- |
| 1 | Meeting, Release, Company, Contact, WorkItem, AgendaItem, Spec, WorkingGroup | 참조 대상 (의존성 없음) |
| 2 | Tdoc, CR, LS | 참조 클래스 의존 |

---

## 5. ID 생성 규칙

### 5.1 ID 생성 원칙

| 원칙 | 설명 |
| --- | --- |
| **유일성** | 동일 클래스 내에서 중복 불가 |
| **불변성** | 한번 생성된 ID는 변경 불가 |
| **의미성** | ID에서 의미 추론 가능 |
| **추적성** | 원본 데이터로 역추적 가능 |

### 5.2 클래스별 ID 패턴

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| Tdoc | tdocNumber | `R5-NNNNNN` | R5-253700 |
| CR | tdocNumber | `R5-NNNNNN` | R5-240523 |
| LS | tdocNumber | `R5-NNNNNN` | R5-230015 |
| Meeting | meetingNumber | `RAN5#NNN` | RAN5#109 |
| Company | companyName | (정규화된 이름) | Samsung |
| Contact | contactId | (3GPP ID) | 12345 |
| WorkItem | workItemCode | (코드) | NR_UEConTest-Perf |
| AgendaItem | meetingNumber + agendaNumber | (복합키) | RAN5#109-5.2 |
| Release | releaseName | `Rel-NN` | Rel-19 |
| Spec | specNumber | `NN.NNN[-N]` | 38.521-1 |
| WorkingGroup | wgName | (이름) | SA2 |

**RAN5 핵심**: TDoc ID가 **R5-NNNNNN (6자리)**. 정규식: `R5-\d{6}`

---

## 6. 클래스별 인스턴스 생성 명세

### 6.1 Meeting

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| meetingNumber | 파일명 | `(?:RAN5\|R5)#(\d+)[-_]?(e)?` 패턴 + 3GU 하드코딩 |
| canonicalMeetingNumber | meetingNumber | `-e` 제거 |
| meetingNumberInt | canonicalMeetingNumber | 숫자 부분 추출 (`\d+`) |
| workingGroup | 고정 | "RAN5" |

**파일명 패턴 분기** (4가지):

| 패턴 | 예시 | 파일 수 | 추출 방법 |
| --- | --- | --- | --- |
| `TDoc_List_Meeting_RAN5#N.xlsx` | 표준 | 25개 | `RAN5#(\d+)` |
| `TdocList_master_local_R5#N[-_]...xlsx` | 마스터 로컬 | 8개 | `R5#(\d+)` |
| `TDoc_List_TSGR5_N_{개최지}.xlsx` | FTP 폴더명 | 3개 | `TSGR5_+(\d+)` (밑줄이 겹치기도 한다: `TSGR5__111_Dalian`) |
| `tdocList_3GU_format_MMexport_*.xlsx` | 3GU | 2개 | 내보낸 날짜 매핑: 2025-09-05→#108, 2026-02-23→#110 |

**정규화**: bis 변종 없음. `-e` suffix만 제거하면 완료.

### 6.2 Release

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| releaseName | Release 컬럼 | "Rel-" 접두사 필터. "-", "R1997" 등 비정상값 제외 |

### 6.3 Company

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| companyName | Source | 쉼표 분리 → 각각 trim → 정규화 사전 적용 |
| aliases | 정규화 사전 | 규칙 기반 별칭 정규화 (§9 참조) |

### 6.4 Contact

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| contactName | Contact | 그대로 사용 |
| contactId | Contact ID (또는 41컬럼 ContactID) | 그대로 사용 |

### 6.5 WorkItem

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| workItemCode | Related WIs (또는 41컬럼 WorkItem) | 쉼표 분리 → 각각 trim |

### 6.6 AgendaItem

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| agendaNumber | Agenda item (또는 41컬럼 Agenda) | 그대로 사용 |
| agendaDescription | Agenda item description | 그대로 (41컬럼은 null) |

**복합키**: `{meetingNumber}-{agendaNumber}`

### 6.7 Spec

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| specNumber | Spec 컬럼 (또는 3GU Specification) | 그대로 사용 (예: 38.521-1, 38.533) |
| specVersion | Version 컬럼 (또는 41컬럼 Version-Current) | 그대로 사용 |
| specTitle | 외부/동적 | 38.5xx 시리즈 제목 매핑 |

### 6.8 WorkingGroup

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| wgName | To, Cc 컬럼 (또는 3GU LS_To, LS_Cc) | 쉼표 분리 → 표준 WG 이름 매핑 |

### 6.9 Tdoc (일반)

**생성 조건**: Type이 CR/LS 이외인 경우

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| tdocNumber | TDoc (또는 41컬럼 Tdoc, 3GU Tdoc) | **`R5-\d{6}` 패턴 검증** |
| title | Title | 그대로 |
| abstract | Abstract | 그대로 (빈값 허용) |
| type | Type (또는 41컬럼 Doc-type) | Enum 매핑 |
| status | TDoc Status (또는 41컬럼 Decision) | Enum 매핑 |
| for | For (또는 41컬럼 Doc-for) | Enum 매핑. "discussion"→"Discussion" 정규화 |
| reservationDate | Reservation date (또는 41컬럼 ReservationDate) | DateTime 변환 |
| uploadedDate | Uploaded | DateTime 변환 (41컬럼은 Available: Boolean→null) |
| secretaryRemarks | Secretary Remarks | 그대로 (빈값 허용) |

**Object Property**:

| 관계 | 소스 | 대상 | 변환 |
| --- | --- | --- | --- |
| submittedBy | Source | Company | 쉼표 분리 → Company MERGE |
| hasContact | Contact | Contact | Contact ID 매칭 |
| relatedTo | Related WIs | WorkItem | 쉼표 분리 → WorkItem MERGE |
| belongsTo | Agenda item | AgendaItem | agendaNumber 매칭 |
| targetRelease | Release | Release | releaseName 매칭. "-"/null 제외 |
| presentedAt | 파일명 | Meeting | meetingNumber 매칭 |
| isRevisionOf | Is revision of (또는 41컬럼 Replaces) | Tdoc | tdocNumber 참조 |
| revisedTo | Revised to (또는 41컬럼 Replaced-by) | Tdoc | tdocNumber 참조 |
| replyTo | Reply to (또는 41컬럼 ReplyTo) | Tdoc | tdocNumber 참조 |
| replyIn | Reply in (또는 41컬럼 ReplyIn) | Tdoc | tdocNumber 참조 |

### 6.10 CR (Tdoc 하위 클래스)

**생성 조건**: Type이 'CR', 'draftCR', 'pCR' 중 하나

**추가 속성** (Tdoc 속성 상속 + 아래 추가):

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| crNumber | CR (또는 41컬럼 CRnbr) | 그대로 (draftCR/pCR은 null) |
| crCategory | CR category (또는 41컬럼 CRcat) | F/A/B/D 그대로 저장 |
| crRevision | CR revision (또는 41컬럼 CRrev) | 문자열로 통일 (빈값 허용) |
| clausesAffected | Clauses Affected (36컬럼만) | 그대로 (31/41컬럼은 null) |
| tsgCRPack | TSG CR Pack (또는 41컬럼 CRpack) | 그대로 |
| affectsUICC | UICC (36컬럼만) | Boolean 변환 |
| affectsME | ME (36컬럼만) | Boolean 변환 |
| affectsRAN | RAN (36컬럼만) | Boolean 변환 |
| affectsCN | CN (36컬럼만) | Boolean 변환 |

**추가 Object Property**:

| 관계 | 소스 | 대상 | 변환 |
| --- | --- | --- | --- |
| modifies | Spec (또는 3GU Specification) | Spec | specNumber 매칭 |

### 6.11 LS (Tdoc 하위 클래스)

**생성 조건**: Type이 'LS out' 또는 'LS in'

**추가 속성** (Tdoc 속성 상속 + 아래 추가):

| 속성 | 소스 | 변환 |
| --- | --- | --- |
| direction | Type에서 추출 | 'LS out' → 'out', 'LS in' → 'in' |

**추가 Object Property**:

| 관계 | 소스 | 대상 | 변환 |
| --- | --- | --- | --- |
| sentTo | To (또는 3GU LS_To) | WorkingGroup | 쉼표 분리 → WG MERGE |
| ccTo | Cc (또는 3GU LS_Cc) | WorkingGroup | 쉼표 분리 → WG MERGE |
| originalLS | Original LS (또는 41컬럼 originalLS) | Tdoc | tdocNumber 참조 |
| originatedFrom | Original LS에서 WG prefix 추출 | WorkingGroup | prefix→WG 매핑 (예: S2-→SA2, C1-→CT1) |

---

## 7. 데이터 변환 규칙

### 7.1 복합 값 처리

| 컬럼 | 구분자 | 처리 |
| --- | --- | --- |
| Source | `,` | 각각 별도 Company 참조 |
| Related WIs | `,` | 각각 별도 WorkItem 참조 |
| To / LS_To | `,` | 각각 별도 WorkingGroup 참조 |
| Cc / LS_Cc | `,` | 각각 별도 WorkingGroup 참조 |

### 7.2 타입 변환

| 컬럼 | 원본 타입 | 변환 타입 | 규칙 |
| --- | --- | --- | --- |
| Reservation date | String | DateTime | ISO 8601 파싱 |
| Uploaded | String | DateTime | ISO 8601 파싱 |
| UICC/ME/RAN/CN | String/Boolean | Boolean 또는 값 없음 | Yes/True/1/y → true, No/False/0/n → false(대소문자 무관). 빈값·그 밖의 값은 값 없음 |
| CR revision | String/Number | String | 문자열로 통일 |
| 41컬럼 Available | Boolean | — | DateTime 대응 없음 → uploadedDate null |

### 7.3 클래스 판별

| Type 값 | 클래스 | 판별 규칙 |
| --- | --- | --- |
| CR, draftCR, pCR | CR | `type in ('CR', 'draftCR', 'pCR')` |
| LS out, LS in | LS | `type in ('LS out', 'LS in')` |
| 기타 | Tdoc | 위 조건에 해당하지 않는 모든 Type |

---

## 8. 참조 무결성 처리

### 8.1 내부 참조 (같은 데이터셋 내)

| 관계 | 처리 |
| --- | --- |
| isRevisionOf/revisedTo | `R5-\d{6}` 패턴으로 검증. 같은 데이터셋에 없으면 dangling reference → 관계 생성 안 함 |
| replyTo/replyIn | 동일 |

### 8.2 외부 참조 (다른 WG 문서)

| 관계 | 처리 |
| --- | --- |
| originalLS | 다른 WG 문서번호(S2-, C1- 등) → WorkingGroup prefix 추출만. Tdoc 인스턴스는 생성하지 않음 |

---

## 9. Company 정규화

### 9.1 정규화 이슈

| 이슈 | 예시 | 빈도 |
| --- | --- | --- |
| 대소문자 | samsung / Samsung / SAMSUNG | 높음 |
| 약어/정식명 | HW / Huawei | 높음 |
| 복합값 | "Huawei, HiSilicon" | 존재 |
| 역할 혼재 | "Moderator (Samsung)" | 존재 가능 |
| 사무국 | MCC | 관례적 처리 |

### 9.2 정규화 파이프라인

```
Source 컬럼
    │
    ▼
[1. 쉼표 분리]
    │
    ▼
[2. trim + 대소문자 정규화]
    │
    ▼
[3. 역할 패턴 제거] → "Moderator (Samsung)" → "Samsung"
    │
    ▼
[4. 별칭 사전 적용] → 약어/변형 통합 (내장 별칭 + 선택적 RAN1 보조 맵, 아래 재현성)
    │
    ▼
[5. 최소 기고 수 필터] → 설정한 횟수 이상인 Company
    │
    ▼
[Company 인스턴스]
```

**[4] 재현성**: 4단계는 정규식과 내장 별칭, 있을 때만 읽는 RAN1 보조 별칭(`company_aliases_significant.json`),
`01_company_normalization.py`의 정규화 규칙을 사용한다. 같은 Source 값·선택적 보조 별칭 입력·정규화 규칙을 사용하면 같은
companyName·aliases가 나온다. Phase-10의 멱등 재실행(`phase-10/design-spec/new_meeting_update.md` 시나리오 A-2)에서도 이 입력과 규칙을 동일하게 유지한다. 별칭을 바꾸면 산출이
달라지므로 별칭 규칙은 코드와 함께 git 으로 관리한다.

최소 기고 수는 `01_company_normalization.py --min-company-tdocs`로 설정한다. 기본값은 10이며, 소량 검증에서는 1을 사용한다. 같은 기준으로 생성한 회사 사전을 후속 노드·관계 생성에 함께 적용한다.

### 9.3 정규화 사전 형식

```json
{
  "Samsung": ["Samsung", "Samsung Electronics", "SEC"],
  "Huawei": ["Huawei", "HW", "Huawei Technologies", "HiSilicon"],
  "ZTE": ["ZTE", "ZTE Corporation"],
  "Rohde & Schwarz": ["Rohde & Schwarz", "R&S"],
  "Keysight Technologies": ["Keysight Technologies", "Keysight"]
}
```

**RAN5 Source 특이사항**:
- Source 복합값: 복수 회사 공동 제출 존재
- Contact 빈값: 일부 존재

---

## 10. 예시 인스턴스

아래 값은 필드 구성을 설명하는 의사 예시다. 실제 문서의 제출 회사·회의 결과·CR Pack을 확인할 때는 수집한 원문의 해당 행을 조회한다.

### 10.1 Meeting 예시

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN5#109",
  "canonicalMeetingNumber": "RAN5#109",
  "meetingNumberInt": 109,
  "workingGroup": "RAN5"
}
```

### 10.2 Tdoc 예시 (discussion)

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R5-253700",
  "title": "Discussion on UE conformance test case",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "presentedAt": "RAN5#108",
  "submittedBy": ["Samsung"],
  "relatedTo": ["NR_UEConTest-Perf"],
  "belongsTo": "RAN5#108-5.2"
}
```

### 10.3 CR 예시

```json
{
  "@type": "CR",
  "tdocNumber": "R5-240523",
  "title": "Correction to NR RRM test case 8.1.4.1",
  "type": "CR",
  "status": "agreed",
  "crNumber": "0693",
  "crCategory": "F",
  "modifies": "38.533",
  "tsgCRPack": "RP-250401",
  "presentedAt": "RAN5#109"
}
```

### 10.4 LS 예시

```json
{
  "@type": "LS",
  "tdocNumber": "R5-230015",
  "title": "LS on NR conformance testing scope",
  "type": "LS out",
  "direction": "out",
  "sentTo": ["SA2", "CT1"],
  "ccTo": ["RAN"],
  "presentedAt": "RAN5#100"
}
```

---

## 11. 검증 규칙

### 11.1 무결성 검증

| 규칙 | 설명 |
| --- | --- |
| tdocNumber 유일성 | 동일 tdocNumber 중복 불가 |
| ID 패턴 매칭 | R5-\d{6} (6자리) |
| 참조 무결성 | isRevisionOf/revisedTo 대상이 존재 |
| 타입 일관성 | CR은 반드시 type∈{CR, draftCR, pCR} |

### 11.2 통계 검증

| 항목 | 기대 | 검증 방법 |
| --- | --- | --- |
| TDoc 총 수 | [P1-V01] | dedup 후 count |
| CR 수 | [P1-V02] | type 필터 count |
| LS 수 | [P1-V03] | type 필터 count |
| Meeting 수 | [P1-V04] | 파일명 dedup count |
| Neo4j 총 노드 | [P1-V12] | 적재 후 `MATCH (n) RETURN count(n)` |
| Neo4j 총 관계 | [P1-V13] | 적재 후 `MATCH ()-[r]->() RETURN count(r)` |
| CQ PASS | [P1-V14] | CQ 데이터셋 전수 실행 후 PASS 수 |
| TDoc 연결 Meeting 커버리지 | [P1-V15] | `PRESENTED_AT` 으로 Tdoc 이 이어진 Meeting 수 / Meeting 수 |

---

## 12. 요약

### 12.1 인스턴스 생성 명세

| 클래스 | ID 속성 | 데이터 소스 | 주요 변환 |
| --- | --- | --- | --- |
| Meeting | meetingNumber | 파일명 (Step 7 §6.1의 4가지 형식) | `-e` 제거, 3GU 하드코딩 |
| Company | companyName | Source | 쉼표 분리 + 별칭 사전 정규화 |
| Tdoc | tdocNumber | TDoc | **R5-\d{6}** 패턴 |
| CR | tdocNumber | TDoc + CR 컬럼들 | CR 속성 추가 |
| LS | tdocNumber | TDoc + To/Cc/Original LS | direction 추출, WG 매핑 |

### 12.2 RAN5 핵심 특성 요약

| 항목 | 값 | 영향 |
| --- | --- | --- |
| TDoc ID | 6자리 | 정규식 `R5-\d{6}` |
| 스키마 | 31/36/41 (3종) | 41컬럼 정규화 매핑 필수 |
| 3GU 파일 | 2개 (#108, #110) | 미팅번호 하드코딩 |
| bis 정규화 | 없음 | 단순화 |
| CR 비중 | 다수 | CR 처리 성능 중요 |
| Source 복합값 | 존재 | 쉼표 분리 + 별칭 사전 정규화 |
| Contact 빈값 | 일부 | hasContact 0..* |
| For 정규화 | discussion→Discussion | 대소문자 통일 |

---

## Phase-1 온톨로지 설계 완료

| 단계 | 내용 | 상태 |
| --- | --- | --- |
| Step 1 | Domain & Scope | ✅ |
| Step 2 | Ontology 재사용 | ✅ |
| Step 3 | 중요 용어 | ✅ |
| Step 4 | 클래스/계층 | ✅ |
| Step 5 | 속성 정의 | ✅ |
| Step 6 | 제약조건 | ✅ |
| Step 7 | 인스턴스 생성 | ✅ |

---

## Appendix A: 로컬 구축 관측값

> Neo4j 수치는 RAN5 Neo4j(7691)에서, 파일 수는 입력 폴더 `ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/` 에서 센 값이다. Neo4j 에는 Phase-1 뒤의 단계가 넣은 노드도 있어 Phase-1 JSON-LD 산출과 조금 다르다. 비고에 두 값을 함께 적었다.

| ID | 항목 | 값 | 비고 |
| --- | --- | --- | --- |
| P1-V01 | 총 TDoc 수 (dedup) | 65,375 | Neo4j 의 Tdoc 노드 수(모두 tdocNumber 가 있다). Phase-1 JSON-LD 의 Tdoc 8,750 + CR 56,087 + LS 538 과 같다 |
| P1-V02 | CR 수 | 56,087 | Neo4j 의 Tdoc 이면서 CR 인 노드. Phase-1 JSON-LD 의 CR 54,094 + pCR 1,959 + draftCR 34 와 같다. Phase-4 만 만든 CR 노드([P1-V16])는 세지 않았다 |
| P1-V03 | LS 수 | 538 | LS in 354 + LS out 184. Neo4j 와 Phase-1 JSON-LD 의 값이 같다 |
| P1-V04 | Meeting 수 | 37 | RAN5#76 ~ #112. 파일은 38개로, #98 의 목록이 두 벌이다. Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V05 | Company 수 | 188 | 정규화 후 기고 10건 이상. Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V06 | Contact 수 | 327 | Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V07 | WorkItem 수 | 407 | Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V08 | AgendaItem 수 | 9,248 | Neo4j 값. Phase-1 JSON-LD 는 9,246(회의 + agendaNumber 단위)이고, 차이 2 는 `phase-2-backfill` 노드다. 회의를 무시한 서로 다른 agendaNumber 는 1,774개다 |
| P1-V09 | Release 수 | 13 | Rel-8 · Rel-10 ~ Rel-21 (Rel-9 없음). Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V10 | Spec 수 | 169 | Neo4j 값. Phase-1 JSON-LD 는 77 이다. Neo4j 의 허브 Spec(`specRelease IS NULL`) 93 = JSON-LD 의 77 + Phase-4 동적 추가 16([P4-V04]), 나머지 76 은 release 키 변형이다 |
| P1-V11 | WorkingGroup 수 | 152 | Neo4j 와 JSON-LD 의 값이 같다 |
| P1-V12 | Neo4j 총 노드 | 247,121 | 실측. Phase-1 뒤의 단계가 같은 DB 에 넣은 노드를 포함한다 |
| P1-V13 | Neo4j 총 관계 | 1,488,988 | 실측 |
| P1-V14 | CQ PASS 수 | 25/25 | `logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json`. 데이터셋의 CQ 는 Step 1 §3 의 CQ 와 다르다(A.2) |
| P1-V15 | TDoc 연결 Meeting | 37/37 | `PRESENTED_AT` 으로 Tdoc 이 이어진 Meeting 수 / Meeting 수 |
| P1-V16 | Phase-4 만 만든 CR 노드 | 3,585 | Tdoc 라벨 없이 CR 라벨만 단 `_createdBy='phase-4-backfill'` 노드. Phase-1 TDoc List 에 없는 CR 이다(Phase-4 README) |

### A.2 CQ 데이터셋과 설계 CQ

Step 1 §3 의 CQ 25개는 온톨로지 설계 근거다. 검증에 쓰는 데이터셋(`logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`)의 25개는 번호도 질문도 이와 다르다. 아래는 데이터셋 질의가 실제로 하는 일과 그에 가장 가까운 설계 CQ 다.

| 데이터셋 묶음 | 질문 수 | 질의가 하는 일 | 가까운 설계 CQ |
| --- | --- | --- | --- |
| CQ1 | 5 | 한 회의의 TDoc 목록, 한 TDoc · CR 의 상세, TDoc 이 많은 회의, 한 회사의 TDoc 목록 | 1-3(회의로 거르지 않는다) · 2-4 |
| CQ2 | 3 | Rel-18 TDoc 수, 38.533 을 고치는 CR, WorkItem 별 TDoc 수 상위 5 | 1-4 · 2-4 |
| CQ3 | 3 | Agenda 별 · type 별 TDoc 수, 회사별 CR 수 상위 10 | 3-3 에 가깝지만 WorkItem 으로 거르지 않는다 |
| CQ4 | 2 | revision 사슬, LS 의 SENT_TO | 2-1 · 2-2 |
| CQ5 | 5 | 레이블별 노드 수, 회의별 TDoc 수, SUBMITTED_BY 커버리지, Release · Spec 별 수 | 없음(적재 상태 점검) |
| CQ6 | 5 | 한 회의의 TDoc 수, Meeting · LS · Contact 수, Tdoc 수와 CR 수 | 없음(개수 점검) |
| CQ7 | 2 | AgendaItem · WorkItem 수 | 없음(개수 점검) |

설계 CQ 가운데 1-1 · 1-2 · 1-5 ~ 1-9 · 2-3 · 2-5 ~ 2-7 · 3-1 · 3-2 · 3-4 ~ 3-6 · 4-1 ~ 4-3 에 대응하는 질의는 데이터셋에 없다. 그래서 25/25 PASS 는 설계 CQ 를 KG 가 답한다는 뜻이 아니라, 이 데이터셋의 질의가 당시 KG 에서 기준 행 수를 채웠다는 뜻이다. 판정 기준과 질의의 한계는 `step2_database.md` 「CQ 검증」에 있다.
