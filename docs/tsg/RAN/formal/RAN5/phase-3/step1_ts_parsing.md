# Step-1: TS Parsing & JSON Generation

## 개요

RAN5 TS 15개(38.5xx 시리즈)를 release 별로(66 spec-release, 본문 docx 141 파트) 파싱하여 Section 계층, Table/Figure 메타데이터, clause/Annex/TS 참조를 추출하고 spec-release 별 JSON 및 통합 summary로 저장한다. RAN5 특유의 `toc N` 이중 구조, 분할 파일(최대 11 본문 파트), 적합성 시험표 중심의 초대형 Section 집합을 단일 파서에서 처리한다. 아래 수치와 실행 결과는 기록된 입력 범위의 관측값이다.

### 파싱 결과의 저장과 복구

`parse_ts_docx.py`는 단일 파일의 원자적 교체에 더해, release별 파싱 JSON·`parse_summary_release.json`·건너뛴 release의 이전 결과 삭제를 한 묶음으로 준비해 게시한다. 게시 중 예외나 `KeyboardInterrupt`가 발생하면 공용 게시 함수가 이미 바뀐 파일의 이전 상태를 복원한다. 이 절차는 프로세스의 예외 처리를 이용하므로, 전원 차단이나 강제 종료 뒤에는 결과와 요약을 재검사한 뒤 재실행한다. 이 묶음의 범위는 파서 JSON이며, 후속 변환과 DB 적재는 각 단계에서 검증한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | TS 문서 수집 (15 TS, 66 spec-release) | ✅ 완료 |
| 1-2 | 분할 파일 병합 (6 TS, 13 spec-release) | ✅ 완료 |
| 1-3 | toc N 필터링 + Heading 파싱 | ✅ 완료 |
| 1-4 | Section 계층 구축 (번호상 조상) | ✅ 완료 |
| 1-5 | Table/Figure 추출 (TH/TF) | ✅ 완료 |
| 1-6 | Void 감지 | ✅ 완료 |
| 1-7 | 참조 추출 (clause/Annex/TS) | ✅ 완료 |
| 1-8 | JSON 출력 (spec-release별 + summary) | ✅ 완료 |

## 파이프라인

```
TS DOCX (15 TS × release)
        │
        ▼
┌────────────────────────────────────────────┐
│ 1. 수집: Rel-* 디렉토리, _cover 제외       │
│ 2. 분할 파일 병합 (6 TS, 첫 절 번호 순)    │
│ 3. toc N 필터 → Heading N 채택 (RAN5 고유) │
│ 4. Section 계층 구축 (번호상 조상)         │
│ 5. Table/Figure 캡션 추출 (TH/TF 스타일)   │
│ 6. Void 감지 ("Void" 전용 본문)            │
│ 7. 참조 추출 (clause/Annex/TS 패턴)        │
└────────────────────────────────────────────┘
        │
        ▼
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_{spec}_{Rel-NN}.json (66 spec-release)
└── parse_summary_release.json
```

## Stage 1-1: TS 문서 수집

입력 경로 `data/corpus/tsg/RAN/formal/TS/RAN5/source/{spec_number}/Rel-NN/` 를 release 별로 스캔한다. 배포본은 `source`, `.doc` 배포 release 의 변환물은 `derived` 디렉토리에 있으며 두 디렉토리를 함께 읽는 규칙은 5 WG 공통 `scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py` 가 가진다.

- 이름 끝이 `_cover` 인 표지 docx → 본문 파트에서 제외 (목차·서문만 포함). specVersion 판독(`ts_cover_metadata._find_doc`)에만 쓴다. 그 밖의 표지 이름은 아래 주의대로 뺀다
- `Rel-*` 하위 디렉토리가 없는 spec → `excluded_specs` (현재 0)
- 본문 docx 가 없는 spec-release → `skipped_spec_releases` (현재 117)

수집 결과: 15 TS, 66 spec-release, 본문 docx 141 파트.

