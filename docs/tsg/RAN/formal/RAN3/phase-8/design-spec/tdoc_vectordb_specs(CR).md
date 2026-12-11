# 이전 구현·산출물 점검 스냅샷

이 절의 파일·컬렉션 건수와 검증 결과는 이전 점검 시점의 기록이다. 이번 문서 정리에서는 파싱·적재·검색을 재실행하지 않았다. 현행 실행 절차는 아래 README와 검증 안내를 따른다.

이하의 baseline·판정 기준·과거 실측 원문은 유지한다. 현재 현황은 [README](../README.md), [검증](../step3_validation.md)에 구분했다. 설계의 기대 효과를 측정된 검색 품질로 취급하지 않는다. 본문 §4.3 부터 §4.6 까지의 Recall@5, Recall@10 과 기대 CR 은 설계 원문이다. 현재 검색 CQ 의 판정은 [검증](../step3_validation.md)의 criteria_gold 정의를 따른다. 현재 CQ 데이터셋은 기술 키워드 CQ 5개뿐이며 본문 §4.3 부터 §4.6 까지의 시나리오 대부분은 들어 있지 않다.

현재 파일은 27,645개, Qdrant 는 27,630개다. 같은 ID의 본문 불일치 · 파일 전용 ID · Qdrant 전용 ID 0개는 지금 파일로 다시 재지 않은 앞 세대의 측정이다. 본문 50토큰 미만 2개가 있고 필수 필드 누락은 tdocNumber 0 · specNumber 0 · crNumber 0 · text 0개다. 검색 CQ 는 그 실행 시점의 파일과 컬렉션에서 다시 실행했고(파싱 점검 27,629, 모집단 3,038) 결과는 PASS 4, FAIL 1, not_testable 0 이다. FAIL 은 RAN3-CR-CQ-005 로, lenient 정답 7개, k_min 1 에 서로 다른 TDoc 상위 10개의 lenient 적중이 0개다. PASS 4개 중 RAN3-CR-CQ-002, RAN3-CR-CQ-003 은 사후 수정(`amended_post_hoc`) CQ 다. CQ별 값은 [검증](../step3_validation.md)에 있다. LLM 평가는 다시 실행하지 않았다.

현재 파일로 다시 잰 Appendix A 값은 다음과 같고, 아래 원문 표의 값은 다시 파싱하기 전 기록이다. [P8-V01] 27,645(header 3,038 + body 24,607). [P8-V02] 12,436(매핑을 가진 CR 2,925/3,038, 그 CR 당 평균 4.25, 고유 sectionId 3,035). [P8-V03] 파서 입력 DOCX 3,102(전부 .docx)이며, 그중 CR 은 3,038이고 64개는 식별자 없는 TSG 직접 제출 문서다. 본문이 [P8-V03]을 CR 수로 쓰는 곳은 3,038로 읽는다. [P8-V04] 상한 초과 0(최대 tokenCount 6,496). [P8-V05] BAAI/bge-m3. 본문이 Appendix A 로 미루는 분포 가운데 전략은 CR 단위 A 58 · B 1,644 · C 1,292 · D 44, 본문 토큰 합계 37,146,777 · 본문 청크 평균 1,510이다. Heading·마커·토큰 구간 분포는 다시 재지 않았다. 토큰은 저장 출력의 tokenCount(임베딩 토크나이저) 기준이며, 파서 로그의 토큰 합계는 HARD_MAX 분할 전 글자 수 // 4 어림이라 이 값과 다르다.

5개 CQ 는 모두 필터 없는 기술 키워드 질문이며 `criteria_gold` 로 판정한다(정의는 [검증](../step3_validation.md)). 현재 검증기는 rerank 를 켜 두어(`use_rerank = True`) 후보 청크 최대 500개를 cross-encoder 로 다시 줄 세운 뒤 TDoc 마다 첫 자리만 남겨 서로 다른 TDoc 상위 10개를 만든다. 저장 결과는 `rerank_pool_size` 가 비어 있어 rerank 없이 Qdrant 묶음 검색(`tdocNumber` 로 묶고 묶음마다 청크 하나)으로 만든 것이다. RAN3-CR-CQ-002 와 RAN3-CR-CQ-003 은 결과 표본을 본 뒤 기준을 고쳐 `amended_post_hoc` 로 따로 보고한다. 과거 문서의 수동 검증은 근거를 확인하지 못해 현재 검증 사실로 쓰지 않는다. 낮은 점수의 원인과 여러 단계의 누적 PASS도 측정된 결론으로 쓰지 않는다. K-01은 전체 TDoc의 CR 노드 존재를 확인한다(Tdoc 라벨만 있는 노드는 찾은 것으로 세지 않는다). K-02는 같은 번호의 Spec 노드마다 행을 돌려 릴리스별 중복 집계가 된다. K-03은 set에서 최대 20개를 고르고 prefix fallback은 제한된 점만 읽는다. K-05는 `38.` Spec의 앞 최대 10개 CR을 표본으로 삼고, 표본이 하나 이상이며 모든 표본 CR에 `MODIFIES_SECTION` 관계가 있을 때 PASS다. K-01·K-02·K-04는 확인할 키가 하나 이상이며 모두 조회된 경우에, K-03은 설계 제외 후 확인할 절이 하나 이상이며 모두 조회된 경우에 PASS다. 특정 절과 변경 내용의 일치 검사로 보지 않는다.

---

# phase-8:  CR Vector DB 구축

## Step-0 배경

### 0.1 문제 정의

| 단계 | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-1 | CR 메타데이터 (제목, 회사, 릴리스, clausesAffected 등) | CR **변경 본문** 검색 불가 |
| Phase-4 | CR 온톨로지 (reasonForChange, modifiesSection 등 구조화) | **시맨틱 검색** 불가 (KG 쿼리만 지원) |
| Phase-6 | Tdoc 원문 시맨틱 검색 | **CR 본문** 특화 검색 불가 |
| Phase-7 | TS Section 본문 시맨틱 검색 | CR이 **왜, 어떻게** 변경했는지 검색 불가 |
| **Phase-8** | **CR 변경 본문 시맨틱 검색** | - |

> Phase-1(Tdoc 메타데이터)은 CR의 제목, 회사, 릴리스, clausesAffected 등 **구조 정보**만 저장한다. CR의 실제 변경 내용(reason, summary, 변경된 TS 본문)은 저장하지 않는다.
>
>
> Phase-6(Tdoc Vector DB)은 Tdoc 전반을 대상으로 하며, CR에 특화된 메타데이터(category, clauses affected, work item)를 활용하지 않는다.
>
> Phase-8은 CR의 변경 본문과 CR 고유 메타데이터를 Vector DB에 저장하여, "어떤 기술이 왜 변경되었는지"를 시맨틱 검색할 수 있게 한다.
>

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 → Phase-8 추가로 가능 |
| --- | --- |
| CR 제목/번호로 탐색 (Phase-1) | CR **변경 내용**으로 시맨틱 검색 (Phase-8 단독) |
| CR → Spec 연결 (Phase-1) | CR이 변경한 **구체적 TS 본문** 조회 (Phase-7+8 조합) |
| Tdoc 원문 검색 (Phase-6) | Work Item별 변경 이력 **집계 검색** (Phase-8 단독) |
| TS Section 본문 검색 (Phase-7) | "이 Section이 **왜** 이렇게 바뀌었는지" 역추적 (Phase-7+8 조합) |

### 0.3 전체 아키텍처

```
┌──────────────────────────────────────────────────────┐
│                      사용자 질문                       │
└──────────────────────────────────────────────────────┘
                          │
                          ▼
┌──────────────────────────────────────────────────────┐
│                LlamaIndex (Orchestrator)               │
└──────────────────────────────────────────────────────┘
                          │
          ┌───────────┬───┼───┬───────────┐
          ▼           ▼   ▼   ▼           ▼
┌──────────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│   Neo4j      │ │  Qdrant  │ │  Qdrant  │ │  Qdrant  │
│  (Phase-1~5) │ │ (Phase-6)│ │ (Phase-7)│ │ (Phase-8)│
│              │ │          │ │          │ │          │
│ Tdoc 메타 (1)│ │ Tdoc 원문│ │ TS 원문  │ │ CR 변경  │
│ Resolution(2)│ │ 시맨틱검색│ │ 시맨틱검색│ │ 본문검색 │
│ TS 구조 (3)  │ │          │ │          │ │          │
│ CR 구조 (4)  │ │ 연결 키: │ │ 연결 키: │ │ 연결 키: │
│ TR 구조 (5)  │ │ tdocNumber│ │ sectionId│ │ tdocNumber│
└──────────────┘ └──────────┘ └──────────┘ └──────────┘
         │                         │             │
         │                         │     CR→TS   │
         └── tdocNumber로 연결 ────┘─────────────┘
                              sectionId로 연결
```

### 0.4 전제 조건

> 본 Vector DB는 Phase-1~5 Knowledge Graph 및 Phase-7 TS Vector DB의 확장이다.
>
> - Phase-1 Tdoc/CR 메타데이터와 연결 (**tdocNumber** 키)
> - Phase-4 CR 온톨로지의 **modifiesSection** 관계 활용 (clausesAffected → Section 구조화)
> - Phase-7 TS Section Vector DB와 연결 (**clausesAffected → sectionId** 매핑)
> - Graph DB의 CR → Spec, CR → clausesAffected 관계 활용
> - Graph DB 데이터 없이도 기본 시맨틱 검색은 동작
>
> **Phase-4 CQ와의 관계**: Phase-4 온톨로지는 CR에 대한 15개 CQ(Competency Question)를 정의했다. 이 중 CQ1(변경 근거 — reasonForChange, summaryOfChange, consequencesIfNotApproved)과 CQ4(Phase 1-3 연계 — modifiesSection, modifiedByCR)는 Phase-8 시맨틱 검색으로 보완된다. CQ2(Cross-Spec 영향 — affectsCoreSpec/TestSpec/OMSpec)와 CQ3(CR Pack)은 KG 영역으로 Phase-8 Vector DB scope 밖이며, Graph DB 쿼리로 해결한다.
>

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-1 Tdoc 메타데이터 | 설계 시 필수 | tdocNumber 체계, CR 메타데이터 설계 |
| Phase-1 Neo4j 인스턴스 | 런타임 선택 | CR → Spec, clausesAffected 관계 조회. 없어도 기본 시맨틱 검색 동작 |
| Phase-7 TS Vector DB | 선택 | CR 변경 본문 ↔ TS Section 교차 검색 |
| Phase-3 TS 온톨로지 | 선택 | clausesAffected → sectionId 매핑 시 계층 구조 활용 |
| Phase-6 Tdoc Vector DB | 선택 | CR ↔ 일반 Tdoc 교차 검색 |
| Phase-2 Resolution | 선택 | Resolution → CR → 변경 내용 경로 |
| Phase-4 CR 온톨로지 | 선택 | modifiesSection/modifiedByCR 관계. clausesAffected → Section 구조화 연결의 기반 |
| Phase-5 | 없음 | 직접 의존성 없음 |

### 0.6 Phase-6, Phase-7과의 관계

Phase-8은 Phase-6(Tdoc), Phase-7(TS)과 동일한 기술 스택(Qdrant)을 사용하지만, 대상 문서의 성격이 다르다.

| 항목 | Phase-6 (Tdoc Vector DB) | Phase-7 (TS Vector DB) | Phase-8 (CR Vector DB) |
| --- | --- | --- | --- |
| 대상 문서 | Tdoc docx (Phase-1 Appendix A [P1-V01] 참조) | TS docx (Phase-3 §2.1 목록 참조) | CR docx ([P8-V03]건) |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) | 반정형 (CR form 헤더 + TS 변경 본문) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 Heading 계층 | CR form 테이블 + TS Heading 구조 |
| KG 연결 키 | tdocNumber | sectionId | tdocNumber |
| 고유 메타데이터 | 회의, 회사, 릴리스 | TS번호, 섹션번호, 레벨 | category, workItem, clausesAffected |
| VDB 대상 규모 | PoC: Phase-6 [P6-V01] 참조 | 전체: Phase-7 [P7-V05] 참조 | 전체: [P8-V01] 청크 |
| Qdrant 컬렉션 | 별도 | 별도 | 별도 |

> **Phase-6과의 차이**: Phase-6은 모든 Tdoc 유형을 다루지만, Phase-8은 CR에 특화된다. CR form 헤더(reason, summary, clauses affected)를 구조화 메타데이터로 활용하고, 변경 본문에서 TS Section 구조를 인식한다.
>
>
> **Phase-7과의 연결**: CR의 clausesAffected 필드와 Phase-7 sectionId를 매핑하면, "이 TS Section이 왜 이렇게 변경되었는지"를 CR 변경 본문에서 검색할 수 있다.
>

---

### 1. 용어 정의

Phase-8에서 사용하는 용어는 세 가지로 나뉜다.

### 기존 용어 (Phase-1/Phase-3에서 정의됨)

