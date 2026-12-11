# 현재 구현·산출물 대조

이하의 baseline·판정 기준·과거 실측 원문은 유지한다. 현재 현황은 [README](../README.md), [검증](../step3_validation.md)에 구분했다. 설계의 기대 효과를 측정된 검색 품질로 취급하지 않는다. 본문 앞 §4.1 의 CQ Recall@10 60% 는 설계 원문이다. 현재 검색 CQ 의 판정은 [검증](../step3_validation.md)의 criteria_gold 정의를 따른다.

현재 파일은 200,945개, Qdrant 는 199,684개다. 같은 ID의 본문 불일치 · 파일 전용 ID · Qdrant 전용 ID 0개는 지금 파일로 다시 재지 않은 앞 세대의 측정이다. 본문 50토큰 미만 2개가 있고 필수 필드 누락은 tdocNumber 0 · specNumber 0 · crNumber 0 · text 0개다. 검색 CQ 는 그 실행 시점의 컬렉션 `ran4_cr_chunks` 에 대해 criteria_gold 로 다시 실행했고, LLM 관련성 평가는 다시 돌리지 않았다.

현재 파일로 다시 잰 Appendix A 값은 다음과 같고, 아래 원문 표의 값은 다시 파싱하기 전 기록이다. [P8-V01] 13,952로, 지금 파서는 파일명이 아니라 Phase-4 기록으로 CR 을 먼저 식별한다(파일명 정규식만으로 식별되는 것은 13,556). 파서 입력 DOCX 14,155 가운데 203개는 식별자 없는 TSG 직접 제출 문서로 CR 이 아니다. [P8-V02] 200,945(header 13,984 + body 186,961)이며, 큰 헤더가 나뉜 CR 11개 때문에 header 가 CR 수보다 32개 많아 §4.5 H-1 은 header 청크를 가진 CR 수로 읽어야 성립한다. [P8-V03]~[P8-V06] CR 단위 A 106 · B 5,967 · C 6,656 · D 1,223(합 13,952). [P8-V07] 파싱 에러 0. [P8-V08] 본문 토큰 합계 256,420,155. [P8-V09] 본문 청크 평균 1,372. [P8-V10] 199,684. [P8-V12] 상한 초과 0(최대 tokenCount 6,499). [P8-V13] BAAI/bge-m3. [P8-V11] 검색 CQ 5/5 PASS(criteria_gold, FAIL 0 · not_testable 0, 그중 RAN4-CR-CQ-002 는 사후 수정 기준)이고 KG 점검은 PASS 3 · WARN 2 이며, CQ별 모집단 · k_min · 적중 수는 [검증](../step3_validation.md)에 적었다. 토큰은 저장 출력의 tokenCount(임베딩 토크나이저) 기준이며, 파서 로그의 토큰 합계는 HARD_MAX 분할 전 글자 수 // 4 어림이라 이 값과 다르다.

이전 데이터셋은 의미 검색 후보에서 기대 CR 을 골라 recall 을 쟀으므로 그 recall 은 독립적인 검색 품질 측정이 아니었다. 현재 데이터셋은 기대 목록을 두지 않고 5개 CQ 모두 `criteria_gold` 로 판정한다. 정답은 실행 때 Neo4j CR 메타데이터와 헤더 payload 로 만들며 벡터 유사도를 쓰지 않는다. RAN4-CR-CQ-002 는 결과 표본을 본 뒤 기준을 고쳐 `amended_post_hoc` 로 따로 보고한다. K-01은 전체 TDoc의 CR 노드 존재를 확인한다(Tdoc 라벨만 있는 노드는 찾은 것으로 세지 않는다). K-02는 릴리스별 Spec 중복 행을 집계한다. K-03은 절 ID 앞머리와 맞는 Phase-7 Spec 번호 가운데 가장 긴 것으로 범위를 정하므로 `38.101-1` 같은 하이픈 있는 TS도 범위에 넣고, set에서 최대 20개를 고르며 prefix fallback은 제한된 점만 읽는다. K-05는 `38.` Spec의 앞 최대 10개 CR을 표본으로 삼고, 표본이 하나 이상이며 모든 표본 CR에 `MODIFIES_SECTION` 관계가 있을 때 PASS다. K-01·K-02·K-04는 확인할 키가 하나 이상이며 모두 조회된 경우에, K-03은 설계 제외 후 확인할 절이 하나 이상이며 모두 조회된 경우에 PASS다. 전체 연결과 특정 절의 의미 일치 검사가 아니다. 현재 전체 절 집계는 하이픈이 있는 TS 번호도 Phase-7 Spec 목록과 대조해 포함한다.

---

# phase-8: CR VectorDB Construction (RAN4)

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-4 | CR 메타데이터 (Reason, Summary, Spec/Section 관계) | CR **변경 본문** 검색 불가 |
| Phase-6 | Tdoc 원문 시맨틱 검색 | **CR 변경 내용** 특화 검색 불가 |
| **Phase-8** | **CR 변경 본문 (header + body)** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| CR의 Reason/Summary 메타데이터 검색 (Phase-4) | CR 변경 본문의 시맨틱 검색 |
| CR이 수정한 Section 식별 (Phase-4) | "왜 변경했나" + "무엇을 변경했나" 통합 검색 |
| Tdoc 원문 검색 (Phase-6) | CR 특화 검색 (header/body 분리) |

