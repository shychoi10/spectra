# Step-1: TS Parsing & JSON-LD Generation

## 개요

23개 3GPP RAN3 TS(38.4xx)의 release별 DOCX 문서(115 spec-release)에서 Section 계층 구조, Table/Figure 메타데이터, 교차 참조를 추출하고 JSON-LD 인스턴스를 생성한다.

### 파싱 결과의 저장과 복구

`parse_ts_docx.py`는 단일 파일의 원자적 교체에 더해, release별 파싱 JSON·`parse_summary_release.json`·건너뛴 release의 이전 결과 삭제를 한 묶음으로 준비해 게시한다. 게시 중 예외나 `KeyboardInterrupt`가 발생하면 공용 게시 함수가 이미 바뀐 파일의 이전 상태를 복원한다. 이 절차는 프로세스의 예외 처리를 이용하므로, 전원 차단이나 강제 종료 뒤에는 결과와 요약을 재검사한 뒤 재실행한다. 이 묶음의 범위는 파서 JSON이며, 후속 변환과 DB 적재는 각 단계에서 검증한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | TS DOCX 파싱 | ✅ 완료 |
| 1-2 | JSON-LD 인스턴스 생성 | ✅ 완료 |
| 1-3 | JSON-LD 검증 | ✅ 완료 |

## 파이프라인

```
TS DOCX (23 spec × 5 release = 115 spec-release)
        │
        ▼
┌─────────────────────────────────────┐
│  1. Heading 스타일 감지             │
│     Heading 1~7, 8 (Annex)         │
│     (6/7: 개발 입력 관측 0건)            │
│  2. Section 번호 추출               │
│     숫자형 (5.1.3.2), 알파벳 (A.1) │
│  3. 부모 탐지 (번호상 조상)         │
│  4. Void Section 감지               │
│  5. Table/Figure 캡션 파싱          │
│  6. 교차 참조 패턴 감지             │
│     "clause X", "38.XXX, Section X" │
│  7. ASN.1 코드 감지 (3개 TS)        │
│     38.413, 38.423, 38.473          │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (generate_ts_jsonld)  │
│  - Sections (16,281개)              │
│  - TSTables (64개)                  │
│  - TSFigures (1,924개)              │
│  - Spec Extensions (115개)          │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 검증 (validate_ts_jsonld)  │
│  - 무결성 검증 (ID 유일성, 부모)    │
│  - 통계 검증 (기대 수량 일치)       │
│  - 계층 검증 (level 관계)           │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD Instances (18,384개, 4파일, 7,466 KB)
```

## RAN3 TS 파싱 특성

| 항목 | RAN3 | 비고 |
|------|------|------|
| TS 수 | **23** (38.4xx) | Interface별 개별 TS. 38.475 는 `Rel-*` 디렉토리가 없어 제외 |
| Section | **4,018** | |
| 최대 TS | **38.473** (1,053) | F1AP 프로토콜. 38.413(NGAP)은 1,050 |
| Heading depth | **1~5** | Heading 6/7 미사용 |
| TSTable | **12** | 극소수 (캡션 기반) |
| TSFigure | **493** | |
| Void Section | **158** | 3.9% |
| Cross-reference | **116** (Section), **205** (Spec) | Section 참조 적음 |
| ASN.1 | **3개 TS** (PL 스타일) | Section 미생성 |
| 소형 TS | **13개 (57%)** | headings < 50 |
| 제외 spec | **38.475** | `Rel-*` 디렉토리 없음 (`excluded_specs`) |

> 위 표와 아래 「RAN3 고유 특성」의 수치는 spec 마다 가장 높은 release(23개 모두 Rel-19)의 `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/ts_{spec}_Rel-19.json` 의 `stats`(`sections` · `tables` · `figures` · `void_sections` · `total_references` · `total_references_spec`)를 더한 것이다. Heading depth · ASN.1 행은 이 합계에서 나온 값이 아니다.

## Stage 1-1: TS DOCX 파싱

### 파싱 전략

