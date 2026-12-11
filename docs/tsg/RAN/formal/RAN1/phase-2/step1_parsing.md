# Step-1: Report Parsing & JSON-LD Generation

## 개요

Final Report (DOCX)를 파싱하여 Resolution, Role, Embedded Content(Figure/Table/Chart) 정보를 추출하고, 수식을 LaTeX로 변환한 뒤 JSON-LD 형식으로 변환한다.

## Stage

| Stage | 내용 | 상태 |
|----------|------|------|
| 1-1 | Final Report 파싱 | ✅ 완료 |
| 1-2 | Resolution/Role 추출 | ✅ 완료 |
| 1-3 | Embedded Content 추출 (Figure/Table/Chart) | ✅ 완료 |
| 1-4 | 수식 추출 (OMML → LaTeX) | ✅ 완료 |
| 1-5 | JSON-LD 인스턴스 생성 | ✅ 완료 |

## 파이프라인

```text
Final Reports (DOCX, 61개)
        │
        ▼
┌─────────────────────────────────────┐
│  1. TOC → Agenda Mapping            │
│  2. Section Building                │
│  3. Decision Extraction             │
│  4. Role Extraction                 │
│  5. Embedded Content Extraction     │
│     - Figure: 캡션 그림 · 그림 단위 │
│     - Table: HTML 테이블            │
│     - Chart: OOXML chart XML        │
│  6. Equation Conversion (OMML→LaTeX)│
│     - content: [EQUATION] 마커      │
│     - contentWithEquations: $LaTeX$  │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (01_generate_jsonld)  │
│  - Resolutions (3종)                │
│  - Roles (2종)                      │
│  - 역할 배치 근거                   │
│  - Embedded Content (3종)           │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (46,200개, 9파일)
```

## Resolution ID 명명 규칙

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| 요소 | 설명 | 예시 |
|------|------|------|
| `TYPE` | Resolution 유형 | `AGR`, `CON`, `WA` |
| `MEETING` | 회의 번호 | `100`, `112` |
| `AGENDA` | Agenda Item 번호 | `5.1`, `9.1.1` |
| `SEQ` | 순번 (3자리) | `001`, `002` |

**예시**: `AGR-112-7.2-001` = RAN1#112 회의, Agenda 7.2의 첫 번째 Agreement

ID는 처음 추출한 결정 발생의 안정적인 식별자다. 같은 원문 문단·본문 블록·결정 유형·대상을 다시 읽어 의제 배치만 교정할 때는 기존 ID를 유지하고 `resolutionBelongsTo`를 교정한다. 새 추출기는 `report_decision_identity.preserve_decision_ids`로 원문 발생을 대조한다.

## 등록 의제와 보고서 배치

Summary와 SessionNotes는 기존 Tdoc과 같은 문서 신원을 사용한다. `belongsTo`는 Phase-1 Tdoc-list의 주등록 의제를 따른다. 보고서에서 그 문서를 실제로 논의한 위치는 `reportedUnderAgenda`로 기록하며, 같은 문서가 다른 회의나 의제에서 다시 등장하는 경우 각 원문 발생을 보존한다. 역할 제목의 여러 주제 번호는 제목 그대로 유지한다.

보고서 배치는 실제 heading의 계층과 상위 문맥, 해당 제목의 TOC 계층을 함께 대조한다. 반복되는 제목은 같은 상위 의제 아래에서 구분한다. TOC에 상위 행만 빠진 경우에는 다음 동급·상위 heading 전의 실제 직계 자식들이 하나의 번호 부모를 가리킬 때 그 부모를 결속한다. 번호 없는 하위 주제는 근거가 확인된 enclosing agenda 범위로 표현한다.

배치별 `EvidenceAssertion`은 원문 SHA와 실제 heading·TOC·문서 발생 문단의 `EvidenceFragment`를 연결한다. 역할의 두 의제 관계와 근거는 `01_generate_jsonld.py --roles-only` 및 `02_load_roles.py`가 같은 source generation으로 검증한다. Tdoc-list에 등록 문서가 없는 부모 의제는 원문 heading과 TOC에서 입증한 `agenda_source_supplements.json`으로 Phase-1 참조 노드에 보완하며, 입력 XLSX는 보존한다.