### 0.3 전체 아키텍처

```
┌──────────────────────────────────────────────┐
│                  사용자 질문                  │
└──────────────────────────────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌────────────────┐        ┌─────────────────┐
│ Neo4j Phase-4  │        │ Qdrant Phase-8  │
│ CR 메타데이터  │        │ CR 변경 본문    │
│ Neo4j    │        │ ran4_cr_chunks  │
└────────────────┘        └─────────────────┘
```

### 0.4 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-4 CR KG | 필수 | CR 메타데이터 (Reason, Summary, Spec) |
| Phase-3 Section KG | **KG 연결 시나리오 필수** (청킹·임베딩만 하는 경우 선택) | CR→Section 변경 추적, sectionId 유효성 검증 |
| Phase-7 TS VDB | **Cross-DB 시나리오 전용 필수** (그 외 선택) | CR 변경 → TS 본문 교차 검색 |

**R-J8 sectionId 의존성 명확화**:

- Phase-8의 body 청크 메타데이터 `sectionId` 필드(§3.4.2)는 Phase-3에서 정의된 스키마 `{specNumber}-{sectionNumber}`를 **재사용**한다.
- 청킹·임베딩·Qdrant 적재 자체는 Phase-3 적재 없이 수행 가능하다. 그러나:
  - `sectionId` 값의 **유효성 검증**(실존하는 Section 노드인지)은 Phase-3 KG가 있어야 가능.
  - CR→Section 시나리오(§3.7.1 매핑)에 기반한 KG-VDB 조인 쿼리는 Phase-3 Section 노드 **필수**.
- 따라서 Phase-8 구축 시점에는 "선택"이지만, **KG 연결 기능을 사용하는 모든 다운스트림 시나리오**에서는 Phase-3이 실질 필수.

### 0.5 RAN4 고유 특성

| 특성 | RAN4 | 영향 |
| --- | --- | --- |
| CR 입력 | Phase-4 CRPack/CR 규모 ([P4-V* 참조]) | 대규모 |
| TDoc prefix | **R4-\d{7}** | 7자리 TDoc 패턴 |
| Spec 번호 패턴 | **38\d{3}(-\d)?** | 38.101-1 하이픈 포함 |
| Neo4j 포트 | **7690** | 환경변수 필수 |
| 컬렉션 | **WG CR Chunk VDB** | WG prefix |
| 도메인 | **RF/EMC CR** | 밴드 요구사항 변경 중심 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | CR 변경 내용(header + body) 시맨틱 검색 |
| 타겟 사용자 | 표준화 엔지니어, 특허/IP 담당자 |
| **대상 범위** | **RAN4 CR (5개 Release, Phase-4 CR 전수 — [P4-V* 참조])** |

### 1.2 검색 시나리오

### 시나리오 1: CR 변경 목적 검색 (header)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR2 밴드 추가 관련 CR의 변경 이유는?" | header 청크 (Reason + Summary) 반환 |
| "RRM 측정 요구사항 수정 이유" | Reason for change에서 관련 내용 검색 |

### 시나리오 2: CR 변경 내용 검색 (body)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.101-1에서 밴드 n87 추가 변경 내용" | body 청크 (Text Proposal) 반환 |
| "OTA 테스트 절차 수정 내용" | body 청크에서 관련 변경 검색 |

### 시나리오 3: header + body 통합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "왜 이 밴드가 추가되었고 어떤 내용이 변경되었나?" | header(이유) + body(변경) 통합 반환 |

---

### 1.3 포함/제외 범위

| 포함 | 제외 |
| --- | --- |
| CR header (Reason, Summary, Consequences) | Cover sheet (RP-xxx_cover.docx) |
| CR body (Text Proposal 변경 본문) | CR-Form 메타정보 (Category, Release 등) |
| 테이블/수식 텍스트 | Phase-4 기록과 파일명에서 CR 식별자를 모두 얻지 못한 문서 |
| | 이미지 바이너리 |
| | 변경 추적 표시가 있는 CR 의 표시 없는 절 (아래 주의) |

