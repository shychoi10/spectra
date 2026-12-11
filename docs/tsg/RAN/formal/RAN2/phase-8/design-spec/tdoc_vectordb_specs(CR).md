# 구현·산출물 대조 기록

현재 PC의 결과 확인 방법은 [README](../README.md#출력과-결과-확인)를, 이전 측정과 재검증 기록은 [검증](../step3_validation.md#이전-입력의-측정-기록)을 따른다. 아래 대조 기록은 이전 입력과 실행을 대상으로 한 기록이다.

설계 명세의 baseline·판정 기준과 과거 실측을 보존한다. 설계의 기대 효과와 측정된 검색 품질은 각각의 근거에 따라 구분한다. 본문 §4.3 부터 §4.6 까지의 Recall@5, Recall@10 과 기대 CR 은 설계 원문이다. 검색 CQ 의 현행 판정은 [검증](../step3_validation.md)의 criteria_gold 정의를 따른다.

## 이전 대조 기록

검증 실행 시점의 청크 파일은 53,377개, Qdrant 는 53,373개다. 4개 차이는 청크 파일을 다시 만든 세대 차이이며 Qdrant 재동기 과제에 묶여 있다. 같은 ID의 본문 불일치 · 파일 전용 ID · Qdrant 전용 ID 0개는 두 쪽이 53,372개로 같던 앞 세대의 측정이고 당시 세대로 다시 재지 않았다. 본문 50토큰 미만은 0개이고 필수 필드 누락은 tdocNumber 0 · specNumber 0 · crNumber 0 · text 0개다. 아래 원문 [P8-V01] 의 213,394 와 "아직 적재하지 않았다"는 다시 적재하기 전 상태에 대한 기록이다. 당시 컬렉션 `ran2_cr_chunks` 의 검색 CQ 결과는 42개 중 PASS 41, FAIL 1이고(criteria_gold 25개 중 PASS 24, FAIL 1 = 사후 수정 S1-03, not_testable 0), 별도 KG 행은 PASS 4, WARN 1(K-03 실제 누락 2)이다. 상세는 [검증](../step3_validation.md)에 있다. LLM 관련성 평가는 다시 실행하지 않았다.

당시 파일로 다시 잰 Appendix A 값은 다음과 같고, 아래 원문 표의 값은 다시 파싱하기 전 기록이다. [P8-V01] 53,377(header 5,956 + body 47,421). [P8-V02] 5,849/5,939 CR(98.5%), 고유 sectionId 2,897. [P8-V03] 8,874 DOCX → tdocNumber 중복 제거 6,058 → 파싱된 CR 5,939이고 파싱 실패는 0이다. 차이 119개는 식별자 없는 TSG 직접 제출 문서로 CR 이 아니다. [P8-V04] 상한 초과 0(최대 tokenCount 본문 6,491 · 헤더 6,054)이며 헤더가 나뉜 CR 은 5개다. [P8-V05] BAAI/bge-m3. 본문이 가리키는 전략 분포는 CR 단위 A 59 · B 2,697 · C 2,502 · D 681이다. 토큰은 저장 출력의 tokenCount(임베딩 토크나이저) 기준이며, 파서 로그의 토큰 합계는 HARD_MAX 분할 전 글자 수 // 4 어림이라 이 값과 다르다.

42개 CQ 중 25개는 `criteria_gold` 로 판정한다(정의는 [검증](../step3_validation.md)). 당시 검증기는 rerank 를 켜 두어(`use_rerank = True`) 후보 청크 최대 500개를 cross-encoder 로 다시 줄 세운 뒤 TDoc 마다 첫 자리만 남겨 서로 다른 TDoc 상위 10개를 만든다. 저장 결과도 rerank 를 거쳤다. criteria_gold 25개의 `rerank_pool_size` 는 S4-03(필터 결과 477개) 하나를 빼고 모두 500이다. 사후 수정 CQ S1-03 은 따로 보고한다. `noise_check`도 관찰용 PASS다. 필터의 빈 결과, header/body 모두 없음 또는 동점의 `>=` PASS를 의미 정확성으로 설명하지 않는다. K-01은 전체 TDoc의 CR/Tdoc 노드 존재를 확인한다. K-02는 Spec 번호마다 대응 노드가 하나라도 있는지를 한 행으로 센다. K-03은 Phase-7 `ran2_ts_sections` 에 있는 Spec 의 절 ID 를 정렬한 뒤 고정 시드로 20개를 고르고, exact 가 없으면 하위 절 prefix 를 페이지를 넘기며 찾는다. Phase-7 이 설계상 빼는 절(References · Void · ASN.1)은 Phase-7 파서 함수로 판정해 누락에서 빼고 따로 센다. K-05는 `38.` Spec의 앞 최대 10개 CR을 표본으로 삼고, 표본이 하나 이상이며 모든 표본 CR에 `MODIFIES_SECTION` 관계가 있을 때 PASS다. K-01·K-02·K-04는 확인할 키가 하나 이상이며 모두 조회된 경우에, K-03은 설계 제외 후 확인할 절이 하나 이상이며 모두 조회된 경우에 PASS다. 특정 절과 변경 내용의 일치 검사로 보지 않는다.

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
> Phase-6(Tdoc Vector DB)은 Tdoc 전반을 대상으로 하며, CR에 특화된 메타데이터(category, clauses affected, work item)를 활용하지 않는다.
>
> Phase-8은 CR의 변경 본문과 CR 고유 메타데이터를 Vector DB에 저장하여, "어떤 기술이 왜 변경되었는지"를 시맨틱 검색할 수 있게 한다.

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
> **Phase-4 CQ와의 관계**: Phase-4 온톨로지는 CR에 대한 CQ(Competency Question)를 정의했다. 이 중 CQ1(변경 근거 — reasonForChange, summaryOfChange, consequencesIfNotApproved)과 CQ4(Phase 1-3 연계 — modifiesSection, modifiedByCR)는 Phase-8 시맨틱 검색으로 보완된다. CQ2(Cross-Spec 영향 — affectsCoreSpec/TestSpec/OMSpec)와 CQ3(CR Pack)은 KG 영역으로 Phase-8 Vector DB scope 밖이며, Graph DB 쿼리로 해결한다.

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
| 대상 문서 | Tdoc docx | TS docx (§ Phase-7 대상 TS 집합) | CR docx ([P8-V03]) |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) | 반정형 (CR form 헤더 + TS 변경 본문) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 Heading 계층 | CR form 테이블 + TS Heading 구조 |
| KG 연결 키 | tdocNumber | sectionId | tdocNumber |
| 고유 메타데이터 | 회의, 회사, 릴리스 | TS번호, 섹션번호, 레벨 | category, workItem, clausesAffected |
| Qdrant 컬렉션 | 별도 | 별도 (WG TS Section VDB) | 별도 (WG CR Chunk VDB) |

> **Phase-6과의 차이**: Phase-6은 모든 Tdoc 유형을 다루지만, Phase-8은 CR에 특화된다. CR form 헤더(reason, summary, clauses affected)를 구조화 메타데이터로 활용하고, 변경 본문에서 TS Section 구조를 인식한다.
>
> **Phase-7과의 연결**: CR의 clausesAffected 필드와 Phase-7 sectionId를 매핑하면, "이 TS Section이 왜 이렇게 변경되었는지"를 CR 변경 본문에서 검색할 수 있다.

### 0.7 RAN2 데이터 특성

| 항목 | RAN2 | 영향 |
| --- | --- | --- |
| CR DOCX 수 | Phase-0 수집 DOCX (대규모) | 대규모. 병렬화 필수 |
| Phase-4 CR 메타 | [P4-V01] (cr_documents.json) | |
| CRPack (cover_sheets.json) | [P4-V02] | |
| Neo4j CR 노드 | Phase-1/4 적재 결과 (구현 시점 실측) | KG 연결 대상 |
| 주요 수정 TS | 38.331, 38.306, 38.300 | RRC · UE capability · Overall architecture |
| ASN.1 코드 포함 CR | 38.331(RRC) CR 일부 | 임베딩 노이즈 가능 |
| Release 분포 (값 목록) | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 | Enum 건수는 구현 파싱 결과에서 확인 |
| Category 분포 (값 목록) | F, A, B, C, D | Enum 건수는 구현 파싱 결과에서 확인 |
| 메타 소스 | cr_documents.json | |
| Phase-7 VDB TS 매핑 | 대부분의 CR이 Phase-7 VDB의 14개 TS 내 | 일부는 36.xxx/37.xxx TS로 매핑 대상 외 |

