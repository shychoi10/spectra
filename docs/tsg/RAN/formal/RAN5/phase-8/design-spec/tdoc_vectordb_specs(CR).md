# RAN5 Phase-8: CR Vector DB 설계와 측정 이력

## 현재 절차와 이전 산출물 대조

이하의 baseline·판정 기준·과거 실측 원문은 유지한다. 현재 현황은 [README](../README.md), [검증](../step3_validation.md)에 구분했다. 설계의 기대 효과를 측정된 검색 품질로 취급하지 않는다. 본문 §4.1 의 CQ Recall@10 행은 설계 원문이며, 현재 검색 CQ 의 판정은 [검증](../step3_validation.md)의 criteria_gold 정의를 따른다.

이전 대조 기록의 파일은 267,849개, Qdrant도 267,849개였으며 같은 ID의 본문 불일치, 파일 전용 ID, Qdrant 전용 ID는 모두 0개다. 본문 50토큰 미만 37,170개(모두 짧은 절을 합치지 않는 전략 C 의 절 청크)가 있고 필수 필드 누락은 tdocNumber 0 · specNumber 0 · crNumber 0 · text 0개다. specNumber 는 파일 · Qdrant 모두 63종이고 빈 값은 0개이므로, 아래 원문의 [P8-V13] 113,183 과 [P8-V18] · 각주의 빈값 4,899 · 41 은 다시 적재하기 전 산출에 대한 값이다. 이 대조 시점에는 다시 적재한 컬렉션의 검색·LLM 평가를 수행하지 않았다. 이후 280,129개 입력과 검색 CQ 기록은 [운영 개요](../README.md)와 [검증](../step3_validation.md)의 후속 측정 절을 따른다.

이전 데이터셋은 metadata.selection_method 에 적은 대로 Qdrant top-K 검색 결과에서 관련성이 확인된 CR을 기대 답으로 골랐으므로 그 recall은 독립적인 검색 품질 측정이 아니었다. 과거 6/6 PASS를 위해 기대 답을 다시 선정한 이력을 현재의 개선 효과로 쓰지 않는다. 현재 데이터셋은 이 설계의 Recall 기준 대신 기대 목록 없이 6개 CQ 모두 `criteria_gold` 로 판정한다. 정답은 실행 때 Neo4j CR 메타데이터와 헤더 payload 로 만들며 벡터 유사도를 쓰지 않는다. K-01은 TDoc set에서 최대 100개를 고르고 90% 이상 있으면 PASS다. K-02는 `38.5`·`38.9` Spec 번호의 존재를 키별 한 행으로 확인한다. 과거 릴리스별 중복 노드 집계에서 나온 WARN과 현행 존재 판정을 구분하며, K-01의 최대 100개 TDoc 표본과 전체 ID 조회도 각 범위로 읽는다. 절 ID의 정확한 노드 연결이나 의미 일치를 새로 검증하지 않았다.

---

## 설계 당시 본문

