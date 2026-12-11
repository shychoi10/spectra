# Task 4 — Meeting pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/step4_meeting-pipeline.md)

The RAN2 pipeline runs the tasks in Spec §§3.0–3.4 in order. It supports scenario A (full run), B (single task), and C (automatic detection).

## Design (Spec §§3.0–3.4)

### Run tasks as subprocesses

Call the existing RAN2 Phase 1, 2, and 6 scripts as subprocesses. Phase 1 and 2 use MERGE to make repeated loads idempotent (Spec §3.5).

| Task | Role | Invocation | Incremental scope |
|------|------|------------|-------------------|
| Task 1 | Collect and parse data | Subprocess (`scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/`) | New meeting only |
| Task 2 | Load the TDoc knowledge graph | Subprocess (full RAN2 Phase 1 rerun) | Idempotent MERGE |
| Task 3 | Load the Resolution knowledge graph | Subprocess (incremental RAN2 Phase 2 parse and full load) | Incremental parse and idempotent MERGE load |
| Task 4 | Load TDoc vectors | Subprocess (RAN2 Phase 6 `tdoc-parser` and `qdrant`) | Incremental with `--meetings` |

### Place files in the Phase 1 and 2 input directories

| Source (Task 1 output) | Destination (Phase 1 or 2 input) |
|------------------------|---------------------------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/.../Report/...` | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/TDoc_List_TSGR2_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/.../Report/...` | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/Final_Report_RAN2-{N}.docx` |

> When a final report is already at the destination, `_reports_below_best` decides whether to overwrite it. It replaces a lower-ranked edition, one with the same rank but different bytes, or a report for another meeting. It keeps a higher-ranked edition. The selector also compares the approval TDoc number, clean or tracked-change edition, and save time within the same rank. Comparing the rank alone could leave a file chosen by outdated rules. Applying these rules replaced four RAN2 meeting reports (RAN2#93, #93bis, #95bis, and #96). The text was unchanged in all four, so Phase 2 did not need to parse them again.

> For two equally ranked candidates, `newer` in `find_report()` first compares the year and serial number when both contain a TDoc number. Next it compares numbers from filename versions or dates only if the names have the same stem, then compares save timestamps from document properties. Comparing numbers across different stems can compare a date against a TDoc number. Even with the same stem, a raw numeric comparison of `R5-1744528_x` and `R5-260001_x` would sort the 2017 number as newer. Folder names (`History`, `Archive`, or the server's spelling `Histroy`), rather than folder depth, identify archived reports.

### Subprocess calls by task

The calls below come from the historical RAN2#134 dry-run log. See “Dry-run checks” below. `--skip-report-check` appears only when the meeting files and report have already been obtained. The pipeline calls `03_transform_meeting.py` only when documents still need conversion to DOCX. For RAN2#134 this call was not logged because all documents were already converted. The arguments shown follow the same pattern as `02_extract_meeting.py`.

```
Task 1:
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py TSGR2_134 --wg RAN2 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/02_extract_meeting.py TSGR2_134 --wg RAN2
  scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py TSGR2_134 --wg RAN2 (only if documents need conversion)
  + Copy TDoc_List and Final Report to ontology/input/tsg/RAN/formal/meetings/RAN2/

Task 2:
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/01_company_normalization.py (refresh alias map)
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/02_reference_classes.py (full rerun)
  scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/03_tdoc_instances.py    (full rerun)
  scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/01_load_kg.py            (MERGE, port 7688)

Task 3:
  scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py --meetings RAN2#134  (parse and generate JSON-LD)
  scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py      (MERGE and cleanup of stale records)

Task 4:
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR2_134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN2#134 --resume
  scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN2#134
  scripts/tsg/RAN/formal/RAN2/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN2#134 --collection ran2_tdoc_chunks
