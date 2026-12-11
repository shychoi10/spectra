# Phase 0, Step 2. Download RAN2 Change Requests

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step2_change-requests-download.md)

## Objective

Collect CR lists for RAN2 Technical Specifications from the 3GPP Portal, then download the TSG TDoc ZIPs containing those CRs from the 3GPP archive.

## Two stages

### Step 2-1. Collect the CR list

**Source.** 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`).

**Selection.** Search one specification and one release at a time. Collect only CRs approved at the TSG level.

**Run**

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN2
```

This crawler is the canonical producer of the RAN CR list. `data/inventory/RAN/portal_data_all_ran.json` is historical output from an earlier crawler and is no longer updated. See [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md), Section 1, for completeness checks, `--accept-first-seed` when there is no existing CSV, and `--accept-removed` to accept removals.

### Step 2-2. Download TSG TDocs

For each TSG TDoc in `cr_list.csv`, resolve the 3GPP archive URL from the Portal download page and fetch it with aria2c.

**Run**

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/04_verify_downloads.py
```

See the [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md) for what each stage does and when it stops.


## Recorded download results

The following counts came from a previous run at `data/corpus/tsg/RAN/formal/change-requests/RAN2/source/`.

| Release | Rows in `cr_list.csv` | Unique TSG TDocs | ZIPs in `TSG/` | ZIPs outside the list |
|---------|-----------------------|------------------|-----------------|-----------------------|
| Rel-15 | 1,055 | 135 | 161 | 26 |
| Rel-16 | 1,103 | 205 | 242 | 37 |
| Rel-17 | 1,085 | 193 | 221 | 28 |
| Rel-18 | 964 | 196 | 212 | 16 |
| Rel-19 | 270 | 68 | 86 | 18 |
| Rel-20 | 5 | 0 | 0 | 0 |

All referenced TSG TDocs were present in that check. Use the verification command above to check current files. The Rel-20 folder and `wg_docs/` came from another workflow. See the shared procedure's data locations.

**125 ZIPs outside the lists.** Their TSG TDocs do not appear in any release's `cr_list.csv`. This workflow did not download them, but all appear in the older Portal output at `data/inventory/RAN/portal_data_all_ran.json`. In that output, 57 ZIPs contain at least one approved CR, while 68 contain none, for example because the CR was revised, withdrawn, not pursued, or postponed. Step 4 extracts all ZIPs in `TSG/` regardless of list membership.

## Specifications in scope

Fourteen TS documents from `RAN2.TS` in `data/inventory/RAN/wg_spec_mapping.json`.

```
37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321,
38.322, 38.323, 38.331, 38.340, 38.351, 38.355, 38.391
```

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN2/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 1,055 rows
│   └── TSG/                    # 161 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 1,103 rows
│   └── TSG/                    # 242 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

ZIPs with identical content share an inode through hard links. In the recorded scope, 922 ZIP paths used 720 inodes. Script 03 unlinks the target path before downloading so that replacing one name does not replace content under other names.

## Scripts

| Script | Path | Purpose |
|--------|------|---------|
| Shared CR crawler | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN2` | Collect records by specification |
| Resolve archive URLs | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/02_generate_download_list.py` | Resolve Portal links to archive URLs, with three seconds between requests |
| Download with aria2c | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/03_download_with_aria2c.py` | Check the CRC of downloaded ZIPs |
| Verify downloads | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/04_verify_downloads.py` | Check that each listed TSG TDoc exists |

## Troubleshooting

### A work-item crawler missed CRs

- **Symptom.** Rel-16 through Rel-19 CSV files had unexpectedly few rows. Rel-16, for example, had just 44.
- **Cause.** The earlier work-item crawler collected only CRs associated with each queried work item.
- **Resolution.** Recollect all releases by specification using `crawl_by_spec.py --wg RAN2`.
- **Result.** The Rel-16 count recovered from 44 to 1,099.

### Eight 37.324 CRs missing from the CSV

- **Symptom.** A CR database comparison found eight fewer RAN2 rows in the CSV.
- **Cause.** The crawl omitted 37.324 even though it was in the mapping JSON.
- **Resolution.** Add eight approved 37.324 CRs from the CR database. The list then contained eight 37.324 rows.
- **Practice.** Compare post-crawl totals against the CR database.