> 주의: 변경 추적 표시(삽입 · 삭제 · 이동 · 서식 변경)가 하나라도 있는 CR 에서 표시가 없는 절은 바뀐 자리를 찾기 쉽게 옮겨 적은 표준 글이고 그 CR 이 바꾼 글이 아니므로 Strategy C 본문 청크로 만들지 않는다(`cr_revision_marks`). 표시가 하나도 없는 CR 은 모든 절을, 표시가 있는 CR 에서도 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 글자에 밑줄 · 취소선을 직접 건 절(변경 추적 없이 손으로 적은 고침)은 남긴다. 첫 제목 앞 글은 늘 남기고 Strategy B · D 는 그대로다. 글자 색과 형광 강조는 판정에 쓰지 않는다(색은 ASN.1 · 참조 글에 늘 붙고, 형광 강조는 생략 표지에 붙는다). 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별(tdocNumber · specNumber · 절 번호)로 남고, 청크 파일 metadata 의 같은 이름 칸에는 뺀 절 수가 남는다.
>
> 근거: 이 WG CR 무작위 60 건 표본에서 15 건이 395 절을 뺐다. 뺀 절은 옮겨 적은 절 · 제목만 있는 상위 절 · 변경 표지였고, 표 제목에 제목 서식을 단 바뀌지 않은 줄(`R4-1712003`)도 함께 빠진다.

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| CR DOCX | CR 입력 디렉토리 (Release/TSG/RP별 하위 폴더) |
| 총 파일 수 | Phase-4 CR 입력 규모 ([P4-V* 참조]) |
| Release | Rel-15, 16, 17, 18, 19 |
| 파일명 패턴 | `{specNum}_CR{num}_(Rel-{N})_R4-{7digit}.docx` |

### 2.2 파일명 정규식 (RAN4 고유)

파일명은 보조 식별 경로다. 현행 파서는 Phase-4 기록을 우선하고, 같은 CR의 사본도 Phase-4에 기록된 파일을 선택한다.

```
(\d{5}(?:-\d)?)_CR(\d+(?:r\d+)?)_\(Rel-\d+\)_\s*(R4-\d{7})
```

- `\d{5}(?:-\d)?` — specNumber: 38133 또는 38101-1
- `R4-\d{7}` — RAN4 TDoc 번호 (7자리)

### 2.3 Phase-4 메타데이터

| 소스 | 경로 | 내용 |
| --- | --- | --- |
| cover_sheets.json | CR 파싱 출력 디렉토리 | CRPack ([P4-V* 참조]) |
| cr_documents.json | CR 파싱 출력 디렉토리 | CR ([P4-V* 참조]) |

---

## Step-3 저장 구조

---

### 3.1 2-청크 아키텍처 (Header + Body)

모든 CR에 대해 **header 청크**(Reason + Summary + Consequences)와 **body 청크**(변경 본문)를 분리 생성.
- "왜 변경했나"(header) 와 "무엇을 변경했나"(body)를 독립적으로 검색 가능.

### 3.2 4-Strategy 청킹

| Strategy | 조건 | 구성 | 수량 |
| --- | --- | --- | --- |
| A | body < 100 토큰 | header 1청크만 | [P8-V03] |
| B | body < 2K 토큰 | header 1 + body 1 | [P8-V04] |
| C | headings ≥ 2 | header 1 + body N (섹션별) | [P8-V05] |
| D | headings 0-1 & body ≥ 2K | header 1 + body N (토큰 분할) | [P8-V06] |

### 3.3 chunkId

- Header: `{tdocNumber}-header`
- Body: `{tdocNumber}-body-{index:03d}` (index 는 000 부터)
- HARD_MAX 로 나뉜 조각: 부모 ID 뒤에 `-{n:03d}`(001 부터, 겹치면 다음 빈 번호. 예 `{tdocNumber}-header-001`, `{tdocNumber}-body-002-001`)

> **E-7 Known Limitation (Phase-6 TDoc 컬렉션과의 CR 이중 적재)**:
> - **현상**: CR TDoc은 Phase-6 `WG TDoc VDB`에 "Text Proposal 본문"(chunkId=`{tdocNumber}-{idx:03d}`)으로도, Phase-8 `WG CR Chunk VDB`에 header+body 4-Strategy 청크로도 적재된다. 동일 `tdocNumber`가 두 컬렉션에 병존.
> - **의도**: TDoc 맥락 검색(Phase-6)과 CR 구조화 검색(Phase-8)의 **책임 분리**. 두 컬렉션은 경쟁이 아닌 계층이다.
> - **검색 결합 정책**: 상위 오케스트레이션은 CR 특화 질의(Reason/Summary/Strategy별) → Phase-8 우선, Agenda·회의 맥락 질의 → Phase-6 우선. 결과 통합 시 `tdocNumber` 기준 dedup 후 Phase-8 메타(crNumber, sectionId, strategy) 우선 노출.
> - **갱신 동기화**: Phase-10/11 재실행 시 `WG TDoc VDB`와 `WG CR Chunk VDB`를 **동시 갱신** 필수. 한쪽만 갱신하면 검색 결과 stale mismatch.
> - **관련 참조**: Phase-6 spec §3.1 동일 블록.

### 3.4 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG CR Chunk VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |

---

## Step-4 검증

---

### 4.1 성공 기준

| 기준 | 목표 |
| --- | --- |
| 파싱 성공률 | ≥95% |
| 청크 토큰 정상 범위 | ≥90% |
| CQ Recall@10 | ≥60% |

### 4.2 CQ

