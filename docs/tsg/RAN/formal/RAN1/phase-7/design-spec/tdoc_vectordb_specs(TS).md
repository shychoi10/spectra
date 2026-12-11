> 문서 범위: TS 절 본문 검색의 설계·검증 기준과 구축 당시 관측을 함께 보존한다. 현행 절차와 저장된 비교 기록은 [구현과 집계](../README.md), [검증 절차와 출처](../step3_validation.md)를 따른다.

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

# **phase-7: TS Vector DB 구축**

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 검색에서의 역할 |
| --- | --- | --- |
| Phase-3 | TS Section 구조, Table/Figure 메타데이터, 참조 관계 | 절 구조와 관계 탐색 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | 제안 문서 본문 검색 |
| **Phase-7** | **TS Section 본문 시맨틱 검색** | **규격 절 본문 검색** |

> Phase-3(TS 온톨로지)는 Section의 ID, 제목, 계층 구조, 참조 관계 등 **구조 정보**만 저장한다. Section의 실제 본문 텍스트(기술 정의, 절차, 수식 설명 등)는 저장하지 않는다.
>
>
> Phase-7은 이 본문 텍스트를 Vector DB에 저장하여 시맨틱 검색을 가능하게 한다.
>

### 0.2 해결하는 문제

| 기존 구조 탐색 | Phase-7에서 확장하는 본문 검색 |
| --- | --- |
| Section 제목/번호로 탐색 (Phase-3) | Section **본문 내용**으로 시맨틱 검색 (Phase-7 단독) |
| TS 간 참조 관계 탐색 (Phase-3) | 참조 대상 Section의 **실제 내용** 조회 (Phase-3+7 조합) |
| Section ID로 본문 위치 특정 (Phase-3) | 기술 키워드 → 관련 Section **자동 탐색** (Phase-7 단독) |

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
          ┌───────────────┼───────────────┐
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
| 대상 문서 | Tdoc docx (Phase-6 Appendix A 참조) | TS docx ([P7-V10]건) |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 계층 구조 (Heading 1~6) |
| KG 연결 키 | tdocNumber | sectionId |
| 청크 단위 | 섹션 또는 문서 전체 | Section 단위 (고정) |
| 메타데이터 | 회의, 회사, 릴리스, 문서유형 | TS번호, 섹션번호, 레벨, 제목 |
| VDB 대상 규모 | Phase-6 Appendix A 참조 | 전체: [P7-V10]건 (토큰 규모는 §2.4.1 참조) |
| PoC 범위 | RAN1#120 (Phase-6 [P6-V01] 참조) | 없음 (전체 [P7-V10]건이 충분히 작음) |
| Qdrant 컬렉션 | 별도 컬렉션 | 별도 컬렉션 |

> Phase-7은 PoC 범위를 별도로 설정하지 않는다. 전체 [P7-V10]건의 TS가 한 번에 처리 가능한 규모이다 (토큰 규모는 §2.4.1 참조).
>

---

### 1. 용어 정의

Phase-7에서 사용하는 용어는 두 가지로 나뉜다.

### 기존 용어 (Phase-3 온톨로지에서 정의됨)

| 용어 | 정의 | Phase-3 참조 |
| --- | --- | --- |
| **TS** | Technical Specification. 3GPP 공식 규격 문서 | Spec 클래스 |
| **Section** | TS 내부 계층 구조 단위. Clause와 동의어 | Section 클래스 |
| **sectionId** | 본문 절의 식별자. `{specNumber}-{sectionNumber}` 형식 | 출처 release를 넣어 구성한 Section.sectionId |
| **TSTable** | TS 내 테이블 | TSTable 클래스 |
| **TSFigure** | TS 내 그림 | TSFigure 클래스 |
| **Void 섹션** | 삭제되었지만 번호가 유지된 섹션. 본문 없음 | Section.isVoid |

### Phase-7 신규 용어

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각 | Section 1개 = Chunk 1개 (기본) |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 |  |
| 시맨틱 검색 | 의미 기반 유사도 검색 | "빔 관리" → beam management |
| Hybrid 검색 | KG + Vector 조합 검색. 본 Spec에서는 dense+sparse 조합이 아닌, Neo4j 그래프 탐색과 Qdrant 시맨틱 검색의 조합을 의미 | KG에서 Section 계층 탐색 → Vector에서 본문 조회 |

> 파싱 관련 상세 용어(TF 스타일, Definition 테이블, 컨테이너 섹션, 초대형 섹션, 알파벳 접미사 섹션 등)는 Step-2(데이터 소스)에서 정의한다.
>

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| 기존 자산 | Neo4j (TS 구조 — Phase-3), Qdrant (Tdoc 원문 — Phase-6) |
| 신규 구축 | Qdrant (TS Section 본문) |
| 데이터 소스 | TS docx [P7-V10]건 (인벤토리 — Appendix A 비고 참조) |
| 대상 범위 | [P7-V10]건 TS 전체 (PoC 분리 불필요) |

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
| RAN1 외 TS (36.xxx 등) | Scope 한정 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| **대상 범위** | **[P7-V10]건 TS 전체 (인벤토리 — Appendix A 비고 참조)** |
| 대상 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (전체 [P7-V10]건이 PoC 규모) |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **HW/SW 엔지니어** | TS 본문에서 특정 기술/절차 상세 내용 찾기 | "PDSCH resource allocation 절차는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 관련성 확인 | "이 Section에 관련된 Tdoc 제안은?" |
| **전략/기획** | 특정 기술 영역의 규격 정의 현황 파악 | "beam management 관련 규격 전체 보여줘" |
| **IP/특허** | 특허 클레임에 대응하는 TS 조항 찾기 | "CSI feedback 관련 구체적 계산 절차는?" |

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
| "PDSCH resource mapping 절차" | 38.211-7.3.1 등 관련 Section 본문 반환 |
| "SRS frequency hopping" | 38.211-6.4.1.4.3, 38.214-6.2.1 등 관련 Section 반환 |
| "HARQ-ACK codebook" | 38.213-9.1 하위 Section 본문 반환 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "power control" | specNumber=38.213 | 38.213-7 하위 Section 본문 반환 |
| "CSI reporting" | specNumber=38.214 | 38.214-5.2 하위 Section 본문 반환 |
| "modulation mapping" | specNumber=38.211 | 38.211-5.1 하위 Section 본문 반환 |

### 시나리오 3: Section 계층 탐색 + 본문 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | Graph DB의 Section 계층 구조로 탐색 후, 해당 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 전략/기획 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — hasSubSection, parentSection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.214 Section 5.1의 하위 섹션 중 resource allocation 관련 내용" | KG에서 5.1 하위 Section 목록 → Vector에서 해당 Section 본문 반환 |
| "38.213 Section 9의 구조와 각 하위 섹션 내용 요약" | KG에서 계층 구조 조회 → Vector에서 각 Section 본문 반환 → LLM 요약 |

### 시나리오 4: TS 간 참조 기반 연관 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Section이 참조하는/참조되는 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — referencesSection, referencedBySection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.214-5.1.6.2가 참조하는 38.211 Section들의 내용" | KG에서 참조 관계 조회 → Vector에서 참조 대상 Section 본문 반환 |
| "38.211-6.3.1.5를 참조하는 모든 Section 내용 요약" | KG에서 역참조 조회 → Vector에서 본문 반환 → LLM 요약 |

