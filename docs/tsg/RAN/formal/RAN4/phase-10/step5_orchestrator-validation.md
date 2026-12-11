# 작업 5: Orchestrator + Validation

Spec §4.1 V-1~V-4 사전 검사와 §5.3 CQ 사후 검증을 Meeting Pipeline에 통합한다.

## 설계 (Spec §4.1, §5.3 기반)

### V-1: KG·VDB 연결 확인 (사전 검사)

파이프라인 실행 전 Neo4j와 Qdrant 연결 가능 여부를 확인한다. 연결 실패 시 실행을 거부한다.

| 대상 | 확인 방법 | 실패 시 |
|------|----------|---------|
| Neo4j | Cypher `RETURN 1` 실행 | 실행 거부, 연결 오류 보고 |
| Qdrant | `get_collections()` 호출 | 실행 거부, 연결 오류 보고 |

### V-4: 벡터 공간 일치 확인

이번 실행에 Task 4 가 들어 있을 때만 `validation/pre_check.py` 의 `check_embedding_space()` 를 부른다. `ran4_tdoc_chunks` 의 실제 벡터 차원(Qdrant)과 선언된 인코더 차원을 견주고, 다르거나 선언이 없거나 Qdrant 에 닿지 못하면 중단한다. 컬렉션이 없으면 로그를 남기고 통과.

### §5.3 CQ: 사후 검증 쿼리

파이프라인 완료 후 KG·VDB 상태를 확인하는 자동 검증.

| CQ | 목적 | 쿼리 유형 |
|----|------|----------|
| CQ-K1 | Meeting 노드 존재 확인 | Cypher |
| CQ-K2 | TDoc 수 확인 | Cypher |
| CQ-K2a | Phase-1 기타 노드 (Company·Contact·WorkItem·AgendaItem·Release·Spec) | Cypher |
| CQ-K3 | Resolution 수 확인 | Cypher |
| CQ-K3a | Summary·SessionNotes 확인 | Cypher |
| CQ-K3b | Embedded Content (Figure·Table·Chart) 확인 | Cypher |
| CQ-K4 | TDoc→Meeting 관계 무결성 | Cypher |
| CQ-K5 | TDoc 중복 없음 | Cypher |
| CQ-K6 | Resolution 중복 없음 | Cypher |
| CQ-V1 | VDB 포인트 수 확인 | Qdrant filter |
| CQ-V2 | 필수 메타데이터 무결성 | Qdrant scroll |
| CQ-V3 | KG·VDB 연결 키와 미적재 사유 집계 | Cypher + Qdrant 교차 |
| CQ-V4 | VDB 중복 포인트 없음 | Qdrant scroll |

### 통합 흐름

```
V-0 (실제 대상 대조) → V-1 (연결 확인) → V-2 (파라미터) → V-4 (벡터 공간, Task 4 포함 시) → V-3 (단일 Task의 선행 조건)
→ Task 실행 → 전체 실행(A·C)은 CQ·결과 저장 → 통과 시 회의 완료·성공 이력 기록

CQ 실패·오류는 partial 이력과 종료 코드 1로 전달한다. 완료 표시는 모든 CQ 통과·결과 저장·검증기 종료 뒤 기록한다.
```

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §4.1 V-1 | `pre_check.py` — Neo4j `RETURN 1` + Qdrant `get_collections()` |
| §4.1 V-4 | `validate(tasks=...)` — Task 4 포함 시 `pre_check.check_embedding_space()` 호출 |
| §5.3 CQ-K1~K6, K2a, K3a, K3b | `post_validate.py` — Cypher 9개 검증 쿼리 |
| §5.3 CQ-V1~V4 | `post_validate.py` — Qdrant 4개 검증 쿼리 |
| §4.1 검증 모드 | `--dry-run` — V-1 건너뜀 + subprocess 건너뜀 + state 불변 |
| §5.3 독립 실행 | `--validate-only` — 파이프라인 없이 CQ만 실행 |

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-10/validation/pre_check.py` | V-1 연결 확인 (Neo4j + Qdrant) · V-4 벡터 공간 확인 (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN4/phase-10/validation/post_validate.py` | §5.3 CQ 검증 쿼리 |
| `scripts/tsg/RAN/formal/RAN4/phase-10/pipelines/meeting_pipeline.py` | V-1/V-4/CQ 통합 (기존 파일 수정) |

## 사용법

```bash
# CQ 사후 검증만 실행 (기처리 회의 상태 확인)
python3 -m pipelines.meeting_pipeline RAN4#119 --validate-only

# 전체 파이프라인에 V-1 + CQ 포함 (기본 동작)
python3 -m pipelines.meeting_pipeline RAN4#119
```

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-2 | `pre_check.py` Neo4j/Qdrant driver 예외 시 close 미호출 | `try/finally` 패턴 |
| W-3 | CQ-K2a/K3a/K3b 미구현 | 3개 CQ 메서드 추가 |
| W-4 | `fail_task()`가 `tasks_completed`에서 실패 Task 미제거 | 실패 Task 제거 로직 추가 |
| CQ 관계명 | K2a/K3a/K3b Cypher 관계명이 실제 Neo4j 스키마와 불일치 | TTL 기준 관계명으로 수정 |
| close 멱등 | `post_validate.py` 이중 close 호출 시 에러 | `self._driver = None` 추가 |
| 인증 | 환경 설정을 읽는 경로 | 공통 credentials의 neo4j_auth 사용. 인증값은 출력하지 않음 |

## 직접 검토 메모

연결 검사와 사후 Cypher는 READ 세션의 execute_read에서 결과를 읽습니다. V-4의 잘못된 JSON 구조와 숫자가 아닌 차원은 검사 실패로 반환하며 예외로 빠져나가지 않습니다. CQ-K3의 draft 처리, K2의 개수 기준, K3a/K3b의 0건 처리와 V3 분류 기준은 [README의 CQ 설명](README.md#cq-사후-검증)을 따릅니다.
