# Step-1: TS Parsing & JSON-LD Generation

## 개요

8개 3GPP RAN1 TS DOCX 문서에서 Section 계층 구조, Table/Figure 메타데이터, 교차 참조를 추출하고 JSON-LD 인스턴스를 생성한다.

> 파서 · 생성 · 검증은 release 마다 final 판을 모두 읽는다(36 spec-release). ID 패턴은 `{specNumber}-{release}-{sectionNumber}`(예 `38.214-Rel-15-5.1.3.2`)로 release 를 포함한다. 이 문서의 수치는 모두 이 release-aware 산출 기준이다(Section 3,949 / TSTable 2,376 / TSFigure 50). Neo4j 에 적재된 Section · TSTable · TSFigure 수와 절 제목도 이 산출과 같다.

이하 수치와 PASS 표는 기존 release-aware 파싱·적재 실행의 기록이다. 새 입력은 아래 명령으로 처리하고 생성된 통계와 검증 결과를 함께 대조한다.

### 파싱 결과의 저장과 복구

`parse_ts_docx.py`는 단일 파일의 원자적 교체에 더해, release별 파싱 JSON·`parse_summary_release.json`·건너뛴 release의 이전 결과 삭제를 한 묶음으로 준비해 게시한다. 게시 중 예외나 `KeyboardInterrupt`가 발생하면 공용 게시 함수가 이미 바뀐 파일의 이전 상태를 복원한다. 이 절차는 프로세스의 예외 처리를 이용하므로, 전원 차단이나 강제 종료 뒤에는 결과와 요약을 재검사한 뒤 재실행한다. 이 묶음의 범위는 파서 JSON이며, 후속 변환과 DB 적재는 각 단계에서 검증한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | TS DOCX 파싱 | ✅ 완료 |
| 1-2 | JSON-LD 인스턴스 생성 | ✅ 완료 |
| 1-3 | JSON-LD 검증 | ✅ 완료 |

## 파이프라인

```text
TS DOCX (8개, Tier 1+2+4)
        │
        ▼
┌─────────────────────────────────────┐
│  1. Heading 스타일 감지             │
│     Heading 1-6, H6, Heading 8-9   │
│  2. Section 번호 추출               │
│     숫자형 (5.1.3.2), 알파벳 (A.1) │
│  3. 부모 탐지 (번호상 조상)         │
│  4. Void Section 감지               │
│  5. Table/Figure 캡션 파싱          │
│  6. 교차 참조 패턴 감지             │
│     "clause X", "38.XXX, Section X" │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  JSON-LD 생성 (generate_ts_jsonld)  │
│  - Sections (3,949개)               │
│  - TSTables (2,376개)               │
│  - TSFigures (50개)                 │
│  - Spec Extensions (36개)           │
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
JSON-LD Instances (6,411개, 4파일, 3,119 KB)
```

## Stage 1-1: TS DOCX 파싱

### 파싱 전략

