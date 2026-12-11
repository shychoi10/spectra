# Step-1: Report Parsing & JSON-LD Generation

## 개요

RAN3 Final Report (DOCX, 60개)를 파싱하여 Resolution, **Moderator Summary**, Embedded Table · Figure 정보를 추출하고 JSON-LD 형식으로 변환한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Final Report 파싱 | ✅ 완료 |
| 1-2 | Resolution 추출 | ✅ 완료 |
| 1-3 | **Moderator Summary 추출** | ✅ 완료 (RAN3 고유) |
| 1-4 | Embedded Table 추출 | ✅ 완료 |
| 1-4b | Embedded Figure 추출 | ✅ 완료 |
| 1-5 | JSON-LD 인스턴스 생성 | ✅ 완료 |

## 파이프라인

```
Final Reports (DOCX, 60개)
RAN3#91 ~ RAN3#132 (bis 표기 변종 포함)
        │
        ▼
┌─────────────────────────────────────┐
│  1. TOC → Agenda Mapping            │
│  2. Section Building                │
│  3. Decision Extraction             │
│     - Agreement / Conclusion / WA   │
│  4. Moderator Summary Extraction    │ ← RAN3 고유
│     - (COMPANY - moderator) 패턴    │
│  5. Embedded Table Extraction       │
│  6. Embedded Figure Extraction      │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (01_parse_all.py)     │
│  - Resolutions (3종)                │
│  - Summaries (Moderator)            │ ← RAN3 고유
│  - Tables                           │
│  - Figures                          │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (3,257개, 6파일)
```

## RAN3 Phase-2 파싱 특성

| 항목 | RAN3 | 근거 |
|------|------|------|
| Moderator | **309건 구조화** (Summary 노드) | 사전 스캔 1,703건 |
| Summary 클래스 | **포함** (Tdoc 하위) | CQ4 포함 |
| TDoc 참조 패턴 | **R3-\\d{6}** (6자리) | 데이터 특성. 느슨한 꼴도 읽는다(아래 주의) |
| bis 변종 | **bis/Bis/bis-e/-bis** (3변종, 대소문자 무시) | 파일명 실측 |
| Heading/목차 예외 | **#97 목차 없음**, #121-bis는 TOC·Heading 각 103개 | 아래 회의별 예외 분석 기준 |
| Heading 스타일 | **toc 2~5, Proposal, Normal5, FP/TH/TT 포함** | 커스텀 스타일 다수 |
| roundNumber | 제외 | Moderator 단일 유형 |
| 미팅 범위 | **RAN3#91~#132** (60개) | |

> 주의: 본문의 TDoc 번호는 공용 규칙(`scripts/tsg/RAN/formal/common/decision_marks.py` 의 `tdoc_number`)으로 읽는다. 하이픈 뒤에 공백이 끼거나 유니코드 하이픈을 쓴 꼴도 잡고, 하이픈이 없는 꼴은 앞뒤가 글자·숫자가 아닐 때만 잡으며, 잡은 번호는 `R3-NNNNNN` 꼴로 바꿔 저장한다. 지금 RAN3 Final Report 60건에서는 이 규칙으로 바뀐 결정 참조가 없다.

> 주의: 의제 번호 아래 소제목이 의제 Heading 보다 높은 수준으로 적히거나 글자 없는 Heading 문단이 있으면, 절 스택에 부모가 없어 그 절이 UNKNOWN 이 되고 그 아래 결정이 의제를 잃는다. `report-parser/agenda_matcher.py` 의 `inherit_unnumbered` 는 앞 의제 P 와 뒤 의제 N 이 같은 의제 안에서 앞으로 이어질 때(N 이 P 의 하위이거나, P 와 부모가 같은 다음 번호)만 그 절에 P 를 준다. 번호가 거꾸로 가거나 뒤에 번호가 없는 자리(회의 요약을 다시 싣는 절 · 부록)와 최상위 번호 사이(11 → 12)는 새 의제일 수 있어 UNKNOWN 으로 둔다. RAN3 에서는 UNKNOWN 절이 109 → 104 로 줄었고, RAN3#119 의 11.3 아래 측정 설정을 다룬 Heading 2 아래 합의 2건이 11.3 으로 옮겨졌다(AGR-119-11.3-004 · AGR-119-11.3-005).

