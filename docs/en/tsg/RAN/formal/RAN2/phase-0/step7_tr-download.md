# Phase 0, Step 7. Download RAN2 Technical Reports

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step7_tr-download.md)

## Objective

Download the latest edition of each RAN2 Technical Report (TR) from the 3GPP archive. When a TR needs an edition for each release, use `download_ts_releases.py --doc-type TR`. This is the same downloader as Step 3. It puts each edition in its own `Rel-N/` directory under the corresponding TR.

## Sources

**WG-to-specification mapping.** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**WG assignment.** Use `Responsible Primary` in the 3GPP `List_of_Specifications`. TR numbers do not encode WG membership, so the official mapping determines scope.


## Recorded download results

All eight TRs in the mapping were downloaded. The table records ZIPs present at that time in `data/corpus/tsg/RAN/formal/TR/RAN2/source/{TR}/`.

| TR | Downloaded edition | Notes |
|----|--------------------|-------|
| 38.744 | j01 | |
| 38.804 | e00 | Distributed only as `.doc` |
| 38.822 | j00 | Archive offered j10 |
| 38.825 | g00 | |
| 38.832 | h00 | |
| 38.835 | i01 | |
| 38.836 | h00 | |
| 38.874 | g00 | Distributed only as `.doc` |

## Run the downloader

```bash
# Update all TRs in the RAN2 mapping
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN2

# Compare available editions with local editions without downloading them
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN2 --dry-run
```

The [shared procedure for the latest TR editions](../../../../build/phase-0/README.md#tr-download) explains selection, verification, replacement and retention of older editions, how absence is recorded, and what `--dry-run` records.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN2/source/
├── 38.744/
├── ...
└── 38.874/
```

Check the download verification output for the ZIP and the extracted `.docx` or `.doc` in each directory.

Downstream parsers in Phase 5, Phase 9's `01_parse_tr_chunks.py`, and Phase 11 read the prepared copy under `ontology/input/tsg/RAN/formal/TR/RAN2/`, not this download directory. The first build runs `prepare_inputs.py --kind tr --wg RAN2` during `p0.prepare.tr`. It verifies the official download record and latest document in the top-level TR directory, converts DOC files where needed, and prepares the copy.

Refer to `logs/common/bootstrap/inputs/tr-RAN2.json` for input and output hashes and records of missing or absent files. See the [input preparation guide](../../../../../reference/ontology/input/README.md). TRs distributed only as `.doc` have a converted `.docx` in the prepared copy.

## Troubleshooting

### Identify a TR's working group

- **Background.** A TR's number does not establish its WG.
- **Resolution.** Use the JSON mapping based on 3GPP's official `Responsible Primary` field.
- **Practice.** Use that mapping instead of inferring membership from the number.
