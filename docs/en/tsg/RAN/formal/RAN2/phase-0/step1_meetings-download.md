# Phase 0, Step 1. Download RAN2 meeting materials from the 3GPP archive

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step1_meetings-download.md)

## Objective

Download the original RAN2 meeting materials from the 3GPP archive.

## Source

**Archive URL.** `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`.

**Directory layout**

```
TSGR2_{N}/
├── Docs/           # Download TDocs
├── Report/         # Download meeting reports
└── (others)        # Skip agendas, invitations, and other folders
```

**RAN2 naming**

- Folder name: `TSGR2_{N}`.
- Lowercase bis suffix, as in `93bis`.
- Electronic meeting suffix: `-e` or `_e`, as in `TSGR2_109_e` and `TSGR2_110-e`.

## Scope

**Historical meeting range.** TSGR2_93 to TSGR2_132.

- RAN2 began Rel-15 NR work items at #97bis.
- The recorded input preserved four meetings before NR work items, #93 to #97a.
- The recorded scope contained 60 meetings.

**Folders.** Download only `Docs/` and `Report/`.

## Collection history

The meeting list file (`meeting_list.txt`) defines the Phase 0 scope. The collector uses archive folder names exactly as listed instead of constructing names. For meetings after this list, Phase 10's `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py` downloads to the same `source/` directory.

Of the 60 listed meetings, #93 through #131bis were migrated from a previous server that downloaded them. #132 was downloaded directly from the archive.

## Outputs

```
data/corpus/tsg/RAN/formal/meetings/RAN2/source/
├── TSGR2_93/
│   ├── Docs/
│   └── Report/
├── TSGR2_93bis/
...
├── TSGR2_131bis/
├── TSGR2_132/
└── meeting_list.txt
```

## Identify meeting report files

The collected RAN2 reports had these naming patterns.

```
Pattern: R2-NNNNNNN.zip (a TDoc number)
Candidate: A TDoc ZIP in Report/. Skeleton_v*.docx is a draft cover template.
Examples: R2-2506702.zip (#131), R2-2500002.zip (#128)
```

An earlier meeting's report can be submitted as a TDoc at the next meeting. Use filenames, ZIP counts, and draft titles to identify candidates. Confirm approval and publication status against the meeting decision and the original version.

> See `docs/tsg/build/phase-0/wg_report_naming_patterns.md` for patterns across working groups.

## Script

| Task | Path | Notes |
|------|------|-------|
| Collect URLs | `scripts/tsg/RAN/formal/RAN2/phase-0/meetings/collect_urls.py` | Recursively scan `Docs/` and `Report/` to write the aria2c input. A folder listing failure exits with 1 and leaves the output file unwritten |

See the [shared Step 1 procedure](../../../../build/phase-0/step_1_meetings.md) for download and CRC verification.

## Troubleshooting

### Electronic meeting suffixes

- **Symptom.** An earlier guide wrongly claimed RAN2 had no electronic meeting suffix.
- **Cause.** It had not checked all archive directories.
- **Observation.** The archived scope contained 16 folder names with `-e` or `_e`, including TSGR2_109_e and TSGR2_110-e.
- **Practice.** Confirm folder names from the source listing.

### Empty folder for meeting #132

- **Symptom.** `data/corpus/tsg/RAN/formal/meetings/RAN2/source/TSGR2_132/` existed but contained zero files.
- **Cause.** The meeting had not been published when the workspace was migrated, so only the folder structure was present.
- **Resolution.** Download directly from the archive. The recorded run downloaded 1,389 files.
- **Practice.** Check empty folders after a migration.

### Eight missing files in TSGR2_125

- **Symptom.** A full archive comparison identified eight missing files in TSGR2_125.
- **Cause.** The original downloads were incomplete when the workspace was moved.
- **Resolution.** Fetch the missing files from the archive.
- **Practice.** After migration, compare files against the full archive list.

## Meeting list

- `data/corpus/tsg/RAN/formal/meetings/RAN2/source/meeting_list.txt` lists the 60 Phase 0 meetings.
