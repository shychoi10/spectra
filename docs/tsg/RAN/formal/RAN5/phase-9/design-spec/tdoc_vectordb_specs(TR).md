# RAN5 Phase-9: TR Section Vector DB 설계와 측정 이력

## 운영 상태와 설계 기준의 구분

고유성 단위: 한 TR 절을 나눈 청크들은 같은 trSectionId(sectionId)를 공유한다. 포인트 고유성은 순번을 포함한 chunkId로 검증하고, 절 엔터티 수는 distinct trSectionId로 센다.

아래 설계 본문과 Appendix A 기준값은 보존한다.

저장된 최신 판본·release별 실측은 [운영 개요](../README.md), 실제 판정 범위는 [Step-3](../step3_validation.md)에 있다. 파일 411개와 Qdrant 최신 판본 포인트 411개, release 계획 127개와 release별 포인트 127개는 ID 차이 0이고 본문·payload도 일치한다. 기준선을 갱신하지 않았다.

아래는 설계·도입 당시 기록이다. 현행 파서는 `generate_chunks` 안에서 절별 인코더 토큰 상한을 적용한다([파싱 절차](../step1_tr_parsing.md)). 과거 29,572토큰·자동 잘림 설명과 379개/6 PASS 기록은 해당 실행의 관측으로 보존하며, 현재 파서 동작과 구분한다. 저장된 로컬 5 PASS·1 PARTIAL을 6 PASS로 쓰지 않는다.

---

## 설계 당시 본문

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-5 | TR 메타데이터 (trNumber, trTitle, trVersion, trStatus, scope, conclusions) + TRImpact | TR **섹션 본문** 검색 불가 |
| Phase-7 | TS Section 본문 시맨틱 검색 (38.5xx) | **TR 연구 내용** 검색 불가 |
| **Phase-9** | **TR Section 본문 텍스트 (38.903 / 38.905 / 38.918)** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| TR Scope/Conclusions 메타데이터 조회 (Phase-5) | TR 연구 내용 상세 시맨틱 검색 |
| TR→TS 영향 관계 추적 (Phase-5 IMPACTS_SPEC) | 영향 근거가 되는 TR 본문 섹션 검색 |
| 테스트 케이스 구조 탐색 (Phase-3) | TR 내 Measurement Uncertainty/Test Tolerance 산출 근거 섹션 검색 |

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
│ (bolt 7691)    │        │ ran5_tr_sections│
└────────────────┘        └─────────────────┘
        │ trNumber           │ trNumber
        └────────┬───────────┘
                 ▼
          통합 답변 생성
