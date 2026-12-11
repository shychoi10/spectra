# RAN4 Phase 10 — Update the databases with new meetings

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-10/README.md)

## Overview

Use this entry point to add a new RAN4 meeting to the Neo4j graph and Qdrant vector database. Instead of running Phase 0 (collection), Phase 1 (TDoc graph), Phase 2 (resolution graph), and Phase 6 (TDoc vector database) by hand, use `meeting_pipeline.py` to run them in order.

This phase calls existing scripts to process one meeting. It does not introduce new classes or collections.

## Goals

- Use one command to discover a new meeting on the FTP server, download and convert its files, and load the graph and vector databases.
- Record completed meetings in `incremental_state.json` to avoid adding the same meeting twice.
- Run post-validation competency questions (CQs) for the selected meeting to check the loaded data.

## Processing tasks (1–4)

| Task | Purpose | Scripts called | Prerequisites |
|---|---|---|---|
| 1. Collect | Download the meeting folder, unpack files, convert DOC and PPT to DOCX and PPTX, and prepare inputs for later tasks. | `data-collection/01_download_meeting.py`, `02_extract_meeting.py`, and `03_transform_meeting.py` | None |
| 2. TDoc graph | Normalize company names. Generate JSON-LD for reference classes and TDoc instances, run SHACL, and load Neo4j after validation passes. | Phase 1 `jsonld/01_company_normalization.py`, `02_reference_classes.py`, `03_tdoc_instances.py`, shared `validate_formal_shacl.py --wg RAN4 --phase 1`, Phase 1 `neo4j/01_load_kg.py` | 1 |
| 3. Resolution graph | Parse only the selected chair’s report and load agreements, conclusions, working assumptions, tables, figures, and charts to Neo4j. | Phase 2 `report-parser/01_parse_all.py --meetings` and `neo4j/01_load_decisions.py` | 1, 2 |
| 4. TDoc vector database | Parse the meeting TDocs, enrich figures and equations, update chunks, rechunk, and load `ran4_tdoc_chunks`. | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {FTP folder} --resume --wg RAN4` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` in order with `--meeting {parsed folder} --resume --wg RAN4` → `07_rechunk_all.py --meeting {parsed folder} --wg RAN4` → `qdrant/02_load_qdrant.py --resume --meetings {parsed folder} --collection ran4_tdoc_chunks --wg RAN4` | 1, 2 |

Task 3 handling for RAN4:

- The RAN4 parser reparses the selected meeting and replaces that meeting’s entries in six JSON-LD files under `ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/`: the three resolution types, `tables.jsonld`, `figures.jsonld`, and `charts.jsonld`. RAN4 does not have the optional `ontology/01_generate_jsonld.py`, `02_load_roles.py`, or `03_load_embedded.py` scripts.
- The loader removes resolution, Table, Figure, and Chart nodes absent from the JSON-LD. Other meetings are preserved only if their entries are all still present in the existing JSON-LD. This review did not verify that the current DB matches the full input dataset.
- The loader creates relationships from resolutions to meetings (`MADE_AT`), agenda items (`RESOLUTION_BELONGS_TO`), TDocs (`REFERENCES`), and tables, figures, or charts (`HAS_TABLE`, `HAS_FIGURE`, `HAS_CHART`), and from tables, figures, and charts to the meeting (`CONTAINED_IN`). It does not create Moderator summaries (Summary) or SessionNotes.

Task 4 calls the Phase 6 enrichment scripts `04`–`07` after step 03 and before loading. They extract figures and equations, update chunks, and rechunk. The `--meeting` values in steps 04–07 and `--meetings` values for the loader are actual parsed output directory names under `vectordb/parsed/tdocs/RAN4/`, and steps 04–07 run for each matching name. If none exists, Task 4 fails. See the [pipeline guide](step4_meeting-pipeline.md) for task ordering and why it matters. Meetings processed before those enrichment steps were added have no outputs from those steps (see Known limitations).

## Run modes

| Scenario | Command | Behavior |
|---|---|---|
| A | `meeting_pipeline RAN4#120` | Process the selected meeting through Tasks 1–4 and mark it complete after it passes post-validation. |
| B | `meeting_pipeline RAN4#120 --task 3` | Rerun only the selected task. Prerequisite tasks must be complete in the state file. |
| C | `meeting_pipeline --auto` | Look for FTP meetings that the state file does not list as processed, then process them oldest first using scenario A. Stop after the first failure. |
| Validation only | `meeting_pipeline RAN4#120 --validate-only` | Run post-validation without running tasks and write `validation_{meeting}.json`. |
| Dry run | `--dry-run` | Show what would run without downloading files or writing data. |