### 시나리오 5: Tdoc ↔ TS 교차 시맨틱 검색 (Cross-DB)

| 항목 | 내용 |
| --- | --- |
| **설명** | Tdoc 제안 내용과 유사한 TS Section 검색, 또는 그 반대 |
| **사용자** | 표준화 엔지니어, IP/특허 |
| **검색 방식** | Vector ↔ Vector (Phase-6 ↔ Phase-7) |
| **KG 의존** | 없음 (임베딩 유사도 기반). 단, Phase-6 Qdrant 필요 |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Tdoc의 제안 내용과 유사한 TS Section은?" | Tdoc 본문 임베딩 → Phase-7 Qdrant에서 유사 Section 검색 |
| "38.214-5.2.2.1 CSI reporting 관련 Tdoc 제안들" | TS Section 본문 임베딩 → Phase-6 Qdrant에서 유사 Tdoc 검색 |

> 시나리오 5 전제: Phase-6과 Phase-7이 동일한 임베딩 모델을 사용하여 벡터 공간이 호환되어야 한다. 유사도 검색은 관련 절 후보를 제공한다. 실제 제안 반영 여부는 해당 Tdoc의 처분과 CR·TS 원문 연결 근거로 확인한다.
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
| "38.214를 수정한 최근 CR들이 변경한 Section 내용" | KG: Spec ← CR 목록 → Section → Vector에서 본문 반환 |
> 시나리오 6 제약:
• clausesAffected 있는 CR만 Section 레벨 연결 가능 ([P3-V05])
• 나머지는 Spec 레벨까지만 연결 (CR → Spec, Section 특정 불가)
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
| "빔 관리" (한국어) | beam management 관련 Section 반환 |
| "전력 제어" (한국어) | power control, TPC 관련 Section 반환 |
| "channel estimation for demodulation" | DM-RS 관련 Section 반환 |
| "how UE determines which slot to use" | slot configuration, slot format 관련 Section 반환 |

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

> **우선순위 기준**: 높음 = Phase-7 단독 또는 Phase-3만으로 동작, 가장 빈번한 사용. 중간 = 다른 Phase KG 필요. 낮음 = 다른 Vector DB 필요, 추가 전제 조건 있음.
>

---

### 1.5 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 | 비고 |
| --- | --- | --- |
| Section 본문 텍스트 | 기술 정의, 절차, 파라미터 설명 등 | 핵심 검색 대상 |
| 테이블 내 텍스트 | 테이블 셀의 텍스트 내용 | 해당 Section의 청크에 포함 |
| Table/Figure 캡션 | "Table 5.1.3.2-1: ...", "Figure 4.3.1-1: ..." | 해당 Section의 청크에 포함 |
| 수식 | 수식 글(선형 표기)과 수식 설명 문맥 | 문단의 제자리에 포함 (§2.6.3) |
| Definition 테이블 (38.215) | 캡션 없는 측정량 정의 2×N 테이블 | Section 본문으로 텍스트 추출. 38.215 주요 콘텐츠 형식 (상세 비중은 §2.6 참조) |
| Annex 콘텐츠 | 38.201 Annex A (Preferred mathematical notations) 등 | 내용이 있는 Annex Section만 |

### 제외 (Out of Scope)

| 항목 | 이유 | 수량/비고 |
| --- | --- | --- |
| 이미지/그림 바이너리 | 텍스트 추출 불가 | 캡션은 포함 |
| Foreword | 모든 TS 동일 보일러플레이트 | TS당 1개 |
| Change History 테이블 | 버전 이력 (검색 노이즈) | TS당 1개 테이블 |
| References 섹션 (Section 2) | TS 참조 목록 나열 (검색 노이즈) | 본문 내 참조 텍스트는 포함 |
| Void 섹션 | 본문 없음 | [P7-V02]개. 제목만 Phase-3 Graph DB에 존재 |

---

### 1.6 KG 연동 패턴

| 패턴 | 설명 | 예시 | 시나리오 |
| --- | --- | --- | --- |
| **Vector 단독** | KG 없이 시맨틱 검색만으로 동작 | "PDSCH" 검색 → 관련 Section 반환 | 1, 2, 7 |
| **Vector → KG** | 시맨틱 검색 후 KG에서 구조 정보 보강 | Section 검색 → 계층 경로(breadcrumb), 관련 Table/Figure 조회 | 1, 2, 7 (결과 보강) |
| **KG → Vector** | KG에서 Section 특정 후 본문 조회 | Section 5.1 하위 구조 → 각 Section 본문 | 3, 4, 6 |
| **Vector ↔ Vector** | Phase-6 Qdrant ↔ Phase-7 Qdrant 교차 검색 | Tdoc 제안 → 유사 TS Section | 5 |

---

### 1.7 Phase-6 검색 시나리오와의 관계

| Phase-6 시나리오 | Phase-7 대응 | 비고 |
| --- | --- | --- |
| 1. 기술 키워드 → Tdoc | 시나리오 1: 기술 키워드 → TS Section | 동일 키워드로 두 DB 모두 검색 가능 |
| 2. 회사 + 기술 → Tdoc | 직접 대응 없음 | TS에는 회사 정보 없음 |
| 3. Resolution → Tdoc 원문 | 시나리오 6: CR → TS Section 본문 | Resolution → CR → TS Section으로 경로 확장 |
| 4. Spec 조항 기반 → Tdoc | 시나리오 3: Spec 조항의 실제 본문 조회 | Phase-6은 "언급한 Tdoc", Phase-7은 "조항 본문 자체” |
| 5. 시맨틱 검색 → Tdoc | 시나리오 7: 시맨틱 검색 → TS Section | 동일 방식 |

---

### 1.8 설계 결정 노트

### 1.8.1 시나리오 5 (Cross-DB) 우선순위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 우선순위 "낮음"으로 설정 |
| **근거** | Phase-6과 동일 임베딩 모델 사용이 전제. Phase-6 구현 완료 후에야 검증 가능 |
| **trade-off** | Tdoc ↔ TS 연결이 핵심 사용 사례이나, Phase-7 단독 완성도를 우선 |
| **대안** | Phase-7 완료 후 Phase-6+7 통합 시나리오로 별도 검증 |

### 1.8.2 시나리오 1과 7의 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 기술 키워드 검색(1)과 시맨틱 검색(7)을 별도 시나리오로 분리 |
| **근거** | 시나리오 1은 영문 기술 용어로 정확 매칭 + 의미 매칭. 시나리오 7은 다국어, 비표준 표현, 자연어 문장 등 임베딩 모델 역량에 더 의존 |
| **trade-off** | 기술적으로 동일 Vector 검색이지만, 테스트 관점에서 성공 기준이 다름 |

### 1.8.3 컨테이너 섹션 제외 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 자체 본문이 없는 컨테이너 섹션은 청크 생성 대상에서 제외 |
| **근거** | 제목만 있고 본문이 없으므로 임베딩 품질이 매우 낮음. 구조 정보는 Phase-3 Graph DB에 존재 |
| **trade-off** | 컨테이너 섹션 제목으로 검색 시 직접 hit 불가. 하위 섹션이 대신 반환됨 |
| **상세 분석** | Step-2에서 컨테이너 섹션 수량 및 판별 기준 정의 |

