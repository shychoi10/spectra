# **phase-6:  Tdoc Vector DB 구축**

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

## **Step-0 배경**

> 이 문서는 Phase-6의 설계 기준과 당시 PoC 관측을 함께 보존합니다. 현행 실행 절차와 검증기 계약은 [Phase-6 README](../README.md)와 [Step 3 검증 안내](../step3_validation.md)를 따릅니다. Appendix A의 관측 수치는 해당 PoC 범위의 기록입니다.

### 0.1 구축 배경

| Phase | 저장 내용 | 검색 기반 |
| --- | --- | --- |
| Phase-1 | Tdoc 메타데이터 | 제목·회사·회의 등 구조화 정보 |
| Phase-2 | Resolution 내용 | 합의와 참조 관계 |
| **Phase-6** | **Tdoc 원문** | **본문의 의미 기반 검색** |

### 0.2 해결하는 문제

| 설계 당시 검색 기반 | Phase-6 확장 목표 |
| --- | --- |
| Tdoc 제목으로 검색 | Tdoc 본문 내용으로 검색 |
| Resolution 내용 검색 | Tdoc 원문 상세 내용 검색 |
| 키워드 매칭 검색 | 시맨틱 검색 (유사 의미 포함) |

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

---

### 1. 용어 정의

| 용어 | 정의 |
| --- | --- |
| 청크 (Chunk) | 문서를 검색 단위로 나눈 조각 |
| 임베딩 (Embedding) | 텍스트를 벡터로 변환한 것 |
| 시맨틱 검색 | 의미 기반 유사도 검색 |
| Hybrid 검색 | KG + Vector 조합 검색 |

---

### 2. 개요

| 항목 | 내용 |
| --- | --- |
| 목표 | Tdoc 원문 시맨틱 검색 |
| 주요 사용자 | 표준화 담당자, 기술 검토 담당자 |
| 기존 자산 | Neo4j (Tdoc 메타데이터, Resolution) |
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
| **대상 범위** | **RAN1#84 ~ #122b 전체 Tdoc** |
| **PoC 범위** | **RAN1#120 (구현 가능성 검증용)** |

---

### 1.2 검색 시나리오

### 시나리오 1: 기술 키워드 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "MIMO beamforming 관련 제안 내용 보여줘" | 본문에 MIMO beamforming 내용이 있는 Tdoc 반환 |
| "CSI feedback 관련 기술 제안들" | CSI feedback 관련 상세 내용 포함된 Tdoc 반환 |

### 시나리오 2: 회사 + 기술 조합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "삼성이 제안한 beam management 내용" | Samsung 제출 Tdoc 중 beam management 본문 검색 |
| "Qualcomm의 HARQ 관련 제안" | Qualcomm 제출 Tdoc 중 HARQ 본문 검색 |

### 시나리오 3: Resolution 근거 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Agreement의 근거가 된 제안 상세 내용은?" | Resolution → 참조 Tdoc → 원문 내용 반환 |
| "이 Conclusion이 나온 배경 제안들" | Resolution → 참조 Tdoc → 원문 내용 반환 |

### 시나리오 4: Spec 조항 기반 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.214 5.2절 관련 제안들" | 해당 Spec 조항 언급된 Tdoc 본문 검색 |
| "TS 38.211 변경 관련 제안 내용" | 해당 Spec 관련 CR/제안 본문 검색 |

### 시나리오 5: 시맨틱 검색 (유사 의미)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "빔 관리" 검색 | "beam management", "beam tracking" 등 포함된 Tdoc도 반환 |
| "전력 제어" 검색 | "power control", "TPC" 등 포함된 Tdoc도 반환 |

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
| 각주 (footnote) | 기술 설명의 일부 |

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
| pptx 파일 | docx와 형식이 다름 |
| CR-Form 구조화 메타정보 | Category, Release, Work item code 등은 KG 영역 |
| Track Changes 마크업 | 최종본 기준으로 추출 |

---

### 1.4 KG 연동 패턴

| 패턴 | 설명 | 예시 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 메타데이터 조회 | "MIMO 검색" → Tdoc 반환 → 회사, 상태 등 조회 |
| KG → Vector | 메타데이터 필터 후 시맨틱 검색 | "삼성 Tdoc 중 MIMO 검색" |
| KG → Vector → KG | Resolution에서 Tdoc 찾고 원문 검색 | Agreement → 참조 Tdoc → 본문 내용 |

---

## Step-2: 데이터 소스

---

### 2.1 대상 문서

### 전체 범위

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN1#84 ~ #122b (Phase-1과 동일) |
| 총 Tdoc 수 | [P1-V01]건 (Phase-1 기준) |
| 문서 형식 | docx |

### PoC 범위 (구현 가능성 검증)

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN1#120 (Athens, Greece, 2025.02.17-21) |
| 총 Tdoc 수 | [P6-V01]건 (Excel 등록) |
| 파싱 완료 수 | [P6-V02]건 (docx 파싱 완료) |
| 선정 이유 | PoC 선정 당시 최근 회의로서 다양한 문서 유형 포함 |

> 비고: [P6-V01] → [P6-V02] 감소 원인은 Appendix A 참조
>

---

### 2.2 Tdoc 문서 구조 분석

### 공통 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| 표지 | TDoc 번호, 회의, Source, Title 등 | ❌ (KG에 있음) |
| 목차 | 섹션 목록 (긴 문서에만 존재) | ❌ |
| Introduction | 배경, WID 인용 | ✅ |
| Discussion/Analysis | 기술 분석, 시뮬레이션 결과 | ✅ |
| Proposal/Observation | 제안 요약 | ✅ |
| Conclusion | 결론 | ✅ |
| References | 참고문헌 목록 | ❌ |

---

