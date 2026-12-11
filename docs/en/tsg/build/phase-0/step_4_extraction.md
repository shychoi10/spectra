# Step 4: Data extraction

**English** · [한국어](../../../../tsg/build/phase-0/step_4_extraction.md)

Unpack downloaded meeting and CR ZIPs into document files. Preserve original bytes in `source` and put extracted files in `derived`.

TS and TR take a separate path. The Step 3 TS downloader (`download_ts_releases.py`) and the TR updater (`update_tr.py`) unpack those archives directly where they are downloaded in `source`.

## Processing order

The order follows `scripts/common/bootstrap/stages.yaml`. `scripts/common/bootstrap/run_bootstrap.py` already selects and runs these stages, so this workflow uses the same runner.

| Stage | Script | WGs |
|---|---|---|
| `p0.extract.meetings` | `scripts/tsg/RAN/formal/RAN{N}/phase-0/extract/extract_meetings.py` | RAN1–RAN5 |
| `p0.extract.crs` | `scripts/tsg/RAN/formal/RAN{N}/phase-0/extract/extract_crs.py` | RAN2–RAN5 |
| `p0.extract.crs_ran1` | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py` | RAN1 |
| `p0.extract.mislabeled` | `scripts/common/data-integrity/recover_mislabeled_archives.py --apply` | Shared |

For a manual run in one WG, use the corresponding entry points.

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py --meeting TSGR2_100   # one meeting only
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_crs.py
```

Both extractors reuse nonempty output directories instead of re-extracting them. They still check nested ZIPs in reused locations.

## Storage layout

```
data/corpus/tsg/RAN/formal/{type}/{WG}/  # slots follow the WG
├── source/                            # original ZIPs
└── derived/                           # extracted files, with nested ZIPs retained after unpacking into named folders

Example (RAN2)
  change-requests/RAN2/source/Rel-15/TSG/RP-*.zip
    → change-requests/RAN2/derived/Rel-15/TSG/RP-180440/*.docx
  meetings/RAN2/source/TSGR2_100/{Docs,Report}/**/*.zip
    → meetings/RAN2/derived/TSGR2_100/Docs/R2-1712100/R2-1712100.docx
```

<a id="archive-extraction-contract"></a>

## Extractor behavior

### Meetings (`extract_meetings.py`)

- Read `Docs/*.zip` and all files under `Report/`, including subdirectories except `Archive/`, which holds earlier versions from the same meeting.
- Copy non-ZIP report files to the same relative location under `derived`.
- Extract an outer ZIP into its own named folder at the corresponding location under `derived`. Continue through up to 10 levels of nested ZIPs.
- Exit 1 if the source folder is missing or the selected meetings contain neither ZIPs nor report files. Report copy failures, web responses received instead of files, and nested extraction failures also cause exit 1. Ordinary `bad_zip` cases go in the failure list. For a top-level `error`, RAN1 exits 1, while RAN2–RAN5 do not raise the exit code on that state alone. Check both the exit code and failure TSV. For inputs that still fail on retry, classify them using the source bytes and actual tool error.

### CRs (`extract_crs.py`)

- Process every ZIP under `source/Rel-*/TSG/`. Do not filter by `metadata/cr_list.csv`, which omits ZIPs from after the collection run and CRs submitted directly at the plenary.
- Extract outer ZIPs to folders such as `Rel-XX/TSG/RP-XXXXXX/` and unpack nested ZIPs as in meeting extraction.
- Exit 1 for any failed outer or inner ZIP. Use `--dest` to build the same layout in an empty directory for comparison.

### Shared rules

- If `zipfile` cannot open an archive, such as Deflate64 or concatenated ZIP versions, retry with `7z`. For RAR files still unreadable, try libarchive through `scripts/common/common/rar_archive.py`. The p7zip build used here lacks the RAR extraction codec.
- Remove partial output for an unreadable ZIP. Leaving it would make the next run treat the path as extracted.
- Remove macOS resource forks (`__MACOSX/` and `._*`) and Word owner files (`~$*`) after extraction. `scripts/common/common/os_residue.py` defines these patterns.
- Parallelism uses `ThreadPoolExecutor` with eight workers by default. Change it with `--workers`.
- Check inner ZIPs even when reusing a nonempty target. Resource forks are skipped regardless of ZIP suffix, and a file where a directory should be counts as a failure. Reuse does not establish that every original ZIP entry has a matching output. Check complete correspondence separately.
- Phase 10 `02_extract_meeting.py` uses the same nested ZIP layout. Regression tests are in `scripts/tsg/RAN/formal/common/phase-0/test_inner_zip_extraction.py`.
- `check_unextracted_inputs.py` reads each entry through its CRC even when the central listing can be opened. It retries with `7z` and classifies ZIPs as broken when both readers fail. RARs are also tried with libarchive.

> Preserve each inner ZIP's own directory. Flattening would allow a converted `.doc` to overwrite an included `.docx` and two nested archives with the same filenames to overwrite each other. The meeting and CR extractors already unpack them at the correct location. A separate pass over all of `derived` could duplicate those outputs.

Nested `.zip` files intentionally remain in `derived`. Their count is not an indicator of missing extraction. Use `scripts/common/data-integrity/check_unextracted_inputs.py` for that check.

For TS and TR, the ordinary path extracts the outer ZIP. Embedded archives such as test tolerance bundles, TTCN-3, or section-specific attachments are separate from default parser inputs. Inspect the original attachment and connect a format-specific extraction or lookup path if your task needs its contents.