<!-- VectorDB Spec 스냅샷: 본 Spec의 모든 수치는 Appendix A 기준 시점 스냅샷이며, 타 Phase 수치는 V-ID로 참조한다. -->

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-4 | CR 메타데이터 (Reason, Summary, Spec/Section 관계) | CR **변경 본문** 검색 불가 |
| Phase-6 | Tdoc 원문 시맨틱 검색 (Phase-6 스냅샷 참조) | **CR 변경 내용** 특화 검색 불가 |
| Phase-7 | TS Section 본문 시맨틱 검색 (Phase-7 스냅샷 참조) | CR 변경 맥락 불포함 |
| **Phase-8** | **CR 변경 본문 (header + body) 시맨틱 검색** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| CR의 Reason/Summary 메타데이터 검색 (Phase-4) | CR 변경 본문의 시맨틱 검색 |
| CR이 수정한 Section 식별 (Phase-4) | "왜 변경했나" + "무엇을 변경했나" 통합 검색 |
| Tdoc 원문 검색 (Phase-6) | CR 특화 검색 (header/body 분리) |
| TS Section 본문 검색 (Phase-7) | CR 변경 → TS Section 교차 검색 |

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
│ Neo4j    │        │ ran5_cr_chunks  │
└────────────────┘        └─────────────────┘
```

### 0.4 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-4 CR KG | 필수 | CR 메타데이터 (Reason, Summary, Spec) |
| Phase-3 Section KG | 선택 | CR→Section 변경 추적 |
| Phase-7 TS VDB | 선택 | CR 변경 → TS 본문 교차 검색 |

### 0.5 RAN5 고유 특성

| 특성 | RAN5 | 영향 |
| --- | --- | --- |
| CR 입력 | **DOCX** (P8-V01 참조) | 대규모 (CR 중심 WG) |
| TDoc prefix | **R5-\d{6}** | 6자리 TDoc 패턴 |
| Spec 번호 패턴 | **38\d{3}(-\d)?** | 38.521-1 하이픈 포함 |
| Neo4j 포트 | **7691** | axis 레지스트리에서 조회 |
| 컬렉션 | **WG CR Chunk VDB** | WG prefix |
| 도메인 | **Conformance Testing** | 적합성 시험 TC 추가/수정 중심 |
| 평균 문서 구조 | paragraph/table 중심 | 테이블 밀도 높음 |

---

## Step-1 목표와 범위

---

### 1.1 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | CR 변경 내용(header + body) 시맨틱 검색 |
| 타겟 사용자 | Conformance Test 엔지니어, 표준화 엔지니어, CR 작성자 |
| **대상 범위** | **RAN5 CR DOCX (P8-V01 참조, Rel-15~19)** |

### 1.2 검색 시나리오

### 시나리오 1: CR 변경 목적 검색 (header)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "NR CA 최대 출력 전력 TC의 변경 이유" | header 청크 (Reason + Summary) 반환 |
| "RedCap UE 적합성 시험 요구사항 추가 이유" | Reason for change에서 관련 내용 검색 |

### 시나리오 2: CR 변경 내용 검색 (body)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.521-1 Power Class 2 테스트 파라미터 변경 내용" | body 청크 (Text Proposal) 반환 |
| "measurement gap 설정 절차 수정 내용" | body 청크에서 관련 변경 검색 |

### 시나리오 3: header + body 통합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR2 빔 관리 TC가 왜, 어떻게 변경되었나?" | header(이유) + body(변경) 통합 반환 |

---

### 1.3 포함/제외 범위

| 포함 | 제외 |
| --- | --- |
| CR header (Reason, Summary, Consequences) | Cover sheet (RP-xxx_cover.docx) |
| CR body (Text Proposal 변경 본문) | CR-Form 메타정보 (Category, Release 등) |
| 테이블 · 수식 텍스트 (수식은 §2.7.2) | 파일명 파싱 실패 문서 |
| | 이미지 바이너리 |
| | 변경 추적 표시가 있는 CR 의 표시 없는 절 (아래 주의) |

> 주의: 변경 추적 표시(삽입 · 삭제 · 이동 · 서식 변경)가 하나라도 있는 CR 에서 표시가 없는 절은 바뀐 자리를 찾기 쉽게 옮겨 적은 표준 글이고 그 CR 이 바꾼 글이 아니므로 Strategy C 본문 청크로 만들지 않는다(`cr_revision_marks`). 표시가 하나도 없는 CR 은 모든 절을, 표시가 있는 CR 에서도 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 글자에 밑줄 · 취소선을 직접 건 절(변경 추적 없이 손으로 적은 고침)은 남긴다. 첫 제목 앞 글은 늘 남기고 Strategy B · D 는 그대로다. 글자 색과 형광 강조는 판정에 쓰지 않는다(색은 ASN.1 · 참조 글에 늘 붙고, 형광 강조는 생략 표지에 붙는다). 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별(tdocNumber · specNumber · 절 번호)로 남고, 청크 파일 metadata 의 같은 이름 칸에는 뺀 절 수가 남는다.
>
> 근거: 이 WG CR 무작위 63 건 표본에서 21 건이 112 절을 뺐다. 뺀 절은 옮겨 적은 절, `<< Unchanged sections omitted >>` 같은 생략 표지, 바뀌지 않은 시험 조건의 제목 꼴 문단(`System Simulator:` · `UE:` · `Preamble:` · `(1)`)이었다. 지목해 본 `R5-193862` · `R5-210136` · `R5-191034` 는 뺀 절이 없다.

---

## Step-2 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| CR DOCX | CR 입력 디렉토리 (Release/TSG/RP별 하위 폴더) |
| 총 파일 수 | P8-V01 참조 |
| Release | Rel-15, 16, 17, 18, 19 |
| 파일명 패턴 | `{specNum}_CR{num}_(Rel-{N})_R5-{6digit}.docx` |

### 2.2 파일명 정규식 (RAN5 고유)

```
(\d{5}(?:-\d)?)_CR(\d+(?:r\d+)?)_\(Rel-\d+\)_\s*(R5-\d{6})
```

- `\d{5}(?:-\d)?` — specNumber: 38521 또는 38521-1
- `R5-\d{6}` — RAN5 TDoc 번호 (6자리)

### 2.3 Phase-4 메타데이터

| 소스 | 경로 | 내용 |
| --- | --- | --- |
| cr_documents.json | CR 파싱 결과 디렉토리 | Phase-4 스냅샷 참조 |

### 2.4 대상 TS (RAN5 CR이 수정하는 TS)

| TS | 도메인 |
| --- | --- |
| 38.523-1 | Conformance (Protocol) |
| 38.533 | Conformance (RRM) |
| 38.521-1 | Conformance (RF Range 1 Standalone) |
| 38.508-1 | Conformance (Defaults & IE) |
| 38.521-3 | Conformance (RF Range 1·2와 다른 무선의 interworking) |
| 38.521-4 | Conformance (NR performance) |
| 38.521-2 | Conformance (RF Range 2 Standalone) |
| 38.508-2 | Conformance (Common ICS proforma) |
| 38.522 | Conformance (RF·RRM test applicability) |
| 기타 (36.508, 36.523 등) | E-UTRAN Conformance |

### 2.5 CR 문서 공통 구조

| Part | 내용 | 청크 |
| --- | --- | --- |
| CR-Form 본문 표 "Reason for change" 행 | Reason for change | ✅ Header |
| CR-Form 본문 표 "Summary of change" 행 | Summary of change | ✅ Header |
| CR-Form 본문 표 "Consequences if not approved" 행 | Consequences if not approved | ✅ Header |
| CR-Form 본문 표 "Clauses affected" 행 | Clauses affected | ✅ Body 메타데이터 |
| CR-Form 본문 표 "Category" 행 | Category | ✅ 메타데이터 |
| === Part 1 → Part 2 분리점 === | | |
| Text Proposal | 변경 본문 (Heading 0~N개) | ✅ Body |

CR-Form 본문 표는 `Reason for change` 를 자기 칸에 가진 첫 표다(칸 안에 든 표까지 본다). 문서마다 앞에 놓인 표 수가 다르고 서식 전체를 겉 표 한 칸에 담은 문서도 있어 표 차례(`Table 2`)나 행 차례로 찾지 않고, 행은 이름 칸으로 찾는다. Title · Category 는 서식 틀의 자리표시(`<Title>` · `<Cat>`)를 뗀 값을 받는다.

### 2.6 Release 분포

| Release |
| --- |
| Rel-15 |
| Rel-16 |
| Rel-17 |
| Rel-18 |
| Rel-19 |

### 2.7 특수 요소 처리

### 2.7.1 변경 표시(ins/del) 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | 들어간 글과 지운 글을 모두 변경 본문 청크에 넣는다. 지운 글은 `[DEL]…[/DEL]` 표지로 구분한다 |
| **읽는 방식** | 변경 본문 문단과 표 칸 문단은 `docx_text.chunk_text(deleted=MARK)` 로 읽는다. 들어간 글(`w:ins`)은 그대로 넣고, 지운 글(`w:del`)은 `[DEL]…[/DEL]` 로 감싸 제자리에 넣는다. 지운 글 안의 수식도 같은 표지 안에 든다 |
| **지운 표 행** | 행 지움 표시(`w:trPr/w:del`)가 있는 행은 칸 글 전체를 `[DEL]…[/DEL]` 로 한 번 감싼다(`docx_text.table_rows(deleted=MARK)`) |
| **제목** | 절 제목은 지운 글과 수식을 빼고 읽는다. 그렇게 읽어 빈 제목(CR 이 통째로 지운 절)이면 지운 글까지 읽는다 |
| **표 제목 · 그림 캡션** | `TH` · `TF` 스타일 문단도 변경 본문 문단과 같은 규칙으로 읽어 `[Table] …` · `[Figure] …` 로 넣는다 |
| **근거** | 지운 글은 CR 이 바꾸기 전의 글이다. 들어간 글만 넣으면 무엇을 무엇으로 바꿨는지가 청크에서 빠진다 |
| **메타데이터** | 블록별 changeType(ins/del/unchanged) 필드는 두지 않는다. 지운 글은 청크 본문의 `[DEL]…[/DEL]` 표지로 구분한다 |

### 2.7.2 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 지운 수식 | 변경 표시 `w:del` 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 넣는다 (§2.7.1) |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |
| 절 제목 | 제목의 수식은 넣지 않는다 (§2.7.1) |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 변경 본문 청크의 제자리에 넣는다(`docx_text.chunk_text(deleted=MARK)`). 지운 변경 표시 안의 수식은 지운 글과 함께 `[DEL]…[/DEL]` 안에 든다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 순서(Phase-4 가 기록한 파일 먼저, 그 안에서 경로 순)로 표지(`_cover.docx`)를 뺀 CR 문서 40,901 개에서 TDoc 번호가 겹치는 사본을 뺀 31,334 개를 경로 글자 순으로 늘어놓고 104 개마다 하나씩 고른 300 개를 쟀다. 56 개 문서에 수식이 있다. 지우지 않은 수식 971 개(OMML 293 · 수식 개체 678) 가운데 897 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 379 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 208 개 가운데 147 개(70.7%)가 수식에만 나온다(38533_CR4373r1_(Rel-19)_R5-261588_NR_eRedCap_clause 16.docx 는 수식 555 개, 식별자 29 개 가운데 13 개). 이 수와 따로, 표본에는 지운 변경 표시 안의 수식 개체가 4 개 있고(OMML 은 0), 이 수식은 `[DEL]…[/DEL]` 안에 든다. 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 청크를 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 CR 양식 표와 변경 본문 밖 글의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

### 2.7.3 변경 표지 문단 처리

| 항목 | 내용 |
| --- | --- |
| **결정** | 바뀐 자리의 시작 · 끝 · 생략을 알리는 표지 문단(「<End of modified section 1>」 · 「<< End of changes >>」 · 「-------- Skipped unchanged clauses --------」 등)은 변경 본문 청크에 넣지 않는다. 문단에 고정된 글상자의 표지 글, 절 제목 줄, 모든 칸이 표지인 표 행, 표 제목(`TH`) · 그림 제목(`TF`) 자리에 쓴 표지(「<Unchanged tables omitted>」)도 같다. 전략을 가르는 본문 토큰 수도 표지를 뺀 글로 센다 |
| **판정 규칙** | RAN1 ~ RAN4 Phase-8 파서와 같은 규칙이다(대시 규칙 · 낱말 규칙 · 짝 낱말 · 붙여 쓴 낱말 · 절 번호 · `omit` · 본문으로 두는 꼴 · 표 행). 규칙 전문은 [RAN1 CR Spec](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 에 있다. 표 행은 칸을 세로 막대로 이은 줄로 판정한다 |
| **근거** | 표지는 검색 가치가 없고(RAN1~RAN4 Spec 과 같은 판단) 청크 본문과 토큰 수만 늘린다. 표지 규칙을 넣기 전 청크 파일의 본문 청크를 이 규칙으로 쟀을 때 표지 줄이 23,441 줄, 그런 줄이 든 CR 이 11,679 건이다. 많은 꼴은 `<End of modified section>` 1,859 · `<End of modified section 1>` 1,429 · `<< End of changes >>` 1,420 · `<< Unchanged sections omitted >>` 1,289 · `< Unchanged sections omitted >` 1,106 줄이다 |
| **Text Proposal 시작** | `=====` 가 든 문단으로 Text Proposal 시작을 찾는 규칙은 그대로다. 시작 앞 문단은 원래 넣지 않으므로 시작 표지는 이 규칙과 상관없다 |

---

## Step-3 저장 구조

---

### 3.1 2-청크 아키텍처 (Header + Body)

모든 CR에 대해 **header 청크**(Reason + Summary + Consequences)와 **body 청크**(변경 본문)를 분리 생성.
- "왜 변경했나"(header)와 "무엇을 변경했나"(body)를 독립적으로 검색 가능.

### 3.2 4-Strategy 청킹

| Strategy | 조건 | 구성 |
| --- | --- | --- |
| A | body < 100 토큰 | header 1청크만 (header_min_tokens=20, 표지 글로만 판정). 본문은 header 텍스트 끝에 `Change text: {본문}` 으로 붙여 임베딩한다 |
| B | body < 2K 토큰 | header 1 + body 1 |
| C | headings ≥ 2 | header 1 + body N (섹션별). 절 글은 제목 줄을 첫 줄로 둔다. 제목 아래 글이 없는 절은 청크를 내지 않고, 그 제목 줄을 다음에 글이 있는 절 글의 첫머리에 붙인다(받는 절의 번호 · 제목 · 변경 판정은 그대로). 짧은 절을 이웃 청크에 합치지 않는다 |
| D | headings 0-1 & body ≥ 2K | header 1 + body N (토큰 분할, `split_by_paragraphs`). 목표 1,500 토큰. 앞 조각 끝에서 `SPLIT_OVERLAP` 80 토큰 안에 드는 끝 문단들을 다음 조각에 넘기고, 끝 문단 하나가 80 토큰을 넘으면 그 끝 320 자만 넘긴다. 다음 문단을 넣으면 목표를 넘어도, 넘겨받은 오버랩을 뺀 새 글이 `MIN_CHUNK_TOKENS` 50 미만이면 끊지 않는다 |

공통 제약 (모든 Strategy): HARD_MAX (절대 상한) [P8-V19] 토큰 — 단일 paragraph 초과 시 행/문자 단위 강제 split. EMBEDDING_MODEL [P8-V20] (모델 한계 8,192 토큰).

### 3.3 chunkId 생성 규칙

| 청크 종류 | 패턴 | 예시 |
| --- | --- | --- |
| Header | `{tdocNumber}-header` | R5-196402-header |
| Body | `{tdocNumber}-body-{index:03d}` | R5-196402-body-001 |

### 3.4 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| chunkId | String | 청크 ID | R5-196402-header |
| tdocNumber | String | TDoc 번호 | R5-196402 |
| specNumber | String | 대상 TS | 38.521-1 |
| release | String | 타겟 Release | Rel-17 |
| chunkType | String | header / body / body_section | header |
| strategy | String | A / B / C / D | B |
| tokenCount | Integer | 토큰 수 | 450 |
| category | String | CR 카테고리 | F |
| clausesAffected | String | 영향 절 번호 | 4.6.1, 4.6.3 |
| sectionTitle | String | 섹션 제목 | |
| hasTables | Boolean | 본문 글에 표 행이나 표 제목(`TH`) 줄을 넣었는가 | true |
| hasFigures | Boolean | 본문 글에 그림 제목(`TF`) 줄을 넣었는가 | false |
| text | String | 본문 텍스트(임베딩 입력) | ... |

> **본문 키**: 파서가 쓰는 청크 JSON 과 WG CR Chunk VDB payload 는 본문을 `text` 하나에만 담는다. 다섯 WG 가 같다. 적재기 `01_load_qdrant.py` 는 `text` 를 먼저 읽고, 없을 때만 옛 입력의 `content` 로 물러난다.

### 3.5 Qdrant 컬렉션 설계

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG CR Chunk VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| Keyword 인덱스 | chunkType, specNumber, tdocNumber, category, strategy, clausesAffected, release, sectionTitle |
| Integer 인덱스 | tokenCount |

### 3.6 KG 연결 설계

```
[Qdrant 청크]                       [Neo4j Phase-4 KG]
tdocNumber: "R5-196402" ──────→ (CR {tdocNumber: "R5-196402"})
specNumber: "38.521-1"                       │
clausesAffected: "6.2.1"                     ├── :MODIFIES → (Spec)
                                             └── :MODIFIES_SECTION → (Section)
