> 구현·측정 상태: 아래 설계와 Appendix A는 구축 당시 기준을 보존한다. 현행 파서는 어림 10K 미만에도 실제 인코더 상한 분할을 적용한다. 이전 점검은 디스크 최신판 2,573청크와 Qdrant 최신판 2,504·과거 release 2,604포인트 사이의 ID·본문 차이, Phase-3 release-aware 절 ID와 직접 일치 0개, 로컬 CQ 37/42 PASS를 기록했다. 저장된 `cq_search_results.json`의 2026-06-11 실행은 42/42 PASS이며, 각 실행의 입력·검색 조건을 구분한다. 검색 CQ와 실제 답변 생성 검증의 범위는 [현행 안내](../README.md)와 [검증 절차](../step3_validation.md)를 따른다.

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
| - | RRC 절차 설명 본문에서 **프로토콜 동작** 검색 (Phase-7 단독) |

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
| 대상 문서 | Tdoc docx (Phase-1 [P1-V01] 참조) | TS docx (§2.1 목록 참조) |
| 문서 성격 | 비정형 (회사 제출 제안서) | 정형 (3GPP 공식 규격) |
| 문서 구조 | 불규칙 (문서마다 다름) | 엄격한 계층 구조 (Heading 1~7 + Heading 8 Annex) |
| KG 연결 키 | tdocNumber | sectionId |
| 청크 단위 | 섹션 또는 문서 전체 | Section 단위 (고정) |
| 메타데이터 | 회의, 회사, 릴리스, 문서유형 | TS번호, 섹션번호, 레벨, 제목 |
| VDB 대상 규모 | 전체: Phase-6 [P6-V01] 참조 | 전체: §2.1 목록, ~1,516,000 토큰 |
| PoC 범위 | RAN2#130 (Phase-6 [P6-V02] 참조) | 없음 (§2.1 전체가 충분히 작음) |
| Qdrant 컬렉션 | Phase-6 TDoc VDB | Phase-7 TS Section VDB (별도 컬렉션) |
| **RAN2 고유** | CR 비중 (Phase-6 참조) | **ASN.1 정의 섹션 제외 필요** (38.331; [P7-V10] 참조) |

> Phase-7은 PoC 범위를 별도로 설정하지 않는다. §2.1 전체 TS가 한 번에 처리 가능한 규모이다 (토큰 규모는 §2.4.1 스냅샷 참조).
>

### 0.7 RAN2 Phase-7 데이터 특성

| 항목 | RAN2 Phase-7 |
| --- | --- |
| TS 범위 | 프로토콜 계층 시리즈 |
| 총 섹션 | [P7-V01] |
| Heading 깊이 | 1~7 (Heading 8 = Annex) |
| ASN.1 | [P7-V10] 섹션 — **제외 카테고리** |
| 수식 (OMML · 수식 개체) | 14개 TS 가운데 8개에 683 개. 38.314 가 505 개 (§2.6.4) |
| 문서 성격 | 프로토콜 계층 (MAC/RLC/PDCP/RRC) |
| Qdrant 컬렉션 | Phase-7 TS Section VDB (Appendix A 참조) |

---

### 1. 용어 정의

Phase-7에서 사용하는 용어는 두 가지로 나뉜다.

### 기존 용어 (Phase-3 온톨로지에서 정의됨)

| 용어 | 정의 | Phase-3 참조 |
| --- | --- | --- |
| **TS** | Technical Specification. 3GPP 공식 규격 문서 | Spec 클래스 |
| **Section** | TS 내부 계층 구조 단위. Clause와 동의어 | Section 클래스 |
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
| **ASN.1 정의 섹션** | 38.331에서 대시 접두사(`–`)로 시작하는 ASN.1 메시지/IE 정의 Heading. PL 스타일 본문을 가짐 | `– RRCReconfiguration`, `– MIMO-ParametersPerBand` |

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
| 데이터 소스 | TS docx (37.324, 38.300, 38.304~306, 38.314, 38.321~323, 38.331, 38.340, 38.351, 38.355, 38.391) |
| 대상 범위 | 위 TS 전체 (PoC 분리 불필요) |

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
| RAN2 외 TS (36.xxx 등) | Scope 한정 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | HW/SW 엔지니어, 표준화 엔지니어, 전략/기획, IP/특허 |
| **대상 범위** | **§2.1 TS 전체** |
| 대상 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (§2.1 전체가 PoC 규모) |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 핵심 니즈 | 예시 질문 |
| --- | --- | --- |
| **HW/SW 엔지니어** | TS 본문에서 프로토콜 절차/동작 상세 찾기 | "RRC Reconfiguration 절차에서 SCG 설정 단계는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 관련성 확인 | "이 Section에 관련된 Tdoc 제안은?" |
| **전략/기획** | 특정 기술 영역의 규격 정의 현황 파악 | "핸드오버 관련 규격 전체 보여줘" |
| **IP/특허** | 특허 클레임에 대응하는 TS 조항 찾기 | "DRX 타이머 관련 구체적 동작 절차는?" |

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
| "RRC connection establishment" | 38.331-5.3.3 하위 Section 반환 |
| "MAC random access procedure" | 38.321-5.1 하위 Section 반환 |
| "RLC AM mode operation" | 38.322-5.2.3 하위 Section 반환 |
| "DRX operation timer" | 38.321-5.7 하위 Section 반환 |
| "measurement configuration" | 38.331-5.5 하위 Section 반환 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 TS 범위 내에서 기술 키워드 검색 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | Vector + 메타데이터 필터 |
| **KG 의존** | 없음 (Qdrant 메타데이터 필터만 사용) |

