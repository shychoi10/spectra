# Step 3: Query Interface

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-1/step3_query-interface.md)

## Overview

Validate the Phase 1 knowledge graph by running 25 Cypher queries from the CQ dataset directly against RAN4's Neo4j instance (`bolt://localhost:7690`). This check runs without an LLM.

## File Locations

- Question dataset: `logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json`
- Results: `logs/tsg/RAN/formal/RAN4/phase-1/cq_cypher_results.json`
- Validator: `scripts/tsg/RAN/formal/RAN4/phase-1/validation/01_validate_cq_cypher.py`
- Identifier and schema checks: `scripts/tsg/RAN/formal/common/cq_anchor_guard.py`

## Result Criteria

Run each CQ and count its returned rows. The minimum count is `expected_min_rows` in the dataset, or 1 if omitted.

| Result | Condition |
|--------|-----------|
| PASS | The row count meets or exceeds the minimum and the identifier and schema checks find no issues. |
| NO_DATA | The query returns no rows and the identifier and schema checks find no issues. |
| FAIL | The query returns at least one row but falls below the minimum, or the identifier or schema check finds an issue. |
| ERROR | The query raises an exception. |

The identifier and schema checks verify that identifiers named in the query, such as meeting numbers, TDoc numbers, and release names, exist in the graph. They also verify labels, relationships, and properties against the graph schema. The script exits with code 0 only when all 25 queries pass.

## Recorded Results

| Result | Count |
|--------|-------|
| Total CQs | 25 |
| PASS | 25 |
| FAIL | 0 |
| NO_DATA | 0 |
| ERROR | 0 |

The result file's `metadata` contains only `validated_at` and `neo4j_uri` and does not record a dataset hash. An earlier review ran the same dataset against Neo4j with result-file writes disabled and confirmed all 25 passes. The documentation review did not query the service again.

## Dataset Structure

The questions fall into seven groups: CQ1-1–1-5, CQ2-1–2-3, CQ3-1–3-3, CQ4-1–4-2, CQ5-1–5-5, CQ6-1–6-5, and CQ7-1–7-2. Individual questions have no `category` field.

The dataset uses different question numbers and wording from the 25 CQs in Step 1 §3 of the [design specification](design-spec/tdoc_ontology_specs(Tdoc_list).md) (CQ1-1–1-9, CQ2-1–2-7, CQ3-1–3-6, and CQ4-1–4-3). A result of 25/25 therefore verifies the dataset queries against the minimum row counts on the queried graph. It does not verify the design specification's CQ list.

Keep these details in mind when interpreting the results.

- CQ2-1, CQ5-3, CQ6-1, CQ6-2, CQ6-4, CQ6-5, CQ7-1, and CQ7-2 return only `count()` without a grouping key. Such queries return a single row even when the count is zero, so the row count cannot classify them as FAIL or NO_DATA. Separate identifier and schema checks verify fixed values such as `Rel-18` in CQ2-1 and `RAN4#117` in CQ6-1, along with label names.
- CQ3-1 asks how RAN4 #113 TDocs are distributed by agenda item, but its query returns the 10 agenda items with the most TDocs across all meetings.
- CQ2-3 asks for TDocs related to a particular work item, but its query counts the five work items with the most TDocs.
- CQ5-1 counts nodes by label, including nodes from other phases loaded into the same database.

## Run the Validator

```bash
python3 scripts/tsg/RAN/formal/RAN4/phase-1/validation/01_validate_cq_cypher.py
# Summary: {'PASS': 25, 'FAIL': 0, 'NO_DATA': 0, 'ERROR': 0}
```

The command rewrites the results file. It resolves the address through `bolt_uri("RAN4")` in `scripts/common/common/axis.py`, which defaults to `bolt://localhost:7690`. The `NEO4J_URI` environment variable does not change this validator's target. If you need a different address, confirm it serves RAN4 and check the registry and caller together.
