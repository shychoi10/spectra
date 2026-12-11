# Step-3: CQ Validation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

18개 Competency Question(CQ)을 RAN3 Neo4j(7689)에 Cypher 로 직접 실행해 TR 온톨로지(Phase-5) 적재 결과를 검증한다. 검증 범위는 Phase-5 CQ 18개이며, 다른 Phase 의 CQ 는 이 단계에서 다시 돌리지 않는다.

## Stage

| Stage | 내용 |
|-------|------|
| 3-1 | CQ Cypher 검증 (18개) |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |
| Neo4j Port | 7689 (RAN3 전용) |

## 판정 기준

`scripts/tsg/RAN/formal/RAN3/phase-5/validation/01_validate_cq_cypher.py` 가 CQ 마다 다음과 같이 판정한다.

| 판정 | 조건 |
|------|------|
| PASS | 반환 행 수 ≥ `expected_min_rows` (값이 없으면 1) |
| WARN | 행은 있지만 `expected_min_rows` 보다 적다 |
| FAIL | 반환 행이 0 이거나, `cq_anchor_guard.guard_defects` 가 CQ 에 명시된 식별자·스키마가 KG 에 없다고 보고했다 |
| ERROR | 쿼리 실행 중 예외 |

PASS 가 아닌 CQ 가 하나라도 있으면(WARN 포함) 종료 코드는 1 이다.

## 검증 결과

`cq_cypher_results.json` 의 집계다.

| 판정 | 수 |
|------|----|
| PASS | 18 |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |

## CQ 카테고리별 결과

| CQ 그룹 | 설명 | CQ 수 | 결과 |
|---------|------|-------|------|
| CQ1. TR 연구현황분석 | TR 메타데이터 조회 (scope, conclusions, status) | 4 | 4/4 PASS |
| CQ2. TS 반영영향추적 | TR->TS 영향 관계 (impactType, impactDescription) | 5 | 5/5 PASS |
| CQ3. 기술별 영향범위 | 특정 TR 이 영향 준 TS 와 영향 내용 | 3 | 3/3 PASS |
| CQ4. 릴리스별 연구영향 | Release별 TR 분포 및 영향 | 3 | 3/3 PASS |
| CQ5. TR 간 참조관계 | TR 간 상호참조 | 3 | 3/3 PASS |
| **합계** | | **18** | **18/18 PASS** |

### CQ5 행 수 기준

RAN3 TR 12개의 References 절이 인용한 TR 중 이 코퍼스에 있는 것은 2건이다(38.806→38.801 · 38.816→38.801). `01_parse_tr_docs.py` 의 `extract_tr_references` 가 referencesTR 을 뽑고 `01_load_tr_ontology.py` 의 `create_references_tr` 가 적재한다. CQ5-1(outgoing) · 5-2(incoming) 는 두 쌍을 행으로 돌려주므로 `expected_min_rows = 2` 다.

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.json` | 테스트 데이터셋 (18개 CQ) |
| `logs/tsg/RAN/formal/RAN3/phase-5/cq_cypher_results.json` | CQ 별 판정 · 행 수 · 가드 결함과 집계 (`01_validate_cq_cypher.py` 출력) |

## 관련 문서

- [Phase-5 README](README.md)
- [Step-1: TR Parsing](step1_tr_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs%28TR%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | CQ 데이터셋 설계 (5개 카테고리, 18개 CQ) |
| 2026-04-06 | Direct Cypher 검증 18/18 PASS |
