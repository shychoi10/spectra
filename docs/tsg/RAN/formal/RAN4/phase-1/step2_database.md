# Step-2: Database 구축

## 개요

Step-1 에서 만든 RAN4 Phase-1 JSON-LD 인스턴스를 Neo4j 에 적재한다.

## 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| 컨테이너 | `neo4j-tdoc-ran4` |
| HTTP 포트 | 7477 |
| Bolt 포트 | 7690 (`bolt://localhost:7690`) |
| 인증 | `neo4j` / 저장소 루트 `.env` 의 `NEO4J_PASSWORD` |
| 데이터 볼륨 | `neo4j-ran4_neo4j-ran4-data` (compose 선언 이름 `neo4j-ran4-data`) |

설정의 정본은 `scripts/tsg/RAN/formal/RAN4/phase-1/neo4j/docker-compose.yml` 이다. 힙 메모리는 따로 정하지 않아 Neo4j 기본값을 쓴다.

## 적재 방식

`neo4j/01_load_kg.py` 가 JSON-LD 9개를 Cypher `MERGE` 로 적재한다. 파일은 컨테이너에 읽기 전용으로 마운트한 출력 폴더에서 `apoc.load.json` 으로 읽는다(`JSONLD_BASE`). 노드 레이블은 `Tdoc` · `Meeting` · `AgendaItem` · `WorkItem` · `Contact` · `Spec` · `Company` · `WorkingGroup` · `Release` 이고, JSON-LD 의 `@type` 이 `tdoc:CR` 이면 `CR`, `tdoc:LS` 이면 `LS` 레이블을 함께 단다.

## 적재 결과

아래 수는 기존 검토에서 RAN4 Neo4j를 조회한 스냅샷이다. 같은 DB 에 Phase-2~5 적재와 Phase-10/11 증분 적재가 쌓이므로 Phase-1 만의 값이 아니다. Phase-1 JSON-LD 의 수는 [step1_ontology.md](step1_ontology.md) 와 README 「주요 수치」에 있다.

| 항목 | 값 |
|------|-----|
| 노드 수 | 507,705 |
| 관계 수 | 3,129,918 |

### Phase-1 노드 수 by label

| Label | 수 | 비고 |
|-------|-----|------|
| Tdoc | 174,742 | JSON-LD 174,739 |
| AgendaItem | 20,693 | JSON-LD 20,680 |
| Contact | 887 | |
| WorkItem | 1,284 | |
| Company | 302 | JSON-LD 301 |
| WorkingGroup | 262 | |
| Spec | 501 | JSON-LD 334 |
| Meeting | 61 | |
| Release | 14 | |

Tdoc 이 JSON-LD 보다 3건 많다. 늘어난 3건은 JSON-LD 에 없고 `_createdBy` 가 `phase-6-backfill` 인 노드다. Phase-6 이 VectorDB 에는 있으나 KG 에 없던 TDoc 을 노드로 만든 것이고, 그 스크립트는 지금 저장소에 없다([orphan_detection_guide.md](../../../../build/process/orphan_detection_guide.md) 패턴 A). 3건은 `R4-168898` · `R4-2107370` · `R4-2203353` 이다. 번호가 정규화되지 않은 채 적재되어 정규 번호 노드와 함께 존재하던 `R4‑2114488`(U+2011 하이픈) · `R4-1913478.` · `R4-2103133x` · `R4-166772` 뒤에 제목이 붙은 값의 4건은 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` 가 지웠고, 이런 노드가 다시 생기는지는 `scripts/common/data-integrity/check_kg_tdoc_identity.py` 가 본다. 이 밖에 `Tdoc` 레이블 없이 `CR` 레이블만 단 `phase-4-backfill` 노드가 4건(`R4-1801044` · `R4-1801083` · `R4-1808635` · `R4-1809527`) 있다. JSON-LD 보다 많은 다른 레이블의 수도 뒤 Phase 의 적재가 더한 것이다.

`Company` 302개 가운데 `UE RF`(`tdoc:company/UE_RF`) 1개는 지금 JSON-LD 에 없다.

### Phase-1 관계 수 by type

| 관계 타입 | 수 | 비고 |
|----------|------|------|
| SUBMITTED_BY | 222,574 | |
| PRESENTED_AT | 174,742 | Tdoc 마다 하나 |
| BELONGS_TO | 174,726 | |
| HAS_CONTACT | 172,435 | |
| RELATED_TO | 134,952 | |
| TARGET_RELEASE | 124,822 | |
| MODIFIES | 76,504 | |
| IS_REVISION_OF | 23,377 | |
| REVISED_TO | 23,377 | |
| SENT_TO | 6,230 | |
| CC_TO | 2,307 | |
| ORIGINATED_FROM | 1,215 | |
| REPLY_TO | 536 | |
| REPLY_IN | 536 | |
| ORIGINAL_LS | 9 | |

### 다중값 관계 처리

적재기는 `revisedTo` · `replyTo` 를 다중값으로 처리한다(`CASE WHEN ... IS :: LIST<ANY>` + `UNWIND`).

| 관계 | 다중 관계 TDoc 수 |
|------|-----------------|
| REVISED_TO | 31건 |
| REPLY_TO | 10건 |

### 필수 관계 검증

| 관계 | 누락 | 까닭 |
|------|------|------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 16 | JSON-LD 에서 안건이 빈 TDoc 13건 + JSON-LD 에 없는 Tdoc 3건 |
| HAS_CONTACT | 2,307 | JSON-LD 에서 `hasContact` 가 빈 TDoc 2,304건 + JSON-LD 에 없는 Tdoc 3건 |
| MODIFIES (CR) | 1,402 | JSON-LD 에서 `modifies` 가 빈 CR 901건(CR 504 · pCR 347 · draftCR 50) + JSON-LD 에서 type 이 `other` 인데 Phase-4 적재기(`ensure_cr_labels`)가 CR 레이블을 단 TDoc 501건 |

`modifies` 는 Spec 이 `0..*` 로 두므로 Spec 칸이 빈 CR 에 관계가 없는 것은 Spec 과 맞다.

## 실행 방법

```bash
# Neo4j 기동
cd scripts/tsg/RAN/formal/RAN4/phase-1/neo4j && docker compose --env-file ../../../../../../../.env up -d

# KG 적재 (앞 줄의 cd 로 이미 neo4j/ 안에 있다. 적재기는 저장소 루트를 스스로 찾는다)
python3 01_load_kg.py
```

## CQ 검증

CQ 검증은 Step-3 이 맡는다. 결과는 [step3_query-interface.md](step3_query-interface.md) 에 있다.
