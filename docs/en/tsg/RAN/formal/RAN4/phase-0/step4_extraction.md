# Phase 0, Step 4 — Extract downloaded ZIPs for RAN4

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step4_extraction.md)

## Objective

Extract downloaded ZIP archives into individual document files.

## Earlier extraction results

These figures are from earlier archive extraction. Check current files with the extractor and `check_unextracted_inputs.py`.

### Meetings

| Item | Value |
|------|-----|
| Input TDoc ZIPs (`source/<meeting>/Docs/*.zip`) | 156,473 |
| Files under `derived/` (including nested ZIPs and meeting-level files) | 262,507 |
| Nested ZIPs | Included (recursive extraction) |
| Empty ZIPs | 43 (upstream 3GPP FTP condition) |

### Change requests

| Item | Value |
|------|-----|
| TSG ZIPs (`source/Rel-*/TSG/*.zip`) | 2,442, with 2,442 extracted folders |
| Files in `derived/` after conversion | 64,642 files (33,279 `.docx`, 27,982 `.json`, 2,619 `.doc`, 647 `.zip`, and 115 others), 5,627 MB |

For CR input scope, layout, reruns, and error handling, see the [shared extraction contract](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract). This page lists the WG’s commands and earlier observations.

> RAN4 CR outputs include substantial numbers of `.json` files. These are machine-readable band-combination attachments, such as `R4-2509550_n7A-n12A.json` and the corresponding `.json.diff` in Rel-17 `RP-252381`, rather than CR body text. Conversion changes only `.doc` to `.docx` and leaves the attachments as published.

## Commands

```bash
# RAN4 meeting extraction
python3 scripts/tsg/RAN/formal/RAN4/phase-0/extract/extract_meetings.py --workers 8

# RAN4 CR extraction (source/derived are script constants, flags are --workers and --dest)
python3 scripts/tsg/RAN/formal/RAN4/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN4/derived/
├── TSGR4_78/
│   ├── Docs/{R4-NNNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR4_117/

data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
├── Rel-19/TSG/{RP-NNNNNN}/{files...}
└── Rel-20/TSG/{RP-NNNNNN}/{files...}
```

## Technical details

- Nested ZIPs: recurse up to `max_depth=10`.
- Zero-byte ZIPs: 43 inputs were still empty when retrieved again from FTP. Record them as a source condition.
- Resume: Skip already extracted ZIPs and check for their nested ZIPs again.

The earlier review found no unexpanded nested ZIPs in RAN4 meetings. All 45 ZIPs inside TDoc folders had a matching extracted directory.

The truncated ZIPs matched the size and final 64 bytes of the upstream copies at the time. Earlier one-off recovery that accepted 7z exit code 2 left truncated documents in 18 locations across TSGR4_79 through TSGR4_113. They were removed because the current extractor does not reproduce those outputs. One archive, `TSGR4_97_e` / R4-2016377, is rejected by zipfile but can be extracted by 7z with exit code 0. An isolated test of the current extractor produced byte-identical results except for a DOCX made later by meeting conversion. `scripts/common/data-integrity/check_unextracted_inputs.py` classifies the removed cases as corrupt.

All 30 RAR submissions (20 RAR5, 10 RAR 4.x) returned `Unsupported Method` from p7zip’s `7z t` during the earlier review. Of these, 29 already had files extracted by a different tool and those output files matched a new extraction with libarchive. TSGR4_118 / R4-2600913 had no existing output and was also extracted with libarchive. The Docs folders included seven separately published `.rar` files (TSGR4_80Bis / R4-167381, TSGR4_81 / R4-1610779, TSGR4_85 / R4-1713907, TSGR4_86 / R4-1803112, TSGR4_90 / R4-1902058, and TSGR4_95_e / R4-2008768 and R4-2008803). Each also had a same-number `.zip`. The extractor uses only `.zip` as TDoc input and its output matches that archive. Five of the separately published RARs had the same content, the R4-2008768 RAR had the same bytes under a longer filename containing the title, and the R4-1902058 RAR was a different edition with a different `word/document.xml`. `scripts/common/data-integrity/check_unextracted_inputs.py` counts a RAR as unreadable only when libarchive also cannot open it.

> TSGR4_89 / R4-1816558.zip contains only the tail of a ZIP. The file is 343,153 bytes, but the end-of-central-directory record indicates one entry and an offset of 4,537,344 bytes. The start of an archive approximately 4.5 MB in size is missing. TSGR4_82 / R4-1702258.zip, at 35,178 bytes, has no known archive header or central directory. Full upstream redownloads were byte-identical for both files, so replacement was not possible. `check_unextracted_inputs.py` classifies them as non-ZIP inputs.

## Troubleshooting

### Issue: Zero-byte ZIPs (43 cases)

- **Symptom**: Extraction reports “File is not a zip file”.
- **Observation**: A direct retry with `curl` also returned zero bytes. Establish the upload-side cause separately.
- **Count**: 43 cases.
- **Handling**: There were 43 out of 156,473 meeting TDoc ZIPs (0.027%). These inputs cannot be extracted. Record their source state and recheck if an upstream update becomes available.

### Issue: Three valid ZIPs containing zero-byte documents

- **Input**: The ZIPs for R4-2404168 (220 bytes), R4-2120213 (236 bytes), and R4-1814144 (128 bytes) each contain one document.
- **Verification**: All three ZIPs pass CRC checks, but the inner `.docx` entries are zero bytes. Successful extraction and the existence of a document body are separate checks.
- **Handling**: Record empty documents as a source condition for conversion and parsing. After redownloading, check entry sizes and CRCs as well as ZIP sizes.
