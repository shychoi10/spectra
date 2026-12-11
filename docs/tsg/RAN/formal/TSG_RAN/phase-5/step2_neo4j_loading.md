# TSG_RAN Phase-5 Step-2: Neo4j Loading (bolt 7692)

## 목적

Step-1 의 TechnicalReport JSON-LD 와 Step-3(README 「TR 관련 TS 후보 판정」)의 TRImpact JSON-LD 를 TSG_RAN 전용 Neo4j 인스턴스(컨테이너 `neo4j-tdoc-tsgran`, bolt **7692** / http **7479**)에 적재한다. RAN1~5(7687~7691)와 격리된 6번째 인스턴스이며, named volume로 영구 보존한다.

## 입력 / 출력

| | 경로 / 값 |
|---|---|
| 입력 | `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` · `tr_grounded_impact.jsonld` |
| 스크립트 | `scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/01_load_tr_ontology.py`(TechnicalReport · Release · TARGET_RELEASE) → `02_load_grounded_impact.py`(TRImpact · Spec) |
| compose | `scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/docker-compose.yml` |
| 접속 | `bolt://localhost:7692`, 인증 `NEO4J_USER`(기본 `neo4j`) / `.env` 또는 실행 환경의 `NEO4J_PASSWORD` |

## 적재 결과

아래는 Neo4j 7692에서 센 과거 실행 기록이다. 현재 상태는 적재기 검증과 교차검증 결과로 대조한다.

| 라벨 / 관계 | 수 |
|---|---|
| `TechnicalReport` | 10 |
| `Release` | 7 |
| `TRImpact` | 121 |
| `Spec` | 45 (모두 규격 번호만 저장한 노드, `isAbstractHub`) |
| `TARGET_RELEASE` (TR → Release) | 10 |
| `HAS_TR_IMPACT` · `IMPACT_OF_TR` | 121 · 121 |
| `CANDIDATE_IMPACTS_SPEC` | 121 |
| 그 밖의 라벨 | 0 (`Section` 은 만들지 않는다) |

7692 에는 Phase-1 이 없어서 `Release` 는 `releaseName` 으로, `Spec` 은 `specNumber` 로 MERGE 하고 `id` 를 달지 않는다. 두 적재기가 출력하는 관계 수는 MERGE에서 실제로 일치한 행 수다. `02_load_grounded_impact.py` 는 적재 뒤 디스크의 TRImpact · Spec 집합과 Neo4j 의 집합이 같은지 검사한다.

## 교차검증

- TechnicalReport `trNumber` 집합 = {38.805, 38.807, 38.811, 38.845, 38.848, 38.882, 38.893, 38.912, 38.913, 38.914}.
- 저장된 대조 기록에서 이 집합은 Phase-9 Qdrant `tsgran_tr_sections`의 distinct `trNumber` 집합(10)과 정확히 일치한다(대칭차 0). 검증 스크립트 `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py`, 결과 `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json`.

## 인프라 메모

- 볼륨은 named docker volume(영구). `/tmp` 경로 금지 원칙 준수.
- 접속 포트는 `scripts/common/common/axis.py`의 TSG_RAN 선언과 위 compose 파일에서 확인한다. 기동 시 저장소 루트 `.env`를 `docker compose --env-file`로 전달한다.

현재 후보 121건은 `evidenceStatus=pending`과 원시 mapping SHA·행 locator를 갖는다. 적재기는 전수 source projection을 확인하고 복구 preimage를 기록한 뒤 단일 트랜잭션에서 소유 관계를 재정합화하고 모든 대상·속성을 readback한다. 입력 SHA·변경 전 상태·재조회 결과 기록: `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json`.
