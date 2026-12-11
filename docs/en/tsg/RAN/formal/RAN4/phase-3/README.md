# RAN4 Phase 3 — TS Structure Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-3/README.md)

The inputs, parser and database counts, CQ results, and references to reruns describe earlier migration and validation records. For a new run, follow the execution order and Step guides and record the input scope along with the results.

## Overview

This phase adds section hierarchy, table and figure metadata, clause cross-references, and cross-specification references from RAN4 technical specifications (38.1xx) to the knowledge graph. Linking sections to Phase 1 Spec nodes lets you trace a change request (CR) to the affected specification and clauses.

RAN4 specifications have many tables for RF and RRM requirements and test conditions. A single release of a specification can span several Word documents (up to 21 parts for 38.133). The Neo4j loader consumes parser JSON directly. RAN4 does not generate a Phase 3 instance JSON-LD corpus.

## Goals

- **Data.** 28 RAN4 TS documents: 38.101-1 through 38.101-5, 38.104, 38.106, 38.108, 38.113, 38.114, 38.115-1, 38.115-2, 38.124, 38.133, 38.141-1, 38.141-2, 38.151, 38.161, 38.171, 38.174, 38.175, 38.176-1, 38.176-2, 38.181, 38.191, 38.194, 38.195, and 38.307.
- **Core capabilities.** Navigate the section hierarchy, analyze references, and connect CRs to the affected TS.
- **Competency questions (CQs).** 49 questions (41 plus eight for the Step 8 Entity Layer), in `logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json`.

## Inputs

| Input | Location | Count |
|------|------|-----|
| TS body documents (Word), by release | `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-{NN}/` and corresponding `derived/{spec}/Rel-{NN}/` | Recorded scope: 28 specifications and 106 (spec, release) pairs. |

Coverage varies by release (Rel-15: 12 specifications, Rel-16: 16, Rel-17: 25, Rel-18: 25, Rel-19: 28).

| Releases | Specifications |
|------|------|
| Rel-15–Rel-19 | 38.101-1 through 38.101-4, 38.104, 38.113, 38.124, 38.133, 38.141-1, 38.141-2, 38.171, and 38.307 (12) |
| Rel-16–Rel-19 | 38.174, 38.175, 38.176-1, and 38.176-2 (four) |
| Rel-17–Rel-19 | 38.101-5, 38.106, 38.108, 38.114, 38.115-1, 38.115-2, 38.151, 38.161, and 38.181 (nine) |
| Rel-19 only | 38.191, 38.194, and 38.195 (three) |

The same `source/` contains 76 reference specification folders (25.xxx, 34.124, 36.xxx, and 37.xxx). They have release folders but no body documents, so the parser skips 371 (spec, release) pairs. See `skipped_spec_releases` in `parse_summary_release.json`.

The parser excludes 38.173 because `source/38.173/` has no release folder. It contains a Word draft skeleton of TR 38.173 and archive `38173-001.zip` (see `excluded_specs`).

The parser selects inputs from `source/{spec}/Rel-{NN}/` and converted DOCX documents from the matching `derived/{spec}/Rel-{NN}/`. The source edition wins when filenames match. Files immediately under a specification folder are excluded, including the `RP-260419` v1.0.0 drafts under `source/38.195/`. Phase 11 TS-0 downloads new editions to `ontology/input/tsg/RAN/formal/TS/RAN4/`, a directory read by neither Phase 3 nor Phase 7. In the recorded state, 21 of its 29 folders (65 Word files overall) were older than the latest downloaded releases. Twenty had lower filename version codes than the downloaded versions (38.101-1 through 38.101-5, 38.104, 38.106, 38.108, 38.113, 38.115-1, 38.115-2, 38.141-1, 38.141-2, 38.151, 38.161, 38.176-2, 38.181, 38.191, 38.194, and 38.307). For 38.195, the former held only the v1.0.0 draft rather than the 19.0.0 edition in `Rel-19/`. 38.173 only had a skeleton, leaving no release edition to compare.

## Migration to release-aware data

**Background.** The earlier corpus kept only the latest TS edition, so Rel-15 queries could pick up newer material. The release-aware corpus keeps the last version of a TS for each available release from Rel-15 through Rel-19. The migration completed the stages below.

