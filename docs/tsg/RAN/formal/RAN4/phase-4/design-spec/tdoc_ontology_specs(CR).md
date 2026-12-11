# phase-4: Ontology 101 기반 HW/SW 엔지니어 타겟으로 확장-2 (CR)

> 이 문서는 초기 설계와 Appendix A의 당시 측정 기록을 보존한다. 현행 입력·추출은 [Step-1](../step1_cr_parsing.md), 적재는 [Step-2](../step2_neo4j_loading.md)를 따른다. 현재 파서는 CR 서식 표의 레이블을 읽으며, Section 연결은 파싱된 CR의 `clauses_affected`·`spec_number`·`release`를 사용하고, 로더는 Phase-1에 없는 CR도 `MERGE`로 backfill한다.

지표 단위: P4-V08의 실측 18,334는 연결된 distinct Section 수다. CR 커버리지는 별도의 매칭 CR 수 10,789를 clausesAffected non-null CR 수로 나눈 비율로 읽는다.

## Step 1: Domain과 Scope 결정

> Ontology 101 원칙
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN4 Change Request(CR) 문서의 본문 내용과 Spec 간 영향 관계**

### 1.2 For what are we going to use the ontology?

- CR 변경 근거 추적 — 왜 이 변경이 필요했는가
- Cross-Spec 영향 분석 — CR이 다른 Spec에 미치는 파급 효과
- CR Pack 단위 분석 — TSG 제출 단위로 CR 그룹 분석
- Phase 1-3 연계 — Resolution → CR → TS Section 전체 추적

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| 표준화 엔지니어 | 유사 CR의 변경 근거 참조, 영향 범위 사전 파악 |
| HW/SW 엔지니어 | 특정 Section 변경의 이유와 배경 이해 |
| 전략/기획 | 기술 트렌드 분석 (어떤 이유로 변경이 많은가) |
| IP/특허 | 기술 기여 증거 (변경 이유, 요약 텍스트) |

### 1.4 데이터 소스

| 항목 | 내용 |
| --- | --- |
| CR 문서 | Word 형식 (.docx/.doc) — 전체 수량/Release 분포는 [P4-V01] 참조 |
| Cover Sheet | Word 형식 — 수량은 [P4-V02] 참조 |
| 팩 디렉토리 | TSG 하위 RP 폴더 |

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~3 온톨로지의 확장이다.
>
> - Phase-1~3의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-4는 CR 문서 본문 정보를 추가하고 기존 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

### 1.6 RAN4 CR 데이터 특성

| 항목 | RAN4 | 근거 |
| --- | --- | --- |
| CR 문서 수 (파싱) | 수치는 [P4-V01] 참조 | 사전 스캔 |
| CR 총 수 (Neo4j) | Phase-1 CR 인스턴스 재사용 (RAN4 Phase-1 참조) | Neo4j port 7690 |
| **clausesAffected 커버리지** | 저장된 CR 파싱에서 13,743/13,952 (98.5%); 최소 한 절이 연결된 CR은 10,789개 | 파싱·적재 기록 ([P4-V08]은 distinct Section 수) |
| 최다 Spec CR | 38.133 (RRM) 집중 | 구현 결과 로그 참조 |
| .doc 비율 | 일부 존재 | `derived` 변환본 사용 |
| Cover Sheet | 수치는 [P4-V02] 참조 | 사전 스캔 |
| Resolution 수 | RAN4 Phase-2 참조 | Neo4j 조회 |
| TDoc 접두사 | **R4-NNNNNNN (7자리)** | |
| CR Pack ID | **RP-\d{6}** | |
| 도메인 특성 | **RF/EMC 시험규격** | 38.133(RRM), 38.101 시리즈 |

> **처리 방식**: RAN4 CR 파서는 배치별 프로세스 풀을 사용한다. `SPECTRA_PARSE_WORKERS`를 양의 정수로 설정하면 호출자가 지정한 워커 수의 상한을 낮출 수 있다. 당시 입력의 clausesAffected 커버리지와 MODIFIES_SECTION 결과는 [P4-V08]을 참조한다.

---

### 2. Scope 정의

### 2.1 포함 (In Scope)

| 구분 | 포함 대상 | Phase 1 대비 |
| --- | --- | --- |
| CR 변경 근거 | Reason for change | **신규** |
| CR 변경 요약 | Summary of change | **신규** |
| CR 미승인 영향 | Consequences if not approved | **신규** |
| Cross-Spec 관계 | Other Specs Affected (Core/Test/O&M) | **신규** |
| CR Pack 구조 | Cover Sheet 기반 CR 그룹핑 | **상세화** |
| Clauses Affected | CR → Section 연결 | **향상** |

