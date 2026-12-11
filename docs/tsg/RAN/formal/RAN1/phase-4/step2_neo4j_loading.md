# Step-2: Neo4j Loading

## 개요

RAN1 CR(Change Request) 문서의 Phase-4 JSON-LD 인스턴스를 Neo4j에 적재한다. CRPack 노드 생성, CR 노드 속성 확장, CRPack↔CR 관계, Cross-Spec 영향 관계, Section↔CR 관계를 수립한다.

이하 수량과 backfill 집계는 기존 적재 실행의 기록이다. 재실행 시 입력 범위와 적재 로그를 함께 대조한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | 인덱스 생성 | ✅ 완료 |
| 2-2 | CRPack/동적 Spec 노드 생성 | ✅ 완료 |
| 2-3 | CR 속성 확장 | ✅ 완료 |
| 2-4 | CRPack↔CR 관계 생성 | ✅ 완료 |
| 2-5 | Cross-Spec 영향 관계 생성 | ✅ 완료 |
| 2-6 | Section↔CR 관계 생성 | ✅ 완료 |

## 적재 순서 (Spec §9)

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | crPackId |
| 2 | CRPack 노드 | MERGE로 안전 생성 |
| 3 | 동적 Spec 노드 | Phase-1에 없는 7개 Spec |
| 4 | CR 레이블 보장 · backfill 중복 노드 병합 | Phase-1 미분류 보정 |
| 5 | CR 속성 확장 | 기존 CR 노드에 SET |
| 6 | CRPack↔CR | BELONGS_TO_CR_PACK, HAS_CR 양방향 |
| 7 | Cross-Spec 영향 | AFFECTS_CORE/TEST/OM_SPEC |
| 8 | Section↔CR | MODIFIES_SECTION, MODIFIED_BY_CR 양방향 |
| 9 | 정합화(reconcile) | 이 적재기가 소유한 노드·간선·속성 가운데 입력에 없는 것 제거 |

## 노드

| 노드 | 작업 | 수량 | 속성 |
|------|------|------|------|
| CRPack | MERGE | 522 | crPackId, tsgMeeting(522 전부 Cover Sheet 보유) |
| Spec (동적) | MERGE | 7 | id `tdoc:spec/<번호>` (28.212, 38.101-1, 38.101-3, 38.133, 38.304, 38.321, 38.473) |
| CR | SET (확장) | 2,120 | +reasonForChange, +summaryOfChange, +consequencesIfNotApproved |

## 관계

| 관계 | 설명 | 방향 |
|------|------|------|
| `BELONGS_TO_CR_PACK` | CR → CRPack | 정방향 |
| `HAS_CR` | CRPack → CR | 역방향 |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core) | 정방향 |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test) | 정방향 |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M) | 정방향 |
| `MODIFIES_SECTION` | CR → Section | 정방향 |
| `MODIFIED_BY_CR` | Section → CR | 역방향 |

## 핵심 설계 결정

### CR 노드 속성 확장 (SET)

tdocNumber 로 CR 노드를 `MERGE` 하고 CR 문서에서 뽑은 세 속성을 SET 한다. Phase-1 이 이미 만든 노드면 그 노드에 속성만 더해져 Phase-1 관계(SUBMITTED_BY, RELATED_TO 등)가 그대로 남는다. Phase-1 Tdoc List 밖의 CR 은 이 자리에서 노드가 새로 생기고 `_createdBy = 'phase-4-backfill'` 표지가 붙는다. 기존 측정에서 그런 노드는 13개였고, 모두 Phase-1 이 아직 담지 않은 RAN1#125 의 CR 이다([README](README.md#phase-1-cr-노드에-속성-더하기)).

```cypher
MERGE (c:CR {tdocNumber: cr.tdocNumber})
ON CREATE SET c._createdBy = 'phase-4-backfill'
SET c.reasonForChange = cr.reasonForChange,
    c.summaryOfChange = cr.summaryOfChange,
    c.consequencesIfNotApproved = cr.consequencesIfNotApproved
```

`clausesAffected` 속성은 Phase-1 적재기가 Tdoc List 에서 넣는다. 이 단계는 CR 문서의 clausesAffected 를 `MODIFIES_SECTION` 간선을 만드는 데에만 쓴다.

> 주의: Phase-1 입력(Tdoc List)에 없는 CR 은 backfill 노드로 서므로 Tdoc List 칸에서 오는 제목 · `MODIFIES` · `RELATED_TO` 가 비고, spec · 작업 항목으로 CR 을 찾는 질의가 그 CR 을 말없이 건너뛴다. 그래서 그 칸들을 CR 서식 값(`cr_documents.json` 의 title · spec_number · work_item)으로 채운다(`fill_backfill_form`, `scripts/tsg/RAN/formal/common/cr_backfill_form.py`). 쓰는 자리는 `:Tdoc` 이 아닌 backfill 노드뿐이고, 제목은 비어 있을 때만 쓰며 `titleSource = 'cr-form'` 을 붙인다. 간선은 Phase-1 과 같은 id(`Spec {id}` · `WorkItem {id}`)로 이미 있는 노드에만 달고 `_createdBy = 'phase-4-backfill'` 를 붙인다. 대상 Spec · WorkItem 노드가 없으면 만들지 않고 dry-run 이 센다.

### Cross-Spec 3종 관계 분리

CR의 "Other specs affected" 필드에서 Core/Test/O&M 유형을 구분하여 별도 관계를 생성. CQ에서 영향 유형별 필터링 가능.

### 동적 Spec 노드

CR 문서에서 참조하지만 Phase-1에 없는 Spec을 Phase-1 과 같은 키(`id` = `tdoc:spec/<번호>`)로 MERGE 한다. 번호(`specNumber`)로 MERGE 하면 뒤에 Phase-1 이 같은 Spec 을 `id` 로 적재할 때 같은 번호의 허브가 둘이 되므로, 같은 번호에 `id` 없는 허브(번호로 만든 옛 노드)가 있으면 먼저 그 허브에 `id` 를 설정하여 재사용한다. Phase-1의 8개 TS 범위 밖의 Spec(28.212, 38.101-1 등). 입력의 읽기가 바뀌어 번호가 사라진 동적 Spec 은 간선만 제거되고 노드가 남으므로, 정합화가 Phase-1 목록에도 이번 입력에도 없고 간선이 하나도 없는 허브를 지운다(간선이 있으면 Email 층 `ANCHORS` 처럼 다른 단계에서도 사용하는 노드라 남긴다).

### backfill 중복 노드 병합

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없다. 뒤에 Phase-1 이 같은 tdocNumber 의 Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 그 노드를 못 찾고 둘째 노드를 만들고, `MATCH (c:CR {tdocNumber})` 가 둘을 함께 잡아 간선·속성이 두 벌이 된다. CR 레이블 보장 직후에 그런 backfill 노드를 같은 tdocNumber 의 `:Tdoc` 쪽으로 흡수한다 — 다른 단계에서 생성한 간선(Email 층 ANCHORS 등)은 짝으로 옮기고, 짝에 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 정본을 정할 수 없어 건드리지 않고 센다. `--dry-run` 은 KG 에 아무것도 기록하지 않고 흡수·정합화가 바꿀 건수만 센다. 기존 KG 실측: 흡수할 쌍 0.

### 입력 밖 :CR 레이블

> 주의: CR 레이블 보장(`ensure_cr_labels`)은 입력의 CR 기록이 가리키는 Phase-1 Tdoc 에 :CR 을 붙인다. 붙인 레이블은 입력이 바뀌어 그 문서가 CR 기록에서 빠져도 남으므로, 정합화가 마지막 단계에서 해당 레이블을 제거한다. 레이블 제거 대상은 Phase-1 이 적은 Tdoc 목록 Type 이 :CR 종류(`PHASE1_CR_TYPES` = `CR` · `draftCR` · `pCR`, Phase-1 의 `CR_TYPES`)가 아니고, 이번 입력의 CR 기록에도 팩 표지의 소속 행에도 없는 :Tdoc:CR 이다. Type 이 `other` 여도 입력의 CR 이면 둔다. 레이블은 정합화의 다른 가지치기가 `(cr:CR)` 로 잡으므로 그 뒤에 제거한다. 로그의 `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` 이 레이블 제거 건수다. RAN1 에서 레이블을 제거한 대상은 R1-2601731(`discussion`) 하나로, CR 서식이 없어 Phase-4 기록에서 빠진 문서다([step1_cr_parsing.md](step1_cr_parsing.md) 의 `no_cr_form` 주의).

