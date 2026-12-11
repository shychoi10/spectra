# Step 4. Meeting pipeline (RAN3)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/step4_meeting-pipeline.md)

The pipeline runs the four tasks in Spec §3.0–§3.4. It supports scenarios A (full run), B (single task), and C (automatic discovery). RAN3 has a working-group-specific requirement to include moderator-led session summaries in Phase-2, Task 3. Its Phase-2 script sequence therefore differs from RAN1's.

## Design (Spec §3.0–§3.4)

### Subprocess execution strategy

The pipeline calls the RAN3 Phase-1/2/6 scripts (`scripts/tsg/RAN/formal/RAN3/phase-{1,2,6}/`) as subprocesses. The graph loader uses MERGE for idempotency (§3.5).

| Task | Purpose | Calls | Incremental scope |
|------|---------|-------|-------------------|
| Task 1 | Collect and parse data | Data-collection scripts | New meeting only |
| Task 2 | Add TDocs to the knowledge graph (KG) | Full rerun of RAN3 Phase-1 | Idempotent through MERGE |
| Task 3 | Add resolutions and summaries to the KG | Incremental RAN3 Phase-2 parsing with a full load | Incremental parsing |
| Task 4 | Add TDocs to the vector database (VDB) | RAN3 Phase-6 with `--meetings` | New meeting only |

### Files staged between tasks

| Source (Task 1 output) | Destination (RAN3 Phase-1/2 input) |
|------------------------|------------------------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/TDoc_List_TSGR3_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/Final_Report_RAN3-{N}.docx` |

> If the final report destination already contains a file, `_reports_below_best` decides whether to replace it. It replaces the file if its version tier is lower than the one selected by `find_report()`, if it is in the same tier but has different bytes, or if it is not this meeting's report. It keeps a higher-tier file. The selector also ranks candidates within the same tier by approved TDoc number, clean versus revision-marked copy, and save timestamp. Comparing only the tier would leave old selections in place when selection rules change. Applying the rule replaced files for 10 RAN3 meetings (RAN3#118, #122, #123, #127-bis, #91bis, #92, #93, #93bis, #97, and #98). The text changed in four of them, which needed Phase-2 reparsing (#122, #123, #127-bis, and #93).

> When `find_report()` uses `newer` to compare two candidates in the same tier, it compares (1) the year and serial number if both contain TDoc numbers, (2) the sequence of numbers in the filenames for versions and dates, but only if the names have the same structure, and (3) the save timestamp in the document properties. Comparing dissimilar names can confuse a date with a TDoc number. Even with the same structure, a bare numeric comparison between `R5-1744528_x` and `R5-260001_x` would prefer the 2017 number. Archival status comes from the folder name (`History`, `Archive`, or the original server spelling `Histroy`), not the folder depth.

### Subprocess calls by task

The following arguments come from the RAN3#132 dry-run log. See the dry-run verification below. The downloader uses `--skip-report-check` only when the meeting and its report are already available locally. The pipeline runs `03_transform_meeting.py` only if documents still need conversion to DOCX. The log does not show that call because RAN3#132 had zero pending conversions. Its argument format is the same as `02_extract_meeting.py`.

```
Task 1:
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py TSGR3_132 --wg RAN3 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/02_extract_meeting.py TSGR3_132 --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/03_transform_meeting.py TSGR3_132 --wg RAN3 (only if conversions are pending)
  + Copy files (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN3/)

