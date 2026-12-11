# Phase 0, Step 7: Download RAN3 technical reports

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step7_tr-download.md)

## Objective

Download one latest version of each RAN3 TR from 3GPP FTP. If a TR also needs versions by release, Step 3's `download_ts_releases.py --doc-type TR` places those copies in separate `Rel-N/` subdirectories.

## Source

**WG mapping:** `data/inventory/RAN/wg_spec_mapping.json`, based on the official 3GPP database.

**Assignment rule:** Use `Responsible Primary` in the 3GPP `List_of_Specifications`. TR numbering does not determine WG ownership, so rely on the official mapping.

## Historical collection status

The previous run downloaded all 12 TRs in the mapping. The version codes below came from ZIPs then present under `data/corpus/tsg/RAN/formal/TR/RAN3/source/{TR}/`.

| TR | Downloaded version | Notes |
|----|--------|------|
| 38.743 | j00 | |
| 38.745 | 200 | `k00` present in FTP |
| 38.760-3 | 040 | `070` present in FTP. The ZIP contains separate body and cover `.docx` files. |
| 38.799 | j00 | |
| 38.801 | e00 | Published only as `.doc` |
| 38.806 | f00 | Published only as `.doc` |
| 38.816 | f00 | Published only as `.doc` |
| 38.821 | g20 | Published only as `.doc` |
| 38.823 | g00 | |
| 38.856 | g00 | |
| 38.879 | i00 | |
| 38.890 | h00 | |

## Commands

```bash
# Update the full mapping
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN3

# Compare local versions with the latest FTP versions without downloading
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN3 --dry-run
```

Use the [shared latest TR collection procedure](../../../../build/phase-0/README.md#tr-download) for version selection, verification, replacement and prior-version preservation, confirmed absence, and the records produced in `--dry-run`.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN3/source/
├── 38.743/
├── ...
└── 38.890/
```

Check each downloaded ZIP and extracted `.docx` or `.doc` in the download verification record.

Phase 5, Phase 9 `01_parse_tr_chunks.py`, and Phase 11 use copies under `ontology/input/tsg/RAN/formal/TR/RAN3/`, not this source folder. In an initial build, `p0.prepare.tr` invokes `prepare_inputs.py --kind tr --wg RAN3` to verify the official download record and latest flat copies, convert DOC inputs where needed, and prepare the inputs. Check the input and output SHA values plus missing and confirmed-absent states in `logs/common/bootstrap/inputs/tr-RAN3.json`. See the [input preparation guide](../../../../../reference/ontology/input/README.md). TRs distributed only as `.doc` have converted `.docx` counterparts on the input side.

## Troubleshooting

### TR numbers do not establish WG ownership

- **Context.** A TR's number range does not identify the responsible WG.
- **Example.** Consecutive numbers can belong to different WGs.
- **Resolution.** Rely on the mapping derived from the official `Responsible Primary` field.
- **Takeaway.** Confirm TR assignments with the official list.
