# 작업 5: Orchestrator + Validation

RAN5의 사전 검사와 CQ 검증 절차를 설명합니다. 실행 결과는 대상 회의와 실행 조건을 함께 확인합니다.

Spec §4.1 V-1~V-4 사전 검사와 §5.3 CQ 사후 검증을 Meeting Pipeline에 통합한다.

## 설계 (Spec §4.1, §5.3 기반)

### V-1: KG·VDB 연결 확인 (사전 검사)

파이프라인 실행 전 Neo4j와 Qdrant 연결 가능 여부를 확인한다. 연결 실패 시 실행을 거부한다.

| 대상 | 확인 방법 | 실패 시 |
|------|----------|---------|
| Neo4j | Cypher `RETURN 1` 실행 | 실행 거부, 연결 오류 보고 |
| Qdrant | `get_collections()` 호출 | 실행 거부, 연결 오류 보고 |

### V-4: 벡터 공간 일치 확인

이번 실행에 Task 4 가 들어 있을 때만 `validation/pre_check.py` 의 `check_embedding_space()` 를 부른다. `ran5_tdoc_chunks` 의 실제 벡터 차원(Qdrant)과 선언된 인코더 차원을 견주고, 다르거나 선언이 없거나 Qdrant 에 닿지 못하면 중단한다. 컬렉션이 없으면 로그를 남기고 통과.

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
| CQ-V3 | KG-VDB 연결 키 회계 | Cypher + Qdrant 교차 |
| CQ-V4 | VDB 중복 포인트 없음 | Qdrant scroll |

CQ-K3a는 Summary·SessionNotes, CQ-K3b는 Figure·Table·Chart를 조회합니다. RAN5 Phase-2 적재기는 Conclusion·Table·Figure를 생성하므로, Summary·SessionNotes·Chart의 0건은 해당 적재기의 생성 범위와 함께 해석합니다. 현재 K3a·K3b는 조회 결과가 있으면 0건도 통과합니다.

### 통합 흐름

```
V-0 (실제 대상 대조) → V-1 (연결 확인) → V-2 (파라미터) → V-4 (벡터 공간, Task 4 포함 시) → V-3 (단일 Task의 선행 조건)
→ Task 실행 → 전체 실행(A·C)은 CQ·결과 저장 → 통과 시 회의 완료·성공 이력 기록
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
| `scripts/tsg/RAN/formal/RAN5/phase-10/validation/pre_check.py` | V-1 연결 확인 (Neo4j + Qdrant) · V-4 벡터 공간 확인 (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN5/phase-10/validation/post_validate.py` | §5.3 CQ 검증 쿼리 |
| `scripts/tsg/RAN/formal/RAN5/phase-10/pipelines/meeting_pipeline.py` | V-1/V-4/CQ 통합 (기존 파일 수정) |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-10

# CQ 사후 검증만 실행 (기처리 회의 상태 확인)
python3 -m pipelines.meeting_pipeline RAN5#110 --validate-only

# 전체 파이프라인에 V-1 + CQ 포함 (기본 동작)
python3 -m pipelines.meeting_pipeline RAN5#111
```

## RAN5 실행 기록

기존 `validation_RAN5_110.json`은 RAN5#110의 CQ 13개를 통과로 기록합니다. 누적 `update_history.json`의 98건은 모두 단일 Task 재실행인 시나리오 B이며 CQ 결과가 `N/A`입니다. 이 기록과 현재 검증 실행을 구분하며, 세부 수치와 실행 범위는 [파이프라인 실행 이력](step4_meeting-pipeline.md#실행-이력-e2e)에서 확인합니다.

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-2 | `pre_check.py` Neo4j/Qdrant driver 예외 시 close 미호출 | `try/finally` 패턴 |
| W-3 | CQ-K2a/K3a/K3b 미구현 | 3개 CQ 메서드 추가 |
| W-4 | `fail_task()`가 `tasks_completed`에서 실패 Task 미제거 | 실패 Task 제거 로직 추가 |
| CQ 관계명 | K2a/K3a/K3b Cypher 관계명이 실제 Neo4j 스키마와 불일치 | TTL 기준 관계명으로 수정 |
| close 멱등 | `post_validate.py` 이중 close 호출 시 에러 | `self._driver = None` 추가 |
| dotenv | `config_loader.py`에서 `.env` 미로드 → Neo4j 인증 실패 | `load_dotenv(PROJECT_ROOT / ".env")` 추가 |

## 현재 읽기 검증과 판단 대기

Neo4j 사전·사후 조회는 READ 세션의 읽기 트랜잭션에서 결과를 끝까지 읽도록 수정했으며, Cypher와 CQ 기준은 그대로 유지했습니다. 벡터 설정 응답의 자료형·필드 또는 size가 잘못되면 오류 결과를 돌려줍니다. 기존 #110 결과는 포인트 4,928·KG TDoc 1,540·VDB TDoc 1,417·KG-only 123건이며, 현 코드와 DB를 다시 실행한 결과가 아닙니다. 당시 초대형 문서 1건을 인정한 판정과 현 코드의 사유 분류도 동일하다고 단정하지 않습니다.

CQ-K2의 1건 이상 기준과 Spec의 입력 개수 대조, K2a의 WorkingGroup 누락, K3a·K3b의 0건 통과, K4의 빈 후보 통과, V2의 필터 밖 누락, V4의 chunkId 없는 포인트 제외, 검증 묶음 중 예외 시 앞선 결과가 사라지는 문제는 판단 대기에 남겼습니다. CQ 실패·ERROR는 전체 완료를 기록하지 않고 `partial`과 종료 코드 1로 전달하도록 수정했습니다.
