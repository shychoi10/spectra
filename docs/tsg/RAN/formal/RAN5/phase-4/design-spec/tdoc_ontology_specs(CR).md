# phase-4: Ontology 101 기반 적합성 시험 엔지니어 타겟으로 확장-2 (CR)

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

> 이 문서는 초기 설계와 Appendix A의 당시 측정 기록을 보존한다. 현행 입력·추출은 [Step-1](../step1_cr_parsing.md), 적재는 [Step-2](../step2_neo4j_loading.md)를 따른다. 현재 파서는 CR 서식 표의 레이블을 읽으며, Section 연결은 파싱된 CR의 `clauses_affected`·`spec_number`·`release`를 사용하고, 로더는 Phase-1에 없는 CR도 `MERGE`로 backfill한다.

Appendix A는 당시 구축 결과(P4-V04=16 동적 Spec / 전체 Spec 169)를 보존한다. 동적 Spec의 `hasSection`은 `0..*`를 허용한다.

## Step 1: Domain과 Scope 결정

> Ontology 101 설계 절차
>
> 온톨로지 개발의 시작점으로 도메인과 적용 범위를 정한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN5 Change Request(CR) 문서의 본문 내용과 Spec 간 영향 관계**

### 1.2 For what are we going to use the ontology?

- CR 변경 근거 추적 — 왜 이 변경이 필요했는가
- Cross-Spec 영향 분석 — CR이 다른 Spec에 미치는 파급 효과
- CR Pack 단위 분석 — TSG 제출 단위로 CR 그룹 분석
- Phase 1-3 연계 — Conclusion → CR → TS Section 전체 추적

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| 적합성 시험 엔지니어 | 유사 CR의 변경 근거 참조, 영향 범위 사전 파악 |
| 표준화 엔지니어 | 특정 Section 변경의 이유와 배경 이해 |
| 전략/기획 | 기술 트렌드 분석 (어떤 이유로 변경이 많은가) |
| IP/특허 | 기술 기여 증거 (변경 이유, 요약 텍스트) |

### 1.4 데이터 소스

| 항목 | 내용 |
| --- | --- |
| CR 문서 | Word 형식 (.docx), [P4-V01] (Rel-15~Rel-19 범위) |
| 파일 구조 | CR 한 건 = 한 파일(CR-Form Cover Sheet + 본문). 팩마다 팩 커버 `RP-NNNNNN_cover.*` 한 벌이 따로 있다 (TSG 폴더) |
| 팩 디렉토리 | TSG 하위 RP 폴더 |

> **RAN5 CR 파일 구조**: CR 한 건의 Cover Sheet 정보(spec/CR번호/release/title/source 등)와 본문(reasonForChange 등)은 한 파일 안의 CR-Form 테이블에서 함께 추출한다. 이와 별개로 팩 디렉토리(`Rel-*/TSG/RP-*/`)마다 TSG 제출용 **팩 커버** `RP-NNNNNN_cover.doc(x)` 가 있다 — CR 이 아니므로 CR 수집에서 빼고, `CRPack.tsgMeeting` 의 소스로만 쓴다(§5 CRPack).

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~3 온톨로지의 확장이다.
>
> - Phase-1~3의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-4는 CR 문서 본문 정보를 추가하고 기존 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

### 1.6 RAN5 CR 데이터 특성

사전 스캔 결과:

| 항목 | 값 | 근거 |
| --- | --- | --- |
| CR 문서 수 (입력 폴더) | [P4-V01] | CR 입력 디렉토리 전수 |
| CR 총 수 (Neo4j) | [P1-V02] | Phase-1 기준 |
| CR → 38.5xx Spec | [P1-V10] | Phase-1 `MODIFIES` 관계 (Spec 수) |
| clausesAffected 보유율 | [P3-V05] | Phase-3 Appendix A 참조 |
| 파일 구조 | CR 파일 = CR-Form + 본문 통합 · 팩 커버 1,512 벌 별도(원본 `.doc` 1,355 · `.docx` 157) | 입력 트리 실측 |
| 파일 형식 | 원본 `.docx` 26,342 · `.doc` 9,829 (`.doc` 는 파생 트리의 `.docx` 변환본으로 읽는다) | 입력 트리 실측 |
| TDoc 접두사 | `R5-\d{6}` (6자리) | RAN5 표준 |
| Phase-2 Resolution 타입 | Conclusion만 (Agreement/WA 부재) | Phase-2 결과 |
| 도메인 | 적합성 시험 (Conformance Testing) | 38.5xx 시리즈 |

