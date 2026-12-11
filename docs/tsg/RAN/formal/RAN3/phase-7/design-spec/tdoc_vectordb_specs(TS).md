> 이전 점검 스냅샷: 아래 설계와 Appendix A의 고정 수치는 구현·산출물의 별도 시점과 일부 다르다. 당시 대조한 파서는 어림 10K 미만에도 실제 인코더 상한 분할을 적용한다. 디스크 최신판 3,686청크, Qdrant 최신판 3,662·과거 release 4,011포인트 사이에 ID·본문 차이가 있다. Phase-3 release-aware 절 ID와의 직접 일치는 0개다. 로컬 공간의 저장 CQ 결과는 3/5 PASS이며 실제 답변 생성 검증이 아니다. [현행 실행 안내](../README.md), [검증 출처](../step3_validation.md)를 참조한다. 설계 기준·ID 계약·baseline과 각 시점의 관측값을 구분해 읽는다.

# phase-7: TS Vector DB 구축

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-3 | TS Section 구조, Table/Figure 메타데이터, 참조 관계 | Section **본문 텍스트** 검색 불가 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | **TS 규격** 원문 검색 불가 |
| **Phase-7** | **TS Section 본문 시맨틱 검색** | - |

> Phase-3(TS 온톨로지)는 Section의 ID, 제목, 계층 구조, 참조 관계 등 **구조 정보**만 저장한다. Section의 실제 본문 텍스트(절차, 파라미터, ASN.1 주변 설명 등)는 저장하지 않는다.
>

> Phase-7은 이 본문 텍스트를 Vector DB에 저장하여 시맨틱 검색을 가능하게 한다.
>

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 → 본 Phase 추가로 가능 |
| --- | --- |
| Section 제목/번호로 탐색 (Phase-3) | Section **본문 내용**으로 시맨틱 검색 (Phase-7 단독) |
| TS 간 참조 관계 탐색 (Phase-3) | 참조 대상 Section의 **실제 내용** 조회 (Phase-3+7 조합) |
| Section ID로 본문 위치 특정 (Phase-3) | 기술 키워드 → 관련 Section **자동 탐색** (Phase-7 단독) |
| - | 인터페이스 절차 설명 본문에서 **인터페이스 절차** 검색 (Phase-7 단독) |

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
                          ├──────────────┬───────────────┐
                          ▼               ▼               ▼
┌────────────────┐ ┌────────────────┐ ┌────────────────┐
│   Neo4j        │ │   Qdrant       │ │   Qdrant       │
│  (Phase-1~5)   │ │  (Phase-6)     │ │  (Phase-7)      │
│                │ │                │ │                │
│ Tdoc 메타 (1)  │ │ Tdoc 원문      │ │ TS 원문        │
│ Resolution (2) │ │ 시맨틱 검색    │ │ 시맨틱 검색     │
│ TS 구조 (3)    │ │                │ │                │
│ CR 확장 (4)    │ │ 연결 키:        │ │ 연결 키:       │
│ TR (5)         │ │ tdocNumber     │ │ sectionId      │
└────────────────┘ └────────────────┘ └────────────────┘
         │                  :                  │
         │                  :  교차 시맨틱 검색   │
         │                  :  (선택)           │
         └──── sectionId로 연결 ───────────────┘
