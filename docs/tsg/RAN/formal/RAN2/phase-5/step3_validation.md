# Step-3: CQ Validation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

18개 Competency Question(CQ)의 Cypher 를 RAN2 Neo4j(7688)에서 직접 실행해 TR 온톨로지(Phase-5)를 검증한다. 스크립트는 `scripts/tsg/RAN/formal/RAN2/phase-5/validation/01_validate_cq_cypher.py` 이다.

판정은 CQ 마다 다음 순서로 한다.

1. 식별자 · 스키마 검사(`cq_anchor_guard.guard_defects`)에서 결함이 나오면 FAIL 이다. CQ 가 사용하는 레이블 · 관계 · 속성이 KG 에 없거나, CQ 에 명시된 식별자가 KG 에 없으면 결함이다.
2. 결과가 1행 이상이면 PASS 이다.
3. 0행이면 데이터셋에 `allow_zero: true` 가 있을 때만 PASS 이고, 아니면 NO_DATA 이다.

결과는 `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json` 에 쓰고, PASS 가 아닌 CQ 가 하나라도 있으면 종료 코드 1 로 끝난다.

## 검증 결과

저장된 `cq_cypher_results.json`의 2026-11-14 실행 기준이다. 아래 변경 이력의 초기 18/18 PASS와 실행 시점을 구분한다.

| CQ 그룹 | 설명 | CQ 수 | 결과 |
|---------|------|-------|------|
| CQ1. TR 연구현황분석 | TR 메타데이터 조회 (scope, conclusions, status) | 4 | 4/4 PASS |
| CQ2. TS 반영영향추적 | TR→TS 영향 관계 (impactType, impactedSection) | 5 | 5/5 PASS |
| CQ3. 기술별 영향범위 | 특정 기술의 영향 TS/Section 범위 | 3 | PASS 1 · NO_DATA 2 (TR-CQ-3-2, 3-3) |
| CQ4. 릴리스별 연구영향 | Release별 TR 분포 및 영향 | 3 | 3/3 PASS |
| CQ5. TR 간 참조관계 | TR 간 상호참조 (설계상 0건) | 3 | 3/3 PASS (0행, `allow_zero`) |
| **합계** | | **18** | **PASS 16 · NO_DATA 2 · FAIL 0** |

### CQ5 가 0행인 이유

RAN2 TR 8개의 References 절(8/8 탐지)이 인용한 TR 중 이 코퍼스에 있는 것은 0건이다(`01_parse_tr_docs.py` 의 `extract_tr_references` 실측). 그래서 `REFERENCES_TR` 이 없고 CQ5 세 개는 0행을 돌려준다.

데이터셋은 이 세 CQ 에 두 가지를 적어 둔다.

- `allow_zero: true` — 0행을 PASS 로 본다.
- `absent_by_design: ["relationship:REFERENCES_TR"]` — 이 관계가 KG 에 없는 것을 스키마 결함으로 세지 않는다. 반대로 KG 에 `REFERENCES_TR` 이 생기면 선언이 낡은 것이므로 결함으로 세어 FAIL 이 된다.

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json` | 테스트 데이터셋 (18개 CQ) |
| `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json` | CQ 별 판정 · 행 수 · 가드 결함 · 샘플 5행 |

## 관련 문서

- [Phase-5 README](README.md)
- [Step-1: TR Parsing](step1_tr_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs%28TR%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-02 | CQ 데이터셋 설계 (5개 카테고리, 18개 CQ) |
| 2026-04-02 | Direct Cypher 검증 18/18 PASS |
| 2026-04-02 | 전 Phase 회귀 124/124 PASS |
