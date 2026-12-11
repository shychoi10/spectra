# Step-1: CR Parsing

## 개요

CR 문서(8,874개)와 Cover Sheet(805개)에서 변경 근거, 요약, 미승인 영향, Cross-Spec 관계, CR Pack 구조를 추출한다.

### 결과 파일의 저장과 복구

파싱 후 [Step-2](step2_neo4j_loading.md)에서 실행하는 `03_generate_cr_jsonld.py`는 `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, `spec_dynamic.jsonld`를 모두 생성·직렬화한 뒤 차례로 교체한다. 저장 중 예외나 `KeyboardInterrupt`가 발생하면 교체한 파일을 되돌려 이전 네 파일을 복구한다. 이 단계의 파싱 JSON과 이후 Neo4j 적재는 각각 별도 단계다.

프로세스를 강제로 종료했거나 전원 장애가 발생했다면 네 파일과 구축 상태를 확인한 뒤 다시 실행한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Cover Sheet 파싱 | ✅ 완료 |
| 1-2 | CR 문서 파싱 | ✅ 완료 |

## 파이프라인

```
Cover Sheet (805개)              CR 문서 (8,874개)
        │                               │
        ▼                               ▼
┌──────────────────────┐  ┌──────────────────────────────┐
│ 01_parse_cover       │  │ 02_parse_cr_documents        │
│ - 표 구조 파싱       │  │ - reasonForChange 추출       │
│ - CRPack ID 추출     │  │ - summaryOfChange 추출       │
│ - TSG Meeting        │  │ - consequences 추출          │
│ - CR 목록 추출       │  │ - clausesAffected 추출       │
│                      │  │ - Cross-Spec 관계 추출       │
│ 603 CRPack           │  │ - tdocNumber 매칭            │
│ 5,992 CR entries     │  │ 5,939 unique CRs             │
└──────────────────────┘  └──────────────────────────────┘
        │                               │
        └───────────┬───────────────────┘
                    ▼
         cover_sheets.json + cr_documents.json
```

## Stage 1-1: Cover Sheet 파싱

### 파싱 전략

Cover Sheet의 Word 표(Table) 구조에서 CR Pack 메타데이터를 추출:
- **CR Pack ID**: 파일명에서 RP-XXXXXX 패턴 추출
- **TSG Meeting**: 첫 5 paragraph에서 `RAN#NNN` 패턴
- **CR 목록**: 표의 각 행(13컬럼)에서 TD# 컬럼의 `R2-\d{7}` 패턴
- **No-Cover 처리**: Cover Sheet 없는 Pack은 디렉토리 내 파일명에서 R2 번호 수집

### 입력

- 원본 .docx Cover Sheet: 105개 (`data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`)
- 변환 .docx Cover Sheet: 698개 (`data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`)
- 다른 WG 슬롯의 팩 표지: 2개 (RAN3 슬롯의 `RP-190561` · `RP-191427`, 둘 다 `.doc` 변환본. 두 팩에 RAN2 CR 이 놓여 있다)
- 총 805개 → 603 unique CRPack

### RAN2 고유

- RAN2 슬롯의 Cover Sheet 803개 중 698개가 .doc → `derived/`에서 .docx 변환본 사용
- 원본 .docx와 변환본 중복 시 RP번호 기준 dedup
- 최종 Neo4j 적재: 602 — 팩 후보 603 중 소속 CR 이 0 개인 RP-232569 는 만들지 않는다(`hasCR` 1..*, Spec §6). RAN#101 이 RP-232569 를 RP-232667 로 다시 냈고(CR 시트에 RP-232569 의 CR 은 모두 `reissued`), 그 CR 19 은 RP-232667 에 있다

### 결과

| 항목 | 값 |
|------|-----|
| Cover Sheet 입력 | 805개 |
| Unique CRPack (Cover 기반) | 603 (최종 Neo4j: 602) |
| CR 엔트리 | 5,992개 |
| TSG Meeting 추출 | 603/603 (100%) |

> 주의: RAN2 CR 이 다른 WG 슬롯의 팩에 놓이면 그 팩의 표지도 읽는다(`01_parse_cover_sheets.py` 가 `scripts/tsg/RAN/formal/common/cr_other_wg.py` 의 `foreign_packs` 로 찾는다). RAN3 슬롯의 `RP-190561` · `RP-191427` 이 그 둘이다. 표지 표의 CR 행은 R2 번호만 받으므로 두 팩에서는 RAN2 CR 행이 하나씩 들어오고 RAN3 CR 행은 들어오지 않는다. 이 표지를 읽지 않으면 두 CRPack 에 `tsgMeeting` 이 빠진다.

