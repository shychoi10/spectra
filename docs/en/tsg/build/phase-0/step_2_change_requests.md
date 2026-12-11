# Step 2: Change request collection

**English** · [한국어](../../../../tsg/build/phase-0/step_2_change_requests.md)

Find Change Requests (CRs) for specifications assigned to RAN1–RAN5 in the 3GPP Portal, then download the TSG TDoc ZIPs that contain them. This page covers steps common to the five WGs. Individual guides list their specifications, collection results, and troubleshooting.

- [RAN1](../../RAN/formal/RAN1/phase-0/step2_change-requests-download.md) · [RAN2](../../RAN/formal/RAN2/phase-0/step2_change-requests-download.md) · [RAN3](../../RAN/formal/RAN3/phase-0/step2_change-requests-download.md) · [RAN4](../../RAN/formal/RAN4/phase-0/step2_change-requests-download.md) · [RAN5](../../RAN/formal/RAN5/phase-0/step2_change-requests-download.md)

## Workflow

| Order | Script | Purpose | On failure |
|------|---------|--------|---------|
| 1 | `scripts/common/bootstrap/prepare_inputs.py --kind cr --wg {WG} --accept-verified-first-seed` | Collects and validates release-specific `cr_list.csv` with the common crawler. | Preserves the release's CSV and exits 1 on inconsistent per-specification totals, keys or releases, a difference between the two initial collections, or missing existing keys. |
| 2 | `scripts/tsg/RAN/formal/{WG}/phase-0/change-requests/02_generate_download_list.py` | Resolves a URL for each TSG TDoc and writes the aria2c input list. | Exits 1 if any TDoc URL cannot be resolved. |
| 3 | `.../change-requests/03_download_with_aria2c.py` | Downloads and checks the ZIPs in the input list. | Exits 1 on download corruption as described below. |
| 4 | `.../change-requests/04_verify_downloads.py` | Checks the presence of each listed TSG TDoc. | Exits 1 if any is missing. |

The build graph in `scripts/common/bootstrap/stages.yaml` runs `p0.cr.crawl`, `p0.cr.download_list`, `p0.cr.download`, then `p0.cr.verify`.

## 1. CR lists in bootstrap and manual runs

The installer's `p0.cr.crawl` invokes `prepare_inputs.py`, which calls the collection and writing functions in `crawl_by_spec.py`. Use this path to create the first input on a new PC.

```bash
python3 scripts/common/bootstrap/prepare_inputs.py \
  --kind cr --wg RAN1 --accept-verified-first-seed
```

Reducing the meeting folder selection does not constrain this crawler's CR scope. It uses all mapped TS documents for the chosen WG and the releases below. Meeting filters are not passed to the CR search.

- **Specifications.** WG-specific TS lists in `data/inventory/RAN/wg_spec_mapping.json`.
- **Releases.** Rel-N for N ≥ 15 with no upper limit. The default reads the official Portal's Target Release display labels and search codes, unions them with `Rel-N` directories in the existing source slot, and collects in order. The Rel-15–19 table in code checks for conflicts with known values. It is not an upper limit. New codes come from the current widget, not from arithmetic on the release number. A release present only in an old directory without a verified official code fails.
- **Search conditions.** One specification, one release, and `tsgstatus=2` for TSG-approved CRs.
- **Output.** `data/corpus/tsg/RAN/formal/change-requests/{WG}/source/{Release}/metadata/cr_list.csv`.

Search by specification because work-item search returns only CRs under that work item. Wait three seconds before requesting a CR search page. If the same page repeats, compare the declared total with the received rows to determine completeness. If widget labels, search codes, or known codes conflict or the widget changes structure, investigate before retrying.

The parser takes the largest Portal table and reads rows with 20 cells. For an all-empty result, bootstrap also checks the search conditions and declared total in the HTTP 200 response, as described below under empty-release verification.

This crawler is the one that produces the RAN CR lists. `data/inventory/RAN/portal_data_all_ran.json` is a historical output of `scripts/common/corpus-collection/src/scripts/change-requests/01_crawl_portal_ran.py` and is no longer updated.

**Completeness checks.** Even with HTTP 200, any of the following fails the specification collection and prevents writing the release's `cr_list.csv`.

- The response contains no table, such as an error page.
- A row marked `rgRow` or `rgAltRow` does not have 20 cells or has a blank specification number, indicating a layout change.
- Data rows arrived but the declared total (`N items in M pages`) could not be read, or totals differed across pages.
- The raw row count is below the declared total (truncation), or the distinct CR count exceeds the total (an invalid total). The Portal total counts all returned rows, including duplicate CR rows.

For a specification with no rows, an explicit total of zero is a confirmed empty result. A missing or unreadable total, or a positive total with no rows, is unconfirmed and prevents writes for that release. If a previously populated specification now shows confirmed zero, key-loss protection still prevents deletion from the existing CSV. Per-specification outcomes are printed and stored in `LAST_SPEC_STATUS` as `complete`, `confirmed_empty`, `unconfirmed_empty`, or `failed`.

**First bootstrap write.** `--accept-verified-first-seed` verifies totals across all mapped specifications and validates CR keys, membership, and releases. It then reruns the initial collection independently. Matching content and per-specification outcomes allow the existing writer to replace the CSV atomically. If any previous CR key (specification, CR number, revision) is missing, the key-loss check withholds the write. This path never automatically approves removed keys.

**Empty-release verification.** For a default bootstrap run with a confirmed current official release code and no results, collect explicit zero markers across the mapping twice. In each round, the same Portal client reads genuine approved CRs from a past release as a positive control. Compare response search parameters, CR table columns, HTTP status and URL, and source SHA. Matching rounds produce a header-only CSV. This procedure does not delete keys from an existing nonempty CSV. Widget evidence, CR response evidence, and comparison results are retained here.

