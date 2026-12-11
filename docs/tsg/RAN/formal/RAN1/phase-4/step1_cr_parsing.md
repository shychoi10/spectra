# Step-1: CR Parsing & JSON-LD Generation

## 개요

CR 문서(2,795개)와 Cover Sheet(650개)에서 변경 근거, 요약, 미승인 영향, Cross-Spec 관계, CR Pack 구조를 추출하고 JSON-LD 인스턴스를 생성한다.

이하 수치·커버리지·검증 표는 기존 파싱 실행의 기록이다. 새 입력은 파싱·생성·검증을 함께 실행해 결과를 기록한다.

### 결과 파일의 저장과 복구

`03_generate_cr_jsonld.py`는 `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, `spec_dynamic.jsonld`를 모두 생성·직렬화한 뒤 차례로 교체한다. 저장 중 예외나 `KeyboardInterrupt`가 발생하면 교체한 파일을 되돌려 이전 네 파일을 복구한다. Cover Sheet·CR 문서의 파싱 JSON과 이후 Neo4j 적재는 각각 별도 단계다.

프로세스를 강제로 종료했거나 전원 장애가 발생했다면 네 파일과 구축 상태를 확인한 뒤 다시 실행한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 1-1 | Cover Sheet 파싱 | ✅ 완료 |
| 1-2 | CR 문서 파싱 | ✅ 완료 |
| 1-3 | JSON-LD 인스턴스 생성 | ✅ 완료 |
| 1-4 | JSON-LD 검증 | ✅ 완료 |

## 파이프라인

```
Cover Sheet (650개)          CR 문서 (2,795개)
        │                           │
        ▼                           ▼
┌──────────────────┐  ┌──────────────────────────┐
│ 01_parse_cover   │  │ 02_parse_cr_documents    │
│ - 표 구조 파싱   │  │ - reasonForChange 추출   │
│ - CRPack ID 추출 │  │ - summaryOfChange 추출   │
│ - TSG Meeting    │  │ - consequences 추출      │
│ - CR 목록 추출   │  │ - clausesAffected 추출   │
│                  │  │ - Cross-Spec 관계 추출   │
│ 525 CRPack 후보  │  │ - tdocNumber 매칭        │
│ 2,132 CR entries │  │ 2,120 unique CRs         │
└──────────────────┘  └──────────────────────────┘
        │                           │
        └──────────┬────────────────┘
                   ▼
┌──────────────────────────────────────┐
│ 03_generate_cr_jsonld                │
│ - CRPack 인스턴스 (522개)            │
│ - CR 확장 인스턴스 (2,120개)         │
│ - Section 확장 (1,621개)             │
│ - 동적 Spec (7개)                    │
│ + Phase-1/3 참조 데이터 연결         │
└──────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────┐
│ 04_validate_cr_jsonld                │
│ - 무결성 검증 (ID 패턴, 타입)        │
│ - 통계 검증 (수량 일치)              │
│ - 관계 일관성 검증                    │
│ 결과: 모든 검증 통과                  │
└──────────────────────────────────────┘
                   │
                   ▼
JSON-LD Instances (4,270개, 4파일, 3.5 MB)
```

## Stage 1-1: Cover Sheet 파싱

### 파싱 전략

Cover Sheet의 Word 표(Table) 구조에서 CR Pack 메타데이터를 추출:
- **CR Pack ID**: Cover Sheet 가 놓인 팩 디렉토리 이름(RP-XXXXXX)
- **TSG Meeting**: 문서 첫 5개 문단에서 "RAN Meeting #N" 형태를 찾아 "RAN#N" 으로 정규화
- **CR 목록**: 표의 각 행에서 CR number, Spec, Revision 추출
- **중복 처리**: 동일 RP 번호는 source_path 정렬(릴리스 디렉토리 경로 순) 기준으로 먼저 나온 Cover Sheet 하나만 남김

### 입력

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-*/TSG/RP-XXXXXX/
```

### 결과

| 항목 | 값 |
|------|-----|
| Cover Sheet 입력 | 650개 |
| Unique CRPack (팩 후보) | 525개 |
| CR 엔트리 | 2,132개 |
| TSG Meeting 추출 성공 | 525/525 |
| 에러 CRPack | 0개 |

> 수치는 `cover_sheets.json` 의 metadata 다. 표지 없는 팩 디렉토리 가운데 R1 번호의 CR 이 하나도 없는 59개(모두 TSG 직접 제출 CR 하나만 든 디렉토리)는 팩 후보로 만들지 않는다(`collect_packs_without_covers`, hasCR 1..*, RAN2 · RAN3 · RAN4 와 같은 규칙). 팩 후보 525 가운데 같은 CR 파일을 다른 RP 번호로 다시 실은 앞 판 3개는 소속 CR 이 0개가 되어 JSON-LD 단계에서 만들지 않으므로 최종 CRPack 은 522개다([README](README.md) · [step2](step2_neo4j_loading.md)).

## Stage 1-2: CR 문서 파싱

### 파싱 전략

CR 문서의 Cover Page 표 구조에서 메타데이터를 추출:
- **tdocNumber**: 파일명의 R1-XXXXXXX 패턴 우선. 없으면 커버 첫 8개 문단(표 미사용)의 "3GPP TSG" 줄, CR Form 보유 문서는 변경 표시 앞 첫 WG 번호, 그래도 없으면 소속 팩 Cover Sheet 의 CR 항목 순으로 보충
- **reasonForChange**: "Reason for change" 셀 텍스트
- **summaryOfChange**: "Summary of change" 셀 텍스트
- **consequencesIfNotApproved**: "Consequences if not approved" 셀 텍스트
- **clausesAffected**: "Clauses affected" 셀 텍스트 → Section ID 매핑
- **Cross-Spec**: "Other specs affected" 셀에서 Core/Test/O&M 유형 분류. spec 번호는 부분 번호까지 읽고 코퍼스에 실재하는 번호(Phase-0 TS·TR `source/` 슬롯 이름)에 맞춘다(`cr_form.text_specs`). 적힌 그대로가 실재하면 그대로 두고, 아니면 꼬리의 앞자리 0 을 뗀 꼴이 실재할 때만 그 꼴을 쓴다 — 원문 오기 `38.101-01` → `38.101-1`, 실재 번호 `38.817-01` · `38.718-01-01` 은 그대로, `38.213-38.214` 는 두 번호

### CR 양식 표 선택

서식 표는 필드 라벨 셀이 둘 이상인 표다. 필드 라벨 셀 텍스트는 앞부분 일치로 읽는다(`Consequences ifnot approved` · 전각 문자 · 추적 변경으로 지워진 필드 라벨 셀도 양식의 필드 위치로 읽음 — `scripts/tsg/RAN/formal/common/cr_form.py`). 서식 하나를 빈 문단으로 끊어 표 둘로 둔 문서가 34 건 있다(R1-2213012 등, `Consequences if not approved` 부터 다음 표). 그래서 서식 표와, 글 있는 문단 없이 앞뒤로 이어진 표를 한 서식으로 읽는다(`cr_form.form_block`).

10행 하한은 이 묶음 가운데 서식 본문 필드 라벨 셀을 가진 표의 행만 더한다(`find_cr_form_table`). metadata 칸(Title · Source · Release · Date 등)만 든 표의 행은 세지 않으므로, 앞 표가 metadata 뿐이고 필드 라벨 셀 표의 행 합이 10 미만인 분할(14행 서식의 5+9, Date 칸이 있는 서식의 6+8)은 `CR Form Table not found` 이며 지원 범위 밖이다.

**WG별 입력 확인:** 이 WG 입력 2,795 문서는 모두 열렸고 이 모양은 0 건이다. metadata 칸을 읽는 `cr_form.form_fields` 자체에는 행 하한이 없지만 Phase-4 는 서식 표를 찾은 뒤에만 부르므로 이 모양에서는 그 값도 얻지 못한다.

**단계별 적용 차이:** RAN5 Phase-8 청크 파서(`01_parse_cr_chunks.py` 의 `_form_table`)는 행 하한 없이 서식 필드 라벨 셀을 가진 첫 표를 골라 본문 네 칸과 `form_fields` 의 제목 · 분류를 읽으므로 이 모양에서도 값을 얻는다. 받는 모양과 거부하는 모양은 `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` 가 다섯 WG 파서에 고정한다.

### 빈 필드 값의 위치 기반 보완

필드 라벨로 읽은 값(`cr_form.labelled_value`)이 비면 양식의 필드 위치로 다시 읽는다(`scripts/tsg/RAN/formal/common/cr_form_slot.py` 의 `form_value`). 필드 라벨 행과 서식 틀에서 다음 칸의 필드 라벨 행 사이가 해당 필드의 값 범위이고, 그 범위에 텍스트가 있는 행이 꼭 하나이며 도움말 행이 아닐 때만 값으로 읽는다.

**적용 예:** 마지막 필드 `Clauses affected` 의 필드 라벨을 지운 서식, 필드 라벨 문자가 망가진 서식(`lauses affected:` · `Summfary of change:`), 필드 라벨 행을 비우고 값을 바로 아래 행에 적은 서식이 이것으로 읽힌다. 필드 라벨 행이 있어도 서식 틀에서 바로 다음 칸의 필드 라벨 행이 없으면 값 범위를 정하지 않는다. 다음 칸의 값이 그 범위에 포함될 수 있어서다(R4-2108478 은 `Clauses affected` 필드 라벨을 지우고 값을 `Consequences if not approved` 행 아래에 둔다). 필드 라벨로 읽은 값은 바꾸지 않으므로 이 읽기는 빈 칸만 채운다.

**WG별 보완 결과:** 이 WG 에서 이것으로 채워지는 칸은 없다(본문 네 칸 가운데 빈 칸이 있는 CR 22건을 파서의 여는 함수로 다시 읽어 셌다).

> 주의: LibreOffice 로 바꾼 CR 은 표지 Title · Work item code 칸의 `DOCPROPERTY` 필드 결과를 문서 속성 값으로 다시 계산해 써서, 원본 Word 가 비워 둔 결과 자리에 서식 틀의 낡은 값이 붙는다. 그래서 같은 이름의 원본 `.doc` 이 있는 변환본은 제목을 원본 Title 칸 글로 바로잡고(`scripts/tsg/RAN/formal/common/cr_word_title.py` 의 `form_title`), 작업 항목은 원본 칸에 결과가 빈 필드나 겹친 필드가 있을 때만 원본 글로 바로잡는다(`form_work_item`). 필드가 겹친 칸은 바깥 필드 결과가 안쪽 필드 끝 뒤에 이어지는 글자를 변환본이 빠뜨리기 때문이다(RAN5 `R5-205899` 의 `TEI14_Test, LTE_V2X-UEConTest` 가 `…UEConTes` 로 남는다). 작업 항목에 이 조건을 거는 것은 `.doc` 본문 이야기가 변경 추적으로 지운 글도 담고 있어서다(RAN4 `R4-2108257` 원본 글 `NR_HST-coreCore`). 이 WG 에서 바뀐 값은 제목 0건 · 작업 항목 0건이다.

> [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)의 Phase-4·Phase-8 표지 구분을 따른다.

> 읽을 수 없는 문서의 오류 기록·`unconverted_doc` 보존은 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)을 따른다.

> 주의: 같은 CR 이 두 팩 디렉토리에 놓이면 `deduplicate_by_tdoc` 는 오류 없는 기록, TSG 회의 판정 순위가 앞서는 팩의 기록, 경로 순서의 첫 기록 차례로 고른다(`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). 판정은 TSG RAN 회의 보고서 zip 의 TDoc 목록(`TDoc_List_Meeting_RAN#NN_*.xlsx`) CR 시트에서 (팩 · WG 문서) 쌍마다 읽는다. RAN#108 은 RP-251576 을 RP-251836 으로 다시 냈고, CR 시트는 `R1-2504980` 을 RP-251576 에 `reissued`, RP-251836 에 `approved` 로 둔다. 경로 순서로 고르면 다시 내기 전의 팩이 선택된다. RAN#111 · RAN#112 보고서 zip 에는 TDoc 목록이 없어 그 회의의 팩은 판정을 모르는 쌍이 되고 경로 순서로 고른다.

> 주의: 파일 이름에서 Tdoc 을 읽을 때 `Rev of` · `revised` · `replaces` · `based on` · `was` 바로 뒤의 번호는 옛 판 번호라 건너뛴다(`_FILENAME_EARLIER`). 건너뛰면 문서 머리글에서 읽는다. RAN1 에는 이 규칙에 걸리는 파일이 없고, RAN4 RP-252400 의 `Rev of R4-2509437 CR on fragmented carriers TR_v2_HW_EAB.docx` 가 머리글 번호 `R4-2511845` 로 읽힌다.

> 주의: 팩 안 CR 폴더(`RP-NNNNNN/R1-NNNNNNN/`)에 든 다른 번호의 문서는 그 폴더 번호의 CR 이 따로 기록되었으면 CR 이 아니라 첨부로 보고 뺀다(`scripts/tsg/RAN/formal/common/cr_attachments.py`, 뺀 경로는 메타데이터 `cr_folder_attachments`). RAN1 에는 해당 문서가 없다.

> 주의: 같은 Tdoc 번호의 기록 가운데 CR 서식을 가진 것이 하나도 없는 문서는 팩 디렉토리에 놓였어도 CR 이 아니므로 CR 기록에서 뺀다(`cr_attachments.split_no_form`, 뺀 경로와 그 Tdoc 번호는 메타데이터 `no_cr_form`). 남기면 `CR Form Table not found` 오류만 가진 기록이 CR 확장과 팩 소속(`hasCR`)을 얻고, 적재기가 Phase-1 의 그 Tdoc 에 :CR 레이블을 붙인다. 위 첨부 규칙은 폴더 번호와 다른 번호의 문서만 가리므로 이런 문서를 잡지 못한다. RAN1 에서 뺀 문서는 RP-260581 의 `Clause7.3_R1-2601731/R1-2601731.docx` 하나다. Phase-1 은 R1-2601731 을 `discussion`(Ambient IoT evaluation results spreadsheet for TR38.769)으로 적고, 팩 표지는 R1-2601732(38.769 CR0001) · R1-2601735(38.769 CR0002)만 싣는다. 폴더에는 평가 결과 표 `Clause7.3.xlsx` 가 함께 있고 CR0002 의 고치는 절에 `7.3 (new)` 가 있어, CR0002 가 넣는 절 7.3 의 첨부로 읽힌다. Phase-8 은 같은 메타데이터의 경로로 이 문서를 청크에서 뺀다.

> 주의: CR 의 Spec · CR 번호 · Release 는 TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 적은 값으로 맞춘다(`tsg_cr_decision.correct_identity`). 파일 이름 · 서식 머리 · 서식 `Release:` 칸은 어느 하나도 늘 옳지 않아서다. CR 번호와 Release 는 시트를 따르고, Spec 은 파일 이름과 서식 머리가 같은 Spec 을 적으면 시트가 달라도 문서 값을 둔다. 고친 값은 메타데이터 `registry_identity_corrections` 에 [읽은 값, 시트 값]으로, 시트와 달라도 둔 Spec 은 `registry_identity_kept_spec` 에, 시트에 쌍이 없어 문서 값을 그대로 둔 CR 의 수는 `registry_identity_unlisted` 에 남는다. RAN1 에서 고친 CR 은 7개다. 비어 있던 CR 번호를 채운 것 2개(`R1-1909622` → 0039, `R1-2405624` → 0574), 읽은 CR 번호를 바꾼 것 1개(`R1-1909854` 0058 → 0060), Release 를 바꾼 것 4개(`R1-1814160` Rel-16 → Rel-15, `R1-2310448` · `R1-2310669` · `R1-2312720` Rel-17 → Rel-18)다. `registry_identity_kept_spec` 은 비어 있고, 시트에 쌍이 없는 CR 은 93개다.

### 결과

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 2,795개 |
| Unique CR | 2,120개 |
| 중복 제거 | 615개 |
| tdocNumber 추출 실패 | 59개 (모두 CR 서식을 가진 TSG 직접 제출 CR — `tsg_direct_cr` 59) |
| CR 서식이 없어 뺀 문서 | 1개 (`no_cr_form`: R1-2601731) |
| CR 시트로 Spec · CR 번호 · Release 를 고친 CR | 7 (시트와 달라도 둔 Spec 0, 시트에 쌍이 없는 CR 93) |

### 필드별 커버리지 (실측, 분모 = Unique CR 2,120)

| 필드 | 커버리지 |
|------|---------|
| reasonForChange | 2,120/2,120 (100.0%) |
| summaryOfChange | 2,118/2,120 (99.9%) |
| consequencesIfNotApproved | 2,116/2,120 (99.8%) |
| clausesAffected | 2,099/2,120 (99.0%) |
| Cross-Spec 관계 | 296/2,120 (14.0%) |

## Stage 1-3: JSON-LD 인스턴스 생성

### 생성 순서

| 순서 | 인스턴스 | 수량 | 참조 데이터 |
|------|----------|------|------------|
| 1 | CRPack | 522개 | Cover Sheet + 팩 디렉토리 (소속 CR ≥1) |
| 2 | CR 확장 | 2,120개 | Phase-1 CR·Tdoc 타입 tdocNumber (120,722개) 매칭 |
| 3 | Section 확장 | 1,621개 | Section (release-키 3,949개) 매칭 |
| 4 | 동적 Spec | 7개 | Phase-1 Spec (76개)에 없는 신규 Spec |

> 주의: CR 문서가 없어 표지에만 적힌 CR 은 TSG 회의 판정이 앞서는 팩에 둔다. 가장 앞선 판정이 `not listed`(팩은 CR 시트에 있는데 그 CR 의 행이 없음) 나 `not a pack` 이면 어느 팩에도 두지 않는다(`03_generate_cr_jsonld.py` 의 `generate_crpacks`). RAN#108 RP-251576 의 표지는 `R1-2505066`(36.211 CR0577)을 적지만 CR 시트의 RP-251576 행은 `R1-2504970` · `R1-2504980` · `R1-2504987` · `R1-2504993` 뿐이고, `R1-2505066` 은 CR 문서 기록도 없다. 이렇게 빼는 CR 이 RAN1 에 둘이다(RP-251576 `R1-2505066` · RP-251587 `R1-2505067`).

### ID 패턴 (Spec §6)

| 클래스 | 패턴 | 예시 |
|--------|------|------|
| CRPack | `{rpNumber}` | `RP-252634` |
| CR 확장 | `{tdocNumber}` | `R1-2504971` (기존 Phase-1 CR 노드) |

### 출력 파일

| 파일 | 크기 | 인스턴스 | 설명 |
|------|------|----------|------|
| `crpacks.jsonld` | 142 KB | 522 | CRPack 노드 |
| `cr_extensions.jsonld` | 3,102 KB | 2,120 | CR 속성 확장 |
| `section_extensions.jsonld` | 343 KB | 1,621 | Section modifiedByCR 역관계 |
| `spec_dynamic.jsonld` | 1 KB | 7 | 동적 Spec 노드 |
| **합계** | **약 3,588 KB** | **4,270** | |

## Stage 1-4: JSON-LD 검증

### 검증 규칙

| 카테고리 | 규칙 | 검사 수 | 결과 |
|----------|------|--------:|------|
| 무결성 | CRPack @id 패턴 · @type · crPackId 보유 (522 × 3) | 1,566 | ✅ PASS |
| 무결성 | CR @id 패턴 | 2,120 | ✅ PASS |
| 무결성 | Section @id 패턴 | 1,621 | ✅ PASS |
| 무결성 | Dynamic Spec @id 패턴 | 7 | ✅ PASS |
| 통계 | CRPack · CR · Section 확장 ID 유일성, CR 확장 수 하한 · 상한, CRPack 수 하한, reasonForChange · summaryOfChange 커버리지 ≥ 80% | 8 | ✅ PASS |
| 팩 | CRPack ⊆ Cover 팩 후보 · 만들지 않은 팩 후보는 소속 CR 0개 · 생성된 CRPack 은 hasCR ≥ 1 (Spec §6, `hasCR` 1..*) | 3 | ✅ PASS |
| 관계 | belongsToCRPack FK · hasCR ↔ belongsToCRPack 대칭 · affectsSpec FK · modifiesSection FK → Phase-3 release-aware Section · modifiesSection ↔ modifiedByCR 대칭 | 5 | ✅ PASS |
| **총계** | | **5,330** | **PASS 5,330/5,330** |

팩 수는 Cover unique 와 같지 않다. `hasCR` 가 1..* 라 소속 CR 이 0 개인 팩 후보(3개)는 만들지 않기 때문이다. Section FK 는 release-aware Phase-3 산출(`instances/phase-3/RAN1/release-aware/sections.jsonld`)과 대조한다 — release-키 이전 스냅샷과 대조하면 modifiesSection 참조 6,141 이 전부 없는 것으로 나온다.

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/01_parse_cover_sheets.py` | Cover Sheet 파싱 | 1번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/02_parse_cr_documents.py` | CR 문서 파싱 | 2번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/03_generate_cr_jsonld.py` | JSON-LD 생성 | 3번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/04_validate_cr_jsonld.py` | JSON-LD 검증 | 4번째 |

## 실행 방법

```bash
# 1. Cover Sheet 파싱
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. CR 문서 파싱
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/02_parse_cr_documents.py

# 3. JSON-LD 생성
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/03_generate_cr_jsonld.py

# 4. JSON-LD 검증
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/04_validate_cr_jsonld.py
```

## 파일 위치

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-*/  # 입력: CR 문서 + Cover Sheet
ontology/
├── output/tsg/RAN/formal/
│   ├── parsed_cr/RAN1/                        # 중간 결과: cover_sheets.json, cr_documents.json
│   └── instances/phase-4/RAN1/                # 최종 결과: 4개 JSON-LD
└── schema/tdoc-ontology.ttl                   # TTL 스키마 (Phase-4 확장 포함)
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-02 | Cover Sheet 파싱 완료 (492 → 415 CRPack) |
| 2026-02-02 | CR 문서 파싱 완료 (2,119 → 1,574 unique CR) |
| 2026-02-02 | JSON-LD 생성 완료 (2,567 인스턴스, 4파일) |
| 2026-02-02 | JSON-LD 검증 PASS (3,411/3,411) |
| 2026-02-13 | 버그 수정: 확장자 case-insensitive 매칭 (.DOCX 7건 누락 해소) |
| 2026-02-13 | Phase-0 .doc 재변환 11건 추가 → CR 1,574→1,592, 인스턴스 2,567→2,625 |
| 2026-02-20 | CR Pack 문서 필터링 추가 (RP-XXXXXX.docx 제외) → CR 1,592→1,591, 인스턴스 2,625→2,624 |
| 2026-03-20 | 파서 개선 + 본문 필드 정규화: CR 1,591→1,942, Section 확장 → 695, 인스턴스 → 3,144. 당시 기준값 = 1,942 / 695 / 501 / 6 |
| 2026-09-23 | 검증기를 Spec §6 · release-aware Phase-3 에 맞춤: 팩 수 = Cover unique 규칙을 팩 후보 규칙 셋으로 교체, Section FK 를 release-aware 산출과 대조. PASS 3,411/3,411 → 5,057/5,057 (Section 확장 1,519→1,558, CRPack 485) |
| 2026-10-16 | CR 팩 고르기를 TSG 회의 TDoc 목록 판정 순위로 바꾸고 표지에만 실린 `not listed` CR 을 팩에서 뺌: 소속 팩이 바뀐 CR 10 (RP-251576 · RP-251587 · RP-253016 → RP-251836 · RP-251837 · RP-253838), 표지에만 실린 CR 2 제외. CRPack 522 · CR 2,121 · 인스턴스 4,271 그대로 |
| 2026-10-16 | CR 의 Spec · CR 번호 · Release 를 TSG 회의 CR 시트로 맞추는 단계(`correct_identity`)를 넣고 다시 실행: 고친 CR 7 (CR 번호 3, Release 4), 시트와 달라도 문서 Spec 을 둔 CR 0, 시트에 쌍이 없는 CR 94. 재실행 전 산출과 견준 CR 집합 · 팩 소속 · 원본 경로 · CRPack 집합과 소속의 차이는 0 이다 |
| 2026-10-17 | 표지 없는 팩 디렉토리에 R1 CR 이 하나도 없으면 팩 후보를 만들지 않는 규칙을 RAN2 · RAN3 · RAN4 와 맞추고, CR 의 주인 WG 를 파일 이름의 WG 번호로 정하는 규칙(`cr_other_wg`)을 넣고 다시 실행: 팩 후보 584→525, 에러 CRPack 59→0, JSON-LD 단계에서 뺀 팩 62→3. 최종 CRPack 522 · CR 확장 2,121 · Section 확장 1,621 · 검증 PASS 5,331/5,331 은 그대로이고, RAN1 슬롯에 다른 WG 번호의 CR 은 없다(`other_wg_cr` 0) |
| 2026-10-17 | 같은 Tdoc 의 어느 기록도 CR 서식을 갖지 않은 문서를 CR 기록에서 빼는 규칙(`split_no_form`)을 넣고 다시 실행: RP-260581 의 R1-2601731 하나가 빠져 Unique CR 2,121→2,120, CR 확장 2,121→2,120, 인스턴스 4,271→4,270, 시트에 쌍이 없는 CR 94→93, 검증 PASS 5,331→5,330. 재실행 전 산출과 견준 차이는 이 기록 하나와 그 팩 소속뿐이다 |
