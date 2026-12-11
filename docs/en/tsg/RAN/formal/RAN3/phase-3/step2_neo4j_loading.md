# Step 2: Load Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-3/step2_neo4j_loading.md)

The current release-aware loader merges Spec nodes on `(specNumber, specRelease)`. The counts and PASS results on this page are from recorded reloads. Run the load and validation steps to check the database you are using.

## Overview

Of the 24 target TS, 23 have release-scoped input covering 115 spec-release pairs. Load their Phase 3 JSON-LD into Neo4j. The loader creates Section, TSTable and TSFigure nodes, their hierarchy and cross-references, and links to the Phase 1 Spec nodes.

## Release-aware reload (completed, destructive step)

The release-aware migration completed both the non-destructive Stage 4 (parse, generate and validate) and the **destructive Neo4j reload**. It rebuilt existing Section and Spec nodes using the hybrid model of abstract Spec hubs and release-keyed Spec and Section nodes. The reload recorded 16,268 release-keyed Sections (zero legacy sections, later 16,281 after reparsing), 169 Spec hubs, 115 release-keyed Specs, 115 IN_RELEASE_OF links, **6/6 gates passed** and **49/49 CQs passed**. A pre-reload snapshot named `ran3-neo4j-PRE-release-aware-2026-06-10.tar.gz` was retained. The latest-only column is historical.

| Item | Latest-only (before reload) | Release-aware |
|------|-----------------------------|---------------|
| sectionId | `38.413-9.2.3.1` | `38.413-Rel-15-9.2.3.1` |
| Spec nodes | One per spec, latest release | One per (specNumber, release), with `specInRelease`, `specRelease` and `specVersion` |
| `MERGE` keys | sectionId / specNumber | Release-keyed sectionId / (specNumber, release) |
| Indexes | sectionId, tableId, figureId | Same index definitions. The IDs incorporate the release key. |
| Sections | 4,044 | 16,281 (23 specs across their final versions by release, Spec Appendix A.1.3) |

> The reload switched `01_load_ts_structure.py` to release-aware JSON-LD in `instances/phase-3/RAN3/release-aware/` and made Spec `MERGE` use the composite (specNumber, release) key. The snapshot was taken before the reload. RAN3 Neo4j uses `bolt://localhost:7689`.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 2-1 | Create indexes | Complete |
| 2-2 | Load Section, Table and Figure nodes | Complete |
| 2-3 | Create hierarchy edges | Complete |
| 2-4 | Create cross-references | Complete |
| 2-5 | Extend Spec with hasSection | Complete |

## Load order (Spec S9.2)

| Order | Task | Details |
|------:|------|---------|
| 1 | Create indexes | sectionId, tableId, figureId |
| 2 | Create Section nodes | Includes belongsToSpec |
| 3 | Build the Section hierarchy | parentSection, hasSubSection |
| 4 | Create TSTable and TSFigure nodes | tableInSection, figureInSection |
| 5 | Add cross-references | referencesSection, referencedBySection |
| 6 | Extend Spec nodes | hasSection links Spec to level 1 Sections |

## Nodes

These counts reflect the release-aware graph after reparsing and reloading.

| Node | Count | Properties |
|------|------:|------------|
| Section | 16,281 | sectionId, sectionNumber, sectionTitle, level, isVoid |
| TSTable | 64 | tableId, tableNumber, tableCaption |
| TSFigure | 1,924 | figureId, figureNumber, figureCaption |

## Relationships

The table lists graph relationship types, with the corresponding ontology properties in parentheses.

| Relationship | Description | Count |
|--------------|-------------|------:|
| `BELONGS_TO_SPEC` (`belongsToSpec`) | Section to Spec | 16,281 |
| `HAS_SECTION` (`hasSection`) | Spec to level 1 Section | 920 |
| `PARENT_SECTION` (`parentSection`) | Section to its parent Section | 15,361 |
| `HAS_SUB_SECTION` (`hasSubSection`) | Section to a child Section | 15,361 |
| `CONTAINS_TABLE` (`containsTable`) | Section to TSTable | 64 |
| `TABLE_IN_SECTION` (`tableInSection`) | TSTable to Section | 64 |
| `CONTAINS_FIGURE` (`containsFigure`) | Section to TSFigure | 1,924 |
| `FIGURE_IN_SECTION` (`figureInSection`) | TSFigure to Section | 1,924 |
| `REFERENCES_SECTION` (`referencesSection`) | Section to a referenced Section | 934 |
| `REFERENCED_BY_SECTION` (`referencedBySection`) | Reverse Section reference | 934 |
| `REFERENCES_SPEC` (`referencesSpec`) | Section to a referenced Spec number | 1,059 |