> 본문 판본·파트 선택은 [TS 본문 선택 공통 계약](../../../../build/standards/extraction_policy.md#ts-body-parts)을 따른다. `find_body_parts`는 공통 `body_parts`를 호출하며, 이 WG의 실제 입력·분할 배치·파싱 결과는 아래에 기록한다.

## Stage 1-2: 분할 파일 병합

분할 파일 존재 spec-release (본문 파트 수, cover 제외):

| TS | Rel-17 | Rel-18 | Rel-19 |
|----|-------:|-------:|-------:|
| 38.508-1 | 1 | 5 | 5 |
| 38.521-1 | 1 | 7 | 7 |
| 38.521-2 | 1 | 4 | 4 |
| 38.521-4 | 1 | 3 | 3 |
| 38.523-1 | 8 | 11 | 11 |
| 38.533 | 1 | 10 | 10 |

Rel-15 · Rel-16 은 전부 단일 파트다.

병합 방식: 각 파트를 따로 파싱하되 Section · Table · Figure ID 집합은 spec-release 단위로 공유한다. 파싱한 파트는 첫 Section 번호의 자연 정렬 키(본문 < 부속서)로 정렬해 이어 붙인다.

병합 시 주의점: 같은 Section 번호가 파트 경계에서 재등장할 수 있다(분할 시 재입력). 이는 Stage 1-4에서 중복 Section ID로 감지되어 Warning에 계상되고, 뒤따르는 본문·표·그림은 그 번호로 먼저 만든 절에 붙는다(Stage 1-4 중복 제목 규칙).

## Stage 1-3: toc N 필터링 + Heading 파싱 (RAN5 고유)

### toc N 필터링

RAN5 TS는 문서 선두에 Word 자동 목차가 `toc 1`~`toc 8` 스타일로 인라인 삽입되어 있다. 이 영역의 각 단락은 본문 `Heading N`과 동일한 텍스트를 가지므로, 두 스타일을 모두 Section으로 삼으면 모든 Section이 2개씩 생성된다.

파서의 규칙:

```
if paragraph.style.name.lower().startswith("toc "):
    continue   # toc 1 ~ toc 8 전부 무시
```

### Heading 파싱 + 비표준 스타일 재매핑

| 원본 스타일 | 재매핑 후 level | 비고 |
|-------------|-----------------|------|
| `Heading 1` ~ `Heading 7` | 1 ~ 7 | 표준 |
| `Heading 8` | 1 | Annex (최상위) |
| `Heading 3 Specs` (7건) | 3 | 비표준 변형 |
| `Heading 2.Head2A.2` (2건) | 2 | 비표준 변형 |
| `H6` | 6 | 적합성 시험의 하위 제목 스타일 |

Heading 7은 당시 입력에서 111건 관측되었다. 이 표의 7은 Word 스타일 번호이며, 부모 연결 뒤 다시 매기는 트리 깊이는 아래 집계에서 최대 10이다.

Section 번호 추출: 5 WG 공통 번호 문법 `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `split_heading` 이 숫자형(5.1.3.2)·알파벳형(A, A.1.2) 번호를 떼어 내고, 조판 흔적(앞 쉼표 · 영숫자 뒤 끝 하이픈)은 `normalize` 가 걷어 낸다. 문법에 맞지 않으면 `Invalid section number` Warning 으로 남기고 Section 을 만들지 않는다.

## Stage 1-4: Section 계층 구축

부모는 존재하는 가장 가까운 번호상 조상 절이다(`7.1.3.2.1` 의 부모를 `7.1.3.2` · `7.1.3` · `7.1` · `7` 순으로 찾는다). 같은 번호가 여럿이면 앞에서 가장 가까운 것을, 앞에 없으면 뒤에서 처음 나오는 것을 부모로 선택한다. 제목 스타일 수준은 원문이 같은 깊이의 절에 다른 스타일을 쓰므로 부모의 증거가 아니며, 번호 문법 밖의 제목과 조상이 하나도 없는 절만 수준 스택으로 정한다. 한 spec-release 의 모든 파트를 읽은 뒤 부모를 한 번에 정한다. 공통 구현 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `build_hierarchy`. 부모를 정한 뒤 `level` 을 그 트리의 깊이로 다시 매긴다(부모 없음 = 1, 부모가 있으면 부모 + 1). 그래서 level 1 과 부모 없음이 같은 뜻이고, 스타일이 Heading 1 인 부속서 절 `A.1` 은 부모 `A` 아래 level 2 가 된다. 위 스타일 → level 표는 부모를 정하기 전의 첫 값이다.

- **번호 복구**: 번호 문법에 맞지 않는 제목(오타 · 번호 뒤 공백 누락)은 앞뒤 문단의 절 번호 순서가 다음 번호 조건을 만족할 때만 절로 인식한다(`Recovered section number` Warning, 공통 구현 `HeadingSequence.recover`).
- **본문 스타일 제목**: 제목 스타일이 아닌 문단(주로 `Normal`)이 `번호<탭>제목` 꼴이고 앞뒤 문단의 절 번호 순서가 다음 번호 조건을 만족하면 절로 인식한다(`Promoted non-heading paragraph` Warning, 공통 구현 `HeadingSequence.promote`). 두 경우는 순서만으로 본문 문단과 가를 수 없어, 뒤따르는 문단 가운데 처음 나오는 번호 문단을 증거로 더 본다. 하나는 구성 요소가 하나뿐인 번호로, 직전 절이 속한 장의 다음 장 자리이고 그 번호 문단이 자식(`7` 뒤의 `7.1`)이어야 한다. 다른 하나는 번호와 제목을 탭이 아니라 빈칸으로 가른 문단으로, 그 번호 문단이 자식이거나 그 번호 또는 조상의 다음 형제(`11.3.1.7` 뒤의 `11.3.2`)여야 한다. 자식만 증거로 보면 하위 절이 없는 절(38.104 `11.3.1.7`)이 빠진다. 번호가 점으로 끝나는 문단(`7.<탭>…` · `7.1.<탭>…`)은 절이 아니라 번호 목록이라 받지 않는다(RAN5 38.533 · 38.521-1 의 시험 절차 단계는 순서와 자식 증거를 모두 갖춘다). TH · TF · toc 스타일은 보지 않는다.
- **제목 스타일의 표 · 그림 제목과 문장**: 제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 공통 구현 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN5 에서는 이 판정으로 바뀐 표 · 그림이 없다.
  - 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.
- **부속서 머리**: 부속서 스타일(Heading 8/9) 문단은 머리 꼴(`Annex A (informative): Change history`)이면 부속서 문자와 제목으로, 아니면 일반 번호 문법으로 읽는다(`A.1<탭>제목` 은 하위 절 `A.1`). 둘 다 아니면 절로 세우지 않는다 — 제목 문단을 앞 두 글자에서 잘라 `Ex` 같은 절로 읽지 않는다. 제목 없이 `Annex G (normative):` 로 끝나는 머리는 바로 다음 문단이 제목이면 그 문단을 제목으로 가져가고 본문에서 뺀다(`Annex title from next paragraph` Warning). 다음 문단이 번호 문단 · 부속서 머리 · TH/TF/toc 스타일이면 가져가지 않는다. 제외 절 판정(변경 이력 · References)은 가져온 제목으로 한다. 공통 구현 = `split_annex_heading` · `HeadingSequence.take_annex_title`.
- level 1 Section은 부모 없음 → Spec에 직접 연결 (`hasSection`)
- level ≥ 2 Section은 부모-자식 쌍방향 관계 (`parentSection` / `hasSubSection`)
- Heading 8의 초기 level은 1이다. 최종 부모와 깊이는 번호 계층으로 정하므로, 부속서 머리 `A`와 그 하위 절 `A.1`의 연결을 구분한다
- **중복 제목**: 같은 번호의 제목이 다시 나오면 경고(`Duplicate section ID`)를 남기고, 뒤따르는 본문·표·그림은 그 번호로 이미 만든 절에 붙인다. 직전 절에 붙이거나 버리지 않는다(`section_by_id`).

결과 (66 spec-release 합): level 1 717 · level 2 2,247 · level 3 5,720 · level 4 12,196 · level 5 25,143 · level 6 24,392 · level 7 11,427 · level 8 2,109 · level 9 90 · level 10 62 = 84,103.

## Stage 1-5: Table/Figure 추출

### Table 캡션 스타일

`TH` (Table Header) 스타일 단락에서 캡션 파싱. 패턴: `Table N.M.L-K: {caption}`.

- `tableNumber` = `N.M.L-K`
- `caption` = 콜론 뒤 텍스트
- 소속 Section = 캡션이 실제로 놓인 Section(`enclosing_section_id`). 원문의 표 번호가 절 번호와 어긋나는 경우가 있어 번호는 캡션 앞에 절이 없을 때만 대신 쓴다. 그때는 표 번호의 절 부분(`N.M.L`)과 같은 번호의 Section 을, 없으면 번호를 한 단계씩 올려 상위 Section 을 찾는다. Figure 도 같다

### Figure 캡션 스타일

`TF` (Table Figure) 스타일 단락. 패턴: `Figure N.M-K: {caption}`.

### 결과

- TSTable 59,488 (Section당 평균 0.71)
- TSFigure 2,151

38.523-1 22,393표 + 38.533 17,768표 = 40,161표 (전체의 67.5%). 적합성 시험 조건·파라미터 표가 RAN5 TS의 본문을 구성한다.

## Stage 1-6: Void 감지

본문 내용이 `Void` (대소문자 무관, 공백·구두점 허용) 단독인 Section에 `isVoid: true`. CR로 삭제된 구 Section이 요구사항 본문 없이 남는 3GPP 관행에 대응.

> 주의: 제목 판정은 `ts_section_number.is_void_text` 의 낱말 경계 일치로 한다. 부분 문자열(`"void" in title`)로 보면 38.523-1 의 8.1.5.10.6 「… musim-AvoidedBandsList …」 처럼 낱말 속에 `void` 가 든 제목이 Void 로 잡힌다. 이 절은 하위 절 3개를 가진 시험 절이며, 이 오판을 걷어 내자 Rel-18 · Rel-19 의 두 건이 빠져 754 에서 752 가 되었다.

결과: 752 Void Section. 38.521-1(187), 38.523-1(135), 38.533(116)에 집중 — 적합성 시험 케이스의 Release 간 이관·폐기 흔적.

> 주의: 범위 제목(`5 to 7<탭>Void` · `4.3.1.1.1.9 to 4.3.1.1.1.11<탭>FFS`)은 절 하나가 아니라 비워 두거나 아직 정하지 않은 번호 묶음이라 절로 세우지 않는다. `split_heading` 이 범위를 한 덩어리 번호로 돌려주고 번호 판정이 거절하므로 `Invalid section number` Warning 으로만 남는다. 그래서 Void Section 수에 들어가지 않고, 범위 안의 번호마다 절을 만들지도 않는다. 현재 산출에서 107건이다(38.508-1 FFS 81 · Void 2, 38.521-3 7, 38.521-1 · 38.521-2 · 38.521-4 · 38.533 각 3, 38.523-1 · 38.523-3 각 2, 38.521-5 1). 공통 구현 = `scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `_RANGE_HEAD_RE`.

## Stage 1-7: 참조 추출

| 패턴 | 예시 | 생성 관계 |
|------|------|-----------|
| `clause X.Y.Z` | `see clause 5.3.1` | `referencesSection` (동일 Spec 내부) |
| `Annex X` | `refer to Annex B` | `referencesSection` (Annex level 1) |
| `TS 38.XXX` | `according to TS 38.521-1` | `referencesSpec` |
| `TS 38.XXX, clause X.Y` | `TS 38.508-1, clause 4.5.3` | `referencesSection` (교차 TS) |

- **교차 참조**: 읽기 규칙의 공통 구현 = `scripts/tsg/RAN/formal/common/ts_citation.py`(다섯 WG 파서 공통). 다른 문서를 가리키는 인용을 먼저 전부 떼어 낸 뒤, 남은 본문에서만 자기 문서 절(`clause` · `subclause` · `Section` · 복수 머리말 · `Annex`)을 읽는다. 다른 문서의 절은 그 문서가 범위 안이고 그 절이 같은 release 에 실재할 때만 간선이 된다. 변경 이력 절의 표 칸은 읽지 않는다.
  - 주의: 다른 문서 인용을 하나라도 놓치면 그 절이 **자기 문서의 같은 번호 절**로 해소된다. 없는 간선이 아니라 다른 간선이 생기므로 수로는 드러나지 않는다. 고친 뒤에는 늘고 준 간선의 표본을 원문에 대어 본다.
  - 주의: 문서와 머리말 사이에 쉼표나 여는 괄호가 낄 수 있다(`TS 38.213 [13] (clauses 9 and 10)`). 괄호를 건너지 못하면 38.331 의 IE 절이 자기 문서 9 · 10 절을 가리키게 된다.
  - 주의: 참고문헌 번호가 `of` 없이 절 번호 바로 뒤에 붙을 수 있다(`Annex A.3.3 [15]` · `clause 6.2.3G [4]`). 이 꼴을 다른 문서 인용으로 떼어 내지 않으면 [15] 문서의 A.3.3 이 자기 문서의 A.3.3 으로 해소된다. 문서가 적힌 인용(`TS 38.213 clause 7.7.1 [6]`)을 먼저 떼어 낸 뒤 맨 마지막에 읽는다.
  - 주의: 절 번호 판정은 글자 접미사(`5.3B.1.2`) · 변형 접미사(`6.2.2_1.3`) · 대시 접미사(`4.2-1`) · 마지막 구성요소가 글자 하나인 번호(`9.A`)를 포함한다. 마지막 구성요소를 놓치면 `clause 9.A, clause 9.1.5`의 연속 인용에서 문서 구분이 끊겨 뒤 번호가 자기 문서 절로 읽힌다. 해당 번호의 절이 없으면 대시 접미사 또는 마지막 글자 구성요소를 제거한 번호를 차례로 확인한다. 표 번호 `4.2-1` · 자리표시 `8.2.X` · 오타 `9.2.A`도 이 규칙을 적용하며, 제거한 번호의 절이 실제로 있을 때만 연결한다. 다른 번호로 추정해 바꾸지는 않는다.
  - 주의: 나열(`clauses 5, 6 and 7` · `7.5.2/7.6.2` · `4 through 6`) 전체가 한 문서를 가리키고, 범위는 사이 절까지 편다. 번호와 `of/in 문서` 사이에서는 괄호 속 절 제목과 표 번호만 건너뛴다.
  - 주의: 정규식의 공백 · 이음말은 각 분기의 한 위치에서만 일치시킨다. 두 위치에서 같은 공백과 일치할 수 있으면 긴 나열에서 매치가 실패할 때 확인할 조합이 이음말마다 두 배로 늘어 파싱이 오래 걸릴 수 있다.

결과:

- `referencesSection`: 79,042 (같은 TS 안 46,869 · 다른 TS 32,173, 66 spec-release 합)
- `referencesSpec`: 22,409

## Stage 1-8: JSON 출력

spec-release 별로 개별 JSON 을 저장하고 전체 요약을 `parse_summary_release.json` 에 둔다.

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_38.508-1_Rel-15.json
├── ...
├── ts_38.561_Rel-19.json          # 66 spec-release
└── parse_summary_release.json     # total · excluded_specs · skipped_spec_releases · per_spec_release
```

JSON 스키마 (spec-release 당):

```
{
  "spec_number": "38.533", "release": "Rel-19", "specVersion": "...", "parts": [...],
  "parse_date": "...", "stats": {sections, tables, figures, void_sections, total_references, total_references_spec},
  "sections": [ {sectionId, sectionNumber, sectionTitle, level, isVoid, parentSectionId,
                 childSectionIds, references, referencesSpec} ],
  "tables":   [ {tableId, tableNumber, tableCaption, sectionId} ],
  "figures":  [ {figureId, figureNumber, figureCaption, sectionId} ],
  "warnings": [ ... ]
}
```

## 파싱 결과 통계 (15 TS · 66 spec-release)

TS 별 값은 그 TS 가 참여한 release 전부의 합이다. release 별 분포는 설계 Spec A.1.3 (b). 기존 개요에는 38.533 24,892개 · 38.523-1 21,933개로 기록되어 있었고, 아래 상세 표에는 각각 25,146개 · 22,181개로 기록되어 있다. 두 기록의 입력·집계 기록 대조가 필요하므로 각각 보존하며, 하나의 동일 시점 집계로 합치지 않는다.

| TS | release 수 | Sections | Tables | Figures | Void |
|----|-----------|----------|--------|---------|------|
| 38.508-1 | 5 | 2,829 | 5,199 | 246 | 43 |
| 38.508-2 | 5 | 277 | 496 | 0 | 4 |
| 38.509 | 4 | 519 | 3 | 102 | 8 |
| 38.521-1 | 5 | 10,171 | 5,457 | 153 | 187 |
| 38.521-2 | 5 | 4,465 | 2,639 | 136 | 82 |
| 38.521-3 | 5 | 7,703 | 1,246 | 20 | 81 |
| 38.521-4 | 5 | 7,758 | 3,123 | 64 | 50 |
| 38.521-5 | 3 | 1,261 | 624 | 36 | 11 |
| 38.522 | 5 | 54 | 82 | 0 | 6 |
| **38.523-1** | 5 | **22,181** | **22,393** | **805** | **135** |
| 38.523-2 | 5 | 52 | 58 | 0 | 2 |
| 38.523-3 | 4 | 916 | 168 | 114 | 22 |
| **38.533** | 5 | **25,146** | **17,768** | **318** | **116** |
| 38.551 | 2 | 208 | 127 | 74 | 5 |
| 38.561 | 3 | 563 | 105 | 83 | 0 |
| **합계** | **66** | **84,103** | **59,488** | **2,151** | **752** |

본문 docx 가 추출되지 않은 spec-release 117 건은 파싱하지 않고 `parse_summary_release.json` 의 `skipped_spec_releases` 에 사유와 함께 기록한다.

## Warnings 분석 (4,866건)

| 유형 | 건수 | 원인 · 처리 |
|------|------|------|
| `Invalid section number` | 2,766 | Heading 스타일이지만 첫 토큰이 번호 문법에 맞지 않는 단락(`Editor's Note`, 번호 매긴 시험 절차 단계 등). Section 을 만들지 않는다 |
| `Duplicate table ID resolved` | 698 | 같은 release 안에서 같은 표 번호가 다시 나옴. 뒤의 것에 `_2` 등 접미사를 붙여 둘 다 보존 |
| `Duplicate figure ID resolved` | 447 | 그림 번호 중복. 표와 같은 방식으로 보존 |
| `Duplicate section ID` | 228 | 같은 release 안에서 같은 절 번호가 다시 나옴. 첫 등장 Section 을 유지하고 뒤 본문은 그 Section 에 이어 붙인다 |
| `Promoted non-heading paragraph` | 698 | 절 제목을 본문 스타일로 적은 문단. 앞뒤 문서 순서가 그 번호를 다음 절 자리로 증명할 때만 Section 으로 세운다(`seq.promote`) |
| `Recovered section number` | 27 | Heading 스타일 문단의 첫 토큰이 번호 문법에 어긋나는 경우. 오탈자 후보(직전 번호 기준)와 앞 문장 뒤에 붙은 번호 후보 중 문서 순서상 다음 절 자리인 것이 정확히 하나일 때만 그 번호로 Section 을 만들고, 번호 앞 문장은 앞 절 본문으로 돌린다(`seq.recover`) |
| `Annex title from next paragraph` | 2 | 부속서 머리(`Annex G (normative):`)에 제목이 없고 다음 문단에 따로 적힌 경우. 다음 문단을 제목으로 가져간다 |

집계는 각 JSON 의 `warnings` 배열을 첫 `:` 앞 문구로 묶어 센 값이다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/parse_ts_docx.py` | 수집·병합·toc 필터·계층·표/그림·참조·JSON 출력 일체 |

## 실행 방법

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/parse_ts_docx.py
```

소요 시간: 약 53분 (`nice`/`ionice` 저우선 실행 기준, 38.533 / 38.523-1 이 대부분). 출력 JSON 총 용량 약 48 MB.

## 파일 위치

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/              # 입력: spec/Rel-NN 별 docx (배포본 source + 변환물 derived, ts_release_slots)
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/          # 출력: 66 JSON + parse_summary_release.json
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Step-3: CQ Validation](step3_validation.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-14 | 15 TS 파싱 완료 (10,349 Sections, 25,911 Tables, 924 Figures, Void 223, Warnings 2,117) |
| 2026-04-27 | Phase-3 ts-parser 재실행 — sub-section 분해 깊어져 Section 33,948로 증가 (데이터 무결성 OK, 중복/orphan 0) |
| 2026-05-04 | docs Section 수치 33,948로 갱신 |
| 2026-09-24 | release-aware 산출(66 spec-release)로 통계 · Warnings · 출력 구조 · 실행 시간을 재측정해 교체(Section 83,381 · Tables 59,471 · Figures 2,151 · Void 740 · Warnings 4,234). 번호 추출 서술을 공통 번호 문법으로 정정 |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 52,600→79,042(더한 간선 26,634 · 뺀 간선 192, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 14,679→22,409, Section · 표 · 그림 · 계층은 그대로(구조 파일 67개 차이 0). 다른 TS 를 가리키는 절 간선 20,530→32,173, release 가 다른 간선 0. CQ 49/49 PASS |


## 참조 정정 후 파싱 확인

본문의 통계와 변경 이력은 종전 실행 기록으로 보존합니다. 정정 후 파싱 JSON은 TS 15종의 66개 spec-release와 요약 파일입니다. 별도 입력 목록 대조에서 입력 없음으로 건너뛴 117개와 제외 규격 0개를 확인했고, native release validator는 종료 코드 0으로 완료됐습니다. 새 파싱 수치는 Section 84,103개, Void 752개, Table 59,488개, Figure 2,151개, 절 참조 78,912개, 규격 참조 22,409개 및 경고 4,866건입니다. 파싱 요약 (실행 후 생성·배포 제외: `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`)과 [native release 검증기](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

이번 정정은 검토된 참조 추출 경로에 한정합니다. 미변경 필드와 규격 참조의 순서 보존은 별도 비교 근거에 따릅니다. 변경 참조와 연결된 201개 문맥을 검토했지만 모든 미변경 인용이나 전체 인용 재현율을 검증한 것은 아닙니다. RAN5 P3는 파싱 JSON을 직접 적재하며 이 경로에서 별도 JSON-LD 산출물을 생성하지 않습니다. [참조 추출 코드](../../../../../../scripts/tsg/RAN/formal/common/ts_citation.py)와 파싱 요약 (실행 후 생성·배포 제외: `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`).

DB 반영 후 파싱 JSON과 DB의 절 참조 쌍이 일치하며, 별도 생성기 집계도 절 참조 78,912개와 TS 38.533 대상 20,476개로 일치했습니다. 파싱 완료와 DB 대조, CQ 판정은 각각의 근거를 따릅니다. 후속 native 검사 네 개는 모두 종료 코드 0으로 완료됐습니다. 기준선 드리프트 검사는 85개를 평가해 모두 범위 안이며 drift 0개와 skip 0개입니다. Tier1과 Tier2 생성기의 verify-only 검사도 각각 종료 코드 0이고, 공통 데이터 품질 CQ는 PASS 85개, NO_DATA 0개, FAIL 0개입니다. 기준선 드리프트 결과 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 공통 데이터 품질 CQ 결과 (실행 후 생성·배포 제외: `logs/common/cq-data-quality/last_run_results.json`). 전체 무결성 검사는 이번 채택 이후 다시 실행하지 않았습니다.
