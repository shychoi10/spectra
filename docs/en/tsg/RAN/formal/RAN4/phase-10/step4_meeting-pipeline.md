# Task 4 — Meeting pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-10/step4_meeting-pipeline.md)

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
| `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/.../Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN4/TDoc_List/TDoc_List_TSGR4_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/.../Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/Final_Report_RAN4-{N}.docx` |

### Subprocess calls by task

The arguments below come from the RAN4#119 dry run described later on this page. The pipeline adds `--skip-report-check` only when it already has the meeting files and the final report. It calls `03_transform_meeting.py` only when documents still need conversion to DOCX. The run for RAN4#119 had no unconverted documents, so its log omits that call. The conversion arguments follow the same form as `02_extract_meeting.py`.

```
Task 1:
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py TSGR4_119 --wg RAN4 [--skip-report-check]
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/02_extract_meeting.py TSGR4_119 --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/03_transform_meeting.py TSGR4_119 --wg RAN4 (only when unconverted documents remain)
  + Copy files (TDoc_List, Final Report → ontology/input/tsg/RAN/formal/meetings/RAN4/)

Task 2:
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/01_company_normalization.py (refresh the alias map)
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py (rerun in full)
  scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/03_tdoc_instances.py (rerun in full)
  scripts/tsg/RAN/formal/RAN4/phase-1/neo4j/01_load_kg.py (MERGE)

Task 3:
  scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py --meetings RAN4#119 (incremental parsing and six JSON-LD outputs)
  scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py (MERGE + stale cleanup — Resolution/Table/Figure/Chart)

Task 4:
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR4_119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/04_enhance_figures.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/05_enhance_equations.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/06_update_chunks.py --meeting RAN4#119 --resume --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/07_rechunk_all.py --meeting RAN4#119 --wg RAN4
  scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py --resume --meetings RAN4#119 --collection ran4_tdoc_chunks --wg RAN4
```

The current Task 2 adds `python3 scripts/common/bootstrap/validate_formal_shacl.py --wg RAN4 --phase 1` after `03_tdoc_instances.py`. It loads Neo4j only after this check passes. A failed check prevents loading and recording task completion. The run does not automatically recreate the existing expected-count contract. The dry-run call counts and durations on this page predate this check.

### Structural differences from RAN1

**The parser generates JSON-LD directly.** RAN1 separates parsing (`01_parse_all.py`) from JSON-LD generation (`scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`). RAN4 emits six sets of instances (`resolutions_agreements`, `resolutions_conclusions`, `resolutions_working_assumptions`, `tables`, `figures`, and `charts`) in `01_parse_all.py` immediately after parsing. Since it has no `phase-2/ontology/` directory, the `phase2_ontology.exists()` check in `meeting_pipeline.py` skips the separate generation step.

**One script handles loading.** RAN4 does not have equivalents for RAN1’s `02_load_roles.py` and `03_load_embedded.py` scripts. `01_load_decisions.py` loads Resolution, Table, Figure, and Chart.

**The Phase 2 parser omits Summary and SessionNotes.** The current RAN4 parser does not detect structured Moderator patterns next to headings, so it does not write `summaries.jsonld`. The Moderator role and Topic Summary recorded in the Phase 1 TDoc list are a separate feature.

### Safe incremental parsing in Task 3

`01_parse_all.py --meetings RAN4#119` parses only the selected meeting and preserves existing `parsed_reports/*.json` files. There is no separate generation step like `01_generate_jsonld.py` in RAN1. In incremental mode, `generate_jsonld_incremental(results)` replaces `generate_jsonld()`. It reads the six existing JSON-LD outputs, removes entries whose `madeAt` or `containedIn` matches the selected meeting, and writes the results together with the newly parsed entries. `cleanup_stale_nodes` in `01_load_decisions.py` uses a database-wide match (`MATCH (n:{label})`) and removes nodes absent from the JSON-LD with `DETACH DELETE`. Other meetings are therefore protected only if their nodes are already represented in the JSON-LD. Cleanup affects Agreement, Conclusion, WorkingAssumption, Table, Figure, and Chart. A run without `--meetings` calls `generate_jsonld()`, which rebuilds all six outputs from every `RAN4_*.json` record under `parsed_reports/`.

