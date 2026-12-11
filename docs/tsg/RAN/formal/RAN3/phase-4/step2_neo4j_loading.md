# Step-2: JSON-LD Generation & Neo4j Loading

## 개요

RAN3 CR(Change Request) 문서의 파싱 결과를 JSON-LD 인스턴스로 변환하고 Neo4j에 적재한다. CRPack 노드 생성, CR 노드 속성 확장, CRPack↔CR 관계, Cross-Spec 영향 관계, Section↔CR 관계를 수립한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | JSON-LD 인스턴스 생성 | ✅ 완료 |
| 2-2 | Neo4j 적재 | ✅ 완료 |

---

## Stage 2-1: JSON-LD 인스턴스 생성

### 입력

- `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json`
- `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cr_documents.json`
- Phase-1/3 JSON-LD (`ontology/output/tsg/RAN/formal/instances/phase-{1,3}/RAN3/`)

### 생성 순서

| 순서 | 인스턴스 | 수량 | 참조 데이터 | V-ID |
|------|----------|------|------------|------|
| 1 | CRPack | 463개 | Cover Sheet + 커버 없는 디렉토리 팩 (소속 CR ≥1) | P4-V03 |
| 2 | CR 확장 | 3,038개 | 파싱된 CR 전체 (P4-V01) | P4-V04 |
| 3 | Section 확장 | 3,972개 | Phase-3 Section 매칭 (modifiesSection 관계 수는 P4-V06) | — |
| 4 | 동적 Spec | 11개 | Phase-1 Spec에 없는 신규 Spec | P4-V05 |

### clausesAffected → modifiesSection 매칭

- 파싱 결과의 `spec_number` · `release` + `clausesAffected` (CR Form Table) → 해당 release의 Section 매칭. Spec 번호는 파일명·서식 머리와 TSG CR 시트를 대조한 [Step-1의 신원 보정](step1_cr_parsing.md)에 따른다.
- Phase-3 Section 인스턴스와 매칭 → 매칭 성공 시 MODIFIES_SECTION 관계

### 출력

`ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/`

---

## Stage 2-2: Neo4j 적재

### RAN3 Neo4j 설정

- Port: **7689**
- `bolt://localhost:7689`

### 적재 순서 (Spec §10)

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | crPackId |
| 2 | CRPack 노드 | MERGE로 안전 생성 (463) |
| 3 | 동적 Spec 노드 | MERGE (11) — Phase-1에 없는 Spec |
| 4 | CR 레이블 보장 · backfill 중복 노드 병합 | Phase-1 미분류 보정 |
| 5 | CR Data Property 확장 | reasonForChange, summaryOfChange 등 SET |
| 6 | CRPack↔CR 관계 | BELONGS_TO_CR_PACK, HAS_CR 양방향 (3,038) |
| 7 | Cross-Spec 영향 관계 | AFFECTS_CORE/TEST/OM_SPEC (2,068 + 29 + 40) |
| 8 | Section↔CR 관계 | MODIFIES_SECTION, MODIFIED_BY_CR 양방향 (10,064) |
| 9 | 정합화(reconcile) | 이 적재기가 소유한 노드·간선·속성 가운데 입력에 없는 것 제거 |
| 10 | 빈 CRPack 삭제 | Spec §13.1 |

### 노드

| 노드 | 작업 | 수량 | 속성 |
|------|------|------|------|
| CRPack | MERGE | 463 | crPackId, tsgMeeting (463개 모두 보유) |
| Spec (동적) | MERGE | 11 | id `tdoc:spec/<번호>` |
| CR | SET (확장) | 3,038 (reasonForChange 보유 3,038) | +reasonForChange, +summaryOfChange, +consequencesIfNotApproved |

### 관계

| 관계 | 설명 | 방향 | 수 |
|------|------|------|-----|
| `BELONGS_TO_CR_PACK` | CR → CRPack | 정방향 | 3,038 |
| `HAS_CR` | CRPack → CR | 역방향 | 3,038 |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core) | 정방향 | 2,068 |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test) | 정방향 | 29 |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M) | 정방향 | 40 |
| `MODIFIES_SECTION` | CR → Section | 정방향 | 10,064 |
| `MODIFIED_BY_CR` | Section → CR | 역방향 | 10,064 |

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

CR 문서에서 참조하지만 Phase-1에 없는 Spec을 Phase-1 과 같은 키(`id` = `tdoc:spec/<번호>`)로 MERGE 한다. 번호(`specNumber`)로 MERGE 하면 뒤에 Phase-1 이 같은 Spec 을 `id` 로 적재할 때 같은 번호의 허브가 둘이 되므로, 같은 번호에 `id` 없는 허브(번호로 만든 옛 노드)가 있으면 먼저 그 허브에 `id` 를 주어 받아들인다. 11개 — RAN3의 인터페이스 특성상 Cross-WG 참조가 존재. 입력의 읽기가 바뀌어 번호가 사라진 동적 Spec 은 간선만 삭제되고 노드가 남으므로, 정합화가 Phase-1 목록에도 이번 입력에도 없고 간선이 하나도 없는 허브를 지운다(간선이 있으면 Email 층 `ANCHORS` 처럼 다른 단계에서도 사용하는 노드라 남긴다).

#### CR 확장과 파싱의 대응

파싱된 unique CR 3,038 전부가 CRPack 에 연결되어 확장된다. 이 가운데 24개는 Phase-1 Tdoc List 에 없어 적재기가 backfill CR 노드(`_createdBy: phase-4-backfill`)로 만든다. 입력에서 사라진 backfill 노드는 메일 층 간선(`ANCHORS`)이 있으면 reconcile 이 지우지 않고 남기고, 같은 번호의 `:Tdoc` 이 KG 에 있으면 병합 단계가 간선을 그 Tdoc 으로 옮긴다. R3-186101(R3-187278 의 변경 요약에 인용된 TP)이 그렇게 옮겨져 지금은 Phase-6 backfill `:Tdoc` 노드 하나로만 남는다. 현재 KG 의 `phase-4-backfill` CR 노드 24개는 JSON-LD 의 backfill 24개와 같다.

#### backfill 중복 노드 병합

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없다. 뒤에 Phase-1 이 같은 tdocNumber 의 Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 그 노드를 못 찾고 둘째 노드를 만들고, `MATCH (c:CR {tdocNumber})` 가 둘을 함께 잡아 간선·속성이 두 벌이 된다. CR 레이블 보장 직후에 그런 backfill 노드를 같은 tdocNumber 의 `:Tdoc` 노드에 병합한다 — 다른 단계에서 생성한 간선(Email 층 ANCHORS 등)은 짝으로 옮기고, 짝에 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 정본을 정할 수 없어 건드리지 않고 센다. `--dry-run` 은 KG 에 아무것도 기록하지 않고 흡수·정합화가 바꿀 건수만 센다. 현재 KG 실측: 흡수할 쌍 0(옮겨진 R3-186101 은 위 「CR 확장과 파싱의 대응」).

#### 입력 밖 :CR 레이블

> 주의: CR 레이블 보장(`ensure_cr_labels`)은 입력의 CR 기록이 가리키는 Phase-1 Tdoc 에 :CR 을 붙인다. 붙인 레이블은 입력이 바뀌어 그 문서가 CR 기록에서 빠져도 남으므로, 정합화가 마지막 단계에서 해당 레이블을 제거한다. 레이블 제거 대상 노드는 Phase-1 이 적은 Tdoc 목록 Type 이 :CR 종류(`PHASE1_CR_TYPES` = `CR` · `draftCR` · `pCR`, Phase-1 의 `CR_TYPES`)가 아니고, 이번 입력의 CR 기록에도 팩 표지의 소속 행에도 없는 :Tdoc:CR 이다. Type 이 `other` 여도 입력의 CR 이면 둔다. 레이블은 정합화의 다른 가지치기가 `(cr:CR)` 로 잡으므로 그 뒤에 제거한다. 로그의 `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` 이 레이블 제거 건수다. RAN3 에서 레이블을 제거한 대상은 R3-245800 · R3-197688 · R3-207016 · R3-253949(모두 `other`) 넷이다.

#### 배치 처리

입력은 500건씩 나눠 질의합니다. 전체 적재와 정합화는 하나의 트랜잭션에서 수행하고, 입력과 필수 관계 수가 일치하는지 확인한 뒤 커밋합니다. 적재 도중 오류가 발생하면 이 트랜잭션의 변경을 롤백합니다. 인덱스 생성은 별도로 실행합니다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/03_generate_cr_jsonld.py` | JSON-LD 인스턴스 생성 |
| `scripts/tsg/RAN/formal/RAN3/phase-4/neo4j/01_load_cr_ontology.py` | CR 온톨로지 Neo4j 적재 |

## 실행 방법

```bash
# 1. JSON-LD 생성
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/03_generate_cr_jsonld.py

