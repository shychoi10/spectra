# Step-1: Report Parsing & JSON-LD Generation

## 개요

RAN5 Final Report (DOCX, 37개)를 파싱하여 Conclusion, Embedded Table · Figure, discussionText를 추출하고 JSON-LD 형식으로 변환한다.

이 문서의 완료 상태와 건수는 기존 37개 보고서 파싱 기록에 대응한다. 실행할 때는 선택한 입력과 새로 생성한 요약·JSON-LD를 함께 확인한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Final Report 파싱 | ✅ 완료 |
| 1-2 | Conclusion 추출 | ✅ 완료 |
| 1-3 | Embedded Table 추출 | ✅ 완료 |
| 1-3b | Embedded Figure 추출 | ✅ 완료 (산출 0, 아래 주의) |
| 1-4 | discussionText 추출 (RAN5 고유) | ✅ 완료 |
| 1-5 | JSON-LD 인스턴스 생성 | ✅ 완료 |

## 파이프라인

```
Final Reports (DOCX, 37개)
RAN5#76 ~ RAN5#112 (bis 없음)
        │
        ▼
┌─────────────────────────────────────┐
│  1. TOC → Agenda Mapping            │
│     - Heading 1~8 + TOC1~8         │  ← RAN5 (표준 스타일만)
│  2. Section Building                │
│  3. Decision Extraction             │
│     - Conclusion만 (Agreement 0)   │  ← RAN5 고유
│  4. Embedded Table Extraction       │
│     Embedded Figure Extraction      │
│  5. discussionText 추출             │  ← RAN5 고유
│     - 50자 초과 토의 텍스트      │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (01_parse_all.py)     │
│  - Conclusions                      │
│  - Tables                           │
│  - Figures                          │
│  - Discussions (RAN5 고유)          │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (11,813개, 4파일)
```

## RAN5 Final Report 파싱 특성

Final Report 37건을 전수 스캔한 결과 다음과 같은 RAN5 특성이 확인되었다:

| 항목 | 값 | 근거 |
|------|----|------|
| Resolution 하위 타입 | Conclusion만 (87건) | Agreement/WorkingAssumption 0건 (전수 스캔 확인) |
| Conclusion 수 | 87 | 실측 |
| Table 수 | 0 | 부록 앞에 캡션 표 · 기술 표가 없다(아래 주의) |
| Figure 수 | 0 | 표지 뒤 그림 단위가 모두 부록에 있다(아래 주의, Spec 부록 A [P2-V07]) |
| discussionText | 11,726 | RAN5 Final Report는 Tdoc별 토의 본문을 inline으로 기재, 이를 50자 초과 필터로 추출 |
| TDoc 참조 패턴 | `R5-\d{6}` (6자리) | 본문 내 Tdoc 참조 인식용. 느슨한 꼴도 읽는다(아래 주의) |
| 미팅 범위 | RAN5#76 ~ RAN5#112 (37개) | bis 미팅 없음 |
| Heading 스타일 | Heading 1~8, TOC1~8 | 별도 35건 스타일 점검에서 커스텀 0건. 아래 「Heading 표준 스타일」 참조 |

