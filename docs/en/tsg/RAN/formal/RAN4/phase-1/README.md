# RAN4 Phase-1: Knowledge Graph Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-1/README.md)

## Overview

Build a knowledge graph from metadata in the 3GPP RAN4 TDoc-list workbooks. The graph supports tracing document relationships, including revisions and liaison statement (LS) replies, as well as contributions by company and meeting outcomes.

## Goals

- **Users:** Standardization engineers.
- **Main capabilities:** Find TDocs, trace document relationships, analyze contributions by company, and look up meeting history.
- **Competency questions (CQs):** 25 questions in `logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json`.

## Input data

| Input | Format | Location |
|-------|--------|----------|
| TDoc list (Excel) | Structured | `ontology/input/tsg/RAN/formal/meetings/RAN4/TDoc_List/` (65 files: 55 .xlsx and 10 .xlsm) |

The 65 files cover 61 meetings. The four extra files are handled as follows:

- Skip `TDoc_List_Meeting.xlsx` because its name does not identify a meeting (2,885 TDocs). The parser reads #94-e from `TDoc_List_Meeting_RAN4#94-e.xlsx`, which has identical contents.
- #114bis, #115, and #117 each have two lists. Every row in the file read second is for a TDoc already loaded, so those files do not create new TDocs: `TDoc_List_Meeting_RAN4#114-BIS.xlsx` (2,194 rows), `TDoc_List_Meeting_RAN4#115.xlsx` (3,621 rows), and `TDoc_List_TSGR4_117.xlsx` (3,242 rows).

The parser merges lists for the same meeting column by column. When only one value is present, the parser uses it. When one status is `available` and the other is a decided status, it uses the decided one. When two nonempty values differ, it retains the value read first. Files are read in filename order, so for #114bis and #115 the values from the files beginning with `R4-` take precedence. The recorded merge filled 100 empty cells (82 of them `TSG CR Pack`), replaced one `available` status with a decided status, and found 44 conflicting values (38 in the #115 `Contact ID` column). The output directory records merges in `duplicate_input_merge.txt` and skipped files in `skipped_non_tdoc_files.txt`.

Five filenames include both a TDoc number and agenda numbers, as in `R4-2105177 TDoc_List_Meeting_RAN4#98-bis-e 7.1 7.3-7.6, 7.16 first round.xlsx`. These are the only lists for #98bis-e, #99-e, #101-e, #101bis-e, and #102-e. Their row counts (2,970 to 4,044) are comparable to the complete lists of nearby meetings, so the parser treats them as complete lists.

The parser reads only the first sheet of each workbook. It skips files with fewer than 10 columns as non-TDoc inputs. The recorded dataset contains none.

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Normalize company names, generate reference classes and TDoc instances, and validate JSON-LD | `jsonld/01_company_normalization.py` through `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Load Neo4j | `neo4j/01_load_kg.py` | [step2_database.md](step2_database.md) |
| Step-3 | Validate by running 25 CQs directly in Cypher, without an LLM | `validation/01_validate_cq_cypher.py` | [step3_query-interface.md](step3_query-interface.md) |

## Characteristics of RAN4 inputs

- **TDoc numbering:** `R4-` followed by seven digits (`R4-NNNNNNN`). Only #78 through #80bis use six digits (`R4-16NNNN`).
- **Column names vary by meeting.** Early lists use `TDoc #`, `Tdoc`, `Spec #`, and `CR #`. `COLUMN_NAME_MAP` in `03_tdoc_instances.py` maps them to standard names such as `TDoc`, `Spec`, and `CR`.
- **Bis meetings.** Normalize `-BIS`, `-bis`, and `-bis-e` in filenames to lowercase `bis`. The meeting number (`meetingNumber`) retains the electronic meeting indicator, as in `RAN4#98bis-e`, while `canonicalMeetingNumber` drops it, as in `RAN4#98bis`. `jsonld/meeting_id.py` is the single implementation of filename-to-meeting ID extraction. The loader connects Tdoc and Meeting with `MATCH`, so separate implementations could silently omit relationships if they produce different IDs. Section 3 of [meeting_id_normalization.md](../../../../build/standards/meeting_id_normalization.md) specifies the rule.
- **Joint contributions.** 39,284 TDocs (22.5%) have two or more companies in `submittedBy`.
- **The minimum contribution count for Company instances is configurable.** `01_company_normalization.py --min-company-tdocs` defaults to 10 TDocs. The smoke run uses 1. The figures below reflect the default threshold and include 301 Company instances. 1,637 `submittedBy` values (604 distinct values) refer to companies under the threshold that have no corresponding JSON-LD instance. Validation counts these as informational. The Neo4j loader uses `MATCH`, so it normally creates no `SUBMITTED_BY` relationship for these values. It can still connect them to an existing Company node with the same ID from a previous load (see the Company note below).
- **CRs are common.** The TDoc types include 36,625 CR, 25,191 draftCR, and 15,585 pCR, a combined 77,401 (44.3%).
- **Values in the For column vary in case.** In addition to standard values, it contains 368 occurrences of `discussion`, 170 of `-`, 69 of `approval`, five of `agreement`, one of `approved`, and one of `information`.
- **Some TDocs have multiple values in one property.** This occurs in 26 TDocs for `revisedTo`, 154 for `replyTo`, 83 for `replyIn`, and three for `originalLS`.
- **Column misalignment stops the run.** The parser reads the list by column name, so an extra cell in a row can silently shift values. `02_reference_classes.py` and `03_tdoc_instances.py` use `tdoc_list_binding.py` to refuse inputs that place nondate values in date columns (`Reservation date`, `Uploaded`) or dates in reference columns (`Is revision of`, `Revised to`, `Reply to`, `Reply in`, `Original LS`).
- **Dates stored as text.** Export locale settings vary by meeting. Twelve-hour timestamps such as `9/28/2025 11:21:22 PM` use month-first order, while 24-hour timestamps with slashes such as `19/07/2024 09:44:47` use day-first order. `safe_datetime` in `03_tdoc_instances.py` parses both formats and converts them to ISO format. A time without a date (`00:00:00`, the Excel value 0) is omitted. Mixing unparsed strings with ISO values would give incorrect date comparisons and sorting.
- **Neo4j:** Container `neo4j-tdoc-ran4`, ports 7477 (HTTP) and 7690 (Bolt).

