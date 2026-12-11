# Step 1: Meeting document collection

**English** · [한국어](../../../../tsg/build/phase-0/step_1_meetings.md)

Download `Docs/` (TDocs) and `Report/` (meeting reports) for RAN1–RAN5 meetings from the 3GPP FTP archive. This page covers procedures common to all five WGs. The individual WG guides cover meeting scope, folder naming rules, and troubleshooting.

For a first install, start with the [small build with pinned representative inputs](../../../common/process/internal_install_guide.md#51-verify-a-small-build-with-representative-data). For a work build with selected meetings, choose [TDoc text](../../../common/process/internal_install_guide.md#bounded-tdocs) or [decisions in final reports](../../../common/process/internal_install_guide.md#bounded-reports) and use the same scope for preview, preparation, and execution. To add a meeting to an existing bounded TDoc build, follow the [dedicated addition procedure](../../../common/process/internal_update_guide.md#14-add-meetings-to-a-bounded-meeting-tdoc-build). For full work builds, follow the [Phase 10 update procedure](../../../common/process/internal_update_guide.md#2-update-meeting-materials).

- [RAN1](../../RAN/formal/RAN1/phase-0/step1_meetings-download.md) · [RAN2](../../RAN/formal/RAN2/phase-0/step1_meetings-download.md) · [RAN3](../../RAN/formal/RAN3/phase-0/step1_meetings-download.md) · [RAN4](../../RAN/formal/RAN4/phase-0/step1_meetings-download.md) · [RAN5](../../RAN/formal/RAN5/phase-0/step1_meetings-download.md)

| WG | FTP path |
|----|----------|
| RAN1 | `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/` |
| RAN2 | `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/` |
| RAN3 | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| RAN4 | `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/` |
| RAN5 | `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/` |

`ftp_url()` in `scripts/common/common/axis.py` constructs the FTP path from the WG name.

## Workflow

| Order | Script or command | What it does | On failure |
|------|---------------|--------|---------|
| 1 | `scripts/tsg/RAN/formal/{WG}/phase-0/meetings/collect_urls.py` | Walks each meeting's `Docs/` and `Report/` recursively and writes the aria2c input list. | Exits 1 without writing the list if any required directory cannot be read or the scan yields no files. |
| 2 | `scripts/common/bootstrap/download_meetings.py` (`p0.meetings.download`) | Checks the list, source identity, HTTP length, archive integrity, and SHA. Publishes each file with a source hash and verification record. | Confirms the SHA of completed files and refetches only incomplete inputs. Records mismatches as failures. |
| 3 | `scripts/common/data-integrity/check_meeting_archive_crc.py` | Checks CRCs of downloaded ZIP-format files. | Exits 1 for corrupt or unreadable files. |
| 4 | `scripts/tsg/RAN/formal/{RAN4,RAN5}/phase-0/meetings/analyze_missing.py` | Counts missing files in the input list (RAN4 and RAN5 only). | Exits 1 if any file is missing. |

The build graph in `scripts/common/bootstrap/stages.yaml` runs `p0.meetings.urls` followed by `p0.meetings.download`. Run steps 3 and 4 separately when needed.

## 1. Collect URLs (`collect_urls.py`)

All five WG collectors use `meeting_urls.py`. After bootstrap has prepared the meeting list, you can run just the URL collection step from the repository root with an explicit WG.

```bash
python3 -B scripts/tsg/RAN/formal/common/phase-0/meeting_urls.py --wg RAN1
```

The existing WG-specific `collect_urls.py` paths call the same implementation. Both entry points use the prepared meeting list. Actual downloads happen in step 2 below.

- **Meetings.** The collector reads `data/corpus/tsg/RAN/formal/meetings/{WG}/source/meeting_list.txt`, prepared by bootstrap's `prepare_scope.py` from the WG, meeting numbers, and exact folder inclusions and exclusions. To add meetings later, use the bounded TDoc or full Phase 10 procedure linked above.
- **Folders.** Select `Docs/` and `Report/`. RAN4 uses `Reports/` at some meetings, so check all three.
- **Depth.** Descend up to five levels, including directories such as `Report/History/` and `Report/Archive/`. Greater depth counts as a failure.
- **Listing validation.** Compare the official page title, requested path, direct-child links, file and folder markers, and total entry count. External addresses, parent paths, and ambiguous listing structure fail validation.
- **Pacing.** Retry list requests up to three total attempts with two seconds between attempts. Wait 0.5 seconds after each folder scan and meeting.

Read the official parent listing first and enter only the listed material directories. The verified parent listing justifies skipping absent `Docs/`, `Report/`, or `Reports/` folders. In contrast, HTTP 403 or 404 from a listed directory or selected meeting is a failure. Withhold the URL input update rather than handing off a partial list as complete.

Output is `logs/tsg/RAN/formal/{WG}/phase-0/urls/urls_aria2.txt`.

```
{file URL}
  dir=data/corpus/tsg/RAN/formal/meetings/{WG}/source/{meeting}/{folder}[/{subfolder}]
  out={filename}
```

`dir=` is relative to the repository root. Since aria2c treats `#` in URLs as a fragment, encode URL `#` as `%23`.

The same directory holds `listing_manifest.json` and `listing-pages/`. The manifest records the meeting list and URL input hashes, and `listing-pages/` retains compressed HTML for verified official lists. The downloader uses these to confirm that the URL input exactly matches the full selected material listing. Source `%` and DEL characters are represented reversibly in local names, with mappings to remote names recorded.

## 2. Download (`p0.meetings.download`)

```bash
python3 -B scripts/common/bootstrap/download_meetings.py --wg RAN1
```

Run from the repository root after bootstrap has prepared the meeting scope and URL list. This example selects RAN1 with `--wg`. Use `--workers` to control concurrent files (default 20).

The downloader writes to a temporary file while receiving bytes. It requires HTTP 200, an official response URL, nonempty content, and archive integrity. If `Content-Length` is available, it must match the received size before publication. Normal ZIPs get a CRC check. RAR and 7z get `7z t`. It never appends partial bytes to a source file.

Source hashes are recorded in the `urls/downloads.json` summary and the per-file results in `urls/file-receipts/`. Reruns compare existing bytes against those records, reuse completed files, and request only incomplete inputs. An existing source without a record, a changed SHA, or a file missing despite a completion record causes exit 1. Check the exit code and the `complete` and `failures` fields in `downloads.json`.

## 3. Check CRCs (`check_meeting_archive_crc.py`)

Read all ZIP-format files (`zip`, `xlsx`, `docx`, `pptx`) in the meeting tree and check their CRCs. TDoc ZIPs are checked during extraction in Step 4 and are outside this scan. Re-download corrupt files in full. If the replacement has identical bytes, the upstream copy itself is corrupt. Use an argument such as `--wg RAN3` to limit inspection to one WG.

## 4. Find missing files (`analyze_missing.py`, RAN4 and RAN5)

For each entry in `urls_aria2.txt`, check for the file at `dir=` and `out=`. Missing files and residual `.aria2` control files count as gaps. Write gaps in the same format to `urls/urls_aria2_missing.txt`, replacing it with an empty file when none are missing. RAN1 through RAN3 do not have this script. To resume bootstrap downloads, retain the original URL list, hashes, and verification records and rerun the command in step 2.

## Upstream FTP issues observed during the initial collection

The following items remained unavailable after retries at the time of the investigation.

- RAN4 `TSGR4_92Bis/Report/History/` had one link concatenating two filenames without a separator (`R4-2211327...zipR4-2211328...zip`).
- RAN4 `TSGR4_117/Report/History/` listed 16 missing files from `R4-2509547_01.zip` through `R4-2509547_16.zip`.
- The server denied access to two RAN4 files.
- RAN5 `TSGR5_84_Ljubljana` and `TSGR5_85_Reno` had two status markers named `the_xlsx_list_is_not_up_to_date`, not documents.

## Data layout

```
data/corpus/tsg/RAN/formal/meetings/{WG}/
├── source/
│   ├── meeting_list.txt            # list read by step 1
│   └── {meeting}/
│       ├── Docs/                   # TDocs
│       └── Report/                 # reports, including subfolders
└── derived/                        # extracted documents (Step 4)
```

## Next step

Unpack the downloaded ZIPs in [Step 4: Data extraction](step_4_extraction.md).

## References

- 3GPP FTP — https://www.3gpp.org/ftp/tsg_ran/
- aria2c — https://aria2.github.io/
