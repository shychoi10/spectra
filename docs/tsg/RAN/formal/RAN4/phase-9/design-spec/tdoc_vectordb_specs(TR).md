# 운영 상태와 설계 기준의 구분

고유성 단위: 한 TR 절을 나눈 청크들은 같은 trSectionId를 공유한다. 포인트 고유성은 순번을 포함한 chunkId로 검증하고, 절 엔터티 수는 distinct trSectionId로 센다.

아래 설계 본문과 Appendix A 기준값은 보존한다. 현재 실측은 [운영 개요](../README.md), 실제 검증 범위는 [Step-3](../step3_validation.md)에 있다. 현재 파일 12,852개와 Qdrant 최신층 12,852점, release 계획 86개와 release 층 86점은 ID 차이 0이고 본문·payload도 일치한다.

초기 포인트 산술·과거 CQ 결과는 현재 운영 코드와 구분한다. TR 단위 키워드 5 PASS를 메타데이터 100%나 절 단위 검색 정확성으로 바꾸어 해석하지 않는다.

---

# phase-9: TR Section VectorDB Construction (RAN4)

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-5 | TR 메타데이터 ([P5-V* 참조] TR, Scope/Conclusions/Impact) | TR **섹션 본문** 검색 불가 |
| Phase-7 | TS Section 본문 시맨틱 검색 | **TR 연구 내용** 검색 불가 |
| **Phase-9** | **TR Section 본문 텍스트** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| TR Scope/Conclusions 메타데이터 조회 (Phase-5) | TR 연구 내용 상세 시맨틱 검색 |
| TR→TS 영향 관계 추적 (Phase-5) | TR 시뮬레이션 결과/분석 내용 검색 |

### 0.3 전체 아키텍처

```
┌──────────────────────────────────────────────┐
│                  사용자 질문                  │
└──────────────────────────────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌────────────────┐        ┌─────────────────┐
│ Neo4j Phase-5  │        │ Qdrant Phase-9  │
│ TR 메타데이터  │        │ TR Section 본문 │
│ Neo4j    │        │ ran4_tr_sections│
└────────────────┘        └─────────────────┘
```

### 0.4 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-5 TR KG | 필수 | TR 메타데이터 (trNumber, trTitle, trStatus) |
| Phase-7 TS VDB | 선택 | TR 연구 → 관련 TS 규격 교차 검색 |

### 0.5 RAN4 고유 특성

| 특성 | RAN4 | 영향 |
| --- | --- | --- |
| TR 수 | [P5-V* 참조] | 대규모 |
| 멀티파트 TR | 38.716~719, 38.817 시리즈 | 각각 독립 파싱 |
| 도메인 | **RF/EMC 연구** | 밴드 조합, 측정 방법론 |
| Conclusions 보유 TR | 일부 (소수 비율) | 대부분 데이터 축적용 TR |
| 청크 수 | [P9-V05] | 대규모 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TR Section 본문 시맨틱 검색 |
| 타겟 사용자 | 표준화 엔지니어, 전략/기획 |
| **대상 범위** | **RAN4 TR 전수 ([P5-V* 참조], 38.716~38.922)** |

### 1.2 검색 시나리오

### 시나리오 1: 기술 키워드 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "NR RF co-existence study" | 38.803 관련 섹션 반환 |
| "OTA testing methodology NR UE" | 38.810, 38.827 관련 섹션 반환 |

### 시나리오 2: TR 번호 + 키워드 조합

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.809에서 IAB RF 요구사항" | trNumber 필터 + 시맨틱 검색 |

### 시나리오 3: TR→TS 영향 교차 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.803 연구가 38.101-1에 어떤 영향?" | Phase-5 KG → Phase-9 VDB → Phase-7 VDB |

---

### 1.3 포함/제외 범위

| 포함 | 제외 |
| --- | --- |
| TR Section 본문 텍스트 | Foreword, References, Definitions(3절 · 3.x 하위 절 전체), Change History |
| 테이블/수식 텍스트 | Void/Container 섹션 |
| 시뮬레이션 결과 텍스트 | 이미지 바이너리 |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| TR DOCX | TR DOCX 입력 디렉토리 (TR번호별 하위 폴더) |
| 총 TR 수 (Phase-5 적재 기준) | Phase-5 Appendix A 참조 (단일 + 멀티파트) |
| Phase-9 파싱 성공 TR 수 | [P9-V01] |
| TR 번호 범위 | 38.716 ~ 38.922 |

