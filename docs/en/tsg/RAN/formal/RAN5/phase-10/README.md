# RAN5 Phase 10 — Update the databases with new meetings

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-10/README.md)

> Earlier review records: Detailed corpus, per-meeting points, Neo4j, and enhancement figures below come from previous reviews. A later review read the configuration, state, execution history, and existing validation results and checked Qdrant collection metadata only. It did not rerun Neo4j, CQs, FTP collection, or the operational pipeline. The Qdrant query returned 129,394 points, 127,744 indexed vectors, green status, and 1024 dimensions with cosine distance. State and history hashes matched before and after that check. Query your own installation to verify its present state.

## Overview

Use this entry point to add a new RAN5 meeting to the Neo4j graph and Qdrant vector database. Instead of running Phase 0 (collection), Phase 1 (TDoc graph), Phase 2 (resolution graph), and Phase 6 (TDoc vector database) by hand, use `meeting_pipeline.py` to run them in order.

This phase calls existing scripts to process one meeting. It does not introduce new classes or collections.

## Goals

- Use one command to discover a new meeting on the FTP server, download and convert its files, and load the graph and vector databases.
- Record completed meetings in `incremental_state.json` to avoid adding the same meeting twice.
- Run post-validation competency questions (CQs) for the selected meeting to check the loaded data.

## Processing tasks (1–4)

| Task | Purpose | Scripts called | Prerequisites |
|---|---|---|---|
| 1. Collect | Download the meeting folder, unpack files, convert DOC and PPT to DOCX and PPTX, and prepare inputs for later tasks. | `data-collection/01_download_meeting.py`, `02_extract_meeting.py`, and `03_transform_meeting.py` | None |
| 2. TDoc graph | Normalize company names. Generate JSON-LD for reference classes and TDoc instances, run SHACL, and load Neo4j after validation passes. | Phase 1 `jsonld/01_company_normalization.py`, `02_reference_classes.py`, `03_tdoc_instances.py`, shared `validate_formal_shacl.py --wg RAN5 --phase 1`, Phase 1 `neo4j/01_load_kg.py` | 1 |
| 3. Resolution graph | Parse only the selected chair’s report and load conclusions, tables, figures, and TDoc discussions to Neo4j. | Phase 2 `report-parser/01_parse_all.py --meetings` and `neo4j/01_load_decisions.py` | 1, 2 |
| 4. TDoc vector database | Parse the meeting TDocs, enrich figures and equations, update chunks, rechunk, and load `ran5_tdoc_chunks`. | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {FTP folder} --resume --wg RAN5` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` in order with `--meeting {parsed folder} --resume --wg RAN5` → `07_rechunk_all.py --meeting {parsed folder} --wg RAN5` → `qdrant/02_load_qdrant.py --resume --meetings {parsed folder} --collection ran5_tdoc_chunks --wg RAN5` | 1, 2 |

Task 3 handling for RAN5:

- The parser reparses only the selected chair’s report in `ontology/input/tsg/RAN/formal/meetings/RAN5/Final_Report/` and writes `ontology/output/tsg/RAN/formal/parsed_reports/RAN5/RAN5_{number}.json`. It then reads **every** parsed result in that directory to rebuild the four JSON-LD files in `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/`: `resolutions_conclusions.jsonld`, `discussions.jsonld`, `tables.jsonld`, and `figures.jsonld`. RAN5 does not have the optional `ontology/01_generate_jsonld.py`, `02_load_roles.py`, or `03_load_embedded.py` scripts.
- The loader creates `Resolution:Conclusion`, `Table`, and `Figure` nodes. It records discussion content in a TDoc’s `discussionText` property instead of creating a node. Its scope does not include Agreement, Working Assumption, Summary, SessionNotes, or Chart.
- The loader creates relationships from resolutions to meetings (`MADE_AT`), agenda items (`RESOLUTION_BELONGS_TO`), TDocs (`REFERENCES`, `ABOUT_TDOC`), and tables or figures (`HAS_TABLE`, `HAS_FIGURE`), and from tables and figures to meetings (`CONTAINED_IN`).
- The loader removes Conclusion, Table, and Figure nodes absent from JSON-LD across the whole graph. To preserve nodes for other meetings, keep their complete parsed reports. The difference from Spec §3.5, which requires limiting cleanup to the selected meeting or disabling it, remains an open decision. The earlier graph and JSON-LD comparison is recorded below.

Task 4 calls the Phase 6 enrichment scripts `04`–`07` after step 03 and before loading. They extract figures and equations, update chunks, and rechunk. The `--meeting` values in steps 04–07 and `--meetings` values for the loader are actual parsed output directory names under `vectordb/parsed/tdocs/RAN5/`, and steps 04–07 run for each matching name. If none exists, Task 4 fails. See the [pipeline guide](step4_meeting-pipeline.md) for task ordering and why it matters. Meetings processed before those enrichment steps were added have no outputs from those steps (see Known limitations).

## Run modes

| Scenario | Command | Behavior |
|---|---|---|
| A | `meeting_pipeline RAN5#112` | Process the selected meeting through Tasks 1–4 and mark it complete after it passes post-validation. |
| B | `meeting_pipeline RAN5#112 --task 3` | Rerun only the selected task. Prerequisite tasks must be complete in the state file. |
| C | `meeting_pipeline --auto` | Look for FTP meetings that the state file does not list as processed, then process them oldest first using scenario A. Stop after the first failure. |
| Validation only | `meeting_pipeline RAN5#112 --validate-only` | Run post-validation without running tasks and write `validation_{meeting}.json`. |
| Dry run | `--dry-run` | Show what would run without downloading files or writing data. |

Scenario C selects FTP meeting folders within the configured range that are absent from `processed_meetings`. It checks the chair’s report under each folder’s `Report/` with `core/minutes_recognizer.py`. A recognizable chair’s report is `COMPLETE`. An empty folder or one containing only files known to be something other than minutes is `NOT_READY`. A file with an unrecognized name is `UNRECOGNIZED`. Failure to list the meeting, the report folder, or a subfolder one level below it is `ERROR`. Only `COMPLETE` meetings are processed. An `ERROR` stops the run with exit code 1. The other states are logged and skipped.

RAN5 uses draft in filenames even for published chair’s reports, for example `draft_R5-264797_RAN5#112_meeting_report_1509.docx` for #112. The RAN5 recognizer therefore sets `DRAFT_IS_A_STATE = False` and classifies recognizable reports as `COMPLETE` even when draft appears in the name. For the 37 meetings under `derived/`, this classified 26 as `COMPLETE` (21 with draft in the name, and five without it: #84, #88, #108, #110, #111) and 11 as `NOT_READY` (#92, #94–#97, #99, #100, #102, #106, #107, #109).

