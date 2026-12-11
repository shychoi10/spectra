# 작업 4: Meeting Pipeline

Spec §3.0~§3.4의 Task를 순차 실행하는 RAN2 파이프라인. 시나리오 A (전체), B (Task 단독), C (자동 감지) 모두 지원.

## 설계 (Spec §3.0~§3.4 기반)

### 실행 전략: subprocess 기반

기존 Phase-1/2/6 RAN2 스크립트를 subprocess로 호출한다. Phase-1/2는 MERGE 패턴으로 멱등성을 보장한다 (Spec §3.5).

| Task | 역할 | 호출 방식 | 증분 여부 |
|------|------|----------|----------|
| Task 1 | 데이터 수집·파싱 | subprocess (`scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/`) | ✅ 신규 미팅만 |
| Task 2 | TDoc KG 반영 | subprocess (Phase-1 RAN2 전체 재실행) | ⚠️ MERGE 멱등 |
| Task 3 | Resolution KG 반영 | subprocess (Phase-2 RAN2 증분 파싱 + 전체 로드) | ✅ 파싱 증분 / ⚠️ 로드 MERGE 멱등 |
| Task 4 | TDoc VDB 반영 | subprocess (Phase-6 RAN2 `tdoc-parser` + `qdrant`) | ✅ `--meetings` 증분 |

### Task간 파일 준비 (Phase-1/2 입력 디렉토리에 데이터 배치)

| 소스 (Task 1 산출물) | 대상 (Phase-1/2 입력) |
|---------------------|---------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/.../Report/...` | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/TDoc_List_TSGR2_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/.../Report/...` | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/Final_Report_RAN2-{N}.docx` |

> 주의: Final Report 자리에 이미 파일이 있으면 `_reports_below_best` 가 되쓸지 정한다. 놓인 파일의 판본 등급이 `find_report()` 가 고른 것보다 낮거나, 같은 등급인데 바이트가 다르거나, 이 회의의 회의록이 아니면 되쓰고, 더 높은 등급이면 둔다. 같은 등급 안의 차례(승인 TDoc 번호 · 정리본과 수정 표시본 · 저장 시각)도 선택자가 정하므로, 등급만 견주면 선택 규칙을 고친 뒤에도 옛 규칙이 고른 판본이 그 자리에 남는다. 이 규칙으로 다시 견주었을 때 RAN2 에서 되쓰인 회의는 4건(RAN2#93 · #93bis · #95bis · #96)이고, 그 가운데 본문 글이 실제로 달라 Phase-2 를 다시 파싱해야 했던 회의는 0건(네 회의 모두 본문 글이 같았다)이다.

> 주의: `find_report()` 가 같은 등급의 두 후보를 견줄 때(`newer`)는 ① 둘 다 TDoc 번호를 포함하면 번호의 (연도, 일련), ② 이름 뼈대가 같을 때만 이름에 포함된 숫자열(판본 · 날짜), ③ 문서 속성의 저장 시각 순으로 묻는다. 뼈대가 다른 두 이름의 숫자열을 견주면 날짜와 TDoc 번호를 견주게 되고, 같은 뼈대여도 `R5-1744528_x` 와 `R5-260001_x` 는 숫자열로 견주면 2017년 번호가 더 새것으로 판정된다. 보관 여부는 폴더 깊이가 아니라 폴더 이름(`History` · `Archive` · 원본 서버 철자 `Histroy`)으로 묻는다.

### Task별 subprocess 호출

아래 인자는 RAN2#134 를 dry-run 으로 실행했을 때 로그에 남은 호출을 옮긴 것이다(아래 「dry-run 검증」 참고). `--skip-report-check` 는 이미 받아 둔 회의이고 회의록도 확보한 경우에만 붙는다. `03_transform_meeting.py` 는 아직 DOCX 로 바뀌지 않은 문서가 있을 때만 부르며, RAN2#134 는 미변환 문서가 0건이라 이 호출이 로그에 없다(인자 형태는 `02_extract_meeting.py` 와 같다).

```
Task 1:
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py TSGR2_134 --wg RAN2 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/02_extract_meeting.py TSGR2_134 --wg RAN2
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py TSGR2_134 --wg RAN2 (미변환 문서가 있을 때만)
  + 파일 복사 (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN2/)

