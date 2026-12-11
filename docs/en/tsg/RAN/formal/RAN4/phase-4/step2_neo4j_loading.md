# RAN4 Phase 4, Step 2: Generate JSON-LD and Load Neo4j

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-4/step2_neo4j_loading.md)

## Overview

Convert parsed CRs to JSON-LD instances and load them into Neo4j (port 7690).

## Step 2-1: Generate JSON-LD Instances

### Script

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/03_generate_cr_jsonld.py`

### Reference Data

| Source | Count | Purpose |
|--------|-------|---------|
| Phase 1 Tdoc (`tdocs.jsonld`, types `tdoc:CR` and `tdoc:Tdoc`) | 169,432 | Match existing Tdocs |
| Phase 1 Spec (`specs.jsonld`) | 334 | Resolve cross-specification references |
| Phase 3 Section (queried directly from Neo4j, release-keyed) | 77,895 | Match modifiesSection targets |

### Generated Instances

| File | Instances | Size |
|------|-----------|------|
| crpacks.jsonld | 1,328 | 586 KB |
| cr_extensions.jsonld | 13,952 | 15,301 KB |
| section_extensions.jsonld | 18,334 | 3,005 KB |
| spec_dynamic.jsonld | 43 | 5 KB |
| **Total** | **33,657** | |

### Matching Statistics

| Metric | Count |
|--------|-------|
| CRs matched to Phase 1 | 13,948 |
| CRs unmatched in Phase 1 (to backfill) | 4 |
| CR packs skipped because they had no members | 3 (RP-182836, RP-182837, and RP-190679) |
| Dynamically created Spec nodes | 43 |
| Section resolution | exact 38,142, fallback-fwd 42, fallback-le 125, drop-nosec 1,581, drop-nospec 9,154 |

Count matches against the original Phase 1 set **before** backfilling. Counting after the backfill would make the unmatched count zero by definition rather than measuring coverage.

### Two Sources for CR Pack Membership

Pack membership comes from both the CR rows in the cover table and the CR document's pack directory (`cr_pack_id` becomes `belongsToCRPack` in the CR extension). The generator uses the **union of both sources** to build packs and their `hasCR` relationships. Using only cover rows could omit a pack with malformed cells while CR extensions still point to that pack. For example, RP-233372 was previously omitted because its TD# cell included its meeting description (`R4-2321075Chicago,US,November13-17,2023`). The cover parser now uses only the part of the cell that matches `R4-\d{7}` (Step 1).

Resolve two kinds of conflicting ownership before using this union.

- **CRs with two memberships**: `belongsToCRPack` is functional (`0..1`), so a CR can have at most one pack. Use the CR document's `cr_pack_id` after deduplication by TSG outcome (Step 1), or the first pack that contains it if no such ID is available. `hasCR` records only the inverse of this selected membership. RP-182836, RP-182837, and RP-190679 were direct TSG submissions under RP numbers and do not independently produce CR records. The R4 numbers in their filenames (R4-1816555, R4-1815562, and R4-1902678) belong to RP-182359 and RP-190403. The three direct submission directories have zero CR members, so the generator skips those packs.
- **Cover rows whose numbers disagree with their files**: Eighteen cover rows list a different Tdoc number than a CR file in the same pack with matching Spec and CR number. Examples are a typo in RP-233332, where CRs 0675–0678 use R4-2318980–83 on the cover but R4-2318990–93 in the filenames, and references to older revisions. Using the cover number could attach an unrelated draft CR, TR pCR, or discussion document. Use the file identity (Spec, CR number, and Tdoc number) and exclude the conflicting cover as membership evidence. No membership is based only on a cover row without a CR file. The file in `R4-2511845/` under RP-252400 starts with `Rev of R4-2509437 …`, but the previous number is not its identity. It produces the R4-2511845 record (38.755 CR 0002), as explained in Step 1.

### Resolve clausesAffected to Sections

The `clausesAffected` cell is free text (for example, `Tables A.5.5.1.1-4`, `A.7.3.1.1 - 3`, or `6.2E.3F.1~6`). `clause_candidates` in `scripts/tsg/RAN/formal/common/cr_clause.py` reads clause numbering for the main text (`N.N…`) and annexes (`A.N…`). A table's `-N` suffix and a range marker do not continue the section number, so `A.5.5.1.1-4` becomes `A.5.5.1.1`. The earlier parser concatenated it into `A.5.5.1.14` and created links to ten unrelated Rel-19 sections. The CR release selects a release-keyed Section, first with an `exact` match and then with a release `fallback`. If a hyphen connects the label and the number (`Annex-A`, `Annex-H`, or `…, Annex-C`), strip the attach point with the label. Otherwise the leading character check treats `A` as part of a larger identifier and omits that annex. This spelling occurred only in RAN4.

## Step 2-2: Load Neo4j

### Script

`scripts/tsg/RAN/formal/RAN4/phase-4/neo4j/01_load_cr_ontology.py`. The `--dry-run` option counts the changes from deduplication and reconciliation without writing to the graph.

### Loading Order (Design Specification §10)

1. Create the CRPack.crPackId index.
2. Create CRPack nodes.
3. Create dynamic Spec nodes. Use the Phase 1 key format (`tdoc:spec/<number>`) and accept an existing hub with the same number and no `id`.
4. Ensure the `:CR` label on the appropriate `:Tdoc` nodes, then merge backfill duplicates.
5. Add CR properties: `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved`.
6. Create the paired `BELONGS_TO_CR_PACK` and `HAS_CR` relationships.
7. Create `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC` relationships to Spec hubs only (`specRelease IS NULL`).
8. Create the paired `MODIFIES_SECTION` and `MODIFIED_BY_CR` relationships.
9. Reconcile the loader's nodes, relationships, and properties by removing those absent from the input.
10. Delete empty CR packs (design specification §13.1).

### Ownership and Reconciliation

This loader owns CRPack nodes, `BELONGS_TO_CR_PACK`/`HAS_CR`, `AFFECTS_*_SPEC`, CR-originated `MODIFIES_SECTION`/`MODIFIED_BY_CR`, CR nodes with `_createdBy='phase-4-backfill'`, and CR form properties. A `MERGE` alone leaves records from older inputs, so the loader reconciles these elements with the current JSON-LD after loading. Matching `AFFECTS_*_SPEC` targets by `specNumber` alone can attach them to release-keyed variants and imply that a CR changed releases it did not name. Reconciliation removes any such relationships to a non-hub Spec regardless of input. When a change to the parser removes a previously discovered specification number, its dynamic Spec node can outlive the last relationship. Reconciliation removes a hub only when it appears in neither Phase 1 nor the current input and has no relationships. Relationships such as Email `ANCHORS` show that another phase still uses the node, so the hub remains.

> A backfill CR absent from the Phase 1 TDoc List can lack a title, `MODIFIES`, and `RELATED_TO`, causing queries by specification or Work Item to miss it. `fill_backfill_form` in `scripts/tsg/RAN/formal/common/cr_backfill_form.py` fills those fields with title, spec_number, and work_item from `cr_documents.json`. It writes only to backfill nodes without the `:Tdoc` label. It fills an empty title and records `titleSource = 'cr-form'`. It creates relationships only to existing `Spec {id}` and `WorkItem {id}` nodes using Phase 1 IDs and adds `_createdBy = 'phase-4-backfill'`. Missing targets are counted in the dry run without creating nodes.

### Merge Duplicate Backfill Nodes

A backfill CR does not have the Phase 1 identity (`:Tdoc` label and `id`). If Phase 1 later loads a Tdoc with the same tdocNumber, `MERGE (t:Tdoc {id})` cannot find the earlier node and creates a second one. A subsequent `MATCH (c:CR {tdocNumber})` matches both and duplicates relationships and properties. Before loading, merge that backfill into the Tdoc. Move relationships from other phases, such as Email ANCHORS, to the Tdoc and discard an edge when the Tdoc already has the same relationship type, target, and properties. If there are two or more possible Tdoc matches, count the ambiguity and leave the nodes alone.

The first recorded merge combined 423 duplicate pairs, moved 1,175 relationships created in other phases, discarded zero duplicate edges, and found zero ambiguous matches.

### Remove :CR Labels Outside the Input

> `ensure_cr_labels` adds `:CR` to each Phase 1 Tdoc referenced by a CR record in the input. If a document is later removed from the input, the label remains until the final reconciliation step. Reconciliation removes it from a `:Tdoc:CR` when the Phase 1 TDoc List type is outside `PHASE1_CR_TYPES` (`CR`, `draftCR`, and `pCR`, corresponding to Phase 1's `CR_TYPES`) and the document is absent from both the CR input and the pack-cover membership rows. It retains a label for type `other` when the document is still an input CR. Apply this removal after the other pruning steps, which match `(cr:CR)`. The `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` log entry counts removals. The RAN4 run removed three labels from discussion documents (R4-2119840, R4-2008959, and R4-2215129). It kept all 501 `:Tdoc:CR` nodes with type `other` because they were input CRs and had pack memberships and CR form properties.

### Recorded Load Results

These results are from the reconciliation that removed CR labels from three discussion documents outside the input. They describe a later run than the 77,909 count in the README and Step 3.

| Metric | Count |
|--------|-------|
| CRPack nodes | 1,328 (input and graph match) |
| CRPack nodes without tsgMeeting | 0 |
| CR nodes / distinct tdocNumber | 77,906 / 77,906 |
| CR with reasonForChange | 13,945 |
| CR with summaryOfChange | 13,926 |
| CR with consequencesIfNotApproved | 13,920 |
| BELONGS_TO_CR_PACK / HAS_CR | 13,952 / 13,952 |
| AFFECTS_CORE_SPEC | 1,669 |
| AFFECTS_TEST_SPEC | 7,136 |
| AFFECTS_OM_SPEC | 1 |
| MODIFIES_SECTION / MODIFIED_BY_CR | 38,102 / 38,102 |
| Total Spec nodes | 501 (377 hubs: 334 Phase 1 and 43 dynamic, plus 124 release-keyed variants) |
| Backfill CR nodes | 4 (not covered by Phase 1, no duplicates) |

The 13,952 `BELONGS_TO_CR_PACK` edges match the number of CR documents. No pack membership came from a cover row alone, so the loader added none from `hasCR` in `crpacks.jsonld`.

> The one `AFFECTS_OM_SPEC` relationship links R4-1907651 (37.105 CR 0143 rev 1, RP-191262) to the 37.145-2 Spec hub. The CR form's O&M Specifications row names `TS/TR 37.145-2 CR 0110` and marks the impact column with X. CR 0110 is the companion CR number for 37.145-2, not the source CR's number 0143. Of 13,952 distinct CRs, this is the only entry naming an O&M specification.

Immediately after loading, `--dry-run` reported zero remaining duplicate merges or reconciliation changes.

### Technical Notes

- `max_connection_pool_size=1` prevents deadlocks during large batch merges.
- `execute_write` retries deadlocked transactions.
- A batch size of 300 reduces the frequency of deadlocks.
- Count distinct input pairs before reporting the number of imports. Using `count(*)` after `UNWIND` counts repeated pairs and can inflate the reported graph total.