---

### 2. Scope 정의

### 2.1 포함 (In Scope)

| 구분 | 포함 대상 | Phase 1 대비 |
| --- | --- | --- |
| CR 변경 근거 | Reason for change | **신규** |
| CR 변경 요약 | Summary of change | **신규** |
| CR 미승인 영향 | Consequences if not approved | **신규** |
| Cross-Spec 관계 | Other Specs Affected (Core/Test/O&M) | **신규** |
| CR Pack 구조 | CR-Form 테이블 기반 CR 그룹핑 | **상세화** |
| Clauses Affected | CR → Section 연결 | **향상** |

### 2.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| Track Changes 변경 블록 | Vector DB 영역 |
| 기술 테이블 셀 데이터 | Vector DB 영역 |
| 시험 파라미터 수치 | Vector DB 영역 |

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR 메타데이터 (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Track Changes 변경 블록 |
| CRPack 구조 (ID, TSG Meeting, CR 목록) | 기술 테이블 셀 데이터 |
| Cross-Spec 영향 관계 | 시험 파라미터 수치 |
| CR → Section 연결 | |

**연결 키**: tdocNumber (예: `R5-242321`)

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
| 4-2 | 특정 Conclusion이 참조한 CR의 변경 이유와 요약은? |
| 4-3 | 특정 Work Item 관련 CR이 수정하는 Section 목록은? |
| 4-4 | 특정 회사의 CR이 영향주는 다른 Spec 목록은? |
| 4-5 | 특정 회의에서 참조된 CR의 변경 요약 목록은? |

---

### 4. CQ 결과 규칙

### 4.1 정렬 기준

| CQ 그룹 | Primary Sort | Secondary Sort |
| --- | --- | --- |
| CQ1 | tdocNumber DESC | - |
| CQ2 | Count DESC | Spec ASC |
| CQ3 | tsgMeeting 회의 번호(`RAN#` 뒤 정수) DESC — 문자열 정렬은 `RAN#99` 를 `RAN#111` 앞에 둔다 | crPackId ASC |
| CQ4 | meetingNumberInt DESC | tdocNumber DESC |

---

### 5. CQ 요약

| CQ 그룹 |
| --- |
| CQ1 (변경 근거) |
| CQ2 (Cross-Spec) |
| CQ3 (CR Pack) |
| CQ4 (Phase 1-3 연계) |

---

## Step 2: 기존 온톨로지 재사용 검토

> Ontology 101 설계 절차
>
> 기존 온톨로지를 검토하고 재사용·정교화·확장할 수 있는지 판단한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. Phase-1~3 온톨로지 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |

> RAN5 Phase-2에는 Conclusion만 (Agreement/WorkingAssumption 없음).

### 2. CQ 기반 클래스/관계 사용 분석

| Phase-1 클래스 | CQ | 필요 |
| --- | --- | --- |
| CR | CQ 전체 | ✅ 핵심 (확장 대상) |
| Spec | CQ2, CQ4 | ✅ |
| Meeting | CQ4-5 | ✅ |
| Company | CQ4-4 | ✅ |
| WorkItem | CQ3-2, CQ4-3 | ✅ |

| Phase-2 클래스 | CQ | 필요 |
| --- | --- | --- |
| Conclusion | CQ4-2, CQ4-5 | ✅ |

| Phase-3 클래스 | CQ | 필요 |
| --- | --- | --- |
| Section | CQ4-1, CQ4-3 | ✅ |

### 3. 요약

| 구분 | 대상 |
| --- | --- |
| **Phase-1~3 재사용** | CR, Spec, Meeting, Company, WorkItem, Conclusion, Section |
| **Phase-4 신규** | CRPack |
| **Phase-4 확장** | CR (DP + OP 추가), Section (OP 추가) |

---

## Step 3: 중요 용어 나열

> Ontology 101 설계 절차
>
> 설명할 대상과 관계를 표현하는 중요 용어를 목록으로 정리한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. 용어 목록

| 카테고리 | 용어 |
| --- | --- |
| **클래스 후보** | CRPack |
| **CR 본문 속성** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Cross-Spec 관계** | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| **CR-Section 관계** | modifiesSection, modifiedByCR |
| **CRPack 속성** | crPackId, tsgMeeting |
| **CRPack 관계** | hasCR, belongsToCRPack |
| **Phase-1~3 재사용** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

---

## Step 4: 클래스와 계층 구조 정의

> Ontology 101 설계 절차
>
> 클래스와 클래스 계층을 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. Phase-4 신규 클래스

| 클래스 | 정의 | 상위 | 하위 |
| --- | --- | --- | --- |
| **CRPack** | TSG 회의에 제출되는 CR 묶음 단위 | 없음 | 없음 |

### 2. 기존 클래스 확장

| 클래스 | 확장 내용 |
| --- | --- |
| CR | DP/OP 추가 (Step 5 참조) |
| Section | OP 추가 (modifiedByCR) |

### 3. 전체 클래스 계층 다이어그램

```
┌──────────────────────────────────────────────────────────────────┐
│                    RAN5 CR Ontology (Phase-4)                    │
├──────────────────────────────────────────────────────────────────┤
│  [Phase-1] Tdoc → CR ◄─ 속성 확장, LS, Meeting, Company, ...     │
│  [Phase-2] Conclusion                                            │
│  [Phase-3] Section ◄─ modifiedByCR, TSTable, TSFigure            │
│  [Phase-4] CRPack ⭐                                             │
└──────────────────────────────────────────────────────────────────┘
```

### 4. 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: 속성(Slot) 정의

> Ontology 101 설계 절차
>
> 클래스 인스턴스의 속성과 다른 인스턴스와의 관계를 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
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

*참고: affectsCoreSpec/TestSpec/OMSpec의 역방향 탐색(CQ2-3)은 별도 역관계 property 없이 쿼리로 해결 (Step 5 §9 참조)*

---

### 3. CRPack 클래스 속성

### 3.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| crPackId | String | CR Pack 고유 식별자 | RP 팩 디렉토리명 (예: "RP-250233") |
| tsgMeeting | String | Pack이 제출된 TSG 회의 | 팩 커버 `RP-NNNNNN_cover.*` (예: "RAN#103") |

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

- Phase-1 `clausesAffected`는 원본 메타데이터로 보존한다
- 현행 Section 연결은 Phase-4 CR 서식에서 추출한 `clauses_affected`와 `spec_number`·`release`를 사용한다
- 절 후보를 release별 Section으로 해소하여 `modifiesSection` 관계를 생성한다

> **입력 범위**: [P3-V05]는 Phase-1 메타데이터의 보유율이다. Phase-4 서식 필드의 보유율과 실제 Section 연결 수는 별도로 측정한다.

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

Cross-Spec 역방향 탐색을 위한 `affectedByCR`는 별도 property로 정의하지 않는다.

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

**설계한 속성과 관계가 전체 CQ의 질의 경로를 제공한다.** 실제 입력의 결과는 Appendix A의 검증 기록과 구분해 확인한다.

---

## Step 6: 제약조건(Facet) 정의

> Ontology 101 설계 절차
>
> 속성의 값 범위와 개수 등 제약을 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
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
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | 파싱된 `clauses_affected`의 절 후보와 Section 매칭 결과에 따른다 |

---

### 4. CRPack Data Property Facet

| Property | Type | Cardinality | Required | 근거 |
| --- | --- | --- | --- | --- |
| crPackId | String | 1 | ✅ | PK, 패턴: `RP-\d{6}` |
| tsgMeeting | String | 0..1 | ❌ | 팩 커버가 없거나 회의를 읽지 못하거나 커버끼리 회의가 어긋나는 경우 null (§5 CRPack) |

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
| specNumber | ✅ | Spec 번호 (예: "38.508") |
| specTitle | ❌ | Spec 제목 (가능하면 조회) |

**예시:**

- CR 문서에 "36.521-1" 참조 → Phase-1 인스턴스에 없음 → specNumber="36.521-1"인 Spec 인스턴스 동적 생성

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

> Ontology 101 설계 절차
>
> 정의한 클래스의 개별 인스턴스를 생성한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. 데이터 소스

| 소스 | 형식 | 수량 | 용도 |
| --- | --- | --- | --- |
| CR 문서 | Word (.docx) | [P4-V01] | CR 확장 속성 + CRPack 인스턴스 |

> **RAN5 고유**: CR 한 건의 Cover Sheet와 본문은 한 파일에 합쳐져 있다. 파서는 서식 레이블을 가진 CR-Form 표와 이어진 서식 표를 찾아 메타데이터를 추출한다. 팩 커버 `RP-NNNNNN_cover.*`는 `CRPack.tsgMeeting`의 소스이다.

---

### 2. 파싱 대상 CR 선정 기준

**Phase-4 파싱 대상:**

- TSG 폴더(CR 입력 디렉토리 내 `Rel-*/TSG/RP-*/*.docx`)에 포함된 CR 문서 대상
- CR-Form 테이블 기반 CRPack 생성 + CR 문서 메타데이터 확장

**CR Pack 순수 커버 문서 제외 규칙:**

- 순수 CR Pack 커버 문서는 개별 CR 파싱 대상에서 제외한다. 사전 스캔에서 팩 커버는 `RP-XXXXXX_cover.doc(x)` 이름이었다(1,512 벌). 현행 수집은 `_cover.docx` 접미로 구분한다 — 이름 규칙이 실물과 어긋나면 커버가 CR 로 들어가 tdoc 추출 실패로 셈해진다
- CR Pack 커버 문서 본문에 참조된 R5 번호를 개별 CR의 tdocNumber로 잘못 추출하는 것을 방지하기 위함

**대용량 처리 전략:**

- CR 파서는 배치별 프로세스 풀을 사용한다. `SPECTRA_PARSE_WORKERS`를 양의 정수로 설정하면 워커 수의 상한을 낮출 수 있다.
- Resume 로직 필수 (중단 시 재시작 지점 기록)
- 메모리 관리: 배치 단위 Neo4j 적재 (현행 로더 `BATCH_SIZE=500`)

---

### 3. ID 생성 규칙

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (Phase-1 기존) | `R5-\d{6}` | R5-242321 |
| Spec | specNumber (Phase-1 기존) | `\d{2}\.\d{3}(-\d+)?` | 38.508, 38.521-1 |

---

### 4. CR 문서 파싱 규칙 (RAN5 고유)

### 4.1 CR-Form 테이블 구조

> **RAN5 핵심**: CR의 Cover Sheet는 문서 내 CR-Form 표로 존재한다. 아래 Table 0/2는 초기 관찰 예시이다. 현행 `find_cr_form_table`은 레이블·서식 블록으로 표를 찾고, 중첩 표와 분할된 서식 표를 함께 처리한다. 팩 커버는 §5 CRPack의 입력이다.

| 테이블 | 내용 |
| --- | --- |
| Table 0 | spec, CR번호, rev, version |
| Table 2 | Title, Source, Work Item, Category, Reason for change, Summary of change, Consequences if not approved, Clauses affected, Other Specs Affected |

**파싱 전략:**

1. `cr_form.form_tables`에서 서식 레이블을 가진 표를 찾고, 이어진 서식 본문 표들의 합계가 10행 이상인지 확인한다
2. `cr_form_slot.form_value`로 변경 이유·요약·미승인 영향·영향 절을 읽는다. 레이블 칸이 손상된 경우 서식 슬롯 구조도 사용한다
3. 제목·분류·작업 항목은 서식 필드를 사용하고, CR 번호·개정은 파일명 값을 우선한 뒤 서식 값으로 보충한다

### 4.2 TDoc 번호 추출

| 패턴 | 정규식 | 예시 |
| --- | --- | --- |
| RAN5 TDoc | `R5-\d{6}` | R5-242321 |

### 4.3 Other Specs Affected 파싱

```
Other specs affected:  Other core specifications  →  [Spec 목록]
                       Test specifications        →  [Spec 목록]
                       O&M Specifications         →  [Spec 목록]
```

각 → 이후 텍스트에서 specNumber 패턴 `\d{2}\.\d{3}(-\d+)?` 추출.

> RAN5 Spec 번호에는 `-1`, `-2`, `-3` 등의 접미사가 있는 경우가 있음 (예: 38.521-1, 38.521-3).

### 4.4 modifiesSection 생성

**입력:**
- Phase-4 파싱 결과 `clauses_affected`: "5.1.3.2, 6.2A.3"
- 같은 결과의 `spec_number`와 `release`

**처리:**
1. 공통 `cr_clause.clause_candidates`로 `clauses_affected`에서 절 후보를 추출한다
2. 각 sectionNumber 를 CR 의 대상 release 기준으로 Phase-3 release-키 Section `{specNumber}-Rel-{N}-{sectionNumber}` 에 맞춘다. 대상 release 에 그 절이 없으면 그 이하에서 가장 최신 release, 그것도 없으면 그 절이 있는 가장 최신 release 를 쓰고, 어디에도 없으면 버린다(대상 release 를 모르면 최신 release)
3. Phase-3 Section 인스턴스와 매칭
4. 매칭되면 modifiesSection 관계 생성

> **Section 범위**: Phase-3의 `BELONGS_TO_SPEC` 연결을 가진 Section을 대상으로 해소하며, 완전성 검사를 통과한 인덱스를 사용한다.

### 4.5 CR 파일명 패턴

```
{specNumber}_CR{crNum}_(Rel-{N})_R5-{tdocNumber}_description.docx
예: 38508-1_CR3115_(Rel-18)_R5-242321_description.docx
```

파일명에서 specNumber, crNumber, release, tdocNumber 추출 가능.

---

### 5. CRPack 인스턴스 생성

**소스**: crPackId 는 RP 폴더명, tsgMeeting 은 그 폴더의 팩 커버, CR 목록은 폴더 안 CR 문서의 CR-Form — 입력 파일([P4-V01])

| 속성 | 소스 위치 | 변환 규칙 |
| --- | --- | --- |
| crPackId | 파일 상위 디렉토리명 | `RP-\d{6}` 패턴 추출 |
| tsgMeeting | 팩 커버 `RP-NNNNNN_cover.docx`(파생 트리 변환본 포함) 앞 다섯 문단 | `(TSG[- ]?)?RAN\s*(Meeting\s*)?#(\d+)` → `RAN#NNN`. 커버가 없거나 회의를 못 읽으면 null, 한 팩의 커버들이 서로 다른 회의를 가리키면 null + 충돌로 기록 |

**CR 목록 추출:**
1. 같은 RP 폴더 내 CR 문서에서 `R5-\d{6}` 패턴 추출
2. Phase-1 CR 인스턴스와 매칭
3. hasCR 관계 생성

---

### 6. CR 인스턴스 확장

### 6.1 기존 인스턴스 활용

- Phase-1에서 생성된 CR 인스턴스 중 매칭분에 대해 속성 추가
- 현행 로더는 기존 인스턴스를 확장하고, Phase-1에 없는 CR도 `MERGE`로 보충한다. 기존 인스턴스만 확장한다는 초기 설계와 구분한다

### 6.2 CR 문서 → Phase-1 CR 매칭 규칙

1. 파일명에서 tdocNumber를 우선 추출하고, 파일명에 없으면 서식 유무를 고려한 문서 내부 추출 경로를 사용한다
2. 패턴: `R5-\d{6}`
3. Phase-1 CR 인스턴스와 tdocNumber로 매칭
4. 매칭되지 않은 CR은 현행 로더의 backfill 경로로 처리한다. 매칭 실패 시 오류 로그만 남기던 초기 규칙은 설계 이력이다

### 6.3 Data Property 매핑

| 속성 | 소스 위치 | 변환 규칙 | 커버리지 |
| --- | --- | --- | --- |
| reasonForChange | CR-Form "Reason for change" | 텍스트 추출, 빈 값이면 null | [P4-V06] |
| summaryOfChange | CR-Form "Summary of change" | 텍스트 추출, 빈 값이면 null | (Appendix A 참조) |
| consequencesIfNotApproved | CR-Form "Consequences if not approved" | 텍스트 추출, 빈 값이면 null | (Appendix A 참조) |

### 6.4 Object Property 매핑

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| belongsToCRPack → CRPack | RP 폴더명 | CR이 포함된 Pack의 crPackId로 연결 |
| affectsCoreSpec → Spec | CR-Form "Other core specifications" | §4.3 참조 |
| affectsTestSpec → Spec | CR-Form "Test specifications" | §4.3 참조 |
| affectsOMSpec → Spec | CR-Form "O&M Specifications" | §4.3 참조 |
| modifiesSection → Section | Phase-4 `clauses_affected`·`spec_number`·`release` | §4.4 참조 |

---

### 7. Spec 동적 생성

### 7.1 필요 상황

CR 문서의 "Other Specs Affected"에서 Phase-1 Spec 인스턴스에 없는 Spec 참조 시

### 7.2 생성 규칙

| 속성 | 값 |
| --- | --- |
| specNumber | 추출된 Spec 번호 (예: "38.508") |
| specVersion | null (버전 정보 없음) |

### 7.3 동적 생성 Spec의 제약사항

| 항목 | 내용 |
| --- | --- |
| hasSection 관계 | **없음** (Phase-3 Section과 연결 없음) |
| 용도 | Cross-Spec 영향 분석 (CQ2)에서 참조 대상으로만 사용 |
| 향후 확장 | 해당 Spec의 TS 문서 파싱 시 Section 연결 가능 |

> **Phase-3 hasSection Cardinality 정합성**: `hasSection: Spec → Section`은 `0..*`를 허용한다. 동적 생성 Spec은 Cross-Spec 참조 대상으로 먼저 구성하고, 해당 TS 파싱 시 Section을 연결한다. 이전 모집단의 22건(95−73)과 Appendix A의 16건(전체 169)은 각각의 구축 기록이다.

---

### 8. Spec별 CR 분포 (사전 스캔 결과)

| Spec |
| --- |
| 38.523-1 (NR UE conformance) |
| 38.533 (NR UE RRM conformance) |
| 38.521-1 (NR UE RF conformance, Range 1 Standalone) |
| 38.508-1 (적합성 시험 UE) |
| 38.521-3 (NR UE RF conformance, Range 1·2와 다른 무선의 interworking) |
| 36.521-1 (LTE UE conformance) |
| 기타 |

> **RAN5 특성**: 38.5xx 시리즈(적합성 시험 규격)에 CR 집중.

---

### 9. 예시 인스턴스

아래 JSON은 속성과 관계 구조를 설명하기 위한 합성 예시이다.

### 9.1 CRPack 예시

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-250233",
  "crPackId": "RP-250233",
  "tsgMeeting": "RAN#107",
  "hasCR": [
{ "@id": "tdoc:R5-242320" },
{ "@id": "tdoc:R5-242321" }
  ]
}
```

### 9.2 CR 확장 예시

아래 본문 속성은 실제 CR 인용 대신 필드 의미를 설명하는 합성 값이다.

```json
{
  "@type": "CR",
  "@id": "tdoc:R5-242321",
  "tdocNumber": "R5-242321",
  "reasonForChange": "추가된 시험 조건을 시험 사례에 반영하기 위한 변경이다.",
  "summaryOfChange": "시험 절차와 판정 기준을 추가한다.",
  "consequencesIfNotApproved": "새 시험 조건에 대한 검증 범위가 정의되지 않는다.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-250233" },
  "affectsTestSpec": [{ "@id": "tdoc:spec/38_521-1" }],
  "modifiesSection": [
{ "@id": "tdoc:section/38.508-1-Rel-18-4.5" }
  ]
}
```

---

### 10. 생성 순서

```
[1단계] Phase-1~3 인스턴스 확인 + backfill 중복 노드 병합
│
▼
[2단계] CRPack 생성 (RP 폴더 기반 + CR-Form 테이블 파싱)
│
▼
[3단계] Spec 동적 생성 (Other Specs Affected에서 누락 Spec)
│
▼
[4단계] CR 확장 (reasonForChange, summaryOfChange, Cross-Spec, modifiesSection)
│       파싱은 배치별 프로세스 풀로 처리하고, 로더는 출력 JSON을 직접 읽어 적재
▼
[5단계] 역관계 생성 (hasCR ← belongsToCRPack, modifiedByCR ← modifiesSection)
│
▼
[6단계] 정합화 (입력 JSON 에 없는 Phase-4 소유 노드·관계 제거)
```

**정합화 규칙.** 적재는 MERGE 라 입력에서 빠진 것을 스스로 지우지 않는다 — 그대로 두면 KG 는 현재 파서 출력의 함수가 아니라 지난 적재들의 합집합이 된다. 그래서 로더가 자기 소유분만 입력과 맞춘다.

| 대상 | 제거 조건 |
| --- | --- |
| CRPack 노드 | crpacks 입력에 없는 crPackId |
| BELONGS_TO_CR_PACK / HAS_CR | 입력에 없는 (CR, Pack) 쌍 |
| AFFECTS_CORE_SPEC / AFFECTS_TEST_SPEC / AFFECTS_OM_SPEC | 허브 Spec(`specRelease IS NULL`)이 아닌 Spec 으로 간 것, 또는 입력의 Other Specs Affected 에 없는 (CR, Spec) 쌍 |
| CR 의 reasonForChange / summaryOfChange / consequencesIfNotApproved | 입력에 없는 CR 에 남은 값. 노드는 Phase-1 소유이므로 속성만 지운다 — 남기면 옛 파싱이 다른 문서에서 읽은 값이 그 CR 의 변경 이유로 읽힌다 |
| MODIFIES_SECTION / MODIFIED_BY_CR | 이번 적재에서 해석되지 않은 (CR, Section) 쌍 |
| Phase-4 backfill CR 노드 | 같은 tdocNumber 의 `Tdoc` 노드가 있거나 입력에 없는 경우. 단 다른 단계에서 생성한 관계(예: Email Layer `ANCHORS`)가 달린 노드는 남기고 수만 보고한다 |

**backfill 중복 노드 병합.** Phase-1 식별 정보(`:Tdoc` 라벨·`id`)가 없는 backfill CR 뒤에 같은 tdocNumber의 Tdoc이 적재되면 노드와 관계가 중복될 수 있다. 로더는 먼저 대응하는 Tdoc 노드를 찾아 병합한다. 다른 단계에서 생성한 관계도 Tdoc으로 옮기되, 타입·상대 노드·속성이 모두 같은 관계가 이미 있으면 중복 생성하지 않는다. 대응 Tdoc이 여러 개이면 병합하지 않고 건수를 보고한다. 위 표의 backfill 제거 조건은 이 병합 후 남은 모호한 중복 노드와 입력 밖 노드에 적용한다. 관계를 보존하기 위해 병합을 삭제보다 먼저 수행한다.

`--dry-run` 은 KG 에 기록하지 않고 흡수·정합화가 바꿀 건수만 출력한다. 적재 직후 `--dry-run` 이 전부 0(남긴 노드 수 제외)이어야 멱등이다.

---

### 11. 역관계 자동 생성

| 정방향 생성 시 | 역방향 자동 생성 |
| --- | --- |
| CR -[BELONGS_TO_CR_PACK]-> CRPack | CRPack -[HAS_CR]-> CR |
| CR -[MODIFIES_SECTION]-> Section | Section -[MODIFIED_BY_CR]-> CR |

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
| Phase-1 | CR | [P1-V02] | ✅ 기존 |
| Phase-1 | Spec | [P1-V10] | ✅ 기존 |
| Phase-3 | Section | [P3-V01] | ✅ 기존 |
| **Phase-4** | **CRPack** | **[P4-V02]** | 🔶 신규 |
| **Phase-4** | **CR 확장** | **[P4-V03]** | 🔶 기존 인스턴스 확장 |
| **Phase-4** | **Spec (동적 생성)** | **[P4-V04]** | 🔶 Cross-Spec 참조 시 |
| **Phase-4** | **Section (modifiesSection)** | **[P4-V07]** | 🔶 clausesAffected → Section 매칭 |

---

### 13. 검증 규칙

### 13.1 무결성 검증

| 검증 항목 | 규칙 | 오류 처리 |
| --- | --- | --- |
| CRPack ID 중복 | crPackId 유일 | 오류 로그 + 스킵 |
| CRPack ID 패턴 | `RP-\d{6}` | 오류 로그 |
| tsgMeeting 패턴 | `RAN#\d+` (파서가 커버 표기를 이 형태로 정규화) | 오류 로그 |
| hasCR 최소 1개 | CRPack당 최소 1개 CR | 오류 로그 |
| CR 존재 확인 | hasCR 대상 CR이 존재 | 현행 로더는 Phase-1 매칭분을 확장하고 나머지는 backfill |
| CR 중복 참조 | 같은 CR이 여러 Pack에 속함 | 오류 로그 (Functional 위반) |
| Spec 존재 확인 | affectsXXXSpec 대상 확인 | 없으면 동적 생성 |
| Section 존재 확인 | modifiesSection 대상 확인 | 없으면 관계 미생성, 로그 |
| CR 매칭 | 파싱된 tdocNumber로 CR 연결 | `MERGE` backfill 및 중복 병합 규칙 적용 |