기존 산출물의 교정은 `report-parser/reconcile_agendas.py --out <경로> [--apply]`와 `neo4j/reconcile_agenda_placements.py --out <경로> --include-authored [--apply]`를 사용한다. 두 도구는 입력 SHA와 전체 preimage를 보존하고, 파일 CAS 및 트랜잭션 전후 대조로 교정 범위를 검사한다.

## 수식 처리 (Spec §3.1, §8)

Final Report에 포함된 OMML(Office Math Markup Language) 수식을 두 가지 형태로 저장:

| 필드 | 형태 | 용도 | 예시 |
|------|------|------|------|
| `content` | `[EQUATION]` 마커 | Text-to-Cypher 검색용 | `The value of [EQUATION] is defined...` |
| `contentWithEquations` | `$LaTeX$` 인라인 | LLM 답변/UI 렌더링용 | `The value of $N_{RB}$ is defined...` |

변환 파이프라인: 수식 문단을 `docx_text.drawn_math` 로 그려지는 글자로 바꾼 복사본 → 임시 DOCX → Pandoc → LaTeX(`equation_converter.EquationConverter`). 수식 OLE 개체(ProgID `Equation.*` 이거나 부품에 `Equation Native` 흐름이 있는 개체)는 LaTeX 로 바꾸지 않고 `ole_equation` 이 읽은 선형 글을 넣는다.

> 주의: `contentWithEquations` 는 `content` 와 같은 블록 범위(표지 줄 · 본문 문단 · 표, 상자 결정은 상자 본문)를 `build_text_with_latex` 로 다시 읽어 만든다. 범위가 갈리면 두 필드가 다른 결정을 가리키므로, 범위를 고칠 때는 `_extract_content` 와 `_build_content_with_equations` · `_box_content_with_equations` 를 함께 고친다. 블록에 OMML 도, 글을 읽은 수식 OLE 개체도 없으면(`docx_text.has_math`, 표 칸 포함) 만들지 않는다. 표는 `table_text_with_latex` 로 읽는다. 칸 문단은 본문 문단 번호가 없어 표 안 수식을 따로 한 묶음으로 바꾸고, 결정 추출기의 블록은 표준 라이브러리 `xml.etree` 요소라서 수식이 있는 표만 lxml 로 다시 읽는다. 수식 OLE 개체와 MathType 수식 그림(`w:drawing` · `w:pict`, `docx_text.equation_images`)의 글은 문서를 `docx_text.open_document` 로 열거나 부품을 `docx_text.zip_part` 로 읽을 때만 달리므로(`ole_equation.annotate` · `annotate_pictures`), 다른 방식으로 연 문서나 글을 읽지 못한 개체 · 그림은 두 필드 모두 `[EQUATION]` 으로 남는다. `zip_part` 는 부품에 OLE 개체가 없어도 그림 단위가 있으면 판독한다 — OLE 개체 없이 수식 그림만 든 회의 보고서가 RAN2 3 · RAN3 1 · RAN4 8개 있어, 개체가 있을 때만 판독하면 그 보고서의 수식 그림이 글 없이 빠진다. 서명이 있어도 수식이 본문 조각 · 표 · 도식의 일부로 붙은 합친 EMF(`metafile_text.composite`)는 수식이 아니라 그림(`[FIGURE]`)이다 — `ontology/input` 회의 보고서에서 서명 있는 EMF 는 RAN1 5개 보고서에 10개이고, 그 가운데 3개 보고서의 6개가 합친 그림이다. 노트를 먼저 떼어 낸 뒤 `content` 와 같으면 `None` 으로 둔다.

## 출력 파일

아래 표는 기존 구축 시점의 출력 집계다. 기본 파서의 Resolution·역할·내장 객체 33,217개와 역할 배치의 근거 노드 12,983개를 함께 내보낸다. 원문 문서별 처분을 구성하는 `decision_dispositions.jsonld`와 `resolutions_document_dispositions.jsonld`는 별도 처분 계층의 산출물이다.

