# Task 1 — Data collection

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/step1_data-collection.md)

Run Phase 0 processing for a new RAN2 meeting to collect originals under `source` and processed files under `derived`.

## Steps

| Step | Processing | Reference | Output |
|------|------------|-----------|--------|
| 1-1 | Download Docs/ and Report/ from the archive | Phase 0 Step 1 | `data/corpus/tsg/RAN/formal/meetings/RAN2/source/TSGR2_{N}/` |
| 1-2 | Extract ZIPs, including nested ZIPs, and clean the output | Phase 0 Steps 4 and 5 | `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/` |
| 1-3 | Convert DOC to DOCX with headless LibreOffice | Phase 0 Step 6 | `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/` |

## Download scope

- **Source** — `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/TSGR2_{N}/`
- **Folders** — `Docs/` for TDoc ZIPs and `Report/` or `Reports/` recognized by the minutes checker.
- **Depth** — Download files directly under `Docs/`, and files directly under `Report/` or `Reports/` or one level below. Folders deeper than that are outside the search.
- **Clients** — Use requests for listings and aria2c for downloads. The working group registry supplies URLs, and each request function has a timeout.
- **Range** — RAN2#93 through #135 (current `scope.meeting_range`).
- **Canonical IDs** — `TSGR2_131bis` becomes `RAN2#131bis`, and `TSGR2_109_e` becomes `RAN2#109`.

## Validation criteria

| Item | Criterion |
|------|-----------|
| source | `TSGR2_{N}/Docs/` and `Report/` exist and contain files |
| derived (extraction) | ZIP extraction completes, and each nested ZIP is extracted into a folder of the same name with the archive retained alongside it |
| derived (cleanup) | No `__MACOSX/` or `.DS_Store` remains |
| derived (conversion) | Each DOC has a corresponding DOCX |

## Scripts

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py` | Scan the archive and download files |
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/02_extract_meeting.py` | Extract ZIPs and clean the output |
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py` | Convert DOC to DOCX and PPT to PPTX |

### Retries and file validation

`01_download_meeting.py` disables resuming with `--continue=false`. A resumed download treats the local bytes as the start of the same remote file. If the server rewrites a file under its existing name, as with a meeting TDoc list in XLSX, resuming can join bytes from two editions and still produce the expected new file size.

**Files to download again** — A file is eligible when it is missing, has a different length from the listing, or has a remaining `.aria2` control file. The downloader removes residual data and the control file before starting. After download it verifies CRC for ZIP-based formats (xlsx, docx, zip). It downloads damaged files again from the beginning, then replaces them if the new copy passes. If the remote copy is damaged with identical bytes, it keeps the file and warns. If the new copy differs and is still damaged, it removes it and records a failure. `--dry-run` leaves existing downloads and control files alone. A real run verifies that aria2c is installed before deleting anything.

**Validation scope** — Formats other than ZIP (PDF, old Word, and HTML) have no embedded checksum that this step can use.

**Tests and tools** — `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py` tests the behavior. `scripts/common/data-integrity/check_meeting_archive_crc.py` counts damaged ZIP-based files in the meeting directory.

### Conversion processes and time limits

For DOC and PPT alike, `03_transform_meeting.py` gives each conversion a separate temporary LibreOffice user profile with `-env:UserInstallation=`. Without that, concurrent soffice processes share the default profile. A prior multi-worker Phase 0 run failed on some documents without stderr.

On timeout, the converter stops the entire process group. soffice starts soffice.bin under oosplash, so stopping only the parent can leave soffice.bin running and consuming memory. Both conversion branches use `SPECTRA_DOC_CONVERT_TIMEOUT` (600 seconds by default).

## Prepare input files for Tasks 2 and 3

At the end of Task 1, copy the selected list and report from `Report/` or `Reports/` into the Phase 1 and 2 input paths. The examples use `Report/`.

| Source | Destination |
|--------|-------------|
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/TDoc_List_TSGR2_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/Report/*report*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/Final_Report_RAN2-{N}.docx` |