### 2.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| Track Changes 변경 블록 | Vector DB 영역 |
| 기술 테이블 셀 데이터 | Vector DB 영역 |
| RF 측정 파라미터 수치 | Vector DB 영역 |

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR 메타데이터 (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Track Changes 변경 블록 |
| CRPack 구조 (ID, TSG Meeting, CR 목록) | 기술 테이블 셀 데이터 |
| Cross-Spec 영향 관계 | RF 측정 파라미터 수치 |
| CR → Section 연결 | |

**연결 키**: tdocNumber (예: `R4-2502652`)

**Graph DB 저장 근거:**

- reasonForChange/summaryOfChange/consequencesIfNotApproved는 1~5문장의 짧은 메타데이터
- CQ 답변에 직접 노출되는 속성 (Text-to-Cypher 조회 대상)
- Phase-3 sectionTitle과 동일한 성격

---

### 3. Competency Questions

### CQ1: CR 변경 근거 분석

| # | Competency Question |
| --- | --- |
| 1-1 | 특정 CR의 변경 이유(reasonForChange)는? |
| 1-2 | 특정 CR의 변경 요약(summaryOfChange)은? |
| 1-3 | 특정 CR의 미승인 영향(consequencesIfNotApproved)은? |

### CQ2: Cross-Spec 영향 분석

| # | Competency Question |
| --- | --- |
| 2-1 | 특정 CR이 영향주는 다른 Spec (Core/Test/O&M) 목록은? |
| 2-2 | 특정 Spec을 수정하는 CR 중 다른 Spec에도 영향주는 CR은? |
| 2-3 | 특정 Spec을 영향 받는 Spec으로 참조하는 CR 목록은? |
| 2-4 | Cross-Spec 영향이 가장 많은 CR Top N은? |

### CQ3: CR Pack 분석

| # | Competency Question |
| --- | --- |
| 3-1 | 특정 CR Pack에 포함된 CR 목록과 변경 요약은? |
| 3-2 | 특정 Work Item 관련 CR이 속한 Pack 목록은? |
| 3-3 | 특정 TSG 회의에 제출된 CR Pack 목록은? |

### CQ4: Phase 1-3 연계 분석

| # | Competency Question |
| --- | --- |
| 4-1 | 특정 Section을 수정하는 CR의 변경 이유 목록은? |
| 4-2 | 특정 Resolution이 승인한 CR의 변경 이유와 요약은? |
| 4-3 | 특정 Work Item 관련 CR이 수정하는 Section 목록은? |
| 4-4 | 특정 회사의 CR이 영향주는 다른 Spec 목록은? |
| 4-5 | 특정 회의에서 승인된 CR의 변경 요약 목록은? |

---

### 4. CQ 결과 규칙

### 4.1 정렬 기준 (Default Sort Order)

| CQ 그룹 | Primary Sort | Secondary Sort |
| --- | --- | --- |
| CQ1 | tdocNumber DESC | - |
| CQ2 | Count DESC | Spec ASC |
| CQ3 | tsgMeeting DESC | crPackId ASC |
| CQ4 | meetingNumberInt DESC | tdocNumber ASC |

### 4.2 결과 개수 (Default Limit)

| CQ 유형 | 기본값 |
| --- | --- |
| 단일 CR 조회 | 1 |
| 목록 조회 | 10 |
| Top N 조회 | 10 |

---

### 5. CQ 요약

| CQ 그룹 | CQ 수 |
| --- | --- |
| CQ1 (변경 근거) | 3 |
| CQ2 (Cross-Spec) | 4 |
| CQ3 (CR Pack) | 3 |
| CQ4 (Phase 1-3 연계) | 5 |

---

## Step 2: 기존 온톨로지 재사용 검토

> Ontology 101 원칙
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources."*
>

---

### 1. 재사용 검토 대상

### 1.1 기본 전제

Phase-4는 Phase-1~3의 확장. 기존 모든 클래스/관계/인스턴스를 그대로 활용.

### 1.2 Phase-1~3 온톨로지 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |

> RAN4 Phase-2는 Heading 옆 Moderator 패턴의 Summary 클래스를 만들지 않는다. 초기 WorkingAssumption 관측은 3건이었으며, 후속 측정은 [Phase-2 기준 수치](../../phase-2/design-spec/tdoc_ontology_specs%28Final_report%29.md#appendix-a-기준-수치)에 구분되어 있다.

### 1.3 외부 표준 온톨로지

| 온톨로지 | Phase-4 필요성 | 결정 |
| --- | --- | --- |
| Dublin Core | 기존 유지 | ✅ |
| FOAF | 기존 유지 | ✅ |
| 추가 온톨로지 | 불필요 | ❌ |

---

### 2. CQ 기반 클래스 사용 분석

| Phase-1 클래스 | CQ | 필요 |
| --- | --- | --- |
| CR | CQ 전체 | ✅ 핵심 (확장 대상) |
| Spec | CQ2, CQ4 | ✅ 필수 |
| Meeting | CQ4-5 | ✅ |
| Company | CQ4-4 | ✅ |
| WorkItem | CQ3-2, CQ4-3 | ✅ |

| Phase-2 클래스 | CQ | 필요 |
| --- | --- | --- |
| Resolution | CQ4-2, CQ4-5 | ✅ |

| Phase-3 클래스 | CQ | 필요 |
| --- | --- | --- |
| Section | CQ4-1, CQ4-3 | ✅ |

---

### 3. CQ 기반 관계 사용 분석

### 3.1 Phase-1 관계

| 관계 | CQ | 필요 |
| --- | --- | --- |
| submittedBy (Tdoc→Company) | CQ4-4 | ✅ |
| relatedTo (Tdoc→WorkItem) | CQ3-2, CQ4-3 | ✅ |
| modifies (CR→Spec) | CQ4-1, CQ4-3 | ✅ |

### 3.2 Phase-2 관계

| 관계 | CQ | 필요 |
| --- | --- | --- |
| references (Resolution→Tdoc) | CQ4-2 | ✅ |
| madeAt (Resolution→Meeting) | CQ4-5 | ✅ |

### 3.3 Phase-3 관계

| 관계 | CQ | 필요 |
| --- | --- | --- |
| belongsToSpec (Section→Spec) | CQ4-1, CQ4-3 | ✅ |

---

### 4. CR 클래스 확장 분석

### 4.1 Phase-1 CR 기존 정의

**기존 Data Property:**

| Property | Type | 설명 |
| --- | --- | --- |
| crNumber | String | CR 번호 |
| crCategory | Enum | 카테고리 (F/B/A/C/D/…) |
| clausesAffected | String | 영향 Section (커버리지는 [P4-V08] 참조) |
| tsgCRPack | String | TSG CR Pack 번호 |
| crRevision | String | CR의 수정 횟수 |
| affectsUICC~affectsCN | Boolean | 영향 범위 |
| abstract | String | 초록 |

**기존 Object Property:**

| Property | Range | 설명 |
| --- | --- | --- |
| modifies | Spec | CR이 수정하는 TS |

### 4.2 Phase-4에서 추가할 속성

**신규 Data Property:**

| Property | Type | CQ |
| --- | --- | --- |
| reasonForChange | String | CQ1-1, CQ4-1, CQ4-2, CQ4-3 |
| summaryOfChange | String | CQ1-2, CQ3-1, CQ4-2, CQ4-5 |
| consequencesIfNotApproved | String | CQ1-3 |

**신규 Object Property:**

| Property | Range | CQ | 설명 |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | CQ3 전체 | CR이 속한 CR Pack |
| affectsCoreSpec | Spec | CQ2, CQ4-4 | 영향받는 Core Spec |
| affectsTestSpec | Spec | CQ2, CQ4-4 | 영향받는 Test Spec |
| affectsOMSpec | Spec | CQ2, CQ4-4 | 영향받는 O&M Spec |
| modifiesSection | Section | CQ4-1, CQ4-3 | CR이 수정하는 Section |

---

### 5. Phase-4 신규 클래스

### 5.1 CRPack

| 항목 | 내용 |
| --- | --- |
| 정의 | TSG 회의에 제출되는 CR 묶음 단위 |
| 상위 클래스 | 없음 (독립) |
| 데이터 소스 | Cover Sheet + Phase-1 CR.tsgCRPack |

---

### 6. 요약

| 구분 | 대상 |
| --- | --- |
| **Phase-1 재사용** | CR, Spec, Meeting, Company, WorkItem |
| **Phase-2 재사용** | Resolution |
| **Phase-3 재사용** | Section |
| **Phase-4 신규** | CRPack |
| **Phase-4 확장** | CR (DP/OP 추가, Step 5 §6/§7 참조), Section (modifiedByCR OP 추가) |

---

## Step 3: 중요 용어 나열

> Ontology 101 원칙
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user."*
>

---

### 1. 용어 나열

### 1.1 CR 본문 정보 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **reasonForChange** | 변경이 필요한 이유 | CR 문서 "Reason for change" 필드 | CQ1-1, CQ4 |
| **summaryOfChange** | 변경 내용 요약 | CR 문서 "Summary of change" 필드 | CQ1-2, CQ3-1, CQ4 |
| **consequencesIfNotApproved** | 미승인 시 영향 | CR 문서 "Consequences if not approved" 필드 | CQ1-3 |

### 1.2 Cross-Spec 영향 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **affectsCoreSpec** | CR이 영향주는 Core Spec | CR 문서 "Other specs affected: Core Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsTestSpec** | CR이 영향주는 Test Spec | CR 문서 "Other specs affected: Test Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsOMSpec** | CR이 영향주는 O&M Spec | CR 문서 "Other specs affected: O&M Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectedByCR** | 특정 Spec을 영향주는 CR 목록 | 위 관계의 역방향 | CQ2-3 |

### 1.3 CR-Section 연결 관련

| 용어 | 설명 | 관련 CQ |
| --- | --- | --- |
| **modifiesSection** | CR이 수정하는 Section | CQ4-3 |
| **modifiedByCR** | Section을 수정하는 CR (역관계) | CQ4-1 |

### 1.4 CR Pack 관련

| 용어 | 설명 | 관련 CQ |
| --- | --- | --- |
| **CRPack** | TSG에 제출되는 CR 묶음 | CQ3 |
| **crPackId** | CR Pack 고유 식별자 (RP-NNNNNN) | CQ3 |
| **tsgMeeting** | Pack이 제출된 TSG 회의 | CQ3-3 |
| **hasCR** | Pack에 포함된 CR | CQ3-1 |
| **belongsToCRPack** | CR이 속한 Pack (hasCR 역관계) | CQ3-2 |

### 1.5 기존 연결 관련 (Phase-1~3 재사용)

| 용어 | 설명 | 출처 | 관련 CQ |
| --- | --- | --- | --- |
| modifies | CR → Spec | Phase-1 | CQ2-2, CQ4 |
| submittedBy | CR → Company | Phase-1 | CQ4-4 |
| relatedTo | CR → WorkItem | Phase-1 | CQ3-2, CQ4-3 |
| presentedAt | CR → Meeting | Phase-1 | CQ4-5 |
| references | Resolution → Tdoc | Phase-2 | CQ4-2, CQ4-5 |
| madeAt | Resolution → Meeting | Phase-2 | CQ4-5 |
| belongsToSpec | Section → Spec | Phase-3 | CQ4-1, CQ4-3 |

---

### 2. CQ별 필요 용어 매핑

| CQ | 필요 용어 |
| --- | --- |
| 1-1 | reasonForChange |
| 1-2 | summaryOfChange |
| 1-3 | consequencesIfNotApproved |
| 2-1~2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 3-1 | CRPack, hasCR, summaryOfChange |
| 3-2 | belongsToCRPack, relatedTo (Phase-1) |
| 3-3 | CRPack, tsgMeeting |
| 4-1 | modifiedByCR, reasonForChange |
| 4-2 | references (Phase-2), reasonForChange, summaryOfChange |
| 4-3 | relatedTo (Phase-1), modifiesSection |
| 4-4 | submittedBy (Phase-1), affectsCoreSpec/TestSpec/OMSpec |
| 4-5 | madeAt (Phase-2), references, summaryOfChange |

---

### 3. 요약

### 3.1 용어 목록

| 카테고리 | 용어 |
| --- | --- |
| **클래스 후보** | CRPack |
| **CR 본문 속성** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Cross-Spec 관계** | affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR |
| **CR-Section 관계** | modifiesSection, modifiedByCR |
| **CRPack 속성** | crPackId, tsgMeeting |
| **CRPack 관계** | hasCR, belongsToCRPack |
| **Phase-1~3 재사용** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 3.2 신규 vs 재사용 구분

| 구분 | 용어 |
| --- | --- |
| **Phase-4 신규** | CRPack, reasonForChange, summaryOfChange, consequencesIfNotApproved, affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR, modifiesSection, modifiedByCR, crPackId, tsgMeeting, hasCR, belongsToCRPack |
| **Phase-1~3 재사용** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 3.3 검증

| 검증 항목 | 결과 |
| --- | --- |
| 모든 용어가 Step 1 Scope 내? | ✅ |
| 모든 용어가 CQ 답변에 필요? | ✅ |
| CR 문서/Cover Sheet에서 추출 가능? | ✅ |
| Step 2 결정과 일관성? | ✅ |
| 역관계 용어 포함? | ✅ |

---

## Step 4: 클래스와 계층 구조 정의

> Ontology 101 원칙
>
>
> *"Define the classes and the class hierarchy."*
>

---

### 1. 클래스 판단 기준

| 질문 | 클래스 여부 |
| --- | --- |
| 여러 개의 인스턴스를 가질 수 있는가? | ✅ 클래스 |
| 독립적으로 존재하는 객체인가? | ✅ 클래스 |
| 다른 객체의 속성/값인가? | ❌ Property |

---

### 2. Step 3 용어 → 클래스 판단

### 2.1 클래스 후보 용어

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 |
| --- | --- | --- | --- |
| **CRPack** | ✅ (여러 Pack 존재) | ✅ (CR과 독립) | ✅ 클래스 |

### 2.2 속성 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | ❌ | Step 5 Data Property |
| crPackId, tsgMeeting | ❌ | Step 5 Data Property |

### 2.3 관계 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| affectsCoreSpec, affectsTestSpec, affectsOMSpec | ❌ | Step 5 Object Property |
| affectedByCR | ❌ | Step 5 Object Property (쿼리로 처리) |
| modifiesSection, modifiedByCR | ❌ | Step 5 Object Property |
| hasCR, belongsToCRPack | ❌ | Step 5 Object Property |

---

### 3. Phase-4 신규 클래스

### 3.1 CRPack

| 항목 | 내용 |
| --- | --- |
| 정의 | TSG 회의에 제출되는 CR 묶음 단위 |
| 상위 클래스 | 없음 (독립) |
| 하위 클래스 | 없음 |
| 데이터 소스 | Cover Sheet + Phase-1 CR.tsgCRPack |

---

### 4. 기존 클래스 확장

| 클래스 | 확장 내용 |
| --- | --- |
| CR | DP/OP 추가 (Step 5 §6/§7 참조) |
| Section | modifiedByCR OP 추가 (Step 5 §6 참조) |

**CR 확장 판단 근거:**

- CR 본문 정보는 **추가 속성**이지, 별도 클래스가 아님
- 모든 CR이 동일한 구조를 가짐 (하위 클래스 불필요)
- 속성 값의 유무는 Cardinality로 처리 (0..1)

---

### 5. 계층 구조 검토

### 5.1 CRPack 하위 클래스 필요성

| 기준 | 판단 |
| --- | --- |
| 추가 속성이 있는 하위 유형? | ❌ 없음 |
| 다른 제약조건? | ❌ 없음 |
| 다른 관계? | ❌ 없음 |

**결론:** CRPack 하위 클래스 불필요

### 5.2 CR 하위 클래스 필요성 (재검토)

Phase-1에서 CR은 Tdoc의 하위 클래스로 정의됨.

| 후보 | 추가 속성? | 다른 관계? | 판단 |
| --- | --- | --- | --- |
| CR with Cross-Spec | ❌ (동일 속성) | ❌ | 불필요 |
| CR without Cross-Spec | ❌ (동일 속성) | ❌ | 불필요 |

**결론:** CR 하위 클래스 불필요. 속성 값 유무로 구분.

---

### 6. 전체 클래스 계층 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN4 CR Document Ontology (Phase-4)          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [Phase-1 기존]                                                 │
│  Tdoc                                                           │
│  ├── CR ◄─── 속성 확장 (Phase-4)                               │
│  └── LS                                                         │
│  Meeting  Company  WorkItem  Release  Spec  ...                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-2 기존]                                                 │
│  Resolution (Agreement, Conclusion, WorkingAssumption)          │
│  Table                                                          │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-3 기존]                                                 │
│  Section ◄─── 역관계 추가 (modifiedByCR)                       │
│  TSTable  TSFigure                                              │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-4 신규]                                                 │
│  CRPack ⭐                                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