Qdrant 적재 완료 후 Neo4j KG 기반 독립 설계 CQ로 검증. 현재 데이터셋은 기대 목록(expected_tdocs)을 두지 않고 모든 CQ 를 `criteria_gold` 로 판정한다. 정답은 실행 때 Neo4j CR 메타데이터와 헤더 payload 로 만들며 벡터 유사도를 쓰지 않는다(정의는 [검증](../step3_validation.md)).
이전 설계는 expected_tdocs 를 Neo4j 에서 CR 의 reasonForChange/summaryOfChange 키워드로 골랐다.

### 4.3 실측 파싱 결과

| 항목 | 값 |
| --- | --- |
| CR 입력 | [P8-V01] (파일명 파싱 성공) |
| 파싱 에러 | [P8-V07] |
| 총 청크 | [P8-V02] (헤더 + 본문) |
| 본문 토큰 합계 | [P8-V08] |
| 본문 청크 평균 토큰 | [P8-V09] |
| Qdrant | [P8-V10] |
| CQ | [P8-V11] (시맨틱 한계 — CR 변경 텍스트 유사 분산) |

---

## Step-2 데이터 소스 상세

---

### 2.1 대상 TS (RAN4 CR이 수정하는 TS)

| TS | 도메인 |
| --- | --- |
| 38.101-1 | FR1 UE TX/RX |
| 38.101-2 | FR2 UE TX/RX |
| 38.101-3 | Range 1/2 interworking UE RF |
| 38.101-4 | Performance |
| 38.101-5 | NTN UE |
| 38.104 | BS TX/RX |
| 38.133 | RRM 요구사항 |
| 38.141-1/2 | BS 적합성 |
| 38.151~195 | OTA/성능/IAB |
| 기타 (38.176, 38.181 등) | 부속 규격 |

### 2.2 CR 문서 공통 구조

| Part | 내용 | 청크 |
| --- | --- | --- |
| Cover Sheet (CR-Form) | 메타데이터 (Title, Source, Category 등) | ❌ (KG 영역) |
| Reason for change | 변경 이유 | ✅ Header |
| Summary of change | 변경 요약 | ✅ Header |
| Consequences if not approved | 미승인 시 영향 | ✅ Header |
| Clauses affected | 영향받는 절 번호 | ✅ Body 메타데이터 |
| Other comments | 기타 의견 | ✅ Header |
| === Part 1 → Part 2 분리점 === | | |
| Text Proposal | 변경 본문 (Heading 0~N개) | ✅ Body |

### 2.3 Part 1 → Part 2 분리점

Part 1(메타데이터)에서 Part 2(변경 본문)로의 분리는 CR form 표로 정한다. 「Reason for change」 · 「Summary of change」 가 든 마지막 표와, 그 뒤에 이어지는 「Other specs」 · 「Change history」 · 「revision history」 표까지가 Part 1 이고, 그다음 요소부터 Part 2 다(`find_last_form_table_index`). 아래 대시 꼴은 분리점이 아니라 Part 2 안의 변경 표지다:

| 마커 | 정규식 | 설명 |
| --- | --- | --- |
| next change | `^-{2,}\s*next\s+change` | 변경 시작 |
| unchanged | `^-{2,}\s*unchanged` | 미변경 영역 |
| first change | `^-{2,}\s*first\s+change` | 첫 변경 |
| start of change | `^-{2,}\s*start\s+of` | 변경 시작 |
| end of change | `^-{2,}\s*end\s+of` | 변경 끝 |
| new clause | `^-{2,}\s*new\s+clause` | 새 절 추가 |

> 이 대시 꼴은 파서에서 변경 표지 판정의 대시 규칙(`MARKER_RE`)으로만 쓴다. 표지로 판정한 문단 · 표 행은 변경 본문 청크에 넣지 않는다(§2.6.4).

---

### 2.4 Part 2: 변경 본문 구조

### 2.4.1 Heading 구조

Text Proposal 내부의 섹션 헤딩은 두 가지 패턴:
1. **Style 기반**: `Heading 1`, `Heading 2`, ...
2. **번호 기반**: `5.2.3`, `8.1.1.1` (정규식 매칭)

### 2.4.2 Heading 없는 CR

Heading이 없는 CR도 본문 길이에 따라 A(<100토큰), B(<2K토큰), D(그 이상)로 나뉜다.

---

### 2.5 변경 본문 토큰 분포

변경 본문은 길이별로 4개 Strategy(A/B/C/D)에 매핑된다. 짧은 헤더 전용은 Strategy A, 일반 본문은 단일 청크 Strategy B, 대형 본문은 Section 분할 Strategy C 또는 토큰 분할 Strategy D. 구간별 분포 실측은 Appendix A 참조.

### 2.5.1 본문 토큰 합계

- **총 본문 토큰**: [P8-V08]
- **본문 청크 평균**: [P8-V09]

---

### 2.6 특수 요소 처리