| Area | Result |
|------|------|
| **Stage 4 (parse and validate without replacing existing data)** | Updated `parse_ts_docx.py` for per-release parsing. In place of a JSON-LD validation stage, `validate_release_integrity.py` checks parser JSON directly (R1–R6). All checks passed in the recorded rerun. |
| **Recorded parser output** | **106 (spec, release) pairs**, 77,895 Sections, 45,389 TSTables, 3,042 TSFigures, 2,077 void sections, 61,629 clause cross-references (`refsSection`), 8,864 cross-specification references (`refsSpec`), and 1,566 parser warnings. See `ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json`. |
| **38.173 exclusion** | Its missing release folder explains why 28 of 29 candidate folders have data. |
| **New ID format** | `sectionId = {specNumber}-{release}-{sectionNumber}`, for example `38.133-Rel-18-9.2.1` or `38.101-1-Rel-15-6.2.4` for hyphenated specification numbers. Table and figure IDs follow the same pattern. Each (specNumber, release) pair gets one Spec node with `specInRelease` and `specRelease`. |
| **Stage 5 (replace the Neo4j data and reload)** | The premigration database was backed up outside the repository as `ran4-neo4j-PRE-release-aware-2026-06-10.tar.gz`. See the recorded counts below. |
| **Stage 5 (Qdrant, earlier migration run)** | The run embedded only necessary chunks (item 0, selective re-embedding, in `docs/common/process/spectra_operations_rulebook.md` §3.6). It retained **16,615** latest points in `ran4_ts_sections`, adding `isLatest=true` and matching-release list `specReleases` without embedding them again. It updated that list for 15,925 section groups and created **11,535** points whose historical text differs from the latest edition (`isLatest=false`, `releaseAware=true`). The observed count matched the combined 28,150 points. |

Recorded Neo4j counts (port 7690):

| Item | Value |
|------|-----|
| Section | 77,895, all release-keyed, none in the old format |
| TSTable / TSFigure | 45,389 / 3,042, all attached to sections |
| Spec nodes | 373 release-independent and 124 per-release (106 TS and 18 Phase 5 TR) |
| `IN_RELEASE_OF` | 124 |
| `BELONGS_TO_SPEC` | 77,895 |
| `HAS_SECTION` (level 1) / `HAS_SUB_SECTION` and `PARENT_SECTION` | 1,740 / 76,155 |
| `CONTAINS_TABLE` and `TABLE_IN_SECTION` | 45,389 each |
| `CONTAINS_FIGURE` and `FIGURE_IN_SECTION` | 3,042 each |
| `REFERENCES_SECTION` and `REFERENCED_BY_SECTION` | 61,629 each (52,611 within a TS, 9,018 across TS documents, and no references to clauses in another release) |
| `REFERENCES_SPEC` | 8,864, all targeting release-independent Spec nodes |

Section IDs, titles, and table-to-section links matched the parser output. Other incoming section relationships included 37,857 CR `MODIFIES_SECTION`, 396 entity `definedInSection`, 10,099 Email Layer `ANCHORS`, and one Feature `HAS_COMPONENT_SECTION`.

Before replacing Sections, `neo4j/migrate_to_release_aware.py` captures edges from CRs, TRs, entities, and Features and restores them against the new nodes: `MODIFIES_SECTION`, `MODIFIED_BY_CR`, `IMPACTS_SECTION`, `SECTION_IMPACTED_BY`, `HAS_COMPONENT_SECTION`, and `definedInSection`. The seven checks require unchanged relationship counts for release-independent Spec nodes, no old-format Sections, release-keyed Sections, IN_RELEASE_OF edges, cross-specification references to release-independent Spec nodes only, no broken edges, and equal resolved and restored edge counts. Before deletion, the script saves edges in `capture.pending.json` and deletes the file after the checks pass. If execution stops after deletion, the next run also restores edges from the file. The logs `capture.json` and `coverage_summary.json` were absent from `logs/common/RAN4/release-aware-migration/` at the documented check.

Qdrant scripts and report:

- `scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/05_parse_release_sections.py` groups clauses by release using body hashes for each specification and clause number and re-embeds only text that differs from the latest edition. It writes `vectordb/parsed/ts/RAN4/release-aware/release_groups.json`.
- `scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/02_load_release_points.py` snapshots the collection before loading unless `--skip-snapshot` is specified. Point IDs are hashes of chunk IDs, so repeated chunk IDs overwrite the same point.
- The earlier migration passed four gates with 11,538 planned chunks and 11,535 loaded points. The Stage 5 total of 16,615 + 11,535 = 28,150 belongs to that run.
- The saved local report `logs/common/RAN4/release-aware-migration/vdb_report.json` shows 17,481 latest, 11,111 releaseAware, and 28,592 total points, with 11,111 planned chunks and unique points. The report records five passing gates for latest count retention, total reconciliation, zero embedding failures, planned/processed/failed chunk count reconciliation, and the releaseAware and planned unique counts matching. This reading of saved artifacts does not rerun or remeasure the database.
- The answer pipeline filters out `releaseAware=true` points for default searches. A release query selects points that include that release in `specReleases` (`scripts/capability/answer/answer_pipeline/catalog_helpers.py`).

Notes:

- The 1,566 parser warnings comprise 1,182 body-style paragraphs recognized as numbered section headings, 257 duplicate table IDs differentiated by suffixes, 101 duplicate section IDs, 14 duplicate figure IDs, nine section number recoveries, and three annex titles recovered from the next paragraph. The former count of 382 predates recognition of body headings that follow the expected numbering sequence.
- When a section ID occurs twice, the current parser appends the later body to the existing section. The earlier parser record described dropping the later body.
- An earlier reparse of `release_groups.json` reported 11,534 planned chunks (11,531 distinct chunk IDs), which differed from the then-loaded set. The three repeated IDs came from Rel-17 annex clauses of 38.133 (`A.7.3.2.2.2.2.2`, `A.7.6.1.2.2`, and `A.7.6.3.3.3`). Those figures are separate from the plan counts in the saved loading report above.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse TS documents, join multipart files while skipping repeating covers, and verify release integrity in parser JSON | [TS parsing](step1_ts_parsing.md) |
| Step 2 | Read parser JSON directly, create per-release Spec nodes linked to Phase 1, and load Section, TSTable, and TSFigure nodes with hierarchy and cross-references | [Neo4j loading](step2_neo4j_loading.md) |
| Step 3 | Verify all 49 CQs directly with Cypher | [CQ validation](step3_validation.md) |
| Step 8 | Load the Entity Layer described below | — |

The Step guides retain the single-version counts: 60 Word files, 22,374 Sections, 13,190 TSTables, 854 TSFigures, 544 void sections, 10,436 `refsSection`, 1,737 `refsSpec`, and 118 warnings. The current graph is release-aware.

## CQ results

| Item | Value |
|------|-----|
| CQ count | 49: structure navigation (16), cross-TS references (eight), CR links (eight), Resolution links (four), integration (five), and Step 8 (eight) |
| Result | 49/49 PASS (`logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json`) |

The validator (`validation/01_validate_cq_cypher.py`) checks each CQ's minimum row count (default one) and `guard_defects`. Guards verify identifiers, schema, specification identity, and declared `nonzero_columns` and `nonnull_columns`. The three saved Step 8 CQs below declared no value check, so zero-valued aggregates could meet the row requirement.

- P3-S8-CQ03 (Feature links to RRCParameter, CapabilityItem, and Procedure) returns 22 rows, one per Feature, with zero links. Even the top row after sorting by descending links has zero, and the RAN4 graph has no nodes of those three classes.
- P3-S8-CQ06 returns one row for each of six RRC IEs: `CodebookConfig-r16`, `LTM-Config-r18`, `BeamFailureRecoveryConfig`, `TCI-State`, `TCI-UL-State-r17`, and `RadioLinkMonitoringConfig`. All have `found=false` because the graph has no RRCParameter nodes.
- P3-S8-CQ07, on 28 LTM capabilities, returns one row with `ltm_cap_count` equal to zero.

