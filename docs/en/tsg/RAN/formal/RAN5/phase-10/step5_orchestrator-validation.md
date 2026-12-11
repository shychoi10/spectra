# Task 5 — Orchestration and validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-10/step5_orchestrator-validation.md)

This document describes the RAN5 preflight checks and CQ validation procedure. Interpret the result together with the selected meeting and its run conditions.

Integrate the V-1 through V-4 preflight checks from Spec §4.1 and the CQ post-validation from §5.3 into the Meeting Pipeline.

## Design (Spec §4.1 and §5.3)

### V-1 — Check KG and VDB connections (preflight)

Verify that Neo4j and Qdrant are reachable before starting the pipeline. Refuse the run if either connection fails.

| Target | Check | On failure |
|------|----------|---------|
| Neo4j | Run Cypher `RETURN 1` | Refuse the run and report the connection error |
| Qdrant | Call `get_collections()` | Refuse the run and report the connection error |

### V-4 — Verify the vector space

Call `check_embedding_space()` in `validation/pre_check.py` only when Task 4 is part of the run. Compare the actual vector dimension for `ran5_tdoc_chunks` in Qdrant with the declared encoder dimension. Stop if the values differ, the encoder dimension is undeclared, or Qdrant is unreachable. If the collection does not exist, log that fact and pass the check.

### §5.3 CQ — Post-validation queries

Automatically check KG and VDB state after completing the pipeline.

| CQ | Purpose | Query type |
|----|------|----------|
| CQ-K1 | Verify that the Meeting node exists | Cypher |
| CQ-K2 | Check the TDoc count | Cypher |
| CQ-K2a | Check other Phase 1 nodes (Company, Contact, WorkItem, AgendaItem, Release, Spec) | Cypher |
| CQ-K3 | Check the Resolution count | Cypher |
| CQ-K3a | Check Summary and SessionNotes | Cypher |
| CQ-K3b | Check embedded content (Figure, Table, Chart) | Cypher |
| CQ-K4 | Check the integrity of TDoc-to-Meeting relationships | Cypher |
| CQ-K5 | Check for duplicate TDocs | Cypher |
| CQ-K6 | Check for duplicate Resolutions | Cypher |
| CQ-V1 | Check the VDB point count | Qdrant filter |
| CQ-V2 | Check the integrity of required metadata | Qdrant scroll |
| CQ-V3 | Account for KG–VDB join keys | Cypher and Qdrant comparison |
| CQ-V4 | Check for duplicate VDB points | Qdrant scroll |

CQ-K3a queries Summary and SessionNotes, and CQ-K3b queries Figure, Table, and Chart. The RAN5 Phase 2 loader creates Conclusion, Table, and Figure, so interpret zero counts for Summary, SessionNotes, and Chart in light of the loader’s actual output. K3a and K3b currently pass a zero count if the database returned a query result.

### Integrated workflow

```
V-0 (verify actual target) → V-1 (connection check) → V-2 (parameters) → V-4 (vector space, when Task 4 runs) → V-3 (single-task prerequisites)
→ Run tasks → Full runs (A and C) evaluate CQs and record results → On success, mark the meeting complete and record the outcome
```

## Spec mapping

| Spec item | Implementation |
|----------|------|
| §4.1 V-1 | `pre_check.py` — Neo4j `RETURN 1` and Qdrant `get_collections()` |
| §4.1 V-4 | `validate(tasks=...)` — calls `pre_check.check_embedding_space()` when Task 4 is selected |
| §5.3 CQ-K1 through K6, K2a, K3a, K3b | `post_validate.py` — nine Cypher validation queries |
| §5.3 CQ-V1 through V4 | `post_validate.py` — four Qdrant validation queries |
| §4.1 Validation mode | `--dry-run` — skips V-1 and subprocesses and leaves state unchanged |
| §5.3 Standalone mode | `--validate-only` — runs only the CQs, without running the pipeline |

## Output files

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-10/validation/pre_check.py` | V-1 connection checks (Neo4j and Qdrant) and V-4 vector-space check (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN5/phase-10/validation/post_validate.py` | §5.3 CQ validation queries |
| `scripts/tsg/RAN/formal/RAN5/phase-10/pipelines/meeting_pipeline.py` | Integrates V-1, V-4, and CQ validation into the existing pipeline |

## Usage

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-10

# Run CQ post-validation only for a meeting already processed
python3 -m pipelines.meeting_pipeline RAN5#110 --validate-only

# Run the full pipeline with the V-1 check and CQs (default)
python3 -m pipelines.meeting_pipeline RAN5#111
```

## RAN5 execution history

The existing `validation_RAN5_110.json` records 13 passing CQs for RAN5#110. All 98 entries in the accumulated `update_history.json` are scenario B runs of a single task and show `N/A` for the CQ result. These historical records are separate from current validation. See [pipeline execution history](step4_meeting-pipeline.md#execution-history-e2e) for the counts and run scope.

## Quality improvements

| ID | Issue | Change |
|----|------|------|
| W-2 | `pre_check.py` did not close the Neo4j/Qdrant driver on exception | Used a `try/finally` block |
| W-3 | CQ-K2a, K3a, and K3b were missing | Added three CQ methods |
| W-4 | `fail_task()` left failed tasks in `tasks_completed` | Remove the failed task from that list |
| CQ relationship names | Cypher in K2a, K3a, and K3b used names that differed from the Neo4j schema | Match the ontology TTL names |
| Idempotent close | Closing `post_validate.py` twice raised an error | Set `self._driver = None` |
| dotenv | Neo4j authentication failed because `config_loader.py` did not load `.env` | Added `load_dotenv(PROJECT_ROOT / ".env")`. |

## Current read checks and open decisions

Neo4j preflight and post-validation now read the whole result in a read transaction on a READ session. The Cypher and CQ criteria are unchanged. The vector configuration check returns an error result when response types, fields, or the size are invalid. The earlier #110 result shows 4,928 points, 1,540 KG TDocs, 1,417 VDB TDocs, and 123 TDocs in the KG only. These are not results of rerunning the current code against the current databases. The earlier decision to accept one very large source document does not establish how the current code would categorize that case.

The following are pending decisions: whether K2 should keep a one-or-more threshold or compare to the input count specified in the design, the omission of WorkingGroup from K2a, zero-count passes in K3a and K3b, K4 passing with no candidates, V2 omitting points outside its filter, V4 excluding points without a chunkId, and earlier CQ results being lost when a validation batch raises an exception. A failed CQ or an ERROR now blocks full completion and reports `partial` with exit code 1.
