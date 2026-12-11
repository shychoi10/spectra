# Step-2: Database Construction

## 개요

Step-1에서 생성한 RAN2 TDoc Ontology 인스턴스를 Neo4j에 적재하고 CQ 25개를 Cypher 쿼리로 검증한다.

## Stage 구조

| Stage | 내용 | 산출물 | 상태 |
|-------|------|--------|------|
| 2-1: Neo4j 적재 (Cypher) | APOC + 직접 Cypher | 노드 · 관계 수는 README 「주요 수치」 | ✅ 완료 |
| 2-2: CQ 25개 Cypher 검증 | 25개 CQ 데이터셋 실행 | 25 PASS / 0 NO_DATA / 0 FAIL | ✅ 완료 |

---

## Stage 2-1: Neo4j 적재 ✅

### 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| 컨테이너 | `neo4j-tdoc-ran2` |
| HTTP 포트 | 7475 |
| Bolt 포트 | 7688 |
| 힙 메모리 | 2~4 GB |

### 결과

로더는 첫 쓰기 질의 전에 `companies.jsonld`의 ID를 READ 세션으로 확인하고,
중복·누락 없이 비어 있지 않은 문자열 목록을 요구한다. 고아 Company 삭제는
노드 속성과 관계를 담은 감사 기록을 공용 원자적 파일 쓰기로 게시한 뒤 진행한다.
감사 기록은 flush와 단일 파일 교체를 거쳐 게시하며, 게시 처리에서 전달된 오류·중단은
삭제 전에 전파한다.

아래 수는 RAN2 Neo4j 에서 센 값이다. 같은 DB 에 Phase-2~5 적재와 Phase-10/11 증분 적재가 쌓이므로 Phase-1 만의 값이 아니다. Phase-1 JSON-LD 의 수는 README 「주요 수치」에 있다.

| 항목 | 값 |
|------|-----|
| 노드 수 | 305,431 |
| 관계 수 | 1,690,690 |

### Phase-1 노드 수 by label

| Label | 수 |
|-------|-----|
| Tdoc | 124,292 |
| AgendaItem | 9,195 |
| Contact | 1,817 |
| WorkItem | 779 |
| Company | 279 |
| WorkingGroup | 142 |
| Spec | 192 |
| Meeting | 61 |
| Release | 15 |

Tdoc 은 JSON-LD 보다 21건 많다. 늘어난 21건은 JSON-LD 에 없고 `_createdBy` 가 `phase-6-backfill` 인 노드다. 번호 끝에 마침표나 보이지 않는 문자(U+200E)가 붙은 노드는 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` 가 지웠고, 다른 WG 의 번호인 `R1-1810002`(RAN2#103 폴더에 든 RAN1 문서의 사본)도 지웠다(다시 생기는지는 `scripts/common/data-integrity/check_tdoc_number_issuer.py` 가 본다). 남은 21건은 모두 번호 규칙의 고정점이다(검사 `scripts/common/data-integrity/check_kg_tdoc_identity.py`).

### Phase-1 관계 수 by type

| 관계 타입 | 수 | 비고 |
|----------|------|------|
| SUBMITTED_BY | 165,838 | |
| PRESENTED_AT | 124,292 | Tdoc 마다 하나 |
| BELONGS_TO | 124,271 | JSON-LD 에 없는 Tdoc 21건에는 없다 |
| HAS_CONTACT | 124,271 | JSON-LD 에 없는 Tdoc 21건에는 없다 |
| RELATED_TO | 110,434 | |
| TARGET_RELEASE | 105,781 | |
| MODIFIES | 35,952 | |
| IS_REVISION_OF | 21,492 | |
| REVISED_TO | 21,492 | |
| SENT_TO | 12,150 | |
| CC_TO | 6,857 | |
| ORIGINATED_FROM | 4,653 | |
| REPLY_TO | 2,248 | |
| REPLY_IN | 2,248 | |
| ORIGINAL_LS | 3 | |

### 다중값 관계 처리

RAN2 로더는 revisedTo/replyTo를 다중값으로 처리한다 (`CASE WHEN ... IS :: LIST<ANY>` + `UNWIND`).

| 관계 | 다중 관계 TDoc 수 |
|------|-----------------|
| REVISED_TO | 367건 |
| REPLY_TO | 66건 |

### 필수 관계 검증

| 관계 | 누락 | 까닭 |
|------|------|------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 21 | JSON-LD 에 없는 Tdoc 21건 |
| HAS_CONTACT | 21 | JSON-LD 에 없는 Tdoc 21건 |
| MODIFIES (CR) | 1 | pCR `R2-161663` 은 Spec 칸이 비어 있다 |

---

## Stage 2-2: CQ 25개 Cypher 검증 ✅

검증기는 READ 세션에서 얻은 결과 행을 공용 CQ guard에 전달하여 선언된
`nonzero_columns`·`nonnull_columns` 계약을 함께 판정한다. 세션 실행 중 오류·중단에도
드라이버를 정리하고, 완성된 결과 JSON을 공용 원자적 쓰기로 게시한다.

### 검증 결과

| 구분 | 개수 |
|------|------|
| ✅ PASS | 25 |
| ⚠️ NO_DATA | 0 |
| ❌ FAIL | 0 |

> 이전 판의 "PASS 24 + NO_DATA 1 (CQ4-3)" 표기는 CQ 수정 전 상태다. 현재 데이터셋
> (`dataset_hash c48dee911442ec9d`)의 실측은 25 PASS 이며, 정본은
> `logs/tsg/RAN/formal/RAN2/phase-1/cq_cypher_results.json` 이다.

**평균 쿼리 시간**: Phase-1 수준 (수백ms 이내)

### CQ 데이터셋

- 위치: `logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json`
- 25개 CQ, RAN2 실데이터 기반 테스트 값 사용

### CQ 카테고리별 결과

분류는 데이터셋이 선언한 `category` 를 그대로 쓴다.

| 카테고리 | CQ | CQ 수 | 결과 |
|----------|-----|--------|------|
| CQ1_Tdoc기본검색 | CQ1-1 ~ CQ1-9 | 9 | 9/9 PASS |
| CQ2_Tdoc관계추적 | CQ2-1 ~ CQ2-7 | 7 | 7/7 PASS |
| CQ3_회사분석 | CQ3-1 ~ CQ3-6 | 6 | 6/6 PASS |
| CQ4_회의히스토리 | CQ4-1 ~ CQ4-3 | 3 | 3/3 PASS |

---

## 환경 설정

### Docker Compose

발췌다. 전체는 `scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/docker-compose.yml` 이다.

```yaml
services:
  neo4j-ran2:
    image: neo4j:5.26.0
    container_name: neo4j-tdoc-ran2
    ports:
      - "7475:7474"   # HTTP
      - "7688:7687"   # Bolt
    environment:
      - NEO4J_PLUGINS=["apoc"]
      - NEO4J_server_memory_heap_max__size=4G
    volumes:
      - neo4j-data-ran2:/data
      - neo4j-logs-ran2:/logs
      - ../../../../../../../ontology/output/tsg/RAN/formal/instances/phase-1/RAN2:/import/output/instances/phase-1/RAN2:ro
```

## 실행 방법

```bash
# 컨테이너 시작
cd scripts/tsg/RAN/formal/RAN2/phase-1/neo4j
docker compose --env-file ../../../../../../../.env up -d

# 데이터 적재 (앞의 cd 로 이미 neo4j/ 안에 있다. 적재기는 저장소 루트를 스스로 찾는다)
python3 01_load_kg.py

# 종료
docker compose --env-file ../../../../../../../.env down -t 60
```

## 파일 구조

```
scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/
├── docker-compose.yml          # Neo4j 환경 (포트 7475/7688)
└── 01_load_kg.py               # Cypher 적재 스크립트

logs/tsg/RAN/formal/RAN2/phase-1/
├── cq_test_dataset.json        # CQ 25개 데이터셋
└── cq_cypher_results.json      # CQ Cypher 검증 결과 (Stage 2-2 근거)
```

---

## 관련 문서

- [Phase-1 Overview](README.md)
- [Step-1: Ontology 구축](step1_ontology.md)