### 1.8.4 별도 컬렉션 적재 cross-WG 적용 현황 (RAN1 미적용)

RAN2/3 ASN.1 IE 본문, IE field descriptions, capability 행 단위 별도 컬렉션 적재는 RAN1에 미적용. RAN1은 PHY spec (38.201/38.202/38.211/38.212/38.213/38.214/38.215/38.291)으로 ASN.1 IE 정의 ([P7-V17]), 38.331 형식 IE field descriptions ([P7-V18]), 38.306 형식 capability 표 ([P7-V19]) 모두 부재. 정책 정의 자체는 Appendix A 참조, 적용 WG는 RAN2/3 phase-7 spec.

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN1 Physical Layer TS [P7-V10]건 |
| 문서 형식 | docx (3GPP 공식 템플릿) |
| 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

대상 TS 목록은 Appendix A [P7-V10]을 따른다.

> **토큰 카운팅**: 설계 분석의 추정치와 당시 저장된 실측은 Appendix A의 각 비고에 따라 해석한다. text는 본문 문단과 표 셀의 글을 포함한다. 현행 파서와 기본 적재기는 공용 `count_tokens`로 로컬 인코더 토큰 수를 측정한다. 저장된 분포를 현행 파서로 다시 생성한 결과와 구분한다.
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

---

### 2.3 섹션 분류 및 수량

### 2.3.1 전체 섹션 분류

구축 당시 집계는 Appendix A [P7-V01]~[P7-V03], [P7-V11]을 따른다.

> "전체"는 DOCX 내 모든 Heading(Foreword 포함) [P7-V01]개.
>
>
> 파서는 Foreword·References·Change History 3종 메타 섹션(TS당 각 1개씩)을 파싱 시점에서 사전 제외한다. parse_summary.json의 totalSections = [P7-V01] - (Foreword·References·Change History 합계).
>
> 이후 Void [P7-V02] + 컨테이너 [P7-V03] = [P7-V02] + [P7-V03]개를 추가 제외한다.
>
> 청크 대상: **전체 Heading - 실제 메타 섹션 합계 - Void - 컨테이너**다. 이 산식은 동일 입력에서 센 항목에 적용한다. Appendix A의 [P7-V01]~[P7-V03]과 [P7-V11]은 각각 보존된 관측이므로 개별 값을 섞어 처리 대상 합계를 재구성하지 않는다.
>

### 2.3.2 제외 사유별 정의

| 분류 | 판별 기준 | 제외 사유 |
| --- | --- | --- |
| **Foreword** | Heading 텍스트에 "Foreword" 포함 | 모든 TS 동일 보일러플레이트 |
| **References** | Section 번호 = "2" & 텍스트에 "Reference" 포함 | TS 참조 목록 나열 (검색 노이즈) |
| **Void** | Heading 텍스트 또는 본문 텍스트에 "void" 포함 (대소문자 무관, contains 매칭) | 삭제된 섹션, 본문 없음 |
| **Change History** | Heading 텍스트에 "Change history" 포함 | 버전 이력 테이블 |
| **컨테이너** | 본문 텍스트 0자 & 테이블 텍스트 0자 (위 4종 제외 후) | 하위 섹션만 있는 구조적 섹션 |

> 판정 순서: Foreword → References → Void → Change History → 컨테이너 (순차 제외). 앞 단계에서 제외된 섹션은 이후 판정에서 제외된다.
>

> Void 감지는 contains 매칭 적용 (title exact + `(void)` 형식). 합계 [P7-V02]개. 일부는 기존 컨테이너에서 재분류된다. 청크 대상 섹션 수는 변동 없음. 분포 상세는 Appendix A [P7-V02] 비고 또는 구현 로그 참조.
>

---

### 2.4 토큰 분포

### 2.4.1 TS별 토큰 규모

섹션 토큰 구간 분포는 Appendix A [P7-V12], TS별 청크 수는 [P7-V14]에서 확인한다. TS별 총토큰 규모는 같은 입력과 인코더를 사용한 측정 기록으로 확인한다.

### 2.4.2 섹션 크기 분포 (토큰 기준)

Appendix A [P7-V12]의 분포를 따른다.

> 대부분의 섹션이 500 토큰 미만 → 분할 없이 1청크
[P7-V06]+ 초대형 섹션은 [P7-V12]·[P7-V13]의 19개 관측과 [P7-V04]의 17개 관측을 구분한다. 분할 전략은 Step-3을 따른다.
>

### 2.4.3 초대형 섹션 목록 ([P7-V06]+ 토큰)

Appendix A [P7-V13]의 목록 집계를 따른다.

> 가장 큰 섹션: 38.212-7.3.1.1.2 (DCI Format 0_1, 토큰 — Appendix A [P7-V13])
>
>
> 초대형 섹션은 38.211/38.212/38.213/38.214에 집중한다. [P7-V13]은 19개 관측의 spec별 분포이고, [P7-V04]는 table cell text를 포함해 셌던 17개 관측이다. 전체 Section 토큰 구간 분포는 Appendix A [P7-V12], spec별 chunks 분포는 [P7-V14] 참조.
>

---

### 2.5 파싱 관련 용어 정의

Step-0에서 위임한 파싱 관련 상세 용어를 여기서 정의한다.

| 용어 | 정의 | 예시 | 해당 TS |
| --- | --- | --- | --- |
| **Heading** | Word 문서에서 Section 제목에 적용된 스타일. Heading 1~6이 본문, Heading 8~9가 Annex | Heading 3 → Level 3 | 전체 |
| **TH/TF 스타일** | Table/Figure 캡션에 적용된 전용 스타일. Table 캡션은 Style=TH, Figure 캡션은 Style=TF. Normal 스타일의 본문 참조("Figure X shows...")와 구분 | Table: Style=TH, Figure: Style=TF | 전체 |
| **알파벳 접미사 섹션** | 기존 번호 체계 사이에 삽입된 섹션. 대문자(A, B) 또는 소문자(a, b, c) 접미사 사용 | 4.1.1A, 5.1.2.1a | 38.211~214 |
| **Definition 테이블** | 38.215에서 측정량 정의에 사용하는 캡션 없는 2×N 테이블. Row 0: [Definition, 텍스트], Row 1: [Applicable for, 조건] | 5.1.1 SS-RSRP 정의 | 38.215 |
| **컨테이너 섹션** | 본문 텍스트 없이 하위 섹션만 포함하는 구조적 섹션. 청크 생성 불필요 | "5 Generic functions" → 5.1, 5.2... | 전체 |
| **초대형 섹션** | [P7-V06] 토큰 이상인 섹션. 분할 전략 필요 | 대표: 38.212-7.3.1.1.2 (Appendix A [P7-V13]) | 38.211~214 |

---

