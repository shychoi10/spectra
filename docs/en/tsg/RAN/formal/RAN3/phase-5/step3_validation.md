# Step 3: CQ validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-5/step3_validation.md)

> The [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) governs current generation, load and claim decisions. This page preserves build counts, earlier generation and linking procedures, and saved CQ outcomes with their original inputs and criteria. Apply the shared contract to interpret current claim status and links to causal targets. Earlier CQ outcomes do not replace evidence adjudication or a current rerun.

## Overview

Run 18 competency questions (CQs) directly against RAN3 Neo4j on port 7689 to validate the Phase 5 TR ontology load. This stage covers only the 18 Phase 5 queries.

## Stage

| Stage | Task |
|-------|------|
| 3-1 | Run 18 CQs using Cypher |

## Technology stack

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python driver |
| Neo4j port | 7689 (RAN3) |

## Verdicts

`scripts/tsg/RAN/formal/RAN3/phase-5/validation/01_validate_cq_cypher.py` applies the following criteria to each CQ.

| Verdict | Condition |
|---------|-----------|
| PASS | Returned rows ≥ `expected_min_rows` (defaults to one). |
| WARN | Returned at least one row but fewer than `expected_min_rows`. |
| FAIL | No rows, or `cq_anchor_guard.guard_defects` found an identifier or schema item specified by the CQ that is absent from the graph. |
| ERROR | The query raised an exception. |

Any CQ verdict other than PASS, including WARN, results in exit code 1.

## Validation results

Totals saved in `cq_cypher_results.json`.

| Verdict | Count |
|---------|------:|
| PASS | 18 |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |

## CQ results by category

| Group | Coverage | Count | Result |
|-------|----------|------:|--------|
| CQ1. Research status | TR metadata (scope, conclusions and status) | 4 | 4/4 PASS |
| CQ2. Impact on TS | TR-to-TS impact edges (impactType and impactDescription) | 5 | 5/5 PASS |
| CQ3. Impact by technology | Which TS a TR affected and how | 3 | 3/3 PASS |
| CQ4. Research impact by release | TR distribution and impact by release | 3 | 3/3 PASS |
| CQ5. References between TRs | Inter-TR citations | 3 | 3/3 PASS |
| **Total** | | **18** | **18/18 PASS** |

### Expected row counts for CQ5

The References sections of the 12 RAN3 TRs cite two TRs in the corpus, 38.806 to 38.801 and 38.816 to 38.801. `extract_tr_references` in `01_parse_tr_docs.py` extracts referencesTR, and `create_references_tr` in `01_load_tr_ontology.py` loads the links. CQ5-1 (outgoing) and CQ5-2 (incoming) return both pairs, so `expected_min_rows = 2`.

## Logs

| File | Purpose |
|------|---------|
| `logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.json` | Test dataset with 18 CQs |
| `logs/tsg/RAN/formal/RAN3/phase-5/cq_cypher_results.json` | Verdicts, row counts, guard defects and totals from `01_validate_cq_cypher.py` |

## Related documents

- [Phase 5 overview](README.md)
- [Step 1: Parse TR](step1_tr_parsing.md)
- [Step 2: Load Neo4j](step2_neo4j_loading.md)
- [TR ontology specification](design-spec/tdoc_ontology_specs(TR).md)

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Designed the dataset with 18 CQs across five categories. |
| 2026-04-06 | Direct Cypher validation passed 18/18. |
