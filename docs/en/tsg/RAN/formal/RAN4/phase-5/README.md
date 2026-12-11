# RAN4 Phase 5 — TR Ontology Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-5/README.md)

This phase links RAN4 Technical Reports (TRs) to specifications through `TRImpact` claim records and verified relationships for discussion, recommendations for change, and adoption. The current generator and loader keep the original input rows separate from findings in the source documents. They preserve 108 claim records, including 14 marked `source_verified` for specific findings backed by the source. The 93 records awaiting review each retain a source assessment and material for follow-up. One record contradicts the source change history and carries a `rejected` status with supporting evidence.

See the [TR source evidence and claim records](../../../../build/standards/tr_source_evidence_contract.md) for shared semantics, generation and usage rules, and source assessments. The notes below preserve historical counts and design decisions. The shared contract governs current statuses, `NoChange` generation, and links to target specifications.

The saved release-aware TR load report, `tr_kg_report.json` (generated after execution and excluded from distribution at `logs/common/RAN4/release-aware-migration/tr_kg_report.json`), records one variant node and one instance of each of the two relationships for all 18 versions. All five checks passed, covering variant and relationship counts, preservation of the specification-number-level Spec count, and the types of new nodes. Before and after counts match. This is a saved observation from a previous run, distinct from the missing report noted in the older record below. It is not a new measurement of the current database.

<details>
<summary>Previous build record and stage guide</summary>

## Overview

This phase parses metadata from 100 RAN4 Technical Reports and loads it into the knowledge graph. It links each applicable TR to the TS it influenced. Together with Phases 1–4, these links let users follow a study through its specification and subsequent CRs. For eight TRs that have published versions in multiple releases, the loader creates a separate Spec node for each release.

## Goals

- **Inputs**: 100 TR documents and a 105-row CSV mapping TRs to their impact on TSs
- **Core functions**: Look up TR study status, trace a TR’s impact on TSs, and determine the scope of impact by technology
- **Competency questions (CQs)**: 18 across five groups (`logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.json`)

## Inputs

| Input | Path | Use |
|---|---|---|
| TR documents | `ontology/input/tsg/RAN/formal/TR/RAN4/{TR number}/` (DOCX, 100 TRs, one per directory) | Title, Scope, Conclusions, version, target release, status, RP number, and referenced TRs |
| TR-to-TS impact mapping CSV | `ontology/input/tsg/RAN/formal/TR/RAN4/tr_impact_mapping.csv` (105 rows) | TRImpact nodes with 64 ExtendSection, 37 NoChange, and 4 NewTS input rows |
| TR release version inventory | `data/corpus/tsg/RAN/formal/TR/RAN4/source/metadata/release_download_metadata.csv` (18 rows) | Per-release TR Spec nodes |
| Phase 1 knowledge graph | RAN4 Neo4j | Spec and Release nodes |

TR numbers range from 38.716-01-01 to 38.922. Of these, 22 have part numbers: the 20 band-combination TRs numbered 38.716 through 38.719, plus 38.817-01 and 38.817-02. The other 78 are stand-alone TRs.

The impact CSV contains the columns `trNumber`, `impactType`, `impactsSpec`, `impactsSection`, and `impactDescription`. The `impactsSection` column is blank in all 105 rows. This temporary mapping was assembled manually before the project adopted the rule against manually editing such inputs. TSG_RAN Phase 5 instead determines impacts from corpus semantic search evidence (`scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/03_build_impact_evidence.py` through `06_generate_grounded_jsonld.py`).

## Stages

