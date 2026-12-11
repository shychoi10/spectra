# phase-4: Ontology 101 기반 HW/SW 엔지니어 타겟으로 확장-2 (CR)

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

이 문서는 초기 온톨로지 설계와 기존 구축 기준 수치를 보존한다. 현행 입력·파싱·생성·적재 절차는 [Phase-4 README](../README.md)와 각 Step 문서를 따른다. 예시 인스턴스는 속성 구성을 설명한다.

## Step 1: Domain과 Scope 결정

> 방법 적용 요약: 대상 분야와 사용 목적, 답할 질문, 사용자와 유지관리자를 먼저 정합니다.

참고 방법: [Ontology Development 101 (Noy·McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). 아래 설계 요약은 이 방법을 제품 데이터 모델에 적용한 절차를 설명합니다.

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN1 Change Request(CR) 문서의 본문 내용과 Spec 간 영향 관계**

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
| CR 문서 | Word 형식, [P4-V01]개 (범위는 Appendix A 기준) |
| Cover Sheet | Word 형식, [P4-V02]개 (범위는 Appendix A 기준) |
| 팩 디렉토리 | 표지 보유 팩과 표지 없는 팩. 파일 수·고유 팩 수는 Appendix A 기준 |

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~3 온톨로지의 확장이다.
>
> - Phase-1~3의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-4는 CR 문서 본문 정보를 추가하고 기존 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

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

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR 메타데이터 (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Track Changes 변경 블록 |
| CRPack 구조 (ID, TSG Meeting, CR 목록) | 기술 테이블 셀 데이터 |
| Cross-Spec 영향 관계 |  |
| CR → Section 연결 |  |

**연결 키**: tdocNumber (예: `R1-2500001`)

**Graph DB 저장 근거:**

- reasonForChange/summaryOfChange/consequencesIfNotApproved는 1~5문장의 짧은 메타데이터
- CQ 답변에 직접 노출되는 속성 (Text-to-Cypher 조회 대상)
- Phase-3 sectionTitle과 동일한 성격

---

### 3. Competency Questions

### CQ1: CR 변경 근거 분석

| # | Question |
| --- | --- |
| 1-1 | 특정 CR의 변경이 필요한 이유는 무엇인가? |
| 1-2 | 특정 CR의 변경 내용 요약은? |
| 1-3 | 특정 CR이 승인되지 않으면 어떤 영향이 있는가? |

### CQ2: Cross-Spec 영향 분석

| # | Question |
| --- | --- |
| 2-1 | 특정 CR이 영향 주는 다른 Spec 목록은? |
| 2-2 | 특정 Spec을 수정하는 CR들이 가장 많이 영향 주는 다른 Spec은? |
| 2-3 | 특정 Spec을 Core/Test/O&M 영향 대상으로 참조하는 CR 목록은? |
| 2-4 | Cross-Spec 영향이 가장 많은 CR Top N은? |

### CQ3: CR Pack 분석

| # | Question |
| --- | --- |
| 3-1 | 특정 CR Pack에 포함된 CR 목록과 각 CR의 변경 요약은? |
| 3-2 | 특정 Work Item의 CR들이 어떤 CR Pack들로 제출되었나? |
| 3-3 | 특정 TSG 회의에 제출된 CR Pack 목록과 각 Pack의 CR 수는? |

### CQ4: Phase 1-3 연계 분석

| # | Question |
| --- | --- |
| 4-1 | 특정 TS Section을 변경하는 CR들의 변경 이유 목록은? |
| 4-2 | 특정 Resolution이 승인한 CR의 변경 근거와 요약은? |
| 4-3 | 특정 Work Item의 CR들이 변경한 Section 전체 목록과 변경 이유는? |
| 4-4 | 특정 회사가 제출한 CR 중 Cross-Spec 영향이 있는 것들의 패턴은? |
| 4-5 | 특정 Meeting에서 합의된 CR들의 변경 요약 종합은? |

**CQ4-2·CQ4-5의 승인·합의 판정**: 위 질문은 대상 CR별 처분을 요구한다. `REFERENCES`는 문서 참조를 제공한다. 현재 승인 질의는 `HAS_DISPOSITION`의 `DecisionDisposition` 중 `dispositionCode=agreed`, `evidenceStatus=source_verified`인 사실에서 `DISPOSITION_TARGET`으로 연결한다. 결정·대상 문서/revision·처분·적용 범위·원문 구절은 [공통 처분 계약](../../../../../build/standards/decision_disposition_contract.md)에 따른다. 하나의 Agreement가 withdrawn CR과 agreed CR을 함께 참조하는 원문 반례를 확인하여 대상별로 구분했으며, 실측 결과와 원문 근거 (실행 후 생성·배포 제외: `logs/common/verification/ontology-system-review/approval_reference_counterexamples.json`)에 보존했다.

---

### 4. CQ 결과 규칙

### 4.1 정렬 기준 (Default Sort Order)

| CQ 그룹 | Primary Sort | Secondary Sort |
| --- | --- | --- |
| CQ1. CR 변경 근거 분석 | N/A (단일 조회) | N/A |
| CQ2. Cross-Spec 영향 분석 | 영향 Spec 수 DESC | Spec 번호 ASC |
| CQ3. CR Pack 분석 | TSG Meeting DESC | CR 수 DESC |
| CQ4. Phase 1-3 연계 분석 | Meeting 번호 DESC | CR 번호 ASC |

**참고: CQ1은 특정 CR 1건에 대한 속성 조회이므로 정렬 기준 불필요**

### 4.2 결과 개수 (Default Limit)

| CQ 유형 | 기본값 | 적용 CQ |
| --- | --- | --- |
| 단일 조회 | 1 | CQ1 |
| 목록 조회 | 10 | CQ2-1, 2-3, CQ3, CQ4 |
| Top N 조회 | 10 | CQ2-4 |
| 전체 조회 | 전체 | CQ2-2 |

---

### 5. CQ 요약

| CQ 그룹 | 핵심 가치 |
| --- | --- |
| CQ1. CR 변경 근거 분석 | CR 본문 정보 |
| CQ2. Cross-Spec 영향 분석 | Spec 간 의존성 |
| CQ3. CR Pack 분석 | Pack 구조화 |
| CQ4. Phase 1-3 연계 분석 | 전체 흐름 연결 |

---

## Step 2: 기존 온톨로지 재사용 검토

> 방법 적용 요약: 기존 온톨로지에서 재사용할 개념과 이 프로젝트에서 확장할 부분을 검토합니다.

---

### 1. 재사용 검토 대상

### 1.1 기본 전제

> Phase-4는 Phase-1~3 온톨로지의 확장이다.
>
> - Phase-1~3의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-4는 CR 문서 본문 정보를 추가하고 기존 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

### 1.2 Phase-1~3 온톨로지 현황

| Phase | 도메인 |
| --- | --- |
| Phase-1 | Tdoc 메타데이터 |
| Phase-2 | Final Report Resolution/Role |
| Phase-3 | TS 문서 구조 |

### 1.3 외부 표준 온톨로지

| 온톨로지 | 기존 용도 |
| --- | --- |
| Dublin Core | 문서 메타데이터 |
| FOAF | 조직/사람 |

---

### 2. CQ 기반 클래스 사용 분석

### 2.1 CQ별 필요 클래스

| CQ | 필요 클래스 | 출처 |
| --- | --- | --- |
| CQ1 (CR 변경 근거) | **CR** | Phase-1 |
| CQ2 (Cross-Spec 영향) | **CR**, **Spec** | Phase-1 |
| CQ3 (CR Pack) | **CR**, WorkItem | Phase-1 |
|  | **CRPack** | Phase-4 신규 |
| CQ4 (Phase 1-3 연계) | **CR**, Spec, Company, WorkItem, Meeting | Phase-1 |
|  | **Resolution** | Phase-2 |
|  | **Section** | Phase-3 |

### 2.2 Phase-1 클래스

| 클래스 | Phase-4 CQ 사용 | 재사용 |
| --- | --- | --- |
| **CR** | ✅ CQ1, CQ2, CQ3, CQ4 전체 | **핵심 확장 대상** |
| **Spec** | ✅ CQ2, CQ4 | ✅ 필수 |
| **Company** | ✅ CQ4-4 | ✅ 필수 |
| **WorkItem** | ✅ CQ3-2, CQ4-3 | ✅ 필수 |
| **Meeting** | ✅ CQ4-5 | ✅ 필수 |
| Tdoc | ⚪ (CR 상위 클래스) | 유지 |
| LS | ⚪ | 유지 |
| Contact | ⚪ | 유지 |
| WorkingGroup | ⚪ | 유지 |
| AgendaItem | ⚪ | 유지 |
| Release | ⚪ | 유지 |

### 2.3 Phase-2 클래스

| 클래스 | Phase-4 CQ 사용 | 재사용 |
| --- | --- | --- |
| **Resolution** | ✅ CQ4-2, CQ4-5 | ✅ 필수 |
| Agreement | ⚪ (Resolution 하위) | 유지 |
| Conclusion | ⚪ | 유지 |
| WorkingAssumption | ⚪ | 유지 |
| Summary | ⚪ | 유지 |
| SessionNotes | ⚪ | 유지 |
| Figure | ⚪ | 유지 |
| Table | ⚪ | 유지 |
| Chart | ⚪ | 유지 |

### 2.4 Phase-3 클래스

| 클래스 | Phase-4 CQ 사용 | 재사용 |
| --- | --- | --- |
| **Section** | ✅ CQ4-1, CQ4-3 | ✅ 필수 |
| TSTable | ⚪ | 유지 |
| TSFigure | ⚪ | 유지 |

---

### 3. CQ 기반 관계 사용 분석

### 3.1 Phase-1 관계

| 관계 | Domain → Range | Phase-4 CQ 사용 |
| --- | --- | --- |
| **modifies** | CR → Spec | ✅ CQ2, CQ4 |
| **submittedBy** | Tdoc → Company | ✅ CQ4-4 |
| **relatedTo** | Tdoc → WorkItem | ✅ CQ3-2, CQ4-3 |
| **presentedAt** | Tdoc → Meeting | ✅ CQ4-5 |
| isRevisionOf | Tdoc → Tdoc | ⚪ |
| revisedTo | Tdoc → Tdoc | ⚪ |
| targetRelease | Tdoc → Release | ⚪ |
| belongsTo | Tdoc → AgendaItem | ⚪ |
| hasContact | Tdoc → Contact | ⚪ |
| sentTo | LS → WorkingGroup | ⚪ |
| ccTo | LS → WorkingGroup | ⚪ |
| originalLS | LS → Tdoc | ⚪ |
| originatedFrom | LS → WorkingGroup | ⚪ |
| replyTo | Tdoc → Tdoc | ⚪ |
| replyIn | Tdoc → Tdoc | ⚪ |

### 3.2 Phase-2 관계

| 관계 | Domain → Range | Phase-4 CQ 사용 |
| --- | --- | --- |
| **references** | Resolution → Tdoc | ✅ CQ4-2, CQ4-5의 문서 참조 경로 |
| **madeAt** | Resolution → Meeting | ✅ CQ4-5 |
| resolutionBelongsTo | Resolution → AgendaItem | ⚪ |
| hasResolutions | AgendaItem → Resolution | ⚪ |
| promotedTo | WorkingAssumption → Agreement | ⚪ |
| moderatedBy | Summary → Company | ⚪ |
| chairedBy | SessionNotes → Company | ⚪ |
| hasFigure | Resolution → Figure | ⚪ |
| hasTable | Resolution → Table | ⚪ |
| hasChart | Resolution → Chart | ⚪ |
| containedIn | Figure/Table/Chart → Meeting | ⚪ |

### 3.3 Phase-3 관계

| 관계 | Domain → Range | Phase-4 CQ 사용 |
| --- | --- | --- |
| **belongsToSpec** | Section → Spec | ✅ CQ4-1, CQ4-3 |
| hasSection | Spec → Section | ⚪ |
| hasSubSection | Section → Section | ⚪ |
| parentSection | Section → Section | ⚪ |
| referencesSection | Section → Section | ⚪ |
| referencedBySection | Section → Section | ⚪ |
| containsTable | Section → TSTable | ⚪ |
| containsFigure | Section → TSFigure | ⚪ |
| tableInSection | TSTable → Section | ⚪ |
| figureInSection | TSFigure → Section | ⚪ |

---

### 4. CR 클래스 확장 분석

### 4.1 Phase-1 CR 기존 정의

**기존 Data Property:**

| Property | Type | 설명 |
| --- | --- | --- |
| crNumber | String | CR 번호 |
| crCategory | Enum | 카테고리 (F/A/B/C/D/E) |
| clausesAffected | String | 영향 Section |
| tsgCRPack | String | TSG CR Pack 번호 |
| crRevision | String | CR의 수정 횟수 |
| affectsUICC | Boolean | UICC 영향 |
| affectsME | Boolean | ME 영향 |
| affectsRAN | Boolean | RAN 영향 |
| affectsCN | Boolean | CN 영향 |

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
| 데이터 소스 | Cover Sheet + Phase-1 CR.tsgCRPack |
| 관련 CQ | CQ3 전체 |

**관계 (스케치):**

| Property | 종류 | Range/Type | 설명 |
| --- | --- | --- | --- |
| hasCR | Object | CR | Pack에 포함된 CR |
| tsgMeeting | Data | String | Pack이 제출된 TSG 회의 (예: "RAN#103") |

---

### 6. 외부 온톨로지 재사용

| 온톨로지 | Phase-4 필요성 | 결정 |
| --- | --- | --- |
| Dublin Core | 기존 유지 | ✅ 유지 |
| FOAF | 기존 유지 | ✅ 유지 |
| 추가 온톨로지 | 불필요 | ❌ |

---

### 7. 요약

### 7.1 재사용 클래스

| 출처 | 클래스 | 용도 |
| --- | --- | --- |
| Phase-1 | CR, Spec, Company, WorkItem, Meeting | CQ 직접 사용 |
| Phase-2 | Resolution | CQ4 연계 |
| Phase-3 | Section | CQ4 연계 |
| **Phase-4 신규** | **CRPack** | CQ3 |

### 7.2 재사용 관계

| 출처 | 관계 |
| --- | --- |
| Phase-1 | modifies, submittedBy, relatedTo, presentedAt |
| Phase-2 | references, madeAt |
| Phase-3 | belongsToSpec |

### 7.3 Phase-4 신규 클래스

| 클래스 | 관계 (스케치) |
| --- | --- |
| CRPack | hasCR (OP), tsgMeeting (DP) |

---

## Step 3: 중요 용어 나열

> 방법 적용 요약: 표현할 개념과 설명에 필요한 용어를 모은 뒤 클래스와 속성 후보를 구분합니다.

---

### 1. Step 3 목적

- 도메인에서 나오는 **명사, 동사를 나열**
- 아직 **클래스/속성 구분 없이** 후보 용어로 정리
- CR 문서에서 **실제로 추출 가능한지** 확인

---

### 2. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| CR 문서 | [P4-V01]개 (Word 형식, 범위는 Appendix A 기준) |
| 팩 디렉토리 | 표지 보유 팩과 표지 없는 팩 (파일 수·고유 팩 수는 Appendix A 기준) |

---

### 3. 용어 나열

### 3.1 CR 본문 정보 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **reasonForChange** | 변경이 필요한 이유 | CR 문서 "Reason for change" 필드 | CQ1-1, CQ4-1, CQ4-2, CQ4-3 |
| **summaryOfChange** | 변경 내용 요약 | CR 문서 "Summary of change" 필드 | CQ1-2, CQ3-1, CQ4-2, CQ4-5 |
| **consequencesIfNotApproved** | 미승인 시 영향 | CR 문서 "Consequences if not approved" 필드 | CQ1-3 |

### 3.2 Cross-Spec 영향 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **affectsCoreSpec** | CR이 영향주는 Core Spec | CR 문서 "Other specs affected: Core Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsTestSpec** | CR이 영향주는 Test Spec | CR 문서 "Other specs affected: Test Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsOMSpec** | CR이 영향주는 O&M Spec | CR 문서 "Other specs affected: O&M Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectedByCR** | 특정 Spec에 영향을 주는 CR 목록 | 위 관계의 역방향 | CQ2-3 |

### 3.3 CR-Section 연결 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **modifiesSection** | CR이 수정하는 Section | CR 문서 "Clauses affected" 필드 | CQ4-3 |
| **modifiedByCR** | 특정 Section을 수정하는 CR 목록 | 위 관계의 역방향 | CQ4-1 |

### 3.4 CR Pack 관련

| 용어 | 설명 | 데이터 소스 | 관련 CQ |
| --- | --- | --- | --- |
| **CRPack** | TSG에 제출되는 CR 묶음 | Cover Sheet | CQ3 전체 |
| **crPackId** | CR Pack 고유 식별자 | Cover Sheet (예: "RP-250233") | CQ3 전체 |
| **tsgMeeting** | Pack이 제출된 TSG 회의 | Cover Sheet | CQ3-3 |
| **hasCR** | Pack에 포함된 CR | Cover Sheet CR 목록 | CQ3-1 |
| **belongsToCRPack** | CR이 속한 Pack | hasCR의 역방향 | CQ3-2 |

### 3.5 기존 연결 관련 (Phase-1~3 재사용)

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

### 4. CQ별 필요 용어 매핑

### CQ1: CR 변경 근거 분석

| CQ | 필요 용어 |
| --- | --- |
| 1-1 | reasonForChange |
| 1-2 | summaryOfChange |
| 1-3 | consequencesIfNotApproved |

### CQ2: Cross-Spec 영향 분석

| CQ | 필요 용어 |
| --- | --- |
| 2-1 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 2-2 | modifies, affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 2-3 | affectedByCR |
| 2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |

### CQ3: CR Pack 분석

| CQ | 필요 용어 |
| --- | --- |
| 3-1 | CRPack, hasCR, summaryOfChange |
| 3-2 | CRPack, belongsToCRPack, relatedTo |
| 3-3 | CRPack, crPackId, tsgMeeting, hasCR |

### CQ4: Phase 1-3 연계 분석

| CQ | 필요 용어 |
| --- | --- |
| 4-1 | modifiedByCR, reasonForChange, belongsToSpec |
| 4-2 | references, reasonForChange, summaryOfChange; 대상별 source_verified·agreed 처분과 원문 근거 대조 |
| 4-3 | relatedTo, modifiesSection, reasonForChange |
| 4-4 | submittedBy, affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 4-5 | madeAt, references, summaryOfChange; 대상별 source_verified·agreed 처분과 원문 근거 대조 |

---

### 5. 요약

### 5.1 용어 목록

| 카테고리 | 용어 |
| --- | --- |
| **클래스 후보** | CRPack |
| **CR 본문 속성** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Cross-Spec 관계** | affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR |
| **CR-Section 관계** | modifiesSection, modifiedByCR |
| **CRPack 속성** | crPackId, tsgMeeting |
| **CRPack 관계** | hasCR, belongsToCRPack |
| **Phase-1~3 재사용** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 5.2 신규 vs 재사용 구분

| 구분 | 용어 |
| --- | --- |
| **Phase-4 신규** | CRPack, reasonForChange, summaryOfChange, consequencesIfNotApproved, affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR, modifiesSection, modifiedByCR, crPackId, tsgMeeting, hasCR, belongsToCRPack |
| **Phase-1~3 재사용** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 5.3 검증

| 검증 항목 | 결과 |
| --- | --- |
| 모든 용어가 Step 1 Scope 내? | ✅ |
| 모든 용어가 CQ 답변에 필요? | ✅ |
| CR 문서/Cover Sheet에서 추출 가능? | ✅ |
| Step 2 결정과 일관성? | ✅ |
| 역관계 용어 포함? | ✅ |

---

## Step 4: 클래스와 계층 구조 정의

> 방법 적용 요약: 클래스와 상하위 관계를 정하고, 각 하위 개념이 상위 개념에 포함되는지 확인합니다.
> 방법 적용 요약: 하위 클래스는 상위 클래스의 특성을 이어받으며, 추가 속성이나 값의 제약으로 구별합니다.

---

### 1. Step 4 목적

- Step 3에서 나열한 용어 중 **클래스를 확정**
- **is-a (상속) 관계**로 계층 구조 정의
- 속성(Property) 정의는 Step 5에서 진행

---

### 2. 클래스 판단 기준

| 질문 | 클래스 여부 |
| --- | --- |
| 여러 개의 인스턴스를 가질 수 있는가? | ✅ 클래스 |
| 독립적으로 존재하는 객체인가? | ✅ 클래스 |
| 다른 객체의 속성/값인가? | ❌ Property |

---

### 3. Step 3 용어 → 클래스 판단

### 3.1 클래스 후보 용어

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 |
| --- | --- | --- | --- |
| **CRPack** | ✅ (여러 Pack 존재) | ✅ (CR과 독립) | ✅ 클래스 |

### 3.2 속성 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| reasonForChange | ❌ | Step 5 Data Property |
| summaryOfChange | ❌ | Step 5 Data Property |
| consequencesIfNotApproved | ❌ | Step 5 Data Property |
| crPackId | ❌ | Step 5 Data Property |
| tsgMeeting | ❌ | Step 5 Data Property |

### 3.3 관계 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| affectsCoreSpec, affectsTestSpec, affectsOMSpec | ❌ | Step 5 Object Property |
| affectedByCR | ❌ | Step 5 Object Property (Inverse) |
| modifiesSection | ❌ | Step 5 Object Property |
| modifiedByCR | ❌ | Step 5 Object Property (Inverse) |
| hasCR | ❌ | Step 5 Object Property |
| belongsToCRPack | ❌ | Step 5 Object Property (Inverse) |

---

### 4. Phase-4 신규 클래스

### 4.1 CRPack

| 항목 | 내용 |
| --- | --- |
| 정의 | TSG 회의에 제출되는 CR 묶음 단위 |
| 상위 클래스 | 없음 (독립) |
| 하위 클래스 | 없음 |
| 데이터 소스 | Cover Sheet + Phase-1 CR.tsgCRPack |

---

### 5. 기존 클래스 확장 (CR)

### 5.1 CR 클래스 확장 검토

| 항목 | 내용 |
| --- | --- |
| 정의 | Phase-1: Change Request (Tdoc 하위 클래스) |
| Phase-4 변경 | 클래스 계층 변경 없음 |

**확장 내용:**

| 구분 | 변경 |
| --- | --- |
| 상속 관계 | 변경 없음 (Tdoc 하위 클래스 유지) |
| Data Property | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| Object Property | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |

**판단 근거:**

- CR 본문 정보는 **추가 속성**이지, 별도 클래스가 아님
- 모든 CR이 동일한 구조를 가짐 (하위 클래스 불필요)
- 속성 값의 유무는 Cardinality로 처리 (0..1)

---

### 6. 계층 구조 검토

### 6.1 CRPack 하위 클래스 필요성

| 기준 | 판단 |
| --- | --- |
| 추가 속성이 있는 하위 유형? | ❌ 없음 |
| 다른 제약조건? | ❌ 없음 |
| 다른 관계? | ❌ 없음 |

**결론:** CRPack 하위 클래스 불필요

### 6.2 CR 하위 클래스 필요성 (재검토)

Phase-1에서 CR은 Tdoc의 하위 클래스로 정의됨.

Phase-4에서 CR의 하위 클래스가 필요한가?

| 후보 | 추가 속성? | 다른 관계? | 판단 |
| --- | --- | --- | --- |
| CR with Cross-Spec | ❌ (동일 속성) | ❌ | 불필요 |
| CR without Cross-Spec | ❌ (동일 속성) | ❌ | 불필요 |

**결론:** CR 하위 클래스 불필요. 속성 값 유무로 구분.

---

### 7. 전체 클래스 계층 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN1 CR Document Ontology (Phase-4)          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [Phase-1 기존 - 전체 유지]                                     │
│                                                                 │
│  Tdoc                                                           │
│  ├── CR ◄─────────────────── 속성 확장 (Phase-4)           │
│  └── LS                                                         │
│                                                                 │
│  Meeting    Company    WorkItem    Release    Spec              │
│  Contact    AgendaItem WorkingGroup                             │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-2 기존 - 전체 유지]                                     │
│                                                                 │
│  Resolution                                                     │
│  ├── Agreement                                                  │
│  ├── Conclusion                                                 │
│  └── WorkingAssumption                                          │
│                                                                 │
│  Summary    SessionNotes    Figure    Table    Chart            │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-3 기존 - 전체 유지]                                     │
│                                                                 │
│  Section    TSTable    TSFigure                                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-4 신규]                                                 │
│                                                                 │
│  CRPack ⭐                                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = Phase-4 신규 클래스

