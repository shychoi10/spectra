# RAN5 Phase-4 Step-1: CR Parsing

## 개요

RAN5 CR 문서를 파싱하여 변경 근거(reasonForChange), 변경 요약(summaryOfChange), 미승인 영향(consequencesIfNotApproved), 영향 clause, Cross-Spec 영향, CR Pack 집계를 추출한다.

RAN5 CR은 **Cover Sheet와 CR 본문이 동일 DOCX에 합쳐진 단일 파일 구조**이므로 별도 Cover Sheet 파서가 없다. 통합 파서 `01_parse_cr_documents.py`가 파일 경로·본문 머리글·CR-Form 표·팩 커버를 읽고, CR 시트와 식별자를 대조한다.

### 결과 파일의 저장과 복구

통합 파서는 최종 `cr_documents.json`, `crpacks.json`, `parse_summary.json`의 집계·직렬화를 모두 마친 뒤 차례로 교체한다. 저장 중 예외나 `KeyboardInterrupt`가 발생하면 교체한 파일을 되돌려 이전 세 파일을 복구한다. Resume 상태와 배치 JSON은 최종 파일 저장이 성공한 뒤 정리하므로 같은 입력으로 재실행하면 완료한 배치부터 이어갈 수 있다.

프로세스를 강제로 종료했거나 전원 장애가 발생했다면 최종 세 파일과 Resume 상태를 확인한 뒤 다시 실행한다. 이 저장 경계는 이후 Neo4j 적재와 구분한다.

## 입력

### 경로

| 소스 | 경로 | 용도 |
|------|------|------|
| CR 문서 슬롯 | `data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-*/TSG/RP-*/**/*.docx` | Phase-0 이 추출·변환한 RP Pack 문서. `.doc` 는 같은 자리의 `.docx` 변환본으로 읽는다 |

모으는 규칙은 공용 `scripts/tsg/RAN/formal/common/cr_inputs.py` 의 `collect` 가 정한다(Phase-4 · Phase-8 CR 파서가 함께 쓴다). 팩 안 하위 폴더도 보고, 변환본이 있는 `.doc` 는 그 변환본이 `.docx` 로 이미 모이므로 건너뛰며, 변환본이 없는 `.doc` 는 따로 돌려준다.

### 당시 입력 파일 수

| 소스 | 파일 수 |
|------|--------|
| 슬롯 `.docx` (`.doc` 11,193 의 변환본 포함) | 42,691 |
| 팩 커버 `*_cover.docx` (제외) | 1,790 |
| 한 폴더의 배포 `X.docx` 와 `X.doc` 변환본 `X.doc.docx` 쌍에서 글이 적은 쪽 (제외, `docx_pick.drop_shipped_twins`) — R5-252974 `38.533 12.4.1.1 TT` 의 배포 `.docx` 가 Rel-18 · Rel-19 폴더에 하나씩 | 2 |
| 읽을 수 없는 문서 (변환본 없는 `.doc` 17 · ZIP 이 아닌 `.docx` 4, 산출 메타데이터 `unconverted_doc`) — 열기 실패 기록으로 넣음 | 21 |
| **파서가 수집한 파일** | **40,920** |

`collect_cr_documents()` 는 `cr_inputs.collect` 가 모은 목록에서 팩 커버만 뺀다. 팩 커버는 `_cover.docx` 접미로만 가른다 — 이름에 `Coverage` 가 든 CR 을 잘못 빼지 않게 하기 위해서다. 팩 커버는 CR 이 아니므로 **수집 단계에서 제외**하고 `CRPack.tsgMeeting` 소스로만 쓴다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | 파일 수집 (`cr_inputs.collect` + 팩 커버 제외) | ✅ |
| 1-2 | 파일명 파싱 (tdocNumber, specNumber, crNumber) | ✅ |
| 1-3 | RP 폴더명 → crPackId | ✅ |
| 1-4 | `find_cr_form_table()`: 서식 이름 칸이 둘 이상인 표 탐색 (`cr_form.is_form_table`). 행 ≥10 은 서식 본문 한 벌에 건다 (빈 문단으로 끊긴 서식은 `cr_form.form_block` 가운데 이름 칸을 가진 표의 행을 더한다) | ✅ |
| 1-5 | `cr_form.labelled_value()`: 이름 칸 기반으로 4개 필드 추출 | ✅ |
| 1-6 | `extract_other_specs()`: Cross-Spec 3종 (Core/Test/O&M) 추출 | ✅ |
| 1-7 | tdocNumber 중복 제거 (오류 없는 기록, TSG 회의 판정 순위가 앞서는 팩의 기록, 팩 커버가 그 Tdoc 을 적은 기록, 경로 순서의 첫 기록 차례) | ✅ |
| 1-8 | CRPack 집계 (tdocNumbers, releases) | ✅ |
| 1-9 | 프로세스 풀 8 workers(공용 `pool_run`) + 배치 2,000 + Resume | ✅ |
| 1-10 | JSON 출력 | ✅ |

## Stage 1-1: 파일 수집

```
data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-15/TSG/RP-XXXXXX/**/*.docx
```

