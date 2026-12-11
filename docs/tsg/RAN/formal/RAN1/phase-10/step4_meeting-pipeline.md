# 작업 4: Meeting Pipeline

Spec §3.0~§3.4의 4개 Task를 순차 실행하는 파이프라인. 시나리오 A (전체), B (Task 단독), C (자동 감지) 모두 지원.

## 설계 (Spec §3.0~§3.4 기반)

### 실행 전략: subprocess 기반

기존 Phase-1/2/6 스크립트를 subprocess로 호출한다. Phase-1/2 적재는 식별자 기반 MERGE를 사용한다(Spec §3.5). 멱등성은 같은 입력의 재실행 전후 노드·관계·속성 대조로 확인한다. Phase-2 파싱과 Phase-6 처리는 `--meetings`로 회의를 좁힌다.

| Task | 역할 | 호출 방식 | 증분 여부 |
|------|------|----------|----------|
| Task 1 | 데이터 수집·파싱 | subprocess (data-collection 스크립트) | 대상 회의 범위 |
| Task 2 | TDoc KG 반영 | subprocess (Phase-1 전체 재실행) | 전체 입력 MERGE; 재실행 전후 대조 |
| Task 3 | Resolution KG 반영 | subprocess (Phase-2 증분 파싱 + 전체 로드) | 대상 회의 파싱 / 전체 결과 MERGE·stale cleanup |
| Task 4 | TDoc VDB 반영 | subprocess (Phase-6 `--meetings`) | 대상 회의 범위; 적재 시 기존 포인트 건너뜀 |

### Task간 파일 준비 (Phase-1/2 입력 디렉토리에 데이터 배치)

| 소스 (Task 1 산출물) | 대상 (Phase-1/2 입력) |
|---------------------|---------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/TDoc_List_TSGR1_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/Final_Report_RAN1-{N}.docx` |

### 기존 Final Report 교체 조건

`_reports_below_best`는 현재 파일과 `find_report()`가 선택한 후보를 다음 기준으로 비교한다.

| 현재 파일의 상태 | 처리 |
|---|---|
| 선택 후보보다 낮은 판본 등급 | 후보 파일로 교체 |
| 같은 등급이며 바이트가 다름 | 선택자가 정한 후보로 교체 |
| 해당 회의의 회의록이 아님 | 후보 파일로 교체 |
| 선택 후보보다 높은 판본 등급 | 현재 파일 유지 |

같은 등급 안에서는 승인 TDoc 번호·정리본/수정 표시본·저장 시각도 선택자가 비교한다. 등급만 비교하면 선택 규칙이 바뀐 뒤에도 기존 파일이 남을 수 있다.

교체 규칙을 적용한 기록: RAN1의 5개 회의(RAN1#108-e · #122b · #84b · #88 · #94b)에서 파일을 교체했고, 5개 모두 본문 텍스트가 달라 Phase-2 재파싱이 필요했다.

> 주의: `find_report()` 가 같은 등급의 두 후보를 견줄 때(`newer`)는 ① 둘 다 TDoc 번호를 포함하면 번호의 (연도, 일련), ② 이름 뼈대가 같을 때만 이름에 포함된 숫자열(판본 · 날짜), ③ 문서 속성의 저장 시각 순으로 묻는다. 뼈대가 다른 두 이름의 숫자열을 견주면 날짜와 TDoc 번호를 견주게 되고, 같은 뼈대여도 `R5-1744528_x` 와 `R5-260001_x` 는 숫자열로 견주면 2017년 번호가 더 새것으로 판정된다. 보관 여부는 폴더 깊이가 아니라 폴더 이름(`History` · `Archive` · 원본 서버 철자 `Histroy`)으로 묻는다.

### Task별 subprocess 호출

아래 인자는 RAN1#124b 를 dry-run 으로 실행했을 때 로그에 남은 호출을 옮긴 것이다(아래 「dry-run 검증」 참고). `--skip-report-check` 는 이미 받아 둔 회의이고 회의록도 확보한 경우에만 붙고, `03_transform_meeting.py` 는 아직 DOCX 로 바뀌지 않은 문서가 있을 때만 부른다.

```
Task 1:
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/01_download_meeting.py TSGR1_124b --wg RAN1 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/02_extract_meeting.py TSGR1_124b --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/03_transform_meeting.py TSGR1_124b --wg RAN1 (미변환 문서가 있을 때만)
  + 파일 복사 (TDoc_List, Final Report → ontology/input/)

