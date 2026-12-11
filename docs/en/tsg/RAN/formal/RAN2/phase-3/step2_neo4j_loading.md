# Step 2 — Neo4j loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-3/step2_neo4j_loading.md)

The current release-aware loader uses `MERGE` with `(specNumber, specRelease)`.

## Overview

Load the Phase 3 JSON-LD for 14 RAN2 TS documents into Neo4j. The loader creates sections, tables, and figures and connects their hierarchy and cross-references to the Phase 1 Spec nodes.

## Recorded release-aware reload

Stage 4 parsed, generated, and validated the release-aware data without modifying Neo4j. The recorded reload then replaced the existing Section and Spec nodes with abstract Spec hubs and release-keyed Spec and Section nodes. The reloaded graph contained 14,420 release-keyed sections and no legacy sections, 131 Spec hubs, 59 release-keyed Specs, and 59 `IN_RELEASE_OF` edges. All six gates and all 49 CQs passed. The pre-migration snapshot was `ran2-neo4j-PRE-release-aware-2026-06-10.tar.gz`. The latest-only column records the graph before the operation replaced its data.

| Item | Latest-only (before the reload) | Release-aware (after the reload) |
|------|---------------------------------|----------------------------------|
| `sectionId` | `38.331-5.3.5.1` | `38.331-Rel-15-5.3.5.1` |
| Spec nodes | One per specification (latest only) | One per specification and release, with `specInRelease`, `specRelease`, and `specVersion` |
| `MERGE` key | `sectionId` or `specNumber` | Release-keyed `sectionId` or `(specNumber, release)` |
| Indexes | `sectionId`, `tableId`, `figureId` | Same indexes. The IDs already include the release. |
| Section count | 3,835 | 14,420 (final per-release totals in Spec Appendix A.1.3) |

> Before reloading, the operator took a snapshot and updated `01_load_ts_structure.py` to read release-aware JSON-LD from `instances/phase-3/RAN2/release-aware/` and to use the compound Spec key `(specNumber, release)` for `MERGE`.

## Stage

| Stage | Work | Recorded result |
|-------|------|-----------------|
| 2-1 | Create indexes | Complete |
| 2-2 | Load Section, TSTable, and TSFigure nodes | Complete |
| 2-3 | Create hierarchy relationships | Complete |
| 2-4 | Create cross-reference relationships | Complete |
| 2-5 | Extend Spec nodes with `hasSection` | Complete |

## Loading order (Spec §9.2)

| Order | Work | Details |
|-------|------|---------|
| 1 | Create indexes | `sectionId`, `tableId`, `figureId` |
| 2 | Load Section nodes | Include `belongsToSpec` |
| 3 | Link the hierarchy | `parentSection`, `hasSubSection` |
| 4 | Load TSTable and TSFigure nodes | `tableInSection`, `figureInSection` |
| 5 | Load cross-references | `referencesSection`, `referencedBySection` |
| 6 | Extend Spec nodes | Use `hasSection` to link a Spec to its top-level sections |

## Nodes

These counts were recorded after the release-aware reload and subsequent reparsing.

| Node | Count | Properties |
|------|-------|------------|
| Section | 14,420 | `sectionId`, `sectionNumber`, `sectionTitle`, `level`, `isVoid` |
| TSTable | 900 | `tableId`, `tableNumber`, `tableCaption` |
| TSFigure | 1,969 | `figureId`, `figureNumber`, `figureCaption` |

## Relationships

The table lists the graph relationship types and their ontology properties in parentheses.

| Relationship | Direction | Count |
|--------------|-----------|-------|
| `BELONGS_TO_SPEC` (`belongsToSpec`) | Section to Spec | 14,420 |
| `HAS_SECTION` (`hasSection`) | Spec to Section (level 1) | 623 |
| `PARENT_SECTION` (`parentSection`) | Section to its parent | 13,797 |
| `HAS_SUB_SECTION` (`hasSubSection`) | Section to its child | 13,797 |
| `CONTAINS_TABLE` (`containsTable`) | Section to TSTable | 900 |
| `TABLE_IN_SECTION` (`tableInSection`) | TSTable to Section | 900 |
| `CONTAINS_FIGURE` (`containsFigure`) | Section to TSFigure | 1,969 |
| `FIGURE_IN_SECTION` (`figureInSection`) | TSFigure to Section | 1,969 |
| `REFERENCES_SECTION` (`referencesSection`) | Section to referenced Section | 4,471 |
| `REFERENCED_BY_SECTION` (`referencedBySection`) | Referenced Section to its source Section | 4,471 |
| `REFERENCES_SPEC` (`referencesSpec`) | Section to Spec by specification number | 2,539 |

