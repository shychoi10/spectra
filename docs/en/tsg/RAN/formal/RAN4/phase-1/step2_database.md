# Step 2: Load the Database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-1/step2_database.md)

## Overview

Load the RAN4 Phase 1 JSON-LD instances built in Step 1 into Neo4j.

## Environment

| Setting | Value |
|---------|-------|
| Neo4j | 5.26.0 + APOC |
| Container | `neo4j-tdoc-ran4` |
| HTTP port | 7477 |
| Bolt port | 7690 (`bolt://localhost:7690`) |
| Authentication | User `neo4j` with `NEO4J_PASSWORD` from the repository root `.env` |
| Data volume | `neo4j-ran4_neo4j-ran4-data` (Compose name `neo4j-ran4-data`) |

The configuration is defined in `scripts/tsg/RAN/formal/RAN4/phase-1/neo4j/docker-compose.yml`. The configuration uses Neo4j's default heap settings.

## Load Procedure

`neo4j/01_load_kg.py` loads nine JSON-LD files with Cypher `MERGE`. It uses `apoc.load.json` to read the output directory mounted read-only in the container (`JSONLD_BASE`). The node labels are `Tdoc`, `Meeting`, `AgendaItem`, `WorkItem`, `Contact`, `Spec`, `Company`, `WorkingGroup`, and `Release`. JSON-LD instances with `@type` of `tdoc:CR` or `tdoc:LS` also get the corresponding label, `CR` or `LS`.

## Loading Results

The counts below are from a snapshot recorded during an earlier RAN4 Neo4j review. The same database also contains data loaded by Phases 2–5 and incremental updates from Phases 10 and 11. See [Step 1](step1_ontology.md) and “Key Counts” in the README for the Phase 1 JSON-LD counts.

| Metric | Count |
|--------|-------|
| Nodes | 507,705 |
| Relationships | 3,129,918 |

### Phase 1 Node Counts by Label

| Label | Count | Notes |
|-------|-------|-------|
| Tdoc | 174,742 | 174,739 in JSON-LD |
| AgendaItem | 20,693 | 20,680 in JSON-LD |
| Contact | 887 | |
| WorkItem | 1,284 | |
| Company | 302 | 301 in JSON-LD |
| WorkingGroup | 262 | |
| Spec | 501 | 334 in JSON-LD |
| Meeting | 61 | |
| Release | 14 | |

The graph contained three more Tdoc nodes than the JSON-LD. Their `_createdBy` is `phase-6-backfill` because the old Phase 6 job created TDoc nodes for documents already in the vector database but absent from the knowledge graph (R4-168898, R4-2107370, and R4-2203353). The job is no longer included in the repository. See pattern A in the [orphan detection guide](../../../../build/process/orphan_detection_guide.md). The `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` script removed four duplicate nodes that had noncanonical numbers alongside canonical ones: `R4‑2114488` with a U+2011 hyphen, `R4-1913478.`, `R4-2103133x`, and `R4-166772` followed by the title. The `scripts/common/data-integrity/check_kg_tdoc_identity.py` check looks for any recurrence. Four other `phase-4-backfill` nodes use the `CR` label without `Tdoc` (R4-1801044, R4-1801083, R4-1808635, and R4-1809527). Later loads also account for the other labels with more nodes than Phase 1 JSON-LD.

Of the 302 `Company` nodes, `UE RF` (`tdoc:company/UE_RF`) is absent from the JSON-LD.

### Phase 1 Relationship Counts by Type

| Relationship type | Count | Notes |
|-------------------|-------|-------|
| SUBMITTED_BY | 222,574 | |
| PRESENTED_AT | 174,742 | One per Tdoc |
| BELONGS_TO | 174,726 | |
| HAS_CONTACT | 172,435 | |
| RELATED_TO | 134,952 | |
| TARGET_RELEASE | 124,822 | |
| MODIFIES | 76,504 | |
| IS_REVISION_OF | 23,377 | |
| REVISED_TO | 23,377 | |
| SENT_TO | 6,230 | |
| CC_TO | 2,307 | |
| ORIGINATED_FROM | 1,215 | |
| REPLY_TO | 536 | |
| REPLY_IN | 536 | |
| ORIGINAL_LS | 9 | |

### Multivalued Relationships

The loader handles multiple values for `revisedTo` and `replyTo` with `CASE WHEN ... IS :: LIST<ANY>` and `UNWIND`.

| Relationship | TDocs with multiple targets |
|--------------|-----------------------------|
| REVISED_TO | 31 |
| REPLY_TO | 10 |

### Required Relationship Checks

| Relationship | Missing | Explanation |
|--------------|---------|-------------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 16 | 13 TDocs without an agenda item in JSON-LD and three Tdoc nodes absent from JSON-LD. |
| HAS_CONTACT | 2,307 | 2,304 TDocs without `hasContact` in JSON-LD and three Tdoc nodes absent from JSON-LD. |
| MODIFIES (CR) | 1,402 | 901 CRs without `modifies` in JSON-LD (504 CR, 347 pCR, and 50 draftCR) and 501 TDocs of type `other` that the Phase 4 loader labeled CR with `ensure_cr_labels`. |

The design specification permits `0..*` for `modifies`, so a CR with an empty Spec field can have no relationship.

## Run the Loader

```bash
# Start Neo4j
cd scripts/tsg/RAN/formal/RAN4/phase-1/neo4j && docker compose --env-file ../../../../../../../.env up -d

# Load the graph from neo4j/. The loader locates the repository root.
python3 01_load_kg.py
```

## CQ Validation

Run CQ validation in Step 3. See [Step 3: Query Interface](step3_query-interface.md) for the recorded results.