- **Heading 스타일**: Heading 1-6, H6 (custom), Heading 8-9 (Annex) 감지
- **Section 번호 추출**: 숫자형 (5.1.3.2) 및 알파벳형 (A, A.1) 패턴
- **부모 탐지**: 부모는 존재하는 가장 가까운 번호상 조상 절이다(`4.2.1.7` 의 부모를 `4.2.1` · `4.2` · `4` 순으로 찾는다). 같은 번호가 여럿이면 앞에서 가장 가까운 것이, 앞에 없으면 뒤에서 처음 나오는 것이 부모로 선택된다. 제목 스타일 수준은 원문이 같은 깊이의 절에 다른 스타일을 쓰므로 부모의 증거가 아니며, 번호 문법 밖의 제목과 조상이 하나도 없는 절만 수준 스택으로 정한다. 정본 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `build_hierarchy`. 부모를 정한 뒤 `level` 을 그 트리의 깊이로 다시 매긴다(부모 없음 = 1, 부모가 있으면 부모 + 1). 그래서 level 1 과 부모 없음이 같은 뜻이고, 스타일이 Heading 1 인 부속서 절 `A.1` 은 부모 `A` 아래 level 2 가 된다.
- **번호 복원**: 번호 문법에 맞지 않는 제목(오타 · 번호 뒤 공백 누락)은 버리지 않고, 문서 순서가 그 번호를 바로 다음 자리로 증명할 때만 절로 세운다(`Recovered section number` Warning). 증명이 안 되면 `Invalid section number` Warning 을 남기고 절을 만들지 않는다. 정본 = 같은 모듈의 `HeadingSequence.recover`.
- **본문 스타일 제목**: 제목 스타일이 아닌 문단(주로 `Normal`)이 `번호<탭>제목` 꼴이고 문서 순서가 그 번호를 바로 다음 자리로 증명하면 절로 세운다(`Promoted non-heading paragraph` Warning). 두 경우는 순서만으로 본문 문단과 가를 수 없어, 뒤따르는 문단 가운데 처음 나오는 번호 문단을 증거로 더 본다. 하나는 마디가 하나뿐인 번호로, 직전 절이 속한 장의 다음 장 자리이고 그 번호 문단이 자식(`7` 뒤의 `7.1`)이어야 한다. 다른 하나는 번호와 제목을 탭이 아니라 빈칸으로 가른 문단으로, 그 번호 문단이 자식이거나 그 번호 또는 조상의 다음 형제(`11.3.1.7` 뒤의 `11.3.2`)여야 한다. 자식만 증거로 보면 자식이 없는 잎 절(38.104 `11.3.1.7`)이 빠진다. 번호가 점으로 끝나는 문단(`7.<탭>…` · `7.1.<탭>…`)은 절이 아니라 번호 목록이라 받지 않는다(RAN5 38.533 · 38.521-1 의 시험 절차 단계는 순서와 자식 증거를 모두 갖춘다). TH · TF · toc 스타일은 보지 않는다. 정본 = 같은 모듈의 `HeadingSequence.promote`.
- **제목 스타일의 표 · 그림 제목과 문장**: 제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN1 에서는 이 판정으로 바뀐 표 · 그림이 없다.
  - 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.