```

Today's Task 2 also runs `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN2 --phase 1` after `03_tdoc_instances.py`. It requires a pass before loading Neo4j. Failure blocks loading and leaves the task incomplete. It does not renew the expected-count record automatically. The historical dry-run call counts and duration above predate this check.

**Two structural differences from RAN1**

First, RAN2 Task 3 loads Resolution, Figure, and Table together in `01_load_decisions.py`. See the [Phase 2 overview](../phase-2/README.md) for role classes and chart scope. RAN2 does not have separate equivalents of RAN1's `02_load_roles.py` or `03_load_embedded.py`.

Second, **the parser generates JSON-LD**. Unlike RAN1, which separates parsing (`01_parse_all.py`) from JSON-LD generation (`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`), RAN2 calls `generate_jsonld()` immediately after parsing in `01_parse_all.py`. It emits five sets of instances (`resolutions_agreements`, `resolutions_conclusions`, `resolutions_working_assumptions`, `figures`, and `tables`). There is no `phase-2/ontology/` directory in RAN2. `meeting_pipeline.py` skips the separate step when `phase2_ontology.exists()` is false.

### Match exact meeting folder names for Task 4

`03_parse_full_scope.py` filters by remote archive folder name (`TSGR2_134`). `02_load_qdrant.py` filters by the **parsed output directory name**. That name preserves the spelling from the TDoc list (such as `RAN2#109bis-e`) instead of the canonical ID. Using only the canonical ID can therefore stop the scoped load for bis or electronic meetings. Instead of inventing a directory name, `meeting_pipeline.py` uses `parsed_meeting_dir_names()` in `phase-10/core/config_loader.py` to find existing names in the output tree. It passes every name when one meeting spans several folders. If no name matches, it receives an empty list and marks Task 4 `[FAIL]`, rather than treating a zero-point load as a success.

> Task 4 runs the five Phase 6 Step 1 scripts in order, from `03_parse_full_scope.py` through `04_enhance_figures.py`, `05_enhance_equations.py`, `06_update_chunks.py`, and `07_rechunk_all.py`, then loads with `02_load_qdrant.py`. The `--meeting` filter in 04–07 matches one exact output directory name, so each script runs for every name found by `parsed_meeting_dir_names()`. Scripts 04–06 use `--resume`. Script 07 skips previously rechunked documents by default. RAN2 scripts 04–07 select the working group from a module constant, so the pipeline passes no `--wg` argument. Script 03 records `media/…` paths in the figure index without copying images, and leaves `latex` blank in `equations.json`. Script 04 extracts the figures, 05 fills LaTeX where supported, and 06 adds counts to `figure_summary` and `equation_summary` in `chunks.json`. These three outputs are outside the Qdrant payload, but must finish before 07, which in turn precedes loading. Script 07 tries to merge chunks shorter than 100 tokens and to split chunks longer than 2,000 tokens, then renumbers `chunkIndex`. Chunks shorter than 100 tokens can remain if a merge would exceed the upper bound. Because the point ID is `md5("{tdocNumber}_{chunkIndex}")` and the loader skips existing IDs with `--resume`, rechunking after loading would make stored points differ from `chunks.json`. Script 03 stops Task 4 with exit 1 if fewer than 95% of documents succeeded. Any document error in 04–07 also stops Task 4 with exit 1. Script 03 can exit 0 with errors within the permitted threshold. Look in each report's `errors` under `logs/tsg/RAN/formal/RAN2/phase-6/`.

### Keep other meetings when Task 3 reparses one meeting

RAN2 uses `generate_jsonld()` after parsing in `01_parse_all.py`, rather than a separate `01_generate_jsonld.py` like RAN1. `01_parse_all.py --meetings RAN2#134` parses only the selected meeting and retains other `parsed_reports/*.json` files. `generate_jsonld()` accepts no arguments and reads all `RAN2_*.json` from `parsed_reports/` to rewrite the full JSON-LD. `cleanup_stale_nodes` in `01_load_decisions.py` uses `DETACH DELETE` to remove nodes absent from JSON-LD across the whole database (`MATCH (n:{label})`) without filtering by meeting. Other meetings' nodes remain because their inputs are included in JSON-LD.

> Replacing JSON-LD with only the selected meeting would let stale cleanup remove Resolution and Table nodes from other meetings. The review verified this by reading the code, rather than measuring Neo4j node counts in a live incremental run.

## Spec mapping

