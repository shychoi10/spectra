# phase-5: Ontology 101 기반 적합성 시험 엔지니어 타겟으로 확장-3 (TR)

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

현행 생성·적재와 의미 검증은 [TR 원문 근거 계약](../../../../../build/standards/tr_source_evidence_contract.md)을 적용한다. 이 문서의 기존 설계·실행 수치는 이전 구축 기준으로 보존하며, 현재 `TRImpact`는 `NoChange`를 포함한 주장 기록이다. 정본 반영 관계는 `source_verified`인 인과 주장에 결속되고, 논의·권고는 별도 근거 관계로 표현한다.

상태 해석: trStatus는 RAN5 파서의 버전 major 기반 분류다. Completed는 연구 보고서 상태이며, TS 반영 여부는 IMPACTS_SPEC·TRImpact 및 연결 원문에서 별도로 확인한다. Release별 TR 역조회는 Cypher 역탐색으로 지원하며 이를 위해 역관계를 별도로 만들 필요는 없다. Scope/Conclusions는 앞 10개 문단을 이어 최대 800자로 추출한다. hasTRImpact는 NoChange를 포함해 0..*를 허용한다.

## Step 1: Domain과 Scope 결정

> Ontology 101 설계 절차
>
> 온톨로지 개발의 시작점으로 도메인과 적용 범위를 정한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN5 Technical Report(TR) 문서의 구조와 TS(Technical Specification)와의 관계**

RAN5는 적합성 시험(Conformance Testing) Working Group으로, TR 문서는 시험 방법론, test tolerance 산출, test point derivation 등의 연구 결과를 담는다.

### 1.2 For what are we going to use the ontology?

**Phase-1~4 온톨로지를 확장**하여 다음을 지원:

- TR-TS 추적성 — TR 연구 결과가 어떤 TS에 반영되었는가
- TR 영향 유형 분석 — ExtendSection, NoChange 별 분석
- TR 내용 검색 — Scope, Conclusions 검색
- Phase 1-4 연계 — Work Item, Company와 TR 연결

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| **적합성 시험 엔지니어** | TR 연구 결과 참조, TS 반영 추적 |
| **표준화 엔지니어** | 시험 요구사항의 연구 배경 이해 |
| **전략/기획** | 시험 방법론 기술 트렌드 분석 |
| **IP/특허** | 적합성 시험 기여 증거 (TR Conclusions) |

### 1.4 데이터 소스

| Phase | 데이터 소스 | 상태 |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ 구축 완료 |
| Phase-2 | Final Report (Word) | ✅ 구축 완료 |
| Phase-3 | TS 문서 (Word) | ✅ 구축 완료 |
| Phase-4 | CR 문서 본문 (Word) | ✅ 구축 완료 |
| **Phase-5** | **TR 문서 ([P5-V01], Word)** | 🔶 신규 |

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~4 온톨로지의 확장이다.
>
> - Phase-1~4의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-5는 TR 문서 정보를 추가하고 기존 TS/CR 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

### 1.6 RAN5 TR 데이터 특성

사전 스캔(TR DOCX 입력 디렉토리) 결과:

| 항목 | 값 | 근거 |
| --- | --- | --- |
| TR 문서 수 | [P5-V01] (38.903, 38.905, 38.918) | TR 디렉토리 전수 |
| TRImpact 수 | [P5-V02] | `tr_impact_mapping.csv` |
| 멀티파트 TR | 0 | 모두 단일 .docx |
| ImpactType 분포 | [P5-V10] 참조 | NewTS/NewSection 분기 미사용 |
| 대상 Spec 시리즈 | 38.5xx | 영향 매핑 결과 |
| TDoc 패턴 | `R5-\d{6}` (6자리) | RAN5 표준 |
| Resolution 타입 (Phase-2 의존) | Conclusion만 | Phase-2 사전 스캔 결과 |
| 도메인 | 적합성 시험 (Conformance Testing) | RAN5 WG |

---

### 2. Scope 정의

### 2.1 포함 (In Scope)

| 구분 | 포함 대상 | Phase 1-4 대비 |
| --- | --- | --- |
| **TR 메타데이터** | TR 번호, 버전, 릴리스, 상태 | **신규** |
| **TR 핵심 섹션** | Scope 요약, Conclusions 요약 | **신규** |
| **TR-TS 영향 관계** | ImpactType, 대상 TS | **신규** |
| **TR 간 참조** | TR이 참조하는 다른 TR | **신규** |
| **Work Item 연결** | TR ↔ WorkItem | **확장** |