### 2.6.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 지운 수식 | 변경 표시 `w:del` 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 넣는다 (§2.6.3) |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 절 제목 | 제목의 수식은 넣지 않는다 (§2.6.3) |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 변경 본문 청크의 제자리에 넣는다(`docx_text.chunk_text(deleted=MARK)`). 지운 변경 표시 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 든다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 고르는 CR 문서 14,157 개(`collect_cr_files`)를 경로 글자 순으로 늘어놓고 47 개마다 하나씩 고른 300 개를 쟀다. 99 개 문서에 수식이 있다. 지우지 않은 수식 4,993 개(OMML 3,049 · 수식 개체 1,944) 가운데 4,482 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 2,708 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 1,086 개 가운데 742 개(68.3%)가 수식에만 나온다(37941_CR0013r2_(Rel-15)_R4-2017683.docx 는 수식 366 개, 식별자 191 개 가운데 124 개). 이 수와 따로, 표본에는 지운 변경 표시 안의 수식이 OMML 24 · 수식 개체 114 개 있고, 이 수식은 `[DEL]…[/DEL]` 안에 든다. 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 청크를 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 CR 양식 표와 변경 본문 밖 글의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

### 2.6.2 테이블 처리

RAN4 CR은 **밴드 요구사항 테이블**을 다수 포함:
- Maximum output power 테이블
- Spurious emission 테이블
- 밴드 조합 (CA/DC) 테이블

| 처리 | 설명 |
| --- | --- |
| 텍스트 추출 | 셀별 텍스트를 청크에 포함 |
| 헤더 보존 | 컬럼 헤더로 컨텍스트 유지 |
| 캡션 | "Table N: ..." 형식 추출 |

### 2.6.3 변경 표시(ins/del) 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | 들어간 글과 지운 글을 모두 변경 본문 청크에 넣는다. 지운 글은 `[DEL]…[/DEL]` 표지로 구분한다 |
| **읽는 방식** | 변경 본문 문단과 표 칸 문단은 `docx_text.chunk_text(deleted=MARK)` 로 읽는다. 들어간 글(`w:ins`)은 그대로 넣고, 지운 글(`w:del`)은 `[DEL]…[/DEL]` 로 감싸 제자리에 넣는다. 지운 글 안의 수식도 같은 표지 안에 든다 |
| **지운 표 행** | 행 지움 표시(`w:trPr/w:del`)가 있는 행은 칸 글 전체를 `[DEL]…[/DEL]` 로 한 번 감싼다(`docx_text.table_rows(deleted=MARK)`) |
| **제목** | 절 제목은 지운 글과 수식을 빼고 읽는다. 그렇게 읽어 빈 제목(CR 이 통째로 지운 절)이면 지운 글까지 읽는다 |
| **CR 양식 끝 판별** | CR 양식 표 뒤 빈 문단 판별도 지운 글과 수식을 빼고 읽는다(`docx_text.paragraph_text(math=False)`) |
| **태그 짝** | 문서 XML 에 짝이 맞지 않는 닫는 태그가 있어 읽지 못하면 그 태그를 빼고 다시 읽는다(`docx_text.repair_tag_balance`) |
| **근거** | 지운 글은 CR 이 바꾸기 전의 글이다. 들어간 글만 넣으면 무엇을 무엇으로 바꿨는지가 청크에서 빠진다 |
| **메타데이터** | 블록별 changeType(ins/del/unchanged) 필드는 두지 않는다. 지운 글은 청크 본문의 `[DEL]…[/DEL]` 표지로 구분한다 |