## ID 명명 규칙

### Resolution

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| 요소 | 예시 |
|------|------|
| `TYPE` | `AGR`, `CON`, `WA` |
| `MEETING` | `94`, `121`, `121-bis`, `114bis-e` |
| `AGENDA` | `5.1`, `8.1` |
| `SEQ` | `001`, `002` (3자리) |

**예시**: `AGR-121-8.1-001` = RAN3#121, Agenda 8.1 첫 번째 Agreement

### Summary (RAN3 고유)

```
SUM-{MEETING}-{AGENDA}-{SEQ}
```

**예시**: `SUM-124-8.1-001` = RAN3#124, Agenda 8.1 첫 번째 Moderator Summary

## 출력 파일

| 파일 | 인스턴스 수 |
|------|-------------|
| `resolutions_agreements.jsonld` | 2,028 |
| `resolutions_conclusions.jsonld` | 537 |
| `resolutions_working_assumptions.jsonld` | 357 |
| **`summaries.jsonld`** | **309** (RAN3 고유) |
| `tables.jsonld` | 24 |
| `figures.jsonld` | 2 |
| **총계** | **3,257** |

## 그림 파일과 회의별 저장

캡션 경로에서 여러 DOCX 부품이 같은 그림에 속하면 기존 Figure ID와 대표 파일 경로를 유지하고, 나머지 부품을 추가 파일로 저장한다. 파싱 결과 JSON의 `more_file_paths` 목록은 JSON-LD의 `moreFilePaths`와 Neo4j Figure의 같은 이름 속성으로 전달한다. 대표 경로는 기존 `file_path`·`filePath`를 사용한다. 추가 부품이 없는 그림은 기존 필드만으로 읽을 수 있으며, 캡션 없는 그림을 부품별 Figure로 나누는 규칙도 유지한다. DOCX의 미디어 부품과 그림 XML을 보존하는 기능이며, 화면에 표시할 때는 각 파일 형식에 맞는 도구를 사용한다.

`01_parse_all.py`는 회의 하나의 파싱 결과 JSON과 표·그림 파일을 임시 디렉토리에 완성한 뒤 해당 회의의 기존 산출물과 교체한다. 파싱·직렬화 중 오류가 나면 기존 파일을 유지하고, 교체 중 오류가 나면 이전 파일로 복구한다. 복구 작업 자체가 실패하면 `GenerationRecoveryError`에 표시된 임시 디렉토리를 남기므로, 그 경로의 파일을 확인한 뒤 재실행한다. 추가 그림 경로도 임시 위치에서 최종 저장 위치로 바꿔 기록한다.