| 파일 | 인스턴스 수 | 용량 |
|------|-------------|------|
| `resolutions_agreements.jsonld` | 22,094 | 23,642,415 bytes |
| `resolutions_conclusions.jsonld` | 2,824 | 1,889,827 bytes |
| `resolutions_working_assumptions.jsonld` | 938 | 998,615 bytes |
| `summaries.jsonld` | 3,710 | 1,592,545 bytes |
| `session_notes.jsonld` | 721 | 314,151 bytes |
| `role_agenda_evidence.jsonld` | 12,983 | 10,073,622 bytes |
| `figures.jsonld` | 1,411 | 399,433 bytes |
| `tables.jsonld` | 1,518 | 538,095 bytes |
| `charts.jsonld` | 1 | 42,918 bytes |
| **총계** | **46,200** | **39,491,621 bytes** |

## 그림 파일과 회의별 저장

캡션 경로에서 여러 DOCX 부품이 같은 그림에 속하면 기존 Figure ID와 대표 파일 경로를 유지하고, 나머지 부품을 추가 파일로 저장한다. 파싱 결과 JSON의 `more_file_paths` 목록은 JSON-LD의 `moreFilePaths`와 Neo4j Figure의 같은 이름 속성으로 전달한다. 대표 경로는 기존 `file_path`·`filePath`를 사용한다. 추가 부품이 없는 그림은 기존 필드만으로 읽을 수 있으며, 캡션 없는 그림을 부품별 Figure로 나누는 규칙도 유지한다. DOCX의 미디어 부품과 그림 XML을 보존하는 기능이며, 화면에 표시할 때는 각 파일 형식에 맞는 도구를 사용한다.

`01_parse_all.py`는 회의 하나의 파싱 결과 JSON과 표·그림·차트 파일을 임시 디렉토리에 완성한 뒤 해당 회의의 기존 산출물과 교체한다. 파싱·직렬화 중 오류가 나면 기존 파일을 유지하고, 교체 중 오류가 나면 이전 파일로 복구한다. 복구 작업 자체가 실패하면 `GenerationRecoveryError`에 표시된 임시 디렉토리를 남기므로, 그 경로의 파일을 확인한 뒤 재실행한다. 추가 그림 경로도 임시 위치에서 최종 저장 위치로 바꿔 기록한다.

