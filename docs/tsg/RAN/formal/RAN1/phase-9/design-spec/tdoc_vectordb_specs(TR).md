# RAN1 Phase-9: TR 본문 Vector DB 설계

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

TR 절 본문 검색, 메타데이터 필터, KG 연결과 답변 품질의 설계 기준을 정의한다. 아래 단일 최신본 기준 설계와 Appendix A의 역사 기준값은 보존하며, release 확장 절차와 입력별 측정 기록은 [운영 개요](../README.md), 현행 판정 범위는 [Step-3](../step3_validation.md)에서 확인한다. 전수 메타데이터·KG 정확성과 답변 품질은 각각의 검증 절차로 확인한다.

저장된 측정의 파일은 TR 26개·청크 3,323개, Qdrant는 최신층 3,143점·release 층 99점이다. 이 측정의 release 계획 139개와 적재 리포트 99개를 실행별로 구분하고 설계 기준선과 함께 보존한다.

---

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 역할 |
| --- | --- | --- |
| Phase-5 | TR 메타데이터, TR→TS 영향 관계, TR 간 참조 | TR 식별과 영향·참조 관계 탐색 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | 회의 기고문의 제안 원문 검색 |
| Phase-7 | TS Section 본문 시맨틱 검색 | 규격 절의 기술 내용 검색 |
| **Phase-9** | **TR Section 본문 시맨틱 검색** | **연구 보고서의 분석·평가 원문 검색** |

> Phase-5(TR 온톨로지)는 TR의 scope(연구 범위), conclusions(결론)을 1~10문장 요약으로 저장한다. TR 본문의 기술 분석, 시뮬레이션 결과, 평가 데이터 등 상세 내용은 저장하지 않는다.
>
>
> Phase-9는 이 본문 텍스트를 Vector DB에 저장하여 시맨틱 검색을 가능하게 한다.
>

### 0.2 해결하는 문제

| 기존 탐색 | Phase-9가 연결하는 본문 검색 |
| --- | --- |
| TR 메타데이터 검색 (Phase-5) | TR **본문 내용**으로 시맨틱 검색 (Phase-9 단독) |
| TR→TS 영향 관계 탐색 (Phase-5) | 영향 관계의 **연구 근거** 조회 (Phase-5 + Phase-9 조합) |
| TR 간 참조 관계 탐색 (Phase-5) | 참조 대상 TR의 **실제 내용** 조회 (Phase-5 + Phase-9 조합) |
| Tdoc 원문 검색 (Phase-6) | TR 연구 결과와 Tdoc 제안 간 **교차 검색** (Phase-6 + Phase-9 조합) |
| TS Section 본문 검색 (Phase-7) | 관련 TR·TS 절 후보 조회 후 연구 결과의 규격 반영 근거 대조 (Phase-7 + Phase-9 조합) |

### 0.3 전체 아키텍처

```
    +---------------------------------------------------------------+
    |                          사용자 질문                          |
    +---------------------------------------------------------------+
                                    |
                                    v
    +---------------------------------------------------------------+
    |                    LlamaIndex (초기 설계)                     |
    +---------------------------------------------------------------+
                                    |
        +------------------+--------+---------+------------------+
        v                  v                  v                  v
+----------------+ +----------------+ +----------------+ +----------------+
|Neo4j           | |Qdrant          | |Qdrant          | |Qdrant          |
|Phase-1 to 5    | |Phase-6         | |Phase-7         | |Phase-9         |
|                | |                | |                | |                |
|TDoc (P1)       | |TDoc 본문       | |TS 본문         | |TR 본문         |
|Resolution (P2) | |                | |                | |                |
|TS (P3)         | |연결 키         | |연결 키         | |연결 키         |
|CR (P4)         | |tdocNumber      | |sectionId       | |trNumber        |
|TR (P5)         | |                | |                | |                |
+----------------+ +----------------+ +----------------+ +----------------+
        |                                                        |
        +---------------------- trNumber ------------------------+
```

> Phase-6·Phase-7 Qdrant와 Phase-9 Qdrant 간 교차 시맨틱 검색은 Step-1에서 정의한다. 동일 임베딩 모델 사용이 전제이다.
>

### 0.4 전제 조건

> 본 Vector DB는 Phase-1~5 Knowledge Graph의 확장이다.
>
> - Phase-5 TR 메타데이터와 연결 (**trNumber** 키)
> - Phase-5 TRImpact 관계 활용 (TR→TS 영향 추적)
> - Phase-5 referencesTR 관계 활용 (TR 간 참조)
> - Graph DB 데이터 없이도 기본 시맨틱 검색은 동작

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-5 TR 온톨로지 | 설계 시 필수 | trNumber 체계, TRImpact/referencesTR 관계 설계 |
| Phase-5 Neo4j 인스턴스 | 런타임 선택 | Hybrid 검색 시 TR→TS 영향 추적, TR 간 참조 조회. 없어도 기본 시맨틱 검색은 동작 |
| Phase-6 Tdoc Vector DB | 선택 | Tdoc ↔ TR 교차 시맨틱 검색 |
| Phase-7 TS Vector DB | 선택 | TS Section ↔ TR 교차 시맨틱 검색 |
| Phase-1~4 | 없음 | 직접 의존성 없음 (Phase-5를 통해 간접 연결) |

### 0.6 Phase-6·Phase-7과의 관계

Phase-9는 Phase-6·Phase-7과 동일한 기술 스택(Qdrant)을 사용하지만, 대상 문서의 성격이 다르다.

| 항목 | Phase-6 (Tdoc VDB) | Phase-7 (TS VDB) | Phase-9 (TR VDB) |
| --- | --- | --- | --- |
| 대상 문서 | Tdoc docx (Phase-1 [P1-V01] 참조) | TS docx ([P7-V10]건) | TR docx (§2.1, §2.2 참조) |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) | 반정형 (3GPP 연구 보고서) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 계층 (H1~H6) | 일관된 계층 (H1~H7) + Annex |
| KG 연결 키 | tdocNumber | sectionId | trNumber |
| KG Section 구조 | 없음 (Tdoc 단위) | Phase-3에 존재 (sectionId) | **없음** (자체 trSectionId 생성) |
| 대상 규모 | PoC: [P6-V01] / 전체: Phase-1 [P1-V01] 참조 | [P7-V10]건 (Phase-7 Appendix A 참조) | §2.1, §2.2 참조 |
| PoC 범위 | RAN1#120 | 없음 | 없음 (전체가 PoC 규모) |
| Annex 처리 | 해당 없음 | 내용 있는 Annex만 | 분할 파일 합류 + CH 제외 |

> Phase-9는 PoC 범위를 별도로 설정하지 않는다. 전체 파일을 한 번에 처리 가능한 규모이다.
>

---

### 1. 용어 정의

**기존 용어 (Phase-5 온톨로지에서 정의됨)**

| 용어 | 정의 | Phase-5 참조 |
| --- | --- | --- |
| **TR** | Technical Report. 3GPP 연구 보고서 | TechnicalReport 클래스 |
| **trNumber** | TR의 고유 식별자 | TechnicalReport.trNumber |
| **TRImpact** | TR이 TS에 미치는 영향 관계 | TRImpact 클래스 |
| **ImpactType** | 영향 유형 (NewTS, NewSection, ExtendSection, NoChange) | Enum |
| **TRStatus** | TR 상태 (Draft, Completed, Living) | Enum |

**Phase-9 신규 용어**

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| trSectionId | TR Section의 고유 식별자. `{trNumber}-{sectionNumber}` 형식 | 38.769-4.2.1, 38.875-A.1 |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각 | Section 1개 = Chunk 1개 (기본) |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 |  |
| 시맨틱 검색 | 의미 기반 유사도 검색 | "빔 관리" → beam management |
| Hybrid 검색 | KG + Vector 조합 검색. Neo4j 그래프 탐색과 Qdrant 시맨틱 검색의 조합 | KG에서 TR→TS 영향 탐색 → Vector에서 TR 본문 조회 |
| Annex 분할 파일 | 본문에서 분리된 별도 Annex docx 파일 | 38858-i20_Annex_B_1_B_2.docx |

> 파싱 관련 상세 용어(Annex 경계 감지, Heading 계층 역전, 컨테이너 섹션, 초대형 섹션 등)는 Step-2(데이터 소스)에서 정의한다.
>

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TR Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| 기존 자산 | Neo4j (TR 메타데이터 — Phase-5), Qdrant (Tdoc 원문 — Phase-6, TS 원문 — Phase-7) |
| 신규 구축 | Qdrant (TR Section 본문) |
| 데이터 소스 | TR docx 파일 (본문 + Annex 분할) |
| 대상 범위 | TR 전체 (PoC 분리 불필요) |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 0 | 배경 | 왜 필요한가? | 문제 정의, 아키텍처, 의존성 |
| Step 1 | 목표와 범위 | 검색 대상은 무엇인가? | 검색 시나리오, 포함/제외 범위 |
| Step 2 | 데이터 소스 | 문서 구조가 어떤가? | 문서 구조 분석, Annex 처리, 특수 요소 |
| Step 3 | 저장 구조 | 어떻게 저장할 건가? | 청크 단위, 메타데이터, KG 연결 키 |
| Step 4 | 검증 | 잘 되는지 어떻게 확인하나? | 테스트 시나리오, 성공 기준 |

---

