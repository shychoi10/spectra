# phase-6: Tdoc Vector DB 구축 (RAN4)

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
| Phase-1 | Tdoc 메타데이터 (P1-Vxx) | Tdoc 원문 검색 불가 |
| Phase-2 | Resolution 내용 | Tdoc 원문 검색 불가 |
| **Phase-6** | **Tdoc 원문** | - |

### 0.2 해결하는 문제

| 현재 가능 | 현재 불가 (본 Phase에서 해결) |
| --- | --- |
| Tdoc 제목으로 검색 | Tdoc 본문 내용으로 검색 |
| Resolution 내용 검색 | Tdoc 원문 상세 내용 검색 |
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
│  Neo4j     │        │  ran4_tdoc_chunks │
└──────────────────┘        └──────────────────┘
```

### 0.4 전제 조건

> 본 Vector DB는 Phase-1~5 Knowledge Graph의 확장이다.
>
> - Phase-1 Tdoc 메타데이터와 연결 (tdocNumber 키, R4-\d{7} 패턴)
> - Phase-2 Resolution과 연결 (참조 Tdoc 검색)
> - KG의 필터링 기능 활용 (회사, 릴리스, 회의 등)
> - KG 데이터 없이도 기본 시맨틱 검색은 동작

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Phase-1 Tdoc 메타데이터 | 필수 | KG 연결, 메타데이터 필터링 |
| Phase-2 Resolution | **시나리오 3 전용 필수** (그 외 선택) | 시나리오 3 (Resolution 근거 검색) |
| Phase-3~5 | 없음 | 직접 의존성 없음 (메타데이터 enrichment는 Phase-1 source/release/agendaItem만 사용) |

**R-J6 시나리오별 의존성 세분화**:

- **기본 시맨틱 검색(시나리오 1, 2)**: Phase-1만 있으면 동작.
- **시나리오 3 (Resolution 근거 검색)**: Phase-2 Resolution 인스턴스가 필수. Phase-2 미적재 상태에서 시나리오 3은 **작동 보장되지 않는다** ("선택" 표기는 전체 파이프라인 기준이며, 해당 시나리오 단독 기준으로는 필수).
- 재현 체크리스트: 시나리오 3을 검증하려면 Phase-2 Neo4j 적재 완료를 먼저 확인할 것.

### 0.6 RAN4 고유 특성

| 특성 | RAN4 | 영향 |
| --- | --- | --- |
| TDoc prefix | R4-\d{7} | 7자리 TDoc 패턴 |
| 미팅 수 | [P6-V01] | - |
| TDoc 수 | [P6-V02] | 대규모 |
| 도메인 | **RF/EMC/Antenna** | RF/EMC/Conformance 기술 용어 |
| 문서 특성 | **밴드 조합 테이블 중심** | 테이블 밀도 높음 |
| Neo4j 포트 | **7690** | RAN4 레지스트리 기본값, 파서는 명시 URI·환경변수의 포트도 대조 |
| Qdrant 컬렉션 | **WG TDoc VDB** | WG prefix 컬렉션명 |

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
| 타겟 사용자 | 표준화 담당자, 특허/IP 담당자 |
| 기존 자산 | Neo4j (Tdoc 메타데이터, Resolution) — Neo4j KG URI |
| 신규 구축 | Qdrant (Tdoc 원문) — WG TDoc VDB |
| 데이터 소스 | Tdoc docx 파일 ([P6-V02]) |

---

### 3. Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step 1 | 목표와 범위 | 검색 대상은 무엇인가? | 검색 시나리오, 포함/제외 범위 |
| Step 2 | 데이터 소스 | 문서 구조가 어떤가? | 문서 구조 분석 |
| Step 3 | 저장 구조 | 어떻게 저장할 건가? | 청크 단위, 메타데이터, KG 연결 키 |
| Step 4 | 검증 | 잘 되는지 어떻게 확인하나? | 테스트 시나리오, 성공 기준 |

---

## Step-1 목표와 범위

---

### 1.1 목표와 범위

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | Tdoc 원문 시맨틱 검색 + 자연어 답변 생성 |
| 타겟 사용자 | 표준화 담당자, 특허/IP 담당자 |
| **대상 범위** | **RAN4#78 ~ #117 + bis 변종 전체 Tdoc ([P6-V01]=68 미팅, 재측정. 직전 58. Phase-1 [P1-V04]와 동일)** |

---

### 1.2 검색 시나리오

### 시나리오 1: 기술 키워드 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "FR2 inter-band CA RF 요구사항 관련 제안" | FR2 CA 관련 내용이 있는 Tdoc 반환 |
| "HPUE power class 2 SAR 분석" | HPUE SAR 관련 상세 내용 포함된 Tdoc 반환 |

### 시나리오 2: 회사 + 기술 조합 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "Qualcomm이 제안한 FR2 요구사항" | Qualcomm 제출 Tdoc 중 FR2 본문 검색 |
| "Ericsson의 밴드 조합 관련 제안" | Ericsson 제출 Tdoc 중 band combination 본문 검색 |

### 시나리오 3: Resolution 근거 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "이 Agreement의 근거가 된 제안 상세 내용은?" | Resolution → 참조 Tdoc → 원문 내용 반환 |

### 시나리오 4: Spec 조항 기반 검색

| 질문 예시 | 기대 결과 |
| --- | --- |
| "38.101-1 관련 CR 제안들" | 해당 Spec 관련 CR/제안 본문 검색 |
| "TS 38.133 RRM 요구사항 변경 관련 제안" | 해당 Spec 관련 CR/제안 본문 검색 |

### 시나리오 5: 시맨틱 검색 (유사 의미)

| 질문 예시 | 기대 결과 |
| --- | --- |
| "RF 요구사항" 검색 | "RF requirements", "UE transmit power" 등 포함 Tdoc 반환 |
| "OTA 테스트" 검색 | "over-the-air", "radiated performance" 등 포함 Tdoc 반환 |

---

### 1.3 포함/제외 범위

### 포함 (In Scope)

| 항목 | 설명 |
| --- | --- |
| Tdoc 본문 텍스트 | 제안 내용, 기술 설명 등 |
| Tdoc 내 표/테이블 텍스트 | 표 안의 텍스트 내용 (밴드 조합 테이블 다수) |
| 표/그림 캡션 | "Table 1: ...", "Figure 1: ..." 등 |
| Tdoc 내 수식 주변 텍스트 | 수식 설명 문맥 |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 문단의 제자리에 넣는다 (§3.6.3) |
| CR-Form 기술 설명 | Reason for change, Summary of change |

### 제외 (Out of Scope)

| 항목 | 이유 |
| --- | --- |
| 그림의 바이너리 내용 | 원본 그림은 렌더링용으로 보관하고 검색 청크에는 캡션을 사용 |
| 지운 수식 (변경 표시 `w:del` 안) | 최종본에 없는 글 |
| 헤더/푸터/목차 | 검색 노이즈 |
| 참고문헌 목록 (기고 자신의 목록) | 검색 노이즈. 다만 Spec 2절(References)을 고치는 제안 본문은 싣는다: 변경 삽입(`w:ins` · `w:moveTo`)만으로 된 줄과 그 영역 제목 줄, Spec 2절 머리 문장(`constitute provisions of the present document`)이 든 영역 전체 |
| 표지 | 메타데이터는 KG에 있음 |
| pptx 파일 | docx와 형식이 다름 |
| CR-Form 메타정보 | KG 영역 |

---

### 1.4 KG 연동 패턴

| 패턴 | 설명 | 예시 |
| --- | --- | --- |
| Vector → KG | 시맨틱 검색 후 메타데이터 조회 | "FR2 검색" → Tdoc 반환 → 회사/상태 조회 |
| KG → Vector | 메타데이터 필터 후 시맨틱 검색 | "Qualcomm Tdoc 중 FR2 검색" |
| KG → Vector → KG | Resolution→Tdoc→원문 | Agreement → 참조 Tdoc → 본문 |

---

## Step-2: 데이터 소스

---

### 2.1 대상 문서

| 항목 | 내용 |
| --- | --- |
| 대상 회의 | RAN4#78 ~ #117 + bis 변종 ([P6-V01]=68 미팅, 재측정. 직전 58) |
| 총 TDoc 수 | [P6-V02] (DOCX 파일) |
| 문서 형식 | docx |
| 미팅 prefix | TSGR4_ |
| TDoc prefix | R4- (7자리) |

---

### 2.2 Tdoc 문서 구조

| 섹션 | 설명 | 검색 대상 |
| --- | --- | --- |
| 표지 | TDoc 번호, 회의, Source 등 | ❌ (KG) |
| 목차 | 섹션 목록 | ❌ |
| Introduction | 배경, WID 인용 | ✅ |
| Discussion/Analysis | 기술 분석, 시뮬레이션 | ✅ |
| Proposal | 제안 요약 | ✅ |
| Conclusion | 결론 | ✅ |
| References | 참고문헌 | ❌ |

---

### 2.3 RAN4 문서 유형별 특성

| Type | 특성 | 비고 |
| --- | --- | --- |
| discussion | RF 분석, 밴드 조합, 시뮬레이션 | 테이블 밀도 높음 |
| LS in/out | 타 WG 협조 요청 | 짧음 |
| CR/draftCR | 규격 변경 제안 | CR-Form + Text Proposal |
| report | Final Minutes Report | 초대형 |

---

### 2.4 특수 요소 처리

| 요소 | Vector DB용 | 렌더링용 | 실측 수량 |
| --- | --- | --- | --- |
| 표 (Table) | 텍스트 추출 + 캡션 | 원본 HTML | - |
| 그림 (Figure) | 캡션만 | 원본 이미지 | [P6-V05] |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 제자리에 포함 (지운 수식 제외) | LaTeX (`equations.json`) | [P6-V06] |
| CR-Form | 기술 설명만 | - | - |

<a id="cr-form-extraction"></a>
### 2.4.1 CR-Form 구조

처음 세 최상위 표에서 `CR-Form`·`CHANGE REQUEST` 표시가 있는 표를 찾고, 이어지는 양식 행 이름표로 양식 범위를 정한다. 표 세 개를 고정으로 제외하지 않는다.

| 영역 | 처리 |
| --- | --- |
| 양식의 기술 설명 칸 | Reason/Summary 등 이름 칸으로 식별하여 `CR-Form` 절로 추출 |
| 양식의 메타데이터 전용 칸과 양식 사이 문단 | 제외 |
| 양식 뒤 본문과 표 | 문서 순서대로 `Text Proposal`로 추출 |
| 양식 앞 토론 본문과 표 | 표지·참고문헌을 제외한 본문을 절별로 추출 |

양식 뒤 본문이 통째로 비면 본문까지 한 표에 담은 초안일 수 있으므로 양식 표의 글을 `Text Proposal`로 보존한다. 이 경우 별도 `CR-Form` 절을 중복 생성하지 않는다.

---

## Step-3: 저장 구조

---

### 3.1 청크 단위

| 문서 유형 | 청크 단위 | 설명 |
| --- | --- | --- |
| discussion (짧은) | 문서 전체 | 1청크 |
| discussion (일반/긴) | 섹션 단위 | Heading 기반 |
| discussion (초대형) | 하위 섹션 | 2.1, 2.2 등 |
| CR / draftCR | 기술 설명 + Text Proposal | CR-Form의 기술 설명 칸을 추출하고 메타데이터 전용 칸 제외 |
| LS | 문서 전체 | 짧은 문서 |

> **E-7 Known Limitation (CR 이중 적재 — Phase-6 TDoc 컬렉션 vs Phase-8 CR 컬렉션)**:
> - **현상**: 동일 CR TDoc이 (1) Phase-6 TDoc 컬렉션에 "Text Proposal 본문" 청크(chunkId=`{tdocNumber}-{idx:03d}`)로, (2) Phase-8 CR 컬렉션에 4-Strategy(A/B/C/D) 청크(chunkId=`{tdocNumber}-header-{crNumber}` / `{tdocNumber}-body-{idx:03d}`)로 **양쪽 모두 적재**된다. 컬렉션명 — Phase-6 Appendix A / Phase-8 Appendix A.
> - **설계 의도**: 두 컬렉션은 서로 다른 질의 시나리오를 겨냥한다. Phase-6은 회의·Agenda 맥락 기반 "TDoc 레벨 검색"(discussion/LS와 동일 공간), Phase-8은 "CR 메타+본문 구조화 검색"(다중 Strategy, sectionId/crCategory 메타 활용). 동일 CR이 두 공간에 존재하는 것은 **의도된 duplication**이며 검색 계층의 책임 분리(Single Responsibility)를 위한 조치.
> - **검색 측 정책**: 상위 오케스트레이션은 CR 질의 시 **Phase-8 우선**, discussion/LS 질의 시 **Phase-6 우선**. 두 결과를 통합할 경우 `tdocNumber` dedup 후 Phase-8 스키마 메타를 기준으로 재랭킹.
> - **운영 주의**: Phase-10/11 재실행 시 두 컬렉션을 **동기 갱신**해야 함(한쪽만 갱신 시 stale mismatch). Phase-11 spec §0.4 / §5.5 참조.
> - **관련 참조**: Phase-8 spec §3.2 (4-Strategy), 본 문서 §3.1.1 (청크 크기 제한 — 두 컬렉션 공통).

> 섹션 제목 판정 — 위에서부터 차례로 보고 먼저 맞는 규칙을 쓴다.
> 1. 문단 스타일 이름이 `Heading N` 이면 수준 N 이다. 현지화된 Word 는 styleId 가 `30` · `Titre3` 처럼 바뀌므로 styleId 가 아니라 스타일 이름으로 본다.
> 2. 스타일이 개요 수준(`w:outlineLvl` 0~8)을 선언하면 제목이고 수준은 값+1 이다. 선언이 없으면 `w:basedOn` 으로 이어진 부모 스타일의 값을 따른다. 문단에 직접 준 서식은 보지 않는다. `RAN4 H1` · `3GPP H2` · `H3_Proposal` · `标题一` 같은 사용자 정의 · 현지화 제목 스타일이 여기서 잡힌다. 문서 제목 스타일 `Title` · `Subtitle` 은 표지 자리라 뺀다.
> 3. 스타일로 판정되지 않으면 번호 패턴을 본다. 번호 뒤 공백 다음 바로 글이 오거나(`2.1 Discussion`, 번호 깊이 제한 없음), 여러 단 번호 뒤 탭 하나 다음 바로 글이 오면(`5.2.2\tGeneral`) 제목이고 수준은 번호 단 수다. 한 단 번호 뒤 탭(`1.\tThe UE …`)과 공백 뒤 탭(`2. \tThe …`)은 번호 목록, 탭 둘(`30.04.2024\t\t…`)은 변경 이력 줄, 3GPP 목록 스타일 `B1`~`B5` 문단과 쪽번호로 끝나는 목차 줄은 제목으로 보지 않는다.
>
> 목차 스타일(`toc N` · `Contents N`) 문단은 어느 규칙으로도 제목이 되지 않는다(1.3 포함/제외 범위의 목차). 개요 수준을 선언한 스타일에는 `Contact`(연락처 줄) · `Separation`(`< Unchanged sections omitted >`)처럼 절 제목이 아닌 것도 드물게 있어 그대로 제목으로 잡힌다.

### 3.1.1 청크 크기 제한

| 항목 | 값 |
| --- | --- |
| 최소 청크 | 파서 [ChunkEngine.MIN_TOKENS](../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py) 선언 |
| 최대 청크 | 2,000 토큰 |
| 오버랩 | 100 토큰 |

---

### 3.2 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 | KG 대응 |
| --- | --- | --- | --- | --- |
| chunkId | String | 청크 ID | R4-2104508-003 | - |
| tdocNumber | String | TDoc 번호 | R4-2104508 | Tdoc.tdocNumber |
| meetingId | String | 회의 ID | RAN4#100-e | Meeting |
| source | Array | 제출 회사 | ["Qualcomm"] | Company |
| type | String | 문서 유형 | draftCR | Tdoc.type |
| release | String | Release | Rel-18 | Release |
| agendaItem | String | Agenda | 6.1.1 | AgendaItem |
| title | String | 제목 | FR2 inter-band CA | Tdoc.title |
| sectionTitle | String | 섹션명 | 2. Discussion | - |
| chunkIndex | Integer | 순서 | 3 | - |
| content | String | 본문 | (텍스트) | - |
| tokenCount | Integer | 토큰 수 | 450 | - |

> chunkId: `{tdocNumber}-{chunkIndex:03d}`
> 메타데이터: Neo4j(Neo4j KG URI)에서 tdocNumber로 조회
> 파서의 `MetadataResolver`는 명시 URI, `NEO4J_URI`, `NEO4J_BOLT`, WG 레지스트리 순서로 주소를 선택한다. 별도 설정이 없으면 RAN4 등록 주소를 사용하며, 선택 주소의 포트가 RAN4 등록 포트와 다르면 연결 전에 거절한다.

---

### 3.3 KG 연결 키

```
[Qdrant 청크]                       [Neo4j KG]
tdocNumber: "R4-2104508" ──────→ (Tdoc {tdocNumber: "R4-2104508"})
```

---

### 3.4 렌더링용 저장 구조

```
{TDoc 파싱 출력 루트}/{meeting_id}/{tdoc_number}/
├── chunks.json
├── figures/ (index.json + media/)
├── tables/ (index.json + html/)
└── equations.json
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
      "caption": "Figure 1: <캡션>",
      "filePath": "media/image1.emf"
    }
  ],
  "image_count": <integer>,
  "caption_count": <integer>,
  "matched_count": <integer>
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
| 벡터 차원 | 중앙 `embedding_registry` 선언: 현행 1024 |
| 거리 함수 | Cosine |

