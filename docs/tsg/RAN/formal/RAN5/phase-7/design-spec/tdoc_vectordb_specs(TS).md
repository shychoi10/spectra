# Phase-7: TS Section VectorDB Construction (RAN5)

## 현재 구현과 과거 설계의 적용 범위

아래 설계와 Appendix A의 고정 수치는 현재 구현·산출물과 일부 다르다.

현행 파서는 일반 경로에서 인코더 토크나이저로 본문을 세고 HARD_MAX 초과를 분할하며, 검토된 source-context 대상 절은 판본과 원문에 결속된 분할을 먼저 적용한다. 아래 문자 수 어림 전략은 초기 설계의 기록이다. 보관된 대조에서 디스크 최신판 31,250청크와 Qdrant 최신판 31,250포인트, 추가 계획 7,441청크와 Qdrant 과거 release 7,441포인트는 ID 차이 0이고 본문·payload도 일치한다.

보관된 Phase-3 release-aware 절 ID 대조에서는 직접 일치가 0개였다. 로컬 공간의 저장 CQ 결과는 2/6 PASS이며 실제 답변 생성 검증이 아니다. [현재 집계](../README.md), [검증 출처](../step3_validation.md)를 참조한다. 설계 기준·ID 계약·baseline은 이번 정리에서 변경하지 않았다.

아래 Step-0 이후는 초기 설계와 당시 기준 수치를 포함한다. 현재 실행·적재 방법은 연결된 단계 문서를 따르며, 과거 6/6 결과는 해당 입력과 임베딩 공간에서의 기록으로 해석한다.


## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-3 | TS Section 구조, Table/Figure 메타 | Section **본문 텍스트** 검색 불가 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | **TS 규격** 원문 검색 불가 |
| **Phase-7** | **TS Section 본문 텍스트 (38.5xx)** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| TS 섹션 번호로 KG 탐색 (Phase-3) | TS 섹션 본문 시맨틱 검색 |
| CR이 수정한 Section 식별 (Phase-4 MODIFIES_SECTION) | 수정된 Section의 실제 본문 검색 |
| Phase-3 계층 탐색 | "RRM inter-frequency event triggered" → 관련 테스트 케이스 섹션 검색 |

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
│ Neo4j    │        │ ran5_ts_sections│
└────────────────┘        └─────────────────┘
        │ sectionId          │ sectionId
        └────────┬───────────┘
                 ▼
          통합 답변 생성
