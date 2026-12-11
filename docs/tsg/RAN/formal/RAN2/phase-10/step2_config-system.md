# 작업 2: Config System

Spec §2.1~§2.4의 설정 관리 체계를 RAN2 도메인으로 구현한다. Phase-1/2/6 RAN2 스크립트에 분산된 설정값(포트 7688, `ran2_*` 컬렉션, WG2_RL2 FTP URL)을 단일 체계로 중앙화한다.

## 설계 (Spec §2.1~§2.4 기반)

### 설정 항목 (`scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json`)

| 범주 | 항목 | RAN2 값 |
|------|------|---------|
| 범위 | 처리 대상 회의 범위 | `scope.meeting_range = {start: 93, end: 135}` |
| 범위 | WG 식별자 | `scope.wg = "RAN2"` |
| 환경 | Neo4j 연결 | `bolt://localhost:7688` (RAN2 인스턴스) |
| 환경 | Qdrant 연결 | `localhost:6333` (단일 인스턴스 공용) |
| 환경 | Qdrant 컬렉션 | `ran2_tdoc_chunks` / `ran2_ts_sections` / `ran2_cr_chunks` / `ran2_tr_sections` |
| 환경 | FTP 루트 | `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/` |
| 공통 인코더 선언 | 임베딩 모델 | `BAAI/bge-m3` (1024차원, 로컬 실행; 설정 파일의 키와 구분) |
| 환경 | LLM | 없음 — Phase-10/11 은 LLM 을 부르지 않는다. `llm` 블록이 남아 있으면 `config_loader` 가 「허용된 호출 경로」로 읽히는 것을 막으려고 거절한다 |

Phase-11 확장 필드(`phase11.ts`, `phase11.cr`, `phase11.tr`)는 TS/CR/TR 증분 파이프라인에서 공유한다. 본 Phase-10에서는 읽지 않지만 동일 파일에 공존한다.

> 주의: 설정에는 임베딩 모델 · 차원 · 배치를 두지 않는다. 인코더는 `scripts/common/common/embedding_registry.py` 가 컬렉션마다 정하고, V-4 · Phase-6/7/8/9 적재기 · Phase-11 TS-2/TR-2 가 모두 그 선언을 읽는다. 예전에는 `embedding` 블록(`model` · `dimension` · `batch_size`)이 설정에 있었지만 실제 인코더를 고르는 데 쓰인 적이 없고, 설정의 모델 이름이 Phase-11 완료 기록에만 전달되어, 실제로 쓰이지 않은 모델 이름이 기록될 수 있었다. 그래서 블록을 지웠고, `embedding.model` · `embedding.dimension` · `embedding.batch_size` 가 다시 들어오면 `config_loader` 가 거절한다. Phase-11 완료 기록의 모델 이름은 적재에 실제로 쓴 공간(`p7_qdrant.Config.embedding_model`)에서 가져온다.

### 상태 정보 (`logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`)

| 범주 | 내용 | Spec 참조 |
|------|------|----------|
| 처리 이력 | `processed_meetings[]` (56개 기존 미팅) + RAN2#131bis (`status=failed`, Task 1~3 완료) | §2.2 |
| Task별 수치 | `meeting_details.{id}.task_results.task_{N}` | §4.2 |
| 실패 추적 | `failed_task`, `failure_reason` 필드로 재시도 진단 지원 | §4.2 |

## 사용자 설정과 WG 선택

`RAN2/phase-10` 진입점은 `scope.wg = "RAN2"` 설정을 사용합니다. `scope.wg`를 생략하면 해당 WG가 기본값입니다. 회의 범위와 입출력 경로는 같은 WG 안에서 조정할 수 있으며, 다른 WG를 구축할 때는 해당 WG의 진입점과 설정을 함께 선택합니다. 로더는 WG가 다른 설정을 자격증명 조회 전에 거절합니다.