| Spec item | Implementation |
|-----------|----------------|
| §3.0 Task dependencies | The implementation runs 1–2–3–4 in order. Task 4 requires Tasks 1 and 2 in the implementation but only Task 1 in the Spec. In an actual single-task run, V-3 requires both 1 and 2 |
| §3.1 Task 1 | Three scripts under `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/` plus input file preparation |
| §3.2 Task 2 | Full RAN2 Phase 1 rerun (idempotent MERGE) |
| §3.3 Task 3 | Incremental RAN2 Phase 2 parse with full Resolution, Figure, and Table load |
| §3.4 Task 4 | Incremental RAN2 Phase 6 parsing and Qdrant load (`ran2_tdoc_chunks`) |
| §3.5 Idempotent load | MERGE on tdocNumber for the knowledge graph and upsert for Qdrant |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (scenario B) |

### §4.2 Metrics and results

`_run_script()` finds a JSON line starting with `##METRICS##` in subprocess stdout and records it under `task_results` in `incremental_state.json`.

**RAN2 emits the marker from `03_transform_meeting.py` (Task 1) and `02_load_qdrant.py` (Task 4).** The Phase 1 `01_load_kg.py` and Phase 2 `01_load_decisions.py` do not emit `##METRICS##`. Tasks 2 and 3 therefore return an empty dictionary, and `StateManager.complete_task()` omits the corresponding entry under `task_results`. None of the 26 RAN2 entries in `update_history.json` records `task_2` or `task_3` metrics. The last column lists which scripts emit the marker.

| Task | Script | Metrics | Marker |
|------|--------|---------|--------|
| Task 1 | `03_transform_meeting.py` | `transformed_files` | Emitted |
| Task 2 | RAN2 Phase 1 `01_load_kg.py` | Intended metrics `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes` | No marker or record |
| Task 3 | RAN2 Phase 2 `01_load_decisions.py` | Intended metrics `agreements`, `conclusions`, `working_assumptions`, `tables`, and stale cleanup count | No marker or record |
| Task 4 | RAN2 Phase 6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` | Emitted |

**Saved metrics** — `meeting_details.{meetingId}.task_results.task_{N}` in `incremental_state.json`.

### §4.2 Run logs and history

| Output | Path | Content |
|--------|------|---------|
| pipeline.log | `logs/tsg/RAN/formal/RAN2/phase-10/{date}_{meetingID}/pipeline.log` | DEBUG run log including subprocess stdout and stderr. Written in a new run directory for each scenario A, B, or C execution outside dry-run mode |
| validation_report.json | `logs/tsg/RAN/formal/RAN2/phase-10/{date}_{meetingID}/validation_report.json` | CQ results and metrics snapshot. Scenario A writes it in its run directory after Tasks 1–4 succeed |
| validation_{meetingID}.json | `logs/tsg/RAN/formal/RAN2/phase-10/validation_{meetingID}.json` | CQ results for `--validate-only`, with empty metrics |
| update_history.json | `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json` | Append-only history for non-dry-run executions, with 10 fields per working group-scoped record |

> Run records under `logs/` are generated per machine and stay out of the Git distribution. At the previous inspection, `logs/tsg/RAN/formal/RAN2/phase-10/` contained only `update_history.json`. No run directories remained with `pipeline.log` or `validation_report.json`.

## Output

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/pipelines/meeting_pipeline.py` | The working group-aware `MeetingPipeline` class orchestrates Tasks 1–4 |

## Commands

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10

# Scenario A: Process one meeting, Tasks 1 through 4
python3 -m pipelines.meeting_pipeline RAN2#134

# Scenario B: Rerun a single task
python3 -m pipelines.meeting_pipeline RAN2#134 --task 3

# Scenario C: Detect new meetings by querying the 3GPP archive
python3 -m pipelines.meeting_pipeline --auto

