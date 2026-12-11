# phase-5: Ontology 101 기반 HW/SW 엔지니어 타겟으로 확장-3 (TR)

현행 7.0.0 생성·적재와 의미 검증은 [TR 원문 근거 계약](../../../../../build/standards/tr_source_evidence_contract.md)을 적용한다. 아래 Step 1~7은 초기 설계 기록이며, 현재 실행 순서와 입력은 [Phase-5 안내](../README.md)에서 확인한다. 이 문서의 실행 수치는 이전 로컬 구축의 관측값이다. 현재 `TRImpact`는 `NoChange`를 포함한 주장 기록이며, `source_verified`로 검증한 인과 주장으로 정본 반영 관계를 생성한다. 논의·권고는 별도 근거 관계로 표현한다.

상태 해석: trStatus는 해당 WG 파서의 버전·Release·Living 목록 규칙에서 얻은 TR 분류다. Completed는 연구 보고서 상태이며, TS 반영 여부는 IMPACTS_SPEC·TRImpact 및 연결 원문에서 별도로 확인한다. Release별 TR 역조회는 Cypher 역탐색으로 지원하며 이를 위해 역관계를 별도로 만들 필요는 없다. Scope/Conclusions는 앞 10개 문단을 이어 최대 800자로 추출한다. hasTRImpact는 NoChange를 포함해 0..*를 허용한다.

## Step 1: Domain과 Scope 결정

> Ontology 101 원칙
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope. That is, answer several basic questions: What is the domain that the ontology will cover? For what we are going to use the ontology? For what types of questions the information in the ontology should provide answers? Who will use and maintain the ontology?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN4 Technical Report(TR) 문서의 구조와 TS(Technical Specification)와의 관계**

RAN4는 RF(Radio Frequency), EMC(Electromagnetic Compatibility), Antenna 성능 요구사항을 담당하는 Working Group으로, TR 문서는 새로운 주파수 대역, 밴드 조합(CA/DC), 측정 방법론 등의 연구 결과를 담는다.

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
| **HW/SW 엔지니어** | RF/EMC 테스트 요구사항의 연구 배경 이해 |
| **전략/기획** | 주파수 대역·밴드 조합 기술 트렌드 분석 |
| **IP/특허** | RF 기술 기여 증거 (TR Conclusions) |

### 1.4 데이터 소스

| Phase | 데이터 소스 | 상태 |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ 구축 완료 |
| Phase-2 | Final Report (Word) | ✅ 구축 완료 |
| Phase-3 | TS 문서 (Word) | ✅ 구축 완료 |
| Phase-4 | CR 문서 본문 (Word) | ✅ 구축 완료 |
| **Phase-5** | **TR 문서 [P5-V01]개 (Word)** | 🔶 신규 |

### 1.5 전제 조건

> 본 온톨로지는 Phase-1~4 온톨로지의 확장이다.
>
> - Phase-1~4의 모든 클래스, 관계, 인스턴스는 그대로 유지
> - Phase-5는 TR 문서 정보를 추가하고 기존 TS/CR 데이터와 연결
> - 기존 CQ는 모두 답변 가능 유지

---

### 2. Scope 정의

### 2.1 포함 (In Scope)

| 구분 | 포함 대상 | Phase 1-4 대비 |
| --- | --- | --- |
| **TR 메타데이터** | TR 번호, 버전, 릴리스, 상태 | **신규** |
| **TR 핵심 섹션** | Scope 요약, Conclusions 요약 | **신규** |
| **TR-TS 영향 관계** | ImpactType, 대상 TS/Section | **신규** |
| **TR 간 참조** | TR이 참조하는 다른 TR | **신규** |
| **Work Item 연결** | TR ↔ WorkItem | **확장** |

### 2.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| TR 본문 전체 텍스트 | Vector DB 영역 |
| 시뮬레이션 결과/측정 데이터 | Vector DB 영역 |
| RF 성능 테이블/수치 | Vector DB 영역 |
| Annex 상세 내용 | Vector DB 영역 |

### 2.3 Graph DB vs Vector DB 경계

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR 메타데이터 (번호, 버전, 릴리스, 상태) | TR 본문 전체 텍스트 |
| TR Scope/Conclusions 발췌 (앞 10개 문단, 최대 800자) | 시뮬레이션/측정 결과 수치 |
| TR-TS 영향 관계 | 밴드 조합별 RF 요구사항 상세 |
| TR 간 참조 관계 | Annex 상세 내용 |

**연결 키**: `trNumber` (예: `38.803`), `specNumber` (예: `38.101-1`)

**Graph DB 저장 근거:**

- Scope/Conclusions는 해당 절의 앞 10개 문단을 이어 최대 800자로 저장하는 발췌 메타데이터
- CQ 답변에 직접 노출되는 속성 (Text-to-Cypher 조회 대상)
- Phase-4 summaryOfChange와 동일한 성격

---

### 3. 용어 정의

| 용어 | 정의 | 온톨로지 | 예시 |
| --- | --- | --- | --- |
| **TR** | Technical Report (연구 보고서) | TechnicalReport (Phase-5) | 38.803 |
| **TS** | Technical Specification (기술 사양) | Spec (Phase-1) | 38.101-1 |
| **ImpactType** | TR이 TS에 미친 영향 유형 | Enum (Phase-5) | NewTS, NewSection 등 |
| **TRStatus** | TR의 현재 상태 | Enum (Phase-5) | Draft, Completed, Living |

### 3.1 용어 구분

| 헷갈리는 것 | 구분 |
| --- | --- |
| TR vs TS | TR은 연구 보고서(Informative), TS는 기술 사양(Normative) |
| Spec vs TS | 같음. Spec은 Phase-1 클래스명, TS는 3GPP 공식 용어 |
| TR vs Tdoc | 다름. TR은 문서 유형, Tdoc은 회의 기고문 |
| 멀티파트 TR vs 단일 TR | 38.716-01-01은 TR 38.716의 파트 01 볼륨 01. 각 파트는 독립 TechnicalReport 인스턴스 |

### 3.2 ImpactType 정의

| ImpactType | 설명 | 예시 |
| --- | --- | --- |
| **NewTS** | 완전히 새로운 TS 생성 | TR 38.803 → TS 38.101-3 |
| **NewSection** | 기존 TS에 새 섹션 추가 | TR 38.xxx → Section N |
| **ExtendSection** | 기존 TS 섹션 확장 | TR 38.746 → TS 38.101-1 밴드 테이블 확장 |
| **NoChange** | TS 변경 없음 (참조용/연구만) | 진행 중 또는 데이터 수집용 TR |

### 3.3 TRStatus 정의

| TRStatus | 설명 | 예시 TR |
| --- | --- | --- |
| **Draft** | 연구 진행 중 | 38.922 |
| **Completed** | 연구 보고서 완료 분류. TS 반영은 연결 근거로 별도 확인 | 38.803 |
| **Living** | 지속 업데이트 | 38.717 시리즈 (밴드 조합 지속 추가) |

### 3.4 RAN4 TR 고유 특성

| 특성 | 설명 | Spec 반영 |
| --- | --- | --- |
| **멀티파트 TR** | 38.716-XX-YY, 38.717-XX-YY, 38.718-XX-YY, 38.719-XX-YY, 38.817-XX | trNumber 패턴에 멀티파트 포함 |
| **Conclusions 부분 보유** | 밴드 조합 TR 대다수가 데이터 축적용 (실측 커버리지는 [P5-V06] 참조) | conclusions 선택 속성 |
| **깊은 Heading 구조** | Heading 8~9까지 사용 (밴드 조합별 세분화) | 파싱 전략 유연화 |
| **문서 크기 편차 큼** | TR별 단락 수 편차 큼 | 파싱 타임아웃 고려 |
| **Regulations 섹션** | NTN/주파수 관련 TR에 규제 배경 수록 | Out of Scope (Vector DB 영역) |
| **TS 참조 집중** | 38.101/104/133/141 위주 참조 | impactsSpec 대상 TS 한정 |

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
| 2-4 | 새 섹션을 추가한 TR 목록은? (ImpactType = NewSection) |
| 2-5 | 특정 TS에 영향 준 TR 목록은? (역방향) |

> CQ2-6 (특정 TS Section이 어떤 TR에서 유래했는가), CQ2-7 (TS에 반영되지 않은 TR 목록)은 설계 시 후보였으나, impactsSection 커버리지 제약으로 미구현. 향후 확장 대상.
>

### CQ3: 기술별 영향범위

| # | Question |
| --- | --- |
| 3-1 | NR 초기 RF 연구 TR 38.803이 어떤 TS의 어떤 Section에 영향을 미쳤는가? |
| 3-2 | 52.6-71 GHz FR2 확장 연구 TR 38.820이 TS에 미친 영향은? |
| 3-3 | NTN RF 요구사항 연구 TR 38.863이 TS에 미친 영향과 상세 내용은? |

> CQ2의 TR→TS 영향 분석을 **기술 단위로 묶은 시나리오**. RAN4 핵심 기술(NR RF, FR2, NTN RF)을 다룬다.
>

### CQ4: 릴리스별 연구영향

| # | Question |
| --- | --- |
| 4-1 | Rel-17을 타겟으로 하는 TR 연구 목록과 각 연구가 TS에 미친 영향 유형은? |
| 4-2 | IAB RF 요구사항 연구(TR 38.809)의 현재 진행 상태와 연구 범위는? |
| 4-3 | RedCap RF 요구사항 연구 TR 38.860의 연구 결론과 TS 반영 현황은? |

### CQ5: TR 간 참조관계

| # | Question |
| --- | --- |
| 5-1 | 특정 TR이 참조하는 다른 TR 목록은? |
| 5-2 | 특정 TR을 참조하는 다른 TR 목록은? (역참조) |
| 5-3 | 가장 많이 참조되는 TR Top N은? |

