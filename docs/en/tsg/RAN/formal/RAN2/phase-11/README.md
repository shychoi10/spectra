# RAN2 Phase 11 — TS, TR, and CR update pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-11/README.md)

Phase 11 collects TS and TR edition changes from FTP and collects CRs, then updates the KG and Vector DB. The [design specification](design-spec/TS_TR_CR_update.md) describes the design scope. The steps below describe the current runtime.

Operational verification distinguishes PASS, FAIL, and SKIP. C2 compares TS or TR editions or CR collection coverage with a list from collection time. The current validator records the local list and reports C2 as SKIP. The measurements below and in Step 5 describe their recorded runs.

## Execution flow

| Pipeline | Task 0 | Task 1 | Task 2 | Additional task |
|---|---|---|---|---|
| TS | Compare FTP editions and collect ZIPs | Sync original release files, rerun all Phase 3 parsing, remove and reload the target release KG, and reconnect external edges | Chunk and embed Phase 7 text, upsert new points, and remove remaining legacy points | TS-3 entity synchronization also runs on its own with `--task 3` |
| CR | Refresh the portal CSV and collect TSG ZIPs | Run full Phase 4 parsing, JSON-LD, and Neo4j loading | Run full Phase 8 parsing and Qdrant loading | None |
| TR | Compare FTP editions for selected or registered TRs and collect them | Parse selected TRs, refresh metadata, then run the full Phase 5 JSON-LD and Neo4j stages | Chunk and embed Phase 9 text, upsert new points, and remove remaining legacy points | None |

TS and TR Vector DB cleanup excludes `releaseAware=true` points. Existing points remain until new embeddings are ready. A batch fails if embeddings contain None or if the count is too low or too high. In that case, upsert and cleanup stop. An upsert error leaves any points already updated in place, so the overall run is not transactional. Phases 7 and 9 handle additional points for specific releases separately.

## Configuration, checks, and state

`--config` takes a Phase 10 configuration JSON. `phase11` sets input paths, scope, and state path, and `qdrant.collections` sets collection names. The configuration lists 14 TSs (37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.323, 38.331, 38.340, 38.351, 38.355, and 38.391). Earlier development inputs had eight TR number directories and 15 mapping CSV rows. The current loader does not read the design's `scope_trs` or per-TR `ftp_root_url`. The Phase 10 state path follows the configured WG.

V-0 checks endpoints, accounts, database names, and registered collections before connection for full runs and standalone tasks that update databases. Phase 11 also passes custom Neo4j URIs, accounts, and passwords and Qdrant hosts, ports, and collections to its subprocesses. Neo4j defaults to `axis.bolt_uri("RAN2")` and uses the `neo4j` database. Qdrant defaults to `localhost:6333`. Register custom collections in the local embedding registry before use. Reusing the default local Neo4j port for another WG or the default collection for a different WG or material type is refused. A standalone Task 0 skips V-0 database checks. See [pre-validation](step3_pre-validation.md) for detailed requirements.

Any failure from V-0 through V-7 prevents tasks from starting. V-3 checks target-specific prerequisites for standalone tasks. TS-3 uses the configured scope if no individual TS number is supplied and refuses an empty validation scope before execution. V-4 checks for at least one recorded TS-1 completion for CR and TR. For CR it also checks for Phase 10 meeting history. It does not verify the latest completion of every relevant TS or completion of Phase 10 Task 2 for a specific meeting. Failure to read Phase 10 state for CR is reported as V-4 FAIL with the reason.

V-5 compares actual collection dimensions against the encoder declaration. Matching dimensions alone do not establish that the model is the same. A 404 for a missing collection passes because the loader can create it. CR V-7 checks the collector file and TSG FTP access. CR-0 checks outcomes of refreshing the portal data.

Overall completion is recorded for the targets handled in this run only when there is at least one post-run CQ outcome other than SKIP, all those outcomes are PASS, the validator shuts down successfully, and the report is saved. SKIP is counted separately from FAIL. CQ failure, no outcomes, all SKIP, or an exception leaves the target incomplete for retry and affects the final status and exit code. TS and TR collection for an unchanged remote edition runs again during the next `--auto` if overall completion is still pending. That lets the KG and Vector DB updates resume. Finishing Task 0 is separate from finishing the pipeline.

Temporary file serialization followed by `os.replace` saves state, history, and CQ reports. Phase 10 and 11 CLI runs in the same checkout, for the same user and WG, share a lock that refuses overlapping runs before reading state. The state manager also refuses writes if another run changed the state after it was read. The lock does not cover other checkouts or manual load commands, so run writes to the same databases sequentially. `--dry-run` does not create log folders or write files, history, or state. It can make read requests such as TS and TR FTP lookups.