Task 2:
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/01_company_normalization.py (별칭표 갱신)
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/02_reference_classes.py (전체 재실행)
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/03_tdoc_instances.py    (전체 재실행)
  scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/01_load_kg.py            (MERGE, 포트 7688)

Task 3:
  scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py --meetings RAN2#134  (파싱 + JSON-LD 생성)
  scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py      (MERGE + stale cleanup)

Task 4:
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR2_134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN2#134
  scripts/tsg/RAN/formal/RAN2/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN2#134 --collection ran2_tdoc_chunks
```

현행 Task 2는 위 과거 호출 기록에 더해 `03_tdoc_instances.py` 다음에 `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN2 --phase 1`을 실행합니다. 검사를 통과한 뒤 Neo4j 적재를 진행하며, 검사 실패 시 적재와 Task 완료 기록을 중단합니다. 기존 기대수 계약을 자동으로 다시 저장하지 않습니다. 위 dry-run 호출 수와 실행 시간은 이 검사 추가 전의 기록입니다.

**RAN1과의 구조적 차이**: 두 가지다.

첫째, RAN2 Task 3은 `01_load_decisions.py`에서 Resolution · Figure · Table을 함께 적재한다. 역할 클래스와 차트의 지원 범위는 [Phase-2 README](../phase-2/README.md)를 따른다. RAN1의 `02_load_roles.py`, `03_load_embedded.py`에 해당하는 별도 적재 스크립트는 없다.

둘째, **JSON-LD 생성 단계가 파서 안에 있다**. RAN1은 파싱(`01_parse_all.py`)과 JSON-LD 생성(`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`)이 분리돼 있지만, RAN2는 `01_parse_all.py`가 파싱 직후 `generate_jsonld()`로 인스턴스 5벌(`resolutions_agreements` / `resolutions_conclusions` / `resolutions_working_assumptions` / `figures` / `tables`)을 함께 낸다. 그래서 `phase-2/ontology/` 디렉토리 자체가 없다. `meeting_pipeline.py`는 `phase2_ontology.exists()` 가드로 이 단계를 건너뛴다.

### Task 4 적재 좁힘 — 회의 이름 형태 주의

`03_parse_full_scope.py`는 FTP 폴더명(`TSGR2_134`)으로 좁히지만, `02_load_qdrant.py`는 **파싱 산출 디렉토리 이름**으로 좁힌다. 그 이름은 정본형이 아니라 TDoc List가 적은 형태(`RAN2#109bis-e`)라서, 정본형으로 부르면 bis·e 회의는 좁힘 불변식에 걸려 적재가 통째로 멎는다. `meeting_pipeline.py`는 이름을 짓지 않고 `parsed_meeting_dir_names()`(`phase-10/core/config_loader.py`)로 파싱 트리에서 실재하는 이름을 **찾아** 넘기며, 한 회의가 둘로 갈려 있으면 전부 넘긴다. 맞는 이름이 없으면 빈 목록이 반환되고 Task 4는 `[FAIL]`로 중단된다. 이름이 없는 경우를 적재 0건 성공으로 처리하지 않는다.

