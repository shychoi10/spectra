# Task 5 — Orchestration and validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/step5_orchestrator-validation.md)

The meeting pipeline integrates V-0 target matching, Spec §4.1 preflight checks V-1 through V-4, and the post-build CQs in Spec §5.3.

## Design (Spec §§4.1 and 5.3)

### V-0 — Match configuration to actual load targets

Before connecting, collecting, or saving state, compare the configured query target with the database each task loads. Tasks 2 and 3 use the working group's default Neo4j address, and Task 4 uses Qdrant at localhost:6333. Follow [Task 2](step2_config-system.md) for configuration.

### V-1 — Check database connections

Before running the pipeline, check access to both Neo4j and Qdrant. Connection failure blocks execution.

| Target | Check | On failure |
|--------|-------|------------|
| Neo4j | Run Cypher `RETURN 1` | Refuse the run and report the connection error |
| Qdrant | Call `get_collections()` | Refuse the run and report the connection error |

### V-4 — Check the embedding space

Call `check_embedding_space()` in `validation/pre_check.py` only when Task 4 is included. Compare the actual Qdrant vector dimensions of `ran1_tdoc_chunks` with those declared for its encoder. A mismatch, missing declaration, or inability to reach Qdrant blocks the run. A missing collection is logged and passes.

### §5.3 CQ — Post-build queries

Automatically check Neo4j and Qdrant after the pipeline runs.

| CQ | Purpose | Query type |
|----|---------|------------|
| CQ-K1 | Check that the Meeting node exists | Cypher |
| CQ-K2 | Check the TDoc count | Cypher |
| CQ-K2a | Check other Phase 1 nodes (Company, Contact, WorkItem, AgendaItem, Release, Spec) | Cypher |
| CQ-K3 | Check the Resolution count | Cypher |
| CQ-K3a | Check Summary and SessionNotes | Cypher |
| CQ-K3b | Check embedded content (Figure, Table, Chart) | Cypher |
| CQ-K4 | Check TDoc–Meeting relationships | Cypher |
| CQ-K5 | Check for duplicate TDocs | Cypher |
| CQ-K6 | Check for duplicate Resolutions | Cypher |
| CQ-V1 | Check the number of vector points | Qdrant filter |
| CQ-V2 | Check required metadata | Qdrant scroll |
| CQ-V3 | Count shared and unmatched KG/VDB keys, with reasons for records not indexed | Cypher and Qdrant cross-check |
| CQ-V4 | Check for duplicate vector points | Qdrant scroll |

### Integrated sequence

```
V-0 (actual targets), V-1 (connections), V-2 (parameters), V-4 (embedding space when Task 4 runs),
and V-3 (prerequisites for a single task).
Run tasks. Full runs (A and C) run CQs and save results. Passing runs record completion and success history.
```

The current `run_all()` records completion only after all CQs pass, results are saved, and the validator closes. CQ failures or errors record `partial` and return exit code 1. Neo4j query results are read during `execute_read()` on READ sessions.

## Spec mapping

| Spec item | Implementation |
|-----------|----------------|
| §4.1 V-1 | `pre_check.py` — Neo4j `RETURN 1` and Qdrant `get_collections()` |
| §4.1 V-4 | `validate(tasks=...)` calls `pre_check.check_embedding_space()` when Task 4 is present |
| §5.3 CQ-K1 through K6, K2a, K3a, and K3b | Nine Cypher validation queries in `post_validate.py` |
| §5.3 CQ-V1 through V4 | Four Qdrant validation queries in `post_validate.py` |
| §4.1 Preview mode | `--dry-run` skips V-1 and subprocesses and leaves state unchanged |
| §5.3 Independent run | `--validate-only` runs CQs without the pipeline |

## Outputs

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/validation/pre_check.py` | V-1 checks Neo4j and Qdrant connectivity, and V-4 checks the embedding space (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN1/phase-10/validation/post_validate.py` | §5.3 CQ validation queries |
| `scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py` | Integrates V-1, V-4, and CQs into the existing pipeline |

## Commands

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# Run post-build CQs for a previously processed meeting
python3 -m pipelines.meeting_pipeline RAN1#122b --validate-only

