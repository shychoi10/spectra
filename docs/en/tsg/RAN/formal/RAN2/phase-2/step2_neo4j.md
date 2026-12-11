# Step 2 — Neo4j loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-2/step2_neo4j.md)

## Overview

Load the JSON-LD into Neo4j and link it with the Phase 1 graph. Load Resolution, Figure, and Table nodes into the RAN2 database at `bolt://localhost:7688` in the recorded environment.

## Stage

| Stage | Work | Recorded status |
|-------|------|-----------------|
| 2-1 | Load Resolution nodes | Complete |
| 2-2 | Load Table nodes | Complete |
| 2-3 | Create relationships | Complete |
| 2-4 | Load Figure nodes and their `HAS_FIGURE` and `CONTAINED_IN` relationships | Complete |

## Nodes

| Node | Count |
|------|-------|
| Resolution (total) | 5,371 |
| Agreement | 5,026 |
| Conclusion | 23 |
| WorkingAssumption | 322 |
| Table | 57 |
| Figure | 71 |

### Resolution properties (Spec §3.1)

| Property | Type | Meaning |
|----------|------|---------|
| `resolutionId` | String | Unique identifier, for example `AGR-117-8.11-001` |
| `content` | String | Searchable decision body with `[EQUATION]` markers |
| `contentWithEquations` | String | Decision body for answers. Stores inline LaTeX for OMML equations or readable equation OLE text. Set only when the decision includes an equation. |
| `sequence` | Integer | Position within the agenda item |
| `sessionContext` | String | Session information |
| `note` | String | Additional notes |
| `hasFFS` / `hasTBD` | Boolean | FFS and TBD flags on Agreement text. The generator emits neither field for WorkingAssumption, so the loader defaults to `false`. |
| `hasConsensus` | Boolean | Whether a Conclusion recorded consensus |

### Table properties

| Property | Type | Meaning |
|----------|------|---------|
| `tableId` | String | Unique identifier |
| `caption` | String | Caption, when the JSON-LD supplies it |
| `tableNumber` | String | Table number, when present in JSON-LD (11 of 57 in the recorded load) |
| `filePath` | String | Table file path relative to the repository root |
| `equations` | List[String] | List of LaTeX expressions in table cells, retained only for tables with equations. Meeting 117-e has two such tables, with 10 and eight equations. |

> Node and edge counts do not detect a missing `equations` property. Check the equation counts in JSON-LD against the `Table.equations` counts in Neo4j. In the recorded load, both had two tables with 18 equations total.

### Figure properties

| Property | Type | Meaning |
|----------|------|---------|
| `figureId` | String | Unique identifier (`FIG-{meeting}-{seq}`) |
| `caption` | String | Figure caption, for figures with a `Figure N:` caption |
| `filePath` | String | Primary file path relative to the repository root |
| `moreFilePaths` | List[String] | Paths for additional media parts or drawing XML for the same figure. Empty if none. |
| `figureNumber` | String | Source figure number, for example `Figure 2` |

The Step 1 JSON field `more_file_paths` becomes `moreFilePaths` in JSON-LD. Store the extra paths on the same Figure node and retain its `figureId` and primary `filePath`.

## Relationships

| Relationship | Direction | Count | Details |
|--------------|-----------|------:|---------|
| `RESOLUTION_BELONGS_TO` | Resolution to AgendaItem | 5,356 | Assigns the decision to its agenda item using the meeting and agenda number. The 15 UNKNOWN resolutions are omitted. |
| `MADE_AT` | Resolution to Meeting | 5,371 | Links to the meeting where the decision was recorded. No decision is linked to two or more meetings. |
| `REFERENCES` | Resolution to TDoc | 1,023 | Of the 1,024 JSON-LD `references`, one was omitted because R2-1801646 was not in Phase 1. |
| `CONTAINED_IN` | Table to Meeting | 57 | Meeting whose report contains the table. |
| `CONTAINED_IN` | Figure to Meeting | 71 | Meeting whose report contains the figure (19 meetings). |
| `HAS_FIGURE` | Resolution to Figure | 15 | `hasFigure` links figures in the same meeting if they occur within the decision body blocks, as described in `step1_parsing.md`. Fifteen figures link to seven decisions and 56 of the 71 figures are outside decision bodies. |
| `HAS_TABLE` | Resolution to Table | 5 | `hasTable` links tables from the same meeting within the decision body blocks. The remaining tables are outside those blocks. |

### Interpreting `MADE_AT` counts

The `madeAt` value in JSON-LD uses the Phase 1 `Meeting.id` format, including any `-e` suffix. The loader matches that value directly. Each decision links to one meeting. If the meeting is absent from Phase 1, the loader does not create it. The query uses `MATCH (m:Meeting {id: ...})`. A reference to a meeting outside Phase 1 therefore has no `MADE_AT` link.