수집 규칙:
- 확장자 `.docx` (대소문자 무시, 팩 안 하위 폴더 포함)
- `.doc` 는 변환본이 있으면 건너뛰고(변환본이 이미 모임), 없으면 `unconverted_doc` 로 남긴다
- 팩 커버 `*_cover.docx` 는 제외

주의: 폴더 `Rel-15`는 **RP Pack 다운로드 시점 분류**(즉 RP 목록 페이지에서 Rel-15 섹션에 있었던 Pack)를 의미할 뿐, 폴더 내 개별 CR의 **실제 Release**와는 다를 수 있다. 한 RP Pack에 여러 Release의 CR이 섞여 있는 것이 일반적이다. 실제 CR의 Release는 Stage 1-5에서 CR-Form Table의 `Release` 필드로 확인하고, TSG 회의 CR 시트가 그 CR 에 적은 값이 있으면 시트 값으로 맞춘다(Stage 1-7 의 주의).

> [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)의 Phase-4·Phase-8 표지 구분을 따른다.

> 읽을 수 없는 문서의 오류 기록·`unconverted_doc` 보존은 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)을 따른다.

## Stage 1-2: 파일명 파싱

파일명 예시: `38508-1_CR3115_(Rel-18)_R5-242321_description.docx`

| 필드 | 정규식 | 예시 값 |
|------|-------|---------|
| `tdocNumber` | `R5-\d{6}` | `R5-242321` |
| `specNumber` | `^(\d{2})(\d{3})(-\d+)?_` | `38.508-1` |
| `crNumber` | `_CR(\d+(?:r\d+)?)` | `3115` (리비전 포함 시 `3115r1`) |

**파일명에서 R5 번호를 찾지 못한 경우** `extract_tdoc_from_document()`가 본문 앞 8개 문단에서 자기 문서의 제출번호를 찾는다. 3GPP/TSG 머리글의 번호를 먼저 보고, CR 서식 표가 있는 문서에서는 변경 설명이 시작되기 전 문단의 번호도 본다. `R5s` 번호는 보존하고 `R5_`는 `R5-`로 정규화한다. CR-Form 표 셀의 참조 번호는 이 fallback의 대상에 넣지 않는다. 추출 실패 경로와 집계는 산출 메타데이터에 남는다.

실측 추출 실패: **1,839건**. 1,828건은 Discussion·TP analysis·Status Report 등 팩 안의 CR 이 아닌 보조 문서이고, 11건은 CR 서식을 가진 TSG 직접 제출 문서다(Stage 1-7). 이와 따로, TSG CR 디렉토리에 든 문서 하나(RP-193059)는 WG 번호를 읽지만 CR 기록이 되지 않고 `tsg_direct_cr` 에 남는다(Stage 1-7 의 주의).

> 주의: 파일 이름에 CR 번호가 없으면 서식 머리의 CR · rev 칸으로 채운다(파서의 `form_fields` 자리). `R5-183717_NB_IOT_36.903_6.2.18.docx` 처럼 이름에 번호를 적지 않은 CR 이 있고, 그 CR 의 사본이 모두 그런 이름이면 이 자리 말고는 번호를 얻지 못해 Phase-8 청크의 `crNumber` 가 빈다. 이름을 서식보다 앞세우는 것은 서식 칸이 틀린 문서가 있어서다(`R5-197579` 는 이름이 CR0111r1, 서식 칸이 `01110267`). 개정은 rev 칸이 숫자이고 0 이 아닐 때만 `r{개정}` 으로 붙이고, rev 칸이 비면 번호만 쓴 뒤 CR 시트 개정으로 채운다(Stage 1-7 의 주의). RAN5 에서 이름에 CR 번호가 없는 기록은 2,243개이고, 2,240개가 서식에서 번호를 얻는다. 나머지 셋(R5-206769 · R5-206857 · R5-206858, 38.905 TP 분석 갱신 CR)은 서식 머리에도 번호가 없어 CR 시트 번호로 채운다. CR 번호가 빈 기록은 없다.

## Stage 1-3: RP 폴더 → crPackId

CR 파일이 든 **팩 디렉토리 이름**(`Rel-*/TSG/` 바로 아래 폴더)을 `crPackId`로 사용한다 (예: `RP-181570`). 팩 안 하위 폴더에 든 파일도 같은 팩 이름을 받는다. 같은 RP 폴더 내의 모든 CR은 동일한 CRPack에 속한다.

```python
cr_pack_id = cr_inputs.pack_id(cr_path, INPUT_DIR)  # RP-NNNNNN
```

총 **1,430개** 고유 RP 번호가 발견되어 CRPack 노드로 저장된다.

## Stage 1-4: CR-Form Table 탐색

RAN5 CR의 CR-Form은 고정된 인덱스가 아니라 **문서 내 여러 테이블 중 조건을 만족하는 것**을 찾는다:

```python
def _has_form_label(table) -> bool:
    return any(
        cr_form.is_label(c.strip(), label)
        for cells in docx_text.table_rows(table)
        for c in cells[:2]
        for label in cr_form.FORM_LABELS
    )


def find_cr_form_table(doc: Document):
    for table in cr_form.form_tables(doc):
        if not cr_form.is_form_table(table):
            continue
        body = [
            t for t in cr_form.form_block(table)
            if t is table or _has_form_label(t)
        ]
        if sum(len(t.rows) for t in body) >= 10:
            return table
    return None
```

조건:
1. 행 수 ≥ 10
2. 서식 이름 칸(`Reason for change` · `Summary of change` · `Consequences if not approved` · `Clauses affected` 등)이 둘 이상

`cr_form.form_tables` 는 겉 표 칸 안에 든 서식 표도 내놓는다. 이름 칸 글귀는 NFKC 정규화 뒤 앞부분 일치로 읽는다 — 저자가 바꿔 쓴 이름(`Reason history for change:` R5-198186 · `Consequences if not- approved:` R5-205943)도 이름 칸으로 본다. 두 조건을 만족하는 **첫 번째 테이블**이 CR-Form Table로 채택된다. 어떤 테이블도 조건을 만족하지 못하면 `"CR Form Table not found"` 에러가 기록된다. 10행 하한은 이 묶음 가운데 서식 본문 이름 칸을 가진 표의 행만 더한다(`find_cr_form_table`). metadata 칸(Title · Source · Release · Date 등)만 든 표의 행은 세지 않으므로, 앞 표가 metadata 뿐이고 이름 칸 표의 행 합이 10 미만인 분할(14행 서식의 5+9, Date 칸이 있는 서식의 6+8)은 `CR Form Table not found` 이며 지원 범위 밖이다. 이 WG 입력 40,920 문서 가운데 열린 40,899 에서 이 모양은 0 건이다(열지 못한 21 은 변환본 없는 .doc 17 · IRM 암호화 4 로 파서도 열기 실패를 기록한다). metadata 칸을 읽는 `cr_form.form_fields` 자체에는 행 하한이 없지만 Phase-4 는 서식 표를 찾은 뒤에만 부르므로 이 모양에서는 그 값도 얻지 못한다. RAN5 Phase-8 청크 파서(`01_parse_cr_chunks.py` 의 `_form_table`)는 행 하한 없이 서식 이름 칸을 가진 첫 표를 골라 본문 네 칸과 `form_fields` 의 제목 · 분류를 읽으므로 이 모양에서도 값을 얻는다. 받는 모양과 거부하는 모양은 `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` 가 다섯 WG 파서에 고정한다.

## Stage 1-5: 필드 추출 (4개)

`cr_form.labelled_value(table, label)` 은 세 자리를 차례로 본다.

1. 서식 표에서 그 이름 칸이 있는 행의, 이름 글이 아닌 첫 값
2. 이름 칸이 추적 변경으로 지워져 값만 남은 경우 — 서식 틀에서 그 이름이 설 자리의 값
3. 서식 하나를 빈 문단으로 끊어 표 둘로 둔 경우(R5s190918 은 `Reason for change` 까지를 앞 표에 둠) — 서식 표와, 글 있는 문단 없이 앞뒤로 이어진 표(`cr_form.form_block`)의 이름 칸

> 주의: 이름 칸으로 읽은 값(`cr_form.labelled_value`)이 비면 서식 틀의 자리로 다시 읽는다(`scripts/tsg/RAN/formal/common/cr_form_slot.py` 의 `form_value`). 이름 칸 행과 서식 틀에서 다음 칸의 이름 칸 행 사이가 그 칸의 자리이고, 그 자리에 글 있는 행이 꼭 하나이며 도움말 행이 아닐 때만 값으로 읽는다. 마지막 칸 `Clauses affected` 의 이름 칸을 지운 서식, 이름 칸 글자가 망가진 서식(`lauses affected:` · `Summfary of change:`), 이름 칸 행을 비우고 값을 바로 아래 행에 적은 서식이 이것으로 읽힌다. 이름 칸 행이 있어도 서식 틀에서 바로 다음 칸의 이름 칸 행이 없으면 자리를 정하지 않는다. 다음 칸의 값이 그 자리에 들 수 있어서다(R4-2108478 은 `Clauses affected` 이름 칸을 지우고 값을 `Consequences if not approved` 행 아래에 둔다). 이름 칸으로 읽은 값은 바꾸지 않으므로 이 읽기는 빈 칸만 채운다. 이 WG 에서 이것으로 채운 칸은 R5s220398 의 `consequencesIfNotApproved` 하나다. 이름 칸 행을 비우고 값을 바로 아래의 이름 칸 없는 행에 적은 서식이고, 값은 원문 그대로 `8.` 이다(저자가 적은 글이 그것뿐이다).

