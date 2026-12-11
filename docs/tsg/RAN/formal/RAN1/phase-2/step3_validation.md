# Step-3: CQ Validation

## 개요

페르소나 시나리오 기반 34개 Competency Question(CQ, v3.0)의 Cypher 쿼리를 `01_validate_cq_cypher.py`로 Neo4j에 직접 실행하여 데이터 정합성을 검증한다. 현재 실행 경로는 Direct Cypher 검증이다.

## Stage

| Stage | 내용 | 상태 |
|----------|------|------|
| 3-1 | Cypher 직접 검증 (34개, v3.0) | ✅ 완료 (100%) |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |

## 기존 검증 결과 (v3.0)

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 34개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 (0%) |
| 실패 (FAIL) | 0개 (0%) |
| **쿼리 성공률** | **100%** |

**당시 결과**: 34개 CQ 전체 PASS (v3.0). 현행 실행기는 쿼리 실행과 guard 검사를 함께 적용하며, 결과 행이 있는 CQ를 PASS로 센다. 모든 CQ가 PASS이면 CLI 0, NO_DATA 또는 FAIL이 있으면 CLI 1을 반환한다. 이 판정 범위는 질의 실행·구조 정합성이며, 답변의 의미는 원문과 대조한다.

## CQ 카테고리별 결과 (v3.0)

| 카테고리 | 쿼리 수 | 성공 | 성공률 |
|----------|---------|------|--------|
| CQ1_Resolution조회 | 7 | 7 | 100% |
| CQ2_Tdoc-Resolution추적 | 5 | 5 | 100% |
| CQ3_회사기여도 | 6 | 6 | 100% |
| CQ4_기술주도권분석 | 3 | 3 | 100% |
| CQ5_기술트렌드 | 13 | 13 | 100% |
| **총계** | **34** | **34** | **100%** |

## Spec §8: content vs contentWithEquations 사용 규칙

CQ 쿼리에서 Resolution 본문을 다룰 때 따라야 하는 Spec §8 규칙은 다음과 같다. 현재 CQ 데이터셋은 이 규칙을 적용하지 않는다(아래 참고).

| 단계 | 필드 | 이유 |
|------|------|------|
| **검색 (WHERE)** | `content` | 수식 자리를 `[EQUATION]` 마커로 표현한 본문에 텍스트 조건 적용 |
| **답변/렌더링 (RETURN)** | `COALESCE(contentWithEquations, content)` | 수식 본문이 있으면 LaTeX 포함 값, 그 외에는 기본 본문 |

### COALESCE 패턴

`contentWithEquations`가 NULL인 Resolution(수식 미포함)을 안전하게 처리:

```cypher
// Spec §8 준수: WHERE=content, RETURN=COALESCE(contentWithEquations, content)
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber = 'RAN1#112'
  AND a.content CONTAINS 'MIMO'
RETURN a.resolutionId, COALESCE(a.contentWithEquations, a.content)
```

CQ 데이터셋 v3.0 34개 쿼리 중 24개가 Resolution 본문(`content`)을 RETURN하며, 나머지 10개는 집계/카운트 쿼리. 이 24개는 위 COALESCE 패턴을 쓰지 않고 `content` 를 그대로 돌려준다(데이터셋의 `cypher` 에 `COALESCE` · `contentWithEquations` 0건).

## 테스트 데이터셋 v3.0 설계

### 페르소나

3가지 업무 페르소나 기반 시나리오:
- **전략/기획팀**: 회의 결과 파악, 기술 트렌드 분석, 경쟁사 동향
- **IP/특허팀**: 기고의 표준 반영 여부, 기여 증거 확보
- **표준화 엔지니어**: 특정 기술 결정사항 추적, 후속 작업 파악

### 질문 카테고리 (5종, 34개)

