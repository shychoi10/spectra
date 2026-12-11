# RAN2 Phase 10: New Meeting Update Pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/README.md)

## Overview

`meeting_pipeline.py` is the entry point for adding a new RAN2 meeting to the Neo4j graph and Qdrant vector database. It runs the steps previously executed in sequence by hand: Phase 0 collection, Phase 1 TDoc graph construction, Phase 2 decision graph construction, and Phase 6 TDoc vector indexing.

The pipeline uses the existing classes and collections and coordinates collection and loading around one target meeting. Task 2 regenerates and loads all Phase 1 input, as described in the task table.

## Goals

- Use one command to find the new meeting on the FTP tree, collect and convert its materials, and add them to the graph and vector database.
- Record the processing state by meeting in `incremental_state.json` so automatic detection can distinguish finished meetings from those eligible for retry.
- After loading, run meeting-level competency questions (CQs) to check the result.

## Processing stages (Tasks 1–4)

| Task | What it does | Scripts it runs | Prerequisite tasks |
|---|---|---|---|
| 1. Collection | Download and extract the meeting directory, convert DOC and PPT to DOCX and PPTX, and prepare input files for the next tasks | `data-collection/01_download_meeting.py`, `02_extract_meeting.py`, and `03_transform_meeting.py` | None |
| 2. TDoc graph | Normalize company names, generate JSON-LD for reference classes and TDoc instances, validate it with SHACL, and load it into Neo4j with `MERGE`. This task rebuilds the full input rather than limiting it to one meeting | Phase 1 `jsonld/01_company_normalization.py`, `02_reference_classes.py`, `03_tdoc_instances.py`, shared `validate_formal_shacl.py --wg RAN2 --phase 1`, and Phase 1 `neo4j/01_load_kg.py` | 1 |
| 3. Decision graph | Parse the target meeting's Chair's report and load decisions (Agreement, Conclusion, and Working Assumption) into Neo4j | Phase 2 `report-parser/01_parse_all.py --meetings` and `neo4j/01_load_decisions.py`. The pipeline also runs `ontology/01_generate_jsonld.py`, `02_load_roles.py`, and `03_load_embedded.py` where present, but RAN2 does not have these scripts | 1, 2 |
| 4. TDoc vector database | Parse TDocs for the selected meeting, enrich figures and equations, update the chunks, rechunk, and load `ran2_tdoc_chunks` | Phase 6 `tdoc-parser/03_parse_full_scope.py --meetings {folder} --resume`, then `04_enhance_figures.py`, `05_enhance_equations.py`, and `06_update_chunks.py` each with `--meeting {parsed folder} --resume`, then `07_rechunk_all.py --meeting {parsed folder}` and `qdrant/02_load_qdrant.py --resume --meetings {parsed folder} --collection ran2_tdoc_chunks` | 1, 2 |

Task 4 runs Phase 6 steps `04`–`07` after step 03 and before loading. The value of `--meeting` for steps 04–07 and `--meetings` for the loader is the name of a directory actually created in `vectordb/parsed/tdocs/RAN2/`. Each of steps 04–07 runs separately for every such directory. Task 4 fails if none exists. The RAN2 parser, enrichers, and loader do not take `--wg`. The [pipeline guide](step4_meeting-pipeline.md) explains the order and why it matters. Meetings processed before these steps were added have no enrichment from them. See “Known constraints.”

## Execution modes (scenarios)

| Scenario | Command | Behavior |
|---|---|---|
| A | `meeting_pipeline RAN2#135` | Run Tasks 1–4 in order for one meeting. Mark the meeting complete after post-validation passes |
| B | `meeting_pipeline RAN2#135 --task 3` | Retry only the specified task if its prerequisites are marked complete in the state file |
| C | `meeting_pipeline --auto` | Scan FTP and consult the processing list and detailed state for meetings eligible for processing or retry. Process those whose minutes are COMPLETE in chronological order, stopping at the first failure |
| Validation only | `meeting_pipeline RAN2#135 --validate-only` | Run post-validation without running tasks. Save the result to `validation_{meeting}.json` |
| Preview | `--dry-run` | Skip subprocesses and writes to state, history, and validation reports. Read requests for V-4 and validation-only mode still run |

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
| V-0 | Verify that the configured database targets match those used by the loaders. See [Configuration and state](step2_config-system.md) for these target and configuration rules |
| V-1 | Verify connectivity to Neo4j (`bolt://localhost:7688`) and Qdrant (6333) with `validation/pre_check.py` |
| V-2 | Check that the meeting number is in the configured range, #93–#135 |
| V-3 | In scenario B, use `validate_task` to check that prerequisite tasks have finished |
| V-4 | Runs only when the selected tasks include Task 4. The `check_embedding_space` function in `validation/pre_check.py` compares the actual vector dimension of `ran2_tdoc_chunks` in Qdrant with the encoder dimension declared for that collection in `scripts/common/common/embedding_registry.py`. It stops on a missing declaration, mismatched dimensions, or an unreachable Qdrant service. An absent collection has no dimension to check and passes with a log message |