Scenario C selects FTP meeting folders within the configured range that are absent from `processed_meetings`. It checks the chair’s report under each folder’s `Report/` with `core/minutes_recognizer.py`. A final report or a published report named with a TDoc ID is `COMPLETE`. A draft alone is `DRAFT`. An empty folder or one containing only files known to be something other than minutes is `NOT_READY`. A file with an unrecognized name is `UNRECOGNIZED`. Failure to list the meeting, the report folder, or a subfolder one level below it is `ERROR`. Only `COMPLETE` meetings are processed. An `ERROR` stops the run with exit code 1. The other states are logged and skipped.

RAN4 meeting folders have several bis and e-meeting forms: `TSGR4_78Bis`, `TSGR4_94_eBis`, `TSGR4_98bis_e`, `TSGR4_101-bis-e`, `TSGR4_104bis-e`, and `TSGR4_108bis`, plus e-meeting names such as `TSGR4_94_e` and `TSGR4_99-e`. Three meetings have two original folders under `source/`: `TSGR4_94` and `TSGR4_94_e`, `TSGR4_94Bis` and `TSGR4_94_eBis`, and `TSGR4_95` and `TSGR4_95_e`. Only the `_e` names are present under `derived/`. When two folders normalize to the same meeting, scenario C picks the one with the most file names in `Docs/` and logs any file names found only in the other folder. If either `Docs/` listing fails, it stops with code 1. Qdrant `meetingId` values also vary, for example `RAN4#78Bis`, `RAN4#94bis-e`, `RAN4#101-bis-e`, and `RAN4#108bis`. The pipeline uses the normalized identifier, such as `RAN4#117`, to determine whether a meeting is already processed.

## Completion and retries

Scenarios A and C run Tasks 1–4 and then the CQs. They record completion only when at least one CQ result exists, every CQ passes, the result file is saved, and the validator has closed. A CQ failure or error leaves a `partial` record in the execution history and returns exit code 1. Task-level completion is preserved, and the next automatic detection may select the meeting again.

When starting a new attempt, the runner clears the meeting’s previous full-completion flag. It reads per-meeting statuses such as `in_progress`, `failed`, and `not_ready`. If the same meeting has records under an old alias and the canonical ID, the canonical record wins. A standalone task does not mark the entire meeting complete.

If automatic detection cannot list the FTP root, report folders or their subfolders, or the `Docs/` folder in a duplicate meeting directory, it prints the reason and exits with code 1. A successful but empty listing or an unpublished report means no meeting is ready. After restoring the connection, repeat the same command.

The 14 synthetic regression checks in `scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py` covered completion, errors, and retries for RAN1 through RAN5. The tests use temporary files, mock tasks, and mock validators.

## Preflight checks (V-0–V-4)

Scenarios A, B, and C call `validate()` in `pipelines/meeting_pipeline.py` before running tasks.

