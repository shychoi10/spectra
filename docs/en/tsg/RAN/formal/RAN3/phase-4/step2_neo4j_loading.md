# Step 2: Generate JSON-LD and load Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-4/step2_neo4j_loading.md)

## Overview

Convert the parsed RAN3 Change Request (CR) results to JSON-LD and load them into Neo4j. Create CRPack nodes, extend CR node properties, and add links between packs and CRs, links for impact across specifications, and links between Sections and CRs.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 2-1 | Generate JSON-LD instances | Complete |
| 2-2 | Load Neo4j | Complete |

---

## Stage 2-1: Generate JSON-LD instances

### Input

- `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json`
- `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cr_documents.json`
- Phase 1 and 3 JSON-LD (`ontology/output/tsg/RAN/formal/instances/phase-{1,3}/RAN3/`)

### Generation order

| Order | Instance | Count | Reference data | Validation ID |
|------:|----------|------:|----------------|---------------|
| 1 | CRPack | 463 | Cover sheets and packs discovered from directories without a cover, with at least one member CR | P4-V03 |
| 2 | CR extension | 3,038 | All parsed CRs (P4-V01) | P4-V04 |
| 3 | Section extension | 3,972 | Match Phase 3 Sections. See P4-V06 for the modifiesSection count. | — |
| 4 | Dynamic Spec | 11 | Specs absent from Phase 1 | P4-V05 |

### Match clausesAffected to modifiesSection

- Match the parsed `spec_number` and `release` together with `clausesAffected` from the CR form to a Section in that release. For the spec number, [Step 1](step1_cr_parsing.md) explains how the filename and form header are compared with the TSG CR worksheet.
- Create a MODIFIES_SECTION edge when a Phase 3 Section instance matches.

### Output

`ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/`

---

## Stage 2-2: Load Neo4j

### RAN3 Neo4j configuration

- Port: **7689**
- `bolt://localhost:7689`

### Load order (Spec §10)

| Order | Task | Details |
|------:|------|---------|
| 1 | Create indexes | crPackId |
| 2 | Create CRPack nodes | MERGE (463) |
| 3 | Create dynamic Spec nodes | MERGE (11 specs absent from Phase 1) |
| 4 | Ensure CR labels and merge duplicate backfill nodes | Correct Phase 1 classifications. |
| 5 | Extend CR data properties | SET reasonForChange, summaryOfChange and related properties. |
| 6 | Link CRPack and CR | BELONGS_TO_CR_PACK and HAS_CR in both directions (3,038). |
| 7 | Add impacts across specifications | AFFECTS_CORE/TEST/OM_SPEC (2,068 + 29 + 40). |
| 8 | Link Section and CR | MODIFIES_SECTION and MODIFIED_BY_CR in both directions (10,064). |
| 9 | Reconcile | Remove nodes, edges and properties owned by this loader and absent from the input. |
| 10 | Remove empty CRPack nodes | Spec §13.1 |

### Nodes

| Node | Operation | Count | Properties |
|------|-----------|------:|------------|
| CRPack | MERGE | 463 | crPackId, tsgMeeting (all 463) |
| Spec (dynamic) | MERGE | 11 | id `tdoc:spec/<number>` |
| CR | SET extensions | 3,038 (all with reasonForChange) | Add reasonForChange, summaryOfChange and consequencesIfNotApproved. |

### Relationships

| Relationship | Description | Direction | Count |
|--------------|-------------|-----------|------:|
| `BELONGS_TO_CR_PACK` | CR to CRPack | Forward | 3,038 |
| `HAS_CR` | CRPack to CR | Reverse | 3,038 |
| `AFFECTS_CORE_SPEC` | CR to Spec (Core) | Forward | 2,068 |
| `AFFECTS_TEST_SPEC` | CR to Spec (Test) | Forward | 29 |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | Forward | 40 |
| `MODIFIES_SECTION` | CR to Section | Forward | 10,064 |
| `MODIFIED_BY_CR` | Section to CR | Reverse | 10,064 |

### Design decisions

#### Extend CR node properties with SET

