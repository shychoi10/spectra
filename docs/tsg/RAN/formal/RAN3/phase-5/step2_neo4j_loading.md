# Step-2: Neo4j Loading

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN3 TR 온톨로지 JSON-LD 인스턴스를 Neo4j에 적재한다. TechnicalReport/TRImpact 노드를 생성하고, 기존 Phase-1 Spec/Release 노드와 관계를 수립한다.

## Stage

| Stage | 내용 |
|-------|------|
| 2-1 | 인덱스 생성 |
| 2-2 | TechnicalReport 노드 MERGE |
| 2-3 | TRImpact 노드 MERGE |
| 2-4 | 관계 생성 |
| 2-5 | 적재 결과 수 출력 |

## RAN3 Neo4j 설정

- Port: **7689**
- `bolt://localhost:7689`

## 적재 순서 (Spec S7)

노드와 관계는 모두 MERGE 로 만들어, 다시 실행해도 중복이 생기지 않는다.

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | `TechnicalReport.trNumber`, `TRImpact.trImpactId` 에 일반 인덱스(유일 제약 아님) |
| 2 | TechnicalReport 노드 | `trNumber` 로 MERGE (12개). trTitle, trVersion, trStatus, scope, conclusions 를 SET |
| 3 | TRImpact 노드 | `trImpactId` 로 MERGE (18개). impactType, impactDescription, affectedSection 을 SET |
| 4 | HAS_TR_IMPACT · IMPACT_OF_TR | TechnicalReport ↔ TRImpact (각 18건) |
| 5 | IMPACTS_SPEC · SPEC_IMPACTED_BY | TRImpact ↔ Spec (각 18건) |
| 6 | TARGET_RELEASE | TechnicalReport → Release (12건) |
| 7 | REFERENCES_TR · REFERENCED_BY_TR | TechnicalReport ↔ TechnicalReport (각 2건). 자기 자신은 잇지 않는다 |

### Reification 패턴 (TRImpact)

TRImpact 는 TR → TS 영향을 중간 노드로 표현한다. 영향 유형(`impactType`: NewTS / ExtendSection)과 설명(`impactDescription`)을 담는다. CSV 의 NoChange 행은 TRImpact 를 만들지 않는다. `affectedSection` 은 CSV 의 `impactsSection` 열이 모두 비어 있어 지금 KG 에 없다.

```cypher
MERGE (imp:TRImpact {trImpactId: $trImpactId})
SET imp.impactType = $impactType,
    imp.impactDescription = $impactDescription,
    imp.affectedSection = $affectedSection
```

### Spec · Release 연결

- **IMPACTS_SPEC**: Release 와 무관한 Spec 노드(`specRelease` 없음)에만 잇는다. Phase-3 이 같은 번호로 Release 별 Spec 노드를 먼저 만들어 두므로, 번호만으로 찾으면 그 노드들에도 간선이 걸리기 때문이다. 그런 Spec 노드가 없으면 Phase-1 과 같은 id(`tdoc:spec/{번호}`)로 만든다. 지금 대상 Spec 8개는 모두 Phase-1 에 있어 새로 만든 Spec 은 없다.
- **TARGET_RELEASE**: Release 를 Phase-1 과 같은 id(`tdoc:release/Rel_NN`)로 MERGE 한다. `Rel-NN` 꼴이 아닌 값은 경고를 남기고 잇지 않는다.

## 노드

| 노드 | 작업 | 수량 | 속성 |
|------|------|------|------|
| TechnicalReport | MERGE | 12 | trNumber, trTitle, trVersion, trStatus, scope, conclusions(10개만) |
| TRImpact | MERGE | 18 | trImpactId, impactType, impactDescription |

## 관계

RAN3 Neo4j 에서 센 값이다.

| 관계 | 설명 | 방향 | 수 |
|------|------|------|-----|
| `HAS_TR_IMPACT` | TR -> TRImpact | 정방향 | 18 |
| `IMPACT_OF_TR` | TRImpact -> TR | 역방향 | 18 |
| `IMPACTS_SPEC` | TRImpact -> Spec | 정방향 | 18 |
| `SPEC_IMPACTED_BY` | Spec -> TRImpact | 역방향 | 18 |
| `TARGET_RELEASE` | TR -> Release | 정방향 | 12 |
| `REFERENCES_TR` | TR -> TR | 정방향 | 2 |
| `REFERENCED_BY_TR` | TR -> TR | 역방향 | 2 |

`IMPACTS_SPEC` 18건이 가리키는 Spec 은 38.401(6) · 38.410(1) · 38.413(2) · 38.420(1) · 38.423(3) · 38.455(1) · 38.470(1) · 38.473(3) 이고, 모두 `specRelease` 가 없는 Spec 노드다. `TARGET_RELEASE` 는 Rel-14 1 · Rel-15 2 · Rel-16 3 · Rel-17 1 · Rel-18 1 · Rel-19 2 · Rel-20 2 이다.

### REFERENCES_TR = 2건 · Work Item 연결 없음

- RAN3 TR 12개의 References 절이 인용한 TR 중 이 코퍼스에 있는 것은 2건이다(38.806→38.801 · 38.816→38.801). `01_parse_tr_docs.py` 의 `extract_tr_references` 가 referencesTR 을 뽑고 `01_load_tr_ontology.py` 의 `create_references_tr` 가 적재한다.
- 파서는 RP 번호를 `studyItemRpNumber`·`workItemRpNumber` 속성으로 추출한다. 현행 적재기에는 WorkItem 관계를 만드는 코드가 없어, `RELATED_TO_WORK_ITEM` 은 만들지 않는다.

## 적재 결과

| 항목 | 수 |
|------|-----|
| TechnicalReport 노드 | 12 |
| TRImpact 노드 | 18 |
| HAS_TR_IMPACT · IMPACT_OF_TR 관계 | 18 · 18 |
| IMPACTS_SPEC · SPEC_IMPACTED_BY 관계 | 18 · 18 |
| TARGET_RELEASE 관계 | 12 |
| REFERENCES_TR · REFERENCED_BY_TR 관계 | 2 · 2 |
| 새로 만든 Spec 노드 | 0 |
| **노드 합계** | **30** |
| **관계 합계** | **88** |

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-5/neo4j/01_load_tr_ontology.py` | TR 온톨로지 Neo4j 적재 |

## 실행 방법

```bash
python scripts/tsg/RAN/formal/RAN3/phase-5/neo4j/01_load_tr_ontology.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | 초기 적재 완료 (12 TR, 18 TRImpact) |
| 2026-04-06 | Cross-Reference 검증 -- 동적 생성 0건 |
