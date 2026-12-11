# RAN4 Phase-4 Step-1: CR Parsing

## 개요

RAN4 CR 문서와 Cover Sheet를 파싱하여 변경 근거, Cross-Spec 영향 관계, CR Pack 구조를 추출한다.

### 결과 파일의 저장과 복구

파싱 후 [Step-2](step2_neo4j_loading.md)에서 실행하는 `03_generate_cr_jsonld.py`는 `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, `spec_dynamic.jsonld`를 모두 생성·직렬화한 뒤 차례로 교체한다. 저장 중 예외나 `KeyboardInterrupt`가 발생하면 교체한 파일을 되돌려 이전 네 파일을 복구한다. 이 단계의 파싱 JSON과 이후 Neo4j 적재는 각각 별도 단계다.

프로세스를 강제로 종료했거나 전원 장애가 발생했다면 네 파일과 구축 상태를 확인한 뒤 다시 실행한다.

아래 입력·필드·처리 수치는 저장된 파싱 실행의 기록이다. 각 PC의 입력 범위는 해당 실행 결과로 확인한다.

## Step 1-1: Cover Sheet 파싱

### 입력

| 소스 | 수량 | 경로 |
|------|------|------|
| 원본·변환 .docx Cover | 2,239 | `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/Rel-*/TSG/RP-*/*_cover.docx` |
| **합계** | **2,239** (릴리스 디렉토리마다 한 번씩 센 파일 수, 서로 다른 팩 1,328) | |

> 주의: 팩 디렉토리 안에 폴더 하나만 있고 그 밖에 아무것도 없으면 `cover_dir()` 이 그 폴더로 내려가 Cover 를 찾는다(`__MACOSX` 와 `._*` 는 세지 않는다). RP-201501 의 Rel-15 · Rel-16 디렉토리가 이렇게 `RP-201501/RP-201501/RP-201501_cover.docx` 로 한 겹 더 싸여 있고, 내려가 읽어야 이 팩의 TSG 회의(RAN#89)와 CR 12개가 잡힌다. RAN1~5 의 `derived` 팩 디렉토리 가운데 이런 모양은 이 두 자리뿐이다.

> 주의: RP-182887 · RP-182899 · RP-190747 디렉토리의 표지(`RP-182887 Cover.docx` · `RP-182899 Cover.docx` · `… _Cover_draft.docx`)는 이름이 `_cover.docx` 로 끝나지 않아 팩 Cover 로 읽지 않는다. 세 표지는 TSG 에 바로 낸 CR(38.101-2) 하나의 서식이라 R4 번호가 붙은 CR 행이 없으므로, 팩 Cover 로 읽어도 소속 CR 이 0 이 되어 `hasCR` 1개 이상 규칙에 따라 팩이 생기지 않는다. 세 표지는 Step 1-2 의 CR 목록에 들어가 `tsg_direct_cr` 기록이 된다.

### 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/01_parse_cover_sheets.py`

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN4/cover_sheets.json` (7,529 KB)

### 결과

| 항목 | 수치 |
|------|------|
| Cover Sheet 입력 | 2,239 |
| Unique CRPack (RP 기준) | 1,331 |
| CR 엔트리 총계 | 13,946 |
| TSG Meeting 추출 성공 | 1,328/1,331 |
| Cover 없는 Pack | 3 |

| Release | Pack 수 | CR 엔트리 |
|---------|---------|----------|
| Rel-15 | 257 | 5,130 |
| Rel-16 | 369 | 3,817 |
| Rel-17 | 300 | 2,774 |
| Rel-18 | 253 | 1,522 |
| Rel-19 | 144 | 676 |
| Rel-20 | 8 | 27 |

### TD# 셀 정규화

Cover 표의 TD# 셀에는 회의명(`R4-2321075Chicago,US,November13-17,2023`)·수정 표기(`revof…`)·자릿수 오타가 붙어 오기도 한다. 파서는 셀이 `R4-\d{7}` 을 **포함**하는지만 보고 셀 전체를 번호로 저장했었고, 그 번호는 CR 파일의 tdocNumber 와 맞지 않아 뒤 단계에서 팩 소속이 끊겼다. 이제 패턴에 맞은 부분만 번호로 삼는다. 이 수정으로 번호가 바뀐 셀은 4개(RP-233340 · RP-233338 · RP-233361 · RP-233372)이고, 정규형이 아닌 번호는 0 이다.

### Cover 없는 Pack

RP-182836 · RP-182837 · RP-190679 는 Cover 없이 CR 파일 하나씩만 든 디렉토리라 TSG Meeting 을 뽑을 수 없다(1,328/1,331 의 나머지 3). 세 디렉토리는 TSG 회의에 RP 번호로 바로 올라온 CR 이라 그 안의 문서를 CR 기록으로 만들지 않는다(Step 1-2 의 주의). 파일 이름이 적은 R4 번호(R4-1816555 · R4-1815562 · R4-1902678)는 RP-182359 · RP-190403 의 WG CR 이고 그 CR 의 기록은 그 팩 쪽 파일에서 나온다. 세 팩은 소속 CR 0 이라 JSON-LD 에 만들지 않는다(Step-2 참조).

## Step 1-2: CR 문서 파싱

### 입력

| 소스 | 수량 |
|------|------|
| 원본·변환 .docx CR (`derived` 슬롯, 릴리스 디렉토리 사이 중복 포함) | 31,046 |
| **합계** | **31,046** |

> [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)의 Phase-4·Phase-8 표지 구분을 따른다. 지금 입력에서 이 차이가 닿는 표지는 RAN4 의 6개다(`RP-182887 Cover.docx` · `RP-182899 Cover.docx` · `RP-190747 CR 0018 for 38101-2-f40_Cover_draft.docx` · `R4-1816258 Combined CR to TR 38.810 - Cover page.docx` · RP-211889 의 Rel-15 · Rel-16 두 자리 `R4-2115878 BigCR Coversheet.docx`). 이 가운데 `RP-182887` · `RP-182899` · `RP-190747` 은 TSG 에 바로 낸 CR 로 표지만 서식을 가져, `metadata.tsg_direct_cr` 의 세 항목(38.101-2)이 표지에서 나온다. 표지를 빼면 이 세 기록이 사라진다.

> 읽을 수 없는 문서의 오류 기록·`unconverted_doc` 보존은 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)을 따른다.

### 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/02_parse_cr_documents.py`

- 프로세스 풀 8 workers(공용 `scripts/tsg/RAN/formal/common/pool_run.py` 의 `run_all`) + 배치 2,000건. 워커가 죽어 풀이 깨지면 끝나지 못한 항목만 워커 수를 반으로 줄여 다시 돌리고, 워커 1개로도 깨지거나 항목 함수가 예외를 던지면 멈춘다 — 부분 산출을 쓰지 않는다. 워커는 문서마다 순환 GC 를 돌린다(python-docx 문서의 순환 참조가 lxml 트리를 붙잡아 워커 메모리가 쌓이므로)
- Resume: 중단되면 다음 실행이 앞 배치 JSON(`cr_documents_batch_000` ~)을 모두 다시 읽고 미처리 배치부터 이어 간다. 앞 배치 JSON 이 하나라도 없으면 멈춘다
- Resume 상태 파일(`logs/tsg/RAN/formal/RAN4/phase-4/02_resume_state.json`)에는 `batch_idx` · `results_count` 와 함께 입력 지문(`input_fingerprint`)을 적는다. 지문은 배치 크기, 파서와 저장소 안에서 import 한 모듈의 원문, 입력 파일의 경로 · Release · 내용으로 만든다. 다음 실행의 지문이 다르면(새 회의로 입력이 늘었거나, 파일 내용 · 배치 크기 · 파서가 바뀌었으면) 이어 가지 않고 앞 배치 JSON 과 상태 파일을 지운 뒤 처음부터 돈다. 배치 순번이 가리키는 파일이 바뀌어 지운 문서가 남고 새 문서가 빠지는 것을 막기 위해서다

### 출력

`ontology/output/tsg/RAN/formal/parsed_cr/RAN4/cr_documents.json` (23.4 MiB)

### 결과

| 항목 | 수치 |
|------|------|
| CR 문서 입력 | 31,046 |
| Unique CR (tdocNumber 기준) | 13,952 |
| 중복 제거 | 16,882 |
| tdocNumber 추출 실패 | 208 (TSG 직접 제출 CR 199 — `tsg_direct_cr`, 그 밖의 문서 9) |
| TSG CR 디렉토리 문서 | 4 (`tsg_direct_cr` 에 `wg_tdoc` 과 함께) |
| CR 폴더 첨부로 뺀 문서 | 0 |
| CR 서식이 없어 뺀 문서 | 0 (`no_cr_form`) |
| CR 시트로 Spec · CR 번호 · Release 를 고친 CR | 53 (시트와 달라도 둔 Spec 0, 시트에 쌍이 없는 CR 819) |

### 필드 커버리지

| 필드 | 커버리지 |
|------|---------|
| reasonForChange | 13,945/13,952 (99.9%) |
| summaryOfChange | 13,926/13,952 (99.8%) |
| consequencesIfNotApproved | 13,920/13,952 (99.8%) |
| clausesAffected | 13,743/13,952 (98.5%) |
| Cross-Spec 관계 | 6,819/13,952 (48.9%) |

중복 제거 앞에 두 가지를 먼저 가린다. 팩 안 CR 폴더에 든 첨부 문서(`cr_attachments.split`)와 TSG CR 디렉토리에 든 문서(`tsg_cr_decision.split_tsg_cr`)다. 중복 제거 뒤에는 Spec · CR 번호 · Release 를 CR 시트 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 각각의 판단은 아래 주의에 있다.

> 주의: 같은 Tdoc 번호의 기록 가운데 CR 서식을 가진 것이 하나도 없는 문서는 팩 디렉토리에 놓였어도 CR 이 아니므로 CR 기록에서 뺀다(`cr_attachments.split_no_form`, 뺀 경로와 그 Tdoc 번호는 메타데이터 `no_cr_form`). 남기면 `CR Form Table not found` 오류만 가진 기록이 CR 확장과 팩 소속(`hasCR`)을 얻고, 적재기가 Phase-1 의 그 Tdoc 에 :CR 레이블을 붙인다. 앞 문단의 첨부 규칙은 폴더 번호와 다른 번호의 문서만 가리므로 이런 문서를 잡지 못한다. RAN4 에는 이런 문서가 없다(`no_cr_form` 0개). Phase-8 은 같은 메타데이터의 경로로 이런 문서를 청크에서 뺀다.

> 주의: 같은 CR 이 두 팩 디렉토리에 놓이면 TSG 회의 판정 순위가 앞서는 팩의 기록을 고른다(`deduplicate_by_tdoc` 의 정렬 열쇠는 오류 유무 · `tsg_cr_decision.rank` · 경로 순). 판정은 TSG RAN 회의 보고서 zip 의 TDoc 목록(`TDoc_List_Meeting_RAN#NN_*.xlsx`) CR 시트에서 (팩 · WG 문서) 쌍마다 읽는다. RAN4 에서 두 팩 이상에 놓인 CR 은 5개이고, 그 가운데 3개(R4-1816555 · R4-1815562 · R4-1902678)는 다른 쪽이 TSG CR 디렉토리라 중복 제거 앞에서 빠진다. 남는 둘 가운데 `R4-2002340` 은 RAN#87e 시트가 RP-200401 에 `reissued`, RP-200484 에 `approved` 로 두어 RP-200484 를 고르고, 경로 순서로 골랐다면 RP-200401 이 남았다. `R4-2321810` 은 RAN#102 시트가 RP-233366 에 `approved`, RP-233370 에 `withdrawn` 으로 두어 RP-233366 을 고른다. 순위가 같은 CR 은 없다.

> 주의: TSG 회의 CR 시트에 팩 행이 없고 TDoc 시트가 그 RP 번호를 `CR` 로 적은 디렉토리는 WG CR 팩이 아니라 TSG 에 RP 번호로 바로 올라온 CR 이다(`tsg_cr_decision.split_tsg_cr`). 그 안의 문서가 파일 이름이나 서식 머리에 R4 번호를 적어도 CR 기록으로 만들지 않고 `tsg_direct_cr` 에 `wg_tdoc` 으로 남긴다. RAN4 에서는 RP-182836 · RP-182837 · RP-190679 · RP-243079 넷이다. 앞의 셋은 파일 이름이 그 TSG CR 이 바탕으로 삼은 WG CR(RP-182359 의 R4-1816555 · R4-1815562, RP-190403 의 R4-1902678)의 번호를 적고, TDoc 시트 메모는 RP-190679 의 표지 Tdoc 번호가 틀렸다고 적는다. `RP-243079.docx` 는 RAN#106 에서 `approved` 된 38.101-1 CR2562 rev 2 이고 서식 머리에 `R4-2420 522` 를 적지만, 시트 메모는 이것을 틀린 번호라 하고 Phase-1 의 R4-2420522 는 38.307 의 draftCR 이다. WG 번호로 기록을 만들면 그 draftCR 이 38.101-1 CR 의 서식과 RP-243079 팩 소속을 얻는다.

> 주의: 파일 이름에 `Rev of R4-NNNNNNN` 처럼 앞선 문서 번호가 붙으면 그 번호를 Tdoc 으로 읽지 않는다(`02_parse_cr_documents.py` 의 `_FILENAME_EARLIER`, `extract_tdoc_from_filename`). RP-252400 의 `R4-2511845/Rev of R4-2509437 CR on fragmented carriers TR_v2_HW_EAB.docx` 는 폴더 번호 R4-2511845 의 CR(38.755 CR0002, Rel-19)이다. 이름의 첫 번호를 읽으면 R4-2509437 의 기록이 되어 R4-2511845 는 CR 파일 없이 Cover 행만 있는 소속이 된다.

> 주의: CR 의 Spec · CR 번호 · Release 는 TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 적은 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 파일 이름 · 서식 머리 · 서식 `Release:` 칸은 어느 하나도 늘 옳지 않아서다. CR 번호와 Release 는 시트를 따르고, Spec 은 파일 이름과 서식 머리가 같은 Spec 을 적으면 시트가 달라도 문서 값을 둔다. 고친 값은 메타데이터 `registry_identity_corrections` 에 [읽은 값, 시트 값]으로, 시트와 달라도 둔 Spec 은 `registry_identity_kept_spec` 에, 시트에 쌍이 없어 문서 값을 그대로 둔 CR 의 수는 `registry_identity_unlisted` 에 남는다. RAN4 의 CR 번호는 서식의 CR 칸에서 읽으므로(`cr_form.form_fields`) 그 칸이 빈 서식은 CR 번호가 비고, 시트가 채운 CR 이 22개다(예: R4-2115456 → 2203). 읽은 CR 번호를 바꾼 것은 18개다(예: R4-1915775 0389 → 0396). Release 를 바꾼 것은 11개다(Rel-18 → Rel-17 4 · Rel-17 → Rel-18 3 · Rel-18 → Rel-19 2 · Rel-18 → Rel-16 1 · Rel-15 → Rel-17 1). Spec 을 바꾼 것은 4개로, 파일 이름과 서식 머리가 같은 Spec 을 적지 않은 경우다. `R4-2002340` 은 38.113 → 38.133, `R4-2100533` 은 37.015 → 37.105, `R4-2204173` 은 38.101-1 → 38.101-3(CR 1004 → 0703A, 파일 이름 `38101-1_CR1004_(Rel-17)_R4-2204173_Big CR for 38.101-3…`), `R4-2214627` 은 36.133 → 38.133(CR 7174 → 2586)이다. `registry_identity_kept_spec` 은 비어 있다.

### CR 양식 표 선택

서식 표는 필드 라벨 셀이 둘 이상인 표다. 필드 라벨 셀 텍스트는 앞부분 일치로 읽고, 추적 변경으로 지워진 필드 라벨 셀은 양식의 필드 위치로 읽는다(`scripts/tsg/RAN/formal/common/cr_form.py` — `Summary of change` 필드 라벨 셀이 지워진 R4-1907863 · R4-2507604 · R4-2507605 가 이것으로 읽힌다). 서식 하나를 빈 문단으로 끊어 표 둘로 둔 문서도 한 서식으로 읽는다(`cr_form.form_block` — 서식 표와, 글 있는 문단 없이 앞뒤로 이어진 표).

10행 하한은 이 묶음 가운데 서식 본문 필드 라벨 셀을 가진 표의 행만 더한다(`find_cr_form_table`). metadata 칸(Title · Source · Release · Date 등)만 든 표의 행은 세지 않으므로, 앞 표가 metadata 뿐이고 필드 라벨 셀 표의 행 합이 10 미만인 분할(14행 서식의 5+9, Date 칸이 있는 서식의 6+8)은 `CR Form Table not found` 이며 지원 범위 밖이다.

**WG별 입력 확인:** 이 WG 입력 31,046 문서(주소 공간 상한을 올려 다시 연 220 포함)에서 이 모양은 0 건이다. metadata 칸을 읽는 `cr_form.form_fields` 자체에는 행 하한이 없지만 Phase-4 는 서식 표를 찾은 뒤에만 부르므로 이 모양에서는 그 값도 얻지 못한다.

**단계별 적용 차이:** RAN5 Phase-8 청크 파서(`01_parse_cr_chunks.py` 의 `_form_table`)는 행 하한 없이 서식 필드 라벨 셀을 가진 첫 표를 골라 본문 네 칸과 `form_fields` 의 제목 · 분류를 읽으므로 이 모양에서도 값을 얻는다. 받는 모양과 거부하는 모양은 `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` 가 다섯 WG 파서에 고정한다.

### 빈 필드 값의 위치 기반 보완

필드 라벨로 읽은 값(`cr_form.labelled_value`)이 비면 양식의 필드 위치로 다시 읽는다(`scripts/tsg/RAN/formal/common/cr_form_slot.py` 의 `form_value`). 필드 라벨 행과 서식 틀에서 다음 칸의 필드 라벨 행 사이가 해당 필드의 값 범위이고, 그 범위에 텍스트가 있는 행이 꼭 하나이며 도움말 행이 아닐 때만 값으로 읽는다.

**적용 예:** 마지막 필드 `Clauses affected` 의 필드 라벨을 지운 서식, 필드 라벨 문자가 망가진 서식(`lauses affected:` · `Summfary of change:`), 필드 라벨 행을 비우고 값을 바로 아래 행에 적은 서식이 이것으로 읽힌다. 필드 라벨 행이 있어도 서식 틀에서 바로 다음 칸의 필드 라벨 행이 없으면 값 범위를 정하지 않는다. 다음 칸의 값이 그 범위에 포함될 수 있어서다(R4-2108478 은 `Clauses affected` 필드 라벨을 지우고 값을 `Consequences if not approved` 행 아래에 둔다). 필드 라벨로 읽은 값은 바꾸지 않으므로 이 읽기는 빈 칸만 채운다.

**WG별 보완 결과:** 이 WG 에서 이것으로 채운 칸은 R4-2008868 의 `summaryOfChange`(값을 아래 행에 적음), R4-2012242 · R4-2012232 의 `clausesAffected`(필드 라벨 문자가 망가짐), R4-2108478 의 `clausesAffected`(마지막 필드 라벨을 지움) 넷이다.

> 주의: LibreOffice 로 바꾼 CR 은 표지 Title · Work item code 칸의 `DOCPROPERTY` 필드 결과를 문서 속성 값으로 다시 계산해 써서, 원본 Word 가 비워 둔 결과 자리에 서식 틀의 낡은 값이 붙는다. 그래서 같은 이름의 원본 `.doc` 이 있는 변환본은 제목을 원본 Title 칸 글로 바로잡고(`scripts/tsg/RAN/formal/common/cr_word_title.py` 의 `form_title`), 작업 항목은 원본 칸에 결과가 빈 필드나 겹친 필드가 있을 때만 원본 글로 바로잡는다(`form_work_item`). 필드가 겹친 칸은 바깥 필드 결과가 안쪽 필드 끝 뒤에 이어지는 글자를 변환본이 빠뜨리기 때문이다(RAN5 `R5-205899` 의 `TEI14_Test, LTE_V2X-UEConTest` 가 `…UEConTes` 로 남는다). 작업 항목에 이 조건을 거는 것은 `.doc` 본문 이야기가 변경 추적으로 지운 글도 담고 있어서다(RAN4 `R4-2108257` 원본 글 `NR_HST-coreCore`). 이 WG 에서 바뀐 값은 제목 1건 · 작업 항목 0건이다. `R4-1905487` 은 겹친 필드 때문에 문서 제목의 첫 두 단어만 남았던 사례다.

> 주의: CR 의 주인 WG 는 놓인 슬롯이 아니라 파일 이름의 첫 WG 번호로 정한다(`scripts/tsg/RAN/formal/common/cr_other_wg.py` 의 `collect`). 이름에 R4 가 아닌 WG 번호가 먼저 나오는 파일은 RAN4 CR 목록에서 빠져 메타데이터 `other_wg_cr` 에 경로와 주인 WG 가 남고 그 WG 의 파서가 읽는다. 다른 WG 슬롯에 놓인 R4 번호의 CR 은 RAN4 CR 로 들어오고(팩 번호 · Release 는 놓인 슬롯 기준), 그 팩의 표지는 `01_parse_cover_sheets.py` 가 `foreign_packs` 로 읽는다. RAN4 슬롯에는 다른 WG 번호의 CR 이 없고(`other_wg_cr` 0) 다른 슬롯에 놓인 RAN4 CR 도 없어서, 이 규칙을 넣고 다시 실행한 표지 · CR 산출은 메타데이터 `other_wg_cr` 가 더해진 것 말고 그대로다.

### RAN4 고유 특성

- **R4-\d{7}** 패턴 (7자리)
- Spec 번호 접미사: 38.101-1, 38.101-3 등
- tdocNumber 실패 208건: TSG 가 직접 받은 CR 199(자기 번호가 RP 번호라 WG CR 로 확장하지 않고 메타데이터 `tsg_direct_cr` 에 남긴다) + 그 밖의 문서 9(38.133 부속서 초안 · 회사 CR 파일 6 과, 서식을 표지에 둔 TSG 직접 CR 의 본문 3(RP-182887 · RP-182899 · RP-190747))
