# Step-3: CQ Validation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

`validation/01_validate_cq_cypher.py` 가 Spec Step 1 §4 의 CQ 18개(`logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json`)를 RAN5 Neo4j(7691)에서 실행하고 결과를 `cq_cypher_results.json` 에 쓴다.

## 판정 기준

| 판정 | 조건 |
|------|------|
| PASS | 결과 행 수 ≥ `expected_min_rows` |
| WARN | 0 < 결과 행 수 < `expected_min_rows` |
| FAIL | `expected_min_rows` > 0 인데 0행이거나, 추가 점검(`cq_anchor_guard.guard_defects`)에 걸린 것이 있을 때 |
| ERROR | Cypher 실행이 예외로 끝났을 때 |

모든 CQ가 PASS이면 종료 코드 0, 그 외에는 1이다. 추가 점검은 Cypher의 식별자와 레이블·관계·속성의 실재 여부를 확인하고, 데이터셋에 명시된 `nonnull`·`nonzero` 조건은 반환 행의 값으로 검사한다. 별도 값 조건이 없는 CQ는 행 수와 식별자·스키마 점검을 따른다.

## 결과

보관 결과 파일에는 18 / 18 PASS가 기록돼 있다. 아래 행 수는 그 실행의 값이며, 현재 그래프에 대한 재검증 결과는 새 CQ 실행 결과 파일로 확인한다.

| CQ | 질문 | 행 수 | 최솟값 |
|----|------|------|------|
| CQ1-1 | RAN5 TR 전체 목록 | 3 | 3 |
| CQ1-2 | 38.903 의 Scope | 1 | 1 |
| CQ1-3 | 38.918 의 Conclusions | 1 | 1 |
| CQ1-4 | Completed 상태인 TR | 3 | 3 |
| CQ2-1 | 38.903 이 영향 준 TS | 5 | 5 |
| CQ2-2 | 38.905 의 ImpactType | 3 | 1 |
| CQ2-3 | ExtendSection 으로 영향 준 TR | 2 | 2 |
| CQ2-4 | NoChange TR | 1 | 1 |
| CQ2-5 | 38.521-1 에 영향 준 TR | 2 | 1 |
| CQ3-1 | 38.903 이 영향 준 TS | 5 | 5 |
| CQ3-2 | 38.905 가 영향 준 TS | 3 | 3 |
| CQ3-3 | 38.918 의 연구 결과(NoChange) | 1 | 1 |
| CQ4-1 | Rel-19 를 대상으로 하는 TR | 2 | 1 |
| CQ4-2 | 38.521-1 에 영향 준 TR 과 영향 유형 | 2 | 1 |
| CQ4-3 | 38.533 에 영향 준 TR 과 영향 유형 | 1 | 1 |
| CQ5-1 | 38.903 이 참조하는 TR | 0 | 0 |
| CQ5-2 | 38.905 를 참조하는 TR | 0 | 0 |
| CQ5-3 | 가장 많이 참조되는 TR | 0 | 0 |

## CQ5 묶음이 0행으로 PASS 하는 까닭

세 TR 은 References 절에서 서로를 인용하지 않아(Spec P5-V09) `REFERENCES_TR` 이 하나도 없고, 그래서 Neo4j 에 이 관계 타입 자체가 없다. CQ5 세 개는 데이터셋에 `expected_min_rows: 0` · `allow_zero: true` 와 `absent_by_design: ["relationship:REFERENCES_TR"]` 을 적고, 근거를 `absent_by_design_basis` 에 남겨 두었다. 추가 점검은 이렇게 선언된 관계가 없는 것을 결함으로 세지 않는다. 반대로 인용이 생겨 관계가 적재되면 「설계상 부재로 선언된 관계가 KG 에 있다」는 결함으로 FAIL 이 되므로, 그때는 데이터셋의 선언과 최솟값을 고쳐야 한다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/validation/01_validate_cq_cypher.py
```

| 파일 | 위치 |
|------|------|
| CQ 데이터셋 | `logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json` |
| 결과 | `logs/tsg/RAN/formal/RAN5/phase-5/cq_cypher_results.json` |

## 관련 문서

- [Phase-5 Overview](README.md)
- [Step-1: TR Parsing](step1_tr_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
