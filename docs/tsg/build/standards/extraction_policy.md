# 문서 본문과 보조 요소의 추출 기준

RAN1~RAN5의 공식 문서에서 본문·표·그림·수식을 추출하고 KG와 VectorDB에 저장하는 기준입니다. 실제 처리 범위는 자료 유형과 WG별 파서에 따라 정하며, 각 단계의 완료 여부는 [청킹 기준](chunking_standards.md)과 해당 단계의 검증 조건으로 확인합니다.

표·그림·수식을 미리 추출할지, 질문에 따라 원본에서 확인할지는 [구성 안내](../../../common/process/internal_components.md#document-assets)를 따릅니다. 이메일 본문과 첨부 파일의 처리 범위는 [이메일 안내](../../RAN/email/README.md)에 정리되어 있습니다.

## 1. 보존·제외 기준

### 1.1 보존 대상(PRESERVE)

선택한 입력 범위에 아래 본문이 있으면 해당 WG·Phase의 추출 계약에 따라 보존한다. 보조 컬렉션의 적용 WG는 §3.2의 매트릭스를 따른다.

| 카테고리 | 위치 | 적재 컬렉션 | 근거 |
|---|---|---|---|
| **A. ASN.1 IE SEQUENCE/CHOICE 정의** | `IE_NAME ::= SEQUENCE { ... }` | `ran{N}_ts_asn1_chunks` (RAN2/3) | IE 구조 검색 |
| **B. ASN.1 IE field descriptions 표** | `<IE_NAME> field descriptions <field_1> <description>...` | `ran{N}_ts_ie_descriptions` (RAN2/5) | IE 의미 검색 |
| **C. Capability 행 단위** | 38.306 표 행 (`feature Indicates whether...`) | `ran{N}_ts_capabilities` (RAN2) | feature 단위 정확 매칭 |
| **D. 시험 케이스 본문** | RAN5 38.521-x, 38.523-x — Test purpose / Procedure | `ran5_ts_sections` 본문에 포함 | 시험 검색 |

RP-WID 본문의 현행 수집 범위는 [수집 범위 안내](data_collection_scope.md)를 따른다. 아래 §4에는 당시 선택안을 보존한다.

### 1.2 제외 대상(EXCLUDE)

다음 요소는 해당 Spec에 제외·보존 규칙을 명시하고 원문과 추출 결과를 대조한다.

| 카테고리 | 사유 | 명시 위치 |
|---|---|---|
| Foreword | 규격의 공통 안내 문구 | `docs/tsg/RAN/formal/RAN{N}/phase-7/design-spec/` |
| Change History 표 | 버전 이력 (검색 노이즈) | 동일 |
| References 섹션 (Section 2) | 참조 목록 나열 | 동일 |
| Void 섹션 | 본문 없음 | 동일 |
| 컨테이너 섹션 | 하위 섹션만, 자체 본문 없음 | 동일 |
| 이미지·그림 바이너리 | 텍스트 검색 청크에는 캡션과 주변 본문을 넣는다. 그림 자체는 원본 문서나 별도로 추출한 파일에서 확인한다 | 해당 파서와 [표·그림·수식 처리 안내](../../../common/process/internal_components.md#document-assets) |
| OMML XML·수식 개체의 바이너리 | 청크에는 `docx_text.chunk_text`가 읽은 선형 수식 표기와 주변 텍스트를 보존한다. 원본 표현은 DOCX·별도 추출 산출물에서 확인한다 | 공용 `docx_text.py`와 해당 파서 |

### 1.3 별도 컬렉션에 저장하는 본문

아래 본문은 일반 절 검색용 `ts_sections`와 분리한 컬렉션에 저장합니다. 실제 적용 WG는 §3.2를 따릅니다.

| 카테고리 | 이전 처리 | 현재 처리 |
|---|---|---|
| ASN.1 IE 본문 | main에서 EXCLUDE | `ran{N}_ts_asn1_chunks` 별도 컬렉션 (P1.1) |
| IE field descriptions 표 | (정책 미명시) → 누락 | `ran{N}_ts_ie_descriptions` 별도 컬렉션 (P1.1b) |
| Capability 행 | (P1.2 split만) → 일부 매칭 약함 | `ran{N}_ts_capabilities` 별도 컬렉션 (P1.1c) |

<a id="ts-body-parts"></a>
### 1.4 TS 본문 판본·파트 선택

Phase-3 KG 파서, Phase-7의 최신판·release별 파서와 Phase-11 TS-2는 같은 release의 본문을 같은 규칙으로 고른다. 정본은 [`ts_release_slots.py`](../../../../scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py)의 `body_parts`이며, 표지·수정 표시판 판정은 [`docx_pick.py`](../../../../scripts/tsg/RAN/formal/common/docx_pick.py)의 `prefer_body`를 쓴다. 선택 규칙을 따로 두면 KG 절과 Vector DB 청크가 서로 다른 판을 가리킬 수 있다.

1. release 디렉토리의 `.docx`는 `source`와 짝인 `derived` 슬롯을 합쳐 이름순으로 읽는다. 같은 이름이 두 슬롯에 있으면 `source`를 쓴다(`release_docx`).
2. 이름 끝이 `_cover`인 파일이 있으면 그 파일들을 먼저 빼고, 남은 후보에 `prefer_body`를 적용한 전부를 본문 파트로 쓴다. `_cover`만 있으면 본문 목록은 비어 있다. 멀티파트 신호는 이름에 `cover`가 있다는 사실과 구분한다.
3. `_cover`가 없으면 전체 후보에 `prefer_body`를 적용한다. 남은 파일이 여럿이고 이름에 `_s`가 든 파트가 있으면 그 파트들을 쓴다. 그 외에는 이름에 `_`가 없는 파일 중 이름순 마지막 하나를, 그런 파일도 없으면 남은 후보의 첫 파일 하나를 쓴다.
4. `prefer_body`는 표지 이름(`COVER_NAME`: 낱말 `cover`·`cover page`·`coversheet` 등이며 `coverage`·`recovery`는 제외)을 뺀다. 이 단계의 후보가 모두 표지 이름이면 원래 후보를 유지한다. 이어서 이름 끝 `rm`과 짝인 `cl`이 후보에 있을 때만 수정 표시판 `rm`을 뺀다. 수정 표시판의 `w:del`에는 지운 글이 남을 수 있으므로 정리판과 구별한다.

TS 원본의 수정 표시판·정리판 사례는 RAN3 `38.475-030 rm/cl`이다. 이 파일들은 `Rel-*` 없이 spec 디렉토리 바로 아래에 있어 release별 파서는 읽지 않는다. TR 쪽 짝은 RAN1 `38760-1-010_rm/_cl`이다. WG별 실제 판본·파트 배치·제외 사유와 파싱 수치는 각 Phase-3 가이드에 보존한다.

<a id="shared-symbol-fonts"></a>
### 1.5 공용 기호 글꼴 판독과 기존 검증 기록

5 WG Phase-2 파서는 같은 [`symbol_fonts.py`](../../../../scripts/tsg/RAN/formal/common/symbol_fonts.py)와 [`docx_text.py`](../../../../scripts/tsg/RAN/formal/common/docx_text.py) 입구를 쓴다. 아래 공통 설명과 수량은 기존 WG 가이드에 보존된 검증 기록이다. 수량을 이번 점검의 재측정 결과로 사용하지 않는다. 문서별 입력·수식·캡션·추출 결과와 고유 사례는 각 WG 가이드에 둔다.

> 주의: 기호 글꼴 칸을 잃은 글자가 있다. Symbol 로 그리던 run 의 `w:rFonts` 가 Times New Roman · Arial 이거나 비어 있는데 글자는 사용자 정의 영역(U+F020~F0FF) 자리 번호로 남은 문서다(RAN1 Final Report 의 `codebook parameter \uf062`, RAN4 Final Report 그림 제목 `The \uf061 and \uf062 parameters`). `symbol_fonts.settle_lost_fonts` 가 같은 문서의 기호 글꼴 run 과 `w:sym` 을 근거로 삼아, 그 자리 번호를 기호 글꼴 하나로만 쓴 문서에서만 그 글꼴의 글자로 바꾼다(`β` · `α`). 두 글꼴이 같은 번호를 함께 쓰거나 근거가 없으면 적힌 글자를 그대로 둔다 — 글머리표 자리의 `\uf06c` · `\uf06e` 가 그렇다. 번호 매기기 부품(`numbering.xml`)의 글머리표 글꼴은 근거로 쓰지 않는다. 변환은 `docx_text.zip_part` 와 `docx_text.open_document` 두 입구에서 하므로 보고서 · 표 · 각주를 읽는 모든 파서가 같은 글을 받는다. 5 WG Final Report 본문 · 각주에서 바뀐 글자는 30자(RAN1 10 · RAN2 3 · RAN4 17)였고 모두 사용자 정의 영역 자리였다.

> 주의: 인식하는 기호 글꼴 칸이 없는 사용자 영역 글자가 문단의 첫 공백 아닌 글자이고 바로 뒤가 탭이면, `settle_lost_fonts`는 같은 문서의 아래 바이트 근거로 알파벳을 추론하는 복원을 보류하고 그 사용자 영역 글자를 보존한다. 인식하는 기호 글꼴이 명시된 run과 알파벳이 아닌 글자의 복원은 기존 규칙을 따른다. 이 자리 판정은 XML 순서의 경험칙이며 `w:ptab`, 삭제문과 필드의 표시 상태, 실제 렌더링 의도는 판정하지 않는다. 문서 전체의 같은 바이트 근거는 대상 run의 실제 글꼴이나 의미를 증명하지 않는다.

> 주의: 글꼴 표에서만 기호 글꼴임이 드러나는 글자가 있다. run 은 대응표 없는 글꼴 이름(Mathematica1 · Euclid Math One · Euclid Symbol)으로 `w:sym` 이나 글꼴 칸을 적지만, 글꼴 표에서 그 글꼴의 `w:altName` 은 Symbol 이다. Word 는 찾지 못한 글꼴을 다른 글꼴로 정하면 그 글꼴 이름을 `altName` 에 적으므로(MS-OI29500 Part 1 §17.8.3.1 d), 그 글자는 Symbol 로 그려졌다. 대응표 없이 읽으면 38.101-1 부속서 PRACH EVM 창 표의 `288⋅2^-μ` 가 `2882-` 로 읽혀 곱셈 점과 μ 가 사라진다. `symbol_fonts.font_aliases` 가 이런 이름을 글꼴 표에서 모으고, `settle_font_aliases` 가 run 글꼴 칸과 `w:sym` 의 글꼴 이름을 대체 이름으로 바꿔 적은 뒤 대응표로 읽는다. 대체 이름이 없거나 대체 이름에도 대응표가 없으면 바꾸지 않는다(무엇으로 그렸는지 모른다). 변환은 `docx_text.zip_part` · `open_document` 두 입구에서 한다. 코퍼스 docx 622,673건(열리지 않은 73건 포함)을 이 처리 전후로 읽어 견주니 85건 2,145문단이 바뀌었고, 모두 Symbol 글꼴로 그려진 글자가 올바른 글자로 바뀐 자리였다(`where ⊗ represents convolution` · `Q=273∗12` · `approximately Ο(m+tn)`). 대체 이름이 Wingdings 인 ZapfDingbats 를 가진 문서 2건에서는 그 글꼴로 적힌 글자가 바뀌지 않았다. 5 WG Final Report 280건에서는 바뀐 문단이 없다.

> 주의: 글꼴 칸에 `;` 로 이은 글꼴 목록(LibreOffice 변환본의 `Mathematica1;Symbol` 꼴)이 있다. LibreOffice 는 목록에서 설치된 첫 글꼴로 그리므로, 목록은 모든 이름이 같은 대응표를 가리킬 때만 그 대응표로 읽는다(`symbol_fonts.table`, 목록 나누기는 `_names`). 대응표 없는 이름이 하나라도 섞이면 어느 글꼴로 그렸는지 문서만으로 정해지지 않으므로 대응표로 읽지 않는다. 목록 이름을 글꼴 표의 대체 이름으로 풀어 바꾸는 일(`_alias_of`)도 모든 이름이 같은 대응표로 풀릴 때만 하고, run 의 글꼴 칸이면 그 run 의 글이 사용자 영역 글자와 빈칸뿐일 때만 한다(`_symbol_run`). 사용자 영역 글자는 기호 글꼴의 자리 번호로만 뜻이 서므로 기호 글꼴로 그렸다는 근거가 되지만, 평범한 라틴 글은 그 근거가 없다. RAN3 `R3-220780` 의 녹색 요약 영문은 글꼴 칸이 모두 `Monotype Sorts;Wingdings` 이고 글꼴 표 대체 이름이 Wingdings 라서, 이 조건 없이 바꾸면 영문이 Wingdings 기호로 깨진다. 목록이 이미 한 대응표로 읽히는 값(`Symbol;Symbol`)에는 이 조건을 걸지 않는다.


<a id="cr-parser-inputs"></a>
### 1.6 CR 입력·표지와 읽기 실패 보존

5 WG Phase-4 파서는 [`cr_inputs.collect`](../../../../scripts/tsg/RAN/formal/common/cr_inputs.py)와 [`cr_other_wg.collect`](../../../../scripts/tsg/RAN/formal/common/cr_other_wg.py)로 `derived/Rel-*/TSG/` 입력을 모은다. Phase-4의 서식 입력과 Phase-8의 본문 입력은 아래 표지 규칙으로 구분한다. WG별 입력 수·팩 판정·고유 표지 사례와 실행 결과는 각 Step-1 가이드에 둔다.

> 주의: CR 목록에서 빼는 표지는 팩 표지(`_cover.docx`)뿐이다. CR 하나의 표지(같은 폴더 · 같은 Tdoc 번호의 본문 곁에 실린 `… Cover page.docx` · `… Cover.docx` · `… Coversheet.docx`)는 남긴다. Phase-4 가 읽는 것은 CR 서식이고 이런 묶음에서는 서식이 표지에 있다. 같은 Tdoc 의 표지와 본문 기록 가운데 하나는 `deduplicate_by_tdoc` 가 오류 없는 쪽으로 고른다. 본문 청크를 만드는 Phase-8 은 반대로 이런 표지를 뺀다(`cr_inputs.without_covers`).

> 주의: 읽을 수 없는 문서(변환본 없는 `.doc` · 이름만 `.docx` 이고 ZIP 이 아닌 OLE · 암호화 컨테이너)도 CR 목록에 넣는다. 열기에서 실패해 파일 이름에서 얻은 Tdoc · Spec · CR 번호 · Release 와 `DOCX open failed` 오류만 가진 기록이 된다. 빼면 그 CR 이 팩의 CR 목록과 `crCount` 에서 사라진다 — RAN5 팩 `RP-240174` 의 IRM 암호화 CR `R5-241785`~`R5-241788` 이 빠져 `crCount` 가 34 에서 30 이 됐다. 같은 Tdoc 의 읽힌 사본이 있으면 `deduplicate_by_tdoc` 가 오류 없는 기록을 고른다. 목록 자체는 산출 메타데이터 `unconverted_doc` 에도 남는다.


<a id="shared-equation-text"></a>
### 1.7 공용 OLE·MathType 수식 판독

본문·표 칸의 수식은 `docx_text.chunk_text`가 읽은 선형 표기를 청크에 넣는다. 문서를 `docx_text.open_document`로 열거나 부품을 `docx_text.zip_part`로 읽으면 공용 판독 속성이 붙는다. 다른 입구로 연 문서의 OLE 수식은 `[EQUATION]` 표지만 남을 수 있다. 2차원 배치·그림 의미는 [같은 판본의 원본](../../../common/process/internal_user_manual.md#source-assets)과 대조한다.

- **OLE 개체:** Equation Editor 3.0·MathType 수식은 OMML과 달리 `w:object`에 담길 수 있다. [`ole_equation.annotate`](../../../../scripts/tsg/RAN/formal/common/ole_equation.py)는 `Equation.`으로 시작하는 ProgID뿐 아니라 부품의 `Equation Native`(MTEF) 스트림도 확인한다. 변환본의 빈 ProgID·`Unknown`도 이 경로로 판별한다. MTEF와 미리보기 그림을 대조해 판독한 선형 글을 원래 자리에 넣는다.
- **수식 그림:** OLE 개체 없이 WMF·EMF만 담긴 `w:drawing`·`w:pict`도 있다. `ole_equation.annotate_pictures`는 `MathType`·`Design Science` 서명과 metafile 형식을 확인한 뒤 `preview_math`로 읽은 글을 같은 속성으로 붙인다. 단위 안 그림이 모두 수식이고 읽혀야 하며, 글상자·OLE 개체를 담은 단위와 차트·캔버스·도형 묶음은 별도로 처리한다.
- **복합 그림 구분:** 서명만으로 수식 그림을 판정하지 않는다. [`metafile_text.composite`](../../../../scripts/tsg/RAN/formal/common/metafile_text.py)는 EMF+가 도형·글을 직접 그리거나 비트맵·복합 EMF를 담는 경우, 바깥 영숫자가 안쪽 WMF·EMF의 영숫자로 모두 덮이지 않는 경우를 복합 그림으로 본다. `docx_text.equation_image_data`는 이를 수식에서 제외해 `[FIGURE]`로 둔다. 본문·표·도식 안에 수식이 일부 들어 있다는 이유로 그림 전체를 수식으로 바꾸지 않는다.
- **UTF-16 수학 글자:** EMF의 `EMR_EXTTEXTOUTW` 기록에 담긴 기본 다국어 평면 밖 글자(`𝑃` = D835 DC43)는 UTF-16 대리 쌍을 한 글자로 디코딩한다. `metafile_text._pair_dx`는 두 코드 단위의 간격을 합친다. 반쪽별 변환으로 인한 UTF-8 기록 실패와 글자 간격 분리를 피한다.

WG별 입력 표본·변경 청크 수와 수식 판독의 실제 관측은 각 단계 가이드에 둔다. 위 설명은 공용 구현 계약이며 새 코퍼스 전수 검증 결과를 뜻하지 않는다.

## 2. 자료 유형별 검색

### 2.1 컬렉션 계층

```
질문에 맞는 컬렉션 선택
    ↓
┌────────────────────────────────────────────────────────┐
│  Tier 1: ran{N}_ts_sections      (절차/본문 텍스트)   │
│  Tier 2: ran{N}_ts_asn1_chunks   (IE SEQUENCE 구조)    │
│  Tier 3: ran{N}_ts_ie_descriptions (IE field 의미)     │
│  Tier 4: ran{N}_ts_capabilities  (cap 행 단위)         │
└────────────────────────────────────────────────────────┘
    ↓ 컬렉션별 검색 결과와 원문·판본 대조
답변 작성
```

위 도식은 검색에 사용할 수 있는 자료 계층을 나타낸다. 실제 조회는 해당 WG에서 구축한
컬렉션을 선택해 수행한다. 기본 의미검색 도구인 `board_semantic_probe.py`는 입력의
`collection`별로 결과를 반환하므로, 질문에 필요한 본문·IE 구조·필드 설명·Capability
자료를 조회하도록 probe를 구성한다.

### 2.2 컬렉션별 적용 WG와 당시 수량

아래 수량은 구축 당시 기록이며, 현행 실행 단계는 §3.2를 따른다. 각 PC의 실제 수량은 선택한 입력과 판본에 따라 달라진다.

RAN2 IE descriptions의 당시 기록은 이 표의 727건과 §5의 700건으로 나뉩니다. 현재 수량과 보존 여부는 같은 판본의 생성·적재 리포트 및 입력·포인트 ID를 대조해 확인합니다.

| Tier | RAN1 | RAN2 | RAN3 | RAN4 | RAN5 |
|---|---|---|---|---|---|
| 1 ts_sections | ✅ | ✅ | ✅ | ✅ | ✅ |
| 2 ts_asn1_chunks | (해당없음) | ✅ 2,365 | ✅ 2,995 | (해당없음) | (단계 미적용) |
| 3 ts_ie_descriptions | (해당없음) | ✅ 727 | (RAN3 docx pattern 다름, 추가 측정 필요) | (해당없음) | ✅ 3 |
| 4 ts_capabilities | (해당없음) | ✅ 1,716 | (해당없음) | (해당없음) | (38.306 형식 부재) |

## 3. 정책 위반 검출 (재발 방지 게이트)

### 3.1 자동 검증 도구

```bash
# 5 WG의 TS 원문 패턴 출현과 선언된 컬렉션의 패턴 포함 청크 수 보고
python3 scripts/common/validation/audit_extraction_completeness.py --all --all-collections
```

이 도구는 Spec 폴더마다 사전순 마지막 docx 한 개와 선언된 TS 본문·ASN.1 컬렉션을 읽는다.
`--all-collections`는 선언된 TDoc·CR·TR 컬렉션을 추가한다. 패턴 A~F의 원문 출현 횟수와
패턴을 포함한 청크 수를 보고하며, 조회 실패는 오류로 표시한다. RP 패턴 F는 TS 본문의
RP 번호 언급이며 RP-WID 원문 적재 검사가 아니다.

원문 출현 수와 청크 수는 대상·단위가 다르므로 그 비율을 추출 커버리지나 누락률로 해석하지 않는다.
도구 자체에는 PASS/FAIL 판정과 실패 종료 코드가 없다. Phase 완료 판단에는 같은 판본의
원본 항목 ID와 파싱·적재 포인트 ID를 대응시켜 PRESERVE 항목의 실제 보존을 확인한다.

### 3.2 Phase-7 정규 파이프라인 (메인 + 보조)

Phase-7은 본문 컬렉션과 WG별 보조 컬렉션을 아래 순서로 구축한다.

```bash
# Step 1: 메인 파이프라인 (TS Section VDB)
python3 scripts/tsg/RAN/formal/RAN{N}/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN{N}/phase-7/qdrant/01_load_qdrant.py

# Step 2: 보조 파이프라인 (ASN.1 / IE descriptions / Capability rows 별도 컬렉션 적재)
#   wrapper: scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py
python3 scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py --wg RAN{N} --apply
```

**ASN.1·IE descriptions·`_p12` 적재**는 [`apply_p1_to_wg.sync_collection`](../../../../scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py)을 사용한다. `chunkId`에서 point ID를 유도하고 중복 ID를 검사한다. 새 청크와 본문이 바뀐 청크는 임베딩해 업서트하고, 본문이 같은 청크는 벡터를 재사용해 payload를 갱신한다. 기본 호출은 입력 목록 밖의 기존 포인트를 보존한다.

P1.2의 `replace_specs` 호출은 선택한 규격마다 완전한 입력을 요구하고, 업서트 이후 그 규격의 기존 ID 중 새 목록에 없는 ID를 정리한다. 컬렉션 전체의 목록 밖 포인트를 정리하는 `prune=True`는 전체 입력과 복구 사본을 확인한 별도 호출에만 사용한다. 처리 중 실패하면 앞서 완료한 업서트·payload 갱신이 남을 수 있으므로, 재실행 시 입력과 컬렉션을 다시 대조한다.

**Capability 적재**는 RAN2 TS 38.306을 대상으로 별도 경로를 사용한다. [`p1_1c_extract_capability_rows.py`](../../../../scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py)는 `capability_source_bootstrap.prepare`로 원본 파일 SHA와 표의 실제 행을 대응시킨 기록을 준비하고, [`capability_source_rows.native_chunks`](../../../../scripts/tsg/RAN/formal/common/phase-7/capability_source_rows.py)로 그 기록을 검증해 행별 청크를 만든다. `--apply` 실행은 [`reconcile_capability_source_rows.reconcile`](../../../../scripts/tsg/RAN/formal/common/phase-7/reconcile_capability_source_rows.py)을 호출한다. `--apply`가 없으면 원본 행 기록과 추출 결과를 미리 확인하며 컬렉션을 갱신하지 않는다.

Capability 조정 도구는 쓰기 전에 컬렉션 전체의 payload·벡터와 파싱 산출물의 복구 사본을 저장하고, 원본·코드·기존 포인트가 준비 단계와 같은지 확인한다. 새 포인트와 변경된 포인트를 업서트한 뒤, 최초 전환에서는 검토 기록이 지정한 이전 ID만 정리한다. 이후 payload·벡터·파싱 산출물을 다시 읽어 기대값과 대조한다. 실패 시 자신이 변경한 범위의 복구를 시도하고, 동시 변경 때문에 복구 조건을 확인할 수 없으면 복구 사본과 실패 기록을 보존한다. 실행 중에는 해당 컬렉션과 파싱 산출물에 쓰는 다른 작업을 중지한다.

WG별 보조 단계 적용 매트릭스:

| WG | ASN.1 별도 컬렉션 (P7-V13) | IE descriptions 별도 컬렉션 (P7-V14) | Capability 별도 컬렉션 (P7-V15) |
|---|---|---|---|
| RAN1 | (해당없음, PHY) | (해당없음) | (해당없음) |
| RAN2 | ✅ 38.331/38.355 → ran2_ts_asn1_chunks | ✅ 38.331 → ran2_ts_ie_descriptions | ✅ 38.306 → ran2_ts_capabilities |
| RAN3 | ✅ 38.413/38.423/38.473/38.463 → ran3_ts_asn1_chunks | (해당없음, 패턴 부재) | (해당없음, 38.306 부재) |
| RAN4 | (해당없음, RF/EMC) | (해당없음) | (해당없음) |
| RAN5 | (단계 미적용) | ✅ 38.523-1/3 → ran5_ts_ie_descriptions | (해당없음) |

Phase-11의 TS 갱신도 메인 적재 후 같은 WG별 보조 단계를 호출한다. 보조 단계 실패는 `auxiliary_status`와 전체 갱신 상태에서 확인하고, 재실행 후 완료를 판단한다.

### 3.3 Phase 완료 게이트

`docs/tsg/RAN/formal/RAN{N}/phase-{3,6,7,8,9}/design-spec/*.md`에 다음 조건 강제:

- G1: chunk size (chunking_standards.md 참조 — HARD_MAX=6,500)
- G2: ASN.1 IE 본문 적재 (RAN2/3 phase-7) — `ran{N}_ts_asn1_chunks` 존재
- **G3**: IE field descriptions 표 적재 (RAN2 phase-7) — `ran{N}_ts_ie_descriptions` 존재 + 동일 판본의 원문 항목·파싱 청크·적재 ID 대조로 누락률 < 5% 확인
- **G4**: Capability 행 단위 chunk (RAN2 phase-7) — `ran{N}_ts_capabilities` 존재 (38.306 적용 시)
- G5: 위 패턴 보고를 확인하고, 같은 판본의 원본 항목 ID와 파싱·적재 포인트 ID 대조로 PRESERVE 항목의 보존을 검증한다. 패턴 보고만으로 완료를 판정하지 않는다.

## 4. 정책 변경 이력

아래 행은 당시의 선택안이며 현행 수집 지시가 아니다. 현행 RP-WID 범위는 §1.1의 정본 참조를 따른다.

| 카테고리 | 위치 | 적재 컬렉션 | 근거 |
|---|---|---|---|
| **E. RP-WID 본문** (선택) | RP-XXXXXX docx | `ran{N}_rp_tdocs` (별도 신설 — 우선순위 낮음) | 도입배경 직인용 |

당시 운영 목표인 “PRESERVE 카테고리 A~E 누락률 < 20%”는 이전 판단 기록으로 보존한다.
현행 보고 도구의 원문/청크 비율에는 이 판정을 적용하지 않으며, 현재 검증 절차는 §3.1을 따른다.

| 일자 | 변경 | 사유 |
|---|---|---|
| 2026-04-29 | ASN.1 760 섹션: main 에서 EXCLUDE → 별도 컬렉션 적재 | 4Q usecase 평가 — IE 본문 검색되지 않음 |
| 2026-04-29 | HARD_MAX 7,500 → 6,500 + tiktoken 정확 측정 | zero vector 36건 검출 |
| **2026-05-02** | **IE field descriptions 표 — EXCLUDE → 별도 컬렉션 적재** | RAN2 docx 755건 vs 컬렉션 0건 누락 검출 |
| **2026-05-02** | **Capability 행 단위 — 별도 컬렉션 적재 도입** | 38.306 P1.2 split만으로는 행 매칭 약함 |
| **2026-05-02** | **PRESERVE 화이트리스트 명문화** (본 standards) | 정규 프로세스 누락 패턴 재발 방지 |
| **2026-05-04** | **chunker.py stale `tokenCount` 버그 수정** (split_existing_chunk 항상 tiktoken 재측정 + `_force_split_by_chars` last-resort) | HARD_MAX 분할 후 잔여 위반 2,579 → 0. payload field 신뢰가 silent skip 야기 |

## 5. 5 WG Spec 정정 의무

본 standards에 따라 5 WG의 phase-{3,6,7,8,9} spec md 모두 다음 정책 추가:

- P7-V11 HARD_MAX = 6,500 토큰
- P7-V12 EMBEDDING_MODEL = 인코더 선언(`embedding_registry`)에서 가져온다 — 파서·검색기·적재기의 인코더와 청커 토크나이저가 같은 선언을 따르는지 함께 확인한다. 현재 청커의 bge-m3 선택과 모델 교체 절차는 [청킹 표준 §6.3](chunking_standards.md)을 따른다
- **P7-V13**: ASN.1 IE 본문 — 별도 컬렉션 적재 (RAN2/3 적용)
- **P7-V14**: IE field descriptions 표 — 별도 컬렉션 적재 (RAN2 적용)
- **P7-V15**: Capability 행 단위 — 별도 컬렉션 적재 (RAN2 38.306 적용)

### 당시 정착 기록

| WG | P7-V13 (ASN.1) | P7-V14 (IE desc) | P7-V15 (Cap) | 정착 상태 |
|---|---|---|---|---|
| RAN1 | N/A (PHY) | N/A | N/A | ⏳ 사용자 직접 (`ran1_user_guide.md`) |
| RAN2 | ✅ 2,365 chunks | ✅ 700 chunks | ✅ 1,716 rows | ✅ |
| RAN3 | ✅ 2,995 chunks | N/A (38.4xx 패턴 부재) | N/A | ✅ |
| RAN4 | N/A (RF/EMC) | N/A | N/A | ✅ |
| RAN5 | N/A (3건 미만) | ✅ 3 chunks (P7-V16) | N/A | ✅ |

위 표의 수량과 RAN1 사용자 직접 정정·`ran1_user_guide.md` 표기는 당시 기록이다. 현행 작업은 아래 위임 규약을 따르며, 해당 옛 가이드를 현재 실행 지시로 사용하지 않는다.

> **Spec 문서의 수정 권한은 5 WG에 동일하게 적용한다.** RAN1~5 모두 형식·측정값 수정과 의미 변경을 에이전트가 판단하며 [AGENTS.md §3.1](../../../../AGENTS.md)을 따른다.
> 원문·현행 Spec·실행 코드·실측을 대조하고 변경 이유·영향 범위를 기록한다. 관련 Spec·코드·산출물·문서를 함께 정합화하며 실제 실행과 반례·회귀 검사로 검증한다.

## 6. 참조

- `docs/tsg/build/standards/chunking_standards.md` (chunk 크기 정책)
- `docs/tsg/build/standards/reembedding_policy.md` (재임베딩 정책)
- `docs/tsg/build/standards/data_collection_scope.md` (자료 유형별 처리 경로와 각 PC의 수집 범위 선택)
- `scripts/common/validation/audit_extraction_completeness.py` (검증 도구)