> referencesTR/referencedByTR 기반.
>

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

| CQ 유형 | 기본값 | 적용 CQ |
| --- | --- | --- |
| 단일 조회 | 1 | 1-2, 1-3, 2-2 |
| 목록 조회 | 10 | 1-1, 1-4, 2-1, 2-3, 2-4, 2-5, 3-1, 3-2, 3-3, 4-1, 4-2, 4-3, 5-1, 5-2 |
| Top N 조회 | 10 | 5-3 |

---

### 6. 제약사항

| 항목 | 제약 | 비고 |
| --- | --- | --- |
| **TR-TS 영향 관계** | LLM 분석 기반 | Scope/Conclusions + References에서 추출 |
| **TR 간 참조 관계** | References 섹션에서 자동 추출 | TR 번호 정규식 매칭 |
| **TR 범위** | RAN4 관련 TR (38.7xx, 38.8xx, 38.9xx) | 멀티파트 포함 [P5-V01]개 |
| **TR 버전** | 단일 버전 (최신) | 버전 히스토리 미지원 |
| **TR-WorkItem 연결** | TR Scope에서 추출 | RP-xxxxxx 패턴 |
| **Conclusions 비율** | 부분 보유 | 실측 커버리지는 [P5-V06] 참조 |

---

### 7. CQ 요약

| CQ 그룹 | 핵심 가치 |
| --- | --- |
| CQ1. TR 연구현황분석 | TR 메타데이터 |
| CQ2. TS 반영영향추적 | **핵심: 연구→사양 추적** |
| CQ3. 기술별 영향범위 | 특정 기술 TR의 TS/Section 영향 종합 |
| CQ4. 릴리스별 연구영향 | 릴리스·기술 단위 연구 현황 |
| CQ5. TR 간 참조관계 | TR 참조 네트워크 |

---

## Step 2: 기존 온톨로지 재사용 검토

> Ontology 101 원칙
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources for our particular domain and task."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. 재사용 검토 대상

### 1.1 내부 온톨로지 (Phase 1-4)

| Phase | 핵심 클래스 | Phase-5 연결 가능성 |
| --- | --- | --- |
| **Phase-1** | Spec, Meeting, Tdoc, WorkItem, Company, CR | ✅ Spec과 연결 (TR→TS), WorkItem과 연결 (TR↔WI) |
| **Phase-2** | Resolution, Agreement, Conclusion, WorkingAssumption, Table | △ 간접 연결 (TR 논의 이력 추적 시) |
| **Phase-3** | Section, TSTable, TSFigure | ✅ Section과 연결 (TR→Section) |
| **Phase-4** | CRPack | △ 간접 연결 (TR→TS→CRPack) |

**R-J5 Phase-4 의존성 실질 평가**:

- Phase-5 파이프라인(TR 파싱 + TRImpact 생성 + Neo4j 적재)이 Phase-4 CR/CRPack 인스턴스를 **직접 조회하지 않는다**. TR→TS 연결은 Phase-3 Section을 대상으로 하며(§3.3의 ExtendSection), Phase-9 VDB는 `trNumber`만 사용한다(§3.4).
- "간접 연결"은 **분석 관점의 추론 경로** (TR이 다룬 Spec이 CRPack으로 묶인 CR들과 공변동 가능)만을 의미하며, Phase-5 **재현 시 Phase-4 적재는 필수 선행이 아니다**.
- 따라서 Phase-5 재현 의존성 공식 목록: Phase-1 Spec/WorkItem 필수, Phase-3 Section 필수, Phase-2·Phase-4는 선택(공유 분석용).

### 1.2 외부 온톨로지

| 온톨로지 | 도메인 | 검토 결과 |
| --- | --- | --- |
| Dublin Core | 문서 메타데이터 | △ 일부 참고 가능 (title, identifier, references) |
| FOAF | 사람/조직 | ✗ Phase-2에서 이미 자체 정의 |
| SKOS | 용어/개념 체계 | ✗ Phase-5 범위 아님 |
| BIBO | 서지 정보 | △ 일부 참고 가능 (report, status) |

---

### 2. 핵심 검토: Spec vs TechnicalReport

### 2.1 Phase-1 Spec 클래스 현황

```
Spec (Phase-1 정의)
├── specNumber: String (예: "38.101-1")
└── specVersion: String (선택)

```

**Phase-1 Spec 특징:**

- 인스턴스 수: 357개 (RAN4 Phase-1)
- 용도: CR의 `modifies` 대상 (CR이 수정하는 TS)
- **specType 속성 없음** (TS/TR 구분 없음)

### 2.2 TR 전용 속성 분석

| 속성 | TR 필요 | TS 필요 | 설명 |
| --- | --- | --- | --- |
| scope | ✅ | ❌ | 연구 범위 요약 |
| conclusions | ✅ | ❌ | 연구 결론 요약 |
| trStatus | ✅ | ❌ | Draft, Completed, Living |
| impactType | ✅ | ❌ | NewTS, NewSection 등 |
| referencedTRs | ✅ | ❌ | 참조하는 다른 TR |

### 2.3 결정 옵션 비교

| 옵션 | 설명 | 장점 | 단점 |
| --- | --- | --- | --- |
| **A. Spec 확장** | specType 추가, TR 속성도 Spec에 | 단일 클래스 | Spec 비대화, TS에 불필요 속성 |
| **B. TechnicalReport 신규** | TR 전용 클래스, Spec과 별도 | 관심사 분리 | 클래스 증가 |
| **C. Spec 상속** | TechnicalReport extends Spec | 공통 속성 재사용 | 복잡성 증가 |

### 2.4 Ontology 101 원칙 적용

> "Subclasses of a class usually (1) have additional properties that the superclass does not have, or (2) restrictions different from those of the superclass, or (3) participate in different relationships than the superclasses"
>

**TR vs TS 비교:**

| 기준 | TR | TS | 다른가? |
| --- | --- | --- | --- |
| 추가 속성 | scope, conclusions, trStatus | (없음) | ✅ 다름 |
| 다른 제약 | Draft/Completed/Living | 버전 기반 | ✅ 다름 |
| 다른 관계 | IMPACTS→TS, REFERENCES→TR | (CR로부터 수정됨) | ✅ 다름 |

**결론: 옵션 B (TechnicalReport 신규 클래스) 선택**

### 2.5 specType 추가 여부

**분석:**

- Phase-1 Spec 인스턴스는 CR의 `modifies` 대상
- CR은 **TS만 수정**함 (TR은 CR로 수정하지 않음)
- 따라서 Phase-1 Spec = **사실상 TS만 포함**

**결론: specType 추가 불필요**

---

### 3. Phase 1-4 재사용 분석

### 3.1 Spec 클래스 (Phase-1)

```
현재 정의:
├── specNumber: String (예: "38.101-1")
└── specVersion: String

```

**재사용 결정:**

- Phase-1 Spec 클래스는 **TS 역할 유지**
- Phase-5 TR은 **별도 TechnicalReport 클래스**로 생성
- TR→TS 영향 관계는 `TechnicalReport --IMPACTS--> Spec`

### 3.2 WorkItem 클래스 (Phase-1)

```
현재 정의:
├── workItemId: String (예: "NR_RF_req")
├── workItemTitle: String
└── release: String

```

**재사용 결정:**

- TR은 Study Item(SI) 또는 Work Item(WI)과 연결됨
- TR Scope에서 RP-xxxxxx 패턴으로 SI/WI 식별 가능
- **결정: 기존 WorkItem 클래스 재사용, TR→WorkItem 관계 추가**

### 3.3 Section 클래스 (Phase-3)

```
현재 정의:
├── sectionNumber: String (예: "6.2")
├── sectionTitle: String
└── belongs to Spec (via belongsToSpec; hasSection 은 최상위 절만)

```

**재사용 결정:**

- TR이 특정 TS Section에 영향을 줌 (예: TR 38.803 → TS 38.101 Section 6)
- **결정: 기존 Section 클래스 재사용, TR Impact에서 Section 참조 가능**

---

### 4. 재사용 vs 신규 생성 결정

| 요소 | 결정 | 근거 |
| --- | --- | --- |
| **TechnicalReport** | 🆕 신규 | TR 전용 속성 필요 (scope, conclusions 등) |
| **TRStatus** | 🆕 신규 Enum | Draft, Completed, Living |
| **ImpactType** | 🆕 신규 Enum | NewTS, NewSection, ExtendSection, NoChange |
| **IMPACTS 관계** | 🆕 신규 | TR→TS 영향 관계 (속성 포함) |
| **Spec** | ♻️ 재사용 | TR이 영향 주는 TS 대상 (Phase-1 그대로) |
| **Section** | ♻️ 재사용 | TR이 영향 주는 Section 대상 |
| **WorkItem** | ♻️ 재사용 | TR과 연결되는 SI/WI |

---

### 5. 클래스 간 관계 설계 (초안)

```
[TechnicalReport] --IMPACTS--> [Spec]
                  --IMPACTS_SECTION--> [Section]
                  --REFERENCES_TR--> [TechnicalReport]
                  --RELATED_TO--> [WorkItem]

[Spec] <--IMPACTS-- [TechnicalReport]  (역방향 탐색)

```

### 5.1 IMPACTS 관계 속성

| 속성 | 타입 | 설명 |
| --- | --- | --- |
| impactType | ImpactType | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String? | 영향받은 섹션 번호 (예: "6", "7") |
| description | String? | 영향 설명 |

---

### 6. 외부 온톨로지 참고 사항

### 6.1 Dublin Core 참고