# Preview the flow without subprocesses or changes to data
python3 -m pipelines.meeting_pipeline RAN2#134 --dry-run
```

> Relative `--config` paths resolve to directories below `phase-10/`. Since there is no `phase-10/RAN2/` directory, `--config RAN2` stops with a missing configuration directory error. Omitting it uses `phase-10/config/`. A `--dry-run` that includes Task 4 sends one read-only `GET /collections/ran2_tdoc_chunks` to Qdrant for V-4. If Qdrant is down, V-4 returns exit code 1 even in dry-run mode. See “Dry-run checks” below.

## Earlier validation

The dry-run timings, invocation logs, and figures by meeting below are from the earlier record. The review did not rerun the live pipeline after the general fixes.

The previous inspection used the then-current code under `scripts/tsg/RAN/formal/RAN2/phase-10`. Neo4j was not running, and it did not run `--auto` to query the 3GPP archive. It sent only the V-4 GET request to Qdrant on port 6333.

### Unit checks

V-2 uses `PipelineConfig.validate_meeting_id()`. The range in `config/pipeline_config.json` runs from 93 through 135.

| Input | Result |
|-------|--------|
| `RAN2#134` | Accepted |
| `RAN2#135` (upper bound) | Accepted |
| `RAN2#136` | Rejected as past the configured range. The message identifies RAN2#135 as the maximum and calls for updating the range |
| `RAN2#92` | Rejected as before the lower bound RAN2#93 |
| `RAN2-135` | Rejected for invalid format, with RAN2#123 and RAN2#122b as examples |

V-3 in `validate_task()` requires Task 1 for Task 2, and Tasks 1 and 2 for Tasks 3 and 4.

- `RAN2#134` (state `tasks_completed` = [1, 2, 3, 4]) passed for all tasks.
- `RAN2#96` (state `tasks_completed` = [1]) passed for Task 2. V-3 rejected Tasks 3 and 4 because Task 2 was incomplete.

V-4 calls `check_embedding_space()` in `validation/pre_check.py`. `validate()` calls it only if the run's task list contains 4. `run_all` passes the actual task list, and `--task N` passes `(N,)`. For the configured `qdrant.collections.tdoc_chunks` (`ran2_tdoc_chunks`), it compares the encoder dimensions declared by `embedding_registry.encoder_for()` with `result.config.params.vectors.size` from Qdrant `GET /collections/ran2_tdoc_chunks`. The prior run passed with actual dimension 1024 matching the declared bge-m3 dimension 1024. Missing declarations, dimension mismatches, failure to reach Qdrant, HTTP errors, and collections without a single vector fail. A missing collection (404) is logged as having nothing to compare and passes. `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` uses fake Qdrant to check these branches, which task lists trigger the check, and how legacy state keys are handled (120/120 tests at the time).

`parsed_meeting_dir_names()` returned `['RAN2#134']` for `RAN2#134` and `['RAN2#109bis-e']` for `RAN2#109bis`.

### Dry-run checks

Code inspection confirmed that `_run_script()` skips subprocesses and returns `{}` in dry-run mode. State writes, copies and deletions under `ontology/input/`, run directory creation, updates to `pipeline.log`, and appends to `update_history.json` occur only outside dry-run mode. V-1 skips connection attempts and logs that the check was skipped for preview. The only other write is a `tempfile.TemporaryDirectory()` created by `_phase1_tdoc_ids()` when testing the TDoc list under another name. It is removed at the end of the block.

- The historical command `python3 -m pipelines.meeting_pipeline RAN2#134 --dry-run` skipped V-1, passed V-4, previewed Tasks 1–4, and returned exit 0 with the overall RAN2#134 completion message after 13.4 seconds. It logged 14 skipped invocations, matching the `run_all(skip_validate=True)` case below. The loader received `--resume --meetings RAN2#134 --collection ran2_tdoc_chunks`, as shown in the subprocess list. There were no WARN or ERROR logs. The state and history SHA-256 values stayed unchanged. Scenarios A and B use the same `validate()`, but no non-dry-run execution was performed.
- The task flow was also checked with `MeetingPipeline(config, state, "RAN2#134", dry_run=True).run_all(skip_validate=True, scenario="A")`. The call returned `True` in 12.9 seconds with 14 skipped invocations (two for Task 1, four for Task 2, two for Task 3, and six for Task 4). Task 1 logged that it skipped publication checks because the meeting and its report were already present, and skipped conversion because there were zero unconverted files. The destination TDoc list and final report already existed. The report candidate `RAN2#AH-1801_Meeting_Report_Final.docx` was excluded because its meeting membership score was 0%. Task 3 only called `01_parse_all.py` and `01_load_decisions.py` because `phase-2/ontology/` did not exist. The subprocess listing above comes from this log.
- SHA-256 comparisons confirmed that the run left `config/incremental_state.json` (7,596 bytes, nine `meeting_details` entries, 56 `processed_meetings` entries) and `update_history.json` unchanged. The `logs/tsg/RAN/formal/RAN2/phase-10/` directory still contained only `update_history.json`. Under `ontology/input/tsg/RAN/formal/meetings/RAN2/`, the `TDoc_List/` and `Final_Report/` directories still held 64 and 61 files respectively.
- Scenario C was not run. The code shows that `--auto`, including with `--dry-run`, calls `ChangeDetector.scan_new_meetings(check_reports=True)` to read the 3GPP archive listing with requests. It calls `run_all(scenario="C")` for the meetings detected, oldest first, and stops at the first failure.

