# Step-1: TS Parsing

## 개요

RAN4 TS 28개(38.1xx · 38.307)의 release별 DOCX(106 spec-release, 본문 파트 203개)에서 Section 계층, Table/Figure 메타데이터, 교차 참조를 추출한다. RAN4 고유 특성인 분할 파일 병합과 비표준 Heading 스타일을 지원한다.

### 파싱 결과의 저장과 복구

`parse_ts_docx.py`는 단일 파일의 원자적 교체에 더해, release별 파싱 JSON·`parse_summary_release.json`·건너뛴 release의 이전 결과 삭제를 한 묶음으로 준비해 게시한다. 게시 중 예외나 `KeyboardInterrupt`가 발생하면 공용 게시 함수가 이미 바뀐 파일의 이전 상태를 복원한다. 이 절차는 프로세스의 예외 처리를 이용하므로, 전원 차단이나 강제 종료 뒤에는 결과와 요약을 재검사한 뒤 재실행한다. 이 묶음의 범위는 파서 JSON이며, 후속 변환과 DB 적재는 각 단계에서 검증한다.

## 🔴 release-aware

아래 수량은 저장된 파싱 결과이며, 이번 문서 검토에서는 파서를 재실행하지 않았다. 파서는 **spec×release 단위**로 동작한다. 입력 범위는 `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/{release}/`로 나누며 대응 `derived/{spec}/{release}/`의 변환 DOCX도 함께 선택하므로, spec 한 개가 여러 release에 존재하면 release 수만큼 `ts_{spec}_{release}.json`이 산출된다(현행 **106 spec-release**, 28 spec 참여). RAN4는 **중간 JSON-LD 단계가 없으므로**(파서 JSON이 Neo4j 적재 SSoT), release 무결성은 별도 JSON-LD가 아니라 파서 JSON에 대해 `validate_release_integrity.py`가 R1~R6으로 검증한다. 상세는 아래 "release-aware 출력" 절·README 전환 표·Spec Appendix A.1.3 참조.

**DOCX 수치 3단 구조** (수집 원본 `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-*/` 기준):

| 단계 | 전체 106 spec-release | spec 마다 가장 높은 release (28개) | 설명 |
|------|------:|------:|------|
| release 디렉토리의 `.docx` | **221** | **62** | `source` 와 `derived` 슬롯을 합친 수(`ts_release_slots.release_docx`). 본문 `.docx` 가 하나도 없는 release 디렉토리 371개(`skipped_spec_releases`)는 세지 않는다 |
| `body_parts` 가 고른 본문 파트 | **203** | **58** | 빠진 18개 · 4개는 모두 이름 끝이 `_cover` 인 표지다. 그 밖의 표지 이름 파일과 정리판(`cl`) 짝이 있는 수정 표시판(`rm`)은 RAN4 원본 `Rel-*` 디렉토리에 없다 |
| 병합 후 결과 | **106** | **28** | spec-release 마다 파트를 첫 절 번호 순으로 이어 붙여 `ts_{spec}_{release}.json` 하나를 쓴다 |

> 수치는 `source/{spec}/Rel-*/` 마다 `ts_release_slots.release_docx` 와 `body_parts` 를 돌려 센 것이다. 병합 후 결과 수와 본문 파트 합계는 `ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json` 의 `per_spec_release`(항목 106개, `parts` 합 203)와 같다. 본문 파트는 모두 `source` 슬롯의 배포본이다.

**38.173 · 38.195**: 파서에 두 spec 을 따로 다루는 코드나 파일 제외 목록은 없다. 38.173 은 `source/38.173/` 에 `Rel-*` 디렉토리가 없어(`38173-001.zip` 과 `R4-1900391 TR38.173 n48 Skeleton .doc` 만 있다) `ts_release_slots.release_scope` 가 `excluded_specs`(`no Rel-* subdir (legacy/Phase-0 gap)`)로 돌린다. 38.195 는 `source/38.195/Rel-19/` 의 `38195-j00.docx` 하나를 본문으로 읽고, 버전은 그 표지에서 19.0.0 을 얻는다. spec 디렉토리 바로 아래의 `RP-260419` 파일들(Presentation · v1.0.0 `_cl` · `_cm`, `derived/38.195/` 에도 같은 이름이 있다)은 읽지 않는다. 파서 안에서 38.195 를 적은 곳은 아래 Heading 스타일 매핑의 `Header 7` 주석과 `find_body_parts` docstring 뿐이다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | 파일 스캔 및 분할 병합 순서 결정 | ✅ 완료 |
| 1-2 | Heading 파싱 · 번호 기반 Section 계층 | ✅ 완료 |
| 1-3 | Table/Figure/Reference 추출 | ✅ 완료 |