### 13.2 통계 검증

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | RP 디렉토리와 팩 커버·CR 문서 | [P4-V02] |
| CR (확장) | `R5-\d{6}` (기존) | CR 문서 | [P4-V03] |
| Spec (동적) | `\d{2}\.\d{3}(-\d+)?` | CR 문서 Cross-Spec | [P4-V04] |
| Section (modifiesSection) | — | clausesAffected 파싱 | [P4-V07] |

---

### 14. 요약

### 14.1 인스턴스 생성 명세

| 클래스 | ID 패턴 | 데이터 소스 | 인스턴스 수 |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | RP 디렉토리와 팩 커버·CR 문서 | [P4-V02] |
| CR (확장) | `R5-\d{6}` (기존) | CR 문서 | [P4-V03] |
| Spec (동적) | `\d{2}\.\d{3}(-\d+)?` | CR 문서 Cross-Spec | [P4-V04] |
| Section (modifiesSection) | — | clausesAffected 파싱 | [P4-V07] |

### 14.2 관계 생성 요약

| 관계 | 소스 | 대상 | 역관계 | 실측 |
| --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR | [P4-V03] |
| hasCR | CRPack | CR | belongsToCRPack | [P4-V03] |
| affectsCoreSpec | CR | Spec | — | — |
| affectsTestSpec | CR | Spec | — | — |
| affectsOMSpec | CR | Spec | — | — |
| modifiesSection | CR | Section | modifiedByCR | [P4-V05] |
| modifiedByCR | Section | CR | modifiesSection | [P4-V05] (양방향 동일) |

