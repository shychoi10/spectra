# RAN5 Phase 4, Step 2: Load into Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-4/step2_neo4j_loading.md)

## Overview

Extend the RAN5 Phase 1 knowledge graph (`bolt://localhost:7691`) using `cr_documents.json` (29,438 distinct CRs) and `crpacks.json` (1,430 packs) from Step 1.

Phase 1 already identifies CR nodes by `tdocNumber`. The Phase 4 loader merges CRs on that number and sets additional attributes. It creates backfill nodes for CRs absent from the TDoc List (§3), then creates CRPack nodes and seven relationship types: two for CR packs, three cross-specification types, and two for Section links. Finally, it reconciles the data it owns with the input JSON. Section links point to the release-keyed Section nodes generated in Phase 3.

## Reference Data

| Source | Count | Purpose |
|--------|-------|---------|
| CR (Neo4j) | 59,672 | Match by `tdocNumber`: 56,087 `Tdoc:CR` and 3,585 Phase 4 backfills |
| Spec hubs (Neo4j, `specRelease IS NULL`) | 93 | Cross-specification matching: 77 from Phase 1 and 16 created dynamically |
| Release-keyed Spec variants (Neo4j) | 76 | Excluded from cross-specification matching (`IN_RELEASE_OF` points to the hub) |
| Section (Neo4j, release-keyed) | 84,103 | Match `MODIFIES_SECTION` targets |
| Step 1 cr_documents.json | 29,438 | Distinct CRs |
| Step 1 crpacks.json | 1,430 | CRPack list |

## Script

`scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py`

## Loading Order

### 1. Create the Index

```cypher
CREATE INDEX IF NOT EXISTS FOR (p:CRPack) ON (p.crPackId)
```

Phases 1 and 3 already create the indexes for `CR.tdocNumber`, `Spec.specNumber`, and `Section.sectionId`.

### 2. Merge CRPack Nodes

```cypher
UNWIND $batch AS p
MERGE (pack:CRPack {crPackId: p.crPackId})
SET pack.tsgMeeting = p.tsgMeeting
```

`BATCH_SIZE = 500`. The parser reads `tsgMeeting` (`RAN#NNN`) from the pack cover `RP-NNNNNN_cover.*`.

### 3. Extend CR Properties

Before writing properties or merging duplicates, add the `:CR` label to any Tdoc whose number matches an input CR. The label can be absent when Phase 1 classified the document using the type in the TDoc List. Without labeling it, the `MERGE (cr:CR {tdocNumber})` below cannot find the Tdoc and creates a separate backfill node for the same document.

```cypher
UNWIND $tdocs AS num
MATCH (t:Tdoc {tdocNumber: num})
WHERE NOT t:CR
SET t:CR
```

Set the three Phase 4 CR body properties on existing Phase 1 CR nodes. For CRs outside the Phase 1 TDoc List, create a node and mark it with `_createdBy = 'phase-4-backfill'`.

```cypher
UNWIND $batch AS d
MERGE (cr:CR {tdocNumber: d.tdoc})
ON CREATE SET cr._createdBy = 'phase-4-backfill'
SET cr.reasonForChange = d.reason,
    cr.summaryOfChange = d.summary,
    cr.consequencesIfNotApproved = d.consequences
```

The `clauses_affected` field is only used to match a Section (§6) and is not stored as a CR property.

> A backfill CR absent from the Phase 1 TDoc List may lack a title, `MODIFIES`, and `RELATED_TO`, so queries by specification or Work Item can miss it. The `fill_backfill_form` function in `scripts/tsg/RAN/formal/common/cr_backfill_form.py` fills these from title, spec_number, and work_item in `cr_documents.json`. It applies only to backfill nodes without `:Tdoc`. A title is set only when missing and is tagged `titleSource = 'cr-form'`. Relationship targets must be existing `Spec {id}` or `WorkItem {id}` nodes with Phase 1 IDs. The relationships are tagged with `_createdBy = 'phase-4-backfill'`. Missing targets are counted by the dry run without creating nodes.

### 4. Create CR Pack Relationships in Both Directions

```cypher
MATCH (pack:CRPack {crPackId: $packId})
UNWIND $tdocs AS tdoc
MATCH (cr:CR {tdocNumber: tdoc})
MERGE (cr)-[:BELONGS_TO_CR_PACK]->(pack)
MERGE (pack)-[:HAS_CR]->(cr)
```

Step 3 ensures that all input CRs have nodes, so all pack members can be linked.

### 5. Add Cross-Specification Relationships and Dynamic Specs

