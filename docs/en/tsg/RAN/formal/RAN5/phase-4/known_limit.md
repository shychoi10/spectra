# RAN5 Phase 4: Known Limits

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-4/known_limit.md)

## Current Implementation and Coverage of This Record

The rest of this page preserves earlier parsing measurements, graph counts, and processing decisions. The current parser copies the CR form's `title` and `work_item` into `cr_documents.json`. The loader uses `cr_backfill_form` to fill titles and add `MODIFIES` and `RELATED_TO` links to existing Spec and WorkItem nodes for backfill CRs without a Phase 1 Tdoc. Phase 1 nodes continue to use the TDoc List. If a target node is missing or inputs conflict, the loader neither creates an arbitrary node nor chooses arbitrarily between the values. This enhancement is distinct from restoring `PRESENTED_AT` and `SUBMITTED_BY`. Measure the current inputs and graph separately to determine which gaps remain. See [Step 2: CR Property Extensions](step2_neo4j_loading.md#3-extend-cr-properties) for the current behavior and limits.

## Earlier Measurements and Processing Decision

**State at the time**: 3,585 of 59,672 CR nodes were Phase 4 backfills without a title or paths to Meeting, Company, or WorkItem (§2.2). Sample CQs verified the remaining functions.

---

## 1. Findings

The earlier RAN5 Phase 4 output (`ontology/output/tsg/RAN/formal/parsed_cr/RAN5/cr_documents.json`) omitted four fields.

- `meeting`
- `source`
- `work_item`
- `title`

The CR nodes sourced from the Phase 1 TDoc List could supply the information through relationships. The 3,585 Phase 4 backfill nodes lacked those paths (§2.2).

---

## 2. Impact

### 2.1 Qdrant ran5_cr_chunks (Vector Search)

The enriched payloads showed the following results in a sample of 100.

- title: 100/100 (cover sheet and Phase 1)
- source: 100/100 (cover sheet)
- workItem: 100/100 (cover sheet)
- crNumber: 98/100 (Phase 4 cr_documents)
- 18 keys total, matching the schema used for RAN1–4

### 2.2 Neo4j RAN5 CR Nodes (Knowledge Graph)

| Field | Populated / total | Source |
|-------|------------------:|--------|
| `title` | **56,087 / 59,672 (94.0%)** | Phase 1 (TDoc List) |
| `source` | 0 / 59,672 | — |
| `workItem` | 0 / 59,672 | — |
| `meeting` | 0 / 59,672 | — |

**Interpretation**: Phase 1 supplied the titles. The 3,585 nodes without titles were the same 3,585 Phase 4 backfill nodes (with `_createdBy`) that were absent from the Phase 1 TDoc List. The other three fields were absent as node properties, but equivalent information could be retrieved through the paths **CR↔Tdoc↔Meeting, CR↔Tdoc↔Company, and CR↔WorkItem**. Those paths (`PRESENTED_AT`, `SUBMITTED_BY`, and `RELATED_TO`) were available among the 56,087 nodes with titles. None of the 3,585 backfill nodes had any of the three relationships.

### 2.3 CQ Validation

- RAN5 Phase 4: **15/15 PASS**
- RAN5 Phase 8 (CR vector database): **6/6 PASS**

The sample CQs passed without detecting the missing titles and paths across the 3,585 backfill nodes.

---

## 3. Root Cause

In RAN1–4, the cover-sheet parser (`scripts/tsg/RAN/formal/RAN{1-4}/phase-4/cr-parser/01_parse_cover_sheets.py`) supplies the four fields in a separate `cover_sheets.json` output. RAN5 keeps a CR's cover sheet and body in the same file. It uses a single parser (`scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py`) to read both sets of fields from the CR form table. See §1.4 of `design-spec/tdoc_ontology_specs(CR).md` for the rationale.

> Although §1.4 of the design specification describes reading title and source from the CR form, all 29,438 records in the earlier `cr_documents.json` lacked the title, source, work_item, and meeting keys. The gap recorded here came from that difference between the design and the earlier parser.

---

## 4. Processing Decision

The earlier review considered adding a cover-sheet parser, expanding the body parser, and rerunning Phase 4 (estimated 6–10 hours). It deferred the full reparse for the following reasons.

- All sample CQs passed, while the 3,585 backfill nodes still lacked titles and links to Meeting, Company, and WorkItem.
- The Qdrant payloads had already been enriched.
- Neo4j could retrieve the missing fields via relationships except for the 3,585 backfill nodes.

The review recorded the missing fields and relationships, the estimated rerun time, and the conditions for revisiting the decision. The first section describes the enrichment the current parser and loader provide.

---

## 5. When to Revisit Reparsing

Consider reparsing when any of these conditions apply.

1. A new CQ queries `CR.source`, `CR.workItem`, or `CR.meeting` directly as a node property.
2. A change to another WG's cover-sheet pattern introduces new fields for RAN5.
3. The design specification requires a uniform schema across WGs.

The sample CQs in §2.3 verified the earlier retrieval behavior. When adding a query, check that the graph contains its required properties and relationships. If those are missing, consider the conditions above.

---

## 6. Source of the Measurements

Sections 1–5 record observations from the earlier Phase 4 review across all WGs. No separate transcript was kept. To establish current gaps, count properties and relationships over the same input scope. Rerunning the Phase 4 CQs verifies the sample questions and does not replace the complete gap count in §2.2.