### 4. 제약사항 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| 임베딩 모델 선택 | 구현 단계에서 결정 |
| Qdrant 설정/인덱스 구성 | 구현 단계에서 결정 |
| 청킹 알고리즘 코드 | 구현 단계에서 작성 |
| 성능 최적화 (latency, throughput) | 구현 이후 |
| TR 멀티버전 관리 | 복잡도 증가, 향후 확장 |
| RAN1 외 TR (36.xxx 등) | Scope 한정 |
| Phase-5 Ontology에 TR Section 노드 추가 | Phase-9 Scope 밖. 향후 확장 가능 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TR Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| **대상 범위** | **TR 전체** |
| 대상 버전 | 단일 버전 (최신본). cl(clean) 버전 우선, cl 없으면 원본 |
| PoC 범위 | 없음 (전체가 PoC 규모) |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **HW/SW 엔지니어** | TR 연구 결과에서 기술 분석·시뮬레이션 상세 내용 찾기 | "Ambient IoT의 에너지 하베스팅 기술 분석 결과는?" |
| **표준화 엔지니어** | TR 연구 결과와 TS 반영 간 관련성 확인 | "38.843의 AI/ML 연구 결과 중 TS에 반영된 부분은?" |
| **전략/기획** | 특정 기술 영역의 연구 동향과 미래 방향 파악 | "Rel-18 positioning 관련 연구 결론은?" |
| **IP/특허** | 기술 기여 증거 확보, 연구 배경 원문 확인 | "LP-WUS 수신기 성능 평가 결과는?" |

### 1.3 검색 시나리오

### 시나리오 1: 기술 키워드 검색 (Vector 단독)

| 항목 | 내용 |
| --- | --- |
| 설명 | TR 본문에서 기술 키워드로 관련 Section 검색 |
| 입력 | 자연어 질문 또는 기술 키워드 |
| 출력 | 관련 TR Section 본문 + trSectionId |
| KG 의존 | 없음 |
| 우선순위 | 높음 |
| 예시 | "energy harvesting for ambient IoT" → 38.769 관련 Section |

### 시나리오 2: TR 번호 + 키워드 조합 (Vector + 메타데이터 필터)

| 항목 | 내용 |
| --- | --- |
| 설명 | 특정 TR 내에서 키워드 검색 |
| 입력 | trNumber + 자연어 질문 |
| 출력 | 해당 TR의 관련 Section 본문 |
| KG 의존 | 없음 (메타데이터 필터만) |
| 우선순위 | 높음 |
| 예시 | "38.843에서 inference procedure 관련 내용" |

### 시나리오 3: 상태/릴리스 + 키워드 (Vector + 메타데이터 필터)

| 항목 | 내용 |
| --- | --- |
| 설명 | TR 상태(Draft/Completed/Living) 또는 릴리스로 필터링 후 키워드 검색 |
| 입력 | trStatus 또는 release + 자연어 질문 |
| 출력 | 필터된 TR의 관련 Section 본문 |
| KG 의존 | 없음 (메타데이터 필터만) |
| 우선순위 | 높음 |
| 예시 | "Rel-18 TR 중 positioning enhancement 연구 결과" |

### 시나리오 4: TR→TS 영향 연계 (KG→Vector)

| 항목 | 내용 |
| --- | --- |
| 설명 | KG에서 TR→TS 영향 관계 탐색 → TR 본문에서 연구 근거 조회 |
| 입력 | TS 번호 또는 Section + "이 변경의 연구 배경은?" |
| 출력 | TR Section 본문 (해당 TS에 영향을 미친 TR의 관련 내용) |
| KG 의존 | Phase-5 필수 (TRImpact: impactsSpec, impactsSection) |
| 우선순위 | 중간 |
| 예시 | "38.211에 영향을 미친 TR 연구 내용은?" → Phase-5에서 38.769 등 탐색 → Phase-9에서 본문 조회 |

### 시나리오 5: TR 간 교차 참조 (KG→Vector)

| 항목 | 내용 |
| --- | --- |
| 설명 | KG에서 TR 간 참조 관계 탐색 → 참조된 TR 본문 조회 |
| 입력 | TR 번호 + "이 TR이 참조하는 다른 TR 내용은?" |
| 출력 | 참조된 TR의 관련 Section 본문 |
| KG 의존 | Phase-5 필수 (referencesTR/referencedByTR) |
| 우선순위 | 중간 |
| 예시 | "38.875가 참조하는 다른 TR의 관련 연구 내용" |

### 시나리오 6: Tdoc/TS↔TR 교차 시맨틱 검색 (Vector↔Vector)

| 항목 | 내용 |
| --- | --- |
| 설명 | Phase-6 Tdoc 또는 Phase-7 TS와 Phase-9 TR 간 의미적 유사도 검색 |
| 입력 | Tdoc 본문 또는 TS Section 내용 → 관련 TR 연구 검색 |
| 출력 | 의미적으로 유사한 TR Section 본문 |
| KG 의존 | 없음 (Cross-DB 시맨틱 검색) |
| Phase-6/Phase-7 의존 | 선택 |
| 우선순위 | 낮음 |
| 예시 | "이 Tdoc 제안과 관련된 TR 연구 배경은?" |

### 시나리오 7: 시맨틱 다국어 검색 (Vector 단독)

| 항목 | 내용 |
| --- | --- |
| 설명 | 한국어 질문으로 영어 TR 본문 검색 |
| 입력 | 한국어 자연어 질문 |
| 출력 | 영어 TR Section 본문 + trSectionId |
| KG 의존 | 없음 |
| 우선순위 | 높음 |
| 예시 | "주변 IoT 에너지 하베스팅 기술" → 38.769 관련 Section |

### 1.4 시나리오 요약

| 시나리오 | 검색 방식 | KG 의존 | Phase-6/7 의존 | 우선순위 |
| --- | --- | --- | --- | --- |
| 1. 기술 키워드 | Vector 단독 | 없음 | 없음 | 높음 |
| 2. TR+키워드 | Vector + 메타데이터 필터 | 없음 | 없음 | 높음 |
| 3. 상태/릴리스+키워드 | Vector + 메타데이터 필터 | 없음 | 없음 | 높음 |
| 4. TR→TS 영향 연계 | KG→Vector | Phase-5 필수 | 없음 | 중간 |
| 5. TR 간 교차 참조 | KG→Vector | Phase-5 필수 | 없음 | 중간 |
| 6. Tdoc/TS↔TR 교차 | Vector↔Vector | 없음 | 선택 | 낮음 |
| 7. 시맨틱 다국어 | Vector 단독 | 없음 | 없음 | 높음 |

> 시나리오 1·2·3·7은 Phase-9 단독으로 동작한다.
시나리오 4·5는 Phase-5 KG가 필요하다.
시나리오 6은 Phase-6 또는 Phase-7 Qdrant가 필요하다.
>

### 1.5 포함/제외 범위

**포함 (In Scope)**

| 구분 | 포함 대상 | 비고 |
| --- | --- | --- |
| TR 본문 | Scope, Background, 기술 분석, 시뮬레이션 결과, Evaluation, Conclusions | 핵심 연구 내용 |
| Annex 본문 | 기술 상세, 시뮬레이션 데이터, 평가 결과 | Change History Annex 제외 |
| 테이블 텍스트 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |  |
| 분할 Annex 파일 | 본문에서 분리된 별도 Annex docx | 본문에 합류 |

**제외 (Out of Scope)**

| 제외 대상 | 이유 |
| --- | --- |
| Foreword | 정형화된 보일러플레이트 텍스트, 검색 가치 없음 |
| References (Section 2) | 참조 목록만 나열, 검색 노이즈 |
| Definitions/Abbreviations (Section 3) | 약어 목록, KG 메타데이터 영역 |
| Change History Annex | 변경 이력, 검색 가치 낮음 |
| Void 섹션 | 삭제된 섹션, 본문 없음 |
| 이미지 바이너리 | 임베딩 불가 |
| Draft TR (Tdoc 번호) | Tdoc 번호 TR(R1-26xxxxx)은 Phase-6 Tdoc VDB 영역 |
| Redline 버전 (rm) | cl(clean) 버전만 사용. 38.760-1에만 해당 |

### 1.6 KG 연동 패턴

### 패턴 A: Vector 단독 (시나리오 1·2·3·7)

```
사용자 질문
    │
    ▼
Qdrant (Phase-9)
    │ 시맨틱 검색 + 메타데이터 필터
    ▼
TR Section 본문 반환
```

### 패턴 B: KG→Vector (시나리오 4·5)

```
사용자 질문
    │
    ▼
Neo4j (Phase-5)
    │ TRImpact / referencesTR 탐색
    │ → trNumber 목록 획득
    ▼
Qdrant (Phase-9)
    │ trNumber 필터 + 시맨틱 검색
    ▼
TR Section 본문 반환
```

> 설계 당시 Phase-5의 referencesTR/referencedByTR는 Neo4j 미적재 상태로 기록했다(Phase-5 Appendix A.3 참조). 시나리오 5를 실행할 때 해당 관계의 실제 적재 상태를 확인한다.
>

### 패턴 C: Vector↔Vector (시나리오 6)

```
사용자 질문 (또는 Tdoc/TS Section 본문)
    │
    ├──→ Qdrant (Phase-6 또는 Phase-7)
    │        │ 시맨틱 검색
    │        ▼
    │    Tdoc/TS 청크 반환
    │
    └──→ Qdrant (Phase-9)
             │ 동일 임베딩 공간에서 유사도 검색
             ▼
         TR Section 본문 반환
```

