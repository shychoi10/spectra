# Phase 0, Step 2: Download RAN3 change requests

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step2_change-requests-download.md)

## Objective

Collect the CR lists for RAN3 specifications from the 3GPP Portal, and download TSG TDoc ZIPs containing those CRs from the FTP archive.

## Two-stage workflow

### Step 2-1: Collect CR lists

**Source:** 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`).
**Method:** Search one specification and release at a time, restricted to TSG-approved CRs.

**Command**

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN3
```

This is the single crawler that writes the RAN CR lists. `data/inventory/RAN/portal_data_all_ran.json` is a legacy collector output and is no longer updated. The [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md) explains completeness checks and the `--accept-first-seed` and `--accept-removed` options in its CR list section.

### Step 2-2: Download TSG TDocs

For each TSG TDoc in `cr_list.csv`, resolve its FTP address from the Portal download page, then use aria2c to fetch it.

**Commands**

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/04_verify_downloads.py
```

See the [shared Step 2 procedure](../../../../build/phase-0/step_2_change_requests.md) for each stage's behavior and failure criteria.

## Historical collection record

The following counts were recorded for `data/corpus/tsg/RAN/formal/change-requests/RAN3/source/`.

| Release | `cr_list.csv` rows | Distinct TSG TDocs | ZIPs in `TSG/` | ZIPs outside the list |
|---------|-----------------|--------------|-----------|------------------------|
| Rel-15 | 511 | 79 | 91 | 12 |
| Rel-16 | 639 | 179 | 208 | 29 |
| Rel-17 | 585 | 165 | 184 | 19 |
| Rel-18 | 508 | 136 | 143 | 7 |
| Rel-19 | 199 | 45 | 56 | 11 |
| Rel-20 | 93 | 0 | 0 | 0 |

All TSG TDocs referenced by the list were present at that time. Run the verification command above to check current files. This workflow did not produce the observed Rel-20 directory or `wg_docs/`. See the shared procedure's data layout section.

**78 ZIPs were outside the current lists.** These TSG TDocs occurred in no release's `cr_list.csv`. They were outside this workflow's downloads, but all appeared in the earlier Portal output `data/inventory/RAN/portal_data_all_ran.json`. In that output, 37 included at least one approved CR and 41 had no approved CRs, with statuses such as revised, withdrawn, not pursued, or postponed. Step 4 extracts every ZIP in `TSG/` without filtering by the lists.

## Target specifications

The 24 entries in `RAN3.TS` in `data/inventory/RAN/wg_spec_mapping.json` are as follows.

```
38.401, 38.410, 38.411, 38.412, 38.413, 38.414, 38.415,
38.420, 38.421, 38.422, 38.423, 38.424, 38.425, 38.455,
38.460, 38.461, 38.462, 38.463, 38.470, 38.471, 38.472,
38.473, 38.474, 38.475
```

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN3/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 511 rows
│   └── TSG/                    # 91 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 639 rows
│   └── TSG/                    # 208 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

Byte-identical ZIPs can share a file via hard links. At the time of measurement, 682 ZIP paths used 539 inodes. Step 03 breaks sharing at the write path before downloading so replacing one name leaves other names unchanged.

## Scripts

| Script | Path | Notes |
|---------|------|------|
| Shared CR crawler | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN3` | Searches by specification. |
| FTP URL resolution | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/02_generate_download_list.py` | Resolves Portal links to FTP at three-second intervals. |
| aria2c downloader | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/03_download_with_aria2c.py` | Checks CRCs of downloaded ZIPs. |
| Download verifier | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/04_verify_downloads.py` | Checks that all listed TSG TDocs exist. |