```

### 0.4 전제 조건

> 본 Vector DB는 Phase-1~5 Knowledge Graph의 확장이다.
>
> - Phase-3 Section 구조와 연결 (**sectionId** 키)
> - Phase-3 TSTable/TSFigure 메타데이터 활용
> - Graph DB의 계층 탐색 기능과 연계 (부모/자식 Section, 참조 관계)
> - Graph DB 데이터 없이도 기본 시맨틱 검색은 동작

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-3 TS 온톨로지 | 설계 시 필수 | sectionId 체계, Section 계층/참조 관계 설계 |
| Phase-3 Neo4j 인스턴스 | 런타임 선택 | Hybrid 검색 시 계층 탐색, 참조 관계 조회. 없어도 기본 시맨틱 검색은 동작 |
| Phase-1 Tdoc 메타데이터 | 선택 | CR → TS Section 연결 검색 |
| Phase-2 Resolution | 선택 | Resolution → CR → TS Section 연결 검색 |
| Phase-4~5 | 없음 | 직접 의존성 없음 |
| Phase-6 Tdoc Vector DB | 선택 | Tdoc ↔ TS 교차 시맨틱 검색 |

### 0.6 Phase-6과의 관계

Phase-7은 Phase-6과 동일한 기술 스택(Qdrant)을 사용하지만, 대상 문서의 성격이 근본적으로 다르다.
| 항목 | Phase-6 (Tdoc Vector DB) | Phase-7 (TS Vector DB) |
| --- | --- | --- |
| 대상 문서 | Tdoc docx | TS docx |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 계층 구조 (Heading 1~5 + Heading 8 Annex, Heading 6/7 방어 매핑) |
| KG 연결 키 | tdocNumber | sectionId |
| 청크 단위 | 섹션 또는 문서 전체 | Section 단위 (고정) |
| 메타데이터 | 회의, 회사, 릴리스, 문서유형 | TS번호, 섹션번호, 레벨, 제목 |
| VDB 대상 규모 | 원본 Phase-6 V-ID 참조 | 원본 Phase-3 V-ID 참조 ([P7-V01]) |
| PoC 범위 | Phase-6 Spec 참조 | 없음 (전체가 PoC 규모) |
| Qdrant 컬렉션 | WG TDoc VDB | WG TS Section VDB |
| **RAN3 고유** | ASN.1 PL 스타일 (Section 미생성) | **ASN.1 정의 섹션 수 [P7-V10]** (38.423 대시-Heading 기준) |

> Phase-7은 PoC 범위를 별도로 설정하지 않는다. 전체 TS가 한 번에 처리 가능한 규모이다.
>

### 0.7 RAN3 Phase-7 데이터 특성

| 항목 | RAN3 Phase-7 |
| --- | --- |
| TS 수 | Phase-3 대상 TS 전체 (§2.1 참조) |
| 총 섹션 | [P7-V01] |
| Heading 깊이 | 1~5 (실측) + Heading 8 Annex. Heading 6/7 방어 매핑 (RAN3 실측 0건) |
| ASN.1 | [P7-V10] (PL 스타일, 대시-Heading 기준) |
| 수식 (OMML · 수식 개체) | 24개 TS 가운데 4개에 22 개 (§2.6.4) |
| 문서 성격 | 인터페이스 프로토콜 (NGAP/XnAP/F1AP/E1AP) |
| Qdrant 컬렉션 | WG TS Section VDB |

---

### 1. 용어 정의

Phase-7에서 사용하는 용어는 두 가지로 나뉜다.

### 기존 용어 (Phase-3 온톨로지에서 정의됨)

| 용어 | 정의 | Phase-3 참조 |
| --- | --- | --- |
| **TS** | Technical Specification. 3GPP 공식 규격 문서 | Spec 클래스 |
| **Section** | TS 내부 계층 구조 단위. 3GPP 공식 문서 표기는 "Clause"이나 본 프로젝트 내부 클래스·속성·설명 전반은 **Section**으로 통일한다(예: `sectionId`, `sectionNumber`). 레거시 속성 `clausesAffected`만 예외적으로 유지 (Phase-1 계승). CR 원문 텍스트의 "clause X.X.X" 표기는 **원문 패턴**으로 참조할 뿐 용어 혼용 의도 아님 | Section 클래스 |
| **sectionId** | Section의 고유 식별자. `{specNumber}-{sectionNumber}` 형식 | Section.sectionId |
| **TSTable** | TS 내 테이블 | TSTable 클래스 |
| **TSFigure** | TS 내 그림 | TSFigure 클래스 |
| **Void 섹션** | 삭제되었지만 번호가 유지된 섹션. 본문 없음 | Section.isVoid |

### Phase-7 신규 용어

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각 | Section 1개 = Chunk 1개 (기본) |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 |  |
| 시맨틱 검색 | 의미 기반 유사도 검색 | "핸드오버 절차" → handover procedure |
| Hybrid 검색 | KG + Vector 조합 검색. 본 Spec에서는 dense+sparse 조합이 아닌, Neo4j 그래프 탐색과 Qdrant 시맨틱 검색의 조합을 의미 | KG에서 Section 계층 탐색 → Vector에서 본문 조회 |
| **ASN.1 정의 섹션** | 38.413/423/473에서 ASN.1 IE 정의. RAN3에서는 PL 스타일이므로 Section 미생성 | RAN3 해당 없음 (Phase-3 §4.1 참조) |

> 파싱 관련 상세 용어(TH/TF 스타일, 컨테이너 섹션, 초대형 섹션 등)는 Step-2(데이터 소스)에서 정의한다.
>

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| 기존 자산 | Neo4j (TS 구조 — Phase-3), Qdrant (Tdoc 원문 — Phase-6) |
| 신규 구축 | Qdrant (TS Section 본문) |
| 데이터 소스 | RAN3 프로토콜 계층 TS docx (§2.1 표 참조) |
| 대상 범위 | RAN3 TS 전체 (PoC 분리 불필요) |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 0 | 배경 | 왜 필요한가? | 문제 정의, 아키텍처, 의존성 |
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
| 성능 최적화 (latency, throughput) | 구현 이후 |
| TS 멀티버전 관리 | 복잡도 증가, 향후 확장 |
| ASN.1 본문 자체의 시맨틱 검색 | 임베딩 품질 극히 저하. ASN.1 정의명은 Phase-3 Graph DB에서 탐색 |
| RAN3 외 TS (36.xxx 등) | Scope 한정 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| **대상 범위** | **RAN3 TS 전체** |
| 대상 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **HW/SW 엔지니어** | TS 본문에서 프로토콜 절차/동작 상세 찾기 | "XnAP Handover Preparation 절차에서 target NG-RAN node에 전달되는 IE는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 관련성 확인 | "이 Section에 관련된 Tdoc 제안은?" |
| **전략/기획** | 특정 기술 영역의 규격 정의 현황 파악 | "Xn 핸드오버 관련 규격 전체 보여줘" |
| **IP/특허** | 특허 클레임에 대응하는 TS 조항 찾기 | "F1AP UE Context Setup IE 정의 위치는?" |

---

### 1.3 검색 시나리오

### 시나리오 1: 기술 키워드로 TS 본문 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 기술 키워드로 관련 TS Section 본문을 검색 |
| **사용자** | 모든 사용자 |
| **검색 방식** | Vector 단독 |
| **KG 의존** | 없음 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "NGAP UE Context Release" | 38.413-8.3.3 하위 Section 반환 |
| "NGAP Initial UE Message" | 38.413-8.6 하위 Section 반환 |
| "NG-U PDU Session User Plane" | 38.415 하위 Section 반환 |
| "F1AP UE Context Setup" | 38.473-8.3 하위 Section 반환 |
| "Xn Handover Preparation" | 38.423-8.2.1 하위 Section 반환 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "handover" | specNumber=38.423 | 38.423-8.2.1 (Handover Preparation) 하위 반환 |
| "PDU Session Resource Setup" | specNumber=38.413 | 38.413-8.2.1 하위 반환 |
| "positioning protocol" | specNumber=38.455 | 38.455 (NRPPa) 관련 Section 반환 |
| "QoS flow" | specNumber=38.413 | 38.413 QoS Flow 관련 Section 반환 |

### 시나리오 3: Section 계층 탐색 + 본문 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | Graph DB의 Section 계층 구조로 탐색 후, 해당 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 전략/기획 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — hasSubSection, parentSection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.423 Section 5.3의 하위 섹션 중 connection 관련 내용" | KG에서 5.3 하위 Section 목록 → Vector에서 해당 본문 반환 |
| "38.413 Section 5의 구조와 각 하위 섹션 내용 요약" | KG에서 계층 구조 조회 → Vector에서 각 Section 본문 반환 → LLM 요약 |

### 시나리오 4: TS 간 참조 기반 연관 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Section이 참조하는/참조되는 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — referencesSection, referencedBySection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.423-8.2.1.2가 참조하는 38.413 Section들의 내용" | KG에서 참조 관계 조회 → Vector에서 참조 대상 Section 본문 반환 |
| "38.401-4.2.2를 참조하는 모든 Section 내용 요약" | KG에서 역참조 조회 → Vector에서 본문 반환 → LLM 요약 |

### 시나리오 5: Tdoc ↔ TS 교차 시맨틱 검색 (Cross-DB)

| 항목 | 내용 |
| --- | --- |
| **설명** | Tdoc 제안 내용과 유사한 TS Section 검색, 또는 그 반대 |
| **사용자** | 표준화 엔지니어, IP/특허 |
| **검색 방식** | Vector ↔ Vector (Phase-6 ↔ Phase-7) |
| **KG 의존** | 없음 (임베딩 유사도 기반). 단, Phase-6 Qdrant 필요 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Tdoc의 제안 내용이 반영된 TS Section은?" | Tdoc 본문 임베딩 → Phase-7 Qdrant에서 유사 Section 검색 |
| "38.423-8.2.1 (Handover Preparation) 관련 Tdoc 제안들" | TS Section 본문 임베딩 → Phase-6 Qdrant에서 유사 Tdoc 검색 |

> 시나리오 5 전제: Phase-6과 Phase-7이 동일한 임베딩 모델을 사용하여 벡터 공간이 호환되어야 한다.
>

### 시나리오 6: CR → TS 변경 Section 내용 조회

| 항목 | 내용 |
| --- | --- |
| **설명** | CR이 수정한 Section의 실제 본문 내용 조회 |
| **사용자** | 표준화 엔지니어, IP/특허 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-1 CR.modifies → Spec, Phase-3 Spec → Section) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 CR이 수정한 Section의 현재 내용은?" | KG: CR → Spec → clausesAffected 파싱 → Section 특정 → Vector에서 본문 반환 |
| "38.423을 수정한 최근 CR들이 변경한 Section 내용" | KG: Spec ← CR 목록 → Section → Vector에서 본문 반환 |

> 시나리오 6 제약:
> - clausesAffected 있는 CR만 Section 레벨 연결 가능
> - 나머지는 Spec 레벨까지만 연결 (CR → Spec, Section 특정 불가)
>

### 시나리오 7: 시맨틱 검색 (유사 의미)

| 항목 | 내용 |
| --- | --- |
| **설명** | 정확한 용어가 아닌 유사한 의미/다국어로 검색 |
| **사용자** | 모든 사용자 |
| **검색 방식** | Vector 단독 |
| **KG 의존** | 없음 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "핸드오버 절차" (한국어) | 38.423 Handover Preparation 관련 Section 반환 |
| "측위 프로토콜" (한국어) | 38.455 (NRPPa) 관련 Section 반환 |
| "how target gNB receives handover request" | 38.423-8.2.1 (Handover Preparation) 관련 Section 반환 |
| "bearer setup during handover" | 38.423 Handover Request, PDU Session 설정 관련 Section 반환 |

> 시맨틱 검색 품질은 임베딩 모델의 다국어/기술 용어 커버리지에 의존한다. 모델 선택은 구현 단계에서 결정.
>

---

### 1.4 시나리오 요약

| 시나리오 | 검색 방식 | KG 의존 | Phase-6 의존 | 우선순위 |
| --- | --- | --- | --- | --- |
| 1. 기술 키워드 | Vector 단독 | 없음 | 없음 | 높음 |
| 2. TS + 키워드 조합 | Vector + 메타 필터 | 없음 | 없음 | 높음 |
| 3. Section 계층 + 본문 | KG → Vector | Phase-3 필수 | 없음 | 높음 |
| 4. TS 간 참조 연관 | KG → Vector | Phase-3 필수 | 없음 | 중간 |
| 5. Tdoc ↔ TS 교차 | Vector ↔ Vector | 없음 | Phase-6 필수 | 낮음 |
| 6. CR → TS 변경 내용 | KG → Vector | Phase-1+3 필수 | 없음 | 중간 |
| 7. 시맨틱 검색 | Vector 단독 | 없음 | 없음 | 높음 |

---

### 1.5 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 | 비고 |
| --- | --- | --- |
| Section 본문 텍스트 | 절차, 파라미터, 동작 설명 등 | 핵심 검색 대상 |
| 테이블 내 텍스트 | 테이블 셀의 텍스트 내용 | 해당 Section의 청크에 포함 |
| Table/Figure 캡션 | "Table 5.1.3.2-1: ...", "Figure 4.3.1-1: ..." | 해당 Section의 청크에 포함 |
| 수식 | 수식 글(선형 표기)과 수식 설명 문맥 | 문단의 제자리에 포함 (§2.6.4) |
| Annex 콘텐츠 | 본문 내용이 있는 Annex Section | Heading 8 = level 1 (Annex 제목) |

### 제외 (Out of Scope)

| 항목 | 이유 | 수량/비고 |
| --- | --- | --- |
| **ASN.1 정의 섹션** | PL 스타일 코드 본문 — 임베딩 품질 극히 저하. 정의명은 Phase-3에서 탐색 | [P7-V10] (38.423 대상) |
| 이미지/그림 바이너리 | 텍스트 추출 불가 | 캡션은 포함 |
| Foreword | 모든 TS 동일 보일러플레이트 | TS당 1개 |
| Change History 테이블 | 버전 이력 (검색 노이즈) | TS당 1개 테이블 |
| References 섹션 (Section 2) | TS 참조 목록 나열 (검색 노이즈) | 본문 내 참조 텍스트는 포함 |
| Void 섹션 | 본문 없음 | [P7-V02]. 제목만 Phase-3 Graph DB에 존재 |

> **RAN3 고유 제외 카테고리**: ASN.1 정의 섹션(대시-Heading)은 RAN1에 없는 새로운 제외 대상이다. 실측 수치는 [P7-V10] 참조.
>

---

### 1.6 KG 연동 패턴

| 패턴 | 설명 | 예시 | 시나리오 |
| --- | --- | --- | --- |
| **Vector 단독** | KG 없이 시맨틱 검색만으로 동작 | "handover request" 검색 → 관련 Section 반환 | 1, 2, 7 |
| **Vector → KG** | 시맨틱 검색 후 KG에서 구조 정보 보강 | Section 검색 → 계층 경로(breadcrumb), 관련 Table/Figure 조회 | 1, 2, 7 (결과 보강) |
| **KG → Vector** | KG에서 Section 특정 후 본문 조회 | Section 5.3 하위 구조 → 각 Section 본문 | 3, 4, 6 |
| **Vector ↔ Vector** | Phase-6 Qdrant ↔ Phase-7 Qdrant 교차 검색 | Tdoc 제안 → 유사 TS Section | 5 |

---

### 1.7 Phase-6 검색 시나리오와의 관계

| Phase-6 시나리오 | Phase-7 대응 | 비고 |
| --- | --- | --- |
| 기술 키워드 → Tdoc | 시나리오 1: 기술 키워드 → TS Section | 동일 키워드로 두 DB 모두 검색 가능 |
| 회사 + 기술 → Tdoc | 직접 대응 없음 | TS에는 회사 정보 없음 |
| Resolution → Tdoc 원문 | 시나리오 6: CR → TS Section 본문 | Resolution → CR → TS Section으로 경로 확장 |
| Spec 조항 기반 → Tdoc | 시나리오 3: Spec 조항의 실제 본문 조회 | Phase-6은 "언급한 Tdoc", Phase-7은 "조항 본문 자체" |
| 시맨틱 검색 → Tdoc | 시나리오 7: 시맨틱 검색 → TS Section | 동일 방식 |

---

### 1.8 설계 결정 노트

### 1.8.1 ASN.1 정의 섹션 제외 결정

| 항목 | 내용 |
| --- | --- |
| **결정 (이전, 폐기)** | ASN.1 정의 섹션(대시 접두사 `–` Heading, [P7-V10])을 청크 대상에서 제외 |
| **🟢 결정 (현재)** | ASN.1 IE 본문을 별도 ASN.1 IE 컬렉션에 적재. main 컬렉션은 헤딩/메타만 보존. 대상 spec 및 IE 수는 운영 적재 결과 참조. |
| **근거** | ASN.1 본문(PL 스타일)은 프로그래밍 언어 코드로, 자연어 임베딩 품질이 극히 낮음. PL 문단이 검색 노이즈가 됨 |
| **trade-off** | ASN.1 정의명으로 검색 시 직접 hit 불가. Phase-3 KG에서 정의명 기반 탐색으로 대체 |
| **대안** | ASN.1 정의명 + 주석(텍스트 설명)만 추출하여 별도 청크 → 구현 실험 후 결정 |

### 1.8.2 시나리오 5 (Cross-DB) 우선순위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 우선순위 "낮음"으로 설정 |
| **근거** | Phase-6과 동일 임베딩 모델 사용이 전제. Phase-6 구현 완료 후에야 검증 가능 |
| **대안** | Phase-7 완료 후 Phase-6+7 통합 시나리오로 별도 검증 |

### 1.8.3 시나리오 1과 7의 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 기술 키워드 검색(1)과 시맨틱 검색(7)을 별도 시나리오로 분리 |
| **근거** | 시나리오 1은 영문 기술 용어로 정확 매칭 + 의미 매칭. 시나리오 7은 다국어, 비표준 표현, 자연어 문장 등 임베딩 모델 역량에 더 의존 |
| **trade-off** | 기술적으로 동일 Vector 검색이지만, 테스트 관점에서 성공 기준이 다름 |

### 1.8.4 컨테이너 섹션 제외 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 자체 본문이 없는 컨테이너 섹션은 청크 생성 대상에서 제외 |
| **근거** | 제목만 있고 본문이 없으므로 임베딩 품질이 매우 낮음. 구조 정보는 Phase-3 Graph DB에 존재 |
| **trade-off** | 컨테이너 섹션 제목으로 검색 시 직접 hit 불가. 하위 섹션이 대신 반환됨 |
| **상세 분석** | Step-2에서 컨테이너 섹션 수량 및 판별 기준 정의 |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN3 프로토콜 계층 TS (아래 목록 참조) |
| 문서 형식 | docx (3GPP 공식 템플릿) |
| 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

| TS 번호 | 제목 | 파일 | 인터페이스 |
| --- | --- | --- | --- |
| 38.401 | NG-RAN; Architecture description | 38401-j00.docx | Architecture |
| 38.410 | NG-RAN; NG general aspects and principles | 38410-j20.docx | NG |
| 38.411~38.414 | NG layer 1~data transport | 384xx-j00.docx | NG |
| 38.413 | NG Application Protocol (NGAP) | 38413-j00.docx | NG (ASN.1) |
| 38.415 | PDU Session User Plane protocol | 38415-j10.docx | NG UP |
| 38.420 | Xn general aspects and principles | 38420-j00.docx | Xn |
| 38.421~38.424 | Xn layer 1~data transport | 384xx-j00.docx | Xn |
| 38.423 | Xn Application Protocol (XnAP) | 38423-j00.docx | Xn (ASN.1) |
| 38.425 | Xn user plane protocol | 38425-j00.docx | Xn UP |
| 38.455 | NRPPa (NR Positioning Protocol A) | 38455-j00.docx | LMF↔NG-RAN (Positioning) |
| 38.460~38.463 | E1 general aspects~E1AP | 384xx-j00.docx | E1 |
| 38.470 | F1 general aspects and principles | 38470-j00.docx | F1 |
| 38.471~38.474 | F1 layer 1~data transport | 384xx-j00.docx | F1 |
| 38.473 | F1 Application Protocol (F1AP) | 38473-j00.docx | F1 (ASN.1) |
| 38.475 | F1 interface user plane protocol | 38.475-030 cl.docx | F1 UP |

> **입력 경로**: TS DOCX 입력 디렉토리 (Spec번호별 하위 폴더)
>
>
> **토큰 카운팅**: `len(text) // 4` 근사치 사용 (Phase-6과 동일 방식). text는 paragraph 텍스트 + table cell 텍스트를 모두 포함한다.
>