> 주의: 본문의 Tdoc 번호와 Tdoc 머리 줄은 공용 규칙(`scripts/tsg/RAN/formal/common/decision_marks.py` 의 `tdoc_number`)으로 읽는다. 하이픈 뒤에 공백이 끼거나 유니코드 하이픈을 쓴 꼴도 잡고, 하이픈이 없는 꼴(`R5252827`, RAN5#107)은 앞뒤가 글자·숫자가 아닐 때만 잡으며, 잡은 번호는 `R5-252827` 꼴로 바꿔 저장한다. 지금 RAN5 Final Report 37건에서는 이 규칙으로 바뀐 결론이 없다.

> 주의: 의제 번호 아래 소제목이 의제 Heading 보다 높은 수준으로 적히거나 글자 없는 Heading 문단이 있으면, 절 스택에 부모가 없어 그 절이 UNKNOWN 이 되고 그 아래 결정이 의제를 잃는다. `report-parser/agenda_matcher.py` 의 `inherit_unnumbered` 는 앞 의제 P 와 뒤 의제 N 이 같은 의제 안에서 앞으로 이어질 때(N 이 P 의 하위이거나, P 와 부모가 같은 다음 번호)만 그 절에 P 를 준다. 번호가 거꾸로 가거나 뒤에 번호가 없는 자리(회의 요약을 다시 싣는 절 · 부록)와 최상위 번호 사이(11 → 12)는 새 의제일 수 있어 UNKNOWN 으로 둔다. RAN5 에서는 글자 없는 Heading 문단 절 1,600개가 의제를 얻어 UNKNOWN 절이 2,605 → 1,005 로 줄었다. 결정 · 논의의 의제는 바뀌지 않았다.

## ID 명명 규칙

### Conclusion

```
CON-{MEETING}-{AGENDA}-{SEQ}
```

| 요소 | 예시 |
|------|------|
| `MEETING` | `81`, `99`, `110` |
| `AGENDA` | `6.5.9.14`, `7.2.3` |
| `SEQ` | `001`, `002` (3자리) |

**예시**: `CON-81-7.2.3-001` = RAN5#81, Agenda 7.2.3 첫 번째 Conclusion

### Table

```
TBL-{MEETING}-{SEQ}
```

**예시**: `TBL-81-001` = RAN5#81 첫 번째 Table

## 출력 파일

| 파일 | 인스턴스 수 |
|------|-------------|
| `resolutions_conclusions.jsonld` | 87 |
| `tables.jsonld` | 0 |
| `figures.jsonld` | 0 |
| `discussions.jsonld` | 11,726 |
| **총계** | **11,813** |

## 그림 파일과 회의별 저장

캡션 경로에서 여러 DOCX 부품이 같은 그림에 속하면 기존 Figure ID와 대표 파일 경로를 유지하고, 나머지 부품을 추가 파일로 저장한다. 파싱 결과 JSON의 `more_file_paths` 목록은 JSON-LD의 `moreFilePaths`와 Neo4j Figure의 같은 이름 속성으로 전달한다. 대표 경로는 기존 `file_path`·`filePath`를 사용한다. 추가 부품이 없는 그림은 기존 필드만으로 읽을 수 있으며, 캡션 없는 그림을 부품별 Figure로 나누는 규칙도 유지한다. DOCX의 미디어 부품과 그림 XML을 보존하는 기능이며, 화면에 표시할 때는 각 파일 형식에 맞는 도구를 사용한다.

`01_parse_all.py`는 회의 하나의 파싱 결과 JSON과 표·그림 파일을 임시 디렉토리에 완성한 뒤 해당 회의의 기존 산출물과 교체한다. 파싱·직렬화 중 오류가 나면 기존 파일을 유지하고, 교체 중 오류가 나면 이전 파일로 복구한다. 복구 작업 자체가 실패하면 `GenerationRecoveryError`에 표시된 임시 디렉토리를 남기므로, 그 경로의 파일을 확인한 뒤 재실행한다. 추가 그림 경로도 임시 위치에서 최종 저장 위치로 바꿔 기록한다.

파일 교체는 순서대로 이루어지므로 같은 회의의 산출물을 읽는 작업과 재파싱을 동시에 실행하지 않는다. 프로세스 강제 종료 후에는 JSON과 첨부 파일이 같은 실행의 산출물인지 확인한다. 이후 JSON-LD 생성과 Neo4j 적재는 별도 단계로 수행한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py` | 메인 오케스트레이터 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/report_parser.py` | 보고서 구조 파싱 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/toc_parser.py` | TOC → Agenda 매핑 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/agenda_matcher.py` | Agenda Item 매칭 — 제목에 명시된 번호를 먼저 쓰고, 번호가 없는 제목만 목차 제목과 대조 |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | 의제 번호 문법(5 WG 공용). 목차 줄 · 제목 · 문단 머리가 함께 쓴다. 번호 뒤 점(`2.\tGeneral`)과 마지막 마디 소문자(`11.4.6a`)를 받고, 범위(`4-5`) · 나열(`8.11, 8.12`)은 받지 않는다. 번호 뒤 점을 못 읽어 의제 대응에서 빠지던 목차 줄: RAN5 16건 |
| `scripts/tsg/RAN/formal/common/docx_text.py` | 문단 · 칸 글 읽기(5 WG 공용). 블록 `w:sdt` 안 문단까지 본문 순서로 읽고(`body_paragraphs`), 변경 추적은 삽입을 살리고 삭제를 버린다(`final_text`). 표 추출기도 같은 순회(`iter_blocks`)를 쓴다. 글 부품은 `doc_fields` 가 손질한 것을 읽고, 기호 글꼴 글자(`w:sym` · 기호 글꼴로 친 글 조각 · 수식 글)는 `symbol_fonts` 로 그려지는 글자로 바꾼다. 필드 명령 자리(`begin` 에서 `separate` 까지)의 글 · 수식 · 그림은 Word 가 그리지 않으므로 읽지 않고, .doc 호환 `QUOTE` 수식은 짝인 수식 그림 자리에서 한 번만 읽는다(`_field_view`) |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | 필드 보정(5 WG 공용). 본문 · 각주 · 미주 부품에서 LibreOffice 가 .doc 을 바꾸며 다시 계산한 필드 결과를 같은 폴더 .doc 원본의 값으로 되돌리고, 글상자로 바뀐 .doc 의 틀을 본문 자리로 옮긴다. 결과 영역에 잘못 포함된 필드 명령문, 'Error! Reference source not found.' 같은 필드 오류 글, 숨김 글자 속성(vanish)의 글을 뺀다 |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | 기호 글꼴(Symbol · Webdings · Wingdings · Wingdings 2 · Wingdings 3) 글자를 유니코드로 읽는다(5 WG 공용). run 의 `w:rFonts` 칸으로 글자를 그리는 글꼴을 정하고, 자리 번호를 대응표로 바꾼다(`10 ´ P` → `10 × P`). 글꼴 표(`word/fontTable.xml`)에서 대응표 없는 글꼴의 대체 이름(`w:altName`)이 대응표 있는 기호 글꼴이면 그 글꼴로 읽는다(`font_aliases`). 대응표 출처는 모듈 머리말에 적었다 |
| `scripts/tsg/RAN/formal/common/caption.py` | 표 · 그림 제목(`Table 8.1-1: …`) 문법(5 WG 공용). 제목 문단 안 줄바꿈(`w:br`)을 넘어 제목 끝까지 읽고 공백을 한 칸으로 편다. 문단 자신의 글이 비어 있을 때만 첫 글상자 문단을 제목으로 본다. 제목 번호는 Tdoc 캡션과 같은 단 문법으로 읽어 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자를 받는다(아래 주의) |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | 회의별 JSON과 표·그림을 임시 디렉토리에서 준비해 교체하고, 실행 중 교체 오류가 나면 이전 파일로 복구한다(5 WG 공용). 성공한 재파싱은 해당 회의의 첨부 폴더를 통째로 교체하므로 이전 순번의 파일이 남지 않는다 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/decision_extractor.py` | Conclusion 추출 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/table_extractor.py` | Table 추출 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/figure_extractor.py` | Figure 추출. 캡션 경로와 캡션 없는 그림 단위 경로를 함께 쓴다 |
| `scripts/tsg/RAN/formal/common/docx_figures.py` | 그림 단위 문법(5 WG 공용). 그림 단위 목록(`report_units`)과 표지 경계(`cover_end`)를 준다 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/models.py` | 데이터 모델 |

> 기호 글꼴 판독과 기존 코퍼스 검증 기록은 [공용 기호 글꼴 계약](../../../../build/standards/extraction_policy.md#shared-symbol-fonts)에 모아 둔다. 이 WG의 수식·캡션·원본 문서별 관측은 이 문서에 보존한다.

> 주의: 회의록 표 · 그림 제목의 번호(`caption.TABLE` · `caption.FIGURE`)는 Tdoc 캡션과 같은 단 문법으로 읽는다. 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자도 번호에 든다(`Table 6.1.1-x` · `Table A.3-1` · `Table 7.3.1.1.2-5E` · `Table X.12` · `Figure E-1`). 숫자와 `.` · `-` 만 받던 문법은 RAN1#111 의 `Table 6.1.1-x` 뒤에 붙은 에너지 절감 제목에서 번호를 `6.1.1` 로 읽고, `x:` 를 제목 앞에 잘못 붙였다. 번호 뒤 빈칸 낀 줄표는 번호와 제목을 가르는 부호로 본다(RAN1#91 에서 256-QAM용 CQI 표 제목에 이 구분 부호를 써도 번호는 `1`). 5 WG Final Report 280개에서 `Table` · `Figure` 로 시작하는 문단 1,846개 가운데 이 문법으로 번호가 달라지는 문단은 292개(RAN1 227 · RAN2 4 · RAN3 4 · RAN4 47 · RAN5 10)다. RAN5 의 10개는 모두 표다(`Table 7.3A.0.4-1` · `Table 5.5F-1` 등). `Table 7.3A.1_1.5-1` 처럼 `_` 가 든 번호는 파일 이름 꼬리에도 `_` 가 남는다. 표 앞 세 문단 안에 제목이 있으면 표는 휴리스틱 없이 들어가므로(`table_extractor._detect_caption`), 번호를 새로 얻은 제목 아래 표가 새로 잡히면 그 뒤 표의 순번 ID(`TBL-{회의}-{SEQ}`)가 하나씩 밀린다. 번호가 바뀐 표는 파일 이름 꼬리(번호의 `.` 를 `-` 로 바꾼 것)도 바뀐다. 표본으로 다시 파싱한 RAN5#76 · 78 · 82 · 96 은 표가 0개로 같았다. 자리표 뒤 꼬리는 받지 못한다(RAN4#82bis 의 전송 대역폭 표 제목에 붙은 `Table x.y-z` 를 `x.y` 로 읽는다). 번호 뒤 글로 본문 문장을 가르지 않으므로 문장 꼴 문단도 번호를 얻는다(RAN5#100 에서 `Table B.2-1` 을 본문의 유일한 표라고 소개하는 문장). 번호 뒤 구분 부호가 없는 그림 제목(RAN1#114bis 의 CSI 압축 추론 예시 그림 제목은 `Figure X` 뒤에 구분 부호가 없다)은 그림 제목으로 읽지 않는다.

> 주의: 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표는 기술 표가 아니다(`table_extractor._is_tdoc_header`). 회의록 첫머리의 자기 머리 칸이라 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 캡션 없는 표의 행 · 열 · 숫자 조건을 모두 넘는다. RAN5#111 Final Report 의 첫 표가 이렇게 `TBL-111-001` 로 잡혔다. 캡션이 붙은 표는 이 판정을 거치지 않는다. RAN5 의 앞 결과에 있던 표 52개는 부록의 참석자 · WI 목록 · 일정표였고, 지금은 부록 시작(`annex.block_annex_start`) 뒤의 표를 보지 않으므로 이 판정과 함께 RAN5 의 채택 표는 0개다.

## 실행 방법

```bash
# 전체 파싱 (37개 미팅)
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py

# 특정 미팅만
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py --meetings RAN5#81 RAN5#99
```

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN5/Final_Report/  # 입력: 37개 DOCX
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN5/                          # Parsed Reports (37개 JSON)
    ├── tables/RAN5/                                  # 추출된 Table HTML
    ├── figures/RAN5/                                 # 추출된 Figure 파일 (RAN5_{회의}/FIG-{회의}-{SEQ}.*)
    └── instances/phase-2/RAN5/                       # JSON-LD Instances (4파일)
```

> 주의: 그림은 RAN1 · RAN2 · RAN4 와 같은 규칙으로 뽑는다. 모든 RAN WG 에서 그림 · 표 · 수식을 남기고 원문까지 추적할 수 있어야 하고, 그 기준은 RAN1 이다. 예전 규칙(부록 앞 본문의 `w:drawing` 그림 가운데 `Figure N` 제목이 붙었거나 50KB 이상인 것만 그림으로 친다)은 최상위 `w:drawing` 만 세어 OLE · VML 로 실린 그림을 놓쳤다(RAN3#126 본문의 Visio OLE 그림이 그 예다). RAN5 에서도 예전 규칙으로 센 그림은 0 이었고, 50KB 이상 그림 참조는 모두 같은 그림 하나(해시 1종)로 `w:object`(OLE) 안에 있었으며, 부록 앞 `w:drawing` 그림은 모두 50KB 미만이고 `Figure N` 제목이 없었다. 지금은 캡션 경로(`caption.FIGURE` 제목 문단 바로 앞 그림)와 공용 `docx_figures.report_units` 의 캡션 없는 그림 단위 경로를 함께 쓰고, 크기 하한을 두지 않는다. 그림 단위는 DrawingML · VML 그림, 수식이 아닌 OLE 객체(Word.Picture · Visio), 도형 묶음 · 캔버스 · SmartArt · 차트이고, 표 칸과 글상자 안 단위도 든다. 표지 구간(`docx_figures.cover_end` 앞, 3GPP 로고)과 부록 시작 블록(`annex.block_annex_start`)부터 뒤는 뺀다. 로고는 해시가 아니라 표지 경계로 뺀다(해시로 빼면 본문에 되풀이된 그림까지 지워진다). 차트 추출기가 없으므로 차트 단위도 Figure 로 남긴다. 캡션이 없는 그림 단위는 부품마다 Figure 하나를 두고, 부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 파일로 둔다. 파일은 `ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{회의}/FIG-{회의}-{SEQ}.*` 이고, 결론 본문 블록 범위(`body_blocks`) 안에 놓인 그림은 표와 같은 규칙으로 `hasFigure` 로 잇는다. RAN5 보고서에서 표지 뒤 그림 단위는 모두 부록 시작 블록부터 뒤에 있어 남는 그림이 없다(`figure_extractor.py` 의 주의). 부록까지 넓히려면 표 · 결정의 범위도 함께 정해야 한다. 수식은 OMML 0 · OLE 수식 객체 0 이라 클래스를 두지 않는다. 그림 수와 단위별 내역은 Spec 부록 A [P2-V07] 에 있다.

> 주의: 결정과 표는 결정 본문이 차지한 블록 범위로 잇는다. 파서는 결정마다 `body_blocks`(표지 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`, 번호는 표의 `paragraph_index` 와 같은 `docx_text.iter_blocks` 블록 번호)를 싣고, `01_parse_all._embedded_in_decision` 은 `paragraph_index` 가 그 범위 안에 놓인 표만 `hasTable` 로 잇는다. 범위 안의 표는 `decision_extractor._extract_content` 가 결정 본문으로 읽는 바로 그 표다. 결정 글에 적힌 `Table N` 번호를 같은 회의 표의 제목 번호에 대던 규칙은 쓰지 않는다. 결정 글의 번호는 대개 TS 나 다른 Tdoc 의 표를 가리키고, 그 규칙은 번호가 같은 표가 여럿이면 마지막 표 하나만 남겼으며, 산출은 `hasTable` 0 이었다. `body_blocks` 칸이 없는 parsed JSON 으로 JSON-LD 를 지으면 멈추므로 그 회의를 먼저 다시 파싱한다. 값이 null 이면(본문 블록 표를 만들지 못한 문서) 잇지 않는다.

> 주의: 결정을 1행 표 상자에 적은 회의록이 있다. 칸 첫 줄이 `Agreements:` 이고 그 아래 합의 항목이 이어진다. 문단 흐름은 본문 문단만 표지로 읽어 이 결정을 놓쳤다. 추출기는 어느 결정 본문에도 들지 않은 표마다 칸 문단을 본문 문단과 같은 표지 규칙(`decision_marks.decision_spans`)으로 따로 읽는다(`decision_boxes.box_marks`, 5 WG 공용). 칸 하나가 통째로 Tdoc 번호이거나 회의 이름인 행(Tdoc · LS 목록, 회의별 작업 계획표)은 읽지 않고, 부록 머리 뒤 표도 읽지 않는다. 의제는 표 앞 마지막 본문 문단으로 정하고, `body_blocks` 는 그 표 블록 하나다. RAN5 는 결론만 읽으므로 상자 안 표지도 `Conclusion` 만 받는다. 지금 산출에서 RAN5 의 표 상자 결정은 0개다.

> 주의: 산출에 남는 파일 경로 칸(보고서 `docx_path` · 표 `file_path`)은 저장소 뿌리 기준 상대경로다(`models.repo_relative`). 저장소를 다른 자리로 옮겨도 값이 맞고, 파일을 여는 쪽은 저장소 뿌리에 값을 이어 붙여 연다. 이 방식은 값이 예전의 절대경로여도 그대로 통한다. 뿌리 밖 경로(명령행으로 받은 바깥 출력 디렉토리 등)는 기준이 없으므로 받은 그대로 둔다.

## RAN5 특이 사항

### Conclusion Only

현행 RAN5 추출기는 공용 `decision_marks`가 판독한 `Conclusion` 표지를 Resolution으로 저장한다. Agreement·Working assumption 표지는 앞선 Conclusion 본문의 종료 경계로 사용하며, `Decision:` 처리 결과 칸과 구분한다. 현재 산출물은 Conclusion 87건, Agreement/WorkingAssumption 0건이다.

### discussionText (RAN5 고유)

각 Tdoc에 연관된 논의 텍스트를 추출. 50자 초과 토의 텍스트 11,726건 (JSON-LD 기준, 회의별로는 11,729건이고 여러 회의에서 다룬 같은 TDoc 은 가장 긴 글 1건만 남긴다). Tdoc 노드의 속성으로 적재 (별도 노드 아님).

### Heading 표준 스타일

별도 스타일 점검 기록은 보고서 35건에서 Heading 1~8 + TOC1~8 표준 Word 스타일을 확인하고 커스텀 스타일을 0건으로 기록했다. 위 파싱 집계의 37건과는 점검 범위가 다른 기록이므로, 원래 실행 입력을 확인해 비교한다.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-13 | 초기 파싱 완료 (83 Conclusions, 49 Tables, 43,677 Discussions) |
| 2026-04-13 | JSON-LD 생성 완료 (3파일, 43,809 인스턴스) |
