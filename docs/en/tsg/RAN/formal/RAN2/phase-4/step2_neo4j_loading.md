# Step 2. Generate JSON-LD and load the CR graph into Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-4/step2_neo4j_loading.md)

## Overview

Convert the parsed RAN2 Change Requests (CRs) into JSON-LD instances and load them into Neo4j. The loader creates CRPack nodes, adds properties to CR nodes, and establishes CRPack–CR membership, cross-spec impact, and section–CR relationships. Counts below describe recorded runs. Check local results for your own scope.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 2-1 | Generate JSON-LD instances | Complete |
| 2-2 | Load into Neo4j | Complete |

---

## Stage 2-1. Generate JSON-LD instances

### Inputs

- `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json`
- `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cr_documents.json`
- Phase 1 and 3 JSON-LD under `ontology/output/tsg/RAN/formal/instances/phase-{1,3}/RAN2/`

### Generation order

| Order | Instance | Count | Reference input |
|-------|----------|-------|-----------------|
| 1 | CRPack | 602 | Cover Sheets. Of 603 candidate packs, keep those with member CRs |
| 2 | CR extension | 5,939 | Match Phase 1 CRs |
| 3 | Section extension | 3,798 | Match Phase 3 sections |
| 4 | Dynamic Spec | 42 | Specifications absent from the Phase 1 Spec inputs |

### Match clausesAffected to modifiesSection

- Combine each CR's `spec_number`, read from its filename and form and checked against the TSG CR sheet, with `clausesAffected` from the CR form table to derive a `sectionId`.
- Match the ID against the Phase 3 section instances. A match creates a `MODIFIES_SECTION` relationship.

### Results

| File | Instances |
|------|-----------|
| crpacks.jsonld | 602 |
| cr_extensions.jsonld | 5,939 |
| section_extensions.jsonld | 3,798 |
| spec_dynamic.jsonld | 42 |
| **Total** | **10,381** |

### Output

`ontology/output/tsg/RAN/formal/instances/phase-4/RAN2/`

---

## Stage 2-2. Load into Neo4j

### RAN2 Neo4j configuration

- Port **7688**
- `bolt://localhost:7688`

### Load order (Spec §10)

| Order | Task | Description |
|-------|------|-------------|
| 1 | Create indexes | Index `crPackId` |
| 2 | Load CRPack nodes | Use `MERGE` (602 nodes) |
| 3 | Load dynamic Spec nodes | Use `MERGE` for 42 specifications absent from Phase 1 |
| 4 | Ensure the CR label and merge duplicate backfill nodes | Correct gaps in Phase 1 classification |
| 5 | Extend CR data properties | Use `SET` for `reasonForChange`, `summaryOfChange`, and related properties |
| 6 | Link CRPack and CR | `BELONGS_TO_CR_PACK` and its inverse `HAS_CR` (5,939 each) |
| 7 | Add cross-spec impact | `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC` (2,319 + 110 + 73) |
| 8 | Connect sections and CRs | `MODIFIES_SECTION` and its inverse `MODIFIED_BY_CR` (12,732 each) |
| 9 | Reconcile | Remove loader-owned nodes, edges, and properties absent from the current inputs |
| 10 | Delete empty CRPacks | Spec §13.1 |

### Nodes

| Node | Operation | Count | Properties |
|------|-----------|-------|------------|
| CRPack | MERGE | 602 | `crPackId`, `tsgMeeting` |
| Spec (dynamic) | MERGE | 42 | ID `tdoc:spec/<number>` |
| CR | SET (extend) | 5,939, all with `reasonForChange` | Adds `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved` |

### Relationships

| Relationship | Description | Direction | Count |
|--------------|-------------|-----------|-------|
| `BELONGS_TO_CR_PACK` | CR to CRPack | Forward | 5,939 |
| `HAS_CR` | CRPack to CR | Inverse | 5,939 |
| `AFFECTS_CORE_SPEC` | CR to Spec (Core) | Forward | 2,319 |
| `AFFECTS_TEST_SPEC` | CR to Spec (Test) | Forward | 110 |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | Forward | 73 |
| `MODIFIES_SECTION` | CR to Section | Forward | 12,732 |
| `MODIFIED_BY_CR` | Section to CR | Inverse | 12,732 |

The 5,939 membership relationships in each direction match the number of CR extensions. If a CR has no CR document and appears only on the cover, it becomes a `hasCR` member only when the TSG meeting CR sheet assigns it to the pack. `R2-1813223` appears on the cover but not in the CR sheet rows for `RP-181941`, so it was left out. Of the 603 pack candidates, RP-232569 had zero members and was omitted to honor the `hasCR` cardinality of 1..* (Spec §6). Its CR belongs to RP-232667, which was resubmitted at RAN #101.