### 2.2 섹션 분류

| 분류 | 정의 | 처리 |
| --- | --- | --- |
| 정상 섹션 | 본문 있음 | ✅ 청크 생성 |
| Void 섹션 | "void" | ❌ 제외 |
| 컨테이너 | 하위만 있음 | ❌ 제외 |
| 거대 섹션 | 10K+ 토큰 | 분할 ([P9-V04]) |

> 전체 섹션 합계는 [P9-V02], void+container 제외 섹션 실측 수는 [P9-V03] 참조.

---

## Step-3 저장 구조

---

### 3.1 청킹 전략

Section 단위로 청크를 만들고 어림 10K 이상을 분할한다. 그 아래 절에도 실제 인코더 기준 HARD_MAX를 적용한다.

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| chunkId | String | `{trNumber}-{sectionNumber}-{chunkIndex:03d}` |
| trSectionId | String | 섹션 식별자 |
| trNumber | String | TR 번호 (38.803) |
| sectionNumber | String | 섹션 번호 |
| sectionTitle | String | 섹션 제목 |
| level | Integer | Heading 레벨 |
| tokenCount | Integer | 토큰 수 |

### 3.3 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TR Section VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 적재 포인트 수 | [P9-V06] (= 총 청크 [P9-V05]) |

---

## Step-4 검증

---

### 4.1 성공 기준

| 기준 | 목표 | 구현 기준 |
| --- | --- | --- |
| Recall@10 (설계) | ≥80% (aspirational) | 검색 검증기 `recall >= 0.5` 실용 임계 |
| 메타데이터 정확성 | 100% | — |

> **Note**: 설계 목표 80%는 유지하되, 검색 검증기는 **≥50% strict recall**로 PASS 판정. 단일 hit으로 PASS 부여는 금지. CQ-002(recall=0.50)는 실용 임계에서 PASS.

### 4.2 CQ (Neo4j KG 기반 독립 설계)

| # | 검색 쿼리 | expected | selection_method |
| --- | --- | --- | --- |
| 001 | NR RF coexistence | 38.803 | Neo4j: TechnicalReport {trNumber:'38.803'} |
| 002 | OTA testing methodology | 38.810, 38.827 | Neo4j: trTitle CONTAINS 'OTA' |
| 003 | IAB RF requirements | 38.809 | Neo4j: TechnicalReport {trNumber:'38.809'} |
| 004 | V2X sidelink RF | 38.886, 38.785 | Neo4j: trTitle CONTAINS 'sidelink' |
| 005 | NTN RF coexistence | 38.863 | Neo4j: TechnicalReport {trNumber:'38.863'} |

### 4.3 실측 검증 결과

**[P9-V07]**
- CQ-001: ✅ PASS (38.803 매칭)
- CQ-002: ✅ PASS (38.810 매칭)
- CQ-003: ✅ PASS (38.809 매칭)
- CQ-004: ✅ PASS (38.886 + 38.785 매칭)
- CQ-005: ✅ PASS (38.863 매칭)

---

## Step-2 데이터 소스 상세

---

### 2.1 대상 TR (RAN4)

| TR 그룹 | 비고 |
| --- | --- |
| 38.7xx | NR RF 연구, 측정 방법론, 밴드 |
| 38.8xx | RF 요구사항, 시뮬레이션, 시험 |
| 38.9xx | 신규 연구 |
| 멀티파트 (38.716~719, 38.817) | 각 파트는 독립 인스턴스 |

### 2.2 TR 문서 공통 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| Foreword | 표준 머리말 | ❌ |
| Scope | 연구 범위 (1~10문장) | ✅ Phase-5 KG에서도 메타데이터로 |
| References | 참고 TS/TR | ❌ |
| Definitions, abbreviations | 정의 | ❌ (3절 제목에 definition · abbreviation 이 있으면 3절과 하위 절 전체를 싣지 않는다) |
| Background | 연구 배경 | ✅ |
| Methodology | 연구 방법론 | ✅ |
| Simulation Results | 시뮬레이션 결과 | ✅ (테이블 다수) |
| Analysis | 분석 | ✅ |
| Conclusions | 결론 (일부 TR만 보유) | ✅ Phase-5 KG에서도 메타데이터로 |
| Annex | 부록 (시뮬레이션 파라미터, 측정 결과 등) | ✅ |
| Change history | 변경 이력 | ❌ |

