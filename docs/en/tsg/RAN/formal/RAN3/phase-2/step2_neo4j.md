# Step-2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-2/step2_neo4j.md)

## Overview

Load 3,257 JSON-LD instances into the **Phase-1 RAN3 knowledge graph in Neo4j** (default port 7689).

## Stages

| Stage | Work | Status |
|-------|------|--------|
| 2-1 | Create Resolution nodes | Complete |
| 2-2 | **Create moderator Summary nodes** | Complete (RAN3 only) |
| 2-3 | Create Table nodes | Complete |
| 2-3b | Create Figure nodes | Complete |
| 2-4 | Create relationships (MADE_AT, PRESENTED_AT, RESOLUTION_BELONGS_TO, BELONGS_TO, REFERENCES, HAS_TABLE, CONTAINED_IN, **MODERATED_BY**) | Complete, including `HAS_FIGURE` and Figure `CONTAINED_IN` |
| 2-5 | Run 22 CQ Cypher checks | 22/22 passed |

## Inputs

| File | Path | Instances |
|------|------|-----------|
| Agreements | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/resolutions_agreements.jsonld` | 2,028 |
| Conclusions | `resolutions_conclusions.jsonld` | 537 |
| Working assumptions | `resolutions_working_assumptions.jsonld` | 357 |
| **Summaries** | **`summaries.jsonld`** | **309** |
| Tables | `tables.jsonld` | 24 |
| Figures | `figures.jsonld` | 2 |

## Neo4j schema extensions

### New node labels

| Label | Properties | Count |
|-------|------------|-------|
| `Resolution:Agreement` | resolutionId, content, sequence, hasFFS, hasTBD, sessionContext, note | 2,028 |
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, sessionContext, note | 537 |
| `Resolution:WorkingAssumption` | resolutionId, content, sequence, sessionContext, note | 357 |
| **`Tdoc:Summary`** | **summaryId, summaryType** | **309** |
| `Table` | tableId, caption, tableNumber, filePath | 24 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 2 (both are uncaptioned, with no `caption` or `figureNumber`) |

`Figure.filePath` stores the primary file's repo-relative path. Additional media parts and drawing XML are stored as a list of strings on `moreFilePaths`. Step-1 JSON `more_file_paths` becomes JSON-LD `moreFilePaths`. Neo4j stores an empty list when there are no additional files. The existing `figureId` and primary `filePath` remain unchanged.

### New relationships

| Relationship | Start | End | Count |
|--------------|-------|-----|-------|
| `MADE_AT` | Resolution | Meeting | 2,922 |
| `PRESENTED_AT` | Summary | Meeting | 309 |
| `RESOLUTION_BELONGS_TO` | Resolution | AgendaItem | 2,922 |
| `BELONGS_TO` | Summary | AgendaItem | 309 |
| `REFERENCES` | Resolution | Tdoc | 329 |
| `HAS_TABLE` | Resolution | Table | 13 (JSON-LD `hasTable`, tables within the decision's body block range) |
| `CONTAINED_IN` | Table | Meeting | 24 (14 meetings) |
| `HAS_FIGURE` | Resolution | Figure | 1 (JSON-LD `hasFigure`, figures within the decision's body block range, `AGR-126-12.3-001` → `FIG-126-001`) |
| `CONTAINED_IN` | Figure | Meeting | 2 (2 meetings) |
| **`MODERATED_BY`** | **Summary** | **Company** | **261** |

## Pipeline

```
JSON-LD instances (3,257)
        │
        ▼
