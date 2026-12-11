# Phase 0, Step 7 — Download RAN4 technical reports (TR)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step7_tr-download.md)

## Objective

Download the latest edition of each RAN4 technical report from 3GPP FTP. To collect Release-specific editions, use `download_ts_releases.py --doc-type TR` (the downloader shared with Step 3). It stores them separately under `Rel-N/` in the same document directory.

## Source

**WG-to-specification mapping**: `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**Ownership rule**: Use the `Responsible Primary` field in the 3GPP `List_of_Specifications`. TR numbers alone do not identify the responsible WG, and even adjacent numbers can belong to different groups. The official mapping determines scope.

## Recorded collection status

An earlier run counted these ZIPs under `data/corpus/tsg/RAN/formal/TR/RAN4/source/{TR}/`.

| Item | Value |
|------|-----|
| Total TRs | 101 |
| Downloaded TRs | 100 |
| TRs not downloaded | 38.818 (previously recorded as unpublished, see Troubleshooting) |
| TRs released only as `.doc` | 38.819, 38.826, and 38.873 |
| TRs with newer editions on FTP | Ten: 38.719-03-01, 38.741, 38.761, 38.763, 38.768, 38.774, 38.803, 38.863, 38.870, and 38.908 |
| Band-combination TRs | 20 (38.716 through 38.719 series) |
| General TRs | 81 |

## Composition

### Band-combination TRs (20)

The 38.716 through 38.719 series mainly contains tables and specifications for RF band combinations.

### General TRs (81)

Studies and test reports cover RF performance, EMC, and conformance.

## Commands

```bash
# Update the full mapped set
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN4

# Compare local and latest FTP editions without downloading
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN4 --dry-run
```

See the [shared latest-TR collection procedure](../../../../build/phase-0/README.md#tr-download) for edition selection, source verification, replacement and retention of older versions, absence criteria, and how `--dry-run` records listings and selected editions.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN4/source/
├── 38.716-xx/          # Band-combination TRs
├── 38.717-xx/
├── 38.718-xx/
├── 38.719-xx/
├── 38.803/             # General TRs
├── 38.810/
...
└── (100 folders in total)
```

Use the download verification records to confirm ZIPs and extracted `.docx` or `.doc` files within each folder.

The later parsers (Phase 5, `01_parse_tr_chunks.py` in Phase 9, and Phase 11) read copies under `ontology/input/tsg/RAN/formal/TR/RAN4/` instead of the download directory. On initial setup, `p0.prepare.tr` runs `prepare_inputs.py --kind tr --wg RAN4` to verify the official download records and latest flat source documents, convert legacy DOC files if needed, and stage the inputs. Check `logs/common/bootstrap/inputs/tr-RAN4.json` for input and output hashes and missing-item status (see the [input preparation guide](../../../../../reference/ontology/input/README.md)). TRs published only as `.doc` have a converted `.docx` in the staged copy. Phase 9’s `02_parse_release_chunks.py` reads the `Rel-N/` subdirectories.

## Troubleshooting

### Issue: A TR number cannot identify its WG

- **Context**: TR numbers alone do not identify the responsible WG, and even adjacent numbers can belong to different groups.
- **Action**: Use the JSON mapping derived from the official 3GPP `Responsible Primary` field.
- **Verification**: Check WG ownership in the official database instead of inferring it from the number.

### Issue: Many band-combination TRs (20)

- **Context**: RAN4 manages the 38.716 through 38.719 series for RF band combinations.
- **Structure**: These are mostly tables and combination data and are structured differently from the other TRs.
- **Current behavior**: The Phase 5 parser `phase-5/tr-parser/01_parse_tr_docs.py` tracks these 20 as a separate living-TR group.

### Issue: Historical unpublished status for TR 38.818

- **Earlier observation**: FTP returned 403 for 38.818, which was registered in `wg_spec_mapping.json`. The earlier collection noted v4.0.0 in the Portal and recorded the document as unpublished.
- **Earlier handling**: Kept the entry in the JSON with its unpublished status and planned to collect it with `update_tr.py` once published.
- **Current decision rule**: An access error like 403 cannot establish absence on its own. `update_tr.py` requires evidence of absence from a successful listing of the official parent archive. Failed access or listing requests count as failures (see the [shared guide](../../../../build/phase-0/README.md#tr-download)). The earlier observation does not measure current publication status.
- **Verification**: Check specification registration independently of the presence of the source archive, and record evidence and scope with the decision.