---

### 3.6 설계 결정

### 3.6.1 Neo4j 포트 (RAN4 고유, 교훈 26)

| 항목 | 내용 |
| --- | --- |
| **결정** | 파서는 RAN4 레지스트리 주소를 기본값으로 사용하고, 명시 URI나 환경변수로 지정한 주소도 등록 포트와 대조한다. 메타데이터 보완 CLI는 `--wg RAN4`의 레지스트리 주소를 사용한다. |
| **근거** | RAN4 인스턴스의 등록 Bolt 포트는 7690이며, 다른 WG 주소가 남은 환경에서 잘못된 KG에 연결하는 것을 방지한다. |

### 3.6.2 컬렉션명 (교훈 27)

| 항목 | 내용 |
| --- | --- |
| **결정** | WG TDoc VDB (WG prefix) |
| **근거** | Qdrant 단일 인스턴스 + WG prefix 전략 |

### 3.6.3 수식 포함 · pptx 제외

| 항목 | 내용 |
| --- | --- |
| 수식 | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 청크 본문의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다. LaTeX 는 렌더링용으로 `equations.json` 에 따로 둔다 |
| 수식 포함 근거 | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 최근 두 회의(TSGR4_118bis · TSGR4_119)에서 파서가 고르는 ZIP 형식 문서 3,985 개를 쟀다. 847 개 문서에 수식이 있다. 지우지 않은 수식 11,570 개(OMML 9,946 · 수식 개체 1,624) 가운데 8,524 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 7,011 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 5,506 개 가운데 4,313 개가 수식에만 나온다(R4-2605323 은 수식 423 개, 식별자 106 개 가운데 93 개) |
| 측정 방식 | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다 |
| pptx | 범위 제외 |

