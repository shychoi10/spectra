# Step 2: Load into Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-5/step2_neo4j_loading.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

Load the JSON-LD instances into RAN4's Neo4j instance (`bolt://localhost:7690`).

## Script

`scripts/tsg/RAN/formal/RAN4/phase-5/neo4j/01_load_tr_ontology.py`

## Loading Results

| Item | Count |
|------|-------|
| TechnicalReport nodes | 100 |
| TRImpact nodes | 68 |
| HAS_TR_IMPACT | 68 |
| IMPACT_OF_TR | 68 |
| IMPACTS_SPEC | 68 |
| SPEC_IMPACTED_BY | 68 |
| TARGET_RELEASE | 100 |
| REFERENCES_TR | 30 |
| REFERENCED_BY_TR | 30 |

As in RAN1, the loader creates the inverse relationships (`IMPACT_OF_TR`, `SPEC_IMPACTED_BY`, and `REFERENCED_BY_TR`) in the same Cypher operations as the forward relationships. The nodes and edges use `MERGE`, so rerunning does not increase the counts.

The JSON-LD contains 33 report references. The `WHERE src <> tgt` check excludes three self-references (38.755, 38.860, and 38.892). The reported counts come from the rows matched by the `MERGE` operations, leaving 30 references.

## Indexes

| Index | Purpose |
|-------|---------|
| TechnicalReport.trNumber | MERGE key with a RANGE index and no uniqueness constraint |
| TRImpact.trImpactId | MERGE key with a RANGE index and no uniqueness constraint |

## Relationship Cypher

```cypher
-- HAS_TR_IMPACT
MATCH (tr:TechnicalReport {trNumber: $trNumber})
MATCH (imp:TRImpact {trImpactId: $impactId})
MERGE (tr)-[:HAS_TR_IMPACT]->(imp)
MERGE (imp)-[:IMPACT_OF_TR]->(tr)

-- IMPACTS_SPEC (MERGE the Spec hub with the same id as in Phase 1)
MERGE (s:Spec {id: $specId})
SET s.specNumber = $specNumber
WITH s
MATCH (imp:TRImpact {trImpactId: $impactId})
MERGE (imp)-[:IMPACTS_SPEC]->(s)
MERGE (s)-[:SPEC_IMPACTED_BY]->(imp)

-- TARGET_RELEASE (MERGE the Release with the same id as in Phase 1. Link only values that match Rel-NN.)
MERGE (r:Release {id: $releaseId})
ON CREATE SET r.releaseName = $releaseName
WITH r
MATCH (tr:TechnicalReport {trNumber: $trNumber})
MERGE (tr)-[:TARGET_RELEASE]->(r)

-- REFERENCES_TR
MATCH (src:TechnicalReport {trNumber: $srcNumber})
MATCH (tgt:TechnicalReport {trNumber: $tgtNumber})
WHERE src <> tgt
MERGE (src)-[:REFERENCES_TR]->(tgt)
MERGE (tgt)-[:REFERENCED_BY_TR]->(src)
```

## Validation Results

The counts below came from RAN4's Neo4j instance.

| Item | Count |
|------|-------|
| TRs without a TRImpact (only NoChange) | 37 |
| TRs with a TRImpact | 63 |
| TRs without TARGET_RELEASE | 0 |

These two reports illustrate the uncommon version codes described under `trVersion` and `targetRelease` in Step 1.

| TR | Main file | trVersion | Release | Source |
|----|-----------|-----------|---------|--------|
| 38.817-02 | `38817-02-fc0.docx` | 15.12.0 | Rel-15 | In the filename code `fc0`, the minor version decodes to 12 using digits 0–9 and letters a–z. The cover has the same version. |
| 38.763 | `R4-2520725 Skeleton of 3GPP TR 38.763.docx` | 0.0.1 | Rel-20 | The filename has no code. The cover shows “V0.0.1” and “(Release 20)”. |