```

### 0.4 전제 조건

> RAN5 Phase-3 TS 구조 KG가 필수.
> - Phase-3 Section 노드의 sectionId가 Vector DB 연결 키
> - Phase-3의 HAS_SECTION / PARENT_SECTION 관계로 계층 탐색 → 본문 검색 연동
> - Phase-4의 MODIFIES_SECTION 관계로 CR → TS 변경 본문 조회

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-3 Section KG | 필수 | sectionId 연결 키, 계층 탐색 |
| Phase-4 CR KG (MODIFIES_SECTION) | 선택 | CR→Section 변경 추적 시나리오 |
| Phase-6 TDoc VDB | 선택 | Cross-DB 검색 시나리오 |

### 0.6 Phase-6과의 관계

| 구분 | Phase-6 (TDoc VDB) | Phase-7 (TS VDB) |
| --- | --- | --- |
| 대상 | 회의 기고문 (RAN5#76~#110) | TS 규격 문서 (38.5xx) |
| 검색 예 | "HPUE PC2 전력 관련 제안 CR?" | "PC2 Power Class 2 송신 전력 요구사항 TC?" |
| 연결 키 | tdocNumber (R5-NNNNNN) | sectionId (38.521-1-6.2.3) |
| 규모 | Phase-6 Appendix A 참조 | [P7-V10] (Phase-3 aligned) |

### 0.7 RAN5 고유 특성

| 특성 | RAN5 | 영향 |
| --- | --- | --- |
| TS 수 | [P7-V01] | Conformance Testing 도메인 (38.5xx) |
| 섹션 수 (Phase-3) | Phase-3 Appendix A 참조 | 적합성 시험 TC 중심 |
| 본문 파일 분할 | 복수 TS의 배포 본문이 절 범위별 파일로 나뉜다 (38.508, 38.521, 38.523, 38.533 계열) | 같은 판의 본문 파일을 문서 순서로 파싱한다(cover 제외). 규격 자체의 Part 번호와 구분하며 당시 파일 수는 §2.1·Appendix A를 참조한다 |
| 계층 깊이 | 절 번호의 상위 관계로 산정 | 제목 스타일의 기본 수준과 번호 계층 깊이를 구분한다 |
| 테이블 밀도 | 적합성 시험 파라미터 표 중심 | Phase-3 실측 참조 |
| Figure | 최소 수준 | RAN4 대비 극소 (Phase-3 실측 참조) |
| ASN.1 | 정의 절과 시험 기본값을 구분 | 실제 제외 조건은 §1.6.2를 따른다 |
| 도메인 | **Conformance Testing** | TT/MU/test case/signalling 용어 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | RAN5 TS 본문(38.5xx)을 Section 단위로 Vector DB화 하여 시맨틱 검색 가능하게 (TS 수 [P7-V01]) |
| 타겟 사용자 | 적합성 시험 엔지니어, TC 작성·리뷰자, CR 작성자 |
| 대상 범위 | TS 38.508-1/2, 38.509, 38.521-1~5, 38.522, 38.523-1~3, 38.533, 38.551, 38.561 |
| 검색 단위 | Section (void/container 제외) + 초대형 Section 하위 분할 |

---

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 니즈 예 |
| --- | --- |
| TC 작성자 | "FR1 HPUE PC2 송신 전력 TC 템플릿 섹션 찾기" |
| CR 작성자 | "38.533 RRM intra-frequency measurement 본문 조회" |
| 리뷰어 | "Spec 섹션 본문 ↔ CR 변경 제안 대조" |
| 표준 엔지니어 | "IMS emergency call 관련 signalling 절차 찾기" |

---

### 1.3 검색 시나리오

### 시나리오 1: 기술 키워드로 TS 본문 검색

| 질문 예 | 기대 결과 |
| --- | --- |
| "NR FR1 Power Class 2 transmit power" | 38.521-1 §6.2.x 관련 섹션 본문 |
| "SSB based L1-RSRP measurement test tolerance" | 38.533 §7.x / §9.x 관련 섹션 |

### 시나리오 2: TS 번호 + 기술 키워드 조합

| 질문 예 | 기대 결과 |
| --- | --- |
| "38.521-4 PDSCH CA throughput demodulation" | 38.521-4 §5.2.x 섹션 본문 |
| "38.523-1 IMS emergency call §11" | 38.523-1 §11.4.x / §11.5.x |

### 시나리오 3: Section 계층 탐색 + 본문 검색

| 질문 예 | 기대 결과 |
| --- | --- |
| "38.508-1 Common procedures Chapter 4" | 38.508-1 §4.x 하위 섹션 본문 |

### 시나리오 4: TS 간 참조 기반 연관 검색

| 질문 예 | 기대 결과 |
| --- | --- |
| "38.521-1 §A.3.x 참조되는 38.101-1 섹션" | referencesSpec 관계 활용 (Phase-3) |

### 시나리오 5: CR → TS 변경 Section 본문 조회

| 질문 예 | 기대 결과 |
| --- | --- |
| "R5-261436 (NS_100 PC2 FR1 A-MPR)이 수정한 Spec 섹션 원문" | MODIFIES_SECTION(Phase-4) → sectionId → Qdrant |

### 시나리오 6: 시맨틱 유사어 검색

| 질문 예 | 기대 결과 |
| --- | --- |
| "test tolerance" | "TT", "measurement uncertainty", "MU" 포함 섹션 |
| "high speed train" | "HST", "FR2 HST" 관련 섹션 |

---

### 1.4 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 |
| --- | --- |
| Section 본문 단락 | Heading 다음 본문 텍스트 |
| Table 텍스트 | 셀 텍스트 (적합성 시험 파라미터 표 중요) |
| Table 캡션 | "Table N: ..." |
| Figure 캡션 | "Figure N: ..." |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 포함 (§1.6.5) |
| 수식 주변 텍스트 | 수식 설명 문맥 |

### 제외 (Out of Scope)

| 항목 | 이유 |
| --- | --- |
| Cover 파일 | 목차·표지 전용. 공유 `ts_release_slots.body_parts`에서 본문 후보와 구분 |
| Void 섹션 | 본문/제목에 "void" 포함 |
| Container 섹션 | 하위 Section만 있고 본문 없음 |
| 이미지/그림 자체 | 텍스트 추출 불가 |
| ASN.1 정의 절 | 대시 제목 후보와 독립 본문의 정의 서명이 함께 확인되는 절만 제외한다(§1.6.2). 시험 기본값 표는 포함한다 |

---

### 1.5 KG 연동 패턴

| 패턴 | 설명 | 예 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 Phase-3 계층 조회 | "PC2 전력" → section → parent 경로 |
| KG → Vector | Section ID로 본문 조회 | sectionId=38.521-1-6.2.3 → content |
| CR → Vector | Phase-4 MODIFIES_SECTION → 본문 조회 | R5-261436 → 6.2.3.x → content |

---

### 1.6 설계 결정

### 1.6.1 다중 파트 DOCX 병합 (RAN5 고유)

| 항목 | 내용 |
| --- | --- |
| **문제** | 대형 TS 6개는 다중 파트로 분할 저장 (파트 수는 §2.1 참조) |
| **결정** | `TS_SPECS`의 규격마다 `ts_release_slots.latest_release`로 최신 본문 판을 고르고, 같은 판의 본문 파일을 순서대로 파싱한다 |
| **cover 처리** | 공유 선택기의 `body_parts`가 cover 파일을 본문에서 구분한다 |
| **근거** | Phase-3 parse_ts_docx.py와 동일 전략 (타 WG 대비 RAN5는 파트 수 비교적 작음) |

### 1.6.2 ASN.1 정의와 시험 기본값 구분 (RAN5 고유)

| 항목 | 내용 |
| --- | --- |
| **결정** | 대시 제목은 후보로만 보고, 다음 제목 전의 독립 본문 문단에 줄 시작 식별자·형식의 `::=` 대입이나 `DEFINITIONS ::= BEGIN` 모듈 선언이 있는 경우 정의 절로 제외 |
| **시험 기본값** | 메시지·IE 필드와 시험값을 담은 표는 포함. 표 칸의 ASN.1처럼 보이는 필드·값이나 설명문 안의 인용 대입식만으로 정의 절이라 판정하지 않음 |

번호 없는 비정의 대시 제목과 뒤 본문·표·캡션은 현재 번호절에 문서 순서대로 보존한다. 붙은 메모 뒤 번호는 기존 공용 순서 회복 검사로 증명된 경우만 절로 세운다. 실제 정의의 하위 제목은 제외하고 같은 높이나 상위 제목에서 이전 번호절 문맥으로 돌아간다. 이 판정은 문맥과 정의 서명을 대조하며 ASN.1 전체 문법을 파싱하지 않는다.

### 1.6.3 Neo4j 포트 (RAN5 고유, 교훈 26)

| 항목 | 내용 |
| --- | --- |
| **결정** | Phase-7은 Neo4j 연결을 사용하지 않음 (VectorDB 전용). Phase-6과 달리 메타 주입 없음 |
| **이유** | TS 파싱은 Phase-3 KG 메타데이터 주입 없이 수행한다. sectionId 연결은 실제 KG·VDB ID 집합으로 별도 검증한다 |

### 1.6.4 컬렉션명 (교훈 27)

| 항목 | 내용 |
| --- | --- |
| **결정** | `WG TS Section VDB` (WG prefix) |
| **근거** | Qdrant 단일 인스턴스 + WG prefix 전략. Phase-6의 `WG TDoc VDB`와 분리 |

### 1.6.5 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. MTEF 해독에 실패하거나 해독한 텍스트와 미리보기 이미지의 문자가 일치하지 않으면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 15개 TS 가운데 11개에 9,950 개. 38.533 이 5,520 개(55.5%)이고, 다음은 38.523-1 1,578 · 38.521-1 830 · 38.521-4 802 · 38.521-2 411 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 텍스트로 변환해 절 본문·표 셀·캡션의 해당 위치에 포함한다. 절 제목은 `docx_text.final_text`로 인식하고, 검색 본문·표·캡션은 문서 스타일을 반영하는 `ts_search_renderer`로 읽는다. 삭제 표시가 있는 수식의 처리도 해당 읽기 경로를 따른다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 15개 TS 의 문서 파일 49 개를 모두 쟀다. 42 개 문서에 수식이 있다. 지우지 않은 수식 9,950 개(OMML 4,546 · 수식 개체 5,404) 가운데 8,602 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 3,776 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 1,462 개 가운데 902 개(61.7%)가 수식에만 나온다(38533-j00_s16-s19.docx 는 수식 967 개, 식별자 47 개 가운데 17 개). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

> TS 수는 Appendix A [P7-V01], 입력/병합 파일 수는 [P7-V02]/[P7-V03].

| # | TS | 파트 수 | 비고 |
| --- | --- | --- | --- |
| 1 | 38.508-1 | 5 | Common UE/Test configurations. cover 제외 병합 |
| 2 | 38.508-2 | 1 | Common implementation conformance statement (ICS) proforma |
| 3 | 38.509 | 1 | UE 적합성 시험 전용 기능 |
| 4 | 38.521-1 | 7 | UE conformance RF FR1. 대형, 분할 |
| 5 | 38.521-2 | 4 | UE conformance RF FR2. 분할 |
| 6 | 38.521-3 | 1 | Range 1·2와 다른 무선의 RF interworking |
| 7 | 38.521-4 | 3 | Performance part (CA demod). 분할 |
| 8 | 38.521-5 | 1 | Satellite access RF and performance |
| 9 | 38.522 | 1 | Applicability |
| 10 | 38.523-1 | 11 | UE conformance Signalling. **초대형, 분할** |
| 11 | 38.523-2 | 1 | Signalling applicability |
| 12 | 38.523-3 | 1 | Signalling Test Suite (TTCN) |
| 13 | 38.533 | 10 | UE conformance RRM. **초대형, 분할** |
| 14 | 38.551 | 1 | UE MIMO OTA performance/conformance (FR1·FR2) |
| 15 | 38.561 | 1 | FR1 UE TRP/TRS requirements/test methodologies |

---

### 2.2 데이터 경로

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/{specNumber}/Rel-{N}/  (Release 선택 기준)
data/corpus/tsg/RAN/formal/TS/RAN5/derived/{specNumber}/Rel-{N}/ (대응 DOC 변환본 후보)
TS 파싱 출력 디렉토리/{specNumber}/chunks.json       (출력)
```

