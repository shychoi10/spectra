> 구현·측정 상태: 아래 설계와 Appendix A의 고정 수치는 현재 구현·산출물과 일부 다르다. 현재 파서는 어림 10K 미만에도 실제 인코더 상한 분할을 적용한다. 디스크 최신판 17,481청크와 Qdrant 최신판 17,481포인트, 추가 계획 11,111청크와 Qdrant 과거 release 11,111포인트는 ID 차이 0이고 본문·payload도 일치한다. Phase-3 release-aware 절 ID와의 직접 일치는 0개다. 로컬 공간의 저장 CQ 결과는 3/5 PASS이며 실제 답변 생성 검증이 아니다. [현재 집계](../README.md), [검증 출처](../step3_validation.md)를 참조한다.

# phase-7: TS Section VectorDB Construction (RAN4)

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-3 | TS Section 구조, Table/Figure 메타데이터 | Section **본문 텍스트** 검색 불가 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | **TS 규격** 원문 검색 불가 |
| **Phase-7** | **TS Section 본문 텍스트** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| TS 섹션 번호로 KG 탐색 | TS 섹션 본문 내용으로 검색 |
| Phase-3 구조 기반 계층 탐색 | "operating bands" → 관련 섹션 시맨틱 검색 |
| CR이 수정한 Section 식별 | 수정된 Section의 실제 본문 검색 |

### 0.3 전체 아키텍처

```
┌──────────────────────────────────────────────┐
│                  사용자 질문                  │
└──────────────────────────────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌────────────────┐        ┌─────────────────┐
│ Neo4j Phase-3  │        │ Qdrant Phase-7  │
│ Section 구조   │        │ Section 본문    │
│ Neo4j    │        │ ran4_ts_sections│
└────────────────┘        └─────────────────┘
        │ sectionId          │ sectionId
        └────────┬───────────┘
                 ▼
          통합 답변 생성
```

### 0.4 전제 조건

> Phase-3 TS 구조 KG가 필수.
> - Phase-3 Section 노드의 sectionId가 Vector DB 연결 키
> - Phase-3의 HAS_SECTION(Spec → 최상위 절) · HAS_SUB_SECTION 관계로 계층 탐색 → 본문 검색 연동

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-3 Section KG | 필수 | sectionId 연결 키, 계층 탐색 |
| Phase-4 CR KG | **CR→Section 시나리오 전용 필수** (그 외 선택) | CR→Section 변경 추적 시나리오 |
| Phase-6 TDoc VDB | **시나리오 5 전용 필수** (그 외 선택) | Cross-DB 검색 시나리오 (Tdoc ↔ TS) |

**R-J7 "선택" 표기 해석 규칙**:

- "선택"은 **전체 Phase-7 파이프라인 관점**에서 해당 의존 대상 없이도 Phase-7의 TS VDB 구축 자체는 가능하다는 뜻.
- 개별 시나리오 실행 가능 여부 기준으로는 다음이 성립:
  - 시나리오 1~4 (TS 단독 검색, Section 계층 탐색): Phase-3만 필요.
  - 시나리오 5 (Cross-DB Tdoc↔TS): Phase-6 **필수**. Phase-6 미구축 시 해당 시나리오 **작동 불가**(단순 성능 저하가 아님).
  - CR→Section 시나리오: Phase-4 **필수**. 미구축 시 해당 시나리오 작동 불가.
- 따라서 "선택"은 "전체 파이프라인 선택"이지 "해당 시나리오 선택"이 아니다.

### 0.6 Phase-6과의 관계

