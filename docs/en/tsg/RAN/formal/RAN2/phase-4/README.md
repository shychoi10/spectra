# RAN2 Phase-4: CR Ontology Extension

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-4/README.md)

## Overview

Extend the knowledge graph with the reason, summary, consequences if not approved, and impact on other specifications from RAN2 Change Request (CR) documents. Linking to Phase 1–3 data lets you trace a Resolution through its CR to the affected TS section.

## Goals

- **Data:** Rel-15 through Rel-19 CR documents and CR Pack cover sheets.
- **Main capabilities:** Trace the reasons for CRs, analyze effects on other specifications and by CR Pack, and connect to Phase 1–3 data.
- **Competency questions (CQs):** 15 (`logs/tsg/RAN/formal/RAN2/phase-4/cq_test_dataset.json`).

## Inputs

| Input | Format | Purpose |
|------|--------|---------|
| CR documents | Word body | Extract `reasonForChange`, `summaryOfChange`, `consequencesIfNotApproved`, and `clausesAffected`. |
| CR Pack cover sheets | Word table | Extract CR Pack information and the TSG meeting. |
| Phase 1 KG | Graph | Link CR, TDoc, Spec, and Meeting. |
| Phase 3 KG | Graph | Link `clausesAffected` to Section. |

Input files are under `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/Rel-*/TSG/RP-*/`.

## Steps

| Step | Task | Details |
|------|------|---------|
| Step-1 | Parse cover sheets and CR documents. | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | Generate JSON-LD and load Neo4j. | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 15 CQs directly in Cypher. | [step3_validation.md](step3_validation.md) |

## Recorded counts

Parsing figures are from the records under `logs/tsg/RAN/formal/RAN2/phase-4/`. JSON-LD figures are from `03_generate_cr_jsonld.log` and the generated files.

### Parsing

| Item | Count |
|------|-------|
| Cover sheet inputs | 805 (803 RAN2 slots and two RAN3 slots holding RAN2 CRs), yielding 603 CR Packs by RP number and 5,992 cover-listed CRs |
| CR document inputs | 8,874, excluding cover sheets and including the two RAN2 CRs in RAN3 packs (`cr_other_wg`) |
| Distinct CRs by `tdocNumber` | 5,939 |
| Duplicate documents removed | 2,816. The same CR can appear in more than one release folder. |
| Documents without a readable `tdocNumber` | 119. The number was absent from both the filename and the body. All 119 are CR forms submitted directly to the TSG without a WG number and retained in `tsg_direct_cr` metadata. |

### CR body field coverage (5,939 CRs)

| Field | Count present |
|------|-------------|
| Reason for change (`reasonForChange`) | 5,939 (100%) |
| Change summary (`summaryOfChange`) | 5,938 (99.98%) |
| Consequences if not approved (`consequencesIfNotApproved`) | 5,928 (99.8%) |
| Affected clauses (`clausesAffected`) | 5,922 (99.7%) |
| Impact on other specifications | 1,199 (20.2%) |

### JSON-LD

| File | Count |
|------|-------|
| `crpacks.jsonld` (CR Packs) | 602. The RP-232569 candidate had no member CRs and was omitted. |
| `cr_extensions.jsonld` (CR extensions) | 5,939, all matched to Phase 1 CRs |
| `section_extensions.jsonld` (sections changed by CRs) | 3,798 |
| `spec_dynamic.jsonld` (Specs absent from Phase 1) | 42 |
| Total | 10,381 |

Resolve a clause named by a CR against the Phase 3 section for the CR's target release. The run linked 12,729 clauses in the same release and another three in a later release when the clause was absent from the same and earlier releases. These make up 12,732 `MODIFIES_SECTION` relationships. It omitted 3,488 clause references to specifications absent from Phase 3, most often 36.331 (1,431), 37.340 (652), and 37.355 (444). It also omitted 93 for which the specification was present but no corresponding clause could be found, most often 38.331 (48), 38.321 (18), and 38.323 (11).

## Neo4j relationships

These figures were recorded in RAN2 Neo4j on port 7688.

| Relationship | Direction | Meaning | Count |
|------|------|------|-----|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR ↔ CRPack | Parent pack | 5,939 pairs, matching `belongsToCRPack`. `R2-1813223` appears only on the cover, not on its pack row in the CR worksheet, so it is not attached. |
| `AFFECTS_CORE_SPEC` | CR to Spec | Impact on a core specification | 2,319 |
| `AFFECTS_TEST_SPEC` | CR to Spec | Impact on a test specification | 110 |
| `AFFECTS_OM_SPEC` | CR to Spec | Impact on an O&M specification | 73 |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR ↔ Section | Section changed by the CR | 12,732 |

## CQ validation results