### 2.6 특수 요소 처리
| 요소 | 수량 (전체) | 감지 방법 | Vector DB용 처리 |
| --- | --- | --- | --- |
| **테이블** | (전체 목록 참조) | XML `w:tbl` 요소 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| **테이블 캡션** | (전체 목록 참조) | 직전 문단이 Style=TH이고 "Table" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **캡션 없는 테이블** | (전체 목록 참조) | Style=TH 캡션 없음 | 셀 텍스트 추출 (동일 처리) |
| **Definition 테이블** | 38.215 다수 | 캡션 없는 2×N, "Definition"/"Applicable for" 구조 | Section 본문으로 텍스트 추출 |
| **Figure 캡션** | (전체 목록 참조) | Style=TF이고 "Figure" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **이미지/그림 바이너리** | (전체 목록 참조) | XML w:drawing 또는 w:pict 요소 | ❌ 제외 (캡션만 포함) |
| **수식 (OMML · 수식 개체)** | (전체 목록 참조) | XML m:oMath, m:oMathPara 요소와 `w:object` 안 ProgID 가 `Equation.*` 인 OLE 개체. inline m:oMath 개별 카운트 포함 | 선형 표기 글로 바꿔 제자리에 포함 (§2.6.3) |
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

### 2.6.3 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 텍스트로 변환해 문단의 원래 위치에 포함한다 → 포함. 삭제된 수식(변경 표시 `w:del` 안)은 포함하지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 내 MTEF 를 해석해 선형 표기 텍스트로 포함한다. 해석할 수 없거나 해석된 텍스트의 문자가 미리보기 그림의 문자와 다르면 미리보기 그림의 문자를 포함한다 → 포함. 미리보기가 수식이 아닌 그림이면 포함하지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 텍스트로 변환해 절 본문 · 표 셀 텍스트의 원래 위치에 포함한다. 현행 파서는 절 제목을 `docx_text.final_text`로 인식하고, 본문·표·캡션은 문서 스타일에 결속한 `ts_search_renderer`로 읽는다. 삭제된 수식의 처리도 해당 읽기 경로를 따른다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 8개 TS 문서를 모두 측정했다. 8개 모두 수식이 있고, 지우지 않은 수식 20,945 개(OMML 16,849 · 수식 개체 4,096) 가운데 14,886 개에 아래첨자 · 위첨자가 붙은 식별자가 있으며, 그중 11,921 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 4,129 개 가운데 3,558 개(86.2%)가 수식에만 나온다(38213-j30.docx 는 수식 6,046 개, 식별자 756 개 가운데 649 개). 수식을 빼면 이런 식별자에 대한 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 보수적으로 집계한 값이다. 문서 전체를 셌으므로 파서가 청크에 포함하지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 별도로 추출하는 파일은 두지 않는다(§3.6). 수식 텍스트는 청크 본문에만 포함된다 |
| **확인** | 선형 표기가 검색 품질에 주는 영향은 재적재 뒤 Step-4 CQ 검증으로 확인한다 |

---

### 2.7 TS별 특성 요약
| TS | 주요 특성 | 임베딩 고려사항 |
| --- | --- | --- |
| **38.201** | 개요 문서. 짧은 섹션 위주 | 토큰 적음. 전체 검색 시 노이즈 가능성 |
| **38.202** | 서비스 정의. 테이블 비중 높음 | 테이블 텍스트 추출 품질이 중요 |
| **38.211** | 물리 채널/변조. 수식·테이블 다수 | 수식 글과 주변 텍스트를 함께 보존 (§2.6.3) |
| **38.212** | MUX/코딩. 최대 초대형 섹션 (Appendix A [P7-V13]). 테이블 다수 | 분할 전략 필수. DCI format 섹션이 매우 큼 |
| **38.213** | 제어 절차. 수식 비중 최대. 초대형 섹션 다수 | 절차 설명이 매우 길고 복잡. 분할 시 문맥 유지 중요 |
| **38.214** | 데이터 절차. 토큰 합 최대. 초대형 섹션 다수 | CSI, QCL 등 복잡한 절차. 검색 빈도 가장 높을 것으로 예상 |
| **38.215** | 물리 계층 측정. Definition 테이블 다수 | 캡션 없는 테이블 추출이 핵심 |
| **38.291** | Ambient IoT. 신규 TS, 짧은 섹션 | 토큰 적음. 향후 성장 가능 |

> 정량 분포 (초대형 섹션 수, 토큰 구간 분포, spec별 청크 수)는 Appendix A 참조.

---

### 2.8 이전 분석 대비 수치 보정

기초 분석 이후 보정한 관측은 Appendix A의 항목별 비고에 보존한다 (전체 [P7-V01], 컨테이너 [P7-V03], Void [P7-V02], 처리 대상 [P7-V11]).

> 후속 집계에서는 각 값의 입력·집계 시점을 확인하고, 동일 범위의 관측끼리 비교한다.
>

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

> Phase-6 Tdoc은 비정형(문서마다 구조 다름)이므로 길이 기반 분기가 필요했지만, TS는 모든 문서가 동일한 Heading 계층 구조를 따르므로 Section = Chunk로 고정할 수 있다.
>

### 3.1.2 섹션 크기별 청크 전략

섹션 크기 분포는 §2.4.2 참조. 청크 전략은 다음과 같다:

| 구간 | 청크 전략 |
| --- | --- |
| [P7-V06] 미만 (전체의 대부분) | 1 Section = 1 Chunk |
| **[P7-V06] 이상 ([P7-V04]개)** | **분할 필수** (3.1.3 참조) |

> 전체 청크 대상 중 대부분은 분할 없이 1 Section = 1 Chunk로 처리 가능.
>

### 3.1.3 극초대형 섹션 분할 전략

[P7-V06]+ 토큰 섹션 [P7-V04]개에 대한 분할 전략:

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 분할 시 조각 크기 | [P7-V07] 토큰 | 임베딩 모델 최대 입력 길이에 따라 조정 가능 |
| 오버랩 | [P7-V08] 토큰 | 분할 시 문맥 유지용. 구현 실험에 따라 조정 가능 |

> 극초대형 섹션 분할 시에도 원본 sectionId는 유지한다. chunkId로 분할 조각을 구분한다.
>
>
> 예: 38.212-7.3.1.1.2 (대표 초대형 — 토큰·청크 수는 Appendix A [P7-V13]) → 다수 청크로 분할, 각 청크의 sectionId는 "38.212-7.3.1.1.2"로 동일
>

---

### 3.2 청크 크기 제한

아래 표와 결정 근거는 설계 당시 기준이다. 현행 파서는 10,000토큰 미만이라도 실제 토큰 수가 HARD_MAX를 넘으면 나누며, 상세 절차는 [파싱 문서](../step1_ts_parsing.md)에 있다.

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| 최소 청크 | [P7-V09] 토큰 | 모든 청크 | 미만 시 병합 검토 대상 (3.9.1 참조) |
| **분할 임계값** | **[P7-V06] 토큰** | **Section 단위 판정** | **이 값 초과 Section만 분할 대상 (3.1.3). 구현 실험에 따라 조정 가능** |
| 분할 시 조각 크기 | [P7-V07] 토큰 | 분할된 청크 | 극초대형 섹션 분할 시 각 조각의 목표 크기 |
| 오버랩 | [P7-V08] 토큰 | 분할된 청크 간 | 문맥 유지용 |

