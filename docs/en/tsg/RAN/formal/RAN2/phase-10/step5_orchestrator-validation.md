# Task 5 — Orchestration and validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/step5_orchestrator-validation.md)

This page describes connection and embedding space checks before the RAN2 meeting pipeline, and CQ checks afterward. The review did not rerun live CQs.

## Preflight checks

V-0 compares the configured database targets with the loaders' actual targets. V-1 sends `RETURN 1` to Neo4j and checks whether `get_collections()` succeeds in Qdrant. It does not check for a particular TDoc collection. The Neo4j check reads its result in an `execute_read` callback on a READ session. Preview skips the V-1 connection probes.

V-2 checks the meeting ID format and the configured range #93 through #135. V-3 checks the state file for completed prerequisites before a single-task run. In the implementation, Task 4 requires Task 1 and Task 2. This differs from the Task 1 requirement stated in Spec §§3.0 and 3.4. V-3 checks both tasks as implemented.

When Task 4 is included, V-4 compares the vector dimensions reported by Qdrant with the declared encoder dimensions. An absent collection still passes. Connection or JSON errors, malformed responses, and dimension conversion errors cause rejection. Equal dimensions alone cannot establish that two models match. A previous GET returned 1,138,334 points with 1024 dimensions and Cosine distance for `ran2_tdoc_chunks`.

## CQ checks and record order

Scenarios A and C perform preflight checks and Tasks 1–4, run CQs and save results, close the validator, and then write completion state and success history. A run is complete only when at least one CQ result exists and all pass. A CQ FAIL or ERROR records `partial` and returns exit code 1.

| CQ | Implementation check | Remaining question about the criterion |
|----|----------------------|----------------------------------------|
| K1 and K2 | Meeting exists and TDocs are counted | K2 checks for a positive count rather than a match with the Task 1 count specified in the Spec |
| K2a | Counts the Phase 1 reference nodes | Does not count WorkingGroup nodes |
| K3, K3a, and K3b | Counts resolutions, summaries, and embedded content | The Spec excludes RAN2 K3a and K3b. The implementation passes them when a result row exists, regardless of its count, and fails when there is no row |
| K4 | Checks TDoc links to Meeting | The candidate scope and criteria for missing links remain unchanged |
| K5 and K6 | Checks duplicates | Still counts matched paths rather than nodes |
| V1 and V2 | Checks point counts and required metadata | The meetingId filter hides points that lack this key |
| V3 | Counts KG-only and VDB-only keys with evidence on disk | The actual cross-database CQ was not rerun |
| V4 | Checks duplicate chunk IDs | Missing, blank, malformed, or duplicate chunk IDs fail. An empty result can still pass |

The review did not change the CQ Cypher or decision expressions. The query returns materialized results from `execute_read` in a READ session, and the validator closes file handles used for reading documents. If an exception interrupts the list construction for a query group, individual results already calculated for that group are left out of the report. A failure entry is recorded for the entire group.

## Earlier inspection record

The review read all of `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json`. The 26 records comprise 24 success and two partial, and 24 scenario B and two scenario A runs. All CQ entries are N/A. Only this file is in the log directory, so previous `pipeline.log` and `validation_report.json` files were unavailable for rechecking.

This history does not substantiate the older 12/13 PASS or the two CQ-V3 FAIL results attributed to trailing spaces. The prior documentation's 53 resolutions and expected CQ counts do not represent new measurements. This review does not certify a Phase 6 fix or the presence or absence of trailing whitespace in actual payloads.

## Commands

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only --dry-run
python3 -m pipelines.meeting_pipeline RAN2#135
```

The default configuration directory is this phase's `config/`. Give `--config` an absolute directory path or a directory relative to this phase. A validation-only preview reads the database without creating the validation report or log directory.

The review passed 39 regression checks and two archive listing checks with temporary data and fake clients, plus 120/120 shared embedding space checks. It did not run real downloads, conversions, loads, or live CQs.