| 구분 | Phase-6 (TDoc VDB) | Phase-7 (TS VDB) |
| --- | --- | --- |
| 대상 | 회의 기고문 | TS 규격 문서 |
| 검색 | "FR2 관련 제안?" | "FR2 operating bands 규정?" |
| 연결 키 | tdocNumber | sectionId |
| 규모 | [Phase-6 기준 수치](../../phase-6/design-spec/tdoc_vectordb_specs%28Tdoc%29.md#appendix-a-기준-수치) | [P7-V06] |

### 0.7 RAN4 고유 특성

| 특성 | RAN4 | 영향 |
| --- | --- | --- |
| TS 수 | [P7-V01] 참조 | 대규모 |
| 섹션 수 | [P7-V02] | 대규모 |
| 청크 수 | [P7-V05] | 대규모 |
| 다중 파트 | **38.101-1(7파일), 38.133(21파일)** | 병합 파싱 필요 |
| ASN.1 | **없음** | RF 도메인, ASN.1 없음 |
| 도메인 | **RF/EMC/Antenna** | RF/EMC 기술 용어 |
| 테이블 밀도 | **높음** | 밴드 요구사항 테이블 중심 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS Section 본문 시맨틱 검색 |
| 타겟 사용자 | 표준화 엔지니어, HW/SW 엔지니어 |
| **대상 범위** | **RAN4 TS 전체 ([P7-V01] 참조, RF/EMC/Antenna)** |

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 니즈 | 예시 질문 |
| --- | --- | --- |
| 표준화 엔지니어 | 규격 조항 빠르게 찾기 | "maximum output power 요구사항은?" |
| HW/SW 엔지니어 | 구현 시 참조 규격 검색 | "FR2 OTA 테스트 조건은?" |
| 전략/기획 | 규격 변경 이력 추적 | "RRM 측정 요구사항 변경 이력" |

---

### 1.3 검색 시나리오

### 시나리오 1: 기술 키워드로 TS 본문 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "maximum output power requirements" | 38.101-1, 38.104의 관련 섹션 반환 |
| "RRM measurement procedure" | 38.133의 측정 절차 섹션 반환 |

### 시나리오 2: TS 번호 + 기술 키워드 조합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.101-1에서 operating bands" | specNumber=38.101-1 필터 + 시맨틱 검색 |
| "38.133에서 timing requirements" | specNumber=38.133 필터 + 시맨틱 검색 |

### 시나리오 3: Section 계층 탐색 + 본문 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.104-5의 하위 섹션 내용" | KG에서 하위 섹션 조회 → 각 본문 반환 |

### 시나리오 4: TS 간 참조 기반 연관 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.101-1에서 참조하는 38.104 섹션" | KG 참조 관계 → 해당 본문 반환 |

### 시나리오 5: Tdoc ↔ TS 교차 검색 (Cross-DB)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR2 관련 Tdoc 제안과 유사한 TS 규정" | Phase-6 → Phase-7 교차 검색 |

### 시나리오 6: CR → TS 변경 Section 본문 조회

| 질문 예시 | 기대 결과 |
| --- | --- |
| "CR이 수정한 38.101-1 Section 5 본문" | KG CR→Section → 본문 반환 |

### 시나리오 7: 시맨틱 검색 (유사 의미)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "RF 송신 요구사항" | "transmitter requirements", "output power" 등 포함 섹션 반환 |
| "OTA 측정 방법" | "over-the-air", "radiated" 등 포함 섹션 반환 |

---

### 1.4 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 |
| --- | --- |
| Section 본문 텍스트 | Heading 기반 섹션별 본문 |
| 테이블 텍스트 | 셀 텍스트 추출 (밴드 요구사항 테이블 다수) |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 포함 (§2.6.1) |
| Figure 캡션 | 이미지 자체는 제외 |

### 제외 (Out of Scope)

| 항목 | 이유 |
| --- | --- |
| Foreword, Scope, References | 메타 섹션 |
| Change History | KG에서 관리 |
| Void 섹션 | "void", "not used" |
| 컨테이너 섹션 | 본문 없이 하위만 있는 섹션 |
| Cover page | 메타데이터 |

---

### 1.5 KG 연동 패턴

| 패턴 | 설명 | 예시 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 구조 조회 | "output power" → 섹션 → 상위 계층 |
| KG → Vector | 구조 탐색 후 본문 검색 | Section 38.101-1-5 → 본문 반환 |
| KG → Vector → KG | CR→Section→본문 | CR이 수정한 Section 본문 조회 |

---

### 1.6 설계 결정

### 1.6.1 다중 파트 DOCX 병합 (RAN4 고유)

| 항목 | 내용 |
| --- | --- |
| **결정** | 38.101-1(7파일), 38.133(21파일) 등 다중 파트를 순서대로 파싱하여 단일 TS 섹션으로 합산 |
| **근거** | 3GPP 대형 TS는 파트별로 분할 배포되나 논리적으로 단일 문서 |
| **구현** | `parse_ts_document(spec_number, docx_paths)` 가 cover 를 뺀 파트 전부를 문서 하나로 파싱한다. 제목 순서(`HeadingSequence`)를 파트 사이에 이어 가고, 파트마다 다시 나온 절 식별자는 `-dupN` 으로 가른 뒤, 계층은 문서 전체에서 한 번 세운다 |

### 1.6.2 ASN.1 제외 불필요 (RAN4 고유)

| 항목 | 내용 |
| --- | --- |
| **결정** | ASN.1 제외 로직 존재하나 RAN4에서 매칭 0건 |
| **근거** | RAN4는 RF/EMC 도메인 — ASN.1 정의 없음 (RAN2 38.331 은 760개) |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서 (TS 목록)

파일 수는 초기 입력 스냅샷의 기록이며, 제목 영역은 보존 Rel-19 DOCX 표지와 대조했다. 현행 입력 선택은 §2.2를 따른다.

| TS | 제목 영역 | 파일 수 | 섹션 수 |
| --- | --- | --- | --- |
| 38.101-1 | FR1 UE TX/RX | 7 (다중 파트) | 대형 |
| 38.101-2 | FR2 UE TX/RX | 1 | |
| 38.101-3 | Range 1/2 interworking UE RF | 3 (다중 파트) | |
| 38.101-4 | Performance | 3 (다중 파트) | |
| 38.101-5 | NTN UE | 1 | |
| 38.104 | BS TX/RX | 1 | |
| 38.106 | NR Repeater RF | 1 | |
| 38.108 | Satellite Access Node RF | 1 | |
| 38.113 | BS EMC | 1 | |
| 38.114 | Repeater EMC | 1 | |
| 38.115-1/2 | Repeater 적합성 시험 | 각 1 | |
| 38.124 | Mobile terminal·ancillary EMC | 1 | |
| 38.133 | RRM | 21 (다중 파트) | 대형 |
| 38.141-1/2 | BS 적합성 | 각 1 | |
| 38.151~195 | MIMO OTA·TRP/TRS·A-GNSS·IAB·Satellite Access Node·Ambient IoT | 각 1 | |
| 38.307 | Release-independent frequency band UE | 1 | |

### 2.2 데이터 경로

- 입력: `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-*` 중 본문이 있는 최신 Release. `ts_release_slots.latest_release`가 대응 `derived` DOCX도 함께 비교하고 같은 파일명은 source를 우선한다. `ontology/input`의 임시 수신 사본은 최신판 선택에 사용하지 않는다. 현행 대상 28종에는 38.195도 포함된다.
- 출력: TS 파싱 출력 디렉토리 (Spec번호별 `chunks.json`)

---

### 2.3 섹션 분류

| 분류 | 정의 | 처리 |
| --- | --- | --- |
| 정상 섹션 | 본문 텍스트 있음 | ✅ 청크 생성 |
| Void 섹션 | "void", "not used" | ❌ 제외 (Void+컨테이너 합계 [P7-V03]) |
| 컨테이너 섹션 | 본문 없이 하위만 있음 | ❌ 제외 (Void+컨테이너 합계 [P7-V03]) |
| 거대 섹션 | 10K+ 토큰 | 분할 |

### 2.4 토큰 분포

섹션은 짧은 정의/참조부터 테이블 포함 대형 섹션까지 길이가 분포한다. [P7-V08] 임베딩 한계 기반 임계값 ([P7-V04] 거대 섹션)은 분할 대상. 구간별 분포는 Appendix A 참조.

---

## Step-3 저장 구조

---

### 3.1 청킹 전략

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 기본 단위 | Section = Chunk | Heading 기반 |
| 분할 임계값 | 10,000 토큰 | 초과 시 분할 |
| 분할 조각 크기 | 2,000 토큰 | 목표 |
| 오버랩 | 100 토큰 | 문맥 유지 |
| 최소 청크 | 50 토큰 | 미만 시 병합 검토 |

---

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | 청크 ID | 38.101-1-5-001 |
| sectionId | String | KG 연결 키 | 38.101-1-5 |
| specNumber | String | TS 번호 | 38.101-1 |
| sectionNumber | String | 섹션 번호 | 5 |
| sectionTitle | String | 섹션 제목 | <절 제목> |
| level | Integer | Heading 레벨 | 1 |
| parentSectionId | String | 상위 섹션 | 38.101-1-4 |
| tokenCount | Integer | 토큰 수 | 450 |
| chunkIndex | Integer | 청크 인덱스 | 1 |
| totalChunks | Integer | 해당 섹션 총 청크 | 1 |

> chunkId: `{sectionId}-{chunkIndex:03d}`
> sectionId: Phase-3 KG Section 노드와 동일 식별자

---

### 3.3 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TS Section VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 인덱스 | specNumber, sectionId |

---

### 3.4 KG 연결

```
[Qdrant 청크]                      [Neo4j KG]
sectionId: "38.101-1-5" ──────→ (Section {sectionId: "38.101-1-5"})
specNumber: "38.101-1"                    │
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          └── :MODIFIED_BY_CR ← (CR)
```

---

## Step-4 검증

---

### 4.1 성공 기준

| 기준 | 목표 |
| --- | --- |
| Recall@10 | ≥80% (4/5 이상) |
| 메타데이터 정확성 | 100% |
| KG 연결 키 매칭 | 100% (sectionId) |

---

### 4.2 CQ (Neo4j KG 기반 독립 설계)

| # | 시나리오 | 검색 쿼리 | expected | selection_method |
| --- | --- | --- | --- | --- |
| 001 | 기술키워드 | operating bands channel arrangement | 38.101-1-5, 38.104-5 | Neo4j: sectionTitle CONTAINS 'Operating bands' |
| 002 | 기술키워드 | RRM measurement procedure | 38.133-9 | Neo4j: sectionTitle CONTAINS 'Measurement Procedure' |
| 003 | 기술키워드 | BS conducted transmitter | 38.141-1-6 | Neo4j: sectionTitle CONTAINS 'Conducted transmitter' |
| 004 | 기술키워드 | OTA extreme test methods | 38.176-2-B.7, B.4, B.5 | Neo4j: sectionTitle CONTAINS 'extreme' OR 'Vibration' |
| 005 | 기술키워드 | NR timing requirements | 38.133-7 | Neo4j: sectionTitle = 'Timing' |

**순환검증 방지**: expected는 Neo4j sectionTitle 기반 독립 선정 (교훈 29).

---

### 4.3 실측 검증 결과

실측 종합 결과: [P7-V07]

---

## Step-2 데이터 소스 상세

---

### 2.1 대상 TS 상세

파일 수·제외 상태는 초기 스냅샷이다. 현행 선택 대상은 앞의 §2.2를 따르며, 규격 설명은 보존 Rel-19 표지와 대조했다.

| TS | 제목 | 파일 수 | 도메인 | 비고 |
| --- | --- | --- | --- | --- |
| 38.101-1 | NR UE Radio TX/RX (FR1) | 7 | RF | 다중 파트 (cover + 6 part) |
| 38.101-2 | NR UE Radio TX/RX (FR2) | 1 | RF | |
| 38.101-3 | NR UE RF: Range 1/2 interworking | 3 | RF | 다중 파트 |
| 38.101-4 | NR UE Performance | 3 | Performance | 다중 파트 |
| 38.101-5 | NR UE Radio TX/RX (NTN) | 1 | NTN | |
| 38.104 | NR BS Radio TX/RX | 1 | RF (BS) | |
| 38.106 | NR Repeater RF | 1 | RF | |
| 38.108 | Satellite Access Node RF | 1 | RF | |
| 38.113 | BS EMC | 1 | EMC | |
| 38.114 | Repeater EMC | 1 | EMC | |
| 38.115-1 | Repeater 적합성 시험: Conducted | 1 | Repeater 시험 | |
| 38.115-2 | Repeater 적합성 시험: Radiated | 1 | Repeater 시험 | |
| 38.124 | Mobile terminal·ancillary EMC | 1 | EMC | |
| 38.133 | NR RRM 요구사항 | 21 | RRM | 가장 큰 다중 파트 |
| 38.141-1 | BS 적합성 시험 (Conducted) | 1 | 시험 | |
| 38.141-2 | BS 적합성 시험 (Radiated) | 1 | 시험 | |
| 38.151 | UE MIMO OTA | 1 | OTA | |
| 38.161 | UE TRP/TRS: Range 1 standalone/interworking | 1 | UE | |
| 38.171 | A-GNSS 지원 요구사항 | 1 | 위치측정 | |
| 38.174 | IAB | 1 | IAB | |
| 38.175 | IAB EMC | 1 | IAB | |
| 38.176-1 | IAB Conducted | 1 | IAB 시험 | |
| 38.176-2 | IAB Radiated/OTA | 1 | IAB 시험 | |
| 38.181 | Satellite Access Node 적합성 시험 | 1 | Satellite Access Node 시험 | |
| 38.191 | Ambient IoT device RF | 1 | Ambient IoT | |
| 38.194 | Ambient IoT BS/CW node RF | 1 | Ambient IoT | |
| 38.307 | Release-independent frequency band UE | 1 | UE | |
| (38.173) | 제외 | (skeleton) | - | 미정상 파일 |
| (38.195) | 제외 | (특수 파일명) | - | RP-260419 형식 |

### 2.2 TS 문서 공통 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| Foreword | 표준 머리말 | ❌ |
| Scope | 범위 | △ (제외 가능) |
| References | 참조 표준 목록 | ❌ |
| Definitions, abbreviations | 정의/약어 | △ (선택) |
| Section 4~N | 본문 (요구사항, 절차) | ✅ |
| Annex | 부록 (시험 케이스, 측정 등) | ✅ |
| Change history | 변경 이력 | ❌ |

### 2.3 섹션 분류 및 처리

| 분류 | 정의 | 처리 |
| --- | --- | --- |
| 정상 섹션 | Heading + 본문 텍스트 | ✅ 청크 생성 |
| Void 섹션 | "void", "not used" 등 | ❌ 제외 |
| 컨테이너 섹션 | 본문 없이 하위 섹션만 있음 | ❌ 제외 |
| 거대 섹션 (10K+) | 토큰 ≥ 10,000 | 분할 ([P7-V04]) |
| ASN.1 섹션 | RAN4에는 없음 | N/A (RF 도메인) |

> 제외 섹션 실측 합계는 [P7-V03]. 정상 섹션(= 총 섹션 − 제외 섹션) 수는 Appendix A 참조.

### 2.4 토큰 분포 (처리 대상 섹션 기준)

처리 대상 섹션은 짧은 정의/표 헤더부터 큰 테이블 포함 섹션까지 길이가 분포한다. [P7-V08] 임베딩 한계 기반 임계값 ([P7-V04] 거대 섹션)은 분할 대상. 구간별 분포는 Appendix A 참조.

### 2.5 RAN4 TS 고유 특성

| 특성 | 설명 |
| --- | --- |
| 다중 파트 DOCX | 38.101-1(7), 38.101-3(3), 38.101-4(3), 38.133(21) — 합산 파싱 필요 |
| 테이블 밀도 | RF 요구사항 테이블 다수 (Maximum output power, EVM, ACLR 등) |
| 밴드 정의 다수 | 38.101-1/2 Section 5에 밴드 테이블 집중 |
| ASN.1 없음 | RF 도메인 — RAN3와 달리 ASN.1 정의 없음 |
| Heading 1~7 | 깊은 계층 구조 |

### 2.6 특수 요소 처리

| 요소 | Vector DB용 |
| --- | --- |
| RF 요구사항 테이블 | 텍스트 추출 (밴드명, 수치 보존) |
| 측정 절차 그림 | 캡션만 |
| 수식 (전력, EVM 계산 등) | 선형 표기 글로 바꿔 제자리에 포함 (§2.6.1) |
| Annex 시험 케이스 | 텍스트 추출 (시험 조건, 한계값) |

표 · 그림 · 수식을 따로 뽑는 렌더링용 파일은 두지 않는다. 파서(`01_parse_ts_sections.py`)는 TS 별 `chunks.json` 과 전체 `parse_summary.json` 만 쓰고, 표 글 · 캡션 · 수식 글은 청크 본문에 들어간다.

### 2.6.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 27개 TS 가운데 22개에 14,523 개. 38.133 이 10,616 개(73.1%)이고, 다음은 38.101-4 565 · 38.101-1 489 · 38.141-2 374 · 38.104 336 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 텍스트로 변환해 절 본문·표 셀·캡션의 해당 위치에 포함한다. 절 제목은 `docx_text.final_text`로 인식하고, 검색 본문·표·캡션은 문서 스타일을 반영하는 `ts_search_renderer`로 읽는다. 삭제 표시가 있는 수식의 처리도 해당 읽기 경로를 따른다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 27개 TS 의 문서 파일 57 개를 모두 쟀다. 48 개 문서에 수식이 있다. 지우지 않은 수식 14,523 개(OMML 8,009 · 수식 개체 6,514) 가운데 12,703 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 5,072 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 2,036 개 가운데 1,273 개(62.5%)가 수식에만 나온다(38133-j40_s0-7.docx 는 수식 1,683 개, 식별자 177 개 가운데 110 개). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다(§2.6). 수식 글은 청크 본문에만 든다 |

---

## Step-3 저장 구조 상세

---

### 3.1 청킹 전략

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 기본 단위 | Section = Chunk | Heading 기반 |
| 분할 임계값 | 10,000 토큰 | 초과 시 paragraph 단위 분할 트리거 |
| 분할 조각 크기 | 2,000 토큰 | 목표 |
| 오버랩 | 100 토큰 | 문맥 유지 |
| 최소 청크 | 50 토큰 | 미만 시 병합 검토 |
| HARD_MAX (절대 상한) | [P7-V08] 토큰 | 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |

> **HARD_MAX 도입 배경**: 임베딩 모델 입력 한계를 초과하는 거대 paragraph(다수 행 표 등)는 paragraph 단위 분할만으로 처리 불가. HARD_MAX를 절대 상한으로 두고 초과 시 행/문자 단위 강제 split을 적용한다. 값은 [P7-V08] 참조. 임베딩 모델 변경 시 재검증 필수.
> **ASN.1 처리**: RAN4 (RF/EMC) 도메인은 ASN.1 정의 미사용 — §1.6.2 참조. ASN.1 별도 컬렉션 적용 대상 외 ([P7-V09] RAN4 미적용). IE field descriptions 별도 컬렉션도 38.331 형식 패턴 부재로 미적용 ([P7-V10]), Capability 행 별도 컬렉션도 38.306 형식 부재로 미적용 ([P7-V11]).

### 3.2 다중 파트 처리

`parse_ts_document(spec_number, docx_paths)` 함수:
1. cover 파일 제외
2. 파일명 정렬 순서대로 파싱하되, 제목 순서(`HeadingSequence`)는 파트 사이에 이어 간다. 청크로 싣지 않는 절(변경 이력 · References)도 번호를 얻는 즉시 순서에 넣어 Phase-3 파서와 같은 제목을 되살리고 같은 본문 스타일 문단을 절로 세운다
3. 다른 파트에서 다시 나온 절 식별자는 `-dupN` 접미사로 가른다(chunkId 로 point id 를 만들기 때문에 겹치면 뒤엣것이 앞엣것을 덮는다)
4. 부모 절은 모든 파트를 합친 뒤 한 번 정한다. 파트마다 따로 정하면 앞 파트에 있는 조상을 잃는다

### 3.3 메타데이터 스키마 상세

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | 청크 ID | 38.101-1-5-001 |
| sectionId | String | KG 연결 키 | 38.101-1-5 |
| specNumber | String | TS 번호 | 38.101-1 |
| sectionNumber | String | 섹션 번호 | 5 |
| sectionTitle | String | 섹션 제목 | <절 제목> |
| level | Integer | Heading 레벨 | 1 |
| parentSectionId | String | 상위 섹션 | 38.101-1-4 |
| tokenCount | Integer | 토큰 수 | 450 |
| chunkIndex | Integer | 청크 인덱스 | 1 |
| totalChunks | Integer | 총 청크 수 | 1 |

### 3.4 chunkId 생성 규칙

`{sectionId}-{chunkIndex:03d}` (예: `38.101-1-5-001`)

> 거대 섹션 분할 시 동일 sectionId에 chunkIndex가 002, 003, ... 으로 증가

### 3.5 KG 연결 (Phase-3 Section)

```
[Qdrant 청크]                      [Neo4j Phase-3 KG]
sectionId: "38.101-1-5" ──────→ (Section {sectionId: "38.101-1-5"})
specNumber: "38.101-1"                    │
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          └── :MODIFIED_BY_CR ← (CR)
```

### 3.6 Qdrant 컬렉션 설계

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TS Section VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 인덱스 | specNumber, sectionId |

---

## Step-4 검증 상세

---

### 4.1 메타데이터 필터링 테스트

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | specNumber="38.101-1" | 100% 정확 |
| F-2 | level=1 | Heading 1 청크만 |
| F-3 | sectionTitle CONTAINS 'Operating bands' | 해당 섹션만 |

### 4.2 KG 연결 무결성

| 검증 | 방법 |
| --- | --- |
| K-1 | 모든 sectionId가 Phase-3 Section 노드에 존재 |
| K-2 | sectionId 유일성 |
| K-3 | parentSectionId 참조 무결성 |

### 4.3 실측 검증 결과 (CQ)

실측 종합 결과: [P7-V07]

> CQ별 세부 recall/pass 결과는 운영 검증 로그를 참조한다.

---

## Appendix A: 기준 수치

초기 구축·재측정 시점별 저장 결과를 보존한 표다. 최신 로컬 공간 집계와 CQ는 문서 앞의 현행 안내를 따른다.

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P7-V01 | TS 파싱 수 | 27/29 | 38.173, 38.195 제외 (skeleton/특수) |
| P7-V02 | 총 섹션 | 17,429 | |
| P7-V03 | 제외 (void+container) | 5,161 | |
| P7-V04 | 거대 섹션 (10K+) | 22 | |
| P7-V05 | 총 청크 | 12,368 | |
| P7-V06 | Qdrant 포인트 | 16,248 | ran4_ts_sections (재측정, Phase-11 incremental update +470) |
| P7-V07 | CQ | 5/5 PASS | v2.1 실측 (`logs/tsg/RAN/formal/RAN4/phase-7/cq_search_results.json`). 독립 설계 기준. Spec 초판 4/5에서 CQ-003/004 expected_sections prefix 확장 후 5/5 개선. |
| P7-V08 | HARD_MAX (절대 상한) | 6,500 토큰 | §3.1. 임베딩 모델 한계(8,192) 기반 안전 마진. 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |
| P7-V09 | ASN.1 IE 본문 별도 컬렉션 | (해당없음) | 검토. RAN4 38.1xx/38.10x는 RF/EMC/Performance TS로 ASN.1 IE 정의가 거의 없음 → 별도 컬렉션 미적용 (`docs/tsg/build/standards/extraction_policy.md` §2.2 참조) |
| P7-V10 | IE field descriptions 별도 컬렉션 | (해당없음) | 검토. RAN4는 38.331 계열의 IE field descriptions 패턴 부재 → 미적용 |
| P7-V11 | Capability 행 단위 별도 컬렉션 | (해당없음) | 검토. RAN4는 38.306 형식의 capability 표 부재 → 미적용 |
