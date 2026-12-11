# Task 1 — Data collection

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/step1_data-collection.md)

Apply Phase 0 processing to a new meeting. Downloaded originals stay under `source/`. Extracted and converted files go under `derived/`.

## Steps

| Step | Processing | Reference | Output |
|------|------------|-----------|--------|
| 1-1 | Download Docs/ and Report/ from the archive | Phase 0 Step 1 | `data/corpus/tsg/RAN/formal/meetings/RAN1/source/TSGR1_{N}/` |
| 1-2 | Extract ZIPs, including nested ZIPs, and clean the output | Phase 0 Steps 4 and 5 | `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{N}/` |
| 1-3 | Convert DOC to DOCX with headless LibreOffice | Phase 0 Step 6 | `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{N}/` |

## Download scope

- **Source** — `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/TSGR1_{N}/`
- **Folders** — `Docs/` for TDoc ZIPs and `Report/` or `Reports/` recognized by the minutes checker for the final report.
- **Depth** — Download files directly under `Docs/`, and files directly under `Report/` or `Reports/` or one level below. Folders deeper than that are outside the search.
- **Clients** — Use requests for HTTP listings and aria2c for downloads.

## Validation criteria

| Item | Criterion |
|------|-----------|
| source | `TSGR1_{N}/Docs/` and `Report/` exist and contain files |
| derived (extraction) | ZIP extraction completes, and each nested ZIP is extracted into a folder of the same name with the archive retained alongside it |
| derived (cleanup) | No `__MACOSX/` or `.DS_Store` remains |
| derived (conversion) | Each DOC has a corresponding DOCX |

## Scripts

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/01_download_meeting.py` | Scan the archive and download with aria2c |
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/02_extract_meeting.py` | Extract ZIPs and clean the output |
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/03_transform_meeting.py` | Convert DOC to DOCX and PPT to PPTX |

### Retries and file validation

`01_download_meeting.py` disables resuming with `--continue=false`. A resumed download treats the local bytes as the start of the same remote file. If the server rewrites a file under its existing name, as with a meeting TDoc list in XLSX, resuming can join bytes from two editions and still produce the expected new file size.

**Files to download again** — A file is eligible when it is missing, has a different length from the listing, or has a remaining `.aria2` control file. The downloader removes residual data and the control file before starting. After download, `damaged_archives` verifies CRC for ZIP-based formats (xlsx, docx, zip). The downloader fetches a damaged file once more from the beginning and replaces it if the new copy passes. If the copy is damaged with identical bytes, it keeps the file and warns. If the replacement differs and is still damaged, the downloader removes it and reports a failure.

**Validation scope** — Formats other than ZIP (PDF, old Word, and HTML) have no embedded checksum that this step can use.

**Tests and tools** — `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py` tests the behavior. `scripts/common/data-integrity/check_meeting_archive_crc.py` counts damaged ZIP-based files in the meeting directory.

### Conversion processes and time limits

For DOC and PPT alike, `03_transform_meeting.py` gives each conversion a separate temporary LibreOffice user profile with `-env:UserInstallation=`. Without that, concurrent soffice processes share the default profile. A prior multi-worker Phase 0 run failed on some documents without stderr.

On timeout, the converter stops the entire process group. soffice starts soffice.bin under oosplash, so stopping only the parent can leave soffice.bin running and consuming memory. Both conversion branches use `SPECTRA_DOC_CONVERT_TIMEOUT` (600 seconds by default).

## Earlier run record (RAN1#123)

The earlier documentation recorded the following numbers. The review did not rerun download, extraction, or conversion, or check the individual figures against the original run logs.

| Step | Result | Status |
|------|--------|--------|
| 1-1 Download | 1,377/1,377 files (1,376 Docs and 1 Report), 648 MB, no zero-byte files | Recorded success |
| 1-2 ZIP extraction | 1,375/1,375 succeeded, zero failures, producing 1,471 files | Recorded success |
| 1-2 Cleanup | Removed 102 OS metadata files, including __MACOSX | Recorded success |
| 1-3 Conversion | Converted 23/23 DOC files and copied 1,364 DOCX and one PPTX, producing 1,388 files | Recorded success |

## Error handling review

The downloader's `--dry-run` creates an aria2c input file and leaves existing downloads and control files untouched. A real run checks that aria2c exists before clearing files it needs to download again. It verifies that both the remote URL and the decoded output path stay within the selected meeting. The extractor uses the same report directory selection as the downloader. It logs a warning and counts a failure if the destination is a file. PPT conversion succeeds only with exit code 0 and a nonempty PPTX. If a file needs no conversion, the fallback copy replaces the destination with a fresh inode to preserve any other file that shared the old destination's hard link.