| DC 속성 | Phase-5 대응 | 채택 여부 |
| --- | --- | --- |
| dc:title | trTitle | ✅ 개념 차용 |
| dc:identifier | trNumber | ✅ 개념 차용 |
| dc:date | (version에 포함) | △ |
| dc:references | referencedTRs | ✅ 개념 차용 |

### 6.2 BIBO 참고

| BIBO 속성 | Phase-5 대응 | 채택 여부 |
| --- | --- | --- |
| bibo:Report | TechnicalReport | ✅ 개념 차용 |
| bibo:status | trStatus | ✅ 개념 차용 |

**참고만 하고 직접 import하지 않음** — 3GPP 도메인 특화 용어 유지

---

### 7. 재사용 요약

| 구분 | 항목 | 출처 |
| --- | --- | --- |
| **재사용** | Spec, Section, WorkItem | Phase 1-3 |
| **신규 생성** | TechnicalReport, TRStatus, ImpactType, IMPACTS | Phase 5 |
| **개념 차용** | title, identifier, references, status | Dublin Core, BIBO |

---

### 8. 핵심 결정 요약

| 질문 | 결정 | 근거 |
| --- | --- | --- |
| Spec 클래스를 TR에도 사용? | ❌ 별도 TechnicalReport 클래스 | TR 전용 속성/관계 필요 |
| specType 속성 추가? | ❌ 불필요 | Phase-1 Spec = 사실상 TS만 |
| Spec 클래스 수정? | ❌ 그대로 유지 | Phase-1 정의 유지 |

---

## Step 3: 중요 용어 나열

> Ontology 101 원칙
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user. What are the terms we would like to talk about? What properties do those terms have? What would we like to say about those terms?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Step 3 목적

- 도메인에서 나오는 **명사, 동사를 나열**
- 아직 **클래스/속성 구분 없이** 후보 용어로 정리
- TR 문서에서 **실제로 추출 가능한지** 확인

---

### 2. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| 문서 | TR [P5-V01]개 (38.716 ~ 38.922) |
| 형식 | Word 문서 |
| 범위 | Rel-14 ~ Rel-19 |

### 2.1 주요 TR 문서 (분석 완료)

| TR | 제목 | Release | ImpactType |
| --- | --- | --- | --- |
| 38.803 | Study on new radio access technology: Radio Frequency (RF) | Rel-15 | NewTS |
| 38.817-01 | CA/DC Band Combinations (Vol. 1) | Rel-15+ | Living |
| 38.810 | Study on test methods | Rel-15 | ExtendSection |
| 38.809 | Study on NR IAB RF requirements | Rel-16 | ExtendSection |
| 38.860 | Study on RF requirements for NR RedCap | Rel-17 | ExtendSection |
| 38.820 | Study on 52.6 to 71 GHz | Rel-17 | ExtendSection |
| 38.863 | Study on RF requirements for NTN | Rel-17 | ExtendSection |
| 38.741 | Study on NR NTN | Rel-17 | ExtendSection |
| 38.746 | Band n106, n107 | Rel-18 | ExtendSection |
| 38.908 | Study on RAN4 led NR-NTN | Rel-18 | ExtendSection |

> *위 테이블은 주요 10개 예시. 전체 목록은 구현 데이터 참조.*

---

### 3. 용어 나열

### 3.1 클래스 후보

| 용어 | 데이터 소스 | 채울 수 있나? | 비고 |
| --- | --- | --- | --- |
| **TechnicalReport** | TR 문서 전체 | ✅ | Phase-5 신규, TR 문서 자체 |
| **TRImpact** | 분석 결과 | ✅ | Phase-5 신규, TR→TS 영향 관계 (Reification) |

**TRImpact 설명:**

- TR이 TS에 미치는 영향을 표현하는 중간 클래스
- 관계에 속성(impactType 등)을 붙이기 위한 Reification 패턴
- Phase 1-4와 일관성 유지 (관계에 직접 속성 붙이지 않음)

### 3.2 TechnicalReport Data Property 후보

| 용어 | 타입 | 대상 클래스 | 채울 수 있나? | 필수 | 비고 |
| --- | --- | --- | --- | --- | --- |
| trNumber | String | TechnicalReport | ✅ | ✅ | 예: "38.803", "38.716-01-01" |
| trVersion | String | TechnicalReport | ✅ | ✅ | 예: "15.0.0" |
| trTitle | String | TechnicalReport | ✅ | ✅ | 예: "Study on new radio access technology" |
| trStatus | TRStatus | TechnicalReport | ✅ | ✅ | Draft, Completed, Living |
| scope | String | TechnicalReport | ✅ | ❌ | Scope 섹션 요약 (1~10문장) |
| conclusions | String | TechnicalReport | △ | ❌ | Conclusions 섹션 요약 (부분 보유, [P5-V06] 참조) |
| studyItemRpNumber | String | TechnicalReport | △ | ❌ | RP-xxxxxx 패턴 (Study Item RP 번호). 실측 추출률: [P5-V07] 참조 |
| workItemRpNumber | String | TechnicalReport | △ | ❌ | RP-xxxxxx 패턴 (Work Item RP 번호). 실측 추출률: [P5-V08] 참조 |

### 3.3 TRImpact Data Property 후보

| 용어 | 타입 | 대상 클래스 | 채울 수 있나? | 필수 | 비고 |
| --- | --- | --- | --- | --- | --- |
| trImpactId | String | TRImpact | ✅ | ✅ | TRImpact 고유 식별자 |
| impactType | ImpactType | TRImpact | ✅ | ✅ | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | TRImpact | ✅ | ❌ | 영향받은 섹션 번호 텍스트 (예: "6", "7"). 실측 커버리지: [P5-V09] 참조 |
| impactDescription | String | TRImpact | ✅ | ❌ | 영향 설명 |

### 3.4 Object Property 후보

**TechnicalReport 관련:**

| 용어 | Domain | Range | Inverse | 채울 수 있나? | 비고 |
| --- | --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR | ✅ | TR이 가진 영향 관계. 실측 관계 수: [P5-V03] 참조 |
| referencesTR | TR | TR | referencedByTR | ✅ | 참조하는 다른 TR. 실측 관계 수: [P5-V04] 참조 |
| referencedByTR | TR | TR | referencesTR | ✅ | 참조받는 TR (역관계) |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR | △ | TR과 연결된 WI |
| targetRelease | TR | Release | - | ✅ | Phase-1 최초 선언, Phase-5 도메인 확장 (TR 추가) |

**TRImpact 관련:**

| 용어 | Domain | Range | Inverse | 채울 수 있나? | 비고 |
| --- | --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact | ✅ | 이 Impact의 소스 TR (역관계) |
| impactsSpec | TRImpact | Spec | specImpactedBy | ✅ | 영향받는 TS |
| specImpactedBy | Spec | TRImpact | impactsSpec | ✅ | TS가 받은 영향 (역관계) |
| impactsSection | TRImpact | Section | sectionImpactedBy | ✅ | 영향받는 Section (선택) |

**WorkItem 역관계:**

| 용어 | Domain | Range | Inverse | 채울 수 있나? | 비고 |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem | △ | WI와 연결된 TR (역관계) |

**Section 역관계:**

| 용어 | Domain | Range | Inverse | 채울 수 있나? | 비고 |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | Section | TRImpact | impactsSection | ✅ | Section이 받은 영향 (역관계) |

### 3.5 Enum 후보

**TRStatus:**

| 값 | 정의 | 예시 TR |
| --- | --- | --- |
| Draft | 연구 진행 중 | 38.922 |
| Completed | 연구 보고서 완료 분류. TS 반영은 연결 근거로 별도 확인 | 38.803 |
| Living | 지속 업데이트 | 38.717 시리즈 |

**ImpactType:**

| 값 | 정의 | 예시 TR |
| --- | --- | --- |
| NewTS | 완전히 새로운 TS 생성 | 38.803 → 38.101-3 |
| NewSection | 기존 TS에 새 섹션 추가 | 38.xxx → Section N |
| ExtendSection | 기존 TS 섹션 확장 | 38.746 → 38.101-1 밴드 확장 |
| NoChange | TS 변경 없음 (참조용) | 진행 중 TR |

---

### 4. 재사용 클래스 (Phase 1-3)

| 용어 | 출처 | Phase-5 용도 | 연결 관계 |
| --- | --- | --- | --- |
| Spec | Phase-1 | impactsSpec 대상 (TS) | TRImpact --impactsSpec--> Spec |
| Section | Phase-3 | impactsSection 대상 | TRImpact --impactsSection--> Section |
| WorkItem | Phase-1 | relatedToWorkItem 대상 | TR --relatedToWorkItem--> WorkItem |
| Release | Phase-1 | targetRelease 대상 | TR --targetRelease--> Release |

---

### 5. CQ별 필요 용어 매핑

### CQ1: TR 기본 검색

| CQ | Question | 필요 용어 |
| --- | --- | --- |
| 1-1 | 특정 릴리스에서 완료된 TR 목록은? | TechnicalReport, targetRelease, trStatus |
| 1-2 | 특정 TR의 Scope는? | TechnicalReport, trNumber, scope |
| 1-3 | 특정 TR의 Conclusions는? | TechnicalReport, trNumber, conclusions |
| 1-4 | 현재 진행 중(Draft)인 TR 목록은? | TechnicalReport, trStatus |

### CQ2: TR-TS 영향 분석

