# RAN3 Phase-5: TR Ontology Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-5/README.md)

Connect RAN3 TR source documents to specifications through `TRImpact` claim records and verified links for discussion, recommended changes, and adoption. The generator and loader preserve 23 claim records and distinguish the original mapping rows from claims found in the source. The recorded review verified four claims as `source_verified` for the specific scope supported by the source. The other 19 remain under review, with their source assessment and follow-up evidence retained.

See the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for shared semantics, generation, use, and source assessments. The details below preserve counts and design decisions from a previous build. Apply the shared contract for current status values, generation of `NoChange`, and link targets.

<details>
<summary>Previous build results and step guides</summary>

## Overview

Parse metadata for 12 RAN3 Technical Reports (TRs), add it to the knowledge graph, and link each TR to the technical specifications (TSs) it affected. Links to Phase 1–4 data support tracing from the study (TR) through the specification (TS) to the change (CR).

## Goals

- **Inputs:** 12 TR documents and 19 rows in the TR-to-TS impact mapping CSV.
- **Main capabilities:** Inspect TR research activity, trace TR influence on TSs, and see the scope of impact by technology.
- **Competency questions (CQs):** 18 in five groups (`logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.json`).

## Inputs

| Input | Location | Purpose |
|------|--------|---------|
| TR documents | `ontology/input/tsg/RAN/formal/TR/RAN3/{TR number}/` (12 TRs in DOCX form) | Extract title, Scope, Conclusions, version, target release, and status. |
| TR-to-TS impact mapping CSV | `ontology/input/tsg/RAN/formal/TR/RAN3/tr_impact_mapping.csv` (19 rows) | TRImpact nodes. Impact types: 14 ExtendSection, four NewTS, and one NoChange. |
| Phase 1 KG | RAN3 Neo4j | Spec and Release nodes |

The 38.760-3 folder contains a draft body (`Draft_38.760-3 V0.5.1.docx`) and a cover document (`R3-262009_TR38.760-3 (cover page).docx`). The parser checks the cover first for the title.

