# phase-6:  Tdoc Vector DB 구축

## 단일 TDoc 파싱·보강 인터페이스

기존 03~07 파싱·보강 CLI는 `--tdoc`로 한 회의의 정확한 TDoc 번호를 선택합니다.
03은 실제 회의 폴더 한 개를 `--meetings`로, 04~07은 그 파싱 산출물의 회의 ID를 `--meeting`으로
함께 받습니다. WG·번호가 다르거나 선택 입력이 없으면 실행을 중단합니다. 03의 같은 회의 내
문서 소유권 검사를 유지하며, 비대상 문서의 산출물과 소유권 기록은 변경하지 않습니다.

`--limit`는 처리 건수 제한이고, `--resume`·07의 `--force`는 기존 완료 판정을 따릅니다.
그림이 없는 유효 문서는 04에서 처리 0건으로 끝나며, 04~07은 선택 문서의 `chunks.json`을
먼저 확인합니다. 사용 예와 원본 변경 후 재처리 조건은
[한 건 선택 안내](../step1_parsing.md#tdoc-한-건만-파싱보강하기)를 따릅니다.

## **Step-0 배경**

### 0.1 문제 정의

| Phase | 저장 내용 | 한계 |
| --- | --- | --- |
| Phase-1 | Tdoc 메타데이터 | Tdoc 원문 검색 불가 |
| Phase-2 | Resolution 내용 | Tdoc 원문 검색 불가 |
| **Phase-6** | **Tdoc 원문** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| Tdoc 제목으로 검색 | Tdoc 본문 내용으로 검색 |
| Resolution 내용 검색 | Tdoc 원문 상세 내용 검색 |
| 키워드 매칭 검색 | 시맨틱 검색 (유사 의미 포함) |

RAN2는 NR의 MAC, RLC, PDCP, SDAP, RRC 프로토콜을 담당한다.
RAN1이 물리계층(Physical Layer)을 다루는 반면, RAN2는 물리계층 위의 프로토콜 스택을 설계한다.
따라서 TDoc 원문에는 RRC 시그널링 절차, MAC CE(Control Element) 설계, 프로토콜 상태 머신 등 L2/L3 관련 기술 내용이 주를 이루며, 이를 시맨틱 검색으로 접근하는 것이 본 Phase의 목표이다.

### 0.3 검색 구조 개요

```
┌───────────────────────────────────────────────────┐
│                    사용자 질문                    │
└───────────────────────────────────────────────────┘
                          │
                          ▼
┌───────────────────────────────────────────────────┐
│                     검색 흐름                     │
└───────────────────────────────────────────────────┘
                          │
            ┌─────────────┴─────────────┐
            ▼                           ▼
┌───────────────────────┐   ┌───────────────────────┐
│   Neo4j (Phase 1–5)   │   │   Qdrant (Phase 6)    │
│     구조화된 관계     │   │       TDoc 원문       │
└───────────────────────┘   └───────────────────────┘

```

> 비고: Neo4j는 RAN2 Phase-1~5에서 구축한 KG이다 (상세 수치는 Phase-1~5 Appendix A 참조).
> Qdrant는 RAN1과 동일 인스턴스를 사용하되, 별도 컬렉션(`WG TDoc VDB`)으로 분리한다.

### 0.4 전제 조건

> 본 Vector DB는 Phase-1~5 Knowledge Graph의 확장이다.
>
> - Phase-1 Tdoc 메타데이터와 연결 (tdocNumber 키)
> - Phase-2 Resolution과 연결 (참조 Tdoc 검색)
> - KG의 필터링 기능 활용 (회사, 릴리스, 회의 등)
> - KG 데이터 없이도 기본 시맨틱 검색은 동작

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-1 Tdoc 메타데이터 | 필수 | KG 연결, 메타데이터 필터링 |
| Phase-2 Resolution | 선택 | 시나리오 3 (Resolution 근거 검색) |
| Phase-3~5 | 없음 | 직접 의존성 없음 |
| Phase-0 변환본 (`derived`) | 필수 | DOCX 파일 소스 (DOC→DOCX 변환 완료) |

### 0.6 RAN2 데이터 특성

| 항목 | RAN2 |
| --- | --- |
| TDoc 접두사 | R2-NNNNNNN |
| 미팅 범위 | 이 설계 당시 #93~#132 (58개, bis 회의·전자회의 포함) |
| 미팅 폴더 | TSGR2_{N} |
| bis 접미사 | bis (93bis) |
| 전자회의 접미사 | `-e`, `_e` (109_e, 110-e 등) |
| 총 TDoc 수 | Phase-1 [P1-V01] (dedup) |
| 문서 확장자 | .docx + .DOCX 대문자 포함 |
| 비표준 파일명 | R2- 접두사 없는 파일 존재 |
| Heading 구조 | 일부 Heading 없는 평문 문서 존재 |
| 도메인 키워드 | RRC, MAC CE, DRX, PDCP, 프로토콜 상태 머신 |
| Qdrant 컬렉션 | WG TDoc VDB ([P6-V10] 청크 → [P6-V11] 적재, 소요 시간 [P6-V12]) |
| PoC 미팅 | RAN2#130 ([P6-V02]건) |

> 비고: .DOCX 대문자 파일은 확장자 매칭 시 case-insensitive 처리 필수 (`f.suffix.lower() == ".docx"`).
> 비표준 파일명(R2- 접두사 없음)은 디렉토리 경로에서 TDoc 번호를 추출하는 폴백 로직이 필요하다.

---

### 1. 용어 정의

| 용어 | 정의 | 동의 표기 (혼용 금지, 본 Spec은 왼쪽 공식 용어 사용) |
| --- | --- | --- |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각. Qdrant의 1 Point와 1:1 대응 | Chunk / chunk / Qdrant 포인트 / 인덱스 포인트 → 모두 동일 개념. 본 Spec은 "청크"로 통일하되, Qdrant 레벨 수치는 "Qdrant 포인트" 표기 유지 (예: P6-V11) |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 | — |
| 시맨틱 검색 | 의미 기반 유사도 검색 | — |
| Hybrid 검색 | KG + Vector 조합 검색 | — |
| Resolution | 회의 결정 결과 (Agreement/Conclusion/WorkingAssumption). Phase-2 클래스 | 결의사항 / 결정 → "Resolution"으로 통일 |
| Spec | Technical Specification. Phase-1 클래스 | TS → Spec과 TS는 동의어 (TS는 3GPP 공식 용어, Spec은 Phase-1 클래스명). 인용 시에는 원 표기 유지 |
| Change marking | CR/draftCR 본문의 삽입/삭제 표시 (w:ins, w:del) | Track Changes / revision marks → Phase-6/8에서 "Change marking"으로 통일 (본 문서 §2.5 "Track Changes 마크업" 표현은 레거시) |
| 전략 (Strategy A~D) | Phase-8 4-Strategy 청킹 (A/B/C/D) | "Strategy A" 표기 통일. 본 Spec은 "전략(Strategy) A~D" 형태 사용 |

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 목표 | Tdoc 원문 시맨틱 검색 |
| 타겟 사용자 | 표준화 엔지니어, 특허/IP 담당자 |
| 기존 자산 | Neo4j (Tdoc 메타데이터, Resolution — Phase-1~5 Appendix A 참조) |
| 신규 구축 | Qdrant (Tdoc 원문) |
| 데이터 소스 | Tdoc docx 파일 |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 1 | 목표와 범위 | 검색 대상은 무엇인가? | 검색 시나리오, 포함/제외 범위 |
| Step 2 | 데이터 소스 | 문서 구조가 어떤가? | 문서 구조 분석 |
| Step 3 | 저장 구조 | 어떻게 저장할 건가? | 청크 단위, 메타데이터, KG 연결 키 |
| Step 4 | 검증 | 잘 되는지 어떻게 확인하나? | 테스트 시나리오, 성공 기준 |

---

### 4. 제약사항 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| 임베딩 모델 선택 | 구현 단계 |
| Qdrant 설정 | 구현 단계 |
| 청킹 알고리즘 코드 | 구현 단계 |
| 성능 최적화 | 구현 이후 |

## Step-1 목표와 범위

---

### 1.1 목표와 범위

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | Tdoc 원문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | 표준화 담당자, 특허/IP 담당자 |
| **대상 범위** | **RAN2#93 ~ #132 전체 Tdoc** |
| **PoC 범위** | **RAN2#130 (구현 가능성 검증용)** |

---

### 1.2 검색 시나리오

### 시나리오 1: 기술 키워드 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "DRX configuration 관련 제안 내용 보여줘" | 본문에 DRX 관련 내용이 있는 Tdoc 반환 |
| "Store and Forward operation 관련 기술 제안들" | S&F 관련 상세 내용 포함된 Tdoc 반환 |

> 비고: RAN2 도메인은 L2/L3 프로토콜 중심이므로, 검색 키워드가 RRC 시그널링, MAC CE, PDCP, DRX, 핸드오버 등 프로토콜 레벨 용어를 포함한다. RAN1의 MIMO, beam, CSI 등 물리계층 키워드와 상이하다.

### 시나리오 2: 회사 + 기술 조합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "Xiaomi가 제안한 LP-WUS monitoring 내용" | Xiaomi 제출 Tdoc 중 LP-WUS 본문 검색 |
| "vivo의 NTN 관련 제안" | vivo 제출 Tdoc 중 NTN 본문 검색 |

### 시나리오 3: Resolution 근거 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Agreement의 근거가 된 제안 상세 내용은?" | Resolution → 참조 Tdoc → 원문 내용 반환 |
| "이 Conclusion이 나온 배경 제안들" | Resolution → 참조 Tdoc → 원문 내용 반환 |

### 시나리오 4: Spec 조항 기반 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.331 관련 제안들" | RRC Spec 관련 CR/제안 본문 검색 |
| "38.321 변경 관련 제안 내용" | MAC Spec 관련 CR/제안 본문 검색 |

> 비고: RAN2의 핵심 Spec은 38.331(RRC)과 38.321(MAC)이다. RAN1의 38.211/212/213/214와 상이하다.

### 시나리오 5: 시맨틱 검색 (유사 의미)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "페이징 개선" 검색 | "paging enhancement", "paging occasion" 등 포함된 Tdoc도 반환 |
| "이동성 관리" 검색 | "mobility management", "handover", "cell reselection" 등 포함된 Tdoc도 반환 |

---

### 1.3 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 |
| --- | --- |
| Tdoc 본문 텍스트 | 제안 내용, 기술 설명 등 |
| Tdoc 내 표/테이블 텍스트 | 표 안의 텍스트 내용 |
| 표/그림 캡션 | "Table 1: ...", "Figure 1: ..." 등 |
| Tdoc 내 수식 주변 텍스트 | 수식 설명 문맥 |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 문단의 제자리에 넣는다 (§3.8.1) |
| CR-Form 기술 설명 | Reason for change, Summary of change, Consequences if not approved |
| pCR 본문 | Text Proposal (TR 대상 pseudo CR) |
| 각주 (footnote) | 기술 설명의 일부 |
| .docm 파일 본문 | Macro-Enabled Word Document. 내부 구조는 .docx와 동일 (OOXML). |

> 비고: pCR(pseudo CR)은 TR 또는 draft TS 에 넣을 Text Proposal 이다. 파서는 KG 유형이 아니라 본문 형식에 따라 분할 방식을 고른다(`classify_document_type`). CR-Form 이 있으면 CR 처럼 양식의 구조화 칸을 빼고 본문을 싣고(R2-2313668), CR-Form 이 없으면 discussion 처럼 Heading 절 단위로 자른다(R2-2503541 — TR 38.744 의 Foreword · Scope · 절 본문만 담긴 문서). staging 기준 RAN2 pCR 374건 가운데 CR 처리 경로는 3건, LS 처리 경로는 1건(R2-1902358 — 첫 20문단에 LS 머리말이 있다), 나머지 370건은 discussion 처리 경로다.

> 비고: .docm은 매크로가 포함된 Word 문서이다. python-docx는 .docm을 거부하지만, 내부 XML 구조는 .docx와 동일하므로 zipfile+lxml로 파싱한다.

### 제외 (Out of Scope)

| 항목 | 이유 |
| --- | --- |
| 이미지/그림 | 텍스트 추출 불가 |
| 지운 수식 (변경 표시 `w:del` 안) | 최종본에 없는 글 |
| 헤더/푸터 | 검색 노이즈 |
| 참고문헌 목록 (기고 자신의 목록) | 검색 노이즈. 다만 Spec 2절(References)을 고치는 제안 본문은 싣는다: 변경 삽입(`w:ins` · `w:moveTo`)만으로 된 줄과 그 영역 제목 줄, Spec 2절 머리 문장(`constitute provisions of the present document`)이 든 영역 전체 |
| 첨부파일 | 별도 문서 |
| 목차 | 검색 노이즈 |
| 표지 | 메타데이터는 KG에 있음 |
| pptx 파일 | docx와 형식이 다름. 프레젠테이션 포맷으로 본문 구조 비호환 |
| xlsx 파일 | 스프레드시트 포맷. RIL 목록 등 표 구조 문서로 시맨틱 검색 부적합 |
| CR-Form 구조화 메타정보 | Category, Release, Work item code 등은 KG 영역 |
| Track Changes 마크업 | 최종본 기준으로 추출 |

> 비고: pCR · agenda · draft TS · Work Plan 유형도 모두 싣는다. 분할 방식은 유형과 상관없이 본문 형식에 따라 고르고(CR-Form → CR, LS 머리말 → LS, 그 밖 → discussion), 유형으로 빼야 할 때는 질의에서 `type` 필터로 뺀다(§3.8.7).

---

### 1.4 KG 연동 패턴

| 패턴 | 설명 | 예시 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 메타데이터 조회 | "DRX 검색" → Tdoc 반환 → 회사, 상태 등 조회 |
| KG → Vector | 메타데이터 필터 후 시맨틱 검색 | "Xiaomi Tdoc 중 LP-WUS 검색" |
| KG → Vector → KG | Resolution에서 Tdoc 찾고 원문 검색 | Agreement → 참조 Tdoc → 본문 내용 |

---

## Step-2: 데이터 소스

---

### 2.1 대상 문서

### 전체 범위

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN2#93 ~ #132 (Phase-1과 동일, 58개) |
| 총 Tdoc 수 | [P6-V01]건 (Phase-1 dedup 기준) |
| 문서 형식 | docx (.DOCX 대문자 포함, case-insensitive 처리) |

### PoC 범위 (구현 가능성 검증)

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN2#130 |
| 총 Tdoc 수 | [P6-V02]건 (TDoc List 등록) |
| 파싱 완료 수 | [P6-V03]건 (docx 파싱 완료) |
| 선정 이유 | 최신 회의, PoC 단위 규모 적합 |

> 비고: [P6-V02] → [P6-V03] 감소 원인은 Appendix A 참조

---

### 2.2 Tdoc 문서 구조 분석

### 공통 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| 표지 | TDoc 번호, 회의, Source, Title 등 | ❌ (KG에 있음) |
| 목차 | 섹션 목록 (긴 문서에만 존재) | ❌ |
| Introduction | 배경, WID 인용 | ✅ |
| Discussion/Analysis | 기술 분석, 프로토콜 절차 설명 | ✅ |
| Proposal/Observation | 제안 요약 | ✅ |
| Conclusion | 결론 | ✅ |
| References | 참고문헌 목록 | ❌ |

### RAN2 고유 구조: Draft Running CR

| 항목 | 설명 |
| --- | --- |
| 정의 | 특정 Work Item의 진행 중인 Spec 변경 사항을 하나의 문서로 통합한 것 |
| 특성 | 초대형 문서 (8,000+ 문단), Heading 구조 없는 경우 있음 |
| 예시 | R2-2503413 "Draft 331 running CR for UE capability" (초대형, 무헤딩) |
| 처리 | 섹션 단위 청킹 불가 시 고정 토큰 분할 폴백 적용 |

> 비고: RAN2의 핵심 Spec인 38.331(RRC)은 3GPP 최대 규모 Spec 중 하나로, running CR도 초대형이다. RAN1에는 이 정도 규모의 running CR이 드물다.

---

### 2.3 문서 유형별 특성

| Type | 특성 | 비고 |
| --- | --- | --- |
| discussion | 기술 제안, 프로토콜 분석 | RRC/MAC/PDCP 관련 논의, 표 많음 |
| CR | 규격 변경 제안 | CR-Form + Text Proposal |
| draftCR | CR 초안 | CR-Form + Text Proposal |
| LS in | 타 WG 협조 요청 (수신) | 짧음 (1~2페이지) |
| LS out | 타 WG 협조 요청 (발신) | 짧음 (1~2페이지) |
| report | Final Minutes Report | 초대형 문서 |
| pCR | TR · draft TS 대상 Pseudo CR | Text Proposal. CR-Form 이 있으면 CR 처리, 없으면 discussion 처리 |
| agenda | 회의 의제 | 의제 항목마다 다룰 범위가 적혀 있다. discussion 처리 |
| draft TS | TS 초안 | CR-Form 이 있으면 CR 처리, 없으면 discussion 처리 |
| Work Plan | 작업 일정표 | WI 목표와 회의별 할 일 · 일정. discussion 처리 |

> 비고: RAN2#130 TDoc List([P6-V02]) 기준. 파서는 본문 형식에 따라 분할 방식을 다시 고르므로 분할 방식은 원본 Type 과 다를 수 있다. 페이로드의 `type` 은 원본 Type(KG `Tdoc.type`)을 그대로 싣는다(§3.3).

> 비고: RAN2의 CR 비중은 매우 높다. RAN2가 담당하는 38.331(RRC)의 규모가 크고, 회의당 CR 제출이 많기 때문이다. 이에 따라 CR-Form 파싱 로직의 정확도가 전체 커버리지에 미치는 영향이 크다.

---

### 2.4 문서 길이 분포

| 유형 | 기준 | 예시 |
| --- | --- | --- |
| 짧은 문서 | < [P6-V07] 문단 | LS, 짧은 discussion |
| 일반 문서 | [P6-V07]~[P6-V08] 문단 | 일반 discussion, CR |
| 긴 문서 | [P6-V08]~[P6-V09] 문단 | 대규모 discussion |
| 초대형 문서 | [P6-V09]+ 문단 | Draft running CR, Final Report |

> 비고: RAN2는 일반 문서가 주를 이루며, CR 비중이 높아 일반 문서 범위에 CR이 대거 포함된다.

---

### 2.5 특수 요소 처리

| 요소 | 빈도 | Vector DB용 | 렌더링용 저장 |
| --- | --- | --- | --- |
| 표 (Table) | 높음 | 텍스트 추출, 캡션 포함 | 원본 HTML |
| 그림 (Figure) | 중간 | 캡션만 추출 | 원본 이미지 파일 |
| 수식 (OMML · 수식 개체) | 두 회의 표본에서 98/2,768문서 (§3.8.1) | 선형 표기 글로 제자리에 포함 (지운 수식 제외) | LaTeX 변환 (`equations.json`) |
| Agreement/Proposal 박스 | 중간 | 텍스트 추출 (검색 중요도 높음) | - |
| Track Changes | 높음 (CR/draftCR 문서) | 최종본 기준 추출 | - |
| CR-Form | 높음 | 기술 설명만 추출 (아래 참조) | - |
| HTML 테이블 | 낮음 | 태그 제거 후 텍스트 추출 | 원본 HTML 유지 |

> 수식 빈도는 §3.8.1의 TSGR2_133bis·TSGR2_134 표본 측정이다. 수식이 있는 문서에서는 첨자 식별자와 기술 의미를 보존하도록 선형 표기와 렌더링 목록을 함께 저장한다.

> 비고: **Heading 없는 문서가 일정 비중 존재**한다. LS, Draft running CR, 일부 discussion에서 Heading 스타일을 사용하지 않는 경우가 있다. 이 경우 정규식 기반 섹션 헤딩 폴백이 필요하다.

### 2.5.1 테이블 유형 구분

| 유형 | 스타일 | 크기 | 용도 | 처리 |
| --- | --- | --- | --- | --- |
| Agreement 박스 | Table Grid | 1x1 | Proposal/Agreement 강조 | 텍스트 추출 (검색 중요도 높음) |
| 데이터 테이블 | Normal Table | NxM | 파라미터 비교, 시뮬레이션 결과 등 | HTML 저장 + 텍스트 추출 |

### 2.5.2 CR-Form 구조

CR-Form 이 있는 문서(CR · draftCR, CR-Form 을 붙인 pCR)는 다음 테이블 구조를 가짐:

| 순서 | 내용 | 감지 방법 | 처리 |
| --- | --- | --- | --- |
| Table 1 | Cover Sheet | 첫 셀에 "CR-Form" 또는 "CHANGE REQUEST" 포함 | 제외 (메타데이터) |
| Table 2 | 영향 범위 (Proposed change affects) | - | 제외 (메타데이터) |
| Table 3 | 메타데이터 (Title, Source to WG 등) | - | 제외 (KG에 있음) |
| 테이블 이후 | Text Proposal | Track Changes 포함 가능 | ✅ 추출 대상 |

> CR-Form 감지: Table 1 첫 번째 셀에 "CR-Form" 또는 "CHANGE REQUEST" 포함 여부로 판별

> 비고: RAN2의 CR 비중이 높으므로 CR-Form 파싱의 정확도가 전체 커버리지에 RAN1보다 큰 영향을 미친다.

---

### 2.6 샘플 문서 목록

| 파일 | Type | 특성 |
| --- | --- | --- |
| R2-2503343 | discussion | A-IoT paging, 표 포함 |
| R2-2503346 | discussion | Store and Forward, 프로토콜 절차 |
| R2-2503349 | discussion | LP-WUS monitoring in Connected mode |
| R2-2503352 | discussion | DL Coverage in NTN |
| R2-2503413 | discussion | Draft running CR (초대형, Heading 없음) |
| R2-2503302 | report | Meeting Report (초대형) |
| R2-2503358 | CR | UE Capability CR, 36.306 대상 |
| R2-2503377 | CR | 38.331 대상 (RRC) |
| R2-2503541 | pCR | TR 38.744 Text Proposal |
| R2-2503304 | LS in | CT1에서 수신, 짧은 문서 |
| R2-2503362 | LS out | SA4에 발신 |
| R2-2503314 | LS in | RAN1에서 수신, Heading 없음 |

---

## Step-3: 저장 구조

---

### 3.1 청크 단위

| 문서 유형 | 청크 단위 | 설명 | 실제 확인 |
| --- | --- | --- | --- |
| discussion (짧은 문서) | 문서 전체 | 섹션 구조 없음, 1청크로 처리 | [P6-V07] 문단 미만 |
| discussion (일반/긴) | 섹션 단위 | Introduction, Discussion, Proposal 등 | R2-2503343, R2-2503346 |
| discussion (초대형) | 하위 섹션 단위 | 2.1, 2.2, 3.1 등 | R2-2503445 |
| discussion (초대형, Heading 없음) | 고정 토큰 분할 | Heading 구조 미사용 시 폴백 | R2-2503413 (Draft running CR) |
| CR / draftCR / pCR (CR-Form 있음) | CR-Form + Text Proposal | CR-Form 의 구조화 칸은 빼고 Reason · Summary · Consequences 글을 한 절로, 양식 뒤 본문을 Text Proposal 로 | R2-2503358, R2-2313668 |
| pCR / draft TS (CR-Form 없음) | 섹션 단위 | discussion 과 같이 Heading 절 단위 | R2-2503541, R2-2503997 |
| LS in / LS out | 문서 전체 | 1~2페이지로 짧음 | R2-2503304, R2-2503362 |
| report | 섹션 단위 또는 제외 | 초대형 문서, 특수 처리 | R2-2503302 |
| agenda / Work Plan | 섹션 단위 | discussion 과 같이 Heading 절 단위. 질의에서 `type` 필터로 뺄 수 있다 | R2-2503301, R2-2504370 |

> 비고: RAN2 고유 처리 — "Heading 없는 초대형 문서" 행이 RAN1에 없는 항목이다. Draft running CR(예: R2-2503413)은 Heading 스타일이 없어 섹션 분할이 불가능하므로, 고정 토큰 분할로 폴백한다.

---

### 3.1.1 문서 길이 기준

| 구분 | 기준 | 청크 전략 |
| --- | --- | --- |
| 짧은 문서 | < [P6-V07] 문단 | 문서 전체를 1청크 |
| 일반 문서 | [P6-V07]~[P6-V08] 문단 | 섹션 단위 |
| 긴 문서 | [P6-V08]~[P6-V09] 문단 | 섹션 단위 (필요 시 분할) |
| 초대형 문서 | [P6-V09]+ 문단 | 하위 섹션 단위 |

> 비고: 위 기준은 PoC 결과에 따라 조정 가능

---

### 3.2 청크 분할 기준

| 기준 | 설명 |
| --- | --- |
| 1차 기준 | 섹션 헤더 (1. Introduction, 2. Discussion 등) |
| 2차 기준 | 하위 섹션 헤더 (2.1, 2.2 등) - 긴/초대형 문서만 |
| 폴백 기준 | 고정 토큰 분할 - Heading 없는 문서 전용 |

> 비고: RAN1에는 폴백 기준이 명시되지 않았다. RAN2는 Heading 없는 문서가 적지 않아 명시적 폴백 전략이 필요하다.

> 섹션 제목 판정 — 위에서부터 차례로 보고 먼저 맞는 규칙을 쓴다.
> 1. 문단 스타일 이름이 `Heading N` 이면 수준 N 이다. 현지화된 Word 는 styleId 가 `30` · `Titre3` 처럼 바뀌므로 styleId 가 아니라 스타일 이름으로 본다.
> 2. 스타일이 개요 수준(`w:outlineLvl` 0~8)을 선언하면 제목이고 수준은 값+1 이다. 선언이 없으면 `w:basedOn` 으로 이어진 부모 스타일의 값을 따른다. 문단에 직접 준 서식은 보지 않는다. `RAN4 H1` · `3GPP H2` · `H3_Proposal` · `标题一` 같은 사용자 정의 · 현지화 제목 스타일이 여기서 잡힌다. 문서 제목 스타일 `Title` · `Subtitle` 은 표지 자리라 뺀다.
> 3. 스타일로 판정되지 않으면 번호 패턴을 본다. 번호 뒤 공백 다음 바로 글이 오거나(`2.1 Discussion`, 번호 깊이 제한 없음), 여러 단 번호 뒤 탭 하나 다음 바로 글이 오면(`5.2.2\tGeneral`) 제목이고 수준은 번호 단 수다. 한 단 번호 뒤 탭(`1.\tThe UE …`)과 공백 뒤 탭(`2. \tThe …`)은 번호 목록, 탭 둘(`30.04.2024\t\t…`)은 변경 이력 줄, 3GPP 목록 스타일 `B1`~`B5` 문단과 쪽번호로 끝나는 목차 줄은 제목으로 보지 않는다.
>
> 목차 스타일(`toc N` · `Contents N`) 문단은 어느 규칙으로도 제목이 되지 않는다(1.3 포함/제외 범위의 목차). 개요 수준을 선언한 스타일에는 `Contact`(연락처 줄) · `Separation`(`< Unchanged sections omitted >`)처럼 절 제목이 아닌 것도 드물게 있어 그대로 제목으로 잡힌다.

### 3.2.1 청크 크기 제한

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 최소 청크 병합 기준 | [P6-V04] 토큰 | 인접 청크와 병합을 시도하며 최대 크기 조건에 따라 작은 청크가 남을 수 있음 |
| 최대 청크 | [P6-V05] 토큰 | 초과 시 분할 |
| 오버랩 | [P6-V06] 토큰 | 분할 시 문맥 유지용 |
| HARD_MAX (절대 상한) | [P6-V16] 토큰 | 단일 paragraph 초과 시 행/문자 단위 강제 split. 정규 hook 통합 |
| EMBEDDING_MODEL | [P6-V17] | 모델 한계 8,192 토큰. chunker 변경 시 한계 일치 검증 필수 |

> 비고: 위 값은 PoC 결과에 따라 조정 가능

> 비고: 문서 마지막 섹션 등 병합/분할 대상이 없는 경우, ≤1% 범위의 예외를 허용한다

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-1 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| chunkId | String | 청크 고유 ID | "R2-2503343-003" | 조회/업데이트 | - |
| tdocNumber | String | Tdoc 번호 (KG 연결 키) | "R2-2503343" | KG 연결 | Tdoc.tdocNumber |
| meetingId | String | 회의 ID | "RAN2#130" | 필터링 | 파싱 산출 디렉토리 이름(`vectordb/parsed/tdocs/{WG}/{디렉토리}` — `02_load_qdrant.load_chunks_from_directory` 가 `meeting_dir.name` 을 그대로 적는다). 정본형이 아니라 TDoc List 가 적은 형태라 `Meeting.canonicalMeetingNumber` 와 늘 같지는 않다 |
| source | Array | 제출 회사 (복수 가능) | ["Example Company"] | 필터링 | `Company.name` (via submittedBy) |
| type | String | 문서 유형 | "discussion" | 필터링 | Tdoc.type — 3GPP TDoc 목록의 Type 값('discussion' · 'CR' · 'draftCR' · 'LS out' · 'LS in' · 'report' 등). `01_enrich_metadata.py` 가 chunks.json 의 `metadata.type` 에 적은 값을 `02_load_qdrant.load_chunks_from_directory` 가 싣는다. 파서가 chunks.json 머리에 적는 `type` 은 본문 분할 방식을 지정한 값('CR' · 'draftCR' · 'LS_in' · 'LS_out' · 'report' · 'discussion' — CR 양식이 없는 pCR 은 'discussion')이라 유형 필터에 쓰지 않고, KG 에 문서가 없어 `metadata.type` 이 빈 때만 대신 싣는다 |
| release | String | 타겟 Release | "Rel-19" | 필터링 | `Release.name` (via targetRelease) |
| agendaItem | String | Agenda Item 번호 | "8.2.2" | 필터링 | AgendaItem.agendaNumber (via belongsTo) |
| title | String | TDoc 제목 | "Example paging proposal" | 결과 표시 | Tdoc.title |
| sectionTitle | String | 섹션 제목 | "2. Discussion" | 참조용 | - |
| chunkIndex | Integer | 청크 순서 | 3 | 참조용 | - |

> 메타데이터 획득: tdocNumber로 Neo4j에서 조회하여 각 청크에 첨부

> chunkId 생성 규칙: `{tdocNumber}-{chunkIndex:03d}`

> 비고: 메타데이터 스키마는 RAN1과 동일하다. 필드명, 타입, 용도 모두 호환. 차이는 값의 도메인뿐이다 (R2- 접두사, RAN2#NNN, 8.x.x 형태 Agenda Item 등).

---

### 3.4 KG 연결 키

| Vector DB | 연결 키 | Neo4j (KG) |
| --- | --- | --- |
| 청크 메타데이터 | tdocNumber | Tdoc 노드 |

```
[Vector DB 청크]                    [Neo4j KG]
tdocNumber: "R2-2503343" ──────→ (Tdoc {tdocNumber: "R2-2503343"})
meetingId: "RAN2#130"                        │
source: ["Example Company"]                  ├── :SUBMITTED_BY → (Company)
type: "discussion"                           ├── :PRESENTED_AT → (Meeting)
release: "Rel-19"                            ├── :TARGET_RELEASE → (Release)
agendaItem: "8.2.2"                          ├── :BELONGS_TO → (AgendaItem)
title: "Example paging proposal"             └── :REFERENCED_BY → (Resolution)
```

---

### 3.5 저장 예시

R2-2503346을 바탕으로 만든 청크 구성 예시입니다. 아래 주제 절 제목, 제출 기관, 문서 제목은 설명용입니다.

| chunkIndex | sectionTitle | 내용 (요약) |
| --- | --- | --- |
| 1 | Introduction | WID 배경, S&F 기능 소개 |
| 2 | Store and Forward example | 프로토콜 절차 분석 |
| 3 | Proposal | Proposal 1~3 |
| 4 | Conclusion | 결론 |
| 5 | References | 참고문헌 목록 (제외 대상) |

모든 청크에 동일한 메타데이터 첨부:

```json
{
  "tdocNumber": "R2-2503346",
  "meetingId": "RAN2#130",
  "source": ["Example Company"],
  "type": "discussion",
  "release": "Rel-19",
  "agendaItem": "8.9.2",
  "title": "Example Store and Forward proposal",
  "sectionTitle": "Store and Forward example",
  "chunkIndex": 2
}
```

---

### 3.6 렌더링용 저장 구조

Vector DB와 별도로 UI 렌더링을 위한 원본 콘텐츠 저장:

**목적**: 원본 Tdoc 파일을 열지 않고도 Figure, Table, Equation 렌더링

**저장 구조**:

```
{TDoc 파싱 출력 루트}/{meeting_id}/{tdoc_number}/
├── chunks.json           # 청크 + 메타데이터 (Vector DB 적재용)
├── figures/
│   ├── index.json        # Figure 메타데이터 목록
│   └── media/
│       ├── image1.png
│       └── image2.emf
├── tables/
│   ├── index.json        # Table 메타데이터 목록
│   └── html/
│       ├── table_1.html
│       └── table_2.html
└── equations.json        # 수식 목록: OMML · 수식 개체, OMML 은 LaTeX 포함
```

> 비고: RAN2 산출물은 `.../RAN2/...` 경로에 배치된다.

> 수식이 없고 기존 `equations.json`도 없으면 03은 이 파일을 만들지 않는다. 기존 파일이 있으면 빈 수식 목록으로 갱신한다.

**파일별 내용**:

| 파일 | 내용 |
| --- | --- |
| `chunks.json` | 섹션별 청크 텍스트 + 메타데이터 |
| `figures/index.json` | Figure ID, 캡션, 파일 경로 |
| `tables/index.json` | Table ID, 캡션, 파일 경로, 내부 수식 목록 |
| `equations.json` | 문서 내 수식 목록 (OMML · 수식 개체, 위치, 선형 글, OMML 의 LaTeX) |

**Figure index.json 예시**:

```json
{
  "tdocNumber": "R2-2503343",
  "meetingId": "RAN2#130",
  "figures": [
    {
      "figureId": "FIG-R2-2503343-001",
      "figureNumber": "Figure 1",
      "caption": "Figure 1: Example paging procedure",
      "filePath": "media/image1.png"
    }
  ],
  "image_count": 2,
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

**Table index.json 예시**:

```json
{
  "tdocNumber": "R2-2503343",
  "tables": [
    {
      "tableId": "TBL-R2-2503343-001",
      "tableNumber": "Table 1",
      "caption": "Table 1: Example parameters",
      "filePath": "tables/html/table_001.html",
      "equations": [],
      "isAgreementBox": false
    }
  ]
}
```

Table 객체 필드:

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| tableId | String | 필수 | 테이블 고유 ID. 형식: `TBL-{tdocNumber}-{순번:03d}` |
| tableNumber | String | 선택 | 캡션에서 추출한 테이블 번호 |
| caption | String | 선택 | 테이블 캡션 |
| filePath | String | 필수 | HTML 파일 경로 |
| equations | Array | 선택 | 테이블 내 수식 LaTeX 목록 |
| isAgreementBox | Boolean | 필수 | §2.5.1 Agreement 박스 여부 |

> 비고: figures/index.json과 달리 top-level에 `meetingId`를 포함하지 않는다. 회의 ID는 디렉토리 경로(미팅ID/TDoc번호 계층)에서 추론한다.

**equations.json 예시**:

```json
{
  "tdocNumber": "R2-2503343",
  "meetingId": "RAN2#130",
  "equations": [],
  "enhanced": true,
  "total_count": 0,
  "omml_count": 0,
  "ole_count": 0,
  "with_latex": 0
}
```

> 위 예시는 수식이 없는 문서의 보강 결과다. 실제 목록은 문서에서 읽은 수식에 따라 채운다.

equations.json top-level 필드:

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| tdocNumber | String | 필수 | Tdoc 번호 |
| meetingId | String | 필수 | 회의 ID |
| equations | Array | 필수 | Equation 객체 배열 |
| enhanced | Boolean | 필수 | Enhancement 처리 완료 여부 |
| total_count | Integer | 필수 | 문서 내 총 수식 수 (OMML + 수식 개체) |
| omml_count | Integer | 필수 | OMML 수식 수 (`source` 가 `omml` 인 항목) |
| ole_count | Integer | 필수 | 수식 개체 수 (`source` 가 `ole` 인 항목) |
| with_latex | Integer | 필수 | LaTeX 변환 완료된 수식 수 |

Equation 객체 필드:

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| equationId | String | 필수 | 수식 고유 ID. 형식: `EQ-{tdocNumber}-{순번:03d}` |
| index | Integer | 필수 | 수식 순서 번호 (1-based) |
| mathml | String | 필수 | Office MathML (OMML) 원본. `<math>` 태그로 래핑된 OMML. 수식 개체는 빈 글 |
| latex | String | 선택 | LaTeX 변환 결과. Enhancement 미처리 시 null. 수식 개체는 빈 글 |
| context | String | 필수 | 수식 주변 텍스트 |
| paragraph_index | Integer | 필수 | 문서 내 문단 인덱스 |
| source | String | 필수 | `omml` = OMML 수식(`m:oMath`), `ole` = 수식 개체(`w:object`, ProgID `Equation.`) |
| text | String | 필수 | 청크 본문이 이 수식 자리에 넣는 선형 표기 글 |

> 비고: 목록은 청크 본문이 선형 표기 글을 넣는 자리의 수식을 문서 차례대로 담는다. 지운 수식, `mc:AlternateContent` 의 Fallback 사본, 글을 읽지 못한 수식 개체는 넣지 않는다. 03 과 05 가 같은 목록을 쓰므로 `equationId` 가 같다. `source` · `text` · `omml_count` · `ole_count` 가 없는 파일은 수식 개체를 담기 전에 만든 것이고 OMML 만 담는다.

### 3.6.1 그림 캡션 짝 규칙

요약과 합성 배치 기대 표는 [공통 계약](../../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions), 실행 검증은 [캡션 짝 회귀 검사](../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py)를 따른다.

---

### 3.7 검증 결과

| 검증 항목 | 실제 확인 문서 | 상태 |
| --- | --- | --- |
| discussion (짧은) | R2-2503304 (LS와 유사 길이) | ✅ |
| discussion (일반) | R2-2503343, R2-2503346, R2-2503349 | ✅ |
| discussion (초대형, Heading 없음) | R2-2503413 | ✅ |
| discussion (초대형, Heading 있음) | R2-2503445 | ✅ |
| CR | R2-2503358, R2-2503377 | ✅ |
| draftCR | R2-2503360 | ✅ |
| pCR | R2-2503541 | ✅ |
| LS in | R2-2503304, R2-2503314 | ✅ |
| LS out | R2-2503362 | ✅ |
| report | R2-2503302 | ✅ |
| 메타데이터 필드 | TDoc List Excel에서 검증 | ✅ |
| KG 연결 키 | Phase-1 Spec과 일치 | ✅ |

### 3.8 설계 결정 노트

### 3.8.1 수식 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 청크 본문의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 최근 두 회의(TSGR2_133bis · TSGR2_134)에서 파서가 고르는 ZIP 형식 문서 2,768 개를 쟀다. 수식이 있는 문서는 98 개로 드물다. 지우지 않은 수식 868 개(OMML 780 · 수식 개체 88) 가운데 434 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 369 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 314 개 가운데 242 개가 수식에만 나온다(R2-2603460 은 수식 34 개, 식별자 13 개 가운데 12 개) |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다 |
| **영향** | 수식이 있는 문서는 적지만, 그 문서에서는 수식을 빼면 식별자 대부분이 청크에서 사라진다 |
| **렌더링** | LaTeX 는 렌더링용으로 `equations.json` 에 따로 둔다. 청크 본문의 선형 표기와 별개다 |

### 3.8.2 pptx 제외 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | pptx 파일은 Phase-6 범위에서 제외 |
| **근거** | docx와 파싱 로직 상이 |
| **trade-off** | 일부 Highlights, 발표자료 누락 가능 |
| **대안** | 향후 pptx 파서 추가 시 확장 가능 |

### 3.8.3 청크 단위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 섹션/하위 섹션 기반 청킹 (고정 토큰 아님) + Heading 없는 문서는 고정 토큰 폴백 |
| **근거** | Tdoc은 섹션 구조가 명확한 경우 의미 단위 보존이 유리. Heading 없는 문서는 정규식 기반 폴백 후 고정 토큰 분할 |
| **trade-off** | 청크 크기 불균일 가능, 폴백 문서의 의미 단위 손실 가능 |

### 3.8.4 report 유형 처리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | Final Minutes Report는 섹션 단위로 청킹하되, 필요 시 제외 가능 |
| **근거** | 초대형 문서, 회의 전체 기록으로 검색 노이즈 가능성 |
| **trade-off** | 제외 시 회의 전체 맥락 검색 불가 |
| **대안** | Agenda Item별로 분리하여 별도 처리 |

### 3.8.5 짧은 문서 청킹 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 짧은 문서는 전체를 1청크로 처리 |
| **근거** | 섹션 구조가 없거나 불명확, 분할 시 의미 손실 |
| **trade-off** | 청크 크기 불균일 |

### 3.8.6 Draft Running CR 처리 결정 (RAN2 고유)

| 항목 | 내용 |
| --- | --- |
| **결정** | Heading 없는 초대형 문서(Draft running CR 등)는 고정 토큰 분할 |
| **근거** | R2-2503413 등 초대형 문서에 Heading 스타일 미사용. 정규식 폴백으로도 섹션 분할 불가 시 고정 토큰 분할이 유일한 대안 |
| **trade-off** | 의미 단위 경계가 아닌 지점에서 분할될 수 있음 |
| **완화** | 오버랩([P6-V06] 토큰)으로 경계 문맥 보존 |

### 3.8.7 pCR · agenda · draft TS · Work Plan 유형 처리 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 네 유형 모두 싣는다. pCR · draft TS 는 CR-Form 이 있으면 CR 처리, 없으면 discussion 처리하고, agenda · Work Plan 은 discussion 처리한다. 페이로드 `type` 에 원본 Type 을 실어 질의에서 거를 수 있게 한다 |
| **근거** | 본문으로 분할 방식을 정한다. R2-2313668(pCR)은 CR-Form 뒤에 TR 38.843 본문이 이어진다. R2-2503541(pCR)과 R2-2503997(draft TS)은 양식 없이 Foreword·Scope·본문을 담아 Heading 절이 의미 단위다. Work Plan은 작업 항목의 목표와 회의별 할 일을 담고(R2-2504370), agenda는 의제별 논의 범위를 정한다(R2-2503301). 다른 자료에서 찾기 어려운 내용은 적재하고, 필요하면 질의할 때 원래 Type으로 제외한다. 기존 적재도 이 유형들을 제외하지 않았다. |
| **trade-off** | 의제 목록 · 일정표 청크가 일반 기술 질의 결과에 섞일 수 있다. 섞이면 질의에서 `type` 필터로 agenda · Work Plan 을 뺀다 |

## Step-4: 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step 1에서 정의한 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |

---

### 4.2 성공 기준 정의

| 지표 | 설명 | 비고 |
| --- | --- | --- |
| Precision@5 | 상위 5개 중 관련 문서 비율 | PoC 기준 |
| Recall@K | 상위 K개 내 기대 Tdoc 1건 이상 포함된 CQ 비율 | K는 CQ별 기대 문서 수에 따라 10~20 가변 |
| 메타데이터 정확성 | 반환된 청크의 메타데이터가 정확한가 | 필수 |

> Recall@K 정의: 각 CQ에 대해 상위 K개 검색 결과 내 기대 Tdoc이 1건 이상 포함되면 해당 CQ는 PASS. 전체 CQ 중 PASS 비율이 기준 이상이면 성공.

---

### 4.3 테스트 케이스

### 시나리오 1: 기술 키워드 검색

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "A-IoT paging" | R2-2503343 | Recall@10 |
| 1-2 | "Store and Forward operation" | R2-2503346 | Recall@10 |
| 1-3 | "LP-WUS monitoring in Connected mode" | R2-2503349 | Recall@10 |
| 1-4 | "DL Coverage in NTN" | R2-2503352 | Recall@10 |
| 1-5 | "on-demand SIB1" | R2-2503351 | Recall@10 |
| 1-6 | "IoT-NTN TDD mode" | R2-2503350 | Recall@10 |

### 시나리오 2: 회사 + 기술 조합 검색

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "paging" | source=Futurewei | R2-2503343 | Recall@5 |
| 2-2 | "NTN" | source=vivo | R2-2503352 | Recall@5 |
| 2-3 | "LP-WUS" | source=Xiaomi | R2-2503349 | Recall@5 |
| 2-4 | "S&F operation" | source=["Xiaomi"] | R2-2503346 | Recall@5 |

### 시나리오 3: Resolution 근거 검색

> 의존성: KG 연동 완료 후 테스트 가능

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 3-1 | Agreement "X" → 참조 Tdoc 본문 | 관련 청크 반환 | 관련성 확인 |
| 3-2 | Conclusion "Y" → 참조 Tdoc 본문 | 관련 청크 반환 | 관련성 확인 |

### 시나리오 4: Spec 조항 기반 검색

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | "38.331 변경" | R2-2503377 또는 R2-2503383 | Recall@10 |
| 4-2 | "36.306" | R2-2503358 | Recall@10 |
| 4-3 | "38.321" | MAC 관련 CR 반환 | Recall@10 |

> 비고: RAN2의 핵심 Spec은 38.331(RRC), 38.321(MAC), 38.323(PDCP)이다.

### 시나리오 5: 시맨틱 검색 (유사 의미)

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 5-1 | "페이징 개선" (한국어) | R2-2503343 | Recall@10 |
| 5-2 | "이동성 관리" (한국어) | mobility 관련 Tdoc | Recall@10 |
| 5-3 | "random access procedure" | R2-2503344 | Recall@10 |
| 5-4 | "power saving in connected mode" | LP-WUS 또는 DRX 관련 Tdoc | Recall@10 |

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | meetingId="RAN2#130" | "NTN" | RAN2#130 문서만 반환 | 100% 필터 정확성 |
| F-2 | type="CR" 또는 "draftCR" | "38.331" | CR/draftCR 문서만 반환 | 100% 필터 정확성 |
| F-3 | release="Rel-19" | "paging" | Rel-19 문서만 반환 | 100% 필터 정확성 |
| F-4 | agendaItem="8.2.2" | "A-IoT" | R2-2503343 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the proposal" | 다수 문서 반환 | 노이즈 확인 (전체 범위 임계값 [P6-V15]) |
| E-3 | 특수문자 포함 "38.331" | 정상 검색 | R2-2503377 등 반환 |
| E-4 | 긴 쿼리 (문장) | 정상 검색 | 관련 문서 반환 |
| E-5 | Heading 없는 문서 내용 검색 | R2-2503413 내 내용 검색 | 관련 청크 반환 |

> 비고: E-5는 RAN2 고유 엣지 케이스다. Heading 없는 초대형 문서(Draft running CR)가 고정 토큰 분할로 적재된 후에도 내용 검색이 가능한지 확인한다.

---

### 4.6 검증 프로세스

```
[1단계] 테스트 데이터 준비
- 확보된 Tdoc docx 파일 청킹
- Vector DB에 저장
│
▼
[2단계] 기본 테스트 (시나리오 1, 4, 5)
- KG 연동 없이 실행 가능
- 검색 결과 기록
│
▼
[3단계] 필터링 테스트 (시나리오 2, 메타데이터 필터)
- 메타데이터 기반 필터링 검증
│
▼
[4단계] KG 연동 테스트 (시나리오 3)
- KG 연동 완료 후 실행
│
▼
[5단계] 엣지 케이스 테스트
- 예외 상황 검증 (E-5: Heading 없는 문서 포함)
│
▼
[6단계] 결과 평가 및 리포트 작성
```

**[6단계] 성공 판정 기준**

| 항목 | PASS 기준 | 현재 실측 (Appendix A) |
| --- | --- | --- |
| scoped CQ Recall@10 | ≥ 5/6 (83.3%) | P6-V13 = 4/6 (66.7%) → Known Limitation |
| full-scope CQ | ≥ 5/6 | P6-V14 = 0/6 — 저장 실행 결과. 당시 expected 구성 문제를 원인 후보로 기록 |
| 메타데이터 필터 | 100% | ✅ |
| 노이즈 쿼리 임계값 | score < P6-V15 | ✅ |

저장된 scoped 4/6·full-scope 0/6은 해당 실행의 결과로 유지한다. 당시 문서는 expected 선정 방식과 임베딩 검색의 차이를 원인 후보로 기록했다. 후속 검토는 원래 질문·expected·검색 결과를 보존하고 실제 반환 문서의 관련성을 대조한다. 평가 자료를 바꾸어 점수를 복원하는 절차로 사용하지 않으며, 모델 검토는 추가 과금 API 없이 Claude Code 또는 Codex 세션에서 수행한다.

---

### 4.7 검증 리포트 형식

```
=== Phase-6 Vector DB 검증 결과 ===

[요약]
- 총 테스트 케이스: (§4.3~4.5 목록 참조)
- 통과: X개 (X%)
- 실패: X개 (X%)
- scoped CQ Recall@10: [P6-V13] / full-scope CQ: [P6-V14]

[지표별 결과]
| 지표 | 실제 | 상태 |
| --- | --- | --- |
| Precision@5 | ?% | ? |
| Recall@K | ?% | ? |
| 메타데이터 정확성 | ?% | ? |
| 필터 정확성 | ?% | ? |

[시나리오별 결과]

시나리오별 테스트 수는 §4.3~§4.5 목록 참조.

| 시나리오 | 통과 | 실패 | 통과율 |
| --- | --- | --- | --- |
| 1. 기술 키워드 | ? | ? | ?% |
| 2. 회사+기술 | ? | ? | ?% |
| 3. Resolution 근거 | ? | ? | ?% |
| 4. Spec 조항 | ? | ? | ?% |
| 5. 시맨틱 검색 | ? | ? | ?% |
| F. 메타데이터 필터 | ? | ? | ?% |
| E. 엣지 케이스 | ? | ? | ?% |

[실패 케이스 상세]
(실패한 케이스에 대한 분석)

[개선 제안]
(필요시 청킹 전략, 메타데이터, 임베딩 모델 등 개선 사항)
```

---

### 4.8 LLM 자연어 답변 검증

### 4.8.1 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | 검색 결과 기반 LLM 자연어 답변의 품질 검증 |
| 대상 | Phase-6 검색 시나리오 (§1.2)에 대응하는 자연어 질문 |

### 4.8.2 페르소나 정의

| 페르소나 | 역할 | 주요 질문 유형 |
| --- | --- | --- |
| 전략/기획팀 | 기술 동향 파악, 경쟁사 분석 | "A사가 제안한 X 프로토콜 절차 내용은?" |
| IP/특허팀 | 특정 기술 제안 원문 확인, 증거 확보 | "X 기술의 구체적 프로토콜 설계는?" |
| 표준화 엔지니어 | 기술 상세 내용 검색, 제안 비교 | "X와 Y 방식의 RRC 절차 차이점은?" |

> 비고: RAN2 도메인 특성상 질문이 프로토콜 절차, RRC 시그널링, MAC CE 설계 중심이다.

### 4.8.3 평가 기준

| 기준 | 설명 | 중요도 |
| --- | --- | --- |
| 정확성 | Ground Truth 핵심 내용과 일치 여부 | 필수 |
| 완전성 | 주요 내용 누락 없음 | 필수 |
| 출처 명시 | Tdoc 번호 정확히 인용 | 필수 |
| 가독성 | 답변 구조화 및 명확성 | 권장 |

### 4.8.4 검증 프로세스

```
[1] CQ 질문 입력 (페르소나 기반 자연어 질문)
         │
         ▼
[2] Vector 검색 (Top-K 청크 반환)
         │
         ▼
[3] KG 메타데이터 보강 (필요 시)
    - Resolution 상태 (approved/rejected)
    - 관련 Agreement/Conclusion 내용
    - 연결된 Tdoc 정보 (revision 등)
         │
         ▼
[4] LLM 답변 생성
         │
         ▼
[5] Ground Truth 대비 평가
    - 평가 기준별 판정
         │
         ▼
[6] 검증 리포트 작성
```

> 비고: 청크 메타데이터(source, release, agendaItem 등)는 이미 포함되어 있음. [3단계]는 청크에 없는 KG 정보가 필요한 경우에만 수행.

### 4.8.5 테스트 케이스 구조

각 테스트 케이스는 다음 항목을 포함:

| 항목 | 설명 | 예시 |
| --- | --- | --- |
| ID | 테스트 케이스 고유 ID | VDB-CQ-001 |
| 페르소나 | 질문자 역할 | 표준화 엔지니어 |
| 시나리오 | §1.2 시나리오 매핑 | 시나리오 1: 기술 키워드 검색 |
| 질문 | 자연어 질문 | "A-IoT paging 관련 제안 내용을 설명해줘" |
| 검색 쿼리 | Vector 검색 쿼리 | "A-IoT paging" |
| 필터 | 메타데이터 필터 조건 | {} |
| 기대 Tdoc | 검색 결과에 포함되어야 할 Tdoc | ["R2-2503343"] |
| Ground Truth | 정답 요약 | "Example verified summary of the paging proposal" |

### 4.8.5.1 CQ 데이터셋 범위

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 총 CQ 개수 | [P6-V##] | PoC 기준 — 실측은 Appendix A |
| 시나리오별 | [P6-V##] | 5개 시나리오 커버 — 실측은 Appendix A |

> 비고: 전체 범위 확장 시 CQ 개수 증가 가능

### 4.8.6 성공 기준

| 지표 | 기준 | 비고 |
| --- | --- | --- |
| 정확성 | ≥ 80% 테스트 케이스에서 Ground Truth 핵심 내용 포함 | PoC 기준 |
| 출처 명시율 | 100% | 모든 답변에 Tdoc 번호 인용 |
| 완전성 | ≥ 80% 테스트 케이스에서 주요 내용 누락 없음 | PoC 기준 |

### 4.9 Step 4 검증

| 검증 항목 | 기준 | 상태 |
| --- | --- | --- |
| 테스트 케이스 | Step 1 시나리오와 매핑됨 | ✅ |
| 성공 기준 | Precision@K, Recall@K 정의됨 | ✅ |
| 복수 회사 케이스 | 시나리오 2-4에 포함 | ✅ |
| 시나리오 3 의존성 | KG 연동 후 테스트 명시 | ✅ |
| 메타데이터 필터링 | 별도 섹션 추가됨 | ✅ |
| 엣지 케이스 | 별도 섹션 추가됨 (E-5: Heading 없는 문서 포함) | ✅ |
| 검증 프로세스 | 단계별 정의됨 | ✅ |
| 리포트 형식 | 지표별/시나리오별 결과 포함 | ✅ |
| LLM 답변 검증 | 평가 기준 및 프로세스 정의됨 | ✅ |
| RAN2 고유 테스트 | E-5 (Heading 없는 문서) 포함 | ✅ |

---

## Appendix A: 기준 수치

> 이 표에서 명세의 기준 수치를 관리한다.
> 기준값을 이 표에서 관리한다. 과거 실행 기록과 현행 설정을 구분한다.

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P6-V01 | 당시 RAN2 전체 TDoc 수 (중복 제거) | 120,000 | Phase-6 설계에 사용한 이전 Neo4j 집계. 앞선 117,756건에서 2,244건 늘었다. P6-V11의 Qdrant 적재는 116,114개 문서를 대상으로 했으며, 당시 그래프 기준 3,886건은 아직 반영되지 않았다. 최신 Phase-1 집계와 구분한다. |
| P6-V02 | RAN2#130 Tdoc 수 (TDoc List 등록) | 1,633 | PoC 대상 회의 TDoc List 전체 행 수 |
| P6-V03 | RAN2#130 파싱 완료 수 | 1,590 | PoC 기준. 전체 범위: 116,114 / 116,528 (99.64%). 미파싱 414건 = xlsx 191 + pptx 117(Spec 제외) + 빈등록 99 + 손상 7 |
| P6-V04 | 작은 청크 병합 기준 | 100 | §3.2.1. 미만이면 인접 청크와 병합을 시도한다. 최대 크기 조건에 따라 작은 청크가 남을 수 있다 |
| P6-V05 | 최대 청크 토큰 | 2,000 | §3.2.1. 초과 시 분할. PoC 결과에 따라 조정 가능 |
| P6-V06 | 청크 오버랩 토큰 | 100 | §3.2.1. 분할 시 문맥 유지용. PoC 결과에 따라 조정 가능 |
| P6-V07 | 짧은 문서 기준 | 30 문단 | §3.1. 미만 시 문서 전체를 1청크. PoC 결과에 따라 조정 가능 |
| P6-V08 | 긴 문서 기준 | 300 문단 | §3.1.1. 이상 시 필요에 따라 분할. PoC 결과에 따라 조정 가능 |
| P6-V09 | 초대형 문서 기준 | 500 문단 | §3.1.1. 이상 시 하위 섹션 단위. PoC 결과에 따라 조정 가능 |
| P6-V10 | 전체 범위 청크 수 | 1,021,104 | 적재 로그 (1회 실행 후 정리됨) "총 청크 수: 1021104" 인용. 파생 비고: 116,114 docs 기준 평균 8.793 chunks/doc (1,021,104 ÷ 116,114). "평균 8.8"은 반올림 표현이며 공식 `116,114 × 8.8 = 1,021,803.2`는 실측과 699 차이 — 계산 공식이 아니라 실측치를 기준으로 함 |
| P6-V11 | Qdrant 적재 포인트 | 1,020,769 | 재측정 (이전 1,020,765 = 적재 시점, +4). upsert 중 51건 덮어쓰기 (동일 chunkId). 적재율 99.97% |
| P6-V12 | 적재 소요 시간 | 11시간 (39,317초) | 26 pts/sec, batch_size=30, OpenRouter text-embedding-3-small — **이관 전 원격 공간 측정** |
| P6-V13 | scoped CQ Recall@10 | 4/6 (66.7%) | 재검증 실측 (이전 PoC 6/6). selection_method=Neo4j title vs 검증=Qdrant 임베딩 mismatch. `logs/tsg/RAN/formal/RAN2/phase-6/cq_search_results_independent_scoped.json`을 기준으로 확인 |
| P6-V14 | full-scope CQ | 0/6 (0%) | 재검증 실측 (이전 PoC 6/6). 당시 문서는 expected 구성 문제를 원인 후보로 기록했다. `logs/tsg/RAN/formal/RAN2/phase-6/cq_search_results_independent_full.json`의 원래 질문·expected·검색 결과를 함께 확인 |
| P6-V15 | 노이즈 쿼리 임계값 | < 0.4 | 전체 범위 기준. PoC 0.3 → 상향. 실측 0.359 |
| P6-V16 | HARD_MAX (절대 상한) | 6,500 토큰 | 신설 정규 프로세스 hardening. `parse_tdoc_lib.py` 의 chunks 저장 직전 `from common.chunker import enforce_hard_max` 호출하여 단일 paragraph가 한도 초과 시 행/문자 단위 강제 split. 임베딩 모델 한계(8,192) 기반 안전 마진. P2.b v2로 5,041 historical 위반 0건 해소 후 hook 통합. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P6-V17 | EMBEDDING_MODEL | 중앙 registry의 로컬 `BAAI/bge-m3` | 토큰 예산은 컬렉션에 등록한 인코더의 선언을 따릅니다. 위 원격 모델의 적재 시간·검색 평가는 이관 전 기록으로 보존합니다. |