## Recorded counts

These figures come from an earlier review of the JSON-LD files, `logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md`, and Neo4j queries on port 7690. They were not measured again for this documentation update.

| Item | Value |
|------|-------|
| TDoc-list files | 65 across 61 meetings |
| JSON-LD TDocs | 174,739 = 92,031 Tdoc + 77,401 CR + 5,307 LS |
| JSON-LD reference classes | 61 Meeting, 14 Release, 301 Company, 887 Contact, 1,284 WorkItem, 20,680 AgendaItem, 334 Spec, and 262 WorkingGroup |
| JSON-LD validation | Instance counts by class and the total passed. Required properties, internal references, and enums produced warnings. See “Known limitations” for counts. |
| Cypher CQ validation | 25/25 passed (`cq_cypher_results.json`). The questions in the dataset differ from those in §3 of Spec Step 1. Eight are aggregate queries that cannot fail on row count. See [step3_query-interface.md](step3_query-interface.md). |
| Neo4j nodes and relationships | 507,705 and 3,129,918 across all phases in the same database |
| Neo4j TDocs | `:Tdoc` 174,742, `:CR` 77,906, `:LS` 5,307, `:Meeting` 61, `:Company` 302 |

Notes:

- The 174,742 `:Tdoc` nodes are the 174,739 JSON-LD TDocs plus three not in JSON-LD: `R4-168898`, `R4-2107370`, and `R4-2203353`. Phase 6 found them in the vector database but not in the graph and created nodes (`_createdBy='phase-6-backfill'`). See pattern A in [orphan_detection_guide.md](../../../../build/process/orphan_detection_guide.md). `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` removed four incorrectly numbered nodes that coexisted with canonical ones: `R4-1913478.`, `R4-2103133x`, `R4‑2114488` (non-ASCII hyphen), and `R4-166772 CR Cat-M1 PRACH test cases for TDD in Enhanced Coverage`. `scripts/common/data-integrity/check_kg_tdoc_identity.py` checks for their reintroduction.
- The 77,906 `:CR` nodes are the 77,401 CRs from TDoc lists, 501 Tdoc nodes of list type `other` tagged as `:CR` by Phase 4 after parsing the CR documents, and four CR nodes created by Phase 4 only: `R4-1801044`, `R4-1801083`, `R4-1808635`, and `R4-1809527` (`_createdBy='phase-4-backfill'`).
- The 302 `:Company` nodes are the 301 JSON-LD instances plus one node absent from the current JSON-LD, `tdoc:company/UE_RF`. It remains from an earlier load because the loader does not delete nodes. It has four `SUBMITTED_BY` relationships. The four TDocs refer to a company below the 10-contribution threshold and therefore absent from JSON-LD, but the loader's `MATCH` finds the earlier node with the same ID.
- Neo4j counts reflect more than Phase 1. Phase 2–11 loads and Phase 10/11 incremental loads accumulate in the same database.