---

### 8. 요약

### 8.1 Phase-4 신규 클래스

| 클래스 | 상속 | 설명 |
| --- | --- | --- |
| CRPack | 없음 (독립) | TSG 제출 CR 묶음 |

### 8.2 기존 클래스 확장

| 클래스 | 확장 내용 |
| --- | --- |
| CR | Step 5 참조 (DP, OP 확장) |

### 8.3 클래스로 정의하지 않은 용어

| 용어 | 이유 | 처리 |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | 속성값 | Step 5 Data Property |
| crPackId, tsgMeeting | 속성값 | Step 5 Data Property |
| affectsCoreSpec 등 | 관계 | Step 5 Object Property |
| modifiesSection, modifiedByCR | 관계 | Step 5 Object Property |
| hasCR, belongsToCRPack | 관계 | Step 5 Object Property |

### 8.4 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: 속성(Slot) 정의

> 방법 적용 요약: 클래스별로 필요한 특성과 다른 대상에 대한 관계를 속성으로 정의합니다.
> 방법 적용 요약: 속성은 그 특성을 공통으로 갖는 가장 일반적인 클래스에 연결합니다.

---

### 1. Step 5 목적

- Step 4에서 정의한 클래스의 **속성(Slot)** 정의
- **Data Property**: 클래스 인스턴스의 값 (String, Integer, Boolean 등)
- **Object Property**: 클래스 인스턴스 간의 관계
- **Inverse Property**: 역관계 명시
- 제약조건(Cardinality 등)은 Step 6에서 정의