> 주의: LibreOffice 로 바꾼 CR 은 표지 Title · Work item code 칸의 `DOCPROPERTY` 필드 결과를 문서 속성 값으로 다시 계산해 써서, 원본 Word 가 비워 둔 결과 자리에 서식 틀의 낡은 값이 붙는다. 그래서 같은 이름의 원본 `.doc` 이 있는 변환본은 제목을 원본 Title 칸 글로 바로잡고(`scripts/tsg/RAN/formal/common/cr_word_title.py` 의 `form_title`), 작업 항목은 원본 칸에 결과가 빈 필드나 겹친 필드가 있을 때만 원본 글로 바로잡는다(`form_work_item`). 필드가 겹친 칸은 바깥 필드 결과가 안쪽 필드 끝 뒤에 이어지는 글자를 변환본이 빠뜨리기 때문이다(RAN5 `R5-205899` 의 `TEI14_Test, LTE_V2X-UEConTest` 가 `…UEConTes` 로 남는다). 작업 항목에 이 조건을 거는 것은 `.doc` 본문 이야기가 변경 추적으로 지운 글도 담고 있어서다(RAN4 `R4-2108257` 원본 글 `NR_HST-coreCore`). 이 WG 에서 바뀐 값은 제목 73건 · 작업 항목 29건이다. `R5-195322` 제목에서는 원본 제목과 붙어 있던 시험 항목 7.9A.1의 설명을 제거했다. `R5-192002` 작업 항목은 `5GS_NR_LTE-UEConTest 5GS_NR_LTE-UEConTest` 에서 `5GS_NR_LTE-UEConTest` 로 바뀐다.

서식 표 자신을 먼저 본다. 이웃한 변경 설명 표(TTCN 변경 표 등)가 같은 `Reason for change` 이름을 달 수 있기 때문이다. `extract_other_specs()` 도 같은 표 묶음의 행을 읽는다.

다음 표는 CR-Form의 **본문 설명 칸 4개**다. CR 객체의 식별자·Release·Title·Work item 등의 필드는 각 추출·보정 단계에서 별도로 구성한다:

| 저장 필드 | 라벨 (대소문자 무관) |
|-----------|---------------------|
| `reason_for_change` | `reason for change` |
| `summary_of_change` | `summary of change` |
| `consequences_if_not_approved` | `consequences if not approved` |
| `clauses_affected` | `clauses affected` |

Title·Work item·Release와 CR 식별자의 추출·보정은 위 단계 및 파서의 `CRDocumentData` 정의를 따른다. Source·Category 등 Phase-1 메타데이터의 소유 범위와 본문 설명 4칸의 추출 범위를 구분한다. TSG 회의 번호는 CR-Form 이 아니라 팩 커버에서 읽는다(Stage 1-8).

## Stage 1-6: Cross-Spec 영향 (3종)

`extract_other_specs()`는 CR-Form Table에서 "Other specs" 또는 "Other core" 키워드가 있는 행을 찾아, 그 행부터 아래 최대 4개 행에서 Spec 번호 패턴을 추출한다.

번호는 공용 `cr_form.text_specs` 가 읽는다. 부분 번호까지 읽고(`36.521-5`), 코퍼스에 실재하는 번호(Phase-0 TS·TR `source/` 슬롯 이름)에 맞춘다 — 적힌 그대로가 실재하면 그대로, 아니면 꼬리의 앞자리 0 을 뗀 꼴이 실재할 때만 그 꼴을 쓴다(`38.101-01` → `38.101-1`, `38.817-01` 은 그대로). 꼬리 뒤에 숫자나 `.세 자리` 가 오면 꼬리로 읽지 않는다(`38.213-38.214` 는 두 번호).

각 행의 텍스트에 `core`/`test`/`o&m` 키워드가 있는지 확인하여 3개 리스트에 분류한다:

| 필드 | 조건 |
|------|------|
| `affects_core_spec` | 행 텍스트에 "core" 포함 |
| `affects_test_spec` | 행 텍스트에 "test" 포함 |
| `affects_om_spec` | 행 텍스트에 "o&m" 또는 "o & m" 포함 |

실측 분포 (29,438 CR 중 Cross-Spec이 하나라도 있는 CR = **5,638건, 19.2%**):

| 관계 | Neo4j 실측 수 |
|------|--------------|
| `affects_core_spec` 개별 값 총합 | — |
| `AFFECTS_CORE_SPEC` (Neo4j, 허브 Spec 만) | 88 |
| `AFFECTS_TEST_SPEC` (Neo4j, 허브 Spec 만) | 6,292 |
| `AFFECTS_OM_SPEC` (Neo4j) | 1 |

대부분의 Cross-Spec 영향이 Test Specs에 집중된 것은 RAN5가 **적합성 시험 WG**인 특성을 반영한다. Core/O&M Spec 영향은 희소하다.

## Stage 1-7: tdocNumber 중복 제거

같은 CR 이 여러 Pack 이나 여러 Rel 폴더에 재등장하는 경우를 대비해 `tdocNumber` 마다 기록 하나만 남긴다. 오류 없는 기록, TSG 회의 판정 순위가 앞서는 팩의 기록, 팩 커버가 그 Tdoc 을 적은 기록, 경로 순서의 첫 기록 차례로 고른다. 경로 순서만으로 고르면 열리지 않거나 서식이 없는 사본이 읽힌 사본을 가리고, 승인되지 않은 팩의 사본이 CR 의 팩이 된다.

