# Step 3: CQ validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-3/step3_validation.md)

## Overview

Validate the RAN3 Phase 3 TS structure graph with 49 competency questions (CQs): 41 base questions and eight added in Step 8. The validator runs Cypher directly to check the graph.

## Release-aware validation layers

| Validation layer | Timing and tool | Status |
|------------------|-----------------|--------|
| **Release Integrity (R1–R6, JSON-LD)** | Stage 4, `validate_ts_jsonld.py` §10.4 | PASS |
| ↳ R1: sectionId includes a release token. R2: release of belongsToSpec matches release of sectionId. R3: specNumber matches. R4: no unintended cross-release references. R5: `specInRelease` and `specRelease` agree, and `specVersion` was read from the cover. Missing version fails validation. R6: a same-release Spec node exists for `referencesSpec`. | | |
| **49 Cypher CQs (Neo4j)** | Run after the release-keyed graph reload | 49/49 PASS (41 base plus eight from Step 8) |

> R1–R6 check the release-aware JSON-LD non-destructively. All passed, with zero cross-release contamination or reference leakage. The 49 CQs query the graph after the Stage 5 release-keyed reload.

## Stage

| Stage | Task | Status |
|-------|------|--------|
| 3-1 | Run 49 CQs using Cypher | Complete (49/49 PASS) |

## Technology stack

| Component | Choice |
|-----------|--------|
| Direct Cypher | Neo4j Python driver |
| Neo4j | bolt://localhost:7689 (RAN3 database) |

## Validation results