> **ASN.1 코드**: 38.331(RRC 프로토콜) CR에 ASN.1 코드(`::=`, `SEQUENCE`, `ENUMERATED` 등)가 포함됨. 임베딩 모델이 프로그래밍 언어 구문에 약할 수 있어 검색 품질에 영향 가능. Step-2에서 상세 분석.
>
> **Category 분포**: RAN2는 Cat F(오류 수정)가 대다수를 차지한다. Category 단독 필터의 실질적 유용성이 낮을 수 있음.
>
> **cr_documents.json**: reason/summary/consequences/clauses가 직접 포함되어 별도 DOCX 파싱 없이 메타데이터 활용 가능.

---

### 1. 용어 정의

Phase-8에서 사용하는 용어는 세 가지로 나뉜다.

### 기존 용어 (Phase-1/Phase-3에서 정의됨)

| 용어 | 정의 | 참조 |
| --- | --- | --- |
| **CR** | Change Request. TS 변경 요청 문서 | Phase-1 Tdoc.type = "CR" |
| **Tdoc** | Technical Document. 3GPP 회의 제출 문서 | Phase-1 Tdoc 클래스 |
| **tdocNumber** | Tdoc 고유 식별자 (예: R2-2401234) | Phase-1 Tdoc.tdocNumber |
| **sectionId** | TS Section 고유 식별자 (예: 38.331-5.3.5) | Phase-3 Section.sectionId |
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
| **Category** | CR 변경 유형. F(오류 수정), A(이전 릴리스 대응), B(기능 추가) 등 | F, A, B |
| **Cover sheet** | 동일 Work Item의 CR들을 묶어 TSG-RAN에 승인 요청하는 문서. Phase-4 온톨로지의 **CRPack** 클래스에 해당 | RP-241234 |
| **Change marking** | CR 본문에서 변경/삭제를 표시하는 revision marks (w:ins, w:del). 동의어: Track Changes, revision marks. 본 Spec은 "Change marking"으로 통일 | ins: 대부분, del: 일부 |
| **modifiesSection** | Phase-4 온톨로지에서 정의. CR이 수정하는 Section과의 구조화된 관계 (clausesAffected 문자열 → Section 노드 연결) | CR → Section(38.331-5.3.5) |
| **ASN.1 코드** | RRC 프로토콜(38.331) CR에 포함되는 Abstract Syntax Notation One 코드. 구조 정의 언어 | `::=`, `SEQUENCE`, `ENUMERATED` |

---

### 2. 데이터 소스 개요

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN2 소관 CR (Rel-15부터 19, [P8-V03]) |
| 문서 형식 | docx (3GPP CR form 템플릿) |
| 회의 | RAN2#100부터 RAN2#132 |
| 대상 TS | 38.331, 38.306, 38.300, 38.321, 36.331, 37.340, 38.304, 37.355, 38.305, 36.300 외 |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, C, D |

### 2.1 대상 TS

38.331, 38.306, 38.300, 38.321, 36.331, 37.340, 38.304, 37.355, 38.305, 36.300, 38.314, 38.322, 38.323, 38.340 외.

> 38.331(RRC)이 CR의 최다 비중을 차지한다 (구체 건수는 구현 시 cr_documents.json에서 확인). 검색 품질에 가장 큰 영향을 미치는 TS이다.

### 2.2 Work Item 분포

> Work Item별 CR 분포는 구현 데이터(cr_documents.json)에서 확인한다.

### 2.3 토큰 분포

> CR 변경 본문은 Phase-7 TS Section(대부분 500 토큰 미만)에 비해 대체로 큰 문서이다. RAN2는 38.331 대형 CR이 많아 토큰 분포가 상위에 집중될 것으로 예상.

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
| RAN2 외 WG의 CR | Scope 한정 (RAN2 소관만) |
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
| **대상 범위** | **RAN2 소관 Rel-15부터 19 CR ([P8-V03])** |
| 대상 TS | 38.331, 38.306, 38.300, 38.321, 36.331, 37.340 외 (§2.1 전체 목록 참조) |
| 대상 회의 | RAN2#100부터 RAN2#132 |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **표준화 엔지니어** | CR이 TS를 어떻게 변경했는지 파악 | "NR-DC 관련 38.331 변경 내용은?" |
| **HW/SW 엔지니어** | 특정 기술/기능의 도입 이유와 상세 변경 확인 | "conditional handover 절차가 왜 이렇게 정의됐는지?" |
| **전략/기획** | Work Item별 변경 현황과 영향 범위 파악 | "V2X sidelink에서 어떤 TS가 변경됐나?" |
| **IP/특허** | 특정 Section의 변경 근거/이력 역추적 | "38.331-5.3.5가 왜 변경됐는지 근거 찾아줘" |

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
| "conditional handover reconfiguration" | 38.331 관련 CR 변경 본문 반환 |
| "NR sidelink V2X resource allocation" | 38.331, 38.321 관련 CR (5G_V2X_NRSL) 변경 본문 반환 |
| "MBS multicast session management" | 38.331 관련 CR (NR_MBS) 변경 본문 반환 |

### 시나리오 2: Work Item별 변경 내용 집계 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Work Item에 속한 CR들의 변경 내용을 집계 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (workItem) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "NR-DC 관련 RRC 변경" | workItem=NR_newRAT-Core | 해당 WI의 CR 중 NR-DC 관련 변경 본문 반환 |
| "V2X sidelink 전체 변경 요약" | workItem=5G_V2X_NRSL-Core | 해당 WI의 CR 변경 본문 반환 → LLM 요약 |
| "positioning 관련 변경" | workItem=NR_pos-Core | 해당 WI의 CR 중 positioning 관련 변경 본문 반환 |

### 시나리오 3: TS + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드로 CR 변경 본문 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (specNumber) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "RRC connection reconfiguration" | specNumber=38.331 | 38.331 CR 중 RRC reconfiguration 관련 변경 본문 반환 |
| "UE capability 변경" | specNumber=38.306 | 38.306 CR 중 UE capability 관련 변경 본문 반환 |
| "MAC entity HARQ" | specNumber=38.321 | 38.321 CR 중 HARQ 관련 변경 본문 반환 |

### 시나리오 4: Category별 변경 내용 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 기능 도입(B) 또는 오류 수정(F)별로 CR 변경 내용 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (category) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "Rel-19에서 새로 도입된 conditional handover 기능" | category=B | Cat B CR 중 conditional handover 관련 변경 본문 반환 |
| "RRC 관련 오류 수정 내역" | category=F | Cat F CR 중 RRC 관련 변경 본문 반환 |

> **Category 분포 특성**: RAN2는 Cat F(오류 수정)가 대다수를 차지. Category 단독 필터보다 workItem/specNumber과 조합 필터가 더 유용할 수 있다.

### 시나리오 5: CR → TS Section 역추적

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS Section이 왜 변경되었는지, 어떤 CR에 의해 변경되었는지 역추적 |
| **사용자** | IP/특허, 표준화 엔지니어 |
| **검색 방식** | 메타데이터 필터 (clausesAffected) → Vector |
| **KG 의존** | 선택 (Phase-3 Section 계층 + Phase-4 modifiesSection/modifiedByCR 활용 시 정밀도 향상) |

| 질문 예시 | 검색 경로 | 기대 결과 |
| --- | --- | --- |
| "38.331-5.3.5가 왜 변경됐나?" | clausesAffected에 5.3.5 포함 CR 필터 → 해당 CR들의 reason + 변경 본문 반환 | 관련 CR 목록 |
| "38.306-4.3 관련 변경 이력" | clausesAffected에 4.3 포함 CR 필터 → 변경 본문 반환 | UE capability 관련 변경 |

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
| "38.331-5.3.5의 현재 내용과 관련된 CR 변경 이력" | TS Section 본문 임베딩 → Phase-8 Qdrant에서 유사 CR 변경 본문 검색 |

> 시나리오 6 전제: Phase-7과 Phase-8이 동일한 임베딩 모델을 사용하여 벡터 공간이 호환되어야 한다.

### 시나리오 7: Reason/Summary 기반 변경 목적 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | CR form 헤더의 Reason/Summary/Consequences 필드를 활용한 변경 목적/동기 검색. Phase-4 CQ1(변경 근거 분석) 대응 |
| **사용자** | 모든 사용자 |
| **검색 방식** | Vector (Reason/Summary/Consequences 텍스트 대상) |
| **KG 의존** | 없음 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "conditional handover를 도입한 이유" | 관련 CR reason/summary 반환 |
| "NR sidelink에서 resource allocation이 변경된 배경" | V2X 관련 CR들의 reason/summary 반환 |
| "에너지 절감을 위한 UE 동작 변경 목적" | 에너지 절감 관련 CR들의 reason/summary 반환 |