> 주의: CR 문서가 없어 표지에만 적힌 CR 은 TSG 회의 판정이 앞서는 팩에 둔다. 가장 앞선 판정이 `not listed`(팩은 CR 시트에 있는데 그 CR 의 행이 없음) 나 `not a pack` 이면 어느 팩에도 두지 않는다(`03_generate_cr_jsonld.py` 의 `generate_crpacks`). RAN#81 RP-181941 의 표지는 `R2-1813223` 을 적지만 CR 시트의 RP-181941 행에는 그 CR 이 없고, `R2-1813223` 은 CR 문서 기록도 없다. RAN2 에서 이렇게 빼는 CR 은 이 하나다.

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json`

---

## Stage 1-2: CR 문서 파싱

### 파싱 전략

CR 문서의 CR Form Table 구조에서 메타데이터를 추출:
- **tdocNumber**: 파일명에서 `R2-\d{7}` 추출 (실패 시 문서 내부 검색)
- **CR Form Table 판별**: 서식 본문 이름 칸(Reason for change · Summary of change · Consequences if not approved · Clauses affected)이 둘 이상인 표(`cr_form.is_form_table`). 행 수 하한 10행은 서식 본문 한 벌에 적용한다 — 빈 문단으로 끊어 표 여럿으로 둔 서식은 이어진 표(`cr_form.form_block`) 가운데 이름 칸을 가진 표의 행을 더한다
- **필드 추출**: reasonForChange, summaryOfChange, consequencesIfNotApproved, clausesAffected
- **Cross-Spec**: "Other specs affected" 셀에서 Core/Test/O&M 유형 분류. spec 번호는 부분 번호까지 읽고 코퍼스에 실재하는 번호(Phase-0 TS·TR `source/` 슬롯 이름)에 맞춘다(`cr_form.text_specs`). 적힌 그대로가 실재하면 그대로 두고, 아니면 꼬리의 앞자리 0 을 뗀 꼴이 실재할 때만 그 꼴을 쓴다 — 원문 오기 `38.101-01` → `38.101-1`, 실재 번호 `38.817-01` · `38.718-01-01` 은 그대로, `38.213-38.214` 는 두 번호

### CR 양식 표 선택

서식 표는 필드 라벨 셀이 둘 이상인 표다. 필드 라벨 셀 텍스트는 앞부분 일치로 읽고(텍스트가 조금 다른 서식 6 건이 이것으로 읽힌다) 추적 변경으로 지워진 필드 라벨 셀은 양식의 필드 위치로 읽는다(`scripts/tsg/RAN/formal/common/cr_form.py`). 서식 하나를 빈 문단으로 끊어 표 둘로 둔 문서도 한 서식으로 읽는다(`cr_form.form_block` — 서식 표와, 글 있는 문단 없이 앞뒤로 이어진 표).

10행 하한은 이 묶음 가운데 서식 본문 필드 라벨 셀을 가진 표의 행만 더한다(`find_cr_form_table`). metadata 칸(Title · Source · Release · Date 등)만 든 표의 행은 세지 않으므로, 앞 표가 metadata 뿐이고 필드 라벨 셀 표의 행 합이 10 미만인 분할(14행 서식의 5+9, Date 칸이 있는 서식의 6+8)은 `CR Form Table not found` 이며 지원 범위 밖이다.

**WG별 입력 확인:** 이 WG 입력 8,874 문서는 모두 열렸고 이 모양은 0 건이다. metadata 칸을 읽는 `cr_form.form_fields` 자체에는 행 하한이 없지만 Phase-4 는 서식 표를 찾은 뒤에만 부르므로 이 모양에서는 그 값도 얻지 못한다.

**단계별 적용 차이:** RAN5 Phase-8 청크 파서(`01_parse_cr_chunks.py` 의 `_form_table`)는 행 하한 없이 서식 필드 라벨 셀을 가진 첫 표를 골라 본문 네 칸과 `form_fields` 의 제목 · 분류를 읽으므로 이 모양에서도 값을 얻는다. 받는 모양과 거부하는 모양은 `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` 가 다섯 WG 파서에 고정한다.

### 빈 필드 값의 위치 기반 보완

필드 라벨로 읽은 값(`cr_form.labelled_value`)이 비면 양식의 필드 위치로 다시 읽는다(`scripts/tsg/RAN/formal/common/cr_form_slot.py` 의 `form_value`). 필드 라벨 행과 서식 틀에서 다음 칸의 필드 라벨 행 사이가 해당 필드의 값 범위이고, 그 범위에 텍스트가 있는 행이 꼭 하나이며 도움말 행이 아닐 때만 값으로 읽는다.

**적용 예:** 마지막 필드 `Clauses affected` 의 필드 라벨을 지운 서식, 필드 라벨 문자가 망가진 서식(`lauses affected:` · `Summfary of change:`), 필드 라벨 행을 비우고 값을 바로 아래 행에 적은 서식이 이것으로 읽힌다. 필드 라벨 행이 있어도 서식 틀에서 바로 다음 칸의 필드 라벨 행이 없으면 값 범위를 정하지 않는다. 다음 칸의 값이 그 범위에 포함될 수 있어서다(R4-2108478 은 `Clauses affected` 필드 라벨을 지우고 값을 `Consequences if not approved` 행 아래에 둔다). 필드 라벨로 읽은 값은 바꾸지 않으므로 이 읽기는 빈 칸만 채운다.

**WG별 보완 결과:** 이 WG 에서 이것으로 채운 칸은 R2-2006178 의 `summaryOfChange`(필드 라벨 문자가 망가짐)와 R2-2206883 의 `clausesAffected`(마지막 필드 라벨을 지움) 둘이다.

> 주의: LibreOffice 로 바꾼 CR 은 표지 Title · Work item code 칸의 `DOCPROPERTY` 필드 결과를 문서 속성 값으로 다시 계산해 써서, 원본 Word 가 비워 둔 결과 자리에 서식 틀의 낡은 값이 붙는다. 그래서 같은 이름의 원본 `.doc` 이 있는 변환본은 제목을 원본 Title 칸 글로 바로잡고(`scripts/tsg/RAN/formal/common/cr_word_title.py` 의 `form_title`), 작업 항목은 원본 칸에 결과가 빈 필드나 겹친 필드가 있을 때만 원본 글로 바로잡는다(`form_work_item`). 필드가 겹친 칸은 바깥 필드 결과가 안쪽 필드 끝 뒤에 이어지는 글자를 변환본이 빠뜨리기 때문이다(RAN5 `R5-205899` 의 `TEI14_Test, LTE_V2X-UEConTest` 가 `…UEConTes` 로 남는다). 작업 항목에 이 조건을 거는 것은 `.doc` 본문 이야기가 변경 추적으로 지운 글도 담고 있어서다(RAN4 `R4-2108257` 원본 글 `NR_HST-coreCore`). 이 WG 에서 바뀐 값은 제목 0건 · 작업 항목 0건이다.

### 입력

- `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/` 의 CR .docx(원본과 .doc 변환본) 8,872개와 RAN3 슬롯에 놓인 RAN2 CR 2개(`cr_other_wg`), 모두 8,874개 → unique 5,939 tdocNumber

### RAN2 고유 — cover 오탐 버그 수정

`'cover' in f.name.lower()` → `f.name.lower().endswith('_cover.docx')` 로 변경.

파일명에 "Recovery", "Coverage", "discovery" 등이 포함된 CR 이 false positive로 제외되는 버그였다. 지금 입력에서 이런 이름의 CR .docx 는 28개이고 모두 CR 로 읽는다.

### 제외 규칙

| 제외 대상 | 이유 |
|-----------|------|
| `*_cover.docx` | Cover Sheet (01에서 처리) |
| `RP-XXXXXX.docx` | CR Pack 순수 커버 문서 (Spec §7.2) |

> [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)의 Phase-4·Phase-8 표지 구분을 따른다.

> 읽을 수 없는 문서의 오류 기록·`unconverted_doc` 보존은 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)을 따른다.

> 주의: 같은 CR 이 두 팩 디렉토리에 놓이면 `deduplicate_by_tdoc` 는 오류 없는 기록, TSG 회의 판정 순위가 앞서는 팩의 기록, 경로 순서의 첫 기록 차례로 고른다(`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). 판정은 TSG RAN 회의 보고서 zip 의 TDoc 목록(`TDoc_List_Meeting_RAN#NN_*.xlsx`) CR 시트에서 (팩 · WG 문서) 쌍마다 읽는다. RAN#89-e 는 RP-201924 · RP-201931 을 RP-201963 · RP-201989 로, RAN#101 은 RP-232569 를 RP-232667 로 다시 냈고, CR 시트는 앞 팩의 CR 을 `reissued`, 뒤 팩의 CR 을 `approved` 로 둔다(예: `R2-2007076` 은 RP-201931 에 `reissued`, RP-201989 에 `approved`). 경로 순서로 고르면 다시 내기 전의 팩이 선택된다. 같은 회의에서 번호가 큰 팩이 항상 선택되는 것도 아니다. RAN#102 의 `R2-2312108` 은 RP-233881 에 `approved` 이고 RP-233940 행에는 없으며, `R2-2313735` 는 RP-233887 에 `not pursued`, RP-233940 에 `approved` 다. RAN#111 · RAN#112 보고서 zip 에는 TDoc 목록이 없어 그 회의의 팩은 판정을 모르는 쌍이 되고 경로 순서로 고른다.