Use `MERGE` on tdocNumber for a CR node and SET the three properties from the CR document. If Phase 1 already created the node, preserve its existing relationships such as SUBMITTED_BY and RELATED_TO. Otherwise, create a node for the CR outside the Phase 1 TDoc List and set `_createdBy = 'phase-4-backfill'`.

```cypher
MERGE (c:CR {tdocNumber: cr.tdocNumber})
ON CREATE SET c._createdBy = 'phase-4-backfill'
SET c.reasonForChange = cr.reasonForChange,
    c.summaryOfChange = cr.summaryOfChange,
    c.consequencesIfNotApproved = cr.consequencesIfNotApproved
```

The Phase 1 loader sets `clausesAffected` from the TDoc List. Phase 4 uses the CR document's clausesAffected only to create `MODIFIES_SECTION` edges.

> A backfilled CR has no Phase 1 TDoc List entry and initially lacks the title, `MODIFIES` and `RELATED_TO` from that list. Queries by spec or work item would omit it. `fill_backfill_form` in `scripts/tsg/RAN/formal/common/cr_backfill_form.py` uses the form's title, spec_number and work_item in `cr_documents.json` to fill those gaps. It writes only to backfill nodes without the `:Tdoc` label and sets a title only if missing, marking it with `titleSource = 'cr-form'`. It writes edges only to existing `Spec {id}` and `WorkItem {id}` using Phase 1 IDs, and marks the edges with `_createdBy = 'phase-4-backfill'`. It does not create missing targets. The dry run counts those targets.

#### Separate the three cross-specification relationships

Classify the CR's Other specs affected field into Core, Test and O&M. Create separate relationships so CQs can filter by impact type.

#### Dynamic Spec nodes

When a CR refers to a Spec not in Phase 1, MERGE it with the Phase 1 key `id = tdoc:spec/<number>`. MERGE by `specNumber` alone could create a duplicate hub when Phase 1 later loads the same ID. Adopt an existing legacy hub that has the number but no ID by assigning it the ID first. RAN3 creates 11 such dynamic Specs because its interface specifications reference other WGs. Reconciliation removes a dynamic hub that no longer appears in Phase 1 or the current input if it has no edges. Hubs with edges such as email `ANCHORS` are still used by another stage and remain.

#### Align CR extensions with parsed records

All 3,038 unique parsed CRs are extended and linked to a CRPack. Phase 4 backfills 24 absent from the Phase 1 TDoc List and marks them with `_createdBy: phase-4-backfill`. Reconciliation keeps a stale backfill node if it has email `ANCHORS`. If the graph has a `:Tdoc` with the same number, the merge step moves its edges there. This happened to R3-186101, a TP referenced in R3-187278's change summary. It remains only as a Phase 6 backfill `:Tdoc`. The graph's 24 Phase 4 backfilled CRs match JSON-LD.

#### Merge duplicate backfill nodes

Backfill CR nodes lack the Phase 1 identity (`:Tdoc` label and `id`). A later `MERGE (t:Tdoc {id})` cannot find the backfill node and creates another node. `MATCH (c:CR {tdocNumber})` can then match both, duplicating the edges and properties. After ensuring CR labels, merge such nodes into the `:Tdoc` with the same tdocNumber. Move edges of other stages such as email ANCHORS to that node, omitting duplicates with the same type, endpoint and properties. If multiple candidate `:Tdoc` nodes exist, leave them unchanged and count the ambiguous case. `--dry-run` counts merges and reconciliation changes without writing. The measured graph had zero eligible pairs, with R3-186101 already merged as noted above.

#### Stale CR labels