### RAN2 relationship totals

| Relationship | RAN2 |
|--------------|------|
| Section hierarchy | **13,797** |
| Cross-references | **4,471** |
| `hasSection` | **623** |
| Table relationships | 900 |
| Figure relationships | **1,969** |
| Spec references | 2,539 |

## Runtime environment

| Item | Value |
|------|-------|
| Neo4j | 5.26.0 + APOC |
| Bolt port | 7688 (extends the Phase 1 database) |
| Batch size | 500 nodes or relationships |

## Design decisions

### Batch transactions

The loader writes up to 500 nodes or relationships per transaction.

### Two-pass loading

The loader creates nodes before relationships so both endpoints are available, including for cycles.

### Spec nodes

The loader keeps the Phase 1 Spec hubs independent of release and creates or updates a Spec node for each `(specNumber, specRelease)` pair. Each release-keyed Spec links to its hub with `IN_RELEASE_OF` and to its top-level sections with `HAS_SECTION`.

### Relationship directions

The following relationship pairs can be followed in either direction.

- `parentSection` and `hasSubSection`
- `containsTable` and `tableInSection`
- `containsFigure` and `figureInSection`
- `referencesSection` and `referencedBySection`

### Indexes

The loader creates indexes on `sectionId`, `tableId`, and `figureId` before loading to speed up `MATCH` queries.

### Reconcile the graph with the input

`MERGE` does not remove records that are absent from the input. For example, a `REFERENCES_SECTION` edge from an incorrect citation may survive after the parser stops emitting that citation. The same applies to sections that are no longer in the input. Before loading, `reconcile_structure()` in `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` aligns the graph with the input.

- **Scope.** Section, TSTable, and TSFigure nodes whose IDs start with `{spec}-Rel-` for a specification in the input, and Section nodes linked via `BELONGS_TO_SPEC` to its release-keyed Spec nodes.
- **Edges owned by this loader.** The loader removes all in-scope structural edges of the types in `OWNED_REL_TYPES` and recreates them from the input.
- **Nodes absent from the input.** The loader deletes them only when there are no edges owned by another stage. It reports the IDs and count of retained nodes, for example when a CR's `MODIFIES_SECTION`, an email's `ANCHORS`, or `definedInSection` still points there. To revisit those nodes, rerun the stage that owns the edge and then rerun this loader.
- Edges created by other stages stay in the graph.

`--dry-run` reports how many edges would be removed and how many nodes are absent from the input without writing to Neo4j. The edge count should match the sum by owned relationship type.

## Loader

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-3/neo4j/01_load_ts_structure.py` | Load the TS structure into Neo4j |

## Run

```bash
# Load the TS structure into Neo4j.
# Preview the number of edges to remove and nodes outside the input without writing.
python scripts/tsg/RAN/formal/RAN2/phase-3/neo4j/01_load_ts_structure.py --dry-run
python scripts/tsg/RAN/formal/RAN2/phase-3/neo4j/01_load_ts_structure.py
```

## Related documentation

- [Phase 3 overview](README.md)
- [Step 1 — TS parsing](step1_ts_parsing.md)
- [Step 3 — CQ validation](step3_validation.md)
- [TS structure ontology build guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Loaded 3,834 sections, 254 tables, and 545 figures. |
| 2026-03-31 | Created bidirectional links for 1,114 cross-references. |
| 2026-03-31 | Extended the Phase 1 Spec nodes with 179 `hasSection` edges. |
| 2026-06-10 | Documented the release-aware reload design with a compound Spec key and release-keyed `sectionId`. At that point the destructive reload was deferred to Stage 5 or later and counts still described the latest-only graph. |
| 2026-10-14 | Updated the node and relationship tables after reparsing and reloading. The table now identifies each Neo4j relationship type. Removed the cumulative counts that included data from other phases. |
| 2026-10-17 | Corrected cross-document citation parsing with `ts_citation` (see [Step 1](step1_ts_parsing.md), cross-references). After reparsing and reloading, `REFERENCES_SECTION` increased from 3,799 to 4,471 and `REFERENCES_SPEC` from 1,868 to 2,539. Sections, tables, figures, and hierarchy stayed the same across 60 structure files. Section edges to other TS documents increased from 260 to 532. CQ validation passed 49/49. |