```python
def deduplicate_by_tdoc(results, listed=frozenset()):
    seen = {}
    for r in sorted(results, key=lambda r: (bool(r.errors), tsg_cr_decision.rank(r.tdoc_number, r.cr_pack_id),
                                            (r.cr_pack_id, r.tdoc_number) not in listed, r.source_path)):
        if r.tdoc_number and r.tdoc_number not in seen:
            seen[r.tdoc_number] = r
    return sorted(seen.values(), key=lambda r: r.source_path)
```

중복 제거 앞에 두 가지를 먼저 가린다. 팩 안 CR 폴더에 든 첨부 문서(`cr_attachments.split`)와 TSG CR 디렉토리에 든 문서(`tsg_cr_decision.split_tsg_cr`)다. 중복 제거 뒤에는 Spec · CR 번호 · Release 를 CR 시트 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 각각의 판단은 아래 주의에 있다.

실측: 40,920 파일 → 29,438 unique CR (중복 9,614 제거 + tdocNumber 추출 실패 1,839 · CR 폴더 첨부 27 · TSG CR 디렉토리 문서 1 · CR 서식이 없는 문서 1 제외). 추출 실패 1,839 은 CR 서식이 없는 팩 첨부(TP 분석·토의 문서 등) 1,828 과 CR 서식을 가진 TSG 직접 제출 문서 11 이다. 뒤의 11 은 WG 문서 번호가 없어 CR 식별자를 구성할 수 없으므로 산출 메타데이터 `tsg_direct_cr` 에 남긴다.

> 주의: 같은 CR 이 두 팩 디렉토리에 놓이면 TSG 회의 판정 순위가 앞서는 팩의 기록을 고른다(`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). 판정은 TSG RAN 회의 보고서 zip 의 TDoc 목록(`TDoc_List_Meeting_RAN#NN_*.xlsx`) CR 시트에서 (팩 · WG 문서) 쌍마다 읽는다. RAN5 에서 첨부 경로를 빼고 두 팩 이상에 놓인 CR 은 42개이고, 판정 순위로 고른 팩 · 경로 순서로 고른 팩 · 남은 기록의 팩이 모두 같다. 순위가 같은 CR 은 없어 `cover_listed` 로 가른 CR 도 없다. 42개 가운데 40개는 RAN#100 의 CR 로, 파일이 RP-230977 또는 RP-230978 과 RP-230979 에 함께 있고 시트는 RP-230977 · RP-230978 에만 `approved` 로 둔다(RP-230979 커버가 두 팩의 CR 을 함께 적어 커버만으로는 가르지 못한다). `R5-237749` 는 RAN#102 시트가 RP-232813 에 `approved`, RP-232814 에 `withdrawn` 으로 둔다. 나머지 하나 `R5-197218` 은 아래 TSG CR 디렉토리의 경우다.

> 주의: TSG 회의 CR 시트에 팩 행이 없고 TDoc 시트가 그 RP 번호를 `CR` 로 적은 디렉토리(`Rel-*/TSG/RP-NNNNNN/`)는 WG CR 팩이 아니라 TSG 에 RP 번호로 바로 올라온 CR 이다(`tsg_cr_decision.split_tsg_cr`). 그 안의 문서가 WG 번호를 이름에 적어도 CR 기록으로 만들지 않고 `tsg_direct_cr` 에 `wg_tdoc` 으로 남긴다. 기록으로 만들면 WG CR 의 팩이 없는 팩으로 바뀌거나 없는 CRPack 노드가 생긴다. RAN5 에서는 RP-193059(RAN#86, 38.523-1) 하나로 `wg_tdoc` 이 R5-197218 이다. R5-197218 자신은 팩 RP-191692(RAN#85 `approved`)의 CR0887 기록으로 남고, RP-193059 의 CRPack 노드는 없다.

> 주의: 팩 안 CR 폴더(`RP-NNNNNN/R5-NNNNNN/`)에 든 다른 번호의 문서는 그 폴더 번호의 CR 이 따로 기록되었으면 CR 이 아니라 첨부로 보고 뺀다(`scripts/tsg/RAN/formal/common/cr_attachments.py`, 뺀 경로는 메타데이터 `cr_folder_attachments`). RAN5 에서 뺀 경로는 27개다. 이 가운데 10개는 첨부를 가리기 전 산출에서 CR 기록이 쓰던 경로이고, 그 10개 Tdoc 은 첨부 사본밖에 없어 CR 기록이 사라졌다. 9개(R5-181524 · R5-181525 · R5-181830 · R5-181832 · R5-187284 · R5-190859 · R5-192025 · R5-192448 · R5-193288)는 다른 CR 폴더에 든 TP 분석 · 토의 문서로, 파일 이름이나 문서 앞부분에 적힌 그 문서 자신의 Tdoc 번호로 CR 기록이 되어 `CR Form Table not found` 오류를 가졌던 것이다. `R5-221179` 는 RP-220086 의 R5-221779 폴더에 든 파일로, Phase-1 이 R5-221179 `REVISED_TO` R5-221779 를 갖고 RAN#95e 시트는 R5-221179 를 RP-220086 에 적지 않고 R5-221779 를 `approved` 로 둔다. 나머지 경로는 같은 첨부가 다른 release 디렉토리에 다시 실린 사본이거나 따로 기록된 CR 의 사본이다(예: `RP-200065/R5-201241/R5-201240.docx`. R5-201240 은 RAN#87e 시트가 RP-200066 에 `approved` 로 두고 기록도 RP-200066 사본이다).

> 주의: 같은 Tdoc 번호의 기록 가운데 CR 서식을 가진 것이 하나도 없는 문서는 팩 디렉토리에 놓였어도 CR 이 아니므로 CR 기록에서 뺀다(`cr_attachments.split_no_form`, 뺀 경로와 그 Tdoc 번호는 메타데이터 `no_cr_form`). 남기면 `CR Form Table not found` 오류만 가진 기록이 CR 확장과 팩 소속(`hasCR`)을 얻고, 적재기가 Phase-1 의 그 Tdoc 에 :CR 레이블을 붙인다. 앞 문단의 첨부 규칙은 폴더 번호와 다른 번호의 문서만 가리므로 이런 문서를 잡지 못한다. RAN5 에서는 `R5-244000`(RP-240954 의 R5-244000 폴더, 38.903 Rel-18 PRD 문서) 하나다. 본문 XML 어디에도 `Reason for change` · `CHANGE REQUEST` 글귀가 없다. Phase-1 Type 이 `CR` 이라 그 노드의 :CR 레이블은 남지만 CR 확장과 팩 소속은 없다. Phase-8 은 같은 메타데이터의 경로로 이 문서를 청크에서 뺀다.

> 주의: CR 의 Spec · CR 번호 · Release 는 TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 적은 값으로 맞춘다(`tsg_cr_decision.correct_identity(unique_results)`). RAN5 기록도 RAN1~RAN4 처럼 `cr_number` 에 숫자만 두고 개정은 따로 `rev` 에 둔다. `correct_identity` 는 개정 꼬리를 떼고 번호만 견주며 개정을 다루지 않고, 개정은 그 뒤 `correct_revision` 이 시트 값으로 채운다(번호를 시트 값으로 고친 CR 은 시트 개정, 번호가 시트와 같고 기록에 개정이 없으면 0 이 아닌 시트 개정, 기록에 개정이 있으면 그대로 둔다). 파일 이름 · 서식 머리 · 서식 `Release:` 칸은 어느 하나도 늘 옳지 않아서다. CR 번호와 Release 는 시트를 따르고, Spec 은 파일 이름과 서식 머리가 같은 Spec 을 적으면 시트가 달라도 문서 값을 둔다. 고친 값은 메타데이터 `registry_identity_corrections` 에 필드마다 [읽은 값, 시트 값]으로(개정은 `rev` 필드로), 시트와 달라도 둔 Spec 은 `registry_identity_kept_spec` 에, 시트에 쌍이 없어 문서 값을 그대로 둔 CR 의 수는 `registry_identity_unlisted` 에 남는다. 현재 코드로 같은 입력을 다시 파싱하면 고친 CR 은 78개다. CR 번호를 고친 것이 4개, 개정을 채운 것이 12개, Release 를 고친 것이 65개다. 개정만 채운 9개(R5-192401 · R5-192504 · R5-204726 · R5-225616 · R5-231611 · R5-235932 · R5-237956 · R5-247884 · R5-255395)는 문서가 개정을 적지 않아 시트 개정 1 을 적은 것이다. 파일 이름에 개정이 없거나(`CR0626`) 서식 rev 칸이 비어 있고, 시트와 Phase-1 목록은 모두 개정 1 로 적는다. 문서가 적은 개정은 시트와 달라도 바꾸지 않는다. 번호를 고친 4개 가운데 3개(R5-206769 · R5-206857 · R5-206858)는 파일 이름과 서식 머리 어디에도 번호가 없어 시트 번호와 시트 개정으로 채운 것이다(Stage 1-2 의 주의). 읽은 번호를 바꾼 것은 `R5-197237` 하나로, 파일 이름의 CR1292 는 R5-196833 이 쓰는 번호이고 시트는 1293 으로 적는다. Release 는 Rel-16 → Rel-17 25 · Rel-15 → Rel-16 11 · Rel-15 → Rel-17 8 · Rel-18 → Rel-19 5 등이다. Spec 을 고친 CR 은 없고 `registry_identity_kept_spec` 은 비어 있으며, 시트에 쌍이 없는 CR 은 5,074개다. 정본 `parsed_cr/RAN5/cr_documents.json` 은 번호와 개정을 나누기 전 코드가 만든 산출이라 아직 `cr_number` 에 개정 꼬리가 붙어 있고, 그 메타데이터는 위 개정 9개를 번호 수정으로 세어 CR 번호 13개 · Release 65개로 적는다.

## Stage 1-8: CRPack 집계

```python
def build_crpacks(results):
    packs = defaultdict(lambda: {"tdoc_numbers": [], "release_set": set()})
    for r in results:
        packs[r.cr_pack_id]["tdoc_numbers"].append(r.tdoc_number)
        packs[r.cr_pack_id]["release_set"].add(r.release)
    ...
```

각 CRPack은 `crPackId`, `tdocNumbers`(정렬), `releases`(중복 제거·식별 보정 뒤 각 CR의 `release` 값 집합), `crCount`, `tsgMeeting` 을 가진다. **tsgMeeting 은 팩 커버**(`RP-NNNNNN_cover.docx`, 같은 팩이 여러 Rel 폴더에 있으면 그 커버 전부) 앞 다섯 문단에서 `(TSG[- ]?)?RAN\s*(Meeting\s*)?#(\d+)` → `RAN#NNN` 으로 읽는다. 커버가 없거나 못 읽으면 null, 한 팩의 커버들이 서로 다른 회의를 가리키면 null 로 두고 충돌로 기록한다 — 추정값으로 메우지 않는다. 채움·커버 없음·읽기 실패·충돌 수는 `crpacks.json` 의 `metadata.tsg_meeting` 에 남는다.

실측: **1,430 CRPack** — tsgMeeting 채움 1,430 · 커버 없음 0 · 읽기 실패 0 · 충돌 0 (RAN#78~RAN#112, 35 회의).

## Stage 1-9: 병렬 처리와 Resume

입력을 배치로 나누어 처리하고, 사용 가능한 메모리에 맞춰 프로세스 풀의 동시 워커 수를 제한한다. 아래 40,920개 입력과 21개 배치는 이전 실행의 규모다.

- **프로세스 풀**: 공용 `scripts/tsg/RAN/formal/common/pool_run.py`의 `run_all`을 사용하며 기본 상한은 `MAX_WORKERS = 8`이다. `SPECTRA_PARSE_WORKERS`를 양의 정수로 지정하면 이 값과 기본 상한 중 작은 수만큼 워커를 사용한다. 메모리가 부족한 PC에서는 실행 전에 `export SPECTRA_PARSE_WORKERS=1`로 제한한다. 워커가 죽어 풀이 깨지면(메모리 제한의 OOM 등) 끝나지 못한 항목만 워커 수를 반으로 줄여 다시 돌리고, 워커 1개로도 깨지거나 항목 함수가 예외를 던지면 멈춘다 — 부분 산출을 쓰지 않는다. 워커는 문서마다 순환 GC 를 돌린다(python-docx 문서의 순환 참조가 lxml 트리를 붙잡아 워커 메모리가 쌓이므로)
- **배치 크기**: `BATCH_SIZE = 2000` (21개 배치)
- **배치별 부분 결과 저장**: `ontology/output/tsg/RAN/formal/parsed_cr/RAN5/cr_documents_batch_{idx:03d}.json`
- **Resume 상태 파일**: `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json`에 `{batch_idx, results_count, input_fingerprint}` 기록. 입력 지문은 배치 크기, 파서와 저장소 안에서 import 한 모듈의 원문, Spec 참조 판정에 쓰는 spec 번호 집합, 입력 파일의 경로 · Release · 내용으로 만든다
- **재시작**: 실행 시작 시 Resume 파일이 있고 지문이 지금 실행의 지문과 같으면 `start_batch`를 마지막 완료 배치 다음으로 설정. 지문이 다르면(새 회의로 입력이 늘었거나, 파일 내용 · 배치 크기 · 파서가 바뀌었으면) 앞 배치 JSON 과 Resume 파일을 지우고 처음부터 돈다 — 배치 순번이 가리키는 파일이 바뀌어 지운 문서가 남고 새 문서가 빠지므로. 앞 배치 JSON(`cr_documents_batch_000` ~)을 모두 다시 읽은 뒤 미처리 배치만 처리. 앞 배치 JSON 이 하나라도 없으면 멈춘다(그 배치가 산출에서 빠지므로)
- **정상 완료 시**: `cleanup_partial_files()`가 배치 JSON과 Resume 파일을 모두 삭제

## Stage 1-10: JSON 출력

| 파일 | 실제 크기 | 내용 |
|------|----------|------|
| `cr_documents.json` | 31,387,301 B | `{metadata, documents: [...]}` — unique CR 29,438건. 당시 스키마 설명에 기록된 15개 필드(tdoc_number, cr_pack_id, release, spec_number, cr_number, reason_for_change, summary_of_change, consequences_if_not_approved, clauses_affected, affects_core_spec, affects_test_spec, affects_om_spec, rejected_spec_refs, source_path, errors). metadata 에 `tsg_direct_cr` · `tdoc_extraction_failed_paths` · `unconverted_doc` · `cr_folder_attachments` · `no_cr_form` · `other_wg_cr` · `registry_identity_corrections` · `registry_cover_number_corrections` · `registry_identity_kept_spec` · `registry_identity_unlisted` · `strict_namespace_opened` · `rejected_spec_refs` |
| `crpacks.json` | 871,911 B | `{metadata, packs: [...]}` — CRPack 1,430건. 각 pack에 crPackId, tsgMeeting, tdocNumbers, releases, crCount. metadata 에 tsg_meeting 채움 통계 |
| `parse_summary.json` | 1,318 B | total_files_found, unique_crs, duplicates_removed, tdoc_extraction_failed, field_coverage, release_stats(Rel별 total/with_reason/with_summary/errors) |


현재 `CRDocumentData`는 위 15개 외에 `rev` · `title` · `category` · `work_item` · `tsg_number` · `tsg_revision_of`를 정의한다. 표의 파일 크기와 건수는 당시 출력 측정값이며, 현행 필드 추가 후 크기를 재측정한 값과 구분한다.

## 파싱 결과 (실측)

| 항목 | 값 |
|------|-----|
| total_files_found | 40,920 |
| unique_crs | 29,438 |
| duplicates_removed | 9,614 |
| tdoc_extraction_failed | 1,839 |
| errors_count | 18 |
| crpacks_count | 1,430 |

### 필드 커버리지 (unique CR 29,438 기준)

| 필드 | 추출 성공 | 커버리지 |
|------|----------|---------|
| reasonForChange | 29,420 | 99.94% |
| summaryOfChange | 29,416 | 99.93% |
| consequencesIfNotApproved | 29,408 | 99.90% |
| clausesAffected | 29,379 | 99.80% |
| Cross-Spec (Core/Test/OM 중 1개 이상) | 5,638 | 19.15% |

### Release별 분포 (release 위계: TSG 회의 CR 시트 → 파일명 토큰 → CR-Form `Release:` 필드 → 입력 폴더 순)

`parse_summary.json`의 `release_stats`는 파서가 CR 객체에 저장한 `release` 필드 기준 집계다. 파서는 release 를 파일명 토큰을 1순위로, CR-Form Table의 `Release:` 필드를 2순위로, 입력 폴더명을 최후 fallback으로 읽고(여러 Rel 폴더에 미러된 동일 docx의 오귀속 방지), 중복 제거 뒤 TSG 회의 CR 시트가 그 쌍에 적은 release 가 있으면 시트 값으로 바꾼다(Stage 1-7 의 주의). 파일 이름이 `37571-3_CR0127_(Rel-10)_R5-201624.docx` 인 CR 은 시트가 Rel-16 으로 적어 Rel-16 이다.

| Release | unique CR | with_reason | with_summary | errors |
|-----------|----------|-------------|--------------|-------|
| Rel-13 | 18 | 18 | 18 | 0 |
| Rel-14 | 297 | 297 | 297 | 0 |
| Rel-15 | 3,869 | 3,869 | 3,869 | 0 |
| Rel-16 | 7,991 | 7,977 | 7,976 | 14 |
| Rel-17 | 8,488 | 8,488 | 8,486 | 0 |
| Rel-18 | 6,124 | 6,120 | 6,120 | 4 |
| Rel-19 | 2,651 | 2,651 | 2,650 | 0 |
| **합계** | **29,438** | **29,420** | **29,416** | **18** |

> 주의: release는 위계 결정값이므로 입력 폴더 분포와 다르다. 폴더 기준 통계가 필요하면 `source_path`로 직접 집계한다.

## 에러 분석 (18건)

에러는 `CRDocumentData.errors` 필드에 문자열 리스트로 기록된다. 실측 18 건의 원인은 둘이다.

- `DOCX open failed: 변환본 없는 Word 97-2003 문서(.doc) — 변환 대상` 14 건 (R5-198526 · R5-199329 · R5-200757 · R5-200972 · R5-201069 · R5-201238 · R5-201772 · R5-202714 · R5-202821 · R5-202822 · R5-202887 · R5-204823 · R5-204826 · R5-206750, 모두 TS 38.521-1 CR) — 변환본이 없는 `.doc` 17 개가 여러 Release 폴더에 미러된 14 개 Tdoc 이다. 파일 이름에서 얻은 Tdoc · Spec · CR 번호 · Release 만 가진 기록으로 남아 팩의 CR 목록과 `crCount` 에 빠지지 않는다.
- `DOCX open failed: 암호화(IRM)된 OOXML 을 담은 OLE 컨테이너` 4 건 (R5-241785 ~ R5-241788) — 권한 관리로 암호화된 파일이라 라이선스 없이는 본문을 읽을 수 없다.

`CR Form Table not found` 오류였던 `R5-244000` 은 CR 서식이 없는 문서라 `no_cr_form` 으로 빠졌고, 같은 오류였던 나머지 9 건은 다른 CR 폴더에 든 첨부라 CR 기록에서 빠졌다(Stage 1-7 의 주의).

## 스크립트

| 스크립트 | 역할 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py` | 통합 파서 (수집/파일명 파싱/Table 파싱/Cross-Spec/CRPack 집계/Resume/JSON 출력) |

## 실행 방법

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py
```

- 로그: `logs/tsg/RAN/formal/RAN5/phase-4/01_parse_cr_documents.log`
- Resume 상태: `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json`
- 중도 중단 시 다음 실행에서 마지막 완료 배치부터 재개(입력 · 배치 크기 · 파서가 그대로일 때만. 바뀌었으면 처음부터)

## 관련 문서

- [Phase-4 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-4 Spec](design-spec/tdoc_ontology_specs%28CR%29.md)
