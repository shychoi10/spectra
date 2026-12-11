# Phase-0, Step-4: Extract Downloaded ZIP Files

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step4_extraction.md)

## Objective

Unpack downloaded ZIP archives into files that the parsers can read.

## Overview

This step unpacks the meeting archives and change requests downloaded in Phase-0. The Step-3 specification downloader already unpacks TS documents as it downloads them. The completion labels below are from the initial build. Use the commands under each Usage heading for current runs.

```
Phase-0 Step-4 Stages
├── Stage 4-1: Meetings Extraction        [COMPLETE]
├── Stage 4-2: Change Requests Extraction [COMPLETE]
└── Stage 4-3: Specifications            [Unpacked by the Step-3 downloader]
```

## Stages

### Stage 4-1: Meetings Extraction

**Source**: `data/corpus/tsg/RAN/formal/meetings/RAN1/source/TSGR1_*/Docs/*.zip`

The extractor selects ZIP files directly under `Docs/` and ZIP files anywhere under `Report/`, matching extensions case-insensitively. It skips `Archive/` subdirectories and copies non-ZIP meeting report files to the same relative paths.

**Strategy**: Nested extraction
- Meeting TDoc archives may contain other ZIP archives.
- Unpack each top-level ZIP into a directory with the same name and preserve the directory structure.
- Unpack ZIPs attached inside a TDoc ZIP, typically another TDoc or a draft CR, into their own namesake directories. Keep each attached ZIP beside its extracted directory.
  - The TDoc parser selects documents immediately under the main TDoc folder. It looks at subdirectories only if it finds no documents directly under that folder. See Phase-6, Step-1.

**Pattern**:

```
Input:  TSGR1_100_e/Docs/R1-2001479.zip
Output: TSGR1_100_e/Docs/R1-2001479/
        ├── R1-2001479 LS on updated Rel-16 LTE and NR parameter lists.docx   ← Main document (parser input)
        ├── R1-2001477.zip         ← Retained inner ZIP
        ├── R1-2001477/            ← Extracted inner ZIP
        │   └── R1-2001477 Updated consolidated parameter list for Rel-16 LTE.xlsx
        ├── R1-2001478.zip
        └── R1-2001478/
            └── R1-2001478 Updated consolidated parameter list for Rel-16 NR.xlsx
```

**Initial extraction results**. A follow-up inspection counted 126,086 TDoc ZIPs under `source/<meeting>/Docs/*.zip`, including four zero-byte files. It counted 157,007 files in the `derived/` meeting tree.
- **ZIP files processed**: 119,728 / 119,743 (99.9875%).
  - Initial extraction: 119,687 ZIPs (99.953%).
  - First recovery with 7zip: +44 ZIPs (50% recovery).
  - Further recovery: +29 ZIPs (65.9% recovery).
  - Files extracted after unpacking nested archives: 126,028.
- **Unrecoverable failures**: 15 ZIPs (0.0125%), including 11 empty archives and four zero-byte files.
  - Empty archives: 11 ZIPs.
  - Zero-byte files: 4 ZIPs.