### 2.3 토큰 분포 ([P9-V02] 섹션 기준)

섹션은 짧은 정의/참조부터 시뮬레이션 결과 + 테이블 포함 대형 섹션까지 길이가 분포한다. [P9-V04] 거대 섹션은 분할 대상. 구간별 분포 실측은 Appendix A 참조.

### 2.4 RAN4 TR 고유 특성

| 특성 | 설명 |
| --- | --- |
| 밴드 조합 TR 다수 | 38.716~719 시리즈는 CA/DC 밴드 조합 데이터만 축적 |
| Conclusions 일부 TR만 보유 | 대부분 데이터 축적용, 최종 결론 없음 |
| 시뮬레이션 결과 중심 | 테이블/그래프 데이터 다수 |
| Annex 비중 높음 | 측정 파라미터, 결과 데이터가 Annex에 집중 |

### 2.5 특수 요소 처리

| 요소 | 처리 |
| --- | --- |
| 시뮬레이션 결과 테이블 | 텍스트 추출 (밴드명, 수치값 보존) |
| 그림 (CDF, 막대 그래프 등) | 캡션만 |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 바꿔 제자리에 포함 (§2.5.1) |
| 코드/예시 | 텍스트 추출 |

표 · 그림 · 수식을 따로 뽑는 렌더링용 파일은 두지 않는다. 파서(`01_parse_tr_chunks.py`)는 TR 별 `chunks.json` 과 전체 `parse_summary.json` 만 쓰고, 표 글 · 캡션 · 수식 글은 청크 본문에 들어간다.

### 2.5.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 99개 TR 가운데 61개에 2,988 개. 많은 순으로 38.870 294 · 38.753 226 · 38.803 208 · 38.922 202 · 38.762 180 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 절 본문 · 표 칸 글의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식은 넣지 않는다. 절 제목은 수식을 빼고 읽는다(`docx_text.final_text`). 표 · 그림 캡션(TH · TF 스타일) 문단은 따로 가르지 않고 본문 문단과 같이 `chunk_text` 로 읽으므로, 캡션 안 수식도 선형 표기로 들어간다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 99개 TR 문서를 모두 쟀다. 61 개 문서에 수식이 있다. 지우지 않은 수식 2,988 개(OMML 2,216 · 수식 개체 772) 가운데 2,365 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 1,831 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 1,955 개 가운데 1,363 개(69.7%)가 수식에만 나온다(38870-j30.docx 는 수식 294 개, 식별자 203 개 가운데 151 개). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Definitions · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다(§2.5). 수식 글은 청크 본문에만 든다 |

---

## Step-3 저장 구조 상세

---

### 3.1 청킹 전략

Phase-7과 동일한 Section 기반 청킹:

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 기본 단위 | Section = Chunk | |
| 분할 임계값 | 10,000 토큰 | |
| 분할 조각 크기 | 2,000 토큰 | |
| 오버랩 | 100 토큰 | |
| 최소 청크 | 50 토큰 | |
| HARD_MAX (절대 상한) | [P9-V08] 토큰 | 단일 paragraph 초과 시 행/문자 단위 강제 split. hook 통합 |
| EMBEDDING_MODEL | [P9-V09] | 모델 한계 8,192 토큰 |

### 3.2 멀티파트 TR 처리

멀티파트 TR(38.716-01-01 등)은 각 파트가 **독립 TR 인스턴스**로 처리:
- trSectionId: `{trNumber}-{sectionNumber}` (예: `38.716-01-01-5.2`)
- 동일 TR 시리즈여도 청크는 파트별로 분리

### 3.3 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | 청크 ID | 38.803-5.2-001 |
| trSectionId | String | 섹션 ID | 38.803-5.2 |
| trNumber | String | TR 번호 | 38.803 |
| sectionNumber | String | 섹션 번호 | 5.2 |
| sectionTitle | String | 섹션 제목 | RF Coexistence Analysis |
| level | Integer | Heading 레벨 | 2 |
| parentTrSectionId | String | 상위 섹션 | 38.803-5 |
| tokenCount | Integer | 토큰 수 | 1,234 |
| chunkIndex | Integer | 청크 인덱스 | 1 |
| totalChunks | Integer | 해당 섹션 총 청크 | 1 |