> Reason/Summary/Consequences는 CR form 헤더에서 추출된 구조화 텍스트이다 (Phase-4 CR.reasonForChange, CR.summaryOfChange, CR.consequencesIfNotApproved). 변경 본문(Part 2)과 별도로 임베딩하면, "왜 변경했는지" 검색 정밀도가 향상된다. Step-3에서 청크 설계 시 이들의 저장 방식을 결정한다.
>
> **RAN2 cr_documents.json**: reason/summary/consequences 필드의 커버리지가 매우 높음 (구체 수치는 Phase-4 파싱 결과 참조). 시나리오 7의 검색 품질이 양호할 것으로 기대.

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
| ASN.1 코드 텍스트 | 38.331 CR에 포함된 ASN.1 구조 정의 | 검색 대상에 포함 (임베딩 노이즈 가능성 인지) |
| 수식 | 수식 글(선형 표기)과 수식 설명 문맥 | 문단 · 표 칸의 제자리에 포함. 지운 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |

### 제외 (Out of Scope)

| 항목 | 이유 | 비고 |
| --- | --- | --- |
| 이미지/그림 바이너리 | 텍스트 추출 불가 |  |
| CR form 템플릿 텍스트 | 범주를 고르는 방법을 안내하는 문구 등 가이드 문구 | 검색 노이즈 |
| 변경 표지(「unchanged text omitted」 등) | 변경 없는 부분과 바뀐 자리의 시작 · 끝 표시용 | 검색 가치 없음. 판정 규칙은 §2.8.4 |
| 변경 추적 표시 없는 절 | 표시가 있는 CR 에서 옮겨 적은 표준 글 | 아래 주의 |
| Change History 테이블 | CR form 하단 이력 테이블 | 메타데이터로 이미 파싱 |
| RAN2 외 WG CR | Scope 한정 | 향후 확장 가능 |
| Cross-Spec 영향 관계 시맨틱 검색 | Phase-4 CQ2는 KG 쿼리로 해결 | Other specs affected는 메타데이터로 저장하되, 시맨틱 검색 대상은 아님 |

> 주의: 변경 추적 표시(삽입 · 삭제 · 이동 · 서식 변경)가 하나라도 있는 CR 에서 표시가 없는 절은 바뀐 자리를 찾기 쉽게 옮겨 적은 표준 글이고 그 CR 이 바꾼 글이 아니므로 Strategy C 본문 청크로 만들지 않는다(`cr_revision_marks`). 표시가 하나도 없는 CR 은 모든 절을, 표시가 있는 CR 에서도 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 글자에 밑줄 · 취소선을 직접 건 절(변경 추적 없이 손으로 적은 고침)은 남긴다. 첫 제목 앞 글은 늘 남기고 Strategy B · D 는 그대로다. 글자 색과 형광 강조는 판정에 쓰지 않는다(색은 ASN.1 · 참조 글에 늘 붙고, 형광 강조는 생략 표지에 붙는다). 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별(tdocNumber · specNumber · 절 번호)로 남고, 청크 파일 metadata 의 같은 이름 칸에는 뺀 절 수가 남는다.
>
> 근거: `R2-2314072` 는 38.322 102 절을 옮겨 적고 3.1 한 절만 고쳤다. 이 WG CR 무작위 300 건 표본에서 표시가 있는 CR 은 150 건이었고, 그 CR 들에서 표시 없는 절 13,448 개를 빼고 1,513 개를 남겼다. 뺀 절 가운데 색이 붙은 절이 6,085 개, 형광 강조 61 개, 밑줄 26 개, 취소선 7 개였다. 밑줄 · 취소선 절은 손 표기일 수 있어(`R2-2008286` 5.5.3.3 은 밑줄 친 구절만 있다) 남기는 규칙을 더했다. 그 규칙을 넣은 뒤 무작위 62 건 표본에서 12 건이 4,717 절을 뺐다.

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

---

### 1.8 Phase-6 검색 시나리오와의 관계

| Phase-6 시나리오 | Phase-8 대응 | 비고 |
| --- | --- | --- |
| 1. 기술 키워드 → Tdoc | 시나리오 1: 기술 키워드 → CR | Phase-8은 CR에 특화 + CR 고유 메타 활용 |
| 2. 회사 + 기술 → Tdoc | 시나리오 2~4: 메타 필터 + 키워드 | Phase-8은 workItem, category 등 CR 고유 필터 |
| 3. Resolution → Tdoc | 직접 대응 없음 | Resolution은 Phase-8 scope 밖 |
| 4. Spec 조항 → Tdoc | 시나리오 5: CR → TS Section 역추적 | 방향이 반대 |
| 5. 시맨틱 검색 | 시나리오 1, 7 |  |

> **Phase-6과의 관계**: Phase-6은 모든 Tdoc을 대상으로 범용 검색. Phase-8은 CR에 특화되어 category, workItem, clausesAffected 등 CR 고유 메타데이터를 활용한 정밀 검색을 제공한다.

---

### 1.9 설계 결정 노트

### 1.9.1 Reason/Summary/Consequences의 저장 방식

| 항목 | 내용 |
| --- | --- |
| **결정** | Step-3에서 최종 결정. 세 가지 옵션 비교 후 선택 |
| **옵션 A** | 별도 청크: Reason+Summary+Consequences를 독립 청크로 저장 (시나리오 7 특화) |
| **옵션 B** | 변경 본문 청크에 prepend: 각 청크 앞에 Reason/Summary/Consequences 텍스트 병합 |
| **옵션 C** | 메타데이터 필드: Qdrant 메타데이터에 문자열로 저장 (필터링만, 시맨틱 검색 불가) |
| **근거** | Reason/Summary/Consequences는 평균 1~2문장으로 짧아서 단독 임베딩 시 정보 밀도가 낮을 수 있음. 변경 본문과의 문맥적 연결도 중요. RAN2는 커버리지 99.7%로 양호 |

### 1.9.2 Change marking (ins/del) 처리 방식

| 항목 | 내용 |
| --- | --- |
| **결정** | ins + del 텍스트 모두 추출하여 검색 대상에 포함 |
| **읽는 방식** | 변경 본문 문단과 표 칸 문단은 `docx_text.chunk_text(deleted=MARK)` 로 읽는다. 들어간 글(`w:ins`)은 그대로 넣고, 지운 글(`w:del`)은 `[DEL]…[/DEL]` 로 감싸 제자리에 넣는다. 지운 글 안의 수식도 같은 표지 안에 든다 |
| **지운 표 행** | 행 지움 표시(`w:trPr/w:del`)가 있는 행은 칸 글 전체를 `[DEL]…[/DEL]` 로 한 번 감싼다(`docx_text.table_rows(deleted=MARK)`) |
| **제목** | 절 제목은 지운 글과 수식을 빼고 읽는다. 그렇게 읽어 빈 제목(CR 이 통째로 지운 절)이면 지운 글까지 읽는다 |
| **근거** | del 텍스트는 "이전에 어떤 내용이었는지" 검색할 때 가치가 있음. ins만 추출하면 변경의 전후 맥락이 소실됨 |
| **메타데이터** | 블록별 changeType(ins/del/unchanged) 필드는 두지 않는다. 지운 글은 청크 본문의 `[DEL]…[/DEL]` 표지로 구분한다 |

### 1.9.3 ASN.1 코드 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 코드를 검색 대상에 포함 |
| **근거** | 38.331 CR 상당수에 포함 (분포는 Phase-7 §2.5 ASN.1 스냅샷 참조). ASN.1 코드는 RRC 파라미터 정의를 담고 있어 "어떤 IE가 추가되었는지" 검색 시 가치가 있음. 임베딩 모델의 코드 이해 한계는 인지하되, 제외 시 정보 손실이 더 큼 |
| **trade-off** | 임베딩 노이즈 가능. Step-4에서 ASN.1 포함 CR의 검색 품질을 별도 검증 |

### 1.9.4 Phase-7 TS 매핑 범위