# Run the full pipeline, including V-1 and CQs (default)
python3 -m pipelines.meeting_pipeline RAN1#123
```

## Earlier validation

### Unit checks

- Both pre_check and post_validate imported and exposed the expected data structures.
- PreCheckResult evaluated all_ok=False when Neo4j was OK and Qdrant failed.
- ValidationReport tallied passes and failures correctly.
- skip_connections returned all_ok=True with V-1 skipped.

### V-1 connectivity checks

- The check detected connection refused and reported the correct error when Neo4j or Qdrant was down.
- Dry-run mode skipped V-1 and allowed `validate()` to pass.

### Integration checks

- A scenario C dry run detected one meeting, skipped V-1, previewed Tasks 1–4, and finished. State retained 58 entries.
- V-2 correctly rejected out-of-range RAN1#200.
- `--validate-only` attempted to run CQs and reported FAIL because the server was not running, as expected.

### CQ results for RAN1#124b (historical)

The table reproduces the earlier documented scenario A run for `RAN1#124b`. The original per-meeting report is no longer on disk. `update_history.json` retains only one `13/13 PASS` summary. The review did not remeasure individual values. `--validate-only` can run a new evaluation, but this does not establish that the earlier table was reproduced.

| CQ | Check | Recorded value |
|----|-------|----------------|
| K1 | Meeting node exists | 1 |
| K2 | TDoc count | 1,729 |
| K2a | Other Phase 1 nodes | Company=96, Contact=269, WI=52, AI=64, Rel=5, Spec=7 |
| K3 | Resolution count | 329 |
| K3a | Summary and SessionNotes | Summary=123, SessionNotes=23 |
| K3b | Figure, Table, and Chart | Figure=1, Table=35, Chart=0 |
| K4 | TDoc–Meeting relationship integrity | candidates=1,729, linked=1,729, unlinked=0 |
| K5 | Duplicate TDocs | 0 |
| K6 | Duplicate Resolutions | 0 |
| V1 | Vector point count | 24,699 |
| V2 | Required metadata integrity | total=24,699, missing=0 |
| V3 | KG/VDB keys and reasons for missing points | kg=1,729, vdb=1,661, vdb_only=0, kg_only=68 (23 not submitted, 43 outside parser scope, 2 empty text) |
| V4 | Duplicate vector points | total=24,699, unique=24,699, dup=0 |

V3 does not require equal counts. It checks for a verifiable reason for each of the 68 KG-only records. An unexplained remainder or a missing corpus tree for classification results in FAIL.

### CQ results for RAN1#123 (historical)

These figures were reported before the measurement above. The original evidence from that time was not committed, and the review did not reproduce the results with `RAN1#123`. This is a historical record. V3 lists only `vdb_only=0` because the check measured one direction. It did not count reasons for the 80 KG-only records that were not indexed.

| CQ | Check | Value reported at the time |
|----|-------|----------------------------|
| K1 | Meeting node exists | 1 |
| K2 | TDoc count | 1,419 |
| K2a | Other Phase 1 nodes | Company=91, Contact=225, WI=74, AI=50, Rel=6, Spec=11 |
| K3 | Resolution count | 328 |
| K3a | Summary and SessionNotes | Summary=98, SessionNotes=16 |
| K3b | Figure, Table, and Chart | Figure=1, Table=67, Chart=0 |
| K4 | TDoc–Meeting relationship integrity | linked=1,419, unlinked=0 |
| K5 | Duplicate TDocs | 0 |
| K6 | Duplicate Resolutions | 0 |
| V1 | Vector point count | 17,164 |
| V2 | Required metadata integrity | missing=0 |
| V3 | Match KG and VDB keys (as named at the time) | kg=1,419, vdb=1,339, vdb_only=0 |
| V4 | Duplicate vector points | dup=0 |

## Quality improvements

| ID | Issue | Fix |
|----|-------|-----|
| W-2 | `pre_check.py` missed closing Neo4j and Qdrant drivers after an exception | Added `try/finally` |
| W-3 | CQ-K2a, K3a, and K3b were unimplemented | Added three CQ methods |
| W-4 | `fail_task()` did not remove a failed task from `tasks_completed` | Added logic to remove the failed task |
| CQ relationship names | K2a, K3a, and K3b used Cypher relationship names that differed from Neo4j | Corrected relationship names using the TTL schema |
| Idempotent close | Calling close twice in `post_validate.py` caused an error | Added `self._driver = None` |
| dotenv | `config_loader.py` did not read `.env`, causing Neo4j authentication errors | Added `load_dotenv(PROJECT_ROOT / ".env")` |
