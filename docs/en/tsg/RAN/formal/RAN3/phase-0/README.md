# RAN3 Phase-0: Data Collection & Preparation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/README.md)

## Goal

Download the original RAN3 documents from 3GPP and prepare them for parsing.

- Download meeting documents, change requests (CRs), technical specifications (TSs), and technical reports (TRs).
- Extract the ZIP archives.
- Before parsing, remove unneeded files and convert legacy DOC files to DOCX.

## Data sources

- **Meeting documents:** 3GPP FTP at `tsg_ran/WG3_Iu/TSGR3_{N}/`.
- **CRs:** CR lists from the 3GPP Portal and TSG meeting ZIP files from FTP (Rel-15 through Rel-19).
- **TSs:** 24 specifications in the 38.4xx series, from 3GPP FTP.
- **TRs:** 12 reports from 3GPP FTP.

---

## Steps and recorded results

These figures are from the initial execution of each step. Phase 10 subsequently added meetings #131, #131bis, and #132, changing the on-disk counts. Step 3 below uses counts for the current method, which downloads the final version for each release. See “On-disk inventory” for the later counts.

| Step | Task | Recorded result |
|------|------|-----------------|
| **[Step-1](step1_meetings-download.md)** | Download meeting documents | 61 meetings (#91 through #130), 56,493 files |
| **[Step-2](step2_change-requests-download.md)** | Collect CR lists and download TSG ZIP files | 2,442 CRs, 475 TSG ZIP files |
| **[Step-3](step3_specifications-download.md)** | Download TSs | 23 TSs, 115 release-specific versions |
| **[Step-4](step4_extraction.md)** | Extract ZIP archives | 58,655 files from meetings and 4,519 CR files |
| **[Step-5](step5_data-cleanup.md)** | Remove unneeded files | Four items |
| **[Step-6](step6_data-transformation.md)** | Convert DOC to DOCX | Meetings: 25,907 converted and 32,188 copied (11 errors, 3 timeouts). CRs: 1,552 converted and 2,967 copied. |
| **[Step-7](step7_tr-download.md)** | Download TRs | 12 TRs |

The 2,442 CRs are the Rel-15 through Rel-19 rows in the downloaded CR-list CSV: 511 for Rel-15, 639 for Rel-16, 585 for Rel-17, 508 for Rel-18, and 199 for Rel-19. The later local CSV contains 93 additional Rel-20 rows, for a total of 2,535. Rel-20 is outside the target scope. The “3,271 CRs” in the initial survey counts `.docx` files under `ontology/input/tsg/RAN/formal/CR/RAN3/`, not distinct CRs.

On the first Step 3 run, only the latest version of each specification was downloaded. Release-specific versions were added later (`TS/RAN3/source/metadata/release_download_metadata.csv`, 115 rows across 23 specifications). The collection skipped 38.475 because it was available only as a draft.

**Initial survey:** [ran3_pre_research.md](ran3_pre_research.md) records the inputs inspected before Phase 0. The Phase 1 design cites the survey as its basis, so keep those figures distinct from later counts.

---

## On-disk inventory

Paths are under `data/corpus/tsg/RAN/formal/`. The `source` directory holds downloaded originals, and `derived` holds extracted or converted files.

| Material | source | derived |
|----------|--------|---------|
| Meeting documents `meetings/RAN3/` | 64 meeting folders (TSGR3_91 through TSGR3_132, including bis and electronic meetings) plus `meeting_list.txt`, 59,348 files, 6.5G | 60 meeting folders, 87,872 files, 15G |
| CRs `change-requests/RAN3/` | Rel-15 through Rel-20, 14,016 files (682 TSG ZIPs, 13,328 meeting-document ZIPs, six list files), 1.6G | Rel-15 through Rel-19, 6,414 files, 785M |
| TSs `TS/RAN3/` | 106 specification folders (24 targets plus references in 25.4xx, 29.108, 29.413, 36.4xx, and 37.4xx) plus `metadata/`, 680 files | 24 targets, 70 files |
| TRs `TR/RAN3/` | 19 report folders (12 targets plus references 25.931, 36.742, 36.927, 36.933, 37.816, 37.817, and 37.876), 55 files | 12 targets, 19 files |

Four meeting folders in `source` have no corresponding `derived` folder. `TSGR3_107-cancelled` was a cancelled meeting. `TSGR3_107bis`, `TSGR3_108`, and `TSGR3_109` are empty because the documents for those meetings are in `TSGR3_107bis_e`, `TSGR3_108-e`, and `TSGR3_109-e`.

The recorded formats for the derived meeting documents are 61,051 DOCX (69.5%), 26,110 DOC (29.7%), 329 XLSX, 108 PPTX, 73 XLS, 69 ZIP, 57 PDF, and 27 PPT files.

Parsing inputs are collected separately under `ontology/input/tsg/RAN/formal/`.

| Input | Location | Recorded count |
|-------|----------|----------------|
| Meeting reports | `meetings/RAN3/Final_Report/` | 60 DOCX files (#91 through #132) |
| TDoc lists | `meetings/RAN3/TDoc_List/` | 63 files (56 .xlsx and 7 .xlsm) |
| CR documents | `CR/RAN3/Rel-{15~19}/` | 4,848 files (3,271 .docx, 1,559 .doc, and 18 with uppercase extensions) |
| TSs | `TS/RAN3/` | 24 specification folders, 27 files |
| TRs | `TR/RAN3/` | 12 report folders plus `tr_impact_mapping.csv` |

---

## RAN3 overview

| Item | Description |
|------|-------------|
| **Scope** | Radio access network architecture and network interfaces (F1, Xn, E1, NG, and others) |
| **TS series** | 38.4xx |
| **TDoc numbering** | `R3-` followed by six digits (`R3-NNNNNN`) |
| **FTP path** | `tsg_ran/WG3_Iu/TSGR3_{N}/` |

## RAN3 input conventions

1. **Meeting report filenames.** Early meetings (#91 through #99) use the TDoc number alone (`R3-NNNNNN.zip`). From #127 onward, the meeting report ZIP without a `draft_` prefix is the final version.
2. **Bis meetings.** Directory names use lowercase, as in `TSGR3_91bis`. Meeting report filenames include variants such as `101Bis`, `121-bis`, `131bis`, and `119bis-e`.
3. **Electronic meetings.** Both `-e` and `_e` occur, as in `TSGR3_107_e`, `TSGR3_107bis_e`, and `TSGR3_108-e`.
4. **TDoc numbering.** The `R3-` prefix is followed by six digits (`R3-NNNNNN`).
5. **Cancelled meetings.** The folder `TSGR3_107-cancelled` exists but contains no documents.

## What to check in downstream phases

The observations below come from the initial survey. Where the later inventory differs, the difference is noted.

### TDoc lists (Phase 1)

- **Column counts vary.** The survey found 33 files with 31 columns, 22 with 36 columns (including UICC, ME, RAN, CN, and Clauses Affected), one with 32, one nonstandard file with eight (#107bis-e), and one with 12. The parser should skip files with fewer than 10 columns. Of the later 63 files, 36 have 31 columns, 26 have 36, and one has 32. The eight- and 12-column files are no longer present.
- **Column labels vary.** The 32-column file (#94) uses nonstandard names such as `TDoc #`, `Spec #`, and `CR #`.
- **Filenames vary.** Alongside 50 files named `TDoc_List_Meeting_RAN3#N.xlsx`, there are `RAN3#N_TDoc_List_...xlsx`, `R3-NNNNNN_attachment_...xlsx`, and `3GPPRAN3#N_...xlsx` variants. The regular expression that extracts meeting numbers must support all four patterns.
- **Values in the For column.** `Endorsement` (7.3%) and `Decision` (4.9%) occur regularly in RAN3.

### Meeting reports (Phase 2)

- **Decision types.** The survey found 17,555 Agreements (94.1%), 874 Conclusions, and 234 Working Assumptions.
- **Roles.** The reports recorded 1,703 Moderator occurrences, 810 Rapporteur, and no FL Summary occurrences. The early reports (#98 through #101) have no Moderator listings either.
- **Styles.** In addition to the standard `Heading 2` through `Heading 5` and table-of-contents styles, reports use `Proposal`, `Normal5`, `FP`, `TH`, and `TT`. The Phase 2 parser treats these as body text rather than agenda headings. A later count of 60 reports also found `FP` in 49 reports, `B1` in 24, `ZU` in 21, and `Proposal` in 11.
- **Report initially recorded as having no heading styles.** The survey reported none in #121-bis, but the later on-disk version contained 103 paragraphs with heading styles.
- **Equations.** The survey did not expect equations.
- **Cancelled meeting.** Skip `TSGR3_107-cancelled`.

### Meeting report cleanup

The survey began with 59 meeting reports and recorded 51 after cleanup:

- Removed eight duplicates. Recorded mappings include 107 to 107bis, 112 to 112-e, 119bis to 119, 123-b to 123-bis, 125-b to 125-bis, and 127-b to 127-bis.
- Renamed one report from 125 to 124 based on the title in its body.

The later `Final_Report/` inventory contains 60 documents (#91 through #132). The count of 51 is from the cleanup run.

### TS, TR, and CR

- **24 TSs.** Interfaces have separate specification ranges: 38.41x for NG, 38.42x for Xn, 38.46x for E1, and 38.47x for F1.
- **TR 38.760-3.** The report number includes a part suffix (`-3`), which matters when parsing filenames.
- **CRs account for 28.5% of the TDoc list entries.** Discussion is the largest category at 30.4%.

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