Task 2·3의 Neo4j 적재는 WG별 기본 URI·기본 DB(`neo4j`)와 `NEO4J_USER`·`NEO4J_PASSWORD` 정본을 사용합니다. Task 3의 `NEO4J_URI` 환경변수도 같은 WG 기본 주소로 설정합니다. Task 4는 Qdrant `localhost:6333`에 적재하며, 컬렉션 이름은 설정에서 하위 적재기로 전달합니다. 실행 전 V-0 검사가 이 대상들을 대조합니다. 원격 DB를 연결하려면 사전 검사와 하위 적재기의 연결 설정을 함께 확장해야 합니다.

CLI는 회의 ID의 형식을 로그·상태 경로에 접근하기 전에 확인합니다. 일반 수집은 설정한 회의 범위를 검사하고, `--validate-only`는 범위 밖에 있는 기존 회의도 재검증할 수 있습니다. 재검증은 CQ 결과가 한 개 이상이고 모두 통과할 때 성공으로 종료합니다. 같은 이름의 검증 보고서를 다시 저장할 때는 임시 파일을 완성한 뒤 교체하며, 직렬화·쓰기·교체 실패 시 이전 보고서를 유지합니다.

## 산출물

기본 설정을 쓰면 상태는 `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`에 저장한다.
외부 사용자 설정을 지정하면 그 설정 파일과 같은 디렉토리의 `incremental_state.json`을 사용하고, 명시적인 상태 경로 인자는 그보다 우선한다.
상태 조회는 파일을 저장하거나 이동하지 않으며, 첫 저장에서 부모 디렉토리를 만든다.

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json` | RAN2 설정 (범위 + 환경 + Phase-11 확장) |
| `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json` | RAN2 상태 정보 (처리 이력) |
| `scripts/tsg/RAN/formal/RAN2/phase-10/core/config_loader.py` | `PipelineConfig` + `StateManager` + WG 동적 `normalize_meeting_id()` |

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §2.1 설정 항목 분류 | `pipeline_config.json` (scope + neo4j + qdrant + ftp + paths; llm 블록과 embedding 의 모델·차원·배치 키는 거절) |
| §2.2 상태 정보 분류 | `incremental_state.json` (processed_meetings + meeting_details) |
| §2.3 D-3 회의 식별자 정규화 | `normalize_meeting_id(raw, wg="RAN2")` — `TSGR2_131bis → RAN2#131bis`, `TSGR2_109_e → RAN2#109` |
| §2.4 WG 분기 | WG별 진입점·기본 연결을 사용하며 `scope.wg`가 해당 WG와 같은지 로드 단계에서 검사 |
| §4.1 V-2 실행 파라미터 유효성 | `PipelineConfig.validate_meeting_id()` — 형식(`RAN2#\d+[a-z]{0,3}`) + 범위(93~135) |
| §4.1 V-3 선행 Task 완료 여부 | `StateManager.is_task_completed()` |
| §4.1 V-4 벡터 공간 일치 | `validation/pre_check.py` 의 `check_embedding_space()` ([작업 5](step5_orchestrator-validation.md)) |
| §4.2 상태 정보 갱신 | `StateManager.complete_task()`, `complete_meeting()`, `fail_task()` |

## 기존 검증 기록

- PipelineConfig 로드: RAN2 설정 전체 읽기 성공, Neo4j URI `bolt://localhost:7688` 확인
- V-2 유효성: `RAN2#131bis` PASS, `RAN2#200` REJECT (범위 밖), `INVALID` REJECT (형식)
- D-3 정규화: 4개 케이스 PASS (`TSGR2_131bis → RAN2#131bis`, `TSGR2_109-e → RAN2#109`, `TSGR2_109_e → RAN2#109`, `TSGR2_131 → RAN2#131`)
- StateManager: 56개 기존 미팅 이력 로드, `RAN2#131bis` 실패 상태(`failed_task=4`) 정상 기록·조회
- 낡은 상태 키: 상태 파일에는 이관 전 기록 `embedding_model_version`(`openai/text-embedding-3-small`)이 아직 남아 있다. `StateManager` 는 읽어 들일 때 이 키를 버리고, 읽기만으로는 파일을 쓰지 않으며, 다음 저장에서 키가 빠지고 나머지 기록은 그대로 남는다. 실제 상태 파일의 사본으로 확인했다(`scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`)