- **Heading 스타일**: Heading 1~7과 Heading 8(Annex)을 감지하고 `H6` 별칭도 지원한다. 개발 당시 입력에서는 Heading 6/7이 관측되지 않았다
- **Section 번호 추출**: 숫자형 (5.1.3.2) 및 알파벳형 (A, A.1) 패턴
- **부모 탐지**: 부모는 존재하는 가장 가까운 번호상 조상 절이다(`4.2.1.7` 의 부모를 `4.2.1` · `4.2` · `4` 순으로 찾는다). 같은 번호가 여럿이면 앞에서 가장 가까운 절을, 앞에 없으면 뒤에서 처음 나오는 절을 부모로 지정한다. 제목 스타일 수준은 원문이 같은 깊이의 절에 다른 스타일을 쓰므로 부모의 증거가 아니며, 번호 문법 밖의 제목과 조상이 하나도 없는 절만 수준 스택으로 정한다. 정본 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `build_hierarchy`. 부모를 정한 뒤 `level` 을 그 트리의 깊이로 다시 매긴다(부모 없음 = 1, 부모가 있으면 부모 + 1). 그래서 level 1 과 부모 없음이 같은 뜻이고, 스타일이 Heading 1 인 부속서 절 `A.1` 은 부모 `A` 아래 level 2 가 된다.
- **번호 되살림**: 번호 문법에 맞지 않는 제목(오타 · 번호 뒤 공백 누락)은 버리지 않고, 문서 순서가 그 번호를 바로 다음 자리로 증명할 때만 절로 세운다(`Recovered section number` Warning). 증명이 안 되면 `Invalid section number` Warning 을 남기고 절을 만들지 않는다. 정본 = 같은 모듈의 `HeadingSequence.recover`.
- **본문 스타일 제목**: 제목 스타일이 아닌 문단(주로 `Normal`)이 `번호<탭>제목` 꼴이고 문서 순서가 그 번호를 바로 다음 자리로 증명하면 절로 세운다(`Promoted non-heading paragraph` Warning). 두 경우는 순서만으로 본문 문단과 가를 수 없어, 뒤따르는 문단 가운데 처음 나오는 번호 문단을 증거로 더 본다. 하나는 마디가 하나뿐인 번호로, 직전 절이 속한 장의 다음 장 자리이고 그 번호 문단이 자식(`7` 뒤의 `7.1`)이어야 한다. 다른 하나는 번호와 제목을 탭이 아니라 빈칸으로 가른 문단으로, 그 번호 문단이 자식이거나 그 번호 또는 조상의 다음 형제(`11.3.1.7` 뒤의 `11.3.2`)여야 한다. 자식만 증거로 보면 자식이 없는 잎 절(38.104 `11.3.1.7`)이 빠진다. 번호가 점으로 끝나는 문단(`7.<탭>…` · `7.1.<탭>…`)은 절이 아니라 번호 목록이라 받지 않는다(RAN5 38.533 · 38.521-1 의 시험 절차 단계는 순서와 자식 증거를 모두 갖춘다). TH · TF · toc 스타일은 보지 않는다. 정본 = 같은 모듈의 `HeadingSequence.promote`.
- **제목 스타일의 표 · 그림 제목과 문장**: 제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN3 에서는 이 판정으로 바뀐 표 · 그림이 없다.
  - 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.