> Overwriting JSON-LD with documents from the selected meeting alone would make cleanup delete nodes for other meetings. The incremental path depends on all meetings being represented across the six existing JSON-LD files. This behavior was checked in the code. The earlier review did not start Neo4j and measure post-update node counts.

### Task 4 — Select the exact meeting directory names

`03_parse_full_scope.py` uses the FTP folder name (`TSGR4_119`) for selection, while `02_load_qdrant.py` filters on **the names of parsed output directories**. These use the TDoc list form, including format suffixes such as `RAN4#100-e`, instead of only the canonical ID. Qdrant stores the directory name in `payload.meetingId`. A filter using just a canonical ID can therefore miss bis or e-meeting variants. `meeting_pipeline.py` uses `parsed_meeting_dir_names()` from `phase-10/core/config_loader.py` to find real directories in the parse tree instead of predicting their names. It forwards all matches if a meeting spans two directories. If there are no matches, it stops Task 4 with `[FAIL]` instead of reporting a successful empty load.

> Task 4 runs the five Phase 6 Step 1 scripts in order: `03_parse_full_scope.py`, `04_enhance_figures.py`, `05_enhance_equations.py`, `06_update_chunks.py`, and `07_rechunk_all.py`, followed by `02_load_qdrant.py`. Steps 04–07 compare `--meeting` to one exact parsed directory name, so the pipeline runs them for each directory from `parsed_meeting_dir_names()`. It adds `--resume` to 04–06 but not to 07, which already skips documents that were rechunked. Step 03 records only `media/…` paths in the figure index and leaves `latex` empty in `equations.json`. Steps 04 and 05 fill in the figure files and LaTeX respectively, and 06 writes the counts to `figure_summary` and `equation_summary` in `chunks.json`. Although these results do not enter the Qdrant payload, 04–06 must finish before 07, and 07 must finish before ingestion. Step 07 rebuilds chunks in the 100–2,000 token range and renumbers `chunkIndex`. Point IDs use `md5("{tdocNumber}_{chunkIndex}")`, and the loader’s `--resume` skips existing points. Running 07 after loading would put the stored points out of sync with `chunks.json`. Step 03 exits 1 and stops Task 4 if document success falls below 95%. Steps 04–07 stop Task 4 if any document fails. Errors below step 03’s threshold can occur with exit code 0, so check the `errors` entries in the reports under `logs/tsg/RAN/formal/RAN4/phase-6/`.

## Spec mapping

| Spec item | Implementation |
|----------|------|
| §3.0 Dependencies | Running Task 4 by itself requires Tasks 1 and 2 to be complete. A full automated run stops on a Task 3 failure, as designed. |
| §3.1 Task 1 | Three data-collection scripts and file preparation |
| §3.2 Task 2 | Full Phase 1 rerun (idempotent MERGE) |
| §3.3 Task 3 | Incremental Phase 2 parsing and a full load. Cleanup safety depends on preserving all existing inputs. |
| §3.4 Task 4 | Incremental Phase 6 by `--meetings` plus `--resume` |
| §3.5 Idempotent loads | KG uses MERGE, VDB uses upsert |
| §4.1 V-2 | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 | `StateManager.is_task_completed()` (scenario B) |

### §4.2 Collect metrics and logs

`_run_script()` in `meeting_pipeline.py` looks for a JSON line in a subprocess’s stdout beginning with `##METRICS##` and records it under `task_results` in `incremental_state.json`.

**Only `03_transform_meeting.py` (Task 1) and `02_load_qdrant.py` (Task 4) currently emit that marker in RAN4.** Phase 1’s `01_load_kg.py` and Phase 2’s `01_load_decisions.py` do not emit it. Task 2 and Task 3 results are therefore empty dicts, and `StateManager.complete_task()` omits a `task_results` entry for an empty result. None of the 136 RAN4 records in `update_history.json` contained `task_2` or `task_3` metrics. The marker column shows which metrics are emitted.