### 2.3 문서 유형별 특성
| Type | 특성 | 비고 |
| --- | --- | --- |
| discussion | 기술 제안, 시뮬레이션 | 표/그림 많음, 길이 다양. 비중 최대 |
| LS in | 타 WG 협조 요청 (수신) | 짧음 (1~2페이지) |
| CR | 규격 변경 제안 | CR-Form + Text Proposal |
| LS out | 타 WG 협조 요청 (발신) | 짧음 (1~2페이지) |
| other | Highlights 등 | pptx 다수 → 제외 |
| draftCR | CR 초안 | CR-Form + Text Proposal |
| report | Final Minutes Report | 초대형 문서, 특수 처리 필요 |

> 비고: 파서의 content-based 재분류(`classify_document_type()`)에 의해 Excel 원본 type과 일부 상이. Appendix A는 당시 PoC의 문서 총계와 파싱 완료 수를 기록한다.
>

---

### 2.4 문서 길이 분포
| 유형 | 기준 | 예시 |
| --- | --- | --- |
| 짧은 문서 | < [P6-V06] 문단 | LS, 짧은 discussion (소수) |
| 일반 문서 | [P6-V06]~[P6-V07] 문단 | 일반 discussion (대다수) |
| 긴 문서 | [P6-V07]~[P6-V08] 문단 | AI/ML, MIMO 종합 제안 (소수) |
| 초대형 문서 | [P6-V08]+ 문단 | 대규모 제안, Final Report (일부) |

> 이 표는 길이별 설계 기준과 예시다. 당시 PoC의 문서 총계와 파싱 완료 수는 Appendix A를 참조한다.

---

### 2.5 특수 요소 처리

| 요소 | 실제 확인 | Vector DB용 | 렌더링용 저장 |
| --- | --- | --- | --- |
| 표 (Table) | R1-2500033, R1-2500311 | 텍스트 추출, 캡션 포함 | 원본 HTML |
| 그림 (Figure) | R1-2500033, R1-2500060 | 캡션만 추출 | 원본 이미지 파일 |
| 수식 | R1-2605158, R1-2601752 | 선형 표기 글로 제자리에 포함 (OMML · 수식 개체, 지운 수식 제외) | LaTeX 변환 (`equations.json`) |
| Agreement/Proposal 박스 | R1-2500142, R1-2500151 | 텍스트 추출 (검색 중요도 높음) | - |
| Track Changes | R1-2500199 | 최종본 기준 추출 | - |
| CR-Form | R1-2500199 | 기술 설명만 추출 (아래 참조) | - |
| HTML 테이블 | R1-2500101 | 태그 제거 후 텍스트 추출 | 원본 HTML 유지 |

### 2.5.1 테이블 유형 구분

| 유형 | 스타일 | 크기 | 용도 | 처리 |
| --- | --- | --- | --- | --- |
| Agreement 박스 | Table Grid | 1x1 | Proposal/Agreement 강조 | 텍스트 추출 (검색 중요도 높음) |
| 데이터 테이블 | Normal Table | NxM | 시뮬레이션 결과 등 | HTML 저장 + 텍스트 추출 |

### 2.5.2 CR-Form 구조

CR/draftCR 문서는 앞쪽에 CR 양식 표를 두고 그 뒤에 변경 본문(Text Proposal)을 둔다:

| 순서 | 내용 | 감지 방법 | 처리 |
| --- | --- | --- | --- |
| Table 1 | Cover Sheet | 첫 칸에 "CR-Form" 또는 "CHANGE REQUEST" 포함 | 제외 (메타데이터) |
| Table 2 | 영향 범위 (Proposed change affects) | 텍스트가 있는 첫 셀이 양식 필드 라벨 | 제외 (메타데이터) |
| Table 3 | Title, Source to WG, Category, Release, Reason for change 등 | 텍스트가 있는 첫 셀이 양식 필드 라벨 | 기술 설명 칸 3개만 `CR-Form` 절로 추출, 나머지 칸은 제외 (KG에 있음) |
| 양식 이후 | Text Proposal | Track Changes 포함 가능 | ✅ 추출 대상 |

**양식 시작 표.** 처음 세 최상위 표 가운데 첫 칸에 "CR-Form" 또는 "CHANGE REQUEST" 가 있는 첫 표다. 토론 본문 뒤에 CR 을 붙인 문서는 앞에 본문 표가 있어 양식이 둘째 · 셋째 표에서 시작한다. 회의 머리줄("3GPP TSG-RAN WG1")은 키워드로 쓰지 않는다 — CR 이 아닌 문서의 첫 표에도 흔하다.

**시작 표 선택 검증:** staging 119,437 문서 전수에서 회의 머리줄까지 키워드로 쓰면 11,049건이 CR 로 분류되는데, 그중 10,833건은 표 1 에, 24건은 표 2~3 에 양식 키워드가 있었고 192건은 회의 머리줄만 맞은 CR 이 아닌 문서였다.

**양식 범위.** 시작 표 뒤 두 표 가운데, 텍스트가 있는 첫 셀이 양식 필드 라벨(Proposed change affects · Title · Source to WG/TSG · Work item code · Date · Category · Release · Reason for change · Summary of change · Consequences if … · Clauses affected · Other specs · Other comments · This CR …)인 줄을 담아 이어지는 표까지가 양식이다(많아야 셋). 양식 표 수는 문서마다 달라서 자리 셋을 무조건 빼면 양식이 표 하나 · 둘뿐인 CR 의 본문 표가 사라진다. 필드 라벨의 단어 사이 빈칸은 없어도 맞춘다 — LibreOffice 변환본은 필드 라벨의 공백을 잃기도 한다('Proposed changeaffects:').

**양식 범위 검증:** CR 문서 400건 표본(seed 211)의 양식 표 수는 3개 390건 · 2개 2건 · 1개 8건이다.

