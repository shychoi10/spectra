# Step 3. Validate competency questions

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-4/step3_validation.md)

## Overview

Fifteen persona-based competency questions (CQs) test the query paths of the RAN1 CR graph extended in Phase 4. The questions use historical CR and meeting IDs from the design dataset. See local `cq_cypher_results.json` for the current run. The 15/15 result below was recorded on 2026-02-03.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 3-1 | Validate 15 CQs with Cypher | Current execution path |
| 3-2 | Generate an LLM answer report | Historical results are described below |

## Technology

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python Driver |
| Answer language | Korean |

## Historical validation results (2026-02-03)

| Metric | Result |
|--------|--------|
| PASS | 15 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **CQ pass rate for that run** | **100%** |

The current validator checks returned rows and enforces guards on identifiers and schemas. A guard violation produces `FAIL`. Rows returned without a guard violation produce `PASS`. An empty result is `NO_DATA`, and a query exception is `ERROR`. The runner exits with 0 when all CQs pass and with 1 otherwise. An empty question list is also an error.

An aggregate may return a row containing zero. Check the actual values and original documents when assessing the question's meaning, expected values, and approval evidence. The reported rate covers query rows and guards.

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

v3.0, based on the data and persona scenarios available at design time.

### Personas

| Persona | Main need |
|---------|-----------|
| Standards engineer | Understand CR rationale and consequences |
| WG chair or rapporteur | Review CRPack contents and consolidate meeting outcomes |
| Systems architect | Trace cascading cross-spec impact |
| Company delegate | Trace cross-spec impact of the company's contributions |

### Question design

1. **Use the data available at design time.** The questions cover Rel-19, RAN #109, and specified CRs. Current queries for “recent” or “latest” sort by `tdocNumber DESC` and apply `LIMIT`. Confirm the actual meeting or release in the returned values.
2. **Use concrete situations.** Identify individual CRs such as R1-2504971.
3. **Connect Phases 1 to 3.** Trace the full resolution, CR, and TS path.
4. **Compare cross-spec impact.** Distinguish Core, Test, and O&M impact.

CQ4-2 and CQ4-5 require a `DecisionDisposition` from the resolution to the target CR with `dispositionCode=agreed` and `evidenceStatus=source_verified`. Check the target and the scope of the evidence in the original document before interpreting them as technical approval.

### Example questions

| CQ | Example |
|----|---------|
| CQ1-1 | Why is the change in R1-2504971 necessary for introducing LP-WUS/WUR, and why does it affect five specifications? |
| CQ2-4 | Which ten CRs have the broadest cross-spec impact, and how many specifications does each affect? |
| CQ3-3 | Which CR Packs were submitted to RAN #109, and how many CRs are in each? |
| CQ4-2 | What were the rationale and changes in the CRs approved by resolution AGR-115-7.1-004? |

## Historical LLM answer report

On 2026-02-03, an external LLM API received the 15 CQ prompts, Cypher queries, and result tables and produced a 538-line report in Korean. The source table displayed up to 80 characters each of `reasonForChange` and `summaryOfChange`. This describes a historical process. Current model execution follows [AGENTS.md](../../../../../reference/AGENTS.md) §1.2. The Cypher result file below provides current validation evidence.

## Scripts

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py` | Create the CQ dataset | 1 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/validation/02_validate_cq_cypher.py` | Validate CQs with Cypher | 2 |

## Run validation

Run against the RAN1 Neo4j graph loaded with the Phase 1 through 4 inputs. These commands create or update local logs.

```bash
# 1. Create the CQ dataset
python3 scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py

# 2. Validate CQs with Cypher
python3 scripts/tsg/RAN/formal/RAN1/phase-4/validation/02_validate_cq_cypher.py
```

## Logs

| File | Description |
|------|-------------|
| `logs/tsg/RAN/formal/RAN1/phase-4/cq_test_dataset.json` | Test dataset v3.0 with 15 CQs |
| `logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json` | Direct Cypher validation results |

## Related documents

- [Phase 4 overview](README.md)
- [Step 1. Parse CRs](step1_cr_parsing.md)
- [Step 2. Load into Neo4j](step2_neo4j_loading.md)
- [CR ontology specification](design-spec/tdoc_ontology_specs(CR).md)

## Change history

| Date | Change |
|------|--------|
| 2026-02-03 | Designed CQ dataset v3.0 with four categories and 15 CQs |
| 2026-02-03 | Observed 15/15 direct Cypher passes (100%) |
| 2026-02-04 | Added previews of CR `reasonForChange` and `summaryOfChange` to the source table (v3.1) |
