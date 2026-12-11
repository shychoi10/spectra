# Task 4 — Meeting pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-10/step4_meeting-pipeline.md)

> Record scope: The dry-run durations, corpus totals, and 98 run entries below are earlier observations. The corresponding code review ran 39 isolated checks, two checks of Report/Reports selection, and 120 shared vector-space checks. Each record indicates whether the operational CLI, FTP, Neo4j, or CQs were rerun.

Run the four tasks in Spec §3.0–§3.4 in order. The pipeline supports scenario A (full run), B (single-task run), and C (automatic detection).

## Design (Spec §3.0–§3.4)

### Execution strategy

Call existing Phase 1, 2, and 6 scripts as subprocesses. Phase 1 and Phase 2 use the idempotent MERGE pattern (Spec §3.5). Phase 2 and Phase 6 receive meeting targets via `--meetings`. Phase 1 merges the complete metadata.

| Task | Purpose | Invocation | Incremental behavior |
|------|------|----------|----------|
| Task 1 | Collect and parse data | Subprocess (data-collection scripts) | New meetings only |
| Task 2 | Update the TDoc KG | Subprocess (rerun Phase 1 in full) | Idempotent MERGE |
| Task 3 | Apply Resolution updates to the KG | Subprocess (incremental Phase 2 parsing and full load) | Incremental parsing and idempotent MERGE |
| Task 4 | Update the TDoc VDB | Subprocess (Phase 6 `--meetings`) | New meetings only |

### File preparation (stage inputs for Phases 1 and 2)

| Source (Task 1 output) | Destination (Phase 1/2 input) |
|---------------------|---------------------|
| TDoc List Excel file under `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/{FTP folder}/` (first choose the `(final)` file in `Report/`, then fall back to `Docs/`) | `ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/TDoc_List_{FTP folder}{original extension}` (for example, `TDoc_List_TSGR5__111_Dalian.xlsx`) |
| Final report DOCX under `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/{FTP folder}/`, chosen by `find_report()` in `core/minutes_recognizer.py` | `ontology/input/tsg/RAN/formal/meetings/RAN5/Final_Report/Final_Report_RAN5-{meeting number}.docx` (for example, `Final_Report_RAN5-111.docx`) |