### 1.7 Phase-7과의 핵심 차이

| 항목 | Phase-7 (TS VDB) | Phase-9 (TR VDB) |
| --- | --- | --- |
| KG 연결 키 | sectionId (Phase-3에 존재) | trNumber (Phase-5에 존재). trSectionId는 자체 생성 |
| KG Section 구조 | Phase-3에 완전한 Section 계층 존재 | **없음**. Phase-5에 TR Section 노드 미정의 |
| KG→Vector 패턴 | sectionId로 직접 매핑 | trNumber로 TR 단위 필터 후 시맨틱 검색 |
| Annex 처리 | TS 내부 Annex만 | 분할 파일 합류 + Change History 제외 |
| 교차 검색 대상 | Phase-6 Tdoc | Phase-6 Tdoc + Phase-7 TS |

> Phase-7은 Phase-3 Section 노드와 sectionId로 1:1 매핑이 가능하다. Phase-9는 Phase-5에 TR Section 노드가 없으므로, trNumber 단위로만 KG 연결하고 Section 내부는 VDB 메타데이터(trSectionId)로 관리한다. 이것이 Phase-9 저장 구조 설계의 핵심 제약이다.
>

## Step-2 데이터 소스

---

### 2.1 대상 문서

대상 TR 목록은 Appendix A [P9-V05]를 참조한다.

> **토큰 카운팅**: 본 spec의 모든 토큰 추정치는 동일한 근사 공식을 적용한다 (Phase-6·Phase-7과 동일). text는 paragraph 텍스트 + table cell 텍스트를 모두 포함한다. 공식 상세는 구현/운영 문서 참조.
>

---

### 2.2 분할 Annex 파일

3개 TR(38.857, 38.858, 38.859)은 Annex가 본문에서 분리된 별도 docx 파일로 존재한다.

| 부모 TR | Annex 파일 |
| --- | --- |
| **38.857** | 38857-h00_annex_C1_1_1-7.docx |
|  | 38857-h00_annex_C1_1_8-11.docx |
|  | 38857-h00_annex_C1_2.docx |
|  | 38857-h00_annex_C2_1.docx |
|  | 38857-h00_annex_C2_2.docx |
|  | 38857-h00_annex_C3.docx |
| **38.858** | 38858-i20_Annex_A.docx |
|  | 38858-i20_Annex_B_1_B_2.docx |
|  | 38858-i20_Annex_B_3.docx |
|  | 38858-i20_Annex_B_4.docx |
|  | 38858-i20_Annex_C_D.docx |
|  | 38858-i20_Annex_E.docx |
| **38.859** | 38859-i10_AnnexB1_B2_B3.docx |
|  | 38859-i10_AnnexB4.docx |
|  | 38859-i10_AnnexB5.docx |
|  | 38859-i10_AnnexB6.docx |

> 이 절은 분할 Annex 파일 목록을 제공한다. Appendix A [P9-V11]은 TR별 절·청크 수의 요약이다.

> **분할 Annex 처리 원칙**: 분할 Annex 파일은 부모 TR의 일부로 취급한다. trNumber는 부모 TR의 번호를 사용하고, trSectionId는 Annex Section 번호를 기반으로 생성한다 (예: `38.857-C.1.1`).
>
>
> **Change History Annex 구분**: 본문의 Change History Annex(예: `Annex D: Change history`)와 분할 파일의 기술 Annex(예: `annex_C1_1_1-7`)는 다르다. 분할 파일은 기술 내용이므로 **포함** 대상, Change History Annex는 **제외** 대상이다.
>

---

### 2.3 제외 파일

| 파일 | 제외 사유 |
| --- | --- |
| 38760-1-010_rm.docx | Redline 버전. cl(clean) 버전 사용 |
| R1-2601174_TR_update.docx | Tdoc 번호 TR(Draft). Phase-6 Tdoc VDB 영역 |
| R1-2601321_Draft_TR_38_742_*.docx | Tdoc 번호 TR(Draft). Phase-6 Tdoc VDB 영역 |

---

### 2.4 TR 문서 공통 구조

모든 TR은 3GPP 문서 템플릿을 따르며 동일한 최상위 구조를 갖는다.

| 섹션 | 청크 대상 | 비고 |
| --- | --- | --- |
| Foreword | ❌ | 보일러플레이트. 문서별 유무는 입력 원문에서 확인 |
| Introduction | ✅ | 번호 없는 Introduction 포함. TR별 고유 기술 동기·배경 |
| 1 Scope | ✅ | TR 연구 범위 |
| 2 References | ❌ | 참조 문서 목록 나열 |
| 3 Definitions, terms... | ❌ | 약어/용어 정의. KG 메타데이터 영역 |
| 4~N (본문) | ✅ | 핵심 연구 내용 |
| Annex (기술) | ✅ | Change History Annex 제외 |
| Annex: Change History | ❌ | 버전 변경 이력 |

> **Foreword 처리**: Foreword의 유무와 첫 절 위치는 문서별 Heading에서 확인한다. Appendix A [P9-V11]은 절·청크 수 요약을 제공한다.
>

---

### 2.5 섹션 분류 및 수량

### 2.5.1 전체 섹션 분류 (본문 파일 기준)

| 분류 | 수량 | 비중 |
| --- | --- | --- |
| 전체 Heading | [P9-V01] | 100% |
| Foreword | (TR별 목록 참조) |  |
| References (Section 2) | (TR별 목록 참조) |  |
| Definitions (Section 3 전체) | (TR별 목록 참조) |  |
| Change History | (TR별 목록 참조) |  |
| Void | [P9-V02] |  |
| 컨테이너 | (TR별 목록 참조) |  |
| **당시 출력 청크** | **[P9-V03]** | 고유 절 수와 구분 |

> 분할 Annex 파일의 Heading을 합산하면 전체 Heading은 [P9-V01]+Annex Heading이다.
>
>
> 청크 대상 절 수는 분할 Annex까지 합류한 파싱 통계로 확인한다. [P9-V03]은 당시 적재 청크 수를 기록한 기준이므로 원본 Heading 수나 고유 절 수와 구분한다.
>
> Definitions(Section 3) 제외는 H1 "3 Definitions..."뿐 아니라 하위 3.1~3.3도 포함한다. 하위 포함 전체 Heading을 제외한다.
>

### 2.5.2 제외 사유별 정의

| 분류 | 판별 기준 | 제외 사유 |
| --- | --- | --- |
| **Foreword** | Heading 텍스트에 "Foreword" 포함 | 보일러플레이트 |
| **References** | Section 번호 = "2" & 텍스트에 "Reference" 포함 | 참조 목록 나열 |
| **Definitions** | Section 번호 = "3" & 텍스트에 "Definition" 또는 "Abbreviation" 포함. **하위 섹션(3.1~3.3) 포함** | 약어 목록 |
| **Change History** | Heading 텍스트에 "Change history" 포함 | 버전 이력 |
| **Void** | Heading 텍스트에 "Void" 또는 "void" 포함 | 삭제된 섹션 |
| **컨테이너** | 본문 텍스트 0자 & 테이블 텍스트 0자 (위 5종 제외 후) | 구조적 섹션 |

> 판정 순서: Foreword → References → Definitions → Change History → Void → 컨테이너 (순차 제외). 앞 단계에서 제외된 섹션은 이후 판정에서 제외된다.
>

---

### 2.6 토큰 분포

### 2.6.1 TR별 토큰 규모 (본문 파일)
TR별 토큰 규모는 해당 입력의 파싱 통계로 확인한다. Appendix A [P9-V11]은 절·청크 수 요약이다.

> 38.843(AI/ML)과 38.858이 토큰의 대부분을 차지한다. 분할 Annex를 합산하면 38.858이 단일 최대이다.
>

### 2.6.2 섹션 크기 분포 (토큰 기준, 본문 파일)
당시 토큰 구간 분포는 Appendix A [P9-V09]를 참조한다.

> 당시 절 토큰 분포는 [P9-V09]를 따른다. 그 분포의 10K+ 구간 [P9-V04]개는 paragraph와 table cell text를 함께 센 추정치이며, 현행 파서는 절별 분할 뒤 실제 인코더 토큰의 HARD_MAX를 추가 적용한다.
>

> Phase-7(TS)의 10K+ 섹션 [P7-V04] 대비, Phase-9(TR)는 [P9-V04]개. TR은 TS보다 세분화된 Heading 구조를 갖는 경향이 있다.
>

### 2.6.3 극초대형 섹션 목록 (10K+ 토큰)

극초대형 절의 당시 집계는 Appendix A [P9-V10]에 있다. 이 표가 제공하는 최대 절은 38.858-B.2.1.1.1이며, 나머지 절의 전체 inventory는 별도 원문 집계와 대조한다(table cell text 포함 기준 [P9-V04]개).

> [P9-V04]개 모두 분할 전략이 필요하다. Step-3에서 정의.
>

---

### 2.7 특수 요소 처리

