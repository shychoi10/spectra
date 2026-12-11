# Step 2: Database 구축

## 개요

Step-1 에서 만든 RAN3 Phase-1 JSON-LD 인스턴스를 Neo4j 에 적재한다.

## 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| 컨테이너 | `neo4j-tdoc-ran3` |
| HTTP 포트 | 7476 |
| Bolt 포트 | 7689 (`bolt://localhost:7689`) |
| 힙 메모리 | 2~4 GB |

설정의 정본은 `scripts/tsg/RAN/formal/RAN3/phase-1/neo4j/docker-compose.yml` 이다.

## 적재 결과

아래 수는 RAN3 Neo4j 에서 센 값이다. 같은 DB 에 Phase-2~5 적재와 Phase-10/11 증분 적재가 쌓이므로 Phase-1 만의 값이 아니다. Phase-1 JSON-LD 의 수는 [step1_ontology.md](step1_ontology.md) 와 README 「주요 수치」에 있다.

| 항목 | 값 |
|------|-----|
| 노드 수 | 152,221 |
| 관계 수 | 791,453 |

### Phase-1 노드 수 by label

| Label | 수 | 비고 |
|-------|-----|------|
| Tdoc | 60,877 | 번호가 있는 노드 60,568 + 번호가 없는 Summary 노드 309 |
| AgendaItem | 4,223 | JSON-LD 4,200 |
| Contact | 425 | |
| WorkItem | 570 | |
| Company | 188 | |
| WorkingGroup | 242 | |
| Spec | 255 | JSON-LD 129 |
| Meeting | 60 | |
| Release | 14 | JSON-LD 13 |

번호가 있는 Tdoc 60,568건은 JSON-LD 60,566건보다 2건 많다. 늘어난 2건은 JSON-LD 에 없고 `_createdBy` 가 `phase-6-backfill` 인 노드다(`R3-172034` · `R3-172035`). 이 밖에 `Tdoc` 레이블 없이 `CR` 레이블만 단 `phase-4-backfill` 노드가 24건 있다. JSON-LD 보다 많은 다른 레이블의 수도 뒤 Phase 의 적재가 더한 것이다.

### Phase-1 관계 수 by type

| 관계 타입 | 수 | 비고 |
|----------|------|------|
| SUBMITTED_BY | 114,596 | |
| PRESENTED_AT | 60,568 | 번호가 있는 Tdoc 60,568건에 하나씩. `phase-4-backfill` CR 노드에는 없다 |
| BELONGS_TO | 60,566 | JSON-LD 에 없는 Tdoc 2건에는 없다 |
| HAS_CONTACT | 54,747 | |
| RELATED_TO | 52,767 | |
| TARGET_RELEASE | 51,035 | |
| MODIFIES | 23,993 | |
| IS_REVISION_OF | 15,543 | |
| REVISED_TO | 15,543 | |
| SENT_TO | 7,128 | |
| CC_TO | 4,651 | |
| ORIGINATED_FROM | 2,039 | |
| REPLY_TO | 1,138 | |
| REPLY_IN | 1,138 | |
| ORIGINAL_LS | 1 | |

### 다중값 관계 처리

적재기는 `revisedTo` · `replyTo` 를 다중값으로 처리한다(`CASE WHEN ... IS :: LIST<ANY>` + `UNWIND`).

| 관계 | 다중 관계 TDoc 수 |
|------|-----------------|
| REVISED_TO | 138건 |
| REPLY_TO | 49건 |

### 필수 관계 검증

| 관계 | 누락 | 까닭 |
|------|------|------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 2 | JSON-LD 에 없는 Tdoc 2건 |
| HAS_CONTACT | 5,821 | JSON-LD 에서 `hasContact` 가 빈 TDoc 5,808건 + 없는 Contact 만 가리키는 TDoc 11건 + JSON-LD 에 없는 Tdoc 2건 |
| MODIFIES (CR) | 35 | Spec 칸이 빈 pCR 35건 |

`modifies` 는 Spec 이 `0..*` 로 두므로 Spec 칸이 빈 pCR 에 관계가 없는 것은 Spec 과 맞다.

## 실행 방법

```bash
# Neo4j 기동
cd scripts/tsg/RAN/formal/RAN3/phase-1/neo4j && docker compose --env-file ../../../../../../../.env up -d

# KG 적재 (앞 줄의 cd 로 이미 neo4j/ 안에 있다. 적재기는 저장소 루트를 스스로 찾는다)
python3 01_load_kg.py
```

## CQ 검증

RAN3 에서 CQ 검증은 Step-3 이 맡는다. 결과와 카테고리별 내역은
[step3_query-interface.md](step3_query-interface.md) §검증 결과 하나에만 둔다 —
여기에 두 벌로 적지 않는다.