## 파이프라인

```
data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-{NN}/
(spec 디렉토리 바로 아래 파일은 읽지 않는다)
        │
        ▼
┌────────────────────────────────────────┐
│ 1. release 범위 (release_scope)        │
│    - Rel-* 없는 spec 제외 (38.173)     │
│    - 본문 없는 release 건너뜀 (371)    │
│ 2. 본문 파트 선택 (body_parts)         │
│    - _cover 표지 · 표지 이름 제외      │
│    - 짝 cl 이 있는 rm 제외             │
│ 3. specVersion 추출 (표지 문구)        │
│ 4. 파트별 Section · Table/Figure 파싱  │
│    - Heading 1~9, 비표준 포함          │
│    - HeadingSequence 하나를 공유       │
│ 5. 파트 병합 (첫 절 번호 순)           │
│    - 38.133 Rel-18/19 21파트 등        │
│ 6. 부모 탐지 (번호상 조상, 전 파트)    │
│ 7. 교차 참조 (같은 release 안에서)     │
└────────────────────────────────────────┘
        │
        ▼
ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_{spec}_{release}.json (106개)
└── parse_summary_release.json
```

## 분할 파일 병합 순서

아래 파트 구성은 Rel-19 본문 파트(`body_parts`)다. 파트 수는 release 마다 다르다: 38.101-1 Rel-15~17 3 · Rel-18/19 7, 38.101-3 모든 release 3, 38.101-4 Rel-15/16 1(분할 없음) · Rel-17~19 3, 38.133 Rel-15 4 · Rel-16 6 · Rel-17 16 · Rel-18/19 21(`parse_summary_release.json` 의 `per_spec_release` · `parts`). 파트를 이어 붙이는 순서는 파일 이름순이 아니라 각 파트의 첫 절 번호 순(`parse_spec_release` 의 `secnum_key` 정렬)이다. 그래서 38.133 은 이름순으로 `s10-11` 이 `s8-8` 보다 앞이지만 병합에서는 `s8-8` 이 앞에 온다.

**38.101-1** (7파트):
```
s00-0504 → s0505-0505A02 → s0505A03-0505A03 → s0505B-0505J → s06-06 → s07-XX → sAnnexes
```

**38.101-3** (3파트): `s00-05 → s06-XX → sAnnexes`
**38.101-4** (3파트): `s00-05 → s06-XX → sAnnexes`

**38.133** (21파트, 본문 문단 68,670 — 표 안 문단 제외, Rel-19 `38133-j40`):
```
s0-7 → s8-8 → s9-9 → s10-11 → s12-13
→ sA.1-A.3 → sA.4-A.406 → sA.407-A.5 → sA.6-A.605 → sA.606-A.611
→ sA.7-A.704 → sA.705-A.705 → sA.706-A.711 → sA.8-A.9
→ sA.10-A.10 → sA.11-A.12 → sA.13-A.14 → sA.15-A.16 → sA.17-A.18
→ sA.19-A.XX → sB.1-XX
```

**핵심**: 한 spec-release 의 모든 파트가 문서 순서(`HeadingSequence`) 하나를 함께 쓰고, 부모는 모든 파트를 읽은 뒤 한 번에 정한다(`build_hierarchy`). 그래서 앞 파트의 절이 뒤 파트 절의 부모가 될 수 있다.

