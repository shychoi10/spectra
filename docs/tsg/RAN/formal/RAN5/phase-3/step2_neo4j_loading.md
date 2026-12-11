# Step-2: Neo4j Loading

## 개요

Step-1의 release 별 TS 파서 출력 JSON(`ontology/output/tsg/RAN/formal/parsed_ts/RAN5/ts_*_Rel-*.json`, 15 TS · 66 파일, 84,103 Section / 59,488 TSTable / 2,151 TSFigure / 752 Void)을 **RAN5 전용 Neo4j 인스턴스(`bolt://localhost:7691`)** 에 적재한다. 파일(spec × release)마다 release-키 Spec 노드(`specNumber` + `specRelease`)를 만들고 `IN_RELEASE_OF` 로 Phase-1 의 추상 hub Spec(`specRelease` 가 없는 노드)에 잇는다. Section · TSTable · TSFigure 는 파서가 낸 release-키 ID(`{spec}-{release}-{sec}`)로 만들어 release-키 Spec 아래에 매단다.

적재는 아래 6개 Stage로 구성되며, 단일 스크립트(`scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py`) 실행으로 전체 노드/관계가 생성된다. 5.8초는 latest-only 로 적재하던 때의 소요 시간이다.

이 문서의 노드·관계 건수와 소요 시간은 각 실행 시점의 기록이다. 아래 기본 전체 적재 절차와 마지막 절의 참조 전용 반영 기록을 구분해 참조한다.

## Stage 구성

| Stage | 내용 | 주요 작업 |
|-------|------|----------|
| 2-1 | 환경 준비 | Docker(7691) 연결, 인덱스 생성, release-키 Spec MERGE + IN_RELEASE_OF → hub (66) |
| 2-2 | Section 노드 생성 | Section + BELONGS_TO_SPEC → release-키 Spec (84,103) |
| 2-3 | HAS_SECTION 생성 | release-키 Spec → 최상위 Section (717) |
| 2-4 | 계층 관계 생성 | HAS_SUB_SECTION / PARENT_SECTION (83,386 × 2) |
| 2-5 | TSTable/TSFigure 노드 + 관계 | CONTAINS_TABLE/FIGURE + *_IN_SECTION |
| 2-6 | 교차 참조 관계 | REFERENCES_SECTION / REFERENCES_SPEC |

### Stage 2-1: 환경 준비

RAN5 전용 Neo4j Docker 컨테이너(`bolt://localhost:7691`)에 접속한다. 추상 hub Spec(15 TS, `specRelease` 없음)은 Phase-1 이 만든 노드를 그대로 쓴다. 이 적재기는 입력 파일마다 release-키 Spec 노드(`MERGE (rsp:Spec {specNumber, specRelease})`)를 만들고 `specVersion` · `specInRelease` 를 적은 뒤 `IN_RELEASE_OF` 로 hub 에 잇는다. 같은 IRI 의 `Release` 노드가 있으면 `SPEC_IN_RELEASE` 도 잇는다.

성능을 위해 적재 전 인덱스를 생성한다:

- `Section(sectionId)`
- `TSTable(tableId)`
- `TSFigure(figureId)`
- `Spec(specNumber)`

### Stage 2-2: Section 노드 생성

UNWIND 배치(500개 단위, `BATCH_SIZE = 500`)로 Section 노드를 생성한다 (84,103). 노드 생성과 동시에 같은 spec · release 의 release-키 Spec 으로 `(Section)-[:BELONGS_TO_SPEC]->(Spec)` 관계를 함께 수립한다.

Section 속성: `sectionId`, `sectionNumber`, `sectionTitle`, `level`, `isVoid`. spec 은 속성이 아니라 `BELONGS_TO_SPEC` 간선으로 찾는다.

### Stage 2-3: HAS_SECTION 생성

각 release-키 Spec의 최상위(`parentSectionId` 가 없는) Section만 선별하여 `(Spec)-[:HAS_SECTION]->(Section)` 관계를 생성한다. 총 717개 관계가 만들어지며, 15 TS × release 의 최상위 목차 진입점을 제공한다.

### Stage 2-4: 계층 관계 생성

Section의 `parentSectionId`를 기반으로 부모-자식 관계를 양방향으로 생성한다:

- `(parent)-[:HAS_SUB_SECTION]->(child)` — 83,386개
- `(child)-[:PARENT_SECTION]->(parent)` — 83,386개

양방향을 모두 저장하여 breadcrumb(루트→리프)과 역방향(리프→루트) 탐색을 대칭적으로 처리한다.

### Stage 2-5: TSTable / TSFigure 노드 + 관계

TSTable(59,488) 및 TSFigure(2,151) 노드를 UNWIND로 일괄 생성한다. 각 Table/Figure는 소속 Section에 양방향 관계로 연결된다:

- `CONTAINS_TABLE` / `TABLE_IN_SECTION`: 59,488 × 2
- `CONTAINS_FIGURE` / `FIGURE_IN_SECTION`: 2,151 × 2

### Stage 2-6: 교차 참조 관계

Section 본문에서 추출한 참조(`referencesSection`, `referencesSpec`)를 관계로 변환한다:

- `REFERENCES_SECTION` / `REFERENCED_BY_SECTION`: 79,042 × 2 (Section 간 참조)
- `REFERENCES_SPEC`: 22,409 (Section → 타 spec 의 추상 hub Spec, 단방향)

## 노드 / 관계 통계 (실측)

### 노드

| 라벨 | 수량 | 비고 |
|------|------|------|
| Section | 84,103 | 15 TS × release (66 파일) |
| TSTable | 59,488 | 포함 Section 매핑 59,488 |
| TSFigure | 2,151 | 포함 Section 매핑 2,151 |
| Void (isVoid=true) | 752 | Section의 부분집합 |
| Spec (release-키) | 66 | 이 적재기가 만든다(Section 이 달린 release-키 Spec). 그래프 전체 release-키 Spec 76 중 나머지 10은 Phase-5 `02_load_tr_release_specs.py` 가 만든 TR 38.903 · 38.905 노드다. 추상 hub Spec 은 Phase-1 노드 |

### 관계 (13종)

| 관계 | 방향 | 수량 |
|------|------|------|
| BELONGS_TO_SPEC | Section → release-키 Spec | 84,103 (Section 전수와 동수) |
| HAS_SECTION | release-키 Spec → 최상위 Section | 717 |
| HAS_SUB_SECTION | Section → Section (부모→자식) | 83,386 |
| PARENT_SECTION | Section → Section (자식→부모) | 83,386 |
| CONTAINS_TABLE | Section → TSTable | 59,488 |
| TABLE_IN_SECTION | TSTable → Section | 59,488 |
| CONTAINS_FIGURE | Section → TSFigure | 2,151 |
| FIGURE_IN_SECTION | TSFigure → Section | 2,151 |
| REFERENCES_SECTION | Section → Section | 79,042 |
| REFERENCED_BY_SECTION | Section → Section (역) | 79,042 |
| REFERENCES_SPEC | Section → 추상 hub Spec | 22,409 |
| IN_RELEASE_OF | release-키 Spec → 추상 hub Spec | 66 (그래프 전체 76 중 10은 Phase-5 TR 적재기 몫) |
| SPEC_IN_RELEASE | release-키 Spec → Release | 66 (그래프 전체 76 중 10은 Phase-5 TR 적재기 몫) |

## 핵심 Cypher 예시

### Section + BELONGS_TO_SPEC (UNWIND)

```cypher
UNWIND $batch AS s
MERGE (sec:Section {sectionId: s.sectionId})
SET sec.sectionNumber = s.sectionNumber,
    sec.sectionTitle   = s.sectionTitle,
    sec.level          = s.level,
    sec.isVoid         = s.isVoid
WITH sec
MATCH (sp:Spec {specNumber: $specNumber, specRelease: $specRelease})
MERGE (sec)-[:BELONGS_TO_SPEC]->(sp)
```

### 계층 관계 (양방향)

```cypher
UNWIND $rows AS row
MATCH (p:Section {sectionId: row.parentId})
MATCH (c:Section {sectionId: row.childId})
MERGE (p)-[:HAS_SUB_SECTION]->(c)
MERGE (c)-[:PARENT_SECTION]->(p)
```

### 교차 참조 (Section → Section)

```cypher
UNWIND $rows AS row
MATCH (src:Section {sectionId: row.srcId})
MATCH (dst:Section {sectionId: row.dstId})
MERGE (src)-[:REFERENCES_SECTION]->(dst)
MERGE (dst)-[:REFERENCED_BY_SECTION]->(src)
```

## 입력과 맞추기 (reconcile)

적재기는 MERGE 만으로는 입력에서 사라진 것을 지우지 못한다. 재파싱으로 거짓 절 인용이 빠져도 이전 적재가 만든 `REFERENCES_SECTION` 이 그래프에 남고, 입력에서 사라진 절도 남는다. 그래서 적재 전에 공용 모듈 `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` 의 `reconcile_structure()` 로 입력 범위의 구조를 입력과 맞춘다.

- **범위**: 입력에 든 spec 의 `{spec}-Rel-` 접두 ID 를 가진 Section · TSTable · TSFigure, 그리고 그 spec 의 release-키 Spec 에 `BELONGS_TO_SPEC` 로 걸린 Section.
- **소유 간선**: 이 적재기가 만드는 구조 간선 타입(`OWNED_REL_TYPES`)은 범위 안에서 전부 삭제하고 입력에서 다시 생성한다.
- **입력 밖 노드**: 다른 단계에서 생성한 간선(CR `MODIFIES_SECTION` · Email `ANCHORS` · `definedInSection` 등)이 없으면 지우고, 있으면 남기고 개수와 ID 를 보고한다. 남은 노드는 그 간선을 생성하는 단계를 다시 실행한 뒤 이 적재기를 한 번 더 돌리면 정리된다.
- 다른 단계에서 생성한 간선은 건드리지 않는다.

`--dry-run` 은 제거할 간선 수와 입력 밖 노드 수만 세고 쓰지 않는다. 제거할 간선 수는 소유 타입별 간선 수의 합과 같아야 한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py` | TS 구조 JSON → Neo4j RAN5 적재 |

## 실행 방법

```bash
set -a; . ./.env; set +a
  # 제거할 간선 수 · 입력 밖 노드 수만 확인 (쓰지 않음)
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py --dry-run
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py
```

소요 시간: **5.8초** (latest-only 로 10,349 Section + 25,911 Table + 924 Figure 를 적재하던 때의 기록이다. 지금 입력은 84,103 Section + 59,488 Table + 2,151 Figure 다).

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-14 | Neo4j(7691) 적재 완료 — 10,349 Section / 25,911 Table / 924 Figure, 5.8초 |
| 2026-04-27 | Phase-3 ts-parser 재실행 — sub-section 분해 깊어져 Section 33,948로 증가 |
| 2026-05-04 | docs Section 수치 33,948로 갱신 |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 52,600→79,042(더한 간선 26,634 · 뺀 간선 192, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 14,679→22,409, Section · 표 · 그림 · 계층은 그대로(구조 파일 67개 차이 0). 다른 TS 를 가리키는 절 간선 20,530→32,173, release 가 다른 간선 0. CQ 49/49 PASS |


## 참조 전용 반영과 사후 대조

본문의 노드와 관계 통계 및 기본 reconcile 설명은 종전 실행 기록으로 보존합니다. 아래 기록의 `--references-only` 반영은 선택 입력과 DB의 절 ID가 일치하는지 확인하고 승인된 절 참조 쌍의 차이만 하나의 트랜잭션에서 반영했습니다. 실행 결과는 `committed_and_verified`이며, 추가 40쌍과 제거 170쌍, 보존 78,872쌍을 기록했습니다. 기본 전체 구조 적재 경로를 실행한 것은 아닙니다. [참조 전용 적재 코드](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

사후 native dry run은 종료 코드 0이며, 실제 절 참조 78,912쌍이 정본의 정확한 쌍 집합과 일치했습니다. 정방향과 역방향 대응을 확인했고 보존 78,872쌍의 관계 ID와 속성은 변하지 않았습니다. 검증 범위의 Section 84,103개와 다른 관계 479,969개의 지문도 보존됐습니다. TS 38.533을 향하는 참조는 20,476개이며 원래 생성기의 별도 집계 질의와 일치합니다. DB 집계 보고서 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 [참조 전용 적재기](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

이 확인은 선택 입력 및 지문 대조 범위에 한정하며 전체 그래프의 의미적 정확성을 증명하지 않습니다. 질의와 트랜잭션의 시간 제한은 DB 서버 메모리 상한이 아닙니다. 후속 native 검사 네 개는 모두 종료 코드 0으로 완료됐습니다. 기준선 드리프트 검사는 85개를 평가해 모두 범위 안이며 drift 0개와 skip 0개입니다. Tier1과 Tier2 생성기의 verify-only 검사도 각각 종료 코드 0이고, 공통 데이터 품질 CQ는 PASS 85개, NO_DATA 0개, FAIL 0개입니다. 기준선 드리프트 결과 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 공통 데이터 품질 CQ 결과 (실행 후 생성·배포 제외: `logs/common/cq-data-quality/last_run_results.json`). 해당 기록에서 전체 무결성 검사는 정본 및 기준선 채택 이후 재실행하지 않은 상태였습니다.
