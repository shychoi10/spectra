# TSG_RAN Phase-9 Step-1: TR Parsing & Chunking

## 목적

TR docx 10종의 **Section 본문**을 추출하여 Vector DB용 청크(JSON)로 분할한다. Phase-5 Step-1이 문서 수준 메타데이터를 다루는 것과 달리, 본 Step은 절 단위 본문 텍스트가 대상이다.

## 입력 / 출력

| | 경로 |
|---|---|
| 입력 | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` (변환 docx 10종) |
| 출력 | `vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json` + `parse_summary.json` |
| 스크립트 | `scripts/tsg/RAN/formal/TSG_RAN/phase-9/tr-parser/01_parse_tr_chunks.py` |

> 주의: TR 폴더에서 본문 docx 를 고르기 전에 표지 이름(`scripts/tsg/RAN/formal/common/docx_pick.py` 의 `COVER_NAME`)의 파일을 후보에서 뺀다(`01_parse_tr_chunks.py`). 후보가 모두 표지면 그대로 고른다. 같은 폴더에 정리판(이름 끝 `cl`)이 함께 있으면 그 짝인 수정 표시판(이름 끝 `rm`, 변경 추적이 든 판)도 본문 후보에서 뺀다(`docx_pick.prefer_body`). 수정 표시판은 삭제된 글을 `w:del` 로 포함하고 있어 본문으로 읽으면 지운 문장까지 섞이기 때문이다. 이름이 `RP-` 로 시작하는 파일(TSG RAN 회의 초안 Tdoc)도 뺀다. 지금 TSG_RAN 입력은 TR 폴더마다 docx 가 하나라 이 규칙들이 고르는 파일을 바꾸지 않는다.

> 주의: 수식 편집기(Equation Editor 3.0 · MathType)로 넣은 수식은 OMML 이 아니라 OLE 개체(`w:object`)라서 글로 읽으면 통째로 빠진다. `docx_text.chunk_text` 는 `ole_equation` 이 개체 부품의 `Equation Native`(MTEF) 스트림이나 미리보기 그림에서 읽은 선형 글을 그 자리에 넣는다. 수식 개체는 ProgID(`Equation.`)만으로 가리지 않는다. 변환을 거친 문서는 ProgID 를 비우거나 `Unknown` 으로 적으므로 부품에 `Equation Native` 스트림이 있는지도 본다(`ole_equation.annotate`). 개체 글은 문서를 `docx_text.open_document` 로 열거나 부품을 `docx_text.zip_part` 로 읽을 때만 달리므로, 다른 방식으로 연 문서에서는 `[EQUATION]` 으로 남는다. OLE 개체 없이 MathType 이 그린 WMF · EMF 그림만 `w:drawing` · `w:pict` 로 둔 수식도 있다(그림 바이트에 `MathType` · `Design Science` 서명이 있다). 그런 그림 단위에는 같은 판독기(`preview_math`)로 읽은 글을 같은 속성으로 달아(`ole_equation.annotate_pictures`) 개체처럼 그 자리에 넣는다. 글상자 · OLE 개체를 담은 단위와 하나의 그림 꼴(차트 · 캔버스 · 도형 묶음)은 달지 않는다. TR 입력 docx 10 개 가운데 1 개의 본문 부품에 그런 그림이 있다(지운 자리 · 글상자 안 포함). 서명만으로는 모자란다. 문서 조각(본문 · 표 · 도식)을 EMF 로 붙인 그림도 그 안에 MathType 수식을 포함하면 서명이 같다. 그래서 EMF+ 가 도형 · 글을 직접 그리거나, 비트맵 그림을 담거나, 안에 든 EMF 가 다시 합친 그림이거나, 바깥에 그린 영숫자가 안에 든 WMF · EMF 의 영숫자로 다 덮이지 않는 EMF(`metafile_text.composite`)는 수식으로 달지 않고 그림(`[FIGURE]`)으로 둔다(`docx_text.equation_image_data`). 같은 TR 입력에 서명 있는 EMF 는 없다. 수식 개체 미리보기와 수식 그림의 EMF 글 기록(`EMR_EXTTEXTOUTW`)은 UTF-16 이라 기본 다국어 평면 밖 수학 글자(`𝑃` = D835 DC43)가 서로게이트 쌍의 두 반쪽(코드 단위 두 개)으로 표현된다. `metafile_text` 는 기록을 한꺼번에 UTF-16 으로 풀어 한 글자로 묶고 두 반쪽의 글자 간격을 합친다(`_pair_dx`). 반쪽마다 따로 풀면 반쪽을 UTF-8 로 쓸 수 없어 기록이 멈추고, 글자 간격마다 떨어져 놓여 다시 붙지 못한다.

> 주의: 제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. 글상자 글은 `_chunk_boxed` 로 본문 · 표 칸 문단에서 읽고, 제목 문단에 연결된 글상자 글은 `_put_box` 가 제목이 아니라 그 절 본문으로 넣는다. 첫 제목 앞 표지의 글상자(제목 · 키워드 · 주소 · 저작권)는 절에 속하지 않으므로 넣지 않는다. 이 파티션의 TR 에 있는 글상자는 38.805 · 38.807 · 38.811 의 표지 글상자뿐이고 제목 스타일 문단에 적은 표 · 그림 제목도 없어서, 이 규칙을 넣은 뒤에도 바뀐 청크가 없다. 입력 폴더가 없거나 본문 docx 가 하나도 없으면 기존 출력을 그대로 두고 실패(exit 1)로 끝낸다.

## 청킹 규칙

- 제목 번호로 Section 트리를 복원하고(아래 「계층 · 문서 순서」), 본문이 없는 Container 섹션·Void 섹션은 청크 대상에서 제외.
- Giant Section(>10K 토큰)은 2K 토큰 단위로 분할하고, 이웃 조각은 100 토큰 가량 겹친다(`SPLIT_OVERLAP`) → 청크 수 > 청크대상 섹션 수가 될 수 있음.
- 각 청크 payload: `chunkId`, `trSectionId`(=`{trNumber}-{sectionNumber}`), `trNumber`, `sectionNumber`, `sectionTitle`, `level`, `release`, `status`, `isAnnex`, `sourceFile`, `chunkIndex`, `totalChunks`, `text`, `tokenCount`.

## 계층 · 문서 순서

제목 번호 문법 · 절 계층 · 문서 순서 판정은 phase-3 · phase-7 파서와 같은 공통 모듈 `scripts/tsg/RAN/formal/common/ts_section_number.py` 를 쓴다.

- **부모**: 존재하는 가장 가까운 번호상 조상 절(`build_hierarchy`). 제목 스타일 수준은 부모의 증거로 쓰지 않는다. 번호가 없거나(Introduction) 번호상 조상이 하나도 없는 절만 제목 수준으로 정한다.
- **번호 되살림**: 번호 문법에 맞지 않는 제목은 문서 순서가 그 번호를 다음 자리로 증명할 때만 절로 세운다(`HeadingSequence.recover`, 경고 `Recovered section number`).
- **본문 스타일 제목**: `번호<탭>제목` 꼴인데 제목 스타일이 아닌 문단은 문서 순서가 그 번호를 증명할 때만 절로 세운다(`HeadingSequence.promote`, 경고 `Promoted non-heading paragraph`). 두 경우는 순서만으로 본문 문단과 가를 수 없어, 뒤따르는 문단 가운데 처음 나오는 번호 문단을 증거로 더 본다. 하나는 마디가 하나뿐인 번호로, 직전 절이 속한 장의 다음 장 자리이고 그 번호 문단이 자식(`7` 뒤의 `7.1`)이어야 한다. 다른 하나는 번호와 제목을 탭이 아니라 빈칸으로 가른 문단으로, 그 번호 문단이 자식이거나 그 번호 또는 조상의 다음 형제(`11.3.1.7` 뒤의 `11.3.2`)여야 한다. 자식만 증거로 보면 자식이 없는 잎 절(38.104 `11.3.1.7`)이 빠진다. 번호가 점으로 끝나는 문단(`7.<탭>…` · `7.1.<탭>…`)은 절이 아니라 번호 목록이라 받지 않는다(RAN5 38.533 · 38.521-1 의 시험 절차 단계는 순서와 자식 증거를 모두 갖춘다).
- **부속서 머리**: 부속서 스타일(Heading 8/9) 문단은 머리 꼴(`Annex A (informative): Change history`)이면 부속서 문자와 제목으로, 아니면 일반 번호 문법으로 읽는다(`A.1<탭>제목` 은 하위 절 `A.1`). 둘 다 아니면 절로 세우지 않는다 — 제목 문단을 앞 두 글자에서 잘라 `Ex` 같은 절로 읽지 않는다. 제목 없이 `Annex G (normative):` 로 끝나는 머리는 바로 다음 문단이 제목이면 그 문단을 제목으로 가져가고 본문에서 뺀다(`Annex title from next paragraph` Warning). 다음 문단이 번호 문단 · 부속서 머리 · TH/TF/toc 스타일이면 가져가지 않는다. 제외 절 판정(변경 이력 · References)은 가져온 제목으로 한다. 정본 = `split_annex_heading` · `HeadingSequence.take_annex_title`.
- **같은 번호의 제목이 다시 나올 때**: 뒤따르는 본문은 직전 절이 아니라 그 번호의 절에 붙는다(경고 `Duplicate section ID`).
- **제외 절도 순서에 남긴다**: Definitions · 변경 이력 · References 처럼 청크로 싣지 않는 절도 번호 순서 판정에는 들어간다.
- **구조 단계의 자리**: 계층과 void 표시는 파서 진입점(`parse_tr_for_vectordb`)이 끝내고, main 은 구조 단계를 따로 부르지 않는다.

## 실측 요약 (parse_summary.json)

| 항목 | 값 |
|------|-----|
| 처리 TR | 10 |
| 총 Section | 616 |
| 제외 (Void 9 + Container 116) | 125 |
| 청크대상 Section | 491 |
| Giant Section | 1 (38.811) |
| **총 청크** | **506** |
| uniqueChunkIds | 506 (중복 0) |

TR별 분포는 [README](README.md) "파싱 결과" 표 참조.

## trSectionId 형식

`{trNumber}-{sectionNumber}` — 예: `38.811-4.7`, `38.811-4.2.1`, `38.848-Introduction`, `38.882-A.2`(annex), `38.893-6.2`. prefix 매칭 시 `38.811`(trNumber)은 모든 `38.811-...` 절에, `38.811-7`은 `38.811-7.1`/`38.811-7.3`에 매칭된다(CQ recall 채점 근거).
