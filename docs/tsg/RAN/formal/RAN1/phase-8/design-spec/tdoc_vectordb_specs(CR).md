# RAN1 Phase-8: CR 본문 Vector DB 설계

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

구축·재검증 기록은 [README](../README.md#공통-검색-전체-실행-요약)와 [검증](../step3_validation.md#공통-검색-전체-실행-결과)을 따른다. 아래 대조 기록은 이전 입력과 실행을 대상으로 한 기록이다.

설계 명세의 수치·baseline·판정 기준과 과거 실측을 보존한다. 본문 §4.2, §4.3 의 Precision@5, Recall@5, Recall@10 과 기대 CR 은 설계 원문이다. 검색 CQ 의 현행 판정은 [검증](../step3_validation.md)의 criteria_gold 정의(TDoc 단위 상위 10개의 lenient 적중 수와 초기하 문턱 k_min)를 따른다.

## 이전 대조 기록

당시 파일은 청크 12,506개(header 2,127/body 10,379), Qdrant 는 12,513개다. 같은 ID의 본문 불일치 · 파일 전용 ID · Qdrant 전용 ID 0개는 두 쪽 수가 같던 앞 세대의 측정이며 당시 파일로 다시 재지 않았다. 본문 50토큰 미만 0개, 5,000 초과 73개가 확인됐고 필수 Spec·CR 번호 누락은 0개다. 검색 CQ 55개는 당시 컬렉션에 다시 실행했고 검색 행은 PASS 43, FAIL 2(S5-02, H-04), SKIP 5(not_testable, PASS 에 넣지 않음), DEFER 5, 별도 KG 행은 PASS 4, WARN 1 이다. criteria_gold 28개는 criteria_precision_at_k 18개(PASS 16), filter_conformance 5개(PASS 5), not_testable 5개다.

당시 파일로 다시 잰 Appendix A 값은 다음과 같고, 아래 원문 표의 값은 다시 파싱하기 전 기록이다. [P8-V01] 12,506. [P8-V02] 6,700(매핑을 가진 CR 2,096/2,120, 98.9%, 고유 sectionId 1,013). [P8-V03] 파서 입력 DOCX 2,179(표지 제외 2,795 → CR 서식 없는 문서 제외 2,794 → tdocNumber 중복 제거 2,179)이며, 당시 파서는 Portal·FTP 목록과 대조하지 않았다. 이 가운데 59개는 식별자 없는 TSG 직접 제출 문서로 CR 이 아니고, 디렉토리 Rel-20 파일 2개(38.769)도 들어 있다. [P8-V04] CR 2,120, 파싱 실패 0. [P8-V05] header 2,127로 CR 수보다 많은데, 헤더가 6,500을 넘은 CR 2개(R1-1814395, R1-2213012)의 헤더가 나뉘었기 때문이다. 그래서 [P8-V07]·[P8-V11]은 header 청크가 아니라 CR(tdocNumber) 단위로 센다. [P8-V06] body 10,379. [P8-V07] A 22 · B 1,385 · C 597 · D 116. [P8-V10] 22 spec, 본문 토큰 15,278,135(38.214가 34.8%). [P8-V11] 22 spec(38.213 741 · 38.214 713, 합 68.6%). [P8-V20] body 보유 CR 2,098, 10K 이상 300 CR 이 본문 토큰의 77.6%. 토큰은 저장 출력의 tokenCount(임베딩 토크나이저) 기준이며, 파서 로그의 토큰 합계는 HARD_MAX 분할 전 글자 수 // 4 어림이라 이 값과 다르다.

K-03 의 표본·prefix 확인과 K-05 의 관계 존재 확인을 전체 절의 의미 일치 검증으로 해석하지 않는다. 당시 코드의 관찰용 PASS와 문서·CQ 기준 차이는 연결된 검증 안내의 모드별 범위와 함께 해석한다. 검색 CQ 28개(S1, S2, S3, S4, S5, S7 계열과 E-04, E-05, E-06, H-03, H-04)는 본문 표의 기대 CR 과 Recall 대신 실행 시 기준으로 정답을 만드는 criteria_gold 로 판정하며, RAN1 에는 결과를 본 뒤 기준을 고친 CQ 가 없다. LLM 평가(`cq_ndcg_results.json`)는 당시 컬렉션으로 다시 실행하지 않았다.

---

## 설계 명세

## Step-0 배경

### 0.1 문제 정의

| 단계 | 저장 내용 | 검색에서의 역할 |
| --- | --- | --- |
| Phase-1 | CR 메타데이터 (제목, 회사, 릴리스, clausesAffected 등) | 문서 식별과 메타데이터 필터 |
| Phase-4 | CR 온톨로지 (reasonForChange, modifiesSection 등 구조화) | 변경 근거와 관계 조회 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | 일반 기고문 본문 검색 |
| Phase-7 | TS Section 본문 시맨틱 검색 | 규격 절 본문 검색 |
| **Phase-8** | **CR 변경 본문 시맨틱 검색** | **변경 요청의 목적과 내용 검색** |

> Phase-1(Tdoc 메타데이터)은 CR의 제목, 회사, 릴리스, clausesAffected 등 **구조 정보**만 저장한다. CR의 실제 변경 내용(reason, summary, 변경된 TS 본문)은 저장하지 않는다.
>
>
> Phase-6(Tdoc Vector DB)은 Tdoc 전반을 대상으로 하며, CR에 특화된 메타데이터(category, clauses affected, work item)를 활용하지 않는다.
>
> Phase-8은 CR의 변경 본문과 CR 고유 메타데이터를 Vector DB에 저장하여, "어떤 기술이 왜 변경되었는지"를 시맨틱 검색할 수 있게 한다.
>

### 0.2 해결하는 문제

| 기존 탐색 | Phase-8에서 확장하는 검색 |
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
| 대상 문서 | Tdoc docx (Phase-1 Appendix A [P1-V01] 참조) | TS docx ([P7-V10]건) | CR docx [P8-V03]건 |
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
| **tdocNumber** | Tdoc 고유 식별자 (예: R1-2504995) | Phase-1 Tdoc.tdocNumber |
| **sectionId** | TS Section 고유 식별자 (예: 38.214-5.1.2.1) | Phase-3 Section.sectionId |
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
| **변경 본문** | CR form 헤더 이후의 TS 변경 텍스트. 변경 요청에 담긴 규격 내용 | TS Heading + 변경된 문단 |
| **Category** | CR 변경 유형. B(기능 추가), F(오류 수정), A(이전 릴리스 대응) 등 | B, F |
| **Cover sheet** | 동일 Work Item의 CR들을 묶어 TSG-RAN에 승인 요청하는 문서. Phase-4 온톨로지의 **CRPack** 클래스에 해당 | RP-251578 |
| **Change marking** | CR 본문에서 변경/삭제를 표시하는 revision marks (w:ins, w:del) | ins: 대부분, del: 일부 |
| **modifiesSection** | Phase-4 온톨로지에서 정의. CR이 수정하는 Section과의 구조화된 관계 (clausesAffected 문자열 → Section 노드 연결) | CR → Section(38.214-5.1.2.1) |

---

### 2. 데이터 소스 개요
| 항목 | 내용 |
| --- | --- |
| 대상 | RAN1 소관 CR (Rel-15부터 19, [P8-V03]건). 파싱 성공 [P8-V04] |
| 문서 형식 | docx (3GPP CR form 템플릿) |
| 회의 | RAN1#92부터 RAN1#124 |
| 대상 TS | 38.211, 38.212, 38.213, 38.214, 38.215, 38.202, 36.213, 37.213, 36.212 외 |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, D, C |

### 2.1 대상 TS

38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291.

> 38.213과 38.214가 CR의 대부분을 차지한다. 검색 품질에 가장 큰 영향을 미치는 TS이다.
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
| TS번호 | 파일명 | 38.214 | 파일명에서 추출 |
| CR번호 | 파일명 | CR0675 | 파일명에서 추출 |
| Rev | 파일명 | r1 또는 빈값 | 파일명에서 추출 |
| Tdoc번호 | 파일명 | R1-2504995 | 파일명에서 추출 |
| Title | Portal 크롤링 | "다중 반송파 지원 갱신" (설명용 예시) | DOCX merged cell 이슈는 Portal 데이터로 보완 |
| Source | Portal 크롤링 | Nokia, Samsung, Huawei | Portal wg_source |
| Category | Portal 크롤링 | F, A, B, D, C | Portal cr_category |
| Work Item | Portal 크롤링 | NR_newRAT-Core | Portal work_items |
| Reason for change | DOCX 파싱 | "SBFD 동작 지원 추가" (설명용 예시) | 커버리지: Phase-4 [P4-V07] 참조 |
| Summary of change | DOCX 파싱 | "절차에 적용 조건 추가" (설명용 예시) | 커버리지: Phase-4 [P4-V07] 수준 |
| Clauses affected | DOCX 파싱 | "5.1.2.1, 5.1.3.2, 5.1.5" | 커버리지: Phase-4 [P4-V08] 참조 |
| Consequences if not approved | DOCX 파싱 | "UE 구현에 따라 동작이 달라질 수 있음" (설명용 예시) | Phase-4 CQ1-3 대응 |
| Other specs affected | DOCX 파싱 | Core: 38.331, Test: - | Phase-4 CQ2 대응 |
| Release | 파일명 | Rel-15부터 19 | 파일명에서 추출 |

> **CR form 파싱**: DOCX 직접 파싱 시 merged cell 구조로 Title/Source가 빈값일 수 있다. Portal 크롤링 데이터와 교차 보완하면 높은 커버리지를 확보 가능하다. Reason/Summary/Consequences 커버리지는 Phase-4 파싱 결과([P4-V07], [P4-V08])와 동등한 수준이다.
>

### 2.6 변경 본문 구조 특성
| 특성 | 비고 |
| --- | --- |
| Change marking (ins) | revision marks로 추가된 텍스트 표시 — 구축 당시 문서 분석에서 다수 CR에 관측 |
| Change marking (del) | revision marks로 삭제된 텍스트 표시 — 구축 당시 문서 분석에서 과반 CR에 관측 |
| TS Heading 포함 | 변경 본문에 TS Section Heading 스타일 존재 — 다수 CR. 나머지는 Normal 스타일로 section 번호 기재 |
| "unchanged text omitted" 마커 | 변경 없는 부분 생략 표시 — 일부 |
| 테이블 | CR form 테이블 + 본문 테이블 (§2.8.2) |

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
| RAN1 외 WG의 CR | Scope 한정 (RAN1 소관만) |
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
| **대상 범위** | **RAN1 소관 Rel-15부터 19 CR ([P8-V03]건)** |
| 대상 TS | 38.201, 38.202, 38.211~215, 38.291 |
| 대상 회의 | RAN1#92부터 RAN1#124 |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **표준화 엔지니어** | CR이 TS를 어떻게 변경했는지 파악 | "SBFD 관련 38.214 변경 내용은?" |
| **HW/SW 엔지니어** | 특정 기술/기능의 도입 이유와 상세 변경 확인 | "LP-WUS 동작이 왜 이렇게 정의됐는지?" |
| **전략/기획** | Work Item별 변경 현황과 영향 범위 파악 | "MIMO Phase 5에서 어떤 TS가 변경됐나?" |
| **IP/특허** | 특정 Section의 변경 근거/이력 역추적 | "38.214-5.2.1.1이 왜 변경됐는지 근거 찾아줘" |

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
| "SBFD resource allocation" | 38.214 CR0673 (duplex_evo) 변경 본문 반환 |
| "wake-up signal DRX" | 38.213 CR0708, 38.214 CR0674 (LPWUS) 변경 본문 반환 |
| "beam prediction AI/ML" | 38.214 CR0672, CR0690 (AIML) 변경 본문 반환 |

### 시나리오 2: Work Item별 변경 내용 집계 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Work Item에 속한 CR들의 변경 내용을 집계 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (workItem) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "MIMO Phase 5에서 CSI 관련 변경" | workItem=NR_MIMO_Ph5-Core | 해당 WI의 CR 중 CSI 관련 변경 본문 반환 |
| "NTN Phase 3의 전체 변경 요약" | workItem=NR_NTN_Ph3-Core | 해당 WI의 CR 변경 본문 반환 → LLM 요약 |
| "TEI19에서 SRS 관련 변경" | workItem=TEI19 | 해당 WI의 CR 중 SRS 관련 변경 본문 반환 |

### 시나리오 3: TS + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드로 CR 변경 본문 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (specNumber) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "PDCCH monitoring" | specNumber=38.213 | 38.213 CR 중 PDCCH 관련 변경 본문 반환 |
| "resource allocation 변경" | specNumber=38.214 | 38.214 CR 중 resource allocation 관련 변경 본문 반환 |
| "HARQ process" | specNumber=38.212 | 38.212 CR 중 HARQ 관련 변경 본문 반환 |

### 시나리오 4: Category별 변경 내용 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 기능 도입(B) 또는 오류 수정(F)별로 CR 변경 내용 검색 |
| **사용자** | 전략/기획, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 (category) |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "Rel-19에서 새로 도입된 beam management 기능" | category=B | Cat B CR 중 beam 관련 변경 본문 반환 |
| "mobility 관련 오류 수정 내역" | category=F | Cat F CR 중 mobility 관련 변경 본문 반환 |

> **B→F 패턴**: 8개 Work Item에서 RAN1#121(Cat B, 기능 도입) → RAN1#122(Cat F, 오류 수정)의 명확한 패턴이 관찰된다. Category + Meeting 필터 조합으로 "도입 시점 vs 수정 시점" 변경을 분리할 수 있다.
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
| "38.214-5.2.1.1이 왜 변경됐나?" | clausesAffected에 5.2.1.1 포함 CR 필터 → 해당 CR들의 reason + 변경 본문 반환 | CR0672 (AIML), CR0673 (duplex_evo), CR0677 (MIMO_Ph5), CR0679 (Mob_Ph4), CR0694 (Mob_Ph4) — 5건 |
| "38.213-9.1 관련 변경 이력" | clausesAffected에 9.1 포함 CR 필터 → 변경 본문 반환 | CR0709 (MC_enh2): multi-carrier 관련 변경 |

> **clausesAffected 매핑**: CR에서 총 [P8-V02]개 affected clauses가 파싱됨. 이를 Phase-7 sectionId 형식({specNumber}-{clause})으로 매핑하면, "이 TS Section을 변경한 CR" 역추적이 가능하다. 이는 Phase-4 온톨로지의 modifiesSection Object Property를 Vector DB 메타데이터로 구현한 것이다.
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
| "38.214-5.1.2.1의 현재 내용과 관련된 CR 변경 이력" | TS Section 본문 임베딩 → Phase-8 Qdrant에서 유사 CR 변경 본문 검색 |

> 시나리오 6 전제: Phase-7과 Phase-8이 동일한 임베딩 모델을 사용하여 벡터 공간이 호환되어야 한다. 유사도 검색은 관련 절·CR 후보를 제공한다. 실제 반영 여부는 CR의 처분, 해당 release·판의 TS 본문, 후속 CR과 함께 대조한다.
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
| "HARQ process 수를 32개로 확장한 이유" | CR0222r1 (TEI19) reason/summary 반환 |
| "NTN에서 PDCCH repetition이 도입된 배경" | CR0226 (NTN_Ph3) reason/summary 반환 |
| "에너지 절감을 위한 UE 동작 변경 목적" | Netw_Energy 관련 CR들의 reason/summary 반환 |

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
| Other specs affected | Core/Test/O&M Spec 영향 정보 | Phase-4 KG 속성으로 조회. CQ2 (affectsCoreSpec 등) 대응 |
| 수식 | 수식 텍스트(선형 표기)와 수식 설명 문맥 | 문단 · 표 셀의 원래 위치에 포함. 삭제된 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |

### 제외 (Out of Scope)

| 항목 | 이유 | 비고 |
| --- | --- | --- |
| 이미지/그림 바이너리 | 텍스트 추출 불가 |  |
| CR form 템플릿 텍스트 | 범주를 고르는 방법을 안내하는 문구 | 검색 노이즈 |
| "unchanged text omitted" 마커 | 변경 없는 부분 표시용 | 검색 가치 없음 |
| 변경 추적 표시 없는 절 | 표시가 있는 CR 에서 옮겨 적은 표준 글 | 아래 주의 |
| Change History 테이블 | CR form 하단 이력 테이블 | 메타데이터로 이미 파싱 |
| RAN1 외 WG CR | Scope 한정 | 향후 확장 가능 |
| Cross-Spec 영향 관계 시맨틱 검색 | Phase-4 CQ2 (affectsCoreSpec/TestSpec/OMSpec)는 KG 쿼리로 해결 | Other specs affected는 Phase-4 KG 속성으로 조회 (§3.4.4) |

> 주의: 변경 추적 표시(삽입 · 삭제 · 이동 · 서식 변경)가 하나라도 있는 CR 에서 표시가 없는 절은 바뀐 자리를 찾기 쉽게 옮겨 적은 표준 글이고 그 CR 이 바꾼 글이 아니므로 Strategy C 본문 청크로 만들지 않는다(`cr_revision_marks`). 표시가 하나도 없는 CR 은 모든 절을, 표시가 있는 CR 에서도 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 글자에 밑줄 · 취소선을 직접 건 절(변경 추적 없이 손으로 적은 고침)은 남긴다. 첫 제목 앞 글은 늘 남기고 Strategy B · D 는 그대로다. 글자 색과 형광 강조는 판정에 쓰지 않는다(색은 ASN.1 · 참조 글에 늘 붙고, 형광 강조는 생략 표지에 붙는다). 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별(tdocNumber · specNumber · 절 번호)로 남고, 청크 파일 metadata 의 같은 이름 칸에는 뺀 절 수가 남는다.
>
> 근거: 이 WG CR 무작위 60 건 표본에서 4 건이 33 절을 뺐고, 뺀 절은 옮겨 적은 절 · 제목만 있는 상위 절 · 변경 표지였다.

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

> **Phase-6과의 관계**: Phase-6은 모든 Tdoc(~125K건)을 대상으로 범용 검색. Phase-8은 CR에 특화되어 category, workItem, clausesAffected 등 CR 고유 메타데이터를 활용한 정밀 검색을 제공한다. Phase-6에서 CR을 검색할 수도 있지만, CR form 헤더의 구조화 정보와 Phase-7 sectionId 연결은 Phase-8에서만 가능하다.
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
| **읽는 방식** | 변경 본문 문단과 표 셀 문단은 `docx_text.chunk_text(deleted=MARK)` 로 읽는다. 삽입된 텍스트(`w:ins`)는 그대로 포함하고, 삭제된 텍스트(`w:del`)는 `[DEL]…[/DEL]` 로 감싸 원래 위치에 포함한다. 삭제된 텍스트 안의 수식도 같은 표지 안에 포함된다 |
| **삭제된 표 행** | 행 삭제 표시(`w:trPr/w:del`)가 있는 행은 셀 텍스트 전체를 `[DEL]…[/DEL]` 로 한 번 감싼다(`docx_text.table_rows(deleted=MARK)`) |
| **제목** | 절 제목은 삭제된 텍스트와 수식을 제외하고 읽는다. 이 방식으로 읽은 제목이 비어 있으면(CR 이 절 전체를 삭제한 경우) 삭제된 텍스트를 포함해 읽는다 |
| **근거** | del 텍스트는 "이전에 어떤 내용이었는지" 검색할 때 가치가 있음. ins만 추출하면 변경의 전후 맥락이 소실됨 |
| **trade-off** | del 포함 시 청크 크기 증가. CR 규모에서 CR당 변경 본문은 소규모이므로 영향 제한적 |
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

### 1.9.5 36.211 CR (LTE TS)의 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | LTE TS의 CR도 포함하고, 대상 규격은 specNumber로 구분 |
| **근거** | Step-0에서 1건(TEI19)을 분석하고 포함하기로 합의했다. 현행 청크 스키마의 규격 필드는 specNumber (§3.4.1)이며, Cross-DB 검색의 대상은 실제 Phase-7 적재 규격·판과 대조한다 |

### 1.9.6 Phase-4 CQ와의 역할 분담

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-4 CQ 15개 중 Phase-8이 시맨틱 검색으로 보완하는 범위를 명확히 구분 |
| **CQ1 (변경 근거)** | Phase-8 시나리오 7로 시맨틱 검색 지원. KG에서는 exact match만 가능하던 reason/summary/consequences를 의미 기반으로 검색 |
| **CQ2 (Cross-Spec)** | Other specs affected 정보는 Phase-4 KG 쿼리 (affectsCoreSpec 등)로 조회 (§3.4.4) |
| **CQ3 (CR Pack)** | Phase-8 scope 밖. Cover sheet(CRPack) 정보는 메타데이터(crPackId, tsgMeeting)로 저장. 검색은 KG 쿼리 |
| **CQ4 (연계 분석)** | 시나리오 5, 6으로 부분 지원. CQ4-1(Section→CR 변경 이유)은 clausesAffected 필터 + reason 검색. CQ4-3(WI→Section→변경 이유)은 workItem 필터 + clausesAffected 조합 |

---

## Step-2 데이터 소스

---

### 2.0 모집단 정의 (Step-2 전반 전제)

| 단계 | V-ID | 의미 |
| --- | --- | --- |
| DOCX 파일 수 | [P8-V03] | FTP 수집 성공 |
| 파싱된 raw CR | (합계) | 중복 제거 전 입력별 파싱 결과에서 집계 |
| Unique CR (dedup 후) | (합계) | 같은 실행에서 중복 제거한 CR별 전략 A~D 합 |
| Qdrant 청크 | [P8-V01] | 헤더 + 본문 |
| clausesAffected 매핑 | [P8-V02] | raw CR 파싱 |

> raw CR과 Unique CR은 각각 중복 제거 전·후 입력 집합을 분모로 집계한다. Appendix A [P8-V07]은 비고에 적힌 당시 전략별 분포이며, 후속 실행의 CR 수·헤더 분할 차이는 앞의 이전 대조 기록과 연결된 Step-1 기록을 따른다.
>

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN1 소관 CR (Rel-15부터 19, [P8-V03]건) |
| 문서 형식 | docx (3GPP CR form 템플릿) |
| 버전 | 단일 버전 (최종 승인본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

---

### 2.2 CR 문서 공통 구조

[Step-0의 CR 공통 구조](#24-cr-문서-공통-구조)를 따른다. 헤더는 문서마다 여러 표로 나뉠 수 있으며, 변경 본문과의 분리는 아래 기준을 적용한다.

### Part 1 → Part 2 분리점

| 분리 유형 | 설명 |
| --- | --- |
| unchanged/omitted 마커 | "--- unchanged text omitted ---" 등으로 시작 — 대다수 |
| TS Heading | 변경 본문이 바로 Heading 스타일로 시작 — 일부 |
| 미탐지 | 본문 극소형 — 소수 |
---

### 2.3 Part 1: CR form 헤더 필드

Step-0 §2.5 참조. 필드별 파싱 소스와 커버리지는 동일하다.

> **Reason/Summary/Consequences**: 짧지만 "왜 변경했는지"에 대한 핵심 정보를 담고 있다 (Phase-4 CQ1 대응).
>
>
> **Other specs affected**: Phase-4 KG 속성으로 조회한다. Qdrant 청크의 지원 필드는 §3.4, Cross-Spec 연결은 §3.4.4를 따른다.
>

---

### 2.4 Part 2: 변경 본문 구조

### 2.4.1 Heading 구조
| 항목 | 값 |
| --- | --- |
| Heading 있는 CR | 구축 당시 분석에서 다수로 관측 |
| Heading 없는 CR | 구축 당시 분석에서 일부로 관측 (§2.4.2) |
| Heading 레벨별 수량 | 아래 구축 당시 분포 표 참조 |
| CR당 Heading 수 | 같은 실행의 파싱 입력과 결과를 기준으로 집계 |

구축 당시 Heading 레벨별 관측 수량은 다음과 같다.

| Heading 레벨 | 수량 | 비고 |
| --- | --- | --- |
| Heading 1 | 718 | 최상위 Section (예: "5 Physical layer procedures") |
| Heading 2 | 1,639 | 2nd level |
| Heading 3 | 2,197 | 3rd level (가장 많음) |
| Heading 4 | 2,062 | 4th level |
| Heading 5 | 1,411 | 5th level |
| Heading 6 | 116 | 극소 |

> **참고**: 위 Heading 레벨별 수량은 구축 당시 정밀 파싱 기록이다. 청크 전략 분류(§2.9)에서 사용하는 heading_count는 이 기준이다.
>

> **Phase-7과의 차이**: Phase-7 TS 문서는 Heading 계층이 완전하고 모든 Section에 Heading이 있다. Phase-8 CR 변경 본문은 변경 부분만 발췌하므로 Heading이 불완전하거나 없을 수 있다. Heading 없는 CR에 대해서는 별도 청크 전략이 필요하다.
>

### 2.4.2 Heading 없는 CR — Rel-19 sub-population 상세

> 구축 당시 Rel-19 분석에서 Heading 없는 대형 CR은 38.212·38.214에 집중됐다. 이들은 토큰 분할 전략 D의 주요 대상이다. Appendix A [P8-V07]은 전체 전략별 CR 수를 제공한다.

> **대형 Heading-less CR**: Heading 없이 Normal 스타일만으로 대규모 토큰 보유. Section 단위 분할이 불가능하므로 토큰 기반 분할이 필수이다. 구축 당시 분석에서는 38.212에 다수 관측됐다.
>

---

### 2.5 변경 본문 토큰 분포

### 2.5.1 TS별 토큰 규모
구축 당시의 분포와 관측 범위는 Appendix A에서 확인한다.

> 38.214가 body 토큰의 39.6%로 가장 큰 비중을 차지한다(Appendix A [P8-V10]). 38.212, 38.213과 합하면 검색 품질의 핵심이다.
>

### 2.5.2 CR 크기 분포
구축 당시 CR 크기는 Appendix A [P8-V20]의 7개 구간 분포를 따른다(body 보유 CR 1,945개 기준).

> 대형 CR이 전체 토큰의 대부분을 차지한다. 이들에 대한 분할 전략이 검색 품질을 좌우한다. (10K~50K=196 / 50K+=42 CR이 토큰 합의 71.7% 점유, Appendix A [P8-V20])
>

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
| 항목 | 값 |
| --- | --- |
| 마커 보유 CR | 구축 당시 분석에서 다수로 관측 |
| 마커 수 집계 | 같은 실행의 파싱 입력과 변경 표지 판정 기준으로 집계 |

| 마커 패턴 | 비중 |
| --- | --- |
| "omitted" 포함 | 절대 다수 |
| "unchanged" 포함 | 소수 |

> 위 비중은 구축 당시 분석의 정성적 기록이다.

> 마커는 변경 본문에서 "이 부분은 기존과 동일" 또는 "다음 변경 시작"을 나타낸다. Step-1에서 마커를 제외 대상으로 결정했다. 마커 자체는 검색 가치가 없지만, **Section 경계 감지의 보조 신호**로 활용할 수 있다 (Step-3에서 결정).
>

| 항목 | 내용 |
| --- | --- |
| **결정** | 바뀐 자리의 시작 · 끝 · 생략을 알리는 변경 표지(「<End of modified section 1>」 · 「<< Unchanged sections omitted >>」 · 「-------- Skipped unchanged clauses --------」 등)는 변경 본문 청크에 넣지 않는다. 문단, 문단에 고정된 글상자 글, 표 행에 같은 판정(`_is_change_marker`)을 건다. 아래 대시 규칙이나 낱말 규칙 가운데 하나에 맞으면 표지다 |
| **대시 규칙** | 대시 둘 이상으로 시작하고 `next change` · `unchanged` · `start of` · `end of` · `first change` · `last change` · `new clause` 가 이어지는 글(`MARKER_RE`). 대시 둘로만 시작하는 ASN.1 주석(`-- …`)은 이 규칙으로 빼지 않고 낱말 규칙에 맞을 때만 뺀다 |
| **낱말 규칙** | 장식 기호를 걷어 낸 낱말이 16 개 이하(`_MARKER_MAX_WORDS`)이고, 모두 표지 어휘 · 서수 · 숫자 · TDoc 번호(`R1-2301234` 꼴)이며, 그 가운데 변경 표지 핵심 단어가 하나 이상인 글. 변경 표지 핵심 단어는 「바뀜 · 생략 · 무관」을 뜻하는 낱말(`change` · `modified` · `unchanged` · `omitted` · `skipped` · `proposal` · `irrelevant` · `unrelated` 등)과 실제 CR 표지에서 모은 그 변이형 · 오타(`unchaged` · `skiped` · `chnage` 등)다 |
| **동반 단어** | `changed` · `request` 는 동반 단어가 함께 있을 때만 어휘로 친다(`_MARKER_NEEDS`). `changed` 는 `not` · `section` · `start` · `end` 등이나 다른 변경 표지 핵심 단어와, `request` 는 `start` · `end` · `next` 등이나 서수와 함께 있어야 한다 |
| **붙여 쓴 낱말** | 번호를 붙여 쓴 표지 낱말(`change1` · `2ndchange`)도 어휘로 친다. `TP1` 꼴은 어휘로만 치고 변경 표지 핵심 단어로는 치지 않는다. 붙임표로 이은 낱말(`change-1`)은 조각마다 따진다 |
| **절 번호** | 절 · 표 번호(`A.4.1` · `5.5A.3.2-1c`)는 글이 `<` · `[` · `{` · `(` 로 시작할 때만 어휘로 친다. 절 번호로 시작하는 글(`5.3.5 Changes`)은 절 제목이라 표지가 아니고, 괄호로 시작하는 글(`<6.6 skipped>`)은 표지다 |
| **`omit`** | 변경 표지 핵심 단어 없이 `omit` 이 든 글은 낱말이 둘 이상이거나 장식 기호가 있을 때만 표지다. 쉼표 · 쌍반점 · 등호가 있거나 소괄호 짝이 맞지 않으면 TTCN 값 · 코드(`omit));` · `= omit;`)라 본문이다 |
| **본문으로 두는 꼴** | 판정 전에 `[DEL]` · `[/DEL]` 표지를 걷어 낸다(지운 표지도 표지다). 그 뒤 쉼표로 끝나거나, 쌍반점이 있거나, 중괄호 짝이 맞지 않는 글은 코드 줄(`};<<SKIPPED CODE>>`)이라 두 규칙 어느 쪽으로도 표지가 아니다 |
| **표 행** | 칸을 세로 막대로 나눠, 낱말이 없는 칸(`…` · `⋮`)을 뺀 나머지 칸이 모두 표지일 때만 행을 뺀다. 본문 칸이 하나라도 섞이면(`<ROWS SKIPPED>` 칸 옆에 `pc_eTDD` 칸) 행을 남긴다 |
| **근거** | 표지는 검색 가치가 없고 청크 본문과 토큰 수만 늘린다 |

---

### 2.8 특수 요소 처리
| 요소 | Vector DB용 처리 |
| --- | --- |
| **수식 (OMML · 수식 개체)** | ✅ 선형 표기 텍스트로 변환해 원래 위치에 포함. 삭제된 수식은 `[DEL]…[/DEL]` 안에 포함 (§2.8.1) |
| **이미지** | ❌ 바이너리 제외 |
| **본문 테이블** | ✅ 셀 텍스트 추출 → 해당 청크에 포함 |
| **CR form 테이블** | ❌ Part 1 영역. 메타데이터로 별도 파싱 |

> 수식 표본의 수량과 측정 방식은 §2.8.1에 기록한다. 이미지·테이블은 아래 처리 규칙을 적용한다.

### 2.8.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 텍스트로 변환해 문단 · 표 셀의 원래 위치에 포함한다 → 포함 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 내 MTEF 를 해석해 선형 표기 텍스트로 포함한다. 해석할 수 없거나 해석된 텍스트의 문자가 미리보기 그림의 문자와 다르면 미리보기 그림의 문자를 포함한다 → 포함. 미리보기가 수식이 아닌 그림이면 포함하지 않는다 |
| 삭제된 수식 | 변경 표시 `w:del` 안의 수식은 삭제된 텍스트와 함께 `[DEL]…[/DEL]` 안에 넣는다 (§1.9.2) |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 절 제목 | 제목의 수식은 넣지 않는다 (§1.9.2) |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 텍스트로 변환해 변경 본문 청크의 원래 위치에 포함한다(`docx_text.chunk_text(deleted=MARK)`). Phase-7 TS 본문은 문서 스타일에 결속한 `ts_search_renderer`로 읽고, CR은 삭제 표지를 포함하는 이 경로를 쓴다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 선택하는 CR 문서 2,180 개(`collect_cr_files`)를 경로의 사전식 순서로 정렬한 뒤 7 개마다 하나씩 선택한 300 개를 측정했다. 224 개 문서에 수식이 있다. 지우지 않은 수식 20,281 개(OMML 12,242 · 수식 개체 8,039) 가운데 14,905 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 13,040 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 5,341 개 가운데 4,738 개(88.7%)가 수식에만 나온다(38214_CR0006r2_(Rel-15)_R1-1814395.docx 는 수식 1,475 개, 식별자 398 개 가운데 324 개). 이와 따로 지운 변경 표시 안의 수식이 OMML 34 · 수식 개체 121 개 있고, 이 수식은 `[DEL]…[/DEL]` 안에 든다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 보수적으로 집계한 값이다. 문서 전체를 셌으므로 CR 양식 표와 변경 본문 밖 글의 수식도 들어 있다 |
| **저장** | 수식을 별도로 추출하는 파일은 두지 않는다. 수식 텍스트는 청크 본문에만 포함된다 |

### 2.8.2 테이블 처리

| 구분 | 처리 |
| --- | --- |
| CR form 테이블 | Part 1 파싱 대상. 메타데이터 추출 |
| 본문 테이블 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| 테이블 캡션 | 캡션 텍스트 → 해당 청크에 포함 |

> 테이블은 CR form과 변경 본문의 역할에 따라 처리한다.

> CR 본문 테이블은 주로 파라미터 표, 조건 표 등이며, Phase-7 TS 문서의 테이블과 동일한 형식이다. 셀 텍스트를 추출하여 해당 Section의 청크에 포함한다.
>

---

### 2.9 청크 전략 분류 — raw CR 기준 (dedup 전)

분석 결과를 종합하면, CR은 4가지 청크 전략으로 분류된다.
| 전략 | 기준 |
| --- | --- |
| **A. 헤더 전용** | body 극소형 (헤더만) |
| **B. 단일 청크** | body 일반 (단일 청크 가능) |
| **C. Section 분할** | Heading 다수 (Section 단위 분할) |
| **D. 토큰 기반 분할** | Heading 미보유·소수 + body 대형 |

> 전략별 CR 수·비중은 Appendix A [P8-V07] 참조. B 단일 청크가 다수, C Section 분할이 그 다음, D 토큰 분할 일부, A 헤더 전용 소수.

> **전략 A**: 변경 본문 청크는 만들지 않는다. 짧은 본문은 헤더 청크 텍스트 끝에 붙여 Reason/Summary/Consequences 와 함께 검색한다(§3.7).
>
>
> **전략 B**: 변경 본문을 1개 청크로 저장하고, 변경 목적은 별도 헤더 청크로 저장한다.
>
> **전략 C**: 변경 본문의 Heading을 기준으로 Section 단위 분할. Phase-7과 유사한 접근.
>
> **전략 D**: Heading이 없거나 1개뿐인데 본문이 큰 경우, §3.2의 문단 경계 기반 토큰 분할을 적용한다. 변경 표지는 §2.7에 따라 처리한다.
>
> Step-3에서 각 전략의 상세 설계(청크 크기, 오버랩, 메타데이터)를 결정한다.
>

---

### 2.10 TS별 CR 문서 특성 요약
| TS | 주요 특성 | 청크 고려사항 |
| --- | --- | --- |
| **38.214** | 데이터 절차. 토큰 합 최대 | 대형 CR 다수. 검색 빈도 최고 |
| **38.213** | 제어 절차. 수식 다수 | Section 분할 중심 |
| **38.212** | MUX/코딩. Heading 없는 CR 비율 높음 | 토큰 기반 분할 필요 비율 높음 |
| **38.211** | 물리 채널/변조 | 대부분 단일 청크 또는 소규모 Section 분할 |
| **36.213** | LTE 물리 절차. 대형 CR 위주 | specNumber=36.213. Section 분할 |
| **37.213** | Multi-RAT 물리 절차 | specNumber=37.213 메타데이터 |
| **38.215** | 물리 측정 | 대부분 단일 청크 |
| **36.212** | LTE MUX/코딩. 대형 CR 위주 | specNumber=36.212 메타데이터 |
| **38.202** | 물리 계층 서비스 개요 | 대부분 단일 청크 |
| **기타 TS** | 소규모 | 대부분 단일 청크 |

> TS별 CR 수·토큰 합·비중은 Appendix A [P8-V10]·[P8-V11] 참조.

---

### 2.11 Phase-4 온톨로지 매핑

Step-2 분석 결과를 Phase-4 CR 온톨로지 속성과 매핑한다.
| Phase-4 속성 | Phase-8 데이터 소스 | Step-2 분석 결과 | 처리 |
| --- | --- | --- | --- |
| reasonForChange (DP) | CR form "Reason for change" | 커버리지: [P4-V07] 참조 | 검색 대상 텍스트 |
| summaryOfChange (DP) | CR form "Summary of change" | 커버리지: [P4-V07] 수준 | 검색 대상 텍스트 |
| consequencesIfNotApproved (DP) | CR form "Consequences..." | 커버리지: [P4-V07] 수준 | 검색 대상 텍스트 |
| modifiesSection (OP) | clausesAffected → sectionId | [P8-V02]개 | Qdrant 메타데이터 배열 |
| belongsToCRPack (OP) | Cover sheet → CRPack | Cover sheet에서 추출 | Qdrant 메타데이터 |
| affectsCoreSpec (OP) | "Other specs affected" | 일부 CR만 해당 | Phase-4 KG 속성으로 조회 (§3.4.4) |

---

### 2.12 Phase-7과의 구조 비교
| 항목 | Phase-7 (TS) | Phase-8 (CR) | 차이 원인 |
| --- | --- | --- | --- |
| 문서 수 | [P7-V10] | [P8-V04] (파싱 성공) | CR은 기능별 개별 문서 |
| 토큰 집계 | Phase-7 Appendix A의 섹션 토큰 구간 분포 | Appendix A의 저장 본문 토큰 집계 | 각 입력·집계 단위로 해석 |
| Heading 구조 | Section 계층 기반 | Heading을 가진 CR과 Heading 없는 CR (§2.4.1) | CR은 변경 부분 발췌본 |
| 컨테이너 섹션 | (Phase-7 [P7-V03]) | 해당 없음 | CR에는 빈 구조 섹션 없음 |
| 토큰 구간 분포 | Phase-7 Appendix A [P7-V12] | Appendix A [P8-V20] | 각각 섹션·CR 단위 |
| 특수 요소 (수식) | 8개 TS 에 수식 20,945 개 (Phase-7 §2.6.3) | 표본 CR 300 개 가운데 224 개에 수식 20,281 개 (§2.8.1) | - |
| Change marking | 없음 | omitted 절대 다수 + ins 일부 + del 소수 | CR 고유 특성 |

---

## Step-3 저장 구조

---

### 3.1 청크 단위

### 3.1.1 기본 원칙

| 항목 | 내용 |
| --- | --- |
| **헤더/본문 구조** | CR의 변경 목적은 **헤더 청크**, 변경 내용은 전략별 **본문 청크**로 저장. 전략 A는 본문을 헤더에 포함 |
| **헤더 청크** | Reason + Summary + Consequences 결합 텍스트. 기본 1개이며 HARD_MAX 초과 시 추가 분할 (§3.3) |
| **본문 청크** | 변경 본문 (Part 2) 텍스트. 전략 B/C/D는 Section 또는 토큰 기반으로 1~N개, 전략 A는 헤더에 포함 |
| **근거** | 시나리오 7(변경 목적 검색)과 시나리오 1~6(변경 내용 검색)의 검색 대상이 다름. 분리 임베딩으로 각각의 정밀도 향상 |

> **Step-1 설계 결정 §1.9.1 해소**: 옵션 A(별도 청크)를 채택한다.
>
> - 옵션 B(변경 본문에 prepend)는 모든 본문 청크에 동일 텍스트가 반복되어 임베딩 노이즈 증가
> - 옵션 C(메타데이터)는 시맨틱 검색 불가
> - 옵션 A는 변경 목적을 독립적으로 검색하고, 본문 검색과 구분해 검증할 수 있다 (§4.3·§4.6)

### 3.1.2 Phase-7과의 차이

| 항목 | Phase-7 (TS) | Phase-8 (CR) |
| --- | --- | --- |
| 청크 단위 | 1 Section = 1 Chunk (고정) | **4전략 분기** (A/B/C/D) |
| 헤더 청크 | 없음 | 기본 1개 (Reason+Summary+Consequences), HARD_MAX 초과 시 추가 분할 |
| 분할 대상 | [Phase-7 청크 크기 기준](../../phase-7/design-spec/tdoc_vectordb_specs%28TS%29.md#32-청크-크기-제한) 참조 | Heading 기반 + 토큰 기반 혼합 |
| Heading 구조 | Section 계층 기반 | Heading을 가진 CR과 Heading 없는 CR (§2.4.1) |

---

### 3.2 4전략 청크 설계
Step-2 §2.9에서 분류한 4전략의 기본 설계다. 아래 헤더·본문 청크 수는 §3.3의 HARD_MAX 후처리 전 구조이며, 최종 청크 수는 후처리 결과로 집계한다.

### 전략 A: 헤더 전용 (body < 100 tok)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 100 토큰 미만 (§3.7의 짧은 본문 처리 사례 참조) |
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
| 분할 기준 | Heading 스타일 (Heading 1~6)을 Section 경계로 사용 |
| Section 초과 시 | Section 내 토큰이 최대 청크 크기를 초과하면 문단 경계에서 추가 분할 |
| 근거 | Phase-7과 동일한 접근. Heading이 의미 단위와 일치 |

> **전략 C 상세**: Section 내 토큰 초과 시 추가 분할. 전략별 CR 수는 Appendix A [P8-V07], 전체 본문 청크 수는 [P8-V06] 참조. 전략별 본문 청크 수·평균은 같은 실행의 결과에서 별도로 집계한다.
>

### 전략 D: 토큰 기반 분할 (Heading 0~1 & body ≥ 2K)

| 항목 | 내용 |
| --- | --- |
| 대상 | body 대형 + Heading 미보유·소수 (구체 임계값 — 구현 설정) |
| 청크 | **헤더 청크 1개** + **토큰 기반 본문 청크 N개** |
| 분할 기준 | 문단 경계(`split_by_tokens`). 변경 표지 문단은 본문에서 빼므로 분할 경계로 쓰지 않는다(§2.7) |
| 조각 크기 | (구현 설정 참조) |
| 오버랩 | (구현 설정 참조) |
| 근거 | Heading이 없어 Section 단위 분할 불가 |

> **전략 D 상세**: 하나의 변경 본문에서 여러 청크를 만든다. 전략 D의 CR 수는 Appendix A [P8-V07], 전체 본문 청크 수는 [P8-V06] 참조.
>

---

### 3.3 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| **최소 청크** | (구현 설정 참조) | 청크 병합 목표 | 인접 조각 병합은 원문 위치·표지·상한 조건을 함께 적용하며, 최종 크기는 저장된 tokenCount로 확인 |
| **최대 청크** | (구현 설정 참조) | 본문 청크 | 목표 크기. 초과 시 분할 |
| **헤더 청크** | 저장된 tokenCount로 확인 | CR당 기본 1개 | 6,500토큰 상한을 넘으면 HARD_MAX 행대로 쪼갠다. 연결된 Step-1 기록의 헤더 수·CR 수를 함께 확인 |
| **오버랩** | (구현 설정 참조) | 분할된 청크 간 | 문맥 유지용. 전략 C 초과 분할, 전략 D에 적용. 분할(`split_by_tokens`)은 다음 문단을 넣으면 조각 목표를 넘어도, 앞 조각에서 넘겨받은 오버랩을 뺀 새 글이 최소 청크(`MIN_CHUNK_TOKENS`) 미만이면 끊지 않는다 |
| **HARD_MAX (절대 상한)** | 6,500 토큰 (`HARD_MAX_DEFAULT`) | 모든 청크 | CR별(TDoc · Spec 쌍) header/body 목록에 각각 적용(`_harden_keep_prefix`). 상세 순서는 아래와 같다 |

**상한 적용 순서**

1. 상한을 넘는 청크가 없으면 공용 `enforce_hard_max`의 결과를 사용한다.
2. 초과 청크에서는 CR 표지(header `[CR x for spec]`, body `[CR x …]`)를 분리한다. 상한에서 표지 토큰 수를 뺀 크기로 공용 함수가 본문을 분할한다. 단일 문단이 상한을 넘으면 행·문자 단위로 강제 분할한다.
3. 각 조각에 표지를 복원한다. 표지를 붙인 조각이 상한을 넘으면 초과분만큼 분할 크기를 줄여 다시 분할한다.
4. 조각 ID는 부모 ID에 `-NNN`을 붙이고, 충돌하면 다음 빈 번호를 사용한다. 목록 전체의 chunkIndex·totalChunks를 다시 부여하고, 전략 D의 `Part i/N`을 최종 본문 순번·개수에 맞춘다.

> **Phase-7 대비**: Phase-7은 분할 임계값 [P7-V06], 조각 크기 [P7-V07], 오버랩 [P7-V08]. Phase-8은 분할 임계값을 설정하지 않고, 전략별로 분기한다.
>

---

### 3.4 메타데이터 스키마

### 3.4.1 공통 메타데이터 (모든 청크)

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "R1-2504995-38_214-body-003" | 조회/업데이트 |
| **tdocNumber** | String | Tdoc 번호 (**KG 연결 키**) | "R1-2504995" | KG 연결 (Phase-1) |
| **chunkType** | String | 청크 유형 | "header" / "body" | 시나리오 7 vs 1~6 분리 |
| **specNumber** | String | 대상 TS 번호 | "38.214" | 필터링 (시나리오 3) |
| **crNumber** | String | CR 번호 | "CR0675" | 식별 |
| **category** | String | CR 카테고리 | "B" / "F" | 필터링 (시나리오 4) |
| **workItem** | String | Work Item | "NR_MC_enh2-Core" | 필터링 (시나리오 2) |
| **meeting** | String | 회의 | "RAN1#121" | 필터링 |
| **source** | String | 제출 회사 | "Samsung" | 필터링 |

### 3.4.2 본문 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | 변경 Section 목록 | ["5.1.2.1", "5.1.3.2"] | 필터 (시나리오 5). Phase-4 modifiesSection |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.214-5.1.2.1"] | Phase-7 연결 키 |
| **chunkSectionId** | String | 이 청크가 속한 Section (전략 C) | "38.214-5.1.2.1" | Section 단위 식별 |
| **chunkIndex** | Integer | 분할 시 순번 (0-based) | 0, 1, 2 | 순서 복원 |
| **totalChunks** | Integer | 해당 CR의 총 본문 청크 수 | 5 | 문맥 정보 |
| **strategy** | String | 적용된 청크 전략 | "A" / "B" / "C" / "D" | 디버깅/분석 |

### 3.4.3 헤더 청크 추가 메타데이터

| 필드 | 타입 | 설명 | 예시 | 용도 |
| --- | --- | --- | --- | --- |
| **title** | String | CR 제목 | "다중 반송파 지원 갱신" (설명용 예시) | 결과 표시 |
| **bodySnippet** | String | 본문 첫 200자 (전략 A 시 전체) | "변경 본문 설명용 예시" | 미리보기 |
| **crPackId** | String | Cover sheet RP번호 | "RP-251578" | Phase-4 CRPack 연결 |
| **tsgMeeting** | String | TSG 회의 (Cover sheet) | "RAN#107" | Phase-4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | 변경 Section 목록 | ["5.1.2.1", "5.1.3.2"] | Phase-4 modifiesSection. 시나리오 5 지원 |
| **sectionIds** | String[] | Phase-7 sectionId 형식 | ["38.214-5.1.2.1"] | Phase-7 연결 키. 시나리오 6 지원 |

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

> **Cross-Spec (Phase-4 CQ2)**: affectsCoreSpec, affectsTestSpec, affectsOMSpec는 극소수 CR만 해당하므로 Qdrant 메타데이터에 포함하지 않는다. 필요 시 KG 쿼리로 해결. hasCR(CRPack → CR 역관계)도 동일하게 KG 영역이다.
>

---

### 3.5 chunkId 생성 규칙

| 청크 유형 | 패턴 | 예시 |
| --- | --- | --- |
| 헤더 청크 | `{tdocNumber}-{spec}-header` | "R1-2504995-38_214-header" |
| 본문 청크 (단일) | `{tdocNumber}-{spec}-body-000` | "R1-2504995-38_214-body-000" |
| 본문 청크 (분할) | `{tdocNumber}-{spec}-body-{NNN}` | "R1-2504995-38_214-body-003" |
| HARD_MAX 조각 | `{부모 chunkId}-{NNN}` | "R1-2504995-38_214-body-003-001" |

> `{spec}` 은 specNumber 의 `.` 을 `_` 로 바꾼 값이고, specNumber 가 없으면 `unknown` 이다. 같은 TDoc 이 여러 spec 을 고칠 때 spec 별 청크의 ID 가 겹치지 않게 넣는다(파서 `01_parse_cr_chunks.py` 의 `build_header_chunk` · `_make_body_chunk`).
> 본문 NNN 은 0-padded 3자리이고 000 부터 센다. HARD_MAX 조각의 NNN 은 001 부터 세고, 이미 있는 ID 와 겹치면 다음 빈 번호를 쓴다(`_harden_keep_prefix`). header 도 상한을 넘으면 같은 규칙으로 `-header-{NNN}` 이 된다.
>

---

### 3.6 청크 수 추정 — Unique CR 기준 (dedup 후)
> Appendix A [P8-V07]은 전략별 CR 수, [P8-V05]·[P8-V06]은 각각 전체 헤더·본문 청크 수를 기록한다. 전략별 청크 수는 같은 실행의 결과에서 별도로 집계한다.

> unique CR ([P8-V04]) → [P8-V01] Chunk. Phase-7 ([P7-V05] Chunk)보다 큰 규모.
>

> 구축 당시 전략별 CR 수는 B가 가장 많았다 ([P8-V07]). 전략 B의 기본 본문 구조는 CR당 1개이며, 전략 C/D는 여러 본문 청크를 만들 수 있다 (§3.2·§3.3).
>

### 3.6.1 전략 D 상세
구축 당시의 분포와 관측 범위는 Appendix A에서 확인한다.

> 전략 D 대상 CR (Heading 미보유·소수 + body 대형)은 38.212/38.214에 집중. [P8-V07]은 전략별 CR 수, [P8-V20]은 전체 body 보유 CR의 토큰 구간 분포다. 전략 D의 CR별 토큰·청크 수는 같은 실행의 결과에서 집계한다.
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
| 항목 | 값 |
| --- | --- |
| 토큰 수 | 저장된 헤더 청크의 tokenCount로 확인 |
| 구성 | 구조화 텍스트. 필드명 포함하여 검색 맥락 제공 |

> 필드명("Reason for change:" 등)을 텍스트에 포함하면 "변경 이유"로 검색 시 관련 청크 매칭 확률이 높아진다.
> 전략 A 만 `Change text:` 줄을 붙인다. 변경 표지 문단(`<End of modified section>` 등)을 본문 토큰에서 제외하면 전략 B 로 분류되던 짧은 CR 이 전략 A 로 재분류된다. 헤더만 임베딩하면 그 CR 의 변경 내용이 검색에서 사라진다(예: RAN4 R4-1913520 의 CSI-RS/SSB beam correspondence 문장은 본문에만 있다). 본문이 100 토큰 미만이라 헤더 청크의 Reason/Summary 를 흐리지 않는다.
>

---

### 3.8 본문 청크 텍스트 구성

### 전략 B (단일 청크)

```
[CR {crNumber} | {specNumber} | Clauses: {clausesAffected}]
{변경 본문 전체 텍스트}
```

> 주의: `{clausesAffected}` 자리에는 CR 표지의 Clauses affected 필드의 텍스트를 원문 그대로(연속 공백만 한 칸으로) 포함한다(`clauses_affected_text`). 절 번호 문법을 통과한 것만 남긴 절 목록(`clauses_affected_list`, payload `clausesAffected` · `sectionIds` 의 입력값)을 쓰면 새 절(`5.2.x`) · `ASN.1` · `All` · 부록 · 표 칸이 빠져 그 글이 검색에서 사라진다. 예: R3-196459 는 표지에 `5.2.x, 6.1.x` 로 적혔는데 절 목록이 비어 `Clauses: ` 만 남았다. 실측(이 규칙 전): 절 목록이 빈 전략 B CR 이 RAN1 4 · RAN2 61 · RAN3 34 · RAN4 97 건, 표지보다 항목이 감소한 CR 이 RAN1 28 · RAN2 265 · RAN3 533 · RAN4 749 건이었다. 절 목록은 Section 연결과 payload 필터에만 쓴다. RAN5 는 처음부터 원문 그대로 포함한다.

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
| 컬렉션 이름 | (구현 설정 참조) | Phase-6 TDoc 컬렉션, Phase-7 TS Section 컬렉션과 별도 (컬렉션명은 Phase-11 [P11-V03]) |
| 벡터 차원 | 임베딩 모델에 따라 결정 | Phase-7과 동일 모델 사용 권장 (시나리오 6 Cross-DB) |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | [P8-V01] | 매우 작은 규모 |
| 페이로드 인덱스 | chunkType, specNumber, category, workItem, meeting, clausesAffected | 필터링용 |

> **규모**: [P8-V01] 포인트는 Phase-7 ([P7-V05])보다 크고 Phase-6 전체(Phase-6 Appendix A 참조)보다는 작다. 임베딩/청크 품질이 핵심.
>
>
> **임베딩 모델**: Phase-7과 동일 모델 사용을 권장한다. 시나리오 6(CR ↔ TS 교차 검색)에서 벡터 공간 호환이 전제.
>

---

### 3.10 KG 연결 설계

| 연결 | Phase-8 Qdrant | → | KG/다른 VDB | 키 |
| --- | --- | --- | --- | --- |
| CR → Phase-1 Tdoc | tdocNumber | → | Neo4j CR 노드 | tdocNumber |
| CR → Phase-7 TS Section | sectionIds[] | → | Phase-7 TS Section 컬렉션 | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack 노드 | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section 노드 | sectionId (modifiesSection) |

> **연결 방향**: Phase-8 → Phase-1(필수), Phase-8 → Phase-7(선택), Phase-8 → Phase-4(선택). Graph DB 없이도 기본 시맨틱 검색은 동작한다 (Step-0 전제 조건).
>

### 3.10.1 sectionId 매핑 상세

clausesAffected → sectionId 매핑:

| 항목 | 값 |
| --- | --- |
| 총 매핑 | [P8-V02]개 (CR에서) |
| unique sectionId | 연결된 Step-1의 동일 실행 매핑 집계 참조 |
| CR당 평균 | Appendix A [P8-V02]의 당시 평균 2.6 (해당 표의 CR 분모 기준) |

> 다수의 Section이 여러 CR에 의해 수정되었다. 이는 시나리오 5("이 Section이 왜 변경됐나?")에서 복수 CR이 반환되는 경우를 의미한다. Phase-4 modifiedByCR 역관계와 일치.
>

---

### 3.11 출력 파일

CR 청크 파싱(`01_parse_cr_chunks.py`)은 WG 디렉토리 아래에 파일 두 개를 쓴다. CR별 하위 디렉토리나 헤더 청크 별도 파일은 만들지 않으며, 헤더 청크는 `chunkType` 으로 본문 청크와 구분한다.

```
vectordb/parsed/cr/RAN1/
├── ran1_cr_chunks.json      # 전체 청크 + 메타데이터 (Vector DB 적재 입력)
└── parse_stats.json          # 파싱 통계
```

표지(cover sheet) 메타데이터는 이 단계의 산출이 아니라 입력이다. Phase-4 가 만든 `ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cover_sheets.json` 과 `cr_documents.json` 을 읽어 청크 메타데이터에 붙인다.

---

### 3.12 청크 예시

### 헤더 청크 예시

```json
{
  "chunkId": "R1-2504995-38_214-header",
  "chunkType": "header",
  "tdocNumber": "R1-2504995",
  "specNumber": "38.214",
  "crNumber": "CR0675",
  "category": "B",
  "workItem": "NR_MC_enh2-Core",
  "meeting": "RAN1#121",
  "source": "Nokia",
  "title": "Introduction of Multi-carrier enhancements",
  "crPackId": "RP-251578",
  "clausesAffected": ["5.1.2.1", "5.1.3.2", "5.1.5"],
  "sectionIds": ["38.214-5.1.2.1", "38.214-5.1.3.2", "38.214-5.1.5"],
  "bodySnippet": "<설명용 bodySnippet 값: 사용자 PC에서 원문을 파싱해 생성>",
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>"
}
```

### 본문 청크 예시 (전략 C — Section 분할)

```json
{
  "chunkId": "R1-2504995-38_214-body-002",
  "chunkType": "body",
  "tdocNumber": "R1-2504995",
  "specNumber": "38.214",
  "crNumber": "CR0675",
  "category": "B",
  "workItem": "NR_MC_enh2-Core",
  "meeting": "RAN1#121",
  "source": "Nokia",
  "clausesAffected": ["5.1.2.1", "5.1.3.2", "5.1.5"],
  "sectionIds": ["38.214-5.1.2.1", "38.214-5.1.3.2", "38.214-5.1.5"],
  "chunkSectionId": "38.214-5.1.3.2",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>"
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
| **trade-off** | 총 토큰 소폭 증가 ([P8-V01] 규모에서 무시 가능) |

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
| **근거** | ~[P8-V01] 포인트로 매우 작은 규모. chunkType 필터로 헤더/본문 분리 가능. 별도 컬렉션은 관리 복잡도만 증가 |
| **대안** | 헤더/본문 컬렉션 분리 → 규모가 커지면 검토 (컬렉션명은 Phase-11 [P11-V03]) |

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
| **Precision@5** | 상위 5개 청크 중 관련 CR 비율 |  | ~[P8-V01] 포인트로 작은 DB |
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
| 1-1 | "SBFD resource allocation" | 38.214 CR0673 (duplex_evo) 본문 청크 | Recall@10 |
| 1-2 | "wake-up signal DRX configuration" | 38.213 CR0708, 38.214 CR0674 (LPWUS) 본문 청크 | Recall@10 |
| 1-3 | "beam prediction AI/ML" | 38.214 CR0672, CR0690 (AIML) 본문 청크 | Recall@10 |
| 1-4 | "multi-carrier scheduling" | 38.214 CR0675 (MC_enh2) 본문 청크 | Recall@10 |
| 1-5 | "NTN PDCCH repetition" | 38.213 CR0712 또는 CR0723 (NTN_Ph3) 본문 청크 | Recall@10 |
| 1-6 | "HARQ process extension 32" | 38.212 CR0222r1 (TEI19) 본문 청크 | Recall@10 |

### 시나리오 2: Work Item별 변경 내용 집계 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "CSI 관련 변경" | workItem=NR_MIMO_Ph5-Core | 해당 WI의 CR 중 CSI 관련 본문 | Recall@5 |
| 2-2 | "전체 변경 요약" | workItem=NR_NTN_Ph3-Core | 해당 WI의 CR 본문 전체 반환 | 100% 커버리지 |
| 2-3 | "SRS 관련 변경" | workItem=TEI19 | 해당 WI의 CR 중 SRS 관련 본문 | Recall@5 |
| 2-4 | "energy saving 관련 변경" | workItem=Netw_Energy_NR_enh-Core | 해당 WI CR 본문 반환 | Recall@5 |

### 시나리오 3: TS + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 3-1 | "PDCCH monitoring" | specNumber=38.213 | 38.213 CR 중 PDCCH 관련 | Recall@5 |
| 3-2 | "resource allocation 변경" | specNumber=38.214 | 38.214 CR 중 관련 CR | Recall@5 |
| 3-3 | "HARQ process" | specNumber=38.212 | 38.212 CR 중 관련 CR | Recall@5 |
| 3-4 | "CAS muting" | specNumber=38.211 | 38.211 CR 중 관련 CR | Recall@5 |

### 시나리오 4: Category별 변경 내용 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 4-1 | "beam management 새 기능" | category=B | Cat B CR 중 beam 관련 | Recall@5 |
| 4-2 | "mobility 오류 수정" | category=F | Cat F CR 중 mobility 관련 | Recall@5 |
| 4-3 | "MIMO Phase 5 기능 도입" | category=B, workItem=NR_MIMO_Ph5-Core | 복합 필터 동작 확인 | Recall@5 |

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
| F-1 | specNumber="38.214" | "CSI" | 38.214 청크만 반환 | 100% 필터 정확성 |
| F-2 | workItem="TEI19" | "HARQ" | TEI19 소속 CR 청크만 반환 | 100% 필터 정확성 |
| F-3 | category="F" | "correction" | Cat F 청크만 반환 | 100% 필터 정확성 |
| F-4 | meeting="RAN1#121" | "beam" | RAN1#121 청크만 반환 | 100% 필터 정확성 |
| F-5 | chunkType="header" | "reason" | 헤더 청크만 반환 | 100% 필터 정확성 |
| F-6 | chunkType="body" | "PDCCH" | 본문 청크만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 청크 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | 전략 A CR 검색 — "LP-WUS measurement definition" | 38.215 CR0071/CR0074 헤더 청크 반환 (본문 청크 없음) | chunkType=header만 존재 |
| E-4 | 전략 D 분할 청크 — "multi-carrier scheduling bandwidth part" | CR0675 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-5 | 한국어 질문 "빔 예측 AI/ML 변경" | AIML 관련 CR 반환 | Recall@10 |
| E-6 | 긴 자연어 쿼리 "In Rel-19, which CRs modified the CSI reporting procedure?" | MIMO_Ph5 관련 CR 반환 | Recall@10 |
| E-7 | 복합 필터 — category=B + workItem=NR_MIMO_Ph5-Core + specNumber=38.214 | 해당 조건 CR만 반환 | 100% 필터 정확성 |

---

### 4.6 2-청크 구조 검증

헤더/본문 분리가 검색 품질에 미치는 영향 검증:

| # | 테스트 | 비교 | 성공 기준 |
| --- | --- | --- | --- |
| H-1 | "SBFD 도입 이유" → chunkType=header vs chunkType=body | 헤더에서 더 높은 유사도 | header 유사도 > body 유사도 |
| H-2 | "SBFD resource allocation procedure" → header vs body | 본문에서 더 높은 유사도 | body 유사도 > header 유사도 |
| H-3 | "MIMO Phase 5 변경 이유" → header only 검색 | Reason/Summary 매칭 확인 | Recall@5 |
| H-4 | "MIMO Phase 5 CSI 변경 내용" → body only 검색 | 변경 본문 매칭 확인 | Recall@5 |

> H-1, H-2는 2-청크 분리의 핵심 가설 검증: "왜 변경했는지"는 헤더에서, "무엇을 변경했는지"는 본문에서 더 잘 매칭되어야 한다.
>

---

### 4.7 KG 연결 무결성 테스트

> K-3 설명: Phase-8 sectionIds([P8-V02]개 매핑)가 Phase-7에 실제 존재하는지 확인. Phase-7 대상 TS는 해당 목록의 38.2xx(38.291 포함)이므로 36.211 관련 매핑은 대상 외.
K-4 설명: Phase-4 CRPack 노드 존재 여부. Cover sheet (Phase-4 Appendix A 참조)에서 파싱된 crPackId만 대상.
>

---

### 4.8 전략별 분할 결과 검증
| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| S-1 | 전략 A (Appendix A [P8-V07] 참조): 헤더 청크만 존재, 본문 청크 없음 | 헤더 청크 수 = 전략 A CR 수 | 100% |
| S-2 | 전략 B (Appendix A [P8-V07] 참조): CR당 헤더 1 + 본문 1 = 2 청크 | 청크 수 = 2 × 전략 B CR 수 | 100% |
| S-3 | 전략 C (Appendix A [P8-V07] 참조): 각 CR의 본문 청크 수 = Heading 기반 Section 수 | Section 분할 일치 | 95% (오차 허용) |
| S-4 | 전략 D (Appendix A [P8-V07] 참조): 각 CR의 청크 수 ≈ body_tokens / (구현 설정 조각 크기) | 토큰 기반 분할 일치 | 90% (오차 허용) |
| S-5 | 전체 청크 수 ~[P8-V01]개 | 헤더 + 본문 | ±10% |
| S-6 | 모든 본문 청크 ≤ 최대 청크 크기 | 초과 없음 | 100% |
| S-7 | 모든 청크 ≥ 최소 청크 크기 (전략 A 제외) | 미달 없음 | 100% |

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

> Phase 1은 Phase-8 단독으로 실행 가능 (테스트 카테고리 — §4.12 참조). Phase 2는 KG 연동 필요. Phase 3은 Phase-7 필요.
>

---

### 4.10 LLM 자연어 답변 검증

### 4.10.1 페르소나별 테스트

| ID | 페르소나 | 시나리오 | 질문 | 기대 Source CR | Ground Truth (요약) |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "SBFD에서 resource allocation 절차가 어떻게 변경됐나?" | CR0673 (duplex_evo) | "subband full duplex 시 UL/DL resource 분리..." |
| LLM-002 | 표준화 | 7 | "MIMO Phase 5에서 CSI 보고가 변경된 이유는?" | MIMO_Ph5 관련 CR 헤더 | NR MIMO Phase 5 지원 보완 |
| LLM-003 | IP/특허 | 5 | "38.214-5.2.1.1이 왜 변경됐는지 근거를 찾아줘" | CR0672, CR0673, CR0677 등 | "AIML beam prediction, duplex evo, MIMO_Ph5..." |
| LLM-004 | 전략/기획 | 2 | "NTN Phase 3에서 어떤 변경이 있었는지 요약해줘" | NTN_Ph3 7건 CR | "PDCCH repetition, timing advance..." |
| LLM-005 | HW/SW | 1 | "AI/ML 빔 예측 관련 38.214 변경 내용을 설명해줘" | CR0672, CR0690 (AIML) | "beam prediction procedure, CSI reporting..." |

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
| 정확성 | ≥ 80% |
| 출처 명시율 | 100% |
| 완전성 | ≥ 80% |
| 환각률 | 0% |

---

### 4.11 검증 리포트 형식

```
=== Phase-8 CR Vector DB 검증 결과 ===

[요약]
- 총 테스트 케이스: §4.12 목록 참조 (LLM 답변 5개 별도)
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

### 4.12 테스트 케이스 카테고리 요약

각 카테고리의 상세 테스트 목록은 §4.3~§4.10, §4.10 LLM 답변 참조.

| 카테고리 | KG 의존 | Phase-7 의존 | 검증 Phase |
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

> Phase 1 (Phase-8 단독): 시나리오 1~5·7 + F + E + H + S — 가장 먼저 실행 가능
>
>
> Phase 2 (KG 연동): K (KG 연결 무결성) — Phase-1+4 Neo4j 필요
>
> Phase 3 (Phase-7 Qdrant): 시나리오 6
>
> Phase 4 (LLM 답변): LLM 답변 품질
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
| **특히 중요** | 전략 D의 대형 Heading-less CR (분할 결과 — 연결된 Step-1 기록)이 올바르게 분할되는지 |

### 4.13.3 시나리오 5 Phase 1 배정

| 항목 | 내용 |
| --- | --- |
| **결정** | 시나리오 5(clausesAffected 필터)를 Phase 1에 배정 (KG 불필요) |
| **근거** | clausesAffected는 Qdrant 메타데이터로 저장되므로 KG 없이 필터링 가능. Phase-4 modifiesSection의 VDB 구현이므로 Phase-8 단독 테스트로 충분 |
| **Phase-7과 차이** | Phase-7 시나리오 5(Tdoc↔TS 교차)는 Phase-6 의존이었지만, Phase-8은 메타데이터 기반이므로 의존성 없음 |

## Appendix A: 기준 수치 (Phase-8)

> 이 표는 설계 기준과 비고에 적힌 구축 당시 관측을 보존한다. 후속 실행의 입력·산출물과 집계 범위는 문서 앞의 연결된 기록에서 확인한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P8-V01 | 총 청크 수 (헤더+본문) | 11,416 | Qdrant 적재 포인트 수 (재측정, Phase-11 후속 incremental. 직전 측정치 11,172) |
| P8-V02 | clausesAffected 매핑 수 | 6,302 | 2,434 CR에서 파싱된 합계. CR당 평균 2.6 |
| P8-V03 | 입력 CR DOCX 수 | 1,942 | DOCX 수집 성공 건수. Portal 기준 1,967건 중 FTP 미존재 25건 제외 |
| P8-V04 | 파싱 성공 CR | 1,961 | header_chunks 카운트 = strategy 부여된 CR 수. 재측정 (Qdrant facet chunkType=header). 직전 1,962, HARD_MAX 분할 영향으로 -1. (errors 514 제외 후) |
| P8-V05 | header chunks | 1,961 | 모든 파싱 성공 CR이 1개의 header chunk 보유. 재측정 (Qdrant facet, 직전 1,962, -1) |
| P8-V06 | body chunks | 9,455 | (재측정, Qdrant facet chunkType=body). [P8-V01]=11,416 = header 1,961 + body 9,455. 직전 9,210 (header 1,962 + body 9,210 = 11,172) |
| P8-V07 | Strategy 분포 | 4종 | (재측정, Qdrant facet chunkType=header, 합계 [P8-V04]=1,961): A 헤더 전용=17 (0.9%), B 단일 청크=1,272 (64.9%), **C Section 분할=558 (28.5%, 직전 559, -1)**, D 토큰 기반 분할=114 (5.8%). -1 변동은 strategy C에서 발생 (38.214 spec의 1건이 빠짐, P8-V11 분포 참조) |
| P8-V10 | TS spec별 body 토큰 분포 | 17 spec | (재측정, Qdrant facet, 합계 10,413,737 tok, body chunks 9,455): 38.214=4,119,892 (39.6%), 38.213=2,477,837 (23.8%), 38.212=1,660,633 (15.9%), 38.211=1,108,389 (10.6%), 36.213=655,511 (6.3%), 37.213=143,892 (1.4%), 38.215=95,732 (0.9%), 36.212=91,835 (0.9%), 38.202=40,588 (0.4%), 37.985=10,609 (0.1%), 기타 7 spec=8,819 (0.1%). 직전 측정 (10,108,299 tok, body 9,210) 대비 +305,438 토큰 증가 (HARD_MAX 분할 + Phase-11 incremental 누적) |
| P8-V11 | TS spec별 CR 수 분포 | 17 spec | (재측정, header chunks=1,961 분모): 38.213=694 (35.4%), 38.214=681 (34.7%, 직전 682, -1), 38.212=232 (11.8%), 38.211=158 (8.1%), 38.215=68 (3.5%), 37.213=54 (2.8%), 38.202=34 (1.7%), 36.213=16 (0.8%), 37.985=7 (0.4%, 신규 등장), 36.212=5 (0.3%), 기타 7 spec=12 (0.6%). 38.213/38.214가 핵심 (합 70.1%) |
| P8-V20 | CR body 토큰 구간 분포 (CR 단위) | 7개 구간 | (재측정, body 보유 CR 1,945개, 토큰 합 10,413,737): 0~100=0 (0.0%), 100~500=512 (26.3%), 500~2K=756 (38.9%), 2K~5K=288 (14.8%), 5K~10K=151 (7.8%), 10K~50K=196 (10.1%, 직전 203, -7), 50K+=42 (2.2%, 직전 35, +7). 토큰 합 분포: 100~500=1.6%, 500~2K=7.5%, 2K~5K=8.8%, 5K~10K=10.4%, 10K~50K=39.4%, 50K+=32.3% (대형 CR이 토큰 합의 71.7% 점유). -7/+7 이동은 7개 CR이 50K 임계 넘어선 결과 (정확 토큰 재측정으로 일부 CR이 더 큰 구간으로 이동) |