**V-4 reads the collection itself.** The old check compared the state file's `embedding_model_version` (`openai/text-embedding-3-small`) with the model in configuration (`BAAI/bge-m3`). The state entry changed only after Task 4 succeeded, but Task 4 could not run until V-4 passed. A mismatch blocked A, B, and C before any task started. The state entry did not show what the collection actually contained. V-4 now sends one `GET /collections/ran2_tdoc_chunks` to get the actual vector dimension and compare it with the encoder declared for that collection in `scripts/common/common/embedding_registry.py`. The prior check matched 1024 against 1024 for `bge-m3`. Matching dimensions alone do not establish that the model is the same. See “Known constraints.” A preview with `--dry-run` still makes the read-only GET. If Qdrant is down, a preview that includes Task 4 stops at V-4. The exit code 0 and unchanged state and history for `RAN2#134 --dry-run` are from an earlier check. `--validate-only` skips `validate()`.

- The Task 4 loader, Phase 6 `qdrant/02_load_qdrant.py`, uses the same declaration to select its encoder. Phase 10 passes `--collection ran2_tdoc_chunks` from `qdrant.collections.tdoc_chunks`, so the check and loader address the same collection.
- Phase 10 drops the legacy `embedding_model_version` key when it reads the state. The key disappears on the next save. It was still present in the state file examined in the earlier check.
- The collection declaration in the central embedding registry defines the model, dimension, and batch size. Configuration validation rejects an `embedding` block in Phase 10 or 11.
- Spec §4.1 defines V-4 as a blocking check for runs that include Task 4 (error E-4).

## Historical state and run records

The table records an earlier check of the state, run history, and Qdrant. The collection then held 1,138,334 points at 1024 dimensions with Cosine distance. Per-meeting point counts, node totals, and CQs were not remeasured. Check the database on your PC for current values.

The per-meeting measurements came from the then-current `scripts/tsg/RAN/formal/RAN2/phase-10/config/incremental_state.json`, 26 entries in `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json`, and Qdrant counts by `meetingId` in `ran2_tdoc_chunks`. The earlier check records that RAN2 Neo4j was unreachable. The later review did not recheck the Neo4j connection or the graph results of Tasks 2 and 3.

| Item | Value |
|---|---|
| Meetings marked complete in `processed_meetings` | 56, from #93 to #132 |
| Total points in `ran2_tdoc_chunks` | 1,138,334 (1024 dimensions, Cosine) |
| Post-validation runs | Zero. All 26 run records show `cq_result: N/A` |
| Log directory | Only `update_history.json`, with no per-meeting log or validation report directories |

### New meeting run records

The values and durations below come from existing run records rather than reruns of the revised code.

For #133, #133bis, and #134, scenario B ran Tasks 1–4 individually. These meetings did not go through scenario A, so their state is still `in_progress`. They were not added to `processed_meetings` and post-validation did not run.

| Meeting | Task 1 input files | Points loaded by Task 4 | Task 4 time | Qdrant points at the time | Chunks per TDoc |
|---|---|---|---|---|---|
| #133 | 1,480 | 9,021 (9,022 inputs, excluding one empty chunk) | 625 seconds | 9,021 | 7.0 |
| #133bis | 1,406 | 8,066 | 557 seconds | 8,066 | 6.2 |
| #134 | 1,570 | 8,419 | 579 seconds | 8,419 | 5.8 |

Task 2 took about 210 seconds per meeting and Task 3 took about 27 seconds.

Decision counts for these three meetings came from the Phase 2 parsed reports then saved to `ontology/output/tsg/RAN/formal/parsed_reports/RAN2/`. Rerunning the Phase 2 parser can change these counts.

| Meeting | Agreement | Conclusion | Working Assumption | Tables |
|---|---|---|---|---|
| #133 | 45 | 0 | 1 | 2 |
| #133bis | 33 | 0 | 1 | 1 |
| #134 | 36 | 0 | 1 | 1 |

### Other records

- **#131bis (historical)** ran twice under scenario A. Both runs were `partial`. Tasks 1–3 finished, with 1,154 files converted in Task 1. Task 4 failed because it could not find a path from before the repository layout changed (`spec-trace/scripts/phase-6/tdoc-parser-RAN2`). The current code runs scripts under `scripts/tsg/RAN/formal/{WG}/phase-6/`, and Task 4 did load #133–#134. The state file still lists #131bis as `failed` and leaves it out of `processed_meetings`. Qdrant contains 28,608 points for #131bis loaded directly by Phase 6.
- **#93, #93bis, #95bis, #96, and #99** were recorded as completed before their scenario B reruns. The reruns covered only Task 1 for #93 through #96 and Tasks 1–3 for #99. The state file also records all five as `in_progress`.

