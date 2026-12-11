# Step-2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-3/step2_neo4j_loading.md)

## Overview

Load the `ts_{spec}_{release}.json` files from the Step 1 parser directly into the RAN4 Neo4j instance (`bolt://localhost:7690`). The loader reads `ts_*_Rel-*.json` from the input directory and builds the graph from the parser JSON. This path does not require an intermediate JSON-LD file. The abstract Spec hubs created in Phase 1 are a prerequisite.

## Release-Aware Loading and Migration History

These numbers come from a development build after the transition to release-aware loading. Loading 106 parser JSON files for 28 specifications produced 77,895 release-keyed Sections (zero legacy Sections), 360 Spec hubs, 106 release-keyed Specs, and 106 `IN_RELEASE_OF` relationships. All six gates and all 49 CQs passed. The pre-migration snapshot was recorded as `ran4-neo4j-PRE-release-aware-2026-06-10.tar.gz`. The build linked all 45,389 TSTable nodes by `CONTAINS_TABLE` and all 3,042 TSFigure nodes by `CONTAINS_FIGURE`. Check the output and validation results of a run to confirm the input scope and load counts on your PC.

| Item | Latest-only build before the transition | Release-aware build after the transition |
|------|------|------|
| sectionId | `38.133-9.2.1` | `38.133-Rel-18-9.2.1` (example with a hyphenated spec number: `38.101-1-Rel-15-6.2.4`) |
| Spec nodes | One per specification (latest) | One per (specNumber, release), with `specInRelease`, `specRelease`, and `specVersion` |
| `MERGE` keys | sectionId / specNumber | Release-keyed sectionId / (specNumber, release) |
| Indexes | sectionId, tableId, figureId | Same indexes (the indexed IDs include the release key) |
| Section count | 22,374 (see below) | 77,895 (28 specifications summed across the final version per release, Spec Appendix A.1.3) |

The loader uses `(specNumber, specRelease)` to identify a Spec for a particular release. Run `validate_release_integrity.py` before loading to check R1–R6 for these inputs. If updating an existing DB, pause workflows that use it and follow the [backup procedure](../../../../../common/process/internal_backup_guide.md) to prepare for recovery if necessary. The reconciliation section below explains which structural relationships the loader deletes and recreates inside the input scope.

## Current Load Sequence

1. Read `parsed_ts/RAN4/ts_*_Rel-*.json` and confirm each file has a nonempty Section list.
2. Check the Neo4j connection and prepare indexes. `--dry-run` does not create indexes.
3. Start a transaction per specification, reconcile the existing structures with the input, and load release-specific Spec, Section, TSTable, and TSFigure nodes.
4. Create `IN_RELEASE_OF`, section-to-spec and section hierarchy relationships, table and figure ownership relationships, and references between sections and to abstract Specs.
5. Compare the counts of required structural relationships against the input and commit the specification's transaction.
6. After loading all specifications, apply class labels to Sections and verify the labeled count against the intended count.

If an exception occurs while loading a specification, that transaction rolls back both deletions and creations for the affected specification. Previously committed specifications remain, and final class labeling runs separately. The loader does not roll back the entire WG as a unit.

## Historical Latest-Only Load Results

These counts come from before the release-aware transition, when the loader handled only the latest version per specification. The post-transition build is recorded above.

| Node or relationship | Count | Notes |
|----------|-----|------|
| Section | 22,374 | Matches the parser output (latest only). |
| TSTable | 13,190 | Matches the parser output. |
| TSFigure | 854 | Matches the parser output. |
| BELONGS_TO_SPEC | 22,374 | Every Section. |
| HAS_SECTION | 962 | Spec to level 1 Section. |
| HAS_SUB_SECTION | 21,412 | Parent to child. |
| PARENT_SECTION | 21,412 | Inverse of HAS_SUB_SECTION. |
| CONTAINS_TABLE | 13,188 | Excludes two invalid TH entries with a duplicate `Table Table` prefix. |
| TABLE_IN_SECTION | 13,188 | Inverse of CONTAINS_TABLE. |
| CONTAINS_FIGURE | 854 | All figures mapped. |
| FIGURE_IN_SECTION | 854 | Inverse of CONTAINS_FIGURE. |
| REFERENCES_SECTION | 10,436 | Section references within and across TS documents. |
| REFERENCED_BY_SECTION | 10,436 | Inverse relationship. |
| REFERENCES_SPEC | 1,737 | Section-to-Spec references. |

## Count Comparison for the Latest-Only Load

| Item | Parser | Neo4j | Match |
|------|------|-------|------|
| Sections | 22,374 | 22,374 | ✅ |
| TSTables | 13,190 | 13,190 | ✅ |
| TSFigures | 854 | 854 | ✅ |
| references (Section) | 10,436 | 10,436 | ✅ |
| references (Spec) | 1,737 | 1,737 | ✅ |
| Void Sections | 544 | 544 | ✅ |

## Two Unlinked Tables in the Latest-Only Load

The parser created 13,190 Table nodes, while the loader created 13,188 `CONTAINS_TABLE` relationships. The other two had invalid Table Header (TH) captions starting with a duplicate `Table Table` prefix that prevented section matching. The parser logged them as two of its 118 warnings.

The current parser normalizes a duplicate caption prefix to one occurrence and links the table to its Section. All tables were linked in the release-aware build above. Previously unlinked table `T14.5.1.7.2-4` in TS 38.133 (Rel-18 and Rel-19) was linked to annex section `A.14.5.1.7.2`.

## Historical Latest-Only Load Time

This is the recorded load time for the latest-only inputs above. Measure the current release-aware run on your PC for a full-scope estimate.

| Item | Value |
|------|-----|
| Total node MERGEs | 36,418 (Section, TSTable, and TSFigure) |
| Total relationships created | ~71,600 |
| Runtime | **4.6 seconds** |
| Method | Batched UNWIND and MERGE |

## Script and Usage

```bash
# Check the RAN4 Neo4j container.
docker ps | grep neo4j-tdoc-ran4

# Count relationships to be deleted and nodes outside the input without writing.
python scripts/tsg/RAN/formal/RAN4/phase-3/neo4j/01_load_ts_structure.py --dry-run

# Load the same input.
python scripts/tsg/RAN/formal/RAN4/phase-3/neo4j/01_load_ts_structure.py
```

## Input and Target

```
Input: ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_*_Rel-*.json
Target: RAN4 Neo4j (bolt://localhost:7690, authenticates with NEO4J_PASSWORD from .env)
```

## RAN4 Load Characteristics

| Item | RAN4 |
|------|------|
| Intermediate representation | **None**. Loads parser JSON directly. |
| Release identity | `(specNumber, specRelease)` |
| Data transaction | Reconciles and loads one specification per transaction. |
| Preview | Use `--dry-run` to check the scope of reconciliation. |

## Reconciling the Graph With Its Input

A MERGE cannot remove anything that disappears from the input. When reparsing eliminates a false section citation, the `REFERENCES_SECTION` relationship from the previous load remains, as do Sections removed from the input. Before loading, `reconcile_structure()` from the shared module `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` reconciles the targeted structures with the current input.

- **Scope.** The Section, TSTable, and TSFigure nodes with IDs prefixed by `{spec}-Rel-` for a specification in the input, plus Sections attached to its release-keyed Specs through `BELONGS_TO_SPEC`.
- **Owned relationships.** Within that scope, remove all structural relationships of the types this loader owns (`OWNED_REL_TYPES`) and recreate them from the input.
- **Nodes outside the input.** Delete an out-of-input node unless another stage has connected it to the graph (for example, CR `MODIFIES_SECTION`, Email `ANCHORS`, or `definedInSection`). Retain and report the count and IDs of nodes with such connections. Rerun the stages that generate those relationships before rerunning this loader to clean up remaining nodes.
- Relationships created by other stages remain unchanged.

`--dry-run` counts relationships to be removed and nodes outside the input without writing. The removal count should match the sum for each owned relationship type.

## Related Documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 3: CQ validation](step3_validation.md)
- [TS Structure Ontology Spec and deployment ontology guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change History

| Date | Change |
|------|----------|
| 2026-06-10 | Switched to release-aware parsing of the final version per release, using parser JSON directly as the source of truth. Added release tokens to sectionId, split Spec nodes by specification and release, added specInRelease and specRelease, and added validate_release_integrity.py. Deferred reloading Neo4j. |
| 2026-09-24 | Revised caption numbering. Restricted the first token to a number or annex letter and folded duplicate markers such as `Table Table` into one. Reparsed and reloaded. Warnings decreased from 388 to 382 and CONTAINS_TABLE increased from 45,381 to 45,387, with two of 45,389 TSTables still unlinked because the source lacks a section for `T14.5.1.7.2-4`. No figures were unlinked. |
| 2026-10-17 | Corrected cross-document citation parsing in `ts_citation` for parentheses between the citation introducer and the document number, bibliography indices after section numbers, trailing letters, lists, and ranges. Reparsed and reloaded. REFERENCES_SECTION grew from 40,164 to 61,629 (21,650 additions and 185 removals). The removed links had assigned sections cited by another document's bibliography entry to the current TS. REFERENCES_SPEC grew from 6,482 to 8,864. Sections, tables, figures, and hierarchy were unchanged across all 107 structure files. Section relationships to other TS documents increased from 6,418 to 9,018. There were no relationships across releases. All 49 CQs passed. |