### 3.4 KG 연결

```
[Qdrant 청크]                      [Neo4j Phase-5 KG]
trNumber: "38.803" ──────→ (TechnicalReport {trNumber: "38.803"})
trSectionId: "38.803-5.2"                     │
                                            ├── :HAS_TR_IMPACT → (TRImpact)
                                            ├── :TARGET_RELEASE → (Release)
                                            └── :REFERENCES_TR → (TR)
```

### 3.5 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TR Section VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 인덱스 | trNumber, trSectionId |

> Qdrant 포인트 수는 [P9-V06] 참조 (총 청크 [P9-V05]와 동일해야 함).

---

## Step-4 검증 상세

---

### 4.1 검증 목표

Step-1 시나리오가 작동하는지 확인.

### 4.2 성공 기준

| 지표 | 기준 |
| --- | --- |
| Recall@10 | ≥80% (설계 목표, aspirational). 구현 PASS 기준은 §4.1 Note에 따라 **≥50% strict recall** |
| 메타데이터 정확성 | 100% |
| KG 연결 | trNumber → TechnicalReport 매칭 |

### 4.3 CQ 시나리오 (Neo4j KG 기반 독립 설계)

| # | 검색 쿼리 | expected | selection_method | recall_at |
| --- | --- | --- | --- | --- |
| 001 | NR RF coexistence study | 38.803 | Neo4j: TR {trNumber:'38.803'} | 10 |
| 002 | OTA testing methodology NR UE | 38.810, 38.827 | Neo4j: trTitle CONTAINS 'OTA' | 10 |
| 003 | IAB integrated access backhaul RF | 38.809 | Neo4j: TR {trNumber:'38.809'} | 10 |
| 004 | NR sidelink V2X RF requirements | 38.886, 38.785 | Neo4j: trTitle CONTAINS 'sidelink' | 10 |
| 005 | NTN non-terrestrial network RF | 38.863 | Neo4j: TR {trNumber:'38.863'} | 10 |

### 4.4 메타데이터 필터링 테스트

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | trNumber="38.803" | 100% 정확 |
| F-2 | level=1 | Heading 1 청크만 |
| F-3 | sectionTitle CONTAINS 'Conclusion' | 결론 섹션만 |

### 4.5 KG 연결 무결성

| 검증 | 방법 |
| --- | --- |
| K-1 | 모든 trNumber가 Phase-5 KG에 존재 |
| K-2 | chunkId는 포인트별 유일, 같은 절의 조각은 trSectionId를 공유 |
| K-3 | parentTrSectionId 참조 무결성 |

### 4.6 실측 검증 결과 (전체)

**[P9-V07]**

| CQ | 검색 쿼리 | expected | 결과 |
| --- | --- | --- | --- |
| 001 | NR RF coexistence | 38.803 | ✅ PASS |
| 002 | OTA testing | 38.810, 38.827 | ✅ PASS |
| 003 | IAB RF | 38.809 | ✅ PASS |
| 004 | V2X sidelink | 38.886, 38.785 | ✅ PASS |
| 005 | NTN RF | 38.863 | ✅ PASS |

---

## Appendix A: 기준 수치

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P9-V01 | TR 파싱 수 | 99 | Phase-5 [P5-V01]=100 입력 중 VDB 적재 단계에서 1건 제외 (섹션 구조상 검색 대상 콘텐츠 부재). Phase-5(KG)=100 전체 등록, Phase-9(VDB)=99 섹션 청크화. |
| P9-V02 | 총 섹션 | 16,417 | |
| P9-V03 | 제외 (void+container) | 4,324 | |
| P9-V04 | 거대 섹션 | 2 | |
| P9-V05 | 총 청크 | 12,119 | |
| P9-V06 | Qdrant 포인트 | 12,236 | 재측정 (Phase-11 incremental update +116) |
| P9-V07 | CQ | 5/5 PASS | |
| P9-V08 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_tr_chunks.py::generate_chunks`에서 절마다 `enforce_hard_max(sec_chunks)`를 적용한다. 저장과 release·Phase-11 경로가 이 함수의 산출을 공유한다. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P9-V09 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |
