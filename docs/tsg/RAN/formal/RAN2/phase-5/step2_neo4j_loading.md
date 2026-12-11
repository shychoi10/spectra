# Step-2: Neo4j Loading

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN2 TR 온톨로지 JSON-LD(`ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld`)를 RAN2 Neo4j(`bolt://localhost:7688`)에 적재한다. TechnicalReport · TRImpact 노드를 만들고 Phase-1 의 Spec · Release 노드와 잇는다. 모든 노드와 관계는 MERGE 로 만들므로 다시 돌려도 늘어나지 않는다.

## Stage

| Stage | 내용 | 스크립트 |
|-------|------|------|
| 2-1 | 인덱스 생성 | `01_load_tr_ontology.py` |
| 2-2 | TechnicalReport 노드 | `01_load_tr_ontology.py` |
| 2-3 | TRImpact 노드 | `01_load_tr_ontology.py` |
| 2-4 | 관계 생성 | `01_load_tr_ontology.py` |
| 2-5 | Release 별 TR Spec 노드 (38.822) | `02_load_tr_release_specs.py` |

## 적재 순서

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 | `TechnicalReport.trNumber` · `TRImpact.trImpactId` (RANGE 인덱스, unique 제약 아님) |
| 2 | TechnicalReport 노드 | `trNumber` 로 MERGE (8개) — trTitle, trVersion, trStatus, scope, conclusions |
| 3 | TRImpact 노드 | `trImpactId` 로 MERGE (14개) — impactType, impactDescription, affectedSection |
| 4 | HAS_TR_IMPACT · IMPACT_OF_TR | TechnicalReport ↔ TRImpact (각 14건) |
| 5 | IMPACTS_SPEC · SPEC_IMPACTED_BY | TRImpact ↔ 대표 Spec (각 14건) |
| 6 | TARGET_RELEASE | TechnicalReport → Release (8건) |
| 7 | REFERENCES_TR · REFERENCED_BY_TR | TechnicalReport ↔ TechnicalReport (0건). 자기 자신은 잇지 않는다 |

### TRImpact

TRImpact 는 TR 이 어느 TS 에 어떤 유형의 영향을 주었는지를 담는 중간 노드다. 당시 KG 의 `impactType` 은 ExtendSection 10 · NewTS 4 이다. 입력 CSV 에 영향 절 번호가 없어 `affectedSection` 은 비어 있다.

```cypher
MERGE (imp:TRImpact {trImpactId: $trImpactId})
SET imp.impactType = $impactType,
    imp.impactDescription = $impactDescription,
    imp.affectedSection = $affectedSection
```

### Spec 과 Release 를 찾는 키

- `IMPACTS_SPEC` 의 대상은 release 를 가리지 않는 대표 Spec(`specRelease` 없음)이다. Phase-3 이 같은 specNumber 로 release 별 Spec 을 만들어 두므로 specNumber 만으로 찾으면 그 노드들에도 간선이 걸린다. 대표 Spec 이 없을 때만 Phase-1 과 같은 `id`(`tdoc:spec/38_300` 꼴)로 새로 만든다.
- `TARGET_RELEASE` 의 대상 Release 는 Phase-1 과 같은 `id`(`tdoc:release/Rel_19` 꼴)로 찾고, 없으면 그 `id` 로 만든다. `Rel-NN` 꼴이 아닌 값은 잇지 않는다.

## 관계

이전 구축 실행의 RAN2 KG에서 센 값이다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `HAS_TR_IMPACT` | TR → TRImpact | 14 |
| `IMPACT_OF_TR` | TRImpact → TR | 14 |
| `IMPACTS_SPEC` | TRImpact → Spec | 14 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 14 |
| `TARGET_RELEASE` | TR → Release | 8 |
| `REFERENCES_TR` | TR → TR | 0 |
| `REFERENCED_BY_TR` | TR → TR | 0 |

`IMPACTS_SPEC` 14건은 모두 대표 Spec 에 걸려 있고, release 별 Spec 에 걸린 것은 0건이다.

`REFERENCES_TR` 이 0건인 것은 RAN2 TR 8개의 References 절(8/8 탐지)이 인용한 TR 가운데 이 코퍼스에 있는 것이 없어서다(`01_parse_tr_docs.py` 의 `extract_tr_references` 실측). TR 과 WorkItem 을 잇는 관계는 이 적재기가 만들지 않는다.

## 영향받은 Spec

TRImpact 가 가리키는 Spec 6개는 모두 Phase-1 의 대표 Spec 으로 이미 있어, 적재기가 새로 만든 Spec 은 없다.

| Spec | 대표 Spec `id` | IMPACTS_SPEC |
|------|------|------|
| 36.323 | `tdoc:spec/36_323` | 1 |
| 36.331 | `tdoc:spec/36_331` | 2 |
| 38.300 | `tdoc:spec/38_300` | 5 |
| 38.306 | `tdoc:spec/38_306` | 1 |
| 38.321 | `tdoc:spec/38_321` | 2 |
| 38.331 | `tdoc:spec/38_331` | 3 |

## 적재 결과

이 Phase 가 더한 것은 노드 22개(TechnicalReport 8 · TRImpact 14)와 관계 64개(위 표의 합)이다. Release 별 TR Spec 노드 5개와 그 관계는 [README](README.md) 의 「Release 별 TR 노드」를 본다.

## 실행 방법

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/01_load_tr_ontology.py
python3 scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/02_load_tr_release_specs.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-02 | 초기 적재 완료 (8 TR, 14 TRImpact) |
| 2026-04-02 | Cross-Reference 검증 — 동적 생성 0건 |
