# Phase 5 Step 3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-5/step3_validation.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

`validation/01_validate_cq_cypher.py` runs the 18 CQs in `logs/tsg/RAN/formal/RAN1/phase-5/cq_test_dataset.json` against RAN1 Neo4j and writes verdicts to `cq_cypher_results.json` in the same directory.

## Verdict rules

The validator applies these rules in order for each CQ.

| Verdict | Condition |
|------|------|
| FAIL | The KG lacks a referenced identifier or schema element, as checked by `scripts/tsg/RAN/formal/common/cq_anchor_guard.py`. Row count does not override this failure |
| PASS | The guard passes and the query returns at least one row |
| NO_DATA | The guard passes but the result has zero rows |
| ERROR | The query raised an exception |

If the number of PASS verdicts is below the total CQ count, the process exits with code 1. NO_DATA counts as a validation failure.

## Earlier CQ validation results

The table retains the 18 PASS results and zero guard defects from before the source evidence contract was applied. The current verdict also checks the status of verified claims. See the [Phase 5 overview](README.md#cq-validation-results). Use the local `cq_cypher_results.json` for the latest results on each PC.

| Category | CQs | PASS | Result rows by CQ |
|----------|-------|------|------------------|
| CQ1: TR research status | 4 | 4 | CQ1-1 1, CQ1-2 1, CQ1-3 1, CQ1-4 1 |
| CQ2: Effects on TS documents | 5 | 5 | CQ2-1 1, CQ2-2 1, CQ2-3 11, CQ2-4 1, CQ2-5 1 |
| CQ3: Effects by technology | 3 | 3 | CQ3-1 2, CQ3-2 1, CQ3-3 2 |
| CQ4: Effects by Release | 3 | 3 | CQ4-1 7, CQ4-2 1, CQ4-3 1 |
| CQ5: References between TRs | 3 | 3 | CQ5-1 6, CQ5-2 4, CQ5-3 5 |
| Total | 18 | 18 | |

The earlier CQ2-4 queried the TRImpact linking 38.885 to 38.211 §8 (`38.211-Rel-19-8`, Sidelink). The dataset `rewrite_notes` records the change of query target when Section keys moved to the release-aware format. Use the source evidence contract above to check current effects.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-5/validation/01_validate_cq_cypher.py
```

The connection address comes from `NEO4J_URI` (default `bolt://localhost:7687`), the user from `NEO4J_USER` (default `neo4j`), and the password from `.env` at the repository root.

## Related documentation

- [Overview](README.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs(TR).md)
- [Step 2: Neo4j Loading](step2_neo4j_loading.md)