---

### 2. 속성의 종류

| 종류 | 설명 | 예시 |
| --- | --- | --- |
| **Data Property** | 객체의 속성값 | reasonForChange, crPackId |
| **Object Property** | 다른 객체와의 관계 | affectsCoreSpec, hasCR |
| **Inverse Property** | 역방향 관계 | hasCR ↔ belongsToCRPack |

---

### 3. CR 클래스 확장 속성

### 3.1 신규 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| reasonForChange | String | 변경이 필요한 이유 | CR 문서 "Reason for change" 필드 |
| summaryOfChange | String | 변경 내용 요약 | CR 문서 "Summary of change" 필드 |
| consequencesIfNotApproved | String | 미승인 시 영향 | CR 문서 "Consequences if not approved" 필드 |

### 3.2 신규 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | hasCR | CR이 속한 CR Pack |
| affectsCoreSpec | Spec | - | CR이 영향주는 Core Spec |
| affectsTestSpec | Spec | - | CR이 영향주는 Test Spec |
| affectsOMSpec | Spec | - | CR이 영향주는 O&M Spec |
| modifiesSection | Section | modifiedByCR | CR이 수정하는 Section (clausesAffected 구조화) |

*참고: affectsCoreSpec/TestSpec/OMSpec의 역방향 탐색(CQ2-3)은 별도 역관계 property 없이 쿼리로 해결 (섹션 8 참조)*

