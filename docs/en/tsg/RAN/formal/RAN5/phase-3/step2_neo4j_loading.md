# Step-2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-3/step2_neo4j_loading.md)

## Overview

Load release-specific JSON from the Step 1 TS parser (`ontology/output/tsg/RAN/formal/parsed_ts/RAN5/ts_*_Rel-*.json`) into the **dedicated RAN5 Neo4j instance (`bolt://localhost:7691`)**. The recorded input contained 15 TSs across 66 files, with 84,103 Sections, 59,488 TSTables, 2,151 TSFigures, and 752 void Sections. For each file (specification and release), create a release-keyed Spec node identified by `specNumber` and `specRelease`, then link it to the Phase 1 abstract Spec hub (the node without `specRelease`) through `IN_RELEASE_OF`. Create Section, TSTable, and TSFigure nodes with the release-keyed parser IDs (`{spec}-{release}-{sec}`) and attach them to the release-specific Spec hierarchy.

The six stages below run from a single script (`scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py`) that creates the nodes and relationships. The 5.8-second measurement comes from the older latest-only load.

The node and relationship counts and timing on this page are historical measurements. The default full load procedure and the references-only update at the end are separate operations.

## Stages

| Stage | Task | Work performed |
|-------|------|----------|
| 2-1 | Prepare the environment. | Connect to Docker (7691), create indexes, MERGE the release-keyed Spec nodes, and link to their hubs through IN_RELEASE_OF (66). |
| 2-2 | Create Section nodes. | Create Sections and link them to release-keyed Specs through BELONGS_TO_SPEC (84,103). |
| 2-3 | Create HAS_SECTION. | Connect release-keyed Specs to top-level Sections (717). |
| 2-4 | Create hierarchy relationships. | HAS_SUB_SECTION and PARENT_SECTION (83,386 × 2). |
| 2-5 | Create TSTable and TSFigure nodes and relationships. | CONTAINS_TABLE and CONTAINS_FIGURE and the corresponding *_IN_SECTION relationships. |
| 2-6 | Create cross-reference relationships. | REFERENCES_SECTION and REFERENCES_SPEC. |

### Stage 2-1: Prepare the Environment

Connect to the RAN5 Neo4j Docker container (`bolt://localhost:7691`). Reuse the abstract Spec hubs from Phase 1 (15 TSs without a `specRelease` property). The loader creates a release-keyed Spec node for each input file (`MERGE (rsp:Spec {specNumber, specRelease})`), sets `specVersion` and `specInRelease`, and connects it to its hub with `IN_RELEASE_OF`. When a `Release` node exists with the same IRI, it also creates `SPEC_IN_RELEASE`.

Create indexes before loading for better performance.

- `Section(sectionId)`
- `TSTable(tableId)`
- `TSFigure(figureId)`
- `Spec(specNumber)`

### Stage 2-2: Create Section Nodes

Create Section nodes with `UNWIND` batches of 500 (`BATCH_SIZE = 500`), yielding 84,103 in the recorded run. At the same time create `(Section)-[:BELONGS_TO_SPEC]->(Spec)` to the release-keyed Spec of the same specification and release.

Section nodes have `sectionId`, `sectionNumber`, `sectionTitle`, `level`, and `isVoid`. Find the specification through `BELONGS_TO_SPEC` rather than a Section property.

### Stage 2-3: Create HAS_SECTION

For each release-keyed Spec, select only its top-level Sections (without `parentSectionId`) and create `(Spec)-[:HAS_SECTION]->(Section)`. The recorded 717 relationships are entry points into the top-level table of contents for the 15 TSs across releases.

### Stage 2-4: Create Hierarchy Relationships

Using `parentSectionId`, create the parent-child relationships in both directions:

- `(parent)-[:HAS_SUB_SECTION]->(child)` (83,386)
- `(child)-[:PARENT_SECTION]->(parent)` (83,386)

Storing both directions supports browsing from the root to a leaf and from a leaf back to the root.

### Stage 2-5: TSTable and TSFigure Nodes and Relationships