The dataset marks each case as `absent_by_design` because RAN4 TS documents cover performance and test requirements rather than IEs, capabilities, or protocol procedures (Spec §2). Zero is expected, but these three queries declare no automatic check of that value. The five RAN Phase 3 datasets use identical Step 8 Cypher definitions.

## RAN4-specific input characteristics

| Item | Details |
|------|------|
| TS count | 28 (38.1xx), with 106 (spec, release) pairs |
| Multipart files | 38.133 has 21 Word files each for Rel-18 and Rel-19 and 16 for Rel-17. 38.101-1 has seven each for Rel-18 and Rel-19, and 38.101-3 and 38.101-4 have three. The parser joins files in order and skips covers after the first file. |
| Largest TS | 38.133 contributes 33,606 Sections across five releases (43% of the total) and 11,108 Sections and 7,130 TSTables for Rel-19 alone. |
| Tables | 45,389 TSTables across 77,895 Sections |
| Heading depth | Levels 1–8. Of 2,641 level-7 and level-8 sections, 2,097 are in Annex A of 38.133. |
| Nonstandard headings | 38.101-5, 38.133, and 38.195 use styles such as `Header 5/6/7` that require special handling. The parser also recognizes a body-style heading with a number matching the expected sequence (1,182 warnings above). |
| Cross-specification references | References containing only a TS number become `referencesSpec` (a TS number in parser JSON). R6 found a target TS in the same release for all 8,864. Neo4j links `REFERENCES_SPEC` to a release-independent Spec node. |

## Interpreting verification results

| Item | Details |
|------|------|
| Section links during entity reload | See the resolution and edge replacement rules and recorded outcomes below. |
| PerformanceRequirement names | An earlier extractor returned 20,449 item-level PerformanceRequirement names, including 19,697 dual-connectivity band combinations (19,276 EN-DC names like `DC_1A_n1A` in 38.101-3 and 421 NR-DC names like `DC_n1A-n3A` in 38.101-1). The `D_?[A-Z]...` part of `PERF_REQ_VAR_RE` in `entity_loader_common.py`, intended for symbols like `TSMTC_intra` and `T_GNSS` in 38.133, also matched band combinations. Of 671 names extracted from 38.133, 14 were names of RRC IEs such as `DL-PRS-RxHoppingTotalBandwidth-r18`. The extractor now requires the surrounding text to give the symbol a value or bound, for instance through an equality, a within clause, or a definition reference. The later run against `ran4_ts_sections` found 189 names (184 in 38.133, four in 38.101-4, and one in 38.101-3), with no band combinations or RRC IE names. The graph was reloaded with those 189. |
| Step 8 CQ PASS | The recorded run counted P3-S8-CQ03, CQ06, and CQ07 as PASS with zero-valued aggregates as explained above. |

### Section resolution and edge replacement on entity reload

These counts describe an earlier reload and verification. No database was rerun for this documentation update.

`scripts/common/ontology/entity_loader_common.py` uses `SectionResolver` to map the release-independent Qdrant payload `sectionId` to a Neo4j release-keyed Section ID, then writes `definedInSection`. It picks the highest release containing that section number, as does `neo4j/migrate_to_release_aware.py` without an explicit release. The report records attempted, linked, and unresolved counts under `links.definedInSection.requested`, `linked`, and `unresolved`. The resolution is based on the section number rather than the chunk's release.

All 207 ConformanceTest keys and 189 PerformanceRequirement keys resolved and linked. The load report records the counts under `linked` with zero unresolved. The loader prunes same-label item nodes missing from the new extraction. The recorded rerun removed 20,279 obsolete PerformanceRequirement and 1,126 obsolete ConformanceTest nodes in `pruned`.

When a name occurs in multiple sections, CapabilityItem and PerformanceRequirement extractors choose a representative section by `document_order`, not Qdrant result order. The loader replaces existing `definedInSection` edges for the label and performs deletion, insertion, and stale-node cleanup in one transaction. It reports removed edges in `links.definedInSection.edges_replaced`. The rerun left no stale edges to old sections.

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN4/phase-3/
├── README.md                                    # This document
├── step1_ts_parsing.md                          # Step 1 details
├── step2_neo4j_loading.md                       # Step 2 details
└── step3_validation.md                          # Step 3 details