| Task | Script | Metrics | Marker |
|------|---------|--------|------|
| Task 1 | `03_transform_meeting.py` | `collected_files`, `transform_success`, `transform_named_only`, `transform_fail`, `transform_timeout`, `already_final`, `target_occupied`, `drm_wrapped`, `irm_encrypted`, `total_transformed` (only when conversion runs). The pipeline always adds `transformed_files`, the file count under `derived/` | Emits marker |
| Task 2 | Phase-1 `01_load_kg.py` | (specified in the design: `total_nodes`, `total_relationships`, `new_nodes`, `updated_nodes`, `new_companies`) | No marker or record |
| Task 3 | Phase-2 `01_load_decisions.py` | (specified in the design: `agreements`, `conclusions`, `working_assumptions`, `tables`, `figures`, `charts`, stale cleanup count) | No marker or record |
| Task 4 | Phase-6 `02_load_qdrant.py` | `upserted_points`, `skipped_points`, `empty_dropped`, `truncated_points`, `embed_failed`, `input_chunks`, `collection_total` | Emits marker |

**Storage location**: `incremental_state.json` at `meeting_details.{meetingId}.task_results.task_{N}`

### §4.2 Run logs and history

| Artifact | Path | Contents |
|--------|------|------|
| pipeline.log | `logs/tsg/RAN/formal/RAN4/phase-10/{date}_{meeting_id}/pipeline.log` | DEBUG execution log, including subprocess stdout and stderr. Each actual run in scenarios A, B, and C creates a run directory and writes this file. |
| validation_report.json | `logs/tsg/RAN/formal/RAN4/phase-10/{date}_{meeting_id}/validation_report.json` | CQ results and a metrics snapshot. In scenario A, post-validation writes this to the same directory after Tasks 1–4 succeed. |
| validation_{meeting_id}.json | `logs/tsg/RAN/formal/RAN4/phase-10/validation_{meeting_id}.json` | CQ results written by `--validate-only`, with empty metrics. |
| update_history.json | `logs/tsg/RAN/formal/RAN4/phase-10/update_history.json` | Accumulated history with WG-scoped records of ten fields each. Actual runs append to this file. |

> Logs under `logs/` are generated on each PC and excluded from Git. At the earlier review, the log directory contained only `update_history.json` and `aria2c_download_TSGR4_116.notfound.txt`. There were no run directories with `pipeline.log` and `validation_report.json` and no standalone `validation_{meeting_id}.json` files.

## Output files

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-10/pipelines/meeting_pipeline.py` | MeetingPipeline class that orchestrates Tasks 1–4 |

## Usage

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-10

# Scenario A: process one meeting end to end (Tasks 1–4)
python3 -m pipelines.meeting_pipeline RAN4#119

# Scenario B: rerun a single task
python3 -m pipelines.meeting_pipeline RAN4#119 --task 3

# Scenario C: automatic detection (queries 3GPP FTP)
python3 -m pipelines.meeting_pipeline --auto

# Validation mode: inspect the workflow without subprocesses or data writes
python3 -m pipelines.meeting_pipeline RAN4#119 --dry-run
```

> A Task 4 dry run sends a single read-only `GET /collections/ran4_tdoc_chunks` request to Qdrant in V-4. If Qdrant is off, the dry run stops in V-4 with exit code 1. See Dry-run verification below.

## Verification results

These results were recorded from the working tree at `scripts/tsg/RAN/formal/RAN4/phase-10` during earlier documentation work. The operational CLI dry run and its duration were not measured again during the subsequent direct review. Neo4j was not started, and `--auto`, which queries 3GPP FTP, was not run. Qdrant (6333) received only the V-4 GET.

### Unit checks

V-2 — `PipelineConfig.validate_meeting_id()`. The `meeting_range` in `config/pipeline_config.json` is 78–120.

| Input | Result |
|------|------|
| `RAN4#119` | Pass (FTP folder `TSGR4_119`) |
| `RAN4#120` (upper bound) | Pass |
| `RAN4#121` | Refused `범위 밖 (끝): RAN4#121. 최대: RAN4#120. 범위 갱신 필요` |
| `RAN4#77` | Refused `범위 밖 (시작): RAN4#77. 최소: RAN4#78` |
| `RAN4-120` | Refused `잘못된 형식: RAN4-120. 예: RAN4#123, RAN4#122b` |

