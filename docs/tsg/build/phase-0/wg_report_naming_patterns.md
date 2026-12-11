# WG별 회의 폴더와 보고서 이름

> RAN1~5의 회의 폴더 표기, TDoc 번호, 보고서 판본과 원문 대조 방법을 설명한다.
> FTP 경로와 접두사는 `axis.WG_REGISTRY`, 수집 범위는 공통 정책을 따른다.
> 아래 건수와 사례는 기존 조사 기록이며, 현재 PC의 상태는 사전 스캔과 원본 목록으로 확인한다.

---

## 1. FTP 경로와 회의 폴더 접두사

FTP 경로와 접두사의 정본은 `axis.WG_REGISTRY`다.
FTP 디렉토리(`ftp_dir`)와 회의 폴더 접두사(`meeting_folder_prefixes`)는 레지스트리가 WG마다
선언하고, URL 조립은 `axis.ftp_url()`이 한다.
WG별 표기 변형도 레지스트리에 정의한다. RAN5의 이중 언더스코어는 `("TSGR5_", "TSGR5__")`
두 접두사로 등록돼 있다. `axis.strip_meeting_prefix()`는 긴 접두사부터 대조해 폴더명에서 제거한다.

### 관측한 명명 패턴

- **회의 번호 뒤 표기의 대소문자가 WG마다 다르다** — RAN2 `93bis` · RAN4 `78Bis`
- **전자회의 표기도 갈린다** — RAN1 `-e` · RAN4 `_e` 또는 `-e`
- **폴더명의 추가 표기** — 저장된 RAN5 폴더명에는 도시명이 붙는다(`TSGR5__110_Gothenburg`)
- **번호 하나에 폴더가 여럿 존재한다** — 번호만으로는 회의가 갈리지 않는다(예: RAN4 번호 94 에 `TSGR4_94` · `TSGR4_94_e` · `TSGR4_94_eBis` 세 폴더)

> 전자회의·추가 표기 등의 분포는 사전 스캔 결과인
> `logs/tsg/{TSG}/{track}/{WG}/phase-0/prescan_corpus_shape.json` 이고, 이 파일을 생성하는 스크립트는
> `scripts/common/validation/prescan_corpus_shape.py` 다.

---

## 2. TDoc 번호 체계

접두사는 `axis.tdoc_prefix()`, 번호 형식은 `axis.tdoc_pattern()`을 기준으로 한다.

### 관측한 명명 패턴

- 저장된 RAN1 파일에는 6자리 7,525개와 7자리 118,568개가 함께 관측됐다. `tdoc_pattern`의 `\d+`는 이런 자릿수 변형을 수용한다.
- 자릿수 분포는 회의 `Docs/` 파일 이름에서 접두 뒤 숫자열의 길이를 세어 재측정한다. 결과 필드는 사전 스캔의 `meeting_layout.tdoc_number_digit_widths`다.
- TDoc 식별정보는 회의 `Docs/` 원문과 목록 워크북의 TDoc 열을 대조해 확인한다.

---

## 3. Report (회의 보고서) — 판본 어휘와 확인 절차

### 공통 원칙

아래 패턴은 보고서 후보를 찾고 이전 문서와 연결하는 데 쓴다. WG·시기마다 이름이 다르므로
최종 확정 여부는 해당 회의의 결정과 원문 판본을 대조해 판단한다. 파일명의 `Final`·`Draft`,
ZIP 개수와 다음 회의 재제출 여부도 함께 확인한다.

### RAN1 — `Final` 키워드 명시

| 항목 | 내용 |
|------|------|
| **후보 패턴** | 파일명에 `Final_Minutes_report` 포함 |
| **Draft·부재 표지** | `Draft_Minutes_report` 또는 Report 폴더 비어있음 |
| **예시** | `Final_Minutes_report_RAN1#123_v100.zip` |
| **비고** | COVID 전자회의 시 `-e` 접미사. 일부 회의는 `Archive` 폴더만 존재 |

### RAN2 — 다음 회의 TDoc으로 제출