- **부속서 머리**: 부속서 스타일(Heading 8/9) 문단은 머리 꼴(`Annex A (informative): Change history`)이면 부속서 문자와 제목으로, 아니면 일반 번호 문법으로 읽는다(`A.1<탭>제목` 은 하위 절 `A.1`). 둘 다 아니면 절로 세우지 않는다 — 제목 문단을 앞 두 글자에서 잘라 `Ex` 같은 절로 읽지 않는다. 제목 없이 `Annex G (normative):` 로 끝나는 머리는 바로 다음 문단이 제목이면 그 문단을 제목으로 가져가고 본문에서 뺀다(`Annex title from next paragraph` Warning). 다음 문단이 번호 문단 · 부속서 머리 · TH/TF/toc 스타일이면 가져가지 않는다. 제외 절 판정(변경 이력 · References)은 가져온 제목으로 한다. 정본 = `split_annex_heading` · `HeadingSequence.take_annex_title`.
- **Void 감지**: 제목 또는 본문이 "Void"만 포함하는 Section
- **중복 제목**: 같은 번호의 제목이 다시 나오면 경고(`Duplicate section ID`)를 남기고, 뒤따르는 본문·표·그림은 그 번호로 이미 만든 절에 붙인다. 직전 절에 붙이거나 버리지 않는다(`section_by_id`).
- **Table/Figure**: 캡션 파싱으로 번호를 추출하고, 캡션이 실제로 놓인 절에 붙인다(`enclosing_section_id`). 원문의 표·그림 번호가 절 번호와 어긋나는 경우(원문 번호 오류 · 절 이동 뒤 번호 미갱신)가 있어 번호는 캡션 앞에 절이 없을 때만 대신 쓴다
- **교차 참조**: 읽기 규칙의 정본 = `scripts/tsg/RAN/formal/common/ts_citation.py`(다섯 WG 파서 공통). 다른 문서를 가리키는 인용을 먼저 전부 떼어 낸 뒤, 남은 본문에서만 자기 문서 절(`clause` · `subclause` · `Section` · 복수 머리말 · `Annex`)을 읽는다. 다른 문서의 절은 그 문서가 범위 안이고 그 절이 같은 release 에 실재할 때만 간선이 된다. 변경 이력 절의 표 칸은 읽지 않는다.
  - 주의: 다른 문서 인용을 하나라도 놓치면 그 절이 **자기 문서의 같은 번호 절**로 해소된다. 없는 간선이 아니라 다른 간선이 생기므로 수로는 드러나지 않는다. 고친 뒤에는 늘고 준 간선의 표본을 원문에 대어 본다.
  - 주의: 문서와 머리말 사이에 쉼표나 여는 괄호가 낄 수 있다(`TS 38.213 [13] (clauses 9 and 10)`). 괄호를 건너지 못하면 38.331 의 IE 절이 자기 문서 9 · 10 절을 가리키게 된다.
  - 주의: 참고문헌 번호가 `of` 없이 절 번호 바로 뒤에 붙을 수 있다(`Annex A.3.3 [15]` · `clause 6.2.3G [4]`). 이 꼴을 다른 문서 인용으로 떼어 내지 않으면 [15] 문서의 A.3.3 이 자기 문서의 A.3.3 으로 해소된다. 문서가 적힌 인용(`TS 38.213 clause 7.7.1 [6]`)을 먼저 떼어 낸 뒤 맨 마지막에 읽는다.
  - 주의: 절 번호 판정은 글자 접미사(`5.3B.1.2`) · 변형 꼬리(`6.2.2_1.3`) · 대시 꼬리(`4.2-1`) · 글자 하나인 끝 마디(`9.A`)를 포함한다. 끝 마디를 놓치면 `clause 9.A, clause 9.1.5` 의 사슬이 끊겨 뒤 번호가 자기 문서 절로 읽힌다. 실재하지 않는 꼬리와 끝 마디(표 번호 `4.2-1` · 자리표시 `8.2.X` · 오타 `9.2.A`)는 뗀 절로 잇고, 다른 번호로 짐작하지 않는다.
  - 주의: 나열(`clauses 5, 6 and 7` · `7.5.2/7.6.2` · `4 through 6`) 전체가 한 문서를 가리키고, 범위는 사이 절까지 편다. 번호와 `of/in 문서` 사이에서는 괄호 속 절 제목과 표 번호만 건너뛴다.
  - 주의: 정규식의 공백 · 이음말은 각 분기의 한 위치에서만 일치시킨다. 두 위치에서 같은 공백과 일치할 수 있으면 긴 나열에서 매치가 실패할 때 갈래가 이음말마다 두 배로 늘어 파서가 멈춘다.

### 입력

```text
# release별 final 버전을 디렉토리로 분리 (spec 디렉토리 바로 아래 파일은 읽지 않는다)
data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec_number}/{release}/{filename}.docx
  예) data/corpus/tsg/RAN/formal/TS/RAN1/source/38.211/Rel-15/38211-fa0.docx
data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec_number}/{release}/{filename}.docx
  # DOC에서 변환한 본문 후보
```

Release 범위는 source 디렉토리에서 정하며, 각 Release의 본문은 대응하는 source와 derived의 DOCX 후보를 함께 찾는다. 같은 이름의 DOCX가 양쪽에 있으면 source를 우선한다.

8개 TS: 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291
릴리스는 디렉토리(`{release}`)에서 결정하고, 버전은 cover-page(`ts_cover_metadata.cover_version()`)를 기준으로 사용한다. 38.291은 Rel-19에만 존재하여 36 spec-release(7×5 + 38.291 1).