# 2. Neo4j 적재
python scripts/tsg/RAN/formal/RAN3/phase-4/neo4j/01_load_cr_ontology.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | JSON-LD 생성 완료 (CRPack 405, CR 확장 2,966, 동적 Spec 12) |
| 2026-06-12 | release 위계 일반화 fix 재파싱: 파일 레이어 unique 2,966→2,959, Section 확장 3,723(release-키). MODIFIES_SECTION은 선별적 sync로 라이브 반영(8,552→9,144, release-키 재지정 781+netnew 592, 대칭 보존). CR 노드 전체 재반영은 별도 보류 |
| 2026-04-06 | Neo4j 적재 완료 (405 CRPack, 2,577 CR 확장, 12 동적 Spec) |
| 2026-04-06 | Cross-Spec 3종 관계 생성 (1,855 + 28 + 40) |
| 2026-04-06 | Section↔CR 양방향 관계 생성 (7,688) |
| 2026-09-23 | Neo4j 실측 재집계: CRPack 405→438 (적재기가 쓰는 속성은 crPackId · tsgMeeting 뿐 — release · crCount 표기 삭제), CR 확장 2,577→2,959, BELONGS/HAS 2,568→2,959, AFFECTS 1,855+28+40→2,020+29+40, MODIFIES 7,688→9,352, Section 확장 3,771. CR 확장 Cypher 를 적재기 코드(`MERGE` · 세 속성)에 맞춤 |
| 2026-10-16 | 코퍼스 재파싱 후 Neo4j 실측 재집계: CRPack 433→465 (tsgMeeting 보유 428→452), CR 확장 2,956→3,039, AFFECTS_CORE 2,024→2,068, MODIFIES_SECTION 9,831→10,028, Section 확장 3,920→3,948, backfill 중복 쌍 1→0 (R3-186101 병합) |
| 2026-10-16 | TSG 회의 판정으로 팩을 고르는 Phase-4 재실행 뒤 Neo4j 실측: CRPack 465→463 (모두 tsgMeeting 보유, 소속 CR 없는 팩 0), CR 확장 · BELONGS/HAS 3,039→3,038, 두 팩에 소속된 CR 0, MODIFIES_SECTION 10,028 · AFFECTS 2,068+29+40 · backfill 24 는 같다. 재실행 전 산출(`cr_documents.json` · `cover_sheets.json`)이 이미 이 수치였고, 재실행이 바꾼 팩 소속은 0 이다 |
| 2026-10-16 | CR 신원 바로잡기를 넣은 Phase-4 재실행 뒤 RAN3 Neo4j(7689) 실측: MODIFIES/MODIFIED_BY 10,028→10,026 (CR 2,398→2,397), Section 확장 3,948→3,946. 생성 로그의 절 해소는 exact 9,936 · 이른 판 89 · 더 늦은 판 1 · Spec 없음 2,255 · 절 없음 272 |
| 2026-10-20 | 절 번호 읽기 규칙(`cr_clause`)을 바꾼 Phase-4 재실행 뒤 RAN3 Neo4j(7689) 실측: MODIFIES/MODIFIED_BY 10,026→10,029 (CR 2,397 그대로), Section 확장 3,946→3,947. 생성 로그의 절 해소는 exact 9,936→9,939 · 이른 판 89 · 더 늦은 판 1 · Spec 없음 2,255→2,242 · 절 없음 272→133 |
| 2026-10-21 | 절 번호 읽기 규칙(`cr_clause`)을 다시 바꾼 Phase-4 재실행 뒤 RAN3 Neo4j(7689) 실측: MODIFIES/MODIFIED_BY 10,029→10,064 (CR 2,397 그대로), Section 확장 3,947→3,972. 생성 로그의 절 해소는 exact 9,939→9,974 · 이른 판 89 · 더 늦은 판 1 · Spec 없음 2,242 그대로 · 절 없음 133→134. 동적 Spec 12→11 (38.373 은 지금 Phase-1 `specs.jsonld` 에 있어 동적으로 만들지 않는다). CQ 15/15 PASS |
