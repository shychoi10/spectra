# Step-1: Report Parsing & JSON-LD Generation

## 개요

RAN4 Final Report (DOCX, 61개)를 모두 파싱하여 Resolution, Embedded Table · Figure · Chart 정보를 추출하고 JSON-LD 형식으로 변환한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Final Report 파싱 | ✅ 완료 |
| 1-2 | Resolution 추출 | ✅ 완료 |
| 1-3 | Embedded Table · Figure · Chart 추출 | ✅ 완료 |
| 1-4 | JSON-LD 인스턴스 생성 | ✅ 완료 |

## 파이프라인

```
Final Reports (DOCX, 61개)
RAN4#78 ~ RAN4#119 (bis 19개 포함)
        │
        ▼
┌─────────────────────────────────────┐
│  1. TOC → Agenda Mapping            │
│     - toc 1~7 + TOC 1~3(대문자)    │
│  2. Section Building                │
│     - R4_Topic, FP, TH → 본문 처리 │
│  3. Decision Extraction             │
│     - Agreement / Conclusion / WA   │
│  4. Embedded Table Extraction       │
│     - RF 측정/EMC 시험 테이블 다수  │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (01_parse_all.py)     │
│  - Resolutions (3종)                │
│  - Tables                           │
│  (summaries.jsonld 없음: 사회자 클래스 제외) │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (6,369개, 6파일)
```

## RAN4 파싱 특성

