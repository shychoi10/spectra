# RAN3 Phase-10. New meeting update pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/README.md)

## Overview

Phase-10 provides one entry point for adding a new RAN3 meeting to Neo4j and Qdrant. Instead of running Phase-0 collection, the Phase-1 TDoc graph, the Phase-2 resolution graph, and the Phase-6 TDoc vector database by hand, `meeting_pipeline.py` coordinates them in order.

Phase-10 uses the existing classes and collections. It runs the phase scripts for one meeting.

## Goals

- Discover and download a new meeting from FTP, convert its documents, and load the graph and vector database from a single command.
- Record processed meetings in `incremental_state.json` to avoid loading the same meeting twice.
- Verify each meeting's loaded results with post-run competency questions (CQs).

## Tasks 1–4

| Task | Purpose | Scripts called | Prerequisites |
|---|---|---|---|
| 1. Collection | Download the meeting folder, extract archives, convert DOC and PPT to DOCX and PPTX, and prepare inputs for the next tasks. | `data-collection/01_download_meeting.py`, `02_extract_meeting.py`, `03_transform_meeting.py` | None |
| 2. TDoc graph | Normalize company names, generate reference-class and TDoc instance JSON-LD, pass the SHACL check, then load Neo4j. | Phase-1 `jsonld/01_company_normalization.py`, `02_reference_classes.py`, `03_tdoc_instances.py`, shared `validate_formal_shacl.py --wg RAN3 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3. Resolution graph | Parse the target meeting's chair report and load Agreement, Conclusion, Working Assumption, moderator Summary, and Table nodes into Neo4j. | Phase-2 `report-parser/01_parse_all.py --meetings` and `neo4j/01_load_decisions.py` | 1, 2 |
| 4. TDoc vector database | Parse meeting TDocs, enhance figures and equations, update and rechunk text, and load `ran3_tdoc_chunks`. | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume --wg RAN3`, then `04_enhance_figures.py`, `05_enhance_equations.py`, and `06_update_chunks.py` with `--meeting {파싱 폴더} --resume --wg RAN3`, then `07_rechunk_all.py --meeting {파싱 폴더} --wg RAN3`, then `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran3_tdoc_chunks --wg RAN3` | 1, 2 |

Task 3 has these RAN3-specific details.

- The RAN3 parser generates JSON-LD after parsing. It reparses only the target meeting and regenerates JSON-LD from all per-meeting files in `ontology/output/tsg/RAN/formal/parsed_reports/RAN3/`. It writes three resolution files, `summaries.jsonld`, `tables.jsonld`, and `figures.jsonld` under `ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/`. RAN3 has no separate `ontology/01_generate_jsonld.py`, `02_load_roles.py`, or `03_load_embedded.py` to call.
- The loader removes resolution, Summary, Table, and Figure nodes absent from the JSON-LD. Preserve the parsed results of other meetings in the generation input to keep their nodes.
- The loader creates these relationships: resolution to agenda (`RESOLUTION_BELONGS_TO`), Summary to agenda (`BELONGS_TO`), resolution to meeting (`MADE_AT`), Summary to meeting (`PRESENTED_AT`), resolution to TDoc (`REFERENCES`), resolution to table or figure (`HAS_TABLE` or `HAS_FIGURE`), table or figure to meeting (`CONTAINED_IN`), and Summary to company (`MODERATED_BY`). Summary is a separate node with label `Tdoc:Summary` and key `summaryId`. It is not merged with Phase-1 TDoc nodes.

Task 4 runs Phase-6 enhancement stages `04`–`07` (figure extraction, equation extraction, chunk updates, and rechunking) after 03 and before loading. The `--meeting` argument for stages 04–07 and the loader's `--meetings` argument take an actual directory name (`{파싱 폴더}`) from `vectordb/parsed/tdocs/RAN3/`. The pipeline runs 04–07 separately for each name. Task 4 fails if there are no matching directories. The [meeting pipeline guide](step4_meeting-pipeline.md) explains the order and its purpose. Meetings processed before these stages were added do not have the enhanced artifacts described below.