> RAN4 Phase-2의 Summary 클래스 제외와 초기 WorkingAssumption 3건은 Step 2 §1.2의 측정 범위를 따른다.

---

### 7. 요약

### 7.1 Phase-4 신규 클래스

| 클래스 | 상속 | 설명 |
| --- | --- | --- |
| CRPack | 없음 (독립) | TSG 제출 CR 묶음 |

### 7.2 기존 클래스 확장

| 클래스 | 확장 내용 |
| --- | --- |
| CR | Step 5 참조 (DP, OP 확장) |

### 7.3 클래스로 정의하지 않은 용어

| 용어 | 이유 | 처리 |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | 속성값 | Step 5 Data Property |
| crPackId, tsgMeeting | 속성값 | Step 5 Data Property |
| affectsCoreSpec 등 | 관계 | Step 5 Object Property |
| modifiesSection, modifiedByCR | 관계 | Step 5 Object Property |
| hasCR, belongsToCRPack | 관계 | Step 5 Object Property |

### 7.4 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: 속성(Slot) 정의

> Ontology 101 원칙
>
>
> *"Define the properties of classes—slots... Properties describe attributes of instances of a class and relations to other instances."*
>

---

### 1. 속성의 종류

| 종류 | 설명 | 예시 |
| --- | --- | --- |
| **Data Property** | 객체의 속성값 | reasonForChange, crPackId |
| **Object Property** | 다른 객체와의 관계 | affectsCoreSpec, hasCR |
| **Inverse Property** | 역방향 관계 | hasCR ↔ belongsToCRPack |