| 용어 | 정의 | 참조 |
| --- | --- | --- |
| **CR** | Change Request. TS 변경 요청 문서 | Phase-1 Tdoc.type = "CR" |
| **Tdoc** | Technical Document. 3GPP 회의 제출 문서 | Phase-1 Tdoc 클래스 |
| **tdocNumber** | Tdoc 고유 식별자 (예: R3-211263) | Phase-1 Tdoc.tdocNumber |
| **sectionId** | TS Section 고유 식별자 (예: 38.473-5.1.2.1) | Phase-3 Section.sectionId |
| **Section / Clause / clausesAffected** | 세 표기는 동일 개념의 다른 레이어이다. **Section** — 온톨로지 클래스명 (Phase-3 §3.1과 동일), **Clause** — 3GPP 공식 문서 용어 (CR form 필드명 "Clauses affected", CR 원문 텍스트의 `clause X.X.X` 표기), **clausesAffected** — Phase-1 계승 레거시 속성명 (CR.clausesAffected → Phase-4 modifiesSection OP의 원본 문자열). 본 Spec은 설명/클래스명은 "Section"으로 통일하고, CR form 헤더·원문 인용·레거시 속성명에서만 "Clause/clausesAffected"를 유지한다 | Phase-3 §3.1 용어 사전 |
| **Work Item** | 3GPP 작업 항목. CR을 기능별로 묶는 단위 | Phase-1 Tdoc.workItem |

### Phase-7 용어 (Phase-7에서 정의됨)

| 용어 | 정의 | 참조 |
| --- | --- | --- |
| **청크 (Chunk)** | 문서를 검색 단위로 나눈 조각 | Phase-7 Step-3 |
| **임베딩 (Embedding)** | 텍스트를 벡터로 변환한 것 | Phase-7 Step-0 |
| **시맨틱 검색** | 의미 기반 유사도 검색 | Phase-7 Step-0 |

### Phase-8 신규 용어

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| **CR form 헤더** | CR 문서 앞부분의 구조화된 메타데이터 테이블. Title, Source, Category, Reason, Summary, Clauses affected 등 포함 | 모든 CR 공통 |
| **변경 본문** | CR form 헤더 이후의 TS 변경 텍스트. 실제 TS에 반영되는 규격 내용 | TS Heading + 변경된 문단 |
| **Category** | CR 변경 유형. B(기능 추가), F(오류 수정), A(이전 릴리스 대응) 등 | B, F |
| **Cover sheet** | 동일 Work Item의 CR들을 묶어 TSG-RAN에 승인 요청하는 문서. Phase-4 온톨로지의 **CRPack** 클래스에 해당 | RP-251578 |
| **Change marking** | CR 본문에서 변경/삭제를 표시하는 revision marks (w:ins, w:del) | ins: 대부분, del: 일부 |
| **modifiesSection** | Phase-4 온톨로지에서 정의. CR이 수정하는 Section과의 구조화된 관계 (clausesAffected 문자열 → Section 노드 연결) | CR → Section(38.473-5.1.2.1) |

---

### 2. 데이터 소스 개요

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN3 소관 CR (Rel-15부터 19, [P8-V03]건) |
| 문서 형식 | docx (3GPP CR form 템플릿) |
| 회의 | RAN3#91부터 RAN3#130 (Phase-6/10과 동일) |
| 대상 TS (Core RAN3 38.4xx) | Phase-3 §2.1과 동일한 24개: 38.401, 38.410~38.415, 38.420~38.425, 38.455, 38.460~38.463, 38.470~38.475 |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, D, C |

### 2.1 대상 TS

Core 대상 TS는 Phase-3 §2.1과 동일한 **24개** (38.401, 38.410~38.415, 38.420~38.425, 38.455, 38.460~38.463, 38.470~38.475)이다. 실측 CR 원문에는 Core RAN3 범위 외에도 legacy LTE 36.xxx/37.xxx/29.413 등 소수가 등장하며 Parser는 이를 그대로 `specNumber` payload로 유지한다(CR 원문 헤더 기준). 자세한 TS별 CR 분포는 구현 산출물(`cr_list.csv`, Qdrant `WG CR Chunk VDB` payload)에서 확인한다.

> 38.423과 38.473가 CR의 대부분을 차지한다. 검색 품질에 가장 큰 영향을 미치는 TS이다.
>

### 2.2 Work Item 분포

> Work Item별 CR 분포는 구현 데이터(cr_list.csv)에서 확인한다.
>

### 2.3 토큰 분포

> CR 변경 본문은 Phase-7 TS Section(대부분 500 토큰 미만)에 비해 대체로 큰 문서이다.
>

### 2.4 CR 문서 공통 구조

모든 CR은 3GPP CR form 템플릿을 따르며 동일한 2-파트 구조를 갖는다.

