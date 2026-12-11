# 작업 5: Orchestrator + Validation

V-0 실제 대상 대조와 Spec §4.1 V-1~V-4 사전 검사와 §5.3 CQ 사후 검증을 Meeting Pipeline에 통합한다.

## 설계 (Spec §4.1, §5.3 기반)

### V-0: 설정과 실제 적재 대상 대조

연결·수집·상태 저장 전에 조회 설정과 Task별 적재 대상을 대조한다. Task 2·3은 WG 기본 Neo4j, Task 4는 Qdrant localhost:6333을 사용한다. 설정 방법은 [작업 2](step2_config-system.md)를 따른다.

### V-1: KG·VDB 연결 확인 (사전 검사)

파이프라인 실행 전 Neo4j와 Qdrant 연결 가능 여부를 확인한다. 연결 실패 시 실행을 거부한다.

| 대상 | 확인 방법 | 실패 시 |
|------|----------|---------|
| Neo4j | Cypher `RETURN 1` 실행 | 실행 거부, 연결 오류 보고 |
| Qdrant | `get_collections()` 호출 | 실행 거부, 연결 오류 보고 |

### V-4: 벡터 공간 일치 확인

이번 실행에 Task 4 가 들어 있을 때만 `validation/pre_check.py` 의 `check_embedding_space()` 를 부른다. `ran1_tdoc_chunks` 의 실제 벡터 차원(Qdrant)과 선언된 인코더 차원을 견주고, 다르거나 선언이 없거나 Qdrant 에 닿지 못하면 중단한다. 컬렉션이 없으면 로그를 남기고 통과.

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
```

현재 `run_all()`은 CQ를 모두 통과하고 결과 저장과 검증기 종료까지 마친 뒤 완료를 기록한다. CQ 실패·오류는 `partial`과 종료 코드 1로 전달한다. Neo4j 조회는 READ 세션의 `execute_read()` 안에서 결과를 읽는다.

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
| `scripts/tsg/RAN/formal/RAN1/phase-10/validation/pre_check.py` | V-1 연결 확인 (Neo4j + Qdrant) · V-4 벡터 공간 확인 (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN1/phase-10/validation/post_validate.py` | §5.3 CQ 검증 쿼리 |
| `scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py` | V-1/V-4/CQ 통합 (기존 파일 수정) |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# CQ 사후 검증만 실행 (기처리 회의 상태 확인)
python3 -m pipelines.meeting_pipeline RAN1#122b --validate-only

# 전체 파이프라인에 V-1 + CQ 포함 (기본 동작)
python3 -m pipelines.meeting_pipeline RAN1#123
```

## 기존 검증 기록

### 단위 검증

- import + 데이터 구조: pre_check, post_validate 모두 정상
- PreCheckResult: all_ok 논리 (neo4j=OK+qdrant=FAIL → all_ok=False) 정상
- ValidationReport: pass/fail 집계 정상
- skip_connections 모드: all_ok=True (V-1 건너뜀)

### V-1 연결 검사

- Neo4j/Qdrant 미실행 시: Connection refused 감지 + 정확한 오류 보고
- dry-run 모드: V-1 건너뜀 → validate() 정상 통과

### 통합 검증

- 시나리오 C dry-run: FTP 감지(1개) → V-1 skip → Task 1~4 dry-run → 완료. state 58개 유지
- V-2 범위 밖: RAN1#200 → REJECT 정상
- --validate-only: CQ 실행 시도 → 서버 미실행으로 FAIL 보고 (정상 동작)

### CQ 검증 결과 (RAN1#124b, 과거 기록)

아래 값은 `RAN1#124b`를 시나리오 A로 실행했다는 기존 기록에서 옮긴 표다. 원본 회의별 검증 리포트는 현재 디스크에 없고, `update_history.json`에는 `13/13 PASS` 요약 한 건만 남아 있다. 이번 검토에서는 항목별 값을 다시 측정하지 않았다. `--validate-only`로 새 검증을 실행할 수 있다는 사실은 과거 표의 재현을 확인했다는 뜻이 아니다.