### Relationships outside this load

The load excludes relationship types with no applicable data or too few records to define a meaningful category.

| Relationship | Reason |
|--------------|--------|
| `PRESENTED_AT` (Summary) | RAN2 does not use Summary or SessionNotes classes here. |
| `MODERATED_BY` | No structured Moderator records. |
| `CHAIRED_BY` | No structured ad-hoc Chair records. |
| `HAS_CHART` | Charts are out of scope. |

### RAN2 counts

| Item | RAN2 |
|------|------|
| Resolution (total) | 5,371 |
| Agreement | 5,026 |
| Conclusion | 23 |
| WorkingAssumption | 322 |
| Table | 57 |
| Figure | 71 |
| REFERENCES | 1,023 |
| MADE_AT | 5,371 |

## Recorded runtime environment

This table describes the earlier RAN2 setup. For a new installation, use the Python version and database settings in the installation guide.

| Item | Value |
|------|-------|
| Neo4j | 5.26.0 + APOC |
| Container | `neo4j-tdoc-ran2` |
| Bolt port | 7688 (extends the Phase 1 database) |
| HTTP port | 7475 |
| Python | 3.11 or later in the recorded setup; current bootstrap targets Python 3.10 |
| Neo4j Python Driver | 5.x |

## Load order

```text
Phase 1 database: Meeting, AgendaItem, TDoc, Company, Spec, CR, WorkItem, Release
  ├─ [2-1] Resolution nodes: Agreement, Conclusion, WorkingAssumption
  │        ├─ MADE_AT to Meeting via the exact Meeting.id
  │        ├─ RESOLUTION_BELONGS_TO to AgendaItem via agendaNumber and meetingNumber
  │        └─ REFERENCES to TDoc via tdocNumber
  ├─ [2-2] Table nodes
  │        └─ CONTAINED_IN to Meeting via the exact Meeting.id
  └─ [2-4] Figure nodes
           ├─ CONTAINED_IN to Meeting via the exact Meeting.id
           └─ Incoming HAS_FIGURE from Resolution via JSON-LD hasFigure
```

## Loader

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py` | Load Resolution, Figure, and Table nodes and edges. | 1 |

## Run

```bash
# Load Resolution, Table, and Figure nodes and their links.
python scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py
```

## Design decisions

### `content` and `contentWithEquations` (Spec §3.1)

As in RAN1, use `content` with `[EQUATION]` markers for search and `contentWithEquations` with rendered equations for answering. See the [Step 1 parsing guide](step1_parsing.md) for the decision IDs and repeated material with equations. `decision_extractor` leaves `contentWithEquations` unset when it is identical to `content`.

> Keep this property even when few decisions contain equations so answer generation can use the extracted expressions rather than only markers.

### Extending the Phase 1 database

This load extends the RAN2 Phase 1 database at `bolt://localhost:7688`. It reuses Phase 1 Meeting, AgendaItem, and TDoc nodes and does not create another database.

### Meeting ID format

Meeting references in JSON-LD use the same format as Phase 1 `Meeting.id`. They require no conversion.

```text
JSON-LD: madeAt = "tdoc:meeting/RAN2_117" → Neo4j: MATCH (m:Meeting {id: "tdoc:meeting/RAN2_117"})
```

Match bis and electronic meetings by their exact IDs too, for example `tdoc:meeting/RAN2_101bis-e`.

### UNKNOWN agenda items

Store `agendaNumber = 'UNKNOWN'` when a final report's agenda number cannot be parsed. CQ aggregations filter out UNKNOWN using `WHERE ai.agendaNumber <> 'UNKNOWN'`.

<a id="재적재-시-옛-노드--간선-회수"></a>
### Removing stale nodes and relationships on reload

`cleanup_stale_nodes` uses `DETACH DELETE` on nodes absent from JSON-LD for the relevant labels.

`reclaim_stale_edges` also removes edges the new JSON-LD no longer declares. Node cleanup only detects vanished IDs. Because a decision ID combines its agenda and sequence, an extra or missing decision can result in the same ID pointing to a different decision. The loader then updates the node, but `MERGE` alone does not remove the previous `REFERENCES` or other edges.

- Each relationship this loader creates or matches with `MERGE` gets the current run's `_run` marker.
- After loading, remove edges with a different marker for the source labels and relationship types in `OWNED_EDGES`. This avoids maintaining separate sets of creation and cleanup rules.
- Remove the old edges before cleaning up orphaned backfilled AgendaItem nodes.
- A run of the loader without arguments reads the entire JSON-LD input. Treating a partial input as the complete declaration would violate that assumption.
- The loader owns Resolution `MADE_AT`, `RESOLUTION_BELONGS_TO`, `REFERENCES`, `HAS_FIGURE`, and `HAS_TABLE`; and Figure and Table `CONTAINED_IN`.

