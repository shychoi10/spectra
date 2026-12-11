# Step-2: Neo4j Loading

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

JSON-LD 인스턴스를 RAN4 Neo4j(bolt://localhost:7690)에 적재한다.

## 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-5/neo4j/01_load_tr_ontology.py`

## 적재 결과

| 항목 | 건수 |
|------|------|
| TechnicalReport 노드 | 100 |
| TRImpact 노드 | 68 |
| HAS_TR_IMPACT | 68 |
| IMPACT_OF_TR | 68 |
| IMPACTS_SPEC | 68 |
| SPEC_IMPACTED_BY | 68 |
| TARGET_RELEASE | 100 |
| REFERENCES_TR | 30 |
| REFERENCED_BY_TR | 30 |

역관계(IMPACT_OF_TR · SPEC_IMPACTED_BY · REFERENCED_BY_TR)는 RAN1 과 같이 정방향 간선을 만드는 같은 MERGE 에서 함께 만든다. 노드와 간선을 모두 MERGE 로 만들어 다시 돌려도 건수가 늘지 않는다.

JSON-LD 의 TR 참조는 33건이지만 자기 자신을 가리키는 3건(38.755 · 38.860 · 38.892)은 `WHERE src <> tgt` 에서 빠진다. 적재기가 찍는 관계 수는 각 MERGE 가 실제로 잡은 행 수라서, 빠진 3건을 세지 않은 30이 찍힌다.

## 인덱스

| 인덱스 | 대상 |
|--------|------|
| TechnicalReport.trNumber | MERGE 키 (RANGE 인덱스, 유일 제약은 없다) |
| TRImpact.trImpactId | MERGE 키 (RANGE 인덱스, 유일 제약은 없다) |

## 관계 Cypher

```cypher
-- HAS_TR_IMPACT
MATCH (tr:TechnicalReport {trNumber: $trNumber})
MATCH (imp:TRImpact {trImpactId: $impactId})
MERGE (tr)-[:HAS_TR_IMPACT]->(imp)
MERGE (imp)-[:IMPACT_OF_TR]->(tr)

-- IMPACTS_SPEC (대표 Spec MERGE, 키 = Phase-1 과 같은 id)
MERGE (s:Spec {id: $specId})
SET s.specNumber = $specNumber
WITH s
MATCH (imp:TRImpact {trImpactId: $impactId})
MERGE (imp)-[:IMPACTS_SPEC]->(s)
MERGE (s)-[:SPEC_IMPACTED_BY]->(imp)

-- TARGET_RELEASE (Release MERGE, 키 = Phase-1 과 같은 id, Rel-NN 꼴이 아닌 값은 잇지 않는다)
MERGE (r:Release {id: $releaseId})
ON CREATE SET r.releaseName = $releaseName
WITH r
MATCH (tr:TechnicalReport {trNumber: $trNumber})
MERGE (tr)-[:TARGET_RELEASE]->(r)

-- REFERENCES_TR
MATCH (src:TechnicalReport {trNumber: $srcNumber})
MATCH (tgt:TechnicalReport {trNumber: $tgtNumber})
WHERE src <> tgt
MERGE (src)-[:REFERENCES_TR]->(tgt)
MERGE (tgt)-[:REFERENCED_BY_TR]->(src)
```

## 검증 결과

Neo4j RAN4 에서 직접 센 값이다.

| 항목 | 값 |
|------|-----|
| TRImpact 가 없는 TR (NoChange 만 있는 TR) | 37 |
| TRImpact 가 있는 TR | 63 |
| TARGET_RELEASE 가 없는 TR | 0 |

버전 코드가 흔한 꼴이 아닌 두 TR 의 값이다(Step-1 의 trVersion · targetRelease 규칙).

| TR | 본문 파일 | trVersion | Release | 출처 |
|----|-----------|-----------|---------|------|
| 38.817-02 | `38817-02-fc0.docx` | 15.12.0 | Rel-15 | 파일명 코드 `fc0` 의 minor 를 0-9 · a-z 로 읽어 12. 표지 버전도 같다 |
| 38.763 | `R4-2520725 Skeleton of 3GPP TR 38.763.docx` | 0.0.1 | Rel-20 | 파일명에 코드가 없어 표지의 「V0.0.1」 · 「(Release 20)」 |