The CSV was entered manually as a temporary input before the policy of avoiding manual data preparation. TSG_RAN Phase 5 evaluates semantic-search evidence from the corpus rather than relying on this table (`scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/03_build_impact_evidence.py` through `06_generate_grounded_jsonld.py`).

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Parse TRs and generate JSON-LD. | `tr-parser/01_parse_tr_docs.py`, `tr-parser/02_generate_tr_jsonld.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Load Neo4j by creating indexes, TechnicalReport and TRImpact nodes, and relationships. | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 18 CQs in Cypher. | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## Recorded counts

The figures are from `ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/tr_ontology.jsonld`.

| Item | Count |
|------|-------|
| TechnicalReport | 12 |
| TRImpact | 18 (omitting the NoChange row for 38.856 from the 19-row CSV) |
| Specifications referenced by TRImpact | Eight (38.401, 38.410, 38.413, 38.420, 38.423, 38.455, 38.470, and 38.473). All existed as Phase 1 Spec nodes, so the loader created no new ones. |
| TRs with extracted Scope | 12 / 12 |
| TRs with extracted Conclusions | 10 / 12. 38.801 and 38.821 lack a Conclusions section. The final body heading of 38.821 is “Recommendations on the way forward.” |

### TR inventory

| TR | Version | Target release | Status |
|----|---------|----------------|--------|
| 38.743 | 19.0.0 | Rel-19 | Completed |
| 38.745 | 20.0.0 | Rel-20 | Completed |
| 38.760-3 | 0.5.1 | Rel-20 | Draft |
| 38.799 | 19.0.0 | Rel-19 | Completed |
| 38.801 | 14.0.0 | Rel-14 | Completed |
| 38.806 | 15.0.0 | Rel-15 | Completed |
| 38.816 | 15.0.0 | Rel-15 | Completed |
| 38.821 | 16.2.0 | Rel-16 | Completed |
| 38.823 | 16.0.0 | Rel-16 | Completed |
| 38.856 | 16.0.0 | Rel-16 | Completed |
| 38.879 | 18.0.0 | Rel-18 | Completed |
| 38.890 | 17.0.0 | Rel-17 | Completed |

The parser classifies reports with major version 0 as `Draft` and others as `Completed` (`01_parse_tr_docs.py`). None of the 12 RAN3 TRs in the [release-specific TR plan](../../../../build/improvement-plans/tr-release-aware-plan.md) were selected for collecting final versions across multiple releases. RAN3 therefore has no registered `02_load_tr_release_specs.py` step or additional release-specific Phase 9 load. It builds standard TR metadata, impact relationships, and section vectors.

If expanding to TRs with versions in several releases, first check which official versions are available. Then add downloading, version-specific parsing, Spec-variant loading, section-vector loading, and validation together. Do not copy the Living TR number list from another WG or assume that all future RAN3 TRs follow the same version conditions.

### Relationships

The recorded counts are from RAN3 Neo4j (port 7689). All 18 `IMPACTS_SPEC` links were attached to release-independent Spec nodes without `specRelease`. The inverse relationships (`IMPACT_OF_TR`, `SPEC_IMPACTED_BY`, and `REFERENCED_BY_TR`) have the same counts as the forward relationships.

| Relationship | Direction | Count |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport to TRImpact | 18 |
| `IMPACTS_SPEC` | TRImpact to Spec | 18 |
| `TARGET_RELEASE` | TechnicalReport to Release | 12 |
| `REFERENCES_TR` | TechnicalReport to TechnicalReport | 2 (38.806 to 38.801 and 38.816 to 38.801) |

`REFERENCES_TR` only connects to TRs cited in the References section that are included in the corpus. The parser's `extract_tr_references` finds them and the loader's `create_references_tr` creates the relationships.

## CQ validation results

Source: `logs/tsg/RAN/formal/RAN3/phase-5/cq_cypher_results.json`, run against RAN3 Neo4j on port 7689.

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — TR research activity | 4 | 4/4 PASS |
| CQ2 — Tracing adoption in TSs | 5 | 5/5 PASS |
| CQ3 — Impact by technology | 3 | 3/3 PASS |
| CQ4 — Research impact by release | 3 | 3/3 PASS |
| CQ5 — References between TRs | 3 | 3/3 PASS |
| **Total** | **18** | **18/18 PASS** |

The validator reports PASS when the result meets the CQ's `expected_min_rows` requirement (two for CQ5-1 and CQ5-2, one for all others) and has no `guard_defects`.

## Design

### TRs and TSs use different classes

A TR records the findings of a Study Item, so it uses TechnicalReport rather than the TS class Spec. The intermediate TRImpact node includes both `impactType` and `impactDescription`. The model also supports `affectedSection`, but the graph has no values for this property because the `impactsSection` column is empty for all 19 CSV rows.

### Work Item links are defined in the design only

The specification defines the TR-to-WorkItem property `relatedToWorkItem`, but neither the RAN3 Phase 5 parser nor its loader creates it. There are no `RELATED_TO_WORK_ITEM` relationships.

## Known limitations

| Item | Details |
|------|---------|
| No Work Item links | See “Work Item links are defined in the design only” above. |
| Manually entered impact mapping | This earlier build took TR-to-TS impact data only from the 19 manually entered CSV rows. |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN3/phase-5/
├── README.md                          # This document
├── step1_tr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Initial design and measurements

scripts/tsg/RAN/formal/RAN3/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # Parse TR documents
│   └── 02_generate_tr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   └── 01_load_tr_ontology.py         # Load Neo4j
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/
└── tr_ontology.jsonld                 # 12 TechnicalReport and 18 TRImpact instances

logs/tsg/RAN/formal/RAN3/phase-5/
├── cq_test_dataset.json               # CQ dataset (18 questions)
└── cq_cypher_results.json             # Cypher CQ results
```

`scripts/common/cq/data-quality/` generates candidate data-quality CQs in `logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.dq_candidates.json`.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-5

# Step-1: Parse TRs and generate JSON-LD
python3 tr-parser/01_parse_tr_docs.py
python3 tr-parser/02_generate_tr_jsonld.py

# Step-2: Load Neo4j (RAN3 Neo4j must be running on port 7689)
python3 neo4j/01_load_tr_ontology.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

## Related documentation

- [Step-1: Parse TRs](step1_tr_parsing.md)
- [Step-2: Load Neo4j](step2_neo4j_loading.md)
- [Step-3: Validate CQs](step3_validation.md)
- [Phase-5 Spec](design-spec/tdoc_ontology_specs(TR).md)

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