## Execution scenarios

| Scenario | Command | What it does |
|---|---|---|
| A | `meeting_pipeline RAN3#133` | Process one meeting through Tasks 1–4 and record completion if post-run checks pass. |
| B | `meeting_pipeline RAN3#133 --task 3` | Rerun one task. The state file must show its prerequisites as complete. |
| C | `meeting_pipeline --auto` | Scan FTP for meetings absent from processed state and run Scenario A on them oldest first. Stop at the first failure. |
| Validation only | `meeting_pipeline RAN3#133 --validate-only` | Run post-run validation without executing tasks. Combine with `--dry-run` to avoid writing the result file. |
| Preview | `--dry-run` | Show planned work without downloading meeting data or writing results. |

RAN3 meeting folders use several bis spellings (`TSGR3_105bis`, `TSGR3_107bis_e`, `TSGR3_117bis-e`, and `TSGR3_131-bis`). Stored values in `processed_meetings` and Qdrant's `meetingId` can preserve folder spellings. Comparisons use normalized names.

## Completion and retries

Scenarios A and C run Tasks 1–4 and the CQs. The meeting is recorded as complete when there is at least one CQ result, all checks pass, results have been saved, and the validators have closed. A failed CQ or an error is written as `partial` in history and returns exit code 1. Completed tasks remain recorded and automatic discovery can pick up the meeting on the next run.

Starting a reprocessing run clears the meeting's previous completion flag. State reads account for `in_progress`, `failed`, and `not_ready` detail records. If an old alias and the canonical ID both exist, the canonical ID takes precedence. Running an individual task does not mark the entire meeting complete.

Automatic discovery prints the cause and exits with code 1 if it cannot list the FTP root, the report folder or its subfolders, or `Docs/` in duplicate meeting folders. An empty successful lookup or an unpublished report produces no new eligible meeting. Restore connectivity and rerun the same command to check again.

The completion, error, and retry paths were checked for RAN1–5 in 14 synthetic regression checks in `scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`. The checks use temporary files and test doubles for tasks and validators.

## Preflight checks V-0–V-4

Scenarios A, B, and C call `validate()` before starting tasks (`validate` in `pipelines/meeting_pipeline.py`).