### End-to-end run history

The following counts came from `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json`. The file is ignored by Git and stays on disk.

- 26 records across nine meetings.
- status: 24 success and two partial.
- scenario: 24 B and two A.
- tasks_run: [1] 12, [2] 4, [3] 6, [4] 3, [1, 2, 3] 1.
- cq_result: all 26 `N/A`.
- No record ran Tasks 1–4 together. Both scenario A runs were for `RAN2#131bis`. One ran tasks [1] and recorded partial after 46 seconds. The other ran [1, 2, 3] and recorded partial after 132 seconds. Each recorded only `task_1.transformed_files` of 1,154 under `metrics`. State for `RAN2#131bis` was `failed`, with `tasks_completed` [1, 2, 3] and `failed_task` 4, because the old `scripts/phase-6/tdoc-parser-RAN2` path could not be found.
- The three Task 4 records were all successful scenario B runs.

| Meeting | Duration | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|---------|----------|--------------------|-------------------|------------------|--------------------|
| RAN2#133 | 625 seconds | 9,021 | 0 | 0 | 1,121,849 |
| RAN2#133bis | 557 seconds | 8,066 | 0 | 0 | 1,129,915 |
| RAN2#134 | 579 seconds | 8,419 | 0 | 0 | 1,138,334 |

> These Task 4 figures predate connecting enhancement steps 04 through 07. The distributed code now calls Phase 6 scripts 03–07 in order before loading with `02_load_qdrant.py`. The records above do not measure the current sequence.

> No run directories remain with `pipeline.log` or `validation_report.json`. The `RAN2#131bis` run log is also unavailable, so its task times, node counts, and cleanup counts cannot be checked against the original artifacts.

## Quality improvements

| ID | Issue | Follow-up |
|----|-------|-----------|
| W-1 | An earlier scenario B run reportedly failed while generating Phase 1 RAN2 reference class JSON-LD | The retry reportedly succeeded. The `pipeline.log` it cited was unavailable to recheck |
| W-2 | Task 3 reportedly warned that the `HAS_TABLE` relationship type did not exist | The cited `pipeline.log` was unavailable. The current `phase-2/neo4j/01_load_decisions.py` creates `HAS_TABLE` from Resolution to Table with `MERGE` and counts those relationships |
| W-3 | Task 4 had the old path `scripts/phase-6/tdoc-parser-RAN2` hardcoded | Task 4 in `meeting_pipeline.py` now constructs `scripts/tsg/RAN/formal/{wg}/phase-6/tdoc-parser`. The dry run above used the RAN2 path. Later Task 4 records appear in the run history table |

## Changes after code review

A failed state or history save retains the old file, and a change to the list contents at the same path refreshes its cache. A failed subprocess records both stdout and stderr. Output reporting unpublished upstream material is also retained. In automatic mode a failure exits 1 and a pending condition exits 3. Preview creates neither the log parent directory nor the validation-only report. The pipeline creates destination parents before copying inputs and searches `Report/` and `Reports/` with the same ranking for list candidates. The review passed 39 regression checks, two list discovery checks, and 120/120 shared embedding space checks.

Task dependencies are unchanged. The pipeline records overall completion after passing CQs, saving results, and closing the validator. CQ failures or errors record `partial` and return exit code 1. The 56 completion entries, nine detailed states, and 26 execution history records remained unchanged. The review wrote no live data or database records.