## Competency questions (post-validation)

`validation/post_validate.py` runs graph and vector database checks on one meeting.

| ID | What it checks |
|---|---|
| CQ-K1 | Meeting node exists |
| CQ-K2 | TDoc count |
| CQ-K2a | Other Phase 1 nodes |
| CQ-K3 | Resolution count |
| CQ-K3a | Summary and SessionNotes. RAN2 has neither class |
| CQ-K3b | Record counts of Figure, Table, and Chart. When the query returns a result, the counts do not decide whether the check passes |
| CQ-K4 | TDoc-to-Meeting relationship integrity |
| CQ-K5 | No duplicate TDocs |
| CQ-K6 | No duplicate resolutions |
| CQ-V1 | Vector database point count |
| CQ-V2 | Required metadata integrity |
| CQ-V3 | Correspondence between graph and vector database via `tdocNumber` |
| CQ-V4 | No duplicate vector database points |

Spec §5.3 defines 11 checks for RAN2 and excludes K3a and K3b. The code runs all 13. K3a and K3b pass if the query returns a result, regardless of counts, and fail if it does not. They do not compare counts with parser output. CQ-K2 passes with at least one TDoc, while Spec §5.3 calls for matching the Task 1 parsed count. None of the 26 historical run records contains a CQ result.

## Configuration

`scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json`

| Item | Value |
|---|---|
| Meeting range | #93–#135 |
| FTP directory | `WG2_RL2/` |
| Neo4j | `bolt://localhost:7688` |
| Qdrant collections | Task 4 writes to `ran2_tdoc_chunks`. Phase 11 uses `ran2_ts_sections`, `ran2_cr_chunks`, and `ran2_tr_sections` |
| Embedding declaration | Central registry, `BAAI/bge-m3`, 1024 dimensions. Batch size follows the loader contract |
| Source and converted data | `data/corpus/tsg/RAN/formal/meetings/RAN2/` |
| Logs | `logs/tsg/RAN/formal/RAN2/phase-10/` |

The same file also contains the Phase 11 configuration block.

## Known constraints

1. **V-4 compares dimensions.** A collection loaded with a different encoder with the same dimensions also passes. Model identity is determined separately from the declaration the Task 4 loader shares with V-4. See “Preflight checks.”
2. **A full run stops at a Task 3 failure.** Although Spec §§3.0 and 4.3 describe Tasks 3 and 4 as independent, `run_all` skips Task 4 when any of Tasks 1–3 fails.
3. **Files prepared before enrichment lack the new outputs.** Task 4 now calls steps 04–07 between step 03 and loading. The earlier flow only called 03 and the loader. The outputs under `vectordb/parsed/tdocs/RAN2/` for #133, #133bis, and #134 had no image files or enrichment markers such as `image_count` in the figure index, `enhanced` in `equations.json`, or `enhanced_version` 2.0 and `chunk_version` 3.0 in `chunks.json`. Out of 4,044 TDocs across the three meetings, 1,053 had `figures/index.json` with 2,651 entries, all with empty image paths. There were 140 TDocs with `equations.json`. By comparison, all 1,365 TDocs at #132 had both files, with `image_count` in 1,363 documents and `enhanced` in 1,364. A file count alone does not establish enrichment. Step 03 now writes detection results both for documents where it finds figures or equations and for documents with existing index or equation files. A new empty result replaces the earlier file with an empty list. If Task 4 is retried on these meetings, `--resume` in 03 skips documents that already have `chunks.json` and preserves old figure-index entries with empty image paths. If the index recomputed by 04 differs from the one written by 03, it counts a `stale_03_index` error and stops Task 4 with exit code 1 if any occur. Running step 07 on a previously loaded meeting can also leave loaded points out of sync with `chunks.json`. See the warning in the [pipeline guide](step4_meeting-pipeline.md). Both conclusions come from code review rather than live reruns.
4. **Later meetings had roughly a third as many chunks per TDoc as #132.** The values for #133–#134 were 5.8–7.0 versus 25.6 for #131bis and 18.1 for #132. Median tokens per TDoc were similar across meetings (2,316–2,613). At #132, 18 TDocs comparable in size to an entire TS accounted for 17,535 chunks, or 71% of the meeting total. The largest TDoc at #133 had 264 chunks. The cause was not confirmed separately.
5. **Scenario B leaves meetings eligible for later completion.** Tasks up through 4 finished for #133–#134, but their state remains `in_progress`, so scenario C picks them up again.
6. **The implementation differs from parts of the Spec.** §3.4 describes skipping Task 4 and running validation only, whereas Task 4 currently runs. Appendix A still shows P10-V05 through V07 as `N/A` and points to `meeting_pipeline.py:557`. The current Task 4 implementation is in `_task_4_vdb_tdoc`.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10