### 3.6.4 청크 단위

| 항목 | 내용 |
| --- | --- |
| **결정** | 섹션/하위 섹션 기반 |
| **근거** | 의미 단위 보존 |

---

## Step-4: 검증

---

### 4.1 성공 기준

| 지표 | 설명 |
| --- | --- |
| Recall@10 | 상위 10개 내 기대 TDoc 포함 |
| 메타데이터 정확성 | 100% |
| KG 연결 무결성 | tdocNumber 매칭 |

---

### 4.2 CQ (Neo4j KG 기반 독립 설계)

| # | 시나리오 | 검색 쿼리 | expected | selection_method |
| --- | --- | --- | --- | --- |
| 001 | 기술키워드 | FR2 inter-band CA testing | R4-2104508 외 4건 | Neo4j: title CONTAINS 'FR2' |
| 002 | 기술키워드 | RedCap UE HD-FDD switching | R4-2104450 외 4건 | Neo4j: title CONTAINS 'RedCap' |
| 003 | 기술키워드 | HPUE sidelink FDD SAR | R4-2104531 외 4건 | Neo4j: title CONTAINS 'HPUE' |
| 004 | 회사별 | Qualcomm FR2 | R4-2002873 외 4건 | Neo4j: SUBMITTED_BY Qualcomm |
| 005 | KG연동 | NTN UL synchronization RRM | R4-2104462 외 4건 | Neo4j: title CONTAINS 'NTN' |
| 006 | 비교분석 | V2X sidelink demodulation | R4-2104573 외 4건 | Neo4j: title CONTAINS 'V2X' |