```

---

## Step-4 검증

---

### 4.1 성공 기준

| 기준 | 목표 | 실측 |
| --- | --- | --- |
| CR DOCX 입력 | 입력 파일 전수 | [P8-V01] |
| Unique CR 파싱 성공 | 중복 제외 성공 수 | [P8-V02] |
| 총 청크 | header + body(+body_section) 합 | [P8-V03] |
| Qdrant 포인트 | 청크 수와 1:1 대응 | [P8-V13] (= [P8-V03]) |
| 청크 토큰 정상 범위 | min/max/avg 분포 | [P8-V14] |
| 파싱 에러 | 허용 임계치 이하 | [P8-V11] |
| 중복 TDoc skip | 여러 Rel 폴더 동일 CR 제거 | [P8-V12] |
| CQ Recall@10 | contains_any PASS 기준 | [P8-V15] |
| KG K-1 (tdoc→Neo4j) | 100% | [P8-V16] |
| KG K-2 (spec→Neo4j) | 100% | [P8-V17] |

### 4.2 CQ

Qdrant 적재 완료 후 검색 CQ 로 검증한다. 현재 데이터셋은 기대 목록(expected_tdocs)을 두지 않고 모든 CQ 를 `criteria_gold` 로 판정한다. 정답은 실행 때 Neo4j CR 메타데이터와 헤더 payload 로 만들며 벡터 유사도를 쓰지 않는다(정의는 [검증](../step3_validation.md)).
이전 설계는 expected_tdocs 를 Qdrant top-K 검색 결과에서 관련성이 확인된 CR 로 골랐으므로 그 recall 은 독립 측정이 아니었다.
6개 CQ: 기술키워드검색 카테고리 (NR CA 출력전력, RRC 사전시험, measurement gap, FR2 beam, RedCap, V2X sidelink). 실측 결과는 [P8-V15] 참조.

### 4.3 Strategy 분포 (실측)

§3.2의 4-Strategy 청킹은 CR 크기 분포를 반영. 각 Strategy 실측 청크 수는 다음과 같다.

| Strategy | 조건 | 실측 |
| --- | --- | --- |
| A | 헤더 전용 (body < 100 토큰) | [P8-V04] |
| B | 단일 청크 (body < 2K 토큰) | [P8-V05] |
| C | 섹션 분할 (headings ≥ 2) | [P8-V06] |
| D | 토큰 분할 (headings 0-1 & body ≥ 2K) | [P8-V07] |

### 4.4 ChunkType 분포 (실측)

Header 청크 수는 Unique CR 파싱 성공 수([P8-V02])와 1:1 대응.

| ChunkType | 설명 | 실측 |
| --- | --- | --- |
| header | Reason+Summary+Consequences 단일 청크 | [P8-V08] |
| body | Strategy B/D에서 생성되는 본문 청크 | [P8-V09] |
| body_section | Strategy C에서 headings 기반 분할 청크 | [P8-V10] |

### 4.5 specNumber 커버리지 (실측)

CR이 영향을 주는 specNumber의 실제 종류는 Phase-4 기준 교정 후 집계한다. Phase-4 미등록 TDoc은 빈값으로 표기된다.

| 항목 | 실측 |
| --- | --- |
| specNumber 종류 (Phase-4 기준 교정 후) | [P8-V18] |

> **각주 (빈값 원인)** — [P8-V18]의 `빈값 4,899건`은 **Phase-4 `cr_documents.json`에 해당 CR의 TDoc이 적재되지 않아 tdoc→specNumber 매핑이 불가능한 경우**이다. Phase-4 파싱 커버리지(Phase-4 Appendix A 참조) 밖 TDoc이 원인이며, Qdrant 벡터는 정상 적재된 상태에서 `specNumber` payload 필드만 빈 문자열로 남는다. 벡터는 적재되어 있으나 `specNumber` 필터를 적용하면 해당 레코드가 결과에서 제외된다. 이 개수만으로 전체 검색 품질의 영향을 판정하지 않는다.

**빈값 비율의 규모 (감사 이슈 E-12 대응):**

| 항목 | 값 | 근거 |
| --- | --- | --- |
| Phase-8 Unique CR 파싱 성공 | 26,333 | [P8-V02] |
| Phase-4 파싱 성공 CR (cr_documents.json) | 26,328 | Phase-4 Appendix A [P4-V01]. [P8-V18] 의 빈값 4,899 는 23,109 건이던 이전 파싱 산출에 대해 잰 값이다 — Phase-8 재적재 때 현재 산출로 다시 잰다 |
| specNumber 빈값 CR | 4,899 | [P8-V18] 각주 |
| Phase-8 Unique CR 대비 빈값 비율 | 현재 파싱 산출 0.16% (41 / 26,333) · 이전 적재분 21.3% (4,899 / 22,957) | 청크 파일 실측 |


---

## Appendix A: 기준 수치

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P8-V01 | CR DOCX 파일 수 (`derived`, 표지 제외) | 34,678 (변환본 없는 .doc 17 별도) | |
| P8-V02 | Unique CR 파싱 성공 | 26,333 | |
| P8-V03 | 총 청크 | 158,530 | |
| P8-V04 | Strategy A (헤더 전용) | 642 | |
| P8-V05 | Strategy B (단일 청크) | 22,272 | |
| P8-V06 | Strategy C (섹션 분할) | 109,396 | |
| P8-V07 | Strategy D (토큰 분할) | 26,220 | |
| P8-V08 | ChunkType header | 26,333 | |
| P8-V09 | ChunkType body | 32,132 | |
| P8-V10 | ChunkType body_section | 100,065 | |
| P8-V11 | 파싱 에러 | 4 (IRM 암호화) | |
| P8-V12 | 중복 TDoc skip (여러 Rel 폴더 동일 CR) | 7,038 | |
| P8-V13 | Qdrant 포인트 | 113,183 (이전 파싱 산출 적재분 · 재적재 때 다시 잰다) | |
| P8-V14 | 본문 토큰 (min/max/avg) | 8 / 6,202 / 1,712 | |
| P8-V15 | CQ 결과 (Phase B) | 6/6 PASS (100%) | |
| P8-V16 | CQ Phase C K-1 (tdoc→Neo4j) | 100/100 PASS | |
| P8-V17 | CQ Phase C K-2 (spec→Neo4j) | **60/60 PASS (100%)** | |
| P8-V18 | specNumber 종류 (Phase-4 기준 교정 후) | 현재 파싱 산출 61 (+ 빈값 41 CR). Qdrant payload 는 이전 산출(60 + 빈값 4,899) · 재적재 때 다시 잰다 | |
| P8-V19 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_cr_chunks.py` 가 chunks 저장 직전 CR 별(TDoc) 목록마다 공용 `enforce_hard_max` 를 부른다(`_harden_per_cr`, 단일 paragraph 초과 시 행/문자 단위 강제 split). RAN5 청크에는 CR 표지 머리가 없어 조각마다 다시 붙일 것이 없다. 저장 출력의 상한 초과 청크는 0개다(최대 tokenCount 6,499). 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V20 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |

---

## Appendix B: Known Issue / Post-fix 이력

### B.1 specNumber 정규식 오인 (864종 → 60종 교정)

- **문제**: 초기 구현은 CR 본문에서 `^\d{2}\.\d{3}$` 정규식으로 specNumber를 추출했다. 그러나 RAN5 CR에서는 `R5-xxxxx` TDoc 번호 다음에 5자리 숫자가 이어지는 관용 표기가 자주 등장하여, `xx.xxx` 패턴과 부분 일치하는 케이스가 반복 발견됐다. 결과적으로 CR당 실제 영향 spec이 아닌 **TDoc 번호 조각**이 specNumber로 잘못 적재되었다.
- **영향 범위**: Qdrant payload `specNumber` 필드 — 벡터와 본문 content에는 영향 없음. specNumber 필터 검색(P8-V17 K-2) 시에만 오탐 발생.
- **수치 변화**: 교정 전 **864종 specNumber → 교정 후 60종** (약 93% 축소). 축소된 804종은 전부 정규식 오인으로 생성된 가짜 spec 번호였다.
- **교정 방법**: Phase-4 `cr_documents.json`의 `tdoc → specNumber` 매핑을 **정답 소스**로 삼아 Qdrant payload만 덮어썼다 (벡터 및 본문 보존, 재임베딩 불필요).
- **잔여**: 빈값 4,899건은 §4.5 각주 참조 (Phase-4 미등록 TDoc).
- **예방**: 향후 CR 파싱에서는 정규식 기반 추출 대신 Phase-4 CR 파서의 구조화 결과(`cr_documents.json`)를 우선 소스로 사용한다.