---

### 2. CR 클래스 확장 속성

### 2.1 신규 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| reasonForChange | String | 변경이 필요한 이유 | CR 문서 "Reason for change" 필드 |
| summaryOfChange | String | 변경 내용 요약 | CR 문서 "Summary of change" 필드 |
| consequencesIfNotApproved | String | 미승인 시 영향 | CR 문서 "Consequences if not approved" 필드 |

### 2.2 신규 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | hasCR | CR이 속한 CR Pack |
| affectsCoreSpec | Spec | — | CR이 영향주는 Core Spec |
| affectsTestSpec | Spec | — | CR이 영향주는 Test Spec |
| affectsOMSpec | Spec | — | CR이 영향주는 O&M Spec |
| modifiesSection | Section | modifiedByCR | CR이 수정하는 Section (clausesAffected 구조화) |

*참고: affectsCoreSpec/TestSpec/OMSpec의 역방향 탐색(CQ2-3)은 별도 역관계 property 없이 쿼리로 해결 (섹션 7 참조)*

---

### 3. CRPack 클래스 속성

### 3.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| crPackId | String | CR Pack 고유 식별자 | Cover Sheet (예: "RP-250233") |
| tsgMeeting | String | Pack이 제출된 TSG 회의 | Cover Sheet (예: "RAN#103") |

### 3.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasCR | CR | belongsToCRPack | Pack에 포함된 CR |

---

### 4. Section 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| modifiedByCR | CR | modifiesSection | 이 Section을 수정하는 CR 목록 |

---

### 5. modifiesSection과 clausesAffected 관계

| 속성 | 타입 | 출처 | 용도 |
| --- | --- | --- | --- |
| clausesAffected | String | Phase-1 CR | 원본 데이터 보존 (예: "5.1.3.2, 7.4") |
| modifiesSection | Object Property | Phase-4 확장 | Section 노드와 구조화된 연결 |

**처리 방식:**

- 두 속성은 동일한 정보의 다른 표현
- clausesAffected 문자열 파싱 → modifiesSection 관계 생성
- Phase-1 호환성 유지를 위해 clausesAffected 원본 데이터도 보존

> `clausesAffected`가 있어도 대상 규격·절이 Phase-3 선택 범위에 있어야 연결된다. 저장된 입력 13,743개 중 최소 한 절이 연결된 CR은 10,789개(78.5%)이며, distinct Section 수는 [P4-V08]이다.

---

### 6. 전체 Object Property 목록 (Phase-4 신규)

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | belongsToCRPack | CR | CRPack | hasCR | CR이 속한 Pack |
| 2 | hasCR | CRPack | CR | belongsToCRPack | Pack에 포함된 CR |
| 3 | affectsCoreSpec | CR | Spec | — | 영향받는 Core Spec |
| 4 | affectsTestSpec | CR | Spec | — | 영향받는 Test Spec |
| 5 | affectsOMSpec | CR | Spec | — | 영향받는 O&M Spec |
| 6 | modifiesSection | CR | Section | modifiedByCR | CR이 수정하는 Section |
| 7 | modifiedByCR | Section | CR | modifiesSection | Section을 수정하는 CR |

---

### 7. 전체 Data Property 목록 (Phase-4 신규)

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | 변경 이유 |
| 2 | summaryOfChange | CR | String | 변경 요약 |
| 3 | consequencesIfNotApproved | CR | String | 미승인 영향 |
| 4 | crPackId | CRPack | String | Pack 식별자 |
| 5 | tsgMeeting | CRPack | String | TSG 회의 |

---

### 8. Inverse Property 정리

| 정방향 | 역방향 | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

### 9. Cross-Spec 역방향 탐색 (affectedByCR 처리)

Step 3에서 나열한 `affectedByCR`는 별도 property로 정의하지 않음.

**이유:**

- affectsCoreSpec, affectsTestSpec, affectsOMSpec 세 관계의 공통 역관계가 필요
- OWL 2 는 한 property 에 inverse 공리를 여럿 둘 수 있다. 그러나 두 property 가 같은 property 의 inverse 이면 두 property 는 서로 동치로 추론되므로, 세 관계에 공통 역관계 하나를 두면 Core/Test/OM 구분이 사라진다
- 역관계 3개를 별도 정의하면 복잡성 증가 (coreSpecAffectedByCR, testSpecAffectedByCR, omSpecAffectedByCR)

**해결:**
CQ2-3 ("특정 Spec을 영향 받는 Spec으로 참조하는 CR 목록")은 쿼리로 해결:

```cypher
MATCH (s:Spec)<-[:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]-(cr:CR)
WHERE s.specNumber = $specNumber
RETURN cr
```

---

### 10. Phase-1~3 재사용 관계 (CQ 답변에 필요)

| Property | Domain | Range | 출처 | 관련 CQ |
| --- | --- | --- | --- | --- |
| modifies | CR | Spec | Phase-1 | CQ2-2, CQ4 |
| submittedBy | Tdoc | Company | Phase-1 | CQ4-4 |
| relatedTo | Tdoc | WorkItem | Phase-1 | CQ3-2, CQ4-3 |
| presentedAt | Tdoc | Meeting | Phase-1 | CQ4-5 |
| references | Resolution | Tdoc | Phase-2 | CQ4-2, CQ4-5 |
| madeAt | Resolution | Meeting | Phase-2 | CQ4-5 |
| belongsToSpec | Section | Spec | Phase-3 | CQ4-1, CQ4-3 |

---

### 11. 클래스별 속성 요약

| 클래스 | Data Property | Object Property |
| --- | --- | --- |
| CR (확장) | reasonForChange, summaryOfChange, consequencesIfNotApproved | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |
| CRPack (신규) | crPackId, tsgMeeting | hasCR |
| Section (역관계 추가) | — | modifiedByCR |