- **Nested ZIP files**: The inspection found 724 ZIPs inside TDoc folders, all unpacked to matching folders. The ZIP files remained alongside those folders.
- **Missing destinations**: 32 ZIPs in the original verification report's classification, which included the `Report` root and `Archive` paths.
- **Output size**: 42 GB.
- **Processing time**: 130 seconds for the initial extraction.
- **Parallel workers**: Eight threads.

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py`

**Key features**:
- Uses a `ThreadPoolExecutor` for parallel extraction.
- On reruns, skips already extracted ZIPs and still checks for inner ZIPs.

**Nested ZIPs on reruns.** An existing outer directory is not proof that its inner ZIPs were unpacked. Some TDoc archives contain only an inner ZIP with the same TDoc number. Those TDocs have no extracted documents until the inner ZIP is unpacked. Therefore, `extract_zip_recursive` skips re-extracting an existing directory but still revisits the inner archives it contains. Both extraction scripts have a default recursion limit of 10. They skip extraction residue such as entries under `__MACOSX/` or files matching `._*`, even if the name ends in `.zip`. An existing file at the intended output directory counts as a failure.

**Nested ZIP verification.** A historical rerun unpacked inner archives in 508 RAN1 TDoc directories. It created 765 directories, and six TDocs received extracted documents for the first time. All 724 inner ZIPs recorded in that inspection had corresponding extracted directories. Phase-10's `02_extract_meeting.py` follows the same rule. The regression test is `scripts/tsg/RAN/formal/common/phase-0/test_inner_zip_extraction.py`.
- The extractor records `bad_zip` for an invalid upstream archive, then processes the next file. It returns exit code 1 if any download returns an error response, local extraction fails, an inner ZIP fails to unpack, or a meeting report cannot be copied.
- Reports progress with `tqdm`.

**Usage**:

```bash
cd "$(git rev-parse --show-toplevel)"
# Source and destination are constants SOURCE_DIR and EXTRACT_DIR, set to data/corpus/tsg/RAN/formal/meetings/RAN1/{source,derived}.
# Options: --workers (default 8), --meeting (repeatable, defaults to all meetings).
python3 scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py --workers 8
```

---

### Stage 4-2: Change Requests Extraction

**Source**: `data/corpus/tsg/RAN/formal/change-requests/RAN1/source/Rel-*/TSG/*.zip`

**Strategy**: Unpack outer and inner archives.
- Each TSG package is unpacked into a directory named after the archive at the corresponding location under `derived/`.
- An inner ZIP, such as a WG meeting TDoc included with a CR, is unpacked into a namesake directory beside the retained ZIP.

> The extractor processes all `.zip` files directly under `source/<Release>/TSG/`. It does not use `metadata/cr_list.csv` as a filter. When Python's `zipfile` cannot open an archive, the extractor tries `7z`. When `7z` cannot extract a file with a RAR signature, it also tries `scripts/common/common/rar_archive.py`, which uses libarchive. As explained in the `extract_zip_recursive` docstring, extracting inner ZIP contents into distinct folders prevents two kinds of collision. A supplied `.docx` could otherwise be overwritten by the conversion of a neighboring `.doc`, and two inner ZIPs could contain entries with the same name.

**Pattern**:

```
Input:  Rel-20/TSG/RP-260581.zip
Output: Rel-20/TSG/RP-260581/
        ├── RP-260581_cover.docx
        ├── 38769_CR0001_(Rel-20)_R1-2601732.docx
        ├── 38769_CR0002_(Rel-20)_R1-2601735.docx
        ├── Clause7.3_R1-2601731.zip
        └── Clause7.3_R1-2601731/      ← Extracted inner ZIP
            ├── Clause7.3.xlsx
            └── R1-2601731.docx
```

**Historical results measured in `source` and `derived` after conversion**:
- **TSG ZIPs**: 709, including 57 under Rel-15, 194 under Rel-16, 219 under Rel-17, 157 under Rel-18, 81 under Rel-19, and one under Rel-20.
- **Destination folders**: 709 / 709 at the time of that comparison. Compare the current inputs, outputs, and CRC checks to verify extraction and content preservation.
- **Output files**: 4,069, including 3,433 `.docx`, 619 `.doc`, 14 `.xlsx`, and three `.zip`.
- **Output size**: 370 MB.

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py`

**Key features**:
- Accepts `--workers` for parallel processing, with a default of eight.
- Skips nonempty destination directories without an extra flag while still checking for inner ZIPs.
- Writes a failure list and returns exit code 1 if any outer or inner ZIP cannot be extracted.

**Usage**:

```bash
cd "$(git rev-parse --show-toplevel)"
# Source and destination are script constants (SOURCE_DIR and EXTRACT_DIR). The options are --workers (default 8) and --dest.
# Use --dest only to extract the same layout into a different empty directory for comparison.
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py --workers 8
```

---

### Stage 4-3: Specifications Are Extracted in Step-3

The Step-3 downloader, `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py`, downloads the final ZIP for each release and unpacks it directly into `source/{spec}/Rel-N/`. When a version was distributed only as `.doc`, the Step-6 script `transform_ts_doc_to_docx.py` writes a converted `.docx` under `derived/{spec}/Rel-N/`. The parser reads both locations through `ts_release_slots.py` and checks `source` first.

Nine files directly under `TS/RAN1/derived/{spec}/`, such as `38214-j30.docx`, predate per-release collection. They were produced by extracting one latest copy of each specification. Current scripts do not create them there.

---

## Overall Results

**How the initial summary relates to the original report.** The success rates and recovery counts below describe an early run. Its `extraction_verification.json` classified 119,743 ZIPs into 119,524 extracted folders, 32 missing destinations, 88 empty folders, and 99 intentional removals. Adding 73 recovered archives to 119,687 initially extracted archives does not produce the recorded final value of 119,728. That final value instead represents 119,743 total minus 15 unrecoverable archives. It is not a current count of folders that passed CRC checks. The original report is excluded from the release. For current runs, consult the log and failure list described under Logs and compare the inputs with their outputs.

**Extraction summary**:

| Type | ZIPs | Success Rate | Recovered | Final Rate | Output Size | Time | Strategy |
|------|------|--------------|-----------|------------|-------------|------|----------|
| Meetings | 119,743 | 99.953% | +73 (2 phases) | **99.9875%** | 42 GB | 130s | Nested (8 workers) |
| Change Requests | 709 | 100% | - | 100% | 370 MB | - | Nested (8 workers) |
| **Total** | **120,452** | **99.953%** | **+73** | **99.9875%** | **~42.4 GB** | **~130s** | - |

**Corrupted files**:
- Initial failures: 88 ZIPs with empty output folders.
- First recovery: 44 ZIPs restored with 7zip (50% of those attempted).
- Further recovery: 29 ZIPs restored (65.9% of those attempted).
- **Total recovered**: 73 ZIPs (82.9% of initial failures).
- **Unrecoverable**: 15 ZIPs (0.0125% of the total).
  - Empty archives: 11 ZIPs.
  - Zero-byte files: 4 ZIPs.
- Missing destinations: 32 ZIPs under the original checker's classification, including the `Report` root and `Archive` paths.
- `advanced_recovery_report.json` recorded the failures on the development PC. The release excludes that report. See the historical recovery notes under Stage 2.
- The run recorded no corrupt CR packages.

---

## Output Structure

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN1/derived/
│   ├── TSGR1_84/
│   │   ├── Docs/
│   │   │   ├── R1-xxxx/         (extracted; Original ZIP remains in source/)
│   │   │   │   └── ...
│   │   │   └── ...
│   │   └── Report/
│   │       └── ...
│   └── ...
│
├── change-requests/RAN1/derived/
│   ├── Rel-15/TSG/
│   │   ├── RP-xxxxxx/           (extracted; Original ZIP remains in source/)
│   │   │   ├── *.docx · *.doc
│   │   │   ├── <inner>.zip       (Retained inner ZIP)
│   │   │   └── <inner>/          (Extracted inner ZIP)
│   │   └── ...
│   ├── Rel-16/TSG/...
│   ├── Rel-17/TSG/...
│   ├── Rel-18/TSG/...
│   ├── Rel-19/TSG/...
│   └── Rel-20/TSG/...
│
└── TS/RAN1/                     (Created in Step-3 or Step-6, see Stage 4-3)
    ├── source/38.214/Rel-19/38214-j30.zip · 38214-j30.docx
    └── derived/38.201/Rel-15/38201-f00.docx   (Step-6 conversion of a .doc-only version)
```

**Note**:
- For meetings and CRs, find the original outer ZIPs under `source/` and their extracted directories under `derived/`. Inner ZIPs remain beside their extracted directories.

---

## Logs

**Location**. Each extractor writes a new `extraction_<timestamp>.log` for each run, creating the directory on the first run.
- Meetings: `logs/tsg/RAN/formal/RAN1/phase-0/extract/meetings/`
- CRs: `logs/tsg/RAN/formal/RAN1/phase-0/change-requests/`

Git ignores `logs/`. The initial verification and recovery reports are development records excluded from the release and its Git history. For local results, check `extraction_<timestamp>.log` and `failures_<timestamp>.tsv` from the current run. The extractor creates a failure list only when it records failures.

For an additional check of how input ZIPs map to output paths, run `python3 scripts/common/data-integrity/check_unextracted_inputs.py`. This command checks all locally available RAN1–5 inputs together, without `--strict` or a meeting selection option. Start with its counts of inputs, partially extracted inputs, unreadable inputs, and meetings still awaiting conversion. On the first run without a baseline, it reports the counts and exits with code 1. An empty input set also returns code 1.

After examining both the cause of the remaining issues and the selected scope, use `--freeze` to save the input identifiers and reasons as a local baseline. This operation records the comparison and does not extract any files or confirm that extraction is complete. A later passing default run means the current findings match the saved baseline. Meetings awaiting conversion appear in a separate backlog and do not affect the exit code. Check their status separately.

---

## Historical Performance Measurements

### Meetings Extraction (Bottleneck)

- **Bottleneck**: File I/O when reading and writing ZIPs.
- **Configuration**: Eight parallel workers.
- **Throughput**: Approximately 920 ZIPs per second.
- **Memory**: Low in this run. Each worker extracted one ZIP at a time.

### Corrupted ZIP Handling

- **Strategy**: Record corrupted archives and continue with the next input.
- **Rate**: 15 / 119,743 (0.0125%).
- **Impact in this run**: Limited, since most affected files were small.

### Resume Capability

- The meeting extractor skips unpacking an outer ZIP when its destination directory already exists and contains files.
- It still looks for inner ZIPs in that directory, as described in Stage 4-1.
- The CR extractor, `06_extract_change_requests.py`, also skips unpacking outer ZIPs into nonempty destinations and looks for inner ZIPs there. It does not take a `--resume` option.
- Either extractor can continue after an interrupted run without an extra flag.

---

## Recovery Process

### Stage 4-4: Failed ZIP Recovery

Verification after the initial extraction found archives that needed further inspection.

**Handling corrupted ZIPs.** The inspected, corrupted TDoc ZIPs matched their upstream copies in size and in the last 64 bytes. Downloading the same upstream versions again retained the corruption. The meeting extractor tries `7z` after a `zipfile` failure and removes partial outputs if `7z` returns a nonzero exit code.

**Cleaning up historical partial outputs.** The one-time Stage 4-4 recovery accepted `7z` exit code 2 and left truncated files in eight TDoc folders. They were R1-1715052 and R1-1715243 from TSGR1_90, R1-1718798 and R1-1718898 from TSGR1_90b, R1-1721430 from TSGR1_91, R1-2103795 from TSGR1_104b-e, R1-2212591 from TSGR1_111, and R1-2305977 from TSGR1_113. Those partial outputs were removed because the current extractor cannot reproduce them from the same inputs. R1-2103795 contains a second copy of part of its own archive. Python's `zipfile` can list its entries but cannot extract them.

**Verifying extraction with 7z.** A follow-up run independently extracted 38 ZIPs that Python's `zipfile` rejected and `7z` unpacked with exit code 0. These included 35 Deflate64 ZIPs and three complete ZIPs with trailing bytes from another version. The 35 outputs matched byte for byte. The existing outputs for the three with trailing bytes, R1-1702344, R1-1903591, and R1-1908937, contained truncated documents. R1-1908937 also lacked its second entry. Those three outputs were replaced with the fresh extraction results.

**Integrity checks.** The removed, unreproducible outputs are classified as corrupted by `scripts/common/data-integrity/check_unextracted_inputs.py`. An archive's entry list is not sufficient for the check. The checker reads entries to verify their CRC, then also tries `7z` before reporting the archive as corrupted.

#### Stage 0: Verification

The initial checker compared `source` ZIPs with `derived` folders.
- **Total ZIPs**: 119,743.
- **Empty folders**: 88, with a destination directory but no extracted files.
- **Missing folders**: 32 under the checker’s original classification, which included the `Report` root and `Archive` paths.
- **Intentional cleanup**: 99 folders from Step-5 Archive cleanup.
- **Reported `true_failures`**: 120 ZIPs, consisting of 88 empty folders and 32 missing folders. This was the original checker's label.

**Historical verification record**. This development report is excluded from the release. To check current inputs against outputs, use the checker described under Logs above.

#### Stage 1: 7zip Recovery

The first recovery attempted to extract the 88 ZIPs with empty output folders using 7zip.
- **Attempts**: 88 ZIPs.
- **Recovered**: 44 ZIPs (50%).
- **Unrecoverable in this pass**: 44 ZIPs.
- **Recovered files**: All in `Docs/` folders, where TDoc documents are stored.

The current extractor automatically tries `7z` and, for RAR inputs, libarchive when `zipfile` extraction fails. Inspect the current failure reason, then either re-download the upstream input or rerun extraction. Use `--meeting` to select individual meetings and read the destination directory rules under Troubleshooting before re-extracting.

#### Stage 2: Advanced Multi-tool Recovery

The historical recovery attempted the remaining 44 failed ZIPs as follows.
- **Tool**: `7z`, with exit code 2 accepted at the time.
- **Attempts**: 44 ZIPs.
- **Recovered**: 29 ZIPs (65.9%).
- **Unrecoverable**: 15 ZIPs.
- **Recovered files**: 35 files, including R1, R2, and R4 TDocs.

**Recovery breakdown**:
- Unexpected end of archive: 17 / 18 recovered using partial extraction with `7z`.
- Unsupported compression (RAR): 9 / 9 marked recovered in the original report.
- Other: 3 / 3 recovered.

**Rechecking the RAR recovery record.** The historical 9 / 9 count is not consistent with the files found later. Of nine RAN1 meeting contributions in RAR format, two RAR5 and seven RAR 4.x, only the two RAR5 documents R1-2209510 and R1-2303340 had been extracted. The p7zip 16.02+dfsg package used in that environment lacked a RAR decompression codec. It reported `Unsupported Method` for all nine when tested with `7z t`.

The follow-up run extracted the seven remaining archives with `scripts/common/common/rar_archive.py` and converted their `.doc` files to `.docx`. The seven were R1-1804963 from TSGR1_92b, R1-1807179 from TSGR1_93, R1-1811092, R1-1811093, and R1-1811094 from TSGR1_94b, and R1-1813387 and R1-1813388 from TSGR1_95. The two existing outputs matched the libarchive extraction byte for byte.

**Selecting archive inputs.** Two files separately distributed with a `.rar` extension under `Docs`, TSGR1_90 R1-1714838.rar and TSGR1_110 R1-2208165.rar, also have a `.zip` with the same TDoc number. The extractor selects the `.zip` as the TDoc input. Both copies for R1-2208165 contain identical document bytes. The R1-1714838 copies differ in the XML for three slides. Its extraction matches the `.zip`, not the separately distributed `.rar`.

The current extractor accepts `7z` extraction only on exit code 0, and also checks the libarchive fallback for RAR files. Consult each run’s extraction log and failure list for its actual results.

#### Stage 4: Final Results

**Historical final success rate**: **99.9875%** (119,728 / 119,743).

**Historical recovery summary**:
- Initial failures: 88 ZIPs.
- Stage 1 recovered: 44 ZIPs (50%).
- Stage 2 recovered: 29 ZIPs (65.9%).
- **Total recovered**: 73 ZIPs (82.9%).

**Final unrecoverable files**: 15 ZIPs (0.0125%).
- **Empty archives**: 11 files with valid ZIP structure and no content.
- **Zero-byte files**: Four download failures.

**Impact on that run**: 0.0125% of input archives.

---

## Troubleshooting

### Q: What does a “Bad ZIP file” error mean?

**A**: The meeting extractor records `bad_zip` for a corrupt upstream archive and continues to the next file. The CR extractor returns exit code 1 for an extraction failure in an outer or inner ZIP. Look up the path in `extraction_<timestamp>.log` and the failure TSV for that run.

### Q: What if disk space runs out?

**A**: The historical meeting extraction produced about 42 GB of outputs. Run `df -h` before starting, allowing space for both downloaded inputs and extracted outputs. Select a smaller meeting scope if needed.

### Q: What if extraction takes too long?

**A**: Both meeting and CR extractors accept `--workers` with a default of eight. Adjust it to available CPU and I/O capacity.

### Q: How do I re-extract a particular file?

**A**: After confirming the extracted directory is the output for the affected input archive, remove that output directory and rerun the extractor. Keep the downloaded ZIP. By default, `extract_meetings.py` unpacks missing or empty destinations. It has no `--resume` option and rejects it. `06_extract_change_requests.py` also skips nonempty destinations and takes no `--resume` option.

---

## Troubleshooting (Additional Cases)

### Issue: RAR archive extraction fails

- **Symptom**: Python's `zipfile` reports “File is not a zip file” for nine TDocs named with a `.zip` extension, including R1-2209510 and R1-2303340.
- **Cause**: These are RAR files, including two RAR5 and seven RAR 4.x archives. The p7zip 16.02+dfsg package used for the check could show their member names. Its codec list from `7z i` lacked a RAR decompression codec, so extraction of both formats returned `Unsupported Method`.
- **Resolution**: `extract_meetings.py`, `06_extract_change_requests.py`, and Phase-10's `02_extract_meeting.py` try `scripts/common/common/rar_archive.py` when `7z` fails for a RAR archive. That module uses the OS libarchive library through `libarchive-c`, listed in `scripts/common/bootstrap/requirements.txt` and checked by `doctor.py`. For the two RAR5 archives, the historical outputs from a locally compiled `unrar` and the libarchive outputs matched byte for byte. That `unrar` installation was specific to the old environment.
- **Diagnostic**: Identify archives by their file signatures rather than by extension alone. A listing does not verify that the decompression codec is present. Use `7z t` to test extraction support.

### Historical case: Encrypted ZIP (R1-1903457)

- **Symptom**: Python's `zipfile.ZipFile` opens the archive. Reading an entry returns “password required”.
- **Cause**: The 3GPP contributor set an archive password.
- **Outcome**: The run recorded no extracted bytes because the password was unavailable.
- **Diagnostic**: `flag_bits & 0x1` identifies an encrypted archive entry.

### Historical case: ZIP with an inconsistent á encoding (File inside RP-202771)

- **Symptom**: The ZIP directory and local file header listed different names (`á` versus `\xc2\xa0`).
- **Cause**: The contributor used `á` in the file name, and the ZIP stored it with inconsistent encodings.
- **Historical action**: A one-off recovery read the ZIP's local file header and extracted the entry with `zlib.decompress`.
- **Current behavior**: The maintained extractor uses `zipfile`, `7z`, and the libarchive fallback for RAR files.

---

## Next Steps

Check this run’s extraction logs and failure list, then compare its inputs with the extracted outputs. Continue to [Step-5](step5_data-cleanup.md) for cleanup before parsing and [Step-6](step6_data-transformation.md) for format conversion. [Phase-1](../phase-1/README.md) then builds the graph metadata.

---

## References

- **Project overview**: [docs/tsg/RAN/formal/RAN1/phase-0/README.md](README.md)