> When the destination already contains a final report, `_reports_below_best` decides whether to replace it. It replaces a lower-ranked file, a same-ranked file with different bytes, or a report for the wrong meeting. It keeps a higher-ranked file. Within a rank, the selector determines which candidate wins using approved TDoc ID, clean versus change-marked copy, and last-saved time. Comparing only ranks would preserve a file selected by earlier rules even after the selection criteria changed. In an earlier recheck, the rule replaced reports for two meetings (RAN5#88 and #98). Only #98 had a substantive text change that required repeating Phase 2 parsing.

> When `find_report()` compares two same-ranked candidates with `newer`, it compares their TDoc IDs as (year, serial) if both are present, then numeric components such as revision and date only if the filenames have the same structure, and finally the last-saved time from document properties. Comparing numeric components across filename structures can compare a date against a TDoc ID. Even within a shared structure, a plain numeric comparison of `R5-1744528_x` and `R5-260001_x` would give precedence to the 2017 ID. Archived status depends on directory names like `History`, `Archive`, and the upstream spelling `Histroy` instead of directory depth.

### Subprocess calls by task

The arguments below come from the RAN5#111 dry run described later on this page. RAN5 FTP folder names include the city, for example `TSGR5__111_Dalian`. The pipeline adds `--skip-report-check` only when it already has the meeting files and the final report. It calls `03_transform_meeting.py` only when documents still need conversion to DOCX. The run for RAN5#111 had no unconverted documents, so its log omits that call. The conversion arguments follow the same form as `02_extract_meeting.py`.

```
Task 1:
  scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/01_download_meeting.py TSGR5__111_Dalian --wg RAN5 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/02_extract_meeting.py TSGR5__111_Dalian --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/03_transform_meeting.py TSGR5__111_Dalian --wg RAN5 (only when unconverted documents remain)
  + Copy files (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN5/)

Task 2:
  scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/01_company_normalization.py (refresh the alias map)
  scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/02_reference_classes.py (rerun in full)
  scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/03_tdoc_instances.py (rerun in full)
  scripts/tsg/RAN/formal/RAN5/phase-1/neo4j/01_load_kg.py (MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py --meetings RAN5#111 (incremental parsing and four JSON-LD outputs)
  scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py (MERGE + stale cleanup — Conclusion/Table/Figure + Discussion property)

Task 4:
  scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR5__111_Dalian --resume --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN5#111 --resume --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN5#111 --resume --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN5#111 --resume --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN5#111 --wg RAN5
  scripts/tsg/RAN/formal/RAN5/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN5#111 --collection ran5_tdoc_chunks --wg RAN5
```

The current Task 2 adds `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN5 --phase 1` after `03_tdoc_instances.py`. It loads Neo4j only after this check passes. A failed check prevents loading and recording task completion. The run does not automatically recreate the existing expected-count contract. The dry-run call counts and durations on this page predate this check.

### Structural differences from RAN1

**The parser generates JSON-LD directly.** RAN1 separates parsing (`01_parse_all.py`) from JSON-LD generation (`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`). RAN5 emits four sets of instances (`resolutions_conclusions`, `discussions`, `tables`, and `figures`) in `01_parse_all.py` immediately after parsing. Since it has no `phase-2/ontology/` directory, the `phase2_ontology.exists()` check in `meeting_pipeline.py` skips the separate generation step.

**One script handles loading.** RAN5 does not have equivalents for RAN1’s `02_load_roles.py` and `03_load_embedded.py` scripts.

**The decision categories differ.** The current RAN5 parser extracts Conclusion, Table, Figure, and Discussion. It has only one decision node type, Conclusion, and generates no Agreement, WorkingAssumption, or Summary JSON-LD. The embedded content types are Table and Figure.

**Discussion is RAN5-specific.** The parser writes Discussion text to `discussions.jsonld`. The loader `01_load_decisions.py` sets it on the **`Tdoc.discussionText` property rather than creating a node**. `remove_stale_discussion_text()` clears the property for discussions missing from the new JSON-LD.

### Safe incremental parsing in Task 3

`01_parse_all.py --meetings RAN5#111` parses only the selected meeting and preserves existing `parsed_reports/*.json` files. There is no separate generation step like `01_generate_jsonld.py` in RAN1. After parsing, `generate_jsonld()` takes no argument, reads every `RAN5_*.json` file under `parsed_reports/` regardless of the parse scope, and rebuilds `resolutions_conclusions`, `discussions`, `tables`, and `figures`. `cleanup_stale_nodes` in `01_load_decisions.py` uses a database-wide match (`MATCH (n:{label})`) and removes nodes absent from the JSON-LD with `DETACH DELETE`. Keeping all other meetings’ parsed results is what protects their nodes. Cleanup affects Conclusion, Table, and Figure, and discussion text is cleaned up separately.

> If a meeting’s `RAN5_*.json` is missing under `parsed_reports/`, the next load may clear its Conclusion, Table, and Figure nodes and discussion text. This behavior was checked in the code. The earlier review did not start Neo4j and measure post-update node counts.

### Task 4 — Select the exact meeting directory names

`03_parse_full_scope.py` uses the FTP folder name (`TSGR5__111_Dalian`) for selection, while `02_load_qdrant.py` filters on **the names of parsed output directories**. These use the TDoc list form, including format suffixes such as `RAN5#86-e`, instead of only the canonical ID. Qdrant stores the directory name in `payload.meetingId`. A filter using just a canonical ID can therefore miss bis or e-meeting variants. `meeting_pipeline.py` uses `parsed_meeting_dir_names()` from `phase-10/core/config_loader.py` to find real directories in the parse tree instead of predicting their names. It forwards all matches if a meeting spans two directories. If there are no matches, it stops Task 4 with `[FAIL]` instead of reporting a successful empty load.

> Task 4 runs the five Phase 6 Step 1 scripts in order: `03_parse_full_scope.py`, `04_enhance_figures.py`, `05_enhance_equations.py`, `06_update_chunks.py`, and `07_rechunk_all.py`, followed by `02_load_qdrant.py`. Steps 04–07 compare `--meeting` to one exact parsed directory name, so the pipeline runs them for each directory from `parsed_meeting_dir_names()`. It adds `--resume` to 04–06 but not to 07, which already skips documents that were rechunked. Step 03 records only `media/…` paths in the figure index and leaves `latex` empty in `equations.json`. Steps 04 and 05 fill in the figure files and LaTeX respectively, and 06 writes the counts to `figure_summary` and `equation_summary` in `chunks.json`. Although these results do not enter the Qdrant payload, 04–06 must finish before 07, and 07 must finish before ingestion. Step 07 rebuilds chunks in the 100–2,000 token range and renumbers `chunkIndex`. Point IDs use `md5("{tdocNumber}_{chunkIndex}")`, and the loader’s `--resume` skips existing points. Running 07 after loading would put the stored points out of sync with `chunks.json`. Step 03 exits 1 and stops Task 4 if document success falls below 95%. Steps 04–07 stop Task 4 if any document fails. Errors below step 03’s threshold can occur with exit code 0, so check the `errors` entries in the reports under `logs/tsg/RAN/formal/RAN5/phase-6/`.

## Spec mapping

| Spec item | Implementation |
|----------|------|
| §3.0 Dependencies | Tasks 1, 2, and 3 run in order. Task 4 is independent after Tasks 1 and 2 finish. |
| §3.1 Task 1 | Three data-collection scripts and file preparation |
| §3.2 Task 2 | Full Phase 1 rerun (idempotent MERGE) |
| §3.3 Task 3 | Incremental Phase 2 parsing and a full load. Cleanup safety depends on preserving every parsed report. |
| §3.4 Task 4 | Incremental Phase 6 by `--meetings` plus `--resume` |
| §3.5 Idempotent loads | KG uses MERGE, VDB uses upsert |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (scenario B) |

### §4.2 Collect metrics and logs

`_run_script()` in `meeting_pipeline.py` looks for a JSON line in a subprocess’s stdout beginning with `##METRICS##` and records it under `task_results` in `incremental_state.json`.

**Only `03_transform_meeting.py` (Task 1) and `02_load_qdrant.py` (Task 4) currently emit that marker in RAN5.** Phase 1’s `01_load_kg.py` and Phase 2’s `01_load_decisions.py` do not emit it. Task 2 and Task 3 results are therefore empty dicts, and `StateManager.complete_task()` omits a `task_results` entry for an empty result. None of the 98 RAN5 records in `update_history.json` contained `task_2` or `task_3` metrics. The marker column shows which metrics are emitted.

| Task | Script | Metrics | Marker |
|------|---------|--------|------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success`, `transform_named_only`, `transform_fail`, `transform_timeout`, `already_final`, `target_occupied`, `drm_wrapped`, `irm_encrypted`, `total_transformed` (only when conversion runs). The pipeline always adds `transformed_files`, the file count under `derived/` | Emits marker |
| Task 2 | Phase-1 `01_load_kg.py` | (specified in the design: `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`, `new_companies`) | No marker or record |
| Task 3 | Phase-2 `01_load_decisions.py` | (specified in the design: `conclusions`, `tables`, `discussionText` update count, stale cleanup count) | No marker or record |
| Task 4 | Phase-6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` | Emits marker |

**Storage location**: `incremental_state.json` at `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 Run logs and history

| Artifact | Path | Contents |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN5/phase-10/{date}_{meeting_id}/pipeline.log` | DEBUG execution log, including subprocess stdout and stderr. Each actual run in scenarios A, B, and C creates a run directory and writes this file. |
| validation_report.json | `logs/tsg/RAN/formal/RAN5/phase-10/{date}_{meeting_id}/validation_report.json` | CQ results and a metrics snapshot. In scenario A, post-validation writes this to the same directory after Tasks 1–4 succeed. |
| validation_{meeting_id}.json | `logs/tsg/RAN/formal/RAN5/phase-10/validation_{meeting_id}.json` | CQ results written by `--validate-only`, with empty metrics. |
| update_history.json | `logs/tsg/RAN/formal/RAN5/phase-10/update_history.json` | Accumulated history with WG-scoped records of ten fields each. Actual runs append to this file. |

> Logs under `logs/` are generated on each PC and excluded from Git. At the earlier review, the log directory contained only `update_history.json`, `validation_RAN5_110.json`, `aria2c_download_TSGR5_80_Gothenburg.notfound.txt`, and `aria2c_download_TSGR5_82_Athens.notfound.txt`. There were no run directories containing `pipeline.log` or `validation_report.json`.

## Output files

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline class that orchestrates Tasks 1–4 |

## Usage

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-10

# Scenario A: process one meeting end to end (Tasks 1–4)
python3 -m pipelines.meeting_pipeline RAN5#111

# Scenario B: rerun a single task
python3 -m pipelines.meeting_pipeline RAN5#111 --task 3

# Scenario C: automatic detection (queries 3GPP FTP)
python3 -m pipelines.meeting_pipeline --auto

# Validation mode: inspect the workflow without subprocesses or data writes
python3 -m pipelines.meeting_pipeline RAN5#111 --dry-run
```

> A Task 4 dry run sends a single read-only `GET /collections/ran5_tdoc_chunks` request to Qdrant in V-4. If Qdrant is off, the dry run stops in V-4 with exit code 1. See Dry-run verification below.

## Verification results

These CLI and workflow results were recorded for the earlier review’s working tree. Neo4j was not started, and `--auto`, which queries 3GPP FTP, was not run. Qdrant (6333) received only the V-4 GET.

### Unit checks

V-2 — `PipelineConfig.validate_meeting_id()`. The `meeting_range` in `config/pipeline_config.json` is 76–112.

| Input | Result |
|------|------|
| `RAN5#111` | Pass (FTP folder `TSGR5__111_Dalian`) |
| `RAN5#112` (upper bound) | Pass |
| `RAN5#113` | Refused `범위 밖 (끝): RAN5#113. 최대: RAN5#112. 범위 갱신 필요` |
| `RAN5#75` | Refused `범위 밖 (시작): RAN5#75. 최소: RAN5#76` |
| `RAN5-112` | Refused `잘못된 형식: RAN5-112. 예: RAN5#123, RAN5#122b` |

V-3 — Prerequisites checked by `validate_task()` are Task 1 for Task 2, and Tasks 1 and 2 for Tasks 3 and 4.

- `RAN5#111` with `tasks_completed` = [1, 2, 3, 4]: all four tasks pass.
- `RAN5#88` with `tasks_completed` = [1]: Task 2 passes. Task 3 is refused with `V-3 실패: Task 2 미완료. Task 3 실행 불가.`; Task 4 with `V-3 실패: Task 2 미완료. Task 4 실행 불가.` Both messages indicate that Task 2 must finish first.

V-4 — `check_embedding_space()` in `validation/pre_check.py`. `validate()` calls it only when the task list includes Task 4 (`run_all` supplies the actual list and `--task N` supplies `(N,)`). It compares the dimension declared by `embedding_registry.encoder_for()` for `qdrant.collections.tdoc_chunks` (`ran5_tdoc_chunks`) with `result.config.params.vectors.size` from Qdrant’s `GET /collections/ran5_tdoc_chunks`. The earlier verification passed with `[V-4] ran5_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024`, meaning the actual and declared bge-m3 dimensions both matched 1024. An undeclared encoder dimension, a dimension mismatch, unreachable Qdrant, an HTTP error, or a collection without a single vector configuration fails the check. A missing collection (404) passes and is logged because there is nothing to measure. The mock-Qdrant suite `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` covers these branches, selection by task list, and legacy state keys (120/120 passed in the earlier review).

`parsed_meeting_dir_names()` — `RAN5#111` returns `['RAN5#111']`, and `RAN5#86` returns `['RAN5#86-e']`.

### Dry-run verification

Code inspection confirmed that `_run_script()` returns `{}` without starting a subprocess in dry run. State writes, copies or deletes under `ontology/input/`, run directory creation, file logging to `pipeline.log`, and appending to `update_history.json` happen only during an actual run. V-1 does not connect and logs `[V-1] 연결 확인 건너뜀 (검증 모드)` to indicate the skipped check. The only other file write is to the `tempfile.TemporaryDirectory()` opened by `_phase1_tdoc_ids()` when trying the TDoc list under a different name. It is removed when the block ends.

- CLI `python3 -m pipelines.meeting_pipeline RAN5#111 --dry-run`: after the V-1 skip and the V-4 pass above, it ran through Tasks 1–4 and returned exit 0 after logging `=== RAN5#111 전체 처리 완료 ===` in 10.1 seconds. Its 14 `[DRY RUN] 건너뜀` lines match the `run_all(skip_validate=True)` result below. The loader arguments in Subprocess calls by task are `--resume --meetings RAN5#111 --collection ran5_tdoc_chunks --wg RAN5`. There were no WARN or ERROR messages. The state and execution history SHA-256 values stayed unchanged as shown below. Scenarios A and B share the same `validate()` path. The verification ran in dry-run mode only.
- The task flow was separately checked using `MeetingPipeline(config, state, "RAN5#111", dry_run=True).run_all(skip_validate=True, scenario="A")`. It returned `True` in 9.1 seconds and logged 14 skipped calls (Task 1: two, Task 2: four, Task 3: two, Task 4: six). Task 1 logged `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` and `변환 건너뜀: 미변환 문서 0건`, meaning the upstream report check and conversion were both skipped because the report and converted documents were available. Input staging logged `TDoc_List 이미 존재: TDoc_List_TSGR5__111_Dalian.xlsx` and `Final Report 이미 존재: Final_Report_RAN5-111.docx`. With no `phase-2/ontology/` directory, Task 3 listed only `01_parse_all.py` and `01_load_decisions.py`. The arguments listed earlier on this page are from this run.
- Identical before and after: `config/incremental_state.json` SHA-256 prefix `3bdcbab12ab196af` (15,321 bytes, 25 `meeting_details`, zero `processed_meetings`); `update_history.json` SHA-256 prefix `dfea2e036cc5c274`; the four log-directory files listed above; and 38 `TDoc_List/` files and 37 `Final_Report/` files under `ontology/input/tsg/RAN/formal/meetings/RAN5/`.
- Scenario C was not run. The code shows that `--auto` queries 3GPP FTP using `requests` through `ChangeDetector.scan_new_meetings(check_reports=True)`, even with `--dry-run`. It invokes `run_all(scenario="C")` for each detected meeting in chronological order and stops at the first failure.

### Execution history (E2E)

These figures are aggregated from `logs/tsg/RAN/formal/RAN5/phase-10/update_history.json`. The file is ignored by Git and exists only on the local disk.

- 98 records covering 25 meetings.
- status: 97 success, one failed.
- scenario: 98 B.
- tasks_run: 26 × [1], 25 × [2], 45 × [3], two × [4].
- cq_result: `N/A` in all 98 records.
- No record shows Tasks 1–4 running together or a scenario A run.
- The only failure was Task 2 for `RAN5#98` (83 seconds). The record does not include the reason.
- Both Task 4 records were successful scenario B runs:

| Meeting | Duration | `upserted_points` | `skipped_points` | `empty_dropped` | `embed_failed` | `collection_total` |
|------|------|------|------|------|------|------|
| RAN5#111 | 668 s | 5,142 | 0 | 0 | 0 | 118,019 |
| RAN5#98 | 78 s | 438 | 3,922 | 3 | 0 | 118,457 |

> These Task 4 measurements are from the earlier two-stage path, `03_parse_full_scope.py` followed by `02_load_qdrant.py`. The current Task 4 runs Phase 6 steps `03` through `07` before `02_load_qdrant.py`. The earlier figures do not measure that current sequence.

> No run directories containing `pipeline.log` or `validation_report.json` remained. There are no artifacts that confirm detailed task durations or Task 2 and 3 node and relationship counts. The only remaining CQ record is `validation_RAN5_110.json` for `RAN5#110`. It shows `13/13 PASS` with no `metrics`, matching `--validate-only` output.

## Quality improvements

| ID | Issue | Change |
|----|------|------|
| W-1 | `_find_final_report()` glob missed files with the uppercase `.DOCX` extension | Moved the decision to `find_report()` in `core/minutes_recognizer.py`, comparing `suffix.lower()`. |
| W-5 | Parsing for `##METRICS##` searched only the last ten stdout lines | Search all of stdout. |
| Incremental Task 3 | Selecting one meeting reparsed all of `parsed_reports` | Added `01_parse_all.py --meetings`. In JSON-LD, `generate_jsonld()` rebuilds from all `RAN5_*.json` files under `parsed_reports/`. |

## Execution-control changes and differences from the Spec

Omit `--auto` when choosing a meeting explicitly. The runner rejects `--auto` combined with a meeting ID, `--task`, or `--validate-only`. Automatic runs propagate exit code 1 on failure and 3 when waiting. Dry runs do not create a log directory or save validation output. The runner preserves both stdout and stderr for failed or waiting subprocesses. The list cache tracks file fingerprints, and the pipeline creates parent directories before copying inputs. Candidates in Report and Reports are now collected under the same existing ranking rule.

Spec §3.5 requires limiting cleanup to the selected meeting or disabling cleanup. The current invocation instead depends on complete JSON-LD output and graph-wide cleanup. Safeguards against incomplete aggregate parse results and before/after comparisons of other meetings were left as open decisions. Automatic stops on Task 3 failure and the Task 4 prerequisites of Tasks 1 and 2 were kept, as the Spec expressly requires them. The runner records full completion after the post-validation CQs pass, results are saved, and the validator closes. CQ failures and errors are reported as `partial` with exit code 1.