**머리 표.** 첫 표 앞에 글이 없고 첫 표의 첫 칸이 회의 머리줄이면(양식 키워드 없음) 그 표는 표지라 싣지 않는다(§1.3).

**기술 설명 칸.** 양식 표(칸 안에 든 표 포함 — 서식 전체를 한 칸짜리 겉 표에 담은 초안 CR)에서 필드 라벨 셀이 Reason for change · Summary of change · Consequences if not approved 인 줄의 뒤 칸 글을 값으로 삼아 `이름: 값` 줄로 싣는다. 그 아래 줄에서 필드 라벨 셀과 그 앞 칸이 비어 있으면 그 줄의 뒤 칸 글도 같은 값에 잇는다 — 값을 필드 라벨 아래 행에 쓴 양식과 필드 라벨 텍스트가 빠진 줄이 있는 양식이 이 꼴이다. 필드 라벨 셀에 다른 글이 있는 줄에서 멈추고, 세로 병합으로 같은 필드 라벨이 되풀이된 줄에서는 멈추지 않는다. 값이 빈 칸은 빼고, 같은 필드 라벨이 값과 함께 다시 나오면 처음 것만 쓴다. 필드 라벨은 글자만 남겨 맞춘다 — 옛 양식(CR-Form-v9.6)은 필드 라벨 셀에 도움말 기호를 함께 담고 줄을 바꾼다('Consequences if \t⌘\nnot approved:').

**기술 설명 필드 검증:** 400건 표본의 최상위 양식 표(칸 안 표 빼고)에서 필드 라벨 행 1,179개 가운데 1,172개는 같은 줄에 값이 있었고 7개는 값이 비어 있었으며, 아래 줄에 값을 이어 둔 꼴과 한 문서에 같은 필드 라벨이 두 번 나온 꼴은 없었다.

**절 구성.** CR 의 절은 다음 차례로 만든다.

| 절 | 내용 |
| --- | --- |
| 양식 앞 글 | 토론 본문 뒤에 CR 을 붙인 문서. 표지 줄 · 참고문헌을 뺀 나머지가 있을 때만 제목대로 나눠 싣는다(제목 앞 글은 `Preamble`) |
| `Tables` | 양식 앞 표(머리 표 빼고) |
| `CR-Form` | 기술 설명 칸 |
| `Text Proposal` | 양식 뒤 문단(목차 · 빈 문단 빼고, 규격의 References 절은 변경 대상이라 포함)과 양식 뒤 표의 글 |

Text Proposal 이 통째로 비면 양식 표를 다시 읽어 Text Proposal 에 싣는다. 초안 CR 은 양식과 변경 본문을 한 표 안에 함께 담기도 해서, 그때 양식을 빼면 본문이 통째로 사라진다. 이때는 기술 설명 칸도 그 안에 실리므로 `CR-Form` 절을 두지 않는다.

`CR-Form`의 필드 구조를 보여주는 설명용 예시:

```
Reason for change: <설명용 변경 이유>
Summary of change: <설명용 변경 요약>
Consequences if not approved: <설명용 미승인 영향>
```

400건 표본에서 `CR-Form` 절은 398건에 생겼다(칸 3개 394건 · 2개 4건). 나머지 2건은 값이 모두 빈 문서 1건과 양식을 다시 읽은 문서 1건이다. `CR-Form` 절 글자 수는 중앙값 682 · 최대 5,834 이고 전체 절 글자의 5.7% 다. 다른 절은 400건 모두 기술 설명 칸을 싣기 전과 같다.

---

### 2.6 샘플 문서 목록

| 파일 | Type | 특성 |
| --- | --- | --- |
| R1-2500033 | discussion | 표, 그림, 수식 |
| R1-2500050 | discussion | AI/ML beam management, Proposal 다수 |
| R1-2500060 | discussion | 매우 긴 문서, 목차 |
| R1-2500101 | discussion | HTML 테이블 다수 |
| R1-2500151 | discussion | 긴 문서 |
| R1-2500311 | discussion | 짧은 문서, 표 위주 |
| R1-2500005 | LS in | 짧은 문서 |
| R1-2500142 | LS out | Agreement 박스 |
| R1-2500199 | draftCR | CR-Form, 수식, Track Changes |
| R1-2501501 | CR | Text Proposal만 |

---

## Step-3: 저장 구조

---

### 3.1 청크 단위

| 문서 유형 | 청크 단위 | 설명 | 실제 확인 |
| --- | --- | --- | --- |
| discussion (짧은 문서) | 문서 전체 | 섹션 구조 없음, 1청크로 처리 | [P6-V06] 문단 미만 |
| discussion (일반/긴) | 섹션 단위 | Introduction, Discussion, Proposal 등 | R1-2500050, R1-2500311 |
| discussion (초대형) | 하위 섹션 단위 | 2.1, 2.2, 3.1 등 | R1-2500060, R1-2500151 |
| CR / draftCR | CR-Form 기술 설명 + Text Proposal | 양식 표는 기술 설명 칸만 `CR-Form` 절로 추출, 양식 뒤 본문 추출 (§2.5.2) | R1-2501501, R1-2500199 |
| LS in / LS out | 문서 전체 | 1~2페이지로 짧음 | R1-2500005, R1-2500142 |
| report | 섹션 단위 또는 제외 | 초대형 문서, 특수 처리 | R1-2500003 |

### 3.1.1 문서 길이 기준

| 구분 | 기준 | 청크 전략 |
| --- | --- | --- |
| 짧은 문서 | < [P6-V06] 문단 | 문서 전체를 1청크 |
| 일반 문서 | [P6-V06]~[P6-V07] 문단 | 섹션 단위 |
| 긴 문서 | [P6-V07]~[P6-V08] 문단 | 섹션 단위 (필요 시 분할) |
| 초대형 문서 | [P6-V08]+ 문단 | 하위 섹션 단위 |

