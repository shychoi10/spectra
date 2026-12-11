# phase-5: Ontology 101 기반 HW/SW 엔지니어 타겟으로 확장-3 (TR)

현행 7.0.0 생성·적재와 의미 검증은 [TR 원문 근거 계약](../../../../../build/standards/tr_source_evidence_contract.md)을 적용한다. 이 문서의 기존 설계·실행 수치는 이전 구축 기준으로 보존하며, 현재 `TRImpact`는 `NoChange`를 포함한 주장 기록이다. 정본 반영 관계는 `source_verified`인 인과 주장에 결속되고, 논의·권고는 별도 근거 관계로 표현한다. 현행 RAN2 입력은 원래 15개 주장과 원문 발견 1개를 보존하며, 검증된 두 범위와 저장 CQ 결과는 [README](../README.md)를 따른다.

상태 해석: trStatus는 해당 WG 파서의 버전·Release·Living 목록 규칙에서 얻은 TR 분류다. Completed는 연구 보고서 상태이며, TS 반영 여부는 IMPACTS_SPEC·TRImpact 및 연결 원문에서 별도로 확인한다. Release별 TR 역조회는 Cypher 역탐색으로 지원하며 이를 위해 역관계를 별도로 만들 필요는 없다. Scope/Conclusions는 앞 10개 문단을 이어 최대 800자로 추출한다. hasTRImpact는 NoChange를 포함해 0..*를 허용한다.

## Step 1: Domain과 Scope 결정

> Ontology 101 원칙
>
>
> 온톨로지가 다루는 범위와 사용 목적을 먼저 정한다.
>

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN2 Technical Report(TR) 문서의 구조와 TS(Technical Specification)와의 관계**

### 1.2 For what are we going to use the ontology?

**Phase-1~4 온톨로지를 확장**하여 다음을 지원:

- TR-TS 추적성 — TR 연구 결과가 어떤 TS에 반영되었는가
- TR 영향 유형 분석 — NewTS, NewSection, ExtendSection 별 분석
- TR 내용 검색 — Scope, Conclusions 검색
- Phase 1-4 연계 — Work Item, Company와 TR 연결

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| **표준화 엔지니어** | TR 연구 결과 참조, TS 반영 추적 |
| **HW/SW 엔지니어** | 특정 기술의 연구 배경 이해 |
| **전략/기획** | 기술 트렌드 분석, 미래 TS 변경 예측 |
| **IP/특허** | 기술 기여 증거 (TR Conclusions) |

### 1.4 데이터 소스

| Phase | 데이터 소스 | 상태 |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ 구축 완료 |
| Phase-2 | Final Report (Word) | ✅ 구축 완료 |
| Phase-3 | TS 문서 14개 (Word) | ✅ 구축 완료 |
| Phase-4 | CR 문서 본문 (Word) | ✅ 구축 완료 |
| **Phase-5** | **TR 문서 [P5-V01]개 (Word, 전부 .docx)** | 🔶 신규 |

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~4 온톨로지의 확장이다.
>
> - Phase-1~4의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-5는 TR 문서 정보를 추가하고 기존 TS/CR 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

### 1.6 RAN2 데이터 특성

| 항목 | RAN2 | 근거 |
| --- | --- | --- |
| TR 수 | [P5-V01] | Appendix A |
| 파일 형식 | **전부 .docx** (변환 불필요) | 사전 스캔 |
| Conclusions 섹션 | 대부분 존재, 일부 TR에서 누락 | 파서 fallback 설계 근거 |
| Impact 섹션 | 일부 TR에만 존재 | 파서 조건부 추출 근거 |
| TR 간 상호참조 | 코퍼스 안 인용 0건 (CQ5 0건 정상) | References 절 실측 |
| 버전 추출 | 일부 TR만 텍스트 내 명시, 나머지는 파일명 코드 | 파일명 코드 파싱 로직 필요 |
| Release 범위 | **Rel-14~19** | 사전 스캔 |
| ImpactType Enum | NewTS / NewSection / ExtendSection / NoChange | §3.2 정의 |

> **핵심 포인트: 코퍼스 안 TR 간 참조는 0건.** RAN2 TR 8개의 References 절(8/8 탐지)이 인용한 TR 중 이 코퍼스에 있는 것은 0건이다(`01_parse_tr_docs.py` 의 `extract_tr_references` 실측). 그래서 CQ5 (TR 간 참조관계) 결과는 0건이 정상이다.

---

### 2. Scope 정의

### 2.1 포함 (In Scope)

| 구분 | 포함 대상 | Phase 1-4 대비 |
| --- | --- | --- |
| **TR 메타데이터** | TR 번호, 버전, 릴리스, 상태 | **신규** |
| **TR 핵심 섹션** | Scope 요약, Conclusions 요약 | **신규** |
| **TR-TS 영향 관계** | ImpactType, 대상 TS/Section | **신규** |
| **TR 간 참조** | TR이 참조하는 다른 TR | **신규** (실측은 Appendix A) |
| **Work Item 연결** | TR ↔ WorkItem | **확장** |

### 2.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| TR 본문 전체 텍스트 | Vector DB 영역 |
| Evaluation methodology 상세 | Vector DB 영역 |
| Performance 테이블/수치 | Vector DB 영역 |
| Annex 상세 내용 | Vector DB 영역 |

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR 메타데이터 (번호, 버전, 릴리스, 상태) | TR 본문 전체 텍스트 |
| TR Scope/Conclusions 요약 (1-10문장) | Evaluation/Performance 상세 |
| TR-TS 영향 관계 | Simulation 결과 수치 |
| TR 간 참조 관계 | Annex 상세 내용 |

**연결 키**: `trNumber` (예: `38.825`), `specNumber` (예: `38.331`)

**Graph DB 저장 근거:**

- Scope/Conclusions는 1-10문장의 짧은 요약 메타데이터
- CQ 답변에 직접 노출되는 속성 (Text-to-Cypher 조회 대상)
- Phase-4 summaryOfChange와 동일한 성격

---

### 3. 용어 정의

| 용어 | 정의 | 온톨로지 | 예시 |
| --- | --- | --- | --- |
| **TR** | Technical Report (연구 보고서) | TechnicalReport (Phase-5) | 38.825 |
| **TS** | Technical Specification (기술 사양) | Spec (Phase-1) | 38.331 |
| **ImpactType** | TR이 TS에 미친 영향 유형 | Enum (Phase-5) | NewTS, ExtendSection 등 |
| **TRStatus** | TR의 현재 상태 | Enum (Phase-5) | Draft, Completed, Living |

### 3.1 용어 구분

| 헷갈리는 것 | 구분 |
| --- | --- |
| TR vs TS | TR은 연구 보고서(Informative), TS는 기술 사양(Normative) |
| Spec vs TS | 같음. Spec은 Phase-1 클래스명, TS는 3GPP 공식 용어 |
| TR vs Tdoc | 다름. TR은 문서 유형, Tdoc은 회의 기고문 |

### 3.2 ImpactType 정의

| ImpactType | 설명 | 초기 설계의 RAN2 예시 |
| --- | --- | --- |
| **NewTS** | 완전히 새로운 TS 생성 | 38.804 → 38.300, 38.331, 38.321, 38.306 |
| **NewSection** | 기존 TS에 새 섹션 추가 | (RAN2 데이터에 해당 없음) |
| **ExtendSection** | 기존 TS 섹션 확장 | 38.744 → 38.331 (AI/ML Mobility) |
| **NoChange** | TS 변경 없음 (참조용/연구만) | 38.832 (RAN Slicing) |

### 3.3 TRStatus 정의