| 항목 | 내용 |
| --- | --- |
| **결정** | 대부분의 CR이 Phase-7 VDB TS 범위에 매핑, 일부는 외부 TS |
| **근거** | Phase-7 VDB는 RAN2 소관 TS 집합만 포함. 36.xxx/37.xxx의 대상 여부도 Phase-7의 개별 TS 목록으로 판단한다(37.324 SDAP 포함). Phase-7에 없는 TS의 CR은 clausesAffected 검색과 Cross-DB 교차 검색의 지원 범위를 구분한다. clausesAffected → sectionId 매핑 커버리지 실측은 [P8-V02] |

### 1.9.5 시나리오 6 (Cross-DB) 우선순위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 우선순위 "낮음"으로 설정 |
| **근거** | Phase-7과 동일 임베딩 모델 사용이 전제. Phase-7 + Phase-8 모두 구현 완료 후에야 검증 가능 |
| **trade-off** | CR ↔ TS 연결이 핵심 사용 사례이나, 시나리오 5(clausesAffected 기반)로 메타데이터 수준에서 먼저 해결 가능 |

### 1.9.6 Cover sheet의 활용 범위

| 항목 | 내용 |
| --- | --- |
| **결정** | 메타데이터로만 활용, 별도 청크 생성 안 함 |
| **근거** | Cover sheet는 CR 목록 테이블이며, 개별 CR의 메타데이터(RP번호, Work Item, 승인 회의)를 보완하는 용도. 검색 대상으로서의 독립 가치 없음 |

### 1.9.7 Phase-4 CQ와의 역할 분담

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-4 CQ 중 Phase-8이 시맨틱 검색으로 보완하는 범위를 명확히 구분 |
| **CQ1 (변경 근거)** | Phase-8 시나리오 7로 시맨틱 검색 지원. KG에서는 exact match만 가능하던 reason/summary/consequences를 의미 기반으로 검색 |
| **CQ2 (Cross-Spec)** | Phase-8 scope 밖. Other specs affected 정보는 메타데이터로 저장하되 검색은 KG 쿼리 |
| **CQ3 (CR Pack)** | Phase-8 scope 밖. Cover sheet(CRPack) 정보는 메타데이터(crPackId, tsgMeeting)로 저장. 검색은 KG 쿼리 |
| **CQ4 (연계 분석)** | 시나리오 5, 6으로 부분 지원 |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN2 소관 CR (Rel-15부터 19, [P8-V03]) |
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
├─────────────────────────────────────────┤
│  Part 2: 변경 본문 (TS 텍스트)            │
│  ┌─────────────────────────────────────┐ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.3.5 RRC reconfiguration │ │
│  │ 변경된 문단 (change marking 포함)    │ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.3.5.4 Reconfiguration   │ │
│  │ 변경된 문단                          │ │
│  │ [ASN.1 코드 블록 — 38.331 CR만]      │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

---

### 2.3 CR form 헤더 필드

| 필드 | 파싱 소스 | 예시 | 비고 |
| --- | --- | --- | --- |
| TS번호 | 파일명 / cr_documents.json | 38.331 | spec 필드 |
| CR번호 | 파일명 / cr_documents.json | CR1234 | cr_number 필드 |
| Tdoc번호 | 파일명 / cr_documents.json | R2-2401234 | tdoc_number 필드 |
| Title | cr_documents.json / CRPack | "Conditional handover correction" (설명용 예시) | title 필드 |
| Source | CRPack entries | Nokia, Samsung, Huawei | source 필드 |
| Category | CRPack entries | F, A, B, D, C | category 필드 |
| Work Item | CRPack entries | NR_newRAT-Core | work_item 필드 |
| Reason for change | cr_documents.json | "CHO 지원 추가" (설명용 예시) | JSON 키: `reason_for_change` |
| Summary of change | cr_documents.json | "조건 설명 보완" (설명용 예시) | JSON 키: `summary_of_change` |
| Clauses affected | cr_documents.json | "5.3.5, 5.3.5.4" | JSON 키: `clauses_affected` |
| Consequences if not approved | cr_documents.json | "UE 구현에 따라 동작이 달라질 수 있음" (설명용 예시) | JSON 키: `consequences_if_not_approved` |
| Release | 파일명 / CRPack | Rel-15부터 19 | release 필드 |

> **RAN2 메타 소스**: RAN1은 cr_extensions.jsonld를 사용하나, RAN2는 cr_documents.json이 유일한 메타 소스. reason/summary/consequences/clauses가 직접 포함되어 있어 DOCX 파싱 없이 메타데이터 활용 가능.
>
> **CRPack entries**: cover_sheets.json의 `crpacks[].cr_entries[]`. spec, cr_number, category, work_item, source 등 포함. CRPack 건수는 [P4-V02] 참조.

---

### 2.4 변경 본문 구조 특성

### 2.4.1 Heading 구조

| 항목 | 값 |
| --- | --- |
| Heading 스타일 | Heading4 최다 (공백 없음) |
| Heading 유무 | 구현 시 실측 |

> **RAN2 Heading 패턴**: 문단의 styleId 를 `word/styles.xml` 에서 스타일 이름과 개요 수준으로 바꾼 뒤 HEADING_LEVEL_MAP(`Heading 1` ~ `Heading 7`, 공백 없는 `Heading1` ~ `Heading9`, 부록 `Heading 8` · `Heading 9`)으로 매핑하고, 이름이 표에 없으면 개요 수준을 쓴다. styleId 를 그대로 맞추던 방식이 놓친 제목과 측정값은 [CR 파싱 구현 문서](../step1_cr_parsing.md)의 주의에 있다.

### 2.4.2 ASN.1 코드 블록

| 항목 | 값 |
| --- | --- |
| ASN.1 포함 CR | 38.331 CR 일부 (추정) |
| ASN.1 패턴 | `::=`, `SEQUENCE`, `ENUMERATED`, `CHOICE`, `BIT STRING` |
| 위치 | 변경 본문 내 TS Heading 사이에 삽입 |

> ASN.1 코드는 RRC 프로토콜의 IE (Information Element) 구조를 정의한다. 38.331은 CR 건수 1위 TS이므로 전체 규모에서 유의미한 비중을 차지한다.

---

### 2.5 TS별 CR 분포

> TS별 CR 건수는 구현 시 cr_documents.json 파싱 결과에서 확인한다.
> 주요 상위 TS 목록 (건수 내림차순, 값은 구현 결과 참조):

| TS | 비고 |
| --- | --- |
| 38.331 | RRC 프로토콜. CR 최다. ASN.1 포함 |
| 38.306 | UE capability |
| 38.300 | Overall architecture |
| 38.321 | MAC |
| 36.331 | LTE RRC |
| 37.340 | NR multi-connectivity |
| 38.304 | Idle mode |
| 37.355 | LPP |
| 38.305 | NG-RAN positioning |
| 36.300 | LTE architecture |

> 38.331이 전체에서 가장 큰 비중을 차지한다. 집중도 및 구체 비율은 구현 파싱 결과에서 확인.

---

### 2.6 Release 분포 (값 목록)

Release 값: Rel-15, Rel-16, Rel-17, Rel-18, Rel-19. 각 Release별 건수/비중은 구현 시 cr_documents.json에서 확인한다.

---

### 2.7 Work Item 분포 (값 목록)

Work Item 상위 값: NR_newRAT-Core, 5G_V2X_NRSL-Core, TEI16, NR_pos-Core, TEI17 등. 각 Work Item별 건수는 구현 파싱 결과에서 확인한다.

---

### 2.8 특수 요소 처리

| 요소 | Vector DB용 처리 |
| --- | --- |
| **수식 (OMML · 수식 개체)** | ✅ 선형 표기 글로 바꿔 제자리에 포함. 지운 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |
| **이미지** | ❌ 바이너리 제외 |
| **본문 테이블** | ✅ 셀 텍스트 추출 → 해당 청크에 포함 |
| **CR form 테이블** | ❌ Part 1 영역. 메타데이터로 별도 파싱 |
| **ASN.1 코드** | ✅ 텍스트로 추출 → 해당 청크에 포함. 임베딩 노이즈 가능성 인지 |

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
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 고르는 CR 문서 6,056 개(`collect_cr_files`)를 경로 글자 순으로 늘어놓고 20 개마다 하나씩 고른 300 개를 쟀다. 28 개 문서에 수식이 있다. 지우지 않은 수식 362 개(OMML 316 · 수식 개체 46) 가운데 218 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 185 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 124 개 가운데 94 개(75.8%)가 수식에만 나온다(38331_CR4667r4_(Rel-18)_R2-2406124.docx 는 수식 26 개, 식별자 11 개 가운데 8 개). 표본에는 지운 변경 표시 안의 수식이 없었다. 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 청크를 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 CR 양식 표와 변경 본문 밖 글의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

