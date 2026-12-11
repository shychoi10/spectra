# 작업 4: Meeting Pipeline (RAN3)

Spec §3.0~§3.4의 4개 Task를 순차 실행하는 파이프라인. 시나리오 A (전체), B (Task 단독), C (자동 감지) 모두 지원. RAN3는 Phase-2 Task 3에서 **Summary(Moderator) 포함**이라는 WG 고유 요건이 있어 Phase-2 RAN3 스크립트 조합이 RAN1과 다르다.

## 설계 (Spec §3.0~§3.4 기반)

### 실행 전략: subprocess 기반

RAN3 Phase-1/2/6 스크립트(`scripts/tsg/RAN/formal/RAN3/phase-{1,2,6}/`)를 subprocess로 호출. MERGE 패턴으로 멱등성 보장 (§3.5).

| Task | 역할 | 호출 방식 | 증분 여부 |
|------|------|----------|----------|
| Task 1 | 데이터 수집·파싱 | subprocess (data-collection 스크립트) | ✅ 신규 미팅만 |
| Task 2 | TDoc KG 반영 | subprocess (Phase-1 RAN3 전체 재실행) | ⚠️ MERGE 멱등 |
| Task 3 | Resolution + Summary KG 반영 | subprocess (Phase-2 RAN3 증분 파싱 + 전체 로드) | ✅ 파싱 증분 |
| Task 4 | TDoc VDB 반영 | subprocess (Phase-6 RAN3 `--meetings`) | ✅ 신규 미팅만 |

### Task간 파일 준비

| 소스 (Task 1 산출물) | 대상 (Phase-1/2 RAN3 입력) |
|---------------------|----------------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/TDoc_List_TSGR3_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/Final_Report_RAN3-{N}.docx` |

> 주의: Final Report 자리에 이미 파일이 있으면 `_reports_below_best` 가 되쓸지 정한다. 놓인 파일의 판본 등급이 `find_report()` 가 고른 것보다 낮거나, 같은 등급인데 바이트가 다르거나, 이 회의의 회의록이 아니면 되쓰고, 더 높은 등급이면 둔다. 같은 등급 안의 차례(승인 TDoc 번호 · 정리본과 수정 표시본 · 저장 시각)도 선택자가 정하므로, 등급만 견주면 선택 규칙을 고친 뒤에도 옛 규칙이 고른 판본이 그 자리에 남는다. 이 규칙으로 다시 견주었을 때 RAN3 에서 되쓰인 회의는 10건(RAN3#118 · #122 · #123 · #127-bis · #91bis · #92 · #93 · #93bis · #97 · #98)이고, 그 가운데 본문 글이 실제로 달라 Phase-2 를 다시 파싱해야 했던 회의는 4건(#122 · #123 · #127-bis · #93)이다.

> 주의: `find_report()` 가 같은 등급의 두 후보를 비교할 때(`newer`)는 ① 둘 다 TDoc 번호를 포함하면 번호의 (연도, 일련), ② 이름 구조가 같을 때만 이름에 포함된 숫자열(판본 · 날짜), ③ 문서 속성의 저장 시각 순으로 비교한다. 구조가 다른 두 이름의 숫자열을 비교하면 날짜와 TDoc 번호를 비교하게 되고, 같은 구조여도 `R5-1744528_x` 와 `R5-260001_x` 는 숫자열로 비교하면 2017년 번호가 우선된다. 보관 여부는 폴더 깊이가 아니라 폴더 이름(`History` · `Archive` · 원본 서버 철자 `Histroy`)으로 판정한다.

### Task별 subprocess 호출

아래 인자는 RAN3#132 를 dry-run 으로 실행했을 때 로그에 남은 호출을 옮긴 것이다(아래 「dry-run 검증」 참고). `--skip-report-check` 는 이미 받아 둔 회의이고 회의록도 확보한 경우에만 붙는다. `03_transform_meeting.py` 는 아직 DOCX 로 바뀌지 않은 문서가 있을 때만 부르며, RAN3#132 는 미변환 문서가 0건이라 이 호출이 로그에 없다(인자 형태는 `02_extract_meeting.py` 와 같다).

```
Task 1:
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py TSGR3_132 --wg RAN3 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/02_extract_meeting.py TSGR3_132 --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/03_transform_meeting.py TSGR3_132 --wg RAN3 (미변환 문서가 있을 때만)
  + 파일 복사 (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN3/)