| CQ | Question | 필요 용어 |
| --- | --- | --- |
| 2-1 | 특정 TR이 영향 준 TS 목록은? | TR, **hasTRImpact**, **TRImpact**, **impactsSpec**, Spec |
| 2-2 | 특정 TR의 ImpactType은? | TR, hasTRImpact, TRImpact, **impactType** |
| 2-3 | 새로운 TS를 만든 TR 목록은? | TR, hasTRImpact, TRImpact, impactType (=NewTS) |
| 2-4 | 새 섹션을 추가한 TR 목록은? | TR, hasTRImpact, TRImpact, impactType (=NewSection) |
| 2-5 | 특정 TS에 영향 준 TR 목록은? | Spec, **specImpactedBy**, TRImpact, **impactOfTR**, TR |

### CQ3: 기술별 영향범위

| CQ | Question | 필요 용어 |
| --- | --- | --- |
| 3-1 | NR RF 연구 TR 38.803이 어떤 TS의 어떤 Section에 영향을 미쳤는가? | TechnicalReport, **hasTRImpact**, TRImpact, **impactsSpec**, Spec, **impactsSection**, Section |
| 3-2 | FR2 확장 연구 TR 38.820이 TS에 미친 영향은? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, **impactType** |
| 3-3 | NTN RF 연구 TR 38.863이 TS에 미친 영향과 상세 내용은? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, impactsSection, Section, **impactDescription** |

### CQ4: 릴리스별 연구영향

| CQ | Question | 필요 용어 |
| --- | --- | --- |
| 4-1 | Rel-17을 타겟으로 하는 TR 연구 목록과 각 연구가 TS에 미친 영향 유형은? | TechnicalReport, **targetRelease**, Release, hasTRImpact, TRImpact, impactType |
| 4-2 | IAB RF 연구(TR 38.809)의 현재 진행 상태와 연구 범위는? | TechnicalReport, trNumber, **trStatus**, **scope** |
| 4-3 | RedCap RF 연구 TR 38.860의 연구 결론과 TS 반영 현황은? | TechnicalReport, trNumber, **conclusions**, hasTRImpact, TRImpact, impactsSpec, Spec |

### CQ5: TR 간 참조관계

| CQ | Question | 필요 용어 |
| --- | --- | --- |
| 5-1 | 특정 TR이 참조하는 다른 TR 목록은? | TechnicalReport, **referencesTR** |
| 5-2 | 특정 TR을 참조하는 다른 TR 목록은? | TechnicalReport, **referencedByTR** |
| 5-3 | 가장 많이 참조되는 TR Top N은? | TechnicalReport, referencedByTR (count) |

---

### 6. 용어 목록 요약

| 구분 | 내용 |
| --- | --- |
| 클래스 후보 (신규) | TechnicalReport, TRImpact |
| Data Property 후보 | §3.2, §3.3 목록 참조 |
| Object Property 후보 | §3.4 목록 참조 |
| Enum 후보 | TRStatus, ImpactType (§3.5 값 목록 참조) |
| 재사용 클래스 | Spec, Section, WorkItem, Release |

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

### 8. 검증

| 검증 항목 | 결과 | 비고 |
| --- | --- | --- |
| 모든 CQ가 나열된 용어로 답변 가능? | ✅ | CQ 모두 커버 |
| 역관계가 필요한 CQ에 역관계 존재? | ✅ | CQ 2-5, 3-2, 4-1 |
| TR 문서에서 추출 가능? | ✅ | 일부 LLM 분석 필요 |
| Step 1 Scope 내? | ✅ | Out of Scope 용어 없음 |
| Step 2 결정과 일관성? | ✅ | TechnicalReport 신규, Spec 재사용 |
| Phase 1-4와 일관성? | ✅ | 관계에 속성 직접 붙이지 않음 (Reification) |

---

## Step 4: 클래스와 계층 구조 정의

> Ontology 101 원칙
>
>
> *"Define the classes and the class hierarchy... A class can have subclasses that represent concepts that are more specific than the superclass."*
>
> *"Subclasses of a class usually (1) have additional properties that the superclass does not have, or (2) restrictions different from those of the superclass, or (3) participate in different relationships than the superclasses"*
>
> — Noy & McGuinness, Ontology Development 101
>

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

### 3.1 클래스 후보 판단

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 | 비고 |
| --- | --- | --- | --- | --- |
| **TechnicalReport** | ✅ ([P5-V01]개) | ✅ | ✅ 클래스 | Phase-5 신규 |
| **TRImpact** | ✅ ([P5-V02]개 추정) | ✅ | ✅ 클래스 | Phase-5 신규 (Reification) |

### 3.2 Data Property 후보 판단

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| trNumber, trVersion, trTitle | ❌ | Step 5 Data Property (TR) |
| trStatus | ❌ | Step 5 Data Property (TR, Enum 값) |
| scope, conclusions | ❌ | Step 5 Data Property (TR) |
| studyItemRpNumber, workItemRpNumber | ❌ | Step 5 Data Property (TR) |
| impactType | ❌ | Step 5 Data Property (TRImpact, Enum 값) |
| affectedSection, impactDescription | ❌ | Step 5 Data Property (TRImpact) |

### 3.3 Object Property 후보 판단

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| hasTRImpact, impactOfTR | ❌ | Step 5 Object Property |
| impactsSpec, specImpactedBy | ❌ | Step 5 Object Property |
| impactsSection, sectionImpactedBy | ❌ | Step 5 Object Property |
| referencesTR, referencedByTR | ❌ | Step 5 Object Property |
| relatedToWorkItem, hasRelatedTR | ❌ | Step 5 Object Property |
| targetRelease | ❌ | Step 5 Object Property |

### 3.4 Enum 후보 판단

| 용어 | 클래스 여부 | 처리 |
| --- | --- | --- |
| TRStatus | ❌ | Step 6 Enum 정의 |
| ImpactType | ❌ | Step 6 Enum 정의 |

### 3.5 재사용 클래스 (Phase 1-3)

| 용어 | 출처 | Phase-5 역할 |
| --- | --- | --- |
| Spec | Phase-1 | impactsSpec 대상 (TS) |
| Section | Phase-3 | impactsSection 대상 |
| WorkItem | Phase-1 | relatedToWorkItem 대상 |
| Release | Phase-1 | targetRelease 대상 |

---

### 4. Phase-5 신규 클래스

### 4.1 TechnicalReport 클래스

| 항목 | 내용 |
| --- | --- |
| **정의** | 3GPP RAN4 Technical Report (연구 보고서) |
| **상위 클래스** | 없음 (독립) |
| **하위 클래스** | 없음 |
| **인스턴스 수** | [P5-V01]개 (38.716 ~ 38.922, 멀티파트 포함) |
| **식별자** | trNumber (예: "38.803", "38.716-01-01") |

### 4.2 TRImpact 클래스

| 항목 | 내용 |
| --- | --- |
| **정의** | TR이 TS 또는 Section에 미치는 영향에 관한 주장 (Reification) |
| **상위 클래스** | 없음 (독립) |
| **하위 클래스** | 없음 |
| **인스턴스 수** | [P5-V02]개 (TR당 소수, 미생성 가능; 분포 — Appendix A) |
| **식별자** | 복합키 (trNumber + specNumber) 또는 자동 생성 |

**TRImpact 도입 이유:**

1. **Phase 1-4 일관성**: 관계에 직접 속성을 붙이지 않음
2. **OWL/RDF 호환성**: Reification 패턴 적용
3. **확장성**: 향후 속성 추가 용이

---

### 5. 계층 구조 검토

### 5.1 TechnicalReport 하위 클래스 필요성 검토

| 후보 | 추가 속성? | 다른 제약? | 다른 관계? | 하위 클래스? |
| --- | --- | --- | --- | --- |
| BandCombination TR | ❌ 동일 | ❌ 동일 | ❌ 동일 | ❌ 불필요 |
| RF Requirements TR | ❌ 동일 | ❌ 동일 | ❌ 동일 | ❌ 불필요 |
| EMC/Antenna TR | ❌ 동일 | ❌ 동일 | ❌ 동일 | ❌ 불필요 |

**결론:** TechnicalReport 하위 클래스 불필요. `trStatus`와 `impactType`으로 구분 가능.

### 5.2 TRImpact 하위 클래스 필요성 검토

| 후보 | 추가 속성? | 다른 제약? | 다른 관계? | 하위 클래스? |
| --- | --- | --- | --- | --- |
| NewTSImpact | ❌ 동일 | ❌ 동일 | ❌ 동일 | ❌ 불필요 |
| NewSectionImpact | ❌ 동일 | ❌ 동일 | ❌ 동일 | ❌ 불필요 |

**결론:** TRImpact 하위 클래스 불필요. `impactType` Enum으로 구분.

### 5.3 TechnicalReport vs Spec 관계 재확인

**Step 2 결정:**

| 기준 | TechnicalReport | Spec (TS) |
| --- | --- | --- |
| 추가 속성 | scope, conclusions, trStatus | (없음) |
| 다른 제약 | Draft/Completed/Living | 버전 기반 |
| 다른 관계 | hasTRImpact, referencesTR | CR로부터 수정됨 |

**결론:** TechnicalReport는 Spec의 하위 클래스가 **아님** (별도 독립 클래스)

### 5.4 공통 상위 클래스 검토

| 후보 | TR 속성 | Spec 속성 | 공통? | 상위 클래스? |
| --- | --- | --- | --- | --- |
| Document | trNumber, trVersion | specNumber, specVersion | △ 유사 | ❌ 불필요 |

**Ontology 101 원칙:**

> "불필요한 클래스를 만들지 말라"
>

**결론:** 공통 상위 클래스(Document) 불필요. 독립 클래스 유지.

---

### 6. 클래스 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│                        Phase-5 신규 클래스                        │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport]                              [TRImpact]
│                                              │
│ hasTRImpact (1..*)                          │ impactOfTR (1)
└──────────────────────▶◀──────────────────────┘
                        │
    ┌──────────────────────┼──────────────────────┐
    │                      │                      │
    │ impactsSpec (1)      │ impactsSection (0..1)│
    ▼                      ▼                      │
  [Spec]               [Section]                      │
  (Phase-1)              (Phase-3)                     │