> 주의: 파일 이름에서 Tdoc 을 읽을 때 `Rev of` · `revised` · `replaces` · `based on` · `was` 바로 뒤의 번호는 옛 판 번호라 건너뛴다(`_FILENAME_EARLIER`). RAN2 파일 이름에는 옛 판 번호가 자기 번호 뒤에만 온다(`38331_CR0963r2_(Rel-15)_R2-1902784-rev-of-R2-1902581.docx`). 그래서 이 규칙으로 바뀌는 RAN2 기록은 없다.

> 주의: 팩 안 CR 폴더(`RP-NNNNNN/R2-NNNNNNN/`)에 든 다른 번호의 문서는 그 폴더 번호의 CR 이 따로 기록되었으면 CR 이 아니라 첨부로 보고 뺀다(`scripts/tsg/RAN/formal/common/cr_attachments.py`, 뺀 경로는 메타데이터 `cr_folder_attachments`). RAN2 에는 해당 문서가 없다.

> 주의: 같은 Tdoc 번호의 기록 가운데 CR 서식을 가진 것이 하나도 없는 문서는 팩 디렉토리에 놓였어도 CR 이 아니므로 CR 기록에서 뺀다(`cr_attachments.split_no_form`, 뺀 경로와 그 Tdoc 번호는 메타데이터 `no_cr_form`). 남기면 `CR Form Table not found` 오류만 가진 기록이 CR 확장과 팩 소속(`hasCR`)을 얻고, 적재기가 Phase-1 의 그 Tdoc 에 :CR 레이블을 붙인다. 위 첨부 규칙은 폴더 번호와 다른 번호의 문서만 가리므로 이런 문서를 잡지 못한다. RAN2 에는 이런 문서가 없다(`no_cr_form` 0개). Phase-8 은 같은 메타데이터의 경로로 이런 문서를 청크에서 뺀다.

> 주의: CR 의 주인 WG 는 놓인 슬롯이 아니라 파일 이름의 첫 WG 번호로 정한다(`scripts/tsg/RAN/formal/common/cr_other_wg.py` 의 `collect`). RAN3 팩 `RP-190561` · `RP-191427` 에 놓인 36.300 CR1229(`R2-1902764`) · CR1239r1(`R2-1908521`)는 여기서 RAN2 CR 로 읽고(팩 번호 · Release 는 놓인 RAN3 슬롯 기준, 둘 다 Rel-15), RAN3 파서는 메타데이터 `other_wg_cr` 에 남기고 뺀다. 슬롯만 보고 읽으면 어느 WG 도 두 CR 을 읽지 않는다. 36.300 은 RAN2 Phase-3 절 색인에 없으므로 두 CR 의 `MODIFIES_SECTION` 은 다른 36 계열 CR 처럼 없다.

> 주의: CR 의 Spec · CR 번호 · Release 는 TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 적은 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 파일 이름 · 서식 머리 · 서식 `Release:` 칸은 어느 하나도 늘 옳지 않아서다. CR 번호와 Release 는 시트를 따르고, Spec 은 파일 이름과 서식 머리가 같은 Spec 을 적으면 시트가 달라도 문서 값을 둔다. 고친 값은 메타데이터 `registry_identity_corrections` 에 [읽은 값, 시트 값]으로, 시트와 달라도 둔 Spec 은 `registry_identity_kept_spec` 에, 시트에 쌍이 없어 문서 값을 그대로 둔 CR 의 수는 `registry_identity_unlisted` 에 남는다. RAN2 에서 고친 CR 은 9개다. 비어 있던 CR 번호를 채운 것 3개(`R2-1817183` → 0333, `R2-1817186` → 0342, `R2-1908377` → 1118), 읽은 CR 번호를 바꾼 것 4개(`R2-1812987` 1612 → 1621, `R2-2102108` 2499 → 2449, `R2-2402015` 0828 → 0829, `R2-2501602` 5275 → 5282), Spec 을 바꾼 것 2개(`R2-2313679` 38.240 → 38.340, `R2-2509461` 38.311 → 38.300)다. 두 Spec 은 파일 이름과 서식 머리가 서로 다른 Spec 을 적어 시트 값을 따랐다. `registry_identity_kept_spec` 은 비어 있고, 시트에 쌍이 없는 CR 은 291개다.

### 결과

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 8,874개 |
| Unique CR | 5,939개 |
| 중복 제거 | 2,816개 |
| tdocNumber 추출 실패 | 119개 (모두 TSG 직접 제출 CR 서식 문서로 `tsg_direct_cr` 에 남는다. 그 가운데 2개는 `revision_of` 를 가진다. 열기 오류 0) |
| CR 서식이 없어 뺀 문서 | 0개 (`no_cr_form`) |
| CR 시트로 Spec · CR 번호 · Release 를 고친 CR | 9 (시트와 달라도 둔 Spec 0, 시트에 쌍이 없는 CR 291) |

### 필드별 커버리지

| 필드 | 커버리지 |
|------|---------|
| reasonForChange | 5,939/5,939 (100.0%) |
| summaryOfChange | 5,938/5,939 (99.98%) |
| consequencesIfNotApproved | 5,928/5,939 (99.8%) |
| clausesAffected | 5,922/5,939 (99.7%) |
| Cross-Spec 관계 | 1,199/5,939 (20.2%) |

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cr_documents.json`

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/01_parse_cover_sheets.py` | Cover Sheet 파싱 | 1번째 |
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/02_parse_cr_documents.py` | CR 문서 파싱 | 2번째 |

## 실행 방법

```bash
# 1. Cover Sheet 파싱
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. CR 문서 파싱
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/02_parse_cr_documents.py
```

## 파일 위치

```
data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/Rel-*/  # 입력: 원본 .docx 및 .doc→.docx 변환본
ontology/output/tsg/RAN/formal/parsed_cr/RAN2/                # 중간 결과
├── cover_sheets.json
└── cr_documents.json
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-01 | Cover Sheet 파싱 완료 (590 → 563 CRPack) |
| 2026-04-01 | CR 문서 파싱 완료 (5,736 → 5,668 unique CR) |
| 2026-04-01 | cover 오탐 버그 수정: `'cover' in name` → `endswith('_cover.docx')` (+25건) |
| 2026-09-23 | 실측 재집계: 최종 CRPack 550→561 (소속 CR 0개인 팩 후보 2개만 제외), 중복 제거 68→73, tdocNumber 추출 실패 29→37 (`cr_documents.json` metadata) |
| 2026-10-16 | 재파싱 실측 반영: 표지 803 → CRPack 후보 601 · 적재 598, CR 문서 8,872 → unique 5,937, tdocNumber 추출 실패 119 (모두 `tsg_direct_cr`) |
| 2026-10-16 | CR 팩 고르기를 TSG 회의 TDoc 목록 판정 순위로 바꾸고 표지에만 실린 `not listed` CR 을 팩에서 뺌: 소속 팩이 바뀐 CR 42 (RP-201924 · RP-201931 · RP-232569 → RP-201963 · RP-201989 · RP-232667 이 40, RAN#102 두 CR), 표지에만 실린 CR 1 제외. CRPack 598 → 600 (RP-232569 빠지고 RP-201963 · RP-201989 · RP-232667 생김), CR 5,937 · 인스턴스 10,372 → 10,374 |
| 2026-10-16 | CR 의 Spec · CR 번호 · Release 를 TSG 회의 CR 시트로 맞추는 단계(`correct_identity`)를 넣고 다시 실행: 고친 CR 9 (CR 번호 7, Spec 2), 시트와 달라도 문서 Spec 을 둔 CR 0, 시트에 쌍이 없는 CR 291. 재실행 전 산출과 견준 CR 집합 · 팩 소속 · 원본 경로 · CRPack 집합과 소속의 차이는 0 이다 |
| 2026-10-17 | CR 의 주인 WG 를 파일 이름의 WG 번호로 정하는 규칙(`cr_other_wg`)과 다른 WG 슬롯 팩의 표지 읽기(`foreign_packs`)를 넣고 다시 실행: 표지 803→805, 팩 후보 601→603, 표지 CR 행 5,990→5,992, CR 문서 입력 8,872→8,874, unique CR 5,937→5,939 (RAN3 팩의 `R2-1902764` · `R2-1908521`), 최종 CRPack 600→602 (`RP-190561` RAN#83 · `RP-191427` RAN#84). 재실행 전 산출과 견준 차이는 이 두 CR 과 두 팩이 더해진 것뿐이다 |
| 2026-10-17 | 같은 Tdoc 의 어느 기록도 CR 서식을 갖지 않은 문서를 CR 기록에서 빼는 규칙(`split_no_form`)을 넣고 다시 실행: 뺀 문서 0개, CR 기록 본문은 그대로이고 메타데이터에 빈 `no_cr_form` 만 더해졌다 |