Task 2:
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/01_company_normalization.py (별칭표 갱신)
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/02_reference_classes.py
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py
  scripts/tsg/RAN/formal/RAN3/phase-1/neo4j/01_load_kg.py (Neo4j 7689, MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py --meetings RAN3#132  (파싱 + JSON-LD 5벌)
  scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py     (Agreement/Conclusion/WorkingAssumption + Summary ★ + Table)

Task 4:
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR3_132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN3#132 --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN3#132 --collection ran3_tdoc_chunks --wg RAN3
```

현행 Task 2는 위 과거 호출 기록에 더해 `03_tdoc_instances.py` 다음에 `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN3 --phase 1`을 실행합니다. 검사를 통과한 뒤 Neo4j 적재를 진행하며, 검사 실패 시 적재와 Task 완료 기록을 중단합니다. 기존 기대수 계약을 자동으로 다시 저장하지 않습니다. 위 dry-run 호출 수와 실행 시간은 이 검사 추가 전의 기록입니다.

### RAN1과의 구조적 차이

**첫째, JSON-LD 생성 단계가 파서 안에 있다.** RAN1은 파싱(`01_parse_all.py`)과 JSON-LD 생성(`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`)이 분리돼 있지만, RAN3는 `01_parse_all.py`가 파싱 직후 결의·요약·표·그림 인스턴스 6개 파일(`resolutions_agreements` / `resolutions_conclusions` / `resolutions_working_assumptions` / `summaries` / `tables` / `figures`)을 함께 생성합니다. `phase-2/ontology/` 디렉토리 자체가 없고, `meeting_pipeline.py`는 `phase2_ontology.exists()` 가드로 이 단계를 건너뛴다.

**둘째, 적재가 단일 스크립트다.** RAN1의 `02_load_roles.py` / `03_load_embedded.py`에 해당하는 별도 스크립트가 없고 `01_load_decisions.py` 하나가 전 클래스를 적재한다.

### RAN3 고유 — Phase-2 Task 3 Summary 포함

RAN1은 Phase-2에서 Agreement/Conclusion/WorkingAssumption 위주지만, **RAN3는 Moderator-led 세션의 Summary 노드가 Final Report의 핵심 정보원**이다. `01_load_decisions.py`가 `MERGE (sum:Tdoc:Summary {summaryId})`로 Summary를 적재하고, Moderator는 `MODERATED_BY → Company` 관계로 연결한다.

SessionNotes는 `chairedBy` 속성이 없어 제외했다(`01_load_decisions.py` 헤더 주석). 현행 RAN3 report parser는 Table과 Figure를 추출한다. 파서 산출·JSON-LD 생성·KG 적재를 구분해 각 타입의 연결과 수량을 대조한다. Chart 지원은 Figure와 별도로 확인한다.

### Task 3 증분 파싱 안전성

RAN3 에는 RAN1 의 `01_generate_jsonld.py` 같은 분리 단계가 없고, `01_parse_all.py` 가 파싱 뒤 `generate_jsonld()` 를 부른다. `01_parse_all.py --meetings RAN3#132` 는 대상 회의만 파싱하고 기존 `parsed_reports/*.json` 은 보존한다. 이어지는 `generate_jsonld()` 는 인자를 받지 않고 `parsed_reports/` 의 `RAN3_*.json` 전체를 읽어 결의·요약·표·그림 JSON-LD 6개 파일을 다시 씁니다. 그래서 `01_load_decisions.py` 의 `cleanup_stale_nodes` 가 회의 필터 없이 DB 전체(`MATCH (n:{label})`)에서 JSON-LD 에 없는 노드를 `DETACH DELETE` 해도, 다른 회의의 노드는 JSON-LD 에 남아 있으므로 지워지지 않는다. 정리 대상 라벨은 Agreement / Conclusion / WorkingAssumption / Table / Figure / Summary 여섯입니다.

> 주의: JSON-LD 를 파싱 대상 회의분만으로 덮어쓰면 위 정리 단계가 다른 회의의 노드를 지운다. 이 안전성은 `parsed_reports/` 에 모든 회의의 파싱 결과가 남아 있다는 데 기댄다. 위 내용은 코드상의 조건부 설명입니다. 다른 회의의 파싱 산출이 모두 유지된다는 전제 아래에서만 성립하며, 이번 검토에서 실제 증분 적재 후 노드 수를 측정하지 않았습니다.

### Task 4 적재 좁힘 — 회의 이름 형태 주의

`03_parse_full_scope.py`는 FTP 폴더명(`TSGR3_132`)으로 좁히지만, `02_load_qdrant.py`는 **파싱 산출 디렉토리 이름**으로 좁힌다. 그 이름은 정본형이 아니라 TDoc List가 적은 형태(개최 형식 표기가 남은 `RAN3#127-bis` 꼴)이고 Qdrant `payload.meetingId`가 그 이름을 그대로 받아 적는다. 그래서 정본형 식별자 하나로 파싱 산출 디렉토리를 지정하면 bis·e 회의는 한 건도 걸리지 않는다. `meeting_pipeline.py`는 이름을 짓지 않고 `parsed_meeting_dir_names()`(`phase-10/core/config_loader.py`)로 파싱 트리에서 실재하는 이름을 **찾아** 넘기며, 한 회의가 둘로 갈려 있으면 전부 넘긴다. 맞는 이름이 없으면 빈 목록이 반환되고 Task 4는 `[FAIL]`로 중단된다. 이름이 없는 경우를 적재 0건 성공으로 처리하지 않는다.

> 주의: Task 4 는 Phase-6 Step-1 의 다섯 단계를 `03_parse_full_scope.py` → `04_enhance_figures.py` → `05_enhance_equations.py` → `06_update_chunks.py` → `07_rechunk_all.py` 차례로 부른 뒤 `02_load_qdrant.py` 로 적재한다. 04~07 의 `--meeting` 은 파싱 산출 디렉토리 이름 하나와 글자 그대로 견주므로, `parsed_meeting_dir_names()` 가 찾은 이름마다 따로 부른다. 04~06 에는 `--resume` 을 붙이고, 07 은 기본 동작이 이미 다시 청킹한 문서를 건너뛰는 것이라 붙이지 않는다. 03 은 그림 색인에 `media/…` 경로만 적고 그림 파일은 복사하지 않으며 `equations.json` 의 `latex` 는 비워 둔다. 04 가 그림 파일을, 05 가 LaTeX 를 채우고, 06 이 그 수를 `chunks.json` 의 `figure_summary` · `equation_summary` 에 적는다. 이 셋의 결과는 Qdrant payload 에 들어가지 않지만, 07 이 그 뒤에 와야 하고 07 은 적재보다 앞서야 하므로 04~06 도 적재 전에 끝난다. 07은 100토큰 미만 청크를 이웃과 병합해 보고 2,000토큰 초과 청크를 나눈 뒤 `chunkIndex`를 새로 매긴다. 병합할 이웃이 없거나 병합 결과가 상한을 넘으면 작은 청크가 남을 수 있다. 포인트 ID 가 `md5("{tdocNumber}_{chunkIndex}")` 이고 적재기의 `--resume` 은 이미 있는 포인트를 건너뛰므로, 07 을 적재 뒤에 돌리면 실린 포인트와 `chunks.json` 이 어긋난다. 03은 문서 성공률이 95% 미만이면, 04~07은 오류 문서가 하나라도 있으면 exit 1로 Task 4를 멈춘다. 95% 기준 안에 든 03의 오류 문서는 단계 종료 코드 0 범위에 포함되므로 `logs/tsg/RAN/formal/RAN3/phase-6/`의 단계별 리포트 `errors`에서 따로 확인한다.

## Spec 대응

| Spec 항목 | 구현 |
|----------|------|
| §3.0 의존성 규칙 | Task 1→2→3 순차, Task 4는 Task 1·2 후 독립 |
| §3.1 Task 1 | data-collection 3개 스크립트 + 파일 준비 |
| §3.2 Task 2 | Phase-1 RAN3 전체 재실행 (MERGE 멱등, Neo4j 7689) |
| §3.3 Task 3 | Phase-2 RAN3 증분 파싱 + Summary 포함 |
| §3.4 Task 4 | Phase-6 RAN3 `--meetings` 증분 (ran3_tdoc_chunks) |
| §3.5 멱등 적재 | KG: MERGE, VDB: upsert |

### §4.2 결과 관측

`meeting_pipeline.py`의 `_run_script()`는 subprocess stdout에서 `##METRICS##` 마커로 시작하는 JSON 한 줄을 찾아 `incremental_state.json`의 `task_results`에 기록한다.

**기존 검토에서 마커 출력이 확인된 스크립트는 `03_transform_meeting.py`(Task 1)와 `02_load_qdrant.py`(Task 4) 둘이다.** Phase-1 `01_load_kg.py`와 Phase-2 `01_load_decisions.py`에는 `##METRICS##` 가 한 번도 나오지 않는다. 그래서 Task 2·3 의 결과는 빈 dict 이고, `StateManager.complete_task()` 는 결과가 비면 `task_results` 에 그 Task 항목을 만들지 않는다. 실제로 `update_history.json` 의 RAN3 레코드 82건 어느 것에도 `task_2` · `task_3` 메트릭이 없다. 아래 표의 "마커" 열이 각 항목의 상태다.

| Task | 스크립트 | 주요 메트릭 | 마커 |
|------|---------|-----------|------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success/fail`, `total_transformed` | ✅ 출력 |
| Task 2 | Phase-1 RAN3 `01_load_kg.py` | (설계상 `total_nodes`, `total_relationships`, `new_nodes`) | ❌ 미출력 → 기록 없음 |
| Task 3 | Phase-2 RAN3 `01_load_decisions.py` | (설계상 `agreements`, `conclusions`, `working_assumptions`, `summaries` ★, `tables`, stale cleanup 수) | ❌ 미출력 → 기록 없음 |
| Task 4 | Phase-6 RAN3 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` (ran3_tdoc_chunks) | ✅ 출력 |

**저장 위치**: `incremental_state.json` → `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 실행 로그·이력

| 산출물 | 경로 | 내용 |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/pipeline.log` | 실행 로그 (DEBUG 레벨, subprocess stdout/stderr 포함). 시나리오 A·B·C 를 dry-run 이 아닌 상태로 돌릴 때마다 run 디렉토리를 만들고 쓴다 |
| validation_report.json | `logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/validation_report.json` | CQ 결과 + 메트릭 스냅샷. 시나리오 A 에서 Task 1~4 가 모두 성공한 뒤 사후 CQ 검증이 같은 run 디렉토리에 쓴다 |
| validation_{회의ID}.json | `logs/tsg/RAN/formal/RAN3/phase-10/validation_{회의ID}.json` | `--validate-only` 가 쓰는 CQ 결과 (메트릭은 빈 값) |
| update_history.json | `logs/tsg/RAN/formal/RAN3/phase-10/update_history.json` | 누적 실행 이력 (10필드 레코드, WG-scoped). dry-run 이 아닐 때만 덧붙인다 |

> `logs/`는 각 PC에서 생성하는 실행 기록이며 Git 배포 대상에서 제외합니다. 이전 점검 당시 `logs/tsg/RAN/formal/RAN3/phase-10/` 에는 `update_history.json` 과 `validation_RAN3_130.json` 둘만 있고, run 디렉토리(그 안의 `pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않다.

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline — Task 1~4 조율 |

## 사용법

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# 시나리오 A: 한 회의 전체 처리 (Task 1→4)
python3 -m pipelines.meeting_pipeline RAN3#132

# 시나리오 B: 특정 Task만 재실행
python3 -m pipelines.meeting_pipeline RAN3#132 --task 3

# 시나리오 C: 자동 감지 (3GPP FTP 를 조회한다)
python3 -m pipelines.meeting_pipeline --auto

# 검증 모드: subprocess · 데이터 쓰기 없이 흐름만 확인
python3 -m pipelines.meeting_pipeline RAN3#132 --dry-run
```

> 주의: Task 4 가 든 `--dry-run` 은 V-4 에서 Qdrant 에 `GET /collections/ran3_tdoc_chunks` 를 한 번 보낸다(읽기만 한다). 그래서 Qdrant 가 꺼져 있으면 dry-run 도 V-4 에서 exit 1 로 멈춘다. 아래 「dry-run 검증」 참고.

## 과거 검증 기록과 수정 후 확인 범위

아래 dry-run 시간·호출 수·회의별 수치는 기존 검토 기록입니다. 이번 수정 후 운영 파이프라인과 FTP 자동 감지는 실행하지 않았습니다. 현재 상태·이력과 컬렉션 GET만 다시 확인했습니다. 수정 후 임시 데이터 확인 39개와 보고서 후보 확인 2개가 통과했고 pyflakes 오류는 없었습니다.

### 단위 검증

V-2 — `PipelineConfig.validate_meeting_id()`. `config/pipeline_config.json` 의 `meeting_range` 는 91~133 이다.

| 입력 | 결과 |
|------|------|
| `RAN3#132` | 통과 (FTP 폴더 `TSGR3_132`) |
| `RAN3#133` (범위 끝) | 통과 |
| `RAN3#134` | 거절 `범위 밖 (끝): RAN3#134. 최대: RAN3#133. 범위 갱신 필요` |
| `RAN3#90` | 거절 `범위 밖 (시작): RAN3#90. 최소: RAN3#91` |
| `RAN3-133` | 거절 `잘못된 형식: RAN3-133. 예: RAN3#123, RAN3#122b` |

V-3 — `validate_task()` 의 선행 조건은 Task 2 ← Task 1, Task 3·4 ← Task 1·2 이다.

- `RAN3#132` (state 의 `tasks_completed` = [1, 2, 3, 4]): Task 1~4 모두 통과.
- `RAN3#123` (state 의 `tasks_completed` = [1]): Task 2 통과. Task 3 은 `V-3 실패: Task 2 미완료. Task 3 실행 불가.`, Task 4 는 `V-3 실패: Task 2 미완료. Task 4 실행 불가.` 로 거절.

V-4 — `validation/pre_check.py` 의 `check_embedding_space()`. `validate()` 는 이번 실행의 Task 목록에 4 가 있을 때만 부른다(`run_all` 은 실제로 돌릴 Task 목록을, `--task N` 은 `(N,)` 을 넘긴다). config 의 `qdrant.collections.tdoc_chunks`(`ran3_tdoc_chunks`)에 `embedding_registry.encoder_for()` 가 선언한 인코더 차원과, Qdrant `GET /collections/ran3_tdoc_chunks` 의 `result.config.params.vectors.size` 를 견준다. 이전 점검에서는 로그 `[V-4] ran3_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024` 로 통과했다. 선언 없음 · 차원 불일치 · Qdrant 에 닿지 못함 · HTTP 오류 · 단일 벡터가 아닌 컬렉션은 거절하고, 컬렉션이 없으면(404) 잴 것이 없다고 로그에 남기고 통과한다. 이 갈래들과 Task 목록에 따른 호출 여부, 낡은 상태 키 처리는 가짜 Qdrant 를 끼운 `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` 가 확인한다(시험 전체 120/120 통과).

`parsed_meeting_dir_names()` — `RAN3#132` 는 `['RAN3#132']`, `RAN3#127bis` 는 `['RAN3#127-bis']` 를 돌려준다.

### dry-run 검증

코드를 읽고 먼저 확인한 것: dry-run 에서 `_run_script()` 는 subprocess 를 부르지 않고 `{}` 를 돌려준다. state 쓰기, `ontology/input/` 복사·삭제, run 디렉토리 생성, `pipeline.log` 파일 로깅, `update_history.json` 덧붙이기는 모두 dry-run 이 아닐 때만 한다. V-1 은 연결을 시도하지 않고 `[V-1] 연결 확인 건너뜀 (검증 모드)` 만 남긴다. 그 밖의 파일 쓰기는 `_phase1_tdoc_ids()` 가 TDoc_List 를 다른 이름으로 놓아 볼 때 여는 `tempfile.TemporaryDirectory()` 하나뿐이고, 블록이 끝나면 지워진다.

- CLI `python3 -m pipelines.meeting_pipeline RAN3#132 --dry-run`: V-1 건너뜀 로그와 위 V-4 통과 로그 뒤 Task 1~4 를 돌고 `=== RAN3#132 전체 처리 완료 ===` 로 exit 0, 9.9초. `[DRY RUN] 건너뜀` 로그는 14줄로 아래 `run_all(skip_validate=True)` 와 같고, 적재기 인자는 위 「Task별 subprocess 호출」 대로 `--resume --meetings RAN3#132 --collection ran3_tdoc_chunks --wg RAN3` 다. WARN · ERROR 로그는 없었다. 실행 전후 상태 파일 · 실행 기록의 sha256 은 아래 「실행 전후 불변」 값 그대로다. 시나리오 A·B 도 같은 `validate()` 를 거친다(dry-run 이 아닌 실행은 하지 않았다).
- Task 흐름은 따로 `MeetingPipeline(config, state, "RAN3#132", dry_run=True).run_all(skip_validate=True, scenario="A")` 로 확인했다. 결과 `True`, 9.0초. `[DRY RUN] 건너뜀` 로그는 14줄이다(Task 1: 2, Task 2: 4, Task 3: 2, Task 4: 6). Task 1 은 `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` 와 `변환 건너뜀: 미변환 문서 0건` 을 남겼고, 파일 준비는 `TDoc_List 이미 존재` · `Final Report 이미 존재` 였다. 회의록 후보 중 `R3-231936_R3_119_meeting_report.docx` · `R3-231101_R3_119_meeting_report.docx` · `R3-184402_RAN3-AH-1807_Meeting-Report-EOM.docx` 는 `소속 미달 0%` 로 제외됐다. Task 3 은 `phase-2/ontology/` 가 없어 `01_parse_all.py` 와 `01_load_decisions.py` 두 호출뿐이다. 위 「Task별 subprocess 호출」의 인자는 이 실행의 로그에서 옮겼다.
- 실행 전후 불변: `config/incremental_state.json` sha256 앞 16자 `d53b24093461b7e0` (13,021 바이트, `meeting_details` 22건, `processed_meetings` 55건), `update_history.json` sha256 앞 16자 `96d35403320a2dd4`, `logs/tsg/RAN/formal/RAN3/phase-10/` 목록(`update_history.json` · `validation_RAN3_130.json`), `ontology/input/tsg/RAN/formal/meetings/RAN3/` 의 `TDoc_List/` 63개 · `Final_Report/` 60개.
- 시나리오 C 는 돌리지 않았다. 코드상 `--auto` 는 `--dry-run` 이 붙어도 `ChangeDetector.scan_new_meetings(check_reports=True)` 가 `requests` 로 3GPP FTP 목록을 조회하고, 찾은 회의마다 오래된 것부터 `run_all(scenario="C")` 를 부르며 첫 실패에서 멈춘다.

### 실행 이력 (E2E)

`logs/tsg/RAN/formal/RAN3/phase-10/update_history.json` 을 그대로 집계한 값이다. 이 파일은 `.gitignore` 대상이라 디스크에만 있다.

- 레코드 82건, 대상 회의 22개.
- status: success 81, failed 1 (`RAN3#131` 의 Task 1, 0초).
- scenario: 82건 모두 B.
- tasks_run: [1] 30, [2] 17, [3] 31, [4] 4.
- cq_result: 82건 모두 `N/A`.
- 시나리오 A 레코드도, Task 1~4 를 한 번에 돌린 레코드도 없다.
- Task 4 레코드 4건(모두 시나리오 B, success):

| 회의 | 소요 | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|------|------|------|------|------|------|
| RAN3#131bis | 178초 | 2,538 | 0 | 0 | 248,294 |
| RAN3#132 | 207초 | 2,647 | 0 | 0 | 250,941 |
| RAN3#131 | 190초 | 2,686 | 0 | 0 | 253,627 |
| RAN3#124 | 1초 | 0 | 3,864 | 0 | 253,627 |

> 위 Task 4 수치는 04~07 보강 단계를 연결하기 전의 실행 기록입니다. 현재 배포 코드의 Task 4는 Phase-6의 03~07을 순서대로 실행한 뒤 `02_load_qdrant.py`로 적재합니다. 과거 수치를 현재 단계 구성의 실측 결과로 사용하지 않습니다.

`validation_RAN3_130.json` 은 `RAN3#130` 의 CQ 결과다. `cq_summary` 는 `12/13 PASS` 이고 통과하지 못한 항목은 `CQ-K3` 이다. 이 파일은 지금 `_save_validation_report()` 가 쓰는 형식과 다르다 — `metrics` 키가 없고, 코드가 쓰지 않는 `_note` 키가 있다.

> 주의: run 디렉토리(`pipeline.log` · `validation_report.json`)는 하나도 남아 있지 않고, 이력에도 시나리오 A 레코드가 없다. 그래서 한 실행에서 V-1 부터 Task 4 와 사후 CQ 까지 통과했다는 기록은 확인할 수 없다.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/new_meeting_update.md)
- [Step-3: ChangeDetector](step3_change-detector.md)
- [Step-5: Orchestrator + Validation](step5_orchestrator-validation.md)

## 수정된 실행 처리

회의를 직접 지정할 때는 `--auto`를 생략합니다. `--auto`와 회의 ID·`--task`·`--validate-only`의 동시 지정은 인자 오류로 거절합니다. 자동 실행 실패는 1, 상류 미발행 대기는 3으로 종료합니다. dry-run에서 로그 폴더와 검증 파일을 생성하지 않습니다. 실패·대기 subprocess의 stdout과 stderr를 남기며, 이력은 임시 JSON 파일을 완성한 뒤 교체합니다. TDoc 목록 캐시는 파일 내용 해시를 키에 포함하고 `Report`·`Reports` 후보를 같은 두 우선순위 안에서 모읍니다. Task 간 선행 조건과 CQ 판정 기준은 그대로입니다.
