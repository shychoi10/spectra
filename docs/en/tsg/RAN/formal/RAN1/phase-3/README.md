# RAN1 Phase 3 — TS Structure Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-3/README.md)

## Overview

This phase adds the section hierarchy, table and figure metadata, and section cross-references extracted from eight RAN1 technical specifications (TS) to the knowledge graph. Sections connect to the corresponding Phase 1 Spec nodes so you can follow a change request (CR) to its specification and clauses and browse sections related to a Resolution.

## Goals

- **Data.** Eight RAN1 TS documents: 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, and 38.291.
- **Core capabilities.** Navigate the section hierarchy, analyze cross-references, follow CR–TS and Resolution–TS links, and search by keyword.
- **Competency questions (CQs).** 53 questions (45 plus 8 for the Step 8 Entity Layer, in `logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json`).

## Inputs

| Input | Location | Count or contents |
|------|------|-----|
| TS source documents (Word), by release | `data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec}/Rel-{NN}/` | Eight of 15 specification folders have extracted body documents, yielding 36 (spec, release) pairs |
| Phase 1 KG | Neo4j | Links among Spec, Tdoc, Meeting, and Company nodes |
| Phase 2 KG | Neo4j | Resolution links |

The other seven specification folders under `source/` (36.201, 36.211, 36.212, 36.213, 36.214, 36.216, and 37.213) contain archives only. The parser skips the associated 35 (spec, release) pairs because their body documents have not been extracted. See `skipped_spec_releases` in `parse_summary_release.json`. The parser discovers the scope from `source/{spec}/Rel-{NN}/`, then looks for candidate body documents there and under the matching `derived/{spec}/Rel-{NN}/` (`ts_release_slots.body_parts`). A DOCX of the same name in both locations is read from `source`. Files immediately under a specification folder are outside the per-release input. Phase 11 TS-0 downloads new editions to `ontology/input/tsg/RAN/formal/TS/RAN1/`, a location read by neither the Phase 3 nor Phase 7 parser. The eight folders there at the time of the recorded run held the same editions as the latest releases in the downloaded source.

## Migration to release-aware data

This section and the counts below describe prior migration and verification runs. Follow the individual Step guides for current procedures and record the inputs and results of each new run in its own logs.

**Background.** The earlier corpus kept only the latest version of each TS, so even a Rel-15 question could pick up later material. The release-aware structure keeps the last version of each TS from each release, Rel-15 through Rel-19. The following steps were completed during the migration.

| Area | Result |
|------|------|
| **Stage 4 (parse, generate, and validate without replacing existing data)** | Updated `parse_ts_docx.py`, `generate_ts_jsonld.py`, and `validate_ts_jsonld.py` to process each release separately and verified the result (Release Integrity R1–R5 passed; see P3-R10 in Spec Appendix A.1.3). R6 is not applicable because the RAN1 parser does not produce `referencesSpec` edges. |
| **Recorded parser output** | **36 (spec, release) pairs** (7 each for Rel-15 through Rel-18 and 8 for Rel-19, because 38.291 has Rel-19 only), 3,949 Sections, 2,376 TSTables, 50 TSFigures, 37 void sections, 5,613 section cross-references, and 346 level-1 sections (counted from `ontology/output/tsg/RAN/formal/parsed_ts/RAN1/parse_summary_release.json` and the release-aware JSON-LD). |
| **New ID format** | `sectionId = {specNumber}-{release}-{sectionNumber}` (for example, `38.214-Rel-15-5.1.3.2`). The same scheme applies to `tableId` and `figureId`. The generator emits one Spec per (specNumber, release) pair with the `specInRelease`, `specRelease`, and `specVersion` properties. |
| **Stage 5 (replace the existing Neo4j data and reload)** | The record shows 3,949 Sections with release keys, no old-format Sections, 83 release-independent Spec nodes, 36 per-release Spec nodes, and 36 IN_RELEASE_OF edges. **All five gates passed** (`step2_neo4j_loading.md`). A copy of the pre-migration database was retained outside the repository as `ran1-neo4j-PRE-release-aware-2026-06-10.tar.gz`. |
| **Stage 5 (Qdrant, earlier migration run)** | The run embedded only the necessary chunks (item 0 in the re-embedding checklist, `docs/common/process/spectra_operations_rulebook.md` §3.6). It retained the **994** latest-edition points in `ran1_ts_sections`, updating only the `isLatest=true` and `specReleases` payloads, and embedded **1,057** historical chunks whose text differed from the latest edition (`releaseAware=true`). The Qdrant count at the time matched the 2,051-point total. |