**부모 탐지**: 부모는 존재하는 가장 가까운 번호상 조상 절이다(`4.2.1.7` 의 부모를 `4.2.1` · `4.2` · `4` 순으로 찾는다). 같은 번호가 여럿이면 앞에서 가장 가까운 것이, 앞에 없으면 뒤에서 처음 나오는 것이 부모로 지정된다. 제목 스타일 수준은 원문이 같은 깊이의 절에 다른 스타일을 쓰므로 부모의 증거가 아니며, 번호 문법 밖의 제목과 조상이 하나도 없는 절만 수준 스택으로 정한다. 정본 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `build_hierarchy`. 부모를 정한 뒤 `level` 을 그 트리의 깊이로 다시 매긴다(부모 없음 = 1, 부모가 있으면 부모 + 1). 그래서 level 1 과 부모 없음이 같은 뜻이고, 스타일이 Heading 1 인 부속서 절 `A.1` 은 부모 `A` 아래 level 2 가 된다. 아래 스타일 → level 표는 부모를 정하기 전의 첫 값이다.

**번호 되살림**: 번호 문법에 맞지 않는 제목(오타 · 번호 뒤 공백 누락)은 버리지 않고, 문서 순서가 그 번호를 바로 다음 자리로 증명할 때만 절로 세운다(`Recovered section number` Warning). 증명이 안 되면 `Invalid section number` Warning 을 남기고 절을 만들지 않는다. 정본 = 같은 모듈의 `HeadingSequence.recover`.

**본문 스타일 제목**: 제목 스타일이 아닌 문단(주로 `Normal`)이 `번호<탭>제목` 꼴이고 문서 순서가 그 번호를 바로 다음 자리로 증명하면 절로 세운다(`Promoted non-heading paragraph` Warning). 두 경우는 순서만으로 본문 문단과 가를 수 없어, 뒤따르는 문단 가운데 처음 나오는 번호 문단을 증거로 더 본다. 하나는 마디가 하나뿐인 번호로, 직전 절이 속한 장의 다음 장 자리이고 그 번호 문단이 자식(`7` 뒤의 `7.1`)이어야 한다(38.115-1 은 7장 머리와 하위 절을 모두 Normal 로 적었다). 다른 하나는 번호와 제목을 탭이 아니라 빈칸으로 가른 문단으로, 그 번호 문단이 자식이거나 그 번호 또는 조상의 다음 형제(`11.3.1.7` 뒤의 `11.3.2`)여야 한다(38.133 의 SCell 활성화 절 `A.10.3.3.1`). 자식만 증거로 보면 자식이 없는 잎 절(38.104 `11.3.1.7`)이 빠진다. 번호가 점으로 끝나는 문단(`7.<탭>…` · `7.1.<탭>…`)은 절이 아니라 번호 목록이라 받지 않는다(RAN5 38.533 · 38.521-1 의 시험 절차 단계는 순서와 자식 증거를 모두 갖춘다). 이 부모가 빠지면 탭으로 적힌 자식 절들도 순서가 끊겨 함께 사라진다. TH · TF · toc 스타일은 보지 않는다. 정본 = 같은 모듈의 `HeadingSequence.promote`.

**제목 스타일의 표 · 그림 제목과 문장**: 제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN4 에서는 이 판정으로 표 5개가 새로 잡혔다(38.176-1 Rel-19 `6.6.5.5.2-1`, 38.174 Rel-17 · Rel-18 · Rel-19 `7.2.2-2`, 38.133 Rel-16 `A.5.7.9.1.2-1`). 절 구조는 바뀌지 않았다.

> 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.

**부속서 머리**: 부속서 스타일(Heading 8/9) 문단은 머리 꼴(`Annex A (informative): Change history`)이면 부속서 문자와 제목으로, 아니면 일반 번호 문법으로 읽는다(`A.1<탭>제목` 은 하위 절 `A.1`). 둘 다 아니면 절로 세우지 않는다 — 제목 문단을 앞 두 글자에서 잘라 `Ex` 같은 절로 읽지 않는다. 제목 없이 `Annex G (normative):` 로 끝나는 머리는 바로 다음 문단이 제목이면 그 문단을 제목으로 가져가고 본문에서 뺀다(`Annex title from next paragraph` Warning). 다음 문단이 번호 문단 · 부속서 머리 · TH/TF/toc 스타일이면 가져가지 않는다. 제외 절 판정(변경 이력 · References)은 가져온 제목으로 한다. 38.101-1 Rel-15/16 Annex G 와 38.115-2 Rel-19 Annex J 는 제목을 다음 문단에 적었고, 38.174 Annex F 는 머리 바로 뒤에 하위 절이 와서 제목이 비어 있다. 정본 = 같은 모듈의 `split_annex_heading` · `HeadingSequence.take_annex_title`.