> 주의: Task 4 는 Phase-6 Step-1 의 다섯 단계를 `03_parse_full_scope.py` → `04_enhance_figures.py` → `05_enhance_equations.py` → `06_update_chunks.py` → `07_rechunk_all.py` 차례로 부른 뒤 `02_load_qdrant.py` 로 적재한다. 04~07 의 `--meeting` 은 파싱 산출 디렉토리 이름 하나와 글자 그대로 견주므로, `parsed_meeting_dir_names()` 가 찾은 이름마다 따로 부른다. 04~06 에는 `--resume` 을 붙이고, 07 은 기본 동작이 이미 다시 청킹한 문서를 건너뛰는 것이라 붙이지 않는다. RAN2 의 04~07 은 WG 를 모듈 상수로 정해 두어 `--wg` 인자가 없으므로 넘기지 않는다. 03 은 그림 색인에 `media/…` 경로만 적고 그림 파일은 복사하지 않으며 `equations.json` 의 `latex` 는 비워 둔다. 04 가 그림 파일을, 05 가 LaTeX 를 채우고, 06 이 그 수를 `chunks.json` 의 `figure_summary` · `equation_summary` 에 적는다. 이 셋의 결과는 Qdrant payload 에 들어가지 않지만, 07 이 그 뒤에 와야 하고 07 은 적재보다 앞서야 하므로 04~06 도 적재 전에 끝난다. 07 은 100토큰 미만 청크의 병합과 2,000토큰 초과 청크의 분할을 시도하고 `chunkIndex`를 새로 매긴다. 병합 결과가 상한을 넘으면 작은 청크를 그대로 두므로, 100토큰은 모든 출력의 하한이 아니다. 포인트 ID 가 `md5("{tdocNumber}_{chunkIndex}")` 이고 적재기의 `--resume` 은 이미 있는 포인트를 건너뛰므로, 07 을 적재 뒤에 돌리면 실린 포인트와 `chunks.json` 이 어긋난다. 03은 문서 성공률이 95% 미만이면, 04~07은 오류 문서가 하나라도 있으면 exit 1로 Task 4를 멈춘다. 95% 기준 안에 든 03의 오류 문서는 단계 종료 코드 0 범위에 포함되므로 `logs/tsg/RAN/formal/RAN2/phase-6/`의 단계별 리포트 `errors`에서 따로 확인한다.

### Task 3 증분 파싱 안전성

RAN2 에는 RAN1 의 `01_generate_jsonld.py` 같은 분리 단계가 없고, `01_parse_all.py` 가 파싱 뒤 `generate_jsonld()` 를 부른다. `01_parse_all.py --meetings RAN2#134` 는 대상 회의만 파싱하고 기존 `parsed_reports/*.json` 은 보존한다. 이어지는 `generate_jsonld()` 는 인자를 받지 않고 `parsed_reports/` 의 `RAN2_*.json` 전체를 읽어 위 JSON-LD 전체를 다시 쓴다. 그래서 `01_load_decisions.py` 의 `cleanup_stale_nodes` 가 회의 필터 없이 DB 전체(`MATCH (n:{label})`)에서 JSON-LD 에 없는 노드를 `DETACH DELETE` 해도, 다른 회의의 노드는 JSON-LD 에 남아 있으므로 지워지지 않는다.

> 주의: JSON-LD 를 파싱 대상 회의분만으로 덮어쓰면 위 정리 단계가 다른 회의의 Resolution · Table 노드를 지운다. 위 내용은 코드를 읽어 확인한 것이며, Neo4j 를 띄워 증분 실행 뒤의 노드 수를 재지는 않았다.

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §3.0 의존성 규칙 | 구현은 Task 1→2→3→4 순차입니다. Task 4 선행 조건은 구현 1·2, Spec 1로 다르며, 실행 시 V-3는 구현의 1·2 완료를 요구합니다 |
| §3.1 Task 1 | `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/` 3개 스크립트 + 파일 준비 |
| §3.2 Task 2 | Phase-1 RAN2 전체 재실행 (MERGE 멱등) |
| §3.3 Task 3 | Phase-2 RAN2 증분 파싱 + Resolution·Figure·Table 전체 로드 |
| §3.4 Task 4 | Phase-6 RAN2 증분 파싱 + Qdrant 증분 적재 (`ran2_tdoc_chunks`) |
| §3.5 멱등 적재 | KG: MERGE on tdocNumber, VDB: upsert |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (시나리오 B) |