| 요소 | 수량 (본문) | 수량 (Annex) | 감지 방법 | Vector DB용 처리 |
| --- | --- | --- | --- | --- |
| **테이블** | 문서별 원문 집계 | 분할 파일별 원문 집계 | XML `w:tbl` 요소 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| **이미지/그림** | 다수 | 다수 | XML w:drawing 또는 w:pict 요소 | ❌ 제외 (캡션만 포함) |
| **수식 (OMML · 수식 개체)** | 있음 (TR별 상이) | 있음 | XML m:oMath, m:oMathPara 요소와 `w:object` 안 수식 개체(OLE) | ✅ 선형 표기 글로 바꿔 제자리에 포함 (§2.7.2) |
| **Change History 테이블** | (TR당 1개) | - | Change History 섹션 내 테이블 | ❌ 제외 |

### 2.7.1 테이블 처리

TR의 테이블은 시뮬레이션 결과, 평가 파라미터, 성능 비교 등 기술적으로 중요한 데이터를 포함한다.

| 처리 | 설명 |
| --- | --- |
| 셀 텍스트 추출 | 테이블의 모든 셀 텍스트를 해당 Section 청크에 포함 |
| 캡션 포함 | 테이블 직전의 캡션 텍스트를 청크에 포함 |
| 행·칸 텍스트 표현 | 칸은 파이프 기호, 행은 줄바꿈으로 잇고 세로 합침 칸의 글과 중첩 표를 텍스트로 포함 |

> Phase-7은 테이블 캡션 감지에 Style=TH 규칙을 정의했다. TR 문서에도 동일한 3GPP 템플릿 스타일이 적용되나, TR별 스타일 사용이 TS보다 불규칙할 수 있다. 구현 시 캡션 감지 규칙의 TR 적용성을 검증한다.
>

### 2.7.2 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 절 본문 · 표 칸 글의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식은 넣지 않는다. 절 제목은 수식을 빼고 읽는다(`docx_text.final_text`). 표 · 그림 캡션(TH · TF 스타일) 문단은 따로 가르지 않고 본문 문단과 같이 `chunk_text` 로 읽으므로, 캡션 안 수식도 선형 표기로 들어간다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 고르는 TR 문서 42 개(본문 파일과 분할 Annex 파일)를 모두 쟀다. 36 개 문서에 수식이 있다. 지우지 않은 수식 4,406 개(OMML 3,668 · 수식 개체 738) 가운데 3,237 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 2,588 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 1,906 개 가운데 1,501 개(78.8%)가 수식에만 나온다(38901-j30.docx 는 수식 1,695 개, 식별자 775 개 가운데 633 개). 수식의 선형 표기를 보존하면 이런 식별자가 정의 · 계산식이 든 절의 청크 텍스트에 포함되어 검색 입력으로 쓰일 수 있다. 위 수치는 문자열 보존 범위의 측정이며 검색 성능 측정과 구분한다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History 등)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일(`equations.json` · LaTeX)은 두지 않는다(§3.6). 수식 글은 청크 본문에만 든다 |

---

### 2.8 TR vs TS 문서 특성 비교

| 항목 | Phase-7 (TS) | Phase-9 (TR) |
| --- | --- | --- |
| 문서 수 | [P7-V10]개 | [P9-V05] (§2.1 참조) |
| 문서 성격 | Normative (규격) | Informative (연구) |
| 문서 구조 | 매우 정형 ([P7-V10]개 동일) | 일관된 템플릿이나 본문 구조는 TR별 상이 |
| 총 토큰 | 해당 TS 입력의 파싱 통계 | 본문·분할 Annex 입력의 파싱 통계 |
| 10K+ 섹션 | [P7-V04]개 | [P9-V04]개 (table cell 포함 기준) |
| 컨테이너 집계 | [P7-V03] (Phase-7 Appendix A) | [P9-V06]. [P9-V07]은 별도 실행의 고유 절 수 |
| 분할 Annex | 없음 | (§2.2 참조) |
| 수식 비중 | 8개 TS 에 수식 20,945 개 (Phase-7 §2.6.3) | 42개 파일 가운데 36 개에 수식 4,406 개 (§2.7.2) |
| 제외 섹션 | Foreword, References, Void, CH | Foreword, References, Definitions, CH, Void |

> Phase-7 수치를 확인하는 기준 자료: Phase-7 Appendix A 참조 ([P7-V04] 10K+ 섹션, [P7-V03] 컨테이너 등).
>

> TR은 TS와 달리 Section 3 (Definitions/Abbreviations)을 제외한다. TS의 Section 3는 용어 정의가 기술적으로 의미 있지만, TR의 Section 3는 약어 나열이 대부분이다.
>

---

### 2.9 파싱 관련 용어 정의

Step-0에서 위임한 파싱 관련 상세 용어를 여기서 정의한다.

| 용어 | 정의 | 예시 | 해당 TR |
| --- | --- | --- | --- |
| **Heading** | Word 문서에서 Section 제목에 적용된 스타일. Heading 1~6이 본문, Heading 8~9가 Annex | Heading 3 → Level 3 | 전체 |
| **컨테이너 섹션** | 본문 텍스트 없이 하위 섹션만 포함하는 구조적 섹션. 청크 생성 불필요 | "5 Example Solutions" → 5.1, 5.2... | 전체 |
| **극초대형 섹션** | 분할 임계값 이상인 섹션. 분할 전략 필요 (table cell 포함 기준 [P9-V04]건) | (Appendix A [P9-V10] 대표 섹션 참조) | (Appendix A 참조) |
| **분할 Annex 파일** | 본문에서 분리된 별도 Annex docx. 부모 TR에 합류 | 38858-i20_Annex_B_1_B_2.docx | 38.857, 38.858, 38.859 |
| **Annex 경계 감지** | Heading 8/9 스타일로 Annex 시작을 감지하는 방법 | Heading 9 "Annex A:" | 전체 |

---

### 2.10 TR별 특성 요약

| TR | 주요 특성 | 임베딩 고려사항 |
| --- | --- | --- |
| **38.760-1** | 6G Radio RAN1 aspects. cl/rm 버전 존재 | cl 버전 사용. 유일하게 Redline 버전 보유 |
| **38.765** | ISAC (Integrated Sensing and Communication). Draft | 토큰 적음. 진행 중 TR |
| **38.769** | Ambient IoT. 대형 분량 | 기술 분석·평가 상세. 38.291 TS의 연구 근거 |
| **38.802** | NR Study (초기 NR Access Technology) | 초기 NR 연구. 다른 TR이 많이 참조 |
| **38.808** | NR above 52.6 GHz | 테이블 비중 높음. 고주파 채널 접근 |
| **38.812** | NOMA for NR | 이미지 비중 높음. 수신기 알고리즘 분석 |
| **38.824** | NR URLLC physical layer enhancements | 저지연·고신뢰 L1 기술 분석 |
| **38.830** | NR coverage enhancement | 커버리지 평가 방법론, 링크 버짓 |
| **38.838** | XR Evaluation for NR | 테이블 다수. 시뮬레이션 결과 집중 |
| **38.840** | UE Power Saving in NR | 전력 절감 기법·절차 상세 |
| **38.843** | AI/ML for NR air interface. CSI/Beam/Positioning 분석 | 본문 토큰과 절별 분포는 해당 입력의 파싱 통계로 확인 |
| **38.855** | NR positioning support (Rel-16 기초) | 테이블 비중 높음, 이미지 중심 |
| **38.857** | NR positioning enhancements (분할 Annex 보유) | 본문+Annex 합산으로 대규모 |
| **38.858** | Evolution of NR Duplex Operation (SBFD, 분할 Annex 보유) | 단일 최대 규모 — Annex B 비중 높음 |
| **38.859** | Expanded and Improved NR Positioning (분할 Annex 보유) | Annex에 시뮬레이션 결과 집중 |
| **38.864** | Network energy savings for NR | 네트워크 에너지 절감 기법·평가 |
| **38.865** | Further NR RedCap UE complexity reduction | 복잡도·전력 절감 분석 |
| **38.866** | Remote interference management for NR | 대기 덕트 현상 분석 |
| **38.867** | NR Network-controlled Repeaters | 토큰 적음. 리피터 제어 기술 |
| **38.869** | LP-WUS/LP-SS. 대용량 | 저전력 wake-up 기술 |
| **38.875** | NR RedCap (Reduced Capability) | UE 복잡도 감소·커버리지 분석 |
| **38.885** | NR V2X | 사이드링크 기술 분석. 이미지 비중 높음 |
| **38.889** | NR-based Access to Unlicensed Spectrum (NR-U) | NR-U 규제·공존·성능 평가 |
| **38.900** | Channel model above 6 GHz (predecessor) | 38.901의 전신. 채널 모델 연구 |
| **38.901** | Channel model 0.5–100 GHz (living TR) | Living TR, 지속 업데이트. ISAC 채널 모델 추가 |

> Appendix A [P9-V11]은 TR별 절·청크 수 요약을 제공한다. 분할 Annex 파일 목록은 §2.2, 수식의 별도 실측은 §2.7.2를 참조한다.

## Step-3 저장 구조

---

### 3.1 청크 단위

### 3.1.1 기본 원칙

| 항목 | 내용 |
| --- | --- |
| **청크 단위** | Section 1개 = Chunk 1개 (기본) |
| **근거** | TR은 3GPP 문서 템플릿의 Heading 기반 계층 구조를 따른다. Section이 의미 단위와 일치 |
| **Phase-7과 동일** | Phase-7(TS)과 동일한 Section = Chunk 원칙. TR도 일관된 Heading 계층을 갖기 때문 |

