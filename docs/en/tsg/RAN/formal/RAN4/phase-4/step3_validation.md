# RAN4 Phase 4, Step 3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-4/step3_validation.md)

## Overview

Run the Cypher queries for 15 competency questions (CQs) directly against the graph.

## CQ Dataset

`logs/tsg/RAN/formal/RAN4/phase-4/cq_test_dataset.json`

## CQ Results

The table records a saved CQ and Neo4j validation run. The count of 77,909 CR nodes predates the [reconciliation in Step 2](step2_neo4j_loading.md#remove-cr-labels-outside-the-input) that removed the CR label from three discussion documents.

| CQ | Category | Question | Result | Rows |
|----|----------|----------|--------|------|
| CQ1-1 | Change rationale | Why was the selected CR changed? | PASS | 1 |
| CQ1-2 | Change rationale | What changes does the selected CR summarize? | PASS | 1 |
| CQ1-3 | Change rationale | What would happen if the selected CR were not approved? | PASS | 1 |
| CQ2-1 | Cross-specification links | Which other specifications are affected by the selected CR? | PASS | 2 |
| CQ2-2 | Cross-specification links | Which CRs for the selected specification also affect others? | PASS | 10 |
| CQ2-3 | Cross-specification links | Which CRs refer to the selected specification as an impact target? | PASS | 10 |
| CQ2-4 | Cross-specification links | Which 10 CRs affect the most other specifications? | PASS | 10 |
| CQ3-1 | CR Pack | What are the CRs and their change summaries in the selected pack? | PASS | 10 |
| CQ3-2 | CR Pack | Which packs contain CRs for the selected Work Item? | PASS | 10 |
| CQ3-3 | CR Pack | Which CR packs were submitted to the selected TSG meeting? | PASS | 10 |
| CQ4-1 | Linked analysis | What are the reasons for the CRs that modify the selected section? | PASS | 10 |
| CQ4-2 | Linked analysis | Which CRs did the selected Resolution approve? | PASS | 2 |
| CQ4-3 | Linked analysis | Which sections do the CRs for the selected Work Item modify? | PASS | 10 |
| CQ4-4 | Linked analysis | Which other specifications do the selected company’s CRs affect? | PASS | 10 |
| CQ4-5 | Linked analysis | What is the change summary for CRs approved at the selected meeting? | PASS | 1 |

**Total: 15/15 PASS (100%)**

## Neo4j Validation (Port 7690)

| Metric | Count |
|------|------|
| CRPack nodes | 1,328 |
| CR nodes / distinct tdocNumber | 77,909 / 77,909 |
| CR with reasonForChange | 13,945 |
| BELONGS_TO_CR_PACK | 13,952 |
| HAS_CR | 13,952 |
| AFFECTS_CORE_SPEC | 1,669 |
| AFFECTS_TEST_SPEC | 7,136 |
| AFFECTS_OM_SPEC | 1 |
| MODIFIES_SECTION | 38,102 |
| MODIFIED_BY_CR | 38,102 |
| Total Spec nodes | 501 (377 hubs and 124 release-keyed variants) |

For the loader-owned subset, the input-to-graph comparison found zero stale records, zero missing records, and zero duplicates. The input and graph contained the same 1,328 CR packs and 13,952 (CR, pack) pairs. Each of the 13,952 `HAS_CR` relationships was the inverse of a `belongsToCRPack` entry in `cr_extensions.jsonld`.