| 항목 | 내용 |
|------|------|
| **후보 패턴** | Report 폴더에 `R2-NNNNNNN.zip` (TDoc ZIP)이 있고 `Skeleton` 파일만 있지 않음 |
| **Draft·부재 표지** | `Skeleton_v*.docx`만 있음 |
| **원리** | 이전 회의 Report를 다음 회의의 TDoc으로 등록하여 제출 (ZIP 안에 Report.docx + PartList + TDocList 포함) |
| **예시** | `R2-2506702.zip` (#131) — ZIP 내부: `R2-2506702.docx` (제목: "Report of 3GPP TSG RAN WG2 meeting #131") |
| **원문 확인** | ZIP 내 docx의 제목·버전과 해당 회의의 결정 기록 대조 |

### RAN3 — 시기별 패턴 변화

| 항목 | 내용 |
|------|------|
| **후보 패턴 (초기 #91~#99)** | `R3-NNNNNN.zip` (TDoc ZIP) — RAN2와 동일 패턴 |
| **후보 패턴 (최근 #127~)** | `draft_` 접두사가 **아닌** Meeting Report ZIP |
| **Draft·부재 표지** | `draft_MeetingReport_*` 또는 `draft_RAN3*Meeting_Report*` |
| **비고** | 대부분 `draft_` 접두사 포함. `draft_` 표지를 원문 판본 대조에 사용 |

### RAN4 — 시기별 복합 패턴

| 항목 | 내용 |
|------|------|
| **후보 패턴 (초기 #78~#96)** | `R4-NNNNNNN.zip` (TDoc ZIP) — RAN2 패턴 |
| **후보 패턴 (COVID #97~#99)** | `MeetingReport__날짜.zip/.docx` (`Draft` 미포함) |
| **Draft·부재 표지** | `DraftMeetingReport__*`, `Draft_RAN4*`, `Skeleton*` |
| **비고** | `Reports/` 하위 폴더에 별도 보고서 존재 가능. `Archive/` 폴더도 존재 |

### RAN5 — `draft_`와 다음 회의 TDoc 재제출

| 항목 | 내용 |
|------|------|
| **후보 패턴** | `draft_R5-NNNNNN_*meeting_report*.docx/.zip` 존재 |
| **Draft·부재 표지** | Report 폴더에 meeting_report 파일 자체가 없음 |
| **원리** | 저장된 실측 36회의 전부가 `meeting_report` 파일을 갖고 그중 34개가 `draft_`로 시작한다 |
| **재집계 방법** | `Report/**`의 파일 이름을 소문자로 바꾸어 `meeting_report`가 있는 회의를 고르고, `draft_`로 시작하는 보고서의 비율을 구한다. 이전의 34회 중 33회와 위 36회 중 34회는 수집 시점이 다른 집계다. |
| **문서 연결** | `draft_` Report는 **다음 회의에 TDoc으로 재제출**됨 (RAN2와 동일 패턴). `exR5-{원본번호}` 접두사로 이전 TDoc과 연결 |
| **재제출 예시** | #108 `draft_R5-255106` → #109 Docs에 `R5-255505_exR5-255106_meeting_report` 등장 |
| **보조 자료** | `TdocList_master_local_R5#{N}_*.xlsx`의 TDoc 목록 |
| **예시** | `draft_R5-255106_RAN5#108_meeting_report_3009.docx` |

---

## 4. 회의 범위와 수집 정책

회의 계수와 번호 범위는 원문 디렉터리와 공식 목록을 대조해 구한다.
`data/corpus/tsg/{TSG}/{track}/meetings/{WG}/source`의 하위 디렉토리를 회의 후보로 열거하고 공식 목록과 대조한다.
`axis.strip_meeting_prefix()`로 접두사를 제거한 결과에는 번호뿐 아니라 전자회의·도시 표기도
남을 수 있다. 정규화 규칙은 [회의 식별자 안내](../standards/meeting_id_normalization.md)를 따른다.
사전 스캔 결과 `logs/tsg/{TSG}/{track}/{WG}/phase-0/prescan_corpus_shape.json`에는 폴더 표기도 기록된다.

> 과거 대조에서는 표와 원문 범위가 달랐다(RAN1 끝 #123 ↔ #127, RAN5 #109 ↔ #111). 현재 범위는 위 경로와 사전 스캔 결과로 확인한다.

**수집 범위의 정본은 `docs/tsg/build/standards/data_collection_scope.md` 다.**
그 정책에 따라 WG 회의 산출물을 수집·보존한다.

### NR WI 분석의 시작점

- **Rel-15 NR WI가 시작된 회의는 WG마다 다르다** — RAN1 `#84` · RAN2 `#97b` · RAN3 `#95b` · RAN4 `#83` · RAN5 `#76`. 이 번호는 분석의 시작점이며 이전 회의도 수집·보존한다.
