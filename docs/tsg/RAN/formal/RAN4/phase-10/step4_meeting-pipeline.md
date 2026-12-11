# 작업 4: Meeting Pipeline

Spec §3.0~§3.4의 4개 Task를 순차 실행하는 파이프라인. 시나리오 A (전체), B (Task 단독), C (자동 감지) 모두 지원.

## 설계 (Spec §3.0~§3.4 기반)

### 실행 전략: subprocess 기반

기존 Phase-1/2/6 스크립트를 subprocess로 호출한다. Phase-1/2는 MERGE 패턴으로 멱등성을 보장하며 (Spec §3.5), Phase-2와 Phase-6는 `--meetings`로 대상 회의를 전달한다. Phase-1은 전체 메타데이터를 MERGE한다.

| Task | 역할 | 호출 방식 | 증분 여부 |
|------|------|----------|----------|
| Task 1 | 데이터 수집·파싱 | subprocess (data-collection 스크립트) | ✅ 신규 미팅만 |
| Task 2 | TDoc KG 반영 | subprocess (Phase-1 전체 재실행) | ⚠️ MERGE 멱등 |
| Task 3 | Resolution KG 반영 | subprocess (Phase-2 증분 파싱 + 전체 로드) | ✅ 파싱 증분 / ⚠️ 로드 MERGE 멱등 |
| Task 4 | TDoc VDB 반영 | subprocess (Phase-6 `--meetings`) | ✅ 신규 미팅만 |

### Task간 파일 준비 (Phase-1/2 입력 디렉토리에 데이터 배치)

| 소스 (Task 1 산출물) | 대상 (Phase-1/2 입력) |
|---------------------|---------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN4/TDoc_List/TDoc_List_TSGR4_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/Final_Report_RAN4-{N}.docx` |

### Task별 subprocess 호출

아래 인자는 RAN4#119 를 dry-run 으로 실행했을 때 로그에 남은 호출을 옮긴 것이다(아래 「dry-run 검증」 참고). `--skip-report-check` 는 이미 받아 둔 회의이고 회의록도 확보한 경우에만 붙는다. `03_transform_meeting.py` 는 아직 DOCX 로 바뀌지 않은 문서가 있을 때만 부르며, RAN4#119 는 미변환 문서가 0건이라 이 호출이 로그에 없다(인자 형태는 `02_extract_meeting.py` 와 같다).

```
Task 1:
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py TSGR4_119 --wg RAN4 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/02_extract_meeting.py TSGR4_119 --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/03_transform_meeting.py TSGR4_119 --wg RAN4 (미변환 문서가 있을 때만)
  + 파일 복사 (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN4/)