> 본문 판본·파트 선택은 [TS 본문 선택 공통 계약](../../../../build/standards/extraction_policy.md#ts-body-parts)을 따른다. `find_body_parts`는 공통 `body_parts`를 호출하며, 이 WG의 실제 입력·분할 배치·파싱 결과는 아래에 기록한다.

### 출력

```text
# release-aware (현행): spec×release별 파일 (파일명 spec 번호는 점 `.` 포함)
ontology/output/tsg/RAN/formal/parsed_ts/RAN1/
├── ts_38.201_Rel-15.json … ts_38.201_Rel-19.json
├── ts_38.211_Rel-15.json … ts_38.211_Rel-19.json
├── …  (7 spec × Rel-15~19) + ts_38.291_Rel-19.json
└── parse_summary_release.json   # release-aware 전체 통계 (36 spec-release)
# 총 36개 파싱 JSON (release 분포: Rel-15 7 / Rel-16 7 / Rel-17 7 / Rel-18 7 / Rel-19 8)
```

### 결과

`parse_summary_release.json` 의 `total`(36 spec-release 합):

- spec-release: 36 (spec 8). 본문이 풀리지 않아 건너뛴 (spec, release) 35쌍은 `skipped_spec_releases`
- Section: 3,949
- TSTable: 2,376
- TSFigure: 50
- Void Section: 37 (`void_sections`)
- 절 참조: 5,613 (`references`)
- Warnings: 7

spec 마다 가장 높은 release 의 파싱 결과:

| Spec | release | 버전 | 파트 수 | 섹션 | 표 | 그림 | 본문 파일 |
|------|---------|------|-------:|-----:|---:|----:|-----------|
| 38.201 | Rel-19 | 19.0.0 | 1 | 31 | 0 | 2 | `38201-j00.docx` (derived) |
| 38.202 | Rel-19 | 19.0.0 | 1 | 27 | 8 | 6 | `38202-j00.docx` |
| 38.211 | Rel-19 | 19.3.0 | 1 | 274 | 127 | 2 | `38211-j30.docx` |
| 38.212 | Rel-19 | 19.3.0 | 1 | 176 | 318 | 0 | `38212-j30.docx` |
| 38.213 | Rel-19 | 19.3.0 | 1 | 136 | 81 | 0 | `38213-j30.docx` |
| 38.214 | Rel-19 | 19.3.0 | 1 | 216 | 140 | 0 | `38214-j30.docx` |
| 38.215 | Rel-19 | 19.2.0 | 1 | 76 | 1 | 0 | `38215-j20.docx` |
| 38.291 | Rel-19 | 19.3.0 | 1 | 61 | 5 | 3 | `38291-j30.docx` |
| **합계** | | | **8** | **997** | **680** | **13** | |

> 표의 수치는 `ontology/output/tsg/RAN/formal/parsed_ts/RAN1/parse_summary_release.json` 의 `per_spec_release` 에서 spec 마다 가장 높은 release 항목의 `version` · `parts` · `sections` · `tables` · `figures` 를 옮긴 것이고, 본문 파일 이름은 같은 release 디렉토리에 `ts_release_slots.body_parts` 를 돌려 얻었다. `(derived)` 는 `.doc` 배포본을 바꾼 `derived` 슬롯의 변환본이라는 뜻이다.

## Stage 1-2: JSON-LD 인스턴스 생성

### ID 패턴 (Spec §6)

| 클래스 | 패턴 (release-aware) | 예시 |
|--------|------|------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.214-Rel-15-5.1.3.2` |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.214-Rel-15-T5.1.3.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.214-Rel-15-F5-1` |

### 출력 파일

출력 위치는 `ontology/output/tsg/RAN/formal/instances/phase-3/RAN1/release-aware/` 이다.

| 파일 | 크기 | 인스턴스 | 설명 |
|------|------|----------|------|
| `sections.jsonld` | 2,286 KB | 3,949 | Section 노드 (계층, 참조 포함) |
| `ts_tables.jsonld` | 796 KB | 2,376 | TSTable 노드 |
| `ts_figures.jsonld` | 16 KB | 50 | TSFigure 노드 |
| `spec_extensions.jsonld` | 22 KB | 36 | spec-release 별 Spec → Section `hasSection` 관계 |
| **합계** | **3,119 KB** | **6,411** | |

### JSON-LD Context

핵심 항목 예시다. 저장 시 `canonical_document`가 스키마의 관계·자료형 선언을 함께 붙인다.

```json
{
  "@context": {
    "@vocab": "https://w3id.org/spectra#",
    "tdoc": "https://w3id.org/spectra#",
    "belongsToSpec": {"@id": "tdoc:belongsToSpec", "@type": "@id"},
    "specInRelease": {"@id": "tdoc:specInRelease", "@type": "@id"},
    "hasSection": {"@id": "tdoc:hasSection", "@type": "@id"},
    "parentSection": {"@id": "tdoc:parentSection", "@type": "@id"},
    "hasSubSection": {"@id": "tdoc:hasSubSection", "@type": "@id"},
    "referencesSection": {"@id": "tdoc:referencesSection", "@type": "@id"},
    "containsTable": {"@id": "tdoc:containsTable", "@type": "@id"},
    "containsFigure": {"@id": "tdoc:containsFigure", "@type": "@id"}
  }
}
```

> release-aware 설계에서 Spec 노드는 `specInRelease`(→`tdoc:release/Rel_15`, 밑줄) + `specRelease`("Rel-15", 하이픈 문자열) + `specVersion`(해당 release final 버전, 예 38.214 Rel-15 = 15.16.0)을 가진다.

### 관계 생성 규칙

| 관계 | 조건 |
|------|------|
| `belongsToSpec` | 모든 Section → 소속 Spec |
| `hasSection` | Spec → level 1 Section만 |
| `parentSection` / `hasSubSection` | level > 1인 Section ↔ 부모 Section |
| `containsTable` / `tableInSection` | Section ↔ 해당 Section의 Table |
| `containsFigure` / `figureInSection` | Section ↔ 해당 Section의 Figure |
| `referencesSection` / `referencedBySection` | Section ↔ 참조 대상 Section |

## Stage 1-3: JSON-LD 검증

### 검증 규칙 (Spec §10)

| 카테고리 | 규칙 | 결과 |
|----------|------|------|
| 무결성 | Section ID 유일성 | ✅ PASS |
| 무결성 | 부모 Section 존재 | ✅ PASS |
| 무결성 | Spec 존재 | ✅ PASS |
| 무결성 | Table/Figure → Section 연결 | ✅ PASS |
| 통계 | 기대 수량 일치 | ✅ PASS |
| 계층 | child level = parent level + 1 | ✅ PASS |
| 계층 | level 1은 부모 없음 | ✅ PASS |
| 계층 | level 1만 Spec에 연결 | ✅ PASS |

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/parse_ts_docx.py` | TS DOCX 파싱 |
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py` | JSON-LD 생성 |
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/validate_ts_jsonld.py` | JSON-LD 검증 |

## 실행 방법

```bash
# 1. TS DOCX 파싱
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/parse_ts_docx.py

# 2. JSON-LD 생성
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py

# 3. JSON-LD 검증
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/validate_ts_jsonld.py
```

## 파일 위치

```text
# release-aware (현행)
data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec}/{release}/   # Release 범위와 원본 DOCX (36 spec-release)
data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec}/{release}/  # DOC 변환 본문 후보
ontology/output/tsg/RAN/formal/
├── parsed_ts/RAN1/                        # 중간: 36개 ts_{spec}_{release}.json + parse_summary_release.json
└── instances/phase-3/RAN1/release-aware/  # 최종: sections/ts_tables/ts_figures/spec_extensions.jsonld
ontology/schema/tdoc-ontology.ttl           # TTL 스키마 (Phase-3 확장 포함, release-aware)
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-30 | 초기 파싱 완료 (993 Section, 680 Table, 13 Figure) |
| 2026-01-30 | Cross-reference 패턴 감지 (929개) |
| 2026-01-30 | Void Section 감지 (6개) |
| 2026-01-30 | JSON-LD 검증 8/8 규칙 PASS |
| 2026-01-31 | 문서 정리 및 Spec §6 ID 패턴 정규화 |
| 2026-06-10 | release-aware 전환: ID 패턴 `{specNumber}-{release}-{sectionNumber}`, release별 파싱(36 spec-release), 입출력 경로(`data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec}/{release}/`, `release-aware/`), `specInRelease` context 반영. 본문 latest-only 수치에 마커 부착, Neo4j 재적재(Stage 5)는 완료 |
| 2026-10-17 | 다른 문서 인용 읽기 규칙(`ts_citation`, 「교차 참조」 항목) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 4,775→5,613(더해진 것 895 · 빠진 것 57), Section · 표 · 그림 · 계층은 그대로(구조 파일 36개 차이 0). 빠진 것은 다른 문서의 절 인용(`Clause 7.1.1 of [5, TS38.213]`)을 제 TS 의 절로 잇던 간선이다. 다른 TS 를 가리키는 절 간선 1,540→1,832. CQ 53/53 PASS |
