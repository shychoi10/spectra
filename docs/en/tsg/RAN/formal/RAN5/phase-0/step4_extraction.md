# Phase 0, Step 4 — Extract downloaded ZIPs for RAN5

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step4_extraction.md)

## Objective

Extract downloaded ZIP archives into individual document files.

## Earlier extraction results

These counts and recovery details come from an earlier extraction and conversion run. The commands and the extractor’s restart behavior are described separately.

### Meetings

| Item | Value |
|------|-----|
| Input TDoc ZIPs (`source/<meeting>/Docs/*.zip`) | 63,388 |
| Files under `derived/` (including nested ZIPs and meeting-level files) | 103,528 |
| Nested ZIPs | Included (recursive extraction) |
| Empty ZIPs | 3 (FTP redownload also produced empty files) |

### Change requests

| Item | Value |
|------|-----|
| TSG ZIPs (`source/Rel-*/TSG/*.zip`) | 1,802, with 1,802 extracted folders |
| Files in `derived/` after conversion | 59,683 files (41,230 `.docx`, 11,210 `.doc`, 5,206 `.zip`, 1,232 `.xlsx`, and 805 others), 8,859 MB |

For CR input scope, layout, reruns, and error handling, see the [shared extraction contract](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract). This page lists the WG’s commands and earlier observations.

## Commands

```bash
# RAN5 meeting extraction
python3 scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_meetings.py --workers 8

# RAN5 CR extraction (source/derived are script constants, flags are --workers and --dest)
python3 scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN5/derived/
├── TSGR5_76_Berlin/
│   ├── Docs/{R5-NNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR5__110_Gothenburg/

data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## Technical details

- Nested ZIPs: recurse up to `max_depth=10`.
- Zero-byte ZIPs: 3 inputs in `TSGR5_89_Electronic` (R5-205114, R5-205121, R5-205116) were still empty when retrieved again from FTP. Record them as a source condition.
- Resume: Skip nonempty output directories and check for nested ZIPs again.

### Nested ZIPs and reruns

**Earlier recovery**: Rerunning extraction on 103 TDoc folders with nested ZIPs created 146 directories. R5-263952’s extracted document is byte-identical to R5-263953 in the same meeting. Phase 6 step 03 excludes it as another TDoc’s copy. By the earlier check, all 421 ZIPs inside TDoc directories had been extracted into a matching directory.

The truncated ZIPs matched the size and final 64 bytes of the upstream copies at the time. Earlier one-off recovery that accepted 7z exit code 2 left truncated documents in two places: TSGR5_98_Athens / R5-231551 and TSGR5_99_Incheon / R5-233273. They were removed because the current extractor does not reproduce those outputs. A fresh isolated extraction with the current tool tested 11 Deflate64 ZIPs (eight for TSGR5_90_Electronic, three for TSGR5_91_Electronic) that zipfile rejected but 7z handled with exit code 0. Their document bytes were identical, but older results placed the extracted nested files at the top level of the TDoc folder and removed the original nested ZIPs. With several files at the top level, Phase 6 `find_docx_file` has more candidates. The outputs were switched to the current layout, which keeps nested archives and extracts them to a matching sibling directory. `scripts/common/data-integrity/check_unextracted_inputs.py` classifies the removed cases as corrupt.

There was one RAR submission (TSGR5_96_Electronic / R5-224813, RAR5), and existing output matched the bytes extracted with libarchive. The separately published `R5-227541.rar` from TSGR5_97_Toulouse also had a same-number `.zip`, the only form the extractor consumes as TDoc input. The two archives carried byte-identical documents.

The earlier RAN5 review identified naming-encoding artifacts in 79 outer ZIP entries (including 22 corresponding converted `.docx`) and 12 nested entries (including four duplicates, for example `–` in R5-203866 inside R5-203867 and `”` in a directory name inside R5-195517). Each file was checked against the bytes of the original ZIP entry before restoring its original name.

## Troubleshooting

### Issue: Zero-byte ZIPs (three cases)

- **Symptom**: Extraction of a meeting TDoc reports “File is not a zip file”.
- **Observation**: The 3GPP FTP original was zero bytes.
- **Verification**: A direct retry with `curl` returned zero bytes too. Establish the file creation or upload cause separately.
- **Location**: R5-205114, R5-205121, and R5-205116 in TSGR5_89_Electronic.
- **Count and handling**: Three of the 63,388 meeting TDoc ZIPs (0.005%) could not be extracted and were recorded in the exclusion list. Download and extract again if upstream updates the files.