### RAN3 relationship counts

| Relationship | RAN3 |
|--------------|-----:|
| Section hierarchy | **15,361** |
| Section cross-references | **934** |
| hasSection | **920** |
| Table relationships | 64 |
| Figure relationships | **1,924** |
| Spec references | 1,059 |

### Characteristics of RAN3

- **Few cross-references.** RAN3 has 934, compared with RAN2's 4,471. RAN3 TS define independent interface protocols with limited cross-referencing between sections.
- **Few table links.** There are 64. Most IE definitions use ASN.1, so few tables have captions.
- **Separate relationships for references to specifications.** There are 1,059 `REFERENCES_SPEC` edges from sections to spec numbers.

## Environment

| Setting | Value |
|---------|-------|
| Neo4j | 5.26.0 + APOC |
| Bolt port | 7689 (RAN3 database) |
| Password | `NEO4J_PASSWORD` in `.env` |
| Batch size | 500 nodes or relationships |

## Design decisions

### Batching

The loader queries 500 nodes or relationships at a time. Reconciliation and the complete load run in one transaction. The loader checks required relationship counts before committing and rolls back this transaction on failure. Index creation runs separately.

### Two-pass load

Create nodes first and relationships second. This handles circular references.

### Spec extensions

Identify each release-specific Spec by `(specNumber, specRelease)` and connect it to the release-neutral Phase 1 Spec hub through `IN_RELEASE_OF`. Link the release-specific Spec to its top-level Sections through `hasSection`.

### Relationships in both directions

The loader creates both directions for these relationships so traversal can start on either side:

- `parentSection` and `hasSubSection`
- `containsTable` and `tableInSection`
- `containsFigure` and `figureInSection`
- `referencesSection` and `referencedBySection`

### Indexes

Create indexes on sectionId, tableId and figureId before loading to speed up MATCH queries.

### Reconcile the graph with the input

MERGE does not remove records that are no longer in the input. A false reference corrected during reparsing can leave an old `REFERENCES_SECTION` edge in the graph. A section that is no longer in the input can also persist. Before loading, reconcile the in-scope graph with the input using `reconcile_structure()` from `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py`.

- **Scope.** Include Section, TSTable and TSFigure nodes whose IDs have the `{spec}-Rel-` prefix for specs in the input. Also include Sections linked to those release-keyed Specs by `BELONGS_TO_SPEC`.
- **Owned edges.** Delete the in-scope structural edges in `OWNED_REL_TYPES` and rebuild them from the input.
- **Nodes outside the input.** Remove a node only if it has no edges owned by other stages, such as CR `MODIFIES_SECTION`, email `ANCHORS` or `definedInSection`. Report counts and IDs for retained nodes. Rerun the stage that owns those edges and then rerun this loader to clear remaining stale nodes.
- Keep edges owned by other stages unchanged.

`--dry-run` counts edges to delete and nodes missing from the input without writing. The deletion count should equal the sum of the edge counts by owned type.

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py` | Load the TS structure into Neo4j |

## Run

```bash
# Load TS structure into Neo4j
# First count edges to delete and nodes missing from the input without writes
python scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py --dry-run
python scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py
```

## Related documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 3: CQ validation](step3_validation.md)
- [TS structure ontology and deployment guide](../../../../../common/process/internal_ontology_guide.md) ([Formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Initial load completed (4,044 Sections, 12 Tables, 498 Figures). |
| 2026-04-06 | Created bidirectional edges for 119 cross-references. |
| 2026-04-06 | Extended Phase 1 Spec nodes with 187 hasSection links. |
| 2026-06-10 | Documented the release-aware reload design, with (specNumber, release) on Spec and release-keyed sectionId. The destructive reload was initially deferred to Stage 5+, so the figures at that point remained latest-only. See Spec Appendix A.1.3 for the release-aware parser baseline. |
| 2026-10-14 | Replaced node and relationship counts with graph measurements after reparsing and reloading. Used graph relationship type names. Removed cumulative counts shared with other phases because they could not be attributed to Phase 3. |
| 2026-10-17 | Reparsed and reloaded after correcting cross-document citations in `ts_citation`, described in [Step 1](step1_ts_parsing.md). REFERENCES_SECTION rose from 495 to 934 (452 added and 13 removed), and REFERENCES_SPEC from 939 to 1,059. Sections, tables, figures and hierarchy stayed unchanged across all 115 structure files. Removed links that treated another document's section (for example, §6 of IETF RFC 5905) as a local one. Section edges into other TS rose from 21 to 83. All 49 CQs passed. |