scripts/tsg/RAN/formal/RAN4/phase-3/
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

ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_{spec}_Rel-{NN}.json                      # (spec, release) 106 pairs
└── parse_summary_release.json

logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json    # CQ dataset (49 questions)
logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json  # CQ Cypher results
logs/common/RAN4/release-aware-migration/vdb_report.json # Qdrant release-aware load report
```

There is no RAN4 folder under `ontology/output/tsg/RAN/formal/instances/phase-3/` because the direct-loader path does not emit instance JSON-LD.

`logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.dq_candidates.json` contains data-quality CQ candidates produced by `scripts/common/cq/data-quality/generate_candidates.py`. The one candidate checks whether the Section count is within 5% of 76,704 (72,868–80,539); the recorded total of 77,895 is within range. The candidate was not merged into the dataset, and the referenced `logs/cross-phase/...` path was absent.

## Run

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-3

# Step-1: Parse and validate release integrity
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/validate_release_integrity.py

# Step-2: Load Neo4j (RAN4 must be running on 7690; --dry-run counts changes without writing)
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
| 38.133 | 4 (208), 5 (198), 6 (154), 9 (168) |
| 38.101-1 | 4 (3), 6 (290) |
| 38.101-2 | 4 (3) |
| 38.104 | 4 (11), 9 (63) |
| 38.141-1 | 5 (1) |

## Entity Layer (Step 8, standard stage)

Since `ontology/schema/tdoc-ontology.ttl` 3.0.0, the five entity classes (`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`) have been independent classes. Step 8 loads entities within the four-layer Tdoc, Section, Entity, and Feature model.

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

### RAN4 scope

- RAN4 produces two entity classes. `PerformanceRequirement` comes from 38.133, 38.101-1 through 38.101-5, and 38.104 in `ran4_ts_sections`. `ConformanceTest` comes from the base station testing specifications 38.141-1, 38.141-2, and 38.181. See the RAN4 settings in `entity_loader_common.py`.
- The recorded item-level nodes include 189 PerformanceRequirement (184 for 38.133, four for 38.101-4, and one for 38.101-3) and 207 ConformanceTest (75 for 38.141-2, 69 for 38.141-1, and 63 for 38.181), all with `definedInSection`. A ConformanceTest is counted for each section with a direct Test purpose subsection. Child sections such as Test purpose and Test description are not counted separately.
- The graph also retains labels on 50,467 Section + PerformanceRequirement and 10,146 Section + ConformanceTest nodes. These section-level classifications precede TTL 3.0.0 and carry `granularity = 'section'`, distinguishing them from `granularity = 'item'` nodes.
- Scripts for RRCParameter, CapabilityItem, and Procedure are retained for a common layout across RAN groups. They load zero nodes and report `skipped_reason`.
- The shared catalogue `ontology/config/feature_catalog.yaml` has 22 Feature nodes. The recorded RAN4 graph has Feature-to-Feature `disjointWith` and `REPLACED_BY` edges and one `HAS_COMPONENT_SECTION` to 38.133 Rel-19 §6.

### Phase 11 integration

- For a new TS release, the Phase 11 TS pipeline (`scripts/tsg/RAN/formal/RAN4/phase-11/pipelines/ts_pipeline.py`, then `tasks/ts_entity.py`) runs the entity loader after TS-1 (KG) and TS-2 (vector database). It follows the section resolution rules above.
- Run all Phase 3 Step 8 operations through `scripts/tsg/RAN/formal/RAN4/phase-3/entity-loader/99_run_all.py`.
- The loader reads Phase 7's `ran4_ts_sections` collection and exits with code 1 if it is absent. In a fresh build, load Phase 7 before Step 8 and the Phase 3 CQs. See `p3.entities` and `p3.cq` in `scripts/common/bootstrap/stages.yaml`.

### Competency questions

`logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json` adds eight Step 8 CQs (P3-S8-CQ01 through CQ08) on entity counts, `definedInSection` links, Feature relationships, `disjointWith`, granularity, key IE reference values, 28 LTM capabilities, and 22 Features. See CQ results above for how CQ03, CQ06, and CQ07 passed.

### Checks

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN4` checks E-01 through E-07.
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