| Stage | Work | Script | Details |
|---|---|---|---|
| Step 1 | Parse TR documents and generate JSON-LD | `tr-parser/01_parse_tr_docs.py`, `tr-parser/02_generate_tr_jsonld.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step 2 | Load Neo4j in order: indexes, TechnicalReport nodes, TRImpact nodes, then relationships | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step 2 extension | Load per-release TR Spec nodes | `neo4j/02_load_tr_release_specs.py` | See “Per-release TR Spec nodes” below |
| Step 3 | Validate 18 CQs with Cypher | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## Key figures

The counts come from `ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld`. Independent node and property counts from RAN4 Neo4j on port 7690 matched.

| Item | Value |
|---|---|
| TechnicalReport | 100 |
| TRImpact | 68, including 64 ExtendSection and 4 NewTS. The 37 NoChange rows in the 105-row CSV did not generate nodes |
| TRs with impact | 63. The other 37 are marked NoChange in the CSV |
| Specifications targeted by TRImpact | Seven: 38.101-1 (47), 38.101-2 (10), 38.104 (4), 38.521-1 (3), 38.101-5 (2), 38.101-3 (1), and 38.533 (1). All are specification-number-level Spec nodes created in Phase 1 |
| NewTS | Four, all recording impact from 38.803 on 38.101-1, 38.101-2, 38.101-3, and 38.104 |
| TRs with Scope extracted | 100 / 100 |
| TRs with Conclusions extracted | 14 / 100 |
| TRs with `studyItemRpNumber` | 53 / 100 |
| TRs with `workItemRpNumber` | 18 / 100 |
| TRImpact nodes with an affected section (`affectedSection`) | 0 / 68 because `impactsSection` is blank in the CSV |

The parser splits documents at Heading 1. For Scope, it uses the section titled “Scope”. For Conclusions, it uses a section whose heading starts with “Conclusion” or “Recommendation”. It concatenates up to ten paragraphs and keeps at most 800 characters. The parser searches Scope and all body paragraphs for RP numbers, then classifies each number by the markers in the paragraph where it was found. In a paragraph marked only as SID or Study Item, the number is a candidate for `studyItemRpNumber`. In a paragraph marked only as WID or Work Item, it is a candidate for `workItemRpNumber`. The parser writes a value only when exactly one candidate exists for that role. See step1_tr_parsing.md for the full rule.

### Version, target release, and status

The parser reads the version from the first cover line (“3GPP TR XX.YYY VN.x.y”) or, if the cover does not give a version, decodes it from the filename (for example, `38803-e40.docx` gives 14.4.0). To identify the target release, it first uses the filename code (`e` gives Rel-14) and falls back to the “(Release N)” line on the cover.

| Target release | TR count |
|---|---:|
| Rel-18 | 28 |
| Rel-19 | 25 |
| Rel-17 | 22 |
| Rel-16 | 19 |
| Rel-15 | 4 |
| Rel-20 | 1 |
| Rel-14 | 1 |

The statuses are Completed (79), Living (20), and Draft (1). `infer_tr_status` in `01_parse_tr_docs.py` assigns Draft when the major version is zero and Living when the TR appears in the hard-coded `LIVING_TRS` list of 20 band-combination TRs (38.716 through 38.719). It assigns Completed otherwise. The only Draft is 38.763 version 0.0.1, supplied as the skeleton file `R4-2520725 Skeleton of 3GPP TR 38.763.docx`.

### Relationships

These figures were counted in RAN4 Neo4j on port 7690.

| Relationship | Direction | Count |
|---|---|---:|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 68 |
| `IMPACT_OF_TR` | TRImpact → TechnicalReport | 68 |
| `IMPACTS_SPEC` | TRImpact → Spec | 68 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 68 |
| `TARGET_RELEASE` | TechnicalReport → Release | 100 |
| `REFERENCES_TR` | TechnicalReport → TechnicalReport | 30 |
| `REFERENCED_BY_TR` | TechnicalReport → TechnicalReport | 30 |

`IMPACTS_SPEC` finds Spec targets by the same `id` as Phase 1 (for example, `tdoc:spec/38_101-1`). It therefore links only to specification-number-level Spec nodes, which have no `specRelease`.

`REFERENCES_TR` links only TRs included in this corpus and cited in the References section in the “TR XX.YYY” form. The parser’s `extract_tr_references` extracts those numbers, and the loader’s `create_references_tr` creates the edges. The JSON-LD lists 33 references from 26 TRs. The loader omits three self-references (38.755, 38.860, and 38.892), leaving 30.

`IMPACT_OF_TR`, `SPEC_IMPACTED_BY`, and `REFERENCED_BY_TR` store the inverse relationships (`owl:inverseOf`) specified by the design. The loader, `01_load_tr_ontology.py`, creates each inverse in the same query as its forward edge, so the counts match. The CQs use the forward relationships. CQ5-2 and CQ5-3 traverse `REFERENCES_TR` in reverse.

### Per-release TR Spec nodes

Phase 5 models TRs at the document level. It does not create TR section nodes. For each of the eight TRs with versions in multiple releases, `neo4j/02_load_tr_release_specs.py` creates one per-release Spec node, for a total of 18 nodes. The loader reads the 18 rows in `release_download_metadata.csv` for this list.

| TR | Releases and versions |
|---|---|
| 38.741 | Rel-18 18.6.0 · Rel-19 19.0.0 |
| 38.761 | Rel-18 18.3.0 · Rel-19 19.0.0 |
| 38.817-01 | Rel-15 15.8.0 · Rel-16 16.4.0 |
| 38.849 | Rel-17 17.1.0 · Rel-18 18.5.0 |
| 38.854 | Rel-17 17.3.0 · Rel-18 18.0.0 |
| 38.863 | Rel-17 17.6.0 · Rel-18 18.7.0 · Rel-19 19.3.0 |
| 38.870 | Rel-18 18.5.0 · Rel-19 19.4.0 |
| 38.921 | Rel-17 17.1.0 · Rel-18 18.0.1 · Rel-19 19.0.0 |

Each node carries `specNumber`, `specRelease`, `specVersion`, and `specInRelease` (the Release node IRI, for example `tdoc:release/Rel_18`). It links by `IN_RELEASE_OF` to the Spec node for its specification number and by `SPEC_IN_RELEASE` to the Release node. All 18 nodes in the historical graph had both relationships and a `specVersion`. The stored `specInRelease` value, however, was still the node’s own Spec IRI (`tdoc:spec/{spec number}/Rel-NN`) from before the loader fix. Reloading updates that value. These nodes reuse the existing `tdoc:Spec` class and `inReleaseOf` relationship.

The loader validates the resulting state: exactly one per-release node per CSV row, one `IN_RELEASE_OF` and one `SPEC_IN_RELEASE` per variant, an unchanged count of specification-number-level Spec nodes, and only release-specific nodes added. Since it checks post-load state, it also passes when rerun on a database that already contains the data. The report is written to `logs/common/RAN4/release-aware-migration/tr_kg_report.json`. The old build notes recorded that this run and its report were absent at that time. The beginning of this page describes the saved validation report separately.

See the [release-aware TR plan](../../../../build/improvement-plans/tr-release-aware-plan.md).

## CQ validation results

`logs/tsg/RAN/formal/RAN4/phase-5/cq_cypher_results.json` records a run against RAN4 Neo4j on port 7690.

| Group | CQs | Result |
|---|---:|---:|
| CQ1 TR study status | 4 | 4/4 PASS |
| CQ2 Trace impact on TSs | 5 | 5/5 PASS |
| CQ3 Scope of impact by technology | 3 | 3/3 PASS |
| CQ4 Study impacts by release | 3 | 3/3 PASS |
| CQ5 References among TRs | 3 | 3/3 PASS |
| **Total** | **18** | **18/18 PASS** |

The validator marks a query PASS if it meets the minimum row count (`expected_min_rows`) with no additional `guard_defects`. The minimum is 10 for CQ2-5, 5 for CQ1-1 and CQ4-1, 3 for CQ5-1, and 1 for each remaining question. It does not check for empty values within those rows (see Known limitations).

## Design

### TR and TS use separate classes

A TR records the result of a Study Item, so it uses the TechnicalReport class, separate from the Spec class for TSs. A TRImpact node represents the impact of a TR on a TS and captures details such as the impact type (`impactType`) and affected section.

### Work Item links are defined in the design

The design defines a TR-to-WorkItem relationship (`relatedToWorkItem`). The RAN4 Phase 5 parser and loader do not currently create it, so the historical load has zero `RELATED_TO_WORK_ITEM` relationships. The TR node records the information only as `workItemRpNumber`.

## Known limitations

| Item | Details |
|---|---|
| Empty affected sections | The design includes `affectedSection` on TRImpact, but all 105 CSV rows leave `impactsSection` blank. None of the 68 TRImpact nodes has this value |
| RP numbers are classified only by document markers | The SID or WID markers in the enclosing paragraph determine `studyItemRpNumber` and `workItemRpNumber`. The parser does not verify those roles against the 3GPP portal. It leaves the value empty when markers are missing or multiple candidates exist |
| Scope and Conclusions are truncated at 800 characters | The parser keeps at most the first ten paragraphs and 800 characters without recording a truncation marker |
| A CQ can pass with empty values | The CQ checks the row count. For CQ3-2 (impact of 38.820 on TSs), the NoChange row returns one result with a blank specification and impact type. For CQ4-3 (conclusions of 38.860), the absence of Conclusions gives one result with an empty conclusion. Both pass |
| No Work Item relationships | See “Work Item links are defined in the design” above |
| Manually authored impact mapping | All TR-to-TS impacts in this historical run came from the manually assembled 105-row CSV |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN4/phase-5/
├── README.md                          # This document
├── step1_tr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # TR design

scripts/tsg/RAN/formal/RAN4/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # Parse TR documents
│   └── 02_generate_tr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Load Neo4j
│   └── 02_load_tr_release_specs.py    # Load per-release TR Spec nodes
└── validation/
    └── 01_validate_cq_cypher.py       # Cypher CQ validation

ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/
└── tr_ontology.jsonld                 # 100 TechnicalReport and 68 TRImpact nodes

logs/tsg/RAN/formal/RAN4/phase-5/
├── cq_test_dataset.json               # CQ dataset (18 questions)
└── cq_cypher_results.json             # Cypher CQ validation results
```

`logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.dq_candidates.json` holds candidate data quality CQs generated by `scripts/common/cq/data-quality/`.

## Running the phase

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-5

# Step-1: Parse TR documents and generate JSON-LD
python3 tr-parser/01_parse_tr_docs.py
python3 tr-parser/02_generate_tr_jsonld.py

# Step-2: Load Neo4j (the RAN4 instance must be running on port 7690)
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