Task 2:
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/01_company_normalization.py (별칭표 갱신)
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py (전체 재실행)
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/03_tdoc_instances.py (전체 재실행)
  scripts/tsg/RAN/formal/RAN4/phase-1/neo4j/01_load_kg.py (MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py --meetings RAN4#119 (증분 파싱 + JSON-LD 6벌)
  scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py (MERGE + stale cleanup — Resolution/Table/Figure/Chart)

Task 4:
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR4_119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN4#119 --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN4#119 --collection ran4_tdoc_chunks --wg RAN4
```

현행 Task 2는 위 과거 호출 기록에 더해 `03_tdoc_instances.py` 다음에 `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN4 --phase 1`을 실행합니다. 검사를 통과한 뒤 Neo4j 적재를 진행하며, 검사 실패 시 적재와 Task 완료 기록을 중단합니다. 기존 기대수 계약을 자동으로 다시 저장하지 않습니다. 위 dry-run 호출 수와 실행 시간은 이 검사 추가 전의 기록입니다.

### RAN1과의 구조적 차이

**첫째, JSON-LD 생성 단계가 파서 안에 있다.** RAN1은 파싱(`01_parse_all.py`)과 JSON-LD 생성(`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`)이 분리돼 있지만, RAN4는 `01_parse_all.py`가 파싱 직후 인스턴스 6벌(`resolutions_agreements` / `resolutions_conclusions` / `resolutions_working_assumptions` / `tables` / `figures` / `charts`)을 함께 낸다. `phase-2/ontology/` 디렉토리 자체가 없고, `meeting_pipeline.py`는 `phase2_ontology.exists()` 가드로 이 단계를 건너뛴다.

**둘째, 적재가 단일 스크립트다.** RAN1의 `02_load_roles.py` / `03_load_embedded.py`에 해당하는 별도 스크립트가 없고 `01_load_decisions.py` 하나가 Resolution·Table·Figure·Chart를 모두 적재한다.

**셋째, Phase-2 Summary / SessionNotes를 생성하지 않는다.** 현재 RAN4 파서는 헤딩에 인접한 구조화된 Moderator 패턴을 검출하지 않아 `summaries.jsonld`를 생성하지 않는다. Phase-1 TDoc 목록에 기록된 Moderator 역할·Topic Summary와는 별도이다.

### Task 3 증분 파싱 안전성

RAN4 에는 RAN1 의 `01_generate_jsonld.py` 같은 분리 단계가 없고, `01_parse_all.py` 가 파싱 뒤 JSON-LD 를 직접 쓴다. `01_parse_all.py --meetings RAN4#119` 는 대상 회의만 파싱하고 기존 `parsed_reports/*.json` 은 보존한다. 증분 모드에서는 `generate_jsonld()` 대신 `generate_jsonld_incremental(results)` 를 부르는데, 이 함수는 기존 JSON-LD 6벌을 읽어 `madeAt` 또는 `containedIn` 이 대상 회의인 항목만 빼고 새 파싱 결과의 항목을 더해 다시 쓴다. 그래서 `01_load_decisions.py` 의 `cleanup_stale_nodes` 가 회의 필터 없이 DB 전체(`MATCH (n:{label})`)에서 JSON-LD 에 없는 노드를 `DETACH DELETE` 해도, 다른 회의 노드가 모두 기존 JSON-LD 에 남아 있다는 전제가 만족되는 경우에만 비대상 보존을 기대할 수 있다. 정리 대상 라벨은 Agreement / Conclusion / WorkingAssumption / Table / Figure / Chart 여섯이다. `--meetings` 없이 돌리면 `generate_jsonld()` 가 `parsed_reports/` 의 `RAN4_*.json` 전체를 읽어 6벌을 새로 쓴다.

> 주의: JSON-LD 를 파싱 대상 회의분만으로 덮어쓰면 위 정리 단계가 다른 회의의 노드를 지운다. 증분 모드의 안전성은 기존 JSON-LD 6벌이 모든 회의를 담고 있다는 데 기댄다. 위 내용은 코드를 읽어 확인한 것이며, Neo4j 를 띄워 증분 실행 뒤의 노드 수를 재지는 않았다.

### Task 4 적재 좁힘 — 회의 이름 형태 주의

`03_parse_full_scope.py`는 FTP 폴더명(`TSGR4_119`)으로 좁히지만, `02_load_qdrant.py`는 **파싱 산출 디렉토리 이름**으로 좁힌다. 그 이름은 정본형이 아니라 TDoc List가 적은 형태(개최 형식 표기가 남은 `RAN4#100-e` 꼴)이고 Qdrant `payload.meetingId`가 그 이름을 그대로 받아 적는다. 그래서 정본형 식별자 하나로 파싱 산출 디렉토리를 지정하면 bis·e 회의는 한 건도 걸리지 않는다. `meeting_pipeline.py`는 이름을 짓지 않고 `parsed_meeting_dir_names()`(`phase-10/core/config_loader.py`)로 파싱 트리에서 실재하는 이름을 **찾아** 넘기며, 한 회의가 둘로 갈려 있으면 전부 넘긴다. 맞는 이름이 없으면 빈 목록이 반환되고 Task 4는 `[FAIL]`로 중단된다. 이름이 없는 경우를 적재 0건 성공으로 처리하지 않는다.

> 주의: Task 4 는 Phase-6 Step-1 의 다섯 단계를 `03_parse_full_scope.py` → `04_enhance_figures.py` → `05_enhance_equations.py` → `06_update_chunks.py` → `07_rechunk_all.py` 차례로 부른 뒤 `02_load_qdrant.py` 로 적재한다. 04~07 의 `--meeting` 은 파싱 산출 디렉토리 이름 하나와 글자 그대로 견주므로, `parsed_meeting_dir_names()` 가 찾은 이름마다 따로 부른다. 04~06 에는 `--resume` 을 붙이고, 07 은 기본 동작이 이미 다시 청킹한 문서를 건너뛰는 것이라 붙이지 않는다. 03 은 그림 색인에 `media/…` 경로만 적고 그림 파일은 복사하지 않으며 `equations.json` 의 `latex` 는 비워 둔다. 04 가 그림 파일을, 05 가 LaTeX 를 채우고, 06 이 그 수를 `chunks.json` 의 `figure_summary` · `equation_summary` 에 적는다. 이 셋의 결과는 Qdrant payload 에 들어가지 않지만, 07 이 그 뒤에 와야 하고 07 은 적재보다 앞서야 하므로 04~06 도 적재 전에 끝난다. 07 은 청크를 100~2,000 토큰으로 다시 나누고 `chunkIndex` 를 새로 매긴다. 포인트 ID 가 `md5("{tdocNumber}_{chunkIndex}")` 이고 적재기의 `--resume` 은 이미 있는 포인트를 건너뛰므로, 07 을 적재 뒤에 돌리면 실린 포인트와 `chunks.json` 이 어긋난다. 03은 문서 성공률이 95% 미만이면, 04~07은 오류 문서가 하나라도 있으면 exit 1로 Task 4를 멈춘다. 95% 기준 안에 든 03의 오류 문서는 단계 종료 코드 0 범위에 포함되므로 `logs/tsg/RAN/formal/RAN4/phase-6/`의 단계별 리포트 `errors`에서 따로 확인한다.

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §3.0 의존성 규칙 | Task 4 단독 실행은 Task 1·2 완료가 필요하다. 전체 자동 실행은 Task 3 실패 시 멈춘다(Spec 설계 결정). |
| §3.1 Task 1 | data-collection 3개 스크립트 + 파일 준비 |
| §3.2 Task 2 | Phase-1 전체 재실행 (MERGE 멱등) |
| §3.3 Task 3 | Phase-2 증분 파싱 + 전체 로드. stale cleanup 안전성은 전체 기존 입력 보존 전제에 의존 |
| §3.4 Task 4 | Phase-6 `--meetings` 증분 + `--resume` |
| §3.5 멱등 적재 | KG: MERGE, VDB: upsert |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (시나리오 B) |

### §4.2 결과 관측 (메트릭 수집 + 로깅)

`meeting_pipeline.py`의 `_run_script()`는 subprocess stdout에서 `##METRICS##` 마커로 시작하는 JSON 한 줄을 찾아 `incremental_state.json`의 `task_results`에 기록한다.

**현재 RAN4에서 마커를 출력하는 스크립트는 `03_transform_meeting.py`(Task 1)와 `02_load_qdrant.py`(Task 4) 둘이다.** Phase-1 `01_load_kg.py`와 Phase-2 `01_load_decisions.py`에는 `##METRICS##` 가 한 번도 나오지 않는다. 그래서 Task 2·3 의 결과는 빈 dict 이고, `StateManager.complete_task()` 는 결과가 비면 `task_results` 에 그 Task 항목을 만들지 않는다. 실제로 `update_history.json` 의 RAN4 레코드 136건 어느 것에도 `task_2` · `task_3` 메트릭이 없다. 아래 표의 "마커" 열이 각 항목의 상태다.

| Task | 스크립트 | 메트릭 | 마커 |
|------|---------|--------|------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success`, `transform_named_only`, `transform_fail`, `transform_timeout`, `already_final`, `target_occupied`, `drm_wrapped`, `irm_encrypted`, `total_transformed` (변환을 돌렸을 때만). 파이프라인은 여기에 `derived/` 파일 수 `transformed_files` 를 늘 더한다 | ✅ 출력 |
| Task 2 | Phase-1 `01_load_kg.py` | (설계상 `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`, `new_companies`) | ❌ 미출력 → 기록 없음 |
| Task 3 | Phase-2 `01_load_decisions.py` | (설계상 `agreements`, `conclusions`, `working_assumptions`, `tables`, `figures`, `charts`, stale cleanup 수) | ❌ 미출력 → 기록 없음 |
| Task 4 | Phase-6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` | ✅ 출력 |

**저장 위치**: `incremental_state.json` → `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 실행 로그·이력

| 산출물 | 경로 | 내용 |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN4/phase-10/{날짜}_{회의ID}/pipeline.log` | 실행 로그 (DEBUG 레벨, subprocess stdout/stderr 포함). 시나리오 A·B·C 를 dry-run 이 아닌 상태로 돌릴 때마다 run 디렉토리를 만들고 쓴다 |
| validation_report.json | `logs/tsg/RAN/formal/RAN4/phase-10/{날짜}_{회의ID}/validation_report.json` | CQ 결과 + 메트릭 스냅샷. 시나리오 A 에서 Task 1~4 가 모두 성공한 뒤 사후 CQ 검증이 같은 run 디렉토리에 쓴다 |
| validation_{회의ID}.json | `logs/tsg/RAN/formal/RAN4/phase-10/validation_{회의ID}.json` | `--validate-only` 가 쓰는 CQ 결과 (메트릭은 빈 값) |
| update_history.json | `logs/tsg/RAN/formal/RAN4/phase-10/update_history.json` | 누적 실행 이력 (10필드 레코드, WG-scoped). dry-run 이 아닐 때만 덧붙인다 |

> `logs/`는 각 PC에서 생성하는 실행 기록이며 Git 배포 대상에서 제외합니다. 이전 점검 당시 `logs/tsg/RAN/formal/RAN4/phase-10/` 에는 `update_history.json` 과 `aria2c_download_TSGR4_116.notfound.txt` 둘만 있고, run 디렉토리(그 안의 `pipeline.log` · `validation_report.json`)와 `validation_{회의ID}.json` 은 하나도 남아 있지 않다.

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline 클래스 — Task 1~4 조율 |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-10

# 시나리오 A: 한 회의 전체 처리 (Task 1→4)
python3 -m pipelines.meeting_pipeline RAN4#119

# 시나리오 B: 특정 Task만 재실행
python3 -m pipelines.meeting_pipeline RAN4#119 --task 3

# 시나리오 C: 자동 감지 (3GPP FTP 를 조회한다)
python3 -m pipelines.meeting_pipeline --auto

# 검증 모드: subprocess · 데이터 쓰기 없이 흐름만 확인
python3 -m pipelines.meeting_pipeline RAN4#119 --dry-run
```

> 주의: Task 4 가 든 `--dry-run` 은 V-4 에서 Qdrant 에 `GET /collections/ran4_tdoc_chunks` 를 한 번 보낸다(읽기만 한다). 그래서 Qdrant 가 꺼져 있으면 dry-run 도 V-4 에서 exit 1 로 멈춘다. 아래 「dry-run 검증」 참고.

## 검증 결과

아래 값은 이전 문서 작성 때 `scripts/tsg/RAN/formal/RAN4/phase-10` 작업 트리로 측정했다고 기록된 결과입니다. 이번 직접 검토에서 운영 CLI dry-run이나 이 실행 시간을 재측정하지 않았습니다. Neo4j 는 띄우지 않았고, 3GPP FTP 를 조회하는 `--auto` 는 돌리지 않았다. Qdrant(6333)에는 V-4 의 GET 만 보냈다.

### 단위 검증

V-2 — `PipelineConfig.validate_meeting_id()`. `config/pipeline_config.json` 의 `meeting_range` 는 78~120 이다.

| 입력 | 결과 |
|------|------|
| `RAN4#119` | 통과 (FTP 폴더 `TSGR4_119`) |
| `RAN4#120` (범위 끝) | 통과 |
| `RAN4#121` | 거절 `범위 밖 (끝): RAN4#121. 최대: RAN4#120. 범위 갱신 필요` |
| `RAN4#77` | 거절 `범위 밖 (시작): RAN4#77. 최소: RAN4#78` |
| `RAN4-120` | 거절 `잘못된 형식: RAN4-120. 예: RAN4#123, RAN4#122b` |

V-3 — `validate_task()` 의 선행 조건은 Task 2 ← Task 1, Task 3·4 ← Task 1·2 이다.

- `RAN4#119` (state 의 `tasks_completed` = [1, 2, 3, 4]): Task 1~4 모두 통과.
- `RAN4#99` (state 의 `tasks_completed` = [1]): Task 2 통과. Task 3 은 `V-3 실패: Task 2 미완료. Task 3 실행 불가.`, Task 4 는 `V-3 실패: Task 2 미완료. Task 4 실행 불가.` 로 거절.

V-4 — `validation/pre_check.py` 의 `check_embedding_space()`. `validate()` 는 이번 실행의 Task 목록에 4 가 있을 때만 부른다(`run_all` 은 실제로 돌릴 Task 목록을, `--task N` 은 `(N,)` 을 넘긴다). config 의 `qdrant.collections.tdoc_chunks`(`ran4_tdoc_chunks`)에 `embedding_registry.encoder_for()` 가 선언한 인코더 차원과, Qdrant `GET /collections/ran4_tdoc_chunks` 의 `result.config.params.vectors.size` 를 견준다. 이전 점검에서는 로그 `[V-4] ran4_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024` 로 통과했다. 선언 없음 · 차원 불일치 · Qdrant 에 닿지 못함 · HTTP 오류 · 단일 벡터가 아닌 컬렉션은 거절하고, 컬렉션이 없으면(404) 잴 것이 없다고 로그에 남기고 통과한다. 이 갈래들과 Task 목록에 따른 호출 여부, 낡은 상태 키 처리는 가짜 Qdrant 를 끼운 `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` 가 확인한다(시험 전체 120/120 통과).

`parsed_meeting_dir_names()` — `RAN4#119` 는 `['RAN4#119']`, `RAN4#100` 은 `['RAN4#100-e']` 를 돌려준다.

### dry-run 검증

코드를 읽고 먼저 확인한 것: dry-run 에서 `_run_script()` 는 subprocess 를 부르지 않고 `{}` 를 돌려준다. state 쓰기, `ontology/input/` 복사·삭제, run 디렉토리 생성, `pipeline.log` 파일 로깅, `update_history.json` 덧붙이기는 모두 dry-run 이 아닐 때만 한다. V-1 은 연결을 시도하지 않고 `[V-1] 연결 확인 건너뜀 (검증 모드)` 만 남긴다. 그 밖의 파일 쓰기는 `_phase1_tdoc_ids()` 가 TDoc_List 를 다른 이름으로 놓아 볼 때 여는 `tempfile.TemporaryDirectory()` 하나뿐이고, 블록이 끝나면 지워진다.

- CLI `python3 -m pipelines.meeting_pipeline RAN4#119 --dry-run`: V-1 건너뜀 로그와 위 V-4 통과 로그 뒤 Task 1~4 를 돌고 `=== RAN4#119 전체 처리 완료 ===` 로 exit 0, 17.0초. `[DRY RUN] 건너뜀` 로그는 14줄로 아래 `run_all(skip_validate=True)` 와 같고, 적재기 인자는 위 「Task별 subprocess 호출」 대로 `--resume --meetings RAN4#119 --collection ran4_tdoc_chunks --wg RAN4` 다. WARN · ERROR 로그는 없었다. 실행 전후 상태 파일 · 실행 기록의 sha256 은 아래 「실행 전후 불변」 값 그대로다. 시나리오 A·B 도 같은 `validate()` 를 거친다(dry-run 이 아닌 실행은 하지 않았다).
- Task 흐름은 따로 `MeetingPipeline(config, state, "RAN4#119", dry_run=True).run_all(skip_validate=True, scenario="A")` 로 확인했다. 결과 `True`, 16.5초. `[DRY RUN] 건너뜀` 로그는 14줄이다(Task 1: 2, Task 2: 4, Task 3: 2, Task 4: 6). Task 1 은 `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` 와 `변환 건너뜀: 미변환 문서 0건` 을 남겼고, 파일 준비는 `TDoc_List 이미 존재` · `Final Report 이미 존재` 였다. Task 3 은 `phase-2/ontology/` 가 없어 `01_parse_all.py` 와 `01_load_decisions.py` 두 호출뿐이다. 위 「Task별 subprocess 호출」의 인자는 이 실행의 로그에서 옮겼다.
- 실행 전후 불변: `config/incremental_state.json` sha256 앞 16자 `cedafb9aa7e25b24` (25,820 바이트, `meeting_details` 42건, `processed_meetings` 1건), `update_history.json` sha256 앞 16자 `11b0a969b5a4680c`, `logs/tsg/RAN/formal/RAN4/phase-10/` 목록(`aria2c_download_TSGR4_116.notfound.txt` · `update_history.json`), `ontology/input/tsg/RAN/formal/meetings/RAN4/` 의 `TDoc_List/` 65개 · `Final_Report/` 61개.
- 시나리오 C 는 돌리지 않았다. 코드상 `--auto` 는 `--dry-run` 이 붙어도 `ChangeDetector.scan_new_meetings(check_reports=True)` 가 `requests` 로 3GPP FTP 목록을 조회하고, 찾은 회의마다 오래된 것부터 `run_all(scenario="C")` 를 부르며 첫 실패에서 멈춘다.

### 실행 이력 (E2E)

`logs/tsg/RAN/formal/RAN4/phase-10/update_history.json` 을 그대로 집계한 값이다. 이 파일은 `.gitignore` 대상이라 디스크에만 있다.

- 레코드 136건, 대상 회의 42개.
- status: success 122, failed 13, partial 1.
- scenario: B 135, A 1.
- tasks_run: [1] 63, [2] 23, [3] 35, [4] 14, [1, 2, 3] 1.
- cq_result: 136건 모두 `N/A`.
- Task 1~4 를 한 번에 돌린 레코드는 없다. 시나리오 A 한 건은 `RAN4#117` 의 tasks_run [1, 2, 3] partial 13,218초이고, `metrics` 에는 `task_1.transformed_files` 2,919 만 있다. 같은 회의의 시나리오 B Task 4 레코드는 셋(failed 0초 하나, success 1초 둘)인데 어느 것에도 `task_4` 메트릭이 없다.
- failed 13건 가운데 12건은 Task 1 이다(`RAN4#108` · `#109` · `#110` · `#110bis` · `#111` · `#112` · `#112bis` · `#113` · `#114` · `#114bis` 각 한 번, `#116` 두 번, 0~8초). 나머지 1건은 위 `RAN4#117` 의 Task 4 다. 레코드에는 실패 이유가 없다.
- `task_4` 메트릭이 있는 Task 4 레코드 11건(모두 시나리오 B, success):

| 회의 | 소요 | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|------|------|------|------|------|------|
| RAN4#118 | 598초 | 12,213 | 0 | 0 | 660,848 |
| RAN4#118bis | 227초 | 8,791 | 0 | 0 | 669,639 |
| RAN4#119 | 417초 | 11,339 | 0 | 0 | 680,978 |
| RAN4#86 | 2초 | 0 | 7,569 | 0 | 680,978 |
| RAN4#88 | 14초 | 66 | 7,779 | 0 | 681,044 |
| RAN4#90 | 18초 | 101 | 9,103 | 0 | 681,145 |
| RAN4#91 | 20초 | 233 | 9,312 | 0 | 681,378 |
| RAN4#103 | 2초 | 0 | 14,977 | 0 | 681,378 |
| RAN4#104 | 1초 | 0 | 14,238 | 0 | 681,378 |
| RAN4#104bis | 1초 | 0 | 10,024 | 0 | 681,378 |
| RAN4#105 | 1초 | 0 | 11,315 | 0 | 681,378 |

> 위 Task 4 수치는 04~07 보강 단계를 연결하기 전의 실행 기록입니다. 현재 배포 코드의 Task 4는 Phase-6의 03~07을 순서대로 실행한 뒤 `02_load_qdrant.py`로 적재합니다. 과거 수치를 현재 단계 구성의 실측 결과로 사용하지 않습니다.

> 주의: run 디렉토리(`pipeline.log` · `validation_report.json`)가 하나도 남아 있지 않아, Task 별 소요 내역이나 Task 2·3 의 노드·관계 수는 확인할 산출물이 없다.

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-1 | `_find_final_report()` glob이 `.DOCX` 대문자 확장자 미매칭 | 판정을 `core/minutes_recognizer.py` 의 `find_report()` 로 옮김. 확장자는 `suffix.lower()` 로 비교 |
| W-5 | `##METRICS##` 파싱이 stdout 마지막 10줄만 순회 | 전체 stdout에서 마커 탐색 |
| Task 3 증분 | 회의 하나를 넣어도 `parsed_reports` 전체를 다시 파싱 | `01_parse_all.py --meetings` 인자 추가. JSON-LD 는 `generate_jsonld_incremental()` 이 대상 회의 항목만 바꾼다 |

## 직접 검토 메모

수정한 실행기는 dry-run에서 로그 기반 디렉터리를 만들지 않고, `--validate-only --dry-run`에서도 검증 파일을 저장하지 않습니다. 실패·대기 subprocess의 stdout과 stderr를 함께 남깁니다. TDoc 목록 캐시는 파일 내용 해시로 구분하고 Report/Reports 후보를 같은 우선순위에 모읍니다. 자동 실행 실패·대기의 종료 코드를 호출자에게 전달합니다.