### 배치 처리

500 건 단위 트랜잭션 (Phase-2/3 패턴 준수).

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/neo4j/01_load_cr_ontology.py` | CR 온톨로지 Neo4j 적재 |

## 실행 방법

```bash
# CR 온톨로지 Neo4j 적재
python3 scripts/tsg/RAN/formal/RAN1/phase-4/neo4j/01_load_cr_ontology.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-02 | 초기 적재 완료 (415 CRPack, 1,574 CR 확장) |
| 2026-02-02 | Cross-Spec 3종 관계 생성 |
| 2026-02-02 | Section↔CR 양방향 관계 생성 (572 Section) |
| 2026-02-02 | 동적 Spec 6개 노드 생성 |
| 2026-02-13 | CR 확장 1,574→1,592, Section↔CR 572→612 (Phase-0 .doc 재변환 + .DOCX 대문자 매칭) |
| 2026-02-20 | CR 확장 1,592→1,591 (CR Pack 문서 필터링), ensure_cr_labels() 안전망 추가 |
| 2026-03-20 | 최신 재파싱: CR 확장 1,591→1,942, Section 확장 695 (파서 개선 + 본문 필드 정규화). 당시 기준값 = 1,942 |
| 2026-06-12 | release 위계 일반화 fix 재파싱: 파일 레이어 기준값 CR 확장 1,942→2,022, Section 확장 695→1,519(release-키), CRPack 501→520. MODIFIES_SECTION은 선별적 sync로 라이브 반영(4,769→5,200, release-키 재지정 8+netnew 431, 대칭 보존). CR 노드 reasonForChange 전체 재반영은 비파괴 재로드 사안으로 별도 보류 |
| 2026-09-23 | CRPack 소속 규칙을 Spec §6 에 맞춰 재생성·재적재: CR 마다 소속 팩 하나(디렉토리 우선), hasCR = belongsToCRPack 의 역, Cover 행 오타 번호 무시, 소속 CR 0개 팩 35개 미생성. CRPack 501→485, BELONGS_TO_CR_PACK/HAS_CR 1,948→2,022, MODIFIES_SECTION 5,200→5,438, Section 확장 1,519→1,558. 중복 backfill CR 노드 44개 병합, reconcile 로 입력 밖 CRPack 34개 제거. CR 노드 reasonForChange 1,979 로 파일 레이어와 일치. CR 확장 Cypher 를 적재기 코드(`MERGE` · 세 속성)에 맞춤 |
| 2026-10-16 | TSG 회의 판정으로 팩을 고르는 Phase-4 재실행 뒤 RAN1 Neo4j(7687) 실측: CRPack 522 (모두 tsgMeeting 보유), BELONGS_TO_CR_PACK/HAS_CR 2,121 (표지에만 실리고 CR 시트의 그 팩 행에 없는 `R1-2505066` · `R1-2505067` 은 팩에 두지 않는다), MODIFIES_SECTION 6,141 (CR 1,962), Section 확장 1,621, 동적 Spec 7 |
| 2026-10-17 | CR 서식이 없는 문서를 기록에서 빼는 Phase-4 재실행(`no_cr_form`) 뒤 재적재: CR 확장 · BELONGS_TO_CR_PACK · HAS_CR 2,121→2,120 (RP-260581 의 `R1-2601731`, Phase-1 Type `discussion`). 정합화가 입력 밖 :CR 레이블을 제거해 그 노드는 :Tdoc 만 남는다. CRPack 522 · MODIFIES_SECTION 6,141 (CR 1,962) · Section 확장 1,621 · 동적 Spec 7 은 그대로 |