### 2.6.4 변경 표지 문단 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | 바뀐 자리의 시작 · 끝 · 생략을 알리는 변경 표지(「<End of modified section 1>」 · 「<< Unchanged sections omitted >>」 등)는 변경 본문 청크에 넣지 않는다. 문단, 문단에 고정된 글상자 글, 표 행에 같은 판정(`_is_change_marker`)을 건다 |
| **판정 규칙** | RAN1 Phase-8 파서와 같은 규칙이다(대시 규칙 · 낱말 규칙 · 동반 단어 · 붙여 쓴 낱말 · 절 번호 · `omit` · 본문으로 두는 꼴 · 표 행). 규칙 전문은 [RAN1 CR Spec](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 에 있다 |

---

### 2.7 Phase-4 온톨로지 매핑

| Phase-4 KG | Phase-8 청크 메타데이터 |
| --- | --- |
| CR.tdocNumber | tdocNumber |
| CR.crNumber | crNumber |
| CR.reasonForChange | header 청크 본문 |
| CR.summaryOfChange | header 청크 본문 |
| CR.clausesAffected | clausesAffected (배열) |
| CR.targetRelease | release |
| CR.workItemCode | workItem |
| CR.affectsCoreSpec | spec |
| CR.affectsTestSpec | testSpec (선택) |

---

## Step-3 저장 구조 상세

---

### 3.1 청크 단위

### 3.1.1 기본 원칙

각 CR은 **header 영역 + body 영역**으로 분리한다. 최종 header·body 청크 수에는 HARD_MAX 분할이 반영된다:
- **Header**: Reason + Summary + Consequences (변경 의도)
- **Body**: Text Proposal (실제 변경 내용)

### 3.1.2 Phase-7과의 차이

| 항목 | Phase-7 (TS) | Phase-8 (CR) |
| --- | --- | --- |
| 분할 단위 | Section | header / body 분리 |
| 청크당 메타 | sectionId | tdocNumber + crNumber |
| 검색 패턴 | 섹션 본문 | 변경 의도 + 변경 내용 |

---

### 3.2 4-Strategy 청킹 (RAN4 실측)

### Strategy A: 헤더 전용 ([P8-V03], body < 100 토큰)
- 본문이 너무 짧아 별도 body 청크를 만들지 않음
- 청크: header 1개
- 본문(100 토큰 미만)은 header 텍스트 끝에 `Change text: {본문}` 으로 붙여 임베딩하고, bodySnippet 에도 전체를 둔다. 변경 표지 문단을 본문 토큰에서 빼면 B 였던 짧은 CR 이 A 로 내려오므로(예: R4-1913520), 붙이지 않으면 그 변경 내용이 검색되지 않는다.

### Strategy B: 단일 청크 ([P8-V04], body < 2K 토큰)
- 본문이 작아 분할 불필요
- 청크: header 1 + body 1

### Strategy C: Section 분할 ([P8-V05], headings ≥ 2)
- 본문에 명확한 섹션 구조 존재
- 청크: header 1 + body N (섹션별)

### Strategy D: 토큰 기반 분할 ([P8-V06], headings 0~1 & body ≥ 2K)
- 섹션 구조 없거나 단일 + 본문이 큼
- 청크: header 1 + body N (~2K 토큰 기준 분할)

---

### 3.3 청크 크기 제한

| 항목 | 값 | 비고 |
| --- | --- | --- |
| header 상한 | HARD_MAX 적용 | Reason+Summary+Consequences를 유지하며 초과 시 분할 |
| body 최소 | 100 토큰 | 미만 시 Strategy A |
| body 최대 (Strategy B) | 2,000 토큰 | 초과 시 C 또는 D |
| body 분할 목표 (D) | 2,000 토큰/청크 | |
| 분할 오버랩 | 200 토큰 (`SPLIT_OVERLAP`) | 문맥 유지. 앞 조각 끝에서 200 토큰 안에 드는 문단들을 다음 조각에 넘기고, 끝 문단 하나가 넘으면 그 끝 800 자만 넘긴다 |
| 분할 최소 새 글 | 50 토큰 (`MIN_CHUNK_TOKENS`) | 다음 문단을 넣으면 분할 목표를 넘어도, 넘겨받은 오버랩을 뺀 새 글이 이 값 미만이면 끊지 않는다(`split_by_tokens`, 전략 C 초과 절과 전략 D) |
| HARD_MAX (절대 상한) | [P8-V12] 토큰 | CR 별(TDoc) header 목록과 body 목록에 따로 건다(`_harden_keep_prefix`). 상한을 넘는 청크가 없으면 공용 `enforce_hard_max` 결과 그대로다. 넘는 청크는 첫머리 CR 표지(header `[CR x for spec]`, body `[CR x …]`. 제목이 있으면 `[CR x for spec] 제목` 과 전략별 둘째 줄(B `Clauses affected: …`, C `Section …`, D `Part i/N`)까지 표지로 본다)를 떼고 상한에서 표지 토큰을 뺀 크기로 공용 함수로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 조각 ID 는 부모 ID 에 `-NNN` 을 붙이고(겹치면 다음 빈 번호) 목록 전체의 chunkIndex · totalChunks 를 다시 매기며, 전략 D 의 `Part i/N` 은 최종 본문 순번 · 개수로 고친다. 표지를 붙인 조각이 상한을 넘으면 넘은 만큼 자르는 크기를 줄여 다시 자른다 |
| EMBEDDING_MODEL | [P8-V13] | 모델 한계 8,192 토큰 |

---

### 3.4 메타데이터 스키마

### 3.4.1 공통 메타데이터 (모든 청크)

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | 청크 ID | R4-2104450-header |
| tdocNumber | String | TDoc 번호 | R4-2104450 |
| crNumber | String | CR 번호 | CR1234 |
| specNumber | String | 대상 TS | 38.101-1 |
| chunkType | String | header / body | header |
| strategy | String | A / B / C / D | B |
| tokenCount | Integer | 토큰 수 | 450 |

### 3.4.2 Body 청크 추가 메타데이터

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| clausesAffected | Array[String] | 영향 절 번호 ["5.2.1", "5.2.2"] |
| sectionIds | Array[String] | 영향 절 연결 키 목록 ["38.101-1-5.2.1"] |
| chunkSectionId | String | Strategy C에서 이 청크에 해당하는 절 키 |
| sectionTitle | String | 섹션 제목 |
| chunkIndex | Integer | body 청크 순서 |
| totalChunks | Integer | 전체 body 청크 수 |

### 3.4.3 Header 청크 추가 메타데이터

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| bodySnippet | String | 변경 본문 발췌 (Strategy A는 본문 전체) |
| crPackId | String | Phase-4가 선택한 CRPack |
| tsgMeeting | String | 선택 팩의 TSG 회의 |

Reason·Summary·Consequences는 별도 camelCase 필드 대신 공통 `text` 안의 표지 있는 글로 저장한다. 위 표는 파서의 `CRChunk` 필드이며, 실제 청크 예시는 §3.8을 따른다.

---

### 3.5 chunkId 생성 규칙

| 청크 종류 | 패턴 | 예시 |
| --- | --- | --- |
| Header | `{tdocNumber}-header` | R4-2104450-header |
| Body | `{tdocNumber}-body-{index:03d}` (000 부터) | R4-2104450-body-000 |
| HARD_MAX 조각 | `{부모 chunkId}-{n:03d}` (001 부터) | R4-2104450-header-001 |

> Strategy A는 header만 생성, body 없음
> Strategy B는 body-000 1개만
> Strategy C/D는 body-000, body-001, ... 다중

---

### 3.6 Qdrant 컬렉션 설계

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG CR Chunk VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 인덱스 | tdocNumber, crNumber, spec, release, chunkType |

---

### 3.7 KG 연결 설계

```
[Qdrant 청크]                       [Neo4j Phase-4 KG]
tdocNumber: "R4-2104450" ──────→ (CR {tdocNumber: "R4-2104450"})
crNumber: "CR1234"                          │
spec: "38.101-1"                            ├── :AFFECTS_CORE_SPEC → (Spec)
clausesAffected: ["5.2.1"]                  ├── :MODIFIES_SECTION → (Section)
sectionId: ["38.101-1-5.2.1"]              └── :BELONGS_TO_CR_PACK → (CRPack)
```

### 3.7.1 sectionId 매핑

`clausesAffected` (예: "5.2.1") + `spec` (예: "38.101-1") → `sectionId` (예: "38.101-1-5.2.1")

Phase-3 KG의 Section 노드와 직접 연결 가능 → Phase-7 (TS Section VDB) 교차 검색 가능

---

### 3.8 청크 예시

### Header 청크 예시

```json
{
  "chunkId": "R4-2104450-header",
  "chunkType": "header",
  "tdocNumber": "R4-2104450",
  "specNumber": "38.101-1",
  "crNumber": "CR0123",
  "category": "F",
  "workItem": "NR_redcap-Core",
  "meeting": "RAN4#98-e",
  "source": "(제출 회사)",
  "title": "(CR 제목)",
  "clausesAffected": ["5.2.1.4", "5.2.1.5"],
  "sectionIds": ["38.101-1-5.2.1.4", "38.101-1-5.2.1.5"],
  "chunkSectionId": "",
  "chunkIndex": 0,
  "totalChunks": 0,
  "strategy": "B",
  "bodySnippet": "(본문 앞부분)",
  "crPackId": "RP-210000",
  "tsgMeeting": "RAN#92",
  "text": "[CR CR0123 for 38.101-1]\nReason for change: Half-duplex FDD switching time...\nSummary of change: Add switching time requirement for RedCap UE...\nConsequences if not approved: RedCap UE performance unclear",
  "tokenCount": 234
}
```

### Body 청크 예시 (Strategy C)

```json
{
  "chunkId": "R4-2104450-body-001",
  "chunkType": "body",
  "tdocNumber": "R4-2104450",
  "specNumber": "38.101-1",
  "crNumber": "CR0123",
  "category": "F",
  "workItem": "NR_redcap-Core",
  "meeting": "RAN4#98-e",
  "source": "(제출 회사)",
  "title": "",
  "clausesAffected": ["5.2.1.4", "5.2.1.5"],
  "sectionIds": ["38.101-1-5.2.1.4", "38.101-1-5.2.1.5"],
  "chunkSectionId": "38.101-1-5.2.1.4",
  "chunkIndex": 1,
  "totalChunks": 3,
  "strategy": "C",
  "bodySnippet": "",
  "crPackId": "",
  "tsgMeeting": "",
  "text": "[CR CR0123 for 38.101-1] (CR 제목)\nSection 5.2.1.4\n(Text Proposal 본문)",
  "tokenCount": 1450
}
```

---

## Step-4 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step-1 검색 시나리오 작동 확인 |
| 방법 | CQ 시나리오별 테스트 케이스 + 메타데이터 필터 + KG 일관성 |

### 4.2 성공 기준

| 지표 | 기준 |
| --- | --- |
| 검색 CQ | `criteria_gold` 판정 PASS(정의는 [검증](../step3_validation.md), 이전 설계의 Recall@10 기대 CR 1건 이상 기준은 쓰지 않는다) |
| 메타데이터 정확성 | 100% (필수) |
| KG 연결 키 매칭 | sectionId → Section 노드 |

### 4.3 CQ 시나리오 — 초기 기대 목록 설계

| # | 시나리오 | 검증 방법 | expected 선정 |
| --- | --- | --- | --- |
| CQ-001 | FR2 밴드 추가 변경 | Vector 단독 | Neo4j: CR.reasonForChange CONTAINS 'FR2' |
| CQ-002 | RedCap RF 요구사항 변경 | Vector 단독 | Neo4j: CR.reasonForChange CONTAINS 'RedCap' |
| CQ-003 | NTN UE 요구사항 변경 | Vector + 메타 | Neo4j: spec=38.101-5 + CONTAINS 'NTN' |
| CQ-004 | OTA 테스트 절차 변경 | Vector 단독 | Neo4j: CR.reasonForChange CONTAINS 'OTA' |
| CQ-005 | Header vs Body 매칭 | 2-청크 구조 검증 | chunkType 필터 |

현행 `criteria_gold` 판정은 [검증 안내](../step3_validation.md)를 따른다. 아래 기대 목록 방식과 사후 수정 여부는 문서 앞의 측정 구분을 적용한다.

> 실측 CQ PASS 결과는 [P8-V11] 참조 (시맨틱 한계로 일부 FAIL — CR 변경 텍스트 유사 분산).

### 4.4 메타데이터 필터링 테스트

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | specNumber="38.101-1" | 100% 정확 |
| F-2 | release="Rel-18" | 해당 릴리스만 |
| F-3 | chunkType="header" | header 청크만 |
| F-4 | strategy="C" | Section 분할 청크만 |

### 4.5 2-청크 구조 검증

HARD_MAX 이후 조각 수와 CR 수를 구분하여 확인한다:

| 검증 | 방법 |
| --- | --- |
| H-1 | header 청크를 가진 고유 CR 수 = [P8-V01] |
| H-2 | body 청크를 가진 고유 CR 수 = Strategy B/C/D의 CR 수 합 |
| H-3 | tdocNumber별 header 1개 이상, HARD_MAX 분할 ID 중복 없음 |
| H-4 | tdocNumber별 body N개 (전략에 따라) |

### 4.6 Strategy 분할 결과 검증

| 검증 | 방법 |
| --- | --- |
| S-1 | Strategy A 청크 = [P8-V03] (header만) |
| S-2 | Strategy B 청크 = [P8-V04] (header 1 + body 1) |
| S-3 | Strategy C 청크 ≥ [P8-V05] × 2 (header + body N) |
| S-4 | Strategy D 청크 ≥ [P8-V06] × 2 (header + body N) |

---

## Appendix A: 기준 수치

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P8-V01 | CR 입력 (파일명 파싱 성공) | 12,266 | 파일명 정규식 R4-\d{7} 매칭. Phase-4 [P4-V01]=12,289 (unique 파싱 완료 CR) 대비 23건 감소. 차이 사유: Phase-4는 파일 내용 기반 unique CR 확정 결과이고, Phase-8은 VDB 적재 전 **파일명 R4-\d{7}** 패턴 추출 성공 건만 집계. 파일명이 비표준(RP-XXXXXX, 38817-XX_CR 형식 등)인 23건은 Phase-4 파싱에는 포함됐으나 Phase-8 파일명 규칙에 미해당. 원본 에러 목록은 `vectordb/parsed/cr/RAN4/parse_stats.json` 참조. |
| P8-V02 | 총 청크 | 108,821 | header 11,734 + body 97,087 |
| P8-V03 | Strategy A | 62 | body < 100 tok |
| P8-V04 | Strategy B | 4,989 | body < 2K tok |
| P8-V05 | Strategy C | 4,122 | headings ≥ 2 |
| P8-V06 | Strategy D | 2,561 | headings 0-1 & body ≥ 2K |
| P8-V07 | 파싱 에러 | 532 | 4.3% (특수 파일명, 비표준 형식) |
| P8-V08 | 본문 토큰 합계 | 118,300,752 | 1억 1,830만 |
| P8-V09 | 본문 청크 평균 | 1,218 tok/chunk | |
| P8-V10 | Qdrant 포인트 | 172,679 | ran4_cr_chunks (CR ZIP recovery 후 정본; orphan 33 정리 후). 직전 154,814 (재측정, Phase-11 incremental update + HARD_MAX 분할 반영). 분포: header 11,744 + body 143,070 (Qdrant facet `chunkType` 실측, recovery 후 미재측정). `_v2Split=true` 42,854건 (HARD_MAX 분할 영향). 초판 115,460 대비 +57,219. [복구 당시 측정 근거](../../../../../../common/baselines/README.md#cr-zip-recovery-measurement) |
| P8-V11 | CQ | 5/5 PASS (search) | v4.0 실측 (`logs/tsg/RAN/formal/RAN4/phase-8/cq_search_results.json`). 이전 "1/5 PASS" 및 "4/5 PASS + 1/5 PARTIAL"은 stale. Search CQ-001~005 전부 PASS. KG CQ(K-01/K-03/K-04)는 3건 WARN — 섹션 매핑 부분 누락(파싱 한계). |
| P8-V12 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_cr_chunks.py` 가 chunks 저장 직전 CR 별(TDoc) header 목록과 body 목록에 따로 `_harden_keep_prefix` 를 건다. 상한을 넘는 청크는 첫머리 CR 표지를 떼고 공용 `enforce_hard_max` 로 자른 뒤(단일 paragraph 초과 시 행/문자 단위 강제 split) 조각마다 표지를 다시 붙인다. 상세는 §3.3 HARD_MAX 행(Step-3 상세). 저장 출력의 상한 초과 청크는 0개다(최대 tokenCount 6,499). 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V13 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |
