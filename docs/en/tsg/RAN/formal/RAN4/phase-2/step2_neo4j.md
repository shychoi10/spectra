# Step-2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-2/step2_neo4j.md)

## Overview

Load the JSON-LD instances (6,369 in the recorded build) into the **Phase 1 RAN4 knowledge graph (Neo4j, port 7690)** to extend it.

## Stages

| Stage | Task | Status |
|-------|------|------|
| 2-1 | Create Resolution nodes. | ✅ Complete |
| 2-2 | Create Table nodes. | ✅ Complete |
| 2-2b | Create Figure and Chart nodes. | See Data Sources below for historical load counts. |
| 2-3 | Create relationships (MADE_AT, RESOLUTION_BELONGS_TO, REFERENCES, HAS_TABLE, CONTAINED_IN). | ✅ Complete |
| 2-4 | Validate 18 CQs using Cypher. | ✅ 18/18 PASS |

## Data Sources

| File | Path | Instance count |
|------|------|-------------|
| Agreements | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/resolutions_agreements.jsonld` | 4,361 |
| Conclusions | `resolutions_conclusions.jsonld` | 98 |
| Working Assumptions | `resolutions_working_assumptions.jsonld` | 4 |
| Tables | `tables.jsonld` | 1,487 |
| Figures | `figures.jsonld` | 403 |
| Charts | `charts.jsonld` | 16 |

## Neo4j Schema Extensions

### New Node Labels

| Label | Properties | Count |
|------|------|-----|
| `Resolution:Agreement` | resolutionId, content, sequence, hasFFS, hasTBD, sessionContext, note | 4,361 |
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, sessionContext, note | 98 |
| `Resolution:WorkingAssumption` | resolutionId, content, sequence, sessionContext, note | 4 |
| `Table` | tableId, caption, tableNumber, filePath, equations (only on the 15 tables with equations) | 1,487 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 403 |
| `Chart` | chartId, caption, chartNumber, filePath | 16 |

`Figure.filePath` points to the primary file relative to the repository root. Additional media parts and drawing XML for the same figure go into the optional `moreFilePaths` string array. Step 1 maps the JSON field `more_file_paths` to JSON-LD `moreFilePaths`. When there are no additional files, Neo4j stores an empty array. Existing `figureId` and primary `filePath` values stay unchanged.

### New Relationships

| Relationship | From | To | Count |
|------|------|-----|-----|
| `MADE_AT` | Resolution | Meeting | 4,463 |
| `RESOLUTION_BELONGS_TO` | Resolution | AgendaItem | 4,463 |
| `REFERENCES` | Resolution | Tdoc | 139 |
| `HAS_TABLE` | Resolution | Table | 180 (JSON-LD `hasTable`, for tables within the decision body blocks) |
| `CONTAINED_IN` | Table | Meeting | 1,487 |
| `CONTAINED_IN` | Figure | Meeting | 403 |
| `CONTAINED_IN` | Chart | Meeting | 16 |
| `HAS_FIGURE` | Resolution | Figure | 73 (63 figures across 24 decisions) |
| `HAS_CHART` | Resolution | Chart | 0 (there are no charts within decision body blocks) |

## Pipeline

```
JSON-LD instances (6,369 = Agreement 4,361 + Conclusion 98 + WA 4 + Table 1,487 + Figure 403 + Chart 16)
        │
        ▼
┌───────────────────────────────────┐
│  1. Create Resolution nodes       │  UNWIND batch (500)
│     - Agreement (4,361)           │
│     - Conclusion (98)             │
│     - WorkingAssumption (4)       │
│                                   │
│  2. Create Table nodes (1,487)    │
│  2b. Create Figure nodes (403)    │
│  2c. Create Chart nodes (16)      │
│                                   │
│  3. Create relationships          │
│     - MADE_AT (4,463)             │
│     - RESOLUTION_BELONGS_TO       │
│     - REFERENCES (139)            │
│     - HAS_TABLE                   │
│     - CONTAINED_IN Table (1,487)  │
│     - CONTAINED_IN Figure (403)   │
│     - CONTAINED_IN Chart (16)     │
│     - HAS_FIGURE and HAS_CHART    │
└───────────────────────────────────┘
        │
        ▼
  Extended Phase 1 RAN4 graph
  (bolt://localhost:7690)
```

## Scripts

| Script | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py` | Loads JSON-LD into Neo4j. |

### How to Run

```bash
# Confirm the RAN4 Neo4j container is running.
docker ps | grep neo4j-tdoc-ran4

# Run the loader.
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py
```

## Phase 1 Dependencies

### Matching Meeting.id

To connect a Resolution to a Meeting, use `MATCH` to find the existing Phase 1 Meeting whose `id` matches the JSON-LD `madeAt` value. The loader does not create a Meeting if a match is missing. It records the miss. The `CONTAINED_IN` relationship from Table, Figure, or Chart uses the same `id` match with `containedIn`.

- `madeAt` = `tdoc:meeting/RAN4_100` → `MADE_AT` → Meeting `{id: "tdoc:meeting/RAN4_100"}`

### Normalizing bis Meeting Names

Use the same `Bis` to `bis` normalization as Phase 1.

- `RAN4#78bis` (normalize 78Bis in the filename to lowercase)
- `RAN4#98bis` (already lowercase)
- `RAN4#101-bis` (hyphenated form)

## Cleanup on Reruns

The `cleanup_stale_nodes` function removes stale nodes on reruns.

- Run `DETACH DELETE` for existing Agreement, Conclusion, WorkingAssumption, Table, Figure, and Chart nodes whose IDs are absent from the JSON-LD.

On reruns, the `reclaim_stale_edges` function also deletes **relationships** no longer declared in JSON-LD. Node cleanup checks only IDs that disappear from the input. Decision IDs such as `AGR-112-7.2-001` use the agenda item and sequence number. If a parser update adds or omits a decision, the same ID may then refer to a different decision. The loader overwrites the node text, but `MERGE` alone would leave relationships such as `REFERENCES` from the previous decision in place.

- Every relationship this loader `MERGE`s receives the current run's marker (`_run`).
- After writing all relationships, the loader deletes the relationships with a different marker for every (start label, relationship type) pair in `OWNED_EDGES`. The cleanup does not duplicate the logic that decides which relationships to create.
- Relationship cleanup runs before orphaned backfill AgendaItem cleanup. An AgendaItem may only become an orphan after stale relationships are removed.
- With no arguments, the loader reads all JSON-LD files, so one run sees all declared data. A new call that loads only part of the data would violate that assumption.
- This loader owns `MADE_AT`, `RESOLUTION_BELONGS_TO`, `REFERENCES`, `HAS_TABLE`, `HAS_FIGURE`, and `HAS_CHART` from Resolution, and `CONTAINED_IN` from Table, Figure, and Chart.

## Related Documents

- [Phase 2 overview](README.md)
- [Step 1: Report parsing](step1_parsing.md)
- [Step 3: CQ validation](step3_validation.md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-09 | Completed the first Neo4j loader run. |
| 2026-04-09 | Created 3,373 nodes and 12,430 relationships. |