---

### 4. CRPack 클래스 속성

### 4.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| crPackId | String | CR Pack 고유 식별자 | Cover Sheet (예: "RP-250233") |
| tsgMeeting | String | Pack이 제출된 TSG 회의 | Cover Sheet (예: "RAN#103") |

### 4.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasCR | CR | belongsToCRPack | Pack에 포함된 CR |

---

### 5. 기존 클래스 역관계 추가

### 5.1 Section (Phase-3) 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| modifiedByCR | CR | modifiesSection | 이 Section을 수정하는 CR 목록 |

---

### 6. modifiesSection과 clausesAffected 관계

| 속성 | 타입 | 출처 | 용도 |
| --- | --- | --- | --- |
| clausesAffected | String | Phase-1 CR | 원본 데이터 보존 (예: "5.1.3.2, 7.4") |
| modifiesSection | Object Property | Phase-4 확장 | Section 노드와 구조화된 연결 |

**처리 방식:**

- Phase-1 `clausesAffected`는 Tdoc List의 원본 메타데이터로 보존
- Phase-4는 CR 서식에서 읽은 `clauses_affected`를 파싱해 `modifiesSection` 관계 생성
- CR 서식의 대상 Spec · Release와 Phase-3 절 색인으로 관계를 해소하며, Phase-1 속성은 덮어쓰지 않음

