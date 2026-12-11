# Step 2. Load the CR graph into Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-4/step2_neo4j_loading.md)

## Overview

Load the Phase 4 JSON-LD instances for RAN1 Change Requests (CRs) into Neo4j. This step creates CRPack nodes, adds properties to CR nodes, and establishes CRPack–CR membership, cross-spec impact, and section–CR relationships.

The counts and backfill totals below come from previous loads. Compare the input scope and load logs for each rerun.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 2-1 | Create indexes | Complete |
| 2-2 | Create CRPack nodes and dynamic Spec nodes | Complete |
| 2-3 | Extend CR properties | Complete |
| 2-4 | Create CRPack–CR relationships | Complete |
| 2-5 | Create cross-spec impact relationships | Complete |
| 2-6 | Create section–CR relationships | Complete |

## Load order (Spec §9)

| Order | Task | Description |
|-------|------|-------------|
| 1 | Create indexes | Index `crPackId` |
| 2 | Load CRPack nodes | Use `MERGE` |
| 3 | Load dynamic Spec nodes | Seven specifications absent from Phase 1 |
| 4 | Ensure the CR label and merge duplicate backfill nodes | Correct gaps in Phase 1 classification |
| 5 | Extend CR properties | Use `SET` on existing CR nodes |
| 6 | Link CRPack and CR | `BELONGS_TO_CR_PACK` and its inverse `HAS_CR` |
| 7 | Add cross-spec impact | `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC` |
| 8 | Connect sections and CRs | `MODIFIES_SECTION` and its inverse `MODIFIED_BY_CR` |
| 9 | Reconcile | Remove loader-owned nodes, edges, and properties absent from the current inputs |

## Nodes

| Node | Operation | Count | Properties |
|------|-----------|-------|------------|
| CRPack | MERGE | 522 | `crPackId`, `tsgMeeting` (all 522 have a Cover Sheet) |
| Spec (dynamic) | MERGE | 7 | ID `tdoc:spec/<number>` (28.212, 38.101-1, 38.101-3, 38.133, 38.304, 38.321, 38.473) |
| CR | SET (extend) | 2,120 | Adds `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved` |

## Relationships

| Relationship | Description | Direction |
|--------------|-------------|-----------|
| `BELONGS_TO_CR_PACK` | CR to CRPack | Forward |
| `HAS_CR` | CRPack to CR | Inverse |
| `AFFECTS_CORE_SPEC` | CR to Spec (Core) | Forward |
| `AFFECTS_TEST_SPEC` | CR to Spec (Test) | Forward |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | Forward |
| `MODIFIES_SECTION` | CR to Section | Forward |
| `MODIFIED_BY_CR` | Section to CR | Inverse |

## Design decisions

### Extend CR nodes with SET

The loader uses `MERGE` with `tdocNumber` to find or create the CR node. It then sets the three properties parsed from the CR document. If Phase 1 already created the node, this adds properties while preserving Phase 1 relationships such as `SUBMITTED_BY` and `RELATED_TO`. If the CR is absent from the Phase 1 TDoc List, this creates a node marked `_createdBy = 'phase-4-backfill'`. A previous run found 13 such nodes, all from RAN1 #125 CRs that Phase 1 had not yet collected. See the [overview](README.md#extend-phase-1-cr-nodes).

```cypher
MERGE (c:CR {tdocNumber: cr.tdocNumber})
ON CREATE SET c._createdBy = 'phase-4-backfill'
SET c.reasonForChange = cr.reasonForChange,
    c.summaryOfChange = cr.summaryOfChange,
    c.consequencesIfNotApproved = cr.consequencesIfNotApproved
```

The Phase 1 loader sets `clausesAffected` from the TDoc List. This step uses the CR form's `clausesAffected` only to create `MODIFIES_SECTION` edges.

> **Backfill and query coverage.** A CR absent from the TDoc List starts with no title, `MODIFIES` edge, or `RELATED_TO` edge from that list. Queries by specification or work item would skip it. To support those queries, `fill_backfill_form` in `scripts/tsg/RAN/formal/common/cr_backfill_form.py` reads `title`, `spec_number`, and `work_item` from `cr_documents.json`. It applies only to backfill nodes without the `:Tdoc` label. It fills an empty title and sets `titleSource = 'cr-form'`. It adds edges only when the target `Spec {id}` or `WorkItem {id}` already exists under the same ID scheme as Phase 1. The edges are marked `_createdBy = 'phase-4-backfill'`. A dry run counts missing targets instead of creating them.

### Distinguish the three types of cross-spec impact

The loader reads the Core, Test, and O&M categories in the CR's “Other specs affected” field and creates a relationship for each category. This lets competency questions filter by type of impact.

### Dynamic Spec nodes

A specification referenced by a CR but missing from Phase 1 is merged using the Phase 1 ID convention, `tdoc:spec/<number>`. Using `specNumber` as the merge key would create a second hub when Phase 1 later loaded the same specification by `id`. If a hub with the same number already exists without an `id`, the loader assigns the ID and reuses the hub. This covers specifications beyond the eight Phase 1 TS documents, such as 28.212 and 38.101-1. A corrected input can leave an old dynamic hub after its edges are removed. Reconciliation drops that hub only if it appears in neither the Phase 1 list nor the current input and has no remaining edges. Hubs still used by another stage, for example via an email-layer `ANCHORS` edge, stay in place.

