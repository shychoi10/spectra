# Task 1 — Data collection

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-10/step1_data-collection.md)

Download originals for a new meeting, extract the archives, and convert DOC and PPT to DOCX and PPTX. As in Phase 0, keep downloaded originals in `source/` and extracted and converted artifacts in `derived/`.

This step describes the RAN5 FTP path and its download, extract, and convert scripts. Check the corresponding run artifacts for collection results for a specific meeting.

## Stages

| Stage | Work | Reference | Output |
|---|---|---|---|
| 1-1 | FTP download (`Docs/` and `Report/`) | Phase 0, Step 1 | `data/corpus/tsg/RAN/formal/meetings/RAN5/source/TSGR5_{N}_{city}/` |
| 1-2 | Extract ZIPs, including nested ZIPs recursively, and clean up | Phase 0, Steps 4 and 5 | `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/TSGR5_{N}_{city}/` |
| 1-3 | Convert DOC to DOCX (headless LibreOffice) | Phase 0, Step 6 | `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/TSGR5_{N}_{city}/` |

## Download scope

- **Source** — `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/TSGR5_{N}_{city}/`. Meetings 100 and later use two underscores, as in `TSGR5__100_Toulouse`.
- **Folders** — Use `Docs/` and the `Report/` or `Reports/` folders from the remote listing.
- **Depth** — Download only files directly under `Docs/`. For `Report/` and `Reports/`, include files directly under the folder and one level below. The collector does not go deeper.
- **Method** — Use aria2c or Python requests.

## Validation criteria

| Item | Criteria |
|---|---|
| Source | Under `TSGR5_{N}_{city}/`, both `Docs/` and `Report/` exist, with at least one file |
| Derived (extraction) | ZIPs extracted. Each nested ZIP is extracted into a folder of the same name, with the archive kept alongside it |
| Derived (cleanup) | No `__MACOSX/` or `.DS_Store` |
| Derived (conversion) | All DOC files have a corresponding DOCX |

## Scripts

| File | Role |
|---|---|
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/01_download_meeting.py` | Scan FTP and download with aria2c |
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/02_extract_meeting.py` | Extract and clean up ZIP files |
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/03_transform_meeting.py` | Convert DOC to DOCX and PPT to PPTX |

> `01_download_meeting.py` disables resume (`--continue=false`). A resumed download treats the existing local bytes as the beginning of the remote file. If an upstream file such as a meeting’s TDoc list XLSX was recreated under the same name, that can join the old prefix to the new suffix while producing the expected length. For a missing file, a different size than listed, or a leftover `.aria2` control file, the script removes leftover bytes and the control file before download. It also checks CRC on ZIP-format files. A valid full redownload replaces a corrupt copy. If the new copy fails with identical bytes, the script attributes the corruption to the upstream object. If the failed replacement differs or the download fails, it deletes that destination file and records failure. This check cannot verify non-ZIP formats such as PDF, older Word documents, and HTML. In the earlier RAN5 run, `TSGR5__109_Dallas/Docs/TDoc_List_Meeting_RAN5#109.xlsx` remained corrupt with the same length as the remote file, but its first 32 KiB differed. A full redownload replaced it. Tests live in `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`. To count corrupt ZIP-format files in a meeting directory, use `scripts/common/data-integrity/check_meeting_archive_crc.py`.

> `03_transform_meeting.py` gives each DOC and PPT conversion its own temporary LibreOffice profile using `-env:UserInstallation=`. Otherwise concurrent soffice processes share the default profile, which caused some documents to fail without writing to stderr in an earlier parallel Phase 0 conversion. A timeout terminates the whole process group because soffice starts soffice.bin under oosplash. Terminating the parent alone can leave soffice.bin consuming memory. Both DOC and PPT conversion use `SPECTRA_DOC_CONVERT_TIMEOUT`, which defaults to 600 seconds.

## Current execution contract

Preview preserves existing files and control files. A real run checks for aria2c first and validates that URLs and decoded relative paths stay inside the selected meeting and destination. The extractor uses paths from the axis registry and handles both Report and Reports. It fails if Docs is a file. The converter’s copy path uses temporary-file replacement rather than overwriting a shared inode. A successful PPT conversion requires exit code 0 and a nonempty result. The extractor returns 1 for a failure in Docs, Report, or nested ZIP extraction. The converter returns 1 for any conversion failure or timeout.