---

### 2.2 TS 문서 공통 구조

모든 TS는 3GPP 문서 템플릿을 따르며 동일한 최상위 구조를 갖는다.

| 섹션 | 설명 | 청크 대상 |
| --- | --- | --- |
| Foreword | 3GPP 보일러플레이트 (모든 TS 동일) | ❌ 검색 노이즈 |
| 1 Scope | TS 적용 범위 | ✅ |
| 2 References | 참조 TS 목록 나열 | ❌ 검색 노이즈 |
| 3 Definitions, terms... | 용어, 약어 정의 | ✅ |
| 4~N (본문) | 기술 규격 본문 | ✅ 핵심 대상 |
| Annex | 부록 (Change History 제외) | ✅ 내용 있는 경우만 |
| Annex: Change History | 버전 변경 이력 테이블 | ❌ 검색 노이즈 |

### 2.2.1 Heading 스타일 → Level 매핑

RAN3 TS는 Phase-3 Spec §3.1과 동일한 매핑을 재사용한다(§3.1의 Heading Style → Level 매핑 표 참조).

| Heading 스타일 | Level | 설명 | 비고 |
| --- | --- | --- | --- |
| Heading 1 | 1 | 최상위 본문 섹션 | 전체 TS |
| Heading 2 | 2 | 하위 섹션 | 전체 TS |
| Heading 3 | 3 | 하위 섹션 | 전체 TS |
| Heading 4 | 4 | 하위 섹션 | 가장 많은 비중 |
| Heading 5 | 5 | 하위 섹션 | 일부 TS |
| Heading 6 | 6 | (방어 매핑) | RAN3 TS 실측 0건. 다른 WG 혼입 대비 Parser 유지 |
| Heading 7 | 7 | (방어 매핑) | RAN3 TS 실측 0건. 다른 WG 혼입 대비 Parser 유지 |
| **Heading 8** | **1 (Annex)** | **Annex 제목** | 전체 TS. Level 1로 매핑 |

> 기준: 본 표는 Phase-3 Spec §3.1 Heading Style → Level 매핑과 동일. 레벨 분포는 파서 Section의 level을 집계한다. [P7-V06]은 분포가 아닌 분할 임계값이다.
> RAN3 TS 실측: level 1~5만 사용. Heading 6/7 엔트리는 Phase-3 ts-parser의 방어적 보존과 일치.
>

