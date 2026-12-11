# Task 4 — Meeting pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/step4_meeting-pipeline.md)

The pipeline runs the four tasks in Spec §§3.0–3.4 in order. It supports scenario A (full run), B (single task), and C (automatic detection).

## Design (Spec §§3.0–3.4)

### Run tasks as subprocesses

The pipeline calls the existing Phase 1, 2, and 6 scripts as subprocesses. Phase 1 and 2 loaders use identifier-based MERGE (Spec §3.5). Check idempotence by comparing graph nodes, relationships, and properties before and after rerunning the same inputs. Phase 2 parsing and Phase 6 processing limit the scope with `--meetings`.

| Task | Role | Invocation | Incremental scope |
|------|------|------------|-------------------|
| Task 1 | Collect and parse data | Subprocess (collection scripts) | Selected meeting |
| Task 2 | Load the TDoc knowledge graph | Subprocess (full Phase 1 rerun) | MERGE all inputs and compare before and after |
| Task 3 | Load the Resolution knowledge graph | Subprocess (incremental Phase 2 parse and full load) | Parse the selected meeting, MERGE all outputs and remove stale records |
| Task 4 | Load TDoc vectors | Subprocess (Phase 6 `--meetings`) | Selected meeting. Skip existing points on load |

### Place files in the Phase 1 and 2 input directories

| Source (Task 1 output) | Destination (Phase 1 or 2 input) |
|------------------------|---------------------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/TDoc_List_TSGR1_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/Final_Report_RAN1-{N}.docx` |

### When the pipeline replaces an existing final report

`_reports_below_best` compares the current file with the candidate from `find_report()` using these rules.

| State of the existing file | Action |
|----------------------------|--------|
| Lower edition rank than the candidate | Replace with the candidate |
| Same rank but different bytes | Replace with the selected candidate |
| Report for a different meeting | Replace with the candidate |
| Higher edition rank than the candidate | Retain the existing file |

Within the same rank the selector also compares the approval TDoc number, clean or tracked-change edition, and save timestamp. Ranking alone can leave an outdated file in place after selection rules change.

A previous application of these rules replaced five RAN1 meeting reports (RAN1#108-e, #122b, #84b, #88, and #94b). All five changed in body text and needed to be parsed again in Phase 2.

> For two equally ranked candidates, `newer` in `find_report()` first compares the year and serial number when both contain a TDoc number. Next it compares numbers from filename versions or dates only if the names have the same stem, then saves timestamps from document properties. Comparing numbers across different stems can compare a date against a TDoc number. Even with the same stem, a raw numeric comparison of `R5-1744528_x` and `R5-260001_x` would sort the 2017 number as newer. Folder names (`History`, `Archive`, or the server's spelling `Histroy`), rather than folder depth, identify archived reports.

### Subprocess calls by task

The calls below come from the historical RAN1#124b dry-run log. See “Dry-run checks” below. `--skip-report-check` appears only when the meeting files and report have already been obtained. The pipeline calls `03_transform_meeting.py` only if some documents still need conversion to DOCX.

```
Task 1:
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/01_download_meeting.py TSGR1_124b --wg RAN1 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/02_extract_meeting.py TSGR1_124b --wg RAN1
  scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/03_transform_meeting.py TSGR1_124b --wg RAN1 (only if documents need conversion)
  + Copy TDoc_List and Final Report to ontology/input/

