# RAN2 Phase 3 — TS Structure Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-3/README.md)

The inputs, parser and database counts, CQ results, and references to reruns below describe earlier migration and validation records. For a new run, follow the execution order and Step guides below and record the input scope along with the results.

## Overview

This phase adds the section hierarchy, table and figure metadata, and section cross-references from 14 RAN2 technical specifications (TS) to the knowledge graph. Sections connect to Phase 1 Spec nodes so you can follow a change request (CR) to the affected specification and clauses.

## Goals

- **Data.** 14 RAN2 TS documents: 37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.323, 38.331, 38.340, 38.351, 38.355, and 38.391.
- **Core capabilities.** Navigate the section hierarchy, analyze cross-references, and connect CRs to their specifications.
- **Competency questions (CQs).** 49 questions (41 plus eight for the Step 8 Entity Layer), in `logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json`.

## Inputs

| Input | Location | Count |
|------|------|-----|
| TS body documents (Word), by release | `data/corpus/tsg/RAN/formal/TS/RAN2/{source,derived}/{spec}/Rel-{NN}/` | 14 of the 31 specification folders held body documents in the recorded migration, for 59 (spec, release) pairs. |

In that record, the other 17 specification folders (34.109, 36.3xx, 37.320, 37.340, and 37.355) lacked body documents, so the parser skipped their 85 (spec, release) pairs. See `skipped_spec_releases` in `parse_summary_release.json`. The current parser selects DOCX files from `source/{spec}/Rel-{NN}/` and the matching `derived` path. When the same filename exists in both, the source copy takes precedence (`ts_release_slots.body_parts`). Files immediately under a specification folder are outside the release-based input. Phase 11 TS-0 downloads new editions into `ontology/input/tsg/RAN/formal/TS/RAN2/`, a location read by neither Phase 3 nor Phase 7. In the recorded state, nine of its 14 folders (38.300, 38.304, 38.305, 38.306, 38.321, 38.322, 38.323, 38.331, and 38.355) held editions older than the latest downloaded releases.

## Migration to release-aware data

**Background.** The earlier corpus held only one latest version per TS, so a Rel-15 query could return newer material. The release-aware corpus stores the final version of each TS for each of Rel-15 through Rel-19. The migration completed the stages below.

| Area | Result |
|------|------|
| **Stage 4 (parse, generate, and validate without replacing existing data)** | Updated `parse_ts_docx.py`, `generate_ts_jsonld.py`, and `validate_ts_jsonld.py` to process each release separately and verified Release Integrity R1–R6. R6 checks that each `referencesSpec` link targets a Spec node in the same release. |
| **Recorded parser output** | **59 (spec, release) pairs** (Rel-15: 9, Rel-16: 11, Rel-17: 12, Rel-18: 13, Rel-19: 14), 14,420 Sections, 900 TSTables, 1,969 TSFigures, 170 void sections, 4,471 clause cross-references (`refsSection`), and 2,539 cross-specification references (`refsSpec`), from `ontology/output/tsg/RAN/formal/parsed_ts/RAN2/parse_summary_release.json`. |
| **New ID format** | `sectionId = {specNumber}-{release}-{sectionNumber}` (for example, `38.331-Rel-15-5.1.3.2`). `tableId` and `figureId` follow the same scheme. The generator emits one Spec node per (specNumber, release) pair and assigns `specInRelease` and `specRelease`. |
| **Stage 5 (replace the Neo4j data and reload)** | The record shows 14,420 Sections with release keys, no old-format Sections, 131 release-independent Spec nodes, 59 per-release Spec nodes, and 59 IN_RELEASE_OF edges. **All six gates passed.** The premigration database was backed up outside the repository as `ran2-neo4j-PRE-release-aware-2026-06-10.tar.gz`. |
| **Stage 5 (Qdrant, earlier migration run)** | The run embedded only the necessary chunks (item 0 in the re-embedding checklist, `docs/common/process/spectra_operations_rulebook.md` §3.6). It retained the **2,504** latest points in `ran2_ts_sections`, updating only the `isLatest=true` and `specReleases` payloads, and embedded **2,604** historical chunks whose text differed (`releaseAware=true`). The resulting 5,108 points matched the observed Qdrant count. |

Qdrant scripts and report:

- `scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py` groups releases by section and uses input hashes to select changed sections only.
- `scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py` takes a snapshot before loading.
- The saved, locally generated load report, `logs/common/RAN2/release-aware-migration/vdb_report.json`, records 2,573 latest points, 2,244 releaseAware points, and 4,817 total points, with 2,244 planned chunks and 2,244 unique points. All five gates are True: latest count retained, total count reconciled, zero embedding failures, operation counts reconciled, and the releaseAware and planned unique counts matching. The earlier 2,504 + 2,604 = 5,108 Stage 5 observation is a different run. This comparison reads saved outputs and does not rerun the database or measure its current state.
- Default searches filter out `releaseAware` points to keep the latest edition. Release-specific searches filter on `specReleases`.

Notes:

- The Stage 5 Neo4j measurement of 14,420 Sections matches `parse_summary_release.json`. The 14,397 stated in the `step3_validation.md` history reflects the run at the time of that entry.
- `parse_summary_release.json` was regenerated after the release-aware JSON-LD under `ontology/output/tsg/RAN/formal/instances/phase-3/RAN2/release-aware/`. The earlier record counted 173 void sections.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse TS documents, generate JSON-LD, and validate it | [TS parsing](step1_ts_parsing.md) |
| Step 2 | Load Section, TSTable, and TSFigure nodes, build hierarchy and cross-references, and attach sections to Phase 1 Spec nodes (`HAS_SECTION`) | [Neo4j loading](step2_neo4j_loading.md) |
| Step 3 | Verify all 49 CQs directly with Cypher | [CQ validation](step3_validation.md) |
| Step 8 | Load the Entity Layer described below | — |

The Step guides preserve counts from the earlier single-version corpus, including 3,835 Sections, 254 TSTables, and 545 TSFigures. The graph now follows the release-aware structure above.

## CQ results

| Item | Value |
|------|-----|
| CQ count | 49 (41 plus eight for Step 8) |
| Result | 49/49 PASS (`logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json`) |

The migration changed how queries resolve data, without changing what they ask. A direct clause lookup uses the latest release with that clause number. A query starting at a CR follows the CR to the release-independent Spec and then to the latest release Spec through `IN_RELEASE_OF`.

## RAN2-specific input characteristics

| Item | Details |
|------|------|
| TS count | 14 (38.3xx and 37.324) |
| Heading depth | 1–7, including 14 level-7 sections in the recorded output |
| ASN.1 | 9,681 lines in 38.331. The section structure is retained but its ASN.1 body text is not stored in this layer. |
| Styles excluded as headings | `TH`, `NO`, `ZA`, `ZB`, `ZT`, and `ZU` |
| Abbreviated specification numbers | The parser normalizes forms like `38.3` and `38.34` found in the TDoc List spreadsheet to 38.300 and 38.340. |

## Interpreting verification results

| Item | Details |
|------|------|
| TSFigure counts | In the earlier single-version corpus, the parser extracted 545 figures, compared with the initial survey's 702. The source captions differed from the patterns used in the survey. |
| Section links during entity reload | See the resolution and edge replacement rules, and recorded loading outcomes, below. |
| Step 8 CQ PASS | The validator counts a CQ as PASS when its guards find no defect and the query returns at least its declared `expected_min_rows` (default one). The guard also checks declared values. P3-S8-CQ07 asks for 28 LTM capabilities, but the recorded value of 25 passed because this CQ has no declared 28-item minimum. |

### Section resolution and edge replacement on entity reload

These counts describe an earlier reload and verification. No database was rerun for this documentation update.

Common code in `scripts/common/ontology/entity_loader_common.py` maps a Qdrant payload's release-independent `sectionId` through `SectionResolver` to Neo4j's release-keyed Section ID, then writes `definedInSection`. It chooses the highest release containing the section number, as does `neo4j/migrate_to_release_aware.py` when no release is specified. The report records attempted rows (`requested`), linked rows (`linked`), and unresolved rows (`unresolved`) under `links.definedInSection`. This resolves by the section number rather than the chunk's release. ASN.1 chunk IDs for RRCParameter (`38.331-asn1-<IE>`) are not section numbers. The loader builds `{spec}-{section number}` from the chunk payload's `tsSectionNumber`, captured by the ASN.1 parser from the TS heading, and applies the same rule.

The loader removes previously loaded nodes of the same class that are absent from the new extraction and records `pruned`. In the recorded RAN2 Neo4j reload, all 3,067 RRCParameter, 107 CapabilityItem, and 85 Procedure nodes linked successfully (`unresolved` zero).

