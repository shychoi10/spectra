# RAN3 Phase 3 — TS Structure Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-3/README.md)

The inputs, parser and database counts, CQ results, and references to reruns describe earlier migration and validation records. For a new run, follow the execution order and Step guides and record the input scope along with the results.

## Overview

This phase extracts the section hierarchy, table and figure metadata, section cross-references, and cross-specification references from RAN3 technical specifications (38.4xx), then adds them to the knowledge graph. Section links to Phase 1 Spec nodes trace change requests (CRs) to the affected specifications and clauses.

## Goals

- **Data.** 24 RAN3 TS documents: 38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, and 38.470–38.475 (Spec §2.1).
- **Core capabilities.** Navigate the section hierarchy, analyze references, and connect CRs and TS documents.
- **Competency questions (CQs).** 49 questions (41 plus eight for the Step 8 Entity Layer), in `logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json`.

## Inputs

| Input | Location | Count |
|------|------|-----|
| TS source documents (Word), by release | `data/corpus/tsg/RAN/formal/TS/RAN3/source/{spec}/Rel-{NN}/` | 23 of the 24 specifications have release folders, spanning Rel-15 through Rel-19. |

The same `source/` includes reference specification folders (25.4xx, 36.4xx, 37.4xx, 29.1xx, and 29.4xx) with no body documents, so the parser skips 398 (spec, release) pairs. See `skipped_spec_releases` in `parse_summary_release.json`. The parser derives the scope from `source/{spec}/Rel-{NN}/`, then selects DOCX documents from both that directory and its counterpart under `derived/{spec}/Rel-{NN}/`. When filenames match, `source` takes precedence. Documents immediately under a specification folder are outside the per-release input. Phase 11 TS-0 downloads new editions to `ontology/input/tsg/RAN/formal/TS/RAN3/`, a location not read by Phase 3 or Phase 7. In the recorded state, eight of its 24 folders (38.401, 38.413, 38.420, 38.423, 38.425, 38.455, 38.470, and 38.473) contained editions older than the latest downloaded release. There was no `Rel-*` directory for 38.475 to compare.

## Migration to release-aware data

**Background.** The earlier corpus stored only the latest TS version, so a Rel-15 query could include newer material. The release-aware corpus stores the last version of each TS per release, Rel-15 through Rel-19. The migration completed the following stages.

| Area | Result |
|------|------|
| **Stage 4 (parse, generate, and validate without replacing existing data)** | Updated `parse_ts_docx.py`, `generate_ts_jsonld.py`, and `validate_ts_jsonld.py` to handle each release separately. Release Integrity R1–R6 passed. For working groups that migrated, R6 verifies that a `referencesSpec` link in JSON-LD targets a Spec node of the same release. |
| **Recorded parser output** | **115 (spec, release) pairs** (23 specifications across five releases), 16,281 Sections, 64 TSTables, 1,924 TSFigures, 660 void sections, 934 clause cross-references (`refsSection`), and 1,059 cross-specification references (`refsSpec`). `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary_release.json` and release-aware JSON-LD record the same counts. |
| **38.475 exclusion** | 38.475 has one draft only (`38.475-030`, v0.3.0) and no release folder, making the release-aware scope 23 specifications instead of 24. |
| **New ID format** | `sectionId = {specNumber}-{release}-{sectionNumber}` (for example, `38.413-Rel-15-8.2.1`). A `tableId` looks like `38.413-Rel-15-T8.1-1` and a `figureId` like `38.401-Rel-15-F5.2-1`. One Spec node per (specNumber, release) pair carries `specInRelease` and `specRelease`. |
| **Stage 5 (replace the Neo4j data and reload)** | The migration record shows 16,268 release-keyed Sections, no old-format Sections, 169 release-independent Spec nodes, 115 per-release Spec nodes, and 115 IN_RELEASE_OF edges. **All six gates passed** in that record. The premigration graph was backed up outside the repository as `ran3-neo4j-PRE-release-aware-2026-06-10.tar.gz`. |
| **Stage 5 (Qdrant, earlier migration run)** | The run embedded only the necessary chunks (item 0, selective re-embedding, in `docs/common/process/spectra_operations_rulebook.md` §3.6). It retained **3,662** latest points in `ran3_ts_sections`, adding `isLatest=true` and the matching-release list `specReleases` in their payloads without re-embedding them. The list changed for 3,061 section groups. It newly embedded **4,011** chunks with body text differing from the latest release (`isLatest=false`, `releaseAware=true`). The Qdrant count matched the recorded total of 7,673. |

Before deleting existing Sections, `neo4j/migrate_to_release_aware.py` captures relationships from CRs, TRs, and entities to sections and restores them to the new nodes. The recorded counts were 8,552 `MODIFIES_SECTION`, 8,552 `MODIFIED_BY_CR`, and 3,010 `definedInSection` edges. The seven checks require unchanged edge counts for release-independent Spec nodes, no old-format Sections, new release-keyed Sections, IN_RELEASE_OF edges, cross-specification references targeting only release-independent Spec nodes, no broken edges, and matching counts for resolved and restored edges. The loader saves captured edges in `capture.pending.json` just before deletion and removes the file when all checks pass. If interrupted after deletion, the next run uses the file to restore the edges.

Qdrant scripts and report:

- `scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py` compares body hashes by specification and section number across releases, selecting only groups whose text differs from the latest edition for embedding.
- `scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py` takes a collection snapshot before loading unless `--skip-snapshot` is given. Rollback removes `releaseAware=true` points and restores the snapshot.
- The saved, locally generated report `logs/common/RAN3/release-aware-migration/vdb_report.json` shows 3,686 latest points, 3,484 releaseAware points, and 7,170 total points, with 3,484 planned chunks and 3,484 unique points. All five gates are True: latest count retained, total reconciled, zero embedding failures, operation counts reconciled, and the releaseAware and planned unique counts matching. The earlier 3,662 + 4,011 = 7,673 Stage 5 observation is a separate run. This comparison reads saved outputs rather than rerunning the database or measuring its current state.
- The answer pipeline keeps the latest edition by filtering out `releaseAware=true` points. A release-specific query looks for that release in `specReleases` (`scripts/capability/answer/answer_pipeline/catalog_helpers.py`).

Notes:

- The migration recorded 16,268 Sections in Neo4j, while a later parse and reload recorded 16,281. See the [loading guide](step2_neo4j_loading.md) for later node and edge counts and `parse_summary_release.json` for the parser totals. Each count belongs to its own run.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse TS documents, generate JSON-LD, and validate it | [TS parsing](step1_ts_parsing.md) |
| Step 2 | Create per-release Spec nodes, link them to the Phase 1 Spec nodes, and load Section, TSTable, and TSFigure nodes with hierarchy and cross-references | [Neo4j loading](step2_neo4j_loading.md) |
| Step 3 | Verify all 49 CQs directly with Cypher | [CQ validation](step3_validation.md) |
| Step 8 | Load the Entity Layer described below | — |

Spec Appendix A.1.1 and the Step guides retain the previous single-version counts: 4,044 Sections, 12 TSTables, 498 TSFigures, 155 void sections, 119 `refsSection`, and 202 `refsSpec`. The current structure is release-aware.

## CQ results

| Item | Value |
|------|-----|
| CQ count | 49 (41 plus eight for Step 8) |
| Result | 49/49 PASS (`logs/tsg/RAN/formal/RAN3/phase-3/cq_cypher_results.json`) |

The validator (`validation/01_validate_cq_cypher.py`) checks the minimum row count per CQ (default one) and `guard_defects`. Guards check identifiers, schema, specification identity, and any declared `nonzero_columns` and `nonnull_columns`. The three shared Step 8 CQs below declare no value check, so an aggregate value of zero met the row requirement in the saved result.

- P3-S8-CQ03 (Feature-to-entity links) returns a row for each of 22 features. The three saved sample rows each have an edge count of zero.
- P3-S8-CQ06 (the four IEs `CodebookConfig-r16`, `LTM-Config-r18`, `BeamFailureRecoveryConfig`, and `TCI-State`) concerns RRC IEs outside the RAN3 graph. All three sample rows report `found=false`.
- P3-S8-CQ07 asks for 28 LTM capabilities, but `ltm_cap_count` is zero. The dataset notes that RAN3 does not load CapabilityItem (`absent_by_design`).

These questions use the shared Step 8 definitions without working-group-specific adjustments.

## RAN3-specific input characteristics

| Item | Details |
|------|------|
| TS count | 24 in the 38.4xx series. The release-aware dataset excludes 38.475 and contains 23. |
| Heading depth | 1–5 |
| Tables | 64 TSTables across the 115 (spec, release) pairs in the recorded parser output |
| Small specifications | Thirteen of 23 Rel-19 specifications have 3–12 Sections. TS 38.463 is the E1 Application Protocol (E1AP) specification. Four Sections remain in Rel-19 after the main text moved beginning with Rel-17. |
| ASN.1 | The 4,640 chunks in `ran3_ts_asn1_chunks` come from 38.473 (F1AP), 1,830; 38.423 (XnAP), 1,522; and 38.413 (NGAP), 1,288. |
| Cross-specification references | A reference naming a TS without a section number is stored as `referencesSpec`. The JSON-LD links it to the matching release's Spec node. The Neo4j load instead links to a release-independent Spec node through `REFERENCES_SPEC`. |

## Interpreting verification results

| Item | Details |
|------|------|
| 38.475 discrepancy between Neo4j and Qdrant | The recorded graph had no 38.475 Sections, while `ran3_ts_sections` retained 26 latest-edition points from the draft. |
| Section links during entity reload | See the resolution and edge replacement rules and recorded outcomes below. |
| Step 8 CQ PASS | As described in the CQ results above, P3-S8-CQ03, CQ06, and CQ07 were counted as PASS in the saved run even with zero-valued aggregates. |

### Section resolution and edge replacement on entity reload

These numbers describe a prior reload and verification. No database was rerun for this documentation update.

`scripts/common/ontology/entity_loader_common.py` uses `SectionResolver` to map a release-independent Qdrant `sectionId` such as `38.423-9.3.5` to a release-keyed Neo4j Section ID, then writes `definedInSection`. It chooses the latest release containing the section number, as does `neo4j/migrate_to_release_aware.py` when no release is provided. The load report gives attempted, linked, and unresolved rows under `links.definedInSection.requested`, `linked`, and `unresolved`. The chosen section is based on the number rather than the chunk's release. ASN.1 chunk IDs are not section numbers, so RRCParameter uses `tsSectionNumber` from the chunk's payload. The ASN.1 parser records the number from the TS heading and the loader builds `{spec}-{section number}` before resolution.

The loader removes earlier nodes of the same class that are absent from the new extraction and records `pruned`. The RAN3 Neo4j reload linked all 4,640 RRCParameter and 67 Procedure nodes (`unresolved` zero).

When the same name occurs in several sections, CapabilityItem and PerformanceRequirement extractors choose a representative section by `document_order`, not Qdrant result order. The load replaces prior `definedInSection` edges for that label and performs deletion, insertion, and stale-node cleanup in one transaction. It records counts under `links.definedInSection.edges_replaced`. The documented reload had no stale section edges.

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN3/phase-3/
├── README.md                                    # This document
├── step1_ts_parsing.md                          # Step 1 details
├── step2_neo4j_loading.md                       # Step 2 details
└── step3_validation.md                          # Step 3 details

scripts/tsg/RAN/formal/RAN3/phase-3/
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
├── parsed_ts/RAN3/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 115 pairs
│   └── parse_summary_release.json
└── instances/phase-3/RAN3/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json    # CQ dataset (49 questions)
logs/tsg/RAN/formal/RAN3/phase-3/cq_cypher_results.json  # CQ Cypher results
```

`logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.dq_candidates.json` contains data-quality CQ candidates generated by `scripts/common/cq/data-quality/generate_candidates.py`.

## Run

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-3

# Step-1: Parse, generate JSON-LD, and validate
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/generate_ts_jsonld.py
python3 ts-parser/validate_ts_jsonld.py

# Step-2: Load Neo4j (RAN3 Neo4j must be running on 7689; --dry-run counts changes without writing)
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

The 22-Feature catalogue (`ontology/config/feature_catalog.yaml`) is shared across the working groups. It mentions 38.133, 38.211, 38.213, 38.214, 38.300, 38.306, 38.321, and 38.331, but no 38.4xx RAN3 specification.

The earlier `ran3_ts_asn1_chunks` record classifies 2,995 chunks as `classType=RRCParameter` (1,166 F1AP, 931 NGAP, and 898 XnAP). The later record shows 4,640 chunks with no `classType` payload property (1,288 for 38.413, 1,522 for 38.423, 1,830 for 38.473, and none for 38.463). Starting with Rel-17, the corpus moved the E1AP body to TS 37.483 and retained a one-line reference in 38.463.

## Entity Layer (Step 8, standard stage)

Since `ontology/schema/tdoc-ontology.ttl` 3.0.0, the five entity classes (`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`) have been independent classes. In the four-layer Tdoc, Section, Entity, and Feature model, the Phase 3 Step 8 stage loads entities.

The `RRCParameter` class includes ASN.1 IEs from interface protocols such as NGAP (38.413), XnAP (38.423), F1AP (38.473), and E1AP (38.463), alongside RRC IEs. The TTL label (“ASN.1 IE (RRC + interface IE)”) and description clarify this broader scope without changing the class name.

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
Step 3: Validate all 49 CQs
```

### RAN3 scope

- RAN3 produces two entity classes. `RRCParameter` comes from `ran3_ts_asn1_chunks`. `Procedure` comes from 38.401, 38.413, 38.423, 38.463, and 38.473 sections in `ran3_ts_sections`. See the RAN3 configuration in `entity_loader_common.py`. The recorded graph had 4,640 RRCParameter and 67 Procedure `definedInSection` edges.
- Loader scripts for CapabilityItem, PerformanceRequirement, and ConformanceTest keep the directories consistent across the five RAN groups. They load zero instances and report `skipped_reason`.

### Phase 11 integration

- On a new TS release, the Phase 11 pipeline (`scripts/tsg/RAN/formal/RAN3/phase-11/pipelines/ts_pipeline.py`, then `tasks/ts_entity.py`) runs the entity loader after TS-1 (KG) and TS-2 (vector database).
- Run all Phase 3 Step 8 operations through `scripts/tsg/RAN/formal/RAN3/phase-3/entity-loader/99_run_all.py`.
- Step 8 reads the Phase 7 Qdrant collections (`ran3_ts_sections` and `ran3_ts_asn1_chunks`) and exits with code 1 when a required collection is absent. In a fresh build, run Phase 7 before Step 8 and the Phase 3 CQs. `p3.entities` and `p3.cq` follow Phase 7 in `scripts/common/bootstrap/stages.yaml`.

### Competency questions

`logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json` includes eight Step 8 questions (P3-S8-CQ01 through CQ08) on entity counts, `definedInSection` links, Feature relationships, `disjointWith`, granularity, key IE reference values, 28 LTM capabilities, and 22 Features. The recorded run linked all 4,640 RRCParameter and 67 Procedure nodes. See CQ results above for how CQ03, CQ06, and CQ07 passed.

### Checks

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN3` checks E-01 through E-07.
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
