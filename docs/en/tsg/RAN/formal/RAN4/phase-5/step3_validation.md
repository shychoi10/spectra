# Step 3: Validate the CQs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-5/step3_validation.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

Run Cypher for 18 competency questions (CQs) directly against RAN4's Neo4j instance (7690) to validate the Step 2 load.

## Script

`scripts/tsg/RAN/formal/RAN4/phase-5/validation/01_validate_cq_cypher.py`

## Result Criteria

| Result | Condition |
|--------|-----------|
| PASS | The row count meets or exceeds the CQ's `expected_min_rows`, and `guard_defects` is empty. |
| WARN | The row count is positive but below `expected_min_rows`, and `guard_defects` is empty. |
| FAIL | The query returns zero rows, or `cq_anchor_guard.guard_defects` identifies an identifier or schema element absent from the graph. |
| ERROR | The Cypher query raises an exception. |

The validator exits with code 1 if any CQ does not pass. The `expected_min_rows` values are 5 for CQ1-1 and CQ4-1, 10 for CQ2-5, 3 for CQ5-1, and 1 for all others.

## Recorded Results: 18 PASS, 0 WARN, 0 FAIL, 0 ERROR

| CQ | Question | Rows | Result |
|----|----------|------|--------|
| CQ1-1 | List of TRs completed in Rel-17 | 15 | PASS |
| CQ1-2 | Scope of TR 38.803 | 1 | PASS |
| CQ1-3 | Conclusions of TR 38.785 | 1 | PASS |
| CQ1-4 | List of draft TRs | 1 | PASS |
| CQ2-1 | Technical specifications affected by TR 38.803 | 4 | PASS |
| CQ2-2 | ImpactType of TR 38.860 | 1 | PASS |
| CQ2-3 | TRs that led to a NewTS | 4 | PASS |
| CQ2-4 | TRs that extended a section (ExtendSection) | 20 | PASS |
| CQ2-5 | TRs that affected TS 38.101-1 (reverse direction) | 47 | PASS |
| CQ3-1 | TS impact of NR RF study TR 38.803 | 4 | PASS |
| CQ3-2 | TS impact of FR2 extension study TR 38.820 | 1 | PASS |
| CQ3-3 | TS impact and content of NTN RF study TR 38.863 | 1 | PASS |
| CQ4-1 | Rel-17 TRs and impact types | 22 | PASS |
| CQ4-2 | Status and scope of IAB RF study TR 38.809 | 1 | PASS |
| CQ4-3 | Conclusions and TS impact of RedCap RF study TR 38.860 | 1 | PASS |
| CQ5-1 | TRs cited by TR 38.771 | 3 | PASS |
| CQ5-2 | TRs that cite TR 38.803 (reverse citation) | 6 | PASS |
| CQ5-3 | Five most-cited TRs | 5 | PASS |

CQ2-4 is capped at 20 rows by `LIMIT 20`. CQ3-2 and CQ4-3 return rows with some empty values, as described under “Known Limitations” in the README.

## Data Files

| File | Contents |
|------|----------|
| `logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.json` | Input: 18 questions with Cypher and `expected_min_rows` |
| `logs/tsg/RAN/formal/RAN4/phase-5/cq_cypher_results.json` | Output: result summary, per-CQ row counts, a sample of the first three rows, and reference-check results |
