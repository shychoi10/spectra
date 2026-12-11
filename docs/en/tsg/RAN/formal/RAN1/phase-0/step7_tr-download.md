# Phase 0, Step 7. Download RAN1 Technical Reports

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step7_tr-download.md)

## Objective

Download the latest edition of each RAN1 Technical Report (TR) from the 3GPP archive. When a TR needs an edition for each release, use `download_ts_releases.py --doc-type TR`. This is the same downloader as Step 3. It puts each edition in its own `Rel-N/` directory under the corresponding TR.

## Sources

**WG-to-specification mapping.** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**WG assignment.** Use `Responsible Primary` in the 3GPP `List_of_Specifications`. TR numbers do not encode WG membership, so the official mapping determines scope.


## Recorded download results

At the time of the documentation update, all 26 TRs in the mapping had been downloaded. The table describes ZIPs then stored under `data/corpus/tsg/RAN/formal/TR/RAN1/source/{TR}/`. “Archive offered” records a newer edition reported at the time by `update_tr.py --wg RAN1 --dry-run`. Check current downloaded and candidate editions in your own verification output.

| TR | Downloaded edition | Notes |
|----|--------------------|-------|
| 38.742 | 100 | Archive offered k00 |
| 38.760-1 | 010 | Archive offered 060 |
| 38.765 | 100 | Archive offered k00 |
| 38.769 | k00 | Main ZIP holds six section attachment ZIPs |
| 38.802 | e20 | |
| 38.808 | h00 | |
| 38.812 | g00 | |
| 38.824 | g00 | |
| 38.830 | h00 | |
| 38.838 | h00 | |
| 38.840 | g00 | |
| 38.843 | j00 | |
| 38.855 | g00 | |
| 38.857 | h00 | |
| 38.858 | i20 | |
| 38.859 | i10 | |
| 38.864 | i10 | |
| 38.865 | i00 | |
| 38.866 | g10 | |
| 38.867 | i00 | |
| 38.869 | i00 | |
| 38.875 | h00 | |
| 38.885 | g00 | |
| 38.889 | g00 | |
| 38.900 | f00 | |
| 38.901 | j30 | Archive offered j50 |

The `source/` directory also contained directories outside the mapping for 36.763, 36.776, 36.783, 36.912, 36.976, 37.885, and 37.985. They contained only `Rel-N/` subdirectories.

## Run the downloader

```bash
# Update all TRs in the RAN1 mapping
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN1

# Compare available editions with local editions without downloading them
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN1 --dry-run
```

The [shared procedure for the latest TR editions](../../../../build/phase-0/README.md#tr-download) explains selection, verification, replacement and retention of older editions, how absence is recorded, and what `--dry-run` records.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN1/source/
├── 38.742/
├── ...
└── 38.901/
```

Each directory holds the ZIP of the downloaded edition. At the time of measurement, four directories also contained extracted files: 38.742, 38.765, 38.769, and 38.901. The downloader extracts new editions when it fetches them.

Downstream parsers in Phase 5, Phase 9's `01_parse_tr_chunks.py`, and Phase 11 read the prepared copy under `ontology/input/tsg/RAN/formal/TR/RAN1/`, not this download directory. The first build runs `prepare_inputs.py --kind tr --wg RAN1` during `p0.prepare.tr`. It verifies the official download record and latest document in the top-level TR directory, converts DOC files where needed, and prepares the copy.

Refer to `logs/common/bootstrap/inputs/tr-RAN1.json` for input and output hashes and records of missing or absent files. See the [input preparation guide](../../../../../reference/ontology/input/README.md). Phase 9's `02_parse_release_chunks.py` reads the `Rel-N/` subdirectories under the prepared TR input.

## Troubleshooting

### A TR ZIP also contains a TDoc contribution

- **Symptom.** The 38.769 input directory contained the contribution `R1-2601731.docx` in place of the main text, yielding only one vector point.
- **Cause.** `sorted(glob("*.docx"))[-1]` picked the last name in alphabetical order. The TDoc name sorted after the main document.
- **Resolution.** Identify the main document by its specification number pattern, such as `38769-*.docx`.
- **Practice.** TR ZIPs can contain contributions in addition to the main report. The 38.760-1 input directory also has `R1-2601174_TR update.docx` alongside its main `_cl` and `_rm` files.

### Identify a TR's working group

- **Background.** A TR's number does not establish its WG.
- **Resolution.** Use the JSON mapping based on 3GPP's official `Responsible Primary` field.
- **Practice.** Use that mapping instead of inferring membership from the number.
