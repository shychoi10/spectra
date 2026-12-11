# RAN1 Phase-4: CR Ontology Extension

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-4/README.md)

## Overview

Extend the knowledge graph with information from RAN1 Change Request (CR) documents: the reason for the change, its summary, the consequences if it is not approved, and its impact on other specifications. Linking to Phase 1–3 data lets you trace a Resolution through its CR to the affected TS section.

## Goals

- **Data:** 2,795 CR documents and 650 cover sheets (Rel-15 through Rel-20, with one Rel-20 pack).
- **Main capabilities:** Trace the reasons for CRs, analyze effects on other specifications and by CR Pack, and connect to Phase 1–3 data.
- **Competency questions (CQs):** 15 scenario-based questions for different user roles (`logs/tsg/RAN/formal/RAN1/phase-4/cq_test_dataset.json`).

## Inputs

| Input | Location | Purpose |
|------|------|------|
| CR documents (2,795 Word files) | `data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-{NN}/TSG/{RP number}/` | Extract the reason, summary, affected clauses (`clausesAffected`), and impact on other specifications. |
| Cover sheets (650 Word files) | Same folder | Extract CR Pack information and the TSG meeting. |
| Phase 1 KG | Neo4j | Link CR, Tdoc, Spec, and Meeting. |
| Phase 3 KG | Neo4j | Link `clausesAffected` to Section. |

The run processed 2,795 CR files. After excluding 615 duplicate files and one document without a CR form (`no_cr_form`, see the notes in [step1_cr_parsing.md](step1_cr_parsing.md)), it found 2,120 distinct CRs by `tdocNumber`. For 59 files the WG TDoc number was absent from both the filename and body. All 59 were submitted directly to the TSG, bypassing the WG, and have an RP number only. The parser retains one record per RP number under `tsg_direct_cr` in the `metadata` of `ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cr_documents.json`.

## Steps

| Step | Task | Details |
|------|------|------|
| Step-1 | Parse cover sheets and CR documents, then generate and validate JSON-LD. | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | Create indexes and CRPack and Spec nodes, add CR properties, and link packs to CRs, impacts to specifications, and sections to CRs. | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | Validate 15 CQs directly in Cypher. | [step3_validation.md](step3_validation.md) |

The CQ validation evidence is the Cypher result in `logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json`.

## Recorded counts

The counts and CQ results here document previous build and validation runs. Check the associated logs for the input scope and execution time.

The figures come from JSON-LD under `ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/` and generation and validation logs under `logs/tsg/RAN/formal/RAN1/phase-4/`.

| Item | Count |
|------|------|
| CR documents processed | 2,795 |
| Distinct CRs (`tdocNumber`) | 2,120 |
| Cover sheets | 650 |
| CR Pack candidates | 525 (41 for Rel-15, 158 for Rel-16, 157 for Rel-17, 101 for Rel-18, 67 for Rel-19, and 1 for Rel-20). The 59 directories with neither a cover sheet nor an R1 CR are not candidates. |
| CRPack instances | 522. Three candidates without a member CR are omitted. A CRPack must have at least one CR (`hasCR` cardinality `1..*`). |
| CR extensions | 2,120, matching P4-V04 in the Spec |
| Section extensions | 1,621, matching P4-V06 in the Spec |
| Additional Specs | 7 |
| **Total instances** | **4,270** (522 CRPack + 2,120 CR extensions + 1,621 Section extensions + 7 Spec) |

Two types of directory do not produce a CRPack. First, 59 directories contain only one CR submitted directly to the TSG without a cover sheet (see `tsg_direct_cr` above). No CR in them has a WG number, so they are not pack candidates. Second, three directories (`RP-251576`, `RP-251587`, and `RP-253016`) are earlier versions of packs reissued with the same CR files under different RP numbers (`RP-251836`, `RP-251837`, and `RP-253838`). Because `belongsToCRPack` is single-valued, the CR belongs to the pack with precedence in the TSG meeting's CR worksheet. The worksheet marks the ten CRs `reissued` in the earlier packs and `approved` in the reissued packs. The earlier packs are left without member CRs.

### CR field coverage (denominator: 2,120 distinct CRs)

| Field | Count present |
|------|------|
| reasonForChange | 2,120 (100.0%) |
| summaryOfChange | 2,118 (99.9%) |
| consequencesIfNotApproved | 2,116 (99.8%) |
| clausesAffected | 2,099 (99.0%) |
| Impact on other specifications | 296 (14.0%) |

### CRPack by release

| Release | CRPack | Member CRs (`hasCR`) | CRPacks with a TSG meeting |
|---------|--------|------------------------|---------------------------|
| Rel-15 | 41 | 266 | 41 |
| Rel-16 | 158 | 664 | 158 |
| Rel-17 | 157 | 601 | 157 |
| Rel-18 | 101 | 391 | 101 |
| Rel-19 | 64 | 196 | 64 |
| Rel-20 | 1 | 2 | 1 |
| **Total** | **522** | **2,120** | **522** |

The release comes from `release` in the parsed cover sheets (`cover_sheets.json`). The CRPack node has no release property. Each CR belongs to exactly one CRPack, so the 2,120 `hasCR` links equal the count of CR extensions.

> Two CRs are listed on pack covers but missing as documents from the original pack ZIPs: `R1-2505066` (36.211 CR0577) in `RP-251576` and `R1-2505067` (38.214 CR0689) in `RP-251587`. The listings of `source/Rel-19/TSG/RP-251576.zip` and `RP-251587.zip` contain no DOCX for those CRs, and neither CR appears in its pack row in the CR worksheet. Accordingly, they have no pack membership (`hasCR` or `belongsToCRPack`) or CR extensions such as `reasonForChange`. See the membership rule in the notes in [step1_cr_parsing.md](step1_cr_parsing.md). This is an omission in the original inputs, not a parsing error.