| Check | Purpose |
|---|---|
| V-0 | Check that configured database targets match the actual loader targets. See the [configuration and state guide](step2_config-system.md). |
| V-1 | Check Neo4j (`bolt://localhost:7689`) and Qdrant (6333) connections in `validation/pre_check.py`. Skipped with `--dry-run`. |
| V-2 | Check that the meeting number is in the configured range (#91–#133). |
| V-3 | In Scenario B, check completion of prerequisites using `validate_task`. |
| V-4 | When the run includes Task 4, compare the actual Qdrant dimension of `ran3_tdoc_chunks` with the dimension of the encoder declared for that collection in `scripts/common/common/embedding_registry.py`. Calls `check_embedding_space` in `validation/pre_check.py`. A missing declaration, mismatch, or unreachable Qdrant stops the run. If the collection does not yet exist, log that there is nothing to measure and pass. |

**V-4 checks the actual collection.** Earlier V-4 compared state `embedding_model_version` (`openai/text-embedding-3-small`) against the configured model (`BAAI/bge-m3`). The record changed only after Task 4 succeeded, but Task 4 could not run without passing V-4. A mismatch therefore blocked all three scenarios, and the record did not prove what the collection contained. Current V-4 sends one read-only `GET /collections/ran3_tdoc_chunks` to retrieve the actual dimension and compares it with the encoder declared by `scripts/common/common/embedding_registry.py` for that collection. An earlier GET returned 1024, matching the declared dimension. Model identity was not established by that check. Equal dimensions alone do not establish that the same model was used. See the limitations below. `--dry-run` also makes this GET, so a preview that includes Task 4 stops at V-4 when Qdrant is off. The earlier `RAN3#132 --dry-run` exited with code 0 and left state and history unchanged. `--validate-only` does not call `validate()`.

- The Task 4 loader (Phase-6 `qdrant/02_load_qdrant.py`) selects its encoder from the same declaration. Phase-10 passes `--collection ran3_tdoc_chunks` from `qdrant.collections.tdoc_chunks`, so V-4 checks the collection the loader actually writes.
- Phase-10 drops legacy `embedding_model_version` when reading state and omits it next time the state file is saved. The earlier review found the field still present in the state file it read.
- Collection declarations in the central embedding registry determine the model and dimension. The loader contract governs batching. Phase-10/11 configuration rejects an `embedding` block.
- Spec §4.1 defines a V-4 refusal when Task 4 is in scope (exception E-4).

## Saved state and earlier run history

The figures below come from an earlier review. That review read the state and history files and retrieved Qdrant collection information using GET. It ran neither Neo4j CQs nor the production pipeline. Check current build state directly on your own PC.

Sources for the figures were the then-current `scripts/tsg/RAN/formal/RAN3/phase-10/config/incremental_state.json`, `logs/tsg/RAN/formal/RAN3/phase-10/update_history.json` (82 records), and `meetingId` filter counts in Qdrant `ran3_tdoc_chunks`. RAN3 Neo4j (7689) was down, so the graph outcomes of Tasks 2 and 3 were not verified.

| Item | Value |
|---|---|
| Completed meetings (`processed_meetings`) | 55, from #91 to #130. #105bis and #117bis are absent. |
| Meeting progress records (`meeting_details`) | 22. #131 is `failed`. The other 21 are `in_progress`. |
| Total `ran3_tdoc_chunks` points | 253,627 in earlier history and 348,191 in the subsequent GET response. The GET reported 1024 dimensions and Cosine distance. |
| Run history | 82 Scenario B runs. 81 successes and one failure. Task 3 alone ran 31 times, Task 1 alone 30 times, Task 2 alone 17 times, and Task 4 alone four times. |
| Post-run CQs | All 82 records had `cq_result: N/A`. The separate validation result was `validation_RAN3_130.json` from `--validate-only`. |

### Earlier new meeting runs

#131, #131bis, and #132 completed Tasks 1–4 as separate Scenario B runs. None went through Scenario A, so they were not added to `processed_meetings` and no post-run validation ran.

| Meeting | Task 1 input files | Task 4 loaded points | Task 4 elapsed | Qdrant points at the time | TDocs | Chunks per TDoc |
|---|---|---|---|---|---|---|
| #131 | 944 | 2,686 | 190 s | 2,686 | 814 | 3.3 |
| #131bis | 696 | 2,538 (2,539 inputs, one empty chunk dropped) | 178 s | 2,538 (`meetingId` `RAN3#131-bis`) | 609 | 4.2 |
| #132 | 651 | 2,647 (2,648 inputs, one empty chunk dropped) | 207 s | 2,647 | 587 | 4.5 |

Task 2 took roughly 144–164 seconds per meeting and Task 3 took 15–25 seconds. Chunks per TDoc were in the range observed for neighboring Phase-6-loaded meetings (#124: 4.0, #129: 7.1, #130: 4.1).

Resolution counts for these meetings came from the local Phase-2 parsed files in `ontology/output/tsg/RAN/formal/parsed_reports/RAN3/` at the time of review. Reparsing Phase-2 can change those counts.

| Meeting | Agreement | Conclusion | Working Assumption | Summary | Table |
|---|---|---|---|---|---|
| #131 | 20 | 0 | 0 | 15 | 0 |
| #131bis | 39 | 0 | 0 | 12 | 1 |
| #132 | 41 | 0 | 0 | 12 | 0 |

### Other earlier records

- **#131 `failed` state:** The first Task 1 run failed its subprocess at 0 seconds. Later reruns of Tasks 1–4 succeeded, but `complete_task` does not change the meeting's status. Only Scenario A's `complete_meeting` sets `completed`, so `failed` remained.
- **#105bis and #117bis:** Only Tasks 1–3 ran under Scenario B. Neither meeting appears in `processed_meetings`. Qdrant held points written directly by Phase-6 (#105bis: 5,025 points, #117bis: 3,422 points with `meetingId` `RAN3#117bis-e`).
- **Reruns of completed meetings:** Tasks 1–3 ran again for #91, #91bis, #92, #97, #98, #104, #107, #121bis, #125, #125bis, and #129. Task 1 alone ran again for #93, #93bis, #122, #123, and #127bis. Tasks 1–4 ran again for #124, where Task 4 skipped all 3,864 existing points in one second.
- **`validation_RAN3_130.json`:** A `--validate-only` check of #130 passed 12 of 13 CQs. CQ-K3 failed with zero resolutions. The record notes that RAN3 resolutions were zero after #124. The parsed files reviewed later contained Agreements for #124–#127bis, #129, and #130 (#130: 22 Agreements and 15 Summaries). Other recorded figures: 885 TDocs (K2), 3,223 vector points (V1, versus 3,529 in Qdrant at the later review), and 885 graph TDocs versus 856 vector TDocs (V3). Neo4j was down, so the current graph count of resolutions was not checked.
- **Earlier 13/13 claim for #99bis:** No run record was found to support the earlier claim that a full run and all 13 CQs passed. `step5_orchestrator-validation.md` also distinguishes this from the checks that were observed.

## CQs (post-run validation)

`validation/post_validate.py` checks the graph and vector database for one meeting. Spec §5.3 defines 13 checks for RAN3.

| ID | Check |
|---|---|
| CQ-K1 | Meeting node exists |
| CQ-K2 | TDoc count |
| CQ-K2a | Other Phase-1 nodes |
| CQ-K3 | Resolution count |
| CQ-K3a | Summary and SessionNotes (RAN3 does not load SessionNotes) |
| CQ-K3b | Embedded content (RAN3 loads Table and Figure) |
| CQ-K4 | TDoc-to-Meeting relationship integrity |
| CQ-K5 | No duplicate TDocs |
| CQ-K6 | No duplicate Resolutions |
| CQ-V1 | Vector point count |
| CQ-V2 | Required metadata integrity |
| CQ-V3 | Graph-to-vector join keys (`tdocNumber`) |
| CQ-V4 | No duplicate vector points |

- CQ-K2 passes when there is at least one TDoc. Spec §5.3 says the count should match the Task 1 parsed count.
- CQ-K3a and CQ-K3b pass whenever a query returns a result, regardless of the count, and fail when it returns no result. They record the count without comparing it with parser output.
- CQ-K3a counts Summary nodes with `(Summary)-[:PRESENTED_AT]->(Meeting)`. The current RAN3 loader creates the same relationship. The historical zero and the 15 parsed Summaries for #130 are observations from different stages, not current loaded graph counts.
- CQ-K3 passes without evaluating the count while the chair report remains a draft.

## Configuration

`scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json`

| Item | Value |
|---|---|
| Meeting range | #91–#133 |
| FTP folder | `WG3_Iu/` |
| Neo4j | `bolt://localhost:7689` |
| Qdrant collections | `ran3_tdoc_chunks` for Task 4. Phase-11 uses `ran3_ts_sections`, `ran3_cr_chunks`, and `ran3_tr_sections`. |
| Embedding declaration | Central registry: `BAAI/bge-m3`, 1024 dimensions. The loader contract governs batching. |
| Source and converted data | `data/corpus/tsg/RAN/formal/meetings/RAN3/` (`source/` and `derived/`) |
| Logs | `logs/tsg/RAN/formal/RAN3/phase-10/` |

The same file also contains the Phase-11 configuration block.

## Known limitations

1. **V-4 compares dimensions.** A collection built using a different encoder of the same dimension can pass. The assumption that the configured encoder is shared rests on the Task 4 loader using the same declaration as V-4.
2. **A failure in Task 3 stops Task 4.** `run_all` stops when any of Tasks 1–3 fails, in line with RAN3 Spec §3.0 R-T34.
3. **Older runs lack the enhancement artifacts.** Task 4 now runs 04–07 between stage 03 and loading. Earlier versions ran only 03 and the loader. For the historical Task 4 runs of #131, #131bis, and #132, `vectordb/parsed/tdocs/RAN3/` contained zero enhancement markers (`image_count` in the figure index, `enhanced` in `equations.json`, `enhanced_version` 2.0 and `chunk_version` 3.0 in `chunks.json`) and no figure files. Of 2,010 TDocs, 658 had `figures/index.json` (1,614 figure entries), and 13 had `equations.json`. For #129 and #130, all 1,045 and 857 TDocs had both files as well as `image_count` and `enhanced`. Figure file paths were present for 1,455 of 2,125 and 1,611 of 2,094 figure entries. The number of documents with an index does not establish enhancement coverage. Current 03 saves fresh detection results for documents with detected figures or equations and for documents with an existing index or equation file. It replaces an old file with an empty list if the new result is empty. Rerunning Task 4 for these older meetings with 03 `--resume` skips documents that already have `chunks.json`, leaving the earlier figure index with empty figure paths. Stage 04 flags a document as `stale_03_index` if its own detection under the same rules disagrees with 03. Any such error stops Task 4 with exit code 1. Also, running 07 after a meeting has already been loaded can desynchronize stored points and `chunks.json`. See the warning in the [meeting pipeline guide](step4_meeting-pipeline.md). These are code-based conclusions. Neither was tested with a live rerun.
4. **Scenario B alone does not record meeting completion.** #131, #131bis, #132, #105bis, and #117bis are absent from `processed_meetings`. Scenario C therefore treats those five as new, along with #133 if it is available on FTP.
5. **Three checks do not compare expected counts.** CQ-K2 requires at least one result. CQ-K3a and CQ-K3b accept any count returned by the query. Both the loader and the CQ use `PRESENTED_AT` for the Summary-to-meeting relationship.
6. **Some Spec descriptions differ from the current implementation.**
   - §3.0 R-T34 names `--tasks 4`, while the option is `--task`. The Spec names `FAILED_AT_TASK3`, while the implementation uses `partial` or `failed`. It does not track `skipped_cqs`.
   - The Task 3 loader supports Figure and `HAS_FIGURE`. It does not load SessionNotes, Chart, or `promotedTo` from §3.3.
   - The RAN3 Spec has no Appendix A validation table.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# Scenario A: Process one meeting through Tasks 1–4
python3 -m pipelines.meeting_pipeline RAN3#133

# Scenario B: Rerun one task
python3 -m pipelines.meeting_pipeline RAN3#133 --task 3

# Scenario C: Discover new meetings on FTP and process them in order
python3 -m pipelines.meeting_pipeline --auto

# Post-run validation only
python3 -m pipelines.meeting_pipeline RAN3#133 --validate-only

# Preview without downloading meeting data or writing results
python3 -m pipelines.meeting_pipeline RAN3#133 --dry-run
```

Without `--config` the program uses `config/` under this directory. It accepts an absolute path. Relative paths are resolved from `phase-10/`. Omit `--auto` when specifying a meeting. The current CLI rejects combinations of `--auto` with a meeting ID, `--task`, or `--validate-only`.

## Document and script locations

This tree uses default paths. Historical measurements refer to the state file's location at the time. See the [configuration and state guide](step2_config-system.md) for current state and external configuration path rules.

```
docs/tsg/RAN/formal/RAN3/phase-10/
├── README.md                              # Korean edition of this document
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # Step 1: Collection scripts
├── step2_config-system.md                 # Step 2: Configuration and state
├── step3_change-detector.md               # Step 3: New meeting discovery
├── step4_meeting-pipeline.md              # Step 4: Tasks 1–4
└── step5_orchestrator-validation.md       # Step 5: Orchestration and validation

scripts/tsg/RAN/formal/RAN3/phase-10/
├── config/
│   └── pipeline_config.json               # Configuration (Spec §2.1)
├── core/
│   ├── config_loader.py                   # Configuration and state I/O
│   ├── change_detector.py                 # Discover meetings on FTP (Spec §2.3)
│   └── minutes_recognizer.py              # Shared chair-report recognition
├── data-collection/
│   ├── 01_download_meeting.py             # FTP download
│   ├── 02_extract_meeting.py              # Extract archives
│   └── 03_transform_meeting.py            # DOC and PPT to DOCX and PPTX (LibreOffice)
├── pipelines/
│   └── meeting_pipeline.py                # Entry point for Tasks 1–4 (Spec §3)
└── validation/
    ├── pre_check.py                       # V-1 connectivity (Spec §4.1)
    └── post_validate.py                   # Post-run CQs (Spec §5.3)

logs/tsg/RAN/formal/RAN3/phase-10/
├── incremental_state.json                 # Processing state (Spec §2.2, do not edit)
├── update_history.json                    # Run history
└── validation_RAN3_130.json               # #130 post-run validation result
```

## Relationship to ontology extensions

This phase creates no new class or `classType`. It loads classes from Phases 1, 2, and 6.

- **Ontology schema:** `ontology/schema/tdoc-ontology.ttl` includes RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, and ConformanceTest.
- **Feature catalog:** `ontology/config/feature_catalog.yaml` has 22 shared Features with `validation_status: source_grounded`. Definitions and relationships have source SHA, locations, and quotations recorded in `ontology/config/feature_grounding_assertions.json`.
- **Domain synonym dictionaries:** The base dictionary is `ontology/config/domain_synonyms_base.json` and the RAN3 dictionary is `ontology/config/tsg/RAN/formal/RAN3/domain_synonyms.json`. Both define 36 capability aliases and include all 12 core terms, checked with `scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json`.
- **Flywheel process:** `docs/capability/answer/flywheel/process/flywheel-process.md`
- **Audit tools:** `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, and `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`

## Related documents

- [Phase-10 Spec](design-spec/new_meeting_update.md)
- Steps: [Collection](step1_data-collection.md), [Configuration](step2_config-system.md), [Meeting discovery](step3_change-detector.md), [Pipeline](step4_meeting-pipeline.md), [Orchestration and validation](step5_orchestrator-validation.md)

### Other phases

- [Phase-0. Data collection and preparation](../phase-0/README.md) — Task 1 performs this work for one meeting.
- [Phase-1. Knowledge graph construction](../phase-1/README.md) — Called by Task 2.
- [Phase-2. Resolution ontology](../phase-2/README.md) — Called by Task 3.
- [Phase-3. TS structure ontology](../phase-3/README.md)
- [Phase-4. CR ontology extension](../phase-4/README.md)
- [Phase-5. TR ontology construction](../phase-5/README.md)
- [Phase-6. Vector database construction](../phase-6/README.md) — Called by Task 4.
- [Phase-7. TS section vector database construction](../phase-7/README.md)
- [Phase-8. CR vector database construction](../phase-8/README.md)
- [Phase-9. TR section vector database construction](../phase-9/README.md)
- [Phase-11. TS/TR/CR update pipeline](../phase-11/README.md)

## Earlier review records

The earlier Qdrant GET returned 348,191 points, 358,613 indexed vectors, and status `green`. The two figures are kept as reported. The cause of the difference was not investigated. State and history were unchanged.

At that time, 39 temporary-data checks and two report candidate checks passed. Pyflakes reported no errors. CQ query text was unchanged by the edits. These results describe the earlier review, not a current run.

Stopping Task 4 after a Task 3 failure follows RAN3 Spec R-T34. See the limitations above for differences between the design's `FAILED_AT_TASK3` and `skipped_cqs` and the current state and CQ implementation.