> **핵심 원칙**: Section = Chunk 고정(3.1.1). [P7-V06] 토큰 미만 Section은 크기와 무관하게 1 Section = 1 Chunk로 유지한다. 분할은 [P7-V06]+ 극초대형 [P7-V04]개 Section에만 적용된다.
>
>
> **근거**: 2K~[P7-V06] 범위 (중간 크기 section)는 하나의 의미 단위를 구성하므로 분할 시 문맥이 손실된다. 임베딩 모델 입력 한계 ([P7-V16])가 분할 임계값보다 충분히 크면 [P7-V06] 미만은 truncation 또는 전체 입력으로 처리 가능하다. 단일 paragraph가 HARD_MAX ([P7-V15]) 초과 시 행/문자 단위 강제 split이 적용된다.
>
> **최소 [P7-V09] 토큰 기준**: 극소형 섹션 중 제목만 있고 본문이 1~2줄인 경우 단독 임베딩 품질에 불리할 수 있다. 부모 섹션과 병합할지, 메타데이터(sectionId, title)로 검색 가치를 유지할지는 구현 단계에서 실험 후 결정한다 (3.9.1 참조).
>

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-3 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "38.214-5.1.5-001" | 조회/업데이트 | - |
| **sectionId** | String | 본문 절 ID (base) | "38.214-5.1.5" | **KG 연결** | 출처 release를 넣어 구성한 Section.sectionId |
| **specNumber** | String | TS 번호 | "38.214" | 필터링 | Spec.specNumber |
| **sectionNumber** | String | Section 번호 | "5.1.5" | 필터링/정렬 | Section.sectionNumber |
| **sectionTitle** | String | Section 제목 | "Antenna ports quasi co-location" | 결과 표시 | Section.title |
| **level** | Integer | Section 깊이 (Heading 레벨) | 3 | 필터링 | Section.level |
| **parentSectionId** | String | 부모 Section ID | "38.214-5.1" | 계층 탐색 | Section → parentSection |
| **tokenCount** | Integer | 현행 파서가 실제 인코더로 측정한 청크 토큰 수 | 510 | 크기 판별 | - |
| **chunkIndex** | Integer | 청크 순서 (분할 시) | 1 | 참조용 | - |
| **totalChunks** | Integer | 해당 Section의 총 청크 수 | 1 | 분할 여부 판별 | - |
| **text** | String | 청크 본문 텍스트 (임베딩 대상) | "자원 할당 설명용 예시" | **시맨틱 검색** | - |

> **chunkId 생성 규칙**: `{sectionId}-{chunkIndex:03d}`
>
> - 분할 없는 경우: `38.214-5.1.5-001`
> - 분할된 경우: `38.212-7.3.1.1.2-001`, `38.212-7.3.1.1.2-002`, ..., `38.212-7.3.1.1.2-018`

### 3.3.1 Phase-6 메타데이터와의 비교

| 항목 | Phase-6 (Tdoc) | Phase-7 (TS) | 비고 |
| --- | --- | --- | --- |
| 연결 키 | tdocNumber | sectionId | 각각 다른 KG 노드에 연결 |
| 문서 식별 | tdocNumber | specNumber |  |
| 섹션 식별 | sectionTitle (텍스트) | sectionId + sectionNumber (구조화) | Phase-7이 더 정밀한 연결 |
| 필터링 | meetingId, source, type, release, agendaItem | specNumber, level | TS는 회의/회사 정보 없음 |
| 계층 정보 | 없음 | parentSectionId, level | Phase-7 고유 — KG 계층 탐색 지원 |
| 분할 관리 | chunkIndex | chunkIndex + totalChunks | totalChunks 추가 |

---

### 3.4 KG 연결 키

| 디스크 최신판 입력 | 연결 키 | Phase-3 로더 입력의 Section 식별 정보 |
| --- | --- | --- |
| 청크 파일의 출처와 절 식별자 | **specNumber + release + sectionId의 절 식별 부분** | release-키 Section 노드 |

```
[디스크 최신판 청크 파일: chunks.json]        [Phase-3 로더 입력: sections.jsonld]

파일 출처: specNumber="38.214", release="Rel-19"
원 청크: sectionId="38.214-5.1.5"
절 식별 부분: "5.1.5"     ──────→   @id="tdoc:section/38.214-Rel-19-5.1.5"
                                  sectionId="38.214-Rel-19-5.1.5"
```

> 디스크 최신판 검증은 청크 파일의 `specNumber`·`release`와 `sectionId`의 절 식별 부분으로 Phase-3 KG 키를 구성한다. 이미 release를 포함한 ID는 그대로 비교하고 `-dupN` 식별자도 보존한다. 원 청크 ID나 Phase-3 키를 재작성하지 않으며, 판의 출처가 없거나 명시 메타데이터가 모순되면 실패한다. Qdrant의 본문 동일 판 목록인 `specReleases`는 파일의 출처 release를 대신하지 않는다. 이 연결에서 계층 구조, 참조 관계, Table/Figure 등 구조 정보에 접근할 수 있다. 실제 DB 조회·적재 여부와 과거 release 포인트의 정합성은 별도 검증이다.
>

---

### 3.5 저장 예시
### 3.5.1 일반 Section (분할 없음)

38.214 Section 5.1.2.2.1 "Downlink resource allocation type 0" (~510 토큰):

```json
{
  "chunkId": "38.214-5.1.2.2.1-001",
  "sectionId": "38.214-5.1.2.2.1",
  "specNumber": "38.214",
  "sectionNumber": "5.1.2.2.1",
  "sectionTitle": "Downlink resource allocation type 0",
  "level": 5,
  "parentSectionId": "38.214-5.1.2.2",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>"
}
```

### 3.5.2 극초대형 Section (분할)

38.212 Section 7.3.1.1.2 "Format 0_1" (대표 초대형 — 토큰·청크 수는 Appendix A [P7-V13]):

| chunkIndex | 내용 (요약) | 토큰 (추정) |
| --- | --- | --- |
| 1 | DCI format 0_1 개요, 필드 목록 시작 | ~[P7-V07] |
| 2 | Frequency domain resource assignment | ~[P7-V07] |
| ... | ... | ~[P7-V07] |
| 23 | 마지막 필드, 참고사항 | ~600 |

모든 청크의 메타데이터:

```json
{
  "chunkId": "38.212-7.3.1.1.2-005",
  "sectionId": "38.212-7.3.1.1.2",
  "specNumber": "38.212",
  "sectionNumber": "7.3.1.1.2",
  "sectionTitle": "Format 0_1",
  "level": 5,
  "parentSectionId": "38.212-7.3.1.1",
  "chunkIndex": 5,
  "totalChunks": 23,
  "text": "..."
}
```

### 3.5.3 극소형 Section

38.215 Section 5.1.1 "SS-RSRP" (Definition 테이블, ~200 토큰):

```json
{
  "chunkId": "38.215-5.1.1-001",
  "sectionId": "38.215-5.1.1",
  "specNumber": "38.215",
  "sectionNumber": "5.1.1",
  "sectionTitle": "SS-RSRP",
  "level": 3,
  "parentSectionId": "38.215-5.1",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<설명용 text 값: 사용자 PC에서 원문을 파싱해 생성>"
}
```

