# RAN1 Phase 10: New Meeting Update Pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/README.md)

## Overview

`meeting_pipeline.py` is the entry point for adding a new RAN1 meeting to the Neo4j graph and Qdrant vector database. It runs the steps previously executed in sequence by hand: Phase 0 collection, Phase 1 TDoc graph construction, Phase 2 decision graph construction, and Phase 6 TDoc vector indexing.

The pipeline uses the existing classes and collections from each phase. It coordinates collection and loading around one target meeting. Task 2 regenerates and loads the full input, and Task 3 regenerates and loads the full set of parsed reports. The task table explains the scope of each operation.

## Goals

- Use one command to find the new meeting on the FTP tree, collect and convert its materials, and add them to the graph and vector database.
- Record the processing state by meeting in `incremental_state.json` so automatic detection can distinguish finished meetings from those eligible for retry.
- After loading, run 13 meeting-level competency questions (CQs) to check the result, as described in Spec §5.3.

## Processing stages (Tasks 1–4)

| Task | What it does | Scripts it runs | Prerequisite tasks |
|---|---|---|---|
| 1. Collection | Download and extract the meeting directory. Convert remaining DOC files to DOCX. Copy the TDoc list spreadsheet and minutes to `TDoc_List/` and `Final_Report/` under `ontology/input/tsg/RAN/formal/meetings/RAN1/` | `data-collection/01_download_meeting.py`, `02_extract_meeting.py`, and `03_transform_meeting.py` | None |
| 2. TDoc graph | Normalize company names, generate JSON-LD for reference classes and TDoc instances, validate it with SHACL, and load it into Neo4j with `MERGE`. This task rebuilds the full input rather than limiting it to one meeting | Phase 1 `jsonld/01_company_normalization.py`, `02_reference_classes.py`, `03_tdoc_instances.py`, shared `validate_formal_shacl.py --wg RAN1 --phase 1`, and Phase 1 `neo4j/01_load_kg.py` | 1 |
| 3. Decision graph | Parse the target meeting's minutes, regenerate JSON-LD from all parsed reports, then load decisions (Agreement, Conclusion, and Working Assumption) and related nodes into Neo4j | Phase 2 `report-parser/01_parse_all.py --meetings`, `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py`, `neo4j/01_load_decisions.py`, `02_load_roles.py`, and `03_load_embedded.py` | 1, 2 |
| 4. TDoc vector database | Parse TDocs for the selected meeting, enrich figures and equations, update the chunks, rechunk, and load `ran1_tdoc_chunks` | Phase 6 `tdoc-parser/03_parse_full_scope.py --meetings {folder} --resume --wg RAN1`, then `04_enhance_figures.py`, `05_enhance_equations.py`, and `06_update_chunks.py` each with `--meeting {parsed folder} --resume --wg RAN1`, then `07_rechunk_all.py --meeting {parsed folder} --wg RAN1` and `qdrant/02_load_qdrant.py --resume --meetings {parsed folder} --collection ran1_tdoc_chunks --wg RAN1` | 1, 2 |

- If the meeting files and minutes are already available when retrying Task 1, pass `--skip-report-check` to `01_download_meeting.py` to skip querying FTP again for the publication status. Approved minutes can appear as a TDoc in the next meeting's `Docs/`, so the search covers both the selected meeting's directory and `Docs/` directories throughout the RAN1 collection tree.
- Task 3 regenerates JSON-LD from all parsed reports because `01_load_decisions.py` removes decision nodes that do not appear in that JSON-LD.
- Task 4 runs Phase 6 steps `04`–`07` after step 03 and before loading. The value of `--meeting` for steps 04–07 and `--meetings` for the loader is the name of a directory actually created in `vectordb/parsed/tdocs/RAN1/`. Each of steps 04–07 runs separately for every such directory. Task 4 fails if none exists. The [pipeline guide](step4_meeting-pipeline.md) explains the order and why it matters. Meetings processed before these steps were added have no enrichment from them. See “Operating scope and follow-up checks.”

## Execution modes (scenarios)

