# Collection project layout and maintenance principles

**English** · [한국어](../../../../../../../scripts/common/corpus-collection/docs/directory-structure.md)

> This is the canonical reference for the collection project's directory layout and maintenance principles. Scripts, tools, and scheduled jobs use the paths defined here. Follow the same layout and principles when adding data, code, or documentation.

The collection project root is `scripts/common/corpus-collection/` within SPECTRA. In this guide, `src/`, `data/`, and `logs/` are relative to that subproject. SPECTRA's root `CLAUDE.md` covers repository-wide rules.

## At a glance

The collection project organizes 3GPP NR (Rel-15 and later) standardization data by four categories and by working group (WG).

- **Categories:** `emails` (ETSI mailing lists), `meetings` (TDocs and reports), `change-requests` (CRs), and `specs` (final TS/TR version per release).
- **WGs:** RAN1–5 and TSG_RAN plenary.
- **Two data tiers:** `data_raw` is the reference copy of source files. `data_processed` holds pipeline outputs that must be kept.
- **Scheduled jobs:** Three cron scripts provide daily ETSI refresh, weekly portal refresh, and weekly integrity audit. Actual registration has not been checked.

## Layout rules

1. **One tree.** Data, logs, and scripts live under `workspace/`. A `plenary/` group is a child path, not a separate root.
2. **Three-level hierarchy.** Use `{category}/{tsg_group}/{WG}/...`.
   - category: Data type (`emails`, `meetings`, `change-requests`, or `specs`).
   - tsg_group: TSG group (`tsg_ran` or `plenary`).
   - WG: Working group key.
   - Category comes first so cross-WG checks, statistics, and cron jobs can select paths with a single glob.
3. **NR only.** Scope starts at NR (Rel-15). WG-specific starting archives and meeting numbers appear under data unit conventions below (COLLECTION_RULES.md Rule 1).
4. **Collection completion requires a full comparison.** Compare selected scope against the complete FTP or portal lists. Keep the tested input scope and results of small installs or feature checks separate (Rule 2).
5. **One final specification version per release** (Rule 3). Retain the final version of each spec in every release from Rel-15, at `{spec}/Rel-NN/{spec}-{ver}.zip`. Minor-version history within a release is outside this scope.
6. **Meeting collection uses Docs/ and Report/** (Rule 4).
   - Include `<meeting>/Docs/*.zip` and `<meeting>/Report/*`. Keep final reports and classify drafts and intermediate versions using [the operations guide](cleanup-guide.md) §6c.
   - Remove `Report/History`, `Report/Archive`, and `Report/Reports` if downloaded. They hold old working versions.
   - `Inbox`, `templates`, `invitation`, `agenda`, `LSin`, `LSout`, `Tdoclist`, and `Index` are outside scope.

## Maintenance principles

These principles explain why the directory layout and operating rules work as they do.

### 1. Preserve source data in data_raw

- `data_raw` mirrors source ZIP, DOCX, JSON, and CSV received from FTP or the portal. Keep processed results and extracted files in other tiers.
- Distinguish derived tiers by purpose and cost to regenerate. `data_processed` keeps collection and cleanup results for downstream consumers. Extracted files can be recreated from source, so use `src/scripts/extract/` to build a `data_extracted` cache on demand and clean it up after use. Measure extraction time for the actual input size and environment.

### 2. Enforce rules in code

- Use `meetings/clean_report_dirs.py` for `Report/` classification, `verify_*` scripts for completeness, and `audit/` for integrity across categories.
- Scheduled jobs repeat collection and validation (ETSI daily at 06:00, portal on Sundays at 02:00, audit on Sundays at 04:00). Per-stage records and retry paths exist. The jobs do not guarantee atomic or idempotent writes across all stages. Confirm schedule and timezone on the collection PC.

### 3. Verify completeness by comparing every item

- Check every entry in the selected scope against FTP and portal lists to determine collection completion. For small installation or functional checks, state the tested input scope and observed result.
- Fill known gaps within the range where complete collection is intended. For CRs, use `03b` then `04b`. For specifications, use `verify_completeness_all`, `sweep_new_specs`, and `collect_release_finals`. This tree currently has no dedicated meeting gap-fill tool.

### 4. Check the verification tools too

- An incorrect verifier can report that everything is fine. [cleanup-guide.md](cleanup-guide.md) records ten types of false positive, including misleading encoding recovery and interpreting a non-version suffix as a release. New verification and recovery tools must pass that self-review checklist.
- **Keep similar-looking but different checks separate.** Overgeneralizing a verifier can quietly produce false positives.

### 5. Keep one canonical place per fact

- Use one place for each kind of information.
  | Information | Canonical reference |
  |---|---|
  | Layout and principles | This document |
  | Data status measurements | [Current collection scope and verification](cleanup-guide.md) |
  | Change history | [Current collection and verification procedures](cleanup-guide.md) |
  | Operational rules, checkers, and false positives | [cleanup-guide.md](cleanup-guide.md) |
  | Path calculation | `src/scripts/emails/common.py` |
  | Specification catalog | `data/data_raw/specs/{spec_master_list,spec_release_index}.csv` |
- Duplicated counts in the README previously became stale. Link to the canonical record for numbers.

### 6. Keep files in their designated locations

- The root holds five standard metadata files: `COLLECTION_RULES.md`, `README.md`, `pyproject.toml`, `uv.lock`, and `.gitignore`.
- Put reusable scripts in `src/scripts/{cat}/` and one-off work in `/tmp/`. Put per-WG logs under `logs/{cat}/{tsg}/{WG}/`, multiple-WG or pipeline-wide logs directly under `logs/{cat}/`, cross-category audits in `logs/audit/`, and documentation in `docs/`. Use gzip snapshots under `logs/{cat}/` for reference backups, outside data_raw.
- Create `.md` or `.py` files for reusable work or at the user's request. Use existing documents and session memory for status, history, and continuity, not temporary SESSION_HANDOFF files.
- Use `lowercase-kebab-case` for docs and `lowercase_snake_case` for code, logs, and data metadata, with uppercase 3GPP identifiers such as `RAN1` preserved. Timestamped run and audit records directly under `logs/{cat}/`, `logs/audit/`, or `logs/cron/` use `{작업}_{범위}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}[.gz]`. Per-WG current-state files that are overwritten use a stable filename with extension (see [cleanup-guide.md](cleanup-guide.md) §6b). Keep history in the changelog instead of filename suffixes such as `_v1` and `_final`. Only the status snapshot (data-status-report) uses a last-updated date header.
- Name pipeline stages `NN[b]_동사구[_tsg].py`. The number follows execution order and is unique within the category. `b` marks gap-fill, and the TSG suffix is singular `_ran`. Standalone tools use `동사_목적어.py` with no number, orchestrators use `run_*`, and shared modules use `*common.py`. See [cleanup-guide.md](cleanup-guide.md) §6b.
- `src/scripts/audit/verify_workspace_conventions.py`, included in weekly audit, checks root allowlisted files, placement, naming, and suffixes.

### 7. Check file purpose and retention before cleanup

- This subproject lives inside SPECTRA. Whether source files and logs are recoverable depends on what actually tracks or retains each file. Before deleting, verify consumers and dependencies (cron, pipeline, and documentation) and confirm the file no longer serves a purpose or retention requirement.
- For out-of-scope material such as pre-NR files, check references and retention before cleanup. Classify reports using [cleanup-guide.md](cleanup-guide.md) §6c. Keep the latest draft when there is no final report. If you cannot establish the newest draft, keep all candidates. Keep all intermediate records if they are the only records. Use quarantine when a retention decision remains open.
- Preserve `data_processed` in all cleanup operations.

### 8. Update documentation with the code and record changes

- A layout, policy, or large data change includes one [change-history entry](cleanup-guide.md) and updates to affected docs.
- Documentation references should resolve to real scripts. Recheck every documented path after large cleanups.

## Working group keys and TSG groups

| TSG group | WG key |
|----------|------|
| `tsg_ran` | RAN1, RAN2, RAN3, RAN4, RAN5 |
| `plenary` | TSG_RAN |

## Standard directory tree

```
workspace/
├── COLLECTION_RULES.md                          # Collection subproject rules
├── README.md
├── pyproject.toml / uv.lock / .gitignore
│   # The five standard metadata files above are the root contents.
│   # Catalog CSVs belong in data/data_raw/specs/. Separate projects are outside this layout.
│
├── src/                                         # Scripts
│   └── scripts/
│       ├── emails/                              # Shared across WGs: 01–03 and 07 collect, 04 verifies, 06/08/09 process, no 05
│       │   ├── common.py                        # Canonical path helpers (data_raw_path/data_processed_path/log_path/get_tsg_group)
│       │   ├── 01_crawl_archives.py ~ 09_link_thread_attachments.py
│       │   ├── run_pipeline.py                   # Whole-pipeline orchestrator
│       │   ├── verify_emails_etsi.py             # ETSI listserv archive verification
│       │   └── retry_{until_done,attachments}.sh
│       ├── meetings/
│       │   ├── ran_common.py
│       │   ├── ran{2-5}/                        # collect_urls.py for each, analyze_missing.py for RAN4 and RAN5
│       │   └── clean_report_dirs.py              # Enforces Report/ Rule 4, included in weekly_audit
│       ├── change-requests/
│       │   ├── 01_crawl_portal_ran.py
│       │   ├── 02_classify_and_distribute_ran.py
│       │   ├── 03_generate_download_list_ran.py
│       │   ├── 03b_generate_missing_download_list.py  # Compare against the reference list
│       │   ├── 04_download_with_aria2c_ran.py
│       │   ├── 04b_download_missing.py                # Pass 03b results to aria2c
│       │   └── verify_pipeline_integrity.py          # Check CR retention, 3,000 cap, and freshness in weekly recrawl
│       ├── specs/
│       │   ├── collect_release_finals.py              # Final version per release, Rule 3
│       │   ├── run_all_release_finals.sh              # Run collection for all WGs in sequence
│       │   ├── verify_release_finals.py               # Per-WG verification
│       │   ├── verify_completeness_all.py             # Full FTP comparison, Rule 2
│       │   ├── sweep_new_specs.py                     # Find specifications absent from the catalog
│       ├── audit/                                     # Cross-category integrity checks called by weekly_audit
│       │   ├── audit_all_files.py                     # Full CR/meeting/spec/email audit
│       │   └── verify_workspace_conventions.py        # Check placement and naming
│       ├── survey/                                    # Remaining survey tools (historical survey in docs/survey-report.md)
│       │   └── top_specs.py                           # Count CRs by spec and generate a JSON report
│       ├── extract/                                   # On-demand ZIP extraction for all WGs
│       │   ├── extract_common.py                      # Shared paths, parallelism, and recursion
│       │   ├── 01_extract_all_specs.py / 02_extract_all_crs.py / 03_extract_all_meetings.py / run_all.py
│       │   ├── extract_nested_zips.py / delete_extracted_nested_zips.py / retry_failed.py
│       │   └── verify_all.py / verify_nested_zips.py
│       └── cron/                                      # Scheduled jobs (daily_etsi, weekly_portal, weekly_audit)
│
├── logs/
│   ├── emails/{tsg_group}/{WG}/
│   ├── meetings/{tsg_group}/{WG}/
│   ├── change-requests/{tsg_group}/{WG}/
│   ├── specs/{tsg_group}/{WG}/
│   ├── audit/                                         # Audit outputs
│   └── cron/runs/                                     # Per-job results, see cleanup-guide.md §9
│
├── docs/
│   ├── README.md                                      # Main index
│   ├── directory-structure.md                         # Canonical layout and maintenance principles
│   ├── data-status-report.md                          # Historical data status
│   ├── changelog.md                                   # Changes
│   ├── cleanup-guide.md                               # Rules, checkers, scheduled jobs (§9), and extraction (§10)
│   ├── emails.md                                      # Cross-group email collection
│   ├── survey-report.md                               # Historical data survey
│   ├── tsg_ran/                                       # TSG RAN guides
│   │   ├── README.md
│   │   ├── meetings.md
│   │   └── change-requests.md
│   ├── plenary/                                       # Plenary guides
│   └── specs/                                         # Specification collection
│       ├── README.md
│       ├── release-aware-collection.md                # Collection and verification reference
│       └── plenary/                                    # Reserved
│
└── data/
    ├── data_raw/                                      # Reference copy from FTP or portal
    │   ├── emails/
    │   │   └── {tsg_group}/{WG}/
    │   │       ├── archives.jsonl
    │   │       ├── message_index.jsonl
    │   │       ├── messages/{archive_code}/{msg_id}.json
    │   │       └── attachments/{archive_code}/{msg_id}/{filename}
    │   ├── meetings/
    │   │   └── {tsg_group}/{WG}/{MEETING_CODE}/
    │   │       ├── Docs/*.zip                          # Required TDoc files
    │   │       └── Report/*                            # Final reports and draft classification (§6c)
    │   ├── change-requests/
    │   │   ├── portal_data_all_ran.json                # CR reference with release keys, used to derive cr_list.csv
    │   │   └── {tsg_group}/{WG}/
    │   │       ├── {Release}/{metadata|wg_docs|TSG}/    # Current layout
    │   │       └── _legacy_archive_YYYYMMDD/            # Retained legacy classification files in quarantine
    │   └── specs/
    │       ├── spec_master_list.csv                    # NR master catalog
    │       ├── spec_release_index.csv                  # Final version index by specification and release
    │       └── {tsg_group}/{WG}/
    │           └── {spec_number}/Rel-NN/{spec}-{version}.zip # One final version per release from Rel-15
    │
    └── data_processed/                                # Pipeline outputs, retain
        └── (same category, TSG, and WG layout)
        # Example: data_processed/emails/{tsg_group}/{WG}/threads/...

# data_extracted/ is not kept as a permanent tier. Recreate the cache from raw files on demand.
# Use src/scripts/extract/ to create data/data_extracted/ when needed.
```

## Paths to avoid

| Incorrect | Correct |
|---|---|
| `data/data/data_raw/...` (duplicated directory) | `data/data_raw/...` |

## Path calculation in Python

```python
# Use helpers from src/scripts/emails/common.py.
from common import data_raw_path, data_processed_path, log_path

raw    = data_raw_path("emails", "RAN1")
        # → workspace/data/data_raw/emails/tsg_ran/RAN1

logs   = log_path("meetings", "RAN1")
        # → workspace/logs/meetings/tsg_ran/RAN1
```

When writing a path as an f-string:

```python
from common import get_tsg_group
tsg = get_tsg_group(wg)  # "tsg_ran" / "plenary"
path = Path(f"data/data_raw/{category}/{tsg}/{wg}/...")
```

## Data unit conventions

### Emails

- `archives.jsonl`: Archive metadata.
- `message_index.jsonl`: Message metadata.
- `messages/{archive_code}/{msg_id}.json`: Body and fetch_status.
- `attachments/{archive_code}/{msg_id}/{filename}`: Source attachment.
- The following are startup archive codes for `02_crawl_messages.py`. They differ from the monthly filter in `01` and the start year in the ETSI verifier.
  - RAN1: 1604A, RAN2: 1605A, RAN3: 1606A, RAN4: 1612A, RAN5: 1709A.
  - TSG_RAN: 1603A.

### Meetings

- `{MEETING_CODE}/Docs/*.zip` and `{MEETING_CODE}/Report/*` mirror FTP.
- These starting meeting numbers come from earlier records. Current `ran{2-5}/collect_urls.py` sets RAN2 #97, RAN3 #95, RAN4 #82, and RAN5 #76. The old verifier is absent from this tree.
  - RAN1 #88, RAN2 #97, RAN3 #95, RAN4 #82, RAN5 #76.
  - TSG_RAN #75 onward.

### Change requests

- `{Release}/metadata/cr_list.csv`: Classification result.
- `{Release}/wg_docs/`: WG TDoc ZIP (R1-/R2-...).
- `{Release}/TSG/`: TSG TDoc ZIP (RP-).
- `01`, `03`, and `03b` handle Rel-15 and later without an upper limit. The `03` download list generator walks existing `Rel-N` folders under `{WG}/` for N ≥ 15.
- The CR list generator places approved RP- documents under `change-requests/tsg_ran/{WG}/{Release}/TSG/` for the applicable WG.

### Specifications (TS/TR)

- **Final version per release:** `{spec_number}/Rel-NN/{spec}-{version}.zip`, one per release from Rel-15.
- Version encoding uses base-36 letters (f=15, g=16, …). See [specs/release-aware-collection.md](specs/release-aware-collection.md).
- Catalog references: `data/data_raw/specs/spec_master_list.csv` and `spec_release_index.csv`.

For the history of the layout (separate roots, then a single tree, then the TSG group layer and shared principles), see [current collection and verification procedures](cleanup-guide.md).
