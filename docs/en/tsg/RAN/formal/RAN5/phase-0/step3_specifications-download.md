# Phase 0, Step 3 — Download RAN5 technical specifications (TS)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step3_specifications-download.md)

## Objective

Collect editions of RAN5 specifications by Release from 3GPP FTP. For each selected Release, choose the highest minor and patch edition. The default starts at Rel-15. The examples specify Rel-15 through Rel-19 to match the earlier run. For edition selection and the shared procedure, see [the common specification download guide](../../../../build/phase-0/step_3_specs_download.md).

## Source

**WG-to-specification mapping**: `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**FTP path**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- All entries are in the 38 series (38.5xx).
- The scope includes many subparts, such as 38.508-1/2, 38.521-1 through -5, and 38.523-1 through -3.

## Download status

The download metadata in `data/corpus/tsg/RAN/formal/TS/RAN5/source/metadata/release_download_metadata.csv` records 66 editions for 15 specifications, all marked `Downloaded` in the earlier run. Some conformance specifications were distributed as `.doc`, and ten were converted to `.docx`. These are counts and statuses from that run.

| TS | Notes |
|----|------|
| 38.508-1 | UE conformance - Common test environments (Part 1) |
| 38.508-2 | UE conformance - Common test environments (Part 2) |
| 38.509 | Special conformance testing functions |
| 38.521-1 | UE conformance; Radio transmission and reception (Part 1) |
| 38.521-2 | UE conformance; Radio transmission and reception (Part 2) |
| 38.521-3 | UE conformance; Radio transmission and reception (Part 3) |
| 38.521-4 | UE conformance; Radio transmission and reception (Part 4) |
| 38.521-5 | UE conformance; Radio transmission and reception (Part 5) |
| 38.522 | Applicability of UE RF/RRM conformance test cases |
| 38.523-1 | UE conformance; Protocol (Part 1) |
| 38.523-2 | UE conformance; Protocol (Part 2) |
| 38.523-3 | UE conformance; Protocol (Part 3) |
| 38.533 | NR UE conformance; RRM |
| 38.551 | UE MIMO OTA performance conformance (FR1 and FR2) |
| 38.561 | UE FR1 TRP/TRS requirements and testing methods (NR SA and EN-DC) |

## Commands

```bash
# All mapped RAN5 TS entries for Rel-15–19
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19

# Read the FTP listing without downloading
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19 --dry-run

# One specific TS
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19 --specs 38.521-1

# Convert .doc-only editions to .docx under derived
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN5

# Compare Release and version on the cover with the filename
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN5
```

Verify any existing target ZIP before skipping the download and preserve the source file. Check the existence and integrity of the ZIP and extracted documents separately. A collection or extraction failure or a conflict with an existing edition returns exit code 1. `--dry-run` still records the selected scope and download plan.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/
├── {spec}/
│   ├── Rel-15/   # Selected ZIP and extracted documents for that Release
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

Converted `.docx` files go in `data/corpus/tsg/RAN/formal/TS/RAN5/derived/{spec}/{Rel-N}/`. Cover checks are saved to `logs/tsg/RAN/formal/RAN5/phase-0/ts-cover/release_cover_verification.csv`.

## Troubleshooting

### Issue: Subpart archives did not match

- **Symptom**: an earlier version could not match 38.508-1/2, 38.521-1 through -5, and 38.523-1 through -3.
- **Cause**: `doc_id` retained a hyphen (`-`) that did not appear in the FTP ZIP filename.
- **Current behavior**: `fetch_zip_list()` in `download_ts_releases.py` uses shared `update_tr.inspect_archive()` to verify the specification, Release, and filename from the official archive list.
- **Verification**: The FTP ZIP filenames concatenate identifiers without the hyphen for subparts such as 38.508-1. The same issue applies to RAN4.

### Issue: Parent specification numbers absent from FTP

- **Symptom**: Accessing parent numbers such as 38.508, 38.521, and 38.523 returns 404.
- **Earlier observation**: The parent numbers returned 404, so the collection used their subparts (38.508-1/2, 38.521-1 through -5, and 38.523-1 through -3).
- **Action**: Keep only subparts in `wg_spec_mapping.json`. The three parent numbers were removed.
- **Verification**: Check the official archive listing and WG mapping to select the units actually published.