파일 교체는 순서대로 이루어지므로 같은 회의의 산출물을 읽는 작업과 재파싱을 동시에 실행하지 않는다. 프로세스 강제 종료 후에는 JSON과 첨부 파일이 같은 실행의 산출물인지 확인한다. 이후 JSON-LD 생성과 Neo4j 적재는 별도 단계로 수행한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py` | 메인 오케스트레이터 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/report_parser.py` | 보고서 구조 파싱 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/toc_parser.py` | TOC → Agenda 매핑 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/agenda_matcher.py` | Agenda Item 매칭 — 제목에 명시된 번호를 먼저 쓰고, 번호가 없는 제목만 목차 제목과 대조 |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | 의제 번호 문법(5 WG 공용). 목차 줄 · 제목 · 문단 머리가 함께 쓴다. 번호 뒤 점(`2.\tGeneral`)과 마지막 마디 소문자(`11.4.6a`)를 받고, 범위(`4-5`) · 나열(`8.11, 8.12`)은 받지 않는다. 번호 뒤 점을 못 읽어 의제 대응에서 빠지던 목차 줄: RAN3 1건 |
| `scripts/tsg/RAN/formal/common/docx_text.py` | 문단 · 칸 글 읽기(5 WG 공용). 블록 `w:sdt` 안 문단까지 본문 순서로 읽고(`body_paragraphs`), 변경 추적은 삽입을 살리고 삭제를 버린다(`final_text`). 표 추출기도 같은 순회(`iter_blocks`)를 쓴다. 글 부품은 `doc_fields` 가 손질한 것을 읽고, 기호 글꼴 글자(`w:sym` · 기호 글꼴로 친 글 조각 · 수식 글)는 `symbol_fonts` 로 그려지는 글자로 바꾼다. 필드 명령 자리(`begin` 에서 `separate` 까지)의 글 · 수식 · 그림은 Word 가 그리지 않으므로 읽지 않고, .doc 호환 `QUOTE` 수식은 짝인 수식 그림 자리에서 한 번만 읽는다(`_field_view`) |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | 필드 보정(5 WG 공용). 본문 · 각주 · 미주 부품에서 LibreOffice 가 .doc 을 바꾸며 다시 계산한 필드 결과를 같은 폴더 .doc 원본의 값으로 되돌리고, 글상자로 바뀐 .doc 의 틀을 본문 자리로 옮긴다. 결과 영역에 잘못 포함된 필드 명령문, 'Error! Reference source not found.' 같은 필드 오류 글, 숨김 글자 속성(vanish)의 글을 뺀다 |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | 기호 글꼴(Symbol · Webdings · Wingdings · Wingdings 2 · Wingdings 3) 글자를 유니코드로 읽는다(5 WG 공용). run 의 `w:rFonts` 칸으로 글자를 그리는 글꼴을 정하고, 자리 번호를 대응표로 바꾼다(`10 ´ P` → `10 × P`). 글꼴 표(`word/fontTable.xml`)에서 대응표 없는 글꼴의 대체 이름(`w:altName`)이 대응표 있는 기호 글꼴이면 그 글꼴로 읽는다(`font_aliases`). 대응표 출처는 모듈 머리말에 적었다 |
| `scripts/tsg/RAN/formal/common/caption.py` | 표 · 그림 제목(`Table 8.1-1: …`) 문법(5 WG 공용). 제목 문단 안 줄바꿈(`w:br`)을 넘어 제목 끝까지 읽고 공백을 한 칸으로 편다. 문단 자신의 글이 비어 있을 때만 첫 글상자 문단을 제목으로 본다. 제목 번호는 Tdoc 캡션과 같은 단 문법으로 읽어 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자를 받는다(아래 주의) |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | 회의별 JSON과 표·그림을 임시 디렉토리에서 준비해 교체하고, 실행 중 교체 오류가 나면 이전 파일로 복구한다(5 WG 공용). 성공한 재파싱은 해당 회의의 첨부 폴더를 통째로 교체하므로 이전 순번의 파일이 남지 않는다 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/decision_extractor.py` | Resolution 추출 |
| **`scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/summary_extractor.py`** | **Moderator 추출 (RAN3 고유)** |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/table_extractor.py` | Table 추출 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/figure_extractor.py` | Figure 추출. 캡션 경로와 캡션 없는 그림 단위 경로를 함께 쓴다 |
| `scripts/tsg/RAN/formal/common/docx_figures.py` | 그림 단위 문법(5 WG 공용). 그림 단위 목록(`report_units`)과 표지 경계(`cover_end`)를 준다 |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/models.py` | 데이터 모델 |