### Design decisions

#### Extend CR nodes with SET

The loader uses `MERGE` with `tdocNumber` to find or create the CR node. It then sets the three properties parsed from the CR document. If Phase 1 already created the node, this adds properties while preserving Phase 1 relationships such as `SUBMITTED_BY` and `RELATED_TO`. If the CR is absent from the Phase 1 TDoc List, this creates a node marked `_createdBy = 'phase-4-backfill'`.

```cypher
MERGE (c:CR {tdocNumber: cr.tdocNumber})
ON CREATE SET c._createdBy = 'phase-4-backfill'
SET c.reasonForChange = cr.reasonForChange,
    c.summaryOfChange = cr.summaryOfChange,
    c.consequencesIfNotApproved = cr.consequencesIfNotApproved
```

The Phase 1 loader sets `clausesAffected` from the TDoc List. This step uses the CR form's `clausesAffected` only to create `MODIFIES_SECTION` edges.

> **Backfill and query coverage.** A CR absent from the TDoc List starts with no title, `MODIFIES` edge, or `RELATED_TO` edge from that list. Queries by specification or work item would skip it. To support those queries, `fill_backfill_form` in `scripts/tsg/RAN/formal/common/cr_backfill_form.py` reads `title`, `spec_number`, and `work_item` from `cr_documents.json`. It applies only to backfill nodes without the `:Tdoc` label. It fills an empty title and sets `titleSource = 'cr-form'`. It adds edges only when the target `Spec {id}` or `WorkItem {id}` already exists under the same ID scheme as Phase 1. The edges are marked `_createdBy = 'phase-4-backfill'`. A dry run counts missing targets instead of creating them.

#### Distinguish the three types of cross-spec impact

The loader reads the Core, Test, and O&M categories in the CR's “Other specs affected” field and creates a relationship for each category. This lets competency questions filter by type of impact.

#### Dynamic Spec nodes

A specification referenced by a CR but missing from Phase 1 is merged using the Phase 1 ID convention, `tdoc:spec/<number>`. Using `specNumber` as the merge key would create a second hub when Phase 1 later loaded the same specification by `id`. If a hub with the same number already exists without an `id`, the loader assigns the ID and reuses the hub. The recorded load created 42, including references across working groups. A corrected input can leave an old dynamic hub after its edges are removed. Reconciliation drops that hub only if it appears in neither the Phase 1 list nor the current input and has no remaining edges. Hubs still used by another stage, for example via an email-layer `ANCHORS` edge, stay in place.

#### Merge duplicate backfill nodes

Backfill CR nodes do not have the Phase 1 identity, namely the `:Tdoc` label and `id`. If Phase 1 later loads the same `tdocNumber`, `MERGE (t:Tdoc {id})` creates a second node. Then `MATCH (c:CR {tdocNumber})` finds both, duplicating edges and properties. Immediately after ensuring the CR label, the loader merges each such backfill node into the matching `:Tdoc` with the same `tdocNumber`. It moves edges created by other stages, such as email-layer `ANCHORS`, and drops duplicates if the canonical node already has an edge with the same type, endpoint, and properties. If there is more than one possible canonical node, it counts the ambiguity and leaves those nodes unchanged. `--dry-run` counts candidate merges and reconciliation changes without writing to the graph. The recorded graph check found zero pairs to merge.

#### Remove CR labels when documents leave the input

> **Reconciliation.** `ensure_cr_labels` adds `:CR` to the Phase 1 TDoc nodes named in the current CR records. The label would outlive an input that later drops the CR, so the last reconciliation step removes it when all conditions are met. The node has `:Tdoc:CR`, its Phase 1 TDoc List Type is outside `PHASE1_CR_TYPES` (`CR`, `draftCR`, `pCR`, matching Phase 1 `CR_TYPES`), and it appears in neither the current CR records nor a pack cover membership row. The label stays if the current input includes the CR even when its Type is `other`. Label removal follows other reconciliation queries, which still match `(cr:CR)`. The log's `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` line reports the number removed. A previous RAN2 run removed the `:CR` label from R2-1813524 and R2-2111246, both classified as `LS in`. Both nodes retained their `:LS` labels.

#### Batch writes

Use batches of 500 records per transaction, following the Phase 2 and 3 pattern.

### Check CR extensions against parsed documents