- `logs/common/bootstrap/inputs/portal-releases/` — official widget HTML and verified search codes
- `logs/common/bootstrap/inputs/cr-http/` — original search responses and HTTP records
- `logs/common/bootstrap/inputs/cr-{WG}-{Release}.json` — collection rounds, specification outcomes, and CSV handoff

**Direct crawler runs.** The manual CLI has separate options. `--releases Rel-18 Rel-19` skips widget discovery. For releases outside the code table, also pass `--release-code Rel-N=숫자코드` with a numeric code verified in the official Portal. Use `--accept-first-seed` for the first CSV and `--accept-removed <키 CSV>` to allow only verified removals, with columns `spec_number`, `cr_number`, and `revision`. Manual runs still protect against an all-zero result. `--dry-run` makes real CR search requests and records HTTP evidence but does not write the CSV. This differs from a preview without network requests.

## 2. Resolve FTP addresses (`02_generate_download_list.py`)

For each distinct `tsg_tdoc` in `cr_list.csv`, open the Portal download page at `DownloadTDoc.aspx?contributionUid={TDoc}` and read the FTP address from `window.location.href='https://www.3gpp.org/ftp/...'`. Do not guess the meeting number.

All five WGs' `02_generate_download_list.py` and `04_verify_downloads.py` call [`cr_download_lists.py`](../../../../../scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py). The existing WG entry points still work. Specify the WG when running the shared tool directly.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py list --wg RAN2
python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py verify --wg RAN2
```

The tool sends one Portal request at a time and leaves at least three seconds between request starts, including release changes and retries. A resolved TSG TDoc URL can be reused across releases during the same run. Failed lookups are retried. The in-memory URL cache is discarded when the run ends. Allow time for this pacing when resolving thousands of new links. See the [Phase 0 README](README.md) on empty Portal responses.

Output is `logs/tsg/RAN/formal/{WG}/phase-0/change-requests/aria2c_input_tsg.txt`.

```
{FTP address from the Portal page}
  dir=data/corpus/tsg/RAN/formal/change-requests/{WG}/source/{Release}/TSG
  out={TSG TDoc}.zip
```

If a TSG TDoc occurs in several releases, each release gets an entry and downloads a separate copy into its own `TSG/` directory.

Before HTTP lookups, validate all required CSV columns and TDoc ID formats. On a format error or zero lookup results, replace the input with an empty list and exit 1. If only some URLs are verified, save those entries and exit 1. Replacement from a temporary file prevents a failed write from leaving a truncated input.

## 3. Download (`03_download_with_aria2c.py`)

Filter the input entries first. Skip existing valid ZIPs without `.aria2` control files. Remove partial and corrupt files and download from the beginning so that a new version published under the same name cannot be appended to the start of an older one.

Main aria2c options are shown below.

| Option | Value |
|------|----|
| `--max-concurrent-downloads` | 20 |
| `--max-connection-per-server` | 16 |
| `--split` / `--min-split-size` | 5 / 1M |
| `--continue` | false |
| `--max-tries` / `--retry-wait` | 5 / 3 seconds |
| `--timeout` / `--connect-timeout` | 60 / 30 seconds |

Check CRCs for downloaded ZIPs, using `7z t` as a second check after a Python `zipfile` failure. Fetch a corrupt ZIP once more with a single connection. If the new copy is valid, replace the old one. If the new copy remains corrupt and is byte-identical to the first, report upstream corruption as a warning. In other cases, remove the bad file and exit 1.

Log path is `logs/tsg/RAN/formal/{WG}/phase-0/change-requests/aria2c_download_tsg.log`.

## 4. Verify (`04_verify_downloads.py`)

For each release and distinct `tsg_tdoc` in `cr_list.csv`, check for `TSG/{tsg_tdoc}.zip`. Count missing files and leftover `.aria2` controls as gaps. Report each missing TDoc with its associated specifications and CR numbers. Exit 1 if any TDoc or release's `cr_list.csv` is missing. Rerun steps 2 and 3 to download missing items while retaining valid files.

This verifier checks file presence and download completion. Archive format and CRC are checked during download. Regression tests use temporary CSVs and mock HTTP responses to cover WG and release paths, duplicate lookup avoidance, request pacing, partial failures, and failed file replacement.

```bash
python3 -B scripts/tsg/RAN/formal/common/phase-0/test_cr_download_lists.py
```

## Data layout

```
data/corpus/tsg/RAN/formal/change-requests/{WG}/
├── source/
│   └── {Release}/
│       ├── metadata/cr_list.csv    # output of step 1
│       └── TSG/{TSG TDoc}.zip      # output of step 3
└── derived/                        # extracted CRs (Step 4)
```

`TSG/` can include ZIPs outside `cr_list.csv`. An older collector used a broader CR list that included CRs not approved by TSG, such as revised, withdrawn, and not pursued requests. The WG pages record their counts. Step 4 extracts all ZIPs under `TSG/` without filtering on the CSV.

An existing checkout can still contain `source/{Release}/wg_docs/` with WG TDoc ZIPs from a separate collector. This guide's download path uses `metadata/cr_list.csv` and `TSG/`. New releases such as Rel-20 and Rel-21 are included by default when validated in the official widget. Check the current run's CSV and source verification records for completeness, rather than assuming that a leftover directory proves it.

## Next step

Unpack the downloaded ZIPs in [Step 4: Data extraction](step_4_extraction.md).

## References

- 3GPP Portal CR search — https://portal.3gpp.org/ChangeRequests.aspx
- 3GPP FTP — https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/
- aria2c — https://aria2.github.io/
