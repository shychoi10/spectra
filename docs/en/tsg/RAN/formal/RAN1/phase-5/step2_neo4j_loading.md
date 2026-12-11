# Step 2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-5/step2_neo4j_loading.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

`neo4j/01_load_tr_ontology.py` loads the Step 1 JSON-LD into RAN1 Neo4j (`bolt://localhost:7687`). It reads `technical_reports.jsonld` and `tr_impacts.jsonld` under `ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/`. The optional `spec_section_dynamic.jsonld` exists only when the generator creates dynamic Specs. TR-to-Work Item links use the manually prepared `ontology/input/tsg/RAN/formal/TR/RAN1/tr_workitem_mapping.csv`.

## Load order

Create the nodes before adding relationships that reference them.

| Order | Operation | Implementation |
|------|---------|------|
| 1 | Indexes | RANGE indexes with `IF NOT EXISTS` on `TechnicalReport.trNumber` and `TRImpact.trImpactId`. These are not uniqueness constraints |
| 2 | TechnicalReport | `MERGE` by `trNumber`. Set trTitle, trVersion, trStatus, scope, conclusions, studyItemRpNumber, and workItemRpNumber. Leave empty values as null |
| 3 | TRImpact | `MERGE` by `trImpactId`. Set impactType, affectedSection, and impactDescription |
| 4 | Dynamic Spec | Create a Spec from `spec_section_dynamic.jsonld` only when no specification hub (Spec without `specRelease`) exists for that number. Use the Phase 1 `id` format such as `tdoc:spec/38_291` and set `_dynamicCreated` and `_createdBy='Phase-5'`. Warn and skip entries other than Spec |
| 5 | Release | `MERGE` TR targetRelease values in `Rel-NN` format using the Phase 1 `id` form, for example `tdoc:release/Rel_18` |
| 6 | HAS_TR_IMPACT and IMPACT_OF_TR | TechnicalReport ↔ TRImpact |
| 7 | IMPACTS_SPEC and SPEC_IMPACTED_BY | TRImpact ↔ specification hub. No edge is added if the hub is absent |
| 8 | IMPACTS_SECTION and SECTION_IMPACTED_BY | TRImpact ↔ Section, matched by `sectionId` |
| 9 | TARGET_RELEASE | TechnicalReport → Release, located by the `id` from step 5 |
| 10 | RELATED_TO_WORK_ITEM and HAS_RELATED_TR | TechnicalReport ↔ WorkItem, matched by `workItemCode` from the CSV. A missing CSV gives exit code 1. Unmatched rows are reported as diagnostics |
| 11 | REFERENCES_TR and REFERENCED_BY_TR | TechnicalReport ↔ TechnicalReport. Self-citations do not create links |

Nodes and relationships are created with `MERGE`, so rerunning does not multiply them. The node count includes rows that matched existing nodes and rows that created new ones. The relationship count is the number of rows matched by each relationship `MERGE`. The loader prints the results rather than writing a file.

`IMPACTS_SPEC` targets a specification hub because Phase 3 creates multiple release-specific Spec nodes sharing the same specNumber. Matching on specNumber alone would attach edges to those nodes as well.

## Load results

The counts below were recorded from RAN1 Neo4j.

| Item | Count |
|------|-----|
| TechnicalReport | 26 |
| TRImpact | 29 (13 ExtendSection, 15 NewSection, one NewTS) |
| HAS_TR_IMPACT and IMPACT_OF_TR | 29 each |
| IMPACTS_SPEC and SPEC_IMPACTED_BY | 29 each (five target specification hubs, all with `id`) |
| IMPACTS_SECTION and SECTION_IMPACTED_BY | 21 each |
| TARGET_RELEASE | 26 |
| RELATED_TO_WORK_ITEM and HAS_RELATED_TR | 26 each (25 WorkItems) |
| REFERENCES_TR and REFERENCED_BY_TR | 25 each (zero self-references) |
| Dynamic Spec | 0 |
| Total relationships | 286 across 11 types |

- Nine TRs had no TRImpact. The CSV marked eight as NoChange (38.760-1, 38.802, 38.808, 38.812, 38.858, 38.859, 38.900, and 38.901), and had no row for 38.857.
- The TARGET_RELEASE breakdown was one Rel-14, one Rel-15, seven Rel-16, five Rel-17, six Rel-18, two Rel-19, and four Rel-20. Every target Release had an `id`.
- There were 25 WorkItems because 38.900 and 38.901 both linked to `FS_6GHz_CH_model`.
- Five TRs had no conclusions, two had no studyItemRpNumber, and 25 had no workItemRpNumber.

Eight TRImpact nodes had no `IMPACTS_SECTION` edge. They describe one new TS (38.769 to 38.291) and seven new sections not yet present (38.889 §16 × 3, 38.875 §8.9, 38.869 §17, 38.765 §18, and 38.867 §19). The 21 links all pointed to a Rel-19 Section with IDs such as `38.213-Rel-19-16`.

The loader relates manually recorded clause numbers to sections by number, not by topic. For example, the historical 38.889-to-38.213 §16 mapping targets “UE procedures for sidelink.” See “Generation results” in [Step 1](step1_tr_parsing.md) for more examples and the cause.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-5/neo4j/01_load_tr_ontology.py
```

The connection address comes from `NEO4J_URI` (default `bolt://localhost:7687`), the user from `NEO4J_USER` (default `neo4j`), and the password from `.env` at the repository root.

`neo4j/02_load_tr_release_specs.py` separately loads release-specific Spec nodes for TRs updated across multiple releases. See “Release-specific nodes for TRs updated across multiple releases” in the [overview](README.md).

## Related documentation

- [Overview](README.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs(TR).md)
- [Step 1: TR Parsing and JSON-LD Generation](step1_tr_parsing.md)
- [Step 3: CQ Validation](step3_validation.md)