> `ensure_cr_labels` labels the Phase 1 TDocs identified by the CR input. To remove a stale label when that input changes, reconciliation removes `:CR` from a `:Tdoc:CR` whose Phase 1 Type is outside `PHASE1_CR_TYPES` (`CR`, `draftCR` and `pCR`, matching Phase 1 `CR_TYPES)) and whose record is absent from both current CR input and pack-cover member rows. Type `other` can still retain the label when present in CR input. Run this after other pruning, which matches `(cr:CR)`. Look for the count of removed labels for out-of-input, non-CR Phase 1 Types in the load log. RAN3 removed the label from R3-245800, R3-197688, R3-207016 and R3-253949, all Type `other`.

#### Batching

Query 500 input records at a time. Run the full load and reconciliation in one transaction. Check that required relationship counts match the input before committing. Roll back the transaction on an error. Create indexes separately.

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/03_generate_cr_jsonld.py` | Generate JSON-LD instances |
| `scripts/tsg/RAN/formal/RAN3/phase-4/neo4j/01_load_cr_ontology.py` | Load the CR ontology into Neo4j |

## Run

```bash
# 1. Generate JSON-LD
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/03_generate_cr_jsonld.py

# 2. Load Neo4j
python scripts/tsg/RAN/formal/RAN3/phase-4/neo4j/01_load_cr_ontology.py
```

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Generated JSON-LD (405 CRPacks, 2,966 CR extensions and 12 dynamic Specs). |
| 2026-06-12 | Reparsed after generalizing the release hierarchy. Unique CRs in files fell from 2,966 to 2,959 and there were 3,723 release-keyed Section extensions. Selectively synced MODIFIES_SECTION in the graph from 8,552 to 9,144, with 781 release-key reassignments and 592 net additions, preserving inverse edges. Deferred the full CR node refresh. |
| 2026-04-06 | Loaded 405 CRPacks, 2,577 CR extensions and 12 dynamic Specs into Neo4j. |
| 2026-04-06 | Created three kinds of cross-specification edges (1,855 + 28 + 40). |
| 2026-04-06 | Created bidirectional Section and CR edges (7,688). |
| 2026-09-23 | Recounted Neo4j: CRPacks 405 to 438 (properties crPackId and tsgMeeting only, so removed release and crCount from the document), CR extensions 2,577 to 2,959, BELONGS/HAS 2,568 to 2,959, AFFECTS 1,855+28+40 to 2,020+29+40, MODIFIES 7,688 to 9,352, and 3,771 Section extensions. Aligned the Cypher example with the loader's MERGE and three properties. |
| 2026-10-16 | Recounted after corpus reparse: CRPacks 433 to 465 (with tsgMeeting 428 to 452), CR extensions 2,956 to 3,039, AFFECTS_CORE 2,024 to 2,068, MODIFIES_SECTION 9,831 to 10,028, and Section extensions 3,920 to 3,948. Duplicate backfill pairs fell from one to zero after merging R3-186101. |
| 2026-10-16 | Reran Phase 4 to select packs using TSG decisions. Neo4j CRPacks fell from 465 to 463 (all with tsgMeeting, no empty packs), and CR extensions and BELONGS/HAS from 3,039 to 3,038. No CR belonged to two packs. MODIFIES_SECTION stayed 10,028, AFFECTS stayed 2,068+29+40, and backfills stayed 24. The prior `cr_documents.json` and `cover_sheets.json` already had these counts, and the rerun changed no memberships. |
| 2026-10-16 | Reran Phase 4 with CR identity corrections. RAN3 Neo4j (7689) MODIFIES/MODIFIED_BY fell from 10,028 to 10,026 (2,398 to 2,397 CRs), and Section extensions from 3,948 to 3,946. Generation logged 9,936 exact clause matches, 89 to earlier versions, one to a later version, 2,255 with no Spec, and 272 with no clause. |
| 2026-10-20 | Reran with revised `cr_clause` rules. On Neo4j 7689, MODIFIES/MODIFIED_BY rose from 10,026 to 10,029 (still 2,397 CRs); Section extensions rose from 3,946 to 3,947. Exact clause matches rose from 9,936 to 9,939, earlier matches stayed 89 and later matches one, missing Specs fell from 2,255 to 2,242 and missing sections from 272 to 133. |
| 2026-10-21 | Reran with another `cr_clause` update. On Neo4j 7689, MODIFIES/MODIFIED_BY rose from 10,029 to 10,064 (still 2,397 CRs) and Section extensions from 3,947 to 3,972. Exact matches rose from 9,939 to 9,974, earlier matches stayed 89 and later matches one, missing Specs stayed 2,242, and missing sections rose from 133 to 134. Dynamic Specs fell from 12 to 11 because 38.373 was added to Phase 1 `specs.jsonld`. All 15 CQs passed. |
