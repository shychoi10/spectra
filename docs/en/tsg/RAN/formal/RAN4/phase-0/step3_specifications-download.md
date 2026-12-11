# Phase 0, Step 3 — Download RAN4 technical specifications (TS)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step3_specifications-download.md)

## Objective

Collect editions of RAN4 specifications by Release from 3GPP FTP. For each selected Release, choose the highest minor and patch edition. The default starts at Rel-15 with no upper bound. The examples specify Rel-15 through Rel-19 to match the earlier run. For edition selection and the shared procedure, see [the common specification download guide](../../../../build/phase-0/step_3_specs_download.md).

## Source

**WG-to-specification mapping**: `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**FTP path**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- All entries are in the 38 series (38.1xx).
- The scope includes many subparts, such as 38.101-1 through -5, 38.115-1/2, 38.141-1/2, and 38.176-1/2.

## Download status

The download metadata in `data/corpus/tsg/RAN/formal/TS/RAN4/source/metadata/release_download_metadata.csv` records 106 editions for 28 specifications, all marked `Downloaded` in the earlier run. All were distributed as `.docx`. The downloader excludes 38.173 because only drafts were available, with no frozen edition since Rel-15. Large RF specifications such as 38.101-1/3/4 and 38.133 can include multiple `.docx` files in one ZIP, with names such as `_cover`, `_s00-05`, `_s06-XX`, and `_sAnnexes`. The parser reads these in order.

| TS | Notes |
|----|------|
| 38.101-1 | UE Tx (Part 1) |
| 38.101-2 | UE Tx (Part 2) |
| 38.101-3 | UE Tx (Part 3: Range 1 and Range 2 Interworking) |
| 38.101-4 | UE Tx (Part 4: Performance) |
| 38.101-5 | UE satellite access RF and performance requirements (Part 5) |
| 38.104 | BS radio transmission and reception |
| 38.106 | NR repeater radio transmission and reception |
| 38.108 | NR Satellite Access Node radio transmission and reception |
| 38.113 | NR BS EMC |
| 38.114 | NR repeater electromagnetic compatibility (EMC) |
| 38.115-1 | NR repeater conformance (Part 1) |
| 38.115-2 | NR repeater conformance (Part 2) |
| 38.124 | EMC requirements for NR mobile equipment and ancillary equipment |
| 38.133 | NR RRM requirements |
| 38.141-1 | NR BS conformance testing (Part 1) |
| 38.141-2 | NR BS conformance testing (Part 2) |
| 38.151 | UE MIMO OTA performance requirements (FR1 and FR2) |
| 38.161 | UE TRP/TRS requirements |
| 38.171 | UE A-GNSS support requirements |
| 38.173 | NR UE multi-connectivity conformance |
| 38.174 | Minimum transmit and receive requirements for IAB radio |
| 38.175 | IAB electromagnetic compatibility (EMC) |
| 38.176-1 | NR IAB radio (Part 1) |
| 38.176-2 | NR IAB radio (Part 2) |
| 38.181 | NR Satellite AN conformance |
| 38.191 | NR Ambient IoT radio |
| 38.194 | Minimum radio transmit and receive requirements for Ambient IoT BS and CW nodes |
| 38.195 | NR Ambient IoT BS conformance |
| 38.307 | NR Requirements on non-3GPP RAT |

## Commands

```bash
# All mapped RAN4 TS entries
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19

# Read the FTP listing without downloading
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19 --dry-run

# One specific TS
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19 --specs 38.101-1

# Convert .doc-only editions to .docx under derived
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN4

# Compare Release and version on the cover with the filename
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN4
```

Reuse an existing target ZIP after verifying that it is usable and preserve the source file. A collection or extraction failure or a conflict with an existing edition returns exit code 1. `--dry-run` still records the selected scope and download plan.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN4/source/
├── {spec}/
│   ├── Rel-15/   # Final ZIP and extracted documents for that Release
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

Converted `.docx` files go in `data/corpus/tsg/RAN/formal/TS/RAN4/derived/{spec}/{Rel-N}/`. Cover checks are saved to `logs/tsg/RAN/formal/RAN4/phase-0/ts-cover/release_cover_verification.csv`.

## Troubleshooting

### Issue: Subpart archives did not match

- **Symptom**: an earlier version could not match 38.101-2 through -5 and 38.115-1/2.
- **Cause**: `doc_id` retained a hyphen (`-`) that did not appear in the FTP ZIP filename.
- **Current behavior**: `fetch_zip_list()` in `download_ts_releases.py` uses shared `update_tr.inspect_archive()` to verify the specification, Release, and filename from the official archive list.
- **Verification**: The FTP ZIP filenames concatenate identifiers without the hyphen for subparts such as 38.101-1. RAN4 has the most subparts, so this issue affected it substantially.

### Issue: Parent specification numbers absent from FTP

- **Symptom**: Visiting a parent number such as 38.101 or 38.141 returns 404.
- **Cause**: FTP publishes the individual subparts, for example 38.101-1 through -5, without a separate archive for the parent number.
- **Action**: Keep only subparts in `wg_spec_mapping.json`. Parent numbers 38.101 and 38.141 were removed.
- **Verification**: Compare each official archive listing with the WG mapping to determine the units actually published.

### Issue: Choosing the working group for a specification

- **Context**: A number such as 38.307 does not identify the responsible WG by range alone.
- **Action**: Use the mapping JSON, which follows `Responsible Primary` in the official 3GPP database.
- **Current source of truth**: `data/inventory/RAN/wg_spec_mapping.json`.
