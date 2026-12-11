# Step-2: Neo4j Loading

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

`neo4j/01_load_tr_ontology.py` 가 파서 출력(`tr_documents.json` · `tr_impacts.json`)을 RAN5 Neo4j(7691)에 넣는다. JSON-LD 를 거치지 않고 파서 JSON 을 바로 읽는다. Release 별 TR Spec 노드는 `neo4j/02_load_tr_release_specs.py` 가 따로 넣는다([README](README.md) 「Release 별 TR Spec 노드」).

## 적재 순서

| 순서 | 하는 일 | 방식 |
|------|------|------|
| 1 | 인덱스 | `TechnicalReport.trNumber` · `TRImpact.trImpactId` 에 RANGE 인덱스. 유일 제약은 없다 |
| 2 | TechnicalReport | `trNumber` 로 MERGE 하고 `trVersion` · `trTitle` · `trStatus` · `scope` · `conclusions` · `studyItemRpNumber` · `workItemRpNumber` 를 SET |
| 3 | TRImpact | `trImpactId` 로 MERGE 하고 `impactType` · `impactDescription` · `affectedSection`(파서 JSON 의 `impactsSection`)을 SET |
| 4 | `HAS_TR_IMPACT` · `IMPACT_OF_TR` | TRImpact 마다 두 방향을 MERGE |
| 5 | `IMPACTS_SPEC` · `SPEC_IMPACTED_BY` | `impactsSpec` 이 있는 TRImpact 만(NoChange 1건 제외). 대상은 허브 Spec(`specRelease` 가 없는 노드)이고, 허브가 없을 때만 Phase-1 과 같은 `id`(`tdoc:spec/{번호의 . → _}`)로 만든다 |
| 6 | `TARGET_RELEASE` | `targetRelease` 가 `Rel-NN` 꼴일 때만. Release 는 Phase-1 과 같은 `id`(`tdoc:release/Rel_NN`)로 MERGE 한다 |
| 7 | `REFERENCES_TR` · `REFERENCED_BY_TR` | `referencesTR` 마다 두 방향을 MERGE. 자기 자신은 잇지 않는다 |
| 8 | 점검 출력 | 노드 · 관계 수를 세어 화면에 찍는다. 파일로 남기지 않는다 |

모두 MERGE 라 다시 돌려도 노드 · 관계가 늘지 않는다. Phase-3 이 같은 번호로 Release 별 Spec 을 먼저 만들어 두므로, 5번에서 `specNumber` 만으로 MERGE 하면 Release 별 노드 전부에 간선이 걸린다. 그래서 허브만 잡는다.

## 적재 결과

RAN5 Neo4j(7691)에서 센 값이다.

| 항목 | 수 |
|------|-----|
| TechnicalReport | 3 |
| TRImpact | 9 (ExtendSection 8 · NoChange 1) |
| `HAS_TR_IMPACT` · `IMPACT_OF_TR` | 9 · 9 |
| `IMPACTS_SPEC` · `SPEC_IMPACTED_BY` | 8 · 8 (허브 Spec 6개, 모두 `id` 가 있다) |
| `TARGET_RELEASE` | 3 (Rel-19 2 · Rel-18 1, 두 Release 모두 `id` 가 있다) |
| `REFERENCES_TR` · `REFERENCED_BY_TR` | 0 · 0 |

값이 없는 속성은 노드에 생기지 않는다. 38.903 · 38.905 에는 `conclusions` 가 없고, 세 TR 모두 `studyItemRpNumber` · `workItemRpNumber` 가 없으며, TRImpact 9개 모두 `affectedSection` 이 없다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/neo4j/01_load_tr_ontology.py
```

일반 실행의 접속 주소는 WG 레지스트리(`axis.bolt_uri("RAN5")`, 기본 `bolt://localhost:7691`)를 따른다. Phase-11이 같은 WG의 갱신 자식 프로세스에 `SPECTRA_UPDATE_WG=RAN5`를 지정해 전달한 경우에는 `NEO4J_URI`를 사용한다. 사용자는 `NEO4J_USER`(기본 `neo4j`), 비밀번호는 저장소 루트의 `.env` 또는 실행 환경에서 읽는다.

## 관련 문서

- [Phase-5 Overview](README.md)
- [Step-1: TR Parsing](step1_tr_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)