> 비고: 위 기준은 PoC 결과에 따라 조정 가능
>

---

### 3.2 청크 분할 기준

| 기준 | 설명 |
| --- | --- |
| 1차 기준 | 섹션 헤더 (1. Introduction, 2. Discussion 등) |
| 2차 기준 | 하위 섹션 헤더 (2.1, 2.2 등) - 긴/초대형 문서만 |

> 섹션 제목 판정 — 위에서부터 차례로 보고 먼저 맞는 규칙을 쓴다.
> 1. 문단 스타일 이름이 `Heading N` 이면 수준 N 이다. 현지화된 Word 는 styleId 가 `30` · `Titre3` 처럼 바뀌므로 styleId 가 아니라 스타일 이름으로 본다.
> 2. 스타일이 개요 수준(`w:outlineLvl` 0~8)을 선언하면 제목이고 수준은 값+1 이다. 선언이 없으면 `w:basedOn` 으로 이어진 부모 스타일의 값을 따른다. 문단에 직접 준 서식은 보지 않는다. `RAN4 H1` · `3GPP H2` · `H3_Proposal` · `标题一` 같은 사용자 정의 · 현지화 제목 스타일이 여기서 잡힌다. 문서 제목 스타일 `Title` · `Subtitle` 은 표지 자리라 뺀다.
> 3. 스타일로 판정되지 않으면 번호 줄을 본다. 번호 줄은 번호 · 구분 · 글의 꼴이고, 구분은 빈칸(하나 이상) 또는 탭 하나이며 그 바로 뒤에 글이 와야 한다. 공백 뒤 탭(`2. \tThe …`)은 들여 쓴 번호 목록이고 탭 둘(`30.04.2024\t\t…`)은 변경 이력 줄이라 번호 줄이 아니다. 3GPP 목록 스타일 `B1`~`B5` 문단과 쪽번호로 끝나는 목차 줄도 번호 줄로 보지 않는다. 번호 줄은 아래 경우를 빼면 제목이고, 수준은 번호 단 수다.
>    - 공통: 글의 첫 낱말에 글자가 하나도 없으면 수식 조각이다(`1.96 * UC.` 의 `*`). 첫 낱말에 글자가 하나라도 있으면 글자로 시작하지 않아도 받는다(`(Void)` · `[Reserved]`). 다만 첫 낱말이 부호(`−` · `–` · `+` · `±` · `-`) 바로 뒤에 숫자가 오는 꼴이면 번호가 아니라 값 · 수식 줄이다.
>    - 여러 단 번호(`2.1` · `5.2.2`): 번호가 규격 번호 꼴(두 자리 · 점 · 세 자리)이면 절 번호가 아니다. 빈칸 구분이면 첫 낱말이 단위(`0.5 dB …` · `0.5 Mbps …`, 목록은 코드 `_UNIT_WORDS`)이거나 소문자로만 된 낱말일 때도 값 줄로 본다. `/` 로 이은 복합 단위는 앞뒤를 따로 맞추고, 뒤쪽의 앞자리 수는 떼고 본다(`dBm/3MHz` 의 `MHz`). 탭 구분은 소문자 낱말을 막지 않는다 — 탭 꼴은 값 줄에 드물고 `5.2\tvoid` 같은 진짜 제목이 있다.
>    - 한 단 번호(`2.` · `15`): 빈칸 구분이면 번호 뒤에 점이 있어야 하고(`2 Tx in CC2 …` 는 값이다), 탭 구분이면 점이 없어야 한다(`15\tChannel access procedures for LAA` 는 제목, `1.\tThe UE …` 는 번호 목록이다). 앞이나 뒤의 글 있는 문단이 스타일로 제목이 되지 않은 한 단 번호 줄이면 번호 목록의 한 항목이다. 마침표로 끝나면 문장이다. 낱말이 10개(`_ONE_LEVEL_MAX_WORDS`)를 넘으면 번호 목록 항목이나 제안 문장이다.
>
> 한 단 번호의 낱말 상한 10 은 실측으로 정했다. 표본 800 문서에서 스타일로 정한 맨 윗단 제목(`Heading 1` 이거나 개요 수준 0) 2727개 가운데 2683개(98.4%)가 번호를 뺀 10 낱말 이하이고, 10 낱말을 넘는 한 단 번호 줄은 번호 목록 항목이나 제안 문장이었다(R1-2311188 의 19~27 낱말 줄). 이 규칙을 이전 규칙(번호 깊이와 점에 상관없이 빈칸 뒤 글이면 제목, 한 단 번호 뒤 탭은 모두 목록)과 다른 표본 800 문서에서 견주면, 목차 · 참고문헌 · 표지 밖에서 스타일로 제목이 되지 않은 번호 줄 가운데 이전 규칙이 제목으로 받던 한 단 번호 + 빈칸 줄 307개(점 없음 277 · 이웃이 번호 목록 16 · 마침표 5 · 10 낱말 초과 6 · 첫 낱말에 글자 없음 3)와 여러 단 번호 + 빈칸 줄 9개(단위 6 · 규격 번호 2 · 소문자 1)가 빠지고, 이전 규칙이 목록으로 버리던 한 단 번호 + 탭 줄 19개가 제목이 된다.
>
> 목차 스타일(`toc N` · `Contents N`) 문단은 어느 규칙으로도 제목이 되지 않는다(1.3 포함/제외 범위의 목차). 개요 수준을 선언한 스타일에는 `Contact`(연락처 줄) · `Separation`(`< Unchanged sections omitted >`)처럼 절 제목이 아닌 것도 드물게 있어 그대로 제목으로 잡힌다.