# Scenario A: Process one meeting through Tasks 1–4
python3 -m pipelines.meeting_pipeline RAN2#135

# Scenario B: Retry one task
python3 -m pipelines.meeting_pipeline RAN2#135 --task 3

# Scenario C: Scan FTP for new meetings and process them in order
python3 -m pipelines.meeting_pipeline --auto

# Post-validation only
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only

# Preview the work without downloading data or writing outputs
python3 -m pipelines.meeting_pipeline RAN2#135 --dry-run
```

With no `--config` argument, the pipeline uses this directory's `config/`. It accepts either an absolute path or a path relative to `phase-10/`. For example, use `--config config` to identify a folder. The help example `--config RAN2` looks for `phase-10/RAN2` and fails with `Config 디렉토리 없음` (configuration directory not found) when that directory is absent.

## Documentation and script layout

The tree below shows the default configuration. The state file path cited for earlier measurements is its historical location. See [Configuration and state](step2_config-system.md) for current state paths and the rules for external configuration paths.

```
docs/tsg/RAN/formal/RAN2/phase-10/
├── README.md                              # This overview
├── design-spec/
│   └── new_meeting_update.md              # Phase 10 Spec
├── step1_data-collection.md               # Step 1: Collect meeting files
├── step2_config-system.md                 # Step 2: Configuration and state
├── step3_change-detector.md               # Step 3: Detect new meetings
├── step4_meeting-pipeline.md              # Step 4: Tasks 1–4 pipeline
└── step5_orchestrator-validation.md       # Step 5: Orchestration and validation

scripts/tsg/RAN/formal/RAN2/phase-10/
├── config/
│   └── pipeline_config.json               # Configuration (Spec §2.1)
├── core/
│   ├── config_loader.py                   # Read and write configuration and state
│   ├── change_detector.py                 # Scan FTP for new meetings (Spec §2.3)
│   └── minutes_recognizer.py              # Shared Chair's report classification
├── data-collection/
│   ├── 01_download_meeting.py             # FTP download
│   ├── 02_extract_meeting.py              # Extract archives
│   └── 03_transform_meeting.py            # Convert DOC/PPT to DOCX/PPTX (LibreOffice)
├── pipelines/
│   └── meeting_pipeline.py                # Entry point, Tasks 1–4 (Spec §3)
└── validation/
    ├── pre_check.py                       # V-1 connection check (Spec §4.1)
    └── post_validate.py                   # Post-validation CQs (Spec §5.3)

logs/tsg/RAN/formal/RAN2/phase-10/
├── incremental_state.json                 # Processing state (Spec §2.2, do not edit)
└── update_history.json                    # Run history
```

## Relationship to the ontology

This phase uses the classes from Phases 1, 2, and 6 without adding any new classes or `classType` values.

- **Ontology schema**. `ontology/schema/tdoc-ontology.ttl` contains RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, and ConformanceTest.
- **Feature catalog**. `ontology/config/feature_catalog.yaml` lists 22 shared features with `validation_status: source_grounded`. Source hashes, locations, and citations for definitions and relationships are in `ontology/config/feature_grounding_assertions.json`.
- **Domain synonym dictionaries**. The shared `ontology/config/domain_synonyms_base.json` and the RAN2 `ontology/config/tsg/RAN/formal/RAN2/domain_synonyms.json` both list 36 capability aliases and all 12 core terms. The check used `scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json`.
- **Flywheel procedure**. See `docs/capability/answer/flywheel/process/flywheel-process.md`.
- **Audit tools**. See `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, and `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`.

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

## Execution behavior confirmed in review

Scenarios A and C record completion and a successful history entry after every task and CQ passes. CQ failures and validation errors record `partial` and return exit code 1. Scenario C now exits with code 1 on processing failure and code 3 when waiting for upstream publication. `--validate-only --dry-run` runs read-only checks without creating a report or log directory.

State and history are serialized to temporary files before replacing the old files. The TDoc list cache reloads a file when its contents change. The input copy step prepares the parent directories it needs. The report scan considers `Report/` and `Reports/` at the same priority.

The Spec sets Task 1 as the only prerequisite for Task 4, while the implementation requires Tasks 1 and 2. Spec §3.0 describes independent execution, while §5.5 specifies a stop if Task 3 fails. This review left the behavior unchanged. Omit `--auto` when providing a meeting ID. The current CLI rejects `--auto` in combination with a meeting ID, `--task`, or `--validate-only`.

The prior review passed 39 regression tests, two listing tests, and all 120 shared vector-space checks using temporary materials and test clients. It did not run live downloads, conversion, graph or vector loading, or CQs.
