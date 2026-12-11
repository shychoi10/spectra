# Step 2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-5/step2_neo4j_loading.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

Load the RAN2 TR ontology JSON-LD (`ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld`) into RAN2 Neo4j (`bolt://localhost:7688`). The loader creates TechnicalReport and TRImpact nodes associated with Phase 1 Spec and Release nodes. All nodes and relationships use `MERGE`, so rerunning does not multiply them.

## Stages

| Stage | Operation | Script |
|-------|------|------|
| 2-1 | Create indexes | `01_load_tr_ontology.py` |
| 2-2 | TechnicalReport nodes | `01_load_tr_ontology.py` |
| 2-3 | TRImpact nodes | `01_load_tr_ontology.py` |
| 2-4 | Create relationships | `01_load_tr_ontology.py` |
| 2-5 | Release-specific TR Spec nodes (38.822) | `02_load_tr_release_specs.py` |

## Load order

| Order | Operation | Details |
|------|------|------|
| 1 | Indexes | RANGE indexes on `TechnicalReport.trNumber` and `TRImpact.trImpactId`, not uniqueness constraints |
| 2 | TechnicalReport nodes | `MERGE` by `trNumber` (eight nodes), setting trTitle, trVersion, trStatus, scope, and conclusions |
| 3 | TRImpact nodes | `MERGE` by `trImpactId` (14 nodes), setting impactType, impactDescription, and affectedSection |
| 4 | HAS_TR_IMPACT and IMPACT_OF_TR | TechnicalReport ↔ TRImpact (14 each) |
| 5 | IMPACTS_SPEC and SPEC_IMPACTED_BY | TRImpact ↔ specification hub (14 each) |
| 6 | TARGET_RELEASE | TechnicalReport → Release (eight edges) |
| 7 | REFERENCES_TR and REFERENCED_BY_TR | TechnicalReport ↔ TechnicalReport (zero edges). Self-links are excluded |

### TRImpact

A TRImpact node represents the type of effect a TR had on a given TS. The recorded KG's `impactType` values were ten ExtendSection and four NewTS. Its input CSV had no affected clause numbers, so `affectedSection` was empty.

```cypher
MERGE (imp:TRImpact {trImpactId: $trImpactId})
SET imp.impactType = $impactType,
    imp.impactDescription = $impactDescription,
    imp.affectedSection = $affectedSection
```

### Spec and Release keys

- `IMPACTS_SPEC` targets the specification hub (Spec without `specRelease`). Phase 3 creates release-specific Specs with the same specNumber, so using only the number would attach edges to release-specific nodes as well. Only when the hub is absent, the loader creates it using the Phase 1 `id` format such as `tdoc:spec/38_300`.
- `TARGET_RELEASE` finds Release using the Phase 1 `id` format such as `tdoc:release/Rel_19`, or creates it with that `id` if absent. A value outside the `Rel-NN` format does not create a link.

## Relationships

These counts come from an earlier RAN2 build.

| Relationship | Direction | Count |
|------|------|-----|
| `HAS_TR_IMPACT` | TR → TRImpact | 14 |
| `IMPACT_OF_TR` | TRImpact → TR | 14 |
| `IMPACTS_SPEC` | TRImpact → Spec | 14 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 14 |
| `TARGET_RELEASE` | TR → Release | 8 |
| `REFERENCES_TR` | TR → TR | 0 |
| `REFERENCED_BY_TR` | TR → TR | 0 |

All 14 `IMPACTS_SPEC` edges point to specification hubs. None targets a release-specific Spec node.

`REFERENCES_TR` is zero because the References sections found in all eight RAN2 TRs cited no TR present in this corpus. This was checked with `extract_tr_references` from `01_parse_tr_docs.py`. The loader does not create TR-to-Work Item relationships.

## Affected specifications

All six target Specs already existed as Phase 1 specification hubs, so the loader created no new Specs.

| Spec | Specification hub `id` | IMPACTS_SPEC |
|------|------|------|
| 36.323 | `tdoc:spec/36_323` | 1 |
| 36.331 | `tdoc:spec/36_331` | 2 |
| 38.300 | `tdoc:spec/38_300` | 5 |
| 38.306 | `tdoc:spec/38_306` | 1 |
| 38.321 | `tdoc:spec/38_321` | 2 |
| 38.331 | `tdoc:spec/38_331` | 3 |

## Load results

This phase added 22 nodes (eight TechnicalReport and 14 TRImpact) and 64 relationships, the total of the relationship table. See “Release-specific TR nodes” in the [overview](README.md) for the five release-specific TR Spec nodes and their relationships.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/01_load_tr_ontology.py
python3 scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/02_load_tr_release_specs.py
```

## Change history

| Date | Change |
|------|----------|
| 2026-04-02 | Initial load (eight TRs and 14 TRImpact nodes) |
| 2026-04-02 | Cross-reference validation (zero dynamically created Specs) |