---

### 12. CQ 답변 가능성 검증

| CQ | 필요 속성 | 정의 여부 |
| --- | --- | --- |
| CQ1-1~1-3 | reasonForChange, summaryOfChange, consequencesIfNotApproved | ✅ |
| CQ2-1~2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec | ✅ |
| CQ3-1~3-3 | CRPack, hasCR, belongsToCRPack, tsgMeeting | ✅ |
| CQ4-1~4-5 | modifiesSection, references, submittedBy, madeAt | ✅ |

**모든 CQ 답변 가능** ✅ (Step 1 §5 CQ 요약 참조)

---

## Step 6: 제약조건(Facet) 정의

> Ontology 101 원칙
>
>
> *"Define the facets of the slots."*
>

---

### 1. Facet 종류

| Facet | 설명 | 예시 |
| --- | --- | --- |
| **Cardinality** | 속성값 개수 | 0..1, 1, 0..*, 1..* |
| **Required** | 필수 여부 | ✅ / ❌ |
| **Functional** | 단일값만 허용 | ✅ (최대 1개) |
| **InverseFunctional** | 역관계가 Functional | hasCR (각 CR은 최대 1개 Pack에서 참조) |
| **Inverse** | 역관계 | hasCR ↔ belongsToCRPack |

### Cardinality 표기법

| 표기 | 의미 | Required | Functional |
| --- | --- | --- | --- |
| 1 | 정확히 1개 | ✅ | ✅ |
| 0..1 | 0개 또는 1개 | ❌ | ✅ |
| 1..* | 1개 이상 | ✅ | ❌ |
| 0..* | 0개 이상 | ❌ | ❌ |

---

### 2. CR 확장 Data Property Facet

| Property | Type | Cardinality | Required | 근거 |
| --- | --- | --- | --- | --- |
| reasonForChange | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |
| summaryOfChange | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |
| consequencesIfNotApproved | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |

---

### 3. CR 확장 Object Property Facet

| Property | Domain | Range | Cardinality | Functional | Inverse | 근거 |
| --- | --- | --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | 0..1 | ✅ | hasCR | CR은 최대 1개 Pack에만 속함 |
| affectsCoreSpec | CR | Spec | 0..* | ❌ | — | 여러 Core Spec 영향 가능 |
| affectsTestSpec | CR | Spec | 0..* | ❌ | — | 여러 Test Spec 영향 가능 |
| affectsOMSpec | CR | Spec | 0..* | ❌ | — | 여러 O&M Spec 영향 가능 |
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | clausesAffected 없는 CR은 0개 (커버리지는 [P4-V08] 참조) |

---

### 4. CRPack Data Property Facet

| Property | Type | Cardinality | Required | 근거 |
| --- | --- | --- | --- | --- |
| crPackId | String | 1 | ✅ | PK, 패턴: `RP-\d{6}` |
| tsgMeeting | String | 0..1 | ❌ | Cover Sheet 없는 팩은 tsgMeeting 없음 |

---

### 5. CRPack Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse |
| --- | --- | --- | --- | --- | --- | --- |
| hasCR | CRPack | CR | 1..* | ❌ | ✅ | belongsToCRPack |

---

### 6. Section 역관계 Facet

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| modifiedByCR | Section | CR | 0..* | ❌ | modifiesSection |

---

### 7. Cross-Spec Range 처리

affectsCoreSpec, affectsTestSpec, affectsOMSpec의 Range는 Spec 클래스.

**처리 규칙:**

- 참조되는 Spec이 Phase-1 인스턴스에 존재하면 해당 인스턴스에 연결
- 존재하지 않으면 Step 7에서 최소 Spec 인스턴스 생성

**동적 생성 Spec 최소 속성:**

| 속성 | 필수 | 설명 |
| --- | --- | --- |
| specNumber | ✅ | Spec 번호 (예: "38.101-1") |
| specTitle | ❌ | Spec 제목 (가능하면 조회) |

**예시:**

- CR 문서에 "36.101" 참조 → Phase-1 인스턴스에 없음 → specNumber="36.101"인 Spec 인스턴스 동적 생성

---

### 8. 필수 속성 요약

| Class | Required Data | Required Object |
| --- | --- | --- |
| CR (확장) | — (모두 선택) | — (모두 선택) |
| CRPack | crPackId | hasCR (1..*) |

---

### 9. Functional / InverseFunctional 요약

| Property | Functional | InverseFunctional |
| --- | --- | --- |
| belongsToCRPack | ✅ | — |
| hasCR | — | ✅ |

---

### 10. Inverse Property 요약

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

## Step 7: 인스턴스 생성 명세

> Ontology 101 원칙
>
>
> *"The last step is creating individual instances of classes in the hierarchy."*
>

---

### 1. 데이터 소스

| 소스 | 형식 | 수량 | 용도 |
| --- | --- | --- | --- |
| CR 문서 | Word (.docx/.doc) | [P4-V01] 참조 | CR 확장 속성 |
| Cover Sheet | Word (.docx/.doc) | [P4-V02] 참조 | CRPack 인스턴스 |

---

### 2. 파싱 대상 CR 선정 기준

**Phase-4 파싱 대상:**

- RP 폴더에 포함된 CR 문서 대상 (수량은 [P4-V01] 참조)
- Cover Sheet 기반 CRPack 생성 + CR 문서 메타데이터 확장

**CR 입력·표지 판별:**

팩 표지는 `_cover.docx` 접미로 제외한다. `RP-NNNNNN.docx`도 본문 후보로 읽으며, WG CR 신원·서식이 확인된 기록과 TSG 직접 CR 기록을 구분한다. CR별 별도 표지와 예외 문서의 실제 처리는 [Step-1](../step1_cr_parsing.md)을 따른다.

**대용량 처리 전략 (RAN4 고유):**

- CR 파서는 배치별 프로세스 풀을 사용하며, 자원에 맞춰 `SPECTRA_PARSE_WORKERS`로 워커 상한을 조절한다.
- Resume 로직 필수 (중단 시 재시작 지점 기록)
- 메모리 관리: 배치 단위 Neo4j 적재 (1,000건/배치 권장)

---

### 3. ID 생성 규칙

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (Phase-1 기존) | `R4-\d{7}` | R4-2502652 |
| Spec | specNumber (Phase-1 기존) | `\d{2}\.\d{3}(-\d+)?` | 38.133, 38.101-1 |

---

### 4. CR 문서 파싱 규칙 (RAN4 고유)

> **Backfill**: CR 문서에는 있으나 Phase-1 Tdoc List 에 없는 CR 은 `_createdBy='phase-4-backfill'` CR 노드로 만든다. 지금 4건이다([P4-V09]). Phase-1 [P1-V16] 과 같은 노드다.

### 4.1 CR 서식 표의 필드 읽기

