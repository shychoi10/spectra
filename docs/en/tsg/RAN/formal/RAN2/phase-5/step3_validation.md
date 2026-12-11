# Step 3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-5/step3_validation.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

Run Cypher for 18 competency questions (CQs) directly against RAN2 Neo4j on port 7688 to validate the Phase 5 TR ontology. The script is `scripts/tsg/RAN/formal/RAN2/phase-5/validation/01_validate_cq_cypher.py`.

Apply these rules in order for each CQ.

1. FAIL on any defect reported by the schema and identifier check (`cq_anchor_guard.guard_defects`). A missing label, relationship, property, or explicitly named identifier is a defect.
2. A result with at least one row gives PASS.
3. Zero rows give PASS only if the dataset sets `allow_zero: true`. Otherwise, the result is NO_DATA.

The validator writes `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json` and exits with code 1 if any CQ does not pass.

## Validation results

The stored `cq_cypher_results.json` is from the run on 2026-11-14. The initial 18/18 PASS in the change history is from a different run.

| CQ group | Description | CQs | Result |
|---------|------|-------|------|
| CQ1. TR research status | TR metadata (scope, conclusions, status) | 4 | 4/4 PASS |
| CQ2. Effects on TS documents | TR-to-TS effects (impactType, impactedSection) | 5 | 5/5 PASS |
| CQ3. Effects by technology | Extent of TS and Section effects for a specific technology | 3 | 1 PASS, 2 NO_DATA (TR-CQ-3-2 and 3-3) |
| CQ4. Effects by Release | Distribution and effects of TRs by release | 3 | 3/3 PASS |
| CQ5. References between TRs | References between TRs (zero by design) | 3 | 3/3 PASS (zero rows, `allow_zero`) |
| **Total** | | **18** | **16 PASS, 2 NO_DATA, 0 FAIL** |

### Why CQ5 returns zero rows

The parser found References sections in all eight RAN2 TRs, but none cited another TR in this corpus. The recorded check used `extract_tr_references` in `01_parse_tr_docs.py`. Therefore `REFERENCES_TR` is absent and the three CQ5 queries return zero rows.

The dataset declares two properties for these three CQs.

- `allow_zero: true` allows zero rows to pass.
- `absent_by_design: ["relationship:REFERENCES_TR"]` says that a missing relationship is not a schema defect. If `REFERENCES_TR` later appears in the KG, the declaration has become stale. The guard then reports a defect and the CQ fails.

## Log files

| File | Description |
|------|------|
| `logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json` | Test dataset of 18 CQs |
| `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json` | Per-CQ verdict, row count, guard defects, and five sample rows |

## Related documentation

- [Phase 5 overview](README.md)
- [Step 1: TR Parsing](step1_tr_parsing.md)
- [Step 2: Neo4j Loading](step2_neo4j_loading.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs(TR).md)

## Change history

| Date | Change |
|------|----------|
| 2026-04-02 | Designed the CQ dataset (five categories, 18 CQs) |
| 2026-04-02 | Direct Cypher validation 18/18 PASS |
| 2026-04-02 | Cross-phase regression 124/124 PASS |