---

### 2.3 섹션 분류 및 수량

### 2.3.1 전체 섹션 분류

| TS | 전체 | Foreword | References | Change History | Void | ASN.1 | 컨테이너 | **청크 대상** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 38.460 | 54 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.401 | 604 | 1 | 1 | 1 | 5 | 0 | [측정] | [측정] |
| 38.410 | 91 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.411 | 546 | 1 | 1 | 1 | 1 | 0 | [측정] | [측정] |
| 38.473 | 127 | 1 | 1 | 1 | 7 | 0 | [측정] | [측정] |
| 38.455 | 74 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.413 | 327 | 1 | 1 | 1 | 7 | 0 | [측정] | [측정] |
| 38.415 | 104 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.420 | 136 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.423 | 1,049 | 1 | 1 | 1 | 21 | **0** | [측정] | [측정] |
| 38.470 | 67 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.471 | 62 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
| 38.472 | 147 | 1 | 1 | 1 | 1 | 0 | [측정] | [측정] |
| 38.475 | 46 | 1 | 1 | 1 | 0 | 0 | [측정] | [측정] |
> "전체"는 DOCX 내 모든 Heading(Foreword 포함) 섹션 수 [P7-V01].
>
> 파서는 Foreword + References + Change History를 파싱 시점에서 사전 제외한다.
> 이후 Void [P7-V02] + ASN.1 [P7-V10] + 컨테이너 [P7-V03]개를 추가 제외한다.
>
> 청크 대상: **[P7-V05]개 청크** (초대형 섹션 [P7-V04] 분할분 포함)
>

### 2.3.2 제외 사유별 정의

아래 표는 설계 당시 분류를 보존한다. 현행 `detect_void_sections`는 제목이 Void 표기이거나 비어 있지 않은 본문 문단이 모두 Void 표기인 경우를 고른다. 본문 어딘가에 `void`라는 글자가 있다는 이유만으로 절 전체를 제외하지 않는다.

| 분류 | 판별 기준 | 제외 사유 |
| --- | --- | --- |
| **Foreword** | Heading 텍스트에 "Foreword" 포함 | 모든 TS 동일 보일러플레이트 |
| **References** | Section 번호 = "2" & 텍스트에 "Reference" 포함 | TS 참조 목록 나열 (검색 노이즈) |
| **Void** | Heading 텍스트 또는 본문 텍스트에 "void" 포함 (대소문자 무관, contains 매칭) | 삭제된 섹션, 본문 없음 |
| **Change History** | Heading 텍스트에 "Change history" 포함 | 버전 이력 테이블 |
| **ASN.1 정의** | Heading 텍스트가 대시(`–` 또는 `-`)로 시작하는 섹션. 38.423 대상 | PL 스타일 코드 본문. 임베딩 부적합 |
| **컨테이너** | 본문 텍스트 0자 & 테이블 텍스트 0자 (위 5종 제외 후) | 하위 섹션만 있는 구조적 섹션 |

> 판정 순서: Foreword → References → Void → Change History → ASN.1 → 컨테이너 (순차 제외). 앞 단계에서 제외된 섹션은 이후 판정에서 제외된다.
>

> **RAN1과의 차이**: ASN.1 판정 단계가 추가됨. 이는 38.423 대상이며, 제외 섹션 수는 [P7-V10] 참조.
>

---

### 2.4 토큰 분포

### 2.4.1 TS별 토큰 규모

TS별 토큰 규모와 비중 분포는 Appendix A 참조. 38.423(XnAP)과 38.413(NGAP)이 전체 토큰의 과반을 차지하며 두 TS 모두 IE/PDU Definition 섹션이 큰 비중을 가진다. 38.401(Architecture)과 38.473(F1AP)이 그 다음으로 큰 비중을 가진다. RAN3는 ASN.1 정의 섹션이 별도 대시-Heading으로 노출되지 않으므로([P7-V10]=0), 본 토큰 비중은 IE/PDU Definition 섹션을 포함한 전체 본문 기준이다.

### 2.4.2 섹션 크기 분포 (토큰 기준)

섹션은 짧은 정의부터 초대형 섹션까지 길이가 분포한다. 극소형은 단독 임베딩 품질이 낮고, [P7-V04] 초대형 섹션은 분할 대상. RAN3 TS는 프로토콜 절차별 세분화가 잘 되어 있어 초대형 섹션이 적은 편 ([P7-V04]). 구간별 분포 실측은 Appendix A 참조.

### 2.4.3 초대형 섹션 목록 (10,000+ 토큰)

초대형 섹션은 IE Definitions(9.4.5/9.3.5)와 PDU Definitions(9.4.4/9.3.4) 섹션에 집중된다. 인터페이스 프로토콜 TS(38.413/423/473/455)는 메시지 IE 정의가 거대한 단일 섹션으로 묶여 있다. 38.473(F1AP) 비중이 가장 높고, 38.423(XnAP)·38.413(NGAP)·38.455(NRPPa) 순. 구체 sectionId·토큰·TS별 분포는 Appendix A 참조 ([P7-V04]).

---

### 2.5 파싱 관련 용어 정의
| 용어 | 정의 | 예시 | 해당 TS |
| --- | --- | --- | --- |
| **Heading** | Word 문서에서 Section 제목에 적용된 스타일. RAN3 TS 실측은 Heading 1~5가 본문, Heading 8이 Annex (Heading 6/7은 Parser 방어 매핑, 실측 0건) | Heading 4 → Level 4 | 전체 |
| **TH/TF 스타일** | Table/Figure 캡션에 적용된 전용 스타일. Table 캡션은 Style=TH, Figure 캡션은 Style=TF | Table: Style=TH, Figure: Style=TF | 전체 |
| **PL 스타일** | ASN.1 코드 문단에 적용된 전용 스타일 (38.423) | `PL` → ASN.1 code paragraph | 38.423 |
| **알파벳 접미사 섹션** | 기존 번호 체계 사이에 삽입된 섹션. 소문자(a, b) 접미사 사용 | 9.3.1.50a 등 | 38.413/423/473 등 |
| **컨테이너 섹션** | 본문 텍스트 없이 하위 섹션만 포함하는 구조적 섹션. 청크 생성 불필요 | "8 Elementary procedures" → 8.1, 8.2... | 전체 |
| **초대형 섹션** | 10,000 토큰 이상인 섹션. 분할 전략 필요 | 38.473-9.4.5 IE Definitions (대표 초대형, 토큰 — Appendix A) | 38.413/423/473/455 (P7-V04 분포 참조) |
| **ASN.1 정의 섹션** | 대시(`–`) 접두사 Heading. PL 스타일 본문을 가짐. 38.423/413/473 ASN.1 부속물 후보 | `– XnAP-PDU` 형태 (RAN3 실측 P7-V10=0) | RAN3 38.4xx 해당 없음 |

---

### 2.6 특수 요소 처리

| 요소 | 수량 (전체) | 감지 방법 | Vector DB용 처리 |
| --- | --- | --- | --- |
| **테이블** | (분포는 Appendix A) | XML `w:tbl` 요소 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| **테이블 캡션** | (분포는 Appendix A) | Style=TH이고 "Table" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **Figure 캡션** | (TF 스타일, 분포는 Appendix A) | Style=TF이고 "Figure" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **이미지/그림 바이너리** | [측정] (w:drawing, w:pict) | XML w:drawing 또는 w:pict 요소 | ❌ 제외 (캡션만 포함) |
| **수식 (OMML · 수식 개체)** | 22 개, 4개 TS (§2.6.4) | XML m:oMath, m:oMathPara 요소와 `w:object` 안 ProgID 가 `Equation.*` 인 OLE 개체 | 선형 표기 글로 바꿔 제자리에 포함 (§2.6.4) |
| **ASN.1 (PL 스타일)** | 38.423 Style=PL 문단 | Style=PL | ❌ 전체 제외 (정의 섹션 단위로 제외) |
| **Change History 테이블** | TS당 1개 | Change History 섹션 내 테이블 | ❌ 제외 |

### 2.6.1 테이블 캡션 감지 규칙

| 규칙 | 설명 |
| --- | --- |
| 1차 | 테이블 직전 문단이 Style=TH이고 "Table"로 시작하면 캡션 |
| 2차 | 1차 실패 시, 직전 문단이 Normal이라도 "Table X.X.X-N:" 패턴이면 캡션 |
| 판별 불가 | 위 두 규칙 모두 실패 → 캡션 없는 테이블로 분류 |

### 2.6.2 Figure 캡션 감지 규칙

| 규칙 | 설명 |
| --- | --- |
| 1차 | Style=TF이고 "Figure"로 시작하면 캡션 |
| 본문 참조 구분 | Normal 스타일의 "Figure X shows..."는 본문 텍스트 (캡션 아님) |

