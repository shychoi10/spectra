# Task 1: Data Collection (RAN3)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/step1_data-collection.md)

Apply the Phase-0 process to a new RAN3 meeting. Keep downloaded files under `source/` and extracted or converted files under `derived/`. Use the same three-step pipeline as RAN1, with the RAN3 FTP path (WG3_Iu) and naming rules (TSGR3_*, R3-\d{6}).

## Steps

| Step | Action | Reference | Output |
|------|--------|-----------|--------|
| 1-1 | FTP download (Docs/ and Report/) | Phase-0 Step 1 | `data/corpus/tsg/RAN/formal/meetings/RAN3/source/TSGR3_{N}/` |
| 1-2 | Extract ZIPs, including nested archives, and clean up | Phase-0 Steps 4 and 5 | `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/` |
| 1-3 | Convert DOC to DOCX using headless LibreOffice | Phase-0 Step 6 | `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/` |

## Download scope

- **Source:** `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/TSGR3_{N}/`
- **Folders:** Process `Docs/` and any `Report/` or `Reports/` directory found in the listing. Extraction and TDoc list discovery recognize both report folder names.
- **Depth:** Download only the immediate files under `Docs/`. Under `Report/` or `Reports/`, also download files one directory deeper. Do not descend further.
- **Method:** Use Python requests for listings and aria2c for downloads.
- **Volume:** A typical RAN3 meeting has several hundred to around 1,000 TDoc ZIPs.

## RAN3-specific behavior

| Item | Value |
|------|-------|
| FTP base URL | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| Meeting folder detection | `TSGR3_` prefix plus acceptance by `normalize_meeting_id()`, which supports all three forms `bis`, `Bis`, and `-bis` |
| TDoc ID pattern | `R3-\d{6}` (six digits, versus R1-\d{7} for RAN1) |
| Canonical meetingId | `RAN3#{number}[bis]` (examples: RAN3#99bis and RAN3#127bis) |

### Canonical normalization (extension to spec §2.3 D-3)

The spelling of bis varied among past RAN3 meetings. ChangeDetector maps all three variants to the canonical ID.

| FTP folder | Canonical ID |
|------------|--------------|
| TSGR3_99bis | RAN3#99bis |
| TSGR3_121-bis | RAN3#121bis |
| TSGR3_114bis-e | RAN3#114bis |

## Validation criteria

| Item | Criterion |
|------|-----------|
| Source | `TSGR3_{N}/Docs/` and `Report/` exist and contain files. |
| Derived (extraction) | Archives are extracted. Nested ZIP files are extracted to directories of the same name and retained next to them. |
| Derived (cleanup) | No `__MACOSX/` or `.DS_Store` remains. |
| Derived (conversion) | One DOCX output exists per converted DOC. |

## Scripts

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py` | Scan the FTP listing and download with aria2c. |
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/02_extract_meeting.py` | Extract ZIPs and clean up. |
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/03_transform_meeting.py` | Convert DOC to DOCX and PPT to PPTX. |

### Rerunning downloads and checking files

`01_download_meeting.py` disables byte-range resumption (`--continue=false`). A resumed download would assume the local bytes are the start of the remote file. If a meeting TDoc list XLSX is replaced under the same name, this can join the old edition's prefix to the new edition's remainder even though the result has the new file's expected length.

**What to download again.** For an expected file that is missing, differs in size from the listing, or still has a `.aria2` control file, remove any remaining bytes and control file before retrying. After download, `damaged_archives` reads ZIP-format files (XLSX, DOCX, and ZIP) through CRC verification. A corrupted file is removed and the download run fails.

**Check scope.** This stage cannot make the same checksum assessment for PDF, legacy Word, or HTML. In RAN3, `TSGR3_130/Docs/TDoc_List_Meeting_RAN3#130.xlsx` was damaged. It was 132 bytes shorter than the remote file and failed the CRC for `xl/worksheets/sheet1.xml`. A full fresh download replaced it.

**Check tools.** Run the tests in `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`. `scripts/common/data-integrity/check_meeting_archive_crc.py` counts corrupted ZIP-format files that remain in a meeting directory.

### Conversion processes and timeouts

`03_transform_meeting.py` gives each DOC or PPT conversion a dedicated temporary LibreOffice profile (`-env:UserInstallation=`). Without it, concurrent soffice processes share the default profile. When the Phase-0 converter was run that way with multiple workers, some files failed without stderr.

On timeout, terminate the entire process group. soffice starts soffice.bin as a child below oosplash, so ending only the parent leaves soffice.bin using memory. Both conversion branches read `SPECTRA_DOC_CONVERT_TIMEOUT` (default 600 seconds).

## File placement and normalization

At the end of Task 1, two required files from `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/Report/` are copied to the RAN3 Phase-1 and Phase-2 input directories. The Meeting Pipeline (`meeting_pipeline.py`) copies the files, while Task 1 is responsible for obtaining them.

| Source | Destination | Name |
|--------|-------------|------|
| `Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/` | `TDoc_List_TSGR3_{N}.xlsx` |
| `Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/` | `Final_Report_RAN3-{N}.docx` |

A meeting can have both interim and final TDoc lists. The Meeting Pipeline's `_find_tdoc_list()` prefers the `(final)` suffix. Final report matching uses `suffix.lower()` to accept `.docx` and `.DOCX`.

## Error handling

| Error | Where detected | Recovery |
|-------|----------------|----------|
| FTP 404 or connection failure | 1-1 download | Retry and report the failure to the user. |
| Corrupt ZIP | 1-2 extraction | Record the individual failure and continue processing the rest. |
| LibreOffice conversion failure | 1-3 conversion | Increase `transform_fail` and skip the DOCX copy path. |
| Partial file, including zero-byte files | Before and after 1-1 download | Before download, remove and redownload a file whose length differs from the FTP listing. After download, fail if an expected file still does not match the listed size. |

## Rerun behavior

When rerunning a meeting, reuse a file under `source/` if it has no `.aria2` control file and its size matches the FTP listing. There is no HEAD request. For a file whose listed size cannot be read, the control file is the only check. Remove remaining bytes and download other expected files from the beginning. In `derived/`, skip archives already extracted while checking nested ZIPs again. Reuse existing DOCX files. A directory or artifact existing does not establish that the previous failure was recovered. The review recorded here did not rerun collection, extraction, or conversion.

## Related documentation

- [README](README.md)
- [Design specification](design-spec/new_meeting_update.md)
- [Step 2: Configuration System](step2_config-system.md)

## Verification after changes

Download `--dry-run` leaves partial files and `.aria2` controls untouched. A real download confirms aria2c is available before removing any existing file. It validates URL-decoded relative paths and symlink targets against the meeting directory. Extraction and conversion CLIs accept one meeting folder and check that a file is not traversed as though it were a directory. PPT conversion requires both exit code 0 and a nonempty output file. This verification did not run the main methods that modify production inputs or the corpus.
