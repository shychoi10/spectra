# Phase 0, Step 1 — Download RAN5 meetings from 3GPP FTP

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step1_meetings-download.md)

## Objective

Download original files for RAN5 meetings from the 3GPP FTP server.

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/`

**Structure**:
```
TSGR5__{N}_{City}/
├── Docs/           # TDoc files (download)
├── Report/         # Meeting Report (download)
└── (others)        # Agenda, invitation, and other files (skip)
```

**RAN5 FTP folder naming**:
- FTP folders use `TSGR5__{N}_{City}` and include the city name.
- Meetings from #100 onward use two underscores (`TSGR5__110_Gothenburg`). Meetings up to #99 use one (`TSGR5_76_Berlin`).
- Electronic meetings use the `_Electronic` suffix (11 folders).
- An example TDoc number from the downloaded files is the six-digit form `R5-NNNNNN`. Check identity against the official roster.

## Target

**Meeting range**: TSGR5_76_Berlin through TSGR5__110_Gothenburg
- Rel-15 NR work item starts at RAN5#76.
- Earlier meetings: None.
- **Recorded scope**: 35 meetings.

**Download folders**: `Docs/` and `Report/` only

## How the recorded collection was assembled

The scope of Phase 0 comes from `meeting_list.txt`. The collector uses exact FTP folder names from the list. For meetings held after the last listed meeting, the Phase 10 downloader `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/01_download_meeting.py` uses the same `source/` directory.

Of the 35 listed meetings, all except #110 were transferred from an earlier remote download. Meeting #110 was downloaded again from FTP.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN5/source/
├── TSGR5_76_Berlin/
│   ├── Docs/
│   └── Report/
├── TSGR5_77_Reno/
...
├── TSGR5__110_Gothenburg/     # double underscore (#100+)
└── meeting_list.txt
```

## Identifying report files

The saved RAN5 reports showed these file-name and resubmission patterns:

```
Pattern: draft_R5-NNNNNN_RAN5#{N}_meeting_report_*.docx
Prior observation: 33 of 34 reports used the draft_ form
Linkage: A draft_ report was resubmitted as a TDoc at the next meeting
          Example: #108 draft_R5-255106 → #109 R5-255505_exR5-255106_meeting_report
          The exR5- prefix indicates a possible earlier TDoc registration
Supporting source: the TDoc list in TdocList_master_local_R5#{N}_*.xlsx
```

Use the filename and submission history to identify report candidates. Confirm final status against the meeting decision and the original document version.

> For details, see `docs/tsg/build/phase-0/wg_report_naming_patterns.md`.

## Scripts

| Script | Path | Behavior |
|---------|------|------|
| Collect URLs | `scripts/tsg/RAN/formal/RAN5/phase-0/meetings/collect_urls.py` | Walks `Docs/` and `Report/`, including subdirectories, to write an aria2c input file. If any folder listing fails, exits 1 without writing the file. |
| Find missing files | `scripts/tsg/RAN/formal/RAN5/phase-0/meetings/analyze_missing.py` | Writes missing or partially downloaded files from the input list to `urls_aria2_missing.txt` and returns exit code 1. |

See the [shared Step 1 procedure](../../../../build/phase-0/step_1_meetings.md) for downloading and CRC verification.

## Troubleshooting

### Issue: Folder names include a city (RAN5-specific)

- **Symptom**: A `TSGR{N}_{meeting_number}` pattern from another WG fails to match.
- **Cause**: RAN5 adds a city, as in `TSGR5_76_Berlin` and `TSGR5__110_Gothenburg`.
- **Action**: Put the exact FTP directory name, including the city, in the meeting list.
- **Verification**: Use actual FTP listings to verify naming for the selected WG.

### Issue: Double underscores from #100

- **Symptom**: A pattern such as `TSGR5_100` cannot find the folder.
- **Cause**: RAN5 uses `__` from #100 on, as in `TSGR5__100` and `TSGR5__110_Gothenburg`.
- **Action**: Put the exact FTP folder name in the meeting list.
- **Verification**: Compare unusual patterns with actual 3GPP FTP listings.

### Issue: The `_Electronic` e-meeting suffix

- **Symptom**: Conventional `-e` or `_e` patterns miss e-meetings.
- **Cause**: RAN5 uses `_Electronic`, observed in 11 directory names.
- **Action**: Put the exact FTP folder name in the meeting list.
- **Verification**: Confirm e-meeting names against the FTP listings.

### Issue: Verify the version of a `draft_` report

- **Symptom**: No report filename contains “Final”, so the filename cannot confirm final status.
- **Cause**: 33 of the 34 observed reports used a `draft_` filename.
- **Action**: Check resubmissions prefixed with `exR5-` and compare them with the original report version and meeting decision.
- **Verification**: Use TDoc resubmission evidence together with the filename.

### Issue: Empty #110 folder

- **Symptom**: After the remote workspace transfer, `TSGR5__110_Gothenburg/` had no files.
- **Cause**: The meeting documents had not been published at the time of the transfer.
- **Action**: Download directly from FTP again.
- **Verification**: Check for empty folders after transferring data.

### Issue: The report is in `Docs/` rather than `Report/`

- **Symptom**: `Report/` has only `.htm` TDoc list or agenda files and no meeting report DOCX.
- **Cause**: RAN5 has resubmitted earlier reports as TDocs at the next meeting. For example, the #108 report was registered in `Docs/` for #109 under the form `R5-255505_exR5-255106`.
- **Action**: Look for candidates in both `Report/` and `Docs/`. Compare the filename with the meeting number inside the report. Use the contents and resubmission history for a filename with no meeting number.
- **Verification**: Distinguish the meeting that submitted the report from the meeting the report describes. Use the original and resubmission evidence to identify the latter.

## Meeting list

- `data/corpus/tsg/RAN/formal/meetings/RAN5/source/meeting_list.txt` — 35 meetings in the recorded Phase 0 scope.