```
┌─────────────────────────────────────────┐
│  Part 1: CR form 헤더 (구조화 테이블)      │
│  ┌─────────────────────────────────────┐ │
│  │ TS번호, CR번호, Rev, Version        │ │
│  │ Title, Source, Category, Release    │ │
│  │ Work Item, Date                    │ │
│  │ Reason for change                  │ │
│  │ Summary of change                  │ │
│  │ Consequences if not approved       │ │
│  │ Clauses affected                   │ │
│  │ Other specs affected               │ │
│  └─────────────────────────────────────┘ │
├─────────────────────────────────────────┤
│  Part 2: 변경 본문 (TS 텍스트)            │
│  ┌─────────────────────────────────────┐ │
│  │ --- unchanged text omitted ---      │ │
│  │ [Heading] 5.1.2.1 Resource alloc... │ │
│  │ 변경된 문단 (change marking 포함)    │ │
│  │ --- unchanged text omitted ---      │ │
│  │ [Heading] 5.1.3.2 Antenna port...  │ │
│  │ 변경된 문단                          │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

### 2.5 CR form 헤더 필드

| 필드 | 파싱 소스 | 예시 | 비고 |
| --- | --- | --- | --- |
| TS번호 | 파일명 | 38.473 | 파일명에서 추출 |
| CR번호 | 파일명 | CR0728r2 | 파일명에서 추출 |
| Rev | 파일명 | r1 또는 빈값 | 파일명에서 추출 |
| Tdoc번호 | 파일명 | R3-211263 | 파일명에서 추출 |
| Title | Portal 크롤링 | "Example: corrections to IAB definitions" | DOCX merged cell 이슈는 Portal 데이터로 보완 |
| Source | Portal 크롤링 | ZTE, Samsung, Huawei, Nokia | Portal wg_source |
| Category | Portal 크롤링 | F, A, B, D, C | Portal cr_category |
| Work Item | Portal 크롤링 | NR_IAB-Core | Portal work_items |
| Reason for change | DOCX 파싱 | "Example: NR IAB definitions need fuller coverage" | 커버리지: Phase-4 [P4-V07] 참조 |
| Summary of change | DOCX 파싱 | "Example: clarify when a BH RLC channel ID must be unique" | 커버리지: Phase-4 [P4-V07] 수준 |
| Clauses affected | DOCX 파싱 | "3.1, 8.3.1, 8.4.2" | 커버리지: Phase-4 [P4-V08] 참조 |
| Consequences if not approved | DOCX 파싱 | "Example: IAB nodes may behave differently" | Phase-4 CQ1-3 대응 |
| Other specs affected | DOCX 파싱 | Core: 38.423, Test: - | Phase-4 CQ2 대응 |
| Release | 파일명 | Rel-15부터 19 | 파일명에서 추출 |

> **CR form 파싱**: DOCX 직접 파싱 시 merged cell 구조로 Title/Source가 빈값일 수 있다. Portal 크롤링 데이터와 교차 보완하면 높은 커버리지를 확보 가능하다. Reason/Summary/Consequences 커버리지는 Phase-4 파싱 결과([P4-V07], [P4-V08])와 동등한 수준이다.
>

### 2.6 변경 본문 구조 특성

변경 본문은 다음 특성을 가진다 (보유 비율·평균 분포는 Appendix A 참조).

| 특성 | 비고 |
| --- | --- |
| Change marking (ins) | revision marks로 추가된 텍스트 표시 (대부분의 CR이 보유) |
| Change marking (del) | revision marks로 삭제된 텍스트 표시 (절반 이상 CR이 보유) |
| TS Heading 포함 | 변경 본문에 TS Section Heading 스타일이 있는 경우. 나머지는 Normal 스타일로 section 번호 기재 |
| "unchanged text omitted" 마커 | 변경 없는 부분 생략 표시 |
| 테이블 | CR form 테이블 + 본문 테이블 (보유 분포는 Appendix A 참조) |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 0 | 배경 | 왜 필요한가? | 문제 정의, 아키텍처, 의존성, 기초 분석 |
| Step 1 | 목표와 범위 | 검색 대상은 무엇인가? | 검색 시나리오, 포함/제외 범위 |
| Step 2 | 데이터 소스 | 문서 구조가 어떤가? | 문서 구조 분석, 특수 요소 처리 |
| Step 3 | 저장 구조 | 어떻게 저장할 건가? | 청크 단위, 메타데이터, KG 연결 키 |
| Step 4 | 검증 | 잘 되는지 어떻게 확인하나? | 테스트 시나리오, 성공 기준 |

---

### 4. 제약사항 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| 임베딩 모델 선택 | 구현 단계에서 결정 |
| Qdrant 설정/인덱스 구성 | 구현 단계에서 결정 |
| 청킹 알고리즘 코드 | 구현 단계에서 작성 |
| 성능 최적화 | 구현 이후 |
| RAN3 외 WG의 CR | Scope 한정 (RAN3 소관만) |
| Change marking 시각화 | 검색 기능에 집중. diff 렌더링은 구현 단계 |
| CR 간 버전 추적 (rev 체인) | 복잡도 증가, 향후 확장 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | CR 변경 본문 시맨틱 검색 + CR 고유 메타데이터 필터링 |
| 타겟 사용자 | 표준화 엔지니어, HW/SW 엔지니어, 전략/기획, IP/특허 |
| **대상 범위** | **RAN3 소관 Rel-15부터 19 CR ([P8-V03]건)** |
| 대상 TS (Core RAN3 38.4xx) | Phase-3 §2.1과 동일한 **24개** (§2.1 참조). 실측 CR 원문에는 legacy LTE 36.xxx/37.xxx/29.413 등 소수 등장 — Parser는 `specNumber` payload에 원문 그대로 보존 |
| 대상 회의 | RAN3#91부터 RAN3#130 (Phase-6/10과 동일) |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **표준화 엔지니어** | CR이 TS를 어떻게 변경했는지 파악 | "Handover 관련 38.473 변경 내용은?" |
| **HW/SW 엔지니어** | 특정 기술/기능의 도입 이유와 상세 변경 확인 | "F1AP IAB BAP address configuration이 왜 이렇게 정의됐는지?" |
| **전략/기획** | Work Item별 변경 현황과 영향 범위 파악 | "IAB에서 어떤 TS가 변경됐나?" |
| **IP/특허** | 특정 Section의 변경 근거/이력 역추적 | "38.473-5.2.1.1이 왜 변경됐는지 근거 찾아줘" |

---

### 1.3 검색 시나리오

### 시나리오 1: 기술 키워드로 CR 변경 내용 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 기술 키워드로 관련 CR 변경 본문을 검색 |
| **사용자** | 모든 사용자 |
| **검색 방식** | Vector 단독 |
| **KG 의존** | 없음 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "IAB BH RLC channel" | 38.473 CR0728r2 (NR_IAB-Core) 변경 본문 반환 |
| "Xn handover preparation" | 38.423 CR1056r1 (NR_IAB-Core) 변경 본문 반환 |
| "IAB BAP address configuration" | 38.473 CR0722, CR0838 (NR_IAB-Core) 변경 본문 반환 |

### 시나리오 2: Work Item별 변경 내용 집계 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Work Item에 속한 CR들의 변경 내용을 집계 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (workItem) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "IAB에서 NGAP 관련 변경" | workItem=NR_IAB-Core | 해당 WI의 CR 중 NGAP 관련 변경 본문 반환 |
| "Network Energy Saving 전체 변경 요약" | workItem=Netw_Energy_NR-Core | 해당 WI의 CR 변경 본문 반환 → LLM 요약 |
| "TEI19에서 X2AP 관련 변경" | workItem=TEI19 | 해당 WI의 CR 중 X2AP 관련 변경 본문 반환 |

### 시나리오 3: TS + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드로 CR 변경 본문 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (specNumber) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "Xn Setup procedure" | specNumber=38.423 | 38.423 CR 중 Xn Setup 관련 변경 본문 반환 |
| "F1AP UE Context Setup" | specNumber=38.473 | 38.473 CR 중 UE Context Setup 관련 변경 본문 반환 |
| "Initial UE Message" | specNumber=38.413 | 38.413 CR 중 NGAP Initial UE Message 관련 변경 본문 반환 |

### 시나리오 4: Category별 변경 내용 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 기능 도입(B) 또는 오류 수정(F)별로 CR 변경 내용 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (category) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "Rel-19에서 새로 도입된 IAB routing 기능" | category=B | Cat B CR 중 IAB 관련 변경 본문 반환 |
| "mobility 관련 오류 수정 내역" | category=F | Cat F CR 중 mobility 관련 변경 본문 반환 |

> **B→F 패턴**: 8개 Work Item에서 RAN3#121(Cat B, 기능 도입) → RAN3#122(Cat F, 오류 수정)의 명확한 패턴이 관찰된다. Category + Meeting 필터 조합으로 "도입 시점 vs 수정 시점" 변경을 분리할 수 있다.
>

### 시나리오 5: CR → TS Section 역추적

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS Section이 왜 변경되었는지, 어떤 CR에 의해 변경되었는지 역추적 |
| **사용자** | IP/특허, 표준화 엔지니어 |
| **검색 방식** | 메타데이터 필터 (clausesAffected) → Vector |
| **KG 의존** | 선택 (Phase-3 Section 계층 + Phase-4 modifiesSection/modifiedByCR 활용 시 정밀도 향상) |

| 질문 예시 | 검색 경로 | 기대 결과 |
| --- | --- | --- |
| "38.473-8.3.1이 왜 변경됐나?" | clausesAffected에 8.3.1 포함 CR 필터 → 해당 CR들의 reason + 변경 본문 반환 | CR0728r2 (NR_IAB-Core), CR0285r17 (NR_IAB-Core), CR0772r1 (NR_IAB-Core) 등 — UE Context 절차 관련 |
| "38.423-Xn handover 관련 변경 이력" | clausesAffected에 handover 절차 포함 CR 필터 → 변경 본문 반환 | CR1056r1, CR1057r1 (NR_IAB-Core): IAB Xn handover 관련 변경 |

> **clausesAffected 매핑**: CR에서 파싱된 affected clauses 수는 [P8-V02] 참조. 이를 Phase-7 sectionId 형식({specNumber}-{clause})으로 매핑하면, "이 TS Section을 변경한 CR" 역추적이 가능하다. 이는 Phase-4 온톨로지의 modifiesSection Object Property를 Vector DB 메타데이터로 구현한 것이다.
>

### 시나리오 6: CR ↔ TS Section 교차 시맨틱 검색 (Cross-DB)

| 항목 | 내용 |
| --- | --- |
| **설명** | CR 변경 본문과 유사한 TS Section 검색, 또는 TS Section과 유사한 CR 변경 내용 검색 |
| **사용자** | 표준화 엔지니어, IP/특허 |
| **검색 방식** | Vector ↔ Vector (Phase-7 ↔ Phase-8) |
| **KG 의존** | 없음 (임베딩 유사도 기반). 단, Phase-7 Qdrant 필요 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 CR이 변경한 내용이 현재 TS에 어떻게 반영되어 있나?" | CR 변경 본문 임베딩 → Phase-7 Qdrant에서 유사 TS Section 검색 |
| "38.473-5.1.2.1의 현재 내용과 관련된 CR 변경 이력" | TS Section 본문 임베딩 → Phase-8 Qdrant에서 유사 CR 변경 본문 검색 |

> 시나리오 6 전제: Phase-7과 Phase-8이 동일한 임베딩 모델을 사용하여 벡터 공간이 호환되어야 한다.
>

### 시나리오 7: Reason/Summary 기반 변경 목적 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | CR form 헤더의 Reason/Summary/Consequences 필드를 활용한 변경 목적/동기 검색. Phase-4 CQ1(변경 근거 분석) 대응 |
| **사용자** | 모든 사용자 |
| **검색 방식** | Vector (Reason/Summary/Consequences 텍스트 대상) |
| **KG 의존** | 없음 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "IAB inter-donor DU re-routing 도입 이유" | CR0910r1 (NR_IAB_enh-Core) reason/summary 반환 |
| "X2AP rapporteur correction 배경" | CR1817r1 (TEI19) reason/summary 반환 |
| "Network Energy Saving을 도입한 변경 목적" | CR1129r11 (Netw_Energy_NR-Core) reason/summary 반환 |

> Reason/Summary/Consequences는 CR form 헤더에서 추출된 구조화 텍스트이다 (Phase-4 CR.reasonForChange, CR.summaryOfChange, CR.consequencesIfNotApproved). 변경 본문(Part 2)과 별도로 임베딩하면, "왜 변경했는지" 검색 정밀도가 향상된다. Step-3에서 청크 설계 시 이들의 저장 방식(별도 청크 vs 메타데이터 vs 변경 본문에 병합)을 결정한다.
>

---

### 1.4 시나리오 요약

| 시나리오 | 검색 방식 | KG 의존 | Phase-7 의존 | 우선순위 |
| --- | --- | --- | --- | --- |
| 1. 기술 키워드 → CR | Vector 단독 | 없음 | 없음 | 높음 |
| 2. Work Item별 집계 | Vector + 메타 필터 | 없음 | 없음 | 높음 |
| 3. TS + 키워드 조합 | Vector + 메타 필터 | 없음 | 없음 | 높음 |
| 4. Category별 검색 | Vector + 메타 필터 | 없음 | 없음 | 높음 |
| 5. CR → TS Section 역추적 | 메타 필터 → Vector | 선택 (Phase-3+4) | 없음 | 중간 |
| 6. CR ↔ TS 교차 검색 | Vector ↔ Vector | 없음 | Phase-7 필수 | 낮음 |
| 7. Reason/Summary/Consequences 검색 | Vector 단독 | 없음 | 없음 | 높음 |

> **우선순위 기준**: 높음 = Phase-8 단독 동작, 가장 빈번한 사용. 중간 = 메타데이터 매핑 필요. 낮음 = 다른 Vector DB 필요, 추가 전제 조건 있음.
>

---

### 1.5 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 | 비고 |
| --- | --- | --- |
| CR form 헤더 텍스트 | Reason, Summary, Consequences, Title 등 | 구조화 메타데이터 + 검색 대상. Phase-4 CQ1 대응 |
| 변경 본문 텍스트 | CR form 이후의 TS 변경 텍스트 (change marking 포함) | 핵심 검색 대상 |
| 테이블 내 텍스트 | 변경 본문의 테이블 셀 텍스트 | 해당 청크에 포함 |
| Change marking 텍스트 | w:ins (추가), w:del (삭제) 텍스트 모두 | ins + del 모두 추출하여 검색 대상에 포함 |
| Cover sheet 메타데이터 | RP 번호 (crPackId), 승인 회의 (tsgMeeting), Work Item 묶음 | 메타데이터로 활용. Phase-4 CRPack 클래스 대응 |
| clausesAffected | CR이 변경한 TS Section 번호 목록 | 메타데이터 필터 + Phase-7 연결 키. Phase-4 modifiesSection 대응 |
| Other specs affected | Core/Test/O&M Spec 영향 정보 | 메타데이터로 저장. Phase-4 CQ2 (affectsCoreSpec 등) 대응 |
| 수식 | 수식 글(선형 표기)과 수식 설명 문맥 | 문단 · 표 칸의 제자리에 포함. 지운 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |

### 제외 (Out of Scope)

| 항목 | 이유 | 비고 |
| --- | --- | --- |
| 이미지/그림 바이너리 | 텍스트 추출 불가 |  |
| CR form 템플릿 텍스트 | CR 유형을 고르는 방법 등 안내 문구 | 검색 노이즈 |
| "unchanged text omitted" 마커 | 변경 없는 부분 표시용 | 검색 가치 없음 |
| 변경 추적 표시 없는 절 | 표시가 있는 CR 에서 옮겨 적은 표준 글 | 아래 주의 |
| Change History 테이블 | CR form 하단 이력 테이블 | 메타데이터로 이미 파싱 |
| RAN3 외 WG CR | Scope 한정 | 향후 확장 가능 |
| Cross-Spec 영향 관계 시맨틱 검색 | Phase-4 CQ2 (affectsCoreSpec/TestSpec/OMSpec)는 KG 쿼리로 해결 | Other specs affected는 메타데이터로 저장하되, 시맨틱 검색 대상은 아님 |

> 주의: 변경 추적 표시(삽입 · 삭제 · 이동 · 서식 변경)가 하나라도 있는 CR 에서 표시가 없는 절은 바뀐 자리를 찾기 쉽게 옮겨 적은 표준 글이고 그 CR 이 바꾼 글이 아니므로 Strategy C 본문 청크로 만들지 않는다(`cr_revision_marks`). 표시가 하나도 없는 CR 은 모든 절을, 표시가 있는 CR 에서도 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 글자에 밑줄 · 취소선을 직접 건 절(변경 추적 없이 손으로 적은 고침)은 남긴다. 첫 제목 앞 글은 늘 남기고 Strategy B · D 는 그대로다. 글자 색과 형광 강조는 판정에 쓰지 않는다(색은 ASN.1 · 참조 글에 늘 붙고, 형광 강조는 생략 표지에 붙는다). 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별(tdocNumber · specNumber · 절 번호)로 남고, 청크 파일 metadata 의 같은 이름 칸에는 뺀 절 수가 남는다.
>
> 근거: 이 WG CR 무작위 60 건 표본에서 20 건이 1,441 절을 뺐다. 뺀 절은 옮겨 적은 절 · 제목만 있는 상위 절 · 변경 표지였고, 제목 서식을 단 바뀌지 않은 ASN.1 줄(`R3-181491`)도 함께 빠진다.

---

### 1.6 KG 연동 패턴

| 패턴 | 설명 | 시나리오 |
| --- | --- | --- |
| **Vector 단독** | KG 없이 시맨틱 검색만으로 동작 | 1, 7 |
| **Vector + 메타 필터** | Qdrant 메타데이터 필터로 범위 한정 후 시맨틱 검색 | 2, 3, 4 |
| **메타 필터 → Vector** | clausesAffected로 CR 특정 후 변경 본문 조회. Phase-4 modifiesSection의 VDB 구현 | 5 |
| **Vector ↔ Vector** | Phase-7 Qdrant ↔ Phase-8 Qdrant 교차 검색 | 6 |
| **Vector → KG** | 시맨틱 검색 후 KG에서 CR 메타데이터(회사, 회의, 릴리스) 보강 | 모든 시나리오 (결과 보강) |

---

### 1.7 Phase-7 검색 시나리오와의 관계

| Phase-7 시나리오 | Phase-8 대응 | 비고 |
| --- | --- | --- |
| 1. 기술 키워드 → TS Section | 시나리오 1: 기술 키워드 → CR 변경 본문 | 동일 키워드로 두 DB 모두 검색 가능 |
| 2. TS + 키워드 조합 | 시나리오 3: TS + 키워드 조합 | 동일 구조, 대상만 TS→CR |
| 3. Section 계층 + 본문 | 직접 대응 없음 | CR에는 계층 구조 없음 |
| 4. TS 간 참조 연관 | 직접 대응 없음 | CR에는 참조 관계 없음 |
| 5. Tdoc ↔ TS 교차 | 시나리오 6: CR ↔ TS 교차 | Phase-8은 CR에 특화된 Cross-DB |
| 6. CR → TS 변경 내용 | 시나리오 5: CR → TS Section 역추적 | Phase-8은 "CR 변경 본문" 자체를 반환 |
| 7. 시맨틱 검색 | 시나리오 1, 7에 포함 |  |

> **핵심 차이**: Phase-7은 "현재 TS가 무엇을 말하는지", Phase-8은 "왜, 어떻게 변경되었는지". Phase-7+8 조합으로 "현재 내용 + 변경 근거"를 함께 제공할 수 있다.
>

---

### 1.8 Phase-6 검색 시나리오와의 관계

| Phase-6 시나리오 | Phase-8 대응 | 비고 |
| --- | --- | --- |
| 1. 기술 키워드 → Tdoc | 시나리오 1: 기술 키워드 → CR | Phase-8은 CR에 특화 + CR 고유 메타 활용 |
| 2. 회사 + 기술 → Tdoc | 시나리오 2~4: 메타 필터 + 키워드 | Phase-8은 workItem, category 등 CR 고유 필터 |
| 3. Resolution → Tdoc | 직접 대응 없음 | Resolution은 Phase-8 scope 밖. Phase-2 → Phase-6 경로 유지 |
| 4. Spec 조항 → Tdoc | 시나리오 5: CR → TS Section 역추적 | 방향이 반대: Phase-6은 "조항 → Tdoc", Phase-8은 "조항 → CR 변경 본문" |
| 5. 시맨틱 검색 | 시나리오 1, 7 |  |

> **Phase-6과의 관계**: Phase-6은 모든 Tdoc(Phase-1 [P1-V01] 참조)을 대상으로 범용 검색. Phase-8은 CR에 특화되어 category, workItem, clausesAffected 등 CR 고유 메타데이터를 활용한 정밀 검색을 제공한다. Phase-6에서 CR을 검색할 수도 있지만, CR form 헤더의 구조화 정보와 Phase-7 sectionId 연결은 Phase-8에서만 가능하다.
>

---

### 1.9 설계 결정 노트

### 1.9.1 Reason/Summary/Consequences의 저장 방식

| 항목 | 내용 |
| --- | --- |
| **결정** | Step-3에서 최종 결정. 세 가지 옵션 비교 후 선택 |
| **옵션 A** | 별도 청크: Reason+Summary+Consequences를 독립 청크로 저장 (시나리오 7 특화) |
| **옵션 B** | 변경 본문 청크에 prepend: 각 청크 앞에 Reason/Summary/Consequences 텍스트 병합 |
| **옵션 C** | 메타데이터 필드: Qdrant 메타데이터에 문자열로 저장 (필터링만, 시맨틱 검색 불가) |
| **근거** | Reason/Summary/Consequences는 평균 1~2문장으로 짧아서 단독 임베딩 시 정보 밀도가 낮을 수 있음. 변경 본문과의 문맥적 연결도 중요 |
| **Phase-4 매핑** | reasonForChange, summaryOfChange, consequencesIfNotApproved (CQ1-1, CQ1-2, CQ1-3) |

### 1.9.2 Change marking (ins/del) 처리 방식

| 항목 | 내용 |
| --- | --- |
| **결정** | ins + del 텍스트 모두 추출하여 검색 대상에 포함 |
| **읽는 방식** | 변경 본문 문단과 표 칸 문단은 `docx_text.chunk_text(deleted=MARK)` 로 읽는다. 들어간 글(`w:ins`)은 그대로 넣고, 지운 글(`w:del`)은 `[DEL]…[/DEL]` 로 감싸 제자리에 넣는다. 지운 글 안의 수식도 같은 표지 안에 든다 |
| **지운 표 행** | 행 지움 표시(`w:trPr/w:del`)가 있는 행은 칸 글 전체를 `[DEL]…[/DEL]` 로 한 번 감싼다(`docx_text.table_rows(deleted=MARK)`) |
| **제목** | 절 제목은 지운 글과 수식을 빼고 읽는다. 그렇게 읽어 빈 제목(CR 이 통째로 지운 절)이면 지운 글까지 읽는다 |
| **근거** | del 텍스트는 "이전에 어떤 내용이었는지" 검색할 때 가치가 있음. ins만 추출하면 변경의 전후 맥락이 소실됨 |
| **trade-off** | del 포함 시 청크 크기 증가. [P8-V03]건 규모에서도 CR당 변경 본문은 소규모이므로 영향 제한적 |
| **메타데이터** | 블록별 changeType(ins/del/unchanged) 필드는 두지 않는다. 지운 글은 청크 본문의 `[DEL]…[/DEL]` 표지로 구분한다 |

### 1.9.3 시나리오 6 (Cross-DB) 우선순위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 우선순위 "낮음"으로 설정 |
| **근거** | Phase-7과 동일 임베딩 모델 사용이 전제. Phase-7 + Phase-8 모두 구현 완료 후에야 검증 가능 |
| **trade-off** | CR ↔ TS 연결이 핵심 사용 사례이나, 시나리오 5(clausesAffected 기반)로 메타데이터 수준에서 먼저 해결 가능 |

### 1.9.4 Cover sheet의 활용 범위

| 항목 | 내용 |
| --- | --- |
| **결정** | 메타데이터로만 활용, 별도 청크 생성 안 함 |
| **근거** | Cover sheet는 CR 목록 테이블이며, 개별 CR의 메타데이터(RP번호, Work Item, 승인 회의)를 보완하는 용도. 검색 대상으로서의 독립 가치 없음 |

### 1.9.5 Core 범위 밖 CR의 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | CR 원문의 규격 번호를 `specNumber` payload에 보존하고, 규격별 필터로 검색 범위를 구분한다 |
| **근거** | §0과 §1의 대상 범위처럼 legacy LTE 등 Core RAN3 TS 목록 밖의 CR도 파싱 대상이다. Phase-7 연결은 대응하는 규격·절이 해당 TS 컬렉션에 존재하는지 별도로 확인한다 |

### 1.9.6 Phase-4 CQ와의 역할 분담

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-4 CQ 15개 중 Phase-8이 시맨틱 검색으로 보완하는 범위를 명확히 구분 |
| **CQ1 (변경 근거)** | Phase-8 시나리오 7로 시맨틱 검색 지원. KG에서는 exact match만 가능하던 reason/summary/consequences를 의미 기반으로 검색 |
| **CQ2 (Cross-Spec)** | Phase-8 scope 밖. Other specs affected 정보는 메타데이터로 저장하되 검색은 KG 쿼리 (affectsCoreSpec 등) |
| **CQ3 (CR Pack)** | Phase-8 scope 밖. Cover sheet(CRPack) 정보는 메타데이터(crPackId, tsgMeeting)로 저장. 검색은 KG 쿼리 |
| **CQ4 (연계 분석)** | 시나리오 5, 6으로 부분 지원. CQ4-1(Section→CR 변경 이유)은 clausesAffected 필터 + reason 검색. CQ4-3(WI→Section→변경 이유)은 workItem 필터 + clausesAffected 조합 |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN3 소관 CR (Rel-15부터 19, [P8-V03]건) |
| 문서 형식 | docx (3GPP CR form 템플릿) |
| 버전 | 단일 버전 (최종 승인본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

---

### 2.2 CR 문서 공통 구조

모든 CR은 3GPP CR form 템플릿을 따르며 동일한 2-파트 구조를 갖는다.

```
┌─────────────────────────────────────────┐
│  Part 1: CR form 헤더 (구조화 테이블)      │
│  ┌─────────────────────────────────────┐ │
│  │ TS번호, CR번호, Rev, Version        │ │
│  │ Title, Source, Category, Release    │ │
│  │ Work Item, Date                    │ │
│  │ Reason for change                  │ │
│  │ Summary of change                  │ │
│  │ Consequences if not approved       │ │
│  │ Clauses affected                   │ │
│  │ Other specs affected               │ │
│  └─────────────────────────────────────┘ │
│  테이블 수: 3~4개 (CR별 상이)            │
├─────────────────────────────────────────┤
│  Part 2: 변경 본문 (TS 텍스트)            │
│  ┌─────────────────────────────────────┐ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.1.2.1 Resource alloc... │ │
│  │ 변경된 문단 (change marking 포함)    │ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.1.3.2 Antenna port...  │ │
│  │ 변경된 문단                          │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