---

### 3.6 파싱 결과 저장 구조

**저장 구조**: TS 번호별 디렉토리에 청크 JSON 을 저장한다. 적재기는 이 파일만 읽는다.

| 파일 | 내용 |
| --- | --- |
| `chunks.json` | Section별 청크 텍스트 + 메타데이터 |

표 · 그림 · 수식을 별도로 추출하는 렌더링용 파일(`tables/` · `figures/` · `equations.json`)은 두지 않는다. 그 파일을 읽는 화면이나 코드가 없었고, 표 텍스트 · 캡션 · 수식 텍스트는 청크 본문에 들어간다. 별도로 추출하던 수식 목록은 OMML 만 담아 텍스트가 있는 수식 개체(OLE) 4,096 개가 빠져 있었다.

> Phase-6과의 차이: Phase-6은 미팅 ID / TDoc 번호 계층, Phase-7은 TS 번호 계층. 둘 다 WG별 디렉토리 구분 패턴을 유지. TS는 [P7-V10]건뿐이므로 단순한 구조.
>

---

### 3.7 청크 수 추정
구축 당시의 청크 집계는 Appendix A의 관측 범위와 비고를 따른다.

> 청크 대상 Section → [P7-V05]개 Chunk로 분할. 분할 시 조각 크기=[P7-V07] 토큰, 분할 임계값=[P7-V06] 토큰 기준.
>

---

### 3.8 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | (구현 설정 참조) | Phase-6 TDoc 컬렉션과 별도 (컬렉션명은 Phase-11 [P11-V03]) |
| 벡터 차원 | (구현 설정 참조) | 임베딩 모델에 따라 결정 |
| 거리 함수 | Cosine | 시맨틱 유사도 기본 |
| 인덱스 포인트 수 | [P7-V05] |  |
| 페이로드 인덱스 | sectionId, specNumber, level, sectionNumber, parentSectionId | 필터링/KG 연결용 |

> Qdrant 규모: [P7-V05] 포인트는 매우 작다. 인덱스 최적화보다 임베딩 품질이 더 중요한 규모.
>

---

### 3.9 설계 결정 노트

### 3.9.1 Section = Chunk 고정 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 1 Section = 1 Chunk를 기본 원칙으로 고정 |
| **근거** | TS의 Heading 구조가 엄격하여 Section이 의미 단위와 정확히 일치. Phase-6처럼 문서 유형별 분기가 불필요 |
| **trade-off** | 극소형 섹션(§2.4.2 참조, [P7-V09] 토큰 미만)의 임베딩 품질이 낮을 수 있음 |
| **대안** | 극소형 섹션을 부모 섹션에 병합하는 방식 → 구현 단계에서 실험 후 결정 |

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
| **근거** | 검색 결과에서 분할 여부 판별 가능. "이 Section은 23개 청크 중 5번째"로 사용자에게 문맥 제공 |
| **trade-off** | 대부분은 totalChunks=1이므로 활용도 낮음. 하지만 극초대형 [P7-V04]개 Section에서 핵심적 |

### 3.9.4 Qdrant 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | TS를 하나의 컬렉션에 저장 |
| **근거** | [P7-V05] 포인트로 매우 작은 규모. TS별 분리는 관리 복잡도만 증가 |
| **초기 적재 설계** | 전체 재적재를 전제로 한 설계다. TS별 현행 갱신은 [Phase-11 가이드](../../phase-11/README.md)의 TS-2 절차를 따른다 |
| **대안** | TS별 컬렉션 분리 → 규모가 커지면 검토 |

초기 설계는 전체 TS 재적재 시간을 “수 분 이내”로 예상했다. 이 문구는 당시 설계상의 예상 시간이며, 현행 실행 시간은 해당 실행 기록에서 확인한다.

---

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1에서 정의한 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |
| 범위 | [P7-V10]건 TS 전체 (PoC 분리 불필요) |

---

### 4.2 성공 기준 정의

아래는 설계 지표다. 현행 검색 검증기의 `exact_any`는 기대 절 중 하나의 발견 여부, `prefix`는 경계가 일치하는 기대 절의 발견 비율로 판정한다. 사용한 `recall_at`과 모드별 판정은 [검증 문서](../step3_validation.md)에 함께 기록한다.

| 지표 | 설명 | 기준 | 비고 |
| --- | --- | --- | --- |
| **Precision@5** | 상위 5개 청크 중 관련 Section 비율 |  | Phase-7은 [P7-V05] 포인트로 작은 DB이므로 정밀도가 높을 것으로 예상 |
| **Recall@10** | 상위 10개 내 기대 Section 포함 여부 |  |  |
| **메타데이터 정확성** | 반환된 청크의 sectionId, specNumber, level 등이 정확한가 | 100% | 필수 |
| **KG 연결 정확성** | sectionId로 Neo4j Section 노드와 연결 가능한가 | 100% | 필수 |

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드로 TS 본문 검색 (Vector 단독)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "PDSCH resource mapping" | 38.211-7.3.1 하위 | Recall@10 |
| 1-2 | "SRS frequency hopping" | 38.211-6.4.1.4.3 또는 38.214-6.2.1 | Recall@10 |
| 1-3 | "HARQ-ACK codebook determination" | 38.213-9.1 하위 | Recall@10 |
| 1-4 | "DCI format 0_1" | 38.212-7.3.1.1.2 | Recall@10 |
| 1-5 | "SS-RSRP definition" | 38.215-5.1.1 | Recall@5 |
| 1-6 | "PRACH preamble format" | 38.211-6.3.3 하위 | Recall@10 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "power control" | specNumber=38.213 | 38.213-7 하위 | Recall@5 |
| 2-2 | "CSI reporting" | specNumber=38.214 | 38.214-5.2 하위 | Recall@5 |
| 2-3 | "modulation" | specNumber=38.211 | 38.211-5.1 하위 | Recall@5 |
| 2-4 | "resource allocation" | specNumber=38.214 | 38.214-5.1.2 하위 | Recall@5 |

### 시나리오 3: Section 계층 탐색 + 본문 검색 (KG → Vector)

> 의존성: Phase-3 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 3-1 | KG에서 38.214-5.1 하위 Section 조회 → Vector에서 각 본문 반환 | 5.1.1~5.1.7 하위 본문 모두 반환 | 100% 매핑 |
| 3-2 | KG에서 38.213-9 하위 Section 조회 → Vector에서 각 본문 반환 | 9.A, 9.1~9.3 하위 본문 모두 반환 | 100% 매핑 |
| 3-3 | KG에서 38.211-6 하위 L2 Section 조회 → Vector에서 각 본문 반환 | 6.1~6.4 하위 본문 반환 | 100% 매핑 |

### 시나리오 4: TS 간 참조 기반 연관 검색 (KG → Vector)

> 의존성: Phase-3 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | KG에서 38.214-5.1.6.2 → referencesSection 조회 → Vector에서 본문 반환 | 참조 대상 38.211 Section 본문 반환 | 관련성 확인 |
| 4-2 | KG에서 38.211-6.3.1.5 → referencedBySection 조회 → Vector에서 본문 반환 | 역참조 Section 본문 반환 | 관련성 확인 |

