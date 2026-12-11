# Phase 0, Step 1. Download RAN1 meeting materials from the 3GPP archive

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step1_meetings-download.md)

## Objective

Download the original RAN1 meeting materials from the 3GPP archive.

**First installation and selected meetings.** Run `--smoke` from [installation guide §5.1](../../../../../common/process/internal_install_guide.md#51-verify-a-small-build-with-representative-data) to check representative TS, TR, CR, meeting list, TDoc, final meeting report, and email inputs. For work on a selected meeting, choose [TDoc contents](../../../../../common/process/internal_install_guide.md#bounded-tdocs) with `--data-kind tdoc` or [decisions in final meeting reports](../../../../../common/process/internal_install_guide.md#bounded-reports) with `--data-kind meetings`. Set `--build-mode bounded --scope RAN1 --meeting RAN1:<actual-folder>` and choose a profile and resource limits. Preview and prepare the same selection following installation guide §6, then run the build in §7.

For the next meeting in an existing bounded TDoc build, use the [incremental meeting runner](../../../../../common/process/internal_update_guide.md#14-add-meetings-to-a-bounded-meeting-tdoc-build) to plan and add it. The procedure below describes collection and the previous download scope. For meeting updates to a full work build, follow the [Phase 10 operations procedure](../../../../../common/process/internal_update_guide.md#2-update-meeting-materials).

## Source

**Archive URL.** `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/`.

**Directory layout**

```
TSGR1_{N}/
├── Docs/           # Download TDocs
├── Report/         # Download meeting reports
└── (others)        # Skip agendas, invitations, LS files, and other folders
```

**RAN1 naming**

- Folder name: `TSGR1_{N}`.
- Bis suffix: `b`, as in `84b`.
- Electronic meeting suffix: `-e` or `_e`, as in `TSGR1_100_e`, `TSGR1_101-e`, and `TSGR1_104b-e`.

## Scope

**Historical meeting range.** TSGR1_84 to TSGR1_123.

- That run downloaded every folder in the numbered range, including suffix variants.
- The measured scope contained 63 meeting directories.

**Folders.** Download `Docs/` and `Report/`, including subdirectories.

## Collection history

The meeting list file (`meeting_list.txt`) defines the Phase 0 scope. The collector uses the archive folder names exactly as listed. Choose the initial scope in the installation guide. For later meetings, use the bounded TDoc runner or the full work build's Phase 10 route above. Each path keeps its input contract and processing history.

The first pull used about 65,000 local files and fetched 55,559 missing files with aria2c. A comparison against the full 3GPP file list identified additional missing files in TSGR1_98 and TSGR1_122b, which were retrieved separately. See troubleshooting below.

## Outputs

```
data/corpus/tsg/RAN/formal/meetings/RAN1/source/
├── TSGR1_84/
│   ├── Docs/
│   └── Report/
├── TSGR1_84b/
...
├── TSGR1_123/
└── meeting_list.txt
```

Three empty archive meeting folders, `TSGR1_100b`, `TSGR1_101`, and `TSGR1_102`, were left with empty `Docs/` and `Report/` directories. Their materials are in the electronic meeting folders with the same number and `_e` or `-e` suffixes. The current collector records only paths containing files, so a fresh download does not recreate empty folders.

## Script

| Task | Path | Notes |
|------|------|-------|
| Collect URLs | `scripts/tsg/RAN/formal/RAN1/phase-0/meetings/collect_urls.py` | Recursively scan `Docs/` and `Report/` to write the aria2c input. A folder listing failure exits with 1 and leaves the output file unwritten |

See the [shared Step 1 procedure](../../../../build/phase-0/step_1_meetings.md) for download and CRC verification. RAN1 does not have a dedicated script to compare downloaded files with the download list. RAN4 and RAN5 provide `analyze_missing.py` for this comparison.

## Troubleshooting history

### A file count can hide missing downloads

- **Symptom.** TSGR1_105-e appeared complete because 1,943 files were present.
- **Cause.** The archive contained 2,080 files, leaving a gap of 137 files (7%).
- **Resolution.** Compare each archive URL with its local path rather than judging completeness from the number of files.

### Missing files in TSGR1_98 and TSGR1_122b

- **Symptom.** A full file comparison found 11 missing files in TSGR1_98 and 45 in TSGR1_122b.
- **Cause.** Downloads had been incomplete when the workspace was moved.
- **Resolution.** Fetch the missing files from the archive.
- **Practice.** After migration, compare names against the full archive listing.

### Where to find the TSGR1_100 report

- **Symptom.** The empty `TSGR1_100/Report/` directory suggested the final report was missing.
- **Cause.** The in-person RAN1 #100 meeting was canceled and replaced by an electronic meeting. The canceled folder is `TSGR1_100`, while the replacement report is in `TSGR1_100_e`. See [meeting identities in Phase 1](../phase-1/README.md#ran1-data-characteristics) for meeting-node and withdrawn TDoc handling.
- **Resolution.** The prepared input already used the report from `TSGR1_100_e`.
- **Practice.** Check the `_e` variant when looking for the report.

## Meeting list

- `data/corpus/tsg/RAN/formal/meetings/RAN1/source/meeting_list.txt` lists the 63 Phase 0 meetings.