```

### 0.4 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-5 TR KG (TechnicalReport, TRImpact) | 필수 | TR 메타데이터 정합성 검증, CQ selection_method |
| Phase-7 TS VDB (WG TS Section VDB) | 선택 | TR→TS 교차 검색 시나리오 |
| Phase-6 TDoc VDB (WG TDoc VDB) | 선택 | "특정 TR 논의 기고문" 검색 연계 |

### 0.5 RAN5 고유 특성

> 이하 수치는 사전 스캔(본 Spec 작성 시점) 기준이다. 실측치는 §Appendix A에 구현 후 기입한다.

| 특성 | RAN5 (TR) | RAN4 대비 | 영향 |
| --- | --- | --- | --- |
| **TR 수** | [P5-V01] 참조 (38.903 / 38.905 / 38.918) | RAN4 대비 **규모 한 자릿수 vs 세 자릿수** (RAN4 실측은 RAN4 Phase-5 Appendix A 참조) | 규모 소형. CQ는 전수 기반 설계 가능 |
| **도메인** | **Conformance Testing 연구** — MU/TT 산출, Test Point 산출, Full-stack NS 시험 | RAN4: RF/EMC 연구 | 용어: measurement uncertainty, test tolerance, test point, application simulation |
| **멀티파트 TR** | 없음 (3개 모두 단일 파트) | RAN4: 38.716~719 등 시리즈 존재 | 파트 병합 로직 불필요 |
| **테이블 밀도** | **매우 높음** (TR별 tables/cells 상세는 §Appendix B 참조) | RAN4 시뮬레이션 테이블 대비 동등 이상 | TT/MU 수치표 텍스트 추출 전략 필요 |
| **Heading depth** | 최대 **H9** (38.905, 38.918) | RAN4 H8 | 세부 테스트 케이스별 MU 분해 반영 |
| **TR→TS 영향** | [P5-V02] TRImpact (분포 상세는 Phase-5 Appendix A 참조) | - | selection_method로 IMPACTS_SPEC 활용 가능 |
| **Conclusions 보유** | [P5-V08] 참조 (38.918만 보유) | RAN4 소수 TR만 | 38.903/38.905는 데이터 축적용 |
| **Annex 비중** | **매우 높음** (MU 산출 근거 테이블이 Annex 집중) | RAN4와 유사 | Annex 섹션 제외 금지 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | RAN5 TR 3건의 Section 본문 시맨틱 검색 |
| 타겟 사용자 | Conformance 엔지니어, TT/MU 분석가, 표준화 담당자 |
| **대상 범위** | **RAN5 TR 전수 3건 (38.903, 38.905, 38.918)** |

### 1.2 검색 시나리오

### 시나리오 1: MU/TT 도출 방법론 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR2 UE RF test measurement uncertainty derivation" | 38.903 MU 산출 섹션 반환 |
| "test tolerance relation to measurement uncertainty" | 38.903 TT↔MU 관계 섹션 반환 |

### 시나리오 2: TR 번호 필터 + 키워드

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.905 test point derivation RF" | trNumber="38.905" 필터 + 시맨틱 검색 |
| "38.918 network slicing full stack" | trNumber="38.918" 필터 + 시맨틱 검색 |

### 시나리오 3: TR→TS 영향 교차 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.903 연구가 38.521-1에 어떤 영향?" | Phase-5 IMPACTS_SPEC → Phase-9 VDB (TR 본문) → Phase-7 VDB (TS 본문) |

### 시나리오 4: 통계/시뮬레이션 방법 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "statistical analysis Monte Carlo UE conformance" | 38.903/38.918 통계 방법론 섹션 |

---

### 1.3 포함/제외 범위

| 포함 | 제외 |
| --- | --- |
| TR Section 본문 텍스트 (Scope, Background, Methodology, Analysis, Annex) | Foreword, References (번호 나열만), Change History |
| 테이블 텍스트 (TT/MU 수치, 밴드, 측정 조건) | Void/Container 섹션, 이미지 바이너리 |
| 수식 (OMML · 수식 개체, 선형 표기 글로 제자리에 포함, §2.4.1) | 빈 섹션, 50 토큰 미만 섹션 |
| Conclusions (38.918) | - |

---

## Step-2 데이터 소스

---

### 2.1 대상 문서 (전수 3건)

> TR별 Headings/Tables/cells 상세 수치는 §Appendix B 사전 스캔 증거표 참조. 본문은 분류·특성만 기재.

| trNumber | 파일명 | 크기 | 특성 |
| --- | --- | --- | --- |
| 38.903 | 38903-j20.docx | 3.0 MB | Derivation of TT/MU for UE conformance (FR2 RF/RRM/Demod). 대규모 테이블 |
| 38.905 | 38905-j30.docx | 1.9 MB | Derivation of Test Points for NR RF test. 테스트 포인트 데이터 축적용 |
| 38.918 | 38918-i40.docx | 234 KB | 5G NR UE의 네트워크 슬라이싱 시험을 전체 스택에서 평가. 유일하게 Conclusions 보유 |

**입력 경로**: 운영 환경별 TR DOCX 입력 디렉토리 (`{trNumber}/{filename}.docx` 계층)

**파일명 패턴**: `{TRnum5자리}-{version3자}.docx` (예: `38903-j20.docx`). 실제 `trVersion`은 Phase-5 KG 값을 사용 (Phase-5 Appendix A [P5-V01] 참조).

### 2.2 Phase-5 KG 메타 연동

| 필드 (Phase-5) | 용도 |
| --- | --- |
| TechnicalReport.trNumber | Qdrant payload 연결 키 |
| TechnicalReport.trTitle | 청크 payload 주입 (검색 가중) |
| TechnicalReport.trVersion | payload 기록 (재임베딩 트리거) |
| TechnicalReport.trStatus | payload 기록 |
| TechnicalReport.scope | 첫 청크에 prepend (선택) |
| TRImpact.{trImpactId, impactType, impactDescription} | 검증용 (IMPACTS_SPEC 경유 교차 검색) |

### 2.3 섹션 분류 정책

| 분류 | 정의 | 처리 |
| --- | --- | --- |
| 정상 섹션 | Heading + 본문 텍스트 | ✅ 청크 생성 |
| Foreword / References / Change history | Heading 텍스트 매칭 | ❌ 제외 |
| Void 섹션 | 본문이 "void" (case-insensitive) | ❌ 제외 |
| 컨테이너 | 하위 Heading만 보유, 본문 < 50 토큰 | ❌ 제외 |
| 거대 섹션 | 10,000 토큰 초과 | ✂ 분할 (2K 토큰 chunk, 100 overlap) |
| 테이블 전용 섹션 | 본문 없이 테이블만 존재 | ✅ 테이블 텍스트로 청크 생성 |

### 2.4 특수 요소 처리

| 요소 | 처리 |
| --- | --- |
| TT/MU 수치 테이블 | 행/열 헤더 + 수치값 텍스트화 (밴드명/파라미터 보존) |
| 그림 | 캡션만 추출 (그래프 이미지 제외) |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 바꿔 제자리에 포함 (§2.4.1) |
| 각주/참조 | 본문에 인라인 병합 |

### 2.4.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 수식 규모 | 38.903 27 개. 38.905 · 38.918 은 0 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 절 본문 · 표 칸 글의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식은 넣지 않는다. 절 제목과 표 · 그림 캡션은 수식을 빼고 읽는다(`docx_text.final_text`) |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 3개 TR 문서를 모두 쟀다. 1 개 문서에 수식이 있다. 지우지 않은 수식 27 개(OMML 5 · 수식 개체 22) 가운데 22 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 20 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 47 개 가운데 39 개(83.0%)가 수식에만 나온다(38903-j20.docx 의 `EProbe,T` 등). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 파서(`01_parse_tr_sections.py`)는 TR 별 `chunks.json` 과 전체 `parse_summary.json` 만 쓰고, 수식 글은 청크 본문에만 든다 |

---

## Step-3 저장 구조

---

### 3.1 청킹 전략

Phase-7 TS와 동일 원칙: **Section = Chunk**. 10K 토큰 초과 섹션만 분할.

| 항목 | 값 |
| --- | --- |
| 기본 단위 | Section = Chunk |
| 분할 임계 | 10,000 토큰 |
| 분할 크기 | 2,000 토큰 |
| 오버랩 | 100 토큰 |
| 최소 청크 | 50 토큰 |
| HARD_MAX (절대 상한) | [P9-V13] 토큰 (단일 paragraph 초과 시 행/문자 단위 강제 split. hook 통합) |
| EMBEDDING_MODEL | [P9-V14] (모델 한계 8,192 토큰) |

> **토큰 최댓값 29,572와 분할 임계 10K의 관계 (감사 이슈 E-14 대응)**:
> - **P9-V11의 토큰 min/max/avg = 19 / 29,572 / 877은 적재 후 Qdrant 포인트 기준 분포**이며 분할 전 섹션 분포가 아니다. 실측 Qdrant `WG TR Section VDB` baseline 309 포인트 중 10K 토큰을 초과하는 포인트가 1건 존재 (max=29,572, 2K 초과는 33건). (재측정 시점에서는 379 포인트로 증가하나 token 분포 패턴은 baseline 기준 보존.)
> - **당시 10K 초과 1건의 처리 기록**: 분할 임계를 초과하는 1건은 **테이블 셀이 주 내용인 섹션**으로, python-docx가 단일 테이블을 하나의 섹션 텍스트로 직렬화한 결과 분할 단위(문단 경계) 탐지가 실패하여 2K chunk 분할이 적용되지 않음. 당시 Phase-9 구현은 문단 경계 기반 분할이어서 테이블 단독 섹션은 원자적 단위로 유지된다 (당시 원격 임베딩 공간의 컨텍스트 8,191토큰 제한 초과 — **임베딩 호출 시 자동 truncate** 발생, payload 본문은 전체 보존).
> - **영향 범위**: 검색 품질에는 영향 있음 (29K → 8K truncate로 섹션 후반부 텍스트 미반영). 향후 테이블 셀 기반 분할 로직 도입 시 해소 가능. 해당 시점의 관측으로 기록.
> - **재현성**: 동일 DOCX → 동일 29,572 토큰 섹션 산출. 분할 미적용도 결정적.

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | `{trNumber}-{sectionNumber}-{chunkIndex:03d}` | `38.903-5.2-001` |
| sectionId | String | `{trNumber}-{sectionNumber}` | `38.903-5.2` |
| trNumber | String | TR 번호 | `38.903` |
| trTitle | String | Phase-5에서 주입 | `<TR title>` |
| trVersion | String | Phase-5에서 주입 | `19.2.0` |
| trStatus | String | Phase-5에서 주입 | `Completed` |
| sectionNumber | String | 섹션 번호 (원문) | `5.2` |
| sectionTitle | String | 섹션 제목 | `<section title>` |
| level | Integer | Heading 레벨 (1~9) | 2 |
| parentSectionId | String | 상위 섹션 ID | `38.903-5` |
| tokenCount | Integer | 청크 토큰 수 | 1,234 |
| chunkIndex | Integer | 섹션 내 청크 인덱스 | 1 |
| totalChunks | Integer | 섹션 총 청크 수 | 1 |
| hasTable | Boolean | 테이블 포함 여부 | true |

### 3.3 KG 연결

```
[Qdrant ran5_tr_sections]            [Neo4j Phase-5 KG]
trNumber: "38.903"  ──────────→  (TechnicalReport {trNumber:"38.903"})
sectionId: "38.903-5.2"                         │
                                                ├── :HAS_TR_IMPACT → (TRImpact)
                                                │                       │
                                                │                       └── :IMPACTS_SPEC → (Spec)
                                                └── :TARGET_RELEASE → (Release)
