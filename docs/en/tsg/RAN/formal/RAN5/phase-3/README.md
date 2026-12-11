# RAN5 Phase 3 — TS Structure Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-3/README.md)

The inputs, parser and database counts, CQ results, and references to reruns describe earlier migration and validation records. For a new run, follow the execution order and Step guides and record the input scope along with the results.

For the authoritative reference counts, see [verification after correcting references](#verification-after-correcting-references): 78,912 section-reference pairs, of which 20,476 target TS 38.533. The historical figures of 79,042 and 20,492 in the earlier tables predate the correction. Neither the database nor the parser was rerun for this documentation edit.

## Overview

This phase extracts section hierarchies, table and figure metadata, clause cross-references, and cross-specification references from RAN5 technical specifications (38.5xx). Links to Phase 1 Spec nodes let you trace change requests (CRs) to affected specifications and clauses.

RAN5 technical specifications describe user equipment (UE) conformance tests. Tables carry much of the test setup and parameter data (84,103 Sections and 59,488 TSTables in the recorded build). One release can span up to eleven Word files. The Neo4j loader consumes parser JSON directly, without generating a Phase 3 instance JSON-LD corpus.

## Goals

- **Data.** 15 RAN5 TS documents: 38.508-1, 38.508-2, 38.509, 38.521-1 through 38.521-5, 38.522, 38.523-1 through 38.523-3, 38.533, 38.551, and 38.561.
- **Core capabilities.** Navigate conformance test sections, find test tables, trace clause, annex, and specification references, and connect CRs to their TS.
- **Competency questions (CQs).** 49 questions (41 plus eight for the Step 8 Entity Layer), in `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json`.

## Inputs

| Input | Location | Count |
|------|------|-----|
| TS source documents (Word), by release | `data/corpus/tsg/RAN/formal/TS/RAN5/source/{spec}/Rel-{NN}/` | 15 specifications and 66 (spec, release) pairs. |

Coverage varies by release (Rel-15: 12 specifications, Rel-16: 12, Rel-17: 15, Rel-18: 15, Rel-19: 12).

| Releases | Specifications |
|------|------|
| Rel-15–Rel-19 | 38.508-1, 38.508-2, 38.521-1 through 38.521-4, 38.522, 38.523-1, 38.523-2, and 38.533 (ten) |
| Rel-15–Rel-18 | 38.509 and 38.523-3 (two) |
| Rel-17–Rel-19 | 38.521-5 and 38.561 (two) |
| Rel-17–Rel-18 | 38.551 (one) |

For the ten specifications listed for Rel-15 through Rel-19, the Rel-15 `source/` folders contain only `.doc` and `.zip` files. The parser loads the converted `.docx` copies under `data/corpus/tsg/RAN/formal/TS/RAN5/derived/{spec}/Rel-15/`. It reads from both trees and prefers `source/` when filenames match. See `scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py`. Phase 3 does not use files directly under `derived/{spec}/`.

Another 38 reference specification folders (34.xxx, 36.xxx, and 37.xxx) have release directories but no body documents, so the parser skips 117 (spec, release) pairs. See `skipped_spec_releases` in `parse_summary_release.json`. No specification was excluded (`excluded_specs`).

The parser reads `source/{spec}/Rel-{NN}/` alongside the DOCX fallback under `derived/{spec}/Rel-{NN}/`. It excludes files immediately under a specification folder. Phase 11 TS-0 downloads new editions to `ontology/input/tsg/RAN/formal/TS/RAN5/`, which neither Phase 3 nor Phase 7 reads. The recorded 15 folders contained 55 Word files; eight folders (38.508-1, 38.509, 38.521-1, 38.521-4, 38.522, 38.523-1, 38.533, and 38.561) held versions older than the latest downloaded release.

## Migration to release-aware data

**Background.** The earlier corpus held only the latest edition of each TS, so a Rel-15 query could include later content. The release-aware design stores the last version of each TS in each available release from Rel-15 through Rel-19. The migration completed the stages below.

| Area | Result |
|------|------|
| **Stage 4 (parse and validate without replacing existing data)** | Updated `parse_ts_docx.py` to process each release separately. `validate_release_integrity.py` validates the parser JSON directly (R1–R6), with all checks passing in the recorded rerun. In R6 all 22,409 cross-specification references resolved: 22,350 to the same release and 59 to the closest earlier release. |
| **Recorded parser output before reference correction** | **66 (spec, release) pairs**, 84,103 Sections, 59,488 TSTables, 2,151 TSFigures, 752 void sections, 79,042 section cross-references (`refsSection`), 22,409 cross-specification references (`refsSpec`), and 4,866 warnings, recorded in `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`. |
| **New ID format** | `sectionId = {specNumber}-{release}-{sectionNumber}`, for example `38.508-1-Rel-15-4.9.9`. Table and figure IDs use the same pattern. One Spec node per (specNumber, release) pair carries `specInRelease` and `specRelease`. |
| **Stage 5 (replace the Neo4j data and reload)** | See the counts recorded during the migration below. |
| **Stage 5 (Qdrant, earlier migration run)** | The run embedded only necessary chunks (item 0, selective re-embedding, in `docs/common/process/spectra_operations_rulebook.md` §3.6). It retained **29,748** latest points in `ran5_ts_sections`, adding `isLatest=true` and matching-release lists in `specReleases` without re-embedding. It updated the lists for 28,407 section groups. It embedded **8,300** historical points with body text different from the latest edition (`isLatest=false`, `releaseAware=true`). The resulting 38,048 points matched the observed Qdrant count. |

Neo4j observations from the migration (port 7691). See the last section for corrected reference counts.

| Item | Value |
|------|-----|
| Section | 84,103. All had release keys and none used the old format. Of these, 81,965 also carried `ConformanceTest` as described under RAN5 input characteristics. |
| TSTable / TSFigure | 59,488 / 2,151, all linked to a section |
| Spec nodes | 91 release-independent and 76 per-release (66 TS and ten Phase 5 TR, from 38.903 and 38.905 for Rel-15 through Rel-19) |
| `IN_RELEASE_OF` | 76 |
| `BELONGS_TO_SPEC` | 84,103 |
| `HAS_SECTION` (level 1) / `HAS_SUB_SECTION` and `PARENT_SECTION` | 717 / 83,386 |
| `CONTAINS_TABLE` and `TABLE_IN_SECTION` | 59,488 each |
| `CONTAINS_FIGURE` and `FIGURE_IN_SECTION` | 2,151 each |
| `REFERENCES_SECTION` and `REFERENCED_BY_SECTION` | 79,042 each before correction (46,869 within a TS, 32,173 across TS documents, and none to clauses in another release) |
| `REFERENCES_SPEC` | 22,409, all to release-independent Spec nodes |

The section IDs, titles, and section-table links matched parser outputs. Other incoming relationships included 38,142 Phase 4 `MODIFIES_SECTION`, 3,766 entity `definedInSection`, and 2,276 Email Layer `ANCHORS`. The count for Feature `HAS_COMPONENT_SECTION` and for `IMPACTS_SECTION` was zero.

`neo4j/migrate_to_release_aware.py` captures relationships from CRs, TRs, entities, and Features before deleting the old Sections and restores them on the new nodes: `MODIFIES_SECTION`, `MODIFIED_BY_CR`, `IMPACTS_SECTION`, `SECTION_IMPACTED_BY`, `HAS_COMPONENT_SECTION`, and `definedInSection`. CR edges target the CR's intended release. Other edges use the latest release. If no matching section number exists in that release, the script looks in an earlier release, then in a later release, and drops edges without any match. It reruns the loader after deletion and reapplies the `ConformanceTest` label. The nine gates check for stable release-independent Spec edge counts, no old-format Sections, new release-keyed Sections, IN_RELEASE_OF edges, cross-specification edges targeting release-independent Spec nodes only, restored ConformanceTest labels, unchanged counts of non-Section ConformanceTest nodes, no broken edges, and matching numbers of resolved and restored edges. The script saves the edge capture in `capture.pending.json` before deleting the old data and removes the file after all gates pass. If interrupted after deletion, the next run also restores those edges. Counts in the script's opening comments (33,047 ConformanceTest labels and 31,600 MODIFIES_SECTION) refer to the pre-reload graph.

Qdrant scripts and report:

- `scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/05_parse_release_sections.py` compares body hashes by specification and section number across releases, selecting for re-embedding only groups that differ from the latest edition. It writes `vectordb/parsed/ts/RAN5/release-aware/release_groups.json`.
- `scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/02_load_release_points.py` snapshots the collection before loading unless `--skip-snapshot` is specified. A point ID is a hash of its chunk ID, so duplicate chunk IDs overwrite the same point.
- The earlier run passed four gates with 8,301 planned chunks and 8,300 points. `38.533-Rel-19-14.4.4.1.4.3-001` appeared twice in its `release_groups.json` and resolved to one point. The Stage 5 total of 29,748 + 8,300 = 38,048 belongs to that run.
- The saved local report `logs/common/RAN5/release-aware-migration/vdb_report.json` records 31,250 latest, 7,441 releaseAware, and 38,691 total points, with 7,441 planned chunks and 7,441 unique points. All five gates passed: latest count retained, total reconciled, zero embedding failures, planned/processed/failed chunk counts reconciled, and releaseAware and planned unique counts matching. This comparison reads saved outputs rather than restarting or remeasuring the database.
- The answer pipeline filters out `releaseAware=true` points for default searches. A release-specific search selects points listing that release in `specReleases` (`scripts/capability/answer/answer_pipeline/catalog_helpers.py`).

Notes:

- The 4,866 parsing warnings fall into these groups:
  - 2,766 headings with unusable section numbers. They include 2,645 heading-style lines starting with a dash and tab (2,610 in 38.508-1, often SIB1 headings), 110 headings with numbered ranges (86 in 38.508-1, including void and FFS ranges), and eleven other malformed numbered lines or note markers (for example, `5.3.3.1.3..3`). The parser reports such lines and attaches the following text to the preceding section.
  - 698 duplicate table IDs distinguished with suffixes, 698 body-style headings recognized as sections, 447 duplicate figure IDs, 228 duplicate section IDs, 27 repaired section numbers, and two annex headings recovered from the following paragraph.
  - A body-style heading is promoted only if its section number fits the document order. Duplicate section IDs append their following text to the existing section.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse the TS documents, merge multipart files, and verify release integrity in parser JSON | [TS parsing](step1_ts_parsing.md) |
| Step 2 | Read parser JSON directly, attach per-release Spec nodes to Phase 1 nodes, load Sections, TSTables, TSFigures, and relationships, and apply the `ConformanceTest` label | [Neo4j loading](step2_neo4j_loading.md) |
| Step 3 | Verify all 49 CQs with Cypher | [CQ validation](step3_validation.md) |
| Step 8 | Load the Entity Layer described below | — |

The Step guides retain single-edition counts of 33,948 Sections, 25,911 TSTables, 924 TSFigures, 223 void sections, 14,709 `refsSection`, 3,531 `refsSpec`, and 2,117 warnings. The first parse had 10,349 Sections. The current graph is release-aware.

## CQ results

| Item | Value |
|------|-----|
| CQ count | 49: structure navigation (16), cross-TS references (eight), CR links (six), Resolution links (four), integration (seven), and Step 8 (eight). |
| Result | 49/49 PASS (`logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json`) in the recorded run. |

Four CQs (CQ4-1 through CQ4-4) follow both the TDoc that a conclusion addresses (`ABOUT_TDOC`) and TDocs named in the conclusion body (`REFERENCES`) to reach CRs (`[:ABOUT_TDOC|REFERENCES]`). The queries returned 9, 5, 6, and 1 rows, involving 18 conclusions and 19 CRs. The CQ4 section of [CQ validation](step3_validation.md) explains the graph path and the rule for choosing the specification.

During the historical check, all 49 Cypher queries were rerun read-only and matched the result file's row counts. Dataset metadata still states `total_cqs` as 41, from before the eight Step 8 questions. The metadata records changes during the release-aware migration to queries that originally hardcoded section IDs: CQ1-2, 1-3, 1-5, 1-6, 1-12, 2-1, and CQ3-2.

The validator (`validation/01_validate_cq_cypher.py`) checks each CQ's minimum row count (default one) and `guard_defects`. Guards check identifiers, schema, specification identity, and declared `nonzero_columns` and `nonnull_columns`. The saved results below distinguish explicit zero-row allowances from tests of returned values.

- CQ2-8 (section links from 38.521-1 to 38.533) returned zero rows. The dataset flags `allow_zero` and cites single-edition section counts of 1,179 and 3,065.
- P3-S8-CQ03 (Feature links to RRCParameter, CapabilityItem, and Procedure) returned 22 rows, one per Feature, with zero edges because the RAN5 graph has no nodes of those three classes.
- P3-S8-CQ06 returned one row per RRC IE (`CodebookConfig-r16`, `LTM-Config-r18`, `BeamFailureRecoveryConfig`, `TCI-State`, `TCI-UL-State-r17`, and `RadioLinkMonitoringConfig`), each `found=false` because RRCParameter is absent.
- P3-S8-CQ07, on 28 LTM capabilities, counts item-level CapabilityItems with names starting with `ltm-` and returned one row with `ltm_cap_count` equal to zero.

The dataset marks the entity classes in P3-S8-CQ03, CQ06, and CQ07 as `absent_by_design`. RAN5 UE conformance specifications do not define IEs or protocol procedures (Spec §2). The expected value is zero, but these questions declare no automatic value check.

## RAN5-specific input characteristics

| Item | Details |
|------|------|
| TS count | 15 in 38.5xx, covering 66 (spec, release) pairs |
| Multipart files | 38.523-1 includes 11 Word documents per release for Rel-18 and Rel-19 and eight for Rel-17. In Rel-18 and Rel-19, 38.533 has ten files per release, 38.521-1 seven, 38.508-1 five, 38.521-2 four, and 38.521-4 three. Files with `cover` in the filename provide a version number but no body. The parser processes the other files by name, maintaining section-number order and duplicate-ID checks across inputs, then sorts file groups by first section number. |
| Largest TS | 38.533 has 25,146 Sections across five releases (30% of the total), and 12,671 Sections and 9,017 TSTables in Rel-19 alone. Next is 38.523-1 with 22,181 Sections. |
| Heading depth | Levels 1–10, with 25,143 at level 5 and 24,392 at level 6. Of 13,688 sections at level 7 or deeper, 6,862 come from 38.523-1 and 2,954 from 38.521-4. |
| Heading styles | Initial `toc N` styles are skipped. The parser recognizes `Heading 1`–`Heading 7`, `Heading 8` for annexes (treated as level 1), and nonstandard styles such as `Heading 3 Specs` and `Heading 2.Head2A.2`. |
| Releases without requirements text | In 28 (spec, release) pairs across 12 specifications, the 170 Sections hold only notices pointing to the following release and void sections. To verify a requirement, follow the reference to the applicable edition in the source. |
| `ConformanceTest` label | The loader applies this label to all sections in ten specifications (38.508-1, 38.508-2, 38.509, 38.521-1 through 38.521-4, 38.523-1, 38.523-3, and 38.533), for 81,965 nodes. See `PLAN["RAN5"]` in `scripts/tsg/RAN/formal/common/classification/add_neo4j_section_labels.py`. Sections of 38.521-5, 38.522, 38.523-2, 38.551, and 38.561 do not receive this label. The labeled sections carry `granularity: section`, distinct from Entity Layer ConformanceTest nodes with `granularity: item`. |
| Cross-specification references | References containing a TS number but no section number are stored as `referencesSpec`. Parser JSON holds the TS number, and Neo4j links it to the release-independent Spec through `REFERENCES_SPEC`. |

## Interpreting verification results

| Item | Details |
|------|------|
| Section links during entity reload | The common loader (`scripts/common/ontology/entity_loader_common.py`) uses `SectionResolver` to map a Qdrant payload's release-independent `sectionId`, such as `38.533-7.5.1.6.4.1`, to the Neo4j Section ID in the highest matching release and writes `definedInSection`. This matches `neo4j/migrate_to_release_aware.py` without a specified release. It resolves by section number rather than the chunk's release. `links.definedInSection` logs attempted (`requested`), linked (`linked`), and unresolved (`unresolved`) counts. The recorded run linked all 3,766 ConformanceTest keys with zero unresolved. It pruned 1,001 old item nodes that were absent from the new extraction (`pruned`). The CapabilityItem and PerformanceRequirement extractors choose a representative section for duplicate names by `document_order`, not Qdrant result order. The loader replaces existing `definedInSection` edges for the affected label and completes edge deletion, insertion, and node cleanup in one transaction, logging removed edges under `edges_replaced`. The rerun left no stale edges to old sections. |
| Releases without requirements text | For the 28 pairs that point readers to the next release, a graph query restricted to that release only finds Scope, References, General, or Void sections. |
| Headings that start with a dash | The 2,610 lines in 38.508-1 that follow the dash and SIB1 pattern do not start new Sections. Their text is attached to the preceding section. |
| Range headings | Apart from the 110 warnings, 59 range headings were accepted by reading the first number as the section and the remainder as its title. For example, 38.533 Rel-19 section `4.5.3.8` preserves the range end `4.5.3.10` in its title, and a void annex range in 38.521-1 Rel-17 becomes section `A` with the rest of the range in its title. |
| Data-quality CQ candidate baselines | The Tier 2 table below records the pre-correction baselines and observations. See the final section for accepted values and later checks. |
| CQ PASS | CQ2-8 passed with zero rows. The recorded P3-S8-CQ03, CQ06, and CQ07 passed with zero-valued aggregates, as described above. |

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN5/phase-3/
├── README.md                                    # This document
├── step1_ts_parsing.md                          # Step 1 details
├── step2_neo4j_loading.md                       # Step 2 details
└── step3_validation.md                          # Step 3 details

scripts/tsg/RAN/formal/RAN5/phase-3/
├── ts-parser/
│   ├── parse_ts_docx.py                         # Parse TS source documents by release
│   └── validate_release_integrity.py            # Validate release integrity in parser JSON (R1–R6)
├── neo4j/
│   ├── 01_load_ts_structure.py                  # Load Neo4j directly from parser JSON
│   └── migrate_to_release_aware.py              # Release-aware reload (Stage 5)
├── entity-loader/                               # Step 8 Entity Layer loader
│   ├── 01_load_rrc_parameters.py
│   ├── 02_load_capability_items.py
│   ├── 03_load_procedures.py
│   ├── 04_load_performance_requirements.py
│   ├── 05_load_conformance_tests.py
│   ├── 06_load_features.py
│   └── 99_run_all.py                            # Run 01–06 in order
└── validation/
    └── 01_validate_cq_cypher.py                 # Validate CQs via Cypher

ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_{spec}_Rel-{NN}.json                      # (spec, release) 66 pairs
└── parse_summary_release.json

logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json                     # CQ dataset (49 questions)
logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json                   # CQ Cypher results
logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_candidates.json       # Data-quality CQ candidates (Tier 1)
logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json # Data-quality CQ candidates (Tier 2)
logs/common/RAN5/release-aware-migration/vdb_report.json                  # Qdrant release-aware load report
```

There is no RAN5 folder under `ontology/output/tsg/RAN/formal/instances/phase-3/` because the direct-loader path does not emit instance JSON-LD.

The two data-quality CQ candidate files record the following pre-correction checks. See [verification after correcting references](#verification-after-correcting-references) for the accepted baselines and later results.

| Candidate | Generator | Check at the time | Observation at the time |
|------|------|------|------|
| CQ-RAN5-P3-DQ-01 | `scripts/common/cq/data-quality/generate_candidates.py` | Section count within ±5% of 84,103 (79,897–88,308) | 84,103, in range |
| CQ-RAN5-P3-DQ-T2-02 | `scripts/common/cq/data-quality/generate_tier2.py` | `REFERENCES_SECTION` count within ±5% of 42,706 (40,570–44,841) | 79,042, outside the range |
| CQ-RAN5-P3-DQ-T2-03 | `scripts/common/cq/data-quality/generate_tier2.py` | References to 38.533 sections within ±10% of 16,157 (14,541–17,772) | 20,492, outside the range |

## Run

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-3

# Step-1: Parse and validate release integrity
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/validate_release_integrity.py

# Step-2: Load Neo4j (RAN5 must be running on 7691; --dry-run counts changes without writing)
python3 neo4j/01_load_ts_structure.py

# Step 8 after Phase 7 loads Qdrant: Load the Entity Layer (--dry-run available)
python3 entity-loader/99_run_all.py

# Step-3: Validate all CQs, including entities
python3 validation/01_validate_cq_cypher.py
```

## Feature catalogue and reviewed composition links

Answer retrieval and feature planning read feature names, search terms, and specification clauses from shared `ontology/config/feature_catalog.yaml`. The module `scripts/capability/answer/answer_pipeline/retrieve.py` derives IE prefixes, specification sections, and capability search patterns with `feature_to_retrieval_seeds`.

Step 8's `06_load_features.py` delegates to `scripts/common/ontology/load_feature_grounding.py`. The loader checks source locations, hashes, excerpts, and decision methods in each PC's `ontology/config/feature_grounding_assertions.json` against the actual target nodes before writing Feature composition links. With no review input or an empty template marked `awaiting_local_review`, `--dry-run` reports that review is pending and actual execution returns `mode: not_applied`. Verify the base section and body-text build and the Feature relationship review separately.

See the [Feature catalogue guide](../../../../../reference/ontology/config/FEATURE_CATALOG_README.md) and [ontology guide](../../../../../common/process/internal_ontology_guide.md#prepare-review-inputs-from-your-own-sources) for preparing your own catalogue and review inputs.

### Earlier extraction candidates

This table records candidate extraction in an earlier development environment, separately from any fresh installation or verification on an individual PC.

| Specification | Section number prefixes and counts |
|------|------|
| 38.508-1 | 4 (237) |
| 38.521-1 | 6 (143), 7 (190) |
| 38.521-4 | 6 (113) |
| 38.523-1 | 6 (119) |
| 38.533 | 6 (94), 8 (36) |

## Entity Layer (Step 8, standard stage)

Since `ontology/schema/tdoc-ontology.ttl` 3.0.0, the five entity classes (`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`) have been independent classes. In the four-layer Tdoc, Section, Entity, and Feature model, Step 8 loads entities.

### Standard execution order for the full phase

```
Step 1: TS docx → parse → parser JSON
Step 2: parser JSON → Neo4j Section/Table/Figure
Phase-7: Load TS sections into Qdrant
Step 8: Load the Entity Layer
   ├─ 01_load_rrc_parameters.py
   ├─ 02_load_capability_items.py
   ├─ 03_load_procedures.py
   ├─ 04_load_performance_requirements.py
   ├─ 05_load_conformance_tests.py
   ├─ 06_load_features.py
   └─ 99_run_all.py            (orchestrator)
Step 3: Validate all 49 CQs
```

### RAN5 scope

- RAN5 produces only the `ConformanceTest` entity class, as configured in `entity_loader_common.py`. The loader reads eight TS documents (38.508-1, 38.509, 38.521-1 through 38.521-4, 38.523-1, and 38.533) in `ran5_ts_sections`. Each section with a direct Test purpose child (Test Purpose (TP) in 38.523-1) corresponds to one test, with `testCaseId` of the form `{spec} §{section number}`. A simple section-number range would overcount Test purpose and Test description subsections and miss tests after §9 in 38.523-1 and 38.533. The common test environment in 38.508-1 and special testing functions in 38.509 use no test-case structure, so they produce no test items.
- The recorded graph has 3,766 item-level ConformanceTest nodes (1,152 in 38.533, 1,098 in 38.523-1, 516 in 38.521-1, 454 in 38.521-3, 330 in 38.521-4, and 216 in 38.521-2), all linked to Sections by `definedInSection`.
- Scripts for RRCParameter, CapabilityItem, Procedure, and PerformanceRequirement load zero items and report `skipped_reason` in RAN5.
- The shared `ontology/config/feature_catalog.yaml` catalogue has 22 Feature nodes. The recorded RAN5 graph has only relationships among Features (12 `disjointWith` and three `REPLACED_BY`) and no `HAS_COMPONENT_SECTION` links to Sections.

### Phase 11 integration

- On a new TS release, the Phase 11 pipeline (`scripts/tsg/RAN/formal/RAN5/phase-11/pipelines/ts_pipeline.py`, then `tasks/ts_entity.py`) runs the loader after TS-1 (KG) and TS-2 (vector database). It follows the release resolution and edge replacement rules in the verification section above.
- Run all Phase 3 Step 8 operations through `scripts/tsg/RAN/formal/RAN5/phase-3/entity-loader/99_run_all.py`.
- The loader reads the Phase 7 Qdrant collection `ran5_ts_sections` and exits with code 1 if it is absent. In a fresh build, load Phase 7 before Step 8 and the Phase 3 CQs. See `p3.entities` and `p3.cq` in `scripts/common/bootstrap/stages.yaml`.

### Competency questions

`logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json` adds eight Step 8 CQs (P3-S8-CQ01 through CQ08) about entity counts, `definedInSection` links, Feature relationships, `disjointWith`, granularity, key IE reference values, 28 LTM capabilities, and 22 Features. See the CQ results for how CQ03, CQ06, and CQ07 passed.

### Checks

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN5` checks E-01 through E-07.
- `run_all_integrity_checks.py` runs this audit across all RAN groups without specifying `--ran`.

## Related documents

- [Step 1 — TS parsing](step1_ts_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j_loading.md)
- [Step 3 — CQ validation](step3_validation.md)
- [Phase 3 specification and deployment ontology guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)


<a id="참조-정정-후-확인-범위"></a>

## Verification after correcting references

The prior statistics and CQ table describe the previous run. After correction, the parser output covers 66 specification–release pairs across 15 specifications. It excludes 117 pairs without body input and removes no whole specification. The native release validator exited with code 0, confirming 84,103 Sections, 752 void sections, 59,488 Tables, 2,151 Figures, 78,912 section-reference pairs, 22,409 specification references, and 4,866 warnings. See the local runtime `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json` and the [native release validator](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

The database reference-only update completed with `committed_and_verified`. A separate native dry-run verification exited with code 0 and found the same section-reference pairs in parser JSON and the database. There were 78,912 pairs in total and 20,476 targeting TS 38.533. Independent read queries from the original Tier 2 generator returned the same counts. The fingerprints of the in-scope 84,103 Sections and 479,969 other relationships, and the retained references' IDs and properties, were unchanged. See the runtime `logs/common/data-integrity/baseline_drift_report.json` and [reference-only loader](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

The accepted counts and NOTES for the two RAN5 Phase 3 Tier 2 checks were updated from these measurements. Tolerances, date metadata, and previous NOTES stayed intact, as did all other working-group and global baselines. See the [baseline generator](../../../../../../../scripts/common/cq/data-quality/generate_tier2.py) and the local Tier 2 input `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json`. Adopting the baseline is separate from passing verification. All four later native checks exited with code 0. The drift check evaluated 85 in-range items, with zero drift and zero skips. The Tier 1 and Tier 2 generators' verify-only checks each passed. The common data-quality CQ suite reported 85 PASS, zero NO_DATA, and zero FAIL. See the local results `logs/common/data-integrity/baseline_drift_report.json` and `logs/common/cq-data-quality/last_run_results.json`.

The previous 49/49 Phase 3 CQ result does not establish a new result for this correction. The full integrity suite was not rerun after the reference fix and baseline adoption, so these results do not establish that the 12 earlier default-mode or 13 strict-mode failures were resolved. Manual review of 201 contexts attached to edited references does not measure citation recall across the whole corpus or the semantic accuracy of all unchanged references.
