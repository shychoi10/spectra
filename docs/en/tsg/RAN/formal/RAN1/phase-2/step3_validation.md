# Step 3 — CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-2/step3_validation.md)

## Overview

Use `01_validate_cq_cypher.py` to run 34 persona-based competency questions (CQs, v3.0) directly against Neo4j. The validation path executes Cypher queries to check data consistency.

## Stage

| Stage | Work performed | Status |
|----------|------|------|
| 3-1 | Direct Cypher verification of 34 v3.0 questions | Recorded run complete (100%) |

## Tooling

| Component | Tool |
|-----------|------|
| Direct Cypher | Neo4j Python driver |

## Recorded results (v3.0)

| Metric | Result |
|------|------|
| PASS | 34 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query success rate** | **100%** |

**Recorded outcome.** All 34 v3.0 CQs passed. The current runner executes each query, applies guard checks, and counts a question as PASS when results contain a row and pass the guards. The CLI exits with code 0 only when all queries pass, and with code 1 if there are any NO_DATA or FAIL outcomes. This verifies execution and data structure. Interpret answers by checking their meaning against the originating document.

## Recorded results by category (v3.0)

| Category | Queries | Passed | Success rate |
|----------|---------|------|--------|
| CQ1 — Resolution lookup | 7 | 7 | 100% |
| CQ2 — TDoc–Resolution tracing | 5 | 5 | 100% |
| CQ3 — Company contributions | 6 | 6 | 100% |
| CQ4 — Leadership analysis | 3 | 3 | 100% |
| CQ5 — Technical trends | 13 | 13 | 100% |
| **Total** | **34** | **34** | **100%** |

## Spec §8 — When to use content and contentWithEquations

Spec §8 prescribes the following treatment of Resolution body text. The current CQ dataset does not apply the return rule, as explained below.

| Operation | Field | Reason |
|------|------|------|
| **Filter (WHERE)** | `content` | Applies text conditions to a body that marks each equation as `[EQUATION]` |
| **Return or render (RETURN)** | `COALESCE(contentWithEquations, content)` | Returns the LaTeX-bearing text where available and the plain text otherwise |

### COALESCE pattern

`COALESCE` handles Resolution nodes whose `contentWithEquations` is NULL because they have no equations:

```cypher
// Spec §8: WHERE=content, RETURN=COALESCE(contentWithEquations, content)
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber = 'RAN1#112'
  AND a.content CONTAINS 'MIMO'
RETURN a.resolutionId, COALESCE(a.contentWithEquations, a.content)
```

Of the 34 v3.0 queries, 24 return Resolution body text (`content`) and ten only aggregate or count rows. The 24 body-text queries return `content` as is. There are no `COALESCE` or `contentWithEquations` references in the dataset's `cypher` values.

## Test dataset design (v3.0)

### Personas

Three work scenarios drive the dataset:

- **Strategy and planning.** Review meeting outcomes, technical trends, and competitor activity.
- **Intellectual property.** Trace contributions into standards and find supporting evidence.
- **Standards engineering.** Track decisions concerning a specific technology and identify follow-up work.

### Question categories (five groups, 34 questions)

| Category | Count | Main checks |
|----------|-----|-----------------|
| CQ1 — Resolution lookup | 7 | Retrieve resolutions by meeting and agenda item and filter by type |
| CQ2 — TDoc–Resolution tracing | 5 | Follow TDoc and Resolution relationships and find references |
| CQ3 — Company contributions | 6 | Aggregate company contributions and analyze participation in resolutions |
| CQ4 — Leadership analysis | 3 | Identify companies leading a technology area |
| CQ5 — Technical trends | 13 | Review change over time and compare keyword trends |

Keep the Cypher aligned with the question:

- CQ1-1, CQ3-3, and CQ4-1 find the technology's agenda item separately in each meeting by searching `agendaDescription` for MIMO and including child agenda items (`= p.agendaNumber OR STARTS WITH p.agendaNumber + '.'`). RAN1 used 39 distinct numbers for MIMO topics across 60 meetings. The earlier fixed number 7.1 in RAN1 #115 referred to NR Release 15–16 maintenance, while 8.1 and 8.16.1 covered MIMO.
- CQ3-2 uses the same unit in numerator and denominator. The numerator is the count of distinct company TDocs referenced by an Agreement (`count(DISTINCT t2)`), and the denominator is all the company's TDocs. The recorded example for Samsung is 449 of 8,813, or 5.1%. Dividing 372 Agreements by the number of TDocs would compare different units.
- CQ5-1 sorts by most recent meeting (`meetingNumberInt DESC`, breaking ties with `resolutionId ASC`). Use ascending order when the user asks for the earliest items or chronological order from the beginning. See `docs/capability/answer/standards/query_standards.md`.

## Lessons from v1.0–v2.0

The initial designs exposed relationship and property name defects that were addressed in the v3.0 revision.

- Use UPPER_SNAKE_CASE for Neo4j relationship types, independently of camelCase in the specification.
- Distinguish JSON-LD data properties with the `tdoc:` prefix from relationship properties without it.
- Check each query against the actual database schema.

## Script

| Script | Purpose | Order |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/validation/01_validate_cq_cypher.py` | Direct Cypher data-consistency check | First |

## Run

```bash
# 1. Validate data consistency directly with Cypher
python3 scripts/tsg/RAN/formal/RAN1/phase-2/validation/01_validate_cq_cypher.py

```

## Runtime records

| File | Description |
|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.json` | v3.0 test dataset (34 CQs) |
| `logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json` | Direct Cypher results |

## Change history

| Date | Change |
|------|----------|
| 2026-01-22 | First validation improved from 55% to 99% after resolving schema conflicts. |
| 2026-01-23 | Corrected the database port from 7688 to 7687 and added NO_DATA. |
| 2026-01-23 | Designed and refined the v1.0–v2.0 test datasets. |
| 2026-02-03 | **v3.0 dataset.** Redesigned the 34 CQs around persona scenarios, recording 34/34 PASS. |
| 2026-02-03 | Added `01_validate_cq_cypher.py` for direct validation. |
| 2026-02-12 | Updated the specification references and aligned the documentation to v3.0. |
| 2026-02-12 | Reran the checks after correcting parser handling of embedded tables; 34/34 PASS. |
