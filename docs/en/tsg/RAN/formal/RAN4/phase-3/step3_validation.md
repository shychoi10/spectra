# Step-3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-3/step3_validation.md)

## Overview

Run 49 Cypher competency questions (CQs) in RAN4 Neo4j (port 7690): the 41 questions in Spec §4 (CQ1 through CQ5) and the eight added in Step 8. These queries check TS structure navigation, references between TS documents, and links from CRs and Resolutions to TSs.

## 🔴 Release-Aware Validation Layers

| Validation layer | Timing or tool | Status |
|------|------|------|
| **Release integrity (R1–R6, parser JSON)** | Stage 4 runs `validate_release_integrity.py` on the parser JSON directly. | ✅ PASS |
| ↳ R1: A release token (`-Rel-NN-`) appears in sectionId. R2: The belongsToSpec release equals the sectionId release (zero cross-release contamination). R3: specNumber matches. R4: No cross-release reference leakage. R5: Spec `specInRelease` and `specRelease` agree and `specVersion` comes from the cover (FAIL if it cannot be read). R6: The Spec node referred to by referencesSpec exists in the same release. RAN4 has referencesSpec, so all six rules apply. | | |
| **49 Cypher CQs (Neo4j)** | Run after reloading the release-keyed graph. | ✅ 49/49 PASS (41 base CQs and eight from Step 8) |

> RAN4 has no intermediate JSON-LD in this load path, so R1–R6 check the integrity of the release-aware **parser JSON** (`ts_{spec}_{release}.json`) without modifying it. All 106 specification-release combinations across 28 specifications passed, with no cross-release contamination or reference leakage. The initial check resolved 24 cross-specification references within the same release. See the change history below for the 9,018 references to Sections in other TSs after a later reparse. CQs check the loaded Neo4j graph, so run the 41 base questions and eight Step 8 questions after the release-keyed reload (Stage 5).

## Result Summary

These are saved results from an earlier run. On each PC, check the results against that run's input scope and loaded graph.

| Status | Count |
|------|-----|
| ✅ PASS | **49** |
| ⚠️ WARN | 0 |
| ❌ FAIL | 0 |
| 💥 ERROR | 0 |
| **Total** | **49 (100%)** |

## Results by CQ Group

| Group | CQ count | PASS | Description |
|------|-------|------|------|
| **CQ1. TS structure navigation** | 16 | 16 | Section hierarchies, Table and Figure containment, keyword searches, and counts by level. |
| **CQ2. References between TSs** | 8 | 8 | REFERENCES_SECTION, REFERENCES_SPEC, and top-N analysis. |
| **CQ3. CR to TS links** | 8 | 8 | CR-to-Spec MODIFIES relationships and filters for company, WorkItem, and Release. |
| **CQ4. Resolution to TS links** | 4 | 4 | Resolution to CR to Spec path. |
| **CQ5. Combined analysis** | 5 | 5 | Total counts, contribution by company, and changes by release. |
| **P3-S8. Step 8** | 8 | 8 | Entity counts, definedInSection consistency, Feature relationships, disjointWith, granularity distribution, core IE baseline, LTM cap, and Feature parity. |
| **Total** | **49** | **49** | |

## Individual CQ Results

### CQ1. TS Structure Navigation (16/16 PASS)

| CQ | Question | Result |
|----|------|------|
| CQ1-1 | Sections in 38.133 | ✅ 25 rows |
| CQ1-2 | Subsections of 38.133-10.1 | ✅ 25 rows |
| CQ1-3 | Ancestor path for 38.133-10.1.1 | ✅ 2 rows (breadcrumb) |
| CQ1-4 | Level 1 Sections in 38.133 | ✅ 80 rows |
| CQ1-5 | Tables contained in 38.133-9.2.5.1 | ✅ 25 rows |
| CQ1-6 | Figures contained in 38.141-2-J.3 | ✅ 9 rows |
| CQ1-7 | Section containing Table 38.101-1-T5.2-1 | ✅ 1 row |
| CQ1-8 | Tables in 38.101-1 | ✅ 25 rows |
| CQ1-9 | Sections with 'measurement' in the title in 38.133 | ✅ 25 rows |
| CQ1-10 | TSs and Sections with table number '4.3-1' | ✅ 10 rows |
| CQ1-11 | Level 2 Sections in 38.104 | ✅ 25 rows |
| CQ1-12 | Subsections of 38.101-1-6 | ✅ 25 rows |
| CQ1-13 | Void Sections in 38.133 | ✅ 25 rows |
| CQ1-14 | Table count for 38.101-4-A.3.2.2.2 | ✅ 1 row (Rel-19, 47 tables) |
| CQ1-15 | Level 3 Sections in 38.133 | ✅ 25 rows |
| CQ1-16 | Top five RAN4 Specs by Section count | ✅ 5 rows |

### CQ2. References Between TSs (8/8 PASS)

| CQ | Question | Result |
|----|------|------|
| CQ2-1 | Sections in other TSs referenced by 38.101-1-3.2 | ✅ 4 rows |
| CQ2-2 | Sections that reference 38.133-7.1.2 | ✅ 25 rows |
| CQ2-3 | Ten Sections with the most incoming references | ✅ 10 rows |
| CQ2-4 | Ten Sections with the most outgoing references | ✅ 10 rows |
| CQ2-5 | Top ten TS-to-TS reference pairs | ✅ 10 rows |
| CQ2-6 | Top five Specs referenced by 38.101-1 | ✅ 4 rows |
| CQ2-7 | Top ten Spec-to-Spec REFERENCES_SPEC pairs | ✅ 10 rows |
| CQ2-8 | Internal references within 38.133 | ✅ 1 row |

