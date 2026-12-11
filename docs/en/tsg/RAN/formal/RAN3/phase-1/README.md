# RAN3 Phase-1: Knowledge Graph Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-1/README.md)

## Overview

Build a knowledge graph from metadata in the 3GPP RAN3 TDoc-list workbooks. The graph supports tracing document relationships, including revisions and liaison statement (LS) replies, as well as contributions by company and meeting outcomes.

## Goals

- **Users:** Standardization engineers.
- **Main capabilities:** Find TDocs, trace relationships between documents, analyze contributions by company, and look up meeting history.
- **Competency questions (CQs):** 25 questions in `logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json`.

## Input data

| Input | Format | Location |
|-------|--------|----------|
| TDoc list (Excel) | Structured | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/` (63 files: 56 .xlsx and 7 .xlsm) |

Three meetings (#121, #125bis, and #129bis) have two lists, so 63 files cover 60 meetings. If all rows in a later file correspond to TDocs already loaded, the parser fills empty fields without creating new TDocs. It records merges in `duplicate_input_merge.txt` and skipped files and sheets in `skipped_non_tdoc_files.txt`, both in the output directory.

Two attachments lack a meeting number in their filenames. `R3-232502_attachment_TDoc_List_v20230508.xlsx` and `R3-235002_attachment_Tdoc_list_v27Sep.xlsx` are named for the TDocs to which they were attached. `FILENAME_MEETING_BINDINGS` in `jsonld/meeting_id.py` binds them to #119bis-e and #121, respectively, after their TDoc numbers were checked against the knowledge graph. Both files have 36 columns in the recorded inputs, so the parser processes them.

If a workbook has multiple sheets, the parser reads the one named as a TDoc list. It also reads another sheet if that sheet contains every TDoc from the first sheet plus additional TDocs. Otherwise, it leaves out TDocs found only on that other sheet and records them in `skipped_non_tdoc_files.txt`.

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Normalize company names, generate reference classes and TDoc instances, and validate JSON-LD | `jsonld/01_company_normalization.py` through `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Load Neo4j | `neo4j/01_load_kg.py` | [step2_database.md](step2_database.md) |
| Step-3 | Validate by running 25 CQs directly in Cypher, without an LLM | `validation/01_validate_cq_cypher.py` | [step3_query-interface.md](step3_query-interface.md) |

## Characteristics of RAN3 inputs

- **TDoc numbering:** `R3-` followed by six digits (`R3-NNNNNN`).
- **Bis meetings:** Normalize filename forms such as `Bis`, `-bis`, and `bis_e` to lowercase `bis`. The meeting number (`meetingNumber`) retains the electronic meeting indicator, as in `RAN3#107bis-e`. The canonical number (`canonicalMeetingNumber`) drops that indicator, as in `RAN3#107bis` (Spec §§1.6 and 6.1).
- **Joint contributions:** Many TDocs list more than one company in their Source column. `step1_ontology.md` reports 37.0% based on the raw Source values. In the recorded JSON-LD, 16,553 TDocs (27.3%) have two or more companies in `submittedBy`.
- **The Company threshold is set with `--min-company-tdocs` (default: 10 TDocs).** The recorded default build has 188 Company instances. Another 1,844 `submittedBy` values refer to companies below the threshold. The validation report counts these as informational rather than errors. The Neo4j loader resolves companies with `MATCH`, so these values do not produce `SUBMITTED_BY` relationships.
- **CRs are common.** CR, draftCR, and pCR account for 24,004 TDocs (39.6%).
- **Values in the For column vary in case.** In addition to standard values, the inputs contain 713 occurrences of `-`, 694 of `discussion`, nine of `approval`, and one of `Endorsment`.
- **Column misalignment stops the run.** The parser reads the list by column name, so an extra cell in a row can silently shift values. `02_reference_classes.py` and `03_tdoc_instances.py` use `tdoc_list_binding.py` to refuse inputs that place nondate values in date columns (`Reservation date`, `Uploaded`) or dates in reference columns (`Is revision of`, `Revised to`, `Reply to`, `Reply in`, `Original LS`). `TDoc_List_Meeting_RAN3#95Bis_05-05-2017.xlsm` has 31 columns in the header and 32 in the body. The parser drops the extra blank column immediately before `For` after checking that it is empty, and stops if any cells in it contain data.
- **Dates stored as text.** Export locale settings vary by meeting. Twelve-hour timestamps such as `9/28/2025 11:21:22 PM` use month-first order, while 24-hour timestamps with slashes such as `19/07/2024 09:44:47` use day-first order. `safe_datetime` in `03_tdoc_instances.py` parses the two formats accordingly and converts them to ISO format. A time without a date (`00:00:00`, the Excel value 0) is omitted. Mixing unparsed strings with ISO values would produce incorrect date comparisons and sorting.
- **Excel date values with day and month already swapped.** Four files have affected `Reservation date` columns: `3GPPRAN3#123-bis_TDoc_List_Meeting_v2024-04-23.xlsx`, `RAN3#125bis_TDoc_List_Meeting_EOMv8.xlsx`, `TDoc_List_Meeting_RAN3#129bis_EOM_v04.xlsx`, and `TDoc_List_TSGR3_131-bis.xlsx`. The error affects only cells whose day is 12 or earlier, so an October 1 meeting date can appear as January 10. Because these cells contain typed dates, the string-format detection in `safe_datetime` cannot catch them. A merge against another version of the meeting does not expose them if both are compared as the same instant. Before the merge, `03_tdoc_instances.py` uses `date_swap.py` to evaluate whole columns and records corrected columns in `swapped_date_columns.txt`. See the `date_swap.py` docstring for the rule. For 129bis, the graph value was already correct because the other version read first by filename order (`TDoc_List_Meeting_RAN3#129-bis.xlsx`) supplied the retained value.
- **Typed and text dates that differ only by day/month order.** Two versions of a meeting list, or two sheets of a workbook, can disagree on a TDoc's date when one stores it as an Excel date and the other stores it as text. In `TDoc_List_Meeting_RAN3#129_EOMv5.xlsx`, the typed date on `TDoc_List` stores May 7 instead of July 5 for the reservation of `R3-255001`, while the text `7/5/2025 8:31:43 PM` on `Final_All TDocs` has the correct date. This affects 59 `Reservation date` cells between `R3-255001` and `R3-255169`. The text has only one interpretation under the two supported locale formats, but the typed date may have been produced by parsing it with the wrong locale. When merging versions column by column, `03_tdoc_instances.py` first finds these pairs with `_swap_text_side`, retains the text-derived date, and logs both values in the `날짜 값과 날짜 글이 일과 월만 달라 글 쪽을 남김` (retained the text value when only day and month differed) section of `duplicate_input_merge.txt`. See the `_swap_text_side` docstring for the rule.
- **Dates that could not be corrected.** In `TDoc_List_Meeting_RAN3#127-bis_EOMv5.1.xlsx`, 31 `Reservation date` cells from `R3-251501` through `R3-251531` have the original interpretation shown below. The dates cannot be right because they come after the `Uploaded` dates on those rows and the workbook save date. The column-level rule cannot establish that the day and month should be swapped. Most cells with days at or below 12 fall within the date range from unambiguous cells with days of 13 or later, and the swapped March 9 date would also fall outside that range. There is no other version in the input for `_swap_text_side` to compare. The graph therefore retains these 31 values as recorded and treats them as a known unresolved issue.

