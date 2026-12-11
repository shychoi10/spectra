# Phase 0, Step 3: Download RAN3 technical specifications

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step3_specifications-download.md)

## Objective

Collect versions by release for RAN3 TSs from the 3GPP FTP archive. The collector picks the highest minor and patch version within each selected release. The default starts at Rel-15 with no upper limit. The commands below reproduce the earlier Rel-15–19 selection. See the [shared Step 3 guide](../../../../build/phase-0/step_3_specs_download.md) for selection rules and workflow.

## Source

**WG mapping:** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**FTP path:** `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`.

- All entries are 38-series. Unlike RAN2, the mapping has no 37-series entries.

## Download status

The earlier `data/corpus/tsg/RAN/formal/TS/RAN3/source/metadata/release_download_metadata.csv` recorded 115 versions across 23 specifications, all `Downloaded`. Many interface protocols were published as `.doc`. The run converted 41 versions to `.docx`. For 38.475 no frozen Rel-15-or-later version was available in that archive scope, only drafts, so it was not collected.

| TS | Notes |
|----|------|
| 38.401 | NG-RAN architecture description |
| 38.410 | NG-RAN NG general aspects and principles |
| 38.411 | NG-RAN NG layer 1 |
| 38.412 | NG-RAN NG signalling transport |
| 38.413 | NG-RAN NGAP |
| 38.414 | NG-RAN NG data transport |
| 38.415 | NG-RAN PDU session user-plane protocol |
| 38.420 | NG-RAN Xn general aspects and principles |
| 38.421 | NG-RAN Xn layer 1 |
| 38.422 | NG-RAN Xn signalling transport |
| 38.423 | NG-RAN XnAP |
| 38.424 | NG-RAN Xn data transport |
| 38.425 | NG-RAN NR user-plane protocol |
| 38.455 | NG-RAN NRPPa |
| 38.460 | NG-RAN E1 general aspects and principles |
| 38.461 | NG-RAN E1 layer 1 |
| 38.462 | NG-RAN E1 signalling transport |
| 38.463 | NG-RAN E1AP |
| 38.470 | NG-RAN F1 general aspects and principles |
| 38.471 | NG-RAN F1 layer 1 |
| 38.472 | NG-RAN F1 signalling transport |
| 38.473 | NG-RAN F1AP |
| 38.474 | NG-RAN F1 data transport |
| 38.475 | NG-RAN F1 positioning protocol (F1 NRPPa) |

## Commands

```bash
# All RAN3 TS entries in the mapping
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19

# Inspect the FTP listing without downloading archives
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19 --dry-run

# One selected TS
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19 --specs 38.423

# Convert versions available only as .doc into .docx in derived
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN3

# Match the cover's release and version against the filename
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN3
```

The collector validates existing ZIPs before reuse and preserves original files. Collection or extraction failures and conflicts with existing versions cause exit 1. `--dry-run` still saves the selection and download plan record.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN3/source/
├── {spec}/
│   ├── Rel-15/   # final ZIP and extracted files for this release
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

Converted `.docx` files are under `data/corpus/tsg/RAN/formal/TS/RAN3/derived/{spec}/{Rel-N}/`. Cover verification results are in `logs/tsg/RAN/formal/RAN3/phase-0/ts-cover/release_cover_verification.csv`.

## Troubleshooting

### Seven early omissions in the WG mapping

- **Symptom.** Seven specifications were missing from the original hardcoded list.
- **Missing IDs.** 38.410, 38.411, 38.412, 38.413, 38.414, 38.415, and 38.475.
- **Cause.** The earlier list inferred coverage from number ranges.
- **Resolution.** The mapping JSON uses the official `List_of_Specifications` database's `Responsible Primary` field.
- **Current authority.** Use `data/inventory/RAN/wg_spec_mapping.json` for WG ownership.
- **Takeaway.** Confirm assignment from official records rather than guessing from a spec number.
