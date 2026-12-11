# Step 2: Build the database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-1/step2_database.md)

## Overview

Load the RAN3 Phase 1 JSON-LD instances from Step 1 into Neo4j.

## Environment

| Setting | Value |
|---------|-------|
| Neo4j | 5.26.0 + APOC |
| Container | `neo4j-tdoc-ran3` |
| HTTP port | 7476 |
| Bolt port | 7689 (`bolt://localhost:7689`) |
| Heap memory | 2–4 GB |

The authoritative configuration is `scripts/tsg/RAN/formal/RAN3/phase-1/neo4j/docker-compose.yml`.

## Load results

These counts are from the RAN3 Neo4j instance. The same instance contains data from Phases 2–5 and incremental loads from Phases 10 and 11. See [step1_ontology.md](step1_ontology.md) and the README's key figures section for Phase 1 JSON-LD counts.

| Metric | Count |
|--------|------:|
| Nodes | 152,221 |
| Relationships | 791,453 |

### Phase 1 node counts by label

| Label | Count | Notes |
|-------|------:|-------|
| Tdoc | 60,877 | 60,568 numbered nodes and 309 unnumbered Summary nodes |
| AgendaItem | 4,223 | 4,200 in JSON-LD |
| Contact | 425 | |
| WorkItem | 570 | |
| Company | 188 | |
| WorkingGroup | 242 | |
| Spec | 255 | 129 in JSON-LD |
| Meeting | 60 | |
| Release | 14 | 13 in JSON-LD |

The 60,568 numbered Tdoc nodes include two more than the 60,566 JSON-LD instances. These two nodes (`R3-172034` and `R3-172035`) have `_createdBy` set to `phase-6-backfill`. Another 24 `phase-4-backfill` nodes have the `CR` label only. Later phases also account for other labels with counts above the JSON-LD totals.

### Phase 1 relationship counts by type

| Type | Count | Notes |
|------|------:|-------|
| SUBMITTED_BY | 114,596 | |
| PRESENTED_AT | 60,568 | One per numbered Tdoc, none on the `phase-4-backfill` CR nodes |
| BELONGS_TO | 60,566 | Absent on the two Tdoc nodes missing from JSON-LD |
| HAS_CONTACT | 54,747 | |
| RELATED_TO | 52,767 | |
| TARGET_RELEASE | 51,035 | |
| MODIFIES | 23,993 | |
| IS_REVISION_OF | 15,543 | |
| REVISED_TO | 15,543 | |
| SENT_TO | 7,128 | |
| CC_TO | 4,651 | |
| ORIGINATED_FROM | 2,039 | |
| REPLY_TO | 1,138 | |
| REPLY_IN | 1,138 | |
| ORIGINAL_LS | 1 | |

### Multi-valued relationships

The loader accepts multiple values for `revisedTo` and `replyTo` using `CASE WHEN ... IS :: LIST<ANY>` and `UNWIND`.

| Relationship | TDocs with more than one |
|--------------|-------------------------:|
| REVISED_TO | 138 |
| REPLY_TO | 49 |

### Required relationship checks

| Relationship | Missing | Reason |
|--------------|--------:|--------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 2 | Two Tdoc nodes absent from JSON-LD |
| HAS_CONTACT | 5,821 | 5,808 TDocs without `hasContact` in JSON-LD, 11 TDocs whose only targets are missing Contact nodes, and two Tdoc nodes absent from JSON-LD |
| MODIFIES (CR) | 35 | 35 pCRs with an empty Spec column |

The design specification defines `modifies` as 0..*, so a pCR with a blank Spec column may have no such edge.

## Run

```bash
# Start Neo4j
cd scripts/tsg/RAN/formal/RAN3/phase-1/neo4j && docker compose --env-file ../../../../../../../.env up -d

# Load the graph from the neo4j/ directory. The loader resolves the repository root.
python3 01_load_kg.py
```

## CQ validation

Step 3 validates RAN3 CQs. The results and category breakdown are recorded in the validation results section of [step3_query-interface.md](step3_query-interface.md).