현재 파서는 `find_cr_form_table`로 서식 표를 선택하고 `cr_form_slot.form_value`로 Reason/Summary/Consequences/Clauses 필드를 읽는다. 레이블이나 서식 위치가 망가진 경우의 보완 조건, 행 하한과 실제 입력 관측은 [Step-1](../step1_cr_parsing.md#cr-양식-표-선택)을 따른다. 제목 스타일을 기준으로 본문 범위를 자르는 방식은 사용하지 않는다.

### 4.2 TDoc 번호 추출

| 패턴 | 정규식 | 예시 |
| --- | --- | --- |
| RAN4 TDoc | `R4-\d{7}` | R4-2502652 |

### 4.3 Other Specs Affected 파싱

```
Other specs affected:  Other core specifications  →  [Spec 목록]
                       Test specifications        →  [Spec 목록]
                       O&M Specifications         →  [Spec 목록]
```

각 → 이후 텍스트에서 specNumber 패턴 `\d{2}\.\d{3}(-\d+)?` 추출.

> RAN4 Spec 번호에는 `-1`, `-2`, `-3` 등의 접미사가 있는 경우가 있음 (예: 38.101-1, 38.101-3).

### 4.4 modifiesSection 생성

**입력:**
- 파싱된 CR의 `clauses_affected` (String): "5.1.3.2, 6.2A.3"
- 파싱된 CR의 `spec_number`: 38.133 및 `release`

**처리:**
1. 공통 `cr_clause.clause_candidates`로 절·범위·표 번호의 후보를 읽고, 절별 후보를 차례로 조회
2. 공백 trim, `(New)` 등 annotation 을 지운 뒤 각 sectionNumber 를 CR 의 대상 release 기준으로 Phase-3 release-키 Section `{specNumber}-Rel-{N}-{sectionNumber}` 에 맞춘다. 대상 release 에 그 절이 없으면 그 이하에서 가장 최신 release, 그것도 없으면 그 절이 있는 가장 최신 release 를 쓰고, 어디에도 없으면 버린다(대상 release 를 모르면 최신 release)
3. Phase-3 Section 인스턴스와 매칭
4. 매칭되면 modifiesSection 관계 생성

> 연결은 CR의 대상 release와 Phase-3 절의 존재 여부에 따라 정한다. 여러 절과 `(New)` 표기를 개별 처리하며, distinct Section 집계는 [P4-V08]이다.

> **E-5 정책 (매칭 실패·per-clause·annotation 처리 — 엣지 케이스 fallback)**:
> - **매칭 실패 fallback**: Section 매칭 실패 시 **`modifiesSection` 관계를 생성하지 않으며**, CR 노드는 정상 생성한다(원본 `clausesAffected` 문자열은 Phase-1 속성 그대로 보존). 별도 실패용 관계·placeholder Section 노드는 만들지 않는다.
> - **per-clause 독립성**: multi-clause CR(`"5.1.3.2, 6.2A.3"`)에서 한 clause는 매칭, 다른 clause는 실패 시 **성공한 clause에 대해서만 `modifiesSection` 생성**. 실패 clause는 CR 단위로 롤백하지 않고 개별 스킵한다.
> - **(New) annotation**: `"5.1.3.2 (New)"` 같이 신규 Section을 예고하는 경우, 현 Phase-3 스냅샷에 Section 노드가 없으므로 **매칭 실패로 처리**(fallback에 따라 관계 미생성). 다음 TS 재적재에서 해당 Section이 생성되면 재실행 시 매칭 성공.
> - **설계상 진단 요구**: 매칭 실패 clause·spec·CR 수를 구분해 확인한다. 현행 도구의 실제 진단 출력과 검증 명령은 [Step-1](../step1_cr_parsing.md)에서 확인한다.
> - **분모 정의**: CR 연결률의 분모는 파싱된 `clauses_affected`가 있는 CR 13,743개, 분자는 최소 한 절이 연결된 CR 10,789개다. 초기 Phase-1 속성 집계 약 12,047개와 구분하며, `[P4-V08]` 자체는 비율이 아닌 distinct Section 18,334개다.

**R-J4 Section 노드 안정성 전제(숨겨진 의존성 명시)**:

- Phase-4의 `modifiesSection` 관계는 Phase-3에서 적재된 Section 노드의 `sectionId`(`{specNumber}-Rel-{N}-{sectionNumber}`)를 참조한다.
- 현재 Phase-3 로더는 같은 `sectionId`의 Section을 `MERGE`하고, 입력 범위의 소유 구조를 정합화한다. 다른 생산자의 관계가 달린 입력 밖 Section은 보존한다. 일반 재적재가 Section 전체 삭제·재생성을 뜻하지는 않는다.
- Release·절 ID 변경으로 CR과 새 Section을 다시 연결해야 하는 경우에는 Phase-4 생성·적재를 재실행한다. 노드를 삭제·재생성하는 별도 마이그레이션은 해당 절차의 의존성과 복구 안내를 따른다.
- 재현 시에는 Phase-3 선택 범위의 Section 적재·검증 결과와 Phase-4의 실제 `modifiesSection` 연결을 함께 확인한다. 아래 과거 고정 건수를 새 환경의 완료 조건으로 사용하지 않는다.

### 4.5 .doc 파일 처리

.doc 파일은 `derived/`에서 .docx로 변환된 파일 사용. 변환 확인 후 파싱.

### 4.6 CR 파일명 패턴

```
{specNumber}_CR{crNum}r{rev}_(Rel-{N})_R4-{tdocNumber}.docx
예: 38133_CR5420r1_(Rel-18)_R4-2502652.docx
```

파일명에서 specNumber, crNumber, revision, release, tdocNumber 추출 가능.

---

### 5. CRPack 인스턴스 생성

**소스**: Cover Sheet (.docx) — 수량은 [P4-V02] 참조 (`derived`에 .docx 확보)

| 속성 | 소스 위치 | 변환 규칙 |
| --- | --- | --- |
| crPackId | 문서 제목/본문 | `RP-\d{6}` 패턴 추출 |
| tsgMeeting | 본문 "for TSG RAN#XXX" | `(TSG\s+)?RAN#\d+` 패턴 추출 |

**CR 목록 추출:**
1. Cover Sheet 테이블의 TD# 셀에서 `R4-\d{7}` 에 맞은 부분만 번호로 삼는다 (셀에 회의명·수정 표기·오타가 붙어 오므로 셀 전체를 번호로 쓰지 않는다)
2. 같은 Pack 디렉토리에 놓인 CR 문서의 tdocNumber 를 더한다 — Pack 소속은 Cover 표와 디렉토리 두 곳에서 오고, hasCR 은 belongsToCRPack 의 역관계(§11)이므로 두 출처의 **합집합**이 소속이다
3. Phase-1 CR 인스턴스와 매칭
4. hasCR 관계 생성

Cover 만으로 Pack 존재를 정하면 Cover 셀이 어긋난 Pack 이 빠지고, 그 Pack 의 CR 은 디렉토리로 여전히 belongsToCRPack 을 가져 없는 Pack 을 가리키게 된다.

---

### 6. CR 인스턴스 확장

### 6.1 기존 인스턴스 활용

- Phase-1에서 생성된 CR 인스턴스 중 매칭된 항목 ([P4-V04] 참조)에 대해 속성 추가
- Phase-1 노드는 확장하고, 문서에는 있으나 Phase-1 목록에 없는 CR은 [P4-V09]의 backfill 규칙으로 생성

### 6.2 CR 문서 → Phase-1 CR 매칭 규칙

1. CR 문서 내 "Tdoc #" 또는 문서 헤더에서 tdocNumber 추출
2. 패턴: `R4-\d{7}`
3. Phase-1 CR 인스턴스와 tdocNumber로 매칭
4. 매칭 실패 시 별도 오류 로그 없이 backfill CR 노드로 만든다([P4-V09])

### 6.3 Data Property 매핑

| 속성 | 소스 위치 | 변환 규칙 | 커버리지 |
| --- | --- | --- | --- |
| reasonForChange | "Reason for change:" 필드 | 텍스트 추출, 빈 값이면 null | [P4-V07] 참조 |
| summaryOfChange | "Summary of change:" 필드 | 텍스트 추출, 빈 값이면 null | — |
| consequencesIfNotApproved | "Consequences if not approved:" 필드 | 텍스트 추출, 빈 값이면 null | — |

### 6.4 Object Property 매핑

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| belongsToCRPack → CRPack | CR 문서가 놓인 Pack 디렉토리 + Cover Sheet | CR이 포함된 Pack의 crPackId로 연결. 디렉토리를 먼저, Cover 는 보충. Functional이므로 TSG 판정 순위로 선택한 CR 문서의 팩을 우선하고, 그 값이 없으면 첫 Cover 팩 하나만 (§5) |
| affectsCoreSpec → Spec | "Other core specifications →" 필드 | §4.3 참조 |
| affectsTestSpec → Spec | "Test specifications →" 필드 | §4.3 참조 |
| affectsOMSpec → Spec | "O&M Specifications →" 필드 | §4.3 참조 |
| modifiesSection → Section | 파싱된 CR의 clauses_affected·spec_number·release | §4.4 참조 |

---

### 7. Spec 동적 생성

### 7.1 필요 상황

CR 문서의 "Other Specs Affected"에서 Phase-1 Spec 인스턴스에 없는 Spec 참조 시

### 7.2 생성 규칙

| 속성 | 값 |
| --- | --- |
| specNumber | 추출된 Spec 번호 (예: "38.101-1") |
| specVersion | null (버전 정보 없음) |

### 7.3 동적 생성 Spec의 제약사항

| 항목 | 내용 |
| --- | --- |
| hasSection 관계 | **없음** (Phase-3 Section과 연결 없음) |
| 용도 | Cross-Spec 영향 분석 (CQ2)에서 참조 대상으로만 사용 |
| 향후 확장 | 해당 Spec의 TS 문서 파싱 시 Section 연결 가능 |

---

### 8. Spec별 CR 분포 (사전 스캔 결과)

> 이하 목록은 설계 시점 데이터 기준의 주요 Spec이며, 데이터 변경 시 갱신 대상이 아니다. 구체 건수/비율은 구현 결과 로그를 참조한다.

| Spec | 설명 |
| --- | --- |
| 38.133 | NR RRM |
| 38.101-1 | NR UE RF Tx/Rx |
| 36.133 | LTE RRM |
| 36.101 | LTE UE RF |
| 38.101-3 | NR Range 1 and Range 2 |
| 기타 | 다수 |

> **RAN4 특성**: 38.133(RRM)과 38.101 시리즈(시험규격)에 CR 집중. Spec 분산도가 높음.

---

### 9. 예시 인스턴스

아래 값은 필드와 관계 구조를 설명하기 위한 합성 예시다.

### 9.1 CRPack 예시

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-990001",
  "crPackId": "RP-990001",
  "tsgMeeting": "TSG RAN#999",
  "hasCR": [
    { "@id": "tdoc:R4-9900001" },
    { "@id": "tdoc:R4-9900002" }
  ]
}
```

### 9.2 CR 확장 예시

```json
{
  "@type": "CR",
  "@id": "tdoc:R4-9900001",
  "tdocNumber": "R4-9900001",
  "reasonForChange": "추가된 시험 조건을 적합성 요구사항에 반영하기 위한 변경이다.",
  "summaryOfChange": "시험 조건과 판정 기준을 추가한다.",
  "consequencesIfNotApproved": "새 시험 조건의 판정 기준이 정의되지 않는다.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-990001" },
  "affectsTestSpec": [{ "@id": "tdoc:spec/38_101-1" }],
  "modifiesSection": [
    { "@id": "tdoc:section/38.133-Rel-18-8.3.12" }
  ]
}
```

---

### 10. 생성 순서

```
[1단계] Phase-1~3 인스턴스 확인
│
▼
[2단계] CRPack 생성 (Cover Sheet 파싱)
│
▼
[3단계] Spec 동적 생성 (Other Specs Affected에서 누락 Spec)
│
▼
[4단계] CR 확장 (reasonForChange, summaryOfChange, Cross-Spec, modifiesSection)
│       → 문서 병렬 파싱은 앞 단계에서 완료; 이 단계는 파싱 결과에서 인스턴스 생성
▼
[5단계] 역관계 생성 (hasCR ← belongsToCRPack, modifiedByCR ← modifiesSection)
```

### 10.1 적재 규칙 (Neo4j)

| 규칙 | 내용 | 이유 |
| --- | --- | --- |
| backfill 중복 노드 병합 | 적재 전에, Phase-1 에 같은 tdocNumber 의 `:Tdoc` 노드가 있는 `_createdBy='phase-4-backfill'` CR 노드를 그 Tdoc 으로 흡수한다. 다른 단계에서 생성한 간선은 옮기고, 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 건드리지 않고 센다 | backfill 노드에는 Phase-1 의 신원(`:Tdoc` · `id`)이 없어 Phase-1 재적재가 둘째 노드를 만들고, tdocNumber 로 MATCH 하는 모든 간선·속성이 두 벌이 된다 |
| 허브 Spec 에만 affects*Spec | AFFECTS_*_SPEC 은 `specRelease IS NULL` 인 허브 Spec 에만 잇는다 | 같은 specNumber 의 release-키 Spec 변형에 붙으면 CR 이 적지 않은 release 를 고쳤다는 거짓 간선이 된다 |
| 정합화 | 이 적재기만 만드는 것(CRPack 노드, BELONGS_TO_CR_PACK/HAS_CR, AFFECTS_*_SPEC, CR 발 MODIFIES_SECTION/MODIFIED_BY_CR, backfill CR 노드, CR 의 CR-Form 속성) 가운데 입력 JSON-LD 에 없는 것을 적재 뒤 지운다 | MERGE 만 하면 옛 입력이 남긴 잔재가 영영 남는다 |
| `--dry-run` | KG 에 기록하지 않고 흡수·정합화가 바꿀 건수만 센다. 적재 직후에는 전 항목 0 이어야 한다 | 적재가 입력과 같아졌다는 반증 가능한 확인 |
| 수 세기 | 적재 수는 입력 쌍을 중복 제거한 뒤 센다 | UNWIND 행 수는 같은 쌍이 두 번 오면 부풀어 KG 와 어긋난다 |

---

### 11. 역관계 자동 생성

| 정방향 생성 시 | 역방향 자동 생성 |
| --- | --- |
| CR -[BELONGS_TO_CR_PACK]-> CRPack | CRPack -[HAS_CR]-> CR |
| CR -[MODIFIES_SECTION]-> Section | Section -[MODIFIED_BY_CR]-> CR |

> MODIFIES_SECTION/MODIFIED_BY_CR 양방향 총 관계 수는 [P4-V06] 참조.

**Neo4j 구현:**

```cypher
// belongsToCRPack 생성 시 hasCR 자동 생성
MATCH (cr:CR)-[:BELONGS_TO_CR_PACK]->(pack:CRPack)
MERGE (pack)-[:HAS_CR]->(cr)