### 2.6.3 ASN.1 정의 섹션 감지 규칙

| 규칙 | 설명 |
| --- | --- |
| 판별 기준 | Heading 텍스트가 대시(`–` U+2013 또는 `-` U+002D)로 시작 |
| 적용 범위 | 38.423 전용. 다른 TS에는 대시 접두사 Heading 없음 |
| 제외 범위 | 해당 Heading + 하위 모든 PL/Normal 문단 (Section 전체) |
| 수량 | [P7-V10] 참조 |

> ASN.1 정의 섹션은 Section 단위로 제외한다. Heading 텍스트에서 대시를 감지하면 해당 Section 전체(본문 포함)를 건너뛴다.
>
> **실측 0건인데 규칙이 상세한 이유**: RAN3 38.4xx는 ASN.1을 PL 스타일 코드 문단으로만 기록하여 대시-Heading을 쓰지 않는다([P7-V10]=0). 그러나 RAN1/2/4/5의 일부 TS(특히 36.413 등 LTE 규격)는 대시-Heading 스타일을 사용할 수 있어, Parser가 다른 WG 문서 혼입을 감지해도 안전하게 제외하도록 **방어적 규칙**을 명시해 둔다. Spec §1.8.1 "ASN.1 정의 섹션 제외 결정"은 RAN1 설계 근거를 그대로 따른다.
>

### 2.6.4 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 38.473 12 · 38.455 5 · 38.423 4 · 38.401 1. 나머지 20개 TS 는 0 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 텍스트로 변환해 절 본문·표 셀·캡션의 해당 위치에 포함한다. 절 제목은 `docx_text.final_text`로 인식하고, 검색 본문·표·캡션은 문서 스타일을 반영하는 `ts_search_renderer`로 읽는다. 삭제 표시가 있는 수식의 처리도 해당 읽기 경로를 따른다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 24개 TS 문서를 모두 쟀다. 4 개 문서에 수식이 있다. 지우지 않은 수식 22 개(OMML 15 · 수식 개체 7) 가운데 19 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 7 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 12 개 가운데 3 개(25.0%)가 수식에만 나온다(38473-j00.docx 는 수식 12 개, 식별자 7 개 가운데 1 개(`RBstart`)). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다(§3.6). 수식 글은 청크 본문에만 든다 |

---

### 2.7 TS별 특성 요약

| TS | 주요 특성 | 임베딩 고려사항 |
| --- | --- | --- |
| **38.460** | E1 general aspects and principles | 토큰 매우 적음 (소규모) |
| **38.401** | NG-RAN Architecture description. Figure 다수 | Figure 캡션 추출이 중요. 아키텍처/기능 분배 설명 |
| **38.410** | NG general aspects and principles | NG 인터페이스 일반 원칙. 절차 설명 중심 |
| **38.411** | NG layer 1 (NG transport) | 짧은 트랜스포트 계층 명세 |
| **38.473** | F1AP, F1 Application Protocol | 절차 + IE/PDU 정의. 초대형 섹션 5건 (IE/PDU/Constants) |
| **38.455** | NRPPa (NR Positioning Protocol A) | 측위 프로토콜. IE 정의 섹션이 큼 |
| **38.413** | NGAP (NG Application Protocol). 초대형 섹션 2건 (IE/PDU) | 절차 + IE/PDU 정의. AMF↔NG-RAN node 메시지 |
| **38.415** | NG-U PDU Session User Plane protocol | GTP-U 확장 헤더, PDU Session 표시자 등 |
| **38.420** | Xn general aspects and principles | gNB↔gNB 인터페이스 일반 원칙 |
| **38.423** | **XnAP, Xn Application Protocol. 최대 TS** | IE/PDU Definition + 절차. 초대형 섹션 4건 |
| **38.470** | F1 general aspects and principles | gNB-CU↔gNB-DU F1 인터페이스 일반 원칙 |
| **38.471** | F1 layer 1 (F1 transport) | F1 물리계층 트랜스포트 |
| **38.472** | F1 signalling transport | F1 신호 트랜스포트 (SCTP 기반) |
| **38.475** | F1 interface user plane protocol | F1-U GTP-U/사용자평면 프레임 포맷 |

---

## Step-3 저장 구조

---

### 3.1 청크 단위

### 3.1.1 기본 원칙

| 항목 | 내용 |
| --- | --- |
| **청크 단위** | Section 1개 = Chunk 1개 (기본) |
| **근거** | TS는 엄격한 Heading 기반 계층 구조. Section이 의미 단위와 일치 |
| **Phase-6와의 차이** | Phase-6(Tdoc)은 문서 유형/길이에 따라 청크 전략이 다양. Phase-7(TS)은 Section 단위로 고정 |

### 3.1.2 섹션 크기별 청크 전략

| 구간 | 청크 전략 |
| --- | --- |
| 10,000 미만 (전체의 대부분) | 1 Section = 1 Chunk |
| **10,000 이상 ([P7-V04])** | **분할 필수** (3.1.3 참조) |

### 3.1.3 초대형 섹션 분할 전략

[P7-V06] 초과 초대형 섹션([P7-V04])에 대한 분할 전략:

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 분할 시 조각 크기 | [P7-V07] | 임베딩 모델 최대 입력 길이에 따라 조정 가능 |
| 오버랩 | [P7-V08] | 분할 시 문맥 유지용. 구현 실험에 따라 조정 가능 |

> 초대형 섹션 분할 시에도 원본 sectionId는 유지한다. chunkId로 분할 조각을 구분한다.
>

---

### 3.2 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| 최소 청크 | [P7-V09] | 모든 청크 | 미만 시 병합 검토 대상 (3.9.1 참조) |
| **분할 임계값** | **[P7-V06]** | **Section 단위 판정** | **이 값 초과 Section만 분할 대상. 구현 실험에 따라 조정 가능** |
| 분할 시 조각 크기 | [P7-V07] | 분할된 청크 | 초대형 섹션 분할 시 각 조각의 목표 크기 |
| 오버랩 | [P7-V08] | 분할된 청크 간 | 문맥 유지용 |
| HARD_MAX (절대 상한) | [P7-V12] 토큰 | 모든 청크 | 단일 paragraph가 HARD_MAX 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |

> **HARD_MAX 도입 배경**: 임베딩 모델 입력 한계를 초과하는 거대 paragraph(다수 행 표 등)는 paragraph 단위 분할만으로 처리 불가. HARD_MAX를 절대 상한으로 두고 초과 시 행/문자 단위 강제 split을 적용한다. 값은 [P7-V12] 참조. 임베딩 모델 변경 시 재검증 필수.
> **ASN.1 별도 컬렉션**: §1.8.1 참조. 38.413/38.423/38.473 ASN.1 IE는 별도 컬렉션 `WG ASN.1 IE 컬렉션`에 적재 (RAN3 PoC 결과 2,995 IE — Appendix A [P7-V13] `ran3_ts_asn1_chunks`). IE field descriptions 별도 컬렉션은 RAN3에 미적용 ([P7-V14] — 38.4xx는 38.331과 다른 헤더 패턴), Capability 행 별도 컬렉션도 미적용 ([P7-V15] — 38.306 형식 부재).

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-3 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "38.423-8.2.1.2-001" | 조회/업데이트 | - |
| **sectionId** | String | Section 고유 ID (KG 연결 키) | "38.423-8.2.1.2" | **KG 연결** | Section.sectionId |
| **specNumber** | String | TS 번호 | "38.423" | 필터링 | Spec.specNumber |
| **sectionNumber** | String | Section 번호 | "8.2.1.2" | 필터링/정렬 | Section.sectionNumber |
| **sectionTitle** | String | Section 제목 | "Successful Operation" (Handover Preparation 하위) | 결과 표시 | Section.title |
| **level** | Integer | Section 깊이 (Heading 레벨) | 4 | 필터링 | Section.level |
| **parentSectionId** | String | 부모 Section ID | "38.423-8.2.1" | 계층 탐색 | Section → parentSection |
| **tokenCount** | Integer | 청크 토큰 수 (len(text)//4 추정) | 510 | 크기 판별 | - |
| **chunkIndex** | Integer | 청크 순서 (분할 시) | 1 | 참조용 | - |
| **totalChunks** | Integer | 해당 Section의 총 청크 수 | 1 | 분할 여부 판별 | - |
| **text** | String | 청크 본문 텍스트 (임베딩 대상) | "Illustrative procedure summary" | **시맨틱 검색** | - |

> **chunkId 생성 규칙**: `{sectionId}-{chunkIndex:03d}`
> - 분할 없는 경우: `38.413-8.3.3.2-001`
> - 분할된 경우: `38.473-9.4.5-001`, `38.473-9.4.5-002`, ... (IE Definitions 초대형 섹션 분할)
>

### 3.3.1 Phase-6 메타데이터와의 비교

| 항목 | Phase-6 (Tdoc) | Phase-7 (TS) | 비고 |
| --- | --- | --- | --- |
| 연결 키 | tdocNumber | sectionId | 각각 다른 KG 노드에 연결 |
| 문서 식별 | tdocNumber | specNumber |  |
| 섹션 식별 | sectionTitle (텍스트) | sectionId + sectionNumber (구조화) | Phase-7이 더 정밀한 연결 |
| 필터링 | meetingId, source, type, release, agendaItem | specNumber, level | TS에는 회의/회사 정보 없음 |
| 계층 정보 | 없음 | parentSectionId, level | Phase-7 고유 — KG 계층 탐색 지원 |
| 분할 관리 | chunkIndex | chunkIndex + totalChunks | totalChunks 추가 |

---

### 3.4 KG 연결 키

| Vector DB | 연결 키 | Neo4j (KG) |
| --- | --- | --- |
| 청크 메타데이터 | **sectionId** | Section 노드 |

```
[Vector DB 청크 — Qdrant]                    [Neo4j KG — Phase-3]

sectionId: "38.423-8.2.1.2"   ──────→   (Section {sectionId: "38.423-8.2.1.2"})
specNumber: "38.423"                              │
sectionNumber: "8.2.1.2"                          ├── :belongsToSpec → (Spec {specNumber: "38.423"})
sectionTitle: "Successful Operation"              ├── :hasSubSection → (Section ×N)
level: 4                                          ├── :parentSection → (Section "38.423-8.2.1")
parentSectionId: "38.423-8.2.1"                   ├── :referencesSection → (Section ×M)
chunkIndex: 1                                     ├── :containsTable → (TSTable ×K)
totalChunks: 1                                    └── :containsFigure → (TSFigure ×J)
```

---

### 3.5 저장 예시
### 3.5.1 일반 Section (분할 없음)

38.423 Section 8.2.1.2 "Successful Operation" (Handover Preparation, ~10,400 토큰 — 분할 대상이지만 본문 일반 절차 예시):

> 본문을 요약한 비분할 예시: 38.413 Section 8.3.3.2 "Successful Operation" (UE Context Release, 약 1,200 토큰)

```json
{
  "chunkId": "38.413-8.3.3.2-001",
  "sectionId": "38.413-8.3.3.2",
  "specNumber": "38.413",
  "sectionNumber": "8.3.3.2",
  "sectionTitle": "Successful Operation",
  "level": 4,
  "parentSectionId": "38.413-8.3.3",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Example summary: during UE context release, the AMF sends UE CONTEXT RELEASE COMMAND to the NG-RAN node."
}
```

### 3.5.2 초대형 Section (분할)

38.473 Section 9.4.5 "Information Element Definitions" (대표 초대형 IE 정의 섹션 — 토큰·청크 수는 Appendix A):

분할된 5번째 청크 메타데이터:

```json
{
  "chunkId": "38.473-9.4.5-005",
  "sectionId": "38.473-9.4.5",
  "specNumber": "38.473",
  "sectionNumber": "9.4.5",
  "sectionTitle": "Information Element Definitions",
  "level": 3,
  "parentSectionId": "38.473-9.4",
  "chunkIndex": 5,
  "totalChunks": 40,
  "text": "..."
}
```

### 3.5.3 극소형 Section

38.460 Section 5 "General" (약 50 토큰 미만, E1 general aspects), 본문을 요약한 예시:

```json
{
  "chunkId": "38.460-5-001",
  "sectionId": "38.460-5",
  "specNumber": "38.460",
  "sectionNumber": "5",
  "sectionTitle": "General",
  "level": 1,
  "parentSectionId": null,
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Example summary: E1 connects the gNB-CU-CP and gNB-CU-UP."
}
```

---

### 3.6 파싱 결과 저장 구조

**저장 구조**: TS 번호별 디렉토리에 청크 JSON 을 저장한다. 적재기는 이 파일만 읽는다.

| 파일 | 내용 |
| --- | --- |
| `chunks.json` | Section별 청크 텍스트 + 메타데이터 |

표 · 그림 · 수식을 따로 뽑는 렌더링용 파일(`tables/` · `figures/` · `equations.json`)은 두지 않는다. 파서(`01_parse_ts_sections.py`)는 TS 별 `chunks.json` 과 전체 `parse_summary.json` 만 쓰고, 표 글 · 캡션 · 수식 글은 청크 본문에 들어간다.

---

### 3.7 청크 수 추정

> 청크 대상 = 전체([P7-V01]) - Foreword/References/CH - Void([P7-V02]) - ASN.1([P7-V10]) - 컨테이너([P7-V03])
> 초대형 섹션([P7-V04]) 분할 시 추가 청크 발생 (초대형 1 섹션 → N 청크, N = 본문 토큰 수 / [P7-V07])
> 총 청크 수: [P7-V05]
>
> **실측 계산 경로**:
> - [P7-V01] 파서 인식 기준 섹션 수 (Phase-7 parser. Phase-3 parser 기준과 포함 범위 차이로 약간 다를 수 있음)
> - [P7-V02] + [P7-V03] + [P7-V10] + Foreword/References/CH 제외분 = 총 제외분
> - 초대형 [P7-V04] 섹션 분할 가산분을 더해 [P7-V05] (Qdrant points_count와 일치)
> - 각 [P7-Vxx] 값은 Appendix A의 기준 수치로 확인
>

---

### 3.8 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | WG TS Section VDB | Phase-6 `WG TDoc VDB`와 별도 |
| 벡터 차원 | (구현 설정 참조) | 임베딩 모델에 따라 결정 |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | [P7-V05] |  |
| 페이로드 인덱스 | sectionId, specNumber, level, sectionNumber, parentSectionId | 필터링/KG 연결용 |

---

### 3.9 설계 결정 노트

### 3.9.1 Section = Chunk 고정 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 1 Section = 1 Chunk를 기본 원칙으로 고정 |
| **근거** | TS의 Heading 구조가 엄격하여 Section이 의미 단위와 정확히 일치 |
| **trade-off** | 극소형 섹션의 임베딩 품질이 낮을 수 있음 |
| **대안** | 극소형 섹션을 부모 섹션에 병합 → 구현 단계에서 실험 후 결정 |

### 3.9.2 parentSectionId 메타데이터 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 각 청크 메타데이터에 parentSectionId를 포함 |
| **근거** | KG 없이도 Qdrant 내에서 기본적인 계층 탐색 가능. "같은 부모의 sibling 섹션" 조회 지원 |
| **trade-off** | 메타데이터 크기 증가 (문자열 1개 추가, 무시 가능) |
| **Phase-6 차이** | Phase-6은 계층 정보 없음. Phase-7은 TS의 엄격한 계층 구조를 활용 |

### 3.9.3 totalChunks 필드 추가 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 분할된 청크에 totalChunks 필드 추가 |
| **근거** | 검색 결과에서 분할 여부 판별 가능. "이 Section은 12개 청크 중 5번째"로 사용자에게 문맥 제공 |
| **trade-off** | 대부분은 totalChunks=1이므로 활용도 낮음. 하지만 초대형 Section([P7-V04])에서 핵심적 |

### 3.9.4 ASN.1 정의 섹션 제외 → Section 단위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 정의 섹션([P7-V10])을 Section 단위로 일괄 제외. PL 문단만 필터링하지 않음 |
| **근거** | ASN.1 정의 섹션은 본문 전체가 PL 코드이며, Normal 문단도 ASN.1 주석(코멘트)인 경우가 많음. Section 단위 제외가 깔끔 |
| **trade-off** | ASN.1 정의 내 자연어 주석(있을 경우)도 함께 제외됨 |
| **대안** | ASN.1 주석만 추출하여 별도 청크 → 복잡도 대비 가치 낮음 |

### 3.9.5 Qdrant 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | RAN3 TS 전체를 하나의 컬렉션(WG TS Section VDB)에 저장 |
| **근거** | 작은 규모의 포인트 수([P7-V05]). TS별 분리는 관리 복잡도만 증가 |
| **trade-off** | TS별 독립 업데이트가 어려움. 전체 재적재도 수 분 이내 |
| **대안** | TS별 컬렉션 분리 → 규모가 커지면 검토 |

---

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1에서 정의한 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |
| 범위 | RAN3 TS 전체 |

---

### 4.2 성공 기준 정의

| 지표 | 설명 | 기준 | 비고 |
| --- | --- | --- | --- |
| **Precision@5** | 상위 5개 청크 중 관련 Section 비율 |  | 시나리오별 판정 |
| **Recall@10** | 상위 10개 내 기대 Section 포함 여부 |  |  |
| **메타데이터 정확성** | 반환된 청크의 sectionId, specNumber, level 등이 정확한가 | 100% | 필수 |
| **KG 연결 정확성** | sectionId로 Neo4j Section 노드와 연결 가능한가 | 100% | 필수 |

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드로 TS 본문 검색 (Vector 단독)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "F1AP UE Context Setup" | 38.473-8.3 하위 (F1AP UE Context) | Recall@10 |
| 1-2 | "NGAP Initial UE Message" | 38.413-8.6 하위 (NAS Transport) | Recall@10 |
| 1-3 | "NG-U PDU Session User Plane" | 38.415 관련 Section | Recall@10 |
| 1-4 | "NGAP UE Context Release" | 38.413-8.3.3 하위 | Recall@10 |
| 1-5 | "Xn Handover Preparation" | 38.423-8.2.1 하위 (Handover Preparation) | Recall@10 |
| 1-6 | "NG-RAN architecture overview" | 38.401-4 하위 | Recall@10 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "handover" | specNumber=38.423 | 38.423-8.2.1 하위 (Handover Preparation) | Recall@5 |
| 2-2 | "PDU Session Resource Setup" | specNumber=38.413 | 38.413-8.2.1 하위 | Recall@5 |
| 2-3 | "positioning" | specNumber=38.455 | 38.455 (NRPPa) 관련 Section | Recall@5 |
| 2-4 | "QoS flow" | specNumber=38.413 | 38.413 QoS Flow IE 관련 | Recall@5 |

### 시나리오 3: Section 계층 탐색 + 본문 검색 (KG → Vector)

> 의존성: Phase-3 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 3-1 | KG에서 38.423-8.2 하위 Section 조회 → Vector에서 각 본문 반환 | 8.2.1~8.2.N (XnAP Mobility procedures) 하위 본문 반환 | 100% 매핑 |
| 3-2 | KG에서 38.413-8 하위 Section 조회 → Vector에서 각 본문 반환 | 8.1~8.x (NGAP Elementary procedures) 하위 본문 반환 | 100% 매핑 |
| 3-3 | KG에서 38.401-4 하위 Section 조회 → Vector에서 각 본문 반환 | 4.1~4.x (NG-RAN Architecture) 하위 본문 반환 | 100% 매핑 |

### 시나리오 4: TS 간 참조 기반 연관 검색 (KG → Vector)

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | KG에서 38.423-8.2.1.2 → referencesSection 조회 → Vector에서 본문 반환 | 참조 대상 38.413 등 Section 반환 | 관련성 확인 |
| 4-2 | KG에서 38.401-4.2 → referencedBySection 조회 → Vector에서 본문 반환 | 역참조 Section 본문 반환 | 관련성 확인 |

### 시나리오 5: Tdoc ↔ TS 교차 시맨틱 검색 (Cross-DB)

> 의존성: Phase-6 Qdrant + 동일 임베딩 모델 사용 필요
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 5-1 | Tdoc 본문 임베딩 → Phase-7 Qdrant 검색 | 관련 TS Section 반환 | Recall@10 |
| 5-2 | TS Section 본문 임베딩 → Phase-6 Qdrant 검색 | 관련 Tdoc 반환 | Recall@10 |

### 시나리오 6: CR → TS 변경 Section 내용 조회 (KG → Vector)

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 6-1 | clausesAffected 있는 CR → 해당 Section 본문 조회 | Section 본문 정상 반환 | 100% 매핑 |
| 6-2 | 특정 Spec 대상 CR 목록 → 변경 Section 본문 조회 | Spec 레벨 연결 확인 | 관련성 확인 |

### 시나리오 7: 시맨틱 검색 (유사 의미)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 7-1 | "핸드오버 절차" (한국어) | 38.423-8.2.1 하위 (Handover Preparation) | Recall@10 |
| 7-2 | "측위 프로토콜" (한국어) | 38.455 (NRPPa) 관련 Section | Recall@10 |
| 7-3 | "how target gNB handles handover request" | 38.423-8.2.1.2 (Successful Operation) 관련 | Recall@10 |
| 7-4 | "PDU session setup during handover" | 38.413/38.423 Handover Request, PDU Session 관련 | Recall@10 |

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.423" | "XnAP" | 38.423 Section만 반환 | 100% 필터 정확성 |
| F-2 | specNumber="38.413" | "NGAP" | 38.413 Section만 반환 | 100% 필터 정확성 |
| F-3 | level=1 | "protocol" | Level 1 Section만 반환 | 100% 필터 정확성 |
| F-4 | specNumber="38.455" | "positioning" | 38.455 (NRPPa) Section만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 Section 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | TS 번호 자체 "38.423" | 관련 Section 반환 여부 | 검색 동작 확인 |
| E-4 | 긴 자연어 쿼리 "In NG-RAN, how does the source gNB initiate handover to the target gNB over Xn?" | 38.423-8.2.1 (Handover Preparation) 하위 반환 | Recall@10 |
| E-5 | 초대형 섹션 분할 청크 검색 "Information Element definition" | 38.473-9.4.5/38.423-9.3.5 등 IE Definitions 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-6 | RAN3 IE/PDU 명 검색 "HandoverRequest message IE" | RAN3 P7-V10=0 (대시-Heading 별도 추출 없음). XnAP IE 정의 섹션(38.423-9.3.5) 또는 절차 섹션(38.423-8.2.1.2) 반환 | 관련 섹션 반환 |

---

### 4.6 KG 연결 무결성 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| K-1 | 모든 청크의 sectionId → Neo4j Section 노드 존재 | 100% 매핑 | 100% |
| K-2 | 모든 청크의 specNumber → Neo4j Spec 노드 존재 | 100% 매핑 | 100% |
| K-3 | 모든 청크의 parentSectionId → Neo4j Section 노드 존재 | 100% 매핑 (Level 1 제외) | 100% |
| K-4 | Neo4j의 모든 콘텐츠 Section → Vector DB 청크 존재 (역방향) | 제외 대상 외 100% 커버리지 | 100% |

---

### 4.7 검증 프로세스

```
[Phase 1] 기본 시맨틱 검색 (KG 불필요)
  - 시나리오 1, 2, 7 테스트
  - 메타데이터 필터링 테스트 (F-1~F-4)
  - 엣지 케이스 테스트 (E-1~E-6)
         │
         ▼
[Phase 2] KG 연결 무결성 (Phase-3 Neo4j 필요)
  - K-1~K-4 전수 검증
         │
         ▼
[Phase 3] KG 연동 검색 (Phase-3 Neo4j 필요)
  - 시나리오 3, 4, 6 테스트
         │
         ▼
[Phase 4] Cross-DB 검색 (Phase-6 Qdrant 필요)
  - 시나리오 5 테스트
         │
         ▼
[Phase 5] LLM 답변 품질 (4.9 참조)
         │
         ▼
[Phase 6] 결과 평가 및 리포트 작성 (4.8 참조)
```

> Phase 1은 Phase-7 단독으로 실행 가능. Phase 2~3은 Phase-3 필요. Phase 4는 Phase-6 필요.
>

---

### 4.8 검증 리포트 형식

```
=== Phase-7 TS Vector DB 검증 결과 (RAN3) ===

[요약]
- 총 테스트 케이스: (§4.10 목록 참조)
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

| 시나리오              | 통과 | 실패 | 통과율 |
|----------------------|------|------|--------|
| 1. 기술 키워드        | ?    | ?    | ?%     |
| ...                  | ...  | ...  | ...    |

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
| **HW/SW 엔지니어** | 프로토콜 구현을 위한 절차 상세 확인 | "NGAP Initial UE Message 절차는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 비교 | "이 Section 내용에 관련된 Tdoc 제안은?" |
| **전략/기획** | 기술 영역별 규격 현황 파악 | "Xn 핸드오버 관련 규격을 요약해줘" |
| **IP/특허** | 특허 클레임 대응 TS 조항 확인 | "F1AP UE Context Setup IE 정의는?" |

### 4.9.3 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| **정확성** | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| **완전성** | 주요 내용 누락 없음 | 필수 |
| **출처 명시** | sectionId 정확히 인용 | 필수 |
| **가독성** | 답변 구조화 및 명확성 | 권장 |
| **환각 없음** | TS 본문에 없는 내용을 생성하지 않음 | 필수 |

### 4.9.4 테스트 케이스

| ID | 페르소나 | 질문 | 기대 Source Section | Ground Truth (요약) |
| --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | "NGAP NG Setup 절차를 설명해줘" | 38.413-8.7 하위 (NG Setup) | "NG-RAN node는 NG SETUP REQUEST를 AMF로 전송, AMF는 NG SETUP RESPONSE 응답..." |
| LLM-002 | HW/SW | "XnAP Handover Request 수신 시 target NG-RAN node 동작은?" | 38.423-8.2.1.2 (Successful Operation, Handover Preparation) | "target NG-RAN node는 자원 예약 후 HANDOVER REQUEST ACKNOWLEDGE 응답..." |
| LLM-003 | IP/특허 | "F1AP UE Context Setup의 IE 정의는?" | 38.473-9.4.5 (Information Element Definitions) | "UE Context Setup Request/Response에 포함되는 IE 명세..." |
| LLM-004 | 전략/기획 | "NG-RAN 프로토콜 스택 구조를 요약해줘" | 38.401-4 하위 | "Control plane: NGAP(NG)/XnAP(Xn)/F1AP(F1)/E1AP(E1). User plane: NG-U(38.415)/F1-U(38.475)/Xn-U(38.425)..." |
| LLM-005 | HW/SW | "Xn 핸드오버 준비 절차를 설명해줘" (한국어) | 38.423-8.2.1 하위 (Handover Preparation) | "source NG-RAN node가 HANDOVER REQUEST 전송, target NG-RAN node가 자원 예약 후 ACK 응답..." |

### 4.9.5 성공 기준

| 지표 | 기준 |
| --- | --- |
| 정확성 | ≥ 80% 테스트 케이스에서 Ground Truth 핵심 내용 포함 |
| 출처 명시율 | 100% |
| 완전성 | ≥ 80% 테스트 케이스에서 주요 내용 누락 없음 |
| 환각률 | 0% |

### 4.9.6 검증 프로세스

```
[1] 페르소나 기반 자연어 질문 입력
         │
         ▼
[2] Vector 검색 (Top-K 청크 반환)
         │
         ▼
[3] KG 메타데이터 보강 (필요 시)
    - 계층 경로 (breadcrumb)
    - 관련 Table/Figure 메타데이터
    - 참조/역참조 Section 정보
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

### 4.10 테스트 케이스 요약

각 카테고리의 상세 테스트 목록은 §4.3(시나리오 1~7), §4.4(F), §4.5(E), §4.6(K), §4.9(LLM) 참조.

> **실측 범위 명시**: Appendix A [P7-V11] "5/5 (100%)"는 **시나리오 1 (기술 키워드 검색)** 데이터셋 5문항에 한정된다. §4.3~4.9의 나머지 카테고리는 본 Spec의 설계 카탈로그이며 Phase-7 CQ 실행 대상에 포함되지 않는다(§4.10 하단 표 참조).

| 카테고리 | KG 의존 | Phase-6 의존 | 검증 Phase |
| --- | --- | --- | --- |
| 시나리오 1: 기술 키워드 | 없음 | 없음 | 1 |
| 시나리오 2: TS+키워드 조합 | 없음 | 없음 | 1 |
| 시나리오 3: Section 계층+본문 | Phase-3 | 없음 | 3 |
| 시나리오 4: TS 간 참조 연관 | Phase-3 | 없음 | 3 |
| 시나리오 5: Tdoc↔TS 교차 | 없음 | Phase-6 | 4 |
| 시나리오 6: CR→TS 변경 내용 | Phase-1+3 | 없음 | 3 |
| 시나리오 7: 시맨틱 검색 | 없음 | 없음 | 1 |
| F. 메타데이터 필터 | 없음 | 없음 | 1 |
| E. 엣지 케이스 | 없음 | 없음 | 1 |
| K. KG 연결 무결성 | Phase-3 | 없음 | 2 |
| LLM 답변 품질 | 선택 | 없음 | 5 |

> Phase 1 (Phase-7 단독): 시나리오 1·2·7 + F + E — 가장 먼저 실행 가능
> Phase 2~3 (Phase-3 필요): K + 시나리오 3·4·6
> Phase 4 (Phase-6 필요): 시나리오 5
> Phase 5 (LLM 답변): LLM 답변 품질
> Phase 6 (리포트): 검증 결과 종합
>

**시나리오별 실측 통과율** (구현 완료 후 갱신):

| 카테고리 | 실측 기준 |
| --- | --- |
| 시나리오 1: 기술 키워드 검색 | Appendix A [P7-V11] 참조 |

> 나머지 카테고리(2·3·4·5·6·7 및 F/E/K/LLM)의 통과율은 해당 Phase 의존성이 충족된 이후 검증 Phase별로 기록한다.

---

### 4.11 설계 결정 노트

### 4.11.1 Phase 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 검증을 6개 Phase로 분리하여 의존성에 따라 단계적 실행 |
| **근거** | Phase-7 단독으로 Phase 1 테스트를 먼저 실행할 수 있음(§4.10 참조). KG/Phase-6 연동 완료를 기다리지 않아도 핵심 기능 검증 가능 |
| **trade-off** | Phase 간 결과가 상호 영향할 수 있음 (예: Phase 1 실패 시 Phase 3도 의미 없음) |

### 4.11.2 KG 연결 무결성 별도 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | KG 연결 무결성 테스트(K-1~K-4)를 별도 카테고리로 분리 |
| **근거** | 시맨틱 검색 품질과 무관하게, 메타데이터 매핑 정확성은 독립적으로 검증 필요. 100% 매핑이 보장되어야 시나리오 3, 4, 6이 동작 |

### 4.11.3 환각 검증 추가 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | LLM 답변 평가 기준에 "환각 없음" 항목 추가 |
| **근거** | TS는 공식 규격 문서로, 부정확한 내용 생성 시 치명적. Phase-6 Tdoc보다 정확성 요구가 더 높음 |
| **검증 방법** | 답변에서 인용한 sectionId의 실제 본문과 대조하여 사실 여부 확인 |

---

## Appendix A: 기준 수치

> 이 표에서 명세의 기준 수치를 관리한다.
> 아래 기존 측정은 보존하고, 새 실행의 입력 범위·시점·로컬 모델 결과는 구분해 기록한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P7-V01 | 전체 섹션 수 (파서 인식 기준) | 3,996 | RAN3 실측 (parse_summary.json totalSections). 24개 TS 스펙 합계 |
| P7-V02 | Void 섹션 수 | 155 | RAN3 실측 (perSpec.excludedVoid 합계). title/body "void" 매칭 |
| P7-V03 | 컨테이너 섹션 수 | 527 | RAN3 실측 (perSpec.excludedContainer 합계). body+table 모두 0자 |
| P7-V04 | 초대형 섹션 수 (10K+) | 12 | RAN3 실측. 분포: 38.473: 5, 38.423: 4, 38.413: 2, 38.455: 1 |
| P7-V05 | 총 청크 수 | 3,560 | RAN3 재측정. Qdrant `ran3_ts_sections` points_count=3,560 (curl http://localhost:6333/collections/ran3_ts_sections). 이전 값 3,529 대비 +31는 Phase-11 incremental update 누적 분 |
| P7-V06 | 분할 임계값 | 10,000 토큰 | §3.2. 이 값 초과 Section만 분할 대상 |
| P7-V07 | 분할 시 조각 크기 | 2,000 토큰 | §3.1.3. 임베딩 모델에 따라 조정 가능 |
| P7-V08 | 오버랩 | 100 토큰 | §3.1.3. 분할 시 문맥 유지용 |
| P7-V09 | 최소 청크 | 50 토큰 | §3.2. 미만 시 병합 검토 |
| P7-V10 | ASN.1 정의 섹션 수 | 0 | RAN3 실측 (totalASN1Excluded=0). RAN3 TS(38.4xx)는 ASN.1 대시-Heading 별도 추출 대상 아님 |
| P7-V11 | CQ PASS율 | 5/5 (100%) | 실측 (`logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`, `metadata.totalCQs=5, passCount=5, passRate=100.0`). RAN3 Phase-7 CQ 데이터셋은 "기술 키워드 검색" 시나리오 1 전용 5문항만 등록. 본문 §4.3~4.9의 다른 시나리오는 설계 카탈로그이며 Phase-7 CQ 실행 대상에 포함되지 않음 |
| P7-V12 | HARD_MAX (절대 상한) | 6,500 토큰 | §3.2. 임베딩 모델 한계(8,192) 기반 안전 마진. 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |
| P7-V13 | ASN.1 IE 본문 별도 컬렉션 | `ran3_ts_asn1_chunks` 2,995 chunks | 38.413/38.423/38.473 NGAP/XnAP/F1AP ASN.1 IE SEQUENCE/CHOICE 정의를 main `ts_sections`에서 EXCLUDE 후 별도 컬렉션으로 적재 (`docs/tsg/build/standards/extraction_policy.md` §1.3). RAN3는 PL 스타일 코드 문단으로 ASN.1을 기록하므로 ASN.1 본문 검색에 별도 컬렉션 필수 |
| P7-V14 | IE field descriptions 별도 컬렉션 | (해당없음) | 검토. RAN3 38.4xx docx는 RAN2 38.331과 다른 패턴(`<IE name> field descriptions` 헤더 부재) → 별도 컬렉션 미적용. 추후 패턴 분석 후 재검토 필요 |
| P7-V15 | Capability 행 단위 별도 컬렉션 | (해당없음) | 검토. RAN3는 38.306 형식의 capability 표 부재 → 미적용 |
