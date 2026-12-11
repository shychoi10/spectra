# RAN5 Phase 5 — TR Ontology Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-5/README.md)

This phase links RAN5 Technical Reports (TRs) to specifications through `TRImpact` claim records and verified relationships for discussion, recommendations for change, and adoption. The current generator and loader keep the original input rows separate from findings in the source documents. They preserve 12 claim records, including nine marked `source_verified` for specific findings backed by the source. The three records awaiting review each retain a source assessment and material for follow-up. The verification scope for TR 38.918 covers the direct standardization outputs of completed Study Item UID910095.

See the [TR source evidence and claim records](../../../../build/standards/tr_source_evidence_contract.md) for shared semantics, generation and usage rules, and source assessments. The notes below preserve historical counts and design decisions. The shared contract governs current statuses, `NoChange` generation, and links to target specifications.

The saved release-aware TR load report, `tr_kg_report.json` (generated after execution and excluded from distribution at `logs/common/RAN5/release-aware-migration/tr_kg_report.json`), records one variant node and one instance of each of the two relationships for each of the ten versions of 38.903 and 38.905. All five checks passed, covering variant and relationship counts, preservation of the specification-number-level Spec count, and the types of new nodes. Before and after counts match. This is a saved observation from a previous run, distinct from the missing report noted in the older record below. It is not a new measurement of the current database.

<details>
<summary>Previous build record and stage guide</summary>

## Overview

This phase parses metadata, Scope, and Conclusions from three RAN5 Technical Reports (38.903, 38.905, and 38.918) and loads them into the knowledge graph. It links each applicable TR to the TS it influenced. Together with Phases 1–4, these links let users follow a study through its specification and subsequent CRs. The loader creates a separate Spec node for every release of 38.903 and 38.905, each of which has versions from Rel-15 through Rel-19.

## Goals

- **Inputs**: Three TR documents and a nine-row CSV mapping TRs to their impact on TSs
- **Core functions**: Look up TR study status, trace a TR’s impact on TSs, and determine the scope of impact by technology
- **Competency questions (CQs)**: 18 across five groups (`logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json`)

## Inputs

| Input | Path | Use |
|---|---|---|
| TR documents | `ontology/input/tsg/RAN/formal/TR/RAN5/{TR number}/` (DOCX, three TRs, one per directory) | Title, Scope, Conclusions, version, target release, status, RP number, and referenced TRs |
| TR-to-TS impact mapping CSV | `ontology/input/tsg/RAN/formal/TR/RAN5/tr_impact_mapping.csv` (nine rows) | TRImpact nodes with eight ExtendSection and one NoChange input rows |
| TR release version inventory | `data/corpus/tsg/RAN/formal/TR/RAN5/source/metadata/release_download_metadata.csv` (ten rows) | Per-release TR Spec nodes |
| Phase 1 knowledge graph | RAN5 Neo4j | Spec and Release nodes |

The inputs are `38903-j20.docx` (3.0 MB), `38905-j30.docx` (1.9 MB), and `38918-i40.docx` (229 KB). All three are stand-alone TRs without part numbers and are stored one per directory.

The impact CSV contains the columns `trNumber`, `impactType`, `impactsSpec`, `impactsSection`, and `impactDescription`. The `impactsSection` column is blank in all nine rows. The repository contains a script to read the CSV but no script to generate it.

## Stages

