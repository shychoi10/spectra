# RAN2 Phase-1: Knowledge Graph Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-1/README.md)

## Overview

Build a knowledge graph from the metadata in 3GPP RAN2 TDoc List spreadsheets.

## Purpose

- **Audience:** Standards engineers.
- **Main uses:** Search TDocs, track relationships between documents, analyze contributions by
  company, and find document history.
- **Competency questions (CQs):** 25.

## Input data

| Input | Format | Path |
|---|---|---|
| TDoc List (Excel) | Structured | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/` (64 files) |

The 64 files cover 61 meetings because #93-BIS, #95-BIS, and #131bis each have two lists.
The parser merges each duplicate pair by row and records the result in
`duplicate_input_merge.txt` in the output directory.

> A number can occur twice within one list and refer to two different documents.
> `TDoc_List_Meeting_RAN2#98.xlsm` has one Huawei row and one Qualcomm row for each of the
> seven numbers `R2-1705368` through `R2-1705374`. The titles, submitters, and contact numbers
> (`Contact ID`) all differ. All 14 rows are `withdrawn`, and none of the seven documents is
> available in `TSGR2_98` under `data/corpus/tsg/RAN/formal/meetings/RAN2/`. Merging by column
> would fill the six blank Huawei abstracts (`R2-1705369` through `R2-1705374`) with text
> from the corresponding Qualcomm rows. The Huawei row for `R2-1705368` already had an
> abstract. For this reason, `_identity_collision` in `03_tdoc_instances.py` keeps only the
> first row when all three fields are present and all three differ. It records the choice
> in the corresponding section of `duplicate_input_merge.txt`. The discarded Qualcomm
> rows are not loaded into the KG. The pairs contain identical `CR` and `CR revision`
> values, but most have different `Spec` values. The list cannot establish which document
> owns the CR number. The KG carries the retained row's value without independent confirmation
> that it belongs to that document.

## Steps

| Step | Work | Details |
|---|---|---|
| Step-1 | Design the ontology, check the spec (22 items checked, nine corrected), produce JSON-LD instances, and validate the instances against the spec | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Load Neo4j with Cypher and validate 25 CQs in Cypher | [step2_database.md](step2_database.md) |

Step 2 performs CQ validation. Natural-language question answering lives in
`scripts/capability/answer/answer_pipeline/`.

### Historical query interface results

A previous external LLM Text-to-Cypher run (`google/gemini-2.5-flash`) produced 23 PASS and
two NO_DATA results out of 25 questions. One NO_DATA involved a generated query that reversed
relationship direction, and the other involved an item absent from the real data. The old
generator was not in the repository, and its logs were removed. Use Step 2's
`cq_cypher_results.json` as current Phase 1 evidence and [AGENTS.md](../../../../../reference/AGENTS.md)
§1.2 for model-call policy.

## RAN2 data characteristics

- TDoc number format: `R2-NNNNNNN`.
- Bis meeting notation: `bis`.
- Duplicate lists: The three meetings above each have two lists. Deduplicate by `tdocNumber`.
- Alternate headers: Normalize nonstandard headers such as `TDoc #` and `CR #` in the three
  early XLSM files.
- `revisedTo` and `replyTo` can contain multiple values. Their cardinality is `0..*`.
- Control the minimum number of contributions per Company node with
  `01_company_normalization.py --min-company-tdocs`. The default is 10. The original environment
  created 279 Company nodes with at least 10 contributions. The 1,854 `submittedBy` values
  (860 distinct) for companies below the threshold have no target node. The validator reports
  them as informational. The Neo4j loader uses `MATCH` to find a Company, so does not create
  `SUBMITTED_BY` relationships for these values.
- Stop if cell values and headers do not correspond. The parser reads the TDoc List by header,
  so an extra body column can otherwise shift values without raising an error.
  `02_reference_classes.py` and `03_tdoc_instances.py` use `tdoc_list_binding.py` to reject
  non-date values in `Reservation date` or `Uploaded` and dates in `Is revision of`,
  `Revised to`, `Reply to`, `Reply in`, or `Original LS`. Treat empty strings and pandas
  missing values as blanks and verify the alignment of populated cells.
- Exporter locale can affect dates. A 12-hour value such as `9/28/2025 11:21:22 PM` starts with
  the month, while a 24-hour slash-delimited value such as `19/07/2024 09:44:47` starts with
  the day. `safe_datetime` in `03_tdoc_instances.py` handles both and converts to ISO.
  Time-only cells (`00:00:00` or Excel value 0) provide no date and remain unset. Leaving
  localized strings mixed with ISO values would affect comparison and sorting.
- Neo4j: container `neo4j-tdoc-ran2`, ports 7475 (HTTP) and 7688 (Bolt).

## Recorded figures

These are observations from the original development output and
`logs/tsg/RAN/formal/RAN2/phase-1/VALIDATION_REPORT.md`. On another PC, generate, load,
and validate the selected inputs, then read that run's results.

| Metric | Value |
|---|---|
| TDoc List files | 64 (61 meetings) |
| JSON-LD TDocs | 124,271 = 78,518 Tdoc + 35,953 CR + 9,800 LS |
| JSON-LD reference classes | 61 Meeting, 15 Release, 279 Company, 1,817 Contact, 779 WorkItem, 9,192 AgendaItem, 85 Spec, 142 WorkingGroup |
| JSON-LD validation | Instance counts (per class and total), required properties, and internal references PASS. Enum values WARN. The expected total is the sum of class-level expectations |
| CQ Cypher validation | 25/25 PASS (`cq_cypher_results.json`, dataset_hash `c48dee911442ec9d`) |
| Neo4j TDoc nodes | 124,292 observed in RAN2 Neo4j, 21 more than JSON-LD |
| Total Neo4j nodes and relationships | 305,431 and 1,690,690 across every phase in that DB |

Notes:

- All 21 extra Neo4j TDoc nodes were recovered from meeting documents by Phase 6 and are
  absent from JSON-LD (`_createdBy` is `phase-6-backfill`). The `tdoc_absence_accounting`
  table in the historical development snapshot baseline_snapshot_2026-09-15.md
  (not distributed, `docs/common/baselines/baseline_snapshot_2026-09-15.md`) recorded 124,298
  nodes at the time. Five had identifiers ending in a period or the invisible character
  U+200E. `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` removed those and the
  `phase-6-backfill` node `R1-1810002`, a copy of a RAN1 document in the RAN2#103 folder.
  `scripts/common/data-integrity/check_kg_tdoc_identity.py` checks for old identifiers that
  reappear. `scripts/common/data-integrity/check_tdoc_number_issuer.py` checks for identifiers
  issued by another WG.
- Neo4j and JSON-LD both contain 279 Company nodes.
- Overall Neo4j counts include Phase 2–5 loads, Phase 10/11 incremental loads, and recovered
  orphan nodes. See [step2_database.md](step2_database.md) for counts by label and
  relationship type.

## Documents and scripts

```
docs/tsg/RAN/formal/RAN2/phase-1/
├── README.md                                    # This guide
├── step1_ontology.md                            # Step 1
├── step2_database.md                            # Step 2
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec (1,807 lines)

scripts/tsg/RAN/formal/RAN2/phase-1/
├── jsonld/                                      # JSON-LD generation
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # Derive meeting ID from the file name
│   ├── submitter_roles.py                       # Parse role annotations in Source
│   └── tdoc_list_binding.py                     # Verify alignment between headers and values
├── neo4j/                                       # Neo4j load
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher validation

ontology/output/tsg/RAN/formal/instances/phase-1/RAN2/   # Nine JSON-LD files and two processing records, about 93 MiB
logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json     # CQ dataset (25 questions)
logs/tsg/RAN/formal/RAN2/phase-1/cq_cypher_results.json   # CQ Cypher validation results
logs/tsg/RAN/formal/RAN2/phase-1/VALIDATION_REPORT.md     # JSON-LD validation report
```

## References

- [Step-1: Ontology construction](step1_ontology.md)
- [Step-2: Database construction](step2_database.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs(Tdoc_list).md)
- [Preliminary survey](../phase-0/ran2_pre_research.md)

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
