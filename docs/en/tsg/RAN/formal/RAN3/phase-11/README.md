# RAN3 Phase-11: TS / TR / CR Update Pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-11/README.md)

Phase-11 collects changed TS and TR editions from FTP and collects CRs, then applies the changes to the KG and VDB. The [design specification](design-spec/TS_TR_CR_update.md) describes the design scope. The step documents below cover the current procedure.

Operational checks report PASS, FAIL, and SKIP separately. C2 compares TS or TR editions, or CR coverage, against the list at collection time. The current validator records the local list and returns SKIP for C2. Measurements here and in Step 5 describe the runs that produced them.

## Execution flow

| Pipeline | Task 0 | Task 1 | Task 2 | Additional step |
|---|---|---|---|---|
| TS | Compare FTP editions and collect ZIPs | Synchronize source releases, reparse Phase-3, delete and reload KG data for the target release, and reconnect external relationships | Chunk and embed the Phase-7 text, upsert new points, and clean up remaining legacy points | TS-3 entity synchronization. Supports standalone `--task 3` |
| CR | Refresh the portal CSV and collect TSG ZIPs | Run Phase-4 parsing, JSON-LD generation, and Neo4j loading | Run Phase-8 parsing and Qdrant loading | None |
| TR | Compare and collect FTP editions for explicit or registered TRs | Parse target TRs, update metadata, and run the Phase-5 JSON-LD and Neo4j steps | Chunk and embed Phase-9 text, upsert new points, and clean up remaining legacy points | None |

TS and TR VDB cleanup leaves `releaseAware=true` points intact. The updater retains existing points until it has created all replacement embeddings. A response with None, too few, or too many embeddings marks that batch as failed and stops upserts and cleanup. A failure during upserts does not roll back points already updated. The overall update is not transactional. Supplemental points for individual releases are updated separately in Phase-7 and Phase-9.

## Configuration, checks, and state

`--config` takes a Phase-10 JSON configuration file. Its `phase11` section defines input paths, scope, and state paths. Collection names come from `qdrant.collections`. The configured TS scope lists 24 documents (38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, and 38.470–38.475). Phase-7's published scope excludes draft 38.475 and contains 23 documents. A previous development input inspection recorded 12 TR-number directories and 19 mapping CSV rows covering 10 TRs. The loader does not read the `scope_trs` field or per-TR FTP fields from the design. The Phase-10 state path follows the configured WG.

V-0 checks the addresses, credentials, database, and registered collections before connecting for a full run or a standalone task that writes to a DB. Phase-11 passes the selected Neo4j URI, username and password, and Qdrant host, port, and collections to subprocesses. The defaults are `axis.bolt_uri("RAN3")` and `localhost:6333`. Use `neo4j` as the database name. Register custom collections in the local embedding registry first. The pipeline rejects configurations that reuse another WG's default local Neo4j port or another WG or source type's default collection. Collection-only Task 0 skips the V-0 database target check. See [prechecks](step3_pre-validation.md) for details.

Failure of any check from V-0 through V-7 prevents tasks from starting. V-3 requires prerequisite completion per target for standalone tasks. If TS-3 runs without a TS number, V-3 checks the configured scope and rejects an empty target set. For CR and TR, V-4 checks whether at least one TS-1 completion exists. For CR it also reads the Phase-10 record of processed meetings. This does not establish that every related TS is up to date or that the target meeting completed Phase-10 Task 2. A CR Phase-10 state read error is reported as V-4 FAIL with the reason.

V-5 compares actual collection dimensions with the encoder declaration. A matching dimension does not prove a matching model. If a collection is missing, the check accepts a 404 and the loader creates it. For CRs, V-7 checks the collector file and TSG FTP access. CR-0 checks the portal refresh result.

Targets processed in the current run count as complete only when they have at least one post-run CQ result other than SKIP, all those results are PASS, and the validator exits and saves its report successfully. SKIP is counted separately, not as FAIL. CQ failures, empty results, all-SKIP results, and exceptions leave targets incomplete for retry and are reflected in the final status and exit code. If an update remains incomplete, the next TS or TR `--auto` run collects the same remote version again to continue the KG and VDB updates. Completion of collection-only Task 0 is distinct from full completion.

State, history, and CQ reports are serialized to temporary files and saved with `os.replace`. Phase-10 and Phase-11 commands share a run lock for each repository, user, and WG. Duplicate runs are refused before reading state. State managers also reject writes if another run changed the state after it was read. The lock does not coordinate separate checkouts or manual load commands. Run operations that change the same DB one at a time. `--dry-run` writes no log directories, files, history, or state, but can make read requests such as TS and TR FTP listing checks.

The default Phase-11 state is `logs/tsg/RAN/formal/RAN3/phase-11/phase11_state.json`. See [configuration and state](step1_config-state.md) for the Phase-10 state and override priority. The paths and counts below refer to the files available at the time of review.