---

### 7. 전체 Object Property 목록 (Phase-4 신규)

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | belongsToCRPack | CR | CRPack | hasCR | CR이 속한 Pack |
| 2 | hasCR | CRPack | CR | belongsToCRPack | Pack에 포함된 CR |
| 3 | affectsCoreSpec | CR | Spec | - | 영향받는 Core Spec |
| 4 | affectsTestSpec | CR | Spec | - | 영향받는 Test Spec |
| 5 | affectsOMSpec | CR | Spec | - | 영향받는 O&M Spec |
| 6 | modifiesSection | CR | Section | modifiedByCR | CR이 수정하는 Section |
| 7 | modifiedByCR | Section | CR | modifiesSection | Section을 수정하는 CR |

---

### 8. Cross-Spec 역방향 탐색 (affectedByCR 처리)

Step 3에서 나열한 `affectedByCR`는 별도 property로 정의하지 않음.

**이유:**

- affectsCoreSpec, affectsTestSpec, affectsOMSpec 세 관계의 공통 역관계가 필요
- OWL 2 는 한 property 에 inverse 공리를 여럿 둘 수 있다. 그러나 두 property 가 같은 property 의 inverse 이면 두 property 는 서로 동치로 추론되므로, 세 관계에 공통 역관계 하나를 두면 Core/Test/OM 구분이 사라진다
- 역관계를 별도 정의하면 복잡성 증가 (coreSpecAffectedByCR, testSpecAffectedByCR, omSpecAffectedByCR)

**해결:**
CQ2-3 ("특정 Spec을 Core/Test/O&M 영향 대상으로 참조하는 CR 목록")은 쿼리로 해결:

```
MATCH (s:Spec)<-[:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]-(cr:CR)
WHERE s.specNumber = $specNumber
RETURN cr

```

---

### 9. 전체 Data Property 목록 (Phase-4 신규)

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | 변경이 필요한 이유 |
| 2 | summaryOfChange | CR | String | 변경 내용 요약 |
| 3 | consequencesIfNotApproved | CR | String | 미승인 시 영향 |
| 4 | crPackId | CRPack | String | Pack 고유 식별자 |
| 5 | tsgMeeting | CRPack | String | TSG 회의 |

---

### 10. Inverse Property 정리

| 정방향 | 역방향 | Domain → Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

*참고: affectsCoreSpec/TestSpec/OMSpec의 역방향은 쿼리로 해결 (섹션 8)*

---

### 11. Phase-1~3 재사용 관계 (CQ 답변에 필요)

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

### 12. 클래스별 속성 요약

| 클래스 | Data Property | Object Property |
| --- | --- | --- |
| CR (확장) | reasonForChange, summaryOfChange, consequencesIfNotApproved | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |
| CRPack (신규) | crPackId, tsgMeeting | hasCR |
| Section (역관계 추가) | - | modifiedByCR |

---

## Step 6: 제약조건(Facet) 정의

> 방법 적용 요약: 속성의 값 형식, 허용 범위와 개수를 명시해 입력과 검증 규칙을 맞춥니다.

---

### 1. Step 6 목적

- Step 5에서 정의한 속성의 **제약조건(Facet)** 정의
- **Cardinality**: 속성값 개수 (0..1, 1, 0..*, 1..*)
- **필수 여부**: 인스턴스 생성 시 반드시 값이 필요한지
- **Functional**: 단일값만 허용하는지
- **InverseFunctional**: 역관계가 Functional인지
- **Inverse**: 역관계 명시

---

### 2. Facet 종류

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

### 3. CR 확장 Data Property Facet

| Property | Type | Cardinality | Required | 근거 |
| --- | --- | --- | --- | --- |
| reasonForChange | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |
| summaryOfChange | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |
| consequencesIfNotApproved | String | 0..1 | ❌ | 일부 CR은 해당 필드 비어있음 |

---

### 4. CR 확장 Object Property Facet

| Property | Domain | Range | Cardinality | Functional | Inverse | 근거 |
| --- | --- | --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | 0..1 | ✅ | hasCR | Phase-4 대상 [P4-V04]개 unique CR은 모두 Pack에 속함. Phase-1 전체 CR 중 대부분은 Pack 정보 없음 |
| affectsCoreSpec | CR | Spec | 0..* | ❌ | - | 여러 Core Spec에 영향 가능. 영향 없으면 0개 |
| affectsTestSpec | CR | Spec | 0..* | ❌ | - | 여러 Test Spec에 영향 가능. 영향 없으면 0개 |
| affectsOMSpec | CR | Spec | 0..* | ❌ | - | 여러 O&M Spec에 영향 가능. 영향 없으면 0개 |
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | clausesAffected 없는 CR은 0개 |

---

### 5. CRPack Data Property Facet

| Property | Type | Cardinality | Required | 제약 | 근거 |
| --- | --- | --- | --- | --- | --- |
| crPackId | String | 1 | ✅ | PK, 패턴: `RP-\d{6}` | 모든 Pack은 고유 ID 필수 |
| tsgMeeting | String | 0..1 | ❌ | 패턴: `(TSG\s+)?RAN#\d+` | [P4-V09] Pack에서 추출 가능. Cover Sheet 없는 팩 디렉토리 [P4-V10]개는 소속 CR 이 0개라 CRPack 을 만들지 않으므로, 만들어진 CRPack 은 모두 tsgMeeting 을 갖는다 |

---

### 6. CRPack Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | 근거 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hasCR | CRPack | CR | 1..* | ❌ | ✅ | belongsToCRPack | Pack은 최소 1개 CR 포함. 각 CR은 최대 1개 Pack에서만 참조됨 |

---

### 7. Section 역관계 Facet

| Property | Domain | Range | Cardinality | Functional | Inverse | 근거 |
| --- | --- | --- | --- | --- | --- | --- |
| modifiedByCR | Section | CR | 0..* | ❌ | modifiesSection | 여러 CR이 같은 Section 수정 가능 |

---

### 8. Cross-Spec Range 처리

affectsCoreSpec, affectsTestSpec, affectsOMSpec의 Range는 Spec 클래스.

**처리 규칙:**

- 참조되는 Spec이 Phase-1 인스턴스에 존재하면 해당 인스턴스에 연결
- 존재하지 않으면 Step 7에서 최소 Spec 인스턴스 생성

**동적 생성 Spec 최소 속성:**

| 속성 | 필수 | 설명 |
| --- | --- | --- |
| specNumber | ✅ | Spec 번호 (예: "38.331") |
| specTitle | ❌ | Spec 제목 (가능하면 3GPP 사이트에서 조회) |

**예시:**

- CR 문서에 "38.331" 참조 → Phase-1 인스턴스에 없음 → specNumber="38.331", specTitle=null인 Spec 인스턴스 생성

---

### 9. 필수 속성 요약

### 9.1 필수 Data Property

| Class | Required Properties |
| --- | --- |
| CR (확장) | - (모두 선택) |
| CRPack | crPackId |

### 9.2 필수 Object Property

| Class | Required Properties |
| --- | --- |
| CR (확장) | - (모두 선택) |
| CRPack | hasCR (1..*) |

---

### 10. Functional / InverseFunctional Property 요약