### 시나리오 5: Tdoc ↔ TS 교차 시맨틱 검색 (Cross-DB)

> 의존성: Phase-6 Qdrant + 동일 임베딩 모델 사용 필요
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 5-1 | Tdoc 본문 임베딩 → Phase-7 Qdrant 검색 | 관련 TS Section 반환 | Recall@10 |
| 5-2 | TS Section 본문 임베딩 → Phase-6 Qdrant 검색 | 관련 Tdoc 반환 | Recall@10 |

### 시나리오 6: CR → TS 변경 Section 내용 조회 (KG → Vector)

> 의존성: Phase-1 + Phase-3 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 6-1 | clausesAffected 있는 CR → 해당 Section 본문 조회 | Section 본문 정상 반환 | 100% 매핑 |
| 6-2 | 특정 Spec 대상 CR 목록 → 변경 Section 본문 조회 | Spec 레벨 연결 확인 | 관련성 확인 |

### 시나리오 7: 시맨틱 검색 (유사 의미)

| # | 테스트 질문 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- |
| 7-1 | "빔 관리" (한국어) | 38.213-7 하위 (beam failure, beam selection 관련) | Recall@10 |
| 7-2 | "전력 제어" (한국어) | 38.213-7 하위 | Recall@10 |
| 7-3 | "channel estimation for demodulation" | 38.211 DM-RS 관련 Section | Recall@10 |
| 7-4 | "how UE determines which slot to use" | 38.213 slot configuration 관련 Section | Recall@10 |

이 표와 §4.9.4의 기대 절은 기존 테스트 설계값이다. 특히 “빔 관리”의 `38.213-7`은 같은 표의 전력 제어 기대 절과 겹치므로, 해당 판의 규격 절과 질문의 대응을 확인한 뒤 검색 결과를 해석한다. 기존 기대값과 저장된 평가 수치는 그대로 보존한다.

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.214" | "CSI" | 38.214 Section만 반환 | 100% 필터 정확성 |
| F-2 | specNumber="38.211" | "OFDM" | 38.211 Section만 반환 | 100% 필터 정확성 |
| F-3 | level=1 | "physical channel" | Level 1 Section만 반환 | 100% 필터 정확성 |
| F-4 | specNumber="38.215" | "measurement" | 38.215 Section만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 Section 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | TS 번호 자체 "38.214" | 관련 Section 반환 여부 | 검색 동작 확인 |
| E-4 | 긴 자연어 쿼리 "In NR, how does the UE determine the number of HARQ-ACK bits to report on PUCCH?" | 38.213-9 하위 Section 반환 | Recall@10 |
| E-5 | 극초대형 섹션 분할 청크 검색 "DCI format 0_1 frequency domain" | 38.212-7.3.1.1.2 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-6 | Definition 테이블 검색 "SS-RSRP applicable for" | 38.215-5.1.1 반환 | Recall@5 |

---

### 4.6 KG 연결 무결성 테스트

Vector DB에 저장된 모든 청크의 sectionId가 Phase-3 Neo4j에 존재하는지 전수 검증:

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| K-1 | 모든 청크의 sectionId → Neo4j Section 노드 존재 | 100% 매핑 | 100% |
| K-2 | 모든 청크의 specNumber → Neo4j Spec 노드 존재 | 100% 매핑 | 100% |
| K-3 | 모든 청크의 parentSectionId → Neo4j Section 노드 존재 | 100% 매핑 (Level 1 제외) | 100% |
| K-4 | Neo4j의 모든 콘텐츠 Section → Vector DB 청크 존재 (역방향) | 제외 대상 외 100% 커버리지 | 100% |

> K-4 설명: Phase-3 KG에서 동일 입력의 Foreword·References·Change History, Void, 컨테이너를 제외한 청크 대상 Section과 Vector DB를 대조한다. 제외 수는 해당 입력에서 실제로 집계한다 (§2.3.1). Appendix A의 시점이 다른 관측값은 각각의 기록으로 보존한다.
>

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
=== Phase-7 TS Vector DB 검증 결과 ===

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
| 2. TS+키워드 조합     | ?    | ?    | ?%     |
| 3. Section 계층+본문  | ?    | ?    | ?%     |
| 4. TS 간 참조 연관    | ?    | ?    | ?%     |
| 5. Tdoc↔TS 교차      | ?    | ?    | ?%     |
| 6. CR→TS 변경 내용    | ?    | ?    | ?%     |
| 7. 시맨틱 검색        | ?    | ?    | ?%     |
| F. 메타데이터 필터     | ?    | ?    | ?%     |
| E. 엣지 케이스        | ?    | ?    | ?%     |
| K. KG 연결 무결성     | ?    | ?    | ?%     |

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
| **HW/SW 엔지니어** | 구현을 위한 기술 상세 확인 | "PDSCH resource allocation type 0의 절차는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 비교 | "이 Section 내용에 관련된 Tdoc 제안은?" |
| **전략/기획** | 기술 영역별 규격 현황 파악 | "beam management 관련 규격을 요약해줘" |
| **IP/특허** | 특허 클레임 대응 TS 조항 확인 | "CSI feedback 계산 절차의 구체적 단계는?" |

### 4.9.3 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| **정확성** | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| **완전성** | 주요 내용 누락 없음 | 필수 |
| **출처 명시** | sectionId 정확히 인용 | 필수 |
| **가독성** | 답변 구조화 및 명확성 | 권장 |
| **환각 없음** | TS 본문에 없는 내용을 생성하지 않음 | 필수 |

### 4.9.4 테스트 케이스

| ID | 페르소나 | 시나리오 | 질문 | 기대 Source Section | Ground Truth (요약) |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "Downlink resource allocation type 0의 절차를 설명해줘" | 38.214-5.1.2.2.1 | "UE는 bitmap 기반으로 RBG 할당..." |
| LLM-002 | HW/SW | 1 | "DCI format 0_1에 포함된 필드 목록은?" | 38.212-7.3.1.1.2 | "Frequency domain, Time domain, ..." |
| LLM-003 | IP/특허 | 1 | "Type-2 HARQ-ACK codebook 결정 절차는?" | 38.213-9.1.3.1 | "UE는 DAI counter 기반으로..." |
| LLM-004 | 전략/기획 | 3 | "38.214 Section 5.2 CSI 관련 하위 구조를 요약해줘" | 38.214-5.2 하위 | "5.2.1 보고 설정, 5.2.2 채널 상태..." |
| LLM-005 | HW/SW | 7 | "빔 관리 절차를 설명해줘" (한국어) | 38.213-7 하위 | "UE는 beam failure detection, beam selection..." |

### 4.9.5 성공 기준

| 지표 | 기준 | 비고 |
| --- | --- | --- |
| 정확성 | ≥ 80% 테스트 케이스에서 Ground Truth 핵심 내용 포함 |  |
| 출처 명시율 | 100% | 모든 답변에 sectionId 인용 |
| 완전성 | ≥ 80% 테스트 케이스에서 주요 내용 누락 없음 |  |
| 환각률 | 0% | TS 본문에 없는 내용 생성 불가 |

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