| Check | Validates |
|---|---|
| V-0 | Configured database targets must match the actual targets of downstream loaders. See the [configuration and state guide](step2_config-system.md) for target rules and setup. |
| V-1 | Confirm connectivity to Neo4j (`bolt://localhost:7690`) and Qdrant (6333) with `validation/pre_check.py`. Skip this check during `--dry-run`. |
| V-2 | Check that the number is in range (#78–#120). |
| V-3 | Check that scenario B prerequisite tasks are complete (`validate_task`). |
| V-4 | Only when Task 4 runs, use `check_embedding_space` in `validation/pre_check.py` to verify that the actual vector dimension of `ran4_tdoc_chunks` matches the registered encoder dimension in `scripts/common/common/embedding_registry.py`. Stop for an absent declaration, a mismatch, or an unreachable Qdrant. If the collection does not exist, log that fact and let the check pass. |

**V-4 reads the collection, not the state file.** The old check compared `embedding_model_version` (`openai/text-embedding-3-small`) in the state with the configured model (`BAAI/bge-m3`). It only updated state after Task 4, but Task 4 could not run unless V-4 passed. This meant a single mismatch could stop all three scenarios before running a task. The state field did not prove which encoder actually populated the collection. V-4 now reads the vector dimension directly using `GET /collections/ran4_tdoc_chunks` and compares it to the declared encoder dimension for that collection in `scripts/common/common/embedding_registry.py`. An earlier check measured 1024 dimensions, matching `bge-m3`. Matching dimensions alone do not prove identical models (see Known limitations). The GET in `--dry-run` is read-only, but the dry run for Task 4 will still stop if Qdrant is off. `RAN4#119 --dry-run` previously returned exit code 0, and the state and history stayed unchanged. `--validate-only` does not call `validate()`.

- The Task 4 loader (Phase 6 `qdrant/02_load_qdrant.py`) selects its encoder from the same declaration. Phase 10 passes `--collection ran4_tdoc_chunks` from `qdrant.collections.tdoc_chunks`, so the loader targets the same collection V-4 checks.
- Phase 10 no longer reads or writes `embedding_model_version` as state. It drops the field on load and omits it when saving again. Earlier records still contained this field.
- The model, vector dimension, and batch configuration come from the collection declaration in the central embedding registry. An `embedding` block in the Phase 10/11 configuration fails validation.
- Spec §4.1 defines a V-4 failure as a refusal when Task 4 is selected (case E-4).

## Recorded state and earlier measurements

The graph, per-meeting point counts, and parse tree figures below come from earlier measurements and were not measured again during the direct review. The review did recheck the state, execution history totals, and collection point count and dimension. The earlier measurements came from `scripts/tsg/RAN/formal/RAN4/phase-10/config/incremental_state.json`, the 136 entries in `logs/tsg/RAN/formal/RAN4/phase-10/update_history.json`, `meetingId` values in Qdrant’s `ran4_tdoc_chunks`, direct queries to RAN4 Neo4j (7690), and Phase 6 output at `vectordb/parsed/tdocs/RAN4/`.

| Item | Value |
|---|---|
| Meetings recorded complete (`processed_meetings`) | One, #117. It was added manually as noted in `_reset_note`, rather than after a completed scenario A run (see Other records). |
| Per-meeting progress (`meeting_details`) | 42 entries, 30 `in_progress` and 12 `failed`. |
| Total points in `ran4_tdoc_chunks` | 681,378 (1024 dimensions, cosine). 61 `meetingId` values (#78–#119). |
| Run history | 136 entries (135 scenario B and one scenario A). 122 succeeded, 13 failed, and one was `partial`. There were 63 runs of Task 1, 35 of Task 3, 23 of Task 2, 14 of Task 4, and one of Tasks 1–3. |
| Post-validation CQ runs | All 136 history entries show `cq_result: N/A`. The log directory contains no `validation_*.json`. |

### Records of new-meeting processing

Meetings #118, #118bis, and #119 completed Tasks 1–4 individually under scenario B. Since they did not use scenario A, they stayed `in_progress`, were not entered in `processed_meetings`, and did not undergo post-validation.

| Meeting | Task 1 files (downloaded → converted tree) | Task 4 points loaded | Task 4 duration | Qdrant points at review | Parsed TDocs | Chunks per TDoc |
|---|---|---|---|---|---|---|
| #118 | 3,685 → 3,693 | 12,213 (12,215 inputs less two empty chunks) | 598 s | 12,213 | 2,511 | 4.9 |
| #118bis | 4,690 → 4,698 | 8,791 (8,793 inputs less two empty chunks) | 227 s | 8,791 | 1,615 | 5.4 |
| #119 | 60,062 → 60,086 | 11,339 (11,340 inputs less one empty chunk) | 417 s | 11,339 | 2,338 | 4.8 |

Task 2 took about 243–251 seconds per meeting, and Task 3 took 19–30 seconds. Meeting #119 had many JSON files in `Docs/`, with 57,527 JSON files and 2,368 DOCX files in the derived directory. Chunks per TDoc are within the range observed for nearby meetings (#116: 4.5, #116bis: 5.5, #117: 5.3). The graph connected 2,699 TDocs for #118, 1,952 for #118bis, and 2,463 for #119 using `PRESENTED_AT`.

All three meetings had zero resolution, table, figure, and chart nodes in the graph. As explained in the Phase 2 README, the chair’s reports used `Decision:` lines only, which the RAN4 parser does not read. The report files themselves were present: `R4-2603201_MeetingReport_RAN4#118.docx`, `R4-2605201_Meeting Report_RAN4#118-bis.docx`, and `R4-2610001_Meeting Report_RAN4#119.docx`.

### Other records

- **#117**: The state shows `failed` (Task 4 subprocess failure) with Tasks 1–4 listed as complete. `_reset_note` says a `--validate-only` run passed 11 of 13 checks (K3 found zero resolutions and V3 found three cases), and the meeting was manually marked complete to satisfy the Phase 11 V-4 prerequisite. The validation file is absent. The history includes one partial scenario A run of Tasks 1–3 (only Task 1 metrics remain), one Task 4 failure in 0 seconds, two Task 4 successes in 1 second each without load metrics, and one Task 1 rerun. It does not establish which run inserted the 14,163 Qdrant points for #117.
- **11 meetings still marked `failed`**: #108, #109, #110, #110bis, #111, #112, #112bis, #113, #114, #114bis, and #116 had a Task 1 failure (#116 failed twice) and then a successful Task 1 rerun. `complete_task` does not change the meeting status, and only scenario A’s `complete_meeting` sets it to `completed`.
- **Historical meeting reruns**: Of the 42 meetings in the state file, 22 ran only Task 1 and eight ran Tasks 1–3 (#94, #100, #101, #101bis, #102, #106, #107, #108bis). Meetings #86, #88, #90, #91, #103, #104, #104bis, and #105 ran Tasks 1–4. Task 4 skipped most points as present. It added zero points for #86, #103, #104, #104bis, and #105, 66 for #88, 101 for #90, and 233 for #91.
- **Per-run logs**: No per-run `{date}_{meeting}/pipeline.log` directories remained. The log directory is excluded from Git.
- **`aria2c_download_TSGR4_116.notfound.txt`**: `01_download_meeting.py` recorded the URLs of 16 files listed in FTP for #116 that the server did not provide (404).

The historical graph counts and CQ expectations below are separate from current verification results.

## CQ post-validation

`validation/post_validate.py` runs graph and vector database checks against one meeting. Spec §5.3 defines 13 CQs for RAN4.

| ID | What it checks |
|---|---|
| CQ-K1 | Presence of the Meeting node. |
| CQ-K2 | TDoc count. |
| CQ-K2a | Other Phase 1 nodes (Company, Contact, WorkItem, AgendaItem, Release, Spec). |
| CQ-K3 | Resolution count. |
| CQ-K3a | Summary and SessionNotes (neither is generated in RAN4). |
| CQ-K3b | Embedded Figure, Table, and Chart content. |
| CQ-K4 | TDoc-to-Meeting relationship integrity. |
| CQ-K5 | No duplicate TDocs. |
| CQ-K6 | No duplicate resolutions. |
| CQ-V1 | Vector database point count. |
| CQ-V2 | Integrity of required metadata. |
| CQ-V3 | Graph-to-vector joins via `tdocNumber`. Vector-only TDocs must be zero, and graph-only TDocs need an explanation. |
| CQ-V4 | No duplicate vector points. |

- CQ-K2 passes if there is at least one TDoc. Spec §5.3 calls for comparing the count with the number parsed by Task 1.
- CQ-K2a omits WorkingGroup. Spec §5.3 include it.
- CQ-K3a and K3b pass if the query returns a result, even a zero count, and fail if it returns nothing. They record counts without comparing them with expected parser output.
- CQ-K3 passes without checking the resolution count if the Meeting node marks the chair’s report as a draft (`_chairman_report_status = "draft"`). In the earlier RAN4 graph, #115, #116, #116bis, and #117 had that flag while #118, #118bis, and #119 did not. Checking these last three against those earlier values would fail CQ-K3 because they had zero resolutions.

## Configuration

`scripts/tsg/RAN/formal/RAN4/phase-10/config/pipeline_config.json`

| Item | Value |
|---|---|
| Meeting range | #78–#120 |
| FTP folder | `WG4_Radio/` |
| Neo4j | `bolt://localhost:7690` |
| Qdrant collections | `ran4_tdoc_chunks` for Task 4. Phase 11 uses `ran4_ts_sections`, `ran4_cr_chunks`, and `ran4_tr_sections`. |
| Embedding declaration | The central registry specifies `BAAI/bge-m3` and 1024 dimensions. Batch size follows the loader’s contract. |
| Original and derived data | `data/corpus/tsg/RAN/formal/meetings/RAN4/` (`source/` and `derived/`) |
| Logs | `logs/tsg/RAN/formal/RAN4/phase-10/` |

The same file includes a Phase 11 configuration block. Neither the original nor the derived directory included a #120 folder.

## Known limitations

1. **V-4 compares dimensions only.** A collection with a different encoder of the same dimension can pass. Model consistency within this pipeline relies on the loader and V-4 selecting the encoder from the same declaration (see Preflight checks).
2. **A Task 3 failure prevents Task 4 from running.** `run_all` stops on any Task 1–3 failure. This matches the Spec §3.0 design decision to stop on a Task 3 failure.
3. **Older meetings may have no outputs from the enhancement stages.** Task 4 now runs steps 04–07 between parsing (03) and loading. The earlier path ran only 03 and the loader. The earlier records include Task 4 for #118, #118bis, and #119. Their parse outputs show none of the 04–07 markers (`image_count` in the figure index, `enhanced` in `equations.json`, and `enhanced_version` 2.0 or `chunk_version` 3.0 in `chunks.json`), and have no figure files. Across 6,464 TDocs for these meetings, 1,262 have `figures/index.json` (4,176 figure entries) and 1,229 have `equations.json`. Phase 10 did not run Task 4 for #116 or #116bis, yet all 3,119 and 1,795 of their TDocs respectively have those two files with `image_count` and `enhanced`, but no `enhanced_version` 2.0 or `chunk_version` 3.0. Figure file paths are present for 6,049 of 6,230 entries and 2,658 of 2,737. The number of documents with output files alone is insufficient to verify enrichment. Current step 03 writes figure and equation results both for documents where it detects them and for documents with an existing index or equation file. It replaces an existing output with an empty list if it finds nothing. In a new Task 4 run for these meetings, 03 with `--resume` would skip documents that already have `chunks.json`, leaving older figure indexes with empty link fields. Step 04 reports `stale_03_index` if its newly generated index differs from 03’s index, and aborts the task with exit code 1 if any document hits the error. Running 07 for an already loaded meeting may also put existing Qdrant points out of sync with `chunks.json` (see the warning in the [pipeline guide](step4_meeting-pipeline.md)). Both outcomes are conclusions from reading the code, not from rerunning these meetings.
4. **Single-task runs do not record full meeting completion.** Earlier records for #117 show a completed list entry and a failed detailed status. Current scenario C honors the detailed failure and includes #117 as a candidate to reprocess. It reprocesses meetings with `COMPLETE` chair’s reports in chronological order.
5. **Three checks do not validate expected counts.** CQ-K2 requires at least one TDoc, and CQ-K3a and K3b pass if they return a result regardless of the counts. The RAN4 loader does not create Summary or SessionNotes, so CQ-K3a always reports zero.
6. **Some Spec details differ from the current code or configuration**
   - The Phase 2 v2 figures in §3.3 (28 Figures, 13 Charts, 1,388 Tables) and the Phase 2 README figures (1,481 Tables, 32 Figures, and 13 Charts) reflect different checks.
   - See CQ post-validation above for §5.3 CQ-K2 and K2a.
   - The RAN4 Spec does not have Appendix A (the verification table).

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-10

# Scenario A: process one meeting through Tasks 1–4
python3 -m pipelines.meeting_pipeline RAN4#120

# Scenario B: rerun a single task
python3 -m pipelines.meeting_pipeline RAN4#120 --task 3

# Scenario C: detect new meetings on FTP and process them in order
python3 -m pipelines.meeting_pipeline --auto

# Post-validation only
python3 -m pipelines.meeting_pipeline RAN4#120 --validate-only

# Show planned work without downloading or writing data
python3 -m pipelines.meeting_pipeline RAN4#120 --dry-run
```

Without `--config`, the command looks in `config/` in this directory. The `--config` value is resolved relative to `phase-10/`. To select a different folder, supply its relative path as in `--config config`. Supplying the WG name as in the earlier help example searches for a directory with that name under `phase-10/` and ends with `Config 디렉토리 없음` (configuration directory does not exist) if that folder is absent.

## Documentation and scripts

The tree below uses the default configuration. The historic state file paths are the locations used for those measurements. For current state paths and rules for external configuration, see the [configuration and state guide](step2_config-system.md).

```
docs/tsg/RAN/formal/RAN4/phase-10/
├── README.md                              # This page
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # Task 1: collection scripts
├── step2_config-system.md                 # Task 2: configuration and state
├── step3_change-detector.md               # Task 3: new-meeting detection
├── step4_meeting-pipeline.md              # Task 4: pipeline for Tasks 1–4
└── step5_orchestrator-validation.md       # Task 5: orchestration and validation

scripts/tsg/RAN/formal/RAN4/phase-10/
├── config/
│   └── pipeline_config.json               # Configuration (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # Read and write configuration and state
│   ├── change_detector.py                 # Detect new meetings on FTP (Spec §2.3)
│   └── minutes_recognizer.py              # Shared chair’s report recognizer
├── data-collection/
│   ├── 01_download_meeting.py             # Download from FTP
│   ├── 02_extract_meeting.py              # Extract archives
│   └── 03_transform_meeting.py            # Convert DOC and PPT to DOCX and PPTX with LibreOffice
├── pipelines/
│   ├── __init__.py
│   └── meeting_pipeline.py                # Entrypoint for Tasks 1–4 (Spec §3)
└── validation/
    ├── __init__.py
    ├── pre_check.py                       # V-1 connectivity check (Spec §4.1)
    └── post_validate.py                   # Post-validation CQs (Spec §5.3)

logs/tsg/RAN/formal/RAN4/phase-10/
├── incremental_state.json                 # Processing state (Spec §2.2, do not edit directly)
├── update_history.json                    # Run history
└── aria2c_download_TSGR4_116.notfound.txt # Files that the server did not provide for #116
```

## Relationship to ontology extension

This phase does not add classes or classType values. It uses the loader targets of Phases 1, 2, and 6.

- **Ontology schema**: `ontology/schema/tdoc-ontology.ttl`, covering such classes as RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, and ConformanceTest.
- **Feature catalog**: `ontology/config/feature_catalog.yaml` (22 shared Features, `validation_status: source_grounded`). `ontology/config/feature_grounding_assertions.json` records the source hash, location, and excerpt for each definition and relationship.
- **Domain synonyms**: `ontology/config/domain_synonyms_base.json` and the RAN4 dictionary `ontology/config/tsg/RAN/formal/RAN4/domain_synonyms.json`. Both declare 36 capability aliases and cover all 12 core terms, verified with `scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json`.
- **Flywheel procedure**: `docs/capability/answer/flywheel/process/flywheel-process.md`.
- **Audit tools**: `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, and `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`.

## Related documentation

- [Phase 10 Spec](design-spec/new_meeting_update.md)
- Task guides: [Collection](step1_data-collection.md), [Configuration](step2_config-system.md), [New-meeting detection](step3_change-detector.md), [Meeting pipeline](step4_meeting-pipeline.md), and [Orchestration and validation](step5_orchestrator-validation.md).

### Other phases

- [Phase 0: Data Collection and Preparation](../phase-0/README.md) — Task 1 performs the same work for a single meeting.
- [Phase 1: Knowledge Graph Construction](../phase-1/README.md) — Called by Task 2.
- [Phase 2: Resolution Ontology](../phase-2/README.md) — Called by Task 3.
- [Phase 3: TS Structure Ontology](../phase-3/README.md)
- [Phase 4: CR Ontology Extension](../phase-4/README.md)
- [Phase 5: TR Ontology Construction](../phase-5/README.md)
- [Phase 6: Vector Database Construction](../phase-6/README.md) — Called by Task 4.
- [Phase 7: TS Section Vector Database Construction](../phase-7/README.md)
- [Phase 8: CR Vector Database Construction](../phase-8/README.md)
- [Phase 9: TR Section Vector Database Construction](../phase-9/README.md)
- [Phase 11: TS / TR / CR Update Pipeline](../phase-11/README.md)

## Notes from direct review

The original state file and run history were unchanged. The 39 execution and storage checks with temporary files and the two Report/Reports candidate checks passed. Pyflakes reported no Phase 10 diagnostics. The operational pipeline and Neo4j CQs did not run.

The rechecked state showed one processed meeting and 42 `meeting_details` records (12 failed and 30 in progress). Of the 136 history entries, 122 succeeded, 13 failed, and one was partial. Every CQ result was N/A. The collection GET returned 681,378 points, 680,704 indexed, green status, and 1024-dimensional cosine distance. Per-meeting point counts and Neo4j node counts were not queried again.

Omit `--auto` when selecting a meeting explicitly. The CLI rejects `--auto` combined with a meeting ID, `--task`, or `--validate-only`. Dry runs do not create a base log directory or store validation output. The caller sees exit code 1 for failed automatic runs and 3 for unpublished source material. The runner writes state and history to temporary files and replaces them upon completion. It creates the destination parent directory before promoting an input. Validation Cypher reads its results in a READ session through `execute_read`. CQ decision rules were unchanged.