// modifiesSection 생성 시 modifiedByCR 자동 생성
MATCH (cr:CR)-[:MODIFIES_SECTION]->(sec:Section)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)
```

---

### 12. 인스턴스 현황

| Phase | 클래스 | 인스턴스 수 | 상태 |
| --- | --- | --- | --- |
| Phase-1 | CR | RAN4 Phase-1 참조 | ✅ 기존 |
| Phase-1 | Spec | RAN4 Phase-1 참조 | ✅ 기존 |
| Phase-3 | Section | RAN4 Phase-3 참조 | ✅ 기존 |
| **Phase-4** | **CRPack** | [P4-V03] | 🔶 신규 |
| **Phase-4** | **CR 확장** | [P4-V04] | 🔶 기존 인스턴스 확장 |
| **Phase-4** | **Spec (동적 생성)** | [P4-V05] | 🔶 Cross-Spec 참조 시 |
| **Phase-4** | **Section (modifiesSection)** | [P4-V08] | 🔶 clausesAffected → Section 매칭 |

---

### 13. 검증 규칙

### 13.1 무결성 검증

| 검증 항목 | 규칙 | 오류 처리 |
| --- | --- | --- |
| CRPack ID 중복 | crPackId 유일 | 오류 로그 + 스킵 |
| CRPack ID 패턴 | `RP-\d{6}` | 오류 로그 |
| tsgMeeting 패턴 | `(TSG\s+)?RAN#\d+` | 오류 로그 |
| hasCR 최소 1개 | CRPack당 최소 1개 CR | 오류 로그 |
| CR 존재 확인 | hasCR 대상 CR이 Phase-1에 존재 | Phase-1 에 없는 CR 이 CR 문서(cr_extensions)에 있으면 `_createdBy='phase-4-backfill'` CR 노드로 만든다([P4-V09]). 어디에도 노드가 없는 hasCR 대상은 MATCH 가 실패해 관계를 만들지 않는다(따로 세지 않는다) |
| CR 중복 참조 | 같은 CR이 여러 Pack에 속함 | 오류 로그 (Functional 위반) |
| Spec 존재 확인 | affectsXXXSpec 대상 확인 | 없으면 동적 생성 |
| Section 존재 확인 | modifiesSection 대상 확인 | 없으면 관계 미생성, 로그 |
| CR 매칭 실패 | CR 문서의 tdocNumber가 Phase-1에 없음 | 별도 오류 로그 없이 backfill CR 노드로 만든다([P4-V09]) |

