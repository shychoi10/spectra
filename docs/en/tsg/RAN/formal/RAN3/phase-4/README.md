# RAN3 Phase-4: CR Ontology Extension

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-4/README.md)

## Overview

Extend the knowledge graph with the reason, summary, consequences if not approved, and impact on other specifications from RAN3 Change Request (CR) documents. Link the clauses a CR changes to Phase 3 Section nodes so users can trace a meeting decision (Phase 2) through its CR to the affected TS section.

## Goals

- **Inputs:** 4,618 CR documents and 603 cover sheets (Rel-15 through Rel-19).
- **Main capabilities:** Look up reasons for CRs, analyze effects across specifications and by CR Pack, and connect to Phase 1–3 data.
- **Competency questions (CQs):** 15 (`logs/tsg/RAN/formal/RAN3/phase-4/cq_test_dataset.json`).

## Inputs

| Input | Location | Purpose |
|------|----------|---------|
| CR documents | `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/Rel-*/TSG/{pack}/` | Extract change reason, summary, consequences, affected clauses (`clausesAffected`), and effects on other specifications. |
| Cover sheets | Same pack directory | Extract the CR Pack number (RP-XXXXXX), TSG meeting, and list of CRs in the pack. |
| Phase 1 KG | RAN3 Neo4j | CR, Tdoc, Spec, and Meeting nodes |
| Phase 3 KG | RAN3 Neo4j | Release-specific Section nodes for `clausesAffected` links |

The unique CR input files in `derived` all have a DOCX extension (3,032 lowercase `.docx` and seven uppercase `.DOCX`). Phase 0 Step 6 already converted older `.doc` files to DOCX.

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Parse cover sheets and CR documents. | `cr-parser/01_parse_cover_sheets.py`, `cr-parser/02_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | Generate JSON-LD and load Neo4j. | `cr-parser/03_generate_cr_jsonld.py`, `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 15 CQs in Cypher. | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## Recorded counts

Parsing figures are from the `cover_sheets.json` and `cr_documents.json` metadata under `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/` and run logs under `logs/tsg/RAN/formal/RAN3/phase-4/`. JSON-LD figures are from `ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/`.

### CR documents and cover sheets

| Item | Count |
|------|-------|
| CR document inputs | 4,618. The 603 cover sheets are counted separately. Two files in RAN3 slots have RAN2 numbers and are read by RAN2. |
| Unique CRs by `tdocNumber` | 3,038. Removed 1,516 duplicates and found 64 documents without their own R3 TDoc number in the filename or body. No document was excluded as an attachment in a CR folder within a pack. |
| CR Pack candidates | 475: 464 from 603 cover sheets, plus 11 directories without a cover sheet |
| CR Packs (JSON-LD) | 463. Omitted 12 candidates with no CR members (RP-233836 with a cover and 11 without). The specification requires one or more `hasCR` links. When a CR occurs in two packs, it belongs to the pack taking precedence in the TSG meeting disposition. No CR remained in these 12 packs that the meeting revised or reissued (see the note in Stage 1-1 of `step1_cr_parsing.md`). All 463 have TSG meeting information. |
| CR entries on cover sheets | 3,155 (1,077 in Rel-15, 847 in Rel-16, 543 in Rel-17, 451 in Rel-18, and 237 in Rel-19) |
| Dynamic Specs | 11 specifications named as affected in CRs were absent from Phase 1 and added: 34.370, 36.323, 36.331, 36.355, 36.473, 36.483, 37.355, 38.215, 38.304, 38.331, and 38.351. Titles were available for four. |

### CR metadata coverage

| Field | Count present |
|------|------|
| reasonForChange | 3,038 / 3,038 (100.0%) |
| summaryOfChange | 3,037 / 3,038 (100.0%) |
| consequencesIfNotApproved | 3,028 / 3,038 (99.7%) |
| clausesAffected | 2,971 / 3,038 (97.8%) |
| CRs affecting other specifications | 839 / 3,038 (27.6%) |

### JSON-LD relationship counts

After loading, the loader reconciles the Phase 4 portion of the graph against the input JSON-LD and removes nodes, edges, and properties left by older inputs. The counts at the end of the recorded load matched the JSON-LD and the subsequent query in RAN3 Neo4j on port 7689.

| Relationship | Direction | Count |
|------|------|------|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR to CRPack / CRPack to CR | 3,038, with no CR in two packs |
| `AFFECTS_CORE_SPEC` | CR to Spec (core) | 2,068 |
| `AFFECTS_TEST_SPEC` | CR to Spec (test) | 29 |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | 40 |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR to Section / Section to CR | 10,064 (2,397 CRs and 3,972 Sections) |

The 10,064 `MODIFIES_SECTION` links resolve a CR's `clausesAffected` to a Section for its target release. The recorded run used 9,974 same-release sections, 89 in the newest earlier release when the target release did not match, and one later release when no earlier release matched. It omitted 2,376 references: 2,242 for specifications without Phase 3 Sections, most often 36.423 (1,152), 37.483 (449), and 36.413 (398), and 134 for missing section numbers in otherwise covered specifications. See the `Section resolve 통계` entry in `03_generate_cr_jsonld.log`.

### Specifications with the most CRs

38.473 (689), 38.423 (590), and 38.413 (440) account for 56.6% of the 3,038 unique CRs. Next are 36.423 (244) and 38.401 (198).

## CQ validation results