| Property | Functional | InverseFunctional | 설명 |
| --- | --- | --- | --- |
| belongsToCRPack | ✅ | - | CR은 최대 1개 Pack에만 속함 |
| hasCR | - | ✅ | 각 CR은 최대 1개 Pack에서만 참조됨 |

---

### 11. Inverse Property 요약

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

### 12. 데이터 패턴

### 12.1 ID 패턴

| 클래스 | 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |

### 12.2 참조 패턴

| 속성 | 패턴 | 예시 |
| --- | --- | --- |
| tsgMeeting | `(TSG\s+)?RAN#\d+` | RAN#103, TSG RAN#107 |

---

### 13. 요약

### 13.1 Phase-4 Facet 정의

| 구분 | Required | Functional | InverseFunctional |
| --- | --- | --- | --- |
| Data Property | crPackId | - | - |
| Object Property | hasCR | belongsToCRPack | hasCR |

### 13.2 클래스별 제약조건 요약

| Class | Required Data | Required Object | Functional | InverseFunctional |
| --- | --- | --- | --- | --- |
| CR (확장) | - (모두 선택) | - (모두 선택) | belongsToCRPack | - |
| CRPack | crPackId | hasCR | - | hasCR |

---

## Step 7: 인스턴스 생성 명세

> 방법 적용 요약: 클래스와 속성에 맞춰 개별 인스턴스를 만들고, 정의한 질문으로 결과를 검증합니다.

---

### 1. Step 7 목적

- Step 4~6에서 정의한 클래스, 속성, 제약조건을 바탕으로 **인스턴스 생성 규칙** 정의
- **ID 생성 규칙**: 인스턴스 식별자 패턴
- **데이터 소스 매핑**: CR 문서/Cover Sheet → 속성값
- **예시 인스턴스**: 설계 당시 필드 구성을 설명하는 예시

---

### 2. 데이터 소스

| 소스 | 형식 | 수량 | 용도 |
| --- | --- | --- | --- |
| CR 문서 | Word (.docx) | [P4-V01]개 | CR 확장 속성 (reasonForChange 등) |
| Cover Sheet | Word (.docx) | [P4-V02]개 | CRPack 인스턴스 |
| 팩 디렉토리 (No-Cover) | - | [P4-V10]개 | Cover Sheet 없이 CR만 있는 팩 |

---

### 3. 파싱 대상 CR 선정 기준

**Phase-4 파싱 대상:**

- 표지 보유 팩과 표지 없는 팩 디렉토리의 CR을 읽는다. 표지 파일 수와 고유 팩 수는 Appendix A 및 [Step-1](../step1_cr_parsing.md)에서 구분한다
- Cover Sheet는 TSG RAN 회의에 제출된 CR 묶음의 목록이다. 대상별 승인·처분은 TSG 기록과 공통 처분 계약으로 대조한다

*참고: 표지 없는 디렉토리 [P4-V10]개의 내용과 팩 후보 포함 여부는 Appendix A의 P4-V03·P4-V10을 따른다.*

**CR Pack 순수 커버 문서 제외 규칙:**

- `RP-XXXXXX.docx` 패턴의 순수 CR Pack 커버 문서는 개별 CR 파싱 대상에서 제외한다.
- CR Pack 커버 문서 본문에 참조된 R1 번호를 개별 CR의 tdocNumber로 잘못 추출하는 것을 방지하기 위함이다.
- 이 규칙은 기존 `_cover.docx` 제외 규칙과 별도로 적용한다.

---

### 4. 인스턴스 현황

| Phase | 클래스 | 인스턴스 수 | 상태 |
| --- | --- | --- | --- |
| Phase-1 | CR | - | ✅ 기존 |
| Phase-1 | Spec | - | ✅ 기존 |
| Phase-3 | Section | - | ✅ 기존 |
| **Phase-4** | **CRPack** | **[P4-V03]개** | 🔶 신규 (unique RP번호 기준) |
| **Phase-4** | **CR 확장** | **[P4-V04]개** | 🔶 기존 인스턴스 확장 (unique tdocNumber 기준) |
| **Phase-4** | **Spec (동적 생성)** | **[P4-V05]개** | 🔶 Cross-Spec 참조 시 |
| **Phase-4** | **Section (modifiesSection)** | **[P4-V06]개** | 🔶 clausesAffected → Section 매칭 |

---

### 5. ID 생성 규칙

### 5.1 ID 생성 원칙

| 원칙 | 설명 |
| --- | --- |
| 유일성 | 클래스 내에서 고유한 값 |
| 불변성 | 한 번 생성되면 변경 불가 |
| 의미성 | 도메인 의미 반영 |
| 추적성 | 데이터 소스와 매핑 가능 |

### 5.2 클래스별 ID 패턴

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (Phase-1 기존) | `R1-\d{7}` | R1-2500001 |
| Spec | specNumber (Phase-1 기존) | `\d{2}\.\d{3}(?:-\d{1,2})*` | 38.214, 38.101-1 |

### 5.3 ID 참조 형식 (Prefix 규칙)

| 클래스 | Prefix | 예시 |
| --- | --- | --- |
| CR | `tdoc:` | `tdoc:R1-2500001` |
| CRPack | `tdoc:crpack/` | `tdoc:crpack/RP-250233` |
| Spec | `tdoc:spec/` | `tdoc:spec/38_214` |
| Section | `tdoc:section/` | `tdoc:section/38.214-Rel-16-5.1.3.2` |

---

### 6. CRPack 인스턴스 생성

### 6.1 데이터 소스 매핑

**소스**: Cover Sheet (.docx)

| 속성 | 소스 위치 | 변환 규칙 |
| --- | --- | --- |
| crPackId | 문서 제목 또는 본문 | `RP-\d{6}` 패턴 추출 |
| tsgMeeting | 본문 "for TSG RAN#XXX" 또는 "for RAN#XXX" | `(TSG\s+)?RAN#\d+` 패턴 추출 |

### 6.2 CR 목록 추출 규칙

**추출 규칙:**

1. Cover Sheet 내 테이블에서 "Tdoc" 또는 "CR" 컬럼 식별
2. 각 행에서 tdocNumber 패턴 `R1-\d{7}` 추출
3. CR 문서의 팩 디렉토리 소속과 표지의 CR 목록을 합쳐 소속을 정한다. 표지에만 있는 CR은 TSG 판정과 대조한다
4. 소속별 `hasCR`을 생성한다. Phase-1 미매칭 CR은 확장·backfill 대상으로 보존한다([Step-1](../step1_cr_parsing.md))