| 질문 예시 | 필터 | 기대 결과 |
| --- | --- | --- |
| "handover" | specNumber=38.331 | 38.331-5.3.5.4 하위 반환 |
| "scheduling request" | specNumber=38.321 | 38.321-5.4.4 하위 반환 |
| "positioning protocol" | specNumber=38.305 | 38.305 관련 Section 반환 |
| "QoS flow" | specNumber=38.323 | 38.323-5.8 하위 반환 |

### 시나리오 3: Section 계층 탐색 + 본문 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | Graph DB의 Section 계층 구조로 탐색 후, 해당 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 전략/기획 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — hasSubSection, parentSection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.331 Section 5.3의 하위 섹션 중 connection 관련 내용" | KG에서 5.3 하위 Section 목록 → Vector에서 해당 본문 반환 |
| "38.321 Section 5의 구조와 각 하위 섹션 내용 요약" | KG에서 계층 구조 조회 → Vector에서 각 Section 본문 반환 → LLM 요약 |

### 시나리오 4: TS 간 참조 기반 연관 검색

| 항목 | 내용 |
| --- | --- |
| **설명** | 특정 Section이 참조하는/참조되는 Section의 본문 조회 |
| **사용자** | HW/SW 엔지니어, 표준화 엔지니어 |
| **검색 방식** | KG → Vector |
| **KG 의존** | 필수 (Phase-3 — referencesSection, referencedBySection 관계) |

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.331-5.3.5.3이 참조하는 38.321 Section들의 내용" | KG에서 참조 관계 조회 → Vector에서 참조 대상 Section 본문 반환 |
| "38.300-4.2.2를 참조하는 모든 Section 내용 요약" | KG에서 역참조 조회 → Vector에서 본문 반환 → LLM 요약 |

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
| "38.331-5.3.5.3 관련 Tdoc 제안들" | TS Section 본문 임베딩 → Phase-6 Qdrant에서 유사 Tdoc 검색 |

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
| "38.331을 수정한 최근 CR들이 변경한 Section 내용" | KG: Spec ← CR 목록 → Section → Vector에서 본문 반환 |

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
| "핸드오버 절차" (한국어) | handover, mobility 관련 Section 반환 |
| "불연속 수신" (한국어) | DRX 관련 Section 반환 |
| "how UE establishes connection after power on" | RRC connection establishment 관련 Section 반환 |
| "bearer setup during handover" | 38.331 RRC Reconfiguration, bearer 설정 관련 Section 반환 |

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
| **ASN.1 정의 섹션** | PL 스타일 코드 본문 — 임베딩 품질 극히 저하. 정의명은 Phase-3에서 탐색 | 총 [P7-V10]개 (spec별 분포·PL 문단 수 — Appendix A) |
| 이미지/그림 바이너리 | 텍스트 추출 불가 | 캡션은 포함 |
| Foreword | 모든 TS 동일 보일러플레이트 | TS당 1개 |
| Change History 테이블 | 버전 이력 (검색 노이즈) | TS당 1개 테이블 |
| References 섹션 (Section 2) | TS 참조 목록 나열 (검색 노이즈) | 본문 내 참조 텍스트는 포함 |
| Void 섹션 | 본문 없음 | [P7-V02]개. 제목만 Phase-3 Graph DB에 존재 |

> **RAN2 고유 제외 카테고리**: ASN.1 정의 섹션 [P7-V10]개는 RAN1에 없는 새로운 제외 대상으로, 38.331/38.355의 절반 가량을 차지한다 (spec별 비율 — Appendix A).
>

---

### 1.6 KG 연동 패턴

| 패턴 | 설명 | 예시 | 시나리오 |
| --- | --- | --- | --- |
| **Vector 단독** | KG 없이 시맨틱 검색만으로 동작 | "RRC setup" 검색 → 관련 Section 반환 | 1, 2, 7 |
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

### 1.8.1 ASN.1 정의 섹션 처리

**정책**:

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 IE 본문을 **별도 ASN.1 전용 컬렉션**에 적재. main 컬렉션에는 ASN.1 헤딩의 sectionTitle/level/parent 메타만 보존 |
| **근거** | 자연어 쿼리에 IE 이름이 등장하면 ASN.1 컬렉션 우선 검색이 정확. 임베딩 품질 우려는 sparse(BM25) hybrid retrieval로 보완 가능 |
| **추출 단위** | IE name 단위 (SEQUENCE / CHOICE / ENUMERATED / INTEGER 등 정의). 대상 spec 및 IE 수 [P7-V10] 참조 |
| **chunk 형식** | `chunkId="{specNumber}-asn1-{IE_NAME}-{idx}"`, `sectionTitle="{IE_NAME} IE"`, `text=ASN.1 SEQUENCE { ... } 본문`, `payload.asn1={ieName, ieKind}` |
| **검색 모드** | RAG 시: main 컬렉션 + ASN.1 컬렉션 동시 검색 후 score 기반 통합. 또는 IE 이름 패턴 감지 시 ASN.1 우선 |
| **검증** | ASN.1 별도 컬렉션 적재 여부 (운영 검증 절차 별도) |

> 정책 변경 이력과 효과 비교·IE 정확 카운트·PoC score 변동 등 결정 근거 분석은 운영 문서 참조. 별도 컬렉션 적재 결과: ASN.1 IE 본문 [P7-V13] (`ran2_ts_asn1_chunks`), IE field descriptions [P7-V14] (`ran2_ts_ie_descriptions` 38.331+38.355 100% 커버리지), Capability 행 [P7-V15] (`ran2_ts_capabilities` 38.306 행 단위).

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
| 대상 | RAN2 프로토콜 계층 TS (§2.1 목록) |
| 문서 형식 | docx (3GPP 공식 템플릿) |
| 버전 | 단일 버전 (최신본) |
| PoC 범위 | 없음 (전체가 PoC 규모) |

