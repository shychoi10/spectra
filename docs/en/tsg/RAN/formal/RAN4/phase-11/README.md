# RAN4 Phase 11 — TS, TR, and CR update pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-11/README.md)

Phase 11 collects CRs and new FTP versions of TSs and TRs and applies them to the knowledge graph and vector database. The [design specification](design-spec/TS_TR_CR_update.md) defines the design scope. The step guides below describe the current procedure.

Operational checks distinguish PASS, FAIL, and SKIP. C2 checks TS and TR version agreement or CR collection coverage against the comparison inventory from collection time. The current validator records a local inventory and reports C2 as SKIP. Measurements in this README and Step 5 describe the runs in which they were recorded.

## Workflow

| Pipeline | Task 0 | Task 1 | Task 2 | Additional stage |
|---|---|---|---|---|
| TS | Compare FTP versions and collect ZIPs | Synchronize original release files, reparse all Phase 3 inputs, remove and reload the graph for the target release, then restore external links | Chunk and embed the body using Phase 7, upsert new points, then remove remaining legacy points | TS-3 synchronizes entities and can also run by itself with `--task 3` |
| CR | Refresh the portal CSV and collect TSG ZIPs | Run all Phase 4 steps: parsing, JSON-LD generation, and Neo4j loading | Run Phase 8 parsing and Qdrant loading for the whole scope | None |
| TR | Compare and collect FTP versions for explicit or registered TRs | Parse the selected TR, update its metadata, and run Phase 5 JSON-LD generation and Neo4j loading | Chunk and embed with Phase 9, upsert new points, then remove remaining legacy points | None |

TS and TR vector cleanup excludes points with `releaseAware=true`. The updater finishes all new embeddings before deleting existing points. A returned `None`, too few embeddings, or too many embeddings marks the batch failed and stops upsert and cleanup. An upsert failure does not roll back points already updated, so the whole run is not a single transaction. Phase 7 and Phase 9 manage release-specific additive points separately.

## Configuration, checks, and state

`--config` accepts a Phase 10 JSON configuration file. The `phase11` section determines input paths, scope, and state paths. The updater reads collection names from `qdrant.collections`. The configured TS scope includes 28 specifications (38.101-1~5, 38.104, 38.106, 38.108, 38.113, 38.114, 38.115-1~2, 38.124, 38.133, 38.141-1~2, 38.151, 38.161, 38.171, 38.174, 38.175, 38.176-1~2, 38.181, 38.191, 38.194, 38.195, 38.307). The previous development input review recorded 100 TR directories and 105 rows in the mapping CSV. The loader does not read the design’s TR scope and dedicated FTP fields. The Phase 10 state path follows the loaded configuration’s WG.

V-0 checks the target address, account, database, and registered collection before connecting for a full run or a standalone task that writes to a database. Phase 11 passes any custom Neo4j URI and credentials and Qdrant host, port, and collection to its subprocesses. The default Neo4j address is `axis.bolt_uri("RAN4")`, the default Qdrant address is `localhost:6333`, and the Neo4j database is named `neo4j`. Register custom collections in the local embedding registry first. A configuration cannot reuse another WG’s default local Neo4j port or a default collection for another WG or document type. A collection-only Task 0 skips the V-0 database target check. See [pre-validation](step3_pre-validation.md) for the full requirements.

If any of V-0 through V-7 fails, the updater does not start the task. V-3 checks prerequisites for each target of a standalone task. When TS-3 is run without a TS number, it checks the configured scope. An empty validation scope is refused before execution. V-4 looks for any completed TS-1 record before CR or TR tasks and also checks Phase 10 processed meeting records for CR. It does not establish that all related TSs are up to date or that the relevant meeting passed Phase 10 Task 2. An error reading Phase 10 state for CR causes V-4 to report FAIL along with the reason.

V-5 compares actual collection dimensions with the encoder declaration. Matching dimensions alone do not identify a model. It accepts a 404 for a missing collection because the loader creates it. For CR, V-7 checks the collector file and TSG FTP access. CR-0 checks the portal refresh result.

Full completion is recorded for the current run’s processed targets after at least one post-run CQ other than SKIP, a PASS for all such results, successful report saving, and successful validator shutdown. SKIP is counted separately from FAIL. A target with a FAIL, empty results, only SKIP results, or an exception remains incomplete for retry. Its result contributes to the final status and exit code. TS and TR targets with an incomplete status are collected again on the next `--auto` run even if the remote version is unchanged, so the KG and vector updates can proceed. Completing Task 0 alone is distinct from completing the whole pipeline.

State, history, and CQ reports use a temporary serialized file and `os.replace`. Phase 10 and Phase 11 CLIs for the same repository, user, and WG share an execution lock. An overlapping run is refused before reading state. The state manager also refuses to save state that another run changed after it was read. This lock does not cover separate checkouts or manual loading commands. Run tasks that update the same database sequentially. `--dry-run` does not write log directories or files, history, or state. It can perform read-only requests such as TS and TR FTP checks.

The default Phase 11 state file is `logs/tsg/RAN/formal/RAN4/phase-11/phase11_state.json`.
See the [configuration and state guide](step1_config-state.md) for Phase 10 state and explicit path precedence.
The paths and figures below are from the records inspected at the time of review.