**순환검증 방지**: expected는 Neo4j 독립 선정. 검색 결과 복사 금지 (교훈 29).

---

### 4.3 메타데이터 필터 검증

| 테스트 | 필터 | 기대 |
| --- | --- | --- |
| F-1 | meetingId=RAN4#100-e | 100% |
| F-2 | type=CR | 해당만 반환 |
| F-3 | release=Rel-18 | 해당만 반환 |
| F-4 | source=["Qualcomm"] | 해당만 반환 |

---

### 4.4 검증 레벨

| Level | 이름 | 내용 |
| --- | --- | --- |
| 1 | Integrity | 청크 수, 메타데이터 완전성 |
| 2 | Search | CQ 6개 Recall@10 |
| 3 | Filter | 메타데이터 필터링 100% |
| 4 | KG | Neo4j ↔ Qdrant 일관성 |

---

### 4.5 실측 검증 결과

| Level | 결과 | 비고 |
| --- | --- | --- |
| 1 Integrity | [P6-V08] | chunkId 유일 (총 청크 [P6-V03]) |
| 2 Search CQ | [P6-V10] | 독립 설계 기준 |
| 3 Filter | [P6-V09] | |
| 4 KG 매칭 | [P6-V07] | Neo4j ↔ Qdrant tdocNumber 일치 |