Qdrant scripts and report:

- The per-section release grouping script, `scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py`, uses input hashes to select changed sections only.
- The loader, `scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py`, takes a snapshot before loading.
- The load report `logs/common/RAN1/release-aware-migration/vdb_report.json` is generated at runtime and stays local. It records 1,171 latest points, 1,377 releaseAware points, and 2,548 total points, with 1,377 planned chunks and 1,377 unique points. All five gates are True: latest count retained, total count reconciled, zero embedding failures, operations reconciled, and releaseAware count equal to planned unique points. These figures are separate from the earlier migration observation of 994 + 1,057 = 2,051. The comparison is a reading of saved records and does not represent a database rerun or a new measurement of the current state.
- Default searches still use the latest edition by excluding `releaseAware` points. Searches for a specified release filter on `specReleases`.

Additional notes:

- The recorded Neo4j counts for 3,949 Sections, 2,376 TSTables, 50 TSFigures, and 37 void sections match the parser output above. With the nodes subsequently added by Phases 4 and 5, the record shows 84 release-independent Spec nodes, 45 per-release nodes (36 TS plus 9 Phase 5 TR), and 45 IN_RELEASE_OF edges.
- The counts in `parse_summary_release.json` and the release-aware JSON-LD match.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse the TS documents, generate JSON-LD, and validate it | [TS parsing](step1_ts_parsing.md) |
| Step 2 | Create indexes, load Section, TSTable, and TSFigure nodes, add hierarchy and cross-references, and attach level-1 sections to Phase 1 Spec nodes through `hasSection` | [Neo4j loading](step2_neo4j_loading.md) |
| Step 3 | Validate all 53 CQs directly with Cypher | [CQ validation](step3_validation.md) |
| Step 8 | Load the Entity Layer described below | — |

The LLM natural-language answer report mentioned in `step3_validation.md` is not verification evidence because its script and results are absent from the repository. Prior single-edition counts (1,003 Sections, 680 TSTables, 13 TSFigures, 938 cross-references, and others) remain in Spec Appendix A.1.1 and the Step records. The current graph structure is release-aware.

## Recorded CQ results

| Category | CQs | Result |
|----------|--------|------|
| TS structure navigation | 8 | 8/8 PASS |
| TS reference analysis | 7 | 7/7 PASS |
| CR–TS change tracking | 8 | 8/8 PASS |
| Resolution–TS decision analysis | 7 | 7/7 PASS |
| Technical keyword search | 7 | 7/7 PASS |
| Integrated analysis | 8 | 8/8 PASS |
| Step 8 (CQ_Step8_*) | 8 | 8/8 PASS |
| **Total** | **53** | **53/53 PASS** (`logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json`) |

The release-aware transition changed only the queries, not the questions. CQs that address sections (CQ002, CQ003, CQ009, CQ010, and CQ015) select the latest release containing that section number.

## RAN1-specific input characteristics

