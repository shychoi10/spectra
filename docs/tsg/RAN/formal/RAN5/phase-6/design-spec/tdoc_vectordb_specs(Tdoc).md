# Phase-6: TDoc VectorDB 구축 (RAN5)

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

## 단일 TDoc 파싱·보강 인터페이스

기존 03~07 파싱·보강 CLI는 `--tdoc`로 한 회의의 정확한 TDoc 번호를 선택합니다.
03은 실제 회의 폴더 한 개를 `--meetings`로, 04~07은 그 파싱 산출물의 회의 ID를 `--meeting`으로
함께 받습니다. WG·번호가 다르거나 선택 입력이 없으면 실행을 중단합니다. 03의 같은 회의 내
문서 소유권 검사를 유지하며, 비대상 문서의 산출물과 소유권 기록은 변경하지 않습니다.

`--limit`는 처리 건수 제한이고, `--resume`·07의 `--force`는 기존 완료 판정을 따릅니다.
그림이 없는 유효 문서는 04에서 처리 0건으로 끝나며, 04~07은 선택 문서의 `chunks.json`을
먼저 확인합니다. 사용 예와 원본 변경 후 재처리 조건은
[한 건 선택 안내](../step1_parsing.md#tdoc-한-건만-파싱보강하기)를 따릅니다.

## 현재 절차와 보관 설계의 범위

이 문서는 초기 설계와 당시 Appendix 측정값을 보존한다. 현재 문서 선택·실행은 [파싱](../step1_parsing.md), [적재](../step2_loading.md), [검증](../step3_validation.md)을 따르며, 후속 파싱·적재 관측은 [README](../README.md)에 구분해 기록한다.

현재 `03_parse_full_scope.py`는 선택한 Word 문서를 파싱하고 KG 메타데이터를 붙인다. 아래에 남긴 문단 10,000개·표 1,500개 초과 건너뛰기와 180초 제한은 과거 방어의 도입 기록이다. 현재 드라이버에는 이 사전검사와 시간 제한이 없다. 아래 35회의·177건 등 보관 수치는 해당 실행의 범위를 유지한다.

## Step-0 배경

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-1 | RAN5 Tdoc 메타데이터 | Tdoc 원문 검색 불가 |
| Phase-2 | Resolution Conclusion | Tdoc 원문 검색 불가 |
| Phase-4 | CR 메타데이터 | CR 본문 시맨틱 검색 불가 |
| **Phase-6** | **Tdoc 원문** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| Tdoc 제목으로 검색 | Tdoc 본문 내용으로 검색 |
| CR 메타데이터 검색 (Phase-4) | CR의 테스트 케이스·시그널링 설명 시맨틱 검색 |
| Resolution Conclusion 검색 | Tdoc 원문 상세 내용 검색 |
| 키워드 매칭 검색 | 시맨틱 검색 (유사 의미 포함) |

### 0.3 전체 아키텍처

```
┌─────────────────────────────────────────────────┐
│                    사용자 질문                    │
└─────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│               LlamaIndex (Orchestrator)          │
└─────────────────────────────────────────────────┘
                         │
         ┌───────────────┴───────────────┐
         ▼                               ▼
┌──────────────────┐        ┌──────────────────┐
│ Neo4j (Phase-1~5)│        │ Qdrant (Phase-6) │
│  구조화된 관계   │        │  Tdoc 원문        │
│  Neo4j     │        │  ran5_tdoc_chunks │
└──────────────────┘        └──────────────────┘
```

### 0.4 전제 조건

> 본 Vector DB는 RAN5 Phase-1~5 Knowledge Graph의 확장이다.
>
> - Phase-1 Tdoc 메타데이터와 연결 (tdocNumber 키, R5-\d{6} 패턴)
> - Phase-2 Resolution Conclusion과 연결 (참조 Tdoc 검색)
> - Phase-3 TS 구조(38.5xx 시리즈)와 연결 (CR → Section 역참조)
> - Phase-4 CR 메타데이터와 연결 (CR-Form Text Proposal 본문)
> - KG 데이터 없이도 기본 시맨틱 검색은 동작

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-1 Tdoc 메타데이터 | 필수 | KG 연결, 메타데이터 필터링 |
| Phase-2 Resolution Conclusion | 선택 | 시나리오 3 (Resolution 근거 검색) |
| Phase-3 TS Section | 선택 | 시나리오 4 (Spec 조항 역참조) |
| Phase-4 CR | 선택 | CR-Form 메타데이터 교차 검증 |
| Phase-5 TR | 없음 | 직접 의존성 없음 |

### 0.6 RAN5 고유 특성

| 특성 | RAN5 | 영향 |
| --- | --- | --- |
| TDoc prefix | R5-\d{6} | 6자리 TDoc 패턴 (RAN1/4는 7자리) |
| 미팅 범위 | RAN5#76~#110 | Conformance Testing WG (범위는 [P6-V01]) |
| TDoc 규모 | 중규모 | 실측은 [P6-V02]~[P6-V03] |
| 문서 비중 특성 | CR 비중 최고·LS 비중 최소 | WG 중 CR 중심 Vector DB 설계 |
| 도메인 | **Conformance Testing (38.5xx)** | 테스트 케이스·시그널링·TT 분석 |
| 문서 특성 | **CR-Form + Text Proposal** | CR 비중 최고 기준 Text Proposal 추출이 핵심 |
| Neo4j 포트 | **7691** | WG 레지스트리의 기본 포트. 파서의 URI override도 이 포트와 일치해야 함 |
| Qdrant 컬렉션 | **WG TDoc VDB** | WG prefix 컬렉션명 |
| 폴더 네이밍 | 위치 suffix + 100+ 이중 언더스코어 | `convert_meeting_id` RAN5 전용 브랜치 |
| 처리 부하가 큰 문서 | WID compilation (초대형 단락·테이블) | 과거 사전 크기 체크 도입 사례(§2.5) |

---

### 1. 용어 정의

| 용어 | 정의 |
| --- | --- |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각 |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 |
| 시맨틱 검색 | 의미 기반 유사도 검색 |
| Hybrid 검색 | KG(Neo4j) + Vector(Qdrant) 조합 검색 |
| CR-Form | Change Request 공식 양식. Cover Sheet + 영향 범위 + Text Proposal 구조 |
| Text Proposal | CR 본문 중 실제 규격 변경 제안 부분 (검색 대상) |

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 목표 | RAN5 Tdoc(특히 CR) 원문 시맨틱 검색 |
| 타겟 사용자 | 적합성 시험 엔지니어, 표준화 담당자, CR 작성자 |
| 기존 자산 | Neo4j (Tdoc/CR 메타데이터, Resolution, TS 구조) — Neo4j KG URI |
| 신규 구축 | Qdrant (Tdoc 원문) — WG TDoc VDB |
| 데이터 소스 | RAN5 TDoc docx 파일 (미팅 범위/규모는 Appendix A P6-V01~V02) |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 1 | 목표와 범위 | 검색 대상은 무엇인가? | 검색 시나리오, 포함/제외 범위 |
| Step 2 | 데이터 소스 | 문서 구조가 어떤가? | 문서 구조 분석, 특수 요소 처리 |
| Step 3 | 저장 구조 | 어떻게 저장할 건가? | 청크 단위, 메타데이터, KG 연결 키 |
| Step 4 | 검증 | 잘 되는지 어떻게 확인하나? | 테스트 시나리오, 성공 기준 |

---

## Step-1 목표와 범위

---

### 1.1 목표와 범위

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | RAN5 CR 중심 Tdoc 원문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | 적합성 시험 엔지니어(테스트 케이스 작성·리뷰), CR 작성자, 표준화 담당자 |
| **대상 범위** | **RAN5#76 ~ #110 전체 Tdoc** (미팅 수 [P6-V01]) |
| 우선순위 | CR Text Proposal > discussion > LS (CR 비중 최고 반영) |

---

### 1.2 검색 시나리오

### 시나리오 1: 테스트 케이스 키워드 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR1 HPUE PC2 송신 전력 테스트 케이스" | 38.521-1 관련 CR 중 해당 내용이 있는 Tdoc 반환 |
| "NR CA carrier aggregation throughput demod" | 38.521-4 관련 CR 본문 반환 |
| "IMS emergency call signalling test procedure" | 38.523-1 관련 CR 본문 반환 |

### 시나리오 2: CR 변경 근거 검색 (RAN5 핵심)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.533 RRM test tolerance 완화 근거" | 관련 CR의 Reason for change / Summary of change 본문 |
| "signalling 4.6.1 Generic Test Procedure 수정" | 해당 CR의 Text Proposal 본문 |

### 시나리오 3: Resolution 근거 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Conclusion의 근거가 된 Tdoc 상세 내용은?" | Phase-2 Resolution → 참조 Tdoc → 원문 |

### 시나리오 4: Spec 섹션 기반 역참조

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.521-1 §6.2.1 관련 CR 제안들" | MODIFIES_SECTION(Phase-4) → CR → 본문 반환 |
| "38.508-1 Common procedures 수정 CR" | 해당 Spec 수정 CR 본문 반환 |

### 시나리오 5: 시맨틱 검색 (유사 의미)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "test tolerance" 검색 | "TT", "measurement uncertainty", "MU" 등 포함 Tdoc 반환 |
| "frequency error" 검색 | "freq. offset", "Δf", "frequency accuracy" 등 포함 Tdoc 반환 |

---

### 1.3 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 |
| --- | --- |
| Tdoc 본문 텍스트 | 제안, 기술 설명, 테스트 절차 등 |
| CR-Form Text Proposal | 규격 변경 본문 (Red/Strikethrough 이후 텍스트) |
| CR Reason/Summary of change | 변경 사유/요약 (검색 품질에 중요) |
| Tdoc 내 표/테이블 텍스트 | 테스트 파라미터 표 셀 텍스트 |
| 표/그림 캡션 | "Table N: ...", "Figure N: ..." 캡션 |
| Tdoc 내 수식 주변 텍스트 | 수식 설명 문맥 |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 문단의 제자리에 넣는다 (§3.6.4) |

### 제외 (Out of Scope)

| 항목 | 이유 |
| --- | --- |
| CR-Form Cover Sheet | 메타데이터 영역 (Phase-4 KG) |
| CR-Form 영향 범위 표 | 메타데이터 (Phase-4 clausesAffected) |
| 이미지/그림 자체 | 텍스트 추출 불가 |
| 지운 수식 (변경 표시 `w:del` 안) | 최종본에 없는 글 |
| 헤더/푸터/목차 | 검색 노이즈 |
| 참고문헌 목록 (기고 자신의 목록) | 검색 노이즈. 다만 Spec 2절(References)을 고치는 제안 본문은 싣는다: 변경 삽입(`w:ins` · `w:moveTo`)만으로 된 줄과 그 영역 제목 줄, Spec 2절 머리 문장(`constitute provisions of the present document`)이 든 영역 전체 |
| 표지 | 메타데이터는 KG에 있음 |
| 일반 pptx/pdf 파일 | 일반 Word 파서의 범위 밖. 검증된 보충 원장의 PPTX·워크북은 §2.6의 전용 경로를 따른다 |
| WID compilation 초대형 문서 | 과거 사전 크기 체크의 제외 범위(§2.5); 현재 선택은 연결된 파싱 안내 참조 |

---

### 1.4 KG 연동 패턴

| 패턴 | 설명 | 예시 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 메타데이터 조회 | "TT 완화 검색" → CR 반환 → 회사/미팅/Spec 조회 |
| KG → Vector | 메타데이터 필터 후 시맨틱 검색 | "Samsung CR 중 HPUE 검색" |
| KG → Vector → KG | Resolution→Tdoc→원문 | Conclusion → 참조 Tdoc → 본문 |
| Spec → CR → Vector | 섹션 역참조 후 본문 검색 | TS 38.533 §6.2.1 → MODIFIED_BY_CR → 본문 |

---

## Step-2: 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN5#76 ~ RAN5#110 (미팅 수 [P6-V01]) |
| 총 TDoc 수 (파싱 대상/태스크) | [P6-V02] (docx 필터 후) |
| 파싱 성공 TDoc | [P6-V03] |
| 파싱 실패/skip | [P6-V04] (oversized WID + Neo4j meta 누락 + 병리) |
| chunks.json 생성 | [P6-V05] |
| 총 청크 | [P6-V06] |
| TDoc 유형 분포 | CR / 일반 Tdoc / LS (실측은 Appendix A) |
| 문서 형식 | 일반 파서는 docx/docm. 검증된 보충 문서는 §2.6을 따른다 |
| 미팅 prefix | TSGR5_ (76~99) / TSGR5__ (100~110, 이중 언더스코어) |
| TDoc prefix | R5- (6자리) |

---

### 2.2 Tdoc 문서 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| 표지 / Cover Sheet | TDoc 번호, 회의, Source 등 | ❌ (KG) |
| CR-Form Header 표 | 영향 범위, Meta | ❌ (Phase-4 KG) |
| Reason for change | 변경 사유 | ✅ |
| Summary of change | 변경 요약 | ✅ |
| Consequences if not approved | 미승인 시 영향 | ✅ |
| Text Proposal | 본문 변경 | ✅ |
| Discussion/Analysis | 기술 분석, 측정 결과 | ✅ |
| Proposal | 제안 요약 | ✅ |
| Conclusion | 결론 | ✅ |
| References | 참고문헌 | ❌ |

---

### 2.3 RAN5 문서 유형별 특성

| Type | 특성 | 비고 |
| --- | --- | --- |
| CR / draftCR / pCR | Spec 변경 제안. CR-Form 구조 | Phase-6 핵심 추출 대상 (WG 중 CR 비중 최고) |
| discussion | 테스트 방법·결과 분석, TT 토의 | 중간 길이 |
| LS in / LS out | 타 WG 협조 (RAN1/RAN4 간 인터페이스) | 짧음 (WG 중 최소) |
| report | Action points, Agenda 요약 | 중간 |

---

### 2.4 특수 요소 처리

| 요소 | Vector DB용 | 렌더링용 | 실측 |
| --- | --- | --- | --- |
| 표 (Table) | 셀 텍스트 + 캡션 | 원본 HTML | — |
| 그림 (Figure) | 캡션만 | 원본 이미지 | [P6-V08] (enhance_figures) |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 제자리에 포함 (지운 수식 제외) | LaTeX (`equations.json`) | [P6-V09] (enhance_equations) |
| CR-Form | Reason/Summary/Text Proposal만 | - | — |

### 2.4.1 CR-Form 구조 (RAN5 핵심)

RAN5는 CR 비중이 WG 중 최고로 CR-Form 처리 정확도가 Vector DB 품질을 좌우한다.

| 순서 | 내용 | 처리 |
| --- | --- | --- |
| Table 1 | Cover Sheet (제목, Source, 회의 등) | 제외 (Phase-4 메타데이터) |
| Table 2 | CR 분류(Cat F/A/B/C 등), 영향 범위 | 제외 (Phase-4 메타데이터) |
| Text Field | Reason for change | ✅ 추출 |
| Text Field | Summary of change | ✅ 추출 |
| Text Field | Consequences if not approved | ✅ 추출 |
| 본문 | Text Proposal (Red/Strikethrough) | ✅ 추출 (변경 후 텍스트) |

---

### 2.5 과거 병리 문서 방어 도입 (RAN5 교훈)

smoke test(TSGR5_86_Electronic)에서 WID compilation 파일이 파서 O(N²) hang 유발(초대형 단락·테이블로 인한 hang). 대응:

| 방어 계층 | 내용 |
| --- | --- |
| 사전 크기 체크 | MAX_PARAGRAPHS=10000, MAX_TABLES=1500 초과 시 oversized skip |
| Timeout safety net | signal.alarm 180초 — 다른 미지 패턴 대비 |
| 확장자 필터 | .docx/.docm만. pptx는 skip (교훈 29 RAN4와 동일) |

---

### 2.6 검증된 보충 문서의 네이티브 본문

`tdoc_supplement_vectors.py --wg RAN5 --native-only`는 `tdoc_source_supplements.json`에서 원문 SHA, 고유 문서 번호, 실제 표지·셀, 전체 회의록 결정과 Phase-1 신원이 검증된 비 Word 문서만 선택한다. PPTX·XLSX와 원본 XLS 및 영속 XLSX 뷰의 SHA·변환 계보가 모두 검증된 문서를 지원한다. 일반 전체 파싱과 옵션 없는 보충 명령은 기존 Word 경로를 유지한다.

- PPTX는 실제 슬라이드의 텍스트·표 셀을 원래 순서로 읽고, 워크북은 시트·셀 좌표와 실제 값·수식 문자열을 읽는다. 슬라이드 또는 시트별 `Section`을 만들며 각 본문 단위의 원래 locator를 청크 본문에 함께 적는다. 네이티브 표지·셀 문맥도 원문의 일부로 보존한다. 그림·도형·수식을 Word 요소로 재해석하거나 렌더링 산출을 만들지 않는다.
- `ParsedContent`·`chunks.json`·포인트 ID·payload는 §3의 기존 스키마를 쓴다. 이 경로의 `paragraphCount`와 절의 인덱스는 원래 네이티브 본문 단위 수와 위치를 나타낸다. 문서 유형·제목·회의는 실제 Phase-1 KG와 대조한다. 빈 본문, 지원하지 않는 형식·계보, 신원 불일치는 반영 전에 실패한다.
- 기존 청커와 고정 로컬 인코더의 실제 토크나이저로 토큰 수를 세고 HARD_MAX 상한을 적용한다. 파싱 산출을 먼저 만들고 그 청크만 `ran5_tdoc_chunks`에 추가한다. 기존 포인트의 본문·payload·벡터를 보존하며, 다른 본문이 차지한 ID와 실행 중 새로 나타난 ID는 덮어쓰지 않는다. CR 산출물·컬렉션은 이 모드에서 읽거나 쓰지 않는다.
- 원장·원본·네이티브 뷰·생성 코드·청커·인코더 선언의 SHA를 새 실행에 묶고, 반영 전·중·후 다시 검사한다. 반영 뒤 실제 payload와 신규 벡터를 다시 읽고 기존 벡터도 대조한다. 실제 반영 결과와 기존 Appendix의 Word 측정값은 별개 실행으로 기록한다.

---

## Step-3: 저장 구조

---

### 3.1 청크 단위

| 문서 유형 | 청크 단위 | 설명 |
| --- | --- | --- |
| CR / draftCR / pCR | Reason/Summary/Consequences/TextProposal 각각 1청크 + 긴 TextProposal은 섹션 분할 | RAN5 핵심 |
| discussion (짧은) | 문서 전체 | 1청크 |
| discussion (일반/긴) | 섹션 단위 (Heading 기반) | |
| discussion (초대형) | 하위 섹션 (2.1, 2.2 등) | |
| LS in / LS out | 문서 전체 | 짧은 문서 |
| report | 섹션 단위 | |

> 섹션 제목 판정 — 위에서부터 차례로 보고 먼저 맞는 규칙을 쓴다.
> 1. 문단 스타일 이름이 `Heading N` 이면 수준 N 이다. 현지화된 Word 는 styleId 가 `30` · `Titre3` 처럼 바뀌므로 styleId 가 아니라 스타일 이름으로 본다.
> 2. 스타일이 개요 수준(`w:outlineLvl` 0~8)을 선언하면 제목이고 수준은 값+1 이다. 선언이 없으면 `w:basedOn` 으로 이어진 부모 스타일의 값을 따른다. 문단에 직접 준 서식은 보지 않는다. `RAN4 H1` · `3GPP H2` · `H3_Proposal` · `标题一` 같은 사용자 정의 · 현지화 제목 스타일이 여기서 잡힌다. 문서 제목 스타일 `Title` · `Subtitle` 은 표지 자리라 뺀다.
> 3. 스타일로 판정되지 않으면 번호 패턴을 본다. 번호 뒤 공백 다음 바로 글이 오거나(`2.1 Discussion`, 번호 깊이 제한 없음), 여러 단 번호 뒤 탭 하나 다음 바로 글이 오면(`5.2.2\tGeneral`) 제목이고 수준은 번호 단 수다. 한 단 번호 뒤 탭(`1.\tThe UE …`)과 공백 뒤 탭(`2. \tThe …`)은 번호 목록, 탭 둘(`30.04.2024\t\t…`)은 변경 이력 줄, 3GPP 목록 스타일 `B1`~`B5` 문단과 쪽번호로 끝나는 목차 줄은 제목으로 보지 않는다.
>
> 목차 스타일(`toc N` · `Contents N`) 문단은 어느 규칙으로도 제목이 되지 않는다(1.3 포함/제외 범위의 목차). 개요 수준을 선언한 스타일에는 `Contact`(연락처 줄) · `Separation`(`< Unchanged sections omitted >`)처럼 절 제목이 아닌 것도 드물게 있어 그대로 제목으로 잡힌다.

### 3.1.1 청크 크기 제한

| 항목 | 값 |
| --- | --- |
| 최소 청크 | 100 토큰 (미만 시 병합) |
| 최대 청크 | 2,000 토큰 (초과 시 분할) |
| 오버랩 | 100 토큰 (분할 시 문맥 보존) |
| HARD_MAX (절대 상한) | [P6-V18] 토큰 (단일 paragraph 초과 시 행/문자 단위 강제 split. hook 통합) |
| EMBEDDING_MODEL | [P6-V19] (모델 한계 8,192 토큰) |

---

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 | KG 대응 |
| --- | --- | --- | --- | --- |
| chunkId | String | 청크 ID | R5-241234-003 | - |
| tdocNumber | String | TDoc 번호 (R5-NNNNNN) | R5-241234 | Tdoc.tdocNumber |
| meetingId | String | 회의 ID | RAN5#110 | 파싱 산출 디렉토리 이름(`vectordb/parsed/tdocs/{WG}/{디렉토리}` — `02_load_qdrant.load_chunks_from_directory` 가 `meeting_dir.name` 을 그대로 적는다). 정본형이 아니라 TDoc List 가 적은 형태라 `Meeting.canonicalMeetingNumber` 와 늘 같지는 않다 |
| source | Array | 제출 회사 | ["Samsung"] | Company (via SUBMITTED_BY) |
| type | String | 문서 유형 | CR | Tdoc.type |
| release | String | Release | Rel-18 | Release (via TARGET_RELEASE) |
| agendaItem | String | Agenda | 6.3.1.5 | AgendaItem |
| title | String | 제목 | HPUE PC2 FR1 송신 전력 TC | Tdoc.title |
| sectionTitle | String | 섹션명 | Reason for change / Text Proposal §6.2.1 | - |
| chunkIndex | Integer | 순서 | 3 | - |
| content | String | 본문 | (텍스트) | - |
| tokenCount | Integer | 토큰 수 | 450 | - |

> chunkId: `{tdocNumber}-{chunkIndex:03d}`
> 메타데이터: Neo4j(Neo4j KG URI)에서 tdocNumber로 조회
> 현재 파서는 명시한 URI, `NEO4J_URI`, `NEO4J_BOLT`, WG 레지스트리 기본값 순으로 주소를 선택하고, 포트가 해당 WG의 등록 포트와 다르면 접속 전에 거절한다. `metadata/01_enrich_metadata.py`는 `axis.bolt_uri(WG)`를 사용한다.

---

### 3.3 KG 연결 키

```
[Qdrant 청크]                       [Neo4j RAN5 KG]
tdocNumber: "R5-241234" ──────→ (Tdoc|CR {tdocNumber: "R5-241234"})
                                          │
                                          ├── :SUBMITTED_BY → (Company)
                                          ├── :PRESENTED_AT → (Meeting)
                                          ├── :TARGET_RELEASE → (Release)
                                          ├── :BELONGS_TO → (AgendaItem)
                                          ├── :MODIFIES → (Spec)       (CR 전용)
                                          └── :MODIFIES_SECTION → (Section) (Phase-4)
```

---

### 3.4 렌더링용 저장 구조

```
{TDoc 파싱 출력 루트}/{meetingId}/{tdocNumber}/
├── chunks.json          # 청크 + 메타데이터
├── figures/
│   ├── index.json       # Figure 메타데이터 목록
│   └── media/           # 원본 이미지
├── tables/
│   ├── index.json       # Table 메타데이터
│   └── html/            # HTML 변환된 테이블
└── equations.json       # 수식 목록: OMML · 수식 개체, OMML 은 LaTeX 포함
```

**Figure index.json 구조 예시**:

```text
{
  "tdocNumber": "<TDoc 번호>",
  "meetingId": "<회의 ID>",
  "figures": [
    {
      "figureId": "FIG-<TDoc 번호>-001",
      "figureNumber": "Figure 1",
      "caption": "<설명용 caption 값: 사용자 PC에서 원문을 파싱해 생성>",
      "filePath": "media/image1.emf"
    }
  ],
  "image_count": 1,
  "caption_count": 1,
  "matched_count": 1
}
```

Figure index.json top-level 필드:

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| tdocNumber | String | 필수 | Tdoc 번호 |
| meetingId | String | 필수 | 회의 ID |
| figures | Array | 필수 | Figure 객체 배열 |
| image_count | Integer | 필수 | 문서 내 총 이미지 수 |
| caption_count | Integer | 필수 | 캡션이 있는 이미지 수 |
| matched_count | Integer | 필수 | 그림 파일과 짝지은 항목 수(`filePath` 가 있는 항목) |

Figure 객체 필드:

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| figureId | String | 필수 | Figure 고유 ID. 형식: `FIG-{tdocNumber}-{순번:03d}` |
| figureNumber | String | 선택 | 캡션에서 추출한 Figure 번호 |
| caption | String | 선택 | Figure 캡션 |
| filePath | String | 필수 | 그림 파일 경로(media/ 하위). 그림 부품이 없으면 짝 대체 그림, 그다음 내용 부품(차트 · SmartArt 자료 · 잉크 XML, 미리보기 없는 OLE 개체), 부품이 하나도 없는 도형 묶음 · 캔버스는 단위 XML(`media/drawings/drawing{n}.xml`). 원본에 담을 내용이 없으면(외부 연결 · 관계 대상 없음) 빈 문자열 |
| moreFilePaths | String[] | 선택 | 그림 단위가 부품을 둘 이상 가질 때 둘째부터의 부품 경로 — 그림 부품(문서 순서) 뒤에 내용 부품. 하나뿐이면 키 없음 |

### 3.4.1 그림 캡션 짝 규칙

요약과 합성 배치 기대 표는 [공통 계약](../../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions), 실행 검증은 [캡션 짝 회귀 검사](../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py)를 따른다.

---

### 3.5 Qdrant 컬렉션

| 항목 | 값 |
| --- | --- |
| 컬렉션명 | WG TDoc VDB |
| 벡터 차원 | 1024 |
| 거리 함수 | Cosine |
| 임베딩 모델 | 로컬 GPU 인코더 ([P6-V19]) |

---

### 3.6 설계 결정

### 3.6.1 Neo4j 포트 (RAN5 고유, 교훈 26)

| 항목 | 내용 |
| --- | --- |
| **초기 결정** | NEO4J_URI=Neo4j KG URI 환경변수 필수 |
| **근거** | RAN5 전용 Neo4j 인스턴스(교훈 26: 타 WG 포트 하드코딩으로 메타 빈값 재발 방지) |
| 현재 실행 | 파서는 `--wg`의 등록 포트와 URI override의 포트가 일치하는지 검사한다. 메타데이터 보강은 WG 레지스트리 주소를 사용한다. `run_pipeline.sh`는 `NEO4J_URI`를 설정하지 않으므로 파서 호출 전에 기존 환경변수와 선택 WG를 확인한다 |

**WG별 Neo4j 인스턴스 분리 아키텍처 정당성 (감사 이슈 J-6 대응):**

| 차원 | 내용 |
| --- | --- |
| Qdrant는 단일 인스턴스 + WG prefix | 벡터 검색은 네임스페이스(컬렉션) 수준 격리로 충분. 단일 Qdrant(포트 6333) 공유 |
| Neo4j는 WG별 분리 (7687/7688/7689/7690/7691) | 아래 3가지 이유로 인스턴스 수준 격리 선택 |
| 이유 1 — **스키마 독립 개발** | 각 WG는 Ontology(클래스·OP) 진화 속도가 다름. 단일 Neo4j + 라벨 prefix로도 격리 가능하나, 스키마 마이그레이션(예: `CREATE CONSTRAINT`, index 변경)이 DB 전역에 영향을 주므로 WG별 분리가 충돌 회피에 유리 |
| 이유 2 — **메모리·캐시 격리** | Neo4j page cache를 한 DB에서 공유하면 대규모 WG와 소규모 WG 사이에 캐시 경쟁이 생길 수 있다(보관 설계의 규모 예: RAN1 72만 노드 급). 인스턴스 분리로 메모리 예산(`NEO4J_server_memory_heap_max_size`, `NEO4J_server_memory_pagecache_size`)을 WG별 독립 설정 |
| 이유 3 — **백업·복구·실험 독립성** | `neo4j-admin database dump/load`가 DB 단위로 수행되므로 WG별 백업/복구가 인스턴스 분리 시 단순. 대상 WG 단위로 백업·복구·재파싱·실험 수행 |
| 라이선스 | Community Edition으로 각 WG 1 DB 제한 준수. Enterprise multi-database를 쓰지 않는 이유는 라이선스 비용 회피 |

**포트 할당 규칙 (새 WG 추가 시):**

| WG | Bolt 포트 | HTTP 포트 |
| --- | --- | --- |
| RAN1 | 7687 | 7474 |
| RAN2 | 7688 | 7475 |
| RAN3 | 7689 | 7476 |
| RAN4 | 7690 | 7477 |
| RAN5 | **7691** | 7478 |
| 신규 WG | 7692+ | 7479+ |

- Bolt 포트는 7687 + (WG index) 순차 할당. HTTP 포트는 7474 + (WG index) 순차.
- WG index는 프로젝트 합의 순서 (RAN1=0, RAN2=1, ..., RAN5=4).
- `docker-compose` 또는 인스턴스 생성 시 위 규칙을 따르고 `CLAUDE.md`의 인프라 포트 매핑을 갱신한다.

### 3.6.2 컬렉션명 (교훈 27)

| 항목 | 내용 |
| --- | --- |
| **결정** | WG TDoc VDB (WG prefix) |
| **근거** | Qdrant 단일 인스턴스 + WG prefix 전략. 다른 WG 컬렉션과 충돌 방지 |

### 3.6.3 폴더 네이밍 정규화 (RAN5 고유)

| 항목 | 내용 |
| --- | --- |
| **문제** | RAN5 폴더는 위치 suffix 포함(`TSGR5_76_Berlin`), 100+는 이중 언더스코어(`TSGR5__101_Chicago`) |
| **결정** | `convert_meeting_id`에 RAN5 전용 브랜치 — 숫자 부분만 추출해 `RAN5#76`, `RAN5#101` 생성 |
| **근거** | 35개 폴더 전수 검증 완료. RAN1~4 경로와 상이하므로 WG별 독립 로직 필수 |

### 3.6.4 수식 포함 · pptx 제외

| 항목 | 내용 |
| --- | --- |
| 수식 | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 청크 본문의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다. LaTeX 는 렌더링용으로 `equations.json` 에 따로 둔다 |
| 수식 포함 근거 | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 최근 두 회의(TSGR5__111_Dalian · TSGR5__112_Maastricht)에서 파서가 고르는 ZIP 형식 문서 3,098 개를 쟀다. 534 개 문서에 수식이 있다. 지우지 않은 수식 6,048 개(OMML 3,919 · 수식 개체 2,129) 가운데 5,295 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 4,476 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 2,519 개 가운데 1,972 개가 수식에만 나온다(R5-262984 는 수식 267 개, 식별자 59 개 가운데 54 개) |
| 측정 방식 | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다 |
| 일반 pptx/pdf | 일반 Word 파서에서 제외. 검증된 보충 PPTX·워크북의 본문은 §2.6을 따른다 |

### 3.6.5 과거 병리 문서 방어

| 항목 | 내용 |
| --- | --- |
| **결정** | 사전 크기 체크(>10K 단락 또는 >1.5K 테이블 → oversized skip) + signal.alarm 180s timeout |
| **근거** | TSGR5_86 WID compilation 문서(초대형 para·table)가 파서 O(N²) hang 유발 |

### 3.6.6 청크 단위

| 항목 | 내용 |
| --- | --- |
| **결정** | 섹션/하위 섹션 기반. CR은 CR-Form 필드별 분할 |
| **근거** | 의미 단위 보존 + CR Reason/Summary/TextProposal 각각 독립 검색 가능 |

---

## Step-4: 검증

---

### 4.1 성공 기준

| 지표 | 설명 | 실측 |
| --- | --- | --- |
| Recall@10 | 상위 10개 내 기대 TDoc 포함 | [P6-V17] CQ 6/6 PASS |
| 메타데이터 정확성 | Qdrant payload ↔ Neo4j KG 일치 | [P6-V10] 메타데이터 주입률, [P6-V16] consistency |
| KG 연결 무결성 | tdocNumber 매칭 (교훈 26 기준) | [P6-V14] L4 KG Existence, [P6-V15] Qdrant↔Neo4j Coverage |
| 파싱 성공률 | docx 대상 (oversized skip 제외) | [P6-V03] / [P6-V04] (실패·skip) |
| chunkId 유일성 | 중복 0 | [P6-V11] |
| 토큰 범위 정상율 | Undersized/Oversized/Empty 허용 범위 | [P6-V12] |
| 메타데이터 필터 정확도 | single + combined 필터 PASS | [P6-V13] |
| Qdrant 포인트 수 | 청크 수 대비 약 99.1% 적재 (~952건 차이) | [P6-V06] 111,019 청크 ↔ [P6-V07] 110,067 포인트 (재측정; baseline 110,065). 보관 시점 차이는 baseline 954·재측정 952다. 원인별 분해는 아래 현행 카운터·입력 ID 대조 절차를 따른다. |

**현행 청크·포인트 대조:**

현재 적재기는 `qdrant/02_load_qdrant.py`다. 인코더 자신의 토크나이저를 사용하고, 빈 본문 제외(`empty_dropped`), 임베딩 실패(`embed_failed`), 재개 시 기존 포인트(`skipped_points`), 절단(`truncated_points`)을 구분해 기록한다. 입력의 ID·index·본문 타입을 검사하며 `chunkType`은 선택 필드다. 오배치 사본 제외와 동일 point-ID의 겹침도 입력 수와 포인트 수를 대조할 때 함께 확인한다.

위 표의 952/954는 해당 보관 실행의 청크·포인트 차이다. 현재 코드의 실제 카운터·입력 ID 집합을 같은 실행에서 대조해 원인을 분해한다. 보관 결과 수치는 유지한다.

---

### 4.2 설계 CQ (RAN5 CR 중심)

| # | 시나리오 | 질문 요지 | expected 선정 방법 |
| --- | --- | --- | --- |
| CQ1 | 테스트 케이스 키워드 | "FR1 HPUE PC2 송신 전력 테스트 케이스" | Neo4j: title CONTAINS 'HPUE' AND 'PC2' |
| CQ2 | CR 변경 근거 | "38.533 RRM test tolerance 완화 근거" | Neo4j: CR MODIFIES Spec WHERE specNumber='38.533' |
| CQ3 | signalling 절차 | "IMS emergency call signalling test procedure" | Neo4j: CR MODIFIES Spec WHERE specNumber='38.523-1' |
| CQ4 | 회사별 CR | "Samsung의 FR2 관련 CR" | Neo4j: SUBMITTED_BY Samsung AND title CONTAINS 'FR2' |
| CQ5 | Spec 섹션 역참조 | "38.521-1 §6.2.1 관련 CR" | Neo4j: MODIFIES_SECTION(Phase-4) |
| CQ6 | 시맨틱 유사어 | "test tolerance" → "TT", "MU" 확장 검색 | 도메인 사전 정의 + Neo4j 후처리 확인 |

**순환검증 방지**: expected_tdocs는 Neo4j 독립 선정. 검색 결과 복사 금지 (교훈 29).

---

### 4.3 메타데이터 필터 검증

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | meetingId=RAN5#109 | 해당 미팅 청크만 반환 |
| F-2 | type=CR | CR 청크만 반환 |
| F-3 | release=Rel-18 | 해당 release 반환 |
| F-4 | source=["Samsung"] | Samsung 제출 Tdoc만 반환 |
| F-5 | meetingId=RAN5#109 AND type=CR | 복합 필터 |

---

### 4.4 검증 레벨

| Level | 이름 | 내용 | 의존성 |
| --- | --- | --- | --- |
| 1 | Integrity | chunkId 유일성, 토큰 범위, 메타 완전성 | 없음 |
| 2 | Search | CQ 시맨틱 검색 Recall@10 | 로컬 GPU 인코더 |
| 3 | Filter | 메타데이터 필터링 정확도 | Qdrant 인덱스 |
| 4 | KG | Neo4j(7691) ↔ Qdrant 일관성 (샘플) | Phase-1 KG |

---

### 4.5 실측 검증 결과

> 구현 완료 후 Appendix A.2에 실측 기록. 구현 전 미측정으로만 채운 형식적인 표 작성 금지 (교훈 28).

---

## Step-2 데이터 소스 상세

---

### 2.1 RAN5 미팅 목록

> 전체 미팅 수는 Appendix A [P6-V01].

| 미팅 그룹 | 비고 |
| --- | --- |
| RAN5#76~#85 | 초기 NR (Rel-15~16), 현장 개최 |
| RAN5#86~#96 | E-meeting 시기 (COVID-19) |
| RAN5#97~#99 | 현장 복귀 (Toulouse/Athens/Incheon) |
| RAN5#100~#110 | Rel-18~19 확장 (이중 언더스코어 네이밍) |

Meeting prefix: `TSGR5_` (76~99) / `TSGR5__` (100~110)

### 2.2 TDoc 파일 구조

```
{미팅 변환 데이터 루트}/TSGR5[_]?{num}_{location}/
└── Docs/
    └── R5-{6digit}/
        ├── R5-{6digit}_{title}.docx   # 본 문서
        └── R5-{6digit}_coversheet.docx # CR Cover Sheet (선택)
```

### 2.3 RAN5 TDoc 고유 특성

| 특성 | 설명 |
| --- | --- |
| CR 중심 | WG 중 CR 비중 최고 (실측 비중은 Phase-1 Appendix A [P1-V01]/[P1-V02] 파생) → CR-Form Text Proposal 추출이 핵심 |
| 중첩 LS docx | TSGR5__109의 R5-* 폴더 내 SP-*, R4-* docx 중첩 (타 WG 연계 LS) |
| CR-Form 표준화 | Cover Sheet + 영향 범위 표 구조 일관 |
| 이중 언더스코어 | 100+ 미팅 폴더명 — convert_meeting_id에서 정규화 |
| 위치 suffix | 모든 폴더명에 도시명 포함 — Meeting ID에서 제거 |

### 2.4 RAN5 Resolution 특성 (Phase-2 연계)

- RAN5 Phase-2 Resolution 타입: **Conclusion만** (Agreement/WA 미사용; 건수는 Phase-2 Appendix A 참조)
- discussionText: Tdoc 속성으로 저장 (건수는 Phase-2 Appendix A 참조)
- Vector DB는 Resolution 본문을 저장하지 않음. Phase-2 Neo4j에 보관
- 시나리오 3: Conclusion → 참조 Tdoc → Qdrant에서 본문 검색

---

## Step-3 저장 구조 상세

---

### 3.1 메타데이터 매핑 상세

| Vector DB 필드 | Phase-1 KG 대응 | 비고 |
| --- | --- | --- |
| tdocNumber | Tdoc.tdocNumber / CR.tdocNumber | 직접 키 |
| meetingId | 파싱 산출 디렉토리 이름(`vectordb/parsed/tdocs/{WG}/{디렉토리}` — `02_load_qdrant.load_chunks_from_directory` 가 `meeting_dir.name` 을 그대로 적는다). 정본형이 아니라 TDoc List 가 적은 형태라 `Meeting.canonicalMeetingNumber` 와 늘 같지는 않다 | 1:1 아님 — 개최 형식 표시가 붙은 회의는 정본형과 다른 이름으로 저장된다 |
| source | Company.companyName (via :SUBMITTED_BY) | 다대다 |
| type | Tdoc.type | 직접 — 3GPP TDoc 목록의 Type 값('CR' · 'discussion' · 'pCR' · 'WI status report' · 'other' · 'WID new' 등). `01_enrich_metadata.py` 가 chunks.json 의 `metadata.type` 에 적은 값을 `02_load_qdrant.load_chunks_from_directory` 가 싣는다. 파서가 chunks.json 머리에 적는 `type` 은 본문의 분할 방식을 정한 값('CR' · 'draftCR' · 'LS_in' · 'LS_out' · 'report' · 'discussion' — CR 양식이 없는 pCR 은 'discussion')이라 유형 필터에 쓰지 않고, KG 에 문서가 없어 `metadata.type` 이 빈 때만 대신 싣는다 |
| release | Release.releaseName (via :TARGET_RELEASE) | 1:1 |
| agendaItem | AgendaItem.agendaNumber (via :BELONGS_TO) | 1:1 |
| title | Tdoc.title / CR.title | 직접 |

## Step-4 검증 상세

---

### 4.1 검증 레벨 상세

| Level | 이름 | 검증 내용 | 기준 |
| --- | --- | --- | --- |
| 1 | Integrity | chunkId 유일성, 토큰 범위, 메타 완전성 | 실측은 Appendix A 참조 (WG 데이터 특성별: Tdoc 다양성 WG, CR 비중 높은 WG — RAN5는 CR·Text Proposal 특성 반영) |
| 2 | Search | 설계 CQ + 확장 CQ Recall@10 | PASS 목표 (FAIL 합리화 금지 — 교훈 25). 실측 Appendix A 참조 |
| 3 | Filter | 단일·복합 메타 필터링 | 실측 Appendix A 참조 |
| 4 | KG | Neo4j(7691) ↔ Qdrant 샘플 일관성 | 실측 Appendix A 참조 |

### 4.2 CQ FAIL 대응 프로토콜

1. FAIL 1건이라도 발생 시 즉시 원인 분석 (교훈 25: "정상 범위" 합리화 금지)
2. 원인: (a) expected_tdocs 선정 오류, (b) 쿼리 표현 부정확, (c) 임베딩 품질, (d) 메타 필터 누락
3. 수정 후 재검증. 100% PASS 달성 후에만 Phase 완료 선언
4. Phase-6 CQ 검색 결과 파일 존재 필수 (교훈 28: 파일 없이 PASS 보고 금지)

### 4.3 운영 컬렉션 재임베딩 기준 (교훈 31)

- 현재 운영 컬렉션이 CQ PASS 상태이면 해당 컬렉션을 덮어쓰는 재임베딩은 금지한다. 다른 모델을 비교할 때는 [임베딩 모델 변경 안내](../../../../../../common/process/internal_embedding_guide.md)에 따라 별도 컬렉션에서 검증한다
- 재임베딩 필요 시 체크리스트(CLAUDE.md 재임베딩 의사결정) 전부 확인
- 컬렉션 삭제 전 snapshot 또는 alias로 보존

---

## Appendix A: 기준 수치

> 이 표에서 Spec의 기준 수치를 확인한다. 구현 완료 후 실측치로 작성한다.

| ID | 항목 | 값 | 비고 |
| --- | --- | --- | --- |
| P6-V01 | 미팅 수 | 35 | RAN5#76~#110 |
| P6-V02 | 파싱 대상 TDoc (태스크) | 56,669 | docx 필터 후 |
| P6-V03 | 파싱 성공 TDoc | 56,492 (99.7%) | |
| P6-V04 | 파싱 실패/skip | 177 | oversized(WID) + Neo4j meta 누락 + 병리 |
| P6-V05 | chunks.json 생성 docs | 56,499 | |
| P6-V06 | 총 청크 | 111,019 | 평균 2.0 chunks/doc |
| P6-V07 | Qdrant 포인트 | 110,067 (재측정; baseline 110,065 대비 +2) | collection=ran5_tdoc_chunks. 청크(P6-V06 111,019)와의 차이는 952다. 당시 기록은 임베딩 필터 제외로 해석했으며, 현재 원인 판정은 같은 실행의 입력 ID와 적재 카운터 대조로 확인한다 |
| P6-V08 | Figure | 9,955 (3,133 docs) | enhance_figures |
| P6-V09 | Equation | 143,036 (5,865 docs) | enhance_equations |
| P6-V10 | 메타데이터 주입률 | 100% (56,499/56,499) | Option B: 파싱 시점 Neo4j 주입 + fail-fast |
| P6-V11 | L1 Integrity chunkId 유일성 | 100% (111,019 unique) | |
| P6-V12 | L1 토큰 범위 정상율 | 81.2% | Undersized 17.0% + Oversized 0.95% + Empty 0.88%. 검사 기준(Undersized · Oversized 각 5% 미만)에 못 미쳐 토큰 범위 검사는 FAIL |
| P6-V13 | L3 Metadata Filter | 25/25 PASS | single 20/20 + combined 5/5 |
| P6-V14 | L4 KG Existence | 100.0% (955/955) | Qdrant 샘플 → Neo4j 존재 |
| P6-V15 | L4 Qdrant ↔ Neo4j Coverage | 89.5% (55,552/62,069) | 기준 80% 초과 달성 |
| P6-V16 | L4 Metadata consistency | 100% (source/release/agendaItem) | |
| P6-V17 | L2 Search CQ | **6/6 PASS (100%)** | cq_test_dataset.json v1.2 |
| P6-V18 | HARD_MAX (절대 상한) | 6,500 토큰 | 신설 정규 프로세스 hardening. `parse_tdoc_lib.py` chunks 저장 직전 `enforce_hard_max(chunks)` 호출. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P6-V19 | EMBEDDING_MODEL | `BAAI/bge-m3` | 로컬 공간. 1024 차원 |

### A.2 구현 CQ 검증 결과

> Step 4 §4.2 설계 CQ는 RAN5 CR 중심 시맨틱 검색 **설계 근거**이다.
아래는 구현에서 사용하는 **검증 CQ**(Phase-6 CQ 데이터셋)로, 설계 CQ를 포함하되 구현 검증용으로 확장·재구성된다.
>

| 항목 | 설계 CQ (Spec §4.2) | 검증 CQ (구현) |
| --- | --- | --- |
| 카테고리 수 | 6 | 6 (1:1 매핑) |
| 질문 수 | 6 | 6 |
| 데이터셋 | - | Phase-6 CQ 데이터셋 v1.2 |
| 결과 파일 | - | Phase-6 CQ 검색 결과 |
| 검증 결과 | - | **6/6 PASS (100%)** |

### A.2.1 CQ 데이터셋 진화 기록

| 버전 | 변경 | 이유 |
| --- | --- | --- |
| v1.0 | 초기 작성, expected_tdocs 최신 8개 | Neo4j 독립 선정 (교훈 29) |
| v1.1 | search_query에 NR/38.5xx 명시 | 1차 검증 3/6 FAIL — LTE(36.521) 결과 혼입. NR 명시로 분리 시도 |
| v1.2 | CQ1/2/5 expected_tdocs 확장 (409/1125/343) | 2차도 3/6 FAIL. 원인 분석: 검색 결과는 의미상 올바른 동일 spec CR이나, expected가 최신 15건으로 좁아 미일치. Neo4j 매칭 전체로 확장(순환검증 아님 — Neo4j 독립 기준 유지). 최종 6/6 PASS |

**CQ 실패 처리 기준 (교훈 25)**: FAIL마다 쿼리 표현·정답 범위·규격 경계를 분석하고, 독립적인 Neo4j 근거로 수정 내용을 확인한 뒤 재검증한다. 위 표는 당시 query 확장과 expected 전수 선정의 이력이다. 검색 결과에 맞춰 정답을 바꾸거나 재실행만으로 통과를 유도하지 않는다. Phase 완료 조건은 100% PASS이며, 미달 결과도 실행 조건과 함께 보존한다.

### A.3 미측정·제약 항목

| 항목 | 상태 | 사유 |
| --- | --- | --- |
| 한국어 cross-lingual 검색 | 미지원 | 이전 원격 공간 인코더(`openai/text-embedding-3-small`)에서 잰 한계 (RAN2 Phase-9 교훈). 현재 공간에서 재측정 전까지는 이 기록을 그대로 적용할 수 없다 |
| 일반 pptx 본문 | 일반 Word 파서 범위 밖 | 검증된 보충 PPTX 본문은 §2.6의 별도 경로를 따른다 |
