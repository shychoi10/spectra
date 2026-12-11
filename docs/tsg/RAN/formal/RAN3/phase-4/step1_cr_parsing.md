# Step-1: CR Parsing

## 개요

CR 문서(4,618개)와 Cover Sheet(603개)에서 변경 근거, 요약, 미승인 영향, Cross-Spec 관계, CR Pack 구조를 추출한다.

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
Cover Sheet (603개)              CR 문서 (4,618개)
        │                               │
        ▼                               ▼
┌──────────────────────┐  ┌──────────────────────────────┐
│ 01_parse_cover       │  │ 02_parse_cr_documents        │
│ - 표 구조 파싱       │  │ - reasonForChange 추출       │
│ - CRPack ID 추출     │  │ - summaryOfChange 추출       │
│ - TSG Meeting        │  │ - consequences 추출          │
│ - CR 목록 추출       │  │ - clausesAffected 추출       │
│                      │  │ - Cross-Spec 관계 추출       │
│ 475 CRPack 후보      │  │ - tdocNumber 매칭            │
│                      │  │ 3,038 unique CRs             │
└──────────────────────┘  └──────────────────────────────┘
        │                               │
        └───────────┬───────────────────┘
                    ▼
         cover_sheets.json + cr_documents.json
```

## Stage 1-1: Cover Sheet 파싱

### 파싱 전략

Cover Sheet의 Word 표(Table) 구조에서 CR Pack 메타데이터를 추출:
- **CR Pack ID**: Cover Sheet 가 든 디렉토리 이름(`RP-XXXXXX`)
- **TSG Meeting**: 첫 5 paragraph에서 `RAN#NNN` 패턴
- **CR 목록**: 표의 각 행에서 TD# 컬럼의 `R3-\d{6}` 패턴
- **No-Cover 처리**: Cover Sheet 없는 Pack은 디렉토리 내 파일명에서 R3 번호 수집

### 입력

- .docx Cover Sheet: 603개, 팩 464개 분 (`data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`)
- 전부 .docx (RAN2와 달리 .doc→.docx 변환 불필요)

### RAN3 고유

- 전체 603개가 .docx — DOC→DOCX 변환 없이 `derived`의 추출본만으로 처리
- 최종 CRPack 463: 팩 후보 475(Cover 464 + 커버 없는 디렉토리 팩 11) 가운데 소속 CR 이 0 개인 12개(커버 없는 팩 11 · 커버 팩 RP-233836)는 만들지 않는다(`hasCR` 1..*, Spec §6)

### 결과

| 항목 | 값 |
|------|-----|
| Cover Sheet 입력 | 603개 (릴리스 디렉토리마다 한 번씩 센 파일 수) |
| Unique CRPack 후보 | 475 (최종 Neo4j: 463) |
| CR 엔트리 | 3,155개 (Rel-15 1,077 · Rel-16 847 · Rel-17 543 · Rel-18 451 · Rel-19 237) |
| TSG Meeting 추출 | 464/475 (커버 없는 디렉토리 팩 11). 최종 CRPack 463개는 모두 tsgMeeting 을 가진다 (`tsgMeeting` 0..1) |

> 주의: 팩 후보가 CRPack 이 되는지는 CR 이 어느 팩에 놓이느냐로 정해진다. 같은 CR 이 두 팩 디렉토리에 있으면 TSG 회의 판정이 앞서는 팩에 두고(아래 Stage 1-2 의 주의), 소속 CR 이 남지 않은 후보는 만들지 않는다. 커버 없는 디렉토리 팩 11개(Rel-15 RP-201564 · RP-201565 · RP-201566 · RP-201567, Rel-16 RP-201536 · RP-201549 · RP-201551 · RP-201554 · RP-201556 · RP-201557 · RP-201558)는 RAN#89-e TDoc 시트가 팩 판정을 `revised` 로 두고, CR 시트는 그 CR 들을 이 팩에 `reissued` 로 두고 같은 회의의 새 팩(RP-201945 ~ RP-201951 · RP-201953 ~ RP-201956)에 다시 싣는다. 새 팩의 판정은 대부분 `approved` 이고(예: RP-201564 의 CR 다섯은 RP-201953 에 `approved`), RP-201945 의 두 CR 은 `revised`, RP-201949 의 한 CR 은 `withdrawn` 이다. RAN#102 의 커버 팩 RP-233836 은 팩 판정이 `reissued` 이고, 디렉토리의 CR `R3-238147` · `R3-238071` 은 RP-234067 에 `approved` 이며, 표지에 적힌 `R3-238151` 은 CR 시트에서 RP-233835 행에만 있다. 그래서 이 12개는 소속 CR 이 0 개다.

> 주의: CR 문서가 없어 표지에만 적힌 CR 은 TSG 회의 판정이 앞서는 팩에 두고, 가장 앞선 판정이 `not listed` 나 `not a pack` 이면 어느 팩에도 두지 않는다(`03_generate_cr_jsonld.py` 의 `generate_crpacks`). RAN3 에서는 표지에 적힌 CR 3,038개가 모두 CR 문서 기록을 가져 이 규칙으로 빼는 CR 이 없다.

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json`

---

## Stage 1-2: CR 문서 파싱

### 파싱 전략

CR 문서의 CR Form Table 구조에서 메타데이터를 추출:
- **tdocNumber**: 파일명에서 `R3-\d{6}` 추출 (실패 시 문서 내부 검색)
- **CR Form Table 판별**: 서식 본문 이름 칸(Reason for change · Summary of change · Consequences if not approved · Clauses affected)이 둘 이상인 표(`cr_form.is_form_table`). 행 수 하한 10행은 서식 본문 한 벌에 건다 — 빈 문단으로 끊어 표 여럿으로 둔 서식은 이어진 표(`cr_form.form_block`) 가운데 이름 칸을 가진 표의 행을 더한다
- **필드 추출**: reasonForChange, summaryOfChange, consequencesIfNotApproved, clausesAffected
- **Cross-Spec**: "Other specs affected" 셀에서 Core/Test/O&M 유형 분류. spec 번호는 부분 번호까지 읽고 코퍼스에 실재하는 번호(Phase-0 TS·TR `source/` 슬롯 이름)에 맞춘다(`cr_form.text_specs`). 적힌 그대로가 실재하면 그대로 두고, 아니면 꼬리의 앞자리 0 을 뗀 꼴이 실재할 때만 그 꼴을 쓴다 — 원문 오기 `38.101-01` → `38.101-1`, 실재 번호 `38.817-01` · `38.718-01-01` 은 그대로, `38.213-38.214` 는 두 번호

### CR 양식 표 선택

서식 표는 필드 라벨 셀이 둘 이상인 표다. 필드 라벨 셀 텍스트는 NFKC 정규화 뒤 앞부분 일치로 읽고(전각 문자로 쓴 서식 1 건 · `Summaryc of change` 1 건이 이것으로 읽힌다) 추적 변경으로 지워진 필드 라벨 셀은 양식의 필드 위치로 읽는다(`scripts/tsg/RAN/formal/common/cr_form.py`). 서식 하나를 빈 문단으로 끊어 표 둘로 둔 문서도 한 서식으로 읽는다(`cr_form.form_block` — 서식 표와, 글 있는 문단 없이 앞뒤로 이어진 표).

10행 하한은 이 묶음 가운데 서식 본문 필드 라벨 셀을 가진 표의 행만 더한다(`find_cr_form_table`). metadata 칸(Title · Source · Release · Date 등)만 든 표의 행은 세지 않으므로, 앞 표가 metadata 뿐이고 필드 라벨 셀 표의 행 합이 10 미만인 분할(14행 서식의 5+9, Date 칸이 있는 서식의 6+8)은 `CR Form Table not found` 이며 지원 범위 밖이다.

**WG별 입력 확인:** 이 WG 입력 4,618 문서는 모두 열렸고 이 모양은 0 건이다. metadata 칸을 읽는 `cr_form.form_fields` 자체에는 행 하한이 없지만 Phase-4 는 서식 표를 찾은 뒤에만 부르므로 이 모양에서는 그 값도 얻지 못한다.

**단계별 적용 차이:** RAN5 Phase-8 청크 파서(`01_parse_cr_chunks.py` 의 `_form_table`)는 행 하한 없이 서식 필드 라벨 셀을 가진 첫 표를 골라 본문 네 칸과 `form_fields` 의 제목 · 분류를 읽으므로 이 모양에서도 값을 얻는다. 받는 모양과 거부하는 모양은 `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` 가 다섯 WG 파서에 고정한다.

### 빈 필드 값의 위치 기반 보완

필드 라벨로 읽은 값(`cr_form.labelled_value`)이 비면 양식의 필드 위치로 다시 읽는다(`scripts/tsg/RAN/formal/common/cr_form_slot.py` 의 `form_value`). 필드 라벨 행과 서식 틀에서 다음 칸의 필드 라벨 행 사이가 해당 필드의 값 범위이고, 그 범위에 텍스트가 있는 행이 꼭 하나이며 도움말 행이 아닐 때만 값으로 읽는다.

**적용 예:** 마지막 필드 `Clauses affected` 의 필드 라벨을 지운 서식, 필드 라벨 문자가 망가진 서식(`lauses affected:` · `Summfary of change:`), 필드 라벨 행을 비우고 값을 바로 아래 행에 적은 서식이 이것으로 읽힌다. 필드 라벨 행이 있어도 서식 틀에서 바로 다음 칸의 필드 라벨 행이 없으면 값 범위를 정하지 않는다. 다음 칸의 값이 그 범위에 포함될 수 있어서다(R4-2108478 은 `Clauses affected` 필드 라벨을 지우고 값을 `Consequences if not approved` 행 아래에 둔다). 필드 라벨로 읽은 값은 바꾸지 않으므로 이 읽기는 빈 칸만 채운다.

**WG별 보완 결과:** 이 WG 에서 이것으로 채워지는 칸은 없다(본문 네 칸 가운데 빈 칸이 있는 CR 77건을 파서의 여는 함수로 다시 읽어 셌다).

> 주의: LibreOffice 로 바꾼 CR 은 표지 Title · Work item code 칸의 `DOCPROPERTY` 필드 결과를 문서 속성 값으로 다시 계산해 써서, 원본 Word 가 비워 둔 결과 자리에 서식 틀의 낡은 값이 붙는다. 그래서 같은 이름의 원본 `.doc` 이 있는 변환본은 제목을 원본 Title 칸 글로 바로잡고(`scripts/tsg/RAN/formal/common/cr_word_title.py` 의 `form_title`), 작업 항목은 원본 칸에 결과가 빈 필드나 겹친 필드가 있을 때만 원본 글로 바로잡는다(`form_work_item`). 필드가 겹친 칸은 바깥 필드 결과가 안쪽 필드 끝 뒤에 이어지는 글자를 변환본이 빠뜨리기 때문이다(RAN5 `R5-205899` 의 `TEI14_Test, LTE_V2X-UEConTest` 가 `…UEConTes` 로 남는다). 작업 항목에 이 조건을 거는 것은 `.doc` 본문 이야기가 변경 추적으로 지운 글도 담고 있어서다(RAN4 `R4-2108257` 원본 글 `NR_HST-coreCore`). 이 WG 에서 바뀐 값은 제목 0건 · 작업 항목 0건이다.

### 입력

- .docx CR 문서: 4,618개 (`data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`, 같은 CR 이 여러 릴리스 디렉토리에 있다. 슬롯의 4,620개 가운데 파일 이름이 RAN2 번호인 2개는 RAN2 가 읽는다)
- 전부 .docx (변환 불필요)

### 제외 규칙

| 제외 대상 | 이유 |
|-----------|------|
| `*_cover.docx` | Cover Sheet (01에서 처리) |

`RP-XXXXXX.docx` 같은 RP 번호 이름의 문서는 빼지 않고 모은다. 이 가운데 WG 번호(`R3-NNNNNN`)를 얻지 못한 문서는 CR 기록에서 빠지고, CR 서식을 가진 TSG 직접 제출 문서는 산출 메타데이터 `tsg_direct_cr` 에 남는다. 설계 Spec 의 순수 커버 문서 제외 규칙(`RP-XXXXXX.docx` 제외)은 파일 이름으로 집행하지 않는다.

> [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)의 Phase-4·Phase-8 표지 구분을 따른다.

> 읽을 수 없는 문서의 오류 기록·`unconverted_doc` 보존은 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)을 따른다.

> 주의: 같은 CR 이 두 팩 디렉토리에 놓이면 `deduplicate_by_tdoc` 는 오류 없는 기록, TSG 회의 판정 순위가 앞서는 팩의 기록, 경로 순서의 첫 기록 차례로 고른다(`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). 판정은 TSG RAN 회의 보고서 zip 의 TDoc 목록(`TDoc_List_Meeting_RAN#NN_*.xlsx`) CR 시트에서 (팩 · WG 문서) 쌍마다 읽는다. RAN3 에서 두 팩 이상에 놓인 CR 은 118개이고, 판정 순위로 고른 팩과 경로 순서로 고른 팩이 모두 같다. 순위가 같아 경로 순서로 고르는 CR 은 `R3-205808` · `R3-205809` 둘이다. RAN#89-e CR 시트가 두 CR 을 RP-201536 에 `reissued`, RP-201945 에 `revised` 로 두어 둘 다 순위 2 이고, 경로 순서로 RP-201945 에 놓인다. RAN#111 · RAN#112 보고서 zip 에는 TDoc 목록이 없어 그 회의의 팩은 판정을 모르는 쌍이 되고 경로 순서로 고른다.

> 주의: 파일 이름에서 Tdoc 을 읽을 때 `Rev of` · `revised` · `replaces` · `based on` · `was` 바로 뒤의 번호는 옛 판 번호라 건너뛴다(`_FILENAME_EARLIER`). RAN3 의 TSG 직접 제출 문서는 `RP-191430 was R3-193262.docx` · `RP-222560 was R3-225107 was R3-224873_ul_GapFR2.docx` 처럼 자기 RP 번호 뒤에 옛 WG 번호를 적는다. 이 번호를 문서 번호로 읽으면 TSG 가 고친 판이 옛 WG CR 의 기록이 된다. 이런 문서 9개는 CR 기록이 되지 않고 `tsg_direct_cr` 에 `revision_of` 로 옛 번호를 남긴다. `RP-222603 was RP-222539.docx` 처럼 옛 판도 RP 번호인 문서는 `revision_of` 가 비어 있다.

> 주의: 팩 안 CR 폴더(`RP-NNNNNN/R3-NNNNNN/`)에 든 다른 번호의 문서는 그 폴더 번호의 CR 이 따로 기록되었으면 CR 이 아니라 첨부로 보고 뺀다(`scripts/tsg/RAN/formal/common/cr_attachments.py`, 뺀 경로는 메타데이터 `cr_folder_attachments`). RAN3 에는 해당 문서가 없다.

> 주의: CR 의 Spec · CR 번호 · Release 는 TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 적은 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 파일 이름 · 서식 머리 · 서식 `Release:` 칸은 어느 하나도 늘 옳지 않아서다. CR 번호와 Release 는 시트를 따르고, Spec 은 파일 이름과 서식 머리가 같은 Spec 을 적으면 시트가 달라도 문서 값을 둔다. 고친 값은 메타데이터 `registry_identity_corrections` 에 [읽은 값, 시트 값]으로, 시트와 달라도 둔 Spec 은 `registry_identity_kept_spec` 에, 시트에 쌍이 없어 문서 값을 그대로 둔 CR 의 수는 `registry_identity_unlisted` 에 남는다. RAN3 에서 고친 CR 은 둘이다(`R3-224047` CR 번호 0869 → 0862, `R3-230977` Spec 38.473 → 36.423).

> 주의: `R3-205801`(RP-201556 · RP-201949)은 파일 이름 `38.473_CR0396r2…` · 서식 머리 · 제목이 모두 38.473 이고 본문도 F1AP 를 고치는데, CR 시트와 팩 표지는 38.423 CR0396 으로 적는다. 같은 회의의 `R3-205799` 가 38.423 CR0395 라 시트가 Spec 을 잘못 적은 것으로 보고 38.473 을 둔다. RAN#89e 는 RP-201556 사본을 `reissued`, RP-201949 사본을 `withdrawn` 으로 두었고, 38.423 변경 이력의 RP-201949 행에는 CR0395 가 있고 CR0396 은 없으며, 38.473 변경 이력에도 CR0396 이 없다. Phase-1 의 `MODIFIES`(CR → Spec)는 WG TDoc 목록을 옮긴 기록이라 38.423 그대로이고, Phase-4 의 `MODIFIES_SECTION` 은 38.473 의 절을 가리킨다. RAN1 부터 RAN3 까지 두 관계의 Spec 이 갈리는 CR 은 이 하나다.

> 주의: 같은 Tdoc 번호의 기록 가운데 CR 서식을 가진 것이 하나도 없는 문서는 팩 디렉토리에 놓였어도 CR 이 아니므로 CR 기록에서 뺀다(`cr_attachments.split_no_form`, 뺀 경로와 그 Tdoc 번호는 메타데이터 `no_cr_form`). 남기면 `CR Form Table not found` 오류만 가진 기록이 CR 확장과 팩 소속(`hasCR`)을 얻고, 적재기가 Phase-1 의 그 Tdoc 에 :CR 레이블을 붙인다. 위 첨부 규칙은 폴더 번호와 다른 번호의 문서만 가리므로 이런 문서를 잡지 못한다. RAN3 에는 이런 문서가 없다(`no_cr_form` 0개). Phase-8 은 같은 메타데이터의 경로로 이런 문서를 청크에서 뺀다.

> 주의: CR 의 주인 WG 는 놓인 슬롯이 아니라 파일 이름의 첫 WG 번호로 정한다(`scripts/tsg/RAN/formal/common/cr_other_wg.py` 의 `collect`). RAN3 팩 `RP-190561` · `RP-191427` 은 RAN2 CR 인 36.300 CR1229(`R2-1902764`) · CR1239r1(`R2-1908521`)을 RAN3 CR 과 함께 싣는다. 이 둘은 RAN3 CR 목록에서 빠져 메타데이터 `other_wg_cr` 에 경로와 주인 WG 가 남고, RAN2 파서가 RAN2 CR 로 읽는다(팩 번호 · Release 는 놓인 RAN3 슬롯 기준). 슬롯만 보고 읽으면 RAN3 는 R3 번호가 없는 두 파일을 `tdocNumber` 추출 실패로 세고 RAN2 는 두 CR 을 잃는다. 두 팩은 RAN3 CR 이 남아 RAN3 CRPack 으로도 그대로 유지된다.

### 결과

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 4,618개 (RAN2 번호 파일 2개는 `other_wg_cr` 로 빼서 RAN2 가 읽음) |
| Unique CR | 3,038개 |
| 중복 제거 | 1,516개 |
| tdocNumber 추출 실패 | 64개 (모두 TSG 직접 제출 CR: `tsg_direct_cr`, 그중 29개는 `revision_of` 를 가진다) |
| 팩 안 CR 폴더의 첨부 | 0개 (`cr_folder_attachments`) |
| CR 서식이 없어 뺀 문서 | 0개 (`no_cr_form`) |
| CR 시트로 Spec · CR 번호 · Release 를 고친 CR | 2 (시트와 달라도 둔 Spec 1, 시트에 쌍이 없는 CR 99) |

### 필드별 커버리지

| 필드 | 커버리지 |
|------|---------|
| reasonForChange | 3,038/3,038 (100.0%) |
| summaryOfChange | 3,037/3,038 (100.0%) |
| consequencesIfNotApproved | 3,028/3,038 (99.7%) |
| clausesAffected | 2,971/3,038 (97.8%) |
| Cross-Spec 관계 | 839/3,038 (27.6%) |

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cr_documents.json`

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/01_parse_cover_sheets.py` | Cover Sheet 파싱 | 1번째 |
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/02_parse_cr_documents.py` | CR 문서 파싱 | 2번째 |

## 실행 방법

```bash
# 1. Cover Sheet 파싱
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. CR 문서 파싱
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/02_parse_cr_documents.py
```

## 파일 위치

```
data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/Rel-*/  # 입력: 원본 .docx CR + Cover Sheet
ontology/
├── output/tsg/RAN/formal/
│   └── parsed_cr/RAN3/                        # 중간 결과
│       ├── cover_sheets.json
│       └── cr_documents.json
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | Cover Sheet 파싱 완료 (442 → 405 CRPack, 빈 Pack 6개 삭제) |
| 2026-04-06 | CR 문서 파싱 완료 (2,992 → 2,966 unique CR, 중복 26 제거, 실패 9) |
| 2026-06-12 | release 위계 일반화 fix 재파싱: 2,992 → 2,959 unique (중복 33 제거). Section 확장 3,723(release-키) |
| 2026-09-23 | 실측 재집계: 최종 CRPack 405→438 (팩 후보 447 중 소속 CR 0개인 9개 제외), TSG Meeting 405/405→428/442 (최종 팩 중 10개는 tsgMeeting 없음), 중복 제거 26→33, tdocNumber 추출 실패 9→18 (`cr_documents.json` metadata) |
| 2026-10-16 | 코퍼스 재파싱 후 실측 재집계: Cover Sheet 557→603, CR 문서 4,291→4,620, unique CR 2,956→3,039, 중복 제거 1,301→1,534, tdocNumber 추출 실패 34→47, 팩 후보 442→494, 최종 CRPack 433→465, tsgMeeting 없는 팩 5→13 |
| 2026-10-16 | TSG 회의 판정으로 팩 고르기(`tsg_cr_decision`) · 표지에만 적힌 CR 처리 · 옛 판 번호 건너뛰기 · CR 폴더 첨부 가리기를 넣고 다시 실행한 산출로 수치를 맞춤: unique CR 3,039→3,038, 중복 제거 1,534→1,516, tdocNumber 추출 실패 47→66 (`tsg_direct_cr` 45→64), 팩 후보 494→475 (커버 없는 디렉토리 팩 30→11), 최종 CRPack 465→463, tsgMeeting 없는 팩 13→0. 재실행 전 산출이 이미 이 수치였고, 재실행 전 산출과 견준 CR 기록 · 팩 소속 · CRPack 집합의 차이는 0 이다. 앞 행의 값을 낸 산출은 남아 있지 않아 항목별 원인은 다시 재지 못했다 |
| 2026-10-16 | CR 의 Spec · CR 번호 · Release 를 TSG 회의 CR 시트로 맞추는 단계(`correct_identity`)를 넣고 다시 실행: 고친 CR 2 (`R3-224047` CR 번호, `R3-230977` Spec), 시트와 달라도 문서 Spec 을 둔 CR 1 (`R3-205801`). 재실행 전 산출과 견준 CR 집합 · 팩 소속 · 원본 경로 · CRPack 집합과 소속의 차이는 0 이다 |
| 2026-10-17 | CR 의 주인 WG 를 파일 이름의 WG 번호로 정하는 규칙(`cr_other_wg`)을 넣고 다시 실행: CR 문서 입력 4,620→4,618 (RAN2 번호 2개 `other_wg_cr`), tdocNumber 추출 실패 66→64. 재실행 전 산출과 견준 CR 기록 집합 3,038 · CRPack 463 의 차이는 0 이다 |
| 2026-10-17 | 같은 Tdoc 의 어느 기록도 CR 서식을 갖지 않은 문서를 CR 기록에서 빼는 규칙(`split_no_form`)을 넣고 다시 실행: 뺀 문서 0개, CR 기록 본문은 그대로이고 메타데이터에 빈 `no_cr_form` 만 더해졌다 |