### CQ3. CR to TS Links (8/8 PASS)

| CQ | Question | Result |
|----|------|------|
| CQ3-1 | Which TS does a given CR modify? | ✅ 1 row |
| CQ3-2 | CRs modifying 38.133, with Section structure | ✅ 1 row |
| CQ3-3 | CRs modifying 38.133 | ✅ 10 rows |
| CQ3-4 | CRs with '4.2' in clausesAffected | ✅ 10 rows |
| CQ3-5 | TSs modified by CRs for WorkItem 'NR_newRAT-Perf' | ✅ 10 rows |
| CQ3-6 | Huawei CR count for 38.133 | ✅ 1 row |
| CQ3-7 | Top ten companies modifying 38.133 | ✅ 10 rows |
| CQ3-8 | CR count for 38.133 in Rel-18 | ✅ 1 row |

### CQ4. Resolution to TS Links (4/4 PASS)

| CQ | Question | Result |
|----|------|------|
| CQ4-1 | Resolution to CR to 38.101-1 paths | ✅ 10 rows |
| CQ4-2 | Number of Resolutions modifying 38.133 | ✅ 1 row |
| CQ4-3 | CRs PRESENTED at RAN4#111 that modify 38.133 | ✅ 1 row |
| CQ4-4 | Resolutions for WorkItem 'NR_newRAT-Perf' linked to a TS | ✅ 1 row |

> Note: CQ4-1 selects the Spec with the most Resolution-to-CR-to-Spec pairs, breaking ties by ascending specNumber. After the parser correctly limited each Resolution body to a paragraph in the meeting report, 38.133 had only six pairs from three Resolutions. The other references that previously filled ten rows came from bodies that concatenated multiple Agreements, including 1,029 references in AGR-93-7.5.4.4-001. In the recorded review, 38.101-1 had ten pairs and the CR number written in each of the ten decision bodies matched the linked target. CQ4-4 yields one row for 38.133 and one Resolution. Although 6,348 CRs for that WorkItem modify at least 12 Specs, AGR-90bis-6.11-003 is the only Resolution that lists CR numbers directly, and all four CRs in its body table (R4-1904354 through R4-1904357) modify 38.133. The old graph was not retained, so the source Resolutions for the previous ten rows could not be recounted.

### CQ5. Combined Analysis (5/5 PASS)

| CQ | Question | Result |
|----|------|------|
| CQ5-1 | Number of CRs changing 38.133 overall | ✅ 1 row |
| CQ5-2 | Top five TSs by Huawei CR contribution | ✅ 5 rows |
| CQ5-3 | Top ten TSs changed in Rel-18 | ✅ 10 rows |
| CQ5-4 | Top ten RAN4 TSs by CR count, including Section count | ✅ 10 rows |
| CQ5-5 | CRs linked to Resolutions for 38.133 in Rel-18 | ✅ 1 row |

## Runtime Environment

- Neo4j: `bolt://localhost:7690` (container `neo4j-tdoc-ran4`)
- Authentication: user `neo4j` and `NEO4J_PASSWORD` from `.env`
- Data: 22,374 Sections, 13,190 TSTables, 854 TSFigures, and the existing Phase 1–2 graph (**historical latest-only data** before the reload). The completed release-aware reload had 77,895 release-keyed Sections.

## Pass Criteria

| Status | Condition |
|------|------|
| ✅ PASS | `row_count >= expected_min_rows` and `guard_defects` is empty. |
| ⚠️ WARN | `0 < row_count < expected_min_rows`. |
| ❌ FAIL | The row count falls below the threshold with no results, or `guard_defects` is nonempty. |
| 💥 ERROR | Cypher failed to execute. |

The guard checks identifiers, schema, specification identity, and the `nonzero_columns` and `nonnull_columns` declared by a CQ. See the [CQ explanation in the Phase 3 overview](README.md#cq-results) for interpreting a zero aggregate.

## Script and Usage

```bash
python scripts/tsg/RAN/formal/RAN4/phase-3/validation/01_validate_cq_cypher.py
```

## Input and Output

```
Input:  logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json (49 CQs)
Output: logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json
```

## Related Documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)
- [TS Structure Ontology Spec and deployment ontology guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change History

| Date | Change |
|------|----------|
| 2026-06-10 | Switched to release-aware parsing of the final version per release, using parser JSON directly as the source of truth. Added release tokens to sectionId, split Spec nodes by specification and release, added specInRelease and specRelease, and added validate_release_integrity.py. Deferred reloading Neo4j. |
| 2026-09-23 | Strengthened R5 to fail when a Spec node's `specVersion` cannot be read from the cover. This previously triggered no check or only a warning. Corrected cover file selection in `ts_cover_metadata._find_doc`, which looked only in the `source` slot and could miss the `derived` conversion of a distributed .doc. Cover discovery now uses the same two-slot rule as body parsing. |
| 2026-10-17 | Corrected cross-document citation parsing in `ts_citation` for parentheses between the citation introducer and the document number, bibliography indices after section numbers, trailing letters, lists, and ranges. Reparsed and reloaded. REFERENCES_SECTION grew from 40,164 to 61,629 (21,650 additions and 185 removals). The removed links had assigned sections cited by another document's bibliography entry to the current TS. REFERENCES_SPEC grew from 6,482 to 8,864. Sections, tables, figures, and hierarchy were unchanged across all 107 structure files. Section relationships to other TS documents increased from 6,418 to 9,018. There were no relationships across releases. All 49 CQs passed. |