---

## Step-2 데이터 소스 상세

---

### 2.1 RAN4 미팅 목록 ([P6-V01])

| 미팅 그룹 | 비고 |
| --- | --- |
| RAN4#80~94 | 초기 NR (Rel-15~16) |
| RAN4#95-e ~ #100-e | E-meeting 시기 |
| RAN4#101-e ~ #110bis | NR 본격 (Rel-17) |
| RAN4#111 ~ #116bis | NR 확장 (Rel-18~19) |

Meeting prefix: `TSGR4_`, ID 형식: `RAN4#{num}[bis][-e]`

### 2.2 TDoc 파일 구조

```
{미팅 변환 데이터 루트}/TSGR4_{num}/
└── Docs/
    └── R4-{7digit}/
        ├── R4-{7digit}.docx        # 본 문서
        └── R4-{7digit}_*.docx      # 부속 (Annex 등)
```

### 2.3 TDoc 유형별 분포 (RAN4)

| Type | 특성 |
| --- | --- |
| discussion | 기술 분석, 시뮬레이션, 밴드 조합 |
| LS in/out | 타 WG 협조 (RF 영향 통보) |
| CR/draftCR | TS 변경 제안 |
| report | Final Minutes Report |
| other | |

### 2.4 문서 길이 분포 (실측, [P6-V02] TDoc 기준)

