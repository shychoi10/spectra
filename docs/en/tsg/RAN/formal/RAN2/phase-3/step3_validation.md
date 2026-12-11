# Step 3 — CQ validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-3/step3_validation.md)

## Overview

Validate the RAN2 TS structure knowledge graph (Phase 3) with 49 competency questions (CQs). Direct Cypher checks data consistency in the loaded graph.

## Release-aware validation

| Validation layer | When and how | Recorded result |
|------------------|--------------|-----------------|
| **Release integrity (R1–R6, JSON-LD)** | Stage 4, `validate_ts_jsonld.py` §10.1b | PASS |
| R1: `sectionId` includes a release token. R2: the releases of `belongsToSpec` and `sectionId` match. R3: the spec numbers match. R4: no cross-release reference edges. R5: Spec `specInRelease` and `specRelease` agree and `specVersion` is read from the cover (otherwise FAIL). R6: a `referencesSpec` target exists in the same release (applies to all release-aware WGs). | | |
| **49 Cypher CQs (Neo4j)** | Run again after reloading the release-keyed graph | 49/49 PASS (`logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json`) |

> R1–R6 check the release-aware JSON-LD without modifying it. The recorded run passed. The CQs run against the loaded Neo4j graph. After the release-keyed reload, all 41 TS structure questions and eight Step 8 entity-layer questions passed.

## Stage

| Stage | Work | Recorded result |
|-------|------|-----------------|
| 3-1 | Run 49 Cypher CQs | 49/49 PASS |

## Technology

| Component | Implementation |
|-----------|----------------|
| Direct Cypher | Neo4j Python Driver |
| Neo4j | `bolt://localhost:7688` (extends the Phase 1 database) |

## Validation results

| Metric | Recorded result |
|--------|-----------------|
| PASS | 49 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query success rate** | **49/49 (100%)** |

## Results by CQ category

| Category | What it checks | CQs | Result |
|----------|----------------|-----|--------|
| CQ1 — TS structure | Section hierarchy, breadcrumbs, tables, and figures | 16 | 16/16 PASS |
| CQ2 — TS cross-references | References between TS documents | 8 | 8/8 PASS |
| CQ3 — CR links | CR to Spec links and `clausesAffected` | 8 | 8/8 PASS |
| CQ4 — Resolution links | Resolution to CR to Spec paths | 4 | 4/4 PASS |
| CQ5 — Combined analysis | CR density, table/figure distribution, and company contributions | 5 | 5/5 PASS |
| P3-S8 (Step 8) | Entity counts, `definedInSection`, Feature relationships, `disjointWith`, granularity, key IE baselines, the LTM cap, and Feature parity | 8 | 8/8 PASS |
| **Total** | | **49** | **49/49 (100%)** |

### RAN2 TS structure coverage (41 questions, excluding eight Step 8 entity-layer CQs)

| Category | RAN2 CQs | Notes |
|----------|----------|-------|
| TS structure | **16** | Void sections, counts by level, totals, and top five tables/figures |
| TS cross-references | **8** | Total cross-references, top five internal references overall and within 38.331 |
| CR links | **8** | Match `clausesAffected` to Section nodes and group CRs by release |
| Resolution links | **4** | Paths via `clausesAffected` and top five Resolution–CR–Spec paths |
| Combined analysis | **5** | CR density and table/figure distribution |

## CQ dataset design

### Intended readers

| Reader | Main needs |
|--------|------------|
| Hardware and software engineers | Navigate TS sections and find associated tables and figures |
| Standards engineers | Trace changes from CRs to TS documents and analyze cross-TS references |
| Strategy and planning teams | See change trends by release and contributions by company |
| IP and patent teams | Trace decisions from resolutions through CRs to TS documents |

### Question design

1. **Section hierarchy.** Navigate parent and child sections and show breadcrumbs.
2. **Cross-references.** Trace links across TS documents.
3. **Phase 1/2 connections.** Query CR to TS paths and Resolution to CR to TS paths.
4. **Natural-language prompts.** Write questions that people can ask without knowing internal IDs.

### Example question types

| Type | Example question |
|------|------------------|
| Structure | How are sections distributed by level in 38.331? |
| Structure | Which five TS documents have the most sections? |
| Structure | Which sections are marked Void? |
| References | How many cross-reference edges (`REFERENCES_SECTION`) are there in total? |
| References | Which section is cited most often from within 38.331? |
| Change tracking | Which CRs match actual sections through `clausesAffected`? |
| Decision tracking | Which TS was modified most often along Resolution–CR–Spec paths? |
| Combined analysis | What is the CR density by TS, measured in CRs per clause? |