#### Normalize Specification Numbers

The parser preserves a number such as `38521-1` from the filename, while the Neo4j Spec uses `38.521-1`.

```python
def normalize_spec_number(raw):
    if "." in raw:
        return raw
    m = re.match(r'^(\d{2})(\d{3})(.*)', raw)
    if m:
        return f"{m.group(1)}.{m.group(2)}{m.group(3)}"
    return raw
```

#### Create Dynamic Spec Hubs

Set `_dynamic = true` for specification numbers named in cross-specification fields that lack a hub. Use the same `id` format as the Phase 1 loader's `MERGE (s:Spec {id})`, for example `tdoc:spec/38_101-1`. Without the ID, Phase 1 creates a duplicate if the number later appears in its input. Before creating hubs, attach IDs to hubs created without IDs by previous runs. Check the existence of release-neutral hubs only, since `MERGE (sp:Spec {specNumber})` may match a release-keyed variant instead and leave no hub.

```cypher
MATCH (sp:Spec) WHERE sp.specNumber IN $sns AND sp.specRelease IS NULL
RETURN sp.specNumber AS sn            // Only numbers not in this set
CREATE (sp:Spec {id: $id, specNumber: $sn, _dynamic: true})
```

`Dynamic Spec created` counts new nodes in the current run. Zero is normal on reload. If a parsing change removes a previously discovered number, an `_dynamic` node can remain after its edges have been removed. Reconciliation removes such nodes only when absent from the input and entirely unlinked. An edge may indicate that another phase still uses the node.

#### Create the Three Relationship Types

```cypher
MATCH (cr:CR {tdocNumber: $tdoc})
UNWIND $specs AS sn
MATCH (sp:Spec {specNumber: sn}) WHERE sp.specRelease IS NULL
MERGE (cr)-[:AFFECTS_CORE_SPEC]->(sp)
```

`AFFECTS_TEST_SPEC` and `AFFECTS_OM_SPEC` follow the same pattern. Keep `specRelease IS NULL`: without it, the loader creates a relationship to every release-keyed variant of the same number, incorrectly implying the CR modified releases it never named. An earlier run added 25,206 duplicate relationships to release variants on top of 5,619 relationships to hubs.

### 6. MODIFIES_SECTION

Split the `clauses_affected` string (for example, `"4.5, 4.5A, 4.9"`) on commas and semicolons and strip parenthetical notes. Call `SectionIndex.resolve(spec, clause, CR release)` to find a release-keyed `sectionId` (`{spec}-Rel-{N}-{secnum}`). The resolution order matches Phase 3's `migrate_to_release_aware.py`: exact, fallback-le (latest release at or below the target), fallback-fwd, then drop. If the release is unknown, use the latest version. Deduplicate Section targets per CR because different clause entries can resolve to the same Section.

```cypher
MATCH (cr:CR {tdocNumber: $tdoc})
UNWIND $sids AS sid
MATCH (sec:Section {sectionId: sid})
MERGE (cr)-[:MODIFIES_SECTION]->(sec)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)
```

