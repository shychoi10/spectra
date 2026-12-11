# 작업 2: Config System (RAN3)

Spec §2.1~§2.4의 설정 관리 체계를 RAN3에 적용한다. `pipeline_config.json`은 Phase-10·11의 회의 범위, Neo4j 연결, Qdrant 컬렉션과 FTP 경로를 설정한다. 하위 적재기와 대상이 같은지는 실행 전 V-0 검사에서 확인한다.

## 설계 (Spec §2.1~§2.4 기반)

### 설정 항목 (`pipeline_config.json`)

| 범주 | 항목 | 값 (RAN3) |
|------|------|-----------|
| 범위 설정 | WG | `RAN3` |
| 범위 설정 | meeting_range | start=91, end=133 (`config/pipeline_config.json` 실측) |
| 환경 설정 | Neo4j URI | `bolt://localhost:7689` (RAN3 전용 인스턴스) |
| 환경 설정 | Neo4j user | `neo4j` |
| 환경 설정 | Qdrant | `localhost:6333` (공용 인스턴스) |
| 환경 설정 | Qdrant collections | `ran3_tdoc_chunks`, `ran3_ts_sections`, `ran3_cr_chunks`, `ran3_tr_sections` |
| 환경 설정 | FTP base_url | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| 환경 설정 | 임베딩 모델 | `BAAI/bge-m3` (1024차원, 로컬 실행) |
| 환경 설정 | LLM | 없음. Phase-10/11 은 LLM 을 부르지 않으며, 설정에 `llm` 블록이 있으면 `config_loader` 가 거절한다 |
| 경로 | source/derived | `data/corpus/tsg/RAN/formal/meetings/RAN3/{source,derived}/` |
| 경로 | logs | `logs/tsg/RAN/formal/RAN3/phase-10` |

> 주의: 설정에는 임베딩 모델 · 차원 · 배치를 두지 않는다. 인코더는 `scripts/common/common/embedding_registry.py` 가 컬렉션마다 정하고, V-4 · Phase-6/7/8/9 적재기 · Phase-11 TS-2/TR-2 가 모두 그 선언을 읽는다. 예전에는 `embedding` 블록(`model` · `dimension` · `batch_size`)이 설정에 있었지만 실제 인코더를 고르는 데 쓰인 적이 없고, Phase-11 완료 기록에 모델 이름으로만 전달되어 실제로 사용하지 않은 이름을 기록할 수 있었다. 그래서 블록을 지웠고, `embedding.model` · `embedding.dimension` · `embedding.batch_size` 가 다시 들어오면 `config_loader` 가 거절한다. Phase-11 완료 기록의 모델 이름은 적재에 실제로 쓴 공간(`p7_qdrant.Config.embedding_model`)에서 가져온다.

### 상태 정보 (`incremental_state.json`)