- **부속서 머리**: 부속서 스타일(이 WG의 `ANNEX_STYLES`는 Heading 8) 문단은 머리 꼴(`Annex A (informative): Change history`)이면 부속서 문자와 제목으로, 아니면 일반 번호 문법으로 읽는다(`A.1<탭>제목` 은 하위 절 `A.1`). 둘 다 아니면 절로 세우지 않는다 — 제목 문단을 앞 두 글자에서 잘라 `Ex` 같은 절로 읽지 않는다. 제목 없이 `Annex G (normative):` 로 끝나는 머리는 바로 다음 문단이 제목이면 그 문단을 제목으로 가져가고 본문에서 뺀다(`Annex title from next paragraph` Warning). 다음 문단이 번호 문단 · 부속서 머리 · TH/TF/toc 스타일이면 가져가지 않는다. 제외 절 판정(변경 이력 · References)은 가져온 제목으로 한다. 정본 = `split_annex_heading` · `HeadingSequence.take_annex_title`.
- **Void 감지**: 제목 또는 본문이 "Void"만 포함하는 Section (가장 높은 release 기준 158개, 3.9%)
- **중복 제목**: 같은 번호의 제목이 다시 나오면 경고(`Duplicate section ID`)를 남기고, 뒤따르는 본문·표·그림은 그 번호로 이미 만든 절에 붙인다. 직전 절에 붙이거나 버리지 않는다(`section_by_id`).
- **Table/Figure**: 캡션 파싱으로 번호를 추출하고, 캡션이 실제로 놓인 절에 붙인다(`enclosing_section_id`). 원문의 표·그림 번호가 절 번호와 어긋나는 경우(원문 번호 오류 · 절 이동 뒤 번호 미갱신)가 있어 번호는 캡션 앞에 절이 없을 때만 대신 쓴다. Table은 극소수(12개)
- **교차 참조**: 읽기 규칙의 정본 = `scripts/tsg/RAN/formal/common/ts_citation.py`(다섯 WG 파서 공통). 다른 문서를 가리키는 인용을 먼저 전부 떼어 낸 뒤, 남은 본문에서만 자기 문서 절(`clause` · `subclause` · `Section` · 복수 머리말 · `Annex`)을 읽는다. 다른 문서의 절은 그 문서가 범위 안이고 그 절이 같은 release 에 실재할 때만 간선이 된다. 변경 이력 절의 표 칸은 읽지 않는다.
  - 주의: 다른 문서 인용을 하나라도 놓치면 그 절이 **자기 문서의 같은 번호 절**로 해소된다. 없는 간선이 아니라 다른 간선이 생기므로 수로는 드러나지 않는다. 고친 뒤에는 늘고 준 간선의 표본을 원문에 대어 본다.
  - 주의: 문서와 머리말 사이에 쉼표나 여는 괄호가 낄 수 있다(`TS 38.213 [13] (clauses 9 and 10)`). 괄호를 건너지 못하면 38.331 의 IE 절이 자기 문서 9 · 10 절을 가리키게 된다.
  - 주의: 참고문헌 번호가 `of` 없이 절 번호 바로 뒤에 붙을 수 있다(`Annex A.3.3 [15]` · `clause 6.2.3G [4]`). 이 꼴을 다른 문서 인용으로 떼어 내지 않으면 [15] 문서의 A.3.3 이 자기 문서의 A.3.3 으로 해소된다. 문서가 적힌 인용(`TS 38.213 clause 7.7.1 [6]`)을 먼저 떼어 낸 뒤 맨 마지막에 읽는다.
  - 주의: 절 번호 판정은 글자 접미사(`5.3B.1.2`) · 변형 꼬리(`6.2.2_1.3`) · 대시 꼬리(`4.2-1`) · 글자 하나인 끝 마디(`9.A`)를 포함한다. 끝 마디를 놓치면 `clause 9.A, clause 9.1.5` 의 사슬이 끊겨 뒤 번호가 자기 문서 절로 읽힌다. 실재하지 않는 꼬리와 끝 마디(표 번호 `4.2-1` · 자리표시 `8.2.X` · 오타 `9.2.A`)는 뗀 절로 잇고, 다른 번호로 짐작하지 않는다.
  - 주의: 나열(`clauses 5, 6 and 7` · `7.5.2/7.6.2` · `4 through 6`) 전체가 한 문서를 가리키고, 범위는 사이 절까지 편다. 번호와 `of/in 문서` 사이에서는 괄호 속 절 제목과 표 번호만 건너뛴다.
  - 주의: 정규식의 공백 · 이음말은 각 분기의 한 위치에서만 일치시킨다. 두 위치에서 같은 공백과 일치할 수 있으면 긴 나열에서 매치가 실패할 때 갈래가 이음말마다 두 배로 늘어 파서가 멈춘다.
