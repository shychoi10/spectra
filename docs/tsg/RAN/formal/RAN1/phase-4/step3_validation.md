# Step-3: CQ Validation

## 개요

페르소나 시나리오 기반 15개 Competency Question(CQ)으로 RAN1 CR 확장 Knowledge Graph(Phase-4)의 조회 경로를 검사한다. 질문은 설계 당시의 CR·회의 식별자를 사용한다. 현재 실행 결과는 로컬 `cq_cypher_results.json`에서 확인하며, 아래 15/15 수치는 2026-02-03의 실행 기록이다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 3-1 | CQ Cypher 검증 (15개) | 현재 제공하는 실행 경로 |
| 3-2 | LLM 답변 리포트 생성 | 아래 「이전 LLM 답변 리포트 기록」에 당시 결과 보존 |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |
| 답변 언어 | 한국어 |

## 당시 검증 결과 (2026-02-03)

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 15개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 (0%) |
| 실패 (FAIL) | 0개 (0%) |
| **당시 CQ PASS 비율** | **100%** |

현행 검증기는 결과 행과 식별자·스키마 가드를 대조한다. 가드 결함은 `FAIL`,
가드 결함 없이 반환 행이 있으면 `PASS`, 빈 결과는 `NO_DATA`, 조회 예외는 `ERROR`다.
전체 CQ가 `PASS`이면 종료 코드 0, 그 외에는 1이며 빈 질문 목록도 오류로 종료한다.
반환 행이 있는 집계 결과는 0을 담을 수도 있으므로, 질문의 의미·기대값·승인 근거는
실제 반환값과 원문을 함께 확인한다. 이 비율은 CQ별 행·가드 판정 비율이다.

## CQ 카테고리별 결과

| 카테고리 | 설명 | CQ 수 | 결과 |
|----------|------|--------|------|
| CQ1_CR변경근거 | CR 변경 이유·요약·영향 분석 | 3 | 3/3 PASS |
| CQ2_CrossSpec영향 | Cross-Spec 영향 범위 분석 | 4 | 4/4 PASS |
| CQ3_CRPack분석 | CR Pack 구성·TSG 제출 분석 | 3 | 3/3 PASS |
| CQ4_연계분석 | Resolution→CR→TS 연계 추적 | 5 | 5/5 PASS |
| **합계** | | **15** | **15/15 (100%)** |

## CQ 데이터셋 설계

### 버전

v3.0 (설계 당시 데이터·페르소나 시나리오 기반)

### 대상 페르소나

| 페르소나 | 핵심 니즈 |
|----------|----------|
| 표준 엔지니어 | CR 변경 근거·영향 분석 |
| WG 의장/라포르터 | CRPack 구성·회의 결과 종합 |
| 시스템 아키텍트 | Cross-Spec 연쇄 영향 파악 |
| 기업 대표 | 자사 기고문의 Cross-Spec 영향 추적 |

### 질문 설계 원칙

1. **설계 당시 데이터 기준** — Rel-19, RAN#109와 지정 CR을 활용한다. 「최근·최신」을 담은 CQ의 현행 쿼리는 `tdocNumber DESC`와 `LIMIT`으로 범위를 고르므로 실제 회의·판본 시점은 반환값에서 확인한다.
2. **실제 시나리오 기반** - 특정 CR 번호(R1-2504971 등) 지정
3. **Phase 1-3 연계** - Resolution→CR→TS 전체 추적 CQ
4. **Cross-Spec 분석** - 영향 유형(Core/Test/O&M) 구분

CQ4-2·CQ4-5의 승인 조회는 해당 Resolution에서 대상 CR로 연결된
`DecisionDisposition`의 `dispositionCode=agreed`와 `evidenceStatus=source_verified`를
요구한다. 기술적 승인 의미는 그 대상과 원문 근거 범위를 함께 대조한다.

### 질문 유형 예시

| CQ | 예시 질문 |
|----|----------|
| CQ1-1 | "LP-WUS/WUR 도입을 위해 5개 Spec에 영향을 주는 CR R1-2504971의 변경이 필요한 구체적 이유는?" |
| CQ2-4 | "Cross-Spec 영향 범위가 가장 넓은 CR Top 10과 영향 Spec 수는?" |
| CQ3-3 | "RAN#109 회의에 제출된 CR Pack 목록과 각 Pack에 포함된 CR 수는?" |
| CQ4-2 | "Resolution AGR-115-7.1-004가 승인한 CR들의 변경 근거와 내용 요약은?" |

## 이전 LLM 답변 리포트 기록

2026-02-03에는 15개 CQ의 질문·Cypher·결과 테이블을 외부 LLM API에 제공해 한국어 답변 리포트를 생성했다(당시 538행). 출처 표에는 `reasonForChange`와 `summaryOfChange`를 각각 80자까지 표시했다. 이 기록은 당시 생성 절차이며, 현행 모델 실행은 [AGENTS.md](../../../../../../AGENTS.md) §1.2를 따른다. 현재 CQ 검증 근거는 아래 Cypher 결과 파일이다.

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py` | CQ 데이터셋 생성 | 1번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/validation/02_validate_cq_cypher.py` | CQ Cypher 검증 | 2번째 |

## 실행 방법

RAN1 Neo4j에 Phase 1~4 입력을 준비한 환경에서 실행한다. 아래 명령은 로컬 로그를 생성·갱신한다.

```bash
# 1. CQ 데이터셋 생성
python3 scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py

# 2. CQ Cypher 검증
python3 scripts/tsg/RAN/formal/RAN1/phase-4/validation/02_validate_cq_cypher.py
```

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-4/cq_test_dataset.json` | 테스트 데이터셋 v3.0 (15개 CQ) |
| `logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json` | Cypher 직접 검증 결과 |

## 관련 문서

- [Phase-4 README](README.md)
- [Step-1: CR Parsing](step1_cr_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [CR Ontology Spec](design-spec/tdoc_ontology_specs%28CR%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-03 | CQ 데이터셋 v3.0 설계 (4개 카테고리, 15개 CQ) |
| 2026-02-03 | Direct Cypher 검증 15/15 PASS (100%) |
| 2026-02-04 | **출처 테이블 개선 (v3.1)**: CR reasonForChange/summaryOfChange 미리보기 추가 |
