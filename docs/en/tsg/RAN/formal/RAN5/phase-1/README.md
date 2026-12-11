# RAN5 Phase-1: Knowledge Graph Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-1/README.md)

## Overview

Build a knowledge graph from 3GPP RAN5 TDoc lists and verified supplements drawn from document covers and meeting reports. The graph supports tracing document relationships, including revisions and liaison statement (LS) replies, as well as contributions by company and meeting outcomes. RAN5 handles conformance test specifications for devices, including the 38.5xx series. In the Excel baseline, 85.8% of TDocs were CRs modifying test specifications.

## Goals

- **Users:** Standardization engineers.
- **Main capabilities:** Find TDocs, trace relationships between documents, analyze contributions by company, and look up meeting history.
- **Competency questions (CQs):** 25 questions in `logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`.

## Input data

| Input | Format | Location |
|-------|--------|----------|
| TDoc list (Excel) | Structured | `ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/` (38 .xlsx files) |
| Source supplements | CR covers and meeting reports, with original ZIP, SHA, and cited location | `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json` |
| Identity corrections | Original and canonical values, source SHA, and full report entry | `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_identity_corrections.json` |

There are 38 files across 37 meetings (#76 through #112). The four file formats use different column labels.

| Format | File count | Meetings | Column mapping |
|--------|------------|----------|----------------|
| `TDoc_List_Meeting_RAN5#N.xlsx` (31 columns) | 18 | #76 through #90, #92-e, #93-e, #96-e | Use the standard names as written. |
| `TDoc_List_Meeting_RAN5#N.xlsx` and `TDoc_List_TSGR5_..._{city}.xlsx` (36 columns) | 10 | #98 (Athens), #101 through #104, #106, #107, #109, #111, #112 | Use the standard names as written. |
| `TdocList_master_local_R5#N_....xlsx` (41 columns) | 8 | #91-e, #94-e, #95-e, #97, #98, #99, #100, #105 | Map labels such as `Tdoc`, `Doc-type`, `Decision`, and `CRnbr` to standard names with `COLUMN_NAME_MAP_41`. |
| `tdocList_3GU_format_MMexport_{date}.xlsx` | 2 | #108, #110 | Map labels with `COLUMN_NAME_MAP_3GU`. |

- The filenames for the 3GU format have no meeting number. Resolve it from the export date (`2025-09-05` to #108 and `2026-02-23` to #110), using `_3GU_DATE_TO_MEETING` in `jsonld/meeting_id.py`.
- Identical copies of the column maps (`COLUMN_NAME_MAP_41` and `COLUMN_NAME_MAP_3GU`) appear in `01_company_normalization.py`, `02_reference_classes.py`, and `03_tdoc_instances.py`.
- Only meeting #98 has two lists (`TDoc_List_TSGR5_98_Athens.xlsx` and `TdocList_master_local_R5#98_1003.xlsx`). The files are read in filename order, so the Athens file is read first.

The parser merges lists for the same meeting column by column. When only one value is present, it uses that value. When one status is `available` and the other is a decided status, it takes the decided one. When two nonempty values differ, it keeps the value read first. The recorded merge filled 26,986 empty cells across 24 columns, changed two statuses from `available` to `reserved` (`R5-231172` and `R5-231173`), and found 1,214 conflicting values. For all conflicts, the master_local value was discarded. `Reservation date` (615 conflicts) and `TSG CR Pack` (513) account for most of them. No TDoc number is shared between meetings. Merges are logged in `duplicate_input_merge.txt` in the output directory.

The parser reads only the first sheet of each workbook. It skips files with fewer than 10 columns as non-TDoc inputs and records them in `skipped_non_tdoc_files.txt`. There were none in this input set, so it did not create that file.

## Steps

| Step | Task | Script | Details |
|------|------|--------|---------|
| Step-1 | Normalize company names, generate reference classes and TDoc instances, and validate JSON-LD | `jsonld/01_company_normalization.py` through `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Load Neo4j and validate by running 25 CQs directly in Cypher, without an LLM | `neo4j/01_load_kg.py`, `validation/01_validate_cq_cypher.py` | [step2_database.md](step2_database.md) |

`scripts/capability/answer/answer_pipeline/` handles natural-language questions and answers.

## Source supplements and identity validation

Adding seven CRs verified in the documents of selected meetings brings the canonical TDoc count to 65,382 (8,750 Tdoc, 56,094 CR, and 538 LS). The source dispositions for these seven CRs are five agreed and two revised. The build also aligns 14 existing CR identities for which the cover and report agree and the direct revision lineage of four existing documents linked to missing intermediate revisions. The sequences `R5-180582 → R5-181570 → R5-181607` and `R5-196130 → R5-197472 → R5-197473` preserve the three distinct documents in each chain. The actual CR revision of `R5-181607` is 2.

`common/tdoc_source_supplements.py` and `common/tdoc_source_identity_corrections.py` check the source SHA, accepted Word block, CR cover, and full report entry together. `03_tdoc_instances.py` and the independent count predictor apply the same source records for the selected meetings, so regeneration matches the expected counts based on the input documents. They resolve Company, Meeting, Spec, Release, and WorkItem using existing canonical identifiers and retain administrative metadata such as reservation dates and contacts to the extent documented in the source. Reservation date is optional under Spec Step 6 §9.1.

The reconciliation record captures the pre-change state and exact readback for files, nodes, and relationships (generated after execution, excluded from distribution: `logs/common/RAN5/verification/ontology-system-review/phase1_source_reconciliation.json`). The review record captures the source interpretation and regeneration checks (generated after execution, excluded from distribution: `logs/common/RAN5/verification/ontology-system-review/phase1_source_review.md`). `scripts/tsg/RAN/formal/common/reconcile_tdoc_source_supplements.py` performs incremental repair and preserves properties and relationships added by other phases, including CR body content and CR Packs.

## Characteristics of the earlier Excel snapshot

The observations and baseline table below preserve measurements from before the seven CRs were added. See the preceding section and the linked pre-change and readback records for the current source-based count and reconciliation scope.

- **TDoc numbering:** `R5-` followed by six digits (`R5-NNNNNN`).
- **Query terminology and scope.** Testing queries use conformance terminology such as “test case,” “test tolerance,” “Test Point,” and “signalling.” The 77 Phase 1 Spec instances cover the 34, 36, 37, 38, and 51 series. See the [Phase-2 README](../phase-2/README.md) for meeting decision classes and counts.
- **Electronic and bis meetings.** The snapshot contains no bis meetings. Meetings #86 through #96 were electronic and keep `-e` in `meetingNumber` (for example, `RAN5#91-e`) while omitting it from `canonicalMeetingNumber` (`RAN5#91`). `jsonld/meeting_id.py` is the single implementation for deriving meeting IDs from filenames. The loader connects Tdoc and Meeting using `MATCH`, so separate implementations could silently omit relationships if they produced different IDs.
- **CRs account for most TDocs.** Of 65,375 TDocs, 56,087 (85.8%) were in the CR class (types CR, draftCR, or pCR). The types were 54,094 CR, 1,959 pCR, and 34 draftCR. `crCategory` was overwhelmingly F, with 53,926 occurrences (99.7%), followed by B (113), A (60), and D (5). The specifications most frequently modified (`modifies`) were 38.523-1 (8,344, 14.9%), 38.533 (6,517), 38.521-1 (5,195), 38.508-1 (5,139), and 38.521-3 (2,910).
- **Joint contributions.** In the Excel baseline JSON-LD, 18,050 TDocs (27.6%) list two or more companies in `submittedBy`.
- **The minimum contribution count for Company instances is configurable.** `01_company_normalization.py --min-company-tdocs` defaults to 10. Small-scope validation can use 1. With the default threshold, 188 of 430 normalized companies had at least 10 contributions and became Company instances. The 595 `submittedBy` values (250 IDs) for companies below the threshold have no target. `submitter_roles.py` strips role labels such as `Moderator (…)` and `Rapporteur` in the Source column, so fragments that once resulted from splitting a cell (`INC_`, `LTD`, and so on) are no longer present. Validation counts missing low-frequency targets as informational. The Neo4j loader uses `MATCH`, so these values do not produce `SUBMITTED_BY` relationships.
- **Company normalization uses no LLM.** `01_company_normalization.py` preserves commas inside parentheses, separates role labels such as `Moderator (…)`, standardizes case, and applies an alias dictionary (action 4, “Apply the alias dictionary,” in Spec Step 7 §9.2).
- **Some TDocs have multiple values in one property.** This occurs in one TDoc for `revisedTo`, 29 for `replyTo`, and three for `replyIn`.
- **4,856 TDocs have no contact (`hasContact`).** This comprises 4,400 CR, 413 Tdoc, and 43 LS. Spec Step 6 §9.2 only requires the `presentedAt` relationship on Tdocs. Accordingly, `04_validation.py` does not require `hasContact`.
- **18,455 TDocs have no upload date (`uploadedDate`).** The field is absent from all 16,730 TDocs for the seven meetings with 41-column files (#91-e, #94-e, #95-e, #97, #99, #100, and #105) and two 3GU meetings (#108 and #110). The other 1,725 omissions span multiple meetings. The 41-column format records availability (`Available`) in place of an upload date.
- **787 TDocs have no For value.** All nonempty values are among the eight listed in Spec Step 6 §8.3.
- **Column misalignment stops the run.** The parser reads the list by column name, so an extra cell in a row can silently shift values. `02_reference_classes.py` and `03_tdoc_instances.py` use `tdoc_list_binding.py` to refuse inputs that place nondate values in date columns (`Reservation date`, `Uploaded`) or dates in reference columns (`Is revision of`, `Revised to`, `Reply to`, `Reply in`, `Original LS`). RAN5 has no files declared as having an extra column in their body.
- **Dates stored as text.** Export locale settings vary by meeting. Twelve-hour timestamps such as `9/28/2025 11:21:22 PM` use month-first order, while 24-hour timestamps with slashes such as `19/07/2024 09:44:47` use day-first order. `safe_datetime` in `03_tdoc_instances.py` parses the two formats accordingly and converts them to ISO format. A time without a date (`00:00:00`, the Excel value 0) is omitted. Mixing unparsed strings with ISO values would give incorrect date comparisons and sorting.
- **Neo4j:** Container `neo4j-tdoc-ran5`, ports 7478 (HTTP) and 7691 (Bolt).

## Excel baseline counts

The table preserves the counts from JSON-LD and Neo4j before the source supplements. See “Source supplements and identity validation” for the current TDoc count.

| Item | Value |
|------|-------|
| TDoc-list files | 38 across 37 meetings |
| JSON-LD TDocs | 65,375 = 8,750 Tdoc + 56,087 CR + 538 LS |
| JSON-LD reference classes | 37 Meeting, 13 Release, 188 Company, 327 Contact, 407 WorkItem, 9,246 AgendaItem, 77 Spec, and 152 WorkingGroup |
| JSON-LD validation | Instance counts, required properties, and internal references passed. Enum checks warned on `Rel-20` and `Rel-21` in `releaseName`. See “Validation scope and interpretation.” |
| Cypher CQ validation | 25/25 passed (`cq_cypher_results.json`). The result has no dataset hash, so the file timestamps are the only clue to whether it used the current dataset. The result is newer than the dataset. |
| Neo4j nodes and relationships | 247,121 and 1,488,988 |
| Neo4j TDocs | `:Tdoc` 65,375, `:CR` 59,672, `:LS` 538, `:Meeting` 37, `:Company` 188 |
| Main Neo4j relationships | `SUBMITTED_BY` 87,869, `RELATED_TO` 76,128, `PRESENTED_AT` 65,375, `BELONGS_TO` 63,396, `TARGET_RELEASE` 61,224, `HAS_CONTACT` 60,519, `MODIFIES` 59,672, `IS_REVISION_OF` 18,359, `REVISED_TO` 18,359, `REPLY_TO` 69, `REPLY_IN` 69, `ORIGINAL_LS` 0 |

Notes:

- The 59,672 `:CR` nodes are the 56,087 JSON-LD CRs plus 3,585 Phase 4-only nodes (`_createdBy='phase-4-backfill'`, no `:Tdoc` label).
- Counts for `:Company` (188), WorkItem (407), and WorkingGroup (152) match the JSON-LD.
- There is one `MODIFIES` relationship per `:CR` node: 59,672 (56,087 JSON-LD CRs and 3,585 `phase-4-backfill` CRs).
- The 169 Spec nodes comprise 93 Specs without a release (`specRelease` absent) and 76 release-key variants. The 93 Specs include 77 in JSON-LD and 16 added dynamically by Phase 4 (`_dynamic`). The 9,248 AgendaItem nodes include the 9,246 recorded above and two added by Phase 2 (#94 agenda items 6.6.8.2 and 5.3.40.1). Three of the 61,224 `TARGET_RELEASE` relationships come from Phase 5 TRs.
- The counts match for `IS_REVISION_OF` and `REVISED_TO`, and separately for `REPLY_TO` and `REPLY_IN`, because loader step 4.16 in `01_load_kg.py` fills in the inverse when only one direction exists.
- There are no `ORIGINAL_LS` relationships because all 279 `originalLS` values point to documents from another WG (211) or outside 3GPP (68). Spec Step 7 §8.2 excludes these documents from TDoc node creation.
- Neo4j counts reflect more than Phase 1. Phase 2–11 loads and Phase 10/11 incremental updates accumulate in the same database.

## Validation scope and interpretation

- **Certain missing reference targets are not counted as errors.** The validator accepts references starting with `tdoc:R`, `tdoc:S`, or `tdoc:C` as documents from another meeting or WG. As a result, it does not count 12 `replyTo` values that refer to `R5-` TDocs absent from JSON-LD. Eight values are complete TDoc numbers (seven distinct numbers, including `R5-172980`), three combine a RAN5 number and a non-3GPP document number in one value, and one includes a title after the number (`R5-193685 LS on New GSMA PRD ...`). `isRevisionOf` and `revisedTo` also each contain one reference to a TSG document (`RP-221300` and `RP-230602`). Under Spec Step 7 §8.1, these do not become Neo4j relationships.
- **Two numbers in one `Reply to` cell.** If a cell consists only of TDoc numbers and delimiters, as in `R5-192831 / R4-1902819`, `C1-172873/S4-170708`, or `R1-1907993 (R2-1908160)`, `03_tdoc_instances.py` creates one reference per number. That yields 155 references across 126 TDocs with `replyTo` values, 67 of which link to RAN5 documents. If the value includes a title (`R5-193685 LS on New GSMA PRD ...`), the parser treats the whole cell as one ID because it cannot tell whether a number in the title is the target. It also leaves values containing a non-3GPP document number intact, as in `R5-184116 / CAG-18-335`.
- **Reference class reporting and identity validation.** Section 1 of the validation report lists counts for eight classes, including Meeting, Release, and Company, with an expected value of 0 and a separate measured count. The current `04_validation.py` reads expected Tdoc, CR, and LS counts from `phase1_count_contract` and separately calls `verify_jsonld_identities` to compare original identities with the generated output.
- **Different release lists within the Spec.** The data includes `Rel-20` (23 TDocs) and `Rel-21` (one TDoc, `R5-264018`). Spec Step 6 §8.6 lists only Rel-8 through Rel-19, while P1-V09 in Appendix A goes through Rel-21, reflecting the data. `04_validation.py` follows §8.6, so both values produce enum warnings. These warnings were declared in `KNOWN_WARN_AXES` at the time. See [Step-1's warning declaration comparison](step1_ontology.md#validation-stage-d) for current exit criteria.
- **The validation report's section 5 title differs from the results.** The title says “Some validations failed,” but the enum warning is the only nonpassing item.
- **What a CQ pass covers.** `01_validate_cq_cypher.py` checks the minimum row count (default: 1) and shared query contracts from `cq_anchor_guard`. For `nonnull_columns`, each returned row must have the declared column and a non-null value. For `nonzero_columns`, each declared column must not consist entirely of zero values across the results. Check the returned values and aggregate populations against the source to determine whether the query answers the question. The recorded CQ6-3 (“What is the share of CRs?”) used a numerator of 59,672 CRs that includes 3,585 Phase 4 CRs without the `:Tdoc` label. Interpret the numerator and denominator populations together.

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN5/phase-1/
├── README.md                                    # This document
├── step1_ontology.md                            # Step 1 details
├── step2_database.md                            # Step 2 details, including CQ validation
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec

scripts/tsg/RAN/formal/RAN5/phase-1/
├── jsonld/                                      # JSON-LD generation
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # Extracts meeting IDs from filenames (shared by 02 and 03)
│   ├── submitter_roles.py                       # Strips role labels from Source values (shared by 01 and 03)
│   └── tdoc_list_binding.py                     # Checks alignment between column names and values (shared by 01, 02, and 03)
├── neo4j/                                       # Neo4j load
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Cypher CQ validation

ontology/intermediate/tsg/RAN/formal/RAN5/phase-1/
├── company_raw.json                             # Company names and contribution counts from the Source column
├── company_aliases.json                         # 430 normalized companies
└── company_aliases_significant.json             # 188 companies with at least 10 contributions

ontology/output/tsg/RAN/formal/instances/phase-1/RAN5/   # 9 JSON-LD files and 1 run record, about 58.9 MiB
logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json     # CQ dataset (25 questions)
logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json   # Cypher CQ validation results
logs/tsg/RAN/formal/RAN5/phase-1/VALIDATION_REPORT.md     # JSON-LD validation report
```

`03_tdoc_instances.py` rewrites `duplicate_input_merge.txt` in the output directory on each run.

`scripts/common/cq/data-quality/` generates `cq_test_dataset.dq_candidates.json` and `cq_test_dataset.dq_tier4_candidates.json` under `logs/tsg/RAN/formal/RAN5/phase-1/`. They contain candidate data-quality CQs.

## Run the pipeline

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-1

# Step-1: Generate and validate JSON-LD
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Start Neo4j and load the graph
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # Reads the password from the repository root .env
python3 neo4j/01_load_kg.py

# Step-2: Run CQs (Neo4j must be running on port 7691)
python3 validation/01_validate_cq_cypher.py
```

## Related documentation

- [Step-1: Build the ontology](step1_ontology.md)
- [Step-2: Build the database and validate CQs](step2_database.md)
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
