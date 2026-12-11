# RAN1 Phase-1: Knowledge Graph Construction

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-1/README.md)

## Overview

Build a knowledge graph from the metadata in 3GPP RAN1 TDoc List spreadsheets.

## Purpose

- **Audience:** Standards engineers.
- **Main uses:** Search TDocs, trace document relationships, analyze contributions by company,
  and find document history.
- **Competency questions (CQs):** 25, defined in the
  [design specification](design-spec/tdoc_ontology_specs(Tdoc_list).md).

## Input data

| Input | Format | Path |
|---|---|---|
| TDoc List (Excel) | Structured | `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/` (62 files, RAN1#84 through #124bis) |

In that input set, each file corresponded to one meeting and `duplicate_input_merge.txt`
was empty. For later inputs, consult the processing record for that run.

## Steps

| Step | Work | Details |
|---|---|---|
| Step-1 | Design the ontology, verify the data, generate JSON-LD instances, and validate against the design | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Compare the n10s plugin and direct Cypher for Neo4j loading, choose direct Cypher, and validate 25 CQs in Cypher | [step2_database.md](step2_database.md) |

Step 2 performs CQ validation. Natural-language question answering lives in
`scripts/capability/answer/answer_pipeline/`.

## RAN1 data characteristics

- TDoc format: `R1-YYNNNNN` (for example, `R1-2500001`).
- The meeting ID preserves the file name's bis marker (`b`) and electronic meeting marker
  (`-e`), as in `RAN1_100b-e`. The number without `-e` is stored separately in
  `canonicalMeetingNumber`.
- RAN1#100 has two lists, `_100` with 146 items and `_100_e` with 1,340. These produce
  `RAN1_100` and `RAN1_100-e`, both with `canonicalMeetingNumber` set to `RAN1#100`.
  They are not duplicate meetings. The planned Athens meeting was canceled and replaced with
  an electronic meeting (see “Main facts summary” in its final report). Every contribution
  in `_100`, from `R1-2000001` to `R1-2000146`, has status `withdrawn`. The electronic list
  starts at `R1-2000147`. Its final list and report contain none of the 146 old numbers.
  For 85 of the 146, documents with the same title and submitter appear in the electronic
  list under new numbers, for example `R1-2000003` became `R1-2000151`. Keep the nodes
  separate. `check_meeting_consistency.py` treats meetings with all TDocs withdrawn as
  not held and excludes them from duplicate counts.
- `revisedTo` and `replyTo` allow multiple values, with cardinality `0..*`.
- Create Company nodes for companies whose contributions, summed across aliases, meet
  `--min-company-tdocs` in `jsonld/01_company_normalization.py`. The default is 10,
  and smoke uses one.
- Deduplicate AgendaItem by the composite key of meeting and agenda number. Skip agenda
  files with no identifiable meeting in the name and rows with malformed Spec values,
  rather than stopping the run (`jsonld/02_reference_classes.py`).
- Stop if headers and cell values do not align. An extra body column can shift values
  without an error because the list is read by header. `02_reference_classes.py` and
  `03_tdoc_instances.py` use `tdoc_list_binding.py` to reject non-date values in
  `Reservation date` or `Uploaded` and dates in reference columns `Is revision of`,
  `Revised to`, `Reply to`, `Reply in`, and `Original LS`.
- An export can represent dates as locale-dependent strings. A 12-hour value such as
  `9/28/2025 11:21:22 PM` uses month first, whereas a 24-hour slash-delimited value such as
  `19/07/2024 09:44:47` uses day first. `safe_datetime` in `03_tdoc_instances.py`
  converts both readings to ISO. Time-only cells, such as `00:00:00` or Excel value 0,
  do not provide a date and stay unset. Keeping original strings mixed with ISO dates
  would distort sorting and comparison.
- Some Excel date values may still have exchanged month and day. Before merging revisions,
  `03_tdoc_instances.py` checks dates by column with `date_swap.py` (see its docstring).
  No RAN1 column satisfied the rule, so no column was changed and
  `swapped_date_columns.txt` was not generated. In each column, ambiguous cells whose day
  is at most 12 include some that are in range as read and some that remain out of range
  either way. The rule does not swap a whole column in those cases and has no row-level
  correction for outliers. The KG preserves the values as read. In the `Uploaded` column
  of `TDoc_List_TSGR1_100_e.xlsx`, 131 cells are outside the interval defined by cells
  with day 13 or greater as read, but inside it if swapped. For `R1-2001482` and
  `R1-2001483`, however, only the original `Uploaded` value is consistent with the same
  row's `Reservation date`: swapping would put upload before reservation. There are 19
  such cells each in `Reservation date` and `Uploaded` in `TDoc_List_TSGR1_97.xlsx`,
  and one each in `TDoc_List_TSGR1_98.xlsx`. For `R1-1704021` in `TDoc_List_TSGR1_88.xlsx`,
  both date columns read as the date in the table below, and nearby TDocs' reservation
  dates (March 30 and April 2) do not settle the correct reading.

The dates in the warning above identify source values and the basis for the judgment.
They are not document revision dates.

| Date value | Source and column | Comparison and decision |
|---|---|---|
| 2020-02-13 | `Uploaded` in `TDoc_List_TSGR1_100_e.xlsx` | Start of the interval defined by cells with days 13 and above |
| 2020-03-18 | Same file and column | End of that interval |
| 2020-11-03 | Original `Uploaded` reading for `R1-2001482` and `R1-2001483` in that file | Later than the reservation below, so it is consistent with reservation |
| 2020-03-15 | `Reservation date` for the same TDocs | The reservation used to compare the two upload readings |
| 2020-03-11 | Swapped `Uploaded` reading for the same TDocs | Earlier than reservation, so not accepted for either row |
| 2017-03-04 | `Reservation date` and `Uploaded` for `R1-1704021` in `TDoc_List_TSGR1_88.xlsx` | Both columns contain the same date and adjacent TDocs' reservations leave the correct reading undetermined |

- Neo4j: container `neo4j-tdoc`, ports 7474 (HTTP) and 7687 (Bolt).

## Recorded figures

The JSON-LD figures come from outputs on disk and
`logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md` at the time of measurement. The
validation report's expected and actual class counts matched. Database figures below also
refer to that observation. Check later loads against their own run and validation records.

| Metric | Value |
|---|---|
| TDoc List files | 62 (62 meetings) |
| JSON-LD TDocs | 127,149 = 109,902 Tdoc + 10,820 CR + 6,427 LS (matches P1-V01 in the spec) |
| JSON-LD reference classes | 62 Meeting, 13 Release, 225 Company, 1,048 Contact, 429 WorkItem, 6,562 AgendaItem, 76 Spec, 140 WorkingGroup |
| Total JSON-LD instances | 135,704 |
| CQ Cypher validation | 25/25 PASS (`cq_cypher_results.json`, dataset_hash `1307eca3d5a43145`) |
| Neo4j TDoc nodes | 127,150 = 109,903 Tdoc + 10,820 CR + 6,427 LS (observed in RAN1 Neo4j) |
| Total Neo4j nodes and relationships | 390,043 and 1,882,323 across every phase in the same DB |

Notes:

- One Neo4j TDoc node, `R1-1706795`, has no JSON-LD instance. Phase 6 recovered it from a
  meeting document (`_createdBy` is `phase-6-backfill`). The `tdoc_absence_accounting`
  table in the historical development snapshot baseline_snapshot_2026-09-15.md also recorded
  127,150 loaded TDocs. That snapshot is not distributed
  (`docs/common/baselines/baseline_snapshot_2026-09-15.md`).
- Neo4j had 226 Company nodes, one more than the 225 JSON-LD instances. An older node
  (`tdoc:company/Huawei__HiSilicon`) remained in the DB after company normalization changed.
  The loader adds or updates with MERGE and does not delete nodes. The older node received
  one `SUBMITTED_BY` edge: its TDoc's `submittedBy` named a low-frequency company with no
  generated Company instance, but a prior node with the same ID remained in the DB and
  the loader matched it.
- Overall Neo4j counts include loads from Phase 2–5, incremental Phase 10/11 loads, and
  recovered orphan nodes, not just Phase 1.
- Stage 1-2 data validation in `step1_ontology.md` and figures in `step2_database.md`
  (including 59 meetings and 123,677) predate JSON-LD regeneration.

## Documents and scripts

```
docs/tsg/RAN/formal/RAN1/phase-1/
├── README.md                                    # This guide
├── step1_ontology.md                            # Step 1
├── step2_database.md                            # Step 2
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec

ontology/schema/tdoc-ontology.ttl                # Ontology schema (Turtle)

scripts/tsg/RAN/formal/RAN1/phase-1/
├── jsonld/                                      # JSON-LD generation
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # Derive the meeting ID from the file name
│   ├── submitter_roles.py                       # Parse role annotations in Source
│   └── tdoc_list_binding.py                     # Verify alignment between headers and values
├── neo4j/                                       # Neo4j load
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher validation

ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/   # Nine JSON-LD files and one processing record, about 86 MiB
logs/tsg/RAN/formal/RAN1/phase-1/cq_test_dataset.json     # CQ dataset (25 questions)
logs/tsg/RAN/formal/RAN1/phase-1/cq_cypher_results.json   # CQ Cypher validation results
logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md     # JSON-LD validation report
```

## References

- [Step-1: Ontology construction](step1_ontology.md)
- [Step-2: Database construction](step2_database.md)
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