| Stage | Work | Script | Details |
|---|---|---|---|
| Step 1 | Parse TR documents and read the impact mapping CSV | `tr-parser/01_parse_tr_docs.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step 2 | Load Neo4j in order: indexes, TechnicalReport nodes, TRImpact nodes, then relationships | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step 2 extension | Load per-release TR Spec nodes | `neo4j/02_load_tr_release_specs.py` | See “Per-release TR Spec nodes” below |
| Step 3 | Validate 18 CQs with Cypher | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

This lane does not generate JSON-LD. Its loader reads the parser’s `tr_documents.json` and `tr_impacts.json` directly.

## Key figures

The counts come from the two JSON files in `ontology/output/tsg/RAN/formal/parsed_tr/RAN5/`. Independent node counts and property values from RAN5 Neo4j on port 7691 matched.

| Item | Value |
|---|---|
| TechnicalReport | 3 |
| TRImpact | 9, including 8 ExtendSection and 1 NoChange. The NoChange row also has a node, but no target specification |
| TRImpact per TR | 38.903 (5), 38.905 (3), and 38.918 (1 NoChange) |
| Specifications targeted by TRImpact | Six: 38.521-1 (2), 38.521-2 (2), 38.521-3 (1), 38.521-4 (1), 38.522 (1), and 38.533 (1). All are specification-number-level Spec nodes without a `specRelease` property |
| NewTS and NewSection | 0 |
| TRs with Scope extracted | 3 / 3 |
| TRs with Conclusions extracted | 1 / 3 (38.918) |
| TRs with `studyItemRpNumber` or `workItemRpNumber` | 0 / 3 |
| TRImpact nodes with an affected section (`affectedSection`) | 0 / 9 because `impactsSection` is blank in the CSV |

The parser splits documents at Heading 1. For Scope, it uses the section titled “Scope”. For Conclusions, it uses a section whose heading starts with “Conclusion” or “Recommendation”. It concatenates up to ten paragraphs and keeps at most 800 characters. Neither 38.903 nor 38.905 has a matching Conclusions section. The parser searches Scope and all body paragraphs for RP numbers and classifies their roles by markers in the enclosing paragraph. SID or Study Item identifies candidates for `studyItemRpNumber`, and WID or Work Item identifies candidates for `workItemRpNumber`. The parser writes a value only when exactly one candidate exists for that role. See step1_tr_parsing.md for the full rule. None of the three TRs supplies a qualifying number.

To extract the title, the parser joins the cover paragraphs styled `ZT` up to “(Release N)”, dropping prefixes such as “3rd Generation Partnership Project;”. The 38.918 cover has no `ZT` paragraph, so the parser falls back to the “Study on …” sentence in Scope.

### Version, target release, and status

The parser first decodes the version from the filename (for example, `38903-j20.docx` gives 19.2.0) and replaces it with the version on the first cover line (“3GPP TR XX.YYY VN.x.y”) when available. The filename and cover values agree for all three inputs. The parser also initializes the target release from the filename code (`j` gives Rel-19) and replaces it with the release on the cover when available. See `parse_single_tr` in `01_parse_tr_docs.py`.

| TR | Version | Target release | Status |
|---|---|---|---|
| 38.903 | 19.2.0 | Rel-19 | Completed |
| 38.905 | 19.3.0 | Rel-19 | Completed |
| 38.918 | 18.4.0 | Rel-18 | Completed |

`infer_tr_status` in `01_parse_tr_docs.py` assigns Draft when the major version is zero and Completed otherwise. This puts 38.903 and 38.905 in Completed even though new versions are published for each release. The graph represents the target release only through `TARGET_RELEASE`, not as a node property.

### Relationships

These figures were counted in RAN5 Neo4j on port 7691.

| Relationship | Direction | Count |
|---|---|---:|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 9 |
| `IMPACT_OF_TR` | TRImpact → TechnicalReport | 9 |
| `IMPACTS_SPEC` | TRImpact → Spec | 8 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 8 |
| `TARGET_RELEASE` | TechnicalReport → Release | 3 |
| `REFERENCES_TR` and `REFERENCED_BY_TR` | TechnicalReport → TechnicalReport | 0 |

A TRImpact with a target specification uses ID `{TR number}-{spec number}`, for example `38.903-38.521-1`. Without a target, it uses `{TR number}-{impact type}-{CSV row number}` with a zero-based CSV index, so `38.918-NoChange-8` refers to the ninth row. The loader creates `IMPACTS_SPEC` for all impacts except the NoChange record.

The `tdoc:Spec` description in `ontology/schema/tdoc-ontology.ttl` defines `IMPACTS_SPEC` as targeting the Spec for the specification number, independent of release. All eight edges in the recorded graph point to specification-number-level Specs. The loader selects only Spec nodes with no `specRelease`, so rerunning it does not add edges to release-specific nodes. If the graph lacks a number-level Spec, the loader creates it using the Phase 1 `id` convention (`tdoc:spec/{spec number}`, with periods replaced by underscores).

`REFERENCES_TR` links only TRs included in this corpus and cited in the References section in the “TR XX.YYY” form. The three TRs do not cite each other, so there are no links. When a reference exists, the loader creates both `REFERENCES_TR` and its inverse, `REFERENCED_BY_TR`.

The graph does not connect TechnicalReport nodes to their same-number Spec nodes (the 38.903, 38.905, and 38.918 specification-number nodes that Phase 1 creates). Records of Tdocs modifying the TRs, including `MODIFIES` edges, target the Spec nodes only.

### Per-release TR Spec nodes

Phase 5 models TRs at the document level. It does not create TR section nodes. For 38.903 and 38.905, which each have releases from Rel-15 through Rel-19, `neo4j/02_load_tr_release_specs.py` adds one Spec node per release for a total of ten. It reads those ten versions from `release_download_metadata.csv`. TR 38.918 has only one version and receives no additional Spec node.

| TR | Releases and versions |
|---|---|
| 38.903 | Rel-15 15.4.0 · Rel-16 16.15.0 · Rel-17 17.4.0 · Rel-18 18.8.0 · Rel-19 19.2.0 |
| 38.905 | Rel-15 15.4.0 · Rel-16 16.8.0 · Rel-17 17.11.0 · Rel-18 18.7.0 · Rel-19 19.3.0 |

Each node carries `specNumber`, `specRelease`, `specVersion`, and `specInRelease` (the Release node IRI, for example `tdoc:release/Rel_18`). It links by `IN_RELEASE_OF` to the Spec node for its specification number and by `SPEC_IN_RELEASE` to the Release node. All ten nodes in the historical graph had both relationships and a `specVersion`. The stored `specInRelease` value, however, was still the node’s own Spec IRI (`tdoc:spec/{spec number}/Rel-NN`) from before the loader fix. Reloading updates that value. These nodes reuse the existing `tdoc:Spec` class and `inReleaseOf` relationship.

The loader validates the resulting state: exactly one per-release node per CSV row, one `IN_RELEASE_OF` and one `SPEC_IN_RELEASE` per variant, an unchanged count of specification-number-level Spec nodes, and only release-specific nodes added. Since it checks post-load state, it also passes when rerun on a database that already contains the data. The report is written to `logs/common/RAN5/release-aware-migration/tr_kg_report.json`. The old build notes recorded that this run and its report were absent at that time. The beginning of this page describes the saved validation report separately.

See §3 and §6 of the [release-aware TR plan](../../../../build/improvement-plans/tr-release-aware-plan.md) for the plan and load results.

## CQ validation results

`logs/tsg/RAN/formal/RAN5/phase-5/cq_cypher_results.json` records a run against RAN5 Neo4j on port 7691.

| Group | CQs | Result |
|---|---:|---:|
| CQ1 TR study status | 4 | 4/4 PASS |
| CQ2 Trace impact on TSs | 5 | 5/5 PASS |
| CQ3 Scope of impact by technology | 3 | 3/3 PASS |
| CQ4 Study impacts by release | 3 | 3/3 PASS |
| CQ5 References among TRs | 3 | 3/3 PASS |
| **Total** | **18** | **18/18 PASS** |

The validator marks a query PASS if it meets the minimum row count (`expected_min_rows`) with no additional `guard_defects`. The minimum is five for CQ2-1 and CQ3-1, three for CQ1-1, CQ1-4, and CQ3-2, two for CQ2-3, zero for all of CQ5, and one for the remaining questions. It does not check for empty values within those rows.

All three CQ5 queries return zero rows because `REFERENCES_TR` is absent. They declare `relationship:REFERENCES_TR` in `absent_by_design`, so the additional checks accept the missing relationship. If the relationship appears in the graph, the additional check treats its presence as a defect and the queries fail.

A repeated run of the same Cypher queries against the historical graph gave the same row counts as the result file for all 18 CQs, with no additional check failures.

## Design

### TR and TS use separate classes

A TR records the result of a Study Item, so it uses the TechnicalReport class, separate from the Spec class for TSs. A TRImpact node represents the impact of a TR on a TS and captures details such as the impact type (`impactType`), description (`impactDescription`), and affected section.

### Work Item links are defined in the design

The design defines a TR-to-WorkItem relationship (`relatedToWorkItem`). The RAN5 Phase 5 parser and loader do not create it, so the historical load has zero `RELATED_TO_WORK_ITEM` relationships. All three TRs also have an empty `workItemRpNumber`.

## RAN5 data characteristics

| Item | Details |
|---|---|
| TR topics | UE conformance testing. 38.903 studies test tolerances and measurement uncertainty, 38.905 derives test points for RF transmit and receive conformance, and 38.918 studies full-stack UE testing for network slicing |
| Impact types | Eight ExtendSection and one NoChange. Neither NewTS nor NewSection occurs |
| Affected specifications | All are 38.5xx test specifications: 38.521-1, 38.521-2, 38.521-3, 38.521-4, 38.522, and 38.533 |
| Release versions | 38.903 and 38.905 have versions for Rel-15 through Rel-19. 38.918 has only one version, in Rel-18 |

## Known limitations

| Item | Details |
|---|---|
| Empty affected sections | The design includes `affectedSection` on TRImpact, but all nine CSV rows leave `impactsSection` blank. None of the nine TRImpact nodes has this value |
| No generator for the impact mapping CSV | All historical TR-to-TS impacts came from the nine CSV rows. The repository does not contain a script that generates this file |
| Conclusions are limited to ten paragraphs and 800 characters | The parser keeps at most the first ten paragraphs and 800 characters without recording a truncation marker. The Conclusions section of 38.918 has 17 paragraphs and 1,473 characters, of which the first ten paragraphs and 751 characters are retained |
| Status depends only on the major version | The parser assigns Completed to 38.903 and 38.905 even though they have new versions across releases |
| No link from a TR to a same-number Spec node | See “Relationships” above |
| No Work Item relationships | See “Work Item links are defined in the design” above |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN5/phase-5/
├── README.md                          # This document
├── step1_tr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Design specification

scripts/tsg/RAN/formal/RAN5/phase-5/
├── tr-parser/
│   └── 01_parse_tr_docs.py            # Parse TR documents and read the impact mapping CSV
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Load Neo4j
│   └── 02_load_tr_release_specs.py    # Load per-release TR Spec nodes
└── validation/
    └── 01_validate_cq_cypher.py       # Cypher CQ validation

ontology/output/tsg/RAN/formal/parsed_tr/RAN5/
├── tr_documents.json                  # 3 TechnicalReport nodes
└── tr_impacts.json                    # 9 TRImpact nodes

logs/tsg/RAN/formal/RAN5/phase-5/
├── cq_test_dataset.json               # CQ dataset (18 questions)
└── cq_cypher_results.json             # Cypher CQ validation results
```

`logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.dq_candidates.json` holds one candidate data quality CQ generated by `scripts/common/cq/data-quality/`. It checks that the graph contains three TechnicalReport nodes, as it did in the recorded run.

## Running the phase

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-5

# Step-1: Parse TR documents
python3 tr-parser/01_parse_tr_docs.py

# Step-2: Load Neo4j (the RAN5 instance must be running on port 7691)
python3 neo4j/01_load_tr_ontology.py
python3 neo4j/02_load_tr_release_specs.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

## Related documentation

- [Step 1: TR parsing](step1_tr_parsing.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)
- [Step 3: CQ validation](step3_validation.md)
- [Phase 5 design specification](design-spec/tdoc_ontology_specs(TR).md)

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

</details>