Task 2:
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/01_company_normalization.py (refresh alias map)
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/02_reference_classes.py (full rerun)
  scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py (full rerun)
  scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py (MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/01_parse_all.py --meetings RAN1#124b (incremental parse)
  scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py (glob all)
  scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py (MERGE and cleanup of stale records)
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

Today's Task 2 also runs `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN1 --phase 1` after `03_tdoc_instances.py`. It requires a pass before loading Neo4j. Failure blocks loading and leaves the task incomplete. It does not renew the expected-count record automatically. The historical dry-run call counts and duration above predate this check.

### Keep other meetings when Task 3 reparses one meeting

`01_parse_all.py --meetings RAN1#124b` parses only the requested meeting and preserves existing `parsed_reports/*.json` files. Then `01_generate_jsonld.py` rebuilds JSON-LD from all `parsed_reports/*.json`. Make sure all other meetings you want to keep still have their parsed outputs in that input before loading. Stale cleanup removes resolutions missing from the generated JSON-LD, so check the input snapshot scope first.

### Match exact meeting folder names for Task 4

`03_parse_full_scope.py` filters by remote archive folder name (`TSGR1_124b`). `02_load_qdrant.py` filters by the **parsed output directory name**. That name preserves the spelling from the TDoc list, including meeting format markers such as `RAN1#100-e`, rather than the normalized meeting ID. Qdrant stores it unchanged as `payload.meetingId`. Filtering by just the canonical ID can therefore miss all entries for bis and electronic meetings. Instead of inventing a directory name, `meeting_pipeline.py` uses `parsed_meeting_dir_names()` in `phase-10/core/config_loader.py` to find existing names in the output tree. It passes both names if one meeting spans two folders. If no name matches, it receives an empty list and marks Task 4 `[FAIL]`, rather than treating a zero-point load as a success.

> Task 4 runs the five Phase 6 Step 1 scripts in order, from `03_parse_full_scope.py` through `04_enhance_figures.py`, `05_enhance_equations.py`, `06_update_chunks.py`, and `07_rechunk_all.py`, then loads with `02_load_qdrant.py`. The `--meeting` filter in 04–07 matches one exact output directory name, so each script runs for every name found by `parsed_meeting_dir_names()`. Scripts 04–06 use `--resume`. Script 07 skips previously rechunked documents by default. Script 03 records `media/…` paths in the figure index without copying images, and leaves `latex` blank in `equations.json`. Script 04 extracts the figures, script 05 fills LaTeX where supported, and script 06 adds counts to `figure_summary` and `equation_summary` in `chunks.json`. These three outputs are outside the Qdrant payload, but must finish before 07, which in turn precedes loading. Script 07 uses 100 tokens as the threshold for merging short chunks and 2,000 as the target upper bound. A short chunk can remain if merging it would exceed that bound. Script 07 renumbers `chunkIndex`. Since the point ID is `md5("{tdocNumber}_{chunkIndex}")` and the loader skips existing IDs with `--resume`, rechunking after loading would make the stored points differ from `chunks.json`. Script 03 stops Task 4 with exit 1 if fewer than 95% of documents succeeded. Any document error in 04–07 also stops Task 4 with exit 1. Script 03 can exit 0 with errors within the permitted threshold. Look in each report's `errors` under `logs/tsg/RAN/formal/RAN1/phase-6/`.

## Spec mapping

| Spec item | Implementation |
|-----------|----------------|
| §3.0 Task dependencies | A full run follows 1–2–3–4 and stops at failure. Running Task 4 alone requires Task 1 and Task 2 |
| §3.1 Task 1 | Three collection scripts plus input file preparation |
| §3.2 Task 2 | Full Phase 1 rerun (identifier-based MERGE) |
| §3.3 Task 3 | Incremental Phase 2 parsing and full load using all outputs to retain |
| §3.4 Task 4 | Incremental Phase 6 using `--meetings` and `--resume` |
| §3.5 Idempotent load | Identifier-based MERGE for the knowledge graph. `--resume` skips existing vector points. Compare results before and after the same inputs |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (scenario B) |

### §4.2 Metrics and results

Phase 1, 2, and 6 scripts print a JSON line marked `##METRICS##`. `_run_script()` parses it and records it under `task_results` in `incremental_state.json`. Node counts before and after the run measure newly added nodes. `updated_nodes` and `updated_resolutions` are counts of preexisting nodes, calculated by subtracting those additions from the totals after loading. To count actual property changes, compare the contents before and after the run.

| Task | Script | Metrics |
|------|--------|---------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success`, `transform_named_only`, `transform_fail`, `transform_timeout`, `already_final`, `target_occupied`, `drm_wrapped`, `irm_encrypted`, `total_transformed` (when conversion runs). The pipeline always adds `transformed_files`, the number of files under `derived/` |
| Task 2 | Phase 1 `01_load_kg.py` | `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`, `new_companies` |
| Task 3 | Phase 2 `01_load_decisions.py` | `agreements`, `conclusions`, `working_assumptions`, `new_resolutions`, `updated_resolutions` |
| Task 3 | Phase 2 `02_load_roles.py` | `summaries`, `session_notes`, `new_summaries`, `new_session_notes` |
| Task 3 | Phase 2 `03_load_embedded.py` | `figures`, `tables`, `charts`, `new_figures`, `new_tables`, `new_charts` |
| Task 4 | Phase 6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` |

**Saved metrics** — `meeting_details.{meetingId}.task_results.task_{N}` in `incremental_state.json`.

### §4.2 Run logs and history

| Output | Path | Content |
|--------|------|---------|
| pipeline.log | `logs/tsg/RAN/formal/RAN1/phase-10/{date}_{meetingID}/pipeline.log` | DEBUG run log including subprocess stdout and stderr. Written in the new run directory for each scenario A, B, or C execution outside dry-run mode |
| validation_report.json | `logs/tsg/RAN/formal/RAN1/phase-10/{date}_{meetingID}/validation_report.json` | CQ results and metrics snapshot. Scenario A writes it in its run directory after Tasks 1–4 succeed |
| validation_{meetingID}.json | `logs/tsg/RAN/formal/RAN1/phase-10/validation_{meetingID}.json` | CQ results for `--validate-only`, with empty metrics |
| update_history.json | `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json` | Append-only history for non-dry-run executions, with 10 fields per working group-scoped record |

> Run records under `logs/` are generated per machine and stay out of the Git distribution. At the previous inspection, `logs/tsg/RAN/formal/RAN1/phase-10/` contained only `update_history.json`. No run directories remained with `pipeline.log` or `validation_report.json`.

## Output

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py` | The MeetingPipeline class orchestrates Tasks 1–4 |

## Commands

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# Scenario A: Process one meeting, Tasks 1 through 4
python3 -m pipelines.meeting_pipeline RAN1#124b

# Scenario B: Rerun a single task
python3 -m pipelines.meeting_pipeline RAN1#124b --task 3

# Scenario C: Detect new meetings by querying the 3GPP archive
python3 -m pipelines.meeting_pipeline --auto

# Preview the flow without subprocesses or changes to data
python3 -m pipelines.meeting_pipeline RAN1#124b --dry-run
```

> A `--dry-run` that includes Task 4 sends one read-only `GET /collections/ran1_tdoc_chunks` to Qdrant for V-4. If Qdrant is down, V-4 returns exit code 1 even in dry-run mode. See “Dry-run checks” below.

## Earlier local checks

These figures come from tests of an earlier worktree. After the error handling changes, the review did not rerun the live pipeline. The earlier checks ran without Neo4j or automatic archive detection, so treat them as historical rather than a fresh end-to-end run or a check of current services.

### Unit checks

V-2 uses `PipelineConfig.validate_meeting_id()`. The range in `config/pipeline_config.json` runs from 84 through 126.

| Input | Result |
|-------|--------|
| `RAN1#124b` | Accepted |
| `RAN1#126` (upper bound) | Accepted |
| `RAN1#127` | Rejected as past the end of the configured range. The message identifies RAN1#126 as the maximum and calls for updating the range |
| `RAN1#83` | Rejected as before the lower bound RAN1#84 |
| `RAN1-126` | Rejected for invalid format, with RAN1#123 and RAN1#122b as examples |

V-3 in `validate_task()` requires Task 1 for Task 2, and Tasks 1 and 2 for Tasks 3 and 4.

- `RAN1#124b` (state `tasks_completed` = [1, 2, 3, 4]) passed for all tasks.
- `RAN1#100` (state `tasks_completed` = [1]) passed for Task 2. V-3 rejected Tasks 3 and 4 because Task 2 was incomplete.

V-4 calls `check_embedding_space()` in `validation/pre_check.py`. `validate()` calls it only if the run's task list contains 4. `run_all` passes the actual task list, and `--task N` passes `(N,)`. For the configured `qdrant.collections.tdoc_chunks` (`ran1_tdoc_chunks`), it compares the encoder dimensions declared by `embedding_registry.encoder_for()` with `result.config.params.vectors.size` from Qdrant `GET /collections/ran1_tdoc_chunks`. The prior run passed with actual dimension 1024 matching the declared bge-m3 dimension 1024. Missing declarations, dimension mismatches, failure to reach Qdrant, HTTP errors, and collections without a single vector fail. A missing collection (404) is logged as having nothing to compare and passes. `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` uses fake Qdrant to check these branches, which task lists trigger the check, and how legacy state keys are handled (120/120 tests at the time).

`parsed_meeting_dir_names()` returned `['RAN1#124b']` for `RAN1#124b` and `['RAN1#100', 'RAN1#100-e']` for `RAN1#100`, the case with two folders.

### Dry-run checks

Code inspection confirmed that `_run_script()` skips subprocesses and returns `{}` in dry-run mode. State writes, copies and deletions under `ontology/input/`, run directory creation, updates to `pipeline.log`, and appends to `update_history.json` occur only outside dry-run mode. V-1 skips connection attempts and logs that the check was skipped for preview. The only other write is a `tempfile.TemporaryDirectory()` created by `_phase1_tdoc_ids()` when testing the TDoc list under another name. It is removed at the end of the block.

- The historical command `python3 -m pipelines.meeting_pipeline RAN1#124b --dry-run` skipped V-1, passed V-4, previewed Tasks 1–4, and returned exit 0 with the overall RAN1#124b completion message after 14.5 seconds. It logged 18 skipped invocations, as in the `run_all(skip_validate=True)` case below. The loader received `--resume --meetings RAN1#124b --collection ran1_tdoc_chunks --wg RAN1`, as shown in the subprocess listing. There were no WARN or ERROR logs. The state and history SHA-256 values stayed unchanged as recorded below. Scenarios A and B use the same `validate()` path. No non-dry-run execution was performed.
- The task flow was also checked with `MeetingPipeline(config, state, "RAN1#124b", dry_run=True).run_all(skip_validate=True, scenario="A")`. The call returned `True` in 13.2 seconds and recorded 18 skipped invocations (three for Task 1, four for Task 2, five for Task 3, and six for Task 4). Task 1 logged that publication checks were skipped because the meeting and its report were already present, and found two unconverted documents. The destination TDoc list and final report already existed. The report candidates `Final_Minutes_report_RAN1#AH_1901_v100.docx` and `Final_Minutes_report_RAN1#AH_1801_v100.docx` were excluded because their meeting membership score was 0%. The subprocess listing above comes from that log.
- SHA-256 comparisons confirmed that the run left `config/incremental_state.json` (17,145 bytes, 15 `meeting_details` entries, 60 `processed_meetings` entries) and `update_history.json` unchanged. The `logs/tsg/RAN/formal/RAN1/phase-10/` directory still contained only `update_history.json`, and `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/` still contained the same 62 files.
- Scenario C was not run. The code shows that `--auto`, including with `--dry-run`, calls `ChangeDetector.scan_new_meetings(check_reports=True)` to read the 3GPP archive listing with requests. It calls `run_all(scenario="C")` for the meetings detected, oldest first, and stops at the first failure.

### End-to-end run history

The following counts came from `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json`. The file is ignored by Git and stays on disk.

- 48 records across 14 meetings.
- status: 46 success, one failed, one not_ready.
- scenario: 45 B and three A.
- tasks_run: [1] 17, [2] 9, [3] 17, [4] 2, [1, 2, 3, 4] 1, [] 2.
- cq_result: one `13/13 PASS` (scenario A below) and 47 `N/A`.
- The three scenario A records were successful `RAN1#124b` [1, 2, 3, 4] in 1,277 seconds and two RAN1#125 records with `tasks_run` [] (failed after 4 seconds, not_ready after 8 seconds).

Only `20260903_RAN1_124b` ran Tasks 1–4 together. The recorded metrics below come from that meeting's state `task_results`.

| Task | Metrics |
|------|---------|
| Task 1 | `transformed_files` 1,831 |
| Task 2 | `total_nodes` 386,071 / `total_relationships` 1,929,793 / `new_nodes` 0 / `updated_nodes` 386,071 / `new_companies` [] |
| Task 3 | `agreements` 21,357 / `conclusions` 2,725 / `working_assumptions` 957 / `new_resolutions` 0 / `updated_resolutions` 25,039 / `summaries` 3,591 / `session_notes` 701 / `figures` 121 / `tables` 1,476 / `charts` 1 (all new_* counts zero) |
| Task 4 | `upserted_points` 0 / `skipped_points` 24,699 / `collection_total` 914,233 |

That meeting ran the individual tasks once each in earlier scenario B runs, taking 70 seconds for Task 1, 129 for Task 2, 1,240 for Task 3, and 1,570 for Task 4. Scenario B wrote 24,699 points in Task 4, so scenario A skipped them all. The other Task 4 record was `RAN1#124` (1,492 seconds, `upserted_points` 21,512, `empty_dropped` 2, `embed_failed` 0, and `collection_total` 935,623).

> These Task 4 figures come from the former implementation, which called `02_load_qdrant.py` immediately after `03_parse_full_scope.py`. Today's `meeting_pipeline.py` calls Phase 6 scripts 03, 04, 05, 06, and 07 in order before loading with `02_load_qdrant.py`. The figures above do not measure the current path through enhancement and rechunking.

> State recorded `RAN1#123` as `completed` for Tasks 1–4, but `update_history.json` contained no record for it. No run directories with `pipeline.log` or `validation_report.json` remained, so the scenario A success report could not be rechecked.

## Quality improvements

| ID | Issue | Fix |
|----|-------|-----|
| W-1 | `_find_final_report()` glob missed uppercase `.DOCX` | Moved selection to `find_report()` in `core/minutes_recognizer.py` and compared extensions with `suffix.lower()` |
| W-5 | `##METRICS##` parser scanned only the last ten lines of stdout | Search all of stdout for the marker |
| Incremental Task 3 | Selecting a single meeting still reparsed all `parsed_reports` | Added `--meetings` to `01_parse_all.py` |
