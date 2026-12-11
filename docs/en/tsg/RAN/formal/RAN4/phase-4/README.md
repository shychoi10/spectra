# RAN4 Phase-4: CR Ontology Extension

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-4/README.md)

## Overview

Extend the knowledge graph with the reason, summary, consequences if not approved, and effects on other specifications from RAN4 Change Requests (CRs). Link affected TS clauses to Phase 3 Sections so you can trace a meeting decision (Phase 2) through its CR to the affected TS section.

## Goals

- **Inputs:** 31,046 CR documents and 2,239 cover sheets (Rel-15 through Rel-20 directories).
- **Main capabilities:** Look up reasons for CRs, analyze effects across specifications and by CR Pack, and connect to Phase 1–3 data.
- **Competency questions (CQs):** 15 (`logs/tsg/RAN/formal/RAN4/phase-4/cq_test_dataset.json`).

## Inputs

| Input | Location | Purpose |
|------|------|------|
| CR documents | `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/Rel-*/TSG/{pack}/` | Extract change reason, summary, consequences, affected clauses (`clausesAffected`), and effects on other specifications. |
| Cover sheets | Same pack directory | Extract the CR Pack number (RP-XXXXXX), TSG meeting, and list of CRs in the pack. |
| Phase 1 KG | RAN4 Neo4j (7690) | CR, Tdoc, Spec, and Meeting nodes |
| Phase 3 KG | RAN4 Neo4j (7690) | 77,895 release-specific Section nodes for `clausesAffected` links |

The unique CR documents in `derived` all have a DOCX extension (13,920 lowercase `.docx` and 32 uppercase `.DOCX`). RAN4 has no Phase 3 JSON-LD files under `ontology/output/tsg/RAN/formal/instances/phase-3/RAN4/`, so the JSON-LD generator reads the Section list directly from RAN4 Neo4j.

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Parse cover sheets and CR documents. | `cr-parser/01_parse_cover_sheets.py`, `cr-parser/02_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | Generate JSON-LD and load Neo4j. | `cr-parser/03_generate_cr_jsonld.py`, `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 15 CQs in Cypher. | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## Recorded counts

The figures come from saved parsing, loading, and validation runs. Parsing figures are from `logs/tsg/RAN/formal/RAN4/phase-4/`, JSON-LD figures are from `ontology/output/tsg/RAN/formal/instances/phase-4/RAN4/`, and graph figures are from validation of RAN4 Neo4j (7690). No database rerun was performed for this documentation review.

### CR documents and cover sheets

| Item | Count |
|------|-------|
| CR document inputs | 31,046, with 2,239 cover sheets counted separately |
| Unique CRs by `tdocNumber` | 13,952. Excluded 16,882 duplicates that occur across release directories or packs, 208 documents with no R4 number, and four documents whose RP directory is itself a TSG CR rather than a pack. See “Design.” |
| CR Pack candidates | 1,331: 1,328 with cover sheets and three directories containing one CR and no cover sheet (RP-182836, RP-182837, and RP-190679) |
| CR Packs (JSON-LD) | 1,328. Omitted three candidates with no member CRs, because the specification requires at least one `hasCR` link. All 1,328 packs have TSG meeting information. |
| CR entries on cover sheets | 13,946 (5,130 in Rel-15, 3,817 in Rel-16, 2,774 in Rel-17, 1,522 in Rel-18, 676 in Rel-19, and 27 in Rel-20) |
| Dynamic Specs | 43 affected specifications were absent from Phase 1 and added. This includes 25 test specifications in the 36.5xx and 38.5xx series (including 36.508, 36.521-1, 38.521-3, 38.533, and 38.561) and others such as 38.304, 38.331, and 37.355. Titles were available for three: 36.306, 38.304, and 38.331. |
| CRs missing from Phase 1 | Four (R4-1801044 and R4-1801083 in RP-180264, R4-1808635 and R4-1809527 in RP-181910). They are absent from the Phase 1 TDoc lists and created with `_createdBy = 'phase-4-backfill'`. Their numbers fall into gaps in the Phase 1 Tdoc numbers, between R4-1714571 and R4-1801400 and between R4-1808552 and R4-1809600. |

### CR metadata coverage

| Field | Count present |
|------|------|
| reasonForChange | 13,945 / 13,952 (99.9%) |
| summaryOfChange | 13,926 / 13,952 (99.8%) |
| consequencesIfNotApproved | 13,920 / 13,952 (99.8%) |
| clausesAffected | 13,743 / 13,952 (98.5%) |
| CRs affecting other specifications | 6,819 / 13,952 (48.9%) |

### Graph relationship counts