### 2.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| TR 본문 전체 텍스트 | Vector DB 영역 |
| 측정 데이터 | Vector DB 영역 |
| 시험 파라미터 수치 | Vector DB 영역 |
| Annex 상세 내용 | Vector DB 영역 |

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR 메타데이터 (번호, 버전, 릴리스, 상태) | TR 본문 전체 텍스트 |
| TR Scope/Conclusions 발췌 (앞 10개 문단, 최대 800자) | 측정 결과 수치 |
| TR-TS 영향 관계 | 시험 파라미터 상세 |
| TR 간 참조 관계 | Annex 상세 내용 |

**연결 키**: `trNumber` (예: `38.903`), `specNumber` (예: `38.521-1`)

---

### 3. 용어 정의

| 용어 | 정의 | 온톨로지 | 예시 |
| --- | --- | --- | --- |
| **TR** | Technical Report (연구 보고서) | TechnicalReport (Phase-5) | 38.903 |
| **TS** | Technical Specification (기술 사양) | Spec (Phase-1) | 38.521-1 |
| **ImpactType** | TR이 TS에 미친 영향 유형 | Enum (Phase-5) | ExtendSection, NoChange |
| **TRStatus** | 파서가 버전으로 분류한 연구 보고서 상태 | Enum (Phase-5) | Completed |

### 3.1 용어 구분

| 헷갈리는 것 | 구분 |
| --- | --- |
| TR vs TS | TR은 연구 보고서(Informative), TS는 기술 사양(Normative) |
| Spec vs TS | Spec은 Phase-1의 규격 번호 클래스이며 TS·TR 번호를 표현한다. TS는 Technical Specification 문서 유형이다 |
| TR vs Tdoc | 다름. TR은 문서 유형, Tdoc은 회의 기고문 |

### 3.2 ImpactType 정의 (RAN5)

| ImpactType | 설명 | RAN5 사례 |
| --- | --- | --- |
| **NewTS** | 완전히 새로운 TS 생성 | RAN5 미사용 (적합성 시험 TS는 기존 TS 확장 위주) |
| **NewSection** | 기존 TS에 새 섹션 추가 | RAN5 미사용 |
| **ExtendSection** | 기존 TS 섹션 확장 | TR 38.903 → TS 38.521-1/2/3, 38.522, 38.533 (test tolerance 산출) |
| **NoChange** | TS 변경 없음 (연구만) | TR 38.918 (Network Slicing study) |

### 3.3 TRStatus 정의

| TRStatus | 설명 | RAN5 사례 |
| --- | --- | --- |
| **Draft** | 연구 진행 중 | (TBD 구현 시) |
| **Completed** | 파서 규칙에 따른 연구 보고서 완료 분류. TS 반영 여부는 영향 유형·원문 근거로 별도 확인 | 38.903, 38.905, 38.918 |

### 3.4 RAN5 TR 고유 특성

| 특성 | 설명 | Spec 반영 |
| --- | --- | --- |
| **소규모 TR** | [P5-V01] (38.903, 38.905, 38.918) | 단순 파싱 가능 |
| **단일 파일** | 멀티파트 없음 | 멀티파트 처리 로직 불필요 |
| **ExtendSection 중심** | [P5-V10] 참조 | 시험 방법론 확장 |
| **NewTS/NewSection 미사용** | RAN5는 기존 TS 확장만 | 신규 TS 생성 분기 미사용 |
| **38.5xx 영향** | 38.521-1/2/3/4, 38.522, 38.533 | 적합성 시험 TS |

---

### 4. Competency Questions

### CQ1: TR 연구현황분석

| # | Question |
| --- | --- |
| 1-1 | RAN5 TR 전체 목록은? |
| 1-2 | 특정 TR의 Scope(연구 범위)는? |
| 1-3 | 특정 TR의 Conclusions(연구 결론)은? |
| 1-4 | Completed 상태인 TR 목록은? |

### CQ2: TS 반영영향추적 ⭐ 핵심

| # | Question |
| --- | --- |
| 2-1 | 특정 TR이 영향 준 TS 목록은? |
| 2-2 | 특정 TR의 ImpactType은? |
| 2-3 | ExtendSection으로 영향 준 TR 목록은? |
| 2-4 | NoChange TR 목록은? (study only) |
| 2-5 | 특정 TS에 영향 준 TR 목록은? (역방향) |