**절로 세우지 않는 번호 문단**: 순서가 증명하지 못해 본문으로 남는 번호 문단은 원문 쪽 사정이다. ① 38.115-1/2 · 38.141-1/2 · 38.176-1/2 · 38.181 · 38.195 의 `X.1` ~ `X.n` 은 절이 아니라 시험 조항을 적는 틀이다. ② 같은 번호가 두 번 적힌 문단(38.115-2 Rel-18/19 `6.9.2.2A.1.1` · 38.133 Rel-18 `A.7.5.13.4.1.3`)은 뒤의 것을 받지 않는다. ③ 38.133 Rel-18/19 `A.17.6.4` 는 바로 앞 제목이 `A.17.6.3.4.3` 이 아니라 `A.7.6.3.3.3` 으로 잘못 적혀 순서가 끊긴다. ④ 38.101-4 Rel-16 `B.5` · `B.5.1` 은 Annex C 머리 뒤에 놓여 있다. 원문 번호를 추측으로 고치지 않는다.

**Table/Figure 소속**: 캡션이 실제로 놓인 절에 붙인다(`enclosing_section_id`). 원문의 표·그림 번호가 절 번호와 어긋나는 경우가 있어 번호는 캡션 앞에 절이 없을 때만 대신 쓴다.

**중복 제목**: 같은 번호의 제목이 다시 나오면 경고(`Duplicate section ID`)를 남기고, 뒤따르는 본문·표·그림은 그 번호로 이미 만든 절에 붙인다. 직전 절에 붙이거나 버리지 않는다(`section_by_id`). 파트 경계에서 같은 번호가 다시 나오는 경우가 여기에 해당한다.