## How to interpret selected results

| Item | Notes |
|------|-------|
| TSFigure | The previous latest-only graph contained 545 figures versus 702 in the preliminary scan. Caption pattern differences accounted for 157 unrecognized items. This comparison has not been rerun for the release-keyed graph. |
| 38.331 warnings | Heading recognition produced 12–15 warnings per release (Rel-15: 12, Rel-16: 14, Rel-17: 15, Rel-18: 15, Rel-19: 14). That is 70 of RAN2's 106 parsing warnings. |
| ASN.1 | The parser detected 9,681 ASN.1 lines in sections. These lines were not stored as section body text. |
| TS cross-references | Of 4,471 `REFERENCES_SECTION` edges, 532 target a different TS and 3,939 stay within the same release-keyed Spec. None cross releases. The most frequent directions were 38.331 to 38.321 (242), 38.304 (50), 37.324 (45), and 38.322 (24). |
| UNKNOWN agendas | Resolutions without a parsed agenda can affect Resolution–CR–Section paths. |

## Recorded graph counts

These counts were measured on the release-keyed graph at `bolt://localhost:7688`. Section, TSTable, and TSFigure counts cover 59 release-keyed Spec nodes for 14 distinct TS numbers and agree with the baseline in Spec Appendix A.1.3.

| Item | Count |
|------|-------|
| Section nodes | 14,420 |
| TSTable nodes | 900 |
| TSFigure nodes | 1,969 |
| `REFERENCES_SECTION` | 4,471 |
| `REFERENCES_SPEC` | 2,539 |
| `HAS_SUB_SECTION` hierarchy edges | 13,797 |
| `HAS_SECTION` | 623 |
| Void sections | 170 |
| Release-keyed Spec with the most sections | 38.331 Rel-19 (1,499) |
| TS with the most CRs | 38.331 (10,997) |
| Highest CR density (CQ5-3) | 38.306 (2,883 CRs / 128 distinct clauses = 22.52) |

> The 170 Void sections match the baseline in Spec Appendix A.1.3 P3-R06. Compare a local build with its own parser summary.

> **CR density.** CQ5-3 counts all releases in the numerator, which is the number of CRs linked to a hub via `MODIFIES`. The denominator uses the number of **distinct clause IDs** across the hub's release-keyed Spec nodes. Counting clauses only from the latest release can put a TS first merely because its content moved to another TS. For example, RAN3 38.463 has four sections from Rel-17 onward after directing readers to TS 37.483, which would give 868/4 = 217. Both methods produce the same top five in RAN2. The query omits hubs that have CRs linked by `MODIFIES` but no release-keyed Spec sections.

## Local output files

| File | Purpose |
|------|---------|
| `logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json` | Dataset of 49 CQs |
| `logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json` | Direct Cypher validation results |

## Related documentation

- [Phase 3 overview](README.md)
- [Step 1 — TS parsing](step1_ts_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j_loading.md)
- [TS structure ontology build guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Designed the CQ dataset with 25 questions in five categories. |
| 2026-03-31 | Direct Cypher validation recorded 24/25 PASS. |
| 2026-03-30 | Expanded the dataset from 25 to 41 questions (six structure, three reference, two CR, two Resolution, and three combined analysis questions). |
| 2026-03-30 | Changed CQ2-5 from 38.321 to 38.331 (zero results) to 38.3 to 38.331 (one result). |
| 2026-03-30 | Direct Cypher validation recorded 41/41 PASS (100%). |
| 2026-06-10 | Release integrity passed R1–R6. Stage 5 replaced the Neo4j data with release-keyed data (14,397 sections, 6/6 integrity checks, 49/49 CQs). The Qdrant reload was deferred in §3.6. |
| 2026-09-23 | R5 now fails when the cover does not supply `specVersion`. The previous behavior was to warn or omit the check. Changed the cover selector `ts_cover_metadata._find_doc` to search both slots, like the body parser, so it can also find converted `.doc` files in `derived`. |
| 2026-10-14 | Changed the CQ5-3 denominator to count distinct clause IDs across all releases, matching the numerator's scope. The top five stayed the same. Revalidated 49/49 and updated the counts and interpretation notes from the release-keyed graph. |
| 2026-10-17 | Corrected cross-document citation parsing (`ts_citation`, [Step 1](step1_ts_parsing.md), cross-references), then parsed and loaded again. `REFERENCES_SECTION` increased from 3,799 to 4,471 and `REFERENCES_SPEC` from 1,868 to 2,539. Sections, tables, figures, and hierarchy did not change across 60 structure files. Section edges pointing to other TS documents increased from 260 to 532. CQ validation passed 49/49. |