Task 2:
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/01_company_normalization.py (별칭표 갱신)
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/02_reference_classes.py (전체 재실행)
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py (전체 재실행)
  scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py (MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/01_parse_all.py --meetings RAN1#124b (증분 파싱)
  scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py (전체 glob)
  scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py (MERGE + stale cleanup)
  scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py
  scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/03_load_embedded.py

Task 4:
  scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR1_124b --resume --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN1#124b --resume --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN1#124b --resume --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN1#124b --resume --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN1#124b --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN1#124b --collection ran1_tdoc_chunks --wg RAN1
```

현행 Task 2는 위 과거 호출 기록에 더해 `03_tdoc_instances.py` 다음에 `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN1 --phase 1`을 실행합니다. 검사를 통과한 뒤 Neo4j 적재를 진행하며, 검사 실패 시 적재와 Task 완료 기록을 중단합니다. 기존 기대수 계약을 자동으로 다시 저장하지 않습니다. 위 dry-run 호출 수와 실행 시간은 이 검사 추가 전의 기록입니다.

### Task 3 증분 파싱 안전성

`01_parse_all.py --meetings RAN1#124b`은 대상 회의만 파싱하고 기존 `parsed_reports/*.json` 파일을 보존한다. 이후 `01_generate_jsonld.py`가 전체 `parsed_reports/*.json`으로 JSON-LD를 다시 만든다. 다른 회의의 보존 대상 파싱 결과까지 이 입력에 갖춘 상태에서 적재한다. stale cleanup은 생성한 JSON-LD에 없는 결의를 제거하므로 입력 스냅샷 범위를 먼저 확인한다.

### Task 4 적재 좁힘 — 회의 이름 형태 주의

`03_parse_full_scope.py`는 FTP 폴더명(`TSGR1_124b`)으로 좁히지만, `02_load_qdrant.py`는 **파싱 산출 디렉토리 이름**으로 좁힌다. 그 이름은 정본형이 아니라 TDoc List가 적은 형태(개최 형식 표기가 남은 `RAN1#100-e` 꼴)이고 Qdrant `payload.meetingId`가 그 이름을 그대로 받아 적는다. 그래서 정본형 식별자 하나로 파싱 산출 디렉토리를 지정하면 bis·e 회의는 한 건도 걸리지 않는다. `meeting_pipeline.py`는 이름을 짓지 않고 `parsed_meeting_dir_names()`(`phase-10/core/config_loader.py`)로 파싱 트리에서 실재하는 이름을 **찾아** 넘기며, 한 회의가 둘로 갈려 있으면 전부 넘긴다. 맞는 이름이 없으면 빈 목록이 반환되고 Task 4는 `[FAIL]`로 중단된다. 이름이 없는 경우를 적재 0건 성공으로 처리하지 않는다.

> 주의: Task 4 는 Phase-6 Step-1 의 다섯 단계를 `03_parse_full_scope.py` → `04_enhance_figures.py` → `05_enhance_equations.py` → `06_update_chunks.py` → `07_rechunk_all.py` 차례로 부른 뒤 `02_load_qdrant.py` 로 적재한다. 04~07 의 `--meeting` 은 파싱 산출 디렉토리 이름 하나와 글자 그대로 견주므로, `parsed_meeting_dir_names()` 가 찾은 이름마다 따로 부른다. 04~06 에는 `--resume` 을 붙이고, 07 은 기본 동작이 이미 다시 청킹한 문서를 건너뛰는 것이라 붙이지 않는다. 03 은 그림 색인에 `media/…` 경로만 적고 그림 파일은 복사하지 않으며 `equations.json` 의 `latex` 는 비워 둔다. 04 가 그림 파일을, 05 가 LaTeX 를 채우고, 06 이 그 수를 `chunks.json` 의 `figure_summary` · `equation_summary` 에 적는다. 이 셋의 결과는 Qdrant payload 에 들어가지 않지만, 07 이 그 뒤에 와야 하고 07 은 적재보다 앞서야 하므로 04~06 도 적재 전에 끝난다. 07 은 100토큰을 작은 청크 병합 기준, 2,000토큰을 목표 상한으로 다시 나누고(인접 병합이 상한을 넘으면 작은 청크가 남을 수 있음) `chunkIndex` 를 새로 매긴다. 포인트 ID 가 `md5("{tdocNumber}_{chunkIndex}")` 이고 적재기의 `--resume` 은 이미 있는 포인트를 건너뛰므로, 07 을 적재 뒤에 돌리면 실린 포인트와 `chunks.json` 이 어긋난다. 03은 문서 성공률이 95% 미만이면, 04~07은 오류 문서가 하나라도 있으면 exit 1로 Task 4를 멈춘다. 95% 기준 안에 든 03의 오류 문서는 단계 종료 코드 0 범위에 포함되므로 `logs/tsg/RAN/formal/RAN1/phase-6/` 의 단계별 리포트 `errors` 에서 따로 확인한다.

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §3.0 의존성 규칙 | 전체 실행 1→2→3→4, 각 실패에서 중단. Task 4 단독 실행의 선행 조건은 Task 1·2 |
| §3.1 Task 1 | data-collection 3개 스크립트 + 파일 준비 |
| §3.2 Task 2 | Phase-1 전체 재실행 (식별자 기반 MERGE) |
| §3.3 Task 3 | Phase-2 증분 파싱 + 전체 로드 (보존할 전체 파싱 결과를 입력으로 준비) |
| §3.4 Task 4 | Phase-6 `--meetings` 증분 + `--resume` |
| §3.5 멱등 적재 | KG: 식별자 기반 MERGE, VDB: `--resume`으로 기존 포인트 건너뜀. 같은 입력의 전후 상태로 검증 |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (시나리오 B) |

### §4.2 결과 관측 (메트릭 수집 + 로깅)

Phase-1/2/6 스크립트 끝에 `##METRICS##` 마커 JSON 한 줄을 출력하고, `_run_script()`가 파싱하여 `incremental_state.json`의 `task_results`에 기록한다. 전후 노드 집계로 신규 증가분을 계산하며, `updated_nodes`·`updated_resolutions`는 적재 후 총계에서 그 증가분을 뺀 기존 노드 수다. 실제 속성 변경 수는 실행 전후 내용 대조로 확인한다.

| Task | 스크립트 | 메트릭 |
|------|---------|--------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success`, `transform_named_only`, `transform_fail`, `transform_timeout`, `already_final`, `target_occupied`, `drm_wrapped`, `irm_encrypted`, `total_transformed` (변환을 돌렸을 때만). 파이프라인은 여기에 `derived/` 파일 수 `transformed_files` 를 늘 더한다 |
| Task 2 | Phase-1 `01_load_kg.py` | `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`, `new_companies` |
| Task 3 | Phase-2 `01_load_decisions.py` | `agreements`, `conclusions`, `working_assumptions`, `new_resolutions`, `updated_resolutions` |
| Task 3 | Phase-2 `02_load_roles.py` | `summaries`, `session_notes`, `new_summaries`, `new_session_notes` |
| Task 3 | Phase-2 `03_load_embedded.py` | `figures`, `tables`, `charts`, `new_figures`, `new_tables`, `new_charts` |
| Task 4 | Phase-6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` |

**저장 위치**: `incremental_state.json` → `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 실행 로그·이력

| 산출물 | 경로 | 내용 |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN1/phase-10/{날짜}_{회의ID}/pipeline.log` | 실행 로그 (DEBUG 레벨, subprocess stdout/stderr 포함). 시나리오 A·B·C 를 dry-run 이 아닌 상태로 돌릴 때마다 run 디렉토리를 만들고 쓴다 |
| validation_report.json | `logs/tsg/RAN/formal/RAN1/phase-10/{날짜}_{회의ID}/validation_report.json` | CQ 결과 + 메트릭 스냅샷. 시나리오 A 에서 Task 1~4 가 모두 성공한 뒤 사후 CQ 검증이 같은 run 디렉토리에 쓴다 |
| validation_{회의ID}.json | `logs/tsg/RAN/formal/RAN1/phase-10/validation_{회의ID}.json` | `--validate-only` 가 쓰는 CQ 결과 (메트릭은 빈 값) |
| update_history.json | `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json` | 누적 실행 이력 (10필드 레코드, WG-scoped). dry-run 이 아닐 때만 덧붙인다 |

> `logs/`는 각 PC에서 생성하는 실행 기록이며 Git 배포 대상에서 제외합니다. 이전 점검 당시 `logs/tsg/RAN/formal/RAN1/phase-10/` 에는 `update_history.json` 하나만 있고, run 디렉토리(그 안의 `pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않다.

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline 클래스 — Task 1~4 조율 |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# 시나리오 A: 한 회의 전체 처리 (Task 1→4)
python3 -m pipelines.meeting_pipeline RAN1#124b

# 시나리오 B: 특정 Task만 재실행
python3 -m pipelines.meeting_pipeline RAN1#124b --task 3

# 시나리오 C: 자동 감지 (3GPP FTP 를 조회한다)
python3 -m pipelines.meeting_pipeline --auto

# 검증 모드: subprocess · 데이터 쓰기 없이 흐름만 확인
python3 -m pipelines.meeting_pipeline RAN1#124b --dry-run
```

> 주의: Task 4 가 든 `--dry-run` 은 V-4 에서 Qdrant 에 `GET /collections/ran1_tdoc_chunks` 를 한 번 보낸다(읽기만 한다). 그래서 Qdrant 가 꺼져 있으면 dry-run 도 V-4 에서 exit 1 로 멈춘다. 아래 「dry-run 검증」 참고.

## 기존 로컬 검증 기록

아래 값은 기존 작업 트리로 실행해 남긴 기록이다. 이번 오류 처리 수정 후에는 실제 파이프라인을 실행하지 않았다. 기존 기록의 Neo4j 미실행과 FTP 자동 감지 미실행 조건을 현재 서비스 상태나 새 E2E 검증으로 해석하지 않는다.

### 단위 검증

V-2 — `PipelineConfig.validate_meeting_id()`. `config/pipeline_config.json` 의 `meeting_range` 는 84~126 이다.

| 입력 | 결과 |
|------|------|
| `RAN1#124b` | 통과 |
| `RAN1#126` (범위 끝) | 통과 |
| `RAN1#127` | 거절 `범위 밖 (끝): RAN1#127. 최대: RAN1#126. 범위 갱신 필요` |
| `RAN1#83` | 거절 `범위 밖 (시작): RAN1#83. 최소: RAN1#84` |
| `RAN1-126` | 거절 `잘못된 형식: RAN1-126. 예: RAN1#123, RAN1#122b` |

V-3 — `validate_task()` 의 선행 조건은 Task 2 ← Task 1, Task 3·4 ← Task 1·2 이다.

- `RAN1#124b` (state 의 `tasks_completed` = [1, 2, 3, 4]): Task 1~4 모두 통과.
- `RAN1#100` (state 의 `tasks_completed` = [1]): Task 2 통과. Task 3 은 `V-3 실패: Task 2 미완료. Task 3 실행 불가.`, Task 4 는 `V-3 실패: Task 2 미완료. Task 4 실행 불가.` 로 거절.

V-4 — `validation/pre_check.py` 의 `check_embedding_space()`. `validate()` 는 이번 실행의 Task 목록에 4 가 있을 때만 부른다(`run_all` 은 실제로 돌릴 Task 목록을, `--task N` 은 `(N,)` 을 넘긴다). config 의 `qdrant.collections.tdoc_chunks`(`ran1_tdoc_chunks`)에 `embedding_registry.encoder_for()` 가 선언한 인코더 차원과, Qdrant `GET /collections/ran1_tdoc_chunks` 의 `result.config.params.vectors.size` 를 견준다. 이전 점검에서는 로그 `[V-4] ran1_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024` 로 통과했다. 선언 없음 · 차원 불일치 · Qdrant 에 닿지 못함 · HTTP 오류 · 단일 벡터가 아닌 컬렉션은 거절하고, 컬렉션이 없으면(404) 잴 것이 없다고 로그에 남기고 통과한다. 이 갈래들과 Task 목록에 따른 호출 여부, 낡은 상태 키 처리는 가짜 Qdrant 를 끼운 `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` 가 확인한다(당시 시험 전체 120/120 통과).

`parsed_meeting_dir_names()` — `RAN1#124b` 는 `['RAN1#124b']`, `RAN1#100` 은 `['RAN1#100', 'RAN1#100-e']` 를 돌려준다(한 회의가 둘로 갈린 경우).

### dry-run 검증

코드를 읽고 먼저 확인한 것: dry-run 에서 `_run_script()` 는 subprocess 를 부르지 않고 `{}` 를 돌려준다. state 쓰기, `ontology/input/` 복사·삭제, run 디렉토리 생성, `pipeline.log` 파일 로깅, `update_history.json` 덧붙이기는 모두 dry-run 이 아닐 때만 한다. V-1 은 연결을 시도하지 않고 `[V-1] 연결 확인 건너뜀 (검증 모드)` 만 남긴다. 그 밖의 파일 쓰기는 `_phase1_tdoc_ids()` 가 TDoc_List 를 다른 이름으로 놓아 볼 때 여는 `tempfile.TemporaryDirectory()` 하나뿐이고, 블록이 끝나면 지워진다.

- CLI `python3 -m pipelines.meeting_pipeline RAN1#124b --dry-run`: V-1 건너뜀 로그와 위 V-4 통과 로그 뒤 Task 1~4 를 돌고 `=== RAN1#124b 전체 처리 완료 ===` 로 exit 0, 14.5초. `[DRY RUN] 건너뜀` 로그는 18줄로 아래 `run_all(skip_validate=True)` 와 같고, 적재기 인자는 위 「Task별 subprocess 호출」 대로 `--resume --meetings RAN1#124b --collection ran1_tdoc_chunks --wg RAN1` 다. WARN · ERROR 로그는 없었다. 실행 전후 상태 파일 · 실행 기록의 sha256 은 아래 「실행 전후 불변」 값 그대로다. 시나리오 A·B 도 같은 `validate()` 를 거친다(dry-run 이 아닌 실행은 하지 않았다).
- Task 흐름은 따로 `MeetingPipeline(config, state, "RAN1#124b", dry_run=True).run_all(skip_validate=True, scenario="A")` 로 확인했다. 결과 `True`, 13.2초. `[DRY RUN] 건너뜀` 로그는 18줄이다(Task 1: 3, Task 2: 4, Task 3: 5, Task 4: 6). Task 1 은 `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` 와 `미변환 문서 2건` 을 남겼고, 파일 준비는 `TDoc_List 이미 존재` · `Final Report 이미 존재` 였다. 회의록 후보 중 `Final_Minutes_report_RAN1#AH_1901_v100.docx` 와 `Final_Minutes_report_RAN1#AH_1801_v100.docx` 는 `소속 미달 0%` 로 제외됐다. 위 「Task별 subprocess 호출」의 인자는 이 실행의 로그에서 옮겼다.
- 실행 전후의 SHA-256을 비교한 결과, `config/incremental_state.json`(17,145바이트, `meeting_details` 15건, `processed_meetings` 60건)과 `update_history.json`은 모두 바뀌지 않았다. `logs/tsg/RAN/formal/RAN1/phase-10/`에는 `update_history.json` 하나만 있었고, `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/`에도 기존 파일 62개가 그대로 있었다.
- 시나리오 C 는 돌리지 않았다. 코드상 `--auto` 는 `--dry-run` 이 붙어도 `ChangeDetector.scan_new_meetings(check_reports=True)` 가 `requests` 로 3GPP FTP 목록을 조회하고, 찾은 회의마다 오래된 것부터 `run_all(scenario="C")` 를 부르며 첫 실패에서 멈춘다.

### 실행 이력 (E2E)

`logs/tsg/RAN/formal/RAN1/phase-10/update_history.json` 을 그대로 집계한 값이다. 이 파일은 `.gitignore` 대상이라 디스크에만 있다.

- 레코드 48건, 대상 회의 14개.
- status: success 46, failed 1, not_ready 1.
- scenario: B 45, A 3.
- tasks_run: [1] 17, [2] 9, [3] 17, [4] 2, [1, 2, 3, 4] 1, [] 2.
- cq_result: `13/13 PASS` 1건(아래 시나리오 A 성공), 나머지 47건 `N/A`.
- 시나리오 A 3건: `RAN1#124b` [1, 2, 3, 4] success 1,277초, 그리고 `RAN1#125` 두 건(둘 다 tasks_run [] — failed 4초, not_ready 8초).

Task 1~4 를 한 번에 돌린 레코드는 `20260903_RAN1_124b` 하나다. `metrics` 는 그 회의의 state `task_results` 를 옮긴 값이다.

| Task | 메트릭 |
|------|--------|
| Task 1 | `transformed_files` 1,831 |
| Task 2 | `total_nodes` 386,071 / `total_relationships` 1,929,793 / `new_nodes` 0 / `updated_nodes` 386,071 / `new_companies` [] |
| Task 3 | `agreements` 21,357 / `conclusions` 2,725 / `working_assumptions` 957 / `new_resolutions` 0 / `updated_resolutions` 25,039 / `summaries` 3,591 / `session_notes` 701 / `figures` 121 / `tables` 1,476 / `charts` 1 (new_* 모두 0) |
| Task 4 | `upserted_points` 0 / `skipped_points` 24,699 / `collection_total` 914,233 |

같은 회의는 그보다 앞서 시나리오 B 로 Task 1 (70초), 2 (129초), 3 (1,240초), 4 (1,570초)를 한 번씩 돌렸다. 그 Task 4 가 `upserted_points` 24,699 를 실었기 때문에 시나리오 A 의 Task 4 는 같은 포인트를 전부 건너뛰었다. 이력의 다른 Task 4 레코드는 `RAN1#124` 한 건(1,492초, `upserted_points` 21,512, `empty_dropped` 2, `embed_failed` 0, `collection_total` 935,623)이다.

> 주의: 위 Task 4 수치는 `03_parse_full_scope.py` 다음에 바로 `02_load_qdrant.py`를 실행하던 과거 구현의 결과다. 현재 제공하는 `meeting_pipeline.py`는 Phase-6의 `03` · `04` · `05` · `06` · `07`을 순서대로 실행한 뒤 `02_load_qdrant.py`로 적재한다. 위 수치는 보강·재청킹 단계인 04~07을 거친 현재 경로의 적재 실측과 구분한다.

> 주의: state 에는 `RAN1#123` 이 `completed` (Task 1~4) 로 적혀 있지만 `update_history.json` 에는 그 회의의 레코드가 없다. run 디렉토리(`pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않아 시나리오 A 성공 때 쓴 `validation_report.json` 도 지금은 확인할 수 없다.

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-1 | `_find_final_report()` glob이 `.DOCX` 대문자 확장자 미매칭 | 판정을 `core/minutes_recognizer.py` 의 `find_report()` 로 옮김. 확장자는 `suffix.lower()` 로 비교 |
| W-5 | `##METRICS##` 파싱이 stdout 마지막 10줄만 순회 | 전체 stdout에서 마커 탐색 |
| Task 3 증분 | 회의 하나를 넣어도 `parsed_reports` 전체를 다시 파싱 | `01_parse_all.py --meetings` 인자 추가 |
