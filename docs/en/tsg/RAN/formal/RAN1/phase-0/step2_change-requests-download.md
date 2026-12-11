# Phase 0, Step 2. Download RAN1 Change Requests

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step2_change-requests-download.md)

## Objective

Collect CR lists for RAN1 Technical Specifications from the 3GPP Portal, then download the TSG TDoc ZIPs containing those CRs from the 3GPP archive.

## Two stages

### Step 2-1. Collect the CR list

**Source.** 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`).

**Selection.** Search one specification and one release at a time. Collect only CRs approved at the TSG level.

**Run**

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN1
```

This crawler is the canonical producer of the RAN CR list. `data/inventory/RAN/portal_data_all_ran.json` is historical output from an earlier crawler and is no longer updated. See [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md), Section 1, for completeness checks, `--accept-first-seed` when there is no existing CSV, and `--accept-removed` to accept removals.

### Step 2-2. Download TSG TDocs

For each TSG TDoc in `cr_list.csv`, resolve the 3GPP archive URL from the Portal download page and fetch it with aria2c.

**Run**

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/04_verify_downloads.py
```

See the [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md) for what each stage does and when it stops.


## WG TDocs and TSG TDocs

- **WG TDoc.** A draft CR submitted to a RAN1 meeting, for example `R1-2414467`. Find it in the meeting's `Docs/` directory under WG1_RL1.
- **TSG TDoc.** A CR package submitted to a RAN plenary, for example `RP-243396`. Find it under `TSGR_{N}/Docs/` in TSG_RAN. One TDoc can contain several CRs.

This step downloads TSG TDocs only. The crawler lists only CRs approved at the TSG level, so each TDoc named in its list contains an approved CR. The WG TDoc for the same CR is part of the meeting materials in Step 1.

## Specifications in scope

Eight TS documents from `RAN1.TS` in `data/inventory/RAN/wg_spec_mapping.json`.

```
38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291
```

## Recorded download results

These counts come from a comparison of `data/corpus/tsg/RAN/formal/change-requests/RAN1/source/` when this document was updated. Check the active CSV and verification output for later runs.

| Release | Rows in `cr_list.csv` | Unique TSG TDocs | ZIPs in `TSG/` | ZIPs outside the list |
|---------|-----------------------|------------------|-----------------|-----------------------|
| Rel-15 | 212 | 42 | 57 | 15 |
| Rel-16 | 550 | 183 | 194 | 11 |
| Rel-17 | 576 | 209 | 219 | 10 |
| Rel-18 | 463 | 150 | 157 | 7 |
| Rel-19 | 166 | 56 | 81 | 25 |
| Rel-20 | 3 | 1 | 1 | 0 |

All referenced TSG TDocs were present in that check. The Rel-20 folder and `wg_docs/` came from another workflow. See the shared procedure's data locations.

**68 ZIPs outside the lists.** Their TSG TDocs do not appear in any release's `cr_list.csv`. This workflow did not download them, but all appear in the older Portal output at `data/inventory/RAN/portal_data_all_ran.json`. Its status counts are 39 approved, 21 revised, 3 withdrawn, 3 reissued, 1 not pursued, and 1 blank. For example, `Rel-15/TSG/RP-181642.zip` contains 38.213 CR 0004, which has a blank TSG status and is absent from the current list. Step 4 extracts all ZIPs in `TSG/`, regardless of list membership.

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 212 rows
│   └── TSG/                    # 57 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 550 rows
│   └── TSG/                    # 194 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

ZIPs with identical content share an inode through hard links. The 709 ZIP paths used 584 inodes. Script 03 unlinks the target path before downloading so that replacing one name does not replace content under other names.

## Scripts

| Script | Path | Purpose |
|--------|------|---------|
| Shared CR crawler | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN1` | Collect records by specification |
| Resolve archive URLs | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/02_generate_download_list.py` | Resolve Portal links to archive URLs, with three seconds between requests |
| Download with aria2c | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/03_download_with_aria2c.py` | Check the CRC of downloaded ZIPs |
| Verify downloads | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/04_verify_downloads.py` | Check that each listed TSG TDoc exists |
| Extract ZIPs | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py` | Step 4 |

## Troubleshooting

### Extracted folders mixed into the original TSG directory

- **Symptom.** `source/Rel-*/TSG/` contained ZIPs alongside 115 extracted directories.
- **Cause.** An early build extracted ZIPs directly into the original directory.
- **Resolution.** After confirming the same content in `derived/`, the old run removed those 115 directories from `source/`.
- **Practice.** Keep downloaded files in `source/` and extract to `derived/`.

### 105 TSG ZIPs missing

- **Symptom.** The CSV listed 105 TSG TDocs that had not been downloaded.
- **Cause.** The follow-up download for RAN2 through RAN5 omitted RAN1.
- **Resolution.** Run scripts 02 and 03 again.
- **Practice.** When running the same operation across all five WGs, verify each one with script 04.
