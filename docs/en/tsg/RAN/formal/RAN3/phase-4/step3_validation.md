# Step 3: CQ validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-4/step3_validation.md)

## Overview

Validate the RAN3 Phase 4 CR extension graph with 15 competency questions (CQs) drawn from representative user scenarios. Check the data by running Cypher directly.

## Stage

| Stage | Task | Status |
|-------|------|--------|
| 3-1 | Run 15 CQs using Cypher | Complete (100%) |

## Technology stack

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python driver |
| Neo4j port | 7689 (RAN3) |

## Validation results

These figures are from the saved run of 2026-11-13 in `cq_cypher_results.json`. Rerun the validator to check the database you are using.

| Metric | Result |
|--------|--------|
| PASS | 15 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query pass rate** | **100%** |

## Results by CQ category

| Category | Coverage | Count | Result |
|----------|----------|------:|--------|
| CQ1_CR변경근거 | Reasons for change, summaries and impacts | 3 | 3/3 PASS |
| CQ2_CrossSpec영향 | Scope of impact across specifications | 4 | 4/4 PASS |
| CQ3_CRPack분석 | CR pack composition and submissions to the TSG | 3 | 3/3 PASS |
| CQ4_연계분석 | Trace Resolution to CR to TS | 5 | 5/5 PASS |
| **Total** | | **15** | **15/15 (100%)** |

## CQ dataset design

### Version

The dataset file declares `version` 1.0. It contains 15 CQs based on representative tasks, favoring the latest data.

### Intended readers

| Persona | Primary need |
|---------|--------------|
| Standards engineer | Understand the rationale and effects of a CR. |
| WG chair or rapporteur | Track CR pack contents and summarize meeting outcomes. |
| System architect | Identify cascading effects across specifications. |
| Company delegate | Trace the effects of the company's contributions on other specifications. |

### Question design principles

1. **Recent data.** Prefer the latest meetings and CRs.
2. **Realistic tasks.** Specify CR numbers where appropriate, for example R3-XXXXXX.
3. **Links to Phases 1–3.** Query the full Resolution-to-CR-to-TS path.
4. **Cross-specification analysis.** Distinguish Core, Test and O&M impact types.

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-4/validation/01_validate_cq_cypher.py` | Validate CQs with Cypher |

## Run

```bash
# Validate CQs using Cypher
python scripts/tsg/RAN/formal/RAN3/phase-4/validation/01_validate_cq_cypher.py
```

## Logs

| File | Purpose |
|------|---------|
| `logs/tsg/RAN/formal/RAN3/phase-4/cq_test_dataset.json` | Test dataset (`version` 1.0, 15 CQs) |
| `logs/tsg/RAN/formal/RAN3/phase-4/cq_cypher_results.json` | Direct Cypher validation results |

## Related documents

- [Phase 4 README](README.md)
- [Step 1: Parse CRs](step1_cr_parsing.md)
- [Step 2: Generate JSON-LD and load Neo4j](step2_neo4j_loading.md)
- [CR ontology specification](design-spec/tdoc_ontology_specs(CR).md)

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Designed CQ dataset revision v3.0 (four categories, 15 CQs). |
| 2026-04-06 | Direct Cypher validation passed 15/15 (100%). |