파일 교체는 순서대로 이루어지므로 같은 회의의 산출물을 읽는 작업과 재파싱을 동시에 실행하지 않는다. 프로세스 강제 종료 후에는 JSON과 첨부 파일이 같은 실행의 산출물인지 확인한다. 이후 JSON-LD 생성과 Neo4j 적재는 별도 단계로 수행한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/01_parse_all.py` | 메인 파싱 파이프라인 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/report_parser.py` | 보고서 구조 파싱 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/toc_parser.py` | TOC → Agenda 매핑 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/agenda_matcher.py` | Agenda Item 매칭 — 제목에 명시된 번호를 먼저 쓰고, 번호가 없는 제목만 목차 제목과 대조 |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | 의제 번호 문법(5 WG 공용). 목차 줄 · 제목 · 문단 머리가 함께 쓴다. 번호 뒤 점(`2.\tGeneral`)과 마지막 마디 소문자(`11.4.6a`)를 받고, 범위(`4-5`) · 나열(`8.11, 8.12`)은 받지 않는다. 번호 뒤 점을 못 읽어 의제 대응에서 빠지던 목차 줄: RAN1 10건(RAN1-122b 최상위 의제 전부) |
| `scripts/tsg/RAN/formal/common/docx_text.py` | 문단 · 칸 글 읽기(5 WG 공용). 블록 `w:sdt` 안 문단까지 본문 순서로 읽고(`body_paragraphs`), 변경 추적은 삽입을 살리고 삭제를 버린다(`final_text`). 표 · 그림 추출기도 같은 순회(`iter_blocks`)를 쓴다. 글 부품은 `doc_fields` 가 손질한 것을 읽고, 기호 글꼴 글자(`w:sym` · 기호 글꼴로 친 글 조각 · 수식 글)는 `symbol_fonts` 로 그려지는 글자로 바꾼다. 필드 명령 자리(`begin` 에서 `separate` 까지)의 글 · 수식 · 그림은 Word 가 그리지 않으므로 읽지 않고, .doc 호환 `QUOTE` 수식은 짝인 수식 그림 자리에서 한 번만 읽는다(`_field_view`) |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | 필드 보정(5 WG 공용). 본문 · 각주 · 미주 부품에서 LibreOffice 가 .doc 을 바꾸며 다시 계산한 필드 결과를 같은 폴더 .doc 원본의 값으로 되돌리고, 글상자로 바뀐 .doc 의 틀을 본문 자리로 옮긴다. 결과 영역에 잘못 포함된 필드 명령문, 'Error! Reference source not found.' 같은 필드 오류 글, 숨김 글자 속성(vanish)의 글을 뺀다 |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | 기호 글꼴(Symbol · Webdings · Wingdings · Wingdings 2 · Wingdings 3) 글자를 유니코드로 읽는다(5 WG 공용). run 의 `w:rFonts` 칸으로 글자를 그리는 글꼴을 정하고, 자리 번호를 대응표로 바꾼다(`10 ´ P` → `10 × P`). 글꼴 표(`word/fontTable.xml`)에서 대응표 없는 글꼴의 대체 이름(`w:altName`)이 대응표 있는 기호 글꼴이면 그 글꼴로 읽는다(`font_aliases`). 대응표 출처는 모듈 머리말에 적었다 |
| `scripts/tsg/RAN/formal/common/caption.py` | 표 · 그림 제목(`Table 8.1-1: …`) 문법(5 WG 공용). 제목 문단 안 줄바꿈(`w:br`)을 넘어 제목 끝까지 읽고 공백을 한 칸으로 편다. 문단 자신의 글이 비어 있을 때만 첫 글상자 문단을 제목으로 본다. 제목 번호는 Tdoc 캡션과 같은 단 문법으로 읽어 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자를 받는다(아래 주의) |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | 회의별 JSON과 표·그림·차트를 임시 디렉토리에서 준비해 교체하고, 실행 중 교체 오류가 나면 이전 파일로 복구한다(5 WG 공용). 성공한 재파싱은 해당 회의의 첨부 폴더를 통째로 교체하므로 이전 순번의 파일이 남지 않는다 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/decision_extractor.py` | Resolution 추출 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/role_extractor.py` | Role 추출 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/figure_extractor.py` | Figure 추출. 캡션 기반 + 본문의 그림 단위 전부(아래 주의) |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/table_extractor.py` | Table 추출 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/chart_extractor.py` | Chart 추출 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/equation_converter.py` | OMML → LaTeX 변환(Pandoc). Pandoc 은 기호 글꼴을 보지 않으므로 수식 글을 그려지는 글자로 바꾼 복사본(`docx_text.drawn_math`)을 넘긴다 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/models.py` | 데이터 모델 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py` | JSON-LD 생성 |