### 3.2.1 청크 크기 제한

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 최소 청크 | [P6-V03] 토큰 | 미만 시 이전 청크와 병합 |
| 최대 청크 | [P6-V04] 토큰 | 초과 시 분할 |
| 오버랩 | [P6-V05] 토큰 | 분할 시 문맥 유지용 |

> 비고: 위 값은 PoC 결과에 따라 조정 가능
>

> 설계 기준: 문서 마지막 섹션 등 병합/분할 대상이 없는 경우, ≤1% 범위의 예외를 허용한다. 현행 데이터 무결성 검증기의 토큰 범위 판정은 [Step 3](../step3_validation.md)의 실행 계약을 따르며, 이 설계 예외율과 별도로 해석한다.
>

---

### 3.3 메타데이터 스키마

각 청크에 첨부되는 메타데이터:

| 필드 | 타입 | 설명 | 예시 | 용도 | Phase-1 KG 대응 |
| --- | --- | --- | --- | --- | --- |
| chunkId | String | 청크 고유 ID | "R1-2500033-003" | 조회/업데이트 | - |
| tdocNumber | String | Tdoc 번호 (KG 연결 키) | "R1-2500033" | KG 연결 | Tdoc.tdocNumber |
| meetingId | String | 파싱 디렉토리에 저장된 회의 ID | "RAN1#120" | 필터링 | `Meeting.canonicalMeetingNumber`와 형식이 다를 수 있음(아래 규칙) |
| source | Array | 제출 회사 (복수 가능) | ["Example Systems", "Demo Networks"] | 필터링 | `Company.name` (via submittedBy) |
| type | String | 문서 유형: KG 목록 값을 우선하고 없으면 파서 분류로 보완 | "discussion" | 필터링 | Tdoc.type(아래 규칙) |
| release | String | 타겟 Release | "Rel-19" | 필터링 | `Release.name` (via targetRelease) |
| agendaItem | String | Agenda Item 번호 | "9.4.1" | 필터링 | AgendaItem.agendaNumber (via belongsTo) |
| title | String | TDoc 제목 | "Example Ambient IoT proposal" | 결과 표시 | Tdoc.title |
| sectionTitle | String | 섹션 제목 | "2. Example discussion" | 참조용 | - |
| chunkIndex | Integer | 청크 순서 | 3 | 참조용 | - |

**회의 ID 저장 규칙.** `02_load_qdrant.load_chunks_from_directory`는 파싱 산출 경로 `vectordb/parsed/tdocs/{WG}/{디렉토리}`의 `meeting_dir.name`을 그대로 저장한다. TDoc List가 사용한 회의 표기를 유지하므로 `Meeting.canonicalMeetingNumber`와 형식이 다를 수 있다.

**문서 유형의 우선순위.** `01_enrich_metadata.py`가 `metadata.type`에 저장한 3GPP TDoc 목록의 값('discussion' · 'other' · 'draftCR' · 'LS out' · 'CR' · 'LS in' 등)을 적재한다. 파서가 `chunks.json`의 최상위 `type`에 기록한 값('CR' · 'draftCR' · 'LS_in' · 'LS_out' · 'report' · 'discussion')은 본문 분할 경로의 분류다. CR 양식이 없는 pCR은 이 분류에서 'discussion'이다. KG 문서가 없어 `metadata.type`이 비었을 때만 파서 분류로 보완한다.

> 메타데이터 획득: tdocNumber로 Neo4j에서 조회하여 각 청크에 첨부
>
>
> chunkId 생성 규칙: `{tdocNumber}-{chunkIndex:03d}`
>

---

### 3.4 KG 연결 키

| Vector DB | 연결 키 | Neo4j (KG) |
| --- | --- | --- |
| 청크 메타데이터 | tdocNumber | Tdoc 노드 |

```text
[Vector DB 청크]                    [Neo4j KG]
tdocNumber: "R1-2500033" ──────→ (Tdoc {tdocNumber: "R1-2500033"})
meetingId: "RAN1#120"                        │
source: ["Example Systems"]                  ├── :SUBMITTED_BY → (Company)
type: "discussion"                           ├── :PRESENTED_AT → (Meeting)
release: "Rel-19"                            ├── :TARGET_RELEASE → (Release)
agendaItem: "9.4.1"                          ├── :BELONGS_TO → (AgendaItem)
title: "Example Ambient IoT proposal"        └── :REFERENCED_BY → (Resolution)
```

---

### 3.5 저장 예시

R1-2500050을 바탕으로 만든 청크 구성 예시입니다. 아래 절 제목, 제출 기관, 문서 제목은 설명용입니다.

| chunkIndex | sectionTitle | 내용 (요약) |
| --- | --- | --- |
| 1 | Introduction | WID 배경, AI/ML-based BM 소개 |
| 2 | AI/ML beam management support | 기술 분석 |
| 3 | Performance monitoring example | Proposal 1 |
| 4 | Model inference example | Proposal 2~4 |
| 5 | Data collection example | Proposal 5~6 |
| 6 | Assistance information example | Proposal 7 |
| 7 | RRC parameter example | Proposal 8 |
| 8 | References | 참고문헌 목록 (제외 대상) |

공통 문서 메타데이터에 청크별 `sectionTitle`·`chunkIndex`를 결합한 예시입니다. 위 표의 References 행은 제외 대상을 보여 주며 실제 청크 목록에서는 제외합니다.

```json
{
  "tdocNumber": "R1-2500050",
  "meetingId": "RAN1#120",
  "source": ["Example Systems"],
  "type": "discussion",
  "release": "Rel-19",
  "agendaItem": "9.1.1",
  "title": "Example beam management proposal",
  "sectionTitle": "Model inference example",
  "chunkIndex": 4
}
```

---

### 3.6 렌더링용 저장 구조

Vector DB와 별도로 UI 렌더링을 위한 원본 콘텐츠 저장:

**목적**: 원본 Tdoc 파일을 열지 않고도 Figure, Table, Equation 렌더링

**저장 구조**: 미팅 ID / TDoc 번호 계층으로 청크 JSON, Figure·Table 메타데이터 및 미디어, 수식 목록을 저장한다. 파일별 내용은 아래 표 참조.

**파일별 내용**:

| 파일 | 내용 |
| --- | --- |
| `chunks.json` | 섹션별 청크 텍스트 + 메타데이터 |
| `figures/index.json` | Figure ID, 캡션, 파일 경로 |
| `tables/index.json` | Table ID, 캡션, 파일 경로, 내부 수식 목록 |
| `equations.json` | 문서 내 수식 목록 (OMML · 수식 개체, 위치, 선형 글, OMML 의 LaTeX) |

**Figure index.json 구조 예시**:

아래 Figure·수식 구조 예시의 `<integer>`는 실제 저장 시 정수로 채우는 자리표시자입니다. 필드 설명의 타입을 따릅니다.

```text
{
  "tdocNumber": "R1-2500033",
  "meetingId": "RAN1#120",
  "figures": [
    {
      "figureId": "FIG-R1-2500033-001",
      "figureNumber": "Figure 1",
      "caption": "<caption generated from the local source document>",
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

**Table index.json 예시**:

```json
{
  "tdocNumber": "R1-2500033",
  "tables": [
    {
      "tableId": "TBL-R1-2500033-001",
      "tableNumber": "Table 1",
      "caption": "<caption generated from the local source document>",
      "filePath": "tables/html/table_001.html",
      "equations": ["$P_{tx} = 23 dBm$"],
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

> 비고: figures/index.json과 달리 top-level에 `meetingId`를 포함하지 않는다. 회의 ID는 디렉토리 계층에서 추론한다.
>

**equations.json 구조 예시**:

```text
{
  "tdocNumber": "R1-2500033",
  "meetingId": "RAN1#120",
  "equations": [
    {
      "equationId": "EQ-R1-2500033-001",
      "index": 1,
      "mathml": "<math><m:oMath>...</m:oMath></math>",
      "latex": "$P_{rx} = P_{tx} - PL$",
      "context": "<context generated from the local source document>",
      "paragraph_index": 12,
      "source": "omml",
      "text": "<linear notation from OMML>"
    },
    {
      "equationId": "EQ-R1-2500033-002",
      "index": 2,
      "mathml": "",
      "latex": "",
      "context": "...",
      "paragraph_index": 15,
      "source": "ole",
      "text": "<수식 개체에서 읽은 선형 글>"
    }
  ],
  "enhanced": true,
  "total_count": 2,
  "omml_count": 1,
  "ole_count": 1,
  "with_latex": 1
}

```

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

> 비고: Enhancement 미처리(레거시) 파일은 `enhanced`, `meetingId`, `total_count`, `with_latex` top-level 필드가 부재하며, equation 객체에서 `mathml`, `paragraph_index` 필드가 누락될 수 있다. 구현 시 이들 필드의 부재를 허용하되, 신규 파싱 시에는 반드시 위 스키마를 준수한다.
>

### 3.6.1 그림 캡션 짝 규칙

요약과 합성 배치 기대 표는 [공통 계약](../../../../../../../scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions), 실행 검증은 [캡션 짝 회귀 검사](../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py)를 따른다.

---

### 3.7 검증 결과

| 검증 항목 | 실제 확인 문서 | 상태 |
| --- | --- | --- |
| discussion (짧은) | R1-2500050, R1-2500311 | ✅ |
| discussion (긴) | R1-2500060, R1-2500151, R1-2500101 | ✅ |
| CR | R1-2501501 | ✅ |
| draftCR | R1-2500199 | ✅ |
| LS in | R1-2500005 | ✅ |
| LS out | R1-2500142 | ✅ |
| 메타데이터 필드 | Tdoc List Excel에서 검증 | ✅ |
| KG 연결 키 | Phase-1 Spec과 일치 | ✅ |

### 3.8 설계 결정 노트

### 3.8.1 수식 포함 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 청크 본문의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. TDoc 문서가 있는 최근 두 회의(TSGR1_124b · TSGR1_125)에서 파서가 고르는 ZIP 형식 문서 3,320 개를 쟀다. 1,770 개 문서에 수식이 있다. 지우지 않은 수식 93,776 개(OMML 90,165 · 수식 개체 3,611) 가운데 58,121 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 44,150 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 27,292 개 가운데 21,996 개가 수식에만 나온다(R1-2605158 은 수식 1,571 개, 식별자 423 개 가운데 355 개). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 청크를 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다 |
| **렌더링** | LaTeX 는 렌더링용으로 `equations.json` 에 따로 둔다. 청크 본문의 선형 표기와 별개다 |

### 3.8.2 pptx 제외 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | pptx 파일은 Phase-6 범위에서 제외 |
| **근거** | docx와 파싱 로직 상이, other 유형(§2.3 참조)의 일부만 해당 |
| **trade-off** | Highlights, Report 등 일부 문서 누락 가능 |
| **대안** | 향후 pptx 파서 추가 시 확장 가능 |

### 3.8.3 청크 단위 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | 섹션/하위 섹션 기반 청킹 (고정 토큰 아님) |
| **근거** | Tdoc은 섹션 구조가 명확, 의미 단위 보존 |
| **trade-off** | 청크 크기 불균일 가능 |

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

### 3.8.6 CR-Form 기술 설명 결정

| 항목 | 내용 |
| --- | --- |
| **결정** | CR 양식 표에서 Reason for change · Summary of change · Consequences if not approved 세 칸만 `CR-Form` 절로 Text Proposal 앞에 싣고, 나머지 칸(Title · Category · Release · Work item code 등)은 뺀다 (§2.5.2) |
| **근거** | §1.3 이 세 칸을 포함 대상으로 정했다. 세 칸은 변경 이유와 변경 요지를 자연어로 설명하므로 Text Proposal(규격 글을 옮겨 적은 변경 본문)만으로는 찾기 어려운 변경 이유를 묻는 질문에 답한다. 나머지 칸은 KG 메타데이터와 겹친다 |
| **trade-off** | 400건 표본에서 전체 절 글자가 5.7% 늘어 청크 수가 늘 수 있다 |
| **대안** | 세 칸을 메타데이터 필드로만 두면 의미검색으로 찾을 수 없다 |

## Step-4: 검증

---

### 4.1 검증 목표

| 항목 | 설명 |
| --- | --- |
| 목표 | Step 1에서 정의한 검색 시나리오가 실제로 작동하는지 확인 |
| 방법 | 시나리오별 테스트 케이스 정의 및 성공 기준 설정 |

---

### 4.2 설계 당시 성공 기준 정의

| 지표 | 설명 | 비고 |
| --- | --- | --- |
| Precision@5 | 상위 5개 중 관련 문서 비율 | PoC 기준 |
| CQ 적중률 (설계 당시 Recall@K 표기) | 상위 K개 내 기대 Tdoc 1건 이상 포함된 CQ 비율 | K는 각 설계 테스트 표 또는 입력 CQ의 설정을 따름 |
| 메타데이터 정확성 | 반환된 청크의 메타데이터가 정확한가 | 필수 |

> 설계 당시 CQ 적중률 정의: 각 CQ의 상위 K개 검색 결과에 기대 Tdoc이 1건 이상 있으면 적중으로 세고, 전체 CQ 중 적중 비율을 계산한다. 아래 설계 테스트 표의 Recall@K도 이 정의를 쓴다.
>
> 현행 `04_validate_search.py`의 `recall_at_k`는 질문별 기대 Tdoc 중 찾은 비율이다. 전체 기대 문서를 검색하면 PASS이고, 일부만 찾은 경우는 `topic_search`·`comparison`에서 PASS, 그 밖의 유형에서 PARTIAL이다. 기대 목록이 비어 있고 `expect_empty=true`로 빈 결과를 기대한다고 명시한 경우에만 검색 결과 0건을 PASS로 판정한다. 기대 목록이 비어 있으면서 이 표시가 없거나 `label_review_required`가 있으면 UNVERIFIED_LABELS로 판정을 보류한다. CLI의 종료 상태와 실행 절차는 [Step 3](../step3_validation.md)을 따른다.
>

---

### 4.3 설계 테스트 케이스

이 절과 §4.4~4.5는 설계 시나리오 예시다. Appendix A의 13개 CQ는 당시 실행 데이터셋의 별도 구성으로, 시나리오 번호·분포는 그 데이터셋의 정의를 따른다. 현재 실행할 질문과 기대 정답은 실제 입력 데이터셋에서 확인한다.

### 시나리오 1: 기술 키워드 검색

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 1-1 | "OOK modulation" | R1-2500033 | Recall@10 |
| 1-2 | "AI/ML beam management" | R1-2500050 | Recall@10 |
| 1-3 | "positioning accuracy enhancement" | R1-2500060 | Recall@10 |
| 1-4 | "CSI compression" | R1-2500151 | Recall@10 |
| 1-5 | "LP-WUS receiver" | R1-2500311 | Recall@10 |
| 1-6 | "UE feature MIMO" | R1-2500101 | Recall@10 |

### 시나리오 2: 회사 + 기술 조합 검색

| # | 테스트 질문 | 필터 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| 2-1 | "positioning" | source=Ericsson | R1-2500060 | Recall@5 |
| 2-2 | "MIMO" | source=Huawei | R1-2500101 | Recall@5 |
| 2-3 | "beam management" | source=Futurewei | R1-2500050 | Recall@5 |
| 2-4 | "MIMO" | source=["Huawei", "HiSilicon"] | R1-2500101 | Recall@5 (복수 회사) |

### 시나리오 3: Resolution 근거 검색

> 의존성: KG 연동 완료 후 테스트 가능
>

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 3-1 | Agreement "X" → 참조 Tdoc 본문 | 관련 청크 반환 | 관련성 확인 |
| 3-2 | Conclusion "Y" → 참조 Tdoc 본문 | 관련 청크 반환 | 관련성 확인 |

### 시나리오 4: Spec 조항 기반 검색

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 4-1 | "TS 38.211 변경" | R1-2500199 | Recall@10 |
| 4-2 | "38.214" | R1-2500060, R1-2500101, R1-2500151 중 하나 | Recall@10 |
| 4-3 | "38.212" | R1-2500199 | Recall@10 |

### 시나리오 5: 시맨틱 검색 (유사 의미)

| # | 테스트 질문 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| 5-1 | "빔 관리" (한국어) | R1-2500050 | Recall@10 |
| 5-2 | "전력 절감 수신기" (한국어) | R1-2500311 | Recall@10 |
| 5-3 | "wake up signal" | R1-2500311 | Recall@10 |
| 5-4 | "machine learning positioning" | R1-2500060 | Recall@10 |

---

### 4.4 메타데이터 필터링 테스트

| # | 필터 조건 | 키워드 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- | --- |
| F-1 | meetingId="RAN1#120" | "MIMO" | RAN1#120 문서만 반환 | 100% 필터 정확성 |
| F-2 | type="CR" 또는 "draftCR" | "BWP" | R1-2501501, R1-2500199 | 100% 필터 정확성 |
| F-3 | release="Rel-19" | "beam" | Rel-19 문서만 반환 | 100% 필터 정확성 |
| F-4 | agendaItem="9.1.1" | "AI/ML" | R1-2500050 | 100% 필터 정확성 |

---

### 4.5 엣지 케이스 테스트

| # | 테스트 | 기대 결과 | 성공 기준 |
| --- | --- | --- | --- |
| E-1 | 존재하지 않는 키워드 "xyzabc123" | 빈 결과 또는 매우 낮은 유사도 | 유사도 < 0.3 |
| E-2 | 매우 일반적인 키워드 "the proposal" | 다수 문서 반환 | 노이즈 확인 |
| E-3 | 특수문자 포함 "38.211" | 정상 검색 | R1-2500199 반환 |
| E-4 | 긴 쿼리 (문장) | 정상 검색 | 관련 문서 반환 |

---

### 4.6 검증 프로세스

```text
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
- 예외 상황 검증
│
▼
[6단계] 결과 평가 및 리포트 작성
```

---

### 4.7 검증 리포트 형식

=== Phase-6 Vector DB 검증 결과 ===

[요약]

- 총 테스트 케이스: (§4.3~4.5 목록 참조)
- 통과: X개 (X%)
- 실패: X개 (X%)

[지표별 결과]

| 지표 | 실제 | 상태 |
| --- | --- | --- |
| Precision@5 | ?% | ? |
| CQ 적중률 (설계 당시 Recall@K) | ?% | ? |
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
| 전략/기획팀 | 기술 동향 파악, 경쟁사 분석 | "A사가 제안한 X 기술 내용은?" |
| 기술 검토 담당자 | 특정 기술 제안 원문 확인, 증거 확보 | "X 기술의 구체적 구현 방식은?" |
| 표준화 엔지니어 | 기술 상세 내용 검색, 제안 비교 | "X와 Y 방식의 차이점은?" |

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
>

### 4.8.5 테스트 케이스 구조

각 테스트 케이스는 다음 항목을 포함:

| 항목 | 설명 | 예시 |
| --- | --- | --- |
| ID | 테스트 케이스 고유 ID | VDB-CQ-001 |
| 페르소나 | 질문자 역할 | 표준화 엔지니어 |
| 시나리오 | §1.2 시나리오 매핑 | 시나리오 1: 기술 키워드 검색 |
| 질문 | 자연어 질문 | "AI/ML 기반 beam management 제안 내용을 설명해줘" |
| 검색 쿼리 | Vector 검색 쿼리 | "AI/ML beam management" |
| 필터 | 메타데이터 필터 조건 | {} |
| 기대 Tdoc | 검색 결과에 포함되어야 할 Tdoc | ["R1-2500050"] |
| Ground Truth | 정답 요약 | "Example verified summary of the beam management proposal" |

### 4.8.5.1 CQ 데이터셋 범위

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 총 CQ 개수 | [P6-V09] | PoC 기준 — 실측은 Appendix A |
| 시나리오별 | [P6-V10] | 5개 시나리오 커버 — 실측은 Appendix A |

> 비고: 전체 범위 확장 시 CQ 개수 증가 가능
>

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
| 성공 기준 | Precision@5, 설계 당시 CQ 적중률 정의됨 | ✅ |
| 복수 회사 케이스 | 시나리오 2-4에 포함 | ✅ |
| 시나리오 3 의존성 | KG 연동 후 테스트 명시 | ✅ |
| 메타데이터 필터링 | 별도 섹션 추가됨 | ✅ |
| 엣지 케이스 | 별도 섹션 추가됨 | ✅ |
| 검증 프로세스 | 단계별 정의됨 | ✅ |
| 리포트 형식 | 지표별/시나리오별 결과 포함 | ✅ |
| LLM 답변 검증 | 평가 기준 및 프로세스 정의됨 | ✅ |

---

## Appendix A: 기준 수치

> 이 표에서 설계 기준과 당시 PoC 관측 수치를 관리한다. 설계 기준을 변경할 때는 이 표와 해당 구현·검증을 함께 대조한다. PoC 관측을 갱신할 때는 실행 입력·산출물과 측정 범위를 별도로 기록한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P6-V01 | RAN1#120 Tdoc 수 (Excel 등록) | 1,674 | PoC 대상 회의 TDoc List 전체 행 수 |
| P6-V02 | RAN1#120 파싱 완료 수 | 1,622 | FTP 미등록 17 + 확장자 없음 16 + 비-DOCX 4 + 파싱 오류 14 = 51건 감소 + 분류변경 1건 |
| P6-V03 | 최소 청크 토큰 | 100 | §3.2.1. 미만 시 이전 청크와 병합. PoC 결과에 따라 조정 가능 |
| P6-V04 | 최대 청크 토큰 | 2,000 | §3.2.1. 초과 시 분할. PoC 결과에 따라 조정 가능 |
| P6-V05 | 청크 오버랩 토큰 | 100 | §3.2.1. 분할 시 문맥 유지용. PoC 결과에 따라 조정 가능 |
| P6-V06 | 짧은 문서 기준 | 30 문단 | §3.1. 미만 시 문서 전체를 1청크. PoC 결과에 따라 조정 가능 |
| P6-V07 | 긴 문서 기준 | 300 문단 | §3.1.1. 이상 시 필요에 따라 분할. PoC 결과에 따라 조정 가능 |
| P6-V08 | 초대형 문서 기준 | 500 문단 | §3.1.1. 이상 시 하위 섹션 단위. PoC 결과에 따라 조정 가능 |
| P6-V09 | CQ 데이터셋 총 개수 | 13 | `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json` 실측. PoC 기준 5개 시나리오 커버 |
| P6-V10 | CQ 시나리오별 분포 | {1: 4, 2: 3, 3: 2, 4: 2, 5: 2} | 시나리오 1 (기술 키워드) 4개, 시나리오 2 (회사별) 3개, 시나리오 3 (KG 연동) 2개, 시나리오 4 (비교 분석) 2개, 시나리오 5 (시간순) 2개 |