| CQ | 항목 | 실측값 |
|----|------|------|
| K1 | Meeting 노드 존재 | 1 |
| K2 | TDoc 수 | 1,729 |
| K2a | Phase-1 기타 노드 | Company=96, Contact=269, WI=52, AI=64, Rel=5, Spec=7 |
| K3 | Resolution 수 | 329 |
| K3a | Summary·SessionNotes | Summary=123, SessionNotes=23 |
| K3b | Figure·Table·Chart | Figure=1, Table=35, Chart=0 |
| K4 | TDoc→Meeting 무결성 | candidates=1,729, linked=1,729, unlinked=0 |
| K5 | TDoc 중복 없음 | 0 |
| K6 | Resolution 중복 없음 | 0 |
| V1 | VDB 포인트 수 | 24,699 |
| V2 | 필수 메타데이터 무결성 | total=24,699, missing=0 |
| V3 | KG·VDB 연결 키와 미적재 사유 집계 | kg=1,729, vdb=1,661, vdb_only=0, kg_only=68 (미제출 23, 파서범위밖 43, 빈본문 2) |
| V4 | VDB 중복 없음 | total=24,699, unique=24,699, dup=0 |

V3 는 두 수가 같기를 요구하지 않는다. KG-only 68건 하나하나에 잴 수 있는 이유를
붙이고, 이유가 붙지 않는 잔여가 있거나 분류할 코퍼스 트리가 없으면 FAIL 이다.

### CQ 검증 결과 (RAN1#123, 과거 기록)

아래는 위 실측 이전에 보고돼 있던 값이다. 그 시점의 원본 증거는 커밋되지 않았고
`RAN1#123` 으로는 재현하지 않았다. 기록으로만 남긴다. V3 행이 `vdb_only=0` 만 담고
있는 것은 당시 검사가 한 방향만 쟀기 때문이며, KG-only 80건의 미적재 사유는 집계되지 않았다.

| CQ | 항목 | 당시 보고 수치 |
|----|------|------|
| K1 | Meeting 노드 존재 | 1 |
| K2 | TDoc 수 | 1,419 |
| K2a | Phase-1 기타 노드 | Company=91, Contact=225, WI=74, AI=50, Rel=6, Spec=11 |
| K3 | Resolution 수 | 328 |
| K3a | Summary·SessionNotes | Summary=98, SessionNotes=16 |
| K3b | Figure·Table·Chart | Figure=1, Table=67, Chart=0 |
| K4 | TDoc→Meeting 무결성 | linked=1,419, unlinked=0 |
| K5 | TDoc 중복 없음 | 0 |
| K6 | Resolution 중복 없음 | 0 |
| V1 | VDB 포인트 수 | 17,164 |
| V2 | 필수 메타데이터 무결성 | missing=0 |
| V3 | KG-VDB 연결 키 일치(당시 이름) | kg=1,419, vdb=1,339, vdb_only=0 |
| V4 | VDB 중복 없음 | dup=0 |

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-2 | `pre_check.py` Neo4j/Qdrant driver 예외 시 close 미호출 | `try/finally` 패턴 |
| W-3 | CQ-K2a/K3a/K3b 미구현 | 3개 CQ 메서드 추가 |
| W-4 | `fail_task()`가 `tasks_completed`에서 실패 Task 미제거 | 실패 Task 제거 로직 추가 |
| CQ 관계명 | K2a/K3a/K3b Cypher 관계명이 실제 Neo4j 스키마와 불일치 | TTL 기준 관계명으로 수정 |
| close 멱등 | `post_validate.py` 이중 close 호출 시 에러 | `self._driver = None` 추가 |
| dotenv | `config_loader.py`에서 `.env` 미로드 → Neo4j 인증 실패 | `load_dotenv(PROJECT_ROOT / ".env")` 추가 |