| Item | Details |
|------|------|
| TS count | 8 (38.2xx) |
| Heading styles | Recognizes `Heading 1` through `Heading 6`, `H6`, and annex styles `Heading 8` and `Heading 9` as section headings |
| Heading promotion | Promotes paragraphs that follow the section numbering sequence and emits a warning even when the heading style is absent. `TH`, `TF`, and table-of-contents styles are excluded. |
| Hierarchy | Chooses the nearest ancestor by section number. Source heading depths can vary among sections with the same numbering depth, so the parser falls back to style depth only for unnumbered headings or sections with no numerical ancestor. See `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py`. Once the parent is identified, it recalculates `level` from the tree depth. The recorded output contains 3,603 sections with parents and 346 level-1 sections. |
| Cross-references | Builds both `referencesSection` and its reverse `referencedBySection` from references in the text. For another document's clause (`clause N of [n]`), the References section resolves `[n]` to a TS. Links stay within the release. Of 5,613 recorded links, 3,781 target the same TS and 1,832 point to other parsed TS documents. |
| Void sections | Marks sections with title Void or body text consisting only of “Void” as `isVoid: true` for CQ filtering. |

## Interpreting verification results

| Item | Details |
|------|------|
| Section links during entity reload | A sectionId without a release resolves to the highest release containing the section number. See the details below. |
| Step 8 CQ PASS | The validator (`validation/01_validate_cq_cypher.py`) counts a query as PASS if its guard permits it and the query returns at least one row. P3-S8-CQ07 asks for 28 LTM capabilities. The recorded RAN1 value was zero and was counted as PASS at the time. The current dataset still omits a minimum of 28 for this CQ, so check the value against the question's criteria. A count query returns a row even when its result is zero. |

### Section resolution and edge replacement on entity reload

These numbers describe a prior reload and verification. This documentation update did not rerun the database.

Common loader code (`scripts/common/ontology/entity_loader_common.py`) uses `SectionResolver` to map a Qdrant payload's release-independent `sectionId` (for example, `38.211-5.3.2`) to a release-keyed Neo4j Section ID before writing `definedInSection`. It picks the highest release containing that section number. This is also the default in `neo4j/migrate_to_release_aware.py` when a release has not been specified. The load report records attempted rows (`requested`), linked rows (`linked`), and unresolved rows (`unresolved`) in `links.definedInSection`. The chosen release is based on the section number rather than the chunk's release.

The loader prunes previously loaded nodes of the same class that are absent from the new extraction and reports them under `pruned`. The RAN1 Neo4j reload linked all 81 Procedure nodes with `unresolved` equal to zero.

When the same name occurs in multiple sections, the CapabilityItem and PerformanceRequirement extractors choose a representative section by `document_order`, not by Qdrant result order. The loader replaces all existing `definedInSection` edges for the item's label and performs edge deletion, insertion, and stale-node cleanup in one transaction. It records deleted edge count under `links.definedInSection.edges_replaced`. The recorded reload left no stale edges to the old sections.

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN1/phase-3/
├── README.md                                    # This document
├── step1_ts_parsing.md                          # Step 1 details
├── step2_neo4j_loading.md                       # Step 2 details
└── step3_validation.md                          # Step 3 details

scripts/tsg/RAN/formal/RAN1/phase-3/
├── ts-parser/
│   ├── parse_ts_docx.py                         # Parse TS source documents
│   ├── generate_ts_jsonld.py                    # Generate JSON-LD
│   └── validate_ts_jsonld.py                    # Validate JSON-LD
├── neo4j/
│   ├── 01_load_ts_structure.py                  # Load Neo4j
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