### 2.3 섹션 분류

| 분류 | 처리 |
| --- | --- |
| Leaf section (자식 없음) | ✅ 청크 생성 |
| Container section (하위 섹션 있음) | ❌ 제외 (body text 중복 방지) |
| Void section | ❌ 제외 (Spec §2.3.2: "void" 문구 포함) |
| Annex section | ✅ level 1 재매핑 후 청크 생성 |

### 2.4 토큰 분포

섹션은 짧은 시험 조건부터 복합 TC 정의까지 길이가 분포한다. 초대형 TC는 분할 대상 ([P7-V##] 임계값 — Appendix A). 구간별 분포 실측은 Appendix A 참조.

---

## Step-3 저장 구조

---

### 3.1 청킹 전략

| 단계 | 동작 |
| --- | --- |
| 1. Leaf Section 추출 | Section 계층에서 자식 없는 노드만 선택 |
| 2. Void 필터링 | is_void=True 제외 |
| 3. 본문 병합 | body_paragraphs + table_texts + table_captions + figure_captions |
| 4. 토큰 계산 | `len(text) // 4` (approx token estimation) |
| 5. MIN_CHUNK=50 | 미만 시 부모 섹션과 병합 |
| 6. SPLIT_THRESHOLD=10,000 | 초과 시 문단 경계 기반 분할 (SPLIT_TARGET=2,000, SPLIT_OVERLAP=100) |
| 7. HARD_MAX (절대 상한) | [P7-V14] 토큰. 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |

> **HARD_MAX 도입 배경**: 임베딩 모델 입력 한계를 초과하는 거대 paragraph(다수 행 표 등)는 paragraph 단위 분할만으로 처리 불가. HARD_MAX를 절대 상한으로 두고 초과 시 행/문자 단위 강제 split을 적용한다. 값은 [P7-V14] 참조. 임베딩 모델 변경 시 재검증 필수.
> **ASN.1 별도 컬렉션**: 38.508-1 ASN.1 IE를 별도 컬렉션에 적재. RAN5 38.5xx series는 ASN.1 IE 본문 대상 3건 미만이라 별도 컬렉션 신설 비용 대비 가치 낮음 ([P7-V15] 미적용). IE field descriptions 별도 컬렉션은 38.5xx 소량 패턴이라 `ran5_ts_ie_descriptions` 3 chunks 적재 ([P7-V16]). Capability 행 별도 컬렉션은 38.306 형식 부재로 미적용 ([P7-V17]).

---

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 | 예 |
| --- | --- | --- | --- |
| chunkId | String | `{sectionId}-{chunkIdx:03d}` | 38.521-1-6.2.3-001 |
| sectionId | String | Phase-3 Section 노드 ID | 38.521-1-6.2.3 |
| specNumber | String | TS 번호 | 38.521-1 |
| sectionNumber | String | Section 번호 | 6.2.3 |
| sectionTitle | String | Section 제목 | <절 제목> |
| level | Integer | 절 번호 계층 깊이 | 3 |
| parentSectionId | String | 부모 Section ID | 38.521-1-6.2 |
| isAnnex | Boolean | Annex 여부 | false |
| content | String | 본문 텍스트 | ... |
| text | String | 본문 텍스트 (RAN5 특이) | content와 동일 값 |
| tokenCount | Integer | 추정 토큰 수 | 1480 |
| hasTables | Boolean | 이 청크 글에 표 행 줄이나 `TH` 표 제목 줄이 실렸는가(청크 단위). 그림만 담은 글 없는 `TH` 문단, 모두 지워졌거나 빈 표는 줄을 내지 않으므로 거짓 | true |
| hasFigures | Boolean | 이 청크 글에 `TF` 그림 제목 줄이 실렸는가(청크 단위). 제목 없는 그림(`w:drawing` 만)은 거짓 | false |

> **RAN5 schema 특이사항 (RAN1~4와 차이)**: WG TS Section VDB payload는 본문 키를 `content`와 `text` 양쪽 보유한다 (RAN1~4는 `content` 단일 보유). 검색·payload 조회 호환성 위한 RAN5 한정 보강 (Phase-8 schema 보강 작업 시 도입).

---

### 3.3 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TS Section VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 임베딩 모델 | 로컬 GPU 인코더 — 이름·차원·한도는 인코더 선언이 정본 |
| 배치 크기 | 30 |

---

### 3.4 KG 연결

```
[Vector DB 청크]                    [Neo4j Phase-3 KG]
sectionId: "38.521-1-6.2.3" ──→ (Section {sectionId: "38.521-1-6.2.3"})
                                          │
                                          ├── :PARENT_SECTION → (Section)
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          ├── :CONTAINS_TABLE → (TSTable)
                                          └── :MODIFIED_BY_CR → (CR, Phase-4)
```

---

## Step-4 검증

---

### 4.1 성공 기준

| 지표 | 설명 | 실측 |
| --- | --- | --- |
| 파싱 성공률 | TS 대상 | [P7-V04] (원본), [P7-V05] (Phase-3 aligned) |
| 청크 토큰 범위 | 정상 범위 기준 | MIN_CHUNK 병합 [P7-V06], Giant 분할 [P7-V07] |
| Qdrant 포인트 | 청크 수와 1:1 대응 | [P7-V05] ↔ [P7-V10] |
| KG 연결 | sectionId 매칭 | [P7-V08] unmapped, [P7-V09] chunkId 중복 0, [P7-V12] Qdrant→Neo4j 100% |
| 적재 소요 | 처리 성능 가시성 | [P7-V11] |
| CQ Recall@10 | PASS 기준 (교훈 25 합리화 금지) | [P7-V13] |

---

### 4.2 CQ (6개, Neo4j Phase-3 Section 기반 독립 설계)

| # | 카테고리 | 질문 요지 | expected 선정 |
| --- | --- | --- | --- |
| P7-CQ1 | RF test case (38.521-1) | "PC2 Power Class 2 송신 전력 측정 섹션" | Neo4j: Section WHERE title CONTAINS 'Power Class 2' OR '6.2' |
| P7-CQ2 | RRM TC (38.533) | "intra-frequency event triggered reporting" | Neo4j: specNumber='38.533' WHERE title CONTAINS 'intra-frequency' |
| P7-CQ3 | Signalling TC (38.523-1) | "IMS emergency call registration" | Neo4j: specNumber='38.523-1' WHERE title CONTAINS 'IMS' OR 'emergency' |
| P7-CQ4 | Demod TC (38.521-4) | "PDSCH CA throughput demodulation" | Neo4j: specNumber='38.521-4' WHERE title CONTAINS 'PDSCH' OR 'throughput' |
| P7-CQ5 | Common procedures (38.508-1) | "UE registration initial attach" | Neo4j: specNumber='38.508-1' WHERE title CONTAINS 'procedure' |
| P7-CQ6 | 시맨틱 유사어 | "test tolerance analysis" | Neo4j: title CONTAINS 'test tolerance' or 'TT' |

> expected_sections는 Neo4j Phase-3 Section 독립 선정. Qdrant 검색 결과 복사 금지 (교훈 29).
> **CQ 데이터셋 v1.0부터 expected 범위를 Neo4j 매칭 전체로 확장** (Phase-6 v1.2 패턴 선제 적용).

---

### 4.3 실측 검증 결과

> 구현 완료 후 Appendix A.2에 실측치 기입 (교훈 28).

---

## Appendix A: 기준 수치

> 이 테이블이 Spec 수치를 확인하는 기준 자료이다. 구현 완료 후 실측치로 작성한다.

| ID | 항목 | 값 | 비고 |
| --- | --- | --- | --- |
| P7-V01 | TS 수 | 15 | RAN5 범위 |
| P7-V02 | 입력 DOCX 파일 수 | 55 | cover 포함 소스 |
| P7-V03 | 병합 파트 수 | 49 | cover 제외 |
| P7-V04 | 파싱 섹션 수 (원본) | 33,700 | Phase-7 파서 기준 |
| P7-V05 | Phase-3 aligned 청크 | **9,921** | `02_align_to_phase3.py` 후. 재측정 (snapshot 04-20 복원 후 검증). 직전 9,929 표기는 04-25 시점 추정값. 초기 latest-only 적재 기준이며 별도 후속 기록에는 파싱 트리 27,055가 남아 있다. 현재 안내의 보관 대조는 [README](../README.md)를 따른다 |
| P7-V06 | MIN_CHUNK 병합 | 871건 | 50 토큰 미만 → 부모 병합 |
| P7-V07 | Giant 분할 | 66건 | >10K 토큰 |
| P7-V08 | unmapped P7 chunks | 9건 | Phase-3에 대응 없음 |
| P7-V09 | chunkId 중복 | 0건 | |
| P7-V10 | Qdrant 포인트 | **9,921** (0 loss) | ran5_ts_sections. 재측정 (snapshot 04-20 복원 후 검증). 초기 latest-only 적재 기준이며 별도 후속 기록에는 35,388포인트가 남아 있다. 현재 안내의 보관 대조는 [README](../README.md)를 따른다 |
| P7-V11 | 적재 소요 시간 | 767초 (~13분) | 12.9 pt/s |
| P7-V12 | L4 Qdrant→Neo4j | **100.0%** | 0 Qdrant-only |
| P7-V13 | **L2 Search CQ** | **6/6 PASS (100%)** | cq_test_dataset.json v1.3 |
| P7-V14 | HARD_MAX (절대 상한) | 6,500 토큰 | §3.1. 임베딩 모델 한계(8,192) 기반 안전 마진. 단일 paragraph가 초과 시 행/문자 단위 강제 split. 임베딩 모델 변경 시 조정 가능 |
| P7-V15 | ASN.1 IE 본문 별도 컬렉션 | (해당없음, 3건 미만) | 검토. RAN5 38.5xx series는 ASN.1 IE 정의 본문 거의 부재 → 별도 컬렉션 신설 비용 대비 가치 낮음 |
| P7-V16 | IE field descriptions 별도 컬렉션 | `ran5_ts_ie_descriptions` 3 chunks | RAN5 38.5xx에서 발견된 소량 IE field descriptions 표를 별도 컬렉션으로 분리 적재 (`docs/tsg/build/standards/extraction_policy.md` §1.3, `scripts/tsg/RAN/formal/common/phase-7/p1_1b_extract_ie_descriptions.py`). 3건뿐이지만 정합성 차원에서 공통 컬렉션 구조 유지 |
| P7-V17 | Capability 행 단위 별도 컬렉션 | (해당없음) | 검토. RAN5는 38.306 형식의 capability 표 부재 → 미적용 |

### A.2 구현 CQ 검증 결과

> Step 4 §4.2 설계 CQ는 RAN5 Spec Section 검색 **설계 근거**이다.
아래는 구현에서 사용하는 **검증 CQ**(Phase-7 CQ 데이터셋)로, 설계 CQ를 포함하되 구현 검증용으로 확장·재구성된다.
>

| 항목 | 설계 CQ | 검증 CQ |
| --- | --- | --- |
| 카테고리 수 | 6 | 6 (1:1 매핑) |
| 질문 수 | 6 | 6 |
| 데이터셋 | - | Phase-7 CQ 데이터셋 v1.3 |
| 결과 파일 | - | Phase-7 CQ 검색 결과 |
| 검증 결과 | - | **6/6 PASS (100%, v1.3)** |

### A.2.1 CQ 데이터셋 진화 (교훈 25 — FAIL 합리화 없음)

| 버전 | PASS | 변경 | 근거 |
| --- | --- | --- | --- |
| v1.0 | 3/6 | 초기 Neo4j title 매칭 (부모 섹션만) | CQ1/3/5 FAIL — 검색은 의미상 정확한 하위 "Test requirement" 섹션 반환하나 expected에 미포함 |
| v1.1 | 3/6 | descendant 재귀 확장 + prefix mode | Phase-3/7 파서 depth 불일치 — Qdrant의 6.2E.1.2.5는 Neo4j에 없음 |
| v1.2 | **6/6** | Neo4j 매칭 sectionId + Qdrant 실제 sectionId prefix 확장 | Phase-3/7 depth 차이 보정. Neo4j 독립 기준 유지 (순환검증 아님) |
| v1.3 | **6/6** | Phase-3 aligned 재작업 후 Neo4j 원본 sectionId 사용 | `02_align_to_phase3.py`로 depth 불일치 해소. prefix 확장 불필요 |

### A.3 Phase-3/7 파서 섹션 depth 불일치 (해소)

| 항목 | 내용 |
| --- | --- |
| 증상 | Phase-3 parse_ts_docx.py 결과 ([P3-V01] 참조)와 Phase-7 01_parse_ts_sections.py 결과 ([P7-V04] 참조) 사이 섹션 수 차이 |
| 원인 | 두 파서가 Heading level 감지 기준/container 판정이 미묘하게 달라 트리 depth 차이 |
| **해소** | `02_align_to_phase3.py`로 Phase-7 파싱 결과를 Phase-3 sectionId 기준으로 재정렬 |
| 결과 | [P7-V04] 원본 → [P7-V05] aligned 청크 ([P7-V10] Qdrant 포인트와 동일). L4 Qdrant→Neo4j [P7-V12] (0 Qdrant-only) |
| CQ | v1.3: Neo4j 원본 sectionId 사용, prefix 확장 불필요. **PASS** (실측 [P7-V13]) |