| TS 번호 | 제목 | 파일 | 파일 크기 | 프로토콜 계층 |
| --- | --- | --- | --- | --- |
| 37.324 | Service Data Adaptation Protocol (SDAP) | 37324-j00.docx | 409 KB | SDAP |
| 38.300 | NR; Overall description | 38300-j00.docx | 8,141 KB | Architecture |
| 38.304 | UE procedures in idle mode and in RRC inactive state | 38304-j00.docx | 310 KB | RRC |
| 38.305 | NG-RAN; Stage 2 functional specification of UE positioning | 38305-j00.docx | 4,039 KB | Positioning |
| 38.306 | UE Radio Access Capabilities | 38306-j00.docx | 1,093 KB | Capability |
| 38.314 | Layer 2 measurements | 38314-j00.docx | 286 KB | L2 측정 |
| 38.321 | MAC protocol specification | 38321-j00.docx | 4,057 KB | MAC |
| 38.322 | RLC protocol specification | 38322-j00.docx | 781 KB | RLC |
| 38.323 | PDCP protocol specification | 38323-j00.docx | 989 KB | PDCP |
| 38.331 | RRC protocol specification | 38331-j00.docx | 4,450 KB | RRC |
| 38.340 | Backhaul Adaptation Protocol (BAP) | 38340-j00.docx | 489 KB | BAP |
| 38.351 | Sidelink Adaptation Protocol (SLAP) | 38351-j10.docx | 444 KB | SLAP |
| 38.355 | Sidelink Positioning Protocol (SLPP) | 38355-j00.docx | 453 KB | SLPP |
| 38.391 | NR; Ambient IoT Medium Access Control Protocol specification | 38391-j20.docx | 418 KB | Ambient IoT MAC |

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

RAN2 TS는 RAN1보다 깊은 계층 구조를 사용한다.

| Heading 스타일 | Level | 설명 | 비고 |
| --- | --- | --- | --- |
| Heading 1 | 1 | 최상위 본문 섹션 | 전체 TS |
| Heading 2 | 2 | 하위 섹션 | 전체 TS |
| Heading 3 | 3 | 하위 섹션 | 전체 TS |
| Heading 4 | 4 | 하위 섹션 | 가장 많은 비중 (38.331: 1,101개) |
| Heading 5 | 5 | 하위 섹션 | 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.331, 38.340 |
| Heading 6 | 6 | 하위 섹션 | 38.305, 38.321, 38.331 |
| Heading 7 | 7 | 최심층 본문 섹션 | 38.305, 38.331 (RAN1에 없는 깊이) |
| **Heading 8** | **1 (Annex)** | **Annex 제목** | 전체 TS. Level 1로 매핑 |

> RAN1은 Heading 1~6 + Heading 8~9(Annex). RAN2는 Heading 1~7 + Heading 8(Annex). Heading 9 미사용.
>

---

### 2.3 섹션 분류 및 수량

### 2.3.1 전체 섹션 분류

합계 (전체 [P7-V01], Void [P7-V02], 컨테이너 [P7-V03], ASN.1 [P7-V10], 청크 대상 [P7-V05])는 Appendix A 참조. TS별 분해 수치 (전체 섹션 / Void / ASN.1 등)는 Appendix A 참조.

파서는 각 TS당 Foreword + References + Change History 3개 고정 섹션을 파싱 시점에서 사전 제외한다. 이후 Void [P7-V02] + ASN.1 [P7-V10] + 컨테이너 [P7-V03]개를 추가 제외한다.

청크 대상 섹션 수는 Appendix A [P7-V05] 참조.

### 2.3.2 제외 사유별 정의

| 분류 | 판별 기준 | 제외 사유 |
| --- | --- | --- |
| **Foreword** | Heading 텍스트에 "Foreword" 포함 | 모든 TS 동일 보일러플레이트 |
| **References** | Section 번호 = "2" & 텍스트에 "Reference" 포함 | TS 참조 목록 나열 (검색 노이즈) |
| **Void** | Heading 텍스트 또는 본문 텍스트에 "void" 포함 (대소문자 무관, contains 매칭) | 삭제된 섹션, 본문 없음 |
| **Change History** | Heading 텍스트에 "Change history" 포함 | 버전 이력 테이블 |
| **ASN.1 정의** | Heading 텍스트가 대시(`–` 또는 `-`)로 시작하는 섹션. 38.331 전용 | PL 스타일 코드 본문. 임베딩 부적합 |
| **컨테이너** | 본문 텍스트 0자 & 테이블 텍스트 0자 (위 5종 제외 후) | 하위 섹션만 있는 구조적 섹션 |

> 판정 순서: Foreword → References → Void → Change History → ASN.1 → 컨테이너 (순차 제외). 앞 단계에서 제외된 섹션은 이후 판정에서 제외된다.
>

> **RAN1과의 차이**: ASN.1 판정 단계가 추가됨. 38.331/38.355에 적용되며, [P7-V10]개 섹션이 제외된다.
>

---

### 2.4 토큰 분포

### 2.4.1 TS별 토큰 규모

TS별 토큰 규모와 비중 분포는 Appendix A 참조. 38.331(RRC)이 전체 토큰의 과반을 차지하나 ASN.1 제외 후에는 비중이 크게 줄어든다. 38.321(MAC)과 38.300(Architecture)이 그 다음으로 큰 비중.