| TRStatus | 설명 | RAN2 예시 |
| --- | --- | --- |
| **Draft** | 연구 진행 중 | (RAN2 데이터에 해당 없음) |
| **Completed** | 연구 보고서 완료 분류. TS 반영은 연결 근거로 별도 확인 | 38.825 (IIoT), 38.836 (Sidelink Relay) |
| **Living** | 지속 업데이트 (평가용) | 초기 설계 예시는 ‘해당 없음’이었으며, 현행 분류는 [README의 TR 목록](../README.md#tr-목록) 참조 |

---

### 4. Competency Questions

### CQ1: TR 연구현황분석

| # | Question |
| --- | --- |
| 1-1 | 특정 릴리스에서 완료된 TR 목록은? |
| 1-2 | 특정 TR의 Scope(연구 범위)는? |
| 1-3 | 특정 TR의 Conclusions(연구 결론)은? |
| 1-4 | 현재 진행 중(Draft)인 TR 목록은? |

### CQ2: TS 반영영향추적 ⭐ 핵심

| # | Question |
| --- | --- |
| 2-1 | 특정 TR이 영향 준 TS 목록은? |
| 2-2 | 특정 TR의 ImpactType은? |
| 2-3 | 새로운 TS를 만든 TR 목록은? (ImpactType = NewTS) |
| 2-4 | 기존 TS 섹션을 확장한 TR 목록은? (ImpactType = ExtendSection) |
| 2-5 | 특정 TS에 영향 준 TR 목록은? (역방향) |

### CQ3: 기술별 영향범위

| # | Question |
| --- | --- |
| 3-1 | IIoT 연구 TR 38.825가 어떤 TS에 영향을 미쳤는가? |
| 3-2 | Sidelink Relay 연구 TR 38.836이 TS 38.300과 38.321에 미친 영향은? |
| 3-3 | IAB 연구 TR 38.874가 TS 38.300에 미친 영향과 상세 내용은? |

### CQ4: 릴리스별 연구영향

| # | Question |
| --- | --- |
| 4-1 | Rel-17을 타겟으로 하는 TR 연구 목록과 각 연구가 TS에 미친 영향 유형은? |
| 4-2 | AI/ML Mobility 연구 TR 38.744의 현재 진행 상태와 연구 범위는? |
| 4-3 | XR Enhancement 연구 TR 38.835의 연구 결론과 TS 반영 현황은? |

### CQ5: TR 간 참조관계

| # | Question |
| --- | --- |
| 5-1 | 특정 TR이 참조하는 다른 TR 목록은? |
| 5-2 | 특정 TR을 참조하는 다른 TR 목록은? (역참조) |
| 5-3 | 가장 많이 참조되는 TR Top N은? |

> RAN2 TR 8개의 References 절(8/8 탐지)이 인용한 TR 중 이 코퍼스에 있는 것은 0건이다(`01_parse_tr_docs.py` 의 `extract_tr_references` 실측). 그래서 CQ5는 0건 결과가 정상이며, 데이터셋이 `allow_zero` 와 `absent_by_design: relationship:REFERENCES_TR` 로 이를 선언한다.

---

### 5. CQ 결과 규칙

### 5.1 정렬 기준 (Default Sort Order)

| CQ 그룹 | Primary Sort | Secondary Sort |
| --- | --- | --- |
| CQ1. TR 연구현황분석 | Release DESC | TR 번호 ASC |
| CQ2. TS 반영영향추적 | ImpactType ASC | TR 번호 ASC |
| CQ3. 기술별 영향범위 | TR 번호 ASC | Section 번호 ASC |
| CQ4. 릴리스별 연구영향 | Release DESC | TR 번호 ASC |
| CQ5. TR 간 참조관계 | 참조 횟수 DESC | TR 번호 ASC |

### 5.2 결과 개수 (Default Limit)

| CQ 유형 | 기본값 |
| --- | --- |
| 단일 조회 | 1 |
| 목록 조회 | 10 |
| Top N 조회 | 10 |

---

### 6. 제약사항

| 항목 | 제약 | 비고 |
| --- | --- | --- |
| **TR-TS 영향 관계** | 입력 = legacy hand-curated CSV stopgap ([P5-V02]건; SPECTRA-native = grounded LLM, TSG_RAN) | `tr_impact_mapping.csv` |
| **TR 간 참조 관계** | References 절 실측 0건 | 코퍼스 안 TR 을 인용한 RAN2 TR 없음 |
| **TR 범위** | RAN2 관련 TR [P5-V01]개 (38.7xx, 38.8xx) | |
| **TR 버전** | 단일 버전 (최신) | 버전 히스토리 미지원 |
| **버전 추출** | 일부만 텍스트, 나머지 파일명 코드 | 파일명 코드 파싱 로직 필요 |

---

### 7. CQ 요약

| CQ 그룹 | 핵심 가치 |
| --- | --- |
| CQ1. TR 연구현황분석 | TR 메타데이터 |
| CQ2. TS 반영영향추적 | **핵심: 연구→사양 추적** |
| CQ3. 기술별 영향범위 | 특정 기술 TR의 TS 영향 종합 |
| CQ4. 릴리스별 연구영향 | 릴리스·기술 단위 연구 현황 |
| CQ5. TR 간 참조관계 | TR 참조 네트워크 (RAN2: 0건 예상) |

---

## Step 2: 기존 온톨로지 재사용 검토

> Ontology 101 원칙
>
>
> 기존 온톨로지를 먼저 검토하고 새 영역에 맞는 부분을 재사용한다.
>

---

### 1. 재사용 검토 대상

### 1.1 내부 온톨로지 (Phase 1-4)

| Phase | 핵심 클래스 | Phase-5 연결 가능성 |
| --- | --- | --- |
| **Phase-1** | Spec, Release, WorkItem | ✅ Spec과 연결 (TR→TS), Release 재사용 |
| **Phase-2** | Resolution, Table | △ 간접 연결 (TR→TS→CR→Resolution) |
| **Phase-3** | Section, TSTable, TSFigure | ✅ Section과 연결 (TR→Section) |
| **Phase-4** | CRPack, CR 확장 | △ 간접 연결 (TR→TS→CR) |

### 1.2 외부 온톨로지

| 온톨로지 | 검토 결과 |
| --- | --- |
| Dublin Core | △ 일부 참고 (title, identifier, references) |
| BIBO | △ 일부 참고 (report, status) |
| FOAF / SKOS | ✗ Phase-5 범위 아님 |

---

### 2. 핵심 검토: Spec vs TechnicalReport

### 2.1 Phase-1 Spec 클래스 현황

```
Spec (Phase-1 정의)
├── specNumber: String (예: "38.331")
└── specVersion: String (선택)
```

**Phase-1 Spec 특징:**

- CR의 `modifies` 대상 (CR이 수정하는 TS)
- **specType 속성 없음** (TS/TR 구분 없음)

### 2.2 TR 전용 속성 분석

| 속성 | TR 필요 | TS 필요 | 설명 |
| --- | --- | --- | --- |
| scope | ✅ | ❌ | 연구 범위 요약 |
| conclusions | ✅ | ❌ | 연구 결론 요약 |
| trStatus | ✅ | ❌ | Draft, Completed, Living |
| impactType | ✅ | ❌ | NewTS, ExtendSection 등 |

### 2.3 결정 옵션 비교

| 옵션 | 설명 | 장점 | 단점 |
| --- | --- | --- | --- |
| **A. Spec 하위 클래스** | TechnicalReport rdfs:subClassOf Spec | 기존 Spec 쿼리 호환 | TR 전용 속성(scope, conclusions) 오염 |
| **B. Spec + specType** | Spec에 specType 속성 추가 | 단일 클래스 유지 | 모든 기존 쿼리에 WHERE 추가 필요 |
| **C. 별도 클래스** | TechnicalReport 독립 클래스 | 깔끔한 분리, TR 전용 제약 가능 | 클래스 수 증가 |

| 기준 | TR | TS | 다른가? |
| --- | --- | --- | --- |
| 추가 속성 | scope, conclusions, trStatus | (없음) | ✅ 다름 |
| 다른 제약 | Draft/Completed/Living | 버전 기반 | ✅ 다름 |
| 다른 관계 | IMPACTS→TS, REFERENCES→TR | (CR로부터 수정됨) | ✅ 다름 |

### 2.4 Ontology 101 원칙 적용

> 제약, 속성, 관계가 다른 개체는 별도 클래스로 표현한다.

TR은 3가지 기준 모두 TS와 다르므로 Ontology 101 원칙에 따라 **별도 클래스**가 적합.

### 2.5 specType 추가 여부

**결정: specType 추가하지 않음.**

- Phase-1 Spec 클래스에 specType을 추가하면, 기존 Phase-1~4의 모든 CQ에 `WHERE s.specType = 'TS'` 조건이 필요해짐
- TR과 TS는 모두 수십 건 이하 규모로 하위 클래스 계층의 이점이 없음
- **옵션 C (별도 클래스)** 선택: TechnicalReport 신규 클래스 생성

---

### 3. Phase 1-4 재사용 분석

### 3.1 Spec 클래스 (Phase-1)

- Phase-1 Spec 클래스는 **TS 역할 유지**
- TR→TS 영향 관계는 `TRImpact --impactsSpec--> Spec`

### 3.2 WorkItem 클래스 (Phase-1)

- TR은 Study Item(SI) 또는 Work Item(WI)과 연결됨
- **결정: 기존 WorkItem 클래스 재사용, TR→WorkItem 관계 추가**

### 3.3 Section 클래스 (Phase-3)

- TR이 특정 TS Section에 영향을 줌
- **결정: 기존 Section 클래스 재사용, TRImpact에서 Section 참조 가능**

---

### 4. 재사용 vs 신규 생성 결정

| 요소 | 결정 | 근거 |
| --- | --- | --- |
| **TechnicalReport** | 🆕 신규 | TR 전용 속성 필요 |
| **TRImpact** | 🆕 신규 | TR→TS 영향 관계 Reification |
| **TRStatus** | 🆕 신규 Enum | Draft, Completed, Living |
| **ImpactType** | 🆕 신규 Enum | NewTS, NewSection, ExtendSection, NoChange |
| **Spec** | ♻️ 재사용 | Phase-1 |
| **Section** | ♻️ 재사용 | Phase-3 |
| **WorkItem** | ♻️ 재사용 | Phase-1 |
| **Release** | ♻️ 재사용 | Phase-1 |

---

### 5. 클래스 간 관계 설계 (초안)

```
[TechnicalReport] --hasTRImpact--> [TRImpact] --impactsSpec--> [Spec]
                  --referencesTR--> [TechnicalReport]
                  --relatedToWorkItem--> [WorkItem]
                  --targetRelease--> [Release]

[TRImpact] --impactsSection--> [Section] (선택)
```

### 5.1 IMPACTS 관계 Reification 근거

TR→TS 영향 관계를 단순 Object Property(`impactsSpec`)가 아닌 **TRImpact 클래스로 Reification**한 이유:

| 이유 | 설명 |
| --- | --- |
| **속성 부여 필요** | 영향 관계 자체에 impactType, impactDescription 등의 속성이 있음 |
| **N:M 관계** | 1개 TR이 여러 TS에 영향, 각 영향마다 impactType이 다를 수 있음 |
| **Section 연결** | 영향 관계에서 Section까지 선택적으로 연결 (단순 OP로는 불가) |
| **CQ 답변 편의** | "38.825가 어떤 TS에 어떤 유형으로 영향을 미쳤는가" → TRImpact 노드 경유 |

> Reification 없이 TR→TS 직접 관계만 쓰면, impactType을 어디에 넣을지 모호해짐. 따라서 TRImpact 중간 노드를 유지한다.

---

### 6. 요약

| 구분 | 항목 | 출처 |
| --- | --- | --- |
| **재사용** | Spec, Section, WorkItem, Release | Phase 1-3 |
| **신규** | TechnicalReport, TRImpact, TRStatus, ImpactType | Phase 5 |

---

## Step 3: 중요 용어 나열

> Ontology 101 원칙
>
>
> 사용자에게 설명해야 하는 용어를 먼저 정리한다.
>

---

### 1. Step 3 목적

Phase-5 온톨로지에서 사용할 **모든 용어를 나열**하고, 각 용어가 클래스/속성/Enum 중 어디에 해당하는지 분류한다.

---

### 2. 용어 나열

### 2.1 클래스 후보

| 용어 | 데이터 소스 | 채울 수 있나? | 비고 |
| --- | --- | --- | --- |
| **TechnicalReport** | TR 문서 전체 | ✅ | Phase-5 신규 |
| **TRImpact** | CSV 분석 결과 | ✅ | Phase-5 신규 (Reification) |

### 2.2 TechnicalReport Data Property 후보

| 용어 | 타입 | 필수 | 비고 |
| --- | --- | --- | --- |
| trNumber | String | ✅ | 예: "38.825" |
| trVersion | String | ✅ | 예: "16.0.0" |
| trTitle | String | ✅ | 예: "Example study report" |
| trStatus | TRStatus | ✅ | Draft, Completed, Living |
| scope | String | ❌ | Scope 섹션 요약 |
| conclusions | String | ❌ | Conclusions 섹션 요약 (일부 TR에는 없음) |
| studyItemRpNumber | String | ❌ | RP-xxxxxx 패턴 |
| workItemRpNumber | String | ❌ | RP-xxxxxx 패턴 |

### 2.3 TRImpact Data Property 후보

| 용어 | 타입 | 필수 | 비고 |
| --- | --- | --- | --- |
| trImpactId | String | ✅ | TRImpact 고유 식별자 |
| impactType | ImpactType | ✅ | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | ❌ | 영향받은 섹션 번호 텍스트 |
| impactDescription | String | ❌ | 영향 설명 |

### 2.4 Object Property 후보

**TechnicalReport 관련:**

| 용어 | Domain | Range | Inverse |
| --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR |
| referencesTR | TR | TR | referencedByTR |
| referencedByTR | TR | TR | referencesTR |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR |
| targetRelease | TR | Release | — |

**TRImpact 관련:**

| 용어 | Domain | Range | Inverse |
| --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact |
| impactsSpec | TRImpact | Spec | specImpactedBy |
| specImpactedBy | Spec | TRImpact | impactsSpec |
| impactsSection | TRImpact | Section | sectionImpactedBy |
| sectionImpactedBy | Section | TRImpact | impactsSection |

**WorkItem 역관계:**

| 용어 | Domain | Range | Inverse |
| --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem |

### 2.5 Enum 후보

**TRStatus:** Draft, Completed, Living

**ImpactType:** NewTS, NewSection, ExtendSection, NoChange

### 2.6 기존 연결 관련 (Phase-1~4 재사용)

| 용어 | 출처 | Phase-5 용도 |
| --- | --- | --- |
| Spec | Phase-1 | impactsSpec 대상 (TS) |
| Section | Phase-3 | impactsSection 대상 |
| WorkItem | Phase-1 | relatedToWorkItem 대상 |
| Release | Phase-1 | targetRelease 대상 |

---

### 3. CQ별 필요 용어 매핑

| CQ | 필요 용어 |
| --- | --- |
| 1-1 | TechnicalReport, targetRelease, trStatus |
| 1-2 | TechnicalReport, trNumber, scope |
| 1-3 | TechnicalReport, trNumber, conclusions |
| 1-4 | TechnicalReport, trStatus |
| 2-1 | TR, hasTRImpact, TRImpact, impactsSpec, Spec |
| 2-2 | TR, hasTRImpact, TRImpact, impactType |
| 2-3 | TR, hasTRImpact, TRImpact, impactType (=NewTS) |
| 2-4 | TR, hasTRImpact, TRImpact, impactType (=ExtendSection) |
| 2-5 | Spec, specImpactedBy, TRImpact, impactOfTR, TR |
| 3-1~3-3 | TR, hasTRImpact, TRImpact, impactsSpec, impactsSection, impactDescription |
| 4-1~4-3 | TR, targetRelease, trStatus, scope, conclusions, hasTRImpact |
| 5-1~5-3 | TR, referencesTR, referencedByTR |

---

### 4. 요약

### 4.1 용어 목록

| 구분 | 내용 |
| --- | --- |
| 클래스 후보 (신규) | TechnicalReport, TRImpact |
| Data Property 후보 | §2.2, §2.3 목록 참조 |
| Object Property 후보 | §2.4 목록 참조 |
| Enum 후보 | TRStatus, ImpactType (§2.5 참조) |
| 재사용 클래스 | Spec, Section, WorkItem, Release |

### 4.2 신규 vs 재사용 구분

| 구분 | 용어 |
| --- | --- |
| **Phase-5 신규** | TechnicalReport, TRImpact, trNumber~workItemRpNumber, trImpactId~impactDescription, hasTRImpact~sectionImpactedBy, TRStatus, ImpactType |
| **Phase-1~4 재사용** | Spec, Section, WorkItem, Release, targetRelease |

### 4.3 Inverse Property 정리

| 정방향 | 역방향 | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

### 4.4 검증

| 검증 항목 | 결과 |
| --- | --- |
| 모든 CQ가 나열된 용어로 답변 가능? | ✅ |
| 역관계가 필요한 CQ에 역관계 존재? | ✅ |
| TR 문서에서 추출 가능? | ✅ (일부 CSV 수동) |
| Step 1 Scope 내? | ✅ |
| Step 2 결정과 일관성? | ✅ |

---

## Step 4: 클래스와 계층 구조 정의

> Ontology 101 원칙
>
>
> 클래스를 정의하고 계층 구조를 정한다.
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

### 2.1 클래스 후보 판단

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 |
| --- | --- | --- | --- |
| **TechnicalReport** | ✅ ([P5-V01]개) | ✅ | ✅ 클래스 |
| **TRImpact** | ✅ ([P5-V02]건) | ✅ | ✅ 클래스 (Reification) |

### 2.2 속성 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| trNumber, trVersion, trTitle, trStatus | ❌ | Step 5 Data Property |
| scope, conclusions | ❌ | Step 5 Data Property |
| studyItemRpNumber, workItemRpNumber | ❌ | Step 5 Data Property |
| impactType, affectedSection, impactDescription | ❌ | Step 5 Data Property |

### 2.3 관계 관련 용어

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| hasTRImpact, impactOfTR | ❌ | Step 5 Object Property |
| impactsSpec, specImpactedBy | ❌ | Step 5 Object Property |
| impactsSection, sectionImpactedBy | ❌ | Step 5 Object Property |
| referencesTR, referencedByTR | ❌ | Step 5 Object Property |
| relatedToWorkItem, hasRelatedTR | ❌ | Step 5 Object Property |
| targetRelease | ❌ | Step 5 Object Property |

### 2.4 Enum 후보 판단

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| TRStatus | ❌ | Step 6 Enum 정의 |
| ImpactType | ❌ | Step 6 Enum 정의 |

---

### 3. Phase-5 신규 클래스

### 3.1 TechnicalReport 클래스

| 항목 | 내용 |
| --- | --- |
| **정의** | 3GPP RAN2 Technical Report (연구 보고서) |
| **상위 클래스** | 없음 (독립) |
| **하위 클래스** | 없음 |
| **인스턴스 수** | [P5-V01]개 |
| **식별자** | trNumber (예: "38.825") |

### 3.2 TRImpact 클래스

| 항목 | 내용 |
| --- | --- |
| **정의** | TR이 TS/Section에 미치는 영향 관계 (Reification) |
| **상위 클래스** | 없음 (독립) |
| **하위 클래스** | 없음 |
| **인스턴스 수** | [P5-V02]개 (NoChange 제외) |
| **식별자** | trImpactId (복합키) |

---

### 4. 계층 구조 검토

### 4.1 TechnicalReport 하위 클래스 필요성

| 후보 | 추가 속성? | 다른 관계? | 하위 클래스? |
| --- | --- | --- | --- |
| StudyItem TR | ❌ | ❌ | ❌ 불필요 |
| Channel Model TR | ❌ | ❌ | ❌ 불필요 |

**결론:** TechnicalReport 하위 클래스 불필요. `trStatus`와 `impactType`으로 구분.

### 4.2 TRImpact 하위 클래스 필요성

| 후보 | 추가 속성? | 다른 관계? | 하위 클래스? |
| --- | --- | --- | --- |
| NewTSImpact | ❌ | ❌ | ❌ 불필요 |
| ExtendSectionImpact | ❌ | ❌ | ❌ 불필요 |

**결론:** TRImpact 하위 클래스 불필요. `impactType` Enum으로 구분.

### 4.3 TechnicalReport vs Spec 관계 재확인

TechnicalReport는 Spec의 하위 클래스가 **아님** (별도 독립 클래스). Step 2에서 결정.

---

### 5. 클래스 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN2 TR Ontology (Phase-5)                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [Phase-5 신규]                                                 │
│                                                                 │
│  TechnicalReport ⭐                                            │
│  ├── hasTRImpact ──▶ TRImpact ⭐                              │
│  ├── referencesTR ──▶ TechnicalReport (자기참조, RAN2: 0건)    │
│  ├── relatedToWorkItem ──▶ WorkItem (Phase-1)                  │
│  └── targetRelease ──▶ Release (Phase-1)                       │
│                                                                 │
│  TRImpact ⭐                                                   │
│  ├── impactsSpec ──▶ Spec (Phase-1)                            │
│  └── impactsSection ──▶ Section (Phase-3, 선택)                │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

### 6. 클래스 요약

### 6.1 Phase-5 신규 클래스

| 클래스 | 상속 | 인스턴스 수 | 설명 |
| --- | --- | --- | --- |
| **TechnicalReport** | 없음 | [P5-V01]개 | 3GPP TR 문서 |
| **TRImpact** | 없음 | [P5-V02]개 | TR→TS 영향 관계 (Reification) |

### 6.2 클래스로 정의하지 않은 용어

| 용어 | 이유 | 처리 |
| --- | --- | --- |
| trNumber~workItemRpNumber | 속성값 | Step 5 Data Property |
| TRStatus, ImpactType | Enum 값 | Step 6 Enum |
| hasTRImpact~targetRelease | 관계 | Step 5 Object Property |

### 6.3 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

## Step 5: 속성(Slot) 정의

> Ontology 101 원칙
>
>
> 각 클래스에서 사용할 속성을 정의한다.
>

---

### 1. 속성의 종류

| 종류 | 설명 | 예시 |
| --- | --- | --- |
| **Data Property** | 객체의 속성값 | trNumber, impactType |
| **Object Property** | 다른 객체와의 관계 | hasTRImpact, impactsSpec |
| **Inverse Property** | 역방향 관계 | hasTRImpact ↔ impactOfTR |

---

### 2. TechnicalReport 클래스 속성

### 2.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| trNumber | String | TR 번호 | 폴더명 (예: "38.825") |
| trVersion | String | TR 버전 | 문서 텍스트 또는 파일명 코드 |
| trTitle | String | TR 제목 | 문서 표지 |
| trStatus | TRStatus | TR 상태 | 파서의 버전·Living TR 규칙 (Step 7 §6.1) |
| scope | String | Scope 요약 | Heading 1 "Scope" 이후 텍스트 |
| conclusions | String | Conclusions 요약 | Heading 1 "Conclusions" 이후 텍스트 |
| studyItemRpNumber | String | Study Item RP 번호 | 문단 표지(SID·Study Item)로 정한 RP-\d{6} (§6.1) |
| workItemRpNumber | String | Work Item RP 번호 | 문단 표지(WID·Work Item)로 정한 RP-\d{6} (§6.1) |

### 2.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasTRImpact | TRImpact | impactOfTR | TR이 가진 영향 관계 |
| referencesTR | TechnicalReport | referencedByTR | 참조하는 다른 TR |
| referencedByTR | TechnicalReport | referencesTR | 참조받는 TR (역관계) |
| relatedToWorkItem | WorkItem | hasRelatedTR | TR과 연결된 WI |
| targetRelease | Release | — | TR의 타겟 Release |

---

### 3. TRImpact 클래스 속성

### 3.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| trImpactId | String | TRImpact 고유 ID | 생성: {trNumber}-{specNumber} |
| impactType | ImpactType | 영향 유형 | CSV: NewTS, ExtendSection 등 |
| affectedSection | String | 영향 섹션 번호 | CSV (선택) |
| impactDescription | String | 영향 설명 | CSV |

### 3.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| impactOfTR | TechnicalReport | hasTRImpact | 소스 TR (역관계) |
| impactsSpec | Spec | specImpactedBy | 영향받는 TS |
| impactsSection | Section | sectionImpactedBy | 영향받는 Section (선택) |

---

### 4. 재사용 클래스 역관계 추가

### 4.1 Spec (Phase-1) — 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| specImpactedBy | TRImpact | impactsSpec | TS가 받은 영향 |

### 4.2 Section (Phase-3) — 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| sectionImpactedBy | TRImpact | impactsSection | Section이 받은 영향 |

### 4.3 WorkItem (Phase-1) — 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasRelatedTR | TechnicalReport | relatedToWorkItem | WI와 연결된 TR |

---

### 5. 전체 Data Property 목록 (Phase-5)

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | trNumber | TR | String | TR 번호 |
| 2 | trVersion | TR | String | TR 버전 |
| 3 | trTitle | TR | String | TR 제목 |
| 4 | trStatus | TR | TRStatus | TR 상태 |
| 5 | scope | TR | String | Scope 요약 |
| 6 | conclusions | TR | String | Conclusions 요약 |
| 7 | studyItemRpNumber | TR | String | SI RP 번호 |
| 8 | workItemRpNumber | TR | String | WI RP 번호 |
| 9 | trImpactId | TRImpact | String | Impact ID |
| 10 | impactType | TRImpact | ImpactType | 영향 유형 |
| 11 | affectedSection | TRImpact | String | 영향 섹션 |
| 12 | impactDescription | TRImpact | String | 영향 설명 |

> 신규 Data Property 구성은 위 목록 참조.

---

### 6. 전체 Object Property 목록 (Phase-5)

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TR | TRImpact | impactOfTR | TR→TRImpact |
| 2 | impactOfTR | TRImpact | TR | hasTRImpact | TRImpact→TR (역) |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy | TRImpact→Spec |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec | Spec→TRImpact (역) |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy | TRImpact→Section |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection | Section→TRImpact (역) |
| 7 | referencesTR | TR | TR | referencedByTR | TR→TR 참조 |
| 8 | referencedByTR | TR | TR | referencesTR | TR→TR 역참조 |
| 9 | relatedToWorkItem | TR | WorkItem | hasRelatedTR | TR→WI |
| 10 | hasRelatedTR | WorkItem | TR | relatedToWorkItem | WI→TR (역) |
| 11 | targetRelease | TR | Release | — | TR→Release |

> 신규 Object Property 구성은 위 목록 참조 (targetRelease는 Phase-1 도메인 확장).

---

### 7. Inverse Property 정리

| 정방향 | 역방향 | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

---

### 8. 클래스별 속성 요약

| 클래스 | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus, scope, conclusions, studyItemRpNumber, workItemRpNumber | hasTRImpact, referencesTR, referencedByTR, relatedToWorkItem, targetRelease |
| TRImpact | trImpactId, impactType, affectedSection, impactDescription | impactOfTR, impactsSpec, impactsSection |
| Spec (역관계 추가) | — | specImpactedBy |
| Section (역관계 추가) | — | sectionImpactedBy |
| WorkItem (역관계 추가) | — | hasRelatedTR |

---

### 9. CQ 답변 가능성 검증

| CQ | 필요 속성 | 정의 여부 |
| --- | --- | --- |
| CQ1-1~1-4 | trNumber, trStatus, scope, conclusions, targetRelease | ✅ |
| CQ2-1~2-5 | hasTRImpact, impactsSpec, impactType, specImpactedBy | ✅ |
| CQ3-1~3-3 | hasTRImpact, impactsSpec, impactsSection, impactDescription | ✅ |
| CQ4-1~4-3 | targetRelease, trStatus, scope, conclusions, hasTRImpact | ✅ |
| CQ5-1~5-3 | referencesTR, referencedByTR | ✅ |

**§4 전체 CQ 답변 가능** ✅

---

## Step 6: 제약조건(Facet) 정의 — 초기 설계

> Ontology 101 원칙
>
>
> 각 속성의 제약을 정의한다.
>

---

### 1. Step 6 목적

Step 5에서 정의한 속성(Property)에 **제약조건(Facet)**을 부여하여 데이터 정합성을 보장한다.

---

### 2. Facet 종류

| Facet | 설명 | 표기법 |
| --- | --- | --- |
| **Cardinality** | 속성 값의 개수 제한 | 1, 0..1, 1..*, 0..* |
| **Required** | 필수 여부 | ✅ / ❌ |
| **Functional** | 최대 1개 값 (함수적) | FP ✅ / ❌ |
| **InverseFunctional** | 역방향 최대 1개 값 | IFP ✅ / ❌ |
| **Inverse** | 역관계 존재 | 역관계명 |
| **Pattern** | 값 형식 (정규식) | 정규식 |
| **Enum** | 허용 값 목록 | 열거 |

### 2.1 Cardinality 표기법

| 표기 | 의미 | 예시 |
| --- | --- | --- |
| 1 | 정확히 1개 (필수, 단일) | trNumber |
| 0..1 | 0 또는 1개 (선택, 단일) | conclusions |
| 1..* | 1개 이상 (필수, 복수) | 초기 비교 예시: hasTRImpact. 실제 제약은 §5 참조 |
| 0..* | 0개 이상 (선택, 복수) | referencesTR |

---

### 3. Enum 정의

### 3.1 TRStatus Enum

| 값 | 설명 | RAN2 해당 TR |
| --- | --- | --- |
| **Draft** | 연구 진행 중 | (해당 없음) |
| **Completed** | 연구 보고서 완료 분류. TS 반영은 연결 근거로 별도 확인 | 38.804, 38.822, 38.825, 38.832, 38.835, 38.836, 38.874 |
| **Living** | 지속 업데이트 | 38.744 (AI/ML Mobility, Rel-19) |

### 3.2 ImpactType Enum

| 값 | 설명 |
| --- | --- |
| **NewTS** | 완전히 새로운 TS 생성 |
| **NewSection** | 기존 TS에 새 섹션 추가 |
| **ExtendSection** | 기존 TS 섹션 확장 |
| **NoChange** | TS 변경 없음 |

---

### 4. TechnicalReport Data Property Facet

| Property | Cardinality | Required | FP | Pattern | 비고 |
| --- | --- | --- | --- | --- | --- |
| trNumber | 1 | ✅ | ✅ | `^\d{2}\.\d{3}$` | 식별자 |
| trVersion | 1 | ✅ | ✅ | `^\d+\.\d+\.\d+$` | 예: "16.0.0" |
| trTitle | 1 | ✅ | ✅ | — | 문서 제목 |
| trStatus | 1 | ✅ | ✅ | TRStatus Enum | Draft/Completed/Living |
| scope | 0..1 | ❌ | ✅ | — | Scope 요약 |
| conclusions | 0..1 | ❌ | ✅ | — | Conclusions 요약 (일부 TR 누락) |
| studyItemRpNumber | 0..1 | ❌ | ✅ | `^RP-\d{6}$` | SI RP 번호 |
| workItemRpNumber | 0..1 | ❌ | ✅ | `^RP-\d{6}$` | WI RP 번호 |

---

### 5. TechnicalReport Object Property Facet

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| hasTRImpact | 0..* | ❌ | ❌ | impactOfTR | TR → TRImpact |
| referencesTR | 0..* | ❌ | ❌ | referencedByTR | TR → TR |
| referencedByTR | 0..* | ❌ | ❌ | referencesTR | TR → TR |
| relatedToWorkItem | 0..* | ❌ | ❌ | hasRelatedTR | TR → WorkItem |
| targetRelease | 1 | ✅ | ❌ | — | TR → Release |

> **hasTRImpact**: 현행 카디널리티는 0..*이다. `NoChange`도 입력에 있으면 주장 인스턴스로 생성한다. 초기 설계는 TR 38.832을 `NoChange` 예시로 들고, 해당 유형의 미생성을 이유로 0개를 허용했다.

---

### 6. TRImpact Data Property Facet

| Property | Cardinality | Required | FP | Pattern | 비고 |
| --- | --- | --- | --- | --- | --- |
| trImpactId | 1 | ✅ | ✅ | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` | 복합키: {trNumber}-{specNumber} |
| impactType | 1 | ✅ | ✅ | ImpactType Enum | NewTS/ExtendSection 등 |
| affectedSection | 0..1 | ❌ | ✅ | — | 영향 섹션 번호 (선택) |
| impactDescription | 0..1 | ❌ | ✅ | — | 영향 설명 (선택) |

---

### 7. TRImpact Object Property Facet

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| impactOfTR | 1 | ✅ | ❌ | hasTRImpact | TRImpact → TR |
| impactsSpec | 1 | ✅ | ❌ | specImpactedBy | TRImpact → Spec |
| impactsSection | 0..1 | ✅ | ❌ | sectionImpactedBy | TRImpact → Section |

> **impactOfTR**: 모든 TRImpact는 정확히 1개 TR에 속함 (Functional).
> **impactsSpec**: 모든 TRImpact는 정확히 1개 Spec에 영향 (Functional).
> **impactsSection**: 선택적. CSV에 섹션 번호가 없으면 연결 안 함.

---

### 8. 재사용 클래스 확장 Object Property Facet

### 8.1 Spec (Phase-1) — 역관계 추가

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| specImpactedBy | 0..* | ❌ | ❌ | impactsSpec | Spec → TRImpact |

### 8.2 Section (Phase-3) — 역관계 추가

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | 0..* | ❌ | ❌ | impactsSection | Section → TRImpact |

### 8.3 WorkItem (Phase-1) — 역관계 추가

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | 0..* | ❌ | ❌ | relatedToWorkItem | WorkItem → TR |

---

### 9. 필수 속성 요약

| 클래스 | 필수 속성 |
| --- | --- |
| **TechnicalReport** | trNumber, trVersion, trTitle, trStatus, targetRelease |
| **TRImpact** | trImpactId, impactType, impactOfTR, impactsSpec |

---

### 10. Functional / InverseFunctional Property 요약

| Property | FP | IFP | 근거 |
| --- | --- | --- | --- |
| trNumber | ✅ | — | TR 당 번호 1개 |
| trImpactId | ✅ | — | Impact 당 ID 1개 |
| impactOfTR | ✅ | ❌ | Impact는 1개 TR에 속함 |
| impactsSpec | ✅ | ❌ | Impact는 1개 Spec에 영향 |
| targetRelease | ✅ | ❌ | TR 당 Release 1개 |

---

### 11. Inverse Property 요약

| 정방향 | 역방향 | FP/IFP |
| --- | --- | --- |
| hasTRImpact | impactOfTR | —/— |
| impactsSpec | specImpactedBy | FP/— |
| impactsSection | sectionImpactedBy | FP/— |
| referencesTR | referencedByTR | —/— |
| relatedToWorkItem | hasRelatedTR | —/— |

---

### 12. 데이터 패턴

| 대상 | 패턴 | 예시 |
| --- | --- | --- |
| trNumber | `^\d{2}\.\d{3}$` | 38.825 |
| trVersion | `^\d+\.\d+\.\d+$` | 16.0.0 |
| trImpactId | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` | 38.825-36.323 |
| studyItemRpNumber | `^RP-\d{6}$` | RP-181456 |
| workItemRpNumber | `^RP-\d{6}$` | RP-192754 |

---

### 13. 요약

### 13.1 Phase-5 Facet 정의 현황

> 이 Step의 Data/Object Property 제약 표를 참조한다. 개수는 다시 적지 않는다.

### 13.2 Enum 현황

| Enum | 값 |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

---

### 14. 검증

| 검증 항목 | 결과 |
| --- | --- |
| 모든 속성에 Cardinality 정의? | ✅ (제약 표 참조) |
| 필수 속성 명확? | ✅ (제약 표의 Required 열 참조) |
| Functional Property 정의? | ✅ (제약 표의 FP 열 참조) |
| Enum 값 정의? | ✅ (§3.1, §3.2 참조) |
| Inverse Property 정의? | ✅ (Object Property 제약 표 참조) |

---

## Step 7: 인스턴스 생성 명세

> Ontology 101 원칙
>
>
> 정의한 스키마에 따라 클래스의 인스턴스를 만든다.
>

---

### 1. Step 7 목적

Step 4~6에서 정의한 클래스, 속성, 제약조건을 기반으로 **인스턴스 생성 규칙**을 정의한다.

---

### 2. 데이터 소스

| 소스 | 파일 경로 | 용도 |
| --- | --- | --- |
| **TR 문서** | TR DOCX 입력 디렉토리 (TR번호별 하위 폴더) | TR 메타데이터, Scope, Conclusions |
| **TR-TS 매핑 CSV** | TR 입력 디렉토리 내 tr_impact_mapping.csv | TRImpact 인스턴스 |

### 2.0 tr_impact_mapping.csv 스키마 (B-06)

| 컬럼 | 타입 | 필수 | 설명 | 예시 |
| --- | --- | --- | --- | --- |
| trNumber | String | ✅ | 영향 주는 TR 번호 | 38.825 |
| impactType | ImpactType Enum | ✅ | NewTS / ExtendSection / NoChange | ExtendSection |
| impactsSpec | String | ✅ | 영향 받는 Spec (TS) 번호 | 36.331 |
| impactsSection | String | ✅ (impactType=ExtendSection) | 영향 받는 Section 번호. NoChange/NewTS일 때는 빈 값 허용 | 5.3.5 |
| impactDescription | String | ✅ | 영향 내용 요약 (자유 텍스트) | "Sample description of an asserted procedure change" |

Object Property 매핑(§7.3)에서 위 컬럼이 TRImpact 노드의 속성과 Object Property로 변환된다.

### 2.1 TR 문서 목록

| # | trNumber | 파일명 | Release | Status | ImpactType | Conclusions |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 38.744 | 38744-j01.docx | Rel-19 | Living | ExtendSection | ✅ |
| 2 | 38.804 | 38804-e00.docx | Rel-14 | Completed | NewTS | ❌ |
| 3 | 38.822 | 38822-j00.docx | Rel-19 | Completed | ExtendSection | ❌ |
| 4 | 38.825 | 38825-g00.docx | Rel-16 | Completed | ExtendSection | ✅ |
| 5 | 38.832 | 38832-h00.docx | Rel-17 | Completed | NoChange | ✅ |
| 6 | 38.835 | 38835-i01.docx | Rel-18 | Completed | ExtendSection | ✅ |
| 7 | 38.836 | 38836-h00.docx | Rel-17 | Completed | ExtendSection | ✅ |
| 8 | 38.874 | 38874-g00.docx | Rel-16 | Completed | ExtendSection | ✅ |

> **Release/버전 추출**: 3GPP 파일명 코드 기반 (TS 21.801 규약).
> 파일명 `{spec}-{release_code}{y}{z}.docx` → 버전 `{release}.{y}.{z}`.
> Release 코드: e=14, f=15, g=16, h=17, i=18, j=19.
> 예: `38744-j01` → Rel-19, 버전 19.0.1.
> **Conclusions 없음**: 38.804 (NR 전체 설계 TR, Conclusions 섹션 자체 없음), 38.822 (UE Feature List, 릴리스별 목록만 존재).
> **RP 번호**: 모든 TR의 Scope에 `RP-\d{6}` 패턴 없음. studyItemRpNumber/workItemRpNumber는 전부 null. relatedToWorkItem 관계도 생성되지 않음 (Appendix A 참조).

---

### 3. 인스턴스 현황

| 클래스 | 인스턴스 수 | 비고 |
| --- | --- | --- |
| **TechnicalReport** | [P5-V01]개 | Appendix A |
| **TRImpact** | [P5-V02]개 | NoChange 제외. Appendix A |

### 3.1 TRImpact 인스턴스 수 추정 근거

- CSV 매핑 행 중 NoChange 항목은 impactsSpec이 비어있어 TRImpact 미생성
- **생성 대상**: NoChange를 제외한 NewTS/ExtendSection 행. 실측은 [P5-V02]

> **NoChange 처리 규칙**: impactType=NoChange이고 impactsSpec이 비어있으면 TRImpact 인스턴스를 생성하지 않는다. 해당 TR의 hasTRImpact는 0개.

---

### 4. ID 생성 규칙

### 4.1 ID 생성 원칙

| 원칙 | 설명 |
| --- | --- |
| **유일성** | 동일 클래스 내에서 중복 불가 |
| **불변성** | 한번 생성된 ID는 변경 불가 |
| **의미성** | ID에서 의미 추론 가능 |
| **추적성** | 원본 데이터로 역추적 가능 |

### 4.2 클래스별 ID 패턴

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `{series}.{number}` | `38.825` |
| TRImpact | trImpactId | `{trNumber}-{specNumber}` | `38.825-36.323` |

### 4.3 ID 참조 형식

| Prefix | 클래스 | 예시 |
| --- | --- | --- |
| `tr:` | TechnicalReport | `tr:38.825` |
| `impact:` | TRImpact | `impact:38.825-36.323` |
| `spec:` | Spec (Phase-1) | `spec:38.331` |
| `section:` | Section (Phase-3) | `section:38.331-5.3.2` |
| `wi:` | WorkItem (Phase-1) | `wi:RP-181456` |
| `rel:` | Release (Phase-1) | `rel:Rel-16` |

---

### 5. Cross-Reference 동적 생성 규칙

### 5.1 Cross-Spec 처리 규칙

TRImpact의 impactsSpec 대상 Spec이 Phase-1에 이미 존재하면 **재사용**. 없으면 **동적 생성** (최소 속성).

| 조건 | 처리 |
| --- | --- |
| Phase-1에 Spec 존재 | MERGE (기존 노드 재사용) |
| Phase-1에 Spec 없음 | CREATE (최소 속성: specNumber) |

### 5.2 동적 생성 인스턴스 최소 속성

| 클래스 | 최소 속성 | 비고 |
| --- | --- | --- |
| Spec | specNumber | Phase-1에 없는 TS (예: 36.323, 36.331) |

> **RAN2 동적 Spec**: Phase-1에 36.323, 36.331이 이미 존재하면 MERGE로 재사용. 없으면 동적 생성. 실측 동적 생성 수는 [P5-V03] 참조.

---

### 6. TechnicalReport 인스턴스 생성

### 6.1 데이터 소스 매핑

| Property | 소스 | 변환 규칙 |
| --- | --- | --- |
| trNumber | 폴더명 | `38744` → `38.744` (dot 삽입) |
| trVersion | 표지 우선, 파일명 코드 보완 | 표지에서 판본을 얻으면 사용한다. 표지 판본이 없으면 `{spec}-{code}{y}{z}` 파일명에서 `{release}.{y}.{z}`를 얻는다. Release도 표지 값을 우선한다. |
| trTitle | 문서 표지 또는 Heading | 첫 번째 비표준 Heading 또는 Cover page |
| trStatus | 파서의 판정 규칙 | `infer_tr_status`의 판본·Living TR 규칙을 적용한다. §6.3은 초기 설계 설명이다. |
| scope | Heading 1 "Scope" | 해당 섹션의 앞 10개 문단을 이어 최대 800자로 추출한다. |
| conclusions | Heading 1 "Conclusion(s)" | 해당 섹션의 앞 10개 문단을 이어 최대 800자로 추출한다. 섹션이 없으면 빈 값을 사용한다. |
| studyItemRpNumber | Scope 와 본문 문단 | `RP-\d{6}` 이 하나뿐이고 LS 표지가 없는 문단 가운데 SID·Study Item 표지만 있는 문단의 번호. 후보가 정확히 하나일 때만 쓰고, workItemRpNumber 후보와 같은 번호면 비운다 |
| workItemRpNumber | Scope 와 본문 문단 | `RP-\d{6}` 이 하나뿐이고 LS 표지가 없는 문단 가운데 WID·Work Item 표지만 있는 문단의 번호. 후보가 정확히 하나일 때만 쓰고, studyItemRpNumber 후보와 같은 번호면 비운다 |

### 6.2 Object Property 매핑

| Property | 소스 | 매핑 규칙 |
| --- | --- | --- |
| hasTRImpact | CSV | trNumber 기준 TRImpact 연결 |
| referencesTR | References 절 | `TR \d{2}.\d{3}` 패턴 중 이 코퍼스에 있는 다른 TR (RAN2: 0건) |
| relatedToWorkItem | Scope RP 번호 | Phase-1 WorkItem MERGE |
| targetRelease | 파일명 코드 | Release 코드표 기반 Phase-1 Release MERGE |

### 6.3 trStatus 판단 규칙 — 초기 설계

| 조건 | trStatus |
| --- | --- |
| Conclusions 있음 + Release 완료 | Completed |
| Conclusions 없음 + Release 완료 | Completed |
| Release 활성 (Rel-19 등) | Living |

> 조건별 해당 TR 목록·건수는 Appendix A 참조. §3.1 TRStatus Enum 표는 status 기준 분류, 위 표는 판단 근거 기준 분류로 같은 TR이 다른 시각에서 매핑된다.

> **38.804**: Rel-14 기반 NR 초기 설계 TR. Conclusions 섹션 없지만 Rel-14는 완료된 Release → Completed.
> **38.822**: UE Feature List TR. 릴리스별 목록만 있고 Conclusions 없지만 Living이 아님 → Completed.
> **38.744**: Rel-19 AI/ML Mobility. Conclusions 있지만 Rel-19는 아직 활성 → Living.

### 6.4 예시 인스턴스

**38.825 (IIoT, Completed, ExtendSection)**

```json
{
  "@id": "tr:38.825",
  "@type": "TechnicalReport",
  "trNumber": "38.825",
  "trVersion": "16.0.0",
  "trTitle": "Example study report A",
  "trStatus": "Completed",
  "scope": "Example scope summary.",
  "conclusions": "Example findings summary.",
  "studyItemRpNumber": "RP-181456",
  "hasTRImpact": ["impact:38.825-36.323", "impact:38.825-36.331"],
  "targetRelease": "rel:Rel-16"
}
```

**38.832 (RAN Slicing, Completed, NoChange)**

```json
{
  "@id": "tr:38.832",
  "@type": "TechnicalReport",
  "trNumber": "38.832",
  "trVersion": "17.0.0",
  "trTitle": "Example study report B",
  "trStatus": "Completed",
  "scope": "Example scope summary.",
  "conclusions": "Example findings summary.",
  "targetRelease": "rel:Rel-17"
}
```

> **주의**: 38.832는 NoChange이므로 hasTRImpact가 없다.

---

### 7. TRImpact 인스턴스 생성 — 초기 설계 기록

### 7.1 생성 조건

| impactType | 생성 여부 | impactsSpec | impactsSection |
| --- | --- | --- | --- |
| NewTS | ✅ | 필수 | 선택 |
| NewSection | ✅ | 필수 | 선택 |
| ExtendSection | ✅ | 필수 | 선택 |
| NoChange | ❌ | — | — |

### 7.2 데이터 소스 매핑

| Property | 소스 | 변환 규칙 |
| --- | --- | --- |
| trImpactId | CSV trNumber + impactsSpec | `{trNumber}-{specNumber}` |
| impactType | CSV impactType | 그대로 |
| affectedSection | CSV impactsSection | 있으면 그대로, 없으면 null |
| impactDescription | CSV impactDescription | 있으면 그대로 |

### 7.3 Object Property 매핑

| Property | 소스 | 매핑 규칙 |
| --- | --- | --- |
| impactOfTR | CSV trNumber | `tr:{trNumber}` |
| impactsSpec | CSV impactsSpec | `spec:{specNumber}` (Phase-1 MERGE) |
| impactsSection | CSV impactsSection | `section:{specNumber}-{sectionNumber}` (있으면) |

### 7.4 예시 인스턴스

**NewTS (38.804 → 38.300)**

```json
{
  "@id": "impact:38.804-38.300",
  "@type": "TRImpact",
  "trImpactId": "38.804-38.300",
  "impactType": "NewTS",
  "impactDescription": "Example assertion about the creation of a specification.",
  "impactOfTR": "tr:38.804",
  "impactsSpec": "spec:38.300"
}
```

**ExtendSection (38.825 → 36.323)**

```json
{
  "@id": "impact:38.825-36.323",
  "@type": "TRImpact",
  "trImpactId": "38.825-36.323",
  "impactType": "ExtendSection",
  "impactDescription": "Example assertion about an extension to an existing specification.",
  "impactOfTR": "tr:38.825",
  "impactsSpec": "spec:36.323"
}
```

---

### 8. 생성 순서 — 초기 설계 기록

```
Stage 1: TR 문서 파싱 → TechnicalReport 속성 추출
Stage 2: CSV 읽기 → TRImpact 인스턴스 생성
Stage 3: Cross-Reference → Spec/Release/WorkItem MERGE
Stage 4: JSON-LD 생성
Stage 5: Neo4j 적재
Stage 6: CQ 검증
```

---

### 9. 역관계 Neo4j 구현

| 정방향 | 역방향 | Neo4j 관계명 | 구현 |
| --- | --- | --- | --- |
| hasTRImpact | impactOfTR | HAS_TR_IMPACT | 정방향과 함께 `IMPACT_OF_TR` 저장 |
| impactsSpec | specImpactedBy | IMPACTS_SPEC | 정방향과 함께 `SPEC_IMPACTED_BY` 저장. 대상은 대표 Spec(`specRelease` 없음) |
| impactsSection | sectionImpactedBy | IMPACTS_SECTION | 적재하지 않음 (입력에 섹션 번호 없음, §11.2) |
| referencesTR | referencedByTR | REFERENCES_TR | 정방향과 함께 `REFERENCED_BY_TR` 저장 |
| relatedToWorkItem | hasRelatedTR | RELATED_TO_WORK_ITEM | 적재하지 않음 (입력에 RP 번호 없음, §11.2) |
| targetRelease | — | TARGET_RELEASE | 단방향 (역관계 미정의) |

역관계는 RAN1 과 같이 정방향 간선을 만드는 같은 MERGE 에서 함께 만든다. 질의가 어느 방향으로
관계를 따라가든 같은 결과를 얻게 하기 위해서다. 적재기 = `scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/01_load_tr_ontology.py`.

---

### 10. 초기 설계의 검증 규칙

아래 기대값과 NoChange 제외 규칙은 초기 설계 기록입니다. 현재 `TRImpact`의 생성·관계 검증은 문서 첫머리의 TR 원문 근거 계약을 적용합니다.

### 10.1 무결성 검증

| # | 검증 항목 | 기대 결과 |
| --- | --- | --- |
| V01 | TechnicalReport 인스턴스 수 | [P5-V01]개 |
| V02 | TRImpact 인스턴스 수 (NoChange 제외) | [P5-V02]개 |
| V03 | 동적 생성 Spec 수 | [P5-V03]개 |

### 10.2 필수 속성 검증

| 클래스 | 필수 속성 | 검증 |
| --- | --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus | NOT NULL |
| TRImpact | trImpactId, impactType | NOT NULL |

### 10.3 참조 무결성

| 관계 | 검증 |
| --- | --- |
| impactOfTR → TR | 모든 TRImpact의 소스 TR 존재 |
| impactsSpec → Spec | 모든 TRImpact의 대상 Spec 존재 |
| targetRelease → Release | 모든 TR의 Release 존재 |

### 10.4 Enum 유효성

| 속성 | 허용 값 |
| --- | --- |
| trStatus | Draft, Completed, Living |
| impactType | NewTS, NewSection, ExtendSection, NoChange |

### 10.5 패턴 유효성

| 속성 | 패턴 |
| --- | --- |
| trNumber | `^\d{2}\.\d{3}$` |
| trImpactId | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` |

### 10.6 통계 검증

| 항목 | 기대 |
| --- | --- |
| HAS_TR_IMPACT 관계 수 | = TRImpact 인스턴스 수 (TRImpact 노드 1개당 HAS_TR_IMPACT 1개. **TR당 1개가 아님**) |
| IMPACTS_SPEC 관계 수 | = TRImpact 인스턴스 수 |
| TARGET_RELEASE 관계 수 | = TechnicalReport 인스턴스 수 |
| NoChange TR의 HAS_TR_IMPACT | 0 (§5 Facet Cardinality 0..*와 정합. 38.832 등 NoChange TR은 TRImpact 미생성) |

---

### 11. 요약

### 11.1 인스턴스 생성 요약

| 클래스 | 인스턴스 수 | 소스 |
| --- | --- | --- |
| TechnicalReport | [P5-V01]개 | TR .docx 파싱 |
| TRImpact | [P5-V02]개 | CSV 매핑 (NoChange 제외) |
| 동적 Spec | [P5-V03]개 | Cross-Reference |

### 11.2 관계 요약

| 관계 | Neo4j 관계명 | 예상 건수 |
| --- | --- | --- |
| hasTRImpact | HAS_TR_IMPACT | [P5-V02]건 |
| impactsSpec | IMPACTS_SPEC | [P5-V02]건 |
| impactsSection | IMPACTS_SECTION | 0건 (CSV에 섹션 번호 없음) |
| referencesTR | REFERENCES_TR | 0건 (References 절 실측, 코퍼스 안 인용 0) |
| relatedToWorkItem | RELATED_TO_WORK_ITEM | 0건 (Scope에 RP 번호 없음) |
| targetRelease | TARGET_RELEASE | [P5-V01]건 |

### 11.3 누적 인스턴스 현황

| Phase | 주요 클래스 | 인스턴스 수 |
| --- | --- | --- |
| Phase-1 | Tdoc, Meeting, Company, ... | 기존 유지 |
| Phase-2 | Resolution, Agreement, ... | 기존 유지 |
| Phase-3 | Section, TSTable, TSFigure | 기존 유지 |
| Phase-4 | CRPack, CR 확장 | 기존 유지 |
| **Phase-5** | **TechnicalReport, TRImpact** | **[P5-V01]+[P5-V02]+[P5-V03]** |

---

### 12. 검증 — 초기 설계 기록

| 검증 항목 | 결과 |
| --- | --- |
| 모든 클래스에 인스턴스 생성 규칙 정의? | ✅ |
| ID 패턴 정의? | ✅ |
| 데이터 소스 매핑 완료? | ✅ |
| Cross-Reference 규칙 정의? | ✅ |
| 검증 규칙 정의? | ✅ |
| §4 전체 CQ 답변 가능? | ✅ |

---

## Appendix A: 기준 수치

> 구현 완료 후 실측치

---

### A.1 기준 수치

| ID | 항목 | 실측치 |
| --- | --- | --- |
| P5-V01 | TechnicalReport 인스턴스 수 | 8 |
| P5-V02 | TRImpact 인스턴스 수 (NoChange 제외) | 14 |
| P5-V03 | 동적 생성 Spec 수 | 0 (6개 Spec 전부 Phase-1에 존재) |

---

### A.2 구현 CQ 검증 결과

| CQ 그룹 | CQ 수 | 결과 |
| --- | --- | --- |
| CQ1. TR 연구현황분석 | 4 | 4/4 PASS |
| CQ2. TS 반영영향추적 | 5 | 5/5 PASS |
| CQ3. 기술별 영향범위 | 3 | 3/3 PASS |
| CQ4. 릴리스별 연구영향 | 3 | 3/3 PASS |
| CQ5. TR 간 참조관계 | 3 | 3/3 PASS (0건 = 정상) |

---

### A.3 OP 구현 현황

| OP | Neo4j 관계명 | 건수 | 비고 |
| --- | --- | --- | --- |
| hasTRImpact | HAS_TR_IMPACT | 14 | — |
| impactsSpec | IMPACTS_SPEC | 14 | — |
| impactsSection | IMPACTS_SECTION | 0 | CSV에 섹션 번호 없음 |
| referencesTR | REFERENCES_TR | 0 | References 절 실측, 코퍼스 안 인용 0건 |
| relatedToWorkItem | RELATED_TO_WORK_ITEM | 0 | Scope에 RP 번호 없음 |
| targetRelease | TARGET_RELEASE | 8 | — |
