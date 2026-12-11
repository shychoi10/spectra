# RAN1 Phase-5: TR Ontology Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-5/README.md)

Connect RAN1 TR source documents to specifications through `TRImpact` claim records and verified links for discussion, recommended changes, and adoption. The current generator and loader preserve 37 claim records and distinguish the original mapping rows from the findings in the source documents. The recorded review verified zero claims as `source_verified` for a specific scope supported by the source. All 37 remain under review, with their source assessment and follow-up evidence retained.

See the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for shared semantics, generation, use, and source assessments. The details below preserve counts and design decisions from a previous build. Apply the shared contract for current status values, generation of `NoChange`, and link targets.

<details>
<summary>Previous build results and step guides</summary>

## Overview

Extend the knowledge graph with metadata from RAN1 Technical Report (TR) documents, including Scope and Conclusions, and claims about TR impacts on technical specifications (TSs). Linking Phase 1–4 data lets you trace a TR through the TS and CR to a Resolution.

## Goals

- **Data:** 26 RAN1 TRs (38.742 through 38.901).
- **Main capabilities:** Inspect TR research activity, TR influence on TSs, impact by technology and release, and references between TRs.
- **Competency questions (CQs):** 18 in `logs/tsg/RAN/formal/RAN1/phase-5/cq_test_dataset.json`.

## Inputs

| Input | Location | Count |
|------|------|------|
| TR originals (Word) | `ontology/input/tsg/RAN/formal/TR/RAN1/{TR number}/` | 26 TRs |
| TR-to-TS impact mapping | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_impact_mapping.csv` | 37 rows (15 NewSection, 13 ExtendSection, 1 NewTS, 8 NoChange) |
| TR-to-Work Item mapping | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_workitem_mapping.csv` | 26 rows, read during Neo4j loading |
| Phase 1 and Phase 3 KG | Neo4j | Links to Spec, Release, WorkItem, and Section |

In this earlier build, the eight `NoChange` rows did not generate TRImpact instances. The other 29 rows produced 29 TRImpact instances.

## Steps

| Step | Task | Details |
|------|------|------|
| Step-1 | Parse TR metadata, read the impact mapping, and generate and validate JSON-LD. | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Create indexes, add TechnicalReport and TRImpact nodes and dynamic Spec and Release nodes, and create relationships. | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 18 CQs directly in Cypher. | [step3_validation.md](step3_validation.md) |

## Recorded counts

| Item | Count |
|------|------|
| TR documents | 26 |
| TechnicalReport | 26 |
| TRImpact | 29 |
| Dynamic Specs | 0 |
| **Total instances** | **55** |
| JSON-LD validation | 55 instances, 0 errors and 0 warnings |

These figures come from `ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/generation_metadata.json` and `logs/tsg/RAN/formal/RAN1/phase-5/jsonld_validation_report.json`.

**Dynamic instances.** When a TS in the impact mapping is missing from the Phase 1 Spec list, the generator records its minimal instance in `spec_section_dynamic.jsonld` and the loader creates a release-independent Spec node with the Phase 1 `id`. In the recorded build, all mapped TSs were already in Phase 1, so no such instances or file were generated. TS sections are specific to a (spec, release) pair, so the generator does not create dynamic Sections. It emits a TRImpact `IMPACTS_SECTION` link only if the Section exists in the latest release (21 of 29 links in the recorded build). Design Spec §5.2 still describes dynamic section creation.

## Release-specific nodes for TRs maintained across releases

The Phase 5 KG models TRs at the document level. Phase 9 handles TR sections in the vector database. For TRs that continue to be updated across releases, Phase 5 adds a **document-level Spec node** per release. This uses the existing definitions of `tdoc:Spec`, shared by TSs and TRs, and `inReleaseOf` from `ontology/schema/tdoc-ontology.ttl` version 4.1.0. No ontology changes were needed.

- RAN1 added **nine nodes**: 38.769 for Rel-19 and Rel-20, 38.843 for Rel-18 and Rel-19, and 38.901 for Rel-15 through Rel-19.
- Each node has `specRelease`, `specVersion` from the download metadata, and `id`. `IN_RELEASE_OF` links it to the existing release-independent Spec, and `SPEC_IN_RELEASE` to the Release.
- The loader leaves existing Specs and relationships in place and adds only the new ones. Validation checks the state after loading: each CSV row has one release-specific node and one link of each type, the release-independent count is unchanged, and only release-specific nodes have been added. This also passes when rerun against a graph where the nodes already exist. All nine had one node and one relationship of each type in the recorded graph.
- Loader: `scripts/tsg/RAN/formal/RAN1/phase-5/neo4j/02_load_tr_release_specs.py`.
- Plan and results: §6 of `docs/tsg/build/improvement-plans/tr-release-aware-plan.md`.

## CQ validation results

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — TR research activity | 4 | 4/4 PASS |
| CQ2 — Tracing adoption in TSs | 5 | NO_DATA 5 |
| CQ3 — Impact by technology | 3 | NO_DATA 3 |
| CQ4 — Research impact by release | 3 | 3/3 PASS |
| CQ5 — References between TRs | 3 | 3/3 PASS |
| **Total** | **18** | **PASS 10, NO_DATA 8, FAIL 0** (`logs/tsg/RAN/formal/RAN1/phase-5/cq_cypher_results.json`) |

The eight questions in CQ2 and CQ3 query only `IMPACTS_SPEC` links attached to `TRImpact` with `evidenceStatus='source_verified'`. All 37 RAN1 TR impact claims were `pending` in this run. The claims needed supporting evidence of adoption through CRs, and some original CSV rows referred to clauses absent from the TS versions parsed at that time.

The search for the specified TR numbers covered 13,120 RAN1 and RAN2 CR DOCX inputs. For RAN1, it found only CRs that modified TR 38.769 itself and no CR that cited the TR while changing a TS. The same eight CQs also returned zero rows in a rerun before integration. These are development-time observations for those inputs and versions.

On your PC, compare against the original sources using the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md), then inspect the locally generated `tr_impact_evidence.json` alongside the CQ results. The `logs/tsg/RAN/formal/RAN1/phase-5/cq_cypher_results.json` file shown above is also generated locally. Earlier development-run records are excluded from distribution.

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN1/phase-5/
├── README.md                          # This document
├── step1_tr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # Parse TR documents
│   ├── 02_generate_tr_jsonld.py       # Generate JSON-LD
│   └── 03_validate_jsonld.py          # Validate JSON-LD
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Load Neo4j
│   └── 02_load_tr_release_specs.py    # Load release-specific TR Spec nodes
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json   # Parsed TRs

ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/
├── technical_reports.jsonld           # 26 TechnicalReport instances
├── tr_impacts.jsonld                  # 29 TRImpact instances
└── generation_metadata.json           # Generation counts

logs/tsg/RAN/formal/RAN1/phase-5/
├── cq_test_dataset.json               # CQ dataset (18 questions)
├── cq_cypher_results.json             # Cypher CQ results
└── jsonld_validation_report.json      # JSON-LD validation results
```

## Related documentation

- [Step-1: Parse TRs](step1_tr_parsing.md)
- [Step-2: Load Neo4j](step2_neo4j_loading.md)
- [Step-3: Validate CQs](step3_validation.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs(TR).md)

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