### CQ3: 기술별 영향범위

| # | Question |
| --- | --- |
| 3-1 | TR 38.903이 어떤 TS에 영향을 미쳤는가? |
| 3-2 | TR 38.905가 어떤 TS에 영향을 미쳤는가? |
| 3-3 | TR 38.918의 연구 결과는? (NoChange) |

### CQ4: 릴리스별 연구영향

| # | Question |
| --- | --- |
| 4-1 | 특정 Release를 타겟으로 하는 TR 목록은? |
| 4-2 | 38.521-1에 영향을 준 TR과 영향 유형은? |
| 4-3 | 38.533에 영향을 준 TR과 영향 유형은? |

### CQ5: TR 간 참조관계

| # | Question |
| --- | --- |
| 5-1 | 특정 TR이 참조하는 다른 TR 목록은? |
| 5-2 | 특정 TR을 참조하는 다른 TR 목록은? (역참조) |
| 5-3 | 가장 많이 참조되는 TR Top N은? |

---

### 5. CQ 결과 규칙

### 5.1 정렬 기준

| CQ 그룹 | Primary Sort | Secondary Sort |
| --- | --- | --- |
| CQ1 | trNumber ASC | - |
| CQ2 | ImpactType ASC | trNumber ASC |
| CQ3 | trNumber ASC | specNumber ASC |
| CQ4 | Release DESC | trNumber ASC |
| CQ5 | 참조 횟수 DESC | trNumber ASC |

### 5.2 결과 개수

| CQ 유형 | 기본값 | 적용 CQ |
| --- | --- | --- |
| 단일 조회 | 1 | 1-2, 1-3, 2-2 |
| 목록 조회 | 10 | 나머지 |
| Top N | 10 | 5-3 |

---

### 6. 제약사항

| 항목 | 제약 | 비고 |
| --- | --- | --- |
| **TR-TS 영향 주장** | CSV의 원래 주장과 원문 근거 판정 결속 | 정본 관계는 `source_verified`인 인과 주장으로 생성 |
| **TR 간 참조 관계** | References 섹션에서 자동 추출 | TR 번호 정규식 매칭 |
| **TR 범위** | RAN5 38.9xx ([P5-V01]) | 38.903, 38.905, 38.918 |
| **TR 버전** | 디렉토리별 선택된 주 문서 한 벌 | 표지 버전·Release를 파일명 추출값에 우선 적용 |
| **TR-WorkItem 연결** | 파서는 Scope·본문의 SID/WID 표지에서 RP 후보 속성을 추출한다. `relatedToWorkItem` 관계는 설계 항목이며 현재 RAN5 로더의 적재 단계에 포함되지 않는다 | 역할별 단일 후보·상호 충돌 검사 |

---

### 7. CQ 요약

| CQ 그룹 | 핵심 가치 |
| --- | --- |
| CQ1. TR 연구현황분석 | TR 메타데이터 |
| CQ2. TS 반영영향추적 | **핵심: 연구→사양 추적** |
| CQ3. 기술별 영향범위 | 특정 TR의 TS 영향 종합 |
| CQ4. 릴리스별 연구영향 | 릴리스·기술 단위 연구 현황 |
| CQ5. TR 간 참조관계 | TR 참조 네트워크 |

---

## Step 2: 기존 온톨로지 재사용 검토

> Ontology 101 설계 절차
>
> 기존 온톨로지를 검토하고 재사용할 수 있는지 판단한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. Phase 1-4 재사용 검토

| Phase | 핵심 클래스 | Phase-5 연결 |
| --- | --- | --- |
| **Phase-1** | Spec, Meeting, Tdoc, Release, WorkItem, Company | ✅ Spec과 연결 (TR→TS) |
| **Phase-2** | Conclusion, Table, Figure | ⚪ 직접 연결 없음 |
| **Phase-3** | Section, TSTable, TSFigure | ✅ Section과 연결 (TR→Section) |
| **Phase-4** | CRPack | ⚪ 간접 연결 (TR→TS→CR) |

> RAN5 Phase-2에는 Conclusion만 (Agreement/WorkingAssumption 없음).

### 2. 핵심 결정: TechnicalReport 신규 클래스