When one name appears in several sections, the CapabilityItem and PerformanceRequirement extractors select the representative section by `document_order`, not Qdrant result order. The loader removes prior `definedInSection` edges for nodes of that label before writing new edges. Deletion, insertion, and stale-node cleanup share one transaction. The report stores edge deletion counts under `links.definedInSection.edges_replaced`. No stale edges remained in the documented reload.

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN2/phase-3/
├── README.md                                    # This document
├── step1_ts_parsing.md                          # Step 1 details
├── step2_neo4j_loading.md                       # Step 2 details
└── step3_validation.md                          # Step 3 details

scripts/tsg/RAN/formal/RAN2/phase-3/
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
├── parsed_ts/RAN2/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 59 pairs
│   └── parse_summary_release.json
└── instances/phase-3/RAN2/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json    # CQ dataset (49 questions)
logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json  # CQ Cypher results
```

## Feature catalogue and reviewed composition links

Answer retrieval and feature planning read feature names, search terms, and specification clauses from shared `ontology/config/feature_catalog.yaml`. The module `scripts/capability/answer/answer_pipeline/retrieve.py` derives IE prefixes, specification sections, and capability search patterns with `feature_to_retrieval_seeds`.

Step 8's `06_load_features.py` delegates to `scripts/common/ontology/load_feature_grounding.py`. The loader checks source locations, hashes, excerpts, and decision methods in each PC's `ontology/config/feature_grounding_assertions.json` against the actual target nodes before writing Feature composition links. With no review input or an empty template marked `awaiting_local_review`, `--dry-run` reports that review is pending and actual execution returns `mode: not_applied`. Verify the base section and body-text build and the Feature relationship review separately.

See the [Feature catalogue guide](../../../../../reference/ontology/config/FEATURE_CATALOG_README.md) and [ontology guide](../../../../../common/process/internal_ontology_guide.md#prepare-review-inputs-from-your-own-sources) for preparing your own catalogue and review inputs.

An earlier record lists the following classifications:

- 2,255 chunks from 38.331 IEs classified as RRCParameter, with 19 capability groups identified automatically.
- 210 chunks from 38.306 §4.x classified as CapabilityItem (92 Per-UE, 60 Per-Band, 37 Per-BC, and 21 Per-FeatureSet), and 97 CapabilityItem nodes in Neo4j.

The RAN2 TS Qdrant collections (`ran2_ts_sections`, `ran2_ts_asn1_chunks`, `ran2_ts_capabilities`, and `ran2_ts_ie_descriptions`) no longer include the `classType` field in their payloads, so the earlier chunk counts cannot be reproduced from them. The later record shows 107 CapabilityItem nodes written by the entity loader.

## Entity Layer (Step 8, standard stage)

Since `ontology/schema/tdoc-ontology.ttl` 3.0.0, the five entity classes (`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`) have been independent classes. Step 8 loads entities in the four-layer Tdoc, Section, Entity, and Feature model.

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

### RAN2 scope

- Consult Spec Step 8 §2 for the applicable entity classes. The five RAN groups share a schema, with instances based on their own data.
- Scripts for classes outside the RAN2 scope remain in the same directory for consistency across the five groups. They load zero items and report `skipped_reason`.

### Phase 11 integration

- On a new release, the Phase 11 TS pipeline (`scripts/tsg/RAN/formal/RAN2/phase-11/pipelines/ts_pipeline.py`, then `tasks/ts_entity.py`) runs the entity loader after TS-1 (KG) and TS-2 (vector database).
- Run all Phase 3 Step 8 operations through `scripts/tsg/RAN/formal/RAN2/phase-3/entity-loader/99_run_all.py`.
- The loader reads the Phase 7 Qdrant collections (`ran2_ts_sections` and `ran2_ts_asn1_chunks`) and exits with code 1 when a required collection is absent. In a fresh build, run Phase 7 before Step 8 and the Phase 3 CQs. `p3.entities` and `p3.cq` follow Phase 7 in `scripts/common/bootstrap/stages.yaml`.

### Competency questions

`logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json` adds eight Step 8 questions (P3-S8-CQ01 through CQ08) on entity counts, `definedInSection` links, Feature relationships, `disjointWith`, granularity, key IE reference values, 28 LTM capabilities, and 22 Features. The recorded RAN2 result was 3,067 RRCParameter, 107 CapabilityItem, and 85 Procedure nodes, each with 100% `definedInSection` coverage.

### Checks

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN2` checks E-01 through E-07.
- `run_all_integrity_checks.py` includes this audit.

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