## Retry a failed ZIP

The extractor already retries locally. A `Bad ZIP file` log line follows attempts with `zipfile`, `7z`, and libarchive as applicable and removal of partial output. There is no separate stage replaying the same `7z` command from the logs. Since the failed output was removed, rerunning the extractor retries that ZIP.

During the first full extraction, a separate `7z` retry recovered all 17 Deflate64 cases and 14 of 72 encoding cases. The current extractor includes that retry. This step does not re-download archives. An earlier check of official FTP returned empty bodies for all 60 zero-byte ZIPs examined. See [the zero-byte archive investigation](zero_byte_archive_losses.md) for its scope and five Wayback samples.

## Recover archives with misleading extensions

**Finding.** Some files named `.zip` contain RAR or 7z data because the contributor used a different archive format but supplied a ZIP extension.

```bash
file data/corpus/tsg/RAN/formal/meetings/RAN4/source/TSGR4_94_e/Docs/R4-2001461.zip
# Output: RAR archive data, v4, os: Win32
```

**Historical measurement.** This survey classified 1,289,473 `.zip` entries in the source slots with `7z`.

| Classification | Count | Meaning |
|---|---|---|
| Recoverable | 33 | `zipfile` cannot open them but `7z` can extract them. |
| Unsupported codec | 46 | The format can be listed but p7zip cannot decode the compression. |
| `dead` | 180 | 84 empty files and 96 failures to list with the local `7z` installation. |

`dead` is a survey label for empty files or files that the local `7z l` could not list. It does not rule out every recovery tool. The historical investigation recorded truncated ZIPs, DRM wrappers, and web error pages stored with ZIP suffixes.

The unsupported-codec class requires successful listing and a failed p7zip test with `Unsupported Method`. It is separate from `dead` so codec support differences can be tracked. For meeting and CR RARs, the extractors try libarchive after `7z`, as described in the header of `rar_archive.py` for 57 readable RAN meeting and CR inputs. The table above reflects only `7z` results.

**Why the earlier check missed the distinction.** When `zipfile.is_zipfile()` was false, the extractor incremented only `failed += 1`. The log grouped together items recoverable through a different tool and items requiring further investigation. Separate classifications identify what is worth retrying.

**Test extraction, not just listing.** The initial estimate of 79 recoverable files used `7z l`. p7zip can display filenames and sizes from RAR headers while still failing to decode them with `Unsupported Method`. `7z t` actually decodes the content without writing it, splitting those 79 into 33 recoverable and 46 unsupported cases. Magic bytes also identify a format rather than readability, as truncated RARs may retain their signatures. Mark recovery only when extraction succeeds.

**Recovery utility.** Use `7z` in this environment, which lacks `unrar`.

**Recovery script.** `scripts/common/data-integrity/recover_mislabeled_archives.py`

- Scan the corpus and test readability instead of maintaining a manual filename list.
- Check every TSG in the corpus, including both `meetings/` and `change-requests/`.
- Keep `source/` read-only and write recovered files only to `derived/`.
- Omit `--apply` to survey without changes.

**Gate.** `scripts/common/data-integrity/check_archive_format_mismatch.py`

- Invariant 1 requires zero extractable archives missing from `derived/`.
- Invariant 2 ties `dead` and unsupported-codec counts to the baseline. Increases and decreases both cause exit 1.
- The check imports classification logic directly from the recovery script so their decisions agree.

## Logs

```
logs/tsg/RAN/formal/RAN{N}/phase-0/extract/
├── meetings/extraction_YYYYMMDD_HHMMSS.log
└── change-requests/extraction_YYYYMMDD_HHMMSS.log      # RAN2–RAN5
```

RAN1 CR extraction logs are documented in `docs/tsg/RAN/formal/RAN1/phase-0/step4_extraction.md`.

## Known issues

### 1. Deflate64 compression

`zipfile` lacks Deflate64 (compression method 9). The extractor handles these inputs by retrying with `7z`.

### 2. Name encoding mismatch

ZIP header and central-directory names can differ in encoding, such as UTF-8 and Latin-1. `scripts/common/common/zip_names.py` recovers UTF-8 names that lack the flag. The first full extraction recovered 14 of 72 cases through a `7z` retry.

Existing extracted directories are reused, so a changed naming rule does not automatically rename files. When changing a rule, identify entries whose names differ under the two rules in both outer and inner ZIPs. Match existing bytes to the original entries before restoring the names. For names that are neither UTF-8 nor flagged with the UTF-8 bit, `0x7075`, or `0xE57A`, use CP437 instead of guessing a code page.

### 3. Corrupt upstream ZIPs

Record empty or truncated inputs by source condition. An earlier official FTP recheck returned empty bodies for all 60 zero-byte ZIPs in the investigation. See [scope and handling](zero_byte_archive_losses.md).

### 4. `__MACOSX` metadata

macOS includes resource forks that can carry document extensions without being documents. The extractor removes them after unpacking. `scripts/common/validation/prescan_corpus_shape.py` counts them separately from document formats.

## Related documentation

- [Step 1: Meeting downloads](step_1_meetings.md)
- [Step 2: CR downloads](step_2_change_requests.md)
- [Step 3: Specification downloads](step_3_specs_download.md)
- [Zero-byte archive investigation](zero_byte_archive_losses.md)
