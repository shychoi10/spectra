# Task 1 — Data collection

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-10/step1_data-collection.md)

Run the Phase 0 collection, extraction, and conversion steps for one meeting. Keep downloaded originals in `source/` and extracted or converted artifacts in `derived/`.

## Stages

| Stage | Work | Reference | Output |
|---|---|---|---|
| 1-1 | FTP download (`Docs/` and `Report/` or `Reports/`) | Phase 0, Step 1 | `data/corpus/tsg/RAN/formal/meetings/RAN4/source/TSGR4_{N}/` |
| 1-2 | Extract ZIPs, including nested ZIPs recursively, and clean up | Phase 0, Steps 4 and 5 | `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/TSGR4_{N}/` |
| 1-3 | Convert DOC and PPT to DOCX and PPTX (headless LibreOffice) | Phase 0, Step 6 | `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/TSGR4_{N}/` |

## Download scope

- **Source** — `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/TSGR4_{N}/`.
- **Folders** — `Docs/` and whichever report folder, `Report/` or `Reports/`, appears in the remote listing.
- **Depth** — Download only files directly under `Docs/`. For `Report/` and `Reports/`, include files directly under the folder and one level below. The collector does not go deeper.
- **Method** — Use Python requests to read the listing and aria2c to download files.

## Validation criteria

| Item | Criteria |
|---|---|
| Source | Under `TSGR4_{N}/`, both `Docs/` and `Report/` or `Reports/` exist, with at least one file |
| Derived (extraction) | ZIPs extracted. Each nested ZIP is extracted into a folder of the same name, with the archive kept alongside it |
| Derived (cleanup) | No `__MACOSX/` or `.DS_Store` |
| Derived (conversion) | All DOC and PPT files have a corresponding DOCX or PPTX |

## Scripts

| File | Role |
|---|---|
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py` | Scan FTP and download with aria2c |
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/02_extract_meeting.py` | Extract and clean up ZIP files |
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/03_transform_meeting.py` | Convert DOC to DOCX and PPT to PPTX |

### Rerunning downloads and checking files

`01_download_meeting.py` disables resume (`--continue=false`). A resumed download treats the existing local bytes as the beginning of the remote file. If an upstream file such as a meeting’s TDoc list XLSX was recreated without changing its name, that can concatenate an old prefix with a new suffix while ending at the expected file length.

**When to download again:** Download a missing file, a file whose length differs from its listed size, or a file with a remaining `.aria2` control file. The downloader checks that aria2c exists first. It removes leftover bytes and control files at the destination only before a real download and preserves them in dry-run. It checks CRC for ZIP-format downloads. A fresh, valid copy replaces a corrupt one. If the fresh copy fails CRC with identical bytes, the failure is attributed to the upstream object and it is retained. A corrupt replacement with different bytes is removed and the operation reports failure.

**Validation scope:** This check does not determine the integrity of non-ZIP formats such as PDF, older Word documents, and HTML, which do not have the checksums used here.

**Checks:** Tests live in `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`. To count corrupt ZIP-format files remaining in meeting directories, use `scripts/common/data-integrity/check_meeting_archive_crc.py`.

### Conversion processes and timeouts

`03_transform_meeting.py` gives each DOC or PPT conversion its own temporary LibreOffice profile using `-env:UserInstallation=`. Otherwise concurrent soffice processes share the default profile. In an earlier Phase 0 parallel conversion, some documents failed without writing to stderr under a shared profile.

A timeout terminates the whole process group. soffice launches soffice.bin as a child of oosplash, so terminating only the parent can leave soffice.bin consuming memory. Both conversion paths use `SPECTRA_DOC_CONVERT_TIMEOUT`, which defaults to 600 seconds.

## Input validation and failures

The downloader checks that URLs are under the meeting URL. It refuses decoded paths with parent traversal, absolute paths, newlines, backslashes, or symlinks escaping the destination. The extractor checks the source directory and meeting name and handles both Report and Reports. The converter’s copy fallback uses a temporary file and replacement to preserve other files that share the prior destination’s inode. Successful PPT conversion requires both exit code 0 and a nonempty output. Any conversion failure or timeout returns 1 and stops the next pipeline step.