┌─────────────────────────────────────────────────────────────────┐
│                     TR 간 참조 관계                              │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport] ──referencesTR──▶ [TechnicalReport]
                  ◀──referencedByTR──

┌─────────────────────────────────────────────────────────────────┐
│                   Phase 1-2 클래스 연결                          │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport] ──relatedToWorkItem──▶ [WorkItem]
                  ◀──hasRelatedTR────────  (Phase-2)

[TechnicalReport] ──targetRelease──▶ [Release]
                                      (Phase-1)
```

---

### 7. 클래스 상세 정의

### 7.1 TechnicalReport

| 항목 | 내용 |
| --- | --- |
| **클래스명** | TechnicalReport |
| **정의** | 3GPP RAN4 Technical Report (연구 보고서) |
| **상위 클래스** | 없음 |
| **하위 클래스** | 없음 |
| **식별자** | trNumber |
| **인스턴스 예시** | TR 38.803, TR 38.716-01-01, TR 38.860 |

### 7.2 TRImpact

| 항목 | 내용 |
| --- | --- |
| **클래스명** | TRImpact |
| **정의** | TR이 TS 또는 Section에 미치는 영향에 관한 주장 |
| **상위 클래스** | 없음 |
| **하위 클래스** | 없음 |
| **식별자** | trImpactId (자동 생성 또는 복합키) |
| **인스턴스 예시** | "38.803→38.101-3 (NewTS)", "38.746→38.101-1 (ExtendSection)" |

---

### 8. 클래스 요약

### 8.1 Phase-5 신규 클래스

| 클래스 | 상속 | 인스턴스 수 | 설명 |
| --- | --- | --- | --- |
| **TechnicalReport** | 없음 (독립) | [P5-V01]개 | 3GPP TR 문서 |
| **TRImpact** | 없음 (독립) | [P5-V02]개 (추정) | TR→TS 영향 관계 (Reification) |

### 8.2 클래스로 정의하지 않은 용어

| 용어 | 이유 | 처리 |
| --- | --- | --- |
| trNumber, trVersion, trTitle 등 | 속성값 | Step 5 Data Property |
| impactType, affectedSection 등 | 속성값 | Step 5 Data Property |
| TRStatus, ImpactType | Enum 값 | Step 6 Enum 정의 |
| hasTRImpact, referencesTR 등 | 관계 | Step 5 Object Property |

### 8.3 누적 클래스 현황

| Phase | 클래스 |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure (v2), Chart (v2) |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

### 9. 검증

| 검증 항목 | 결과 | 비고 |
| --- | --- | --- |
| 모든 CQ가 정의된 클래스로 답변 가능? | ✅ | TR, TRImpact + 재사용 4개 |
| 불필요한 클래스 생성 안 함? | ✅ | 하위 클래스/공통 상위 클래스 불필요 |
| Step 2 결정과 일관성? | ✅ | TechnicalReport 신규, Spec 재사용 |
| Step 3 용어 모두 처리? | ✅ | 클래스, 나머지 Property/Enum |
| Phase 1-4 패턴과 일관성? | ✅ | Reification으로 관계 속성 처리 |

---

## Step 5: 속성(Slot) 정의

> Ontology 101 원칙
>
>
> *"Define the properties of classes—slots... Properties describe attributes of instances of a class and relations to other instances."*
>
> *"A slot should be attached at the most general class that can have that property."*
>
> — Noy & McGuinness, Ontology Development 101
>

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
| **Data Property** | 객체의 속성값 | trNumber, impactType |
| **Object Property** | 다른 객체와의 관계 | hasTRImpact, impactsSpec |
| **Inverse Property** | 역방향 관계 | hasTRImpact ↔ impactOfTR |

---

### 3. TechnicalReport 클래스 속성

### 3.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| trNumber | String | TR 고유 번호 | TR 문서 번호 (예: "38.803", "38.716-01-01") |
| trVersion | String | TR 버전 | TR 문서 버전 (예: "15.0.0") |
| trTitle | String | TR 제목 | TR 문서 제목 |
| trStatus | TRStatus | TR 상태 | Draft, Completed, Living |
| scope | String | 연구 범위 요약 | Scope 섹션 (1~10문장) |
| conclusions | String | 연구 결론 요약 | Conclusions 섹션 (1~10문장, 부분 보유, [P5-V06] 참조) |
| studyItemRpNumber | String | Study Item RP 번호 | RP-xxxxxx 패턴 |
| workItemRpNumber | String | Work Item RP 번호 | RP-xxxxxx 패턴 |

### 3.2 Object Property (신규 + 도메인 확장)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasTRImpact | TRImpact | impactOfTR | TR에 기록된 영향 주장 |
| referencesTR | TechnicalReport | referencedByTR | 참조하는 다른 TR |
| referencedByTR | TechnicalReport | referencesTR | 이 TR을 참조하는 TR (역관계) |
| relatedToWorkItem | WorkItem | hasRelatedTR | TR과 연결된 Work Item |
| targetRelease | Release | - | Phase-1 최초 선언, Phase-5 도메인 확장 (TR 추가) |

---

### 4. TRImpact 클래스 속성

### 4.1 Data Property

| Property | Type | Description | 데이터 소스 |
| --- | --- | --- | --- |
| trImpactId | String | TRImpact 고유 식별자 | 생성 (예: "38.803-38.101-3") |
| impactType | ImpactType | 영향 유형 | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | 영향받은 섹션 번호 텍스트 | 예: "6", "7" |
| impactDescription | String | 영향 설명 | 분석 결과 |

**trImpactId 생성 규칙:**

- 기본: `{trNumber}-{specNumber}` (예: "38.803-38.101-3")
- Section 포함: `{trNumber}-{specNumber}-S{sectionNumber}` (예: "38.746-38.101-1-S6")

### 4.2 Object Property (신규 + 역관계)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| impactOfTR | TechnicalReport | hasTRImpact | 이 영향 주장의 근거 TR (역관계) |
| impactsSpec | Spec | specImpactedBy | 영향받는 TS |
| specImpactedBy | Spec | impactsSpec | TS가 받은 영향 (역관계, Spec 측) |
| impactsSection | Section | sectionImpactedBy | 영향받는 Section (선택) |

---

### 5. 재사용 클래스 확장 속성

Phase-5에서 기존 클래스에 추가되는 **역관계 속성**:

### 5.1 Spec 클래스 (Phase-1) - 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| specImpactedBy | TRImpact | impactsSpec | 이 TS가 받은 TR 영향 (역관계) |

### 5.2 Section 클래스 (Phase-3) - 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| sectionImpactedBy | TRImpact | impactsSection | 이 Section이 받은 TR 영향 (역관계) |

### 5.3 WorkItem 클래스 (Phase-1) - 역관계 추가

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasRelatedTR | TechnicalReport | relatedToWorkItem | 이 WI와 연결된 TR (역관계) |

---

### 6. 전체 Data Property 목록 (Phase-5)

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | trNumber | TechnicalReport | String | TR 고유 번호 |
| 2 | trVersion | TechnicalReport | String | TR 버전 |
| 3 | trTitle | TechnicalReport | String | TR 제목 |
| 4 | trStatus | TechnicalReport | TRStatus | TR 상태 |
| 5 | scope | TechnicalReport | String | 연구 범위 요약 |
| 6 | conclusions | TechnicalReport | String | 연구 결론 요약 |
| 7 | studyItemRpNumber | TechnicalReport | String | Study Item RP 번호 |
| 8 | workItemRpNumber | TechnicalReport | String | Work Item RP 번호 |
| 9 | trImpactId | TRImpact | String | TRImpact 고유 식별자 |
| 10 | impactType | TRImpact | ImpactType | 영향 유형 |
| 11 | affectedSection | TRImpact | String | 영향받은 섹션 번호 텍스트 |
| 12 | impactDescription | TRImpact | String | 영향 설명 |

---

### 7. 전체 Object Property 목록 (Phase-5)

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TechnicalReport | TRImpact | impactOfTR | TR → Impact |
| 2 | impactOfTR | TRImpact | TechnicalReport | hasTRImpact | Impact → TR (역) |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy | Impact → TS |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec | TS → Impact (역) |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy | Impact → Section |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection | Section → Impact (역) |
| 7 | referencesTR | TechnicalReport | TechnicalReport | referencedByTR | TR → TR 참조 |
| 8 | referencedByTR | TechnicalReport | TechnicalReport | referencesTR | TR → TR 참조 (역) |
| 9 | relatedToWorkItem | TechnicalReport | WorkItem | hasRelatedTR | TR → WI |
| 10 | hasRelatedTR | WorkItem | TechnicalReport | relatedToWorkItem | WI → TR (역) |
| * | targetRelease | TechnicalReport | Release | - | Phase-1 최초 선언, Phase-5 도메인 확장. 신규 카운트 제외 |

---

### 8. Inverse Property 정리

| 정방향 | 역방향 | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TechnicalReport ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TechnicalReport ↔ TechnicalReport |
| relatedToWorkItem | hasRelatedTR | TechnicalReport ↔ WorkItem |

*Release별 TR 조회는 `targetRelease` 간선의 역방향 Cypher 탐색으로 지원한다.*

---

### 9. 설계 결정 노트

### 9.1 targetRelease 역관계 미정의

| 항목 | 내용 |
| --- | --- |
| **결정** | targetRelease의 역관계를 정의하지 않음 |
| **근거** | CQ1-1·CQ4-1의 Release별 TR 조회는 기존 `targetRelease` 간선을 역방향으로 탐색할 수 있음 |
| **대안** | 필요시 Cypher 쿼리로 역방향 탐색 가능 |

### 9.2 targetRelease Property 재사용

| 항목 | 내용 |
| --- | --- |
| **결정** | 기존 Phase-1 `targetRelease`와 동일 Property 사용 |
| **근거** | Ontology 101 원칙 - "가장 일반적인 클래스에 Property 부착" |
| **효과** | Tdoc, CR, TechnicalReport 모두 동일 Property로 Release 참조 |

### 9.3 trStatus 추론 규칙

| 항목 | 내용 |
| --- | --- |
| **결정** | trStatus는 version 패턴 + Living TR 하드리스트 조합으로 결정 |
| **규칙** | (1) `vX.Y.Z` 파싱 → (2) `LIVING_TR_SET` 포함 여부 확인 → (3) 아래 표에 따라 분류 |
| **근거** | 이 파서의 분류 규칙: major=0은 Draft, Living 여부는 코드의 `LIVING_TRS` 목록과 대조 |

> **E-6 trStatus 결정 트리 (엣지 케이스 해소 — 동어반복 제거)**:
> ```
> ver = parse(version)  # "v{X}.{Y}.{Z}"
> if ver.major == 0:
>     return "Draft"          # v0.x.x
> if trNumber in LIVING_TR_SET:
>     return "Living"         # 하드리스트 우선(version 무관하게 Living)
> if ver.minor == 0 and ver.patch == 0:
>     return "Completed"      # vX.0.0 (X>0), 비-Living
> return "Completed"          # vX.Y.Z (Y|Z>0), 비-Living → Completed(freeze 후 편집)
> ```
> - **`LIVING_TR_SET`**: 현행 `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/01_parse_tr_docs.py`의 인라인 `LIVING_TRS` 목록을 뜻한다. 상태 재현에는 해당 파서 판본과 같은 목록을 사용한다.
> - **당시 로컬 분포**: Completed 78 / Living 20 / Draft 2 = 100. 새 PC의 분포는 선택한 입력과 파서 판본으로 다시 측정한다.
> - **엣지 케이스**:
>   - `v0.0.0` → Draft (version major=0 규칙 우선)
>   - 하드리스트 포함 + major=0 → Draft(version 규칙 우선, Living 지정 전 초안 단계)
>   - 파일명에서 판본·Release를 추출하지 못하면 초기값은 `0.0.0`·`Unknown`이다. 표지에서 찾은 값으로 각각 보완한 뒤 상태를 분류한다. `infer_tr_status()`에 주 버전을 정수로 변환할 수 없는 값을 직접 넘기면 숫자 변환 오류가 발생한다.

---

### 10. 요약

### 10.1 Phase-5 속성 정의

§3 (신규 속성), §5 (재사용 클래스 확장) 목록 참조.

### 10.2 클래스별 속성 요약

| 클래스 | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | §3.1 목록 | §3.2 목록 (targetRelease 도메인 확장 포함) |
| TRImpact | §4.1 목록 | §4.2 목록 |
| Spec (확장) | - | §5.1 (역관계) |
| Section (확장) | - | §5.2 (역관계) |
| WorkItem (확장) | - | §5.3 (역관계) |

---

### 11. 검증

| 검증 항목 | 결과 | 비고 |
| --- | --- | --- |
| CQ 모두 커버? | ✅ | 모든 CQ 답변 가능 |
| Step 3 용어 모두 정의? | ✅ | 용어 + trImpactId |
| 모든 클래스에 식별자 존재? | ✅ | trNumber, trImpactId |
| 역관계 완전성? | ✅ | (목록 참조) |
| Domain/Range 유효성? | ✅ | 모든 클래스 존재 |
| 명명 규칙 일관성? | ✅ | camelCase 통일 |

---

## Step 6: 제약조건(Facet) 정의

> Ontology 101 원칙
>
>
> *"Slots can have different facets describing the value type, allowed values, the number of the values (cardinality), and other features of the values the slot can take."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Step 6 목적

- Step 5에서 정의한 속성의 **제약조건(Facet)** 정의
- **Cardinality**: 속성값 개수 제한 (0..1, 1, 0..*, 1..*)
- **Required**: 필수 여부
- **Functional**: 단일값 여부
- **InverseFunctional**: 역관계가 Functional인지
- **특성**: Irreflexive, Asymmetric 등
- **Enum 값**: 허용되는 값 목록
- **패턴**: 값의 형식 제약

---

### 2. Facet 종류

| Facet | 설명 | 예시 |
| --- | --- | --- |
| **Cardinality** | 속성값 개수 | 0..1, 1, 0..*, 1..* |
| **Required** | 필수 여부 | ✅ / ❌ |
| **Functional** | 단일값만 허용 | ✅ (최대 1개) |
| **InverseFunctional** | 역관계가 Functional | hasTRImpact |
| **Inverse** | 역관계 | hasTRImpact ↔ impactOfTR |
| **Irreflexive** | 자기참조 불허 | A-R-A 불가 |
| **Asymmetric** | 비대칭 관계 | A-R-B ⟹ B-R-A 불가 |

### Cardinality 표기법

| 표기 | 의미 | Required | Functional |
| --- | --- | --- | --- |
| 1 | 정확히 1개 | ✅ | ✅ |
| 0..1 | 0개 또는 1개 | ❌ | ✅ |
| 1..* | 1개 이상 | ✅ | ❌ |
| 0..* | 0개 이상 | ❌ | ❌ |

---

### 3. Enum 정의

### 3.1 TRStatus

| 값 | 정의 | 예시 TR |
| --- | --- | --- |
| **Draft** | 연구 진행 중 | 38.922 |
| **Completed** | 연구 보고서 완료 분류. TS 반영은 연결 근거로 별도 확인 | 38.803 |
| **Living** | 지속 업데이트 | 38.717 시리즈 (밴드 조합 지속 추가) |

### 3.2 ImpactType

| 값 | 정의 | 예시 |
| --- | --- | --- |
| **NewTS** | 완전히 새로운 TS 생성 | 38.803 → 38.101-3 |
| **NewSection** | 기존 TS에 새 섹션 추가 | 38.xxx → Section N |
| **ExtendSection** | 기존 TS 섹션 확장 | 38.746 → 38.101-1 밴드 테이블 확장 |
| **NoChange** | TS 변경 없음 (참조용) | 진행 중 또는 데이터 수집 전용 TR |

---

### 4. TechnicalReport Data Property Facet

| Property | Type | Cardinality | Required | 제약 | Description |
| --- | --- | --- | --- | --- | --- |
| trNumber | String | 1 | ✅ | PK, 패턴 | `^\d{2}\.\d{3}(-\d{2}(-\d{2})?)?$` (예: 38.803, 38.716-01-01) |
| trVersion | String | 1 | ✅ | 패턴 | `^\d+\.\d+\.\d+$` (예: 15.0.0) |
| trTitle | String | 1 | ✅ | - | 빈 문자열 불가 |
| trStatus | TRStatus | 1 | ✅ | Enum | Draft, Completed, Living |
| scope | String | 0..1 | ❌ | - | 1~10문장 요약 |
| conclusions | String | 0..1 | ❌ | - | 1~10문장 요약 (부분 보유, [P5-V06] 참조) |
| studyItemRpNumber | String | 0..1 | ❌ | 패턴 | `^RP-\d{6}$` (예: RP-213599) |
| workItemRpNumber | String | 0..1 | ❌ | 패턴 | `^RP-\d{6}$` (예: RP-213599) |

**RAN4 trNumber 패턴 설명:**

- 단일 TR: `38.803`, `38.860` — 대부분
- 멀티파트 TR: `38.716-01-01`, `38.717-04-02` — 4개 시리즈
- 2단 멀티파트: `{series}-{volume}` (예: 38.817-01) — 38.817 시리즈
- 3단 멀티파트: `{series}-{volume}-{part}` (예: 38.716-01-01) — 38.716/717/718/719 시리즈

---

### 5. TechnicalReport Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | 특성 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | 0..* | ❌ | ✅ | impactOfTR | - |
| referencesTR | TR | TR | 0..* | ❌ | ❌ | referencedByTR | Irreflexive |
| referencedByTR | TR | TR | 0..* | ❌ | ❌ | referencesTR | Irreflexive |
| relatedToWorkItem | TR | WorkItem | 0..* | ❌ | ❌ | hasRelatedTR | - |
| targetRelease | TR | Release | 1 | ✅ | ❌ | - | Phase-1 최초 선언, 도메인 확장 |

### 특성 설명

| Property | 특성 | 이유 |
| --- | --- | --- |
| referencesTR | Irreflexive | TR이 자기 자신을 참조하는 것은 무의미 |
| referencesTR | NOT Asymmetric | 두 TR이 서로 참조 가능 (상호 참조) |
| referencesTR | NOT Transitive | A→B→C일 때 A→C 자동 추론 불필요 |

---

### 6. TRImpact Data Property Facet

| Property | Type | Cardinality | Required | 제약 | Description |
| --- | --- | --- | --- | --- | --- |
| trImpactId | String | 1 | ✅ | PK | 고유 식별자 |
| impactType | ImpactType | 1 | ✅ | Enum | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | 0..1 | ❌ | - | 섹션 번호 텍스트 (예: "6", "7") |
| impactDescription | String | 0..1 | ❌ | - | 영향 설명 |

---

### 7. TRImpact Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | 특성 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | 1 | ✅ | ❌ | hasTRImpact | - |
| impactsSpec | TRImpact | Spec | 1 | ✅ | ❌ | specImpactedBy | - |
| impactsSection | TRImpact | Section | 0..1 | ✅ | ❌ | sectionImpactedBy | - |

---

### 8. 재사용 클래스 확장 Object Property Facet

### 8.1 Spec (Phase-1) 확장

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| specImpactedBy | Spec | TRImpact | 0..* | ❌ | impactsSpec |

### 8.2 Section (Phase-3) 확장

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | Section | TRImpact | 0..* | ❌ | impactsSection |

### 8.3 WorkItem (Phase-1) 확장

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | 0..* | ❌ | relatedToWorkItem |

---

### 9. 필수 속성 요약

### 9.1 필수 Data Property

| Class | Required Properties |
| --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus |
| TRImpact | trImpactId, impactType |

### 9.2 필수 Object Property

| Class | Required Properties |
| --- | --- |
| TechnicalReport | targetRelease (1) |
| TRImpact | impactOfTR (1), impactsSpec (1) |

---

### 10. Functional / InverseFunctional Property 요약

| Property | Functional | InverseFunctional | 설명 |
| --- | --- | --- | --- |
| targetRelease | ✅ | - | TR은 하나의 Release만 타겟 |
| impactOfTR | ✅ | - | TRImpact는 하나의 TR에서만 유래 |
| impactsSpec | ✅ | - | TRImpact는 하나의 TS에만 영향 |
| impactsSection | ✅ | - | TRImpact는 최대 하나의 Section에 영향 |
| hasTRImpact | - | ✅ | 각 TRImpact는 하나의 TR에서만 참조됨 |

---

### 11. Inverse Property 요약

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

*Release별 TR 조회는 `targetRelease` 간선을 역방향으로 탐색한다.*

---

### 12. 데이터 패턴

### 12.1 ID 패턴

| 클래스 | 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `^\d{2}\.\d{3}(-\d{2}(-\d{2})?)?$` | 38.803, 38.817-01, 38.716-01-01 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.803-38.101-3, 38.746-38.101-1-S6 |

### 12.2 버전 패턴

| 클래스 | 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | trVersion | `^\d+\.\d+\.\d+$` | 15.0.0, 17.2.0 |

### 12.3 참조 ID 패턴

| 클래스 | 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | studyItemRpNumber | `^RP-\d{6}$` | RP-213599 |
| TechnicalReport | workItemRpNumber | `^RP-\d{6}$` | RP-213599 |

---

### 13. 요약

### 13.1 Phase-5 Facet 정의

§4 (TR Facet), §5~§7 (필수/Functional/InverseFunctional), §8 (재사용 클래스 확장) 참조.

### 13.2 Enum 정의

| Enum | 값 목록 |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

### 13.3 특성 정의

| Property | Irreflexive | Asymmetric | Transitive |
| --- | --- | --- | --- |
| referencesTR | ✅ | ❌ | ❌ |
| referencedByTR | ✅ | ❌ | ❌ |

---

### 14. 검증

| 검증 항목 | 결과 | 비고 |
| --- | --- | --- |
| Phase 1-4 패턴과 일관성? | ✅ | Cardinality, Functional, InverseFunctional, 특성 |
| 모든 CQ 답변 가능? | ✅ | CQ 커버 |
| Enum 완전성? | ✅ | TRStatus, ImpactType (§3.1, §3.2 값 목록 참조) |
| 패턴 정확성? | ✅ | 정규식 검증 완료 |
| 필수 속성 적절성? | ✅ | 데이터 소스 기반 검증 |

---

## Step 7: 인스턴스 생성 명세

> Ontology 101 원칙
>
>
> *"The last step is creating individual instances of classes in the hierarchy. Defining an individual instance of a class requires (1) choosing a class, (2) creating an individual instance of that class, and (3) filling in the slot values."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Step 7 목적

- Step 4~6에서 정의한 클래스, 속성, 제약조건을 바탕으로 **인스턴스 생성 규칙** 정의
- **ID 생성 규칙**: 인스턴스 식별자 패턴
- **데이터 소스 매핑**: TR 문서 → 속성값
- **예시 인스턴스**: 실제 데이터 기반 예시

---

### 2. 데이터 소스

| 소스 | 형식 | 수량 | 용도 |
| --- | --- | --- | --- |
| TR 문서 | Word (.docx) | [P5-V01]개 | TechnicalReport 인스턴스 |
| TR-TS 영향 매핑 | 초기 구축에서 사용한 CSV. 현행 입력은 TR 원문 근거 계약을 따른다. | 주요 TR (목록 참조) | TRImpact 인스턴스 |

### 2.1 TR 데이터 특성 (사전 스캔 결과)

| 특성 | 값 | Spec 반영 |
| --- | --- | --- |
| 총 TR 디렉토리 | [P5-V01] 참조 | trNumber 패턴 |
| 고유 TR 번호 | [P5-V01] | TechnicalReport 인스턴스 수 |
| 멀티파트 TR | 38.716~719 시리즈 포함 | trNumber 멀티파트 패턴 |
| Scope 존재율 | [P5-V05] 참조 | scope 필드 채움률 높음 |
| Conclusions 존재율 | [P5-V06] 참조 | 부분 보유 |
| Release 분포 | E(Rel-14) ~ J(Rel-19) | targetRelease 범위 |

---

### 3. 인스턴스 현황

| Phase | 클래스 | 인스턴스 수 | 상태 |
| --- | --- | --- | --- |
| **Phase-5** | **TechnicalReport** | **[P5-V01]개** | 🔶 신규 |
| **Phase-5** | **TRImpact** | **[P5-V02]개** | 🔶 신규 |

### 3.1 TRImpact 인스턴스 수 추정 근거

| TR 상태 | TRImpact/TR | 비고 |
| --- | --- | --- |
| Draft | 미생성 | 연구 진행 중, 아직 TS 영향 없음 |
| Completed | 소수 | TS에 영향 있음 |
| Living | 미생성·소수 | 밴드 조합 TR, TS 밴드 테이블 확장 |

> TR 상태별 TRImpact 인스턴스 수 실측은 Appendix A 참조.

위 상태별 영향 수 표는 초기 설계의 가정이며, 실제 영향 관계는 원문 근거와 주장별 판정으로 결정한다.

**초기 설계의 NoChange 처리 기록:** 현행 생성기는 `NoChange`도 `TRImpact` 주장으로 생성한다. 아래 미생성 규칙은 이전 설계이며, 현재 생성·적재에는 문서 앞의 [TR 원문 근거 계약](../../../../../build/standards/tr_source_evidence_contract.md)을 적용한다.

- NoChange = TS에 직접 영향 없음 (참조/평가/데이터 수집 용도)
- NoChange인 TR은 **TRImpact를 생성하지 않음**
- RAN4에서는 많은 밴드 조합 TR이 TS 밴드 테이블 확장 → ExtendSection으로 분류될 수 있으나, 구체적 TS/Section 특정이 불가능한 경우 NoChange 처리

---

### 4. ID 생성 규칙

### 4.1 ID 생성 원칙

| 원칙 | 설명 |
| --- | --- |
| 유일성 | 클래스 내에서 고유한 값 |
| 불변성 | 한 번 생성되면 변경 불가 |
| 의미성 | 도메인 의미 반영 |
| 추적성 | 데이터 소스와 매핑 가능 |

### 4.2 클래스별 ID 패턴

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `\d{2}\.\d{3}(-\d{2}-\d{2})?` | 38.803, 38.716-01-01 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.803-38.101-3, 38.746-38.101-1-S6 |

### 4.3 ID 참조 형식 (URI Prefix)

| 클래스 | Prefix | 예시 |
| --- | --- | --- |
| TechnicalReport | `tr:` | `tr:38.803` |
| TRImpact | `impact:` | `impact:38.803-38.101-3` |
| Spec (Phase-1) | `spec:` | `spec:38.101-1` |
| Section (Phase-3) | `section:` | `section:38.101-1-6` |
| WorkItem (Phase-1) | `wi:` | `wi:NR_RF_req` |
| Release (Phase-1) | `rel:` | `rel:Rel-15` |

---

### 5. Cross-Reference 동적 생성 규칙

### 5.1 Cross-Spec 처리 규칙

`impactsSpec`이 참조하는 Spec 처리:

| 조건 | 처리 |
| --- | --- |
| Phase-1 Spec 인스턴스에 존재 | 기존 인스턴스 사용 |
| Phase-1 Spec 인스턴스에 없음 | 최소 Spec 인스턴스 생성 (specNumber만 포함) |

### 5.2 Cross-Section 처리 규칙

`impactsSection`이 참조하는 Section 처리:

| 조건 | 처리 |
| --- | --- |
| Phase-3 Section 인스턴스에 존재 | 기존 인스턴스 사용 |
| Phase-3 Section 인스턴스에 없음 | 최소 Section 인스턴스 생성 (sectionId, sectionNumber만 포함) |

### 5.3 동적 생성 인스턴스 최소 속성

| 클래스 | 필수 속성 | 선택 속성 (null 허용) |
| --- | --- | --- |
| Spec | specNumber | specVersion, specTitle |
| Section | sectionId, sectionNumber | sectionTitle |

---

### 6. TechnicalReport 인스턴스 생성

### 6.1 데이터 소스 매핑

| 속성 | 소스 위치 | 변환 규칙 |
| --- | --- | --- |
| trNumber | 폴더명 | `\d{2}\.\d{3}(-\d{2}-\d{2})?` 추출 |
| trVersion | 파일명과 표지 | 파일명 버전 코드를 읽은 뒤, 표지 앞 30개 문단에서 판본을 찾으면 그 값을 우선 적용 |
| trTitle | 표지와 본문 | 표지 제목 추출을 우선 시도하며, 상세 우선순위는 `extract_title()`에서 확인 |
| trStatus | trVersion과 `LIVING_TRS` | major=0이면 Draft, 그 밖에는 목록에 있으면 Living, 나머지는 Completed |
| scope | Heading 1 "Scope" | 앞 10개 문단을 이어 최대 800자 저장 |
| conclusions | Heading 1 "Conclusions" 또는 "Recommendations" | 앞 10개 문단을 이어 최대 800자 저장. 없거나 내용이 비면 null |
| studyItemRpNumber | Scope 섹션 | `RP-\d{6}` 패턴 추출 |
| workItemRpNumber | Scope 섹션 | `RP-\d{6}` 패턴 추출 |

### 6.2 Object Property 매핑

| 속성 | 소스 | 대상 클래스 | 매핑 규칙 |
| --- | --- | --- | --- |
| targetRelease | 파일명 릴리스 코드 | Release | Release 이름으로 매칭 |
| relatedToWorkItem | Scope 섹션 | WorkItem | WI 코드로 매칭 |
| referencesTR | References 섹션 | TechnicalReport | TR 번호 정규식 매칭 (Phase-5 내 존재 TR만) |
| hasTRImpact | 분석 결과 | TRImpact | Impact 인스턴스 연결 |

### 6.3 예시 인스턴스 — 합성 예시

아래 값은 필드 구성을 설명하기 위한 합성 예시다. 실제 TR 제목·본문·TS 반영 관계는 각 PC에서 받은 원문과 검증 기록으로 확인한다.

**TR 38.803 (NR RF Requirements) - Completed, NewTS:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.803",
  "trNumber": "38.803",
  "trVersion": "15.0.0",
  "trTitle": "합성 예시: RF 요구사항 연구",
  "trStatus": "Completed",
  "scope": "합성 예시: 연구 범위를 설명하는 발췌문이 들어갈 필드",
  "targetRelease": { "@id": "rel:Rel-15" },
  "hasTRImpact": [
    { "@id": "impact:38.803-38.101-3" }
  ]
}

```

**TR 38.716-01-01 (CA/DC Band Combinations Vol.1) - Living:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.716-01-01",
  "trNumber": "38.716-01-01",
  "trVersion": "16.1.0",
  "trTitle": "합성 예시: 밴드 조합 연구",
  "trStatus": "Living",
  "scope": "합성 예시: 밴드 조합 연구 범위를 설명하는 필드",
  "targetRelease": { "@id": "rel:Rel-16" },
  "hasTRImpact": []
}

```

이 예시는 `hasTRImpact`가 빈 경우를 보여 준다. 실제 관계 수는 TR 상태만으로 결정하지 않고 검증한 주장 기록에서 얻는다.

---

### 7. TRImpact 인스턴스 생성 — 초기 설계 기록

### 7.1 생성 조건

| 조건 | TRImpact 생성 |
| --- | --- |
| impactType = NewTS | ✅ 생성 |
| impactType = NewSection | ✅ 생성 |
| impactType = ExtendSection | ✅ 생성 |
| impactType = NoChange | ❌ 생성 안 함 |

### 7.2 데이터 소스 매핑

| 속성 | 소스 | 변환 규칙 |
| --- | --- | --- |
| trImpactId | 생성 | `{trNumber}-{specNumber}[-S{section}]` |
| impactType | LLM 분석 결과 | NewTS, NewSection, ExtendSection |
| affectedSection | LLM 분석 결과 | 영향받은 섹션 번호 텍스트 |
| impactDescription | LLM 분석 결과 | 영향 설명 |

### 7.3 예시 인스턴스 — 합성 예시

**NewTS 케이스 (38.803 → 38.101-3):**

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.803-38.101-3",
  "trImpactId": "38.803-38.101-3",
  "impactType": "NewTS",
  "impactDescription": "합성 예시: 검증한 원문이 TS 신규 생성의 근거일 때 기록할 설명",
  "impactOfTR": { "@id": "tr:38.803" },
  "impactsSpec": { "@id": "spec:38.101-3" }
}

```