### 4.10 테스트 케이스 카테고리 요약

각 카테고리의 상세 테스트 목록은 §4.3 (시나리오 1~7), §4.4 (F), §4.5 (E), §4.6 (K), §4.9 (LLM) 참조.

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
>
>
> Phase 2 (Phase-3 필요): K (KG 연결 무결성)
>
> Phase 3 (Phase-3 필요): 시나리오 3·4·6
>
> Phase 4 (Phase-6 필요): 시나리오 5
>
> Phase 5 (LLM 답변): LLM 답변 품질
>
> Phase 6 (리포트): 검증 결과 종합
>
> 검증 범위: 현재 CQ 검색기는 “답변 품질” 이름의 질문을 포함해 검색 결과를 평가한다. 실제 답변 생성·Ground Truth 대조는 §4.9의 별도 평가 절차다. KG 파일 연결 검사와 Neo4j·Cross-DB 검색 검증도 각각 해당 입력·실행 결과로 구분한다.
>

---

### 4.11 설계 결정 노트

### 4.11.1 Phase 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 검증을 6개 Phase로 분리하여 의존성에 따라 단계적 실행 |
| **근거** | Phase-7 단독으로 24개 테스트(Phase 1)를 먼저 실행할 수 있음. KG/Phase-6 연동 완료를 기다리지 않아도 핵심 기능 검증 가능 |
| **trade-off** | Phase 간 결과가 상호 영향할 수 있음 (예: Phase 1 실패 시 Phase 3도 의미 없음) |

### 4.11.2 KG 연결 무결성 별도 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | KG 연결 무결성 테스트(K-1~K-4)를 별도 카테고리로 분리 |
| **근거** | 시맨틱 검색 품질과 무관하게, 메타데이터 매핑 정확성은 독립적으로 검증 필요. 100% 매핑이 보장되어야 시나리오 3, 4, 6이 동작 |
| **Phase-6 차이** | Phase-6은 KG 연결 무결성을 별도로 테스트하지 않았음. Phase-7은 sectionId 기반 연결이 핵심이므로 별도 검증 |

### 4.11.3 환각 검증 추가 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | LLM 답변 평가 기준에 "환각 없음" 항목 추가 |
| **근거** | TS는 공식 규격 문서로, 부정확한 내용 생성 시 치명적. Phase-6 Tdoc보다 정확성 요구가 더 높음 |
| **검증 방법** | 답변에서 인용한 sectionId의 실제 본문과 대조하여 사실 여부 확인 |

---

## Appendix A: 기준 수치

> 이 표는 설계 기준과 각 비고에 적힌 구축 당시 관측을 보존한다. 서로 다른 시점·범위의 관측은 해당 비고와 함께 읽고, 현행 재측정은 입력과 산출물·실행 범위를 연결해 기록한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P7-V01 | 전체 섹션 수 (DOCX Heading 기준) | 1,002 | Foreword 포함, DOCX 파싱 후 산출 |
| P7-V02 | Void 섹션 수 | 9 | contains 매칭 (title exact + (void) 형식) |
| P7-V03 | 컨테이너 섹션 수 | 151 | body+table 모두 0자 (Void 등 제외 후) |
| P7-V04 | 초대형 섹션 수 (10K+) | 17 | table cell text 포함 기준 |
| P7-V05 | 총 청크 수 | 1,002 |  Qdrant 적재 포인트 수 (재측정, Phase-11 후속 incremental. 직전 측정치 952) |
| P7-V06 | 분할 임계값 | 10,000 토큰 | §3.2. 이 값 초과 Section만 분할 대상. 구현 실험에 따라 조정 가능 |
| P7-V07 | 분할 시 조각 크기 | 2,000 토큰 | §3.1.3. 임베딩 모델에 따라 조정 가능 |
| P7-V08 | 오버랩 | 100 토큰 | §3.1.3. 분할 시 문맥 유지용. 구현 실험에 따라 조정 가능 |
| P7-V09 | 최소 청크 | 50 토큰 | §3.2. 미만 시 병합 검토. 구현 단계 실험 후 결정 |
| P7-V10 | 대상 TS 수 | 8 | 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291 |
| P7-V11 | 처리 대상 section 합계 | 822 | 실측 기준 (chunks.json 합산). [P7-V01]=1,002은 Foreword 등 메타 section 포함 전체 Heading. 처리 대상은 Foreword/Void/컨테이너 제외 |
| P7-V12 | Section 토큰 구간 분포 | 7개 구간 | (실측, [P7-V11] 822 기준): 0~100=220 (26.8%), 100~500=296 (36.0%), 500~1K=118 (14.4%), 1K~2K=86 (10.5%), 2K~5K=60 (7.3%), 5K~10K=23 (2.8%), 10K+=19 (2.3%). 이 분포의 10K+ 관측은 19개다. [P7-V04]의 17개와는 다른 저장 관측이며, 기존 보정 기록은 table cell 포함 17 → 측정 19다 |
| P7-V13 | 초대형 (10K+) Section inventory | 19개 | spec별: 38.211=2, 38.212=7, 38.213=6, 38.214=4. 가장 큰 섹션: 38.212-7.3.1.1.2 (DCI Format 0_1) 65,239 토큰. |
| P7-V14 | spec별 chunks 분포 | 8개 spec | (실측, 합계 1,002): 38.201=24, 38.202=19, 38.211=211, 38.212=225, 38.213=178, 38.214=229, 38.215=70, 38.291=46 |
| P7-V15 | HARD_MAX (절대 상한) | 6,500 토큰 | chunker.py stale tokenCount 버그 수정. 임베딩 모델 한계(8,192) 기반 안전 마진. 단일 paragraph가 초과 시 행/문자 단위 강제 split (`scripts/common/common/chunker.py::split_existing_chunk` + `_force_split_by_chars`). 임베딩 모델 변경 시 조정 가능. 정본 측정: `logs/capability/answer/improvements/post_p2b_v2_violations.json` (3.43M chunks 0건 위반) |
| P7-V16 | EMBEDDING_MODEL | `BAAI/bge-m3` | max 8,192 토큰. chunker 변경 시 본 모델 한계와 일치 여부 검증 필수. 정책 근거: `docs/tsg/build/standards/extraction_policy.md` |
| P7-V17 | ASN.1 IE 본문 별도 컬렉션 | (해당없음) | 검토. RAN1은 PHY spec(38.201/38.202/38.211/38.212/38.213/38.214/38.215/38.291)으로 ASN.1 IE 정의 부재 → 별도 컬렉션 미적용 (`docs/tsg/build/standards/extraction_policy.md` §1.3). RAN2/3은 ✅ 적용 |
| P7-V18 | IE field descriptions 별도 컬렉션 | (해당없음) | 검토. RAN1 PHY spec에 38.331 형식의 IE field descriptions 표 부재 → 미적용. RAN2 38.331 ✅ (700 chunks), RAN5 38.523-1/3 ✅ (3 chunks) |
| P7-V19 | Capability 행 단위 별도 컬렉션 | (해당없음) | 검토. RAN1은 38.306 형식의 capability 표 부재 → 미적용. RAN2 38.306 ✅ (1,716 rows) |