### 14.3 누적 인스턴스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V02]), CR 확장 ([P4-V03]), Spec 동적 ([P4-V04]), Section 매칭 ([P4-V07])** |

---

## Phase-4 온톨로지 설계 완료

| 항목 | 내용 |
| --- | --- |
| **신규 클래스** | CRPack |
| **확장 클래스** | CR, Section |

---

## Appendix A: 기준 수치

> 이 테이블이 Spec의 수치 갱신의 기준 표이다.

> 새 미팅 데이터 추가 시 해당 PC의 파싱·적재·CQ 검증 산출물을 확인하고 이 표와 연결된 문서를 함께 갱신한다.

> **구현 완료 후 실측치로 작성한다.** (구현 전 미측정으로만 채운 형식적인 표 작성 금지)

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P4-V01 | CR 문서 수 (파싱) | 29,438 | unique (40,920 입력. 팩 표지 1,790 은 입력 밖, 중복 제거 9,614, tdoc 추출 실패 1,839, CR 폴더 첨부 27, TSG CR 디렉토리 문서 1, CR 서식이 없는 문서 1 제외. 본문을 읽지 못하는 문서 21 은 열기 실패 기록으로 입력에 든다) |
| P4-V02 | CRPack 인스턴스 | 1,430 | tsgMeeting 채움 1,430/1,430 (RAN#78 ~ RAN#112, 회의 35개) |
| P4-V03 | CR 확장 인스턴스 | 29,438 | BELONGS_TO_CR_PACK 기준. 같은 tdocNumber 의 CR 노드 중복 0 |
| P4-V04 | Spec 동적 생성 수 | 16 | `_dynamic` 표지 Spec (전체 Spec 169). 로더는 이번 적재에서 새로 만든 Spec 만 센다 — 재적재 시 0 |
| P4-V05 | MODIFIES_SECTION 관계 수 | 38,324 | 양방향 (MODIFIED_BY_CR 동일). Neo4j 실측 |
| P4-V06 | reasonForChange 커버리지 | 29,420/29,438 (99.9%) | 파서 출력과 Neo4j 확장 실측 일치 |
| P4-V07 | clausesAffected 매칭 Section 수 | 13,612 | DISTINCT Section |

### A.2 구현 CQ 검증 결과

> Step 1 §3 CQ는 온톨로지 **설계 근거**이다.
아래는 구현에서 사용하는 **검증 CQ**로, 설계 CQ를 포함하되 구현 검증용으로 재구성된다.
>

| 항목 | 설계 CQ (Spec §3) | 검증 CQ (구현) |
| --- | --- | --- |
| CQ 그룹 수 | 4 (CQ1~CQ4) | 4 (CQ1~CQ4) |
| 질문 수 | 15 | 15 |
| 데이터셋 | - | Phase-4 CQ 데이터셋 |
| 결과 파일 | - | Phase-4 CQ Cypher 결과 |
| 당시 검증 결과 | - | 15/15 PASS |

검증 CQ는 설계 CQ와 1:1 매핑된다. 단 아래 차이를 문서화한다:

- **CQ3-3 (TSG 회의별 CR Pack)**: 설계 의도대로 특정 TSG 회의(RAN#111)의 `CRPack.tsgMeeting` 로 필터해 그 회의에 제출된 CR Pack 과 팩별 CR 수를 돌려준다.
- **CQ4-2**: 설계는 "특정 Conclusion이 참조한 CR의 변경 이유·요약"이나, 구현은 LIMIT 5 요약으로 간략화한다 (현행 CQ는 Conclusion에서 `ABOUT_TDOC|REFERENCES`로 CR을 찾고 `REVISED_TO*0..`로 최종 문서의 변경 이유·요약을 조회한다).

### A.3 미측정·제약 항목

| 항목 | 현 상태 | 사유 |
| --- | --- | --- |
| CRPack.tsgMeeting 추출 | 구현 | 팩 커버에서 추출(§5 CRPack). 적재된 1,430 팩 전부 채움, 커버 충돌 0 |
| Cover 없는 팩 수 | 0 (적재 팩 기준) | 커버 없는 팩 디렉토리 10개는 CR 문서도 없어 CRPack 이 생기지 않는다 |
| LLM 자연어 답변 리포트 | 미생성 | Direct Cypher 검증만 수행. Query Interface(Phase-6 이후) 단계에서 통합 예정 |
