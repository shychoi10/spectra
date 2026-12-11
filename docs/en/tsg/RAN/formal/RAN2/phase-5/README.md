# RAN2 Phase-5: TR Ontology Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-5/README.md)

Connect RAN2 TR source documents to specifications through `TRImpact` claim records and verified links for discussion, recommended changes, and adoption. The generator and loader distinguish the 15 original mapping claims from one claim found in the source, preserving all 16 records. The recorded review verified two claims as `source_verified` for the specific scope supported by the source. The other 14 are under review, with their source assessment and follow-up evidence retained.

See the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for shared semantics, generation, use, and source assessments. The details below preserve counts and design decisions from a previous build. Apply the shared contract for current status values, generation of `NoChange`, and link targets.

The saved release-specific TR load report, tr_kg_report.json (generated after execution, excluded from distribution: `logs/common/RAN2/release-aware-migration/tr_kg_report.json`), records one variant node and one relationship of each type for each of the five versions of 38.822. All five checks returned True, including counts for variants and relationships, preservation of the release-independent node count, and the scope of newly added nodes. Counts before and after the run were the same. This is a saved run observation, not a new measurement of the database, and is distinct from the missing-report observation in the earlier results below.

<details>
<summary>Previous build results and step guides</summary>

## Overview

Add metadata for the eight Technical Reports (TRs) maintained by RAN2 to the knowledge graph and connect each report to the technical specifications (TSs) it influenced. The links to Phase 1–4 data support tracing from the study (TR) through the specification (TS) to the change (CR).

## Goals

- **Data:** Eight TRs and 15 rows of TR-to-TS impact mappings.
- **Main capabilities:** Analyze TR research activity, trace adoption in TSs, and see the scope of impact by technology.
- **Competency questions (CQs):** 18 in five groups (`logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json`).

## Inputs

| Input | Location | Purpose |
|------|--------|---------|
| TR documents (one Word file per TR) | `ontology/input/tsg/RAN/formal/TR/RAN2/` | Extract scope, conclusions, version, and status. |
| TR-to-TS impact mapping CSV (15 rows) | `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_mapping.csv` | Generate TRImpact instances. The earlier build omitted one NoChange row. |
| Phase 1 KG | Neo4j | Link Spec and Release. |

## Steps

| Step | Task | Details |
|------|------|---------|
| Step-1 | Parse TRs and generate JSON-LD. | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Create indexes, add TechnicalReport and TRImpact nodes, add relationships, and connect Specs. | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 18 CQs directly in Cypher. | [step3_validation.md](step3_validation.md) |

## Recorded counts

The figures are from `ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld`.

| Item | Count |
|------|-------|
| TechnicalReport | 8 |
| TRImpact | 14 (one NoChange row omitted from the 15-row CSV) |
| Total instances | 22 |
| Specifications referenced by TRImpact | Six (36.323, 36.331, 38.300, 38.306, 38.321, 38.331) |

The loader looks for these six specifications among release-independent Spec nodes without `specRelease`. If a node is missing, it creates one with the same ID as Phase 1 (`tdoc:spec/{spec number}`, where the placeholder is the specification number). In the recorded graph, all six linked to existing Phase 1 Spec nodes.

### TR inventory

Titles, versions, and statuses are the values from JSON-LD. Each size is for the single DOCX input read by the parser under `ontology/input/tsg/RAN/formal/TR/RAN2/{TR}/` (1 MB = 1,000,000 bytes).

| TR | Title | Version | Target release | Status | Size |
|----|-------|---------|----------------|--------|------|
| 38.744 | Study on AI/ML for Mobility in NR | 19.0.1 | Rel-19 | Living | 1.33 MB |
| 38.804 | Study on New Radio Access Technology Radio Interface Protocol Aspects | 14.0.0 | Rel-14 | Completed | 2.96 MB |
| 38.822 | NR User Equipment (UE) feature list | 19.0.0 | Rel-19 | Completed | 1.12 MB |
| 38.825 | Study on NR Industrial Internet of Things (IoT) | 16.0.0 | Rel-16 | Completed | 0.67 MB |
| 38.832 | Study on enhancement of RAN slicing | 17.0.0 | Rel-17 | Completed | 1.23 MB |
| 38.835 | Study on XR enhancements for NR | 18.0.1 | Rel-18 | Completed | 0.72 MB |
| 38.836 | Study on NR sidelink relay | 17.0.0 | Rel-17 | Completed | 0.97 MB |
| 38.874 | Study on Integrated Access and Backhaul | 16.0.0 | Rel-16 | Completed | 9.04 MB |

### Neo4j relationships

These are the recorded RAN2 Neo4j counts (port 7688). No `IMPACTS_SPEC` relationship pointed to a release-specific Spec. The inverse relationships (`IMPACT_OF_TR`, `SPEC_IMPACTED_BY`, and `REFERENCED_BY_TR`) have the same counts as their forward counterparts.

| Relationship | Direction | Count |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport to TRImpact | 14 |
| `IMPACTS_SPEC` | TRImpact to Spec | 14 |
| `TARGET_RELEASE` | TechnicalReport to Release | 8 |
| `REFERENCES_TR` | TechnicalReport to TechnicalReport | 0 |

