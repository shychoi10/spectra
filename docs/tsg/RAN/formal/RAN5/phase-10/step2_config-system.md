# 작업 2: Config System

RAN5 기본 설정의 처리 범위는 #76~#112입니다. 현재 처리 상태는 실행 시 상태 파일에서 확인합니다.

Spec §2.1~§2.4의 설정 관리 체계를 구현한다. 기존 Phase-1~6 스크립트에 분산·하드코딩된 설정값을 단일 체계로 중앙화한다.

## 설계 (Spec §2.1~§2.4 기반)

### 설정 항목 (`pipeline_config.json`)

| 범주 | 항목 | 구현 참조 |
|------|------|------------------|
| 범위 설정 | 처리 대상 회의 범위 (#76~#112) | Phase-1 ontology 스크립트 |
| 환경 설정 | KG 연결 정보 (bolt://localhost:7691) | Phase-1/2/6 neo4j 스크립트 (12+ 위치) |
| 환경 설정 | VDB 연결 정보 (localhost:6333) | Phase-6 qdrant 스크립트 (5+ 위치) |
| 환경 설정 | 3GPP FTP 접근 정보 | Phase-10 data-collection 스크립트 |
| 연결 정본 (설정 외) | 임베딩 인코더·차원 | `scripts/common/common/embedding_registry.py`의 컬렉션별 선언 |

> 주의: 설정에는 임베딩 모델 · 차원 · 배치를 두지 않는다. 인코더는 `scripts/common/common/embedding_registry.py` 가 컬렉션마다 정하고, V-4 · Phase-6/7/8/9 적재기 · Phase-11 TS-2/TR-2 가 모두 그 선언을 읽는다. 예전에는 `embedding` 블록(`model` · `dimension` · `batch_size`)이 설정에 있었지만 실제 인코더를 고르는 데 쓰인 적이 없고, Phase-11 완료 기록에 모델 이름으로만 전달되어 쓰이지 않은 이름을 적을 수 있었다. 그래서 블록을 지웠고, `embedding.model` · `embedding.dimension` · `embedding.batch_size` 가 다시 들어오면 `config_loader` 가 거절한다. Phase-11 완료 기록의 모델 이름은 적재에 실제로 쓴 공간(`p7_qdrant.Config.embedding_model`)에서 가져온다.

### 상태 정보 (`incremental_state.json`)

| 범주 | 내용 | Spec 참조 |
|------|------|----------|
| 처리 이력 | 회의별 처리 결과 (완료/실패/미처리) | §2.2 |
| Task별 수치 | 노드 수, 포인트 수, 시각 등 | §4.2 |

## 사용자 설정과 WG 선택

`RAN5/phase-10` 진입점은 `scope.wg = "RAN5"` 설정을 사용합니다. `scope.wg`를 생략하면 해당 WG가 기본값입니다. 회의 범위와 입출력 경로는 같은 WG 안에서 조정할 수 있으며, 다른 WG를 구축할 때는 해당 WG의 진입점과 설정을 함께 선택합니다. 로더는 WG가 다른 설정을 자격증명 조회 전에 거절합니다.

Task 2·3의 Neo4j 적재는 WG별 기본 URI·기본 DB(`neo4j`)와 `NEO4J_USER`·`NEO4J_PASSWORD` 정본을 사용합니다. Task 3의 `NEO4J_URI` 환경변수도 같은 WG 기본 주소로 설정합니다. Task 4는 Qdrant `localhost:6333`에 적재하며, 컬렉션 이름은 설정에서 하위 적재기로 전달합니다. 실행 전 V-0 검사가 이 대상들을 대조합니다. 원격 DB를 연결하려면 사전 검사와 하위 적재기의 연결 설정을 함께 확장해야 합니다.

CLI는 회의 ID의 형식을 로그·상태 경로에 접근하기 전에 확인합니다. 일반 수집은 설정한 회의 범위를 검사하고, `--validate-only`는 범위 밖에 있는 기존 회의도 재검증할 수 있습니다. 재검증은 CQ 결과가 한 개 이상이고 모두 통과할 때 성공으로 종료합니다. 같은 이름의 검증 보고서를 다시 저장할 때는 임시 파일을 완성한 뒤 교체하며, 직렬화·쓰기·교체 실패 시 이전 보고서를 유지합니다.

## 산출물

기본 설정을 쓰면 상태는 `logs/tsg/RAN/formal/RAN5/phase-10/incremental_state.json`에 저장한다.
외부 사용자 설정을 지정하면 그 설정 파일과 같은 디렉토리의 `incremental_state.json`을 사용하고, 명시적인 상태 경로 인자는 그보다 우선한다.
상태 조회는 파일을 저장하거나 이동하지 않으며, 첫 저장에서 부모 디렉토리를 만든다.

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json` | 설정 항목 (범위 + 환경). WG별 `phase-10/config/` |
| `logs/tsg/RAN/formal/RAN5/phase-10/incremental_state.json` | 상태 정보 (처리 이력) |
| `scripts/tsg/RAN/formal/RAN5/phase-10/core/config_loader.py` | PipelineConfig (설정 읽기) + StateManager (상태 읽기/쓰기) |

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §2.1 설정 항목 분류 | `pipeline_config.json` (범위 설정 + 환경 설정) |
| §2.2 상태 정보 분류 | `incremental_state.json` (처리 이력) |
| §2.3 D-3 회의 식별자 정규화 | `normalize_meeting_id()` — TSGR5_XXX → RAN5#XXX, -e suffix 제거 |
| §4.1 V-2 실행 파라미터 유효성 | `PipelineConfig.validate_meeting_id()` — 형식 + 범위 검사 |
| §4.1 V-3 선행 Task 완료 여부 | `StateManager.is_task_completed()` |
| §4.1 V-4 벡터 공간 일치 | `validation/pre_check.py` 의 `check_embedding_space()` ([작업 5](step5_orchestrator-validation.md)) |
| §4.2 상태 정보 갱신 | `StateManager.complete_task()`, `complete_meeting()`, `fail_task()` |

## 상태 호환성

`StateManager`는 기존 상태 파일의 `embedding_model_version`을 읽을 때 버립니다. 조회는 파일을 쓰지 않으며, 다음 저장에서 해당 키를 제외하고 나머지 기록을 유지합니다. 관련 검증은 `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`가 담당합니다.

## 저장 동작과 계약 차이

StateManager는 임시 파일에 JSON을 쓴 뒤 원자적으로 교체합니다. 기본 Neo4j URI는 축 레지스트리에서 얻으며, 명시한 설정은 유지합니다. 회의 범위는 `pipeline_config.json`의 `scope.meeting_range`를 따릅니다. Task 완료와 회의 전체 완료는 별도 상태이며, 현행 전체 실행은 사후 CQ 통과와 결과 저장 뒤 회의를 완료로 기록합니다.

현행 Phase-10·11 CLI는 같은 저장소·사용자·WG의 중복 실행을 상태 조회 전에 실행 잠금으로 거절합니다. 별도 체크아웃이나 상태 관리자의 직접 호출·수동 적재까지 조정하는 잠금은 아니므로 같은 DB를 변경하는 작업은 순차 실행합니다.