Source: `logs/tsg/RAN/formal/RAN3/phase-4/cq_cypher_results.json`, run against RAN3 Neo4j on port 7689.

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — Reasons for changes | 3 | 3/3 PASS |
| CQ2 — Effects on other specifications | 4 | 4/4 PASS |
| CQ3 — CR Pack analysis | 3 | 3/3 PASS |
| CQ4 — Links to Phases 1–3 | 5 | 5/5 PASS |
| **Total** | **15** | **15/15 PASS** |

The validator reports PASS when the query returns at least one row and has no CQ-specific `guard_defects`.

## Design

### Extend Phase 1 CR nodes

The loader uses `MERGE` by `tdocNumber` to add `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved`. It updates the Phase 1 node when present or creates one with `_createdBy = 'phase-4-backfill'` when the CR is absent from the Phase 1 TDoc lists (24 in the recorded JSON-LD). If a later Phase 1 load creates a Tdoc with the same number, this loader merges the duplicate backfill node into the Phase 1 node before loading.

### CR Pack

Extract the CR Pack number (RP-XXXXXX), TSG meeting, and CR list from the cover sheet table. Link CRs and packs in both directions with `BELONGS_TO_CR_PACK` and `HAS_CR`. For a CR listed only on the cover sheet, populate membership from the `HAS_CR` side.

### Effects on other specifications

Read the core, test, and O&M distinctions in “Other specs affected” to create `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC`. Attach those relationships only to release-independent Spec hubs. Matching by specification number alone would also attach them to all release variants and falsely imply the CR modified releases it did not name.

### Graph database and vector database boundary

The graph stores the reason, summary, and consequences if not approved as properties, since they are typically one to five sentences each. The vector database handles the body with tracked changes, the cells of technical tables, and ASN.1 body text (Spec §2.3).

## RAN3 input conventions

- **CR form tables.** Extract fields from the cells of the CR Form Table.
- **TDoc numbering.** The `R3-` prefix is followed by six digits.
- **Effects across specifications are common.** They occur for 27.6% of CRs. The most frequent targets of the 2,068 `AFFECTS_CORE_SPEC` links are 38.473 (F1AP, 351 links), 38.423 (XnAP, 330), and 38.413 (NGAP, 264). Many CRs change one interface and affect specifications for other interfaces.

## Known limitations

| Item | Details |
|------|---------|
| Documents without an identifiable TDoc number | The TSG received 64 documents directly under RP numbers. Their filenames omit an R3 number, as in `RP-182506.docx` and `RP-190201 LI_PSCell_info_CR38423.docx`, or include only an earlier document's R3 number, as in `RP-191430 was R3-193262.docx`. The parser does not use that earlier number as the current ID, and found no own number in the documents. Each RP has a record in `tsg_direct_cr` in the `cr_documents.json` metadata. Of those, 29 point to earlier versions with `revision_of`. The two RAN2 CRs in RAN3 packs (R2-1902764 and R2-1908521) are excluded from this count: RAN2 reads them based on the WG in the filename (`cr_other_wg`, metadata `other_wg_cr`). See `02_parse_cr_documents.log` for the list. |
| Packs without cover sheets | 11 directories alone become candidates (four Rel-15 and seven Rel-16). RAN#89-e reissued all of them and their CRs belong to other packs, so none appears in the JSON-LD. Accordingly, there are no CRPacks without `tsgMeeting` in this result. A pack without a cover is generated without `tsgMeeting` if it has member CRs. |
| Unresolved clause links | 2,376 `clausesAffected` entries could not be linked to Sections. Most (2,242) belong to specifications outside Phase 3 coverage. |
| Required CQ1 return values | CQ1-1 through CQ1-3 identify CR nodes by number and return Phase 4 properties. Current CQs declare these fields in `nonnull_columns`, so they fail on missing columns or null values regardless of row counts. |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN3/phase-4/
├── README.md                          # This document
├── step1_cr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Initial design and measurements

scripts/tsg/RAN/formal/RAN3/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Parse cover sheets
│   ├── 02_parse_cr_documents.py       # Parse CR documents
│   └── 03_generate_cr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   └── 01_load_cr_ontology.py         # Load Neo4j
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_cr/RAN3/          # Parsed outputs (cover_sheets.json, cr_documents.json)
ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/  # JSON-LD
├── crpacks.jsonld                     # 463 CRPack instances
├── cr_extensions.jsonld               # 3,038 CR extensions
├── section_extensions.jsonld          # 3,972 Section extensions
└── spec_dynamic.jsonld                # 11 dynamic Spec instances

logs/tsg/RAN/formal/RAN3/phase-4/
├── cq_test_dataset.json               # CQ dataset (15 questions)
└── cq_cypher_results.json             # Cypher CQ results
```

`scripts/common/cq/data-quality/` generates candidate data-quality CQs in `logs/tsg/RAN/formal/RAN3/phase-4/cq_test_dataset.dq_candidates.json`.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-4

# Step-1: Parse cover sheets and CR documents
python3 cr-parser/01_parse_cover_sheets.py
python3 cr-parser/02_parse_cr_documents.py

# Step-2: Generate JSON-LD and load Neo4j (RAN3 Neo4j must be running on port 7689)
python3 cr-parser/03_generate_cr_jsonld.py
python3 neo4j/01_load_cr_ontology.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

For new CRs, the Phase 11 CR task (`scripts/tsg/RAN/formal/RAN3/phase-11/tasks/cr_kg.py`) reruns the four processing scripts above in the same order.

## Related documentation

- [Step-1: Parse CRs](step1_cr_parsing.md)
- [Step-2: Generate JSON-LD and load Neo4j](step2_neo4j_loading.md)
- [Step-3: Validate CQs](step3_validation.md)
- [Phase-4 Spec](design-spec/tdoc_ontology_specs(CR).md)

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