```

### 3.4 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | `WG TR Section VDB` |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 페이로드 인덱스 | `trNumber`, `sectionId`, `level` |
| Qdrant 포트 | 6333 (공용 인스턴스) |

### 3.5 RAN5 규모 예측 (설계 가이드)

> 사전 스캔 기반 대략 추정 (TR별 원본 수치는 §Appendix B 참조). 실측치는 Appendix A에 기입.
> 합계 행은 파생 합산값이므로 생략. 실측 청크 합계는 Appendix A [P9-V06] 참조.

| TR | 유효 섹션 추정 | 청크 추정 (분할 포함) |
| --- | --- | --- |
| 38.903 | ~320 | ~350–450 (테이블 대형 섹션 분할) |
| 38.905 | ~90 | ~100–140 |
| 38.918 | ~130 | ~130–160 |

---

## Step-4 검증

---

### 4.1 성공 기준

| 기준 | 목표 | 실측 |
| --- | --- | --- |
| TR 파싱 | 전수 3건 | [P9-V01] |
| 총 섹션 수 (파싱된) | TR별 합산 | [P9-V02] |
| 제외 섹션 (Void/Container/<50tokens) | 품질 필터 | [P9-V03] |
| 유효 청크 대상 섹션 | 파싱 후 품질 필터 통과 | [P9-V04] |
| 거대 섹션 (10K+ 토큰) | 분할 대상 | [P9-V05] |
| 총 청크 | TR별 합산 | [P9-V06] |
| Qdrant 포인트 | 청크 수와 1:1 대응 | [P9-V07] (= [P9-V06]) |
| 토큰 (min/max/avg) | 정상 범위 | [P9-V11] |
| 메타 완전성 | trNumber/sectionId/trTitle/trVersion/text 누락 0 | [P9-V12] |
| CQ Recall@10 | PASS (FAIL 합리화 금지) | [P9-V08] |

### 4.2 CQ 시나리오 (Qdrant top-K 기반 expected 선정)

> CQ 개수는 TR 전수 ([P5-V01] 참조) × (시맨틱 + 필터) 조합으로 설계. 실측 CQ 개수/결과는 Appendix A 참조.
> expected는 RAN4 Phase-9 방식 적용: Qdrant 시맨틱 검색 top-K 중 query 관련성이 확인된 sectionId를 expected로 지정.
> Phase-5 Neo4j 쿼리는 필터 조건(trNumber) 및 K-1/K-2 검증에 사용.

| # | 검색 쿼리 | expected | selection_method |
| --- | --- | --- | --- |
| 001 | measurement uncertainty derivation FR2 UE conformance | 38.903 | Neo4j: `TechnicalReport {trNumber:"38.903"}` |
| 002 | test point derivation NR RF transmission reception | 38.905 | Neo4j: `TechnicalReport {trNumber:"38.905"}` |
| 003 | network slicing full stack testing UE | 38.918 | Neo4j: `TechnicalReport {trNumber:"38.918"}` |
| 004 | test tolerance measurement uncertainty relation | 38.903 | Neo4j: `trTitle CONTAINS "tolerance"` |
| 005 | application simulation statistical analysis | 38.918 | Neo4j: `trTitle CONTAINS "full stack"` |
| 006 | UE conformance test input contributions | 38.903, 38.905 | Neo4j: `trTitle CONTAINS "conformance"` |
| 007 (필터 테스트) | trNumber="38.905" AND "carrier aggregation" | 38.905 내 CA 섹션 | 메타 필터 + 시맨틱 |
| 008 (교차) | "38.903 연구가 38.521-1에 어떤 영향" | 38.903 본문 + TRImpact(38.903-38.521-1) | Phase-5 IMPACTS_SPEC 경유 |

### 4.3 메타데이터 필터링 테스트

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | trNumber="38.903" | 100% 해당 TR 청크만 반환 |
| F-2 | level=1 | Heading 1 청크만 |
| F-3 | sectionTitle CONTAINS "Annex" | Annex 섹션만 |
| F-4 | hasTable=true AND trNumber="38.903" | MU 수치표 포함 섹션 |

### 4.4 KG 연결 무결성

| 검증 | 방법 | 실측 |
| --- | --- | --- |
| K-1 | 모든 Qdrant trNumber ∈ Phase-5 `TechnicalReport.trNumber` | [P9-V09] |
| K-2 | 모든 sectionId 유일 (중복 0) | — |
| K-3 | parentSectionId 참조 무결성 (본 TR 내 존재) | — |
| K-4 | TRImpact.trNumber가 Qdrant 청크 trNumber와 일치 (HAS_TR_IMPACT→IMPACTS_SPEC) | [P9-V10] |

### 4.5 실측 검증 결과

설계 당시 기입 위치다. 저장된 판정은 Appendix A [P9-V08], 후속 검증은 [Step-3](../step3_validation.md)에 있다.

---

## Appendix A: 기준 수치

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P9-V01 | TR 파싱 수 | 3/3 (38.903, 38.905, 38.918) | |
| P9-V02 | 총 섹션 수 (파싱된) | 507 (38.903=298, 38.905=87, 38.918=122) | |
| P9-V03 | 제외 섹션 (Void/Container/<50tokens) | 211 (38.903=103, 38.905=21, 38.918=87) | |
| P9-V04 | 유효 청크 대상 섹션 | 296 | |
| P9-V05 | 거대 섹션 (10K+ 토큰) | 3 (38.903=2, 38.905=1) | |
| P9-V06 | 총 청크 수 | **379** (재측정; baseline 309 = 38.903=207, 38.905=67, 38.918=35) — TR별 분해는 재집계 필요 | |
| P9-V07 | Qdrant 포인트 수 | **379 (100% 일치, 재측정; baseline 309)** | |
| P9-V08 | CQ 결과 (Phase B) | **6/6 PASS (100%)** | |
| P9-V09 | KG K-1 (trNumber→TechnicalReport) | **3/3 PASS** | |
| P9-V10 | KG K-4 (HAS_TR_IMPACT→IMPACTS_SPEC) | 38.903→5, 38.905→3 Spec | |
| P9-V11 | 토큰 (min/max/avg) | 19 / 29,572 / 877 | |
| P9-V12 | 메타 완전성 (trNumber/sectionId/trTitle/trVersion/text) | OK (모두 0 누락) | |
| P9-V13 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_tr_sections.py::save_chunks` 직전 `enforce_hard_max(chunks)` 호출. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P9-V14 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |

---

## Appendix B: 사전 스캔 증거 (Spec 작성 시점)

| 항목 | 값 | 출처 |
| --- | --- | --- |
| TR 파일 수 | 3 | `ls data/corpus/tsg/RAN/formal/TR/RAN5/derived/` = 38.903 / 38.905 / 38.918 |
| 38.903 구조 | 2,399 paras / 254 tables / 331 headings / max H8 / 38,881 table cells | python-docx 스캔 |
| 38.905 구조 | 813 paras / 59 tables / 95 headings / max H9 / 16,098 table cells | python-docx 스캔 |
| 38.918 구조 | 760 paras / 52 tables / 134 headings / max H9 / 4,389 table cells | python-docx 스캔 |
| Phase-5 TR 노드 | 3 (38.903, 38.905, 38.918) | Neo4j `MATCH (t:TechnicalReport)` |
| Phase-5 TRImpact | 9 (38.903→5, 38.905→3, 38.918→1) | Neo4j `HAS_TR_IMPACT` |
| TR→TS IMPACTS_SPEC | 9 매핑 (38.521-1/-2/-3/-4, 38.522, 38.533) | Neo4j `IMPACTS_SPEC` |

> **사전 스캔 ↔ 파싱 후 감소 경로** — 위 사전 스캔의 `paras/tables/headings` 합계는 DOCX 원본의 물리 단위 집계이고, Appendix A [P9-V02]의 **총 섹션 수 507**은 heading(`Heading 1~9`)을 기준으로 파서가 논리 섹션으로 묶은 결과이다. 이후 [P9-V03] 제외 필터(Void/Container/<50 tokens)로 211 섹션이 제외되어 [P9-V04] **유효 296 섹션**이 남고, 거대 섹션 분할([P9-V05]) 및 테이블 병합 처리 후 최종 [P9-V06] baseline **309 청크** (재측정 시점 379 청크)로 귀결된다. 즉 `paras/tables/headings` 수치는 파싱 난이도 지표이지 청크 수와 직접 비례하지 않는다.