### Part 1 → Part 2 분리점

Part 1과 Part 2의 경계는 다음 분리 유형으로 감지된다.

| 분리 유형 | 설명 |
| --- | --- |
| unchanged/omitted 마커 | "--- unchanged text omitted ---" 등으로 시작 |
| TS Heading | 변경 본문이 바로 Heading 스타일로 시작 |
| 미탐지 | 본문 극소형 (단일 CR 사례 가능) |

> Part 1과 Part 2의 경계는 "마지막 CR form 테이블 이후 첫 비어있지 않은 문단"으로 안정적으로 감지할 수 있다. 분리 유형별 CR 분포는 Appendix A 참조.
>

---

### 2.3 Part 1: CR form 헤더 필드

Step-0 §2.5 참조. 필드별 파싱 소스와 커버리지는 동일하다.

> **Reason/Summary/Consequences**: 짧지만 "왜 변경했는지"에 대한 핵심 정보를 담고 있다 (Phase-4 CQ1 대응).
>
>
> **Other specs affected**: 메타데이터로 저장하되 시맨틱 검색 대상에서 제외한다 (Step-0에서 결정).
>

---

### 2.4 Part 2: 변경 본문 구조

### 2.4.1 Heading 구조

CR 변경 본문의 Heading 구조는 다음 특성을 가진다 (분포 실측은 Appendix A 참조).

- 다수 CR은 Heading을 보유하지만 일부 CR은 Heading 없이 Normal 스타일만으로 구성된다 (보유율은 Appendix A 참조).
- Heading 보유 CR은 평균 수 개의 Heading을 가지며, Heading 수는 CR마다 0건부터 수십 건까지 분포한다.
- Heading 레벨은 1~6까지 사용되며, 중간 레벨(3~4)이 가장 많다 (레벨별 분포는 Appendix A 참조).

> **참고**: Heading 레벨별 수량은 정밀 파싱 기준이다. 청크 전략 분류(§2.9)에서 사용하는 heading_count는 이 기준이다.
>

> **Phase-7과의 차이**: Phase-7 TS 문서는 Heading 계층이 완전하고 모든 Section에 Heading이 있다. Phase-8 CR 변경 본문은 변경 부분만 발췌하므로 Heading이 불완전하거나 없을 수 있다. Heading 없는 CR에 대해서는 별도 청크 전략이 필요하다.
>

### 2.4.2 Heading 없는 CR 대표 사례 (Rel-19 7건, RAN3 실측)

| TS | CR (TDoc) | 토큰 (추정) | Work Item | 스타일 특성 |
| --- | --- | --- | --- | --- |
| 38.401 | CR0428r7 (R3-253946) | ~1,925 | NR_Mob_enh2-Core | Normal만 사용 |
| 38.401 | CR0462r6 (R3-256005) | ~3,562 | NR_Mob_Ph4-Core | Normal + B1 |
| 38.401 | CR0463r6 (R3-256011) | ~3,764 | NR_SL_relay_multihop-Core | Normal + B1/TH |
| 38.423 | CR1438r1 (R3-250780) | ~5,566 | NR_IAB_enh-Core | Normal + B1 |
| 38.423 | CR1440r2 (R3-250880) | ~7,330 | NR_SON_MDT-Core, TEI18 | Normal + B1/B2 |
| **38.473** | **CR1592r3 (R3-258750)** | **~6,332** | **NR_pos_enh2-Core** | **Normal만 사용** |
| 38.473 | CR1591r2 (R3-258076) | ~6,268 | NR_pos_enh2-Core | Normal만 사용 |

> **대표 CR (CR1592r3)**: Heading 없이 Normal 스타일만으로 대형 본문 (토큰 — Appendix A). Section 단위 분할이 불가능하므로 토큰 기반 분할이 필수이다. Rel-19 RAN3 strategy=D는 38.401과 38.423에 집중 (이전 RAN1 sed 잔존: 38.413/38.473은 RAN3 실측에 없음).
>

---

### 2.5 변경 본문 토큰 분포

### 2.5.1 TS별 토큰 규모

TS별 CR 수·토큰 합계·CR당 평균/min/max 분포는 Appendix A 참조. 38.473(F1AP)가 토큰의 대부분을 차지하며, 38.413(NGAP), 38.423(XnAP)과 합하면 검색 품질의 핵심이다. RAN3 CR은 인터페이스 프로토콜 TS(38.4xx)에 집중되며 일부 CR은 단일 본문이 매우 커 분할 전략의 주된 대상이 된다.

### 2.5.2 CR 크기 분포

CR 변경 본문은 짧은 헤더 전용부터 50K+ 거대 본문까지 길이가 분포한다. 대형 CR이 전체 토큰의 대부분을 차지하며, 이들에 대한 분할 전략이 검색 품질을 좌우한다. 구간별 CR 수·토큰 합계 실측은 Appendix A 참조.

---

### 2.6 Change marking 분포

변경 본문 구조 특성은 Step-0 §2.6 참조.

> **핵심 관찰**: unchanged 텍스트가 대부분이다. CR 변경 본문은 "변경 부분 + 전후 맥락"으로 구성되며, ins가 소수, del은 극소수이다.
>
>
> **Step-1 결정 검증**: ins + del 모두 포함하기로 한 결정은 적절하다. del 포함 시 추가 토큰은 극소량이며, "이전에 어떤 내용이었는지" 검색 시 가치가 있다.
>

---

### 2.7 unchanged/next change 마커

다수 CR이 unchanged/next change 마커를 보유한다. 마커 패턴은 "omitted" 포함이 다수, "unchanged" 포함이 소수이다. 마커 보유 비율과 패턴별 분포는 Appendix A 참조.

> 마커는 변경 본문에서 "이 부분은 기존과 동일" 또는 "다음 변경 시작"을 나타낸다. Step-1에서 마커를 제외 대상으로 결정했다. 마커 자체는 검색 가치가 없지만, **Section 경계 감지의 보조 신호**로 활용할 수 있다 (Step-3에서 결정).
>

