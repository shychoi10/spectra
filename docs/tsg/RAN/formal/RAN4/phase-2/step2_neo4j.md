# Step-2: Neo4j Loading

## 개요

JSON-LD 인스턴스(6,369개)를 **Phase-1 RAN4 KG (Neo4j, port 7690)**에 확장 적재한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | Resolution 노드 생성 | ✅ 완료 |
| 2-2 | Table 노드 생성 | ✅ 완료 |
| 2-2b | Figure · Chart 노드 생성 | 기존 적재 수는 아래 데이터 소스 표 참조 |
| 2-3 | 관계 생성 (MADE_AT, RESOLUTION_BELONGS_TO, REFERENCES, HAS_TABLE, CONTAINED_IN) | ✅ 완료 |
| 2-4 | CQ 18개 Cypher 검증 | ✅ 18/18 PASS |

## 데이터 소스

| 파일 | 경로 | 인스턴스 수 |
|------|------|-------------|
| Agreements | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/resolutions_agreements.jsonld` | 4,361 |
| Conclusions | `resolutions_conclusions.jsonld` | 98 |
| Working Assumptions | `resolutions_working_assumptions.jsonld` | 4 |
| Tables | `tables.jsonld` | 1,487 |
| Figures | `figures.jsonld` | 403 |
| Charts | `charts.jsonld` | 16 |

## Neo4j 스키마 확장

### 신규 노드 라벨

| 라벨 | 속성 | 수 |
|------|------|-----|
| `Resolution:Agreement` | resolutionId, content, sequence, hasFFS, hasTBD, sessionContext, note | 4,361 |
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, sessionContext, note | 98 |
| `Resolution:WorkingAssumption` | resolutionId, content, sequence, sessionContext, note | 4 |
| `Table` | tableId, caption, tableNumber, filePath, equations (수식이 든 표 15개에만) | 1,487 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 403 |
| `Chart` | chartId, caption, chartNumber, filePath | 16 |

`Figure.filePath`는 대표 파일의 저장소 루트 기준 상대경로다. 같은 그림의 추가 미디어 부품과
그리기 XML은 선택 속성 `moreFilePaths`의 문자열 목록으로 적재한다. Step-1의 JSON
`more_file_paths`가 JSON-LD의 `moreFilePaths`로 전달되며, 추가 파일이 없으면 Neo4j에는 빈
목록을 저장한다. 기존 `figureId`와 대표 `filePath`는 유지한다.

### 신규 관계

| 관계 | 시작 | 끝 | 수 |
|------|------|-----|-----|
| `MADE_AT` | Resolution | Meeting | 4,463 |
| `RESOLUTION_BELONGS_TO` | Resolution | AgendaItem | 4,463 |
| `REFERENCES` | Resolution | Tdoc | 139 |
| `HAS_TABLE` | Resolution | Table | 180 (JSON-LD `hasTable`, 결정 본문 블록 범위 안의 표) |
| `CONTAINED_IN` | Table | Meeting | 1,487 |
| `CONTAINED_IN` | Figure | Meeting | 403 |
| `CONTAINED_IN` | Chart | Meeting | 16 |
| `HAS_FIGURE` | Resolution | Figure | 73 (그림 63, 결정 24) |
| `HAS_CHART` | Resolution | Chart | 0 (결정 본문 블록 범위 안에 차트가 없다) |

## 파이프라인

```
JSON-LD Instances (6,369 = Agreement 4,361 + Conclusion 98 + WA 4 + Table 1,487 + Figure 403 + Chart 16)
        │
        ▼
┌─────────────────────────────────┐
│  1. Resolution Node 생성        │  UNWIND batch (500)
│     - Agreement (4,361)         │
│     - Conclusion (98)           │
│     - WorkingAssumption (4)     │
│                                 │
│  2. Table Node 생성 (1,487)     │
│  2b. Figure Node 생성 (403)     │
│  2c. Chart Node 생성 (16)       │
│                                 │
│  3. 관계 생성                   │
│     - MADE_AT (4,463)           │
│     - RESOLUTION_BELONGS_TO     │
│     - REFERENCES (139)          │
│     - HAS_TABLE                 │
│     - CONTAINED_IN Table (1,487)│
│     - CONTAINED_IN Figure (403) │
│     - CONTAINED_IN Chart (16)   │
│     - HAS_FIGURE · HAS_CHART    │
└─────────────────────────────────┘
        │
        ▼
  Phase-1 RAN4 KG 확장 완료
  (bolt://localhost:7690)
```

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py` | JSON-LD → Neo4j 로더 |

### 실행 방법

```bash
# Neo4j RAN4 컨테이너 실행 확인
docker ps | grep neo4j-tdoc-ran4

# 로더 실행
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py
```

## Phase-1 연동 참조

### Meeting.id 매칭

Resolution → Meeting 연결은 JSON-LD `madeAt` 값을 Phase-1 이 지은 Meeting 노드의 `id` 와 맞춰 `MATCH` 만 한다(Meeting 을 새로 만들지 않고, 못 찾으면 미스로 남는다). Table/Figure/Chart → Meeting 의 `CONTAINED_IN` 도 `containedIn` 값을 같은 `id` 로 찾는다:
- `madeAt` = `tdoc:meeting/RAN4_100` → `MADE_AT` → Meeting `{id: "tdoc:meeting/RAN4_100"}`

### bis 미팅 소문자 정규화

Phase-1과 동일한 bis 표기 사용 (Bis → bis 정규화):
- `RAN4#78bis` (파일명 78Bis → 소문자 정규화)
- `RAN4#98bis` (소문자 bis)
- `RAN4#101-bis` (하이픈)

## cleanup 로직

재실행 시 stale 노드 자동 삭제 (`cleanup_stale_nodes` 함수):
- JSON-LD에 없는 기존 Agreement/Conclusion/WorkingAssumption/Table/Figure/Chart 노드 DETACH DELETE

재실행 시 JSON-LD 가 더 이상 선언하지 않는 **간선**도 제거한다(`reclaim_stale_edges` 함수).
노드 정리는 입력에서 사라진 식별자만 확인한다. 결정 신원(`AGR-112-7.2-001`)은 의제와 순번으로 짓기 때문에, 파서가 결정을 하나 더 읽거나 덜 읽으면 같은 신원이 다른 결정을 가리키게 되고 노드는 새 내용으로 덮이지만 옛 결정의 `REFERENCES` 등은 `MERGE` 가 지우지 않아 곁에 남는다.

- 이 적재기가 쓰는 관계는 `MERGE` 할 때마다 이번 실행의 표식(`_run`)을 받는다.
- 모두 붙인 뒤 `OWNED_EDGES` 에 적힌 (출발 라벨, 관계) 중 표식이 다른 간선을 지운다. 붙일지 말지의 규칙을 다시 쓰지 않으므로 두 규칙이 어긋날 자리가 없다.
- 제거는 backfill AgendaItem 고아 정리보다 먼저 돈다 — 옛 간선이 빠진 뒤에야 고아가 된 AgendaItem 이 보인다.
- 로더는 인자 없이 JSON-LD 전체를 적재하므로 한 번의 실행이 선언 전체다. 일부만 싣는 호출을 새로 만들면 이 전제가 깨진다.
- 제거 대상: Resolution → `MADE_AT` · `RESOLUTION_BELONGS_TO` · `REFERENCES` · `HAS_TABLE` · `HAS_FIGURE` · `HAS_CHART`, Table · Figure · Chart → `CONTAINED_IN`.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-09 | Neo4j 로더 최초 실행 완료 |
| 2026-04-09 | 3,373 노드 + 12,430 관계 생성 |