### B.2 메타데이터 출처와 이전 집계

현재 파서는 Phase-4의 기록 경로를 먼저 선택하고, 문서에서 서식·본문을 읽은 뒤 대응하는 Phase-4 기록의 `tdoc_number`·`spec_number`·`release`를 우선 적용한다. 대응 기록이나 해당 값이 없으면 문서에서 읽은 값을 유지한다(`01_parse_cr_chunks.py`의 입력 선택과 `reader.read` 후 보정). Phase-1 TDoc List에 미등재됐다는 이유만으로 규격 번호를 비우는 규칙과 구분한다.

이전 집계 기록의 수치는 다음과 같다. §4.5와 Appendix A의 다른 시점 집계 및 첫머리의 후속 대조와 구분한다.

| 지표 | Phase-4 기록 | Phase-8 기록 |
| --- | --- | --- |
| 파싱 성공 CR (unique) | 23,130 | 22,957 (개수 차이 173) |
| reasonForChange 커버리지 | 23,026 / 23,130 (99.6%) | 해당 지표 없음 |
| specNumber 커버리지 | 해당 지표 없음 | 18,058 / 22,957 (78.7%, 빈값 4,899) |
| 중복 TDoc skip | — | 당시 P8-V12 기록 6,468 |

변경 이유의 필드 커버리지와 규격 번호의 매핑 커버리지는 서로 다른 지표다. 원인 판정에는 같은 실행의 입력 경로·식별자·파싱 필드·payload 대조를 사용한다.