### 2.4.2 섹션 크기 분포 (토큰 기준)

섹션은 짧은 정의부터 초대형 섹션까지 길이가 분포한다. 극소형은 단독 임베딩 품질이 낮고, [P7-V04] 초대형 섹션은 분할 대상. RAN2 TS는 프로토콜 절차별 세분화가 잘 되어 있어 초대형 섹션이 매우 적은 편 ([P7-V04]). 구간별 분포 실측은 Appendix A 참조.

### 2.4.3 초대형 섹션 목록 ([P7-V06]+ 토큰)

초대형 섹션은 38.321(MAC)과 38.331(RRC)에 집중되며 총 [P7-V04]개. 가장 큰 섹션은 38.321-5.22.1.1 (SL Grant reception). 구체 sectionId/제목/토큰 — Appendix A.

RAN2 TS는 절차별로 세분화가 잘 되어 있어 개별 섹션 크기가 작은 편 ([P7-V04]개로 매우 적음).

---

### 2.5 파싱 관련 용어 정의

| 용어 | 정의 | 예시 | 해당 TS |
| --- | --- | --- | --- |
| **Heading** | Word 문서에서 Section 제목에 적용된 스타일. Heading 1~7이 본문, Heading 8이 Annex | Heading 4 → Level 4 | 전체 |
| **TH/TF 스타일** | Table/Figure 캡션에 적용된 전용 스타일. Table 캡션은 Style=TH, Figure 캡션은 Style=TF | Table: Style=TH, Figure: Style=TF | 전체 |
| **PL 스타일** | ASN.1 코드 문단에 적용된 전용 Word 단락 스타일. Style 이름 "PL"은 3GPP TS 38.331의 ASN.1 코드에 적용되는 Paragraph Language(코드 단락) 전용 스타일을 가리키며, 본 Spec에서는 프로그래밍 언어(Programming Language)가 아니라 "ASN.1 코드 단락 스타일"로 해석한다 (PL 문단 수 — Appendix A) | `PL` → ASN.1 code paragraph | 38.331 |
| **알파벳 접미사 섹션** | 기존 번호 체계 사이에 삽입된 섹션. 소문자(a, b) 접미사 사용 | 5.3.3.1a, 5.2.2.3.3a | 38.331 등 |
| **컨테이너 섹션** | 본문 텍스트 없이 하위 섹션만 포함하는 구조적 섹션. 청크 생성 불필요 | "5 Main procedures" → 5.1, 5.2... | 전체 |
| **초대형 섹션** | [P7-V06] 토큰 이상인 섹션. 분할 전략 필요 | 38.321-5.22.1.1 (대표 초대형 — Appendix A) | 38.321, 38.331 |
| **ASN.1 정의 섹션** | 대시(`–`) 접두사 Heading. PL 스타일 본문을 가짐. 38.331 전용 | `– RRCReconfiguration` | 38.331 |

> **ASN.1 키워드 간단 설명 (B-07)**: `::=` 는 정의(assignment), `SEQUENCE`는 필드 목록을 가진 레코드 타입, `ENUMERATED`는 열거 타입, `CHOICE`는 택일 타입. ASN.1 상세는 ITU-T X.680~X.683 참조. 본 Spec은 ASN.1 코드 본문을 VDB에서 제외하므로 독자가 ASN.1 문법을 깊이 이해할 필요는 없다.

---

### 2.6 특수 요소 처리

| 요소 | 수량 | 감지 방법 | Vector DB용 처리 |
| --- | --- | --- | --- |
| **테이블** | Appendix A | XML `w:tbl` 요소 | 셀 텍스트 추출 → 해당 Section 청크에 포함 |
| **테이블 캡션** | Appendix A | Style=TH이고 "Table" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **Figure 캡션** | Appendix A | Style=TF이고 "Figure" 시작 | 캡션 텍스트 → 해당 Section 청크에 포함 |
| **이미지/그림 바이너리** | Appendix A (w:drawing, w:pict) | XML w:drawing 또는 w:pict 요소 | ❌ 제외 (캡션만 포함) |
| **수식 (OMML · 수식 개체)** | 683 개, 38.314 가 505 개 (§2.6.4) | XML m:oMath, m:oMathPara 요소와 `w:object` 안 ProgID 가 `Equation.*` 인 OLE 개체 | 선형 표기 글로 바꿔 제자리에 포함 (§2.6.4) |
| **ASN.1 (PL 스타일)** | 38.331 집중 (Appendix A) | Style=PL | ❌ 전체 제외 (정의 섹션 단위로 제외) |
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
| 적용 범위 | 38.331 + 38.355, 총 [P7-V10]개 (38.331이 대다수; spec별 건수 — Appendix A) |
| 제외 범위 | 해당 Heading + 하위 모든 PL/Normal 문단 (Section 전체) |
| 수량 | [P7-V10]개 Heading (Heading depth 분포 — Appendix A) |

> ASN.1 정의 섹션은 Section 단위로 제외한다. Heading 텍스트에서 대시를 감지하면 해당 Section 전체(본문 포함)를 건너뛴다.
>

### 2.6.4 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 38.314 505 · 38.306 76 · 38.391 40 · 38.331 28 · 38.321 18 · 38.300 11 · 38.355 3 · 38.305 2. 나머지 6개 TS 는 0 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 텍스트로 변환해 절 본문·표 셀·캡션의 해당 위치에 포함한다. 절 제목은 `docx_text.final_text`로 인식하고, 검색 본문·표·캡션은 문서 스타일을 반영하는 `ts_search_renderer`로 읽는다. 삭제 표시가 있는 수식의 처리도 해당 읽기 경로를 따른다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 14개 TS 문서를 모두 쟀다. 8 개 문서에 수식이 있다. 지우지 않은 수식 683 개(OMML 657 · 수식 개체 26) 가운데 135 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 119 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 62 개 가운데 49 개(79.0%)가 수식에만 나온다(38314-j00.docx 는 수식 505 개, 식별자 7 개 가운데 7 개). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History · ASN.1 정의 절)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다(§3.6). 수식 글은 청크 본문에만 든다 |