ontology/output/tsg/RAN/formal/
├── parsed_ts/RAN1/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 36 pairs
│   └── parse_summary_release.json
└── instances/phase-3/RAN1/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json    # CQ dataset (53 questions)
logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json  # CQ Cypher results
```

## Feature catalogue and reviewed composition links

Answer retrieval and feature planning read feature names, search terms, and specification clauses from the shared `ontology/config/feature_catalog.yaml`. The retrieval module `scripts/capability/answer/answer_pipeline/retrieve.py` derives IE prefixes, specification sections, and capability search patterns from it using `feature_to_retrieval_seeds`.

Step 8's `06_load_features.py` delegates to shared code in `scripts/common/ontology/load_feature_grounding.py`. The loader compares source locations, hashes, excerpts, and decision methods in each PC's `ontology/config/feature_grounding_assertions.json` with the actual target nodes before writing Feature composition links. If reviewed input is absent or the template is empty and marked `awaiting_local_review`, `--dry-run` reports that review is pending and the actual run returns `mode: not_applied`. Check that basic section and body-text build and Feature relationship review each completed.

Follow the [Feature catalogue guide](../../../../../reference/ontology/config/FEATURE_CATALOG_README.md) and [ontology guide](../../../../../common/process/internal_ontology_guide.md#prepare-review-inputs-from-your-own-sources) to prepare your own catalogue and review inputs.

## Entity Layer (Step 8, standard stage)

Since `ontology/schema/tdoc-ontology.ttl` 3.0.0, the five entity classes (`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`) have been independent classes. In the four-layer model (Tdoc, Section, Entity, Feature), Step 8 is the standard Phase 3 stage that loads entities.

### Standard execution order for the full phase

```
Step 1: TS docx → parse → JSON-LD
Step 2: JSON-LD → Neo4j Section/Table/Figure
Phase-7: Load TS sections into Qdrant
Step 8: Load the Entity Layer
   ├─ 01_load_rrc_parameters.py
   ├─ 02_load_capability_items.py
   ├─ 03_load_procedures.py
   ├─ 04_load_performance_requirements.py
   ├─ 05_load_conformance_tests.py
   ├─ 06_load_features.py
   └─ 99_run_all.py            (orchestrator)
Step 3: Validate all 53 CQs
```

### RAN1 scope

- Consult the table in Spec Step 8 §2 for the entity classes included. The five RAN groups share a schema, with instances based on the available data.
- Scripts for entity classes outside the RAN1 scope remain in the same directory to keep the RAN layouts aligned. A run loads zero such nodes and reports `skipped_reason`.

### Phase 11 integration

- The Phase 11 TS pipeline (`scripts/tsg/RAN/formal/RAN1/phase-11/pipelines/ts_pipeline.py`, then `tasks/ts_entity.py`) launches the entity loader automatically when a new TS release is loaded. Phase 10 meeting loads do not run the entity loader.
- Run all Phase 3 Step 8 operations through `scripts/tsg/RAN/formal/RAN1/phase-3/entity-loader/99_run_all.py`.
- The Step 8 loader reads the Qdrant collection created by Phase 7 (`ran1_ts_sections`) and exits with code 1 if the collection is absent. A fresh build therefore loads Phase 7 before Step 8 and the Phase 3 CQs. In `scripts/common/bootstrap/stages.yaml`, `p3.entities` and `p3.cq` follow the Phase 7 stages.

### Competency questions

The eight Step 8 CQs (P3-S8-CQ01 through CQ08) in `logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json` cover entity count, `definedInSection` links, Feature relationships, `disjointWith`, granularity distribution, key IE baselines, the 28 LTM capabilities, and the 22 Features. The recorded RAN1 run loaded 81 Procedures and connected all 81 to sections using `definedInSection`. There were 22 Features.

### Checks

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN1` checks E-01 through E-07.
- `run_all_integrity_checks.py` runs this audit as part of the wider suite.

## Related documents

- [Step 1 — TS parsing](step1_ts_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j_loading.md)
- [Step 3 — CQ validation](step3_validation.md)
- [Phase 3 specification and deployment ontology guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

### Other phases

- [Phase 0 — Data Collection and Preparation](../phase-0/README.md)
- [Phase 1 — Knowledge Graph Construction](../phase-1/README.md)
- [Phase 2 — Resolution Ontology](../phase-2/README.md)
- [Phase 4 — CR Ontology Extension](../phase-4/README.md)
- [Phase 5 — TR Ontology Construction](../phase-5/README.md)
- [Phase 6 — Vector Database Construction](../phase-6/README.md)
- [Phase 7 — TS Section Vector Database Construction](../phase-7/README.md)
- [Phase 8 — CR Vector Database Construction](../phase-8/README.md)
- [Phase 9 — TR Section Vector Database Construction](../phase-9/README.md)
- [Phase 10 — New Meeting Update Pipeline](../phase-10/README.md)
- [Phase 11 — TS, TR, and CR Update Pipeline](../phase-11/README.md)