The dates and comparisons below explain that decision. The original interpretation is contradictory, but the available evidence does not support substituting the swapped one.

| Date | Source and column | Comparison and decision |
|------|-------------------|-------------------------|
| 2025-09-03 | Original `Reservation date` interpretation for `R3-251501` through `R3-251531` in `TDoc_List_Meeting_RAN3#127-bis_EOMv5.1.xlsx` | Later than both `Uploaded` on the same rows and the workbook save date. Retain in the graph in the absence of evidence for a correction. |
| 2025-04-18 | Save date of the same workbook | Compared against the original interpretation |
| 2025-03-16 | Range set by cells with days of 13 or later in the same date column | Start of the range. Under the original interpretation, most ambiguous dates fall within it. |
| 2025-04-15 | Same column and date range | End of the range. The swapped March 9 date falls outside it, so the range does not justify a column-level correction. |

- **Neo4j:** Container `neo4j-tdoc-ran3`, ports 7476 (HTTP) and 7689 (Bolt).

## Recorded counts

The JSON-LD figures below were taken from the generated files and `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md`.

| Item | Value |
|------|-------|
| TDoc-list files | 63 across 60 meetings |
| JSON-LD TDocs | 60,566 = 31,399 Tdoc + 24,004 CR + 5,163 LS |
| JSON-LD reference classes | 60 Meeting, 13 Release, 188 Company, 425 Contact, 570 WorkItem, 4,200 AgendaItem, 129 Spec, and 242 WorkingGroup |
| Neo4j TDoc nodes | 60,568 (P1-V01 in Spec Appendix A). This is a count from RAN3 Neo4j, not an expected value for JSON-LD validation. |
| JSON-LD validation | Instance counts by class, total counts, and required properties passed. Internal references and enum values produced warnings. See “Known limitations” for counts. |
| Cypher CQ validation | 25/25 passed. The `dataset_hash` in `cq_cypher_results.json` is `ea0e3864d11090bb`, matching the recorded dataset. |
| Total Neo4j nodes and relationships | 152,221 nodes and 791,453 relationships across all phases in the same database (P1-V12 and P1-V13) |

Notes:

- Neo4j contains 60,568 nodes with TDoc numbers, two more than JSON-LD. Phase 6 recovered those two nodes from meeting documents (`_createdBy` is `phase-6-backfill`). There are 60,877 nodes with the `Tdoc` label overall, including 309 `Summary` nodes without TDoc numbers. The `tdoc_absence_accounting` table in baseline_snapshot_2026-09-15.md (a historical reference in the development checkout, excluded from distribution: `docs/common/baselines/baseline_snapshot_2026-09-15.md`) recorded 60,575 for that earlier build. `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` removed `R3-185310-1` and `R3_230984` (legacy names with separate canonical nodes), and `R3-252796` (no parsed output or Phase 1 list row to support it). It also removed four `phase-6-backfill` nodes for which an attachment document number was appended to the RAN3 TDoc number: `R3-237153_attach_S2-2311681`, `R3-237154_attach_S2-2311522`, `R3-237154_attach_S2-2311523`, and `R3-237156_attach_S5-237084`. `scripts/common/data-integrity/check_kg_tdoc_identity.py` checks for reintroduced legacy names. `scripts/common/data-integrity/check_tdoc_number_issuer.py` checks for reintroduced attachment suffixes.
- `MATCH (c:CR)` returned 24,028 nodes. The 24,004 nodes that are both TDocs and CRs match the Phase 1 CR count. No TDoc of type `other` had a CR label. The remaining 24 CR nodes have no `Tdoc` label. The count of 24,397 in §3 of the same baseline was recorded when there were 389 CR nodes created by Phase 4 only.
- Neo4j counts include more than Phase 1. The same database accumulates Phase 2–5 loads, Phase 10 and 11 incremental loads, and recovered orphan nodes.

## Known limitations

- **TDocs without a contact (`hasContact`):** 5,808 in total (2,136 Tdoc, 2,875 CR, and 797 LS), counted in `tdocs.jsonld`. Spec §9.2 requires `presentedAt` and allows zero or more `hasContact` relationships. `04_validation.py` only checks `presentedAt` as a required relationship, so the required-properties checks pass in `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` and these counts do not appear there.
- **References to missing targets:** 11 `hasContact` references (for example, `tdoc:contact/0`) and one `replyTo`. All `relatedTo` references resolve to WorkItem instances, and no `replyIn` targets are missing. The validation report separately lists 17 `replyTo` and 43 `originalLS` references to documents outside 3GPP and 1,844 `submittedBy` references to low-frequency companies without a Company instance.
- **Undefined values in the For column:** The `-`, `discussion`, `approval`, and `Endorsment` values described above are retained as recorded.
- **Undefined TDoc Status values:** Ten values, totaling 88 occurrences. Section 8.2 of the Spec defines `endorsed (BL)` (469 occurrences) as a RAN3-specific value. It is in the status enumeration in `04_validation.py` and excluded from these figures. In descending order, the undefined values are `replied to` (35), `Noted` (18), `Endorsed` (17), `Agreed` (5), `partially approved` (4), `Endorsed (BL)`, `technically endorsed`, `Technically endorsed`, and `endorsed (IL)` (two each), and `Email Approval` (one). `04_validation.py` lists only the top five for each enum and does not report that it omitted the others.

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN3/phase-1/
├── README.md                                    # This document
├── step1_ontology.md                            # Step 1 details
├── step2_database.md                            # Step 2 details
├── step3_query-interface.md                     # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Specification

scripts/tsg/RAN/formal/RAN3/phase-1/
├── jsonld/                                      # JSON-LD generation
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # Extracts meeting IDs from filenames
│   ├── submitter_roles.py                       # Strips role labels from Source values (shared by 01 and 03)
│   ├── date_swap.py                             # Detects day/month swaps by column (used by 03)
│   └── tdoc_list_binding.py                     # Checks alignment between column names and values
├── neo4j/                                       # Neo4j load
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Cypher CQ validation

ontology/intermediate/tsg/RAN/formal/RAN3/phase-1/company_aliases_significant.json   # 188 normalized companies
ontology/output/tsg/RAN/formal/instances/phase-1/RAN3/   # 9 JSON-LD files and processing records, about 49 MB
logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json     # CQ dataset (25 questions)
logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json   # Cypher CQ validation results
logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md     # JSON-LD validation report
```

`03_tdoc_instances.py` rewrites `duplicate_input_merge.txt` and `skipped_non_tdoc_files.txt` in the output directory on each run.

`scripts/common/cq/data-quality/` generates the three `cq_test_dataset.dq_*candidates.json` files under `logs/tsg/RAN/formal/RAN3/phase-1/`. They contain candidate data-quality CQs.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-1

# Step-1: Generate and validate JSON-LD
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Start Neo4j and load the graph
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # Reads the password from the repository root .env
python3 neo4j/01_load_kg.py

# Step-3: Run CQs (Neo4j must be running on port 7689)
python3 validation/01_validate_cq_cypher.py
```

## Related documentation

- [Step-1: Build the ontology](step1_ontology.md)
- [Step-2: Build the database](step2_database.md)
- [Step-3: Validate the CQs](step3_query-interface.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs(Tdoc_list).md)
- [Initial survey](../phase-0/ran3_pre_research.md)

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