RAN5 FTP folder names include host cities, from `TSGR5_76_Berlin` to `TSGR5_99_Incheon`, and use two underscores from #100, as in `TSGR5__100_Toulouse` and `TSGR5__112_Maastricht`. E-meetings #86–#96 use names such as `TSGR5_86_Electronic`. There are no bis meetings, and the 37 directory names in `source/` and `derived/` match. Qdrant `meetingId` values use forms such as `RAN5#86-e` only for #86–#96. Other meetings use forms such as `RAN5#112`. For e-meetings, the graph’s Meeting nodes use forms such as `RAN5#86-e` for `meetingNumber` and `RAN5#86` for `canonicalMeetingNumber`. The pipeline uses the normalized name, such as `RAN5#86`, when checking whether a meeting is already processed.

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
| V-1 | Confirm connectivity to Neo4j (`bolt://localhost:7691`) and Qdrant (6333) with `validation/pre_check.py`. Skip this check during `--dry-run`. |
| V-2 | Check the format (digits after `RAN5#`) and verify that the meeting number is in range (#76–#112). |
| V-3 | Check that scenario B prerequisite tasks are complete (`validate_task`). |
| V-4 | Only when Task 4 runs, use `check_embedding_space` in `validation/pre_check.py` to verify that the actual vector dimension of `ran5_tdoc_chunks` matches the registered encoder dimension in `scripts/common/common/embedding_registry.py`. Stop for an absent declaration, a mismatch, or an unreachable Qdrant. If the collection does not exist, log that fact and let the check pass. |

**V-4 reads the collection, not the state file.** The old check compared `embedding_model_version` (`openai/text-embedding-3-small`) in the state with the configured model (`BAAI/bge-m3`). It only updated state after Task 4, but Task 4 could not run unless V-4 passed. This meant a single mismatch could stop all three scenarios before running a task. The state field did not prove which encoder actually populated the collection. V-4 now reads the vector dimension directly using `GET /collections/ran5_tdoc_chunks` and compares it to the declared encoder dimension for that collection in `scripts/common/common/embedding_registry.py`. An earlier check measured 1024 dimensions, matching `bge-m3`. Matching dimensions alone do not prove identical models (see Known limitations). The GET in `--dry-run` is read-only, but the dry run for Task 4 will still stop if Qdrant is off. `RAN5#111 --dry-run` previously returned exit code 0. The later review did not run the operational CLI. `--validate-only` does not call `validate()`.

- The Task 4 loader (Phase 6 `qdrant/02_load_qdrant.py`) selects its encoder from the same declaration. Phase 10 passes `--collection ran5_tdoc_chunks` from `qdrant.collections.tdoc_chunks`, so the loader targets the same collection V-4 checks.
- Phase 10 no longer reads or writes `embedding_model_version` as state. It drops the field on load and omits it when saving again. Earlier records still contained this field.
- The model, vector dimension, and batch configuration come from the collection declaration in the central embedding registry. An `embedding` block in the Phase 10/11 configuration fails validation.
- Spec §4.1 defines a V-4 failure as a refusal when Task 4 is selected (case E-4).

## State, run history, and earlier review records

This review used the earlier state file `scripts/tsg/RAN/formal/RAN5/phase-10/config/incremental_state.json`, the 98 entries in `logs/tsg/RAN/formal/RAN5/phase-10/update_history.json`, and Qdrant collection metadata. The per-`meetingId` values, RAN5 Neo4j (7691) data, and details of Phase 6 output in `vectordb/parsed/tdocs/RAN5/` came from earlier checks.

| Item | Value |
|---|---|
| Meetings recorded complete (`processed_meetings`) | Zero. |
| Per-meeting progress (`meeting_details`) | 25 entries, 24 `in_progress` and one `failed` (#98). |
| Total points in `ran5_tdoc_chunks` | 129,394 points, 127,744 indexed vectors, green, 1024 dimensions, cosine. The earlier review found 37 `meetingId` values (#76–#112). |
| Run history | 98 entries, all scenario B. 97 succeeded and one failed. There were 45 runs of Task 3, 26 of Task 1, 25 of Task 2, and two of Task 4. |
| Post-validation CQ runs | All 98 history entries show `cq_result: N/A`. The only result file is `validation_RAN5_110.json` (see Other records). |

### Records of new-meeting processing

Meetings #111 and #112 ran tasks individually under scenario B. Since neither used scenario A, they stayed `in_progress`, were not entered in `processed_meetings`, and did not undergo post-validation.

| Meeting | Task 1 files | Task 2 and 3 durations | Task 4 | Qdrant points at review | Parsed TDocs | TDocs in graph (`PRESENTED_AT`) | Resolutions and tables in graph |
|---|---|---|---|---|---|---|---|
| #111 | 2,263 downloads → 2,295 derived files (32 newly converted, 1,657 already converted) | 95 s and 52 s | 668 s, loaded 5,142 points (5,142 input chunks) | 5,142 | 1,559 | 1,660 | Five resolutions, two tables |
| #112 | 1,873 derived files (9 s) | 102 s and 59 s | No run record | 5,693 | 1,517 | 1,642 | Two resolutions, one table |

Both the run history and state show only Tasks 1–3 for #112. Yet Qdrant held 5,693 points for #112, and the parsed output directory `vectordb/parsed/tdocs/RAN5/RAN5#112` (1,517 entries) was created about 13 minutes after Task 3’s record. The records do not show what loaded the points.

### Other records

- **#98**: The state shows `failed` (Task 2 subprocess failure) with Tasks 1–4 listed as complete. The history records one Task 2 failure and a successful rerun. `complete_task` does not change the meeting status, and only scenario A’s `complete_meeting` sets it to `completed`. Task 4 added 438 points and skipped 3,922 already present (4,363 input chunks less three empty chunks).
- **Historical meeting reruns**: History covers 25 meetings (#76–#83, #85–#91, #93, #98, #101, #103–#105, #108, #110, #111, #112). This is the set of 26 `COMPLETE` meetings from the recognizer except #84. There is no recorded reason for omitting #84. The state listed only Task 1 for #88, Tasks 1–4 for #98 and #111, and Tasks 1–3 for the other 22. Older meetings mostly ran Tasks 1, 2, and 3 in sequence twice. Task 1 took 1,171–8,417 seconds for #76–#89 and 7–10 seconds from #90 onward.
- **Points unaccounted for in Phase 10 history**: The last Task 4 run for #98 recorded a collection total of 118,457 points, versus 129,394 at the later review. None of the 10,937 additional points, which include 5,693 for #112, is linked to a Phase 10 execution record. For example, the later Qdrant check reported 4,960 points for #110, while the validation file below records 4,928.
- **Earlier comparison of the graph with Phase 2 JSON-LD**: The graph held 91 Conclusions and `resolutions_conclusions.jsonld` held 87. Seven were present in the graph only (one each for #79, #80, #84, #104, #105, #109, #112) and three in JSON-LD only (two for #78 and one for #87). Both counts for tables were 52. If the difference persists, the next Task 3 load can delete graph-only nodes. The later review did not remeasure the difference.
- **#110 validation result (`validation_RAN5_110.json`)**: All 13 CQs passed before the recorded Tasks 1–3 rerun for #110. Counts were 1,540 TDocs, 53 Companies, 74 Contacts, 142 WorkItems, 325 AgendaItems, four Releases, 41 Specs, one resolution, one table, and 4,928 points (none with missing required metadata and no duplicates). CQ-V3 counted 1,540 TDocs in the graph and 1,417 in the vector database, with zero in the vector database only and 123 in the graph only. Reasons for the 123 were 40 files absent from `Docs/`, 78 never uploaded in a readable DOCX or DOCM format, four successfully parsed with no body text, and one too large for the parser timeout (R5-260010, 24,808 paragraphs and 4,308 tables). The first run after changing this check failed because eight of 130 graph-only records had no reason. Seven (R5-260359, R5-260360, R5-260968, R5-260982, R5-261588, R5-261613, R5-261614) had DOCX files and were missing their parse results. Reparsing and loading increased the point count from 3,159 to 4,928. The seven files accounted for exactly that increase of 1,769 points in the later check. R5-260010 remained.
- **Per-run logs**: No per-run `{date}_{meeting}/pipeline.log` directories remained. The log directory is excluded from Git.
- **`aria2c_download_TSGR5_80_Gothenburg.notfound.txt` and `aria2c_download_TSGR5_82_Athens.notfound.txt`**: `01_download_meeting.py` records files listed in FTP but not served for #80 and #82. Both files contain just `Docs/the_xlsx_list_is_not_up_to_date`.

## CQ post-validation

`validation/post_validate.py` runs graph and vector database checks against one meeting. Spec §5.3 defines 13 CQs for RAN5.

| ID | What it checks |
|---|---|
| CQ-K1 | Presence of the Meeting node. |
| CQ-K2 | TDoc count. |
| CQ-K2a | Other Phase 1 nodes (Company, Contact, WorkItem, AgendaItem, Release, Spec). |
| CQ-K3 | Resolution count. |
| CQ-K3a | Summary and SessionNotes (neither is generated in RAN5). |
| CQ-K3b | Embedded report content. RAN5 loads Table and Figure. |
| CQ-K4 | TDoc-to-Meeting relationship integrity. |
| CQ-K5 | No duplicate TDocs. |
| CQ-K6 | No duplicate resolutions. |
| CQ-V1 | Vector database point count. |
| CQ-V2 | Integrity of required metadata. |
| CQ-V3 | Graph-to-vector joins via `tdocNumber`. Vector-only TDocs must be zero, and graph-only TDocs need an explanation. |
| CQ-V4 | No duplicate vector points. |

- CQ-K2 passes if there is at least one TDoc. Spec §5.3 calls for comparing the count with the number parsed by Task 1.
- CQ-K2a omits WorkingGroup. The code description and Spec §5.3 include it.
- CQ-K3a and K3b pass if the query returns a result, even a zero count, and fail if it returns nothing. They record counts without comparing them with expected parser output.
- CQ-V3 checks both directions. The earlier check looked only for vector-only TDocs and passed despite 130 graph-only TDocs (1,540 in the graph, 1,410 in the vector database, as recorded in Spec Appendix A). The current check requires a reason for every graph-only TDoc, and reads it from the actual contents of the meeting folder rather than the manifest. A present `.doc` without a converted output is counted as `미변환(DRM 포장)` (DRM-wrapped), `미변환(변환 실패)` (conversion failed), or `미변환(0바이트)` (zero bytes). `파서범위밖` (outside parser scope) is reserved for files never uploaded in a readable format (Spec §1.3). If a file exactly matches one with another TDoc number in the same meeting and the parser excludes it as a copy, it is counted as `남의문서사본` (copy of another TDoc). All 78 such out-of-scope cases for #110 were categorized as `파서범위밖`.
- CQ-K3 passes without checking the resolution count if the Meeting node marks the chair’s report as a draft (`_chairman_report_status = "draft"`). No RAN5 Meeting node had that flag in the earlier graph. Meetings #91, #92, #95, #97, #98, #99, and #100 had zero resolutions, so they would fail CQ-K3 with those values. Only #91 and #98 of these appear in Phase 10 history.

## Configuration

`scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json`

| Item | Value |
|---|---|
| Meeting range | #76–#112 |
| FTP folder | `WG5_Test_ex-T1/` |
| Neo4j | `bolt://localhost:7691` |
| Qdrant collections | `ran5_tdoc_chunks` for Task 4. Phase 11 uses `ran5_ts_sections`, `ran5_cr_chunks`, and `ran5_tr_sections`. |
| Embedding declaration | The central registry specifies `BAAI/bge-m3` and 1024 dimensions. Batch size follows the loader’s contract. |
| Original and derived data | `data/corpus/tsg/RAN/formal/meetings/RAN5/` (`source/` and `derived/`) |
| Logs | `logs/tsg/RAN/formal/RAN5/phase-10/` |

The same file includes a Phase 11 configuration block. When expanding the range, check both the configuration and the selected meeting’s original and derived inputs.

## Known limitations

1. **V-4 compares dimensions only.** A collection with a different encoder of the same dimension can pass. Model consistency within this pipeline relies on the loader and V-4 selecting the encoder from the same declaration (see Preflight checks).
2. **A Task 3 failure prevents Task 4 from running.** `run_all` stops on any Task 1–3 failure. This matches the Spec §3.0 design decision to stop on a Task 3 failure.
3. **Older meetings may have no outputs from the enhancement stages.** Task 4 now runs steps 04–07 between parsing (03) and loading. The earlier path ran only 03 and the loader. The parse outputs for #111 and #112 contain none of the 04–07 markers (`image_count` in the figure index, `enhanced` in `equations.json`, and `enhanced_version` 2.0 or `chunk_version` 3.0 in `chunks.json`), and have no figure files. For #111, `figures/index.json` exists for 56 of 1,559 TDocs. For #112, it exists for 53 of 1,517. Each meeting has 128 figure entries. There are 163 `equations.json` files for #111 and 136 for #112. Phase 10 recorded Task 4 for #111 and #98, and Tasks 1–3 only for #112. While #98 has a Task 4 record, 1,822 of its 1,883 TDocs have `chunk_version` 3.0. Meeting #109 has no Phase 10 record and only seven of 1,287 documents with `image_count` and `enhanced`, and none with `enhanced_version` 2.0 or `chunk_version` 3.0. The presence or absence of these markers does not uniquely establish what Task 4 did. The number of documents with output files alone is insufficient to verify enrichment. Current step 03 writes figure and equation results both for documents where it detects them and for documents with an existing index or equation file. It replaces an existing output with an empty list if it finds nothing. In a new Task 4 run for these meetings, 03 with `--resume` would skip documents that already have `chunks.json`, leaving older figure indexes with empty link fields. Step 04 reports `stale_03_index` if its newly generated index differs from 03’s index, and aborts the task with exit code 1 if any document hits the error. Running 07 for an already loaded meeting may also put existing Qdrant points out of sync with `chunks.json` (see the warning in the [pipeline guide](step4_meeting-pipeline.md)). Both outcomes are conclusions from reading the code, not from rerunning these meetings.
4. **Single-task runs do not record full meeting completion.** With an empty `processed_meetings`, scenario C treats every FTP meeting in the configured range (#76–#112) as a candidate and reprocesses those with `COMPLETE` chair’s reports in chronological order.
5. **Three checks do not validate expected counts.** CQ-K2 requires at least one TDoc, and CQ-K3a and K3b pass if they return a result regardless of the counts. The RAN5 loader does not create Summary or SessionNotes, so CQ-K3a always reports zero. Table and Figure are queried by CQ-K3b.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-10

# Scenario A: process one meeting through Tasks 1–4
python3 -m pipelines.meeting_pipeline RAN5#112

# Scenario B: rerun a single task
python3 -m pipelines.meeting_pipeline RAN5#112 --task 3

# Scenario C: detect new meetings on FTP and process them in order
python3 -m pipelines.meeting_pipeline --auto

# Post-validation only
python3 -m pipelines.meeting_pipeline RAN5#112 --validate-only

# Show planned work without downloading or writing data
python3 -m pipelines.meeting_pipeline RAN5#112 --dry-run
```

Without `--config`, the command looks in `config/` in this directory. The `--config` value is resolved relative to `phase-10/`. To select a different folder, supply its relative path as in `--config config`. Supplying the WG name as in the earlier help example searches for a directory with that name under `phase-10/` and ends with `Config 디렉토리 없음` (configuration directory does not exist) if that folder is absent.

## Documentation and scripts

The tree below uses the default configuration. The historic state file paths are the locations used for those measurements. For current state paths and rules for external configuration, see the [configuration and state guide](step2_config-system.md).

```
docs/tsg/RAN/formal/RAN5/phase-10/
├── README.md                              # This page
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # Task 1: collection scripts
├── step2_config-system.md                 # Task 2: configuration and state
├── step3_change-detector.md               # Task 3: new-meeting detection
├── step4_meeting-pipeline.md              # Task 4: pipeline for Tasks 1–4
└── step5_orchestrator-validation.md       # Task 5: orchestration and validation

scripts/tsg/RAN/formal/RAN5/phase-10/
├── config/
│   └── pipeline_config.json               # Configuration (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # Read and write configuration and state
│   ├── change_detector.py                 # Detect new meetings on FTP (Spec §2.3)
│   └── minutes_recognizer.py              # Recognize chair’s reports (not tracked in Git)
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

logs/tsg/RAN/formal/RAN5/phase-10/
├── incremental_state.json                 # Processing state (Spec §2.2, do not edit directly)
├── update_history.json                                  # Run history
├── validation_RAN5_110.json                             # Post-validation result for #110
├── aria2c_download_TSGR5_80_Gothenburg.notfound.txt     # Files that the server did not provide for #80
└── aria2c_download_TSGR5_82_Athens.notfound.txt         # Files that the server did not provide for #82
```

## Relationship to ontology extension

This phase does not add classes or classType values. It uses the loader targets of Phases 1, 2, and 6.

- **Ontology schema**: `ontology/schema/tdoc-ontology.ttl`, covering such classes as RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, and ConformanceTest.
- **Feature catalog**: `ontology/config/feature_catalog.yaml` (22 shared Features, `validation_status: source_grounded`). `ontology/config/feature_grounding_assertions.json` records the source hash, location, and excerpt for each definition and relationship.
- **Domain synonyms**: `ontology/config/domain_synonyms_base.json` and the RAN5 dictionary `ontology/config/tsg/RAN/formal/RAN5/domain_synonyms.json`. Both declare 36 capability aliases and cover all 12 core terms, verified with `scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json`.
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

## Behavior updated in the direct review

State and history are written to temporary files and replaced atomically. Omit `--auto` when selecting a meeting manually. The CLI rejects combining `--auto` with a meeting ID, `--task`, or `--validate-only`. The caller receives exit code 1 for failed automatic runs and 3 for waiting runs. Dry runs do not create a base log directory. The list cache uses file fingerprints, and the runner creates parent directories before copying inputs. A downloader dry run leaves incomplete files in place. An actual download checks that aria2c is installed first. The downloader verifies that relative paths stay within the meeting scope and the local destination. Extraction accepts Report and Reports. Conversion preserves shared inodes during copying and considers PPT processing successful only if both the exit code and the nonempty output confirm it.

Neo4j preflight and post-validation read the full result in a transaction in a READ session. The Cypher and CQ criteria were unchanged. The 39 isolated checks, two candidate-folder checks, 120 shared embedding-space checks, and pyflakes passed. The review did not rerun verification against actual data or databases.