### §4.2 결과 관측 (메트릭 수집 + 로깅)

`_run_script()`는 subprocess stdout에서 `##METRICS##` 마커로 시작하는 JSON 한 줄을 찾아 `incremental_state.json`의 `task_results`에 기록한다.

**현재 RAN2에서 마커를 출력하는 스크립트는 `03_transform_meeting.py`(Task 1)와 `02_load_qdrant.py`(Task 4) 둘이다.** Phase-1 `01_load_kg.py`와 Phase-2 `01_load_decisions.py`에는 `##METRICS##` 가 한 번도 나오지 않는다. 그래서 Task 2·3 의 결과는 빈 dict 이고, `StateManager.complete_task()` 는 결과가 비면 `task_results` 에 그 Task 항목을 만들지 않는다. 실제로 `update_history.json` 의 RAN2 레코드 26건 어느 것에도 `task_2` · `task_3` 메트릭이 없다. 아래 표의 "마커" 열이 각 항목의 상태다.

| Task | 스크립트 | 메트릭 | 마커 |
|------|---------|--------|------|
| Task 1 | `03_transform_meeting.py` | `transformed_files` | ✅ 출력 |
| Task 2 | Phase-1 RAN2 `01_load_kg.py` | (설계상 `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`) | ❌ 미출력 → 기록 없음 |
| Task 3 | Phase-2 RAN2 `01_load_decisions.py` | (설계상 `agreements`, `conclusions`, `working_assumptions`, `tables`, stale cleanup 수) | ❌ 미출력 → 기록 없음 |
| Task 4 | Phase-6 RAN2 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` | ✅ 출력 |

**저장 위치**: `incremental_state.json` → `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 실행 로그·이력

| 산출물 | 경로 | 내용 |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN2/phase-10/{날짜}_{회의ID}/pipeline.log` | 실행 로그 (DEBUG 레벨, subprocess stdout/stderr 포함). 시나리오 A·B·C 를 dry-run 이 아닌 상태로 돌릴 때마다 run 디렉토리를 만들고 쓴다 |
| validation_report.json | `logs/tsg/RAN/formal/RAN2/phase-10/{날짜}_{회의ID}/validation_report.json` | CQ 결과 + 메트릭 스냅샷. 시나리오 A 에서 Task 1~4 가 모두 성공한 뒤 사후 CQ 검증이 같은 run 디렉토리에 쓴다 |
| validation_{회의ID}.json | `logs/tsg/RAN/formal/RAN2/phase-10/validation_{회의ID}.json` | `--validate-only` 가 쓰는 CQ 결과 (메트릭은 빈 값) |
| update_history.json | `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json` | 누적 실행 이력 (10필드 레코드, WG-scoped). dry-run 이 아닐 때만 덧붙인다 |

> `logs/`는 각 PC에서 생성하는 실행 기록이며 Git 배포 대상에서 제외합니다. 이전 점검 당시 `logs/tsg/RAN/formal/RAN2/phase-10/` 에는 `update_history.json` 하나만 있고, run 디렉토리(그 안의 `pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않다.

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/pipelines/meeting_pipeline.py` | `MeetingPipeline` 클래스 — Task 1~4 조율 (WG 동적) |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10

# 시나리오 A: 한 회의 전체 처리 (Task 1→4)
python3 -m pipelines.meeting_pipeline RAN2#134

# 시나리오 B: 특정 Task만 재실행
python3 -m pipelines.meeting_pipeline RAN2#134 --task 3

# 시나리오 C: 자동 감지 (3GPP FTP 를 조회한다)
python3 -m pipelines.meeting_pipeline --auto

# 검증 모드: subprocess · 데이터 쓰기 없이 흐름만 확인
python3 -m pipelines.meeting_pipeline RAN2#134 --dry-run
```