> 기호 글꼴 판독과 기존 코퍼스 검증 기록은 [공용 기호 글꼴 계약](../../../../build/standards/extraction_policy.md#shared-symbol-fonts)에 모아 둔다. 이 WG의 수식·캡션·원본 문서별 관측은 이 문서에 보존한다.

> 주의: 회의록 표 · 그림 제목의 번호(`caption.TABLE` · `caption.FIGURE`)는 Tdoc 캡션과 같은 단 문법으로 읽는다. 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자도 번호에 든다(`Table 6.1.1-x` · `Table A.3-1` · `Table 7.3.1.1.2-5E` · `Table X.12` · `Figure E-1`). 숫자와 `.` · `-` 만 받던 문법은 RAN1#111 의 표 `6.1.1-x` 의 번호를 `6.1.1` 에서 끊고 `x` 를 제목에 붙였다. 번호 뒤 빈칸 낀 줄표는 번호와 제목을 가르는 부호로 본다(RAN1#91의 CQI 표 번호는 `1`). 5 WG Final Report 280개에서 `Table` · `Figure` 로 시작하는 문단 1,846개 가운데 이 문법으로 번호가 달라지는 문단은 292개(RAN1 227 · RAN2 4 · RAN3 4 · RAN4 47 · RAN5 10)다. RAN3 의 4개는 표 1개(RAN3#123 `Table I.x`)와 그림 3개(RAN3#125bis `Figure 4.X.3.2-1` · `4.X.3.2-2`, RAN3#127bis `Figure 7.x.2-1`)이고, 그림 제목 3개는 바로 앞에 그림이 없어 캡션 경로 그림을 만들지 않는다(Spec 부록 A [P2-V09]). 표 앞 세 문단 안에 제목이 있으면 표는 휴리스틱 없이 들어가므로(`table_extractor._detect_caption`), 번호를 새로 얻은 제목 아래 표가 새로 잡히면 그 뒤 표의 순번 ID(`TBL-{회의}-{SEQ}`)가 하나씩 밀린다. 번호가 바뀐 표는 파일 이름 꼬리(번호의 `.` 를 `-` 로 바꾼 것)도 바뀐다. 표본으로 다시 파싱한 RAN3#121bis · RAN3#125bis 는 표 산출이 같았다. 자리표 뒤 꼬리는 받지 못한다(RAN4#82bis 의 대역폭 설정 표 번호는 `x.y`). 번호 뒤 글로 본문 문장을 가르지 않으므로 문장 꼴 문단도 번호를 얻는다(RAN5#100 에서 표 `B.2-1` 로 시작하는 문장). 번호 뒤 구분 부호가 없는 그림 제목(RAN1#114bis 에서 `Figure X` 로 시작하는 CSI 압축 그림 제목)은 그림 제목으로 읽지 않는다.

> 주의: 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표는 기술 표가 아니다(`table_extractor._is_tdoc_header`, 5 WG 같은 규칙). 회의록 첫머리의 자기 머리 칸이라 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 캡션 없는 표의 행 · 열 · 숫자 조건을 모두 넘는다. RAN5#111 Final Report 의 첫 표가 이렇게 `TBL-111-001` 로 잡혔다. 캡션이 붙은 표는 이 판정을 거치지 않는다. RAN1~4 의 지금 결과에서 이 규칙으로 빠지는 표는 없다(RAN1 1,518 · RAN2 55 · RAN3 24 · RAN4 1,487개를 다시 재었다).

## 실행 방법

```bash
# 전체 파싱 (60개 미팅)
python3 scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py

# 특정 미팅만
python3 scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py --meetings RAN3#124 RAN3#121-bis
```

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN3/Final_Report/  # 입력: 60개 DOCX
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN3/                          # Parsed Reports (60개 보고서 JSON + `_summary_report.json`)
    ├── tables/RAN3/                                  # 추출된 Table HTML
    ├── figures/RAN3/                                 # 추출된 Figure 파일 (RAN3_{회의}/FIG-{회의}-{SEQ}.*)
    └── instances/phase-2/RAN3/                       # JSON-LD Instances (6파일)
```

> 주의: 그림은 RAN1 · RAN2 · RAN4 와 같은 규칙으로 뽑는다. 모든 RAN WG 에서 그림 · 표 · 수식을 남기고 원문까지 추적할 수 있어야 하고, 그 기준은 RAN1 이다. 예전 규칙(부록 앞 본문의 `w:drawing` 그림 가운데 `Figure N` 제목이 붙었거나 50KB 이상인 것만 그림으로 친다)은 최상위 `w:drawing` 만 세어 OLE · VML 로 실린 그림을 놓쳤다(RAN3#126 본문의 Visio OLE 그림이 그 예다). 그 규칙으로는 보고서 60개에서 그림 0 이었다. 보고서에 걸린 그림 참조 가운데 50KB 이상인 것은 모두 같은 그림 하나(해시 1종)이고 `w:object`(OLE) · `w:pict`(VML) 안에 들어 있으며, `w:drawing` 그림은 모두 50KB 미만이고 `Figure N` 제목이 없었다. 지금은 캡션 경로(`caption.FIGURE` 제목 문단 바로 앞 그림)와 공용 `docx_figures.report_units` 의 캡션 없는 그림 단위 경로를 함께 쓰고, 크기 하한을 두지 않는다. 그림 단위는 DrawingML · VML 그림, 수식이 아닌 OLE 객체(Word.Picture · Visio), 도형 묶음 · 캔버스 · SmartArt · 차트이고, 표 칸과 글상자 안 단위도 든다. 표지 구간(`docx_figures.cover_end` 앞, 3GPP 로고)과 부록 시작 블록(`annex.block_annex_start`)부터 뒤는 뺀다. 로고는 해시가 아니라 표지 경계로 뺀다(해시로 빼면 본문에 되풀이된 그림까지 지워진다). 차트 추출기가 없으므로 차트 단위도 Figure 로 남긴다. 캡션이 없는 그림 단위는 부품마다 Figure 하나를 두고, 부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 파일로 둔다. 파일은 `ontology/output/tsg/RAN/formal/figures/RAN3/RAN3_{회의}/FIG-{회의}-{SEQ}.*` 이고, 결정 본문 블록 범위(`body_blocks`) 안에 놓인 그림은 표와 같은 규칙으로 `hasFigure` 로 잇는다. 수식은 OMML 0 · OLE 수식 객체 0 이라 클래스를 두지 않는다. 그림 수와 단위별 내역은 Spec 부록 A [P2-V09] 에 있다.

> 주의: 결정과 표는 결정 본문이 차지한 블록 범위로 잇는다. 파서는 결정마다 `body_blocks`(표지 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`, 번호는 표의 `paragraph_index` 와 같은 `docx_text.iter_blocks` 블록 번호)를 싣고, `01_parse_all._embedded_in_decision` 은 `paragraph_index` 가 그 범위 안에 놓인 표만 `hasTable` 로 잇는다. 범위 안의 표는 `decision_extractor._extract_content` 가 결정 본문으로 읽는 바로 그 표다. 결정 글에 적힌 `Table N` 번호를 같은 회의 표의 제목 번호에 대던 규칙은 쓰지 않는다. 결정 글의 번호는 대개 TS 나 다른 Tdoc 의 표를 가리키고, 그 규칙은 번호가 같은 표가 여럿이면 마지막 표 하나만 남겼으며, 산출은 `hasTable` 0 이었다. 고친 파서로 RAN3#123bis 를 다시 파싱하면 표 4개가 각각 BL CR 배정 표를 본문에 담은 결정 4개(`AGR-123bis-10.1-001` 등)에 하나씩 이어진다. `body_blocks` 칸이 없는 parsed JSON 으로 JSON-LD 를 지으면 멈추므로 그 회의를 먼저 다시 파싱한다. 값이 null 이면(본문 블록 표를 만들지 못한 문서) 잇지 않는다.