| 범주 | 내용 | Spec 참조 |
|------|------|----------|
| processed_meetings | 회의별 전체 완료 목록. 이전 점검은 55개(#91~#130)이며 #131은 상세 기록의 `failed`로만 남았습니다([README](README.md#저장된-상태와-과거-실행-기록)) | §2.2 |
| Task별 수치 | 노드 수, 포인트 수, 시각 등 | §4.2 |

### RAN1 → RAN3 차이점

| 항목 | RAN1 | RAN3 |
|------|------|------|
| Neo4j 포트 | 7687 | **7689** |
| FTP 경로 | WG1_RL1 | WG3_Iu |
| Qdrant collection prefix | `ran1_` | `ran3_` |
| TDoc 번호 패턴 | R1-\d{7} | R3-\d{6} |
| 회의 폴더 | TSGR1_* | TSGR3_* |
| bis 변종 | TSGR1_122b | TSGR3_99bis / 121-bis / 114bis-e |

## 사용자 설정과 WG 선택

`RAN3/phase-10` 진입점은 `scope.wg = "RAN3"` 설정을 사용합니다. `scope.wg`를 생략하면 해당 WG가 기본값입니다. 회의 범위와 입출력 경로는 같은 WG 안에서 조정할 수 있으며, 다른 WG를 구축할 때는 해당 WG의 진입점과 설정을 함께 선택합니다. 로더는 WG가 다른 설정을 자격증명 조회 전에 거절합니다.

Task 2·3의 Neo4j 적재는 WG별 기본 URI·기본 DB(`neo4j`)와 `NEO4J_USER`·`NEO4J_PASSWORD` 정본을 사용합니다. Task 3의 `NEO4J_URI` 환경변수도 같은 WG 기본 주소로 설정합니다. Task 4는 Qdrant `localhost:6333`에 적재하며, 컬렉션 이름은 설정에서 하위 적재기로 전달합니다. 실행 전 V-0 검사가 이 대상들을 대조합니다. 원격 DB를 연결하려면 사전 검사와 하위 적재기의 연결 설정을 함께 확장해야 합니다.

CLI는 회의 ID의 형식을 로그·상태 경로에 접근하기 전에 확인합니다. 일반 수집은 설정한 회의 범위를 검사하고, `--validate-only`는 범위 밖에 있는 기존 회의도 재검증할 수 있습니다. 재검증은 CQ 결과가 한 개 이상이고 모두 통과할 때 성공으로 종료합니다. 같은 이름의 검증 보고서를 다시 저장할 때는 임시 파일을 완성한 뒤 교체하며, 직렬화·쓰기·교체 실패 시 이전 보고서를 유지합니다.

## 산출물

기본 설정을 쓰면 상태는 `logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json`에 저장한다.
외부 사용자 설정을 지정하면 그 설정 파일과 같은 디렉토리의 `incremental_state.json`을 사용하고, 명시적인 상태 경로 인자는 그보다 우선한다.
상태 조회는 파일을 저장하거나 이동하지 않으며, 첫 저장에서 부모 디렉토리를 만든다.

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json` | 설정 항목 (범위 + 환경) |
| `logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json` | 회의별 처리 상태 |
| `scripts/tsg/RAN/formal/RAN3/phase-10/core/config_loader.py` | `PipelineConfig` + `StateManager` |

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §2.1 설정 항목 분류 | `pipeline_config.json` (scope + env) |
| §2.2 상태 정보 분류 | `incremental_state.json` (processed_meetings) |
| §2.3 D-3 회의 식별자 정규화 | `normalize_meeting_id()` — TSGR3_99bis → RAN3#99bis 포함 3변종 처리 |
| §4.1 V-2 실행 파라미터 유효성 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 선행 Task 완료 여부 | `StateManager.is_task_completed()` |
| §4.1 V-4 벡터 공간 일치 | `validation/pre_check.py` 의 `check_embedding_space()` ([작업 5](step5_orchestrator-validation.md)) |
| §4.2 상태 정보 갱신 | `StateManager.complete_task()`, `complete_meeting()`, `fail_task()` |

## 과거 검증 기록

- PipelineConfig 로드: 설정 항목 전체 읽기 성공 (Neo4j 7689, Qdrant ran3_* 4개)
- V-2 유효성 검사: RAN3#99bis PASS, RAN3#200 REJECT (범위 밖), INVALID REJECT (형식 오류)
- D-3 정규화: TSGR3_99bis → RAN3#99bis, TSGR3_121-bis → RAN3#121bis, TSGR3_114bis-e → RAN3#114bis
- StateManager: processed_meetings 55개 로드, Task 단위 기록/조회/실패 처리 정상
- 낡은 상태 키: 상태 파일에는 이관 전 기록 `embedding_model_version`(`openai/text-embedding-3-small`)이 아직 남아 있다. `StateManager` 는 읽어 들일 때 이 키를 버리고, 읽기만으로는 파일을 쓰지 않으며, 다음 저장에서 키가 빠지고 나머지 기록은 그대로 남는다. 실제 상태 파일의 사본으로 확인했다(`scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`)

## Phase-11 연계 설정

`pipeline_config.json`에는 Phase-11(TS/TR/CR 주기적 업데이트) 연계를 위한 `phase11` 블록이 포함되어 있어, 동일 config를 Phase-11 RAN3가 재사용한다. TS/CR/TR 각각의 입출력 경로·범위 조건을 정의하여 WG별 파라미터를 단일 Source of Truth로 관리.

## 설정 로딩 인터페이스

```python
from pathlib import Path
from core.config_loader import PipelineConfig, StateManager, normalize_meeting_id

cfg = PipelineConfig.load(Path("scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json"))
assert cfg.wg == "RAN3"
assert cfg.neo4j_uri == "bolt://localhost:7689"
assert cfg.qdrant_tdoc_collection == "ran3_tdoc_chunks"

state = StateManager(Path("logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json"))
assert "RAN3#99bis" in state.get_processed_meetings()

assert normalize_meeting_id("TSGR3_99bis") == "RAN3#99bis"
```

## 보안·자격증명 관리

| 항목 | 관리 방식 |
|------|----------|
| Neo4j 비밀번호 | `NEO4J_PASSWORD` 환경 변수 (config에는 env 키 이름만 저장) |
| 임베딩 자격증명 | API 키 없이 로컬 모델(`BAAI/bge-m3`)로 생성한다. `embedding.api_key_env`가 설정에 남아 있으면 `config_loader`가 거절한다 |
| `.env` 로드 | `config_loader.py`에서 `load_dotenv(PROJECT_ROOT / ".env")` |

config 파일에는 비밀번호 대신 환경 변수 이름이 있습니다. 환경 변수 누락을 로드 단계에서 거절한다고 단정할 수는 없습니다. 기본 Neo4j URI는 WG 축 레지스트리에서 가져오고 설정에 URI가 있으면 그 값을 사용합니다.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/new_meeting_update.md)
- [Step-1: Data Collection](step1_data-collection.md)
- [Step-3: ChangeDetector](step3_change-detector.md)

## 파일 저장 검증

상태 저장은 같은 디렉토리의 임시 파일에 JSON을 기록한 뒤 교체합니다. 직렬화와 교체 실패를 주입한 임시 파일 시험에서 기존 기록이 보존되었습니다. 당시 운영 상태 파일과 이력은 변경하지 않았습니다. 현행 Phase-10·11 CLI는 같은 저장소·사용자·WG의 중복 실행을 상태 조회 전에 실행 잠금으로 거절합니다. 별도 체크아웃이나 상태 관리자의 직접 호출·수동 적재까지 조정하는 잠금은 아니므로 같은 DB를 변경하는 작업은 순차 실행합니다.