Source: `logs/tsg/RAN/formal/RAN2/phase-4/cq_cypher_results.json`.

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — Reasons for CRs | 3 | 3/3 PASS |
| CQ2 — Effects on other specifications | 4 | 4/4 PASS |
| CQ3 — CR Pack analysis | 3 | 3/3 PASS |
| CQ4 — Cross-phase analysis | 5 | 5/5 PASS |
| **Total** | **15** | **15/15 PASS** |

The validator reports PASS when the query returns at least one row and has no CQ-specific `guard_defects`.

## Design

### Extend CR nodes

Use `MERGE` by `tdocNumber` to set the three CR document properties: reason, summary, and consequences if not approved. If a Phase 1 node exists, add the properties to it. Otherwise, create a node with `_createdBy = 'phase-4-backfill'`. All CRs in this JSON-LD matched Phase 1 nodes, so the run needed no new nodes. The Phase 1 loader supplies `clausesAffected`.

After loading, reconcile the elements owned by this loader against the input JSON-LD: CR Pack nodes and links, `AFFECTS_*_SPEC` links, affected-section links, backfill nodes, and CR body properties. This removes elements left by earlier inputs that no longer apply.

### CR Pack

Extract the pack number (`RP-XXXXXX`), TSG meeting, and list of CRs from the cover table. Link CRs to packs in both directions with `BELONGS_TO_CR_PACK` and `HAS_CR`.

### Three relationships for effects on other specifications

Read “Other specs affected” in each CR. Separate core, test, and O&M specifications into `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC` links. Use only release-independent Spec nodes (`specRelease IS NULL`). Matching by specification number alone would attach the link to every release-specific node, falsely implying changes in releases not named by the CR.

### CR-to-section relationships

Resolve `clausesAffected` to Phase 3 section IDs and create both `MODIFIES_SECTION` and `MODIFIED_BY_CR`.

### Graph database and vector database boundary

Keep the reason, summary, and consequences if not approved in the graph database. Each is typically one to five sentences. Phase 8 handles the body with tracked changes and the cells of technical tables in the vector database.

## RAN2 input conventions

- **`.doc` cover sheets.** The `derived/` directory contains 698 `.doc` cover sheets. The parser reads only `_cover.docx`, so it uses the converted copies.
- **Detecting cover sheets.** Filenames must end with `_cover.docx` to count as a cover. This prevents CRs containing `Recovery` or `Coverage` in the filename from being misclassified.
- **Duplicates across releases.** The same CR may appear in more than one release folder. The 8,874 documents reduce to 5,939 unique CRs by `tdocNumber`, as shown under “Parsing.”

## Known limitations

| Item | Details |
|------|---------|
| CQs that can pass on empty property values | CQ1-1 through CQ1-3 find Phase 1 CR nodes by number and return Phase 4 properties. A row of null values still counts as a row and can pass. All values in the recorded results were present. |
| RAN2 CRs in RAN3 packs | The packs for `R2-1902764` (36.300 CR1229, RP-190561) and `R2-1908521` (36.300 CR1239 rev 1, RP-191427) exist only under `change-requests/RAN3/derived/Rel-15/TSG/`. The RAN2 cover and document parsers read them through `cr_other_wg`, so the two RAN2 graph nodes have `BELONGS_TO_CR_PACK` and reason, summary, and consequence properties. The RAN2 graph has no Section nodes for 36.300, so the two nodes link to the Spec with `MODIFIES` but have no `MODIFIES_SECTION`. RAN3 Phase 4 records these as files outside the R3 numbering pattern and does not create R2 nodes in the RAN3 graph. Each WG keeps only its own CRs. |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN2/phase-4/
├── README.md                          # This document
├── step1_cr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Parse cover sheets
│   ├── 02_parse_cr_documents.py       # Parse CR documents
│   └── 03_generate_cr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   └── 01_load_cr_ontology.py         # Load Neo4j
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_cr/RAN2/
├── cover_sheets.json                  # Parsed cover sheets
└── cr_documents.json                  # Parsed CR documents

ontology/output/tsg/RAN/formal/instances/phase-4/RAN2/
├── crpacks.jsonld
├── cr_extensions.jsonld
├── section_extensions.jsonld
└── spec_dynamic.jsonld

logs/tsg/RAN/formal/RAN2/phase-4/cq_test_dataset.json    # CQ dataset (15 questions)
logs/tsg/RAN/formal/RAN2/phase-4/cq_cypher_results.json  # Cypher CQ results
```

## Related documentation

- [Step-1: Parse CRs](step1_cr_parsing.md)
- [Step-2: Generate JSON-LD and load Neo4j](step2_neo4j_loading.md)
- [Step-3: Validate CQs](step3_validation.md)
- [CR Ontology Spec](design-spec/tdoc_ontology_specs(CR).md)

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