> 주의: 결정을 1행 표 상자에 적은 회의록이 있다. 칸 첫 줄이 `Agreements:` 이고 그 아래 합의 항목이 이어진다. 문단 흐름은 본문 문단만 표지로 읽어 이 결정을 놓쳤다. 추출기는 어느 결정 본문에도 들지 않은 표마다 칸 문단을 본문 문단과 같은 표지 규칙(`decision_marks.decision_spans`)으로 따로 읽는다(`decision_boxes.box_marks`, 5 WG 공용). 칸 하나가 통째로 Tdoc 번호이거나 회의 이름인 행(Tdoc · LS 목록, 회의별 작업 계획표)은 읽지 않고, 부록 머리 뒤 표도 읽지 않는다. 의제는 표 앞 마지막 본문 문단으로 정하고, `body_blocks` 는 그 표 블록 하나다. 지금 산출에서 RAN3 의 표 상자 결정은 0개다. 표지 꼴로 시작하는 칸 5개가 모두 Tdoc 목록 행의 제목 칸(기고문 이름)이라 읽지 않는다.

> 주의: 산출에 남는 파일 경로 칸(보고서 `docx_path` · 표 `file_path`)은 저장소 루트 기준 상대경로다(`models.repo_relative`). 저장소를 다른 자리로 옮겨도 값이 맞고, 파일을 여는 쪽은 저장소 루트에 값을 이어 붙여 연다. 이 방식은 값이 예전의 절대경로여도 그대로 통한다. 저장소 밖 경로(명령행으로 받은 바깥 출력 디렉토리 등)는 기준이 없으므로 받은 그대로 둔다.