## Phase 2 counts

RAN2 Neo4j also contains nodes and edges from Phase 3 and later. A database-wide count cannot reconstruct the combined Phase 1 and Phase 2 counts. These figures count the labels and relationship types loaded in Phase 2.

| Item | Count |
|------|-------|
| Nodes (5,371 Resolution, 57 Table, 71 Figure) | 5,499 |

### Phase 2 relationships

| Relationship | Count |
|--------------|------:|
| REFERENCES | 1,023 |
| MADE_AT | 5,371 |
| CONTAINED_IN (57 Table and 71 Figure) | 128 |
| HAS_TABLE | 5 |
| HAS_FIGURE | 15 |
| **Subtotal** | **6,542** |

> The 5,356 `RESOLUTION_BELONGS_TO` edges link to existing Phase 1 AgendaItem nodes, so the table counts them separately.

## Related documentation

- [Phase 2 overview](README.md)
- [Step 1 — Report parsing](step1_parsing.md)
- [Step 3 — CQ validation](step3_validation.md)

## Bug-fix history

### Missing Conclusions in the earlier parse (2026-03-31)

`decision_extractor.py` set `in_annex = True` at the first annex and then skipped later paragraphs. For early RAN2 meetings (#93 through #95bis), many Conclusions and Agreements came after the annex heading in the post-meeting email sections.

The recorded comparison found 163 missing Conclusions out of 171 (only eight had been extracted) plus 14 Agreements and six Working Assumptions. At the time, the parser was changed to keep finding Resolution keywords after `in_annex` and skip just the heading. See Step 1 for the current in-scope annex rule.

| Item | Before (as recorded) | After (as recorded) |
|------|----------------------|---------------------|
| Agreement | 3,413 | 3,413 (+14) |
| Conclusion | **8** | **171 (+163)** |
| WorkingAssumption | 183 | 189 (+6) |
| Resolution total | 3,773 | 3,773 (+183) |

The historical report's displayed totals and deltas do not reconcile. Use the current graph counts above instead.

### No `REFERENCES` relationships (2026-03-31)

The earlier `01_load_decisions.py` used `WHERE $tdocNum IN t.tdocNumber`. Since `tdocNumber` is scalar, the loader now uses the exact property match `MATCH (t:Tdoc {tdocNumber: $tdocNum})`.

| Item | Before | After |
|------|--------|-------|
| REFERENCES | 0 | 12,503 |

### Duplicate `RESOLUTION_BELONGS_TO` edges (2026-03-31)

An agenda-only match with `MERGE (ai:AgendaItem {agendaNumber: 'UNKNOWN'})` linked UNKNOWN resolutions to all meetings' UNKNOWN nodes (24 nodes times the number of affected resolutions). Skip `RESOLUTION_BELONGS_TO` for a decision whose `agendaNumber` is `'UNKNOWN'`.

### Missing bis meetings on `MADE_AT` (2026-03-31)

The recorded Phase 1 build had no `RAN2#101bis` or `RAN2#131bis` nodes because its TDoc lists lacked those meetings. At the time, the loader switched from `MATCH` to `MERGE` to create missing meetings. The current `01_load_decisions.py` uses only `MATCH (m:Meeting {id: ...})` and does not create meeting nodes.

| Item | Before | After |
|------|--------|-------|
| Missing MADE_AT edges | 121 | 0 |

### Abbreviated specification numbers (Phase 3, 2026-03-31)

Phase 1 stored abbreviations for 38.300 and 38.340 as `38.3` and `38.34`. The previous Phase 3 loader could not match the expanded numbers and added mappings from 38.300 to 38.3 and from 38.340 to 38.34.

## Initial load observations

### UNKNOWN agenda items (31.4% in the initial load)

The first load could not extract the agenda item for 1,183 resolutions from multiple meetings. The team attributed this to table-of-contents-to-heading matching and did not create `RESOLUTION_BELONGS_TO` edges for those resolutions.

The CQ queries used `WHERE ai.agendaNumber <> 'UNKNOWN'`. See the [overview](README.md#recorded-counts) for the counts and reasons after the parser and annex scope changes.

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Ran the first load (3,773 resolutions and 138 tables). |
| 2026-03-31 | Fixed the `tdocNumber` match, increasing REFERENCES from zero to 12,503 in the recorded run. |
| 2026-03-31 | Addressed the historical bis meeting gap by switching from MATCH to MERGE. |
| 2026-03-31 | Stopped duplicate RESOLUTION_BELONGS_TO edges by skipping UNKNOWN items. |
| 2026-03-31 | Changed the historic annex handling and increased Conclusions from eight to 171. |
| 2026-03-31 | Recorded the Appendix A counts (3,413/171/189/138). |