| 항목 | 내용 |
| --- | --- |
| **결정** | 바뀐 자리의 시작 · 끝 · 생략을 알리는 변경 표지(「<End of modified section 1>」 · 「<< Unchanged sections omitted >>」 등)는 변경 본문 청크에 넣지 않는다. 문단, 문단에 고정된 글상자 글, 표 행에 같은 판정(`_is_change_marker`)을 건다 |
| **판정 규칙** | RAN1 Phase-8 파서와 같은 규칙이다(대시 규칙 · 낱말 규칙 · 동반 단어 · 붙여 쓴 낱말 · 절 번호 · `omit` · 본문으로 두는 꼴 · 표 행). 규칙 전문은 [RAN1 CR Spec](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 에 있다 |

---

### 2.8 특수 요소 처리

| 요소 | Vector DB용 처리 |
| --- | --- |
| **수식 (OMML · 수식 개체)** | ✅ 선형 표기 글로 바꿔 제자리에 포함. 지운 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |
| **이미지** | ❌ 바이너리 제외 |
| **본문 테이블** | ✅ 셀 텍스트 추출 → 해당 청크에 포함 |
| **CR form 테이블** | ❌ Part 1 영역. 메타데이터로 별도 파싱 |

> 수식 수는 §2.8.1, 나머지 요소별 수량과 보유 CR 분포는 Appendix A 참조. 본문 테이블은 일부 CR에만 등장하지만 셀 텍스트가 변경 의미를 담고 있어 청크에 포함한다. CR form 테이블은 모든 CR이 보유한다 (Part 1 영역).

### 2.8.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 지운 수식 | 변경 표시 `w:del` 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 넣는다 (§1.9.2) |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 절 제목 | 제목의 수식은 넣지 않는다 (§1.9.2) |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 변경 본문 청크의 제자리에 넣는다(`docx_text.chunk_text(deleted=MARK)`). 지운 변경 표시 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 든다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 고르는 CR 문서 3,091 개(`collect_cr_files`)를 경로 글자 순으로 늘어놓고 10 개마다 하나씩 고른 300 개를 쟀다. 6 개 문서에 수식이 있다. 지우지 않은 수식 23 개(OMML 10 · 수식 개체 13) 가운데 20 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 20 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 6 개 가운데 6 개(100%)가 수식에만 나온다(38.473 CR1667r1 (Rel-19, R3-258835) 는 수식 6 개, 식별자 2 개 가운데 2 개). 표본에는 지운 변경 표시 안의 수식이 없었다. 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 청크를 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 CR 양식 표와 변경 본문 밖 글의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

### 2.8.2 테이블 처리

| 구분 | 수량 | 처리 |
| --- | --- | --- |
| CR form 테이블 | 8,284개 | Part 1 파싱 대상. 메타데이터 추출 |
| 본문 테이블 | 5,206개 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| 테이블 캡션 | 미측정 | 캡션 텍스트 → 해당 청크에 포함 |

> CR 본문 테이블은 주로 파라미터 표, 조건 표 등이며, Phase-7 TS 문서의 테이블과 동일한 형식이다. 셀 텍스트를 추출하여 해당 Section의 청크에 포함한다.
>

---

### 2.9 청크 전략 분류 (예비)

분석 결과를 종합하면, CR은 4가지 청크 전략으로 분류된다.

| 전략 | 기준 |
| --- | --- |
| **A. 헤더 전용** | body 극소형 (헤더만) |
| **B. 단일 청크** | body 일반 (단일 청크 가능) |
| **C. Section 분할** | Heading 다수 (Section 단위 분할) |
| **D. 토큰 기반 분할** | Heading 미보유·소수 + body 대형 |

> 전략별 CR 수·대표 CR은 Appendix A 참조.

> **전략 A**: 변경 본문 청크는 만들지 않는다. 짧은 본문은 헤더 청크 텍스트 끝에 붙여 Reason/Summary/Consequences 와 함께 검색한다(§3.7).
>
>
> **전략 B**: CR 전체를 1개 청크로 저장. 분할 불필요.
>
> **전략 C**: 변경 본문의 Heading을 기준으로 Section 단위 분할. Phase-7과 유사한 접근.
>
> **전략 D**: Heading이 없거나 1개뿐인데 본문이 큰 경우. 토큰 기반 또는 마커("next change") 기반 분할 필요. CR0728r2(NR_IAB-Core)가 대표적.
>
> Step-3에서 각 전략의 상세 설계(청크 크기, 오버랩, 메타데이터)를 결정한다.
>

---

### 2.10 TS별 CR 문서 특성 요약

| TS | 주요 특성 | 청크 고려사항 |
| --- | --- | --- |
| **38.473** | F1AP. CU/DU 분할 인터페이스. 토큰 비중 최대 | 대형 CR 다수. 검색 빈도 최고 |
| **38.423** | XnAP. NG-RAN 노드 간 제어 절차 | Section 분할 중심 |
| **38.413** | NGAP. NG 인터페이스 절차/IE 정의. Heading 없는 CR 비율 높음 | 토큰 기반 분할 필요 비율 높음 |
| **38.401** | NG-RAN 아키텍처/절차 개요 | 대부분 단일 청크 또는 소규모 Section 분할 |
| **38.460** | E1 general aspects (gNB-CU-CP/UP 분리) | Section 분할 |
| **38.461** | E1 layer 1 (signalling transport L1) | E1 메타데이터 |
| **38.455** | NRPPa (NR Positioning Protocol A) | 대부분 단일 청크 |
| **38.462** | E1 signalling transport | E1 메타데이터 |
| **38.410** | NG general aspects | 대부분 단일 청크 |
| **기타 (7개 TS)** | 소규모 (38.420/425/463/470 등) | 대부분 단일 청크 |

> TS별 CR 수·토큰 합계 분포는 Appendix A 참조.

---

### 2.11 Phase-4 온톨로지 매핑

Step-2 분석 결과를 Phase-4 CR 온톨로지 속성과 매핑한다.

| Phase-4 속성 | Phase-8 데이터 소스 | Step-2 분석 결과 | 처리 |
| --- | --- | --- | --- |
| reasonForChange (DP) | CR form "Reason for change" | 커버리지: [P4-V07] 참조 | 검색 대상 텍스트 |
| summaryOfChange (DP) | CR form "Summary of change" | 커버리지: [P4-V07] 수준 | 검색 대상 텍스트 |
| consequencesIfNotApproved (DP) | CR form "Consequences..." | 커버리지: [P4-V07] 수준 | 검색 대상 텍스트 |
| modifiesSection (OP) | clausesAffected → sectionId | [P8-V02] | Qdrant 메타데이터 배열 |
| belongsToCRPack (OP) | Cover sheet → CRPack | Cover sheet에서 추출 | Qdrant 메타데이터 |
| affectsCoreSpec (OP) | "Other specs affected" | 일부 CR만 해당 | 메타데이터 저장 (검색 대상 아님) |

---

### 2.12 Phase-7과의 구조 비교

| 항목 | Phase-7 (TS) | Phase-8 (CR) | 차이 원인 |
| --- | --- | --- | --- |
| 문서 수 | Phase-3 §2.1 목록 참조 | [P8-V03] | CR은 기능별 개별 문서 |
| 총 토큰 | Phase-7 Appendix A 참조 | Phase-8 §2.5 스냅샷 참조 | CR은 변경 부분만 포함하지만 건수가 많음 |
| Heading 완전성 | 정의상 100% (모든 Section) | Phase-8 §2.4 스냅샷 참조 | CR은 발췌본이므로 Heading 불완전 |
| 컨테이너 섹션 | [P7-V03] | 해당 없음 | CR에는 빈 구조 섹션 없음 |
| Section당 토큰 | Phase-7 §2.4 참조 | Phase-8 §2.5 스냅샷 참조 | CR은 관련 내용을 뭉쳐서 기술 |
| 특수 요소 (수식) | 24개 TS 가운데 4개에 수식 22 개 (Phase-7 §2.6.4) | 표본 CR 300 개 가운데 6 개에 수식 23 개 (§2.8.1) | - |
| Change marking | 없음 | unchanged + ins + del (§2.7 스냅샷 참조) | CR 고유 특성 |

---

## Step-3 저장 구조

---

### 3.1 청크 단위

### 3.1.1 기본 원칙

| 항목 | 내용 |
| --- | --- |
| **2-청크 구조** | 모든 CR은 **헤더 청크** + **본문 청크**로 분리 저장 |
| **헤더 청크** | Reason + Summary + Consequences 결합 텍스트. CR당 1개 |
| **본문 청크** | 변경 본문 (Part 2) 텍스트. Section 또는 토큰 기반으로 1~N개 |
| **근거** | 시나리오 7(변경 목적 검색)과 시나리오 1~6(변경 내용 검색)의 검색 대상이 다름. 분리 임베딩으로 각각의 정밀도 향상 |

> **Step-1 설계 결정 §1.9.1 해소**: 옵션 A(별도 청크)를 채택한다.
>
> - 옵션 B(변경 본문에 prepend)는 모든 본문 청크에 동일 텍스트가 반복되어 임베딩 노이즈 증가
> - 옵션 C(메타데이터)는 시맨틱 검색 불가
> - 옵션 A는 헤더 텍스트(avg 272 tok)가 독립 임베딩 최소 크기를 초과하므로 품질 확보 가능

### 3.1.2 Phase-7과의 차이

| 항목 | Phase-7 (TS) | Phase-8 (CR) |
| --- | --- | --- |
| 청크 단위 | 1 Section = 1 Chunk (고정) | **4전략 분기** (A/B/C/D) |
| 헤더 청크 | 없음 | CR당 1개 (Reason+Summary+Consequences) |
| 분할 대상 | [P7-V04] 극초대형만 | Heading 기반 + 토큰 기반 혼합 |
| Heading 완전성 | 정의상 100% | Phase-8 §2.4.1 스냅샷 참조 (Heading 없는 CR 존재) |

---

### 3.2 4전략 청크 설계

Step-2 §2.9에서 분류한 4전략의 상세 설계:

### 전략 A: 헤더 전용 (12건, body < 100 tok)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 100 토큰 미만. 38.455 CR0071 (33 tok), 38.455 CR0074 (33 tok) |
| 청크 | **헤더 청크 1개만**. 본문 청크 생성하지 않음 |
| 근거 | 본문이 극소형이므로 독립 임베딩 품질 낮음. 본문을 헤더 청크 텍스트에 붙여 헤더 청크 하나로 검색한다 |
| 본문 처리 | 헤더 청크 텍스트 끝에 `Change text: {본문}` 으로 붙여 임베딩하고, 메타데이터(bodySnippet 필드)에도 본문 전체를 둔다 |

### 전략 B: 단일 청크 (620건, body < 2K tok)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 100~2,000 토큰. Heading 유무 불문 |
| 청크 | **헤더 청크 1개** + **본문 청크 1개** |
| 근거 | 분할 불필요한 크기. 1개 청크가 전체 변경 내용을 포함 |

### 전략 C: Section 분할 (508건, Heading ≥ 2)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 2K+ 토큰 & Heading 2개 이상 |
| 청크 | **헤더 청크 1개** + **Section별 본문 청크 N개** |
| 분할 기준 | Heading 스타일 (Heading 1~6)을 Section 경계로 사용 |
| Section 초과 시 | Section 내 토큰이 최대 청크 크기를 초과하면 문단 경계에서 추가 분할 |
| 근거 | Phase-7과 동일한 접근. Heading이 의미 단위와 일치 |

> **전략 C 상세**: 변경 본문 Heading을 기준으로 Section 단위 분할. Section 내 §3.3 분할 목표를 적용하고 [P8-V04] HARD_MAX로 최종 한도를 검증한다. CR당 청크 수 실측은 Appendix A 참조.
>

### 전략 D: 토큰 기반 분할 (Heading 미보유·소수 + body 대형)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 대형 + Heading 미보유·소수 (구체 임계값 — 구현 설정) |
| 청크 | **헤더 청크 1개** + **토큰 기반 본문 청크 N개** |
| 분할 기준 | 문단 경계(`split_by_tokens`). 변경 표지 문단은 본문에서 빼므로 분할 경계로 쓰지 않는다(§2.7) |
| 조각 크기 | (구현 설정 참조) |
| 오버랩 | (구현 설정 참조) |
| 근거 | Heading이 없어 Section 단위 분할 불가 |

> **전략 D 상세**: 83건에서 321개 본문 청크 생성.
>

---

### 3.3 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| **작은 청크 병합 기준** | (구현 설정 참조) | 전략 C의 본문 청크 | `_merge_small_chunks`가 인접 청크에 병합한다. 청크가 하나뿐이거나 병합 뒤에도 짧은 경우가 있어, 모든 최종 청크의 최소 크기를 보장하는 하한은 아니다 |
| **최대 청크** | (구현 설정 참조) | 본문 청크 | 목표 크기. 초과 시 분할 |
| **헤더 청크** | ~88 토큰 (평균) | CR당 1개 | min 36, max 170 tok. 보통 한 청크. 6,500토큰 상한을 넘으면 HARD_MAX 행대로 쪼갠다 |
| **오버랩** | (구현 설정 참조) | 분할된 청크 간 | 문맥 유지용. 전략 C 초과 분할, 전략 D에 적용. 분할(`split_by_tokens`)은 다음 문단을 넣으면 조각 목표를 넘어도, 앞 조각에서 넘겨받은 오버랩을 뺀 새 글이 최소 청크(`MIN_CHUNK_TOKENS`) 미만이면 끊지 않는다 |
| **HARD_MAX (절대 상한)** | [P8-V04] 토큰 | 모든 청크 | CR 별(TDoc) header 목록과 body 목록에 따로 건다(`_harden_keep_prefix`). 상한을 넘는 청크가 없으면 공용 `enforce_hard_max` 결과 그대로다. 넘는 청크는 첫머리 CR 표지(header `[CR x for spec]`, body `[CR x …]`)를 떼고 상한에서 표지 토큰을 뺀 크기로 공용 함수로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 조각 ID 는 부모 ID 에 `-NNN` 을 붙이고(겹치면 다음 빈 번호) 목록 전체의 chunkIndex · totalChunks 를 다시 매기며, 전략 D 의 `Part i/N` 은 최종 본문 순번 · 개수로 고친다. 표지를 붙인 조각이 상한을 넘으면 넘은 만큼 자르는 크기를 줄여 다시 자른다 |
| **EMBEDDING_MODEL** | [P8-V05] | - | 모델 한계 8,192 토큰 |

> **Phase-7 대비**: Phase-7은 분할 임계값 [P7-V06], 조각 크기 [P7-V07], 오버랩 [P7-V08]. Phase-8은 분할 임계값을 설정하지 않고, 전략별로 분기한다.
>

---

### 3.4 메타데이터 스키마

### 3.4.1 공통 메타데이터 (모든 청크)

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "R3-211263-body-003" | 조회/업데이트 |
| **tdocNumber** | String | Tdoc 번호 (**KG 연결 키**) | "R3-211263" | KG 연결 (Phase-1) |
| **chunkType** | String | 청크 유형 | "header" / "body" | 시나리오 7 vs 1~6 분리 |
| **specNumber** | String | 대상 TS 번호 | "38.473" | 필터링 (시나리오 3) |
| **crNumber** | String | CR 번호 | "CR0728r2" | 식별 |
| **category** | String | CR 카테고리 | "B" / "F" | 필터링 (시나리오 4) |
| **workItem** | String | Work Item | "NR_IAB-Core" | 필터링 (시나리오 2) |
| **meeting** | String | 회의 | "RAN3#111" | 필터링 (canonical — `-e` 접미사 제거, Phase-10 canonicalMeetingNumber 규칙) |
| **source** | String | 제출 회사 | "ZTE" | 필터링 |

### 3.4.2 본문 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | 변경 Section 목록 | ["3.1", "8.3.1", "8.4.2"] | 필터 (시나리오 5). Phase-4 modifiesSection |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.473-8.3.1"] | Phase-7 연결 키 |
| **chunkSectionId** | String | 이 청크가 속한 Section (전략 C) | "38.473-8.3.1" | Section 단위 식별 |
| **chunkIndex** | Integer | 분할 시 순번 (0-based) | 0, 1, 2 | 순서 복원 |
| **totalChunks** | Integer | 해당 CR의 총 본문 청크 수 | 5 | 문맥 정보 |
| **strategy** | String | 적용된 청크 전략 | "A" / "B" / "C" / "D" | 디버깅/분석 |

### 3.4.3 헤더 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **title** | String | CR 제목 | "Example: corrections to IAB definitions" | 결과 표시 |
| **bodySnippet** | String | 본문 첫 200자 (전략 A 시 전체) | "Example: change in Section 3.1" | 미리보기 |
| **crPackId** | String | Cover sheet RP번호 | "RP-210231" | Phase-4 CRPack 연결 |
| **tsgMeeting** | String | TSG 회의 (Cover sheet) | "RAN#93-e" | Phase-4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | 변경 Section 목록 | ["3.1", "8.3.1", "8.4.2"] | Phase-4 modifiesSection. 시나리오 5 지원 |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.473-8.3.1"] | Phase-7 연결 키. 시나리오 6 지원 |

### 3.4.4 Phase-4 온톨로지 매핑

| Qdrant 메타데이터 | Phase-4 속성 | 타입 |
| --- | --- | --- |
| chunkType="header" 텍스트 | reasonForChange + summaryOfChange + consequencesIfNotApproved | 임베딩 대상 |
| clausesAffected[] | modifiesSection (OP) | 메타데이터 배열 |
| sectionIds[] | modifiesSection → sectionId | Phase-7 연결 |
| crPackId | belongsToCRPack → crPackId | 메타데이터 |
| tsgMeeting | CRPack.tsgMeeting | 메타데이터 |
| tdocNumber | CR 식별자 (Phase-1) | KG 연결 키 |
| (KG 전용) | affectsCoreSpec / affectsTestSpec / affectsOMSpec | VDB scope 밖. Graph 쿼리로 해결 |
| (KG 전용) | hasCR (CRPack → CR 역관계) | VDB scope 밖. Graph 쿼리로 해결 |

> **Cross-Spec (Phase-4 CQ2)**: affectsCoreSpec, affectsTestSpec, affectsOMSpec는 1건만 해당하므로 Qdrant 메타데이터에 포함하지 않는다. 필요 시 KG 쿼리로 해결. hasCR(CRPack → CR 역관계)도 동일하게 KG 영역이다.
>

> **modifiesSection (Phase-4 OP) ↔ sectionIds[] / clausesAffected[] (Phase-8 메타) 의도적 중복 투영 근거** (감사 라운드 3 J-3 대응):
>
> | 차원 | Phase-4 modifiesSection | Phase-8 sectionIds[] / clausesAffected[] |
> | --- | --- | --- |
> | 저장소 | Neo4j (KG) | Qdrant (VDB payload) |
> | 용도 | 구조적 쿼리: `CR → Section` 경로 탐색, affectedBy 역추적 | VDB 필터: 특정 Section 영향 CR 시맨틱 검색 |
> | 쿼리 시점 | Graph 탐색 (cross-entity JOIN) | top-K 벡터 검색과 동시 필터 |
> | 접근 비용 | Neo4j traversal | Qdrant inverted index (payload_index) |
>
> KG와 VDB는 별도 프로세스와 파일시스템에 결과를 저장한다. 두 저장소가 따르는 기준은 **같은 원본 파싱 결과**다: Phase-4 파서가 CR DOCX의 `clausesAffected` 헤더를 단일 정규화 규칙으로 추출 → Phase-4 KG 적재 시 `modifiesSection` 관계로 투영, Phase-8 VDB 적재 시 동일 파싱 결과를 메타데이터로 투영. 두 경로가 **동일 파싱 로직**을 공유해야 하므로:
>
> 1. Phase-4 파서 재사용: Phase-8 `01_parse_cr_chunks.py`는 Phase-4의 `clausesAffected` 정규화 함수를 `import`하여 동일 로직을 호출한다 (코드 중복 금지).
> 2. 동기화 규칙 R-MS-SYNC: Phase-4 파서의 `clausesAffected` 추출 규칙이 변경되면 Phase-8 재임베딩/메타데이터 업데이트 필요. 양 Phase Spec 변경 시 상호 참조 표시 필수.
> 3. 검증 CQ (V-3 orphan 포인트 확인): Phase-8 `sectionIds` 값이 Phase-4 `modifiesSection` 관계 집합의 sectionId 집합과 일치해야 한다 (교차 검증. `§4 검증의 KG·VDB sectionId 교차 대조`).
>
> 결론: 저장소 간 중복은 "용도 분리에 따른 의도된 이중 투영"이며, 파싱 단계의 단일 로직이 Single Source of Truth. 두 Phase Spec 변경 시 R-MS-SYNC 적용.


---

### 3.5 chunkId 생성 규칙

| 청크 유형 | 패턴 | 예시 |
| --- | --- | --- |
| 헤더 청크 | `{tdocNumber}-header` | "R3-211263-header" |
| 본문 청크 (단일) | `{tdocNumber}-body-000` | "R3-211263-body-000" |
| 본문 청크 (분할) | `{tdocNumber}-body-{NNN}` | "R3-211263-body-003" |

> NNN은 0-padded 3자리. 3자리로 충분.
>

---

### 3.6 청크 수 추정

| 전략 | 헤더 청크 | 본문 청크 |
| --- | --- | --- |
| A (헤더 전용) | CR당 1개 | 없음 |
| B (단일 청크) | CR당 1개 | CR당 1개 |
| C (Section 분할) | CR당 1개 | Heading 기반 N개 |
| D (토큰 분할) | CR당 1개 | 토큰 기반 N개 |

> 총 청크 수는 [P8-V01] 참조. Phase-7 ([P7-V05])보다 큰 규모. 전략별 CR 수·청크 수 분포는 Appendix A 참조.
>

> 본문 청크 중 전략 C가 주전략이다. 전략 B는 CR 수가 가장 많으나 본문 청크는 CR당 1개.
>

### 3.6.1 전략 D 대표 사례

| TS | CR (TDoc) | 토큰 | Heading | 추정 청크 수 |
| --- | --- | --- | --- | --- |
| 38.473 | R3-212799 (CR0772r1, NR_IAB-Core) | ~16,937 | 0 | 12 |
| 38.413 | R3-224053 (CR0790r2, NR_newRAT-Core/TEI16) | ~12,206 | 0 | 10 |
| 38.413 | R3-224099 (CR0791r3, NR_newRAT-Core/TEI16) | ~12,206 | 0 | 10 |
| 38.473 | R3-223201 (CR0878, NR_newRAT-Core/TEI16) | ~10,570 | 0 | 8 |
| 38.473 | R3-224097 (CR0879r1, NR_newRAT-Core/TEI16) | ~10,570 | 0 | 8 |
| 38.473 | R3-225136 (CR0981r1, NR_IAB_enh-Core) | ~9,875 | 0 | 8 |
| 38.473 | R3-211263 (CR0728r2, NR_IAB-Core) | ~9,687 | 0 | 8 |
| 38.473 | R3-234149 (CR1202, NR_IAB-Core) | ~8,124 | 0 | 6 |
| 38.473 | R3-204177 (CR0575r1, NR_newRAT-Core) | ~7,018 | 0 | 6 |
| 38.473 | R3-204178 (CR0576r1, NR_newRAT-Core) | ~7,018 | 0 | 6 |

> 상위 10건만 표시. 전체 83건은 파싱 로그 참조.
>

---

### 3.7 헤더 청크 텍스트 구성

헤더 청크의 임베딩 대상 텍스트 템플릿:

```
[CR {crNumber} for {specNumber}]
Reason for change: {reasonForChange}
Summary of change: {summaryOfChange}
Consequences if not approved: {consequencesIfNotApproved}
Change text: {변경 본문}          (전략 A 만)
```

| 항목 | 내용 |
| --- | --- |
| 토큰 규모 | 헤더 텍스트 길이 분포는 Appendix A 참조 (CR마다 짧은 헤더부터 큰 헤더까지 분포) |
| 구성 | 구조화 텍스트. 필드명 포함하여 검색 맥락 제공 |

> 필드명("Reason for change:" 등)을 텍스트에 포함하면 "변경 이유"로 검색 시 관련 청크 매칭 확률이 높아진다.
> 전략 A 만 `Change text:` 줄을 붙인다. 변경 표지 문단(`<End of modified section>` 따위)을 본문 토큰에서 빼면 B 였던 짧은 CR 이 A 로 내려온다. 헤더만 임베딩하면 그 CR 의 변경 내용이 검색에서 사라진다(예: RAN4 R4-1913520 의 CSI-RS/SSB beam correspondence 문장은 본문에만 있다). 본문이 100 토큰 미만이라 헤더 청크의 Reason/Summary 를 흐리지 않는다.
>

---

### 3.8 본문 청크 텍스트 구성

### 전략 B (단일 청크)

```
[CR {crNumber} | {specNumber} | Clauses: {clausesAffected}]
{변경 본문 전체 텍스트}
```

> 주의: `{clausesAffected}` 자리에는 CR 표지의 Clauses affected 칸 글을 적힌 그대로(연속 공백만 한 칸으로) 싣는다(`clauses_affected_text`). 절 번호 문법을 통과한 것만 남긴 절 목록(`clauses_affected_list`, payload `clausesAffected` · `sectionIds` 의 입력값)을 쓰면 새 절(`5.2.x`) · `ASN.1` · `All` · 부록 · 표 칸이 빠져 그 글이 검색에서 사라진다. 예: R3-196459 는 표지에 `5.2.x, 6.1.x` 로 적혔는데 절 목록이 비어 `Clauses: ` 만 남았다. 실측(이 규칙 전): 절 목록이 빈 전략 B CR 이 RAN1 4 · RAN2 61 · RAN3 34 · RAN4 97 건, 표지보다 항목이 준 CR 이 RAN1 28 · RAN2 265 · RAN3 533 · RAN4 749 건이었다. 절 목록은 Section 연결과 payload 필터에만 쓴다. RAN5 는 처음부터 적힌 그대로를 싣는다.

### 전략 C (Section 분할)

```
[CR {crNumber} | {specNumber} | Section {sectionNumber}]
{해당 Section의 변경 본문 텍스트}
```

> Heading 텍스트가 Section 제목으로 포함된다. 동일 CR의 다른 Section은 별도 청크.
>

### 전략 D (토큰 분할)

```
[CR {crNumber} | {specNumber} | Part {chunkIndex+1}/{totalChunks}]
{해당 범위의 변경 본문 텍스트}
```

> 프리픽스에 CR 번호와 TS 번호를 포함하여 분할된 청크도 소속을 식별할 수 있게 한다.
>

---

### 3.9 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | (구현 설정 참조) | Phase-6 `WG TDoc VDB`, Phase-7과 별도 |
| 벡터 차원 | 임베딩 모델에 따라 결정 | Phase-7과 동일 모델 사용 권장 (시나리오 6 Cross-DB) |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | [P8-V01] | 매우 작은 규모 |
| 페이로드 인덱스 | chunkType, specNumber, category, workItem, meeting, clausesAffected | 필터링용 |

> **규모**: 포인트 수([P8-V01])는 Phase-7 ([P7-V05])보다 크고 Phase-6 전체(Phase-6 Appendix A 참조)보다는 작다. 임베딩/청크 품질이 핵심.
>
>
> **임베딩 모델**: Phase-7과 동일 모델 사용을 권장한다. 시나리오 6(CR ↔ TS 교차 검색)에서 벡터 공간 호환이 전제.
>

---

### 3.10 KG 연결 설계

| 연결 | Phase-8 Qdrant | → | KG/다른 VDB | 키 |
| --- | --- | --- | --- | --- |
| CR → Phase-1 Tdoc | tdocNumber | → | Neo4j CR 노드 | tdocNumber |
| CR → Phase-7 TS Section | sectionIds[] | → | Qdrant WG TS Section VDB | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack 노드 | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section 노드 | sectionId (modifiesSection) |

> **연결 방향**: Phase-8 → Phase-1(필수), Phase-8 → Phase-7(선택), Phase-8 → Phase-4(선택). Graph DB 없이도 기본 시맨틱 검색은 동작한다 (Step-0 전제 조건).
>

### 3.10.1 sectionId 매핑 상세

clausesAffected → sectionId 매핑:

| 항목 | 값 |
| --- | --- |
| 총 매핑 | [P8-V02] |
| unique sectionId | (구현 로그 참조) |
| CR당 평균 | 2.6 ([P8-V02] / [P8-V03] 기반) |

> 다수의 Section이 여러 CR에 의해 수정되었다. 이는 시나리오 5("이 Section이 왜 변경됐나?")에서 복수 CR이 반환되는 경우를 의미한다. Phase-4 modifiedByCR 역관계와 일치.
>

---

### 3.11 출력 파일

CR 청크 파싱(`01_parse_cr_chunks.py`)은 WG 디렉토리 아래에 파일 두 개를 쓴다. CR별 하위 디렉토리나 헤더 청크 별도 파일은 만들지 않으며, 헤더 청크는 `chunkType` 으로 본문 청크와 구분한다.

```
vectordb/parsed/cr/RAN3/
├── ran3_cr_chunks.json      # 전체 청크 + 메타데이터 (Vector DB 적재 입력)
└── parse_stats.json          # 파싱 통계
```

표지(cover sheet) 메타데이터는 이 단계의 산출이 아니라 입력이다. Phase-4 가 만든 `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json` 과 `cr_documents.json` 을 읽어 청크 메타데이터에 붙인다.

---

### 3.12 청크 예시

### 헤더 청크 예시 (본문은 요약해 표기)

```json
{
  "chunkId": "R3-211263-header",
  "chunkType": "header",
  "tdocNumber": "R3-211263",
  "specNumber": "38.473",
  "crNumber": "CR0728r2",
  "category": "F",
  "workItem": "NR_IAB-Core",
  "meeting": "RAN3#111",
  "source": "ZTE",
  "title": "Example: corrections to IAB definitions and BH RLC channel establishment failures",
  "crPackId": "RP-210231",
  "clausesAffected": ["3.1", "8.3.1", "8.4.2"],
  "sectionIds": ["38.473-3.1", "38.473-8.3.1", "38.473-8.4.2"],
  "bodySnippet": "Example summary: Section 3.1 definitions for elementary procedures.",
  "text": "[CR CR0728r2 for 38.473]\nReason for change: Example summary: NR IAB needs clearer definitions and procedures for BH RLC channel identifiers and unsuccessful establishment.\nSummary of change: Example summary: define when identifiers must be unique on the IAB-MT and IAB-DU sides and what to do when establishment fails.\nConsequences if not approved: Example summary: IAB implementations could differ and F1AP procedures could remain ambiguous."
}
```

### 본문 청크 예시 (전략 C — Section 분할, 본문은 요약해 표기)

```json
{
  "chunkId": "R3-204464-body-002",
  "chunkType": "body",
  "tdocNumber": "R3-204464",
  "specNumber": "38.473",
  "crNumber": "CR0285r17",
  "category": "B",
  "workItem": "NR_IAB-Core",
  "meeting": "RAN3#108",
  "source": "Ericsson",
  "clausesAffected": ["8.2.1", "8.3.1", "8.4.2"],
  "sectionIds": ["38.473-8.2.1", "38.473-8.3.1", "38.473-8.4.2"],
  "chunkSectionId": "38.473-8.3.1",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "[CR CR0285r17 | 38.473 | Section 8.3.1]\n8.3.1 UE Context Setup\nExample summary: with this procedure, the gNB-CU sets up the UE context in the gNB-DU."
}
```

---

### 3.13 설계 결정 노트

### 3.13.1 2-청크 구조 (헤더/본문 분리) 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | Reason/Summary/Consequences를 별도 헤더 청크로 분리 |
| **근거** | (1) 시나리오 7은 변경 목적/동기 검색, 시나리오 1~6은 변경 내용 검색으로 검색 의도가 다름. (2) 헤더 텍스트 avg 272 tok으로 독립 임베딩 품질 확보 가능. (3) chunkType 필터로 검색 대상 분리 가능 |
| **trade-off** | 헤더 청크 추가 ([P8-V01] → 헤더+본문). 규모가 작아 부담 없음 |
| **Phase-4 대응** | CQ1(변경 근거)에 특화된 검색 경로 제공 |

### 3.13.2 오버랩 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 분할 시 오버랩 증가 (Phase-7 대비) |
| **근거** | CR 변경 본문은 TS Section 내 연속 텍스트이므로 문맥 의존성이 높음. 분할 경계에서 문맥 손실 최소화 |
| **trade-off** | 총 토큰 소폭 증가 ([P8-V01] 규모에서 무시 가능). 증가율 실측은 Appendix A |

### 3.13.3 clausesAffected 배열 저장 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | clausesAffected를 문자열 배열로 저장 (Qdrant match_any 필터 사용) |
| **근거** | CR당 복수 clause 존재. 시나리오 5에서 특정 clause 포함 CR 필터 필수 |
| **Phase-4 대응** | modifiesSection OP의 VDB 구현. 원본 문자열(clausesAffected)과 구조화(sectionIds) 모두 저장 |

### 3.13.4 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 헤더 청크와 본문 청크를 하나의 컬렉션에 저장 |
| **근거** | [P8-V01] 포인트로 매우 작은 규모. chunkType 필터로 헤더/본문 분리 가능. 별도 컬렉션은 관리 복잡도만 증가 |
| **대안** | `cr_headers` + `cr_bodies` 분리 → 규모가 커지면 검토 |

---

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1에서 정의한 7개 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |
| 범위 | CR 전체 (PoC 분리 불필요) |
| 특수 사항 | 2-청크 구조(헤더/본문) 검증 포함. 4전략(A/B/C/D) 분할 결과 검증 포함 |

---

### 4.2 성공 기준 정의

| 지표 | 설명 | 기준 | 비고 |
| --- | --- | --- | --- |
| **Precision@5** | 상위 5개 청크 중 관련 CR 비율 |  | [P8-V01] 포인트로 작은 DB |
| **Recall@10** | 상위 10개 내 기대 CR/청크 포함 여부 |  |  |
| **메타데이터 정확성** | 반환된 청크의 tdocNumber, specNumber, workItem 등이 정확한가 | 100% | 필수 |
| **KG 연결 정확성** | tdocNumber로 Neo4j CR 노드와 연결 가능한가 | 100% | 필수 |
| **chunkType 분리** | 헤더/본문 필터링이 정확하게 동작하는가 | 100% | 시나리오 7 핵심 |
| **전략 분할 정확성** | 4전략 분할 결과가 Step-3 설계와 일치하는가 | 100% | 구현 검증 |

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드로 CR 변경 내용 검색 (Vector 단독)

| # | 테스트 질문 | 기대 CR | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "IAB Support BL CR" | 38.473 CR0285r17 (NR_IAB-Core) 본문 청크 | Recall@10 |
| 1-2 | "F1AP UE Context Modification procedure" | 38.473 CR0728r2 (NR_IAB-Core) 본문 청크 | Recall@10 |
| 1-3 | "IAB BAP address configuration" | 38.473 CR0722, CR0838 (NR_IAB-Core) 본문 청크 | Recall@10 |
| 1-4 | "Network Energy Saving introduction" | 38.473 CR1129r11 (Netw_Energy_NR-Core) 본문 청크 | Recall@10 |
| 1-5 | "NRPPa positioning measurement" | 38.455 NR_pos-Core 관련 본문 청크 | Recall@10 |
| 1-6 | "X2AP rapporteur correction" | 36.423 CR1817r1 (TEI19) 본문 청크 | Recall@10 |

### 시나리오 2: Work Item별 변경 내용 집계 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "NGAP 관련 변경" | workItem=NR_IAB-Core | 해당 WI의 CR 중 NGAP 관련 본문 | Recall@5 |
| 2-2 | "전체 변경 요약" | workItem=Netw_Energy_NR-Core | 해당 WI의 CR 본문 전체 반환 | 100% 커버리지 |
| 2-3 | "X2AP 관련 변경" | workItem=TEI19 | 해당 WI의 CR 중 X2AP 관련 본문 | Recall@5 |
| 2-4 | "energy saving 관련 변경" | workItem=Netw_Energy_NR_enh-Core | 해당 WI CR 본문 반환 | Recall@5 |

### 시나리오 3: TS + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 3-1 | "Xn Setup procedure" | specNumber=38.423 | 38.423 CR 중 Xn Setup 관련 | Recall@5 |
| 3-2 | "F1AP UE Context Setup" | specNumber=38.473 | 38.473 CR 중 관련 CR | Recall@5 |
| 3-3 | "NGAP Initial UE Message" | specNumber=38.413 | 38.413 CR 중 관련 CR | Recall@5 |
| 3-4 | "NG-RAN architecture IAB" | specNumber=38.401 | 38.401 CR 중 IAB/architecture 관련 CR | Recall@5 |

### 시나리오 4: Category별 변경 내용 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 4-1 | "IAB routing 새 기능" | category=B | Cat B CR 중 IAB 관련 | Recall@5 |
| 4-2 | "mobility 오류 수정" | category=F | Cat F CR 중 mobility 관련 | Recall@5 |
| 4-3 | "IAB 기능 도입" | category=B, workItem=NR_IAB-Core | 복합 필터 동작 확인 | Recall@5 |

### 시나리오 5: CR → TS Section 역추적 (메타 필터 → Vector)

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS Section이 왜 변경되었는지, 어떤 CR에 의해 변경되었는지 역추적 |
| **사용자** | IP/특허, 표준화 엔지니어 |
| **검색 방식** | 메타데이터 필터 (clausesAffected) → Vector |
| **KG 의존** | 선택 (Phase-3 Section 계층 + Phase-4 modifiesSection/modifiedByCR 활용 시 정밀도 향상) |

### 시나리오 6: CR ↔ TS 교차 시맨틱 검색 (Cross-DB)

> 의존성: Phase-7 Qdrant + 동일 임베딩 모델 사용 필요
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 6-1 | CR 변경 본문 임베딩 → Phase-7 Qdrant에서 유사 TS Section 검색 | 관련 TS Section 반환 | Recall@10 |
| 6-2 | Phase-7 TS Section 본문 임베딩 → Phase-8 Qdrant에서 유사 CR 변경 본문 검색 | 관련 CR 반환 | Recall@10 |

### 시나리오 7: Reason/Summary/Consequences 기반 변경 목적 검색 (Vector 헤더)

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.473" | "NGAP" | 38.473 청크만 반환 | 100% 필터 정확성 |
| F-2 | workItem="TEI19" | "X2AP" | TEI19 소속 CR 청크만 반환 | 100% 필터 정확성 |
| F-3 | category="F" | "correction" | Cat F 청크만 반환 | 100% 필터 정확성 |
| F-4 | meeting="RAN3#121" | "IAB" | RAN3#121 청크만 반환 | 100% 필터 정확성 |
| F-5 | chunkType="header" | "reason" | 헤더 청크만 반환 | 100% 필터 정확성 |
| F-6 | chunkType="body" | "F1AP" | 본문 청크만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 청크 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | 전략 A CR 검색 — "NRPPa SSB subcarrier spacing" | 38.455 CR0074 (NR_pos-Core) 헤더 청크 반환 (본문 청크 없음) | chunkType=header만 존재 |
| E-4 | 전략 D 분할 청크 — "F1AP IAB BH RLC channel configuration" | CR0728r2 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-5 | 한국어 질문 "IAB 백홀 라우팅 변경" | NR_IAB-Core 관련 CR 반환 | Recall@10 |
| E-6 | 긴 자연어 쿼리 "In Rel-19, which CRs modified the NGAP signalling procedure?" | NR_IAB 관련 CR 반환 | Recall@10 |
| E-7 | 복합 필터 — category=B + workItem=NR_IAB-Core + specNumber=38.473 | 해당 조건 CR만 반환 | 100% 필터 정확성 |

---

### 4.6 2-청크 구조 검증

헤더/본문 분리가 검색 품질에 미치는 영향 검증:

| # | 테스트 | 비교 | 성공 기준 |
| --- | --- | --- | --- |
| H-1 | "IAB 도입 이유" → chunkType=header vs chunkType=body | 헤더에서 더 높은 유사도 | header 유사도 > body 유사도 |
| H-2 | "IAB routing procedure" → header vs body | 본문에서 더 높은 유사도 | body 유사도 > header 유사도 |
| H-3 | "IAB 변경 이유" → header only 검색 | Reason/Summary 매칭 확인 | Recall@5 |
| H-4 | "IAB 변경 내용" → body only 검색 | 변경 본문 매칭 확인 | Recall@5 |

> H-1, H-2는 2-청크 분리의 핵심 가설 검증: "왜 변경했는지"는 헤더에서, "무엇을 변경했는지"는 본문에서 더 잘 매칭되어야 한다.
>

---

### 4.7 KG 연결 무결성 테스트

> K-3 설명: Phase-8 sectionIds([P8-V02])가 Phase-7에 실제 존재하는지 확인. Phase-7 대상 TS는 38.4xx이므로 36.413 관련 매핑은 대상 외.
K-4 설명: Phase-4 CRPack 노드 존재 여부. Cover sheet 7건에서 파싱된 crPackId만 대상.
>

---

### 4.8 전략별 분할 결과 검증

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| S-1 | 전략 A: 헤더 청크만 존재, 본문 청크 없음 | 헤더 청크만 | 100% |
| S-2 | 전략 B: CR당 헤더 1 + 본문 1 = 2 청크 | 헤더+본문 각 1개 | 100% |
| S-3 | 전략 C: 각 CR의 본문 청크 수 = Heading 기반 Section 수 | Section 분할 일치 | 95% (오차 허용) |
| S-4 | 전략 D: 각 CR의 청크 수 ≈ body_tokens / 1800 | 토큰 기반 분할 일치 | 90% (오차 허용) |
| S-5 | 전체 청크 수 [P8-V01] | 헤더 + 본문 | ±10% |
| S-6 | 모든 본문 청크 ≤ 최대 청크 크기 | 초과 없음 | 100% |
| S-7 | 모든 청크 ≥ 최소 청크 크기 (전략 A 제외) | 미달 없음 | 100% |

> 전략별 CR 수는 Appendix A 참조.

---

### 4.9 검증 프로세스

```
[Phase 1] 기본 시맨틱 검색 (Phase-8 단독)
- 시나리오 1, 2, 3, 4, 5, 7 테스트
- 메타데이터 필터링 테스트 (F-1~F-6)
- 2-청크 구조 검증 (H-1~H-4)
- 엣지 케이스 테스트 (E-1~E-7)
- 전략별 분할 검증 (S-1~S-7)
│
▼
[Phase 2] KG 연결 무결성 검증 (Phase-1+4 KG 필요)
- K-1~K-5 무결성 검증
│
▼
[Phase 3] Cross-DB 검색 (Phase-7 Qdrant 필요)
- 시나리오 6 테스트
│
▼
[Phase 4] LLM 답변 품질 (4.10 참조)
│
▼
[Phase 5] 결과 평가 및 리포트 작성 (4.11 참조)
```

> Phase 1은 Phase-8 단독으로 실행 가능. Phase 2는 KG 연동 필요. Phase 3은 Phase-7 필요. 각 Phase의 테스트 수는 §4.12 참조.
>

---

### 4.10 LLM 자연어 답변 검증

### 4.10.1 페르소나별 테스트

| ID | 페르소나 | 시나리오 | 질문 | 기대 Source CR | Ground Truth (요약) |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "IAB에서 BH RLC channel 자원 할당 절차가 어떻게 변경됐나?" | CR0728r2 (NR_IAB-Core) | "IAB MT-DU 간 BH RLC channel ID 유일성 보장 및 미수립 처리..." |
| LLM-002 | 표준화 | 7 | "IAB에서 F1AP signalling이 변경된 이유는?" | NR_IAB-Core 관련 CR 헤더 | "Fill gaps in definitions and procedures for NR IAB." |
| LLM-003 | IP/특허 | 5 | "38.473 IAB BAP address configuration 절차가 왜 변경됐는지 근거를 찾아줘" | CR0722, CR0838, CR0728r2 등 | "NR_IAB-Core BAP address, BH RLC channel uniqueness..." |
| LLM-004 | 전략/기획 | 2 | "Network Energy Saving 도입에서 어떤 변경이 있었는지 요약해줘" | Netw_Energy_NR-Core CR | "F1AP/XnAP IE 확장, gNB cell activation/deactivation procedure..." |
| LLM-005 | HW/SW | 1 | "IAB inter-donor DU re-routing 관련 38.473 변경 내용을 설명해줘" | CR0910r1, CR0981r1 (NR_IAB_enh-Core) | "IAB inter-donor re-routing procedure, resource multiplexing..." |

### 4.10.2 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| **정확성** | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| **완전성** | 주요 변경 내용 누락 없음 | 필수 |
| **출처 명시** | tdocNumber 또는 crNumber 정확히 인용 | 필수 |
| **변경 근거 포함** | Reason/Summary 기반 "왜 변경했는지" 포함 (시나리오 7 연계) | 권장 |
| **환각 없음** | CR 변경 본문에 없는 내용을 생성하지 않음 | 필수 |

### 4.10.3 성공 기준

| 지표 | 기준 |
| --- | --- |
| 정확성 | ≥ 80% (4/5) |
| 출처 명시율 | 100% |
| 완전성 | ≥ 80% (4/5) |
| 환각률 | 0% |

---

### 4.11 검증 리포트 형식

```
=== Phase-8 CR Vector DB 검증 결과 ===

[요약]
- 총 테스트 케이스: (카테고리 목록 합계) (LLM 답변 별도)
- 통과: X개 (X%)
- 실패: X개 (X%)

[지표별 결과]
| 지표               | 목표   | 실제   | 상태 |
|-------------------|--------|--------|------|
| Precision@5       |        | ?%     | ?    |
| Recall@10         |        | ?%     | ?    |
| 메타데이터 정확성    | 100%   | ?%     | ?    |
| KG 연결 정확성      | 100%   | ?%     | ?    |
| chunkType 분리     | 100%   | ?%     | ?    |
| 전략 분할 정확성     | 100%   | ?%     | ?    |
| 필터 정확성         | 100%   | ?%     | ?    |

[시나리오별 결과]
시나리오별 테스트 수는 §4.12 목록 참조.

| 시나리오                | 통과 | 실패 | 통과율 |
|------------------------|------|------|--------|
| 1. 기술 키워드 → CR      | ?    | ?    | ?%     |
| 2. Work Item별 집계      | ?    | ?    | ?%     |
| 3. TS+키워드 조합         | ?    | ?    | ?%     |
| 4. Category별 검색       | ?    | ?    | ?%     |
| 5. CR→TS Section 역추적  | ?    | ?    | ?%     |
| 6. CR↔TS 교차 검색       | ?    | ?    | ?%     |
| 7. Reason/Summary 검색   | ?    | ?    | ?%     |
| F. 메타데이터 필터         | ?    | ?    | ?%     |
| E. 엣지 케이스            | ?    | ?    | ?%     |
| H. 2-청크 구조            | ?    | ?    | ?%     |
| K. KG 연결 무결성         | ?    | ?    | ?%     |
| S. 전략별 분할             | ?    | ?    | ?%     |

[실패 케이스 상세]
(실패한 케이스에 대한 원인 분석)

[개선 제안]
(청킹 전략, 임베딩 모델, 메타데이터 등 개선 사항)
```

---

### 4.12 테스트 케이스 요약

각 카테고리의 상세 테스트 목록은 §4.3~§4.9 참조.

| 카테고리 | KG 의존 | Phase-7 의존 | Phase |
| --- | --- | --- | --- |
| 시나리오 1: 기술 키워드 | 없음 | 없음 | 1 |
| 시나리오 2: Work Item별 | 없음 | 없음 | 1 |
| 시나리오 3: TS+키워드 | 없음 | 없음 | 1 |
| 시나리오 4: Category별 | 없음 | 없음 | 1 |
| 시나리오 5: Section 역추적 | 없음 | 없음 | 1 |
| 시나리오 6: CR↔TS 교차 | 없음 | Phase-7 | 3 |
| 시나리오 7: Reason/Summary | 없음 | 없음 | 1 |
| F. 메타데이터 필터 | 없음 | 없음 | 1 |
| E. 엣지 케이스 | 없음 | 없음 | 1 |
| H. 2-청크 구조 | 없음 | 없음 | 1 |
| K. KG 연결 무결성 | Phase-1+4 | Phase-7 | 2 |
| S. 전략별 분할 | 없음 | 없음 | 1 |
| LLM 답변 품질 | 선택 | 없음 | 4 |

> Phase 1 (Phase-8 단독) — 가장 먼저 실행 가능
>
>
> Phase 2 (KG 연동) — Phase-1+4 Neo4j 필요
>
> Phase 3 (Phase-7 Qdrant)
>
> Phase 4 (LLM 답변)
>
> Phase 5 (리포트): 검증 결과 종합
>

---

### 4.13 설계 결정 노트

### 4.13.1 2-청크 구조 검증 별도 분리 (H-카테고리)

| 항목 | 내용 |
| --- | --- |
| **결정** | 헤더/본문 분리 효과를 별도 H-카테고리로 검증 |
| **근거** | Phase-7은 Section=Chunk 고정이므로 분할 검증이 단순. Phase-8은 4전략 분기 + 최대 청크 제한 + 마커 기반 분할 등 복잡한 분할 로직이 있으므로 구현 정확성 별도 검증 필요 |
| **Phase-7과 차이** | Phase-7은 1-청크(Section) 구조이므로 이런 분리 검증이 불필요 |

### 4.13.2 전략별 분할 검증 추가 (S-카테고리)

| 항목 | 내용 |
| --- | --- |
| **결정** | 4전략(A/B/C/D) 분할 결과를 별도 S-카테고리로 검증 |
| **근거** | Phase-7은 Section=Chunk 고정이므로 분할 검증이 단순. Phase-8은 4전략 분기 + 최대 청크 제한 + 마커 기반 분할 등 복잡한 분할 로직이 있으므로 구현 정확성 별도 검증 필요 |
| **특히 중요** | 전략 D의 큰 NR_IAB-Core CR (예: CR0772r1 R3-212799 16,937 tok → 12 청크)이 올바르게 분할되는지 |

### 4.13.3 시나리오 5 Phase 1 배정

| 항목 | 내용 |
| --- | --- |
| **결정** | 시나리오 5(clausesAffected 필터)를 Phase 1에 배정 (KG 불필요) |
| **근거** | clausesAffected는 Qdrant 메타데이터로 저장되므로 KG 없이 필터링 가능. Phase-4 modifiesSection의 VDB 구현이므로 Phase-8 단독 테스트로 충분 |
| **Phase-7과 차이** | Phase-7 시나리오 5(Tdoc↔TS 교차)는 Phase-6 의존이었지만, Phase-8은 메타데이터 기반이므로 의존성 없음 |

## Appendix A: 기준 수치 (Phase-8)

> 이 표는 초기 설계·구축 시점의 기준 수치다. 후속 점검은 입력·산출물·실행 시점을 구분해 별도로 기록하며, 이 표의 과거 측정값을 덮어쓰지 않는다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P8-V01 | 총 청크 수 (헤더+본문, distinct) | 39,998 | RAN3 실측. Qdrant `ran3_cr_chunks` points_count=39,998 (curl http://localhost:6333/collections/ran3_cr_chunks). chunkType facet API 분포: header=2,108 / body=37,890 (curl POST /facet). 파싱 산출 39,998과 1:1 일치(무손실). point_id = `int(md5(chunkId)[:16], 16)`이므로 force-split 하위 청크의 고유 chunkId(원본 chunkId + 분할 인덱스 접미사) 보장으로 point_id 충돌(silent 덮어쓰기)을 제거하여 `--recreate` clean rebuild 시 손실 없이 적재. |
| P8-V02 | clausesAffected 매핑 수 | 6,302 | 2,434 CR에서 파싱된 합계. CR당 평균 2.6 |
| P8-V03 | 입력 CR DOCX 수 | 3,271 | 전부 .docx |
| P8-V04 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_cr_chunks.py` 가 chunks 저장 직전 CR 별(TDoc) header 목록과 body 목록에 따로 `_harden_keep_prefix` 를 건다. 상한을 넘는 청크는 첫머리 CR 표지를 떼고 공용 `enforce_hard_max` 로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 상세는 §3.3 HARD_MAX 행. 저장 출력의 상한 초과 청크는 0개다(최대 tokenCount 6,496). 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V05 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |
