# Step-2: JSON-LD Generation & Neo4j Loading

## 개요

RAN2 CR(Change Request) 문서의 파싱 결과를 JSON-LD 인스턴스로 변환하고 Neo4j에 적재한다. CRPack 노드 생성, CR 노드 속성 확장, CRPack↔CR 관계, Cross-Spec 영향 관계, Section↔CR 관계를 수립한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | JSON-LD 인스턴스 생성 | ✅ 완료 |
| 2-2 | Neo4j 적재 | ✅ 완료 |

---

## Stage 2-1: JSON-LD 인스턴스 생성

### 입력

- `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json`
- `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cr_documents.json`
- Phase-1/3 JSON-LD (`ontology/output/tsg/RAN/formal/instances/phase-{1,3}/RAN2/`)

### 생성 순서

| 순서 | 인스턴스 | 수량 | 참조 데이터 |
|------|----------|------|------------|
| 1 | CRPack | 602개 | Cover Sheet (팩 후보 603 중 소속 CR 이 있는 팩) |
| 2 | CR 확장 | 5,939개 | Phase-1 CR 매칭 |
| 3 | Section 확장 | 3,798개 | Phase-3 Section 매칭 |
| 4 | 동적 Spec | 42개 | Phase-1 Spec에 없는 신규 Spec |

### clausesAffected → modifiesSection 매칭

- CR의 `spec_number` (파일명·서식에서 읽고 TSG CR 시트와 대조한 값) + `clausesAffected` (CR Form Table) → sectionId 생성
- Phase-3 Section 인스턴스와 매칭 → 매칭 성공 시 MODIFIES_SECTION 관계

### 결과

| 파일 | 인스턴스 |
|------|----------|
| crpacks.jsonld | 602 |
| cr_extensions.jsonld | 5,939 |
| section_extensions.jsonld | 3,798 |
| spec_dynamic.jsonld | 42 |
| **총계** | **10,381** |

### 출력

`ontology/output/tsg/RAN/formal/instances/phase-4/RAN2/`

---

## Stage 2-2: Neo4j 적재

### RAN2 Neo4j 설정

- Port: **7688**
- `bolt://localhost:7688`

### 적재 순서 (Spec §10)

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | crPackId |
| 2 | CRPack 노드 | MERGE로 안전 생성 (602) |
| 3 | 동적 Spec 노드 | MERGE (42) — Phase-1에 없는 Spec |
| 4 | CR 레이블 보장 · backfill 중복 노드 병합 | Phase-1 미분류 보정 |
| 5 | CR Data Property 확장 | reasonForChange, summaryOfChange 등 SET |
| 6 | CRPack↔CR 관계 | BELONGS_TO_CR_PACK, HAS_CR 양방향 (5,939) |
| 7 | Cross-Spec 영향 관계 | AFFECTS_CORE/TEST/OM_SPEC (2,319 + 110 + 73) |
| 8 | Section↔CR 관계 | MODIFIES_SECTION, MODIFIED_BY_CR 양방향 (12,732) |
| 9 | 정합화(reconcile) | 이 적재기가 소유한 노드·간선·속성 가운데 입력에 없는 것 제거 |
| 10 | 빈 CRPack 삭제 | Spec §13.1 |

### 노드

| 노드 | 작업 | 수량 | 속성 |
|------|------|------|------|
| CRPack | MERGE | 602 | crPackId, tsgMeeting |
| Spec (동적) | MERGE | 42 | id `tdoc:spec/<번호>` |
| CR | SET (확장) | 5,939 (reasonForChange 보유 5,939) | +reasonForChange, +summaryOfChange, +consequencesIfNotApproved |

### 관계

| 관계 | 설명 | 방향 | 수 |
|------|------|------|-----|
| `BELONGS_TO_CR_PACK` | CR → CRPack | 정방향 | 5,939 |
| `HAS_CR` | CRPack → CR | 역방향 | 5,939 |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core) | 정방향 | 2,319 |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test) | 정방향 | 110 |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M) | 정방향 | 73 |
| `MODIFIES_SECTION` | CR → Section | 정방향 | 12,732 |
| `MODIFIED_BY_CR` | Section → CR | 역방향 | 12,732 |

관계 수(5,939)는 CR 확장 수와 같다. CR 문서 없이 표지에만 실린 CR 은 TSG 회의 CR 시트가 그 팩에 둔 CR 일 때만 `hasCR` 로 들어오는데, RAN2 에서 표지에만 실린 `R2-1813223` 은 RP-181941 의 CR 시트 행에 없어 빠진다. 팩 후보 603 중 RP-232569 는 소속 CR 이 0 개라 `hasCR` 1..* 를 지키려고 만들지 않는다(Spec §6). RAN#101 이 다시 낸 RP-232667 이 그 CR 을 갖는다.

### 핵심 설계 결정

#### CR 노드 속성 확장 (SET)

tdocNumber 로 CR 노드를 `MERGE` 하고 CR 문서에서 뽑은 세 속성을 SET 한다. Phase-1 이 이미 만든 노드면 그 노드에 속성만 더해져 Phase-1 관계(SUBMITTED_BY, RELATED_TO 등)가 그대로 남는다. Phase-1 Tdoc List 밖의 CR 은 이 자리에서 노드가 새로 생기고 `_createdBy = 'phase-4-backfill'` 표지가 붙는다.

```cypher
MERGE (c:CR {tdocNumber: cr.tdocNumber})
ON CREATE SET c._createdBy = 'phase-4-backfill'
SET c.reasonForChange = cr.reasonForChange,
    c.summaryOfChange = cr.summaryOfChange,
    c.consequencesIfNotApproved = cr.consequencesIfNotApproved
```

`clausesAffected` 속성은 Phase-1 적재기가 Tdoc List 에서 넣는다. 이 단계는 CR 문서의 clausesAffected 를 `MODIFIES_SECTION` 간선을 만드는 데에만 쓴다.

> 주의: Phase-1 입력(Tdoc List)에 없는 CR 은 backfill 노드로 서므로 Tdoc List 칸에서 오는 제목 · `MODIFIES` · `RELATED_TO` 가 비고, spec · 작업 항목으로 CR 을 찾는 질의가 그 CR 을 말없이 건너뛴다. 그래서 그 칸들을 CR 서식 값(`cr_documents.json` 의 title · spec_number · work_item)으로 채운다(`fill_backfill_form`, `scripts/tsg/RAN/formal/common/cr_backfill_form.py`). 쓰는 자리는 `:Tdoc` 이 아닌 backfill 노드뿐이고, 제목은 비어 있을 때만 쓰며 `titleSource = 'cr-form'` 을 붙인다. 간선은 Phase-1 과 같은 id(`Spec {id}` · `WorkItem {id}`)로 이미 있는 노드에만 달고 `_createdBy = 'phase-4-backfill'` 를 붙인다. 대상 Spec · WorkItem 노드가 없으면 만들지 않고 dry-run 이 센다.

#### Cross-Spec 3종 관계 분리

CR의 "Other specs affected" 필드에서 Core/Test/O&M 유형을 구분하여 별도 관계를 생성. CQ에서 영향 유형별 필터링 가능.

#### 동적 Spec 노드

CR 문서에서 참조하지만 Phase-1에 없는 Spec을 Phase-1 과 같은 키(`id` = `tdoc:spec/<번호>`)로 MERGE 한다. 번호(`specNumber`)로 MERGE 하면 뒤에 Phase-1 이 같은 Spec 을 `id` 로 적재할 때 같은 번호의 허브가 둘이 되므로, 같은 번호에 `id` 없는 허브(번호로 만든 옛 노드)가 있으면 먼저 그 허브에 `id` 를 주어 받아들인다. 42개 — 다양한 Cross-WG 참조 포함. 입력의 읽기가 바뀌어 번호가 사라진 동적 Spec 은 간선만 제거되고 노드가 남으므로, 정합화가 Phase-1 목록에도 이번 입력에도 없고 간선이 하나도 없는 허브를 지운다(간선이 있으면 Email 층 `ANCHORS` 처럼 다른 단계에서도 사용하는 노드라 남긴다).

#### backfill 중복 노드 병합

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없다. 뒤에 Phase-1 이 같은 tdocNumber 의 Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 그 노드를 못 찾고 둘째 노드를 만들고, `MATCH (c:CR {tdocNumber})` 가 둘을 함께 잡아 간선·속성이 두 벌이 된다. CR 레이블 보장 직후에 그런 backfill 노드를 같은 tdocNumber 의 `:Tdoc` 노드에 병합한다 — 다른 단계에서 생성한 간선(Email 층 ANCHORS 등)은 짝으로 옮기고, 짝에 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 정본을 정할 수 없어 건드리지 않고 센다. `--dry-run` 은 KG 에 아무것도 기록하지 않고 흡수·정합화가 바꿀 건수만 센다. 현재 KG 실측: 흡수할 쌍 0.

#### 입력 밖 :CR 레이블

> 주의: CR 레이블 보장(`ensure_cr_labels`)은 입력의 CR 기록이 가리키는 Phase-1 Tdoc 에 :CR 을 붙인다. 붙인 레이블은 입력이 바뀌어 그 문서가 CR 기록에서 빠져도 남으므로, 정합화가 마지막 단계에서 해당 레이블을 제거한다. 레이블 제거 대상은 Phase-1 이 적은 Tdoc 목록 Type 이 :CR 종류(`PHASE1_CR_TYPES` = `CR` · `draftCR` · `pCR`, Phase-1 의 `CR_TYPES`)가 아니고, 이번 입력의 CR 기록에도 팩 표지의 소속 행에도 없는 :Tdoc:CR 이다. Type 이 `other` 여도 입력의 CR 이면 둔다. 레이블은 정합화의 다른 가지치기가 `(cr:CR)` 로 잡으므로 그 뒤에 제거한다. 로그의 `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` 이 레이블 제거 건수다. RAN2 에서 레이블을 제거한 대상은 R2-1813524 · R2-2111246(둘 다 `LS in`) 둘이고, 두 노드는 :LS 레이블을 그대로 갖는다.

#### 배치 처리

500건 단위 트랜잭션 (Phase-2/3 패턴 준수).

### CR 확장과 파싱의 대응

파싱된 unique CR 5,939 전부가 Neo4j 에서 Phase-1 CR 과 매칭되어 확장된다(Phase-1 에 없는 backfill CR 0). Phase-1 에 없는 CR 이 생기면 적재기가 `MERGE` 로 노드를 새로 만들고 `_createdBy = 'phase-4-backfill'` 표지를 붙인 뒤 같은 속성으로 확장한다. 이 수는 적재 뒤 `CR_in_pack` 실측으로 다시 확인한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/03_generate_cr_jsonld.py` | JSON-LD 인스턴스 생성 |
| `scripts/tsg/RAN/formal/RAN2/phase-4/neo4j/01_load_cr_ontology.py` | CR 온톨로지 Neo4j 적재 |

## 실행 방법

```bash
# 1. JSON-LD 생성
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/03_generate_cr_jsonld.py

# 2. Neo4j 적재
python scripts/tsg/RAN/formal/RAN2/phase-4/neo4j/01_load_cr_ontology.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-01 | JSON-LD 생성 완료 (8,024 인스턴스, 4파일) |
| 2026-04-01 | Neo4j 적재 완료 (550 CRPack, 5,545 CR 확장, 46 동적 Spec) |
| 2026-04-01 | Cross-Spec 3종 관계 생성 (2,183 + 111 + 73) |
| 2026-04-01 | Section↔CR 양방향 관계 생성 (11,386) |
| 2026-09-23 | 실측 재집계: CRPack 550→561 (적재기가 쓰는 속성은 crPackId · tsgMeeting 뿐 — release · crCount 표기 삭제), BELONGS/HAS 5,557→5,664, AFFECTS 2,183+111+73→2,192+109+73, MODIFIES 11,365→12,294, Section 확장 1,747→3,742, 동적 Spec 46→40. CR 확장 Cypher 를 적재기 코드(`MERGE` · 세 속성)에 맞춤 |
| 2026-10-16 | 재파싱 뒤 RAN2 Neo4j(7688) 실측 반영: CRPack 598, CR 확장 5,937, Section 확장 3,795, 동적 Spec 42, BELONGS/HAS 5,938, AFFECTS 2,315+110+73, MODIFIES 12,697 |
| 2026-10-16 | CR 팩 고르기를 TSG 회의 TDoc 목록 판정 순위로 바꾼 뒤 실측: CRPack 600 (모두 tsgMeeting 있음, CR 없는 팩 0), BELONGS/HAS 5,937 (표지에만 실린 `R2-1813223` 이 빠짐, 두 팩에 속한 CR 0), MODIFIES 12,697 · CR 4,577 그대로 |
| 2026-10-16 | CR 신원 바로잡기를 넣은 Phase-4 재실행 뒤 RAN2 Neo4j(7688) 실측: MODIFIES/MODIFIED_BY 12,697→12,703 (CR 4,577→4,579), Section 확장 3,795→3,798, 총 인스턴스 10,372→10,377. 생성 로그의 절 해소는 exact 12,700 · 더 늦은 판 3 · Spec 없음 3,532 · 절 없음 302 |
| 2026-10-17 | 서식 틀의 자리로 빈 칸을 채우는 읽기(`cr_form_slot`)를 넣은 Phase-4 재실행 뒤 실측: summaryOfChange 5,935→5,936 (R2-2006178), clausesAffected 5,919→5,920 (R2-2206883), MODIFIES/MODIFIED_BY 12,703→12,712 (CR 4,579→4,580), Section 확장 3,798 그대로. 생성 로그의 절 해소는 exact 12,709 · 더 늦은 판 3 · Spec 없음 3,532 · 절 없음 302 |
| 2026-10-17 | 다른 WG 슬롯에 놓인 RAN2 CR 을 읽는 규칙(`cr_other_wg`)을 넣은 Phase-4 재실행 뒤 RAN2 Neo4j(7688) 실측: CRPack 600→602 (`RP-190561` · `RP-191427`, 모두 tsgMeeting 있음), CR 확장 · BELONGS_TO_CR_PACK · HAS_CR 5,937→5,939, AFFECTS_CORE_SPEC 2,315→2,319, AFFECTS_TEST/OM 110 · 73 그대로, MODIFIES/MODIFIED_BY 12,712 (CR 4,580) 그대로 (두 CR 의 Spec 36.300 은 Phase-3 절 색인에 없다). 생성 로그의 절 해소는 Spec 없음 3,532→3,538, 나머지 그대로. CQ 15/15 PASS |
| 2026-10-20 | 절 번호 읽기 규칙(`cr_clause`)을 바꾼 Phase-4 재실행 뒤 RAN2 Neo4j(7688) 실측: MODIFIES/MODIFIED_BY 12,712→12,732 (CR 4,580 그대로), Section 확장 3,798 그대로. 생성 로그의 절 해소는 exact 12,709→12,729 · 더 늦은 판 3 · Spec 없음 3,538→3,485 · 절 없음 302→96 |
| 2026-10-21 | 절 번호 읽기 규칙(`cr_clause`)을 다시 바꾼 Phase-4 재실행 뒤 RAN2 Neo4j(7688) 실측: MODIFIES/MODIFIED_BY 12,732 (CR 4,580) · Section 확장 3,798 그대로. 생성 로그의 절 해소는 exact 12,729 · 더 늦은 판 3 그대로 · Spec 없음 3,485→3,489 · 절 없음 96→95. CQ 15/15 PASS |