Batch-create TSTable (59,488) and TSFigure (2,151) nodes using `UNWIND` and link each table or figure to its containing Section in both directions.

- `CONTAINS_TABLE` and `TABLE_IN_SECTION`: 59,488 × 2
- `CONTAINS_FIGURE` and `FIGURE_IN_SECTION`: 2,151 × 2

### Stage 2-6: Cross-Reference Relationships

Convert section body references (`referencesSection` and `referencesSpec`) into relationships.

- `REFERENCES_SECTION` and `REFERENCED_BY_SECTION`: 79,042 × 2 (links between Sections)
- `REFERENCES_SPEC`: 22,409 (one-way from a Section to another specification's abstract Spec hub)

## Measured Node and Relationship Counts

### Nodes

| Label | Count | Notes |
|------|------|------|
| Section | 84,103 | 15 TSs across releases (66 files). |
| TSTable | 59,488 | All 59,488 linked to their containing Section. |
| TSFigure | 2,151 | All 2,151 linked to their containing Section. |
| Void (isVoid=true) | 752 | Subset of Section nodes. |
| Spec (release-keyed) | 66 | This loader creates the release-keyed Specs that contain Sections. The other ten of 76 release-keyed Specs in the complete graph come from the Phase 5 loader `02_load_tr_release_specs.py` for TR 38.903 and 38.905. Phase 1 creates abstract Spec hubs. |

### Relationships (13 Types)

| Relationship | Direction | Count |
|------|------|------|
| BELONGS_TO_SPEC | Section to release-keyed Spec | 84,103 (one per Section) |
| HAS_SECTION | Release-keyed Spec to top-level Section | 717 |
| HAS_SUB_SECTION | Section to Section (parent to child) | 83,386 |
| PARENT_SECTION | Section to Section (child to parent) | 83,386 |
| CONTAINS_TABLE | Section to TSTable | 59,488 |
| TABLE_IN_SECTION | TSTable to Section | 59,488 |
| CONTAINS_FIGURE | Section to TSFigure | 2,151 |
| FIGURE_IN_SECTION | TSFigure to Section | 2,151 |
| REFERENCES_SECTION | Section to Section | 79,042 |
| REFERENCED_BY_SECTION | Section to Section (inverse) | 79,042 |
| REFERENCES_SPEC | Section to abstract Spec hub | 22,409 |
| IN_RELEASE_OF | Release-keyed Spec to abstract Spec hub | 66 (the other ten of the full graph's 76 come from the Phase 5 TR loader) |
| SPEC_IN_RELEASE | Release-keyed Spec to Release | 66 (the other ten of the full graph's 76 come from the Phase 5 TR loader) |

## Cypher Examples

### Section and BELONGS_TO_SPEC (UNWIND)

```cypher
UNWIND $batch AS s
MERGE (sec:Section {sectionId: s.sectionId})
SET sec.sectionNumber = s.sectionNumber,
    sec.sectionTitle   = s.sectionTitle,
    sec.level          = s.level,
    sec.isVoid         = s.isVoid
WITH sec
MATCH (sp:Spec {specNumber: $specNumber, specRelease: $specRelease})
MERGE (sec)-[:BELONGS_TO_SPEC]->(sp)
```

### Hierarchy Relationships in Both Directions

```cypher
UNWIND $rows AS row
MATCH (p:Section {sectionId: row.parentId})
MATCH (c:Section {sectionId: row.childId})
MERGE (p)-[:HAS_SUB_SECTION]->(c)
MERGE (c)-[:PARENT_SECTION]->(p)
```

### Cross-References (Section to Section)

```cypher
UNWIND $rows AS row
MATCH (src:Section {sectionId: row.srcId})
MATCH (dst:Section {sectionId: row.dstId})
MERGE (src)-[:REFERENCES_SECTION]->(dst)
MERGE (dst)-[:REFERENCED_BY_SECTION]->(src)
```

## Reconciling the Graph With Its Input

A MERGE cannot remove anything that disappears from the input. When reparsing eliminates a false section citation, the `REFERENCES_SECTION` relationship from the previous load remains, as do Sections removed from the input. Before loading, `reconcile_structure()` from the shared module `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` reconciles the targeted structures with the current input.

- **Scope.** The Section, TSTable, and TSFigure nodes with IDs prefixed by `{spec}-Rel-` for a specification in the input, plus Sections attached to its release-keyed Specs through `BELONGS_TO_SPEC`.
- **Owned relationships.** Within that scope, remove all structural relationships of the types this loader owns (`OWNED_REL_TYPES`) and recreate them from the input.
- **Nodes outside the input.** Delete an out-of-input node unless another stage has connected it to the graph (for example, CR `MODIFIES_SECTION`, Email `ANCHORS`, or `definedInSection`). Retain and report the count and IDs of nodes with such connections. Rerun the stages that generate those relationships before rerunning this loader to clean up remaining nodes.
- Relationships created by other stages remain unchanged.

`--dry-run` counts relationships to be removed and nodes outside the input without writing. The removal count should match the sum for each owned relationship type.

## Script

| Script | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py` | Loads the TS structure JSON into RAN5 Neo4j. |

## How to Run

```bash
set -a; . ./.env; set +a
  # Count relationships to be removed and nodes outside the input without writing.
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py --dry-run
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py
```

Runtime: **5.8 seconds** in the latest-only load of 10,349 Sections, 25,911 Tables, and 924 Figures. The current recorded inputs have 84,103 Sections, 59,488 Tables, and 2,151 Figures.

## Related Documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 3: CQ validation](step3_validation.md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-14 | Loaded into Neo4j (7691): 10,349 Sections, 25,911 Tables, and 924 Figures in 5.8 seconds. |
| 2026-04-27 | Reran the Phase 3 TS parser with deeper sub-section splitting. Section count increased to 33,948. |
| 2026-05-04 | Updated the documented Section count to 33,948. |
| 2026-10-17 | Corrected cross-document citation parsing in `ts_citation` for parentheses between the citation introducer and the document number, bibliography indices after section numbers, trailing letters, lists, and ranges. Reparsed and reloaded. REFERENCES_SECTION increased from 52,600 to 79,042 (26,634 additions and 192 removals). The removed links had assigned sections cited by another document's bibliography entry to the current TS. REFERENCES_SPEC increased from 14,679 to 22,409. Sections, tables, figures, and hierarchy stayed unchanged across all 67 structure files. Section relationships to other TS documents increased from 20,530 to 32,173. There were no relationships across releases. All 49 CQs passed. |

## References-Only Update and Post-Run Checks

The node counts, relationship counts, and default reconciliation above are historical records. The `--references-only` run described here checked that Section IDs matched between the selected input and the database, then applied exactly the approved differences to Section reference pairs in one transaction. It reported `committed_and_verified`, with 40 pairs added, 170 removed, and 78,872 preserved. This did not run the default full structure load. [References-only loader code](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

The subsequent native dry run exited with code 0 and verified that the 78,912 actual Section reference pairs matched the exact canonical set. This checked both forward and inverse relationships and confirmed unchanged relationship IDs and properties for the 78,872 preserved pairs. Fingerprints for the 84,103 Sections and 479,969 other relationships in scope were also preserved. The 20,476 references to TS 38.533 matched a separate count from the original generator. See the database summary (generated after the run and excluded from the distribution: `logs/common/data-integrity/baseline_drift_report.json`) and the [references-only loader](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

These checks cover the selected inputs and fingerprints, not semantic correctness of the entire graph. Query and transaction time limits do not cap DB server memory. Four subsequent native checks exited with code 0. The baseline drift check evaluated 85 items, with all within range, zero drift, and zero skipped. The Tier 1 and Tier 2 generators' verify-only checks also exited with code 0. The shared data quality CQs reported 85 PASS, zero NO_DATA, and zero FAIL. See the baseline drift result (generated after the run and excluded from the distribution: `logs/common/data-integrity/baseline_drift_report.json`) and the shared data-quality CQ result (generated after the run and excluded from the distribution: `logs/common/cq-data-quality/last_run_results.json`). At the time of the recorded run, the full integrity check had not been rerun after adopting the canonical inputs and baseline.