One run recorded exact 16,482, fallback-fwd 17,939, fallback-le 3,923, drop-nosec 3,880, and drop-nospec 10,040. The [separate README counts](README.md#graph-relationships) record 3,701 and 9,993 unresolved sections in the latter two categories. Retain the records for comparison against their input and counting checks. They should not be combined as one measurement of the same inputs at the same time.

### 7. Reconcile with the Input

`MERGE` does not remove items absent from the input. The loader reconciles only the elements it owns (listed below) with the input JSON so the graph does not retain the union of all past loads. The normative rules are in step 6 of the design specification's generation sequence.

| Element | Removal condition |
|---------|-------------------|
| CRPack | The `crPackId` is absent from crpacks. |
| BELONGS_TO_CR_PACK / HAS_CR | The (CR, pack) pair is absent from the input. |
| AFFECTS_*_SPEC | The edge targets a Spec other than a release-neutral hub, or the (CR, Spec) pair is absent from the input. |
| MODIFIES_SECTION / MODIFIED_BY_CR | The (CR, Section) pair is absent from the current resolution results. |
| CR reasonForChange / summaryOfChange / consequencesIfNotApproved | Remove property values for CRs absent from the input. Phase 1 owns the nodes themselves. |
| Backfill CR nodes | The node is absent from input. Retain and count nodes with edges added by other phases, such as Email Layer `ANCHORS`. |

#### Merge Duplicate Backfill Nodes after Creating Indexes and Setting Labels

A backfill CR lacks the Phase 1 identity (`:Tdoc` label and `id`). If Phase 1 later loads the same tdocNumber, `MERGE (t:Tdoc {id})` cannot find the backfill and creates a second node. Later matches by tdocNumber can write duplicate edges and properties. Instead, **merge** the backfill into the matching Tdoc before loading. Move any edges created by other phases to the Tdoc and discard an edge if it duplicates the type, target, and properties of an existing edge there. If two or more candidates exist, count the ambiguity without editing the nodes. Match a `:Tdoc` with the same number regardless of the `:CR` label. Input CRs are already labeled in §3, and if a document is not in the input, Phase 1's Tdoc is the node to keep. Matching only `Tdoc:CR` would leave backfills in the second case when other phases have added edges to them, since reconciliation preserves such nodes.

When the loader skipped labeling and matched merge partners only by `Tdoc:CR`, the graph retained three duplicate backfills for Tdocs of type `discussion`: R5-192448, R5-198137, and R5-200241. The current loader merges these duplicates and leaves one Phase 1 `:Tdoc` for each number. It also adds IDs to the previously ID-less dynamic hubs, so all 16 dynamic Spec nodes have IDs.

#### Remove :CR Labels outside the Input

> `ensure_cr_labels` adds `:CR` to Phase 1 Tdocs named in the CR input. Because that label remains if the document is omitted from a later input, remove it at the end of reconciliation. Remove it only from a `:Tdoc:CR` node when its Phase 1 TDoc List type is outside `PHASE1_CR_TYPES` (`CR`, `draftCR`, and `pCR`, corresponding to Phase 1's `CR_TYPES`) and the document appears in neither the current CR input nor the cover-sheet pack memberships. A type of `other` does not remove the label from a document still present in the input. Run this after the other cleanup steps that match `(cr:CR)`. The log entry `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` counts these removals. RAN5 removed three discussion labels (R5-181524, R5-181525, and R5-192448) from TP analysis or discussion documents excluded as attachments in other CR directories. See the attachment note in Stage 1-7 of [Step 1](step1_cr_parsing.md). `R5-244000` was excluded from CR parsing because it lacked a form, but retains the label because Phase 1 identifies it as type `CR`.

## Recorded Load Results

| Metric | Count |
|--------|-------|
| CRPack nodes | 1,430 (`tsgMeeting` present in all 1,430) |
| Dynamic Spec nodes | 16 of 93 Spec hubs |
| CR with reasonForChange | 29,420 |
| CR with summaryOfChange | 29,416 |
| CR with consequencesIfNotApproved | 29,408 |
| `BELONGS_TO_CR_PACK` | 29,438 |
| `HAS_CR` | 29,438 |
| `AFFECTS_CORE_SPEC` | 88 |
| `AFFECTS_TEST_SPEC` | 6,292 |
| `AFFECTS_OM_SPEC` | 1 |
| `MODIFIES_SECTION` | 38,324 |
| `MODIFIED_BY_CR` | 38,324 |

The population consists of CRs assigned to packs. The property counts match the parser's field coverage.

### Interpret the Counts

- **29,438 distinct CRs and 29,438 pack memberships**: 3,585 of these CRs were outside the Phase 1 TDoc List and were created as backfills (§3).
- **98.6% of cross-specification links target Test Specs**: This reflects the RAN5 focus on CRs for 38.5xx Test Specs. The links come from 5,638 CRs.
- **38,324 MODIFIES_SECTION relationships**: A CR can name several comma-separated clauses in `clauses_affected`, so the relationship count can exceed the number of CRs extended.

## Run the Loader

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py --dry-run   # Count merge and reconciliation changes without writing
python3 scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py
```

Run `--dry-run` immediately after loading to check for pending duplicate merges or reconciliation changes. Read descriptive diagnostics, such as total backfill CRs or missing targets, empty fields, or conflicts in CR forms, separately from pending changes.

## Technical Notes

- The `GraphDatabase.driver` call in `01_load_cr_ontology.py` uses the default `max_connection_pool_size`.
- `BATCH_SIZE = 500` caps the number of rows per call.
- The RAN5 loader reads the Step 1 JSON directly without intermediate JSON-LD conversion.
- Reusing Phase 1 CR nodes avoids duplicates. If Phase 1 creates a Tdoc with a previously backfilled tdocNumber, the loader merges the backfill into that Tdoc before loading (§7).

## Related Documents

- [Phase 4 Overview](README.md)
- [Step 1: Parse CRs](step1_cr_parsing.md)
- [Step 3: Validate the CQs](step3_validation.md)
