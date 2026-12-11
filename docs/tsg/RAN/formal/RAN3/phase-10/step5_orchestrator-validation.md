# 작업 5: Orchestrator + Validation (RAN3)

Spec §4.1 V-1~V-4 사전 검사와 §5.3 CQ 사후 검증을 RAN3 Meeting Pipeline에 통합한다. 검증 항목 13개는 RAN1 Phase-10과 동일한 커버리지이지만, Neo4j는 7689, Qdrant 컬렉션은 `ran3_tdoc_chunks` 기준으로 실행한다.

## 설계 (Spec §4.1, §5.3 기반)

### V-1: KG·VDB 연결 확인 (사전 검사)

| 대상 | 확인 방법 | 실패 시 |
|------|----------|---------|
| Neo4j (bolt://localhost:7689) | Cypher `RETURN 1` 실행 | 실행 거부 |
| Qdrant (localhost:6333) | `get_collections()` 호출 성공 확인 | 실행 거부 |

### V-4: 벡터 공간 일치 확인

이번 실행에 Task 4 가 들어 있을 때만 `validation/pre_check.py` 의 `check_embedding_space()` 를 부른다. `ran3_tdoc_chunks` 의 실제 벡터 차원(Qdrant)과 선언된 인코더 차원을 견주고, 다르거나 선언이 없거나 Qdrant 에 닿지 못하면 중단한다. 컬렉션이 없으면 로그를 남기고 통과.

### §5.3 CQ: 사후 검증 쿼리 (13개)

| CQ | 목적 | 쿼리 유형 |
|----|------|----------|
| CQ-K1 | Meeting 노드 존재 | Cypher |
| CQ-K2 | TDoc 수 확인 | Cypher |
| CQ-K2a | Phase-1 기타 노드 (Company·Contact·WorkItem·AgendaItem·Release·Spec) | Cypher |
| CQ-K3 | Resolution 수 (Agreement/Conclusion/WorkingAssumption) | Cypher |
| CQ-K3a | Summary·SessionNotes (★ RAN3 Summary 포함) | Cypher |
| CQ-K3b | Embedded Content (Figure·Table·Chart) | Cypher |
| CQ-K4 | TDoc→Meeting 관계 무결성 | Cypher |
| CQ-K5 | TDoc 중복 없음 | Cypher |
| CQ-K6 | Resolution 중복 없음 | Cypher |
| CQ-V1 | VDB 포인트 수 (ran3_tdoc_chunks) | Qdrant filter |
| CQ-V2 | 필수 메타데이터 무결성 | Qdrant scroll |
| CQ-V3 | KG·VDB 연결 키와 미적재 사유 집계 | Cypher + Qdrant 교차 |
| CQ-V4 | VDB 중복 포인트 없음 | Qdrant scroll |

### 통합 흐름

```
V-0 (실제 대상 대조) → V-1 (연결 확인) → V-2 (파라미터) → V-4 (벡터 공간, Task 4 포함 시) → V-3 (단일 Task의 선행 조건)
→ Task 실행 → 전체 실행(A·C)은 CQ·결과 저장 → 통과 시 회의 완료·성공 이력 기록
```

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §4.1 V-1 | `pre_check.py` — Neo4j 7689 `RETURN 1` + Qdrant `get_collections()` |
| §4.1 V-4 | `validate(tasks=...)` — Task 4 포함 시 `pre_check.check_embedding_space()` 호출 |
| §5.3 CQ-K1~K6, K2a, K3a, K3b | `post_validate.py` — Cypher 9개 |
| §5.3 CQ-V1~V4 | `post_validate.py` — Qdrant 4개 (ran3_tdoc_chunks 기준) |
| §4.1 검증 모드 | `--dry-run` |
| §5.3 독립 실행 | `--validate-only` |

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/validation/pre_check.py` | V-1 연결 확인 · V-4 벡터 공간 확인 (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN3/phase-10/validation/post_validate.py` | §5.3 CQ 13개 |
| `scripts/tsg/RAN/formal/RAN3/phase-10/pipelines/meeting_pipeline.py` | V-1/V-4/CQ 통합 |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# CQ 사후 검증만 실행
python -m pipelines.meeting_pipeline RAN3#99bis --validate-only

# 전체 파이프라인 (V-1 + CQ 포함, 기본)
python -m pipelines.meeting_pipeline RAN3#99bis
```

## 저장된 검증 기록과 이번 확인

이전 점검의 로그 폴더에는 `update_history.json`과 `validation_RAN3_130.json`이 있었습니다. 이력 82건은 모두 시나리오 B이고 CQ는 모두 `N/A`입니다. #130 파일은 과거의 12/13 통과 결과이며 CQ-K3가 실패했습니다. #99bis의 13/13 통과를 뒷받침하는 실행 기록은 확인하지 못했고 이번 검토에서도 E2E나 Neo4j CQ를 실행하지 않았습니다.

V-1의 Qdrant 검사는 `get_collections()` 호출 성공 여부만 확인하며 `ran3_*` 컬렉션 존재를 별도로 검사하지 않습니다. Neo4j 사전 검사는 읽기 전용 세션에서 `RETURN 1`을 조회합니다. 사후 Cypher도 읽기 전용 트랜잭션 안에서 결과를 리스트로 완성합니다. 질의 문자열과 CQ 판정 기준은 변경하지 않았습니다.

이전 점검의 컬렉션 GET은 차원 1024, Cosine, 포인트 348,191을 반환했습니다. 이 확인은 모델 동일성이나 CQ 통과를 증명하지 않습니다. 임시 데이터 확인 39개와 보고서 후보 확인 2개가 통과했고 pyflakes 오류는 없었습니다. 실제 수집·변환·KG/VDB 적재는 실행하지 않았습니다.

현재 `run_all`은 Task 실행과 CQ 통과·결과 저장·검증기 종료 뒤 `complete_meeting()`을 호출합니다. CQ 실패·예외는 `partial`과 종료 코드 1로 전달합니다. `--auto`와 회의 ID·`--task`·`--validate-only`의 동시 지정은 인자 오류로 거절합니다. 자동 실패 종료 코드와 `--validate-only --dry-run`의 파일 쓰기 방지를 적용합니다.

## 로그 위치

```
logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/
├── pipeline.log            # 전체 실행 로그
└── validation_report.json  # CQ 결과 + 메트릭 스냅샷
```

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/new_meeting_update.md)
- [Step-4: Meeting Pipeline](step4_meeting-pipeline.md)
