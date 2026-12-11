# Meeting folders and report names by WG

**English** · [한국어](../../../../tsg/build/phase-0/wg_report_naming_patterns.md)

> This guide covers RAN1–RAN5 meeting folder names, TDoc identifiers, report versions, and verification against the source.
> FTP paths and prefixes come from `axis.WG_REGISTRY`. Collection scope follows the common policy.
> Counts and examples are historical observations. For the current PC, check the source listing and prescan.

---

## 1. FTP paths and meeting folder prefixes

`axis.WG_REGISTRY` is the source of truth for FTP paths and prefixes. It declares each WG's `ftp_dir` and `meeting_folder_prefixes`. `axis.ftp_url()` assembles the URL. The registry also defines WG-specific variants. For example, RAN5 uses `("TSGR5_", "TSGR5__")`. `axis.strip_meeting_prefix()` matches the longest prefix first and removes it from the folder name.

### Observed naming patterns

- **The suffix case varies by WG.** RAN2 uses `93bis` and RAN4 uses `78Bis`.
- **Electronic meeting suffixes vary.** RAN1 uses `-e` and RAN4 uses `_e` or `-e`.
- **Folder names can include extra labels.** A stored RAN5 folder includes the city in `TSGR5__110_Gothenburg`.
- **One number can refer to several folders.** RAN4 meeting 94 has `TSGR4_94`, `TSGR4_94_e`, and `TSGR4_94_eBis`, so the number alone does not identify the meeting.

> `scripts/common/validation/prescan_corpus_shape.py` writes the distribution of electronic and other naming variants to `logs/tsg/{TSG}/{track}/{WG}/phase-0/prescan_corpus_shape.json`.

---

## 2. TDoc numbering

Use `axis.tdoc_prefix()` for prefixes and `axis.tdoc_pattern()` for the number format.

### Observed naming patterns

- RAN1 stored files included 7,525 six-digit IDs and 118,568 seven-digit IDs. The `\d+` in `tdoc_pattern` supports both widths.
- To remeasure the distribution, count the digits following the prefix in meeting `Docs/` filenames. See `meeting_layout.tdoc_number_digit_widths` in the prescan.
- Confirm TDoc identity by checking the source in `Docs/` against the TDoc column of the meeting workbook.

---

## 3. Meeting reports — Version labels and verification

### Shared principle

Use these patterns to find report candidates and connect them with earlier records. Names vary by WG and period. To judge final status, compare the source version with the meeting's decision record. Check filename markers such as `Final` and `Draft` alongside ZIP counts and whether the report was resubmitted at the next meeting.

### RAN1 — Explicit `Final` keyword

| Item | Details |
|---|---|
| **Candidate pattern** | Filename contains `Final_Minutes_report`. |
| **Draft or absence marker** | `Draft_Minutes_report` or an empty Report directory. |
| **Example** | `Final_Minutes_report_RAN1#123_v100.zip` |
| **Notes** | COVID-era electronic meetings use `-e`. Some meetings have only an `Archive` directory. |

### RAN2 — Submitted as a TDoc at the next meeting

| Item | Details |
|---|---|
| **Candidate pattern** | The Report directory contains an `R2-NNNNNNN.zip` TDoc archive, rather than only a `Skeleton` file. |
| **Draft or absence marker** | Only `Skeleton_v*.docx` is present. |
| **Procedure** | Submit the previous report as a TDoc at the next meeting. The ZIP contains `Report.docx`, `PartList`, and `TDocList`. |
| **Example** | `R2-2506702.zip` (#131) contains `R2-2506702.docx`, identified by its heading as the report of RAN2 meeting #131. |
| **Source check** | Compare the DOCX title and version inside the ZIP with the meeting decision record. |

### RAN3 — Patterns change over time

| Item | Details |
|---|---|
| **Candidate pattern (#91–#99)** | `R3-NNNNNN.zip` TDoc archives, as in RAN2. |
| **Candidate pattern (#127 onward)** | Meeting Report ZIPs without the `draft_` prefix. |
| **Draft or absence marker** | `draft_MeetingReport_*` or `draft_RAN3*Meeting_Report*`. |
| **Notes** | Most files include `draft_`. Use it as evidence when checking the source version. |

### RAN4 — Several patterns across periods

| Item | Details |
|---|---|
| **Candidate pattern (#78–#96)** | `R4-NNNNNNN.zip` TDoc archives, as in RAN2. |
| **Candidate pattern (COVID-era #97–#99)** | `MeetingReport__날짜.zip/.docx` without `Draft` (`날짜` stands for the date). |
| **Draft or absence marker** | `DraftMeetingReport__*`, `Draft_RAN4*`, or `Skeleton*`. |
| **Notes** | Other reports may be present in `Reports/`, and `Archive/` may also exist. |

### RAN5 — `draft_` followed by TDoc resubmission

| Item | Details |
|---|---|
| **Candidate pattern** | A `draft_R5-NNNNNN_*meeting_report*.docx/.zip` file is present. |
| **Draft or absence marker** | The Report directory has no `meeting_report` file. |
| **Observation** | All 36 meetings in the recorded measurement have a `meeting_report` file, and 34 start with `draft_`. |
| **How to count again** | Lowercase filenames under `Report/**`, select meetings with `meeting_report`, and calculate the proportion of reports starting with `draft_`. The earlier result of 33 of 34 and the result of 34 of 36 represent different collection times. |
| **Document linkage** | Submit the `draft_` report as a TDoc at the next meeting, as in RAN2. The `exR5-{원본번호}` prefix links to the original TDoc. |
| **Resubmission example** | `draft_R5-255106` at #108 appears as `R5-255505_exR5-255106_meeting_report` in #109 `Docs/`. |
| **Supporting record** | The TDoc list in `TdocList_master_local_R5#{N}_*.xlsx`. |
| **Example** | `draft_R5-255106_RAN5#108_meeting_report_3009.docx` |

---

## 4. Meeting scope and collection policy

Count meetings and determine their range by comparing source directories with the official listing. Enumerate candidate meeting directories under `data/corpus/tsg/{TSG}/{track}/meetings/{WG}/source` and match them to that listing. `axis.strip_meeting_prefix()` can leave electronic meeting markers and city names as well as the meeting number. Follow the [meeting ID normalization guide](../standards/meeting_id_normalization.md). The prescan at `logs/tsg/{TSG}/{track}/{WG}/phase-0/prescan_corpus_shape.json` also records folder naming variants.

> Earlier comparisons found that table and source endpoints differed, from #123 to #127 in RAN1 and from #109 to #111 in RAN5. Check the current paths and prescan for the current range.

**The collection policy is defined in `docs/tsg/build/standards/data_collection_scope.md`.** Use it to collect and retain WG meeting outputs.

### Starting point for NR work-item analysis

- **Rel-15 NR work started at different meetings by WG.** Start the analysis at RAN1 `#84`, RAN2 `#97b`, RAN3 `#95b`, RAN4 `#83`, and RAN5 `#76`. Collect and retain earlier meetings as well.
