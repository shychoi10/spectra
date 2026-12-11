# Task 5 — Orchestration and validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-10/step5_orchestrator-validation.md)

Integrate the V-1 through V-4 preflight checks from Spec §4.1 and the CQ post-validation from §5.3 into the Meeting Pipeline.

## Design (Spec §4.1 and §5.3)

### V-1 — Check KG and VDB connections (preflight)

Verify that Neo4j and Qdrant are reachable before starting the pipeline. Refuse the run if either connection fails.

| Target | Check | On failure |
|------|----------|---------|
| Neo4j | Run Cypher `RETURN 1` | Refuse the run and report the connection error |
| Qdrant | Call `get_collections()` | Refuse the run and report the connection error |

### V-4 — Verify the vector space

Call `check_embedding_space()` in `validation/pre_check.py` only when Task 4 is part of the run. Compare the actual vector dimension for `ran4_tdoc_chunks` in Qdrant with the declared encoder dimension. Stop if the values differ, the encoder dimension is undeclared, or Qdrant is unreachable. If the collection does not exist, log that fact and pass the check.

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
| CQ-V3 | Record KG–VDB join keys and reasons for skipped loads | Cypher and Qdrant comparison |
| CQ-V4 | Check for duplicate VDB points | Qdrant scroll |

### Integrated workflow

```
V-0 (verify actual target) → V-1 (connection check) → V-2 (parameters) → V-4 (vector space, when Task 4 runs) → V-3 (single-task prerequisites)
→ Run tasks → Full runs (A and C) evaluate CQs and record results → On success, mark the meeting complete and record the outcome

CQ failures and errors are reported in the run history as `partial` and return exit code 1. The pipeline marks the meeting complete only after every CQ passes, results are saved, and the validator closes.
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
| `scripts/tsg/RAN/formal/RAN4/phase-10/validation/pre_check.py` | V-1 connection checks (Neo4j and Qdrant) and V-4 vector-space check (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN4/phase-10/validation/post_validate.py` | §5.3 CQ validation queries |
| `scripts/tsg/RAN/formal/RAN4/phase-10/pipelines/meeting_pipeline.py` | Integrates V-1, V-4, and CQ validation into the existing pipeline |

## Usage

```bash
# Run CQ post-validation only for a meeting already processed
python3 -m pipelines.meeting_pipeline RAN4#119 --validate-only

# Run the full pipeline with the V-1 check and CQs (default)
python3 -m pipelines.meeting_pipeline RAN4#119
```

## Quality improvements

| ID | Issue | Change |
|----|------|------|
| W-2 | `pre_check.py` did not close the Neo4j/Qdrant driver on exception | Used a `try/finally` block |
| W-3 | CQ-K2a, K3a, and K3b were missing | Added three CQ methods |
| W-4 | `fail_task()` left failed tasks in `tasks_completed` | Remove the failed task from that list |
| CQ relationship names | Cypher in K2a, K3a, and K3b used names that differed from the Neo4j schema | Match the ontology TTL names |
| Idempotent close | Closing `post_validate.py` twice raised an error | Set `self._driver = None` |
| Authentication | Reading values from the environment | Use shared `neo4j_auth` from credentials. Never print authentication values. |

## Notes from direct review

Connection checks and post-validation Cypher read results with `execute_read` in a READ session. V-4 reports an incorrectly shaped JSON response or a nonnumeric dimension as a failed check instead of raising an uncaught exception. See the [README CQ descriptions](README.md#cq-post-validation) for draft handling in K3, expected counts in K2, zero counts in K3a and K3b, and reason categories in V3.
