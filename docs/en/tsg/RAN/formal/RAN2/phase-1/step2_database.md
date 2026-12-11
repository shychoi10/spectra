# Step 2. Build the RAN2 database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-1/step2_database.md)

## Overview

Load the RAN2 TDoc ontology instances from Step 1 into Neo4j and validate 25 competency questions (CQs) with Cypher.

## Stages

| Stage | Task | Output | Status |
|-------|------|--------|--------|
| 2-1. Load Neo4j | APOC and direct Cypher | See the main counts in the Phase 1 overview | Complete |
| 2-2. Validate 25 CQs with Cypher | Run the 25-question dataset | 25 PASS, 0 NO_DATA, 0 FAIL | Complete |

---

## Stage 2-1. Load Neo4j

### Environment

| Item | Value |
|------|-------|
| Neo4j | 5.26.0 + APOC |
| Container | `neo4j-tdoc-ran2` |
| HTTP port | 7475 |
| Bolt port | 7688 |
| Heap | 2–4 GB |

### Results

Before the first write, the loader checks `companies.jsonld` IDs in a read session. It requires a nonempty list of unique and present IDs, each a nonempty string. It removes orphan Company nodes only after recording their properties and relationships using the shared atomic file writer. Errors or interruptions during record publication, including the flush and file replacement, stop the operation before deletion.

The counts below came from the RAN2 Neo4j graph. Phases 2 through 5 and the Phase 10/11 incremental updates add to the same database, so these are not Phase 1-only totals. See the Phase 1 overview for JSON-LD totals.

| Item | Count |
|------|-------|
| Nodes | 305,431 |
| Relationships | 1,690,690 |

### Phase 1 nodes by label

| Label | Count |
|-------|-------|
| Tdoc | 124,292 |
| AgendaItem | 9,195 |
| Contact | 1,817 |
| WorkItem | 779 |
| Company | 279 |
| WorkingGroup | 142 |
| Spec | 192 |
| Meeting | 61 |
| Release | 15 |

The Tdoc count is 21 higher than JSON-LD. Each additional node is absent from JSON-LD and marked `_createdBy = 'phase-6-backfill'`. `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` removed nodes whose numbers ended with a period or the invisible U+200E character. It also removed the other-WG ID `R1-1810002`, a copy of a RAN1 document placed under RAN2 #103. `scripts/common/data-integrity/check_tdoc_number_issuer.py` detects a recurrence. The remaining 21 IDs are already canonical under the numbering rules enforced by `scripts/common/data-integrity/check_kg_tdoc_identity.py`.

### Phase 1 relationships by type

| Relationship | Count | Notes |
|--------------|-------|-------|
| SUBMITTED_BY | 165,838 | |
| PRESENTED_AT | 124,292 | One per Tdoc |
| BELONGS_TO | 124,271 | Absent from the 21 Tdocs outside JSON-LD |
| HAS_CONTACT | 124,271 | Absent from the 21 Tdocs outside JSON-LD |
| RELATED_TO | 110,434 | |
| TARGET_RELEASE | 105,781 | |
| MODIFIES | 35,952 | |
| IS_REVISION_OF | 21,492 | |
| REVISED_TO | 21,492 | |
| SENT_TO | 12,150 | |
| CC_TO | 6,857 | |
| ORIGINATED_FROM | 4,653 | |
| REPLY_TO | 2,248 | |
| REPLY_IN | 2,248 | |
| ORIGINAL_LS | 3 | |

### Multi-value relationships

The RAN2 loader supports multiple `revisedTo` and `replyTo` relationships using `CASE WHEN ... IS :: LIST<ANY>` and `UNWIND`.

| Relationship | TDocs with multiple values |
|--------------|----------------------------|
| REVISED_TO | 367 |
| REPLY_TO | 66 |

### Required relationship checks

| Relationship | Missing | Reason |
|--------------|---------|--------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 21 | The 21 Tdocs absent from JSON-LD |
| HAS_CONTACT | 21 | The 21 Tdocs absent from JSON-LD |
| MODIFIES (CR) | 1 | Preliminary CR `R2-161663` has an empty Spec cell |

---

## Stage 2-2. Validate 25 CQs with Cypher

The validator executes in a read session and sends returned rows to the shared CQ guard to evaluate the declared `nonzero_columns` and `nonnull_columns` constraints. It closes the driver even if a query fails or is interrupted and publishes the completed result JSON using the shared atomic writer.

### Validation results

| Outcome | Count |
|---------|-------|
| PASS | 25 |
| NO_DATA | 0 |
| FAIL | 0 |

> The earlier entry “24 PASS and 1 NO_DATA (CQ4-3)” predates a CQ correction. The recorded run with dataset hash `c48dee911442ec9d` measured 25 PASS. Check `logs/tsg/RAN/formal/RAN2/phase-1/cq_cypher_results.json` for your run's result.

**Recorded average query time.** Within a few hundred milliseconds for this Phase 1 run.

### CQ dataset

- Path: `logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json`.
- It contains 25 CQs and uses test values based on RAN2 data.

### Results by CQ category

Categories match the dataset's `category` values exactly.

| Category | CQs | Count | Result |
|----------|-----|-------|--------|
| `CQ1_Tdoc기본검색` | CQ1-1 to CQ1-9 | 9 | 9/9 PASS |
| `CQ2_Tdoc관계추적` | CQ2-1 to CQ2-7 | 7 | 7/7 PASS |
| `CQ3_회사분석` | CQ3-1 to CQ3-6 | 6 | 6/6 PASS |
| `CQ4_회의히스토리` | CQ4-1 to CQ4-3 | 3 | 3/3 PASS |

---

## Environment setup

### Docker Compose

This excerpt comes from `scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/docker-compose.yml`.

```yaml
services:
  neo4j-ran2:
    image: neo4j:5.26.0
    container_name: neo4j-tdoc-ran2
    ports:
      - "7475:7474"   # HTTP
      - "7688:7687"   # Bolt
    environment:
      - NEO4J_PLUGINS=["apoc"]
      - NEO4J_server_memory_heap_max__size=4G
    volumes:
      - neo4j-data-ran2:/data
      - neo4j-logs-ran2:/logs
      - ../../../../../../../ontology/output/tsg/RAN/formal/instances/phase-1/RAN2:/import/output/instances/phase-1/RAN2:ro
```

## Run the loader

```bash
# Start the container
cd scripts/tsg/RAN/formal/RAN2/phase-1/neo4j
docker compose --env-file ../../../../../../../.env up -d

# Load from neo4j/ after the cd. The loader finds the repository root itself.
python3 01_load_kg.py

# Stop the container
docker compose --env-file ../../../../../../../.env down -t 60
```

## File layout

```
scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/
├── docker-compose.yml          # Neo4j environment (ports 7475/7688)
└── 01_load_kg.py               # Cypher loader

logs/tsg/RAN/formal/RAN2/phase-1/
├── cq_test_dataset.json        # Dataset with 25 CQs
└── cq_cypher_results.json      # Cypher validation results for Stage 2-2
```

---

## Related documents

- [Phase 1 overview](README.md)
- [Step 1. Build the ontology](step1_ontology.md)