> 주의: `--config` 의 상대 경로는 `phase-10/` 아래 디렉토리로 풀리는데 `phase-10/RAN2/` 는 없으므로 `--config RAN2` 를 붙이면 `Config 디렉토리 없음` 으로 끝난다. 붙이지 않으면 `phase-10/config/` 를 쓴다. Task 4 가 든 `--dry-run` 은 V-4 에서 Qdrant 에 `GET /collections/ran2_tdoc_chunks` 를 한 번 보낸다(읽기만 한다). 그래서 Qdrant 가 꺼져 있으면 dry-run 도 V-4 에서 exit 1 로 멈춘다. 아래 「dry-run 검증」 참고.

## 기존 검증 기록

아래 dry-run의 시간·호출 로그·회의별 값은 기존 기록입니다. 이번 일반 버그 수정 뒤 실제 파이프라인은 실행하지 않았습니다.

아래 값은 이전 점검 당시의 `scripts/tsg/RAN/formal/RAN2/phase-10` 코드로 측정한 기록이다. Neo4j 는 띄우지 않았고, 3GPP FTP 를 조회하는 `--auto` 는 돌리지 않았다. Qdrant(6333)에는 V-4 의 GET 만 보냈다.

### 단위 검증

V-2 — `PipelineConfig.validate_meeting_id()`. `config/pipeline_config.json` 의 `meeting_range` 는 93~135 이다.

| 입력 | 결과 |
|------|------|
| `RAN2#134` | 통과 |
| `RAN2#135` (범위 끝) | 통과 |
| `RAN2#136` | 거절 `범위 밖 (끝): RAN2#136. 최대: RAN2#135. 범위 갱신 필요` |
| `RAN2#92` | 거절 `범위 밖 (시작): RAN2#92. 최소: RAN2#93` |
| `RAN2-135` | 거절 `잘못된 형식: RAN2-135. 예: RAN2#123, RAN2#122b` |

V-3 — `validate_task()` 의 선행 조건은 Task 2 ← Task 1, Task 3·4 ← Task 1·2 이다.

- `RAN2#134` (state 의 `tasks_completed` = [1, 2, 3, 4]): Task 1~4 모두 통과.
- `RAN2#96` (state 의 `tasks_completed` = [1]): Task 2 통과. Task 3 은 `V-3 실패: Task 2 미완료. Task 3 실행 불가.`, Task 4 는 `V-3 실패: Task 2 미완료. Task 4 실행 불가.` 로 거절.

V-4 — `validation/pre_check.py` 의 `check_embedding_space()`. `validate()` 는 이번 실행의 Task 목록에 4 가 있을 때만 부른다(`run_all` 은 실제로 돌릴 Task 목록을, `--task N` 은 `(N,)` 을 넘긴다). config 의 `qdrant.collections.tdoc_chunks`(`ran2_tdoc_chunks`)에 `embedding_registry.encoder_for()` 가 선언한 인코더 차원과, Qdrant `GET /collections/ran2_tdoc_chunks` 의 `result.config.params.vectors.size` 를 견준다. 이전 점검에서는 로그 `[V-4] ran2_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024` 로 통과했다. 선언 없음 · 차원 불일치 · Qdrant 에 닿지 못함 · HTTP 오류 · 단일 벡터가 아닌 컬렉션은 거절하고, 컬렉션이 없으면(404) 잴 것이 없다고 로그에 남기고 통과한다. 이 갈래들과 Task 목록에 따른 호출 여부, 낡은 상태 키 처리는 가짜 Qdrant 를 끼운 `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` 가 확인한다(당시 시험 전체 120/120 통과).

`parsed_meeting_dir_names()` — `RAN2#134` 는 `['RAN2#134']`, `RAN2#109bis` 는 `['RAN2#109bis-e']` 를 돌려준다.

### dry-run 검증