## Saved records inspected

| Record | Direct observations |
|---|---|
| `config/phase11_state.json` | The two TS entries, one TR entry, and CR ALL entry were in progress. 38.133 recorded Tasks 0, 1, and 2. 38.175 recorded Task 1. 38.803 recorded Tasks 1 and 2. CR ALL recorded Task 1. There were no TS-3 records. |
| `logs/tsg/RAN/formal/RAN4/phase-11/update_history.json` | 30 entries and eight distinct `run_id` values: 15 TS, eight TR, and seven CR. 16 SUCCESS, ten FAILED, and four PARTIAL. All scenarios were manual. |
| CQ messages in history | N/A: 9. 4/5 PASS: 4. 5/5 PASS: 3. 2/2 PASS: 1. 4/4 PASS: 2. 3/3 PASS: 7. 2/3 PASS: 4. |
| Phase 11 log directory at review time | Only `update_history.json` and `cq_test_dataset.json` were present. There were no individual run reports or log directories. |
| Local inputs | 100 TR-number directories. CR CSVs for Rel-15 through Rel-20 totaled 11,045 rows (1,218, 2,639, 3,119, 2,850, 947, and 272). |
| Read-only Qdrant checks | 28,150 TS, 183,774 CR, and 12,881 TR points. All collections were green and used 1024-dimensional vectors with Cosine distance. Indexed counts were 27,876, 181,504, and 0, respectively. |

A historical PASS is a saved run message, not a loading result from the current changes. The first two TS-0 dry-runs recorded task SUCCESS and overall FAILED. The next full dry-run recorded overall SUCCESS even though TS-1 had NO_DATA and a failure list, and TS-2 was skipped. One record shows TS-1 NO_DATA and 5/5 PASS. Individual reports were unavailable, so the reasons for failure and the verdicts of individual CQs could not be established.

One failed TS-1 run for 38.133 deleted 9,900 Sections, 6,455 Tables, and 224 Figures and created none. A subsequent successful run deleted and created 10,936, 7,127, and 231, respectively. The TS-2 creation count changed from 187 to 7,304. The review did not retest why. For 38.803, TR-2 had four PARTIAL runs and then succeeded with 207 points created. The last rerun deleted and created 207. For CR RAN4#117, five runs failed with an empty stage list, one failed after completing two CR-1 stages, and one succeeded with four stages completed. No runs recorded actual CR-2 or TS-3 completion. 38.175 was present in state only and was absent from the run history.

The review did not run all 28 TSs and 100 TRs or verify idempotency. The current CR-2 count is `null` because point counts were not measured. The review did not remeasure the Neo4j results or actual CQs.

## CQ implementation

There are 28 implemented CQs: 11 for TS, seven for CR, and ten for TR. TS-3 checks that the selected TS has Section nodes and that item entities use the definition links required by their classes. Required relationships and allowed targets follow the ontology. Zero item entities for the selected TS is allowed. This scope is narrower than a full WG integrity check. The five proposed idempotency CQs are not implemented. TS-C2, CR-C2, TR-C2, CR-K3, TR-C3, TR-K2, and TR-K3 always report SKIP. CR-K1 reports PASS when at least one CR in the matching CR Packs has `reasonForChange`. It reports SKIP only if no CR Pack contains the target meeting’s CRs. Metadata CQs inspect the first ten points. The TS orphan CQ inspects the first 100. Some CR file and point CQs cover the entire input or collection and are not limited to one meeting. See [Step 5](step5_post-validation.md) for the verdict rules and limits.

## Usage

Run these commands from `scripts/tsg/RAN/formal/RAN4/phase-11/`.

```bash
python -m pipelines.ts_pipeline 38.133 --validate-only
python -m pipelines.ts_pipeline --auto --dry-run
python -m pipelines.tr_pipeline 38.803 --task 0 --dry-run
python -m pipelines.cr_pipeline 'RAN4#117' --task 0 --dry-run
```

TS accepts `--task` values 0, 1, 2, and 3. CR and TR accept 0, 1, and 2. `--auto` cannot be used with an explicit target, `--task`, or `--validate-only`. See [execution control](step4_pipeline-cli.md) for the TS-3 execution scope and the distinction between task success and full completion. TR `--auto` scans only TRs in local input directories. It does not find new numbers across the FTP archive. A new TR absent from the TRImpact CSV goes through the existing operator confirmation when `--auto` is actually executed. CR auto-detection selects meetings completed in Phase 10 that do not have meeting-specific completion in Phase 11. The earlier CR state review contained only an in-progress `ALL` record. Check the current meeting-specific completion records before relying on automatic detection.

## Documentation and verification scope

- [Step 1: Configuration, state, and shared modules](step1_config-state.md)
- [Step 2: Collection](step2_collect-tasks.md)
- [Step 3: Pre-validation](step3_pre-validation.md)
- [Step 4: Execution control](step4_pipeline-cli.md)
- [Step 5: Post-run CQs](step5_post-validation.md)

The review tested failure paths with temporary files, test ZIPs, task doubles, and mock Qdrant responses. Original state and history bytes were preserved. It did not measure Neo4j or Qdrant loading, live FTP collection, GPU embedding, or rerun idempotency.