### 2.8.2 테이블 처리

| 구분 | 처리 |
| --- | --- |
| CR form 테이블 | Part 1 파싱 대상. 메타데이터 추출 |
| 본문 테이블 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |

### 2.8.3 ASN.1 코드 처리

| 처리 | 설명 |
| --- | --- |
| ASN.1 텍스트 | 일반 텍스트로 추출. 인덴트/구조 보존 |
| IE 이름 | `RRCReconfiguration ::=` 등에서 IE 이름이 검색 가치 있음 |
| 구문 키워드 | `SEQUENCE`, `ENUMERATED`, `OPTIONAL` 등은 노이즈. 그러나 IE 이름과 함께 포함되므로 제거하지 않음 |
| Step-4 검증 | ASN.1 포함 CR의 검색 품질을 별도 테스트 케이스로 검증 |

### 2.8.4 변경 표지 문단 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | 바뀐 자리의 시작 · 끝 · 생략을 알리는 변경 표지(「<End of modified section 1>」 · 「<< Unchanged sections omitted >>」 등)는 변경 본문 청크에 넣지 않는다. 문단, 문단에 고정된 글상자 글, 표 행에 같은 판정(`_is_change_marker`)을 건다 |
| **판정 규칙** | RAN1 Phase-8 파서와 같은 규칙이다(대시 규칙 · 낱말 규칙 · 동반 단어 · 붙여 쓴 낱말 · 절 번호 · `omit` · 본문으로 두는 꼴 · 표 행). 규칙 전문은 [RAN1 CR Spec](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 에 있다 |

---

### 2.9 청크 전략 분류 (예비)

분석 결과를 종합하면, CR은 4가지 청크 전략으로 분류된다. RAN1과 동일한 4전략 체계.

| 전략 | 기준 | 대표 CR |
| --- | --- | --- |
| **A. 헤더 전용** | body 극소형 | 극소형 CR |
| **B. 단일 청크** | body 일반 | 소형 CR |
| **C. Section 분할** | Heading 다수 | 중~대형 CR (Heading 기반) |
| **D. 토큰 기반 분할** | Heading 미보유·소수 + body 대형 | 대형 CR (Heading 없음) |

> 각 전략별 CR 수는 구현 시 실측한다. RAN2는 38.331(대형 CR 다수)이 주력이므로 전략 C 비율이 높을 것으로 예상.
>
> Step-3에서 각 전략의 상세 설계(청크 크기, 오버랩, 메타데이터)를 결정한다.

---

### 2.10 Phase-4 온톨로지 매핑

| Phase-4 속성 | Phase-8 데이터 소스 | 처리 |
| --- | --- | --- |
| reasonForChange (DP) | cr_documents.json reason | 검색 대상 텍스트 |
| summaryOfChange (DP) | cr_documents.json summary | 검색 대상 텍스트 |
| consequencesIfNotApproved (DP) | cr_documents.json consequences | 검색 대상 텍스트 |
| modifiesSection (OP) | clausesAffected → sectionId | Qdrant 메타데이터 배열 |
| belongsToCRPack (OP) | Cover sheet → CRPack | Qdrant 메타데이터 |
| affectsCoreSpec (OP) | "Other specs affected" | 메타데이터 저장 (검색 대상 아님) |

---

### 2.11 TS별 CR 문서 특성 요약

| TS | 주요 특성 | 청크 고려사항 |
| --- | --- | --- |
| **38.331** | RRC 프로토콜. ASN.1 포함. 대형 CR 다수 | Section 분할 중심. ASN.1 블록 처리 |
| **38.306** | UE capability | 대부분 단일/소규모 Section |
| **38.300** | Overall architecture | 구조 설명 텍스트 중심 |
| **38.321** | MAC | 절차/타이머 관련 변경 |
| **36.331** | LTE RRC. specSeries=36 | LTE 전용 필터 |
| **37.340** | NR multi-connectivity | NR-DC 관련 변경 |
| **38.304** | Idle mode | 셀 선택/재선택 |
| **기타** | 37.355, 38.305, 36.300 외 | 대부분 단일 청크 |

> TS별 CR 건수는 구현 시 cr_documents.json에서 확인한다 (§2.5와 동일 출처).

---

### 2.12 Phase-7과의 구조 비교

| 항목 | Phase-7 (TS) | Phase-8 (CR) | 차이 원인 |
| --- | --- | --- | --- |
| 문서 수 | TS 집합 (§2.1 목록 참조) | [P8-V03] | CR은 기능별 개별 문서 |
| Heading 완전성 | 100% (모든 Section) | 실측 예정 | CR은 발췌본이므로 Heading 불완전 가능 |
| 특수 요소 | 수식, 테이블 | 수식, 테이블, ASN.1 | ASN.1은 RAN2 고유 |
| Change marking | 없음 | ins + del 포함 | CR 고유 특성 |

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
> - 옵션 A는 헤더 텍스트가 독립 임베딩 최소 크기를 초과하므로 품질 확보 가능

### 3.1.2 Phase-7과의 차이

| 항목 | Phase-7 (TS) | Phase-8 (CR) |
| --- | --- | --- |
| 청크 단위 | 1 Section = 1 Chunk (고정) | **4전략 분기** (A/B/C/D) |
| 헤더 청크 | 없음 | CR당 1개 (Reason+Summary+Consequences) |
| 분할 대상 | 10K+ 극초대형만 | Heading 기반 + 토큰 기반 혼합 |
| ASN.1 | 없음 | 38.331 CR에 포함 |

---

### 3.2 4전략 청크 설계

### 전략 A: 헤더 전용 (body < 100 tok)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 100 토큰 미만 |
| 청크 | **헤더 청크 1개만**. 본문 청크 생성하지 않음 |
| 근거 | 본문이 극소형이므로 독립 임베딩 품질 낮음. 본문을 헤더 청크 텍스트에 붙여 헤더 청크 하나로 검색한다 |
| 본문 처리 | 헤더 청크 텍스트 끝에 `Change text: {본문}` 으로 붙여 임베딩하고, 메타데이터(bodySnippet 필드)에도 본문 전체를 둔다 |

### 전략 B: 단일 청크 (body < 2K tok)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 100~2,000 토큰. Heading 유무 불문 |
| 청크 | **헤더 청크 1개** + **본문 청크 1개** |
| 근거 | 분할 불필요한 크기. 1개 청크가 전체 변경 내용을 포함 |

### 전략 C: Section 분할 (Heading ≥ 2)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 2K+ 토큰 & Heading 2개 이상 |
| 청크 | **헤더 청크 1개** + **Section별 본문 청크 N개** |
| 분할 기준 | 스타일 이름·개요 수준을 해석한 Heading 매핑을 Section 경계로 사용(§2.4.1) |
| Section 초과 시 | Section 내 토큰이 최대 청크 크기를 초과하면 문단 경계에서 추가 분할 |
| 근거 | Phase-7과 동일한 접근. Heading이 의미 단위와 일치 |

### 전략 D: 토큰 기반 분할 (Heading 미보유·소수 + body 대형)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 대형 + Heading 미보유·소수 (구체 임계값 — 구현 설정) |
| 청크 | **헤더 청크 1개** + **토큰 기반 본문 청크 N개** |
| 분할 기준 | 문단 경계(`split_by_tokens`). 변경 표지 문단은 본문에서 빼므로 분할 경계로 쓰지 않는다(§2.8.4) |
| 조각 크기 | (구현 설정 참조) |
| 오버랩 | (구현 설정 참조) |
| 근거 | Heading이 없어 Section 단위 분할 불가 |

---

### 3.3 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| **작은 절 청크 병합 기준** | (구현 설정 참조) | 전략 C 본문 절 청크 | 기준 미만이면 이웃 청크에 병합한다. 이웃이 없는 단독 청크는 남을 수 있다 |
| **최대 청크** | (구현 설정 참조) | 본문 청크 | 목표 크기. 초과 시 분할 |
| **헤더 청크** | 실측 | CR당 1개 | 보통 한 청크. 6,500토큰 상한을 넘으면 HARD_MAX 행대로 쪼갠다 |
| **오버랩** | (구현 설정 참조) | 분할된 청크 간 | 문맥 유지용. 전략 C 초과 분할, 전략 D에 적용. 분할(`split_by_tokens`)은 다음 문단을 넣으면 조각 목표를 넘어도, 앞 조각에서 넘겨받은 오버랩을 뺀 새 글이 최소 청크(`MIN_CHUNK_TOKENS`) 미만이면 끊지 않는다 |
| **HARD_MAX (절대 상한)** | [P8-V04] 토큰 | 모든 청크 | CR 별(TDoc) header 목록과 body 목록에 따로 건다(`_harden_keep_prefix`). 상한을 넘는 청크가 없으면 공용 `enforce_hard_max` 결과 그대로다. 넘는 청크는 첫머리 CR 표지(header `[CR x for spec]`, body `[CR x …]`)를 떼고 상한에서 표지 토큰을 뺀 크기로 공용 함수로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 조각 ID 는 부모 ID 에 `-NNN` 을 붙이고(겹치면 다음 빈 번호) 목록 전체의 chunkIndex · totalChunks 를 다시 매기며, 전략 D 의 `Part i/N` 은 최종 본문 순번 · 개수로 고친다. 표지를 붙인 조각이 상한을 넘으면 넘은 만큼 자르는 크기를 줄여 다시 자른다 |
| **EMBEDDING_MODEL** | [P8-V05] | - | 모델 한계 8,192 토큰. chunker 변경 시 한계 일치 검증 필수 |

---

### 3.4 메타데이터 스키마

### 3.4.1 공통 메타데이터 (모든 청크)

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "R2-2401234-body-003" | 조회/업데이트 |
| **tdocNumber** | String | Tdoc 번호 (**KG 연결 키**) | "R2-2401234" | KG 연결 (Phase-1) |
| **chunkType** | String | 청크 유형 | "header" / "body" | 시나리오 7 vs 1~6 분리 |
| **specNumber** | String | 대상 TS 번호 | "38.331" | 필터링 (시나리오 3) |
| **crNumber** | String | CR 번호 | "CR1234" | 식별 |
| **category** | String | CR 카테고리 | "F" / "B" | 필터링 (시나리오 4) |
| **workItem** | String | Work Item | "NR_newRAT-Core" | 필터링 (시나리오 2) |
| **meeting** | String | 회의 | "RAN2#120" | 필터링 |
| **source** | String | 제출 회사 | "Samsung" | 필터링 |

### 3.4.2 본문 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | 변경 Section 목록 | ["5.3.5", "5.3.5.4"] | 필터 (시나리오 5). Phase-4 modifiesSection |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.331-5.3.5"] | Phase-7 연결 키 |
| **chunkSectionId** | String | 이 청크가 속한 Section (전략 C) | "38.331-5.3.5" | Section 단위 식별 |
| **chunkIndex** | Integer | 분할 시 순번 (0-based) | 0, 1, 2 | 순서 복원 |
| **totalChunks** | Integer | 해당 CR의 총 본문 청크 수 | 5 | 문맥 정보 |
| **strategy** | String | 적용된 청크 전략 | "A" / "B" / "C" / "D" | 디버깅/분석 |

### 3.4.3 헤더 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **title** | String | CR 제목 | "Conditional handover correction" (설명용 예시) | 결과 표시 |
| **bodySnippet** | String | 본문 첫 200자 (전략 A 시 전체) | "프로토콜 설명용 예시" | 미리보기 |
| **crPackId** | String | Cover sheet RP번호 | "RP-241234" | Phase-4 CRPack 연결 |
| **tsgMeeting** | String | TSG 회의 (Cover sheet) | "RAN#106" | Phase-4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | 변경 Section 목록 | ["5.3.5", "5.3.5.4"] | Phase-4 modifiesSection. 시나리오 5 지원 |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.331-5.3.5"] | Phase-7 연결 키. 시나리오 6 지원 |

---

### 3.5 chunkId 생성 규칙

| 청크 유형 | 패턴 | 예시 |
| --- | --- | --- |
| 헤더 청크 | `{tdocNumber}-header` | "R2-2401234-header" |
| 본문 청크 (단일) | `{tdocNumber}-body-000` | "R2-2401234-body-000" |
| 본문 청크 (분할) | `{tdocNumber}-body-{NNN}` | "R2-2401234-body-003" |

---

### 3.6 헤더 청크 텍스트 구성

헤더 청크의 임베딩 대상 텍스트 템플릿:

```
[CR {crNumber} for {specNumber}]
Reason for change: {reasonForChange}
Summary of change: {summaryOfChange}
Consequences if not approved: {consequencesIfNotApproved}
Change text: {변경 본문}          (전략 A 만)
```

> 필드명("Reason for change:" 등)을 텍스트에 포함하면 "변경 이유"로 검색 시 관련 청크 매칭 확률이 높아진다.
> 전략 A 만 `Change text:` 줄을 붙인다. 변경 표지 문단(`<End of modified section>` 따위)을 본문 토큰에서 빼면 B 였던 짧은 CR 이 A 로 내려온다. 헤더만 임베딩하면 그 CR 의 변경 내용이 검색에서 사라진다(예: RAN4 R4-1913520 의 CSI-RS/SSB beam correspondence 문장은 본문에만 있다). 본문이 100 토큰 미만이라 헤더 청크의 Reason/Summary 를 흐리지 않는다.

---

### 3.7 본문 청크 텍스트 구성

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

### 전략 D (토큰 분할)

```
[CR {crNumber} | {specNumber} | Part {chunkIndex+1}/{totalChunks}]
{해당 범위의 변경 본문 텍스트}
```

---

### 3.8 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | WG CR Chunk VDB | Phase-7 TS Section 컬렉션과 별도 (컬렉션명 — Appendix A) |
| 벡터 차원 | 임베딩 모델에 따라 결정 | Phase-7과 동일 모델 사용 권장 (시나리오 6 Cross-DB) |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | [P8-V01] | 실측 |
| 페이로드 인덱스 | chunkType, specNumber, category, workItem, meeting, clausesAffected | 필터링용 |

---

### 3.9 KG 연결 설계

| 연결 | Phase-8 Qdrant | → | KG/다른 VDB | 키 |
| --- | --- | --- | --- | --- |
| CR → Phase-1 Tdoc | tdocNumber | → | Neo4j CR 노드 | tdocNumber |
| CR → Phase-7 TS Section | sectionIds[] | → | Qdrant WG TS Section VDB | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack 노드 | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section 노드 | sectionId (modifiesSection) |

---

### 3.10 출력 파일

CR 청크 파싱(`01_parse_cr_chunks.py`)은 WG 디렉토리 아래에 파일 두 개를 쓴다. CR별 하위 디렉토리나 헤더 청크 별도 파일은 만들지 않으며, 헤더 청크는 `chunkType` 으로 본문 청크와 구분한다.

```
vectordb/parsed/cr/RAN2/
├── ran2_cr_chunks.json      # 전체 청크 + 메타데이터 (Vector DB 적재 입력)
└── parse_stats.json          # 파싱 통계
```

표지(cover sheet) 메타데이터는 이 단계의 산출이 아니라 입력이다. Phase-4 가 만든 `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json` 과 `cr_documents.json` 을 읽어 청크 메타데이터에 붙인다.

---

### 3.11 청크 예시

### 헤더 청크 예시 (합성)

```json
{
  "chunkId": "R2-2401234-header",
  "chunkType": "header",
  "tdocNumber": "R2-2401234",
  "specNumber": "38.331",
  "crNumber": "CR1234",
  "category": "F",
  "workItem": "NR_newRAT-Core",
  "meeting": "RAN2#120",
  "source": "Nokia",
  "title": "Conditional handover correction",
  "crPackId": "RP-241234",
  "clausesAffected": ["5.3.5", "5.3.5.4"],
  "sectionIds": ["38.331-5.3.5", "38.331-5.3.5.4"],
  "bodySnippet": "<illustrative protocol text>",
  "text": "[CR CR1234 for 38.331]\nReason for change: <illustrative rationale>\nSummary of change: <illustrative summary>\nConsequences if not approved: <illustrative consequence>"
}
```

### 본문 청크 예시 (합성, 전략 C — Section 분할)

```json
{
  "chunkId": "R2-2401234-body-002",
  "chunkType": "body",
  "tdocNumber": "R2-2401234",
  "specNumber": "38.331",
  "crNumber": "CR1234",
  "category": "F",
  "workItem": "NR_newRAT-Core",
  "meeting": "RAN2#120",
  "source": "Nokia",
  "clausesAffected": ["5.3.5", "5.3.5.4"],
  "sectionIds": ["38.331-5.3.5", "38.331-5.3.5.4"],
  "chunkSectionId": "38.331-5.3.5.4",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "[CR CR1234 | 38.331 | Section 5.3.5.4]\n<illustrative section change text>"
}
```

---

### 3.12 설계 결정 노트

### 3.12.1 2-청크 구조 (헤더/본문 분리) 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | Reason/Summary/Consequences를 별도 헤더 청크로 분리 |
| **근거** | (1) 시나리오 7은 변경 목적/동기 검색, 시나리오 1~6은 변경 내용 검색으로 검색 의도가 다름. (2) 헤더 텍스트가 독립 임베딩 최소 크기를 초과. (3) chunkType 필터로 검색 대상 분리 가능 |
| **Phase-4 대응** | CQ1(변경 근거)에 특화된 검색 경로 제공 |

### 3.12.2 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 헤더 청크와 본문 청크를 하나의 컬렉션(WG CR Chunk VDB)에 저장 |
| **근거** | chunkType 필터로 헤더/본문 분리 가능. 별도 컬렉션은 관리 복잡도만 증가 |

### 3.12.3 ASN.1 코드의 청크 내 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 코드를 일반 텍스트와 동일하게 해당 Section 청크에 포함 |
| **근거** | ASN.1 블록을 별도 분리하면 IE 이름과 주변 문맥이 단절됨. 포함 시 "어떤 IE가 추가되었는지" 검색 가능 |
| **trade-off** | ASN.1 코드가 긴 경우 청크 크기 증가. 전략 C/D의 분할 로직으로 자연 해결 |

### 3.12.4 오버랩 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 분할 시 오버랩 적용 (Phase-7 대비 증가) |
| **근거** | CR 변경 본문은 TS Section 내 연속 텍스트이므로 문맥 의존성이 높음. 분할 경계에서 문맥 손실 최소화 |

### 3.12.5 clausesAffected 배열 저장 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | clausesAffected를 문자열 배열로 저장 (Qdrant match_any 필터 사용) |
| **근거** | CR당 복수 clause 존재. 시나리오 5에서 특정 clause 포함 CR 필터 필수 |
| **Phase-4 대응** | modifiesSection OP의 VDB 구현 |

---

### 3.13 청크 수 (구현 전 설계 vs 실측)

구현 전 설계는 4-Strategy 비중 추정 기반. 실측 비중·CR 수는 Appendix A [P8-V01] 참조.

> **추정-실측 괴리 주석**: RAN2 데이터 특성상 소형 CR 비중이 추정치보다 낮고, Heading 미보유·소수 대형 CR이 예상보다 많아 토큰 분할(D) 비중이 대폭 증가 (특히 running CR). 실측 비중을 기준으로 사용하며, 추정치는 설계 근거 기록용.

---

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1에서 정의한 7개 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |
| 범위 | CR 전체 (PoC 분리 불필요) |
| 특수 사항 | 2-청크 구조(헤더/본문) 검증 포함. ASN.1 포함 CR 검증 포함 |

---

### 4.2 성공 기준 정의

| 지표 | 설명 | 기준 | 비고 |
| --- | --- | --- | --- |
| **메타데이터 정확성** | 반환된 청크의 tdocNumber, specNumber, workItem 등이 정확한가 | 100% | 필수 |
| **KG 연결 정확성** | tdocNumber로 Neo4j CR 노드와 연결 가능한가 | 100% | 필수 |
| **chunkType 분리** | 헤더/본문 필터링이 정확하게 동작하는가 | 100% | 시나리오 7 핵심 |
| **전략 분할 정확성** | 4전략 분할 결과가 Step-3 설계와 일치하는가 | 100% | 구현 검증 |

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드로 CR 변경 내용 검색 (Vector 단독)

| # | 테스트 질문 | 기대 CR | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "conditional handover reconfiguration" | 38.331 관련 CR 본문 청크 | Recall@10 |
| 1-2 | "NR sidelink V2X resource allocation" | 38.331/38.321 V2X 관련 CR 본문 청크 | Recall@10 |
| 1-3 | "MBS multicast session management" | 38.331 NR_MBS 관련 CR 본문 청크 | Recall@10 |
| 1-4 | "NR-DC bearer configuration" | 37.340 NR-DC 관련 CR 본문 청크 | Recall@10 |
| 1-5 | "positioning measurement reporting" | 38.305/37.355 positioning 관련 CR 본문 청크 | Recall@10 |
| 1-6 | "UE capability enquiry procedure" | 38.306 관련 CR 본문 청크 | Recall@10 |

### 시나리오 2: Work Item별 변경 내용 집계 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "RRC 변경" | workItem=NR_newRAT-Core | 해당 WI의 CR 중 RRC 관련 본문 | Recall@5 |
| 2-2 | "sidelink 전체 변경 요약" | workItem=5G_V2X_NRSL-Core | 해당 WI의 CR 본문 전체 반환 | 100% 커버리지 |
| 2-3 | "positioning 관련 변경" | workItem=NR_pos-Core | 해당 WI의 CR 중 positioning 관련 본문 | Recall@5 |

### 시나리오 3: TS + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 3-1 | "RRC connection reconfiguration" | specNumber=38.331 | 38.331 CR 중 관련 CR | Recall@5 |
| 3-2 | "UE capability" | specNumber=38.306 | 38.306 CR 중 관련 CR | Recall@5 |
| 3-3 | "MAC HARQ process" | specNumber=38.321 | 38.321 CR 중 관련 CR | Recall@5 |

### 시나리오 4: Category별 변경 내용 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 4-1 | "conditional handover 새 기능" | category=B | Cat B CR 중 CHO 관련 | Recall@5 |
| 4-2 | "RRC 오류 수정" | category=F | Cat F CR 중 RRC 관련 | Recall@5 |
| 4-3 | "V2X 기능 도입" | category=B, workItem=5G_V2X_NRSL-Core | 복합 필터 동작 확인 | Recall@5 |

### 시나리오 5: CR → TS Section 역추적 (메타 필터 → Vector)

| # | 테스트 질문 | 검색 경로 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 5-1 | "38.331-5.3.5가 왜 변경됐나?" | clausesAffected에 5.3.5 포함 CR 필터 → reason + 변경 본문 | 관련 CR 목록 반환 | Recall@10 |
| 5-2 | "38.306-4.3 관련 변경 이력" | clausesAffected에 4.3 포함 CR 필터 → 변경 본문 | UE capability 관련 CR | Recall@10 |

### 시나리오 6: CR ↔ TS Section 교차 시맨틱 검색 (Cross-DB)

> 의존성: Phase-7 Qdrant (WG TS Section VDB) + 동일 임베딩 모델 사용 필요

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 6-1 | CR 변경 본문 임베딩 → Phase-7 ran2_ts_sections에서 유사 TS Section 검색 | 관련 TS Section 반환 | Recall@10 |
| 6-2 | Phase-7 TS Section 본문 임베딩 → Phase-8 ran2_cr_chunks에서 유사 CR 변경 본문 검색 | 관련 CR 반환 | Recall@10 |

### 시나리오 7: Reason/Summary/Consequences 기반 변경 목적 검색 (Vector 헤더)

| # | 테스트 질문 | 기대 CR | 성공 기준 |
| --- | --- | --- | --- |
| 7-1 | "conditional handover를 도입한 이유" | CHO 관련 CR 헤더 청크 | Recall@5 |
| 7-2 | "NR sidelink resource allocation이 변경된 배경" | V2X 관련 CR 헤더 청크 | Recall@5 |
| 7-3 | "positioning measurement 정확도를 높이기 위한 변경 목적" | positioning 관련 CR 헤더 청크 | Recall@5 |

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.331" | "RRC" | 38.331 청크만 반환 | 100% 필터 정확성 |
| F-2 | workItem="NR_newRAT-Core" | "handover" | 해당 WI 소속 CR 청크만 반환 | 100% 필터 정확성 |
| F-3 | category="F" | "correction" | Cat F 청크만 반환 | 100% 필터 정확성 |
| F-4 | chunkType="header" | "reason" | 헤더 청크만 반환 | 100% 필터 정확성 |
| F-5 | chunkType="body" | "RRC reconfiguration" | 본문 청크만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 청크 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | ASN.1 IE 이름 검색 "RRCReconfiguration SEQUENCE" | 38.331 관련 CR 반환 | Recall@10 |
| E-4 | 전략 D 분할 청크 검색 | 관련 chunkIndex 확인 | Recall@10 |
| E-5 | 한국어 질문 "conditional handover 관련 변경" | CHO 관련 CR 반환 | Recall@10 |
| E-6 | 복합 필터 — category=B + specNumber=38.331 | 해당 조건 CR만 반환 | 100% 필터 정확성 |

---

### 4.6 2-청크 구조 검증

| # | 테스트 | 비교 | 성공 기준 |
| --- | --- | --- | --- |
| H-1 | "conditional handover 도입 이유" → header vs body | 헤더에서 더 높은 유사도 | header > body |
| H-2 | "RRC reconfiguration procedure" → header vs body | 본문에서 더 높은 유사도 | body > header |
| H-3 | "V2X 변경 이유" → header only | Reason/Summary 매칭 확인 | Recall@5 |
| H-4 | "V2X sidelink 변경 내용" → body only | 변경 본문 매칭 확인 | Recall@5 |

---

### 4.7 전략별 분할 결과 검증

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| S-1 | 전략 A: 헤더 청크만 존재, 본문 청크 없음 | 해당 수 헤더 청크 | 100% |
| S-2 | 전략 B: CR당 헤더 1 + 본문 1 = 2 청크 | 정확한 수 | 100% |
| S-3 | 전략 C: 각 CR의 본문 청크 수 = Heading 기반 Section 수 | Section 분할 일치 | 95% |
| S-4 | 전략 D: 각 CR의 청크 수 ≈ body_tokens / 목표크기 | 토큰 기반 분할 일치 | 90% |
| S-5 | 전체 청크 수 = [P8-V01] | 헤더 + 본문 | ±10% |

---

### 4.8 검증 프로세스

```
[Phase 1] 기본 시맨틱 검색 (Phase-8 단독)
- 시나리오 1, 2, 3, 4, 5, 7 테스트
- 메타데이터 필터링 테스트 (F-1~F-5)
- 2-청크 구조 검증 (H-1~H-4)
- 엣지 케이스 테스트 (E-1~E-6)
- 전략별 분할 검증 (S-1~S-5)
│
▼
[Phase 2] KG 연결 무결성 검증 (Phase-1+4 KG 필요)
- tdocNumber → Neo4j CR 노드 연결 확인
- sectionIds → Phase-7 ran2_ts_sections 존재 확인
- crPackId → Neo4j CRPack 노드 존재 확인
│
▼
[Phase 3] Cross-DB 검색 (Phase-7 Qdrant 필요)
- 시나리오 6 테스트
│
▼
[Phase 4] LLM 답변 품질
│
▼
[Phase 5] 결과 평가 및 리포트 작성
```

---

### 4.9 테스트 케이스 요약

각 카테고리의 상세 테스트 목록은 §4.3(시나리오 1~7), §4.4(F), §4.5(E), §4.6(H), §4.7(S) 참조.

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
| S. 전략별 분할 | 없음 | 없음 | 1 |

> 상세 테스트 수는 위 §4.3~§4.7 목록 참조.
> - Phase 1 (Phase-8 단독): 가장 먼저 실행 가능
> - Phase 2 (KG 연동): Phase-1+4 Neo4j 필요
> - Phase 3 (Phase-7 Qdrant): Phase-7 VDB 필요

---

### 4.10 KG 연결 무결성 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| K-1 | tdocNumber → Neo4j CR 노드 | 모든 청크의 tdocNumber가 Neo4j에 존재 | 100% |
| K-2 | crPackId → Neo4j CRPack 노드 | crPackId가 Neo4j CRPack 노드에 존재 | 100% |
| K-3 | sectionIds → Phase-7 WG TS Section VDB | sectionIds가 Phase-7 VDB에 존재. 지원 목록의 개별 TS로 판단(37.324 포함) | 매핑 가능분 100% |

---

### 4.11 LLM 자연어 답변 검증

### 4.11.1 페르소나별 테스트

| ID | 페르소나 | 시나리오 | 질문 | 기대 Source CR |
| --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "conditional handover 절차가 어떻게 변경됐나?" | 38.331 CHO 관련 CR |
| LLM-002 | 표준화 | 7 | "V2X sidelink resource allocation이 변경된 이유는?" | 5G_V2X_NRSL 관련 CR 헤더 |
| LLM-003 | IP/특허 | 5 | "38.331-5.3.5가 왜 변경됐는지 근거를 찾아줘" | clausesAffected에 5.3.5 포함 CR |
| LLM-004 | 전략/기획 | 2 | "NR positioning에서 어떤 변경이 있었는지 요약해줘" | NR_pos-Core 관련 CR |
| LLM-005 | HW/SW | 1 | "ASN.1에서 RRCReconfiguration IE가 어떻게 변경됐나?" | 38.331 ASN.1 포함 CR |

### 4.11.2 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| **정확성** | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| **완전성** | 주요 변경 내용 누락 없음 | 필수 |
| **출처 명시** | tdocNumber 또는 crNumber 정확히 인용 | 필수 |
| **환각 없음** | CR 변경 본문에 없는 내용을 생성하지 않음 | 필수 |

---

### 4.12 검증 리포트 형식

```
=== Phase-8 CR Vector DB 검증 결과 (RAN2) ===

[요약]
- 총 테스트 케이스: §4.3~§4.7 목록 참조 (LLM 답변은 §4.11 별도)
- 통과: X개 (X%)
- 실패: X개 (X%)

[시나리오별 결과]
시나리오별 테스트 수는 §4.9 카테고리 요약 참조.
| 시나리오                | 통과 | 실패 | 통과율 |
|------------------------|------|------|--------|
| 1. 기술 키워드 → CR      | ?    | ?    | ?%     |
| ...                    |      |      |        |

[실패 케이스 상세]
(실패한 케이스에 대한 원인 분석)

[개선 제안]
(청킹 전략, 임베딩 모델, 메타데이터 등 개선 사항)
```

---

### 4.13 설계 결정 노트

### 4.13.1 ASN.1 검증 추가 (E-3 테스트)

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 IE 이름 검색을 엣지 케이스로 별도 검증 |
| **근거** | RAN2 고유 특성. RAN1에는 없는 테스트 항목. 임베딩 모델의 프로그래밍 언어 구문 이해 능력 검증 |

### 4.13.2 전략별 분할 검증 (S-카테고리)

| 항목 | 내용 |
| --- | --- |
| **결정** | 4전략(A/B/C/D) 분할 결과를 별도 S-카테고리로 검증 |
| **근거** | Phase-8은 4전략 분기 + 최대 청크 제한 + 마커 기반 분할 등 복잡한 분할 로직이 있으므로 구현 정확성 별도 검증 필요 |

---

## Appendix A: 기준 수치 (Phase-8)

> 이 표에서 명세의 기준 수치를 관리한다.
수치 변경 시 이 테이블만 수정한다.
>
> **주의**: 구현 완료 후에만 실측치로 작성한다. 구현 전 "미측정"으로만 채운 형식적인 표는 작성하지 않는다.

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P8-V01 | 총 청크 수 (헤더+본문) | 213,394 | Qdrant ran2_cr_chunks points_count 실측 (헤더 5,680 + 본문 207,714). 디스크의 가장 최근 파싱은 213,397 (헤더 5,680 + 본문 207,717)이고 아직 적재하지 않았다. 옛 공간의 값은 193,912 (헤더 4,864 + 본문 189,048). 고유 chunkId 기준 (교훈 24: DOCX 중복 dedup 후) |
| P8-V02 | clausesAffected 매핑 수 | 5,608/5,663 CR (99.0%). 고유 sectionId 2,795개 | header chunk 기준, Qdrant 실측. 옛 파싱은 4,804/4,864 CR · 2,616개 |
| P8-V03 | 입력 CR DOCX 수 | 8,326 DOCX → 5,721 고유 CR 파일 (tdocNumber dedup) → 파싱된 CR 5,663건 | 중복 2,605 DOCX (3GPP CRPack 중복 배포). 파싱 실패 58건은 README 참고. 옛 파싱은 7,479 → 4,864 |
| P8-V04 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_cr_chunks.py` 가 chunks 저장 직전 CR 별(TDoc) header 목록과 body 목록에 따로 `_harden_keep_prefix` 를 건다. 상한을 넘는 청크는 첫머리 CR 표지를 떼고 공용 `enforce_hard_max` 로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 상세는 §3.3 HARD_MAX 행. 저장 출력의 상한 초과 청크는 0개다(최대 tokenCount 6,491). 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V05 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |
