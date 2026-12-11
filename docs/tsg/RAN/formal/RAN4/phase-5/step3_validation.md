# Step-3: CQ Validation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

18개 Competency Question 의 Cypher 를 Neo4j RAN4(7690)에 직접 돌려 Step-2 적재 결과를 검증한다.

## 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-5/validation/01_validate_cq_cypher.py`

## 판정 기준

| 판정 | 조건 |
|------|------|
| PASS | 행 수 ≥ CQ 별 `expected_min_rows` 이고 `guard_defects` 가 비어 있음 |
| WARN | 0 < 행 수 < `expected_min_rows` 이고 `guard_defects` 가 비어 있음 |
| FAIL | 행 수 0, 또는 `cq_anchor_guard.guard_defects` 가 CQ 의 식별자 · 스키마가 KG 에 없다고 알린 경우 |
| ERROR | Cypher 실행 중 예외 |

PASS 가 아닌 CQ 가 하나라도 있으면 exit 1 로 끝난다. `expected_min_rows` 는 CQ1-1 · CQ4-1 이 5, CQ2-5 가 10, CQ5-1 이 3, 나머지가 1이다.

## CQ 결과: PASS 18 / WARN 0 / FAIL 0 / ERROR 0

| CQ | 질문 | 행 수 | 판정 |
|----|------|------|------|
| CQ1-1 | Rel-17 에서 완료된 TR 목록 | 15 | PASS |
| CQ1-2 | TR 38.803 의 Scope | 1 | PASS |
| CQ1-3 | TR 38.785 의 Conclusions | 1 | PASS |
| CQ1-4 | Draft TR 목록 | 1 | PASS |
| CQ2-1 | TR 38.803 이 영향 준 TS | 4 | PASS |
| CQ2-2 | TR 38.860 의 ImpactType | 1 | PASS |
| CQ2-3 | NewTS 를 만든 TR | 4 | PASS |
| CQ2-4 | 절을 확장한 TR (ExtendSection) | 20 | PASS |
| CQ2-5 | TS 38.101-1 에 영향 준 TR (역방향) | 47 | PASS |
| CQ3-1 | NR RF 연구 TR 38.803 의 TS 영향 | 4 | PASS |
| CQ3-2 | FR2 확장 연구 TR 38.820 의 TS 영향 | 1 | PASS |
| CQ3-3 | NTN RF 연구 TR 38.863 의 TS 영향과 내용 | 1 | PASS |
| CQ4-1 | Rel-17 대상 TR 과 영향 유형 | 22 | PASS |
| CQ4-2 | IAB RF 연구 TR 38.809 의 상태와 범위 | 1 | PASS |
| CQ4-3 | RedCap RF 연구 TR 38.860 의 결론과 TS 반영 | 1 | PASS |
| CQ5-1 | TR 38.771 이 참조하는 TR | 3 | PASS |
| CQ5-2 | TR 38.803 을 참조하는 TR (역참조) | 6 | PASS |
| CQ5-3 | 가장 많이 참조되는 TR Top 5 | 5 | PASS |

CQ2-4 는 Cypher 에 `LIMIT 20` 이 있어 행 수가 20 에서 멈춘다. CQ3-2 · CQ4-3 은 행은 나오지만 일부 값이 비어 있다(README 의 알려진 한계).

## 데이터 파일

| 파일 | 내용 |
|------|------|
| `logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.json` | 입력. CQ 18개의 질문 · Cypher · `expected_min_rows` |
| `logs/tsg/RAN/formal/RAN4/phase-5/cq_cypher_results.json` | 출력. 판정 요약과 CQ 별 행 수 · 앞 3행 표본 · guard 결과 |