| 유형 | 기준 | 비고 |
| --- | --- | --- |
| 짧은 문서 | < 30 문단 | LS, 짧은 discussion |
| 일반 문서 | 30~200 문단 | 일반 discussion |
| 긴 문서 | 200~500 문단 | 종합 분석, 시뮬레이션 |
| 초대형 문서 | 500+ 문단 | Final Report, 대규모 분석 |

### 2.5 RAN4 TDoc 고유 특성

| 특성 | 설명 |
| --- | --- |
| 밴드 조합 테이블 | 대다수 TDoc이 밴드 조합 분석 테이블 포함 |
| 시뮬레이션 결과 | RF 시뮬레이션 그래프/CDF 다수 |
| OTA 측정 결과 | 측정 데이터 테이블 |
| LS 비중 | 타 WG 협조 LS 다수 |
| Final Minutes Report | 회의별 존재 |

### 2.6 특수 요소 처리 상세

### 2.6.1 테이블 처리

| 유형 | 처리 |
| --- | --- |
| RF 요구사항 테이블 | 셀별 텍스트 추출 + 캡션 |
| 밴드 조합 테이블 | 헤더 보존 + 셀 텍스트 |
| Agreement/Proposal 박스 | 1x1 테이블 → 텍스트 추출 (검색 중요도 높음) |
| HTML 테이블 | 태그 제거 후 텍스트 |

### 2.6.2 그림 처리

| 유형 | Vector | 렌더링 |
| --- | --- | --- |
| RF 시뮬레이션 그래프 | 캡션만 | 원본 이미지 |
| CDF/막대 그래프 | 캡션만 | 원본 이미지 |
| 측정 셋업 다이어그램 | 캡션만 | 원본 이미지 |