---

### 2.7 TS별 특성 요약

| TS | 주요 특성 | 임베딩 고려사항 |
| --- | --- | --- |
| **37.324** | SDAP 프로토콜. 짧은 섹션 위주 | 토큰 적음 |
| **38.300** | NR 전체 아키텍처. Figure 비중 최대 | Figure 캡션 추출이 중요. 테이블 텍스트 적음 |
| **38.304** | Idle/Inactive 모드 절차 | 절차 설명 중심 |
| **38.305** | UE Positioning. 깊은 계층(L7), Figure 다수 | Heading 7 사용. 측위 알고리즘 설명 |
| **38.306** | UE Capability. 테이블 다수 (대부분 capability 정의) | 테이블 비중 극히 높음. 본문 적음 |
| **38.314** | L2 측정. 수식 비중 최대 (505 개) | 수식 글과 주변 텍스트를 함께 보존 (§2.6.4) |
| **38.321** | MAC 프로토콜. 초대형 1개(SL Grant). Figure 다수 | 절차 + 테이블 혼합 |
| **38.322** | RLC 프로토콜 | 깔끔한 구조 |
| **38.323** | PDCP 프로토콜 | 깔끔한 구조 |
| **38.331** | **RRC 프로토콜. 최대 TS. ASN.1 정의 섹션 다수 제외 필요** | ASN.1 제외 후에도 토큰 최대. 절차 설명이 핵심 |
| **38.340** | BAP 프로토콜 | IAB backhaul 전용 |
| **38.351** | SLAP 사이드링크 | 소규모 |
| **38.355** | SLPP 사이드링크 포지셔닝. ASN.1 정의 섹션 다수 제외 필요 | 테이블 다수 (capability 정의 포함) |
| **38.391** | Ambient IoT MAC | 소규모, 수식 40 개 |

> spec별 Figure 수, 테이블 수, ASN.1 정의 섹션 수 등 정량 분포는 Appendix A 참조. 수식 수는 §2.6.4.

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
| [P7-V06] 미만 (전체의 대부분) | 1 Section = 1 Chunk |
| **[P7-V06] 이상 ([P7-V04]개)** | **분할 필수** (3.1.3 참조) |

### 3.1.3 초대형 섹션 분할 전략

[P7-V06]+ 토큰 섹션 [P7-V04]개에 대한 분할 전략:

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 분할 시 조각 크기 | [P7-V07] 토큰 | 임베딩 모델 최대 입력 길이에 따라 조정 가능 |
| 오버랩 | [P7-V08] 토큰 | 분할 시 문맥 유지용. 구현 실험에 따라 조정 가능 |

> 초대형 섹션 분할 시에도 원본 sectionId는 유지한다. chunkId로 분할 조각을 구분한다.
>

---

### 3.2 청크 크기 제한

| 항목 | 값 | 적용 범위 | 비고 |
| --- | --- | --- | --- |
| 최소 청크 | [P7-V09] 토큰 | 모든 청크 | 미만 시 병합 검토 대상 (3.9.1 참조) |
| **분할 임계값** | **[P7-V06] 토큰** | **Section 단위 판정** | **이 값 초과 Section만 분할 대상. 구현 실험에 따라 조정 가능** |
| 분할 시 조각 크기 | [P7-V07] 토큰 | 분할된 청크 | 초대형 섹션 분할 시 각 조각의 목표 크기 |
| 오버랩 | [P7-V08] 토큰 | 분할된 청크 간 | 문맥 유지용 |
| HARD_MAX (절대 상한) | [P7-V12] 토큰 | 모든 청크 | 단일 paragraph가 HARD_MAX 초과 시 행(row) 또는 문자 단위로 강제 split. 임베딩 모델 변경 시 조정 가능 |

> **HARD_MAX 도입 배경**: 임베딩 모델 입력 한계를 초과하는 거대 paragraph(다수 행 표 등)는 paragraph 단위 분할만으로 처리 불가. HARD_MAX를 절대 상한으로 두고 초과 시 행/문자 단위 강제 split을 적용한다. 값은 [P7-V12] 참조. 임베딩 모델 변경 시 재검증 필수.

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-3 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | 청크 고유 ID | "38.331-5.3.5.3-001" | 조회/업데이트 | - |
| **sectionId** | String | Section 고유 ID (KG 연결 키) | "38.331-5.3.5.3" | **KG 연결** | Section.sectionId |
| **specNumber** | String | TS 번호 | "38.331" | 필터링 | Spec.specNumber |
| **sectionNumber** | String | Section 번호 | "5.3.5.3" | 필터링/정렬 | Section.sectionNumber |
| **sectionTitle** | String | Section 제목 | "Reception of an RRCReconfiguration by the UE" | 결과 표시 | Section.title |
| **level** | Integer | Section 깊이 (Heading 레벨) | 4 | 필터링 | Section.level |
| **parentSectionId** | String | 부모 Section ID | "38.331-5.3.5" | 계층 탐색 | Section → parentSection |
| **tokenCount** | Integer | 청크 토큰 수 (len(text)//4 추정) | 510 | 크기 판별 | - |
| **chunkIndex** | Integer | 청크 순서 (분할 시) | 1 | 참조용 | - |
| **totalChunks** | Integer | 해당 Section의 총 청크 수 | 1 | 분할 여부 판별 | - |
| **text** | String | 청크 본문 텍스트 (임베딩 대상) | "프로토콜 설명용 예시" | **시맨틱 검색** | - |

> **chunkId 생성 규칙**: `{sectionId}-{chunkIndex:03d}`
> - 분할 없는 경우: `38.331-5.3.5.3-001`
> - 분할된 경우: `38.321-5.22.1.1-001`, `38.321-5.22.1.1-002`, ...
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

sectionId: "38.331-5.3.5.3"   ──────→   (Section {sectionId: "38.331-5.3.5.3"})
specNumber: "38.331"                              │
sectionNumber: "5.3.5.3"                          ├── :belongsToSpec → (Spec {specNumber: "38.331"})
sectionTitle: "Reception..."                      ├── :hasSubSection → (Section ×N)
level: 4                                          ├── :parentSection → (Section "38.331-5.3.5")
parentSectionId: "38.331-5.3.5"                   ├── :referencesSection → (Section ×M)
chunkIndex: 1                                     ├── :containsTable → (TSTable ×K)
totalChunks: 1                                    └── :containsFigure → (TSFigure ×J)
```

---

### 3.5 저장 예시

### 3.5.1 일반 Section (분할 없음)

38.321 Section 5.4.4 "Scheduling Request" (~800 토큰):

```json
{
  "chunkId": "38.321-5.4.4-001",
  "sectionId": "38.321-5.4.4",
  "specNumber": "38.321",
  "sectionNumber": "5.4.4",
  "sectionTitle": "Scheduling Request",
  "level": 3,
  "parentSectionId": "38.321-5.4",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative scheduling request text>"
}
```

### 3.5.2 초대형 Section (분할)

38.321 Section 5.22.1.1 "SL Grant reception and SCI transmission" (대표 초대형 Section, 토큰 — Appendix A):

모든 청크의 메타데이터:

```json
{
  "chunkId": "38.321-5.22.1.1-005",
  "sectionId": "38.321-5.22.1.1",
  "specNumber": "38.321",
  "sectionNumber": "5.22.1.1",
  "sectionTitle": "SL Grant reception and SCI transmission",
  "level": 4,
  "parentSectionId": "38.321-5.22.1",
  "chunkIndex": 5,
  "totalChunks": 12,
  "text": "..."
}
```

### 3.5.3 극소형 Section

37.324 Section 5.1 "General" (~50 토큰):

```json
{
  "chunkId": "37.324-5.1-001",
  "sectionId": "37.324-5.1",
  "specNumber": "37.324",
  "sectionNumber": "5.1",
  "sectionTitle": "General",
  "level": 2,
  "parentSectionId": "37.324-5",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative service data adaptation text>"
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

> 청크 대상 섹션 수 = parsed Section − Void [P7-V02] − 컨테이너 [P7-V03] = [P7-V05의 분할 전 base]. 초대형 [P7-V04] Section 분할 시 Giant split 추가 청크 발생.
> 총 청크 수 [P7-V05]는 Appendix A 참조. Phase-10/11 증분 후 갱신값도 함께.
>

---

### 3.8 Qdrant 컬렉션 설계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 컬렉션 이름 | Phase-7 TS Section VDB (WG prefix) | Phase-6 TDoc VDB와 별도 |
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
| **trade-off** | 대부분은 totalChunks=1이므로 활용도 낮음. 하지만 초대형 [P7-V04]개 Section에서 핵심적 |

### 3.9.4 ASN.1 정의 섹션 제외 → Section 단위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 정의 섹션 [P7-V10]개(38.331: 760 + 38.355: 76)를 Section 단위로 일괄 제외. PL 문단만 필터링하지 않음 |
| **근거** | ASN.1 정의 섹션은 본문 전체가 PL 코드이며, Normal 문단도 ASN.1 주석(코멘트)인 경우가 많음. Section 단위 제외가 깔끔 |
| **trade-off** | ASN.1 정의 내 자연어 주석(있을 경우)도 함께 제외됨 |
| **대안** | ASN.1 주석만 추출하여 별도 청크 → 복잡도 대비 가치 낮음 |

### 3.9.5 Qdrant 단일 컬렉션 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 대상 TS 목록(§2.1)을 하나의 컬렉션에 저장 |
| **근거** | [P7-V05] 포인트로 작은 규모. TS별 분리는 관리 복잡도만 증가 |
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
| 범위 | §2.1 TS 전체 |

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
| 1-1 | "RRC connection establishment" | 38.331-5.3.3 하위 | Recall@10 |
| 1-2 | "MAC random access procedure" | 38.321-5.1 하위 | Recall@10 |
| 1-3 | "RLC AM mode retransmission" | 38.322-5.2.3 하위 | Recall@10 |
| 1-4 | "DRX operation" | 38.321-5.7 하위 | Recall@10 |
| 1-5 | "measurement configuration" | 38.331-5.5 하위 | Recall@10 |
| 1-6 | "NR architecture overview" | 38.300-4 하위 | Recall@10 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색 (Vector + 메타 필터)

| # | 테스트 질문 | 필터 | 기대 Section | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "handover" | specNumber=38.331 | 38.331-5.3.5.4 하위 | Recall@5 |
| 2-2 | "scheduling request" | specNumber=38.321 | 38.321-5.4.4 하위 | Recall@5 |
| 2-3 | "positioning" | specNumber=38.305 | 38.305 관련 Section | Recall@5 |
| 2-4 | "QoS flow" | specNumber=38.323 | 38.323-5.8 하위 | Recall@5 |

### 시나리오 3: Section 계층 탐색 + 본문 검색 (KG → Vector)

> 의존성: Phase-3 Neo4j 인스턴스 연동 완료 후 테스트 가능
>

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 3-1 | KG에서 38.331-5.3 하위 Section 조회 → Vector에서 각 본문 반환 | 5.3.1~5.3.14 하위 본문 반환 | 100% 매핑 |
| 3-2 | KG에서 38.321-5 하위 Section 조회 → Vector에서 각 본문 반환 | 5.1~5.25 하위 본문 반환 | 100% 매핑 |
| 3-3 | KG에서 38.300-4 하위 L2 Section 조회 → Vector에서 각 본문 반환 | 4.1~4.6 하위 본문 반환 | 100% 매핑 |

### 시나리오 4: TS 간 참조 기반 연관 검색 (KG → Vector)

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | KG에서 38.331-5.3.5.3 → referencesSection 조회 → Vector에서 본문 반환 | 참조 대상 38.321 등 Section 반환 | 관련성 확인 |
| 4-2 | KG에서 38.300-4.2.2 → referencedBySection 조회 → Vector에서 본문 반환 | 역참조 Section 본문 반환 | 관련성 확인 |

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

| # | 테스트 질문 | 기대 Section | 성공 기준 | 측정 결과 |
| --- | --- | --- | --- | --- |
| 7-1 (원본) | "핸드오버 절차" (한국어) | 38.331-5.3.5.4 하위 | Recall@10 | FAIL — 임베딩 모델 한국어 cross-lingual 취약 (Appendix A P7-V11 비고 참조) |
| 7-1 (회피) | "handover procedure" (영문) | 38.331-5.3.5.4 하위 | Recall@10 | PASS — 회피 쿼리로 P7-V11 반영 |
| 7-2 (원본) | "불연속 수신" (한국어) | 38.321-5.7 하위 | Recall@10 | FAIL — 동일 사유 |
| 7-2 (회피) | "discontinuous reception" (영문) | 38.321-5.7 하위 | Recall@10 | PASS — 회피 쿼리로 P7-V11 반영 |
| 7-3 | "how UE establishes connection" | 38.331-5.3.3 하위 | Recall@10 | PASS |
| 7-4 | "bearer setup during handover" | 38.331 RRC Reconfiguration 관련 | Recall@10 | PASS |

> **언어별 평가 조건**: P7-V11의 초기 42/42는 두 한국어 질문을 영문으로 대체한 실행이며, 당시 원본 질문 결과는 40/42로 기록됐다. 현재 저장된 2026-06-11 실행에서도 7-1·7-2의 검색문은 각각 `RRC reconfiguration handover mobility connected mode`, `discontinuous reception DRX sleep mode power saving`이다. 원본 한국어 질문과 영문 대체 질문의 평가를 구분하며, 향후 결과를 먼저 가정하거나 점수에 맞춰 질문을 바꾸지 않는다.

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.331" | "RRC" | 38.331 Section만 반환 | 100% 필터 정확성 |
| F-2 | specNumber="38.321" | "MAC" | 38.321 Section만 반환 | 100% 필터 정확성 |
| F-3 | level=1 | "protocol" | Level 1 Section만 반환 | 100% 필터 정확성 |
| F-4 | specNumber="38.305" | "positioning" | 38.305 Section만 반환 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the UE shall" | 다수 Section 반환 (노이즈) | 노이즈 수준 확인 |
| E-3 | TS 번호 자체 "38.331" | 관련 Section 반환 여부 | 검색 동작 확인 |
| E-4 | 긴 자연어 쿼리 "In NR, how does the UE perform handover from source to target cell?" | 38.331-5.3.5.4 하위 반환 | Recall@10 |
| E-5 | 초대형 섹션 분할 청크 검색 "SL grant reception SCI" | 38.321-5.22.1.1 분할 청크 중 관련 청크 반환 | 관련 chunkIndex 확인 |
| E-6 | ASN.1 정의명 검색 "RRCReconfiguration" | ASN.1 제외되었으므로, 절차 설명 Section(5.3.5.3 등)이 반환되어야 함 | 관련 절차 Section 반환 |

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
=== Phase-7 TS Vector DB 검증 결과 (RAN2) ===

[요약]
- 총 테스트 케이스: (§4.10 목록 참조)
- 통과: X개 (X%)
- 실패: X개 (X%)
- CQ PASS율 실측: [P7-V11] (한국어 질의 회피의 경위와 지금 공간 실측은 Appendix A P7-V11 · step3_validation.md)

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
| **HW/SW 엔지니어** | 프로토콜 구현을 위한 절차 상세 확인 | "RRC connection setup 절차는?" |
| **표준화 엔지니어** | TS 본문과 Tdoc 제안 간 비교 | "이 Section 내용에 관련된 Tdoc 제안은?" |
| **전략/기획** | 기술 영역별 규격 현황 파악 | "핸드오버 관련 규격을 요약해줘" |
| **IP/특허** | 특허 클레임 대응 TS 조항 확인 | "DRX 타이머 관련 구체적 동작 절차는?" |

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
| LLM-001 | HW/SW | "MAC random access 절차를 설명해줘" | 38.321-5.1 하위 | "UE는 RA preamble 전송, RAR 수신..." |
| LLM-002 | HW/SW | "RRC Reconfiguration 수신 시 UE 동작은?" | 38.331-5.3.5.3 | "UE는 reconfiguration 메시지 수신 후..." |
| LLM-003 | IP/특허 | "DRX 타이머 동작 절차는?" | 38.321-5.7 하위 | "UE는 onDurationTimer, drx-InactivityTimer..." |
| LLM-004 | 전략/기획 | "NR 프로토콜 스택 구조를 요약해줘" | 38.300-4 하위 | "User plane: SDAP/PDCP/RLC/MAC/PHY..." |
| LLM-005 | HW/SW | "핸드오버 절차를 설명해줘" (한국어) | 38.331-5.3.5.4 하위 | "source cell에서 target cell로 handover..." |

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
> Phase 2~3 (Phase-3 필요): 시나리오 3·4·6 + K
> Phase 4 (Phase-6 필요): 시나리오 5
> Phase 5 (LLM 답변): LLM 답변 품질
> Phase 6 (리포트): 검증 결과 종합
>

---

### 4.11 설계 결정 노트

### 4.11.1 Phase 분리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 검증을 6개 Phase로 분리하여 의존성에 따라 단계적 실행 |
| **근거** | Phase-7 단독으로 Phase 1 테스트를 먼저 실행할 수 있음. KG/Phase-6 연동 완료를 기다리지 않아도 핵심 기능 검증 가능 |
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
> 수치 변경 시 이 테이블만 수정한다.
> 구현 완료 후 실측값으로 갱신한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P7-V01 | 전체 섹션 수 (파서 인식 기준) | 3,870 | parsed 2,992 + ASN.1 836 + Foreword/Ref/CH 42. 사전스캔 3,875 대비 -5 (`.6` 등 비표준 Heading 미인식) |
| P7-V02 | Void 섹션 수 | 45 | contains 매칭 (title + body "void"). 사전스캔 42 → body void 3건 추가 감지 |
| P7-V03 | 컨테이너 섹션 수 | 660 | body+table 모두 0자 (Void/ASN.1 제외 후) |
| P7-V04 | 초대형 섹션 수 (10K+) | 12 | table cell text 포함 기준. 사전스캔 4 → 테이블 텍스트 포함 시 증가 (38.306: 8, 38.321: 1, 38.331: 3) |
| P7-V05 | 총 청크 수 | 2,451 | Qdrant 적재 포인트 수. 재측정 (이전 2,315 = Phase 10/11 증분 시점, +136). 초기 2,314 |
| P7-V06 | 분할 임계값 | 10,000 토큰 | §3.2. 이 값 초과 Section만 분할 대상 |
| P7-V07 | 분할 시 조각 크기 | 2,000 토큰 | §3.1.3. 임베딩 모델에 따라 조정 가능 |
| P7-V08 | 오버랩 | 100 토큰 | §3.1.3. 분할 시 문맥 유지용 |
| P7-V09 | 최소 청크 | 50 토큰 | §3.2. 미만 시 병합 검토 |
| P7-V10 | ASN.1 정의 섹션 수 | 836 | 38.331: 760 + 38.355: 76. 대시 접두사 Heading. 사전스캔 760 → 38.355 추가 발견 |
| P7-V11 | 초기 CQ PASS율 | **42/42 (100%, 2건 영문 대체)** | 원본 한국어 질문 7-1·7-2의 당시 결과는 40/42(95%, FAIL 2건)였다. 이후 두 질문의 search_query를 영문으로 바꾼 실행이 42/42를 기록했다. 당시 문서는 이전 원격 공간(`openai/text-embedding-3-small`)의 언어 차이로 해석했다. 로컬 모델 이관은 별도 실행 조건이며, 원본 한국어 질문의 성과는 원본 질의 실행으로 확인한다. 저장된 2026-06-11 결과 및 검색문은 §4.3과 검증 안내를 함께 본다 |
| P7-V12 | HARD_MAX (절대 상한) | 6,500 토큰 | §3.2. 임베딩 모델 한계(8,192) 기반 안전 마진. 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |
| P7-V13 | ASN.1 IE 본문 별도 컬렉션 | `ran2_ts_asn1_chunks` 2,365 chunks | 38.331/38.355 ASN.1 IE SEQUENCE/CHOICE 정의를 main `ts_sections`에서 EXCLUDE 후 별도 컬렉션으로 적재 (`docs/tsg/build/standards/extraction_policy.md` §1.3). 검색 시 IE 구조 질의는 이 컬렉션을 함께 조회 |
| P7-V14 | IE field descriptions 별도 컬렉션 | `ran2_ts_ie_descriptions` 723 chunks (38.331 693 + 38.355 30, 100% 커버리지) | 초기 strict 정규식 (`[A-Z][a-zA-Z0-9]{2,}(?:-[A-Z]...)`)은 짧은 IE 이름(SIB1~27, MIB, BWP, NR, S-NSSAI)과 hyphen-prefix IE(SL-BWP-Config, UE-CapabilityRAT-Request)를 놓쳐 90% 커버리지. 정정: audit와 동일 permissive 패턴 (`[A-Z][A-Za-z0-9\-]+`) + ENGLISH_BLACKLIST 필터로 100% 검색 (`scripts/tsg/RAN/formal/common/phase-7/p1_1b_extract_ie_descriptions.py`). 정책 근거 `docs/tsg/build/standards/extraction_policy.md` §1.1 카테고리 B |
| P7-V15 | Capability 행 단위 별도 컬렉션 | `ran2_ts_capabilities` 1,716 rows | RAN2 38.306 capability 표 행을 단위 chunk로 분해 (`extraction_policy.md` §1.1 카테고리 C). 38.306 §4.2.7.x/§5.4/§5.6 등의 표에서 `<feature> Indicates whether the UE supports …` 패턴으로 행 추출 (`scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py`) |
