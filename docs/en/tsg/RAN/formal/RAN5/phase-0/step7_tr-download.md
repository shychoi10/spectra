# Phase 0, Step 7 — Download RAN5 technical reports (TR)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step7_tr-download.md)

## Objective

Download the latest edition of each RAN5 technical report from 3GPP FTP. To collect Release-specific editions, use `download_ts_releases.py --doc-type TR` (the downloader shared with Step 3). It stores them separately under `Rel-N/` in the same document directory.

## Source

**WG-to-specification mapping**: `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**Ownership rule**: Use the `Responsible Primary` field in the 3GPP `List_of_Specifications`. Unlike TS, where a range can suggest the WG (for example, 38.5xx suggests RAN5), adjacent TRs commonly belong to different WGs. The official mapping determines scope.

## Recorded collection status

The earlier run downloaded all three TRs in the mapping. The versions and FTP notes below are dated observations. Use the download verification records to determine current versions. The recorded versions come from ZIPs in `data/corpus/tsg/RAN/formal/TR/RAN5/source/{TR}/`, and subjects come from the downloaded documents’ covers and bodies.

| TR | Downloaded edition | Subject | Notes |
|----|--------|------|------|
| 38.903 | j20 | Deriving test tolerances and measurement uncertainty for UE conformance tests | FTP showed j40 and an `_attachments.zip`. |
| 38.905 | j30 | Deriving test points for UE transmission and reception conformance tests | FTP showed k01 and an `_attachments.zip`. |
| 38.918 | i40 | Study of full-stack UE testing for network slicing | |

## Commands

```bash
# Update the full mapped set
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN5

# Compare local and latest FTP editions without downloading
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN5 --dry-run
```

See the [shared latest-TR collection procedure](../../../../build/phase-0/README.md#tr-download) for edition selection, source verification, replacement and retention of older versions, absence criteria, and how `--dry-run` records listings and selected editions.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN5/source/
├── 38.903/
├── 38.905/
└── 38.918/
```

Use the download verification records to confirm ZIPs and extracted files in each directory. The table lists versions held at the time.

The later parsers (Phases 5 and 11) read copies under `ontology/input/tsg/RAN/formal/TR/RAN5/` instead of the download directory. On initial setup, `p0.prepare.tr` runs `prepare_inputs.py --kind tr --wg RAN5` to verify the official download records and latest flat source documents, convert legacy DOC files if needed, and stage the inputs. Check `logs/common/bootstrap/inputs/tr-RAN5.json` for input and output hashes and missing-item status (see the [input preparation guide](../../../../../reference/ontology/input/README.md)). Phase 9’s `02_parse_release_chunks.py` reads the `Rel-N/` subdirectories.

## Troubleshooting

### Issue: A TR number cannot identify its WG

- **Context**: Unlike TS, where a range can suggest the WG (for example, 38.5xx suggests RAN5), adjacent TRs commonly belong to different WGs.
- **Action**: Use the JSON mapping derived from the official 3GPP `Responsible Primary` field.
- **Verification**: Check WG ownership in the official database instead of inferring it from the number.

### Scope of the three TRs

- **Counting rule**: The number three reflects the official WG-to-specification mapping when the run was performed.
- **Verification**: Cross-check coverage using the JSON mapping and download verification records. Consider TS and CR records from the same time when interpreting the WG’s overall work.
