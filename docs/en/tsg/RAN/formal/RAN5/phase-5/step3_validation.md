# Step 3: Validate the CQs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-5/step3_validation.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

`validation/01_validate_cq_cypher.py` runs the 18 CQs from Step 1 §4 of the design specification (dataset: `logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json`) against RAN5's Neo4j instance (7691). It writes the results to `cq_cypher_results.json`.

## Result Criteria

| Result | Condition |
|--------|-----------|
| PASS | The row count meets or exceeds `expected_min_rows`. |
| WARN | The row count is positive but below `expected_min_rows`. |
| FAIL | The query returns zero rows when `expected_min_rows` is positive, or additional checks (`cq_anchor_guard.guard_defects`) identify a defect. |
| ERROR | The Cypher query raises an exception. |

The validator exits with code 0 only when all CQs pass, and code 1 otherwise. The additional checks verify the existence of Cypher identifiers, labels, relationships, and properties. They evaluate any explicit `nonnull` and `nonzero` conditions against values in the returned rows. CQs without value conditions rely on row counts and identifier and schema checks.

## Results

The archived result recorded 18 of 18 passes. The table shows the row counts from that run. Use a new result file to check a current graph.

| CQ | Question | Rows | Minimum |
|----|----------|------|---------|
| CQ1-1 | All RAN5 TRs | 3 | 3 |
| CQ1-2 | Scope of 38.903 | 1 | 1 |
| CQ1-3 | Conclusions of 38.918 | 1 | 1 |
| CQ1-4 | TRs with Completed status | 3 | 3 |
| CQ2-1 | Technical specifications affected by 38.903 | 5 | 5 |
| CQ2-2 | ImpactType of 38.905 | 3 | 1 |
| CQ2-3 | TRs with ExtendSection impacts | 2 | 2 |
| CQ2-4 | NoChange TRs | 1 | 1 |
| CQ2-5 | TRs that affected 38.521-1 | 2 | 1 |
| CQ3-1 | Technical specifications affected by 38.903 | 5 | 5 |
| CQ3-2 | Technical specifications affected by 38.905 | 3 | 3 |
| CQ3-3 | Findings from 38.918 (NoChange) | 1 | 1 |
| CQ4-1 | TRs targeting Rel-19 | 2 | 1 |
| CQ4-2 | TRs that affected 38.521-1 and their impact types | 2 | 1 |
| CQ4-3 | TRs that affected 38.533 and their impact types | 1 | 1 |
| CQ5-1 | TRs cited by 38.903 | 0 | 0 |
| CQ5-2 | TRs that cite 38.905 | 0 | 0 |
| CQ5-3 | Most-cited TRs | 0 | 0 |

## Why the CQ5 Group Passes with Zero Rows

The three reports do not cite each other in their References sections (design specification P5-V09). The graph therefore has no `REFERENCES_TR` relationships and has no such relationship type. The dataset defines `expected_min_rows: 0`, `allow_zero: true`, and `absent_by_design: ["relationship:REFERENCES_TR"]` for the three CQ5 queries and records the reason in `absent_by_design_basis`. The additional check accepts this declared absence. If citations appear and the loader creates that relationship, the check detects a relationship declared absent by design and fails. At that point, update the declarations and minimum row counts to reflect the new input.

## Run the Validator

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/validation/01_validate_cq_cypher.py
```

| File | Location |
|------|----------|
| CQ dataset | `logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json` |
| Results | `logs/tsg/RAN/formal/RAN5/phase-5/cq_cypher_results.json` |

## Related Documents

- [Phase 5 Overview](README.md)
- [Step 1: Parse TRs](step1_tr_parsing.md)
- [Step 2: Load into Neo4j](step2_neo4j_loading.md)
