# Step-2: Neo4j Loading

## 개요

JSON-LD 인스턴스(3,257개)를 **Phase-1 RAN3 KG (Neo4j, port 7689)**에 확장 적재한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | Resolution 노드 생성 | ✅ 완료 |
| 2-2 | **Summary(Moderator) 노드 생성** | ✅ 완료 (RAN3 고유) |
| 2-3 | Table 노드 생성 | ✅ 완료 |
| 2-3b | Figure 노드 생성 | ✅ 완료 |
| 2-4 | 관계 생성 (MADE_AT, PRESENTED_AT, RESOLUTION_BELONGS_TO, BELONGS_TO, REFERENCES, HAS_TABLE, CONTAINED_IN, **MODERATED_BY**) | ✅ 완료 (`HAS_FIGURE` · Figure 의 `CONTAINED_IN` 포함) |
| 2-5 | CQ 22개 Cypher 검증 | ✅ 22/22 PASS |

## 데이터 소스

| 파일 | 경로 | 인스턴스 수 |
|------|------|-------------|
| Agreements | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/resolutions_agreements.jsonld` | 2,028 |
| Conclusions | `resolutions_conclusions.jsonld` | 537 |
| Working Assumptions | `resolutions_working_assumptions.jsonld` | 357 |
| **Summaries** | **`summaries.jsonld`** | **309** |
| Tables | `tables.jsonld` | 24 |
| Figures | `figures.jsonld` | 2 |

## Neo4j 스키마 확장

### 신규 노드 라벨

| 라벨 | 속성 | 수 |
|------|------|-----|
| `Resolution:Agreement` | resolutionId, content, sequence, hasFFS, hasTBD, sessionContext, note | 2,028 |
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, sessionContext, note | 537 |
| `Resolution:WorkingAssumption` | resolutionId, content, sequence, sessionContext, note | 357 |
| **`Tdoc:Summary`** | **summaryId, summaryType** | **309** |
| `Table` | tableId, caption, tableNumber, filePath | 24 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 2 (둘 다 캡션 없는 그림 단위라 `caption` · `figureNumber` 가 없다) |

`Figure.filePath`는 대표 파일의 저장소 루트 기준 상대경로다. 같은 그림의 추가 미디어 부품과
그리기 XML은 선택 속성 `moreFilePaths`의 문자열 목록으로 적재한다. Step-1의 JSON
`more_file_paths`가 JSON-LD의 `moreFilePaths`로 전달되며, 추가 파일이 없으면 Neo4j에는 빈
목록을 저장한다. 기존 `figureId`와 대표 `filePath`는 유지한다.

### 신규 관계

| 관계 | 시작 | 끝 | 수 |
|------|------|-----|-----|
| `MADE_AT` | Resolution | Meeting | 2,922 |
| `PRESENTED_AT` | Summary | Meeting | 309 |
| `RESOLUTION_BELONGS_TO` | Resolution | AgendaItem | 2,922 |
| `BELONGS_TO` | Summary | AgendaItem | 309 |
| `REFERENCES` | Resolution | Tdoc | 329 |
| `HAS_TABLE` | Resolution | Table | 13 (JSON-LD `hasTable`, 결정 본문 블록 범위 안의 표) |
| `CONTAINED_IN` | Table | Meeting | 24 (14개 회의) |
| `HAS_FIGURE` | Resolution | Figure | 1 (JSON-LD `hasFigure`, 결정 본문 블록 범위 안의 그림. `AGR-126-12.3-001` → `FIG-126-001`) |
| `CONTAINED_IN` | Figure | Meeting | 2 (2개 회의) |
| **`MODERATED_BY`** | **Summary** | **Company** | **261** |

## 파이프라인

```
JSON-LD Instances (3,257)
        │
        ▼
┌─────────────────────────────────┐
│  1. Resolution Node 생성        │  UNWIND batch (500)
│     - Agreement (2,028)         │
│     - Conclusion (537)          │
│     - WorkingAssumption (357)   │
│                                 │
│  2. Summary Node 생성 (309)     │  ← RAN3 고유
│                                 │
│  3. Table Node 생성 (24)        │
│     Figure Node 생성 (2)        │
│                                 │
│  4. 관계 생성                   │
│     - MADE_AT (2,922)           │
│     - PRESENTED_AT (309)        │
│     - RESOLUTION_BELONGS_TO     │
│     - BELONGS_TO (309)          │
│     - REFERENCES (329)          │
│     - HAS_TABLE (13)            │
│     - HAS_FIGURE (1)            │
│     - CONTAINED_IN (26)         │
│     - MODERATED_BY (261)        │  ← RAN3 고유
└─────────────────────────────────┘
        │
        ▼
  Phase-1 RAN3 KG 확장 완료
  (bolt://localhost:7689)
```

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py` | JSON-LD → Neo4j 로더 |

### 실행 방법

```bash
# Neo4j RAN3 컨테이너 실행 확인
docker ps | grep neo4j-tdoc-ran3

# 로더 실행
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py
```

## Phase-1 연동 참조

### Meeting 매칭

Meeting 연결에는 JSON-LD의 `madeAt`(Resolution), `presentedAt`(Summary), `containedIn`(Table·Figure) 값을 사용하며, Phase-1 Meeting 노드의 `id`와 그대로 대조합니다(`MATCH (m:Meeting {id: ...})`). 이 로더는 Meeting 노드를 만들지 않으므로, 같은 `id` 의 Meeting 이 없으면 간선 없이 넘어간다:
- `AGR-124-8.1-001` → `MADE_AT` → Meeting `{id: "tdoc:meeting/RAN3_124"}`

### bis 미팅 정규화

Phase-1과 동일한 bis 표기 사용:
- `RAN3#91bis`, `RAN3#95bis` (소문자 정규화)
- `RAN3#114bis-e`, `RAN3#121-bis` 등

### Company 매칭

Summary → Company(`MODERATED_BY`) 연결은 Phase-1이 만든 Company 노드에만 붙이며, 회사 노드를 만들지 않는다:
- `canonical_company_reference(..., allow_joint=True)`로 선언된 별칭을 조회하고 Phase-1 회사 URI 형식으로 정규화한다. 공동 사회자의 URI 목록은 개별 회사로 처리한다.
- 정규화한 URI와 같은 `Company.id`를 가진 후보가 정확히 하나일 때 간선을 만든다.
- `[MODERATED_BY]` 출력의 `matched`·`miss`·`ambiguous`·`no_summary`로 처리 결과를 확인한다.

## cleanup 로직

재실행 시 stale 노드 자동 삭제 (`cleanup_stale_nodes` 함수):
- JSON-LD에 없는 기존 Resolution/Summary/Table/Figure 노드 DETACH DELETE

재실행 시 JSON-LD 가 더 이상 선언하지 않는 **간선**도 제거한다(`reclaim_stale_edges` 함수).
노드 정리는 입력에서 사라진 식별자만 확인한다. 결정 신원(`AGR-112-7.2-001`)은 의제와 순번으로 짓기 때문에, 파서가 결정을 하나 더 읽거나 덜 읽으면 같은 신원이 다른 결정을 가리키게 되고 노드는 새 내용으로 덮이지만 옛 결정의 `REFERENCES` 등과 Summary 의 `MODERATED_BY` 는 `MERGE` 가 지우지 않아 곁에 남는다.

- 이 적재기가 쓰는 관계는 `MERGE` 할 때마다 이번 실행의 표식(`_run`)을 받는다.
- 모두 붙인 뒤 `OWNED_EDGES` 에 적힌 (출발 라벨, 관계) 중 표식이 다른 간선을 지운다. 붙일지 말지의 규칙을 다시 쓰지 않으므로 두 규칙이 어긋날 자리가 없다.
- 제거는 backfill AgendaItem 고아 정리보다 먼저 돈다 — 옛 간선이 빠진 뒤에야 고아가 된 AgendaItem 이 보인다.
- 로더는 인자 없이 JSON-LD 전체를 적재하므로 한 번의 실행이 선언 전체다. 일부만 싣는 호출을 새로 만들면 이 전제가 깨진다.
- 제거 대상: Resolution → `MADE_AT` · `RESOLUTION_BELONGS_TO` · `REFERENCES` · `HAS_TABLE` · `HAS_FIGURE`, Table → `CONTAINED_IN`, Figure → `CONTAINED_IN`, Summary → `PRESENTED_AT` · `BELONGS_TO` · `MODERATED_BY`. 과거 Summary 관계명인 `MADE_AT`·`RESOLUTION_BELONGS_TO`도 정리 대상에 포함해 재적재 후 남은 이전 관계를 제거합니다.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | Neo4j 로더 최초 실행 완료 |
| 2026-04-06 | 2,147 노드 + 9,896 관계 생성 |