After loading, the loader reconciles the Phase 4 portion of the graph against the input JSON-LD and removes nodes, edges, and properties left by older inputs. The recorded Neo4j counts matched the JSON-LD.

| Relationship | Direction | Count |
|------|------|------|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR to CRPack / CRPack to CR | 13,952 |
| `AFFECTS_CORE_SPEC` | CR to Spec (core) | 1,669 (901 CRs and 64 Spec hubs) |
| `AFFECTS_TEST_SPEC` | CR to Spec (test) | 7,136 (6,409 CRs and 69 Spec hubs) |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | 1 (R4-1907651 to 37.145-2) |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR to Section / Section to CR | 38,102 (10,789 CRs and 18,334 Sections) |

The earlier validation found 77,909 CR nodes. The later [Step 2 reconciliation record](step2_neo4j_loading.md#remove-cr-labels-outside-the-input) recorded 77,906 after removing CR labels from three discussion documents outside the input scope. Phase 1 created most nodes from TDoc lists. CR documents supplied a reason for change for 13,945 of them. All 13,952 `BELONGS_TO_CR_PACK` links correspond to the unique CRs. No membership comes solely from a cover sheet row without a CR file.

For `MODIFIES_SECTION`, resolve each `clausesAffected` value against sections for the CR's target release. Try candidate numbers in order, for example `A.4.3-1` and then `A.4.3` for an annex table number, and attach only the first match. The recorded run found 38,142 in the target release, 125 in the newest earlier release when the first search failed, and 42 in later releases as a last resort. Of the 38,309 linked clause references, 207 duplicate links from a CR to the same Section collapsed into existing links. Of 13,743 CRs with `clausesAffected`, 10,789 (78.5%) had at least one linked Section.

There were 9,636 unresolved references. Of these, 9,114 belong to 87 specifications with no Phase 3 Sections, spanning the 37 series (4,953), 36 (3,097), 38 (910), 25 (146), and 34 (8). The largest counts are 37.145-2 (1,232), 36.133 (1,027), 36.101 (939), 37.105 (873), and 37.145-1 (753). The other 522 refer to missing clause numbers in specifications with Section data. The `Section resolve 통계` record in `03_generate_cr_jsonld.log` counts lookup attempts, not clauses. A clause with two candidates can be counted again after the first lookup fails. The logged `drop-nospec` (9,154) and `drop-nosec` (1,581) are therefore higher than the clause counts. Recounting against the generator's rules yielded 38,102 (CR, Section) pairs that matched the JSON-LD exactly.

### Specifications with the most CRs

38.133 (4,344), 38.101-1 (1,946), and 38.101-3 (1,017) account for 52.4% of the 13,952 unique CRs. Next are 38.101-4 (639) and 38.104 (543).

## CQ validation results

Source: `logs/tsg/RAN/formal/RAN4/phase-4/cq_cypher_results.json`, run against RAN4 Neo4j on port 7690.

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

The loader uses `MERGE` by `tdocNumber` to add `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved`. It updates the Phase 1 node if present or creates a node with `_createdBy = 'phase-4-backfill'` if the CR is absent from the Phase 1 TDoc list (four in the recorded JSON-LD). If Phase 1 later creates a Tdoc with the same number, this loader merges the duplicate backfill node into the Phase 1 node before loading.

### CR Pack

Extract the CR Pack number (RP-XXXXXX), TSG meeting, and list of CRs from the cover sheet table. Determine membership from both cover sheet rows and the pack directory holding the CR. A CR belongs to one pack (Spec §6), so use the pack directory holding the CR if known, otherwise the first pack listing it. Link CRs and packs in both directions with `BELONGS_TO_CR_PACK` and `HAS_CR`.

RP-182836, RP-182837, RP-190679, and RP-243079 each contain only one CR and no cover sheet. In the TSG meeting TDoc list, these RP numbers identify CRs themselves, not packs. They have no CR worksheet pack row, and their type in the TDoc worksheet is CR. The parser records these documents under `tsg_direct_cr` with the R4 number from the filename or the form header instead of treating them as the WG CRs. The R4 numbers of the first three directories (R4-1816555, R4-1815562, and R4-1902678) belong to WG CRs in RP-182359 and RP-190403, where the parser reads their records. The header of `RP-243079.docx` gives `R4-2420 522`, but R4-2420522 in Phase 1 is a draft CR for 38.307. Treating this as the WG document would give that draft a 38.101-1 CR form and incorrectly attach it to RP-243079. None of the four directories has a member CR. The first three had become cover-sheet candidates and were omitted.

### Effects on other specifications

Read the core, test, and O&M distinctions in “Other specs affected” to create `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC`. Attach those links to release-independent Spec hubs only. Matching by specification number alone would also attach them to every release variant, falsely implying the CR modified releases it did not name.

### Graph database and vector database boundary

The graph stores the reason, summary, and consequences if not approved as properties, since they are typically one to five sentences each. The vector database handles the body with tracked changes, the cells of technical tables, and ASN.1 body text (Spec §2.3).

## RAN4 input conventions

- **CR form tables.** Extract fields from the cells of the CR Form Table.
- **TDoc numbering.** `R4-` is followed by seven digits. Specification numbers often include a part number such as `-1` or `-3`, as in 38.101-1 and 38.101-3.
- **CR count.** After deduplication, there are 13,952 unique CRs.
- **Most cross-specification links affect tests.** Of 6,819 CRs specifying effects on other specifications, 6,409 mention test specifications. The top targets of the 7,136 `AFFECTS_TEST_SPEC` relationships are 38.533 (1,590), 38.521-1 (1,231), and 38.521-3 (746). The top targets of the 1,669 core links are 38.104 (304), 37.104 (225), and 37.105 (204). The only O&M link comes from R4-1907651 (37.105 CR 0143), which lists 37.145-2 on the O&M row of its form.

## Known limitations

| Item | Details |
|------|---------|
| Documents without an identifiable R4 number | Of 208 documents, 199 are CR forms submitted directly to the TSG without WG numbers. Most filenames start with RP, as in `RP-182129 38101-3_CR0020_(Rel-15).docx`. Since the specification uses only WG numbers to identify CRs, these remain in `tsg_direct_cr` in the `cr_documents.json` metadata, rather than becoming CR records. The remaining nine are six draft annexes or company CRs for 38.133, such as `38.133 A1-A5 after RAN4_90 v2.docx`, and three body-only files from direct TSG CRs for 38.101-2 (RP-182887, RP-182899, and RP-190747) where the form is provided on the cover. See `02_parse_cr_documents.log` and `tdoc_extraction_failed_paths` in the same metadata for the list. `tsg_direct_cr` includes the 199 forms and the four documents from TSG CR directories described in “Design.” |
| Unresolved clause links | 9,636 clauses from `clausesAffected` could not be linked to Sections. Most (9,114) belong to specifications with no Phase 3 Sections, and 8,050 of those are in the 36 and 37 series. |
| CQs that can pass on empty property values | CQ1-1 through CQ1-3 find Phase 1 CR nodes by number and return Phase 4 properties. A row of null values still counts as a row and can pass. All values in the recorded results were present. |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN4/phase-4/
├── README.md                          # This document
├── step1_cr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN4/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Parse cover sheets
│   ├── 02_parse_cr_documents.py       # Parse CR documents
│   └── 03_generate_cr_jsonld.py       # Generate JSON-LD
├── neo4j/
│   └── 01_load_cr_ontology.py         # Load Neo4j
└── validation/
    └── 01_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_cr/RAN4/          # Parsed outputs (cover_sheets.json, cr_documents.json)
ontology/output/tsg/RAN/formal/instances/phase-4/RAN4/  # JSON-LD
├── crpacks.jsonld                     # 1,328 CRPack instances
├── cr_extensions.jsonld               # 13,952 CR extensions
├── section_extensions.jsonld          # 18,334 Section extensions
└── spec_dynamic.jsonld                # 43 dynamic Spec instances

logs/tsg/RAN/formal/RAN4/phase-4/
├── 01_parse_cover_sheets.log          # Step 1 cover-sheet parsing log
├── 02_parse_cr_documents.log          # Step 1 CR parsing log
├── 03_generate_cr_jsonld.log          # Step 2 JSON-LD generation log
├── cq_test_dataset.json               # CQ dataset (15 questions)
└── cq_cypher_results.json             # Cypher CQ results
```

`scripts/common/cq/data-quality/` generates candidate data-quality CQs in `cq_test_dataset.dq_candidates.json` (one Tier 1 candidate) and `cq_test_dataset.dq_tier2_candidates.json` (two Tier 2 candidates) in the same directory. These are not merged into the CQ dataset.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-4

# Step-1: Parse cover sheets and CR documents
python3 cr-parser/01_parse_cover_sheets.py
python3 cr-parser/02_parse_cr_documents.py

# Step-2: Generate JSON-LD and load Neo4j (RAN4 Neo4j must be running on port 7690)
python3 cr-parser/03_generate_cr_jsonld.py
python3 neo4j/01_load_cr_ontology.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

When new CRs arrive, the Phase 11 CR task (`scripts/tsg/RAN/formal/RAN4/phase-11/tasks/cr_kg.py`) reruns parsing and generation, then runs the shared structural and SHACL checks before the Neo4j load. If either check fails, it does not proceed with the load or mark the task complete.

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