V-3 — Prerequisites checked by `validate_task()` are Task 1 for Task 2, and Tasks 1 and 2 for Tasks 3 and 4.

- `RAN4#119` with `tasks_completed` = [1, 2, 3, 4]: all four tasks pass.
- `RAN4#99` with `tasks_completed` = [1]: Task 2 passes. Task 3 is refused with `V-3 실패: Task 2 미완료. Task 3 실행 불가.`; Task 4 with `V-3 실패: Task 2 미완료. Task 4 실행 불가.` Both messages indicate that Task 2 must finish first.

V-4 — `check_embedding_space()` in `validation/pre_check.py`. `validate()` calls it only when the task list includes Task 4 (`run_all` supplies the actual list and `--task N` supplies `(N,)`). It compares the dimension declared by `embedding_registry.encoder_for()` for `qdrant.collections.tdoc_chunks` (`ran4_tdoc_chunks`) with `result.config.params.vectors.size` from Qdrant’s `GET /collections/ran4_tdoc_chunks`. The earlier verification passed with `[V-4] ran4_tdoc_chunks: 실제 차원 1024 = 선언된 인코더 bge-m3 의 차원 1024`, meaning the actual and declared bge-m3 dimensions both matched 1024. An undeclared encoder dimension, a dimension mismatch, unreachable Qdrant, an HTTP error, or a collection without a single vector configuration fails the check. A missing collection (404) passes and is logged because there is nothing to measure. The mock-Qdrant suite `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py` covers these branches, selection by task list, and legacy state keys (120/120 passed in the earlier review).

`parsed_meeting_dir_names()` — `RAN4#119` returns `['RAN4#119']`, and `RAN4#100` returns `['RAN4#100-e']`.

### Dry-run verification

Code inspection confirmed that `_run_script()` returns `{}` without starting a subprocess in dry run. State writes, copies or deletes under `ontology/input/`, run directory creation, file logging to `pipeline.log`, and appending to `update_history.json` happen only during an actual run. V-1 does not connect and logs `[V-1] 연결 확인 건너뜀 (검증 모드)` to indicate the skipped check. The only other file write is to the `tempfile.TemporaryDirectory()` opened by `_phase1_tdoc_ids()` when trying the TDoc list under a different name. It is removed when the block ends.

- CLI `python3 -m pipelines.meeting_pipeline RAN4#119 --dry-run`: after the V-1 skip and the V-4 pass above, it ran through Tasks 1–4 and returned exit 0 after logging `=== RAN4#119 전체 처리 완료 ===` in 17.0 seconds. Its 14 `[DRY RUN] 건너뜀` lines match the `run_all(skip_validate=True)` result below. The loader arguments in Subprocess calls by task are `--resume --meetings RAN4#119 --collection ran4_tdoc_chunks --wg RAN4`. There were no WARN or ERROR messages. The state and execution history SHA-256 values stayed unchanged as shown below. Scenarios A and B share the same `validate()` path. The verification ran in dry-run mode only.
- The task flow was separately checked using `MeetingPipeline(config, state, "RAN4#119", dry_run=True).run_all(skip_validate=True, scenario="A")`. It returned `True` in 16.5 seconds and logged 14 skipped calls (Task 1: two, Task 2: four, Task 3: two, Task 4: six). Task 1 logged `이미 보유한 회의이고 회의록도 손에 있어 상류 발행 확인을 생략합니다 (재실행).` and `변환 건너뜀: 미변환 문서 0건`, meaning the upstream report check and conversion were both skipped because the report and converted documents were available. Input staging logged `TDoc_List 이미 존재` and `Final Report 이미 존재`. With no `phase-2/ontology/` directory, Task 3 listed only `01_parse_all.py` and `01_load_decisions.py`. The arguments listed earlier on this page are from this run.
- Identical before and after: `config/incremental_state.json` SHA-256 prefix `cedafb9aa7e25b24` (25,820 bytes, 42 `meeting_details`, one `processed_meetings`); `update_history.json` SHA-256 prefix `11b0a969b5a4680c`; log directory entries `aria2c_download_TSGR4_116.notfound.txt` and `update_history.json`; and 65 `TDoc_List/` files and 61 `Final_Report/` files under `ontology/input/tsg/RAN/formal/meetings/RAN4/`.
- Scenario C was not run. The code shows that `--auto` queries 3GPP FTP using `requests` through `ChangeDetector.scan_new_meetings(check_reports=True)`, even with `--dry-run`. It invokes `run_all(scenario="C")` for each detected meeting in chronological order and stops at the first failure.

