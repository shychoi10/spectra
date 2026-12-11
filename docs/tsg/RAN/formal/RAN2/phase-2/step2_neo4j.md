# Step-2: Neo4j Loading

## 개요

JSON-LD 인스턴스를 Neo4j에 적재하고 Phase-1 데이터와 관계를 생성한다. Resolution, Figure, Table 3종류의 노드를 Phase-1 DB(bolt://localhost:7688)에 확장 적재한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | Resolution 노드 적재 | ✅ 완료 |
| 2-2 | Table 노드 적재 | ✅ 완료 |
| 2-3 | 관계 생성 | ✅ 완료 |
| 2-4 | Figure 노드 · `HAS_FIGURE` · Figure `CONTAINED_IN` 적재 | ✅ 완료 |

## 노드

| 노드 | 수량 |
|------|------|
| Resolution (총계) | 5,371 |
| - Agreement | 5,026 |
| - Conclusion | 23 |
| - WorkingAssumption | 322 |
| Table | 57 |
| Figure | 71 |

### Resolution 속성 (Spec §3.1)

| 속성 | 타입 | 설명 |
|------|------|------|
| `resolutionId` | String | 고유 식별자 (예: AGR-117-8.11-001) |
| `content` | String | 본문. 수식 자리는 `[EQUATION]` (검색용) |
| `contentWithEquations` | String | 본문 (OMML 은 `$LaTeX$`, 수식 OLE 는 그 글). 수식이 든 결정에만 (답변 생성용) |
| `sequence` | Integer | 같은 Agenda 내 순서 |
| `sessionContext` | String | 세션 정보 |
| `note` | String | 부가 설명 |
| `hasFFS` / `hasTBD` | Boolean | Agreement의 FFS/TBD 표지. 현행 생성기는 WA에 이 속성을 내보내지 않으므로 WA는 적재기 기본값 false |
| `hasConsensus` | Boolean | Conclusion: 합의 여부 |

### Table 속성

| 속성 | 타입 | 설명 |
|------|------|------|
| `tableId` | String | 고유 식별자 |
| `caption` | String | 표 캡션 (JSON-LD 에 값이 있는 표만 채워진다) |
| `tableNumber` | String | 표 번호 (JSON-LD 에 값이 있는 표만 채워진다, 지금 57개 가운데 11개) |
| `filePath` | String | 표를 저장한 파일의 저장소 루트 기준 상대경로 |
| `equations` | List[String] | 표 칸 안 수식의 LaTeX 목록. 수식이 든 표에만 있다(117-e 표 2개, 10식 · 8식) |

> 주의: `equations` 를 노드 속성에서 빼도 노드 · 간선 수 검증은 통과한다. 표 수식은 JSON-LD tables 의 `equations` 수와 그래프 `Table.equations` 수를 맞대어 확인한다(지금 둘 다 표 2개 · 18식).

### Figure 속성

| 속성 | 타입 | 설명 |
|------|------|------|
| `figureId` | String | 고유 식별자 (`FIG-{meeting}-{seq}`) |
| `caption` | String | 그림 캡션 (`Figure N:` 제목이 있는 그림만) |
| `filePath` | String | 대표 파일의 저장소 루트 기준 상대경로 |
| `moreFilePaths` | List[String] | 같은 그림의 추가 미디어 부품·그리기 XML 경로. 추가 파일이 없으면 빈 목록 |
| `figureNumber` | String | 원본 그림 번호 (예: `Figure 2`) |

Step-1의 JSON `more_file_paths`가 JSON-LD의 `moreFilePaths`로 전달된다. 추가 파일 경로도
같은 Figure 노드에 저장하며, 기존 `figureId`와 대표 `filePath`는 유지한다.

## 관계

| 관계 | 방향 | 수량 | 설명 |
|------|------|------|------|
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 5,356 | Resolution이 속한 Agenda (UNKNOWN 15건 제외). meetingNumber 복합키 사용 |
| `MADE_AT` | Resolution → Meeting | 5,371 | Resolution이 생성된 회의 (회의 둘 이상에 이어진 결정 0) |
| `REFERENCES` | Resolution → Tdoc | 1,023 | Resolution이 참조한 Tdoc (JSON-LD `references` 1,024 가운데 Phase-1 Tdoc 에 없는 R2-1801646 1건 제외) |
| `CONTAINED_IN` | Table → Meeting | 57 | Table이 포함된 회의 |
| `CONTAINED_IN` | Figure → Meeting | 71 | Figure가 포함된 회의 (19개 회의) |
| `HAS_FIGURE` | Resolution → Figure | 15 | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 그림(JSON-LD `hasFigure`, `step1_parsing.md` 의 「주의」). 그림 15개가 결정 7개에 이어지고, 그림 71개 가운데 나머지 56개는 결정 본문 밖에 있다 |
| `HAS_TABLE` | Resolution → Table | 5 | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표(JSON-LD `hasTable`). 표 57개 가운데 나머지는 결정 본문 밖에 있다 |

### MADE_AT 수량 참고

MADE_AT 은 JSON-LD 의 `madeAt`(Phase-1 `Meeting.id` 와 같은 형식, `-e` 표기 포함)을 그대로 `MATCH (m:Meeting {id: ...})` 로 찾는다. 결정 하나는 회의 하나에만 이어지고, 적재기는 회의 노드를 만들지 않으므로 Phase-1 에 없는 회의를 가리키는 결정은 MADE_AT 없이 남는다.

### 미정의 관계

데이터 0건 또는 무의미한 규모로 인해 RAN2에서는 아래 관계를 정의하지 않는다.

| 관계 | 제외 이유 |
|------|----------|
| `PRESENTED_AT` (Summary) | Summary/SessionNotes 클래스 없음 |
| `MODERATED_BY` | Moderator 데이터 없음 |
| `CHAIRED_BY` | Ad-hoc Chair 데이터 없음 |
| `HAS_CHART` | Chart 제외 |

### RAN2 규모 요약

| 항목 | RAN2 |
|------|------|
| Resolution (총계) | 5,371 |
| - Agreement | 5,026 |
| - Conclusion | 23 |
| - WorkingAssumption | 322 |
| Table | 57 |
| Figure | 71 |
| REFERENCES | 1,023 |
| MADE_AT | 5,371 |

## 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| 컨테이너 | `neo4j-tdoc-ran2` |
| Bolt 포트 | 7688 (Phase-1 DB 확장) |
| HTTP 포트 | 7475 |
| Python | 당시 기록은 3.11 이상입니다. 현재 설치기의 기준은 Python 3.10입니다. |
| Neo4j Python Driver | 5.x |

## 적재 순서

```text
Phase-1 DB (Meeting, AgendaItem, Tdoc, Company, Spec, CR, WorkItem, Release)
  │
  ├─ [2-1] Resolution 노드 생성 (Agreement / Conclusion / WorkingAssumption)
  │        └─ MADE_AT → Meeting (`Meeting.id` 그대로 매칭)
  │        └─ RESOLUTION_BELONGS_TO → AgendaItem (agendaNumber + meetingNumber)
  │        └─ REFERENCES → Tdoc (tdocNumber 매칭)
  │
  ├─ [2-2] Table 노드 생성
  │        └─ CONTAINED_IN → Meeting (`Meeting.id` 그대로 매칭)
  │
  └─ [2-4] Figure 노드 생성
           └─ CONTAINED_IN → Meeting (`Meeting.id` 그대로 매칭)
           └─ HAS_FIGURE ← Resolution (JSON-LD `hasFigure`)
```

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py` | Resolution + Figure + Table 노드 및 관계 적재 | 1번째 |

## 실행 방법

```bash
# Resolution + Table 적재
python scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py
```

## 핵심 설계 결정

### content 와 contentWithEquations (Spec §3.1)

RAN1 과 같이 `content`(검색용, `[EQUATION]` 마커)와 `contentWithEquations`(답변용, `$LaTeX$` 인라인) 두 필드를 둔다. 수식이 있는 결정과 같은 글의 재수록 사례는 [Step-1 파싱 안내](step1_parsing.md)의 결정별 수식 설명을 따른다. 수식이 없는 결정에서 두 필드는 같은 글이 되므로 `contentWithEquations` 를 두지 않는다(`decision_extractor` 가 같으면 비운다).

> 주의: 수식이 적어도 `contentWithEquations` 필드를 남겨 답변 생성에서 실제 수식 글을 사용한다.

### Phase-1 DB 확장 전략

RAN2 Phase-1 DB(bolt://localhost:7688)에 직접 확장. 별도 DB를 생성하지 않고 Phase-1의 Meeting, AgendaItem, Tdoc 노드를 재사용하여 관계 생성.

### Meeting ID 형식

JSON-LD 의 Meeting 참조는 Phase-1 `Meeting.id` 와 같은 형식이라 변환하지 않는다:

```text
JSON-LD: madeAt = "tdoc:meeting/RAN2_117" → Neo4j: MATCH (m:Meeting {id: "tdoc:meeting/RAN2_117"})
```

bis · e-meeting 도 `tdoc:meeting/RAN2_101bis-e` 처럼 id 그대로 찾는다.

### Agenda UNKNOWN 처리

Final Report에서 Agenda 번호가 파싱되지 않는 Resolution은 `agendaNumber = 'UNKNOWN'`으로 저장. CQ에서 통계 집계 시 `WHERE ai.agendaNumber <> 'UNKNOWN'`으로 필터링.

<a id="재적재-시-옛-노드--간선-회수"></a>
### 재적재 시 옛 노드 · 간선 제거

각 라벨별로 JSON-LD 에 없는 기존 노드를 DETACH DELETE 한다(`cleanup_stale_nodes`).

재실행 시 JSON-LD 가 더 이상 선언하지 않는 **간선**도 제거한다(`reclaim_stale_edges` 함수).
노드 정리는 사라진 신원만 본다. 결정 신원(`AGR-112-7.2-001`)은 의제와 순번으로 짓기 때문에, 파서가 결정을 하나 더 읽거나 덜 읽으면 같은 신원이 다른 결정을 가리키게 되고 노드는 새 내용으로 덮이지만 옛 결정의 `REFERENCES` 등은 `MERGE` 가 지우지 않아 그대로 남는다.

- 이 적재기가 쓰는 관계는 `MERGE` 할 때마다 이번 실행의 표식(`_run`)을 받는다.
- 모두 붙인 뒤 `OWNED_EDGES` 에 적힌 (출발 라벨, 관계) 중 표식이 다른 간선을 지운다. 붙일지 말지의 규칙을 다시 쓰지 않으므로 두 규칙이 어긋날 자리가 없다.
- 제거는 backfill AgendaItem 고아 정리보다 먼저 수행한다 — 옛 간선이 빠진 뒤에야 고아가 된 AgendaItem 이 보인다.
- 로더는 인자 없이 JSON-LD 전체를 적재하므로 한 번의 실행이 선언 전체다. 일부만 싣는 호출을 새로 만들면 이 전제가 깨진다.
- 제거 대상: Resolution → `MADE_AT` · `RESOLUTION_BELONGS_TO` · `REFERENCES` · `HAS_FIGURE` · `HAS_TABLE`, Figure · Table → `CONTAINED_IN`.

## Phase-2 통계

RAN2 Neo4j 에는 Phase-3 이후의 노드 · 관계도 함께 있어, DB 전체 수에서 Phase-1 + Phase-2 누적만 따로 다시 잴 수 없다. 아래는 Phase-2 가 싣는 라벨 · 관계만 센 값이다.

| 항목 | 수량 |
|------|------|
| 노드 (Resolution 5,371 · Table 57 · Figure 71) | 5,499 |

### Phase-2 관계 상세

| 관계 | 수량 |
|------|------|
| REFERENCES | 1,023 |
| MADE_AT | 5,371 |
| CONTAINED_IN (Table 57 · Figure 71) | 128 |
| HAS_TABLE | 5 |
| HAS_FIGURE | 15 |
| **소계** | **6,542** |

> RESOLUTION_BELONGS_TO(5,356)는 Phase-1에서 이미 생성된 AgendaItem과의 연결이므로 별도 집계.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)

## Bug Fix 이력

### Conclusion 대량 누락 (2026-03-31)

**근본 원인**: `decision_extractor.py`의 Annex 감지 후 `in_annex = True` → 이후 모든 문단 스킵. RAN2 초기 미팅(#93~#95bis)에서는 Annex 이후에 "Email discussions" 섹션이 있고, 여기에 Conclusion/Agreement가 다수 존재.

**영향**: Conclusion 171건 중 163건 누락 (8건만 추출), Agreement 14건 추가 누락, WA 6건 추가 누락

**수정**: `in_annex` 이후에도 Resolution 키워드 탐색 계속하도록 변경. Annex heading 자체만 스킵.

| 항목 | 수정 전 기록 | 수정 후 기록 |
|------|--------|-------|
| Agreement | 3,413 | 3,413 (+14) |
| Conclusion | **8** | **171 (+163)** |
| WorkingAssumption | 183 | 189 (+6) |
| Resolution 합계 | 3,773 | 3,773 (+183) |

당시 기록의 합계와 증감 수치는 서로 맞지 않습니다. 현재 구축 결과는 위 그래프 검사 결과로 확인합니다.

### REFERENCES 관계 0건 (2026-03-31)

**근본 원인**: `01_load_decisions.py`에서 `WHERE $tdocNum IN t.tdocNumber` 사용. 문자열 속성에 `IN` 연산은 동작하지 않음. `t.tdocNumber = $tdocNum`이 정확.

**수정**: `MATCH (t:Tdoc {tdocNumber: $tdocNum})`으로 변경.

| 항목 | Before | After |
|------|--------|-------|
| REFERENCES | 0 | 12,503 |

### RESOLUTION_BELONGS_TO 과다 생성 (2026-03-31)

**근본 원인**: Agenda "UNKNOWN"인 Resolution을 `MERGE (ai:AgendaItem {agendaNumber: 'UNKNOWN'})`으로 매칭하면 전 미팅의 UNKNOWN 노드에 모두 연결됨 (24개 × N).

**수정**: `agendaNumber = 'UNKNOWN'`이면 RESOLUTION_BELONGS_TO 관계 생성 스킵.

### MADE_AT bis 미팅 누락 (2026-03-31)

**근본 원인**: Phase-1에 `RAN2#101bis`, `RAN2#131bis` Meeting 노드가 없음 (TDoc List에 해당 미팅 없음).

**수정**: MADE_AT 매칭 시 `MATCH` → `MERGE`로 변경. 없는 Meeting 노드는 자동 생성. 지금 적재기는 이 방식을 쓰지 않는다. `MATCH (m:Meeting {id: ...})` 만 쓰고 회의를 만들지 않는다(`01_load_decisions.py` MADE_AT 블록).

| 항목 | Before | After |
|------|--------|-------|
| MADE_AT 누락 | 121 | 0 |

### Spec 축약 매핑 (Phase-3, 2026-03-31)

**근본 원인**: Phase-1 Spec 노드가 `38.3`(=38.300), `38.34`(=38.340)로 축약 저장. Phase-3 로더에서 `38.300`으로 매칭 시도하여 실패.

**수정**: 로더에 축약 매핑 추가 (`38.300→38.3`, `38.340→38.34`).

## 초기 적재에서 남긴 확인 사항

### 당시 Agenda UNKNOWN (31.4%)

초기 적재에서는 Resolution 1,183건의 Agenda를 추출하지 못했고 여러 미팅에 걸쳐 발생했다. 당시 파서의 TOC→Heading 매칭 문제로 기록했으며 `RESOLUTION_BELONGS_TO` 관계를 만들지 않았다.

당시 CQ는 `WHERE ai.agendaNumber <> 'UNKNOWN'`으로 걸러 조회했다. 이후 파서와 부록 범위 규칙을 적용한 UNKNOWN 수와 원인은 [README](README.md#주요-수치)를 따른다.

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-31 | 초기 적재 (Resolution 3,773 + Table 138) |
| 2026-03-31 | REFERENCES 0→12,503 수정 (tdocNumber 매칭 버그) |
| 2026-03-31 | MADE_AT bis 누락 수정 (MATCH→MERGE) |
| 2026-03-31 | RESOLUTION_BELONGS_TO 과다 생성 수정 (UNKNOWN 스킵) |
| 2026-03-31 | **Conclusion 대량 누락 수정** (8→171, Annex 이후 스킵 해제) |
| 2026-03-31 | Appendix A 실측치 반영 (3,413/171/189/138) |