**ExtendSection 케이스 (38.860 → 38.101-1):**

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.860-38.101-1",
  "trImpactId": "38.860-38.101-1",
  "impactType": "ExtendSection",
  "impactDescription": "합성 예시: 검증한 원문이 TS 절 확장의 근거일 때 기록할 설명",
  "impactOfTR": { "@id": "tr:38.860" },
  "impactsSpec": { "@id": "spec:38.101-1" }
}

```

---

### 8. 생성 순서 — 초기 설계 기록

```
[1단계 - 기존 확인]
Phase-1 Spec 인스턴스 확인 (Phase-1 Appendix A [P1-V10] 참조)
Phase-1 Release 인스턴스 확인
Phase-1 WorkItem 인스턴스 확인
Phase-3 Section 인스턴스 확인
    │
    ▼
[2단계 - 동적 인스턴스 생성 (필요시)]
TR/TRImpact가 참조하는 Spec/Section 확인
    │
    ├─ Spec: Phase-1에 존재 → 기존 인스턴스 사용
    ├─ Spec: Phase-1에 없음 → 최소 Spec 인스턴스 생성
    ├─ Section: Phase-3에 존재 → 기존 인스턴스 사용
    ├─ Section: Phase-3에 없음 → 최소 Section 인스턴스 생성
    │
    ▼