코드를 읽고 먼저 확인한 것: dry-run 에서 `_run_script()` 는 subprocess 를 부르지 않고 `{}` 를 돌려준다. state 쓰기, `ontology/input/` 복사·삭제, run 디렉토리 생성, `pipeline.log` 파일 로깅, `update_history.json` 덧붙이기는 모두 dry-run 이 아닐 때만 한다. V-1 은 연결을 시도하지 않고 `[V-1] 연결 확인 건너뜀 (검증 모드)` 만 남긴다. 그 밖의 파일 쓰기는 `_phase1_tdoc_ids()` 가 TDoc_List 를 다른 이름으로 놓아 볼 때 여는 `tempfile.TemporaryDirectory()` 하나뿐이고, 블록이 끝나면 지워진다.

- CLI `python3 -m pipelines.meeting_pipeline RAN2#134 --dry-run`: V-1 건너뜀 로그와 위 V-4 통과 로그 뒤 Task 1~4 를 돌고 `=== RAN2#134 전체 처리 완료 ===` 로 exit 0, 13.4초. `[DRY RUN] 건너뜀` 로그는 14줄로 아래 `run_all(skip_validate=True)` 와 같고, 적재기 인자는 위 「Task별 subprocess 호출」 대로 `--resume --meetings RAN2#134 --collection ran2_tdoc_chunks` 다. WARN · ERROR 로그는 없었다. 실행 전후 상태 파일 · 실행 기록의 sha256 은 아래 「실행 전후 불변」 값 그대로다. 시나리오 A·B 도 같은 `validate()` 를 거친다(dry-run 이 아닌 실행은 하지 않았다).
- Task 흐름은 따로 `MeetingPipeline(config, state, "RAN2#134", dry_run=True).run_all(skip_validate=True, scenario="A")` 로 확인했다. 결과 `True`, 12.9초. `[DRY RUN] 건너뜀` 로그는 14줄이다(Task 1: 2, Task 2: 4, Task 3: 2, Task 4: 6). Task 1 은 `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` 와 `변환 건너뜀: 미변환 문서 0건` 을 남겼고, 파일 준비는 `TDoc_List 이미 존재` · `Final Report 이미 존재` 였다. 회의록 후보 중 `RAN2#AH-1801_Meeting_Report_Final.docx` 는 `소속 미달 0%` 로 제외됐다. Task 3 은 `phase-2/ontology/` 가 없어 `01_parse_all.py` 와 `01_load_decisions.py` 두 호출뿐이다. 위 「Task별 subprocess 호출」의 인자는 이 실행의 로그에서 옮겼다.
- 실행 전후의 SHA-256을 비교한 결과, `config/incremental_state.json`(7,596바이트, `meeting_details` 9건, `processed_meetings` 56건)과 `update_history.json`은 바뀌지 않았습니다. `logs/tsg/RAN/formal/RAN2/phase-10/`에는 기존 `update_history.json`만 있었고, `ontology/input/tsg/RAN/formal/meetings/RAN2/`의 `TDoc_List/` 64개와 `Final_Report/` 61개도 그대로였습니다.
- 시나리오 C 는 돌리지 않았다. 코드상 `--auto` 는 `--dry-run` 이 붙어도 `ChangeDetector.scan_new_meetings(check_reports=True)` 가 `requests` 로 3GPP FTP 목록을 조회하고, 찾은 회의마다 오래된 것부터 `run_all(scenario="C")` 를 부르며 첫 실패에서 멈춘다.

### 실행 이력 (E2E)

`logs/tsg/RAN/formal/RAN2/phase-10/update_history.json` 을 그대로 집계한 값이다. 이 파일은 `.gitignore` 대상이라 디스크에만 있다.

