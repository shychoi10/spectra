# Step 3: Preflight checks V-0 to V-7

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-11/step3_pre-validation.md)

`run_pre_checks` in `validation/pre_check.py` collects the results below. If a check fails, the CLI exits 1 before starting any task.

| Check | Current behavior |
|---|---|
| V-0 | For full builds and tasks that write to the databases, validate custom connections and registered collections and pass them to the loaders. Skip this check for collection-only Task 0. |
| V-1 | Connect to Neo4j and list Qdrant collections, then close the connections. |
| V-2 | Check the TS scope, meeting ID, and TR number format for the explicit targets. |
| V-3 | For a standalone task with a target, check that its immediate predecessor is complete. Tasks 0 and 1 have no immediate prerequisite. For TS-3 without an explicit number, resolve the configured scope and check TS-2 completion for each target. |
| V-4 | For CRs and TRs, check that at least one TS-1 completed. For CRs, also check for a meeting processed by Phase 10. |
| V-5 | When a vector DB task is included, compare the actual collection dimension with the encoder declaration. |
| V-6 | For a TR run, check that the mapping CSV exists. |
| V-7 | For collection runs, check TS and TR FTP access. For CRs, check that the collector file exists and the TSG FTP endpoint is accessible. |

V-4 does not require the latest execution for all related TS documents or completion of Phase 10 Task 2 for that specific meeting. It reports a V-4 failure if it cannot read Phase 10 state. CR V-7 tests for the collector file and TSG FTP access, while CR-0 creates or updates the Portal CSV. The RAN3 design rule R-V4-SOFT permits a minimum of one TS-1. The current implementation has no `missing_section_warnings`, 5% PARTIAL threshold, or `--strict-section-binding` switch. Those escalation criteria remain design-only.

## Database target settings

Phase 11 reads the Neo4j URI, username, and password and the Qdrant host and port from configuration, then passes them to its loaders. Neo4j uses URI schemes in the `bolt` and `neo4j` families and the `neo4j` database. The runner rejects connections to another WG's default local Neo4j port, including when the host is spelled differently as localhost or a loopback address. Confirm that any custom remote address points to this WG's database.

Set collection names under `qdrant.collections` and register them in the local embedding registry. You can choose a new name. Default names reserved for a different WG or document kind are unavailable. Task 0 skips V-0 but still runs V-1 connectivity checks for both databases.

## Vector dimensions

V-5 runs for a full build, `--auto`, and `--task 2`. It compares the per-collection entry in `scripts/common/common/embedding_registry.py` with the single-vector dimension returned by Qdrant. Equal dimensions alone do not establish that the models match.

An HTTP 404 passes this check because there is no collection to compare. Other HTTP errors, connection errors, undeclared collections, named vectors, or a dimension mismatch fail. Invalid JSON structure or dimension values produce a failed check instead of an unhandled exception. V-0 first verifies that the custom collection is registered locally and does not claim a default name reserved for another kind of data.

The shared test `scripts/tsg/RAN/formal/common/phase-11/test_embedding_space_gate.py` uses synthetic responses to check dimensions and error handling. The recorded 375 of 375 passes came from that synthetic test run. See the [README](README.md) for the read-only collection observations from the review.
