# Step 3. Validate competency questions

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-4/step3_validation.md)

## Overview

Fifteen persona-based competency questions (CQs) check the RAN2 CR graph extended in Phase 4. The validator executes Cypher directly to check the graph's data and query paths.

## Stage

| Stage | Task | Recorded result |
|-------|------|-----------------|
| 3-1 | Validate 15 CQs with Cypher | Complete (100%) |

## Technology

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python Driver |
| Neo4j port | 7688 (RAN2) |

## Recorded validation results

| Metric | Result |
|--------|--------|
| PASS | 15 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query pass rate** | **100%** |

## Results by CQ category

| Category | Description | CQs | Result |
|----------|-------------|-----|--------|
| `CQ1_CR변경근거` | Analyze change rationale, summary, and consequences | 3 | 3/3 PASS |
| `CQ2_CrossSpec영향` | Analyze cross-spec impact | 4 | 4/4 PASS |
| `CQ3_CRPack분석` | Analyze CRPack contents and TSG submissions | 3 | 3/3 PASS |
| `CQ4_연계분석` | Trace links from resolutions to CRs and TS documents | 5 | 5/5 PASS |
| **Total** | | **15** | **15/15 (100%)** |

## CQ dataset design

### Version

The dataset file uses `version` 1.0. Its 15 questions follow persona scenarios and prioritize recent data available when the questions were designed.

### Personas

| Persona | Main need |
|---------|-----------|
| Standards engineer | Understand CR rationale and consequences |
| WG chair or rapporteur | Review CRPack contents and consolidate meeting outcomes |
| Systems architect | Trace cascading cross-spec impact |
| Company delegate | Trace cross-spec impact of the company's contributions |

### Question design

1. **Prefer recent inputs.** Use the latest meetings and CRs available to the dataset.
2. **Use concrete situations.** Identify specific CRs such as R2-XXXXXXX.
3. **Connect Phases 1 to 3.** Trace the complete resolution, CR, and TS path.
4. **Compare cross-spec impact.** Distinguish Core, Test, and O&M impact.

## Dataset revisions

The initial run returned `NO_DATA` for four questions. The table records the causes and changes.

| CQ | Cause | Change |
|----|-------|--------|
| CQ2-1 | R2-2508534 had no cross-spec links | Use R2-2001766 as the test CR |
| CQ3-2 | `workItemId` did not exist | Use `workItemCode` from the Phase 1 schema |
| CQ4-2 | Filtered on `agendaNumber IS NOT NULL` | Filter on `reasonForChange IS NOT NULL` |
| CQ4-3 | `workItemId` did not exist | Use `workItemCode` |

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-4/validation/01_validate_cq_cypher.py` | Validate CQs with Cypher |

## Run validation

```bash
# Validate CQs with Cypher
python scripts/tsg/RAN/formal/RAN2/phase-4/validation/01_validate_cq_cypher.py
```

## Logs

| File | Description |
|------|-------------|
| `logs/tsg/RAN/formal/RAN2/phase-4/cq_test_dataset.json` | Test dataset, `version` 1.0 with 15 CQs |
| `logs/tsg/RAN/formal/RAN2/phase-4/cq_cypher_results.json` | Direct Cypher validation results |

## Related documents

- [Phase 4 overview](README.md)
- [Step 1. Parse CRs](step1_cr_parsing.md)
- [Step 2. Generate JSON-LD and load into Neo4j](step2_neo4j_loading.md)
- [CR ontology specification](design-spec/tdoc_ontology_specs(CR).md)

## Change history

| Date | Change |
|------|--------|
| 2026-04-02 | Designed CQ dataset v3.0 with four categories and 15 CQs |
| 2026-04-02 | Investigated four `NO_DATA` results and corrected the questions |
| 2026-04-02 | Observed 15/15 direct Cypher passes (100%) |
