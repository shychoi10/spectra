# Step 3: Query interface

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-1/step3_query-interface.md)

## Overview

Validate the RAN3 Phase 1 knowledge graph with 25 competency questions (CQs). The Neo4j Python driver runs Cypher directly for deterministic, reproducible results. This path uses neither an LLM nor an external embedding API, in line with AGENTS.md §1.2.

## Technology stack

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python driver |
| Neo4j port | 7689 (RAN3) |

## Validation results (recorded in `cq_cypher_results.json` metadata)

The saved run timestamp is `2026-10-20T16:20:14.200528` and its `dataset_hash` is `ea0e3864d11090bb`.

| Metric | Result |
|--------|--------|
| PASS | 25 (100%) |
| NO_DATA | 0 |
| FAIL | 0 |

### Results by category

The categories below are the dataset's literal `category` values.

| Category | CQ | Count | Result |
|----------|----|------:|--------|
| CQ1_Tdoc기본검색 | CQ1-1 to CQ1-9 | 9 | 9/9 PASS |
| CQ2_Tdoc관계추적 | CQ2-1 to CQ2-7 | 7 | 7/7 PASS |
| CQ3_회사경쟁사 | CQ3-1 to CQ3-6 | 6 | 6/6 PASS |
| CQ4_히스토리요약 | CQ4-1 to CQ4-3 | 3 | 3/3 PASS |

### Resolved NO_DATA cases

| CQ | Cause | Resolution |
|----|-------|------------|
| CQ2-6 | No postponed TDocs at meeting #130 | The CQ passed after its target meeting was changed. |
| CQ4-3 | No not-treated TDocs under agenda item 8.1 at meeting #130 | The CQ passed after the dataset was corrected. |

> The earlier count of 23 PASS and 2 NO_DATA predates the CQ dataset corrections. The saved run recorded 25 PASS. The authoritative record is the metadata in `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json`.

## CQ dataset changes

| CQ | Cause | Correction |
|----|-------|------------|
| CQ1-9 | AgendaItem has no meetingNumber property | Query through Tdoc. |
| CQ2-3 | R3-258479 has no REPLY_TO edge | Change the test CR to R3-241518. |

## Log files

| File | Description |
|------|-------------|
| `logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json` | Dataset with 25 CQs |
| `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json` | Cypher validation results |
| `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` | JSON-LD validation report |

## Run

```bash
# Run after checking that RAN3 Neo4j is listening on port 7689
python3 scripts/tsg/RAN/formal/RAN3/phase-1/validation/01_validate_cq_cypher.py
```

The runner fixes the input dataset and output path to the two JSON files listed under Log files.

It executes each CQ's Cypher query in order. `scripts/tsg/RAN/formal/common/cq_anchor_guard.py` also verifies that the query's identifiers, labels, relationships and properties exist in the graph.

## Verdicts

| Verdict | Condition |
|---------|-----------|
| PASS | The query returns at least one row and passes identifier and schema checks. |
| NO_DATA | The query returns no rows and passes identifier and schema checks. |
| FAIL | An identifier or schema check fails, or the query raises an exception. |

The dataset has no expected row-count or key fields. Only the presence of a result row is checked. The runner exits with 0 only when every CQ passes and exits with 1 if any CQ returns NO_DATA. The saved run after the dataset corrections passed CQ2-6 and CQ4-3. Revalidate against the database and dataset in use for a current result.

## References

- `docs/tsg/RAN/formal/RAN1/phase-1/step2_database.md` (CQ validation using Cypher)
- `docs/tsg/build/standards/cq_validation_workflow.md`