These results are from saved `cq_cypher_results.json`. See the [Phase 3 guide](README.md#cq-results) for the scope of Step 8's aggregate CQs and how to interpret zero counts.

| Metric | Result |
|--------|--------|
| PASS | 49 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query pass rate** | **49/49 (100%)** |

## Results by CQ category

| Category | Coverage | Count | Result |
|----------|----------|------:|--------|
| CQ1_TS구조탐색 | Section hierarchy, breadcrumbs, tables and figures | 16 | 16/16 PASS |
| CQ2_TS간참조 | References between TS | 8 | 8/8 PASS |
| CQ3_CR연결 | CR-to-Spec links and clausesAffected | 8 | 8/8 PASS |
| CQ4_Resolution연결 | Resolution-to-CR-to-Spec paths | 4 | 4/4 PASS |
| CQ5_통합분석 | CR density, table and figure distributions, and company contributions | 5 | 5/5 PASS |
| P3-S8 (Step 8) | Entity counts, definedInSection integrity, Feature edges, disjointWith, granularity distribution, core IE baseline, LTM cap and Feature parity | 8 | 8/8 PASS |
| **Total** | | **49** | **49/49 (100%)** |

### RAN3 CQ breakdown (41 base CQs, plus eight in the README)

| Category | RAN3 | Examples |
|----------|-----:|----------|
| TS structure | **16** | Void sections, depth distribution, top five tables and figures |
| TS cross-references | **8** | Overall counts and top five internal references |
| CR linkage | **8** | Match clausesAffected to Section |
| Resolution linkage | **4** | Resolution-to-CR-to-Spec path |
| Combined analysis | **5** | CR density and table and figure distributions |

## CQ dataset design

### Intended readers

| Persona | Primary need |
|---------|--------------|
| HW/SW engineer | Navigate the TS structure and find related tables and figures. |
| Standards engineer | Track CR-to-TS changes and references between TS. |
| Strategy and planning | Identify change trends by release and contributions by company. |
| Decision tracking | Follow the Resolution-to-CR-to-TS path. |

### Question design principles

1. **Section hierarchy.** Navigate breadcrumbs, parents and children.
2. **Cross-reference analysis.** Follow references between TS.
3. **Links to Phases 1 and 2.** Query CR-to-TS and Resolution-to-CR-to-TS links.
4. **Natural-language questions.** Formulate questions without internal IDs.

### Question examples

| Type | Example |
|------|---------|
| Structure | How many sections are at each level in 38.413? |
| Structure | Which five TS have the most sections? |
| Structure | Which sections are marked Void? |
| Reference analysis | How many `REFERENCES_SECTION` edges are there? |
| Reference analysis | Which section does 38.401 reference most often within itself? |
| Change tracing | Which CRs match existing sections through clausesAffected? |
| Decision tracing | Which TS was modified most often along Resolution-to-CR-to-Spec paths? |
| Combined analysis | What is the ratio of CRs to sections for each TS? |

## Known limits

| Item | Details |
|------|---------|
| TSTable | 64 captioned tables across 115 release-keyed Specs. Most IE definitions use ASN.1. |
| Cross-references | There are 934 REFERENCES_SECTION edges, including 83 to other TS. Examples include 38.421 to 38.411 (15), 38.471 to 38.411 (15), 38.455 to 38.413 (13), 38.473 to 38.423 (10), and 38.473 to 38.413 (10). The interface protocols are largely independent. |
| ASN.1 | In 38.413, 38.423 and 38.473, PL-style ASN.1 content is neither emitted as Sections nor stored as section text. |
| Warnings | 23 across the release-keyed results. The breakdown is nine for 38.463 (Rel-15–19), three each for 38.460, 38.462 and 38.455, two for 38.423, and one each for 38.420, 38.470 and 38.473. Most are heading-style issues in small TS. |
| Small TS | In Rel-19, 13 of the 23 TS have 3–12 sections. The CQs concentrate on larger TS. |
| TS with relocated content | From Rel-17, 38.460, 38.462 and 38.463 refer to TS 37.48x for the body text, sometimes specifically to TS 37.483. For example, 38.463 fell from 350 sections in Rel-16 to four in Rel-19, and 38.460 from 30 to three. This reflects the published versions. |

## Key data counts

These values were measured on the release-keyed graph at bolt://localhost:7689. Section, TSTable and TSFigure totals span 115 release-keyed Specs for 23 TS and match the release-aware baseline in Spec Appendix A.1.3.

| Item | Count |
|------|------:|
| Sections | 16,281 |
| TSTable | 64 |
| TSFigure | 1,924 |
| REFERENCES_SECTION | 934 |
| REFERENCES_SPEC | 1,059 |
| Hierarchy (HAS_SUB_SECTION) | 15,361 |
| HAS_SECTION | 920 |
| Void sections | 660 |
| Most sections in a release-keyed Spec | 38.473 Rel-19 (1,053) |
| Most CRs for a TS | 38.423 (3,628) |
| Highest CR density (CQ5-3) | 38.470 (431 CRs / 70 distinct section numbers = 6.16) |

> **Denominator for CQ5-3.** The numerator counts all CRs linked to the hub by MODIFIES across releases, so the denominator counts **distinct section numbers** across every release-specific Spec for the hub. Using only the most recent release made TS with relocated content rank first: 38.463 at 868/4 = 217.0 and 38.460 at 45.67. That ratio divided changes from all versions by the sections left after relocation. Hubs with MODIFIES edges but no Sections because they have no release-keyed Spec are excluded.

## Logs

| File | Purpose |
|------|---------|
| `logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json` | Test dataset with 49 CQs (41 base plus eight from Step 8). `metadata.total_cqs` remains 41. |
| `logs/tsg/RAN/formal/RAN3/phase-3/cq_cypher_results.json` | Direct Cypher validation results |

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-3/validation/01_validate_cq_cypher.py` | Validate CQs with Cypher |

## Run

```bash
# Validate CQs using Cypher
python scripts/tsg/RAN/formal/RAN3/phase-3/validation/01_validate_cq_cypher.py
```

## Related documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 2: Load Neo4j](step2_neo4j_loading.md)
- [TS structure ontology and deployment guide](../../../../../common/process/internal_ontology_guide.md) ([Formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Designed the CQ dataset with 41 CQs across five categories. |
| 2026-04-06 | Direct Cypher validation passed 41/41 CQs. |
| 2026-06-10 | Passed all six Release Integrity checks on JSON-LD with no cross-release contamination or leakage. Completed the Stage 5 destructive reload (16,268 release-keyed Sections, six gates passed) and revalidated 49/49 CQs. Qdrant reload remained deferred under §3.6. |
| 2026-09-23 | Strengthened R5 to fail on a Spec node whose `specVersion` was not read from the cover. Updated `ts_cover_metadata._find_doc` to use both the source and derived slots, like the body parser, so it can find the DOCX converted from a DOC release. |
| 2026-10-14 | Corrected the CQ5-3 denominator from the latest release's section count to distinct section numbers across all releases. This removed the artificial top ranking of 217.0 for 38.463 after its body was relocated. Revalidated 49/49 CQs and updated key measurements and limits from the release-keyed graph. |
| 2026-10-17 | Reparsed and reloaded after correcting cross-document citations in `ts_citation`, described in [Step 1](step1_ts_parsing.md). REFERENCES_SECTION rose from 495 to 934 (452 added and 13 removed) and REFERENCES_SPEC from 939 to 1,059. Sections, tables, figures and hierarchy stayed unchanged across all 115 structure files. Removed links that treated another document's section (for example §6 of IETF RFC 5905) as a local one. Section edges into other TS rose from 21 to 83. All 49 CQs passed. |