┌──────────────────────────────────┐
│ 1. Create Resolution nodes       │  UNWIND batches of 500
│    - Agreement (2,028)           │
│    - Conclusion (537)            │
│    - WorkingAssumption (357)     │
│                                  │
│ 2. Create Summary nodes (309)    │  RAN3 only
│                                  │
│ 3. Create Table nodes (24)       │
│    Create Figure nodes (2)       │
│                                  │
│ 4. Create relationships          │
│    - MADE_AT (2,922)             │
│    - PRESENTED_AT (309)          │
│    - RESOLUTION_BELONGS_TO       │
│    - BELONGS_TO (309)            │
│    - REFERENCES (329)           │
│    - HAS_TABLE (13)              │
│    - HAS_FIGURE (1)              │
│    - CONTAINED_IN (26)           │
│    - MODERATED_BY (261)          │  RAN3 only
└──────────────────────────────────┘
        │
        ▼
  Extended Phase-1 RAN3 knowledge graph
  (bolt://localhost:7689)
```

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py` | JSON-LD to Neo4j loader |

### Running the loader

```bash
# Check the RAN3 Neo4j container
docker ps | grep neo4j-tdoc-ran3

# Run the loader
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py
```

## Links to Phase 1

### Meeting matching

Match JSON-LD `madeAt` (Resolution), `presentedAt` (Summary), and `containedIn` (Table and Figure) directly against the Phase-1 Meeting's `id` with `MATCH (m:Meeting {id: ...})`. The loader does not create Meeting nodes, so a missing match yields no edge.

- `AGR-124-8.1-001` → `MADE_AT` → Meeting `{id: "tdoc:meeting/RAN3_124"}`

### Normalizing bis meeting identifiers

Use the same variants as Phase 1.

- Lowercase examples: `RAN3#91bis`, `RAN3#95bis`.
- Other variants: `RAN3#114bis-e`, `RAN3#121-bis`.

### Company matching

Summary-to-Company edges (`MODERATED_BY`) link only to Phase-1 Company nodes. This loader does not create companies.

- `canonical_company_reference(..., allow_joint=True)` looks up declared aliases and converts them to Phase-1 company URIs. Process joint moderators' URI lists company by company.
- Create the edge only when exactly one `Company.id` matches the normalized URI.
- Read the `matched`, `miss`, `ambiguous`, and `no_summary` counts under `[MODERATED_BY]`.

## Cleanup on rerun

`cleanup_stale_nodes` removes nodes omitted by the current JSON-LD.

- It uses DETACH DELETE for existing Resolution, Summary, Table, and Figure nodes no longer present.

`reclaim_stale_edges` also removes **relationships** absent from the current JSON-LD. Node cleanup sees only identifiers that disappear. A decision identifier such as `AGR-112-7.2-001` comes from its agenda and sequence. If the parser finds one more or fewer decisions, the same identifier may refer to a different decision. The node is updated, but a `MERGE` would otherwise keep obsolete `REFERENCES` or `MODERATED_BY` edges.

- On each `MERGE`, this loader attaches the current run marker (`_run`) to its relationship.
- After attaching all edges, delete edges under the source-label/relationship pairs in `OWNED_EDGES` with a different marker. No independent matching rule duplicates the decision to create an edge.
- Run edge cleanup before removing orphaned backfill AgendaItems, since some become orphaned only after old edges are removed.
- The no-argument loader loads the complete JSON-LD declaration. A future partial-load entry point must revisit this assumption.
- Owned edges are Resolution → `MADE_AT`, `RESOLUTION_BELONGS_TO`, `REFERENCES`, `HAS_TABLE`, `HAS_FIGURE`; Table and Figure → `CONTAINED_IN`; and Summary → `PRESENTED_AT`, `BELONGS_TO`, `MODERATED_BY`. Remove old Summary `MADE_AT` and `RESOLUTION_BELONGS_TO` edges as well.

## Related documents

- [Phase-2 overview](README.md)
- [Step-1: Report parsing](step1_parsing.md)
- [Step-3: CQ validation](step3_validation.md)

## Revision history

| Date | Change |
|------|--------|
| 2026-04-06 | Completed the first Neo4j load. |
| 2026-04-06 | Created 2,147 nodes and 9,896 relationships. |
