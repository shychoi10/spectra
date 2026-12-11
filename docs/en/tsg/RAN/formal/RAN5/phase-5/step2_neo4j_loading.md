# Step 2: Load into Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-5/step2_neo4j_loading.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

`neo4j/01_load_tr_ontology.py` loads `tr_documents.json` and `tr_impacts.json` into RAN5's Neo4j instance (7691). It consumes the parser JSON directly. The separate script `neo4j/02_load_tr_release_specs.py` loads release-specific TR Spec nodes, as described under “Release-Specific TR Spec Nodes” in the [README](README.md).

## Loading Order

| Order | Item | Operation |
|-------|------|-----------|
| 1 | Indexes | Create RANGE indexes on `TechnicalReport.trNumber` and `TRImpact.trImpactId`, without uniqueness constraints. |
| 2 | TechnicalReport | MERGE by `trNumber` and SET `trVersion`, `trTitle`, `trStatus`, `scope`, `conclusions`, `studyItemRpNumber`, and `workItemRpNumber`. |
| 3 | TRImpact | MERGE by `trImpactId` and SET `impactType`, `impactDescription`, and `affectedSection` (from `impactsSection` in the parsed JSON). |
| 4 | `HAS_TR_IMPACT` and `IMPACT_OF_TR` | MERGE both directions for each TRImpact. |
| 5 | `IMPACTS_SPEC` and `SPEC_IMPACTED_BY` | Link TRImpact nodes with an `impactsSpec` (excluding one NoChange row). Target the Spec hub with no `specRelease` value. If the hub is missing, create it using the Phase 1 ID format (`tdoc:spec/{number with periods replaced by underscores}`). |
| 6 | `TARGET_RELEASE` | Link only if `targetRelease` matches `Rel-NN`. MERGE the Release under its Phase 1 ID (`tdoc:release/Rel_NN`). |
| 7 | `REFERENCES_TR` and `REFERENCED_BY_TR` | MERGE both directions for each `referencesTR` value, skipping self-references. |
| 8 | Check output | Print the node and relationship counts without writing them to a file. |

The loader uses `MERGE` throughout, so a rerun does not add duplicate nodes or relationships. Phase 3 creates release-specific Spec nodes with shared specification numbers. Matching only on `specNumber` in Step 5 would attach impacts to every release-specific node, so it targets the hub.

## Loading Results

The counts below came from RAN5's Neo4j instance (7691).

| Item | Count |
|------|-------|
| TechnicalReport | 3 |
| TRImpact | 9 (8 ExtendSection, 1 NoChange) |
| `HAS_TR_IMPACT` and `IMPACT_OF_TR` | 9 each |
| `IMPACTS_SPEC` and `SPEC_IMPACTED_BY` | 8 each (all 6 Spec hubs have an `id`) |
| `TARGET_RELEASE` | 3 (2 for Rel-19 and 1 for Rel-18, both Releases have an `id`) |
| `REFERENCES_TR` and `REFERENCED_BY_TR` | 0 each |

The loader leaves unset properties off nodes. Reports 38.903 and 38.905 have no `conclusions`. None of the three reports have `studyItemRpNumber` or `workItemRpNumber`. All nine TRImpact nodes lack `affectedSection`.

## Run the Loader

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/neo4j/01_load_tr_ontology.py
```

By default, the script resolves its address through the WG registry (`axis.bolt_uri("RAN5")`, normally `bolt://localhost:7691`). When Phase 11 sets `SPECTRA_UPDATE_WG=RAN5` for a child process updating that WG, it uses `NEO4J_URI` instead. The username comes from `NEO4J_USER` (default `neo4j`) and the password from the repository root `.env` or the process environment.

## Related Documents

- [Phase 5 Overview](README.md)
- [Step 1: Parse TRs](step1_tr_parsing.md)
- [Step 3: Validate the CQs](step3_validation.md)
