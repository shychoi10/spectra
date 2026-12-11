# Step-1: Report Parsing & JSON-LD Generation

## 개요

RAN2 Final Report (DOCX, 61개)를 파싱하여 Resolution, Embedded Table · Figure 정보를 추출하고 JSON-LD 형식으로 변환한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Final Report 파싱 | ✅ 완료 |
| 1-2 | Resolution 추출 | ✅ 완료 |
| 1-3 | Embedded Table · Figure 추출 | ✅ 완료 |
| 1-4 | JSON-LD 인스턴스 생성 | ✅ 완료 |

## 파이프라인

```text
Final Reports (DOCX, 61개)
RAN2#93 ~ RAN2#134 (bis 미팅 포함)
        │
        ▼
┌─────────────────────────────────────┐
│  1. TOC → Agenda Mapping            │
│  2. Section Building                │
│  3. Decision Extraction             │
│     - Agreement / Conclusion / WA   │
│  4. Embedded Table Extraction       │
│     - HTML 테이블 구조              │
│  5. Embedded Figure Extraction      │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (01_parse_all.py)     │
│  - Resolutions (3종)                │
│  - Tables · Figures                 │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (5,499개, 5파일)
```

## RAN2 데이터 특성

| 항목 | RAN2 | 근거 |
|------|------|------|
| Moderator/Chair | **없음** | 58개 Report 전수 스캔: 1건만 |
| Figure | **포함** (71건, 19개 보고서) | RAN1 과 같은 규칙 실측(캡션 기반 6 + 본문의 그림 단위 65, 표지 뒤 · 범위 밖 부록 제외) |
| Chart | **없음** (0건) | 전수 스캔 |
| Equation (OMML · 수식 OLE) | **표 칸 (표 2개, 18식) · 결정 본문** | 보고서 61개 전수: m:oMath 28 · m:oMathPara 7 (6개 보고서), OLE 개체 20개(5개 보고서 — Visio 16, ProgID 가 빈 수식 개체 4 = RAN2#95). 결정 본문에 든 것은 AGR-109bis-e-6.2.3-003(OMML 2식) · WA-95-UNKNOWN-001 및 재수록 WA-95bis-UNKNOWN-002(각 수식 OLE 2개) |
| contentWithEquations | **수식이 든 결정에만** | 재수록된 결정까지 포함한 실제 ID와 수식은 아래 주의 |
| TDoc 참조 패턴 | **R2-NNNNNNN** | 느슨한 꼴도 읽는다(아래 주의) |
| Heading 스타일 | Heading 1~6 + MiniHeading, SubHeading, Heading 9 | 추가 스타일 3종 |
| 미팅 범위 | **RAN2#93~#134** (61개, bis 19개) | |

> 주의: 결정 본문의 수식은 두 필드로 남긴다. `content` 는 수식 자리를 `[EQUATION]` 표지로 둔 글(검색용)이고, `contentWithEquations` 는 OMML 을 `$LaTeX$` 로(`equation_converter.build_text_with_latex`, 바꾸지 못하면 OMML 글), 글을 읽은 수식 OLE 개체는 그 글로 넣은 글(답변용)이다(`decision_extractor._build_content_with_equations` · `_box_content_with_equations`). 본문 블록에 수식(`docx_text.has_math`)이 없는 결정은 이 필드를 두지 않는다. RAN2 에는 세 결정만 있다 — AGR-109bis-e-6.2.3-003 은 `k > [EQUATION]` 가 `k > $N_{\text{SSB}}^{\text{QCL}}$` 가 되고, WA-95-UNKNOWN-001 과 #95bis 에 같은 글로 다시 실린 WA-95bis-UNKNOWN-002 는 ProgID 가 빈 OLE 개체 둘이 `DFN=⌊0.1×(Tcurrent−Tref)⌋mod 1024` · `SubframeNumber=⌊(Tcurrent−Tref)⌋mod 10` 이 된다. 수식이 아주 적다고 이 필드를 빼면 세 결정의 수식이 그래프에서 표지만 남는다.

> 주의: 본문의 TDoc 번호는 공용 규칙(`scripts/tsg/RAN/formal/common/decision_marks.py` 의 `tdoc_number`)으로 읽는다. 하이픈 뒤에 공백이 끼거나(`R2- 2313021`, `AGR-124-7.3.1-003`) 유니코드 하이픈을 쓴 꼴도 잡고, 하이픈이 없는 꼴은 앞뒤가 글자·숫자가 아닐 때만 잡는다. 잡은 번호는 `R2-2313021` 꼴로 바꿔 저장한다. 엄격한 꼴만 읽던 때와 견주면 결정 참조가 1건 늘었고 줄어든 것은 없다.

> 주의: 의제 번호 아래 소제목이 의제 Heading 보다 높은 수준으로 적히거나 글자 없는 Heading 문단이 있으면, 절 스택에 부모가 없어 그 절이 UNKNOWN 이 되고 그 아래 결정이 의제를 잃는다. `report-parser/agenda_matcher.py` 의 `inherit_unnumbered` 는 앞 의제 P 와 뒤 의제 N 이 같은 의제 안에서 앞으로 이어질 때(N 이 P 의 하위이거나, P 와 부모가 같은 다음 번호)만 그 절에 P 를 준다. 번호가 거꾸로 가거나 뒤에 번호가 없는 자리(회의 요약을 다시 싣는 절 · 부록)와 최상위 번호 사이(11 → 12)는 새 의제일 수 있어 UNKNOWN 으로 둔다. 부록 범위 규칙을 적용하기 전 RAN2 대조에서 이 규칙으로 바뀐 절 · 결정은 없었다. 당시 남은 UNKNOWN 결정 41건은 모두 회의 요약을 다시 싣는 절(「Summary of the LTE Break-Out session …」 20 · 「Summary of Agreements from RAN2#95bis」 14 · 「Summary of Agreements on Rel-13」 4 · 「Summary of Agreements from RAN2#95」 2 · 「SUMMARY」 1)에 있어 UNKNOWN 으로 보존했다. 부록 범위 규칙을 적용한 뒤의 수와 원인은 [README](README.md#주요-수치)를 따른다.

## Resolution ID 명명 규칙

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| 요소 | 설명 | 예시 |
|------|------|------|
| `TYPE` | Resolution 유형 | `AGR`, `CON`, `WA` |
| `MEETING` | 회의 번호 | `93`, `117`, `101bis` |
| `AGENDA` | Agenda Item 번호 | `5.1`, `8.11` |
| `SEQ` | 순번 (3자리) | `001`, `002` |

**예시**: `AGR-117-8.11-001` = RAN2#117 회의, Agenda 8.11의 첫 번째 Agreement

## 출력 파일

| 파일 | 인스턴스 수 | 용량 |
|------|-------------|------|
| `resolutions_agreements.jsonld` | 5,026 | 4,798.5 KB |
| `resolutions_conclusions.jsonld` | 23 | 16.6 KB |
| `resolutions_working_assumptions.jsonld` | 322 | 198.8 KB |
| `tables.jsonld` | 57 | 17.6 KB |
| `figures.jsonld` | 71 | 19.2 KB |
| **총계** | **5,499** | **~4.9 MB** |

## 그림 파일과 회의별 저장

캡션 경로에서 여러 DOCX 부품이 같은 그림에 속하면 기존 Figure ID와 대표 파일 경로를 유지하고, 나머지 부품을 추가 파일로 저장한다. 파싱 결과 JSON의 `more_file_paths` 목록은 JSON-LD의 `moreFilePaths`와 Neo4j Figure의 같은 이름 속성으로 전달한다. 대표 경로는 기존 `file_path`·`filePath`를 사용한다. 추가 부품이 없는 그림은 기존 필드만으로 읽을 수 있으며, 캡션 없는 그림을 부품별 Figure로 나누는 규칙도 유지한다. DOCX의 미디어 부품과 그림 XML을 보존하는 기능이며, 화면에 표시할 때는 각 파일 형식에 맞는 도구를 사용한다.

`01_parse_all.py`는 회의 하나의 파싱 결과 JSON과 표·그림 파일을 임시 디렉토리에 완성한 뒤 해당 회의의 기존 산출물과 교체한다. 파싱·직렬화 중 오류가 나면 기존 파일을 유지하고, 교체 중 오류가 나면 이전 파일로 복구한다. 복구 작업 자체가 실패하면 `GenerationRecoveryError`에 표시된 임시 디렉토리를 남기므로, 그 경로의 파일을 확인한 뒤 재실행한다. 추가 그림 경로도 임시 위치에서 최종 저장 위치로 바꿔 기록한다.

파일 교체는 순서대로 이루어지므로 같은 회의의 산출물을 읽는 작업과 재파싱을 동시에 실행하지 않는다. 프로세스 강제 종료 후에는 JSON과 첨부 파일이 같은 실행의 산출물인지 확인한다. 이후 JSON-LD 생성과 Neo4j 적재는 별도 단계로 수행한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py` | 메인 파싱 파이프라인 (오케스트레이터) |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/report_parser.py` | 보고서 구조 파싱 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/toc_parser.py` | TOC → Agenda 매핑 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/agenda_matcher.py` | Agenda Item 매칭 — 제목에 명시된 번호를 먼저 쓰고, 번호가 없는 제목만 목차 제목과 대조 |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | 의제 번호 문법(5 WG 공용). 목차 줄 · 제목 · 문단 머리가 함께 쓴다. 번호 뒤 점(`2.\tGeneral`)과 마지막 마디 소문자(`11.4.6a`)를 받고, 범위(`4-5`) · 나열(`8.11, 8.12`)은 받지 않는다. 번호 뒤 점을 못 읽어 의제 대응에서 빠지던 목차 줄: RAN2 13건 |
| `scripts/tsg/RAN/formal/common/docx_text.py` | 문단 · 칸 글 읽기(5 WG 공용). 블록 `w:sdt` 안 문단까지 본문 순서로 읽고(`body_paragraphs`), 변경 추적은 삽입을 살리고 삭제를 버린다(`final_text`). 표 · 그림 추출기도 같은 순회(`iter_blocks`)를 쓴다. 글 부품은 `doc_fields` 가 손질한 것을 읽고, 기호 글꼴 글자(`w:sym` · 기호 글꼴로 친 글 조각 · 수식 글)는 `symbol_fonts` 로 그려지는 글자로 바꾼다. 필드 명령 자리(`begin` 에서 `separate` 까지)의 글 · 수식 · 그림은 Word 가 그리지 않으므로 읽지 않고, .doc 호환 `QUOTE` 수식은 짝인 수식 그림 자리에서 한 번만 읽는다(`_field_view`) |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | 필드 보정(5 WG 공용). 본문 · 각주 · 미주 부품에서 LibreOffice 가 .doc 을 바꾸며 다시 계산한 필드 결과를 같은 폴더 .doc 원본의 값으로 되돌리고, 글상자로 바뀐 .doc 의 틀을 본문 자리로 옮긴다. 결과 영역에 잘못 포함된 필드 명령문, 'Error! Reference source not found.' 같은 필드 오류 글, 숨김 글자 속성(vanish)의 글을 뺀다 |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | 기호 글꼴(Symbol · Webdings · Wingdings · Wingdings 2 · Wingdings 3) 글자를 유니코드로 읽는다(5 WG 공용). run 의 `w:rFonts` 칸으로 글자를 그리는 글꼴을 정하고, 자리 번호를 대응표로 바꾼다(`10 ´ P` → `10 × P`). 글꼴 표(`word/fontTable.xml`)에서 대응표 없는 글꼴의 대체 이름(`w:altName`)이 대응표 있는 기호 글꼴이면 그 글꼴로 읽는다(`font_aliases`). 대응표 출처는 모듈 머리말에 적었다 |
| `scripts/tsg/RAN/formal/common/caption.py` | 표 · 그림 제목(`Table 8.1-1: …`) 문법(5 WG 공용). 제목 문단 안 줄바꿈(`w:br`)을 넘어 제목 끝까지 읽고 공백을 한 칸으로 편다. 문단 자신의 글이 비어 있을 때만 첫 글상자 문단을 제목으로 본다. 제목 번호는 Tdoc 캡션과 같은 단 문법으로 읽어 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자를 받는다(아래 주의) |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | 회의별 JSON과 표·그림을 임시 디렉토리에서 준비해 교체하고, 실행 중 교체 오류가 나면 이전 파일로 복구한다(5 WG 공용). 성공한 재파싱은 해당 회의의 첨부 폴더를 통째로 교체하므로 이전 순번의 파일이 남지 않는다 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/decision_extractor.py` | Resolution 추출 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/table_extractor.py` | Table 추출. 칸 안 OMML 수식은 LaTeX 로 바꿔 `equations` 에 담는다 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/figure_extractor.py` | Figure 추출 (캡션 기반 + 본문의 그림 단위 전부) |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/annex.py` | 범위 밖 부록(Annex) 블록 찾기(`annex_blocks`). 표 · 그림은 범위 밖 부록 블록에서 뽑지 않고, 브레이크아웃 세션 부록은 본문으로 읽는다 |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/models.py` | 데이터 모델 |

> 기호 글꼴 판독과 기존 코퍼스 검증 기록은 [공용 기호 글꼴 계약](../../../../build/standards/extraction_policy.md#shared-symbol-fonts)에 모아 둔다. 이 WG의 수식·캡션·원본 문서별 관측은 이 문서에 보존한다.

> 주의: 회의록 표 · 그림 제목의 번호(`caption.TABLE` · `caption.FIGURE`)는 Tdoc 캡션과 같은 단 문법으로 읽는다. 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자도 번호에 든다(`Table 6.1.1-x` · `Table A.3-1` · `Table 7.3.1.1.2-5E` · `Table X.12` · `Figure E-1`). 숫자와 `.` · `-` 만 받던 문법은 RAN1#111 의 `Table 6.1.1-x: BS energy savings by simplified SSB` 를 번호 `6.1.1` 과 제목 `x: BS energy savings by simplified SSB` 로 갈랐다. 번호 뒤 빈칸 낀 줄표는 번호와 제목을 가르는 부호로 본다(RAN1#91 `Table 1 - 4-bit CQI Table for 256 - QAM` 의 번호는 `1`). 5 WG Final Report 280개에서 `Table` · `Figure` 로 시작하는 문단 1,846개 가운데 이 문법으로 번호가 달라지는 문단은 292개(RAN1 227 · RAN2 4 · RAN3 4 · RAN4 47 · RAN5 10)다. RAN2 의 4개는 RAN2#93~96 의 `Figure E-1` 이다. 표 앞 세 문단 안에 제목이 있으면 표는 휴리스틱 없이 들어가므로(`table_extractor._detect_caption`), 번호를 새로 얻은 제목 아래 표가 새로 잡히면 그 뒤 표의 순번 ID(`TBL-{회의}-{SEQ}`)가 하나씩 밀린다. 번호가 바뀐 표는 파일 이름 꼬리(번호의 `.` 를 `-` 로 바꾼 것)도 바뀐다. 표본으로 다시 파싱한 RAN2#93 은 표 · 그림 산출이 같았다. 자리표 뒤 꼬리는 받지 못한다(RAN4#82bis `Table x.y-z: Transmission bandwidth configuration …` 의 번호는 `x.y`). 번호 뒤 글로 본문 문장을 가르지 않으므로 문장 꼴 문단도 번호를 얻는다(RAN5#100 `Table B.2-1 is the only table in Section …`). 번호 뒤 구분 부호가 없는 그림 제목(RAN1#114bis `Figure X An example of the CSI compression inference procedure.`)은 그림 제목으로 읽지 않는다.

> 주의: 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표는 기술 표가 아니다(`table_extractor._is_tdoc_header`, 5 WG 같은 규칙). 회의록 첫머리의 자기 머리 칸이라 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 캡션 없는 표의 행 · 열 · 숫자 조건을 모두 넘는다. RAN5#111 Final Report 의 첫 표가 이렇게 `TBL-111-001` 로 잡혔다. 캡션이 붙은 표는 이 판정을 거치지 않는다. RAN1~4 의 지금 결과에서 이 규칙으로 빠지는 표는 없다(RAN1 1,518 · RAN2 55 · RAN3 24 · RAN4 1,487개를 다시 재었다).

## 파일 위치

```text
ontology/
├── input/tsg/RAN/formal/meetings/RAN2/Final_Report/  # 입력: 61개 DOCX
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN2/                          # Parsed Reports (61개 보고서 JSON + `_summary_report.json`)
    ├── tables/RAN2/                                  # 추출된 Table HTML
    ├── figures/RAN2/                                 # 추출된 Figure 이미지
    └── instances/phase-2/RAN2/                       # JSON-LD Instances (5파일)
```

> 주의: 표 · 그림은 RAN1 과 같은 규칙으로 뽑는다. 범위 밖 부록(Annex) 블록은 읽지 않고, 브레이크아웃 세션 부록만 본문으로 읽는다(`annex.annex_blocks`). 그림은 `Figure N:` 제목 문단 바로 앞 요소(본문 · 표 칸)의 그림과, 캡션 경로가 잡지 않은 본문의 그림 단위 전부(`docx_figures.report_units`: DrawingML 그림 · VML 그림 · 수식이 아닌 OLE 개체(Visio 등) · 도형 묶음 · 그리기 캔버스 · SmartArt · chartex, 표 칸 · 글상자 안 단위 포함)를 잡는다. 크기 하한은 없다. 크기 하한(50KB)으로 고르면 캡션 없는 작은 그림과 VML 그림 · OLE 개체 · 도형 묶음 · 표 칸 안 그림이 모두 빠진다. 하한이 막으려던 3GPP 로고는 표지 경계(`docx_figures.cover_end`) 앞 단위를 빼서 거르고, 수식 그림 · 수식 OLE 는 단위 판정에서 그림이 아니다. 그림 없이 DrawingML 차트를 그린 단위는 그림으로 세지 않는다. 캡션이 없는 단위는 부품마다 Figure 하나를 둔다. 실측: 그림 71건(제목 6 · 구조 65, 19개 보고서: 109-e 3 · 112-e 12 · 113bis-e 1 · 117-e 1 · 119bis-e 1 · 120 2 · 121bis-e 7 · 122 2 · 123 3 · 123bis 2 · 124 2 · 127 1 · 128 5 · 129 1 · 129bis 8 · 130 3 · 131bis 6 · 132 8 · 133bis 3, 제목 그림은 123 3 · 133bis 3), 파일은 `figures/RAN2/RAN2_{회의}/FIG-{회의}-{SEQ}.{확장자}`(png 34 · emf 37). 결정에 이어진 그림은 15건(결정 7개, 109-e 3 · 128 1 · 129bis 7 · 131bis 2 · 132 2)이다. 표는 57건(32개 회의)이다. 표 칸 안 OMML 수식은 LaTeX 로 바꿔 표의 `equations` 에 담는다(117-e 표 2개, 10식 · 8식). 결정 본문 수식은 위 주의에 적은 세 결정에만 있다. 결정과 표 · 그림을 잇는 규칙은 아래 주의에 적었다. 경로 칸(`filePath`)은 저장소 루트 기준 상대경로다(`models.repo_relative`).

> 주의: 결정과 표 · 그림은 결정 본문이 차지한 블록 범위로 잇는다. 파서는 결정마다 `body_blocks`(표지 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`, 번호는 표 · 그림의 `paragraph_index` 와 같은 `docx_text.iter_blocks` 블록 번호)를 싣고, `01_parse_all._embedded_in_decision` 은 `paragraph_index` 가 그 범위 안에 놓인 객체만 `hasTable` · `hasFigure` 로 잇는다. 범위 안의 표는 `decision_extractor._extract_content` 가 결정 본문으로 읽는 바로 그 표다. 결정 글에 적힌 `Table N` · `Figure N` 번호를 같은 회의 객체의 제목 번호에 대던 규칙은 쓰지 않는다. 결정 글의 번호는 대개 다른 Tdoc 이나 TS 의 표 · 그림을 가리키고(`Figure 2 of R2-2109483`), 같은 번호의 표가 여럿이면 잇지 않았으므로 그 규칙의 산출은 `hasTable` 0 · `hasFigure` 0 이었다. `body_blocks` 칸이 없는 parsed JSON 으로 JSON-LD 를 지으면 멈추므로 그 회의를 먼저 다시 파싱한다. 값이 null 이면(본문 블록 표를 만들지 못한 문서) 잇지 않는다.

> 주의: 결정을 1행 표 상자에 적은 회의록이 있다. 칸 첫 줄이 `Agreements:` 이고 그 아래 합의 항목이 이어진다. 문단 흐름은 본문 문단만 표지로 읽어 이 결정을 놓쳤다. 추출기는 어느 결정 본문에도 들지 않은 표마다 칸 문단을 본문 문단과 같은 표지 규칙(`decision_marks.decision_spans`)으로 따로 읽는다(`decision_boxes.box_marks`, 5 WG 공용). 칸 하나가 통째로 Tdoc 번호이거나 회의 이름인 행(Tdoc · LS 목록, 회의별 작업 계획표)은 읽지 않고, 범위 밖 부록(아래 「주의」)의 표도 읽지 않는다. 의제는 표 앞 마지막 본문 문단으로 정하고, `body_blocks` 는 그 표 블록 하나다. RAN2#100 의 `AGR-100-10.3.1.3-001`(Reserved LCID 처리)이 본문 블록 4906 의 1행 표에서 나온다(`body_blocks` `[4906, 4907)`). 지금 산출에서 표 상자 결정(`body_blocks` 가 표 블록 하나인 결정)은 56개 보고서의 539개(합의 498 · 작업 가정 37 · 결론 4)다.

> 주의: 결정은 범위 밖 부록에서 읽지 않는다. 부록 머리(`annex.is_annex_heading`)를 만날 때마다 그 부록이 본문인지 다시 정한다(`decision_extractor.py` 의 `in_annex = not annex_is_body(text)`). 브레이크아웃 세션 부록(`Annex G: LTE Breakout session: …` 꼴, RAN2#93 ~ #96)은 같은 회의의 병렬 세션 회의록이라 본문으로 읽고, 그 밖의 부록은 다음 부록 머리까지 문단 흐름도 표 상자도 읽지 않는다(`self._annex_paras`). 이 규칙으로 빠진 결정 253개(결론 193 · 합의 47 · 작업 가정 13)를 원문과 대 보면, 결론 192개는 `Annex F: RAN WG2 meeting #9x post processing` 에 적힌 회의 뒤 이메일 논의 결과("Email discussion was kicked off by …")이고(#93 45 · #93bis 30 · #94 40 · #95 44 · #95bis 33), Spec 이 Phase-2 범위 밖으로 둔 부록이다. 남은 결론 1개와 합의 40개 · 작업 가정 13개는 같은 글이 지금 산출의 다른 결정에 그대로 있다(번호만 바뀐 것이거나 같은 회의의 되풀이). 합의 7개(AGR-94-UNKNOWN-003, AGR-96-UNKNOWN-001 · 002 · 003 · 004 · 006 · 007)는 요약 절에 다시 실린 결정이었다. 그 항목 줄은 지금 산출의 다른 결정에 있고, #96 V2X · V2V 요약 항목 둘만 본문 원문이 Agreement 표지 없는 `=>` 결과 줄이라 결정으로 읽히지 않는다(`README.md` 의 알려진 한계). 다시 파싱한 뒤 비교의 "빠짐"은 번호로 맞춘 결과라 번호가 바뀐 결정도 빠짐과 더해짐으로 잡힌다. 글로 지금 산출과 대 봐야 실제로 빠진 것인지 안다. 의제가 UNKNOWN 인 결정은 지금 15개이고, 모두 브레이크아웃 세션 부록 안의 안건 번호 없는 요약 절에 있다(`README.md` 의 주요 수치).

## 실행 방법

```bash
# 전체 파싱
python scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py

# 특정 미팅만 파싱
python scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py --meetings RAN2#132 RAN2#101bis
```

## RAN2 특이 사항

### 초기 파싱의 Conclusion 분포

보고서 58개로 처음 파싱했을 때 RAN2 Conclusion 총합은 **171건** (Spec P2-V02)이었다: 정식 `[Conclusion]` 패턴 8건 + 초기 미팅(#93~#95bis) inline 163건. 당시 정식 `[Conclusion]` 패턴은 초기 미팅에 집중되어 있었다. 이후 부록 범위 규칙을 적용한 현황과 분포는 [README](README.md#주요-수치)를 따른다.

### bis 미팅 처리

61개 미팅 중 19개가 bis 미팅. 파일명에서 미팅 번호를 추출할 때 `bis` 접미사를 정규화하여 처리 (예: `RAN2#101bis`).

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-31 | 초기 파싱 완료 (3,773 Resolutions, 138 Tables) |
| 2026-03-31 | JSON-LD 생성 완료 (4파일, 3,728 인스턴스) |