> TR은 TS와 같이 Heading 계층의 절을 기본 청크 단위로 삼고, 절의 크기에 따른 분할은 아래 기준을 적용한다.
>

### 3.1.2 섹션 크기별 청크 전략

섹션 크기 분포는 §2.6.2 참조. 청크 전략은 다음과 같다:

| 구간 | 청크 전략 |
| --- | --- |
| 10K 미만 (추정 토큰) | 1 Section = 1 Chunk를 만든 뒤 HARD_MAX 적용 |
| **10K 이상 ([P9-V04]개)** | **분할 필수** (3.1.3 참조) |

>
>
>
> table cell text 포함 기준 극초대형 [P9-V04]개가 실제 분할 대상이다.
> [P9-V03]·[P9-V08]은 당시 출력 청크 수, [P9-V07]은 그 실행의 고유 절 수다. 현행 파서는 10K 추정치 기반 분할 뒤 모든 출력 절에 실제 인코더 토큰의 HARD_MAX를 적용한다.
>

### 3.1.3 극초대형 섹션 분할 전략

극초대형 섹션 [P9-V04]개에 대한 분할 전략:

| 분할 방식 | 설명 | 적용 조건 |
| --- | --- | --- |
| **하위 Heading 분할** | 해당 Section 내부에 하위 Heading이 있으면 그 기준으로 분할 | 하위 Heading 존재 시 (우선) |
| **문단 경계 분할** | 하위 Heading 없으면 문단 경계에서 max_chunk_size 기준 분할 | 하위 Heading 없을 시 |

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 분할 시 조각 크기 | (구현 설정 참조) | 임베딩 모델 최대 입력 길이에 따라 조정 가능 |
| 오버랩 | (구현 설정 참조) | 분할 시 문맥 유지용 |

> 극초대형 섹션 분할 시에도 원본 trSectionId는 유지한다. chunkId로 분할 조각을 구분한다.
>
>
> 예: 38.843-6.2.1 (~11,478 토큰) → ~6개 청크로 분할, 각 청크의 trSectionId는 "38.843-6.2.1"로 동일
>

---

### 3.2 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| 최소 청크 | (구현 설정 참조)  | 극초대형 절의 분할 조각 | 작은 조각은 이웃 조각에 병합 (3.9.1 참조) |
| **분할 임계값** | (구현 설정 참조)  | **Section 추정 토큰 판정** | **이 값 이상인 절의 문단 경계 분할 (3.1.3)** |
| 분할 시 조각 크기 | (구현 설정 참조)  | 분할된 청크 | 극초대형 섹션 분할 시 각 조각의 목표 크기 |
| 오버랩 | (구현 설정 참조)  | 분할된 청크 간 | 문맥 유지용 |

> **기본 원칙**: 1 Section = 1 Chunk(3.1.1)를 시작 단위로 삼고, 분할 임계값 이상인 절은 문단 경계로 나눈다. 현행 구현은 이 분기와 별도로 모든 절의 최종 청크에 실제 인코더 토큰의 HARD_MAX를 적용한다.
>
>
> **근거**: 절의 문맥을 기본 단위로 보존하고, 인코더 입력 한도는 최종 청크 분할로 맞춘다. 실제 크기 제한은 공통 청커와 컬렉션 인코더 설정을 따른다.
>
> **최소 청크 기준**: 극소형 섹션 중 제목만 있고 본문이 1~2줄인 경우 단독 임베딩 품질에 불리할 수 있다. 부모 섹션과 병합할지, 메타데이터(trSectionId, title)로 검색 가치를 유지할지는 구현 단계에서 실험 후 결정한다 (3.9.1 참조).
>

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-5 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "38.769-4.1-001" | 조회/업데이트 | - |
| **trSectionId** | String | Section 고유 ID (Phase-9 자체 생성) | "38.769-4.1" | **Section 식별** | - (KG에 TR Section 노드 없음) |
| **trNumber** | String | TR 번호 (KG 연결 키) | "38.769" | **KG 연결** | TechnicalReport.trNumber |
| **sectionNumber** | String | Section 번호 | "4.1" | 필터링/정렬 | - |
| **sectionTitle** | String | Section 제목 | "Example design targets" | 결과 표시 | - |
| **level** | Integer | Section 깊이 (Heading 레벨) | 2 | 필터링 | - |
| **parentTrSectionId** | String | 부모 Section ID | "38.769-4" | 계층 탐색 | - |
| **release** | String | TR의 Release 번호 | "Rel-19" | 필터링 | TechnicalReport.release |
| **status** | String | TR 상태 | "Completed" | 필터링 | TechnicalReport.trStatus |
| **isAnnex** | Boolean | Annex 섹션 여부 | false | 필터링 | - |
| **sourceFile** | String | 원본 파일명 | "38769-j00.docx" | 추적용 | - |
| **chunkIndex** | Integer | 청크 순서 (분할 시) | 1 | 참조용 | - |
| **totalChunks** | Integer | 해당 Section의 총 청크 수 | 1 | 분할 여부 판별 | - |
| **text** | String | 청크 본문 텍스트 (임베딩 대상) | "<section text generated locally>" | **시맨틱 검색** | - |
| **tokenCount** | Integer | 최종 청크의 인코더 토큰 수. 10K 분기·분포 통계는 len(text)//4 근사 | 312 | 통계/필터링 | - |

> **chunkId 생성 규칙**: `{trSectionId}-{chunkIndex:03d}`
>
> - 분할 없는 경우: `38.769-4.1-001`
> - 분할된 경우: `38.843-6.2.1-001`, `38.843-6.2.1-002`, ..., `38.843-6.2.1-006`

> **trSectionId 생성 규칙**: `{trNumber}-{sectionNumber}`
>
> - 본문 섹션: `38.769-4.2.1` (sectionNumber = Heading 텍스트의 번호 부분)
> - Annex 섹션: `38.857-C.1.1` (sectionNumber = Annex 문자 + 하위 번호)
> - Introduction (번호 없음): `38.769-Introduction` (sectionNumber = "Introduction")
> - Foreword가 없는 TR(38.869, 38.901)은 해당 없음

### 3.3.1 Phase-7 메타데이터와의 비교

| 항목 | Phase-7 (TS) | Phase-9 (TR) | 비고 |
| --- | --- | --- | --- |
| KG 연결 키 | sectionId | trNumber | Phase-7은 Section 단위, Phase-9는 TR 단위 |
| Section 식별 | sectionId (KG에 존재) | trSectionId (자체 생성) | Phase-5에 TR Section 노드 없음 |
| 문서 식별 | specNumber | trNumber |  |
| 계층 정보 | parentSectionId | parentTrSectionId | 기능 동일, KG 대응 여부만 다름 |
| 필터링 확장 | specNumber, level | trNumber, level, release, status, isAnnex | TR 특성에 맞는 필터 추가 |
| 분할 관리 | chunkIndex + totalChunks | chunkIndex + totalChunks | 동일 |
| 원본 추적 | 불필요 (TS당 1파일) | sourceFile | 분할 Annex 파일 추적 필요 |

> **핵심 차이**: Phase-7은 `sectionId`로 KG의 Section 노드에 직접 연결된다. Phase-9는 KG에 TR Section 노드가 없으므로, `trNumber`로 TechnicalReport 노드에 연결하고, Section 내부 탐색은 Qdrant 메타데이터(trSectionId, parentTrSectionId, level)로 수행한다.
>

---

### 3.4 KG 연결 키

| Vector DB | 연결 키 | Neo4j (KG) |
| --- | --- | --- |
| 청크 메타데이터 | **trNumber** | TechnicalReport 노드 |

```
[Vector DB 청크 — Qdrant]                    [Neo4j KG — Phase-5]

trNumber: "38.769"           ──────→   (TechnicalReport {trNumber: "38.769"})
trSectionId: "38.769-4.1"                         │
sectionNumber: "4.1"                              ├── :impactsSpec → (Spec) via TRImpact
sectionTitle: "Example design targets"              ├── :impactsSection → (Section) via TRImpact
level: 2                                          ├── :referencesTR → (TechnicalReport ×N)
parentTrSectionId: "38.769-4"                     ├── :referencedByTR → (TechnicalReport ×M)
release: "Rel-19"                                 └── :targetRelease → (Release)
status: "Completed"
isAnnex: false
```

> **Phase-7과의 구조적 차이**:
>
> - Phase-7: `sectionId` 하나로 KG Section 노드에 직접 연결 → 계층 구조, 참조 관계, Table/Figure 모두 접근 가능
> - Phase-9: `trNumber`로 KG TechnicalReport 노드에 연결 → TR 메타데이터, TR→TS 영향, TR 간 참조 접근 가능. **Section 내부 계층은 Qdrant 자체 메타데이터로 탐색**

---

### 3.5 저장 예시

### 3.5.1 일반 Section (분할 없음)

38.769 Section 4.1의 구조 예시다. 제목과 약 475 토큰이라는 수는 설명용이다.

```json
{
  "chunkId": "38.769-4.1-001",
  "trSectionId": "38.769-4.1",
  "trNumber": "38.769",
  "sectionNumber": "4.1",
  "sectionTitle": "Example design targets",
  "level": 2,
  "parentTrSectionId": "38.769-4",
  "release": "Rel-19",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38769-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>",
  "tokenCount": 475
}
```

### 3.5.2 극초대형 Section (분할)