Phase-1 Spec은 규격 번호의 식별자와 CR의 modifies 대상을 표현한다(TS·TR 번호 포함). TR 문서의 별도 속성(scope, conclusions, trStatus)을 표현하기 위해 **TechnicalReport 신규 클래스**를 둔다.

| 결정 | 근거 |
| --- | --- |
| TechnicalReport 신규 | TR 전용 속성 (scope, conclusions, trStatus, impactType) |
| Spec 클래스 재사용 | TR이 영향 주는 TS 대상 (Phase-1 그대로) |
| Section 재사용 | TR이 영향 주는 Section (선택) |
| WorkItem 재사용 | TR과 연결되는 WI |

### 3. 재사용 요약

| 구분 | 항목 | 출처 |
| --- | --- | --- |
| **재사용** | Spec, Section, WorkItem, Release | Phase 1, 3 |
| **신규 생성** | TechnicalReport, TRImpact, TRStatus, ImpactType | Phase 5 |

---

## Step 3: 중요 용어 나열

> Ontology 101 설계 절차
>
> 설명할 대상과 관계를 표현하는 중요 용어를 목록으로 정리한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| 문서 | TR ([P5-V01], 38.903, 38.905, 38.918) |
| 형식 | Word 문서 (단일 파일) |
| 범위 | RAN5 적합성 시험 관련 study items |

### 1.1 초기 구축 입력의 RAN5 TR 문서

| TR | 제목 | Release | ImpactType |
| --- | --- | --- | --- |
| 38.903 | Derivation of test tolerances and measurement uncertainty for UE conformance | Rel-15+ | ExtendSection |
| 38.905 | Derivation of test points for radio TX/RX | Rel-15+ | ExtendSection |
| 38.918 | Study on 5G NR UE Full Stack Testing for Network Slicing | Rel-18 | NoChange |

---

### 2. 클래스 후보

| 용어 | 데이터 소스 | 비고 |
| --- | --- | --- |
| **TechnicalReport** | TR 문서 전체 | Phase-5 신규, TR 문서 자체 |
| **TRImpact** | tr_impact_mapping.csv | Phase-5 신규, TR→TS 영향 관계 (Reification) |

### 3. TechnicalReport Data Property 후보

| 용어 | 타입 | 필수 | 비고 |
| --- | --- | --- | --- |
| trNumber | String | ✅ | 예: "38.903" |
| trVersion | String | ✅ | 예: "19.0.0" |
| trTitle | String | ✅ | TR 제목 |
| trStatus | TRStatus | ✅ | Completed |
| scope | String | ❌ | Scope 섹션 요약 |
| conclusions | String | ❌ | Conclusions 섹션 요약 |
| studyItemRpNumber | String | ❌ | RP-xxxxxx |
| workItemRpNumber | String | ❌ | RP-xxxxxx |

### 4. TRImpact Data Property 후보

| 용어 | 타입 | 필수 | 비고 |
| --- | --- | --- | --- |
| trImpactId | String | ✅ | 고유 식별자 |
| impactType | ImpactType | ✅ | ExtendSection, NoChange |
| affectedSection | String | ❌ | 영향받은 섹션 번호 (RAN5 빈값) |
| impactDescription | String | ❌ | 영향 설명 |

### 5. Object Property 후보

**TechnicalReport 관련:**

| 용어 | Domain | Range | Inverse | 비고 |
| --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR | TR이 가진 영향 |
| referencesTR | TR | TR | referencedByTR | 참조하는 TR |
| referencedByTR | TR | TR | referencesTR | 참조받는 TR |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR | TR과 연결된 WI |
| targetRelease | TR | Release | - | TR 타겟 릴리스 |

**TRImpact 관련:**

| 용어 | Domain | Range | Inverse | 비고 |
| --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact | 소스 TR (역관계) |
| impactsSpec | TRImpact | Spec | specImpactedBy | 영향받는 TS |
| specImpactedBy | Spec | TRImpact | impactsSpec | TS가 받은 영향 |
| impactsSection | TRImpact | Section | sectionImpactedBy | 영향받는 Section (선택) |

### 6. Enum 후보

**TRStatus:**

| 값 | 설명 |
| --- | --- |
| Draft | 진행 중 |
| Completed | 완료 |

**ImpactType:**

| 값 | 설명 |
| --- | --- |
| NewTS | 신규 TS 생성 |
| NewSection | 신규 섹션 추가 |
| ExtendSection | 기존 섹션 확장 |
| NoChange | TS 변경 없음 |