- **ASN.1**: 38.413(NGAP), 38.423(XnAP), 38.473(F1AP) — PL 스타일로 Section 미생성
- **38.475 제외**: `source/38.475/` 에는 `Rel-*` 디렉토리 없이 `.doc` 배포본과 zip 이 spec 디렉토리 바로 아래에만 있다. `ts_release_slots.release_scope` 가 이 spec 을 `excluded_specs`(`no Rel-* subdir (legacy/Phase-0 gap)`)로 돌리고 파싱하지 않는다

> 주의: 범위 제목(`3 to 7<탭>Void` · `9.2.3.96 - 9.2.3.99<탭>Void`)은 절 하나가 아니라 비워 둔 번호 묶음이라 절로 세우지 않는다. `split_heading` 이 범위를 한 덩어리 번호로 돌려주고 번호 판정이 거절하므로 `Invalid section number` Warning 으로만 남는다. 그래서 Void Section 수에 들어가지 않고, 범위 안의 번호마다 Void 절을 만들지도 않는다. 현재 산출에서 11건이다(38.423 2 · 38.460 · 38.462 · 38.463 각 3). 정본 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `_RANGE_HEAD_RE`.

### RAN3 고유 특성

- **소형 TS 13개 (57%)**: 섹션 수 3~12개 수준의 소형 Interface layer TS가 다수
- **대형 TS 3개**: 38.473(1,053), 38.413(1,050), 38.423(829) — 전체 Section의 73.0% 점유
- **Table 캡션 극소**: ASN.1 기반 IE 정의가 대부분이라 캡션 형식 Table이 12개뿐
- **Void 비율 높음**: 158개 (3.9%)

### 입력

```
# release 범위는 source에서 정하며 대응 derived의 변환 DOCX도 후보로 읽는다
# spec 디렉토리 바로 아래 파일은 release 입력으로 읽지 않는다
data/corpus/tsg/RAN/formal/TS/RAN3/{source,derived}/{spec_number}/{release}/{filename}.docx
```

23개 TS, spec 마다 가장 높은 release 의 파싱 결과:

| Spec | release | 버전 | 파트 수 | 섹션 | 표 | 그림 | 본문 파일 |
|------|---------|------|-------:|-----:|---:|----:|-----------|
| 38.401 | Rel-19 | 19.2.0 | 1 | 240 | 0 | 98 | `38401-j20.docx` |
| 38.410 | Rel-19 | 19.2.0 | 1 | 82 | 0 | 2 | `38410-j20.docx` |
| 38.411 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38411-j00.docx` |
| 38.412 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38412-j00.docx` |
| 38.413 | Rel-19 | 19.2.0 | 1 | 1,050 | 4 | 118 | `38413-j20.docx` |
| 38.414 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38414-j00.docx` |
| 38.415 | Rel-19 | 19.1.0 | 1 | 89 | 0 | 9 | `38415-j10.docx` |
| 38.420 | Rel-19 | 19.1.0 | 1 | 84 | 1 | 3 | `38420-j10.docx` |
| 38.421 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38421-j00.docx` |
| 38.422 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38422-j00.docx` |
| 38.423 | Rel-19 | 19.2.0 | 1 | 829 | 2 | 87 | `38423-j20.docx` |
| 38.424 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38424-j00.docx` |
| 38.425 | Rel-19 | 19.1.0 | 1 | 111 | 0 | 7 | `38425-j10.docx` |
| 38.455 | Rel-19 | 19.1.0 | 1 | 302 | 3 | 32 | `38455-j10.docx` |
| 38.460 | Rel-19 | 19.0.0 | 1 | 3 | 0 | 0 | `38460-j00.docx` |
| 38.461 | Rel-19 | 19.0.0 | 1 | 8 | 0 | 0 | `38461-j00.docx` |
| 38.462 | Rel-19 | 19.0.0 | 1 | 4 | 0 | 0 | `38462-j00.docx` |
| 38.463 | Rel-19 | 19.0.0 | 1 | 4 | 0 | 0 | `38463-j00.docx` |
| 38.470 | Rel-19 | 19.1.0 | 1 | 69 | 0 | 2 | `38470-j10.docx` |
| 38.471 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38471-j00.docx` |
| 38.472 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38472-j00.docx` |
| 38.473 | Rel-19 | 19.2.0 | 1 | 1,053 | 2 | 129 | `38473-j20.docx` |
| 38.474 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38474-j00.docx` |
| **합계** | | | **23** | **4,018** | **12** | **493** | |

> 표의 수치는 `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary_release.json` 의 `per_spec_release` 에서 spec 마다 가장 높은 release 항목의 `version` · `parts` · `sections` · `tables` · `figures` 를 옮긴 것이고, 본문 파일 이름은 같은 release 디렉토리에 `ts_release_slots.body_parts` 를 돌려 얻었다.

> 본문 판본·파트 선택은 [TS 본문 선택 공통 계약](../../../../build/standards/extraction_policy.md#ts-body-parts)을 따른다. `find_body_parts`는 공통 `body_parts`를 호출하며, 이 WG의 실제 입력·분할 배치·파싱 결과는 아래에 기록한다.

### 출력

**release-aware (현행)**: 입력이 `data/corpus/tsg/RAN/formal/TS/RAN3/source/{spec}/{release}/`로 release별 디렉토리 분리되어, 파서는 **spec×release 단위**로 파일을 생성한다. 파일명은 `ts_{spec}_{release}.json`(release 키 포함, spec 번호는 점 `.` 유지)이며, 한 spec이 여러 release에 존재하면 release 수만큼 파일이 나온다(현행 **115 spec-release**).

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN3/
├── ts_38.401_Rel-15.json … ts_38.401_Rel-19.json
├── ts_38.413_Rel-15.json … ts_38.413_Rel-19.json   # NGAP
├── ts_38.423_Rel-15.json … ts_38.423_Rel-19.json   # XnAP
├── ts_38.473_Rel-15.json … ts_38.473_Rel-19.json   # F1AP
├── …                          # spec × release 조합당 1파일 (총 115)
└── parse_summary_release.json # release-aware 전체 통계
```

> release별 보유 분포: Rel-15 23 / Rel-16 23 / Rel-17 23 / Rel-18 23 / Rel-19 23 = 115 spec-release(23 distinct spec × 5 release). 38.4xx 24개 중 **38.475는 제외**(`excluded_specs`): `data/corpus/tsg/RAN/formal/TS/RAN3/source/38.475/` 에는 `Rel-*` 디렉토리 없이 `.doc` 배포본만 spec 디렉토리 바로 아래에 있어(Phase-0 데이터 수집 공백) release별 파싱 대상이 아니다. 따라서 release-aware baseline은 23 spec 기준이다.

### 결과 요약

`parse_summary_release.json` 의 `total`(115 spec-release 합):

| 항목 | 수 | `total` 키 |
|------|-----|-----------|
| spec-release | 115 | `spec_releases` |
| spec | 23 | `specs` |
| Section | 16,281 | `sections` |
| TSTable | 64 | `tables` |
| TSFigure | 1,924 | `figures` |
| Void Section | 660 | `void_sections` |
| 절 참조 | 934 | `references` |
| TS 참조 | 1,059 | `references_spec` |
| Warnings | 23 | `warnings` |

## Stage 1-2: JSON-LD 인스턴스 생성

### ID 패턴 (Spec S6)

| 클래스 | 패턴 | 예시 |
|--------|------|------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.413-Rel-15-8.2.1` |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.413-Rel-15-T8.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.413-Rel-15-F8.2-1` |

### 출력 파일

출력 위치는 `ontology/output/tsg/RAN/formal/instances/phase-3/RAN3/release-aware/` 이다.

