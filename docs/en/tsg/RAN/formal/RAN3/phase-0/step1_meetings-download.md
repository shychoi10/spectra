# Phase 0, Step 1: Download RAN3 meetings from 3GPP FTP

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step1_meetings-download.md)

## Objective

Download original RAN3 meeting files from the 3GPP FTP archive.

## Source

**FTP URL:** `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/`

**Layout**

```
TSGR3_{N}/
├── Docs/           # TDocs (download)
├── Report/         # meeting reports (download)
└── (others)        # agendas, invitations, and other files (skip)
```

**RAN3 naming**

- Meeting folders use `TSGR3_{N}`.
- The `bis` suffix is lowercase, as in `91bis`.
- Electronic meetings use either `-e` or `_e`, as in `TSGR3_107_e`, `TSGR3_107bis_e`, and `TSGR3_108-e`. Fifteen such folders were observed.
- The cancelled meeting `#107-cancelled` had one TDoc List file at the time of inspection.

## Target

**Recorded meeting range:** `TSGR3_91` through `TSGR3_130`.

- Rel-15 NR work starts at RAN3 #95bis.
- Five meetings from #91 through #95a precede NR work and are retained.
- The recorded scope contains 61 meeting directories.

**Folders to download:** `Docs/` and `Report/` only.

## Collection record

Phase 0 uses the meetings listed in `meeting_list.txt`. The collector preserves the FTP folder names exactly as listed instead of constructing them. The Phase 10 collector at `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py` downloads meetings after that range into the same `source/` tree.

The recorded 61 meeting directories were migrated from earlier remote downloads.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN3/source/
├── TSGR3_91/
│   ├── Docs/
│   └── Report/
├── TSGR3_91bis/
...
├── TSGR3_130/
└── meeting_list.txt
```

## Identify report files

The stored RAN3 reports used these observed filename patterns.

```
Early (#91–#99): R3-NNNNNN.zip (TDoc ID form)
Later samples (#127 onward): Meeting Report ZIP without draft_ prefix
Draft indicators: draft_MeetingReport_* or draft_RAN3*Meeting_Report*
```

Use names and submission history to find candidates. Compare the meeting decision and original report version to verify final status.

> See `docs/tsg/build/phase-0/wg_report_naming_patterns.md` for details.

## Scripts

| Script | Path | Notes |
|---------|------|------|
| URL collector | `scripts/tsg/RAN/formal/RAN3/phase-0/meetings/collect_urls.py` | Walks `Docs/` and `Report/` recursively and writes the aria2c input list. Exits 1 without writing when a required directory cannot be listed. |

See the [shared Step 1 procedure](../../../../build/phase-0/step_1_meetings.md) for downloading and CRC verification.

## Troubleshooting

### Mixed electronic meeting suffixes

- **Symptom.** Both `-e` and `_e` appear in meeting folder names.
- **Examples.** `TSGR3_107_e`, `TSGR3_107bis_e`, `TSGR3_108-e`.
- **Cause.** FTP folder naming varies.
- **Response.** Record the exact FTP folder name in the list. The collector reads that value.
- **Takeaway.** Confirm naming patterns against the original listing.

### Cancelled meeting `TSGR3_107-cancelled`

- **Symptom.** The FTP folder remains and contributes to the folder count.
- **Cause.** A cancelled meeting can retain its FTP folder without material from an actual session.
- **Response.** Exclude it from counts of meetings that took place. Its directory contains only one TDoc List file in the recorded scope.
- **Takeaway.** Check for the `cancelled` marker rather than assuming that every directory denotes an actual meeting.

## Meeting list

- `data/corpus/tsg/RAN/formal/meetings/RAN3/source/meeting_list.txt` — the 61 Phase 0 entries, including cancelled #107.