### 6.3 예시 인스턴스

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-250233",
  "crPackId": "RP-250233",
  "tsgMeeting": "TSG RAN#107",
  "hasCR": [
    { "@id": "tdoc:R1-2500001" },
    { "@id": "tdoc:R1-2500002" },
    { "@id": "tdoc:R1-2500003" }
  ]
}
```

---

### 7. CR 인스턴스 확장

### 7.1 기존 인스턴스 활용

- 파싱한 CR [P4-V04]개(unique tdocNumber 기준)의 확장 인스턴스를 생성
- Phase-1 CR은 기존 노드에 속성을 더하고, Phase-1에 없는 CR은 적재기가 `tdocNumber`로 `MERGE`하여 `_createdBy = 'phase-4-backfill'` 노드를 생성한다([Step-2 적재 계약](../step2_neo4j_loading.md#cr-노드-속성-확장-set))

### 7.2 CR 문서 → Phase-1 CR 매칭 규칙

**매칭 규칙:**

1. CR 문서 내 "Tdoc #" 또는 문서 헤더에서 tdocNumber 추출
2. 패턴: `R1-\d{7}`
3. Phase-1 CR 인스턴스와 tdocNumber로 매칭 여부를 센다
4. 미매칭 CR도 확장 인스턴스에 포함하며, 적재기가 backfill 노드로 만든다

### 7.3 Data Property 매핑

**소스**: CR 문서 (.docx)

| 속성 | 소스 위치 | 변환 규칙 | 커버리지 |
| --- | --- | --- | --- |
| reasonForChange | "Reason for change:" 필드 | 텍스트 추출, 빈 값이면 null | [P4-V07] |
| summaryOfChange | "Summary of change:" 필드 | 텍스트 추출, 빈 값이면 null | - |
| consequencesIfNotApproved | "Consequences if not approved:" 필드 | 텍스트 추출, 빈 값이면 null | - |

### 7.4 Object Property 매핑

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| belongsToCRPack → CRPack | Cover Sheet | CR이 포함된 Pack의 crPackId로 연결 |
| affectsCoreSpec → Spec | "Other core specifications →" 필드 | 섹션 7.5 참조 |
| affectsTestSpec → Spec | "Test specifications →" 필드 | 섹션 7.5 참조 |
| affectsOMSpec → Spec | "O&M Specifications →" 필드 | 섹션 7.5 참조 |
| modifiesSection → Section | CR 서식의 clauses_affected · spec_number · release | 섹션 7.6 참조 |

### 7.5 Other Specs Affected 파싱 규칙

**실제 필드 형식:**

```
Other specs affected:  Other core specifications  →  [Spec 목록]
                       Test specifications        →  [Spec 목록]
                       O&M Specifications         →  [Spec 목록]

```

**파싱 규칙:**

1. "Other core specifications →" 다음 텍스트 추출 → affectsCoreSpec
2. "Test specifications →" 다음 텍스트 추출 → affectsTestSpec
3. "O&M Specifications →" 다음 텍스트 추출 → affectsOMSpec
4. `cr_form.text_specs`로 부분 번호까지 읽고 원본 슬롯의 실재 번호와 대조한다. 적힌 번호가 실재하면 그대로 두며, 앞자리 0을 뗀 꼴만 실재하면 그 꼴로 정규화한다
5. 빈 값이면 관계 생성 안 함

### 7.6 modifiesSection 생성 규칙

**입력:**

- 파싱한 CR 서식의 `clauses_affected` (String): "5.1.3.2, 7.4" — 커버리지 [P4-V08]
- 같은 CR 기록의 `spec_number`: 38.214, `release`: 대상 Release

**처리:**

1. `cr_clause.clause_candidates`로 절 번호 후보를 읽고, 각 후보 묶음에서 처음 해소되는 절을 선택한다
2. 각 sectionNumber 를 CR 의 대상 release 기준으로 Phase-3 release-키 Section `{specNumber}-Rel-{N}-{sectionNumber}` 에 맞춘다. 대상 release 에 그 절이 없으면 그 이하에서 가장 최신 release, 그것도 없으면 그 절이 있는 가장 최신 release 를 쓰고, 어디에도 없으면 버린다(대상 release 를 모르면 최신 release)
3. Phase-3 Section 인스턴스와 매칭
4. 매칭되면 modifiesSection 관계 생성

**예시:**

```
clausesAffected = "5.1.3.2, 7.4"
modifies → Spec(38.214), 대상 release = Rel-16

→ modifiesSection → Section(38.214-Rel-16-5.1.3.2)
→ 7.4 는 38.214 의 어느 release 에도 없으므로 관계를 만들지 않는다

```

**예외 처리:**

| 상황 | 처리 |
| --- | --- |
| clausesAffected 없음 | modifiesSection 생성 안 함 |
| Section 인스턴스 없음 | 관계 생성 안 함. 버린 건수는 실행 로그의 「Section resolve 통계」에 `drop-nosec` · `drop-nospec` 으로 남는다 |

### 7.7 예시 인스턴스 (확장 후)

```json
{
  "@type": "CR",
  "@id": "tdoc:R1-2500001",
  "tdocNumber": "R1-2500001",
  "title": "Correction to PDSCH processing time",
  "type": "CR",
  "status": "agreed",
  "modifies": { "@id": "tdoc:spec/38_214" },
  "clausesAffected": "5.1.3.2, 7.4",

  "reasonForChange": "<설명용 reasonForChange 값: 사용자 PC에서 원문을 파싱해 생성>",
  "summaryOfChange": "<설명용 summaryOfChange 값: 사용자 PC에서 원문을 파싱해 생성>",
  "consequencesIfNotApproved": "<설명용 consequencesIfNotApproved 값: 사용자 PC에서 원문을 파싱해 생성>",

  "belongsToCRPack": { "@id": "tdoc:crpack/RP-250233" },
  "affectsCoreSpec": [
    { "@id": "tdoc:spec/38_212" }
  ],
  "affectsTestSpec": [],
  "affectsOMSpec": [],
  "modifiesSection": [
    { "@id": "tdoc:section/38.214-Rel-16-5.1.3.2" }
  ]
}

```

---

### 8. Spec 동적 생성

### 8.1 필요 상황

CR 문서의 "Other Specs Affected"에서 Phase-1 Spec 인스턴스에 없는 Spec 참조 시

### 8.2 생성 규칙

| 속성 | 값 |
| --- | --- |
| specNumber | 추출된 Spec 번호 (예: "38.331") |
| specVersion | null (버전 정보 없음) |

### 8.3 동적 생성 Spec의 제약사항

| 항목 | 내용 |
| --- | --- |
| hasSection 관계 | **없음** (Phase-3 Section과 연결 없음) |
| 용도 | Cross-Spec 영향 분석 (CQ2)에서 참조 대상으로만 사용 |
| 향후 확장 | 해당 Spec의 TS 문서 파싱 시 Section 연결 가능 |

*참고: 동적 생성된 Spec은 참조 관계(affectsCoreSpec 등)의 Range로만 존재하며, 해당 Spec의 내부 구조(Section)는 포함하지 않음*

### 8.4 예시

**CR 문서:**

```
Other specs affected: Other core specifications → 38.331, 36.213

```

**처리:**

- 38.331 → Phase-1 인스턴스 없음 → 동적 생성
- 36.213 → Phase-1 인스턴스 없음 → 동적 생성

```json
{
  "@type": "Spec",
  "@id": "tdoc:spec/38_331",
  "specNumber": "38.331",
  "specVersion": null
}

```

---

### 9. 생성 순서

```
[1단계 - 기존 확인]