38.843 Section 6.2.1의 분할 메타데이터 구조 예시다. 아래 제목과 `chunkIndex`·`totalChunks`·`tokenCount`는 예시값이며, Appendix A [P9-V10]은 별도 측정의 최대 절 요약이다.

```json
{
  "chunkId": "38.843-6.2.1-003",
  "trSectionId": "38.843-6.2.1",
  "trNumber": "38.843",
  "sectionNumber": "6.2.1",
  "sectionTitle": "Example evaluation method",
  "level": 3,
  "parentTrSectionId": "38.843-6.2",
  "release": "Rel-18",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38843-j00.docx",
  "chunkIndex": 3,
  "totalChunks": 6,
  "text": "...",
  "tokenCount": 475
}
```

### 3.5.3 분할 Annex Section

38.858 Annex B.1 (분할 파일 38858-i20_Annex_B_1_B_2.docx에서):

```json
{
  "chunkId": "38.858-B.1-001",
  "trSectionId": "38.858-B.1",
  "trNumber": "38.858",
  "sectionNumber": "B.1",
  "sectionTitle": "Example annex results",
  "level": 2,
  "parentTrSectionId": "38.858-B",
  "release": "Rel-18",
  "status": "Completed",
  "isAnnex": true,
  "sourceFile": "38858-i20_Annex_B_1_B_2.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "...",
  "tokenCount": 475
}
```

### 3.5.4 Introduction Section (번호 없음)

38.769 Introduction의 메타데이터 구조 예시:

```json
{
  "chunkId": "38.769-Introduction-001",
  "trSectionId": "38.769-Introduction",
  "trNumber": "38.769",
  "sectionNumber": "Introduction",
  "sectionTitle": "Introduction",
  "level": 1,
  "parentTrSectionId": null,
  "release": "Rel-19",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38769-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>",
  "tokenCount": 475
}
```

---

### 3.6 파싱 결과 저장 구조

**저장 구조**: TR 번호별 디렉토리에 청크 JSON 을 저장한다. 적재기는 이 파일만 읽는다.

| 파일 | 내용 |
| --- | --- |
| `chunks.json` | Section별 청크 텍스트 + 메타데이터 |

표 · 그림 · 수식을 따로 뽑는 렌더링용 파일(Figure · Table 미디어, 수식 목록)은 두지 않는다. 표 글 · 캡션 · 수식 글은 청크 본문에 들어간다.

> Phase-7은 TS 번호 계층, Phase-9는 TR 번호 계층. 둘 다 WG별 디렉토리 구분 패턴을 유지.
>
>
> 분할 Annex 파일의 절도 부모 TR 의 절과 함께 청크로 만들어 부모 TR 의 `chunks.json` 에 넣는다. 예: `38858-i20_Annex B.1_B.2.docx` 의 절은 38.858 의 `chunks.json` 에 든다.
>

---

### 3.7 청크 수 추정

| 구분 | 섹션 수 | 분할 불필요 | 극초대형 (분할) | 추정 총 청크 수 |
| --- | --- | --- | --- | --- |
| 본문 청크 대상 | 파싱 통계의 고유 절 수 | 분할 임계값·HARD_MAX 이내 절 | 실제 분할 대상 절 | 절별 분할 후 합계 |
| 분할 Annex 청크 대상 | 별도 산출 | 대부분 | 0 (예상) | ~별도 산출 |

> 극초대형 [P9-V04]개 섹션 (대표: 38.843-6.2.1 ~11.5K, 38.858-7.3.1.1.2.1 ~10.8K)의 분할 시 조각 크기 기준으로 청크가 추가된다. 전체 추가 청크 수는 구현 시 확정.
>
>
> Phase-7 청크 수는 해당 Appendix A [P7-V05], Phase-9의 TR별 절·청크 수 요약은 이 문서 [P9-V11]을 참조한다.
>

---

### 3.8 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | (구현 설정 참조) | Phase-6 TDoc 컬렉션, Phase-7 TS Section 컬렉션과 별도 (컬렉션명은 Phase-11 [P11-V04]) |
| 벡터 차원 | 임베딩 모델에 따라 결정 | 구현 단계 |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | 구현 시 확정 | Phase-7 [P7-V05]보다 큰 규모 예상 |
| 페이로드 인덱스 (Keyword) | trNumber, sectionNumber, parentTrSectionId, trSectionId, release, status, sourceFile | 문자열 필터링용 |
| 페이로드 인덱스 (Integer) | level | 정수 범위 필터링용 |
| 페이로드 인덱스 (Bool) | isAnnex | 불리언 필터링용 |

> Phase-7 대비 페이로드 인덱스에 `release`, `status`, `isAnnex`가 추가된다. 이는 Step-1 시나리오 3(Status/Release 필터)과 분할 Annex 필터링을 지원하기 위함이다.
>

---

### 3.9 설계 결정 노트

### 3.9.1 Section = Chunk 고정 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 1 Section = 1 Chunk를 기본 원칙으로 고정 |
| **근거** | TR의 Heading 구조가 TS와 유사하게 일관되어 Section이 의미 단위와 일치 |
| **trade-off** | 극소형 섹션 (최소 청크 미만)의 임베딩 품질에 불리할 수 있음. 분포 — Appendix A [P9-V09] |
| **대안** | 극소형 섹션을 부모 섹션에 병합하는 방식 → 구현 단계에서 실험 후 결정 |

### 3.9.2 trSectionId 자체 생성 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | KG에 TR Section 노드가 없으므로 `trSectionId`를 Phase-9에서 자체 생성 |
| **근거** | Phase-5 온톨로지에 TR Section 클래스가 정의되지 않음. Phase-9 Scope 밖에서 Phase-5를 확장하는 것보다, Qdrant 메타데이터로 Section 구조를 자립적으로 관리하는 것이 적절 |
| **trade-off** | KG의 Section 노드를 활용한 계층 탐색(Phase-7 시나리오 3)이 불가. 대신 Qdrant 메타데이터(parentTrSectionId, level) 필터로 유사 기능 제공 |
| **향후 확장** | Phase-5에 TR Section 노드를 추가하면, trSectionId를 KG 연결 키로 전환 가능 |

### 3.9.3 release·status 메타데이터 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 각 청크에 release, status 메타데이터를 포함 |
| **근거** | Step-1 시나리오 3에서 Status/Release 기반 필터링이 필요. KG 없이도 Qdrant 단독으로 이 필터를 수행하려면 청크 메타데이터에 포함되어야 함 |
| **저장 특성** | 같은 TR의 release·status를 청크에 반복 저장해 Qdrant의 메타데이터 필터로 직접 조회 |
| **데이터 소스** | Phase-5에서 생성한 `tr_metadata.json`의 `targetRelease`·`trStatus`를 청크의 `release`·`status`로 매핑 |

### 3.9.4 Qdrant 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | TR을 하나의 컬렉션에 저장 |
| **근거** | 총 청크 수가 단일 컬렉션 운영에 무리 없는 규모. TR별 분리는 관리 복잡도만 증가 |
| **갱신 범위** | TR 메타데이터 필터와 청크 ID로 갱신 대상을 구분하고, 전체 교체는 적재기의 세대 교체 절차를 사용 |
| **대안** | TR별 컬렉션 분리 → 규모가 커지면 검토 |

### 3.9.5 sourceFile 필드 추가 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 각 청크에 sourceFile(원본 파일명) 메타데이터를 포함 |
| **근거** | 분할 Annex 파일의 출처를 추적하기 위함. 분할 Annex 보유 TR (§2.2 참조)에서 본문 + 다수 Annex 파일에서 청크가 생성되므로, 어떤 파일에서 온 청크인지 식별 필요 |
| **Phase-7 차이** | Phase-7은 TS당 1파일이므로 sourceFile 불필요. Phase-9는 분할 Annex 때문에 필요 |

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1에서 정의한 7개 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |
| 범위 | TR 전체 (PoC 분리 불필요) |

---

### 4.2 성공 기준 정의

| 지표 | 설명 | 기준 | 비고 |
| --- | --- | --- | --- |
| **Precision@5** | 상위 5개 청크 중 관련 Section 비율 |  | TR은 연구 보고서로 TS보다 내용이 넓어 정밀도가 다소 낮을 수 있음 |
| **Recall@10** | 상위 10개 내 기대 Section 포함 여부 |  |  |
| **메타데이터 정확성** | 반환된 청크의 trSectionId, trNumber, release, status 등이 정확한가 | 100% | 필수 |
| **KG 연결 정확성** | trNumber로 Neo4j TechnicalReport 노드와 연결 가능한가 | 100% | 필수 |

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드로 TR 본문 검색 (Vector 단독)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "beam management AI/ML" | 38.843-5.2 하위 | Recall@10 |
| 1-2 | "energy harvesting for ambient IoT" | 38.769-5 하위 (Device architectures) | Recall@10 |
| 1-3 | "positioning accuracy evaluation" | 38.857-8 하위 또는 38.855-6 하위 | Recall@10 |
| 1-4 | "sidelink resource allocation" | 38.885-6 하위 | Recall@10 |
| 1-5 | "channel model path loss" | 38.901-7.4 하위 | Recall@10 |
| 1-6 | "low power wake-up signal" | 38.869-5 하위 또는 38.869-6 하위 | Recall@10 |