### 2.6.3 수식 처리

| 유형 | Vector | 렌더링 |
| --- | --- | --- |
| 전력 계산 수식 | 선형 표기 글로 제자리에 포함 | LaTeX |
| EVM 수식 | 선형 표기 글로 제자리에 포함 | LaTeX |
| 채널 모델 수식 | 선형 표기 글로 제자리에 포함 | LaTeX |

### 2.6.4 CR-Form 구조

[양식 탐지·기술 설명 추출 규칙](#cr-form-extraction)을 적용한다.

---

## Step-3 저장 구조 상세

---

### 3.1 청크 단위 (문서 유형별)

| 문서 유형 | 청크 단위 | 설명 |
| --- | --- | --- |
| discussion (짧은) | 문서 전체 | 1청크, 섹션 구조 없음 |
| discussion (일반/긴) | 섹션 단위 | Introduction, Discussion, Proposal |
| discussion (초대형) | 하위 섹션 단위 | 2.1, 2.2 등 |
| CR / draftCR | header + body | Phase-8과 별개로 Phase-6에서도 처리 |
| LS in / LS out | 문서 전체 | 짧은 문서 |
| report | 섹션 단위 또는 제외 | 초대형 문서 |

### 3.2 청크 크기 제한

| 항목 | 값 | 비고 |
| --- | --- | --- |
| 최소 청크 | 재청킹 [MIN_TOKENS](../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/07_rechunk_all.py) 선언 | 미만 시 병합 |
| 최대 청크 | 2,000 토큰 | 초과 시 분할 |
| 오버랩 | 100 토큰 | 분할 시 문맥 |
| HARD_MAX (절대 상한) | [P6-V11] 토큰 | 단일 paragraph 초과 시 행/문자 단위 강제 split. 정규 hook 통합 |
| EMBEDDING_MODEL | [P6-V12] | 모델 한계 8,192 토큰 |

### 3.3 메타데이터 매핑 상세

| Vector DB 필드 | Phase-1 KG 대응 | 비고 |
| --- | --- | --- |
| tdocNumber | Tdoc.tdocNumber | 직접 키 |
| meetingId | 파싱 산출 디렉토리 이름(`vectordb/parsed/tdocs/{WG}/{디렉토리}` — `02_load_qdrant.load_chunks_from_directory` 가 `meeting_dir.name` 을 그대로 적는다). 정본형이 아니라 TDoc List 가 적은 형태라 `Meeting.canonicalMeetingNumber` 와 늘 같지는 않다 | 1:1 아님 — 개최 형식 표시가 붙은 회의는 정본형과 다른 이름으로 저장된다 |
| source | Company.name (via :SUBMITTED_BY) | 다대다 (복수 회사) |
| type | Tdoc.type | 직접 — 3GPP TDoc 목록의 Type 값('discussion' · 'CR' · 'other' · 'draftCR' · 'pCR' · 'LS out' 등). `01_enrich_metadata.py` 가 chunks.json 의 `metadata.type` 에 적은 값을 `02_load_qdrant.load_chunks_from_directory` 가 싣는다. 파서가 chunks.json 머리에 적는 `type` 은 본문 분할 방식을 지정한 값('CR' · 'draftCR' · 'LS_in' · 'LS_out' · 'report' · 'discussion' — CR 양식이 없는 pCR 은 'discussion')이라 유형 필터에 쓰지 않고, KG 에 문서가 없어 `metadata.type` 이 빈 때만 대신 싣는다 |
| release | Release.name (via :TARGET_RELEASE) | 1:1 |
| agendaItem | AgendaItem.agendaNumber (via :BELONGS_TO) | 1:1 |
| title | Tdoc.title | 직접 |

### 3.4 KG 연결 상세

```
[Vector DB 청크]                    [Neo4j Phase-1 KG]
tdocNumber: "R4-2104508" ──────→ (Tdoc {tdocNumber: "R4-2104508"})
                                          │
                                          ├── :SUBMITTED_BY → (Company {name: "Qualcomm"})
                                          ├── :PRESENTED_AT → (Meeting {canonicalMeetingNumber: "RAN4#100-e"})
                                          ├── :TARGET_RELEASE → (Release {name: "Rel-18"})
                                          ├── :BELONGS_TO → (AgendaItem {agendaNumber: "6.1.1"})
                                          └── :REFERENCED_BY → (Resolution)
```

### 3.5 렌더링용 저장 구조 상세

```
{TDoc 파싱 출력 루트}/{meetingId}/{tdocNumber}/
├── chunks.json           # 청크 + 메타데이터
├── figures/
│   ├── index.json        # Figure 메타데이터 목록 ([P6-V05] 참조)
│   └── media/            # 원본 이미지 (png, emf 등)
├── tables/
│   ├── index.json        # Table 메타데이터
│   └── html/             # HTML 변환된 테이블
└── equations.json        # 수식 목록: OMML · 수식 개체, OMML 은 LaTeX 포함 ([P6-V06] 참조)
```

---

## Step-4 검증 상세

---

### 4.1 검증 레벨 상세

| Level | 이름 | 검증 내용 | 의존성 |
| --- | --- | --- | --- |
| 1 | Integrity | chunkId 유일성, 토큰 범위, 메타데이터 완전성 | 없음 |
| 2 | Search | CQ 6개 Recall@10 | OpenRouter API — **이관 전 원격 공간 측정** |
| 3 | Filter | 메타데이터 필터링 100% 정확 | Qdrant 인덱스 |
| 4 | KG | Neo4j ↔ Qdrant 일관성 (sample 100건) | Phase-1 KG |

### 4.2 Level 1: Integrity 상세

| 항목 | 기준 |
| --- | --- |
| chunkId 유일성 | 100% |
| 정상 토큰 범위 (100~2000) | ≥90% |
| Undersized (<100) | <10% |
| Oversized (>2000) | <5% |
| Empty (0) | <1% |

> 총 청크 수는 [P6-V03] 참조. 실측 종합 결과: [P6-V08]

### 4.3 Level 3: Filter 상세

| 카테고리 | 설명 |
| --- | --- |
| 단일 필터 | meetingId / type / release / source 등 단일 조건 |
| 복합 필터 | 2개 이상 조건 조합 |

> 실측 종합 결과: [P6-V09]

### 4.4 Level 4: KG Consistency 결과

Neo4j 샘플 → Qdrant 매칭률 80% 이상을 기준으로 한다. 실측 매칭 수: [P6-V07] 참조.

### 4.5 Level 2: CQ 결과

실측 종합 결과: [P6-V10] (시나리오 1~5 카테고리)

> 사용자가 CQ 데이터셋을 v2.0으로 보강. expected_tdocs는 Neo4j KG 기반 독립 선정.

---

## Appendix A: 기준 수치

| ID | 항목 | 실측치 | 비고 |
| --- | --- | --- | --- |
| P6-V01 | 미팅 수 | 68 | 재측정 (incremental update). Phase-1 [P1-V04]와 동일 |
| P6-V02 | 파싱 TDoc | 144,015 | |
| P6-V03 | 총 청크 | 503,394 | |
| P6-V04 | Qdrant 포인트 | 643,758 | 재측정 (Phase-11 incremental update +658) |
| P6-V05 | Figure | 259,654 | |
| P6-V06 | Equation | 505,792 | LaTeX 99.8% |
| P6-V07 | Neo4j 매칭 | 126,612 | 87.9% |
| P6-V08 | Level 1 | ✅ PASS | |
| P6-V09 | Level 3 | ✅ 25/25 PASS | |
| P6-V10 | Level 2 CQ | 5/6 PASS + 1/6 PARTIAL | v4.0 실측 (`logs/tsg/RAN/formal/RAN4/phase-6/cq_search_results.json`을 기준으로 확인). VDB-CQ-004 PARTIAL. |
| P6-V11 | HARD_MAX (절대 상한) | 6,500 토큰 | 신설 정규 프로세스 hardening. `parse_tdoc_lib.py` chunks 저장 직전 `enforce_hard_max(chunks)` 호출. 단일 paragraph 한도 초과 시 강제 split. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P6-V12 | EMBEDDING_MODEL | 중앙 registry의 로컬 `BAAI/bge-m3` | 토큰 예산은 해당 인코더 선언을 따른다. 원격 공간 평가는 해당 이관 전 기록으로 보존한다. |
