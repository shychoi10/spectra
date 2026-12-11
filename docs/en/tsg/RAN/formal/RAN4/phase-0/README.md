# RAN4 Phase-0: Data Collection & Preparation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/README.md)

## Goal

Download the original RAN4 documents from 3GPP and prepare them for parsing.

- Download meeting documents, change requests (CRs), technical specifications (TSs), and technical reports (TRs).
- Extract the ZIP archives.
- Before parsing, remove unneeded files and convert legacy DOC files to DOCX.

## Data sources

- **Meeting documents:** 3GPP FTP at `tsg_ran/WG4_Radio/TSGR4_{N}/`.
- **CRs:** CR lists from the 3GPP Portal and TSG meeting ZIP files from FTP (Rel-15 through Rel-19).
- **TSs:** 29 specifications from 3GPP FTP, covering 38.1xx and 38.307 and including multipart specifications.
- **TRs:** 100 of the 101 target reports from 3GPP FTP.

---

## Steps and recorded results

These figures come from the initial execution of each step. Phase 10 subsequently added meetings #118, #118bis, and #119, changing the on-disk counts. Step 3 below uses counts for the current method, which downloads the final version for each release. See “On-disk inventory” for the later counts.

| Step | Task | Recorded result |
|------|------|-----------------|
| **[Step-1](step1_meetings-download.md)** | Download meeting documents | 61 folders (#78 through #117), 150,202 files |
| **[Step-2](step2_change-requests-download.md)** | Collect CR lists and download TSG ZIP files | 10,773 CRs, 1,231 TSG ZIP files |
| **[Step-3](step3_specifications-download.md)** | Download TSs | 28 TSs, 106 release-specific versions |
| **[Step-4](step4_extraction.md)** | Extract ZIP archives | 155,638 files from meetings and 29,722 CR files |
| **[Step-5](step5_data-cleanup.md)** | Remove unneeded files | 28 macOS `.DS_Store` files |
| **[Step-6](step6_data-transformation.md)** | Convert DOC to DOCX | Meetings: 37,871 converted and 109,905 copied. CRs: 1,472 converted and 19,142 copied. |
| **[Step-7](step7_tr-download.md)** | Download TRs | 100 of 101 target reports. FTP returned HTTP 403 for 38.818. |

Three of the 61 folders in Step 1 (`TSGR4_94`, `TSGR4_94Bis`, and `TSGR4_95`) are alternate names for the same meetings. The meeting documents are stored in `TSGR4_94_e`, `TSGR4_94_eBis`, and `TSGR4_95_e`. Of the three alternate directories, only `TSGR4_94` contains a file, a TDoc list. There were 58 distinct meetings.

The 10,773 CRs are the Rel-15 through Rel-19 rows in the downloaded CR-list CSV: 1,218 for Rel-15, 2,639 for Rel-16, 3,119 for Rel-17, 2,850 for Rel-18, and 947 for Rel-19. The later local CSV contains an additional 272 Rel-20 rows, for a total of 11,045. Rel-20 is outside the target scope.

The initial Step 4 run did not extract 135 ZIP files stored separately under `ontology/input/tsg/RAN/formal/CR/RAN4/`. The script only read from `data/corpus/tsg/RAN/formal/change-requests/RAN4/source`, so the body text was missing for 43 CRs. The ZIP files were later extracted in place and kept. Rerunning the Phase 4 CR parser and loader and the Phase 8 CR vector database pipeline brought the number of CRs without body text to zero. See [Step-4](step4_extraction.md) for the current extraction procedure.

On the first Step 3 run, only the latest version of each specification was downloaded. Release-specific versions were added later (`TS/RAN4/source/metadata/release_download_metadata.csv`, 106 rows across 28 specifications). There are no release-specific versions for 38.173 because the only available version was draft v0.0.1. Release-specific versions of eight TRs (38.741, 38.761, 38.817-01, 38.849, 38.854, 38.863, 38.870, and 38.921) were also downloaded (`TR/RAN4/source/metadata/release_download_metadata.csv`, 18 rows).

---

## On-disk inventory

Paths are under `data/corpus/tsg/RAN/formal/`. The `source` directory holds downloaded originals, and `derived` holds extracted or converted files.

| Material | source | derived |
|----------|--------|---------|
| Meeting documents `meetings/RAN4/` | 64 meeting folders (TSGR4_78 through TSGR4_119, including bis and electronic meetings) plus `meeting_list.txt`, 156,980 files, 24G | 61 meeting folders, 262,524 files, 40G |
| CRs `change-requests/RAN4/` | Rel-15 through Rel-20, 25,001 files (2,442 TSG ZIPs, 22,553 meeting-document ZIPs, and six list CSV files), 2.2G | Rel-15 through Rel-19, 31,844 files, 4.4G |
| TSs `TS/RAN4/` | 105 specification folders (29 targets and 76 references in 25.1xx through 25.3xx, 34.1xx, 36.1xx, 36.3xx, and 37.1xx) plus `metadata/`, 794 files, 1.3G | 29 targets, 66 files, 105M |
| TRs `TR/RAN4/` | 166 report folders (100 targets and 66 references in 25.7xx, 25.9xx, 34.9xx, 36.7xx, 36.9xx, and 37.7xx through 37.9xx) plus `metadata/`, 482 files, 952M | 100 targets, 110 files, 280M |

`meeting_list.txt` contains only the 61 folder names from Step 1. It does not list `TSGR4_118`, `TSGR4_118bis`, or `TSGR4_119`, which were added by Phase 10. The three alternate-name folders described above are absent from `derived`.

The 2,442 TSG ZIP entries represent 1,531 distinct files. When a TSG meeting ZIP contains CRs for more than one release, the same file is hard-linked into each applicable release folder.

The recorded formats for the derived meeting documents are 154,390 DOCX (58.8%), 61,833 JSON (23.6%), 37,911 DOC (14.4%), 3,643 PPTX, 2,257 XLSX, 932 MAT, and 418 PDF files. The JSON files describe band combinations and are attached to TDocs from meeting #116 onward. Most of them (57,527) belong to #119.

Parsing inputs are collected separately under `ontology/input/tsg/RAN/formal/`.

| Input | Location | Recorded count |
|-------|----------|----------------|
| Meeting reports | `meetings/RAN4/Final_Report/` | 61 DOCX files (#78 through #119, one per meeting) |
| TDoc lists | `meetings/RAN4/TDoc_List/` | 65 files (55 .xlsx and 10 .xlsm) for 61 meetings |
| CR documents | `CR/RAN4/Rel-{15~19}/` | 29,856 files (27,555 .docx, 1,992 .doc, 135 ZIP, 61 with the uppercase .DOCX extension, 53 band combination .json, 53 .json.diff, and 7 .xlsx) |
| TSs | `TS/RAN4/` | 29 specification folders, 65 files |
| TRs | `TR/RAN4/` | 100 report folders plus `tr_impact_mapping.csv` |

---

## RAN4 overview

| Item | Description |
|------|-------------|
| **Scope** | Radio frequency (RF) performance requirements for devices and base stations, radio resource management (RRM) requirements, electromagnetic compatibility (EMC), and conformance testing |
| **TS series** | 38.1xx and 38.307. Many have numbered parts (38.101-1 through -5, 38.115-1/2, 38.141-1/2, and 38.176-1/2). |
| **TDoc numbering** | `R4-` followed by seven digits (`R4-NNNNNNN`). Only #78 through #80Bis use six digits (`R4-16NNNN`). |
| **FTP path** | `tsg_ran/WG4_Radio/TSGR4_{N}/` |

## RAN4 input conventions

1. **Meeting report filenames.** Final reports from #78 through #96 use the TDoc number for the ZIP filename, as in `R4-161502.zip`. Meetings #85 through #88 also have drafts such as `Draft_RAN4#85 meeting report.zip`. Meeting #94-e has only a draft (`DraftReportRAN4#94-e_v000.zip`). Meetings #97 through #99 use date-based names such as `MeetingReport__{date}`, `DraftMeetingReport__{date}`, and `SkeletonReport__{date}`, where the placeholder denotes the date. From #100 onward, report directories contain a mix of drafts and skeletons such as `Draft_MeetingReport__{date}` and `R4-23xxxxx_Skeleton_v4.zip`, and TDoc-number filenames such as `R4-2603201.zip`.
2. **Bis meetings.** Folder names use uppercase `Bis` from #78Bis through #94_eBis, and lowercase `bis` from #98bis_e onward. Some also contain hyphens, as in `TSGR4_101-bis-e`.
3. **Electronic meetings.** Both `-e` and `_e` occur. There are 16 electronic meeting folders (#94_e through #106bis-e).
4. **TDoc number length.** #78 through #80Bis use six digits. Meetings starting at #81 use seven.
5. **Band combination JSON attachments.** Starting at #116, some TDocs and CRs include band combination definitions as multiple JSON files.

## What to check in downstream phases

The observations below come from the initial survey. Where the later inventory differs, the difference is noted.

### TDoc lists (Phase 1)

- **Missing TDoc lists.** The survey lacked lists for 13 meetings. Eleven were found later. The other two (#107 and #117) were present on FTP and had not been downloaded, so they were downloaded separately. The unnumbered `TDoc_List_Meeting.xlsx` is for meeting #94-e, and was copied as `TDoc_List_Meeting_RAN4#94-e.xlsx`. The later 65 files cover all 61 meetings. Meetings #94-e (including the copy), #114bis, #115, and #117 each have two files.
- **Column counts vary.** The survey found 12 column layouts, including four partial lists with three to five columns. The Phase 1 parser skips files with fewer than 10 columns (`scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py`, `03_tdoc_instances.py`). Of the later 65 files, 28 have 31 columns, five have 32, five have 34, and 27 have 36. None have fewer than 10.
- **Column labels vary.** Six files for #78 through #81 use labels containing `#`, such as `TDoc #`, `CR #`, and `Spec #`. The first column in the #82bis file is `Tdoc`.
- **Filenames vary.** Examples include `TDoc_List_Meeting_RAN4#N...`, `TDoc_List_TSGR4_N.xlsx`, and TDoc-number-prefixed names such as `R4-NNNNNNN TDoc_List_...`. The survey found the TDoc-number prefix on 17 files (14 TDoc lists and three CR cover pages). The later `TDoc_List/` directory has nine such files. Five filenames also contain spaces.
- **Normalize meeting names.** Bis meetings use six forms: `Bis`, `bis`, `-bis-e`, `bis-e`, `_eBis`, and `bis_e`. Electronic meetings use both `-e` and `_e`. Normalize these forms when extracting meeting numbers. Later TDoc list filenames also use `-BIS`, `-Bis`, and `-bis`.

### Meeting reports (Phase 2)

- **Moderator references.** A text search for the survey counted 385 Moderator matches, all false positives. The Phase 2 parser found none. Phase 2 therefore omits Summary, SessionNotes, moderatedBy, and CQ4, the role-analysis question. See “Key design decisions” in the [Phase-2 README](../phase-2/README.md).
- **Bis meetings.** Report filenames also use all six forms listed above.
- **Annexes.** None of the three sampled reports had an Annex section.
- **Styles.** Reports use six custom styles in addition to standard heading styles, among them `CR Cover Page`, `WW-Caption`, and `TH`.

### Meeting report cleanup

The initial FTP download included 57 meeting reports. Cleanup left 56:

- Removed one duplicate. `RAN4-94.docx` and `RAN4-93.docx` had the same MD5, and the body was for meeting #93.
- Checked the filename `RAN4-98bis.docx` manually because its body did not state the meeting number.

Phase 2 parsed 55 of those 56, excluding `RAN4-99`, which had no body text. Phase 1 generated its 58 Meeting nodes from TDoc list filenames rather than reports. The counts of 57, 56, 55, and 58 come from different steps.

The later `Final_Report/` inventory contains one file for each of 61 meetings (#78 through #119).

- `Final_Report_RAN4-94-e.docx` is the draft Phase 10 added when reprocessing #94-e. It has the same size (529,538 bytes) as `TSGR4_94_e/Report/DraftReportRAN4#94-e_v000.docx`.
- `Final_Report_RAN4-99-e.docx` was initially treated as a skeleton for #100-e. The correct minutes in the source annex were subsequently promoted to the final report. The current Phase 2 scope is 61 meetings, including #99-e. See the Phase 2 README for the reason for the promotion and the parsing totals.
- The header states the number of the next RAN4 meeting, which approved the report. For example, the first line of the #93 report reads “Meeting #94.” Extracting the meeting number from the header would associate reports with the following meeting.

---

## Other phases

- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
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

See the README for each phase for its status.