> 기호 글꼴 판독과 기존 코퍼스 검증 기록은 [공용 기호 글꼴 계약](../../../../build/standards/extraction_policy.md#shared-symbol-fonts)에 모아 둔다. 이 WG의 수식·캡션·원본 문서별 관측은 이 문서에 보존한다.

> 주의: 회의록 표 · 그림 제목의 번호(`caption.TABLE` · `caption.FIGURE`)는 Tdoc 캡션과 같은 단 문법으로 읽는다. 부록 글자 · 글자 꼬리 · 자리표 · 로마 숫자도 번호에 든다(`Table 6.1.1-x` · `Table A.3-1` · `Table 7.3.1.1.2-5E` · `Table X.12` · `Figure E-1`). 숫자와 `.` · `-` 만 받던 문법은 RAN1#111 의 `Table 6.1.1-x: BS energy savings by simplified SSB` 를 번호 `6.1.1` 과 제목 `x: BS energy savings by simplified SSB` 로 갈랐다. 번호 뒤 빈칸 낀 줄표는 번호와 제목을 가르는 부호로 본다(RAN1#91 `Table 1 - 4-bit CQI Table for 256 - QAM` 의 번호는 `1`). 5 WG Final Report 280개에서 `Table` · `Figure` 로 시작하는 문단 1,846개 가운데 이 문법으로 번호가 달라지는 문단은 292개(RAN1 227 · RAN2 4 · RAN3 4 · RAN4 47 · RAN5 10)다. RAN1 은 227개(표 223 · 그림 4)다. 표 앞 세 문단 안에 제목이 있으면 표는 휴리스틱 없이 들어가므로(`table_extractor._detect_caption`), 번호를 새로 얻은 제목 아래 표가 새로 잡히면 그 뒤 표의 순번 ID(`TBL-{회의}-{SEQ}`)가 하나씩 밀린다. 번호가 바뀐 표는 파일 이름 꼬리(번호의 `.` 를 `-` 로 바꾼 것)도 바뀐다. 표본 회의 4개를 다시 파싱하면 RAN1#97 은 `Table X: New numerologies …` 아래 표가 새로 잡혀 표가 21개에서 22개가 되고 뒤 표 19개의 ID 가 밀렸다. 제목이 달라진 표는 RAN1#111 25개(`Table 6.1.1-x` 19개 포함) · RAN1#97 13개 · RAN1#116 2개이고, RAN1#91 은 같았다. 자리표 뒤 꼬리는 받지 못한다(RAN4#82bis `Table x.y-z: Transmission bandwidth configuration …` 의 번호는 `x.y`). 번호 뒤 글로 본문 문장을 가르지 않으므로 문장 꼴 문단도 번호를 얻는다(RAN5#100 `Table B.2-1 is the only table in Section …`). 번호 뒤 구분 부호가 없는 그림 제목(RAN1#114bis `Figure X An example of the CSI compression inference procedure.`)은 그림 제목으로 읽지 않는다.

> 주의: 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표는 기술 표가 아니다(`table_extractor._is_tdoc_header`, 5 WG 같은 규칙). 회의록 첫머리의 자기 머리 칸이라 4행 2열에 숫자(`2.1` · `RAN5#111`)가 들어 있어 캡션 없는 표의 행 · 열 · 숫자 조건을 모두 넘는다. RAN5#111 Final Report 의 첫 표가 이렇게 `TBL-111-001` 로 잡혔다. 캡션이 붙은 표는 이 판정을 거치지 않는다. RAN1~4 의 지금 결과에서 이 규칙으로 빠지는 표는 없다(RAN1 1,518 · RAN2 55 · RAN3 24 · RAN4 1,487개를 다시 재었다).

> 주의: 산출에 남는 파일 경로 칸(보고서 `docx_path` · 표 `file_path` · 그림 `file_path` · 차트 `chart_path`)은 저장소 루트 기준 상대경로다(`models.repo_relative`). 저장소를 다른 자리로 옮겨도 값이 맞고, 파일을 여는 쪽은 저장소 루트에 값을 이어 붙여 연다. 이 방식은 값이 예전의 절대경로여도 그대로 통한다. 저장소 밖 경로(명령행으로 받은 바깥 출력 디렉토리 등)는 기준이 없으므로 받은 그대로 둔다.

> 주의: 그림은 두 경로로 뽑는다(`figure_extractor.py`). 캡션 경로는 `Figure N:` 제목 문단 바로 앞 요소(본문 · 표 칸)의 그림이다. 구조 경로는 본문의 그림 단위 전부(`docx_figures.report_units`)다. DrawingML 그림 · VML 그림 · 수식이 아닌 OLE 개체(Visio 등) · 도형 묶음 · 그리기 캔버스 · SmartArt · chartex 가 단위이고, 표 칸 · 글상자 안 단위도 들며 크기 하한이 없다. 크기 하한(50KB)으로 고르면 캡션 없는 작은 그림과, 최상위 문단의 DrawingML `a:blip` 이 아닌 그림(VML 그림 · OLE 개체 · 도형 묶음 · 캔버스 · 표 칸 안 그림)이 모두 빠진다. 하한이 막으려던 3GPP 로고는 표지 경계(`docx_figures.cover_end`) 앞 단위를 빼서 거른다. 로고를 그림 해시로 가리면 회의마다 같은 그림을 다시 실은 본문 그림까지 지운다. 수식 그림 · 수식 OLE · 낱 도형 · 글상자는 단위 판정에서 그림이 아니다. 부록 시작 블록(`annex.block_annex_start`)부터 뒤는 두 경로 모두 읽지 않는다. 캡션 경로가 이미 가진 그림(최상위 블록 번호와 관계 id)을 담은 단위와, 그림 없이 DrawingML 차트를 그린 단위(차트 경로의 몫)는 구조 경로에서 뺀다. 캡션이 없는 단위는 부품마다 Figure 하나를 두고, 부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 파일로 둔다. 지금 산출은 Figure 1,411개(캡션 15 · 구조 1,396, 61개 회의 모두)이고 파일은 png 1,134 · emf 184 · gif 55 · jpeg 33 · xml 3 · wmf 2 다. 그 가운데 1,297개가 결정 392개의 본문 블록 범위 안에 있어 `hasFigure` 로 이어진다.

> 주의: 결정과 표 · 그림 · 차트는 결정 본문이 차지한 블록 범위로 잇는다. 파서는 결정마다 `body_blocks`(표지 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`, 번호는 표 · 그림 · 차트의 `paragraph_index` 와 같은 `docx_text.iter_blocks` 블록 번호)를 싣고, JSON-LD 생성기 `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`의 `_find_embedded_refs` 함수는 `paragraph_index` 가 그 범위 안에 놓인 객체만 `hasTable` · `hasFigure` · `hasChart` 로 잇는다. 범위 안의 표는 `decision_extractor._extract_content` 가 결정 본문으로 읽는 바로 그 표다. 결정 글에 적힌 `Table N` · `Figure N` · `Chart N` 번호를 같은 회의 객체의 제목 번호에 대던 규칙은 쓰지 않는다. 결정 글의 번호는 대개 TS · TR · 다른 Tdoc 의 표를 가리키고, 회의록 표의 제목 번호는 한 회의 안에서 흔히 겹친다. RAN1#111 의 `AGR-111-9.7.1-002` 는 TR 38.864 TP 안의 `Table 6.1.1-x` 때문에 제목이 `Table 6.1.1-x: BS energy savings by …` 인 표 19개(`TBL-111-013`~`TBL-111-031`)에 모두 이어졌지만, 결정 본문에 든 표는 `TBL-111-013` 하나다. 번호 규칙 산출에서는 RAN1 전체 `hasTable` 865 · `hasFigure` 4 가운데 표 115개가 둘 이상의 결정에 걸렸고(한 표에 최대 18 결정), RAN1#111 한 회의에서 연결 347개 중 323개가 결정 본문 밖 표였으며, 결정 본문 안에 있는데 제목 번호가 없어 잇지 못한 표가 11개였다. 고친 파서로 RAN1#111 을 다시 파싱하면 연결은 36개이고 표마다 결정이 하나다. 어느 결정에도 잇지 않는 표 3개는 첫 결정 앞 머리말 표(`TBL-111-001`)와, `Update the agreement in RAN1#110bis-E as follows` 처럼 결정 표지가 없는 문단 아래 표 둘(`TBL-111-036` · `TBL-111-037`)이다. 결정 본문 안 TP 의 `Annex A.3: …` 문단처럼 제목 꼴이 아닌 `Annex X` 문단은 본문을 끝내지 않는다(`annex.is_annex_heading`). 이 문단에서 본문을 끝내던 파서는 `AGR-111-9.5.2.2-010` 본문을 85자, `body_blocks` `[5189, 5192)` 로 잘라 뒤의 `TBL-111-012`(`Table A.3-1: Assumptions for evaluation of NR carrier phase positioning`)를 범위 밖에 두었다. 고친 파서에서는 본문이 3,309자, `body_blocks` 가 `[5189, 5198)` 이고 `TBL-111-012` 가 이 결정에 이어진다. `body_blocks` 칸이 없는 parsed JSON 으로 생성기를 돌리면 멈추므로 그 회의를 먼저 다시 파싱한다. 값이 null 이면(본문 블록 표를 만들지 못한 문서) 잇지 않는다.

## 파일 위치

```text
ontology/
├── schema/
│   └── tdoc-ontology.ttl              # 현행 통합 스키마
│
└── output/tsg/RAN/formal/
    ├── instances/phase-2/RAN1/          # 파서·역할 근거 JSON-LD + 처분 계층
    ├── parsed_reports/RAN1/             # 회의별 파싱 JSON과 요약 파일
    ├── figures/RAN1/                    # 추출된 Figure 파일
    ├── tables/RAN1/                     # 추출된 Table HTML
    └── charts/RAN1/                     # 추출된 Chart XML
```

출력은 선택한 회의를 파싱·변환한 뒤 생성된다. 위의 인스턴스 수와 파일 수는 기존 구축 시점의 집계이며, 각 PC에서는 실행 범위에 맞는 출력과 요약 파일을 확인한다.

## Bug Fixes

### Spec 용어 준수 (Decision → Resolution)

- `tdoc:Decision` → `tdoc:Resolution`
- `tdoc:decisionId` → `tdoc:resolutionId`
- `tdoc:decisionBelongsTo` → `tdoc:resolutionBelongsTo`

### Parser Bug Fixes

1. **Inline Agreement 패턴 누락**: `DECISION_PATTERNS_INLINE` 추가
2. **TOC Annex 조기 진입**: `toc` 스타일 단락 스킵
3. **DOCM 전용 경로 제거**: 입력은 `.docx` 만 받는다(매크로 문서는 phase-10 변환 단계가 `.docx` 로 다시 포장한다). zip 을 직접 읽던 DOCM 경로는 쓰이지 않아 지웠다

## 초기 UNKNOWN 측정 기록

| 데이터 유형 | UNKNOWN 비율 | 원인 |
|------------|--------------|------|
| Resolution | 0.1% | 섹션 위치 매칭 실패 |
| Session Notes | 3.0% | "Agenda Item X.X" 패턴 미인식 |
| FL/Moderator Summary | 80~97% | 원본에 Agenda 번호 없음 |

이 표는 역할 문단의 번호 표현에 주로 의존하던 초기 산출의 측정 기록이다. 현재 배치 계약은 원문 heading과 TOC의 계층·문맥 및 Phase-1 등록 정보를 함께 사용한다. 주등록 의제, 원문 보고서 배치, 번호 없는 하위 주제의 enclosing 범위를 각각 검증한다. 실제 교정 분모와 전후 원문 SHA는 등록·보고 배치 검수 근거 (실행 후 생성·배포 제외: `logs/common/RAN1/verification/ontology-system-review/cq-shortfall-followup/role_agenda_source_adjudication.json`)와 교정 실행의 `status.json`·`file_journal.json`에 기록한다.

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-21 | 초기 파싱 완료 (24,114 decisions) |
| 2026-01-21 | Parser 버그 수정 (TOC Annex, Inline patterns) |
| 2026-01-21 | DOCM 처리 수정 (+1,478 → 24,400) |
| 2026-01-21 | Spec 용어 수정 (Decision → Resolution) |
| 2026-01-29 | **수식 추출 파이프라인 추가 (OMML → LaTeX)** |
| 2026-01-29 | **Embedded Content 추출 (Figure 119, Table 1,374, Chart 1)** |
| 2026-01-30 | **인스턴스 총계 28,432 → 29,926 (Embedded Content 추가)** |