## RAN1 대비 차이

| 항목 | RAN1 | RAN2 |
|------|------|------|
| 설정 파일 경로 | `scripts/tsg/RAN/formal/RAN1/phase-10/config/` | `scripts/tsg/RAN/formal/RAN2/phase-10/config/` |
| Neo4j 포트 | 7687 | **7688** |
| Qdrant 컬렉션 prefix | `ran1_*` | `ran2_*` |
| 설정 회의 범위 | 84~126 | 93~135 |
| 기존 처리 이력 (이전 점검) | 58 미팅 | 56 미팅 + RAN2#131bis(failed) |
| Canonical 정규화 | `wg_num = "1"` | `wg_num = "2"` (`normalize_meeting_id` 인자) |

## 설정 예시

`pipeline_config.json`의 주요 키는 다음과 같습니다. HTTPS 인증서 검증은 항상 켜 두고,
사내 인증서는 공통 CA 설정에 등록합니다. 아래 예시의 회의 범위와 접속값은 자신의
설정 파일과 대조하세요.

```json
{
  "scope": {"wg": "RAN2", "meeting_range": {"start": 93, "end": 135}},
  "neo4j": {"uri": "bolt://localhost:7688", "user": "neo4j", "database": "neo4j"},
  "qdrant": {"host": "localhost", "port": 6333,
             "collections": {"tdoc_chunks": "ran2_tdoc_chunks",
                             "ts_sections": "ran2_ts_sections",
                             "cr_chunks":   "ran2_cr_chunks",
                             "tr_sections": "ran2_tr_sections"}},
  "ftp": {"base_url": "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/", "verify_ssl": true, "timeout": 60}
}
```

기존 점검에서 읽은 `incremental_state.json` 구조 요약(생략 표기 포함):

```text
{
  "processed_meetings": ["RAN2#93", "RAN2#93bis", ..., "RAN2#132"],
  "meeting_details": {
    "RAN2#131bis": {
      "status": "failed",
      "tasks_completed": [1, 2, 3],
      "task_results": {"task_1": {"transformed_files": 1154, "completed_at": "..."}},
      "failed_task": 4,
      "failure_reason": "[Errno 2] No such file or directory: '.../tdoc-parser-RAN2'"
    }
  }
}
```

Task 1~3이 성공했으나 Task 4 실패로 `status=failed` 기록. 재시도 시 `--task 4` 로 이어갈 수 있다.

## WG별 설정 로딩

`config_loader.py`의 `load(config_path)`는 RAN2 설정을 읽으며, WG별 기본 DB·FTP·경로를 유지한다. 기본 CLI는 해당 WG의 `phase-10/config/`를 읽습니다. `--config`에는 절대 경로나 `phase-10/` 기준 디렉토리 경로를 전달하며, `--config RAN2`는 `phase-10/RAN2/`를 찾기 때문에 이 설정을 고르지 못합니다.

## 현재 파일과 저장 방식

이전 점검에서 읽은 상태 파일은 처리 이력 56개, 상세 상태 9개(실패 1개·진행 중 8개)였습니다. 당시 완료 목록과 상세 상태가 겹치는 기록은 수정하지 않았습니다. 상태 저장은 임시 파일에 직렬화·flush·fsync를 마친 뒤 교체합니다. 직렬화나 교체 실패 시 기존 파일을 보존하는 검사를 통과했습니다. 현행 Phase-10·11 CLI는 같은 저장소·사용자·WG의 중복 실행을 상태 조회 전에 실행 잠금으로 거절합니다. 별도 체크아웃이나 상태 관리자의 직접 호출·수동 적재까지 조정하는 잠금은 아니므로 같은 DB를 변경하는 작업은 순차 실행합니다.