The default Phase 11 state path is `logs/tsg/RAN/formal/RAN2/phase-11/phase11_state.json`.
See [configuration and state](step1_config-state.md) for the Phase 10 state path and precedence of explicit overrides.
The paths and counts below describe the earlier material reviewed.

## Stored material examined

| Material | Observations |
|---|---|
| `config/phase11_state.json` | Five TSs and one TR in progress. CR was empty. 38.391 and 38.744 had Tasks 0, 1, and 2. The other four TSs had Task 1 only. No TS-3 record |
| `logs/tsg/RAN/formal/RAN2/phase-11/update_history.json` | Seven rows, four unique run_id values. TS 3, TR 3, CR 1. SUCCESS 6, PARTIAL 1 |
| CQ status strings in history | N/A 2, 9/10 PASS 1, 3/3 PASS 2, 10/10 PASS 1, 4/4 PASS 1 |
| Phase 11 log folder at review time | `update_history.json` and `cq_test_dataset.json` only, with no per-run reports or log directories |
| Local input | Eight TR folders. CR CSVs for Rel-15 through Rel-20 had 4,482 rows (1,055, 1,103, 1,085, 964, 270, 5) |
| Read-only Qdrant lookup | TS 5,108, CR 213,394, TR 700 points. All three collections had 1024 dimensions, Cosine distance, and green status. The indexed counts were 0, 212,224, and 0 |

PASS strings refer to earlier runs, not load results for this change. The full run for 38.391 recorded TS-2 failure, 30 removed, zero created, and 9/10 PASS. A later standalone TS-2 recorded 31 created and 3/3 PASS. The first full 38.744 run recorded TR-1 NO_DATA, a failure list with one item, and a skipped TR-2. It still recorded overall SUCCESS and 10/10 PASS. Without original reports, the failure cause and individual CQ outcomes cannot be established. The current fixed SKIP behavior cannot yield a full TR 10/10 PASS.

The only CR record was a RAN2#131 dry run (155 detected), with no completed CR-1 or CR-2 task and an empty CR state. This does not establish a full run over all 14 TSs and eight TRs or an idempotence check. Earlier CR-2 reported an unmeasured initial point count of zero. The current code records null when it did not measure that count. Neo4j and live CQs were not remeasured in this review.

## CQ implementation

There are 28 implemented CQs: 11 TS, seven CR, and ten TR. For TS-3, CQs check that selected TS sections exist and that items link to their definitions. The ontology defines required links and permitted targets for each class. Zero entities are allowed. These CQs cover the selected TSs, not overall WG integrity. The five idempotence CQs are pending implementation. TS-C2, CR-C2, TR-C2, CR-K3, TR-C3, TR-K2, and TR-K3 always yield SKIP. CR-K1 passes when a CR in the relevant CR packs has reasonForChange and skips only when no CR pack contains the target meeting's CRs. Metadata CQs check the first ten points, and the TS orphan CQ checks the first 100. Some CR file and point CQs inspect the whole input or collection rather than just the meeting. See [Step 5](step5_post-validation.md) for detailed criteria and scope.

## Usage

Run from `scripts/tsg/RAN/formal/RAN2/phase-11/`.

```bash
python -m pipelines.ts_pipeline 38.391 --validate-only
python -m pipelines.ts_pipeline --auto --dry-run
python -m pipelines.tr_pipeline 38.744 --task 0 --dry-run
python -m pipelines.cr_pipeline 'RAN2#131' --task 0 --dry-run
```

TS accepts `--task` values 0, 1, 2, and 3. CR and TR accept 0, 1, and 2. Do not combine `--auto` with an explicit target, `--task`, or `--validate-only`. See [execution control](step4_pipeline-cli.md) for TS-3 scope and the difference between task success and overall completion. TR `--auto` scans only TRs in local input folders and does not discover arbitrary new numbers from FTP. In a live `--auto` run, a new TR absent from the TRImpact CSV uses the existing operator confirmation. CR automatic selection subtracts meetings already complete in Phase 11 from Phase 10 completed meetings. The earlier review found empty CR history in state. For automatic detection, compare the current Phase 10 completed meetings against per-meeting Phase 11 completion.

## Documents and verification scope

- [Step 1 — Configuration, state, and shared modules](step1_config-state.md)
- [Step 2 — Collection](step2_collect-tasks.md)
- [Step 3 — Pre-validation](step3_pre-validation.md)
- [Step 4 — Execution control](step4_pipeline-cli.md)
- [Step 5 — Post-run CQs](step5_post-validation.md)

The review tested failure paths with temporary files, test ZIPs, task doubles, and simulated Qdrant responses. Original state and history bytes were preserved. This review did not measure Neo4j or Qdrant loading, live FTP collection, GPU embedding, or rerun idempotence.