Task 2:
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/01_company_normalization.py (update alias table)
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/02_reference_classes.py
  scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py
  scripts/tsg/RAN/formal/RAN3/phase-1/neo4j/01_load_kg.py (Neo4j 7689, MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py --meetings RAN3#132  (parsing and five JSON-LD sets in this log)
  scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py     (Agreement/Conclusion/WorkingAssumption, Summary, and Table)

Task 4:
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR3_132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN3#132 --resume --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN3#132 --wg RAN3
  scripts/tsg/RAN/formal/RAN3/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN3#132 --collection ran3_tdoc_chunks --wg RAN3
```

In addition to those historical calls, Task 2 now runs `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN3 --phase 1` after `03_tdoc_instances.py`. Neo4j loading begins only after this check passes. A check failure prevents loading and task completion from being recorded. The pipeline does not automatically overwrite the existing expected-count contract. The dry-run call counts and timings above predate this check.

### Structural differences from RAN1

**The parser generates JSON-LD directly.** RAN1 separates parsing (`01_parse_all.py`) from JSON-LD generation (`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`). In RAN3, `01_parse_all.py` parses reports and then generates six instance files for resolutions, summaries, tables, and figures (`resolutions_agreements`, `resolutions_conclusions`, `resolutions_working_assumptions`, `summaries`, `tables`, and `figures`). The `phase-2/ontology/` directory does not exist. `meeting_pipeline.py` skips the separate generation step via the `phase2_ontology.exists()` guard.

**One script loads all classes.** RAN3 has no equivalents of RAN1's `02_load_roles.py` and `03_load_embedded.py`. `01_load_decisions.py` handles the entire load.

### RAN3-specific Phase-2 Summary loading in Task 3

RAN1 Phase-2 mainly handles Agreement, Conclusion, and WorkingAssumption nodes. RAN3 uses Summary nodes for moderator-led sessions as a key source of information from the final report. `01_load_decisions.py` loads those nodes with `MERGE (sum:Tdoc:Summary {summaryId})` and links the moderator to the company through `MODERATED_BY → Company`.

SessionNotes were left out because they lack the `chairedBy` property (see the `01_load_decisions.py` header). The current RAN3 report parser extracts Table and Figure instances. Compare relationships and counts for each type separately across parser outputs, generated JSON-LD, and KG loading. Verify Chart support separately from Figure.

### Task 3. Safety of incremental parsing

RAN3 has no separate step like RAN1's `01_generate_jsonld.py`. Its `01_parse_all.py` calls `generate_jsonld()` after parsing. `01_parse_all.py --meetings RAN3#132` parses only the target meeting and preserves existing `parsed_reports/*.json`. `generate_jsonld()` then takes no arguments. It reads all `RAN3_*.json` files under `parsed_reports/` and rewrites the six JSON-LD files for resolutions, summaries, tables, and figures. This means `cleanup_stale_nodes` in `01_load_decisions.py` can run across the database with `MATCH (n:{label})` and `DETACH DELETE` nodes absent from the JSON-LD without deleting other meetings whose rows remain in the JSON-LD. Cleanup applies to Agreement, Conclusion, WorkingAssumption, Table, Figure, and Summary.

> Overwriting the JSON-LD with only the target meeting causes cleanup to delete nodes from other meetings. The safeguard depends on preserving the parsed output for every meeting in `parsed_reports/`. This is a condition inferred from code. This review did not measure node counts after a live incremental load.

### Task 4. Narrow the load using the correct meeting name

`03_parse_full_scope.py` filters by FTP folder name (`TSGR3_132`), whereas `02_load_qdrant.py` filters by the **parsed output directory name**. That name preserves the TDoc List spelling, such as `RAN3#127-bis`, rather than using the canonical ID. Qdrant `payload.meetingId` preserves the same spelling. Passing a single canonical ID as the output directory name can therefore miss bis or electronic meetings. `meeting_pipeline.py` uses `parsed_meeting_dir_names()` (`phase-10/core/config_loader.py`) to find actual names in the parsed tree and passes all matches if a meeting spans two directories. If no matching names exist, the function returns an empty list and Task 4 stops with `[FAIL]`. A missing directory is not a successful load of zero records.

> Task 4 runs the five Phase-6 Step-1 stages in order (`03_parse_full_scope.py`, `04_enhance_figures.py`, `05_enhance_equations.py`, `06_update_chunks.py`, and `07_rechunk_all.py`), then loads with `02_load_qdrant.py`. In stages 04–07, `--meeting` matches exactly one parsed output directory name. The pipeline calls each stage for each name returned by `parsed_meeting_dir_names()`. Stages 04–06 use `--resume`. Stage 07 already skips documents it has rechunked. Stage 03 records `media/…` paths in the figure index without copying figure files and leaves `latex` in `equations.json` empty. Stage 04 fills in figure files, 05 populates LaTeX, and 06 puts their counts in `figure_summary` and `equation_summary` in `chunks.json`. These outputs are not part of the Qdrant payload. They still precede loading because stage 07 runs after them and must finish before the load. Stage 07 tries to merge chunks shorter than 100 tokens with neighboring chunks and splits chunks longer than 2,000 tokens before reassigning `chunkIndex`. A small chunk can remain if it has no neighbor or merging would exceed the limit. Point IDs use `md5("{tdocNumber}_{chunkIndex}")`, and the loader's `--resume` skips existing points. Running 07 after loading would make indexed points diverge from `chunks.json`. Stage 03 exits with code 1 if fewer than 95% of documents succeed. Stages 04–07 exit with code 1 if any document fails. A per-document error in 03 can coexist with an overall zero exit code when the success rate meets the threshold. Check `errors` in the per-stage reports under `logs/tsg/RAN/formal/RAN3/phase-6/`.

## Spec coverage

| Spec item | Implementation |
|-----------|----------------|
| §3.0 Dependencies | Run Tasks 1, 2, and 3 in order. Task 4 is independent of Task 3 after Tasks 1 and 2. |
| §3.1 Task 1 | Three data-collection scripts and file staging |
| §3.2 Task 2 | Full rerun of RAN3 Phase-1 (idempotent MERGE, Neo4j 7689) |
| §3.3 Task 3 | Incremental RAN3 Phase-2 parsing, including summaries |
| §3.4 Task 4 | Incremental RAN3 Phase-6 using `--meetings` (ran3_tdoc_chunks) |
| §3.5 Idempotent loading | MERGE for KG and upsert for VDB |

### §4.2 Inspect task results

`_run_script()` in `meeting_pipeline.py` looks for a JSON line in subprocess stdout prefixed with `##METRICS##`. It records that line in `task_results` in `incremental_state.json`.

**Earlier review found the marker only in `03_transform_meeting.py` (Task 1) and `02_load_qdrant.py` (Task 4).** Phase-1 `01_load_kg.py` and Phase-2 `01_load_decisions.py` emit no `##METRICS##` marker. Tasks 2 and 3 therefore return an empty dictionary. `StateManager.complete_task()` does not create a `task_results` entry for an empty result. None of the 82 RAN3 entries in `update_history.json` had metrics for `task_2` or `task_3`.

| Task | Script | Key metrics | Marker |
|------|--------|-------------|--------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success/fail`, `total_transformed` | Emitted |
| Task 2 | RAN3 Phase-1 `01_load_kg.py` | Planned metrics `total_nodes`, `total_relationships`, and `new_nodes` | Not emitted or recorded |
| Task 3 | RAN3 Phase-2 `01_load_decisions.py` | Planned metrics `agreements`, `conclusions`, `working_assumptions`, `summaries`, `tables`, and stale cleanup count | Not emitted or recorded |
| Task 4 | RAN3 Phase-6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` (ran3_tdoc_chunks) | Emitted |

**Storage location:** `meeting_details.{meetingId}.task_results.task_{N}` in `incremental_state.json`.

### §4.2 Run logs and history

| Artifact | Path | Contents |
|----------|------|----------|
| pipeline.log | `logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/pipeline.log` | DEBUG-level execution log, including subprocess stdout/stderr. Written in a new run directory when scenarios A, B, or C run outside dry-run mode. |
| validation_report.json | `logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/validation_report.json` | CQ results and metric snapshot, written to the same directory by post-run CQ validation after all four tasks succeed in Scenario A. |
| validation_{회의ID}.json | `logs/tsg/RAN/formal/RAN3/phase-10/validation_{회의ID}.json` | CQ results written by `--validate-only`, with no metric values. |
| update_history.json | `logs/tsg/RAN/formal/RAN3/phase-10/update_history.json` | Cumulative history of ten-field, WG-scoped records. Appended only outside dry-run mode. |

> `logs/` holds local execution records and is excluded from Git distribution. The earlier review found only `update_history.json` and `validation_RAN3_130.json` in `logs/tsg/RAN/formal/RAN3/phase-10/`, with no run directories containing `pipeline.log` or `validation_report.json`.

## Artifacts

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline coordinates Tasks 1–4. |

## Usage

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# Scenario A: Process one meeting in full (Tasks 1–4)
python3 -m pipelines.meeting_pipeline RAN3#132

# Scenario B: Rerun one task
python3 -m pipelines.meeting_pipeline RAN3#132 --task 3

# Scenario C: Discover meetings automatically (queries the 3GPP FTP directory)
python3 -m pipelines.meeting_pipeline --auto

# Verification mode: Inspect the flow without subprocesses or data writes
python3 -m pipelines.meeting_pipeline RAN3#132 --dry-run
```

> A `--dry-run` that includes Task 4 still issues one read-only Qdrant `GET /collections/ran3_tdoc_chunks` for V-4. If Qdrant is off, even a dry-run stops at V-4 with exit code 1. See dry-run verification below.

## Earlier verification and checks performed after changes

Dry-run timings, call counts, and meeting-specific metrics below come from earlier review records. This review did not run the production pipeline or FTP discovery. It only rechecked current state, history, and the Qdrant collection GET response. A total of 39 checks using temporary data and two report candidate checks passed. Pyflakes reported no errors.

### Unit checks

V-2 uses `PipelineConfig.validate_meeting_id()`. `meeting_range` in `config/pipeline_config.json` is 91–133.

| Input | Result |
|-------|--------|
| `RAN3#132` | Pass (FTP folder `TSGR3_132`) |
| `RAN3#133` (upper bound) | Pass |
| `RAN3#134` | Refused: `범위 밖 (끝): RAN3#134. 최대: RAN3#133. 범위 갱신 필요` (above the upper bound, update the range) |
| `RAN3#90` | Refused: `범위 밖 (시작): RAN3#90. 최소: RAN3#91` (below the lower bound) |
| `RAN3-133` | Refused: `잘못된 형식: RAN3-133. 예: RAN3#123, RAN3#122b` (invalid syntax) |

V-3 uses `validate_task()`. Task 2 requires Task 1. Tasks 3 and 4 require Tasks 1 and 2.

- `RAN3#132` (state `tasks_completed` = [1, 2, 3, 4]): Tasks 1–4 all pass.
- `RAN3#123` (state `tasks_completed` = [1]): Task 2 passes. Task 3 is refused with `V-3 실패: Task 2 미완료. Task 3 실행 불가.` and Task 4 with `V-3 실패: Task 2 미완료. Task 4 실행 불가.`, both because Task 2 is incomplete.

V-4 uses `check_embedding_space()` in `validation/pre_check.py`. `validate()` calls it only when the execution includes Task 4. `run_all` passes the planned tasks, and `--task N` passes `(N,)`. It compares the encoder dimension declared by `embedding_registry.encoder_for()` for config `qdrant.collections.tdoc_chunks` (`ran3_tdoc_chunks`) with `result.config.params.vectors.size` from Qdrant's `GET /collections/ran3_tdoc_chunks`. Earlier review recorded a pass via `[V-4] ran3_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024` (actual and declared dimensions are both 1024). It rejects a missing declaration, a dimensional mismatch, unreachable Qdrant, HTTP errors, or a collection that does not have a single vector definition. On a missing collection (404), it logs that there is nothing to measure and passes. `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` uses a fake Qdrant server to check these cases, selection by the list of tasks, and old state keys (120/120 tests passed in that run).

`parsed_meeting_dir_names()` returns `['RAN3#132']` for `RAN3#132` and `['RAN3#127-bis']` for `RAN3#127bis`.

### Dry-run verification

Code inspection confirmed that `_run_script()` returns `{}` without launching subprocesses in dry-run mode. State writes, copies and deletions in `ontology/input/`, run directory creation, logging to `pipeline.log`, and changes to `update_history.json` occur only outside dry-run. V-1 does not attempt a connection and logs only `[V-1] 연결 확인 건너뜀 (검증 모드)` (skipped in verification mode). The only other write is a `tempfile.TemporaryDirectory()` used by `_phase1_tdoc_ids()` when inspecting the TDoc List under another name. The directory is removed when the block ends.

- CLI `python3 -m pipelines.meeting_pipeline RAN3#132 --dry-run` skipped V-1, passed V-4, traversed Tasks 1–4, printed `=== RAN3#132 전체 처리 완료 ===` (processing complete), and exited with code 0 in 9.9 seconds. It had 14 `[DRY RUN] 건너뜀` (skipped) entries, as did `run_all(skip_validate=True)` below. Loader arguments were `--resume --meetings RAN3#132 --collection ran3_tdoc_chunks --wg RAN3` as shown under subprocess calls. There were no WARN or ERROR messages. State file and history SHA-256 digests before and after match the values below. Scenarios A and B use the same `validate()`. Neither ran outside dry-run mode.
- Task flow was checked separately with `MeetingPipeline(config, state, "RAN3#132", dry_run=True).run_all(skip_validate=True, scenario="A")`. It returned `True` in 9.0 seconds. It logged 14 `[DRY RUN] 건너뜀` entries (Task 1: 2, Task 2: 4, Task 3: 2, Task 4: 6). Task 1 logged `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` (meeting and report already local) and `변환 건너뜀: 미변환 문서 0건` (no conversions needed). Staging reported `TDoc_List 이미 존재` and `Final Report 이미 존재` (files already present). Candidates `R3-231936_R3_119_meeting_report.docx`, `R3-231101_R3_119_meeting_report.docx`, and `R3-184402_RAN3-AH-1807_Meeting-Report-EOM.docx` were excluded with `소속 미달 0%` (0% meeting match). Task 3 had only two calls, to `01_parse_all.py` and `01_load_decisions.py`, because there was no `phase-2/ontology/` directory. The earlier subprocess examples come from this run.
- Unchanged before and after: first 16 SHA-256 characters of `config/incremental_state.json`, `d53b24093461b7e0` (13,021 bytes, 22 `meeting_details`, 55 `processed_meetings`), and `update_history.json`, `96d35403320a2dd4`. `logs/tsg/RAN/formal/RAN3/phase-10/` still held `update_history.json` and `validation_RAN3_130.json`. `ontology/input/tsg/RAN/formal/meetings/RAN3/` still held 63 files in `TDoc_List/` and 60 in `Final_Report/`.
- Scenario C was not run. In the code, `--auto` calls `ChangeDetector.scan_new_meetings(check_reports=True)` and makes `requests` calls to list the 3GPP FTP directory even with `--dry-run`. It calls `run_all(scenario="C")` on discovered meetings in oldest-first order and stops at the first failure.

### End-to-end execution history

These numbers are a direct summary of `logs/tsg/RAN/formal/RAN3/phase-10/update_history.json`, which is excluded by `.gitignore` and exists only locally.

- 82 records for 22 meetings.
- Status totals: 81 successes and one failure (Task 1 for `RAN3#131`, 0 seconds).
- All 82 runs used Scenario B.
- `tasks_run` counts: [1] 30, [2] 17, [3] 31, [4] 4.
- `cq_result` was `N/A` for all 82 records.
- There is no Scenario A entry or record of Tasks 1–4 in one run.
- Four Task 4 records, all Scenario B successes:

| Meeting | Duration | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|---------|----------|--------------------|-------------------|------------------|----------------------|
| RAN3#131bis | 178 s | 2,538 | 0 | 0 | 248,294 |
| RAN3#132 | 207 s | 2,647 | 0 | 0 | 250,941 |
| RAN3#131 | 190 s | 2,686 | 0 | 0 | 253,627 |
| RAN3#124 | 1 s | 0 | 3,864 | 0 | 253,627 |

> These Task 4 metrics predate the addition of stages 04–07. Task 4 in the current distribution runs Phase-6 stages 03–07 before loading with `02_load_qdrant.py`. Do not treat the earlier numbers as measurements of the current stage sequence.

`validation_RAN3_130.json` contains CQ results for `RAN3#130`. Its `cq_summary` is `12/13 PASS`, with `CQ-K3` failing. It differs from the format now written by `_save_validation_report()`. There is no `metrics` key and it contains `_note`, which the current code does not write.

> There are no run directories with `pipeline.log` or `validation_report.json` and there is no Scenario A record in the history. These records do not substantiate a single run passing V-1, Tasks 1–4, and post-run CQs.

---

## Related documents

- [README](README.md)
- [Design specification](design-spec/new_meeting_update.md)
- [Step 3. ChangeDetector](step3_change-detector.md)
- [Step 5. Orchestrator and validation](step5_orchestrator-validation.md)

## Updated execution behavior

Omit `--auto` when specifying a meeting. Combining `--auto` with a meeting ID, `--task`, or `--validate-only` is rejected as an argument error. Automatic run failure returns exit code 1. Waiting for upstream publication returns 3. Dry-run does not create log directories or validation files. The pipeline retains stdout and stderr for failed or waiting subprocesses and updates history by writing and then replacing a temporary JSON file. The TDoc List cache key includes a file-content hash. `Report` and `Reports` candidates are collected using the same two priority levels. Prerequisites between tasks and CQ criteria are unchanged.