| Scenario | Command | Behavior |
|---|---|---|
| A | `meeting_pipeline RAN1#125` | Run Tasks 1–4 in order for one meeting. Mark the meeting complete after post-validation passes |
| B | `meeting_pipeline RAN1#125 --task 3` | Retry only the specified task if its prerequisites are marked complete in the state file. This mode neither runs post-validation nor marks the meeting complete |
| C | `meeting_pipeline --auto` | Scan FTP and consult the processing list and detailed state for meetings eligible for processing or retry. Process those whose minutes are COMPLETE in chronological order, repeating preflight for each. Stop at the first failure |
| Validation only | `meeting_pipeline RAN1#125 --validate-only` | Run post-validation without tasks or V-0 through V-4. Save the result to `logs/tsg/RAN/formal/RAN1/phase-10/validation_{meeting}.json`, replacing `#` with `_` |
| Preview | `--dry-run` | Skip connection check V-1. Print the actions without starting task subprocesses or writing logs or run records |

See [Completion and retries](#completion-and-retries) for how meetings are marked complete and picked up again.

Exit code 3 from a child script means an upstream document has yet to be published. The meeting state becomes `not_ready` and includes the reason.

<a id="완료-판정과-재시도"></a>

## Completion and retries

Scenarios A and C run Tasks 1–4 followed by the CQs. A meeting is marked complete after at least one CQ result is produced, every result passes, the report is saved, and the validator exits. A failed CQ or a validation error records `partial` in the run history and returns exit code 1. Completed tasks remain recorded, and the next automatic scan can retry the meeting.

Reprocessing clears the meeting's earlier overall completion flag. A scan consults detailed states such as `in_progress`, `failed`, and `not_ready`. If both an older alias and the canonical meeting ID have records, the canonical record takes precedence. Running a single task never sets the overall completion flag.

Automatic detection stops with exit code 1 and prints the cause if it cannot list the FTP root, the minutes directory or one of its subdirectories, or the `Docs/` directories for duplicate meeting folders. An empty listing or a meeting with unpublished minutes is not a new target. Once connectivity is restored, rerun the same command.

The 14 synthetic regression checks in `scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py` cover completion, errors, and retries for each of RAN1–RAN5 with temporary files, test tasks, and a test validator.

## Preflight checks (V-0 through V-4)

Scenarios A, B, and C call `validate()` in `pipelines/meeting_pipeline.py` before starting tasks.

| Check | Behavior |
|---|---|
| V-0 | Verify that the configured database targets match those used by the loaders. Tasks 2 and 3 use the working group's default Neo4j instance. Task 4 uses Qdrant on localhost:6333. See [Configuration and state](step2_config-system.md) |
| V-1 | Verify connectivity to Neo4j (`bolt://localhost:7687`) and Qdrant (6333) with `validation/pre_check.py`. Skipped in a preview |
| V-2 | Check the meeting number format, for example `RAN1#123` or `RAN1#122b`, and the configured range, #84–#126 |
| V-3 | In scenario B, use `validate_task` to check that prerequisite tasks have finished |
| V-4 | Runs only when the selected tasks include Task 4. The `check_embedding_space` function in `validation/pre_check.py` compares the actual vector dimension of `ran1_tdoc_chunks` in Qdrant with the encoder dimension declared for that collection in `scripts/common/common/embedding_registry.py`. It stops on a missing declaration, mismatched dimensions, or an unreachable Qdrant service. An absent collection has no dimension to check and passes with a log message |

**V-4 reads the collection itself.** The old check compared the state file's `embedding_model_version` (`openai/text-embedding-3-small`) with the model in configuration (`BAAI/bge-m3`). The state entry changed only after Task 4 succeeded, but Task 4 could not run until V-4 passed. A mismatch blocked A, B, and C before any task started. The state entry did not show what the collection actually contained. V-4 now sends one `GET /collections/ran1_tdoc_chunks` to get the actual vector dimension and compare it with the encoder declared for that collection in `scripts/common/common/embedding_registry.py`. The prior check matched 1024 against 1024 for `bge-m3`. Matching dimensions alone do not establish that the model is the same. See “Operating scope and follow-up checks.” A preview with `--dry-run` still makes the read-only GET. If Qdrant is down, a preview that includes Task 4 stops at V-4. The exit code 0 and unchanged state and history for `RAN1#124b --dry-run` are from an earlier check. `--validate-only` skips `validate()`.

- The Task 4 loader, Phase 6 `qdrant/02_load_qdrant.py`, uses the same declaration to select its encoder. Phase 10 passes `--collection ran1_tdoc_chunks` from `qdrant.collections.tdoc_chunks`, so the check and loader address the same collection.
- Phase 10 drops the legacy `embedding_model_version` key when it reads the state. The key disappears on the next save. It was still present in the state file examined in the earlier check.
- The collection declaration in the central embedding registry defines the model, dimension, and batch size. Configuration validation rejects an `embedding` block in Phase 10 or 11.
- Spec §4.1 defines V-4 as a blocking check for runs that include Task 4 (error E-4).

## Historical state measurements

The records were taken from the then-current `scripts/tsg/RAN/formal/RAN1/phase-10/config/incremental_state.json`, 48 entries in `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json`, a Qdrant count by `meetingId` in `ran1_tdoc_chunks`, and the local `data/corpus/tsg/RAN/formal/meetings/RAN1/source/` directory. RAN1 Neo4j on port 7687 could not be reached for the earlier measurements. The later review did not rerun the Neo4j post-load CQs. The following graph and CQ counts report historical results rather than the current database.

| Item | Value |
|---|---|
| Meetings marked complete in `processed_meetings` | 60, from #84 to #124b. Phase 0 collected the 58 meetings from #84 to #122b. This pipeline processed #123 and #124b |
| Total points in `ran1_tdoc_chunks` | 935,623 with 1024 dimensions and Cosine distance, matching `collection_total` in the last run record |
| Post-validation runs | One (scenario A on #124b, `13/13 PASS`). The other 47 records show `cq_result: N/A` |
| Run records | Per-run summaries in `update_history.json`. The CQ section below explains which records support the individual values |

### New meeting run records

| Meeting | State file | Run history | Points in `ran1_tdoc_chunks` | Local `Report/` | Local `Docs/` files |
|---|---|---|---:|---|---:|
| #123 | `completed` | None | 17,274 | `Final_Minutes_report_RAN1#123_v100.zip` | 1,376 |
| #124 | `in_progress`, Tasks 1–4 complete | Five scenario B runs (Tasks 1, 2, 3, 3, and 4) | 21,512 | `Draft_Minutes_report_RAN1#124_v020.zip` | 1,717 |
| #124b | `completed` | Four scenario B runs (Tasks 1, 2, 3, and 4) and one scenario A run | 24,699 | `Final_Minutes_report_RAN1#124b_v100.zip` | 1,707 |
| #125 | `not_ready`, stopped at Task 1 | Two scenario A runs (`failed` at 4 seconds and `not_ready` at 8 seconds) | 0 | Directory absent | 1,653 |

- **#124b** completed Tasks 1–4 in 1,277 seconds under scenario A and passed all 13 post-validation checks. The preceding scenario B runs took 70 seconds for Task 1, 129 for Task 2, 1,240 for Task 3, and 1,570 for Task 4. Task 4 added 24,699 points under scenario B. The subsequent scenario A run skipped those same 24,699 points because they already existed.
- **#124** finished Tasks 1–4 through scenario B only. It was not added to `processed_meetings` and post-validation did not run. Task 4 received 21,514 chunks, discarded two empty chunks, and loaded 21,512 points.
- **#125** was recorded as `not_ready` with reason `final_report_draft: Draft_Minutes_report_RAN1#125_v090.docx`. Task 1 stopped because it found only draft minutes. The local source tree examined in the review had no `Report/` directory. The first `failed` run gave no reason in its record.
- **#123** is marked complete in the state file, with no entry in the run history. The state file records `upserted_points` of 883,263 and `collection_total` of 883,164 for Task 4, so the upsert count exceeds the total. The record does not explain the difference.

The `Docs/` count covers files directly inside that directory. Downloads cover those files and files up to one subdirectory deep in the minutes directories (`Report/` or `Reports/`). Deeper directories are outside the [download scope](step1_data-collection.md).

### Other records

The history includes 40 scenario B reruns for 11 previously completed meetings, counting Task 1–3 runs for #124. The records do not explain the reruns.

| Meeting | Tasks rerun | State file |
|---|---|---|
| #92b, #93, #94, #109, #114, #117, #119 | 1, 2, 3 | `in_progress`, Tasks 1–3 complete |
| #84b, #94b, #100, #122b | 1 | `in_progress`, Task 1 complete |

The earlier implementation looked only at the `processed_meetings` list and excluded these meetings from scenario C. Automatic detection now includes meetings with a detailed `in_progress` state among its retry candidates. Task 1 took 7–68 seconds, Task 2 took 174–181 seconds, and Task 3 took 956–1,177 seconds.

## Competency questions (post-validation)

`validation/post_validate.py` runs nine graph checks and four vector database checks on one meeting. The following values come from the historical scenario A run for #124b and are recorded in the results table in [Step 5](step5_orchestrator-validation.md). The retained run record provides the `13/13 PASS` summary. The V1 value of 24,699 matched the Qdrant point count for #124b at the time.

| ID | What it checks | Pass condition | #124b result |
|---|---|---|---|
| CQ-K1 | Meeting node | Exactly one Meeting node for the target meeting | 1 |
| CQ-K2 | TDoc count | At least one | 1,729 |
| CQ-K2a | Other Phase 1 nodes | At least one node across Company, Contact, WorkItem, AgendaItem, Release, and Spec | Company 96, Contact 269, WorkItem 52, AgendaItem 64, Release 5, Spec 7 |
| CQ-K3 | Resolution count | At least one. A meeting with minutes marked `draft` passes as not applicable | 329 |
| CQ-K3a | Summary and SessionNotes counts | Pass if the query returns a result. Record the counts only | Summary 123, SessionNotes 23 |
| CQ-K3b | Figure, Table, and Chart counts | Pass if the query returns a result. Record the counts only | Figure 1, Table 35, Chart 0 |
| CQ-K4 | TDoc-to-Meeting relationship | Every TDoc presented at this meeting is linked to its Meeting node | 0 unlinked out of 1,729 |
| CQ-K5 | Duplicate TDocs | No duplicate `tdocNumber` | 0 |
| CQ-K6 | Duplicate resolutions | No duplicate `resolutionId` | 0 |
| CQ-V1 | Vector database point count | At least one point for the target meeting | 24,699 |
| CQ-V2 | Required metadata | Every point has both `tdocNumber` and `meetingId` | 0 missing |
| CQ-V3 | TDoc correspondence between graph and vector database | See below | 1,729 graph, 1,661 vector database, 68 graph only |
| CQ-V4 | Duplicate vectors | No duplicate `chunkId` | 0 |

- **CQ-V3** expects every indexed TDoc to be present in the graph and every graph-only TDoc to have a reason for its absence from the vector index. The six reasons are no submission (no TDoc directory in the source), incomplete conversion, outside parser scope (no selectable DOCX), unreadable file (the selected file is not a ZIP, such as an empty file, an IRM-encrypted file, or other bytes), another TDoc's duplicate (same bytes as a different number at the same meeting, with the parser excluding the duplicate), and empty body. A Word 97–2003 document with a `.docx` suffix counts as incomplete conversion because it can be read after conversion. The parser does not screen documents by paragraph or table count, so a selected DOCX that is a ZIP but produced no output receives no reason. The check fails if any TDoc is missing a reason or the source tree needed for classification cannot be found. The 68 cases at #124b comprised 23 unsubmitted TDocs, 43 outside parser scope, and two empty bodies.
- **Checks without exact count matching.** CQ-K2 passes with at least one TDoc and fails at zero. Spec §5.3 calls for matching the Task 1 parsed count. CQ-K3a and CQ-K3b pass whenever the query returns a result regardless of its counts, and fail if there is no result.

## How meeting completion is determined

The minutes files determine whether the meeting is complete (Spec §2.3 D-5). The filename rules are defined in `core/minutes_recognizer.py` and shared by `core/change_detector.py`, `data-collection/01_download_meeting.py`, and `pipelines/meeting_pipeline.py`. The search covers files directly inside `Report/` and one level down, such as in `Archive/`. Within the same rank, files outside archive directories such as `History/` and `Archive/` take precedence. Depth on its own does not lower a file's rank. ZIP-named directories and RAN4's `Reports/` are not considered archive directories. The archive marker does not change the publication rank, so a FINAL copy found only in an archive still counts as COMPLETE.

| Status | Meaning | Scenario C |
|---|---|---|
| **COMPLETE** | FINAL or PUBLISHED minutes are available | Process |
| **DRAFT** | Only draft minutes are available | Exclude |
| **NOT_READY** | Minutes are not available yet. The minutes directory is absent or empty | Exclude |
| **UNRECOGNIZED** | A filename was not recognized as minutes. Record the reason separately from missing minutes | Exclude |
| **ERROR** | Could not list the meeting directory, the minutes directory, or a subdirectory one level down on FTP | Stop with exit code 1 |

Publication rank is FINAL > PUBLISHED > DRAFT. If multiple FTP directories refer to the same meeting, evaluate the directory with the most files under `Docs/` first. Stop with exit code 1 if any `Docs/` listing fails or if another directory holds files not present in the first. If unique files remain, review the listings and specify the source directory.

The following forms appeared in `Report/` across 69 local source meeting directories.

```
Final_Minutes_report_RAN1#123_v100.zip        ← Final
Draft_Minutes_report_RAN1#124_v020.zip        ← Draft
R1_25XXXXX_Minutes_report_RAN1#122bis_v100.zip ← TDoc number prefix (only in TSGR1_122b)
```

The meeting number may use suffix forms such as `#124b`, `#122bis`, or `#122-bis`. Online meetings add `-e`, for example `#104-e`, `#104bis-e`, or `#106b-e`. In 114 filenames the `#` was encoded as `%23`. In 34 meetings, `Report/` had an `Archive/` directory.

## Configuration

`scripts/tsg/RAN/formal/RAN1/phase-10/config/pipeline_config.json`

| Item | Value |
|---|---|
| Meeting range | #84–#126 |
| FTP directory | `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/` |
| Neo4j | `bolt://localhost:7687` (password from `NEO4J_PASSWORD`) |
| Qdrant collections | Task 4 writes to `ran1_tdoc_chunks`. Phase 11 uses `ran1_ts_sections`, `ran1_cr_chunks`, and `ran1_tr_sections` |
| Embedding declaration | Central registry, `BAAI/bge-m3`, 1024 dimensions. Batch size follows the loader contract |
| Source and converted data | `data/corpus/tsg/RAN/formal/meetings/RAN1/source/` and `derived/` |
| Logs | `logs/tsg/RAN/formal/RAN1/phase-10/` |

The same file also contains the Phase 11 configuration block.

## Operating scope and follow-up checks

1. **V-4 compares dimensions.** A collection loaded with a different encoder with the same dimensions will also pass. Model identity is determined separately from the declaration the Task 4 loader shares with V-4. See “Preflight checks.”
2. **A full run stops at a Task 3 failure.** Task 4 depends on Tasks 1 and 2 for input. Spec §3.0 defines scenario A as Tasks 1, 2, 3, then 4 and requires an early stop on Task 3 failure. `run_all` follows that order. The prerequisites for Task 4 alone and the failure rules for a full run serve different purposes.
3. **Files prepared before enrichment lack the new outputs.** Task 4 now calls steps 04–07 between 03 and loading. The earlier flow only called 03 and the loader. The historical outputs under `vectordb/parsed/tdocs/RAN1/` for #124 and #124b had no image files or enrichment markers such as `image_count` in the figure index, `enhanced` in `equations.json`, or `enhanced_version` 2.0 and `chunk_version` 3.0 in `chunks.json`. Of 1,678 TDocs at #124, 672 had `figures/index.json` with 4,596 figure entries, and 838 had `equations.json`. At #124b, 722 out of 1,663 TDocs had a figure index with 5,729 entries, and 845 had an equation file. All TDocs at #122b and #123 had `image_count` and `enhanced`, though #123 had no `enhanced_version` 2.0 or `chunk_version` 3.0. A file count alone does not establish enrichment. Step 03 now writes detection results both for documents where it finds figures or equations and for documents with existing index or equation files. A new empty result replaces the earlier file with an empty list. If Task 4 is retried on these meetings, `--resume` in 03 skips documents with `chunks.json` and preserves old figure-index entries with empty image paths. If the index recomputed by 04 differs from the one written by 03, it counts a `stale_03_index` error and stops Task 4 with exit code 1 if any occur. Running step 07 on a previously loaded meeting can also leave loaded points out of sync with `chunks.json`. See the warning in the [pipeline guide](step4_meeting-pipeline.md). Both conclusions come from code review rather than live reruns.
4. **Scenario B leaves the meeting eligible for later completion.** Tasks up through 4 finished for #124, but it was absent from `processed_meetings`, so scenario C treats it as a candidate again.
5. **Check the database produced by your run.** Use `--validate-only` to get the current post-validation results. Keep this run separate from previous summaries and the historical results table in Step 5.
6. **Child-script failures are grouped by exit code.** Subprocess exit code 3 means waiting for upstream publication. Other nonzero codes indicate a failure.
7. **CQ-K2a counts the other Phase 1 classes except WorkingGroup.** The explanation in `post_validate.py` mentions WorkingGroup, but the query does not include it. WorkingGroup nodes are global and created at initial Phase 1 construction, rather than added or removed per meeting.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# Scenario A: Process one meeting through Tasks 1–4
python3 -m pipelines.meeting_pipeline RAN1#125

# Scenario B: Retry one task
python3 -m pipelines.meeting_pipeline RAN1#125 --task 3

# Scenario C: Scan FTP for new meetings and process them in order
python3 -m pipelines.meeting_pipeline --auto

# Post-validation only
python3 -m pipelines.meeting_pipeline RAN1#124b --validate-only

# Preview the work without downloading data or writing outputs
python3 -m pipelines.meeting_pipeline RAN1#125 --dry-run
```

With no `--config` argument, the pipeline uses this directory's `config/`. It accepts either an absolute path or a path relative to `phase-10/`. A missing directory yields `Config 디렉토리 없음` (configuration directory not found). Omit `--auto` when providing a meeting ID. The CLI rejects combinations of `--auto` with a meeting ID, `--task`, or `--validate-only`. Automatic processing exits with code 1 on failure and code 3 when upstream materials have not been published. `--validate-only --dry-run` runs CQs in read-only mode without writing a result file.

## Documentation and script layout

The tree below shows the default configuration. The state file path cited for earlier measurements is its historical location. See [Configuration and state](step2_config-system.md) for current state paths and the rules for external configuration paths.

```
docs/tsg/RAN/formal/RAN1/phase-10/
├── README.md                              # This overview
├── design-spec/
│   └── new_meeting_update.md              # Phase 10 Spec
├── step1_data-collection.md               # Step 1: Collect meeting files
├── step2_config-system.md                 # Step 2: Configuration and state
├── step3_change-detector.md               # Step 3: Detect new meetings
├── step4_meeting-pipeline.md              # Step 4: Tasks 1–4 pipeline
└── step5_orchestrator-validation.md       # Step 5: Orchestration and validation

scripts/tsg/RAN/formal/RAN1/phase-10/
├── config/
│   └── pipeline_config.json               # Configuration (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # Read and write configuration and state
│   ├── change_detector.py                 # Scan FTP for new meetings (Spec §2.3)
│   └── minutes_recognizer.py              # Shared Chair's report classification
├── data-collection/
│   ├── 01_download_meeting.py             # FTP download
│   ├── 02_extract_meeting.py              # Extract archives
│   └── 03_transform_meeting.py            # Convert DOC to DOCX
├── pipelines/
│   ├── __init__.py
│   └── meeting_pipeline.py                # Entry point, Tasks 1–4 (Spec §3)
└── validation/
    ├── __init__.py
    ├── pre_check.py                       # V-1 connection check (Spec §4.1)
    └── post_validate.py                   # Post-validation CQs (Spec §5.3)

logs/tsg/RAN/formal/RAN1/phase-10/
├── incremental_state.json                 # Processing state (Spec §2.2, do not edit)
└── update_history.json                    # Run history
```

By default, the shared `test_meeting_id_grammar.py` and `test_minutes_recognizer.py` in `scripts/tsg/RAN/formal/common/phase-10/` exercise the grammar and minutes classification with fixed names, temporary directories, and synthetic DOCX files. They can run without source files or processing history. To audit the existing processing records and source and derived corpora for all five working groups, add `--audit-local` to each command. The audit fails if its local inputs are missing. The first line of output identifies whether the script is running the default synthetic regression or the full corpus audit.

## Relationship to the ontology

This phase uses the classes from Phases 1, 2, and 6 without adding any new classes or `classType` values.

## Related documentation

- [Phase 10 Spec](design-spec/new_meeting_update.md)
- Step guides: [Collection](step1_data-collection.md), [Configuration](step2_config-system.md), [New meeting detection](step3_change-detector.md), [Pipeline](step4_meeting-pipeline.md), and [Orchestration and validation](step5_orchestrator-validation.md)

### Other phases

- [Phase 0: Data Collection and Preparation](../phase-0/README.md) — Task 1 performs this work for one meeting
- [Phase 1: Knowledge Graph Construction](../phase-1/README.md) — Called by Task 2
- [Phase 2: Resolution Ontology](../phase-2/README.md) — Called by Task 3
- [Phase 3: TS Structure Ontology](../phase-3/README.md)
- [Phase 4: CR Ontology Extension](../phase-4/README.md)
- [Phase 5: TR Ontology Construction](../phase-5/README.md)
- [Phase 6: Vector Database Construction](../phase-6/README.md) — Called by Task 4
- [Phase 7: TS Section Vector Database Construction](../phase-7/README.md)
- [Phase 8: CR Vector Database Construction](../phase-8/README.md)
- [Phase 9: TR Section Vector Database Construction](../phase-9/README.md)
- [Phase 11: TS, TR, and CR Update Pipeline](../phase-11/README.md)
