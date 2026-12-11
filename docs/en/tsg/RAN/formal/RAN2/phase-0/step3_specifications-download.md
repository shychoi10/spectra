# Phase 0, Step 3. Download RAN2 Technical Specifications

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step3_specifications-download.md)

## Objective

Download each selected release of every RAN2 Technical Specification (TS) from the 3GPP archive. Choose the edition with the highest minor and patch version within each release. The downloader defaults to Rel-15 and later with no upper bound. The examples specify the historical Rel-15 through Rel-19 scope. See the [shared specification download procedure](../../../../build/phase-0/step_3_specs_download.md) for release selection and common operation.

## Sources

**WG-to-specification mapping.** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**Archive path.** `https://www.3gpp.org/ftp/Specs/archive/{series}_series/{spec_number}/`.

- 38 series: 38.300, 38.304, and others through 38.391.
- 37 series: 37.324 (SDAP), the only 37-series specification in this mapping.

## Recorded download results

`data/corpus/tsg/RAN/formal/TS/RAN2/source/metadata/release_download_metadata.csv` recorded 59 editions across 14 specifications, all marked `Downloaded`. One edition distributed only as `.doc` was converted to `.docx`.

| TS | Description |
|----|-------------|
| 37.324 | 37-series (SDAP) |
| 38.300 | NR Overall description |
| 38.304 | UE procedures in Idle mode |
| 38.305 | Stage 2 positioning |
| 38.306 | UE radio access capabilities |
| 38.314 | L2 measurements |
| 38.321 | MAC protocol |
| 38.322 | RLC protocol |
| 38.323 | PDCP specification |
| 38.331 | RRC Protocol specification |
| 38.340 | BAP specification |
| 38.351 | SRAP Specification |
| 38.355 | SLPP Protocol |
| 38.391 | Ambient IoT MAC |

## Run the downloader

```bash
# All RAN2 TS documents in the mapping
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19

# Inspect the archive list without downloading documents
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19 --dry-run

# Only one TS
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19 --specs 38.331

# Convert releases distributed only as .doc to .docx in the derived slot
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN2

# Compare the cover release and version with the filename
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN2
```

The downloader validates and reuses existing ZIPs if possible and preserves the existing originals. Download or extraction errors and conflicts with existing editions yield exit 1. `--dry-run` still writes the selected scope and download plan.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN2/source/
├── {spec}/
│   ├── Rel-15/   # Final ZIP and extracted document for the release
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

Converted `.docx` files go to `data/corpus/tsg/RAN/formal/TS/RAN2/derived/{spec}/{Rel-N}/`. The cover comparison goes to `logs/tsg/RAN/formal/RAN2/phase-0/ts-cover/release_cover_verification.csv`.

## Troubleshooting

### 37.324 download failed

- **Symptom.** An earlier downloader could not reach 37.324 in the archive.
- **Cause.** It hardcoded the archive series to `38_series`. 37.324 is in `37_series`.
- **Resolution.** `ftp_series()` in `download_ts_releases.py` derives the series from the specification number, so 37.xxx selects `37_series`.
- **Practice.** RAN2 includes a 37-series TS. Derive the archive series instead of fixing it.

### Assign specifications to working groups

- **Background.** Early manual selections used specification number ranges.
- **Problem.** That could omit 38.314 or 38.351 and mishandle exceptions like 38.307.
- **Resolution.** Build the mapping from `Responsible Primary` in the official 3GPP database, `List_of_Specifications`.
- **Current source.** `data/inventory/RAN/wg_spec_mapping.json` is the canonical mapping.