### 13.2 통계 검증

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] |
| CR (확장) | `R4-\d{7}` (기존) | CR 문서 | [P4-V04] |
| Spec (동적) | `\d{2}\.\d{3}(-\d+)?` | CR 문서 Cross-Spec | [P4-V05] |
| Section (modifiesSection) | — | clausesAffected 파싱 | [P4-V08] |

---

### 14. 요약

### 14.1 인스턴스 생성 명세

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] |
| CR (확장) | `R4-\d{7}` (기존) | CR 문서 | [P4-V04] |
| Spec (동적) | `\d{2}\.\d{3}(-\d+)?` | CR 문서 Cross-Spec | [P4-V05] |
| Section (modifiesSection) | — | clausesAffected 파싱 | [P4-V08] |

### 14.2 관계 생성 요약

| 관계 | 소스 | 대상 | 역관계 |
| --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR |
| hasCR | CRPack | CR | belongsToCRPack |
| affectsCoreSpec | CR | Spec | — |
| affectsTestSpec | CR | Spec | — |
| affectsOMSpec | CR | Spec | — |
| modifiesSection | CR | Section | modifiedByCR |
| modifiedByCR | Section | CR | modifiesSection |

### 14.3 누적 인스턴스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), CR 확장 ([P4-V04]), Spec 동적 ([P4-V05]), Section 매칭 ([P4-V08])** |

---

## Phase-4 온톨로지 설계 완료

| 항목 | 내용 |
| --- | --- |
| **신규 클래스** | CRPack |
| **확장 클래스** | CR (DP/OP 추가), Section (modifiedByCR 추가) |
| **신규 OP** | Step 5 §6 참조 |
| **신규 DP** | Step 5 §7 참조 |
| **CQ** | Step 1 §5 참조 |

---

## Appendix A: 기준 수치

> 이 표는 개발 당시 입력으로 측정한 기준 수치를 보존한다.

> 새 회의를 처리할 때는 선택 범위의 파싱·적재·검증 결과를 각 PC의 실행 기록에서 확인한다.

> **구현 완료 후 실측치로 작성한다.** (구현 전 미측정으로만 채운 형식적인 표 작성 금지)

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P4-V01 | CR 문서 수 (파싱) | 13,952 (unique) | 31,046 입력 → 16,882 중복 제거 · tdocNumber 추출 실패 208 · TSG CR 디렉토리 문서 4 제외 (같은 CR 이 여러 릴리스 디렉토리에 있다) |
| P4-V02 | Cover Sheet 수 | 2,239 (1,331 unique Pack) | `derived` 슬롯 *_cover.docx 파일 수 (원본과 .doc 변환본. 릴리스 디렉토리마다 한 번씩 센다) |
| P4-V03 | CRPack 인스턴스 | 1,328 (JSON-LD = Neo4j) | Cover 팩 후보 1,331 가운데 TSG CR 디렉토리 RP-182836 · RP-182837 · RP-190679 는 소속 CR 0 이라 §13.1 로 생성 안 함. tsgMeeting 채움 1,328/1,328 (RAN#77 ~ RAN#112, 회의 36개) |
| P4-V04 | CR 확장 인스턴스 | 13,952 (Neo4j 갱신) | Phase-1 매칭 13,948 + backfill 4. BELONGS_TO_CR_PACK = HAS_CR = 13,952 |
| P4-V05 | Spec 동적 생성 수 | 43 | 허브 Spec 377 (Phase-1 334 + 동적 43). release-키 Spec 124 는 Phase-3 소유 |
| P4-V06 | MODIFIES_SECTION 관계 수 | 38,102 | 실측 (양방향 MODIFIES_SECTION = MODIFIED_BY_CR = 38,102. distinct CR=10,789, distinct Section=18,334) |
| P4-V07 | reasonForChange 커버리지 | 13,945 / 77,909 (17.90%) | 분모 = :CR 라벨 전수 = distinct tdocNumber (backfill 중복 노드 병합 뒤). [backfill 중복 처리: 교훈 61 — 배포 운영 규칙](../../../../../../common/process/spectra_operations_rulebook.md) |
| P4-V08 | clausesAffected 매칭 Section 수 | 18,334 | 실측 (distinct release-키 Section in MODIFIES_SECTION = section_extensions 인스턴스 수) |
| P4-V09 | Phase-4 backfill (별건) | 4 CR (R4-1801044 · R4-1801083 · R4-1808635 · R4-1809527) | Phase-1 Tdoc List 에 없는 CR. Phase-1 에 같은 번호의 Tdoc 이 있는 backfill 노드는 적재 전에 그 Tdoc 으로 흡수한다(§ 적재 절차 · `step2_neo4j_loading.md`) |