| 파일 | 크기 | 인스턴스 | 설명 |
|------|------|----------|------|
| `sections.jsonld` | 6,794 KB | 16,281 | Section 노드 (계층, 참조 포함) |
| `ts_tables.jsonld` | 18 KB | 64 | TSTable 노드 |
| `ts_figures.jsonld` | 593 KB | 1,924 | TSFigure 노드 |
| `spec_extensions.jsonld` | 61 KB | 115 | spec-release 별 Spec → Section `hasSection` 관계 |
| **합계** | **7,466 KB** | **18,384** | |

### 관계 생성 규칙

| 관계 | 조건 |
|------|------|
| `belongsToSpec` | 모든 Section -> 소속 Spec |
| `hasSection` | Spec -> level 1 Section만 |
| `parentSection` / `hasSubSection` | level > 1인 Section <-> 부모 Section |
| `containsTable` / `tableInSection` | Section <-> 해당 Section의 Table |
| `containsFigure` / `figureInSection` | Section <-> 해당 Section의 Figure |
| `referencesSection` / `referencedBySection` | Section <-> 참조 대상 Section |

## Stage 1-3: JSON-LD 검증

### 검증 규칙 (Spec S10)

| 카테고리 | 규칙 | 결과 |
|----------|------|------|
| 무결성 | Section ID 유일성 | ✅ PASS |
| 무결성 | 부모 Section 존재 | ✅ PASS |
| 무결성 | Spec 존재 | ✅ PASS |
| 무결성 | Table/Figure -> Section 연결 | ✅ PASS |
| 통계 | 기대 수량 일치 | ✅ PASS |
| 계층 | child level = parent level + 1 | ✅ PASS |
| 계층 | level 1은 부모 없음 | ✅ PASS |
| 계층 | level 1만 Spec에 연결 | ✅ PASS |

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/parse_ts_docx.py` | TS DOCX 파싱 |
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/generate_ts_jsonld.py` | JSON-LD 생성 |
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/validate_ts_jsonld.py` | JSON-LD 검증 |

## 실행 방법

```bash
# 1. TS DOCX 파싱
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/parse_ts_docx.py

# 2. JSON-LD 생성
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/generate_ts_jsonld.py

# 3. JSON-LD 검증
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/validate_ts_jsonld.py
```

## 파일 위치

```
data/corpus/tsg/RAN/formal/TS/RAN3/{source,derived}/{spec}/{release}/  # source 기준 release 범위·두 슬롯 DOCX 선택 (38.475 제외 → 23 spec)
ontology/
├── output/tsg/RAN/formal/
│   ├── parsed_ts/RAN3/                                      # 중간 결과: ts_{spec}_{release}.json (115) + parse_summary_release.json
│   └── instances/phase-3/RAN3/
│       └── release-aware/                                   # 최종 결과(release-aware): 4개 JSON-LD
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Step-3: Validation](step3_validation.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | 초기 파싱 완료 (4,044 Section, 12 Table, 498 Figure) |
| 2026-04-06 | Void Section 감지 (155개) |
| 2026-04-06 | 교차 참조 감지 (referencesSection 119, referencesSpec 202) |
| 2026-04-06 | JSON-LD 검증 8/8 규칙 PASS |
| 2026-06-10 | release-aware 전환: release별 final 버전 파싱, sectionId에 release 토큰 포함, Spec 노드 spec×release 분리, specInRelease/specRelease 추가. Neo4j 재적재는 보류 |
| 2026-10-17 | 다른 문서 인용 읽기 규칙(`ts_citation`, 「교차 참조」 항목) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 495→934(더해진 것 452 · 빠진 것 13) · REFERENCES_SPEC 939→1,059, Section · 표 · 그림 · 계층은 그대로(구조 파일 115개 차이 0). 빠진 것은 다른 문서의 절 인용(`Section 6 of IETF RFC 5905`)을 제 TS 의 절로 잇던 간선이다. 다른 TS 를 가리키는 절 간선 21→83. CQ 49/49 PASS |
