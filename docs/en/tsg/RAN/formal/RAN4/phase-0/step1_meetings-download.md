# Phase 0, Step 1 — Download RAN4 meetings from 3GPP FTP

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step1_meetings-download.md)

## Objective

Download original files for RAN4 meetings from the 3GPP FTP server.

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/`

**Structure**:
```
TSGR4_{N}/
├── Docs/           # TDoc files (download)
├── Report/         # Meeting Report (download)
├── Reports/        # Additional meeting report folder (download)
└── (others)        # Agenda, invitation, and other files (skip)
```

**RAN4 FTP folder naming**:
- FTP folders use `TSGR4_{N}`.
- Bis suffixes start with a capital letter, for example `78Bis` and `92Bis`.
- Electronic meetings use the `-e` or `_e` suffix (16 folders in the recorded data). A combined `-bis-e` form also occurs.

## Target

**Meeting range**: TSGR4_78 through TSGR4_117
- Rel-15 NR work item starts at RAN4#83.
- Earlier meetings: #78–#82 (five retained meetings).
- **Recorded scope**: 61 meetings.

**Download folders**: `Docs/`, `Report/`, `Reports/`

## How the recorded collection was assembled

The scope of Phase 0 comes from `meeting_list.txt`. The collector uses exact FTP folder names from the list. For meetings held after the last listed meeting, the Phase 10 downloader `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py` uses the same `source/` directory.

Of the 61 listed meetings, all except #117 were transferred from an earlier remote download. Meeting #117 was downloaded again from FTP.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN4/source/
├── TSGR4_78/
│   ├── Docs/
│   └── Report/
├── TSGR4_78Bis/
...
├── TSGR4_117/          # Downloaded again from FTP
└── meeting_list.txt
```

## Identifying report files

The saved RAN4 reports showed these file-name patterns:

```
Earlier meetings (#78–#96): R4-NNNNNNN.zip (TDoc ZIP)
COVID meetings (#97–#99): MeetingReport__date.zip/.docx (no "Draft" marker)
Draft markers: DraftMeetingReport__*, Draft_RAN4*, Skeleton*
```

Use the filename and submission history to identify report candidates. Confirm final status against the meeting decision and the original document version.

> For details, see `docs/tsg/build/phase-0/wg_report_naming_patterns.md`.

## Scripts

| Script | Path | Behavior |
|---------|------|------|
| Collect URLs | `scripts/tsg/RAN/formal/RAN4/phase-0/meetings/collect_urls.py` | Walks `Docs/` and `Report/`, including subdirectories, to write an aria2c input file. It considers both `Report/` and `Reports/` for reports. If any folder listing fails, exits 1 without writing the file. |
| Find missing files | `scripts/tsg/RAN/formal/RAN4/phase-0/meetings/analyze_missing.py` | Writes missing or partially downloaded files from the input list to `urls_aria2_missing.txt` and returns exit code 1. |

See the [shared Step 1 procedure](../../../../build/phase-0/step_1_meetings.md) for downloading and CRC verification.

## Troubleshooting

### Issue: More than one e-meeting suffix

- **Symptom**: Online meeting folders use `-e` and `_e`, sometimes in a combined form such as `-bis-e`.
- **Cause**: Naming is not consistent across the FTP server.
- **Action**: Put the exact FTP folder name in the meeting list. The collector reads the provided names instead of generating its own.
- **Verification**: Compare naming patterns with the upstream directory listings.

### Issue: The Bis suffix starts with a capital letter

- **Symptom**: A lowercase bis pattern does not find Bis folders.
- **Cause**: Observed RAN4 folders use `Bis`.
- **Action**: Put the exact FTP folder name in the meeting list.
- **Verification**: Check the case of real folder names rather than hardcoding a suffix.

### Issue: Empty TSGR4_117 folder

- **Symptom**: `TSGR4_117/` exists but has no files.
- **Cause**: The published materials were unavailable when the directory was copied, so the copy only contained empty `Docs/` and `Report/` directories.
- **Action**: Download directly from FTP again.
- **Verification**: After moving data, compare the latest meeting’s file list against FTP.

## Meeting list

- `data/corpus/tsg/RAN/formal/meetings/RAN4/source/meeting_list.txt` — 61 meetings in the recorded Phase 0 scope.