## Saved material inspected

| Material | Direct observation |
|---|---|
| `config/phase11_state.json` | 24 TSs: 14 in progress and 10 `baseline_seeded`. Fourteen have Task 1 records and 38.415 has a Task 2 record. No TS-3 records. For CR, 55 meetings are marked completed with empty task records. Twelve TRs: 10 `baseline_seeded` and two completed (38.745 and 38.760-3, Tasks 0, 1, and 2) |
| `logs/tsg/RAN/formal/RAN3/phase-11/update_history.json` | 15 entries with five distinct `run_id` values. Three TS, 11 TR, and one CR. All contain the string SUCCESS |
| CQ strings in history | Seven N/A entries, one 3/10 PASS, one 3/3 PASS, one 1/4 PASS, four 2/3 PASS, and one 6/6 PASS |
| Phase-11 log folder at review | History, CQ lists, and `validation_TR_update_20260611.json` only. No individual run directories |
| Local inputs | Twelve TR-number directories. Rel-15–20 CR CSVs total 2,535 rows (511, 639, 585, 508, 199, and 93) |
| Read-only Qdrant inspection | 7,673 TS points, 60,850 CR points, and 507 TR points. All report 1,024 dimensions, Cosine, and green status. Indexed counts are 0, 58,624, and 0 respectively |

PASS in the history is a string from a previous run, not a result of loading this revision. The history contains no actual TS-1, TS-3, or CR collection and load runs. The single CR entry is an automatic run with no targets. The state baselines and CR completion markers are corpus baseline markers from `_seed_note`, not records of Phase-11 runs. The review did not remeasure the Neo4j counts in `_seed_note`.

Historical full TR runs recorded delete and create counts of 38 to 17, then 17 to 58 and 58 to 58. A standalone 38.760-3 run recorded one to one and 3/3 PASS. The earlier README attributed a problem to incorrect cover selection, but the review could not verify that cause without run logs. TS-2 for 38.415 recorded 63 to 63 and 2/3 PASS. Without the original per-CQ reports, the failed checks cannot be identified.

A separate TR validation file stores seven PASS, zero FAIL, and three SKIP results for each of two TRs, but neither has a corresponding history entry. Those values and current collection counts do not establish a new load or idempotent rerun. This review did not rerun Neo4j, the CQs, or FTP.

## CQ implementation

The implementation contains 28 checks, 11 for TS, seven for CR, and 10 for TR. The TS-3 CQ checks that selected TSs have Sections and that entity items link to their definitions. The ontology defines required links and allowed targets per class. Zero entities are allowed. This CQ covers the selected TSs, rather than the entire WG. Five idempotency CQs are unimplemented. TS-C2, CR-C2, TR-C2, CR-K3, TR-C3, TR-K2, and TR-K3 return fixed SKIP. CR-K1 passes when the CRPack contains a CR with `reasonForChange`. It skips only when no CRPack contains the target meeting's CRs. Metadata CQs read the first 10 points. The TS orphan CQ reads the first 100. Some CR file and point checks inspect the whole input or collection, rather than the meeting scope. See [Step 5](step5_post-validation.md) for the decision rules and limits.

## Usage

Run from `scripts/tsg/RAN/formal/RAN3/phase-11/`.

```bash
python -m pipelines.ts_pipeline 38.415 --validate-only
python -m pipelines.ts_pipeline --auto --dry-run
python -m pipelines.tr_pipeline 38.745 --task 0 --dry-run
python -m pipelines.cr_pipeline 'RAN3#130' --task 0 --dry-run
```

TS supports `--task` values 0 through 3. CR and TR support 0 through 2. Use `--auto` without explicit targets, `--task`, or `--validate-only`. See [execution controls](step4_pipeline-cli.md) for TS-3 scope and the distinction between task success and full completion. TR `--auto` scans only TRs in the local input folders. It does not look for new numbers across the entire FTP site. An actual `--auto` run follows the existing operator confirmation for new TRs not registered in the TRImpact CSV. CR automatic detection subtracts meetings completed per Phase-11 state from completed Phase-10 meetings. The 55 CR completion records noted above are baseline markers. Automatic detection reads current per-meeting completion records.

## Documentation and verification scope

- [Step 1: Configuration, state, and shared modules](step1_config-state.md)
- [Step 2: Collection](step2_collect-tasks.md)
- [Step 3: Prechecks](step3_pre-validation.md)
- [Step 4: Execution controls](step4_pipeline-cli.md)
- [Step 5: Post-run CQs](step5_post-validation.md)

The review tested failure paths with temporary files, test ZIPs, task doubles, and simulated Qdrant responses. It preserved the original state and history bytes. It did not measure a Neo4j or Qdrant load, live FTP collection, GPU embeddings, or idempotent reruns.