> 본문 판본·파트 선택은 [TS 본문 선택 공통 계약](../../../../build/standards/extraction_policy.md#ts-body-parts)을 따른다. `find_body_parts`는 공통 `body_parts`를 호출하며, 이 WG의 실제 입력·분할 배치·파싱 결과는 아래에 기록한다.

## Heading 스타일 매핑

| 스타일 | level | 비고 |
|--------|-------|-----|
| Heading 1~9 | 1~9 | 표준 |
| H6 | 6 | 38.106, 38.133, 38.141-2, 38.174, 38.176-1/2 |
| Heading 8 | 1 | Annex 대제목 |
| Heading 9 | 2 | Annex 하위 |
| Heading 3.Underrubrik2.H3 | 3 | 38.101-3, 38.115-2 |
| Heading 2.Head2A.2 | 2 | 38.101-3, 38.133 |
| Header 5 | 5 | 38.101-5 (비표준) |
| Header 6 | 6 | 38.133 (비표준) |
| Header 7 | 7 | 38.195 (비표준) |

**제외 스타일**: TH, TF, NO, B1/B2/B3, EW/EQ/EX, FP, toc 1~8, Normal, Guidance

## specVersion 추출

| TS | 본문 파일 버전 코드 | 결과 |
|----|---------|------|
| 38.101-1 | j50 | 19.5.0 |
| 38.101-3 | j50 | 19.5.0 |
| 38.101-4 | j22 | 19.2.2 |
| 38.133 | j40 | 19.4.0 |
| 38.195 | j00 | 19.0.0 |
| 나머지 | j00~j40 | 19.0.0~19.4.0 |

**버전 읽기**: 파일 이름의 버전 코드를 풀지 않고, 표지 문구 `3GPP TS NN.NNN V x.y.z` 에서 읽는다(`scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py` 의 `cover_version`). 표지 문서는 같은 모듈의 `_find_doc` 가 고른다. 이름 끝이 `_cover` 인 파일이 있으면 그것, 없으면 이름에 `_` 가 없는 파일, 둘 다 없으면 첫 파일이다. 위 표는 spec 마다 가장 높은 release(28개 모두 Rel-19)의 `parse_summary_release.json` `version` 이다. 이름 코드의 세 자리는 major · minor · patch 에 해당하므로 j22 는 19.2.2 다.

## 정규식 교정 이력

파싱 중 발견된 비표준 Section 번호 패턴을 모두 허용하도록 교정:

- `12A` (대문자 알파벳 접미사)
- `F10.1` (알파벳+숫자 복합)
- `A.3.3.2-1` (하이픈 포함)
- `A19.x` (연속 숫자)
- 공백/후행점(`.`) 포함 heading

## 교차 참조

- **교차 참조**: 읽기 규칙의 정본 = `scripts/tsg/RAN/formal/common/ts_citation.py`(다섯 WG 파서 공통). 다른 문서를 가리키는 인용을 먼저 전부 떼어 낸 뒤, 남은 본문에서만 자기 문서 절(`clause` · `subclause` · `Section` · 복수 머리말 · `Annex`)을 읽는다. 다른 문서의 절은 그 문서가 범위 안이고 그 절이 같은 release 에 실재할 때만 간선이 된다. 변경 이력 절의 표 칸은 읽지 않는다.
  - 주의: 다른 문서 인용을 하나라도 놓치면 그 절이 **자기 문서의 같은 번호 절**로 해소된다. 없는 간선이 아니라 다른 간선이 생기므로 수로는 드러나지 않는다. 고친 뒤에는 늘고 준 간선의 표본을 원문에 대어 본다.
  - 주의: 문서와 머리말 사이에 쉼표나 여는 괄호가 낄 수 있다(`TS 38.213 [13] (clauses 9 and 10)`). 괄호를 건너지 못하면 38.331 의 IE 절이 자기 문서 9 · 10 절을 가리키게 된다.
  - 주의: 참고문헌 번호가 `of` 없이 절 번호 바로 뒤에 붙을 수 있다(`Annex A.3.3 [15]` · `clause 6.2.3G [4]`). 이 꼴을 다른 문서 인용으로 떼어 내지 않으면 [15] 문서의 A.3.3 이 자기 문서의 A.3.3 으로 해소된다. 문서가 적힌 인용(`TS 38.213 clause 7.7.1 [6]`)을 먼저 떼어 낸 뒤 맨 마지막에 읽는다.
  - 주의: 절 번호의 인식 범위에는 글자 접미사(`5.3B.1.2`) · 변형 꼬리(`6.2.2_1.3`) · 대시 꼬리(`4.2-1`) · 글자 하나인 끝 마디(`9.A`)가 포함된다. 끝 마디를 놓치면 `clause 9.A, clause 9.1.5` 의 사슬이 끊겨 뒤 번호가 자기 문서 절로 읽힌다. 실재하지 않는 꼬리와 끝 마디(표 번호 `4.2-1` · 자리표시 `8.2.X` · 오타 `9.2.A`)는 뗀 절로 잇고, 다른 번호로 짐작하지 않는다.
  - 주의: 나열(`clauses 5, 6 and 7` · `7.5.2/7.6.2` · `4 through 6`) 전체가 한 문서를 가리키고, 범위는 사이 절까지 편다. 번호와 `of/in 문서` 사이에서는 괄호 속 절 제목과 표 번호만 건너뛴다.
  - 주의: 정규식의 공백 · 이음말은 각 분기의 한 위치에서만 일치시킨다. 두 위치에서 같은 공백과 일치할 수 있으면 긴 나열에서 매치가 실패할 때 갈래가 이음말마다 두 배로 늘어 파서가 멈춘다.

## 결과 요약 (per-TS)

28개 TS, spec 마다 가장 높은 release 의 파싱 결과:

| Spec | release | 버전 | 파트 수 | 섹션 | 표 | 그림 | 본문 파일 |
|------|---------|------|-------:|-----:|---:|----:|-----------|
| 38.101-1 | Rel-19 | 19.5.0 | 7 | 1,375 | 883 | 65 | `38101-1-j50_s00-0504.docx` 외 6개 |
| 38.101-2 | Rel-19 | 19.4.0 | 1 | 575 | 309 | 26 | `38101-2-j40.docx` |
| 38.101-3 | Rel-19 | 19.5.0 | 3 | 683 | 211 | 12 | `38101-3-j50_s00-05.docx` 외 2개 |
| 38.101-4 | Rel-19 | 19.2.2 | 3 | 797 | 1,031 | 23 | `38101-4-j22_s00-05.docx` 외 2개 |
| 38.101-5 | Rel-19 | 19.4.0 | 1 | 379 | 295 | 28 | `38101-5-j40.docx` |
| 38.104 | Rel-19 | 19.4.0 | 1 | 818 | 636 | 31 | `38104-j40.docx` |
| 38.106 | Rel-19 | 19.4.0 | 1 | 689 | 266 | 23 | `38106-j40.docx` |
| 38.108 | Rel-19 | 19.4.0 | 1 | 387 | 195 | 9 | `38108-j40.docx` |
| 38.113 | Rel-19 | 19.2.0 | 1 | 94 | 21 | 5 | `38113-j20.docx` |
| 38.114 | Rel-19 | 19.0.0 | 1 | 84 | 11 | 10 | `38114-j00.docx` |
| 38.115-1 | Rel-19 | 19.4.0 | 1 | 459 | 117 | 15 | `38115-1-j40.docx` |
| 38.115-2 | Rel-19 | 19.2.0 | 1 | 401 | 92 | 18 | `38115-2-j20.docx` |
| 38.124 | Rel-19 | 19.0.0 | 1 | 80 | 7 | 0 | `38124-j00.docx` |
| 38.133 | Rel-19 | 19.4.0 | 21 | 11,108 | 7,130 | 231 | `38133-j40_s0-7.docx` 외 20개 |
| 38.141-1 | Rel-19 | 19.4.0 | 1 | 943 | 514 | 72 | `38141-1-j40.docx` |
| 38.141-2 | Rel-19 | 19.4.0 | 1 | 1,119 | 624 | 68 | `38141-2-j40.docx` |
| 38.151 | Rel-19 | 19.1.0 | 1 | 83 | 65 | 43 | `38151-j10.docx` |
| 38.161 | Rel-19 | 19.3.0 | 1 | 131 | 34 | 17 | `38161-j30.docx` |
| 38.171 | Rel-19 | 19.1.0 | 1 | 87 | 57 | 2 | `38171-j10.docx` |
| 38.174 | Rel-19 | 19.2.0 | 1 | 1,111 | 584 | 38 | `38174-j20.docx` |
| 38.175 | Rel-19 | 19.0.0 | 1 | 84 | 12 | 4 | `38175-j00.docx` |
| 38.176-1 | Rel-19 | 19.2.0 | 1 | 660 | 219 | 33 | `38176-1-j20.docx` |
| 38.176-2 | Rel-19 | 19.4.0 | 1 | 802 | 354 | 40 | `38176-2-j40.docx` |
| 38.181 | Rel-19 | 19.3.0 | 1 | 798 | 309 | 43 | `38181-j30.docx` |
| 38.191 | Rel-19 | 19.2.0 | 1 | 87 | 25 | 5 | `38191-j20.docx` |
| 38.194 | Rel-19 | 19.2.0 | 1 | 113 | 31 | 3 | `38194-j20.docx` |
| 38.195 | Rel-19 | 19.0.0 | 1 | 246 | 34 | 5 | `38195-j00.docx` |
| 38.307 | Rel-19 | 19.4.0 | 1 | 87 | 84 | 0 | `38307-j40.docx` |
| **합계** | | | **58** | **24,280** | **14,150** | **869** | |

> 표의 수치는 `ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json` 의 `per_spec_release` 에서 spec 마다 가장 높은 release 항목의 `version` · `parts` · `sections` · `tables` · `figures` 를 옮긴 것이고, 본문 파일 이름은 같은 release 디렉토리에 `ts_release_slots.body_parts` 를 돌려 얻었다.

106 spec-release 전체 합(`parse_summary_release.json` 의 `total`):

| 항목 | 수 | `total` 키 |
|------|-----|-----------|
| spec-release | 106 | `spec_releases` |
| spec | 28 | `specs` |
| Section | 77,895 | `sections` |
| TSTable | 45,389 | `tables` |
| TSFigure | 3,042 | `figures` |
| Void Section | 2,077 | `void_sections` |
| 절 참조 | 61,629 | `references` |
| TS 참조 | 8,864 | `references_spec` |
| Warnings | 1,566 | `warnings` |

## Warnings 분석

현행 release-aware 파싱의 경고는 1,566건이다(`ts_*_Rel-*.json` 106개의 `warnings` 집계, 모두 비차단).

| 유형 | 수 | 처리 |
|------|----|------|
| Promoted non-heading paragraph | 1,182 | 제목 스타일이 아닌 문단을 절로 세웠다는 기록이다(위 "본문 스타일 제목"). 문서 순서가 번호를 증명할 때만 세운다 |
| Duplicate table ID | 257 | 같은 표 번호가 다시 나오면 접미사를 붙여 따로 둔다 |
| Duplicate section ID | 101 | 뒤따르는 본문·표·그림을 그 번호로 이미 만든 절에 붙인다(위 "중복 제목") |
| Duplicate figure ID | 14 | 표와 같은 방식으로 따로 둔다 |
| Recovered section number | 9 | 번호 문법이 거절한 제목을 문서 순서로 되살렸다는 기록이다(위 "번호 되살림"). 예: 38.101-1 의 `6.5.A.2.2.4` → `6.5A.2.2.4`, 38.133 Rel-19 의 본문 문장 뒤에 붙은 `A.7.7` |
| Annex title from next paragraph | 3 | 부속서 머리 다음 문단의 제목을 가져왔다는 기록이다(위 "부속서 머리"). 38.101-1 Rel-15 · Rel-16 의 Annex G, 38.115-2 Rel-19 의 Annex J |

되살리지 못해 버린 제목(`Invalid section number`)과 담을 절을 찾지 못한 표는 0건이다. 38.133 Rel-18 · 19 의 `Table 14.5.1.7.2-4` 는 표 번호에 부속서 문자가 빠져 있지만 부속서 절 `A.14.5.1.7.2` 에 붙는다.

원문의 "Table Table A.7.6.11.1.1-4" 처럼 표지 단어가 겹친 캡션은 한 번으로 접어 읽는다. 번호의 첫 토큰은 숫자나 부록 문자로 시작해야 하므로 두 번째 표지 단어를 번호로 읽지 않는다. 그래서 이 캡션 6건은 경고 없이 제 절에 붙는다.

아래 118건 표는 재설계 이전 latest-only 파싱의 기록이다. 그때 파서는 중복 절 33건의 뒤 본문을 버렸으므로 "무해"가 아니었다.

| 유형 | 수 | 원인 |
|------|----|------|
| duplicate table | 74 | 분할 파일 경계 중복/동일 번호 재사용 |
| duplicate section | 33 | 같은 번호 중복 (Annex 예외 등) |
| duplicate figure | 5 | 동일 figure 캡션 |
| invalid format | 4 | 파싱 가능하지만 번호 형식 비표준 |
| "Table Table" | 2 | 캡션 중복 prefix (무효) |

## 스크립트 & 실행

```bash
# TS DOCX 파싱 (106 spec-release, 본문 파트 203개 → ts_{spec}_{release}.json 106개)
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/parse_ts_docx.py
```

**실측**: 106 spec-release(28 spec)의 결과가 `parse_summary_release.json` 에 있다(38.133 Rel-19 21파트 · 11,108 절 포함).

## 입출력 경로

🔴 **release-aware (현행)**: 입력 범위는 `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/{release}/`로 나누며 대응 `derived/{spec}/{release}/`의 변환 DOCX도 함께 선택하므로, 파서는 **spec×release 단위**로 파일을 생성한다.

```
입력(release-aware): data/corpus/tsg/RAN/formal/TS/RAN4/{source,derived}/{spec}/{release}/*.docx  (source의 release 범위 기준, 분할 파트 병합)
출력(release-aware): ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_{spec}_{release}.json + parse_summary_release.json
```

## release-aware 출력

파일명은 `ts_{spec}_{release}.json`(release 키 포함, spec 번호의 점 `.`·하이픈 `-` 유지)이며, 한 spec이 여러 release에 존재하면 release 수만큼 파일이 나온다(현행 **106 spec-release**).

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_38.133_Rel-15.json … ts_38.133_Rel-19.json       # RRM (초대형, 21 body 파트 병합)
├── ts_38.101-1_Rel-15.json … ts_38.101-1_Rel-19.json   # UE RF FR1 (하이픈 spec번호)
├── ts_38.104_Rel-15.json … ts_38.104_Rel-19.json       # BS RF
├── ts_38.141-2_Rel-15.json … ts_38.141-2_Rel-19.json   # BS conformance
├── …                          # spec × release 조합당 1파일 (총 106)
└── parse_summary_release.json # release-aware 전체 통계
```

> release별 참여 spec 수(28 spec 참여, 모든 spec이 모든 release에 존재하지는 않음 — 다수 RF spec은 Rel-17+ 신규): Rel-15 12 / Rel-16 16 / Rel-17 25 / Rel-18 25 / Rel-19 28 = **106 spec-release**. `source/` 의 38.xxx spec 디렉토리 29개 가운데 **38.173은 제외**(`excluded_specs`): `source/38.173/` 에는 `Rel-*` 디렉토리가 없고 `R4-1900391 TR38.173 n48 Skeleton .doc` 와 `38173-001.zip` 만 있다. 파일 이름대로 TR 38.173 의 초안 틀이라 release별 파싱 대상이 아니다. 따라서 release-aware baseline은 28 spec 기준이다.
>
> 38.133(다수 분할 spec) per-release Section 수: Rel-15 **1,793** / Rel-16 **4,114** / Rel-17 **7,046** / Rel-18 **9,545** / Rel-19 **11,108**(`parse_summary_release.json` `per_spec_release` 의 `sections`). Rel-18·Rel-19는 각각 **21개 body docx 파트**(+cover 1) 병합이며 ID 충돌 0건이다.

### ID 패턴 (release-aware)

| 클래스 | 패턴 | 예시 |
|--------|------|------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.133-Rel-18-9.2.1` |
| Section (하이픈 spec번호) | `{specNumber}-{release}-{sectionNumber}` | `38.101-1-Rel-15-6.2.4` (spec=`38.101-1`, release=`Rel-15`) |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.133-Rel-18-T9.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.133-Rel-18-F9.2-1` |

> 🔴 **하이픈 spec번호 주의**: RAN4는 `38.101-1` 같은 다중-파트 spec번호를 갖는다. 따라서 sectionId 안에서 release 토큰은 spec번호 하이픈과 구분되는 `-Rel-NN-` 패턴으로 식별한다(예: `38.101-1-Rel-15-6.2.4`에서 spec=`38.101-1`, release=`Rel-15`, sectionNumber=`6.2.4`).

### Release Integrity 검증 (R1~R6, 파서 JSON)

RAN4는 중간 JSON-LD가 없으므로, release-키 무결성은 **파서 JSON에 대해** `scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/validate_release_integrity.py`가 R1~R6으로 전수 검사한다. 106 spec-release(28 spec) 전수 **PASS**: cross-release 오염 0, 참조 누수 0. cross-spec 참조의 수량은 [변경 이력](#변경-이력)의 재파싱 기록에 있는 9,018건을 따른다. release 정합성은 R6의 대상·fallback 규칙과 해당 실행 리포트로 대조한다.

```bash
# release-aware 파싱
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/parse_ts_docx.py

# 파서 JSON release 무결성 검증 (R1~R6)
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/validate_release_integrity.py
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Step-3: CQ Validation](step3_validation.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-06-10 | release-aware 전환: release별 final 버전 파싱(파서 JSON 직접 SSoT), sectionId에 release 토큰 포함, Spec 노드 spec×release 분리, specInRelease/specRelease 추가, validate_release_integrity.py 도입. Neo4j 재적재는 보류 |
| 2026-09-24 | 캡션 번호 문법 수정: 번호 첫 토큰을 숫자·부록 문자로 한정하고 겹친 표지("Table Table")를 한 번으로 접음. 재파싱·재적재 실측 — 경고 388 → 382, CONTAINS_TABLE 45,381 → 45,387(TSTable 45,389 중 미귀속 2 = 원문에 절 없는 `T14.5.1.7.2-4`), 미귀속 그림 0 |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 40,164→61,629(더한 간선 21,650 · 뺀 간선 185, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 6,482→8,864, Section · 표 · 그림 · 계층은 그대로(구조 파일 107개 차이 0). 다른 TS 를 가리키는 절 간선 6,418→9,018, release 가 다른 간선 0. CQ 49/49 PASS |