---

## Step 4: 클래스와 계층 구조 정의

> Ontology 101 설계 절차
>
> 클래스와 클래스 계층을 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. Phase-5 신규 클래스

| 클래스 | 정의 | 상위 | 하위 |
| --- | --- | --- | --- |
| **TechnicalReport** | TR 문서 자체 (RAN5 38.9xx) | 없음 | 없음 |
| **TRImpact** | TR→TS 영향 관계 (Reification) | 없음 | 없음 |

### 2. Reification 패턴 사용 근거

| 옵션 | 설명 | 결정 |
| --- | --- | --- |
| A. 관계에 직접 속성 | TR-[IMPACTS{type:..}]→TS | ❌ 복잡성 증가 |
| B. TRImpact 중간 클래스 (Reification) | TR→TRImpact→TS | ✅ Phase 1-4 일관성 |

TRImpact 중간 클래스가 주장 신원과 속성을 보존하고, 연결된 EvidenceAssertion·EvidenceFragment가 판정과 원문 근거를 표현한다.

### 3. 전체 클래스 계층 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN5 TR Ontology (Phase-5)                    │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-1] Tdoc, CR, LS, Meeting, Company, ... Spec ◄──┐        │
│  [Phase-2] Resolution, Conclusion, Table               │        │
│  [Phase-3] Section ◄────────────────────────────┐      │        │
│  [Phase-4] CRPack                               │      │        │
│  [Phase-5] TechnicalReport ⭐                  │      │        │
│              │                                  │      │        │
│              └──[hasTRImpact]──→ TRImpact ⭐  │      │        │
│                                       │         │      │        │
│                                       ├──[impactsSpec]──┘       │
│                                       └──[impactsSection]─┘     │
└─────────────────────────────────────────────────────────────────┘
```

### 4. 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

## Step 5: 속성(Slot) 정의

> Ontology 101 설계 절차
>
> 클래스 인스턴스의 속성과 다른 인스턴스와의 관계를 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. TechnicalReport 클래스 속성

### 1.1 Data Property

| Property | Type | Cardinality | Required | 데이터 소스 |
| --- | --- | --- | --- | --- |
| trNumber | String | 1 | ✅ | 파일명 (예: "38.903") |
| trVersion | String | 1 | ✅ | 표지의 버전 우선, 없으면 파일명 버전 코드로 보완 (예: "19.2.0") |
| trTitle | String | 1 | ✅ | TR 문서 제목 |
| trStatus | TRStatus | 1 | ✅ | Draft, Completed |
| scope | String | 0..1 | ❌ | "Scope" 절의 앞 10개 문단을 이어 최대 800자 |
| conclusions | String | 0..1 | ❌ | "Conclusion"·"Recommendation"으로 시작하는 절의 앞 10개 문단을 이어 최대 800자 |
| studyItemRpNumber | String | 0..1 | ❌ | RP-xxxxxx 패턴 |
| workItemRpNumber | String | 0..1 | ❌ | RP-xxxxxx 패턴 |

### 1.2 Object Property

| Property | Range | Cardinality | Inverse | 비고 |
| --- | --- | --- | --- | --- |
| hasTRImpact | TRImpact | 0..* | impactOfTR | TR이 가진 영향 관계 |
| referencesTR | TR | 0..* | referencedByTR | 참조하는 다른 TR |
| referencedByTR | TR | 0..* | referencesTR | 역참조 |
| relatedToWorkItem | WorkItem | 0..* | hasRelatedTR | TR-WI 연결 |
| targetRelease | Release | 0..1 | - | TR 타겟 릴리스 |

---

### 2. TRImpact 클래스 속성

### 2.1 Data Property

| Property | Type | Cardinality | Required | 데이터 소스 |
| --- | --- | --- | --- | --- |
| trImpactId | String | 1 | ✅ | Step 7 §6의 대상·절·CSV 행 기반 ID 규칙 |
| impactType | ImpactType | 1 | ✅ | tr_impact_mapping.csv |
| affectedSection | String | 0..1 | ❌ | (RAN5 빈값) |
| impactDescription | String | 0..1 | ❌ | impactDescription 컬럼 |

### 2.2 Object Property

| Property | Range | Cardinality | Inverse | 비고 |
| --- | --- | --- | --- | --- |
| impactOfTR | TR | 1 | hasTRImpact | 소스 TR (Functional) |
| impactsSpec | Spec | 0..1 | specImpactedBy | `source_verified`인 인과 주장에 결속된 TS |
| impactsSection | Section | 0..* | sectionImpactedBy | 검증된 인과 주장과 특정 판본의 근거가 결속된 Section |

---

### 3. 기존 클래스 역관계 추가

| Property | Domain | Range | Inverse |
| --- | --- | --- | --- |
| specImpactedBy | Spec | TRImpact | impactsSpec |
| sectionImpactedBy | Section | TRImpact | impactsSection |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem |

---

### 4. 전체 Object Property 목록 (Phase-5 신규)

| # | Property | Domain | Range | Inverse |
| --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TR | TRImpact | impactOfTR |
| 2 | impactOfTR | TRImpact | TR | hasTRImpact |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection |
| 7 | referencesTR | TR | TR | referencedByTR |
| 8 | referencedByTR | TR | TR | referencesTR |
| 9 | relatedToWorkItem | TR | WorkItem | hasRelatedTR |
| 10 | hasRelatedTR | WorkItem | TR | relatedToWorkItem |
| 11 | targetRelease | TR | Release | - |

### 5. 전체 Data Property 목록 (Phase-5 신규)

| # | Property | Domain | Type |
| --- | --- | --- | --- |
| 1 | trNumber | TR | String |
| 2 | trVersion | TR | String |
| 3 | trTitle | TR | String |
| 4 | trStatus | TR | TRStatus |
| 5 | scope | TR | String |
| 6 | conclusions | TR | String |
| 7 | studyItemRpNumber | TR | String |
| 8 | workItemRpNumber | TR | String |
| 9 | trImpactId | TRImpact | String |
| 10 | impactType | TRImpact | ImpactType |
| 11 | affectedSection | TRImpact | String |
| 12 | impactDescription | TRImpact | String |

---

## Step 6: 제약조건(Facet) 정의

> Ontology 101 설계 절차
>
> 속성의 값 범위와 개수 등 제약을 정의한다.
> — Noy & McGuinness, *Ontology Development 101*의 설계 절차 요약
>

---

### 1. TechnicalReport Facet

| Property | Type | Cardinality | Required | 제약 |
| --- | --- | --- | --- | --- |
| trNumber | String | 1 | ✅ | PK, 패턴: `38\.\d{3}` |
| trVersion | String | 1 | ✅ | 패턴: `\d+\.\d+\.\d+` |
| trTitle | String | 1 | ✅ | - |
| trStatus | TRStatus | 1 | ✅ | Enum: Draft, Completed |
| scope | String | 0..1 | ❌ | - |
| conclusions | String | 0..1 | ❌ | - |

### 2. TRImpact Facet

| Property | Type | Cardinality | Required | 제약 |
| --- | --- | --- | --- | --- |
| trImpactId | String | 1 | ✅ | PK |
| impactType | ImpactType | 1 | ✅ | Enum |
| affectedSection | String | 0..1 | ❌ | - |
| impactDescription | String | 0..1 | ❌ | - |

### 3. Functional/InverseFunctional 요약

| Property | Functional | InverseFunctional |
| --- | --- | --- |
| impactOfTR | ✅ | - |
| hasTRImpact | - | ✅ |
| targetRelease | ✅ | - |

### 4. Inverse Property 요약

| 정방향 | 역방향 |
| --- | --- |
| hasTRImpact | impactOfTR |
| impactsSpec | specImpactedBy |
| impactsSection | sectionImpactedBy |
| referencesTR | referencedByTR |
| relatedToWorkItem | hasRelatedTR |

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
| TR 문서 | Word (.docx) | [P5-V01] | TR 메타데이터 + scope/conclusions |
| tr_impact_mapping.csv | CSV | [P5-V02] 행 | TRImpact 인스턴스 |

### 2. TR 문서 목록

| TR | 파일명 | 버전 코드 | 비고 |
| --- | --- | --- | --- |
| 38.903 | 38903-j20.docx | j20 | Test tolerance 산출 |
| 38.905 | 38905-j30.docx | j30 | Test point derivation |
| 38.918 | 38918-i40.docx | i40 | Network Slicing study (NoChange) |

### 3. ID 생성 규칙

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `38\.\d{3}` | 38.903 |
| TRImpact | trImpactId | Step 7 §6의 대상·절·행 기반 규칙 | 38.903-38.521-1 |

### 4. trVersion 추출 규칙

파일명 버전 코드를 버전 문자열로 풀고, 실제 표지의 버전·Release가 추출되면 그 값을 우선한다:

- `j20` → 19.2.0 (j=19)
- `j30` → 19.3.0
- `i40` → 18.4.0 (i=18)

알파벳: a=10, b=11, ..., i=18, j=19, k=20

### 5. TR 문서 파싱 규칙

| 속성 | 추출 방법 |
| --- | --- |
| trTitle | 첫 페이지 문서 제목 |
| scope | Heading 1의 Scope 아래 앞 10개 문단을 이어 최대 800자 |
| conclusions | Heading 1의 Conclusion/Recommendation 계열 제목 아래 앞 10개 문단을 이어 최대 800자 |
| trStatus | 버전 major가 0이면 Draft, 그 외 Completed로 분류 |
| studyItemRpNumber | Scope 와 본문 문단의 RP-\d{6} 가운데 SID·Study Item 표지만 있는 단일 번호 문단(LS 문단 제외)의 번호. 후보가 정확히 하나일 때만 쓰고 workItemRpNumber 후보와 같으면 비운다 |
| workItemRpNumber | Scope 와 본문 문단의 RP-\d{6} 가운데 WID·Work Item 표지만 있는 단일 번호 문단(LS 문단 제외)의 번호. 후보가 정확히 하나일 때만 쓰고 studyItemRpNumber 후보와 같으면 비운다 |
| referencesTR | "References" 섹션에서 38\.\d{3} 패턴 추출 |

### 6. TRImpact 생성 규칙

`tr_impact_mapping.csv` 행마다 TRImpact 인스턴스 생성:

```
trNumber, impactType, impactsSpec, impactsSection, impactDescription
38.903, ExtendSection, 38.521-1, , "Test tolerance 산출 ..."
```

- 대상 Spec이 있는 행의 ID는 `{trNumber}-{impactsSpec}`이며, 절이 있으면 `-S{impactsSection}`을 덧붙인다
- 대상 Spec이 없는 행의 ID는 `{trNumber}-{impactType}-{i}`이다. `i`는 CSV 데이터 행의 0 기반 인덱스이며 중복 ID는 생성을 중단한다
- 생성기는 원래 CSV 행과 원문에서 추가로 발견한 주장을 함께 보존하고, `assess_impacts`와 `evidence_instance`로 각 주장에 근거 판정을 결속한다
- 원래 대상 후보는 `candidateImpactsSpec`·`candidateImpactsSection`으로 표현하고, `source_verified`인 인과 주장에 정본 `impactsSpec`·`impactsSection` 관계를 생성한다
- `NoChange`는 판정 범위와 근거를 가진 주장 기록으로 보존한다. Appendix A는 초기 CSV 9행 기반의 구축 결과이다

### 7. 예시 인스턴스

아래 JSON은 초기 설계의 속성 구조를 보여 주는 합성 예시이다. 현행 근거 상태·정본 관계·ID는 §6의 생성 규칙과 TR 원문 근거 계약을 적용한다.

### 7.1 TechnicalReport 예시 (38.903)

```json
{
  "@type": "TechnicalReport",
  "@id": "tdoc:tr/38.903",
  "trNumber": "38.903",
  "trVersion": "19.2.0",
  "trTitle": "Derivation of test tolerances and measurement uncertainty for User Equipment conformance test cases",
  "trStatus": "Completed",
  "scope": "...",
  "conclusions": "...",
  "hasTRImpact": [
    { "@id": "tdoc:trimpact/38.903-38.521-1" },
    { "@id": "tdoc:trimpact/38.903-38.521-2" },
    { "@id": "tdoc:trimpact/38.903-38.521-3" },
    { "@id": "tdoc:trimpact/38.903-38.522" },
    { "@id": "tdoc:trimpact/38.903-38.533" }
  ]
}
```

### 7.2 TRImpact 예시

아래 `impactDescription`은 필드 의미를 설명하는 합성 값이다.

```json
{
  "@type": "TRImpact",
  "@id": "tdoc:trimpact/38.903-38.521-1",
  "trImpactId": "38.903-38.521-1",
  "impactType": "ExtendSection",
  "impactDescription": "검토 결과에 따라 시험 조건과 허용 오차를 정하는 절을 확장한다.",
  "impactOfTR": { "@id": "tdoc:tr/38.903" },
  "impactsSpec": { "@id": "tdoc:spec/38.521-1" }
}
```

### 7.3 NoChange 예시 (38.918)

```json
{
  "@type": "TRImpact",
  "@id": "tdoc:trimpact/38.918-NoChange-8",
  "trImpactId": "38.918-NoChange-8",
  "impactType": "NoChange",
  "impactDescription": "연구 완료 시점의 직접 산출물 범위를 검토하는 NoChange 주장",
  "impactOfTR": { "@id": "tdoc:tr/38.918" }
}
```

### 8. 생성 순서

```
1. TR 문서 파싱 → TechnicalReport 인스턴스 ([P5-V01])
2. CSV와 원문 발견 주장 → 근거 판정을 결속한 TRImpact 인스턴스
3. hasTRImpact / impactOfTR 관계 ([P5-V04] / [P5-V05])
4. 검증된 인과 주장의 impactsSpec 관계와 원래 대상 후보 관계
5. referencesTR 관계 (TR References 섹션 분석)
6. relatedToWorkItem 관계는 설계 범위. 현재 로더는 RP 후보 속성을 저장하며 해당 관계 적재는 구현하지 않음
```

### 9. 검증 규칙

| 검증 항목 | 규칙 |
| --- | --- |
| TR 인스턴스 수 | Appendix A [P5-V01] 참조 |
| TRImpact 인스턴스 수 | Appendix A [P5-V02] 참조 |
| impactsSpec 관계 수 | `source_verified` 인과 주장 수와 대상 연결 결과를 대조. 초기 구축 측정은 Appendix A [P5-V03] 참조 |
| specImpactedBy 관계 수 (impactsSpec 역방향) | [P5-V06] |
| scope 속성 커버리지 | [P5-V07] (모든 TR 스코프 추출 100%) |
| referencesTR 관계 수 | [P5-V09] (RAN5 TR 간 상호 참조 유무) |
| TRStatus | 입력 버전에 대한 major 기반 분류 규칙과 대조 |
| CQ 검증 결과 | [P5-V11]은 당시 18 / 18 PASS 기록. 현행 입력·근거 상태로 CQ를 다시 검증 |

---

## Phase-5 온톨로지 설계 완료

| 항목 | 내용 |
| --- | --- |
| **신규 클래스** | TechnicalReport, TRImpact |

---

## Appendix A: 기준 수치

> 이 표는 초기 구축의 측정 기록이다. 현행 입력을 갱신할 때 파싱·적재·근거 판정·CQ 결과를 함께 검증하고 해당 실행의 수치를 별도로 기록한다.
>

> **구현 완료 후 실측치로 작성한다.** (구현 전 미측정으로만 채운 형식적인 표 작성 금지)
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport 인스턴스 수 | **3** | 38.903, 38.905, 38.918 |
| P5-V02 | TRImpact 인스턴스 수 | **9** | tr_impact_mapping.csv 9행 기반 |
| P5-V03 | impactsSpec 관계 수 | **8** | NoChange 1건 제외 |
| P5-V04 | hasTRImpact 관계 수 | **9** | TR → TRImpact |
| P5-V05 | impactOfTR 관계 수 | **9** | TRImpact → TR |
| P5-V06 | specImpactedBy 관계 수 | **8** | impactsSpec 역방향 |
| P5-V07 | scope 커버리지 | **3 / 3** (100%) | 모든 TR 스코프 추출 |
| P5-V08 | conclusions 커버리지 | **1 / 3** (33%) | 38.918만 보유 |
| P5-V09 | referencesTR 관계 수 | **0** | RAN5 TR 3개 간 상호 참조 없음 |
| P5-V10 | ImpactType 분포 | **ExtendSection=8, NoChange=1** | RAN5는 NewTS/NewSection 0건 |
| P5-V11 | CQ PASS 수 | **18 / 18** (100%) | CQ1×4 + CQ2×5 + CQ3×3 + CQ4×3 + CQ5×3 (설계 5그룹 → 검증 18항목) |

### A.2 구현 CQ 검증 결과

| 항목 | 설계 CQ (Spec) | 검증 CQ (구현) |
| --- | --- | --- |
| 개수 | CQ1~CQ5 (5그룹) | 18 항목 (P5-V11) |
| 당시 검증 결과 | - | 18 / 18 PASS |
| 결과 파일 | - | Phase-5 CQ Cypher 결과 |

---