## Known limitations

- **TDocs without a contact (`hasContact`):** 2,304 altogether: 1,017 Tdoc, 1,149 CR, and 138 LS. Spec Step 6 §9.2 requires `presentedAt` and allows `hasContact` (0..*) and `belongsTo` (0..1) to be absent. Accordingly, `04_validation.py` no longer checks those two properties as required. The validation report's 26 required-property warnings are the 13 missing statuses and 13 missing reservation dates on the `Void` rows below. When both optional properties were checked, the total was 2,343 warnings (2,304 for `hasContact`, 13 for status, 13 for reservation date, and 13 for `belongsTo`).
- **13 TDocs without status, reservation date, or agenda item:** These are rows from the #82bis list titled `Void` (11) or `void` (2). Of 577 TDocs with that title, the other 564 have values in those fields.
- **References to missing targets:** One `revisedTo` is unresolved: `R4-166514` refers to `tdoc:166660`, which lacks the `R4-` prefix. The validator accepts references starting with `tdoc:R`, `tdoc:S`, or `tdoc:C` as documents from another meeting or WG. It therefore does not count references to TDocs beginning with `R4-` but missing from the JSON-LD as errors: 23 `replyTo`, 11 `isRevisionOf`, four `replyIn`, and three `revisedTo`.
- **Undefined enum values:** These are retained as recorded.
  - type: 846 `WID revised`, 498 `WID new`, 51 `SID new`, three `SID revised`, and one `ToR`. Spec Step 6 §8.1 lists `WID new`, but the type enum in `04_validation.py` omits it. The other four are also absent from the Spec. Conversely, `04_validation.py` accepts `TS or TR cover` (17 occurrences) even though it is absent from Spec §8.1. `CR pack` and `WI summary` appear only in the enum as well. The 14 entries in Spec §8.1 match the RAN3 Spec.
  - status: 28 `Endorsed`, seven `replied to`, three `Return to`, one `conditionally approved`, one `Endorseed`, and one `??????`.
  - for: The six values described under “Characteristics of RAN4 inputs.”
  - releaseName: One `Rel-21`.

  The validation report does not show status `??????` or for `information`. `04_validation.py` lists only the top five values for each enum and does not indicate that it omitted other values.

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN4/phase-1/
├── README.md                                    # This document
├── step1_ontology.md                            # Step 1 details
├── step2_database.md                            # Step 2 details
├── step3_query-interface.md                     # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Specification (1,754 lines)

scripts/tsg/RAN/formal/RAN4/phase-1/
├── jsonld/                                      # JSON-LD generation
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # Extracts meeting IDs from filenames
│   ├── submitter_roles.py                       # Strips role labels from Source values
│   └── tdoc_list_binding.py                     # Checks alignment between column names and values
├── neo4j/                                       # Neo4j load
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Cypher CQ validation

ontology/intermediate/tsg/RAN/formal/RAN4/phase-1/company_aliases_significant.json   # 301 normalized companies
ontology/output/tsg/RAN/formal/instances/phase-1/RAN4/   # 9 JSON-LD files and 2 run records, about 136.6 MiB
logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json     # CQ dataset (25 questions)
logs/tsg/RAN/formal/RAN4/phase-1/cq_cypher_results.json   # Cypher CQ validation results
logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md     # JSON-LD validation report
```

`03_tdoc_instances.py` rewrites `duplicate_input_merge.txt` and `skipped_non_tdoc_files.txt` in the output directory on each run.

`scripts/common/cq/data-quality/` generates the three `cq_test_dataset.dq_*candidates.json` files under `logs/tsg/RAN/formal/RAN4/phase-1/`. They contain candidate data-quality CQs.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-1

# Step-1: Generate and validate JSON-LD
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Start Neo4j and load the graph
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # Reads the password from the repository root .env
python3 neo4j/01_load_kg.py

# Step-3: Run CQs (Neo4j must be running on port 7690)
python3 validation/01_validate_cq_cypher.py
```

## Related documentation

- [Step-1: Build the ontology](step1_ontology.md)
- [Step-2: Build the database](step2_database.md)
- [Step-3: Validate the CQs](step3_query-interface.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs(Tdoc_list).md)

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