### 시나리오 2: TR 번호 + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "CSI feedback" | trNumber=38.843 | 38.843-5.1 하위 | Recall@5 |
| 2-2 | "coverage evaluation" | trNumber=38.864 | 38.864-5 하위 또는 38.864-6 하위 | Recall@5 |
| 2-3 | "coexistence" | trNumber=38.769 | 38.769-6.6 하위 | Recall@5 |
| 2-4 | "UE complexity reduction" | trNumber=38.875 | 38.875-7 하위 | Recall@5 |

### 시나리오 3: Status/Release + 키워드 조합 검색 (Vector + 메타 필터)

> release·status 값은 Phase-5 KG의 TechnicalReport 노드에서 가져온 값을 기준으로 한다. 아래 테스트의 구체적 release 값은 Phase-5 데이터 확정 후 조정될 수 있다.
>

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 3-1 | "MIMO" | release=(38.808의 release) | 해당 release TR의 Section만 반환, 38.808이 상위 | 필터 정확성 |
| 3-2 | "positioning" | release=(38.857의 release) | 해당 release TR의 Section만 반환, 38.857이 상위 | 필터 정확성 |
| 3-3 | "channel model" | status=Completed | Completed TR만 반환 | 필터 정확성 |

### 시나리오 4: TR→TS 영향 기반 검색 (KG → Vector)

> 의존성: Phase-5 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | KG에서 38.769 → TRImpact → impactsSpec(38.291) 조회 → 38.769의 관련 TR Section 본문 검색 | 38.769 본문 중 38.291 관련 내용 반환 | 관련성 확인 |
| 4-2 | KG에서 38.843 → TRImpact → impactsSection 조회 → 해당 TR Section 본문 검색 | 38.843 본문 중 TS 영향 관련 내용 반환 | 관련성 확인 |

### 시나리오 5: TR 간 참조 기반 검색 (KG → Vector)

> 의존성: Phase-5 Neo4j 인스턴스 연동 완료 후 테스트 가능
>
>
> 참고: Phase-5 Appendix A.3의 referencesTR/referencedByTR 데이터는 미적재 상태일 수 있음
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 5-1 | KG에서 38.802 → referencedByTR 조회 → 참조하는 TR들의 본문 검색 | 참조 TR의 관련 Section 본문 반환 | 관련성 확인 |
| 5-2 | KG에서 38.843 → referencesTR 조회 → 참조 대상 TR의 본문 반환 | 참조 대상 TR 본문 반환 | 관련성 확인 |

### 시나리오 6: Tdoc/TS ↔ TR 교차 시맨틱 검색 (Cross-DB)

> 의존성: Phase-6 Qdrant + Phase-7 Qdrant + 동일 임베딩 모델 사용 필요
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 6-1 | Tdoc 본문 임베딩 → Phase-9 Qdrant 검색 | 관련 TR Section 반환 | Recall@10 |
| 6-2 | TR Section 본문 임베딩 → Phase-7 Qdrant 검색 | 관련 TS Section 반환 | Recall@10 |
| 6-3 | TS Section 본문 임베딩 → Phase-9 Qdrant 검색 | 관련 TR Section 반환 | Recall@10 |

### 시나리오 7: 시맨틱 검색 (유사 의미)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 7-1 | "빔 관리" (한국어) | 38.843-5.2 하위 (beam management) | Recall@10 |
| 7-2 | "전력 소모 절감" (한국어) | 38.869 또는 38.875 관련 Section | Recall@10 |
| 7-3 | "how to improve positioning accuracy in indoor environments" | 38.857 또는 38.855 관련 Section | Recall@10 |
| 7-4 | "evaluation of sidelink performance for V2X" | 38.885-6 하위 | Recall@10 |

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | trNumber="38.843" | "evaluation" | 38.843 Section만 반환 | 100% 필터 정확성 |
| F-2 | release="Rel-17" | "positioning" | Rel-17 TR Section만 반환 | 100% 필터 정확성 |
| F-3 | isAnnex=true | "simulation" | Annex Section만 반환 | 100% 필터 정확성 |
| F-4 | level=1 | "conclusions" | Level 1 Section만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 Section 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | TR 번호 자체 "38.843" | 관련 Section 반환 여부 | 검색 동작 확인 |
| E-4 | 긴 자연어 쿼리 "What are the evaluation results for AI/ML-based CSI feedback enhancement compared to traditional codebook approaches?" | 38.843-6.2 하위 반환 | Recall@10 |
| E-5 | 극초대형 섹션 분할 청크 검색 "evaluation methodology KPIs" | 38.843-6.2.1 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-6 | 분할 Annex 검색 "simulation results Annex B" | 38.858 또는 38.859 Annex Section 반환 | isAnnex=true 확인 |

---

### 4.6 KG 연결 무결성 테스트

Vector DB에 저장된 모든 청크의 trNumber가 Phase-5 Neo4j에 존재하는지 전수 검증:

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| K-1 | 모든 청크의 trNumber → Neo4j TechnicalReport 노드 존재 | 100% 매핑 | 100% |
| K-2 | 모든 청크의 release → 해당 TR의 실제 release와 일치 | 100% 일치 | 100% |
| K-3 | 모든 청크의 status → 해당 TR의 실제 trStatus와 일치 | 100% 일치 | 100% |
| K-4 | Neo4j의 TR → 각각 Vector DB에 청크 존재 (역방향) | 100% 커버리지 | 100% |

> K-4 설명: Phase-5 KG에 있는 TR 모두 Vector DB에 최소 1개 청크가 존재하는지 확인.
>

---

### 4.7 검증 프로세스

```
[Phase 1] 기본 시맨틱 검색 (KG 불필요)
  - 시나리오 1, 2, 3, 7 테스트
  - 메타데이터 필터링 테스트 (F-1~F-4)
  - 엣지 케이스 테스트 (E-1~E-6)
         │
         ▼
[Phase 2] KG 연결 무결성 (Phase-5 Neo4j 필요)
  - K-1~K-4 전수 검증
         │
         ▼
[Phase 3] KG 연동 검색 (Phase-5 Neo4j 필요)
  - 시나리오 4, 5 테스트
         │
         ▼
[Phase 4] Cross-DB 검색 (Phase-6 + Phase-7 Qdrant 필요)
  - 시나리오 6 테스트
         │
         ▼
[Phase 5] LLM 답변 품질 (4.9 참조)
         │
         ▼
[Phase 6] 결과 평가 및 리포트 작성 (4.8 참조)
```

> Phase 1은 Phase-9 단독으로 실행 가능. Phase 2~3은 Phase-5 필요. Phase 4는 Phase-6 + Phase-7 필요.
>
>
> Phase-7과의 차이: Phase-7은 시나리오 3(Section 계층+본문)이 KG 의존이었으나, Phase-9의 시나리오 3(Status/Release 필터)은 Qdrant 메타데이터만으로 동작하므로 Phase 1에 포함된다.
>

---

### 4.8 검증 리포트 형식

```
=== Phase-9 TR Vector DB 검증 결과 ===

[요약]
- 총 테스트 케이스: §4.10 목록 참조 (시나리오 1~7 + F + E + K + LLM)
- 통과: X개 (X%)
- 실패: X개 (X%)

[지표별 결과]

| 지표             | 목표   | 실제   | 상태 |
|-----------------|--------|--------|------|
| Precision@5     |        | ?%     | ?    |
| Recall@10       |        | ?%     | ?    |
| 메타데이터 정확성  | 100%   | ?%     | ?    |
| KG 연결 정확성    | 100%   | ?%     | ?    |
| 필터 정확성       | 100%   | ?%     | ?    |

[시나리오별 결과]
시나리오별 테스트 수는 §4.10 목록 참조.

| 시나리오                  | 통과 | 실패 | 통과율 |
|--------------------------|------|------|--------|
| 1. 기술 키워드            | ?    | ?    | ?%     |
| 2. TR+키워드 조합         | ?    | ?    | ?%     |
| 3. Status/Release+키워드  | ?    | ?    | ?%     |
| 4. TR→TS 영향             | ?    | ?    | ?%     |
| 5. TR 간 참조             | ?    | ?    | ?%     |
| 6. Tdoc/TS↔TR 교차        | ?    | ?    | ?%     |
| 7. 시맨틱 검색            | ?    | ?    | ?%     |
| F. 메타데이터 필터         | ?    | ?    | ?%     |
| E. 엣지 케이스            | ?    | ?    | ?%     |
| K. KG 연결 무결성         | ?    | ?    | ?%     |

[실패 케이스 상세]
(실패한 케이스에 대한 원인 분석)

[개선 제안]
(청킹 전략, 임베딩 모델, 메타데이터 등 개선 사항)
```

---

### 4.9 LLM 자연어 답변 검증

### 4.9.1 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | 검색 결과 기반 LLM 자연어 답변의 품질 검증 |
| 대상 | Step-1 검색 시나리오에 대응하는 자연어 질문 |

### 4.9.2 페르소나 정의

| 페르소나 | 역할 | 주요 질문 유형 |
| --- | --- | --- |
| **HW/SW 엔지니어** | 연구 결과 기반 기술 상세 확인 | "Ambient IoT 디바이스의 에너지 하베스팅 방식은?" |
| **표준화 엔지니어** | TR 연구 결과와 TS 반영 간 관련성 확인 | "38.843의 AI/ML 연구 결과 중 TS에 반영된 부분은?" |
| **전략/기획** | 기술 영역별 연구 동향 파악 | "Rel-18 positioning 관련 연구 결론은?" |
| **IP/특허** | 기술 기여 증거 확보, 연구 배경 원문 확인 | "LP-WUS 수신기 성능 평가 결과는?" |