## RAN3 특이 사항

### Moderator 패턴 추출

2가지 패턴 지원 (대소문자 무시):
1. `(COMPANY - moderator)` — 예: `(ExampleCompany - moderator)`
2. `(moderator - COMPANY)` — 예: `(moderator - ExampleCompany)`

**Placeholder 필터링**: "Company Owner", "Organization" 등 템플릿 텍스트는 `moderator_company = None` (31건).

### 목차가 없는 보고서 처리

목차가 없으면 2단계로 의제를 찾는다:
1. 1차: Heading/MiniHeading 스타일 중 의제 번호가 있는 문단
2. 2차: 1차에서 하나도 못 찾았을 때만 Normal 스타일 + `N.N 제목` 패턴 + 볼드 Run 힌트

절 나누기도 같은 조건일 때만 볼드 Normal 문단을 절 제목으로 읽는다. Heading 이 있는 보고서에서 본문의 번호 매긴 볼드 문단(요구사항 목록 등)을 절로 읽지 않기 위해서다. 지금 입력 60개 중 목차가 없는 보고서는 #97 하나이고, Heading 문단이 182개라 1차에서 끝난다. #121-bis 는 목차 103개 · Heading 문단 103개를 갖는다.

### Conclusion 분포 불균형

현재 JSON-LD의 Conclusion 537건 중 468건(87.2%)이 3개 미팅에 집중한다:
- RAN3#94: 214건
- RAN3#97: 129건
- RAN3#93bis: 125건

초기 기록에서는 같은 세 회의가 214 · 132 · 126건으로 합계 472건이었다. 초기 미팅에서 `Conclusion:` 패턴이 많이 사용됐으며, 최근 미팅(#100 이후)은 Proposal 중심이다.

### 회사명 매칭

초기 파싱에서는 `Ericsson`과 `ERICSSON`을 각각 12건으로 기록했다. 현행 적재기는 선언된 Phase-1 별칭으로 회사 URI를 정규화한 뒤 같은 `Company.id`를 가진 유일한 후보에 연결한다. 매칭과 누락 집계는 [적재 안내](step2_neo4j.md#company-매칭)를 따른다.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | 초기 파싱 완료 (1,869 Resolutions, 242 Summaries, 36 Tables) |
| 2026-04-06 | JSON-LD 생성 완료 (5파일, 2,147 인스턴스) |
