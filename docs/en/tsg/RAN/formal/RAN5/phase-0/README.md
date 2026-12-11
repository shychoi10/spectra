# RAN5 Phase-0: Data Collection & Preparation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/README.md)

## Goal

Download the original RAN5 documents from 3GPP and prepare them for parsing.

- Download meeting documents, change requests (CRs), technical specifications (TSs), and technical reports (TRs).
- Extract the ZIP archives.
- Remove system metadata from the extracted files and convert legacy DOC files to DOCX.

## Data sources

- **Meeting documents:** Meeting folders under `tsg_ran/WG5_Test_ex-T1/` on 3GPP FTP. Through #99 the folder pattern is `TSGR5_{N}_{city}/`. Starting at #100 it is `TSGR5__{N}_{city}/`, with two underscores before the number. The final field is the city.
- **CRs:** CR lists from the 3GPP Portal and TSG meeting ZIP files from FTP (Rel-15 through Rel-19).
- **TSs:** 15 specifications in the 38.5xx series, including multipart specifications, from 3GPP FTP.
- **TRs:** Three reports (38.903, 38.905, and 38.918) from 3GPP FTP.

---

## Steps and recorded results

The results below were recorded for each step. The later disk survey is separate. It reflects the two new meetings (#111 and #112) collected by Phase 10 and a separate download of release-specific TR versions. Step 3 reports the collection of release-specific TS versions. The counts and graph figures describe their respective snapshots. Use the linked step guides for commands.

| Step | Task | Recorded result |
|------|------|-----------------|
| **[Step-1](step1_meetings-download.md)** | Download meeting documents | 35 meetings (#76 through #110), 59,009 files |
| **[Step-2](step2_change-requests-download.md)** | Collect CR lists and download TSG ZIP files | 22,469 CRs, 1,243 TSG ZIP files |
| **[Step-3](step3_specifications-download.md)** | Download TSs | 15 TSs, 66 release-specific versions |
| **[Step-4](step4_extraction.md)** | Extract ZIP archives | 74,027 files from meetings and 35,520 CR files |
| **[Step-5](step5_data-cleanup.md)** | Remove unneeded files | 80 items: 59 `__MACOSX/` folders and 21 `.DS_Store` files added to ZIPs by macOS |
| **[Step-6](step6_data-transformation.md)** | Convert DOC to DOCX | Meetings: 22,841 converted and 37,579 copied. CRs: 9,802 converted and 24,303 copied. |
| **[Step-7](step7_tr-download.md)** | Download TRs | Three TRs |

The 22,469 CRs are the Rel-15 through Rel-19 rows in the downloaded CR-list CSV: 2,666 for Rel-15, 6,303 for Rel-16, 7,240 for Rel-17, 4,737 for Rel-18, and 1,523 for Rel-19. The later survey also records CSV rows outside the target scope, nine for Rel-20 and one for Rel-21. See [Step-2](step2_change-requests-download.md) for release selection and Portal code checks in the collection script (`scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN5`).

The Step 6 table records 273 unprocessed files: 237 meeting documents (2 errors and 235 timeouts) and 36 CR files (timeouts). [Step-6](step6_data-transformation.md) distinguishes the table's totals of 94,525 out of 94,798 (99.71%) from a separate summary of 94,510 out of 94,798 and 288 unconverted files. The later survey of derived files found DOC files without a DOCX counterpart for 29 meeting documents (#79 through #89) and 17 CR documents (3 for Rel-15 and 14 for Rel-16).

Three ZIP files were zero bytes in Step 4: `R5-205114.zip`, `R5-205116.zip`, and `R5-205121.zip`. The repeat download from FTP returned empty files as well. The survey checked `TSGR5_89_Electronic/Docs/` for meeting documents and `source/Rel-16/wg_docs/` for CRs.

The initial Step 4 run did not extract 142 ZIP files stored separately under `ontology/input/tsg/RAN/formal/CR/RAN5/`. The script only read `data/corpus/tsg/RAN/formal/change-requests/RAN5/source`, so 107 CRs lacked body text. The ZIP files were later extracted in place and their contents added to `derived`. Rerunning the Phase 4 CR parser brought the count of CRs without body text to zero. See [Step-4](step4_extraction.md) for the current extraction procedure.

On the first Step 3 run, only the latest version of each specification was downloaded. Release-specific versions were added later (`TS/RAN5/source/metadata/release_download_metadata.csv`, 66 rows covering all 15 specifications). The Phase 3 TS parser uses `source/{spec_number}/{Release}/`, where the first field is the specification number, to select processing scope. It selects the body DOCX from the corresponding `source` and `derived` folders and prefers `source` when both contain a DOCX with the same name. The TR release metadata (`TR/RAN5/source/metadata/release_download_metadata.csv`, 10 rows) covers only 38.903 and 38.905. For 38.918, only version i40 is present in the source `Rel-18/` folder.

---

## Later disk survey

Paths are under `data/corpus/tsg/RAN/formal/`. The `source` directory holds the downloaded originals, and `derived` holds extracted or converted files.

| Material | source | derived |
|----------|--------|---------|
| Meeting documents `meetings/RAN5/` | 37 meeting folders (#76 through #112) plus `meeting_list.txt`, 63,625 files, 8.2G | 37 meeting folders, 103,286 files, 20G |
| CRs `change-requests/RAN5/` | Rel-15 through Rel-21, 47,215 files, 8.0G | Rel-15 through Rel-19, 47,544 files, 6.5G |
| TSs `TS/RAN5/` | 53 specification folders (15 targets and 38 references in 34.xxx, 36.xxx, and 37.xxx) plus `metadata/`, 416 files, 1.3G | 15 targets, 67 files, 156M |
| TRs `TR/RAN5/` | Eight report folders (three targets and references 36.903, 36.904, 36.905, 37.901, and 37.901-5) plus `metadata/`, 51 files, 569M | Three targets, 521 files, 120M |

`meeting_list.txt` contains only the 35 meeting names from Step 1 (#76 through #110). It does not list `TSGR5__111_Dalian` or `TSGR5__112_Maastricht`, which were added by Phase 10.

The 1,802 TSG ZIP entries in the CR source represent 1,442 distinct files. When one TSG meeting ZIP contains CRs from more than one release, the file is hard-linked into each applicable release folder. All 1,243 TSG ZIPs referenced in the CR-list CSV were extracted to `derived`. The 199 unreferenced TSG ZIPs were not extracted. The same source directory has 45,406 meeting-document ZIPs under `wg_docs/` as specified in the shared collection rules (`scripts/common/corpus-collection/COLLECTION_RULES.md`). The RAN5 extraction script (`scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_crs.py`) only reads `Rel-*/TSG/`.

The recorded formats for the derived meeting documents are 65,310 DOCX (63.2%), 23,191 DOC (22.5%), 8,206 XLS, 3,866 XLSX, 828 PPTX, 420 ZIP, 268 VSD, 257 JSON, 254 PPT, and 247 XLSM files. DOC files were retained alongside their DOCX conversions. The derived CRs include 36,190 DOCX and 9,838 DOC files.

The latest versions of six of the 15 derived specifications are split across multiple files: 38.508-1, 38.521-1, 38.521-2, 38.521-4, 38.523-1, and 38.533. For example, 38.523-1 has 12 DOCX files. Some specifications also have a `Rel-15/` version. TR 38.903 derives test tolerances and measurement uncertainty for device conformance tests. In addition to the body documents (`38903-j20.docx` and `Rel-15/38903-f40.docx`), its derived directory contains 514 ZIPs, 506 of which include `TT` in the name, as in `37.571-1 14.2.1 TT v3.zip`, and one XLSX file.

Parsing inputs are collected separately under `ontology/input/tsg/RAN/formal/`.

| Input | Location | Recorded count |
|-------|----------|----------------|
| Meeting reports | `meetings/RAN5/Final_Report/` | 37 DOCX files (#76 through #112, one per meeting) |
| TDoc lists | `meetings/RAN5/TDoc_List/` | 38 XLSX files for 37 meetings |
| CR documents | `CR/RAN5/Rel-{15~19}/TSG/` | 37,724 files (26,361 .docx, 9,837 .doc, 779 .xlsx, 335 .xls, 142 ZIP, 141 .vsd, and 129 in other formats) |
| TSs | `TS/RAN5/` | 15 specification folders, 56 files |
| TRs | `TR/RAN5/` | 38.903 (j20), 38.905 (j30), and 38.918 (i40) plus `tr_impact_mapping.csv` |

- **CR documents.** This directory contains an earlier copy of the derived CRs. The current Phase 4 and Phase 8 CR parsers and the Phase 11 CR pipeline read the derived files directly rather than this copy (`scripts/tsg/RAN/formal/common/cr_inputs.py`).
- **TSs.** This is the input directory for the Phase 11 TS pipeline, set by `phase11.ts.docx_input_dir` in `scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json`. Four of the 15 specifications are older than the versions in `derived`: 38.509 i00 versus i10, 38.522 j11 versus j20, 38.533 j00 versus j10, and 38.561 i30 versus j00.

---

## RAN5 overview

| Item | Description |
|------|-------------|
| **Scope** | Device conformance testing: common test environment (38.508), radio transmission and reception (38.521), protocol testing (38.523), and RRM testing (38.533) |
| **TS series** | 15 specifications in 38.5xx. Several have numbered parts (38.508-1/2, 38.521-1 through -5, and 38.523-1 through -3). |
| **TDoc numbering** | The recorded documents use `R5-` followed by six digits (`R5-NNNNNN`). Use the shared axis registry's TDoc pattern for identification. |
| **FTP path** | `tsg_ran/WG5_Test_ex-T1/TSGR5_{N}_{city}/` through #99, and `TSGR5__{N}_{city}/` starting at #100 |

The 15 target specifications are 38.508-1, 38.508-2, 38.509, 38.521-1 through -5, 38.522, 38.523-1 through -3, 38.533, 38.551, and 38.561.

## RAN5 input conventions

1. **Meeting folder names.** The folder includes the city, as in `TSGR5_76_Berlin`. Starting at #100, two underscores precede the number, as in `TSGR5__100_Toulouse`. Electronic meeting folders use `_Electronic` in place of a city (#86 through #96, 11 meetings).
2. **Meeting structure.** No bis meetings were observed in the 37 folders surveyed.
3. **Meeting report filenames.** Most reports are drafts named in the form `draft_R5-NNNNNN_..._meeting_report_{DDMM}`, where the date is day then month. Reports from #76 through #88 use `meeting_report_RAN5#N`, while those from #89 onward use `RAN5#N_meeting_report`. The #97 filename has no TDoc number (`draft_RAN5#97_meeting_report_1212.docx`) and the #106 filename has no meeting number (`draft_R5-250024_meeting_report_1403.docx`). The form `R5-NNNNNN_exR5-NNNNNN_...` is a resubmission that references the previous document number, observed for #88, #108, #110, and #111. Check approval status against the meeting decision and report version.
4. **Recorded TDoc type distribution.** Of 65,375 Tdoc nodes in the RAN5 graph, 54,094 (82.7%) were of type CR, followed by 2,843 discussion and 1,959 pCR.
5. **Multipart specifications.** Ten of the 15 target TSs are parts of 38.508, 38.521, or 38.523.

## What to check in downstream phases

This section records the initial survey and later recovery. Each item distinguishes the two where applicable.

### TDoc lists (Phase 1)

- **Missing TDoc lists.** The survey found no lists for #108 and #110. Later, two files named `tdocList_3GU_format_MMexport_{date}.xlsx` were found to cover both meetings. Since names contain the export date instead of the meeting number, Phase 1 resolves the meeting using the date. `_3GU_DATE_TO_MEETING` in `scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/meeting_id.py` records the mapping. The files contain 1,642 rows (R5-253700 through R5-255421) and 1,540 rows (R5-260001 through R5-261681), respectively.
- **Meetings with two lists.** #98 has both `TDoc_List_TSGR5_98_Athens.xlsx` and `TdocList_master_local_R5#98_1003.xlsx`. The 38 files therefore cover 37 meetings.
- **Column counts vary.** Twenty files have 31 columns (18 `TDoc_List_Meeting_RAN5#N` files from #76 through #96 and two 3GU files), 10 have 36, and eight have 41 (`TdocList_master_local_R5#N_{DDMM}` files). The 36-column format adds `CN`, `Clauses Affected`, `ME`, `RAN`, and `UICC` to the 31-column format.
- **Column labels vary.** The 41-column files use compact labels such as `ReplyTo`, `ContactID`, `originalLS`, and `ReservationDate`. The other 30 files use `Reply to`, `Contact ID`, `Original LS`, and `Reservation date`.
- **Corrupt file.** During the survey, the #109 file produced a CRC error and was downloaded again from FTP. After the recovery, all 38 files were recorded as readable without errors.

### Meeting reports (Phase 2)

- **Agreements and Conclusions.** The survey found five Conclusions and no Agreement markers in the sample reports. Phase 2 was designed to extract Conclusions only and recorded 91 Conclusion instances, with zero Agreement and WorkingAssumption. See “Key design decisions” in the [Phase-2 README](../phase-2/README.md).
- **Styles.** Reports use three custom styles in addition to standard heading styles: `EX`, `TAL`, and `TH`.

### Meeting report cleanup

The later `Final_Report/` inventory contained one file for each of 37 meetings (#76 through #112).

- The reports for #108, #110, and #111 are resubmissions (`R5-…_exR5-…`). Their sizes matched the respective originals at the time (825,319, 802,989, and 774,164 bytes). Check hashes and document body to establish byte identity and check the meeting decision and version to establish approval.
- The #112 file is a draft (829,008 bytes).
- The #109 file (706,981 bytes) differs in size from the draft in the source inventory at the time (`draft_R5-256733_RAN5#109_meeting_report_0112.docx`, 693,189 bytes). The record does not identify its origin.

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