[3단계 - TechnicalReport 생성]
TR 문서 파싱 ([P5-V01]개)
    │
    ├─ trNumber, trVersion, trTitle, trStatus 추출
    ├─ scope, conclusions 요약 추출
    ├─ studyItemRpNumber, workItemRpNumber 추출 (있는 경우)
    ├─ targetRelease 연결
    ├─ relatedToWorkItem 연결 (있는 경우)
    ├─ referencesTR 연결 (있는 경우)
    │
    ▼
[4단계 - TRImpact 생성]
TR-TS 영향 분석 결과 (LLM 분석)
    │
    ├─ NoChange인 경우 → TRImpact 생성 안 함
    ├─ NewTS/NewSection/ExtendSection인 경우:
    │   ├─ TRImpact 인스턴스 생성
    │   ├─ impactOfTR 연결
    │   ├─ impactsSpec 연결 (동적 생성 가능)
    │   └─ impactsSection 연결 (있는 경우, 동적 생성 가능)
```

---

### 9. 멀티파트 TR 처리 규칙

RAN4 고유 특성으로, 38.716/717/718/719/817 시리즈는 멀티파트 구조:

| 규칙 | 설명 |
| --- | --- |
| **개별 인스턴스** | 각 파트(38.716-01-01)는 독립 TechnicalReport 인스턴스 |
| **trNumber** | 폴더명 전체 사용 (예: "38.716-01-01") |
| **trTitle** | 파트별 제목 (예: "CA/DC Band Combinations - Vol.1 Part 1") |
| **referencesTR** | 동일 시리즈 다른 파트는 참조 관계 미설정 (중복 방지) |
| **targetRelease** | 파일명 릴리스 코드 기반 (파트별 Release 다를 수 있음) |

---

### 10. 검증

| 검증 항목 | 결과 | 비고 |
| --- | --- | --- |
| ID 패턴 유일성? | ✅ | trNumber, trImpactId 모두 고유 |
| 예시 인스턴스가 Step 4-6 제약조건 충족? | ✅ | 모든 필수 속성 포함 |
| Cross-Reference 규칙 완전성? | ✅ | Spec, Section 동적 생성 가능 |
| 생성 순서 의존성 올바른가? | ✅ | 기존 → 동적 → TR → Impact |
| 멀티파트 TR 처리 명확? | ✅ | 개별 인스턴스, 폴더명 전체 사용 |
| Phase 1-4 패턴과 일관성? | ✅ | 동일 URI Prefix, JSON-LD 형식 |

---

## Appendix A: 기준 수치 (v1 실측)

> 이 표는 초기 구축 시점의 측정값이다. 현행 주장 수와 검증 상태는 문서 앞의 TR 원문 근거 계약 및 Phase-5 안내를 따른다.

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport 노드 | 100 | TR 입력 디렉토리 전수 파싱 |
| P5-V02 | TRImpact 노드 | 68 | `tr_impact_mapping.csv` 기반 (NewTS 4 + ExtendSection 64) |
| P5-V03 | HAS_TR_IMPACT 관계 | 68 | TechnicalReport → TRImpact |
| P5-V04 | REFERENCES_TR 관계 | 30 | TR 간 참조 |
| P5-V05 | Scope 추출 커버리지 | 100/100 (100%) | Heading 1 "Scope" 매칭 (실측: `tr_documents.json` scope 필드 non-null) |
| P5-V06 | Conclusions 추출 커버리지 | 14/100 (14%) | Heading 1 "Conclusions" 매칭 |
| P5-V07 | studyItemRpNumber 추출 | **53/100 (v2)** | v1에서 Scope 800자 절단 후 `RP-\d{6}` 매칭 로직이 0/100. v2에서 전 문서 paragraph 스캔으로 확장 (`01_parse_tr_docs.py:137-155`) → 53/100 달성. 나머지 47건은 TR 본문에 RP 번호가 전혀 없음 (독립 연구 항목) |
| P5-V08 | workItemRpNumber 추출 | **18/100 (v2)** | 전 문서 스캔 시 2번째 RP 번호 추출 |
| P5-V09 | TRImpact.affectedSection | **0/68 (미구현)** | `tr_impact_mapping.csv`의 `impactsSection` 컬럼이 non-NoChange 68행 전부 공백. Spec §7.2 / §3.3의 설계 미실현 (CSV 원본이 section 정보 없음) |

### A.2 구현 CQ 검증 결과

| 항목 | 값 |
| --- | --- |
| 데이터셋 | Phase-5 CQ 데이터셋 (18 CQs) |
| 검증 결과 | **18/18 PASS** |
| 결과 파일 | Phase-5 CQ Cypher 결과 |