### 4.9.3 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| **정확성** | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| **완전성** | 주요 내용 누락 없음 | 필수 |
| **출처 명시** | trSectionId 정확히 인용 | 필수 |
| **가독성** | 답변 구조화 및 명확성 | 권장 |
| **환각 없음** | TR 본문에 없는 내용을 생성하지 않음 | 필수 |

### 4.9.4 테스트 케이스

| ID | 페르소나 | 시나리오 | 질문 | 기대 Source Section | 판본에서 확인할 항목 |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "Ambient IoT Device 1의 수신기 아키텍처는?" | 38.769-5.1 하위 | 선택한 판본에서 전력 예산과 에너지 하베스팅 방식 설명을 확인한다. |
| LLM-002 | HW/SW | 1 | "AI/ML CSI feedback enhancement 평가 방법론은?" | 38.843-6.2 하위 | 선택한 판본에서 평가 가정과 KPI를 확인한다. |
| LLM-003 | IP/특허 | 1 | "NR positioning integrity 방법은?" | 38.857-9.4 하위 | 선택한 판본에서 위치 정확성 무결성의 오류 유형을 확인한다. |
| LLM-004 | 전략/기획 | 3 | "Rel-17 완료된 TR 중 positioning 관련 결론을 요약해줘" | 38.857-11 또는 38.855-8 | 선택한 판본에서 Rel-17 위치 결정 결론을 확인한다. |
| LLM-005 | HW/SW | 7 | "전력 소모 절감 방법을 설명해줘" (한국어) | 38.869 또는 38.875 관련 Section | 선택한 판본에서 LP-WUS 및 RedCap UE 관련 주장을 확인한다. |

### 4.9.5 성공 기준

| 지표 | 기준 | 비고 |
| --- | --- | --- |
| 정확성 | ≥ 80% 테스트 케이스에서 Ground Truth 핵심 내용 포함 |  |
| 출처 명시율 | 100% | 모든 답변에 trSectionId 인용 |
| 완전성 | ≥ 80% 테스트 케이스에서 주요 내용 누락 없음 |  |
| 환각률 | 0% | TR 본문에 없는 내용 생성 불가 |

### 4.9.6 검증 프로세스

```
[1] 페르소나 기반 자연어 질문 입력
         │
         ▼
[2] Vector 검색 (Top-K 청크 반환)
         │
         ▼
[3] KG 메타데이터 보강 (필요 시)
    - TR 메타데이터 (release, status, scope)
    - TRImpact 관계 (영향 받는 TS)
    - referencesTR 관계 (참조 TR)
         │
         ▼
[4] LLM 답변 생성
         │
         ▼
[5] Ground Truth 대비 평가
    - 정확성, 완전성, 출처 명시, 환각 여부
         │
         ▼
[6] 검증 리포트 작성
```

---

### 4.10 테스트 케이스 카테고리 요약

각 카테고리의 상세 테스트 목록은 §4.3 ~ §4.9 참조.

| 카테고리 | KG 의존 | Phase-6/7 의존 | 검증 Phase |
| --- | --- | --- | --- |
| 시나리오 1: 기술 키워드 | 없음 | 없음 | 1 |
| 시나리오 2: TR+키워드 조합 | 없음 | 없음 | 1 |
| 시나리오 3: Status/Release+키워드 | 없음 | 없음 | 1 |
| 시나리오 4: TR→TS 영향 | Phase-5 | 없음 | 3 |
| 시나리오 5: TR 간 참조 | Phase-5 | 없음 | 3 |
| 시나리오 6: Tdoc/TS↔TR 교차 | 없음 | Phase-6+7 | 4 |
| 시나리오 7: 시맨틱 검색 | 없음 | 없음 | 1 |
| F. 메타데이터 필터 | 없음 | 없음 | 1 |
| E. 엣지 케이스 | 없음 | 없음 | 1 |
| K. KG 연결 무결성 | Phase-5 | 없음 | 2 |
| LLM 답변 품질 | 선택 | 없음 | 5 |

> Phase 1 (Phase-9 단독): 시나리오 1·2·3·7 + F + E — 가장 먼저 실행 가능. Phase-7 대비 시나리오 3이 KG 불필요
>
>
> Phase 2 (Phase-5 필요): K (KG 연결 무결성)
>
> Phase 3 (Phase-5 필요): 시나리오 4·5
>
> Phase 4 (Phase-6+7 필요): 시나리오 6
>
> Phase 5 (LLM 답변): LLM 답변 품질
>
> Phase 6 (리포트): 검증 결과 종합
>

---

### 4.11 설계 결정 노트

### 4.11.1 Phase 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 검증을 6개 Phase로 분리하여 의존성에 따라 단계적 실행 |
| **근거** | Phase-9 단독으로 27개 테스트(Phase 1)를 먼저 실행할 수 있음. KG/Cross-DB 연동 완료를 기다리지 않아도 핵심 기능 검증 가능 |
| **Phase-7 차이** | Phase-7의 시나리오 3(Section 계층)은 KG 의존이었으나, Phase-9의 시나리오 3(Status/Release 필터)은 Qdrant 메타데이터만으로 동작하므로 Phase 1에 포함 |

### 4.11.2 KG 연결 무결성 검증 범위 축소

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-7의 K-3(parentSectionId → KG 존재) 테스트를 Phase-9에서는 제외 |
| **근거** | Phase-9의 parentTrSectionId는 KG에 대응 노드가 없음 (Phase-5에 TR Section 노드 미존재). 대신 K-2, K-3에서 release, status의 KG 일치 여부를 검증 |
| **보완** | parentTrSectionId의 정합성은 파싱 단계에서 내부 검증 (부모-자식 관계의 논리적 일관성) |

### 4.11.3 시나리오 6 Cross-DB 테스트 확장

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-7의 시나리오 5(Tdoc↔TS, 2개)에서 Phase-9는 3개로 확장 (Tdoc↔TR, TS↔TR, TR→TS) |
| **근거** | Phase-9는 Phase-6(Tdoc)과 Phase-7(TS) 양쪽 모두와 교차 검색이 가능. 3방향 테스트 필요 |

## Appendix A: 기준 수치 (Phase-9)

> 이 표에서 명세의 기준 수치를 관리한다.
수치 변경 시 이 테이블만 수정한다.
Spec과 구현이 다를 경우, 이 테이블의 값이 Spec 기준이다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P9-V01 | 본문 Heading 수 | 2,829 | §2.5. 25개 본문 docx Heading 합계. 파싱 검증 기준 |
| P9-V02 | Void 섹션 수 | 4 | §2.5. 본문 파일 기준. 제외 검증 체크포인트 |
| P9-V03 | 청크 대상 섹션 수 (본문) | 2,967 | 파싱 결과. Qdrant 적재 2,967 (재측정, Phase-11 후속 incremental. 직전 측정치 2,634) |
| P9-V04 | 극초대형 섹션 수 (10K+) | 18 | §3.1. table cell text 포함 기준. 분할 대상. (정정: 이전 17은 remeasure 전 값. remeasure에서 18 — P9-V09 분포 10K+=18 / P9-V10 inventory 18개) |
| P9-V05 | TR 수 (본문 파싱 대상) | 26 | 38.742, 38.760-1, 38.765, 38.769, 38.802, 38.808, 38.812, 38.824, 38.830, 38.838, 38.840, 38.843, 38.855, 38.857, 38.858, 38.859, 38.864, 38.865, 38.866, 38.867, 38.869, 38.875, 38.885, 38.889, 38.900, 38.901 |
| P9-V06 | 컨테이너 섹션 수 | 566 | chunk 대상에서 제외. parse_summary 합산 |
| P9-V07 | 처리 대상 본문 section | 2,422 | (재측정, Qdrant facet distinct trSectionId). [P9-V03]=2,967 = 본문 sections 2,422 + 분할 chunks 545 (HARD_MAX 분할, top 38.858-B.2.1.1.1=77 split). 직전 2,428 (P9-V03=2,634 시점). isAnnex=true 801 / false 2,166 |
| P9-V08 | 총 chunks (본문) | 2,967 | (재측정, Qdrant points_count). [P9-V07] 2,422 sections + 분할 chunks 545 (HARD_MAX 분할). 직전 2,681 |
| P9-V09 | Section 토큰 구간 분포 | 7개 구간 | (실측, [P9-V07] 2,428 기준): 0~100=441 (18.2%), 100~500=979 (40.3%), 500~1K=437 (18.0%), 1K~2K=278 (11.4%), 2K~5K=218 (9.0%), 5K~10K=57 (2.3%), 10K+=18 (0.7%). 컨테이너 [P9-V06]=566 별도 |
| P9-V10 | 극초대형 (10K+) Section inventory | 18개 | (실측, table cell 포함). 가장 큰 섹션: 38.858-B.2.1.1.1 154,425 토큰. 38.858·38.859·38.769에 다수 분포. |
| P9-V11 | TR별 sections/chunks | 26 TR | 가장 큰 TR: 38.858 (296 sections / 387 chunks), 38.838 (228/232), 38.857 (200/207), 38.769 (180/247), 38.859 (160/219). 가장 작은: 38.765 (17/17), 38.760-1 (20/20), 38.867 (20/20). 전체는 비교 문서 §3.3 참조 |