| 항목 | RAN4 | 근거 |
|------|------|------|
| 안건 Heading 옆 Moderator 표기 | **0건** | 사전 스캔; 별도 Moderator 요약 TDoc은 Phase-1에서 관리([README](README.md#ran4-에서-정한-설계)) |
| Summary 클래스 | **제외** | CQ4 제외 |
| summary_extractor.py | **없음** | 별도 Summary 클래스를 두지 않음 |
| TDoc 참조 패턴 | **R4-\d{7}** (7자리) | RAN4 TDoc 규칙. 느슨한 꼴도 읽는다(아래 주의) |
| bis 변종 | **3변종, 소문자 정규화** | Phase-1과 일치 |
| 다음 회의 번호가 찍힌 표지 | **RAN4-99-e · 100-e · 101-e 도 파싱** | 세 파일은 다음 회의에 승인받으려고 올린 회의록 TDoc(R4-2111700 · R4-2116999 · R4-2200001)이라 문서 머리가 다음 회의를 가리키지만, 본문은 파일 이름의 회의 기록이다. 결정은 차례로 46 · 168 · 174개 |
| Heading 스타일 | **toc 1~7, TOC 1~3(대문자), R4_Topic, FP, TH** | 56개 전수 스캔 |
| 미팅 범위 | **RAN4#78~#119** (Phase-2 파싱 대상 = Final Report 61개 파일 전부) | Final Report. Phase-1 [P1-V04]=61(Meeting 노드)은 TDoc_List 기반 별개 집계 |

> 주의: 본문의 TDoc 번호는 공용 규칙(`scripts/tsg/RAN/formal/common/decision_marks.py` 의 `tdoc_number`)으로 읽는다. 하이픈 뒤에 공백이 끼거나(`R4- 1902889`, `AGR-90bis-6.11.3.2.5-001`) 유니코드 하이픈을 쓴 꼴도 잡고, 하이픈이 없는 꼴은 앞뒤가 글자·숫자가 아닐 때만 잡는다. 잡은 번호는 `R4-1902889` 꼴로 바꿔 저장한다. 엄격한 꼴만 읽던 때와 견주면 결정 참조가 1건 늘었고 줄어든 것은 없다.

> 주의: 의제 번호 아래 소제목이 의제 Heading 보다 높은 수준으로 적히거나 글자 없는 Heading 문단이 있으면, 절 스택에 부모가 없어 그 절이 UNKNOWN 이 되고 그 아래 결정이 의제를 잃는다. `report-parser/agenda_matcher.py` 의 `inherit_unnumbered` 는 앞 의제 P 와 뒤 의제 N 이 같은 의제 안에서 앞으로 이어질 때(N 이 P 의 하위이거나, P 와 부모가 같은 다음 번호)만 그 절에 P 를 준다. 번호가 거꾸로 가거나 뒤에 번호가 없는 자리(회의 요약을 다시 싣는 절 · 부록)와 최상위 번호 사이(11 → 12)는 새 의제일 수 있어 UNKNOWN 으로 둔다. RAN4 에서는 이 규칙으로 바뀐 절 · 결정이 없다(UNKNOWN 절 119 그대로).

## ID 명명 규칙

### Resolution

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| 요소 | 예시 |
|------|------|
| `TYPE` | `AGR`, `CON`, `WA` |
| `MEETING` | `98`, `78Bis`, `98bis`, `101-bis` |
| `AGENDA` | `6.6.3`, `7.13` |
| `SEQ` | `001`, `002` (3자리) |

**예시**: `AGR-98-8.1-001` = RAN4#98, Agenda 8.1 첫 번째 Agreement

### Table

```
TBL-{MEETING}-{SEQ}
```

**예시**: `TBL-98-001` = RAN4#98 첫 번째 Table

## 출력 파일

| 파일 | 인스턴스 수 |
|------|-------------|
| `resolutions_agreements.jsonld` | 4,361 |
| `resolutions_conclusions.jsonld` | 98 |
| `resolutions_working_assumptions.jsonld` | 4 |
| `tables.jsonld` | 1,487 |
| `figures.jsonld` | 403 |
| `charts.jsonld` | 16 |
| **총계** | **6,369** |

## 그림 파일과 회의별 저장

캡션 경로에서 여러 DOCX 부품이 같은 그림에 속하면 기존 Figure ID와 대표 파일 경로를 유지하고, 나머지 부품을 추가 파일로 저장한다. 파싱 결과 JSON의 `more_file_paths` 목록은 JSON-LD의 `moreFilePaths`와 Neo4j Figure의 같은 이름 속성으로 전달한다. 대표 경로는 기존 `file_path`·`filePath`를 사용한다. 추가 부품이 없는 그림은 기존 필드만으로 읽을 수 있으며, 캡션 없는 그림을 부품별 Figure로 나누는 규칙도 유지한다. DOCX의 미디어 부품과 그림 XML을 보존하는 기능이며, 화면에 표시할 때는 각 파일 형식에 맞는 도구를 사용한다.

`01_parse_all.py`는 회의 하나의 파싱 결과 JSON과 표·그림·차트 파일을 임시 디렉토리에 완성한 뒤 해당 회의의 기존 산출물과 교체한다. 파싱·직렬화 중 오류가 나면 기존 파일을 유지하고, 교체 중 오류가 나면 이전 파일로 복구한다. 복구 작업 자체가 실패하면 `GenerationRecoveryError`에 표시된 임시 디렉토리를 남기므로, 그 경로의 파일을 확인한 뒤 재실행한다. 추가 그림 경로도 임시 위치에서 최종 저장 위치로 바꿔 기록한다.

파일 교체는 순서대로 이루어지므로 같은 회의의 산출물을 읽는 작업과 재파싱을 동시에 실행하지 않는다. 프로세스 강제 종료 후에는 JSON과 첨부 파일이 같은 실행의 산출물인지 확인한다. 이후 JSON-LD 생성과 Neo4j 적재는 별도 단계로 수행한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py` | 메인 오케스트레이터 |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/report_parser.py` | 보고서 구조 파싱 |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/toc_parser.py` | TOC → Agenda 매핑 (XML 에서 스타일을 바로 읽는다) |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/agenda_matcher.py` | Agenda Item 매칭 — 제목에 명시된 번호를 먼저 쓰고, 번호가 없는 제목만 목차 제목과 대조 |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | 의제 번호 문법(5 WG 공용). 목차 줄 · 제목 · 문단 머리가 함께 쓴다. 번호 뒤 점(`2.\tGeneral`)과 마지막 마디 소문자(`11.4.6a`)를 받고, 범위(`4-5`) · 나열(`8.11, 8.12`)은 받지 않는다. 번호 뒤 점을 못 읽어 의제 대응에서 빠지던 목차 줄: RAN4 0건 |
| `scripts/tsg/RAN/formal/common/docx_text.py` | 문단 · 칸 글 읽기(5 WG 공용). 블록 `w:sdt` 안 문단까지 본문 순서로 읽고(`body_paragraphs`), 변경 추적은 삽입을 살리고 삭제를 버린다(`final_text`). 표 · 그림 추출기도 같은 순회(`iter_blocks`)를 쓴다. 글 부품은 `doc_fields` 가 손질한 것을 읽고, 기호 글꼴 글자(`w:sym` · 기호 글꼴로 친 글 조각 · 수식 글)는 `symbol_fonts` 로 그려지는 글자로 바꾼다. 필드 명령 자리(`begin` 에서 `separate` 까지)의 글 · 수식 · 그림은 Word 가 그리지 않으므로 읽지 않고, .doc 호환 `QUOTE` 수식은 짝인 수식 그림 자리에서 한 번만 읽는다(`_field_view`) |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | 필드 보정(5 WG 공용). 본문 · 각주 · 미주 부품에서 LibreOffice 가 .doc 을 바꾸며 다시 계산한 필드 결과를 같은 폴더 .doc 원본의 값으로 되돌리고, 글상자로 바뀐 .doc 의 틀을 본문 자리로 옮긴다. 결과 영역에 잘못 포함된 필드 명령문, 'Error! Reference source not found.' 같은 필드 오류 글, 숨김 글자 속성(vanish)의 글을 뺀다 |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | 기호 글꼴(Symbol · Webdings · Wingdings · Wingdings 2 · Wingdings 3) 글자를 유니코드로 읽는다(5 WG 공용). run 의 `w:rFonts` 칸으로 글자를 그리는 글꼴을 정하고, 자리 번호를 대응표로 바꾼다(`10 ´ P` → `10 × P`). 글꼴 표(`word/fontTable.xml`)에서 대응표 없는 글꼴의 대체 이름(`w:altName`)이 대응표 있는 기호 글꼴이면 그 글꼴로 읽는다(`font_aliases`). 대응표 출처는 모듈 머리말에 적었다 |
| `scripts/tsg/RAN/formal/common/caption.py` | 표 · 그림 제목(`Table 8.1-1: …`) 문법(5 WG 공용). 제목 문단 안 줄바꿈(`w:br`)을 넘어 제목 끝까지 읽고 공백을 한 칸으로 편다. 문단 자신의 글이 비어 있을 때만 첫 글상자 문단을 제목으로 본다. 제목 번호는 Tdoc 캡션과 같은 단 문법으로 읽어 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자를 받는다(아래 주의) |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | 회의별 JSON과 표·그림·차트를 임시 디렉토리에서 준비해 교체하고, 실행 중 교체 오류가 나면 이전 파일로 복구한다(5 WG 공용). 성공한 재파싱은 해당 회의의 첨부 폴더를 통째로 교체하므로 이전 순번의 파일이 남지 않는다 |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/decision_extractor.py` | Resolution 추출 (스타일은 `_fast_style_id` 로 찾는다) |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/table_extractor.py` | Table 추출 |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/figure_extractor.py` | Figure 추출 (캡션 + 캡션 없는 그림 단위, 표지 · 부록 제외) |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/chart_extractor.py` | Chart 추출 (c:chart XML) |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/equation_converter.py` | OMML → LaTeX 변환(Pandoc). Pandoc 은 기호 글꼴을 보지 않으므로 수식 글을 그려지는 글자로 바꾼 복사본(`docx_text.drawn_math`)을 넘긴다 |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/models.py` | 데이터 모델 |

> 기호 글꼴 판독과 기존 코퍼스 검증 기록은 [공용 기호 글꼴 계약](../../../../build/standards/extraction_policy.md#shared-symbol-fonts)에 모아 둔다. 이 WG의 수식·캡션·원본 문서별 관측은 이 문서에 보존한다.

> 주의: 회의록 표 · 그림 제목의 번호(`caption.TABLE` · `caption.FIGURE`)는 Tdoc 캡션과 같은 단 문법으로 읽는다. 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자도 번호에 든다(`Table 6.1.1-x` · `Table A.3-1` · `Table 7.3.1.1.2-5E` · `Table X.12` · `Figure E-1`). 숫자와 `.` · `-` 만 받던 문법은 RAN1#111 의 `Table 6.1.1-x` 뒤에 붙은 에너지 절감 제목에서 번호를 `6.1.1` 로 읽고, `x:` 를 제목 앞에 잘못 붙였다. 번호 뒤 빈칸 낀 줄표는 번호와 제목을 가르는 부호로 본다(RAN1#91 에서 256-QAM용 CQI 표 제목에 이 구분 부호를 써도 번호는 `1`). 5 WG Final Report 280개에서 `Table` · `Figure` 로 시작하는 문단 1,846개 가운데 이 문법으로 번호가 달라지는 문단은 292개(RAN1 227 · RAN2 4 · RAN3 4 · RAN4 47 · RAN5 10)다. RAN4 는 47개이고 모두 표다(`Table 8.12.1.1.3-x1` · `Table B.2.2-2` · `Table 7.3B.2.3.1-2` 등). 표 앞 세 문단 안에 제목이 있으면 표는 휴리스틱 없이 들어가므로(`table_extractor._detect_caption`), 번호를 새로 얻은 제목 아래 표가 새로 잡히면 그 뒤 표의 순번 ID(`TBL-{회의}-{SEQ}`)가 하나씩 밀린다. 번호가 바뀐 표는 파일 이름 꼬리(번호의 `.` 를 `-` 로 바꾼 것)도 바뀐다. 표본 회의 9개를 다시 파싱하면 표 수와 ID 는 모두 같았고, 제목이 달라진 표는 RAN4#82bis 5개 · RAN4#80bis 3개 · RAN4#90 1개였다. 자리표 뒤 꼬리는 받지 못한다(RAN4#82bis 의 전송 대역폭 표 제목에 붙은 `Table x.y-z` 를 `x.y` 로 읽는다). 번호 뒤 글로 본문 문장을 가르지 않으므로 문장 꼴 문단도 번호를 얻는다(RAN5#100 에서 `Table B.2-1` 을 본문의 유일한 표라고 소개하는 문장). 번호 뒤 구분 부호가 없는 그림 제목(RAN1#114bis 의 CSI 압축 추론 예시 그림 제목은 `Figure X` 뒤에 구분 부호가 없다)은 그림 제목으로 읽지 않는다.

> 주의: 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표는 기술 표가 아니다(`table_extractor._is_tdoc_header`, 5 WG 같은 규칙). 회의록 첫머리의 자기 머리 칸이라 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 캡션 없는 표의 행 · 열 · 숫자 조건을 모두 넘는다. RAN5#111 Final Report 의 첫 표가 이렇게 `TBL-111-001` 로 잡혔다. 캡션이 붙은 표는 이 판정을 거치지 않는다. RAN1~4 의 지금 결과에서 이 규칙으로 빠지는 표는 없다(RAN1 1,518 · RAN2 55 · RAN3 24 · RAN4 1,487개를 다시 재었다).

## 실행 방법

```bash
# 전체 파싱 (61개 미팅)
python3 scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py

# 특정 미팅만
python3 scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py --meetings RAN4#98 RAN4#98bis
```

> 주의: 산출에 남는 파일 경로 칸(보고서 `docx_path` · 표 `file_path` · 그림 `file_path` · 차트 `file_path`)은 저장소 루트 기준 상대경로다(`models.repo_relative`). 저장소를 다른 자리로 옮겨도 값이 맞고, 파일을 여는 쪽은 저장소 루트에 값을 이어 붙여 연다. 이 방식은 값이 예전의 절대경로여도 그대로 통한다. 저장소 밖 경로(명령행으로 받은 바깥 출력 디렉토리 등)는 기준이 없으므로 받은 그대로 둔다.

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN4/Final_Report/  # 입력: 61개 DOCX (모두 파싱)
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN4/                          # Parsed Reports (61개 JSON + `_summary_report.json`)
    ├── tables/RAN4/                                  # 추출된 Table HTML
    ├── figures/RAN4/                                 # 추출된 Figure 이미지
    ├── charts/RAN4/                                  # 추출된 Chart XML
    └── instances/phase-2/RAN4/                       # JSON-LD Instances (6파일)
```

> 주의: 표 · 그림 · 차트는 회의마다 `tables/RAN4/RAN4_{회의}/` · `figures/RAN4/RAN4_{회의}/` · `charts/RAN4/RAN4_{회의}/` 에 따로 저장하고, 임시 폴더에서 추출을 마친 뒤 해당 회의 폴더를 교체한다(`meeting_slot.publish_generation`). 그림은 `Figure N:` 제목 문단 바로 앞 요소와, 제목이 없는 그림 단위(`docx_figures.report_units`: DrawingML · VML · 수식이 아닌 OLE 개체, 크기 하한 없음, 표지 `cover_end` 앞과 부록 시작 블록부터 뒤는 제외, 차트 단위는 차트로 보냄)로 403건(제목 6 · 제목 없는 그림 단위 397, 35개 회의: png 319 · emf 40 · wmf 30 · jpeg 11 · 도형만 있는 그림 xml 3), 차트는 `c:chart` 를 담은 그림 16건(14개 회의)이다. 13건은 108 부터 116 까지 회의마다 1건씩 기고 · CR 분포를 보여 주는 `Figure 1` 차트이고, 제목이 없는 3건(102-e · 109 · 110)은 회의 안 차례 이름 `Chart N` 을 caption 으로 단다(`chart_extractor.py`). 그래서 caption 이 있다는 것만으로 보고서에 제목이 있었다고 보면 안 된다. 표 칸 안 OMML 수식은 LaTeX 로 바꿔 표의 `equations` 에 담는다: 표 15개, 60식(88 24 · 93 19 · 86bis 9 · 78 3 · 102-e 2 · 104-e · 105 · 92bis 각 1). 결정 본문 수식은 `content` 에 `[EQUATION]` 표지로 자리만 두고 `contentWithEquations` 에 바꾼 글을 담는다(Agreement 32 · Conclusion 1). OMML 은 LaTeX 로, OLE 수식 개체(수식 편집기 3.0 · MathType)는 `ole_equation` 이 읽은 선형 글로 바꾸고, 읽지 못한 개체만 `[EQUATION]` 으로 남긴다(`equation_converter.py`). 지금 `contentWithEquations` 에 남은 `[EQUATION]` 은 0개다. 결정과 표 · 그림 · 차트를 잇는 규칙은 아래 주의에 적었다. 증분 모드(`--meetings`)도 전체 모드와 같은 `_meeting_entries` 로 엔트리를 지으므로, 회의 5개(78 · 89 · 93 · 104-e · 110bis)를 증분으로 다시 지은 결과가 전체 모드 산출과 6파일 모두 같았다.

> 주의: 결정과 표 · 그림 · 차트는 결정 본문이 차지한 블록 범위로 잇는다. 파서는 결정마다 `body_blocks`(표지 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`, 번호는 표 · 그림 · 차트의 `paragraph_index` 와 같은 `docx_text.iter_blocks` 블록 번호)를 싣고, `01_parse_all._embedded_in_decision` 은 `paragraph_index` 가 그 범위 안에 놓인 객체만 `hasTable` · `hasFigure` · `hasChart` 로 잇는다(전체 모드와 증분 모드 모두 `_meeting_entries` 를 거친다). 범위 안의 표는 `decision_extractor._extract_content` 가 결정 본문으로 읽는 바로 그 표다. 결정 글에 적힌 `Table N` · `Figure N` · `Chart N` 번호를 같은 회의 객체의 제목 번호에 대던 규칙은 쓰지 않는다. 그 규칙은 `AGR-110bis-6.20.5-004` 를 `CHT-110bis-001` 에 이었는데, 결정문의 `(figure 1)` 은 기고문 안 시험 그림을 가리키고 `CHT-110bis-001` 은 회의 앞머리의 기고 분포 차트(`Figure 1`)다. RAN4 차트 13개는 모두 회의마다 하나씩 실린 이 분포 차트라 어느 결정 본문에도 들지 않는다. 또 그 규칙은 번호가 같은 표가 여럿이면 마지막 표 하나만 남겼다. `AGR-110bis-9.9.4-001` 은 본문에 든 `Table 2.1-1`(SL intra-band non-contiguous CA, `TBL-110bis-003`) 대신 다음 결정 본문의 같은 번호 표(`TBL-110bis-004`)에 이어져 있었다. 고친 파서로 RAN4#110bis 를 다시 파싱하면 연결은 3개에서 4개가 되고(차트 연결 해제, 위 표 바로잡음, 번호 없는 표 2개 추가) 표마다 결정이 하나다. `body_blocks` 칸이 없는 parsed JSON 으로 JSON-LD 를 지으면 멈추므로 그 회의를 먼저 다시 파싱한다. 값이 null 이면(본문 블록 표를 만들지 못한 문서) 잇지 않는다.

> 주의: 결정을 1행 표 상자에 적은 회의록이 있다. 칸 첫 줄이 `Agreements:` 이고 그 아래 합의 항목이 이어진다. 문단 흐름은 본문 문단만 표지로 읽어 이 결정을 놓쳤다. 추출기는 어느 결정 본문에도 들지 않은 표마다 칸 문단을 본문 문단과 같은 표지 규칙(`decision_marks.decision_spans`)으로 따로 읽는다(`decision_boxes.box_marks`, 5 WG 공용). 칸 하나가 통째로 Tdoc 번호이거나 회의 이름인 행(Tdoc · LS 목록, 회의별 작업 계획표)은 읽지 않고, 부록 머리 뒤 표도 읽지 않는다. 의제는 표 앞 마지막 본문 문단으로 정하고, `body_blocks` 는 그 표 블록 하나다. RAN4#90 의 `AGR-90-6.11.3-001`(`need for gaps` 능력 신호를 정의하지 않는다는 합의)이 본문 블록 11740 의 표에서 나온다(`body_blocks` `[11740, 11741)`). 지금 산출에서 표 상자 결정은 6개 보고서의 81개(합의 79 · 작업 가정 2)다.

> 주의: .doc 에서 온 회의록은 수식을 그림으로 그리고 고칠 수 있는 수식을 `QUOTE` 필드 명령 자리에 함께 둔다. 두 자리를 다 읽으면 같은 수식이 두 번 들어간다. RAN4#98-e `AGR-98-e-7.7.1-003` 의 `Option 1A:` 아래 줄이 `[FIGURE][FIGURE]` 로 읽혔고, 명령 자리를 읽지 않으면서 `[FIGURE]` 하나가 되었다. 명령 수식은 고친 뒤 다시 계산하지 않은 사본일 수 있어, 수식 개체가 제 글(`EQUATION_TEXT`)을 가진 그림이면 그 글을 쓴다. 규칙 전문은 `docx_text._field_view` 머리말에 적었다.

> 주의: 결정 본문의 수식은 RAN1 과 같은 규칙으로 `contentWithEquations` 에 싣는다(규칙 전문은 `docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md` 의 수식 처리 절). `content` 와 같은 블록 범위를 `build_text_with_latex` · `table_text_with_latex` 로 다시 읽으므로, 범위를 고칠 때는 `_extract_content` 와 `_build_content_with_equations` · `_box_content_with_equations` 를 함께 고친다. 수식 OLE 개체와 MathType 수식 그림(`w:drawing` · `w:pict`)의 글은 문서를 `docx_text.open_document` 로 열거나 부품을 `docx_text.zip_part` 로 읽을 때만 달린다. `zip_part` 는 OLE 개체가 없는 부품도 그림 단위가 있으면 판독한다 — RAN4 회의 보고서 가운데 8개(80Bis · 82 · 83 · 84 · 86 · 87 · 97-e · 105)는 본문에 OLE 개체 없이 수식 그림만 담고 있어, 개체가 있을 때만 판독하면 그 수식 그림이 글 없이 빠진다.

> 주의: 기고 초록(`Abstract` 칸) 안의 결정어가 다른 WG 결정을 이르면 이 회의 결정이 아니다. RAN4-88bis · RAN4-90 회의록은 RAN2 LS에 회신한 기고 초록 첫머리에서 앞선 RAN2 합의를 언급한다. `decision_marks._WG_DECISION` 은 WG 이름이 결정어에 바로 붙은 꼴(`RAN2 agreement` · `agreed in RAN2`)만 다른 WG 결정으로 읽고, 회의 WG 숫자(`own_wg`)와 다를 때 `abstract_quote` 가 그 칸의 표지를 버린다. 같은 줄에 WG 이름이 따로 있는 것(`RAN4 should inform RAN2`)은 알릴 곳일 뿐이라 버리지 않는다.

## RAN4 특이 사항

### bis 소문자 정규화

Bis → bis 정규화 적용. Phase-1 canonicalMeetingNumber와 일치:
- `RAN4#78bis` (파일명 78Bis → 소문자 정규화)
- `RAN4#98bis` (소문자 bis)
- `RAN4#101-bis` (하이픈 변종)

### RAN4-99-e 를 건너뛰지 않는다

예전에는 `SKIP_FILES = {"Final_Report_RAN4-99-e.docx"}` 로 이 파일을 건너뛰었다. 그 자리에 놓였던 것은 회의록이 아니라 다음 회의의 부록 문서(`Annex A` 기고 목록)였고, 회의록 승격 판정이 부록 문서를 후보에서 빼면서 회의록 R4-2111700 으로 바뀌었다. 건너뛸 이유가 없어져 목록을 없앴다(`01_parse_all.py` 의 `get_all_reports`). 지금 이 보고서에서는 결정 46개 · 표 2개가 나온다.

### Table 다수 (RF/EMC 특성)

RAN4는 RF 성능, EMC 시험 결과 테이블이 다수. 1,487건 추출.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-09 | 초기 파싱 완료 (1,985 Resolutions, 1,388 Tables) |
| 2026-04-09 | JSON-LD 생성 완료 (4파일, 3,373 인스턴스) |
| 2026-04-15 | **v2 재구현**: Figure(28)/Chart(13)/Equation(OMML 수식 태그 580건 = m:oMath 510 + m:oMathPara 70) 추출 복원, Spec "제외" 기록 오류 수정. 파서 최적화: TOC parser 738x, decision_extractor 115x (XML 직접 스타일 접근). JSON-LD 6파일, 3,414 인스턴스. |
| 2026-04-21 | v13 감사 G-V13-02 반영: Equation 수치 22→580 (Spec P2-V09 v2 정정치) 통일. |