### Execution history (E2E)

These figures are aggregated from `logs/tsg/RAN/formal/RAN4/phase-10/update_history.json`. The file is ignored by Git and exists only on the local disk.

- 136 records covering 42 meetings.
- status: 122 success, 13 failed, one partial.
- scenario: 135 B, one A.
- tasks_run: 63 × [1], 23 × [2], 35 × [3], 14 × [4], one × [1, 2, 3].
- cq_result: `N/A` in all 136 records.
- No record shows Tasks 1–4 running together. The only scenario A run was `RAN4#117`, with tasks_run [1, 2, 3], a partial result, and a 13,218-second duration. Its `metrics` contained only `task_1.transformed_files` (2,919). The same meeting had three scenario B Task 4 records (one failed in 0 seconds and two succeeded in 1 second each). None of the three recorded `task_4` metrics.
- Task 1 accounted for 12 of the 13 failures (one each for `RAN4#108`, `#109`, `#110`, `#110bis`, `#111`, `#112`, `#112bis`, `#113`, `#114`, and `#114bis`, and two for `#116`, taking 0–8 seconds). The other failure was Task 4 for `RAN4#117` as described above. The records do not include the failure reason.
- 11 Task 4 records have `task_4` metrics and all were successful scenario B runs:

| Meeting | Duration | `upserted_points` | `skipped_points` | `embed_failed` | `collection_total` |
|------|------|------|------|------|------|
| RAN4#118 | 598 s | 12,213 | 0 | 0 | 660,848 |
| RAN4#118bis | 227 s | 8,791 | 0 | 0 | 669,639 |
| RAN4#119 | 417 s | 11,339 | 0 | 0 | 680,978 |
| RAN4#86 | 2 s | 0 | 7,569 | 0 | 680,978 |
| RAN4#88 | 14 s | 66 | 7,779 | 0 | 681,044 |
| RAN4#90 | 18 s | 101 | 9,103 | 0 | 681,145 |
| RAN4#91 | 20 s | 233 | 9,312 | 0 | 681,378 |
| RAN4#103 | 2 s | 0 | 14,977 | 0 | 681,378 |
| RAN4#104 | 1 s | 0 | 14,238 | 0 | 681,378 |
| RAN4#104bis | 1 s | 0 | 10,024 | 0 | 681,378 |
| RAN4#105 | 1 s | 0 | 11,315 | 0 | 681,378 |

> These Task 4 measurements predate the addition of Phase 6 enhancement steps 04–07. The current Task 4 runs steps 03–07 in order before loading via `02_load_qdrant.py`. The earlier figures do not measure that current sequence.

> No run directories containing `pipeline.log` or `validation_report.json` remained. There are no artifacts that confirm detailed task durations or Task 2 and 3 node and relationship counts.

## Quality improvements

| ID | Issue | Change |
|----|------|------|
| W-1 | `_find_final_report()` glob missed files with the uppercase `.DOCX` extension | Moved the decision to `find_report()` in `core/minutes_recognizer.py`, comparing `suffix.lower()`. |
| W-5 | Parsing for `##METRICS##` searched only the last ten stdout lines | Search all of stdout. |
| Incremental Task 3 | Selecting one meeting reparsed all of `parsed_reports` | Added `01_parse_all.py --meetings`. In JSON-LD, `generate_jsonld_incremental()` replaces only the requested meeting’s entries. |

## Notes from direct review

The updated runner skips creating the base log directory in dry run and skips saving the validation file with `--validate-only --dry-run`. It preserves both stdout and stderr for failed or waiting subprocesses. A hash of the file contents distinguishes TDoc list cache entries. Candidates in Report and Reports are collected under the same priority rule. Automatic runs report failed and waiting exit codes to the caller.
