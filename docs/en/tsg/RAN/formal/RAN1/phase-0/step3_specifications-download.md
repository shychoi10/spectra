# Phase 0, Step 3. Download RAN1 Technical Specifications

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step3_specifications-download.md)

## Objective

Download the final edition for each release of every RAN1 Technical Specification (TS) from the 3GPP archive. The downloader defaults to Rel-15 and later with no upper bound. The example uses `--max-release 19` to match the historical Rel-15 through Rel-19 scope. See the [shared specification download procedure](../../../../build/phase-0/step_3_specs_download.md) for release selection and common operation.

## Sources

**WG-to-specification mapping.** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**Archive path.** `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`.

- Each RAN1 TS here belongs to the 38 series (38.2xx).

## Recorded download results

At the time of the documentation update, `data/corpus/tsg/RAN/formal/TS/RAN1/source/metadata/release_download_metadata.csv` recorded 36 editions across eight TS documents, all marked `Downloaded`. 38.291 was introduced in Rel-19, so the run downloaded only its Rel-19 edition. The five editions of 38.201 distributed as `.doc` were converted to `.docx`. Verify later runs against their own metadata and cover comparison results.

| TS | Description |
|----|-------------|
| 38.201 | NR Physical layer - General description |
| 38.202 | NR Services provided by the physical layer |
| 38.211 | Physical channels and modulation |
| 38.212 | Multiplexing and channel coding |
| 38.213 | Physical layer procedures for control |
| 38.214 | Physical layer procedures for data |
| 38.215 | Physical layer measurements |
| 38.291 | NR Ambient IoT Physical layer |

## Run the downloader

```bash
# All RAN1 TS documents in the mapping
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19

# Inspect the archive list without downloading documents
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19 --dry-run

# Only one TS
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19 --specs 38.214

# Convert releases distributed only as .doc to .docx in the derived slot
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN1

# Compare the cover release and version with the filename
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN1
```

The downloader skips editions that are already present and preserves existing files. It exits with 1 if it cannot download or extract any specification.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN1/source/
├── {spec}/
│   ├── Rel-15/   # Final ZIP and extracted document for the release
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

Converted `.docx` files go to `data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec}/{Rel-N}/`. The cover comparison goes to `logs/tsg/RAN/formal/RAN1/phase-0/ts-cover/release_cover_verification.csv`.

## Related documentation

- [Phase 0 overview](README.md)
- [Step 2. Download Change Requests](step2_change-requests-download.md)
- [Step 4. Extract downloads](step4_extraction.md)
