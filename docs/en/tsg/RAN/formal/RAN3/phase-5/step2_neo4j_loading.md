# Step 2: Load Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-5/step2_neo4j_loading.md)

> The [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) governs current generation, load and claim decisions. This page preserves build counts, earlier generation and linking procedures, and saved CQ outcomes with their original inputs and criteria. Apply the shared contract to interpret current claim status and links to causal targets. Earlier CQ outcomes do not replace evidence adjudication or a current rerun.

## Overview

Load the RAN3 TR ontology JSON-LD into Neo4j. Create TechnicalReport and TRImpact nodes and link them to existing Phase 1 Spec and Release nodes.

## Stages

| Stage | Task |
|-------|------|
| 2-1 | Create indexes |
| 2-2 | MERGE TechnicalReport nodes |
| 2-3 | MERGE TRImpact nodes |
| 2-4 | Create relationships |
| 2-5 | Print load counts |

## RAN3 Neo4j configuration

- Port: **7689**
- `bolt://localhost:7689`

## Load order (Spec S7)

Create all nodes and relationships with MERGE to avoid duplicates on reruns.

| Order | Task | Details |
|------:|------|---------|
| 1 | Create indexes | Regular, non-unique indexes on `TechnicalReport.trNumber` and `TRImpact.trImpactId` |
| 2 | TechnicalReport nodes | MERGE on `trNumber` (12). SET trTitle, trVersion, trStatus, scope and conclusions. |
| 3 | TRImpact nodes | MERGE on `trImpactId` (18). SET impactType, impactDescription and affectedSection. |
| 4 | HAS_TR_IMPACT and IMPACT_OF_TR | TechnicalReport ↔ TRImpact (18 per direction) |
| 5 | IMPACTS_SPEC and SPEC_IMPACTED_BY | TRImpact ↔ Spec (18 per direction) |
| 6 | TARGET_RELEASE | TechnicalReport to Release (12) |
| 7 | REFERENCES_TR and REFERENCED_BY_TR | TechnicalReport ↔ TechnicalReport (two per direction). Self-links are excluded. |

### Reification with TRImpact

TRImpact represents a TR's impact on a TS as an intermediate node with `impactType` (NewTS or ExtendSection) and `impactDescription`. A CSV row marked NoChange does not produce a TRImpact node. The graph does not contain `affectedSection` here because every `impactsSection` field in the CSV is empty.

```cypher
MERGE (imp:TRImpact {trImpactId: $trImpactId})
SET imp.impactType = $impactType,
    imp.impactDescription = $impactDescription,
    imp.affectedSection = $affectedSection
```

### Spec and Release links

- **IMPACTS_SPEC.** Link only to the release-neutral Spec node, which has no `specRelease`. Phase 3 creates release-specific nodes for the same spec number, so matching the number alone could link to them too. If the hub is missing, create it with the same ID pattern as Phase 1 (`tdoc:spec/{number}`). All eight target Specs already existed in the recorded load.
- **TARGET_RELEASE.** MERGE the Release with the Phase 1 ID pattern `tdoc:release/Rel_NN`. Record a warning and leave the node unlinked if the value is not in the form `Rel-NN`.

## Nodes

| Node | Operation | Count | Properties |
|------|-----------|------:|------------|
| TechnicalReport | MERGE | 12 | trNumber, trTitle, trVersion, trStatus, scope, conclusions (10 nodes only) |
| TRImpact | MERGE | 18 | trImpactId, impactType, impactDescription |

## Relationships

Counts were measured on RAN3 Neo4j.

| Relationship | Description | Direction | Count |
|--------------|-------------|-----------|------:|
| `HAS_TR_IMPACT` | TR to TRImpact | Forward | 18 |
| `IMPACT_OF_TR` | TRImpact to TR | Reverse | 18 |
| `IMPACTS_SPEC` | TRImpact to Spec | Forward | 18 |
| `SPEC_IMPACTED_BY` | Spec to TRImpact | Reverse | 18 |
| `TARGET_RELEASE` | TR to Release | Forward | 12 |
| `REFERENCES_TR` | TR to TR | Forward | 2 |
| `REFERENCED_BY_TR` | TR to TR | Reverse | 2 |

The 18 `IMPACTS_SPEC` relationships point to 38.401 (6), 38.410 (1), 38.413 (2), 38.420 (1), 38.423 (3), 38.455 (1), 38.470 (1) and 38.473 (3). All are Spec nodes without `specRelease`. The `TARGET_RELEASE` distribution is Rel-14 (1), Rel-15 (2), Rel-16 (3), Rel-17 (1), Rel-18 (1), Rel-19 (2) and Rel-20 (2).

### Two REFERENCES_TR edges and no Work Item links

- The 12 TRs' References sections cite two reports within the corpus: 38.806 to 38.801 and 38.816 to 38.801. `extract_tr_references` in `01_parse_tr_docs.py` extracts referencesTR and `create_references_tr` in `01_load_tr_ontology.py` loads them.
- The parser extracts RP numbers as `studyItemRpNumber` and `workItemRpNumber`. This loader does not create `RELATED_TO_WORK_ITEM` edges.

## Load results

| Item | Count |
|------|------:|
| TechnicalReport nodes | 12 |
| TRImpact nodes | 18 |
| HAS_TR_IMPACT and IMPACT_OF_TR | 18 and 18 |
| IMPACTS_SPEC and SPEC_IMPACTED_BY | 18 and 18 |
| TARGET_RELEASE | 12 |
| REFERENCES_TR and REFERENCED_BY_TR | 2 and 2 |
| New Spec nodes | 0 |
| **Total nodes** | **30** |
| **Total relationships** | **88** |

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-5/neo4j/01_load_tr_ontology.py` | Load the TR ontology into Neo4j |

## Run

```bash
python scripts/tsg/RAN/formal/RAN3/phase-5/neo4j/01_load_tr_ontology.py
```

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Initial load completed (12 TR and 18 TRImpact nodes). |
| 2026-04-06 | Cross-reference check recorded zero dynamically created links in the initial run. |