Phase-1 CR 인스턴스 확인
Phase-1 Spec 인스턴스 확인
Phase-3 Section 인스턴스 확인
│
▼
[2단계 - CRPack 생성]
Cover Sheet 파싱
│
├─ CRPack 인스턴스 생성 ([P4-V03]개, unique RP번호 기준)
├─ 포함된 CR 목록 수집 ([P4-V01]개 → [P4-V04]개 unique tdocNumber)
│
▼
[3단계 - Spec 동적 생성 (사전 스캔)]
CR 문서 [P4-V04]개 전체 스캔
│
├─ Other Specs Affected에서 specNumber 수집
├─ Phase-1 Spec과 비교
├─ 누락된 Spec 동적 생성 ([P4-V05]개)
│
▼
[4단계 - CR 확장]
CR 문서 파싱 ([P4-V04]개)
│
├─ tdocNumber로 Phase-1 CR 매칭 여부 집계 (미매칭도 확장·backfill 대상으로 보존)
├─ reasonForChange, summaryOfChange, consequencesIfNotApproved 추가
├─ belongsToCRPack 연결
├─ affectsCoreSpec/TestSpec/OMSpec 연결
├─ modifiesSection 연결 (clausesAffected 파싱, [P4-V06]개 Section 매칭)
│
▼
[5단계 - 역관계 생성]
hasCR ← belongsToCRPack (자동)
```

---

### 10. 역관계 자동 생성

| 정방향 생성 시 | 역방향 자동 생성 |
| --- | --- |
| CR -[belongsToCRPack]-> CRPack | CRPack -[hasCR]-> CR |
| CR -[modifiesSection]-> Section | Section -[modifiedByCR]-> CR |

**Neo4j 구현:** Neo4j 관계 타입은 대문자 스네이크 꼴이다(JSON-LD property 이름과 다르다).

```
// belongsToCRPack 생성 시 hasCR 자동 생성
MATCH (cr:CR)-[r:BELONGS_TO_CR_PACK]->(pack:CRPack)
MERGE (pack)-[:HAS_CR]->(cr)

// modifiesSection 생성 시 modifiedByCR 자동 생성
MATCH (cr:CR)-[r:MODIFIES_SECTION]->(sec:Section)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)

```

---

### 11. 검증 규칙

### 11.1 무결성 검증

| 검증 항목 | 규칙 | 오류 처리 |
| --- | --- | --- |
| CRPack ID 중복 | crPackId 유일 | 오류 로그 + 스킵 |
| CRPack ID 패턴 | `RP-\d{6}` | 오류 로그 |
| tsgMeeting 패턴 | `(TSG\s+)?RAN#\d+` | 오류 로그 |
| hasCR 최소 1개 | CRPack당 최소 1개 CR | 오류 로그 |
| CR 존재 확인 | hasCR 대상 CR의 tdocNumber 확인 | CR 확장 입력의 Phase-1 미매칭 CR은 적재기가 backfill 생성 |
| CR 중복 참조 | 같은 CR이 여러 Pack에 속함 | 오류 로그 (Functional 위반) |
| Spec 존재 확인 | affectsXXXSpec 대상 확인 | 없으면 동적 생성 |
| Section 존재 확인 | modifiesSection 대상 확인 | 없으면 관계 생성 안 함, 로그 |
| CR 매칭 여부 | CR 문서의 tdocNumber가 Phase-1에 없음 | 미매칭 건수를 기록하고 확장·backfill 대상으로 보존 |

### 11.2 통계 검증

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03]개 (unique) |
| CR (확장) | `R1-\d{7}` (기존) | CR 문서 | [P4-V04]개 (unique) |
| Spec (동적) | `\d{2}\.\d{3}(?:-\d{1,2})*` | CR 문서 Cross-Spec | [P4-V05]개 |
| Section (modifiesSection) | - | clausesAffected 파싱 | [P4-V06]개 |

---

### 12. 요약

### 12.1 인스턴스 생성 명세

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03]개 (unique) |
| CR (확장) | `R1-\d{7}` (기존) | CR 문서 | [P4-V04]개 (unique) |
| Spec (동적) | `\d{2}\.\d{3}(?:-\d{1,2})*` | CR 문서 Cross-Spec | [P4-V05]개 |
| Section (modifiesSection) | - | clausesAffected 파싱 | [P4-V06]개 |

### 12.2 관계 생성 요약

| 관계 | 소스 | 대상 | 역관계 |
| --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR |
| hasCR | CRPack | CR | belongsToCRPack |
| affectsCoreSpec | CR | Spec | - |
| affectsTestSpec | CR | Spec | - |
| affectsOMSpec | CR | Spec | - |
| modifiesSection | CR | Section | modifiedByCR |
| modifiedByCR | Section | CR | modifiesSection |

### 12.3 누적 인스턴스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), CR 확장 ([P4-V04]), Spec 동적 ([P4-V05]), Section 매칭 ([P4-V06])** |

---

## Phase-4 온톨로지 설계 완료

Phase-4 CR Document Ontology 설계가 완료되었습니다.

| 항목 | 내용 |
| --- | --- |
| **신규 클래스** | CRPack |
| **확장 클래스** | CR (DP, OP 확장), Section (OP 확장) |
| **데이터 소스** | CR 문서 [P4-V04]개 (unique), Cover Sheet [P4-V02]개. 팩 후보·생성 수와 No-Cover 분류는 Appendix A 및 README 참조 |

## Appendix A: 기준 수치

> 이 표는 기존 구축·검증 시점의 기준 수치를 보존한다.
>

> 새 입력은 파싱·생성·적재·검증을 실행하고 결과를 대조한다. 이전 기준값은 해당 실행 기록과 함께 보존한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P4-V01 | CR 문서 수 (raw) | 2,795 | Rel-15 ~ Rel-20 전체 |
| P4-V02 | Cover Sheet 수 | 650 | *_cover.docx 파일 수 (릴리스 디렉토리마다 한 번씩 센다. 서로 다른 팩 525) |
| P4-V03 | CRPack 인스턴스 (unique) | 522 | unique RP번호 기준. 팩 후보(Cover Sheet 팩 + R1 CR 이 든 No-Cover 팩 디렉토리) 525 가운데 소속 CR 이 0개인 3개는 hasCR 1..* 를 어기므로 만들지 않는다. R1 CR 이 없는 No-Cover 팩 디렉토리 59(TSG 직접 제출 CR 하나만 든 디렉토리)는 처음부터 팩 후보가 아니다. 3 = TSG 회의가 같은 CR 파일을 다른 RP 번호로 다시 내어 CR 이 다시 낸 팩(CR 시트 판정 `approved`)에 속하고 소속 CR 이 0개가 된 앞 판 3 (`RP-251576` · `RP-251587` · `RP-253016`, 판정 `reissued`) |
| P4-V04 | CR 확장 인스턴스 (unique) | 2,120 | unique tdocNumber 기준. CR Pack 순수 커버 문서와 CR 서식이 없는 문서(`no_cr_form`) 제외 |
| P4-V05 | Spec 동적 생성 수 | 7 | Other Specs Affected에서 Phase-1에 없는 Spec |
| P4-V06 | Section 확장 인스턴스 (modifiesSection) | 1,621 | clausesAffected 파싱 → Section 매칭 (release-키 Section) |
| P4-V07 | reasonForChange 커버리지 | 100.0% | 2,120/2,120 = 100.0% |
| P4-V08 | clausesAffected 커버리지 | 99.0% | 2,099/2,120 = 99.0% |
| P4-V09 | tsgMeeting 추출률 | 100% | 522/522 (분모 = 생성된 CRPack) |
| P4-V10 | No-Cover 팩 디렉토리 수 | 59 | cover docx 미보유 팩 디렉토리 실측. 모두 TSG 직접 제출 CR(RP 번호만 가진 문서) 하나만 들어 R1 CR 문서가 없고, 소속 CR 0 이라 CRPack 을 만들지 않는다 |