- 레코드 26건, 대상 회의 9개.
- status: success 24, partial 2.
- scenario: B 24, A 2.
- tasks_run: [1] 12, [2] 4, [3] 6, [4] 3, [1, 2, 3] 1.
- cq_result: 26건 모두 `N/A`.
- Task 1~4 를 한 번에 돌린 레코드는 없다. 시나리오 A 두 건은 모두 `RAN2#131bis` 다. 하나는 tasks_run [1] partial 46초, 다른 하나는 [1, 2, 3] partial 132초이고, 둘 다 `metrics` 에는 `task_1.transformed_files` 1,154 만 있다. state 의 `RAN2#131bis` 는 `failed`, `tasks_completed` [1, 2, 3], `failed_task` 4 이고, 실패 이유는 옛 경로 `scripts/phase-6/tdoc-parser-RAN2` 를 찾지 못한 것이다.
- Task 4 레코드 3건(모두 시나리오 B, success):

| 회의 | 소요 | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|------|------|------|------|------|------|
| RAN2#133 | 625초 | 9,021 | 0 | 0 | 1,121,849 |
| RAN2#133bis | 557초 | 8,066 | 0 | 0 | 1,129,915 |
| RAN2#134 | 579초 | 8,419 | 0 | 0 | 1,138,334 |

> 위 Task 4 수치는 04~07 보강 단계를 연결하기 전의 실행 기록입니다. 현재 배포 코드의 Task 4는 Phase-6의 03~07을 순서대로 실행한 뒤 `02_load_qdrant.py`로 적재합니다. 과거 수치를 현재 단계 구성의 실측 결과로 사용하지 않습니다.

> 주의: run 디렉토리(`pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않다. `RAN2#131bis` 의 실행 로그도 없어서, 그 실행의 Task 별 소요 시간 · 노드 수 · 정리 삭제 수는 확인할 산출물이 없다.

## 품질 개선

| ID | 내용 | 수정 |
|----|------|------|
| W-1 | 초기 시나리오 B 실행 때 Phase-1 RAN2 참조 클래스 JSON-LD 생성이 실패했다는 기록 | 재실행에서는 정상이었다고 적혀 있었다. 근거로 든 `pipeline.log` 가 남아 있지 않아 다시 확인하지 않았다 |
| W-2 | Task 3 Cypher 가 `HAS_TABLE` 관계 타입이 없다는 경고를 냈다는 기록 | 근거로 든 `pipeline.log` 가 남아 있지 않다. 지금 `phase-2/neo4j/01_load_decisions.py` 는 `Resolution → Table` 의 `HAS_TABLE` 을 `MERGE` 로 만들고 그 수를 센다 |
| W-3 | Task 4 경로가 옛 경로 `scripts/phase-6/tdoc-parser-RAN2` 로 고정되어 있었다 | `meeting_pipeline.py` 의 Task 4 가 `scripts/tsg/RAN/formal/{wg}/phase-6/tdoc-parser` 를 계산해 쓴다. 위 dry-run 에서 RAN2 경로로 부르는 것을 확인했고, 그 뒤 Task 4 실행 이력은 「실행 이력」의 표와 같다 |

## 직접 검토 후 변경

상태·이력 저장 실패 시 기존 파일을 보존하고, 같은 경로의 목록 내용이 바뀌면 캐시를 갱신합니다. 실패한 subprocess의 stdout과 stderr를 모두 기록하며 상류 미발행 출력도 보존합니다. 자동 실행 중 실패는 exit 1, 대기는 exit 3으로 종료합니다. 미리보기는 로그 기본 디렉토리와 검증 전용 리포트를 만들지 않습니다. 입력 복사 전에 목적지 부모를 만들고, 목록 후보는 `Report/`와 `Reports/`에서 같은 자리 순위로 찾습니다. 39개 회귀 검사, 목록 탐색 2개 검사, 공통 벡터 공간 검사 120/120을 통과했습니다.

Task 의존성은 유지했습니다. 전체 완료는 CQ 통과와 결과 저장·검증기 종료 뒤 기록하며, CQ 실패·오류는 `partial`과 종료 코드 1로 전달합니다. 상태 파일의 완료 이력 56개와 상세 상태 9개, 실행 이력 26건은 그대로이며 실제 데이터와 DB를 쓰지 않았습니다.
