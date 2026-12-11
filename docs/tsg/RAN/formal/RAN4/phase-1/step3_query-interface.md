# Step-3: Query Interface

## 개요

CQ 데이터셋의 Cypher 25개를 RAN4 Neo4j(`bolt://localhost:7690`)에 직접 실행해 Phase-1 Knowledge Graph 를 검증한다. 이 경로에 LLM 은 없다.

## 파일 경로

- 질문 데이터셋: `logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json`
- 실행 결과: `logs/tsg/RAN/formal/RAN4/phase-1/cq_cypher_results.json`
- 실행 스크립트: `scripts/tsg/RAN/formal/RAN4/phase-1/validation/01_validate_cq_cypher.py`
- 식별자·스키마 검사: `scripts/tsg/RAN/formal/common/cq_anchor_guard.py`

## 판정 기준

CQ 마다 질의를 실행해 행 수를 센다. 기준 행 수는 데이터셋의 `expected_min_rows` 이고, 없으면 1 이다.

| 판정 | 조건 |
|------|------|
| PASS | 행 수가 기준 이상이고 식별자·스키마 검사 결함이 없다 |
| NO_DATA | 행이 0개이고 식별자·스키마 검사 결함이 없다 |
| FAIL | 행이 1개 이상이지만 기준보다 적다, 또는 식별자·스키마 검사 결함이 있다 |
| ERROR | 질의가 예외를 낸다 |

식별자·스키마 검사는 질의에 명시된 식별자(회의 번호, TDoc 번호, 릴리스 이름 등)가 KG 에 있는지, 질의가 사용하는 레이블 · 관계 · 속성 이름이 KG 스키마에 있는지 확인한다. 25개가 모두 PASS 일 때만 종료 코드가 0 이다.

## 검증 결과

| 구분 | 값 |
|------|-----|
| 총 CQ | 25 |
| PASS | 25 |
| FAIL | 0 |
| NO_DATA | 0 |
| ERROR | 0 |

결과 파일의 `metadata` 에는 `validated_at` 과 `neo4j_uri` 만 있고 데이터셋 해시는 없다. 기존 검토에서는 결과 파일 쓰기를 막고 당시 데이터셋과 Neo4j로 재검증하여 25개 모두 PASS를 확인했다. 이번 문서 정리에서는 서비스를 재조회하지 않았다.

## 데이터셋의 구성

데이터셋의 질문은 7개 묶음이다: CQ1-1~1-5, CQ2-1~2-3, CQ3-1~3-3, CQ4-1~4-2, CQ5-1~5-5, CQ6-1~6-5, CQ7-1~7-2. 질문마다 `category` 칸은 없다.

이 데이터셋은 [Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md) Step 1 §3 의 CQ 25개(CQ1-1~1-9, CQ2-1~2-7, CQ3-1~3-6, CQ4-1~4-3)와 번호도 질문도 다르다. 그래서 25/25 PASS 는 Spec 의 CQ 가 아니라 이 데이터셋의 질의가 지금 KG 에서 기준 행 수를 채운다는 뜻이다.

데이터셋의 질의에는 다음 한계가 있다.

- CQ2-1 · CQ5-3 · CQ6-1 · CQ6-2 · CQ6-4 · CQ6-5 · CQ7-1 · CQ7-2 는 그룹 키 없이 `count()` 만 돌려준다. 이런 질의는 세는 대상이 0개여도 `0` 한 행을 돌려주므로 행 수 판정으로는 FAIL 이나 NO_DATA 가 될 수 없다. 이 8개의 식별자·스키마 검사에서는 CQ2-1 의 `Rel-18`, CQ6-1 의 `RAN4#117` 같은 고정값과 레이블 이름의 존재를 별도로 확인한다.
- CQ3-1 은 질문이 「RAN4#113 Agenda별 TDoc 분포」인데 질의는 회의를 거르지 않고 전체 안건의 TDoc 수 상위 10개를 센다.
- CQ2-3 은 질문이 「특정 WorkItem 관련 TDoc」인데 질의는 TDoc 이 많은 WorkItem 상위 5개를 센다.
- CQ5-1 은 레이블별 노드 수를 세므로 같은 DB 에 쌓인 다른 Phase 의 노드도 함께 센다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN4/phase-1/validation/01_validate_cq_cypher.py
# Summary: {'PASS': 25, 'FAIL': 0, 'NO_DATA': 0, 'ERROR': 0}
```

실행하면 결과 파일을 새로 쓴다. 대상 주소는 `scripts/common/common/axis.py`의 `bolt_uri("RAN4")`로 정하며, 현재 기본값은 `bolt://localhost:7690`이다. 이 검증기에서 `NEO4J_URI` 환경변수를 설정해도 대상 주소는 바뀌지 않는다. 다른 주소가 필요하면 RAN4 대상임을 확인하고 레지스트리와 호출 코드를 함께 검토한다.
