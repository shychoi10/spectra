# Step 5. Orchestrator and validation (RAN3)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/step5_orchestrator-validation.md)

The RAN3 meeting pipeline integrates the preflight checks V-1–V-4 from Spec §4.1 and the post-run competency questions (CQs) from §5.3. The 13 checks cover the same areas as RAN1 Phase-10, using Neo4j on port 7689 and the `ran3_tdoc_chunks` Qdrant collection.

## Design (Spec §4.1 and §5.3)

### V-1. Graph and vector database connections (preflight)

| Target | Check | On failure |
|--------|-------|------------|
| Neo4j (bolt://localhost:7689) | Run Cypher `RETURN 1`. | Refuse the run. |
| Qdrant (localhost:6333) | Confirm that `get_collections()` succeeds. | Refuse the run. |

### V-4. Verify the vector space

Call `check_embedding_space()` in `validation/pre_check.py` only when the run includes Task 4. The check compares the actual vector dimension of `ran3_tdoc_chunks` in Qdrant with the declared encoder dimension. It stops on a mismatch, a missing declaration, or an unreachable Qdrant server. If the collection does not yet exist, it logs that fact and passes.

### §5.3 CQ. Post-run validation queries (13)

| CQ | Purpose | Query type |
|----|---------|------------|
| CQ-K1 | Meeting node exists | Cypher |
| CQ-K2 | TDoc count | Cypher |
| CQ-K2a | Other Phase-1 nodes (Company, Contact, WorkItem, AgendaItem, Release, Spec) | Cypher |
| CQ-K3 | Resolution count (Agreement/Conclusion/WorkingAssumption) | Cypher |
| CQ-K3a | Summary and SessionNotes, including the RAN3 Summary | Cypher |
| CQ-K3b | Embedded content (Figure, Table, Chart) | Cypher |
| CQ-K4 | Integrity of TDoc-to-Meeting relationships | Cypher |
| CQ-K5 | No duplicate TDocs | Cypher |
| CQ-K6 | No duplicate Resolutions | Cypher |
| CQ-V1 | Vector point count (ran3_tdoc_chunks) | Qdrant filter |
| CQ-V2 | Required metadata integrity | Qdrant scroll |
| CQ-V3 | Graph-to-vector join keys and counts by reason for missing records | Cypher and Qdrant cross-check |
| CQ-V4 | No duplicate vector points | Qdrant scroll |

### Integrated flow

```
V-0 (verify actual targets) → V-1 (connectivity) → V-2 (parameters)
→ V-4 (vector space, if Task 4 is included) → V-3 (single-task prerequisites)
→ Run tasks → Full runs (A and C) run CQs and save results
→ If checks pass, record meeting completion and success history
```

## Spec coverage

| Spec item | Implementation |
|-----------|----------------|
| §4.1 V-1 | `pre_check.py` checks Neo4j 7689 with `RETURN 1` and Qdrant with `get_collections()`. |
| §4.1 V-4 | `validate(tasks=...)` calls `pre_check.check_embedding_space()` if Task 4 is included. |
| §5.3 CQ-K1–K6, K2a, K3a, K3b | `post_validate.py`, nine Cypher checks |
| §5.3 CQ-V1–V4 | `post_validate.py`, four Qdrant checks for ran3_tdoc_chunks |
| §4.1 Validation mode | `--dry-run` |
| §5.3 Standalone run | `--validate-only` |

## Artifacts

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/validation/pre_check.py` | V-1 connection and V-4 vector-space checks (`check_embedding_space`) |
| `scripts/tsg/RAN/formal/RAN3/phase-10/validation/post_validate.py` | 13 CQs from §5.3 |
| `scripts/tsg/RAN/formal/RAN3/phase-10/pipelines/meeting_pipeline.py` | Integrates V-1, V-4, and the CQs |

## Usage

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# Run only post-run CQ validation
python -m pipelines.meeting_pipeline RAN3#99bis --validate-only

# Run the full pipeline (default, includes V-1 and CQs)
python -m pipelines.meeting_pipeline RAN3#99bis
```

## Saved verification records and findings of this review

An earlier review's log folder contained `update_history.json` and `validation_RAN3_130.json`. All 82 history records were from Scenario B and all had CQ marked `N/A`. The #130 file reports a historical result of 12/13, with CQ-K3 failing. No execution record was found to substantiate 13/13 for #99bis, and this review ran neither an end-to-end test nor Neo4j CQ queries.

V-1 checks only that Qdrant's `get_collections()` call succeeds. It does not separately verify that `ran3_*` collections exist. The Neo4j preflight issues `RETURN 1` in a read-only session. Post-run Cypher results are also materialized as a list in a read-only transaction. Query strings and CQ criteria are unchanged.

The previous collection GET returned dimension 1024, Cosine distance, and 348,191 points. That does not establish model identity or passing CQs. A total of 39 checks using temporary data and two report candidate checks passed. Pyflakes reported no errors. No live collection, conversion, or graph/vector loading took place.

`run_all` now calls `complete_meeting()` after tasks have run, the CQs have passed, results are saved, and the validators have closed. A CQ failure or exception produces status `partial` and exit code 1. Combining `--auto` with a meeting ID, `--task`, or `--validate-only` is rejected as an argument error. Automatic failures return an appropriate exit code. The `--validate-only --dry-run` combination does not write files.

## Log location

```
logs/tsg/RAN/formal/RAN3/phase-10/{날짜}_{회의ID}/
├── pipeline.log            # Full execution log
└── validation_report.json  # CQ results and metric snapshot
```

---

## Related documents

- [README](README.md)
- [Design specification](design-spec/new_meeting_update.md)
- [Step 4. Meeting pipeline](step4_meeting-pipeline.md)