### Relationships

| Relationship | Direction | Count |
|------|------|------|
| `BELONGS_TO_CR_PACK` | CR to CRPack | 2,120 |
| `HAS_CR` | CRPack to CR | 2,120 (inverse of `BELONGS_TO_CR_PACK`) |
| `AFFECTS_CORE_SPEC` | CR to Spec (core) | 702 |
| `AFFECTS_TEST_SPEC` | CR to Spec (test) | 3 |
| `AFFECTS_OM_SPEC` | CR to Spec (O&M) | 2 |
| `MODIFIES_SECTION` | CR to Section | 6,141 (from 1,962 CRs) |
| `MODIFIED_BY_CR` | Section to CR | 6,141 (inverse of `MODIFIES_SECTION`) |

The recorded RAN1 Neo4j counts (port 7687) match JSON-LD. The loader reconciles the nodes, relationships, and properties it owns against its input. It retains nodes connected by relationships created by other stages and reports what it did.

### Linking a CR to the sections it changes

Resolve `clausesAffected` to a Phase 3 Section whose ID includes the release, for example `38.201-Rel-16-3.3`, following the order used by the Phase 3 migration script (`neo4j/migrate_to_release_aware.py`). Try the corresponding clause in the same release, then the newest earlier release, then a later release. Leave the link out if none matches. If the CR does not state a release, use the latest release. The recorded run matched 6,137 candidates in the same release and 4 in a later release, and omitted 540 for specifications covered by no Phase 3 input and 16 for missing clauses (see the `Section resolve 통계` record in `03_generate_cr_jsonld.log`). Counts are per candidate clause number. Phase 3 parses eight RAN1 TSs: 38.201, 38.202, 38.211–38.215, and 38.291. CRs modifying specifications such as 37.213 (195 candidates), 38.901 (107), 36.213 (60), and 36.212 (56) therefore have no corresponding Sections to link.

### Additional Specs

Seven specifications from the Other specs field did not exist in Phase 1 and were written to `spec_dynamic.jsonld`: 28.212, 38.101-1, 38.101-3, 38.133, 38.304, 38.321, and 38.473. Titles were available for five.

These Spec nodes are keyed by `specNumber` without a release distinction. Retain part numbers when parsing identifiers such as `TS 38.101-1`. Truncating it would introduce a nonexistent `38.101` identifier.

## Recorded CQ validation

| Group | CQs | Result |
|------|-----|--------|
| CQ1 — Reasons for CRs | 3 | 3/3 PASS |
| CQ2 — Effects on other specifications | 4 | 4/4 PASS |
| CQ3 — CR Pack analysis | 3 | 3/3 PASS |
| CQ4 — Cross-phase analysis | 5 | 5/5 PASS |
| **Total** | **15** | **15/15 PASS** (`logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json`) |

## Design decisions

### Extend Phase 1 CR nodes

Use `MERGE` by `tdocNumber` to add CR document properties (`reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved`). Add them to the existing Phase 1 node or create a new one with `_createdBy = 'phase-4-backfill'`. Of 2,120 CRs, 2,107 matched Phase 1 and 13 required backfill (generation log: `Phase-1 매칭: 2107, 미매칭: 13`). All 13 are from RAN1#125, in the range `R1-2605075` through `R1-2605160` (packs `RP-261339` through `RP-261350`), because the Phase 1 TDoc lists did not yet cover that meeting. The Phase 1 loader supplies `clausesAffected`.

### CRPack

Read the pack ID (RP-XXXXXX), TSG meeting, and list of CRs from the cover sheet. Link CRs and CRPacks in both directions with `BELONGS_TO_CR_PACK` and `HAS_CR`.

### Three relationships for effects on other specifications

Read the “Other specs affected” field in the CR form and create separate relationships for core, test, and O&M specifications.

- `AFFECTS_CORE_SPEC`: Affects a core specification.
- `AFFECTS_TEST_SPEC`: Affects a test specification.
- `AFFECTS_OM_SPEC`: Affects an O&M specification.

### Graph database and vector database boundary

Keep `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved` in the graph database. Each is typically one to five sentences. Phase 8 handles the body with tracked changes and the cells of technical tables in the vector database.

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN1/phase-4/
├── README.md                          # This document
├── step1_cr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Parse cover sheets
│   ├── 02_parse_cr_documents.py       # Parse CR documents
│   ├── 03_generate_cr_jsonld.py       # Generate JSON-LD
│   └── 04_validate_cr_jsonld.py       # Validate JSON-LD
├── neo4j/
│   └── 01_load_cr_ontology.py         # Load Neo4j
└── validation/
    ├── 01_create_cq_dataset.py        # Build the CQ dataset
    └── 02_validate_cq_cypher.py       # Validate CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_cr/RAN1/
├── cover_sheets.json                  # Parsed cover sheets
└── cr_documents.json                  # Parsed CR documents

ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/
├── crpacks.jsonld                     # 522 CRPack instances
├── cr_extensions.jsonld               # 2,120 CR extensions
├── section_extensions.jsonld          # 1,621 Section extensions
└── spec_dynamic.jsonld                # 7 additional Spec instances

logs/tsg/RAN/formal/RAN1/phase-4/
├── 01_parse_cover_sheets.log          # Step 1 run log
├── 02_parse_cr_documents.log
├── 03_generate_cr_jsonld.log
├── 04_validate_cr_jsonld.log
├── cq_test_dataset.json               # CQ dataset (15 questions)
└── cq_cypher_results.json             # Cypher CQ results
```

## Related documentation

- [Step-1: Parse CRs](step1_cr_parsing.md)
- [Step-2: Load Neo4j](step2_neo4j_loading.md)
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
