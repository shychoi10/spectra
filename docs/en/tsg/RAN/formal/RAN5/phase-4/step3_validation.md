# RAN5 Phase 4, Step 3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-4/step3_validation.md)

## Overview

Run the Cypher queries for 15 competency questions (CQs) directly against the graph. The current validator applies each CQ’s `expected_min_rows` and `guard_defects`. It returns exit code 0 only when all CQs pass, and 1 otherwise. A query exception is recorded as ERROR. The 15/15 result and graph counts below are from an earlier run.

## CQ Dataset

`logs/tsg/RAN/formal/RAN5/phase-4/cq_test_dataset.json`

## CQ Results

| CQ | Category | Question | Result | Rows |
|----|----------|----------|--------|------|
| CQ1-1 | Change rationale | What is the selected CR’s reason for change (`reasonForChange`)? | PASS | 1 |
| CQ1-2 | Change rationale | What is the selected CR’s summary of change (`summaryOfChange`)? | PASS | 1 |
| CQ1-3 | Change rationale | What are the consequences if the selected CR is not approved (`consequencesIfNotApproved`)? | PASS | 1 |
| CQ2-1 | Cross-specification links | Which other specifications are affected by the selected CR? | PASS | 1 |
| CQ2-2 | Cross-specification links | Which CRs modify the selected specification and affect other specifications? | PASS | 10 |
| CQ2-3 | Cross-specification links | Which CRs refer to the selected specification as an impact target? | PASS | 10 |
| CQ2-4 | Cross-specification links | Which 10 CRs affect the most other specifications? | PASS | 10 |
| CQ3-1 | CR Pack | What are the CRs and their change summaries in the selected pack? | PASS | 10 |
| CQ3-2 | CR Pack | Which packs contain CRs for the selected Work Item? | PASS | 10 |
| CQ3-3 | CR Pack | Which CR packs were submitted to the selected TSG meeting (RAN#111)? | PASS | 10 |
| CQ4-1 | Linked analysis | What are the reasons for the CRs that modify the selected section? | PASS | 7 |
| CQ4-2 | Linked analysis | What are the change reasons and summaries of the CRs addressed or cited by the selected Conclusion? | PASS | 3 |
| CQ4-3 | Linked analysis | Which sections do the CRs for the selected Work Item modify? | PASS | 10 |
| CQ4-4 | Linked analysis | Which other specifications do the selected company’s CRs affect? | PASS | 10 |
| CQ4-5 | Linked analysis | What are the summaries of CRs addressed or cited by Conclusions at the selected meeting? | PASS | 1 |

**Total: 15/15 PASS**

CQ4-2 and CQ4-5 follow two relationships from a Conclusion to a CR. `ABOUT_TDOC` denotes a Tdoc addressed by the conclusion, and `REFERENCES` denotes a Tdoc cited in its text (`[:ABOUT_TDOC|REFERENCES]`). They then follow the CR revision chain (`REVISED_TO*0..`) to Tdocs with change reasons or summaries. The caution in [Phase 2 Step 3](../phase-2/step3_validation.md) explains the distinction. CQ4-5 uses meeting RAN5#94-e and returns one row for R5-221411 and its revision R5-222025.

## Neo4j Validation (Port 7691)

| Metric | Count |
|------|------|
| CRPack nodes | 1,430 |
| CR with reasonForChange | 29,420 |
| BELONGS_TO_CR_PACK | 29,438 |
| HAS_CR | 29,438 |
| AFFECTS_CORE_SPEC | 88 |
| AFFECTS_TEST_SPEC | 6,292 |
| AFFECTS_OM_SPEC | 1 |
| MODIFIES_SECTION | 38,324 |
| MODIFIED_BY_CR | 38,324 |
| Total Spec nodes | 169 (93 hubs: 77 from Phase 1 and other inputs, plus 16 created in Phase 4, alongside 76 release-keyed variants) |