| 카테고리 | 수 | 주요 검증 포인트 |
|----------|-----|-----------------|
| CQ1_Resolution조회 | 7 | 회의별/Agenda별 Resolution 조회, 타입별 필터링 |
| CQ2_Tdoc-Resolution추적 | 5 | Tdoc↔Resolution 관계 추적, 참조 검색 |
| CQ3_회사기여도 | 6 | 회사별 기여 집계, Resolution 참여 분석 |
| CQ4_기술주도권분석 | 3 | 기술 영역별 주도 회사 식별 |
| CQ5_기술트렌드 | 13 | 시계열 기술 변화, 키워드 기반 추세 분석 |

「주의」 질문과 Cypher 가 같은 것을 묻도록 다음을 지킨다.

- 기술 영역으로 의제를 고르는 CQ1-1 · CQ3-3 · CQ4-1 은 의제 번호를 고정하지 않고 의제 설명(`agendaDescription`)에 MIMO 가 들어간 의제와 그 하위 의제(`= p.agendaNumber OR STARTS WITH p.agendaNumber + '.'`)를 회의마다 고른다. RAN1 의 MIMO 의제는 60개 회의에 걸쳐 39가지 번호로 나타난다. 예전 데이터셋에서 고정한 7.1 은 RAN1#115 에서 "Maintenance on NR Releases 15 – 16" 이고, 그 회의의 MIMO 의제는 8.1 · 8.16.1 이다.
- CQ3-2 의 비율은 분자와 분모를 같은 단위로 센다. 분자는 Agreement 가 참조한 그 회사 Tdoc 수(`count(DISTINCT t2)`), 분모는 그 회사 Tdoc 수다. Samsung 은 8,813건 중 449건으로 5.1% 이다. Agreement 수(372)를 Tdoc 수로 나누면 단위가 다른 두 수의 비가 된다.
- 시간 추이를 묻는 CQ5-1 은 최신 회의부터 정렬한다(`meetingNumberInt DESC`, 동률은 `resolutionId ASC`). 오래된 순(ASC)은 질문에 「처음부터 · 초기 · 오래된 순」이 있을 때만 쓴다(`docs/capability/answer/standards/query_standards.md`).

## 교훈 (초기 버전 v1.0~v2.0에서 학습)

초기 CQ 설계(v1.0~v2.0) 과정에서 관계명·속성명 버그를 다수 경험. v3.0에서 전면 재설계하여 해결.

- Neo4j 관계명은 UPPER_SNAKE_CASE 사용 (Spec의 camelCase와 별개)
- JSON-LD의 데이터 속성(`tdoc:`)과 관계 속성(접두사 없음) 구분 필요
- CQ 쿼리 작성 시 실제 DB 스키마와 일치 여부 검증 필수

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/validation/01_validate_cq_cypher.py` | Cypher 직접 검증 (데이터 정합성) | 1번째 |

## 실행 방법

```bash
# 1. Cypher 직접 검증 (데이터 정합성)
python3 scripts/tsg/RAN/formal/RAN1/phase-2/validation/01_validate_cq_cypher.py

```

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.json` | 테스트 데이터셋 v3.0 (34개 CQ) |
| `logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json` | Cypher 직접 검증 결과 |

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-22 | 초기 검증 (55% → 스키마 충돌 해결 후 99%) |
| 2026-01-23 | DB 포트 수정 (7688→7687), NO_DATA 상태 추가 |
| 2026-01-23 | 테스트 데이터셋 v1.0~v2.0 초기 설계 및 반복 개선 |
| 2026-02-03 | **테스트 데이터셋 v3.0** — 페르소나 시나리오 기반 34개 CQ 재설계, 34/34 PASS |
| 2026-02-03 | 01_validate_cq_cypher.py 추가 (Direct Cypher 검증) |
| 2026-02-12 | **Spec 정비**: v8.0 잔여 정리, v3.0 기준 문서 통일 |
| 2026-02-12 | **파서 임베딩 테이블 수정 후 재검증**: Cypher 34/34 PASS |