## CQ validation results

These are from the saved run on 2026-11-14 in `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json`. An earlier report recorded PASS 13 and NO_DATA 5.

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — TR research activity | 4 | 4/4 PASS |
| CQ2 — Tracing adoption in TSs | 5 | 5/5 PASS |
| CQ3 — Impact by technology | 3 | PASS 1, NO_DATA 2 (TR-CQ-3-2 and 3-3) |
| CQ4 — Research impact by release | 3 | 3/3 PASS |
| CQ5 — References between TRs | 3 | 3/3 PASS (zero rows expected) |
| **Total** | **18** | **PASS 16, NO_DATA 2, FAIL 0** |

The CQ5 results contain zero rows because the graph has no `REFERENCES_TR` links. The dataset sets `allow_zero: true` for these three questions, so the validator treats zero rows as PASS. If a `REFERENCES_TR` link is later added, the results are counted as inconsistent with the declaration.

The two NO_DATA queries look only for `IMPACTS_SPEC` links from `TRImpact` claims with `evidenceStatus='source_verified'` and ask about TR 38.836 and 38.874. tr_impact_evidence.json (generated after execution, excluded from distribution: `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_evidence.json`) distinguishes the original 15 claims from one found in source documents. The verified claims cover a change to an existing section from 38.822 to 38.331, and adoption as a new section from 38.825 to 38.300 §16.1.6. The other 14 claims are `pending`. See the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for the decision criteria. The zero-row result from the pre-integration rerun applies only to that execution.

For new TR-to-TS links, compare the TR, CR, published TS, and associated meeting report downloaded on your PC. Record additional claims found in the source as `source_discovery` and include the source location, SHA256, and scope of the assessment in the review input. When an approved CR is part of the evidence, check the actual disposition. Then rerun generation, loading, and CQ validation for the WG. Retain the resulting checks as a run record for that PC's source files and build scope. See the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for the generation and load contracts and reproduction steps.

The recorded 89 CQ results for Phases 2–4 (25 + 49 + 15) all passed.

## Design

### TechnicalReport and Spec are separate classes

A TR records the findings of a Study Item, so model it as TechnicalReport rather than using the same class as a TS. Use the intermediate TRImpact node to capture both the `impactType` and a description.

### Assigning `trStatus`

The parser sets Draft when the first digit of the version is 0, Living for 38.744, and Completed for other reports. The parser identifies 38.744 by number. Only 38.804 and 38.822 lack a Conclusions section.

### TR-to-TS impact mapping CSV

The 15 rows in the original CSV were entered manually as a temporary approach before SPECTRA adopted the principle of avoiding manual data preparation. Only some reports contained an Impact section, so the mappings could not be derived automatically at the time.

TSG_RAN assesses semantic-search evidence from the corpus with fixed scores and convergence rules ([TSG_RAN Phase-5](../../TSG_RAN/phase-5/README.md)). A separate audit script measures how many of the CSV pairs this approach recovers for RAN2. Pass `--wg RAN2` to limit the audit to RAN2.

- Audit script: `scripts/common/validation/audit_tr_impact_grounding.py`.
- Report directory: `logs/common/tr-impact-grounding-audit/`.

The earlier build omitted the NoChange row for 38.832, which stated no impact on RAN2 specifications.

### Why there were no `REFERENCES_TR` relationships

The parser found a References section in all eight TRs. None of the TRs cited there were part of this corpus, so `extract_tr_references` in `01_parse_tr_docs.py` produced no `REFERENCES_TR` links. The scripts for this phase do not add relationships between TRs and Work Items.

## Release-specific TR nodes

This phase models TRs only as documents, without section nodes. For TRs with new versions across releases, add a separate Spec node for each release, as for TSs. The ontology does not change because both use `tdoc:Spec` in the TTL.

- RAN2 scope: Five versions of 38.822, from Rel-15 through Rel-19.
- Properties: `specNumber`, `specRelease`, `specVersion` from download metadata, and `id`.
- Relationships: `IN_RELEASE_OF` to the release-independent TR Spec and `SPEC_IN_RELEASE` to Release.
- Existing nodes and relationships are unchanged. Section 6 of the [release-specific TR plan](../../../../build/improvement-plans/tr-release-aware-plan.md) records six checks that passed.
- Loader: `scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/02_load_tr_release_specs.py`. It writes the post-load check results to `logs/common/RAN2/release-aware-migration/tr_kg_report.json`. The earlier build report did not find this file when it was written. The saved report described at the top of this document is a separate record.
- The recorded graph contains five release-specific 38.822 nodes, each with one `IN_RELEASE_OF` and one `SPEC_IN_RELEASE` link.

## Known limitations

| Item | Details |
|------|---------|
| Manually entered impact mappings | See “TR-to-TS impact mapping CSV” above. |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN2/phase-5/
├── README.md                          # This document
├── step1_tr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # Parse TR documents
│   └── 02_generate_tr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Load the TR ontology
│   └── 02_load_tr_release_specs.py    # Load release-specific TR Spec nodes
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/
└── tr_ontology.jsonld                 # TechnicalReport · TRImpact

logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json    # CQ dataset (18 questions)
logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json  # Cypher CQ results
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
