# Step 2 — Neo4j loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-3/step2_neo4j_loading.md)

The release-aware loader uses `MERGE` with `(specNumber, specRelease)` and links each Spec to the sections for that release. The comparison and change log distinguish this design from the previous latest-only graph.

## Overview

Load the Phase 3 JSON-LD for eight RAN1 Technical Specifications (TS) into Neo4j. The loader creates sections, tables, and figures and connects their hierarchy and cross-references to the Phase 1 Spec nodes.

## Recorded release-aware reload

The recorded reload replaced the previous latest-only Section and Spec nodes with abstract Spec hubs and release-keyed Spec and Section nodes. Its input was `instances/phase-3/RAN1/release-aware/`. At reload there were 3,949 release-keyed sections and no legacy sections, 83 Spec hubs, 36 release-keyed Specs, and 36 `IN_RELEASE_OF` edges. All five gates and all 53 CQs passed. The pre-migration snapshot was `ran1-neo4j-PRE-release-aware-2026-06-10.tar.gz`. This operation replaced existing graph data. The latest-only column records the previous graph.

| Item | Latest-only (before the reload) | Release-aware (after the reload) |
|------|---------------------------------|----------------------------------|
| `sectionId` | `38.214-5.1.3.2` | `38.214-Rel-15-5.1.3.2` includes the release |
| Spec nodes | One per specification (8) | One per specification and release (36), with `specInRelease` and `specRelease` |
| `MERGE` key | `sectionId` independent of release | `sectionId` includes the release, separating different versions |
| Indexes | `sectionId`, `tableId`, `figureId` | Same indexes. The IDs already include the release. |
| Section count | 1,003 | 3,949 |
| TSTable / TSFigure | 680 / 13 | 2,376 / 50 |

> RAN1 applies integrity checks R1–R5. R6 checks same-release targets for `referencesSpec`, a property the RAN1 generator does not emit.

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

These counts were recorded after the release-aware reload and parse. For a local run, compare the input with its load log.

| Node | Count | Properties |
|------|-------|------------|
| Section | 3,949 | `sectionId`, `sectionNumber`, `sectionTitle`, `level`, `isVoid` |
| TSTable | 2,376 | `tableId`, `tableNumber`, `tableCaption` |
| TSFigure | 50 | `figureId`, `figureNumber`, `figureCaption` |

## Relationships

The table lists the graph relationship types and their ontology properties in parentheses.

| Relationship | Direction | Count |
|--------------|-----------|-------|
| `BELONGS_TO_SPEC` (`belongsToSpec`) | Section to Spec | 3,949 |
| `HAS_SECTION` (`hasSection`) | Spec to Section (level 1) | 346 |
| `PARENT_SECTION` (`parentSection`) | Section to its parent | 3,603 |
| `HAS_SUB_SECTION` (`hasSubSection`) | Section to its child | 3,603 |
| `CONTAINS_TABLE` (`containsTable`) | Section to TSTable | 2,376 |
| `TABLE_IN_SECTION` (`tableInSection`) | TSTable to Section | 2,376 |
| `CONTAINS_FIGURE` (`containsFigure`) | Section to TSFigure | 50 |
| `FIGURE_IN_SECTION` (`figureInSection`) | TSFigure to Section | 50 |
| `REFERENCES_SECTION` (`referencesSection`) | Section to referenced Section | 5,613 |
| `REFERENCED_BY_SECTION` (`referencedBySection`) | Referenced Section to its source Section | 5,613 |

## Design decisions

### Batch transactions

The loader writes up to 500 nodes or relationships per transaction.

### Two-pass loading

The loader creates nodes before relationships so both endpoints are available, including for cycles.

### Spec nodes

The current loader reuses or creates the Spec node for each `(specNumber, specRelease)` pair and adds its `hasSection` links.

The latest-only loader added relationships directly to the original Phase 1 Spec nodes, as shown in the before-reload column.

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
| `scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py` | Load the TS structure into Neo4j |

## Run

```bash
# Load the TS structure into Neo4j.
# Preview the number of edges to remove and nodes outside the input without writing.
python3 scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py --dry-run
python3 scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py
```

## Change log

| Date | Change |
|------|--------|
| 2026-01-31 | Loaded 992 sections, 680 tables, and 13 figures. |
| 2026-01-31 | Created bidirectional links for 926 cross-references. |
| 2026-02-11 | Updated the parser expression. Sections increased from 992 to 993 (added 38.213-9.A), and cross-references increased from 926 to 929. |
| 2026-01-31 | Extended the Phase 1 Spec nodes with about 60 `hasSection` edges. |
| 2026-06-10 | Designed `sectionId` with a release token and specified 36 release-keyed Specs with `specInRelease` and `specRelease`. At this point the destructive release-keyed reload was deferred to Stage 5, so the documented counts still described the latest-only graph. |
| 2026-10-14 | Updated the node and relationship tables after reparsing and reloading. The table now identifies each Neo4j relationship type. |
| 2026-10-17 | Corrected cross-document citation parsing with `ts_citation` (see [Step 1](step1_ts_parsing.md), cross-references). After reparsing and reloading, `REFERENCES_SECTION` increased from 4,775 to 5,613, with 895 added and 57 removed. Sections, tables, figures, and hierarchy stayed the same across 36 structure files. Removed edges had incorrectly treated an external section citation such as 38.213 §7.1.1 as a citation within the current TS. Edges to other TS documents increased from 1,540 to 1,832. CQ validation passed 53/53. |