## Earlier run record (RAN2#131bis)

The 1,154-file conversion count below was checked against the Task 1 record in `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`. The review did not rerun the download, copy, or conversion.

Phase 0 had already produced `derived/` outputs for 56 existing meetings completed between #93 and #132. In scenario A, Task 1 collects and converts one meeting instead of the whole group and reuses the existing conversions.

| Step | Result | Status |
|------|--------|--------|
| 1-1 Download | Collected Docs/ and Report/ for RAN2#131bis, skipping files already present | Recorded success |
| 1-2 ZIP extraction | Recursively extracted nested ZIPs and removed OS metadata files | Recorded success |
| 1-3 Conversion | The final `derived/.../` count was 1,154 files (`task_results.task_1.transformed_files`) | Recorded success |
| Copy files | Placed `TDoc_List_TSGR2_131bis.xlsx` at the destination | Recorded success |

The `incremental_state.json` file recorded `meeting_details."RAN2#131bis".task_results.task_1 = {"transformed_files": 1154, "completed_at": "2026-04-10T00:49:19..."}` (Task 1 PASS).

## Differences from RAN1

| Item | RAN1 | RAN2 |
|------|------|------|
| Archive root | `tsg_ran/WG1_RL1/` | `tsg_ran/WG2_RL2/` |
| Folder prefix | `TSGR1_` | `TSGR2_` |
| Canonical prefix | `RAN1#` | `RAN2#` |
| Processing range | #84 through #123 | #93 through #132 |
| Meeting size | About 1,400 files per meeting | Varies by meeting, with 1,154 converted files at RAN2#131bis |
| bis naming | Single letter (`TSGR1_122b`) | Full suffix (`TSGR2_131bis`) |

## Limits of rerunning

The extractor compares existing files to their ZIP entries, reuses identical files, and fills in missing files. It leaves a conflicting existing file untouched and stops with an error. It does not delete files removed from the ZIP or added separately. Conversion records failures and timeouts in its metrics and returns exit code 1 if any occur. Rerunning Task 1 alone does not validate the final state of the knowledge graph.

## Error handling

| Situation | Handling |
|-----------|----------|
| Remote folder returns 404 | `check_final_report()` returns `NOT_READY`. Task 1 stops and records `status=failed` |
| Report directory absent | The check returns `NOT_READY`, which the downloader entry point handles with exit 1. A draft-only `DRAFT` returns exit 3 and waits |
| DOC-to-DOCX conversion fails | Count the file under `transform_fail` and continue converting other files |
| Leftover `__MACOSX/` | Remove during cleanup using the Phase 0 Step 5 rules |

## Handoff to subsequent tasks

Task 1 selects the list and report, creates the destination directories, and copies both files to the next tasks' input paths. V-3 checks for prerequisite task completion in the state file. It does not verify the integrity of all inputs.

## RAN2-specific details

RAN2 scheduled 14 consecutive electronic meetings from #109 through #121bis. Their folders have the `[-_]e` marker. Normalization drops the marker and resolves both `TSGR2_109-e` and `TSGR2_109_e` to `RAN2#109`.

The `processed_meetings[]` list in `incremental_state.json` still contains 16 legacy values with the marker, such as `RAN2#109-e` and `RAN2#109bis-e`. The stored history keeps the original syntax. `StateManager.get_processed_meetings()` normalizes these values as it reads them so the same completed meetings do not reappear as pending.

Task 1 resolves the canonical ID to a remote folder name and must be able to find all `TSGR2_{number}{bis?}{[-_]e?}` variants.

## General fixes

The downloader checks that URLs fall below the meeting URL and that the decoded paths stay within the local meeting folder. The extractor handles both `Report/` and `Reports/` and reports a failure if a ZIP destination is a file rather than a directory. Extraction and conversion accept one folder name as the meeting argument. The copy fallback writes a temporary file and replaces the destination so it preserves the inode linked from other filenames. A successful PPT conversion needs both exit code 0 and a nonempty output. The review validated these cases with temporary inputs rather than converting live material.
