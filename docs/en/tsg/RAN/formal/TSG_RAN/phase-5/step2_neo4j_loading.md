# TSG_RAN Phase 5, Step 2: Load into Neo4j (Bolt 7692)

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-5/step2_neo4j_loading.md)

## Purpose

Load the Step 1 TechnicalReport JSON-LD and the Step 3 TRImpact JSON-LD (see the TR-related TS candidate classification in the phase overview) into the dedicated TSG_RAN Neo4j instance. The `neo4j-tdoc-tsgran` container exposes Bolt on **7692** and HTTP on **7479**. It is separate from the five working-group instances on Bolt ports 7687–7691 and uses persistent named storage.

## Inputs and outputs

| Item | Path or value |
|---|---|
| Input | `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` and `tr_grounded_impact.jsonld` |
| Scripts | `scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/01_load_tr_ontology.py` (TechnicalReport, Release, TARGET_RELEASE), then `02_load_grounded_impact.py` (TRImpact, Spec) |
| Compose | `scripts/tsg/RAN/formal/TSG_RAN/phase-5/neo4j/docker-compose.yml` |
| Connection | `bolt://localhost:7692`, with `NEO4J_USER` (default `neo4j`) and `NEO4J_PASSWORD` from `.env` or the environment |

## Loading results

The following counts came from an earlier run on Neo4j 7692. Use the loader's checks and cross-validation for the current build.

| Label or relationship | Count |
|---|---|
| `TechnicalReport` | 10 |
| `Release` | 7 |
| `TRImpact` | 121 |
| `Spec` | 45 abstract nodes containing only specification numbers, with `isAbstractHub` |
| `TARGET_RELEASE` (TR to Release) | 10 |
| `HAS_TR_IMPACT` and `IMPACT_OF_TR` | 121 each |
| `CANDIDATE_IMPACTS_SPEC` | 121 |
| Other labels | 0, including `Section` |

The 7692 instance has no Phase 1, so the loaders merge `Release` by `releaseName` and `Spec` by `specNumber` without setting `id`. Relationship counts from both loaders are the rows actually matched by MERGE. After loading, `02_load_grounded_impact.py` checks that Neo4j contains the same TRImpact and Spec sets as the input files.

## Cross-check

- The `TechnicalReport` set by `trNumber` contains 38.805, 38.807, 38.811, 38.845, 38.848, 38.882, 38.893, 38.912, 38.913, and 38.914.
- The recorded Phase 9 comparison found exactly the same ten distinct values in the Qdrant `tsgran_tr_sections` collection, with zero symmetric difference. The script is `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py`. Its result is `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json`.

## Infrastructure notes

- Use a persistent Docker named volume instead of a `/tmp` path.
- Confirm the ports in the TSG_RAN entry in `scripts/common/common/axis.py` and the Compose file above. Pass the repository root's `.env` to `docker compose --env-file` on startup.

The 121 recorded candidates are `evidenceStatus=pending` and include an original mapping digest and row locator. The loader checks the complete source projection, records pre-change state for recovery, reconciles its owned relationships in one transaction, then reads back all targets and properties. `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json` records the input digest, pre-change state, and readback.