In the recorded run, all 5,939 unique parsed CRs matched and extended Phase 1 CR nodes, with zero backfill nodes. If a CR is absent from Phase 1, the loader uses `MERGE` to create it, marks it `_createdBy = 'phase-4-backfill'`, and applies the same properties. Check the `CR_in_pack` metric after loading.

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/03_generate_cr_jsonld.py` | Generate JSON-LD instances |
| `scripts/tsg/RAN/formal/RAN2/phase-4/neo4j/01_load_cr_ontology.py` | Load the CR ontology into Neo4j |

## Run the scripts

```bash
# 1. Generate JSON-LD
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/03_generate_cr_jsonld.py

# 2. Load into Neo4j
python scripts/tsg/RAN/formal/RAN2/phase-4/neo4j/01_load_cr_ontology.py
```

## Change history

| Date | Change |
|------|--------|
| 2026-04-01 | Generated 8,024 JSON-LD instances in four files |
| 2026-04-01 | Loaded 550 CRPack nodes, 5,545 CR extensions, and 46 dynamic Spec nodes |
| 2026-04-01 | Created three types of cross-spec links (2,183 + 111 + 73) |
| 2026-04-01 | Created 11,386 section–CR links and their inverses |
| 2026-09-23 | Recounted the loaded graph. CRPack changed from 550 to 561. The loader uses only `crPackId` and `tsgMeeting`, so the documentation dropped `release` and `crCount`. BELONGS/HAS changed from 5,557 to 5,664, AFFECTS from 2,183 + 111 + 73 to 2,192 + 109 + 73, MODIFIES from 11,365 to 12,294, section extensions from 1,747 to 3,742, and dynamic Spec nodes from 46 to 40. Updated the CR extension example to match the loader's `MERGE` and three property writes |
| 2026-10-16 | RAN2 Neo4j on port 7688 after reparsing recorded 598 CRPack nodes, 5,937 CR extensions, 3,795 section extensions, 42 dynamic Spec nodes, 5,938 BELONGS/HAS each, 2,315 + 110 + 73 AFFECTS, and 12,697 MODIFIES |
| 2026-10-16 | After selecting packs by TSG meeting TDoc List disposition rank, the graph had 600 CRPack nodes, all with `tsgMeeting`, and no empty packs. BELONGS/HAS reached 5,937 each after excluding cover-only `R2-1813223`. No CR belonged to two packs. MODIFIES remained 12,697 across 4,577 CRs |
| 2026-10-16 | After Phase 4 corrected CR identities, the RAN2 Neo4j graph on port 7688 showed MODIFIES/MODIFIED_BY increasing from 12,697 to 12,703 across 4,577 to 4,579 CRs, section extensions from 3,795 to 3,798, and total instances from 10,372 to 10,377. The generation log recorded 12,700 exact section resolutions, 3 later editions, 3,532 missing specifications, and 302 missing sections |
| 2026-10-17 | A Phase 4 rerun with `cr_form_slot` filling empty fields by position increased `summaryOfChange` from 5,935 to 5,936 (R2-2006178) and `clausesAffected` from 5,919 to 5,920 (R2-2206883). MODIFIES/MODIFIED_BY rose from 12,703 to 12,712 across 4,579 to 4,580 CRs. Section extensions remained 3,798. Generation logged 12,709 exact resolutions, 3 later editions, 3,532 missing specifications, and 302 missing sections |
| 2026-10-17 | A Phase 4 rerun with `cr_other_wg` read RAN2 CRs filed in another WG's slot. RAN2 Neo4j on port 7688 showed CRPack rising from 600 to 602 (`RP-190561` and `RP-191427`, both with `tsgMeeting`). CR extensions, BELONGS_TO_CR_PACK, and HAS_CR each rose from 5,937 to 5,939. AFFECTS_CORE_SPEC rose from 2,315 to 2,319 and AFFECTS_TEST/OM stayed at 110 and 73. MODIFIES/MODIFIED_BY stayed at 12,712 across 4,580 CRs because Phase 3 lacked sections for the two CRs' specification, 36.300. Missing specification resolutions increased from 3,532 to 3,538 and other categories held steady. CQ 15/15 PASS |
| 2026-10-20 | After refining `cr_clause`, RAN2 Neo4j on port 7688 showed MODIFIES/MODIFIED_BY rising from 12,712 to 12,732 across the same 4,580 CRs. Section extensions remained at 3,798. Generation logged exact resolutions rising from 12,709 to 12,729, later editions holding at 3, missing specifications falling from 3,538 to 3,485, and missing sections falling from 302 to 96 |
| 2026-10-21 | A further `cr_clause` rerun on RAN2 Neo4j port 7688 kept MODIFIES/MODIFIED_BY at 12,732 across 4,580 CRs and section extensions at 3,798. Exact resolutions stayed at 12,729 and later editions at 3. Missing specifications changed from 3,485 to 3,489 and missing sections from 96 to 95. CQ 15/15 PASS |
