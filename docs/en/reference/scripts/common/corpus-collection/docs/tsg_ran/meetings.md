# Collecting RAN meeting material

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/tsg_ran/meetings.md)

## Data location

`data/data_raw/meetings/tsg_ran/{WG}/{MEETING_CODE}/`
- `Docs/*.zip` holds TDocs, including technical proposals, discussion documents, and decisions.
- `Report/*.zip` holds final meeting reports.

## What to collect

Rule 4 in `COLLECTION_RULES.md` covers TDocs in `Docs/` and final meeting reports in `Report/`. The following directories are outside that collection scope.

- `Report/History/` holds meeting report drafts and revisions.
- `Report/Archive/` and `Report/Reports/` hold archives.
- `Inbox/`, `INBOX/`, `templates/`, `invitation/`, `agenda/`, `LSin/`, `LSout/`, `Tdoclist/`, and `Index/` hold other meeting materials.

Use `<meeting>/Docs/` and `<meeting>/Report/`. Keep the published report. For earlier versions and drafts of the same report, follow §6c in the [operations guide](../cleanup-guide.md).

## Working groups covered

| WG | Focus | FTP path | First NR meeting |
|---|---|---|---|
| RAN1 | Physical layer (PHY) | `tsg_ran/WG1_RL1/` | #88 onward |
| RAN2 | Layers 2/3 and RRC | `tsg_ran/WG2_RL2/` | #97 onward |
| RAN3 | NG-RAN architecture | `tsg_ran/WG3_Iu/` | #95 onward |
| RAN4 | RF requirements | `tsg_ran/WG4_Radio/` | #82 onward |
| RAN5 | Protocol conformance | `tsg_ran/WG5_Test_ex-T1/` | #76 onward |

## Collection procedure

### Step 1. Collect URLs

Run the WG entry point from the collection project at `scripts/common/corpus-collection/`. The example below uses RAN2. It enumerates the WG's configured range. For a small installation check or a bounded build on a new PC, start with [the installation guide](../../../../../../common/process/internal_install_guide.md).

```bash
python3 -B src/scripts/meetings/ran2/collect_urls.py
```

The entry point does the following.

1. Lists WG meeting directories from the first NR meeting onward.
2. Visits the configured directories for each meeting. `ran2`, `ran3`, and `ran5` check `Docs/` and `Report/`. `ran4` also checks `Reports/`.
3. Writes the URL list to `logs/meetings/tsg_ran/{WG}/urls/urls_aria2.txt`.

The current shared collector also walks subdirectories recursively. Filtering `History/` and `Archive/` and identifying the final report are separate steps. The collector reports access errors, empty listings, and excess recursion depth. If listing any directory fails, it replaces the URL manifest with an empty list and exits 1. This collector has WG entry points for RAN2–5.

### Step 2. Download with aria2c

```bash
aria2c \
  --input-file=logs/meetings/tsg_ran/RAN2/urls/urls_aria2.txt \
  --continue=true \
  --max-concurrent-downloads=20 \
  --max-connection-per-server=16 \
  --auto-file-renaming=false
```

### Step 3. Verify the collection

The repository no longer carries `verify_*_docs_report.py`. On the collection PC, compare every file in the scoped FTP listing with the local inventory and distinguish access errors from missing files. See [the operations guide](../cleanup-guide.md) §7 for the current validation tools and their scope.

## Expected data layout

```
data/data_raw/meetings/tsg_ran/{WG}/
├── {MEETING}/
│   ├── Docs/              # TDoc files (500–3,000 per meeting)
│   │   ├── R{N}-{number}.zip
│   │   └── ...
│   └── Report/            # Latest published version of the final report
│       └── Final_MeetingReport_v100.zip
└── ... (NR meetings only)
```

Rule 1 in `COLLECTION_RULES.md` starts collection at the first NR meeting. For RAN1, collection starts at #88.

## Related guides

- [Directory structure](../directory-structure.md)
- [Operations and validation tools](../cleanup-guide.md)
- [Plenary meetings](../plenary/meetings.md)