### Merge duplicate backfill nodes

Backfill CR nodes do not have the Phase 1 identity, namely the `:Tdoc` label and `id`. If Phase 1 later loads the same `tdocNumber`, `MERGE (t:Tdoc {id})` creates a second node. Then `MATCH (c:CR {tdocNumber})` finds both, duplicating edges and properties. Immediately after ensuring the CR label, the loader merges each such backfill node into the matching `:Tdoc` with the same `tdocNumber`. It moves edges created by other stages, such as email-layer `ANCHORS`, and drops duplicates if the canonical node already has an edge with the same type, endpoint, and properties. If there is more than one possible canonical node, it counts the ambiguity and leaves those nodes unchanged. `--dry-run` counts candidate merges and reconciliation changes without writing to the graph. A previous graph check found zero pairs to merge.

### Remove CR labels when documents leave the input

> **Reconciliation.** `ensure_cr_labels` adds `:CR` to the Phase 1 TDoc nodes named in the current CR records. The label would outlive an input that later drops the CR, so the last reconciliation step removes it when all conditions are met. The node has `:Tdoc:CR`, its Phase 1 TDoc List Type is outside `PHASE1_CR_TYPES` (`CR`, `draftCR`, `pCR`, matching Phase 1 `CR_TYPES`), and it appears in neither the current CR records nor a pack cover membership row. The label stays if the current input includes the CR even when its Type is `other`. Label removal follows other reconciliation queries, which still match `(cr:CR)`. The log's `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` line reports the number removed. An earlier RAN1 run removed one label, from R1-2601731 (`discussion`). It had no CR form and was absent from Phase 4 records. See the `no_cr_form` note in [Step 1](step1_cr_parsing.md).

### Batch writes

Use batches of 500 records per transaction, following the Phase 2 and 3 pattern.

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/neo4j/01_load_cr_ontology.py` | Load the CR ontology into Neo4j |

## Run the loader

```bash
# Load the CR ontology into Neo4j
python3 scripts/tsg/RAN/formal/RAN1/phase-4/neo4j/01_load_cr_ontology.py
```

## Change history

| Date | Change |
|------|--------|
| 2026-02-02 | Initial load with 415 CRPack nodes and 1,574 CR nodes extended |
| 2026-02-02 | Added three types of cross-spec relationships |
| 2026-02-02 | Added inverse section–CR relationships for 572 sections |
| 2026-02-02 | Added six dynamic Spec nodes |
| 2026-02-13 | CR extensions increased from 1,574 to 1,592 and section–CR links from 572 to 612 after Phase 0 retried .doc conversion and matched uppercase .DOCX names |
| 2026-02-20 | CR extensions changed from 1,592 to 1,591 after CR Pack filtering. Added `ensure_cr_labels()` |
| 2026-03-20 | Parser improvements and field normalization changed CR extensions from 1,591 to 1,942 and covered 695 sections. The baseline at the time was 1,942 |
| 2026-06-12 | A reparse after generalizing the release hierarchy changed the file-layer baseline from 1,942 to 2,022 extended CRs, from 695 to 1,519 extended sections keyed by release, and from 501 to 520 CRPack nodes. A selective sync applied `MODIFIES_SECTION` to the live graph, changing 4,769 to 5,200 with 8 release-key reassignments and 431 net new links while preserving inverse links. A separate non-destructive reload of all CR `reasonForChange` values remained pending |
| 2026-09-23 | Regenerated and reloaded CRPack membership under Spec §6. Each CR belongs to one pack, with the directory taking precedence. `hasCR` mirrors `belongsToCRPack`. The parser ignores mistaken IDs in cover rows and left out 35 packs with zero members. Counts changed from 501 to 485 CRPack nodes, 1,948 to 2,022 membership links in each direction, 5,200 to 5,438 `MODIFIES_SECTION` links, and 1,519 to 1,558 sections. Merged 44 duplicate backfill CRs and reconciled 34 CRPack nodes absent from the input. The 1,979 CR nodes with `reasonForChange` matched the file layer. Aligned the Cypher example with the loader's `MERGE` and three property writes |
| 2026-10-16 | A RAN1 Neo4j run on port 7687 after selecting packs by TSG meeting decisions measured 522 CRPack nodes with `tsgMeeting`, 2,121 membership links in each direction, 6,141 `MODIFIES_SECTION` links across 1,962 CRs, 1,621 sections, and seven dynamic Spec nodes. `R1-2505066` and `R1-2505067` appear only on the cover and lack corresponding CR sheet rows for that pack, so they did not become members |
| 2026-10-17 | After the `no_cr_form` rule excluded documents without a CR form, CR extensions and each membership relationship dropped from 2,121 to 2,120. Reconciliation removed the `:CR` label from `R1-2601731` of RP-260581, whose Phase 1 Type was `discussion`, while keeping `:Tdoc`. CRPack stayed at 522, `MODIFIES_SECTION` at 6,141 across 1,962 CRs, sections at 1,621, and dynamic Spec nodes at seven |
